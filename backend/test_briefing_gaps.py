"""test_briefing_gaps.py - three gaps the morning briefing now spots
(the noticing-gaps review, 2026-12-12).

    python3 -B backend/test_briefing_gaps.py

  1. DOUBLE BOOKINGS. Two ordinary timed events at the same time. The travel
     check skipped a plain overlap on purpose, so "Dentist 10:00-11:00" and
     "Call with Sam 10:30-11:00" said nothing.
  2. A BILL WITH NO REMINDER. The Bills part spotted a bill in the mail and
     never said whether anything would remind the owner to pay it.
  3. TO-DOS WAITING WITH NO DATE. An undated to-do added two or more weeks
     ago gets one plain line in the to-do summary.

Each rule is proved to BITE and to stay QUIET where it should: all-day
entries, touching events, one event on two calendars, a clash already over,
a bill that a reminder names, a dated or paused or fresh to-do, a scheduler
that cannot be read. Pure functions and fakes; no model, no network, no card.
"""
from __future__ import annotations

import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_calendar.py", "jarvis_briefing.py", "jarvis_schedule.py")

import jarvis_briefing as B  # noqa: E402
import jarvis_calendar as CAL  # noqa: E402

PASSED, FAILED = [], []
DAY = 86400.0


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def ev(summary, start, end, **kw):
    row = {"summary": summary, "start": start, "end": end, "location": "", "uid": summary}
    row.update(kw)
    return row


# --------------------------------------------------------------------------
#   1. double bookings
# --------------------------------------------------------------------------

def t_double_bookings():
    day = [ev("Dentist", "20261214T100000", "20261214T110000"),
           ev("Call with Sam", "20261214T103000", "20261214T110000"),
           ev("Lunch", "20261214T120000", "20261214T130000")]
    rows = CAL.detect_double_bookings(day)
    check("an overlap of two ordinary events is named", len(rows) == 1, str(rows))
    r = rows[0] if rows else {}
    check("the line names both events, their times and the overlap",
          r.get("said") == '"Dentist" (10:00-11:00) and "Call with Sam" (10:30-11:00) '
                           "overlap by 30 minutes - one of them may need moving.",
          r.get("said"))
    check("the row says what kind of clash it is", r.get("kind") == "double_booked", str(r))

    touching = [ev("A", "20261214T090000", "20261214T100000"),
                ev("B", "20261214T100000", "20261214T110000")]
    check("events that only touch do not clash", CAL.detect_double_bookings(touching) == [])

    allday = [ev("Holiday", "20261214", "20261215"),
              ev("Standup", "20261214T090000", "20261214T091500")]
    check("an all-day entry never clashes with a meeting",
          CAL.detect_double_bookings(allday) == [])

    twice = [ev("Standup", "20261214T090000", "20261214T091500", uid="x1"),
             ev("Standup", "20261214T090000", "20261214T091500", uid="x2")]
    check("one event on two calendars is not a clash", CAL.detect_double_bookings(twice) == [])
    same_uid = [ev("Standup", "20261214T090000", "20261214T091500", uid="u"),
                ev("Standup moved", "20261214T090500", "20261214T092000", uid="u")]
    check("two rows with the same uid are one event", CAL.detect_double_bookings(same_uid) == [])

    flight = [ev("Flight LHR to JFK", "20261214T100000", "20261214T180000"),
              ev("Board meeting", "20261214T110000", "20261214T120000")]
    check("a clash with a flight is left to the travel check (never said twice)",
          CAL.detect_double_bookings(flight) == [])

    noend = [ev("Open slot", "20261214T100000", ""),
             ev("Call", "20261214T100000", "20261214T103000")]
    check("an event with no end is left out", CAL.detect_double_bookings(noend) == [])

    over_at = time.mktime(datetime(2026, 12, 14, 11, 30).timetuple())
    check("a clash that is already over is not said",
          CAL.detect_double_bookings(day, now=over_at) == [])
    during = time.mktime(datetime(2026, 12, 14, 10, 45).timetuple())
    check("a clash still going is said", len(CAL.detect_double_bookings(day, now=during)) == 1)

    many = [ev(f"M{i}", "20261214T090000", "20261214T100000") for i in range(5)]
    check("a pile-up is capped", len(CAL.detect_double_bookings(many)) == CAL.MAX_DOUBLE_BOOKINGS)

    sec = B._clash_section(rows)
    check("the briefing has a Calendar clashes part for it",
          sec and sec["key"] == "clashes" and sec["title"] == B.CLASH_TITLE
          and sec["summary"] == "1 pair of events overlap today." and sec["items"] == [r["said"]],
          str(sec))
    check("no clash, no part", B._clash_section([]) is None)


# --------------------------------------------------------------------------
#   2. bills with no reminder
# --------------------------------------------------------------------------

class Sched:
    def __init__(self, listed=(), todos=(), boom=False):
        self._l, self._t, self.boom = list(listed), list(todos), boom

    def listed(self):
        if self.boom:
            raise RuntimeError("database locked")
        return self._l

    def todos(self, list_name=None):
        return self._t

    def lists(self):
        return []


def bills(*lines):
    return {"key": "bills", "title": B.BILLS_TITLE, "state": "ok",
            "summary": B._plural(len(lines), "bill") + " in your unread email.",
            "items": list(lines)}


def t_bills():
    s = Sched(listed=[{"kind": "reminder", "state": "active", "text": "Pay Comcast"},
                      {"kind": "reminder", "state": "done", "text": "pay Netflix"}],
              todos=[{"text": "Water bill - City of Everett", "state": "active"}])
    got = B.bills_reminder_gaps(bills("Comcast: bill due", "City of Everett: invoice",
                                      "Netflix: payment due"), s)
    check("a bill a reminder names is left as it is", got["items"][0] == "Comcast: bill due",
          str(got["items"]))
    check("a bill a to-do names (one telling word is enough) is left as it is",
          got["items"][1] == "City of Everett: invoice", str(got["items"]))
    check("a bill only a FINISHED reminder names is marked",
          got["items"][2] == "Netflix: payment due" + B.NO_REMINDER, str(got["items"]))
    check("the summary says how many have no reminder",
          got["summary"] == "3 bills in your unread email. 1 has no reminder set.",
          got["summary"])

    one = B.bills_reminder_gaps(bills("Your Bank: statement due"),
                                Sched(listed=[{"kind": "reminder", "state": "active",
                                               "text": "call the bank"}]))
    check("a filler word alone ('bank') is not a match",
          one["items"] == ["Your Bank: statement due" + B.NO_REMINDER]
          and one["summary"].endswith("It has no reminder set."), str(one))

    all_set = bills("Comcast: bill due")
    check("every bill covered changes nothing",
          B.bills_reminder_gaps(all_set, s) is all_set)
    failed = {"key": "bills", "state": "failed", "summary": "Not read.", "items": []}
    check("a part that was not read comes back untouched",
          B.bills_reminder_gaps(failed, s) is failed)
    broken = bills("Netflix: payment due")
    check("a scheduler that cannot be read changes nothing (no wrong line)",
          B.bills_reminder_gaps(broken, Sched(boom=True)) is broken)


# --------------------------------------------------------------------------
#   3. to-dos waiting with no date
# --------------------------------------------------------------------------

def t_stale_todos():
    now = 2_000_000_000.0
    todos = [{"text": "Fix the gate", "created": now - 20 * DAY, "due": None, "state": "active"},
             {"text": "Renew passport", "created": now - 30 * DAY, "due": now + DAY,
              "state": "active"},
             {"text": "Sort photos", "created": now - 40 * DAY, "due": None, "state": "paused"},
             {"text": "Buy bulbs", "created": now - 2 * DAY, "due": None, "state": "active"},
             {"text": "Old one", "created": now - 15 * DAY, "due": None, "state": "active"}]
    old = B.stale_todos(todos, now)
    check("only active, undated to-dos two weeks old or more count",
          [t["text"] for t in old] == ["Fix the gate", "Old one"], str(old))
    sec = B._todo_section(Sched(todos=todos), now)
    check("the to-do summary says so in one plain line",
          sec["summary"] == "5 open items. 2 have waited over 2 weeks with no date.",
          sec["summary"])
    fresh = B._todo_section(Sched(todos=todos[1:2] + todos[3:4]), now)
    check("no old undated to-do, no extra words", fresh["summary"] == "2 open items.",
          fresh["summary"])
    lone = B._todo_section(Sched(todos=todos[:1]), now)
    check("a single old to-do reads naturally",
          lone["summary"] == "1 open item. It has waited over 2 weeks with no date.",
          lone["summary"])


# --------------------------------------------------------------------------
#   4. through the real build(), with a real scheduler
# --------------------------------------------------------------------------

def t_through_build():
    import shutil
    import tempfile
    import jarvis_schedule as S
    tmp = Path(tempfile.mkdtemp(prefix="jarvis-brief-gaps-"))
    now = time.mktime(datetime(2026, 12, 14, 7, 0).timetuple())
    sched = S.Scheduler(tmp / "s.db", clock=lambda: now,
                        gate=lambda *a: None, tier_of=lambda a: "ask")
    day = [ev("Dentist", "20261214T100000", "20261214T110000"),
           ev("Call with Sam", "20261214T103000", "20261214T110000")]
    keep_src, keep_read = B.sources, B._read_calendar

    def sources(deps=None):
        out = keep_src(deps)
        out["calendar"] = dict(out.get("calendar") or {}, state="on", said="")
        return out

    def read(now_, deps, seen=None):
        if seen is not None:
            seen["events"] = day
        return B._section("calendar", "Calendar", "ok", "2 events today.",
                          ["10:00 Dentist", "10:30 Call with Sam"])
    B.sources, B._read_calendar = sources, read
    try:
        b = B.build(sched=sched, now=now, deps=B.Deps(tools_enabled=lambda: set(),
                                                      pending_count=lambda: 0))
    finally:
        B.sources, B._read_calendar = keep_src, keep_read
        shutil.rmtree(tmp, ignore_errors=True)
    keys = [x.get("key") for x in b["sections"]]
    check("a real briefing carries the Calendar clashes part after the calendar",
          "clashes" in keys and keys.index("clashes") > keys.index("calendar"), str(keys))
    check("... and the Pulse's where-to-look strip names the clash",
          any("overlap by 30 minutes" in x for x in b["pulse"]["where_to_look"]),
          str(b["pulse"]))
    check("... and the calendar is listed as read (the titles are outside text)",
          B.CALENDAR_ACTION in b["read"], str(b["read"]))


def main():
    for t in (t_double_bookings, t_bills, t_stale_todos, t_through_build):
        try:
            t()
        except Exception as exc:  # a crash is a failure, never a skip
            check(f"{t.__name__} ran", False, repr(exc))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
