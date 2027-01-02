"""Instant answers leave ordinary questions alone (plan batch 8, speed fix 2).

"Pros and cons of an electric car" was answered with 'I do not know a model
called "an electric car"', and any sentence with "sound" or "noise" in it got
the paragraph about how reminders ring. The first list must go to the model;
the second must keep its instant answer.
"""
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ["OPENJARVIS_CONFIG_DIR"] = tempfile.mkdtemp()
os.environ["OLLAMA_URL"] = "http://127.0.0.1:9"
import _base  # noqa: E402
_base.put_on_path(_base.folder("jarvis_models.py"))
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name + (f"\n        {detail}" if detail and not cond else ""))


GOES_TO_THE_MODEL = (
    "pros and cons of an electric car",
    "what are the pros and cons of working from home?",
    "what is good and bad about coffee",
    "how fast is a cheetah",
    "when was the eiffel tower released",
    "how do I stop a noise in my car",
    "does sound travel in space",
    "what is an alert dog",
    "why does my fridge beep",
    "what's a good sound system",
    # Found by the second reviewer, 2027-01-02.
    "how fast is light",
    "how fast is sound",
    "how fast is wifi",
    "how fast is it",
    "pros and cons of email",
    "pros and cons of writing",
    "when was python released",
    "can you tell me how sound travels",
    "do you know why dogs alert",
)

STAYS_INSTANT = (
    ("pros and cons of qwen3.5:9b", "model_pros_cons"),
    ("what is good and bad about qwen3.5:9b", "model_pros_cons"),
    ("how fast is qwen3.5:9b", "model_speed"),
    ("when was qwen3.5:9b released", "model_release"),
    ("will it ring?", "reminder_sound"),
    ("does it make a sound", "reminder_sound"),
    ("does the reminder make a sound", "reminder_sound"),
    ("what sound does a reminder make?", "reminder_sound"),
    ("do you ring when a timer ends", "reminder_sound"),
    ("do you ring when a timer ends", "reminder_sound"),
    ("will it still ring", "reminder_sound"),
    ("will it even make a sound", "reminder_sound"),
    ("is it going to ring", "reminder_sound"),
    ("if i set one will it ring", "reminder_sound"),
    ("is it silent or will it ring", "reminder_sound"),
    ("will it make a loud noise", "reminder_sound"),
    ("how loud does it ring", "reminder_sound"),
    ("will it play a sound", "reminder_sound"),
    ("does it also beep", "reminder_sound"),
    ("does it have a sound", "reminder_sound"),
    ("what sound does it make", "reminder_sound"),
    ("will there be a sound", "reminder_sound"),
    ("will I hear it ring", "reminder_sound"),
    ("will this ring", "reminder_sound"),
    ("will the pc beep", "reminder_sound"),
    ("will my phone ring", "reminder_sound"),
    ("will you alert me", "reminder_sound"),
    ("will the wake up call ring", "reminder_sound"),
    ("what sound will wake me", "reminder_sound"),
    ("change the notification sound", "reminder_sound"),
)


def main() -> int:
    for said in GOES_TO_THE_MODEL:
        got = Q.match(said)
        check(f"left to the model: {said}", got is None, got and (got.name, got.f))
    for said, want in STAYS_INSTANT:
        got = Q.match(said)
        check(f"still instant: {said}", got is not None and got.name == want,
              got and (got.name, got.f))
    got = Q.match("what is good and bad about qwen3.5:9b")
    check("the second wording carries the model's name, not None",
          got is not None and got.f.get("model") == "qwen3.5:9b", got and got.f)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
