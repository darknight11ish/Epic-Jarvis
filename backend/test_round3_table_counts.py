#!/usr/bin/env python3
"""Field test round 3 (2026-12-24): the model counted an attached calendar wrong
(34 Gym for 60). The PC now counts a table itself and hands the numbers over."""
from __future__ import annotations

import base64
import os
import sys
import tempfile
from pathlib import Path

_HOME = tempfile.mkdtemp()
for _key in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR", "OPENJARVIS_HOME", "JARVIS_HOME",
             "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
    os.environ[_key] = _HOME

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from _where import require_shipped  # noqa: E402
require_shipped("jarvis_attached_file.py")

import jarvis_attached_file as F  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def read(name, text, **kw):
    return F.read({"name": name, "data": base64.b64encode(text.encode()).decode()}, **kw)


def main() -> int:
    events = ["Gym"] * 60 + ["Team meeting"] * 48 + ["Dinner with friends"] * 36 + ["Doctor"] * 2
    table = "date,event,minutes\n" + "".join(
        f"2026-{1 + i % 12:02d}-{1 + i % 28:02d},{e},60\n" for i, e in enumerate(events))
    for name in ("calendar.csv", "calendar.txt"):
        words = read(name, table)["words"]
        for said in ("146 rows", "Gym 60", "Team meeting 48", "Dinner with friends 36", "Doctor 2"):
            check(f"{name}: {said!r} is counted", said in words, words[:600])
        check(f"{name}: the file's own words are still there", "2026-01-01,Gym,60" in words)
    # A file too long to show whole is still counted whole.
    words = read("big.csv", table, limit=600)["words"]
    check("counts cover rows that were cut off", "146 rows" in words and "Doctor 2" in words, words[:600])
    prose = "Dear all,\nwe met, we ate, and we left.\nThanks.\n"
    check("ordinary text gets no counts", "Counted by" not in read("note.txt", prose)["words"])
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + "; ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
