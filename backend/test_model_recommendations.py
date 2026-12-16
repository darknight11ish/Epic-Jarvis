"""The model/preset recommendation routes: no download, no card, measured only.

    py -3 backend/test_model_recommendations.py

WHAT EACH BLOCK PROVES

  * GET /api/models/recommendations is read-only and NETWORK-FREE: it reads the
    one JSON store and the PC's own card list, and the discovery seam is wired
    to blow up so a network call cannot hide in it.
  * POST /api/models/check caches the catalogue pass and NEVER downloads: the
    module is source-scanned for every download/apply/gate call it must not
    contain, and the check answer holds only the contract's own keys (plus a
    plain error on failure).
  * a candidate carries the licence the catalogue reports (Hugging Face's
    `license:` tag) and `null` where it reports none - never a guess - and no
    candidate carries a SHA-256, because the catalogue has no hash to carry.
  * POST /api/models/benchmark REFUSES an uninstalled model before measuring,
    stores a real measurement when it has one, and stores nothing when it does
    not.
  * the preset recommendations cite only numbers the benchmark store and the
    measured cards produced - a candidate with no measured rate, video memory
    or context is never chosen, and a faster model that would shrink the window
    is not recommended.
  * the owner's opinion is a deterministic rule (keep/lower/raise/quality/note)
    that changes the suggestion without inventing a measurement: same inputs,
    same answer, and "raise" cannot conjure a number that was never measured.
  * five of the seven routes are PC-only: a phone's peer is refused 403 before
    the body is read, and origin/token are the server's own checks. The two
    reads in PHONE_READABLE (what is loaded now, what was already measured)
    answer a paired phone too (2026-12-12), and no POST is ever among them.
  * the EXISTING carded routes are still the only way to act: the module holds
    no install and no apply handler, and the published base still serves
    `/api/models/install`, while `jarvis_presets.APPLY_PATH` is still
    `/api/work/apply`.
  * a damaged store reads as empty rather than breaking a route.

Runs anywhere: no owner's PC, no model, no network. The discovery, measure,
/api/ps and /api/show seams are all injected.
"""
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import jarvis_bench as B  # noqa: E402
import jarvis_model_recommendations as M  # noqa: E402
import jarvis_presets as P  # noqa: E402

FAILED, PASSED = [], []
TMP = Path(tempfile.mkdtemp(prefix="model-rec-"))

#: The owner's PC, as `jarvis_hardware.detect()` reports it (measured
#: 2026-10-05): the 12 GB 2060 is the long-context card, the 8 GB 2080 SUPER is
#: the fast/display card.
GPUS = [{"name": "NVIDIA GeForce RTX 2060", "vram_gb": 12.0, "role": "main"},
        {"name": "NVIDIA GeForce RTX 2080 SUPER", "vram_gb": 8.0, "role": "coding"}]
T0 = 1761700000          # 2026-10-28, roughly; only ever compared to itself


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name +
          (f"\n        {detail}" if detail and not cond else ""))


def fresh(name):
    return TMP / f"{name}.json"


def boom(*_a, **_k):
    raise AssertionError("this seam must not be called")


class Row:
    """One `jarvis_presets.Preset` row, in the fields this feature reads."""

    def __init__(self, id, model, lane, context, pending=False, heavy_mode=False):
        self.id, self.model, self.lane = id, model, lane
        self.context, self.pending, self.heavy_mode = context, pending, heavy_mode


def row(**kw):
    base = dict(id="x", model="cur:9b", lane="main", context=16384)
    base.update(kw)
    return Row(**base)


# --------------------------------------------------------------------------
#   measured hardware
# --------------------------------------------------------------------------

def t_the_cards_are_mapped_to_the_preset_lanes_and_intake_is_honest():
    rows = [
        {"name": "NVIDIA GeForce RTX 2060", "total_gib": 12.0, "used": True},
        {"name": "NVIDIA GeForce RTX 2080 SUPER", "total_gib": 8.0, "used": True},
        {"name": "Intel UHD Graphics 770", "total_gib": 1.0, "used": False},
        {"name": "Mystery card", "used": True},          # no size: not measured
    ]
    got = M.measured_gpus(detect=lambda: rows)
    check("the everyday lane is ONE card - the 12 GB RTX 2060 ('main') - the "
          "other measured card is only reachable through the on-demand pooled "
          "lane ('pooled'), and no card is a coding lane any more",
          [g["role"] for g in got] == ["main", "pooled"]
          and "coding" not in [g["role"] for g in got], got)
    check("a card Ollama dropped (used false) is not offered as measured",
          all("Intel" not in g["name"] for g in got), got)
    check("a card with no measured size is not offered at all",
          all(g["name"] != "Mystery card" for g in got), got)
    check("the measured size is the card's own total_gib",
          got[0]["vram_gb"] == 12.0 and got[1]["vram_gb"] == 8.0, got)


#: A three-card PC in the shape `nvidia-smi --query-gpu=...` prints - the same
#: SMI_THREE shape `backend/test_bench_suites.py` proved: a 12 GB 2060 and two
#: 8 GB 2080 SUPERs, driver 617.42. It is parsed by `jarvis_bench.cards_from_smi`,
#: the repository's one nvidia-smi parser, so this fixture has the driver's real
#: shape rather than a hand-typed row.
SMI_THREE = (
    "0, GPU-1ba04124-85de-3b44-bacc-7b7d9f0d8bee, NVIDIA GeForce RTX 2060, "
    "12288, 11000, 1288, 3, Disabled, 617.42\n"
    "1, GPU-1f7e38f5-3447-97fc-0c13-c8c7eaf83313, NVIDIA GeForce RTX 2080 "
    "SUPER, 8192, 0, 8192, 0, Disabled, 617.42\n"
    "2, GPU-e4283ff2-b412-4e8c-9bae-7e433139e7d6, NVIDIA GeForce RTX 2080 "
    "SUPER, 8192, 1400, 6792, 1, Enabled, 617.42\n"
)


def _detect_rows_from_smi(text: str) -> list:
    """`jarvis_hardware.detect()`'s rows for this nvidia-smi text, when the
    running Ollama's log names only the card with the monitor.

    The row shape is detect()'s own - `name`, `total_gib`, `used`, `sources` -
    as measured on 2026-11-14: the log named the one 2080 SUPER, so detect()
    marked it `used: True` and the other two `used: False` with
    `sources: ["nvidia-smi"]`.
    """
    rows = []
    for card in B.cards_from_smi(text)["cards"]:
        used = card["index"] == 1
        rows.append({
            "name": card["name"],
            "total_gib": card["total_mb"] / 1024.0,
            "used": used,
            "sources": (["Ollama's log", "nvidia-smi"] if used else ["nvidia-smi"]),
        })
    return rows


def t_every_card_nvidia_smi_reports_is_in_the_measured_list():
    """THE 2026-11-14 DEFECT, reproduced: nvidia-smi reported three cards (a
    12 GB 2060 and two 8 GB 2080 SUPERs, 28 GB together) while Ollama's log
    named only the card with the monitor. The measured list came out as that
    one 8 GB card, so every candidate was sized for 8 GB - a 10 GB model was
    called too big for a PC that can hold it on the 2060 - and the pooled
    figure was 8 GB instead of 28."""
    got = M.measured_gpus(detect=lambda: _detect_rows_from_smi(SMI_THREE))
    check("every card nvidia-smi reports is measured, not only the one Ollama's "
          "log names", len(got) == 3, got)
    check("... each with its own real VRAM (12 + 8 + 8, not one 8)",
          [g["vram_gb"] for g in got] == [12.0, 8.0, 8.0], got)
    check("... and its real lane: the everyday lane is ONE card - the 12 GB "
          "2060 ('main') - while the two 8 GB cards are only reachable through "
          "the on-demand pooled lane ('pooled'), so none is a coding lane",
          [g["role"] for g in got] == ["main", "pooled", "pooled"], got)
    check("... so a 10 GB model fits the 2060 where one 8 GB card said no",
          M._fit_label(10 * 1024, got)[0] == "fits", M._fit_label(10 * 1024, got))
    check("... and the pooled figure is the PC's 28 GB, not 8",
          M._pooled_fit(20.0, got) == ("fits", 28.0), M._pooled_fit(20.0, got))
    check("a PC whose cards cannot be read reports none, never an invented card",
          M.measured_gpus(detect=lambda: []) == [],
          M.measured_gpus(detect=lambda: []))
    code, out = M.check_models(path=fresh("catalogue-unreadable"), gpus=[],
                               discover=boom)
    check("... and the check route says so in words instead of guessing",
          code == 503 and "graphics card" in out["error"], out.get("error"))


# --------------------------------------------------------------------------
#   GET: read-only, no network
# --------------------------------------------------------------------------

def t_the_read_answer_is_the_contract_shape_and_touches_no_network():
    real = M.measured_gpus
    M.measured_gpus = boom
    path = fresh("never-written")
    try:
        out = M.recommendations_view(path=path, gpus=GPUS)
    finally:
        M.measured_gpus = real
    # The six original keys, plus the OPTIONAL `recommender` panel (Lane 3's
    # module is present in this repository, so the key is there; the next test
    # proves it is omitted when the module is absent).
    check("GET's answer is the six contract keys plus the optional recommender panel",
          set(out) - {"recommender"} == {"checked_at", "gpus", "candidates",
                                         "skipped_no_size", "recommendations",
                                         "benchmarked"}
          and "recommender" in out, sorted(out))
    check("nothing checked yet reads as checked_at null, no candidates, nothing measured",
          out["checked_at"] is None and out["candidates"] == []
          and out["skipped_no_size"] == 0
          and out["recommendations"] == [] and out["benchmarked"] == {}, out)
    check("the measured cards are reported", out["gpus"] == GPUS)
    check("... and GET wrote no file", not path.exists())


# --------------------------------------------------------------------------
#   POST check: the catalogue pass, cached, never a download
# --------------------------------------------------------------------------

MODELS = [
    {"ref": "acme/NewModel-GGUF", "source": "huggingface",
     "params": 8_000_000_000, "bytes_": 4 * 2 ** 30, "context": 131072,
     "quant": "Q4_K_M", "trending": 10, "bench": {"humaneval+": 0.5},
     "released_at": 1_780_000_000,
     # The three capability words are the catalogue's own (2026-11-07), and the
     # licence tag is still read the way it always was.
     "tags": ["text-generation", "gguf", "license:apache-2.0",
              "vision", "function-calling", "code"]},
    {"ref": "tiny:1b", "source": "ollama", "params": 1_000_000_000,
     "size_gb": 1.0, "context": 8192, "trending": 2},
    # THE FIELD TEST'S SHAPE (2026-10-28): an absent `bytes_` became 0.0 in
    # `jarvis_models.Model.as_dict()`, so the row reached here with size_gb 0.0
    # rather than no key at all. That is the value that used to get through.
    {"ref": "acme/NoSize-GGUF", "source": "huggingface", "context": 4096,
     "bytes_": None, "size_gb": 0.0},
]


def t_the_check_caches_candidates_and_never_downloads():
    path = fresh("check")
    calls = []

    def discover():
        calls.append(1)
        return list(MODELS)

    code, out = M.check_models(path=path, gpus=GPUS, discover=discover,
                               estimate=lambda m: 6000, clock=lambda: T0)
    check("check answers 200 with the contract's five keys",
          code == 200 and set(out) >= {"checked_at", "gpus", "candidates",
                                       "recommendations", "benchmarked"}, out)
    check("... checked_at is the clock it ran at", out["checked_at"] == T0)
    check("... a candidate with no real size in the listing is not judged",
          all(c["ref"] != "acme/NoSize-GGUF" for c in out["candidates"]),
          out["candidates"])
    check("... and the answer says how many were left out, so the gap is explained",
          out["skipped_no_size"] == 1, out.get("skipped_no_size"))
    check("... two judged candidates", len(out["candidates"]) == 2,
          out["candidates"])
    first = out["candidates"][0]
    check("a candidate carries exactly the contract fields",
          set(first) == {"ref", "name", "family", "params_b", "quant", "size_gb",
                         "context_tokens", "licence", "provider", "fit",
                         "source_url", "why",
                         "vram_need_gb", "fit_pooled", "pooled_vram_gb",
                         "capabilities", "released_at"},
          sorted(first))
    check("... its fit is one of the three words",
          first["fit"] in ("fits", "tight", "no"), first["fit"])
    check("... the licence the catalogue reports is carried, nothing invented",
          first["licence"] == "apache-2.0", first["licence"])
    check("... a candidate whose catalogue row has no licence says null, not a guess",
          {c["ref"]: c["licence"] for c in out["candidates"]}.get("tiny:1b", "missing")
          is None, out["candidates"])
    check("... no candidate carries a SHA-256 the catalogue cannot report",
          all("sha256" not in c and "sha_256" not in c for c in out["candidates"]),
          out["candidates"])
    check("... its size, parameter count and context came through",
          first["ref"] == "acme/NewModel-GGUF" and first["size_gb"] == 4.0
          and first["params_b"] == 8.0 and first["context_tokens"] == 131072,
          first)
    check("... its source is the public page and its why quotes the estimate",
          first["source_url"] == "https://huggingface.co/acme/NewModel-GGUF"
          and "estimated" in first["why"], first)
    check("the check really ran the catalogue pass once", calls == [1], calls)
    check("... and it cached the answer on disk", path.is_file())
    saved = json.loads(path.read_text(encoding="utf-8"))
    check("... with the same candidate refs in the store",
          [c["ref"] for c in saved["candidates"]] == [c["ref"] for c in out["candidates"]],
          saved.get("candidates"))

    again = M.recommendations_view(path=path, gpus=GPUS)
    check("a later GET reads the cached check without touching the network",
          again["checked_at"] == T0 and len(again["candidates"]) == 2
          and again["candidates"] == out["candidates"], again)


def t_the_filter_fields_are_the_catalogue_s_own_and_never_guessed():
    """The Brain's model filter bar reads these five fields (Q4, 2026-11-07).

    Each comes from the catalogue row, and each is ABSENT rather than guessed
    when the row does not carry it: a capability the row's tags never mention,
    a date the listing never gave, a pooled fit with no measured cards. The
    owner's two hardware-fit questions ("fits one card" vs "fits the cards
    together") are both answered, from the same 85%/100% bands."""
    path = fresh("filters")
    code, out = M.check_models(path=path, gpus=GPUS, discover=lambda: list(MODELS),
                               estimate=lambda m: 6000, clock=lambda: T0)
    check("the filtered check answers 200", code == 200, out)
    first = out["candidates"][0]
    check("the estimated need is carried in GB, from the same estimate the fit used",
          first["vram_need_gb"] == round(6000 / 1024.0, 2), first.get("vram_need_gb"))
    check("the fit is also answered for all the cards pooled",
          first["fit_pooled"] in ("fits", "tight", "no"), first.get("fit_pooled"))
    check("... and the measured cards' sum is carried, so the pooled words can be checked",
          first["pooled_vram_gb"] == 20.0, first.get("pooled_vram_gb"))
    check("the capability tags are the row's own words, in the owner's fixed order",
          first["capabilities"] == ["vision", "tools", "coding"], first.get("capabilities"))
    check("the catalogue's own date is carried, as seconds",
          first["released_at"] == 1_780_000_000, first.get("released_at"))
    check("a row whose tags mention no capability carries none, never a guess",
          {c["ref"]: c["capabilities"] for c in out["candidates"]}["tiny:1b"] == [],
          out["candidates"])
    check("a row the listing gave no date carries None, never the check's clock",
          {c["ref"]: c["released_at"] for c in out["candidates"]}["tiny:1b"] is None,
          out["candidates"])

    big = {"ref": "acme/Big-GGUF", "source": "huggingface",
           "params": 24_000_000_000, "bytes_": 15 * 2 ** 30,   # weights 15 GB, need 16.6 GB: > one card, < the 20 GB pool
           "context": 32768, "tags": ["license:apache-2.0"]}
    path2 = fresh("pooled")
    code2, out2 = M.check_models(path=path2, gpus=GPUS, discover=lambda: [big],
                                 estimate=lambda m: 17_000, clock=lambda: T0)
    check("a model too big for one card is still judged against the pool",
          code2 == 200 and out2["candidates"], out2)
    row = out2["candidates"][0]
    check("... it does not fit one card", row["fit"] == "no", row["fit"])
    check("... but it fits the cards together, so the pooled word says so",
          row["fit_pooled"] == "fits", row["fit_pooled"])
    check("... and the why says it, in the same words the filter uses",
          "fits pooled" in row["why"], row["why"])

    # A row written by an older check has no new fields at all.
    old = {"checked_at": T0, "gpus": GPUS, "skipped_no_size": 0,
           "benchmarked": {},
           "candidates": [{"ref": "old:1b", "name": "old", "family": "old",
                           "params_b": 1.0, "quant": "Q4_K_M", "size_gb": 1.0,
                           "context_tokens": 8192, "licence": None,
                           "provider": "Ollama's library", "fit": "fits",
                           "source_url": "https://ollama.com/library/old",
                           "why": ""}]}
    path3 = fresh("old-store")
    path3.write_text(json.dumps(old), encoding="utf-8")
    row = M.recommendations_view(path=path3, gpus=GPUS)["candidates"][0]
    check("an older cached row still reads, and its new fields are honestly absent",
          row["vram_need_gb"] is None and row["fit_pooled"] is None
          and row["pooled_vram_gb"] is None and row["capabilities"] == []
          and row["released_at"] is None, row)


def t_the_recommender_panel_is_carried_and_omitted_honestly():
    """Lane 3's hardware-aware recommender reaches the Brain through this GET
    (Wave-9 Lane 2b, 2026-11-07): carried as `recommender`, and OMITTED rather
    than faked when the module is not installed.

    The module is imported lazily in `_recommender_panel` and called only there;
    the loader is injectable so both halves are proved without a second import
    path. No new route, no card, no download."""
    import jarvis_model_recommender as REC
    fixture = {"hardware": {"cards": [{"name": "test card", "total_gib": 12.0}],
                            "card_count": 1, "vram_total_gib": 12.0,
                            "largest_card_gib": 12.0, "ram_gib": 32.0,
                            "cpu": "test cpu", "detected": True,
                            "words": "the test PC's one sentence"},
               "tier": {"id": "single_12_16gb", "label": "One 12-16 GB card",
                        "words": "one 12-16 GB card: the everyday model fits"},
               "rows": [{"model": "qwen3.5:9b", "label": "Qwen 9B",
                         "params": "9B", "quant": "Q4_K_M",
                         "capabilities": ["tools"],
                         "fit": "fits_1_card", "vram_needed_gib": 6.0,
                         "context_gib": 16.0,
                         "provenance": "measured_this_pc",
                         "provenance_label": "MEASURED ON THIS PC (41.0 tok/s, 0% spill)",
                         "measured": {"decode_tps": 41.0, "spill_bytes": 0,
                                      "on_card_percent": 100,
                                      "at": 1761700000, "suite": "speed"},
                         "downgrade_warning": "",
                         "why": "it fits on one card", "measured_note": ""}],
               "not_shown": 2, "notes": ["nothing has been benchmarked yet"],
               "generated_at": 1761700000, "words": "the test PC's one sentence"}
    calls = []
    real = REC.panel

    def fake_panel(**kwargs):
        calls.append(kwargs)
        return dict(fixture)

    try:
        REC.panel = fake_panel
        path = fresh("recommender")
        out = M.recommendations_view(path=path, gpus=GPUS)
    finally:
        REC.panel = real
    check("the GET answer carries the recommender panel when the module is here",
          isinstance(out.get("recommender"), dict), list(out))
    check("... it is the panel() answer, unchanged",
          out.get("recommender") == fixture, out.get("recommender"))
    check("... and it was asked for exactly once, with no arguments",
          calls == [{}], calls)
    check("... the six older keys are untouched beside it",
          out["candidates"] == [] and out["gpus"] == GPUS, out)

    def absent(name):
        raise ImportError(name + " is not installed here")

    path2 = fresh("no-recommender")
    out2 = M.recommendations_view(path=path2, gpus=GPUS,
                                  recommender_loader=absent)
    check("an absent recommender module OMITS the key, it is never invented",
          "recommender" not in out2, sorted(out2))
    check("... and the rest of the answer is exactly as before",
          set(out2) == {"checked_at", "gpus", "candidates", "skipped_no_size",
                        "recommendations", "benchmarked"}, sorted(out2))


def t_check_refuses_when_no_card_was_measured_and_does_no_lookup():
    path = fresh("no-gpu")
    code, out = M.check_models(path=path, gpus=[], discover=boom)
    check("check with no measured card is 503, not a guess", code == 503)
    check("... the contract's keys are still present",
          set(out) >= {"checked_at", "gpus", "candidates", "recommendations",
                       "benchmarked"}, sorted(out))
    check("... and it says why", "graphics card" in out["error"], out["error"])
    check("... no store was written", not path.exists())


def t_check_refuses_honestly_without_the_catalogue_module():
    missing = fresh("missing")
    code, out = M.check_models(
        path=missing, gpus=GPUS,
        discover=lambda: (_ for _ in ()).throw(
            M.DiscoveryUnavailable("the model catalogue module is not here")))
    check("a missing catalogue module is a plain 503 that names it",
          code == 503 and "model catalogue" in out["error"], out)
    empty = fresh("empty")
    code, out = M.check_models(path=empty, gpus=GPUS, discover=lambda: [])
    check("a catalogue pass that returns nothing is a 503, not a cached empty check",
          code == 503 and "returned no models" in out["error"] and not empty.exists(),
          out)


def t_the_check_answer_has_no_fit_claim_without_an_estimate():
    path = fresh("no-estimate")
    code, out = M.check_models(path=path, gpus=GPUS, discover=lambda: list(MODELS),
                               estimate=lambda m: None, clock=lambda: T0)
    check("with no estimate every measured-size candidate is still listed",
          code == 200 and len(out["candidates"]) == 2, out)
    check("... and none of them is called fitting",
          all(c["fit"] == "no" and "no fit is claimed" in c["why"]
              for c in out["candidates"]), out["candidates"])


def estimate_from_catalogue_size(model):
    """A stand-in for `jarvis_models.estimate_vram_mb` in the one property that
    matters here: the need is the model's own download (its weights) plus the
    runtime floor, so it scales with the size. A constant cannot do that."""
    size = M._real_size_gb(M._model_fields(model))
    return size * 1024.0 + 1500.0 if size else None


def t_a_candidate_with_no_real_size_is_never_a_fits_row():
    """THE 2026-10-28 FIELD TEST, reproduced: an absent `bytes_` became 0.0 in
    `jarvis_models.Model.as_dict()`, so a 27B row reached the answer as
    "size 0.00 GB" with a FITS label and "estimated to need about 1.5 GB" -
    the estimator's runtime floor with no weights in it."""
    path = fresh("field-no-size")
    models = [
        {"ref": "JonathanColetti/Qwen3.8-27B-Uncensored-GGUF",
         "source": "huggingface", "bytes_": None, "size_gb": 0.0,
         "context": 32768},
        {"ref": "spark:4b", "source": "ollama", "size_gb": 0.0},
        {"ref": "Qwen/Qwen3-27B-GGUF", "source": "huggingface",
         "bytes_": 16 * 2 ** 30},
    ]
    code, out = M.check_models(path=path, gpus=GPUS,
                               discover=lambda: list(models),
                               estimate=lambda m: 1502, clock=lambda: T0)
    check("a catalogue row with no real size is not in the answer",
          code == 200 and [c["ref"] for c in out["candidates"]]
          == ["Qwen/Qwen3-27B-GGUF"], out["candidates"])
    check("... the count of rows not judged is on the answer",
          out["skipped_no_size"] == 2, out.get("skipped_no_size"))
    check("... no row quotes a 0.00 GB size or a 1.5 GB need",
          all("size 0.00 GB" not in c["why"] and "1.5 GB" not in c["why"]
              for c in out["candidates"]), [c["why"] for c in out["candidates"]])
    seen = M.recommendations_view(path=path, gpus=GPUS)
    check("... and a later read keeps the count, so the panel can explain it",
          seen["skipped_no_size"] == 2, seen.get("skipped_no_size"))


def t_a_27b_candidate_with_a_real_size_gets_a_proportional_estimate():
    path = fresh("real-size")
    models = [
        {"ref": "big:27b", "source": "ollama", "bytes_": 16 * 2 ** 30},
        {"ref": "small:4b", "source": "ollama", "bytes_": 2 * 2 ** 30},
    ]
    code, out = M.check_models(path=path, gpus=GPUS,
                               discover=lambda: list(models),
                               estimate=estimate_from_catalogue_size,
                               clock=lambda: T0)
    rows = {c["ref"]: c for c in out["candidates"]}
    big, small = rows["big:27b"], rows["small:4b"]
    check("a 27B candidate with a real 16 GB size is not described as needing 1.5 GB",
          big["size_gb"] == 16.0 and "1.5 GB" not in big["why"], big)
    check("... its need is proportional to its own size, and called an estimate",
          "estimated to need about 17.5 GB" in big["why"], big["why"])
    check("... a 27B model is not called a fit for a 12 GB card",
          big["fit"] == "no", big["fit"])
    check("a 4B candidate gets its own smaller need, not the 27B's",
          "estimated to need about 3.5 GB" in small["why"]
          and small["fit"] == "fits", small)


def t_an_estimate_below_the_download_is_not_a_fit_claim():
    path = fresh("floor-estimate")
    code, out = M.check_models(
        path=path, gpus=GPUS,
        discover=lambda: [{"ref": "big:27b", "source": "ollama",
                           "bytes_": 16 * 2 ** 30}],
        estimate=lambda m: 1502, clock=lambda: T0)   # the field test's floor
    row = out["candidates"][0]
    check("an estimate smaller than the weights it must hold is not used",
          "1.5 GB" not in row["why"]
          and "could not be estimated" in row["why"], row["why"])
    check("... so it carries no fit claim", row["fit"] == "no", row["fit"])


def t_a_catalogue_with_no_real_sizes_says_so_and_shows_nothing():
    """The honest end of the same rule: if the pass genuinely reports no sizes,
    the answer is an empty, explained list - never a fabricated row."""
    path = fresh("all-no-size")
    models = [
        {"ref": "a:27b", "source": "ollama", "size_gb": 0.0},
        {"ref": "b:8b", "source": "ollama", "bytes_": None},
    ]
    code, out = M.check_models(path=path, gpus=GPUS,
                               discover=lambda: list(models),
                               estimate=lambda m: 1502, clock=lambda: T0)
    check("a pass where no row reports a size answers with no candidates",
          code == 200 and out["candidates"] == []
          and out["skipped_no_size"] == 2, out)
    check("... and no size or need is invented to fill the list",
          out["candidates"] == [] and "error" not in out, out)
    seen = M.recommendations_view(path=path, gpus=GPUS)
    check("... the read answer keeps the empty list and the count",
          seen["candidates"] == [] and seen["skipped_no_size"] == 2, seen)


def t_every_rows_provider_words_name_its_link_host():
    path = fresh("providers")
    models = [
        {"ref": "acme/NewModel-GGUF", "source": "huggingface", "size_gb": 4.0},
        {"ref": "qwen3:8b", "source": "ollama", "size_gb": 5.0},
    ]
    code, out = M.check_models(path=path, gpus=GPUS,
                               discover=lambda: list(models),
                               estimate=lambda m: 6000, clock=lambda: T0)
    rows = {c["ref"]: c for c in out["candidates"]}
    hf, ollama = rows["acme/NewModel-GGUF"], rows["qwen3:8b"]
    check("a Hugging Face row says Hugging Face and links to huggingface.co",
          hf["provider"] == "Hugging Face"
          and urlsplit(hf["source_url"]).hostname == "huggingface.co", hf)
    check("an Ollama row says Ollama's library and links to ollama.com",
          ollama["provider"] == "Ollama's library"
          and urlsplit(ollama["source_url"]).hostname == "ollama.com", ollama)
    check("... no row says Hugging Face over an ollama.com link, or the reverse",
          all(((c["provider"] == "Ollama's library")
               == (urlsplit(c["source_url"]).hostname == "ollama.com"))
              and ((c["provider"] == "Hugging Face")
                   == (urlsplit(c["source_url"]).hostname == "huggingface.co"))
              for c in out["candidates"]), out["candidates"])


# --------------------------------------------------------------------------
#   POST benchmark: installed only, stored, bounded
# --------------------------------------------------------------------------

def t_benchmark_refuses_an_uninstalled_model_before_measuring():
    path = fresh("bench-uninstalled")
    calls = []
    code, out = M.run_benchmark(
        "qwen3.5:9b", store_path_=path,
        installed=lambda: ["other:1b"],
        measure=lambda ref: calls.append(ref) or {"ok": True, "tokens_per_s": 9.9})
    check("an uninstalled ref is 409", code == 409, (code, out))
    check("... the refusal says it is not installed and names the install card",
          "not installed" in out["error"] and "/api/models/install" in out["error"],
          out)
    check("... and nothing was measured", calls == [] and not path.exists())


def t_benchmark_measures_stores_and_returns_the_measurement():
    path = fresh("bench-good")
    code, out = M.run_benchmark(
        "qwen3.5:9b", store_path_=path,
        installed=lambda: ["qwen3.5:9b"],
        measure=lambda ref: {"ok": True, "tokens_per_s": 52.5, "probes": 1},
        ps=lambda: {"models": [{"name": "qwen3.5:9b", "vram_mb": 9216}]},
        geometry=lambda ref: {"train_context": 196608},
        clock=lambda: T0)
    check("an installed model is measured", code == 200 and out["ok"] is True,
          (code, out))
    check("... the answer carries rate, video memory, context and time",
          out["tokens_per_s"] == 52.5 and out["vram_gb"] == 9.0
          and out["context_tokens"] == 196608 and out["measured_at"] == T0, out)
    check("... it says the raw row is in the speed record",
          "speed.jsonl" in out["note"], out["note"])
    saved = json.loads(path.read_text(encoding="utf-8"))
    check("... and the store has exactly the contract's four fields per ref",
          saved["benchmarked"]["qwen3.5:9b"] == {
              "tokens_per_s": 52.5, "vram_gb": 9.0,
              "context_tokens": 196608, "measured_at": T0},
          saved.get("benchmarked"))
    seen = M.recommendations_view(path=path, gpus=GPUS)
    check("a later GET reports the measurement", seen["benchmarked"]["qwen3.5:9b"]
          == saved["benchmarked"]["qwen3.5:9b"])


def t_benchmark_stores_nothing_when_it_cannot_measure():
    path = fresh("bench-fail")
    code, out = M.run_benchmark(
        "qwen3.5:9b", store_path_=path, installed=lambda: ["qwen3.5:9b"],
        measure=lambda ref: {"ok": False, "note": "Ollama answered, but without "
                                                  "timing numbers."})
    check("a model that will not give timings is 503 with its own sentence",
          code == 503 and "without timing numbers" in out["error"], out)
    check("... and nothing was stored", not path.exists())
    code, out = M.run_benchmark(
        "qwen3.5:9b", store_path_=path, installed=lambda: ["qwen3.5:9b"],
        measure=lambda ref: (_ for _ in ()).throw(RuntimeError("boom")))
    check("a measurement that raises is 503 and stores nothing",
          code == 503 and "RuntimeError" in out["error"] and not path.exists(), out)
    code, out = M.run_benchmark("not a ref!", store_path_=path, installed=boom)
    check("a ref that is not a model name is 400 before any Ollama call",
          code == 400 and "model ref" in out["error"], out)
    # The shipped seam answers [] for "Ollama is down" AND "you do not have it";
    # /api/ps says which, so a down Ollama is 503 (cannot tell), not 409.
    code, out = M.run_benchmark(
        "qwen3.5:9b", store_path_=path,
        installed=lambda: [],
        ps=lambda: {"available": False, "status": "unknown"})
    check("with Ollama down the refusal says it cannot tell, and is 503",
          code == 503 and "did not answer" in out["error"], (code, out))


# --------------------------------------------------------------------------
#   Recommendations: measured numbers only
# --------------------------------------------------------------------------

def t_a_recommendation_cites_the_measured_numbers_and_nothing_else():
    bench = {
        "cur:9b": {"tokens_per_s": 40.0, "vram_gb": 9.5,
                   "context_tokens": 32768, "measured_at": T0},
        "cand:4b": {"tokens_per_s": 60.0, "vram_gb": 5.0,
                    "context_tokens": 32768, "measured_at": T0 + 10},
        "unmeasured:99b": {"vram_gb": 1.0, "context_tokens": 262144,
                           "measured_at": T0},          # no rate
    }
    recs = M.preset_recommendations(presets=[row()], gpus=GPUS, benchmarked=bench)
    check("one preset is recommended", len(recs) == 1, recs)
    rec = recs[0]
    check("... the recommendation names the preset row, its changes and evidence",
          set(rec) == {"preset", "changes", "evidence"} and rec["preset"] == "x",
          rec)
    check("... exactly one change, and it is the model field",
          len(rec["changes"]) == 1 and rec["changes"][0]["row"] == "model",
          rec["changes"])
    change = rec["changes"][0]
    check("... from the current measured model to the faster measured one",
          change["from"] == "cur:9b" and change["to"] == "cand:4b", change)
    why = change["why"]
    check("... and the sentence quotes the measured rate for both models",
          "60.0 tokens/s" in why and "40.0 for cur:9b" in why, why)
    check("... the measured video memory for the candidate and the card",
          "5.0 GB" in why and "12.0 GB" in why, why)
    check("... a model with no measured rate is never chosen, however it looks",
          "unmeasured:99b" not in json.dumps(rec), rec)
    check("... the evidence names the benchmark store and both hardware docs",
          all(s in rec["evidence"] for s in (
              "model-recommendations.json", "speed.jsonl",
              "docs/MEASURED-2026-10-05-owner-pc.md",
              "docs/MODEL-TOPOLOGY.md")), rec["evidence"])
    check("... and says no estimate justifies a preset change",
          "No estimate" in rec["evidence"], rec["evidence"])


def t_no_change_is_recommended_without_both_sides_measured():
    bench = {"cand:4b": {"tokens_per_s": 90.0, "vram_gb": 4.0,
                         "context_tokens": 65536, "measured_at": T0}}
    check("a candidate alone is not a comparison",
          M.preset_recommendations(presets=[row()], gpus=GPUS,
                                   benchmarked=bench) == [])
    bench = {"cur:9b": {"tokens_per_s": 40.0, "vram_gb": 9.5,
                        "context_tokens": 32768, "measured_at": T0},
             "cand:4b": {"tokens_per_s": 90.0, "context_tokens": 65536,
                         "measured_at": T0}}         # no video memory
    check("a candidate with no measured video memory cannot be shown to fit",
          M.preset_recommendations(presets=[row()], gpus=GPUS,
                                   benchmarked=bench) == [])
    bench = {"cur:9b": {"tokens_per_s": 40.0, "vram_gb": 9.5,
                        "context_tokens": 32768, "measured_at": T0},
             "cand:4b": {"tokens_per_s": 90.0, "vram_gb": 4.0,
                         "measured_at": T0}}         # no context
    check("a candidate with no measured context cannot be shown to keep the window",
          M.preset_recommendations(presets=[row()], gpus=GPUS,
                                   benchmarked=bench) == [])


def t_a_faster_model_that_would_shrink_the_window_is_not_recommended():
    bench = {"cur:9b": {"tokens_per_s": 40.0, "vram_gb": 9.5,
                        "context_tokens": 196608, "measured_at": T0},
             "fast:4b": {"tokens_per_s": 90.0, "vram_gb": 4.0,
                         "context_tokens": 32768, "measured_at": T0}}
    check("a 32k model is not offered to a 196k preset",
          M.preset_recommendations(
              presets=[row(context=196608)], gpus=GPUS, benchmarked=bench) == [])
    small = row(id="fast", model="cur:9b", lane="coding", context=16384)
    check("... but the same model IS offered to a 16k preset",
          [r["preset"] for r in M.preset_recommendations(
              presets=[small], gpus=GPUS, benchmarked=bench)] == ["fast"])


def t_a_gain_below_the_bar_is_not_worth_a_download():
    bench = {"cur:9b": {"tokens_per_s": 40.0, "vram_gb": 9.5,
                        "context_tokens": 32768, "measured_at": T0},
             "barely:4b": {"tokens_per_s": 41.0, "vram_gb": 4.0,
                           "context_tokens": 32768, "measured_at": T0}}
    check("a 2.5% gain is under the 5% bar",
          M.preset_recommendations(presets=[row()], gpus=GPUS,
                                   benchmarked=bench) == [])


def t_the_context_a_model_reports_corrects_a_preset_that_asks_for_more():
    bench = {"cur:9b": {"tokens_per_s": 40.0, "vram_gb": 9.5,
                        "context_tokens": 8192, "measured_at": T0}}
    recs = M.preset_recommendations(presets=[row(context=16384)],
                                    gpus=GPUS, benchmarked=bench)
    check("a preset asking for more tokens than the model has is corrected",
          len(recs) == 1 and recs[0]["changes"][0]["row"] == "context", recs)
    change = recs[0]["changes"][0]
    check("... from the preset's claim to the measured maximum",
          change["from"] == 16384 and change["to"] == 8192
          and "8,192" in change["why"], change)


def t_a_model_too_big_for_its_lane_moves_to_the_card_that_can_hold_it():
    # Deliberately the OTHER way round from the owner's PC, so the rule is
    # shown to follow the measured sizes rather than a hard-coded 2060/2080.
    gpus = [{"name": "small card", "vram_gb": 8.0, "role": "main"},
            {"name": "big card", "vram_gb": 12.0, "role": "coding"}]
    bench = {"cur:9b": {"tokens_per_s": 40.0, "vram_gb": 9.5,
                        "context_tokens": 32768, "measured_at": T0}}
    recs = M.preset_recommendations(presets=[row()], gpus=gpus, benchmarked=bench)
    check("a 9.5 GB model does not stay on a measured 8 GB card",
          len(recs) == 1 and recs[0]["changes"][0]["row"] == "lane", recs)
    change = recs[0]["changes"][0]
    check("... it is moved to the measured card that holds it, and the why says why",
          change["to"] == "coding" and "9.5 GB" in change["why"]
          and "8.0 GB" in change["why"] and "12.0 GB" in change["why"], change)


def t_pending_and_heavy_presets_are_never_recommended():
    bench = {"cur:9b": {"tokens_per_s": 40.0, "vram_gb": 9.5,
                        "context_tokens": 32768, "measured_at": T0},
             "cand:4b": {"tokens_per_s": 90.0, "vram_gb": 4.0,
                         "context_tokens": 65536, "measured_at": T0}}
    rows = [row(id="pending", pending=True), row(id="heavy", heavy_mode=True)]
    check("a pending or heavy-mode preset gets no recommendation",
          M.preset_recommendations(presets=rows, gpus=GPUS,
                                   benchmarked=bench) == [])


def t_the_real_preset_rows_are_what_is_read():
    bench = {
        "qwen3.5:9b": {"tokens_per_s": 60.0, "vram_gb": 6.0,
                       "context_tokens": 196608, "measured_at": T0},
        "qwen3.5:4b": {"tokens_per_s": 50.0, "vram_gb": 3.0,
                       "context_tokens": 32768, "measured_at": T0},
    }
    recs = M.preset_recommendations(gpus=GPUS, benchmarked=bench)  # real P.PRESETS
    check("the real table is read, and its ids are what comes back",
          recs and all(r["preset"] in P.PRESET_IDS for r in recs),
          [r["preset"] for r in recs])
    fast = next((r for r in recs if r["preset"] == "fast"), None)
    check("... and it is the only Fast change proposed here",
          fast is not None
          and fast["changes"][0]["row"] == "model"
          and fast["changes"][0]["to"] == "qwen3.5:9b", fast)


# --------------------------------------------------------------------------
#   The owner's opinion: deterministic, no invented data
# --------------------------------------------------------------------------

def t_the_opinion_rules_are_deterministic():
    cases = [("keep these as they are", "keep"),
             ("leave it alone", "keep"),
             ("prefer less video memory", "lower"),
             ("smaller and cheaper please", "lower"),
             ("make it faster", "raise"),
             ("something with more speed", "raise"),
             ("better quality please", "quality"),
             ("the smarter option", "quality"),
             ("hmm, not sure", "note"),
             ("", "note")]
    for text, want in cases:
        check(f"opinion {text!r} reads as {want}",
              M.classify_opinion(text) == want, M.classify_opinion(text))


def t_keep_suppresses_the_model_and_lane_change_but_not_a_context_correction():
    path = fresh("opinion-keep")
    bench = {"cur:9b": {"tokens_per_s": 40.0, "vram_gb": 9.5,
                        "context_tokens": 8192, "measured_at": T0},
             "cand:4b": {"tokens_per_s": 90.0, "vram_gb": 4.0,
                         "context_tokens": 32768, "measured_at": T0}}
    M.save_store({**M._empty_store(), "benchmarked": bench}, path)
    code, out = M.record_opinion("keep them", store_path_=path, gpus=GPUS,
                                 presets=[row()], clock=lambda: T0)
    check("the opinion is recorded and answered", code == 200 and out["stored"], out)
    check("... its rule is keep and the words are kept",
          out["opinion"]["rule"] == "keep" and out["opinion"]["text"] == "keep them",
          out["opinion"])
    rows = out["recommendations"]
    check("... the faster model is NOT recommended any more",
          all(c["row"] != "model" for r in rows for c in r["changes"]), rows)
    check("... the measured context correction survives, because it is a fact",
          any(c["row"] == "context" for r in rows for c in r["changes"]), rows)
    view = M.recommendations_view(path=path, gpus=GPUS, presets=[row()])
    check("... and a later GET applies the same opinion",
          view["recommendations"] == rows, view["recommendations"])


def t_raise_lowers_the_bar_and_lower_prefers_a_smaller_footprint():
    base = {
        "cur:9b": {"tokens_per_s": 40.0, "vram_gb": 9.5,
                   "context_tokens": 32768, "measured_at": T0},
        "barely:9b": {"tokens_per_s": 41.0, "vram_gb": 5.0,
                      "context_tokens": 32768, "measured_at": T0},
    }
    default = M.preset_recommendations(presets=[row()], gpus=GPUS,
                                       benchmarked=base)
    check("by default a 2.5% gain is not recommended", default == [], default)
    raise_rule = M.preset_recommendations(
        presets=[row()], gpus=GPUS, benchmarked=base,
        opinion={"rule": "raise", "text": "faster", "at": T0})
    check("... 'raise' takes any measured gain",
          len(raise_rule) == 1 and raise_rule[0]["changes"][0]["to"] == "barely:9b",
          raise_rule)

    lower_bench = {
        "cur:9b": {"tokens_per_s": 60.0, "vram_gb": 9.5,
                   "context_tokens": 32768, "measured_at": T0},
        "small:7b": {"tokens_per_s": 58.0, "vram_gb": 4.0,
                     "context_tokens": 32768, "measured_at": T0},
        "big:14b": {"tokens_per_s": 70.0, "vram_gb": 8.0,
                    "context_tokens": 32768, "measured_at": T0},
    }
    default = M.preset_recommendations(presets=[row()], gpus=GPUS,
                                       benchmarked=lower_bench)
    check("by default the fastest candidate wins",
          default and default[0]["changes"][0]["to"] == "big:14b", default)
    lower = M.preset_recommendations(
        presets=[row()], gpus=GPUS, benchmarked=lower_bench,
        opinion={"rule": "lower", "text": "less memory", "at": T0})
    check("... 'lower' prefers the smaller measured footprint",
          lower and lower[0]["changes"][0]["to"] == "small:7b", lower)
    too_slow = {"cur:9b": {"tokens_per_s": 60.0, "vram_gb": 9.5,
                           "context_tokens": 32768, "measured_at": T0},
                "slow:3b": {"tokens_per_s": 20.0, "vram_gb": 2.0,
                            "context_tokens": 32768, "measured_at": T0}}
    check("... but a much slower model is not 'lower', it is worse",
          M.preset_recommendations(
              presets=[row()], gpus=GPUS, benchmarked=too_slow,
              opinion={"rule": "lower", "text": "less memory", "at": T0}) == [])


def t_quality_uses_the_only_measured_capability_figure_and_says_so():
    bench = {
        "cur:9b": {"tokens_per_s": 40.0, "vram_gb": 9.5,
                   "context_tokens": 32768, "measured_at": T0},
        "fast:4b": {"tokens_per_s": 60.0, "vram_gb": 7.0,
                    "context_tokens": 32768, "measured_at": T0},
        "long:9b": {"tokens_per_s": 50.0, "vram_gb": 9.0,
                    "context_tokens": 131072, "measured_at": T0},
    }
    recs = M.preset_recommendations(
        presets=[row()], gpus=GPUS, benchmarked=bench,
        opinion={"rule": "quality", "text": "better", "at": T0})
    check("... with 'quality' the longest measured context is preferred",
          recs and recs[0]["changes"][0]["to"] == "long:9b", recs)
    check("... and the evidence says the rule was applied, not invented data",
          "the quality rule" in recs[0]["evidence"], recs[0]["evidence"])


def t_an_unknown_opinion_is_recorded_and_changes_nothing():
    path = fresh("opinion-note")
    bench = {"cur:9b": {"tokens_per_s": 40.0, "vram_gb": 9.5,
                        "context_tokens": 32768, "measured_at": T0},
             "cand:4b": {"tokens_per_s": 90.0, "vram_gb": 4.0,
                         "context_tokens": 32768, "measured_at": T0}}
    M.save_store({**M._empty_store(), "benchmarked": bench}, path)
    before = M.preset_recommendations(presets=[row()], gpus=GPUS, benchmarked=bench)
    code, out = M.record_opinion("not sure what to say", store_path_=path,
                                 gpus=GPUS, presets=[row()], clock=lambda: T0)
    check("an unrecognised note is stored, not thrown away",
          code == 200 and out["opinion"]["rule"] == "note", out)
    check("... and the default ranking is unchanged",
          out["recommendations"] == before, out["recommendations"])
    check("... an empty note is a 400 and writes nothing",
          M.record_opinion("   ", store_path_=path)[0] == 400)
    check("... the history keeps the note",
          M.load_store(path)["opinions"][-1]["text"] == "not sure what to say")


# --------------------------------------------------------------------------
#   The wiring: seven routes, PC only but for two reads
# --------------------------------------------------------------------------

class FakeHandler:
    def __init__(self, path, body=b"{}", peer="127.0.0.1", local="127.0.0.1"):
        self.path, self._body = path, body
        self.client_address = (peer, 5555)
        self.connection = SimpleNamespace(getsockname=lambda: (local, 8765))
        self.sent, self.calls, self.body_reads = [], [], 0

    def _send(self, code, payload):
        self.sent.append((code, payload))
        return code  # the routes return it, exactly like the HUD's own _send

    def do_GET(self):
        self.calls.append(("GET", self.path))
        return -1

    def do_POST(self):
        self.calls.append(("POST", self.path))
        return -1


def wired(**kw):
    cls = type("H", (FakeHandler,), {})
    body = kw.pop("body", b"{}")
    reads = {"n": 0}

    def read_body(handler):
        reads["n"] += 1
        return body

    M.install(
        cls, origin_ok=kw.get("origin_ok", lambda h: True),
        token_ok=kw.get("token_ok", lambda h: True),
        read_body=read_body,
        from_this_pc=kw.get("from_this_pc", lambda peer, local: peer == "127.0.0.1"))
    return cls, reads


def t_the_routes_are_pc_only_before_the_body_is_read():
    cls, reads = wired(body=b'{"ref": "cur:9b"}')
    phone = cls("/api/models/check", peer="100.64.0.9")
    phone.do_POST()          # a refusal is SENT, so the wrapper returns None
    check("a phone request is 403 with the PC-only sentence",
          phone.sent == [(403, {"ok": False, "error": M.DESKTOP_ONLY_REFUSAL})],
          phone.sent)
    check("... and the body was never read", reads["n"] == 0, reads)
    phone_get = cls("/api/models/recommendations", peer="100.64.0.9")
    phone_get.do_GET()
    check("... the read route is PC-only too",
          phone_get.sent and phone_get.sent[0][0] == 403, phone_get.sent)

    h = cls("/api/models/check", peer="100.64.0.9")
    h.do_POST()
    check("... /api/models/check (the Hugging Face lookup) is PC-only for a phone",
          h.sent and h.sent[0][0] == 403, h.sent)

    cls, _ = wired(origin_ok=lambda h: False)
    h = cls("/api/models/recommendations")
    h.do_GET()
    check("the server's own origin check runs first",
          h.sent and h.sent[0][0] == 403
          and "cross-origin" in h.sent[0][1]["error"], h.sent)
    cls, _ = wired(token_ok=lambda h: False)
    h = cls("/api/models/recommendations")
    h.do_GET()
    check("... and its token check", h.sent and h.sent[0][0] == 401, h.sent)


def t_the_phone_may_ask_for_preset_suggestions_and_a_benchmark():
    """2026-12-12, later: the preset suggestions, the owner's opinion on them
    and a benchmark of an installed model answer a paired phone too. They list
    no model this PC does not already have; the two routes that do stay PC-only."""
    check("PHONE_POSTS is exactly the three",
          set(M.PHONE_POSTS) == {M.PATH_BENCHMARK, M.PATH_PRESET_RECOMMEND, M.PATH_OPINION},
          M.PHONE_POSTS)
    check("... the Hugging Face check is not among them",
          M.PATH_CHECK not in M.PHONE_POSTS and M.PATH_CHECK not in M.PHONE_READABLE,
          M.PHONE_POSTS)
    check("... nor the advisor's recommendations read",
          M.PATH_RECOMMENDATIONS not in M.PHONE_READABLE, M.PHONE_READABLE)
    saved = (M.presets_only, M.record_opinion, M.run_benchmark)
    M.presets_only = lambda: (200, {"ok": True, "recommendations": []})
    M.record_opinion = lambda text: (200, {"opinion": {"text": text}, "recommendations": []})
    M.run_benchmark = lambda ref: (409, {"ok": False, "error": "not installed: " + str(ref)})
    try:
        cls, reads = wired(body=b'{"ref": "cur:9b", "text": "keep these"}')
        h = cls("/api/presets/recommend", peer="100.64.0.9")
        h.do_POST()
        check("a phone asks for the preset suggestions",
              h.sent == [(200, {"ok": True, "recommendations": []})], h.sent)
        h = cls("/api/presets/recommend/opinion", peer="100.64.0.9")
        h.do_POST()
        check("... and gives its opinion",
              h.sent and h.sent[0][0] == 200
              and h.sent[0][1]["opinion"]["text"] == "keep these", h.sent)
        h = cls("/api/models/benchmark", peer="100.64.0.9")
        h.do_POST()
        check("... and a benchmark reaches the same installed-only check (409)",
              h.sent and h.sent[0][0] == 409 and "cur:9b" in h.sent[0][1]["error"], h.sent)
        cls, _ = wired(token_ok=lambda h: False)
        h = cls("/api/presets/recommend", peer="100.64.0.9")
        h.do_POST()
        check("... the token check still runs first for the phone",
              h.sent and h.sent[0][0] == 401, h.sent)
    finally:
        M.presets_only, M.record_opinion, M.run_benchmark = saved


def t_the_phone_may_read_what_is_loaded_and_what_was_measured():
    """2026-12-12: the phone is the owner's main app, so the two READS that
    list no model the PC does not already have answer a paired phone too. The
    server's own origin and token checks still run first."""
    check("PHONE_READABLE is exactly the two reads",
          set(M.PHONE_READABLE) == {M.PATH_RESOURCES, M.PATH_MEASURED},
          M.PHONE_READABLE)
    check("... and holds no POST route",
          not set(M.PHONE_READABLE) & set(M.POST_PATHS), M.PHONE_READABLE)
    saved = (M.resources_view, M.measured_view)
    M.resources_view = lambda: {"available": True, "words": ["loaded"]}
    M.measured_view = lambda: {"available": True, "words": ["measured"]}
    try:
        cls, reads = wired()
        h = cls("/api/models/resources", peer="100.64.0.9")
        h.do_GET()
        check("a phone reads /api/models/resources",
              h.sent == [(200, {"available": True, "words": ["loaded"]})], h.sent)
        h = cls("/api/models/measured", peer="100.64.0.9")
        h.do_GET()
        check("a phone reads /api/models/measured",
              h.sent == [(200, {"available": True, "words": ["measured"]})], h.sent)
        check("... and no body was read for either", reads["n"] == 0, reads)
        cls, _ = wired(token_ok=lambda h: False)
        h = cls("/api/models/resources", peer="100.64.0.9")
        h.do_GET()
        check("... but only with the server's own token",
              h.sent and h.sent[0][0] == 401, h.sent)
        cls, _ = wired(origin_ok=lambda h: False)
        h = cls("/api/models/measured", peer="100.64.0.9")
        h.do_GET()
        check("... and its own origin check",
              h.sent and h.sent[0][0] == 403, h.sent)
    finally:
        M.resources_view, M.measured_view = saved


def t_the_routes_dispatch_and_everything_else_is_untouched():
    saved = (M.check_models, M.run_benchmark, M.record_opinion, M.presets_only,
             M.recommendations_view, M.resources_view, M.measured_view)
    seen = {}

    def fake(name, answer):
        def call(*a, **k):
            seen[name] = (a, k)
            return 200, {"ok": True, "route": name}
        return call

    M.check_models = fake("check", None)
    M.run_benchmark = fake("benchmark", None)
    M.record_opinion = fake("opinion", None)
    M.presets_only = fake("presets", None)
    M.recommendations_view = fake("recommendations", None)
    M.resources_view = fake("resources", None)
    M.measured_view = fake("measured", None)
    try:
        cls, _ = wired(body=b'{"ref": "cur:9b"}')
        h = cls("/api/models/benchmark")
        check("POST /api/models/benchmark passes the ref through",
              h.do_POST() == 200 and seen["benchmark"][0] == ("cur:9b",),
              seen.get("benchmark"))
        cls, _ = wired(body=b'{"text": "keep it"}')
        h = cls("/api/presets/recommend/opinion")
        check("POST /api/presets/recommend/opinion passes the words through",
              h.do_POST() == 200 and seen["opinion"][0] == ("keep it",),
              seen.get("opinion"))
        cls, _ = wired()
        h = cls("/api/models/check"); h.do_POST()
        check("POST /api/models/check reaches check_models", "check" in seen)
        h = cls("/api/presets/recommend"); h.do_POST()
        check("POST /api/presets/recommend reaches presets_only", "presets" in seen)
        h = cls("/api/models/recommendations"); h.do_GET()
        check("GET reaches the read answer", "recommendations" in seen)
        h = cls("/api/models/resources"); h.do_GET()
        check("GET /api/models/resources reaches the loaded-now read",
              "resources" in seen, seen)
        check("... and it is a GET route, never a write",
              M.PATH_RESOURCES in M.GET_PATHS
              and M.PATH_RESOURCES not in M.POST_PATHS)
        h = cls("/api/models/measured"); h.do_GET()
        check("GET /api/models/measured reaches the measured-results read",
              "measured" in seen, seen)
        check("... and that is a GET route, never a write",
              M.PATH_MEASURED in M.GET_PATHS
              and M.PATH_MEASURED not in M.POST_PATHS)
        h = cls("/api/approve"); h.do_POST()
        check("another POST route still goes to the original handler",
              h.calls == [("POST", "/api/approve")] and "check" not in h.sent,
              h.calls)
        h = cls("/api/work"); h.do_GET()
        check("... and another GET route too",
              h.calls == [("GET", "/api/work")], h.calls)
        cls, _ = wired(body=b"not json")
        h = cls("/api/models/check")
        check("a body that is not JSON is 400", h.do_POST() == 400, h.sent)
        cls, _ = wired(body=b"[]")
        h = cls("/api/presets/recommend")
        check("a body that is not an object is 400", h.do_POST() == 400, h.sent)
    finally:
        (M.check_models, M.run_benchmark, M.record_opinion, M.presets_only,
         M.recommendations_view, M.resources_view, M.measured_view) = saved
    check("install() advertises itself and is safe to call twice",
          "recommendations" in M.install(FakeHandler,
                                         origin_ok=lambda h: True,
                                         token_ok=lambda h: True,
                                         read_body=lambda h: b"{}")
          and "already on" in M.install(FakeHandler, origin_ok=lambda h: True,
                                        token_ok=lambda h: True,
                                        read_body=lambda h: b"{}"))


# --------------------------------------------------------------------------
#   The acts stay on the EXISTING carded routes
# --------------------------------------------------------------------------

def t_this_module_holds_no_download_and_no_apply():
    import ast
    src = (HERE / "jarvis_model_recommendations.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    imported, called = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            owner = getattr(node.func.value, "id", "")
            called.add(f"{owner}.{node.func.attr}")
    check("no download, apply, switch or gate call in the module's code",
          not (called & {"jarvis_models.install", "MM.install",
                         "jarvis_presets.apply_preset", "jarvis_models.switch_to",
                         "jarvis_gate.check"}),
          sorted(called))
    check("... and no second HTTP stack or subprocess",
          not any(m.startswith("urllib.request") or m == "subprocess"
                  for m in imported), sorted(imported))
    check("the install route recommendation points at is the existing card",
          M.INSTALL_ROUTE == "/api/models/install", M.INSTALL_ROUTE)
    check("the apply route recommendation points at is the existing card",
          M.APPLY_ROUTE == P.APPLY_PATH == "/api/work/apply", M.APPLY_ROUTE)
    check("neither existing route has a handler in this module",
          M.INSTALL_ROUTE not in M.GET_PATHS + M.POST_PATHS
          and M.APPLY_ROUTE not in M.GET_PATHS + M.POST_PATHS)
    check("the seven routes are exactly the contract's",
          M.GET_PATHS == (M.PATH_RECOMMENDATIONS, M.PATH_RESOURCES,
                          M.PATH_MEASURED)
          and M.POST_PATHS == ("/api/models/check", "/api/models/benchmark",
                               "/api/presets/recommend",
                               "/api/presets/recommend/opinion"),
          (M.GET_PATHS, M.POST_PATHS))
    def facts(path):
        """A module's string literals and the attribute calls it makes, through
        `ast` - structural facts, not a pin on the text: renaming the code
        around a route cannot make this red, and removing the route cannot
        leave it green."""
        import ast
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        strings = {node.value for node in ast.walk(tree)
                   if isinstance(node, ast.Constant) and isinstance(node.value, str)}
        calls = {f"{getattr(node.func.value, 'id', '?')}.{node.func.attr}"
                 for node in ast.walk(tree)
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)}
        return strings, calls

    hud_strings, hud_calls = facts(HERE.parent / "jarvis-backend" / "jarvis_hud.py")
    check("the published base still names the EXISTING install route and calls it",
          "/api/models/install" in hud_strings
          and bool({"MM.install", "jarvis_models.install"} & hud_calls),
          sorted(c for c in hud_calls if c.endswith(".install")))
    check("the EXISTING preset apply card is untouched",
          P.APPLY_PATH == "/api/work/apply"
          and P.SWITCH_ROUTE == "/api/models/switch"
          and callable(P.apply_preset), (P.APPLY_PATH, P.SWITCH_ROUTE))


# --------------------------------------------------------------------------
#   The store is defensive
# --------------------------------------------------------------------------

def t_a_damaged_store_reads_as_empty():
    path = TMP / "damaged.json"
    path.write_text("{not json", encoding="utf-8")
    doc = M.load_store(path)
    check("unreadable JSON reads as an empty store", doc["checked_at"] is None
          and doc["candidates"] == [] and doc["benchmarked"] == {}, doc)
    path.write_text(json.dumps({
        "checked_at": "yesterday",
        "skipped_no_size": 3,
        "candidates": [{"ref": "ok:1b", "fit": "sideways", "size_gb": 4.0,
                        "source_url": "https://ollama.com/library/ok"},
                       {"ref": "ghost:27b", "fit": "fits", "size_gb": 0.0,
                        "source_url": "https://huggingface.co/x/ghost"},
                       {"not": "a candidate"}, 7],
        "benchmarked": {"a:1b": {"tokens_per_s": 20, "vram_gb": 3},
                        "b:1b": {"vram_gb": 4},
                        "c:1b": "nonsense"},
        "opinions": [{"text": "keep", "rule": "keep", "at": 1}, {"nope": 1}],
    }), encoding="utf-8")
    doc = M.load_store(path)
    check("a non-numeric checked_at is dropped, not shown", doc["checked_at"] is None)
    check("a bad fit word becomes 'no' and junk candidates are dropped",
          [c["ref"] for c in doc["candidates"]] == ["ok:1b"]
          and doc["candidates"][0]["fit"] == "no", doc["candidates"])
    check("... a stored row with no real size is dropped rather than shown as 0.00 GB",
          all(c["ref"] != "ghost:27b" for c in doc["candidates"]), doc["candidates"])
    check("... a pre-provider store still names the host its link goes to",
          doc["candidates"][0]["provider"] == "Ollama's library",
          doc["candidates"][0])
    check("... and the count of models not judged is kept, including a legacy row",
          doc["skipped_no_size"] == 4, doc.get("skipped_no_size"))
    M.save_store(doc, path)
    check("... and a saved, already-cleaned store does not count the legacy row twice",
          M.load_store(path)["skipped_no_size"] == 4, M.load_store(path))
    check("a benchmark with no measured rate is not a benchmark",
          list(doc["benchmarked"]) == ["a:1b"], doc["benchmarked"])
    check("a malformed opinion is dropped",
          [o["text"] for o in doc["opinions"]] == ["keep"], doc["opinions"])
    check("the atomic write leaves no .tmp behind",
          M.save_store(M._empty_store(), path) is None
          and not path.with_suffix(".json.tmp").exists())


# --------------------------------------------------------------------------

def main() -> int:
    for fn in (
        t_the_cards_are_mapped_to_the_preset_lanes_and_intake_is_honest,
        t_every_card_nvidia_smi_reports_is_in_the_measured_list,
        t_the_read_answer_is_the_contract_shape_and_touches_no_network,
        t_the_check_caches_candidates_and_never_downloads,
        t_the_filter_fields_are_the_catalogue_s_own_and_never_guessed,
        t_the_recommender_panel_is_carried_and_omitted_honestly,
        t_check_refuses_when_no_card_was_measured_and_does_no_lookup,
        t_check_refuses_honestly_without_the_catalogue_module,
        t_the_check_answer_has_no_fit_claim_without_an_estimate,
        t_a_candidate_with_no_real_size_is_never_a_fits_row,
        t_a_27b_candidate_with_a_real_size_gets_a_proportional_estimate,
        t_an_estimate_below_the_download_is_not_a_fit_claim,
        t_a_catalogue_with_no_real_sizes_says_so_and_shows_nothing,
        t_every_rows_provider_words_name_its_link_host,
        t_benchmark_refuses_an_uninstalled_model_before_measuring,
        t_benchmark_measures_stores_and_returns_the_measurement,
        t_benchmark_stores_nothing_when_it_cannot_measure,
        t_a_recommendation_cites_the_measured_numbers_and_nothing_else,
        t_no_change_is_recommended_without_both_sides_measured,
        t_a_faster_model_that_would_shrink_the_window_is_not_recommended,
        t_a_gain_below_the_bar_is_not_worth_a_download,
        t_the_context_a_model_reports_corrects_a_preset_that_asks_for_more,
        t_a_model_too_big_for_its_lane_moves_to_the_card_that_can_hold_it,
        t_pending_and_heavy_presets_are_never_recommended,
        t_the_real_preset_rows_are_what_is_read,
        t_the_opinion_rules_are_deterministic,
        t_keep_suppresses_the_model_and_lane_change_but_not_a_context_correction,
        t_raise_lowers_the_bar_and_lower_prefers_a_smaller_footprint,
        t_quality_uses_the_only_measured_capability_figure_and_says_so,
        t_an_unknown_opinion_is_recorded_and_changes_nothing,
        t_the_routes_are_pc_only_before_the_body_is_read,
        t_the_phone_may_read_what_is_loaded_and_what_was_measured,
        t_the_phone_may_ask_for_preset_suggestions_and_a_benchmark,
        t_the_routes_dispatch_and_everything_else_is_untouched,
        t_this_module_holds_no_download_and_no_apply,
        t_a_damaged_store_reads_as_empty,
    ):
        fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
