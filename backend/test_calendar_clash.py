"""test_calendar_clash.py - a new or moved calendar event that overlaps another says so.

    python3 -B backend/test_calendar_clash.py

THE FINDING (the tasks and scheduling review, 2026-12-12): Atlas would add
"dentist Friday at 3" right on top of "team sync 2:30 to 3:30" and say nothing.
Now the calendar's own add and change answers carry a clash list and a
"Heads up" sentence, so the chat, the desktop's calendar panel and the phone's
calendar plate all say it - the two apps already draw the PC's `said` (and
hide it whole while titles are hidden). The event is still saved: the owner
may well mean both. All-day events clash with nothing, and an event with no
end time counts as one minute long rather than an invented length.
"""
from __future__ import annotations

import datetime
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_schedule.py", "jarvis_quick.py", "jarvis_local_calendar.py")
_CFG = tempfile.TemporaryDirectory(prefix="jarvis-calclash-cfg-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name
os.environ["JARVIS_CALENDAR_NO_REMINDERS"] = "1"
os.environ["TZ"] = "America/Los_Angeles"
if hasattr(time, "tzset"):
    time.tzset()

import jarvis_local_calendar as LC  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

PASSED, FAILED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-calclash-"))
LC._today = lambda: datetime.date(2026, 12, 12)       # the same Saturday as `now`
Q._google_calendar_writable = lambda: False


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def fresh(name):
    os.environ["JARVIS_CALENDAR_DB"] = str(TMP / f"{name}-calendar.db")
    os.environ["JARVIS_CALENDAR_SETTINGS"] = str(TMP / f"{name}-settings.json")
    now = S.wall_to_epoch(2026, 12, 12, 10, 41)
    s = S.Scheduler(TMP / f"{name}.db", clock=lambda: now, gate=lambda *a: None,
                    tier_of=lambda a: "ask", spawn=lambda fn: fn(), publish=lambda k, d: None)
    return s, now


def add(**body):
    code, out = LC.handle_add(body)
    assert code == 200, (code, out)
    return out


def test_the_calendar_answer_names_a_clash():
    fresh("api")
    add(title="Team sync", date="2026-12-18", time="14:30", end_time="15:30")
    out = add(title="Dentist", date="2026-12-18", time="15:00", end_time="16:00")
    check("an overlapping add lists the other event",
          [c["title"] for c in out["clashes"]] == ["Team sync"], out)
    check("and its sentence says so after the PC's usual words",
          out["said"].startswith("Dentist, Friday 18 December at 15:00.")
          and 'Heads up: it overlaps "Team sync" on Friday 18 December at 14:30 to 15:30.'
          in out["said"], out["said"])
    check("the event is still saved", len(LC._all_rows()) == 2)
    ok = add(title="Walk", date="2026-12-18", time="16:00", end_time="17:00")
    check("back to back is not a clash", ok["clashes"] == [] and "Heads up" not in ok["said"], ok)
    day = add(title="Holiday", date="2026-12-18", all_day=True)
    check("an all-day event clashes with nothing", day["clashes"] == [], day)


def test_no_end_time_is_one_minute():
    fresh("point")
    add(title="Call Sam", date="2026-12-19", time="10:00")
    a = add(title="Haircut", date="2026-12-19", time="09:30", end_time="10:30")
    check("a point event inside a slot clashes", [c["title"] for c in a["clashes"]] == ["Call Sam"], a)
    b = add(title="Coffee", date="2026-12-19", time="10:15", end_time="11:00")
    check("a slot after the point does not", [c["title"] for c in b["clashes"]] == ["Haircut"], b)


def test_repeating_events_and_moves():
    fresh("repeat")
    add(title="Gym", date="2026-12-14", time="18:00", end_time="19:00", recurrence="weekly")
    out = add(title="Dinner with Ana", date="2026-12-28", time="18:30", end_time="20:00")
    check("a weekly series clashes on a later week",
          [(c["title"], c["date"]) for c in out["clashes"]] == [("Gym", "2026-12-28")], out)
    rows = {LC._view(r)["title"]: LC._view(r) for r in LC._all_rows()}
    code, moved = LC.handle_act({"id": rows["Dinner with Ana"]["id"], "do": "update",
                                 "date": "2026-12-29"})
    check("moving it off the clash clears the warning",
          code == 200 and moved["clashes"] == [] and "Heads up" not in moved["said"], moved)
    code, moved = LC.handle_act({"id": rows["Dinner with Ana"]["id"], "do": "update",
                                 "date": "2026-12-21"})
    check("moving it onto one says so", code == 200 and len(moved["clashes"]) == 1, moved)
    check("an event never clashes with itself",
          all(c["id"] != rows["Dinner with Ana"]["id"] for c in moved["clashes"]))


def test_many_clashes_are_counted():
    fresh("many")
    for i in range(5):
        add(title=f"Meeting {i}", date="2026-12-17", time=f"{9 + i:02d}:00", end_time=f"{9 + i:02d}:45")
    out = add(title="Offsite", date="2026-12-17", time="09:00", end_time="15:00")
    check("at most three are named and the rest counted",
          len(out["clashes"]) == 3 and out["clashes_more"] == 2 and "and 2 more." in out["said"], out)


def test_chat_says_it_too():
    s, now = fresh("chat")
    Q.answer("add team sync to my calendar Friday from 2 to 3", sched=s, now=now)
    r = Q.answer("add dentist to my calendar Friday at 2:30", sched=s, now=now)
    check("a chat add that clashes says Heads up and names the other event",
          r is not None and "Added to your Atlas calendar" in r.reply and "Heads up: it overlaps" in r.reply
          and "team sync" in r.reply.lower(), getattr(r, "reply", r))
    r = Q.answer("add lunch to my calendar Friday at noon", sched=s, now=now)
    check("one that does not clash says nothing extra",
          r is not None and "Heads up" not in r.reply, getattr(r, "reply", r))
    r = Q.answer("move the dentist to Friday at 5", sched=s, now=now)
    check("moving it clear says nothing extra",
          r is not None and r.reply.startswith("Moved") and "Heads up" not in r.reply, getattr(r, "reply", r))
    r = Q.answer("move the lunch to Friday at 2:15", sched=s, now=now)
    check("moving onto a clash says so",
          r is not None and r.reply.startswith("Moved") and "Heads up" in r.reply, getattr(r, "reply", r))


def main():
    for t in [v for k, v in sorted(globals().items()) if k.startswith("test_")]:
        try:
            t()
        except Exception:                                       # noqa: BLE001
            FAILED.append(t.__name__)
            print(f"FAIL {t.__name__} raised\n{traceback.format_exc()}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
