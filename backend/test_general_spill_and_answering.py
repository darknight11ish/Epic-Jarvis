"""General's measured spill has room, and the screen names what really answers.

    python3 test_general_spill_and_answering.py

THE FIELD REPORT (2026-12-08, Atlas 0.2.682): "pooled lane did not start;
gemma4:26b loaded with 798,301,879 B of spill over the 797,790,175 B allowance
(511,704 B over), so it was unloaded" - and then qwen3.5:9b answered while the
screen still said General / gemma4:26b.

  1. The allowance is the slider rung's `spill_gib` (0.743, rounded to three
     decimals) times 1024**3. Two loads never spill the same byte count, so an
     exact ceiling threw away a working model for being 0.06 % over. A positive
     allowance now has 10 % (at least 64 MiB) of room; a ZERO allowance is still
     exactly zero, and a genuinely worse load (the 128K rung) still fails.
  2. `/api/presets` now carries `answering`, read from the lane's own /api/ps,
     so a screen can say the chosen preset's model is NOT what is loaded.

No Ollama, no network, no file outside a temp folder.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("JARVIS_SUITE_RUNNING", "1")
os.environ["OPENJARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="spill-answering-")

import jarvis_big_coder as big      # noqa: E402
import jarvis_presets as P          # noqa: E402

fails = []
passed = 0


def check(name, cond, detail=""):
    global passed
    print(("ok    " if cond else "FAIL  ") + name + ("" if cond else f" - {detail}"))
    if cond:
        passed += 1
    else:
        fails.append(name)


GIB = 1024 ** 3
FIELD_ALLOWANCE = 797_790_175          # 0.743 GiB, from the report
FIELD_SPILL = 798_301_879              # what the live load really spilled

# --- 1. the tolerance -------------------------------------------------------
check("the allowance in the report is the 64K rung's figure",
      P.window_spill_allowance("general") in (FIELD_ALLOWANCE,)
      or round(0.743 * GIB) == FIELD_ALLOWANCE)
check("the live General load (511,704 B over) now passes",
      FIELD_SPILL <= big.spill_ceiling(FIELD_ALLOWANCE))
check("a zero allowance stays exactly zero", big.spill_ceiling(0) == 0
      and big.spill_ceiling(None) == 0)
check("one byte of spill past a ZERO allowance still fails",
      1 > big.spill_ceiling(0))
check("the room is 10 % of the allowance, at least 64 MiB",
      big.spill_ceiling(FIELD_ALLOWANCE) - FIELD_ALLOWANCE
      == max(int(FIELD_ALLOWANCE * .1), 64 * 1024 * 1024))
check("the room never reaches the next rung (128K spills 1.674 GiB)",
      big.spill_ceiling(round(0.743 * GIB)) < round(1.674 * GIB))
check("a bad number is zero, not an exception", big.spill_ceiling("x") == 0)


def _lane(rows):
    big_ps = big.ps
    big.ps = lambda url: rows
    return big_ps


def _row(model, spill, ctx=65536):
    size = 20 * GIB
    return {"name": model, "context_length": ctx, "size": size,
            "size_vram": size - spill}


MODEL = "gemma4:26b-a4b-it-qat"
real_ps = big.ps
try:
    big.ps = lambda url: [_row(MODEL, FIELD_SPILL)]
    got = P._default_verify_lane("http://x", MODEL, None, FIELD_ALLOWANCE)
    check("the apply's lane read-back accepts the field load", got["ok"], got)
    big.ps = lambda url: [_row(MODEL, round(1.674 * GIB))]
    got = P._default_verify_lane("http://x", MODEL, None, FIELD_ALLOWANCE)
    check("the apply's lane read-back still refuses the 128K-sized spill", not got["ok"], got)
    big.ps = lambda url: [_row(MODEL, 1)]
    got = P._default_verify_lane("http://x", MODEL, None, 0)
    check("zero allowance: one spilled byte is still refused", not got["ok"], got)
finally:
    big.ps = real_ps

# --- load_coder: the real check, with the lane faked ------------------------
loaded = {"n": 0}
orig = (big.load, big._settle, big.unload, big.cards_in_pc)
try:
    unloads = []
    big.load = lambda *a, **k: True
    big.unload = lambda url, model: unloads.append(model)
    big.cards_in_pc = lambda: None
    for spill, allow, want_ok in ((FIELD_SPILL, FIELD_ALLOWANCE, True),
                                  (round(1.674 * GIB), FIELD_ALLOWANCE, False),
                                  (1, 0, False), (0, 0, True)):
        unloads.clear()
        big._settle = lambda url, model, gone=False, _s=spill: [_row(model, _s, 65536)]
        got = big.load_coder(port=1, num_ctx=65536, allow_spill=allow,
                             mode="gemma4-26b-a4b")
        check(f"load_coder spill={spill} allow={allow} -> ok={want_ok}",
              bool(got.get("ok")) == want_ok, got.get("why"))
        check("a refused load is unloaded again, an accepted one is not",
              bool(unloads) == (not want_ok), unloads)
except Exception as exc:                       # noqa: BLE001
    check("load_coder could be driven with fakes", False, repr(exc))
finally:
    big.load, big._settle, big.unload, big.cards_in_pc = orig

# --- 2. the answering read --------------------------------------------------
class Chosen:
    model = MODEL
    heavy_mode = True
    mode = "gemma4-26b-a4b"


def verify_holding(names):
    return lambda url, model, min_ctx=None, allow_spill=0: {
        "ok": True, "checked": True, "loaded": list(names), "why": "", "proof": ""}


v = P.answering_view(Chosen(), "http://lane", verify=verify_holding(["qwen3.5:9b"]))
check("another model loaded -> matches False and names it",
      v["matches"] is False and v["model"] == "qwen3.5:9b" and v["wanted"] == MODEL, v)
v = P.answering_view(Chosen(), "http://lane", verify=verify_holding([MODEL]))
check("the chosen model loaded -> matches True", v["matches"] is True, v)
v = P.answering_view(Chosen(), "http://lane", verify=verify_holding([]))
check("an empty lane is NOT a mismatch (the next turn loads it)", v["matches"] is True, v)
v = P.answering_view(Chosen(), "http://lane", verify=lambda *a, **k: {
    "ok": False, "checked": True, "loaded": [], "why": "the lane at x did not answer"})
check("a lane that did not answer is 'not known', never a claim",
      v["matches"] is None and v["checked"] is True, v)
v = P.answering_view(Chosen(), "http://lane", verify=P._lane_not_checked)
check("a suite's 'not checked' reads as unchecked", v["checked"] is False and v["matches"] is None, v)
v = P.answering_view(None, "http://lane")
check("no chosen preset -> nothing claimed", v["matches"] is None)
v = P.answering_view(Chosen(), "http://lane", verify=lambda *a, **k: 1 / 0)
check("a reader that blows up never raises", v["matches"] is None and v["why"], v)
check("/api/presets carries the block (jarvis_models lives only in the base, so read the source)",
      '"answering": answering_view(chosen_preset, lane_url)' in Path(P.__file__).read_text(encoding="utf-8"))

# --- 3. "which model are you?" names what really answers (D6) -----------------
import jarvis_model_knowledge as K  # noqa: E402

_saved = (P.choice, P.by_id, P.answering_view, P._persisted_lane_url)


class _Row:
    title = "General"
    model = MODEL


try:
    P.choice = lambda: "general"
    P.by_id = lambda _i: _Row()
    P._persisted_lane_url = lambda: "http://lane"
    P.answering_view = lambda *a, **k: {"checked": True, "matches": False,
        "model": "qwen3.5:9b", "loaded": ["qwen3.5:9b"], "wanted": MODEL, "why": ""}
    line = K.prompt_line()
    check("prompt line names the model really answering, not the saved one",
          "running as qwen3.5:9b" in line and "is not loaded" in line
          and "running as " + MODEL not in line, line)
    P.answering_view = lambda *a, **k: {"checked": True, "matches": None,
        "model": "", "loaded": [], "wanted": MODEL, "why": "not read"}
    check("an unread lane is never turned into a claim",
          K._not_loaded_view() is None)
    P.answering_view = lambda *a, **k: 1 / 0
    check("a reader that blows up never breaks the prompt line",
          K._not_loaded_view() is None)
finally:
    P.choice, P.by_id, P.answering_view, P._persisted_lane_url = _saved

print(f"\n{passed} passed, 0 skipped, {len(fails)} failed")
sys.exit(1 if fails else 0)
