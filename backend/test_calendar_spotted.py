#!/usr/bin/env python3
"""Offering a date seen in an email or picture for the calendar (2026-12-26).

    python3 backend/test_calendar_spotted.py

The offer is a line under the answer. Nothing here may write the calendar.
"""
from __future__ import annotations

import datetime
import os
import sys
import tempfile
import time
from email.utils import format_datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)
_CFG = tempfile.TemporaryDirectory(prefix="jarvis-spot-cfg-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name
os.environ["JARVIS_CALENDAR_NO_REMINDERS"] = "1"
os.environ["TZ"] = "America/Los_Angeles"
if hasattr(time, "tzset"):
    time.tzset()

import jarvis_agent as A  # noqa: E402
import jarvis_local_calendar as LC  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-spot-"))


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def world(name):
    os.environ["JARVIS_CALENDAR_DB"] = str(TMP / f"{name}.db")
    os.environ["JARVIS_CALENDAR_SETTINGS"] = str(TMP / f"{name}.json")


class Watch:
    def __init__(self):
        self.spotted = []


def soon(days, hour=15):
    day = datetime.date.today() + datetime.timedelta(days=days)
    return day, f"{day.day} {day.strftime('%B %Y')} at {hour}:00"


def mail(subject, preview, sent_days_ago=0, **more):
    sent = datetime.datetime.now().astimezone() - datetime.timedelta(days=sent_days_ago)
    return dict(more, subject=subject, preview=preview, date=format_datetime(sent),
                **{"from": "someone@example.com"})


def read(*messages):
    watch = Watch()
    A._spot_appointments(watch, "email_check", {"ok": True, "messages": list(messages)})
    return watch


def line(watch, enabled=("calendar_write",), steps=()):
    return A._appointment_line(watch, list(steps), list(enabled))


def t_email():
    world("email")
    day, words = soon(9)
    watch = read(mail("Dentist appointment", f"See you on {words}."))
    got = line(watch)
    check("a date in an email is offered", '"Dentist appointment"' in got
          and f"{day.day} " in got and "at 15:00" in got and "(from the email)" in got, got)
    check("... with how to add it, behind a card", "card to approve first" in got, got)
    check("... and nothing is written", LC._all_rows() == [])
    got = line(watch, enabled=())
    check("with the tool off it says how to turn it on",
          "turn on the calendar write tool" in got, got)
    check("nothing more once the card was raised",
          line(watch, steps=[{"tool": A.CALENDAR_WRITE_TOOL, "ran": True}]) == "")
    LC.handle_add({"title": "x", "date": day.isoformat(), "time": "15:00"})
    check("something already on the calendar then is not offered again", line(watch) == "")


def t_left_alone():
    world("left")
    _day, words = soon(9)
    check("an email that tries to give orders offers nothing",
          read(mail("Hi", f"Meet {words}", injection=["x"])).spotted == [])
    check("a date with no time is not offered from email",
          read(mail("News", "Sale ends Friday")).spotted == [])
    watch = read(mail("Old", "Lunch tomorrow at 1pm", sent_days_ago=5))
    check("\"tomorrow\" means the day after the email was sent", watch.spotted == [],
          watch.spotted)
    check("a reading tool of another kind is not searched",
          _other().spotted == [])


def _other():
    watch = Watch()
    A._spot_appointments(watch, "web_search", {"text": f"Show {soon(5)[1]}"})
    return watch


def t_picture():
    world("picture")
    day, words = soon(12)
    watch = Watch()
    A._spot_appointments(watch, "read_picture_text",
                         {"text": f"SUMMER FAIR\n{words}"})
    got = line(watch)
    check("a flyer's date is offered", "from the picture" in got and "FAIR" in got.upper(), got)


def t_off_by_chat():
    world("off")
    _day, words = soon(9)
    watch = read(mail("Dentist", f"See you {words}"))
    got = Q.answer("stop offering events from my email", sched=None, now=time.time())
    check("offers can be switched off by saying so",
          got is not None and "will not offer" in got.reply and not LC.spot_events(),
          got and got.reply)
    check("... and then there is none", line(watch) == "")
    LC.set_on(True)
    check("... a later calendar setting keeps it off", LC.spot_events() is False)
    Q.answer("start offering events again", sched=None, now=time.time())
    check("... and back on", line(watch) != "")


def t_under_the_answer():
    world("answer")
    _day, words = soon(9)
    watch = A._TurnWatch()
    watch.took_in("email_check", {"ok": True, "messages": [mail("Dentist", f"See you {words}")]})
    got = A.postscript_lines("You have one email, about the dentist.", (), watch=watch,
                             enabled_tools=["calendar_write"])
    check("the offer goes under the answer", any(k == "offer" and "Dentist" in text
                                                 for k, text in got), got)


def t_points_back():
    world("back")
    old = Q._enabled_tools_turn
    try:
        Q._enabled_tools_turn = lambda: {"calendar_write"}
        for text in ("add it to my calendar", "put the first one on my calendar",
                     "add that event from my email to my calendar"):
            got = Q._calendar_add_phrase(Q.normalise(text), text)
            check(f"\"{text}\" goes to the model and its card", got is None, got)
        Q._enabled_tools_turn = lambda: set()
        got = Q.answer("add it to my calendar friday at 3", sched=None, now=time.time())
        check("with the tool off nothing called \"It\" is added",
              got is not None and "What should I call it" in got.reply and LC._all_rows() == [],
              got and got.reply)
    finally:
        Q._enabled_tools_turn = old


def main() -> int:
    for t in (t_email, t_left_alone, t_picture, t_off_by_chat, t_under_the_answer,
              t_points_back):
        try:
            t()
        except Exception as exc:                            # noqa: BLE001
            check(f"{t.__name__} ran", False, f"{type(exc).__name__}: {exc}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
