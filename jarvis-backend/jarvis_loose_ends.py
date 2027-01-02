"""jarvis_loose_ends.py - one quiet list of things that stopped half way.

NEW MODULE, shipped whole (2026-12-24). No patch: the ready plug-in
plugins/ready/loose-ends names it and install() wraps the handler the way
jarvis_promise.install does. docs/JARVIS-API.md, "Loose ends".

THE OWNER'S CHOICES (2026-12-24, design atlas-loose-ends-2026-12-24.md):
"sure things only" by default with "also include guesses" as an option; items
fade after 2 weeks and are deleted after 90 days, both changeable.

YOU LOOK; IT DOES NOT KNOCK. Nothing here is pushed, spoken on its own, put
in the briefing or counted against the one-a-day offer. Nothing here runs,
approves or changes anything outside its own list: it reads records other
modules already keep, and a button only hands the apps a sentence the owner
can send themselves.

WHAT IS ON IT (first slice)
  cards   approval cards that timed out (the gate's history: the card's title
          and time, never its detail)
  jobs    jobs that failed (jarvis_jobs)
  setups  the setup questions, started and not finished (jarvis_setup)
  goals   active goals with no movement (jarvis_goals' own briefing rule)
  asked   A GUESS, only with "also include guesses": a saved chat that stops
          on a question from Atlas (plain code, this PC's own history;
          sensitive ones are left out, private and temporary chats are never
          kept so are never read)
FROM YOUR CHATS (2026-12-26). Two more, both OFF until switched on:
  meant       things the owner said they would do ("I need to email Sam"),
              read from their own typed or spoken lines only
  unanswered  a saved chat that stops on the owner's message with no answer
              (cut off, stopped or failed; answers from a cloud model are not
              kept, so those chats are left out)
Both are guesses, sit under "May be unfinished", and use plain code only: no
model reads anything for this list. "pick up loose end 2" repeats that line
and asks whether to help; nothing is done without the owner's yes.

Not here yet: stalled project steps, quiet email threads, offers and the
briefing line.

WHAT IS KEPT: loose_ends.json in the Atlas settings folder
(JARVIS_LOOSE_ENDS_FILE overrides it): the settings, and per item an opaque
key with its flags (kept, dropped, deleted) and the day it was first seen.
Never a title or a word of any chat. A damaged file shows nothing and says
why, and is left alone.

OLD APPROVAL CARDS (2027-01-01), OFF until the owner says yes once ("cards").
Then, once a day, the event pump calls clear_old_cards(): approval cards answered
or timed out longer ago than "Delete after" leave the gate's own record too. A
card kept here stays, "Keep until I clear them" deletes none, a waiting card is
never touched, and with Loose ends off or an unreadable settings file nothing is
deleted. The PC's clock alone is never trusted: see _cards_clock(). Jobs, goals
and chats are never touched.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Optional

ROUTE = "/api/loose-ends"
DAY = 86400.0
_LOCK = threading.RLock()

#: (id, label, is a guess)
TYPES = (
    ("cards", "Approval cards nobody answered", False),
    ("jobs", "Jobs that failed", False),
    ("setups", "Setup you did not finish", False),
    ("goals", "Goals that have not moved", False),
    ("asked", "Atlas asked you something and you did not answer", True),
    ("meant", "Things you said you would do (from your chats)", False),
    ("unanswered", "Messages that got no answer (from your chats)", False),
)
#: Off until the owner switches them on. Their lines are guesses, but the type
#: says False above so the apps show its switch without "include guesses".
OPT_IN = ("meant", "unanswered")
#: How many "said you would" lines at most.
MEANT_MAX = 20
SHOW = (("sure", "Sure things only"), ("guesses", "Also include guesses"))
#: days -> words. 0 is "never" for fading and "until I clear them" for deleting.
#: Every delete choice is at least as long as every fade choice that is a number,
#: so deleting can never come before fading.
FADE = ((7, "1 week"), (14, "2 weeks"), (30, "1 month"), (0, "Never"))
DELETE = ((30, "30 days"), (90, "90 days"), (365, "1 year"), (0, "Keep until I clear them"))
#: The apps show this many lines before "Show all".
SHOWN = 5
GUESS_WARNING = "These may be wrong. Atlas will look through your saved chats on this PC."
HIDDEN_WORDS = "Your private lists are hidden. Press Show first."
#: A chat this fresh is not "left": the owner may still be typing.
ASKED_AFTER = 3600.0


class Unreadable(Exception):
    pass


# --------------------------------------------------------------------------
#   What is kept
# --------------------------------------------------------------------------


def path() -> Path:
    env = os.environ.get("JARVIS_LOOSE_ENDS_FILE")
    if env:
        return Path(env)
    base = os.environ.get("OPENJARVIS_CONFIG_DIR")
    return (Path(base) if base else Path.home() / ".openjarvis") / "loose_ends.json"


def _blank() -> dict:
    return {"on": True, "show": "sure", "fade_days": 14, "delete_days": 90,
            "off": [], "extra": [], "catch_up": True, "items": {}, "drops": {},
            # Old approval cards: the owner's yes, then _cards_clock()'s two times.
            "cards": False, "cards_at": 0, "cards_seen": 0}


def _read() -> dict:
    st = _blank()
    try:
        raw = path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return st
    except OSError as exc:
        raise Unreadable(type(exc).__name__)
    try:
        doc = json.loads(raw)
        if not isinstance(doc, dict):
            raise ValueError("not an object")
    except ValueError as exc:
        raise Unreadable(type(exc).__name__)
    for key in ("on", "catch_up", "cards"):
        if isinstance(doc.get(key), bool):
            st[key] = doc[key]
    for key in ("cards_at", "cards_seen"):
        st[key] = int(_num(doc.get(key)) or 0)
    if doc.get("show") in [k for k, _ in SHOW]:
        st["show"] = doc["show"]
    for key, choices in (("fade_days", FADE), ("delete_days", DELETE)):
        if type(doc.get(key)) is int and doc[key] in [k for k, _ in choices]:
            st[key] = doc[key]
    if isinstance(doc.get("off"), list):
        st["off"] = [t for t, _, _ in TYPES if t in doc["off"]]
    if isinstance(doc.get("extra"), list):
        st["extra"] = [t for t in OPT_IN if t in doc["extra"]]
    if isinstance(doc.get("items"), dict):
        st["items"] = {str(k): v for k, v in doc["items"].items() if isinstance(v, dict)}
    if isinstance(doc.get("drops"), dict):
        st["drops"] = {str(k): v for k, v in doc["drops"].items() if type(v) is int}
    return st


def _write(st: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(st, sort_keys=True), encoding="utf-8")
    os.replace(tmp, p)


# --------------------------------------------------------------------------
#   The records it reads. Each returns rows, or raises when it cannot be read.
#   A row: {"key", "title", "why", "at" (or None), "say", "where"}
# --------------------------------------------------------------------------


def _short(text, n: int = 80) -> str:
    t = " ".join(str(text or "").split())
    return t if len(t) <= n else t[: n - 3].rstrip() + "..."


def _num(v) -> Optional[float]:
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
        return float(v)
    return None


def _cards(now: float) -> list:
    import jarvis_gate
    out = []
    for row in jarvis_gate.history(200):
        if str(row.get("state") or "").lower() not in ("expired", "timed_out"):
            continue
        try:
            import jarvis_card_words as CW
            title = CW.title_for(row.get("action") or "")
        except Exception:  # noqa: BLE001
            title = "An approval card"
        title = _short(title)
        out.append({"key": f"cards:{row.get('id')}", "title": title,
                    "why": "This card timed out, so nothing happened.",
                    "at": _num(row.get("decided")) or _num(row.get("created")),
                    "say": f'The card "{title}" timed out. Please ask me again.',
                    "where": ""})
    return out


def _jobs(now: float) -> list:
    import jarvis_jobs
    out = []
    for row in jarvis_jobs.jobs(state="failed"):
        # A label made from outside text is shown to the owner but never put
        # into a sentence they might send back.
        title = _short(row.get("label") or row.get("handler") or "A job")
        say = "A job failed. Can we look at it?" if row.get("tainted") \
            else f'The job "{title}" failed. Can we look at it?'
        out.append({"key": f"jobs:{row.get('id')}", "title": title,
                    "why": "This job failed and is still open.",
                    "at": _num(row.get("finished")) or _num(row.get("created")),
                    "say": say, "where": ""})
    return out


def _setups(now: float) -> list:
    import jarvis_setup
    saved = jarvis_setup._read_saved()
    if not saved.get("in_progress") or saved.get("completed_version", 0) >= jarvis_setup.QUIZ_VERSION \
            or saved.get("dismissed_at"):
        return []
    return [{"key": "setups:questions", "title": "Setup questions",
             "why": "You started them and have not finished.", "at": None,
             "say": "", "where": "Open Settings and find the setup questions."}]


def _goals(now: float) -> list:
    import jarvis_goals
    out = []
    for r in jarvis_goals.get().brief_lines(now, 50):
        days = int(r.get("stalled_days") or 0)
        if not days:
            continue
        title = _short(r.get("text"))
        last = now - days * DAY
        # The key holds the day it last moved, so a goal that moves and stops
        # again is a new line, and a dropped one stays dropped until then.
        out.append({"key": f"goals:{r.get('id')}:{int(last // DAY)}", "title": title,
                    "why": f"No movement for {days} days. Still open.", "at": last,
                    "say": f'Help me with the next step on my goal "{title}".', "where": ""})
    return out


_CLOSERS = re.compile(
    r"(?:anything else|something else|can i help|may i help|help with anything|does (?:that|this) help|"
    r"any (?:other )?questions|how can i help|what else)", re.I)


def _asks(text) -> bool:
    """Does this answer END on a real question (not a polite goodbye)?"""
    t = str(text or "").rstrip().rstrip("*_`\"') ")
    if not t.endswith("?"):
        return False
    last = re.split(r"(?<=[.!?])\s+|\n", t)[-1]
    return not _CLOSERS.search(last)


def _asked(now: float, days: int) -> list:
    import jarvis_chat_log
    import jarvis_sensitive as SENSITIVE   # missing: no guesses at all
    got = jarvis_chat_log.last_answers(limit=60, days=days or 3650)
    if got.get("hidden") or got.get("why"):
        raise Unreadable(str(got.get("why") or "hidden"))
    out = []
    for chat in got.get("chats") or []:
        at = _num(chat.get("at"))
        text, title = str(chat.get("text") or ""), str(chat.get("title") or "")
        if at is None or now - at < ASKED_AFTER or not _asks(text):
            continue
        if SENSITIVE.classify(title + "\n" + text, use_model=False).get("sensitive"):
            continue
        title = _short(title or "A chat", 60)
        out.append({"key": f"asked:{chat.get('id')}:{int(at)}", "title": title,
                    "why": "Atlas asked you something and the chat stops there.", "at": at,
                    "say": "", "where": "Open this chat in History to answer it."})
    return out


# "I need to ...", "I want to ...": the same markers as a promise, plus wishes.
_MEANT = re.compile(
    r"\b(?:i need to|i have to|i've got to|ive got to|i must|i'll|i will|i'm going to|im going to|"
    r"i am going to|i'm gonna|im gonna|i want to|i should|i ought to|i meant to|i keep meaning to|"
    r"i'd like to|i was going to|i promised to|i said i'd|i said i would)\s+", re.I)
_NOT_MEANT = re.compile(r"\b(?:won't|will not|wont|don't|do not|never|not|no longer)\b", re.I)
#: A first word that makes it talk, not a task ("I want to know why").
_TALK = frozenset(("know", "see", "ask", "understand", "hear", "say", "tell", "mention", "clarify",
                   "note", "add", "explain", "be", "think", "admit", "point", "specify", "have",
                   "try", "go", "do", "make", "start", "say,", "thank", "apologise", "apologize"))


def meant_in(line: str) -> list:
    """What the owner said they would do, in one of their own lines: the words
    after the marker, or nothing. Plain code; reads nothing else."""
    text = " ".join(str(line or "").replace("\u2019", "'").split())[:600]
    if not text or not _MEANT.search(text):
        return []
    try:
        import jarvis_quick as Q
        if Q.is_command(text):
            return []          # a command was answered; it is not left over
    except Exception:  # noqa: BLE001
        pass
    out = []
    for sentence in re.split(r"(?<=[.!?;])\s+", text):
        if sentence.rstrip().endswith("?"):
            continue
        m = _MEANT.search(sentence)
        if not m or _NOT_MEANT.search(sentence[:m.end() + 12]):
            continue
        rest = re.sub(r"[.!;,:]+$", "", sentence[m.end():]).strip()
        words = rest.split()
        if len(words) < 2 or words[0].lower().strip(",") in _TALK:
            continue
        out.append(rest)
    return out


def _own_words(now: float, days: int) -> list:
    import jarvis_chat_log
    got = jarvis_chat_log.recent_own_words(limit=60, days=days or 3650)
    if got.get("hidden") or got.get("why"):
        raise Unreadable(str(got.get("why") or "hidden"))
    return got.get("chats") or []


def _too_private(text: str) -> bool:
    """Health, money, passwords and the like stay off the list. A line that
    only names another person ("email Sam the file") stays: it is the owner's
    own words, shown to the owner, and only its key is saved."""
    import jarvis_sensitive as SENSITIVE   # missing: nothing from chats at all
    got = SENSITIVE.classify(text, use_model=False)
    return bool(got.get("sensitive")) and set(got.get("categories") or []) != {"other_people"}


def _meant(now: float, days: int) -> list:
    out, seen = [], set()
    for chat in _own_words(now, days):
        for line in reversed(chat.get("lines") or []):
            at = _num(line.get("at"))
            if at is None or now - at < ASKED_AFTER:
                continue
            found = meant_in(line.get("text"))
            if not found or _too_private(line["text"]):
                continue
            for n, what in enumerate(found):
                same = " ".join(what.lower().split())
                if same in seen:
                    continue
                seen.add(same)
                title = _short(what)
                out.append({"key": f"meant:{chat.get('id')}:{line.get('idx')}:{n}", "title": title,
                            "why": "You said you would. It may already be done.", "at": at,
                            "say": f"Help me with this: {title}.", "where": ""})
        if len(out) >= MEANT_MAX:
            break
    out.sort(key=lambda r: -r["at"])
    return out[:MEANT_MAX]


def _answered_off_this_pc(lane: str) -> bool:
    """A cloud answer is never kept, so its chat only looks unanswered."""
    if "cloud" in lane.lower():
        return True
    try:
        import jarvis_sensitive as SENSITIVE
        return bool(lane) and lane != "no AI model" and SENSITIVE._remote(lane)
    except Exception:  # noqa: BLE001
        return True


def _unanswered(now: float, days: int) -> list:
    out = []
    for chat in _own_words(now, days):
        lines = chat.get("lines") or []
        line = lines[-1] if lines else None
        if not line or not line.get("last") or line.get("answer_kept"):
            continue
        at = _num(line.get("at"))
        text = str(line.get("text") or "")
        if at is None or now - at < ASKED_AFTER or _answered_off_this_pc(line.get("lane") or ""):
            continue
        if _too_private(text):
            continue
        full = " ".join(text.split())
        title = _short(full)
        # Only a message short enough to show whole can be copied and sent again.
        say = full if title == full else ""
        out.append({"key": f"unanswered:{chat.get('id')}:{line.get('idx')}", "title": title,
                    "why": "This message got no answer.", "at": at, "say": say,
                    "where": "" if say else "Open this chat in History to send it again."})
    return out


def _source(tid: str, now: float, st: dict) -> list:
    if tid == "cards":
        return _cards(now)
    if tid == "jobs":
        return _jobs(now)
    if tid == "setups":
        return _setups(now)
    if tid == "goals":
        return _goals(now)
    if tid == "meant":
        return _meant(now, st["delete_days"])
    if tid == "unanswered":
        return _unanswered(now, st["delete_days"])
    return _asked(now, st["delete_days"])


def _type_on(tid: str, st: dict) -> bool:
    return tid in st["extra"] if tid in OPT_IN else tid not in st["off"]


def _wanted(st: dict) -> list:
    return [t for t, _, guess in TYPES
            if _type_on(t, st) and (not guess or st["show"] == "guesses")]


def _collect(st: dict, now: float) -> tuple:
    """(rows of every wanted type, the labels of the types that could not be read)."""
    rows, unread = [], []
    labels = {t: label for t, label, _ in TYPES}
    for tid in _wanted(st):
        try:
            got = _source(tid, now, st)
        except Exception:  # noqa: BLE001 - absent or unreadable: said, never guessed
            unread.append(labels[tid])
            continue
        for row in got:
            row["type"] = tid
            row["guess"] = tid == "asked" or tid in OPT_IN
            rows.append(row)
    return rows, unread


def _sweep(st: dict, rows: list, now: float) -> list:
    """The rows still on the list. Marks what has aged out as deleted for good
    (only its key: the record behind it is not touched here)."""
    out = []
    for row in rows:
        rec = st["items"].setdefault(row["key"], {"seen": int(now)})
        if rec.get("gone"):
            continue
        at = row["at"] or _num(rec.get("seen")) or now
        row["at"] = at
        row["pinned"] = bool(rec.get("keep"))
        age = now - at
        if not row["pinned"] and st["delete_days"] and age > st["delete_days"] * DAY:
            rec["gone"] = int(now)
            continue
        row["older"] = bool(not row["pinned"] and st["fade_days"] and age > st["fade_days"] * DAY)
        out.append(row)
    out.sort(key=lambda r: (r["guess"], r["older"], -r["at"]))
    return out


def _words(value: int, choices) -> str:
    return dict(choices)[value]


def _hidden(query: dict) -> bool:
    try:
        import jarvis_private_view
        return bool(jarvis_private_view.effective(
            app_locked=query.get("app_locked"),
            hide_memory_lists=query.get("hide_memory_lists"))["locked"])
    except Exception:  # noqa: BLE001 - the flags the app sent still count
        return str(query.get("app_locked")) == "1" or str(query.get("hide_memory_lists")) == "1"


def status(now: Optional[float] = None, *, hidden: bool = False) -> dict:
    """GET /api/loose-ends."""
    now = time.time() if now is None else now
    with _LOCK:
        try:
            st = _read()
        except Unreadable:
            return {"ok": True, "on": False, "items": [], "count": 0, "types": [], "hidden": False,
                    "why": "Loose ends could not read its own file, so it shows nothing."}
        rows, unread = [], []
        if st["on"]:
            before = json.dumps(st, sort_keys=True)
            got, unread = _collect(st, now)
            rows = _sweep(st, got, now)
            rows = [r for r in rows if not st["items"][r["key"]].get("dropped")]
            if json.dumps(st, sort_keys=True) != before:
                try:
                    _write(st)
                except OSError:
                    pass
    count = sum(1 for r in rows if not r["guess"] and not r["older"])
    items = [{k: r[k] for k in ("key", "type", "title", "why", "at", "guess", "older", "pinned",
                                "say", "where")} for r in rows]
    for it in items:
        it["at"] = int(it["at"])
        it["remind_say"] = f'Remind me tomorrow at 9 to look at "{it["title"]}".'
    if hidden:
        items = []
    return {
        "ok": True, "on": st["on"], "catch_up": st["catch_up"], "cards": st["cards"],
        "show": st["show"],
        "fade_days": st["fade_days"],
        "delete_days": st["delete_days"], "count": count, "items": items, "hidden": hidden,
        "shown": SHOWN, "guess_warning": GUESS_WARNING,
        "types": [{"id": t, "label": label, "guess": guess, "on": _type_on(t, st)}
                  for t, label, guess in TYPES],
        "show_choices": [{"value": v, "label": w} for v, w in SHOW],
        "fade_choices": [{"value": v, "label": w} for v, w in FADE],
        "delete_choices": [{"value": v, "label": w} for v, w in DELETE],
        "why": HIDDEN_WORDS if hidden else
               ("Some things could not be read just now: " + ", ".join(unread) + "." if unread else ""),
    }


# --------------------------------------------------------------------------
#   Changes: only ever to this module's own file
# --------------------------------------------------------------------------


def _refuse(words: str, code: int = 400) -> tuple:
    return code, {"ok": False, "error": words, "message": words}


def _done(said: str, **more) -> tuple:
    out = {"ok": True, "said": said, "message": said}
    out.update(more)
    return 200, out


def _plural(n: int) -> str:
    return "1 item" if n == 1 else f"{n} items"


def catch_up_on() -> bool:
    """Is "catch me up on this chat" switched on? A damaged file says no."""
    try:
        with _LOCK:
            return bool(_read()["catch_up"])
    except Unreadable:
        return False


def set_settings(changes: dict, *, confirm: bool = False, now: Optional[float] = None) -> tuple:
    now = time.time() if now is None else now
    if not isinstance(changes, dict) or not changes:
        return _refuse("Say what to change.")
    with _LOCK:
        st = _read()
        new = dict(st, off=list(st["off"]), extra=list(st["extra"]))
        for key, value in changes.items():
            if key in ("on", "catch_up", "cards") and isinstance(value, bool):
                new[key] = value
            elif key == "show" and value in [k for k, _ in SHOW]:
                new["show"] = value
            elif key == "fade_days" and type(value) is int and value in [k for k, _ in FADE]:
                new["fade_days"] = value
            elif key == "delete_days" and type(value) is int and value in [k for k, _ in DELETE]:
                new["delete_days"] = value
            elif key == "types" and isinstance(value, dict) \
                    and all(k in [t for t, _, _ in TYPES] and isinstance(v, bool) for k, v in value.items()):
                for k, v in value.items():
                    if k in OPT_IN:
                        new["extra"] = [t for t in new["extra"] if t != k] + ([k] if v else [])
                    else:
                        new["off"] = [t for t in new["off"] if t != k] + ([] if v else [k])
                    new["drops"] = {t: n for t, n in new["drops"].items() if t != k}
            else:
                return _refuse("That is not a Loose ends setting.")
        days, old = new["delete_days"], st["delete_days"]
        turning_on = new["cards"] and not st["cards"]
        if turning_on and not days:
            return _refuse("\"Delete after\" is set to keep everything. Choose a time there first.")
        asks, lost = [], 0
        if days and (not old or days < old):
            # Deleting cannot be undone, so a shorter time says how many first.
            rows, unread = _collect(dict(new, on=True), now)
            for row in rows:
                rec = st["items"].get(row["key"], {})
                at = row["at"] or _num(rec.get("seen")) or now
                if not (rec.get("gone") or rec.get("dropped") or rec.get("keep")) and now - at > days * DAY:
                    lost += 1
            if lost or unread:
                asks.append(f"That would remove {_plural(lost)} from Loose ends for good. "
                            "The chats and goals behind them stay."
                            + (" Some things could not be read just now, so it may be more."
                               if unread else ""))
        if new["cards"] and days and (turning_on or not old or days < old):
            try:
                cards = _old_cards(new, now - days * DAY, False)
                many = f"{cards} now"
            except Exception:  # noqa: BLE001 - not readable now: asked all the same
                cards, many = None, "Atlas could not count them just now"
            if turning_on or cards != 0:
                asks.append(f"Approval cards answered or timed out more than {_words(days, DELETE)} "
                            f"ago will be deleted for good, once a day ({many}). Cards you keep stay.")
        if turning_on:
            # The one moment the owner can see that the PC's date is right.
            asks.append(f"This PC says today is {_day(now)}.")
            new["cards_at"] = new["cards_seen"] = int(now)
        if asks and not confirm:
            said = " ".join(asks + ["Are you sure?"])
            return 409, {"ok": False, "needs_confirm": True, "count": lost,
                         "error": said, "message": said}
        _write(new)
    if "show" in changes and new["show"] == "guesses":
        return _done("Loose ends now includes guesses. " + GUESS_WARNING)
    if "show" in changes:
        return _done("Loose ends now shows sure things only.")
    if "cards" in changes:
        return _done("Old approval cards will be deleted after " + _words(new["delete_days"], DELETE)
                     + "." if new["cards"] else "Old approval cards are kept.")
    if "delete_days" in changes:
        return _done("Delete after: " + _words(new["delete_days"], DELETE) + ".")
    if "fade_days" in changes:
        return _done("Fade after: " + _words(new["fade_days"], FADE) + ".")
    if "on" in changes:
        return _done("Loose ends is on." if new["on"] else "Loose ends is off.")
    if "catch_up" in changes:
        return _done("Catch me up on a chat is on." if new["catch_up"]
                     else "Catch me up on a chat is off.")
    if "types" in changes and set(changes["types"]) & set(OPT_IN):
        on = [t for t in OPT_IN if t in new["extra"]]
        return _done("Loose ends now also looks through your saved chats on this PC. "
                     "These may be wrong." if on else
                     "Loose ends no longer looks through your chats for things to do.")
    return _done("Saved.")


def _day(now: float) -> str:
    t = time.localtime(now)
    return f"{t.tm_mday} {time.strftime('%B %Y', t)}"


def _old_cards(st: dict, before: float, really: bool) -> int:
    """Cards answered before `before`, kept ones left out: counted, or deleted.
    An older gate without clear_answered() has none."""
    import jarvis_gate
    clear = getattr(jarvis_gate, "clear_answered", None)
    if clear is None:
        return 0
    keep = [k[len("cards:"):] for k, rec in st["items"].items()
            if k.startswith("cards:") and rec.get("keep")]
    return clear(before, keep, really=really)


#: The longest step between two daily clean-ups that counts as time passing.
CLOCK_STEP = 1.5 * DAY


def _cards_clock(st: dict, now: float) -> float:
    """The moment ages are counted from: never later than the real one, even if
    the PC's clock jumps far ahead.

    It starts at the yes, whose question showed the owner the PC's date, and
    moves on only by the steps between daily clean-ups. A longer step is a clock
    that jumped or a PC that was off; nothing here can tell which, so it counts
    as one day. Time off therefore only makes cards go later."""
    step = now - st["cards_seen"]
    if step > 0:
        counted = step if step <= CLOCK_STEP else DAY
        st["cards_at"] = int(max(st["cards_at"], min(now, st["cards_at"] + counted)))
    st["cards_seen"] = int(now)
    return min(now, float(st["cards_at"]))


def clear_old_cards(now: Optional[float] = None) -> int:
    """The daily clean-up of answered approval cards. Returns how many went.
    Nothing goes before the owner's yes, or while Loose ends is off.
    Raises when the settings or the gate cannot be read or are busy: the pump
    swallows it and the next day tries again."""
    now = time.time() if now is None else now
    with _LOCK:
        st = _read()
        if not (st["on"] and st["cards"] and st["cards_at"] and st["delete_days"]):
            return 0
        clock = _cards_clock(st, now)
        _write(st)
    return _old_cards(st, clock - st["delete_days"] * DAY, True)


ACTS = ("done", "drop", "not_unfinished", "keep", "unkeep")


def act(do: str, key: str, now: Optional[float] = None) -> tuple:
    now = time.time() if now is None else now
    if do not in ACTS or not isinstance(key, str) or not key:
        return _refuse("Send \"do\" and the line's \"key\".")
    with _LOCK:
        st = _read()
        rec = st["items"].get(key)
        if rec is None:
            return _refuse("That line is not on the list any more.", 404)
        tid = key.split(":", 1)[0]
        ask_off = None
        if do in ("keep", "unkeep"):
            rec["keep"] = do == "keep"
            said = "Kept: it will not fade or be deleted." if rec["keep"] else "No longer kept."
        else:
            rec["dropped"] = int(now)
            said = "Done." if do == "done" else "Dropped. It will not come back."
            if do == "done":
                st["drops"].pop(tid, None)
            else:
                st["drops"][tid] = st["drops"].get(tid, 0) + 1
                if st["drops"][tid] >= 2:
                    st["drops"].pop(tid, None)
                    label = {t: label for t, label, _ in TYPES}.get(tid, tid)
                    ask_off = {"type": tid, "question": f'Stop listing "{label}"?'}
        _write(st)
    return _done(said, **({"ask_off": ask_off} if ask_off else {}))


def clear(confirm: bool, now: Optional[float] = None) -> tuple:
    now = time.time() if now is None else now
    with _LOCK:
        st = _read()
        rows, _unread = _collect(dict(st, on=True), now)
        live = [r for r in _sweep(st, rows, now) if not st["items"][r["key"]].get("dropped")]
        if not live:
            return _done("There is nothing to clear.")
        if not confirm:
            said = f"Clear {_plural(len(live))} from Loose ends for good?"
            return 409, {"ok": False, "needs_confirm": True, "count": len(live),
                         "error": said, "message": said}
        for r in live:
            st["items"][r["key"]]["dropped"] = int(now)
        _write(st)
    return _done(f"Cleared {_plural(len(live))}.")


def handle_post(body, now: Optional[float] = None) -> tuple:
    """(code, answer). {"set": {...}, "confirm"} | {"do": ..., "key"} |
    {"do": "clear", "confirm"}."""
    if not isinstance(body, dict):
        return _refuse("Send a JSON object.")
    confirm = body.get("confirm") is True
    try:
        if "set" in body:
            return set_settings(body["set"], confirm=confirm, now=now)
        if body.get("do") == "clear":
            return clear(confirm, now)
        if "do" in body:
            return act(body.get("do"), body.get("key"), now)
    except Unreadable:
        return _refuse("Loose ends could not read its own file, so nothing was changed.", 503)
    except OSError:
        return _refuse("Loose ends could not save, so nothing was changed.", 503)
    return _refuse("Send \"set\" or \"do\".")


# --------------------------------------------------------------------------
#   By asking (typed chat and Atlas Live, through jarvis_quick)
# --------------------------------------------------------------------------

_NAME = r"(?:my |the )?loose ends(?: list)?"
_LIST = re.compile(
    rf"(?:(?:what(?:'s| is| are)|show(?: me)?|list|read(?: me)?|tell me|do i have|have i got|are there|any)"
    rf"\s+(?:(?:on|in)\s+)?(?:any\s+)?)?{_NAME}(?:\s+do i have)?", re.I)
_GUESS_ON = re.compile(rf"(?:also )?(?:include|show) guesses (?:on|in) {_NAME}", re.I)
_GUESS_OFF = re.compile(
    rf"(?:(?:show )?(?:only sure things|sure things only) (?:on|in) {_NAME}|"
    rf"(?:stop (?:including|showing)|hide|no) guesses (?:on|in) {_NAME})", re.I)
_ONOFF = re.compile(rf"(?:turn|switch) (?:(on|off) {_NAME}|{_NAME} (on|off))", re.I)
_SPAN = {"a week": 7, "1 week": 7, "one week": 7, "2 weeks": 14, "two weeks": 14, "a month": 30,
         "1 month": 30, "one month": 30, "30 days": 30, "90 days": 90, "3 months": 90,
         "three months": 90, "a year": 365, "1 year": 365, "one year": 365}
_SPANS = "|".join(sorted(_SPAN, key=len, reverse=True))
_KEEP = re.compile(
    rf"(?:keep|delete) (?:my |the )?loose ends (?:for |after )?({_SPANS}|forever|until i clear them)"
    r"(?P<yes>,? yes,? remove them)?", re.I)
_FADE = re.compile(rf"fade (?:my |the )?loose ends (?:after )?({_SPANS}|never)|never fade {_NAME}", re.I)


_CHATS_ON = re.compile(
    rf"(?:turn|switch) (?:(on|off) {_NAME} from (?:my )?chats|{_NAME} from (?:my )?chats (on|off))", re.I)
_CHATS_INCLUDE = re.compile(rf"(include|stop including) (?:my )?chats (?:on|in) {_NAME}", re.I)
_PICK = re.compile(
    r"pick up (?:my )?(?:loose end(?: number)? (\d{1,2})|(?:number )?(\d{1,2}) (?:on|from) "
    r"(?:my |the )?loose ends)", re.I)
_CATCH_SWITCH = re.compile(
    r"(?:turn|switch) (?:(on|off) (?:the )?(?:chat )?catch(?:[ -]me)?[ -]up(?: on (?:a )?chats?)?|"
    r"(?:the )?(?:chat )?catch(?:[ -]me)?[ -]up(?: on (?:a )?chats?)? (on|off))", re.I)


def parse(text) -> Optional[dict]:
    """The act a whole sentence asks for, or None."""
    t = " ".join(str(text or "").replace("\u2019", "'").split()).rstrip(" ?.!")
    if not t or len(t) > 120 or not re.search(r"loose end|catch(?:[ -]me)?[ -]up", t, re.I):
        return None
    t = re.sub(r"^(?:hey atlas,? |atlas,? |please |can you |could you )+", "", t, flags=re.I)
    t = re.sub(r",? please$", "", t, flags=re.I)
    m = _CATCH_SWITCH.fullmatch(t)
    if m:
        return {"do": "set", "set": {"catch_up": (m.group(1) or m.group(2)).lower() == "on"}}
    m = _CHATS_ON.fullmatch(t) or _CHATS_INCLUDE.fullmatch(t)
    if m:
        word = (m.group(1) or (m.group(2) if m.re is _CHATS_ON else "")).lower()
        on = word in ("on", "include")
        return {"do": "set", "set": {"types": {t_: on for t_ in OPT_IN}}}
    m = _PICK.fullmatch(t)
    if m:
        return {"do": "pick", "n": int(m.group(1) or m.group(2))}
    if _LIST.fullmatch(t):
        return {"do": "list"}
    if _GUESS_ON.fullmatch(t):
        return {"do": "set", "set": {"show": "guesses"}}
    if _GUESS_OFF.fullmatch(t):
        return {"do": "set", "set": {"show": "sure"}}
    m = _ONOFF.fullmatch(t)
    if m:
        return {"do": "set", "set": {"on": (m.group(1) or m.group(2)).lower() == "on"}}
    m = _KEEP.fullmatch(t)
    if m:
        return {"do": "set", "set": {"delete_days": _SPAN.get(m.group(1).lower(), 0)},
                "confirm": bool(m.group("yes"))}
    m = _FADE.fullmatch(t)
    if m:
        days = _SPAN.get((m.group(1) or "never").lower(), 0)
        return {"do": "set", "set": {"fade_days": days}}
    return None


#: The keys of the last list read out, so "pick up loose end 2" means that 2.
_LAST_LIST: dict = {"keys": [], "at": 0.0}
LIST_FRESH = 1800.0


def _numbered(items: list) -> list:
    """The open lines in the order the chat reply numbers them."""
    sure = [i for i in items if not i["guess"] and not i["older"]]
    guesses = [i for i in items if i["guess"] and not i["older"]]
    return sure[:SHOWN] + guesses[:SHOWN]


def pick(n: int, now: Optional[float] = None) -> str:
    """"pick up loose end 2": repeat that line and ask. Does nothing else - the
    owner's next message is the yes, and anything it leads to still asks."""
    now = time.time() if now is None else now
    st = status(now, hidden=_hidden({}))
    if st["hidden"]:
        return HIDDEN_WORDS
    if not st["on"]:
        return st["why"] or "Loose ends is off."
    keys = _LAST_LIST["keys"] if now - _LAST_LIST["at"] <= LIST_FRESH else []
    if keys:
        key = keys[n - 1] if 0 < n <= len(keys) else None
        item = next((i for i in st["items"] if i["key"] == key), None)
    else:
        rows = _numbered(st["items"])
        item = rows[n - 1] if 0 < n <= len(rows) else None
    if item is None:
        return 'I have no loose end with that number now. Say "what are my loose ends".'
    lines = [f"Loose end {n}: {item['title']}", item["why"]]
    if item["where"]:
        lines.append(item["where"])
    lines.append("Do you want help with it now? I have not done anything.")
    return "\n".join(lines)


def handle(asked: dict, now: Optional[float] = None) -> str:
    """The reply to a sentence parse() understood."""
    if asked.get("do") == "pick":
        return pick(int(asked.get("n") or 0), now)
    if asked.get("do") == "set":
        changes = asked["set"]
        for key, choices in (("delete_days", DELETE), ("fade_days", FADE)):
            if key in changes and changes[key] not in [k for k, _ in choices]:
                return ("Loose ends can do that for: "
                        + ", ".join(w.lower() for _, w in choices) + ".")
        code, out = handle_post({"set": changes, "confirm": asked.get("confirm") is True}, now)
        if out.get("needs_confirm"):
            span = next(w for k, w in DELETE if k == changes.get("delete_days"))
            return (out["message"] + f' To go ahead, say "keep loose ends for {span.lower()}, '
                    'yes remove them".')
        return str(out.get("message") or "")
    st = status(now, hidden=_hidden({}))
    if st["hidden"]:
        return HIDDEN_WORDS
    if not st["on"]:
        return st["why"] or "Loose ends is off."
    sure = [i for i in st["items"] if not i["guess"] and not i["older"]]
    guesses = [i for i in st["items"] if i["guess"] and not i["older"]]
    older = sum(1 for i in st["items"] if i["older"])
    lines = []
    rows = _numbered(st["items"])
    _LAST_LIST.update(keys=[r["key"] for r in rows], at=time.time() if now is None else now)
    if sure:
        lines.append(f"Still open: {_plural(len(sure))}.")
        lines += [f"{n}. {i['title']}: {i['why']}" for n, i in enumerate(rows, 1) if not i["guess"]]
    else:
        lines.append("No loose ends right now.")
    if guesses:
        lines.append("May be unfinished:")
        lines += [f"{n}. {i['title']}" for n, i in enumerate(rows, 1) if i["guess"]]
    if rows:
        lines.append('Say "pick up loose end 1" and I will ask whether to help with it.')
    if older:
        lines.append(f"Older: {older}. The full list is under Coming up.")
    if st["why"]:
        lines.append(st["why"])
    return "\n".join(lines)


# --------------------------------------------------------------------------
#   The route
# --------------------------------------------------------------------------


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap do_GET/do_POST so this module answers /api/loose-ends. The shape
    jarvis_promise.install uses; the ready plug-in loose-ends names this
    module, so no patch is needed."""
    from urllib.parse import parse_qsl, urlsplit
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_loose_ends", False):
        return "loose-ends     one quiet list of unfinished things (already on)"

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:  # noqa: BLE001
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        parts = urlsplit(str(getattr(self, "path", "") or ""))
        if parts.path.rstrip("/") != ROUTE:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = 200, status(hidden=_hidden(dict(parse_qsl(parts.query))))
        except Exception as exc:  # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != ROUTE:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:  # noqa: BLE001
            body = None
        try:
            code, out = handle_post(body)
        except Exception as exc:  # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_loose_ends = True   # type: ignore[attr-defined]
    do_POST._jarvis_loose_ends = True  # type: ignore[attr-defined]
    handler_cls.do_GET, handler_cls.do_POST = do_GET, do_POST
    return "loose-ends     one quiet list of unfinished things (GET/POST /api/loose-ends)"
