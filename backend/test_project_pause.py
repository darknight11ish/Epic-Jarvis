"""test_project_pause.py - pause and resume a project, and add to its work list.

    python3 -B backend/test_project_pause.py

Field test: "pause the project" did nothing and "add to the work list" saved
nothing. Real SQLite for projects and the scheduler in a scratch folder; no
model, no network.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_projects.py", "jarvis_quick.py", "jarvis_schedule.py")
TMP = Path(tempfile.mkdtemp(prefix="jarvis-pause-"))
os.environ["JARVIS_PROJECTS_DB"] = str(TMP / "projects.db")
os.environ["JARVIS_RECEIPTS_DB"] = str(TMP / "receipts.db")
os.environ["JARVIS_SCHEDULE_DB"] = str(TMP / "schedule.db")
os.environ["OPENJARVIS_HOME"] = str(TMP / "home")
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "home")

import jarvis_projects as P  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

PASSED, FAILS = [], []


def check(label, ok, detail=""):
    print(("ok    " if ok else "      FAIL ") + label + (f"  [{detail}]" if detail and not ok else ""))
    (PASSED if ok else FAILS).append(label)


NOW = time.mktime(time.strptime("2026-12-23 09:30:00", "%Y-%m-%d %H:%M:%S"))
sched = S.Scheduler(path=TMP / "schedule.db")
P._reset_for_tests()
store = P.get()
garden = store.create({"name": "Garden", "kind": "life"}, here=True)
bare = store.create({"name": "Bare", "kind": "life", "work_list": ""}, here=True)
store.add_work_item(garden["id"], {"title": "Dig the bed", "status": "ready"})


def ask(text, **kw):
    r = Q.answer(text, sched=sched, now=NOW, **kw)
    return "" if r is None else r.reply


def ready():
    return [i["title"] for i in store.ready_next(limit=10)]


def on_list():
    return [t["text"] for t in sched.todos() if t.get("list") == garden["work_list"]["name"]]


# ---- pause and resume ----
check("a ready item is offered before the pause", "Dig the bed" in ready())
said = ask("Pause the Garden project")
check("pause says so", said.startswith('Paused "Garden"'), said)
check("it is paused in the store", store.get(garden["id"])["paused"] is True)
check("a paused project's work is not offered", "Dig the bed" not in ready(), repr(ready()))
P._reset_for_tests()                       # a restart: only projects.db is left
store = P.get()
check("still paused after a restart", store.get(garden["id"])["paused"] is True)
check("pausing again is said, not repeated",
      ask("pause project garden") == '"Garden" is already paused.')
said = ask("resume the Garden project")
check("resume says so", said == 'Resumed "Garden".', said)
check("its work is offered again", "Dig the bed" in ready())
check("resuming a project that is not paused says so",
      "is not paused" in ask("unpause the garden project"))
said = ask("pause the Attic project")
check("an unknown project is left to the model", said == "" or "Attic" in said, said)
store.set_plan_fields(bare["id"], {"status": "done"})
said = ask("pause the Bare project")
check("a finished project cannot be paused",
      "cannot be paused" in said and store.get(bare["id"])["paused"] is False, said)
for text in ("pause the music", "resume the timer", "pause"):
    r = Q._project_change(Q.normalize_spoken_command(text))
    check(f"\"{text}\" is not a project's", r is None, repr(r))

code, out = P.handle_post(f"/api/projects/{garden['id']}", {"paused": True})
check("the apps' own route pauses", code == 200 and out["project"]["paused"] is True, repr(out))
code, out = P.handle_post(f"/api/projects/{garden['id']}", {"paused": "yes"})
check("a made-up value is refused", code == 400, repr(out))
P.handle_post(f"/api/projects/{garden['id']}", {"paused": False})

# ---- adding to the work list ----
for i, text in enumerate((
        "add Buy compost to the work list of Garden",
        "add rake the leaves to the Garden work list",
        "put prune the roses on the work list for the Garden project")):
    said = ask(text)
    check(f"\"{text}\" says it was added", "to the work list of \"Garden\"" in said, said)
    check("and it really was saved", len(on_list()) == i + 1, repr(on_list()))
check("the owner's capitals are kept", "Buy compost" in on_list(), repr(on_list()))
said = ask("what is on the work list of Garden")
check("the read shows the list AND the plan",
      all(w in said for w in ("Buy compost", "rake the leaves", "Dig the bed")), said)
said = ask("add a work item water daily to Garden")
check("\"a work item\" goes to the plan",
      "work items of \"Garden\"" in said
      and "water daily" in [i["title"] for i in store.work_items(garden["id"])], said)
said = ask("add sweep to the work list of Bare")
check("a project with no named list gets a work item",
      "sweep" in [i["title"] for i in store.work_items(bare["id"])], said)
said = ask("add sweep to the work list of Nowhere")
check("no such project: nothing added, and it says so",
      "nothing was added" in said, said)
said = ask("add mulch to the work list", project={"given": True, "ok": True, "id": garden["id"],
                                                 "name": "Garden"})
check("in a project chat, \"the work list\" is that project's",
      "mulch" in on_list(), said + repr(on_list()))
ask("add chalk to the work list")
check("outside a project chat it is the list called work, as before",
      [t["text"] for t in sched.todos() if t.get("list") == "work"] == ["chalk"])
said = ask("add milk to the shopping work list")
check("a list that is not a project keeps its own lane", "Garden" not in said, said)

print(f"\n{len(PASSED)} passed, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
