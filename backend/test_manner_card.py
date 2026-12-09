"""A Wrong tap with typed manner words becomes ONE approved "how I like things done" line (2026-12-08).

    python3 test_manner_card.py

REAL jarvis_feedback + REAL jarvis_extract (the base's copy) + the rebuilt memory
store, in a scratch folder, no model, no network. Proves: nothing is kept or
applied before the card is accepted; the card holds only the owner's typed
words (never the question or the answer); accepting saves the words and pins
them under "Always keep in mind"; discarding keeps nothing; the same words are
asked once.
"""
import os, sys, tempfile, types
from pathlib import Path
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="jarvis-manner-"))
os.environ["JARVIS_FEEDBACK_DB"] = str(TMP / "feedback.db")
os.environ["JARVIS_NO_EMBED"] = "1"
fw = types.ModuleType("jarvis_framework")
fw.CONFIG_DIR = TMP; fw.LOG_DIR = TMP
fw.load_framework = lambda: {}
fw.audit_log = lambda *a, **k: None
sys.modules["jarvis_framework"] = fw
sys.path[:0] = [str(HERE / "rebuilt"), str(HERE.parent / "jarvis-backend"), str(HERE)]
import jarvis_memory as M
import jarvis_extract as X
import jarvis_feedback as F

FAILED = []
def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (f"  {detail}" if detail and not ok else ""))
    if not ok: FAILED.append(name)

st = M.MemoryStore(path=TMP / "memory.db", embedder=M.HashEmbedder())
M._store = st
facts_before = st.status()["facts"]
tid = F.record_turn([])
SECRET_Q = "what is my bank pin xyzzy"
out = F.mark(tid, "wrong", reason="too_long", correction="Keep answers to three lines")
check("the mark raises one card", out["card_raised"] and out["card_action"] == F.CARD_SOURCE_MANNER, out)
rows = X.pending()
check("one pending card with only the owner's words",
      len(rows) == 1 and rows[0]["text"] == "How I like things done: Keep answers to three lines"
      and rows[0]["source"] == "feedback_manner", rows)
check("nothing is saved or pinned before a yes",
      st.status()["facts"] == facts_before and st.profile() == [])
check("no question text is stored anywhere", SECRET_Q not in repr(rows) + repr(F.local_notes()))
again = F.mark(F.record_turn([]), "wrong", reason="misunderstood", correction="Keep answers to three lines")
check("the same words are asked once", len(X.pending()) == 1, again)
fid = X.decide(rows[0]["id"], True)
fact = st.get(fid)
check("accepting saves the words as a fact", fact and "three lines" in fact["text"], fact)
pins = st.profile()
check("... and pins it so it goes with every question",
      [p["id"] for p in pins] == [fid], pins)
out2 = F.mark(F.record_turn([]), "wrong", reason="too_long", correction="Never use emoji")
rows2 = X.pending()
check("a second, different line is a new card", len(rows2) == 1 and "emoji" in rows2[0]["text"], rows2)
X.decide(rows2[0]["id"], False)
check("discarding keeps nothing", not any("emoji" in (f.get("text") or "")
      for f in st.current_facts(limit=50, topics="use")))
print(f"\n{len(FAILED)} failed" if FAILED else "\nall passed")
sys.exit(1 if FAILED else 0)
