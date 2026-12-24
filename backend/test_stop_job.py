"""Stop on a "went off" notification (jarvis_schedule.stop_one)."""
import tempfile
import time
from pathlib import Path

import _where  # noqa: F401  - puts the backend under test on the path
import jarvis_schedule as S

failed = 0
passed = 0


def check(name, cond, detail=""):
    global failed, passed
    passed += bool(cond)
    failed += not cond
    print(("ok    " if cond else "FAIL  ") + name + ("" if cond else f"  {detail}"))


clock = [time.time()]
s = S.Scheduler(Path(tempfile.mkdtemp()) / "schedule.db", clock=lambda: clock[0],
                gate=lambda *a: None, spawn=lambda f: f(), publish=lambda *a: None)

one = s._insert("reminder", text="once", state="active", due=clock[0] + 60, rule=None,
                duration=None, source="test")
daily = s._insert("reminder", text="daily", state="active", due=clock[0] + 60,
                  rule={"every": "day", "at": "09:00"}, duration=None, source="test")
clock[0] += 120
s.tick()
went = {j["id"] for j in s.went_off()}
check("both went off", {one, daily} <= went, went)

code, out = s.act(one, "stop")
check("stop on a one-off removes it", code == 200 and s.job(one) is None, (code, out))
code, out = s.act(daily, "stop")
check("stop on a repeat keeps it", code == 200 and s.job(daily)["state"] == "active", (code, out))
check("... and clears it from Just went off", daily not in {j["id"] for j in s.went_off()})
code, _ = s.act(daily, "pause")
check("Turn off pauses the repeat", code == 200 and s.job(daily)["state"] == "paused")
code, _ = s.act("s0000000000", "stop")
check("an unknown job says so", code == 404)

print(f"\n{passed} passed, {failed} failed")
raise SystemExit(1 if failed else 0)
