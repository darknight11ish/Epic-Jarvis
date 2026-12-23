#!/usr/bin/env python3
"""The "what is being worked on right now" list (2026-12-04). Stand-ins only:
nothing is loaded or measured.

    python3 test_working_now.py
"""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="working-now-")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE / "rebuilt"))
import os as _os, tempfile as _tf  # noqa: E402
_os.environ['OPENJARVIS_CONFIG_DIR'] = _tf.mkdtemp()
import jarvis_bench as B  # noqa: E402
import jarvis_events as E  # noqa: E402
import jarvis_presets as P  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_task_control as TC  # noqa: E402

PASSED = FAILED = 0


def check(name, cond, detail=""):
    global PASSED, FAILED
    if cond:
        PASSED += 1
    else:
        FAILED += 1
        print("FAIL", name, "|", detail)


check("nothing running is an empty list", TC.now_items() == [], TC.now_items())
check("... and is said so",
      "Nothing is running" in Q._run_working_now().reply)

TC.begin("t1", "no_such_tool")
got = TC.now_items(time.time() + 12)
check("a task is listed, with time and no invented percent",
      got[0]["kind"] == "task" and got[0]["seconds"] >= 12
      and got[0]["percent"] is None and got[0]["seconds_left"] is None, got)
check("... in /api/task too", TC.status()["now"][0]["kind"] == "task")
TC.end("t1")

B._RUNS["r1"] = {"state": "running", "step": 3, "of": 12}
got = TC.now_items()
check("a benchmark counts its steps",
      got == [{"kind": "benchmark", "title": "Running a benchmark", "step": 3, "of": 12,
               "percent": 25, "seconds": None, "seconds_left": None,
               "estimated": False}], got)
B._RUNS.clear()

import json as _json  # noqa: E402
_gen = P.by_id("general")
P._times_path().write_text(_json.dumps({"general": {"s": 100, "sig": P.load_signature(_gen)}}),
                           encoding="utf-8")
with P._Loading("general", timed=True):
    got = TC.now_items(time.time() + 40)
    check("a preset load is estimated from last time",
          got[0]["percent"] == 40 and 59 <= got[0]["seconds_left"] <= 60
          and got[0]["estimated"], got)
    said = Q._run_working_now().reply
    check("... and chat says it is an estimate", "estimated from last time" in said, said)
    got = TC.now_items(time.time() + 900)
    check("... never reaching 100", got[0]["percent"] == 95, got)
    check("... and past the estimate it does not claim 'about 0 s left'",
          got[0]["seconds_left"] is None and got[0]["seconds"] >= 900, got)
check("... gone when finished", TC.now_items() == [])

_pic = P.by_id("pictures")        # measured: 20.3 s cold load, at its default 32,768 window
P._times_path().write_text(_json.dumps({"pictures": {"s": 100, "sig": "some-other-model|4096|main|"}}),
                           encoding="utf-8")
with P._Loading("pictures", timed=True):
    got = TC.now_items(time.time() + 10)
    check("a time from another model is not used: the preset's own measured cold load is",
          got[0]["estimated"] and 10 <= got[0]["seconds_left"] <= 11
          and got[0]["percent"] == 49, got)
# An old plain-number record names no model, so it is not trusted either.
P._times_path().write_text('{"pictures": 100}', encoding="utf-8")
check("an old plain-number record is ignored", P.usual_load_seconds(_pic) == 20.3,
      P.usual_load_seconds(_pic))
P._times_path().write_text(_json.dumps({"pictures": {"s": 31, "sig": P.load_signature(_pic)}}),
                           encoding="utf-8")
check("a record for this very model, window and lane wins", P.usual_load_seconds(_pic) == 31.0)
# A raised window loads more data: that record and the measured cold load no longer apply.
_orig_chosen = P.chosen_window
P.chosen_window = lambda pid: 65536 if pid == "pictures" else _orig_chosen(pid)
check("a window other than the one measured gives no estimate at all",
      P.usual_load_seconds(_pic) is None, P.usual_load_seconds(_pic))
with P._Loading("pictures", timed=True):
    got = TC.now_items()
    check("... and the load line then shows no percent or time left",
          got[0]["percent"] is None and got[0]["seconds_left"] is None, got)
P.chosen_window = _orig_chosen
P._times_path().unlink()

# A slow load says when it ends; a quick one, or a card still waiting, says nothing.
_told: list = []
_real_tell, P._tell_loaded = P._tell_loaded, _told.append
_real_after, P.TELL_AFTER_SECONDS = P.TELL_AFTER_SECONDS, 0.0
for _code, _body in ((200, {"changed": True}), (409, {"ok": False}), (202, {"ok": True})):
    with P._Loading("general", timed=False) as _mark:
        _mark.result((_code, _body))
check("a slow load is announced: ready, then did not load, and nothing for a waiting card",
      len(_told) == 2 and _told[0].endswith("is ready.") and "did not load" in _told[1], _told)
P.TELL_AFTER_SECONDS = _real_after
with P._Loading("general", timed=False) as _mark:
    _mark.result((200, {"changed": True}))
check("... and a quick load is not", len(_told) == 2, _told)
P._tell_loaded = _real_tell
with P._Loading("fast", timed=True):
    got = TC.now_items()
    check("no earlier load and no measured cold load means no percent",
          got[0]["percent"] is None and got[0]["seconds_left"] is None, got)

real = TC._pending_ids
TC._pending_ids = lambda: {"a"}
with P._Loading("general", timed=False):
    got = TC.now_items()
    check("waiting on a card is not called loading",
          got[0]["title"].startswith("Waiting for your approval card")
          and got[0]["percent"] is None, got)
TC._pending_ids = real

E.set_activity("thinking", "my private words")
got = TC.now_items()
check("an answer is listed without any of its text",
      got and got[0]["kind"] == "answer" and "private" not in str(got), got)
check("... and chat does not report the asking message",
      "Nothing is running" in Q._run_working_now().reply)
E.set_activity("idle")

for text in ("what are you doing right now", "how far along are you"):
    got = Q.match(text)
    check("asked: " + text, got and got.name == "working_now", got)
check("a bare question stays the model's", Q.match("what are you doing") is None)

for text in ("how's that going", "how is this going?", "is it done yet",
             "are you done yet", "what's taking so long", "how's the download going",
             "how is that coming along", "status update", "are you still working",
             "any progress"):
    got = Q.match(text)
    check("asked (2026-12-11): " + text, got and got.name == "working_now", got)
# The bare greeting and the app-update question keep their older answers.
for text, want in (("how's it going", "wellbeing_now"), ("any updates?", "update_ask")):
    got = Q.match(text)
    check("older intent kept: " + text, got and got.name == want, got)
for text in ("how is the weather going to be", "any update on my taxes please"):
    got = Q.match(text)
    check("not taken: " + text, not (got and got.name == "working_now"), got)

# A long run lists itself, and only once it has lasted its `after` seconds.
with TC.busy("download", "Downloading a model"):
    got = TC.now_items()
    check("a download is listed", got and got[0]["title"] == "Downloading a model", got)
    check("... and chat says so", "Downloading a model" in Q._run_working_now().reply)
check("... and is gone after", TC.now_items() == [])
with TC.busy("tool", "Running: x", after=3.0):
    check("a quick tool is not listed", TC.now_items() == [], TC.now_items())
    check("... until it has run 3 s", len(TC.now_items(time.time() + 4)) == 1)
check("a busy run clears even when the work fails", TC.now_items() == [])
try:
    with TC.busy("download", "Downloading a model"):
        raise RuntimeError("x")
except RuntimeError:
    pass
check("... on an error too", TC.now_items() == [])

# A waiting card says what it is for, not just "Thinking".
import types  # noqa: E402
_gate = types.ModuleType("jarvis_gate")
_gate.pending = lambda: [{"id": "c1", "notice": {"title": "Atlas wants to switch model"},
                          "detail": "PRIVATE words", "prompt": "PRIVATE prompt"}]
_old_gate = sys.modules.get("jarvis_gate")
sys.modules["jarvis_gate"] = _gate
E.set_activity("thinking", "my private words")
got = TC.now_items()
check("a waiting card is named", got and got[0]["kind"] == "approval"
      and "switch model" in got[0]["title"], got)
check("... instead of one word 'Thinking'", not any(i["title"].startswith("Thinking") for i in got), got)
check("... and no card text leaks", "PRIVATE" not in str(got), got)
check("... and chat lists it", "Waiting for your OK" in Q._run_working_now().reply)
check("... and the thinking detail names it for both apps",
      TC.effective_activity("thinking", "") == ("thinking", "Waiting for your OK: Atlas wants to switch model"),
      TC.effective_activity("thinking", ""))
check("... but idle stays idle", TC.effective_activity("idle", "") == ("idle", ""))
E.set_activity("idle")
if _old_gate is not None:
    sys.modules["jarvis_gate"] = _old_gate
else:
    del sys.modules["jarvis_gate"]
check("with no card waiting, thinking passes through untouched",
      TC.effective_activity("thinking", "x") == ("thinking", "x"), TC.effective_activity("thinking", "x"))

# A background job says which job it is and how long it has run (2026-12-13: the
# owner's floating box said only "A background job", with nothing under it).
_jobs = types.ModuleType("jarvis_jobs")
_jobs.PLAN_HANDLER = "duet_plan_steps"
_jobs._stale_seconds = lambda: 900.0
_NOW = time.time()
_rows = []
_jobs._read = lambda sql, params=(): [dict(r) for r in _rows]
_old_jobs = sys.modules.get("jarvis_jobs")
sys.modules["jarvis_jobs"] = _jobs
_rows[:] = [{"handler": "watch_pr_checks", "started": _NOW - 75, "heartbeat": _NOW - 5,
             "created": _NOW - 80}]
got = TC.now_items(_NOW)
check("a known job is named in everyday words",
      got and got[0]["kind"] == "job" and got[0]["title"] == "Checking a pull request's tests", got)
check("... with how long it has run", got and got[0]["seconds"] == 75, got)
check("... and no stuck note while it is reporting in", got and "note" not in got[0], got)
said = Q._run_working_now().reply
check("... and chat names it too", "Checking a pull request's tests" in said, said)
check("the old blank title is gone for a known job",
      not any(i["title"] == "A background job" for i in got), got)

_rows[:] = [{"handler": "send_weekly_report", "started": _NOW - 10, "heartbeat": _NOW - 10,
             "created": _NOW - 10}]
got = TC.now_items(_NOW)
check("an unknown job still says which one it is",
      got and got[0]["title"] == "A background job: send weekly report", got)
check("an empty handler falls back to the plain words", TC.job_name("") == "A background job")

_rows[:] = [{"handler": "watch_github", "started": None, "heartbeat": _NOW - 30,
             "created": _NOW - 40}]
got = TC.now_items(_NOW)
check("a row with no start time still says how long, from its last sign of life",
      got and got[0]["seconds"] == 30, got)
_rows[:] = [{"handler": "watch_github", "started": None, "heartbeat": None,
             "created": _NOW - 40}]
got = TC.now_items(_NOW)
check("... or from when it was made", got and got[0]["seconds"] == 40, got)

_rows[:] = [{"handler": "watch_repos", "started": _NOW - 7200, "heartbeat": _NOW - 3600,
             "created": _NOW - 7300}]
got = TC.now_items(_NOW)
check("a job silent past the queue's own limit says it may be stuck",
      got and got[0].get("stuck") is True and "may be stuck" in got[0]["note"]
      and "60 min" in got[0]["note"] and "cancel it in Work" in got[0]["note"], got)
said = Q._run_working_now().reply
check("... and chat says so too", "may be stuck" in said, said)

# The row the owner's box really showed (2026-12-13): marked running on
# November 16 by a test, never started, never beat.
_rows[:] = [{"handler": "watch_repos", "started": None, "heartbeat": None,
             "created": _NOW - 27 * 86400}]
got = TC.now_items(_NOW)
check("a row that never ran is named, timed from when it was made, and called stuck",
      got and got[0]["title"] == "Checking your GitHub projects"
      and got[0]["seconds"] == 27 * 86400 and got[0].get("stuck") is True
      and "27 days" in got[0]["note"], got)

# How far along a job is, and what it is on (2026-12-15, the owner's
# screenshot: "this provides no insight on the progress of the background task").
_rows[:] = [{"handler": "watch_pr_checks", "started": _NOW - 20, "heartbeat": _NOW - 2,
             "created": _NOW - 20, "progress": 0.4,
             "note": "checking pull request 3 of 5", "tainted": 0}]
got = TC.now_items(_NOW)
check("a job that reports a fraction shows its percent",
      got and got[0]["percent"] == 40, got)
check("... and what it is on, for the floating box",
      got and got[0].get("note") == "checking pull request 3 of 5", got)
said = Q._run_working_now().reply
check("... and chat says both",
      "40% done" in said and "Now: checking pull request 3 of 5" in said, said)
_rows[0]["progress"] = 1.0
check("a running job is never shown as finished",
      TC.now_items(_NOW)[0]["percent"] == 99, TC.now_items(_NOW))
_rows[0]["progress"] = 0.0
check("a job that has not said how far along shows no made-up percent",
      TC.now_items(_NOW)[0]["percent"] is None, TC.now_items(_NOW))
_rows[0]["tainted"] = 1
got = TC.now_items(_NOW)
check("a job that read private data does not show its note",
      got and "note" not in got[0] and "doing" not in got[0], got)
_rows[:] = [{"handler": "send_weekly_report", "started": _NOW - 5, "heartbeat": _NOW - 1,
             "created": _NOW - 5, "progress": 0.0, "note": "writing to Sam", "tainted": 0}]
got = TC.now_items(_NOW)
check("another job's note stays out of the floating box",
      got and "note" not in got[0] and got[0].get("doing") == "writing to Sam", got)
check("... but the owner's chat still says it",
      "Now: writing to Sam" in Q._run_working_now().reply, Q._run_working_now().reply)
_rows[:] = [{"handler": "watch_repos", "started": _NOW - 7200, "heartbeat": _NOW - 3600,
             "created": _NOW - 7300, "progress": 0.0,
             "note": "reading your watched repositories", "tainted": 0}]
got = TC.now_items(_NOW)
check("a stuck job says it may be stuck, not its old note",
      got and "may be stuck" in got[0]["note"], got)

_rows[:] = [{"handler": "duet_plan_steps", "started": _NOW - 5, "heartbeat": _NOW - 5,
             "created": _NOW - 5}]
check("a plan is still left to the task list", TC.now_items(_NOW) == [], TC.now_items(_NOW))
_rows[:] = []
if _old_jobs is not None:
    sys.modules["jarvis_jobs"] = _old_jobs
else:
    del sys.modules["jarvis_jobs"]

print(f"{PASSED} passed, {FAILED} failed")
sys.exit(1 if FAILED else 0)
