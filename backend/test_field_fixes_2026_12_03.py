"""Two field-test fixes (2026-12-03): the "add a line" wording, the undo card.

    py -3 -B backend/test_field_fixes_2026_12_03.py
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


for said, name in (("add a line to my note atlas practice zebra: kite test", "atlas practice zebra"),
                   ("add a line to my atlas practice zebra note: kite test", "atlas practice zebra"),
                   ("write another line to the note called gym log: kite test", "gym log")):
    got = Q.match(said)
    check(got is not None and got.name == "note_append" and got.f["name"] == name
          and got.f["text"] == "kite test", said + " -> " + str(got and (got.name, got.f)))

sys.path.insert(0, str(HERE.parent / "jarvis-backend"))
gate = (HERE.parent / "jarvis-backend" / "jarvis_gate.py").read_text(encoding="utf-8")
check('"undo_action": ("yes", "local",' in gate, "the undo card has its own risk row")

print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
