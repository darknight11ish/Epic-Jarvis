"""test_calendar_reminders.py - "remind me N minutes before" really rings.

    py -3 test_calendar_reminders.py

WHAT THIS PROVES (jarvis_local_calendar.sync_reminders, 2026-12-12)

  1. An event with `remind_minutes` puts ONE reminder on the shared scheduler,
     due exactly N minutes before the event, with the title in its words.
  2. Running the sync again changes nothing (no duplicate reminder).
  3. Editing the event moves the reminder; deleting it removes the reminder;
     switching the calendar OFF removes it and switching ON brings it back.
  4. A repeating event is armed for its NEXT occurrence, and after that one
     went off the following occurrence is armed.
  5. A reminder moment already in the past is not rung, and a reminder that
     is already due is never pulled back.
  6. An event with no reminder minutes arms nothing; an all-day event counts
     from 09:00.

WHAT IT DOES NOT PROVE
The real server loop, the toast on the PC or the phone's notification: those
need a device (see the field-test row in docs/field-tests/).
"""
from __future__ import annotations

import datetime
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ["JARVIS_CALENDAR_NO_REMINDERS"] = "1"

from _where import require_shipped  # noqa: E402

require_shipped("jarvis_local_calendar.py", "jarvis_schedule.py", "jarvis_sqlite.py")

import jarvis_local_calendar as C  # noqa: E402
import jarvis_schedule as S  # noqa: E402
import jarvis_sqlite  # noqa: E402

PASSED, FAILED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-calrem-tests-"))


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def fresh(tag):
    folder = TMP / tag
    folder.mkdir(parents=True, exist_ok=True)
    os.environ["JARVIS_CALENDAR_DB"] = str(folder / "calendar.db")
    os.environ["JARVIS_CALENDAR_SETTINGS"] = str(folder / "calendar-settings.json")
    jarvis_sqlite.forget_initialized()
    clock = {"now": 0.0}
    sched = S.Scheduler(folder / "schedule.db", clock=lambda: clock["now"],
                        publish=lambda kind, data: None)
    return sched, clock


def noon_in(days):
    d = datetime.date.today() + datetime.timedelta(days=days)
    return d, C._wall_epoch(d.year, d.month, d.day, 12, 0)


def armed(sched):
    return [j for j in sched.listed() if j["kind"] == "reminder"]


def t_arms_one_reminder_at_the_right_moment():
    sched, clock = fresh("a")
    day, noon = noon_in(3)
    clock["now"] = noon - 5 * 86400
    code, out = C.handle_add({"title": "Dentist", "date": day.isoformat(),
                              "time": "12:00", "remind_minutes": 30})
    check("the event is saved", code == 200, out)
    got = C.sync_reminders(sched, now=clock["now"])
    jobs = armed(sched)
    check("one reminder is armed", got["armed"] == 1 and len(jobs) == 1, (got, jobs))
    check("it is due exactly 30 minutes before", abs(jobs[0]["due"] - (noon - 1800)) < 1, jobs)
    check("its words name the event and the lead",
          "Dentist" in jobs[0]["text"] and "30 minutes" in jobs[0]["text"], jobs[0]["text"])
    again = C.sync_reminders(sched, now=clock["now"])
    check("a second sync adds nothing", again["armed"] == 0 and len(armed(sched)) == 1, again)


def t_edit_delete_and_the_switch():
    sched, clock = fresh("b")
    day, noon = noon_in(3)
    clock["now"] = noon - 5 * 86400
    _, out = C.handle_add({"title": "Dentist", "date": day.isoformat(),
                           "time": "12:00", "remind_minutes": 30})
    eid = out["event"]["id"]
    C.sync_reminders(sched, now=clock["now"])
    C.handle_act({"id": eid, "do": "update", "remind_minutes": 60})
    C.sync_reminders(sched, now=clock["now"])
    jobs = armed(sched)
    check("editing moves the reminder, still just one",
          len(jobs) == 1 and abs(jobs[0]["due"] - (noon - 3600)) < 1, jobs)
    C.handle_act({"id": eid, "do": "update", "title": "Dentist (new)"})
    C.sync_reminders(sched, now=clock["now"])
    jobs = armed(sched)
    check("a new title changes the words", len(jobs) == 1 and "(new)" in jobs[0]["text"], jobs)
    C.handle_settings({"on": False})
    got = C.sync_reminders(sched, now=clock["now"])
    check("switching off removes the reminder", not armed(sched) and got["cleared"] == 1, got)
    C.handle_settings({"on": True})
    C.sync_reminders(sched, now=clock["now"])
    check("switching on brings it back", len(armed(sched)) == 1, armed(sched))
    C.handle_act({"id": eid, "do": "delete"})
    C.sync_reminders(sched, now=clock["now"])
    check("deleting the event removes the reminder", not armed(sched), armed(sched))


def t_repeats_arm_the_next_one_then_the_following():
    sched, clock = fresh("c")
    day, noon = noon_in(1)
    clock["now"] = noon - 86400 - 7200
    C.handle_add({"title": "Standup", "date": day.isoformat(), "time": "12:00",
                  "recurrence": "daily", "remind_minutes": 10})
    C.sync_reminders(sched, now=clock["now"])
    jobs = armed(sched)
    check("a daily event arms only the next reminder",
          len(jobs) == 1 and abs(jobs[0]["due"] - (noon - 600)) < 1, jobs)
    clock["now"] = noon - 599          # it is due and has gone off
    sched.tick(clock["now"] + 1000)
    clock["now"] = noon + 60
    C.sync_reminders(sched, now=clock["now"])
    live = [j for j in armed(sched) if j["state"] == "active"]
    check("after it went off, tomorrow's is armed",
          len(live) == 1 and abs(live[0]["due"] - (noon + 86400 - 600)) < 3700, live)


def t_past_and_due_reminders():
    sched, clock = fresh("d")
    day, noon = noon_in(2)
    clock["now"] = noon - 600          # event in 10 minutes, reminder was 30 before
    C.handle_add({"title": "Soon", "date": day.isoformat(), "time": "12:00",
                  "remind_minutes": 30})
    got = C.sync_reminders(sched, now=clock["now"])
    check("a reminder moment already past is not rung", got["armed"] == 0 and not armed(sched), got)
    sched2, clock2 = fresh("e")
    clock2["now"] = noon - 3 * 86400
    C.handle_add({"title": "Due", "date": day.isoformat(), "time": "12:00",
                  "remind_minutes": 30})
    C.sync_reminders(sched2, now=clock2["now"])
    C.handle_settings({"on": False})
    jobs_before = len(armed(sched2))
    clock2["now"] = noon - 1700        # past its due moment, not yet fired
    C.sync_reminders(sched2, now=clock2["now"])
    check("a reminder that is already due is not pulled back",
          jobs_before == 1 and len(armed(sched2)) == 1, armed(sched2))


def t_no_minutes_and_all_day():
    sched, clock = fresh("f")
    day, _ = noon_in(3)
    clock["now"] = datetime.datetime.now().timestamp()
    C.handle_add({"title": "No reminder", "date": day.isoformat(), "time": "12:00"})
    C.handle_add({"title": "Holiday", "date": day.isoformat(), "all_day": True,
                  "remind_minutes": 60})
    C.sync_reminders(sched, now=clock["now"])
    jobs = armed(sched)
    nine = C._wall_epoch(day.year, day.month, day.day, 9, 0)
    check("only the event with minutes is armed, from 09:00 for all-day",
          len(jobs) == 1 and abs(jobs[0]["due"] - (nine - 3600)) < 1
          and "Holiday" in jobs[0]["text"], jobs)


def main():
    for fn in (t_arms_one_reminder_at_the_right_moment, t_edit_delete_and_the_switch,
               t_repeats_arm_the_next_one_then_the_following,
               t_past_and_due_reminders, t_no_minutes_and_all_day):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
