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
          pause.words(1500) == "wait up to 1.5 seconds for you to finish", pause.words(1500))
    check("1000 reads as 1 second",
          pause.words(1000) == "wait up to 1 second for you to finish", pause.words(1000))
    check("2250 reads as 2.25 seconds",
          pause.words(2250) == "wait up to 2.25 seconds for you to finish", pause.words(2250))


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


def main():
    for t in (t_the_rows_exist_for_both_apps, t_the_pause_row_matches_what_live_reads,
              t_the_pause_words, t_the_voice_row_asks_to_turn_on,
              t_a_failing_drop_never_undoes_the_write, t_reload_tts_keeps_speech_to_text):
        t()
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("FAILED:", *FAILED, sep="\n  ")
        sys.exit(1)


if __name__ == "__main__":
    main()
