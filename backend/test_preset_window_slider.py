"""The speed-vs-window slider's backend, hermetic (no Ollama, no owner files).

    python3 backend/test_preset_window_slider.py

General (Gemma 26B) has measured window stops (32K / 64K / 128K, the owner's own
run of tools/measure_model_ctx.py on 2026-12-01). This proves:

  * the default is 64K and a fresh PC with no file loads at it;
  * the stops are the measured table and nothing else - a size that was not
    measured is refused BEFORE anything is saved or loaded;
  * a hand-edited file naming an unmeasured size is ignored, never loaded;
  * the lane's mode row and the lane read-back's spill allowance follow the
    chosen stop's own measurement;
  * the apply body saves the stop, then applies; a refusal applies nothing;
  * a pooled lane already holding the model at another window is ended first,
    so the new window really loads; a failure to end it refuses in words;
  * presets with no slider are untouched.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import jarvis_presets as P  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def main() -> int:
    tmp = pathlib.Path(tempfile.mkdtemp())
    P._config_dir = lambda: tmp  # noqa: SLF001
    GIB = 1024 ** 3

    check("a fresh PC loads General at 64K", P.chosen_window("general") == 65536)
    check("the stops are 32K, 64K and 128K, each with its measured spill",
          [(r["ctx"], r["spill_gib"]) for r in P.window_rungs("general")]
          == [(32768, 0.681), (65536, 0.743), (131072, 1.674)])
    check("a preset with no slider has no stops and keeps its own window",
          P.window_rungs("medical") == () and P.chosen_window("medical") is None
          and P._window_of(P.by_id("medical")) == P.by_id("medical").context)

    code, body = P.set_window("general", 100000)
    check("a size that was not measured is refused and says what was",
          code == 400 and "not measured" in body["error"] and "65,536" in body["error"], body)
    check("... and nothing was saved", not (tmp / P.WINDOW_FILE).exists())
    code, body = P.set_window("medical", 32768)
    check("a preset with no slider is refused in words", code == 400 and "no window slider" in body["error"], body)
    code, body = P.set_window("general", "lots")
    check("a non-number is refused", code == 400, body)

    code, body = P.set_window("general", 131072)
    check("a measured stop is saved", code == 200 and body["changed"] and body["context"] == 131072, body)
    check("... and read back as the chosen window", P.chosen_window("general") == 131072)
    row = [m for m in P.pooled_modes() if m["key"] == "gemma4-26b-a4b"][0]
    check("the lane's mode row follows the stop (window and its own spill)",
          row["num_ctx"] == 131072 and row["spill_allowance"] == round(1.674 * GIB), row)
    check("the lane read-back's allowance is that stop's measured spill",
          P._preset_spill_allowance(P.by_id("general")) == round(1.674 * GIB))
    code, body = P.set_window("general", 131072)
    check("saving the same stop again changes nothing", code == 200 and body["changed"] is False, body)

    (tmp / P.WINDOW_FILE).write_text(json.dumps({"general": 999999}), encoding="utf-8")
    check("a hand-edited unmeasured size is ignored, the default loads",
          P.chosen_window("general") == 65536)
    (tmp / P.WINDOW_FILE).write_text("not json", encoding="utf-8")
    check("a broken file falls back to the default, never raises", P.chosen_window("general") == 65536)

    v = P.by_id("general").view()["windows"]
    check("the view gives both apps the stops, the chosen one and the default",
          v["chosen"] == 65536 and v["default"] == 65536 and len(v["rungs"]) == 3
          and all("words" in r and "recall" in r for r in v["rungs"]), v)
    check("a preset with no slider has windows = None", P.by_id("medical").view()["windows"] is None)

    # the apply body
    applied = []
    real = P.apply_preset
    P.apply_preset = lambda pid, **kw: (applied.append((pid, kw)) or (200, {"ok": True}))
    try:
        P._apply_body({"preset": "general", "context": 32768}, owner_ui=True)
        check("the apply body saves the stop, then applies the preset",
              P.chosen_window("general") == 32768 and applied and applied[-1][0] == "general")
        applied.clear()
        code, body = P._apply_body({"preset": "general", "context": 77777}, owner_ui=True)
        check("an unmeasured size applies NOTHING", code == 400 and not applied, (code, body))
        P._apply_body({"preset": "general"}, owner_ui=True)
        check("no context in the body keeps the saved stop", P.chosen_window("general") == 32768)
    finally:
        P.apply_preset = real

    # ending a lane that holds the model at another window
    P.set_window("general", 65536)
    import jarvis_model_lanes as L
    stops = []
    real_state = L.pooled_state
    L.pooled_state = lambda **kw: {"row": {"name": "x"}, "context_length": 32768, "url": "u"}
    starts = []
    try:
        code, body = P.apply_preset(
            "general", owner_ui=True,
            stop_pooled=lambda: (stops.append(1) or {"ran": True, "ok": True}),
            start_lane=lambda lane, **kw: (starts.append(kw) or (500, {"ok": False, "error": "stop here"})),
            read_choice=lambda: None, write_choice=lambda *_: True,
            active_url=lambda: "http://127.0.0.1:11436", set_active_url=lambda *_: True,
            rollback_model=lambda *_: True)
        check("a lane holding the model at 32K is ended before a 64K start", stops == [1] and starts, (stops, starts))
        stops.clear()
        code, body = P.apply_preset(
            "general", owner_ui=True,
            stop_pooled=lambda: {"ran": True, "ok": False, "reason": "busy"},
            start_lane=lambda lane, **kw: (starts.append("started") or (500, {})),
            read_choice=lambda: None, write_choice=lambda *_: True,
            active_url=lambda: "x", set_active_url=lambda *_: True,
            rollback_model=lambda *_: True)
        check("if it cannot be ended the apply refuses in words and starts nothing",
              code == 503 and "32,768" in body["error"] and "started" not in starts, (code, body))
        L.pooled_state = lambda **kw: {"row": {"name": "x"}, "context_length": 65536, "url": "u"}
        stops.clear()
        P.apply_preset("general", owner_ui=True,
                       stop_pooled=lambda: (stops.append(1) or {"ran": True, "ok": True}),
                       start_lane=lambda lane, **kw: (500, {"ok": False}),
                       read_choice=lambda: None, write_choice=lambda *_: True,
                       active_url=lambda: "x", set_active_url=lambda *_: True,
                       rollback_model=lambda *_: True)
        check("a lane already at the chosen window is NOT ended", stops == [])
    finally:
        L.pooled_state = real_state

    # Pictures and General Uncensored (added 2026-12-02): their stops are the
    # owner's own measured rows, their defaults are the windows they always
    # shipped at, and the lane's mode row follows the chosen stop.
    check("Pictures has the measured stops 32K / 48K / 64K / 128K / 256K, default 48K",
          [(r["ctx"], r["spill_gib"]) for r in P.window_rungs("pictures")]
          == [(32768, 0.0), (49152, 0.0), (65536, 0.0), (131072, 0.0), (262144, 0.0)]
          and P.chosen_window("pictures") == 49152)
    check("Uncensored has the measured stops 32K / 48K, default 32K",
          [(r["ctx"], r["spill_gib"]) for r in P.window_rungs("general_uncensored")]
          == [(32768, 0.0), (49152, 0.0)]
          and P.chosen_window("general_uncensored") == 32768)
    (tmp / P.WINDOW_FILE).unlink()
    rows = {m["key"]: m for m in P.pooled_modes()}
    check("with no file, both lane rows keep the window they always had",
          rows["gemma4-12b"]["num_ctx"] == 49152 and rows["general-uncensored"]["num_ctx"] == 32768
          and rows["gemma4-12b"]["spill_allowance"] == 0 and rows["general-uncensored"]["spill_allowance"] == 0)
    code, body = P.set_window("pictures", 262144)
    check("Pictures 256K is saved", code == 200 and body["context"] == 262144, body)
    code, body = P.set_window("pictures", 196608)
    check("Pictures 192K was measured but is not a stop, so it is refused", code == 400, body)
    code, body = P.set_window("general_uncensored", 98304)
    check("Uncensored 96K belonged to the old model and is now refused", code == 400, body)
    code, body = P.set_window("general_uncensored", 49152)
    check("Uncensored 48K is saved", code == 200 and body["context"] == 49152, body)
    rows = {m["key"]: m for m in P.pooled_modes()}
    check("the Pictures lane row follows its stop and allows no spill",
          rows["gemma4-12b"]["num_ctx"] == 262144 and rows["gemma4-12b"]["spill_allowance"] == 0, rows["gemma4-12b"])
    check("the Uncensored lane row follows its stop and allows no spill",
          rows["general-uncensored"]["num_ctx"] == 49152
          and rows["general-uncensored"]["spill_allowance"] == 0, rows["general-uncensored"])
    check("one preset's stop never moves another's",
          P.chosen_window("general") == 65536 and P.chosen_window("medical") is None)
    check("the views carry the stops to both apps",
          P.by_id("pictures").view()["windows"]["chosen"] == 262144
          and len(P.by_id("general_uncensored").view()["windows"]["rungs"]) == 2)
    check("the Uncensored text no longer says larger windows are not offered",
          "above 32,768 tokens is not offered" not in P.by_id("general_uncensored").what)
    (tmp / P.WINDOW_FILE).unlink()

    # Coding (added 2026-12-02): stops 32K / 48K / 64K / 96K / 128K, default the
    # 49,152 it always used, reached through both mode lookups.
    import jarvis_big_coder as B
    import jarvis_model_lanes as L
    check("Coding (Gemma 4 26B since 2026-12-21) has General's stops 32K / 64K / 128K, default 32K",
          [r["ctx"] for r in P.window_rungs("coding")] == [32768, 65536, 131072]
          and P.chosen_window("coding") == 32768)
    check("with no file, the coder's own mode lookups still answer 49,152 and the preset's row 32,768",
          B.mode_profile("coding").num_ctx == 49152 and L.pooled_profile("coding")["num_ctx"] == 49152
          and L.pooled_profile("coding-gemma4")["num_ctx"] == 32768)
    code, body = P.set_window("coding", 131072)
    check("Coding 128K is saved", code == 200 and body["context"] == 131072, body)
    check("the Coding preset's lane row follows the chosen window; the coder's own mode does not move",
          L.pooled_profile("coding-gemma4")["num_ctx"] == 131072
          and B.mode_profile("coding").num_ctx == 49152 and L.pooled_profile("coding")["num_ctx"] == 49152)
    check("the other big-coder modes do not move",
          B.mode_profile("deep_think").num_ctx == 32768 and B.mode_profile("creative").num_ctx == 32768)
    code, body = P.set_window("coding", 196608)
    check("Coding 192K is not a stop and is refused", code == 400, body)
    check("a hand-edited unmeasured Coding size is ignored",
          (tmp / P.WINDOW_FILE).write_text(json.dumps({"coding": 150000}), encoding="utf-8") is not None
          and P.chosen_window("coding") == 32768 and B.mode_profile("coding").num_ctx == 49152)
    (tmp / P.WINDOW_FILE).unlink()

    print("\n%d failure(s)" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
