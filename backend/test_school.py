"""test_school.py - School mode's helpers (jarvis_school.py, 2026-12-23).

    python3 backend/test_school.py

Proves: countdown reminders are set 7 days, 2 days and the morning before (or
the owner's own days), past ones are skipped, "cancel that" can take them back,
"what's due" lists them once each, the coursework coach turns a note on and off,
School mode turns it on and "undo that mode" turns it off, and the coach note is
off by default. No network, no model.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-school-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_CONFIG_DIR"] = str(_TMP / "config")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_school.py", "jarvis_quick.py", "jarvis_answer_style.py", "jarvis_modes.py")

import jarvis_school as SC  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_answer_style as A  # noqa: E402
import jarvis_modes as M  # noqa: E402

PASSED, FAILED = [], []
NOW = time.mktime((2027, 2, 1, 12, 0, 0, 0, 0, -1))


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class Sched:
    def __init__(self):
        self.jobs = []

    def now(self):
        return NOW

    def add_at(self, kind, at, text="", source="app"):
        job = {"id": "j%d" % len(self.jobs), "kind": kind, "due": at, "text": text}
        self.jobs.append(job)
        return job

    def listed_of(self, kind):
        return [j for j in self.jobs if j["kind"] == kind]


def t_sentences():
    for said in ("add countdown reminders for my history exam on march 3",
                 "what's due", "what is due this week", "turn off the coursework coach",
                 "stop coaching me"):
        check(f"{said!r} is the school intent", getattr(Q.match(said), "name", "") == "school",
              Q.match(said))
    check("'turn on quiet hours' is untouched",
          getattr(Q.match("turn on quiet hours"), "name", "") != "school")


def t_countdown():
    s = Sched()
    reply, ids = SC.countdown("history exam", "march 3", [7, 2, 1], sched=s, now=NOW)
    got = [time.strftime("%m-%d %H", time.localtime(j["due"])) for j in s.jobs]
    check("7 days, 2 days and the morning before", got == ["02-24 09", "03-01 09", "03-02 08"],
          got)
    check("the reply names them and says how to undo", "cancel that" in reply and len(ids) == 3,
          reply)
    s = Sched()
    reply, ids = SC.countdown("essay", "february 4", [7, 2, 1], sched=s, now=NOW)
    check("past ones are skipped, and said", len(ids) == 2 and "passed" in reply, reply)
    s = Sched()
    reply, ids = SC.countdown("essay", "someday", [7], sched=s, now=NOW)
    check("an unreadable date sets nothing", not ids and not s.jobs, reply)
    got = SC.parse("add countdown reminders for my essay on march 3: 14 days and 3 days before")
    check("your own days", got["days"] == [14, 3], got)


def t_due():
    s = Sched()
    SC.countdown("history exam", "march 3", [7, 2, 1], sched=s, now=NOW)
    SC.countdown("lab report", "february 5", [2, 1], sched=s, now=NOW)
    out = SC.due("", sched=s, now=NOW)
    check("each piece once, soonest first",
          out.count("history exam") == 1 and out.index("lab report") < out.index("history exam"),
          out)
    week = SC.due("this week", sched=s, now=NOW)
    check("this week only", "lab report" in week and "history" not in week, week)


def t_coach():
    check("off by default", A.current_coach() == "off" and A.words_message() is None)
    SC.coach(True)
    check("on adds the note", "do not write" in (A.words_message() or {}).get("content", ""))
    SC.coach(False)
    check("off again", A.words_message() is None)
    M.handle("start school mode")
    check("School mode turns the coach on", A.current_coach() == "on")
    M.handle("undo that mode")
    check("undo turns it off", A.current_coach() == "off")


def main():
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"--- {name} ---")
            try:
                fn()
            except Exception as exc:  # pragma: no cover
                traceback.print_exc()
                check(f"{name} ran without crashing", False, repr(exc))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
