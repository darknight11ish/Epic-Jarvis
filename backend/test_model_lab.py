"""jarvis_model_lab.py: find, fit, download, benchmark, report - each on a fixture.

    py -3 backend/test_model_lab.py

WHAT EACH BLOCK PROVES, in the order it checks it:

  * the search is ONE bounded GET to huggingface.co, built from words that
    cannot smuggle a URL or a credential, and the EXISTING `browse_model_catalog`
    gate is asked BEFORE the socket is opened - a refusal opens no socket;
  * the live answer parses: the fixture below is the real shape measured on
    2026-11-28, a JSON list of `id`/`downloads`/`likes`/`tags`/`pipeline_tag`,
    and a row whose id is not `owner/name` is dropped and counted;
  * a candidate's file list is read with `jarvis_hf_inspect`'s own reader, the
    quant labels are kept verbatim (`Q4_K_M` is not `Q5_K_M`), two shards of one
    quant are summed into one download, and the projector is not counted;
  * the fit is this PC's measured cards against the repository's own sizes: a
    4.68 GiB file fits the 12 GB card, a 30 GiB file is "does not fit" with the
    usable GiB and the shortfall in the sentence, and a missing size or a PC
    with no card measured is "unknown" - never a guessed yes;
  * the download is ONE call to the EXISTING `jarvis_models.install`, whose own
    `download_model` card is raised BEFORE any pull (proved on the real handler
    with its gate and pull seams replaced), and the route's own state is what
    is reported - `refused` is never dressed up as downloaded;
  * the bench uses `jarvis_bench`'s own speed suite in its own order: pause the
    resident model, start the throwaway server, run, stop, warm the previous
    model back and prove it - and a warm-back that fails is reported as NOT put
    back;
  * the comparison uses the newest STORED speed suite for the preset's model,
    and says it has no comparison when there is none;
  * the report carries only measured fields, and says "does not fit" plainly;
  * the preset offer is a proposal: no card, no write, and it names the one
    existing action (`switch_model`) that could use the model now - `use_now()`
    calls that route, which raises its own card;
  * the module names ONE outbound host, imports no new package, and contains no
    pull, no file write and no second gate action;
  * FIVE branches are then REMOVED one at a time (the search parse, the fit's
    "no", the download's card, the bench's warm-back, the report's numbers) and
    each branch's own check is proved to go red without it.

Every network, hardware, store and route seam is injected. Nothing here opens a
socket, reads the owner's settings, starts a server, pulls a model or writes a
file; the one real route exercised is `jarvis_models.install`, with its gate,
its pull and its readings replaced before it is called.
"""
import json
import re
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
# This suite imports `jarvis_models` from the PUBLISHED BASE (`jarvis-backend/`).
# A bytecode cache written there by a by-hand run would show up in
# `backend/test_base_matches_repo.py`'s "no generated file is in the base"
# check, so the suite never writes one - the same rule `run_suites.py` applies
# to every suite it runs.
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import jarvis_hf_inspect as H  # noqa: E402
import jarvis_model_lab as L  # noqa: E402

REPO = HERE.parent
BASE = REPO / "jarvis-backend"
sys.path.insert(0, str(BASE))
import jarvis_models as MODELS  # noqa: E402

FAILED, PASSED = [], []
T0 = 1764360000          # 2026-11-28, roughly; only ever compared to itself

#: The live search answer, trimmed to its real rows and fields. Measured with
#:   https://huggingface.co/api/models?search=qwen3%208b&filter=gguf&sort=downloads&limit=3
#: on 2026-11-28; `lastModified` was null for every row, so it is not carried.
SEARCH_JSON = json.dumps([
    {"id": "Qwen/Qwen3-VL-8B-Instruct-GGUF", "downloads": 2727208, "likes": 233,
     "lastModified": None, "pipeline_tag": "image-text-to-text",
     "tags": ["transformers", "gguf", "image-text-to-text",
              "license:apache-2.0", "conversational"]},
    {"id": "Qwen/Qwen3-8B-GGUF", "downloads": 866787, "likes": 419,
     "lastModified": None, "pipeline_tag": "text-generation",
     "tags": ["gguf", "text-generation", "license:apache-2.0", "conversational"]},
    {"id": "mradermacher/Qwen3-VL-8B-Instruct-abliterated-GGUF",
     "downloads": 254823, "likes": 25, "lastModified": None,
     "pipeline_tag": None, "tags": ["gguf", "abliterated", "license:apache-2.0"]},
])

#: The live file listing for Qwen/Qwen3-8B-GGUF (main tree, 2026-11-28):
#: five real GGUFs at their real byte sizes, plus files that are not models.
TREE_JSON = json.dumps([
    {"path": ".gitattributes", "size": 1798, "type": "file"},
    {"path": "LICENSE", "size": 11544, "type": "file"},
    {"path": "Qwen3-8B-Q4_K_M.gguf", "size": 5027783488, "type": "file"},
    {"path": "Qwen3-8B-Q5_0.gguf", "size": 5720761152, "type": "file"},
    {"path": "Qwen3-8B-Q5_K_M.gguf", "size": 5851112224, "type": "file"},
    {"path": "Qwen3-8B-Q6_K.gguf", "size": 6725899040, "type": "file"},
    {"path": "Qwen3-8B-Q8_0.gguf", "size": 8709518112, "type": "file"},
    {"path": "README.md", "size": 7577, "type": "file"},
    {"path": "params", "size": 270, "type": "file"},
])

#: Two rows for the candidate walk: the real 8B repository first, because the
#: live search's own first row is a different (vision) repository.
SEARCH_TWO = json.dumps([
    {"id": "Qwen/Qwen3-8B-GGUF", "downloads": 866787, "likes": 419,
     "lastModified": None, "pipeline_tag": "text-generation",
     "tags": ["gguf", "text-generation", "license:apache-2.0"]},
    {"id": "other/repo-GGUF", "downloads": 12, "likes": 1,
     "lastModified": None, "pipeline_tag": None, "tags": ["gguf"]},
])

#: The owner's PC as `jarvis_hardware.detect()` measured it on 2026-11-16:
#: one 12 GB 2060 (the everyday/long-context lane) and two 8 GB 2080 SUPERs.
CARDS = [
    {"name": "NVIDIA GeForce RTX 2060", "vram_gb": 12.0, "role": "main"},
    {"name": "NVIDIA GeForce RTX 2080 SUPER", "vram_gb": 8.0, "role": "unassigned"},
    {"name": "NVIDIA GeForce RTX 2080 SUPER", "vram_gb": 8.0, "role": "unassigned"},
]

CAND = {
    "ref": "Qwen/Qwen3-8B-GGUF",
    "source_url": "https://huggingface.co/Qwen/Qwen3-8B-GGUF",
    "quant": "Q4_K_M",
    "download_ref": "hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M",
    "file_bytes": 5027783488,
    "file_gib": 4.68,
    "quants": [{"label": "Q4_K_M", "bytes": 5027783488,
                "files": ["Qwen3-8B-Q4_K_M.gguf"], "missing_size": False},
               {"label": "Q8_0", "bytes": 8709518112,
                "files": ["Qwen3-8B-Q8_0.gguf"], "missing_size": False}],
    "mmproj_bytes": 0,
    "context": 16384,
    "fit": L.fit_check(5027783488, CARDS),
}


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name
          + (f"\n        {detail}" if detail and not cond else ""))


def boom(*_a, **_k):
    raise AssertionError("this seam must not be called")


def allow_gate(action, detail, prompt):
    """A gate that says yes, recording the action it was asked about."""
    allow_gate.calls.append((action, detail, prompt))
    return {"allowed": True, "tier": "auto", "reason": ""}


allow_gate.calls = []


def fetch_map(mapping, seen=None):
    """A fetch that answers from `mapping` (url part -> text) and records URLs.

    The longest matching part wins, so `/tree/` beats the broader `api/models`
    even though the tree URL contains both.
    """
    parts = sorted(mapping.items(), key=lambda item: -len(item[0]))
    def fetch(url):
        if seen is not None:
            seen.append(url)
        for part, text in parts:
            if part in url:
                return text
        raise AssertionError("no fixture for %r" % url)
    return fetch


# --------------------------------------------------------------------------
#   The search: one bounded GET, gated first, words that cannot carry a URL
# --------------------------------------------------------------------------

def t_the_search_is_one_bounded_get_with_the_api_s_shape():
    url = L.search_url("qwen3 8b", 3)
    check("the search is the public Hugging Face models endpoint",
          url.startswith("https://huggingface.co/api/models?"), url)
    check("... asking for GGUF only, most downloaded first, and a bounded limit",
          "filter=gguf" in url and "sort=downloads" in url and "limit=3" in url, url)
    check("... with the owner's words percent-encoded, not a second parameter",
          "search=qwen3+8b" in url or "search=qwen3%208b" in url, url)
    check("... and the limit is capped even when a caller asks for thousands",
          L.search_url("x", 100000).endswith("limit=%d" % L.MAX_LIMIT))
    check("the module names ONE outbound host",
          {m for m in re.findall(r"https?://([^/\"' ]+)", (HERE / "jarvis_model_lab.py")
                                 .read_text(encoding="utf-8"))} == {"huggingface.co"})


def t_a_word_that_could_carry_a_url_or_a_credential_is_refused():
    bad = ["", "   ", "http://example.com/model", "a\\b", "../etc/passwd",
           "Bearer abc123", "hf_secret", "x" * (L.MAX_QUERY + 1)]
    got = []
    for text in bad:
        try:
            L.safe_query(text)
            got.append((text, "accepted"))
        except ValueError:
            pass
    check("an empty, a URL, a path, a bearer or an HF token is refused", not got, got)
    check("an ordinary model name is not refused", L.safe_query(" qwen3   8b ") == "qwen3 8b")


def t_the_live_answer_parses_and_a_bad_row_is_counted():
    got = L.parse_search(SEARCH_JSON, limit=3)
    rows = got["rows"]
    check("the live JSON list parses into three rows", len(rows) == 3, got)
    check("... the first id is the real repository", rows[0]["ref"] == "Qwen/Qwen3-VL-8B-Instruct-GGUF")
    check("... downloads and likes are the API's own numbers",
          rows[1]["downloads"] == 866787 and rows[1]["likes"] == 419, rows[1])
    check("... the licence comes from its own `license:` tag, not a guess",
          rows[1]["licence"] == "apache-2.0", rows[1])
    bad = json.dumps([{"id": "https://evil.example/x"}, {"id": "no-slash"},
                      {"id": "good/repo", "downloads": 1}])
    got = L.parse_search(bad, limit=5)
    check("... a row whose id is not owner/name is dropped and COUNTED",
          [r["ref"] for r in got["rows"]] == ["good/repo"] and got["dropped"] == 2, got)
    accepted = []
    for raw in ("{}", "not json", '"one string"'):
        try:
            L.parse_search(raw)
            accepted.append(raw)
        except ValueError:
            pass
    check("a search answer that is not a JSON list is refused (all three shapes)",
          not accepted, accepted)


def t_the_existing_catalogue_gate_is_asked_before_the_socket():
    calls = []
    gate = lambda action, detail, prompt: (calls.append(("gate", action)),
                                           {"allowed": True, "tier": "auto"})[1]
    fetch = fetch_map({"filter=gguf": SEARCH_JSON},
                      seen := [])
    out = L.search("qwen3 8b", limit=3, fetch=fetch, gate=gate)
    check("the EXISTING browse_model_catalog action is the one asked",
          calls == [("gate", L.ACTION_CATALOG)] and out["ok"], (calls, out.get("why")))
    check("... and the gate is asked BEFORE the socket: gate, then fetch",
          [c[0] for c in calls] == ["gate"] and seen == [out["url"]], (calls, seen))
    refused = []
    fetch_refused = lambda url: (refused.append(url), SEARCH_JSON)[1]
    out = L.search("qwen3 8b", fetch=fetch_refused,
                   gate=lambda action, detail, prompt: {
                       "allowed": False, "tier": "ask",
                       "reason": "the owner said no"})
    check("a refused catalogue read opens NO socket",
          out["ok"] is False and refused == [], refused)
    check("... and the report carries the gate's own words",
          "the owner said no" in out["why"], out)
    out = L.search("qwen3 8b", fetch=boom,
                   gate=lambda action, detail, prompt: {
                       "allowed": False, "tier": "auto",
                       "reason": "Lockdown is on"})
    check("a refusal stops the fetch even when a fixture would have answered",
          out["ok"] is False, out)


# --------------------------------------------------------------------------
#   Candidates: the file list, the labels, the shards and the download ref
# --------------------------------------------------------------------------

def t_each_candidate_reads_its_file_list_and_keeps_the_labels_verbatim():
    seen = []
    fetch = fetch_map({"filter=gguf": SEARCH_TWO, "/tree/": TREE_JSON}, seen)
    out = L.candidates("qwen3 8b", limit=2, detail=2, cards=CARDS,
                       fetch=fetch, gate=allow_gate)
    check("the search ran and two repositories were opened",
          out["ok"] and len(out["candidates"]) == 2, out.get("why"))
    check("ONE search GET plus ONE listing GET per opened repository",
          len(seen) == 3, seen)
    row = out["candidates"][0]
    check("the Q4_K_M file and its real bytes are picked",
          row["quant"] == "Q4_K_M" and row["file_bytes"] == 5027783488,
          (row["quant"], row["file_bytes"]))
    check("every quant label is kept exactly as the repository writes it",
          [q["label"] for q in row["quants"]] ==
          ["Q4_K_M", "Q5_0", "Q5_K_M", "Q6_K", "Q8_0"], row["quants"])
    check("the Ollama reference is the EXISTING hf.co form",
          row["download_ref"] == "hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M",
          row["download_ref"])
    check("the fit came with the candidate, from the measured cards",
          row["fit"]["fit"] == "fits", row["fit"])


def t_a_repository_whose_listing_fails_is_named_not_dropped():
    two = json.dumps([{"id": "good/repo", "downloads": 2},
                      {"id": "broken/repo", "downloads": 1}])
    def fetch(url):
        if "broken/repo" in url:
            raise OSError("the listing did not answer")
        if "/tree/" in url:
            return TREE_JSON
        return two
    out = L.candidates("qwen", limit=2, detail=2, cards=CARDS,
                       fetch=fetch, gate=allow_gate)
    check("the readable repository still comes back", len(out["candidates"]) == 1, out)
    check("the unreadable one is NAMED with its reason, never dropped silently",
          out["skipped"] == [{"ref": "broken/repo",
                              "why": "its file list could not be read (OSError)"}],
          out["skipped"])


def t_split_shards_are_one_download_and_a_missing_size_is_not_a_guess():
    tree = [{"path": "m-Q4_K_M-00001-of-00002.gguf", "size": 3 * L.GIB},
            {"path": "m-Q4_K_M-00002-of-00002.gguf", "size": 2 * L.GIB},
            {"path": "m-Q8_0.gguf", "size": 9 * L.GIB},
            {"path": "mmproj-F16.gguf", "size": 1 * L.GIB},
            {"path": "README.md", "size": 1}]
    groups = L.quant_files(tree)
    q4 = next(g for g in groups if g["label"] == "Q4_K_M")
    check("two shards of one quant are summed into ONE download",
          q4["bytes"] == 5 * L.GIB and len(q4["files"]) == 2, q4)
    check("the vision projector is not counted as a model file",
          all(g["label"] != "F16" for g in groups), groups)
    check("the usual Q4_K_M wins over the bigger Q8_0",
          L.pick_quant(groups)["label"] == "Q4_K_M")
    check("a repository with one label needs no preference",
          L.pick_quant([{"label": "Q8_0", "bytes": 1, "files": ["a"],
                         "missing_size": False}])["label"] == "Q8_0")
    check("two unusual labels are NOT guessed",
          L.pick_quant([{"label": "Q3_X", "bytes": 1, "files": ["a"],
                         "missing_size": False},
                        {"label": "Q2_Y", "bytes": 1, "files": ["b"],
                         "missing_size": False}]) is None)
    check("a file whose size the listing omits is not chosen",
          L.pick_quant(L.quant_files([{"path": "m-Q4_K_M.gguf"}])) is None)


# --------------------------------------------------------------------------
#   The fit: measured cards, the number that proves it, never a guess
# --------------------------------------------------------------------------

def t_the_fit_is_yes_for_a_model_that_fits_the_2060():
    fit = L.fit_check(5027783488, CARDS)
    check("a 4.68 GiB file fits the 12 GB card", fit["fit"] == "fits", fit)
    check("... and the sentence carries the usable GiB and the room left",
          "10.20 GiB usable" in fit["why"] and "5.52 GiB" in fit["why"],
          fit["why"])


def t_the_fit_is_no_with_the_number_that_proves_it():
    fit = L.fit_check(30 * L.GIB, CARDS)
    check("a 30 GiB model is reported as 'does not fit'", fit["fit"] == "does not fit", fit)
    check("... with the largest card's usable GiB in the sentence",
          "10.20 GiB usable" in fit["why"], fit["why"])
    check("... and with every measured card's usable total and the shortfall",
          "23.80 GiB usable" in fit["why"] and "6.20 GiB short" in fit["why"],
          fit["why"])


def t_a_model_only_the_cards_together_can_hold_is_pooled():
    fit = L.fit_check(15 * L.GIB, CARDS)
    check("15 GiB does not fit one card but fits the measured cards together",
          fit["fit"] == "pooled", fit)
    check("... and the sentence says so with the pooled total",
          "23.80 GiB usable" in fit["why"] and "fits pooled" in fit["why"],
          fit["why"])


def t_no_size_or_no_card_measured_is_unknown_never_a_yes():
    check("no size in the listing is not a fit claim",
          L.fit_check(None, CARDS)["fit"] == "unknown")
    none = L.fit_check(5 * L.GIB, [])
    check("a PC whose cards could not be read gets no fit claim",
          none["fit"] == "unknown" and "no graphics card" in none["why"], none)


def t_the_cards_are_this_pc_s_own_measurement():
    # The bench's own reader: every card nvidia-smi reports, at its real total.
    bench_read = lambda: {"driver": "617.42", "cards": [
        {"index": 0, "name": "NVIDIA GeForce RTX 2060", "total_mb": 12288.0,
         "display_active": "Disabled"},
        {"index": 1, "name": "NVIDIA GeForce RTX 2080 SUPER", "total_mb": 8192.0,
         "display_active": "Disabled"},
        {"index": 2, "name": "NVIDIA GeForce RTX 2080 SUPER", "total_mb": 8192.0,
         "display_active": "Enabled"},
        {"index": 3, "name": "no size was read", "total_mb": None}]}
    got = L.cards_here(read=bench_read)
    check("the cards come from jarvis_bench's own nvidia-smi reader, all of them",
          [c["name"] for c in got] == ["NVIDIA GeForce RTX 2060",
                                       "NVIDIA GeForce RTX 2080 SUPER",
                                       "NVIDIA GeForce RTX 2080 SUPER"], got)
    check("... with the measured 12 GB and 8 GB totals, not a hard-coded table",
          [c["vram_gb"] for c in got] == [12.0, 8.0, 8.0], got)
    check("... and a card whose total was never read is left out",
          all(c["name"] != "no size was read" for c in got), got)
    # The fallback reader is the Hardware screen's, used only when the bench
    # reader is absent or answers no cards.
    rows = [{"name": "NVIDIA GeForce RTX 2060", "total_gib": 12.0, "used": True},
            {"name": "NVIDIA GeForce RTX 2080 SUPER", "total_gib": 8.0, "used": False,
             "sources": ["nvidia-smi"]},
            {"name": "Intel UHD Graphics 770", "total_gib": 1.0, "used": False}]
    fell = L.cards_here(read=lambda: {"cards": []}, detect=lambda: rows)
    check("an empty bench reader falls back to the Hardware screen's reader",
          [c["name"] for c in fell] == ["NVIDIA GeForce RTX 2060",
                                        "NVIDIA GeForce RTX 2080 SUPER"], fell)


# --------------------------------------------------------------------------
#   The download: the route's own card, before any pull
# --------------------------------------------------------------------------

def t_the_download_is_one_call_to_the_existing_route():
    calls = []
    out = L.download(CAND, install=lambda ref: (calls.append(ref),
                                                {"ok": True})[1])
    check("the existing install route is called once, with the hf.co reference",
          calls == ["hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M"], calls)
    check("the report carries the route's own state and its card",
          out["ok"] and out["card"] == "download_model"
          and out["state"] == "downloaded and on this machine now", out)
    check("a download that was refused is reported as NOT downloaded",
          L.download(CAND, install=lambda ref: {"ok": False, "reason": "denied"})
          ["state"].startswith("not downloaded"), out)
    check("an already-installed model says it was not downloaded again",
          L.download(CAND, install=lambda ref: {"ok": True,
                                                "already_installed": True})
          ["state"].startswith("already on this machine"))
    check("a quant the repository does not list is refused before the route",
          L.download(dict(CAND, quants=[{"label": "Q4_K_M", "bytes": 1}]),
                     install=boom, quant="Q9_Z")["ok"] is False)
    check("no size in the listing is refused before the route",
          L.download(dict(CAND, quants=[{"label": "Q4_K_M", "bytes": 0,
                                         "missing_size": True}]),
                     install=boom)["ok"] is False)
    check("a tag that is not a model tag is refused before the route",
          L.download(dict(CAND, quants=[]), install=boom,
                     quant="bad/label")["ok"] is False)


def t_the_reused_route_raises_its_card_before_any_pull():
    calls = []
    saved = (MODELS._gate, MODELS._pull_lines, MODELS._budget_mb,
             MODELS.is_installed, MODELS.current_model)
    try:
        def gate(action, detail, prompt):
            calls.append(("gate", action))
            return SimpleNamespace(allowed=False, tier="ask", reason="denied")
        def pull(ref, timeout=3600.0):
            calls.append(("pull", ref))
            raise AssertionError("a pull ran before the card was answered")
        MODELS._gate = gate
        MODELS._pull_lines = pull
        MODELS._budget_mb = lambda: 12288
        MODELS.is_installed = lambda ref, names=None: False
        MODELS.current_model = lambda: ""
        out = MODELS.install(
            "hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M",
            models=[SimpleNamespace(ref="hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M",
                                    bytes_=5027783488, params=8_000_000_000,
                                    context=16384)])
    finally:
        (MODELS._gate, MODELS._pull_lines, MODELS._budget_mb,
         MODELS.is_installed, MODELS.current_model) = saved
    check("the EXISTING download_model card is raised before any pull",
          [c[0] for c in calls] == ["gate"] and calls[0][1] == "download_model",
          calls)
    check("... and a denied card returns a refusal, not a download",
          out["ok"] is False and out["reason"] == "denied", out)


# --------------------------------------------------------------------------
#   The bench: jarvis_bench's own speed suite, in its own order, restored
# --------------------------------------------------------------------------

class FakeBench:
    """`jarvis_bench`'s shapes, with every read and every server replaced."""

    def __init__(self, warm_ok=True, speed_ok=True):
        self.calls = []
        self.warm_ok = warm_ok
        self.speed_ok = speed_ok
        self.appended = []

    def card_choice(self, lane):
        self.calls.append(("card_choice", lane))
        return {"ok": True, "why": "", "kind": "one",
                "uuid": "GPU-2060", "name": "NVIDIA GeForce RTX 2060",
                "indexes": [0]}

    def pause_for_run(self, lane):
        self.calls.append(("pause", lane))
        return {"paused": [{"port": 11436, "model": "qwen3.5:9b", "ctx": 16384,
                            "note": "unloaded"}],
                "words": "Paused for the run: qwen3.5:9b on port 11436."}

    def start_throwaway(self, *, choice, ctx):
        self.calls.append(("start", choice["uuid"], ctx))
        return {"ok": True, "why": "", "url": "http://127.0.0.1:11460",
                "port": 11460, "proc": None, "owned": True}

    def installed_models(self, url):
        self.calls.append(("tags", url))
        return ["hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M"]

    def model_identity(self, url, model):
        return {"model": model, "digest": "abc123", "quant": "Q4_K_M",
                "family": "qwen3", "parameter_size": "8B", "capabilities": []}

    def run_speed_suite(self, url, model, ctx):
        self.calls.append(("run", url, model, ctx))
        if not self.speed_ok:
            return {"ok": False, "why": "the model did not answer"}
        return {"ok": True, "passed": True, "skipped": False, "why": "",
                "words": "measured", "decode_tps": 41.3, "prompt_tps": 620.0,
                "cold_load_ms": 3200.0, "size": 5583457484,
                "size_vram": 5583457484, "spill_bytes": 0,
                "on_card_percent": 100, "repeats": 3, "seconds": 9.0,
                "promotion_grade": True, "spilled": False}

    def scorecard_row(self, **kw):
        self.calls.append(("score", kw.get("model")))
        # The real row stores the suite's ID, not its dict (jarvis_bench's
        # `scorecard_row` does `"suite": suite["id"]`).
        if isinstance(kw.get("suite"), dict):
            kw["suite"] = kw["suite"].get("id")
        return dict(kw, kind="bench-suite")

    def stop_throwaway(self, handle):
        self.calls.append(("stop", (handle or {}).get("port")))
        return {"stopped": True, "why": ""}

    def warm_back(self, paused):
        self.calls.append(("warm", [p.get("model") for p in paused]))
        if not self.warm_ok:
            return {"ok": False, "restored": [], "wrong": ["not back"],
                    "why": "the paused model was not put back exactly as it was",
                    "proof": []}
        return {"ok": True, "restored": ["qwen3.5:9b @11436"], "wrong": [],
                "why": "", "proof": ["port 11436: qwen3.5:9b ctx=16384"]}

    class _Log:
        def __init__(self, owner):
            self.owner = owner
        def append(self, row):
            self.owner.appended.append(row)
            return True

    def ScoreLog(self):                              # noqa: N802 - the real name
        return FakeBench._Log(self)

    def latest_scorecards(self):
        return {}


def t_the_bench_runs_on_its_own_server_in_the_safe_order():
    fake = FakeBench()
    out = L.bench("hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M", ctx=16384, lane="everyday",
                  bench_mod=fake)
    check("the benchmark measured through jarvis_bench's speed suite",
          out["ok"] and out["result"]["decode_tps"] == 41.3, out)
    order = [c[0] for c in fake.calls]
    check("the order is pause, start, read, run, store, stop, warm",
          order == ["card_choice", "pause", "start", "tags", "run", "score",
                    "stop", "warm"], order)
    check("... the run happened before anything was stopped",
          order.index("run") < order.index("stop"), order)
    check("... and the previous model was warmed back after the stop",
          order.index("stop") < order.index("warm"), order)
    check("the measurement was stored in jarvis_bench's own history",
          out["stored"] and len(fake.appended) == 1
          and fake.appended[0]["suite"] == "speed", fake.appended)
    check("the report carries what was measured and what came back",
          out["restored"] == ["qwen3.5:9b @11436"] and out["restore_ok"] is True,
          (out["restored"], out["restore_ok"]))


def t_a_warm_back_that_fails_is_reported_as_not_put_back():
    fake = FakeBench(warm_ok=False)
    out = L.bench("hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M", bench_mod=fake)
    check("a failed warm-back is NOT reported as restored",
          out["restore_ok"] is False and "not put back" in out["restore_why"], out)
    check("... and the report's sentence says the lane was not put back",
          "NOT put back" in L.words(L.report(CAND, bench_result=out)))


def t_the_bench_refuses_when_the_cards_cannot_be_read():
    class NoCards(FakeBench):
        def card_choice(self, lane):
            return {"ok": False, "why": "no graphics card could be read"}
    out = L.bench("hf.co/x/y:Q4_K_M", bench_mod=NoCards())
    check("a PC whose cards cannot be read is refused, not measured",
          out["ok"] is False and "no graphics card" in out["why"], out)
    check("... and nothing was started or stopped", out["restored"] == [])
    class Broken(FakeBench):
        def pause_for_run(self, lane):
            raise OSError("ollama ps did not answer")
    broke = L.bench("hf.co/x/y:Q4_K_M", bench_mod=Broken())
    check("a bench step that raises is reported, never raised at the caller",
          broke["ok"] is False and "OSError" in broke["why"], broke)
    check("... and it still reports a restore state instead of claiming one",
          broke["restore_ok"] is True and broke["restored"] == [], broke)


# --------------------------------------------------------------------------
#   The preset the owner is on, the comparison, and the offer
# --------------------------------------------------------------------------

class FakePreset:
    def __init__(self, id, title, model, lane, context):
        self.id, self.title, self.model = id, title, model
        self.lane, self.context = lane, context


class FakePresets:
    PRESETS = [FakePreset("general", "General", "gemma4:26b-a4b-it-qat",
                          "pooled", 32768),
               FakePreset("fast", "Fast", "qwen3.5:4b", "main", 16384)]
    LANES = {"main": {"card": "RTX 2060"}, "pooled": {"card": "all three cards"}}

    @staticmethod
    def choice():
        return "general"

    @classmethod
    def by_id(cls, pid):
        return next((p for p in cls.PRESETS if p.id == pid), None)


class NoChoice(FakePresets):
    @staticmethod
    def choice():
        return None


def t_the_baseline_is_the_preset_the_owner_is_on():
    base = L.baseline(presets=FakePresets)
    check("the baseline is the preset applied on this PC",
          base["ok"] and base["preset"] == "general"
          and base["model"] == "gemma4:26b-a4b-it-qat", base)
    check("... and its bench lane is the lane that preset runs on",
          base["lane"] == "pooled", base)
    first = L.baseline(presets=NoChoice)
    check("with no preset applied the first row is named, and the answer says so",
          first["preset"] == "general" and "no preset has been applied" in first["how"],
          first)


class StoredSpeed:
    def latest_scorecards(self):
        return {("gemma4:26b-a4b-it-qat", "speed"):
                {"decode_tps": 38.0, "at": T0, "ctx": 32768}}


class EmptySpeed:
    def latest_scorecards(self):
        return {}


def t_the_comparison_uses_the_stored_number_not_a_published_one():
    base = L.baseline(presets=FakePresets)
    cmp = L.compare({"result": {"decode_tps": 41.3}}, base, bench_mod=StoredSpeed())
    check("the comparison is against the newest stored speed suite",
          cmp["ok"] and cmp["base_tps"] == 38.0, cmp)
    check("... and the delta is computed from the two measured numbers",
          cmp["delta_pct"] == 8.7, cmp)
    none = L.compare({"result": {"decode_tps": 41.3}}, base, bench_mod=EmptySpeed())
    check("with no stored measurement it says so instead of guessing",
          none["ok"] is False and "no stored speed measurement" in none["why"], none)
    check("with no measured number this run there is no comparison",
          L.compare({"result": {}}, base, bench_mod=StoredSpeed())["ok"] is False)


def t_the_preset_offer_is_a_proposal_that_switches_nothing():
    prop = L.preset_proposal(CAND, {"result": {"decode_tps": 41.3, "prompt_tps": 620.0}},
                             L.baseline(presets=FakePresets), ctx=16384)
    check("the proposal is a Preset-shaped row with a measured number",
          prop["model"] == "hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M"
          and prop["measured"]["tokens_per_s"] == 41.3, prop)
    check("... and its cost keeps the measured units capitalised",
          "GiB" in prop["cost"] and "41.3 tokens a second" in prop["cost"],
          prop["cost"])
    check("... on the one-card lane, because the file fits one card",
          prop["lane"] == "main", prop["lane"])
    offer = L.offer_preset(prop)
    check("the offer raises NO card and no write", offer["card"] == ""
          and offer["action"] == "", offer)
    check("... it says plainly that adding a preset is a code change",
          "code change" in offer["why"], offer["why"])
    check("... and names the existing action that could use it now",
          offer["switch_action"] == "switch_model", offer)
    calls = []
    out = L.use_now("hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M",
                    switch=lambda ref, why="": (calls.append((ref, why)),
                                                {"ok": True, "unchanged": True})[1])
    check("use_now() is the existing switch route, called once",
          calls == [("hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M", "the model lab offered it")]
          and out["card"] == "switch_model", (calls, out))


# --------------------------------------------------------------------------
#   The report: only measured fields, and "does not fit" said plainly
# --------------------------------------------------------------------------

def _report(cand=CAND, download=True, bench=True, comparison=True):
    base = L.baseline(presets=FakePresets)
    br = L.bench("hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M", bench_mod=FakeBench())
    cmp = L.compare(br, base, bench_mod=StoredSpeed())
    prop = L.preset_proposal(cand, br, base, ctx=16384)
    return L.report(
        cand, base=base,
        download_result=({"ok": True, "card": "download_model",
                          "ref": "hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M",
                          "state": "downloaded and on this machine now"}
                         if download else None),
        bench_result=br if bench else None,
        comparison=cmp if comparison else None,
        proposal=prop, offer=L.offer_preset(prop), at=T0)


def t_the_report_carries_only_measured_numbers():
    text = L.words(_report())
    check("the block names the model, the quant and the file size",
          "Qwen/Qwen3-8B-GGUF, Q4_K_M - 4.68 GiB" in text, text)
    check("... the measured decode speed",
          "41.3 tokens a second decode" in text, text)
    check("... the measured prompt speed and cold load",
          "620 tokens a second prompt" in text and "cold load 3.2 s" in text, text)
    check("... that it was all on the card", "all of it on the card" in text, text)
    check("... the comparison against the preset's model", "38.0" in text
          and "+8.7%" in text, text)
    check("... and the restore proof", "warmed back qwen3.5:9b @11436" in text, text)
    none = L.words(_report(download=False, bench=False, comparison=False))
    check("a download that was not attempted is said as not attempted",
          "not attempted" in none and "no card was raised" in none, none)
    check("a benchmark that did not run is said as not run",
          "Benchmark: not run" in none, none)
    check("no report invents a number for a step that did not happen",
          "tokens a second" not in none, none)


def t_the_report_says_does_not_fit_plainly():
    big = dict(CAND, ref="huge/model-GGUF", quant="Q4_K_M",
               download_ref="hf.co/huge/model-GGUF:Q4_K_M",
               file_bytes=30 * L.GIB, file_gib=30.0,
               fit=L.fit_check(30 * L.GIB, CARDS))
    text = L.words(L.report(big, at=T0))
    check("a model that cannot fit says 'does not fit' in the report", "does not fit" in text, text)
    check("... with the number that proves it", "23.80 GiB usable" in text
          and "6.20 GiB short" in text, text)


# --------------------------------------------------------------------------
#   No second host, no new package, no write before approval
# --------------------------------------------------------------------------

def t_no_new_host_no_new_package_and_no_write_before_approval():
    src = (HERE / "jarvis_model_lab.py").read_text(encoding="utf-8")
    check("the module names no outbound host but huggingface.co",
          {m for m in re.findall(r"https?://([^/\"' ]+)", src)} == {"huggingface.co"})
    check("... and imports no new package",
          not re.search(r"^\s*(import|from)\s+(requests|huggingface_hub|httpx|aiohttp)\b",
                        src, re.M))
    check("... it contains no pull of its own",
          "_pull_lines" not in src and "api/pull" not in src)
    check("... and no file write of its own",
          ".write_text(" not in src and ".write_bytes(" not in src
          and not re.search(r"(?<!url)\bopen\(", src))
    check("... and it invents no gate action: the three it uses are existing rows",
          {L.ACTION_CATALOG, L.ACTION_DOWNLOAD, L.ACTION_SWITCH}
          <= {"browse_model_catalog", "download_model", "switch_model"}
          and "model_lab_" not in src)


# --------------------------------------------------------------------------
#   The mutations: remove each branch, and its own check goes red
# --------------------------------------------------------------------------

def _search_branch(mod):
    return bool(mod.parse_search(SEARCH_JSON)["rows"])


def _fit_no_branch(mod):
    return mod.fit_check(30 * L.GIB, CARDS)["fit"] == "does not fit"


def _download_card_branch(mod):
    return mod.download(CAND, install=lambda ref: {"ok": True}).get(
        "card") == "download_model"


def _bench_restore_branch(mod):
    out = mod.bench("hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M",
                    bench_mod=FakeBench(warm_ok=True))
    return out["restore_ok"] is True and out["restored"] == ["qwen3.5:9b @11436"]


def _report_number_branch(mod):
    rep = mod.report(CAND, bench_result={"ok": True, "ctx": 16384,
                                         "choice": {"name": "card"},
                                         "result": {"decode_tps": 41.3}})
    return "41.3 tokens a second decode" in mod.words(rep)


def t_removing_each_branch_fails_its_own_check():
    branches = [
        ("the search parse", _search_branch,
         dict(parse_search=lambda *a, **k: {"rows": [], "dropped": 0})),
        ("the fit's no", _fit_no_branch,
         dict(fit_check=lambda *a, **k: {"fit": "fits", "why": ""})),
        ("the download's card", _download_card_branch,
         dict(download=lambda *a, **k: {"ok": True})),
        ("the bench's warm-back", _bench_restore_branch, None),
        ("the report's numbers", _report_number_branch,
         dict(words=lambda rep: "")),
    ]
    removed = []
    for name, predicate, override in branches:
        if predicate(L) is not True:
            check("%s passes on the real module" % name, False)
            continue
        if name == "the bench's warm-back":
            broke = L.bench("hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M",
                            bench_mod=FakeBench(warm_ok=False))
            after = broke["restore_ok"] is True and \
                broke["restored"] == ["qwen3.5:9b @11436"]
        else:
            saved = {k: getattr(L, k) for k in override}
            try:
                for k, v in override.items():
                    setattr(L, k, v)
                after = predicate(L)
            finally:
                for k, v in saved.items():
                    setattr(L, k, v)
        check("removing %s fails its own check" % name, after is not True)
        removed.append(name)
    check("five branches were each removed and each check went red",
          len(removed) == 5, removed)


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
