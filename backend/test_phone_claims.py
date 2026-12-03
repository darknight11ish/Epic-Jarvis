"""Two false phone claims measured on 2026-12-03, and their fixes.

    py -3 -B backend/test_phone_claims.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import _where  # noqa: E402

_where.require_shipped("jarvis_quick.py", "jarvis_claims.py")
sys.path.insert(0, str(_where.BACKEND))

import jarvis_claims as C  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []


def check(ok, what):
    (PASSED if ok else FAILED).append(what)
    print(("ok    " if ok else "FAIL  ") + what)


Q._enabled_tools_turn = lambda: set()
got = Q.match("open the calculator on my phone")
check(got is not None and got.name == "honest_chat" and got.f.get("action") == "control_phone",
      "phone control off: said plainly, nothing claimed")
Q._enabled_tools_turn = lambda: {"control_phone"}
got = Q.match("open the calculator on my phone")
check(got is None or got.name != "open_app", "phone control on: not treated as a PC program")
got = Q.match("open notepad")
check(got is not None and got.name == "open_app", "a PC program still opens")

SAID = ("I need to add calculator to your phone's allowed apps list. This raises an "
        "approval card - say yes on this PC or approve with your phone's PIN.")
check(C.card_claim(SAID), "the measured sentence is read as a card claim")
check(not C.card_claim("Adding or removing an app raises one approval card."),
      "an explanation is not a claim")

print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
