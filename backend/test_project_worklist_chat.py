"""test_project_worklist_chat.py - "what is on the work list of X?" answered by code.

    python3 -B backend/test_project_worklist_chat.py

Field test 2026-12-06, checks 57-58: that question got "I'll check the work list..."
and nothing else (the model had no tool that reads a project's work items - the one
it had, `project_read`, reads a FILE), and with the project's id handed to that file
reader one fresh chat hung for ten minutes. Now the question is a whole-sentence
fast-path read of projects.db, like "what am I working on". Real SQLite in a scratch
folder; no model, no network.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_projects.py", "jarvis_quick.py")
TMP = Path(tempfile.mkdtemp(prefix="jarvis-worklist-"))
os.environ["JARVIS_PROJECTS_DB"] = str(TMP / "projects.db")
os.environ["JARVIS_RECEIPTS_DB"] = str(TMP / "receipts.db")
os.environ["OPENJARVIS_HOME"] = str(TMP / "home")

import jarvis_projects as P  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILS = [], []


def check(label, ok, detail=""):
    print(("ok    " if ok else "      FAIL ") + label + (f"  [{detail}]" if detail and not ok else ""))
    (PASSED if ok else FAILS).append(label)


class Sched:
    def todos(self):
        return []

    def listed(self):
        return []


NOW = time.mktime(time.strptime("2026-12-08 09:30:00", "%Y-%m-%d %H:%M:%S"))
P._reset_for_tests()
s = P.get()
empty = s.create({"name": "Empty One", "kind": "life"}, here=True)
app = s.create({"name": "Field Test App", "kind": "coding"}, here=True)
s.add_work_item(app["id"], {"title": "Zebra check", "status": "ready", "priority": 0})
s.add_work_item(app["id"], {"title": "Write the tests", "status": "backlog", "priority": 1})
s.create({"name": "Field Test Two", "kind": "life"}, here=True)


def ask(text):
    return Q.answer(text, sched=Sched(), now=NOW)


for text in ("what is on the work list of Field Test App",
             "What's on the work list for Field Test App?",
             "show me the work list of the Field Test App project",
             "list the work items in Field Test App"):
    r = ask(text)
    check(f"answered by code, naming both items: {text!r}",
          r is not None and r.intent == "project_worklist" and "Zebra check" in r.reply
          and "Write the tests" in r.reply, r and (r.intent, r.reply))
r = ask("what is on the work list of Empty One")
check("a project with no items says so", r is not None and "no work items yet" in r.reply, r and r.reply)
r = ask("what is on the work list of Nonesuch")
check("an unknown project says so and does not guess",
      r is not None and "won't guess" in r.reply, r and r.reply)
r = ask("what is on the work list of Field Test")
check("two projects that fit: asks which",
      r is not None and "More than one" in r.reply, r and r.reply)
check("the answer is kept private (it quotes the owner's list)",
      ask("what is on the work list of Field Test App").private is True)
check("it is a read: listed as read-only and as a project read",
      "project_worklist" in Q.READ_ONLY_INTENTS and "project_worklist" in Q._PROJECT_INTENTS)
check("a near miss is not taken",
      (ask("my work list is long") is None
       or ask("my work list is long").intent != "project_worklist"))
print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
