"""Reading your phone's text messages when you ask, and on a schedule.

THE OWNER'S DECISION (2026-12-26), reversing the 2026-09-26 "never read SMS"
rule for READING only: asked how Atlas should see text messages, he picked
"all of the above" - share a chat yourself, read your texts when you ask, and
reread them on a schedule you set. decisions.d/2026-12-26-read-texts.md.

WHERE THINGS LIVE
  * The texts stay on the phone. The phone only reads them after you switch
    "Reading texts" on there and allow Android's text-message permission, so
    this PC has no way to turn reading on by itself.
  * When you ask (or when your schedule fires), this PC publishes a
    `texts_request` event. The phone reads the matching texts, leaves out the
    people on your skip list, hides one-time codes, and posts them to
    POST /api/phone/texts. Nothing is sent if nobody asked.
  * The skip list and the schedule are kept here on the PC, so they can be
    changed by chat from any device.

WHAT THIS PC DOES WITH THEM
  Plain code builds the answer - no model reads them to answer "read my
  texts". The turn is recorded as having read outside text, so the chat stays
  on the model on this PC, nothing in it is learned, and a follow-up
  ("what time did they say?") can be answered by that local model. Codes are
  hidden again here (jarvis_mail_mask) whatever the phone sent.

A scheduled reread tells you only who texted and how many, never the words.
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Callable, Optional

STATE_PATH = "/api/texts"
PHONE_PATH = "/api/phone/texts"
EVENT = "texts_request"

#: The scheduled job's kind (jarvis_schedule.register_kind).
KIND = "texts_check"

#: How long the chat waits for the phone, in seconds.
WAIT_SECONDS = 15.0
#: The most texts one read asks for, and the most shown in one answer.
MAX_MESSAGES = 30
SHOWN = 15
MAX_BODY_CHARS = 400
MAX_NAME_CHARS = 80
MAX_TOPIC_CHARS = 80
MAX_SKIP = 100
#: The biggest answer body the phone may post (the route checks it).
MAX_POST_BYTES = 128 * 1024

OFF_ON_PHONE = ("Reading texts is switched off on your phone. Turn it on there, in "
                "Settings, under Reading texts, and allow the Android permission.")
NO_ANSWER = ("Your phone didn't answer, so nothing was read. Open Atlas on your phone "
             "and ask again.")
PAUSED_SAID = ("You told me to stop reading your texts, so nothing was read. Say "
               "\"you can read my texts again\" to allow it.")
NOBODY_WAITING = "Nobody is waiting for those texts, so they were thrown away."
PRIVATE_SAID = "This is a private chat, so nothing about your texts was changed."

CARD_NOTE = ("Each run asks your phone for the texts that arrived since the last one.",
             "The people on your skip list are left out, and one-time codes are hidden.",
             "The notice says only who texted and how many, never what they wrote.")


# --------------------------------------------------------------------------
#   The saved state (the skip list, the pause and the last check)
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    fw = sys.modules.get("jarvis_framework")
    if fw is None:
        try:
            import jarvis_framework as fw  # type: ignore
        except Exception:
            fw = None
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def state_path() -> Path:
    return _config_dir() / "texts.json"


_LOCK = threading.Lock()


def load() -> dict:
    """{"skip": [...], "paused": bool, "checked": float, "note": str}.

    A damaged file is read as PAUSED with no skip list (fail closed: reading
    nothing is safe, reading a person you excluded is not)."""
    base = {"skip": [], "paused": False, "checked": 0.0, "note": ""}
    try:
        raw = state_path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return base
    except OSError:
        return dict(base, paused=True)
    try:
        doc = json.loads(raw)
        if not isinstance(doc, dict):
            raise ValueError
        skip = doc.get("skip", [])
        if not isinstance(skip, list):
            raise ValueError
        return {"skip": [str(s)[:MAX_NAME_CHARS] for s in skip if str(s).strip()][:MAX_SKIP],
                "paused": bool(doc.get("paused", False)),
                "checked": float(doc.get("checked") or 0.0),
                "note": str(doc.get("note") or "")[:200]}
    except Exception:
        return dict(base, paused=True)


def _save(**changes) -> dict:
    with _LOCK:
        doc = load()
        doc.update(changes)
        p = state_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(doc), encoding="utf-8")
        os.replace(tmp, p)
        return doc


# --------------------------------------------------------------------------
#   The skip list (the phone applies the same rule: TextsSkip.kt)
# --------------------------------------------------------------------------

def _words(s: str) -> list:
    return re.findall(r"\w+", str(s or "").casefold())


def _digits(s: str) -> str:
    return "".join(c for c in str(s or "") if c.isdigit())


def _looks_number(s: str) -> bool:
    return len(_digits(s)) >= 5 and not re.search(r"[^\d\s()+.-]", str(s or ""))


def skipped(name: str, number: str, skip: list) -> bool:
    """Is this sender on the skip list? A number matches its last 7 digits; a
    name matches when every word of the entry is in the sender's name, so
    "sam" also skips "Sam Jones" (leaving someone out is the safe mistake)."""
    have = set(_words(name))
    for entry in skip:
        if _looks_number(entry):
            tail = _digits(entry)[-7:]
            if _digits(number).endswith(tail) or (_looks_number(name)
                                                  and _digits(name).endswith(tail)):
                return True
        else:
            want = _words(entry)
            if want and all(w in have for w in want):
                return True
    return False


# --------------------------------------------------------------------------
#   Asking the phone
# --------------------------------------------------------------------------

_WAITERS: dict = {}
_WAIT_LOCK = threading.Lock()


def _publish_default(kind: str, data: dict) -> None:
    from jarvis_events import BUS
    BUS.publish(kind, data)


def _phone_ready() -> tuple:
    """(ready, why). The same check a text being sent makes (jarvis_handsfree)."""
    try:
        import jarvis_handsfree
        ready, why = jarvis_handsfree._phone_ready()
    except Exception:
        return True, ""          # not known: ask, and let the wait say
    if ready:
        return True, ""
    return False, str(why).replace("send a text from it", "read your texts") \
        .replace("nothing was sent", "nothing was read")


#: Words that say nothing about what a text is about. The phone has the same list.
_FILLER = frozenset("a an the my our your his her their this that these those any some about of for to "
                    "from and or with on in at is it".split())


#: "check my texts for anything new" is asking to read them, not searching for a topic.
_VAGUE = frozenset("new anything something ones updates news today yesterday recently lately".split())


def topic_words(about: str) -> list:
    """The words a searched-for text has to hold."""
    return [w for w in _words(about) if w not in _FILLER]


def mentions(body: str, about: str) -> bool:
    """Every topic word is in the text. A word of four letters or more also matches the start
    of a longer one ("appointment" finds "appointments"). The phone's rule: PhoneTexts.kt."""
    have = _words(body)
    want = topic_words(about)
    return bool(want) and all(any(h == w or (len(w) >= 4 and h.startswith(w)) for h in have) for w in want)


def fetch(*, since: float = 0.0, contact: str = "", about: str = "", oldest: bool = False,
          publish: Optional[Callable] = None, ready: Optional[Callable] = None,
          wait: float = WAIT_SECONDS) -> dict:
    """Ask the phone once. {"ok": True, "messages": [...]} or {"ok": False,
    "why": a plain sentence}. Never raises."""
    doc = load()
    if doc["paused"]:
        return {"ok": False, "why": PAUSED_SAID}
    ok, why = (ready or _phone_ready)()
    if not ok:
        return {"ok": False, "why": why}
    rid = uuid.uuid4().hex[:16]
    done = threading.Event()
    with _WAIT_LOCK:
        _WAITERS[rid] = [done, None]
    try:
        (publish or _publish_default)(EVENT, {
            "id": rid, "since": float(since), "limit": MAX_MESSAGES,
            "contact": contact[:MAX_NAME_CHARS], "about": about[:MAX_TOPIC_CHARS], "oldest": oldest,
            "skip": doc["skip"],
            "expires": time.time() + wait + 60.0})
        done.wait(wait)
    except Exception as exc:                                # noqa: BLE001
        return {"ok": False, "why": f"Your phone could not be reached "
                                    f"({type(exc).__name__}), so nothing was read."}
    finally:
        with _WAIT_LOCK:
            out = _WAITERS.pop(rid, [None, None])[1]
    return out or {"ok": False, "why": NO_ANSWER}


def _plain(s, limit: int) -> str:
    """One line of outside text: codes and sign-in links hidden, chat markers
    and invisible characters removed, cut to `limit`."""
    text = str(s or "")
    try:
        import jarvis_mail_mask as MASK
        text = MASK.hide(text)
    except Exception:
        text = "[not shown: jarvis_mail_mask.py is missing on this PC]" if text else ""
    try:
        import jarvis_agent
        text = jarvis_agent.strip_chat_markers(text)
    except Exception:
        pass
    try:
        import jarvis_content_risk
        text = jarvis_content_risk.normalise(text).text
    except Exception:
        pass
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "\u2026"


def phone_answer(body) -> tuple:
    """POST /api/phone/texts {id, ok, why, messages:[{from, number, body, at,
    out}]}. Only an id this process is waiting on is taken."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "send one JSON object"}
    rid = str(body.get("id") or "")
    with _WAIT_LOCK:
        waiting = _WAITERS.get(rid)
    if waiting is None:
        return 404, {"ok": False, "error": NOBODY_WAITING}
    if body.get("ok") is not True:
        why = str(body.get("why") or "")
        waiting[1] = {"ok": False, "why": OFF_ON_PHONE if why in ("off", "permission")
                      else "Your phone couldn't read the texts, so nothing was shown."}
    else:
        skip = load()["skip"]
        rows = []
        for m in (body.get("messages") or [])[:MAX_MESSAGES]:
            if not isinstance(m, dict):
                continue
            name = _plain(m.get("from"), MAX_NAME_CHARS)
            number = str(m.get("number") or "")[:40]
            if skipped(name, number, skip):
                continue
            try:
                at = float(m.get("at") or 0.0)
            except (TypeError, ValueError):
                at = 0.0
            rows.append({"from": name or "Unknown number", "number": number,
                         "body": _plain(m.get("body"), MAX_BODY_CHARS),
                         "at": at, "out": m.get("out") is True})
        rows.sort(key=lambda r: r["at"])
        # "searched": the phone looked through its whole store for the topic itself.
        # "oldest": the phone sent the OLDEST texts after `since`, for the search copy.
        waiting[1] = {"ok": True, "messages": rows, "searched": body.get("searched") is True,
                      "oldest": body.get("oldest") is True}
    waiting[0].set()
    return 200, {"ok": True}


# --------------------------------------------------------------------------
#   The schedule
# --------------------------------------------------------------------------

def _sched(sched=None):
    if sched is not None:
        return sched
    import jarvis_schedule
    return jarvis_schedule.get()


def check(*, fetcher: Optional[Callable] = None, tell: Optional[Callable] = None,
          now: Optional[float] = None) -> str:
    """One scheduled run: read what arrived since the last one, and say who.
    Returns the note kept under the job."""
    now = time.time() if now is None else now
    doc = load()
    since = doc["checked"] or now - 24 * 3600
    got = (fetcher or fetch)(since=since)
    if not got.get("ok"):
        note = f"Not read: {got.get('why', '')}"
        _save(note=note[:200])
        return note
    new = [m for m in got["messages"] if not m["out"] and m["at"] > since]
    _save(checked=now, note=f"{len(new)} new at the last check.")
    if new:
        counts: dict = {}
        for m in new:
            counts[m["from"]] = counts.get(m["from"], 0) + 1
        who = ", ".join(f"{n} from {name}" for name, n in
                        sorted(counts.items(), key=lambda kv: -kv[1])[:5])
        words = (f"New texts: {who}. Say \"read my texts\" to see them.")
        if tell is None:
            import jarvis_schedule
            tell = jarvis_schedule.tell
        tell(words)
    return load()["note"]


def _on_fire(job_id: str) -> None:
    check()


def _note(job_id: str) -> str:
    return load()["note"]


def _card(rule: dict, text: str, now: float) -> str:
    import jarvis_schedule as S
    return "\n".join([f"Read your new texts {S.rule_words(rule)}?", ""] + list(CARD_NOTE))


def register() -> None:
    import jarvis_schedule as S
    S.register_kind(KIND, "text check", "Atlas: checking your texts.", has_text=False,
                    owner_listed=True, repeatable=True, silent=True, on_fire=_on_fire,
                    note=_note, card=_card, what="read new texts")


try:                                    # jarvis_schedule.KIND_MODULES imports us
    register()
except Exception:                       # noqa: BLE001 - no scheduler, no schedule
    pass


def schedule_jobs(sched=None) -> list:
    return _sched(sched).jobs_of(KIND)


def stop_schedule(sched=None) -> int:
    s = _sched(sched)
    ids = s.jobs_of(KIND)
    for jid in ids:
        s.delete(jid)
    return len(ids)


def set_schedule(rule: dict, sched=None) -> str:
    """Replace any text check with `rule`. ONE approval card."""
    s = _sched(sched)
    stop_schedule(s)
    job = s.add_repeat(KIND, rule, "", source="chat")
    import jarvis_schedule as S
    words = S.rule_words(job.get("rule") or rule) if isinstance(job, dict) else ""
    return (f"Approve the card and I'll read your new texts {words or 'on that schedule'}. "
            "The notice only says who texted.").replace("  ", " ")


# --------------------------------------------------------------------------
#   The owner's words (chat and Atlas Live)
# --------------------------------------------------------------------------

_TEXTS = r"(?:texts?|text messages?|sms(?: messages)?)"
_LEAD = re.compile(r"^(?:(?:hey |ok |okay )?atlas[, ]+)?(?:please |can you |could you |would you )*",
                   re.I)
_TAIL = re.compile(r"(?:[ ,]+(?:please|for me|thanks|thank you))+$", re.I)


def _clean(text) -> str:
    s = " ".join(str(text or "").replace("\u2019", "'").split()).strip(" .!?")
    s = _LEAD.sub("", s)
    return _TAIL.sub("", s).strip(" .!?")


def _who(s: Optional[str]) -> str:
    w = (s or "").strip(" .!?")
    w = re.sub(r"(?i)\s+(?:today|yesterday|recently|lately|last night|this week)$", "", w)
    w = re.sub(r"(?i)'s$", "", w)
    w = re.sub(r"(?i)^(?:my )", "", w)
    return w[:MAX_NAME_CHARS]


_NOBODY = {"", "me", "anyone", "anybody", "someone", "somebody", "i", "it", "that"}


def parse(text) -> Optional[tuple]:
    """(what, value) for a sentence about your texts, or None."""
    s = _clean(text)
    if not s or len(s) > 200:
        return None
    low = s.lower()
    if not re.search(r"\b(?:texts?|text messages?|texted|texting|sms|smsed)\b", low) \
            and "skip list" not in low:
        return None
    f = re.fullmatch

    # -- stop, skip, allow again ------------------------------------------
    m = f(rf"(?i)(?:don'?t|do not|never|stop) (?:read(?:ing)?|show(?:ing)?|check(?:ing)?) "
          rf"(?:my |any |the )?{_TEXTS} (?:from|to|with) (.+)", s) \
        or f(rf"(?i)(?:skip|leave out|ignore) (?:my )?{_TEXTS} (?:from|to|with) (.+)", s) \
        or f(rf"(?i)(?:skip|leave out|ignore) (.+?)'s {_TEXTS}", s)
    if m:
        who = _who(m.group(1))
        return ("skip", who) if who.lower() not in _NOBODY else None
    m = f(rf"(?i)(?:start |you can )?read(?:ing)? (?:my )?{_TEXTS} (?:from|with) (.+?) again", s) \
        or f(rf"(?i)stop (?:skipping|ignoring) (.+?)(?:'s)?(?: {_TEXTS})?", s)
    if m:
        return ("unskip", _who(m.group(1)))
    if f(rf"(?i)(?:whose|which)(?: people'?s?)? {_TEXTS} (?:do|are) you (?:skip|skipping|ignor)\w*", s) \
            or f(r"(?i)(?:show |read |what'?s on |who'?s on |who is on )?(?:my |the )?(?:text(?:s|ing)? )?skip list", s):
        return ("list", "")

    # -- the schedule ------------------------------------------------------
    # "Stop CHECKING" ends the schedule; "stop READING" (below) ends reading.
    if f(rf"(?i)(?:don'?t|do not|never|stop|quit|cancel) (?:automatically )?(?:check(?:ing)?|reread(?:ing)?) "
         rf"(?:my )?(?:new )?{_TEXTS}(?: on a schedule| automatically| every .+| anymore| any more)?", s) \
            or f(rf"(?i)(?:stop|quit) reading (?:my )?(?:new )?{_TEXTS} (?:on a schedule|automatically|every .+)", s) \
            or f(r"(?i)(?:stop|cancel|turn off) (?:the |my )?(?:scheduled )?text (?:check(?:s|ing)?|schedule)", s):
        return ("unschedule", "")
    m = f(rf"(?i)(?:check|read|reread|look at) (?:my |for )?(?:new )?{_TEXTS} "
          rf"(?:every (?:(\d{{1,2}}) )?hours?|(hourly))", s)
    if m:
        n = int(m.group(1) or 1)
        if not 1 <= n <= 24:
            return ("badtime", "")
        return ("schedule", {"every": "day", "at": "09:00"} if n == 24
                else {"every": "hours", "hours": n})
    m = f(rf"(?i)(?:check|read|reread|look at) (?:my |for )?(?:new )?{_TEXTS} "
          rf"(?:every ?(?:day|morning|evening|night)|daily)(?: at (\d{{1,2}})(?:[:.](\d\d))?\s*(am|pm|a\.m\.|p\.m\.)?)?", s)
    if m:
        hour, minute, half = m.group(1), m.group(2), (m.group(3) or "").lower().replace(".", "")
        if hour is None:
            h, mi = (18, 0) if re.search(r"(?i)evening|night", s) else (9, 0)
        else:
            h, mi = int(hour), int(minute or 0)
            if half == "pm" and h < 12:
                h += 12
            elif half == "am" and h == 12:
                h = 0
        if h > 23 or mi > 59:
            return ("badtime", "")
        return ("schedule", {"every": "day", "at": f"{h:02d}:{mi:02d}"})

    # -- off and on, as a whole -------------------------------------------
    if f(rf"(?i)(?:don'?t|do not|never|stop) read(?:ing)? my {_TEXTS}(?: anymore| any more| at all)?", s):
        return ("pause", "")
    if f(rf"(?i)(?:you can |start |you may )(?:read|reading|check) my {_TEXTS}(?: again)?", s):
        return ("resume", "")

    # -- searching by topic --------------------------------------------------
    m = f(rf"(?i)(?:search|look through|go through|check)(?: through)?(?: my| the)? {_TEXTS}"
          rf"(?: (?:from|with) (?P<who>.+?))? (?:for|about) (?P<about>.+)", s) \
        or f(rf"(?i)(?:find|show me|read me|read|show|list)(?: me)?(?: my| the| any| all)? {_TEXTS}"
             rf"(?: (?:from|with) (?P<who>.+?))? (?:about|that mention(?:s)?|mentioning|where .+ mentioned) "
             rf"(?P<about>.+)", s) \
        or f(rf"(?i)(?:do i have |have i got |are there |is there |did i get )?(?:any )?{_TEXTS}"
             rf"(?: (?:from|with) (?P<who>.+?))? (?:about|mentioning) (?P<about>.+)", s) \
        or f(rf"(?i)(?:which|what) {_TEXTS} mention (?P<about>.+)", s) \
        or f(r"(?i)(?:did|has) (?P<who>.+?) (?:text|texted)(?: me)? about (?P<about>.+)", s) \
        or f(r"(?i)what (?:did|has) (?P<who>.+?) (?:text|texted|say in (?:a |their |his |her )?texts?)(?: me)? "
             r"about (?P<about>.+)", s)
    if m:
        got = m.groupdict()
        who = _who(got.get("who"))
        about = got["about"].strip(" .!?\"'")[:MAX_TOPIC_CHARS]
        who = "" if who.lower() in _NOBODY else who
        words = topic_words(about)
        if words:
            return ("read", who) if set(words) <= _VAGUE else ("search", (about, who))

    # -- reading -----------------------------------------------------------
    m = f(rf"(?i)(?:read|show|check|list|summari[sz]e|catch me up on|go through)(?: me)?"
          rf"(?: my| the| any)?(?: new| latest| recent| unread| last)? {_TEXTS}"
          rf"(?: (?:from|with) (.+?))?(?: today)?", s) \
        or f(rf"(?i)(?:do i have |have i got |are there |is there |did i get |have i had )?"
             rf"(?:any )?(?:new )?{_TEXTS}(?: from (.+?))?(?: today)?", s) \
        or f(rf"(?i)what(?:'s| is) in my {_TEXTS}()", s) \
        or f(r"(?i)who(?:'s| has)? texted me()(?: today| recently| lately)?", s)
    if m:
        return ("read", _who(m.group(1)) if m.lastindex else "")
    m = f(r"(?i)what (?:did|has) (.+?) (?:text|texted)(?: me)?(?: today| yesterday| last| back)?", s) \
        or f(r"(?i)(?:did|has) (.+?) (?:text|texted)(?: me)?(?: back| today| yet| recently)?", s)
    if m:
        who = _who(m.group(1))
        return ("read", "" if who.lower() in _NOBODY else who)
    return None


OLD_PHONE = ("Your phone's Atlas is older than this, so I could only look through your newest "
             "texts. Update Atlas on the phone to search all of them.")


def found(rows: list, about: str, contact: str = "", *, searched: bool = True,
          now: Optional[float] = None) -> str:
    """The answer to "find texts about ...": the matching texts, quoted."""
    rows = [m for m in rows if mentions(m["body"], about)]
    if contact:
        rows = [m for m in rows if skipped(m["from"], m["number"], [contact])]
    who = f" with {contact}" if contact else ""
    tail = "" if searched else "\n" + OLD_PHONE
    if not rows:
        return (f"I found no texts{who} mentioning \"{about}\". I can only see ordinary text messages, "
                f"not chat apps.{tail}")
    return listing(rows, "", now=now, head=f"Texts{who} mentioning \"{about}\"") + tail


def listing(rows: list, contact: str = "", *, head: str = "", now: Optional[float] = None) -> str:
    """The answer to "read my texts": newest last, the words quoted."""
    now = time.time() if now is None else now
    if contact:
        rows = [m for m in rows if skipped(m["from"], m["number"], [contact])]
    if not rows:
        return (f"No texts from {contact} came back." if contact
                else "No texts came back from your phone.")
    shown = rows[-SHOWN:]
    import jarvis_schedule as S
    lines = []
    for m in shown:
        when = S.when_words(m["at"], now) if m["at"] else "time unknown"
        who = f"You to {m['from']}" if m["out"] else m["from"]
        lines.append(f"- {who}, {when}: \"{m['body']}\"")
    head = head or (f"Your newest texts with {contact}" if contact else "Your newest texts")
    if len(rows) > len(shown):
        head += f" ({len(shown)} of {len(rows)} shown)"
    return head + ":\n" + "\n".join(lines)


def answer(text, *, sched=None, private: bool = False,
           fetcher: Optional[Callable] = None) -> Optional[tuple]:
    """(reply, read_outside) for a sentence about your texts, or None when it
    is not one. `read_outside` is True only when the reply quotes texts."""
    got = parse(text)
    if got is None:
        return None
    what, value = got
    if what == "read":
        out = (fetcher or fetch)(contact=value)
        if not out.get("ok"):
            return out.get("why") or NO_ANSWER, False
        return listing(out["messages"], value), True
    if what == "search":
        about, who = value
        out = (fetcher or fetch)(contact=who, about=about)
        if not out.get("ok"):
            return out.get("why") or NO_ANSWER, False
        return found(out["messages"], about, who, searched=out.get("searched", False)), True
    if what == "list":
        doc = load()
        if not doc["skip"]:
            return "You aren't skipping anyone's texts.", False
        return "You're skipping texts from: " + ", ".join(doc["skip"]) + ".", False
    if private:
        return PRIVATE_SAID, False
    if what == "skip":
        doc = load()
        if value.casefold() in (s.casefold() for s in doc["skip"]):
            return f"I already skip texts from {value}.", False
        if len(doc["skip"]) >= MAX_SKIP:
            return "Your skip list is full, so nothing changed.", False
        _save(skip=doc["skip"] + [value])
        return f"Done. Texts from {value} will be left out.", False
    if what == "unskip":
        doc = load()
        keep = [s for s in doc["skip"] if _words(s) != _words(value)]
        if len(keep) == len(doc["skip"]):
            return f"{value} isn't on your skip list.", False
        _save(skip=keep)
        return f"Done. I'll read texts from {value} again.", False
    if what == "pause":
        _save(paused=True)
        stopped = stop_schedule(sched)
        more = " The scheduled check is off too." if stopped else ""
        return ("Done. I won't read your texts until you say \"you can read my texts "
                "again\"." + more), False
    if what == "resume":
        _save(paused=False)
        return ("Okay, I can read your texts again when you ask. Your phone's Reading texts "
                "switch still has to be on."), False
    if what == "unschedule":
        n = stop_schedule(sched)
        return ("Done. I've stopped checking your texts on a schedule." if n
                else "There's no scheduled text check to stop."), False
    if what == "badtime":
        return ("Pick a time like \"every 3 hours\" or \"every day at 6pm\". Nothing "
                "changed."), False
    if what == "schedule":
        if load()["paused"]:
            return PAUSED_SAID, False
        try:
            return set_schedule(value, sched), False
        except (ValueError, OverflowError) as exc:
            return f"That schedule couldn't be set: {exc}.", False
    return None


# --------------------------------------------------------------------------
#   The routes (answered through jarvis_brain_reads, so no new patch)
# --------------------------------------------------------------------------

def view(sched=None) -> dict:
    """GET /api/texts: what both apps show. No message is ever in it."""
    doc = load()
    words = []
    try:
        s = _sched(sched)
        for jid in s.jobs_of(KIND):
            job = s.job(jid)
            if job:
                import jarvis_schedule as S
                state = " (waiting for your approval card)" if job.get("state") == "waiting" else ""
                words.append(S.rule_words(job.get("rule")) + state)
    except Exception:                                      # noqa: BLE001
        pass
    return {"ok": True, "skip": doc["skip"], "paused": doc["paused"],
            "schedule": "; ".join(words), "note": doc["note"]}
