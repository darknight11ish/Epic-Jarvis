"""test_tasks_now.py - "what should I do today", ranked by the owner's own rules.

The owner's pick of 2026-12-23, "usable + your rules". A FAKE vault and a fake
to-do list; no model, no network.
"""
import datetime as dt
import os
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CFG = tempfile.mkdtemp(prefix="jarvis-tasks-cfg-")
os.environ["JARVIS_CONFIG_DIR"] = CFG
os.environ["OPENJARVIS_HOME"] = CFG
VAULT = Path(tempfile.mkdtemp(prefix="jarvis-tasks-vault-"))
(VAULT / ".obsidian").mkdir()
os.environ["JARVIS_OBSIDIAN_VAULT"] = str(VAULT)

import _where  # noqa: E402
import jarvis_note_tasks as NT  # noqa: E402
import jarvis_quick as Q  # noqa: E402

_where.require_shipped("jarvis_note_tasks.py", "jarvis_quick.py")

passed, failed = 0, []


def check(name, ok, got=None):
    global passed
    if ok:
        passed += 1
        print("ok   ", name)
    else:
        failed.append(name)
        print("FAIL ", name, "" if got is None else repr(got)[:600])


today = dt.date.today()
day = lambda n: (today + dt.timedelta(days=n)).isoformat()  # noqa: E731
(VAULT / "jobs.md").write_text(
    f"- [ ] fix the boiler\n- [ ] send the work report\n- [ ] learn the kazoo someday\n"
    f"- [ ] pay the old bill \U0001F4C5 {day(-3)}\n- [ ] book the dentist \U0001F4C5 {day(5)}\n",
    encoding="utf-8")

rules = NT.parse_priorities("# Mine\n- work\n- house: boiler, roof\nshow: 99\nignore: someday\n"
                            "- [ ] not a priority\n")
check("priorities are read in order, a box is not one",
      [n for n, _ in rules["priorities"]] == ["work", "house"], rules)
check("show is capped at 30", rules["show"] == 30)


class Sched:
    def todos(self):
        return [{"text": "water the plants", "due_date": day(0), "state": "active"},
                {"text": "fix the boiler", "state": "active"},
                {"text": "milk", "list_name": "shopping", "state": "active"}]


def ask(when):
    return Q._run_tasks_now({"when": when}, Sched()).reply


said = ask("top")
check("with no priorities note it says how to make one", "Atlas priorities" in said, said)
check("the shopping list is left out", "milk" not in said)
check("a to-do also in a note is listed once", said.count("fix the boiler") == 1, said)

(VAULT / "Atlas priorities.md").write_text(
    "- work\n- house: boiler\nignore: someday\n", encoding="utf-8")
said = ask("top")
check("the priority is given as the reason", 'your priority "work"' in said, said)
check("an ignored task is left out", "kazoo" not in said, said)
check("work outranks house",
      said.index("send the work report") < said.index("fix the boiler"), said)

check("overdue lists only what is late",
      "pay the old bill" in ask("overdue") and "dentist" not in ask("overdue"), ask("overdue"))
check("due today includes late and today's",
      "water the plants" in ask("today") and "dentist" not in ask("today"), ask("today"))
check("due this week reaches five days out", "book the dentist" in ask("this week"))

mon = dt.date(2027, 1, 4)
tasks = [{"text": f"task {i}", "path": "a.md", "line": i, "mtime": 0, "due": None} for i in range(12)]
tasks += [{"text": "late", "path": "a.md", "line": 99, "mtime": 0, "due": mon - dt.timedelta(2)},
          {"text": "thursday thing", "path": "a.md", "line": 98, "mtime": 0, "due": mon + dt.timedelta(3)}]
plan = NT.plan_week(tasks, NT.parse_priorities("per day: 2\ndays off: saturday, sunday\n"), today=mon)
names = [[t["text"] for t in ts] for _d, ts in plan]
check("late work is today and a dated one on its day",
      "late" in names[0] and "thursday thing" in names[3], names)
check("two a day on work days, none on days off",
      [len(n) for n in names] == [2, 2, 2, 2, 2, 0, 0], names)
check("each line carries the day it was put on", plan[1][1][0]["due"] == mon + dt.timedelta(1))
said = ask("plan")
check("the plan says nothing is saved", "Nothing is saved yet" in said and "1. " in said, said)

for said_, when in (("What should I do today?", "top"), ("prioritise my tasks", "top"),
                    ("what are my priorities", "top"), ("what's overdue", "overdue"),
                    ("Plan my week", "plan"), ("plan my day", "top"),
                    ("what is due this week", "this week"), ("what's due today", "today")):
    got = Q.match(said_)
    check(f"{said_!r} -> {when}",
          got is not None and got.name == "tasks_now" and got.f["when"] == when, got)
for said_ in ("what should I do about my boss", "what is due process", "plan my wedding"):
    got = Q.match(said_)
    check(f"{said_!r} is not taken", got is None or got.name != "tasks_now", got)
check("reading only", "tasks_now" in Q.READ_ONLY_INTENTS)

print(f"\n{passed} passed, {len(failed)} failed")
sys.exit(1 if failed else 0)
