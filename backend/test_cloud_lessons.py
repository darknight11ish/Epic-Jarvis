"""test_cloud_lessons.py - cloud answers kept as lessons (2026-12-08).

    python3 backend/test_cloud_lessons.py

Proves: off by default and fail-closed; ON needs the card and a refused card
leaves it off; private and outside-text chats and sensitive topics save
nothing; emails, numbers, paths and keys are replaced before writing; a similar
question finds the lesson and counts the use; forget works; the chat door
answers, and the change needs the card.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_cloud_lessons.py", "jarvis_quick.py")

TMP = tempfile.mkdtemp(prefix="jarvis-lessons-")
os.environ["OPENJARVIS_CONFIG_DIR"] = TMP

import jarvis_cloud_lessons as CL  # noqa: E402
import jarvis_quick as Q  # noqa: E402

CL._config_dir = lambda: Path(TMP)

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class V:
    def __init__(self, ok): self.allowed = ok; self.outcome = "approved" if ok else "denied"


Q_TEXT = "How do I convert a Python list of strings into one comma separated string?"
A_TEXT = "Use ', '.join(items). It joins every string in the list with a comma and a space."


def main():
    check("off by default", CL.is_on() is False)
    r = CL.record(Q_TEXT, A_TEXT)
    check("record while off saves nothing", r["saved"] is False and CL.stats()["count"] == 0)

    calls = []
    st, b = CL.set_switch(True, gate_check=lambda a, d, p: (calls.append((a, d)), V(False))[1])
    check("a refused card leaves it off", CL.is_on() is False and b["ok"] is False and len(calls) == 1)
    check("card names what is kept and what never is",
          "private" in calls[0][1]["text"].lower() and "Nothing is sent" in calls[0][1]["text"])
    st, b = CL.set_switch(True, gate_check=lambda a, d, p: V(True))
    check("an approved card turns it on", CL.is_on() is True and b["changed"] is True)

    (Path(TMP) / CL.SWITCH_FILE).write_text("{not json", encoding="utf-8")
    check("a corrupt switch file reads as off", CL.is_on() is False)
    CL.set_switch(True, gate_check=lambda a, d, p: V(True))

    r = CL.record(Q_TEXT, A_TEXT)
    check("saves a normal cloud answer", r["saved"] is True and CL.stats()["count"] == 1)
    check("private chat saves nothing", CL.record("What is a good pasta sauce recipe tonight", A_TEXT,
                                                  body={"private": True})["saved"] is False)
    check("outside-text chat saves nothing", CL.record("What is a good pasta sauce recipe tonight", A_TEXT,
                                                       tainted=True)["saved"] is False)
    check("sensitive topic saves nothing",
          CL.record("What is my bank account number for the rent payment", A_TEXT)["saved"] is False
          and CL.record("Which medication should I take for a headache", A_TEXT)["saved"] is False)
    check("a too-short answer saves nothing", CL.record(Q_TEXT + " again", "ok")["saved"] is False)
    check("nothing extra was stored", CL.stats()["count"] == 1)

    pv = CL.preview("Email bob@example.com about https://x.io/a?token=1 at 555-123-4567 from C:\\Users\\mario\\a.txt",
                    "Your key sk-abcdefghijklmnop1234 is at 192.168.1.5 and id 12345678 is long.")
    blob = pv["question"] + pv["answer"]
    check("emails, urls, phones, paths, keys, IPs and long numbers are replaced",
          not any(x in blob for x in ("bob@", "x.io", "555-123", "mario", "sk-abc", "192.168", "12345678"))
          and pv["replaced"] >= 6, blob)

    hit = CL.lookup("how can I convert a python list of strings into a comma separated string")
    check("a similar question finds the lesson", hit is not None and "join" in hit["answer"])
    check("a different question does not", CL.lookup("what is the capital of france please tell") is None)
    check("a private chat never gets a lesson", CL.lookup(Q_TEXT, body={"private": True}) is None)
    check("the use is counted", CL.stats()["times_used"] == 1)
    check("same question again updates, does not duplicate",
          CL.record(Q_TEXT, A_TEXT + " Newer.")["saved"] and CL.stats()["count"] == 1)

    # chat door
    for s in ("what cloud lessons do you have", "show my cloud lessons", "how many cloud lessons",
              "do you save cloud answers", "is saving cloud answers on"):
        i = Q._cloud_lessons_prompt(s)
        check(f"door reads {s!r}", i is not None and i.name == "cloud_lessons")
    check("door ignores near misses", all(Q._cloud_lessons_prompt(s) is None for s in
                                          ("what lessons do you have", "turn on the cloud", "forget my notes")))
    r = Q._run_cloud_lessons({})
    check("answer says on and shows the question", "on." in r.reply and "comma" in r.reply, r.reply)
    check("cloud_lessons is read-only, the change is not",
          "cloud_lessons" in Q.READ_ONLY_INTENTS and "cloud_lessons_change" not in Q.READ_ONLY_INTENTS)
    i = Q._cloud_lessons_prompt("forget my cloud lessons")
    check("forget is a change intent", i is not None and i.name == "cloud_lessons_change")
    r = Q._run_cloud_lessons_change({"kind": "forget"})
    check("forget clears them", "Forgot 1" in r.reply and CL.stats()["count"] == 0, r.reply)
    st, b = CL.set_switch(False)
    check("off is instant, no card", CL.is_on() is False and b["card"] is False)
    r = Q._run_cloud_lessons({})
    check("answer says off", "is off" in r.reply, r.reply)

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
