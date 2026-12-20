"""jarvis_coaching.py - the push dial and the pause: how hard Atlas nudges you
about your own habits and goals, and one switch that quiets every such nudge.

NEW MODULE, shipped whole (2026-12-12, the owner's "All of the above" pick of
the self-improvement research, idea 1). Its route comes from its own
install(), called by the drop-in folder `plugins/ready/coaching` - no patch.

WHAT IT IS FOR, IN PLAIN WORDS
Atlas already nudges about the owner's own self-improvement records: a habit
check-in at the time the owner picked, a goal check-in once a week, the week
in review, and a line in the morning briefing when a goal has not moved for a
while. Each of those was built gentle on purpose. This module adds the two
controls the owner asked for so that none of it can ever push harder than
they want:

  * the PUSH DIAL - three positions, one value:
      off     no coaching nudges at all: the check-ins and the week in review
              still go off on the PC's list (so nothing is lost and turning it
              back on needs no setting-up again), but neither app sends a
              notification for them, and the briefing stops pointing out goals
              that have not moved;
      gentle  (the default) exactly what Atlas did before this module: the
              notifications the owner set up, and a briefing note when a goal
              has not moved for two weeks;
      firm    the same notifications, and the briefing note after one week.
  * the PAUSE - "pause coaching for a week": the same quiet as Off, for a
    number of days or until the owner resumes it, after which the dial is
    back to what it was. A holiday or a hard week never needs the owner to
    remember what they had set.

WHAT IT DELIBERATELY DOES NOT DO
  * It never deletes or changes a habit, a goal, a tick or a reminder. Off and
    the pause only decide whether a firing rings, and whether the briefing
    adds its "no movement" sentence.
  * It never quiets anything the owner did not build as coaching: alarms,
    timers, ordinary reminders, calendar alerts and approval cards are not
    touched, whatever the dial says. HUSHED_KINDS is the whole list.
  * It reads nothing about the owner and learns nothing. It holds one small
    file of settings: the dial and the pause's end day. No card either way -
    it only ever narrows or restores the owner's own nudges, like the manner
    dial (jarvis_manner.py).
  * Firm never adds a new notification, a repeat, a sound or a stronger
    word. It moves one threshold (fourteen days to seven) and nothing else.

THE PIECES THAT READ IT
  * jarvis_schedule.py asks hushes(kind) when a job fires, and sends
    `"notify": false` for a hushed coaching kind - the exact key both apps
    already obey (the phone's Schedule.kt `firedFrom`, the desktop's
    coming-up.js).
  * jarvis_goals.py asks stall_days() for the briefing's "no movement" note:
    0 (never) when quiet, 14 when gentle, 7 when firm.
  * jarvis_quick.py answers the chat and Atlas Live sentences ("pause
    coaching for a week", "resume coaching", "set coaching to firm").
  * jarvis_settings_registry.py has one choice row (the dial) and one switch
    row (the pause), so "what can I change?", Settings search and the model's
    change_setting tool all reach the same functions.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import threading
from pathlib import Path
from typing import Optional

FILE_NAME = "coaching.json"

OFF = "off"
GENTLE = "gentle"
FIRM = "firm"
PUSHES = (OFF, GENTLE, FIRM)
DEFAULT = GENTLE

#: The scheduler kinds this dial may quiet, and nothing else. They are the
#: self-improvement nudges: habits (jarvis_habits.KIND, WEEK_KIND) and goals
#: (jarvis_goals.KIND). Alarms, timers, reminders and calendar alerts are not
#: here on purpose and never will be.
HUSHED_KINDS = ("habit_checkin", "goal_checkin", "week_review")

#: The briefing's "no movement for N days" note, per position. 0 = never.
#: Gentle is jarvis_goals.STALL_DAYS (14), so the default changes nothing.
STALL = {OFF: 0, GENTLE: 14, FIRM: 7}

MAX_PAUSE_DAYS = 90

TITLE = "Coaching"
DETAIL = (
    "How hard Atlas nudges you about your own habits and goals. It only "
    "changes the check-ins, the week in review and the briefing's note about "
    "goals that have not moved. Alarms, timers, reminders and approval cards "
    "are never touched.")

LABEL = {
    OFF: "Off - no coaching nudges",
    GENTLE: "Gentle (default)",
    FIRM: "Firm",
}

WHY = {
    OFF: ("Habit and goal check-ins stay on your list but do not notify you, "
          "and the briefing stops pointing out goals that have not moved."),
    GENTLE: ("The check-ins you set up notify you, and the briefing mentions a "
             "goal that has not moved for two weeks."),
    FIRM: ("The same check-ins, and the briefing mentions a goal that has not "
           "moved for one week. Nothing louder and nothing extra."),
}

PAUSE_TITLE = "Pause all coaching"
PAUSE_DETAIL = (
    "The same quiet as Off, for a few days or until you turn it back on. "
    "Nothing is deleted, and the dial goes back to what it was.")

_LOCK = threading.Lock()


# --------------------------------------------------------------------------
#   The file
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    """The folder the rest of the backend uses, found the same way.

    `JARVIS_CONFIG_DIR` wins when it is set: it is the documented way a test
    points this module at a throwaway folder."""
    override = str(os.environ.get("JARVIS_CONFIG_DIR", "") or "").strip()
    if override:
        return Path(override)
    try:
        import jarvis_manner

        return jarvis_manner._config_dir()
    except Exception:  # noqa: BLE001 - a backend without manner still works
        pass
    return Path.home() / ".openjarvis"


def path() -> Path:
    """Where the settings live. Computed, never cached."""
    return _config_dir() / FILE_NAME


def _read() -> dict:
    try:
        raw = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _write(doc: dict) -> None:
    target = path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, target)
    except OSError as exc:
        raise OSError(f"the coaching setting could not be saved: {exc}") from exc


def _today(today=None) -> _dt.date:
    if isinstance(today, _dt.date):
        return today
    if isinstance(today, str):
        return _dt.date.fromisoformat(today)
    return _dt.date.today()


# --------------------------------------------------------------------------
#   Reading
# --------------------------------------------------------------------------

def normalize_push(value) -> str:
    """A position from anything an owner or an app might send, or ""."""
    text = str(value or "").strip().casefold().rstrip(".!")
    if text.startswith("the "):
        text = text[4:]
    if text in PUSHES:
        return text
    for push, label in LABEL.items():
        if text == label.casefold():
            return push
    if text in ("none", "no nudges", "no coaching", "quiet", "silent",
                "off - no coaching nudges", "stop"):
        return OFF
    if text in ("default", "normal", "soft", "easy", "light", "gentle (default)",
                "medium", "usual"):
        return GENTLE
    if text in ("hard", "harder", "strict", "strong", "stronger", "tough"):
        return FIRM
    return ""


def push() -> str:
    """The dial's position. A missing or damaged file means the default."""
    return normalize_push(_read().get("push")) or DEFAULT


def pause_state(today=None) -> dict:
    """{"paused": bool, "until": "YYYY-MM-DD" or None}.

    `until` is the LAST quiet day: a pause of 7 days set on a Monday is quiet
    to the end of the next Sunday. A pause whose last day has passed reads as
    not paused (and is tidied away the next time anything is written)."""
    raw = _read().get("pause")
    if not isinstance(raw, dict):
        return {"paused": False, "until": None}
    until = raw.get("until")
    if until in (None, ""):
        return {"paused": True, "until": None}
    try:
        last = _dt.date.fromisoformat(str(until))
    except ValueError:
        return {"paused": False, "until": None}
    if _today(today) > last:
        return {"paused": False, "until": None}
    return {"paused": True, "until": last.isoformat()}


def paused(today=None) -> bool:
    return bool(pause_state(today)["paused"])


def quiet(today=None) -> bool:
    """True when coaching nudges must not ring: the dial is Off, or paused."""
    return push() == OFF or paused(today)


def hushes(kind: str, today=None) -> bool:
    """Whether a firing of this scheduler kind must go out with
    `"notify": false`. Only the coaching kinds can ever be hushed."""
    return str(kind or "") in HUSHED_KINDS and quiet(today)


def stall_days(today=None) -> int:
    """After how many days without movement the briefing mentions a goal.
    0 means never (Off or paused)."""
    if paused(today):
        return 0
    return STALL[push()]


# --------------------------------------------------------------------------
#   Writing - cardless both ways
# --------------------------------------------------------------------------

def set_push(value) -> str:
    """Save one of the three positions. A made-up value is a ValueError,
    never a silent default."""
    chosen = normalize_push(value)
    if not chosen:
        raise ValueError(f"not one of {PUSHES}: {value!r}")
    with _LOCK:
        doc = _read()
        doc["push"] = chosen
        if not pause_state()["paused"]:
            doc.pop("pause", None)
        _write(doc)
    return chosen


def pause(days: Optional[int] = None, today=None) -> dict:
    """Quiet every coaching nudge for `days` days (today counts as the first),
    or until resume() when `days` is None. Returns pause_state()."""
    if days is not None:
        if isinstance(days, bool) or not isinstance(days, int):
            raise ValueError("the number of days must be a whole number")
        if not 1 <= days <= MAX_PAUSE_DAYS:
            raise ValueError(f"a pause is 1 to {MAX_PAUSE_DAYS} days")
        until = (_today(today) + _dt.timedelta(days=days - 1)).isoformat()
    else:
        until = None
    with _LOCK:
        doc = _read()
        doc["pause"] = {"until": until}
        _write(doc)
    return pause_state(today)


def resume() -> dict:
    """End a pause at once. The dial is left as it was."""
    with _LOCK:
        doc = _read()
        doc.pop("pause", None)
        _write(doc)
    return pause_state()


# --------------------------------------------------------------------------
#   Words
# --------------------------------------------------------------------------

def _day_words(iso: str, today=None) -> str:
    day = _dt.date.fromisoformat(iso)
    gap = (day - _today(today)).days
    if gap == 0:
        return "the end of today"
    if gap == 1:
        return "the end of tomorrow"
    return f"the end of {day.strftime('%A')} {day.day} {day.strftime('%B')}"


def said_push(value: str) -> str:
    chosen = normalize_push(value) or DEFAULT
    line = {
        OFF: ("Coaching is off. Your habits and goals are kept, but their "
              "check-ins won't notify you, and the briefing won't point out "
              "goals that haven't moved."),
        GENTLE: ("Coaching is gentle: your check-ins notify you, and the "
                 "briefing mentions a goal that hasn't moved for two weeks."),
        FIRM: ("Coaching is firm: the same check-ins, and the briefing "
               "mentions a goal that hasn't moved for one week."),
    }[chosen]
    if chosen != OFF and paused():
        line += " It stays paused until you resume it or the pause ends."
    return line


def said_pause(state: dict, today=None) -> str:
    if not state.get("paused"):
        return "Coaching is back on."
    if state.get("until"):
        return ("Coaching is paused until " + _day_words(state["until"], today)
                + ". Nothing is deleted, and it comes back by itself.")
    return ("Coaching is paused until you turn it back on. Nothing is deleted. "
            "Say \"resume coaching\" when you're ready.")


def status_words(today=None) -> str:
    """One line for "how hard are you pushing me?"."""
    p = pause_state(today)
    head = "Coaching is " + LABEL[push()].split(" - ")[0].replace(" (default)", "").lower() + "."
    if p["paused"]:
        if p["until"]:
            return head + " It's paused until " + _day_words(p["until"], today) + "."
        return head + " It's paused until you turn it back on."
    return head + " " + WHY[push()]


# --------------------------------------------------------------------------
#   Chat and Live (jarvis_quick.py calls these)
# --------------------------------------------------------------------------

def handle_set(value) -> tuple:
    """Set the dial from a sentence or a route: (ok, push_now, said)."""
    try:
        chosen = set_push(value)
    except ValueError:
        return False, push(), ("Coaching can be off, gentle or firm. Which one?")
    except OSError as exc:
        return False, push(), f"I couldn't save that: {exc}"
    return True, chosen, said_push(chosen)


def handle_pause(days: Optional[int] = None, today=None) -> tuple:
    """Pause from a sentence or a route: (ok, said)."""
    try:
        state_now = pause(days, today)
    except ValueError as exc:
        return False, f"I couldn't pause coaching: {exc}."
    except OSError as exc:
        return False, f"I couldn't save that: {exc}"
    return True, said_pause(state_now, today)


def handle_resume() -> tuple:
    try:
        was = paused()
        resume()
    except OSError as exc:
        return False, f"I couldn't save that: {exc}"
    if not was:
        return True, "Coaching wasn't paused. " + status_words()
    return True, said_pause({"paused": False})


# --------------------------------------------------------------------------
#   The route - installed by the loader
# --------------------------------------------------------------------------

STATE_PATH = "/api/coaching"


def state(today=None) -> dict:
    """The setting as both apps draw it. Read fresh every time."""
    p = pause_state(today)
    return {
        "ok": True,
        "push": push(),
        "default": DEFAULT,
        "title": TITLE,
        "detail": DETAIL,
        "choices": [{"id": c, "label": LABEL[c], "why": WHY[c]} for c in PUSHES],
        "paused": p["paused"],
        "paused_until": p["until"],
        "pause_title": PAUSE_TITLE,
        "pause_detail": PAUSE_DETAIL,
        "max_pause_days": MAX_PAUSE_DAYS,
        "quiet": quiet(today),
        "status": status_words(today),
    }


_KEYS = {"push", "pause", "days"}


def handle_get(route: str, query: str = "") -> tuple:
    if route != STATE_PATH:
        return 404, {"ok": False, "error": "not_found"}
    return 200, state()


def _refusal(code: str, sentence: str) -> dict:
    """A refusal both apps can say: the sentence in `error` and `message`
    (the fields their shared readers look in), and the short reason in
    `code` for a test or a log."""
    return {"ok": False, "error": sentence, "message": sentence, "code": code}


def handle_post(route: str, body: object) -> tuple:
    """POST /api/coaching with ONE change:
      {"push": "off"|"gentle"|"firm"}
      {"pause": true, "days": 1..90}   (days left out: until resumed)
      {"pause": false}                 (resume)
    Cardless either way. A made-up value is refused in words."""
    if route != STATE_PATH:
        return 404, {"ok": False, "error": "not_found"}
    if not isinstance(body, dict):
        return 400, _refusal("bad_body", "the request body must be a JSON object")
    unknown = sorted(set(body) - _KEYS)
    if unknown:
        return 400, _refusal("unknown_setting",
                            f"coaching has no setting called {unknown[0]}")
    if "push" in body and "pause" in body:
        return 400, _refusal("one_change", "change the dial or the pause, one at a time")
    if "days" in body and body.get("pause") is not True:
        return 400, _refusal("bad_value", "days only goes with a pause")
    if "push" in body:
        ok, _now, message = handle_set(body.get("push"))
    elif body.get("pause") is True:
        days = body.get("days")
        ok, message = handle_pause(days if days is not None else None)
    elif body.get("pause") is False:
        ok, message = handle_resume()
    else:
        return 400, _refusal("bad_value", "send push, or pause true or false")
    if not ok:
        out = state()
        out.update(_refusal("bad_value", message))
        return 400, out
    out = state()
    # `said` is what the desktop page words its line from; `message` is the
    # field the phone's shared write reader (DesktopWrite.classify) reads.
    out["said"] = message
    out["message"] = message
    return 200, out


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET`/`do_POST` so this module answers its own
    route; every other request goes to the original untouched. The same shape
    jarvis_answer_style.install() uses, which is why no patch is needed."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_coaching", False):
        return "coaching       the push dial and pause (already on)"

    from urllib.parse import urlsplit

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        parts = urlsplit(str(getattr(self, "path", "") or ""))
        route = parts.path.rstrip("/")
        if route != STATE_PATH:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get(route, parts.query)
        except Exception as exc:                  # noqa: BLE001 - never a traceback page
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        parts = urlsplit(str(getattr(self, "path", "") or ""))
        route = parts.path.rstrip("/")
        if route != STATE_PATH:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:
            body = None
        try:
            code, out = handle_post(route, body)
        except Exception as exc:                  # noqa: BLE001 - never a traceback page
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_coaching = True
    do_POST._jarvis_coaching = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "coaching       the push dial and pause (GET/POST /api/coaching)"
