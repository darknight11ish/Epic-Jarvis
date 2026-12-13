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
  1. the style profile: how the owner trains, in their own words, plus a few
     settings the coach's code reads - weight units, days a week, rest
     between sets, how to move forward, and things to stay away from;
  2. logging a workout by voice or chat (the workout log, below);
  3. progress views: history and bests per exercise, read from the log only
     (a best is a number the owner logged; nothing is estimated);
  4. next-session ideas: from the owner's own last sessions and the progress
     setting they picked; ideas only, the owner decides;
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
(JARVIS_WORKOUT_DB overrides it, for the tests). One row for the profile,
and one row per logged entry (step 2).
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
#   Step 2: the workout log (2026-12-12)
# --------------------------------------------------------------------------
# One row per thing the owner did: an exercise in their own words and only the
# numbers they gave - sets, reps, a weight, minutes, rounds - plus how it felt
# and a note. Nothing is required but the name, because the owner's style is
# theirs: "20 push ups", "5 rounds on the bag" and "bench 3x8 at 135" are all
# whole entries. The PC never fills in a number the owner did not say.
#
# Logged from chat (typed, or spoken on either app - the PC hears the clip and
# reads the words the same way) or from the Workout card. No card, at once:
# it is the owner's own log, like a mood tap. A wrong entry is removed with
# "undo my last workout log" or the row's Delete.

MAX_EXERCISE = 80
MAX_NOTE = 300
MAX_SETS = 50
MAX_REPS = 1000
MAX_WEIGHT = 2000.0
MAX_MINUTES = 600.0
MAX_ROUNDS = 100
MAX_DAYS_BACK = 366
DEFAULT_LOG_DAYS = 30
MAX_LOG_ROWS = 500
FEELS = ("easy", "ok", "hard")
_FEEL_WORDS = {"easy": "easy", "light": "easy", "ok": "ok", "okay": "ok", "fine": "ok",
               "good": "ok", "hard": "hard", "tough": "hard", "heavy": "hard"}
SOURCES = ("chat", "app")

_LOG_SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    day       TEXT NOT NULL,
    at        REAL NOT NULL,
    exercise  TEXT NOT NULL,
    sets      INTEGER,
    reps      INTEGER,
    weight    REAL,
    unit      TEXT,
    minutes   REAL,
    rounds    INTEGER,
    feel      TEXT,
    note      TEXT NOT NULL DEFAULT '',
    source    TEXT NOT NULL DEFAULT 'app'
);
CREATE INDEX IF NOT EXISTS entries_day ON entries(day);
"""

LOG_WORDS = {
    "logged": "Logged",
    "removed": "Removed that workout entry.",
    "nothing_to_undo": "There is nothing in your workout log to undo.",
    "empty_log": ('Nothing logged yet. Say "log bench press 3 sets of 8 at 135" or '
                  '"I did 20 push ups", or use the Log part of the Workout card.'),
    "chat_tip": ('Mid-workout, just say it: "log 3 sets of 8 squats at 185", '
                 '"I did 20 push ups", "log 5 rounds on the bag, felt hard".'),
}


def _today(now: Optional[float] = None) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(time.time() if now is None else now))


def _whole(value, low: int, high: int, what: str) -> Optional[int]:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, bool):
        raise ValueError(f"{what} is a whole number from {low} to {high}.")
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{what} is a whole number from {low} to {high}.")
    return value


def _amount(value, high: float, what: str) -> Optional[float]:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, bool):
        raise ValueError(f"{what} is a number above 0 and up to {high:g}.")
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{what} is a number above 0 and up to {high:g}.") from None
    if not (0 < v <= high) or v != v:
        raise ValueError(f"{what} is a number above 0 and up to {high:g}.")
    return round(v, 2)


def _feel(value) -> Optional[str]:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    t = _FEEL_WORDS.get(str(value).strip().lower())
    if t is None:
        raise ValueError("How it felt is easy, ok or hard.")
    return t


def _day(value, now: Optional[float] = None) -> str:
    if value is None or (isinstance(value, str) and not value.strip()):
        return _today(now)
    t = str(value).strip()
    try:
        d = time.strptime(t, "%Y-%m-%d")
    except ValueError:
        raise ValueError("The day is written YYYY-MM-DD.") from None
    when = time.mktime(d)
    stamp = time.time() if now is None else now
    if t > _today(now):
        raise ValueError("A workout cannot be logged for a day that has not come yet.")
    if stamp - when > (MAX_DAYS_BACK + 1) * 86400:
        raise ValueError(f"A workout can be logged up to {MAX_DAYS_BACK} days back.")
    return t


def _num_words(v: Optional[float]) -> str:
    if v is None:
        return ""
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


def entry_summary(e: dict) -> str:
    """One plain line both apps show: "Bench press: 3 sets of 8 at 135 lb,
    felt easy." Only the numbers the owner gave; the note is not in it."""
    bits = []
    if e.get("sets") and e.get("reps"):
        bits.append(f"{e['sets']} set{'s' if e['sets'] != 1 else ''} of {e['reps']}")
    elif e.get("sets"):
        bits.append(f"{e['sets']} set{'s' if e['sets'] != 1 else ''}")
    elif e.get("reps"):
        bits.append(f"{e['reps']} rep{'s' if e['reps'] != 1 else ''}")
    if e.get("rounds"):
        bits.append(f"{e['rounds']} round{'s' if e['rounds'] != 1 else ''}")
    if e.get("minutes"):
        m = _num_words(e["minutes"])
        bits.append(f"{m} minute{'s' if m != '1' else ''}")
    line = str(e.get("exercise") or "Workout")
    line = line[:1].upper() + line[1:]
    if bits:
        line += ": " + ", ".join(bits)
    if e.get("weight"):
        line += f" at {_num_words(e['weight'])} {e.get('unit') or DEFAULT_UNITS}"
    if e.get("feel"):
        line += f", felt {e['feel']}"
    return line + "."


def _entry_view(row) -> dict:
    e = {"id": int(row["id"]), "day": str(row["day"]), "at": float(row["at"]),
         "exercise": str(row["exercise"]),
         "sets": None if row["sets"] is None else int(row["sets"]),
         "reps": None if row["reps"] is None else int(row["reps"]),
         "weight": None if row["weight"] is None else float(row["weight"]),
         "unit": None if row["unit"] is None else str(row["unit"]),
         "minutes": None if row["minutes"] is None else float(row["minutes"]),
         "rounds": None if row["rounds"] is None else int(row["rounds"]),
         "feel": None if row["feel"] is None else str(row["feel"]),
         "note": str(row["note"] or ""), "source": str(row["source"])}
    e["summary"] = entry_summary(e)
    return e


def _log_connect() -> sqlite3.Connection:
    c = _connect()
    c.executescript(_LOG_SCHEMA)
    return c


_ENTRY_FIELDS = ("exercise", "sets", "reps", "weight", "unit", "minutes", "rounds", "feel",
                 "note", "day")


def log_entry(fields: dict, *, source: str = "app", now: Optional[float] = None) -> dict:
    """Add one entry. Only the name is required. A weight with no unit takes
    the profile's units. A bad value refuses the whole entry."""
    if not isinstance(fields, dict):
        raise ValueError("need a JSON object")
    exercise = _clean_text(fields.get("exercise"), MAX_EXERCISE, "The exercise name")
    note = _clean_text(fields.get("note"), MAX_NOTE, "The note")
    if not exercise:
        if not note:
            raise ValueError("Give the exercise a name, like bench press or bag rounds.")
        exercise = "Workout"
    sets = _whole(fields.get("sets"), 1, MAX_SETS, "Sets")
    reps = _whole(fields.get("reps"), 1, MAX_REPS, "Reps")
    rounds = _whole(fields.get("rounds"), 1, MAX_ROUNDS, "Rounds")
    weight = _amount(fields.get("weight"), MAX_WEIGHT, "The weight")
    minutes = _amount(fields.get("minutes"), MAX_MINUTES, "Minutes")
    feel = _feel(fields.get("feel"))
    day = _day(fields.get("day"), now)
    unit = None
    if weight is not None:
        given = fields.get("unit")
        unit = _units(given) if given not in (None, "") else profile()["units"]
    src = source if source in SOURCES else "app"
    stamp = time.time() if now is None else now
    with _LOCK, _log_connect() as c:
        cur = c.execute(
            "INSERT INTO entries (day, at, exercise, sets, reps, weight, unit, minutes, rounds, "
            "feel, note, source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (day, stamp, exercise, sets, reps, weight, unit, minutes, rounds, feel, note, src))
        row = c.execute("SELECT * FROM entries WHERE id = ?", (cur.lastrowid,)).fetchone()
    _audit("workout.log", {"fields": sorted(k for k in _ENTRY_FIELDS
                                            if fields.get(k) not in (None, ""))})
    e = _entry_view(row)
    said = f"{LOG_WORDS['logged']}. {e['summary']}"
    if e["note"]:
        said += f' Note: "{e["note"]}"'
    return {"ok": True, "entry": e, "said": said}


def log_entries(days: int = DEFAULT_LOG_DAYS, now: Optional[float] = None) -> list:
    """The last `days` days of entries, newest first (at most MAX_LOG_ROWS)."""
    days = max(1, min(int(days), MAX_DAYS_BACK))
    stamp = time.time() if now is None else now
    since = _today(stamp - (days - 1) * 86400)
    with _LOCK, _log_connect() as c:
        rows = c.execute("SELECT * FROM entries WHERE day >= ? ORDER BY day DESC, at DESC, "
                         "id DESC LIMIT ?", (since, MAX_LOG_ROWS)).fetchall()
    return [_entry_view(r) for r in rows]


def delete_entry(entry_id) -> dict:
    eid = _whole(entry_id, 1, 2 ** 62, "The entry")
    if eid is None:
        raise ValueError("Which entry? Give its id.")
    with _LOCK, _log_connect() as c:
        cur = c.execute("DELETE FROM entries WHERE id = ?", (eid,))
        removed = cur.rowcount > 0
    if removed:
        _audit("workout.log.delete", {})
    return {"ok": True, "removed": bool(removed),
            "said": LOG_WORDS["removed"] if removed else "That entry was already gone."}


def undo_last() -> dict:
    with _LOCK, _log_connect() as c:
        row = c.execute("SELECT * FROM entries ORDER BY at DESC, id DESC LIMIT 1").fetchone()
        if row is None:
            return {"ok": True, "removed": False, "said": LOG_WORDS["nothing_to_undo"]}
        c.execute("DELETE FROM entries WHERE id = ?", (row["id"],))
    _audit("workout.log.delete", {})
    return {"ok": True, "removed": True,
            "said": f"Removed your last workout entry: {_entry_view(row)['summary']}"}


def describe_day(day: Optional[str] = None, now: Optional[float] = None) -> str:
    day = day or _today(now)
    with _LOCK, _log_connect() as c:
        rows = c.execute("SELECT * FROM entries WHERE day = ? ORDER BY at, id",
                         (day,)).fetchall()
    if not rows:
        return ("Nothing in your workout log for today yet." if day == _today(now)
                else f"Nothing in your workout log for {day}.")
    head = "Today" if day == _today(now) else day
    return head + ":\n" + "\n".join("- " + _entry_view(r)["summary"] for r in rows)


def describe_recent(days: int = 7, now: Optional[float] = None) -> str:
    rows = log_entries(days, now)
    if not rows:
        return LOG_WORDS["empty_log"]
    out, last = [], None
    for e in reversed(rows):
        if e["day"] != last:
            out.append(("Today" if e["day"] == _today(now) else e["day"]) + ":")
            last = e["day"]
        out.append("- " + e["summary"])
    return "Your workout log, the last %d days:\n%s" % (days, "\n".join(out))


# --- chat and voice: number words, then whole-sentence shapes --------------
_SMALL = {"zero": 0, "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4,
          "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
          "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
          "seventeen": 17, "eighteen": 18, "nineteen": 19}
_TENS_W = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
           "seventy": 70, "eighty": 80, "ninety": 90}


def _two_digit(toks, i):
    """(value 0-99, next index) for "eight", "thirty five", "forty-two", or None."""
    w = toks[i] if i < len(toks) else ""
    if w in _TENS_W:
        v, j = _TENS_W[w], i + 1
        if j < len(toks) and toks[j] in _SMALL and 0 < _SMALL[toks[j]] < 10 \
                and toks[j] not in ("a", "an"):
            return v + _SMALL[toks[j]], j + 1
        return v, j
    if w in _SMALL and w not in ("a", "an"):
        return _SMALL[w], i + 1
    return None


def _spoken_digits(s: str) -> str:
    """Number WORDS to digits, only for this grammar: "three sets of eight at
    one thirty five" -> "3 sets of 8 at 135". "one hundred and five" -> 105.
    "a" and "an" are left alone (they are also ordinary words)."""
    toks = s.replace("-", " ").split(" ")
    out, i = [], 0
    while i < len(toks):
        got = _two_digit(toks, i)
        if got is None:
            out.append(toks[i])
            i += 1
            continue
        v, j = got
        if j < len(toks) and toks[j] == "hundred" and 0 < v < 10:
            v, j = v * 100, j + 1
            if j < len(toks) and toks[j] == "and":
                j += 1
            rest = _two_digit(toks, j)
            if rest is not None:
                v, j = v + rest[0], rest[1]
        elif 0 < v < 10:
            rest = _two_digit(toks, j)
            # "one thirty five": a weight said the way people say it.
            if rest is not None and rest[0] >= 10:
                v, j = v * 100 + rest[0], rest[1]
        out.append(str(v))
        i = j
    return " ".join(out)


_LEAD = r"(?:log(?:ged)?|i\s+(?:just\s+)?did|just\s+did)\s+"
_NAME = r"(?P<ex>[a-z][a-z'&/ -]{0,60}?)"
_WEIGHT = (r"(?:\s+(?:at|with|@)\s*(?P<w>\d{1,4}(?:\.\d{1,2})?)\s*"
           r"(?P<wu>kg|kgs|kilos?|kilograms?|lbs?|pounds?)?)?")
_FEELP = (r"(?:\s*,?\s+(?:and\s+)?(?:it\s+)?(?:felt\s+|was\s+)?"
          r"(?P<feel>easy|light|ok|okay|fine|good|hard|tough|heavy))?")
_SETSP = r"(?P<sets>\d{1,2})\s*(?:sets?\s+of\s+|x\s*|by\s+)(?P<reps>\d{1,4})(?:\s+reps?)?"
_LOG_A = re.compile(_LEAD + _NAME + r"\s+" + _SETSP + _WEIGHT + _FEELP)
_LOG_B = re.compile(_LEAD + _SETSP + r"\s+(?:of\s+)?" + _NAME + _WEIGHT + _FEELP)
_LOG_ROUNDS = re.compile(
    _LEAD + r"(?P<rounds>\d{1,3})\s+rounds?(?:\s+of\s+(?P<rmin>\d{1,2}(?:\.\d)?)\s*"
    r"(?:minutes?|mins?))?\s+(?:on|of)\s+(?:the\s+)?" + _NAME + _FEELP)
_LOG_REPS = re.compile(_LEAD + r"(?P<reps>\d{1,4})\s+" + _NAME + _WEIGHT + _FEELP)
_CARDIO = (r"(?P<ex>running|run|jogging|jog|walking|walk|cycling|bike|biking|bike\s+ride|"
           r"swimming|swim|rowing|bag\s+work|heavy\s+bag|the\s+bag|bag|boxing|shadow\s*boxing|"
           r"sparring|jump\s+rope|skipping|yoga|stretching|mobility|cardio|hiit|"
           r"elliptical|stairs|stair\s+climber|hiking|hike|kickboxing|muay\s+thai|"
           r"conditioning|core|abs)")
_LOG_MINUTES = re.compile(
    _LEAD + r"(?:an?\s+)?(?P<min>\d{1,3}(?:\.\d)?)\s*[- ]?(?:minutes?|mins?)\s+(?:of\s+)?"
    + _CARDIO + _FEELP)
_LOG_NOTE = re.compile(r"log\s+(?:a\s+|my\s+|this\s+|today'?s\s+)?workout\s*[:,-]\s*"
                       r"(?P<note>.+)")
_LOG_SHOW_TODAY = re.compile(
    r"(?:show|read|tell\s+me)\s+(?:me\s+)?today'?s\s+workout|"
    r"what\s+did\s+i\s+(?:log|do)\s+(?:at\s+the\s+gym|in\s+my\s+workout|for\s+my\s+workout)"
    r"\s+today|what(?:'s|\s+is)\s+in\s+(?:my\s+)?today'?s\s+workout")
_LOG_SHOW = re.compile(
    # Never "my workout log": that is the owner's own note of that name
    # (jarvis_quick's notes lanes, test_notes_create_find_append.py).
    r"(?:show|read|tell\s+me|give\s+me)\s+(?:me\s+)?my\s+(?:recent\s+)?"
    r"(?:logged\s+workouts|workout\s+history|training\s+history|workouts\s+this\s+week)|"
    r"what\s+did\s+i\s+(?:log|do)\s+(?:at\s+the\s+gym|in\s+my\s+workouts)\s+this\s+week|"
    r"my\s+(?:workout|training)\s+history")
_LOG_UNDO = re.compile(
    r"(?:undo|delete|remove|erase|scratch)\s+(?:my\s+|the\s+|that\s+)?(?:last\s+)?"
    r"(?:workout\s+entry|(?:set|entry)\s+i\s+(?:just\s+)?logged)")

#: The first word of a "log 20 X" that is a count of something other than an
#: exercise - those sentences are not this lane's.
_NOT_EXERCISE = frozenset((
    "hour hours hr hrs minute minutes min mins second seconds sec secs dollar dollars bucks "
    "pound pounds lb lbs kg kgs kilo kilos kilogram kilograms km kms kilometer kilometers "
    "kilometre kilometres mile miles meter meters metre metres step steps calorie calories "
    "kcal cal cals glass glasses cup cups bottle bottles page pages time times day days "
    "week weeks month months percent points point hundred thousand gram grams oz ounce "
    "ounces liter liters litre litres ml").split())


def _name_ok(name: str) -> bool:
    words = name.split()
    if not words or words[0] in _NOT_EXERCISE or words[0] in ("of", "the", "my", "a", "an"):
        return False
    if any(w in ("of", "against", "for", "to", "in", "into", "on") for w in words):
        return False
    return True


def _tidy_name(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip(" -'/&")
    return re.sub(r"^the\s+", "", name)


def parse_log_phrase(s: str, raw: Optional[str] = None):
    """(kind, fields) for a workout LOG sentence, else None. kind is "log"
    (fields: an entry), "log_show", "log_today" or "log_undo"."""
    s = " ".join(str(s or "").split()).strip().lower().rstrip(".!")
    if not s or len(s) > MAX_NOTE + 40:
        return None
    m = _LOG_NOTE.fullmatch(s)
    if m:
        return "log", {"exercise": "Workout", "note": _raw_tail(raw, m.group("note"))}
    if len(s) > 160:
        return None
    if _LOG_SHOW_TODAY.fullmatch(s):
        return "log_today", {}
    if _LOG_SHOW.fullmatch(s):
        return "log_show", {}
    if _LOG_UNDO.fullmatch(s):
        return "log_undo", {}
    t = _spoken_digits(s)
    for rx in (_LOG_A, _LOG_B):
        m = rx.fullmatch(t)
        if m and _name_ok(_tidy_name(m.group("ex"))):
            return "log", _fields(m, sets=int(m.group("sets")), reps=int(m.group("reps")))
    m = _LOG_ROUNDS.fullmatch(t)
    if m and _name_ok(_tidy_name(m.group("ex"))):
        f = _fields(m, rounds=int(m.group("rounds")))
        if m.group("rmin"):
            f["minutes"] = float(m.group("rmin")) * int(m.group("rounds"))
        return "log", f
    m = _LOG_MINUTES.fullmatch(t)
    if m:
        return "log", _fields(m, minutes=float(m.group("min")))
    m = _LOG_REPS.fullmatch(t)
    if m and _name_ok(_tidy_name(m.group("ex"))):
        return "log", _fields(m, reps=int(m.group("reps")))
    return None


def _fields(m, **numbers) -> dict:
    gd = m.groupdict()
    f = {"exercise": _tidy_name(m.group("ex")), **numbers}
    if gd.get("w"):
        f["weight"] = float(gd["w"])
        if gd.get("wu"):
            f["unit"] = _units(gd["wu"])
    if gd.get("feel"):
        f["feel"] = _FEEL_WORDS[gd["feel"]]
    return f


def run_log_phrase(kind: str, f: dict) -> str:
    try:
        if kind == "log":
            return log_entry(dict(f), source="chat")["said"]
        if kind == "log_today":
            return describe_day()
        if kind == "log_show":
            return describe_recent(7)
        if kind == "log_undo":
            return undo_last()["said"]
    except ValueError as exc:
        return str(exc)
    except Exception as exc:                                     # noqa: BLE001
        return f"That workout entry could not be saved ({type(exc).__name__})."
    return "I did not understand that workout entry."


# --------------------------------------------------------------------------
#   Step 3: progress - history and bests per exercise (2026-12-12)
# --------------------------------------------------------------------------
# Read from the log and nothing else. A "best" is only ever a number the owner
# logged; nothing is estimated (no one-rep-max formula), nothing is ranked
# against anyone, and a quiet week is never called a failure: rest days count.

DEFAULT_PROGRESS_DAYS = 90
HISTORY_SHOWN = 8
HISTORY_ONE = 50
_KG_IN_LB = 2.20462

PROGRESS_WORDS_TEXT = {
    "empty": ('Nothing to show yet. Log a few workouts first - say "log bench press '
              '3 sets of 8 at 135" or use the Log part of the Workout card.'),
    "rest": "Rest days count as progress too.",
    "not_found": "I have nothing logged for {name} in the last {days} days.",
}


def exercise_key(name: str) -> str:
    """The name two entries share: case, spaces and a plural "s" do not
    matter ("Push ups" and "push-up" are one exercise)."""
    k = re.sub(r"[^a-z0-9 ]+", " ", str(name or "").lower())
    k = " ".join(k.split())
    k = re.sub(r"^(?:the|my)\s+", "", k)
    for a, b in (("push up", "pushup"), ("pull up", "pullup"), ("sit up", "situp"),
                 ("chin up", "chinup")):
        k = k.replace(a, b)
    words = [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
             for w in k.split()]
    return " ".join(words)


def _as_lb(weight: float, unit: Optional[str]) -> float:
    return weight * _KG_IN_LB if unit == "kg" else weight


def _best_line(best: dict, units: str) -> str:
    """Plain words for an exercise's bests: only the kinds it has."""
    bits = []
    w = best.get("weight")
    if w:
        line = f"{_num_words(w['weight'])} {w.get('unit') or units}"
        if w.get("reps"):
            line += f" for {w['reps']}"
        bits.append("heaviest " + line)
    if best.get("reps") and not w:
        bits.append(f"most reps {best['reps']}")
    if best.get("rounds"):
        bits.append(f"most rounds {best['rounds']}")
    if best.get("minutes"):
        bits.append(f"longest {_num_words(best['minutes'])} minutes")
    return ", ".join(bits)


def _pretty(name: str) -> str:
    """"BENCH Press" and "bench press" both show as "Bench press"."""
    name = " ".join(str(name or "Workout").lower().split())
    return name[:1].upper() + name[1:]


def progress(days: int = DEFAULT_PROGRESS_DAYS, exercise: Optional[str] = None,
             now: Optional[float] = None) -> dict:
    """History and bests per exercise for the last `days` days. With
    `exercise`, only that one, with a longer history."""
    days = max(1, min(int(days), MAX_DAYS_BACK))
    want = exercise_key(exercise) if exercise else None
    units = profile()["units"]
    rows = log_entries(days, now)                     # newest first
    groups: dict = {}
    for e in rows:
        key = exercise_key(e["exercise"])
        if not key or (want is not None and key != want):
            continue
        g = groups.setdefault(key, {"key": key, "name": _pretty(e["exercise"]), "times": 0,
                                    "days": set(), "first_day": e["day"], "last_day": e["day"],
                                    "best": {}, "history": []})
        g["times"] += 1
        g["days"].add(e["day"])
        g["first_day"] = e["day"]                     # rows run newest to oldest
        cap = HISTORY_ONE if want is not None else HISTORY_SHOWN
        if len(g["history"]) < cap:
            g["history"].append({"id": e["id"], "day": e["day"], "summary": e["summary"]})
        b = g["best"]
        if e["weight"]:
            cur = b.get("weight")
            score = (_as_lb(e["weight"], e["unit"]), e["reps"] or 0)
            if cur is None or score > (_as_lb(cur["weight"], cur.get("unit")), cur.get("reps") or 0):
                b["weight"] = {"weight": e["weight"], "unit": e["unit"], "reps": e["reps"],
                               "day": e["day"]}
        for k in ("reps", "rounds", "minutes"):
            if e[k] and (b.get(k) is None or e[k] > b[k]):
                b[k] = e[k]
    out = []
    for g in groups.values():
        g["days_logged"] = len(g.pop("days"))
        g["best_line"] = _best_line(g["best"], units)
        out.append(g)
    out.sort(key=lambda g: (g["last_day"], g["times"]), reverse=True)
    trained = len({e["day"] for e in rows})
    return {"ok": True, "days": days, "units": units, "today": _today(now),
            "days_trained": trained, "exercises": out}


def describe_progress(days: int = DEFAULT_PROGRESS_DAYS, now: Optional[float] = None) -> str:
    p = progress(days, now=now)
    if not p["exercises"]:
        return PROGRESS_WORDS_TEXT["empty"]
    lines = [f"Your bests, the last {days} days (only what you logged):"]
    for g in p["exercises"][:8]:
        best = g["best_line"] or "logged"
        lines.append(f"- {g['name']}: {best} ({g['times']} time{'s' if g['times'] != 1 else ''})")
    more = len(p["exercises"]) - 8
    if more > 0:
        lines.append(f"...and {more} more on the Workout card.")
    lines.append(PROGRESS_WORDS_TEXT["rest"])
    return "\n".join(lines)


def describe_exercise(name: str, days: int = DEFAULT_PROGRESS_DAYS,
                      now: Optional[float] = None) -> Optional[str]:
    p = progress(days, exercise=name, now=now)
    if not p["exercises"]:
        return None
    g = p["exercises"][0]
    times = f"{g['times']} time{'s' if g['times'] != 1 else ''}"
    lines = [f"{g['name']}: logged {times} since {g['first_day']}."]
    if g["best_line"]:
        lines.append("Best: " + g["best_line"] + ".")
    lines.append("Recent:")
    for h in g["history"][:5]:
        lines.append(f"- {h['day']}: {h['summary']}")
    return "\n".join(lines)


def has_exercise(name: str, days: int = MAX_DAYS_BACK, now: Optional[float] = None) -> bool:
    try:
        return bool(progress(days, exercise=name, now=now)["exercises"])
    except Exception:                                             # noqa: BLE001
        return False


_PROG_ALL = re.compile(
    r"(?:show|read|tell\s+me|give\s+me|what\s+are)\s+(?:me\s+)?my\s+"
    r"(?:workout|training|gym|lifting)\s+(?:progress|bests|records|prs)|"
    r"my\s+(?:workout|training|gym|lifting)\s+(?:progress|bests|records|prs)|"
    r"(?:show|what\s+are)\s+(?:me\s+)?my\s+(?:personal\s+(?:bests|records)|prs)|"
    r"how(?:'s|\s+is)\s+my\s+(?:workout|training)\s+(?:progress\s+)?going")
_PROG_ONE_WORKOUT = re.compile(
    r"(?:(?:show|read|tell\s+me|give\s+me)\s+(?:me\s+)?)?my\s+workout\s+progress\s+"
    r"(?:on|for|with|in)\s+(?P<ex>[a-z][a-z0-9'& -]{1,60})")
_PROG_ONE_SOFT = re.compile(
    r"(?:what(?:'s|\s+is)\s+)?my\s+(?:best|record|pr|personal\s+best)\s+(?:on\s+|for\s+|at\s+)?"
    r"(?P<ex>[a-z][a-z0-9'& -]{1,60})|"
    r"how\s+am\s+i\s+doing\s+(?:on|with|at)\s+(?P<ex2>[a-z][a-z0-9'& -]{1,60})|"
    r"(?:(?:show|read|tell\s+me|give\s+me)\s+(?:me\s+)?)?my\s+progress\s+(?:on|for|with|in)\s+"
    r"(?P<ex3>[a-z][a-z0-9'& -]{1,60})")


def parse_progress_phrase(s: str):
    """(kind, fields) for a progress sentence, else None. "progress" is the
    overview; "progress_one" names one exercise. The soft shapes ("my best
    bench", "how am I doing on squats") match only an exercise that is in the
    log, so "how am I doing on my goals" is left to the rest of chat."""
    s = " ".join(str(s or "").split()).strip().lower().rstrip(".!?")
    if not s or len(s) > 120:
        return None
    if _PROG_ALL.fullmatch(s):
        return "progress", {}
    m = _PROG_ONE_WORKOUT.fullmatch(s)
    if m:
        return "progress_one", {"exercise": _tidy_name(m.group("ex"))}
    m = _PROG_ONE_SOFT.fullmatch(s)
    if m:
        name = _tidy_name(m.group("ex") or m.group("ex2") or m.group("ex3"))
        if name and has_exercise(name):
            return "progress_one", {"exercise": name}
    return None


def run_progress_phrase(kind: str, f: dict) -> str:
    try:
        if kind == "progress":
            return describe_progress()
        if kind == "progress_one":
            name = str(f.get("exercise") or "")
            said = describe_exercise(name)
            if said is None:
                return PROGRESS_WORDS_TEXT["not_found"].format(
                    name=name, days=DEFAULT_PROGRESS_DAYS)
            return said
    except Exception as exc:                                     # noqa: BLE001
        return f"Your workout progress could not be read ({type(exc).__name__})."
    return "I did not understand that."


# --------------------------------------------------------------------------
#   Step 4: next-session ideas (2026-12-12)
# --------------------------------------------------------------------------
# Ideas only - the owner decides. An idea is built from the owner's OWN last
# session of an exercise they already do, and from the `progress` setting they
# picked; there is no new exercise, no plan and no target. The rules only ever
# hold steady or go easier, with one exception the owner chose themselves:
# with "Add weight" or "Add reps" on, a session they marked "easy" can get one
# small step (5 lb or 2.5 kg, or one rep). "Hard" never gets more. With no
# feel given, nothing changes. "Off" means no ideas at all.

IDEA_DAYS = 30
IDEAS_SHOWN = 6
STEP_LB = 5.0
STEP_KG = 2.5

IDEA_WORDS = {
    "off": "Next-session ideas are off. Pick another way to move forward in the Workout card if you want them.",
    "none": ('No ideas yet. Log a workout first, then ask "what should I do next workout".'),
    "decide": "These are only ideas. You decide what you do.",
    "rest": ("You have trained on {n} days in the last week, your usual. A rest day "
             "counts as progress too."),
}


def _same(e: dict) -> str:
    return entry_summary(e)


def _idea_for(e: dict, mode: str, easier: bool = False) -> dict:
    """One idea from the owner's last session of one exercise. Holds steady or
    goes easier, except a small step after an "easy" session when the owner
    chose to add weight or reps."""
    nxt = {k: e.get(k) for k in ("exercise", "sets", "reps", "weight", "unit", "minutes", "rounds")}
    feel = e.get("feel")
    why = "Same as last time."
    if easier:
        if nxt.get("sets") and nxt["sets"] > 1:
            nxt["sets"] -= 1
            why = "One set fewer, an easier day."
        elif nxt.get("rounds") and nxt["rounds"] > 1:
            nxt["rounds"] -= 1
            why = "One round fewer, an easier day."
        elif nxt.get("minutes") and nxt["minutes"] > 5:
            nxt["minutes"] = round(nxt["minutes"] * 0.75)
            why = "A shorter session, an easier day."
        else:
            why = "Keep it light today."
    elif feel == "hard":
        why = "It felt hard last time, so keep it the same - or lighter if you want."
    elif feel == "easy" and mode == "weight" and nxt.get("weight"):
        step = STEP_KG if (nxt.get("unit") == "kg") else STEP_LB
        nxt["weight"] = round(nxt["weight"] + step, 2)
        why = "It felt easy last time, and you chose to add weight then."
    elif feel == "easy" and mode == "reps" and nxt.get("reps"):
        nxt["reps"] = min(MAX_REPS, nxt["reps"] + 1)
        why = "It felt easy last time, and you chose to add a rep then."
    elif feel == "easy":
        why = "It felt easy last time. Keep it, or add a little if you feel like it."
    return {"exercise": _pretty(e.get("exercise")), "last": entry_summary(e),
            "idea": entry_summary(nxt), "why": why, "last_day": e.get("day")}


def ideas(easier: bool = False, now: Optional[float] = None) -> dict:
    """Next-session ideas for the exercises the owner did in the last 30 days.
    `easier` (step 5's recovery check) makes every idea a lighter one."""
    p = profile()
    mode = p["progress"]
    if mode == "off":
        return {"ok": True, "off": True, "ideas": [], "said": IDEA_WORDS["off"],
                "decide": IDEA_WORDS["decide"], "rest": ""}
    rows = log_entries(IDEA_DAYS, now)                     # newest first
    seen, out = set(), []
    for e in rows:
        key = exercise_key(e["exercise"])
        if not key or key in seen or key == "workout":
            continue
        seen.add(key)
        out.append(_idea_for(e, mode, easier))
        if len(out) >= IDEAS_SHOWN:
            break
    week = {e["day"] for e in log_entries(7, now)}
    rest = ""
    if p["days_per_week"] and len(week) >= p["days_per_week"]:
        rest = IDEA_WORDS["rest"].format(n=len(week))
    return {"ok": True, "off": False, "easier": bool(easier), "progress": mode, "ideas": out,
            "said": "" if out else IDEA_WORDS["none"], "decide": IDEA_WORDS["decide"],
            "rest": rest}


def describe_ideas(easier: bool = False, now: Optional[float] = None) -> str:
    got = ideas(easier, now)
    if got["off"] or not got["ideas"]:
        return got["said"]
    lines = ["Ideas for next time, from your own last sessions:"]
    for i in got["ideas"]:
        lines.append(f"- {i['idea']} {i['why']}")
    if got["rest"]:
        lines.append(got["rest"])
    lines.append(got["decide"])
    return "\n".join(lines)


_IDEAS = re.compile(
    r"what\s+should\s+i\s+(?:do|lift|train)\s+(?:for\s+)?(?:my\s+)?(?:next\s+(?:workout|session|"
    r"time)|at\s+the\s+gym\s+next(?:\s+time)?|next\s+at\s+the\s+gym)|"
    r"(?:show\s+(?:me\s+)?|give\s+me\s+|any\s+)?(?:my\s+)?(?:next[\s-]+(?:workout|session)\s+ideas|"
    r"workout\s+ideas(?:\s+for\s+next\s+time)?|ideas\s+for\s+my\s+next\s+(?:workout|session))")


def parse_ideas_phrase(s: str):
    """("ideas", {}) for "what should I do next workout", "next workout ideas"."""
    s = " ".join(str(s or "").split()).strip().lower().rstrip(".!?")
    if s and len(s) <= 80 and _IDEAS.fullmatch(s):
        return "ideas", {}
    return None


def run_ideas_phrase(kind: str, f: dict) -> str:
    try:
        return describe_ideas(easier=bool(f.get("easier")))
    except Exception as exc:                                     # noqa: BLE001
        return f"Next-session ideas could not be read ({type(exc).__name__})."


# --------------------------------------------------------------------------
#   The routes both apps call
# --------------------------------------------------------------------------

PREFIX = "/api/workout"
PROFILE_PATH = PREFIX + "/profile"
LOG_PATH = PREFIX + "/log"
PROGRESS_PATH = PREFIX + "/progress"
IDEAS_PATH = PREFIX + "/ideas"

_ROUTES_GET = (PROFILE_PATH, LOG_PATH, PROGRESS_PATH, IDEAS_PATH)
_ROUTES_POST = (PROFILE_PATH, LOG_PATH)

_NOT_HERE = "That address is not part of the workout coach on this PC."


def _limits() -> dict:
    return {"words": MAX_WORDS, "avoid": MAX_AVOID, "rest_min": MIN_REST,
            "rest_max": MAX_REST, "units": list(UNITS), "progress": list(PROGRESS)}


def _log_limits() -> dict:
    return {"exercise": MAX_EXERCISE, "note": MAX_NOTE, "sets": MAX_SETS, "reps": MAX_REPS,
            "weight": MAX_WEIGHT, "minutes": MAX_MINUTES, "rounds": MAX_ROUNDS,
            "days_back": MAX_DAYS_BACK, "feels": list(FEELS)}


def _query_days(query: str, default: int = DEFAULT_LOG_DAYS) -> int:
    from urllib.parse import parse_qs
    raw = (parse_qs(query or "").get("days") or [""])[0].strip()
    if not raw:
        return default
    if not raw.isdigit() or not 1 <= int(raw) <= MAX_DAYS_BACK:
        raise ValueError(f"days is a whole number from 1 to {MAX_DAYS_BACK}.")
    return int(raw)


def handle_get(route: str, query: str = "") -> tuple:
    if route == PROFILE_PATH:
        return 200, {"ok": True, "profile": profile(), "limits": _limits(),
                     "choices": dict(PROGRESS_WORDS), "words": dict(WORDS)}
    if route == LOG_PATH:
        try:
            days = _query_days(query)
        except ValueError as exc:
            return 400, {"ok": False, "error": str(exc)}
        return 200, {"ok": True, "days": days, "today": _today(),
                     "units": profile()["units"], "entries": log_entries(days),
                     "limits": _log_limits(), "words": dict(LOG_WORDS)}
    if route == PROGRESS_PATH:
        from urllib.parse import parse_qs
        try:
            days = _query_days(query, DEFAULT_PROGRESS_DAYS)
        except ValueError as exc:
            return 400, {"ok": False, "error": str(exc)}
        name = (parse_qs(query or "").get("exercise") or [""])[0].strip()
        if len(name) > MAX_EXERCISE:
            return 400, {"ok": False, "error": f"The name is longer than {MAX_EXERCISE} characters."}
        out = progress(days, exercise=name or None)
        out["words"] = dict(PROGRESS_WORDS_TEXT)
        return 200, out
    if route == IDEAS_PATH:
        return 200, ideas()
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
        if route == LOG_PATH:
            # A delete names one entry; anything else is a new entry. The
            # entry's fields are read by name, so "delete" can never be one.
            if "delete" in body:
                return 200, delete_entry(body.get("delete"))
            return 200, log_entry({k: body.get(k) for k in _ENTRY_FIELDS}, source="app")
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
            + " (GET/POST /api/workout/profile, /api/workout/log; GET /api/workout/progress, /api/workout/ideas)")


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
