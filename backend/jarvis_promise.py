"""jarvis_promise.py - "I'll send Sam the file Friday": Atlas OFFERS a
reminder when the owner makes a promise in chat. It sets nothing up itself.

NEW MODULE, shipped whole. It needs no patch: the ready plug-in
plugins/ready/promise-offer names it, and install() wraps the handler the
same way jarvis_task_board.install does. docs/JARVIS-API.md, "Reminder
offers for a promise in chat".

THE OWNER'S CHOICE (2026-12-13, the noticing-gaps review, fix 6; the owner
picked "All three"): when the owner's own words promise to do something on a
day ("I'll send Sam the file Friday", "I need to call the bank tomorrow"),
Atlas asks once: "Want a reminder at 09:00 on Friday to send Sam the file?"
with Remind me and Not now. Only the owner's tap sets the reminder up, and
it does that through the ordinary POST /api/schedule/add, like "Photo to
reminder" (section 83).

HOW, all on this PC and none of it by the AI model:
  * the apps send the line the owner just TYPED, and only that line - never
    a pasted one, a voice transcript, a picture's caption, an Incognito chat
    or a temporary one (the apps decide; this module never reads chat
    history);
  * plain code looks for a first-person promise ("I'll", "I will", "I need
    to", "I have to", "I'm going to", "I promised to", "I must") followed
    by what to do and a day or time. The day and time are read by
    jarvis_quick.parse_when, the same parser "remind me friday to ..."
    uses. There is no second date parser;
  * a question ("should I call her tomorrow?"), a "no" ("I won't ..."), a
    line that is itself a command ("remind me ...") and a time that has
    passed, repeats, or is more than MAX_DAYS away are never offered.

NOTHING KEPT ABOUT THE WORDS. The line is read for the length of the request
only. What IS kept, in promise-offers.json beside the PC's other settings
(JARVIS_PROMISE_FILE overrides it), is the switch and the back-off: how many
times the owner said "Not now" and until when Atlas keeps quiet. A "no" keeps
ALL promise offers quiet for 1 day, then 7, then 30 - jarvis_backoff's own
SILENCE_DAYS, the rule every offer Atlas makes follows. A "yes" wipes the
count. The switch is on by default (the owner's pick), and turning it either
way is immediate: it only decides whether a question is asked.

A damaged file means no offers (fails quiet) and the GET answer says so.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Optional

try:
    import jarvis_framework as fw  # type: ignore
except Exception:  # noqa: BLE001
    fw = None

try:
    import jarvis_backoff as BO
    from jarvis_backoff import SILENCE_DAYS
except Exception:  # noqa: BLE001 - the same numbers, should it ever be missing
    BO, SILENCE_DAYS = None, (1, 7, 30)

ROUTE = "/api/promise"
FILE_NAME = "promise-offers.json"

#: The longest line read. A promise is a sentence, not a page.
MAX_TEXT = 400

#: A reminder further away than this is not offered.
MAX_DAYS = 60

#: A reminder sooner than this is not offered - it would go off while the
#: owner is still in the chat.
MIN_AHEAD = 30 * 60

#: The longest title proposed; the owner can change it.
MAX_TITLE = 80

#: The longest run of words tried as one day or time ("on Friday 12 June at
#: 3pm" is six).
MAX_WINDOW = 6

_LOCK = threading.Lock()

# ---- the words both apps show ---------------------------------------------

YES_LABEL = "Remind me"
NO_LABEL = "Not now"
QUESTION = "Want a reminder at {when} to {title}?"
SAID_SET = "Reminder set for {when}: {title}."
SAID_NO = ("OK. Atlas will not offer a reminder for a promise again until {until}. "
           "You can turn these offers off under Coming up.")
SAID_ON = "Atlas will offer a reminder when you promise to do something on a day."
SAID_OFF = "Atlas will not offer reminders for your promises."
SAID_DAMAGED = ("The record of your answers to these offers could not be read, so Atlas "
                "offers nothing until it can be.")
SWITCH_LABEL = "Offer a reminder when I promise something in chat"

# ---- finding a promise ----------------------------------------------------

#: First-person promises. The action follows the marker.
_MARKER = re.compile(
    r"\b(?:i'll|i will|i am going to|i'm going to|im going to|i'm gonna|im gonna|"
    r"i need to|i have to|i've got to|ive got to|i must|i promised to|i promise to|"
    r"i said i'd|i said i would)\s+",
    re.I,
)

#: A promise said the other way round never offers.
_NOT = re.compile(r"\b(?:won't|will not|wont|don't need to|do not need to|never|not)\b", re.I)

#: A promise that repeats ("every day at 8") is a habit, not one reminder.
_REPEAT = re.compile(r"\b(?:every|each|daily|weekly|monthly|weekdays)\b", re.I)

#: Words that may sit between the action and its day ("by Friday").
_LEAD = ("by", "before", "on", "at", "this", "until", "till")

#: Nothing worth a reminder: "I'll see", "I'll think about it". A title of
#: one word ("call") is not offered either - it says too little to act on.
_TOO_VAGUE = {"see", "think", "try", "be", "go", "do", "do it", "think about it", "try it"}


def _clean(text) -> str:
    t = str(text or "").replace("’", "'")
    return " ".join(t.split())[:MAX_TEXT]


def _at_usual_hour(w, now: float):
    """The same day, at jarvis_quick's usual hour for a day with no time."""
    import dataclasses
    import jarvis_quick as Q
    import jarvis_schedule as S
    lt = time.localtime(w.at)
    at = S.wall_to_epoch(lt.tm_year, lt.tm_mon, lt.tm_mday, Q.DEFAULT_HOUR[None], 0)
    return dataclasses.replace(w, at=at, default_time=True)


def _when_of(words: list, now: float):
    """(when, start index) for the longest day-or-time run at the END of
    `words`, or (None, len). The run may start with by/before/on."""
    import jarvis_quick as Q
    for size in range(min(MAX_WINDOW, len(words)), 0, -1):
        start = len(words) - size
        run = words[start:]
        tries = [" ".join(run)]
        if run[0] in _LEAD and size > 1:
            tries.append(" ".join(run[1:]))
        for s in tries:
            try:
                w = Q.parse_when(s, now, "reminder")
            except Exception:  # noqa: BLE001
                w = None
            if w is not None and w.at is not None and not w.rule and not w.passed:
                if s.startswith("in ") or s.endswith(" from now"):
                    # "in 2 days": that day at the usual hour, not the minute
                    # the owner typed it; a few hours is not a promise's time.
                    if w.at - now < 86400:
                        return None, len(words)
                    w = _at_usual_hour(w, now)
                return w, start
    return None, len(words)


def find(text, now: Optional[float] = None) -> Optional[dict]:
    """The promise in one line the owner typed, or None.

    {"title", "at", "date", "time", "when_words", "question", "default_time"}.
    Reads nothing but `text` and the clock; acts on nothing."""
    import jarvis_quick as Q
    import jarvis_schedule as S
    now = time.time() if now is None else now
    line = _clean(text)
    if not line or line.rstrip().endswith("?"):
        return None
    try:
        if Q.is_command(line):
            return None
    except Exception:  # noqa: BLE001
        return None
    for sentence in re.split(r"(?<=[.!;])\s+", line):
        m = _MARKER.search(sentence)
        if not m:
            continue
        head = sentence[:m.end()]
        if _NOT.search(head):
            continue
        rest = sentence[m.end():]
        rest = re.sub(r"[.!;,]+$", "", rest).strip()
        if _NOT.match(rest) or _REPEAT.search(rest):
            continue
        words = [w for w in re.split(r"\s+", rest.lower()) if w]
        words = [re.sub(r"[,]+$", "", w) for w in words]
        when, start = _when_of(words, now)
        if when is None:
            continue
        if not (MIN_AHEAD <= when.at - now <= MAX_DAYS * 86400):
            continue
        # The action: the owner's own words before the time, as they wrote them.
        raw = rest.split()[:start]
        while raw and raw[-1].lower().strip(",") in _LEAD + ("and", "then", "it's", "its"):
            raw.pop()
        title = re.sub(r"[,]+$", "", " ".join(raw)).strip()[:MAX_TITLE].strip()
        if len(title.split()) < 2 or title.lower() in _TOO_VAGUE or not re.search(r"[A-Za-z]", title):
            continue
        lt = time.localtime(when.at)
        when_words = S.when_words(when.at, now)
        return {
            "title": title,
            "at": when.at,
            "date": f"{lt.tm_year:04d}-{lt.tm_mon:02d}-{lt.tm_mday:02d}",
            "time": f"{lt.tm_hour:02d}:{lt.tm_min:02d}",
            "when_words": when_words,
            "default_time": bool(when.default_time),
            "question": QUESTION.format(when=when_words, title=title),
        }
    return None


# ---- the switch and the back-off ------------------------------------------

def _config_dir() -> Path:
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:  # noqa: BLE001
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def path() -> Path:
    env = os.environ.get("JARVIS_PROMISE_FILE")
    return Path(env) if env else _config_dir() / FILE_NAME


class Unreadable(Exception):
    pass


def _read() -> dict:
    """{"on", "declines", "until"}. No file: the defaults. Raises Unreadable."""
    try:
        raw = path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"on": True, "declines": 0, "until": 0.0}
    except OSError as exc:
        raise Unreadable(str(exc)) from exc
    try:
        doc = json.loads(raw)
        on, declines, until = doc["on"], doc["declines"], doc["until"]
        if not isinstance(on, bool) or not isinstance(declines, int) or isinstance(declines, bool) \
                or declines < 0 or not isinstance(until, (int, float)) or isinstance(until, bool):
            raise ValueError("bad field")
    except Exception as exc:  # noqa: BLE001
        raise Unreadable(str(exc)) from exc
    return {"on": on, "declines": declines, "until": float(until)}


def _write(state: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps({"version": 1, **state}, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _day_words(t: float) -> str:
    lt = time.localtime(t)
    return f"{time.strftime('%A', lt)} {lt.tm_mday} {time.strftime('%B', lt)}"


def status(now: Optional[float] = None) -> dict:
    now = time.time() if now is None else now
    with _LOCK:
        try:
            st = _read()
        except Unreadable:
            return {"ok": True, "on": False, "quiet_until": None, "why": SAID_DAMAGED,
                    "switch": SWITCH_LABEL}
    quiet = st["until"] if st["until"] > now else None
    out = {"ok": True, "on": st["on"], "quiet_until": quiet, "switch": SWITCH_LABEL}
    if quiet:
        out["quiet_words"] = _day_words(quiet)
    return out


def offer(text, now: Optional[float] = None) -> dict:
    """{"ok": true, "offer": {...} or null}. Off, quiet or damaged: null,
    with a "why" key ("off", "quiet", "damaged") and nothing read."""
    now = time.time() if now is None else now
    with _LOCK:
        try:
            st = _read()
        except Unreadable:
            return {"ok": True, "offer": None, "why": "damaged"}
    if not st["on"]:
        return {"ok": True, "offer": None, "why": "off"}
    if st["until"] > now:
        return {"ok": True, "offer": None, "why": "quiet"}
    found = find(text, now)
    if found is None:
        return {"ok": True, "offer": None}
    # It answers a promise they just made, so the day's one offer does not hold
    # it back, but it is the day's one, and "no suggestions", Quiet and quiet
    # hours silence it (jarvis_backoff, 2026-12-24).
    if BO is not None:
        if not BO.may_line("promise_offer", now, follow=True):
            return {"ok": True, "offer": None, "why": "quiet"}
        BO.said("promise_offer", now)
    found["yes"], found["no"] = YES_LABEL, NO_LABEL
    return {"ok": True, "offer": found}


def answer(yes: bool, now: Optional[float] = None) -> dict:
    """The owner's tap. Yes: the count is wiped (the app has already set the
    reminder through /api/schedule/add). No: quiet for 1, 7, then 30 days."""
    now = time.time() if now is None else now
    with _LOCK:
        try:
            st = _read()
        except Unreadable:
            st = {"on": True, "declines": 0, "until": 0.0}   # replaced by one that works
        if yes:
            st["declines"], st["until"] = 0, 0.0
            _write(st)
            return {"ok": True, "said": "", "message": ""}
        st["declines"] += 1
        days = SILENCE_DAYS[min(st["declines"], len(SILENCE_DAYS)) - 1]
        st["until"] = now + days * 86400.0
        _write(st)
    said = SAID_NO.format(until=_day_words(st["until"]))
    return {"ok": True, "said": said, "message": said, "quiet_until": st["until"]}


def switch(on: bool) -> dict:
    with _LOCK:
        try:
            st = _read()
        except Unreadable:
            st = {"on": True, "declines": 0, "until": 0.0}
        st["on"] = bool(on)
        if on:
            st["declines"], st["until"] = 0, 0.0
        _write(st)
    said = SAID_ON if on else SAID_OFF
    return {"ok": True, "on": bool(on), "said": said, "message": said}


def handle_post(body, now: Optional[float] = None) -> tuple:
    """(code, answer). {"text"} asks for an offer; {"answer": "yes"|"no"}
    is the owner's tap; {"on": bool} is the switch."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "Send a JSON object."}
    if "on" in body:
        if not isinstance(body["on"], bool):
            return 400, {"ok": False, "error": "\"on\" must be true or false."}
        return 200, switch(body["on"])
    if "answer" in body:
        a = body["answer"]
        if a not in ("yes", "no"):
            return 400, {"ok": False, "error": "\"answer\" must be \"yes\" or \"no\"."}
        return 200, answer(a == "yes", now)
    if "text" in body:
        if not isinstance(body["text"], str):
            return 400, {"ok": False, "error": "\"text\" must be words."}
        return 200, offer(body["text"], now)
    return 400, {"ok": False, "error": "Send \"text\", \"answer\" or \"on\"."}


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap do_GET/do_POST so this module answers /api/promise. The shape
    jarvis_task_board.install uses; the ready plug-in promise-offer names
    this module, so no patch is needed."""
    from urllib.parse import urlsplit
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_promise", False):
        return "promise-offer  offer a reminder for a promise in chat (already on)"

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
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != ROUTE:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = 200, status()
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

    do_GET._jarvis_promise = True   # type: ignore[attr-defined]
    do_POST._jarvis_promise = True  # type: ignore[attr-defined]
    handler_cls.do_GET, handler_cls.do_POST = do_GET, do_POST
    return "promise-offer  offer a reminder for a promise in chat (GET/POST /api/promise)"
