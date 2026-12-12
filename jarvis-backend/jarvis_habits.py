"""jarvis_habits.py - habit check-ins: "I want to walk three times a week",
and one tap records that it happened (the owner's 2026-11-02 decisions D1-D4,
.dsh-scratch/LIFE-COACH-RESEARCH-2026-11-02/OWNER-DECISIONS.md).

NEW MODULE, shipped whole. Its routes come from its own install(), called by
the drop-in folder `plugins/ready/habits` - there is no patch to
`jarvis_hud.py`, which is the whole point of the plug-in loader
(plugins/loader/README.md).

WHAT IT IS FOR, IN PLAIN WORDS
A habit is a repeating thing the owner wants to do - walk, stretch, practise -
with a frequency in their own words and a time they picked. Once it exists,
Jarvis asks at that time (the one scheduler already owns the clock), and a
single tap on either app writes ONE row saying "this happened on this day".
That is the entire feature. There is no score, no streak, no percentage and no
"longest run": this project has removed a streak twice on purpose
(docs/JARVIS-API.md section 21's report card and section 19472/19577), and the
owner's D4 is explicit that the habit record must not become a game.

WHAT IT DELIBERATELY DOES NOT DO
  * It does not judge. No module here computes a rate, a target, a trend or a
    word like "slipping". A count of stored rows is the most it can say, and
    only the week-in-review prints one.
  * It learns NOTHING. A habit's name, its ticks and any words typed on a tick
    are never handed to jarvis_intake, jarvis_auto_learn, jarvis_memory or any
    other fact path - not because a card stands in front of them, but because
    no such call exists anywhere in this file. `backend/test_learning_
    exclusion.py` proves that in both directions (this module names no learner,
    and no learner names this module), and that writing a habit creates no
    fact store at all.
  * It sends nothing anywhere. No network call of any kind, no model call, no
    child process. The file has no `urllib`, no `requests`, no `open_stream`.
  * It raises NO card. Creating a check-in is the cardless `plain_repeat` path
    on the one scheduler - the same class as a plain repeating reminder
    (decided 2026-09-26) and a tick is the same class as ticking a to-do
    (`schedule act done`): the owner's own tap, reading nothing new, acting on
    nothing. Stopping is immediate and keeps every tick.
  * It is not a new gate tier and not a shell or script kind. There is no
    approval logic in this file at all - `jarvis_gate` is not imported, and
    the absence is pinned by a test.

WHAT IS KEPT, AND WHERE
`habits.db` in the Jarvis settings folder, beside goals.db, schedule.db and
memory.db (JARVIS_HABITS_DB overrides it, for the tests). Two tables:
`habits` (one row per habit: the owner's own words, the repeating rule as
accepted, the scheduler job id, and when it was stopped) and `ticks` (one row
per habit per DAY - `PRIMARY KEY (habit, day)` is what makes a second tick on
the same day a no-op rather than a second row). Stop sets `stopped` and deletes
the job; it never deletes a tick. Nothing here is ever written to a log beyond
an id, and never put on the event bus beyond an id.

THE TWO KINDS ON THE ONE SCHEDULER
`KIND = "habit_checkin"` is the habit's own nudge, registered exactly like
`jarvis_goals.KIND = "goal_checkin"` (a kind, not a timer of its own -
docs/ARCHITECTURE.md section 12). Its `on_fire` re-reads a habit this module
already owns and does nothing else; its `note` hook is the line both apps show
under the job, and it is deterministic and free of counts.
`WEEK_KIND = "week_review"` is the weekly review (week_summary / render_week
below): it only exists because the owner turned it on, and `stop_week()` takes
it down in one tap.

WHERE THE REMINDER LANE PLUGS IN (that lane may land before or after this one)
`record_tick(habit_id, ...)` is the clean entry point for anything that wants
to record a habit tick without a route: a reminder's answer destination, a
quick reply, a voice action. It takes the habit id, an optional wall-clock day
and optional words, writes or keeps the one row for that day, raises no card
and returns the row. It never needs a server to be listening, never touches
the scheduler, and is safe to call from a background thread (one RLock per
call, one connection per call). `jarvis_schedule.py` is NOT edited by this
lane: it is deliberately not touched, so that lane's own change cannot conflict
with this one.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit
from typing import Callable, Optional

import jarvis_sqlite

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

# --------------------------------------------------------------------------
#   Numbers
# --------------------------------------------------------------------------

MAX_TEXT = 300        # a habit's own words
MAX_HABITS = 20       # active habits at once
MAX_WORDS = 200       # optional words typed on one tick
MAX_DAYS = 400        # the longest history one read may ask for

#: The scheduler kind a habit's own nudge is registered under.
KIND = "habit_checkin"

#: The scheduler kind the weekly review is set up under.
WEEK_KIND = "week_review"

#: A new habit with no rule given: once a day, in the morning. A plain default,
#: never presented as a measurement or a recommendation.
DEFAULT_RULE = {"every": "day", "at": "09:00"}

#: What the owner may set on one habit by chat (2026-12-03): the steps shown on
#: its reminder, the wording of the question, the words on the yes / no
#: buttons, and (through the rule) the time and days. Stored as one small JSON
#: object in `habits.settings`; nothing here is ever learned as a memory fact.
MAX_STEPS = 8
MAX_STEP = 60
MAX_QUESTION = 150
MAX_LABEL = 24
MAX_JOB_TEXT = 240

#: The weekly review's own plain default: Monday morning, like the goals
#: check-in (jarvis_goals.DEFAULT_RULE). The owner may pass another rule.
WEEK_RULE = {"every": "week", "at": "09:00", "days": [0]}

_DAY_RE = re.compile(r"\d{4}-\d{2}-\d{2}")

#: The sentences both apps show for this feature, word for word - the PC's own
#: copy, so a client never invents wording. `{...}` is filled by the PC.
WORDS = {
    "note": '"{text}" - tick it when you have done it.',
    "already": "Already ticked for that day.",
    "ticked": "Ticked.",
    "missed": "Noted - not done today.",
    "changed_to_done": "Changed to done.",
    "changed_to_missed": "Changed to not done.",
    "stopped": "Stopped. Every tick stays on your list.",
    "no_journal": ("no journal is set up on this PC - choose Obsidian, Logseq or "
                   "Joplin in Settings first"),
    "week_title": "Week in review",
    "counts_note": ("These are counts of what is stored on this PC - "
                    "nothing here is a judgement."),
    "week_on": "The week in review is on - it files one line a week until you stop it.",
    "paused": "Paused. It stops asking until you resume it. Every tick stays.",
    "paused_until": "Paused until {day}. It stops asking until then. Every tick stays.",
    "resumed": "Resumed. It asks again.",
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
    env = os.environ.get("JARVIS_HABITS_DB")
    return Path(env) if env else _config_dir() / "habits.db"


_SCHEMA = """
CREATE TABLE IF NOT EXISTS habits (
    id       TEXT PRIMARY KEY,
    text     TEXT NOT NULL,
    rule     TEXT NOT NULL,
    job      TEXT,
    created  REAL NOT NULL,
    changed  REAL NOT NULL,
    stopped  REAL,
    settings TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS ticks (
    habit    TEXT NOT NULL,
    day      TEXT NOT NULL,
    at       REAL NOT NULL,
    words    TEXT NOT NULL DEFAULT '',
    status   TEXT NOT NULL DEFAULT 'done',
    PRIMARY KEY (habit, day)
);
CREATE INDEX IF NOT EXISTS ticks_day ON ticks(day);
CREATE TABLE IF NOT EXISTS pauses (
    habit    TEXT NOT NULL,
    start    TEXT NOT NULL,
    end      TEXT NOT NULL DEFAULT '',
    lifted   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (habit, start)
);
"""

_LOCK = threading.RLock()

#: What one day's row can say. "done" is the old tick; "missed" is the owner's
#: own "no, I didn't" - a row, never a score (decision D4, 2026-11-02).
STATUSES = ("done", "missed")


def _migrate(c) -> None:
    """The tables, plus the `status` column on a habits.db made before it
    existed (every old row was a tick, so it becomes 'done')."""
    c.executescript(_SCHEMA)
    cols = {str(r[1]) for r in c.execute("PRAGMA table_info(ticks)").fetchall()}
    if "status" not in cols:
        c.execute("ALTER TABLE ticks ADD COLUMN status TEXT NOT NULL DEFAULT 'done'")
        c.commit()
    hcols = {str(r[1]) for r in c.execute("PRAGMA table_info(habits)").fetchall()}
    if "settings" not in hcols:
        c.execute("ALTER TABLE habits ADD COLUMN settings TEXT NOT NULL DEFAULT '{}'")
        c.commit()


def _connect() -> sqlite3.Connection:
    """A connection that CLOSES when its `with` block ends (jarvis_sqlite)."""
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    jarvis_sqlite.ensure_schema(path, _migrate)
    c = jarvis_sqlite.connect(path, timeout=30)
    c.row_factory = sqlite3.Row
    return c


# --------------------------------------------------------------------------
#   Days and words
# --------------------------------------------------------------------------

def _today() -> _dt.date:
    """The owner's own wall-clock day (the same way jarvis_local_calendar does
    it), never UTC: a tick at 23:30 belongs to that evening, not to tomorrow."""
    lt = time.localtime()
    return _dt.date(lt.tm_year, lt.tm_mon, lt.tm_mday)


def _iso_day(value) -> str:
    """(YYYY-MM-DD) for a date, a datetime or a strict string; ValueError in
    words for anything else. Never guesses a missing day."""
    if value is None:
        return _today().isoformat()
    if isinstance(value, _dt.datetime):
        return value.date().isoformat()
    if isinstance(value, _dt.date):
        return value.isoformat()
    text = str(value).strip()
    if not _DAY_RE.fullmatch(text):
        raise ValueError("a day looks like 2026-11-02")
    try:
        return _dt.date.fromisoformat(text).isoformat()
    except ValueError:
        raise ValueError("that day is not on the calendar")


def _day_start(day: str) -> float:
    """The first second of that wall-clock day, as an epoch (the unit
    goals.db stamps `done_at` in)."""
    d = _dt.date.fromisoformat(day)
    return _dt.datetime.combine(d, _dt.time.min).timestamp()


def _day_end(day: str) -> float:
    """The last second of that wall-clock day, as an epoch."""
    d = _dt.date.fromisoformat(day)
    return _dt.datetime.combine(d, _dt.time.max).timestamp()


def _clean(value, cap: int, what: str) -> str:
    """One line of the owner's own words, whitespace collapsed, capped."""
    t = " ".join(str(value or "").split())
    if len(t) > cap:
        raise ValueError(f"{what} is longer than {cap} characters - say it more briefly")
    return t


def _clean_text(text) -> str:
    t = _clean(text, MAX_TEXT, "a habit")
    if not t:
        raise ValueError("a habit needs some words")
    return t


def _new_id() -> str:
    return "h" + uuid.uuid4().hex[:10]


# --------------------------------------------------------------------------
#   The rows, as a client reads them
# --------------------------------------------------------------------------

def _habit_view(row, last_tick: str = "") -> dict:
    return {
        "id": str(row["id"]),
        "text": str(row["text"]),
        "rule": _json(row["rule"], {}),
        "settings": _json(row["settings"] if "settings" in row.keys() else "{}", {}),
        "created": float(row["created"]),
        "changed": float(row["changed"]),
        "stopped": (float(row["stopped"]) if row["stopped"] is not None else None),
        "active": row["stopped"] is None,
        # The day of the newest tick, or "" - a fact about the row, not a score.
        "last_tick": last_tick,
        **_pause_view(str(row["id"])),
    }


# --------------------------------------------------------------------------
#   Pause mode (2026-12-12, Streak step 3): "I am away / ill - stop asking"
# --------------------------------------------------------------------------

#: The longest one pause may run, in days, when it has an end date.
MAX_PAUSE_DAYS = 365
#: Pauses listed on a habit's row: the last year, matching the longest history read.
_PAUSE_LOOKBACK = 400


def _pause_rows(habit_id: str) -> list:
    since = (_today() - _dt.timedelta(days=_PAUSE_LOOKBACK)).isoformat()
    with _LOCK, _connect() as c:
        rows = c.execute("SELECT start, end FROM pauses WHERE habit = ? "
                         "AND (end = '' OR end >= ?) ORDER BY start", (habit_id, since)).fetchall()
    return [{"from": str(r["start"]), "to": str(r["end"])} for r in rows]


def _pause_view(habit_id: str) -> dict:
    """What a client reads about one habit's pauses: the ranges (`to` is "" for
    one with no end date, i.e. until the owner resumes), whether it is paused
    today, and the last paused day. Rows only - nothing is worked out."""
    ranges = _pause_rows(habit_id)
    today = _today().isoformat()
    now = [r for r in ranges if r["from"] <= today and (r["to"] == "" or r["to"] >= today)]
    return {"pauses": ranges, "paused": bool(now),
            "paused_until": (now[0]["to"] if now else "")}


def _sched_act(habit_id: str, do: str) -> None:
    """Pause or resume the habit's own repeating reminder. A job that is gone
    or already in that state is not a reason to refuse the owner's pause."""
    row = _row(habit_id)
    job = row["job"] if row is not None else None
    sched = _scheduler()
    if job and sched is not None:
        try:
            sched.get().act(str(job), do)
        except Exception:
            pass


def pause(habit_id, *, days=None, until=None) -> dict:
    """Pause a habit from today: its reminder stops asking, widgets stop listing
    it as to do, and the calendar shows the paused days as paused instead of
    empty. EVERY TICK STAYS. `days` (1 to MAX_PAUSE_DAYS) or `until` (a day, the
    last paused day) gives an end; neither means until the owner resumes."""
    hid = str(habit_id or "")
    row = _row(hid)
    if row is None:
        raise KeyError("no such habit")
    if row["stopped"] is not None:
        raise ValueError("that habit is stopped - there is nothing to pause")
    today = _today()
    if days is not None and until is not None:
        raise ValueError("say how many days, or the last day - not both")
    end = ""
    if days is not None:
        try:
            n = int(days)
        except (TypeError, ValueError):
            raise ValueError("days is a whole number")
        if not 1 <= n <= MAX_PAUSE_DAYS:
            raise ValueError(f"a pause is 1 to {MAX_PAUSE_DAYS} days")
        end = (today + _dt.timedelta(days=n - 1)).isoformat()
    elif until is not None:
        end = _iso_day(until)
        if end < today.isoformat():
            raise ValueError("the last day of a pause cannot be in the past")
        if _dt.date.fromisoformat(end) - today > _dt.timedelta(days=MAX_PAUSE_DAYS - 1):
            raise ValueError(f"a pause is 1 to {MAX_PAUSE_DAYS} days")
    with _LOCK, _connect() as c:
        # Today's pause is ONE row: a second pause today replaces the first.
        c.execute("DELETE FROM pauses WHERE habit = ? AND start >= ?", (hid, today.isoformat()))
        # An earlier open or running pause ends yesterday - never two at once.
        c.execute("UPDATE pauses SET end = ?, lifted = 1 WHERE habit = ? AND start < ? "
                  "AND (end = '' OR end >= ?)",
                  ((today - _dt.timedelta(days=1)).isoformat(), hid,
                   today.isoformat(), today.isoformat()))
        c.execute("INSERT INTO pauses (habit, start, end) VALUES (?, ?, ?)",
                  (hid, today.isoformat(), end))
        c.execute("UPDATE habits SET changed = ? WHERE id = ?", (time.time(), hid))
    _sched_act(hid, "pause")
    _audit("habits.pause", {"id": hid, "until": end})
    return dict(get(hid), said=(WORDS["paused_until"].format(day=end) if end
                                else WORDS["paused"]))


def resume(habit_id) -> dict:
    """End today's pause (the reminder asks again, the habit is to do again).
    Past paused days stay on the calendar as they were."""
    hid = str(habit_id or "")
    if _row(hid) is None:
        raise KeyError("no such habit")
    today = _today()
    yesterday = (today - _dt.timedelta(days=1)).isoformat()
    with _LOCK, _connect() as c:
        c.execute("DELETE FROM pauses WHERE habit = ? AND start >= ?", (hid, today.isoformat()))
        c.execute("UPDATE pauses SET end = ?, lifted = 1 WHERE habit = ? AND start < ? "
                  "AND (end = '' OR end >= ?)", (yesterday, hid, today.isoformat(), today.isoformat()))
        c.execute("UPDATE habits SET changed = ? WHERE id = ?", (time.time(), hid))
    _sched_act(hid, "resume")
    _audit("habits.resume", {"id": hid})
    return dict(get(hid), said=WORDS["resumed"])


def sweep_pauses() -> list:
    """Wake every habit whose pause ended before today: its reminder is resumed,
    once (`lifted`), so a job the owner paused by hand later is never touched.
    Called at start-up, on a slow timer and whenever a client reads the list, so
    a holiday pause lifts itself without the owner opening anything."""
    today = _today().isoformat()
    with _LOCK, _connect() as c:
        due = [str(r["habit"]) for r in c.execute(
            "SELECT DISTINCT p.habit FROM pauses p JOIN habits h ON h.id = p.habit "
            "WHERE p.lifted = 0 AND p.end != '' AND p.end < ? AND h.stopped IS NULL "
            "AND NOT EXISTS (SELECT 1 FROM pauses q WHERE q.habit = p.habit "
            "AND q.start <= ? AND (q.end = '' OR q.end >= ?))",
            (today, today, today)).fetchall()]
    woke = []
    for hid in due:
        row = _row(hid)
        job = row["job"] if row is not None else None
        sched = _scheduler()
        if job and sched is not None:
            try:
                state = sched.get().job(str(job))
            except Exception:
                state = None
            if isinstance(state, dict) and state.get("state") == "paused":
                _sched_act(hid, "resume")
                woke.append(hid)
        with _LOCK, _connect() as c:
            c.execute("UPDATE pauses SET lifted = 1 WHERE habit = ? AND end != '' AND end < ?",
                      (hid, today))
    return woke


def _tick_view(row) -> dict:
    return {"habit": str(row["habit"]), "day": str(row["day"]),
            "at": float(row["at"]), "words": str(row["words"] or ""),
            "status": str(row["status"] or "done")}


def _json(raw, default):
    try:
        out = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return default
    return out if isinstance(out, type(default)) else default


# --------------------------------------------------------------------------
#   Creating, ticking, stopping
# --------------------------------------------------------------------------

def _scheduler():
    """The one scheduler, or None - lazily, so importing this module on a PC
    without jarvis_schedule.py is harmless."""
    try:
        import jarvis_schedule
        return jarvis_schedule
    except Exception:
        return None


def ask_block(habit_id: str, text: str, settings=None) -> dict:
    """The yes / no question a habit's reminder asks (2026-12-03): "Did you do
    this today: <habit>?" with three buttons - the owner's own "yes, I did",
    "no, not today" and "later". The first two write that day's row through
    `record_tick`; the third is the scheduler's ordinary snooze. Both apps
    already draw reminder questions, so this needs no screen of its own. The
    owner's own wording (`settings`) replaces the defaults when they set it."""
    settings = settings if isinstance(settings, dict) else {}
    words = str(text)
    if len(words) > 120:
        words = words[:117].rstrip() + "..."
    question = str(settings.get("question") or f"Did you do this today: {words}?")
    return {"kind": "ask",
            "question": question,
            "buttons": [{"label": str(settings.get("yes") or "Yes, I did"),
                         "does": "record", "result": "done"},
                        {"label": str(settings.get("no") or "No, not today"),
                         "does": "record", "result": "missed"},
                        {"label": "Later", "does": "snooze", "minutes": 60}],
            "record": {"history": True, "habit": str(habit_id)}}


def job_text(text: str, settings=None) -> str:
    """What the reminder card says: the habit, and its steps when it has some
    ("Stretch - steps: 1) stand up 2) reach up"). Capped like any job text."""
    steps = (settings or {}).get("steps") if isinstance(settings, dict) else None
    out = str(text)
    if isinstance(steps, list) and steps:
        out += " - steps: " + " ".join(f"{n}) {t}" for n, t in enumerate(steps, 1))
    if len(out) > MAX_JOB_TEXT:
        out = out[: MAX_JOB_TEXT - 3].rstrip() + "..."
    return out


def _add_checkin(sched, habit_id: str, text: str, rule: dict, settings=None) -> dict:
    """The repeating job for a habit: a reminder that asks yes or no. A PC
    whose scheduler will not take that (an old build) falls back to the plain
    check-in kind, so making a habit never fails for this."""
    try:
        return sched.get().add_repeat("reminder", rule, text=job_text(text, settings),
                                      source="app",
                                      action=ask_block(habit_id, text, settings))
    except ValueError as exc:
        if "rule" in str(exc).lower():
            raise
        return sched.get().add_repeat(KIND, rule, text=text, source="app")


def _clean_steps(steps) -> list:
    if isinstance(steps, str):
        steps = re.split(r"\s*(?:,|;|\bthen\b|\band\b)\s*", steps)
    out = []
    for raw in steps or []:
        t = _clean(raw, MAX_STEP, "a step")
        if t:
            out.append(t[0].upper() + t[1:])
    if len(out) > MAX_STEPS:
        raise ValueError(f"a habit can have at most {MAX_STEPS} steps")
    return out


def update(habit_id, *, rule=None, question=None, yes=None, no=None, steps=None) -> dict:
    """Change one habit's reminder: its time and days (`rule`), the question's
    words, the yes / no button words, or its steps. Only what is passed
    changes; an empty string puts a wording back to the default and an empty
    list clears the steps. The new reminder is made BEFORE the old one is
    deleted, so a refusal (a bad rule) leaves the habit exactly as it was."""
    row = _row(habit_id)
    if row is None or row["stopped"] is not None:
        raise KeyError("no such habit")
    sched = _scheduler()
    if sched is None:
        raise RuntimeError("the scheduler is not available")
    settings = dict(_json(row["settings"], {}))
    new_rule = _json(row["rule"], {}) if rule is None else rule
    if not isinstance(new_rule, dict):
        raise ValueError("a rule is a small object")
    for key, value, cap, what in (("question", question, MAX_QUESTION, "the question"),
                                  ("yes", yes, MAX_LABEL, "a button's words"),
                                  ("no", no, MAX_LABEL, "a button's words")):
        if value is None:
            continue
        t = _clean(value, cap, what)
        if t:
            settings[key] = t
        else:
            settings.pop(key, None)
    if steps is not None:
        clean = _clean_steps(steps)
        if clean:
            settings["steps"] = clean
        else:
            settings.pop("steps", None)
    hid, text, old = str(row["id"]), str(row["text"]), row["job"]
    job = _add_checkin(sched, hid, text, new_rule, settings)
    try:
        with _LOCK, _connect() as c:
            c.execute("UPDATE habits SET rule = ?, settings = ?, job = ?, changed = ? "
                      "WHERE id = ?", (json.dumps(new_rule), json.dumps(settings),
                                       job.get("id"), time.time(), hid))
    except Exception:
        try:
            sched.get().act(str(job.get("id")), "delete")
        except Exception:
            pass
        raise
    if old:
        try:
            sched.get().act(str(old), "delete")
        except Exception:
            pass
    _audit("habits.update", {"id": hid})
    return dict(get(hid), checkin=job)


def create(text, rule=None) -> dict:
    """A new habit and its repeating nudge, at once, with NO card: the same
    class as a plain repeating reminder (Kind.plain_repeat, decided
    2026-09-26). The owner's own tap is the whole of the permission - it reads
    nothing new and acts on nothing.

    THE ORDER IS DELIBERATE, and it is jarvis_goals.accept's own order: the
    count and the id in one SHORT database block, then the scheduler call with
    no connection held (a connection held open across another module's work is
    how a database gets locked out from under it), then the row. If the row
    cannot be written, the job it just made is deleted again - a reminder for a
    habit that does not exist would fire at the owner for nothing.
    """
    text = _clean_text(text)
    sched = _scheduler()
    if sched is None:
        raise RuntimeError("the scheduler is not available")
    clean_rule = dict(DEFAULT_RULE) if rule is None else rule
    if not isinstance(clean_rule, dict):
        raise ValueError("a rule is a small object")
    with _LOCK:
        with _connect() as c:
            active = int(c.execute(
                "SELECT COUNT(*) FROM habits WHERE stopped IS NULL").fetchone()[0])
            if active >= MAX_HABITS:
                raise OverflowError(f"there are already {MAX_HABITS} habits - "
                                    "stop one before adding another")
            hid = _new_id()
        # add_repeat validates the rule through the scheduler's own check_rule
        # and, because this kind is plain_repeat, raises nothing at all.
        job = _add_checkin(sched, hid, text, clean_rule)
        try:
            now = time.time()
            with _connect() as c:
                c.execute("INSERT INTO habits (id, text, rule, job, created, changed, "
                          "stopped) VALUES (?,?,?,?,?,?,NULL)",
                          (hid, text, json.dumps(clean_rule), job.get("id"), now, now))
        except Exception:
            try:
                sched.get().act(str(job.get("id")), "delete")
            except Exception:
                pass
            raise
    _audit("habits.create", {"id": hid})
    return dict(get(hid), checkin=job)


def _row(habit_id):
    with _LOCK, _connect() as c:
        return c.execute("SELECT * FROM habits WHERE id = ?",
                         (str(habit_id or ""),)).fetchone()


def get(habit_id, days: int = 30) -> Optional[dict]:
    row = _row(habit_id)
    if row is None:
        return None
    return dict(_habit_view(row, _last_tick(str(row["id"]))), history=_history(row["id"], days))


def _last_tick(habit_id: str) -> str:
    with _LOCK, _connect() as c:
        row = c.execute("SELECT MAX(day) AS d FROM ticks WHERE habit = ? "
                        "AND status = 'done'",
                        (habit_id,)).fetchone()
    return str(row["d"] or "") if row is not None else ""


def _history(habit_id: str, days: int) -> list:
    days = max(1, min(int(days or 30), MAX_DAYS))
    since = (_today() - _dt.timedelta(days=days - 1)).isoformat()
    with _LOCK, _connect() as c:
        rows = c.execute("SELECT * FROM ticks WHERE habit = ? AND day >= ? "
                         "ORDER BY day DESC", (habit_id, since)).fetchall()
    return [_tick_view(r) for r in rows]


def list_habits(history_days: int = 30) -> list:
    """Every habit, newest first, each with its own recent ticks (the chart's
    own data - rows, never a rate)."""
    try:
        sweep_pauses()  # a pause that ended lifts here too, not only on the timer
    except Exception:
        pass
    with _LOCK, _connect() as c:
        rows = c.execute("SELECT * FROM habits ORDER BY created DESC").fetchall()
    return [dict(_habit_view(r, _last_tick(str(r["id"]))),
                 history=_history(r["id"], history_days))
            for r in rows]


def record_tick(habit_id, *, day=None, words="", source="app",
                status="done") -> dict:
    """Record ONE tick for one day. Idempotent by construction.

    `PRIMARY KEY (habit, day)` is the whole of the rule: the first call
    inserts the row, every later call that day keeps it and says
    `"added": False`. Two taps cannot make two rows, so a habit cannot be
    "double-counted" - which is also why no score is possible to inflate.

    Raises KeyError for an unknown habit and ValueError for a stopped one: a
    habit the owner stopped does not quietly keep collecting ticks. No card is
    raised, nothing is learned, nothing is sent anywhere.

    THIS IS THE REMINDER LANE'S ENTRY POINT (see the module docstring): call it
    with the habit id only; nothing here needs a listening server.
    """
    hid = str(habit_id or "")
    day = _iso_day(day)
    note = _clean(words, MAX_WORDS, "the words on a tick")
    status = str(status or "done").strip().lower()
    if status not in STATUSES:
        raise ValueError("a day is either done or missed")
    changed_from = ""
    with _LOCK, _connect() as c:
        row = c.execute("SELECT * FROM habits WHERE id = ?", (hid,)).fetchone()
        if row is None:
            raise KeyError("no such habit")
        if row["stopped"] is not None:
            raise ValueError("that habit is stopped")
        now = time.time()
        cur = c.execute("INSERT OR IGNORE INTO ticks (habit, day, at, words, status) "
                        "VALUES (?,?,?,?,?)", (hid, day, now, note, status))
        added = cur.rowcount == 1
        if not added:
            # The owner changed their mind about that day ("no" then "actually
            # yes"): the one row takes the new answer. Same status = no change.
            old = c.execute("SELECT status FROM ticks WHERE habit = ? AND day = ?",
                            (hid, day)).fetchone()
            if old is not None and str(old["status"] or "done") != status:
                changed_from = str(old["status"] or "done")
                c.execute("UPDATE ticks SET status = ?, at = ?, "
                          "words = CASE WHEN ? <> '' THEN ? ELSE words END "
                          "WHERE habit = ? AND day = ?",
                          (status, now, note, note, hid, day))
                c.execute("UPDATE habits SET changed = ? WHERE id = ?", (now, hid))
        if added:
            c.execute("UPDATE habits SET changed = ? WHERE id = ?", (now, hid))
        tick = c.execute("SELECT * FROM ticks WHERE habit = ? AND day = ?",
                         (hid, day)).fetchone()
    if added:
        # `source` comes from the caller (a route body, the reminder lane) and
        # is NOT the owner's words: it is a short tag. Capped here so a client
        # cannot push an unbounded string into the audit log through it.
        _audit("habits.tick", {"id": hid, "day": day,
                               "source": str(source or "")[:40]})
    if added:
        said = WORDS["ticked"] if status == "done" else WORDS["missed"]
    elif changed_from:
        said = (WORDS["changed_to_done"] if status == "done"
                else WORDS["changed_to_missed"])
        _audit("habits.change", {"id": hid, "day": day, "to": status})
    else:
        said = WORDS["already"]
    return {"ok": True, "added": bool(added), "changed": bool(changed_from),
            "tick": _tick_view(tick), "said": said}


def tick(habit_id, **kw) -> dict:
    """The route's name for `record_tick` - one function, so a tick means the
    same thing whether it came from an app, a reminder or a voice action."""
    return record_tick(habit_id, **kw)


def record_missed(habit_id, **kw) -> dict:
    """The owner's own "no, I didn't" for one day - one row, no card, no
    score, and it can be changed to done later the same way."""
    kw["status"] = "missed"
    return record_tick(habit_id, **kw)


def untick(habit_id, *, day=None) -> dict:
    """Take back ONE mistaken tick for one day. No card, immediate, and it
    never touches another day's row."""
    hid = str(habit_id or "")
    day = _iso_day(day)
    with _LOCK, _connect() as c:
        if c.execute("SELECT 1 FROM habits WHERE id = ?", (hid,)).fetchone() is None:
            raise KeyError("no such habit")
        cur = c.execute("DELETE FROM ticks WHERE habit = ? AND day = ?", (hid, day))
        removed = cur.rowcount > 0
    if removed:
        _audit("habits.untick", {"id": hid, "day": day})
    return {"ok": True, "removed": bool(removed), "day": day}


def stop(habit_id) -> dict:
    """Stop tracking a habit: one tap, immediate, and EVERY TICK STAYS.

    The repeating job is deleted so it never fires again, the habit is marked
    stopped so it cannot take a new tick, and the history is untouched -
    stopping is "no more asks", never "delete what happened".
    """
    hid = str(habit_id or "")
    with _LOCK, _connect() as c:
        row = c.execute("SELECT * FROM habits WHERE id = ?", (hid,)).fetchone()
        if row is None:
            raise KeyError("no such habit")
        job = row["job"]
        if row["stopped"] is None:
            c.execute("UPDATE habits SET stopped = ?, changed = ? WHERE id = ?",
                      (time.time(), time.time(), hid))
    if job:
        sched = _scheduler()
        if sched is not None:
            try:
                sched.get().act(str(job), "delete")
            except Exception:
                pass  # a job already gone is not a reason to keep the habit on
    _audit("habits.stop", {"id": hid})
    return dict(get(hid), said=WORDS["stopped"])


def habit_id_for_job(job_id) -> str:
    """The reverse of `job` - looked up FROM the habit, never by parsing the
    job's own text (the habit's words are for display only)."""
    with _LOCK, _connect() as c:
        row = c.execute("SELECT id FROM habits WHERE job = ?", (str(job_id),)).fetchone()
    return str(row["id"]) if row is not None else ""


# --------------------------------------------------------------------------
#   The scheduler's own hooks - deterministic, and they act on nothing
# --------------------------------------------------------------------------

def habit_note(habit_id) -> str:
    """The line both apps show under the habit's job in Coming up. One
    sentence, the habit's own words, no count, no streak and no praise."""
    row = _row(habit_id)
    if row is None or row["stopped"] is not None:
        return ""
    return WORDS["note"].format(text=str(row["text"]))


def on_habit_fire(job_id: str) -> None:
    """register_kind's on_fire for KIND. Calls no model, no tool, raises no
    card and writes nothing: a habit going off is a reminder the owner asked
    for, and the note under it is the whole output."""
    try:
        habit_note(habit_id_for_job(job_id))
    except Exception:
        pass  # a bad read must never take the scheduler's loop down


# --------------------------------------------------------------------------
#   The week in review: counts of stored rows, never interpretations
# --------------------------------------------------------------------------

def _week_window(day=None) -> tuple:
    """The seven days BEFORE the day the review runs - the week that passed,
    not the week in progress. Deterministic, so two PCs agree."""
    end = _dt.date.fromisoformat(_iso_day(day)) - _dt.timedelta(days=1)
    start = end - _dt.timedelta(days=6)
    return start.isoformat(), end.isoformat()


def _goal_steps(start: str, end: str, reader=None):
    """How many goal steps were ticked inside the window, by reading the goals
    store's OWN rows (jarvis_goals.Goals with no scheduler: a read only).

    `done_at` is the only record a step keeps, so this counts the steps whose
    latest tick falls in the window. It reads nothing else, calls no model and
    writes nothing - and if the goals module is not on this PC it says so
    (None) rather than reporting a confident zero.
    """
    if reader is not None:
        return reader(start, end)
    try:
        import jarvis_goals
    except Exception:
        return None
    try:
        store = jarvis_goals.Goals()          # no scheduler: read only
        lo, hi = _day_start(start), _day_end(end)
        n = 0
        for goal in store.list():
            for step in goal.get("plan") or []:
                at = step.get("done_at")
                if step.get("done") and isinstance(at, (int, float)) and lo <= at <= hi:
                    n += 1
        return n
    except Exception:
        return None


def _reminders_fired(start: str, end: str, reader=None):
    """How many jobs the owner was told about went off inside the window, from
    the scheduler's own `fired_since` - the same list "What did I miss?" reads.
    None (never a confident 0) when the scheduler cannot be asked."""
    if reader is not None:
        return reader(start, end)
    try:
        sched = _scheduler()
        if sched is None:
            return None
        return len(sched.get().fired_since(_day_start(start), _day_end(end)))
    except Exception:
        return None


def _mood_days(start: str, end: str, reader=None):
    """How many days of the window hold a mood row, and nothing about what the
    value was: the review counts rows, it does not read a mood out loud."""
    if reader is not None:
        return reader(start, end)
    try:
        import jarvis_mood
        return int(jarvis_mood.count_days(start, end))
    except Exception:
        return None


def week_summary(day=None, *, goal_reader=None, reminder_reader=None,
                 mood_reader=None) -> dict:
    """The week that passed, as COUNTS OF STORED ROWS and nothing else.

    Four numbers, each from a store this project already keeps:
      * habit ticks         - this module's own `ticks` rows (with the per-habit
                              counts, and the habit's own words);
      * goal steps ticked    - jarvis_goals' plan rows whose `done_at` is in it;
      * reminders that went off - jarvis_schedule's own fired list;
      * mood rows present    - jarvis_mood's rows, a DAY COUNT only (the values
                              are never read here, so a review can never say
                              what a mood was).
    No model is called, no tool runs, no file is read beyond those stores. A
    count that could not be read is None, never a made-up zero.
    """
    start, end = _week_window(day)
    with _LOCK, _connect() as c:
        rows = c.execute("SELECT habit, COUNT(*) AS n FROM ticks "
                         "WHERE day >= ? AND day <= ? AND status = 'done' "
                         "GROUP BY habit", (start, end)).fetchall()
        missed_rows = c.execute("SELECT habit, COUNT(*) AS n FROM ticks "
                                "WHERE day >= ? AND day <= ? AND status = 'missed' "
                                "GROUP BY habit", (start, end)).fetchall()
        names = {}
        for r in c.execute("SELECT id, text FROM habits").fetchall():
            names[str(r["id"])] = str(r["text"])
    per_habit = [{"text": names.get(str(r["habit"]), ""), "ticks": int(r["n"])}
                 for r in rows]
    missed_per = [{"text": names.get(str(r["habit"]), ""), "missed": int(r["n"])}
                  for r in missed_rows]
    mood_n = _mood_days(start, end, mood_reader)
    out = {
        "from": start,
        "to": end,
        "habit_ticks": sum(int(r["n"]) for r in rows),
        "habits": per_habit,
        "habit_missed": sum(int(r["n"]) for r in missed_rows),
        "habits_missed": missed_per,
        "goal_steps": _goal_steps(start, end, goal_reader),
        "reminders": _reminders_fired(start, end, reminder_reader),
        "mood_rows": mood_n,
        "mood_days_in_week": 7,
        "note": WORDS["counts_note"],
    }
    out["text"] = render_week(out)
    return out


def _count_line(label: str, n) -> str:
    return f"{label}: not read on this PC" if n is None else f"{label}: {n}"


def render_week(summary: dict) -> str:
    """The review as plain lines. Deterministic: the same stored rows always
    produce the same words, because nothing here is generated and nothing is
    interpreted. It says out loud that these are counts."""
    start, end = summary.get("from", ""), summary.get("to", "")
    lines = [f"{WORDS['week_title']}, {start} to {end}"]
    habits = [h for h in summary.get("habits") or [] if h.get("ticks")]
    if habits:
        each = ", ".join(f"{h['text']} {h['ticks']}" for h in habits)
        lines.append(f"Habit ticks: {summary.get('habit_ticks', 0)} ({each})")
    else:
        lines.append("Habit ticks: 0")
    missed = [h for h in summary.get("habits_missed") or [] if h.get("missed")]
    if missed:
        each = ", ".join(f"{h['text']} {h['missed']}" for h in missed)
        lines.append(f"Marked not done: {summary.get('habit_missed', 0)} ({each})")
    lines.append(_count_line("Goal steps ticked", summary.get("goal_steps")))
    lines.append(_count_line("Reminders that went off", summary.get("reminders")))
    mood = summary.get("mood_rows")
    if mood is None:
        lines.append("Mood entries: not read on this PC")
    else:
        lines.append(f"Mood entries: {mood} of {summary.get('mood_days_in_week', 7)} days")
    lines.append(summary.get("note") or WORDS["counts_note"])
    return "\n".join(lines)


# --------------------------------------------------------------------------
#   Chat phrases (2026-12-03): the owner's own sentences, no model
# --------------------------------------------------------------------------
#
# jarvis_quick.py calls `parse_phrase(sentence)` with the already-normalised,
# lower-cased sentence and, on a match, `run_phrase(kind, fields)`. It is a
# GRAMMAR: the whole sentence must fit, and a "did"/"didn't" sentence only
# counts when its words name exactly one habit the owner is tracking - so "I
# did the laundry" with no laundry habit goes on to the model untouched.
# Nothing here raises a card: it only does what a tap in the app does.

_STOP_WORDS = frozenset("a an the my of to and for some any more".split())
def _note(k: str = "") -> str:
    return (r"(?:\s*(?:,|;|-|\bbecause\b|\bbut\b|\bso\b)\s*(?P<note" + k
            + r">.+))?")


_DAYWORD = r"(?:\s+(?:today|this\s+morning|this\s+afternoon|this\s+evening|tonight))?"
_ART = r"(?:(?:my|the|a|an)\s+)?"

_P_WEEK = re.compile(
    r"(?P<way>turn\s+on|start|enable|turn\s+off|stop|disable)\s+(?:the\s+|my\s+)?"
    r"(?:weekly\s+habit\s+(?:summary|review)|habit\s+week\s+in\s+review|"
    r"week\s+in\s+review|weekly\s+summary\s+of\s+my\s+habits)")
_P_LIST = re.compile(
    r"(?:how\s+are\s+my\s+habits(?:\s+going)?|how\s+am\s+i\s+doing\s+(?:with|on)\s+my\s+habits|"
    r"(?:show|list|what\s+are)\s+my\s+habits|my\s+habits|habit\s+status|"
    r"what\s+habits\s+(?:am\s+i\s+tracking|do\s+i\s+have))")
_P_MAKE = re.compile(
    r"(?:(?:start|begin)\s+tracking\s+(?:a\s+|the\s+)?habit(?:\s+of|\s+to)?\s+"
    r"|track\s+(?:a\s+|the\s+)?habit(?:\s+of|\s+to)?\s+"
    r"|(?:add|create|make|set\s+up)\s+(?:a\s+|new\s+|a\s+new\s+)?habit(?:\s+of|\s+to|:)?\s+"
    r"|i\s+want\s+to\s+(?:build|start|form)\s+(?:a\s+|the\s+)?habit\s+(?:of|to)\s+"
    r"|help\s+me\s+(?:build|form|start)\s+(?:a\s+)?habit\s+(?:of|to)\s+)"
    r"(?P<x>[a-z][a-z0-9' ,-]{1,120})")
_P_STOP = re.compile(
    r"(?:stop\s+tracking\s+(?:the\s+|my\s+)?(?:habit\s+(?:of\s+)?)?(?P<x>[a-z][a-z0-9' -]{1,120})"
    r"|(?:stop|delete|remove)\s+(?:the\s+|my\s+)?(?P<y>[a-z][a-z0-9' -]{1,120}?)\s+habit)")
_P_MISSED = re.compile(
    r"(?:i\s+(?:didn't|did\s+not|haven't|have\s+not|couldn't|could\s+not|skipped|missed)\s+"
    r"(?:(?:do|manage\s+to|get\s+to|finish|go\s+for|go)\s+)?" + _ART +
    r"(?P<x>[a-z][a-z0-9' -]{1,80}?)" + _DAYWORD + _note() + r"|"
    r"(?:mark|log|tick)\s+" + _ART + r"(?P<y>[a-z][a-z0-9' -]{1,80}?)\s+as\s+"
    r"(?:missed|not\s+done|skipped)" + _DAYWORD + _note("2") + r")")
_P_DONE = re.compile(
    r"(?:(?:i\s+|i've\s+|i\s+have\s+)(?:did|done|completed|finished|managed|just\s+did)\s+"
    r"(?:(?:to\s+)?(?:do|go\s+for)\s+)?" + _ART +
    r"(?P<x>[a-z][a-z0-9' -]{1,80}?)" + _DAYWORD + _note() + r"|"
    r"(?:mark|log|tick|check\s+off)\s+" + _ART + r"(?P<y>[a-z][a-z0-9' -]{1,80}?)\s+"
    r"(?:as\s+)?(?:done|complete|completed)" + _DAYWORD + _note("2") + r")")


_H = r"(?:my\s+|the\s+)?(?P<x>[a-z][a-z0-9' -]{1,60}?)(?:\s+habit)?"
_SETTING_PATTERNS = (
    ("steps_set", re.compile(r"(?:set\s+)?(?:the\s+)?steps\s+(?:for|of|on)\s+" + _H
                             + r"\s+(?:are|to|:)\s*(?P<v>.+)")),
    ("steps_set", re.compile(r"for\s+" + _H + r",?\s+the\s+steps\s+are\s+(?P<v>.+)")),
    ("steps_show", re.compile(r"(?:what\s+are|show|list)\s+(?:the\s+)?steps\s+(?:for|of|on)\s+"
                              + _H)),
    ("steps_clear", re.compile(r"(?:clear|remove|delete)\s+(?:the\s+)?steps\s+(?:for|of|on)\s+"
                               + _H)),
    ("question", re.compile(r"(?:change|set)\s+(?:the\s+)?(?:reminder\s+)?question\s+"
                            r"(?:for|of|on)\s+" + _H + r"\s+to\s+(?P<v>.+)")),
    ("question_reset", re.compile(r"reset\s+(?:the\s+)?(?:reminder\s+)?question\s+"
                                  r"(?:for|of|on)\s+" + _H)),
    ("label", re.compile(r"(?:change|set|rename|call)\s+(?:the\s+)?(?P<which>yes|no)\s+button\s+"
                         r"(?:for|of|on)\s+" + _H + r"\s+(?:to|as)\s+(?P<v>.+)")),
    ("when", re.compile(r"remind\s+me\s+(?:about|to\s+do|to)\s+" + _H
                        + r"\s+(?P<v>(?:at|on|every|each|daily|weekdays|weekends)\b.+)")),
    ("when", re.compile(r"(?:move|change|set)\s+" + _H + r"(?:\s+reminder)?\s+to\s+(?P<v>.+)")),
)

_DAY_NAMES = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
              "friday": 4, "saturday": 5, "sunday": 6}


def parse_when(text: str, current=None):
    """A new rule from words like "7pm", "19:30", "weekdays", "mondays and
    fridays" or "every day" - or None when the words name neither a time nor
    days. Whatever the words leave out keeps what the habit already has."""
    t = " ".join(str(text or "").lower().replace(".", " ").split())
    base = dict(current) if isinstance(current, dict) else dict(DEFAULT_RULE)
    at = None
    m = re.search(r"\b(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*(am|pm)\b", t)
    if m:
        h = int(m.group(1)) % 12 + (12 if m.group(3) == "pm" else 0)
        at = f"{h:02d}:{m.group(2) or '00'}"
    else:
        m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", t)
        if m:
            at = f"{int(m.group(1)):02d}:{m.group(2)}"
        elif re.search(r"\bnoon\b", t):
            at = "12:00"
    days = None
    if re.search(r"\bweekdays?\b", t):
        days = [0, 1, 2, 3, 4]
    elif re.search(r"\bweekends?\b", t):
        days = [5, 6]
    elif re.search(r"\b(?:every\s+day|daily|each\s+day)\b", t):
        days = [0, 1, 2, 3, 4, 5, 6]
    else:
        named = sorted({_DAY_NAMES[d] for d in re.findall(
            r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)s?\b", t)})
        days = named or None
    if at is None and days is None:
        return None
    if at is not None:
        base["at"] = at
    base.setdefault("at", DEFAULT_RULE["at"])
    if days is not None:
        if len(days) == 7:
            base = {"every": "day", "at": base["at"]}
        else:
            base = {"every": "week", "at": base["at"], "days": days}
    return base


def _describe_rule(rule: dict) -> str:
    at = str(rule.get("at") or "")
    if rule.get("every") == "week" and rule.get("days"):
        names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        days = [d for d in rule["days"] if isinstance(d, int) and 0 <= d <= 6]
        if days == [0, 1, 2, 3, 4]:
            on = "on weekdays"
        elif days == [5, 6]:
            on = "on weekends"
        else:
            on = "on " + ", ".join(names[d] for d in days)
        return f"at {at} {on}".strip()
    return f"at {at} every day".strip()


def _upper(t: str) -> str:
    t = t.strip(" .")
    return t[:1].upper() + t[1:]


def _parse_setting(s: str):
    for kind, pattern in _SETTING_PATTERNS:
        m = pattern.fullmatch(s)
        if not m:
            continue
        hits = _match_habits(m.group("x"))
        if not hits:
            return None
        if len(hits) > 1:
            return "ask", {"names": [h[1] for h in hits]}
        hid, text = hits[0]
        f = {"id": hid, "text": text}
        value = m.groupdict().get("v")
        if kind == "when":
            row = _row(hid)
            rule = parse_when(value, _json(row["rule"], {}) if row is not None else None)
            if rule is None:
                return None
            f["rule"] = rule
        elif kind == "label":
            f["which"] = m.group("which")
            f["value"] = _upper(value)
        elif kind == "question":
            f["value"] = _upper(value)
        elif kind == "steps_set":
            f["value"] = value
        return kind, f
    return None


def _stem(tok: str) -> str:
    for suffix, keep in (("ing", 4), ("ed", 3), ("es", 3), ("s", 3), ("e", 3)):
        if tok.endswith(suffix) and len(tok) - len(suffix) >= keep:
            return tok[: -len(suffix)]
    return tok


def _stems(text: str) -> set:
    return {_stem(t) for t in re.findall(r"[a-z0-9']+", str(text).lower())
            if t not in _STOP_WORDS}


def _match_habits(words: str) -> list:
    """The ACTIVE habits whose own words contain every word of `words`
    (stemmed, so "stretching" finds "Stretch"). Empty when nothing fits."""
    want = _stems(words)
    if not want:
        return []
    with _LOCK, _connect() as c:
        rows = c.execute("SELECT id, text FROM habits WHERE stopped IS NULL "
                         "ORDER BY created DESC").fetchall()
    hits = [(str(r["id"]), str(r["text"])) for r in rows if want <= _stems(r["text"])]
    exact = [h for h in hits if _stems(h[1]) == want]
    return exact if len(exact) == 1 else hits


def parse_phrase(s: str):
    """(kind, fields) when the whole sentence is a habit command, else None."""
    s = str(s or "").strip()
    if not s or len(s) > 300:
        return None
    m = _P_WEEK.fullmatch(s)
    if m:
        on = m.group("way") in ("turn on", "start", "enable") or m.group("way").startswith("turn on")
        return ("week_on" if on else "week_off"), {}
    if _P_LIST.fullmatch(s):
        return "list", {}
    m = _P_MAKE.fullmatch(s)
    if m:
        text = m.group("x").strip(" ,-")
        return ("make", {"text": text}) if text else None
    m = _P_STOP.fullmatch(s)
    if m:
        words = m.group("x") or m.group("y") or ""
        hits = _match_habits(words)
        if not hits:
            return None
        return ("ask", {"names": [h[1] for h in hits]}) if len(hits) > 1 \
            else ("stop", {"id": hits[0][0], "text": hits[0][1]})
    got = _parse_setting(s)
    if got is not None:
        return got
    for pattern, status in ((_P_MISSED, "missed"), (_P_DONE, "done")):
        m = pattern.fullmatch(s)
        if m:
            words = m.group("x") or m.group("y") or ""
            hits = _match_habits(words)
            if not hits:
                return None
            if len(hits) > 1:
                return "ask", {"names": [h[1] for h in hits]}
            note = (m.group("note") or m.group("note2") or "").strip()
            return "log", {"id": hits[0][0], "text": hits[0][1],
                           "status": status, "note": note}
    return None


def _week_counts(hid: str) -> tuple:
    """(done, missed) for this habit over the last seven days, counts only."""
    since = (_today() - _dt.timedelta(days=6)).isoformat()
    with _LOCK, _connect() as c:
        rows = c.execute("SELECT status, COUNT(*) AS n FROM ticks WHERE habit = ? "
                         "AND day >= ? GROUP BY status", (hid, since)).fetchall()
    got = {str(r["status"]): int(r["n"]) for r in rows}
    return got.get("done", 0), got.get("missed", 0)


def run_phrase(kind: str, f: dict) -> str:
    """Do what a tap would do and answer in one short plain sentence."""
    try:
        if kind == "make":
            out = create(f["text"])
            return (f'Tracking "{out.get("text") or f["text"]}". '
                    "It will check in with you, and you can answer yes or no. "
                    "Say \"how are my habits\" any time.")
        if kind == "ask":
            return "Which one do you mean: " + " or ".join(f'"{n}"' for n in f["names"]) + "?"
        if kind == "stop":
            stop(f["id"])
            return f'Stopped tracking "{f["text"]}". Everything you recorded stays on your list.'
        if kind in ("steps_set", "steps_clear", "question", "question_reset",
                    "label", "when"):
            args = {"steps_set": {"steps": f.get("value")}, "steps_clear": {"steps": []},
                    "question": {"question": f.get("value")},
                    "question_reset": {"question": ""},
                    "label": {("yes" if f.get("which") == "yes" else "no"): f.get("value")},
                    "when": {"rule": f.get("rule")}}[kind]
            got = update(f["id"], **args)
            if kind == "steps_set":
                steps = got["settings"].get("steps", [])
                return (f'Saved {len(steps)} step{"" if len(steps) == 1 else "s"} for '
                        f'"{f["text"]}". They show on its reminder: ' + "; ".join(steps) + ".")
            if kind == "steps_clear":
                return f'Cleared the steps for "{f["text"]}".'
            if kind == "when":
                return f'"{f["text"]}" will remind you {_describe_rule(got["rule"])}.'
            if kind == "label":
                return f'The {f["which"]} button for "{f["text"]}" now says "{f["value"]}".'
            return (f'The question for "{f["text"]}" is now: {f["value"]}' if kind == "question"
                    else f'The question for "{f["text"]}" is back to the usual one.')
        if kind == "steps_show":
            steps = (get(f["id"]) or {}).get("settings", {}).get("steps", [])
            return (f'Steps for "{f["text"]}": ' + "; ".join(steps) + "." if steps
                    else f'"{f["text"]}" has no steps yet. Say "the steps for {f["text"].lower()} '
                         'are first thing, second thing".')
        if kind == "week_on":
            return start_week()["said"]
        if kind == "week_off":
            return stop_week()["said"]
        if kind == "log":
            out = record_tick(f["id"], words=f.get("note", ""), source="chat",
                              status=f.get("status", "done"))
            done, missed = _week_counts(f["id"])
            if f.get("status") == "missed":
                head = f'Noted - "{f["text"]}" not done today. That is fine; it stays on your list.'
            elif out.get("changed"):
                head = f'Changed - "{f["text"]}" is done for today.'
            elif out.get("added"):
                head = f'Ticked "{f["text"]}" for today.'
            else:
                head = f'"{f["text"]}" was already ticked for today.'
            return f"{head} Last 7 days: {done} done, {missed} not done."
        if kind == "list":
            with _LOCK, _connect() as c:
                rows = c.execute("SELECT id, text FROM habits WHERE stopped IS NULL "
                                 "ORDER BY created DESC").fetchall()
            if not rows:
                return 'You are not tracking any habits yet. Say "track a habit of walking".'
            today = _today().isoformat()
            lines = []
            for r in rows:
                done, missed = _week_counts(str(r["id"]))
                with _LOCK, _connect() as c:
                    t = c.execute("SELECT status FROM ticks WHERE habit = ? AND day = ?",
                                  (str(r["id"]), today)).fetchone()
                now = {"done": "done today", "missed": "not done today"}.get(
                    str(t["status"]) if t is not None else "", "not answered today")
                lines.append(f'{r["text"]}: {done} done, {missed} not done in 7 days; {now}')
            return "\n".join(lines)
    except KeyError:
        return "I could not find that habit."
    except (ValueError, RuntimeError) as exc:
        return str(exc) or "That could not be done."
    return "That could not be done."


def _capture_target() -> str:
    """The first journal target this PC is actually set up for, or ""."""
    try:
        import jarvis_note_capture
        have = list(jarvis_note_capture.available_targets())
    except Exception:
        return ""
    for name in ("obsidian", "logseq", "joplin"):
        if name in have:
            return name
    return ""


def file_week_review(day=None, *, capture=None, target=None) -> tuple:
    """File the review as ONE line in the owner's own journal, through the
    existing cardless notes route - not a second writer.

    `jarvis_note_capture.capture()` is the same function `POST
    /api/notes/capture` calls, so the review lands exactly where the owner
    already files notes, appends rather than edits (Logseq and Obsidian only
    ever append) and needs no card: `append_obsidian_daily` and
    `append_logseq_journal` are both tier "auto" and `create_joplin_note` is
    "notify" in backend/rebuilt/jarvis-framework.toml. Returns (status, body).
    """
    summary = week_summary(day)
    text = render_week(summary)
    which = target or _capture_target()
    if not which:
        return 503, {"ok": False, "error": WORDS["no_journal"],
                     "summary": summary, "text": text}
    cap = capture
    if cap is None:
        try:
            import jarvis_note_capture
            cap = jarvis_note_capture.capture
        except Exception:
            return 503, {"ok": False, "error": WORDS["no_journal"],
                         "summary": summary, "text": text}
    code, body = cap(which, text, title=WORDS["week_title"])
    out = dict(body or {})
    out["summary"] = summary
    out["text"] = text
    return code, out


# --------------------------------------------------------------------------
#   The weekly review's own job: on because the owner turned it on
# --------------------------------------------------------------------------

def week_job() -> Optional[dict]:
    """The repeating review job as the scheduler holds it, or None."""
    sched = _scheduler()
    if sched is None:
        return None
    try:
        for job in sched.get().listed():
            if job.get("kind") == WEEK_KIND:
                return job
    except Exception:
        return None
    return None


def start_week(rule=None) -> dict:
    """Turn the weekly review ON: one repeating job, at once, with NO card -
    the same plain_repeat class as a repeating reminder. It only exists
    because the owner asked for it."""
    sched = _scheduler()
    if sched is None:
        raise RuntimeError("the scheduler is not available")
    clean_rule = dict(WEEK_RULE) if rule is None else rule
    if not isinstance(clean_rule, dict):
        raise ValueError("a rule is a small object")
    if week_job() is not None:
        raise ValueError("the week in review is already on")
    job = sched.get().add_repeat(WEEK_KIND, clean_rule, text=WORDS["week_title"],
                                 source="app")
    _audit("habits.week_on", {"job": job.get("id")})
    return {"ok": True, "job": job, "said": WORDS["week_on"]}


def stop_week() -> dict:
    """One tap, immediate: delete the review job. Nothing that was already
    filed is touched - those lines are in the owner's own journal now."""
    job = week_job()
    if job is None:
        return {"ok": True, "stopped": False, "said": "The week in review is already off."}
    sched = _scheduler()
    try:
        sched.get().act(str(job.get("id")), "delete")
    except Exception:
        raise RuntimeError("the review job could not be deleted")
    _audit("habits.week_off", {"job": job.get("id")})
    return {"ok": True, "stopped": True, "said": "The week in review is off."}


def on_week_fire(job_id: str) -> None:
    """register_kind's on_fire for WEEK_KIND: file the review.

    Nothing it raises may stop the scheduler's loop, and a journal that is not
    set up is not an error worth a card - the job simply has nowhere to file to
    until the owner sets one up."""
    try:
        file_week_review()
    except Exception:
        pass


#: How the two kinds are registered on the one scheduler (register() below;
#: the tests use the same). plain_repeat=True on both: the owner's own tap
#: sets one up, it reads nothing new and acts on nothing but its own note.
KIND_OPTIONS = dict(has_text=True, repeatable=True, plain_repeat=True,
                    what="set up a habit check-in")
WEEK_OPTIONS = dict(has_text=True, repeatable=True, plain_repeat=True,
                    what="file a week in review")


def register() -> None:
    """Register BOTH kinds on the one scheduler. Called once by install()."""
    sched = _scheduler()
    if sched is None:
        raise RuntimeError("the scheduler is not available")
    sched.register_kind(
        KIND, "habit check-in", "Jarvis: a habit check-in is due.",
        on_fire=on_habit_fire, note=habit_note, **KIND_OPTIONS)
    sched.register_kind(
        WEEK_KIND, "week in review", "Jarvis: the week in review is due.",
        on_fire=on_week_fire, **WEEK_OPTIONS)


# --------------------------------------------------------------------------
#   The routes both apps call
# --------------------------------------------------------------------------

PATH = "/api/habits"
WEEK_PATH = "/api/habits/week"
_TAILS = ("tick", "untick", "stop", "pause", "resume")


def _habit_route(route: str):
    """None, or (habit_id, tail) for PATH/<id> or PATH/<id>/(tick|untick|stop).

    "week" is a reserved word under PATH and no habit id can be it (ids are
    "h" and ten hex characters), so WEEK_PATH can never be read as a habit.
    """
    if not isinstance(route, str) or not route.startswith(PATH + "/"):
        return None
    parts = route[len(PATH) + 1:].split("/")
    if len(parts) == 1 and parts[0] and parts[0] != "week":
        return parts[0], ""
    if len(parts) == 2 and parts[0] and parts[0] != "week" and parts[1] in _TAILS:
        return parts[0], parts[1]
    return None


def _err(exc) -> tuple:
    if isinstance(exc, KeyError):
        return 404, {"ok": False, "error": "no such habit"}
    if isinstance(exc, ValueError):
        return 400, {"ok": False, "error": str(exc)}
    if isinstance(exc, OverflowError):
        return 409, {"ok": False, "error": str(exc)}
    if isinstance(exc, RuntimeError):
        return 503, {"ok": False, "error": str(exc)}
    return 503, {"ok": False, "error": type(exc).__name__}


def _days_from(query: str) -> int:
    """`?days=N` on a read: how far back the ticks go (1 to MAX_DAYS, 30 when
    absent or unreadable). The year grid and month calendar ask for 365."""
    try:
        from urllib.parse import parse_qs
        asked = (parse_qs(query or "").get("days") or [""])[0]
        return max(1, min(int(asked), MAX_DAYS)) if asked else 30
    except Exception:
        return 30


def handle_get(route: str, query: str = "") -> tuple:
    days = _days_from(query)
    if route == PATH:
        return 200, {"ok": True, "habits": list_habits(days),
                     "limits": {"text": MAX_TEXT, "habits": MAX_HABITS,
                                "words": MAX_WORDS, "days": MAX_DAYS},
                     "words": dict(WORDS)}
    if route == WEEK_PATH:
        job = week_job()
        return 200, {"ok": True, "week": week_summary(),
                     "on": job is not None, "job": job, "words": dict(WORDS)}
    hit = _habit_route(route)
    if hit is None or hit[1] != "":
        return 404, {"ok": False, "error": "no such habit"}
    habit = get(hit[0], days)
    if habit is None:
        return 404, {"ok": False, "error": "no such habit"}
    return 200, {"ok": True, "habit": habit, "words": dict(WORDS)}


def handle_post(route: str, body) -> tuple:
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "need a JSON object"}
    try:
        if route == PATH:
            return 200, {"ok": True, "habit": create(body.get("text"), body.get("rule")),
                         "words": dict(WORDS)}
        if route == WEEK_PATH + "/start":
            return 200, {"ok": True, **start_week(body.get("rule"))}
        if route == WEEK_PATH + "/stop":
            return 200, dict(stop_week(), ok=True)
        hit = _habit_route(route)
        if hit is None:
            return 404, {"ok": False, "error": "no such habit"}
        habit_id, tail = hit
        if tail == "tick":
            return 200, dict(tick(habit_id, day=body.get("day"),
                                  words=body.get("words"), source=body.get("source")),
                             habit=get(habit_id))
        if tail == "untick":
            return 200, dict(untick(habit_id, day=body.get("day")), habit=get(habit_id))
        if tail == "stop":
            return 200, {"ok": True, "habit": stop(habit_id)}
        if tail == "pause":
            return 200, {"ok": True, "habit": pause(habit_id, days=body.get("days"),
                                                    until=body.get("until"))}
        if tail == "resume":
            return 200, {"ok": True, "habit": resume(habit_id)}
    except Exception as exc:
        return _err(exc)
    return 404, {"ok": False, "error": "no such habit"}


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET`/`do_POST` so the habits routes are answered
    here, after the server's own origin and token checks. Every other request
    goes straight to the original - the same shape jarvis_goals.install and
    jarvis_local_calendar.install use, and the reason this feature needs no
    patch and no change to jarvis_hud.py.
    """
    global _ARMED
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(post0, "_jarvis_habits", False):
        _ARMED = True
        return "  habits     Habit check-ins (already on)"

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

    def _path(self) -> str:
        from urllib.parse import urlsplit
        return urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")

    def do_GET(self):
        route = _path(self)
        if route != PATH and route != WEEK_PATH and _habit_route(route) is None:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get(route, urlsplit(str(getattr(self, "path", "") or "")).query)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route = _path(self)
        if (route != PATH and not route.startswith(WEEK_PATH + "/")
                and _habit_route(route) is None):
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

    do_GET._jarvis_habits = True
    do_POST._jarvis_habits = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    try:
        register()
    except Exception as exc:
        _ARMED = True
        return f"  habits     NOT ON ({type(exc).__name__}) - habit check-ins are off"
    _ARMED = True
    _start_sweeper()
    try:
        n = len(list_habits())
    except Exception:
        n = 0
    return f"  habits     Habit check-ins: {n} kept (GET/POST /api/habits)"


_ARMED = False

_SWEEPER = None
SWEEP_EVERY_S = 1800


def _start_sweeper() -> None:
    """One slow daemon timer that lifts finished pauses (see `sweep_pauses`)."""
    global _SWEEPER
    if _SWEEPER is not None:
        return

    def loop():
        while True:
            time.sleep(SWEEP_EVERY_S)
            try:
                sweep_pauses()
            except Exception:
                pass

    _SWEEPER = threading.Thread(target=loop, name="habits-pause-sweep", daemon=True)
    _SWEEPER.start()


def _audit(event: str, detail: dict) -> None:
    """Ids and counts only - never a habit's words, never the words on a tick."""
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


def _reset_for_tests() -> None:
    global _ARMED
    _ARMED = False
