"""A pause/stop/inject-note signal store for a running plan.

docs/AUTONOMY-PROPOSALS.md section 3d: "The run loop already has a
checkpoint: jarvis_ui_control.run(), jarvis_android_control.run(), and
jarvis_browser_control.run() all re-verify the live target before every
step. That is exactly where a control signal is checked too - no new
architecture, one more read at a point that already exists in all three
loops." This module is that one more read.

It is deliberately not imported by any of those three modules. Every one
of them already has a real, working pattern for something a caller must
supply but the module itself cannot know: `announce(text)`, injected as a
plain callback, never imported. This module follows the same shape - a
new `checkpoint()` parameter on each `run()`, which a caller wires to
`lambda: jarvis_task_control.checkpoint(task_id)`. Importing this module
from all three would be the first cross-module dependency any of them
has ever had, for no benefit `announce`'s own pattern does not already
give for free.

HOW A CLIENT REACHES IT (task-control.patch)

`POST /api/task/pause|resume|stop|note` and `POST /api/pending/<id>/amend`
are real routes now, added to jarvis_hud.py by `backend/task-control.patch`.
The patch is only a doorway: every decision about what those five do lives
in `handle_post()` below, where it can be tested without the HTTP server.
The names are the ones both clients were already calling, so neither client
had to change its address.

WHAT EACH ONE MEANS - in plain words, because the owner reads these

    stop      Stop what is running, at its next step. Steps already done
              stay done. Also forgets a paused task. Needs no approval card:
              stopping is the safe direction, the same way Deny is.
    pause     Stop at the next step, but remember the steps that did not run.
              No approval card either.
    resume    Does NOT just carry on. It raises an approval card through
              jarvis_gate, listing every step that is left, in full. Nothing
              runs until that card is answered - or, if the owner's own tier
              for that action is "auto", until the gate says so, exactly as
              for the original run. docs/AUTONOMY-PROPOSALS.md section 3d:
              "Resuming a pause is one explicit 'continue' decision."
    note      A sentence for what runs next. Handed to the model when the
              current step finishes, or shown on the resume card. It never
              changes a step that was approved and never approves anything.
    amend     A note on ONE waiting approval card. The card is not changed,
              approved or denied. The note travels with the owner's decision:
              when that card is answered, the model reads it with the answer.

The run() loops still import nothing from here. jarvis_agent.py is the
caller: it registers a running task with begin()/end(), hands each run() a
`checkpoint` lambda, and records a paused plan with remember_paused().

SURVIVING A RESTART OR A CRASH (2026-12-23, the owner's ask). The signals,
notes and Recent list are still in memory only. The one thing kept on disk is
a paused or running SCREEN plan (control_computer, control_phone,
browser_control - the three in _SAVED_MODULES), so a crash, a restart or a
power cut does not lose it:

  * it is sealed (AES-256-GCM, the key in Windows Credential Manager), because
    a plan can hold text that would be typed; with no key available nothing is
    written and the task is kept in memory only, as before;
  * a plan that was running when Jarvis stopped comes back PAUSED, never
    running, and its resume card says the step in progress may already have
    happened;
  * nothing about approval changes: Resume still raises a card listing every
    remaining step, and only a person's yes continues it.

A dropped connection between an app and the PC does not stop a running plan at
all (the plan runs on the PC); the app sees it on reconnect.
"""
from __future__ import annotations

import collections
import dataclasses
import importlib
import json
import os
import re
import secrets
import threading
import sys
import time
from pathlib import Path
from typing import Callable, Optional

_lock = threading.Lock()
_signals: dict = {}   # task_id -> "pause" | "stop"
_notes: dict = {}     # task_id -> most recently queued free-text note

_VALID_ACTIONS = ("pause", "stop")


def request(task_id: str, action: str) -> None:
    """Ask a running task to pause or stop at its next checkpoint.

    Raises on an unrecognised action rather than silently storing garbage
    that `checkpoint()` would then have to make sense of - the same
    reasoning jarvis_ui_control.Step's fixed `action` vocabulary uses.
    """
    if action not in _VALID_ACTIONS:
        raise ValueError(f"action must be one of {_VALID_ACTIONS}, got {action!r}")
    with _lock:
        _signals[task_id] = action
        run = _running.get(task_id)
        if run is not None:
            # Kept on the run itself: checkpoint() spends the signal, and the
            # Recent list still has to say "stopped" once the run ends.
            run["asked"] = action


def checkpoint(task_id: Optional[str]) -> Optional[str]:
    """Take the pending signal for a task, or None.

    **This CONSUMES the signal.** Reading it is what acting on it looks
    like, and a signal that has been acted on is spent. That is not a
    convenience; it is the only thing standing between this module and a
    permanently stuck task, and it was missing:

        Pause a task. The run loop reads "pause" and stops. Press
        continue, which starts a FRESH run() against the same id. Its
        very first checkpoint reads the same "pause" still sitting here
        and stops again. And again. Forever - and so does any later task
        that happens to reuse the id.

    `clear()` was written for exactly this and had no caller anywhere
    outside its own tests; none of the three run() loops could call it if
    it wanted to, because they are handed a zero-argument callback and
    have no idea what a task id is (see the module doc on why that is the
    right shape). Taking the signal on read is the fix that needs no new
    plumbing in any of them.

    A `stop` is consumed the same way a `pause` is. The run loop returns
    immediately on either, so neither is read twice inside one run, and a
    stop that outlived its run must not stop the next one.

    `None` in, `None` out - a caller with no task_id yet (nothing to pause
    or stop against) gets exactly the "no signal" answer, never a
    KeyError, so `checkpoint=lambda: jarvis_task_control.checkpoint(tid)`
    is safe to wire even when `tid` might be `None`.
    """
    if task_id is None:
        return None
    with _lock:
        return _signals.pop(task_id, None)


def peek(task_id: Optional[str]) -> Optional[str]:
    """The pending signal for a task WITHOUT consuming it.

    For a caller that wants to show whether a pause is still waiting to be
    picked up - a status route, a test - rather than act on it. Never wire
    a run() loop's `checkpoint` to this: the loop reading a signal is what
    spends it, and a loop that peeked would stop on the same pause every
    time it ran. See `checkpoint()`.
    """
    if task_id is None:
        return None
    with _lock:
        return _signals.get(task_id)


def clear(task_id: str) -> None:
    """Drop a task's signal and any queued note.

    Two real uses, now that `checkpoint()` consumes the signal itself:

    - the owner cancels a Pause they asked for BEFORE the run loop has
      reached its next checkpoint, so there is a signal sitting here that
      nothing will ever take; and
    - a task ends, and its queued note should not be handed to whatever
      next reuses the id.

    Notes are not consumed on read - `pending_note()` is a read, by
    design, because the note is meant to survive until whatever builds the
    next proposal picks it up - so this is the only thing that drops one.
    """
    with _lock:
        _signals.pop(task_id, None)
        _notes.pop(task_id, None)


def inject_note(task_id: str, note: str) -> None:
    """Queue a free-text note against a running task.

    Per docs/AUTONOMY-PROPOSALS.md section 3b/3d: this never touches the
    plan currently running - those steps finish exactly as approved. The
    note sits here for whatever builds the *next* proposal to read back
    with pending_note(), the same amend-not-splice rule Section 1 states
    for every other decision in this project.
    """
    with _lock:
        _notes[task_id] = note


def pending_note(task_id: str) -> Optional[str]:
    """The most recently queued note for a task, or None."""
    with _lock:
        return _notes.get(task_id)



# ==========================================================================
#   task-control.patch: the running task, the paused task, and the routes
# ==========================================================================
#
# Everything below is what the five HTTP routes do. jarvis_hud.py only parses
# the request and calls handle_post(); none of the RULES live there.

#: The longest note kept, in characters. A note is a sentence or two for the
#: model, not a document - and a bound stops one request growing memory.
MAX_NOTE_CHARS = 1000

#: Approval-card notes kept at once. The oldest is dropped past this. There
#: is only ever a handful of cards waiting; this is a ceiling, not a target.
_MAX_AMENDS = 64

#: A paused plan older than this is forgotten. Its steps were checked against
#: the screen as it was when it paused; after an hour that picture is stale,
#: and "continue" should be a fresh request, not a resumption.
PAUSED_TTL_SECONDS = 3600

_running: dict = {}        # task_id -> {"tool": str, "started": float}
_paused: dict = {}         # at most one entry: task_id -> record (see remember_paused)
_amends: "collections.OrderedDict" = collections.OrderedDict()  # approval id -> note
_resuming: dict = {}       # at most one entry: task_id -> {"since": float}
_last_result: dict = {}    # what the last resumed run did, for GET /api/task
_log = collections.deque(maxlen=50)


def _clean_note(raw) -> Optional[str]:
    """A note as it will be stored, or None if there is nothing in it.

    Control characters are dropped (newlines and tabs kept): this text is
    read back to a model and printed on a card, and a stray escape sequence
    is noise in both. Cut at MAX_NOTE_CHARS rather than refused, so a long
    paste keeps its first part instead of vanishing.
    """
    if not isinstance(raw, str):
        return None
    text = "".join(ch for ch in raw if ch in "\n\t" or ch >= " ").strip()
    if not text:
        return None
    return text[:MAX_NOTE_CHARS]


def _audit(what: str, detail: dict) -> None:
    """One line in the owner's audit log, and one in the in-memory history.

    Never the note text: jarvis_framework.audit_log writes a plain file, and
    a note can say anything. Its length is enough to show one was sent.
    """
    entry = {"at": time.time(), "what": what}
    entry.update(detail)
    with _lock:
        _log.append(entry)
    try:
        import jarvis_framework
        jarvis_framework.audit_log("task." + what, detail)
    except Exception:
        pass


def _set_activity(state: str, detail: str = "") -> None:
    """Report a change through the one event bus. Best-effort."""
    try:
        import jarvis_events
        jarvis_events.set_activity(state, detail)
    except Exception:
        pass


# ---- keeping paused and running screen plans on disk (2026-12-23) -------------

#: The only plan modules whose plans are saved: the three screen planners,
#: whose plan is a plain dataclass of steps that re-checks its target before
#: each one. A chatbot or support session is a live browser session and cannot
#: be rebuilt from a file.
_SAVED_MODULES = ("jarvis_ui_control", "jarvis_android_control", "jarvis_browser_control")

#: A saved plan not touched for this long is dropped when Jarvis next starts.
SAVED_MAX_AGE_SECONDS = 24 * 3600

SAVED_ENV = "JARVIS_PAUSED_TASKS"
KEY_TARGET = "EpicJarvis:paused-tasks-key"
_SAVED_AAD = b"jarvis-paused-tasks-v1"

_save_lock = threading.RLock()
_restored = False
_key_provider: Optional[Callable[[], bytes]] = None     # tests set this
_not_saved_why = ""


def saved_path() -> Path:
    env = os.environ.get(SAVED_ENV)
    if env:
        return Path(env)
    for name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
        if os.environ.get(name):
            return Path(os.path.expanduser(os.environ[name])) / "paused-tasks.bin"
    try:
        import jarvis_framework
        return Path(jarvis_framework.CONFIG_DIR) / "paused-tasks.bin"
    except Exception:
        return Path(os.path.expanduser("~")) / ".openjarvis" / "paused-tasks.bin"


def _cipher():
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if _key_provider is not None:
        key = _key_provider()
    else:
        from jarvis_chat_log import CredentialKey
        key = CredentialKey(KEY_TARGET)()
    return AESGCM(bytes(key))


def _plan_dict(plan) -> Optional[dict]:
    try:
        if not dataclasses.is_dataclass(plan) or not getattr(plan, "steps", None):
            return None
        out = dataclasses.asdict(plan)
        json.dumps(out)
        return out
    except Exception:
        return None


def _build_plan(module, saved: dict):
    fields = {f.name for f in dataclasses.fields(module.Plan)}
    step_fields = {f.name for f in dataclasses.fields(module.Step)}
    data = {k: v for k, v in saved.items() if k in fields}
    data["steps"] = [module.Step(**{k: v for k, v in s.items() if k in step_fields})
                     for s in saved.get("steps") or []]
    return module.Plan(**data)


def _save() -> None:
    """Write what is paused and running, sealed. Never raises: a task must not
    fail because its copy could not be written."""
    global _not_saved_why
    with _save_lock:
        try:
            with _lock:
                paused_out = [dict(rec, id=tid) for tid, rec in _paused.items()]
                running_out = [dict(run["save"], id=tid, step=run.get("step"),
                                    at=time.time())
                               for tid, run in _running.items() if run.get("save")]

            def plain(rec):
                if rec.get("module") not in _SAVED_MODULES:
                    return None
                plan = rec.get("saved_plan") or _plan_dict(rec.get("plan"))
                if plan is None:
                    return None
                out = {k: v for k, v in rec.items() if k not in ("plan", "saved_plan")}
                out["plan"] = plan
                return out

            doc = {"paused": [x for x in map(plain, paused_out) if x],
                   "running": [x for x in map(plain, running_out) if x]}
            path = saved_path()
            if not doc["paused"] and not doc["running"]:
                if path.exists():
                    path.unlink()
                return
            aead = _cipher()
            nonce = secrets.token_bytes(12)
            blob = nonce + aead.encrypt(nonce, json.dumps(doc).encode("utf-8"), _SAVED_AAD)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(blob)
            os.replace(tmp, path)
            _not_saved_why = ""
        except Exception as exc:
            _not_saved_why = f"{type(exc).__name__}: {exc}"[:200]


def not_saved_reason() -> str:
    """Why the last save failed, or "" (used by the tests and the audit log)."""
    return _not_saved_why


def restore() -> None:
    """Once per process: bring back what the last run left on disk. A plan that
    was RUNNING comes back paused and marked interrupted - it is never carried
    on. Never raises; an unreadable file is left alone."""
    global _restored
    with _save_lock:
        if _restored:
            return
        _restored = True
        try:
            path = saved_path()
            if not path.is_file():
                return
            blob = path.read_bytes()
            aead = _cipher()
            doc = json.loads(aead.decrypt(blob[:12], blob[12:], _SAVED_AAD))
        except Exception as exc:
            _audit("restore_failed", {"error": type(exc).__name__})
            return
        now = time.time()
        found = []
        for kind in ("paused", "running"):
            for rec in doc.get(kind) or []:
                try:
                    if (rec["module"] not in _SAVED_MODULES
                            or now - float(rec["at"]) > SAVED_MAX_AGE_SECONDS):
                        continue
                    steps = rec["plan"]["steps"]
                    out = {"tool": str(rec["tool"]), "action": str(rec["action"]),
                           "module": rec["module"], "plan": None,
                           "saved_plan": dict(rec["plan"]), "at": now,
                           "restored": True, "interrupted": kind == "running",
                           "not_run": int(rec.get("not_run") or 0),
                           "done": int(rec.get("done") or 0)}
                    if kind == "running":
                        step = rec.get("step")
                        first = step - 1 if isinstance(step, int) and 0 < step <= len(steps) else 0
                        out["saved_plan"]["steps"] = steps[first:]
                        out["done"] = first
                        out["not_run"] = len(steps) - first
                    else:
                        out["interrupted"] = bool(rec.get("interrupted"))
                    if out["not_run"] <= 0:
                        continue
                    found.append((float(rec["at"]), str(rec["id"]), out))
                except Exception:
                    continue
        if found:
            # One paused task at a time, the newest (see remember_paused).
            _, tid, out = max(found, key=lambda f: f[0])
            with _lock:
                if not _paused:
                    _paused[tid] = out
            _audit("restored", {"task": tid, "interrupted": out["interrupted"]})
        _save()


def remember_running(task_id: str, *, tool: str, action: str, module: str, plan) -> None:
    """Keep a copy of a running plan, so a crash leaves something to resume."""
    restore()
    saved = _plan_dict(plan)
    if saved is None or module not in _SAVED_MODULES:
        return
    with _lock:
        run = _running.get(task_id)
        if run is None:
            return
        run["save"] = {"tool": str(tool), "action": str(action), "module": str(module),
                       "saved_plan": saved}
    _save()


def new_task_id() -> str:
    return "task_" + secrets.token_hex(6)


def begin(task_id: str, tool: str) -> None:
    """A multi-step plan has been approved and is starting to run."""
    restore()
    with _lock:
        _running[task_id] = {"tool": str(tool), "started": time.time()}


def end(task_id: str) -> None:
    """That plan's run() returned, however it ended.

    A pause or stop that arrived after its last checkpoint is spent here: it
    was meant for this run, and must not land on whatever reuses the id.
    The task's note is NOT dropped - take_note() is how it is picked up.

    The run is also written into the Recent list (`history()`), with how it
    ended if `record_result()` was told, else "ended".
    """
    now = time.time()
    with _lock:
        run = _running.pop(task_id, None)
        _signals.pop(task_id, None)
        if run is not None:
            _history.append(_finished(task_id, run, now))
    if run is not None and run.get("save"):
        _save()


def running() -> list:
    """Running plans: id, tool and start time only - the same three keys this
    has always given (the desktop's screen-work line reads them). Step
    timings stay inside this module; `now_items()` is where they are used."""
    with _lock:
        return [{"id": k, "tool": v["tool"], "started": v["started"]}
                for k, v in _running.items()]


# ---- task progress: steps, time left, the Recent list (2026-12-15) -----------
# The owner asked to see what Atlas is doing, when it will be done, and the
# tasks it did lately with "see more" for each. Three facts make that possible
# without adding anything a plan's run() has to do:
#
#   * how many steps the approved plan has (`set_plan`, from the agent, which
#     holds the plan object);
#   * which step it is on, read from the "Step i/n: ..." line every task module
#     already says before each step (`observe`, wrapped around `announce`);
#   * how the run ended (`record_result`, from the result dict run() returns).
#
# Kept in memory only, like the rest of this module (see the module doc): a
# restart forgets the Recent list. Background jobs, which do keep a record on
# disk, are read from the job queue at answer time instead.
#
# What a Recent entry may hold is the same as what the progress box may show:
# fixed words and numbers. The step line is kept only when it matches the
# exact shape the three task modules build from their fixed word lists - a
# line with anything else in it (a typed text, an address, a window title)
# keeps its numbers and drops the words.

#: How many finished plans the Recent list remembers.
RECENT_TASKS = 30

#: How many step lines one entry keeps for its "see more" view. A plan is
#: capped far below this by the planners; this is a ceiling, not a target.
MAX_STEP_LINES = 40

_history: "collections.deque" = collections.deque(maxlen=RECENT_TASKS)

#: Every word a task module may put after "Step i/n: " - the values of the
#: `_STEP_WORD` lists in jarvis_ui_control, jarvis_android_control and
#: jarvis_browser_control, plus their "a step" fallback. A line whose words are
#: not one of these keeps only its numbers. test_task_progress.py checks this
#: list against the three modules, so a new step word cannot go missing here.
STEP_WORDS = frozenset({
    "a step", "a click", "typing", "a selection", "reading a value",
    "a tap", "a swipe", "a key press", "a screenshot", "a long press",
    "opening an app", "a screen read", "opening an app and asking it to search",
    "opening a page", "reading the page", "scrolling", "reading what changed",
})

_STEP_LINE = re.compile(
    r"^Step (\d{1,4})/(\d{1,4})"
    r"(?:: (.{1,60}?) (on the phone|in another program's window|in the browser))?$")

#: Fewer finished steps than this and the step-based guess is not given: one
#: step's time says little about the next.
MIN_STEPS_FOR_ESTIMATE = 1

#: How many past runs of the same kind "usually takes" is worked from.
USUAL_RUNS = 5


def set_plan(task_id: str, steps) -> None:
    """How many steps the running plan has. Ignored for an unknown id, a
    non-number, or zero - an unknown length is said as "step 3", not guessed."""
    try:
        n = int(steps)
    except (TypeError, ValueError):
        return
    if n <= 0 or n > 10000:
        return
    with _lock:
        run = _running.get(task_id)
        if run is not None:
            run["of"] = n


def observe(task_id: Optional[str], text) -> None:
    """A task module said a line before a step. Never raises.

    Only a "Step i/n" line counts; anything else a module says is ignored.
    The step that was running is closed and its time kept, so the time left
    can be worked out from how long the finished steps took.
    """
    if task_id is None or not isinstance(text, str):
        return
    got = _STEP_LINE.match(text.strip())
    if got is None:
        bare = re.match(r"^Step (\d{1,4})/(\d{1,4})\b", text.strip())
        if bare is None:
            return
        step, of, words = int(bare.group(1)), int(bare.group(2)), None
    else:
        step, of = int(got.group(1)), int(got.group(2))
        words = got.group(0) if got.group(3) in STEP_WORDS else None
    if of <= 0 or step <= 0 or step > of:
        return
    now = time.time()
    with _lock:
        run = _running.get(task_id)
        if run is None:
            return
        _close_step(run, now)
        run["of"] = of
        run["step"] = step
        run["step_started"] = now
        lines = run.setdefault("lines", [])
        if len(lines) < MAX_STEP_LINES:
            lines.append({"step": step, "words": words, "seconds": None})
        saving = bool(run.get("save"))
    if saving:
        _save()


def _close_step(run: dict, now: float) -> None:
    """The step that was running is over: keep how long it took. Caller holds _lock."""
    began = run.get("step_started")
    if began is None:
        return
    took = max(0.0, now - began)
    run.setdefault("took", []).append(took)
    lines = run.get("lines") or []
    if lines and lines[-1].get("seconds") is None:
        lines[-1]["seconds"] = int(round(took))
    run["step_started"] = None


def record_result(task_id: Optional[str], result) -> None:
    """How the run ended, from run()'s own result dict. Call before end()."""
    if task_id is None:
        return
    outcome = "failed"
    if isinstance(result, dict):
        # "not_run" is the list of steps left over, not a verdict: a stopped
        # or failed run has one too, so it says nothing here on its own.
        if result.get("paused"):
            outcome = "paused"
        elif result.get("ok"):
            outcome = "done"
    with _lock:
        run = _running.get(task_id)
        if run is None:
            return
        if run.get("asked") == "stop" and outcome != "done":
            outcome = "stopped"
        run["outcome"] = outcome


def _finished(task_id: str, run: dict, now: float) -> dict:
    """The Recent entry for a run that has just ended. Caller holds _lock."""
    _close_step(run, now)
    took = list(run.get("took") or [])
    return {"id": task_id, "kind": "task", "tool": run["tool"],
            "title": _tool_words(run["tool"]),
            "outcome": run.get("outcome") or "ended",
            "started": run["started"], "finished": now,
            "seconds": int(max(0.0, now - run["started"])),
            "step": run.get("step"), "of": run.get("of"),
            "steps_done": len(took),
            "lines": [dict(x) for x in (run.get("lines") or [])]}


def _usual_seconds(tool: str) -> Optional[float]:
    """How long a finished run of this kind usually took: the middle value of
    the last few that ended "done". None when there is no such run yet."""
    with _lock:
        past = [h["seconds"] for h in _history
                if h.get("tool") == tool and h.get("outcome") == "done"
                and isinstance(h.get("seconds"), int) and h["seconds"] > 0]
    past = past[-USUAL_RUNS:]
    if not past:
        return None
    past.sort()
    mid = len(past) // 2
    return float(past[mid] if len(past) % 2 else (past[mid - 1] + past[mid]) / 2)


def _estimate(run: dict, now: float) -> dict:
    """Step, percent and time left for one running plan, with where the guess
    came from. Every number here is an estimate and is marked as one.

    From the steps (preferred): the average time of the finished steps, times
    the steps still to do, less the time already spent on this one. From last
    time: how long runs of the same kind usually took, less the time so far.
    Neither is given when it would be under one second - past the estimate,
    "about 0 s left" is a claim nobody can back (the preset lesson, 2026-12-08).
    """
    step, of = run.get("step"), run.get("of")
    took = run.get("took") or []
    elapsed = max(0.0, now - run["started"])
    out = {"step": step, "of": of, "percent": None, "left": None,
           "estimated": False, "basis": None}
    if isinstance(step, int) and isinstance(of, int) and of > 0:
        out["percent"] = min(99, int(100 * (step - 1) / of))
    if isinstance(of, int) and of > 0 and len(took) >= MIN_STEPS_FOR_ESTIMATE:
        per = sum(took) / len(took)
        into = (max(0.0, now - run["step_started"])
                if run.get("step_started") else 0.0)
        current = step if isinstance(step, int) else len(took)
        left = per * (of - current + 1) - into
        if left >= 1:
            out.update(left=left, estimated=True, basis="steps")
        return out
    usual = _usual_seconds(run["tool"])
    if usual:
        if out["percent"] is None:
            out["percent"] = min(95, int(100 * elapsed / usual))
        left = usual - elapsed
        if left >= 1:
            out.update(left=left, estimated=True, basis="last_time")
    return out


def take_note(task_id: Optional[str]) -> Optional[str]:
    """The note queued for a task, removed as it is read (delivered once)."""
    if task_id is None:
        return None
    with _lock:
        return _notes.pop(task_id, None)


def remember_paused(task_id: str, *, tool: str, action: str, module: str,
                    plan, not_run: int, done: int) -> None:
    """Keep what a paused run did not do, so Resume can offer exactly that.

    `plan` must be the plan to run on resume - the ORIGINAL plan cut down to
    the steps that did not run - never something rebuilt from the model's
    arguments. The resume card shows this object's describe() text, and
    run() executes this same object, so what is approved is what runs.

    One paused task at a time. A second pause replaces the first: two
    half-finished plans behind one Resume button would make "resume"
    ambiguous, and the older one's picture of the screen is the staler.
    """
    with _lock:
        _paused.clear()
        _paused[task_id] = {"tool": str(tool), "action": str(action),
                            "module": str(module), "plan": plan,
                            "not_run": int(not_run), "done": int(done),
                            "at": time.time()}
    _save()


def _current_paused() -> Optional[tuple]:
    """(task_id, record) for the paused task, or None. Expires a stale one."""
    restore()
    found, expired = None, False
    with _lock:
        for tid, rec in list(_paused.items()):
            if time.time() - rec["at"] > PAUSED_TTL_SECONDS:
                _paused.pop(tid, None)
                _notes.pop(tid, None)
                expired = True
                continue
            found = (tid, rec)
            break
    if expired:
        _save()
    return found


def paused() -> Optional[dict]:
    """The paused task, as a client may see it: no plan object, no note text."""
    cur = _current_paused()
    if cur is None:
        return None
    tid, rec = cur
    with _lock:
        waiting = tid in _resuming
    return {"id": tid, "tool": rec["tool"], "steps_done": rec["done"],
            "steps_left": rec["not_run"], "paused_at": rec["at"],
            "resume_waiting_for_approval": waiting,
            "interrupted": bool(rec.get("interrupted"))}


def effective_activity(state: str, detail: str = "") -> tuple:
    """What `_activity()` in jarvis_hud.py should really report.

    A chat turn ends by reporting "idle". If it ended because its plan was
    PAUSED, "idle" is not true - a paused task is waiting for Resume or
    Stop - and both clients show their Resume button only when activity is
    "paused" (they must never decide that for themselves; see
    docs/AUTONOMY-PROPOSALS.md section 3d). So while a task is paused, idle
    reads as paused. Every other state passes through untouched.
    """
    if str(state) in ("thinking", "working"):
        # 2026-12-11: "Thinking" with nothing else, while the real reason is an
        # approval card waiting for the owner. Both apps print the detail beside
        # the state, so saying it here says it on both. Only the gate's own safe
        # title is used (never the card's text), and any trouble leaves the
        # state and detail exactly as they were.
        try:
            cards = _card_items(time.time())
            if cards:
                more = len(_gate_if_loaded().pending() or ())
                said = cards[0]["title"]
                if more > 1:
                    said += f" (and {more - 1} more)"
                return state, said
        except Exception:
            pass
        return state, detail
    if str(state) != "idle":
        return state, detail
    p = paused()
    if p is None:
        return state, detail
    if p["resume_waiting_for_approval"]:
        return "paused", "Waiting for your approval to continue."
    left = p["steps_left"]
    steps = f"{left} step{'s' if left != 1 else ''}"
    if p.get("interrupted"):
        return "paused", (f"Atlas stopped while a task was running; {steps} may not "
                          f"have run. Resume asks you first; Stop forgets it.")
    return "paused", (f"Paused with {steps} not run. "
                      f"Resume asks you first; Stop forgets it.")


# ---- what is being worked on right now (2026-12-04) -------------------------
# The owner's ask: see what Atlas is doing, with a percent and a time left.
# ONE read-only list, for both apps and for chat. Two rules: a percent and a
# time left appear only where there is something real to count, and no chat,
# note, search or file text is ever in it (it can end up in a notification).

_BUSY_WORDS = {"thinking": "Thinking about your message",
               "working": "Working on your message",
               "speaking": "Reading an answer aloud"}

#: Short, fixed task labels for the activity/work line (2026-12-18). The
#: floating "Atlas is working" box and the HUD's "Working now" line show one
#: of these instead of a generic state word when a tool is running. They are
#: phrases from THIS table - never chat text, a file name, a URL or a model's
#: argument - so they are safe on a lock screen. A GitHub tool's number, when
#: it has one, is the only argument ever added, and only after it has been
#: checked to be 1-8 ASCII digits. `{n}` becomes " #123" or nothing at all.
TOOL_TASKS = {
    "github_search": "GitHub: searching for a project",
    "github_list": "GitHub: listing your repositories and pull requests",
    "github_read_file": "GitHub: reading a repository file",
    "github_ci_status": "GitHub: checking CI{n}",
    "github_comment": "GitHub: posting a comment{n}",
    "github_open_issue": "GitHub: opening an issue",
    "github_rerun_workflow": "GitHub: re-running a workflow",
    "github_create_repo": "GitHub: creating a repository",
    "github_pr_scan": "GitHub: checking your open pull requests",
    "github_merge_pr": "GitHub: merging pull request{n}",
    "github_fix_and_push": "GitHub: fixing pull request{n}",
    "github_pr_detail": "GitHub: reading pull request{n}",
    "github_open_pr": "GitHub: opening a pull request",
    "github_workflow": "GitHub: changing a workflow run",
    "github_issue_labels": "GitHub: changing labels{n}",
    "github_edit_pr": "GitHub: editing pull request{n}",
    "github_pr_review": "GitHub: reviewing pull request{n}",
    "github_issue_state": "GitHub: closing or reopening an issue{n}",
    # The combined names are rewritten into their members before dispatch;
    # they are listed only so a caller that names one still gets plain words.
    "github_pr_read": "GitHub: reading pull requests",
    "github_issue_edit": "GitHub: changing an issue{n}",
}

#: The longest task label a generic tool's own plain words are cut to. The
#: backend's activity line caps at jarvis_events.ACTIVITY_TASK_MAX (80); this
#: keeps the floating box's one-line title shorter still.
TOOL_TASK_MAX = 64


def _task_reference(args) -> str:
    """" #123" for a tool's pull/issue number when it really is one, else "".

    The only argument that ever reaches a task label. A model can put
    anything in the `number` field, so it must be digits and nothing else
    (confirmed integer, or 1-8 ASCII digits in a string); a sentence, a URL or
    a 20-digit blob is dropped rather than truncated onto a lock screen.
    """
    if not isinstance(args, dict):
        return ""
    for key in ("number", "pr"):
        value = args.get(key)
        if value is None or isinstance(value, bool):
            continue
        if isinstance(value, int):
            if 0 < value < 100_000_000:
                return f" #{value}"
            continue
        text = str(value).strip()
        if text and len(text) <= 8 and text.isascii() and text.isdigit():
            return f" #{int(text)}"
    return ""


def _generic_tool_task(tool: str) -> str:
    """A tool's own plain words, shortened - or "" when the PC has none.

    jarvis_reach.TOOL_NAMES is the one table of fixed, safe phrases for what a
    tool does; the trailing "(one card each)" asides are dropped so the label
    fits the floating box, and the whole thing is capped. Never data from a
    tool's arguments."""
    try:
        import jarvis_reach
        words = str(jarvis_reach.TOOL_NAMES.get(tool) or "").strip()
    except Exception:
        return ""
    if not words:
        return ""
    words = words.split(" (", 1)[0].strip()
    if len(words) > TOOL_TASK_MAX:
        words = words[:TOOL_TASK_MAX - 1].rstrip() + "\u2026"
    return words


def tool_task(tool: str, args=None) -> str:
    """The short, safe task label for `tool` about to run, or "".

    Pure: it stores nothing. jarvis_agent calls note_tool_task() with this just
    before its "Using <tool>..." announce, so that announce's activity frame
    carries the label. GitHub tools get their own table; other tools get the
    first plain clause of jarvis_reach.TOOL_NAMES; a tool neither table knows
    gets "" (the caller falls back to the generic state words)."""
    name = str(tool or "").strip()
    if not name:
        return ""
    template = TOOL_TASKS.get(name)
    if template is None:
        if name.startswith("github_"):
            return "GitHub: working on GitHub"
        return _generic_tool_task(name)
    text = template.replace("{n}", _task_reference(args))
    return text[:80]


def note_tool_task(tool: str, args=None) -> str:
    """Publish a tool's short task label on the current activity line.

    Called by jarvis_agent before announce("Using ...") so the label rides
    the SAME activity frame; best-effort, and a no-op without a label. An
    older jarvis_events without set_work_task is left untouched."""
    label = tool_task(tool, args)
    if label:
        try:
            import jarvis_events
            setter = getattr(jarvis_events, "set_work_task", None)
            if callable(setter):
                setter(label)
        except Exception:
            pass
    return label


def _item(kind: str, title: str, *, step=None, of=None, elapsed=None,
          percent=None, left=None, estimated: bool = False) -> dict:
    return {"kind": kind, "title": title, "step": step, "of": of,
            "percent": percent, "seconds": None if elapsed is None else int(elapsed),
            "seconds_left": None if left is None else int(left),
            "estimated": estimated}


def _tool_words(tool: str) -> str:
    try:
        import jarvis_reach
        return str(jarvis_reach.TOOL_NAMES.get(tool) or "A task with several steps")
    except Exception:
        return "A task with several steps"


def _busy_source() -> dict:
    """conversation_id / device for an item, while that turn is really busy.

    2026-12-18: the progress box and the HUD can turn a worked-on item into
    "Open conversation" only when the server knows which phone/desktop
    conversation the work came from. Attached to the turn's own items (its
    plan task, its long-running tool, itself) - never to a background job,
    benchmark, preset load or download, which can be running beside a turn
    and does not belong to it. Empty while idle, paused or unknown."""
    try:
        import jarvis_events
        act = jarvis_events.activity() or {}
        if str(act.get("state") or "").lower() not in _BUSY_WORDS:
            return {}
        out = {}
        cid = str(act.get("conversation_id") or "").strip()
        if cid:
            out["conversation_id"] = cid
        device = str(act.get("device") or "").strip()
        if device:
            out["device"] = device
        return out
    except Exception:
        return {}


def _task_items(now: float) -> list:
    """Each running plan, with its step, percent and an estimate of the time
    left when there is something to work it out from (see `_estimate`)."""
    with _lock:
        runs = [(k, dict(v, took=list(v.get("took") or [])))
                for k, v in _running.items()]
    source = _busy_source()
    out = []
    for task_id, run in runs:
        guess = _estimate(run, now)
        item = _item("task", _tool_words(str(run.get("tool") or "")),
                     step=guess["step"], of=guess["of"],
                     elapsed=max(0, now - float(run.get("started") or now)),
                     percent=guess["percent"], left=guess["left"],
                     estimated=guess["estimated"])
        # Only a plan task carries these two: the other kinds' shapes are
        # pinned by test_working_now.py and read by the phone as they are.
        item["id"] = task_id
        item["basis"] = guess["basis"]
        item.update(source)
        out.append(item)
    return out


def _bench_items() -> list:
    import jarvis_bench
    with jarvis_bench._RUNS_LOCK:
        states = [dict(v) for v in jarvis_bench._RUNS.values()
                  if v.get("state") == "running"]
    out = []
    for st in states:
        step, of = st.get("step"), st.get("of")
        counted = (isinstance(step, int) and isinstance(of, int) and of > 0)
        out.append(_item("benchmark", "Running a benchmark",
                         step=step if counted else None, of=of if counted else None,
                         percent=min(99, 100 * step // of) if counted else None))
    return out


def _preset_items(now: float) -> list:
    import jarvis_presets
    got = jarvis_presets.loading()
    if not got:
        return []
    elapsed = max(0.0, now - got["started"])
    if got.get("carded") and _pending_ids():
        # A load asked for in chat waits for its card first: that is not
        # loading, so no percent.
        return [_item("preset", f'Waiting for your approval card ("{got["title"]}" '
                                "preset)", elapsed=elapsed)]
    usual = got.get("usual_seconds")
    percent = left = None
    if usual:
        percent = min(95, int(100 * elapsed / usual))
        # Past the estimate, "about 0 s left" is a claim nobody can back (seen on
        # the owner's PC, 2026-12-08: "1 min 32 s so far, about 0 s left"). Say
        # only the seconds so far.
        left = usual - elapsed if usual - elapsed >= 1 else None
    # Say why there is no time left, instead of only a count going up.
    note = ""
    if not usual:
        note = " (no time estimate yet)"
    elif left is None:
        note = " (longer than last time)"
    return [_item("preset", f'Loading the "{got["title"]}" preset{note}', elapsed=elapsed,
                  percent=percent, left=left, estimated=usual is not None)]


# ---- long runs that say so themselves (2026-12-11) ---------------------------
# The chat gaps report found "how is the download going" answering "Nothing is
# running" while a download was. A part of Atlas that runs for a while now wraps
# itself in `busy(kind, title)`; the list reads what is registered. A title is a
# fixed phrase written here or by the caller - never a chat message, a file name,
# a search or an email subject. `after` hides a run until it has lasted that many
# seconds, so a tool that takes a blink never flickers into the list.
_busy_runs: dict = {}
_busy_seq = [0]

#: A busy run shorter than this is not written to the Recent list: a list of
#: two-second lookups would bury the work the owner wants to see.
BUSY_RECENT_AFTER = 10.0

#: A job that asked to be announced (`tell=True`) is, once it has run this long.
#: Anything shorter ended while the owner was still looking at it.
TELL_AFTER = 60.0


def _tell(title: str) -> None:
    """Say a long job has ended, the way a reminder does, so both apps notify.
    "Ended", not "done": a job that failed or whose card was refused ends too.
    The words are the job's fixed title, never anything it read or wrote."""
    try:
        import jarvis_schedule as S
        sched = S.get()
        sched.add_at("reminder", sched.now() + 2.0,
                     f"{title} has ended. Ask me how it went.")
    except Exception:                                           # noqa: BLE001
        pass            # the job's own result is safe either way


class busy:
    """`with busy("download", "Downloading a model"): ...` - listed while inside.

    `read` (2026-12-21) is for a long job that counts its own progress. It is
    asked on every look at the list and answers None (leave the run out, a card
    is already listed for it) or a dict: `step` and `of`; `title`, another
    fixed phrase; `timed`, True only when the steps are alike enough that the
    time so far says something about the time left."""

    def __init__(self, kind: str, title: str, *, after: float = 0.0, read=None,
                 tell: bool = False):
        self.kind, self.title, self.after = str(kind), str(title)[:120], float(after)
        self.read = read
        self.tell = bool(tell)
        self._key = None

    def __enter__(self):
        with _lock:
            _busy_seq[0] += 1
            self._key = _busy_seq[0]
            _busy_runs[self._key] = {"kind": self.kind, "title": self.title,
                                     "started": time.time(), "after": self.after,
                                     "read": self.read}
        return self

    def __exit__(self, *exc):
        now = time.time()
        with _lock:
            run = _busy_runs.pop(self._key, None)
            # A run that was long enough to be shown goes on the Recent list
            # too, so "what did you just do" can name the download that ended.
            # Its title is the same fixed phrase the box showed.
            if run is not None and now - run["started"] >= max(run["after"],
                                                               BUSY_RECENT_AFTER):
                _history.append({
                    "id": f"busy_{self._key}", "kind": run["kind"], "tool": None,
                    "title": run["title"], "outcome": "ended",
                    "started": run["started"], "finished": now,
                    "seconds": int(now - run["started"]), "step": None,
                    "of": None, "steps_done": 0, "lines": []})
        if self.tell and run is not None and now - run["started"] >= TELL_AFTER:
            _tell(run["title"])
        return False


def _said(read) -> Optional[dict]:
    """What a long job says about itself. A broken reader costs the step count,
    never the row."""
    if read is None:
        return {}
    try:
        got = read()
    except Exception:
        return {}
    return got if got is None or isinstance(got, dict) else {}


def _counted(said: dict, age: float) -> dict:
    """Step, percent and time left from a job's own count. `step` is the one
    being worked on, so `step - 1` are finished; a time is only guessed from
    finished ones, and only for a job that says its steps are alike."""
    step, of = said.get("step"), said.get("of")
    if not (isinstance(step, int) and isinstance(of, int) and of > 0):
        return {}
    done = max(0, min(step - 1, of - 1))
    out = {"step": done + 1, "of": of, "percent": min(99, int(100 * done / of))}
    if said.get("timed") and done >= MIN_STEPS_FOR_ESTIMATE:
        left = age / done * (of - done)
        if left >= 1:
            out.update(left=left, estimated=True)
    return out


def _busy_items(now: float) -> list:
    with _lock:
        runs = [dict(v) for v in _busy_runs.values()]
    out = []
    for r in runs:
        age = max(0.0, now - r["started"])
        if age >= r["after"]:
            said = _said(r.get("read"))
            if said is None:
                continue
            item = _item(r["kind"], str(said.get("title") or r["title"])[:120],
                         elapsed=age, **_counted(said, age))
            if r["kind"] == "tool":
                # A tool that has run 3 s or more belongs to the turn that
                # called it (jarvis_agent's "Running: ..." busy run), so it
                # can lead back to that turn's conversation too.
                item.update(_busy_source())
            out.append(item)
    return out


#: Everyday names for the background jobs this PC knows how to run (2026-12-13,
#: the owner's screenshot: a floating box that said only "A background job",
#: with nothing under it, for a long time). A name here is a fixed phrase, never
#: the job's label - the label can be the owner's own words, and this list is
#: read by an always-on-top box anyone near the screen can see.
JOB_NAMES = {
    "watch_github": "Checking GitHub for news",
    "watch_repos": "Checking your GitHub projects",
    "watch_pr_checks": "Checking a pull request's tests",
}


def job_name(handler: str) -> str:
    """The everyday name of a job body, or a plain one built from its code name.

    A body this table has not heard of still says which one it is: its code
    name with the underscores read as spaces ("A background job: send report"),
    which beats a title that names nothing.
    """
    handler = str(handler or "").strip()
    if handler in JOB_NAMES:
        return JOB_NAMES[handler]
    words = " ".join(handler.replace("_", " ").replace("-", " ").split())[:60]
    return f"A background job: {words}" if words else "A background job"


def _quiet_words(seconds: float) -> str:
    """"25 min", "5 h", "27 days" - a quiet spell in the unit a person uses."""
    seconds = max(60.0, float(seconds))
    if seconds < 2 * 3600:
        return f"{int(seconds // 60)} min"
    if seconds < 2 * 86400:
        return f"{int(seconds // 3600)} h"
    return f"{int(seconds // 86400)} days"


def _stuck_words(quiet: float) -> str:
    return (f"No word from it for {_quiet_words(quiet)}, so it may be stuck. "
            "You can cancel it in Work.")


def _job_percent(row) -> Optional[int]:
    """How far along a running job says it is, as a whole percent, or None.

    0 is "has not said" (every row starts there), and a running job is never
    shown as 100: it has not finished until its row says done."""
    try:
        v = float(row["progress"] if "progress" in row.keys() else 0.0)
    except (TypeError, ValueError):
        return None
    if not 0.0 < v <= 1.0:
        return None
    return max(1, min(99, int(v * 100)))


def _job_doing(row) -> str:
    """What a running job last said it was on (its own progress note), or "".

    Never for a job that read private data (`tainted`): the note is shown in
    an always-on-top box anyone near the screen can see."""
    keys = row.keys()
    if "tainted" in keys and row["tainted"]:
        return ""
    words = " ".join(str(row["note"] or "").split()) if "note" in keys else ""
    return words[:120]


def _job_items(now: float) -> list:
    """Background jobs the job queue is running (plans are on the task list).

    Each one says which job it is and how long it has run, and - where the job
    itself reports it (`JobContext.progress`) - how far along it is and what it
    is on now (2026-12-15, the owner's screenshot: "this provides no insight on
    the progress of the background task").
    When the job has not reported in for longer than the queue itself allows
    (`[jobs] stale_running_seconds`, the line `jarvis_jobs` uses to decide a run
    died), it says it may be stuck - the same judgement, said out loud, instead
    of a box that sits there with nothing in it.
    """
    jarvis_jobs = sys.modules.get("jarvis_jobs")
    if jarvis_jobs is None:
        return []        # not open in this process: reading would create its database
    rows = jarvis_jobs._read(
        "SELECT handler, started, heartbeat, created, progress, note, tainted "
        "FROM jobs WHERE state='running'")
    try:
        stale = float(jarvis_jobs._stale_seconds())
    except Exception:
        stale = 900.0
    out = []
    for r in rows:
        if r["handler"] == getattr(jarvis_jobs, "PLAN_HANDLER", None):
            continue     # a plan's steps are on the task list already
        keys = r.keys()

        def stamp(name):
            try:
                v = r[name] if name in keys else None
                return None if v is None else float(v)
            except (TypeError, ValueError):
                return None

        # A running row should always carry `started`; if it somehow does not,
        # the next best start is its last sign of life, then when it was made -
        # an honest lower bound beats a blank line.
        began = stamp("started") or stamp("heartbeat") or stamp("created")
        item = _item("job", job_name(r["handler"]), percent=_job_percent(r),
                     elapsed=None if began is None else max(0.0, now - began))
        doing = _job_doing(r)
        if doing and r["handler"] in JOB_NAMES:
            # A built-in job writes its notes in fixed phrases ("checking pull
            # request 2 of 5"), so the floating box may show them.
            item["note"] = doing
        elif doing:
            # Another job's note could say anything: the owner's chat only.
            item["doing"] = doing
        # A row that never beat and never started is judged from when it was
        # made: one like that sat in the box for four weeks (2026-12-13).
        last = stamp("heartbeat") or stamp("started") or stamp("created")
        if last is not None and now - last > stale:
            item["stuck"] = True
            item["note"] = _stuck_words(now - last)
        out.append(item)
    return out


def _gate_if_loaded():
    """The gate, only when this process already has it open. Reading "what is
    waiting" must never be what creates the gate's database (a test of this
    module on its own would write into the owner's home folder)."""
    return sys.modules.get("jarvis_gate")


def _card_items(now: float) -> list:
    """What each waiting approval card is for, from the gate's own safe title."""
    jarvis_gate = _gate_if_loaded()
    if jarvis_gate is None:
        return []
    out = []
    for row in (jarvis_gate.pending() or [])[:3]:
        if not isinstance(row, dict):
            continue
        title = str((row.get("notice") or {}).get("title") or "").strip()
        out.append(_item("approval", f"Waiting for your OK: {title}" if title
                         else "Waiting for your OK on a card"))
    return out


def _turn_items() -> list:
    import jarvis_events
    act = jarvis_events.activity() or {}
    state = str(act.get("state") or "").lower()
    age = getattr(jarvis_events, "activity_age", lambda: None)()
    stale = getattr(jarvis_events, "ACTIVITY_STALE_SECONDS", None)
    if state not in _BUSY_WORDS or (age is not None and stale and age > stale):
        return []
    task = str(act.get("task") or "").strip()
    source = _busy_source()
    try:
        if _gate_if_loaded() is not None and _pending_ids():
            return []        # _card_items says what it is waiting for
    except Exception:
        pass
    # 2026-12-18: the real task label and whose turn it is, when the PC knows
    # them. `task` is a fixed phrase from TOOL_TASKS (never chat text, and a
    # tool argument appears only as a checked PR/issue number). The generic
    # state word is only the fallback when no task is known yet. The raw
    # `detail` deliberately stays OFF this list: /api/task is read by an
    # always-on-top box and by chat, and test_working_now pins that private
    # words in `detail` never appear in it.
    item = _item("answer", task or _BUSY_WORDS[state])
    item.update(source)
    return [item]


def now_items(now: Optional[float] = None) -> list:
    """What is being worked on, longest-running kinds first. Never raises."""
    now = time.time() if now is None else now
    out: list = []
    for read in (lambda: _task_items(now), _bench_items,
                 lambda: _preset_items(now), lambda: _busy_items(now),
                 lambda: _job_items(now), lambda: _card_items(now), _turn_items):
        try:
            out += read()
        except Exception:
            pass          # a part this PC does not have is simply not listed
    return out


#: The job queue's ending states, in the words the Recent list uses.
_JOB_OUTCOMES = {"done": "done", "failed": "failed", "cancelled": "stopped"}


def _job_history(limit: int) -> list:
    """Finished background jobs, newest first, from the queue's own record.

    Read only when the queue is already open in this process - the same rule
    as `_job_items`, so reading never creates its database. The title is the
    job's everyday name, never its label (the label can be the owner's words).
    """
    jarvis_jobs = sys.modules.get("jarvis_jobs")
    if jarvis_jobs is None:
        return []
    rows = jarvis_jobs._read(
        "SELECT id, handler, state, started, finished, created FROM jobs "
        "WHERE state IN ('done', 'failed', 'cancelled') AND finished IS NOT NULL "
        "ORDER BY finished DESC LIMIT ?", (int(limit),))
    out = []
    for r in rows:
        if r["handler"] == getattr(jarvis_jobs, "PLAN_HANDLER", None):
            continue
        try:
            finished = float(r["finished"])
            began = float(r["started"] if r["started"] is not None else r["created"])
        except (TypeError, ValueError):
            continue
        out.append({"id": f"job_{r['id']}", "kind": "job", "tool": None,
                    "title": job_name(r["handler"]),
                    "outcome": _JOB_OUTCOMES.get(r["state"], "ended"),
                    "started": began, "finished": finished,
                    "seconds": int(max(0.0, finished - began)), "step": None,
                    "of": None, "steps_done": 0, "lines": []})
    return out


def history(limit: int = 20) -> list:
    """The Recent list: finished plans, long runs and background jobs, newest
    first. Each entry carries everything its "see more" view shows, so no
    second request is needed to open one. Never raises."""
    try:
        limit = max(1, min(int(limit), 100))
    except (TypeError, ValueError):
        limit = 20
    with _lock:
        mine = [dict(h, lines=[dict(x) for x in h["lines"]]) for h in _history]
    try:
        mine += _job_history(limit)
    except Exception:
        pass          # a queue this PC does not have is simply not listed
    mine.sort(key=lambda h: h.get("finished") or 0, reverse=True)
    return mine[:limit]


def status() -> dict:
    """GET /api/task - what is running, what is paused, what ended lately.
    No note text."""
    with _lock:
        last = dict(_last_result)
        log = list(_log)[-10:]
    return {"available": True, "now": now_items(),
            "running": running(), "paused": paused(),
            "last_resumed": last or None, "recent": log,
            "history": history()}


# ---- approval-card notes (POST /api/pending/<id>/amend) ------------------

def amend(approval_id: str, note: str) -> None:
    """Keep one note against one waiting approval card. Approves nothing."""
    with _lock:
        _amends[str(approval_id)] = {"note": note, "at": time.time()}
        _amends.move_to_end(str(approval_id))
        while len(_amends) > _MAX_AMENDS:
            _amends.popitem(last=False)


def take_amend(approval_id: Optional[str]) -> Optional[str]:
    """The note on an approval card, removed as it is read - or None.

    jarvis_agent.py calls this right after the gate answers, so the note
    reaches the model WITH the owner's answer, whichever answer it was.
    """
    if approval_id is None:
        return None
    with _lock:
        got = _amends.pop(str(approval_id), None)
    return got["note"] if got else None


# ---- "No, and tell Jarvis what to do instead" (2026-11-06) ----------------
#
# THE OWNER'S RULING (2026-11-06 11:35 PT, next-sprint PR 2, Hermes borrow #1):
# a denial may carry an OPTIONAL note in the owner's own words, and that note
# reaches the model with the denial so the next attempt can change course
# without the owner retyping the request. It is the SAME mechanism the amend
# route already uses: POST /api/pending/<id>/amend keeps a note against the
# card, take_amend() removes it on the turn that reads it, and jarvis_agent.py
# puts it in the tool result as `owner_note`. A deny with no note is unchanged.
#
# TWO THINGS A NOTE MAY NEVER BE, and both are refused rather than silently
# stored:
#   * the card's OWN text. Storing that would feed the card's words back as if
#     the owner had written them, and it is exactly the text they were shown.
#   * a secret. A note is read back to a model, so a pasted password, key or
#     account number would leave the string it belongs to - and this project
#     never reads a stored secret into a model. The existing local patterns
#     checker decides (`jarvis_sensitive.patterns`, no model, no network); when
#     it flags credentials the note is dropped and the denial still stands.
NOTE_ECHOED_CARD = ("Your note was the card's own text, so it was not kept - that "
                    "would put the same words back into the next attempt. The denial "
                    "still went through. Write what Jarvis should do instead, and deny "
                    "again if you want it to plan differently.")
NOTE_LOOKS_SECRET = ("That note looks like a password, a key or an account number, so "
                     "it was NOT kept and it was not written down anywhere. The denial "
                     "still went through. Say what Jarvis should do instead, without "
                     "the secret.")


def deny_note(raw, card_text: str = "") -> tuple:
    """(note, why-not-kept) for the note a denial may carry.

    `note` is the cleaned text to keep, or None. `why` is "" when the note was
    kept (or there was none), and otherwise the plain sentence the app shows.
    Pure: it stores nothing itself - the caller calls `amend()` with the note
    BEFORE the gate is told, so the turn that was waiting on the card reads it
    with the answer.
    """
    note = _clean_note(raw)
    if note is None:
        return None, ""
    flat = " ".join(note.split())
    card = " ".join(str(card_text or "").split())
    if card and flat == card:
        return None, NOTE_ECHOED_CARD
    try:
        import jarvis_sensitive
        cats = jarvis_sensitive.patterns(note).get("categories") or []
        if "credentials" in cats:
            return None, NOTE_LOOKS_SECRET
    except Exception:
        # The checker is absent or raised. The note is NOT silently kept: this
        # is the same fail-closed direction the rest of the program uses for a
        # check that cannot run, and the denial itself is unaffected.
        return None, NOTE_LOOKS_SECRET
    return note, ""


# ---- resume: one new decision, never a carry-on --------------------------

def _gate_check(action: str, detail: dict, prompt: str):
    """jarvis_gate.check(), failing CLOSED on any error - as jarvis_agent does."""
    class _Refused:
        allowed = False
        outcome = "refused"

        def __init__(self, reason):
            self.reason = reason
    try:
        import jarvis_gate
    except Exception as exc:
        return _Refused(f"the approval gate is not available here ({exc})")
    try:
        return jarvis_gate.check(action, detail, prompt=prompt)
    except Exception as exc:
        return _Refused(f"the approval gate raised {type(exc).__name__}: {exc}")


def _a_person_said_yes(verdict) -> bool:
    """True only when the gate's verdict records a human approving - the
    same rule as jarvis_agent._a_person_said_yes and jarvis_skill_discovery.

    `allowed` alone is not a yes: jarvis_gate.check() also allows at tier
    notify ("you were told after") and auto, with nobody asked
    (docs/ARCHITECTURE.md section 3). Read off `outcome` when the gate sets
    one (gate-outcome.patch): only "approved" is a person. A gate from
    before that patch has no `outcome`; then allowed AND tier "ask" is the
    only reading that means somebody was asked. Security audit L1."""
    if getattr(verdict, "allowed", False) is not True:
        return False
    outcome = getattr(verdict, "outcome", None)
    if outcome is not None:
        return outcome == "approved"
    return getattr(verdict, "tier", None) == "ask"


def resume_card_text(task_id: str, rec: dict, module) -> str:
    """The card for "continue this paused task?". Every remaining step, in full.

    The steps come from the module's own describe() of the cut-down plan -
    the same function that wrote the first card - so nothing is summarised.
    """
    done = rec["done"]
    # A module whose "steps" are not on the screen (jarvis_chatbot.py: its
    # steps are messages to a chatbot) words its own first line; every other
    # module keeps this one, unchanged.
    header = getattr(module, "RESUME_HEADER", None)
    first = None
    if callable(header):
        try:
            first = str(header(rec["plan"], done))
        except Exception:
            first = None
    if rec.get("interrupted"):
        first = (f"Atlas stopped unexpectedly while this task was running. {done} "
                 f"step{'s' if done != 1 else ''} had finished. The first step below had "
                 f"started and may ALREADY have happened - look before you say yes.")
    lines = [first or (f"Continue the task Jarvis paused? {done} step{'s' if done != 1 else ''} "
                       f"already ran and stay done. Only the steps below would run, and each "
                       f"one is checked against the screen again just before it runs."), ""]
    lines.append(module.describe(rec["plan"]))
    with _lock:
        note = _notes.get(task_id)
    if note:
        lines += ["", "Your note on this task (it changes none of the steps above):",
                  note]
    lines += ["", "If you say no: nothing more runs. The task stays paused until "
                  "you press Stop, or until it is an hour old."]
    return "\n".join(lines)


def _record_last(**fields) -> None:
    with _lock:
        _last_result.clear()
        _last_result.update(fields)
        _last_result["at"] = time.time()


def _resume_worker(task_id: str, rec: dict, by: str, gate_check: Callable,
                   importer: Callable) -> None:
    try:
        try:
            module = importer(rec["module"])
            if rec.get("plan") is None:
                rec["plan"] = _build_plan(module, rec["saved_plan"])
            text = resume_card_text(task_id, rec, module)
        except Exception as exc:
            _audit("resume_failed", {"task": task_id, "by": by,
                                     "error": f"{type(exc).__name__}: {exc}"})
            _record_last(task=task_id, ok=False,
                         reason=f"could not prepare the resume: {exc}")
            return
        verdict = gate_check(rec["action"], {"text": text},
                             f"resume paused task {rec['tool']} ({task_id})")
        if not _a_person_said_yes(verdict):
            # Denied, timed out or refused - or let through at tier auto or
            # notify with nobody asked: nothing runs, and it stays paused.
            # Resuming is one new decision by a person (security audit L1).
            outcome = str(getattr(verdict, "outcome", None) or "refused")
            _audit("resume_refused", {"task": task_id, "by": by, "outcome": outcome})
            if getattr(verdict, "allowed", False) is True:
                _record_last(task=task_id, ok=False,
                             reason=(f"not resumed: the approval gate let it through "
                                     f"without asking anyone (tier "
                                     f"{getattr(verdict, 'tier', 'auto or notify')}), and a "
                                     f"paused task continues only on your yes. Set "
                                     f"{rec['action']} to \"ask\" in jarvis-framework.toml."))
            return
        with _lock:
            if _paused.get(task_id) is not rec:
                # Stopped (or replaced) while the card was waiting. The owner's
                # later Stop wins over an approval of the earlier question.
                return
            _paused.pop(task_id, None)
        _save()
        _audit("resumed", {"task": task_id, "by": by,
                           "outcome": str(getattr(verdict, "outcome", ""))})
        new_id = new_task_id()
        begin(new_id, rec["tool"])
        set_plan(new_id, len(getattr(rec["plan"], "steps", None) or []))
        remember_running(new_id, tool=rec["tool"], action=rec["action"],
                         module=rec["module"], plan=rec["plan"])

        def _say(t, tid=new_id):
            observe(tid, t)
            _set_activity("working", t)
        # The task's note, if any, was on the card; it moves with the task.
        with _lock:
            if task_id in _notes:
                _notes[new_id] = _notes.pop(task_id)
        _set_activity("working", f"Continuing {rec['tool']}...")
        try:
            result = module.run(rec["plan"], approved=True, announce=_say,
                                checkpoint=lambda: checkpoint(new_id))
        except Exception as exc:
            result = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}
        finally:
            record_result(new_id, result if "result" in locals() else None)
            end(new_id)
        result = result if isinstance(result, dict) else {"ok": False}
        not_run = len(result.get("not_run") or [])
        done_now = len(result.get("done") or [])
        if result.get("paused"):
            steps = list(getattr(rec["plan"], "steps", []) or [])
            remember_paused(new_id, tool=rec["tool"], action=rec["action"],
                            module=rec["module"],
                            plan=dataclasses.replace(rec["plan"],
                                                     steps=steps[len(steps) - not_run:]),
                            not_run=not_run, done=rec["done"] + done_now)
        else:
            with _lock:
                _notes.pop(new_id, None)
        _record_last(task=new_id, ok=bool(result.get("ok")), steps_done=done_now,
                     steps_not_run=not_run, paused=bool(result.get("paused")),
                     reason=str(result.get("reason") or "")[:300])
    finally:
        with _lock:
            _resuming.pop(task_id, None)
        state, detail = effective_activity("idle", "")
        _set_activity(state, detail)


def resume(by: str = "", *, gate_check: Optional[Callable] = None,
           importer: Optional[Callable] = None, wait: bool = False) -> tuple:
    """Raise the "continue?" card for the paused task. Returns (code, body).

    The card is raised on a background thread, because jarvis_gate.check()
    waits for the owner's answer and an HTTP request must not. `wait=True`
    runs it inline (tests only).
    """
    cur = _current_paused()
    if cur is None:
        return 409, {"ok": False, "error": "nothing is paused, so there is nothing to resume"}
    tid, rec = cur
    with _lock:
        if tid in _resuming:
            return 409, {"ok": False, "error": "a resume card for this task is already "
                                               "waiting for your answer"}
        _resuming[tid] = {"since": time.time()}
    _audit("resume_asked", {"task": tid, "by": by})
    args = (tid, rec, by, gate_check or _gate_check, importer or importlib.import_module)
    state, detail = effective_activity("idle", "")
    _set_activity(state, detail)
    if wait:
        _resume_worker(*args)
    else:
        threading.Thread(target=_resume_worker, args=args, name="jarvis-task-resume",
                         daemon=True).start()
    return 202, {"ok": True, "task": tid, "asking": True,
                 "message": "Nothing has run yet. An approval card lists the steps "
                            "that are left; the task continues only if you approve it."}


# ---- the routes ----------------------------------------------------------

TASK_ROUTES = ("/api/task/pause", "/api/task/resume", "/api/task/stop", "/api/task/note")


def is_amend_route(route: str) -> bool:
    return (isinstance(route, str) and route.startswith("/api/pending/")
            and route.endswith("/amend") and route.count("/") == 4)


def _pending_ids() -> Optional[set]:
    """Ids of the approval cards waiting right now, or None if unreadable."""
    try:
        import jarvis_gate
        return {str(r.get("id")) for r in (jarvis_gate.pending() or [])
                if isinstance(r, dict)}
    except Exception:
        return None


def handle_post(route: str, body, *, by: str = "",
                pending_ids: Optional[Callable[[], Optional[set]]] = None,
                gate_check: Optional[Callable] = None,
                importer: Optional[Callable] = None) -> tuple:
    """Everything the POST routes do. Returns (http_status, json_body).

    None of these is a decision about anything Jarvis is waiting on, and none
    can grant anything: stop and pause only make work end sooner, a note is
    text, and resume only ASKS. That is why they need no approval card
    themselves - and why resume is the one that raises one.
    """
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "need a JSON object"}

    if is_amend_route(route):
        from urllib.parse import unquote
        approval_id = unquote(route[len("/api/pending/"):-len("/amend")])
        note = _clean_note(body.get("note"))
        if not approval_id:
            return 400, {"ok": False, "error": "no approval id in the address"}
        if note is None:
            return 400, {"ok": False, "error": "the note is empty"}
        ids = (pending_ids or _pending_ids)()
        if ids is None:
            return 503, {"ok": False, "error": "the approval queue could not be read, "
                                               "so the note was not kept"}
        if approval_id not in ids:
            return 409, {"ok": False, "error": "that card is no longer waiting - it was "
                                               "answered, or it expired"}
        amend(approval_id, note)
        _audit("amend", {"approval": approval_id, "by": by, "chars": len(note)})
        return 200, {"ok": True, "id": approval_id, "kept": True,
                     "message": "Kept with this card. Nothing was approved or denied. "
                                "Jarvis reads your note together with your answer."}

    if route == "/api/task/stop":
        with _lock:
            ids = list(_running)
        for tid in ids:
            request(tid, "stop")
        forgot = None
        cur = _current_paused()
        if cur is not None:
            forgot = cur[0]
            with _lock:
                _paused.pop(forgot, None)
                _notes.pop(forgot, None)
            _save()
        if not ids and forgot is None:
            return 409, {"ok": False, "error": "nothing is running or paused"}
        _audit("stop", {"tasks": ids, "forgot_paused": forgot, "by": by})
        if forgot is not None and not ids:
            _set_activity("idle", "")
        return 200, {"ok": True, "stopping": ids, "forgot_paused": forgot,
                     "message": ("Stopping at the next step; steps already done stay done."
                                 if ids else "The paused task was forgotten.")}

    if route == "/api/task/pause":
        with _lock:
            ids = list(_running)
        if not ids:
            already = paused() is not None
            return 409, {"ok": False, "error": ("it is already paused" if already
                                                else "nothing is running")}
        for tid in ids:
            request(tid, "pause")
        _audit("pause", {"tasks": ids, "by": by})
        return 200, {"ok": True, "pausing": ids,
                     "message": "Pausing at the next step. The Resume button appears "
                                "once it has actually stopped."}

    if route == "/api/task/resume":
        return resume(by, gate_check=gate_check, importer=importer)

    if route == "/api/task/note":
        note = _clean_note(body.get("note"))
        if note is None:
            return 400, {"ok": False, "error": "the note is empty"}
        with _lock:
            ids = list(_running)
        target = ids[0] if ids else None
        where = "running"
        if target is None:
            cur = _current_paused()
            if cur is not None:
                target, where = cur[0], "paused"
        if target is None:
            return 409, {"ok": False, "error": "nothing is running or paused to "
                                               "attach this note to"}
        inject_note(target, note)
        _audit("note", {"task": target, "by": by, "chars": len(note)})
        return 200, {"ok": True, "task": target,
                     "message": ("Jarvis reads this when the current step finishes. "
                                 "It changes no step you already approved."
                                 if where == "running" else
                                 "Kept with the paused task; it is shown on the "
                                 "resume card. It changes none of the steps.")}

    return 404, {"ok": False, "error": "no such task route"}
