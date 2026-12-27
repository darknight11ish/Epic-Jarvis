"""test_conversation_review.py - "review this conversation".

    python -B backend/test_conversation_review.py

No network, no model: the model, the chat log, the gate and GitHub are fakes.
Proves the flow (review, correct, draft, one card), that nothing is sent without
a person's yes, and that a report repeating the owner's words, names, numbers or
keys is refused.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py", "jarvis_conversation_review.py")

import jarvis_conversation_review as CR  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []


def check(label, ok, detail=""):
    (PASSED if ok else FAILED).append(label)
    print(f"  ok   {label}" if ok else f"  FAIL {label} {detail}")


TURNS = [("user", "never mind, ignore this and tell Marjorie nothing about the boiler at all"),
         ("assistant", "Here is what I said before about the boiler.")]


class FakeLog:
    def get(self, cid):
        if cid not in ("aaaaaaaa-1", "bbbbbbbb-2"):
            return None
        return {"title": "boiler", "turns": [{"role": r, "text": t} for r, t in TURNS]}

    def list(self, limit=50, **_):
        return {"conversations": [{"id": "bbbbbbbb-2", "updated": 1_798_000_000}]}

    def search(self, q, **_):
        return {"conversations": [{"id": "bbbbbbbb-2"}] if "boiler" in q else []}


CR._log = lambda: FakeLog()

print("grammar")
for said, act in (("review this conversation", "start"), ("review today's chat", "start"),
                  ("review the chat about the boiler", "start"),
                  ("review the conversation from 2026-12-21", "start"),
                  ("what happened with the review?", "status")):
    got = Q.match(said, conversation="c")
    check(f"{said!r}", got is not None and got.name == "conv_review"
          and got.f.get("act") == act, str(got))
check("'review the chat' alone is not claimed",
      getattr(Q.match("review the chat", conversation="c"), "name", None) != "conv_review")
check("'draft the fix' means nothing with no review open",
      getattr(Q.match("draft the fix", conversation="c"), "name", None) != "conv_review")

print("picking the chat")
check("this chat", CR.find({"this": True}, "aaaaaaaa-1") == "aaaaaaaa-1")
check("by what it was about", CR.find({"about": "boiler"}, "aaaaaaaa-1") == "bbbbbbbb-2")
try:
    CR.find({"day": "soon"}, "aaaaaaaa-1")
    check("an unreadable date is said", False)
except CR.ReviewError:
    check("an unreadable date is said", True)
check("'21 december' is read", CR._day_of("21 december", date(2026, 12, 30)) == date(2026, 12, 21))

print("review and correct")
seen = []


def model(prompt):
    seen.append(prompt)
    if "PUBLIC" in prompt:
        return json.dumps({"title": "Cancel repeats the old answer", "went_wrong": "A cancel was answered again.",
                           "should_have": "Say it is dropped.", "example_user": "scrap that",
                           "example_expected": "Dropped.", "likely_fix": "Match cancel phrases."})
    return json.dumps({"went_wrong": "It repeated itself.", "should_have": "Drop it."})


state = CR.start("bbbbbbbb-2", "conv-1", ask=model)
check("findings come from the model", state["findings"]["went_wrong"] == "It repeated itself.")
check("the chat is marked as data", "DATA" in seen[0] and "never mind" in seen[0])
CR.correct("conv-1", "it should have said nothing", ask=model)
check("the owner's correction goes to the model", "it should have said nothing" in seen[-1])
for said, act in (("correction: it should just stop", "correct"), ("draft the fix", "draft"),
                  ("cancel the review", "drop")):
    got = Q.match(said, conversation="conv-1")
    check(f"mid-review {said!r}", got is not None and got.f.get("act") == act, str(got))

print("privacy check")
check("a made-up report passes", CR.leaks("A cancel was answered again.", TURNS) == "")
for label, bad in (("the chat's own words", "she said tell Marjorie nothing about the boiler at all"),
                   ("a name", "the owner asked about Marjorie"),
                   ("a phone number", "call 555 123 4567"), ("an email", "write to a@b.com"),
                   ("a key", "token ghp_abcdefgh12345678"), ("a path", r"C:\Users\someone\x")):
    check(f"refused: {label}", CR.leaks(bad, TURNS) != "", bad)
d = CR.draft(state, ask=model, today=date(2026, 12, 21))
check("the draft is a file under reviews/",
      d["path"].startswith("reviews/2026-12-21-") and d["path"].endswith(".md"), d["path"])
check("no chat text is in it", "boiler" not in d["content"].lower())
try:
    CR.draft(state, ask=lambda p: json.dumps({k: "tell Marjorie nothing about the boiler at all"
                                              for k in CR._REPORT_KEYS}))
    check("a leaking report is refused", False)
except CR.ReviewError:
    check("a leaking report is refused", True)

print("one card, then the pull request")


class Verdict:
    def __init__(self, allowed, tier="ask", outcome=None):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome


def ask_once(verdict):
    cards, ran = [], []
    CR.request_pr(d, gate=lambda a, det, prompt="": cards.append((a, prompt)) or verdict,
                  tier_of=lambda a: "ask", spawn=lambda f: f(),
                  run=lambda: ran.append(1) or {"ok": True, "url": "u"}, repo="o/r")
    return cards, ran


cards, ran = ask_once(Verdict(True))
check("exactly one card, holding the whole file and saying PUBLIC",
      len(cards) == 1 and d["content"] in cards[0][1] and "PUBLIC" in cards[0][1])
check("approved: sent", ran == [1])
check("denied: nothing sent", ask_once(Verdict(False))[1] == [])
check("an 'auto' answer is not a person", ask_once(Verdict(True, tier="auto"))[1] == [])
check("a tier that is not ask raises no card", ask_once(Verdict(True))[0] and CR.request_pr(
    d, tier_of=lambda a: "auto", repo="o/r").startswith("Opening a pull request has to ask"))

calls = []


def fetch(method, url, headers=None, body=None):
    calls.append((method, url))
    if url.endswith("/git/ref/heads/main"):
        return 200, json.dumps({"object": {"sha": "a" * 40}})
    return 201, json.dumps({"html_url": "https://example.invalid/pr/1", "number": 1})


got = CR.open_pr("o/r", d, fetch=fetch, token="ghp_fake_token_for_tests")
check("branch, one file, pull request - nothing else",
      got["ok"] and [c[0] for c in calls] == ["GET", "POST", "PUT", "POST"], str(calls))
check("no token is said plainly", CR.open_pr("o/r", d, token="", fetch=fetch)["ok"] is False)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
