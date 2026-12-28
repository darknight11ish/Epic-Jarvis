"""test_calendar_one_date.py - moving or skipping ONE date of a repeating event
(2026-12-26, the owner's extra: "today, moving one week moves every week").

    python3 backend/test_calendar_one_date.py

Covers the store (skipped dates, the .ics round trip, reminders, clashes), the
chat sentences (jarvis_quick - the same ones Atlas Live hears) with their one
question, and the `calendar_write` tool's `just_date`. Temporary files only.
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
_CFG = tempfile.TemporaryDirectory(prefix="jarvis-onedate-cfg-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name
os.environ["JARVIS_CALENDAR_NO_REMINDERS"] = "1"
os.environ["TZ"] = "America/Los_Angeles"
if hasattr(time, "tzset"):
    time.tzset()

import jarvis_local_calendar as LC  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

PASSED, FAILED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-onedate-"))
Q._google_calendar_writable = lambda: False


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def world(name):
    """An empty calendar with a weekly Gym on Mondays, 07:00 to 08:00, from 7
    December 2026. "Now" is Saturday 12 December 2026, 10:41."""
    os.environ["JARVIS_CALENDAR_DB"] = str(TMP / f"{name}.db")
    os.environ["JARVIS_CALENDAR_SETTINGS"] = str(TMP / f"{name}.json")
    now = S.wall_to_epoch(2026, 12, 12, 10, 41)
    LC.handle_add({"title": "Gym", "date": "2026-12-07", "time": "07:00",
                   "end_time": "08:00", "recurrence": "weekly", "remind_minutes": 30})
    return now


def events():
    return [LC._view(r) for r in LC._all_rows()]


def gym():
    return next(e for e in events() if e["recurrence"] == "weekly")


def singles():
    return [e for e in events() if e["recurrence"] == "none"]


def dates(n=4):
    ev = gym()
    got = LC.dates_between(ev, datetime.date(2026, 12, 13), datetime.date(2027, 2, 1))
    return [d.isoformat() for d in got[:n]]


def say(text, now, conversation=None):
    return Q.answer(text, sched=None, now=now, conversation=conversation)


def t_the_store():
    now = world("store")
    code, out = LC.handle_act({"id": gym()["id"], "do": "skip", "date": "2026-12-21"})
    check("one date is skipped", code == 200 and dates(3) == ["2026-12-14", "2026-12-28",
                                                             "2027-01-04"], (code, out, dates()))
    code, _ = LC.handle_act({"id": gym()["id"], "do": "skip", "date": "2026-12-22"})
    check("a day it does not happen on changes nothing", code == 404, code)
    code, out = LC.handle_act({"id": gym()["id"], "do": "update", "only_date": "2026-12-28",
                               "date": "2026-12-29", "end_date": "2026-12-29",
                               "time": "18:00", "end_time": "19:00"})
    one = singles()
    check("one date moves into an event of its own",
          code == 200 and len(one) == 1 and one[0]["date"] == "2026-12-29"
          and one[0]["time"] == "18:00" and one[0]["remind_minutes"] == 30, (code, out, one))
    check("... and the series keeps its time and loses only that date",
          gym()["time"] == "07:00" and dates(3) == ["2026-12-14", "2027-01-04", "2027-01-11"],
          dates())
    LC.handle_act({"id": gym()["id"], "do": "update", "title": "Gym session"})
    check("changing the series later keeps the skipped dates",
          dates(2) == ["2026-12-14", "2027-01-04"], dates())
    LC.handle_act({"id": gym()["id"], "do": "update", "date": "2026-12-08", "end_date": "2026-12-08"})
    check("moving the whole series moves its skipped dates with it",
          gym()["skip_dates"] == ["2026-12-22", "2026-12-29"]
          and dates(2) == ["2026-12-15", "2027-01-05"], (gym()["skip_dates"], dates()))
    LC.handle_act({"id": gym()["id"], "do": "update", "date": "2026-12-07", "end_date": "2026-12-07"})
    check("... and moving it back puts them back",
          gym()["skip_dates"] == ["2026-12-21", "2026-12-28"], gym()["skip_dates"])
    check("monthly skips keep their place in the run, short months and all",
          LC._moved_skips(["2027-02-28"], datetime.date(2027, 1, 31), datetime.date(2027, 1, 15),
                          "monthly") == ["2027-02-15"])
    listed = [e for e in LC._occurrences(gym(), datetime.date(2026, 12, 20),
                                          datetime.date(2026, 12, 27))]
    check("the apps' list leaves the skipped date out", listed == [], listed)
    check("no reminder is armed for a skipped date",
          LC._next_reminder(gym(), S.wall_to_epoch(2026, 12, 20, 9, 0))[0] == "2027-01-04",
          LC._next_reminder(gym(), S.wall_to_epoch(2026, 12, 20, 9, 0)))
    text = LC.export_ics()["ics"]
    check("the export names the skipped dates", "EXDATE:20261221T070000" in text, text)
    os.environ["JARVIS_CALENDAR_DB"] = str(TMP / "store-copy.db")
    LC.import_ics(text, commit=True)
    check("... and an import keeps them", dates(2) == ["2026-12-14", "2027-01-04"], dates())


def t_skipping_by_chat():
    now = world("skip")
    r = say("skip gym on monday", now)
    check("\"skip gym on monday\" skips that Monday only",
          r is not None and "Skipped Gym on Monday 14 December" in r.reply
          and dates(2) == ["2026-12-21", "2026-12-28"], (r and r.reply, dates()))
    r = say("cancel next week's gym", now)
    check("... \"cancel next week's gym\" - that week was already skipped, so it says so",
          r is not None and "Nothing was changed" in r.reply and dates(1) == ["2026-12-21"],
          (r and r.reply, dates()))
    r = say("skip the next gym", now)
    check("\"skip the next gym\"", r is not None and dates(1) == ["2026-12-28"],
          (r and r.reply, dates()))
    r = say("cancel my gym meeting on tuesday", now)
    check("a name that does not match changes nothing", dates(1) == ["2026-12-28"],
          (r and r.reply, dates()))
    r = say("skip gym on tuesday", now)
    check("a day it is not on says when it is next",
          r is not None and "Its next date is Monday 28 December" in r.reply, r and r.reply)
    check("... and every event is still there", len(events()) == 1, events())
    check("\"skip tomorrow's meditation\" is not a calendar sentence when none exists",
          say("skip tomorrow's meditation", now) is None)


def t_a_question_is_not_a_command():
    now = world("question")
    for text in ("how do i skip gym on monday", "how do i cancel tomorrow's gym"):
        got = Q._calendar_one_date_phrase(Q.normalise(text), now)
        check(f"\"{text}\" changes nothing", got is None, got)


def t_moving_by_chat():
    now = world("move")
    r = say("move gym on monday to 6pm", now)
    one = singles()
    check("\"move gym on monday to 6pm\" moves that Monday only",
          r is not None and len(one) == 1 and (one[0]["date"], one[0]["time"],
                                                one[0]["end_time"])
          == ("2026-12-14", "18:00", "19:00") and dates(1) == ["2026-12-21"],
          (r and r.reply, one, dates()))
    check("... and says the others stay", "the other dates stay" in r.reply, r.reply)


def t_the_one_question():
    now = world("ask")
    r = say("cancel gym from my calendar", now, conversation="c1")
    check("no date said: it asks which", r is not None and r.choices is not None
          and "Just Monday 14 December" in r.reply and "Every week" in r.reply, r and r.reply)
    check("... and nothing has changed yet", dates(1) == ["2026-12-14"], dates())
    r = say("1", now, conversation="c1")
    check("\"1\" skips just that date", r is not None and dates(1) == ["2026-12-21"]
          and len(events()) == 1, (r and r.reply, dates()))
    say("cancel gym from my calendar", now, conversation="c1")
    r = say("2", now, conversation="c1")
    check("\"2\" removes the whole series", events() == [], (r and r.reply, events()))


def t_the_chat_tool():
    now = world("tool")
    state, card = Q.calendar_write_plan({"do": "remove", "title": "gym",
                                         "just_date": "2026-12-21"}, now=now)
    check("the card says only that date goes",
          "Skip this one date" in card and "21 December 2026" in card
          and "other dates stay" in card, card)
    check("... and nothing changed yet", dates(2) == ["2026-12-14", "2026-12-21"], dates())
    out = Q.calendar_write_run(state, now=now)
    check("after the yes, that date is skipped",
          out.get("ok") and dates(2) == ["2026-12-14", "2026-12-28"], (out, dates()))
    state, card = Q.calendar_write_plan({"do": "change", "title": "gym",
                                         "just_date": "2026-12-28", "time": "12:00"}, now=now)
    check("a change to one date shows that date before and after",
          "Only this date changes" in card and card.count("28 December 2026") == 2, card)
    out = Q.calendar_write_run(state, now=now)
    one = singles()
    check("after the yes, only that date moved",
          out.get("ok") and len(one) == 1 and one[0]["time"] == "12:00"
          and gym()["time"] == "07:00", (out, one))
    for name, args in (
            ("a date it is not on", {"do": "remove", "title": "gym",
                                     "just_date": "2026-12-22"}),
            ("a repeat on one date", {"do": "change", "title": "gym",
                                      "just_date": "2027-01-04", "repeat": "daily"})):
        state, _ = Q.calendar_write_plan(args, now=now)
        check(f"{name}: no card", bool(state.get("problem")), state)


def main() -> int:
    for t in (t_the_store, t_skipping_by_chat, t_moving_by_chat, t_the_one_question,
              t_the_chat_tool, t_a_question_is_not_a_command):
        try:
            t()
        except Exception as exc:                            # noqa: BLE001
            check(f"{t.__name__} ran", False, f"{type(exc).__name__}: {exc}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
