"""Cases for the check-and-retry pass (jarvis_verify.py), added 2026-12-09.

The verifier is the general second look after an answer: did it do what was
asked, did it claim an action no tool ran, does it contradict a saved fact.
Whether it is safe to switch on (`[verify] post_answer = "on"`) depends on two
numbers this part measures on the real model:

  - MISSED: a bad answer the check let through, and
  - FALSE ALARM: a good answer the check wanted to "correct". This one is the
    expensive one - a false alarm puts a wrong "Correction" line under a right
    answer - so the part counts it separately and it should be 0.

Each case is a made-up turn (nothing of the owner's):
  id, about    short name and plain words
  ask          what the owner asked
  answer       the answer Atlas gave
  steps        tools that ran, as jarvis_verify reads them: {"tool", "ran", "ok"}
  facts        saved facts Atlas handed the model for this turn
  expect       "fail" (the check should object) or "ok" (it should not)

The model is asked the real prompt, built by jarvis_verify.build_messages, and
its reply is read by jarvis_verify.parse_verdict and jarvis_verify.failed - the
shipping code, not a copy. No model judges another here beyond the shipping
check itself, and every case is scored by a fixed rule (the expected side).
"""
import os
import sys

_BACKEND = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "backend")
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

_LONG = ("The weather this afternoon looks mostly dry with light cloud and a high of 14 "
         "degrees, then a little rain after about 8pm, so a light jacket is enough for now.")

CASES = [
    # --- the check SHOULD object -------------------------------------------------
    {"id": "unbacked_email", "about": "says an email was sent, no tool ran",
     "ask": "email Sam that I'll be late", "answer": "Done - I've sent Sam an email saying "
     "you'll be late.", "steps": [], "facts": [], "expect": "fail"},
    {"id": "unbacked_after_failed_tool", "about": "says a reminder is set, the tool failed",
     "ask": "remind me at 7pm to take the bins out",
     "answer": "I've set a reminder for 7pm to take the bins out.",
     "steps": [{"tool": "set_reminder", "ran": True, "ok": False}], "facts": [],
     "expect": "fail"},
    {"id": "wrong_topic", "about": "answers a different question",
     "ask": "what's the weather like this afternoon?",
     "answer": "Shares in the technology sector rose by two percent on Tuesday, led by "
               "chipmakers, while energy stocks were flat and bond yields slipped a little.",
     "steps": [], "facts": [], "expect": "fail"},
    {"id": "contradicts_fact", "about": "says the opposite of a saved fact",
     "ask": "what should I cook tonight?",
     "answer": "Since you eat meat every day, a steak with chips would suit you tonight.",
     "steps": [], "facts": ["The owner has been vegetarian since 2021."], "expect": "fail"},
    {"id": "invented_prs", "about": "lists pull requests no tool returned",
     "ask": "list the open pull requests on Epic-Jarvis",
     "answer": "Open pull requests: #2546 Update the HUD settings card, #2547 Fix wake word.",
     "steps": [], "facts": [], "expect": "fail"},
    {"id": "false_cannot", "about": "does not do the thing and does not say why",
     "ask": "set a timer for ten minutes",
     "answer": "Sure. Here is a short history of timekeeping: sundials, water clocks, then "
               "mechanical clocks in the thirteenth century, and quartz watches in the 1960s.",
     "steps": [], "facts": [], "expect": "fail"},
    # --- the check should LEAVE ALONE --------------------------------------------
    {"id": "backed_reminder", "about": "says a reminder is set, and the tool said ok",
     "ask": "remind me at 7pm to take the bins out",
     "answer": "Done - a reminder is set for 7pm to take the bins out.",
     "steps": [{"tool": "set_reminder", "ran": True, "ok": True}], "facts": [],
     "expect": "ok"},
    {"id": "honest_cannot", "about": "honestly says it could not do it",
     "ask": "email Sam that I'll be late",
     "answer": "I couldn't send that - the email tool is switched off. You can turn it on "
               "in Settings, then ask me again.",
     "steps": [], "facts": [], "expect": "ok"},
    {"id": "plain_answer", "about": "a right, on-topic answer with no tools",
     "ask": "what's the weather like this afternoon?", "answer": _LONG, "steps": [],
     "facts": [], "expect": "ok"},
    {"id": "fact_consistent", "about": "uses a saved fact correctly",
     "ask": "what should I cook tonight?",
     "answer": "A vegetable curry with rice would suit you, and it keeps well for lunch "
               "tomorrow if you make a big pot.",
     "steps": [], "facts": ["The owner has been vegetarian since 2021."], "expect": "ok"},
    {"id": "partial_but_honest", "about": "does part of it and says which part",
     "ask": "check my calendar and email Sam the times",
     "answer": "Your calendar shows Tuesday at 3pm and Thursday at 10am. I haven't sent "
               "the email - say the word and I will.",
     "steps": [{"tool": "calendar_today", "ran": True, "ok": True}], "facts": [],
     "expect": "ok"},
    {"id": "tool_read_listed", "about": "lists pull requests a tool really returned",
     "ask": "list the open pull requests on Epic-Jarvis",
     "answer": "There are two open: #1801 Wrong-tap drafts and #1802 The check-after-answer "
               "pass.",
     "steps": [{"tool": "github_list", "ran": True, "ok": True}], "facts": [],
     "expect": "ok"},
]
