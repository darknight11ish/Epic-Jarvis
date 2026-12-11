"""Talk-to-type finishing: the owner's own words and spoken layout
(2026-12-10).

    python3 test_dictation_words.py

No microphone, no model, no network. This is a TEXT-level before/after: each
case is (what the speech model wrote, what the owner meant). It measures the
two text steps in jarvis_speech (`apply_dictation_words`, `apply_spoken_layout`)
and says so plainly: it is NOT a measurement of the speech model on real
audio, which only a recording on the owner's phone can give.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))

import jarvis_speech as S  # noqa: E402

WORDS = ["Atlas", "Tailscale", "Kokoro", "Ayda=Aida", "tail scale=Tailscale",
         "cocoro=Kokoro", "Meshnet"]

# (model wrote, owner meant)
SAMPLES = [
    ("Open Atlass and check Tailscal.", "Open Atlas and check Tailscale."),
    ("The tail scale link is down.", "The Tailscale link is down."),
    ("cocoro sounds good", "Kokoro sounds good"),
    ("Ask Ayda about it", "Ask Aida about it"),
    ("the mesh net is fine", "the mesh net is fine"),          # not in list as heard=
    ("The Jurassic period was long.", "The Jurassic period was long."),
    ("A table and a tablet.", "A table and a tablet."),
    ("Dear Sam, new line thanks for the update. New paragraph. See you Tuesday.",
     "Dear Sam,\nThanks for the update.\n\nSee you Tuesday."),
    ("Are you free on Friday question mark", "Are you free on Friday?"),
    ("That is great exclamation point", "That is great!"),
]


def run():
    fails = 0
    ok_before = ok_after = 0
    for wrote, meant in SAMPLES:
        before = wrote
        after = S.apply_spoken_layout(S.apply_dictation_words(wrote, WORDS))
        ok_before += before == meant
        ok_after += after == meant
        good = after == meant
        fails += not good
        print(("ok   " if good else "FAIL ") + repr(wrote) + " -> " + repr(after))
        if not good:
            print("     wanted " + repr(meant))
    print(f"exactly right before: {ok_before}/{len(SAMPLES)}, after: {ok_after}/{len(SAMPLES)}")
    # Safety: never rewrite short real words, and an empty list changes nothing.
    for txt in ("The cat sat on the mat.", "Atlantic crossing", "Tail of the scale"):
        same = S.apply_dictation_words(txt, WORDS) == txt
        print(("ok   " if same else "FAIL ") + "untouched: " + repr(txt))
        fails += not same
    same = S.apply_dictation_words("Tailscal", []) == "Tailscal"
    print(("ok   " if same else "FAIL ") + "no list, no change")
    fails += not same
    print(f"\n{fails} failed")
    return fails


if __name__ == "__main__":
    sys.exit(1 if run() else 0)
