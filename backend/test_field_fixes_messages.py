"""test_field_fixes_messages.py - the field test of 2026-12-21, chat messages.

    py -3 -B backend/test_field_fixes_messages.py

Each check is a sentence the owner (or the tester) really sent that was
answered wrongly: several tasks in one message answered with help text,
"apples and bananas" saved as one item, a list called "whole", help text for
a question about the owner's own money, and two questions the AI model got
wrong (a holiday's weekday).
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
if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-field-fixes-"))
os.environ["OPENJARVIS_HOME"] = str(_TMP)
os.environ["JARVIS_HOME"] = str(_TMP)
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP)

import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

PASSED, FAILED = [], []
NOW = time.mktime((2026, 12, 22, 9, 0, 0, 0, 0, -1))


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    allowed, tier, outcome = True, "ask", "approved"


def world():
    path = _TMP / f"w{len(os.listdir(_TMP))}.db"
    return S.Scheduler(path, clock=lambda: NOW, gate=lambda *a: Verdict(),
                       tier_of=lambda a: "ask", spawn=lambda fn: fn(),
                       publish=lambda k, d: None)


def ask(text, sched, **kw):
    return Q.answer(text, sched=sched, now=NOW, **kw)


def on(sched, name):
    return [i["text"] for i in sched.todos() if (i.get("list") or None) == name]


def t_three_tasks_in_one_message():
    text = ("what is 15 percent of 80, what day is christmas, and add bread to "
            "my shopping list")
    s = world()
    r = ask(text, s)
    said = "" if r is None else r.reply
    check("three tasks: the sum is answered", "12" in said, said)
    check("... the weekday is right", "Friday" in said, said)
    check("... and the bread is on the list", on(s, "shopping") == ["bread"], on(s, "shopping"))


def t_help_text_never_stands_in_for_a_command():
    text = "open the calculator on my phone, then add bread to my shopping list"
    got = Q.match(text, NOW)
    check("a message holding a command is never just help text",
          got is None or got.name not in Q._ABILITY_ANSWERS, got and (got.name, got.f))


def t_two_items_and_read_the_whole_list():
    s = world()
    r = ask("add apples and bananas to the shopping list and then read me the whole list", s)
    said = "" if r is None else r.reply
    check("apples and bananas are two items", on(s, "shopping") == ["apples", "bananas"],
          on(s, "shopping"))
    check("'the whole list' reads the shopping list back",
          "apples" in said and "bananas" in said and "whole list is empty" not in said, said)
    got = Q.match("read me the whole list", NOW)
    check("alone, 'the whole list' is not a list called 'whole'",
          got is None or got.f.get("list") != "whole", got and got.f)
    s = world()
    ask("add mac and cheese to the shopping list", s)
    check("mac and cheese stays one item", on(s, "shopping") == ["mac and cheese"],
          on(s, "shopping"))
    s = world()
    ask("add call mum and dad to my todo list", s)
    check("a to-do with 'and' stays one item", on(s, None) == ["call mum and dad"], on(s, None))


def t_take_several_off():
    s = world()
    ask("add eggs, bread and test batteries to the shopping list", s)
    ask("add milk to the shopping list", s)
    r = ask("take eggs, bread and test batteries off my shopping list", s)
    check("several items come off at once", on(s, "shopping") == ["milk"],
          (on(s, "shopping"), r and r.reply))


def t_casual_list_question():
    got = Q.match("yo whats on that grocery list of mine", NOW)
    check("'yo whats on that grocery list of mine' reads the list",
          got is not None and got.name == "todo_list", got and (got.name, got.f))


def t_reminders_timers_and_the_list():
    s = world()
    ask("add call the plumber to my todo list", s)
    ask("add milk to the shopping list", s)
    r = ask("what reminders and timers do I have, and what is on my shopping list", s)
    said = "" if r is None else r.reply
    check("answered here, not by the AI model", r is not None)
    check("... the shopping list has milk and not the to-do",
          "milk" in said and "plumber" not in said, said)
    check("... and both reminders and timers are spoken to",
          "reminder" in said.lower() and "timer" in said.lower(), said)


def t_the_owners_own_money_is_not_help_text():
    got = Q.match("how much money is left in my garden budget after seeds and soil", NOW)
    check("a sum about my garden budget is not help about an ability",
          got is None or got.name not in Q._ABILITY_ANSWERS, got and (got.name, got.f))
    got = Q.match("how does the interruption budget work", NOW)
    check("... a question about the interruption budget still has its answer",
          got is not None, got)


def t_a_file_attached_belongs_to_the_model():
    body = {"messages": [{"role": "user", "content": "add bread to my shopping list",
                          "provenance": "typed", "attachment": {"name": "a.txt", "size": 3}}]}
    check("a message with a file is not answered as a quick command",
          Q.newest_own_words(body) is None)


def t_holiday_weekdays():
    for text, want in (("what day is christmas", "Friday"),
                       ("what day is christmas this year", "Friday"),
                       ("what day of the week is new year's day", "Friday"),
                       ("what day is halloween next year", "Sunday")):
        r = ask(text, world())
        check(f"{text!r} -> {want}", r is not None and want in r.reply, r and r.reply)


def main() -> int:
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    print(f"\nPASS {len(PASSED)}   FAIL {len(FAILED)}   checks: {len(PASSED) + len(FAILED)}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
