"""test_reminder_list_cancel.py - list and cancel reminders in plain words.

    python3 -B backend/test_reminder_list_cancel.py

THE FINDING (the tasks and scheduling review, 2026-12-12): timers and alarms
could be listed and cancelled by code, but "what reminders do I have" and
"cancel the bank reminder" went to the model, which on the owner's PC was hit or
miss. Now plain code answers both: a list reads the scheduler and changes
nothing; a cancel deletes exactly ONE reminder with no card, asks which when
several fit, says so when none fit, and never clears them all at once.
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
_CFG = tempfile.TemporaryDirectory(prefix="jarvis-rlist-cfg-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name
os.environ["TZ"] = "America/Los_Angeles"
if hasattr(time, "tzset"):
    time.tzset()

import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

PASSED, FAILED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-rlist-"))


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    def __init__(self, allowed, tier, outcome):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome


def world(name):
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


def ids(s):
    return sorted(j["id"] for j in s.listed() if j["kind"] == "reminder")


def t_lists():
    s, now, cards = world("list")
    r = say("what reminders do I have", s, now)
    check("none set: says so", r is not None and r.intent == "reminder_list"
          and "no reminders" in r.reply, r and r.reply)
    s.add_at("reminder", S.wall_to_epoch(2026, 12, 15, 15, 0), "call the bank")
    s.add_at("reminder", S.wall_to_epoch(2026, 12, 18, 14, 0), "the dentist")
    s.add_at("alarm", S.wall_to_epoch(2026, 12, 13, 7, 0), "")
    for text in ("what reminders do I have", "what are my reminders", "show my reminders",
                 "list all my reminders", "any reminders", "do I have any reminders",
                 "show me my reminders please"):
        r = say(text, s, now)
        check(f"{text!r} lists both, with their times",
              r is not None and r.intent == "reminder_list" and "call the bank" in r.reply
              and "Tuesday" in r.reply and "the dentist" in r.reply
              and r.reply.startswith("2 reminders"), r and r.reply)
    check("listing raised no card and changed nothing", cards == [] and len(ids(s)) == 2)
    check("a list is a read-only intent", "reminder_list" in Q.READ_ONLY_INTENTS)
    check("a cancel is not read-only", "reminder_cancel" not in Q.READ_ONLY_INTENTS)


def t_cancels_one():
    s, now, cards = world("cancel")
    bank = s.add_at("reminder", S.wall_to_epoch(2026, 12, 15, 15, 0), "call the bank")
    dent = s.add_at("reminder", S.wall_to_epoch(2026, 12, 18, 14, 0), "the dentist")
    r = say("cancel the bank reminder", s, now)
    check("cancel by name deletes that one only",
          r is not None and r.intent == "reminder_cancel" and ids(s) == [dent["id"]]
          and "call the bank" in r.reply, (r and r.reply, ids(s)))
    r = say("cancel the gym reminder", s, now)
    check("no match: says so, nothing deleted",
          r is not None and "could not find" in r.reply and ids(s) == [dent["id"]], r and r.reply)
    r = say("delete the reminder about the dentist", s, now)
    check("'the reminder about X' works too", ids(s) == [], (r and r.reply, ids(s)))
    check("no card for a cancel", cards == [], cards)


def t_never_guesses_or_clears_all():
    s, now, _ = world("guess")
    a = s.add_at("reminder", S.wall_to_epoch(2026, 12, 15, 15, 0), "call the bank")
    b = s.add_at("reminder", S.wall_to_epoch(2026, 12, 16, 15, 0), "call the plumber")
    both = sorted([a["id"], b["id"]])
    r = say("cancel the call reminder", s, now)
    check("two fit, no chat: asks which, nothing deleted",
          r is not None and "More than one" in r.reply and ids(s) == both, r and r.reply)
    r = say("cancel the call reminder", s, now, conversation="c-test-1")
    check("two fit in a chat: offers numbered choices",
          r is not None and "Which one" in r.reply and ids(s) == both, r and r.reply)
    r = say("2", s, now, conversation="c-test-1")
    check("picking the second cancels only that one",
          r is not None and r.intent == "reminder_cancel" and len(ids(s)) == 1, (r and r.reply, ids(s)))
    for text in ("cancel all reminders", "cancel all my reminders", "delete every reminder"):
        r = say(text, s, now)
        check(f"{text!r} is never a bulk delete here", len(ids(s)) == 1
              and (r is None or r.intent != "reminder_cancel"), r and (r.intent, r.reply))


def t_leaves_other_lanes_alone():
    s, now, _ = world("lanes")
    s.add_at("reminder", S.wall_to_epoch(2026, 12, 15, 15, 0), "call Mum")
    r = say("delete that reminder", s, now)
    check("'delete that reminder' is the undo lane's, not a cancel by name",
          (r is None or r.intent != "reminder_cancel") and len(ids(s)) == 1,
          r and (r.intent, r.reply))
    i = Q.match("turn off the personalize jarvis reminder", now)
    check("'turn off the ... reminder' stays a settings sentence",
          i is None or i.name != "reminder_cancel", i)
    r = say("delete the reminder about the dentist", s, now)
    check("no timed reminder fits 'about the dentist': the next-time lane answers",
          r is None or r.intent != "reminder_cancel", r and (r.intent, r.reply))


def main():
    for fn in (t_lists, t_cancels_one, t_never_guesses_or_clears_all,
               t_leaves_other_lanes_alone):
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
