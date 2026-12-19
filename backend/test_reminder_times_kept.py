"""test_reminder_times_kept.py - three wrong times found by the scheduling review.

    python3 -B backend/test_reminder_times_kept.py

THE FINDINGS (the tasks and scheduling review, 2026-12-12), each one read by
plain code with no model:
  1. "wake me up at 7", said at 10:41, set the alarm for 19:00 today. Waking up
     is the morning, so a bare hour after "wake me" is now the next morning's.
     "set an alarm for 7" keeps its own pinned rule (the next 7 o'clock).
  2. "move the bank reminder to 4pm" moved Tuesday's 3pm reminder to 4pm TODAY.
     A move that names only a clock now keeps the reminder's own day, and a move
     that names only a day keeps its own clock.
  3. "push the bank reminder back an hour" was not understood at all. A move BY
     a length of time now works from the reminder's own time.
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

require_shipped("jarvis_schedule.py", "jarvis_quick.py")
_CFG = tempfile.TemporaryDirectory(prefix="jarvis-kept-cfg-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name
os.environ["TZ"] = "America/Los_Angeles"
if hasattr(time, "tzset"):
    time.tzset()

import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

PASSED, FAILED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-kept-"))


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    def __init__(self, allowed, tier, outcome):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome


def world(name):
    now = S.wall_to_epoch(2026, 12, 12, 10, 41)          # a Saturday morning
    s = S.Scheduler(TMP / f"{name}.db", clock=lambda: now,
                    gate=lambda *a: Verdict(True, "ask", "approved"),
                    tier_of=lambda a: "ask", spawn=lambda fn: fn(), publish=lambda k, d: None)
    return s, now


def wall(ts):
    lt = time.localtime(ts)
    return (lt.tm_year, lt.tm_mon, lt.tm_mday, lt.tm_hour, lt.tm_min)


def say(text, s, now):
    return Q.answer(text, sched=s, now=now)


def t_wake_me_is_the_morning():
    _s, now = world("wake")
    for text, want in (("wake me up at 7", (2026, 12, 13, 7, 0)),
                       ("wake me at 6:30", (2026, 12, 13, 6, 30)),
                       ("wake me up at 11", (2026, 12, 12, 11, 0)),   # still ahead today
                       ("wake me up at 7pm", (2026, 12, 12, 19, 0)),  # said pm: kept
                       ("set an alarm for 7", (2026, 12, 12, 19, 0))):  # pinned rule kept
        i = Q.match(text, now)
        got = wall(i.f["when"].at) if i is not None and i.name == "alarm_set" else None
        check(f"{text!r} -> {want[3]:02d}:{want[4]:02d} on the {want[2]}th", got == want, got)


def t_move_keeps_the_day_or_the_clock():
    s, now = world("keep")
    bank = s.add_at("reminder", S.wall_to_epoch(2026, 12, 15, 15, 0), "call the bank")
    r = say("move the bank reminder to 4pm", s, now)
    check("a clock only keeps Tuesday", wall(s.job(bank["id"])["due"]) == (2026, 12, 15, 16, 0),
          (r and r.reply, wall(s.job(bank["id"])["due"])))
    check("... and the answer says Tuesday", r is not None and "Tuesday" in r.reply, r and r.reply)
    r = say("move the bank reminder to Monday", s, now)
    check("a day only keeps 16:00", wall(s.job(bank["id"])["due"]) == (2026, 12, 14, 16, 0),
          (r and r.reply, wall(s.job(bank["id"])["due"])))
    r = say("move the bank reminder to Friday at 9am", s, now)
    check("a day and a clock are both taken as said",
          wall(s.job(bank["id"])["due"]) == (2026, 12, 18, 9, 0), wall(s.job(bank["id"])["due"]))
    today = s.add_at("reminder", S.wall_to_epoch(2026, 12, 12, 12, 0), "feed the fish")
    r = say("move the fish reminder to 9am", s, now)
    check("a clock gone on its own day moves to the next one, said plainly",
          wall(s.job(today["id"])["due"]) == (2026, 12, 13, 9, 0) and "tomorrow" in r.reply,
          (r and r.reply, wall(s.job(today["id"])["due"])))


def t_move_by_a_length_of_time():
    s, now = world("shift")
    bank = s.add_at("reminder", S.wall_to_epoch(2026, 12, 15, 15, 0), "call the bank")
    for text, want in (("push the bank reminder back an hour", (2026, 12, 15, 16, 0)),
                       ("push my bank reminder back by 30 minutes", (2026, 12, 15, 16, 30)),
                       ("delay the bank reminder 2 hours", (2026, 12, 15, 18, 30)),
                       ("move the bank reminder 45 minutes later", (2026, 12, 15, 19, 15)),
                       ("move the bank reminder up an hour", (2026, 12, 15, 18, 15)),
                       ("move the bank reminder half an hour earlier", (2026, 12, 15, 17, 45))):
        r = say(text, s, now)
        got = wall(s.job(bank["id"])["due"])
        check(f"{text!r} -> {want[3]:02d}:{want[4]:02d}",
              r is not None and r.intent == "reminder_move" and got == want, (r and r.reply, got))
    before = s.job(bank["id"])["due"]
    r = say("move the bank reminder forward an hour", s, now)
    check("'forward' is not guessed at", s.job(bank["id"])["due"] == before
          and (r is None or r.intent != "reminder_move"), r and r.reply)
    soon = s.add_at("reminder", S.wall_to_epoch(2026, 12, 12, 11, 0), "stretch")
    r = say("move the stretch reminder up an hour", s, now)
    check("moving into the past changes nothing and says so",
          r is not None and "already passed" in r.reply
          and wall(s.job(soon["id"])["due"]) == (2026, 12, 12, 11, 0), r and r.reply)


def main():
    for fn in (t_wake_me_is_the_morning, t_move_keeps_the_day_or_the_clock,
               t_move_by_a_length_of_time):
        try:
            fn()
        except Exception:                                       # noqa: BLE001
            FAILED.append(fn.__name__)
            print("FAIL", fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
