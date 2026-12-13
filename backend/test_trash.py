"""test_trash.py - Atlas's trash bin (jarvis_trash.py, 2026-12-13).

    python3 backend/test_trash.py

What is proved, with a fake gate, a temporary vault and a temporary settings
folder (never the owner's):

  * a note the notes editor deletes or merges away is RECORDED by the trash:
    listed with where it came from, its type and its own timer;
  * a file Atlas did not put in `.trash` is listed, marked so, and never
    deleted on its own;
  * `put()` moves an ordinary file into Atlas's own store and refuses a file
    outside the allowed folders or behind a link;
  * restore puts it back and NEVER overwrites ("name (restored)"), refuses a
    folder that is gone outside the vault;
  * the keep time: the default, per type and per item, "forever";
  * longer applies at once with no card; SHORTER raises ONE card naming what
    would go sooner, and a no changes nothing;
  * the hourly look: a heads-up the day before (a count, never a name), and a
    deletion only after it; an item overdue with no heads-up is warned first;
  * emptying, or deleting one item, raises ONE card listing every item with
    its type, age and size and the total; a no, or a trash that changed while
    the card waited, deletes nothing;
  * the tier must be "ask"; the gate rows, the tier lines and the scheduler
    kinds are where they must be; the HTTP route answers only /api/trash.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import sys
import tempfile
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)
from _where import REPO  # noqa: E402

_TMP = Path(tempfile.gettempdir()) / ("jarvis-trash-" + secrets.token_hex(6))
_TMP.mkdir(parents=True, exist_ok=True)
VAULT = _TMP / "vault"
(VAULT / ".obsidian").mkdir(parents=True, exist_ok=True)
FOLDER = _TMP / "Documents"
FOLDER.mkdir()
os.environ["OPENJARVIS_HOME"] = str(_TMP / "home")
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_RECEIPTS_DB"] = str(_TMP / "receipts.db")
os.environ["JARVIS_SCHEDULE_DB"] = str(_TMP / "schedule.db")
os.environ["JARVIS_OBSIDIAN_VAULT"] = str(VAULT)

FW = types.ModuleType("jarvis_framework")
FW.CONFIG_DIR = _TMP / "config"
FW.LOG_DIR = _TMP / "log"
FW.load_framework = lambda: {"notes": {"obsidian": {"vault_directory": str(VAULT)}}}
AUDIT = []
FW.audit_log = lambda event, detail: AUDIT.append((event, detail))
TIERS = {}
FW.action_tier = lambda action: TIERS.get(action, "ask")
sys.modules["jarvis_framework"] = FW

import jarvis_notes_edit as E  # noqa: E402
import jarvis_schedule as S  # noqa: E402
import jarvis_trash as T  # noqa: E402

PASSED, FAILED = [], []
DAY = 86400.0


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    def __init__(self, allowed, outcome="approved", tier="ask"):
        self.allowed, self.outcome, self.tier = allowed, outcome, tier
        self.reason = ""


def gate(allowed=True, outcome="approved", before=None):
    calls = []

    def g(action, detail, prompt):
        calls.append((action, detail, prompt))
        if before is not None:
            before()
        return Verdict(allowed, outcome)

    g.calls = calls
    return g


NOW = lambda f: f()  # noqa: E731 - run the card's thread body at once


def reset():
    for child in list(VAULT.iterdir()):
        if child.name != ".obsidian":
            shutil.rmtree(child, ignore_errors=True) if child.is_dir() else child.unlink()
    shutil.rmtree(_TMP / "config" / "atlas-trash", ignore_errors=True)  # T.store_root(), inside _TMP
    for child in list(FOLDER.iterdir()):
        shutil.rmtree(child, ignore_errors=True) if child.is_dir() else child.unlink()
    E._reset_for_tests()
    with T._CARD_LOCK:
        T._WAITING.clear()
        T._LAST.clear()
    AUDIT.clear()
    TIERS.clear()


check("the test's trash store is inside its own temp folder",
      T.store_root() == _TMP / "config" / "atlas-trash", T.store_root())


def note(rel, text="hello"):
    p = VAULT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def delete_notes(paths):
    """Delete through the REAL notes editor route, with a yes."""
    code, out = E.handle_delete({"paths": paths}, gate_check=lambda a, d, p: Verdict(True),
                                wait_s=2.0)
    end = time.time() + 5
    while out.get("state") == "waiting" and time.time() < end:
        time.sleep(0.02)
        code, out = E.change_status(out["id"])
    return code, out


def by_name(name):
    return next((i for i in T.view()["items"] if i["name"] == name), None)


def back_date(item_id, days):
    doc = T._load_index()
    for i in doc["items"]:
        if i["id"] == item_id:
            i["deleted_at"] = time.time() - days * DAY
    T._save_index(doc)


# ── a deleted note is recorded, with where it came from ────────────────────
reset()
note("Shopping.md", "milk")
note("Work/Plan.md", "plan")
code, out = delete_notes(["Shopping.md", "Work/Plan.md"])
check("the notes editor's delete still answers saved", out.get("state") == "saved", out)
v = T.view()
row = by_name("Plan.md")
check("a deleted note is listed in Atlas's trash", v["count"] == 2 and row is not None, v)
check("its record says where it came from and that Atlas put it there",
      row and row["by_atlas"] and row["from"].endswith("Work/Plan.md") and row["type"] == "notes", row)
check("it follows the 30-day default until something else is set",
      row and "30 days" in row["keep_words"] and row["goes_at"] is not None, row)
check("the delete reply now names Trash in both apps", "Trash (Settings on the PC, Brain on the phone)" in str(out.get("message")), out)
check("the note itself is still in the vault's own .trash folder",
      (VAULT / ".trash" / "Work" / "Plan.md").is_file())

# ── merge records the notes that leave ──────────────────────────────────────
reset()
note("A.md", "a\n")
note("B.md", "b\n")
code, out = E.handle_merge({"into": "A.md", "paths": ["B.md"]},
                           gate_check=lambda a, d, p: Verdict(True), wait_s=2.0)
end = time.time() + 5
while out.get("state") == "waiting" and time.time() < end:
    time.sleep(0.02)
    code, out = E.change_status(out["id"])
check("a merged-away note is recorded too", by_name("B.md") is not None and by_name("B.md")["by_atlas"],
      T.view())

# ── a file Atlas did not put there ─────────────────────────────────────────
reset()
(VAULT / ".trash").mkdir()
(VAULT / ".trash" / "Old.md").write_text("old")
os.utime(VAULT / ".trash" / "Old.md", (time.time() - 400 * DAY,) * 2)
row = by_name("Old.md")
check("a file Obsidian put in .trash is listed, marked not by Atlas",
      row is not None and not row["by_atlas"] and row["said"] == T.NOT_BY_ATLAS, row)
got = T.sweep(notify=lambda n: True)
check("and the hourly look never deletes it, however old",
      (VAULT / ".trash" / "Old.md").is_file() and got["deleted"] == 0, got)
code, out = T.request_keep({"do": "keep", "id": row["id"], "keep": 5}, gate=gate(), spawn=NOW)
check("a keep time cannot be set on it (Atlas never times it)", code == 400, out)

# ── put(): an ordinary file into Atlas's own store ─────────────────────────
reset()
pic = FOLDER / "Holiday.jpg"
pic.write_bytes(b"\xff\xd8 picture")
item, why = T.put(pic, roots=[FOLDER], by="test")
check("put() moves a file into Atlas's store", item is not None and not pic.exists()
      and (T._files_root() / item["stored"]).is_file(), why)
check("its type comes from the one extension table", item and item["type"] == "pictures")
outside = _TMP / "Elsewhere.txt"
outside.write_text("x")
item2, why2 = T.put(outside, roots=[FOLDER], by="test")
check("put() refuses a file outside the allowed folders, moving nothing",
      item2 is None and outside.is_file() and "not inside" in why2, why2)
try:
    (FOLDER / "Linked").symlink_to(_TMP, target_is_directory=True)
    item3, why3 = T.put(FOLDER / "Linked" / "Elsewhere.txt", roots=[FOLDER], by="test")
    check("put() refuses a file reached through a link", item3 is None and outside.is_file(), why3)
except (OSError, NotImplementedError):
    print("skip  put() through a link: this system cannot make one")

# ── restore: back where it came from, never over another file ─────────────
code, out = T.restore(item["id"])
check("restore puts a file back at its original place", code == 200 and pic.is_file(), out)
check("and it leaves the list", by_name("Holiday.jpg") is None)
pic.write_bytes(b"\xff\xd8 picture")
item, _w = T.put(pic, roots=[FOLDER], by="test")
pic.write_bytes(b"a NEW file with the same name")
code, out = T.restore(item["id"])
check("a taken name is restored as 'name (restored)'",
      code == 200 and (FOLDER / "Holiday (restored).jpg").is_file(), out)
check("and the file that was there is untouched (never overwritten)",
      pic.read_bytes() == b"a NEW file with the same name")
check("the answer says it plainly", "already there" in out.get("message", ""), out)
gone = FOLDER / "Sub"
gone.mkdir()
(gone / "Report.pdf").write_bytes(b"%PDF")
item, _w = T.put(gone / "Report.pdf", roots=[FOLDER], by="test")
shutil.rmtree(gone)
code, out = T.restore(item["id"])
check("a folder that is gone outside the vault is refused in words",
      code == 409 and "gone" in out.get("error", "") and by_name("Report.pdf") is not None, out)

reset()
note("Work/Plan.md", "plan v1")
delete_notes(["Work/Plan.md"])
shutil.rmtree(VAULT / "Work")
code, out = T.restore(by_name("Plan.md")["id"])
check("a note's folder is recreated inside the vault", code == 200
      and (VAULT / "Work" / "Plan.md").read_text() == "plan v1", out)
note("Idea.md", "first")
delete_notes(["Idea.md"])
note("Idea.md", "second")
code, out = T.restore(by_name("Idea.md")["id"])
check("a note restored over a taken name becomes 'Idea (restored).md'",
      code == 200 and (VAULT / "Idea (restored).md").read_text() == "first"
      and (VAULT / "Idea.md").read_text() == "second", out)

# ── keep times: default, per type, per item ────────────────────────────────
reset()
note("N.md")
delete_notes(["N.md"])
pic = FOLDER / "P.png"
pic.write_bytes(b"png")
pitem, _w = T.put(pic, roots=[FOLDER], by="test")
nid = by_name("N.md")["id"]
g = gate()
code, out = T.request_keep({"do": "settings", "types": {"pictures": 90}}, gate=g, spawn=NOW)
check("a LONGER per-type time applies at once with no card", code == 200 and not g.calls, out)
check("pictures now keep 90 days and notes still follow the default",
      "90 days" in by_name("P.png")["keep_words"] and "30 days" in by_name("N.md")["keep_words"])
code, out = T.request_keep({"do": "keep", "id": nid, "keep": "forever"}, gate=g, spawn=NOW)
check("'keep forever' on one item applies at once", code == 200 and not g.calls
      and by_name("N.md")["goes_at"] is None and by_name("N.md")["said"] == "Kept until you delete it.", out)
g = gate(allowed=False, outcome="denied")
code, out = T.request_keep({"do": "keep", "id": nid, "keep": 3}, gate=g, spawn=NOW)
check("SHORTENING one item raises ONE card", len(g.calls) == 1 and g.calls[0][0] == T.SHORTER_ACTION, g.calls)
check("the card names the item that would go sooner", '"N.md"' in g.calls[0][2], g.calls[0][2])
check("a no changes nothing", by_name("N.md")["goes_at"] is None and code == 409, out)
g = gate()
code, out = T.request_keep({"do": "settings", "default": 7}, gate=g, spawn=NOW)
check("a shorter default raises the card too", len(g.calls) == 1 and g.calls[0][0] == T.SHORTER_ACTION)
check("and a yes saves it", T.settings()["default"] == 7 and code == 200, out)
check("the per-item forever still wins", by_name("N.md")["goes_at"] is None)
g = gate()
code, out = T.request_keep({"do": "settings", "types": {"documents": 2}}, gate=g, spawn=NOW)
check("shortening a type that holds nothing yet still asks (things deleted later go sooner)",
      len(g.calls) == 1 and "nothing in the trash now" in g.calls[0][2], g.calls)
code, out = T.request_keep({"do": "settings", "default": 0}, gate=gate(), spawn=NOW)
check("0 days is refused in words", code == 400 and "1 to 3650" in out.get("error", ""), out)
TIERS[T.SHORTER_ACTION] = "auto"
g = gate()
code, out = T.request_keep({"do": "settings", "default": 1}, gate=g, spawn=NOW)
check("a looser tier for the shorter card is refused", code == 503 and not g.calls, out)
TIERS.clear()

# ── the hourly look: heads-up, then delete ──────────────────────────────────
reset()
note("Due.md")
note("Later.md")
delete_notes(["Due.md", "Later.md"])
due_id = by_name("Due.md")["id"]
back_date(due_id, 29.5)
got = T.sweep(now=time.time() + 2 * DAY, notify=lambda n: False)
check("a heads-up that could not be sent marks nothing and deletes nothing",
      got["deleted"] == 0 and not by_name("Due.md")["heads_up_sent"]
      and (VAULT / ".trash" / "Due.md").is_file(), got)
sent = []
got = T.sweep(notify=lambda n: sent.append(n) or True)
check("an item due within a day gets ONE heads-up", got == {"warned": 1, "deleted": 0} and sent == [1], got)
words = T.notice_words(1)
check("the heads-up is a count and never a name", "Due.md" not in words and "1 thing" in words, words)
got = T.sweep(notify=lambda n: sent.append(n) or True)
check("a second look sends no second heads-up", got["warned"] == 0 and sent == [1], got)
later = time.time() + 0.6 * DAY
got = T.sweep(now=later, notify=lambda n: True)
check("its due time alone is not enough before a day has passed since the heads-up",
      got["deleted"] == 0 and (VAULT / ".trash" / "Due.md").is_file(), got)
got = T.sweep(now=time.time() + 1.1 * DAY, notify=lambda n: True)
check("a day after the heads-up and past its time, it is deleted for good",
      got["deleted"] == 1 and not (VAULT / ".trash" / "Due.md").exists(), got)
check("each automatic deletion writes an audit line with no name",
      any(e == "trash.auto_deleted" and d.get("id") == due_id and "name" not in d for e, d in AUDIT), AUDIT)
check("the other note is untouched", (VAULT / ".trash" / "Later.md").is_file())

reset()
note("Off.md")
delete_notes(["Off.md"])
back_date(by_name("Off.md")["id"], 45)
got = T.sweep(notify=lambda n: True)
check("an item overdue while the PC was off is warned first, never deleted unwarned",
      got == {"warned": 1, "deleted": 0} and (VAULT / ".trash" / "Off.md").is_file(), got)

reset()
note("Keep.md")
delete_notes(["Keep.md"])
kid = by_name("Keep.md")["id"]
back_date(kid, 29.5)
T.sweep(notify=lambda n: True)
T.request_keep({"do": "keep", "id": kid, "keep": 60}, gate=gate(), spawn=NOW)
check("lengthening after a heads-up clears it, so a fresh one comes later",
      not by_name("Keep.md")["heads_up_sent"])
got = T.sweep(now=time.time() + 1.5 * DAY, notify=lambda n: True)
check("and the item is no longer deleted on the old timer", got["deleted"] == 0, got)

# the notice really rides the scheduler's existing path
sched = S.Scheduler(_TMP / "sched-test.db")
_old_get = S.get
S.get = lambda: sched
try:
    check("the heads-up becomes ONE scheduler job of its own kind",
          T._send_notice(2) and len(sched.jobs_of(T.NOTICE_KIND)) == 1)
    job = sched.job(sched.jobs_of(T.NOTICE_KIND)[0])
    check("whose words are the count sentence", job and job.get("text") == T.notice_words(2), job)
    check("the hourly look is one quiet repeating job", T.ensure_job(sched) == "added"
          and T.ensure_job(sched) == "kept" and len(sched.jobs_of(T.SWEEP_KIND)) == 1)
finally:
    S.get = _old_get
k = S.KINDS.get(T.SWEEP_KIND)
check("the sweep kind tells nobody and is not listed in Coming up",
      k is not None and not k.notify and not k.owner_listed and k.silent)
check("the notice kind does tell the owner", S.KINDS.get(T.NOTICE_KIND) is not None
      and S.KINDS[T.NOTICE_KIND].notify)
check("jarvis_schedule imports this module before the loop starts", "jarvis_trash" in S.KIND_MODULES)

# ── deleting for good: ONE card listing everything ─────────────────────────
reset()
note("One.md", "1")
note("Two.md", "22")
delete_notes(["One.md", "Two.md"])
pic = FOLDER / "Pic.png"
pic.write_bytes(b"pngdata")
T.put(pic, roots=[FOLDER], by="test")
g = gate(allowed=False, outcome="denied")
code, out = T.request_delete({"do": "empty"}, gate=g, spawn=NOW)
prompt = g.calls[0][2] if g.calls else ""
check("emptying raises ONE trash_delete_for_good card", len(g.calls) == 1 and g.calls[0][0] == T.DELETE_ACTION, g.calls)
check("the card names every item, its type, age and size",
      all(s in prompt for s in ('"One.md" (notes, 0 days old, 1 byte)', '"Two.md" (notes',
                                '"Pic.png" (pictures')), prompt)
check("and the count, the total and that it cannot be undone",
      "3 item(s) taking 10 bytes" in prompt and "cannot be undone" in prompt, prompt)
check("a no deletes nothing", T.view()["count"] == 3 and code == 409, out)


def sneak():
    (VAULT / ".trash" / "Sneaky.md").write_text("new")


code, out = T.request_delete({"do": "empty"}, gate=gate(before=sneak), spawn=NOW)
check("a trash that changed while the card waited deletes nothing",
      T.view()["count"] == 4 and "changed" in out.get("error", ""), out)
code, out = T.request_delete({"do": "empty"}, gate=gate(), spawn=NOW)
check("a yes empties it all", code == 200 and T.view()["count"] == 0
      and not (VAULT / ".trash" / "One.md").exists(), out)
code, out = T.request_delete({"do": "empty"}, gate=gate(), spawn=NOW)
check("an empty trash raises no card", code == 200 and out["message"] == T.EMPTY_SAID, out)

reset()
note("Solo.md", "s")
note("Stay.md", "t")
delete_notes(["Solo.md", "Stay.md"])
g = gate()
code, out = T.request_delete({"do": "delete", "ids": [by_name("Solo.md")["id"]]}, gate=g, spawn=NOW)
check("deleting ONE item for good asks its own card naming it",
      len(g.calls) == 1 and '"Solo.md"' in g.calls[0][2] and '"Stay.md"' not in g.calls[0][2], g.calls)
check("and only that item goes", code == 200 and by_name("Solo.md") is None and by_name("Stay.md") is not None, out)
TIERS[T.DELETE_ACTION] = "auto"
g = gate()
code, out = T.request_delete({"do": "empty"}, gate=g, spawn=NOW)
check("a looser tier for deleting for good is refused", code == 503 and not g.calls, out)
TIERS.clear()
code, out = T.request_delete({"do": "delete", "ids": ["nope"]}, gate=gate(), spawn=NOW)
check("an unknown id is a 409 (a 404 means the route is missing to the apps)", code == 409, out)
with T._CARD_LOCK:
    T._WAITING.update({"id": "x", "what": "empty", "since": time.time()})
g = gate()
code, out = T.request_delete({"do": "empty"}, gate=g, spawn=NOW)
check("a second card while one waits is refused in words, with the view, and asks nothing",
      code == 202 and out.get("waiting") and "view" in out and not g.calls
      and by_name("Stay.md") is not None, out)
with T._CARD_LOCK:
    T._WAITING.clear()

# ── the notes editor's own empty route: records follow the folder ─────────
reset()
note("Gone.md")
delete_notes(["Gone.md"])
shutil.rmtree(VAULT / ".trash")
check("a record whose file is gone is dropped from the list", T.view()["count"] == 0
      and not T._load_index()["items"])

# ── the one extension table ────────────────────────────────────────────────
check("types come from one table", (T.type_of("a.MD"), T.type_of("b.docx"), T.type_of("c.HEIC"),
                                    T.type_of("d.zip")) == ("notes", "documents", "pictures", "other"))
check("the four types and their words", T.TYPES == ("notes", "documents", "pictures", "other")
      and T.TYPE_WORDS["other"] == "Other files")

# ── gate rows and tier lines ───────────────────────────────────────────────
sys.path.insert(0, str(REPO / "jarvis-backend"))
import jarvis_gate as GATE  # noqa: E402
for action, risk in ((T.DELETE_ACTION, "no"), (T.SHORTER_ACTION, "yes")):
    row = GATE._RISK.get(action)
    check(f"the published gate has a local _RISK row for {action}",
          row is not None and row[0] == risk and row[1] == "local", row)
    check(f"a denial of {action} writes no standing rule", action in GATE._NO_RULE_FROM_DENIAL)
for toml in (REPO / "jarvis-backend" / "jarvis-framework.toml",
             REPO / "backend" / "rebuilt" / "jarvis-framework.toml"):
    text = toml.read_text(encoding="utf-8")
    for action in (T.DELETE_ACTION, T.SHORTER_ACTION):
        check(f"{toml.parent.name}'s settings file asks for {action}",
              any(line.split("#")[0].replace(" ", "") == f'{action}="ask"' for line in text.splitlines()))

# ── HTTP ───────────────────────────────────────────────────────────────────
reset()


class H:
    path = ""

    def do_GET(self):
        return ("old-get",)

    def do_POST(self):
        return ("old-post",)

    def _send(self, code, body):
        return (code, body)


# --- chat and Atlas Live (jarvis_quick) ---------------------------------------
# Atlas Live speaks through the PC's own /api/chat, so these phrases are the
# voice route too. Every change goes through the same functions as the apps.
import jarvis_quick as Q  # noqa: E402

reset()
note("Groceries.md")
delete_notes(["Groceries.md"])


def said_for(text):
    intent = Q.match(text)
    if intent is None or intent.name not in ("trash", "trash_change"):
        return None, intent
    return Q._run_trash(intent.f), intent


res, it = said_for("what's in the trash?")
check("chat: 'what's in the trash?' lists it, read-only",
      res is not None and it.name == "trash" and "1 item" in res.reply and "trash" in Q.READ_ONLY_INTENTS,
      (it, res and res.reply))
check("chat: a change is NOT read-only (a private chat refuses it)",
      "trash_change" not in Q.READ_ONLY_INTENTS)
check("chat: a bare 'empty the trash' keeps the vault's own route",
      Q.match("empty the trash").name == "note_empty_trash")
res, it = said_for("keep things in the trash for 60 days")
check("chat: lengthening the default applies at once",
      res is not None and T.settings()["default"] == 60, res and res.reply)
res, it = said_for("keep deleted pictures for a year")
check("chat: a type's keep time", T.settings()["types"].get("pictures") == 365, res and res.reply)
res, it = said_for("keep Groceries in the trash forever")
check("chat: one item kept forever", by_name("Groceries.md")["keep"] == "forever", res and res.reply)
T._gate, _old_gate = gate(allowed=False, outcome="denied"), T._gate
T._spawn, _old_spawn = NOW, T._spawn
res, it = said_for("set the trash to 2 weeks")
check("chat: shortening raises the card, and a no changes nothing",
      res is not None and T.settings()["default"] == 60, res and res.reply)
res, it = said_for("empty Atlas's trash")
check("chat: emptying raises the card, and a no deletes nothing",
      res is not None and by_name("Groceries.md") is not None, res and res.reply)
T._gate, T._spawn = _old_gate, _old_spawn
res, it = said_for("restore Grocer from the trash")
check("chat: part of a name is never acted on, it is said",
      res is not None and "Did you mean" in res.reply and by_name("Groceries.md") is not None, res and res.reply)
res, it = said_for("restore Groceries from the trash")
check("chat: restore by name puts it back",
      res is not None and (VAULT / "Groceries.md").exists() and by_name("Groceries.md") is None,
      res and res.reply)
res, it = said_for("restore Nothing Here from the trash")
check("chat: an unknown name says so", res is not None and "Nothing called" in res.reply, res and res.reply)
check("chat: 'keep my notes in the trash for 90 days' means the type",
      Q.match("keep my notes in the trash for 90 days").f == {"do": "keep", "kind": "notes", "keep": 90})
check("chat: a nonsense time is not read as a keep time",
      Q.match("keep things in the trash for zero days") is None)
reset()

said = T.install(H, origin_ok=lambda s: True, token_ok=lambda s: True,
                 read_body=lambda s: json.dumps({"do": "nonsense"}).encode())
h = H()
h.path = "/api/trash"
code, body = h.do_GET()
check("GET /api/trash answers the list and the keep times",
      code == 200 and body["count"] == 0 and body["keep"]["default"] == 30, body)
code, body = h.do_POST()
check("a POST with an unknown 'do' is a plain 400", code == 400, body)
h.path = "/api/other"
check("other routes go to the old handler", h.do_GET() == ("old-get",))
check("install twice is a no-op", "already on" in T.install(H, origin_ok=None, token_ok=None, read_body=None))
SENT = []
H2 = type("H2", (), {"path": "", "do_GET": lambda self: ("old-get",),
                    "do_POST": lambda self: ("old-post",),
                    "_send": lambda self, code, body: SENT.append(code)})
T.install(H2, origin_ok=lambda s: True, token_ok=lambda s: False, read_body=lambda s: b"{}")
h2 = H2()
h2.path = "/api/trash"
h2.do_GET()
check("the token is checked first", SENT == [401], SENT)

shutil.rmtree(_TMP, ignore_errors=True)
print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
