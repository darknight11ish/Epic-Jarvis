"""test_live_go_first.py - "Live goes first" (the Atlas Live research plan's
step 2, 2026-12-13).

    python3 backend/test_live_go_first.py

What it proves, with a stand-in clock, learner and job queue:

  1. THE SWITCH: `[live] go_first` is ON by default since 2026-12-19 (the
     owner's pick after the 2026-12-18 field test); a missing key, true, the
     plain on-words and an unreadable word are ON; false, 0 and the plain
     off-words are OFF.
  2. WAITS ONLY WHILE LIVE IS ON: switch on and a session on -> background
     waits; switch on and no session -> it does not; switch off -> it never
     does, session or not. A check that throws is "do not wait".
  3. THE LEARNER: the Live loop's own tick wakes the learner (its quiet wait
     restarts) while Live is on and the switch is on; a status read never
     does; nothing is offered to it; with the switch off it is never touched.
  4. THE JOB QUEUE: the heartbeat's jobs tick is skipped while Live is on and
     runs when it is not.
  5. Both base twins match.
"""
from __future__ import annotations

import sys
import threading
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tools"))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("jarvis_live.py")

CFG: dict = {}
if "jarvis_framework" not in sys.modules:
    fw = types.ModuleType("jarvis_framework")
    fw.CONFIG_DIR = HERE
    fw.LOG_DIR = HERE
    fw.audit_log = lambda event, detail=None, **k: None
    fw.action_tier = lambda action: "ask"
    sys.modules["jarvis_framework"] = fw
sys.modules["jarvis_framework"].load_framework = lambda: {"live": dict(CFG)}

import jarvis_live as L  # noqa: E402

L.fw = sys.modules["jarvis_framework"]

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def setting(value=None):
    CFG.clear()
    if value is not None:
        CFG["go_first"] = value


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


def engine():
    clock = Clock()
    eng = L.Live(clock=clock, run_loop=False, publish=lambda k, d: None,
                 cards_waiting=lambda: [], windows_locked=lambda: False,
                 voice_ready=lambda d: None, power_mode=lambda: "active",
                 warm=lambda: None, warm_ready=lambda: True)
    return eng, clock


class Learner:
    def __init__(self):
        self._woken = threading.Event()
        self.offered = []

    def offer(self, messages):
        self.offered.append(messages)


def t_switch_reads():
    for value, want in ((None, True), (False, False), ("junk", True), (0, False),
                        ("off", False), ("no", False), ("FALSE", False),
                        (True, True), ("on", True), ("yes", True), ("TRUE", True)):
        setting(value)
        check(f"go_first {value!r} -> {'on' if want else 'off'}", L.go_first_on() is want)
    setting()


def t_waits_only_while_live_is_on():
    eng, _ = engine()
    setting(True)
    check("switch on, no session -> background does not wait",
          L.background_waits(eng) is False)
    out = eng.start("desktop")
    check("the session started", out.get("ok") is True, out)
    check("switch on, session on -> background waits", L.background_waits(eng) is True)
    setting(False)
    check("switch off, session on -> background does not wait",
          L.background_waits(eng) is False)
    setting(True)
    eng.stop("owner")
    check("session ended -> background does not wait", L.background_waits(eng) is False)

    class Broken:
        def _on(self):
            raise RuntimeError("cannot tell")
    check("a check that throws never holds background work",
          L.background_waits(Broken()) is False)
    setting()


def t_learner_is_held_by_the_loop_only():
    eng, clock = engine()
    learner = Learner()
    fake_hud = types.ModuleType("jarvis_hud")
    fake_hud.LEARNER = learner
    old = sys.modules.get("jarvis_hud")
    sys.modules["jarvis_hud"] = fake_hud
    try:
        setting(True)
        eng.start("desktop")
        learner._woken.clear()
        eng.tick()
        check("a status read does not wake the learner", not learner._woken.is_set())
        clock.t += 1.0
        eng.tick(loop=True)
        check("the Live loop's tick wakes the learner (its quiet wait restarts)",
              learner._woken.is_set())
        check("nothing is offered to the learner", learner.offered == [])
        setting(False)
        learner._woken.clear()
        clock.t += 1.0
        eng.tick(loop=True)
        check("switch off: the learner is never touched", not learner._woken.is_set())
        setting(True)
        eng.stop("owner")
        learner._woken.clear()
        clock.t += 1.0
        eng.tick(loop=True)
        check("Live ended: the learner is left alone", not learner._woken.is_set())
        check("hold_learner finds the HUD's learner", L.hold_learner() == 1)
        check("an object without the wake signal is not a learner",
              L.hold_learner([object()]) == 0)
    finally:
        setting()
        if old is None:
            sys.modules.pop("jarvis_hud", None)
        else:
            sys.modules["jarvis_hud"] = old


def t_job_tick_is_skipped_while_live_is_on():
    import jarvis_initiative as I
    ran = []
    jobs = types.ModuleType("jarvis_jobs")
    jobs.tick = lambda: ran.append(1)
    old_jobs = sys.modules.get("jarvis_jobs")
    sys.modules["jarvis_jobs"] = jobs
    eng, _ = L._reset_for_tests(clock=Clock(), publish=lambda k, d: None,
                                cards_waiting=lambda: [], windows_locked=lambda: False,
                                voice_ready=lambda d: None, power_mode=lambda: "active",
                                warm=lambda: None, warm_ready=lambda: True), None
    try:
        setting(True)
        I.jobs_tick()
        check("no session: the job queue ticks", ran == [1], ran)
        eng.start("phone")
        I.jobs_tick()
        check("Live on: the job queue tick is skipped", ran == [1], ran)
        setting(False)
        I.jobs_tick()
        check("switch off: the job queue ticks even during Live", ran == [1, 1], ran)
    finally:
        setting()
        L._reset_for_tests()
        if old_jobs is None:
            sys.modules.pop("jarvis_jobs", None)
        else:
            sys.modules["jarvis_jobs"] = old_jobs


def t_base_twins():
    for here, base in (("jarvis_live.py", "jarvis_live.py"),
                       ("rebuilt/jarvis_initiative.py", "jarvis_initiative.py")):
        check(f"jarvis-backend/{base} matches backend/{here}",
              (HERE / here).read_bytes() == (REPO / "jarvis-backend" / base).read_bytes())


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn) and fn.__module__ == "__main__":
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
