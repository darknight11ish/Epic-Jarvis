"""test_memory_quiet_gate.py - the "stay quiet" gate (the memory review of
2026-12-06, fix 2): facts the re-ranker scored as unrelated are dropped from
chat recall, and when none pass the chat gets no recalled facts at all.

    python3 backend/test_memory_quiet_gate.py

What it proves, with stand-in re-rankers (no model is downloaded here):

1. OFF by default: nothing is dropped, whatever the scores, and the status
   says it is off and why.
2. On: a fact scored below RERANK_MIN is dropped; one at or above it stays;
   none passing is NO facts. The order of the kept facts is the re-ranker's.
3. It only ever REMOVES: never a fact the plain search did not find, never
   more than k.
4. It fails soft: no re-ranker, a failing one or a slow one is the old list
   exactly - the gate acts only on scores it really has.
5. Only chat recall is gated: find_one(), timeline() and a plain search see
   every fact; a pinned ("Always keep in mind") fact still reaches the chat
   through with_profile() when the gate silences search.
6. The counters in reranker_status() say how much it held back, never words.
7. The self-test sweeps it and chooses a threshold only when it loses no
   right fact on the tune half (choose_gate).

WHAT IT DOES NOT PROVE: which threshold suits the real model on the owner's
PC. `python backend\\eval_memory.py` there sweeps it and prints the choice.
"""
import os
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("rebuilt/jarvis_memory.py", "jarvis_past.py")
sys.path.insert(0, str(HERE / "rebuilt"))
os.environ.setdefault("JARVIS_NO_EMBED", "1")
os.environ.pop("JARVIS_MEMORY_QUIET_GATE", None)
os.environ.pop("JARVIS_MEMORY_RERANK_MIN", None)

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-gate-"))
_fw = types.ModuleType("jarvis_framework")
_fw.CONFIG_DIR = _TMP
_fw.LOG_DIR = _TMP
_fw.audit_log = lambda event, data=None, **k: None
_fw.load_framework = lambda *a, **k: {}
sys.modules.setdefault("jarvis_framework", _fw)

import jarvis_memory as M  # noqa: E402
import jarvis_past as P    # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


_n = [0]


def store(*texts):
    _n[0] += 1
    st = M.MemoryStore(_TMP / f"g{_n[0]}.db", embedder=M.HashEmbedder())
    ids = [st.add(t, source="test") for t in texts]
    return st, ids


class Prefer(M.Reranker):
    """Scores a fact +3 when it holds `word`, else -3 (MS MARCO-like)."""
    name = "prefer"

    def __init__(self, word):
        self.word = word

    def score(self, query, texts):
        return [3.0 if self.word in t.lower() else -3.0 for t in texts]


class Boom(M.Reranker):
    name = "boom"

    def score(self, query, texts):
        raise RuntimeError("no")


class Slow(M.Reranker):
    name = "slow"

    def score(self, query, texts):
        time.sleep(M.RERANK_BUDGET_S + 0.5)
        return [-9.0] * len(texts)


def _reset(on=False, floor=0.0):
    M.set_reranker(None)
    M._QUIET_GATE = on
    M.RERANK_MIN = floor
    with M._rr_lock:
        M._rr.update(state="not started", model=None, why="", said=False, slow=0,
                     used=0, gate_dropped=0, gate_silenced=0)


FACTS = ["Owner plays tennis on Mondays", "Owner's tennis coach is called Rita",
         "Owner likes tennis shoes from Hull", "Owner watched tennis at Wimbledon"]


def t_off_by_default():
    check("off unless JARVIS_MEMORY_QUIET_GATE is set", M._QUIET_GATE is False)
    _reset(on=False)
    st, ids = store(*FACTS)
    M.set_reranker(Prefer("coach"))
    try:
        got = P.recall(st, "tennis", k=5)
        check("off: every fact search found still comes back",
              len(got) == len(st.search("tennis", k=5)), got)
        g = M.reranker_status()["quiet_gate"]
        check("status says off, and why, in plain words",
              g["on"] is False and "self-test" in g.get("why", ""), g)
    finally:
        _reset()


def t_on_drops_below_the_threshold():
    _reset(on=True, floor=0.0)
    st, ids = store(*FACTS)
    M.set_reranker(Prefer("coach"))
    try:
        got = P.recall(st, "tennis", k=5)
        check("on: only the fact the re-ranker scored as related is kept",
              [h["id"] for h in got] == [ids[1]], got)
        g = M.reranker_status()["quiet_gate"]
        check("status counts what it held back (3 facts)",
              g["on"] is True and g["dropped"] == 3 and g["silenced"] == 0, g)
        check("status carries no words of any fact",
              not any(isinstance(v, str) and "tennis" in v for v in g.values()), g)
    finally:
        _reset()


def t_none_pass_is_no_facts():
    _reset(on=True, floor=0.0)
    st, ids = store(*FACTS)
    M.set_reranker(Prefer("banana"))
    try:
        got = P.recall(st, "tennis", k=5)
        check("none passing: the chat gets no recalled facts at all", got == [], got)
        check("... and that question is counted as silenced",
              M.reranker_status()["quiet_gate"]["silenced"] == 1)
        plain = st.search("tennis", k=5)
        check("a plain search still sees every fact", len(plain) == 4, plain)
        check("find_one still finds a gated fact",
              st.find_one("Owner plays tennis on Mondays") is not None)
    finally:
        _reset()


def t_threshold_is_inclusive_and_only_removes():
    _reset(on=True, floor=3.0)
    st, ids = store(*FACTS)
    M.set_reranker(Prefer("tennis"))
    try:
        got = P.recall(st, "tennis", k=2)
        check("a score exactly at the threshold is kept, and k still caps it",
              len(got) == 2, got)
        allowed = {h["id"] for h in st.search("tennis", k=M.RERANK_POOL)}
        check("never a fact the search did not find",
              {h["id"] for h in got} <= allowed, got)
    finally:
        _reset()


def t_fails_soft():
    for name, rr in (("no re-ranker", None), ("a failing re-ranker", Boom()),
                     ("a slow re-ranker", Slow())):
        _reset(on=True, floor=0.0)
        st, ids = store(*FACTS)
        M.set_reranker(rr)
        try:
            got = P.recall(st, "tennis", k=5)
            check(f"{name}: the old list, nothing dropped", len(got) == 4, got)
        finally:
            _reset()
    # The slow one is still holding the re-ranker's "busy" lock for about
    # half a second; let it finish so the next test's re-rank is not skipped.
    time.sleep(1.0)


def t_quiet_gate_function():
    facts = [{"id": 1}, {"id": 2}, {"id": 3}]
    check("a fact the re-ranker never scored is kept",
          [f["id"] for f in M.quiet_gate(facts, {1: -5.0, 2: 5.0}, floor=0.0)] == [2, 3])
    check("bad input: the list as it was, never an error",
          M.quiet_gate(facts, None, floor=0.0) == facts)


def t_pinned_fact_survives_a_silenced_search():
    _reset(on=True, floor=0.0)
    st, ids = store("Owner is vegetarian", *FACTS)
    pin = getattr(M, "with_profile", None)
    check("this memory has pins and with_profile()", pin is not None and hasattr(st, "pin"))
    if pin is None or not hasattr(st, "pin"):
        return
    try:
        st.pin(ids[0])
    except Exception as exc:
        check("could pin a fact", False, repr(exc))
        return
    M.set_reranker(Prefer("banana"))
    try:
        hits = P.recall(st, "tennis", k=5)
        out = pin(st, hits, 5)
        check("search silenced, the pinned fact still reaches the chat",
              hits == [] and [h["id"] for h in out] == [ids[0]], out)
    finally:
        _reset()


def t_self_test_chooses_only_without_a_loss():
    sys.path.insert(0, str(HERE))
    import eval_memory as E
    base = {"filler": "neutral", "filler_facts": 0, "min": None,
            "tune": {"hits": 10, "dont_know_facts_total": 9},
            "test": {"hits": 10, "dont_know_facts_total": 9, "dont_know_none_pct": 0}}

    def row(t, hits, dk):
        return {"filler": "neutral", "filler_facts": 0, "min": t,
                "tune": {"hits": hits, "dont_know_facts_total": dk},
                "test": {"hits": hits, "dont_know_facts_total": dk, "dont_know_none_pct": 50}}
    c = E.choose_gate([base, row(-1.0, 10, 9), row(0.0, 10, 4), row(1.0, 9, 1)])
    check("chooses the threshold with fewest don't-know facts and no lost fact",
          c["chosen"] == 0.0 and 1.0 not in c["allowed"], c)
    c = E.choose_gate([base, row(-1.0, 10, 9), row(0.0, 9, 2)])
    check("no gain without a loss: chosen is None (keep it off)", c["chosen"] is None, c)


if __name__ == "__main__":
    import shutil
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        sys.exit(1)
