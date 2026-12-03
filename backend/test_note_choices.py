"""The "which note?" question with choices (jarvis_quick.py, 2026-12-03).

    py -3 -B backend/test_note_choices.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import _where  # noqa: E402

_where.require_shipped("jarvis_quick.py")
sys.path.insert(0, str(_where.BACKEND))

import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []


def check(ok, what):
    (PASSED if ok else FAILED).append(what)
    print(("ok    " if ok else "FAIL  ") + what)


def options():
    return [(p, "d", Q.Intent("note_append", {"name": p, "text": "milk"}))
            for p in ("Home/Shopping.md", "Work/Shopping.md")]


def ask():
    return Q._ask_choice("conversation1", "Which one?", options(), 1000.0)


res = ask()
check(res.intent == "note_which" and "2. Work/Shopping.md" in res.reply,
      "the reply lists the choices in words")
check(Q.route_fields(res)["choices"][1]["id"] == "2", "the route line carries the choices")
check("choices" not in Q.route_fields(Q.Result("x", "y")), "other answers carry none")

for said, want in (("1", "Home"), ("the second one", "Work"), ("Number two.", "Work"),
                   ("first please", "Home"), ("work/shopping", "Work"),
                   ("Home/Shopping.md", "Home")):
    ask()
    got = Q._take_choice("conversation1", said, 1010.0)
    check(isinstance(got, Q.Intent) and got.f["name"].startswith(want), f"{said!r} picks {want}")

ask()
check(Q._take_choice("conversation1", "never mind", 1010.0) == "cancel", "never mind cancels")
ask()
check(Q._take_choice("conversation1", "the third one", 1010.0) is None, "no third choice")
ask()
check(Q._take_choice("conversation1", "what time is it", 1010.0) is None
      and Q._take_choice("conversation1", "1", 1011.0) is None,
      "any other message drops the question")
ask()
check(Q._take_choice("conversation1", "1", 1000.0 + Q.CHOICE_TTL + 1) is None,
      "an old question has expired")
ask()
check(Q._take_choice("conversation2", "1", 1010.0) is None, "another conversation cannot answer")
check(Q._ask_which_note("Shopping", "note_append", {}, None, 0.0) is None,
      "no conversation, no question")

print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
