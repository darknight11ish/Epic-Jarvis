"""test_live_ready.py - "Is Live ready?" and the Live delay numbers
(the Atlas Live research plan's step 1, 2026-12-13).

    python3 backend/test_live_ready.py

What it proves, with every part of the PC replaced by a plain stand-in:

  1. READY: every check passes -> ready, seven rows in a fixed order, each in
     plain words.
  2. WHAT BLOCKS: no voice print, no speech to text, no voice, no model ->
     not ready. A model that is not loaded, Standby and a waiting card are
     reported but do NOT block: they only slow or pause the first answer.
  3. FAIL CLOSED: a check that throws is `ok: None` with plain words, and a
     blocking one that could not run keeps `ready` false.
  4. READ-ONLY: asking changes nothing in the Live engine (no session, no
     tick side effect).
  5. THE ROUTE: GET ?view=ready and ?view=timings answer; an unknown view is
     a 400; no view is the ordinary status.
  6. TIMINGS: only `source=live` rows, numbers only.
  7. The base twin matches.
"""
from __future__ import annotations

import sys
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tools"))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("jarvis_live.py")

if "jarvis_framework" not in sys.modules:
    fw = types.ModuleType("jarvis_framework")
    fw.CONFIG_DIR = HERE
    fw.LOG_DIR = HERE
    fw.load_framework = lambda: {}
    fw.audit_log = lambda event, detail=None, **k: None
    fw.action_tier = lambda action: "ask"
    sys.modules["jarvis_framework"] = fw

import jarvis_live as L  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def good(**over):
    """Stand-ins for a PC where everything is there and loaded."""
    kw = dict(voice_ready=lambda d: None,
              untrained_ok=lambda d: False,
              speech=lambda: {"stt_available": True, "tts_available": True},
              model_choice=lambda: {"model": "gemma4:26b", "available": True},
              loaded=lambda url: {"gemma4:26b:latest"},
              power=lambda: "active",
              cards=lambda: [])
    kw.update(over)
    return kw


def row(out, key):
    return next(r for r in out["checks"] if r["check"] == key)


def boom(*a, **k):
    raise RuntimeError("cannot ask")


def t_all_good_is_ready():
    out = L.readiness("phone", **good())
    check("everything there -> ready", out["ready"] is True, out)
    check("the device is named", out["device"] == "phone", out)
    check("seven checks, in the fixed order",
          [r["check"] for r in out["checks"]] == list(L.READY_CHECKS), out["checks"])
    check("every check passed, each with its plain good words",
          all(r["ok"] is True and r["words"] == L.READY_WORDS[r["check"]][0]
              for r in out["checks"]), out["checks"])
    check("a ':latest' name counts as the same model",
          row(out, "model_loaded")["ok"] is True)
    check("an unknown device is read as the desktop",
          L.readiness("toaster", **good())["device"] == "desktop")


def t_blocking_checks_block():
    for key, over in (("voice", {"voice_ready": lambda d: L.NEEDS_VOICE}),
                      ("speech_to_text", {"speech": lambda: {"stt_available": False,
                                                             "tts_available": True}}),
                      ("voice_out", {"speech": lambda: {"stt_available": True,
                                                        "tts_available": False}}),
                      ("model", {"model_choice": lambda: {"model": "x", "available": False}})):
        out = L.readiness("desktop", **good(**over))
        check(f"{key} missing -> not ready", out["ready"] is False, out)
        check(f"{key} missing -> its row says why in plain words",
              row(out, key)["ok"] is False
              and row(out, key)["words"] == L.READY_WORDS[key][1], row(out, key))


def t_slow_things_do_not_block():
    out = L.readiness("desktop", **good(loaded=lambda url: {"qwen3.5:9b"},
                                        power=lambda: "standby",
                                        cards=lambda: [{"id": "c1"}]))
    check("not loaded, Standby and a waiting card still read as ready", out["ready"] is True, out)
    for key in ("model_loaded", "power", "cards"):
        check(f"{key} is reported as not ok, with its words",
              row(out, key)["ok"] is False and row(out, key)["blocks"] is False
              and row(out, key)["words"] == L.READY_WORDS[key][1], row(out, key))


def t_fail_closed():
    out = L.readiness("desktop", **good(voice_ready=boom, speech=boom, model_choice=boom,
                                        loaded=boom, power=boom, cards=boom))
    check("nothing could be asked -> not ready", out["ready"] is False, out)
    check("every row is 'could not check', never a pass",
          all(r["ok"] is None and r["words"] == L.READY_UNKNOWN for r in out["checks"]),
          out["checks"])
    out = L.readiness("desktop", **good(loaded=lambda url: None))
    check("Ollama not answering /api/ps: loaded is unknown, still ready",
          out["ready"] is True and row(out, "model_loaded")["ok"] is None, out)


def t_read_only():
    eng = L._reset_for_tests()
    before = eng.status()
    L.readiness("desktop", **good())
    L.live_timings([])
    check("asking changes nothing in the Live engine", eng.status() == before,
          (before, eng.status()))


def t_route_views():
    old = L.readiness
    L.readiness = lambda device="desktop", **k: {"ready": True, "device": device, "checks": []}
    try:
        code, out = L.handle_get("view=ready&device=phone")
        check("?view=ready answers 200 with the device", code == 200 and out["device"] == "phone",
              (code, out))
        code, out = L.handle_get("view=timings")
        check("?view=timings answers 200", code == 200 and "summary" in out, (code, out))
        code, out = L.handle_get("view=nope")
        check("an unknown view is a 400", code == 400, (code, out))
        L._reset_for_tests()
        code, out = L.handle_get("")
        check("no view is the ordinary status", code == 200 and "on" in out, (code, out))
    finally:
        L.readiness = old


def t_timings_are_live_only():
    rows = [{"source": "live", "stt_ms": 200.0, "total_ms": 2500.0},
            {"source": "wake_word", "stt_ms": 900.0, "total_ms": 9000.0},
            {"source": "live", "stt_ms": 240.0, "total_ms": 3100.0}]
    out = L.live_timings(rows)
    check("only the two Live turns are counted", out["turns"] == 2, out)
    try:
        import jarvis_voice_flow  # noqa: F401
        stt = next((s for s in out["summary"] if s["step"] == "stt_ms"), None)
        check("the summary is over Live turns only", stt is not None and stt["worst_ms"] == 240.0,
              out["summary"])
    except Exception:
        print("SKIP the summary needs jarvis_voice_flow beside this file")
    check("a row holds numbers, never words",
          all(v is None or isinstance(v, (int, float)) or k in ("source", "mic")
              for r in out["rows"] for k, v in r.items()), out["rows"])


def t_base_twin():
    a = (HERE / "jarvis_live.py").read_bytes()
    b = (REPO / "jarvis-backend" / "jarvis_live.py").read_bytes()
    check("jarvis-backend/jarvis_live.py matches backend/jarvis_live.py", a == b)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn) and fn.__module__ == "__main__":
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
