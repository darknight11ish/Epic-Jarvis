#!/usr/bin/env python3
"""Task progress, time left and the Recent list (2026-12-15).

The owner asked to see what Atlas is working on, when it will be done, and the
tasks it did lately with "see more" for each. Stand-ins only: a fake clock,
no real plan, no model.

    python3 test_task_progress.py
"""
import os
import sys
import tempfile
import types
from pathlib import Path

os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="task-progress-")
os.environ["OPENJARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="task-progress-oj-")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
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


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def time(self):
        return self.t


clock = Clock()
_real_time = TC.time
TC.time = clock          # every time.time() inside the module reads this clock


def task_item():
    got = [i for i in TC.now_items(clock.t) if i["kind"] == "task"]
    return got[0] if got else None


def reset():
    with TC._lock:
        TC._running.clear()
        TC._history.clear()
        TC._signals.clear()


# ---- a plan with steps -------------------------------------------------------
reset()
TC.begin("p1", "control_computer")
TC.set_plan("p1", 4)
it = task_item()
check("a new plan says how many steps, no step yet and no guess",
      it["of"] == 4 and it["step"] is None and it["seconds_left"] is None
      and it["estimated"] is False and it["id"] == "p1", it)

TC.observe("p1", "Step 1/4: a click in another program's window")
clock.t += 10
TC.observe("p1", "Step 2/4: typing in another program's window")
it = task_item()
check("after one 10 s step: step 2 of 4, 25%, about 30 s left from the steps",
      it["step"] == 2 and it["of"] == 4 and it["percent"] == 25
      and it["seconds_left"] == 30 and it["estimated"] is True
      and it["basis"] == "steps", it)

clock.t += 4
it = task_item()
check("time spent on the current step comes off the guess",
      it["seconds_left"] == 26, it)
said = Q._run_working_now().reply
check("chat says it is a guess from the steps",
      "estimated from the steps so far" in said and "step 2 of 4" in said, said)

clock.t += 100
it = task_item()
check("past the guess, no 'about 0 s left' - only the time so far",
      it["seconds_left"] is None and it["seconds"] >= 114, it)

TC.observe("p1", "Step 3/4: reading a value in another program's window")
TC.observe("p1", "not a step line at all")
TC.observe("p1", "Step 9/4")
it = task_item()
check("lines that are not a step, or out of range, change nothing",
      it["step"] == 3 and it["of"] == 4, it)

clock.t += 6
TC.record_result("p1", {"ok": True, "done": [1, 2, 3], "not_run": []})
TC.end("p1")
check("a finished plan leaves the running list", task_item() is None)
h = TC.history()
check("... and is on the Recent list as finished, with its steps",
      len(h) == 1 and h[0]["outcome"] == "done" and h[0]["title"] == "Computer control"
      and h[0]["step"] == 3 and h[0]["of"] == 4 and h[0]["steps_done"] == 3
      and h[0]["seconds"] == 120, h)
check("each step line keeps its fixed words and its time",
      [x["seconds"] for x in h[0]["lines"]] == [10, 104, 6]
      and h[0]["lines"][1]["words"] == "Step 2/4: typing in another program's window",
      h[0]["lines"])
check("/api/task carries the Recent list", TC.status()["history"] == h)

# ---- a step line with anything else in it keeps only its numbers ------------
reset()
TC.begin("p2", "browser_control")
TC.observe("p2", "Step 1/2: typing my secret password in the browser")
TC.observe("p2", "Step 2/2: https://example.com/a?b=c in the browser")
TC.end("p2")
h = TC.history()
check("a step line that is not the fixed shape loses its words",
      [x["words"] for x in h[0]["lines"]] == [None, None] and h[0]["step"] == 2, h)
check("... and a run nobody reported on says 'ended'", h[0]["outcome"] == "ended", h)

# The browser module's words are checked in test_browser_control.py: its
# importer set is frozen by test_browser_test_guard.py, so this suite must
# not import it.
import jarvis_android_control as _AC  # noqa: E402
import jarvis_ui_control as _UC  # noqa: E402
_all = set(_UC._STEP_WORD.values()) | set(_AC._STEP_WORD.values())
check("every step word the computer and phone modules say is on the allowed list",
      _all and _all <= TC.STEP_WORDS, _all - TC.STEP_WORDS)

# ---- how a run ended ---------------------------------------------------------
reset()
TC.begin("s1", "control_phone")
TC.request("s1", "stop")
TC.checkpoint("s1")                     # the run reads (and spends) the stop
TC.record_result("s1", {"ok": False, "reason": "stopped", "not_run": [1]})
TC.end("s1")
clock.t += 1
TC.begin("s2", "control_phone")
TC.record_result("s2", {"ok": False, "paused": True, "not_run": [1, 2]})
TC.end("s2")
clock.t += 1
TC.begin("s3", "control_phone")
TC.record_result("s3", {"ok": False, "reason": "boom", "not_run": [1]})
TC.end("s3")
got = {h["id"]: h["outcome"] for h in TC.history()}
check("a stop, a pause and a failure are each named",
      got == {"s1": "stopped", "s2": "paused", "s3": "failed"}, got)
check("the Recent list is newest first",
      [h["id"] for h in TC.history()] == ["s3", "s2", "s1"], TC.history())

# ---- no steps: the guess from last time --------------------------------------
reset()
for n, secs in enumerate((60, 80, 70)):
    TC.begin(f"u{n}", "control_phone")
    clock.t += secs
    TC.record_result(f"u{n}", {"ok": True})
    TC.end(f"u{n}")
TC.begin("u9", "control_phone")
clock.t += 20
it = task_item()
check("with no step lines, 'usually' is the middle of the last runs (70 s)",
      it["seconds_left"] == 50 and it["percent"] == 28 and it["basis"] == "last_time"
      and it["estimated"] is True, it)
said = Q._run_working_now().reply
check("... and chat says it is from last time", "estimated from last time" in said, said)
TC.end("u9")

# ---- busy runs and background jobs ------------------------------------------
reset()
with TC.busy("download", "Downloading a model"):
    clock.t += 2
check("a short busy run is not written to the Recent list", TC.history() == [])
with TC.busy("download", "Downloading a model"):
    clock.t += 30
h = TC.history()
check("a long one is, by its fixed title",
      len(h) == 1 and h[0]["title"] == "Downloading a model" and h[0]["seconds"] == 30, h)

_rows = []
fake_jobs = types.ModuleType("jarvis_jobs")
fake_jobs.PLAN_HANDLER = "duet_plan_steps"
fake_jobs._read = lambda sql, params=(): list(_rows)


class Row(dict):
    def keys(self):
        return list(super().keys())


_old_jobs = sys.modules.get("jarvis_jobs")
sys.modules["jarvis_jobs"] = fake_jobs
_rows[:] = [Row(id="j1", handler="watch_repos", state="done", started=clock.t - 50,
                finished=clock.t + 5, created=clock.t - 60, label="my own words"),
            Row(id="j2", handler="duet_plan_steps", state="done", started=clock.t - 5,
                finished=clock.t + 6, created=clock.t - 5, label="x")]
h = TC.history()
check("a finished background job is listed by its everyday name, newest first",
      h[0]["id"] == "job_j1" and h[0]["title"] == "Checking your GitHub projects"
      and h[0]["outcome"] == "done" and h[0]["seconds"] == 55, h)
check("... never by its label, and a plan job is left out",
      all("my own words" not in str(x) for x in h)
      and all(x["id"] != "job_j2" for x in h), h)
said = Q._run_recent_tasks().reply
check("chat lists recent tasks", "Checking your GitHub projects: finished" in said
      and "Downloading a model: ended" in said, said)
check("'recent tasks' asks for it",
      Q.match("show me recent tasks").name == "recent_tasks"
      and Q.match("what did you do recently").name != "recent_tasks")
if _old_jobs is not None:
    sys.modules["jarvis_jobs"] = _old_jobs
else:
    del sys.modules["jarvis_jobs"]

# ---- chat controls: pause, stop, resume, the work queue, cancel a job --------
reset()
said = Q.run(Q.match("pause the task"), None, clock.t).reply
check("pausing with nothing running says so and changes nothing",
      "No task with several steps is running" in said, said)
TC.begin("c1", "control_computer")
said = Q.run(Q.match("pause the task"), None, clock.t).reply
check("'pause the task' asks the running plan to pause, as the Pause button does",
      TC.peek("c1") == "pause" and "Pausing at the next step" in said, said)
TC.checkpoint("c1")
said = Q.run(Q.match("stop the task"), None, clock.t).reply
check("'stop the task' asks it to stop", TC.peek("c1") == "stop"
      and "Stopping at the next step" in said, said)
TC.end("c1")

_jobs = [{"id": "a", "label": "Back up photos", "state": "running", "priority": 0},
         {"id": "b", "label": "Check prices", "state": "queued", "priority": 2},
         {"id": "c", "label": "Sort mail", "state": "queued", "priority": 0}]
_cancelled = []
fake_jobs2 = types.ModuleType("jarvis_jobs")
fake_jobs2.PLAN_HANDLER = "duet_plan_steps"
fake_jobs2._read = lambda sql, params=(): []
fake_jobs2.queue_order = lambda limit=6, due_only=True: [dict(r) for r in _jobs]


def _fake_cancel(job_id, by="hud"):
    _cancelled.append((job_id, by))
    return True


fake_jobs2.cancel = _fake_cancel
_old_jobs = sys.modules.get("jarvis_jobs")
sys.modules["jarvis_jobs"] = fake_jobs2
TC.begin("c2", "control_phone")
said = Q.run(Q.match("what's in your work queue?"), None, clock.t).reply
check("the work queue says what runs now and what waits, numbered as the job list",
      "Phone control" in said and "2. Check prices (waiting to start, urgent" in said
      and "3. Sort mail" in said and "Back up photos (" not in said, said)
TC.end("c2")
said = Q.run(Q.match("cancel job 3"), None, clock.t).reply
check("'cancel job 3' cancels that one job and names it",
      _cancelled == [("c", "chat")] and "Sort mail" in said and "will not run" in said, said)
said = Q.run(Q.match("cancel job 9"), None, clock.t).reply
check("a number not in the list stops nothing",
      len(_cancelled) == 1 and "no job 9" in said, said)
said = Q.run(Q.match("stop job 1"), None, clock.t).reply
check("stopping a running job says it ends at its next check-in",
      _cancelled[-1] == ("a", "chat") and "next check-in" in said, said)
if _old_jobs is not None:
    sys.modules["jarvis_jobs"] = _old_jobs
else:
    del sys.modules["jarvis_jobs"]
check("a bare 'pause' or 'stop the timer' is not taken",
      Q.match("pause") is None or Q.match("pause").name != "task_control")
check("... nor 'stop the timer'", Q.match("stop the timer").name != "task_control")

reset()
check("nothing finished is said plainly",
      "No tasks have finished lately" in Q._run_recent_tasks().reply)
check("history() takes a bad limit without raising", TC.history("x") == [])
check("running() still gives exactly id, tool and start",
      (TC.begin("k", "control_phone") or True)
      and [sorted(r) for r in TC.running()] == [["id", "started", "tool"]])
reset()

# ---- the Recent list survives a restart (the Tasks page, 2026-12-27) --------
import json  # noqa: E402

reset()
check("nothing but the server writes the file: a test run keeps it in memory",
      TC._history_file() is None, TC._history_file())
kept = Path(tempfile.mkdtemp(prefix="task-history-")) / "task_history.json"
os.environ["JARVIS_TASK_HISTORY_FILE"] = str(kept)
TC._history_loaded[0] = False
TC.begin("h1", "control_computer")
TC.observe("h1", "Step 1/1: a click in another program's window")
TC.end("h1")
TC.record_scheduled("job-7", True, clock.t - 3, clock.t)
saved = json.loads(kept.read_text(encoding="utf-8"))
check("both runs are written to the file",
      [r["id"] for r in saved] == ["h1", f"sched_job-7_{int(clock.t)}"], saved)
check("a scheduled run says which job and nothing of its words",
      saved[1]["kind"] == "scheduled" and saved[1]["job"] == "job-7"
      and saved[1]["title"] == "A scheduled job" and saved[1]["outcome"] == "done", saved[1])
reset()
TC._history_loaded[0] = False        # a restart: memory empty, file not yet read
check("after a restart the list is read back",
      {h["id"] for h in TC.history()} == {"h1", f"sched_job-7_{int(clock.t)}"}, TC.history())
reset()
kept.write_text("not json", encoding="utf-8")
TC._history_loaded[0] = False
check("a damaged file reads as empty and does not raise", TC.history() == [], TC.history())
del os.environ["JARVIS_TASK_HISTORY_FILE"]
reset()
TC._history_loaded[0] = False

TC.time = _real_time
print(f"{PASSED} passed, {FAILED} failed")
sys.exit(1 if FAILED else 0)
