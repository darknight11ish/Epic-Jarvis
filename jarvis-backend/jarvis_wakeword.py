"""jarvis_wakeword.py - listens for "hey Jarvis" in a clip, and for nothing else.

NEW MODULE, shipped whole beside jarvis_hud.py (apply-patches.ps1 copies it).
jarvis_speech.hear() calls it for every clip that arrives as
`source=wake_word`, BEFORE the owner check and before any speech-to-text:

    clip -> [is "hey Jarvis" in it?] -> [is it the owner?] -> [words]
              this module                jarvis_voice        jarvis_speech

A keyword spotter is not speech-to-text. It turns audio into ONE number - how
much this sounds like "hey Jarvis" - and has no vocabulary, no words, nothing
it could write down. That is why it may run before the owner check: it
learns nothing about what was said.

WHICH SPOTTER, AND WHY THIS ONE
openWakeWord's pre-trained "hey jarvis" model (github.com/dscripka/openWakeWord,
release v0.5.1), and - for the product's own spoken name - the owner's trained
"hey atlas" head. Either phrase is three small ONNX files:

    melspectrogram.onnx   audio -> a picture of its pitch over time
    embedding_model.onnx  that picture -> 96 numbers per 80 ms (Google's
                          speech_embedding, Apache-2.0)
    hey_atlas.onnx        the last 16 of those -> one score, 0..1  (2026-11-25)
    hey_jarvis_v0.1.onnx  the same job, for "hey Jarvis"

TWO PHRASES, ONE FRONT END. `[voice] wake_phrase` names the phrase and
PHRASE_MODELS maps that name to its last model; the mel and embedding files are
the same for both, so the streaming steps, the owner's verifier and the "stop"
head are unchanged. `hey_atlas` is the owner's own model, trained on this PC
with openWakeWord's `openwakeword/train.py` v0.6.0 (commit c8ef6912) on 50,000
synthetic positives plus its adversarial (20,000) and general TTS/noise/silence
(34,000) negatives. Measured, not re-measured here: on the owner's own 80.9 s
recording it peaks at 0.925805 with 63 frames at or above the 0.5 bar, where
the old model read 0.1744 with none; on 1,092 held-out synthetic positives
74.634% of clips have a frame at or above 0.5; on 2,000 held-out synthetic
negatives 0 clips fire. Those numbers are the evidence recorded in
`decisions.d/2026-11-25-hey-atlas-wake-model-ships.md`; this module does not
measure them.

The model file ships beside this module (`backend/wakeword/hey_atlas.onnx`,
215,964 bytes, SHA-256 0DBE0AA5...), so the phrase it is trained for needs no
download. **`hey_atlas` is the shipped default since 2026-11-25** (the owner's
ruling that the product is Atlas): a fresh install, and a config with no
`wake_phrase` line, listens for it. `hey_jarvis` is NOT removed: a PC that still
has `hey_jarvis_v0.1.onnx` and `wake_phrase = "hey_jarvis"` keeps waking exactly
as before, so an update cannot break a working PC - the installer never rewrites
`jarvis-framework.toml`, and moving a PC between the two phrases is that one
line (decisions.d/2026-11-25-the-shipped-wake-phrase-is-hey-atlas.md). **The phone hears it too (2026-11-25):**
`jarvis-client/app/src/main/assets/wakeword/hey_atlas.onnx` is the same bytes,
`OrtWakeModels.WAKE_FILE` names it, and the phone's own spotter runs the same
front end on it, so both surfaces carry the same file and the same hash -
`test_voice_upgrades.py` proves that rather than asserting the old absence. The
phone's copy of openWakeWord's `hey_jarvis_v0.1.onnx` stays in the APK although
no phone code loads it: it is this repository's only real copy of those bytes and
the two wake-word suites build a fake PC model folder from it.

THE OLD SPOKEN NAME IS A ONE-WAY ALIAS (2026-11-26). A PC configured
`hey_atlas` also accepts a transcript that says "Hey Jarvis" - what the owner
used to say stays a way to wake this product, with no expiry and no switch.
It is one way only: a PC configured `hey_jarvis` runs the old acoustic model,
so a transcript saying "Atlas" cannot be what it heard and is refused. An
unknown phrase still accepts no name at all. Only this transcript check is
widened; what any surface SAYS is still the PC's own configured phrase
(`status()["title"]`, `phrase_title()`, and the sentences built from them).

The pre-trained openWakeWord files are CC BY-NC-SA 4.0 (non-commercial,
share-alike, attribution) - allowed by rule 5, recorded in
THIRD-PARTY-NOTICES.txt. The trained `hey_atlas.onnx` is treated as the same
licence, because its negative features derive from the CC BY-NC-SA 4.0
`davidscripka/openwakeword_features` dataset (the training folder's own
REPORT.md section 4 records the reasoning).

The other candidate, sherpa-onnx's own open-vocabulary keyword spotter, was
measured against the same clips (backend/README.md, "the wake word"): fewer
false alarms, more misses - and there is no sherpa-onnx library for Android
on Maven Central or Google's repository, which is where the phone's build
may fetch from. ONNX Runtime is on both pip and Maven Central.

THE ALGORITHM, exactly as openWakeWord's own `AudioFeatures` streams it
(openwakeword/utils.py), so the scores match the published model:
  every 1280 samples (80 ms at 16 kHz):
    mel   = melspectrogram(last 1760 samples) / 10 + 2   -> 8 new frames x 32
    emb   = embedding(last 76 mel frames)                -> 1 x 96
    score = wake_model(last 16 embeddings)               -> 0..1
  the first 5 scores after a (re)start are ignored, as upstream does.
Audio goes in as 16-bit sample VALUES (-32768..32767) in float32, not
scaled to -1..1 - that is what the mel model was exported with.

NOTHING IS KEPT. No audio, score history or clip is written to disk or
logged. A clip goes in, one verdict comes out.

THE OWNER'S OWN "HEY JARVIS" (added 2026-09-24). openWakeWord's answer to
"it fires on other people" is a "custom verifier": a second, tiny model
trained on ONE person's "hey Jarvis" that runs only when the first model
is at least a little interested (score >= 0.1) and then decides instead of
it. It is a logistic regression - 1,536 weights and a bias - over the same
16 x 96 numbers the first model looks at. openWakeWord trains it with
scikit-learn; this file trains the same shape with a few lines of numpy
(train_verifier), because scikit-learn is 30 MB of dependency for one
dot product.

What it learns from:
  positive  the moments the spotter fires in the owner's own "Train my
            voice" sentences that start with "hey Jarvis"
  negative  everything else the owner said in the same training, and a
            BANK of other voices saying "hey Jarvis" (jarvis_wakebank.py:
            voices synthesised with Piper's LibriTTS-R model, never the
            owner, shipped as numbers, not audio)
The bank is what makes it about the owner's VOICE rather than about the
phrase: trained on the owner alone it still let 55% of other (synthetic)
voices through; with the bank, 6% - while letting every one of the owners'
own through (backend/README.md, "Voice, part two").

It is built on the PC when the "Train my voice" card is approved, from the
same clips (build_verifier, here), and saved next to the voice print
(voice/wake-verifier*.json) by jarvis_voice_enroll.py - this module still
writes nothing itself.
It is used on the PC only: the phone's own spotter has no verifier, and
every clip the phone sends is checked here, with it, before anything else.
No verifier file means the first model decides alone, exactly as before.

"STOP" (added 2026-09-24, spot_stop). A second tiny model on the same 16 x
96 window, openWakeWord's own head shape (1,536 -> 32 -> 32 -> 1), trained
here for one word - "stop" (and "Jarvis, stop", "okay, stop") - on
synthetic voices (jarvis_stopword.py holds its numbers; the phone ships the
same numbers in assets/wakeword/stop_head.bin). Like the wake word it hears
sound and returns one number; it knows no other word. It is used only to
silence Jarvis while it is speaking: stopping speech is harmless, so it may
act before the voice check, and it does nothing else.
"""
from __future__ import annotations

import json
import math
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

try:
    import numpy as np
except Exception:  # pragma: no cover - numpy comes with sherpa-onnx
    np = None  # type: ignore

try:
    import onnxruntime as ort
except Exception:
    ort = None  # type: ignore

# ONNX Runtime's own trace events are ON by default in Microsoft's builds
# (its docs/Privacy.md; on Windows they go to ETW and, with the owner's
# Windows diagnostic-data consent, may reach Microsoft). Rule 1: nothing about
# the owner leaves the PC, so they are switched off before any model loads.
# The switch is process-wide; a missing or older onnxruntime is harmless.
if ort is not None:
    try:
        ort.disable_telemetry_events()
    except Exception:
        pass

try:
    import jarvis_framework as fw
except Exception:
    fw = None  # type: ignore

#: 80 ms at 16 kHz - the model's own step.
CHUNK = 1280
#: 1280 new samples plus 3 x 160 of the previous chunk: the mel model's
#: 512-sample window with a 160 hop turns exactly this many into 8 frames.
MEL_INPUT = CHUNK + 480
MEL_WINDOW = 76
EMB_WINDOW = 16
#: Upstream ignores the first five scores after a start.
WARMUP_SCORES = 5
SAMPLE_RATE = 16000
#: Silence put in front of a clip before scoring it. The model looks at the
#: last ~2 s, so a clip that starts with "hey Jarvis" needs something ahead
#: of it for the first scores to mean anything.
LEAD_IN_SECONDS = 1.5

MODEL_FILES = {
    "melspectrogram": "melspectrogram.onnx",
    "embedding": "embedding_model.onnx",
}
#: `wake_phrase` in [voice] -> the model file for it. Two phrases, and the
#: front end above is the same file for both. `hey_jarvis` stays first-class:
#: a PC that has only `hey_jarvis_v0.1.onnx` and the old phrase set keeps
#: waking exactly as before.
PHRASE_MODELS = {
    "hey_atlas": "hey_atlas.onnx",
    "hey_jarvis": "hey_jarvis_v0.1.onnx",
}
#: What the phrase is called on screen ("Hey Atlas").
PHRASE_TITLES = {"hey_atlas": "Hey Atlas", "hey_jarvis": "Hey Jarvis"}
#: The phrases this PC can run. Both heads are on both surfaces since
#: 2026-11-25 - the PC downloads both and the phone's APK carries both - so
#: this is no longer a PC-only list.
PC_PHRASES = ("hey_atlas", "hey_jarvis")
#: The phrases whose model the phone's APK also carries (2026-11-25): BOTH.
#: `OrtWakeModels.WAKE_FILE` names the atlas head, so that is the one the
#: phone's spotter actually scores; openWakeWord's jarvis head is carried for
#: the repository's own suites and for nothing the phone runs.
#: docs/ARCHITECTURE.md section 8 records it, and test_voice_upgrades.py
#: asserts every pinned file is in the phone's assets with the pinned hash.
PHONE_PHRASES = ("hey_atlas", "hey_jarvis")
#: The phrase the shipped framework template sets, and the fallback for a
#: config with no `wake_phrase` line. `hey_atlas` since 2026-11-25: the model
#: ships, so a fresh PC wakes on the product's own name. `hey_jarvis` is still
#: a first-class phrase (`PHRASE_MODELS`, `PC_PHRASES`) - no PC is re-pointed.
DEFAULT_PHRASE = "hey_atlas"

#: Every wake-word file Jarvis ships, with its SHA-256, publisher, version
#: and licence. The SAME files are in the phone's APK
#: (jarvis-client/app/src/main/assets/wakeword/) and on the PC (the install
#: line in backend/README.md checks these hashes on download);
#: test_voice_upgrades.py fails when the phone's copy, this table and the
#: install line disagree - one file, one hash, both apps.
#:
#: livekit-wakeword (the candidate below) ships byte-identical copies of the
#: first two - same SHA-256, checked in its repository at commit 95448a7
#: (src/livekit/wakeword/resources/) - so a detector trained with it runs on
#: this exact front end, the owner's verifier and the "stop" head included.
KNOWN_FILES = {
    "melspectrogram.onnx": {
        "sha256": "ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f",
        "publisher": "openWakeWord (github.com/dscripka/openWakeWord)", "version": "v0.5.1",
        "licence": "CC BY-NC-SA 4.0"},
    "embedding_model.onnx": {
        "sha256": "70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f",
        "publisher": "openWakeWord (derived from Google's speech_embedding, Apache-2.0)",
        "version": "v0.5.1", "licence": "CC BY-NC-SA 4.0"},
    "hey_jarvis_v0.1.onnx": {
        "sha256": "94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb",
        "publisher": "openWakeWord (github.com/dscripka/openWakeWord)", "version": "v0.5.1",
        "licence": "CC BY-NC-SA 4.0"},
    # The owner's own "Hey Atlas", trained on this PC 2026-11-18 with
    # openWakeWord's openwakeword/train.py at v0.6.0 (commit
    # c8ef6912c5feccf1037b852d9bc6c7ed644135ba, Apache-2.0) - NOT livekit-wakeword,
    # which is still the scaffolded fallback (tools/train_wakeword.py) and has
    # produced nothing shipped. "trained-on-this-pc" names the publisher this
    # project can actually show: the training folder's own STATUS.md/REPORT.md
    # and model_identity.json record the config, the commit and this hash.
    # Version is the training run's own, not v0.5.1: the version line says
    # v0.5.1 above because those files ARE openWakeWord's release.
    "hey_atlas.onnx": {
        "sha256": "0dbe0aa5daf88538a4d368b5df1654cdaed7cb9aef8110a600735f6389ce2fbd",
        "publisher": "trained on this PC with openWakeWord's train.py v0.6.0",
        "version": "atlas-1 (run 2026-11-18)",
        "licence": "CC BY-NC-SA 4.0"},
}

# --------------------------------------------------------------------------
#   The candidate: a newer "hey Jarvis" detector (livekit-wakeword)
# --------------------------------------------------------------------------
#
# livekit-wakeword (github.com/livekit/livekit-wakeword, Apache-2.0, v0.2,
# pinned to commit LIVEKIT_COMMIT) trains a new LAST model - a
# "conv-attention" head over the same 16 x 96 numbers - that its makers say
# gives about 100 times fewer false wake-ups (measured on "hey livekit", not
# on "hey Jarvis"). There is no ready-made "hey Jarvis" one: the owner trains
# it once on his PC (tools/train_wakeword.py, in its own Python, never
# Jarvis's), which writes CANDIDATE_FILE and CANDIDATE_MANIFEST next to the
# files above.
#
# NOT SWITCHED ON. spot() never uses it. Only the bake-off
# (jarvis_bakeoff.py) loads it, scores it beside today's detector on the
# same clips, and says "replace" or "keep what we have" by rules fixed
# beforehand. A "replace" is then a change here (it joins KNOWN_FILES with
# its hash, and PHRASE_MODELS) and in the phone's assets, both at once -
# never a switch, and never two detectors on screen.
#
# FAIL CLOSED. The manifest carries the SHA-256 the training wrote down; a
# file that no longer matches it, a manifest from another livekit-wakeword
# commit, or a model whose input or output is not the (1, 16, 96) -> (1, 1)
# shape this front end feeds is refused with the reason.

LIVEKIT_COMMIT = "95448a7559c453fcd87645bd67b247ffb45f85b0"
CANDIDATE_FILE = "hey_jarvis_livekit.onnx"
CANDIDATE_MANIFEST = "hey_jarvis_livekit.json"
CANDIDATE_VERSION = 1


def sha256_file(path) -> str:
    """The file's SHA-256 (the wake-word files are a few MB at most)."""
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def candidate_status() -> dict:
    """Is a trained candidate on disk, and may it be measured? File checks
    and one hash; loads nothing. {"present", "ok", "why", "file", "sha256",
    "threshold", "trained"}."""
    d = model_dir()
    f, m = d / CANDIDATE_FILE, d / CANDIDATE_MANIFEST
    out = {"present": f.is_file(), "ok": False, "why": "", "file": str(f), "sha256": "",
           "threshold": 0.5, "trained": ""}
    if not f.is_file():
        out["why"] = (f"no trained candidate yet ({CANDIDATE_FILE} is not in {d}); "
                      f"backend/README.md, \"Voice upgrades: the bake-off\", has the one line "
                      f"that trains it")
        return out
    try:
        doc = json.loads(m.read_text(encoding="utf-8"))
        if not isinstance(doc, dict) or doc.get("version") != CANDIDATE_VERSION:
            raise ValueError
    except Exception:
        out["why"] = (f"{CANDIDATE_MANIFEST} is missing or unreadable, so there is nothing to "
                      f"check {CANDIDATE_FILE} against - train it again")
        return out
    if doc.get("livekit_commit") != LIVEKIT_COMMIT:
        out["why"] = (f"it was trained with a different livekit-wakeword "
                      f"({str(doc.get('livekit_commit'))[:12] or 'unknown'}, not "
                      f"{LIVEKIT_COMMIT[:12]}) - train it again with the line in "
                      f"backend/README.md")
        return out
    try:
        got = sha256_file(f)
    except OSError as exc:
        out["why"] = f"{CANDIDATE_FILE} could not be read ({type(exc).__name__})"
        return out
    out["sha256"] = got
    if got != str(doc.get("sha256", "")).lower():
        out["why"] = (f"{CANDIDATE_FILE} is not the file the training wrote down (its SHA-256 "
                      f"is different), so it is not used - train it again")
        return out
    try:
        thr = float(doc.get("threshold", 0.5))
    except (TypeError, ValueError):
        thr = 0.5
    out.update(ok=True, threshold=min(0.99, max(0.1, thr)), trained=str(doc.get("created", "")))
    return out


def load_head(path) -> "_Models":
    """Today's front end with another last model - for the bake-off only.
    Raises ValueError, in words, for a model of the wrong shape."""
    if ort is None or np is None:
        raise ValueError("onnxruntime or numpy is not installed")
    d = model_dir()
    m = _Models({"melspectrogram": str(d / MODEL_FILES["melspectrogram"]),
                 "embedding": str(d / MODEL_FILES["embedding"]), "wake": str(path)})
    ins, outs = m.wake.get_inputs(), m.wake.get_outputs()
    shape_in = list(ins[0].shape) if len(ins) == 1 else []
    shape_out = list(outs[0].shape) if len(outs) >= 1 else []
    if len(shape_in) != 3 or shape_in[1:] != [EMB_WINDOW, 96] or len(shape_out) != 2 \
            or shape_out[1] != 1:
        raise ValueError(f"{Path(path).name} takes {shape_in} and gives {shape_out}; this "
                         f"front end needs [1, {EMB_WINDOW}, 96] in and [1, 1] out")
    return m


def _cfg(key: str, default=None):
    if fw is None:
        return default
    try:
        return fw.load_framework().get("voice", {}).get(key, default)
    except Exception:
        return default


def _config_dir() -> Path:
    if fw is not None:
        return Path(fw.CONFIG_DIR)
    import os
    return Path(os.environ.get("OPENJARVIS_CONFIG_DIR")
                or os.environ.get("JARVIS_CONFIG_DIR")
                or (Path.home() / ".openjarvis"))


def model_dir() -> Path:
    return Path(str(_cfg("wake_model_dir", "") or (_config_dir() / "voice-models" / "wakeword")))


def phrase() -> str:
    return str(_cfg("wake_phrase", DEFAULT_PHRASE) or DEFAULT_PHRASE).strip().lower()


def phrase_title() -> str:
    """"Hey Atlas" / "Hey Jarvis" - the phrase as a person writes it, for the
    sentences this module hands back. An unknown phrase is quoted as it is."""
    p = phrase()
    return PHRASE_TITLES.get(p, p)


#: "How easily Hey Atlas wakes" as the apps, chat and Live offer it
#: (the Hey Atlas review, 2026-12-12). Before this the bar could only be
#: changed by hand in `[voice] wake_threshold`. One threshold serves the PC
#: and the phone (the phone reads it from /api/voice/status), so one choice
#: changes both. Lower fires more easily: "more_sensitive" is the looser
#: choice and is the one that raises an approval card
#: (jarvis_voice_enroll mode "wake_sensitivity"); the other two apply at once.
SENSITIVITY = {"more_sensitive": 0.35, "normal": 0.5, "fewer_false_wakes": 0.65}
SENSITIVITY_TITLES = {"more_sensitive": "More sensitive", "normal": "Normal",
                      "fewer_false_wakes": "Fewer false wakes"}
SENSITIVITY_LOOSER = "more_sensitive"


def _sensitivity_path() -> Path:
    """Beside the wake switch's own state file (jarvis_speech._wake_state_path)."""
    return _config_dir() / "voice" / "wake_sensitivity.json"


def _chosen_sensitivity() -> str:
    """The choice saved by the apps, chat or Live; "" when none was made."""
    try:
        doc = json.loads(_sensitivity_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    got = doc.get("value") if isinstance(doc, dict) else None
    return got if got in SENSITIVITY else ""


def sensitivity() -> str:
    """The current choice: a saved one, or the name matching the threshold in
    use, or "custom" when `[voice] wake_threshold` holds some other number."""
    chosen = _chosen_sensitivity()
    if chosen:
        return chosen
    t = threshold()
    for name, value in SENSITIVITY.items():
        if abs(t - value) < 1e-6:
            return name
    return "custom"


def set_sensitivity(value: str) -> None:
    """Saves the choice. ValueError for a name that is not a choice. The card
    for the looser one is the caller's (jarvis_voice_enroll.stage_setting)."""
    if value not in SENSITIVITY:
        raise ValueError(f"not a wake sensitivity: {value!r}")
    # The spotter writes nothing itself (test_wakeword's quiet check), so the
    # one saved choice is written by jarvis_speech, the owner of the wake
    # switch's file beside it.
    import jarvis_speech
    jarvis_speech.save_wake_sensitivity(_sensitivity_path(), value)


class SensitivitySetting:
    """The few names jarvis_voice_enroll.stage_setting reads from a settings
    owner (`_CHOICES`, `LOOSER`, `settings()`, `is_loosening()`,
    `set_setting()`), so the sensitivity goes through the SAME staging, card
    and withdrawal rules as every other voice choice without a change to
    jarvis_voice.py."""

    KEY = "wake_sensitivity"
    _CHOICES = {KEY: tuple(SENSITIVITY)}
    LOOSER = {KEY: SENSITIVITY_LOOSER}
    VERY_STRICT = ""

    def settings(self) -> dict:
        return {self.KEY: sensitivity()}

    def is_loosening(self, key: str, value: str) -> bool:
        return key == self.KEY and value == SENSITIVITY_LOOSER

    def set_setting(self, key: str, value: str, approved: bool = False) -> None:
        if key != self.KEY:
            raise ValueError(f"not this setting: {key!r}")
        if value == SENSITIVITY_LOOSER and not approved:
            raise ValueError("more sensitive needs your approval first")
        set_sensitivity(value)


def threshold() -> float:
    chosen = _chosen_sensitivity()
    if chosen:
        # The apps' / chat's choice wins over the hand-written number: it is
        # the newer, explicit act, and the apps show it.
        return SENSITIVITY[chosen]
    try:
        t = float(_cfg("wake_threshold", 0.5))
    except (TypeError, ValueError):
        return 0.5
    # Below 0.1 almost anything fires; above 0.99 almost nothing does. Neither
    # is a setting anyone means, so it is held inside the useful range.
    return min(0.99, max(0.1, t))


def model_paths() -> dict:
    d = model_dir()
    wake = str(_cfg("wake_model", "") or "")
    if not wake:
        name = PHRASE_MODELS.get(phrase())
        wake = str(_resolve_model(name)) if name else ""
    return {"melspectrogram": str(d / MODEL_FILES["melspectrogram"]),
            "embedding": str(d / MODEL_FILES["embedding"]),
            "wake": wake}


def shipped_model_dir() -> Path:
    """Where this checkout/base keeps a wake model it ships (2026-11-25).

    Two places, because the same module runs in two shapes: a repository
    checkout keeps it in `backend/wakeword/`, and a live install has it
    flattened beside the module by the installer (the same "leaf name"
    rule `backend/static/` follows). The owner's own model folder always
    wins over both - see `_resolve_model`."""
    here = Path(__file__).resolve().parent
    return here / "wakeword" if (here / "wakeword").is_dir() else here


def _resolve_model(name: str) -> Path:
    """The file for `name`: the owner's model folder first, then the copy
    shipped beside this module. Never raises; a name that is nowhere still
    comes back as a path, so `status()` can say where it looked."""
    for p in (model_dir() / name, shipped_model_dir() / name):
        if p.is_file():
            return p
    return model_dir() / name


def verify_model(path, name: str = "") -> tuple:
    """(is this the file KNOWN_FILES pins?, why not). Reads the whole file.

    This is what stops a half-downloaded or hand-edited model from running
    and scoring nonsense: a missing file, a file whose bytes differ from the
    pinned SHA-256, and a file this module has no pin for are all refused,
    each with one plain sentence."""
    p = Path(path)
    info = KNOWN_FILES.get(name or p.name)
    if info is None:
        return False, (f"{p.name} is not a wake-word file this build knows, so it is "
                       f"not used")
    if not p.is_file():
        return False, (f"{p.name} is not in {p.parent} - the file that ships with Jarvis "
                       f"is missing, so nothing can listen for {PHRASE_TITLES.get(phrase(), phrase())}")
    try:
        got = sha256_file(p)
    except OSError as exc:
        return False, f"{p.name} could not be read ({type(exc).__name__}), so it is not used"
    if got != info["sha256"]:
        return False, (f"{p.name} is not the file this build ships (its SHA-256 does not "
                       f"match), so it is not used - replace it with the one from the "
                       f"install line in backend/README.md")
    return True, ""


def status() -> dict:
    """Cheap: file checks and one hash of the last model. No model loads."""
    paths = model_paths()
    missing = [k for k, p in paths.items() if not p or not Path(p).is_file()]
    bad = ""
    if paths["wake"] and Path(paths["wake"]).is_file():
        ok, bad = verify_model(paths["wake"], PHRASE_MODELS.get(phrase(), ""))
        if not ok:
            missing = missing or ["wake"]
    if ort is None or np is None:
        why = ("the onnxruntime package is not installed in the Python that "
               "runs Jarvis (python -m pip install onnxruntime)")
    elif not paths["wake"]:
        why = (f"there is no model for wake_phrase = {phrase()!r}. This build knows "
               + ", ".join(f'"{k}"' for k in PC_PHRASES)
               + f'; set [voice] wake_phrase to one of those')
    elif bad:
        why = bad
    elif missing:
        why = (f"the wake-word model files are not on disk yet (looked in "
               f"{model_dir()} and {shipped_model_dir()})")
    else:
        why = ""
    return {"available": not why, "engine": "openWakeWord (ONNX Runtime)",
            "phrase": phrase(), "title": PHRASE_TITLES.get(phrase(), phrase()),
            "threshold": threshold(), "sensitivity": sensitivity(), "why": why,
            "model_dir": str(model_dir())}


# --------------------------------------------------------------------------
#   The models. Loaded once, on first real use, never to answer status().
# --------------------------------------------------------------------------

_LOCK = threading.RLock()
_UNSET = object()
_models = _UNSET


class _Models:
    def __init__(self, paths: dict):
        so = ort.SessionOptions()
        # One thread each: a clip of a few seconds is ~40 steps of three tiny
        # models, and more threads cost more to start than they save.
        so.intra_op_num_threads = 1
        so.inter_op_num_threads = 1
        prov = ["CPUExecutionProvider"]
        self.mel = ort.InferenceSession(paths["melspectrogram"], so, providers=prov)
        self.emb = ort.InferenceSession(paths["embedding"], so, providers=prov)
        self.wake = ort.InferenceSession(paths["wake"], so, providers=prov)
        self.mel_in = self.mel.get_inputs()[0].name
        self.emb_in = self.emb.get_inputs()[0].name
        self.wake_in = self.wake.get_inputs()[0].name

    def melspec(self, x):
        out = self.mel.run(None, {self.mel_in: x[None, :].astype(np.float32)})[0]
        return np.squeeze(out, axis=(0, 1)) / 10.0 + 2.0

    def embed(self, frames):
        out = self.emb.run(None, {self.emb_in: frames[None, :, :, None].astype(np.float32)})[0]
        return out.reshape(-1, 96)

    def score(self, feats):
        return float(self.wake.run(None, {self.wake_in: feats[None].astype(np.float32)})[0].reshape(-1)[0])


def _load():
    global _models
    with _LOCK:
        if _models is _UNSET:
            if not status()["available"]:
                _models = None
            else:
                try:
                    _models = _Models(model_paths())
                except Exception:
                    # A corrupt or wrong file: no spotter, said by status()'s
                    # caller as "could not load", never a crash.
                    _models = None
        return _models


def reload() -> None:
    global _models
    with _LOCK:
        _models = _UNSET
    _STOP_CACHE.clear()
    # Also forget loaded verifiers: reload() is "forget the models", and a
    # clear/re-enrol deletes the files those verifiers were read from.
    with _LOCK:
        _VER_CACHE.clear()


class Spotter:
    """openWakeWord's streaming front end, fed 16 kHz int16-valued samples.

    `feed()` takes any number of samples and returns one score per full
    80 ms step completed. Stateful, one per stream; not thread-safe.
    """

    def __init__(self, models: "_Models"):
        self.m = models
        self.reset()

    def reset(self) -> None:
        self.raw = np.zeros(480, dtype=np.float32)
        self.pending = np.zeros(0, dtype=np.float32)
        self.mel = np.ones((MEL_WINDOW, 32), dtype=np.float32)
        # Upstream fills the embedding buffer from 4 s of low noise; silence
        # does the same job (the first scores are ignored either way) and is
        # the same on every device, which noise from a random generator is not.
        spec = self.m.melspec(np.zeros(SAMPLE_RATE * 4, dtype=np.float32))
        wins = np.stack([spec[i:i + MEL_WINDOW]
                         for i in range(0, spec.shape[0] - MEL_WINDOW + 1, 8)])
        self.feats = self.m.emb.run(None, {self.m.emb_in: wins[..., None].astype(np.float32)})[0].reshape(-1, 96)
        self.steps = 0

    def feed(self, samples, windows: Optional[list] = None) -> list:
        """`windows`, if given, gets the 16 x 96 window each score was made
        from, in step with the scores (for the verifier)."""
        x = np.concatenate([self.pending, np.asarray(samples, dtype=np.float32)])
        scores = []
        n = (len(x) // CHUNK) * CHUNK
        for i in range(0, n, CHUNK):
            self.raw = np.concatenate([self.raw, x[i:i + CHUNK]])[-MEL_INPUT:]
            self.mel = np.vstack([self.mel, self.m.melspec(self.raw)])[-(MEL_WINDOW + 8 * 10):]
            self.feats = np.vstack([self.feats, self.m.embed(self.mel[-MEL_WINDOW:])])[-(EMB_WINDOW * 2):]
            s = self.m.score(self.feats[-EMB_WINDOW:])
            self.steps += 1
            scores.append(0.0 if self.steps <= WARMUP_SCORES else s)
            if windows is not None:
                windows.append(self.feats[-EMB_WINDOW:].copy())
        self.pending = x[n:]
        return scores


# --------------------------------------------------------------------------
#   Resampling - the desktop records at its microphone's own rate.
# --------------------------------------------------------------------------

def to_16k(samples, sample_rate: int):
    """float samples at `sample_rate` -> float samples at 16 kHz.

    A windowed-sinc low-pass first, so a 48 kHz microphone's energy above
    8 kHz is removed rather than folded down into the speech band, then
    linear interpolation onto the 16 kHz grid.
    """
    x = np.asarray(samples, dtype=np.float32)
    sr = int(sample_rate or SAMPLE_RATE)
    if sr == SAMPLE_RATE or len(x) == 0:
        return x
    if sr > SAMPLE_RATE:
        cutoff = 0.45 * SAMPLE_RATE / sr          # cycles per input sample
        taps = 63
        n = np.arange(taps) - (taps - 1) / 2
        h = 2 * cutoff * np.sinc(2 * cutoff * n) * np.hanning(taps)
        h /= h.sum()
        x = np.convolve(x, h.astype(np.float32), mode="same")
    n_out = int(round(len(x) * SAMPLE_RATE / sr))
    if n_out <= 1:
        return x[:1]
    pos = np.arange(n_out) * (sr / SAMPLE_RATE)
    return np.interp(pos, np.arange(len(x)), x).astype(np.float32)


# --------------------------------------------------------------------------
#   One clip
# --------------------------------------------------------------------------

@dataclass
class Spot:
    #: A spotter ran on the clip. False: no models, or they failed to load.
    ran: bool
    heard: bool = False
    score: float = 0.0
    #: Seconds into the clip where the best score landed (end of the phrase).
    at: float = 0.0
    threshold: float = 0.5
    why: str = ""
    #: The owner's verifier decided (there is one, and the first model was
    #: at least a little interested). Its best probability is
    #: `verifier_score`; `score` stays the first model's.
    verified: bool = False
    verifier_score: float = 0.0


def _clip_steps(models, samples, sample_rate: int):
    """(scores, windows) for one clip, streamed exactly as spot() does."""
    x = to_16k(samples, sample_rate)
    lead = np.zeros(int(LEAD_IN_SECONDS * SAMPLE_RATE), dtype=np.float32)
    # Half a second of silence after, so a phrase at the very end of the clip
    # has its last step scored.
    tail = np.zeros(SAMPLE_RATE // 2, dtype=np.float32)
    pcm = np.clip(np.concatenate([lead, x, tail]), -1.0, 1.0) * 32767.0
    windows: list = []
    with _LOCK:
        scores = Spotter(models).feed(pcm, windows)
    return np.asarray(scores, dtype=np.float32), windows


def spot(samples, sample_rate: int = SAMPLE_RATE, mic: str = "") -> Spot:
    """Is "hey Jarvis" anywhere in this clip? `samples` are floats in -1..1.

    With the owner's verifier for `mic` (or the one without a mic), it has
    the last word on every step where the first model scored at least
    VERIFIER_GATE - openWakeWord's own rule for custom verifiers."""
    thr = threshold()
    if np is None:
        return Spot(False, threshold=thr, why="numpy is not installed")
    models = _load()
    if models is None:
        why = status()["why"] or "the wake-word models could not be loaded"
        return Spot(False, threshold=thr, why=why)
    scores, windows = _clip_steps(models, samples, sample_rate)
    if not len(scores):
        return Spot(True, threshold=thr)
    best = int(np.argmax(scores))
    score = float(scores[best])
    at = max(0.0, (best + 1) * CHUNK / SAMPLE_RATE - LEAD_IN_SECONDS)
    ver = load_verifier(mic)
    gated = [i for i, s in enumerate(scores) if s >= VERIFIER_GATE]
    if ver is None or not gated:
        return Spot(True, heard=score >= thr, score=round(score, 4),
                    at=round(at, 2), threshold=thr)
    probs = ver.probabilities(np.stack([windows[i] for i in gated]))
    k = int(np.argmax(probs))
    v = float(probs[k])
    at = max(0.0, (gated[k] + 1) * CHUNK / SAMPLE_RATE - LEAD_IN_SECONDS)
    return Spot(True, heard=v >= ver.threshold, score=round(score, 4), at=round(at, 2),
                threshold=thr, verified=True, verifier_score=round(v, 4))


# --------------------------------------------------------------------------
#   "Stop": a second head on the same sound fingerprint
# --------------------------------------------------------------------------

STOP_MAGIC = b"JSTOP1\x00\x00"


def parse_stop_head(raw: bytes) -> dict:
    """The stop head's numbers from its file format (shared with the phone's
    assets/wakeword/stop_head.bin): 8-byte magic, int32 hidden size, int32
    input size (1536), then float32 little-endian W1 b1 g1 c1 W2 b2 g2 c2 W3
    b3 (W as [in][out]). Raises ValueError on anything else."""
    if len(raw) < 16 or raw[:8] != STOP_MAGIC:
        raise ValueError("not a stop-word head")
    h = int.from_bytes(raw[8:12], "little")
    d = int.from_bytes(raw[12:16], "little")
    if not (1 <= h <= 512 and d == EMB_WINDOW * 96):
        raise ValueError("stop-word head has the wrong shape")
    shapes = [("W1", (d, h)), ("b1", (h,)), ("g1", (h,)), ("c1", (h,)),
              ("W2", (h, h)), ("b2", (h,)), ("g2", (h,)), ("c2", (h,)),
              ("W3", (h, 1)), ("b3", (1,))]
    need = sum(int(np.prod(s)) for _, s in shapes) * 4
    if len(raw) != 16 + need:
        raise ValueError("stop-word head is the wrong length")
    flat = np.frombuffer(raw[16:], dtype="<f4")
    if not np.all(np.isfinite(flat)):
        raise ValueError("stop-word head holds a non-number")
    out, at = {}, 0
    for name, shape in shapes:
        n = int(np.prod(shape))
        out[name] = flat[at:at + n].reshape(shape).astype(np.float64)
        at += n
    return out


def stop_probabilities(head: dict, windows):
    """The head's forward pass: two Linear -> LayerNorm -> ReLU, a Linear, a
    sigmoid - the same arithmetic as the phone's StopWord.kt."""
    x = np.asarray(windows, dtype=np.float64).reshape(len(windows), -1)

    def ln(a, g, c):
        mu = a.mean(axis=1, keepdims=True)
        var = a.var(axis=1, keepdims=True)
        return (a - mu) / np.sqrt(var + 1e-5) * g + c
    r1 = np.maximum(ln(x @ head["W1"] + head["b1"], head["g1"], head["c1"]), 0)
    r2 = np.maximum(ln(r1 @ head["W2"] + head["b2"], head["g2"], head["c2"]), 0)
    z = np.clip((r2 @ head["W3"] + head["b3"]).reshape(-1), -60, 60)
    return 1.0 / (1.0 + np.exp(-z))


_STOP_CACHE: dict = {}


def _stop_head():
    """(head, threshold) from jarvis_stopword.py, or None."""
    if "head" not in _STOP_CACHE:
        try:
            import jarvis_stopword
            _STOP_CACHE["head"] = (parse_stop_head(jarvis_stopword.head_bytes()),
                                   float(jarvis_stopword.THRESHOLD))
        except Exception:
            _STOP_CACHE["head"] = None
    return _STOP_CACHE["head"]


def stop_status() -> dict:
    loaded = _stop_head() if np is not None else None
    if loaded is None:
        return {"available": False, "threshold": 0.0,
                "why": "jarvis_stopword.py is missing or unreadable"}
    return {"available": bool(status()["available"]), "threshold": loaded[1],
            "why": "" if status()["available"] else status()["why"]}


def spot_stop(samples, sample_rate: int = SAMPLE_RATE) -> Spot:
    """Is the stop word in this clip? One number per 80 ms step, the best is
    `score`. Only the caller decides what a short clip with it means."""
    loaded = _stop_head() if np is not None else None
    if loaded is None:
        return Spot(False, why="the stop-word model is not installed (jarvis_stopword.py)")
    head, thr = loaded
    models = _load()
    if models is None:
        return Spot(False, threshold=thr,
                    why=status()["why"] or "the wake-word models could not be loaded")
    scores, windows = _clip_steps(models, samples, sample_rate)
    if not windows:
        return Spot(True, threshold=thr)
    # The first scores after a start are primed on silence (WARMUP_SCORES).
    probs = stop_probabilities(head, np.stack(windows))
    probs[:WARMUP_SCORES] = 0.0
    best = int(np.argmax(probs))
    p = float(probs[best])
    at = max(0.0, (best + 1) * CHUNK / SAMPLE_RATE - LEAD_IN_SECONDS)
    return Spot(True, heard=p >= thr, score=round(p, 4), at=round(at, 2), threshold=thr)


# --------------------------------------------------------------------------
#   The owner's verifier: a second stage that knows the owner's "hey Jarvis"
# --------------------------------------------------------------------------

#: The first model must score at least this for the verifier to be asked
#: (openWakeWord's `custom_verifier_threshold`).
VERIFIER_GATE = 0.1
#: The verifier's own bar. 0.4, not openWakeWord's 0.5: with every Kokoro
#: voice in turn as "the owner", 0.4 let all 33 of the owners' own "hey
#: Jarvis" clips through and 21 of 330 other voices'; 0.5 turned 4 of the
#: owners away (13 of 330 others through). Refusing the owner is the
#: failure people notice, and the full voice check still follows.
VERIFIER_THRESHOLD = 0.4
VERIFIER_VERSION = 1
#: Fewer "hey Jarvis" training sentences than this that the spotter heard,
#: and no verifier is built - it would learn one recording, not a voice.
MIN_VERIFIER_CLIPS = 2
#: openWakeWord's own C for its verifier's logistic regression is 0.001 (a
#: lot of smoothing). With the bank of other voices, 0.01 separated the
#: owner from the others best at the bar above; 0.003 needed a bar so low
#: (0.2) to keep every owner that 38 of 330 others got through. Measured on
#: synthetic voices - backend/README.md, "Voice, part two".
VERIFIER_C = 0.01
#: A "hey Jarvis" sentence's windows this many steps (80 ms each) after
#: the phrase are the owner saying something else - negatives.
_AFTER_PHRASE = 20


def _voice_dir() -> Path:
    """The folder the voice print is in (jarvis_voice.PROFILE_PATH's), so
    the verifier always sits beside the voice it was trained with - also
    when a test points the voice print somewhere temporary."""
    try:
        import jarvis_voice
        return Path(jarvis_voice.PROFILE_PATH).parent
    except Exception:
        return _config_dir() / "voice"


def verifier_path(mic: str = "") -> Path:
    """voice/wake-verifier.json, or wake-verifier-<mic>.json - beside the
    voice print, which is where the rest of the owner's voice lives."""
    safe = "".join(c for c in str(mic or "").lower() if c.isalnum())[:16]
    name = f"wake-verifier-{safe}.json" if safe else "wake-verifier.json"
    return _voice_dir() / name


class Verifier:
    """A loaded verifier: logit = window . w + b, over the flattened 16 x 96
    window (the standard-scaling is folded into w and b when saved)."""

    def __init__(self, doc: dict):
        w = np.asarray(doc["w"], dtype=np.float64)
        if w.shape != (EMB_WINDOW * 96,) or not np.all(np.isfinite(w)):
            raise ValueError("verifier weights have the wrong shape")
        self.w = w
        self.b = float(doc["b"])
        if not math.isfinite(self.b):
            raise ValueError("verifier bias is not a number")
        self.threshold = min(0.99, max(0.05, float(doc.get("threshold", VERIFIER_THRESHOLD))))
        self.positives = int(doc.get("positives", 0))
        self.mic = str(doc.get("mic", ""))
        #: The model file it was trained against, so a phrase change can be
        #: seen rather than guessed (see `_verifier_for_current_phrase`).
        self.model = str(doc.get("model", ""))

    def probabilities(self, windows):
        x = np.asarray(windows, dtype=np.float64).reshape(len(windows), -1)
        z = np.clip(x @ self.w + self.b, -60, 60)
        return 1.0 / (1.0 + np.exp(-z))


_VER_CACHE: dict = {}


def forget_verifiers() -> None:
    """Drop every loaded "hey Jarvis" verifier (the 2026-10-20 #625 slice).

    A verifier is a speaker model: after the owner clears or replaces their
    voice training its file is deleted, and a process that already loaded it
    must not keep using the old voice from memory. The next load() checks the
    disk again, so after a clear it answers None (no verifier) at once."""
    with _LOCK:
        _VER_CACHE.clear()


def _read_verifier(p: Path) -> Optional[Verifier]:
    try:
        st = p.stat()
    except OSError:
        return None
    key = (str(p), st.st_size, st.st_mtime_ns)
    with _LOCK:
        if key in _VER_CACHE:
            return _VER_CACHE[key]
    try:
        # Sealed at rest (audit D2/M2). The helper also migrates a legacy
        # plaintext verifier to the sealed envelope in place; a missing key or
        # a tampered file raises, and this function's answer is "no verifier",
        # the safe direction (the first model alone decides).
        try:
            import jarvis_voice as _V
            doc = _V.read_biometric_json(p, migrate=True)
        except ImportError:
            doc = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(doc, dict) or doc.get("version") != VERIFIER_VERSION:
            raise ValueError("not a verifier this version reads")
        ver = Verifier(doc)
    except Exception:
        # Unreadable: the first model decides alone, as it did before any
        # verifier existed. verifier_status() says so.
        ver = None
    with _LOCK:
        _VER_CACHE.clear()
        _VER_CACHE[key] = ver
    return ver


def _verifier_order(mic: str = "") -> list:
    """The verifiers a clip from `mic` is checked with, in order - the same
    order as the voice prints they were trained beside (jarvis_voice
    .lookup_order): its own microphone's first, then the others."""
    m = str(mic or "").strip().lower()
    if m == "desktop":
        names = ("desktop", "phone", "")
    elif m == "phone":
        names = ("phone", "", "desktop")
    else:
        names = ("", "phone", "desktop")
    return [verifier_path(n) for n in names]


def _verifier_for_current_phrase(ver: "Verifier") -> bool:
    """Was this verifier trained on the phrase the spotter listens for now?

    A verifier is a logistic regression over the 16 x 96 windows of ONE
    phrase's sound. Switching `wake_phrase` to "hey_atlas" while a verifier
    trained on "hey Jarvis" still decided would reject the new phrase it has
    never heard - so a model id that does not match is not used, and the first
    model decides alone, exactly as when no verifier exists (2026-11-25).
    A verifier with no recorded model (older file) is trusted as before."""
    want = PHRASE_MODELS.get(phrase(), "")
    return not ver.model or not want or ver.model == want


def load_verifier(mic: str = "") -> Optional[Verifier]:
    """The first verifier in `mic`'s order that exists and belongs to the
    phrase being listened for, else None."""
    for p in _verifier_order(mic):
        if p.is_file():
            ver = _read_verifier(p)
            return ver if ver is not None and _verifier_for_current_phrase(ver) else None
    return None


def verifier_status(mic: str = "") -> dict:
    """For status(): is there a verifier, from how much, and is it readable."""
    for p in _verifier_order(mic):
        if p.is_file():
            ver = _read_verifier(p)
            if ver is None:
                return {"trained": False, "positives": 0,
                        "why": f"{p.name} could not be read - train your voice again"}
            if not _verifier_for_current_phrase(ver):
                return {"trained": False, "positives": 0,
                        "why": (f"{p.name} was trained for a different wake phrase, so it is "
                                f"not used. Say {phrase_title()} sentences and train your voice "
                                f"again to get it back")}
            return {"trained": True, "positives": ver.positives, "why": ""}
    return {"trained": False, "positives": 0,
            "why": (f"not trained yet - it is built when you train your voice, from the "
                    f"sentences that start with \"{phrase_title()}\"")}


def _fit_logistic(x, y, c: float = VERIFIER_C, iters: int = 3000):
    """L2 logistic regression by gradient descent on standardised inputs -
    scikit-learn's LogisticRegression(C=c) objective, without scikit-learn.
    Returns (w, b) for the RAW inputs, the scaling folded in."""
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    mu = x.mean(axis=0)
    sd = x.std(axis=0) + 1e-6
    z = (x - mu) / sd
    n = len(y)
    w = np.zeros(z.shape[1])
    b = 0.0
    lam = 1.0 / (c * n)
    for _ in range(iters):
        p = 1.0 / (1.0 + np.exp(-np.clip(z @ w + b, -60, 60)))
        w -= 0.1 * (z.T @ (p - y) / n + lam * w)
        b -= 0.1 * float(np.mean(p - y))
    w_raw = w / sd
    return w_raw, b - float(mu @ w_raw)


def _bank():
    """Other voices' "hey Jarvis" windows (float32, n x 1536), or None."""
    try:
        import jarvis_wakebank
        return jarvis_wakebank.windows()
    except Exception:
        return None


def build_verifier(clips, sample_rate: int = SAMPLE_RATE, mic: str = "") -> dict:
    """Builds the owner's verifier from the "Train my voice" clips (float
    samples in -1..1, one array per sentence). Never raises, never writes:
    the answer says whether it was built (`doc` is then the file's content,
    for jarvis_voice_enroll to save) and, if not, why in plain words.

    Positives are the windows where the spotter fires (>= its threshold) in
    the clips it fires on at all; negatives are every window of the other
    clips, the windows well after the phrase in the "hey Jarvis" ones, and
    the bank of other voices."""
    if np is None:
        return {"built": False, "why": "numpy is not installed"}
    models = _load()
    if models is None:
        return {"built": False, "why": status()["why"] or "the wake-word models could not be loaded"}
    thr = threshold()
    pos, neg, heard = [], [], 0
    for c in clips:
        scores, windows = _clip_steps(models, c, sample_rate)
        if not len(scores):
            continue
        if float(scores.max()) >= thr:
            heard += 1
            pos += [windows[i] for i in np.where(scores >= thr)[0]]
            neg += windows[int(np.argmax(scores)) + _AFTER_PHRASE:]
        else:
            neg += windows
    if heard < MIN_VERIFIER_CLIPS:
        return {"built": False, "clips": heard,
                "why": (f"\"{phrase_title()}\" was heard in {heard} of the sentences; it needs "
                        f"at least {MIN_VERIFIER_CLIPS}")}
    bank = _bank()
    x = [np.asarray(w, dtype=np.float32).reshape(-1) for w in pos + neg]
    y = [1] * len(pos) + [0] * len(neg)
    if bank is not None and len(bank):
        x += list(np.asarray(bank, dtype=np.float32))
        y += [0] * len(bank)
    w, b = _fit_logistic(np.stack(x), np.asarray(y))
    doc = {"version": VERIFIER_VERSION, "model": PHRASE_MODELS.get(phrase(), ""),
           "mic": str(mic or ""), "w": [round(float(v), 7) for v in w], "b": float(b),
           "threshold": VERIFIER_THRESHOLD, "gate": VERIFIER_GATE,
           "positives": len(pos), "negatives": len(y) - len(pos), "clips": heard,
           "bank": int(len(bank)) if bank is not None else 0, "created": time.time()}
    return {"built": True, "clips": heard, "positives": len(pos), "bank": doc["bank"],
            "doc": doc}


# --------------------------------------------------------------------------
#   The words, once the owner check has passed and the clip is transcribed.
# --------------------------------------------------------------------------

import re  # noqa: E402

#: How speech-to-text writes the name after "hey"/"hi"/"okay". The check is
#: per PHRASE: the words have to agree with the model that fired, so a PC
#: configured for one name does not wake on the other's word.
_NAME = re.compile(r"^(j[ae]r?v[iu]s|jarvis's|jervis)$")
#: Speech-to-text also writes a quick "Atlas" as "Atlus", "Atlis" or
#: "Adlas" (field test 2026-12-18, finding 3). Those are taken too: the
#: acoustic model has already heard "Hey Atlas" before any words exist, and
#: the name must still sit first, second or after "hey"/"okay".
_NAME_ATLAS = re.compile(r"^(atlas|atlas's|atlass|atlus|atlis|adlas)$")
#: The names each configured phrase accepts. A tuple, because one phrase
#: accepts more than one: `hey_atlas` takes "atlas" AND the old spoken name,
#: "jarvis" - a ONE-WAY LEGACY ALIAS (2026-11-26, the owner's ruling). One way
#: on purpose: a PC configured `hey_jarvis` has the old acoustic model loaded,
#: so a transcript saying "Atlas" is not something it can have heard, and
#: accepting it would claim a hearing the PC does not have. There is no expiry
#: and no switch - the old name stays accepted for the product's name.
_NAMES = {"hey_jarvis": (_NAME,), "hey_atlas": (_NAME_ATLAS, _NAME)}
#: A phrase this build does not know matches nothing (an unknown phrase must
#: never wake on some other phrase's word).
_NO_NAME = re.compile(r"(?!)")
_CUES = {"hey", "hi", "hello", "ok", "okay", "yo", "oi", "hay", "a"}


def _names() -> tuple:
    """The name(s) this PC's configured phrase accepts (`_NAMES`). An unknown
    phrase gets `_NO_NAME`, which matches no word."""
    return _NAMES.get(phrase()) or (_NO_NAME,)


def split_wake(text: str) -> tuple:
    """(was the wake phrase at the start of this?, the words after it).

    The spotter only says a clip SOUNDED like the phrase. The transcript is
    the second opinion, and the one that stops "the computer in that film was
    called Atlas" from counting: the name must be the first or second word,
    or come straight after "hey"/"hi"/"okay". The phone's clip includes a
    little audio from before the phrase, so the second rule matters.

    WHICH name counts is `[voice] wake_phrase` (2026-11-25): "atlas" for
    "hey_atlas", "jarvis" for "hey_jarvis" - and `hey_atlas` also accepts
    "jarvis", the one-way legacy alias (2026-11-26, `_NAMES`). A phrase this
    build does not know accepts neither, so a typo in the config cannot wake
    on the wrong word."""
    text = text or ""
    names = _names()
    words = list(re.finditer(r"[A-Za-z']+", text))
    for i, m in enumerate(words):
        if not any(n.match(m.group(0).lower()) for n in names):
            continue
        prev = words[i - 1].group(0).lower() if i else ""
        if i <= 1 or prev in _CUES:
            rest = re.sub(r"^[\s,.;:!?\-]+", "", text[m.end():]).strip()
            if not re.search(r"[A-Za-z0-9]", rest):
                rest = ""
            return True, rest
        return False, ""
    return False, ""


if __name__ == "__main__":
    for k, v in status().items():
        print(f"  {k:<12} {v}")
