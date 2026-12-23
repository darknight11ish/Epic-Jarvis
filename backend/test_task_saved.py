"""test_task_saved.py - a paused or running screen plan survives a restart.

    python3 -B backend/test_task_saved.py

A real plan class from jarvis_ui_control, a fake module to run it, a fake gate
and a made-up key; a "restart" is jarvis_task_control's memory thrown away with
the file left alone. No network, no model, no Windows.
"""
import dataclasses
import importlib
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_task_control.py", "jarvis_ui_control.py")
TMP = Path(tempfile.mkdtemp(prefix="jarvis-saved-"))
SAVED = TMP / "paused-tasks.bin"
os.environ["JARVIS_PAUSED_TASKS"] = str(SAVED)

import jarvis_task_control as TC  # noqa: E402
import jarvis_ui_control as UI  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"  [{detail}]" if detail and not cond else ""))


KEY = b"k" * 32
TC._key_provider = lambda: KEY


def restart():
    """What a new process has: nothing in memory, the file on disk."""
    TC._running.clear(); TC._paused.clear(); TC._signals.clear(); TC._notes.clear()
    TC._resuming.clear(); TC._history.clear(); TC._last_result.clear()
    TC._restored = False


def fresh():
    restart()
    SAVED.unlink(missing_ok=True)


def plan(n=3):
    steps = [UI.Step(window="Notes", control=f"Box {i}", automation_id="", action="type",
                     value=f"secret words {i}") for i in range(1, n + 1)]
    return UI.Plan(goal="fill the boxes", window="Notes", steps=steps)


class Module:
    Plan, Step = UI.Plan, UI.Step

    def __init__(self):
        self.ran = []

    def describe(self, p):
        return "\n".join(s.control for s in p.steps)

    def run(self, p, *, approved, announce, checkpoint):
        self.ran += [s.control for s in p.steps]
        return {"ok": True, "done": [{}] * len(p.steps), "not_run": []}


class Yes:
    allowed, outcome, tier, person = True, "approved", "ask", True


def save_running(tid="appr_a", step=None, n=3):
    TC.begin(tid, "control_computer")
    TC.remember_running(tid, tool="control_computer", action="jarvis_ui_control_run",
                        module="jarvis_ui_control", plan=plan(n))
    if step:
        TC.observe(tid, f"Step {step}/{n}")


def t_a_paused_plan_is_sealed_and_comes_back():
    fresh()
    TC.remember_paused("appr_p", tool="control_computer", action="jarvis_ui_control_run",
                       module="jarvis_ui_control", plan=plan(2), not_run=2, done=1)
    check("it was written", SAVED.is_file(), TC.not_saved_reason())
    blob = SAVED.read_bytes()
    check("what would be typed is not readable on disk",
          b"secret words" not in blob and b"Box 1" not in blob)
    restart()
    got = TC.paused()
    check("after a restart it is still paused",
          bool(got) and got["id"] == "appr_p" and got["steps_left"] == 2
          and got["steps_done"] == 1 and got["interrupted"] is False, repr(got))


def t_a_crash_comes_back_paused_and_says_so():
    fresh()
    save_running(step=2)
    restart()
    got = TC.paused()
    check("a running plan comes back paused, not running",
          bool(got) and got["interrupted"] is True and TC.running() == [], repr(got))
    check("the step in progress is offered again, the finished one is not",
          got["steps_left"] == 2 and got["steps_done"] == 1, repr(got))
    state, detail = TC.effective_activity("idle", "")
    check("both apps are told in the status line",
          state == "paused" and "Atlas stopped while a task was running" in detail, detail)
    mod, cards = Module(), []
    TC.resume("t", gate_check=lambda a, d, p: cards.append(d["text"]) or Yes(),
              importer=lambda n: mod, wait=True)
    check("the card warns the first step may already have happened",
          cards and "may ALREADY have happened" in cards[0], repr(cards[:1]))
    check("only the steps left ran, after the yes", mod.ran == ["Box 2", "Box 3"], repr(mod.ran))
    check("nothing is left on disk", not SAVED.is_file())
    restart()
    check("and it does not come back again", TC.paused() is None)


def t_a_crash_before_the_first_step_offers_everything():
    fresh()
    save_running()
    restart()
    got = TC.paused()
    check("all three steps are offered", got["steps_left"] == 3 and got["steps_done"] == 0,
          repr(got))


def t_no_answer_no_run():
    fresh()
    save_running(step=1)
    restart()

    class No:
        allowed, outcome, tier, person = False, "denied", "ask", False
    mod = Module()
    TC.resume("t", gate_check=lambda *a: No(), importer=lambda n: mod, wait=True)
    check("a refused card runs nothing", mod.ran == [])
    restart()
    check("and it is still there after another restart", TC.paused() is not None)


def t_finished_and_stopped_leave_nothing():
    fresh()
    save_running()
    TC.record_result("appr_a", {"ok": True})
    TC.end("appr_a")
    check("a finished plan is not kept", not SAVED.is_file())
    save_running()
    restart()
    TC.paused()
    code, out = TC.handle_post("/api/task/stop", {})
    check("Stop forgets it, on disk too", code == 200 and not SAVED.is_file(), repr(out))


def t_phone_and_browser_plans_round_trip():
    for name, first in (("jarvis_android_control", {"action": "tap", "argv": ["adb", "tap"]}),
                        ("jarvis_browser_control", {"session": "s", "url": "u", "role": "button",
                                                    "name": "Go", "action": "click"})):
        mod = importlib.import_module(name)
        head = {"device": "d"} if "android" in name else {"session": "s"}
        p = mod.Plan(goal="g", steps=[mod.Step(**first)], **head)
        fresh()
        TC.remember_paused("appr_x", tool="t", action="a", module=name, plan=p,
                           not_run=1, done=0)
        restart()
        TC.paused()
        rec = TC._paused.get("appr_x")
        back = TC._build_plan(mod, rec["saved_plan"]) if rec else None
        check(f"{name}: the plan is rebuilt exactly",
              back is not None and dataclasses.asdict(back) == dataclasses.asdict(p),
              TC.not_saved_reason())


def t_old_and_broken_files():
    fresh()
    TC.remember_paused("appr_o", tool="control_computer", action="jarvis_ui_control_run",
                       module="jarvis_ui_control", plan=plan(), not_run=3, done=0)
    real, TC.SAVED_MAX_AGE_SECONDS = TC.SAVED_MAX_AGE_SECONDS, 0
    restart()
    time.sleep(0.01)
    check("an old one is dropped", TC.paused() is None)
    TC.SAVED_MAX_AGE_SECONDS = real
    fresh()
    SAVED.write_bytes(b"not a sealed file at all")
    check("an unreadable file is left, not guessed at", TC.paused() is None and SAVED.is_file())


def t_other_modules_and_no_key_are_memory_only():
    fresh()
    TC.remember_paused("appr_c", tool="chatbot", action="chatbot_session",
                       module="jarvis_chatbot", plan=plan(), not_run=1, done=0)
    check("a chatbot session is not written", not SAVED.is_file())

    def broken():
        raise OSError("no Credential Manager")
    TC._key_provider = broken
    fresh()
    save_running()
    check("with no key nothing is written in the clear",
          not SAVED.is_file() and "OSError" in TC.not_saved_reason(), TC.not_saved_reason())
    TC._key_provider = lambda: KEY


for fn in [v for k, v in list(globals().items()) if k.startswith("t_")]:
    print(f"\n--- {fn.__name__} ---")
    fn()
print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
