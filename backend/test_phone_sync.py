"""jarvis_phone_sync.py - the phone's items handed back to the PC.

    python3 test_phone_sync.py

No network, no real gate, no Obsidian: the scheduler is the real one in a temp
folder, the note app and chat history are small fakes. What is pinned:

1. NEVER TWICE. A second send of the same id adds nothing, and a half-done one
   is "unsure", never redone.
2. A PASSED TIME IS NOT SET AGAIN.
3. A NOTE GOES THROUGH THE NOTE GATE: filed, waiting for a card, refused (no
   second card by itself), or no note app (kept on the phone).
4. A PHONE CHAT is kept only when history is on, and marked so the learner
   never reads it.
5. THE LEDGER HOLDS NO WORDS.
6. THE ROUTE checks origin and token first.
"""
import io
import json
import os
import sys
import tempfile
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import BACKEND, require_shipped  # noqa: E402

require_shipped("jarvis_phone_sync.py")
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-phonesync-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP)
os.environ["OPENJARVIS_HOME"] = str(_TMP / "home")
fw = types.ModuleType("jarvis_framework")
fw.CONFIG_DIR = _TMP
fw.LOG_DIR = _TMP
fw.load_framework = lambda: {}
AUDIT = []
fw.audit_log = lambda e, d: AUDIT.append((e, json.dumps(d)))
sys.modules["jarvis_framework"] = fw

import jarvis_phone_sync as P  # noqa: E402
import jarvis_schedule as S  # noqa: E402

FAILS = []


COUNT = []


def check(name, cond, detail=""):
    COUNT.append(name)
    print(("ok    " if cond else "FAIL  ") + name + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


class Notes:
    """A fake jarvis_note_capture."""

    def __init__(self, targets=("obsidian",)):
        self.targets = list(targets)
        self.filed = []
        self.next = None          # (code, job) to answer the next capture with
        self.jobs = {}

    def available_targets(self):
        return list(self.targets)

    def capture(self, target, text, *, title="", notebook="", by=""):
        self.filed.append((target, text, title, by))
        if self.next is not None:
            code, job = self.next
            self.next = None
        else:
            code, job = 200, {"id": f"note_{len(self.filed)}", "state": "filed"}
        self.jobs[job.get("id")] = (code, job)
        return code, dict(job)

    def capture_status(self, job_id):
        if job_id in self.jobs:
            code, job = self.jobs[job_id]
            return code, dict(job)
        return 404, {"ok": False}


class Chats:
    def __init__(self, enabled=True):
        self.enabled = enabled
        self.turns = []

    def record_turn(self, body, *, turn=None, at=None):
        if not self.enabled:
            return {"recorded": False, "why": "Chat history is off."}
        self.turns.append((body, turn, at))
        return {"recorded": True}

    def status(self):
        return {"enabled": self.enabled}


def world(notes=None, chats=None, name="a"):
    sched = S.Scheduler(str(_TMP / f"{name}.db"), gate=lambda *a, **k: None,
                        tier_of=lambda a: "auto")
    ledger = P.Ledger(_TMP / f"{name}.json")
    sync = P.Sync(ledger, schedule=lambda: sched, notes=notes or Notes(),
                  chats=chats or Chats())
    return sync, sched


def one(sync, **item):
    code, out = sync.send({"items": [item]})
    assert code == 200, (code, out)
    return out["results"][0]


def jobs(sched):
    with sched._lock, sched._db() as c:
        return c.execute("SELECT kind, state FROM jobs").fetchall()


print("reminders, alarms, timers")
sync, sched = world(name="ring")
now = time.time()
r = one(sync, id="rem-00000001", kind="reminder", text="call Mom", made=now, due=now + 3600)
check("a future reminder is set on the PC", r["state"] == "saved" and r.get("job"), r)
check("its time comes back so the phone does not ring it twice", abs(r["due"] - (now + 3600)) < 2, r)
again = one(sync, id="rem-00000001", kind="reminder", text="call Mom", made=now, due=now + 3600)
check("the same id again adds nothing", again["state"] == "saved" and len(jobs(sched)) == 1,
      (again, len(jobs(sched))))
past = one(sync, id="rem-00000002", kind="alarm", text="", made=now - 7200, due=now - 60)
check("a time that passed is 'rang' and not set", past["state"] == "rang" and len(jobs(sched)) == 1, past)
t = one(sync, id="tim-00000001", kind="timer", text="eggs", made=now, due=now + 600)
check("a running timer is added with the time left", t["state"] == "saved" and len(jobs(sched)) == 2, t)
bad = one(sync, id="rem-00000003", kind="reminder", text="x", made=now)
check("no time: dropped, not retried for ever", bad["state"] == "dropped", bad)

print("notes")
notes = Notes(targets=("joplin", "obsidian"))
sync, _ = world(notes=notes, name="notes")
r = one(sync, id="note-0000001", kind="note", text="buy milk", made=now - 3600)
check("a note is filed, Obsidian first", r["state"] == "saved" and notes.filed[0][0] == "obsidian", r)
check("it says it came from the phone, with its time",
      notes.filed[0][1].startswith("From my phone, ") and notes.filed[0][1].endswith(": buy milk"),
      notes.filed[0][1])
one(sync, id="note-0000001", kind="note", text="buy milk", made=now - 3600)
check("never filed twice", len(notes.filed) == 1, notes.filed)
none = Notes(targets=())
sync, _ = world(notes=none, name="nonote")
r = one(sync, id="note-0000002", kind="note", text="x", made=now)
check("no note app: kept on the phone, with why", r["state"] == "kept" and r["why"] == P.NO_NOTE_APP, r)
none.targets = ["logseq"]
r = one(sync, id="note-0000002", kind="note", text="x", made=now)
check("kept items are tried again once it can", r["state"] == "saved", r)

notes = Notes()
sync, _ = world(notes=notes, name="card")
notes.next = (202, {"id": "note_card", "state": "waiting"})
r = one(sync, id="note-0000003", kind="note", text="y", made=now)
check("a card: waiting", r["state"] == "waiting", r)
r = one(sync, id="note-0000003", kind="note", text="y", made=now)
check("asking again raises no second card", r["state"] == "waiting" and len(notes.filed) == 1, r)
notes.jobs["note_card"] = (200, {"id": "note_card", "state": "not_filed", "outcome": "denied"})
r = one(sync, id="note-0000003", kind="note", text="y", made=now)
check("said no: refused", r["state"] == "refused", r)
r = one(sync, id="note-0000003", kind="note", text="y", made=now)
check("and no second card by itself", r["state"] == "refused" and len(notes.filed) == 1, r)
r = one(sync, id="note-0000003", kind="note", text="y", made=now, retry=True)
check("the owner's 'Try again' sends it again", r["state"] == "saved" and len(notes.filed) == 2, r)
notes.next = (202, {"id": "note_lost", "state": "waiting"})
one(sync, id="note-0000004", kind="note", text="z", made=now)
del notes.jobs["note_lost"]
r = one(sync, id="note-0000004", kind="note", text="z", made=now)
check("PC restarted before it saw how a card ended: unsure, not filed again",
      r["state"] == "unsure" and len(notes.filed) == 3, (r, len(notes.filed)))
r = one(sync, id="note-0000004", kind="note", text="z", made=now)
check("and it stays unsure by itself", r["state"] == "unsure" and len(notes.filed) == 3, r)
r = one(sync, id="note-0000004", kind="note", text="z", made=now, retry=True)
check("'Try again' after looking files it", r["state"] == "saved" and len(notes.filed) == 4, r)

print("chats")
chats = Chats()
sync, _ = world(chats=chats, name="chat")
r = one(sync, id="chat-0000001", kind="chat", text="what is 2+2", answer="4", made=now - 100)
body, turn, at = chats.turns[0]
check("a phone chat is kept", r["state"] == "saved" and at == now - 100, r)
check("its words are marked so the learner never reads them",
      body["messages"][0]["provenance"] == "unknown" and body["device"] == "phone", body)
check("one chat per day for phone answers", body["conversation_id"].startswith("phone-"), body)
check("the answer is kept", turn == {"answer": "4", "finish_reason": "stop"}, turn)
one(sync, id="chat-0000001", kind="chat", text="what is 2+2", answer="4", made=now)
check("never kept twice", len(chats.turns) == 1, chats.turns)
sync, _ = world(chats=Chats(enabled=False), name="chatoff")
r = one(sync, id="chat-0000002", kind="chat", text="hi", answer="hello", made=now)
check("history off: dropped, and says so", r["state"] == "dropped" and r["why"] == P.HISTORY_OFF, r)

print("half-done, ledger, limits")
sync, sched = world(name="half")
sync.ledger.write({"rem-00000009": {"kind": "reminder", "state": "started", "at": now}})
r = one(sync, id="rem-00000009", kind="reminder", text="x", made=now, due=now + 100)
check("a half-done id is unsure and not redone", r["state"] == "unsure" and not jobs(sched), r)


class Boom(Notes):
    def capture(self, *a, **k):
        raise RuntimeError("disk")


sync, _ = world(notes=Boom(), name="boom")
r = one(sync, id="note-0000005", kind="note", text="q", made=now)
check("a crash is unsure", r["state"] == "unsure", r)
r = one(sync, id="note-0000005", kind="note", text="q", made=now)
check("and stays unsure, never redone", r["state"] == "unsure", r)

sync, _ = world(name="words")
one(sync, id="note-0000006", kind="note", text="my secret words", made=now)
one(sync, id="chat-0000006", kind="chat", text="private question", answer="private answer", made=now)
ledger_text = (_TMP / "words.json").read_text()
check("the ledger holds no words", "secret" not in ledger_text and "private" not in ledger_text, ledger_text)
check("the audit line holds counts only", "secret" not in str(AUDIT), AUDIT[-3:])
sync, _ = world(name="limits")
code, _out = sync.send({"items": [{"id": "x" * 8}] * (P.MAX_ITEMS + 1)})
check("too many at once is refused", code == 400, code)
check("not a list is refused", sync.send({"items": "x"})[0] == 400)
check("a bad id is dropped", one(sync, id="!", kind="note")["state"] == "dropped")
check("an unknown kind is dropped", one(sync, id="abcdefgh", kind="weather")["state"] == "dropped")
damaged = P.Ledger(_TMP / "damaged.json")
damaged.path.write_text("not json")
check("a damaged ledger is set aside, not overwritten",
      damaged.read() == {} and damaged.path.with_suffix(".damaged").exists())

print("the route")


class Handler:
    sent = None

    def __init__(self, path, body=b"{}"):
        self.path = path
        self._body = body

    def _send(self, code, out):
        Handler.sent = (code, out)

    def do_POST(self):
        Handler.sent = ("original", None)


ALLOW = {"origin": True, "token": True}
line = P.install(Handler, origin_ok=lambda h: ALLOW["origin"], token_ok=lambda h: ALLOW["token"],
                 read_body=lambda h: h._body)
check("the banner line says what it is", "phone sync" in line, line)
Handler("/api/other").do_POST()
check("other routes go on", Handler.sent[0] == "original", Handler.sent)
ALLOW["token"] = False
Handler(P.PATH).do_POST()
check("no token: 401", Handler.sent[0] == 401, Handler.sent)
ALLOW.update(token=True, origin=False)
Handler(P.PATH).do_POST()
check("wrong origin: 403", Handler.sent[0] == 403, Handler.sent)
ALLOW["origin"] = True
Handler(P.PATH, b"{").do_POST()
check("bad JSON: 400", Handler.sent[0] == 400, Handler.sent)
P._DEFAULT = world(name="route")[0]
Handler(P.PATH, json.dumps({"items": []}).encode()).do_POST()
check("an empty send is fine", Handler.sent == (200, {"ok": True, "results": []}), Handler.sent)

print("reminders and list items copied from the phone's My day")
sync, sched = world(name="day")
now = time.time()
r = one(sync, id="day-item-0001", kind="list_item", text="milk", list="shopping", made=now)
check("a list item lands on that list",
      r["state"] == "saved" and [t["text"] for t in sched.todos("shopping")] == ["milk"], r)
one(sync, id="day-item-0001", kind="list_item", text="milk", list="shopping", made=now)
check("sent twice, there once", len(jobs(sched)) == 1, len(jobs(sched)))
r = one(sync, id="day-item-0002", kind="list_item", text="x", list="!!", made=now)
check("a list name the PC cannot use is said", r["state"] == "dropped" and r.get("why"), r)
soon = now + 3600
lt = time.localtime(soon)
soon = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, lt.tm_hour, lt.tm_min, 0, 0, 0, -1))
for i, repeat in enumerate(("daily", "weekly", "monthly", "yearly")):
    r = one(sync, id=f"day-rep-000{i}", kind="repeating", text=f"pills {repeat}", repeat=repeat,
            made=now, due=soon)
    check(f"a {repeat} reminder repeats on the PC at the phone's next time",
          r["state"] == "saved" and r.get("job") and abs(r["due"] - soon) < 90, r)
lt = time.localtime(soon)
first = f"2020-{lt.tm_mon:02d}-31"
r = one(sync, id="day-rep-0011", kind="repeating", text="rent", repeat="monthly", made=now,
        due=soon, first=first)
with sched._lock, sched._db() as c:
    rent = c.execute("SELECT rule FROM jobs WHERE text = 'rent'").fetchone()
check("a monthly one keeps its first day of the month",
      rent is not None and json.loads(rent[0])["day"] == 31, (r, rent and rent[0]))
r = one(sync, id="day-rep-0009", kind="repeating", text="later", repeat="daily",
        made=now, due=soon + 10 * 86400)
check("a repeat that starts later waits, so it cannot ring early", r["state"] == "kept", r)
r = one(sync, id="day-rep-0010", kind="repeating", text="odd", repeat="hourly", made=now, due=soon)
check("an unknown repeat is not guessed", r["state"] == "dropped", r)

print()
print(f"{len(COUNT) - len(FAILS)} passed, 0 skipped, {len(FAILS)} failed")
if FAILS:
    print("failed: " + ", ".join(FAILS))
    sys.exit(1)
