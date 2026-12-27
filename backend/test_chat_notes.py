"""Topic notes from saved chats (jarvis_chat_notes), on the reading log.

    python3 test_chat_notes.py
"""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_chat_notes.py")
import jarvis_reading_log as R  # noqa: E402
import jarvis_chat_notes as N  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


tmp = Path(tempfile.mkdtemp(prefix="chat-notes-"))
SET = tmp / "reading-log.json"
LOG = R.Log(tmp / "log.db", key_provider=lambda: b"k" * 32)
N.topic_mode = lambda topic, text: "off" if topic == "Secret" else "both"
N.is_sensitive = lambda text: "doctor" in text


class Chats:
    def __init__(self):
        self.said = {}
        self.busy = set()

    def notes_index(self):
        return {"ok": True, "why": "", "complete": True, "busy": set(self.busy),
                "chats": {c: (len(t), sum(map(len, t))) for c, t in self.said.items()}}

    def notes_texts(self, cid):
        return list(self.said.get(cid, []))


chats = Chats()
chats.said["chat-garden1"] = ["I am building raised beds this spring"]
asked = []
replies = []


def ask(prompt):
    asked.append(prompt)
    return replies.pop(0)


def reply(add=(), change=(), remove=()):
    return json.dumps({"add": [{"topic": t, "note": n} for t, n in add],
                       "change": [{"id": i, "note": n} for i, n in change], "remove": list(remove)})


def run(**kw):
    return N.run(log=LOG, chats=chats, ask=ask, reader="m1", path=SET, **kw)


def lines():
    return [ln for g in N.topics(log=LOG, chats=chats) for ln in g["lines"]]


# -- off until switched on, and on only by a card ---------------------------------
check("off by default", N.enabled(SET) is False)
check("off reads nothing", run()["read"] == 0 and asked == [])


class V:
    def __init__(self, allowed, tier="ask", outcome=None):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome


cards = []


def gate(verdict):
    def g(action, detail, prompt):
        cards.append((action, prompt))
        return verdict
    return g


N.set_enabled(True, gate=gate(V(False, outcome="denied")), tier_of=lambda a: "ask", path=SET, spawn=False)
check("a no keeps it off", N.enabled(SET) is False and cards[-1][0] == "chat_notes_on")
N.set_enabled(True, gate=gate(V(True, tier="auto")), tier_of=lambda a: "ask", path=SET, spawn=False)
check("a yes that no person gave keeps it off", N.enabled(SET) is False)
got = N.set_enabled(True, gate=gate(V(True)), tier_of=lambda a: "auto", path=SET, spawn=False)
check("a loosened tier line turns nothing on", got["ok"] is False and N.enabled(SET) is False)
got = N.set_enabled(True, gate=gate(V(True)), tier_of=lambda a: "ask", path=SET, spawn=False)
check("a person's yes turns it on", got["on"] is True and N.enabled(SET))

# -- reading ----------------------------------------------------------------------
replies.append(reply(add=[("Garden", "Building raised beds this spring."),
                          ("Health", "Seeing the doctor about their back."),
                          ("Secret", "Something in a topic they turned off.")]))
got = run()
check("a chat is read once", got["read"] == 1 and len(asked) == 1, got)
check("the model is told the messages are data", "DATA" in asked[0] and "raised beds" in asked[0])
view = lines()
check("an off topic is not noted", len(view) == 2, view)
held = [ln for ln in view if ln["held"]]
check("a sensitive line waits for a yes", len(held) == 1 and "doctor" in held[0]["text"], view)
check("a second look reads nothing", run()["read"] == 0 and len(asked) == 1)

beds = next(ln for ln in view if not ln["held"])
chats.said["chat-garden1"].append("The beds are done, now planting beans")
replies.append(reply(change=[(beds["id"], "Raised beds are done; planting beans.")]))
run()
check("only the new messages are sent", "planting beans" in asked[-1]
      and "- I am building raised beds" not in asked[-1], asked[-1])
check("the line is updated", any(ln["text"] == "Raised beds are done; planting beans." for ln in lines()))

# -- the owner's words win ----------------------------------------------------------
N.change(beds["id"], "edit", "Two raised beds by the shed.", log=LOG, chats=chats)
chats.said["chat-garden1"].append("actually adding a third bed")
replies.append(reply(change=[(beds["id"], "Adding a third bed.")], remove=[beds["id"]]))
run()
mine = next(ln for ln in lines() if ln["id"] == beds["id"])
check("a correction is never written over", mine["text"] == "Two raised beds by the shed." and mine["yours"])
check("... and the newer note is offered beside it", mine["newer"] == "Adding a third bed.")
N.change(beds["id"], "use_newer", log=LOG, chats=chats)
check("the owner may take the newer one", any(ln["text"] == "Adding a third bed." for ln in lines()))

N.change(held[0]["id"], "keep", log=LOG, chats=chats)
check("keep lets a held line be used", not any(ln["held"] for ln in lines()))
N.change(held[0]["id"], "remove", log=LOG, chats=chats)
chats.said["chat-garden1"].append("the doctor again")
replies.append(reply(add=[("Health", "Seeing the doctor about their back.")]))
run()
check("a removed line does not come back", not any("doctor" in ln["text"] for ln in lines()), lines())

# -- recall ---------------------------------------------------------------------------
found = N.recall_lines("how are the raised beds in the garden going", log=LOG, chats=chats, path=SET)
check("a matching question gets the note, labelled",
      len(found) == 1 and found[0]["text"].startswith("From your saved chats") and "id" not in found[0], found)
check("an unrelated question gets nothing",
      N.recall_lines("what time is the train", log=LOG, chats=chats, path=SET) == [])

# -- busy, deleted, redo --------------------------------------------------------------
chats.said["chat-garden1"].append("one more thing")
chats.busy.add("chat-garden1")
before = len(asked)
run()
check("a chat still being written is left alone, notes kept", len(asked) == before and lines())
chats.busy.clear()
replies.append("not json")
got = run()
check("a reply that is not the asked shape changes nothing", got["failed"] == 1 and lines(), got)
del chats.said["chat-garden1"]
check("deleting the chat removes its notes at once", lines() == [] and LOG.entries("chats") == [])

# -- hidden, off, forget ---------------------------------------------------------------
chats.said["chat-other12"] = ["learning the accordion"]
replies.append(reply(add=[("Music", "Learning the accordion.")]))
run()
check("hidden lists show nothing", N.view("hide_memory_lists=1", log=LOG, chats=chats)["topics"] == [])
N.set_enabled(False, path=SET)
check("off is at once and keeps the notes", N.enabled(SET) is False and lines())
check("off means nothing is recalled",
      N.recall_lines("the accordion lessons and learning", log=LOG, chats=chats, path=SET) == [])
N.forget(log=LOG)
check("forget deletes them", lines() == [])

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
