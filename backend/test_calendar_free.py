#!/usr/bin/env python3
""""When am I free?" (2026-12-26): the sentences, the times, the settings.

    python3 backend/test_calendar_free.py

Nothing here touches the owner's calendar or Google: every store is a throwaway
file and Google is a stand-in.
"""
from __future__ import annotations

import datetime
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)
_CFG = tempfile.TemporaryDirectory(prefix="jarvis-free-cfg-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name
os.environ["JARVIS_CALENDAR_NO_REMINDERS"] = "1"
os.environ["TZ"] = "America/Los_Angeles"
if hasattr(time, "tzset"):
    time.tzset()

import jarvis_google_calendar as G  # noqa: E402
import jarvis_local_calendar as LC  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

PASSED, FAILED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-free-"))
G.mode = lambda: "off"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def world(name):
    """"Now" is Saturday 12 December 2026, 10:41. Thursday the 17th holds a
    meeting 09:00-10:00 and a call at 13:00 with no end; Monday the 14th an
    all-day event; today lunch 12:00-13:00."""
    os.environ["JARVIS_CALENDAR_DB"] = str(TMP / f"{name}.db")
    os.environ["JARVIS_CALENDAR_SETTINGS"] = str(TMP / f"{name}.json")
    for ev in ({"title": "Meeting", "date": "2026-12-17", "time": "09:00", "end_time": "10:00"},
               {"title": "Call", "date": "2026-12-17", "time": "13:00"},
               {"title": "Fair", "date": "2026-12-14", "all_day": True},
               {"title": "Lunch", "date": "2026-12-12", "time": "12:00", "end_time": "13:00"}):
        LC.handle_add(ev)
    return S.wall_to_epoch(2026, 12, 12, 10, 41)


def say(text, now):
    got = Q.answer(text, sched=None, now=now)
    return got.reply if got else None


def t_a_day():
    now = world("day")
    got = say("When am I free Thursday?", now)
    check("a day's free stretches, from 8 to 10 at night",
          got.startswith("On Thursday 17 December you are free 08:00 to 09:00, "
                         "10:00 to 13:00 and 14:00 to 22:00."), got)
    check("... an event with no end counts as an hour, and it says so",
          "no end time are counted as an hour" in got, got)
    check("... it names the calendar it read", "Atlas calendar only" in got, got)
    check("... and no event's title is in it",
          "Meeting" not in got and "Call" not in got, got)
    got = say("am i free thursday afternoon", now)
    check("a part of the day", "12:00 to 13:00 and 14:00 to 17:00" in got, got)
    got = say("when am i free between 2 and 5 on thursday", now)
    check("a range", "14:00 to 17:00" in got, got)
    got = say("when am i free today", now)
    check("today starts from now", "10:45 to 12:00 and 13:00 to 22:00" in got, got)
    got = say("am i free monday", now)
    check("an all-day event is mentioned, not counted as busy",
          got.startswith("Yes.") and "all-day event that day" in got, got)
    got = say("am i free tonight", now)
    check("tonight is this evening", "this evening, 17:00 to 22:00" in got, got)


def t_a_time():
    now = world("time")
    got = say("am i free on thursday at 9:30", now)
    check("busy at a time, and until when", got.startswith("No.") and "until 10:00" in got, got)
    got = say("am i free thursday at 3", now)
    check("free at a time (3 is the afternoon)",
          got.startswith("Yes. You are free at 15:00 on Thursday 17 December"), got)


def t_length_and_week():
    now = world("week")
    got = say("when do i have 4 hours free on thursday", now)
    check("a length leaves the short gaps out",
          "14:00 to 22:00" in got and "08:00 to 09:00" not in got
          and "for 4 hours or more" in got, got)
    got = say("what's my free time next week", now)
    check("a week is one line a day", got.count("\n- ") == 7, got)


def t_hours_by_chat():
    now = world("hours")
    got = say("count my free time from 9am to 6pm", now)
    check("the hours change by saying so", got == "Done. I now count free time from 09:00 to 18:00.", got)
    got = say("when am i free thursday", now)
    check("... and the answer uses them", "10:00 to 13:00 and 14:00 to 18:00" in got, got)
    LC.set_preferred("local")
    LC.set_on(True)
    check("... and saving another calendar setting keeps them",
          LC.free_hours() == ("09:00", "18:00"), LC.free_hours())
    got = say("count my free time from 6pm to 9am", now)
    check("a start after its end changes nothing", "nothing was changed" in got
          and LC.free_hours()[0] == "09:00", got)
    got = say("what hours do you count as free time", now)
    check("asking says the hours", "09:00 to 18:00" in got, got)


def t_google():
    now = world("google")
    old = G.mode, G.list_events
    G.mode = lambda: "google"
    G.list_events = lambda days, now=None: {"ok": True, "events": [
        {"summary": "Secret party", "start": "2026-12-17T15:00:00-08:00",
         "end": "2026-12-17T16:00:00-08:00", "all_day": False},
        {"summary": "Trip", "start": "2026-12-18", "end": "2026-12-19", "all_day": True}]}
    try:
        got = say("when am i free thursday", now)
        check("Google's busy times count too",
              "14:00 to 15:00 and 16:00 to 22:00" in got, got)
        check("... without its titles", "Secret" not in got, got)
        check("... and it says both were checked", "Atlas and Google" in got, got)
        got = say("am i free friday", now)
        check("an all-day Google event ends the day before its end date",
              "all-day event that day" in got, got)
        got = say("am i free saturday", now)
        check("... not the day after", "all-day" not in got, got)
        G.list_events = lambda days, now=None: {"ok": False, "events": []}
        got = say("when am i free thursday", now)
        check("a failed Google read is said", "could not check Google" in got, got)
    finally:
        G.mode, G.list_events = old


def t_not_these():
    now = world("not")
    for text in ("when am i free to help you", "am i free to go", "free time",
                 "find me a flight", "count my steps from 9 to 5"):
        got = Q._free_time_prompt(Q.normalise(text), now)
        check(f"\"{text}\" is not this", got is None, got)
    real = LC._today
    LC._today = lambda: datetime.date(2026, 12, 12)
    try:
        LC.handle_add({"title": "Long", "date": "2026-12-12", "time": "14:00",
                       "end_time": "16:00"})
        got = say("am i free at 3", now)
        check("\"am i free at 3\" counts an event that started earlier",
              got == "No. Long is on at 3 this afternoon, until 16:00.", got)
    finally:
        LC._today = real


def t_lockdown():
    """Lockdown stops the Google read, and the answer says so (2026-12-30)."""
    now = world("lockdown")
    old = G.mode, G.lockdown_on, G._list_google
    reads = []
    G.mode = lambda: "google"
    G.lockdown_on = lambda: True
    G._list_google = lambda *a, **k: reads.append(a) or {"ok": True, "events": []}
    try:
        got = say("when am i free thursday", now)
        check("Lockdown: Google is not read", reads == [], reads)
        check("... the answer says so, and still uses the Atlas calendar",
              "Lockdown is on, so I did not check Google Calendar" in got
              and "08:00 to 09:00" in got, got)
        LC.set_on(False)
        got = say("when am i free thursday", now)
        check("... with the Atlas calendar off too, it says it cannot tell",
              "Lockdown is on" in got and "cannot tell" in got and reads == [], got)
    finally:
        G.mode, G.lockdown_on, G._list_google = old


def main() -> int:
    for t in (t_a_day, t_a_time, t_length_and_week, t_hours_by_chat, t_google, t_lockdown,
              t_not_these):
        try:
            t()
        except Exception as exc:                            # noqa: BLE001
            check(f"{t.__name__} ran", False, f"{type(exc).__name__}: {exc}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
