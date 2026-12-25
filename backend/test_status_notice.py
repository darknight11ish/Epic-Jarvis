"""test_status_notice.py - "the preset is ready" and the like are plain
status notices, not reminders (2026-12-25).

    python3 backend/test_status_notice.py

Runs anywhere; no model, no network. What it proves:

1. A finished preset load and a finished long job are kind "notice".
2. A notice goes off once, carries its words, cannot be snoozed or stopped,
   and is not in Coming up, "went off" or "what did I miss?".
3. A real reminder is unchanged: it can still be snoozed.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_schedule.py", "jarvis_presets.py", "jarvis_task_control.py")
TMP = Path(tempfile.mkdtemp(prefix="jarvis-notice-"))
os.environ["JARVIS_SCHEDULE_DB"] = str(TMP / "schedule.db")
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
sys.path.append(str(HERE / "rebuilt"))
import jarvis_schedule as S  # noqa: E402
import jarvis_presets as P  # noqa: E402
import jarvis_task_control as TC  # noqa: E402

FAILED = []


def check(name, cond, detail=""):
    if not cond:
        FAILED.append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


clock = [1_790_000_000.0]
events = []
s = S.Scheduler(TMP / "s.db", clock=lambda: clock[0], spawn=lambda fn: fn(),
                publish=lambda k, d: events.append((k, dict(d))))
S._SCHED = s


def fire():
    events.clear()
    clock[0] += 5.0
    s.tick()
    return [d for _, d in events if d.get("state") == "fired"]


for label, send in (("preset", lambda: P._tell_loaded('The "General" preset is ready.')),
                    ("long job", lambda: TC._tell("Downloading a model"))):
    send()
    check(f"{label}: not in Coming up while it waits",
          not any(j["kind"] in ("notice", "reminder") for j in s.listed()), s.listed())
    fired = fire()
    check(f"{label}: goes off as one notice, told to the owner",
          [(d["kind"], d.get("notify")) for d in fired] == [("notice", True)], fired)
    jid = fired[0]["id"] if fired else ""
    job = s.job(jid) or {}
    check(f"{label}: its words are read by id", bool(job.get("text")), job)
    code, body = s.snooze(jid)
    check(f"{label}: cannot be snoozed", code != 200 or not body.get("ok"), body)
    check(f"{label}: not in 'went off'", s.went_off() == [], s.went_off())
    check(f"{label}: not in 'what did I miss?'", s.fired_since(0) == [], s.fired_since(0))

r = s.add_at("reminder", s.now() + 2.0, "call Mum")
fired = fire()
check("a real reminder still goes off as a reminder",
      [d["kind"] for d in fired] == ["reminder"], fired)
code, body = s.snooze(r["id"])
check("and can still be snoozed", code == 200 and body.get("ok"), body)

print(f"\n{len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
