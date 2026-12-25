"""jarvis_jobs.py - Long Fuse: work that outlives the conversation.

"Research this and tell me tomorrow." "Watch that repo and say something if
it moves." Those are not tool calls. A tool call starts and finishes inside
one turn, with a human sitting there; a job starts in one conversation,
finishes in another, and usually finishes while nobody is looking. Everything
awkward about this module follows from that one sentence.

NOBODY IS LOOKING, SO APPROVAL CANNOT BE LIVE
The gate asks a human and blocks until they answer. A job cannot do that -
there is no human, and there will not be one for hours. So the permission
question is moved forward in time: when the job is created, the capabilities
it may use are written onto its row and frozen there. Execution may use that
set and may never exceed it. There is no widening path, deliberately; a job
that turns out to need something else queues a one-shot grant and parks,
and if nobody ever answers it parks for ever rather than proceeding.

NOBODY IS LOOKING, SO TAINT CANNOT BE AMBIENT
The gate's taint latch is a timer on a global conversation. A job created on
Tuesday inside a tainted conversation may not run on Wednesday, after the
latch has long expired, and quietly hand personal context to a cloud lane.
So taint is copied onto the row at creation and carried for the job's whole
life. It is one-directional: a caller can add taint, never remove it.

NOBODY IS LOOKING, SO THE RESULT MUST NOT SPEAK
A job that finishes at 03:00 must not say so at 03:00. Results sit on the
row until something collects them (see `collect`). This module has no voice
path and no push path at all, which is the enforcement.

WHO TICKS THE QUEUE, AND WHAT MAY RUN WHILE NOBODY IS THERE (2026-10-15)
`run_due()` is the whole of the work and `tick()` is its one production
caller. `jarvis_initiative.Engine.start()` registers that tick on the
heartbeat the HUD already runs, so the queue rides the ONE heartbeat that
exists; there is no thread, no timer and no `register_kind` in this file.
Until this landed there was NO production caller at all: every suite called
`run_due()` directly, so every check passed while the feature did nothing on
the owner's PC. A test of a function is not a test of its wiring.

The owner's decision of the same day - "FINISH WHAT I ALREADY STARTED" -
decides who may run and who must wait, and the frozen capability set is what
decides it:

  * a job whose every step stays INSIDE the set frozen on its row when it was
    created runs to the end, unattended. That set is the owner's own yes: a
    call to `create()` is an owner-present call, and the caps it writes down
    are what he agreed to. This is what lets a job he started finish;
  * a step that needs anything OUTSIDE that set does not run. It parks the job
    in `waiting_approval` with a one-shot `pending` grant and asks again next
    tick; nothing here ever answers that grant. If nobody ever does, the job
    waits for ever rather than proceeding - rule 4 is absolute;
  * the tick never creates a job, never widens a `caps` set and never decides
    a grant, so nothing NEW begins while he is away. Anything that does need
    a fresh yes waits for him.

PRIORITY REORDERS AND GRANTS NOTHING (2026-11-16)
`priority` is one integer on the row: -1 low, 0 normal (which is what every row
written before this existed became), 2 urgent. It decides only the ORDER of
jobs that are already due - `ORDER BY priority DESC, due` in `run_due()` - and
it must never be read in `_claim`, `ctx.require()`, `_grant_step()` or
`_freeze_caps()`: a job moved to the front is still exactly the job it was,
with the same frozen capabilities, the same taint and the same right to park
and ask. The one writer is `set_priority()`, and its one caller is the owner's
own fixed-grammar sentence in `jarvis_quick.py`. There is no HTTP route and no
model tool that reaches it, because neither a model nor a watched page may
pull the owner's attention.

THE TWO ROUTES, AND WHO ANSWERS A PARKED JOB (2026-10-30)
Until this landed the queue had no way in and no way out: `create()` had no
production caller, and a parked grant had no route that could answer it, so a
job that asked for anything waited for ever. `handle_create()` and
`handle_answer()` are the whole of the HTTP side, and `jobs-routes.patch`
carries the four lines in `jarvis_hud.py` that reach them
(POST /api/jobs and POST /api/jobs/answer).

  * `handle_create()` is an OWNER-PRESENT call, which is exactly the property
    `create()` needs: the capabilities written on the row are the ones the
    request named, and nothing else. It never approves anything, never widens
    a set and never touches the tier table for a pass; a job that needs
    something it was not given parks.
  * `handle_answer()` answers ONE grant for ONE job. It is the owner's own
    answer arriving over HTTP - the card's button, not a policy change. A
    grant is one shot (`_grant_step` spends it), so a yes authorises that one
    use and the next time the handler asks it asks again; a no fails that job
    and leaves NO rule behind, the next job that needs the same action parks
    and asks again. There is deliberately no list form, no "allow all", and no
    route that writes a capability onto a row.

ARCHITECTURE.md section 10, "The background job queue and what ticks it",
says the same in the place a reader looks first.

THE DATABASE IS THE INTERESTING PART
Jobs are rows, so a restart loses nothing. But this database's neighbours -
the approval queue, the memory extractor, the heartbeat - are already
writing to SQLite from several threads in this process, and the obvious
implementation (a connection per thread, each one writing when it likes)
produces `database is locked` under exactly the load a job scheduler
creates. See `_writer_loop` for why one queue and one thread was the answer
instead.
"""

from __future__ import annotations

import json
import os
import queue
import sqlite3
import threading
import time
import uuid
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

try:
    import jarvis_framework as fw
    _CFG_DIR = Path(fw.CONFIG_DIR)
except Exception:                                    # pragma: no cover
    fw = None
    _CFG_DIR = Path(os.path.expanduser("~/.openjarvis"))

DB_PATH = Path(os.environ.get("JARVIS_JOBS_DB", _CFG_DIR / "jobs.db"))

STATES = ("queued", "running", "waiting_approval", "done", "failed", "cancelled")
TERMINAL = ("done", "failed", "cancelled")

#: The three levels a job's priority can have, and the only values that can
#: ever be stored: -1 low, 0 normal (the default every pre-existing row became),
#: 2 urgent. Three, not four, because the owner's words produce exactly these
#: and a level nothing can produce is a level nothing can explain.
PRIORITY_LOW, PRIORITY_NORMAL, PRIORITY_URGENT = -1, 0, 2
PRIORITIES = (PRIORITY_LOW, PRIORITY_NORMAL, PRIORITY_URGENT)


def _cfg(key: str, default):
    try:
        return fw.load_framework().get("jobs", {}).get(key, default)
    except Exception:
        return default


def _audit(event: str, detail: dict) -> None:
    try:
        fw.audit_log(event, detail)
    except Exception:
        pass


class JobsUnavailable(RuntimeError):
    """The job store could not be reached or trusted. Raised rather than
    returned, because every caller of this module is deciding whether work
    happens, and a function that returns None on failure gets its None
    ignored."""


class Cancelled(Exception):
    """Raised inside a handler when the owner cancelled the job."""


class NeedsApproval(Exception):
    """Raised inside a handler when it asked for a capability the frozen set
    does not carry. Not an error: the job parks, it does not fail."""

    def __init__(self, action: str, reason: str = "", denied: bool = False):
        super().__init__(reason or f"needs approval for {action}")
        self.action, self.reason, self.denied = action, reason, denied


# --------------------------------------------------------------------------
#   Storage: one writer, and why
# --------------------------------------------------------------------------

_QUEUE: "queue.Queue" = queue.Queue()
_WRITER: Optional[threading.Thread] = None
_WRITER_READY = threading.Event()
_WRITER_ERROR: Optional[str] = None
_WRITER_LOCK = threading.Lock()
_INIT_LOCK = threading.RLock()
_inited = False


@dataclass
class _Write:
    fn: Callable[[sqlite3.Connection], Any]
    done: threading.Event = field(default_factory=threading.Event)
    result: Any = None
    error: Optional[BaseException] = None


def _busy_timeout() -> float:
    try:
        return max(1.0, float(_cfg("busy_timeout_seconds", 10)))
    except (TypeError, ValueError):
        return 10.0


def _connect_read() -> sqlite3.Connection:
    """A short-lived read connection. Under WAL a reader never blocks a
    writer and never holds a lock a writer has to wait for, so reads are
    allowed to be casual in a way writes are not."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=_busy_timeout(),
                           isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


def _writer_loop() -> None:
    """The only thread that writes to jobs.db.

    WHY NOT A CONNECTION PER THREAD, which is what every SQLite tutorial
    shows and what the rest of this codebase does for its small tables:
    SQLite allows exactly one writer at a time per database. With a
    connection per thread, "one at a time" is enforced by every other thread
    sitting in a busy handler, and when the handler's timeout elapses the
    caller gets `database is locked` - an exception, not a delay. The job
    scheduler is the worst possible shape for that: a tick claims several
    jobs at once, each running job writes progress, the HUD cancels one, the
    memory extractor and the approval queue are writing to neighbouring
    files on the same disk, and WAL's single-writer rule turns all of it into
    a lock convoy. Raising the busy timeout does not fix it; it only decides
    how long you wait before the same exception.

    So the contention is moved somewhere it can be handled honestly: a queue.
    Writers hand over a function and block on an Event; this thread applies
    them one at a time on ONE connection. Serialisation happens in Python,
    where waiting is cheap and ordered, instead of in SQLite's busy handler,
    where waiting is a spin and the loser gets an error. It also means the
    connection never crosses a thread boundary, so sqlite3's
    check_same_thread default stays on rather than being switched off to
    make the tutorial shape work.

    What this does NOT solve is a second PROCESS writing (the HUD proxy and
    OpenJarvis are separate). That is what WAL plus busy_timeout is for, and
    cross-process write volume here is a handful of rows a minute.
    """
    global _WRITER_ERROR
    conn: Optional[sqlite3.Connection] = None
    try:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(DB_PATH), timeout=_busy_timeout(),
                               isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(f"PRAGMA busy_timeout={int(_busy_timeout() * 1000)}")
        # FULL, not NORMAL. NORMAL can lose the last few transactions when
        # the machine loses power, and the whole promise of this module is
        # that a job you scheduled is still there tomorrow. The write volume
        # is a few rows a minute, so the fsync costs nothing that matters.
        conn.execute("PRAGMA synchronous=FULL")
    except Exception as exc:
        _WRITER_ERROR = f"{type(exc).__name__}: {exc}"
        conn = None
    finally:
        _WRITER_READY.set()

    while True:
        item = _QUEUE.get()
        if item is None:                       # shutdown sentinel
            break
        if conn is None:
            item.error = JobsUnavailable(
                f"the jobs database could not be opened ({_WRITER_ERROR})")
            item.done.set()
            continue
        try:
            item.result = item.fn(conn)
        except BaseException as exc:           # noqa: BLE001 - handed to the caller
            item.error = exc
        finally:
            item.done.set()
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass


def _start_writer() -> None:
    global _WRITER
    with _WRITER_LOCK:
        if _WRITER is not None and _WRITER.is_alive():
            return
        _WRITER_READY.clear()
        _WRITER = threading.Thread(target=_writer_loop, daemon=True,
                                   name="jarvis-jobs-writer")
        _WRITER.start()
    _WRITER_READY.wait(timeout=_busy_timeout() + 5.0)


def _write(fn: Callable[[sqlite3.Connection], Any],
           timeout: Optional[float] = None) -> Any:
    """Apply `fn` on the writer thread and return what it returned.

    Blocks. A timeout raises rather than returning, because a caller that
    thinks it wrote a job row and did not would schedule work that never
    runs and report success to the owner.
    """
    _start_writer()
    if _WRITER_ERROR:
        raise JobsUnavailable(_WRITER_ERROR)
    if timeout is None:
        try:
            timeout = float(_cfg("write_timeout_seconds", 15))
        except (TypeError, ValueError):
            timeout = 15.0
    item = _Write(fn=fn)
    _QUEUE.put(item)
    if not item.done.wait(timeout):
        raise JobsUnavailable("the jobs writer did not answer within "
                              f"{timeout}s; the job was NOT recorded")
    if item.error is not None:
        raise item.error
    return item.result


def _read(sql: str, params: tuple = ()) -> list:
    _init()
    with closing(_connect_read()) as c:
        return c.execute(sql, params).fetchall()


_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id         TEXT PRIMARY KEY,
    handler    TEXT NOT NULL,
    params     TEXT NOT NULL,          -- JSON object, never code
    label      TEXT NOT NULL,
    caps       TEXT NOT NULL,          -- JSON list, frozen at creation
    tainted    INTEGER NOT NULL,       -- copied from the gate at creation
    state      TEXT NOT NULL,
    progress   REAL NOT NULL DEFAULT 0,
    note       TEXT,
    due        REAL NOT NULL,
    created    REAL NOT NULL,
    started    REAL,
    finished   REAL,
    heartbeat  REAL,
    attempts   INTEGER NOT NULL DEFAULT 0,
    cancel     INTEGER NOT NULL DEFAULT 0,
    priority   INTEGER NOT NULL DEFAULT 0,  -- -1 low, 0 normal, 2 urgent
    result     TEXT,
    error      TEXT,
    delivered  REAL                    -- NULL until collect() takes it
);
CREATE INDEX IF NOT EXISTS ix_jobs_due ON jobs(state, due);
CREATE INDEX IF NOT EXISTS ix_jobs_undelivered ON jobs(delivered, finished);

CREATE TABLE IF NOT EXISTS job_grants (
    id      TEXT PRIMARY KEY,
    job_id  TEXT NOT NULL,
    action  TEXT NOT NULL,
    state   TEXT NOT NULL,             -- pending|granted|denied
    created REAL NOT NULL,
    decided REAL,
    decided_by TEXT,
    used    REAL                       -- a grant is one shot; this spends it
);
CREATE INDEX IF NOT EXISTS ix_grants ON job_grants(job_id, action, state);
"""

#: Columns added after the first release, in the same idempotent shape the
#: rest of this backend uses for an in-place schema change (`jarvis_goals.py`
#: and `jarvis_chat_log.py` read `PRAGMA table_info` and add only what is
#: missing): `CREATE TABLE IF NOT EXISTS` never alters a table that already
#: exists, and the owner's jobs.db was made by a build that had no `priority`.
#: This file had no ALTER before this one, so there is exactly one place here
#: where a column can be added, and a fresh install needs no ALTER at all.
_ADDED_COLUMNS = (
    ("priority", "INTEGER NOT NULL DEFAULT 0"),
    # Which app the owner asked from (2026-12-12): "phone", "desktop" or
    # NULL (an older row, a script, a tick). See `surface_of`.
    ("surface", "TEXT"),
)


def surface_of(value=None) -> Optional[str]:
    """"phone" or "desktop" for the app a job was asked from, else None.

    THE OWNER'S ASK (2026-12-12): they mainly use the Android app and want
    Atlas to know which device a message came from where it matters. A job's
    finish notice is one such place: it goes to the app that asked, so a job
    started on the phone does not also pop up on the PC, and the other way
    round. `value` is what a caller passed; with none, the request's own
    `X-Jarvis-Surface` (`jarvis_surface.current()`) is read. Anything else -
    no header, a tick, a script, a module that will not load - is None, which
    is the old behaviour: both apps are told. This chooses who is TOLD and
    nothing else; it is never read by permission, taint, caps or state.
    """
    try:
        if value is None:
            import jarvis_surface
            value = jarvis_surface.current()
        text = str(value).strip().lower()
    except Exception:
        return None
    return text if text in ("phone", "desktop") else None


def _add_missing_columns(c: sqlite3.Connection) -> None:
    """Add the columns `_ADDED_COLUMNS` names that this database lacks."""
    have = {row[1] for row in c.execute("PRAGMA table_info(jobs)").fetchall()}
    for name, decl in _ADDED_COLUMNS:
        if name in have:
            continue
        try:
            # The name and declaration are this file's own constants, never
            # anything off a request, which is why the interpolated SQL is safe.
            c.execute(f"ALTER TABLE jobs ADD COLUMN {name} {decl}")
        except sqlite3.OperationalError as exc:
            # NARROW ON PURPOSE: a second PROCESS (the HUD proxy and
            # OpenJarvis are separate) can win this same ALTER between the
            # PRAGMA read and the write, and the loser's "duplicate column
            # name" means the column is there - what was wanted. Everything
            # else (`database is locked`, `no such table`) is a real problem
            # and still raises; `jarvis_auto_learn._add_note_column` measured
            # the same race on its own table and swallows only this sentence.
            if "duplicate column name" not in str(exc).lower():
                raise


def _open(c: sqlite3.Connection) -> None:
    """The schema for a new database, then the columns an older one lacks."""
    c.executescript(_SCHEMA)
    _add_missing_columns(c)


def _init() -> None:
    global _inited
    with _INIT_LOCK:
        if _inited:
            return
        _write(_open)
        _write(_reclaim)
        _inited = True
        # WHAT A RESTART STILL OWES (2026-11-04, the restart card loss). The
        # rows survive a restart; the EVENTS that announced them do not, so a
        # parked card nobody answered came back silent and a completion nobody
        # was told about was simply gone. `_resume_owed()` re-announces both,
        # once per process, from the durable outbox. Wrapped because a job
        # queue must open even when the notification half cannot: this is how
        # the owner is told, never what does the work.
        try:
            _resume_owed()
        except Exception as exc:                        # noqa: BLE001
            _audit("jobs.resume_failed", {"error": type(exc).__name__})


#: Put in front of the name of a job that was cut off and started again.
RESTARTED_PREFIX = "Restarted after a shutdown: "


def _reclaim(c: sqlite3.Connection) -> dict:
    """A process that died mid-run leaves a row saying `running` with nobody
    running it, exactly as jarvis_gate.py's approvals table ends up with a
    `pending` row nobody is waiting on. Same treatment: anything whose
    heartbeat is older than it could plausibly be while alive did not
    survive, and is taken back on the next init.

    Taken back to `queued`, not to `failed`, because most job bodies are a
    search or a fetch and re-running one costs a request. The attempt counter
    is what stops that being a loop: a job that has died `max_attempts` times
    is failing in a way a retry will not fix, so it is failed with that said
    out loud. HANDLERS MUST THEREFORE BE IDEMPOTENT UP TO THEIR FIRST
    SIDE EFFECT - a job that half-sent something before the crash will start
    again from the top.
    """
    now = time.time()
    stale = now - _stale_seconds()
    tries = _max_attempts()
    # A ROW THAT NEVER BEAT (2026-12-13, the owner's PC): a row can say
    # `running` with no heartbeat at all - one written by a test on November 16
    # sat in the floating "Atlas is working" box for four weeks, because
    # `heartbeat < ?` is never true of NULL and so no branch below ever took
    # it. Its age is its last sign of life, else its start, else its creation.
    age = "COALESCE(heartbeat, started, created)"
    # A job cancelled while it was running, whose runner then died, is
    # cancelled - not requeued. The owner already said no.
    c.execute("UPDATE jobs SET state='cancelled', finished=? "
              f"WHERE state='running' AND cancel=1 AND {age} < ?", (now, stale))
    # A row that says `running` but never started and never beat was never run
    # by anybody. It is failed with that said, not requeued: requeuing would
    # name it "restarted" (it never started) and could raise a card for a job
    # nobody has thought about in weeks.
    never = c.execute(
        "UPDATE jobs SET state='failed', finished=?, error=? "
        "WHERE state='running' AND cancel=0 AND heartbeat IS NULL "
        f"AND started IS NULL AND {age} < ?",
        (now, "it was marked as running but never started, so it was cleared",
         stale)).rowcount
    dead = never + c.execute(
        "UPDATE jobs SET state='failed', finished=?, error=? "
        f"WHERE state='running' AND cancel=0 AND {age} < ? AND attempts >= ?",
        (now, f"the process running this died {tries} times without finishing",
         stale, tries)).rowcount
    # SAID, NOT SILENT (the owner's choice, 2026-12-04): the job's name says it
    # was restarted. The name, because both apps already show it.
    back = c.execute(
        "UPDATE jobs SET state='queued', started=NULL, heartbeat=NULL, due=?, "
        "label=CASE WHEN label LIKE ? THEN label ELSE ? || label END "
        f"WHERE state='running' AND cancel=0 AND {age} < ?",
        (now, RESTARTED_PREFIX + "%", RESTARTED_PREFIX, stale)).rowcount
    if dead or back:
        _audit("jobs.reclaimed", {"requeued": back, "failed": dead})
    return {"requeued": back, "failed": dead}


#: How many jobs THIS process is running right now. A tick takes back stale
#: `running` rows only while it is zero, so a long job with no progress report
#: is never taken from under the thread that is running it.
_RUNNING_HERE = 0
_RUNNING_LOCK = threading.Lock()


def register_shipped_bodies() -> None:
    """Register every job body this repository ships. Registering starts nothing.

    A job row holds only a NAME, so a process that ticks the queue before the
    names are registered fails the job for good. Both tickers call this first:
    the heartbeat (`jarvis_initiative.jobs_tick`) and `--tick` below. A module
    that is not there is skipped.
    """
    for name in ("jarvis_watch", "jarvis_overnight"):
        try:
            __import__(name).register_job()
        except Exception as exc:                        # noqa: BLE001
            _audit("jobs.register_failed", {"module": name,
                                            "error": type(exc).__name__})


def _stale_seconds() -> float:
    try:
        return max(30.0, float(_cfg("stale_running_seconds", 900)))
    except (TypeError, ValueError):
        return 900.0


def _max_attempts() -> int:
    try:
        return max(1, int(_cfg("max_attempts", 3)))
    except (TypeError, ValueError):
        return 3


def shutdown(timeout: float = 5.0) -> None:
    """Stop the writer thread. For a clean process exit and for tests, which
    need to point DB_PATH somewhere else between cases.

    `_RESUMED` is cleared here too, and that is what makes the suites' restart
    tests honest: `shutdown()` is already the module's documented "this process
    is over" hook (it resets `_inited`), so the next `_init()` behaves exactly
    like a fresh process starting - including re-announcing what is owed.
    """
    global _WRITER, _inited, _WRITER_ERROR, _RESUMED
    with _WRITER_LOCK:
        t, _WRITER = _WRITER, None
    if t is not None and t.is_alive():
        _QUEUE.put(None)
        t.join(timeout)
    with _INIT_LOCK:
        _inited = False
    with _RESUME_LOCK:
        _RESUMED = False
    _WRITER_ERROR = None
    _WRITER_READY.clear()


# --------------------------------------------------------------------------
#   Handlers: registered callables, never stored code
# --------------------------------------------------------------------------
# A job row holds a NAME and a JSON params dict. It does not hold a pickle,
# a marshalled function, a source string for eval, or a module path to
# import. Those are all the same design and it is the wrong one here: the
# jobs table would become an arbitrary-code-execution channel, so anything
# that can write a row - a bug, an injected tool call, a synced file, a
# restored backup from before a fix - gets to run code as this process. It
# would also make the frozen capability set meaningless, because the code
# deciding what to do would be the part that was not frozen. A module path
# is no better: "import whatever the row says" is eval with extra steps, and
# a row naming a module that exists for other reasons executes it at import
# time before anyone checks anything.
#
# Registration by name means the set of things a job can possibly do is
# fixed when this process starts, by code that shipped in this repo. An
# unknown name is a failed job with the name printed, never a lookup.

_HANDLERS: dict[str, Callable] = {}
_HANDLER_LOCK = threading.Lock()


_READONLY_HANDLERS: set = set()


def register(name: str, fn: Callable, *, readonly: bool = False) -> Callable:
    """Make `fn` runnable as a job body under `name`.

    The handler is called as fn(ctx, params): `ctx` is the JobContext below,
    `params` is the JSON dict from the row. Whatever it returns is stored as
    the result and must be JSON-serialisable; raising Cancelled or
    NeedsApproval is normal control flow, any other exception fails the job.
    """
    name = (name or "").strip()
    if not name:
        raise ValueError("a handler needs a name")
    if not callable(fn):
        raise TypeError(f"handler {name!r} is not callable")
    with _HANDLER_LOCK:
        _HANDLERS[name] = fn
    with _HANDLER_LOCK:
        if readonly:
            _READONLY_HANDLERS.add(name)
        else:
            _READONLY_HANDLERS.discard(name)
    return fn


def handlers() -> list[str]:
    with _HANDLER_LOCK:
        return sorted(_HANDLERS)


# --------------------------------------------------------------------------
#   The event stream
# --------------------------------------------------------------------------

_LAST_EMIT: dict[str, float] = {}
_EMIT_LOCK = threading.Lock()


def _emit(row: dict, note: str = "", force: bool = True) -> None:
    """Publish a `job` event. Every client already subscribes to the bus, so
    this is how progress reaches the HUD, the desktop shell and the phone
    without any of them polling the jobs table.

    Swallowing failures is right here and only here: the bus is a view of the
    truth, not the truth, and a job must not fail because a notification
    could not be published. Nothing about permission, taint or state is
    decided in this function.
    """
    jid = row.get("id", "")
    if not force:
        try:
            gap = float(_cfg("progress_event_seconds", 1.0))
        except (TypeError, ValueError):
            gap = 1.0
        with _EMIT_LOCK:
            if time.time() - _LAST_EMIT.get(jid, 0.0) < gap:
                return
            _LAST_EMIT[jid] = time.time()
    else:
        with _EMIT_LOCK:
            _LAST_EMIT[jid] = time.time()
    try:
        import jarvis_events
        jarvis_events.BUS.publish("job", {
            "id": jid,
            "state": row.get("state"),
            "progress": round(float(row.get("progress") or 0.0), 3),
            "label": (row.get("label") or "")[:80],
            "note": (note or row.get("note") or "")[:120],
            "tainted": bool(row.get("tainted")),
            # "phone"/"desktop" when the owner asked from one app, else "".
            # Each app tells the owner only about its own jobs and about
            # unmarked ones (surface_of).
            "surface": surface_of(row.get("surface") or "") or "",
        })
    except Exception:
        pass


# --------------------------------------------------------------------------
#   The outbox: what is owed to the owner, written down BEFORE it is said
# --------------------------------------------------------------------------
# The defect this half closes is in jarvis_outbox.py's own docstring, and it is
# short: an event is a moment, a row is a record. A backend that restarts
# between "this job needs your yes" and "you answered it" used to lose the
# question silently - the row was still `waiting_approval`, and nothing ever
# said so again. Now every parked question and every completion is written to a
# durable outbox with a deterministic `(kind, key)` BEFORE the event is
# published, and `_resume_owed()` re-announces whatever is still owed when the
# process starts.
#
# THE ONE THING THIS DOES NOT DO, BY DESIGN: it does not answer, approve, widen
# or retry anything. Rehydration re-ANNOUNCES a question; the question is still
# answered by `decide_grant()` and by nothing else. Rule 4 is untouched.

_RESUME_LOCK = threading.Lock()
_RESUMED = False


def _outbox():
    """The durable outbox, or None when the module is not shipped.

    Bound to THIS database's folder on every call, because `DB_PATH` is a module
    global the suites move between cases and `shutdown()` re-opens the module.
    """
    try:
        import jarvis_outbox as ob
    except Exception:                                   # noqa: BLE001
        return None
    try:
        ob.bind(Path(DB_PATH).parent / "outbox.json")
    except Exception:                                   # noqa: BLE001
        pass
    return ob


def card_key(job_id: str, action: str) -> str:
    """The deterministic `(kind, key)` for one parked question.

    Deterministic because it IS the dedupe: the same job asking for the same
    action a hundred ticks apart is one card, and the entry is settled by
    `decide_grant()` (the one funnel every answer goes through) or `cancel()` rather than by being announced.
    """
    return f"job:{job_id}:grant:{str(action or '')[:60]}"


def done_key(job_id: str, state: str) -> str:
    return f"job:{job_id}:{str(state or 'done')[:20]}"


def _row_payload(row: dict, note: str = "") -> dict:
    """The smallest copy of a row a re-announcement needs.

    NOT the params and NOT the result: those are the owner's own material, and
    the same rule `_emit` follows applies to anything this module writes down -
    an event carries a label and a state, never the words of the work.
    """
    return {"row": {"id": row.get("id"), "state": row.get("state"),
                    "progress": row.get("progress"),
                    "label": (row.get("label") or "")[:80],
                    "tainted": bool(row.get("tainted")),
                    "surface": surface_of(row.get("surface") or "") or ""},
            "note": str(note or "")[:120]}


def _emit_entry(entry: dict):
    """The outbox's sender for both job kinds: publish one `job` event.

    Returns False for a CARD, which is how a card stays owed: being announced is
    not being answered. A completion notice returns True and is settled, because
    once it has been published there is nothing left to do with it.
    """
    if not isinstance(entry, dict):
        return True
    payload = entry.get("payload")
    row = (payload or {}).get("row") if isinstance(payload, dict) else None
    if not isinstance(row, dict) or not row.get("id"):
        return True
    _emit(row, note=str((payload or {}).get("note") or "")[:120])
    return False if entry.get("kind") == "job_card" else True


def _resume_owed() -> dict:
    """Re-hydrate into the active queue what a restart still owes. Once.

    Both halves are needed, and for different reasons:

      1. every parked job with a pending grant has its `job_card` entry put
         back. The ROW is the authority on whether a question is still open, so
         this also covers a card parked by a build that had no outbox at all;
      2. every pending entry - a card just put back, or a notice written a
         moment before a crash - is announced ONCE through `rehydrate()`.

    It re-announces; it never answers. Nothing here can approve a grant.
    """
    global _RESUMED
    with _RESUME_LOCK:
        if _RESUMED:
            return {"announced": [], "cards": 0}
        _RESUMED = True
    ob = _outbox()
    if ob is None:
        return {"announced": [], "cards": 0}

    def _go(c: sqlite3.Connection):
        out = []
        for j in c.execute("SELECT * FROM jobs WHERE state='waiting_approval' "
                           "AND cancel=0").fetchall():
            acts = [g["action"] for g in c.execute(
                "SELECT action FROM job_grants WHERE job_id=? AND state='pending' "
                "AND used IS NULL", (j["id"],)).fetchall()]
            if acts:
                out.append((dict(j), acts))
        return out

    cards = 0
    for raw, actions in _write(_go):
        row = _row(raw)
        for action in actions:
            payload = _row_payload(row, f"needs {action}")
            st = ob.enqueue("job_card", card_key(row["id"], action), payload)
            if st.get("state") == "pending":
                cards += 1
    announced = ob.rehydrate(_emit_entry, kinds=("job_card", "job_done"))
    if cards or announced:
        _audit("jobs.resumed", {"cards": cards, "announced": len(announced)})
    return {"announced": announced, "cards": cards}


def outbox_status() -> dict:
    """What is still owed, for `status()` and the boot banner."""
    ob = _outbox()
    if ob is None:
        return {"available": False}
    try:
        got = ob.status()
    except Exception as exc:                            # noqa: BLE001
        return {"available": False, "why": type(exc).__name__}
    got["available"] = True
    return got


# --------------------------------------------------------------------------
#   Rows
# --------------------------------------------------------------------------

def _loads(raw, default):
    try:
        return json.loads(raw) if raw else default
    except Exception:
        return default


def _row(r) -> dict:
    d = dict(r)
    d["params"] = _loads(d.get("params"), {})
    d["caps"] = _loads(d.get("caps"), [])
    d["result"] = _loads(d.get("result"), None)
    d["tainted"] = bool(d.get("tainted"))
    d["cancel"] = bool(d.get("cancel"))
    return d


def _fetch(c: sqlite3.Connection, job_id: str) -> Optional[dict]:
    r = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    return _row(r) if r else None


# --------------------------------------------------------------------------
#   Creating a job: the moment the capability set is frozen
# --------------------------------------------------------------------------

def _when_to_epoch(when: Any) -> float:
    """None or nothing means now. Accepts an epoch number, a datetime, or an
    ISO-8601 string, because the three callers that exist write it three
    different ways."""
    if when is None:
        return time.time()
    if isinstance(when, (int, float)):
        # A small number is a delay in seconds, not an epoch in 1970.
        return time.time() + float(when) if when < 10_000_000 else float(when)
    try:
        import datetime as _dt
        if isinstance(when, _dt.datetime):
            return when.timestamp()
        if isinstance(when, str):
            return _dt.datetime.fromisoformat(when.strip()).timestamp()
    except Exception as exc:
        raise ValueError(f"cannot read a time out of {when!r}: {exc}") from exc
    raise ValueError(f"cannot read a time out of {when!r}")


def _tier_of(action: str) -> str:
    """The framework's tier for an action. A policy that cannot be read is an
    exception, not a default: a capability set frozen against an unknown
    policy is a promise nobody checked."""
    if fw is None:
        raise JobsUnavailable("jarvis_framework is not importable, so the "
                              "autonomy policy cannot be checked")
    try:
        return fw.action_tier(action)
    except Exception as exc:
        raise JobsUnavailable(
            f"the autonomy policy could not be read ({exc}), so no capability "
            f"set can be frozen against it") from exc


def _freeze_caps(caps) -> list[str]:
    """Normalise the requested capabilities, and refuse to freeze one the
    framework says is `never`.

    A `never` action is not refusable later by this module in any useful way:
    the whole point of the frozen set is that execution trusts it, so a
    forbidden action must not be inside it in the first place. Catching it
    here also means the refusal lands on the person scheduling the job, while
    they are still present to hear it.
    """
    if isinstance(caps, str):
        caps = [caps]
    out = sorted({str(c).strip() for c in (caps or []) if str(c).strip()})
    forbidden = [c for c in out if _tier_of(c) == "never"]
    if forbidden:
        raise ValueError(
            "these actions are set to 'never' in jarvis-framework.toml and "
            f"cannot be frozen onto a job: {', '.join(forbidden)}")
    return out


def _looks_like_path(value) -> str:
    """A value that is plainly a PC path (drive letter, UNC, or leading slash)."""
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if len(text) < 3 or chr(0) in text:
        return ""
    if text[1:2] == ":" and text[2:3] in (chr(92), chr(47)):
        return text
    if text[:2] == chr(92) * 2 or text[:1] == chr(47):
        return text
    return ""


_PROTECTION_PATH_KEYS = frozenset({
    "path", "paths", "file", "files", "folder", "folders", "dir", "directory",
    "source", "target", "destination", "dest", "output", "input", "zip_path",
    "export_path", "vault", "attachment", "attachments",
})


def _params_paths(node, out: list, depth: int = 0) -> None:
    """Every PC path anywhere in a job's params (keys and values), bounded."""
    if depth > 8:
        return
    if isinstance(node, dict):
        for key, value in node.items():
            if str(key).lower() in _PROTECTION_PATH_KEYS:
                got = _looks_like_path(value)
                if got:
                    out.append(got)
            _params_paths(value, out, depth + 1)
    elif isinstance(node, (list, tuple)):
        for value in node[:64]:
            _params_paths(value, out, depth + 1)


def _protection_params_refusal(params: dict, *, write: bool) -> str:
    """The plain sentence refusing a job's params, or "" when allowed.

    A background tick is the same actor as a chat tool: it must not read a
    blocked path, and must not write a read-only one (Gemini Q2 #6). Every PC
    path in the params is checked with the WRITE question when the handler is
    not registered read-only (it may write anything it was given), and with
    the READ question when it is. Applying it at CREATE means the job never
    exists; `_plan_handler` asks again per step, where each step's own
    `readonly` flag decides the question.
    """
    try:
        import jarvis_protection as P
    except Exception:                                       # noqa: BLE001
        return ""
    paths: list = []
    _params_paths(params or {}, paths)
    for text in paths:
        said = P.path_refusal(text, write=write)
        if said:
            return said
    return ""


def create(handler: str, params: Optional[dict] = None, label: str = "",
           caps=(), when: Any = None, tainted: Optional[bool] = None,
           surface: Optional[str] = None) -> str:
    """Schedule a job and return its id.

    `caps` is the complete set of actions this job may ever take. It is
    written onto the row now and read back at execution; nothing widens it.
    `when` is None for "as soon as a tick comes round", a delay in seconds, an
    epoch, a datetime or an ISO string.

    `tainted` may force taint ON. It cannot force it off: the gate is asked
    as well, and the two are OR-ed. A caller who could untaint a job by
    passing a flag would be a laundering path, which is the exact thing the
    persisted taint exists to close.

    `surface` is the app the owner asked from ("phone"/"desktop"); with none,
    the request's own header is read (`surface_of`). It decides only which
    app is told when the job ends.
    """
    _init()
    handler = (handler or "").strip()
    if not handler:
        raise ValueError("a job needs a handler name")
    params = params or {}
    if not isinstance(params, dict):
        raise TypeError("job params must be a dict, so they can be JSON")
    try:
        blob = json.dumps(params)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"job params must be JSON-serialisable: {exc}") from exc

    # "Protected from Jarvis" (2026-10-31): a job whose params name a blocked
    # path (or a read-only path, when its handler may write) is refused HERE,
    # plainly and before it exists, so no background tick can be the bypass.
    if handler != PLAN_HANDLER:
        _said = _protection_params_refusal(
            params, write=handler not in _READONLY_HANDLERS)
        if _said:
            raise ValueError(_said)

    frozen = _freeze_caps(caps)

    # The gate is imported lazily: it opens its own database on first use and
    # this module is imported by things (the HUD's status page) that never
    # schedule anything.
    latched = False
    try:
        import jarvis_gate
        latched = bool(jarvis_gate.taint_active())
    except Exception:
        # taint_active() already answers True when it cannot tell. Reaching
        # here means the import itself failed, and "is this private?" with no
        # way to check has exactly one safe answer.
        latched = True
    is_tainted = bool(latched or bool(tainted))

    jid = uuid.uuid4().hex[:12]
    now = time.time()
    due = _when_to_epoch(when)
    row = {"id": jid, "handler": handler, "params": blob,
           "label": (label or handler)[:200], "caps": json.dumps(frozen),
           "tainted": 1 if is_tainted else 0, "state": "queued",
           "due": due, "created": now, "surface": surface_of(surface)}

    def _insert(c: sqlite3.Connection):
        c.execute(
            "INSERT INTO jobs (id,handler,params,label,caps,tainted,state,"
            " progress,due,created,surface) VALUES (?,?,?,?,?,?,?,0,?,?,?)",
            (row["id"], row["handler"], row["params"], row["label"],
             row["caps"], row["tainted"], row["state"], row["due"],
             row["created"], row["surface"]))
    _write(_insert)

    # The label is the owner's own words and the params can carry a path or a
    # search term, so neither goes to the audit log; the shape does.
    _audit("jobs.created", {"id": jid, "handler": handler, "caps": frozen,
                            "tainted": is_tainted, "due": due,
                            "param_keys": sorted(params.keys())[:12]})
    _emit({"id": jid, "state": "queued", "progress": 0.0,
           "label": row["label"], "tainted": is_tainted,
           "surface": row["surface"]}, note="scheduled")
    return jid




# --------------------------------------------------------------------------
#   Wave D-2.1 (2026-10-22): a plan of steps, and what happens when one of
#   them parks on an approval card
# --------------------------------------------------------------------------
#
# A plan is a job whose params hold STEPS instead of one handler call. Each
# step has its own handler, params, `readonly` flag and `depends_on` indexes.
# When a step asks for a capability the frozen set does not carry, its
# NeedsApproval parks the job as before - but the other steps that are
# read-only and do NOT depend on it run first, in this same tick, and the
# ones that depend on it (or that change something and come after it) are
# marked `queued_behind_approval`. A continuing step can NEVER approve,
# deny or mutate the waiting card: this module has no approval API at all,
# and the runner below does not call the grant table.
#
# The exact vocabulary piece D-1 uses for "the owner must look at it" is
# reused, not redefined: `review_status = "ready_for_review"`.

PLAN_HANDLER = "duet_plan_steps"
MAX_PLAN_STEPS = 24


def _plan_step(i: int, step: dict) -> dict:
    if not isinstance(step, dict):
        raise TypeError(f"plan step {i} must be a dict")
    handler = str(step.get("handler") or "").strip()
    if not handler:
        raise ValueError(f"plan step {i} needs a handler name")
    if handler not in _HANDLERS:
        raise ValueError(f"plan step {i} names no registered handler: {handler!r} "
                         f"(known: {', '.join(handlers()) or 'none'})")
    params = step.get("params") or {}
    if not isinstance(params, dict):
        raise TypeError(f"plan step {i} params must be a dict")
    try:
        json.dumps(params)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"plan step {i} params must be JSON-serialisable: {exc}") from exc
    deps = step.get("depends_on") or []
    if not isinstance(deps, (list, tuple)):
        raise TypeError(f"plan step {i} depends_on must be a list of earlier step numbers")
    clean_deps = []
    for d in deps:
        if not isinstance(d, int) or isinstance(d, bool) or not 0 <= d < i:
            raise ValueError(f"plan step {i} depends_on must name EARLIER steps only "
                             f"(0..{i - 1}); got {d!r}")
        clean_deps.append(d)
    if step.get("readonly") is True and handler not in _READONLY_HANDLERS:
        raise ValueError(f"plan step {i} declares readonly but its handler "
                         f"{handler!r} has not been registered as read-only "
                         f"(register(..., readonly=True)); declaring a mutating "
                         f"handler read-only cannot make it safe")
    _said = _protection_params_refusal(
        params, write=step.get("readonly") is not True)
    if _said:
        raise ValueError(f"plan step {i}: {_said}")
    return {"name": str(step.get("name") or handler)[:80], "handler": handler,
            "params": dict(params), "readonly": bool(step.get("readonly") is True),
            "depends_on": clean_deps, "status": "pending", "card_id": "",
            "pending_action": "", "result": None, "error": ""}


def create_plan(steps, label: str = "", caps=(), when: Any = None,
                tainted: Optional[bool] = None) -> str:
    """Schedule a plan of steps and return its job id.

    `steps` is a list of dicts: {"handler", "params", "readonly",
    "depends_on"} (see `_plan_step`). Read-only steps with no dependency may
    run while another step waits for a human; everything else queues behind
    that card. The frozen `caps` are the job's ceiling exactly as for
    `create()`, and a step's handler's `ctx.require()` is what parks it.
    """
    steps = list(steps or [])
    if not steps:
        raise ValueError("a plan needs at least one step")
    if len(steps) > MAX_PLAN_STEPS:
        raise ValueError(f"a plan may hold at most {MAX_PLAN_STEPS} steps")
    clean = [_plan_step(i, s) for i, s in enumerate(steps)]
    return create(PLAN_HANDLER, {"steps": clean}, label=label or "a background plan",
                  caps=caps, when=when, tainted=tainted)


def _save_plan_steps(job_id: str, params: dict) -> None:
    """Persist the step statuses so the next tick resumes where this one left
    off. Only the params column changes; the frozen caps do not."""
    blob = json.dumps(params)

    def _go(c: sqlite3.Connection):
        c.execute("UPDATE jobs SET params=? WHERE id=? AND cancel=0", (blob, job_id))
    _write(_go)


def _plan_handler(ctx: "JobContext", params: dict) -> dict:
    """Run the steps this tick may run, then park on any waiting card.

    The loop is deliberately one pass in step order, so the owner's plan runs
    in the order it was written: a step runs when its dependencies are done;
    a read-only step with no dependency keeps running while an earlier step
    waits; a dependent or mutating step after the waiting one is marked
    `queued_behind_approval` and runs on a later tick, after the card is
    answered. Stopping (cancel) halts at the next step boundary - the statuses
    already done are saved first.
    """
    steps = params.get("steps") or []
    if not steps:
        raise ValueError("this plan job has no steps")
    waiting = None
    try:
        for i, st in enumerate(steps):
            ctx.checkpoint()          # Stop/Cancel: halt at a step boundary
            if st.get("status") in ("done", "skipped"):
                continue
            deps = st.get("depends_on") or []
            dep_states = [steps[d].get("status") for d in deps]
            if any(s == "waiting_approval" for s in dep_states) or (
                    waiting is not None and st.get("readonly") is not True):
                st["status"] = "queued_behind_approval"
                continue
            if any(s != "done" for s in dep_states):
                continue              # an earlier dependency has not finished yet
            with _HANDLER_LOCK:
                fn = _HANDLERS.get(st.get("handler") or "")
            if fn is None:            # the row outlived its registration
                raise ValueError(f"no handler named {st.get('handler')!r} is registered")
            # "Protected from Jarvis", asked AGAIN where the step actually
            # touches the disk: a step decided read-only asks the READ
            # question, every other step asks the WRITE one.
            _said = _protection_params_refusal(
                dict(st.get("params") or {}), write=st.get("readonly") is not True)
            if _said:
                st["status"] = "failed"
                st["error"] = _said
                _save_plan_steps(ctx.job_id, params)
                raise ValueError(_said)
            try:
                result = fn(ctx, dict(st.get("params") or {}))
            except NeedsApproval as need:
                if need.denied:
                    st["status"] = "failed"
                    st["error"] = str(need.reason or need)
                    _save_plan_steps(ctx.job_id, params)
                    raise
                if waiting is not None:
                    # PA-9: this plan already has ONE card waiting for the
                    # owner. A later (read-only) step must not raise a second
                    # grant/card for the same turn; it queues behind the one
                    # card and asks on a later tick, after that card is
                    # answered.
                    ctx._plan_waiting = True
                    st["status"] = "queued_behind_approval"
                    st["pending_action"] = str(need.action)
                    _save_plan_steps(ctx.job_id, params)
                    continue
                st["status"] = "waiting_approval"
                st["pending_action"] = str(need.action)
                st["card_id"] = str(getattr(need, "card_id", "") or need.action)
                waiting = need
                # A second step that asks while this card is open must not
                # create a second pending grant (PA-9); require() sees this.
                ctx._plan_waiting = True
                continue
            st["status"] = "done"
            try:
                st["result"] = result if json.dumps(result) else None
            except (TypeError, ValueError):
                st["result"] = {"unserialisable": type(result).__name__}
        _save_plan_steps(ctx.job_id, params)
    except Cancelled:
        _save_plan_steps(ctx.job_id, params)
        raise
    if waiting is not None:
        raise waiting                # parks the job exactly as a single step would
    done = sum(1 for s in steps if s.get("status") in ("done", "skipped"))
    return {"plan": True, "steps": steps, "steps_done": done,
            "steps_total": len(steps),
            # Piece D-1.4's vocabulary, reused: the owner's explicit action is
            # what marks a tracked job reviewed/completed - nothing here does.
            "review_status": "ready_for_review",
            "review_line": "The plan finished. Only you can mark it reviewed."}


register(PLAN_HANDLER, _plan_handler)

# --------------------------------------------------------------------------
#   The context a handler is given
# --------------------------------------------------------------------------

class JobContext:
    """What a job body is allowed to know and do.

    Handlers get one of these instead of module-level access, so the frozen
    capability set, the taint flag and the cancel check are all in front of
    them rather than somewhere they have to remember to look.
    """

    def __init__(self, row: dict):
        self.job_id: str = row["id"]
        self.label: str = row.get("label") or ""
        self.params: dict = row.get("params") or {}
        self.handler: str = row.get("handler") or ""
        # A frozenset, not a list, and not a reference to anything mutable on
        # the row. A handler that appends to its own capabilities should have
        # nothing to append to.
        self._caps: frozenset = frozenset(row.get("caps") or [])
        self.tainted: bool = bool(row.get("tainted"))
        self.attempts: int = int(row.get("attempts") or 0)
        self._progress: float = float(row.get("progress") or 0.0)
        # PA-9: set by _plan_handler once a plan already has ONE card waiting.
        # A later step's require() must not create a second pending grant for
        # the same turn; it parks behind the open card instead.
        self._plan_waiting: bool = False

    # ---- what it may do ------------------------------------------------
    @property
    def caps(self) -> frozenset:
        return self._caps

    @property
    def local_only(self) -> bool:
        """True when this job may only use the local model. The router and
        any model call inside a handler must consult this instead of asking
        the gate, whose latch is a timer that expired hours ago."""
        return self.tainted

    def may(self, action: str) -> bool:
        """Pure predicate. No side effects, no queueing, so a handler can
        plan around a missing capability instead of tripping over it."""
        return action in self._caps

    def require(self, action: str, detail: Optional[dict] = None) -> bool:
        """Insist on a capability, or park the job.

        In the frozen set: yes, immediately. Outside it: this does NOT
        escalate and does NOT consult the tier table for a pass. It records a
        one-shot grant request, parks the job in `waiting_approval` and
        raises. The next tick re-runs the handler; if a human answered yes in
        the meantime the grant is spent here and the job continues, and if
        nobody answered it parks again. Nothing about this path writes to the
        `caps` column.

        WHY NOT jarvis_gate.check(): because the gate answers from the tier
        table, and an action at tier `auto` would come back allowed without
        any human involved. That is the correct answer to "may Jarvis do this
        in a conversation" and the wrong answer to "may THIS job, whose
        permissions were fixed on Tuesday, do this". The frozen set is a
        ceiling under the tier table, not a second copy of it. The tier table
        is still consulted for one thing - `never` - because an action the
        framework forbids outright must not generate a card that invites
        someone to allow it.
        """
        self.checkpoint()
        if action in self._caps:
            return True
        if _tier_of(action) == "never":
            _audit("jobs.capability_forbidden", {"id": self.job_id,
                                                 "action": action})
            raise NeedsApproval(
                action, f"{action} is set to 'never' in jarvis-framework.toml; "
                        f"no grant can authorise it", denied=True)

        if self._plan_waiting:
            # PA-9: one card per pending proposal/turn. The earlier step's
            # card is still open; do NOT record a second grant request here.
            raise NeedsApproval(
                action, f"waiting for the earlier step's card before asking "
                        f"for {action}")

        state = _write(lambda c: _grant_step(c, self.job_id, action))
        if state == "granted":
            _audit("jobs.capability_granted", {"id": self.job_id,
                                               "action": action})
            return True
        if state == "denied":
            raise NeedsApproval(action, f"the owner denied {action}", denied=True)
        raise NeedsApproval(action, f"waiting for someone to allow {action}")

    # ---- staying alive, and stopping -----------------------------------
    def checkpoint(self) -> None:
        """Raise if the job has been cancelled. Called by progress() and
        require(), so a handler that reports progress gets cancellation for
        free and a handler that reports nothing can still ask."""
        if self.cancelled:
            raise Cancelled(f"job {self.job_id} was cancelled")

    @property
    def cancelled(self) -> bool:
        rows = _read("SELECT cancel,state FROM jobs WHERE id=?", (self.job_id,))
        if not rows:
            return True                # a row that vanished is not still running
        return bool(rows[0]["cancel"]) or rows[0]["state"] == "cancelled"

    def progress(self, fraction: Optional[float] = None, note: str = "") -> None:
        """Report how far along this is, and check for cancellation.

        The two are deliberately the same call. A handler that reports
        progress is a handler that can be stopped mid-step, and making the
        author write two calls to get that is how you end up with jobs that
        ignore cancel for twenty minutes. It is also the liveness signal: a
        job that goes longer than [jobs].stale_running_seconds without one is
        treated as dead by the next reclaim.
        """
        if fraction is not None:
            try:
                self._progress = min(1.0, max(0.0, float(fraction)))
            except (TypeError, ValueError):
                pass
        now = time.time()
        _write(lambda c: c.execute(
            "UPDATE jobs SET progress=?, note=?, heartbeat=? "
            "WHERE id=? AND state='running'",
            (self._progress, note[:200], now, self.job_id)))
        _emit({"id": self.job_id, "state": "running", "progress": self._progress,
               "label": self.label, "tainted": self.tainted},
              note=note, force=False)
        self.checkpoint()


def _grant_step(c: sqlite3.Connection, job_id: str, action: str) -> str:
    """One transition of the grant state machine, on the writer thread so it
    cannot interleave with another one. Returns the state the caller should
    act on: granted (and spent here), denied, or pending."""
    now = time.time()
    c.execute("BEGIN IMMEDIATE")
    try:
        row = c.execute(
            "SELECT id,state FROM job_grants WHERE job_id=? AND action=? "
            "AND used IS NULL ORDER BY created DESC LIMIT 1",
            (job_id, action)).fetchone()
        if row is None:
            c.execute("INSERT INTO job_grants (id,job_id,action,state,created) "
                      "VALUES (?,?,?,'pending',?)",
                      (uuid.uuid4().hex[:12], job_id, action, now))
            c.execute("COMMIT")
            return "pending"
        if row["state"] == "granted":
            # Spent on the way out. A grant authorises one use; the next time
            # the handler asks, it asks again.
            c.execute("UPDATE job_grants SET used=? WHERE id=?", (now, row["id"]))
            c.execute("COMMIT")
            return "granted"
        if row["state"] == "denied":
            c.execute("UPDATE job_grants SET used=? WHERE id=?", (now, row["id"]))
            c.execute("COMMIT")
            return "denied"
        c.execute("COMMIT")
        return "pending"
    except Exception:
        try:
            c.execute("ROLLBACK")
        except Exception:
            pass
        raise


def pending_grants(job_id: Optional[str] = None) -> list[dict]:
    """Capabilities jobs have asked for and nobody has answered. The HUD
    renders these next to the gate's own approvals."""
    if job_id:
        rows = _read("SELECT g.*, j.label, j.handler FROM job_grants g "
                     "JOIN jobs j ON j.id=g.job_id "
                     "WHERE g.state='pending' AND g.used IS NULL AND g.job_id=? "
                     "ORDER BY g.created", (job_id,))
    else:
        rows = _read("SELECT g.*, j.label, j.handler FROM job_grants g "
                     "JOIN jobs j ON j.id=g.job_id "
                     "WHERE g.state='pending' AND g.used IS NULL "
                     "ORDER BY g.created")
    return [dict(r) for r in rows]


def decide_grant(grant_id: str, approved: bool, by: str = "hud") -> bool:
    """Answer one capability request. False if it is unknown or already
    answered, so a second tap cannot revive a spent grant.

    This is the ONE funnel every answer goes through, so it is also where the
    question stops being owed: the outbox entry for that (job, action) is
    settled here - approved or denied, the owner has answered, and a card that
    stayed pending would be re-announced by every future restart.
    """
    _init()

    def _go(c: sqlite3.Connection):
        row = c.execute(
            "SELECT job_id, action FROM job_grants WHERE id=? AND state='pending' "
            "AND used IS NULL", (grant_id,)).fetchone()
        if row is None:
            return None
        cur = c.execute(
            "UPDATE job_grants SET state=?, decided=?, decided_by=? "
            "WHERE id=? AND state='pending' AND used IS NULL",
            ("granted" if approved else "denied", time.time(),
             str(by or "hud")[:64], grant_id))
        return dict(row) if cur.rowcount > 0 else None
    got = _write(_go)
    if not got:
        return False
    ob = _outbox()
    if ob is not None:
        try:
            ob.resolve("job_card", card_key(str(got.get("job_id") or ""),
                                            str(got.get("action") or "")),
                       why="approved" if approved else "denied")
        except Exception:                               # noqa: BLE001
            pass
    _audit("jobs.grant_decided", {"grant": grant_id,
                                  "approved": bool(approved), "by": by})
    return True


def answer(job_id: str, approved: bool, by: str = "hud") -> dict:
    """Answer the ONE grant a parked job is waiting on.

    This is a person's decision arriving over HTTP, not a policy change: it
    names a job, it decides that job's one pending grant, and it writes
    nothing else. The three limits are the point of the function:

    * ONE JOB. A job with no pending grant has nothing to answer (409), and a
      job that somehow has more than one is refused rather than guessed at
      (409) - one tap must never decide two questions. `_grant_step` keeps at
      most one pending grant per job, so the second branch is a belt-and-
      braces refusal, not a path the shipped code can take.
    * ONE USE. `decide_grant()` flips that grant to granted/denied, and
      `_grant_step` spends it the next time the handler asks. A second tap gets
      409 `already_answered`, so a spent grant cannot be revived.
    * NO STANDING RULE. Nothing here writes a capability onto a row or into the
      framework's tier table. A denial fails this job (see `_stop_denied`) and
      the next job that needs the same action parks and asks again - the
      refusal is remembered by nobody.

    Returns a dict with a `status` key the route maps straight onto HTTP, so
    the refusals are tested without an HTTP server.
    """
    _init()
    job_id = str(job_id or "").strip()
    row = get(job_id) if job_id else None
    if row is None:
        return {"ok": False, "status": 404, "reason": "no_such_job",
                "error": f"there is no job {job_id!r} on this PC"}
    waiting = pending_grants(job_id)
    if not waiting:
        return {"ok": False, "status": 409, "reason": "nothing_waiting",
                "error": ("this job is not waiting for an answer - nothing was "
                          "asked, or it has already been answered"),
                "job": row}
    if len(waiting) > 1:
        return {"ok": False, "status": 409, "reason": "more_than_one",
                "error": ("this job is waiting on more than one grant and this "
                          "route answers one at a time; nothing was decided"),
                "grants": [g.get("id") for g in waiting], "job": row}
    grant = waiting[0]
    if not decide_grant(grant.get("id"), approved, by=by):
        # Another tap, a cancel, or the tick spent it between the read and the
        # write. Never a second decision - the owner's answer already stands.
        return {"ok": False, "status": 409, "reason": "already_answered",
                "error": "that grant has already been answered; nothing changed",
                "job": (get(job_id) or row)}
    # `decide_grant()` has settled the outbox entry for this (job, action): the
    # question is answered, so it is no longer owed. A job that asks for the
    # same action again on a later tick parks afresh and gets a fresh entry,
    # because by then it is a new question.
    out = {"ok": True, "status": 200,
           "grant": {"id": grant.get("id"), "action": grant.get("action"),
                     "state": "granted" if approved else "denied",
                     "decided_by": str(by or "hud")[:64]},
           "waiting": pending_grants(job_id)}
    if not approved:
        out["stopped"] = _stop_denied(job_id, str(grant.get("action") or ""))
    out["job"] = get(job_id) or row
    if approved and out["job"]:
        # Tell every client the grant is spent, so a second app showing the
        # same parked job stops offering the two buttons at once. A denial is
        # already published by _stop_denied; a no-op one (the job was caught
        # running) leaves the event to the handler's own next write.
        _emit(out["job"], note="allowed once; it continues at the next check")
    return out


def _stop_denied(job_id: str, action: str) -> bool:
    """A refused grant ends that job now, exactly as the next tick would.

    `run_due()` fails a job whose `require()` finds its grant denied. Leaving
    the row in `waiting_approval` until the heartbeat next beats - thirty
    minutes as shipped - would keep saying "waiting for you" about a question
    the owner has already answered, and would make "No" look like it did
    nothing. Only a PARKED row is touched: a job caught running in the gap
    raises at its own next `require()` and fails there, and a cancelled job
    stays cancelled (`cancel=0` in the guard, the same rule every other write
    in this module follows).
    """
    reason = f"you said no to {action}".strip()[:2000]

    def _go(c: sqlite3.Connection) -> bool:
        cur = c.execute(
            "UPDATE jobs SET state='failed', finished=?, error=?, note=? "
            "WHERE id=? AND state='waiting_approval' AND cancel=0",
            (time.time(), reason, f"denied {action}".strip()[:200], job_id))
        return cur.rowcount > 0

    stopped = _write(_go)
    if stopped:
        row = get(job_id)
        _audit("jobs.finished", {"id": job_id, "state": "failed",
                                 "handler": (row or {}).get("handler"),
                                 "why": "grant_denied"})
        # A refusal answers the question, so the card is no longer owed.
        ob = _outbox()
        if ob is not None:
            try:
                ob.resolve("job_card", card_key(job_id, action), why="denied")
            except Exception:                           # noqa: BLE001
                pass
        if row:
            _emit(row, note=reason[:120])
    return stopped


# --------------------------------------------------------------------------
#   Running
# --------------------------------------------------------------------------

def _claim(c: sqlite3.Connection, job_id: str, now: float) -> Optional[dict]:
    """Take ownership of one job, or return None because somebody else did.

    The guard is the whole point: `cancel=0` means a cancelled job can never
    be started, and the state list means a finished one can never be
    restarted. Both are enforced in the WHERE clause rather than by reading
    the row first and deciding, which is a race with every other tick.

    `now` is the tick's clock and is only compared against `due`; the stamps
    written on the row are the real time, so a tick run with a shifted clock
    cannot leave a row claiming it started in the future.
    """
    real = time.time()
    cur = c.execute(
        "UPDATE jobs SET state='running', started=COALESCE(started,?), "
        # Looking again at a job that is waiting for a yes is not an attempt:
        # `attempts` counts starts from `queued`, which is where every job
        # that died is put back.
        " heartbeat=?, attempts=attempts+(state='queued') "
        "WHERE id=? AND cancel=0 AND due<=? "
        " AND state IN ('queued','waiting_approval')",
        (real, real, job_id, now))
    if cur.rowcount == 0:
        return None
    return _fetch(c, job_id)


def _finish(job_id: str, state: str, result: Any = None,
            error: str = "") -> Optional[dict]:
    """Write a terminal state, unless the job was cancelled underneath us.

    `cancel=0` in the guard is what makes cancellation final. A handler that
    ignores its context and runs to completion after the owner cancelled does
    not get to mark the job done, and its result is dropped rather than
    delivered - a result nobody wanted is not an outcome, and putting it in
    the digest would make cancel a suggestion.
    """
    try:
        blob = json.dumps(result) if result is not None else None
    except (TypeError, ValueError):
        blob = json.dumps({"unserialisable": str(type(result).__name__)})
        error = error or "the handler returned something that is not JSON"
        state = "failed"

    def _go(c: sqlite3.Connection):
        # progress only moves to 1.0 on success. A job that failed at 40% is
        # more honest about itself than one the writer rounded up.
        cur = c.execute(
            "UPDATE jobs SET state=?, finished=?, result=?, error=?, "
            " progress=CASE WHEN ?='done' THEN 1.0 ELSE progress END "
            "WHERE id=? AND state='running' AND cancel=0",
            (state, time.time(), blob, error[:2000] or None, state, job_id))
        if cur.rowcount == 0:
            # Cancelled mid-flight. Settle the row as cancelled and keep no
            # result.
            c.execute("UPDATE jobs SET state='cancelled', finished=? "
                      "WHERE id=? AND state='running'", (time.time(), job_id))
        return _fetch(c, job_id)
    row = _write(_go)
    if row:
        _audit("jobs.finished", {"id": job_id, "state": row["state"],
                                 "handler": row.get("handler"),
                                 "attempts": row.get("attempts")})
        # THE ANNOUNCEMENT CARRIES NO ERROR TEXT (2026-11-16). This used to be
        # `error[:120]`, and a handler's exception text is arbitrary: a probe in
        # `test_jobs.py` raised `RuntimeError(<the words of the result>)`, which
        # put the owner's own material into the one frame this module says may
        # hold only a label and a state. The error is untouched on the row's
        # `error` column and reaches both Work panes through `GET /api/jobs`;
        # the event says only WHICH job ended and how.
        note = ""
        # A COMPLETION NOTICE nobody was told about is the other half of the
        # restart defect: written down first, published second, settled third,
        # so a crash leaves one pending entry rather than silence. A cancelled
        # job gets no notice - telling somebody about the interruption they
        # asked to stop is the thing they were avoiding.
        #
        # A notification that could not be WRITTEN is not a reason to silence a
        # job either: the fallback publishes the event exactly as this module
        # always did, and the row's own `delivered` column still feeds
        # `collect()` for the digest.
        handled = False
        ob = _outbox() if row["state"] in ("done", "failed") else None
        if ob is not None:
            try:
                handled = ob.deliver("job_done", done_key(job_id, row["state"]),
                                     _row_payload(row, note), _emit_entry) in (
                    "sent", "owed", "already")
            except Exception as exc:                    # noqa: BLE001
                _audit("jobs.outbox_failed", {"id": job_id,
                                              "error": type(exc).__name__})
        if not handled:
            _emit(row, note=note)
    return row


def _park(job_id: str, action: str, reason: str) -> Optional[dict]:
    """Move a running job back to waiting_approval and set when to retry."""
    try:
        retry = max(1.0, float(_cfg("approval_retry_seconds", 30)))
    except (TypeError, ValueError):
        retry = 30.0

    def _go(c: sqlite3.Connection):
        c.execute("UPDATE jobs SET state='waiting_approval', due=?, note=? "
                  "WHERE id=? AND state='running' AND cancel=0",
                  (time.time() + retry, f"needs {action}"[:200], job_id))
        return _fetch(c, job_id)
    row = _write(_go)
    if row:
        _audit("jobs.waiting", {"id": job_id, "action": action})
        note = reason[:120] or f"needs {action}"
        # Written down BEFORE it is published: a restart between these lines
        # re-announces the card instead of losing it. `deliver` answers "owed"
        # for a card this process already announced, which is what stops a job
        # that parks every 30 s from saying so every 30 s.
        #
        # A notification that could not be WRITTEN is not a reason to fail (or
        # to silence) a job: the fallback publishes the event exactly as this
        # module always did, and the row still says what is waiting.
        handled = False
        ob = _outbox()
        if ob is not None:
            try:
                handled = ob.deliver("job_card", card_key(job_id, action),
                                     _row_payload(row, note), _emit_entry) in (
                    "sent", "owed", "already")
            except Exception as exc:                    # noqa: BLE001
                _audit("jobs.outbox_failed", {"id": job_id,
                                              "error": type(exc).__name__})
        if not handled:
            _emit(row, note=note)
    return row


#: The queue's ONE order. `run_due()` and `queue_order()` both read this
#: clause, so "which job runs next" cannot disagree with the tick that runs it.
#: Higher priority first; equal priority keeps the `due` order every earlier
#: build used, which is what makes a database of all-normal jobs behave exactly
#: as it did before priority existed.
_QUEUE_ORDER = "ORDER BY priority DESC, due"


def run_due(now: Optional[float] = None, limit: Optional[int] = None) -> dict:
    """One tick. Runs every job that is due, in this thread, and returns what
    happened.

    Synchronous on purpose. The caller is `tick()` below - or a test, which is
    the ONLY other caller there is, and that is exactly why the missing
    production caller went unnoticed for so long. `tick()` is what
    jarvis_initiative's engine thread runs on every heartbeat; the engine
    thread exists to spend time, so handing each job to a pool would buy
    concurrency nobody asked for and cost the one property that makes this
    testable - that when run_due returns, the tick is over. Cancellation
    still works mid-step, because cancel is a row the handler's context reads
    from another thread, not a flag in this one.

    WHAT ORDER. Highest priority first, then `due` - the same `_QUEUE_ORDER`
    clause `queue_order()` reads below, so the numbered list the owner moves
    things by and the work a tick does cannot drift. `max_jobs_per_tick` still
    caps how many jobs this tick takes, exactly as before: a priority changes
    who goes first, never how many run.
    """
    global _RUNNING_HERE
    _init()
    # Every tick, not only the first open: a restart inside
    # `stale_running_seconds` finds the cut-off job still looking alive, and
    # nothing would ever look at it again. Before `now` is read, so a job put
    # back here runs on this same tick.
    if not _RUNNING_HERE:
        _write(_reclaim)
    now = time.time() if now is None else now
    if limit is None:
        try:
            limit = max(1, int(_cfg("max_jobs_per_tick", 4)))
        except (TypeError, ValueError):
            limit = 4
    due = _read("SELECT id FROM jobs WHERE cancel=0 AND due<=? "
                " AND state IN ('queued','waiting_approval') "
                + _QUEUE_ORDER + " LIMIT ?", (now, limit))
    out = {"ran": 0, "done": [], "failed": [], "waiting": [], "cancelled": [],
           "skipped": []}
    for r in due:
        jid = r["id"]
        row = _write(lambda c, j=jid: _claim(c, j, now))
        if row is None:
            out["skipped"].append(jid)
            continue
        out["ran"] += 1
        _emit(row, note="started")
        with _HANDLER_LOCK:
            fn = _HANDLERS.get(row["handler"])
        if fn is None:
            # Never an import, never a lookup by path. The name is wrong or
            # the module that registers it did not load; say which name, so
            # the answer is one grep rather than a mystery.
            _finish(jid, "failed",
                    error=f"no handler named {row['handler']!r} is registered "
                          f"(known: {', '.join(handlers()) or 'none'})")
            out["failed"].append(jid)
            continue
        ctx = JobContext(row)
        with _RUNNING_LOCK:
            _RUNNING_HERE += 1
        try:
            result = fn(ctx, dict(row["params"]))
        except Cancelled:
            _finish(jid, "cancelled")
            out["cancelled"].append(jid)
            continue
        except NeedsApproval as need:
            if need.denied:
                _finish(jid, "failed", error=need.reason or str(need))
                out["failed"].append(jid)
            else:
                _park(jid, need.action, need.reason or str(need))
                out["waiting"].append(jid)
            continue
        except Exception as exc:                       # noqa: BLE001
            # No blind retry. A job body that threw will throw again next
            # tick, and a retried job that already sent half of something
            # sends it twice. The reclaim path retries; this one does not.
            _finish(jid, "failed", error=f"{type(exc).__name__}: {exc}")
            out["failed"].append(jid)
            continue
        finally:
            with _RUNNING_LOCK:
                _RUNNING_HERE -= 1
        final = _finish(jid, "done", result=result)
        (out["cancelled"] if final and final["state"] == "cancelled"
         else out["done"]).append(jid)
    return out


# --------------------------------------------------------------------------
#   The ticker: what actually calls run_due() on the owner's PC
# --------------------------------------------------------------------------

def tick(limit: Optional[int] = None) -> None:
    """One tick of the queue, for the initiative engine's heartbeat to call.

    WHO CALLS THIS. `jarvis_initiative.Engine.start()` registers it under
    `jarvis_initiative.JOBS_TICK`, and jarvis_hud.py already starts that
    engine on the owner's PC (`_ENGINE = jarvis_initiative.build_from_config()`
    then `_ENGINE.start()`), which beats once immediately and then every
    `[initiative] heartbeat_minutes` - 30 minutes as shipped. So this is the
    queue's one production caller, and the reason the feature does anything at
    all. There is deliberately no thread, timer or `register_kind` of its own:
    a second clock is the thing this must not become.

    HOW OFTEN. As often as the heartbeat beats, and no oftener: a job due
    before the next beat waits for it, and `[initiative] enabled = false`
    stops the queue with the checks (one switch, said out loud in
    ARCHITECTURE.md rather than left to be discovered).

    WHAT IT MAY RUN IS NOT ITS DECISION - the frozen `caps` on each row are,
    and `ctx.require()` is where that is enforced (see the module docstring,
    "WHO TICKS THE QUEUE"). What is this function's business is only that it
    never widens, never creates and never approves anything: it calls
    `run_due()` and records what happened.

    WHY IT SWALLOWS EVERYTHING. `Engine.beat()` calls this once per heartbeat
    and counts a check that raises rather than letting it stop the others -
    but one job body that threw must not make the whole heartbeat look
    broken, and `run_due()` already contains a job's own exception. What is
    left is everything around it: a database that will not open, a schema
    that will not read. Those are recorded (audit log, and a receipt) and the
    heartbeat carries on, because a queue that dies silently is the defect
    this function exists to fix in the first place.

    WHY IT RETURNS NOTHING. `Engine.beat()` files a truthy return as a
    FINDING, and a finding is published to the apps (`/api/initiative`). Job
    ids, labels and params are the owner's own material and this module's rule
    is that none of it reaches a client that way - see "NOBODY IS LOOKING, SO
    THE RESULT MUST NOT SPEAK" above, and `_emit`'s note. So the tick reports
    through the jobs table and the audit log, and returns None. Read the
    queue instead: `jobs()`, `status()`, `pending_grants()`.
    """
    try:
        out = run_due(limit=limit)
    except Exception as exc:                            # noqa: BLE001
        _audit("jobs.tick_failed", {"error": type(exc).__name__})
        _receipt("The background job queue could not be ticked "
                 f"({type(exc).__name__}). Nothing was run, and nothing was "
                 "changed by this tick.",
                 {"ok": False, "error": type(exc).__name__})
        return None
    try:
        _record_tick(out)
    except Exception:                                   # noqa: BLE001
        # Recording is never the reason a tick looks failed.
        pass
    return None


def _record_tick(out: dict) -> None:
    """Say what a tick did, once, where a person can find it.

    The audit log gets the counts and the ids, which is the rule every record
    in this module follows: never a label, never a param, never an error's
    text, because those are the owner's words and the audit log is not private
    the way `chat-history.db` is.

    A tick that ran something also leaves ONE receipt, so "Jarvis was working
    while I was away" is answerable from the apps' own receipts list
    (`jarvis_receipts.record`, the project's record of what an action changed)
    rather than from a log file nobody opens. No receipt is written for an
    idle tick: the queue is looked at every heartbeat, and a receipt every 30
    minutes saying nothing happened is the noise that hides the one saying
    something did.
    """
    ran = int(out.get("ran") or 0)
    if not ran:
        return
    counts = {k: len(out.get(k) or ()) for k in
              ("done", "failed", "waiting", "cancelled")}
    _audit("jobs.tick", {"ran": ran, **counts})
    _receipt(
        f"Ran {ran} background job(s) while you were away: "
        f"{counts['done']} finished, {counts['failed']} failed, "
        f"{counts['waiting']} waiting for you, {counts['cancelled']} cancelled.",
        {"ran": ran, **counts,
         "ids": {k: list(out.get(k) or ())
                 for k in ("done", "failed", "waiting", "cancelled")}})


def _receipt(summary: str, after: dict) -> None:
    """One receipt for something a tick did, if the receipt store is there.

    `jarvis_receipts.record()` is the project's own record of what an action
    changed, and it never raises into its caller - the module's own rule, and
    the reason this is safe to call from a heartbeat. A tick cannot be put
    back, so no `undo` is offered and the apps' own `is_undoable()` refuses
    the button rather than showing one that can only refuse. Any failure here
    is ignored on purpose: a receipt that cannot be written must never fail
    the work it was recording.
    """
    try:
        import jarvis_receipts
        jarvis_receipts.record("jobs.tick", summary, after=after)
    except Exception:                                   # noqa: BLE001
        pass


# --------------------------------------------------------------------------
#   Cancel
# --------------------------------------------------------------------------

def cancel(job_id: str, by: str = "hud") -> bool:
    """Stop a job. Works from any client, at any point, and does not undo.

    Two writes in one statement's worth of intent: the flag, which a running
    handler's next progress() or require() sees and raises on, and the state,
    which is set straight away for a job that is not running so a tick cannot
    pick it up in the gap. There is no resume - the guards on every other
    write exclude a cancelled row, so "cancel then uncancel" is not something
    a caller can express.
    """
    _init()

    def _go(c: sqlite3.Connection):
        cur = c.execute(
            "UPDATE jobs SET cancel=1 WHERE id=? AND state NOT IN "
            "('done','failed','cancelled')", (job_id,))
        if cur.rowcount == 0:
            return None, []
        actions = [g["action"] for g in c.execute(
            "SELECT action FROM job_grants WHERE job_id=? AND state='pending'",
            (job_id,)).fetchall()]
        c.execute("UPDATE jobs SET state='cancelled', finished=? "
                  "WHERE id=? AND state IN ('queued','waiting_approval')",
                  (time.time(), job_id))
        # A running row that has gone quiet past the stale limit has nobody
        # left to see the flag (2026-12-13: a row that never beat sat in the
        # progress box for weeks, and Cancel in Work only set the flag). It is
        # cancelled now. A runner that is somehow still there cannot undo
        # that: `_finish` and the heartbeat both require `state='running'`.
        c.execute("UPDATE jobs SET state='cancelled', finished=? "
                  "WHERE id=? AND state='running' "
                  "AND COALESCE(heartbeat, started, created) < ?",
                  (time.time(), job_id, time.time() - _stale_seconds()))
        c.execute("UPDATE job_grants SET state='denied', decided=?, "
                  "decided_by=? WHERE job_id=? AND state='pending'",
                  (time.time(), f"cancel:{by}"[:64], job_id))
        return _fetch(c, job_id), actions
    row, actions = _write(_go)
    if row is None:
        return False
    # A cancelled job owes nobody its question any more.
    ob = _outbox()
    if ob is not None:
        for action in actions:
            try:
                ob.resolve("job_card", card_key(job_id, action), why="cancelled")
            except Exception:                           # noqa: BLE001
                pass
    _audit("jobs.cancelled", {"id": job_id, "by": by, "state": row["state"]})
    _emit(row, note="cancelled")
    return True


def set_priority(job_id: str, priority: int, by: str = "owner") -> bool:
    """Move ONE live job in the queue. True when its priority changed.

    False - never an exception - for an id that is not there, a job that has
    already ended, or a value that is not a whole number. That is the same
    honest failure shape as `cancel()` and `get()`: the caller is deciding what
    to tell the owner, and a function that raised here would turn "there is no
    job 2" into a crash.

    WHERE THE VALUE CAN LAND. Only the three levels exist, so anything above
    urgent is urgent, anything below low is low, and a number in between is
    normal. The clamp lives here and nowhere else, so no other code has to
    trust a caller's range.

    WHAT IT MAY TOUCH. Only the order of jobs that are already due: it never
    makes a job run before its `due` time, never claims a row, never changes
    `caps`, never answers a grant and never wakes the tick. A job moved to the
    front is still exactly the job it was.

    WHO CALLS THIS. The owner's own fixed-grammar sentence in `jarvis_quick.py`
    is its ONLY caller, and that is how the rule "a MODEL may not reorder the
    owner's attention" is enforced - there is no HTTP route, no model tool and
    no handler-facing writer for this. `by` is written to the audit log, so a
    future caller is visible rather than assumed. The label and params stay off
    that log, exactly as in `create()`.
    """
    _init()
    try:
        value = int(priority)
    except (TypeError, ValueError):
        return False
    if value >= PRIORITY_URGENT:
        value = PRIORITY_URGENT
    elif value <= PRIORITY_LOW:
        value = PRIORITY_LOW
    else:
        value = PRIORITY_NORMAL                    # nothing between the levels

    def _go(c: sqlite3.Connection):
        cur = c.execute(
            "UPDATE jobs SET priority=? WHERE id=? AND state NOT IN "
            "('done','failed','cancelled')", (value, job_id))
        if cur.rowcount == 0:
            return None
        return _fetch(c, job_id)
    row = _write(_go)
    if row is None:
        return False
    _audit("jobs.priority", {"id": job_id, "priority": value, "by": by})
    return True


# --------------------------------------------------------------------------
#   Reading, and handing results on
# --------------------------------------------------------------------------

def get(job_id: str) -> Optional[dict]:
    rows = _read("SELECT * FROM jobs WHERE id=?", (job_id,))
    return _row(rows[0]) if rows else None


def jobs(state: Optional[str] = None, limit: int = 200) -> list[dict]:
    """Every job, newest first, or only those in one state."""
    if state:
        if state not in STATES:
            raise ValueError(f"{state!r} is not a job state; try one of "
                             f"{', '.join(STATES)}")
        rows = _read("SELECT * FROM jobs WHERE state=? ORDER BY created DESC "
                     "LIMIT ?", (state, limit))
    else:
        rows = _read("SELECT * FROM jobs ORDER BY created DESC LIMIT ?", (limit,))
    return [_row(r) for r in rows]


def queue_order(limit: int = 6, due_only: bool = True) -> list[dict]:
    """The queue in the order a tick takes it, as rows. Read-only.

    ONE ORDER, TWO READERS. `run_due()` runs jobs in `_QUEUE_ORDER`; the chat
    answer that says which job runs next, and the numbered list the owner moves
    a job by, read the very same clause here. That is what stops the answer
    from drifting away from what the tick really does.

    `due_only` (the default) is exactly the tick's candidate set: not
    cancelled, queued or parked, and already due. `due_only=False` is the
    owner's list - the same order over every live job, including one whose time
    has not come and one that is running now - which is what a numbered "what
    jobs do I have" is built from.

    No write, no event, no card: this changes nothing.
    """
    _init()
    try:
        limit = max(1, int(limit))
    except (TypeError, ValueError):
        limit = 6
    states = ("'queued','waiting_approval'" if due_only
              else "'queued','running','waiting_approval'")
    sql = "SELECT * FROM jobs WHERE cancel=0 AND state IN (" + states + ") "
    params: tuple = ()
    if due_only:
        sql += "AND due<=? "
        params = (time.time(),)
    rows = _read(sql + _QUEUE_ORDER + " LIMIT ?", params + (limit,))
    return [_row(r) for r in rows]


def collect(limit: int = 20) -> list[dict]:
    """Finished jobs nobody has been told about yet, marked as told.

    THE CONTRACT, for jarvis_arbiter, which is being written in parallel and
    is deliberately not imported here: the arbiter owns the interruption
    budget and the daily digest, and it calls this. Nothing in this module
    speaks, pushes or interrupts - a job that finishes at 03:00 puts a row
    here and goes quiet, and the arbiter decides at breakfast whether it is
    worth a line. Reversing that dependency (jobs calling the arbiter) would
    put the decision to interrupt inside the code that has a reason to.

    Exactly once, by construction: the select and the update happen inside
    one function on the single writer thread, inside BEGIN IMMEDIATE, so two
    collectors cannot both see the same row. `tainted` is returned with every
    item because the arbiter must know whether a summary may be written by a
    cloud model - the taint outlives the conversation that caused it.

    `cancelled` jobs are not included. The owner cancelled it; telling them
    about it later is the interruption they were avoiding.
    """
    _init()
    try:
        limit = max(1, int(limit))
    except (TypeError, ValueError):
        limit = 20

    def _go(c: sqlite3.Connection):
        c.execute("BEGIN IMMEDIATE")
        try:
            rows = c.execute(
                "SELECT * FROM jobs WHERE delivered IS NULL "
                " AND state IN ('done','failed') ORDER BY finished LIMIT ?",
                (limit,)).fetchall()
            picked = [_row(r) for r in rows]
            now = time.time()
            for p in picked:
                c.execute("UPDATE jobs SET delivered=? WHERE id=? "
                          "AND delivered IS NULL", (now, p["id"]))
            c.execute("COMMIT")
            return picked
        except Exception:
            try:
                c.execute("ROLLBACK")
            except Exception:
                pass
            raise
    picked = _write(_go)
    if picked:
        _audit("jobs.collected", {"n": len(picked),
                                  "ids": [p["id"] for p in picked]})
    return [{"id": p["id"], "handler": p["handler"], "label": p["label"],
             "state": p["state"], "result": p["result"], "error": p["error"],
             "tainted": p["tainted"], "finished": p["finished"],
             "created": p["created"],
             "surface": surface_of(p.get("surface") or "") or ""} for p in picked]


def status() -> dict:
    """What the HUD shows and what a boot banner checks."""
    _init()
    counts = {s: 0 for s in STATES}
    with closing(_connect_read()) as c:
        for r in c.execute("SELECT state, COUNT(*) n FROM jobs GROUP BY state"):
            counts[r["state"]] = r["n"]
        journal = c.execute("PRAGMA journal_mode").fetchone()[0]
        undelivered = c.execute(
            "SELECT COUNT(*) n FROM jobs WHERE delivered IS NULL AND "
            "state IN ('done','failed')").fetchone()["n"]
        waiting = c.execute(
            "SELECT COUNT(*) n FROM job_grants WHERE state='pending' "
            "AND used IS NULL").fetchone()["n"]
    return {"enabled": bool(_cfg("enabled", True)),
            "db": str(DB_PATH),
            "journal_mode": journal,
            "writer_alive": bool(_WRITER and _WRITER.is_alive()),
            "handlers": handlers(),
            "counts": counts,
            "undelivered": undelivered,
            "pending_grants": waiting,
            # What a restart still owes the owner (2026-11-04). A boot banner
            # that shows `pending > 0` is showing a card the apps may not have
            # drawn yet; `jarvis_outbox` re-announces it on this process's own
            # first init, so a number here is a fact, not a to-do.
            "outbox": outbox_status(),
            "config": {"max_jobs_per_tick": _cfg("max_jobs_per_tick", 4),
                       "stale_running_seconds": _stale_seconds(),
                       "max_attempts": _max_attempts(),
                       "approval_retry_seconds": _cfg("approval_retry_seconds", 30)}}


# --------------------------------------------------------------------------
#   The two routes: what a client may ask for
# --------------------------------------------------------------------------
# Both return (http_status, payload), which is the shape jarvis_hud.py's
# _desktop_action already returns and the shape jarvis_schedule.handle_add /
# handle_act use. So the route in the patch is a call and a return, and every
# refusal below is tested without an HTTP server: the sentence the owner reads
# is this module's own, not the route's.

def handle_create(body: Any, ticking: Optional[bool] = None):
    """POST /api/jobs - create ONE job from the owner's own words.

    Body: {"kind": <a registered job body>, "text": <the owner's words>,
    "when": <seconds | epoch | ISO string>, "needs": [<action>, ...]}.
    Only `kind` is required. `needs` is the capability set frozen onto the
    row - it is what the owner is agreeing to NOW, and it is passed to
    `create()` unchanged, which is what makes the frozen set his yes. An
    empty or missing `needs` is the safe default: the job runs with no
    capabilities frozen and parks the moment it needs one.

    `ticking` is whether anything will actually run the queue (the HUD's one
    heartbeat). False refuses with 503 rather than queueing a job that can
    never run; None means this caller does not know, and is not treated as a
    refusal. Nothing here ever approves, widens or decides.
    """
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "the body must be an object"}
    kind = str(body.get("kind") or "").strip()
    known = handlers()
    if not kind:
        return 400, {"ok": False, "error": (
            "a job needs a kind - the name of a job body this PC has "
            "registered" + (f"; it has: {', '.join(known)}" if known else
                            "; none is registered on this PC yet, so there is "
                            "nothing a job could do"))}
    if kind == PLAN_HANDLER:
        # A plan is created by `create_plan()` with its steps; one body named
        # on its own has no steps and would fail on its first tick. Saying so
        # here is the difference between a refusal and a job that cannot work.
        return 400, {"ok": False, "error": (
            "that kind is a plan and needs its steps, which this route does "
            "not take; nothing was created")}
    if kind not in known:
        return 400, {"ok": False, "error": (
            f"{kind!r} is not a job body this PC has (known: "
            f"{', '.join(known) or 'none'})")}
    if ticking is False:
        return 503, {"ok": False, "available": False, "error": (
            "the background heartbeat is off, so a job created now would "
            "never run - nothing was created. Turn it back on first "
            "([initiative] enabled in jarvis-framework.toml)")}
    text = str(body.get("text") or "").strip()
    needs = body.get("needs")
    if needs is None:
        needs = ()
    elif isinstance(needs, str):
        needs = [needs]
    elif not isinstance(needs, (list, tuple)) or any(
            not isinstance(n, str) for n in needs):
        return 400, {"ok": False, "error": (
            "needs must be a list of action names - what this job may do "
            "while you are away")}
    try:
        jid = create(kind, params={}, label=text, caps=needs,
                     when=body.get("when"))
    except (ValueError, TypeError) as exc:
        # Both are the caller's mistake and both already carry a sentence
        # meant for a person ("cannot read a time out of ...", "these actions
        # are set to 'never' ..."). The owner reads them word for word.
        return 400, {"ok": False, "error": str(exc)}
    except JobsUnavailable as exc:
        return 503, {"ok": False, "available": False, "error": str(exc)}
    return 200, {"ok": True, "id": jid, "job": get(jid) or {}}


def handle_answer(body: Any):
    """POST /api/jobs/answer - answer the ONE grant a parked job waits on.

    Body: {"id": <job id>, "approved": true|false}. `by` is an audit label
    only (the same convention /api/jobs/cancel and the gate's own routes
    follow), never a permission.
    """
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "the body must be an object"}
    job_id = str(body.get("id") or "").strip()
    if not job_id:
        return 400, {"ok": False, "error": "need a job id"}
    approved = body.get("approved")
    if not isinstance(approved, bool):
        # Deliberately not truthiness: "approved": "false" is a string and
        # would read as a yes, and this is the one route where a wrong guess
        # is an approval. Only the two real answers are accepted.
        return 400, {"ok": False, "error": (
            "approved must be true or false - this route answers one grant, "
            "and it will not guess which answer you meant")}
    try:
        out = answer(job_id, approved, by=str(body.get("by") or "hud"))
    except JobsUnavailable as exc:
        return 503, {"ok": False, "available": False, "error": str(exc)}
    return int(out.pop("status", 200)), out


# --------------------------------------------------------------------------
#   python jarvis_jobs.py
# --------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Long Fuse: jobs that outlive "
                                             "the conversation.")
    ap.add_argument("--list", action="store_true", help="every job on file")
    ap.add_argument("--cancel", metavar="ID", help="stop one job")
    ap.add_argument("--tick", action="store_true", help="run whatever is due")
    a = ap.parse_args()
    if a.cancel:
        print("cancelled" if cancel(a.cancel, by="cli") else "no such job, or "
              "it had already finished")
    elif a.tick:
        # Through the module by its own name: run as a script this file is
        # `__main__`, and the job bodies register on `jarvis_jobs`.
        import jarvis_jobs
        jarvis_jobs.register_shipped_bodies()
        print(json.dumps(jarvis_jobs.run_due(), indent=1))
    elif a.list:
        for j in jobs():
            flag = " [local only]" if j["tainted"] else ""
            print(f"  {j['id']}  {j['state']:16} {j['progress']:4.0%}  "
                  f"{j['label'][:48]}{flag}")
    else:
        print(json.dumps(status(), indent=1))
