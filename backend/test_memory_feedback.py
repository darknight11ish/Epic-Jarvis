"""test_memory_feedback.py - "Use memory only when it helps": the owner's three
taps on a fact (Wrong / Not relevant here / Don't bring this up).

    python3 backend/test_memory_feedback.py

The owner's choice of 2026-12-06 (docs/DECISIONS.md, decisions.d/2026-12-06-
memory-only-when-it-helps.md). What is proved here, against a real SQLite file
in a temp folder (no model, no network):

  * wrong        retires the fact (history kept) and marks it; the reply never
                 carries the words.
  * not_relevant a later question like the one given no longer gets the fact; a
                 different question still does; only word stems are stored, not
                 the question; at most NOT_FOR_MAX are kept.
  * quiet        the fact is used only when the question shares a word with it;
                 off again with on=false.
  * a pinned fact is not affected; a reader that is not a model's prompt
                 (topics="all") still sees every fact.
  * one fact per request, nothing extra in the body, stale/unknown ids refused.
"""
from __future__ import annotations

import json
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("rebuilt/jarvis_memory.py")

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-feedback-"))
try:
    import jarvis_memory as M
except ImportError:
    sys.path.append(str(REPO / "backend" / "rebuilt"))
    import jarvis_memory as M

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def fresh(name: str):
    d = _TMP / name
    d.mkdir(parents=True, exist_ok=True)
    st = M.MemoryStore(path=d / "memory.db", embedder=M.HashEmbedder())
    M._store = st
    return st


VEG = "Owner is vegetarian"
TRAIN = "Owner takes the 8am train to work"


def ids(hits):
    return [h["id"] for h in hits]


def t_wrong_retires_and_marks():
    st = fresh("wrong")
    fid = st.add(VEG)
    out = st.feedback(fid, "wrong")
    check("wrong: ok and changed, no words in the reply",
          out["ok"] and out["changed"] and VEG not in json.dumps(out), out)
    check("the fact is no longer recalled", fid not in ids(st.search("vegetarian")))
    row = st.get(fid)
    check("the words and the history are still there (retired, not deleted)",
          row["text"] == VEG and row["valid_to"] is not None)
    check("it is marked as the owner's own 'wrong'",
          M._meta_dict(row["meta"]).get("owner_said_wrong") is True)
    again = st.feedback(fid, "wrong")
    check("a second tap on a retired fact is refused as not_current",
          again.get("reason") == "not_current" and not again["ok"], again)


def t_not_relevant_is_for_questions_like_that_one():
    st = fresh("notrel")
    fid = st.add(TRAIN)
    other = st.add("Owner works as a nurse on the train line project")
    check("before the tap the train fact answers a train question",
          fid in ids(st.search("what time is my train to work?")))
    out = st.feedback(fid, "not_relevant", question="what time is my train to work?")
    check("not_relevant: ok and changed", out["ok"] and out["changed"], out)
    check("the same question no longer gets that fact",
          fid not in ids(st.search("what time is my train to work?")))
    check("a question that shares most of its words no longer gets it either",
          fid not in ids(st.search("what time is the train to work")))
    check("a different question about the fact still gets it",
          fid in ids(st.search("which train do I take to the office?", k=8)))
    check("the other fact is untouched", other in ids(st.search("train line project")))
    meta = M._meta_dict(st.get(fid)["meta"])
    check("only word stems are kept, not the question",
          "what time" not in json.dumps(meta) and isinstance(meta.get("not_for"), list)
          and len(meta["not_for"]) == 1, meta)
    names = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima".split()
    for w in names:
        st.feedback(fid, "not_relevant", question=f"{w}wood {w}ish")
    check("at most NOT_FOR_MAX questions are kept",
          len(M._meta_dict(st.get(fid)["meta"])["not_for"]) == M.NOT_FOR_MAX)


def t_quiet_needs_a_shared_word():
    st = fresh("quiet")
    fid = st.add(VEG)
    out = st.feedback(fid, "quiet", on=True)
    check("quiet on: ok and changed", out["ok"] and out["changed"], out)
    check("a question that never says it is not offered the fact",
          fid not in ids(st.search("what should I cook tonight?")))
    check("a question that shares a word with it still gets it",
          fid in ids(st.search("am I vegetarian?")))
    again = st.feedback(fid, "quiet", on=True)
    check("on again changes nothing", again["ok"] and not again["changed"], again)
    off = st.feedback(fid, "quiet", on=False)
    check("quiet off: ok and changed", off["ok"] and off["changed"], off)
    check("the flag is gone", "quiet" not in M._meta_dict(st.get(fid)["meta"]))


def t_pins_and_protective_readers_are_not_affected():
    st = fresh("pin")
    fid = st.add(VEG)
    st.pin(fid)
    st.feedback(fid, "quiet", on=True)
    chosen = M.with_profile(st, st.search("what should I cook tonight?"), 5)
    check("a pinned fact still comes first, whatever the quiet tap",
          fid in ids(chosen) and chosen[0].get("pinned") is True)
    st2 = fresh("allreader")
    f2 = st2.add(TRAIN)
    st2.feedback(f2, "not_relevant", question="what time is my train to work?")
    check("a reader that never shows words to a model (topics='all') sees it",
          f2 in ids(st2.search("what time is my train to work?", topics="all")))
    check("a reader that does (the default) does not",
          f2 not in ids(st2.search("what time is my train to work?")))


def t_the_route_handler_is_strict():
    st = fresh("handler")
    fid = st.add(VEG)
    c1, r1 = M.handle_feedback({"id": fid, "kind": "quiet", "on": True})
    check("200 for a good quiet tap", c1 == 200 and r1["ok"] and r1["kind"] == "quiet", (c1, r1))
    for body, why in [
        ({"id": fid, "kind": "wrong", "extra": 1}, "an extra key"),
        ({"id": fid, "kind": "nope"}, "an unknown kind"),
        ({"id": "1", "kind": "wrong"}, "a string id"),
        ({"id": True, "kind": "wrong"}, "a boolean id"),
        ({"id": fid, "kind": "not_relevant"}, "not_relevant without a question"),
        ({"id": fid, "kind": "not_relevant", "question": " "}, "a blank question"),
        ({"id": fid, "kind": "quiet", "on": "yes"}, "a non-boolean on"),
        ([fid], "a list"),
    ]:
        code, out = M.handle_feedback(body)
        check(f"400 for {why}", code == 400 and not out["ok"], (code, out))
    c404, r404 = M.handle_feedback({"id": 987654, "kind": "wrong"})
    check("404 for an unknown fact", c404 == 404 and r404["reason"] == "no_such_fact", (c404, r404))
    st.retire(fid)
    c409, r409 = M.handle_feedback({"id": fid, "kind": "quiet", "on": False})
    check("409 for a fact no longer in use", c409 == 409 and r409["reason"] == "not_current",
          (c409, r409))


def t_erase_drops_the_feedback_marks():
    st = fresh("erase")
    fid = st.add(TRAIN)
    st.feedback(fid, "not_relevant", question="what time is my train to work?")
    st.feedback(fid, "quiet", on=True)
    st.erase(fid)
    meta = M._meta_dict(st.get(fid)["meta"])
    check("erasing the words leaves no stems and no flag behind",
          "not_for" not in meta and "quiet" not in meta, meta)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                print(f"FAIL {name} raised")
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)
