"""test_model_lab_chat.py: the model lab's four chat doors (ruling Q4).

    py -3 backend/test_model_lab_chat.py

THE OWNER'S RULING (2026-11-28 20:20 PT, Q4): "Add a thin chat lane in
`jarvis_quick.py` (`model_lab_search`, `model_lab_fit`, `model_lab_download`,
`model_lab_bench`) delegating directly to `jarvis_model_lab.py` and reusing the
existing `browse_model_catalog` and `download_model` cards (zero new gate rows).
Include the exact file size and an honest background-download / resume note ...
so multi-hour pulls never look hung."

WHAT THIS SUITE PROVES, with every network, hardware, store and install seam
replaced (nothing here opens a socket, starts a server, pulls a model or writes
a file):

  * the owner's sentences route to the four doors, AND the sentences that
    already had owners keep them: "how fast is qwen3.5:9b" is still the
    existing `model_speed`, "what model should this pc run" is still the
    hardware recommender, "run a benchmark" is still `bench_run` - this lane
    is installed last, so it cannot steal a sentence;
  * search reads the public catalogue and says it is a read: the answer names
    the ref, the quant and the listing's size, and never claims a download;
  * a catalogue that does not answer is relayed in its own words, with "nothing
    was downloaded";
  * fit measures a NAMED repository from its own listing against this PC's
    measured cards, and a bare "30b" is an ESTIMATE that says it is one;
  * download raises the EXISTING `download_model` card through
    `jarvis_model_lab.download` (the `jarvis_models.install` route), says the
    exact size from the listing, and says the pull runs in the background and
    that an interrupted pull resumes - and nothing is claimed when the pull is
    still waiting on the card;
  * download asks WHICH repository when a loose name matches more than one,
    and raises nothing then;
  * a listing with no size refuses before any card;
  * bench NEVER runs a benchmark from a chat turn - it reports a stored
    measurement and names the two existing doors that really start a run;
  * a backend without the lab says so in plain words;
  * the three reads are in READ_ONLY_INTENTS and the download is not.
"""
import sys
import tempfile
import time
import traceback
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-lab-chat-"))
import os  # noqa: E402

os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_SCHEDULE_DB"] = str(_TMP / "schedule.db")
_HOME = _TMP / "home"
_HOME.mkdir(parents=True, exist_ok=True)
os.environ["OPENJARVIS_HOME"] = str(_HOME)
os.environ["JARVIS_HOME"] = str(_HOME)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import jarvis_model_lab as L  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []
GIB = 1 << 30


def check(name: str, ok: bool, detail=None) -> None:
    if ok:
        PASSED.append(name)
        print("ok    " + name)
    else:
        FAILED.append(name)
        print("FAIL  " + name + (" | " + repr(detail) if detail is not None else ""))


class patched:
    """Replace module attributes for one block, then put every one back."""

    def __init__(self, obj, **attrs):
        self.obj, self.attrs, self.saved = obj, attrs, {}

    def __enter__(self):
        for key, value in self.attrs.items():
            self.saved[key] = getattr(self.obj, key)
            setattr(self.obj, key, value)
        return self

    def __exit__(self, *exc):
        for key, value in self.saved.items():
            setattr(self.obj, key, value)
        return False


def _row(ref="Qwen/Qwen3-8B-GGUF", quant="Q4_K_M", size=None,
         fit_why="fits: the file is 21.00 GiB and the RTX 2060 (12.0 GB) has "
                 "10.20 GiB usable", missing=False):
    size = size if size is not None else int(21.0 * GIB)
    return {"ref": ref, "quant": quant, "file_bytes": size,
            "file_gib": L.gib(size), "download_ref": "hf.co/%s:%s" % (ref, quant),
            "quants": [{"label": quant, "bytes": size, "files": ["model.gguf"],
                        "missing_size": bool(missing)}],
            "fit": {"ok": True, "fit": "fits", "why": fit_why}}


def _found(rows, why="", ok=True, skipped=None):
    return {"ok": ok, "query": "stub", "candidates": list(rows),
            "skipped": list(skipped or []), "why": why}


def _run(name, fields=None):
    """Match one sentence and run the answer through the real dispatch."""
    intent = Q.match(name)
    check("routes: %r" % name, getattr(intent, "name", None) is not None, intent)
    return Q.run(intent, None, time.time())


# ---------------------------------------------------------------------------
#   Routing: the four doors, and the owners that keep their sentences
# ---------------------------------------------------------------------------

def t_the_four_doors_route_and_existing_owners_keep_theirs():
    for said, want in (
            ("find me a model for coding", "model_lab_search"),
            ("can you find me a model for creative writing", "model_lab_search"),
            ("search hugging face for qwen3", "model_lab_search"),
            ("what models are there for roleplay", "model_lab_search"),
            # THE OWNER'S NATURAL SEARCH SHAPES, measured live on 2026-11-29:
            # "find me a model on hugging face for qwen3 8b" reached the model
            # (7.63 s, "I don't have direct access to browse Hugging Face...").
            ("find me a model on hugging face for qwen3 8b", "model_lab_search"),
            ("find a model at hugging face for qwen3", "model_lab_search"),
            ("look for a gguf for qwen3 8b", "model_lab_search"),
            ("find me a model for coding on hugging face", "model_lab_search"),
            ("find me a model on hugging face", "model_lab_search"),
            ("does Qwen/Qwen3-8B-GGUF fit on my pc", "model_lab_fit"),
            ("would a 30b model fit on my pc", "model_lab_fit"),
            ("which models fit my gpu", "model_lab_fit"),
            ("download Qwen/Qwen3-8B-GGUF", "model_lab_download"),
            ("download Qwen/Qwen3-8B-GGUF q4_k_m", "model_lab_download"),
            ("download qwen3 8b", "model_lab_download"),
            ("download a model", "model_lab_download"),
            ("benchmark qwen3.5:9b at 16k", "model_lab_bench"),
            ("compare qwen3.5:9b with what I run now", "model_lab_bench"),
    ):
        intent = Q.match(said)
        check("%r is %s" % (said, want),
              getattr(intent, "name", None) == want, intent)
    # THE FOUR MEASURED PASS NEIGHBOURS keep the doors they had on the live PC
    # (2026-11-29): this change is additive and may not move any of them.
    for said, want in (
            ("does Qwen/Qwen3-8B-GGUF fit on my pc", "model_lab_fit"),
            ("benchmark qwen3.5:9b at 16k", "model_lab_bench"),
            ("download Qwen/Qwen3-8B-GGUF quant Q4_K_M", "model_lab_download"),
            ("compare qwen3.5:9b with what I run now", "model_lab_bench"),
    ):
        intent = Q.match(said)
        check("measured PASS neighbour %r still is %s" % (said, want),
              getattr(intent, "name", None) == want, intent)
    # Existing owners keep their sentences: this lane runs LAST.
    for said, want in (
            ("how fast is qwen3.5:9b", "model_speed"),
            ("what model should this pc run", "model_recommender"),
            ("run a speed test", "bench_run"),
            ("run a benchmark", "bench_suites"),
            ("run the full benchmark", "bench_suites"),
    ):
        intent = Q.match(said)
        check("%r keeps %s" % (said, want),
              getattr(intent, "name", None) == want, intent)
    check("an ordinary sentence is not claimed",
          Q.match("tell me about my notes") is None,
          Q.match("tell me about my notes"))
    intent = Q.match("benchmark qwen3.5:9b at 16k")
    check("the context is read from the sentence",
          intent is not None and intent.f.get("context") == 16384, intent)


def t_the_owner_natural_search_sentence_reaches_the_catalogue_read_only():
    seen = []

    def fake_candidates(query, *, limit=L.DEFAULT_LIMIT, detail=L.DEFAULT_DETAIL,
                        context=16384, cards=None, fetch=None, gate=None,
                        timeout=20.0):
        seen.append({"query": query, "fetch": fetch, "gate": gate})
        return _found([_row()])

    with patched(L, candidates=fake_candidates):
        out = _run("find me a model on hugging face for qwen3 8b")
    reply = getattr(out, "reply", "") or ""
    check("the natural sentence asked the catalogue for the owner's words",
          seen and seen[0]["query"] == "qwen3 8b", seen)
    check("... with the lab's own gate (no fetch/gate of its own)",
          seen and seen[0]["fetch"] is None and seen[0]["gate"] is None, seen)
    check("... the answer names the repository and the listing's size",
          "Qwen/Qwen3-8B-GGUF" in reply and "GiB" in reply, reply)
    check("... says it was a read", "nothing was downloaded" in reply, reply)
    check("... and raises no card", not getattr(out, "made", []), out)
    # A catalogue question with no words yet is CLAIMED and asks for them; it
    # must not fall through to the model.
    with patched(L, candidates=fake_candidates):
        before = len(seen)
        out = _run("find me a model on hugging face")
    reply = getattr(out, "reply", "") or ""
    check("a wordless catalogue question asks which words",
          "Which words should I look for" in reply, reply)
    check("... and did not call the catalogue", len(seen) == before, seen)


# ---------------------------------------------------------------------------
#   Search
# ---------------------------------------------------------------------------

def t_search_reads_the_catalogue_and_raises_nothing():
    seen = []

    def fake_candidates(query, *, limit=L.DEFAULT_LIMIT, detail=L.DEFAULT_DETAIL,
                        context=16384, cards=None, fetch=None, gate=None,
                        timeout=20.0):
        seen.append({"query": query, "context": context, "detail": detail,
                     "fetch": fetch, "gate": gate})
        return _found([_row()])

    with patched(L, candidates=fake_candidates):
        out = _run("find me a model for coding")
    reply = getattr(out, "reply", "") or ""
    check("search asked the catalogue with the owner's words",
          seen and seen[0]["query"] == "coding", seen)
    check("search passed no fetch and no gate of its own",
          seen and seen[0]["fetch"] is None and seen[0]["gate"] is None, seen)
    check("... and the lab's own default detail (3)", seen and seen[0]["detail"] == 3, seen)
    check("the answer names the repository", "Qwen/Qwen3-8B-GGUF" in reply, reply)
    check("... the quant label", "Q4_K_M" in reply, reply)
    check("... the listing's size", "21.00 GiB" in reply and "GB" in reply, reply)
    check("... and the real fit sentence", "RTX 2060" in reply, reply)
    check("the answer says it was a read", "nothing was downloaded" in reply, reply)
    check("... and raises nothing (no card field)", not getattr(out, "made", []), out)


def t_search_refuses_honestly_when_the_catalogue_does_not_answer():
    with patched(L, candidates=lambda *a, **k: _found(
            [], why="the public catalogue did not answer (TimeoutError)", ok=False)):
        out = _run("find me a model for coding")
    reply = getattr(out, "reply", "") or ""
    check("an unanswered catalogue is relayed in its own words",
          "did not answer" in reply, reply)
    check("... and nothing is claimed as downloaded",
          "nothing was downloaded" in reply.lower(), reply)
    check("... and it is not a refusal of the feature", "can't" not in reply.lower(),
          reply)
    with patched(L, candidates=lambda *a, **k: _found([])):
        out = _run("find me a model for coding")
    check("an empty catalogue answer is reported plainly",
          "nothing it returned" in (out.reply or "") or
          "nothing to name" in (out.reply or ""), getattr(out, "reply", ""))


# ---------------------------------------------------------------------------
#   Fit
# ---------------------------------------------------------------------------

def t_fit_reads_the_repos_own_listing_and_this_pcs_cards():
    seen = []
    cards = [{"name": "RTX 2060", "vram_gb": 12.0},
             {"name": "RTX 2080 SUPER", "vram_gb": 8.0}]

    def fake_candidates(query, *, limit=L.DEFAULT_LIMIT, detail=L.DEFAULT_DETAIL,
                        context=16384, cards=None, fetch=None, gate=None,
                        timeout=20.0):
        seen.append({"query": query, "detail": detail})
        return _found([_row()])

    with patched(L, candidates=fake_candidates, cards_here=lambda **k: cards):
        out = _run("does Qwen/Qwen3-8B-GGUF fit on my pc")
    reply = getattr(out, "reply", "") or ""
    check("fit opened ONE listing for the named repository",
          seen and seen[0]["detail"] == 1 and
          seen[0]["query"].lower() == "qwen/qwen3-8b-gguf", seen)
    check("fit names this PC's measured cards",
          "RTX 2060 (12.0 GB)" in reply and "RTX 2080 SUPER" in reply, reply)
    check("... the listing's own fit sentence", "10.20 GiB usable" in reply, reply)
    check("... and claims no download and raises no card",
          "download" not in reply.lower() and not getattr(out, "made", []),
          reply)


def t_fit_estimates_a_bare_size_and_says_it_is_an_estimate():
    cards = [{"name": "RTX 2060", "vram_gb": 12.0}]
    with patched(L, cards_here=lambda **k: cards):
        out = _run("would a 30b model fit on my pc")
    reply = (getattr(out, "reply", "") or "").lower()
    check("a bare size is called an estimate, not a listing",
          "estimate" in reply and "not a listing" in reply, reply)
    check("... and it says how the estimate was made",
          "4.5 bits" in reply, reply)
    check("... and it does not fit one 12 GB card", "does not fit" in reply, reply)


def t_fit_cards_only_lists_the_measured_cards():
    cards = [{"name": "RTX 2060", "vram_gb": 12.0},
             {"name": "RTX 2080 SUPER", "vram_gb": 8.0}]
    with patched(L, cards_here=lambda **k: cards):
        out = _run("which models fit my gpu")
    reply = getattr(out, "reply", "") or ""
    check("the cards-only answer names both measured cards",
          "RTX 2060 (12.0 GB)" in reply and "RTX 2080 SUPER (8.0 GB)" in reply, reply)
    check("... gives a 4-bit parameter ceiling per card, labelled a rule of thumb",
          "4-bit model of about" in reply and "rule-of-thumb" in reply, reply)
    with patched(L, cards_here=lambda **k: []):
        out = _run("which models fit my gpu")
    check("no measured card is said plainly, never guessed",
          "no graphics card could be measured" in (out.reply or "").lower(),
          getattr(out, "reply", ""))


# ---------------------------------------------------------------------------
#   Download - the EXISTING card, started in a thread like the HUD route
# ---------------------------------------------------------------------------

def t_download_raises_the_existing_card_and_starts_the_pull_in_a_thread():
    called = []

    def fake_download(row, *, install=None, quant=""):
        called.append({"ref": row.get("ref"), "quant": quant,
                       "install": install, "thread": __import__("threading")
                       .current_thread().name})
        return {"ok": True, "ref": "hf.co/%s:%s" % (row["ref"], quant),
                "state": "download card raised; the pull starts after your yes"}

    with patched(L, candidates=lambda *a, **k: _found([_row()]),
                 download=fake_download):
        out = _run("download Qwen/Qwen3-8B-GGUF")
    reply = getattr(out, "reply", "") or ""
    check("download called the lab's download() exactly once",
          len(called) == 1, called)
    check("... with the repository the owner named and its quant label",
          called and called[0]["ref"] == "Qwen/Qwen3-8B-GGUF" and
          called[0]["quant"] == "Q4_K_M", called)
    check("... with NO install seam of its own (the existing handler)",
          called and called[0]["install"] is None, called)
    check("... on a background thread, not the chat thread",
          called and "model-lab-download" in called[0]["thread"], called)
    check("the answer names the listing's exact size",
          "21.00 GiB" in reply and "about 22.5 GB" in reply, reply)
    check("... says ONE download card asks first",
          "ONE download card" in reply, reply)
    check("... says nothing is downloaded before approval",
          "nothing is downloaded before" in reply.lower(), reply)
    check("... says the pull runs in the background",
          "background" in reply.lower(), reply)
    check("... and that an interrupted pull resumes",
          "resumes" in reply.lower(), reply)
    check("... and it reports the route's own state",
          "download card raised" in reply, reply)


def t_download_asks_which_repository_when_more_than_one_matches():
    called = []
    rows = [_row(ref="Qwen/Qwen3-8B-GGUF"),
            _row(ref="Qwen/Qwen3-4B-GGUF", quant="Q4_K_M")]
    with patched(L, candidates=lambda *a, **k: _found(rows),
                 download=lambda *a, **k: called.append(1) or {"ok": True}):
        out = _run("download qwen3 8b")
    reply = getattr(out, "reply", "") or ""
    check("an ambiguous name raises NO card", not called, called)
    check("... and the answer says it has not raised one",
          "not raised a card" in reply.lower(), reply)
    check("... and lists both repositories",
          "Qwen/Qwen3-8B-GGUF" in reply and "Qwen/Qwen3-4B-GGUF" in reply, reply)


def t_download_refuses_a_missing_size_and_raises_nothing():
    called = []
    row = _row(missing=True)
    row["quants"][0]["bytes"] = None
    with patched(L, candidates=lambda *a, **k: _found([row]),
                 download=lambda *a, **k: called.append(1) or {"ok": True}):
        out = _run("download Qwen/Qwen3-8B-GGUF")
    reply = getattr(out, "reply", "") or ""
    check("a listing with no size raises no card", not called, called)
    check("... and the answer says so", "no size" in reply, reply)


def t_download_answers_while_the_pull_is_still_running():
    """The measured shape: install() blocks for the whole pull, so ANSWER FIRST."""
    import threading
    release = threading.Event()

    def slow_download(*a, **k):
        release.wait(2.0)          # pretend to wait for the card / pull
        return {"ok": False, "state": "not downloaded: refused"}

    with patched(L, candidates=lambda *a, **k: _found([_row()]),
                 download=slow_download,
                 ), patched(Q, _MODEL_LAB_CARD_WAIT_SECONDS=0.05):
        out = _run("download Qwen/Qwen3-8B-GGUF")
    reply = getattr(out, "reply", "") or ""
    check("a pull still running does not hold the chat turn",
          "ONE download card" in reply and "background" in reply.lower(), reply)
    check("... and it does not claim the download happened",
          "downloaded and" not in reply.lower(), reply)
    release.set()


def t_download_says_already_installed_without_claiming_a_card():
    def fake(row, *, install=None, quant=""):
        return {"ok": True, "already_installed": True,
                "state": "already on this machine; nothing was downloaded again"}

    with patched(L, candidates=lambda *a, **k: _found([_row()]), download=fake):
        out = _run("download Qwen/Qwen3-8B-GGUF")
    reply = getattr(out, "reply", "") or ""
    check("an already-installed model is said plainly",
          "already on this machine" in reply, reply)
    check("... and no card is claimed",
          "no card was raised" in reply.lower() and
          "ONE download card" not in reply, reply)


def t_download_a_preflight_refusal_never_claims_a_card():
    def fake(row, *, install=None, quant=""):
        return {"ok": False, "preflight": {"fits": False},
                "reason": "needs about 40.0 GB of VRAM against a 26.0 GB budget, "
                          "so it would spill into system RAM and run slower"}

    with patched(L, candidates=lambda *a, **k: _found([_row()]), download=fake):
        out = _run("download Qwen/Qwen3-8B-GGUF")
    reply = getattr(out, "reply", "") or ""
    check("a preflight refusal says it happened before any card was raised",
          "before any card was raised" in reply, reply)
    check("... and quotes the handler's own reason",
          "26.0 GB budget" in reply, reply)
    check("... and never claims a card was not approved",
          "not approved" not in reply.lower(), reply)


# ---------------------------------------------------------------------------
#   Bench - stored measurements only; a run is NOT read-only
# ---------------------------------------------------------------------------

def t_bench_reports_only_stored_measurements_and_never_runs_the_bench():
    def must_not_run(*a, **k):
        raise AssertionError("model_lab_bench must not start a real benchmark")

    base = {"ok": True, "model": "qwen3.5:9b", "title": "Everyday",
            "preset": "everyday", "lane": "everyday"}
    with patched(L, bench=must_not_run, baseline=lambda **k: base,
                 stored_speed=lambda *a, **k: None,
                 compare_stored=lambda *a, **k: {"why": ""}):
        out = _run("benchmark Qwen/Qwen3-8B-GGUF at 16k")
    reply = getattr(out, "reply", "") or ""
    check("bench never called bench()", True)
    check("bench says there is no stored measurement",
          "no stored speed measurement" in reply.lower(), reply)
    check("... names the model the owner runs now",
          "qwen3.5:9b" in reply and "everyday" in reply.lower(), reply)
    check("... says why it did not run one (unloads the resident model)",
          "unloads the resident model" in reply, reply)
    check("... and names the existing doors that do run one",
          "\"run a speed test\"" in reply and "\"run a benchmark\"" in reply,
          reply)
    check("... and claims no new number", "did not start one" in reply, reply)


def t_bench_compares_two_stored_measurements():
    base = {"ok": True, "model": "qwen3.5:9b", "title": "Everyday",
            "preset": "everyday", "lane": "everyday"}
    stored = {"decode_tps": 42.5, "ctx": 16384, "at": 1764300000}
    cmp = {"ok": True, "why": ("Everyday measured 42.5 tokens a second; the "
                               "newest stored speed suite for qwen3.5:9b "
                               "measured 30.0, so this is +41.7%")}
    with patched(L, bench=lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("no run")), baseline=lambda **k: base,
            stored_speed=lambda *a, **k: stored,
            compare_stored=lambda *, base=None, bench_mod=None: cmp):
        out = _run("compare Qwen/Qwen3-8B-GGUF with what I run now")
    reply = getattr(out, "reply", "") or ""
    check("a stored measurement is quoted as a measurement",
          "42.5 tokens a second" in reply, reply)
    check("... and the comparison says where both numbers came from",
          "already stored" in reply.lower(), reply)
    check("... and it still says no run was started",
          "did not start one" in reply, reply)


# ---------------------------------------------------------------------------
#   Missing module, read-only marks, end-to-end
# ---------------------------------------------------------------------------

def t_the_lab_absent_says_so_plainly():
    saved = sys.modules.get("jarvis_model_lab", "absent")
    sys.modules["jarvis_model_lab"] = None
    try:
        for said in ("find me a model for coding",
                     "download Qwen/Qwen3-8B-GGUF"):
            out = _run(said)
            reply = (getattr(out, "reply", "") or "").lower()
            check("with the lab absent, %r answers honestly" % said,
                  "model lab is not on this backend" in reply, reply)
    finally:
        if saved == "absent":
            sys.modules.pop("jarvis_model_lab", None)
        else:
            sys.modules["jarvis_model_lab"] = saved


def t_the_three_reads_are_read_only_and_download_is_not():
    for name in ("model_lab_search", "model_lab_fit", "model_lab_bench"):
        check("%s is READ_ONLY_INTENTS" % name, name in Q.READ_ONLY_INTENTS)
    check("model_lab_download is NOT read-only (it raises a card)",
          "model_lab_download" not in Q.READ_ONLY_INTENTS)


def t_end_to_end_answer_reaches_the_lab():
    with patched(L, candidates=lambda *a, **k: _found([_row()])):
        out = Q.answer("find me a model for coding", now=time.time())
    check("answer() reaches the lab end to end",
          getattr(out, "intent", "") == "model_lab_search", out)
    check("... and the reply carries the catalogue row",
          "Qwen/Qwen3-8B-GGUF" in (getattr(out, "reply", "") or ""),
          getattr(out, "reply", ""))


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("t_") and callable(fn)]
    for name, fn in tests:
        print("\n--- %s ---" % name)
        try:
            fn()
        except Exception:
            FAILED.append(name)
            traceback.print_exc()
    print("\n%d passed, %d failed" % (len(PASSED), len(FAILED)))
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
