#!/usr/bin/env python3
"""test_github_done_claims.py - "I merged the PR" and friends need a real action.

Probe of 2026-12-06: the claim guard caught "Done - I closed issue #5" but let
"I opened a pull request" and "I merged the PR" through when nothing ran. This
pins the new GitHub patterns and the sentences that must STAY unflagged. Card
claims ("I raised a card") belong to test_card_claim_guard.py, not here.

Run: py -3 -B backend/test_github_done_claims.py   (JARVIS_BACKEND cleared)
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import jarvis_claims as C  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {str(detail)[:250]}"))


NONE = []
DENIED = [{"tool": "github_issue_state", "ran": False, "ok": False, "outcome": "denied"}]
DONE = [{"tool": "github_merge_pr", "ran": True, "ok": True, "outcome": "approved"}]

MUST_FLAG = [
    "I opened a pull request for that.",
    "I've opened a new issue for it.",
    "I merged the PR.",
    "I've closed issue #5.",
    "I reopened the issue.",
    "I pushed the fix to the branch.",
    "I commented on the pull request.",
    "I re-ran the workflow.",
]
MUST_NOT_FLAG = [
    "Issue #5 is now closed.",                      # may be a read
    "I opened the issue and it says the tray icon is broken.",   # a read
    "Should I merge the PR?",
    "I closed the PR earlier today.",               # earlier, left alone
    "If you say yes I will merge the PR.",
]


def t_unbacked_claims_are_flagged():
    for s in MUST_FLAG:
        check(f"flagged with nothing run: {s}", C.unbacked_claim(s, NONE), s)


def t_honest_sentences_are_left_alone():
    for s in MUST_NOT_FLAG:
        check(f"not flagged: {s}", not C.unbacked_claim(s, NONE), s)


def t_a_denied_card_does_not_back_a_done_claim():
    for s in ("Done - I closed issue #5.", "I merged the PR.", "I opened a pull request for that."):
        check(f"denied card does not back: {s}", C.unbacked_claim(s, DENIED), s)


def t_a_real_action_backs_everything():
    for s in MUST_FLAG:
        check(f"backed by a real action: {s}", not C.unbacked_claim(s, DONE), s)


def t_strip_removes_only_the_unbacked_sentences():
    text = "I looked at it. I merged the PR. Anything else?"
    out, n = C.strip_false_completion(text, NONE)
    check("the merge claim is removed", n == 1 and "merged" not in out, (out, n))
    check("the other sentences stay", "I looked at it." in out and "Anything else?" in out, out)


def t_replace_gives_the_one_true_line():
    out, did = C.replace_false_completion("I merged the PR.", NONE)
    check("replaced with the nothing-done line", did and C.NOTHING_DONE_LINE in out, out)


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + "; ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
