"""
jarvis_index.py - a search copy of your email, calendar and texts that only
reads what changed (2026-12-27).

NEW MODULE, shipped whole. Three more sources of the reading log
(jarvis_reading_log), each OFF until the owner switches it on with one card.
Files are not here: "Folders Jarvis may look in" already keeps its own word
index that re-reads only changed files (jarvis_documents).

WHAT IT IS, IN PLAIN WORDS
A sealed list on this PC of your emails' words, your coming events and your
texts, so "find emails about the dentist" answers from the list instead of
going back to the mailbox or the phone for everything. Each look takes only
what is new or changed, and a deleted email or event leaves the list.

WHAT EACH ONE READS
  * Email - the mailbox already set up for reading, marked as unread stays
    unread (PEEK), never an attachment. The text of each message, hidden codes,
    passwords, keys and card numbers taken out, cut at about 4,000 characters.
    A message deleted from the mailbox leaves the list at the next look.
  * Calendar - the next year of the Atlas calendar, and of Google Calendar (or
    the private link) if connected. Titles, places, times.
  * Texts - only when "Read your text messages" is on, only what arrived since
    the last look, with the phone's own skip list and code hiding. A text
    deleted on the phone stays here until "Forget".

OTHER PEOPLE'S WORDS. Email and text words are outside text: never learned as
facts about the owner, never put into memory or chat recall, never acted on.
An answer that quotes them marks the chat as having read outside text, so it
stays on this PC.

NEVER A CLOUD MODEL. No model reads these items at all. Finding is plain word
matching on this PC.
"""
from __future__ import annotations

import email
import json
import os
import threading
import time
import uuid
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, Optional

import jarvis_reading_log as RL
import jarvis_texts as TX

MAIL, CALENDAR, TEXTS = "mail-index", "calendar-index", "texts-index"
ACTION = "search_index_on"
#: One constant reader: no model reads anything here, so nothing is ever "older".
READER = "words1"
KEYS = {MAIL: "mail", CALENDAR: "calendar", TEXTS: "texts"}

MAIL_PER_RUN = 300
TEXT_BATCHES = 40
CAL_DAYS = 365
FETCH_BYTES = 120_000
BODY_CHARS = 3800
SHOWN = 8
SNIPPET = 180

_WHAT = {
    MAIL: ("keep a searchable copy of your email on this PC",
           "Let Atlas keep a searchable copy of your email on this PC? It reads the mailbox already "
           "set up for reading, each message's sender, subject, date and text (codes, passwords and "
           "card numbers hidden), never attachments, and marks nothing as read. Only new messages "
           "are read after the first copy, and deleted ones leave the copy. It is locked on this PC "
           "and no AI model, local or cloud, reads it. You can forget it or turn it off any time."),
    CALENDAR: ("keep a searchable copy of your calendar on this PC",
               "Let Atlas keep a searchable copy of your coming year of events (the Atlas calendar, "
               "and Google Calendar if it is connected) on this PC? It is locked on this PC. You can "
               "forget it or turn it off any time."),
    TEXTS: ("keep a searchable copy of your texts on this PC",
            "Let Atlas keep a searchable copy of your text messages on this PC? It takes new texts "
            "from your phone, which must have \"Read your text messages\" on. Your skip list and "
            "code hiding still apply. They are other people's words: Atlas never learns them as "
            "facts about you and never acts on them. It is locked on this PC. A text you delete on "
            "the phone stays in the copy until you press Forget."),
}

_LOCK = threading.RLock()
_PENDING: dict = {}
_WITHDRAWN: set = set()


class IndexError_(RuntimeError):
    """A plain reason."""


# --------------------------------------------------------------------------
#   Settings
# --------------------------------------------------------------------------

def _file(path: Optional[Path] = None) -> Path:
    return Path(path) if path else TX._config_dir() / "search-index.json"


def load(path: Optional[Path] = None) -> dict:
    try:
        raw = json.loads(_file(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    raw = raw if isinstance(raw, dict) else {}
    looked = raw.get("looked") if isinstance(raw.get("looked"), dict) else {}
    return {"mail": raw.get("mail") is True, "calendar": raw.get("calendar") is True,
            "texts": raw.get("texts") is True,
            "looked": {k: float(v) for k, v in looked.items() if isinstance(v, (int, float))}}


def _change(fn: Callable[[dict], None], path: Optional[Path] = None) -> None:
    with _LOCK:
        doc = load(path)
        fn(doc)
        p = _file(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(doc), encoding="utf-8")
        os.replace(tmp, p)


def enabled(source: str, path: Optional[Path] = None) -> bool:
    return load(path)[KEYS[source]]


def _tier_of(action: str) -> str:
    import jarvis_chat_notes as CN
    return CN._tier(action)


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_chat_notes as CN
    return CN._gate(action, detail, prompt)


def _decide(pid: str, source: str, *, gate, tier_of, path) -> None:
    what, card = _WHAT[source]
    try:
        v = gate(ACTION, {"text": card, "what": what, "leaves_this_pc": False}, card)
        allowed = (getattr(v, "allowed", False) is True and getattr(v, "tier", "") == "ask"
                   and getattr(v, "outcome", None) in (None, "approved") and tier_of(ACTION) == "ask")
    except Exception:                                         # noqa: BLE001 - no card, no yes
        allowed = False
    with _LOCK:
        if allowed and pid not in _WITHDRAWN:
            _change(lambda d: d.__setitem__(KEYS[source], True), path)
        _PENDING.pop(pid, None)
        _WITHDRAWN.discard(pid)


def set_enabled(source: str, on: bool, *, gate=None, tier_of=None, path=None,
                spawn: bool = True) -> dict:
    """OFF at once. ON raises ONE approval card. {"ok", "on", "waiting", "words"}."""
    label = _LABEL[source]
    tier_of = tier_of or _tier_of
    if not on:
        with _LOCK:
            _WITHDRAWN.update(p for p, s in _PENDING.items() if s == source)
            for p in [p for p, s in _PENDING.items() if s == source]:
                _PENDING.pop(p)
            _change(lambda d: d.__setitem__(KEYS[source], False), path)
        return {"ok": True, "on": False, "waiting": False,
                "words": f"{label} is off. The copy is kept until you press Forget."}
    if enabled(source, path):
        return {"ok": True, "on": True, "waiting": False, "words": f"{label} is already on."}
    if tier_of(ACTION) != "ask":
        return {"ok": False, "on": False, "waiting": False,
                "words": f"{ACTION} must be \"ask\" in jarvis-framework.toml, so it was not turned on."}
    with _LOCK:
        if source not in _PENDING.values():
            pid = uuid.uuid4().hex
            _PENDING[pid] = source
            run_ = lambda: _decide(pid, source, gate=gate or _gate, tier_of=tier_of, path=path)  # noqa: E731
            if spawn:
                threading.Thread(target=run_, daemon=True).start()
            else:
                run_()
    now = enabled(source, path)
    return {"ok": True, "on": now, "waiting": not now,
            "words": f"{label} is on." if now else
                     "I put an approval card up. Nothing is copied until you say yes."}


# --------------------------------------------------------------------------
#   Cleaning outside text
# --------------------------------------------------------------------------

class _Strip(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.out.append(data)


def body_text(msg) -> str:
    """The first text/plain part, else the first HTML part as plain words.
    Attachments are never read."""
    parts = msg.walk() if msg.is_multipart() else [msg]
    html = ""
    for part in parts:
        kind = part.get_content_type()
        if kind not in ("text/plain", "text/html") or "attachment" in str(
                part.get("Content-Disposition") or "").lower():
            continue
        try:
            raw = part.get_payload(decode=True) or b""
            text = raw.decode(part.get_content_charset() or "utf-8", errors="replace")
        except (LookupError, ValueError):
            text = raw.decode("utf-8", errors="replace")
        if kind == "text/plain" and text.strip():
            return text
        html = html or text
    if not html:
        return ""
    s = _Strip()
    s.feed(html)
    return " ".join(s.out)


def clean(text: str, subject: str = "") -> str:
    """Email words made safe to keep: the project's own tricks removed, codes,
    sign-in links, passwords, keys and card numbers hidden. "" when it cannot be
    checked - nothing is kept then."""
    import jarvis_email
    import jarvis_mail_mask
    import jarvis_secrets
    text = " ".join(jarvis_email._outside_plain(text).split())
    text = text[:BODY_CHARS * 2]
    step = jarvis_mail_mask.MAX_CHARS - 100
    pieces = []
    while text:
        cut = text.rfind(" ", 0, step) if len(text) > step else len(text)
        cut = cut if cut > 0 else step
        pieces.append(jarvis_mail_mask.hide(text[:cut], subject=subject))
        text = text[cut:].lstrip()
    try:
        return jarvis_secrets.redact_text(" ".join(pieces))[0][:BODY_CHARS]
    except jarvis_secrets.Unchecked:
        return ""


def read_message(raw: bytes) -> dict:
    """{"from", "subject", "at", "text"} of one message."""
    import jarvis_email
    msg = email.message_from_bytes(raw)
    sender = jarvis_email._hide(jarvis_email._decode(msg.get("From")))
    subject = jarvis_email._hide(jarvis_email._decode(msg.get("Subject")))
    try:
        at = email.utils.parsedate_to_datetime(msg.get("Date")).timestamp()
    except Exception:                                         # noqa: BLE001 - no usable date
        at = 0.0
    return {"from": sender[:200], "subject": subject[:200], "at": at,
            "text": clean(body_text(msg), subject)}


# --------------------------------------------------------------------------
#   One look at each source
# --------------------------------------------------------------------------

_running: set = set()


class _Once:
    """One run of a source at a time."""

    def __init__(self, source: str):
        self.source = source

    def __enter__(self):
        with _LOCK:
            self.mine = self.source not in _running
            _running.add(self.source)
        return self.mine

    def __exit__(self, *_):
        if self.mine:
            with _LOCK:
                _running.discard(self.source)
        return False


def _done(source: str, path, now: float) -> None:
    _change(lambda d: d["looked"].__setitem__(KEYS[source], now), path)


def _open_box():
    import jarvis_email
    p = jarvis_email.plan(1, unread_only=False)
    return jarvis_email.Box(p)


def may_read_mail(owner_asked: bool, *, gate=None, tier_of=None) -> str:
    """"" when the mailbox may be read now, else why not (the email_read setting)."""
    tier = (tier_of or _tier_of)("email_read")
    if tier != "auto" and not owner_asked:
        return ("Your settings ask before each email read, so Atlas copies mail only when you "
                "press Look now." if tier == "ask" else "Your settings do not let Atlas read email.")
    card = "Jarvis would like to read the new messages in your mailbox for your email search copy."
    try:
        v = (gate or _gate)("email_read", {"text": card, "what": "read your new email",
                                           "leaves_this_pc": False}, card)
    except Exception as exc:                                  # noqa: BLE001 - no answer, no read
        return f"The email read could not be asked for ({type(exc).__name__})."
    return "" if getattr(v, "allowed", False) is True else "The email read was not allowed."


def run_mail(redo: bool = False, stop: Optional[Callable] = None, redo_limit: int = 0, *,
             log=None, box: Optional[Callable] = None, path=None, gate=None, tier_of=None,
             now: Optional[float] = None) -> dict:
    out = {"read": 0, "removed": 0, "failed": 0, "note": ""}
    if not enabled(MAIL, path):
        return out
    with _Once(MAIL) as mine:
        if not mine:
            return dict(out, note="already reading")
        why = may_read_mail(redo_limit == 0, gate=gate, tier_of=tier_of)
        if why:
            return dict(out, note=why)
        try:
            log = log or RL.get_log()
            now = time.time() if now is None else now
            with (box or _open_box)() as mail:
                here = {f"{mail.validity}:{u}": u for u in mail.uids()}
                plan = log.plan(MAIL, {i: (0, 0) for i in here}, reader=READER,
                                fingerprint=lambda item: log.content_print(item.encode("utf-8")))
                out["removed"] = len(plan.gone)
                settings = RL.load()
                todo = sorted(plan.todo, key=lambda t: -int(here[t[0]]))     # newest first
                for item, _why, fp in todo[:MAIL_PER_RUN]:
                    if (stop is not None and stop()) or not enabled(MAIL, path):
                        break
                    raw = mail.fetch_full(here[item], FETCH_BYTES)
                    if raw is None:
                        log.note_failed(MAIL, item, fp=fp, size=0, mtime_ns=0,
                                        why="the mail server did not send it", reader=READER)
                        out["failed"] += 1
                        continue
                    m = read_message(raw)
                    if _left_out_sender(m["from"], settings):
                        m = {"from": "", "subject": "", "at": 0.0, "text": ""}
                    log.note_read(MAIL, item, fp=fp, size=0, mtime_ns=0, made=m["text"], reader=READER,
                                  extra={"from": m["from"], "subject": m["subject"], "at": m["at"],
                                         "uid": int(here[item])})
                    out["read"] += 1
                out["left"] = max(0, len(todo) - MAIL_PER_RUN)
            _done(MAIL, path, now)
            return out
        except RL.LogError as exc:
            return dict(out, note=str(exc))
        except Exception as exc:                              # noqa: BLE001 - a mail server error
            return dict(out, note=f"The mailbox could not be read ({type(exc).__name__}).")


def _left_out_sender(sender: str, doc: dict) -> bool:
    low = str(sender or "").lower()
    return any(f.lower() in low for f in doc["leave_out"].get(MAIL, []) if f)


def _calendar_events() -> tuple:
    """([events], complete). Each {"key", "title", "start", "where", "notes"}.
    complete=False when a source could not be read, so nothing is removed."""
    events, complete = [], True
    try:
        import jarvis_local_calendar as LC
        got = LC.list_events(CAL_DAYS)
        if not got.get("on", True):
            got = {"events": []}
        elif got.get("available") is False:
            complete = False
        for e in got.get("events") or []:
            start = f"{e.get('date')}" + (f" {e['time']}" if e.get("time") else "")
            events.append({"key": f"atlas:{e.get('id')}:{start}", "title": e.get("title") or "",
                           "start": start, "where": e.get("place") or "", "notes": e.get("notes") or ""})
    except Exception:                                         # noqa: BLE001
        complete = False
    try:
        import jarvis_google_calendar as GC
        if GC.mode() != "off":
            got = GC.list_events(CAL_DAYS)
            if not got.get("ok"):
                complete = False
            for e in got.get("events") or []:
                events.append({"key": f"google:{e.get('id')}:{e.get('start')}",
                               "title": e.get("summary") or "", "start": str(e.get("start") or ""),
                               "where": e.get("where") or "", "notes": ""})
    except Exception:                                         # noqa: BLE001
        complete = False
    return events, complete


def run_calendar(redo: bool = False, stop: Optional[Callable] = None, redo_limit: int = 0, *,
                 log=None, events: Optional[Callable] = None, path=None,
                 now: Optional[float] = None) -> dict:
    out = {"read": 0, "removed": 0, "failed": 0, "note": ""}
    if not enabled(CALENDAR, path):
        return out
    with _Once(CALENDAR) as mine:
        if not mine:
            return dict(out, note="already reading")
        try:
            log = log or RL.get_log()
            found, complete = (events or _calendar_events)()
            words = [w.lower() for w in RL.load()["leave_out"].get(CALENDAR, []) if w]
            by_key = {e["key"]: e for e in found if not any(w in e["title"].lower() for w in words)}
            prints = {k: log.content_print(json.dumps(e, sort_keys=True).encode("utf-8"))
                      for k, e in by_key.items()}
            # An event has no size or change time, so its fingerprint stands in:
            # the number changes exactly when its words do.
            present = {k: (0, int(fp[:12], 16)) for k, fp in prints.items()}
            plan = log.plan(CALENDAR, present, fingerprint=prints.__getitem__, reader=READER,
                            complete=complete)
            out["removed"] = len(plan.gone)
            for key, _why, fp in plan.todo:
                if stop is not None and stop():
                    break
                e = by_key[key]
                size, mtime_ns = present[key]
                log.note_read(CALENDAR, key, fp=fp, size=size, mtime_ns=mtime_ns,
                              made=f"{e['title']} {e['where']} {e['notes']}".strip(), reader=READER,
                              extra={"title": e["title"], "start": e["start"], "where": e["where"]})
                out["read"] += 1
            if not complete:
                out["note"] = "One calendar could not be read, so nothing was removed."
            _done(CALENDAR, path, time.time() if now is None else now)
            return out
        except RL.LogError as exc:
            return dict(out, note=str(exc))


def run_texts(redo: bool = False, stop: Optional[Callable] = None, redo_limit: int = 0, *,
              log=None, fetcher: Optional[Callable] = None, path=None,
              now: Optional[float] = None) -> dict:
    out = {"read": 0, "removed": 0, "failed": 0, "note": ""}
    if not enabled(TEXTS, path):
        return out
    with _Once(TEXTS) as mine:
        if not mine:
            return dict(out, note="already reading")
        try:
            log = log or RL.get_log()
            doc, skip = RL.load(), TX.load()["skip"]
            have = log.entries(TEXTS)
            # People left out since: their texts go (the phone never sends them again).
            drop = {e.item for e in have if _left_out_text(e.extra, doc, skip)}
            if drop:
                log.plan(TEXTS, {e.item: (0, 0) for e in have if e.item not in drop},
                         fingerprint=lambda i: i, reader=READER)
                out["removed"] = len(drop)
            since = max((float(e.extra.get("at") or 0) for e in have if e.item not in drop), default=0.0)
            for _batch in range(TEXT_BATCHES):
                if (stop is not None and stop()) or not enabled(TEXTS, path):
                    break
                got = (fetcher or TX.fetch)(since=since, oldest=True)
                if not got.get("ok"):
                    out["note"] = got.get("why") or TX.NO_ANSWER
                    break
                for m in got["messages"]:
                    extra = {"who": m["from"], "number": m["number"], "at": m["at"], "out": m["out"]}
                    if _left_out_text(extra, doc, skip):
                        continue
                    item = log.content_print(
                        f"{m['number']}|{m['at']}|{m['out']}|{m['body']}".encode("utf-8"))
                    if log.get(TEXTS, item) is None:
                        log.note_read(TEXTS, item, fp=item, size=0, mtime_ns=0, made=m["body"],
                                      reader=READER, extra=extra)
                        out["read"] += 1
                newest = max((m["at"] for m in got["messages"]), default=since)
                if not got.get("oldest"):
                    out["note"] = ("Your phone's Atlas is older than this, so only your newest texts "
                                   "were copied. Update Atlas on the phone.")
                    break
                if len(got["messages"]) < TX.MAX_MESSAGES or newest <= since:
                    break
                since = newest
            _done(TEXTS, path, time.time() if now is None else now)
            return out
        except RL.LogError as exc:
            return dict(out, note=str(exc))


def _left_out_text(extra: dict, doc: dict, skip: list) -> bool:
    names = list(skip) + list(doc["leave_out"].get(TEXTS, []))
    return TX.skipped(str(extra.get("who") or ""), str(extra.get("number") or ""), names)


# --------------------------------------------------------------------------
#   Finding
# --------------------------------------------------------------------------

def _snippet(text: str, about: str) -> str:
    low = text.lower()
    at = min((i for i in (low.find(w) for w in TX.topic_words(about)) if i >= 0), default=0)
    start = max(0, at - 40)
    cut = text[start:start + SNIPPET].strip()
    return ("..." if start else "") + cut + ("..." if start + SNIPPET < len(text) else "")


def matches(source: str, about: str, who: str = "", *, log=None) -> list:
    """Entries holding every topic word, newest first."""
    log = log or RL.get_log()
    doc, skip = RL.load(), TX.load()["skip"]
    out = []
    for e in log.entries(source):
        x = e.extra
        if source == MAIL:
            if _left_out_sender(x.get("from", ""), doc):
                continue
            hay = f"{x.get('from', '')} {x.get('subject', '')} {e.text}"
            if who and who.lower() not in str(x.get("from", "")).lower():
                continue
        elif source == TEXTS:
            if _left_out_text(x, doc, skip):
                continue
            hay = f"{x.get('who', '')} {e.text}"
            if who and not TX.skipped(str(x.get("who") or ""), str(x.get("number") or ""), [who]):
                continue
        else:
            hay = e.text
        if TX.mentions(hay, about):
            out.append(e)
    key = "start" if source == CALENDAR else "at"
    out.sort(key=lambda e: str(e.extra.get(key) or "") if source == CALENDAR
             else float(e.extra.get(key) or 0), reverse=source != CALENDAR)
    return out


def _as_of(source: str, path, now: float) -> str:
    then = load(path)["looked"].get(KEYS[source])
    if not then:
        return "Atlas has not looked yet, so the copy may be empty."
    hours = max(0, int((now - then) / 3600))
    when = "less than an hour ago" if hours < 1 else (
        "1 hour ago" if hours == 1 else f"{hours} hours ago" if hours < 48 else f"{hours // 24} days ago")
    return f"Copy last updated {when}."


def answer_search(source: str, about: str, who: str = "", *, log=None, path=None,
                  now: Optional[float] = None) -> str:
    now = time.time() if now is None else now
    things = {MAIL: "emails", CALENDAR: "events", TEXTS: "texts"}[source]
    rows = matches(source, about, who, log=log)
    tail = _as_of(source, path, now)
    who_words = f" from {who}" if who else ""
    if source == TEXTS:
        tail += " Say \"read my texts\" for the newest."
    if not rows:
        return f"I found no {things}{who_words} mentioning \"{about}\" in your copy. {tail}"
    import jarvis_schedule as S
    lines = []
    for e in rows[:SHOWN]:
        x = e.extra
        if source == MAIL:
            when = S.when_words(x["at"], now) if x.get("at") else "time unknown"
            lines.append(f"- {x.get('from', '')}, {when}: {x.get('subject', '')}. "
                         f"\"{_snippet(e.text, about)}\"")
        elif source == TEXTS:
            when = S.when_words(x["at"], now) if x.get("at") else "time unknown"
            name = x.get("who", "")
            lines.append(f"- {'You to ' + name if x.get('out') else name}, {when}: \"{_snippet(e.text, about)}\"")
        else:
            where = f", {x['where']}" if x.get("where") else ""
            lines.append(f"- {x.get('start', '')}: {x.get('title', '')}{where}")
    head = f"{things.capitalize()}{who_words} mentioning \"{about}\""
    if len(rows) > SHOWN:
        head += f" ({SHOWN} of {len(rows)} shown)"
    return head + ":\n" + "\n".join(lines) + f"\n{tail}"


# --------------------------------------------------------------------------
#   What you can say
# --------------------------------------------------------------------------

_MAILW = r"(?:e-?mails?|mail)"
_CALW = r"(?:calendar|calendar events|events|appointments)"
_ON_OFF = {"email": MAIL, "mail": MAIL, "calendar": CALENDAR, "text": TEXTS, "texts": TEXTS}


def parse(text) -> Optional[tuple]:
    """(what, value) for a sentence about the search copy, or None."""
    import re
    s = TX._LEAD.sub("", str(text or "").strip()).strip().rstrip(".!?").strip()
    s = TX._TAIL.sub("", s)
    f = lambda rx: re.fullmatch(rx, s, re.I)                    # noqa: E731
    m = f(r"(?:turn|switch) (on|off) (?:the |my )?(email|mail|calendar|texts?) "
          r"(?:search(?: copy)?|search index|index)")
    if m:
        return ("set", (_ON_OFF[m.group(2).lower()], m.group(1).lower() == "on"))
    m = f(rf"(?:find|search|show me|list|any|do i have any|are there any)(?: me)?(?: my| the| any)? {_MAILW}"
          rf"(?: (?:from) (?P<who>.+?))? (?:for|about|mentioning|that mention) (?P<about>.+)") \
        or f(rf"(?:which|what) {_MAILW} mentions? (?P<about>.+)") \
        or f(rf"search (?:my |the )?{_MAILW} for (?P<about>.+)")
    if m:
        got = m.groupdict()
        about = got["about"].strip(" .!?\"'")[:80]
        if TX.topic_words(about):
            return ("find", (MAIL, about, TX._who(got.get("who"))))
    m = f(rf"(?:search|look through|check)(?: my| the)? {_CALW} (?:for|about) (?P<about>.+)") \
        or f(rf"find(?: me)?(?: my| the| any)? {_CALW} (?:about|mentioning) (?P<about>.+)")
    if m:
        about = m.group("about").strip(" .!?\"'")[:80]
        if TX.topic_words(about):
            return ("find", (CALENDAR, about, ""))
    return None


def answer(text, *, log=None, path=None, private: bool = False,
           now: Optional[float] = None) -> Optional[tuple]:
    """(reply, read_outside) or None. A search is only taken when that copy is
    on (or has something in it) - otherwise the sentence goes where it went
    before (the live email tool, the phone)."""
    got = parse(text)
    if got is None:
        tx = TX.parse(text)
        if tx is None or tx[0] != "search" or not enabled(TEXTS, path):
            return None
        got = ("find", (TEXTS, tx[1][0], tx[1][1]))
    what, value = got
    if what == "set":
        if private:
            return "That cannot be changed in a private chat.", False
        source, on = value
        return set_enabled(source, on, path=path)["words"], False
    source, about, who = value
    try:
        log = log or RL.get_log()
        if not enabled(source, path):
            return None
        if not log.count(source):
            return None
        words = answer_search(source, about, who, log=log, path=path, now=now)
    except RL.LogError as exc:
        return str(exc), False
    if source != CALENDAR:
        try:
            import jarvis_email
            jarvis_email._latch_taint()
        except Exception:                                     # noqa: BLE001
            pass
    return words, True


# --------------------------------------------------------------------------
#   The reading log's sources
# --------------------------------------------------------------------------

_LABEL = {MAIL: "Email search copy", CALENDAR: "Calendar search copy", TEXTS: "Text search copy"}

RL.register_source(MAIL, _LABEL[MAIL], "emails", run_mail, lambda: enabled(MAIL), None,
                   lambda on: set_enabled(MAIL, on),
                   leave_hint="A sender to leave out, like news@shop.com", leave_item=True)
RL.register_source(CALENDAR, _LABEL[CALENDAR], "events", run_calendar, lambda: enabled(CALENDAR),
                   None, lambda on: set_enabled(CALENDAR, on),
                   leave_hint="A word in the title to leave out, like therapy", leave_item=True)
RL.register_source(TEXTS, _LABEL[TEXTS], "texts", run_texts, lambda: enabled(TEXTS), None,
                   lambda on: set_enabled(TEXTS, on),
                   leave_hint="A name or number to leave out", leave_item=True)
