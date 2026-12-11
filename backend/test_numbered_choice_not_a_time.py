"""test_numbered_choice_not_a_time.py - "1" after a numbered question is a pick.

    python3 -B backend/test_numbered_choice_not_a_time.py

THE FINDING (field test B20, 2026-12-11): Atlas asked a numbered question
("1. Quick  2. Normal  3. Deep") and the reply "1" was read as a reminder time
and set a stray 01:00 reminder. `_answers_numbered_choice` makes a pending
numbered choice win over the bare-time reading. Pure functions, no model.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import require_shipped  # noqa: E402

import jarvis_quick as Q  # noqa: E402

PASSED, FAILS = [], []


def check(label, ok, detail=""):
    print(("ok    " if ok else "      FAIL ") + label + (f"  [{detail}]" if detail and not ok else ""))
    (PASSED if ok else FAILS).append(label)


NOW = time.time()
ASKED = "How deep should the lesson go?\n1. Quick\n2. Normal\n3. Deep\nSay the number."
ASKED_PAREN = "Which one?\n1) The heat pump\n2) The fridge"

for reply in ("1", "one", "2", "two", "the second one", "option 3", "number 1", "3."):
    got = Q.match(reply, NOW, None, said=ASKED)
    check(f"{reply!r} after a numbered question is not a reminder or timer",
          got is None or got.name not in ("reminder_set", "timer_set"), str(got))
got = Q.match("2", NOW, None, said=ASKED_PAREN)
check("a '1)' style list counts too", got is None or got.name != "reminder_set", str(got))

# Unchanged: no numbered question, or a number the list does not hold.
check("with no question before it, a bare 1 is still a reminder time (old behaviour)",
      Q.match("1", NOW, None, said=None).name == "reminder_set")
check("a plain answer before it, a bare 1 is still a reminder time",
      Q.match("1", NOW, None, said="Sure, I can help.").name == "reminder_set")
check("a number the list does not hold falls back to the time reading",
      Q.match("5", NOW, None, said=ASKED).name == "reminder_set")
check("a single numbered line is not a choice",
      Q.match("1", NOW, None, said="Step\n1. Do it").name == "reminder_set")
for words in ("at 1", "1 pm", "tomorrow at 9", "in 10 minutes"):
    got = Q.match(words, NOW, None, said=ASKED)
    check(f"{words!r} is still a time even after a numbered question",
          got is not None and got.name in ("reminder_set", "timer_set"), str(got))

print(f"\n{len(PASSED)} passed, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
