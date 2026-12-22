"""House speakers (2026-12-12): the chat door gives fixed steps for a spare phone as a
room speaker, changes nothing, and does not catch ordinary speaker talk.

    python3 test_house_speaker_words.py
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


for t in ("how do I set up speakers around the house?", "can I use an old phone as a speaker?",
          "use a spare phone as a house speaker", "I want Atlas to hear me say hey atlas in other rooms",
          "house speakers", "smart speakers in every room"):
    r = Q.match(t)
    check(f"{t!r} reaches the house speaker steps", r is not None and r.name == "house_speaker", r and r.name)
for t in ("turn up the speaker volume", "play music on my speaker", "what's the speaker model",
          "my phone speaker is broken"):
    r = Q.match(t)
    check(f"not ours: {t!r}", r is None or r.name != "house_speaker", r and r.name)
r = Q.run(Q.match("house speakers"), sched=None, now=None)
w = Q.HOUSE_SPEAKER_WORDS
check("the answer is the fixed steps", r.reply == w)
check("it names the real places: Devices, Pair a phone, Voice", "Settings, Devices, press Pair a phone" in w
      and "Settings, Voice" in w and "Hey Atlas" in w)
check("it says private answers stay on the screen", "stay on the screen" in w)
check("it says other speakers are not supported yet", "not supported yet" in w)
check("it says nothing was changed", "I have not changed anything" in w)
check("read-only intent", "house_speaker" in Q.READ_ONLY_INTENTS)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
