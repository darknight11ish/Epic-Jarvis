"""jarvis_initiative.py - Jarvis noticing things without being asked.

REBUILT. One call site, and it is the whole contract:

    jarvis_hud.py:2240   _ENGINE = jarvis_initiative.build_from_config()
    jarvis_hud.py:2241   _ENGINE.start()

guarded by `if _fw2.load_framework().get("initiative", {}).get("enabled", True)`.
`_ENGINE` is also handed to the event pump as `Pump(engine=_ENGINE)`.

The config says what it is for:

    [initiative]
    enabled = true
    heartbeat_minutes = 30
    # Every finding or event that turns into an ACTION still goes through the
    # autonomy gate. A proactive Jarvis is not a Jarvis with fewer rules.

THE ORIGINAL CHECKS ARE NOT REBUILT, AND THAT IS DELIBERATE - BUT ONE IS.

This engine's job is to run checks on a timer and file what they find. WHICH
checks the original had is not recoverable - the config points at a
`HEARTBEAT.md` in the config directory that "lists the checks in plain
words", and that file is not on the machine either. Inventing a set of
background checks would mean a rebuilt Jarvis doing unattended things nobody
chose, which is the opposite of what this project is about.

So the list is not invented; it is ONE. `build_from_config()` registers the
events-pump watch (`pump_watch`), the one observation this module can make on
its own and the one failure that leaves everything else looking healthy:

    WHAT IT READS   threading.enumerate(), looking for the thread name that
                    jarvis_events.Pump.start() gives its poller thread
                    ("jarvis-events", rebuilt/jarvis_events.py:657). Nothing
                    else: no file, no database, no network, no fact, no model.
    WHAT IT DOES    returns one finding when that thread is not there, and
                    None when it is: {"level": "alert", "check": "event
                    stream", "message": "..."}. file() puts it in the queue
                    `/api/initiative` serves (jarvis_hud.py:3210-3211), and it
                    never acts: anything that turns into an ACTION still goes
                    through the autonomy gate.
    WHAT IT COSTS   nothing on a healthy machine. One `threading.enumerate()`
                    per heartbeat, and nothing at all inside the boot grace
                    window (PUMP_GRACE_SECONDS).

TWO CONSUMERS THAT COULD NOT SEE IT - BOTH FIXED 2026-10-15

  * the HUD's card for a heartbeat finding reads `level`, `check` and
    `message` off the QUEUE ROW (jarvis_hud.html:2591-2595), while file()
    nests the finding one level down under "finding" - so a finding filed
    here was served and never drawn. `drain()` now mirrors those three keys
    onto the row it hands out and keeps the nested dict exactly as it was, so
    nothing that read it there noticed. Fixed HERE rather than in the page
    because `jarvis_hud.html` is vendored (a copy of the desktop app's own
    file) and the row's shape is the backend's to decide.
  * the phone's "Findings" note (BrainScreen.kt:2503-2509) reads a `checks`
    count - top-level, or under a `status` object - out of the
    /api/initiative body, which the route never sent, so it went on saying
    "no background checks have been built" whether one was registered or
    none was. The route now sends it: `backend/initiative-payload.patch`,
    which is a patch rather than an edit to this module because the body is
    built in jarvis_hud.py and that file is NOT shipped whole - it is one of
    the files the patch stack delivers, so an edit to the copy in this
    repository would never reach the owner's PC.

AND IT TICKS THE JOB QUEUE (2026-10-15)

`Engine.start()` registers a second entry, `JOBS_TICK` (`jobs_tick`), which
calls `jarvis_jobs.tick()`. That is `jarvis_jobs.run_due()` - the job queue
that "Jobs that keep going after the chat ends" promises - and until this
landed it had NO production caller at all: the suites called the function
directly, so every check passed and no queued job ever ran on the owner's PC.
The queue rides this heartbeat rather than growing a clock of its own, which
is also why it is registered in `start()` and not in `build_from_config()`:
the built engine's own check list stays what `test_rebuilt.py` pins it to
(the one observation above), and a heartbeat that is actually running is what
a job needs. The owner's decision on who may run unattended, and who parks,
is in `jarvis_jobs.py`'s docstring and in ARCHITECTURE.md section 10.

AND IT WARMS THE MODEL AFTER A WAKE (2026-10-18, Spotlight 4)

The owner's morning: the PC has been asleep, `qwen3.5:9b` is not in GPU
memory, and the first question waits for a cold load. The heartbeat is the
one clock already running, so it is where a slept-past gap is noticed - the
same idea `jarvis_live.SLEEP_GAP_S` uses for its own loop, with a larger gap
because a heartbeat runs every 30 minutes and a clock that moved 5+ minutes
between two of its reads is a machine that slept, not a busy one. On that
jump `jarvis_agent.warm_everyday()` is called ONCE: the existing preload path,
this PC's own Ollama only, never a cloud model. It is idempotent (one warm
per wake, guarded by a lock so two ticks can never load twice) and it does
nothing on Standby - standby promised a free card. `[initiative]
warm_on_wake = false` switches it off; the default is on, the same shape as
`[power] warm_prefix`, and `false` is the only thing that reads as off.

WHY THAT ONE AND NOT A HUNDRED (2026-10-14, task-8). Nothing in production
had ever called `register()`. The audit measured `status()["checks"]` as 0 on
every boot: the engine started, ticked, and could not have filed anything,
for ever. The pump is the check because a dead pump is invisible every other
way - jarvis_hud.py prints "PUMP DID NOT START" to a console nobody reads and
nothing else ever mentions it - and the cost was recorded when it was fixed:
a gate raised while the desktop sat idle produced no toast and no tray badge
for up to an hour. This engine can see that, and only that, without inventing
a single thing.

`status()["note"]` still says the ORIGINAL check list is not recoverable, at
every count: one honest check is not the list that was lost.
"""
from __future__ import annotations

import threading
import time
from typing import Callable, Optional

try:
    import jarvis_framework as fw
except Exception:
    fw = None  # type: ignore


def _cfg(key: str, default=None):
    if fw is None:
        return default
    try:
        return fw.load_framework().get("initiative", {}).get(key, default)
    except Exception:
        return default


#: A gap this long between two clock reads means the PC slept, not that the
#: heartbeat was busy. The same idea as jarvis_live.SLEEP_GAP_S (30 s for a
#: one-second loop); this clock beats every 30 minutes, so a 5-minute floor
#: cannot be a slow check.
WAKE_JUMP_S = 300.0

#: How often the running loop looks at the clock while it waits for the next
#: beat, so a wake is noticed within half a minute instead of at the next
#: 30-minute beat. One `Event.wait` slice; no extra thread and no busy wait.
WAKE_POLL_S = 30.0


def warm_on_wake_on() -> bool:
    """`[initiative] warm_on_wake` - ON unless it is explicitly false.

    The same shape as `[power] warm_prefix` (`jarvis_agent.warm_prefix_on`):
    a missing key keeps the feature on, and the only value that turns it off
    is `false`. Read fresh each wake so the owner can switch it off without a
    restart.
    """
    try:
        return _cfg("warm_on_wake", True) is not False
    except Exception:
        return True


def _on_standby() -> bool:
    """True when Jarvis is on Standby right now: a promised-free card is not
    warmed. False when that cannot be known (warming is then allowed - the
    same fail-open the rest of this best-effort path takes)."""
    try:
        import jarvis_power
        return str(jarvis_power.current()) == "standby"
    except Exception:
        return False


#: The thread name jarvis_events.Pump.start() gives its poller thread:
#:     threading.Thread(target=self._run, name="jarvis-events", daemon=True)
#: (rebuilt/jarvis_events.py:657). A rename there needs this line updated -
#: nothing else in the two modules is shared, and the check below is the one
#: thing in the backend that notices the pump is not running.
PUMP_THREAD = "jarvis-events"

#: The name the one built-in check registers under, and what status() reports
#: a count of. Short, lower-case, no spaces - the same shape a caller's own
#: registered name has.
BUILTIN_CHECK = "event_pump"

#: The name the background job queue's ticker registers under. Registered in
#: `Engine.start()`, not in `build_from_config()` - see the module docstring,
#: "AND IT TICKS THE JOB QUEUE". It is not one of this engine's CHECKS (it
#: notices nothing and files nothing); it is work the heartbeat does.
JOBS_TICK = "jobs"

#: The name the database-maintenance ticker registers under (Gemini's Layer 4
#: Optimization 4.2, 2026-10-20). Registered in `Engine.start()` beside the job
#: ticker, for the same two reasons written on `_attach_jobs_ticker`: it is
#: work, not an observation, and a clock only needs to run once the heartbeat
#: is actually running. It returns None - housekeeping notices nothing and
#: files nothing.
MAINTENANCE_TICK = "sqlite-maintenance"

#: The name the pull request worker's tick registers under (2026-12-15). It
#: does nothing while `[pr_worker] enabled` is off.
PR_WORKER_TICK = "pr-worker"

#: The name the check-in list registers under (2026-12-12, check-ins you write
#: yourself). Registered beside the two work ticks, in `Engine.start()`, so
#: `build_from_config()` still arms exactly one check. Unlike those two it MAY
#: return findings: they are the owner's own check-in notes, filed in this
#: inbox like any other finding (the doorbell still carries a count only). It
#: returns None while the list is off, so a PC that never turns it on files
#: nothing.
CHECKIN_TICK = "checkin-list"

#: How long after build_from_config() the pump may still be missing. The HUD
#: builds and starts this engine at jarvis_hud.py:6027-6028 and constructs the
#: pump around thirty lines later (:6064), and `Engine.start()` beats once
#: immediately - so a beat inside this window says nothing about the pump at
#: all. Two minutes is many times the gap between those two lines.
PUMP_GRACE_SECONDS = 120.0


def pump_running() -> bool:
    """Is the events pump's poller thread alive? READ-ONLY: it asks Python for
    the thread list and looks for PUMP_THREAD. It opens nothing, reads no
    file, touches no database and imports nothing that could have a side
    effect on first import."""
    return any(t.name == PUMP_THREAD for t in threading.enumerate())


def pump_finding(now: Optional[float] = None, built_at: Optional[float] = None,
                 alive: Optional[bool] = None) -> Optional[dict]:
    """The pump is not running -> one finding; it is -> None. The whole check,
    as a function of its inputs, so a test can drive it without a clock, a
    thread or a running Jarvis.

    `built_at` is when the engine was built (0.0 or None means "no grace
    window", which is what tests want). `alive` is the probe; left out, it is
    `pump_running()`.
    """
    now = time.time() if now is None else float(now)
    if built_at and now - float(built_at) < PUMP_GRACE_SECONDS:
        return None
    if alive is None:
        alive = pump_running()
    if alive:
        return None
    return {"level": "alert", "check": "event stream",
            "message": ("The event stream is not running, so approvals, power "
                        "changes and persona changes will not reach your apps "
                        "until Jarvis is restarted.")}


def pump_watch(built_at: Optional[float] = None) -> Callable[[], Optional[dict]]:
    """The check `build_from_config()` registers: `pump_finding` with the
    grace window measured from when the engine was built, and said ONCE per
    death - a heartbeat every 30 minutes would otherwise file the same broken
    pump into the inbox all day. If the pump comes back and dies again, it
    says so again.
    """
    t0 = time.time() if built_at is None else float(built_at)
    said = {"dead": False}

    def check() -> Optional[dict]:
        if pump_running():
            said["dead"] = False
            return None
        if said["dead"]:
            return None
        said["dead"] = True
        return pump_finding(built_at=t0, alive=False)

    return check


def jobs_tick() -> None:
    """The heartbeat's other job: run whatever the background queue has due.

    Short, because the work and every rule about it live in the module that
    owns the queue - `jarvis_jobs.tick()`. The one rule kept here is Live's
    (`jarvis_live.background_waits()`): no tick while a Live session is on. It is imported HERE rather than at
    the top of this file on purpose: this module is imported by the HUD's boot
    even when there is no jobs module to find, and a missing one must show up
    as a counted error on the beat (Engine.beat does that) rather than as an
    ImportError that stops the backend starting. It returns None, which is
    what `jarvis_jobs.tick()` returns: a truthy return would be filed as a
    FINDING and published to the apps, and job ids and labels are the owner's
    own material that never goes out that way.
    """
    # Live goes first (`[live] go_first`, ON by default since 2026-12-19): a tick that comes
    # while a Live session is on is skipped, so a job's model call never makes
    # the owner's spoken question wait. The next beat runs whatever was due.
    try:
        import jarvis_live
        if jarvis_live.background_waits():
            return None
    except Exception:
        pass
    import jarvis_jobs
    # Here and not only at start-up: the first beat is immediate and runs on
    # its own thread, so it can get to a due job before jarvis_hud.py has
    # registered anything, and a job with no body is failed for good.
    register = getattr(jarvis_jobs, "register_shipped_bodies", None)
    if register is not None:
        register()
    jarvis_jobs.tick()


def pr_worker_tick():
    """The pull request worker's beat (jarvis_pr_worker.py). Off: nothing.
    On: starts a sweep in its own thread when one is due, and files the news
    since the last beat as one note. Never raises."""
    try:
        import jarvis_pr_worker
        return jarvis_pr_worker.tick()
    except Exception:                                    # noqa: BLE001
        return None


def checkin_tick():
    """The check-in list's look, when it is on and due (jarvis_checkin_list.tick).

    Imported here, not at the top, for jobs_tick's reason: a missing module is
    a counted error on the beat, never an ImportError that stops the backend.
    """
    import jarvis_checkin_list
    return jarvis_checkin_list.tick()


def sqlite_maintenance() -> None:
    """The heartbeat's housekeeping job: WAL checkpoints, `PRAGMA optimize`,
    and the `traces.db` retention cap if that database is ever there.

    Gemini's Layer 4 Optimization 4.2 (2026-10-20): "run `PRAGMA
    wal_checkpoint(PASSIVE)` + `PRAGMA optimize` during the 30-minute idle
    tick". The 30-minute idle tick IS this engine's heartbeat, so the work is
    attached here, beside the job queue ticker and for the same reason.

    NO WRITER, SO NO HUD DELTA, AND NO BLOCKED RECORD EITHER: RETIRED
    2026-10-23 (RA-5). `traces.db` has no writer in this repository or on the
    owner's live HUD, so on the owner's PC today this is a directory listing and
    nothing more. The retention cap ships HERE, in a SHIPPED module called from
    the heartbeat, not as a live-HUD delta: `jarvis_hud.py` never owned the
    store, so there was no anchor for a delta and nothing for
    tools/reconcile_live_backend.py to stage - its old `traces-retention`
    BLOCKED entry is retired, and the deploy dry run reports 0 blocked deltas.
    The cap is wired and tested so that a traces.db from an older build or a
    future writer cannot grow without bound; nothing here claims a writer
    exists. Like `jobs_tick`, it returns None: housekeeping is work, not a
    finding, and must never publish the owner's data to the apps.
    """
    try:
        import jarvis_sqlite
        jarvis_sqlite.idle_maintenance()
    except Exception:
        # Housekeeping may not take the heartbeat down: a locked database or
        # an old module must not become a counted error on every beat.
        pass



# ---- the checks between briefings (2026-12-13) ------------------------------
#
# Boss's pick from the noticing-gaps review: the morning briefing is the one
# time Atlas looks for gaps, so something that slips during the day waits until
# tomorrow. This tick looks a few times a day for the one gap the briefing
# cannot see in the morning: a DATED to-do that is still open after its time.
#
#   WHAT IT READS   the scheduler's own to-do rows (`jarvis_schedule.todos()`),
#                   on this PC. No calendar, no mail, no network, no model.
#   WHAT IT DOES    puts ONE quiet line in the daily list (`jarvis_arbiter`,
#                   want=DIGEST): no sound, no pop-up, no card. Each gap is said
#                   once (the arbiter remembers it), at most GAP_MAX_PER_DAY a
#                   day, and a line whose to-do was ticked off is taken back.
#   HOW TO TURN IT OFF  `[initiative] gap_watch = false` - the "Check for things
#                   running late" switch on both apps' Settings, or by chat.

#: The name the tick registers under, and the `source` its lines carry.
GAP_TICK = "gap-watch"

#: At most this many lines a day. Three is the arbiter's own spoken budget.
GAP_MAX_PER_DAY = 3

#: A to-do with a time went off this long ago and is still open.
GAP_LATE_AFTER_S = 2 * 3600.0

#: A to-do due today (a date with no time) is still open at this hour.
GAP_EVENING_HOUR = 17


def gap_watch_on() -> bool:
    """`[initiative] gap_watch` - ON unless it is explicitly false, read fresh
    on every beat so the switch works without a restart."""
    try:
        return _cfg("gap_watch", True) is not False
    except Exception:
        return True


def _end_of_day(now: float) -> float:
    lt = time.localtime(now)
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 23, 59, 59, 0, 0, -1))


def late_todos(todos, now: Optional[float] = None) -> list:
    """The dated to-dos still open after their time, as (ref, title, body).

    Two kinds, both the owner's own dates and nothing guessed:
      * a to-do with a TIME that went off GAP_LATE_AFTER_S ago or more and was
        not ticked off (the scheduler keeps it on the list and clears its time);
      * a to-do with a DATE that has passed, or is today and it is now past
        GAP_EVENING_HOUR.
    An undated to-do is never a gap here: the briefing has its own line for
    those (2026-12-12). Pure, so a test can drive it with a list and a clock.
    """
    import datetime as _dt
    now = time.time() if now is None else float(now)
    today = _dt.date.fromtimestamp(now)
    hour = time.localtime(now).tm_hour
    out = []
    for t in todos or []:
        if not isinstance(t, dict) or t.get("state") not in (None, "active"):
            continue
        text = " ".join(str(t.get("text") or "").split())
        if not text:
            continue
        tid = str(t.get("id") or text)
        fired = t.get("fired_at")
        if fired is not None and t.get("due") is None:
            try:
                fired = float(fired)
            except (TypeError, ValueError):
                continue
            if now - fired >= GAP_LATE_AFTER_S:
                out.append((f"todo-time:{tid}:{int(fired)}",
                            f"\"{text}\" is still on your to-do list",
                            f"It went off at {time.strftime('%H:%M', time.localtime(fired))}"
                            " and has not been ticked off."))
            continue
        raw = t.get("due_date")
        if not raw:
            continue
        try:
            due = _dt.date.fromisoformat(str(raw))
        except ValueError:
            continue
        if due < today:
            body = f"It was due on {due:%a %d %b}."
        elif due == today and hour >= GAP_EVENING_HOUR:
            body = "It was due today."
        else:
            continue
        out.append((f"todo-date:{tid}:{due.isoformat()}",
                    f"\"{text}\" is still open", body))
    return out


def gap_watch(now: Optional[float] = None, sched=None) -> None:
    """The tick: find late to-dos, hand new ones to the daily list, take back
    lines whose to-do is no longer late. Returns None on purpose - like
    `jobs_tick`, it is work rather than an inbox finding, and the owner's
    to-do text must never be published on the event bus."""
    if not gap_watch_on():
        return None
    import jarvis_arbiter as AB
    if sched is None:
        import jarvis_schedule as S
        sched = S.get()
    now = time.time() if now is None else float(now)
    found = late_todos(sched.todos(), now)
    AB.withdraw(GAP_TICK, keep=[ref for ref, _, _ in found])
    told = AB.sent_today(GAP_TICK, now)
    for ref, title, body in found:
        if told >= GAP_MAX_PER_DAY:
            break
        if AB.sent_before(GAP_TICK, ref):
            continue
        AB.deliver(GAP_TICK, title, body, kind="reminder", priority="low",
                   can_defer=True, expires=_end_of_day(now), ref=ref,
                   want=AB.DIGEST, now=now)
        told += 1
    return None


#: The same finding from the same check is not filed again while an earlier
#: copy is still unread, nor within this long of the last copy (the
#: noticing-gaps review, 2026-12-12): a problem that lasts all day was filed
#: every 30 minutes, which is a nag, not a notice.
REPEAT_AFTER_S = 12 * 3600.0

#: At most this many findings are kept in memory. The oldest READ ones go
#: first; an unread finding is never dropped to make room.
MAX_KEPT = 200

#: What `drain()` mirrors onto a row, from a finding a check filed. `level` is
#: the one the HUD styles on; a finding that names none is a note, so it is
#: still drawn rather than dropped.
DEFAULT_LEVEL = "note"


def _mirrored(row: dict) -> dict:
    """`row` with `level`, `check` and `message` FLAT on it, for the HUD card.

    WHY THIS EXISTS, in one line: the page reads those three off the row
    (jarvis_hud.html:2591-2595), `file()` nests the finding one level down
    under "finding", and a finding that is served and never drawn looks
    exactly like a Jarvis that noticed nothing. Both shapes are kept: the
    nested `finding` is untouched, so every reader that already used it is
    unaffected, and `_ENGINE.drain()` rows simply carry the same thing twice.

    WHAT IS MIRRORED, AND WHAT IS FILLED IN (there is a difference):
      * `level` and `message` are the finding's own, when it is a dict and
        has them. `message` also accepts `text`, which is the key the
        existing tests file findings under. A finding with no level is
        `note`; a finding with no words at all gets "" and is still drawn,
        which is more honest than vanishing.
      * `check` falls back to the row's own `source` - the name the check
        registered under (`file(source, finding)`), which is precisely what
        the page prints in that slot. Nothing is invented for it.
      * a finding that is not a dict (a check may file a plain string, and
        this module's own suite does) reads as its own message.

    NO NEW EXPOSURE: the words were already on the row under `finding`, and
    /api/initiative already served that. This only stops the page having to
    guess where to look.
    """
    out = dict(row)
    finding = out.get("finding")
    if isinstance(finding, dict):
        level = finding.get("level")
        check = finding.get("check")
        message = finding.get("message")
        if message is None:
            message = finding.get("text")
    else:
        level = check = None
        message = finding if isinstance(finding, str) else None
    out["level"] = str(level) if level else DEFAULT_LEVEL
    out["check"] = str(check) if check else str(out.get("source") or "")
    out["message"] = "" if message is None else str(message)
    return out


# --------------------------------------------------------------------------
#   One short headline per notice (the owner's ask of 2026-12-23)
# --------------------------------------------------------------------------
# A notice used to reach the apps as one long paragraph, which in the HUD was
# tall enough to push the chat box off the screen. The limit is HERE, on the
# way out (`drain`), so every sender is covered: `message` is a short headline
# and `detail` is a list of short lines the apps show only when asked. What a
# check filed (`finding`) is left exactly as it was.
HEADLINE_MAX = 100
DETAIL_LINES = 20
DETAIL_CHARS = 200


def _detail_of(finding) -> str:
    return str(finding.get("detail") or "") if isinstance(finding, dict) else ""


def _clip(text: str, limit: int) -> str:
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    cut = text[:limit - 1]
    if " " in cut[limit // 2:]:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:.") + "\u2026"


def _lines(value) -> list:
    """A sender's text as separate lines: a list as it is, a string split on
    new lines and on "; ", and a long line on its sentence ends."""
    if value is None:
        return []
    parts = value if isinstance(value, (list, tuple)) else str(value).split("\n")
    out = []
    for part in parts:
        for piece in str(part).split("; "):
            piece = " ".join(piece.split())
            while len(piece) > DETAIL_CHARS:
                end = piece.rfind(". ", 0, DETAIL_CHARS)
                if end < 0:
                    end = piece.rfind(" ", 0, DETAIL_CHARS)
                end = DETAIL_CHARS - 1 if end <= 0 else end
                out.append(piece[:end + 1].strip())
                piece = piece[end + 1:].strip()
            if piece:
                out.append(piece)
    return out


def _capped(lines: list) -> list:
    if len(lines) <= DETAIL_LINES:
        return lines
    keep = lines[:DETAIL_LINES - 1]
    return keep + [f"and {len(lines) - len(keep)} more"]


def _shaped(row: dict) -> dict:
    """A mirrored row with `message` cut to a headline and `detail` filled in."""
    finding = row.get("finding")
    given = finding.get("detail") if isinstance(finding, dict) else None
    full = row.get("message") or ""
    first = _lines(full)
    headline = _clip(first[0], HEADLINE_MAX) if first else ""
    detail = _lines(given)
    if not detail and first and (len(first) > 1 or headline != " ".join(full.split())):
        detail = first
    row["message"] = headline
    row["detail"] = detail
    return row


def _grouped(rows: list) -> list:
    """Repeated notes from one check become ONE row: the newest headline, with
    the earlier ones kept in its detail. Alerts are never folded away."""
    out, at = [], {}
    for row in rows:
        row = _shaped(row)
        key = (row.get("source"), row.get("check"))
        if row.get("level") == "alert" or not row["message"]:
            row["detail"] = _capped(row["detail"])
            out.append(row)
            continue
        if key in at:
            old = out[at[key]]
            earlier = old["detail"] or [old["message"]]
            newer = row["detail"] or [row["message"]]
            row["detail"] = newer + [x for x in earlier if x not in newer]
            row["updates"] = old.get("updates", 1) + 1
            out[at[key]] = row
        else:
            at[key] = len(out)
            out.append(row)
    for row in out:
        row["detail"] = _capped(row["detail"])
    return out


class Engine:
    """Runs registered checks on a heartbeat and collects what they find."""

    def __init__(self, heartbeat_minutes: float = 30.0, enabled: bool = True) -> None:
        self.heartbeat = max(1.0, float(heartbeat_minutes)) * 60.0
        self.enabled = bool(enabled)
        self.checks: list = []
        self.findings: list = []
        # A running total, never decremented. The doorbell announces this,
        # not the unseen COUNT - see file()'s comment for why the count is
        # the wrong thing to key a change-feed on.
        self._filed_total = 0
        self.beats = 0
        self.errors = 0
        # Repeats of a finding that beat() did not file again (REPEAT_AFTER_S).
        self.repeats_held = 0
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._lock = threading.RLock()
        # The wake pre-warm (2026-10-18): one warm per wake, never two at
        # once, and the clock fields move only in the running loop - so a
        # test can drive clock_tick() by hand.
        self._warm_lock = threading.Lock()
        self._last_warm_at = 0.0
        self._last_clock = 0.0
        self.wake_warms = 0
        self.last_wake: dict = {}

    # ---- registration ------------------------------------------------------

    def register(self, name: str, fn: Callable) -> "Engine":
        with self._lock:
            self.checks.append((str(name), fn))
        return self

    # ---- running -----------------------------------------------------------

    def start(self) -> "Engine":
        if not self.enabled or (self._thread and self._thread.is_alive()):
            return self
        self._attach_jobs_ticker()
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="jarvis-initiative",
                                        daemon=True)
        self._thread.start()
        return self

    def _attach_jobs_ticker(self) -> None:
        """Make the heartbeat also run the background job queue. Once.

        THE DEFECT THIS CLOSES (2026-10-15): `jarvis_jobs.run_due()` - the
        function that runs every due job, and so the whole of "Jobs that keep
        going after the chat ends" - had ZERO production call sites. The
        suites called it directly, which is the right way to test the function
        and exactly why the missing caller was invisible: every check passed
        and no queued job ever ran on the owner's PC.

        WHY register() AND NOT A THREAD OR A TIMER OF ITS OWN. This engine's
        heartbeat is the clock the HUD already starts; a second one would be a
        second source of "when". `register()` is the engine's own plug-in
        point, and a tick that returns None is exactly a check that finds
        nothing - it cannot file an inbox row.

        WHY HERE AND NOT IN build_from_config(). Two reasons, both about not
        breaking something that is pinned:
          * `build_from_config()`'s check list is the engine's own
            observations, and `test_rebuilt.py`'s
            `test_the_factory_arms_exactly_one_check_and_it_is_the_pump_watch`
            pins it to exactly [BUILTIN_CHECK]. Running the queue is not an
            observation; it is work.
          * a queue only needs a clock once the clock is RUNNING, so the
            honest place to attach it is the call that starts the heartbeat.
        The price, said plainly: `status()["checks"]` reads 1 on a built
        engine and 4 once it is started (the job queue, database upkeep and
        the check-in list; 2026-12-12), and the phone's Findings note counts
        what the heartbeat actually runs.
        """
        with self._lock:
            if any(name == JOBS_TICK for name, _ in self.checks):
                return
        self.register(JOBS_TICK, jobs_tick)
        # Optimization 4.2 (2026-10-20): the same 30-minute beat folds WAL
        # files down and caps traces.db. Registered after the queue ticker, in
        # the same call, because both are the heartbeat's WORK rather than its
        # observations - see this method's docstring for the two reasons.
        with self._lock:
            if any(name == MAINTENANCE_TICK for name, _ in self.checks):
                return
        self.register(MAINTENANCE_TICK, sqlite_maintenance)
        with self._lock:
            if any(name == PR_WORKER_TICK for name, _ in self.checks):
                return
        self.register(PR_WORKER_TICK, pr_worker_tick)
        # The checks between briefings (2026-12-13): work on the same beat, so
        # registered here too. It reads its own switch on every beat, so it is
        # registered whether or not the switch is on.
        with self._lock:
            if any(name == GAP_TICK for name, _ in self.checks):
                return
        self.register(GAP_TICK, gap_watch)
        # The check-in list (2026-12-12): the owner's own list, off by default.
        with self._lock:
            if any(name == CHECKIN_TICK for name, _ in self.checks):
                return
        self.register(CHECKIN_TICK, checkin_tick)

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        t = self._thread
        if t and t.is_alive():
            t.join(timeout)

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    # ---- waking the everyday model (2026-10-18, Spotlight 4) --------------

    def _wake_out(self, warmed: bool, reason: str, at: float) -> dict:
        out = {"warmed": bool(warmed), "reason": str(reason), "at": float(at)}
        with self._lock:
            self.last_wake = dict(out)
        return out

    def warm_on_wake(self, now=None, *, last=None, warm=None, enabled=None,
                     standby=None) -> dict:
        """Load the everyday model ONCE after a wake/clock jump.

        `last` is the previous clock read; a jump of at most WAKE_JUMP_S is
        not a wake. `warm` is `jarvis_agent.warm_everyday` (injectable for
        the tests), `enabled` is `[initiative] warm_on_wake` (read fresh when
        not given) and `standby` is `_on_standby`. Idempotent: one warm per
        wake, and a non-blocking lock means two ticks can never load twice.
        Never raises - a failure comes back as a plain sentence, not a
        traceback that could kill the heartbeat.
        """
        at = time.time() if now is None else float(now)
        if enabled is None:
            enabled = warm_on_wake_on()
        if not enabled:
            return self._wake_out(False, "off ([initiative] warm_on_wake = false)", at)
        if last is not None and at - float(last) <= WAKE_JUMP_S:
            return self._wake_out(False, "no wake or clock jump", at)
        if self._last_warm_at and at - self._last_warm_at <= WAKE_JUMP_S:
            return self._wake_out(False, "this wake was already warmed", at)
        if (standby or _on_standby)():
            return self._wake_out(False, "Jarvis is on Standby, so nothing was loaded", at)
        if not self._warm_lock.acquire(blocking=False):
            return self._wake_out(False, "another warm-up is already loading", at)
        try:
            self._last_warm_at = at
            if warm is None:
                def warm():
                    import jarvis_agent
                    return jarvis_agent.warm_everyday()
            if bool(warm()):
                self.wake_warms += 1
                return self._wake_out(True, "the everyday model is loading now", at)
            return self._wake_out(False, "the warm-up did not load the model", at)
        except Exception as exc:
            return self._wake_out(False, f"the warm-up failed ({type(exc).__name__})", at)
        finally:
            self._warm_lock.release()

    def clock_tick(self, now=None) -> dict:
        """The running loop's clock read: notice a slept-past gap, warm once.

        A gap over WAKE_JUMP_S between two reads is the PC having slept: the
        same call `jarvis_live` makes with SLEEP_GAP_S for its own loop. A
        test passes `now` to drive it without waiting.
        """
        at = time.time() if now is None else float(now)
        with self._lock:
            last = self._last_clock
            self._last_clock = at
        if last and at - last > WAKE_JUMP_S:
            return self.warm_on_wake(at, last=last)
        return self._wake_out(False, "no wake or clock jump", at)

    def beat(self) -> list:
        """One pass over the checks. Returns what was newly found.

        Separate from the thread so a test can drive it without waiting half
        an hour, and so a check can be exercised on demand.
        """
        new = []
        with self._lock:
            checks = list(self.checks)
        for name, fn in checks:
            try:
                got = fn()
            except Exception:
                # A check that throws must not stop the others or kill the
                # heartbeat. Counted so a permanently broken check is visible
                # in status() rather than merely silent.
                self.errors += 1
                continue
            if not got:
                continue
            for item in (got if isinstance(got, list) else [got]):
                if self._is_repeat(name, item):
                    self.repeats_held += 1
                    continue
                new.append(self.file(name, item))
        self.beats += 1
        return new

    def _is_repeat(self, source: str, finding, now: Optional[float] = None) -> bool:
        """Has this check already filed these same words, and is that copy
        still unread or younger than REPEAT_AFTER_S?

        Only the heartbeat's own loop asks this, so a direct `file()` call
        (a report of something that just happened) is never held back. The
        match is on the check's name and the finding's mirrored words, the
        same three keys the apps draw, so a finding that changes its words
        ("2 jobs stuck" -> "3 jobs stuck") is news and is filed."""
        at = time.time() if now is None else float(now)
        probe = _mirrored({"source": str(source), "finding": finding})
        key = (probe["check"], probe["level"], probe["message"], _detail_of(finding))
        with self._lock:
            for row in reversed(self.findings):
                if row.get("source") != str(source):
                    continue
                old = _mirrored(row)
                if (old["check"], old["level"], old["message"],
                        _detail_of(row.get("finding"))) != key:
                    continue
                if not row.get("seen") or at - float(row.get("at") or 0) < REPEAT_AFTER_S:
                    return True
                return False
        return False

    @property
    def heartbeat_minutes(self) -> float:
        """jarvis_hud.py:2242 prints `{_ENGINE.heartbeat_minutes:g}`."""
        return self.heartbeat / 60.0

    @property
    def watchers(self) -> list:
        """jarvis_hud.py:2243 prints `len(_ENGINE.watchers)`. Same list as
        `checks`; the HUD's name for it, kept so the banner works."""
        return self.checks

    def drain(self) -> list:
        """Unseen findings, marked seen. jarvis_hud.py:3211 is the caller.

        Read-and-clear in one call, under one lock, because two calls would
        let a finding filed between them be marked seen without being
        returned - lost silently, which for an inbox is the worst failure.

        EVERY ROW CARRIES THE FINDING BOTH WAYS (2026-10-15). `finding` stays
        exactly what the check filed, one level down, unchanged - every
        existing reader reads it there - and the same row also carries
        `level`, `check` and `message` FLAT, which is where the HUD's card
        reads them (jarvis_hud.html:2591-2595). See `_mirrored` for what is
        mirrored and what is filled in, and the module docstring for why the
        fix is here rather than in the vendored page.
        """
        with self._lock:
            out = _grouped([_mirrored(f) for f in self.findings if not f["seen"]])
            for f in self.findings:
                f["seen"] = True
        return out

    def file(self, source: str, finding) -> dict:
        """Record something noticed. Announces a COUNT, never the content.

        The finding's text came from reading something - a mailbox, a page, a
        file - and `[privacy] never_leaves_device` covers all three. The event
        bus reaches a lock screen, so the doorbell carries how many, not what.

        TWO BUGS, both in how this told jarvis_events about itself, neither
        in what it stored - self.findings and drain() were never wrong.

        ONE: `note()` was called with no `announce_first`. It is a REPORT,
        not a poller's observation - something just happened - and
        jarvis_events.Bus.note()'s own docstring names this exact call as the
        example: without the flag, the first finding filed after every
        restart raised no event at all, because the bus had never seen the
        key "findings" and treated the sighting as a baseline. The row was
        still stored and still in drain()'s output - only the doorbell was
        silent, for the one finding a restarted Jarvis most needs to surface.

        TWO: the value announced was the UNSEEN count, and that count is not
        monotonic - mark_seen() lowers it without calling note(), so nothing
        re-baselines when it does. A fresh finding that happens to bring the
        unseen count back to a number already announced compares equal under
        note()'s dedupe and is swallowed: file A (2 unseen, announced) ->
        owner reads A (1 unseen, no event, nothing to re-baseline against) ->
        file B, a finding nobody has heard of (2 unseen again) -> dropped,
        because 2 == the last value note() saw for this key. `_filed_total`
        fixes it by never going backwards; the unseen COUNT for a human to
        read is still carried in `extra`, unchanged.
        """
        with self._lock:
            # The id is built INSIDE the lock. Outside it, len(self.findings)
            # was read before the append, so eight threads filing at once
            # produced duplicate ids - and mark_seen(one id) then marked two
            # rows, one of which nobody had read.
            row = {"id": f"f{int(time.time()*1000)}{len(self.findings)}",
                   "source": str(source), "at": time.time(),
                   "finding": finding, "seen": False}
            self.findings.append(row)
            self._trim()
            self._filed_total += 1
            total = self._filed_total
            n = len([f for f in self.findings if not f["seen"]])
        try:
            import jarvis_events
            jarvis_events.BUS.note("findings", total, "finding",
                                   extra={"count": n}, announce_first=True)
        except Exception:
            pass
        return row

    def _trim(self) -> None:
        """Keep at most MAX_KEPT findings, dropping the oldest READ ones.
        Called under the lock. An unread finding is never dropped: losing one
        silently is the worst thing an inbox can do."""
        extra = len(self.findings) - MAX_KEPT
        if extra <= 0:
            return
        keep = []
        for row in self.findings:
            if extra > 0 and row.get("seen"):
                extra -= 1
                continue
            keep.append(row)
        self.findings[:] = keep

    def inbox(self, unseen_only: bool = False) -> list:
        with self._lock:
            return [dict(f) for f in self.findings
                    if not (unseen_only and f["seen"])]

    def mark_seen(self, ids: Optional[list] = None) -> int:
        """Mark findings read. Reading is not approving - nothing here acts."""
        with self._lock:
            n = 0
            for f in self.findings:
                if ids is None or f["id"] in ids:
                    if not f["seen"]:
                        f["seen"] = True
                        n += 1
            return n

    def _run(self) -> None:
        # The first beat is immediate, as it always was; after that the wait
        # is cut into WAKE_POLL_S slices so a wake is noticed within half a
        # minute instead of at the next (30-minute) beat.
        self._last_clock = time.time()
        next_beat = self._last_clock + self.heartbeat
        while not self._stop.is_set():
            try:
                self.beat()
            except Exception:
                pass
            # The beat's own work is not a sleep: a job that runs for more than
            # WAKE_JUMP_S must not read as the PC having slept.
            with self._lock:
                self._last_clock = time.time()
            left = next_beat - time.time()
            self._stop.wait(max(0.05, min(WAKE_POLL_S, left)))
            if self._stop.is_set():
                return
            self.clock_tick()
            now = time.time()
            if now >= next_beat:
                next_beat = now + self.heartbeat

    def status(self) -> dict:
        with self._lock:
            # The caveat is carried at EVERY count, not only at zero: the one
            # check above is not the list that was lost, and a reader who sees
            # `checks: 1` must not think the original list was recovered.
            note = ("the original check list is not recoverable, see the "
                    "module docstring")
            return {"enabled": self.enabled, "running": self.running,
                    "heartbeat_minutes": round(self.heartbeat / 60, 1),
                    "checks": len(self.checks), "beats": self.beats,
                    "errors": self.errors, "findings": len(self.findings),
                    "repeats_held": self.repeats_held,
                    "unseen": len([f for f in self.findings if not f["seen"]]),
                    "note": ("no checks are registered - " + note)
                            if not self.checks else note}


def build_from_config() -> Engine:
    """The engine the HUD starts. Never raises: a bad config must not stop
    the backend booting, and `enabled=false` is a legitimate answer.

    It also registers this module's ONE check - the events-pump watch
    (`pump_watch`), explained in the module docstring. Registered HERE rather
    than in the HUD because this is the call the HUD makes
    (jarvis_hud.py:6027) and the write scope of the change that wired it, and
    because nothing had ever registered anything: the audit measured
    `status()["checks"]` as 0 on every boot.
    """
    try:
        beats = float(_cfg("heartbeat_minutes", 30) or 30)
    except (TypeError, ValueError):
        beats = 30.0
    eng = Engine(heartbeat_minutes=beats, enabled=bool(_cfg("enabled", True)))
    eng.register(BUILTIN_CHECK, pump_watch())
    return eng
