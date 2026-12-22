"""test_live_speed_settings.py - two Settings rows for how fast Atlas Live
answers (2026-12-12): "How long Live waits for you to finish talking"
(`[live].max_pause_ms`) and "Make Atlas's voice on a graphics card"
(`[voice].tts_provider`).

    python -B backend/test_live_speed_settings.py

What it proves:
  * both rows are in the one limits table, drawn by both apps;
  * the pause row's range and default are exactly what `jarvis_live` reads, so
    the screen and the engine cannot disagree;
  * the voice row is OFF by default, turning it ON asks one card, OFF is at
    once, and the file holds the word the voice module reads ("cuda"/"cpu");
  * a real change of the voice row drops ONLY the built voice, so the next
    spoken answer uses it (speech-to-text is kept);
  * the words read as a person says them.

Added 2026-12-14 (the owner's picks 1A 2A 3B 5A):
  * "Live speed" (Fastest / Balanced / Best answers) sets its three rows at
    once, reads back from them, and reads "Custom" when one is changed alone;
  * Quick / Balanced / Patient write the same key as the precise pause row;
  * the view sends a name for each choice (`labels`), additively;
  * early start is ON in the shipped file and the smaller model is OFF;
  * the voice's Auto uses a graphics card only when a saved timing says the
    card was really used and faster, and never without the card library;
  * `tools/measure_tts_gpu.py --save` writes only the two times.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

os.environ.setdefault("JARVIS_TEST_UNSEALED_FIXTURES", "1")
require_shipped("jarvis_limits.py", "jarvis_framework.py", "jarvis_live.py",
                "jarvis_speech.py")
sys.path.append(str(HERE / "rebuilt"))

TMP = Path(tempfile.mkdtemp(prefix="jarvis-live-speed-"))
os.environ["JARVIS_FRAMEWORK_TOML"] = str(TMP / "jarvis-framework.toml")
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_VOICE_PROFILE"] = str(TMP / "voice" / "owner.json")

import jarvis_limits as L  # noqa: E402
import jarvis_live as LV  # noqa: E402
import jarvis_speech as S  # noqa: E402

SHIPPED = REPO / "backend" / "rebuilt" / "jarvis-framework.toml"
FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    def __init__(self, allowed, outcome):
        self.allowed, self.outcome, self.tier = allowed, outcome, "ask"


def fresh() -> Path:
    p = TMP / "jarvis-framework.toml"
    shutil.copyfile(SHIPPED, p)
    L._reload()
    return p


def t_the_rows_exist_for_both_apps():
    pause = L.find("live_finish_pause_ms")
    voice = L.find("voice_on_graphics_card")
    check("the finish-talking row is in the limits table", pause is not None)
    check("the voice row is in the limits table", voice is not None)
    if pause is None or voice is None:
        return
    check("both rows are drawn by both apps",
          pause.app == "both" and voice.app == "both", (pause.app, voice.app))
    keys = {r["key"] for r in L.view(app="phone")["limits"]}
    check("the phone's view carries both", {"live_finish_pause_ms",
                                              "voice_on_graphics_card"} <= keys)
    keys = {r["key"] for r in L.view(app="desktop")["limits"]}
    check("the desktop's view carries both", {"live_finish_pause_ms",
                                                "voice_on_graphics_card"} <= keys)


def t_the_pause_row_matches_what_live_reads():
    pause = L.find("live_finish_pause_ms")
    check("the row names [live].max_pause_ms",
          (pause.section, pause.name) == ("live", "max_pause_ms"))
    # jarvis_live.live_limits() reads _live_int("max_pause_ms", 1500, 500, 4000).
    real = LV._live_cfg
    try:
        LV._live_cfg = lambda k, d=None: d
        default = LV.live_limits()["max_pause_ms"]
        LV._live_cfg = lambda k, d=None: 10 if k == "max_pause_ms" else d
        low = LV.live_limits()["max_pause_ms"]
        LV._live_cfg = lambda k, d=None: 99999 if k == "max_pause_ms" else d
        high = LV.live_limits()["max_pause_ms"]
    finally:
        LV._live_cfg = real
    check("the row's default is the engine's default",
          pause.default == default, (pause.default, default))
    check("the row's range is the engine's range",
          (pause.low, pause.high) == (low, high), ((pause.low, pause.high), (low, high)))
    check("neither direction asks", pause.loosening == "none" and not pause.always_asks)
    fresh()
    out = L.set_limit("live_finish_pause_ms", 1000)
    check("a shorter wait is written at once", out["changed"] and not out["loosening"], out)
    check("... and read back", L.value_of(pause) == 1000)
    code, body = L.change({"key": "live_finish_pause_ms", "value": 2500})
    check("the route changes it with no card", code == 200 and not body["loosening"],
          (code, body))
    code, body = L.change({"key": "live_finish_pause_ms", "value": 100})
    check("a value under half a second is refused", code == 400, (code, body))


def t_the_pause_words():
    pause = L.find("live_finish_pause_ms")
    check("1500 reads as 1.5 seconds",
          pause.words(1500) == "1.5 seconds", pause.words(1500))
    check("1000 reads as 1 second",
          pause.words(1000) == "1 second", pause.words(1000))
    check("2250 reads as 2.25 seconds",
          pause.words(2250) == "2.25 seconds", pause.words(2250))


def t_the_voice_row_asks_to_turn_on():
    voice = L.find("voice_on_graphics_card")
    check("the row names [voice].tts_provider",
          (voice.section, voice.name) == ("voice", "tts_provider"))
    fresh()
    check("off by default (the shipped file says cpu)", L.value_of(voice) is False)
    cards = []

    def no(action, detail, prompt):
        cards.append(prompt)
        return Verdict(False, "denied")
    L.configure(gate=no, tier_of=lambda a: "ask")
    code, body = L.change({"key": "voice_on_graphics_card", "value": True})
    check("turning it on asks one card", len(cards) == 1, cards)
    check("... and a no changes nothing", code == 409 and L.value_of(voice) is False,
          (code, body))
    check("the card says what it costs",
          bool(cards) and "graphics card's memory" in cards[0], cards)

    def yes(action, detail, prompt):
        cards.append(prompt)
        return Verdict(True, "approved")
    L.configure(gate=yes, tier_of=lambda a: "ask")
    drops = []
    real = S.reload_tts
    S.reload_tts = lambda: drops.append(1)
    try:
        code, body = L.change({"key": "voice_on_graphics_card", "value": True})
        text = (TMP / "jarvis-framework.toml").read_text(encoding="utf-8")
        check("a yes turns it on", code == 200 and L.value_of(voice) is True, (code, body))
        check("the file holds the word the voice module reads",
              'tts_provider = "cuda"' in text)
        check("the built voice was dropped once", drops == [1], drops)
        cards.clear()
        code, body = L.change({"key": "voice_on_graphics_card", "value": False})
        text = (TMP / "jarvis-framework.toml").read_text(encoding="utf-8")
        check("turning it off asks nothing", code == 200 and cards == [], (code, cards))
        check("... and writes cpu", 'tts_provider = "cpu"' in text)
        check("... and drops the voice again", drops == [1, 1], drops)
        L.change({"key": "voice_on_graphics_card", "value": False})
        check("an unchanged value drops nothing", drops == [1, 1], drops)
    finally:
        S.reload_tts = real
        L.configure(gate=None, tier_of=None)


def t_a_failing_drop_never_undoes_the_write():
    fresh()
    real = S.reload_tts

    def boom():
        raise RuntimeError("no")
    S.reload_tts = boom
    try:
        out = L.set_limit("voice_on_graphics_card", True)
        check("the value is still written", out["changed"]
              and L.value_of(L.find("voice_on_graphics_card")) is True, out)
    finally:
        S.reload_tts = real


def t_reload_tts_keeps_speech_to_text():
    sentinel = object()
    with S._LOCK:
        S._tts_cache = sentinel
        S._stt_cache = sentinel
    S.reload_tts()
    check("the voice is dropped", S._tts_cache is S._UNSET)
    check("speech-to-text is kept", S._stt_cache is sentinel)
    with S._LOCK:
        S._stt_cache = S._UNSET


def t_live_speed_sets_and_reads_its_rows():
    fresh()
    speed, wait = L.find("live_speed"), L.find("live_finish_wait")
    early, small = L.find("live_early_start"), L.find("live_smaller_model")
    check("all four rows exist, for both apps",
          all(r is not None and r.app == "both" for r in (speed, wait, early, small)))
    check("the shipped file reads Balanced", L.value_of(speed) == 2, L.value_of(speed))
    check("early start is ON in the shipped file", L.value_of(early) is True)
    check("the smaller model is OFF in the shipped file (big model by default)",
          L.value_of(small) is False)
    check("Live's status says early start is on", LV.early_start_on() is True)
    check("none of the four asks a card",
          all(r.loosening == "none" and not r.always_asks
              for r in (speed, wait, early, small)))
    code, body = L.change({"key": "live_speed", "value": 1})
    check("Fastest is set with no card", code == 200 and not body.get("loosening"),
          (code, body))
    check("... Quick pause, smaller model, early start on",
          (L.value_of(wait), L.value_of(small), L.value_of(early)) == (900, True, True))
    check("... and reads back as Fastest", L.value_of(speed) == 1)
    text = (TMP / "jarvis-framework.toml").read_text(encoding="utf-8")
    check("the file holds what Live reads",
          "max_pause_ms = 900" in text and "own_model = true" in text, text[-600:])
    check("Live itself now uses the smaller model", LV.own_model_on() is True)
    L.change({"key": "live_speed", "value": 3})
    check("Best answers: patient pause, the big model",
          (L.value_of(wait), L.value_of(small)) == (2500, False)
          and L.value_of(speed) == 3)
    L.set_limit("live_finish_pause_ms", 1750)
    check("a row changed on its own makes the speed read Custom",
          L.value_of(speed) == L.LIVE_SPEED_CUSTOM
          and speed.words(L.value_of(speed)).startswith("Custom"))
    check("... and the named pause reads Custom too",
          wait.words(L.value_of(wait)) == "Custom (1.75 seconds)", wait.words(1750))
    code, body = L.change({"key": "live_speed", "value": 7})
    check("a speed that is not one of the three is refused", code == 400, (code, body))
    L.change({"key": "live_speed", "value": 2})
    check("Balanced puts back today's 1.5 s and the big model",
          (L.value_of(wait), L.value_of(small), L.value_of(speed)) == (1500, False, 2))


def t_quick_balanced_patient():
    fresh()
    wait = L.find("live_finish_wait")
    check("it writes the precise row's own key",
          (wait.section, wait.name) == ("live", "max_pause_ms"))
    check("its three choices and names", wait.choices == (900, 1500, 2500)
          and wait.labels == ("Quick", "Balanced", "Patient"))
    L.change({"key": "live_finish_wait", "value": 900})
    check("Quick is read by Live", LV.live_limits()["max_pause_ms"] == 900)
    check("... and by the precise row", L.value_of(L.find("live_finish_pause_ms")) == 900)
    check("the words name the choice and the length",
          wait.words(900) == "Quick (0.9 seconds)", wait.words(900))
    code, _ = L.change({"key": "live_finish_wait", "value": 1200})
    check("a length that is not one of the three is refused here", code == 400)


def t_the_view_names_each_choice():
    rows = {r["key"]: r for r in L.view(app="phone")["limits"]}
    check("the speed row sends its names in order",
          rows["live_speed"]["labels"] == ["Fastest", "Balanced", "Best answers"]
          and rows["live_speed"]["choices"] == [1, 2, 3], rows["live_speed"])
    check("a row with no names sends an empty list",
          rows["live_finish_pause_ms"]["labels"] == [])
    check("every row carries the field", all("labels" in r for r in rows.values()))


def t_the_voice_auto():
    auto = L.find("voice_graphics_card_auto")
    check("the Auto row names [voice].tts_auto, off by default",
          (auto.section, auto.name) == ("voice", "tts_auto") and auto.default is False)
    check("turning Auto on asks the same card as On", auto.loosening == "up")
    cfg = {"tts_provider": "cpu", "tts_auto": "off"}
    timing = {}
    real = (S._cfg, S.tts_timing, getattr(S.sherpa_onnx, "__version__", None)
            if S.sherpa_onnx is not None else None)
    fake = type("Sherpa", (), {"__version__": "1.12.0+cuda"})
    saved_lib = S.sherpa_onnx
    S._cfg = lambda k, d=None: cfg.get(k, d)
    S.tts_timing = lambda: dict(timing) if timing else None
    S.sherpa_onnx = fake
    try:
        check("Auto off: the processor, nothing to say", S._tts_provider() == ("cpu", ""))
        cfg["tts_auto"] = "on"
        check("Auto on, never timed: the processor, and it says why",
              S._tts_provider() == ("cpu", S.TTS_AUTO_NOT_MEASURED))
        timing.update(card_used=False, faster_on_card=True)
        check("a timing where no card was really used counts as not timed",
              S._tts_provider() == ("cpu", S.TTS_AUTO_NOT_MEASURED))
        timing.update(card_used=True, faster_on_card=False)
        check("timed and the card was slower: the processor",
              S._tts_provider() == ("cpu", S.TTS_AUTO_SLOWER))
        timing.update(faster_on_card=True)
        check("timed and the card was faster: the graphics card",
              S._tts_provider() == ("cuda", ""))
        S.sherpa_onnx = type("Sherpa", (), {"__version__": "1.12.0"})
        check("...but never without the card build of the library",
              S._tts_provider() == ("cpu", S.TTS_NO_GPU_LIBRARY))
        S.sherpa_onnx = fake
        cfg.update(tts_provider="cuda", tts_auto="off")
        timing.clear()
        check("On still means always, timed or not", S._tts_provider() == ("cuda", ""))
    finally:
        S._cfg, S.tts_timing = real[0], real[1]
        S.sherpa_onnx = saved_lib


def t_the_timing_tool_saves_only_two_times():
    sys.path.insert(0, str(REPO / "tools"))
    import measure_tts_gpu as M
    cpu = {"load": 1.0, "rows": [{"chars": 5, "audio": 1, "first": 1, "again": 0.5},
                                 {"chars": 9, "audio": 2, "first": 2, "again": 1.0}]}
    cuda = {"load": 2.0, "rows": [{"chars": 5, "audio": 1, "first": 1, "again": 0.2},
                                  {"chars": 9, "audio": 2, "first": 2, "again": 0.3}]}
    doc = M.timing(cpu, cuda, "1.12.0+cuda", True, today="2026-12-14")
    check("the card was faster and really used",
          doc == {"cpu_s": 1.5, "cuda_s": 0.5, "card_used": True, "faster_on_card": True,
                  "library": "1.12.0+cuda", "measured_on": "2026-12-14"}, doc)
    doc = M.timing(cpu, cuda, "1.12.0+cuda", False)
    check("no card memory held: never 'faster on card'",
          doc["card_used"] is False and doc["faster_on_card"] is False, doc)
    doc = M.timing(cpu, None, "1.12.0", False)
    check("no card build: no card time", doc["cuda_s"] is None
          and doc["faster_on_card"] is False, doc)
    folder = TMP / "tts"
    folder.mkdir(exist_ok=True)
    path = M.save(folder, M.timing(cpu, cuda, "x+cuda", True))
    check("--save writes gpu-timing.json beside the voice files",
          path.name == S.TTS_TIMING_FILE and path.is_file())
    real = S._sherpa_tts_paths
    S._sherpa_tts_paths = lambda: {"model": str(folder / "model.onnx")}
    try:
        got = S.tts_timing()
    finally:
        S._sherpa_tts_paths = real
    check("...and the voice reads the same file back",
          isinstance(got, dict) and got.get("faster_on_card") is True, got)


def main():
    for t in (t_the_rows_exist_for_both_apps, t_the_pause_row_matches_what_live_reads,
              t_the_pause_words, t_the_voice_row_asks_to_turn_on,
              t_a_failing_drop_never_undoes_the_write, t_reload_tts_keeps_speech_to_text,
              t_live_speed_sets_and_reads_its_rows, t_quick_balanced_patient,
              t_the_view_names_each_choice, t_the_voice_auto,
              t_the_timing_tool_saves_only_two_times):
        t()
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("FAILED:", *FAILED, sep="\n  ")
        sys.exit(1)


if __name__ == "__main__":
    main()
