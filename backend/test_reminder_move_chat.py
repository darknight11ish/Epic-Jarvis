"""test_reminder_move_chat.py - move a reminder's time by chat, and cancel after a lookup.

    python3 -B backend/test_reminder_move_chat.py

THE FINDINGS (field test 2026-12-06, checks 75-77). "Move the test plant reminder
to 10am" got "I'm not able to edit reminders directly through this conversation",
and in a chat that had earlier looked up chat history, "cancel the cactus
reminder" - typed by the owner - got "shaped by outside text, type it directly".

WHAT THIS PROVES, with a hand-moved clock and a scratch database:
  1. "move my plant reminder to 10am" (and five other shapes) is read by code and
     moves ONE existing reminder in place, with no card and no model.
  2. It never guesses: no match, two matches, a time already past, a repeat, and
     a sentence with no reminder/alarm noun all change nothing.
  3. cancel/snooze are no longer refused only because an EARLIER turn read
     something (the conversation latch), but ARE still refused when this turn
     read something, or the newest message was not typed. set/edit keep the full
     guard.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_schedule.py", "jarvis_quick.py", "jarvis_agent.py")
_CFG = tempfile.TemporaryDirectory(prefix="jarvis-move-cfg-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name

import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

PASSED, FAILED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-move-"))


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    def __init__(self, allowed, tier, outcome):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome


def world(name):
    now = S.wall_to_epoch(2026, 12, 8, 8, 0)
    clock = lambda: now  # noqa: E731
    cards = []

    def gate(action, detail, prompt):
        cards.append(action)
        return Verdict(True, "ask", "approved")
    s = S.Scheduler(TMP / f"{name}.db", clock=clock, gate=gate, tier_of=lambda a: "ask",
                    spawn=lambda fn: fn(), publish=lambda k, d: None)
    return s, now, cards


def say(text, s, now):
    return Q.answer(text, sched=s, now=now)


def t_moves_one_reminder():
    s, now, cards = world("one")
    j = s.add_at("reminder", S.wall_to_epoch(2026, 12, 8, 9, 0), "water the test plant")
    for i, text in enumerate(("move the test plant reminder to 10am",
                              "Move my water the test plant reminder to 10am.",
                              "change the time of the test plant reminder to 10am",
                              "reschedule the test plant reminder for 10am",
                              "can you push my test plant reminder to 10am",
                              "postpone the test plant alarm until 10am")):
        s.act(j["id"], "edit", fields={"when": S.wall_to_epoch(2026, 12, 8, 9, 0)})
        r = say(text, s, now)
        due = s.job(j["id"]).get("due")
        check(f"shape {i + 1} moved it to 10:00: {text!r}",
              r is not None and r.intent == "reminder_move"
              and due == S.wall_to_epoch(2026, 12, 8, 10, 0), (r and r.reply, due))
    check("no card for a move", cards == [], cards)
    check("still ONE reminder", len(s.listed()) == 1, s.listed())
    r = say("move the test plant reminder to 10am", s, now)
    check("the answer names the time", "10" in r.reply, r.reply)


def t_never_guesses():
    s, now, _ = world("guess")
    a = s.add_at("reminder", S.wall_to_epoch(2026, 12, 8, 9, 0), "call the dentist")
    b = s.add_at("reminder", S.wall_to_epoch(2026, 12, 8, 11, 0), "call the plumber")
    before = {a["id"]: s.job(a["id"])["due"], b["id"]: s.job(b["id"])["due"]}

    def unchanged():
        return before == {a["id"]: s.job(a["id"])["due"], b["id"]: s.job(b["id"])["due"]}
    r = say("move my call reminder to 3pm", s, now)
    check("two matches: asks which, changes nothing",
          r is not None and "More than one" in r.reply and unchanged(), r and r.reply)
    r = say("move my gym reminder to 3pm", s, now)
    check("no match: says so, changes nothing",
          r is not None and "could not find" in r.reply and unchanged(), r and r.reply)
    r = say("move the dentist reminder to every day at 9am", s, now)
    check("a repeat is NOT taken by this path",
          (r is None or r.intent != "reminder_move") and unchanged(), r and r.intent)
    r = say("move the meeting to 3pm", s, now)
    check("no reminder/alarm noun: not taken",
          r is None or r.intent != "reminder_move", r and r.intent)
    r = say("move the dentist reminder to banana", s, now)
    check("a time it cannot read: not taken, nothing changed",
          (r is None or r.intent != "reminder_move") and unchanged(), r and r.intent)
    r = say("move my reminder to 3pm", s, now)
    check("no name and two reminders: asks which",
          r is not None and "More than one" in r.reply and unchanged(), r and r.reply)
    r = say("move the dentist reminder to 7am", s, now)
    check("a time earlier than now today is said plainly as tomorrow, not hidden",
          r is not None and r.intent == "reminder_move" and "tomorrow" in r.reply, r and r.reply)


def t_duplicates_are_told_apart_by_time():
    """B9 (field run 2026-12-11): two reminders with the SAME words read
    "water the plant; water the plant". With a conversation the owner gets
    numbered choices carrying each one's time, and the pick moves only that one."""
    s, now, cards = world("dupes")
    a = s.add_at("reminder", S.wall_to_epoch(2026, 12, 8, 9, 0), "water the plant")
    b = s.add_at("reminder", S.wall_to_epoch(2026, 12, 8, 15, 0), "water the plant")
    r = Q.answer("move the plant reminder to 10am", sched=s, now=now, conversation="c-dupes")
    check("duplicates: asks with numbered choices, not a list of identical names",
          r is not None and r.choices and len(r.choices) == 2 and "Which one" in r.reply, r and (r.reply, r.choices))
    check("... each choice carries its own time, so they differ",
          r.choices[0]["label"] != r.choices[1]["label"], r and r.choices)
    check("... and nothing was changed yet",
          s.job(a["id"])["due"] == S.wall_to_epoch(2026, 12, 8, 9, 0)
          and s.job(b["id"])["due"] == S.wall_to_epoch(2026, 12, 8, 15, 0))
    r2 = Q.answer("2", sched=s, now=now + 5, conversation="c-dupes")
    check("picking 2 moves only the second reminder",
          s.job(b["id"])["due"] == S.wall_to_epoch(2026, 12, 8, 10, 0)
          and s.job(a["id"])["due"] == S.wall_to_epoch(2026, 12, 8, 9, 0), r2 and r2.reply)
    check("no card for the move", cards == [], cards)


def t_cancel_and_the_old_latch():
    import jarvis_agent as AG
    s, now, _ = world("cancel")
    S._SCHED = s
    try:
        for name, args in (("cancel_scheduled", {"text": "cactus"}),
                           ("snooze_scheduled", {"text": "cactus"}),
                           ("edit_scheduled", {"text": "cactus", "new_when": "tomorrow at 9am"}),
                           ("set_reminder", {"text": "x", "when": "tomorrow at 6pm"})):
            s.add_at("reminder", S.wall_to_epoch(2026, 12, 9, 9, 0), "cactus")
            earlier = AG._TurnWatch([{"role": "user", "content": "x", "provenance": "typed"}],
                                    tainted=True)
            why = (earlier.quieting_needs_a_person(ignore_read=("coming_up",))
                   if name in AG.SCHEDULE_QUIETING
                   else earlier.note_needs_a_person(ignore_read=("coming_up",)))
            if name in ("cancel_scheduled", "snooze_scheduled"):
                check(f"{name}: an EARLIER turn's reading no longer blocks it", why == "", why)
            else:
                check(f"{name}: the full guard is kept", bool(why), why)
        this_turn = AG._TurnWatch([{"role": "user", "content": "x", "provenance": "typed"}],
                                  tainted=False)
        this_turn.read["web_read"] = 1
        check("cancel: a page read in THIS turn still blocks",
              bool(this_turn.quieting_needs_a_person(ignore_read=("coming_up",))))
        pasted = AG._TurnWatch([{"role": "user", "content": "x", "provenance": "pasted"}],
                               tainted=False)
        check("cancel: a message that was not typed still blocks",
              bool(pasted.quieting_needs_a_person(ignore_read=("coming_up",))))
        check("the default of note_needs_a_person is unchanged (notes keep asking)",
              bool(AG._TurnWatch([{"role": "user", "content": "x", "provenance": "typed"}],
                                 tainted=True).note_needs_a_person()))
        # End to end through the tool door, in a conversation that was tainted earlier.
        s.add_at("reminder", S.wall_to_epoch(2026, 12, 9, 9, 0), "test the cactus")
        convo = [{"role": "user", "content": "cancel the cactus reminder"}]

        class Out:
            gone = False

            def set_status(self, *_):
                pass
        watch = AG._TurnWatch([{"role": "user", "content": "x", "provenance": "typed"}],
                              tainted=True)
        steps = []
        AG._one_call({"id": "c1", "function": {"name": "cancel_scheduled",
                                               "arguments": json.dumps({"text": "test the cactus"})}},
                     list(AG.SCHEDULE_TOOLS), convo, steps, lambda *a: Verdict(True, "ask", "approved"),
                     None, Out(), lambda *a, **k: None, watch=watch)
        res = json.loads(convo[-1]["content"])
        check("end to end: cancel in a chat tainted earlier now runs", res.get("ok") is True, res)
    finally:
        S._SCHED = None


def main():
    for fn in (t_moves_one_reminder, t_never_guesses, t_duplicates_are_told_apart_by_time,
               t_cancel_and_the_old_latch):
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
