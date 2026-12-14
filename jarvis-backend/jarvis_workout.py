"""jarvis_workout.py - the workout coach: your own training style, kept on
this PC and used by the coach's own code (the owner's request of 2026-12-12:
"I want a workout coach that adapts to what I know about working out, logs my
progress and more. I have a very unique style." and then "Build all 7").

NEW MODULE, shipped whole. Its routes come from its own install(), called by
the drop-in folder `plugins/ready/workout` - there is no patch to
`jarvis_hud.py` (plugins/loader/README.md), the same shape as the habit
check-ins and the mood log.

THE SEVEN STEPS, AND WHICH ONE THIS IS
The owner picked seven steps, built one pull request at a time:
  1. the style profile (THIS FILE TODAY): how the owner trains, in their own
     words, plus a few settings the coach's code reads - weight units, days a
     week, rest between sets, how to move forward, and things to stay away
     from;
  2. logging a workout by voice or chat;
  3. progress views;
  4. next-session ideas;
  5. a recovery check;
  6. a workout mode on the phone;
  7. phone health data, only if the owner turns it on.
Each later step adds to this module; nothing here is a placeholder for them.

THE STYLE IS THE OWNER'S, NOT A PROGRAM
There is no built-in plan, no template and no list of "correct" exercises.
`words` holds the owner's own description of how they train, whatever it is -
heavy singles, bag rounds, long walks, a mix nobody else does - and the five
settings beside it are the only things the coach's code reads to adapt:
  * units           - "lb" or "kg", what a logged weight means;
  * days_per_week   - 0 to 7, or none: how often the owner said they train;
  * rest_seconds    - 15 to 600: the rest between sets the timer will use;
  * progress        - "weight", "reps", "feel" or "off": how a next-session
                      idea moves forward, and "off" means no ideas at all;
  * avoid           - the owner's own words for what to stay away from.
Nothing is guessed from the words: the code never reads `words` to change a
number, so a description can say anything without moving a setting.

SAFE BY DESIGN, NOT BY A CARD
  * No medical claims, no diagnosis and no promise about the body anywhere in
    this file's sentences. The avoid field is stored as the owner wrote it and
    is never interpreted.
  * Nothing here pushes harder. The settings can only slow the coach down
    ("off" stops ideas entirely), and later steps keep that rule: rest days
    count as progress.
  * It learns NOTHING and sends NOTHING. No import of a memory or learning
    module, no network call, no model call, no child process -
    `backend/test_workout.py` proves it from the source, the same way
    `test_learning_exclusion.py` does for habits and mood.
  * It raises NO card. Writing your own style is personal logging, like
    ticking a to-do; `jarvis_gate` is not imported.

WHAT IS KEPT, AND WHERE
`workout.db` in the Atlas settings folder, beside habits.db and mood.db
(JARVIS_WORKOUT_DB overrides it, for the tests). One row today, the profile.
Nothing is written to a log beyond which fields changed - never their values.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Optional

import jarvis_sqlite

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

# --------------------------------------------------------------------------
#   Numbers and words
# --------------------------------------------------------------------------

MAX_WORDS = 1500      # the owner's own description of how they train
MAX_AVOID = 300       # the owner's own words for what to stay away from
MIN_REST = 15         # seconds
MAX_REST = 600
DEFAULT_REST = 90
UNITS = ("lb", "kg")
DEFAULT_UNITS = "lb"  # the owner is in the United States; one tap changes it
PROGRESS = ("weight", "reps", "feel", "off")
DEFAULT_PROGRESS = "feel"

#: What each way of moving forward means, in the words both apps show.
PROGRESS_WORDS = {
    "weight": "Add a little weight when the last session went well.",
    "reps": "Add a rep when the last session went well.",
    "feel": "Keep it the same unless you say it felt easy.",
    "off": "No next-session ideas.",
}

#: The sentences both apps show, word for word - the PC's own copy.
WORDS = {
    "title": "Workout coach",
    "detail": ("Your own way of training, in your words. Atlas keeps it on your PC, never "
               "learns from it, and the coach's suggestions follow it. There is no built-in "
               "plan: whatever you do is the plan."),
    "words_hint": "How you train, in your own words",
    "avoid_hint": "Anything to stay away from (optional)",
    "saved": "Saved your workout style.",
    "cleared": "Cleared your workout style. Your settings are back to the start.",
    "empty": ('No workout style yet. Say "my workout style is ..." or type it in the '
              "Workout card."),
    "safety": ("Atlas is not a doctor or a trainer. If something hurts, stop, and check with "
               "a doctor or physio."),
}

# --------------------------------------------------------------------------
#   Where
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def db_path() -> Path:
    env = os.environ.get("JARVIS_WORKOUT_DB")
    return Path(env) if env else _config_dir() / "workout.db"


_SCHEMA = """
CREATE TABLE IF NOT EXISTS profile (
    id             TEXT PRIMARY KEY CHECK (id = 'me'),
    words          TEXT NOT NULL DEFAULT '',
    units          TEXT NOT NULL DEFAULT 'lb',
    days_per_week  INTEGER,
    rest_seconds   INTEGER NOT NULL DEFAULT 90,
    progress       TEXT NOT NULL DEFAULT 'feel',
    avoid          TEXT NOT NULL DEFAULT '',
    changed        REAL NOT NULL
);
"""

_LOCK = threading.RLock()


def _connect() -> sqlite3.Connection:
    """A connection that CLOSES when its `with` block ends (jarvis_sqlite)."""
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    jarvis_sqlite.ensure_schema(path, lambda c: c.executescript(_SCHEMA))
    c = jarvis_sqlite.connect(path, timeout=30)
    c.row_factory = sqlite3.Row
    return c


# --------------------------------------------------------------------------
#   The profile
# --------------------------------------------------------------------------

def _blank() -> dict:
    return {"words": "", "units": DEFAULT_UNITS, "days_per_week": None,
            "rest_seconds": DEFAULT_REST, "progress": DEFAULT_PROGRESS, "avoid": "",
            "changed": None, "set": False}


def _clean_text(value, most: int, what: str) -> str:
    t = " ".join(str(value or "").split())
    if len(t) > most:
        raise ValueError(f"{what} is longer than {most} characters")
    return t


def _units(value) -> str:
    t = str(value or "").strip().lower()
    t = {"pounds": "lb", "pound": "lb", "lbs": "lb", "kilos": "kg", "kilo": "kg",
         "kilograms": "kg", "kilogram": "kg", "kgs": "kg"}.get(t, t)
    if t not in UNITS:
        raise ValueError("Units are lb or kg.")
    return t


def _days(value) -> Optional[int]:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, bool):
        raise ValueError("Days a week is a whole number from 0 to 7.")
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if not isinstance(value, int) or not 0 <= value <= 7:
        raise ValueError("Days a week is a whole number from 0 to 7.")
    return value


def _rest(value) -> int:
    if isinstance(value, bool):
        raise ValueError(f"Rest is a whole number of seconds from {MIN_REST} to {MAX_REST}.")
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if not isinstance(value, int) or not MIN_REST <= value <= MAX_REST:
        raise ValueError(f"Rest is a whole number of seconds from {MIN_REST} to {MAX_REST}.")
    return value


def _progress(value) -> str:
    t = str(value or "").strip().lower()
    if t not in PROGRESS:
        raise ValueError("How to move forward is weight, reps, feel or off.")
    return t


def _view(row) -> dict:
    if row is None:
        return _blank()
    return {"words": str(row["words"] or ""), "units": str(row["units"]),
            "days_per_week": None if row["days_per_week"] is None else int(row["days_per_week"]),
            "rest_seconds": int(row["rest_seconds"]), "progress": str(row["progress"]),
            "avoid": str(row["avoid"] or ""), "changed": float(row["changed"]), "set": True}


def profile() -> dict:
    """The owner's style and settings, or the starting values when none is
    saved (`set` false)."""
    with _LOCK, _connect() as c:
        row = c.execute("SELECT * FROM profile WHERE id = 'me'").fetchone()
    return _view(row)


_FIELDS = ("words", "units", "days_per_week", "rest_seconds", "progress", "avoid")


def save(fields: dict) -> dict:
    """Change only the fields given; every other field keeps its value. A bad
    value refuses the whole change and stores nothing."""
    if not isinstance(fields, dict):
        raise ValueError("need a JSON object")
    given = {k: fields[k] for k in _FIELDS if k in fields}
    if not given:
        raise ValueError("Nothing to change: give words, units, days_per_week, "
                         "rest_seconds, progress or avoid.")
    clean = {}
    if "words" in given:
        clean["words"] = _clean_text(given["words"], MAX_WORDS, "Your workout style")
    if "avoid" in given:
        clean["avoid"] = _clean_text(given["avoid"], MAX_AVOID, "The things to avoid")
    if "units" in given:
        clean["units"] = _units(given["units"])
    if "days_per_week" in given:
        clean["days_per_week"] = _days(given["days_per_week"])
    if "rest_seconds" in given:
        clean["rest_seconds"] = _rest(given["rest_seconds"])
    if "progress" in given:
        clean["progress"] = _progress(given["progress"])
    now = time.time()
    with _LOCK, _connect() as c:
        cur = _view(c.execute("SELECT * FROM profile WHERE id = 'me'").fetchone())
        cur.update(clean)
        c.execute(
            """INSERT INTO profile (id, words, units, days_per_week, rest_seconds, progress,
                   avoid, changed) VALUES ('me',?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                   words=excluded.words, units=excluded.units,
                   days_per_week=excluded.days_per_week, rest_seconds=excluded.rest_seconds,
                   progress=excluded.progress, avoid=excluded.avoid, changed=excluded.changed""",
            (cur["words"], cur["units"], cur["days_per_week"], cur["rest_seconds"],
             cur["progress"], cur["avoid"], now))
        row = c.execute("SELECT * FROM profile WHERE id = 'me'").fetchone()
    _audit("workout.profile", {"fields": sorted(clean)})
    return {"ok": True, "profile": _view(row), "said": WORDS["saved"]}


def clear() -> dict:
    """Forget the style and put every setting back to its starting value. At
    once, no card: it is the owner's own row."""
    with _LOCK, _connect() as c:
        cur = c.execute("DELETE FROM profile WHERE id = 'me'")
        removed = cur.rowcount > 0
    if removed:
        _audit("workout.profile.clear", {})
    return {"ok": True, "removed": bool(removed), "profile": _blank(),
            "said": WORDS["cleared"]}


def rest_words(seconds: int) -> str:
    """90 -> "1 minute 30 seconds", 120 -> "2 minutes", 45 -> "45 seconds"."""
    m, s = divmod(int(seconds), 60)
    parts = []
    if m:
        parts.append(f"{m} minute{'s' if m != 1 else ''}")
    if s:
        parts.append(f"{s} second{'s' if s != 1 else ''}")
    return " ".join(parts) or "0 seconds"


def describe(p: Optional[dict] = None) -> str:
    """The profile read back in plain sentences - what the owner said, never a
    comment on it."""
    p = p or profile()
    lines = []
    if p.get("words"):
        lines.append(f'Your style: "{p["words"]}"')
    else:
        lines.append(WORDS["empty"])
    days = p.get("days_per_week")
    lines.append("Days a week: " + (str(days) if days is not None else "not set") + ".")
    lines.append(f"Weights in {p['units']}.")
    lines.append(f"Rest between sets: {rest_words(p['rest_seconds'])}.")
    lines.append(f"Moving forward: {p['progress']} - {PROGRESS_WORDS[p['progress']]}")
    if p.get("avoid"):
        lines.append(f'Staying away from: "{p["avoid"]}"')
    return "\n".join(lines)


# --------------------------------------------------------------------------
#   Chat: "my workout style is ...", "show my workout style", "use kilos for
#   my workouts", "I train 4 days a week", "rest 90 seconds between sets",
#   "progress my workouts by adding reps", "no workout suggestions",
#   "avoid in my workouts: jumping", "clear my workout style".
# --------------------------------------------------------------------------
# The model-free fast path (jarvis_quick) reaches these through the scheduler's
# seam, never by name - the same way habits and mood do - so the chat module
# that can learn facts never touches this store. It is NOT a model tool.
# Every pattern is a WHOLE sentence, so anything longer is ordinary chat.

_STYLE = r"(?:workout|training|exercise|gym|fitness)"
_NUM = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
        "seven": 7, "every": 7}

_P_WORDS = re.compile(
    r"(?:my\s+" + _STYLE + r"\s+style\s+is|"
    r"(?:set|save|update|change)\s+my\s+" + _STYLE + r"\s+style\s+(?:to|as)|"
    r"here(?:'s|\s+is)\s+how\s+i\s+(?:train|work\s*out)|"
    r"this\s+is\s+how\s+i\s+(?:train|work\s*out)|"
    r"my\s+" + _STYLE + r"\s+style\s*[:=-])"
    r"\s*[:,-]?\s+(?P<words>.+)")
_P_SHOW = re.compile(
    r"(?:(?:show|tell|read|give)\s+(?:me\s+)?my\s+" + _STYLE + r"\s+(?:style|profile|settings)|"
    r"what(?:'s|\s+is)\s+my\s+" + _STYLE + r"\s+(?:style|profile|settings)|"
    r"my\s+" + _STYLE + r"\s+(?:style|profile|settings))")
_P_CLEAR = re.compile(
    r"(?:clear|delete|erase|reset|forget|remove)\s+my\s+" + _STYLE + r"\s+(?:style|profile)")
_UNIT = r"(kg|kgs|kilos?|kilograms?|lbs?|pounds?)"
_P_UNITS = re.compile(
    r"(?:use|set|switch|change)\s+(?:my\s+)?(?:workout|gym|training|lifting)\s+"
    r"(?:units?|weights?)\s+(?:to|in)\s+" + _UNIT + r"|"
    r"(?:use|switch\s+to)\s+" + _UNIT + r"\s+for\s+(?:my\s+)?"
    r"(?:workouts?|lifting|training|the\s+gym)|"
    r"log\s+my\s+(?:workout\s+|gym\s+)?weights?\s+in\s+" + _UNIT)
_P_DAYS = re.compile(
    r"i\s+(?:train|work\s*out|lift|exercise|go\s+to\s+the\s+gym)\s+"
    r"(?P<n>[0-7]|zero|one|two|three|four|five|six|seven|every)\s*"
    r"(?:days?|times?)\s+(?:a|per|each)\s+week|"
    r"i\s+(?:train|work\s*out|lift|exercise)\s+every\s+day")
_P_REST = re.compile(
    r"(?:set\s+my\s+rest(?:\s+time)?\s+(?:to\s+)?|rest\s+(?:for\s+)?|i\s+rest\s+(?:for\s+)?)"
    r"(?P<n>\d{1,3}(?:\.\d)?)\s*(?P<unit>seconds?|secs?|s|minutes?|mins?|m)"
    r"\s+between\s+sets|"
    r"set\s+my\s+rest\s+between\s+sets\s+to\s+"
    r"(?P<n2>\d{1,3}(?:\.\d)?)\s*(?P<unit2>seconds?|secs?|s|minutes?|mins?|m)")
_P_PROGRESS = re.compile(
    r"(?:progress|move\s+forward|advance)\s+(?:me\s+|my\s+workouts\s+)?(?:by\s+)?"
    r"(?:adding\s+)?(?P<how>weight|reps|feel)|"
    r"(?P<off>no|stop|turn\s+off)\s+(?:the\s+)?(?:workout|training|next[\s-]session)\s+"
    r"(?:suggestions|ideas)")
_P_AVOID = re.compile(
    r"(?:avoid\s+in\s+my\s+workouts|things\s+to\s+avoid\s+in\s+(?:my\s+)?workouts|"
    r"in\s+my\s+workouts\s+avoid|workouts?\s+avoid)\s*[:,-]?\s+(?P<words>.+)")


def _raw_tail(raw: Optional[str], tail: str) -> str:
    """The owner's own capitals for a tail the grammar matched lower-case,
    when the raw sentence holds it; the lower-case tail otherwise."""
    if raw:
        flat = " ".join(str(raw).split())
        i = flat.lower().rfind(tail)
        if i >= 0:
            return flat[i:i + len(tail)]
    return tail


def parse_phrase(s: str, raw: Optional[str] = None):
    """(kind, fields) when the whole sentence is a workout-style command, else
    None. kind is "words", "show", "clear", "set" (fields: the changed
    settings) or "avoid"."""
    s = " ".join(str(s or "").split()).strip().lower().rstrip(".!")
    if not s or len(s) > MAX_WORDS + 60:
        return None
    m = _P_WORDS.fullmatch(s)
    if m:
        return "words", {"words": _raw_tail(raw, m.group("words"))}
    m = _P_AVOID.fullmatch(s)
    if m:
        return "avoid", {"avoid": _raw_tail(raw, m.group("words"))}
    if len(s) > 120:
        return None
    if _P_SHOW.fullmatch(s):
        return "show", {}
    if _P_CLEAR.fullmatch(s):
        return "clear", {}
    m = _P_UNITS.fullmatch(s)
    if m:
        return "set", {"units": _units(next(g for g in m.groups() if g))}
    m = _P_DAYS.fullmatch(s)
    if m:
        n = m.group("n")
        days = 7 if n is None else (int(n) if n.isdigit() else _NUM[n])
        return "set", {"days_per_week": days}
    m = _P_REST.fullmatch(s)
    if m:
        n = float(m.group("n") or m.group("n2"))
        unit = m.group("unit") or m.group("unit2")
        secs = n * 60 if unit.startswith("m") else n
        if secs != int(secs):
            return None
        return "set", {"rest_seconds": int(secs)}
    m = _P_PROGRESS.fullmatch(s)
    if m:
        return "set", {"progress": "off" if m.group("off") else m.group("how")}
    return None


def run_phrase(kind: str, f: dict) -> str:
    """Do what a tap would do and answer in one or two plain sentences."""
    try:
        if kind == "show":
            return describe()
        if kind == "clear":
            return clear()["said"]
        if kind in ("words", "avoid", "set"):
            out = save(dict(f))
            p = out["profile"]
            if kind == "words":
                return (WORDS["saved"] + " The coach's suggestions will follow it. "
                        'Say "show my workout style" to read it back.')
            if kind == "avoid":
                return f'Saved. Atlas will keep "{p["avoid"]}" out of its workout ideas.'
            key = next(iter(f))
            if key == "units":
                return f"Saved. Your workout weights are in {p['units']} now."
            if key == "days_per_week":
                return f"Saved: {p['days_per_week']} days a week."
            if key == "rest_seconds":
                return f"Saved: {rest_words(p['rest_seconds'])} of rest between sets."
            if key == "progress":
                return f"Saved. {PROGRESS_WORDS[p['progress']]}"
            return WORDS["saved"]
    except ValueError as exc:
        return str(exc)
    except Exception as exc:                                     # noqa: BLE001
        return f"That workout step could not be done ({type(exc).__name__})."
    return "I did not understand that workout step."


# --------------------------------------------------------------------------
#   The routes both apps call
# --------------------------------------------------------------------------

PREFIX = "/api/workout"
PROFILE_PATH = PREFIX + "/profile"

_ROUTES_GET = (PROFILE_PATH,)
_ROUTES_POST = (PROFILE_PATH,)

_NOT_HERE = "That address is not part of the workout coach on this PC."


def _limits() -> dict:
    return {"words": MAX_WORDS, "avoid": MAX_AVOID, "rest_min": MIN_REST,
            "rest_max": MAX_REST, "units": list(UNITS), "progress": list(PROGRESS)}


def handle_get(route: str, query: str = "") -> tuple:
    if route == PROFILE_PATH:
        return 200, {"ok": True, "profile": profile(), "limits": _limits(),
                     "choices": dict(PROGRESS_WORDS), "words": dict(WORDS)}
    return 404, {"ok": False, "error": _NOT_HERE}


def handle_post(route: str, body) -> tuple:
    if route not in _ROUTES_POST:
        return 404, {"ok": False, "error": _NOT_HERE}
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "need a JSON object"}
    try:
        if route == PROFILE_PATH:
            # Strictly a yes: {"clear": "false"} must not wipe the profile.
            if body.get("clear") is True or body.get("clear") == 1:
                return 200, clear()
            return 200, save(body)
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc)}
    except Exception as exc:
        return 503, {"ok": False, "error": type(exc).__name__}
    return 404, {"ok": False, "error": _NOT_HERE}


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET`/`do_POST` so /api/workout/... is answered here,
    after the server's own origin and token checks. Every other request goes
    straight to the original - the reason this feature needs no patch."""
    global _ARMED
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(post0, "_jarvis_workout", False):
        _ARMED = True
        return "  workout    Workout coach (already on)"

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

    def _parts(self):
        from urllib.parse import urlsplit
        p = urlsplit(str(getattr(self, "path", "") or ""))
        return p.path.rstrip("/"), p.query

    def _ours(route: str) -> bool:
        return route == PREFIX or route.startswith(PREFIX + "/")

    def do_GET(self):
        route, query = _parts(self)
        if not _ours(route):
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get(route, query)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route, _query = _parts(self)
        if not _ours(route):
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:
            body = None
        try:
            code, out = handle_post(route, body)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_workout = True
    do_POST._jarvis_workout = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    _ARMED = True
    try:
        has = profile()["set"]
    except Exception:
        has = False
    return ("  workout    Workout coach: " + ("your style is saved" if has else "no style yet")
            + " (GET/POST /api/workout/profile)")


_ARMED = False


def _audit(event: str, detail: dict) -> None:
    """Which fields changed - never their values."""
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


def _reset_for_tests() -> None:
    global _ARMED
    _ARMED = False
