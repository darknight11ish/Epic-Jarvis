"""How easily "Hey Atlas" wakes, as a choice (the Hey Atlas review, 2026-12-12).

    python3 test_wake_sensitivity.py

No pytest, no network, no microphone. The REAL jarvis_wakeword and
jarvis_voice_enroll (and its card machinery), writing into a temporary
config folder; the same stand-ins as test_voice_strict.py.

What it proves:
  1. With no choice saved, the threshold is `[voice] wake_threshold` (0.5 by
     default) and the choice reads by name, or "custom" for another number.
  2. "Normal" and "Fewer false wakes" apply at once, with no card.
  3. "More sensitive" is ONE card (change_own_config); denied changes
     nothing; approved lowers the threshold the PC uses AND reports to the
     phone (status()["threshold"]).
  4. A choice saved by the apps wins over the hand-written number.
  5. Choosing a stricter value while the card waits withdraws it.
  6. A name that is not a choice is refused in words, nothing saved.
  7. The voice settings view carries it, so both apps can draw it.
"""
import json
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))

import test_voice_strict as T  # noqa: E402
from test_voice_strict import E, Gate, HeldGate, Temp, Verdict, check  # noqa: E402
import jarvis_wakeword as W  # noqa: E402


class Cfg:
    """A temporary config folder and a stand-in `[voice]` table."""

    def __init__(self, voice=None):
        self.voice = dict(voice or {})

    def __enter__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="jarvis-wake-sens-"))
        self.p1 = mock.patch.object(W, "_config_dir", lambda: self.dir)
        self.p2 = mock.patch.object(W, "_cfg", lambda k, d=None: self.voice.get(k, d))
        self.p1.start()
        self.p2.start()
        return self

    def __exit__(self, *a):
        self.p1.stop()
        self.p2.stop()


def _stage(value, verdict=None, gate=None, spawn=T.run_sync, tier="ask"):
    gate = gate or Gate(verdict or Verdict(True, outcome="approved"))
    code, out = E.stage(json.dumps({"mode": "wake_sensitivity", "value": value}).encode(),
                        gate=gate, tier_of=lambda a: tier, spawn=spawn)
    return code, out, gate


def t_defaults():
    with Cfg():
        check("no choice: the default bar, read as Normal",
              W.threshold() == 0.5 and W.sensitivity() == "normal", (W.threshold(), W.sensitivity()))
    with Cfg({"wake_threshold": 0.42}):
        check("a hand-written number is kept and read as custom",
              abs(W.threshold() - 0.42) < 1e-9 and W.sensitivity() == "custom")
    with Cfg({"wake_threshold": 0.65}):
        check("a hand-written number that matches a choice reads by its name",
              W.sensitivity() == "fewer_false_wakes")


def t_stricter_is_at_once():
    with Temp(), Cfg():
        code, out, gate = _stage("fewer_false_wakes")
        check("fewer false wakes: at once, no card",
              code == 200 and not gate.calls and out["changed"] is True
              and abs(W.threshold() - 0.65) < 1e-9, (code, out))
        code, out, gate = _stage("normal")
        check("back to normal: at once too (still stricter than more sensitive)",
              code == 200 and not gate.calls and W.sensitivity() == "normal", (code, out))
        code, out, gate = _stage("normal")
        check("the same choice again changes nothing", code == 200 and out["changed"] is False, out)


def t_more_sensitive_is_one_card():
    with Temp(), Cfg():
        code, out, gate = _stage("more_sensitive", Verdict(False, outcome="denied"))
        check("more sensitive: ONE card, denied - nothing changes",
              code == 202 and len(gate.calls) == 1 and gate.calls[0][0] == "change_own_config"
              and W.sensitivity() == "normal", (code, out))
        E._reset_for_tests()
        code, out, gate = _stage("more_sensitive")
        _a, detail, prompt = gate.calls[0]
        check("approved: the lower bar is used, and reported to the phone",
              W.sensitivity() == "more_sensitive" and abs(W.threshold() - 0.35) < 1e-9
              and abs(W.status()["threshold"] - 0.35) < 1e-9
              and W.status()["sensitivity"] == "more_sensitive", W.status())
        check("the card says what it costs, plainly",
              detail["what"] == "make the wake phrase more sensitive"
              and "more often by mistake" in prompt and "If you say no" in prompt, detail)
        E._reset_for_tests()
        code, out, gate = _stage("more_sensitive", tier="always")
        check("a card that could not end in a person deciding is not raised",
              code in (200, 409) and not gate.calls, (code, out))


def t_choice_wins_over_the_number():
    with Temp(), Cfg({"wake_threshold": 0.42}):
        _stage("fewer_false_wakes")
        check("the apps' choice wins over [voice] wake_threshold",
              abs(W.threshold() - 0.65) < 1e-9 and W.sensitivity() == "fewer_false_wakes")


def t_withdrawn():
    with Temp(), Cfg():
        held = HeldGate(Verdict(True, outcome="approved"))
        threads = []

        def spawn(fn):
            th = T.threading.Thread(target=fn)
            threads.append(th)
            th.start()
        code, _o, _g = _stage("more_sensitive", gate=held, spawn=spawn)
        held.asked.wait(5)
        code2, out2, _g2 = _stage("fewer_false_wakes")
        held.release.set()
        for th in threads:
            th.join(5)
        check("a stricter choice while the card waits wins; approving later does nothing",
              code == 202 and code2 == 200 and W.sensitivity() == "fewer_false_wakes"
              and E.state()["last"]["outcome"] == "withdrawn", E.state().get("last"))


def t_refused_names():
    with Temp(), Cfg():
        code, out, gate = _stage("loudest")
        check("not a choice: refused in words, nothing saved",
              code == 400 and "more_sensitive" in out["error"] and not gate.calls
              and W.sensitivity() == "normal", (code, out))
        try:
            W.SensitivitySetting().set_setting("wake_sensitivity", "more_sensitive")
            check("the owner object refuses the looser value without approval", False)
        except ValueError:
            check("the owner object refuses the looser value without approval", True)


def t_settings_view():
    with Temp(), Cfg():
        _stage("fewer_false_wakes")
        check("the voice settings view carries it for both apps",
              E.settings_view().get("wake_sensitivity") == "fewer_false_wakes", E.settings_view())


if __name__ == "__main__":
    for fn in (t_defaults, t_stricter_is_at_once, t_more_sensitive_is_one_card,
               t_choice_wins_over_the_number, t_withdrawn, t_refused_names, t_settings_view):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            T.FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(T.PASSED)} passed, {len(T.FAILED)} failed, {len(T.SKIPPED)} skipped")
    if T.FAILED:
        print("failed: " + ", ".join(T.FAILED))
    sys.exit(1 if T.FAILED else 0)
