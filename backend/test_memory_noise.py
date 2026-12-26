"""Two refinements taken from projects that hit the problem first.

    python3 test_memory_noise.py

No pytest, no network, no model. Real sqlite stores in a temp dir.

1. A DISCARDED PROPOSAL MUST STAY DISCARDED. propose() deduped against
   state='pending' only. The learner re-reads the whole conversation on each
   pass, and the transcript grows every turn, so the "nothing new was said"
   guard does not stop it: the model proposes the same fact from the same
   sentence again and it is back within the minute. A review queue that
   re-asks what you just declined trains you to stop reading it. Open WebUI
   #18603 is users asking to switch memory off entirely for adjacent reasons.

2. RECALLED FACTS CARRY THEIR DATE. Khoj injects memories as
   `- [{friendly_dt}]: {raw}`. Undated, a fact is asserted flatly - the model
   cannot know "Mario lives in Lisbon" was true eighteen months ago. Worth
   more here than to Khoj, because this store retires rather than deletes.
"""
import ast, sys, tempfile, time, traceback, types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# BACKEND is where the modules under test actually live - this folder
# in the dev container, $JARVIS_BACKEND on a real install. REPO is this
# repository. They used to be the same path and are not on the machine
# that runs Atlas.
from _where import BACKEND, REPO, explain, require_rebuilt
import _base  # noqa: E402

#: WHICH copy of the files this suite reads. The owner's install when
#: `JARVIS_BACKEND` names one, `backend/` when the file is here, and
#: otherwise the PUBLISHED BASE (`jarvis-backend/`, the state the whole
#: patch stack left at its last re-take) - so the required backend job runs
#: these checks for real instead of skipping the suite. backend/_base.py
#: holds the rule; the line printed below says which folder answered.
BASE = _base.folder("jarvis_extract.py", "jarvis_hud.py")
if BASE is not None:
    BACKEND = BASE
    _base.put_on_path(BASE)
    _base.say(BACKEND, "jarvis_extract.py")


def missing(*names):
    """`_where.missing`, asked of the folder this run really reads."""
    return _base.missing(BACKEND, *names)

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-noise-"))
fw = types.ModuleType("jarvis_framework")
fw.CONFIG_DIR = _TMP
fw.LOG_DIR = _TMP
fw.load_framework = lambda: {}
fw.audit_log = lambda *a, **k: None
sys.modules.setdefault("jarvis_framework", fw)

# jarvis_memory is one of the ten modules this repository ships WHOLE
# (`backend/rebuilt/`), and _where.py is what puts them on sys.path. Without
# that line this import died as `ModuleNotFoundError: No module named
# 'jarvis_memory'` before one check could run - which is what the guard below
# says in one line.
require_rebuilt("jarvis_memory")
import jarvis_memory as M

# TWO different owner files, and every check here needs one of them:
#
#   jarvis_extract.py  the first three checks drive X.propose()/X.decide()
#   jarvis_hud.py      the fourth reads the installed module's source
#
# Both are patched IN PLACE rather than copied (scripts/apply-patches.ps1), so
# a clone holds neither and run_suites.py skips this whole suite by name for
# that reason. Run directly in a clone there is nothing here that can be tested:
# it used to be `ModuleNotFoundError: No module named 'jarvis_extract'` for the
# first three, and a FAIL ("the helper exists: no <path>") for the fourth -
# neither of which says what is actually wrong. One skip, with the reason.
_ABSENT = missing("jarvis_extract.py", "jarvis_hud.py")
if _ABSENT:
    print(f"skip  every check here needs {', '.join(_ABSENT)}, which this "
          f"backend does not have - only the owner's PC has them, because the "
          f"patcher edits each in place rather than copying it. {explain()}")
    print("\n0 passed, 1 skipped, 0 failed")
    sys.exit(0)
import jarvis_extract as X

HUD = BACKEND / "jarvis_hud.py"
FAILED, PASSED = [], []
SKIPPED = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    """A check this run cannot make, printed as `skip` and counted on its own -
    never as a pass. `run_suites.py` counts these lines, and the summary below
    prints the number, so a skip can never be read as a check that ran."""
    SKIPPED.append(why)
    print(f"skip  {why}")


def fresh():
    d = Path(tempfile.mkdtemp(prefix="jarvis-noise-db-"))
    s = M.MemoryStore(path=d / "memory.db")
    M._store = s
    return s


def propose(texts):
    """Run one extraction pass with the model stubbed to return `texts`."""
    import json as _j
    # The keyword is `llm`, not `ask`. propose() takes the model call as an
    # argument precisely so a test can replace it - no Ollama, no network.
    return X.propose(
        [{"role": "user", "content": " ".join(texts)}],
        llm=lambda _prompt: _j.dumps(
            {"facts": [{"text": t, "confidence": 0.9} for t in texts]}),
    )


def t_a_discarded_proposal_does_not_come_back():
    fresh()
    n = propose(["Mario drives a 1998 Volvo"])
    pend = X.pending()
    check("the first pass proposes it", len(pend) == 1, f"proposed {n}, pending {pend}")
    if not pend:
        return

    X.decide(pend[0]["id"], False)          # the owner says no
    check("discarding empties the queue", X.pending() == [])

    # The same sentence comes round again, which is what actually happens:
    # the learner re-reads the whole transcript on the next pass.
    propose(["Mario drives a 1998 Volvo"])
    back = X.pending()
    check("and it does NOT come back", back == [],
          f"re-proposed: {[p['text'] for p in back]}")


def t_a_different_fact_still_gets_through():
    """CONTROL. Suppressing everything would pass the test above."""
    fresh()
    propose(["Mario drives a 1998 Volvo"])
    pend = X.pending()
    if not pend:
        check("a different fact still gets through", False, "nothing proposed")
        return
    X.decide(pend[0]["id"], False)
    propose(["Mario is allergic to penicillin"])
    got = [p["text"] for p in X.pending()]
    check("a different fact still gets through",
          any("penicillin" in t for t in got), f"pending {got}")


def t_an_accepted_fact_is_not_suppressed_forever():
    """`accepted` is deliberately NOT in the dedupe.

    An accepted proposal became a fact, and propose() already checks the
    current facts. Adding 'accepted' would wrongly suppress a re-propose after
    the owner retires that fact and genuinely wants it back.
    """
    s = fresh()
    propose(["Mario's main editor is Vim"])
    pend = X.pending()
    if not pend:
        check("an accepted fact can be re-proposed after it is retired", False,
              "nothing proposed")
        return
    X.decide(pend[0]["id"], True)           # accepted -> becomes a fact
    live = [f["text"] for f in s.current_facts()]
    check("accepting stores the fact", any("Vim" in t for t in live), f"{live}")

    # Now retire it, as the owner would from the Memory pane, and say it again.
    for f in s.current_facts():
        if "Vim" in f["text"]:
            s.retire(f["id"])
    propose(["Mario's main editor is Vim"])
    got = [p["text"] for p in X.pending()]
    check("an accepted fact can be re-proposed after it is retired",
          any("Vim" in t for t in got),
          f"pending {got} - 'accepted' must not be in the dedupe")


def t_recalled_facts_carry_a_date():
    if not HUD.is_file():
        # Reached when the backend has jarvis_extract.py but not jarvis_hud.py
        # (JARVIS_BACKEND set to a folder holding one and not the other). It
        # used to be a FAILURE - "the helper exists: no <path>" - which reads as
        # a broken patch rather than as one file this machine was never given.
        skip(f"reading the installed module's source needs jarvis_hud.py, which "
             f"is not in {BACKEND}. {explain()}")
        return
    src = HUD.read_text(encoding="utf-8")
    tree = ast.parse(src)
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}

    # `"def _dated_fact(" in src` was a question about spelling. This is the
    # function itself, and the object it defines is what the checks below run.
    check("the helper exists", "_dated_fact" in funcs)
    if "_dated_fact" not in funcs:
        return

    # The prompt must still STAMP each recalled fact. Asking the source text
    # for one of two exact spellings of the line was a question about how the
    # line happens to be written; this asks the tree for the comprehension
    # that calls _dated_fact() over chosen_facts, whatever the line looks like
    # around it (`_al_line(...)` wraps it since memory-profile.patch).
    stamps = [n for n in ast.walk(tree)
              if isinstance(n, (ast.ListComp, ast.GeneratorExp, ast.SetComp))
              and any(isinstance(g.iter, ast.Name) and g.iter.id == "chosen_facts"
                      for g in n.generators)
              and any(isinstance(c, ast.Call)
                      and getattr(c.func, "id", None) == "_dated_fact"
                      for c in ast.walk(n.elt))]
    check("and the prompt uses it", bool(stamps),
          "the recalled-facts block no longer stamps each fact with its date")

    # `created` must survive the search path that builds chosen_facts. Every
    # dict in the module that claims a "created" key, whatever the spacing.
    created = [n for n in ast.walk(tree) if isinstance(n, ast.Dict) and any(
        isinstance(k, ast.Constant) and k.value == "created"
        and isinstance(v, ast.Call) and getattr(v.func, "attr", None) == "get"
        and any(isinstance(a, ast.Constant) and a.value == "created" for a in v.args)
        for k, v in zip(n.keys, n.values))]
    check("and `created` is carried through the search path", bool(created),
          "chosen_facts used to drop every column but text and id")

    # The sentence itself is the product's own wording, so there is nothing
    # structural to check - it is the data, and it is checked as data.
    check("and the block says what the date MEANS",
          "when Jarvis was told" in src,  # atlas-rename: keep (jarvis_hud.py patch text)
          "an unexplained date invites the model to read it as when it became true")

    # Execute the helper rather than only reading it. Lifted by node, not by
    # `src.index("def _dated_fact(") : src.index("def _models_view()")` - the
    # window form silently swept up (or missed) whatever sat between them.
    ns = {"time": time}
    exec(compile(ast.Module(body=[funcs["_dated_fact"]], type_ignores=[]),
                 "<dated_fact>", "exec"), ns)
    dated = ns["_dated_fact"]

    when = time.time() - 400 * 86400
    stamp = time.strftime("%Y-%m-%d", time.localtime(when))
    check("a dated fact is stamped",
          dated({"text": "Mario lives in Lisbon", "created": when})
          == f"- [{stamp}] Mario lives in Lisbon")
    check("it falls back to valid_from",
          dated({"text": "x", "valid_from": when}) == f"- [{stamp}] x")
    for bad in ({"text": "x"}, {"text": "x", "created": None},
                {"text": "x", "created": "yesterday"},
                {"text": "x", "created": 0}, {"text": "x", "created": -5}):
        check(f"no date is better than a wrong one ({bad!r:38.38})",
              dated(bad) == "- x", f"got {dated(bad)!r}")


def main():
    for fn in (t_a_discarded_proposal_does_not_come_back,
               t_a_different_fact_still_gets_through,
               t_an_accepted_fact_is_not_suppressed_forever,
               t_recalled_facts_carry_a_date):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
