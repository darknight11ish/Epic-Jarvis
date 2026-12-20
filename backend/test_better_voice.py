""""Better voice" (the owner's group of 2026-09-28; JARVIS-API.md section 80).

    python3 test_better_voice.py

No pytest, no network, no microphone. The same stand-ins as
test_voice_strict.py; the settings, the card, hear() and the bake-off's
verdicts are the REAL jarvis_voice / jarvis_voice_enroll / jarvis_speech /
jarvis_bakeoff code, writing into temporary folders.

What it proves:
  1. The voice-ID model setting starts on the measured stronger model; a
     damaged settings file reads as the strict value.
  2. The second "hey Atlas" detector (`wake_confirm`) is gone (2026-12-20,
     with the old wake model it was built for): no setting, no card, no
     status field, and hear() takes one detector's word as it always did.
  3. The newer voice-ID model is ONE card, cannot be chosen while its file
     is missing or is not the pinned file (checked by SHA-256), and falls
     back to the measured model - never the small one - if its file goes.
  4. The speech detector choice: v4 by default; v6 only when chosen AND the
     pinned file; a missing or wrong file falls back to v4 with a reason.
  5. Training puts the other installed stronger model into the print too.
  6. The bake-off's two new verdicts, by their fixed rules.
  7. With JARVIS_TEST_VOICE_MODELS, the real files: both VAD files load.
"""
import hashlib
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402

import test_voice_strict as T  # noqa: E402  (its helpers; its own suite runs only as __main__)
from test_voice_strict import (V, E, S, Gate, HeldGate, OWNER, STRANGER, Table,  # noqa: E402
                               Temp, Verdict, _clip, check, skip)
import jarvis_wakeword as W  # noqa: E402
import jarvis_bakeoff as B  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="jarvis-better-voice-"))


def _stage(mode, value, verdict=None, tier="ask", gate=None, spawn=T.run_sync):
    gate = gate or Gate(verdict or Verdict(True, outcome="approved"))
    code, out = E.stage(json.dumps({"mode": mode, "value": value}).encode(),
                        gate=gate, tier_of=lambda a: tier, spawn=spawn)
    return code, out, gate


class Speaker:
    """A folder with model.onnx / strong.onnx / resnet221.onnx stand-ins."""

    def __enter__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="spk-", dir=TMP))
        self.p = mock.patch.object(V, "speaker_model_path", lambda: self.dir / "model.onnx")
        self.p.start()
        (self.dir / "strong.onnx").write_bytes(b"titanet stand-in")
        return self

    def resnet(self, good=True):
        body = b"resnet stand-in" if good else b"something else"
        (self.dir / "resnet221.onnx").write_bytes(body)
        return mock.patch.object(V, "RESNET_SHA256",
                                 hashlib.sha256(b"resnet stand-in").hexdigest())

    def __exit__(self, *a):
        self.p.stop()


# ----------------------------------------------------------- 1. defaults --

def t_defaults():
    with Temp():
        s = V.settings()
        check("the measured model by default", s["voice_id_model"] == "titanet", s)
        V.settings_path().write_text("{not json", encoding="utf-8")
        check("an unreadable file: the measured model", V.settings()["voice_id_model"] == "titanet")
        V.settings_path().write_text(json.dumps({"voice_id_model": "other"}))
        check("an unknown value: the strict one", V.settings()["voice_id_model"] == "titanet")
        check("the looser value is the card one", V.LOOSER["voice_id_model"] == "resnet221")


# ------------------------------------- 2. the second detector is gone ----

def t_the_second_detector_is_gone():
    with Temp():
        V.settings_path().write_text(json.dumps({"wake_confirm": "both",
                                                 "strictness": "very_strict"}))
        s = V.settings()
        check("a settings file that still says wake_confirm is read as if it did not",
              "wake_confirm" not in s and s["strictness"] == "very_strict", s)
        check("it is no setting any more", "wake_confirm" not in V.DEFAULTS
              and "wake_confirm" not in V.LOOSER and not hasattr(V, "WAKE_BOTH"))
        code, out, gate = _stage("wake_confirm", "both")
        check("asking for it changes nothing and raises no card",
              code >= 400 and not gate.calls and "wake_confirm" not in V.settings(), (code, out))
        check("no card text is left for it", "wake_confirm" not in E._SETTING_WHAT)
        check("the PC no longer has a second detector to ask",
              not any(hasattr(S, n) for n in ("_wake_confirm", "_wake_confirm_state",
                                              "SECOND_DETECTOR_PHRASE", "jarvis_microwake")))
        check("and no jarvis_microwake.py ships",
              not (HERE / "jarvis_microwake.py").exists())


# ------------------------------------------------ 3. the newer model -----

def t_voice_id_model_setting():
    with Temp(), Speaker() as sp:
        code, out, gate = _stage("voice_id_model", "resnet221")
        check("not installed: refused before any card, saying where it looked",
              code == 409 and not gate.calls and "not installed" in out["error"]
              and "resnet221.onnx" in out["error"], (code, out))
        with sp.resnet(good=False):
            code, out, gate = _stage("voice_id_model", "resnet221")
            check("a file that is not the pinned one (SHA-256): refused, never used",
                  code == 409 and not gate.calls and "not the expected file" in out["error"]
                  and V.strong_model_path().name == "strong.onnx", (code, out))
        with sp.resnet(good=True):
            E._reset_for_tests()
            code, out, gate = _stage("voice_id_model", "resnet221")
            check("the pinned file but NOT measured: refused before any card, saying why",
                  code == 409 and not gate.calls and "not measured" in out["error"]
                  and "step 7" in out["error"]
                  and V.settings()["voice_id_model"] == "titanet", (code, out))
        # Measured: its own MODEL_BARS row exists (as TitaNet's was added),
        # keyed by the stand-in file's hash, which sp.resnet() pins.
        with sp.resnet(good=True):
            measured = dict(V.MODEL_BARS)
            measured[V.RESNET_SHA256[:12]] = {"label": "the newer voice-ID model",
                                              "balanced": (0.40, 2.0),
                                              "very_strict": (0.50, 3.0),
                                              "paired": (0.50, 3.0)}
        with sp.resnet(good=True), mock.patch.object(V, "MODEL_BARS", measured):
            E._reset_for_tests()
            code, out, gate = _stage("voice_id_model", "resnet221",
                                     Verdict(False, outcome="timed_out"))
            check("the pinned file: ONE card; timed out - the measured model stays",
                  code == 202 and len(gate.calls) == 1
                  and V.settings()["voice_id_model"] == "titanet"
                  and V.strong_model_path().name == "strong.onnx", (code, out))
            E._reset_for_tests()
            code, out, gate = _stage("voice_id_model", "resnet221")
            _a, detail, prompt = gate.calls[0]
            check("approved: the newer model is the stronger one in use",
                  V.settings()["voice_id_model"] == "resnet221"
                  and V.strong_model_path().name == "resnet221.onnx", V.strong_model_path())
            check("the card says it is unmeasured, and that no voice check can tell a "
                  "recording from you",
                  "NOT been measured" in prompt and "recording or a copy" in prompt
                  and detail["what"] == "use the newer, unmeasured voice-ID model", prompt)
            check("the other installed model is trained into prints too",
                  [p.name for p in V.other_strong_paths()] == ["strong.onnx"])
        # The file goes away while it is chosen: the MEASURED model, not the small one.
        (sp.dir / "resnet221.onnx").unlink()
        check("chosen but gone: the measured stronger model is used, not the small one",
              V.strong_model_path().name == "strong.onnx")
        with mock.patch.object(V, "strong_embedder", lambda *a: None), \
                mock.patch.object(V, "EcapaEmbedder", side_effect=RuntimeError):
            st = V.status()
        check("...and status() says so, with where it looked",
              "you chose the newer voice-ID model" in st["note"]
              and "resnet221.onnx" in st["note"], st["note"])
        check("status carries the choice", st["voice_id_model"] == "resnet221"
              and st["settings"]["choices"]["voice_id_model"] == ["titanet", "resnet221"]
              and st["models"]["choice"]["chosen"] == "resnet221"
              and st["models"]["choice"]["resnet221"]["installed"] is False, st["models"])
        code, out, gate = _stage("voice_id_model", "titanet")
        check("back to the measured model: at once, no card",
              code == 200 and not gate.calls and V.settings()["voice_id_model"] == "titanet",
              (code, out))
        with mock.patch.object(V, "_cfg", lambda k, d=None: "C:/my.onnx"
                               if k == "speaker_model_strong" else d):
            check("speaker_model_strong in the settings file wins, and the choice says so",
                  "speaker_model_strong" in V.setting_blocker("voice_id_model", "resnet221")
                  and str(V.strong_model_path()).endswith("my.onnx"))


# ------------------------------------------- 4. hear() with one detector --

def _wake_setup():
    small = Table("sherpa-onnx:357a834f702b", {"loud": OWNER, "quiet": STRANGER})
    V.enroll(["a", "b", "c"], embedder=Table(small.name, {"a": OWNER, "b": OWNER,
                                                           "c": OWNER}))
    return small


def _hear_wake(first_heard=True):
    """hear() on a wake-word clip with a fake detector (heard at 1.0 s).
    Returns (Heard, whether the voice check ran)."""
    small = _wake_setup()
    verified = []
    real_verify = V.verify

    def watch_verify(*a, **kw):
        verified.append(1)
        return real_verify(*a, **kw)
    spot = W.Spot(True, heard=first_heard, score=0.9 if first_heard else 0.1, at=1.0)
    with mock.patch.object(V, "EcapaEmbedder", lambda: small), \
            mock.patch.object(V, "strong_embedder", lambda *a: None), \
            mock.patch.object(S, "_speech_span", return_value="skip"), \
            mock.patch.object(S, "_wake_enabled", return_value=True), \
            mock.patch.object(S, "_take_awake", return_value=False), \
            mock.patch.object(S, "_question_open", return_value=False), \
            mock.patch.object(W, "spot", lambda *a, **k: spot), \
            mock.patch.object(W, "spot_stop", lambda *a, **k: W.Spot(True, heard=False)), \
            mock.patch.object(V, "verify", watch_verify), \
            mock.patch.object(S, "_stt_engine", return_value=object()), \
            mock.patch.object(S, "_note_for_history", lambda *a, **k: None), \
            mock.patch.object(S, "_flow", lambda *a, **k: None), \
            mock.patch.object(S, "_transcribe", return_value="hey Atlas what time is it"):
        h = S.hear(_clip("owner", 2.5), source="wake_word", mic="desktop")
    return h, bool(verified)


def t_hear_one_detector():
    with Temp():
        h, verified = _hear_wake()
        check("the detector heard it: on to the voice check and the words",
              verified and h.is_owner and h.text == "what time is it", h)
        h, verified = _hear_wake(first_heard=False)
        check("the detector did not hear it: refused before the voice check, no words",
              not verified and not h.is_owner and "no \"Hey Atlas\"" in h.reason, h)


# ------------------------------------------------ 5. the speech detector --

def t_vad_choice():
    d = TMP / "vadcfg"
    (d / "voice-models" / "vad").mkdir(parents=True, exist_ok=True)
    v6 = d / "voice-models" / "vad" / "silero_vad_v6.onnx"
    cfg = {}
    with mock.patch.object(S, "_models_dir", lambda: d / "voice-models"), \
            mock.patch.object(S, "_cfg", lambda k, default=None: cfg.get(k, default)):
        c = S.vad_choice()
        check("v4 by default, the file the install line has always downloaded",
              c["in_use"] == "v4" and c["path"].endswith("silero_vad.onnx") and not c["note"], c)
        cfg["vad_version"] = "v6"
        c = S.vad_choice()
        check("v6 chosen but not installed: v4, with the reason",
              c["in_use"] == "v4" and "not installed" in c["note"], c)
        v6.write_bytes(b"not silero v6")
        c = S.vad_choice()
        check("v6 chosen, but not the pinned file (SHA-256): v4, never handed to sherpa-onnx",
              c["in_use"] == "v4" and "not the expected file" in c["note"]
              and S._vad_path().endswith("silero_vad.onnx"), c)
        with mock.patch.dict(S.VAD_FILES["v6"], sha256=hashlib.sha256(b"not silero v6")
                             .hexdigest()):
            c = S.vad_choice()
            check("v6 chosen and the pinned file: v6", c["in_use"] == "v6"
                  and c["path"].endswith("silero_vad_v6.onnx") and not c["note"], c)
        cfg["vad_version"] = "v9"
        c = S.vad_choice()
        check("an unknown version: v4, and it says so", c["in_use"] == "v4"
              and "not one Atlas knows" in c["note"], c)
        cfg["vad_model"] = "C:/my/vad.onnx"
        c = S.vad_choice()
        check("an explicit vad_model path still wins, as it always has",
              c["in_use"] == "configured" and c["path"] == "C:/my/vad.onnx", c)
        st = S.status()["vad"]
        check("status says which file is used, and why", st["version"] == "configured"
              and "chosen" in st and "note" in st, st)
    check("the pinned hashes are the measured ones",
          S.VAD_FILES["v4"]["sha256"].startswith("9e2449e1")
          and S.VAD_FILES["v6"]["sha256"].startswith("1a153a22"))


# ---------------------------------- 6. training puts both models in ------

def t_enroll_extra_models():
    with Temp():
        small = Table("sherpa-onnx:357a834f702b", {"a": OWNER, "b": OWNER, "c": OWNER})
        strong = Table("sherpa-onnx:d51abcf31717", {"a": OWNER, "b": OWNER, "c": OWNER})
        other = Table("sherpa-onnx:182f4ae144d7", {"a": OWNER, "b": OWNER, "c": OWNER})
        prof = V.enroll(["a", "b", "c"], embedder=small, strong=strong, extra=[other])
        check("the print has sub-prints from all three models",
              all(prof.subprints(n) for n in (small.name, strong.name, other.name)),
              list(prof.models))
        prof = V.enroll(["a", "b", "c"], embedder=small, strong=strong, extra=[strong, small])
        check("a model given twice is trained once", len(prof.models) == 2, list(prof.models))


def t_newer_model_never_falls_back_to_the_small_one():
    with Temp():
        small = Table("sherpa-onnx:357a834f702b", {"a": OWNER, "b": OWNER, "c": OWNER,
                                                    "x": OWNER, "s": STRANGER})
        titanet = Table("sherpa-onnx:d51abcf31717", {"a": OWNER, "b": OWNER, "c": OWNER,
                                                      "x": OWNER, "s": STRANGER})
        resnet = Table("sherpa-onnx:" + V.RESNET_SHA256[:12], {"x": OWNER, "s": STRANGER})
        prof = V.enroll(["a", "b", "c"], embedder=small, strong=titanet)
        check("a print from before the newer model has no sub-print for it",
              not prof.subprints(resnet.name))
        check("balanced with TitaNet missing from the print: the old fallback, unchanged",
              V.plan(V.BALANCED, small, Table("sherpa-onnx:d51abcf31717", {}),
                     V.VoiceProfile(embedder=small.name, centroid=OWNER, threshold=0.35,
                                    samples=3)) [0][0].name == small.name)
        plan = V.plan(V.BALANCED, small, resnet, prof)
        check("balanced with the newer model chosen: it is asked, never the small one",
              [m.name for m, _r in plan] == [resnet.name], plan)
        V.set_setting("strictness", "balanced", approved=True)
        v = V.verify("x", small, strong=resnet)
        check("...so an old print is refused with 'train your voice again', not let in "
              "by the weak small model", not v.is_owner and "train your voice again" in v.reason
              and "newer voice-ID model" in v.reason, v.reason)


# --------------------------------------------------- 7. the bake-off -----

def t_bakeoff_verdicts():
    vad = {"v6_ok": True, "owner": {"clips": 12, "v4_found": 12, "v6_found": 12,
                                    "checked": True, "v4_passed": 10, "v6_passed": 10},
           "kokoro": {"clips": 110, "v4_found": 110, "v6_found": 110, "v4_cut": 0, "v6_cut": 0},
           "noisy": {"clips": 330, "v4_found": 324, "v6_found": 329},
           "noise": {"clips": 7, "v4_found": 0, "v6_found": 0}}
    check("speech detector: no worse anywhere -> use v6", B.vad_verdict(vad)[0] == B.USE_V6,
          B.vad_verdict(vad))
    for path, value in ((("noise", "v6_found"), 1), (("owner", "v6_passed"), 9),
                        (("kokoro", "v6_cut"), 1), (("owner", "v6_found"), 11),
                        (("owner", "clips"), 9)):
        worse = json.loads(json.dumps(vad))
        worse[path[0]][path[1]] = value
        check(f"speech detector: worse on {path} -> keep v4", B.vad_verdict(worse)[0] == B.KEEP_V4)
    check("speech detector: v6 not installed -> keep v4",
          B.vad_verdict({"v6_ok": False})[0] == B.KEEP_V4)

    check("voice-ID: enough of both -> ready for its bars",
          B.voiceid_verdict({"resnet_ok": True, "owner_clips": 20, "other_clips": 50})[0]
          == B.ROWS_READY)
    check("voice-ID: built-in voices alone are never enough",
          B.voiceid_verdict({"resnet_ok": True, "owner_clips": 30, "other_clips": 0,
                             "synthetic_clips": 110})[0] == B.ROWS_NOT_READY)
    rows = B.sweep([0.8, 0.7, 0.6, 0.5], [0.1, 0.2, 0.55, 0.3], bars=[0.3, 0.5, 0.6])
    check("the sweep: refused and let-in shares per bar",
          rows == [(0.3, 0.0, 0.5), (0.5, 0.0, 0.25), (0.6, 0.25, 0.0)], rows)
    check("the matching bar: the lowest that keeps others out as well",
          B.matching_bar(rows, 0.0) == (0.6, 0.25, 0.0) and B.matching_bar(rows, -1) is None)
    check("the rules are fixed and written down",
          B.VAD_RULES["min_owner_clips"] == 10
          and B.VOICE_ID_RULES["min_other_clips"] == 50 and len(B.NOISE_SNRS) == 3)


def t_bakeoff_new_parts_run_only_when_asked():
    d = Path(tempfile.mkdtemp(prefix="bake2-", dir=TMP))
    env = dict(os.environ, OPENJARVIS_CONFIG_DIR=str(d), JARVIS_CONFIG_DIR=str(d),
               PYTHONPATH=os.pathsep.join([str(HERE), str(HERE / "rebuilt")]))
    import subprocess
    r = subprocess.run([sys.executable, str(HERE / "jarvis_bakeoff.py"), "--vad",
                        "--voice-id"], env=env, stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, timeout=300)
    check("--vad --voice-id finish with nothing installed", r.returncode == 0,
          r.stdout[-1500:] + r.stderr[-1500:])
    runs = sorted((d / "voice" / "bakeoff").glob("2*"))
    doc = json.loads((runs[-1] / "results.json").read_text(encoding="utf-8")) if runs else {}
    check("each ends in its 'keep' verdict, and the older two parts did not run",
          doc.get("vad", {}).get("verdict") == B.KEEP_V4
          and "wake2" not in doc
          and doc.get("voice_id", {}).get("verdict") == B.ROWS_NOT_READY
          and "wake" not in doc and "voice" not in doc, list(doc))
    src = (HERE / "jarvis_bakeoff.py").read_text(encoding="utf-8")
    check("the bake-off still changes no setting", "set_setting" not in src
          and ".toml" not in src and "_write_state" not in src)


def t_status_shapes():
    with Temp():
        st = S.status()
        g = st["gate"]
        check("gate carries the setting, its choices, default and why it is blocked",
              "wake_confirm" not in g and g["voice_id_model"] == "titanet"
              and "wake_confirm" not in g["settings"]["choices"]
              and g["settings"]["defaults"]["voice_id_model"] == "titanet"
              and set(g["settings"]["blocked"]) == {"voice_id_model"}, g["settings"])
        check("wake has no second-detector field any more", "confirm" not in st["wake"],
              st["wake"])
        check("the enroll route's own view carries it",
              "wake_confirm" not in E.settings_view()
              and E.settings_view()["voice_id_model"] == "titanet")
        check("an older voice module: \"\" - the apps do not offer it",
              "wake_confirm" not in S._strict_state({})
              and S._strict_state({})["voice_id_model"] == "")


# ------------------------------------------------- 8. the real files -----

def t_real_files():
    root = os.environ.get("JARVIS_TEST_VOICE_MODELS")
    if not root:
        skip("real files", "set JARVIS_TEST_VOICE_MODELS to a folder with vad/ (both files) "
                           "to run these")
        return
    vad = Path(root) / "vad"
    for v in ("v4", "v6"):
        p = vad / S.VAD_FILES[v]["file"]
        if p.is_file():
            check(f"Silero {v}: the pinned file", S._file_sha256(p) == S.VAD_FILES[v]["sha256"])
            check(f"Silero {v}: sherpa-onnx loads it with Atlas's own settings",
                  S.vad_config_for(str(p)) is not None)


if __name__ == "__main__":
    for fn in (t_defaults, t_the_second_detector_is_gone, t_voice_id_model_setting,
               t_hear_one_detector, t_vad_choice, t_enroll_extra_models,
               t_newer_model_never_falls_back_to_the_small_one,
               t_bakeoff_verdicts, t_bakeoff_new_parts_run_only_when_asked, t_status_shapes,
               t_real_files):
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
