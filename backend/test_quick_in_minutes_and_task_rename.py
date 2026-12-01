"""test_quick_in_minutes_and_task_rename.py - two everyday sentences read right.

    python -B backend/test_quick_in_minutes_and_task_rename.py

Found by an offline probe of made-up reminder and to-do sentences (2026-12-01):

1. "remind me to check the oven in 15" set the reminder for 3 pm. A bare number
   after "in" now means minutes (1 to 180); a bigger one is not guessed at.
2. "rename the milk task to oat milk" raised a NOTE rename for a note called
   "milk task". A to-do, reminder or timer name with no "note" in the sentence
   now goes to the model; a sentence that names a note still renames it.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py")
os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="quickin_")

import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def t_bare_number_is_minutes():
    now = time.time()
    for words, minutes in (("in 15", 15), ("in 5", 5), ("in 180", 180)):
        w = Q.parse_when(words, now, "reminder")
        check(f"{words!r} is {minutes} minutes from now",
              w is not None and w.at is not None and abs(w.at - (now + minutes * 60)) < 1,
              repr(w))
    for words in ("in 500", "in 0"):
        check(f"{words!r} is not guessed at", Q.parse_when(words, now, "reminder") is None)
    w = Q.parse_when("in 15 minutes", now, "reminder")
    check("'in 15 minutes' is unchanged",
          w is not None and abs(w.at - (now + 900)) < 1, repr(w))
    i = Q.match("remind me to check the oven in 15")
    check("the whole sentence sets a reminder 15 minutes out, not at 3 pm",
          i is not None and i.name == "reminder_set"
          and abs(i.f["when"].at - (time.time() + 900)) < 5, repr(i))


def t_a_task_is_not_a_note():
    for said in ("rename the milk task to oat milk",
                 "rename my dentist reminder to dentist checkup",
                 "rename the pasta timer to sauce"):
        i = Q.match(said)
        check(f"not a note rename: {said!r}",
              i is None or i.name != "note_rename", repr(i))
    for said, name in (("rename the note Shopping to Groceries", "Shopping"),
                       ("rename my Tasks note to Old tasks", "Tasks"),
                       ("rename Shopping to Groceries", "Shopping")):
        i = Q.match(said)
        check(f"still a note rename: {said!r}",
              i is not None and i.name == "note_rename" and i.f.get("name") == name,
              repr(i))


if __name__ == "__main__":
    for fn in (t_bare_number_is_minutes, t_a_task_is_not_a_note):
        print(f"\n--- {fn.__name__} ---")
        fn()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + "; ".join(FAILED))
    sys.exit(1 if FAILED else 0)
