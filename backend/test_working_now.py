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

P._times_path().write_text('{"general": 100}', encoding="utf-8")
with P._Loading("general", timed=True):
    got = TC.now_items(time.time() + 40)
    check("a preset load is estimated from last time",
          got[0]["percent"] == 40 and 59 <= got[0]["seconds_left"] <= 60
          and got[0]["estimated"], got)
    said = Q._run_working_now().reply
    check("... and chat says it is an estimate", "estimated from last time" in said, said)
    got = TC.now_items(time.time() + 900)
    check("... never reaching 100", got[0]["percent"] == 95, got)
check("... gone when finished", TC.now_items() == [])

P._times_path().unlink()
with P._Loading("general", timed=True):
    got = TC.now_items()
    check("no earlier load means no percent",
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

print(f"{PASSED} passed, {FAILED} failed")
sys.exit(1 if FAILED else 0)
