#!/usr/bin/env python3
"""test_schedule_yearly.py - every N months and every year (2026-12-12).

    python -B backend/test_schedule_yearly.py

The owner's "build all of it" for the life-admin ideas starts here: renewals,
checkups, car service and filters repeat yearly or every few months, and the
scheduler could only say days, weeks, a weekday or one day a month. This proves,
against the real modules:
  * `check_rule` accepts `{"every": "months", ...}` and `{"every": "year", ...}`,
    refuses a bad month, a day the month never has, and more than 24 months;
  * `next_run` steps whole months from the start month, clamps the 31st to a
    short month's last day, and puts 29 February on the 28th in other years;
  * `rule_words` says each one in plain words;
  * chat understands "every year on March 14", "every 6 months", "every 3 months
    on the 15th at 8am" and "every month on the 1st", with 09:00 when no time
    is said;
  * the `set_reminder` tool reaches both through `when` in plain words (its schema
    is unchanged: it had no token room left).
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("TZ", "America/Los_Angeles")
if hasattr(time, "tzset"):
    time.tzset()
sys.path.insert(0, str(Path(__file__).resolve().parent))

import jarvis_agent as A  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

NOW = S.wall_to_epoch(2026, 12, 12, 10, 0)
PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("ok    %s" % name)
    else:
        FAIL += 1
        print("FAIL  %s%s" % (name, ("  (%s)" % (detail,)) if detail else ""))


def ymd(t):
    lt = time.localtime(t)
    return (lt.tm_year, lt.tm_mon, lt.tm_mday, lt.tm_hour, lt.tm_min)


def refused(rule):
    try:
        S.check_rule(rule, NOW)
    except ValueError as e:
        return str(e)
    return ""


def t_months():
    r = S.check_rule({"every": "months", "months": 6, "day": 15, "at": "09:00"}, NOW)
    check("every 6 months is accepted, anchored to today", r["every"] == "months"
          and r["months"] == 6 and r["day"] == 15 and isinstance(r["start"], float), r)
    got = [ymd(t) for t in S.next_runs(r, NOW, 3)]
    check("every 6 months on the 15th: Dec, Jun, Dec",
          got == [(2026, 12, 15, 9, 0), (2027, 6, 15, 9, 0), (2027, 12, 15, 9, 0)], got)
    r = S.check_rule({"every": "months", "months": 3, "day": 31, "at": "09:00",
                      "start": "2026-11-01"}, NOW)
    got = [ymd(t)[:3] for t in S.next_runs(r, NOW, 3)]
    check("the 31st is the last day of a short month, and a passed one is skipped",
          got == [(2027, 2, 28), (2027, 5, 31), (2027, 8, 31)], got)
    check("rule words name the count, the day and the start month",
          S.rule_words(r) == "every 3 months on the 31st at 09:00, starting November",
          S.rule_words(r))
    check("25 months is refused", "24" in refused(
        {"every": "months", "months": 25, "day": 1, "at": "09:00"}))
    check("no day is refused", "day" in refused({"every": "months", "months": 2, "at": "09:00"}))


def t_year():
    r = S.check_rule({"every": "year", "month": 2, "day": 29, "at": "08:00"}, NOW)
    got = [ymd(t)[:3] for t in S.next_runs(r, NOW, 3)]
    check("29 February is the 28th in other years",
          got == [(2027, 2, 28), (2028, 2, 29), (2029, 2, 28)], got)
    check("yearly words", S.rule_words(r) == "every year on 29 February at 08:00",
          S.rule_words(r))
    later = S.check_rule({"every": "year", "month": 12, "day": 12, "at": "11:00"}, NOW)
    check("a date later today goes off today",
          ymd(S.next_run(later, NOW)) == (2026, 12, 12, 11, 0))
    check("30 February is refused in words", refused(
        {"every": "year", "month": 2, "day": 30, "at": "09:00"}) == "February has no day 30")
    check("month 13 is refused", "month" in refused(
        {"every": "year", "month": 13, "day": 1, "at": "09:00"}))
    check("the old kinds sentence names both new ones",
          "every N months" in S._RULE_KINDS and "every year" in S._RULE_KINDS)


def t_chat_words():
    cases = {
        "every year on march 14": {"every": "year", "month": 3, "day": 14, "at": "09:00"},
        "on 14 march every year at 8am": {"every": "year", "month": 3, "day": 14,
                                          "at": "08:00"},
        "every march 14 at 7pm": {"every": "year", "month": 3, "day": 14, "at": "19:00"},
        "every 6 months": {"every": "months", "months": 6, "day": 12, "at": "09:00"},
        "every 3 months on the 15th at 8am": {"every": "months", "months": 3, "day": 15,
                                              "at": "08:00"},
        "every month on the 1st": {"every": "month", "day": 1, "at": "09:00"},
    }
    for words, want in cases.items():
        w = Q.parse_when(Q.normalise(words), NOW, "reminder")
        check("chat reads %r" % words, w is not None and w.rule == want, w and w.rule)
    w = Q.parse_when(Q.normalise("every year on march 14"), NOW, "reminder")
    check("no time said is marked as a default time", w.default_time is True)
    for words in ("every month", "every year"):
        check("%r alone is left to the tools" % words,
              Q.parse_when(Q.normalise(words), NOW, "reminder") is None)
    i = Q.match("remind me to renew my car tabs every year on august 1", NOW)
    check("a whole yearly reminder sentence is understood",
          i is not None and i.name == "reminder_set"
          and i.f["text"] == "renew my car tabs"
          and i.f["when"].rule == {"every": "year", "month": 8, "day": 1, "at": "09:00"},
          i and i.f)


class FakeSched:
    def __init__(self):
        self.repeats = []

    def add_repeat(self, kind, rule, text, source="x", **kw):
        rule = S.check_rule(rule, NOW)
        self.repeats.append(rule)
        return {"id": "j", "text": text, "state": "active", "rule": rule, "kind": kind,
                "due": None, "next": []}


def t_tool():
    # The tool's schema is NOT widened: set_reminder is on every short-list
    # turn and both its own budget (320) and the short list's (1,810) had no
    # room left. The model reaches a yearly rule through `when` in plain
    # words, which the same grammar the chat uses now reads.
    sched = FakeSched()
    out = A._schedule_run("set_reminder", {"text": "renew passport",
                                           "when": "every year on 14 March at 9am"},
                          sched, NOW)
    check("`when` in plain words sets a yearly reminder", out.get("ok") is True
          and sched.repeats and sched.repeats[-1]["every"] == "year", (out, sched.repeats))
    sched = FakeSched()
    out = A._schedule_run("set_reminder", {"text": "renew passport", "repeat": {
        "every": "year", "month": 3, "day_of_month": 14, "at": "09:00"}}, sched, NOW)
    check("a yearly reminder from the tool reaches the engine", out.get("ok") is True
          and sched.repeats and sched.repeats[0]["every"] == "year"
          and sched.repeats[0]["day"] == 14, (out, sched.repeats))
    out = A._schedule_run("set_reminder", {"text": "car service", "repeat": {
        "every": "months", "months": 6, "day_of_month": 1, "at": "09:00"}}, sched, NOW)
    check("an every-6-months reminder from the tool reaches the engine",
          out.get("ok") is True and sched.repeats[-1]["months"] == 6, out)


if __name__ == "__main__":
    for fn in (t_months, t_year, t_chat_words, t_tool):
        fn()
    print("\n%d passed, %d failed" % (PASS, FAIL))
    sys.exit(1 if FAIL else 0)
