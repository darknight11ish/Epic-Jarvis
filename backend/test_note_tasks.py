#!/usr/bin/env python3
"""The to-dos inside the owner's notes (jarvis_note_tasks.py).

Run: python3 backend/test_note_tasks.py
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_TMP = Path(tempfile.mkdtemp(prefix="note-tasks-"))
VAULT = _TMP / "vault"
VAULT.mkdir()
(VAULT / ".obsidian").mkdir()
os.environ["JARVIS_OBSIDIAN_VAULT"] = str(VAULT)
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")

import jarvis_note_tasks as NT  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name)
    if not cond and detail != "":
        print("       ", detail)


TODAY = dt.date(2026, 12, 22)
(VAULT / "House.md").write_text(
    "# House\n"
    "- [ ] Call the roofer \U0001F4C5 2026-12-20\n"
    "- [ ] Book the chimney sweep \U0001F4C5 2026-12-24 \u23EB\n"
    "- [x] Paint the door\n"
    "- [-] Sell the boat\n"
    "- [ ] \n"
    "* [/] Sort the shed [due:: 2027-02-01]\n"
    "```\n- [ ] an example inside code\n```\n"
    "I still need to ring Sam about the fence.\n", encoding="utf-8")
(VAULT / "Templates").mkdir()
(VAULT / "Templates" / "Daily.md").write_text("- [ ] five minutes of stretching\n", encoding="utf-8")

vault, blocked, why = NT.open_vault()
check("the vault opens", vault is not None, why)
tasks = NT.collect(vault, blocked)
texts = [t["text"] for t in tasks]
check("open and started boxes are found, with the date marks taken out",
      texts == ["Call the roofer", "Book the chimney sweep", "Sort the shed"], texts)
check("done, cancelled, empty, code and template boxes are left out",
      not any(w in " ".join(texts) for w in ("Paint", "boat", "example", "stretching")), texts)
top = NT.near_term(tasks, today=TODAY, now=time.time())
check("overdue comes first, then due soon",
      [t["text"] for t in top][:2] == ["Call the roofer", "Book the chimney sweep"], top)
check("each says why", "overdue since 2026-12-20" in top[0]["why"]
      and "high priority" in top[1]["why"], [t["why"] for t in top])


def model(system, user):
    return {"lines": ["I still need to ring Sam about the fence.",
                      "Buy a new roof",                       # not in the note
                      "- [ ] Call the roofer \U0001F4C5 2026-12-20"]}


NT._reset_for_tests()
out = NT.start_scan(model=model, spawn=lambda run: run())
found = NT.scan_state()["found"]
check("the background read starts and finishes", out["ok"] and not NT.scan_state()["running"])
check("only a line really in the note, and not already a box, is suggested",
      [f["text"] for f in found] == ["I still need to ring Sam about the fence."], found)
check("... and it says it was suggested", bool(found) and found[0]["suggested"])


def broken(system, user):
    raise OSError("no model")


for i in range(3):
    (VAULT / f"n{i}.md").write_text(f"need to do thing {i}\n", encoding="utf-8")
NT._reset_for_tests()
NT.start_scan(model=broken, spawn=lambda run: run())
check("a model that does not answer is said plainly",
      "did not answer" in NT.scan_state()["why"], NT.scan_state())

before = {p: p.read_bytes() for p in VAULT.rglob("*.md")}
NT._reset_for_tests()
import jarvis_quick as Q  # noqa: E402
asks = {
    "can you go through my notes and determine what should be on my near term to do list?": "notes_todo",
    "what's on my to-do list in my notes": "notes_todo",
    "find to-dos i didn't write as boxes": "notes_todo_scan",
    "add 1 and 3 from my notes to my to-do list": "notes_todo_add",
}
for said, want in asks.items():
    got = Q.match(said)
    check(f"\"{said}\" is {want}", got is not None and got.name == want, got)
plain = Q.match("add milk to my to-do list")
check("an ordinary to-do is still an ordinary to-do",
      plain is not None and plain.name == "todo_add", plain)
reply = Q._run_notes_todo(Q.Intent("notes_todo"))
check("the answer lists the notes' to-dos and is kept private",
      "Call the roofer" in reply.reply and reply.private, reply.reply)


class Sched:
    added: list = []

    def add_todo(self, text, source="", due=None, priority=None):
        self.added.append(text)
        self.kept = (due, priority)
        return {"id": len(self.added)}


check("after a notes list, \"add 2 to my to-do list\" means item 2",
      Q.match("add 2 to my to-do list").name == "notes_todo_add")
Q._NOTE_TASKS_SHOWN["at"] = 0.0
check("... and otherwise it is an ordinary to-do",
      Q.match("add 2 to my to-do list").name == "todo_add")
Q._NOTE_TASKS_SHOWN["at"] = time.time()
sched = Sched()
Q._run_notes_todo_add(Q.Intent("notes_todo_add", {"numbers": [2, 99]}), sched)
check("adding by number adds that item and nothing else", sched.added == [reply.reply.split("\n2. ")[1].split(" (")[0]], sched.added)
Q._NOTE_TASKS_SHOWN["rows"] = [{"text": "pay the bill", "due": dt.date(2026, 12, 30),
                                "priority": 3}]
Q._run_notes_todo_add(Q.Intent("notes_todo_add", {"numbers": [1]}), sched)
check("the note's due date and priority go onto the to-do item",
      sched.kept == ("2026-12-30", "high"), sched.kept)
check("no note was changed", {p: p.read_bytes() for p in VAULT.rglob("*.md")} == before)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
if FAILED:
    print("failed: " + ", ".join(FAILED))
sys.exit(1 if FAILED else 0)
