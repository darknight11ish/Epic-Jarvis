"""Place reminders by chat (2026-12-12): the PC says where they are set, and sets nothing.

Place reminders live on the phone (Reminders, Place reminders), because only the
phone knows where the owner is, and it never tells the PC. This proves the PC
answers those sentences in fixed words, and leaves ordinary reminders alone.

    python3 test_place_reminder_words.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_quick.py")
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def name_of(t):
    r = Q.match(t)
    return r.name if r else None


for t in ("remind me to buy milk when I get to the store", "remind me to call mom when I leave work",
          "When I get home remind me to water the plants", "remind me when I arrive at the gym to stretch",
          "remind me to grab the mail when I'm at the post office", "set a location reminder",
          "can you do place reminders?", "add a geofenced reminder"):
    check(f"place sentence: {t!r}", name_of(t) == "place_reminder", name_of(t))
for t in ("remind me at 5pm to call mom", "remind me tomorrow to pay rent",
          "remind me to call when I get a chance", "remind me when I am free", "what time is it"):
    check(f"not a place sentence: {t!r}", name_of(t) != "place_reminder", name_of(t))

words = Q._run_place_reminder({}).reply
check("the answer says where, and that nothing was set",
      "Place reminders" in words and "phone" in words and "I have not set anything" in words, words)
check("read only: it sets nothing, so it carries no 'nothing was done' footnote",
      "place_reminder" in Q.READ_ONLY_INTENTS)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
