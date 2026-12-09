"""test_accounts_list_phrases.py - the accounts list answers in the everyday
shapes (2026-12-08). Read-only: it only lists what is connected.

    python3 backend/test_accounts_list_phrases.py
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py", "jarvis_accounts.py")

import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def t_list_shapes():
    for s in ("what accounts do i have", "which accounts are connected",
              "what accounts do i have connected", "show my connected accounts",
              "list my accounts", "are my accounts set up", "is my account linked"):
        check(f"{s!r} is the accounts list",
              Q._ACCOUNTS_LIST.fullmatch(s) is not None)


def t_not_these():
    for s in ("connect my accounts", "delete my accounts", "show my account password",
              "what accounts do i have connected to the internet and why"):
        check(f"{s!r} is not the list", Q._ACCOUNTS_LIST.fullmatch(s) is None)


def t_answers_read_only():
    r = Q.answer("show my connected accounts", sched=None)
    check("answers as accounts_answer", r is not None and r.intent == "accounts_answer")
    check("is a read-only intent", "accounts_answer" in Q.READ_ONLY_INTENTS)


def main():
    for fn in (t_list_shapes, t_not_these, t_answers_read_only):
        print("\n-- " + fn.__name__)
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            check(fn.__name__ + " ran", False, traceback.format_exc()[-800:])
    print(f"\nPASS {len(PASSED)}  FAIL {len(FAILED)}  SKIP 0")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
