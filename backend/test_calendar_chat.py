"""test_calendar_chat.py - add, move and cancel Atlas calendar events in plain words.

    python3 -B backend/test_calendar_chat.py

THE FINDING (the tasks and scheduling review, 2026-12-12): Atlas has its own
calendar, on by default and shown in both apps, but chat could not write to it.
"Add dentist to my calendar Friday at 3" raised the Google connect card,
"schedule a meeting with Sam tomorrow at 2pm" proposed a Google event called
"Meeting", "lunch with Mom on Saturday at noon" was refused for having no time,
and moving or cancelling an event went to the model, which has no tool to write
a calendar. Now plain code reads the three sentences and writes through the
calendar's own add and change functions, one event at a time, with no card (the
calendar's ruling), and Google is used only where it can really be written and
is preferred.
"""
from __future__ import annotations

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
_CFG = tempfile.TemporaryDirectory(prefix="jarvis-calchat-cfg-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name
os.environ["JARVIS_CALENDAR_NO_REMINDERS"] = "1"
os.environ["TZ"] = "America/Los_Angeles"
if hasattr(time, "tzset"):
    time.tzset()

import jarvis_local_calendar as LC  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

PASSED, FAILED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-calchat-"))
_REAL_WRITABLE = Q._google_calendar_writable


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    def __init__(self, allowed, tier, outcome):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome


def world(name, google=False):
    """A scheduler and an empty Atlas calendar of their own; Saturday 12
    December 2026, 10:41 in the morning."""
    os.environ["JARVIS_CALENDAR_DB"] = str(TMP / f"{name}-calendar.db")
    os.environ["JARVIS_CALENDAR_SETTINGS"] = str(TMP / f"{name}-settings.json")
    Q._google_calendar_writable = (lambda: True) if google else (lambda: False)
    now = S.wall_to_epoch(2026, 12, 12, 10, 41)
    cards = []

    def gate(action, detail, prompt):
        cards.append(action)
        return Verdict(True, "ask", "approved")
    s = S.Scheduler(TMP / f"{name}.db", clock=lambda: now, gate=gate,
                    tier_of=lambda a: "ask", spawn=lambda fn: fn(), publish=lambda k, d: None)
    return s, now, cards


def say(text, s, now, conversation=None):
    return Q.answer(text, sched=s, now=now, conversation=conversation)


def events():
    return [LC._view(r) for r in LC._all_rows()]


def one(title):
    got = [e for e in events() if e["title"] == title]
    return got[0] if len(got) == 1 else None


def t_adds():
    s, now, cards = world("add")
    cases = (
        ("add dentist to my calendar friday at 3", "Dentist", "2026-12-18", "15:00", None),
        ("put lunch with Mom on my calendar saturday at noon", "Lunch with Mom",
         "2026-12-19", "12:00", None),
        ("schedule a meeting with Sam tomorrow at 2pm", "Meeting with Sam", "2026-12-13",
         "14:00", None),
        ("add a dentist appointment next wednesday at 10am", "Dentist appointment",
         "2026-12-16", "10:00", None),
        ("add Christmas party to my calendar on december 19 at 7pm", "Christmas party",
         "2026-12-19", "19:00", None),
        ("add team call to my calendar tomorrow from 2 to 3pm", "Team call", "2026-12-13",
         "14:00", "15:00"),
        ("add gym to my calendar tomorrow at 7am for an hour", "Gym", "2026-12-13", "07:00",
         "08:00"),
        ("put dinner with Jo on the calendar friday at 7", "Dinner with Jo", "2026-12-18",
         "19:00", None),
    )
    for text, title, date, at, end in cases:
        r = say(text, s, now)
        ev = one(title)
        check(f"{text!r} adds {title!r} on {date} at {at}",
              r is not None and r.intent == "calendar_add" and ev is not None
              and ev["date"] == date and ev["time"] == at and ev["end_time"] == end
              and "Atlas calendar" in r.reply and title in r.reply,
              (r and r.reply, ev))
    r = say("add Mom's birthday to my calendar on january 4", s, now)
    ev = one("Mom's birthday")
    check("a day with no time is an all-day event",
          ev is not None and ev["all_day"] and ev["date"] == "2027-01-04"
          and "all day" in r.reply, (r and r.reply, ev))
    r = say("add yoga to my calendar every monday at 6pm", s, now)
    ev = one("Yoga")
    check("'every Monday' repeats weekly from the next Monday",
          ev is not None and ev["recurrence"] == "weekly" and ev["date"] == "2026-12-14"
          and ev["time"] == "18:00" and "every week" in r.reply, (r and r.reply, ev))
    r = say("add lunch with Kim at Cafe Rio to my calendar sunday at 12:30", s, now)
    ev = one("Lunch with Kim")
    check("'at <place>' becomes the place, not the title",
          ev is not None and ev["place"] == "Cafe Rio", (r and r.reply, ev))
    r = say("add standup to my calendar tomorrow at 9 and remind me 15 minutes before", s, now)
    ev = one("Standup")
    check("'remind me 15 minutes before' is kept, not split off",
          ev is not None and ev["remind_minutes"] == 15 and "remind you 15 minutes" in r.reply,
          (r and r.reply, ev))
    check("adding raised no card", cards == [], cards)
    check("an add is not read-only", "calendar_add" not in Q.READ_ONLY_INTENTS)


def t_add_refusals():
    s, now, _ = world("refuse")
    r = say("add dentist to my calendar today at 9am", s, now)
    check("a time already gone today adds nothing",
          r is not None and "already passed" in r.reply and events() == [], r and r.reply)
    r = say("schedule a meeting", s, now)
    check("no time at all: asks for one, adds nothing",
          r is not None and r.intent == "calendar_add" and "What day and time" in r.reply
          and events() == [], r and r.reply)
    r = say("add gym to my calendar every other week at 6pm", s, now)
    check("a repeat the calendar cannot keep is not guessed",
          (r is None or r.intent != "calendar_add") and events() == [], r and r.reply)
    r = say("add milk to my shopping list", s, now)
    check("a list item is still a list item", r is not None and r.intent != "calendar_add",
          r and r.intent)
    LC.set_on(False)
    r = say("add dentist to my calendar friday at 3", s, now)
    check("calendar off: says so, adds nothing",
          r is not None and "switched off" in r.reply and events() == [], r and r.reply)
    LC.set_on(True)


def t_which_calendar():
    s, now, _ = world("which", google=True)
    r = say("add dentist to my calendar friday at 3", s, now, conversation="c-cal-1")
    check("Google writable, no preference: asks which calendar",
          r is not None and "Which calendar" in r.reply and events() == [], r and r.reply)
    r = say("1", s, now, conversation="c-cal-1")
    check("picking the Atlas calendar adds it there",
          r is not None and r.intent == "calendar_add" and one("Dentist") is not None,
          r and r.reply)
    LC.settings_path().write_text('{"on": true, "changed": 0, "preferred": "local"}',
                                  encoding="utf-8")
    r = say("add gym to my calendar friday at 6pm", s, now, conversation="c-cal-2")
    check("preferring the Atlas calendar: no question",
          r is not None and r.intent == "calendar_add" and one("Gym") is not None, r and r.reply)
    Q._google_calendar_writable = lambda: False
    LC.settings_path().write_text('{"on": true, "changed": 0, "preferred": "google"}',
                                  encoding="utf-8")
    r = say("add yoga to my calendar friday at 7am", s, now, conversation="c-cal-3")
    check("Google preferred but not writable: the Atlas calendar, said so",
          r is not None and "Atlas calendar" in r.reply and one("Yoga") is not None,
          r and r.reply)


def t_moves():
    s, now, cards = world("move")
    say("add dentist to my calendar tuesday at 3pm", s, now)
    r = say("move my dentist to 4pm", s, now)
    ev = one("Dentist")
    check("a clock alone keeps the event's own day",
          r is not None and r.intent == "calendar_move" and ev["date"] == "2026-12-15"
          and ev["time"] == "16:00", (r and r.reply, ev))
    r = say("move dentist to thursday", s, now)
    ev = one("Dentist")
    check("a day alone keeps the event's own time",
          ev["date"] == "2026-12-17" and ev["time"] == "16:00", (r and r.reply, ev))
    say("add team call to my calendar monday from 2 to 3pm", s, now)
    r = say("reschedule team call to tuesday at 10am", s, now)
    ev = one("Team call")
    check("a move keeps the event's length",
          ev["date"] == "2026-12-15" and ev["time"] == "10:00" and ev["end_time"] == "11:00",
          (r and r.reply, ev))
    r = say("move dentist to today at 9am", s, now)
    check("moving into the past changes nothing",
          r is not None and "already passed" in r.reply and one("Dentist")["time"] == "16:00",
          r and r.reply)
    r = say("move the gym to friday", s, now)
    check("no such event: says so, nothing changed",
          r is not None and "could not find" in r.reply, r and r.reply)
    bank = s.add_at("reminder", S.wall_to_epoch(2026, 12, 15, 15, 0), "call the bank")
    r = say("move call the bank to 5pm", s, now)
    job = [j for j in s.listed() if j["id"] == bank["id"]][0]
    check("a name that is only a reminder moves the reminder",
          r is not None and r.intent == "reminder_move"
          and time.localtime(job["due"]).tm_hour == 17, (r and r.reply, job))
    check("moves raised no card", cards == [], cards)


def t_cancels():
    s, now, cards = world("cancel")
    say("add dentist to my calendar tuesday at 3pm", s, now)
    say("schedule a meeting with Sam tomorrow at 2pm", s, now)
    r = say("cancel my dentist appointment", s, now)
    check("'cancel my dentist appointment' removes the Dentist event only",
          r is not None and r.intent == "calendar_cancel" and one("Dentist") is None
          and one("Meeting with Sam") is not None, r and r.reply)
    r = say("cancel the meeting with sam", s, now)
    check("'cancel the meeting with Sam' removes it", one("Meeting with Sam") is None,
          r and r.reply)
    r = say("delete lunch with mom from my calendar", s, now)
    check("nothing to cancel: says so", r is not None and "could not find" in r.reply,
          r and r.reply)
    say("add call with Ann to my calendar monday at 9am", s, now)
    say("add call with Bo to my calendar tuesday at 9am", s, now)
    r = say("delete call from my calendar", s, now)
    check("two fit, no chat: nothing removed", r is not None and len(events()) == 2,
          r and r.reply)
    r = say("delete call from my calendar", s, now, conversation="c-cal-9")
    check("two fit in a chat: offers numbered choices",
          r is not None and "Which one" in r.reply and len(events()) == 2, r and r.reply)
    r = say("2", s, now, conversation="c-cal-9")
    check("picking the second removes only that one",
          r is not None and r.intent == "calendar_cancel" and len(events()) == 1
          and one("Call with Ann") is not None, (r and r.reply, events()))
    for text in ("cancel all my appointments", "delete everything from my calendar"):
        r = say(text, s, now)
        check(f"{text!r} is never a bulk delete", len(events()) == 1
              and (r is None or r.intent != "calendar_cancel"), r and (r.intent, r.reply))
    check("cancels raised no card", cards == [], cards)


def t_live_voice():
    s, now, _ = world("live")
    r = Q.answer("add dentist to my calendar friday at 3", sched=s, now=now, live=True)
    check("Atlas Live adds through the same path",
          r is not None and r.intent == "calendar_add" and one("Dentist") is not None,
          r and r.reply)
    r = Q.answer("cancel my dentist appointment", sched=s, now=now, live=True)
    check("Atlas Live cancels through the same path", one("Dentist") is None, r and r.reply)
    r = Q.answer("add dentist to my calendar friday at 3", sched=s, now=now, private=True)
    check("a private chat writes nothing", events() == [], r and r.reply)


def main():
    for fn in (t_adds, t_add_refusals, t_which_calendar, t_moves, t_cancels, t_live_voice):
        try:
            fn()
        except Exception:                                       # noqa: BLE001
            FAILED.append(fn.__name__)
            print("FAIL", fn.__name__)
            traceback.print_exc()
    Q._google_calendar_writable = _REAL_WRITABLE
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
