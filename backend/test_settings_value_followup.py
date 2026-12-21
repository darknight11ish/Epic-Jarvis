"""test_settings_value_followup.py - "make that 48 hours" changes the setting
the last answer named, through the same card.

    python backend/test_settings_value_followup.py

THE OWNER'S ASK (2026-12-15)
    "like if I say "I'd like to change the limit on this rule" can it give me a
    card with that change?" Before this, "make it 3" or "change the limit on
    this to 6" right after an answer about one setting either fell to the model
    or, worse, was read as the cloud spending cap ("the limit on this").

WHAT THIS PROVES
    A follow-up with a value ("make it 3", "set it to prose", "change the limit
    on this to 6") becomes the SAME intent as naming the setting out loud, so
    the same setter, the same card-first check and the same receipt run. A
    follow-up with no value ("I'd like to change the limit on this rule", "can
    I change that?") explains that one setting: what it is now and the words
    that change it. Nothing is guessed: no previous answer, an answer naming no
    setting, or a vague "make it shorter" all fall through as before.

No model, no network, no port, nothing written.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import jarvis_quick as Q  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402

# The card itself is proved in test_chat_change_card.py; approve here.
R.CHAT_CARD_GATE = lambda action, detail, prompt: None

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def about(name):
    return R.explain_setting_words(R.find_explain_setting(name))


def intent(text, said):
    got = Q.match(text, said=said)
    return (got.name, dict(got.f)) if got is not None else None


JOBS = about("jobs at once")
UNDO = about("the undo window")
LAYOUT = about("the answer layout")
check("the jobs answer names the row", "Jobs at once" in JOBS, JOBS)

# ------------------------------------------------------------ with a value ---
cases = [
    ("Make it 3.", JOBS, ("settings_limit", {"key": "jobs_per_tick", "value": 3})),
    ("change the limit on this to 6", JOBS,
     ("settings_limit", {"key": "jobs_per_tick", "value": 6})),
    ("I'd like to change the limit on this rule to 2", JOBS,
     ("settings_limit", {"key": "jobs_per_tick", "value": 2})),
    ("make that a week", UNDO, ("settings_limit", {"key": "undo_window", "value": 604800})),
    ("set it to 1 hour", UNDO, ("settings_limit", {"key": "undo_window", "value": 3600})),
    ("Set it to prose", LAYOUT, ("settings_choice", {"key": "answer_style", "value": "prose"})),
    ("change it to plain paragraphs", LAYOUT,
     ("settings_choice", {"key": "answer_style", "value": "prose"})),
]
for text, said, want in cases:
    got = intent(text, said)
    check(f"{text!r} -> {want[0]} {want[1].get('value')!r}", got == want, repr(got))

# --------------------------------------------------------- with no value ---
for text in ("I'd like to change the limit on this rule", "can I change that?",
             "change it", "raise that"):
    got = intent(text, JOBS)
    check(f"{text!r} explains jobs at once",
          got == ("setting_explain", {"kind": "number", "key": "jobs_per_tick"}), repr(got))

# ------------------------------------------------------ nothing is guessed ---
check("no previous answer: 'make it 3' is not a setting",
      (intent("make it 3", None) or ("",))[0] not in ("settings_limit", "settings_choice"))
check("a vague 'make it shorter' is not a setting change",
      intent("make it shorter", JOBS) is None)
unrelated = "The weather in Portland is rainy and 48 degrees today."
check("an answer naming no setting: 'make it 3' changes nothing",
      (intent("make it 3", unrelated) or ("",))[0] not in ("settings_limit", "settings_choice"))
check("'change the limit on this to 6' is never the cloud cap",
      (intent("change the limit on this to 6", JOBS) or ("",))[0] != "cloud_cap")

# --------------------------------------------- the card still runs on it ---
seen = []
R.CHAT_CARD_GATE = lambda action, detail, prompt: seen.append(prompt) or None
try:
    held = R.chat_change_card(R.find_number_setting("jobs at once"), 3)
finally:
    R.CHAT_CARD_GATE = lambda action, detail, prompt: None
check("the follow-up's change goes through the same card",
      held == "" and len(seen) == 1 and "Jobs at once" in seen[0], repr(seen))

print()
print(f"{len(PASSED)} passed, {len(FAILED)} failed")
if FAILED:
    for name in FAILED:
        print(f"FAILED: {name}")
    sys.exit(1)
