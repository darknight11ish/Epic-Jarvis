"""test_forget_fact_chat.py - "forget that I like jazz" from chat and Atlas Live.

    python3 -B backend/test_forget_fact_chat.py

Mark, 2026-12-13: forget a saved fact from chat, with a confirm card, and
"make sure I can adjust everything properly in settings or in chat or atlas
live". The Memory screen already had its own Forget; chat only pointed there.

What this file proves, headless (no model, no network, no real card):

  1. The sentences that mean ONE saved fact reach `forget_fact`; casual
     "forget I asked" / "forget my question" / "forget it" do not.
  2. One fitting fact: the reply quotes it, says nothing is forgotten yet, and
     ONE card is raised under the existing `memory_manage` action.
  3. Approved: the fact is retired (stops being recalled, kept in history).
     Denied, timed out, or changed since: nothing is forgotten.
  4. Two or more fitting facts: numbered choices; the pick raises the card for
     that one only.
  5. No fitting fact, a private chat, or `memory_manage` not set to ask: nothing
     is raised and nothing is forgotten.
  6. The model's honest correction line now names both doors and says Atlas.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py", "rebuilt/jarvis_memory.py", "jarvis_agent.py")
sys.path.append(str(HERE / "rebuilt"))

TMP = Path(tempfile.mkdtemp(prefix="jarvis-forget-fact-"))
for k in ("JARVIS_CONFIG_DIR", "OPENJARVIS_CONFIG_DIR"):
    os.environ[k] = str(TMP)
os.environ["JARVIS_RECEIPTS_DB"] = str(TMP / "receipts.db")

import jarvis_memory as M  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_framework as fw  # noqa: E402

FAILED = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  ({detail!r})"))
    if not cond:
        FAILED.append(name)


def fresh_store():
    M._store = M.MemoryStore(path=TMP / f"memory-{time.time_ns()}.db",
                             embedder=M.HashEmbedder())
    return M._store


class Verdict:
    def __init__(self, allowed, tier="ask", outcome=None):
        self.allowed, self.tier = allowed, tier
        self.outcome = outcome or ("approved" if allowed else "denied")


RAN = []
ASKED = []
Q._forget_fact_runner = RAN.append


def gate_says(verdict):
    def gate(action, detail, prompt):
        ASKED.append((action, prompt))
        return verdict
    Q._forget_fact_gate = gate


def live(fid):
    row = M._store.get(int(fid))
    return row is not None and row.get("retired_at") is None


def say(text, conversation="c-forget", private=False):
    return Q.answer(text, now=time.time(), conversation=conversation, private=private)


# 1. What reaches forget_fact ------------------------------------------------
for ask in ("forget that I like jazz", "Please forget my old address",
            "forget the fact that I live in Leeds", "Atlas, forget I'm vegan",
            "can you forget that I like jazz?", "stop remembering my address"):
    it = Q.match(ask)
    check(f"match: {ask!r} is forget_fact", it is not None and it.name == "forget_fact", it)
for casual in ("forget I asked", "forget my question", "forget it", "forget my timeline",
               "forget my chats", "forget my github token", "forget everything",
               "never mind, forget I asked", "forget what you learned last week"):
    it = Q.match(casual)
    check(f"match: {casual!r} is not forget_fact", it is None or it.name != "forget_fact", it)

# 2-3. One fact, approved ----------------------------------------------------
st = fresh_store()
jazz = st.add("The owner likes jazz", source="test")
leeds = st.add("The owner lives in Leeds", source="test")
RAN.clear(); ASKED.clear()
gate_says(Verdict(True))
r = say("forget that I like jazz")
check("one fact: reply quotes it", r is not None and "The owner likes jazz" in r.reply,
      r and r.reply)
check("one fact: reply says nothing is forgotten yet",
      r is not None and "Nothing is forgotten until you approve" in r.reply, r and r.reply)
check("one fact: a card is waiting, not yet run", len(RAN) == 1 and live(jazz), RAN)
check("one fact: the reply's facts name it", r is not None and r.facts == [jazz], r and r.facts)
again = say("forget that I like jazz")
check("one fact: asking twice while waiting raises no second card",
      len(RAN) == 1 and "already waiting" in again.reply, again.reply)
out = RAN[0]()
check("approved: outcome forgotten", out == "forgotten", out)
check("approved: the card was raised under memory_manage",
      ASKED and ASKED[0][0] == "memory_manage" and "The owner likes jazz" in ASKED[0][1], ASKED)
check("approved: the fact is retired", not live(jazz))
check("approved: the other fact is untouched", live(leeds))
check("approved: retired fact is kept in history", M._store.get(jazz) is not None)
gone = say("forget that I like jazz")
check("approved: asking again finds nothing", "found no saved fact" in gone.reply, gone.reply)

# 3. Denied, timed out, changed ---------------------------------------------
for verdict, word in ((Verdict(False, outcome="denied"), "denied"),
                      (Verdict(False, outcome="timed_out"), "timed_out"),
                      (Verdict(True, tier="auto"), "refused")):
    st = fresh_store()
    fid = st.add("The owner likes jazz", source="test")
    RAN.clear(); gate_says(verdict)
    say("forget that I like jazz")
    out = RAN[0]() if RAN else None
    check(f"{word}: nothing is forgotten", out == word and live(fid), out)
st = fresh_store()
fid = st.add("The owner likes jazz", source="test")
RAN.clear(); gate_says(Verdict(True))
say("forget that I like jazz")
st.retire(fid)
st2 = st.add("The owner likes jazz a lot", source="test")
out = RAN[0]()
check("changed since the card: nothing more is forgotten", out == "changed" and live(st2), out)

# 4. Two fitting facts -------------------------------------------------------
st = fresh_store()
old = st.add("The owner's old address was 4 Elm Street", source="test")
new = st.add("The owner's address is 9 Oak Road", source="test")
RAN.clear(); gate_says(Verdict(True))
r = say("forget my address", conversation="c-two")
check("two facts: numbered choices", r is not None and len(r.choices or []) == 2, r and r.reply)
check("two facts: nothing raised yet", RAN == [] and live(old) and live(new))
pick = None
for i, c in enumerate(r.choices or [], 1):
    if "Elm" in c["label"]:
        pick = str(i)
r2 = say(pick or "1", conversation="c-two")
check("two facts: the pick raises one card", len(RAN) == 1 and "Elm" in r2.reply, r2.reply)
RAN[0]()
check("two facts: only the picked one is forgotten", not live(old) and live(new))

# 5. Nothing raised ----------------------------------------------------------
st = fresh_store()
fid = st.add("The owner likes jazz", source="test")
RAN.clear()
r = say("forget that I like opera")
check("no fit: says so and raises nothing", "found no saved fact" in r.reply and RAN == [],
      r.reply)
r = say("forget that I like jazz", conversation="c-private", private=True)
check("private chat: raises nothing", RAN == [] and live(fid), r and r.reply)
real_tier = fw.action_tier
fw.action_tier = lambda action: "auto" if action == "memory_manage" else real_tier(action)
try:
    r = say("forget that I like jazz")
    check("memory_manage not ask: refused in words, nothing raised",
          RAN == [] and live(fid) and "Nothing was forgotten" in r.reply, r.reply)
finally:
    fw.action_tier = real_tier

# 6. The model's correction line --------------------------------------------
import jarvis_agent as AG  # noqa: E402
line = AG.MEMORY_FORGET_CORRECTION
check("correction: names the chat words and the Memory screen",
      "forget that" in line and "Memory screen" in line, line)
check("correction: says Atlas, not the old name", "Atlas" in line and "Jarvis" not in line, line)

print(f"\n{'FAILED: ' + str(len(FAILED)) if FAILED else 'all passed'}")
sys.exit(1 if FAILED else 0)
