"""Batch 1 of the fix plan: a card too long to show whole cannot be approved.

    python3 test_batch1_cut_cards.py
"""
import json
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jarvis_handsfree as H
import jarvis_owner_check as OC

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def row(detail, prompt, rid="c1", action="change_own_config"):
    """A card as jarvis_gate stores and serves it: both fields cut."""
    return {"id": rid, "action": action, "detail": json.dumps(detail)[:4000],
            "prompt": prompt[:2000]}


LONG = "".join(f"answer {i}: a long line about the notes\n" for i in range(200))


def t_what_counts_as_cut():
    check("a short card is whole", not OC.card_was_cut(row({"a": "b"}, "Do it?")))
    check("a detail past 4000 is cut", OC.card_was_cut(row({"answers": LONG}, "Mark the quiz?")))
    check("a long prompt whose end is in the detail is whole",
          not OC.card_was_cut(row({"text": LONG[:3000]}, LONG[:3000])))
    check("a long prompt that exists nowhere else is cut",
          OC.card_was_cut(row({"n": 1}, LONG)))
    check("newlines and accents are compared as words, not as JSON",
          not OC.card_was_cut(row({"text": "é\nword " * 300}, "é\nword " * 300)))


def approve(card):
    return OC.approve_check({"id": card["id"]}, peer="127.0.0.1", local=True,
                            pending=lambda: [card])


def t_the_server_refuses_the_yes():
    status, body = approve(row({"answers": LONG}, "Mark the quiz?"))
    check("409, in words", status == 409 and body["error"] == OC.CUT_CARD
          and not body["ok"], (status, body))


def t_a_spoken_yes_is_refused_too():
    decided = []

    class Gate:
        def pending(self):
            return [row({"answers": LONG}, "Mark the quiz?")]

        def decide(self, rid, approved, by=""):
            decided.append(approved)
            return True

    real = H._gate
    H._gate = lambda: Gate()
    try:
        check("yes: refused", H._decide_default("c1", True) is False and not decided)
        check("no: still works", H._decide_default("c1", False) and decided == [False])
    finally:
        H._gate = real


def t_an_ordinary_long_email_card_is_not_cut():
    body = "Dear Sam,\n" + 'a "quoted" line\n' * 150          # about 2,400 characters
    card = row({"text": body}, json.dumps({"body": body}))
    check("a tool card with its whole text is approvable", not OC.card_was_cut(card))
    check("a complete prompt of 1,999 is whole", not OC.card_was_cut(row({"a": 1}, "x" * 1999)))


def main():
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n{name}")
            try:
                fn()
            except Exception:
                traceback.print_exc()
                FAILED.append(name)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
