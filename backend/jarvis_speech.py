"""jarvis_speech.py - hear it, verify it's the owner, say it back.

NEW MODULE, not a patch. `jarvis_speech.py` does not exist anywhere handed
over (docs/ARCHITECTURE.md §10 says so plainly), so there is nothing here to
patch against - this ships as a whole file, the way `jarvis_research.py` did.

It exists to make real the interface `jarvis_hud.py`'s four `/api/voice/*`
routes already expect (see `backend/voice-503.patch` and
`backend/test_voice_503.py`, both written before this file existed, against a
missing module):

    jarvis_speech.status()                 -> dict
    jarvis_speech.hear(raw, source=...)    -> Heard  (raw = one complete WAV)
    jarvis_speech.hear(raw, source=..., mic="phone"|"desktop")   since 2026-09-24:
        which microphone, so the clip is checked against that microphone's
        own voice print (voice-mic.patch passes `?mic=`; TAKES_MIC says so)
    jarvis_speech.say(text)                -> bytes | None  (a WAV)
        since 2026-09-28 a Kokoro WAV may end with a "jmth" chunk after its
        sound: the animals' mouth shapes from Kokoro's own timing
        (jarvis_mouth.py, docs/LIPSYNC.md) - on Kokoro v1.0 as well since
        2026-09-29; status()'s tts.mouth says if they can be made on this
        PC, or why not
        since 2026-09-24 in the owner's chosen custom voice when there is one
        (jarvis_voices.py: ZipVoice on the processor, or F5-TTS on the second
        card), falling back to Kokoro with the reason recorded; every call's
        timing is kept in memory (say_timings(), status()'s tts.timings)
    jarvis_speech.set_wake_enabled(bool)   -> {"ok": bool, ...}
    jarvis_speech.barge_in(raw, mic=...)   -> {"stop": bool, "reason", ...}
        since 2026-09-24 (voice-flow.patch, ?source=barge_in): while Jarvis
        talks, "is that the owner's voice (or the word stop)? then stop" -
        NEVER transcribed; jarvis_voice_flow.py decides
    jarvis_speech.moment_reply()           -> (200, WAV) | (503, dict)
        the "One moment." clip in the voice in use now (GET /api/voice/moment)
    hear(..., waited_ms=...)               TAKES_WAIT: the app's own wait for the
        owner to finish, kept only as a number in status()'s flow.timings

ORDER MATTERS, and this is the one invariant that must never move: `hear()`
verifies the SPEAKER through `jarvis_voice` before any transcript is USED.
Since 2026-10-20 it is "before it is used", not "before it is made": the
owner chose the voice-latency work order's Opt 3.1, so when a speech-to-text
engine is installed the transcription is STARTED beside the owner check and
thrown away if the check fails (`_EarlyStt.discard()` - the words never leave
that object, so unverified speech is still never returned, logged, stored,
learned from or sent to any model). "A voice that is not the owner's is never
turned into words it keeps - refusing after transcribing would leave a
stranger's speech in memory on the way to saying no" (the same comment
already lives beside the route that calls this). What changed is that the
local model may now run beside the check and its answer is dropped unread,
saving ~140 ms on every clip the owner speaks. The safe failure is still to
say nothing back, not to say something quietly wrong.

THE ONE EXCEPTION, and it is one surface (the owner's request of 2026-11-02):
the phone's own mic press - a clip with `source=push_to_talk` AND
`mic="phone"`, and nothing else - does not run step 4 below, and the "too
short to be sure it was you" refusal that exists only to feed that check is
skipped with it. The owner's words: "when i do the mic press to make a short
verbal message to jarvis, dont have it confirm my voice through the voice
id". The press on his own paired phone is the act, the way typing is; the
voice check used to stand between that press and the question, and what it
also bought - a private, memory or sensitive answer READ ALOUD, and a fact
learned without a card - is still refused, because such a reply says
`strictness: ""` and `mode: "quick_message"` (`_QuickMessage` below), and
both `_really_checked` and `jarvis_auto_learn.check_voice` answer no to
that. EVERY other surface still checks every clip: Jarvis Live's
`source=live` clips, the phone's `source=wake_word` clips, the desktop's
talk button (`mic="desktop"`), and a clip that does not name its microphone
(fail closed). Live's own gate is untouched
(`jarvis_live._default_voice_ready`), and so is the phone's button gate
(`listening.push_to_talk`: a trained print, the voice-ID model and
speech-to-text). The exception does not open Jarvis Live either: "let's
talk" from that press is an ordinary message, because Live's own rule is
"NO LIVE WITHOUT A REAL VOICE CHECK" - the app's Start control and
"Hey Jarvis, let's talk" are the doors.

The whole order, since 2026-09-23 (each step can only refuse, never add):

    0. source=barge_in (2026-09-24): Jarvis is talking; barge_in() answers
       "stop or not" and NOTHING below runs - no speech-to-text, ever
       source=talk_to_type (2026-09-28): with the owner's talk-to-type
       switch off, refused here and NOTHING below runs; with it on, every
       step below runs as for the talk button, and the words come back
       cleaned of "um"/"uh" and are never noted for chat history
    1. read the WAV                      bad file        -> refused
    2. Silero VAD: is there speech?      only noise      -> refused, nothing else runs
    3. wake word (source=wake_word only): is it switched on, and is
       "hey Jarvis" in the clip?         no              -> refused, not checked, not transcribed
       (once "Train my voice" has built it, the owner's own verifier
       has the last word here - jarvis_wakeword.py, "THE OWNER'S OWN")
       3a, since 2026-09-28 ("Better voice"), only with the owner's
       `wake_confirm = "both"`: a second, differently-built detector
       (microWakeWord, jarvis_microwake.py) must hear it too, within a
       second -> else refused, not checked, not transcribed. It can only
       say no. Not installed: the first decides alone, and status() says so.
       Just before it, since 2026-09-24: a SHORT clip that is the stop
       word ("stop", "Jarvis, stop") answers `stop: true` and nothing
       else - the desktop silences Jarvis's reply. Stopping speech is
       harmless, so it needs no voice check; it is never transcribed, never
       sent to the chat, and does nothing but stop the speaking.
       3b, since 2026-09-24 (the stricter check): less speech than a
       command needs (jarvis_voice.MIN_COMMAND_SECONDS: 2 s very strict,
       1.5 s balanced) -> refused, not checked, not transcribed: "say a
       little more". A short wake-word clip that is only "hey Jarvis"
       still goes on (it opens the listening window, step 6); a short one
       with a command in it is refused after step 5, its words dropped.
       Not for the phone's mic press: nothing is checked there (above).
    4. the owner check (jarvis_voice)    not the owner   -> refused
       The phone's mic press skips this step and step 3b (above).
       since 2026-10-20 steps 4 and 5 run AT THE SAME TIME when a
       speech-to-text engine is installed: the words are made beside the
       check and DISCARDED unless it passes - never returned, logged,
       stored, learned from or sent to a model. The delay numbers still
       report the transcription's own length (`steps["stt"]`).
    5. speech-to-text (its words are used only after step 4 said owner)
    6. wake word only: does the transcript START with "hey Jarvis"? The
       spotter heard something like it; this is the second opinion that
       stops "the computer in that film was called Jarvis" counting.
    7. wake word only, since 2026-09-27: the same words heard by the
       owner's OTHER device (a passing clip from another microphone,
       within SAME_WAKE_SECONDS) and already acted on there -> refused
       with `other_device`, no words kept. And the listening window step
       6 opens belongs to the microphone that opened it.

JARVIS LIVE, since 2026-09-28 (jarvis_live.py, docs/LIVE-DESIGN.md): a
conversation the owner starts and stops. A clip sent with `source=live`
needs no "hey Jarvis" - and that is the ONLY difference. Before step 1 it
is refused, never looked at, unless a Live session is on for THAT
microphone and not paused (a card waiting, or too many other voices);
then every step above runs in the same order: speech found, long enough
(3b - "say a bit more", the short line at most once a minute), THE OWNER
CHECK, and speech-to-text beside it (the words are used only if the check
passed). Its words may end Live ("that's all for now") or extend it ("20
more minutes") - jarvis_live.phrase(), only after the owner check. "Hey
Jarvis, let's talk" (or the talk button's
"let's talk") starts Live on the device that heard it, also only after the
owner check. The phone's mic press is not checked (the exception above), so
its words do not open Live: they are an ordinary message, and Live still
needs a passed check or the app's own Start control. While Live is on one
device, the OTHER device's "hey Jarvis"
clips are dropped before the spotter (`other_device`, "Live is on your
phone"). The owner's answer of 2026-09-28: under "only trust the talk
button" a Live clip is trusted like the talk button unless the voice
setting `hands_free_live` says otherwise (jarvis_voice.hands_free_trusted).

Engines: sherpa-onnx for speech-to-text, Kokoro speech and Silero VAD, per
docs/ARCHITECTURE.md §11; the owner check is `jarvis_voice.py`; the wake word
is `jarvis_wakeword.py` (openWakeWord's "hey jarvis" model on ONNX Runtime -
that module says why that one). Nothing here uses the graphics card.

SPEECH-TO-TEXT: sherpa-onnx, and nothing else. The shipped TOML used to say
`stt_engine = "faster-whisper"` / `stt_model = "small.en"` - an engine no code
in this project has ever spoken. That line was the reason push-to-talk could
never be transcribed. The default is now "sherpa-onnx"; a config still
naming faster-whisper gets a status note that says which line to change
(backend/README.md's install step changes it for you). The model on disk is
recognised by its files, so the install is "put the files in the folder":

    voice-models/stt/encoder*.onnx + decoder*.onnx + joiner*.onnx + tokens.txt
        -> NeMo Parakeet TDT 0.6B v2 (the recommended one: English, with
           punctuation, ~0.1x real time on a 4-core CPU here)
    voice-models/stt/model*.onnx + tokens.txt
        -> SenseVoice (smaller, multilingual)
    `sherpa_stt_kind` under [voice] overrides the guess.

A SECOND, MULTILINGUAL PARAKEET. `csukuangfj/sherpa-onnx-nemo-parakeet-tdt-
0.6b-v3-int8` is the same NeMo transducer shape - encoder.int8.onnx,
decoder.int8.onnx, joiner.int8.onnx, tokens.txt, 670.5 MB for those four
files - so the loader above reads it with no new code, only a name to find it
by. With `[voice] sherpa_stt_parakeet_v3 = true` the same glob looks in
`voice-models/stt/parakeet-tdt-0.6b-v3/` instead. OFF by default: the English
model stays the default and today's accuracy does not move, and
`sherpa_stt_dir` still overrides both. Its test clips include Spanish
(`test_wavs/es.wav`), which is the part the English model cannot do.

NOTHING HERE DOWNLOADS IT and these weights are not in this repository, so
this switch is UNTESTED end to end against real v3 files. What test_speech.py
proves is that the folder and the fallbacks are chosen correctly - not that
v3 transcribes well, and not that it is faster. The licence and the language
count came from the work order and were NOT verified here; check both before
any of it ships (THIRD-PARTY-NOTICES.txt is where the credit would go).

THE WAKE-WORD SWITCH IS AN APPROVAL CARD, since 2026-09-23. Turning it ON
widens where Jarvis listens - `change_own_config`, tier "ask" - so
`set_wake_enabled(True)` raises one card through `jarvis_gate.check()` on a
background thread, exactly the way jarvis_voice_enroll.py raises its "replace
my voice" card, and changes nothing itself. The tier is checked before the
card and again on the answer; only tier "ask" with outcome "approved" turns it
on. Turning it OFF is immediate and never waits for a card: it only narrows
what Jarvis hears, and an off switch that could time out would leave a
microphone open. Before this, the docstring here said it applied at once
"because jarvis_gate.py's interface was not visible" - the interface
jarvis_voice_enroll.py and jarvis_skill_discovery.py already call is the one
used here.

WHAT IS NOT HERE: model files. They are tens to hundreds of megabytes of
ONNX that belong on the owner's machine, not in git. backend/README.md's
"Voice: install the models" section has one PowerShell line per model, each
checked against a SHA-256 measured from the real download. Every engine is
built lazily on first use; a missing or corrupt file is an honest "not
available" in status(), never a crash.
"""
from __future__ import annotations

import io
import json
import math
import os
import re
import threading
import time
import uuid
import wave
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Callable, Optional

try:
    import jarvis_framework as fw
except Exception:
    fw = None  # type: ignore

try:
    import jarvis_voice
except Exception:
    jarvis_voice = None  # type: ignore

try:
    import jarvis_wakeword
except Exception:
    jarvis_wakeword = None  # type: ignore

try:
    import jarvis_microwake
except Exception:
    jarvis_microwake = None  # type: ignore

try:
    import numpy as np
except Exception:
    np = None  # type: ignore

try:
    import sherpa_onnx
except Exception:
    sherpa_onnx = None  # type: ignore

try:
    import jarvis_live
except Exception:
    jarvis_live = None  # type: ignore


def _left_s(p: dict) -> float:
    """Seconds left of a waiting card's time, by the MONOTONIC clock: a clock
    that is set or synced while a card waits must not shorten or stretch it
    (time audit, 2026-09-30). `since` (wall clock) stays for display; a record
    made before this change has no `since_m` and falls back to it."""
    m = p.get("since_m")
    if isinstance(m, (int, float)) and not isinstance(m, bool):
        return p["timeout"] - (time.monotonic() - m)
    return p["since"] + p["timeout"] - time.time()


def _cfg(key: str, default=None):
    """Read `[voice]`. Same section jarvis_voice reads - its own docstring
    says the two modules "must not disagree about where it lives"."""
    if fw is None:
        return default
    try:
        return fw.load_framework().get("voice", {}).get(key, default)
    except Exception:
        return default


def _config_dir() -> Path:
    if fw is not None:
        return Path(fw.CONFIG_DIR)
    return Path(os.environ.get("OPENJARVIS_CONFIG_DIR")
                or os.environ.get("JARVIS_CONFIG_DIR")
                or (Path.home() / ".openjarvis"))


def _models_dir() -> Path:
    return _config_dir() / "voice-models"


def _wake_state_path() -> Path:
    return _config_dir() / "voice" / "wake_override.json"


#: Processor threads for speech-to-text and the voice when the owner has not
#: set `stt_threads` / `tts_threads`. 4 on a PC with cores to spare (the
#: owner's 12-core Ryzen is mostly idle while the graphics card thinks), 2 on
#: a small one. Measured 2026-09-28 (research audit, section 1.5), 2 -> 4
#: threads: a short spoken phrase 1.13 s -> 0.86 s, a 97-character sentence
#: 2.51 s -> 1.80 s, speech-to-text on a 4 s clip 0.45 s -> 0.36 s. The wake
#: word and the voice check keep one thread each (they run all the time).
DEFAULT_THREADS = max(2, min(4, (os.cpu_count() or 4) // 3))


def _threads(key: str) -> int:
    try:
        return max(1, min(8, int(_cfg(key, DEFAULT_THREADS))))
    except (TypeError, ValueError):
        return DEFAULT_THREADS


# --------------------------------------------------------------------------
#   Audio: WAV bytes in, WAV bytes out. No numpy dependency of our own - if
#   sherpa_onnx imported, numpy did too, since sherpa_onnx requires it.
# --------------------------------------------------------------------------

def _read_wav(raw: bytes):
    """One complete WAV utterance -> (float32 samples in -1..1, sample_rate).

    Returns None on anything that is not a readable 16-bit PCM WAV, rather
    than raising - `hear()` turns that into an honest Heard(False, ...)
    instead of a 500, matching "every path that is not a clean pass returns
    is_owner=False" from jarvis_voice.
    """
    if np is None:
        return None
    try:
        with wave.open(io.BytesIO(raw), "rb") as w:
            sr = w.getframerate()
            width = w.getsampwidth()
            channels = max(1, w.getnchannels())
            frames = w.readframes(w.getnframes())
    except Exception:
        return None
    if width != 2 or not frames:
        # 16-bit PCM only, matching jarvis_voice._pcm's own assumption - a
        # float/8-bit/24-bit WAV is rare from a real capture path and wrong
        # is a safer answer than a silently mis-scaled one.
        return None
    samples = np.frombuffer(frames, dtype="<i2").astype("float32") / 32768.0
    if channels > 1:
        usable = (len(samples) // channels) * channels
        samples = samples[:usable].reshape(-1, channels).mean(axis=1)
    return samples, sr


def _write_wav(samples, sample_rate: int) -> bytes:
    """float32 samples in -1..1 -> a mono 16-bit PCM WAV, in memory."""
    pcm = np.clip(samples, -1.0, 1.0)
    pcm = (pcm * 32767.0).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sample_rate))
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


# --------------------------------------------------------------------------
#   The last few voice attempts' PEAK RMS - PC help's silent-failure doctor
# --------------------------------------------------------------------------
#
# (Pillar 28, 2026-10-17.) A microphone can go digitally deaf - most often
# right after the PC wakes from sleep - and then every sample comes back
# exactly 0. Jarvis cannot tell that from a quiet room: VAD says "no speech"
# either way, so the failure is silent. This keeps each attempt's PEAK RMS (the
# root-mean-square level of the whole clip), the microphone it came from and
# when, for the last MIC_ATTEMPTS_KEPT attempts - IN MEMORY ONLY: no audio, no
# words and no clip is written, logged or kept, and it is gone when the
# backend stops. PC help reads voice_attempts_status() and reports it only
# when three attempts in a row had an RMS of exactly 0.0.

MIC_ATTEMPTS_KEPT = 3
_mic_lock = threading.Lock()
_mic_attempts: list = []        # [{"at": epoch, "peak_rms": 0.0..1.0, "device": str}]

#: The one sentence the owner reads when a recording came back as EXACT digital
#: silence - the microphone is deaf, not the room quiet. The desktop's own
#: microphone recovery (`jarvis-desktop/src-tauri/src/voice.rs`,
#: `MIC_SILENT_WORDS`) says the same words, so the Bar and this reply cannot
#: word one failure two ways.
MIC_SILENT_WORDS = ("Microphone is returning silence - check the mute switch "
                    "or Windows input device.")
#: How much of a clip is inspected for the deaf-microphone state: the same
#: 400 ms window voice.rs probes when a recording STARTS.
MIC_PROBE_SECONDS = 0.4


def digital_zero_prefix(samples, sample_rate, seconds: float = MIC_PROBE_SECONDS) -> bool:
    """True only when the first `seconds` of this clip are EXACT digital zeros.

    This is Pillar 28's state, not a quiet room: even a -90 dBFS room is one or
    two counts on a 16-bit scale, and ANY nonzero sample means the device is not
    deaf. An empty or unreadable head is not proof of anything, so it is False.
    """
    try:
        need = int(float(sample_rate or 0) * float(seconds))
    except (TypeError, ValueError):
        return False
    if need <= 0:
        return False
    try:
        head = samples[:need]
        if head is None or len(head) == 0:
            return False
        for value in head:
            if float(value) != 0.0:
                return False
        return True
    except (TypeError, ValueError):
        return False


def _mic_device_words(mic: str) -> str:
    """The input device's name, from the one thing the backend is told."""
    mic = str(mic or "").strip().lower()
    if mic == "desktop":
        return "this PC's microphone"
    if mic == "phone":
        return "your phone's microphone"
    return "the microphone"


def _note_voice_attempt(samples, mic: str = "") -> None:
    """Remember one received clip's peak RMS and its input device. Never its
    audio."""
    try:
        peak_rms = float(np.sqrt(np.mean(np.square(samples)))) if len(samples) else 0.0
    except Exception:
        return
    with _mic_lock:
        _mic_attempts.append({"at": int(time.time()), "peak_rms": peak_rms,
                              "device": _mic_device_words(mic)})
        del _mic_attempts[:-MIC_ATTEMPTS_KEPT]


def voice_attempts_status() -> dict:
    """What PC help may read: {"attempts", "zeros_in_a_row", "digital_zero",
    "device", "last_peak_rms", "last_at"}. "digital_zero" is True only when
    the last MIC_ATTEMPTS_KEPT voice attempts all had peak_rms exactly 0.0 - a
    microphone that has gone deaf, not a quiet room: one real level anywhere
    in them makes it False. "attempts" below MIC_ATTEMPTS_KEPT means Jarvis
    has not been sent enough clips yet to tell, and the doctor says nothing
    rather than guessing."""
    with _mic_lock:
        rows = [dict(r) for r in _mic_attempts]
    zeros = 0
    for row in reversed(rows):
        if row["peak_rms"] == 0.0:
            zeros += 1
        else:
            break
    return {"attempts": len(rows), "zeros_in_a_row": zeros,
            "digital_zero": zeros >= MIC_ATTEMPTS_KEPT,
            "device": rows[-1]["device"] if rows else None,
            "last_peak_rms": rows[-1]["peak_rms"] if rows else None,
            "last_at": rows[-1]["at"] if rows else None}


def _reset_mic_levels() -> None:
    """Tests only: forget the remembered attempts."""
    with _mic_lock:
        del _mic_attempts[:]


# --------------------------------------------------------------------------
#   Speech-to-text: sherpa-onnx. Lazy, cached, never crashes the caller on a
#   missing or corrupt model.
# --------------------------------------------------------------------------

_UNSET = object()
_LOCK = threading.RLock()
_stt_cache = _UNSET
_tts_cache = _UNSET
_vad_cache = _UNSET

#: What the code speaks. The TOML's old "faster-whisper" is recognised only
#: to say what to change.
STT_ENGINE = "sherpa-onnx"
STT_KINDS = ("nemo_transducer", "transducer", "sense_voice")


def _stt_engine_name() -> str:
    return str(_cfg("stt_engine", STT_ENGINE) or STT_ENGINE).strip()


#: The second speech-to-text model lives in this folder BESIDE the default
#: one, so switching to it cannot disturb the English model already on disk.
#: Lower-case because it is a directory name, and it is the name the
#: sherpa-onnx tarball unzips to.
PARAKEET_V3_DIR_NAME = "parakeet-tdt-0.6b-v3"


def _stt_v3_wanted() -> bool:
    """`[voice] sherpa_stt_parakeet_v3` - OFF unless it really says true.

    A string is read as words rather than by `bool()`, because `bool("false")`
    is True and a switch that turns ON when it is set to false is worse than
    no switch at all. Nothing downloads the model; this only names a folder.
    """
    v = _cfg("sherpa_stt_parakeet_v3", False)
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "on", "yes")
    return v is True


def _stt_dir() -> Path:
    """Where the speech-to-text files are looked for.

    `sherpa_stt_dir` wins outright, as it always has. Otherwise the v3 folder
    is used only while `sherpa_stt_parakeet_v3` is on; with it off - the
    default, and what the shipped TOML says - this returns exactly what it
    returned before the switch existed, so the model Jarvis loads today is
    still the model it loads today.
    """
    named = str(_cfg("sherpa_stt_dir", "") or "").strip()
    if named:
        return Path(named)
    base = _models_dir() / "stt"
    if _stt_v3_wanted():
        return base / PARAKEET_V3_DIR_NAME
    return base


def _first(d: Path, *names: str) -> str:
    """The first of `names` that exists in `d`, else the first name - so a
    status message can still say what it looked for."""
    for n in names:
        if (d / n).is_file():
            return str(d / n)
    return str(d / names[0])


def _glob1(d: Path, pattern: str, fallback: str) -> str:
    """The one file matching `pattern` in `d` (int8 preferred), else fallback.
    Model folders name their files by training run
    (encoder-epoch-99-avg-1.int8.onnx), so an exact name cannot be assumed."""
    try:
        hits = sorted(d.glob(pattern), key=lambda p: (".int8." not in p.name, p.name))
    except OSError:
        hits = []
    return str(hits[0]) if hits else str(d / fallback)


def _stt_files() -> tuple:
    """(kind, {role: path}). The kind is recognised from what is on disk
    unless `sherpa_stt_kind` names one."""
    d = _stt_dir()
    kind = str(_cfg("sherpa_stt_kind", "") or "").strip().lower().replace("-", "_")
    trans = {"encoder": _glob1(d, "encoder*.onnx", "encoder.int8.onnx"),
             "decoder": _glob1(d, "decoder*.onnx", "decoder.int8.onnx"),
             "joiner": _glob1(d, "joiner*.onnx", "joiner.int8.onnx"),
             "tokens": str(d / "tokens.txt")}
    sense = {"model": str(_cfg("sherpa_stt_model", "") or
                          _first(d, "model.int8.onnx", "model.onnx")),
             "tokens": str(_cfg("sherpa_stt_tokens", "") or d / "tokens.txt")}
    if kind not in STT_KINDS:
        kind = "nemo_transducer" if _files_present(*trans.values()) else "sense_voice"
    return kind, (sense if kind == "sense_voice" else trans)


def _sherpa_stt_paths():
    """(model, tokens) - kept for anything that read the old name. For a
    transducer the "model" is its encoder."""
    kind, files = _stt_files()
    return files.get("model") or files.get("encoder"), files["tokens"]


def _build_stt_engine():
    if sherpa_onnx is None or _stt_engine_name() != STT_ENGINE:
        return None
    kind, f = _stt_files()
    try:
        if kind == "sense_voice":
            return sherpa_onnx.OfflineRecognizer.from_sense_voice(
                model=f["model"], tokens=f["tokens"],
                num_threads=_threads("stt_threads"),
                use_itn=bool(_cfg("sherpa_stt_use_itn", True)),
                language=str(_cfg("sherpa_stt_language", "") or ""),
            )
        return sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=f["encoder"], decoder=f["decoder"], joiner=f["joiner"],
            tokens=f["tokens"], num_threads=_threads("stt_threads"),
            model_type="nemo_transducer" if kind == "nemo_transducer" else "",
        )
    except Exception:
        # A missing file, a corrupt ONNX graph, a tokens file that does not
        # parse - all the same answer: no STT right now, told honestly by
        # status()/hear() rather than raised into the request.
        return None


def _stt_engine():
    global _stt_cache
    with _LOCK:
        if _stt_cache is _UNSET:
            _stt_cache = _build_stt_engine()
        return _stt_cache


def _transcribe(samples, sample_rate: int) -> str:
    engine = _stt_engine()
    if engine is None:
        return ""
    stream = engine.create_stream()
    stream.accept_waveform(sample_rate, samples)
    engine.decode_stream(stream)
    return (stream.result.text or "").strip()


# --------------------------------------------------------------------------
#   Silero VAD: is there any speech in the clip, and where.
# --------------------------------------------------------------------------

#: The two Silero VAD files Jarvis knows, by the `vad_version` line under
#: [voice] ("Better voice", 2026-09-28).
#:
#:   v4  silero_vad.onnx - what the install line has always downloaded (the
#:       sherpa-onnx "asr-models" release). Its own metadata says "silero-vad
#:       v4 exported to onnx by k2-fsa". The default.
#:   v6  silero_vad_v6.onnx - upstream's silero_vad.onnx at tag v6.2.3
#:       (github.com/snakers4/silero-vad, MIT), the model changed in v6.2.
#:       Its inputs are (input, state, sr), the v5 layout, which sherpa-onnx
#:       1.13.8 detects by itself (silero-vad-model.cc: three inputs and two
#:       outputs -> is_v5_, which requires window_size 512 - what
#:       _build_vad_config already sends).
#:
#: v6 is used only when `vad_version = "v6"` is set AND the file is exactly
#: the pinned one: sherpa-onnx ends the whole process (SHERPA_ONNX_EXIT) on
#: a VAD file whose layout it does not know, so a wrong file must never
#: reach it. Otherwise v4 is used, as before, and status() says why. Which
#: one to keep is measured on the PC first (jarvis_bakeoff.py --vad); the
#: default stays v4 until then. An explicit `vad_model` path still wins
#: over both, unchecked, as it always has.
VAD_FILES = {
    "v4": {"file": "silero_vad.onnx",
           "sha256": "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"},
    "v6": {"file": "silero_vad_v6.onnx",
           "sha256": "1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3"},
}
DEFAULT_VAD_VERSION = "v4"
_VAD_HASH: dict = {}


def _file_sha256(p: Path) -> str:
    """SHA-256 of a small file, cached by (path, size, modified time)."""
    try:
        st = p.stat()
    except OSError:
        return ""
    key = (str(p), st.st_size, st.st_mtime_ns)
    got = _VAD_HASH.get(key)
    if got is None:
        import hashlib
        try:
            got = hashlib.sha256(p.read_bytes()).hexdigest()
        except OSError:
            return ""
        for old in [k for k in _VAD_HASH if k[0] == key[0]]:
            del _VAD_HASH[old]
        _VAD_HASH[key] = got
    return got


def vad_choice() -> dict:
    """Which speech detector file is used, and why. {"chosen": "v4"|"v6",
    "in_use": "v4"|"v6"|"configured", "path", "note"}. `note` is "" unless
    the choice could not be honoured."""
    raw = str(_cfg("vad_version", DEFAULT_VAD_VERSION) or DEFAULT_VAD_VERSION).strip().lower()
    chosen = raw if raw in VAD_FILES else DEFAULT_VAD_VERSION
    note = "" if raw == chosen else (f"vad_version = {raw[:12]!r} is not one Jarvis knows "
                                     f"(\"v4\" or \"v6\"), so v4 is used")
    configured = str(_cfg("vad_model", "") or "").strip()
    if configured:
        return {"chosen": chosen, "in_use": "configured", "path": configured,
                "note": "vad_model is set, so that file is used"}
    d = _models_dir() / "vad"
    v4 = str(d / VAD_FILES["v4"]["file"])
    if chosen == "v6":
        p = d / VAD_FILES["v6"]["file"]
        if not p.is_file():
            return {"chosen": chosen, "in_use": "v4", "path": v4,
                    "note": (f"the newer speech detector (v6) is chosen but not installed "
                             f"(looked for {p}), so v4 is used")}
        if _file_sha256(p) != VAD_FILES["v6"]["sha256"]:
            return {"chosen": chosen, "in_use": "v4", "path": v4,
                    "note": (f"{p.name} is not the expected file (its SHA-256 is "
                             f"different), so it is not used and v4 is - download it "
                             f"again with the line in backend/README.md")}
        return {"chosen": chosen, "in_use": "v6", "path": str(p), "note": ""}
    return {"chosen": chosen, "in_use": "v4", "path": v4, "note": note}


def _vad_path() -> str:
    return vad_choice()["path"]


def _vad_wanted() -> bool:
    return bool(_cfg("vad_enabled", True))


def vad_config_for(path: str):
    """A sherpa-onnx VAD config for the Silero file at `path` - Jarvis's own
    settings - or None when it cannot be built. The bake-off builds one per
    file to compare them on the same clips."""
    if sherpa_onnx is None or not Path(path).is_file():
        return None
    try:
        cfg = sherpa_onnx.VadModelConfig(
            silero_vad=sherpa_onnx.SileroVadModelConfig(
                model=str(path), threshold=0.5, min_silence_duration=0.25,
                min_speech_duration=0.1, window_size=512),
            sample_rate=16000, num_threads=1)
        # Built once here so a broken file shows up now, not mid-request.
        sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=1)
        return cfg
    except Exception:
        return None


def _build_vad_config():
    if not _vad_wanted():
        return None
    return vad_config_for(_vad_path())


def _vad_config():
    global _vad_cache
    with _LOCK:
        if _vad_cache is _UNSET:
            _vad_cache = _build_vad_config()
        return _vad_cache


#: Kept either side of the speech the VAD found, so a soft first consonant
#: or a trailing "s" is not cut off.
VAD_PAD_SECONDS = 0.3


def _speech_span(samples, sample_rate: int, cfg=_UNSET):
    """(start, end) in samples of `samples` holding speech, None when the
    VAD found none, or "skip" when there is no VAD to ask. `cfg`: another
    VAD config (vad_config_for) - the bake-off's; hear() uses Jarvis's own."""
    if cfg is _UNSET:
        cfg = _vad_config()
    if cfg is None or jarvis_wakeword is None:
        return "skip"
    x = jarvis_wakeword.to_16k(samples, sample_rate)
    try:
        vad = sherpa_onnx.VoiceActivityDetector(
            cfg, buffer_size_in_seconds=max(2.0, len(x) / 16000 + 1))
        for i in range(0, len(x) - 511, 512):
            vad.accept_waveform(x[i:i + 512])
        vad.flush()
        first = last = None
        while not vad.empty():
            seg = vad.front
            s, e = seg.start, seg.start + len(seg.samples)
            first = s if first is None else min(first, s)
            last = e if last is None else max(last, e)
            vad.pop()
    except Exception:
        return "skip"
    if first is None:
        return None
    scale = sample_rate / 16000.0
    pad = int(VAD_PAD_SECONDS * 16000)
    start = int(max(0, first - pad) * scale)
    end = int(min(len(x), last + pad) * scale)
    return start, min(end, len(samples))


# --------------------------------------------------------------------------
#   Text-to-speech: sherpa-onnx Kokoro.
# --------------------------------------------------------------------------

def _default_voices(default_dir) -> str:
    """The voices file to load when `[voice] tts_voices` names none: the
    pinned blend file (Ashby and Clara, jarvis_kokoro.BLEND_FILE) when it sits
    beside the pack's own voices.bin and is exactly the file it should be, else
    voices.bin itself. Never raises."""
    plain = default_dir / "voices.bin"
    try:
        import jarvis_kokoro
        blend = jarvis_kokoro.blend_file_beside(plain)
        if jarvis_kokoro.kind_of_file(plain) == jarvis_kokoro.V1 \
                and jarvis_kokoro.blend_ok(blend):
            return blend
    except Exception:
        pass
    return str(plain)


def _sherpa_tts_paths():
    default_dir = _models_dir() / "tts"
    return {
        "model": str(_cfg("tts_model", "") or default_dir / "model.onnx"),
        "voices": str(_cfg("tts_voices", "") or _default_voices(default_dir)),
        "tokens": str(_cfg("tts_tokens", "") or default_dir / "tokens.txt"),
        "data_dir": str(_cfg("tts_data_dir", "") or default_dir / "espeak-ng-data"),
        "lexicon": str(_cfg("tts_lexicon", "") or ""),
        "dict_dir": str(_cfg("tts_dict_dir", "") or ""),
    }


#: What the built voice engine was asked to run on, and why not the graphics
#: card when it was asked for it. Empty note: nothing to say.
_TTS_DEVICE = {"asked": "cpu", "note": ""}

TTS_NO_GPU_LIBRARY = ("the graphics card was asked for the voice, but the speech library "
                      "installed here cannot use one, so the voice is made on the processor")
TTS_GPU_FAILED = ("the voice could not be started on the graphics card, so it is made on the "
                  "processor")


#: The voice's "Auto" (the owner's pick 1A, 2026-12-14): `[voice] tts_auto`.
#: Auto uses the graphics card only when `tools/measure_tts_gpu.py --save` has
#: written TTS_TIMING_FILE beside the voice files AND that file says the card
#: was really used and was faster. Anything else - no file, an unreadable one,
#: a slower card, a library without card support - keeps the processor and
#: says why. `[voice] tts_provider = "cuda"` (the row "Make Atlas's voice on a
#: graphics card") still means always, and wins over Auto.
TTS_TIMING_FILE = "gpu-timing.json"
TTS_AUTO_NOT_MEASURED = ("Auto is on, but the voice has not been timed on this PC's graphics "
                         "card yet, so it is made on the processor")
TTS_AUTO_SLOWER = ("Auto is on, and the graphics card was not faster when it was timed, so the "
                   "voice is made on the processor")


def _auto_on() -> bool:
    return str(_cfg("tts_auto", "off") or "off").strip().lower() in ("on", "true", "1", "yes")


def tts_timing() -> Optional[dict]:
    """What `tools/measure_tts_gpu.py --save` wrote, or None. Read-only."""
    try:
        folder = Path(_sherpa_tts_paths()["model"]).parent
        doc = json.loads((folder / TTS_TIMING_FILE).read_text(encoding="utf-8"))
    except Exception:
        return None
    return doc if isinstance(doc, dict) else None


def _tts_provider() -> tuple:
    """("cpu" or "cuda", note). `[voice] tts_provider`, "cpu" unless it really
    says "cuda" (2026-12-05, OFF until timed). A speech library built without
    graphics card support would quietly use the processor, so that is checked
    here and said. Which card it uses is the library's own choice (its first).
    `[voice] tts_auto` (2026-12-14): the card only when it was timed faster."""
    has_card = "+cuda" in str(getattr(sherpa_onnx, "__version__", ""))
    if str(_cfg("tts_provider", "cpu") or "cpu").strip().lower() == "cuda":
        return ("cuda", "") if has_card else ("cpu", TTS_NO_GPU_LIBRARY)
    if not _auto_on():
        return "cpu", ""
    timed = tts_timing()
    if not timed or not timed.get("card_used"):
        return "cpu", TTS_AUTO_NOT_MEASURED
    if timed.get("faster_on_card") is not True:
        return "cpu", TTS_AUTO_SLOWER
    if not has_card:
        return "cpu", TTS_NO_GPU_LIBRARY
    return "cuda", ""


def _build_tts_engine():
    if sherpa_onnx is None or str(_cfg("tts_engine", "sherpa-onnx")) != "sherpa-onnx":
        return None
    paths = _sherpa_tts_paths()
    try:
        kokoro = sherpa_onnx.OfflineTtsKokoroModelConfig(
            model=paths["model"],
            voices=paths["voices"],
            tokens=paths["tokens"],
            lexicon=paths["lexicon"],
            data_dir=paths["data_dir"],
            dict_dir=paths["dict_dir"],
            lang=str(_cfg("tts_lang", "en-us") or "en-us"),
        )
        provider, note = _tts_provider()
        asked = ("cuda" if provider == "cuda" or note in (TTS_NO_GPU_LIBRARY, TTS_GPU_FAILED)
                 else "auto" if note else "cpu")

        def make(**extra):
            model_cfg = sherpa_onnx.OfflineTtsModelConfig(
                kokoro=kokoro, num_threads=_threads("tts_threads"), **extra)
            made = sherpa_onnx.OfflineTtsConfig(model=model_cfg)
            return made, sherpa_onnx.OfflineTts(made)

        if provider == "cuda":
            try:
                config, engine = make(provider="cuda")
            except Exception:
                config, engine = make()
                note = TTS_GPU_FAILED
        else:
            config, engine = make()
        _TTS_DEVICE.update(asked=asked, note=note)
    except Exception:
        return None
    # Which voices file this engine was built with: jarvis_voices reads it, so
    # a blend file made later is not believed until an engine has loaded it.
    global _TTS_VOICES
    _TTS_VOICES = paths["voices"]
    # How much sherpa-onnx shortens Kokoro's pauses (its own setting, read
    # from the config it was built with): the mouth timing shortens them
    # the same way itself (jarvis_mouth.speak).
    global _TTS_SILENCE_SCALE
    try:
        _TTS_SILENCE_SCALE = float(config.silence_scale)
    except Exception:
        _TTS_SILENCE_SCALE = 0.2
    _mouth("warm", paths)
    return engine


#: sherpa-onnx's silence_scale for the built engine (0.2 is its default).
_TTS_SILENCE_SCALE = 0.2

#: The voices file the built engine loaded ("" until one is built).
_TTS_VOICES = ""


def _mouth(name: str, *args, **kwargs):
    """jarvis_mouth.<name>(...), or None when that file is missing or the
    call fails - the mouth shapes are an extra, never a reason to fail."""
    try:
        import jarvis_mouth
        return getattr(jarvis_mouth, name)(*args, **kwargs)
    except Exception:
        return None


def _tts_engine():
    global _tts_cache
    with _LOCK:
        if _tts_cache is _UNSET:
            _tts_cache = _build_tts_engine()
        return _tts_cache


#: Streaming ASR (2026-10-18 speed slice): the endpoint is the client's 1.5 s
#: pause, and partial text is made from the audio already in while more arrives.
STREAM_ENDPOINT_S = 1.5
STREAM_PARTIAL_EVERY_S = 0.4


class StreamingAsr:
    """Incremental transcription for one utterance, with a whole-clip fallback.

    The app sends 16-bit PCM chunks; feed() appends them and periodically asks
    the same sherpa `_transcribe` for partial text so that work overlaps the
    incoming audio. finalize() returns the last (full) text. If a streamed
    transcription raises, `failed` is set and finalize uses the whole-clip
    fallback once; if that also raises, {ok: False} - the caller then refuses
    the clip rather than returning a half transcript. Nothing here checks the
    voice; the caller must have passed the owner check first.
    """

    def __init__(self, sample_rate: int = 16000, *, transcribe=None,
                 endpoint_s: float = STREAM_ENDPOINT_S):
        self.sample_rate = int(sample_rate or 16000)
        self.endpoint_s = max(0.2, float(endpoint_s))
        self._transcribe = transcribe or _transcribe
        self.samples: list = []
        self.bytes = 0
        self.silence_s = 0.0
        self.last_partial = ""
        self.failed = False
        self.partials = 0
        self._last_partial_at = 0.0

    @property
    def seconds(self) -> float:
        return len(self.samples) / float(self.sample_rate)

    def feed(self, pcm: bytes, *, silence_s: float = 0.0) -> dict:
        """Append one PCM chunk and (periodically) make partial words."""
        import array
        raw = bytes(pcm or b"")
        if len(raw) % 2:
            raw = raw[:-1]
        a = array.array("h")
        if raw:
            a.frombytes(raw)
        self.samples.extend(x / 32768.0 for x in a)
        self.bytes += len(raw)
        self.silence_s = max(0.0, float(silence_s))
        ended = self.silence_s >= self.endpoint_s
        if not ended and self.seconds - self._last_partial_at >= STREAM_PARTIAL_EVERY_S:
            self._last_partial_at = self.seconds
            try:
                self.last_partial = self._transcribe(self.samples, self.sample_rate) or ""
                self.partials += 1
            except Exception:
                self.failed = True
        return {"seconds": round(self.seconds, 2), "ended": bool(ended),
                "partial": self.last_partial, "partials": self.partials}

    def endpoint(self) -> bool:
        return self.silence_s >= self.endpoint_s

    def finalize(self) -> dict:
        """The whole utterance's words, or {ok: False} - never a guess."""
        try:
            text = self._transcribe(self.samples, self.sample_rate) or ""
            return {"ok": True, "text": text, "fallback": bool(self.failed),
                    "partials": self.partials, "seconds": round(self.seconds, 2)}
        except Exception as exc:
            return {"ok": False, "text": "", "fallback": True,
                    "why": type(exc).__name__, "seconds": round(self.seconds, 2)}


def prewarm() -> dict:
    """Load the three offline engines Live needs, before a session starts.

    The warm path is one thing; the FIRST clip of a session otherwise pays
    STT's and Kokoro's cold load (measured 2.78 s and 4.4-5.0 s on this PC).
    Building the cached engines here makes that cost happen at Start Live,
    concurrently with the model warm, not inside the owner's first turn.
    Never raises: each engine is reported by name, and a failure leaves the
    engine lazy so a later clip can still try it (and says why in status).
    """
    started = time.monotonic()
    out = {"ok": True, "stt": False, "tts": False, "vad": False, "why": {}}
    for name, fn in (("stt", _stt_engine), ("tts", _tts_engine), ("vad", _vad_config)):
        try:
            got = fn()
            out[name] = bool(got) if name != "vad" else got is not None
        except Exception as exc:
            out[name] = False
            out["why"][name] = type(exc).__name__
            out["ok"] = False
    out["ms"] = round((time.monotonic() - started) * 1000.0, 1)
    try:
        _flow("note_warm", out)
    except Exception:
        pass
    return out


def reload_tts() -> None:
    """Drop ONLY the cached voice engine, so a change of where it runs
    (`[voice] tts_provider`, the "Make Atlas's voice on a graphics card" row in
    jarvis_limits) is used by the next spoken answer. Speech-to-text and the
    speech finder are kept: dropping them would make the next question pay a
    cold load (2.78 s measured) for a change that does not touch them."""
    global _tts_cache, _TTS_VOICES
    with _LOCK:
        _tts_cache = _UNSET
        _TTS_VOICES = ""


def reload_engines() -> None:
    """Drop the cached STT/TTS/VAD engines (and the wake-word models) so a
    config change - a new model path - takes effect on the next call rather
    than needing a restart."""
    global _stt_cache, _tts_cache, _vad_cache, _TTS_VOICES
    with _LOCK:
        _stt_cache = _tts_cache = _vad_cache = _UNSET
        _TTS_VOICES = ""
    if jarvis_wakeword is not None:
        jarvis_wakeword.reload()
    if jarvis_microwake is not None:
        jarvis_microwake.reload()
    try:
        import jarvis_turn
        jarvis_turn.reload()
    except Exception:
        pass
    # The warm-up and the "One moment." clip were made with the old ones.
    _flow("reset_warm")
    # Kept reflex confirmations are sounds too: another model file or voice
    # pack makes a different sound, so they must not survive this.
    try:
        reflex_clear()
    except Exception:
        pass


# --------------------------------------------------------------------------
#   The wake-word switch.
#
#   Its value lives in its own small state file, not the framework TOML (no
#   route may write that). ON goes through ONE approval card; OFF is at once.
# --------------------------------------------------------------------------

#: The gate action - the one the TOML's own [voice] comment names for
#: "widening where Jarvis listens".
WAKE_ACTION = "change_own_config"

_WAKE_LOCK = threading.Lock()
_WAKE_PENDING: Optional[dict] = None      # {"id", "since", "timeout", "withdrawn"}
_WAKE_LAST: Optional[dict] = None         # how the last card ended
#: Every card switched off while it waited and not yet answered, by its id.
#: A SET, not a flag on _WAKE_PENDING: a new ON replaces _WAKE_PENDING, and
#: the flag went with it - after two ON/OFF rounds, approving the FIRST card
#: turned the wake word on although the owner's last word was OFF.
_WAKE_WITHDRAWN: set = set()


def _wake_enabled() -> bool:
    p = _wake_state_path()
    if p.is_file():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("enabled"), bool):
                return raw["enabled"]
        except Exception:
            pass
    return bool(_cfg("wake_word_enabled", False))


def _write_wake(enabled: bool) -> Optional[str]:
    """Writes the switch. None on success, else the error in words."""
    p = _wake_state_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        # Atomic (.tmp + os.replace): a crash mid-write must not leave a
        # half-written switch that reads back as "off".
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps({"enabled": bool(enabled), "set_at": time.time()}),
                       encoding="utf-8")
        os.replace(tmp, p)
    except OSError as exc:
        return f"{type(exc).__name__}: {exc}"
    return None


def save_wake_sensitivity(path: Path, value: str) -> None:
    """Writes "how easily Hey Atlas wakes" for jarvis_wakeword.set_sensitivity
    (2026-12-12). The spotter module writes nothing itself, so its one saved
    choice is written here, beside this module's own wake switch file. The
    caller has already checked that `value` is one of the choices."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"value": value, "set_at": time.time()}), encoding="utf-8")
    tmp.replace(path)


def describe_wake_on() -> str:
    """The card. Every word from here; what refusing costs is on it.

    The phrase comes from the spotter (`jarvis_wakeword.phrase_title()`), so
    the card asks about the word this PC is actually listening for - since
    2026-11-25 that can be "hey atlas" as well as "hey jarvis"."""
    said = jarvis_wakeword.phrase_title().lower()
    return (
        f"Turn on \"{said}\"?\n\n"
        f"If you say yes: the PC will accept recordings that start with \"{said}\". "
        "The desktop app and the phone each still need their own "
        "listening switched on before anything listens - that stays off until "
        "you turn it on there, and the phone shows a notification the whole "
        "time it listens.\n\n"
        "The wake word is heard on the device itself. No sound is sent "
        f"anywhere until it hears \"{said}\", and then only to this PC, "
        "where your voice is checked before any words are written down.\n\n"
        "If you did not just ask for this, say no.\n\n"
        "If you say no: nothing changes. Push-to-talk keeps working."
    )


def _wake_tier(action: str) -> str:
    return str(fw.action_tier(action)) if fw is not None else "unknown"


def _wake_gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _wake_timeout() -> float:
    try:
        return float(fw.load_framework().get("autonomy", {})
                     .get("approval_timeout_seconds", 900))
    except Exception:
        return 600.0


def _audit(event: str, detail: dict) -> None:
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-wake-card", daemon=True).start()


def _wake_finish(pid: str, outcome: str, **extra) -> dict:
    global _WAKE_PENDING, _WAKE_LAST
    with _WAKE_LOCK:
        if _WAKE_PENDING is not None and _WAKE_PENDING["id"] == pid:
            _WAKE_PENDING = None
        _WAKE_WITHDRAWN.discard(pid)
        _WAKE_LAST = {"outcome": outcome, "at": time.time(),
                      **{k: v for k, v in extra.items() if k in ("reason",)}}
        last = dict(_WAKE_LAST)
    _audit("voice.wake_word.decided", {"outcome": outcome,
                                       **{k: v for k, v in extra.items()
                                          if k == "request_id"}})
    return last


def _wake_decide(pid: str, gate: Callable) -> dict:
    """Raise the card, wait for the answer, act on it. Blocks - runs on its
    own thread. Only tier "ask" + outcome "approved" turns the wake word on."""
    text = describe_wake_on()
    detail = {"text": text,
              "what": f'turn on the "{jarvis_wakeword.phrase_title().lower()}" wake word',
              "setting": "[voice] wake_word_enabled", "to": True}
    try:
        v = gate(WAKE_ACTION, detail, text)
    except Exception as exc:
        return _wake_finish(pid, "refused",
                            reason=f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    allowed = getattr(v, "allowed", False) is True
    outcome = getattr(v, "outcome", None)
    if outcome is None:
        # A gate from before gate-outcome.patch: only allowed-on-ask can be
        # read as a person saying yes.
        outcome = "approved" if (allowed and vtier == "ask") else "refused"
    rid = getattr(v, "request_id", None)
    if vtier != "ask":
        return _wake_finish(pid, "refused", request_id=rid,
                            reason=f"the gate answered at tier {vtier!r}, which is "
                                   f"not a person saying yes")
    if not (allowed and outcome == "approved"):
        if outcome in ("denied", "timed_out"):
            return _wake_finish(pid, outcome, request_id=rid)
        return _wake_finish(pid, "refused", request_id=rid,
                            reason=str(getattr(v, "reason", "refused"))[:200])
    with _WAKE_LOCK:
        withdrawn = pid in _WAKE_WITHDRAWN
    if withdrawn:
        # Switched off again while the card waited: the later "off" wins, so
        # approving a stale card cannot turn the microphone back on.
        return _wake_finish(pid, "withdrawn", request_id=rid,
                            reason="you turned it off while the card was waiting")
    err = _write_wake(True)
    if err:
        return _wake_finish(pid, "failed", request_id=rid, reason=err[:200])
    return _wake_finish(pid, "enabled", request_id=rid)


def set_wake_enabled(enabled: bool, *, gate: Optional[Callable] = None,
                     tier_of: Optional[Callable[[str], str]] = None,
                     spawn: Optional[Callable] = None) -> dict:
    """POST /api/voice/wake. OFF: at once. ON: raises one approval card and
    returns straight away - `pending: true` means a card is up, NOT that the
    wake word is on. Re-read status() for that.

    `ok` keeps its old meaning for the route: true when the request was
    accepted (applied, or a card raised), false when it was refused.
    """
    global _WAKE_PENDING
    gate = gate or _wake_gate
    tier_of = tier_of or _wake_tier
    spawn = spawn or _spawn

    if not enabled:
        with _WAKE_LOCK:
            if _WAKE_PENDING is not None:
                _WAKE_PENDING["withdrawn"] = True
                _WAKE_WITHDRAWN.add(_WAKE_PENDING["id"])
        err = _write_wake(False)
        _close_awake()
        if err:
            return {"ok": False, "enabled": _wake_enabled(), "pending": False,
                    "error": err}
        _audit("voice.wake_word.off", {})
        return {"ok": True, "enabled": False, "pending": False, "applied": True,
                "message": "The wake word is off. Nothing listens for it now."}

    if _wake_enabled():
        return {"ok": True, "enabled": True, "pending": False, "applied": True,
                "message": "The wake word is already on."}

    with _WAKE_LOCK:
        if _WAKE_PENDING is not None and not _WAKE_PENDING.get("withdrawn"):
            left = max(0, int(_left_s(_WAKE_PENDING)))
            return {"ok": False, "enabled": False, "pending": True, "expires_in": left,
                    "error": ("a card to turn on the wake word is already waiting - "
                              "approve or deny that one")}

    try:
        tier = tier_of(WAKE_ACTION)
    except Exception as exc:
        tier = f"unreadable ({type(exc).__name__})"
    if tier != "ask":
        # Checked BEFORE a card is raised: a card that could not end in a
        # person deciding should not be raised at all.
        return {"ok": False, "enabled": False, "pending": False,
                "error": (f"{WAKE_ACTION} is tier {tier!r} in jarvis-framework.toml; "
                          f"turning on the wake word needs a person to say yes, so "
                          f"it must be 'ask'")}

    pid = uuid.uuid4().hex
    with _WAKE_LOCK:
        if _WAKE_PENDING is not None and not _WAKE_PENDING.get("withdrawn"):
            return {"ok": False, "enabled": False, "pending": True,
                    "error": "a card to turn on the wake word is already waiting"}
        _WAKE_PENDING = {"id": pid, "since": time.time(), "since_m": time.monotonic(), "timeout": _wake_timeout(),
                         "withdrawn": False}
    _audit("voice.wake_word.asked", {})

    def work():
        try:
            _wake_decide(pid, gate)
        except Exception:
            _wake_finish(pid, "failed", reason="unexpected error")

    try:
        spawn(work)
    except Exception as exc:
        _wake_finish(pid, "failed", reason=f"could not start ({type(exc).__name__})")
        return {"ok": False, "enabled": False, "pending": False,
                "error": "could not raise the approval card"}
    return {"ok": True, "enabled": False, "pending": True, "applied": False,
            "message": ("Approve the card on your PC or phone to turn it on. "
                        "Nothing changes until you do.")}


def wake_state() -> dict:
    """For status(): the switch, a card waiting, how the last one ended."""
    with _WAKE_LOCK:
        p = _WAKE_PENDING if (_WAKE_PENDING and not _WAKE_PENDING.get("withdrawn")) else None
        out = {"enabled": _wake_enabled(), "pending": p is not None}
        if p is not None:
            out["expires_in"] = max(0, int(_left_s(p)))
        if _WAKE_LAST is not None:
            out["last"] = {k: _WAKE_LAST[k] for k in ("outcome", "at", "reason")
                           if k in _WAKE_LAST}
    return out


def _reset_wake_for_tests() -> None:
    global _WAKE_PENDING, _WAKE_LAST
    with _WAKE_LOCK:
        _WAKE_PENDING = None
        _WAKE_LAST = None
        _WAKE_WITHDRAWN.clear()
    _close_awake()


# --------------------------------------------------------------------------
#   "Hey Jarvis." ... "what time is it?" - the follow-up window.
#
#   A clip that held ONLY the wake phrase opens a short window in which the
#   next wake-word clip needs no phrase of its own. Opened only after the
#   owner check passed; used once; `awake_timeout_s` long (8 s shipped).
#
#   One window PER MICROPHONE (the voice play test, 2026-09-27): "Hey
#   Jarvis." said to the desktop opens the desktop's window only. It used to
#   be one value for the whole PC, so the phone - hearing the same words
#   across the room - could use the desktop's window up, and the owner's real
#   question to the desktop then needed the phrase again and was dropped.
#   Keyed by the route's `mic` ("phone", "desktop", or "" when none is
#   named - an older app); there is no finer device id on the route yet.
# --------------------------------------------------------------------------

_AWAKE_LOCK = threading.Lock()
_AWAKE_UNTIL: dict = {}          # mic -> time.monotonic() the window closes


def _awake_seconds() -> float:
    try:
        return max(2.0, min(30.0, float(_cfg("awake_timeout_s", 8))))
    except (TypeError, ValueError):
        return 8.0


def _open_awake(mic: str = "") -> float:
    """Opens `mic`'s window (only that microphone's clips may use it)."""
    secs = _awake_seconds()
    with _AWAKE_LOCK:
        _AWAKE_UNTIL[_norm_mic(mic)] = time.monotonic() + secs
    return secs


#: Seconds allowed for a follow-up clip to travel from the phone and reach
#: the window check, on top of its own length (see _take_awake).
AWAKE_ARRIVAL_SLACK = 1.5
#: The longest clip whose own length is counted back (a phone clip is cut at
#: 15 s; a little over, for the recording that runs while the PC answers).
AWAKE_LONGEST_CLIP = 20.0


def _take_awake(mic: Optional[str] = None, spoke_for: float = 0.0) -> bool:
    """True, once, if `mic`'s window is open - and closes it. Another
    microphone's window is left as it is. `None` (tests, and nothing in
    hear()): any window at all, and every one is closed.

    `spoke_for` is the length of the clip being checked, in seconds. A
    follow-up sentence that BEGAN inside the window counts, even when the
    owner was still talking as the window closed: the clip only reaches the
    PC once its speaker has finished, so judging by arrival alone dropped a
    long question (field test 2026-12-13). Counted back at most
    AWAKE_LONGEST_CLIP seconds, plus AWAKE_ARRIVAL_SLACK for the trip. The
    owner check still runs on the clip as before."""
    try:
        back = float(spoke_for or 0.0)
    except (TypeError, ValueError):
        back = 0.0
    if not math.isfinite(back):
        back = 0.0
    back = max(0.0, min(AWAKE_LONGEST_CLIP, back))
    if back:
        back += AWAKE_ARRIVAL_SLACK
    now = time.monotonic() - back
    with _AWAKE_LOCK:
        if mic is None:
            live = any(now < until for until in _AWAKE_UNTIL.values())
            _AWAKE_UNTIL.clear()
            return live
        until = _AWAKE_UNTIL.pop(_norm_mic(mic), 0.0)
    return now < until


def _close_awake() -> None:
    with _AWAKE_LOCK:
        _AWAKE_UNTIL.clear()
    _close_question()
    with _SAME_WAKE_LOCK:
        _SAME_WAKE.clear()
        _WAKE_SEEN.clear()
        _WAKE_WAITING.clear()


# --------------------------------------------------------------------------
#   One "hey Jarvis", two microphones (the voice play test, 2026-09-27).
#
#   With hands-free on both the phone and the desktop, one "Hey Jarvis,
#   set a timer for ten minutes" is heard by BOTH, and both send it here.
#   Each passes the owner check - it is the owner - so, before this, both
#   were answered: two answers, and an action that needs no card (a timer,
#   the next song) done twice.
#
#   So: a wake-word clip that passed the owner check and is about to be
#   acted on (words to answer, or "Hey Jarvis." opening a window) CLAIMS
#   that moment for its microphone. A passing wake-word clip from a
#   DIFFERENT microphone that arrived within SAME_WAKE_SECONDS of the
#   claimed one is the same words heard twice: it gets `other_device` true,
#   no words, `wake_heard` false - which both apps already drop without a
#   word (WakeRules.verdict IGNORE on the phone, voice.rs on the desktop) -
#   and nothing is kept from it. Whichever clip claims first is answered.
#
#   It only ever refuses more: a clip that would have been refused anyway
#   is refused as before, and the owner check still comes first (it runs
#   before any claim, and speech-to-text only after it). Two clips from the
#   SAME microphone are never matched (that is the owner talking again),
#   nor is the talk button (one deliberate press, on one device).
# --------------------------------------------------------------------------

#: Two microphones' passing "hey Jarvis" clips this close together (by when
#: each arrived) are one utterance heard twice. A first guess, to be
#: measured on the owner's two devices.
SAME_WAKE_SECONDS = 1.5

#: What the second copy's reply says. Neither app shows it (they drop a
#: wake-word reply with `wake_heard` false silently); it is for the logs and
#: for an app that wants to say it.
OTHER_DEVICE_REASON = "answered on your other device"

#   The device that heard it best answers (the Hey Atlas review,
#   2026-12-12). First-to-arrive used to win, which is whichever device
#   happened to finish first - often the farther one. Now, while the owner
#   evidently has two devices listening (another microphone sent a passing
#   wake clip within OTHER_LISTENING_SECONDS), a passing clip waits up to
#   SAME_WAKE_HOLD_SECONDS for the other copy, and the copy whose wake phrase
#   THIS PC's own spotter scored higher is answered - one model scores both,
#   so the clearer copy (usually the nearer device) wins. A tie goes to the
#   earlier arrival. With only one device listening nothing waits, so a
#   single device is exactly as fast as before. It only ever chooses WHICH
#   copy is answered; it never answers a clip that would have been refused.

#: How long a passing clip waits for the owner's other device. A first
#: guess, small next to the speech-to-text time already spent; to be
#: measured on the owner's devices.
SAME_WAKE_HOLD_SECONDS = 0.35

#: Another microphone counts as listening this long after its last passing
#: wake clip. Before any second device has been heard, nothing waits.
OTHER_LISTENING_SECONDS = 30 * 60

_SAME_WAKE_LOCK = threading.Lock()
_SAME_WAKE_COND = threading.Condition(_SAME_WAKE_LOCK)
_SAME_WAKE: dict = {}            # {"mic", "at"}: the last claimed clip
_WAKE_SEEN: dict = {}            # mic -> monotonic time of its last passing clip
_WAKE_WAITING: list = []         # [{"mic", "at", "score"}] clips in the hold


def _claimed_elsewhere(mic: str, arrived: float) -> bool:
    return bool(_SAME_WAKE) and _SAME_WAKE["mic"] != mic \
        and abs(arrived - _SAME_WAKE["at"]) <= SAME_WAKE_SECONDS


def _claim_wake(mic: str, arrived: float, score: float = 0.0) -> bool:
    """True: act on this passing wake-word clip from `mic`, which arrived at
    `arrived` (time.monotonic()) and whose wake phrase this PC scored
    `score`. False: another microphone's copy of the same words (arrived
    within SAME_WAKE_SECONDS) was acted on, or scored higher in the hold."""
    mic = _norm_mic(mic)
    try:
        score = float(score)
    except (TypeError, ValueError):
        score = 0.0
    with _SAME_WAKE_COND:
        now = time.monotonic()
        others = any(m != mic and now - t <= OTHER_LISTENING_SECONDS
                     for m, t in _WAKE_SEEN.items())
        _WAKE_SEEN[mic] = now
        if _claimed_elsewhere(mic, arrived):
            return False
        if others and SAME_WAKE_HOLD_SECONDS > 0:
            me = {"mic": mic, "at": arrived, "score": score}
            _WAKE_WAITING.append(me)
            _SAME_WAKE_COND.notify_all()
            deadline = now + SAME_WAKE_HOLD_SECONDS
            try:
                while True:
                    if _claimed_elsewhere(mic, arrived):
                        return False
                    rivals = [c for c in _WAKE_WAITING
                              if c is not me and c["mic"] != mic
                              and abs(c["at"] - arrived) <= SAME_WAKE_SECONDS]
                    if any(c["score"] > score or (c["score"] == score and c["at"] < arrived)
                           for c in rivals):
                        return False      # the other copy heard it better
                    left = deadline - time.monotonic()
                    if left <= 0 or rivals:
                        break             # nobody better came, or the better one is this
                    _SAME_WAKE_COND.wait(left)
            finally:
                if me in _WAKE_WAITING:
                    _WAKE_WAITING.remove(me)
                _SAME_WAKE_COND.notify_all()
        _SAME_WAKE.clear()
        _SAME_WAKE.update(mic=mic, at=arrived)
        _SAME_WAKE_COND.notify_all()
        return True


# --------------------------------------------------------------------------
#   Jarvis asked a question aloud: the same window, without "hey Jarvis"
#   (the owner's decision of 2026-09-25, docs/JARVIS-API.md section 17, 5).
#
#   When the LAST sentence Jarvis spoke (say()) ends with a question mark -
#   "?", the full-width "？", or the Greek question mark U+037E - the next
#   wake-word clip needs no phrase of its own, like after "Hey Jarvis." on
#   its own. A later sentence that is not a question closes it: the answer
#   went on, so the question was not the last thing said. It lasts
#   `awake_timeout_s` from when the question should have finished playing:
#   the sound was made at `at` and lasts `seconds`; the sentence before it
#   may still have been playing then (the apps ask for the next sentence's
#   sound while the current one plays), so that one's length is allowed too.
#   Kept per app like the stop-word echo guard: a question said to the
#   phone opens it for the phone's clips only.
#
#   The owner check still runs on that clip, before any words exist, and a
#   clip that fails it does NOT use the window up (Jarvis's own voice or the
#   TV heard through the microphone would otherwise take it); the first clip
#   that passes does. It is a wake-word clip in every other way: under
#   "Only trust the talk button" it is trusted like any "hey Jarvis" clip.
# --------------------------------------------------------------------------

#: The marks that end a question: ASCII, full-width, and the Greek question
#: mark (U+037E, which looks like a semicolon). The apps use the same list
#: (jarvis-desktop tests/fixtures/voice-flow-cases.json, `question_marks`).
QUESTION_MARKS = ("?", "\uff1f", "\u037e")
_QUESTION: dict = {}              # {"at", "seconds", "prev", "mic"} or empty
_QUESTION_LOCK = threading.Lock()
_LAST_SAY: dict = {"at": -1e9, "seconds": 0.0}


_GREEK = re.compile("[\u0370-\u03ff\u1f00-\u1fff]")


def ends_with_question(text: str) -> bool:
    """Does `text` end with a question mark (closing quotes and brackets
    after it allowed)? A plain ";" counts only in Greek: Unicode folds the
    Greek question mark into it, so Greek text often ends a question that
    way - and anywhere else it is only a semicolon."""
    t = (text or "").rstrip().rstrip("\"'\u201d\u2019)]\u00bb").rstrip()
    if not t:
        return False
    return t[-1] in QUESTION_MARKS or (t[-1] == ";" and bool(_GREEK.search(t)))


def _note_said(text: str, seconds: float, mic: str = "") -> None:
    """say() made the sound of one sentence: open the question window when
    it asks something, close it when it does not."""
    now = time.monotonic()
    with _QUESTION_LOCK:
        prev = _LAST_SAY["seconds"] if now - _LAST_SAY["at"] < 60.0 else 0.0
        _LAST_SAY["at"], _LAST_SAY["seconds"] = now, float(seconds or 0.0)
        _QUESTION.clear()
        if ends_with_question(text):
            _QUESTION.update(at=now, seconds=float(seconds or 0.0), prev=min(prev, 30.0),
                             mic=_norm_mic(mic))


def _question_open(mic: str = "") -> bool:
    """The window after a question is open for a clip from `mic`."""
    mic = _norm_mic(mic)
    with _QUESTION_LOCK:
        if not _QUESTION:
            return False
        if mic and _QUESTION.get("mic") and _QUESTION["mic"] != mic:
            return False
        ends = (_QUESTION["at"] + _QUESTION["prev"] + _QUESTION["seconds"]
                + _awake_seconds())
        return time.monotonic() < ends


def _close_question() -> None:
    with _QUESTION_LOCK:
        _QUESTION.clear()


def _wake_spotter_state() -> dict:
    if jarvis_wakeword is None:
        return {"available": False, "engine": "openWakeWord (ONNX Runtime)",
                "phrase": str(_cfg("wake_phrase", "hey_atlas")),
                "threshold": float(_cfg("wake_threshold", 0.5) or 0.5),
                "why": "jarvis_wakeword.py is not in the backend folder",
                "model_dir": ""}
    try:
        return jarvis_wakeword.status()
    except Exception as exc:
        return {"available": False, "engine": "openWakeWord (ONNX Runtime)",
                "phrase": "", "threshold": 0.5, "model_dir": "",
                "why": f"could not read it ({type(exc).__name__})"}


def _stop_state() -> dict:
    if jarvis_wakeword is None or not hasattr(jarvis_wakeword, "stop_status"):
        return {"available": False, "threshold": 0.0,
                "why": "jarvis_wakeword.py is missing or older than the stop word"}
    try:
        return jarvis_wakeword.stop_status()
    except Exception as exc:
        return {"available": False, "threshold": 0.0,
                "why": f"could not read it ({type(exc).__name__})"}


def _prints(voice: dict) -> dict:
    """gate.prints: {phone, desktop, general}, each {trained, samples,
    threshold, created, needs_retraining}. Never raises."""
    blank = {"trained": False, "samples": 0, "threshold": 0.0, "created": 0.0,
             "needs_retraining": False,
             # Since 2026-09-24 (the stricter check): the recording
             # conditions in the print, whether the stronger model has a
             # print of its own in it, and the owner's own bar for it.
             "subprints": [], "strong_trained": False, "strong_threshold": 0.0,
             # 2026-12-05: which recording situations are still thin.
             "coverage": ""}
    got = voice.get("prints") if isinstance(voice.get("prints"), dict) else {}
    out = {}
    for k in ("phone", "desktop", "general"):
        p = got.get(k) if isinstance(got.get(k), dict) else {}
        out[k] = {**blank, **{f: p[f] for f in blank if f in p}}
    return out


def _strict_state(voice: dict) -> dict:
    """gate.strictness / privacy / memory / sensitive_memory / hands_free /
    hands_free_screen / hands_free_live / settings / models / cohort / repeat, from
    jarvis_voice.status(); the strict defaults, and `models` saying nothing
    is known, for a jarvis_voice.py older than them. Never raises."""
    st = voice.get("settings") if isinstance(voice.get("settings"), dict) else {}
    strict = str(voice.get("strictness") or "very_strict")
    return {
        "strictness": strict,
        "privacy": str(voice.get("privacy") or "private_on_screen"),
        # "" from a jarvis_voice.py older than the memory setting: the apps
        # then do not offer it.
        "memory": str(voice.get("memory") or ""),
        # The same for the fourth setting (answers that use a SENSITIVE saved
        # fact, the owner's decision of 2026-09-24): "" from an older
        # jarvis_voice.py, and the apps then do not offer it.
        "sensitive_memory": str(voice.get("sensitive_memory") or ""),
        # The fifth (how far "hey Jarvis" is trusted, the owner's decision of
        # 2026-09-24): "" from an older jarvis_voice.py - not offered.
        "hands_free": str(voice.get("hands_free") or ""),
        # The sixth (answers about the screen after "hey Jarvis", under
        # "only trust the talk button" - the owner's decision of
        # 2026-09-28): "" from an older jarvis_voice.py - not offered.
        "hands_free_screen": str(voice.get("hands_free_screen") or ""),
        # The seventh (how far a Jarvis Live turn is trusted under "only
        # trust the talk button" - the owner's answer of 2026-09-28): "" from
        # an older jarvis_voice.py - not offered.
        "hands_free_live": str(voice.get("hands_free_live") or ""),
        # The eighth (when App lock ends Jarvis Live on the PC - the owner's
        # decision of 2026-09-28): "" from an older jarvis_voice.py - the
        # desktop then does not offer it.
        "live_end": str(voice.get("live_end") or ""),
        # Talk-to-type on the PC (2026-09-28): "off" or "on"; "" from an
        # older jarvis_voice.py - the desktop then does not offer it.
        "talk_to_type": str(voice.get("talk_to_type") or ""),
        # "Better voice" (2026-09-28): "one"/"both" and "titanet"/"resnet221";
        # "" from an older jarvis_voice.py - the apps then do not offer them.
        "wake_confirm": str(voice.get("wake_confirm") or ""),
        "voice_id_model": str(voice.get("voice_id_model") or ""),
        "settings": st or {"strictness": strict, "privacy": "private_on_screen",
                           "voice_is_enough_allowed": strict == "very_strict",
                           "min_command_seconds": 0.0},
        "models": voice.get("models") if isinstance(voice.get("models"), dict) else {},
        "cohort": voice.get("cohort") if isinstance(voice.get("cohort"), dict) else {},
        "repeat": voice.get("repeat") if isinstance(voice.get("repeat"), dict) else {},
    }


def _live_brief() -> dict:
    """{"available", "on", "device"} for status(). Never raises."""
    if jarvis_live is None:
        return {"available": False, "on": False, "device": None,
                "why": "jarvis_live.py is not in the backend folder"}
    try:
        st = jarvis_live.ENGINE.status()
        return {"available": True, "on": bool(st.get("on")), "device": st.get("device")}
    except Exception as exc:
        return {"available": False, "on": False, "device": None,
                "why": f"could not read it ({type(exc).__name__})"}


def _verifier_state() -> dict:
    """{trained, positives, why} - never raises."""
    if jarvis_wakeword is None or not hasattr(jarvis_wakeword, "verifier_status"):
        return {"trained": False, "positives": 0,
                "why": "jarvis_wakeword.py is missing or older than the verifier"}
    try:
        return jarvis_wakeword.verifier_status()
    except Exception as exc:
        return {"trained": False, "positives": 0,
                "why": f"could not read it ({type(exc).__name__})"}


# --------------------------------------------------------------------------
#   status()
# --------------------------------------------------------------------------

def _files_present(*paths: str) -> bool:
    return all(p and Path(p).is_file() for p in paths)


#: What `/api/voice/utterance` asks for: see docs/JARVIS-API.md §5. Both
#: clients send exactly this - the phone resamples (Recorder.kt), and the
#: desktop averages its channels and resamples before sending (voice.rs
#: `to_server_format`). The server is more forgiving than this says: a
#: 16-bit WAV at another rate or with more channels is still read
#: (`_read_wav` averages the channels, and the real rate is passed on to
#: the models, which resample). `max_seconds` is what the phone uses as its
#: recording cap.
AUDIO_IN = {
    "format": "WAV, 16-bit mono PCM",
    "sample_rate": 16000,
    "max_seconds": 30.0,
    "client_stt_allowed": False,
    "why": ("the voice check can only check a voice if it is given the voice; "
            "a client that turned speech into text itself would send words, "
            "and there would be nothing left to check"),
}


def _training_state() -> dict:
    """The "Train my voice" card, as the phone shows it. Never raises: a
    missing jarvis_voice_enroll.py means the feature is not installed, which
    is an answer, not an error."""
    try:
        import jarvis_voice_enroll
    except Exception:
        return {"available": False, "pending": False, "calibrate": False,
                "why": "jarvis_voice_enroll.py is not in the backend folder"}
    try:
        return jarvis_voice_enroll.state()
    except Exception as exc:
        return {"available": False, "pending": False, "calibrate": False,
                "why": f"could not read it ({type(exc).__name__})"}


#: Smart Turn's pause rule, sent in status() so both listeners use one:
#: after this much quiet the model is asked "finished?"; a pause it called
#: unfinished is kept for up to TURN_MAX_PAUSE_MS. The phone (SmartTurn.kt
#: TurnEnd) and the desktop (voice.rs pause_step) hold the same numbers.
TURN_ASK_AFTER_MS = 200
TURN_MAX_PAUSE_MS = 2000


def _turn_state() -> dict:
    """Smart Turn, for status(). `enabled` is the owner's switch ([voice]
    turn_enabled, on unless set false) and governs the phone too, which runs
    its own copy of the model; `available` is whether THIS PC has the model
    (the desktop app asks this PC). Never raises."""
    enabled = bool(_cfg("turn_enabled", True))
    base = {"enabled": enabled, "available": False, "engine": "Smart Turn v3.2",
            "threshold": 0.5, "why": "", "ask_after_ms": TURN_ASK_AFTER_MS,
            "max_pause_ms": TURN_MAX_PAUSE_MS}
    try:
        import jarvis_turn
    except Exception:
        return {**base, "why": "jarvis_turn.py is not in the backend folder"}
    try:
        st = jarvis_turn.status()
    except Exception as exc:
        return {**base, "why": f"could not read it ({type(exc).__name__})"}
    why = str(st.get("why", ""))
    if not enabled:
        why = "switched off ([voice] turn_enabled = false)"
    return {**base, "available": bool(st.get("available")),
            "engine": str(st.get("engine", base["engine"])),
            "threshold": float(st.get("threshold", 0.5)), "why": why}


def _push_to_talk(voice: dict, stt_ok: bool, voice_loaded: bool):
    """(can a push-to-talk clip actually get an answer?, why not).

    The phone shows its talk button only when this is True, so it must mean
    "end to end": the owner check can pass AND there is something to turn
    the words into text. The first thing in the way is the one reported,
    in words the owner can act on.

    Not enrolled, in owner mode, is a NO: verify() refuses every voice when
    there is no profile, so a button would only ever answer "that didn't
    sound like you" - which reads as the product being broken. The phone
    points at "Train my voice" instead, using this `why`.
    """
    if not voice_loaded:
        return False, "The voice check (jarvis_voice.py) is missing on the PC."
    if not voice.get("enabled", False):
        return False, "Voice is switched off in the PC's settings ([voice] enabled)."
    broad = str(voice.get("mode", "owner")).strip().lower() == "broad"
    if not broad and voice.get("speaker_model") is False:
        # Since 2026-09-24 the basic check refuses every voice in owner mode
        # (jarvis_voice, hole 1), so a button would only ever say no.
        return False, ("The PC has no voice-ID model installed, so it cannot tell your "
                       "voice from anyone else's. Install it (backend/README.md, "
                       "\"Install the better voice check\").")
    if not broad and voice.get("needs_retraining"):
        return False, ("The PC's voice check changed since you trained it. "
                       "Train your voice again.")
    if not broad and not voice.get("enrolled"):
        return False, ("Jarvis has not learned your voice yet. Use Train my "
                       "voice on the Checks screen.")
    if not stt_ok:
        return False, ("The PC has no speech-to-text set up yet, so it cannot "
                       "turn what you say into words.")
    return True, ""


def _stt_state() -> tuple:
    """(available, status sentence, note or "")."""
    name = _stt_engine_name()
    kind, files = _stt_files()
    if sherpa_onnx is None:
        return (False, "not set up: the sherpa-onnx package is not installed",
                "sherpa-onnx is not installed in the Python that runs Jarvis "
                "(python -m pip install sherpa-onnx).")
    if name != STT_ENGINE:
        return (False, f"not set up: stt_engine is {name!r}; set it to \"sherpa-onnx\"",
                f"Your jarvis-framework.toml says stt_engine = {name!r}. Jarvis "
                f"has no code for that engine and never had - change that line to "
                f"stt_engine = \"sherpa-onnx\" (backend/README.md's speech-to-text "
                f"install step does it for you).")
    if not _files_present(*files.values()):
        return (False, "sherpa-onnx is selected but its model files are not on disk yet",
                f"sherpa-onnx speech-to-text is selected but its model files are "
                f"not on disk yet (looked in {_stt_dir()}).")
    return True, f"ready ({kind})", ""


def status() -> dict:
    """What the voice loop can actually do right now. Never overstates - a
    listed capability the owner then finds does not work is worse than one
    honestly reported missing.

    Cheap: file checks only. No model is loaded to answer this. (Since
    2026-09-24 the first call also STARTS jarvis_voice_flow's warm-up and
    the "One moment." clip on a thread of their own - this reply does not
    wait for either; `[voice] warm_engines = false` stops the first.)

    TWO SHAPES IN ONE REPLY, on purpose. The flat keys (enabled, enrolled,
    stt_available, ...) are what this module always returned. The nested
    ones - listening, stt, tts, audio_in, gate, wake, vad, turn - are what the
    phone reads (jarvis-client net/VoiceModels.kt). test_voice_contract.py
    reads the phone's own data classes and fails if a field goes missing.
    """
    voice_loaded = jarvis_voice is not None
    voice = jarvis_voice.status() if voice_loaded else {
        "enabled": False, "mode": "owner", "enrolled": False, "samples": 0,
        "threshold": 0.35, "embedder": "none", "speaker_model": False,
        "note": "jarvis_voice is not importable here",
    }

    stt_engine_name = _stt_engine_name()
    stt_ok, stt_status, stt_note = _stt_state()

    tts_engine_name = str(_cfg("tts_engine", "sherpa-onnx"))
    tts_paths = _sherpa_tts_paths()
    tts_files_ok = _files_present(tts_paths["model"], tts_paths["voices"],
                                   tts_paths["tokens"])

    notes = []
    if voice.get("note"):
        notes.append(voice["note"])
    if stt_note:
        notes.append(stt_note)
    if tts_engine_name == "sherpa-onnx" and not tts_files_ok:
        notes.append("Kokoro TTS model files are not on disk yet (looked "
                      f"under {Path(tts_paths['model']).parent}).")

    tts_ok = tts_engine_name == "sherpa-onnx" and tts_files_ok and sherpa_onnx is not None
    wake = wake_state()
    wake_on = wake["enabled"]
    spotter = _wake_spotter_state()
    ptt, ptt_why = _push_to_talk(voice, stt_ok, voice_loaded)

    vad_pick = vad_choice()
    vad_file = Path(vad_pick["path"]).is_file()
    vad_ok = vad_file and _vad_wanted() and sherpa_onnx is not None
    if not _vad_wanted():
        vad_status = "switched off ([voice] vad_enabled = false)"
    elif not vad_file:
        vad_status = f"not installed (looked for {vad_pick['path']})"
    elif sherpa_onnx is None:
        vad_status = "the sherpa-onnx package is not installed"
    else:
        vad_status = "ready"

    if wake_on and not spotter["available"]:
        wake_why = ("switched on, but the PC cannot hear it yet: " + spotter["why"])
    elif wake_on:
        wake_why = "switched on"
    elif wake["pending"]:
        wake_why = "waiting for you to approve the card"
    else:
        wake_why = ("off unless you turn it on: a phone's microphone goes "
                    "wherever you do")

    return {
        **voice,
        "stt_engine": stt_engine_name,
        "stt_available": stt_ok,
        "tts_engine": tts_engine_name,
        "tts_available": tts_ok,
        "wake_word_enabled": wake_on,
        "wake_lock_state": True,        # reads wake_word_unlocked / _locked
        "wake_phrase": _cfg("wake_phrase", "hey_atlas"),
        # The route's own comment explains why: a client that transcribed
        # locally would send text, and the owner-voice gate would have
        # nothing left to check.
        "local_stt_on_client_allowed": False,
        "note": " ".join(notes),

        # ---- the nested shape the phone reads (VoiceModels.kt) ----------
        "available": True,
        "listening": {
            "push_to_talk": ptt,
            "push_to_talk_why": ptt_why,
            "wake_word": wake_on,
            "wake_word_why": wake_why,
            "wake_word_pending": bool(wake["pending"]),
        },
        "stt": {
            "engine": stt_engine_name,
            "available": stt_ok,
            "status": stt_status,
            # Never. Recognising speech on the client is the one thing that
            # would disarm the owner check.
            "client_fallback_ok": False,
        },
        "tts": {
            "engine": tts_engine_name,
            "available": tts_ok,
            "status": ("ready" if tts_ok else
                       "no Kokoro model files on disk yet"),
            # The same answer /api/voice/say gives with its 503: the client
            # may speak text it already holds, with an ON-DEVICE voice only.
            "client_fallback_ok": True,
            # Which voice Jarvis speaks in (a custom one, jarvis_voices.py)
            # and why the built-in one is used instead, if it is; and how
            # long the last few say() calls took. GET /api/voice/voices has
            # the whole picture.
            "voice": _custom_voice_brief(),
            "timings": say_timings()[-5:],
            # Only when `tts_provider = "cuda"` asked for the graphics card.
            **({"device": dict(_TTS_DEVICE)} if _TTS_DEVICE["asked"] == "cuda" else {}),
            # The animals' mouths timed by Kokoro itself (jarvis_mouth.py):
            # ready, or why not in plain words (a one-time step to run).
            "mouth": _mouth_status(),
        },
        # `version`: the Silero file in use ("v4", "v6", or "configured"
        # for a `vad_model` path); `chosen`: the `vad_version` line; `note`:
        # why the chosen one is not in use ("" when it is). Section 80.
        "vad": {"engine": "silero (sherpa-onnx)", "available": vad_ok,
                "status": vad_status, "version": vad_pick["in_use"],
                "chosen": vad_pick["chosen"], "note": vad_pick["note"]},
        "wake": {
            **wake,
            "phrase": spotter.get("phrase", "hey_atlas"),
            "threshold": float(spotter.get("threshold", 0.5)),
            # How easily it wakes (2026-12-12): "more_sensitive", "normal",
            # "fewer_false_wakes", "custom" for a threshold set by hand in the
            # settings file, or "" from a jarvis_wakeword.py older than it.
            "sensitivity": str(spotter.get("sensitivity", "")),
            "awake_seconds": _awake_seconds(),
            # Whether THIS PC can hear its wake phrase in a clip (the desktop
            # app's listening needs it). The phone spots on its own.
            "spotter": {"available": bool(spotter.get("available")),
                        "engine": str(spotter.get("engine", "")),
                        "why": str(spotter.get("why", ""))},
            # The owner's own wake-phrase check (jarvis_wakeword's verifier),
            # built on the PC when "Train my voice" is approved.
            "verifier": _verifier_state(),
            # "Stop" while Jarvis speaks (jarvis_wakeword.spot_stop).
            "stop_word": _stop_state(),
            # The second detector (jarvis_microwake.py, microWakeWord's own
            # "hey Jarvis" model) and the owner's "both must agree" setting.
            # Section 80.
            "confirm": _wake_confirm_state(),
        },
        "audio_in": dict(AUDIO_IN),
        # Dictation into the apps' own text boxes (2026-12-10): True when this
        # PC understands `source=dictate`. An older PC lacks the key, and the
        # apps then do not offer the dictate button (an unknown source there
        # is treated as push-to-talk).
        "dictate": {"available": True, "source": "dictate"},
        # "Finished, or only paused?" - see _turn_state().
        "turn": _turn_state(),
        # Jarvis Live (2026-09-28): whether this PC has it, and the session.
        # GET /api/voice/live has the whole status; this says only enough for
        # an app to offer the Live button.
        "live": _live_brief(),
        "gate": {
            "mode": voice.get("mode", "owner"),
            "enabled": bool(voice.get("enabled", False)),
            "enrolled": bool(voice.get("enrolled", False)),
            "samples": int(voice.get("samples", 0) or 0),
            "threshold": float(voice.get("threshold", 0.0) or 0.0),
            "embedder": str(voice.get("embedder", "none")),
            "speaker_model": bool(voice.get("speaker_model", False)),
            "needs_retraining": bool(voice.get("needs_retraining", False)),
            "note": str(voice.get("note", "")),
            "training": _training_state(),
            # One voice print per microphone (jarvis_voice.py, "ONE VOICE
            # PRINT PER MICROPHONE"); every one untrained from an older
            # jarvis_voice.py that does not report them.
            "prints": _prints(voice),
            # The stricter check (2026-09-24) - see _strict_state().
            **_strict_state(voice),
        },
        # Since 2026-09-24 (jarvis_voice_flow.py, docs/JARVIS-API.md
        # section 17): interrupting Jarvis by talking, the "One moment."
        # clip, the engines kept warm, and each spoken turn's delay in
        # numbers. Reading it the first time starts the warm-up in the
        # background; this reply does not wait for it.
        "flow": _flow_status(voice),
    }


# --------------------------------------------------------------------------
#   hear() / say()
# --------------------------------------------------------------------------

SOURCE_WAKE_WORD = "wake_word"
#: The same "Hey Atlas" clip from a phone that also says whether its screen
#: was locked (2026-12-23; `status()["wake_lock_state"]` tells the app this PC
#: reads them, so an older PC is never sent one). "Unlocked" is only sent with
#: App lock off.
SOURCE_WAKE_UNLOCKED = "wake_word_unlocked"
SOURCE_WAKE_LOCKED = "wake_word_locked"
#: A Jarvis Live clip (jarvis_live.py): no "hey Jarvis" needed while that
#: device's session is on; refused, unchecked, otherwise.
SOURCE_LIVE = "live"
#: Talk-to-type on the PC (the owner's decision, 2026-09-27; docs/JARVIS-API.md
#: section 72): the desktop app holds a key, records, and TYPES the words
#: into the program in front instead of sending them to the chat. The same
#: order as every clip - speech, the owner check, only then the words - plus
#: three differences, all in hear(): refused before anything runs while the
#: owner's switch (jarvis_voice `talk_to_type`) is off; the words are never
#: noted for chat history or the delay table (they are not a chat turn); and
#: they come back cleaned of "um"/"uh" (clean_dictation, below).
SOURCE_TALK_TYPE = "talk_to_type"
#: Talk-to-type, polished (2026-12-02, jarvis_polish.py; the owner asked for a
#: version of Google's "Rambler"): everything SOURCE_TALK_TYPE does, then the
#: words are tidied by THIS PC's own model - and the `_redo` form is sent only
#: when the desktop has just typed text it can swap, so a spoken edit command
#: ("make it shorter") rewrites that text instead of being typed. The same
#: switch (`talk_to_type`) gates all three; the desktop chooses which to send.
SOURCE_TALK_POLISHED = "talk_to_type_polished"
SOURCE_TALK_POLISHED_REDO = "talk_to_type_polished_redo"
_TALK_TYPE_SOURCES = (SOURCE_TALK_TYPE, SOURCE_TALK_POLISHED, SOURCE_TALK_POLISHED_REDO)
#: Dictation into Atlas's OWN text boxes (the chat box and notes) on the phone
#: or the desktop (the owner's choice, 2026-12-10: "phone mic to PC"). The
#: clip is transcribed on this PC and the words go back to the app that sent
#: it, once, to be put in a box - never a chat turn, never noted for chat
#: history, nothing read aloud, nothing kept. Cleaned like talk-to-type, plus
#: the owner's own words and spoken layout. No switch: the words go nowhere
#: but back into a box the owner is looking at and can edit before sending,
#: which is what typing is. The owner check is the push-to-talk rule: skipped
#: for the phone's own mic (`mic=phone`, the 2026-11-02 request), run for the
#: desktop mic. A clip that names no microphone is checked (fail closed).
SOURCE_DICTATE = "dictate"
TALK_TYPE_OFF_REASON = ("talk-to-type is switched off on this PC - turn it on in "
                        "Settings, Voice (it shows you an approval card first)")


def _talk_type_on() -> bool:
    """The owner's talk-to-type switch. A jarvis_voice.py older than it, or
    one that cannot answer: off (fail closed - nothing is typed)."""
    fn = getattr(jarvis_voice, "talk_to_type_on", None) if jarvis_voice is not None else None
    if fn is None:
        return False
    try:
        return bool(fn())
    except Exception:
        return False


def _wake_confirm_wanted() -> bool:
    """The owner's "both detectors must agree" setting (jarvis_voice
    settings `wake_confirm`). A jarvis_voice.py older than it: no."""
    if jarvis_voice is None or not hasattr(jarvis_voice, "WAKE_BOTH"):
        return False
    try:
        return jarvis_voice.settings().get("wake_confirm") == jarvis_voice.WAKE_BOTH
    except Exception:
        return False


#: The ONE phrase microWakeWord's own model hears (jarvis_microwake.MODEL_FILE
#: is `hey_jarvis.tflite`; the package ships no other head).
SECOND_DETECTOR_PHRASE = "hey_jarvis"


def _second_detector_phrase_ok() -> bool:
    """Can the second detector hear the phrase THIS PC is set to?

    microWakeWord carries one model, for "hey Jarvis". On any other phrase its
    verdict can only ever be "did not hear it", so asking it to agree would
    make every wake fail and nothing would wake at all. It is reported as
    unavailable instead, and the first detector decides alone - the same shape
    as a PC that does not have the package (2026-11-25, when `hey_atlas`
    became the shipped phrase). True when there is no jarvis_wakeword.py to
    ask: that path already answers "cannot run" for its own reason."""
    if jarvis_wakeword is None:
        return True
    try:
        return str(jarvis_wakeword.phrase()) == SECOND_DETECTOR_PHRASE
    except Exception:
        return True


def _wake_words() -> str:
    """The wake phrase in the owner's words ("Hey Atlas"), for the sentences
    this PC writes when a clip is refused. The phrase is a per-PC setting
    whose shipped value is `hey_atlas` (2026-11-25), so a fixed name would
    tell a fresh PC's owner the wrong words."""
    if jarvis_wakeword is None:
        return "Hey Atlas"
    try:
        return str(jarvis_wakeword.phrase_title())
    except Exception:
        return "Hey Atlas"


def _wake_confirm(samples, sample_rate: int, first_at: float) -> str:
    """"off" (the setting is not on), "agreed", "disagreed", or
    "unavailable" (on, but the second detector cannot run here - the first
    one then decides alone, as before, and status() says so)."""
    if not _wake_confirm_wanted():
        return "off"
    if jarvis_microwake is None or not _second_detector_phrase_ok():
        return "unavailable"
    try:
        verdict, _spot = jarvis_microwake.confirm(samples, sample_rate, first_at)
    except Exception:
        return "unavailable"
    return verdict if verdict in ("agreed", "disagreed") else "unavailable"


def _wake_confirm_state() -> dict:
    """status()'s wake.confirm: the setting, and whether the second
    detector can run. Cheap (jarvis_microwake.status loads no model)."""
    wanted = _wake_confirm_wanted()
    if jarvis_microwake is None:
        st = {"available": False,
              "why": "jarvis_microwake.py is not in the backend folder (run the patch script)"}
    else:
        try:
            st = jarvis_microwake.status()
        except Exception as exc:
            st = {"available": False, "why": f"it could not be asked ({type(exc).__name__})"}
    if st.get("available") and not _second_detector_phrase_ok():
        # The package is installed, but its ONE model is for another phrase:
        # it could never agree, so it is not usable on this PC until the wake
        # phrase is "hey_jarvis" (2026-11-25). Said here, and `_wake_confirm`
        # treats it as unavailable so a wake is never silently dropped.
        try:
            heard = str(jarvis_wakeword.phrase_title())
        except Exception:
            heard = "Hey Atlas"
        st = {"available": False,
              "why": ("its own model only hears \"Hey Jarvis\", and this PC listens for "
                      f"\"{heard}\" - set [voice] wake_phrase = \"hey_jarvis\" to use it")}
    active = wanted and bool(st.get("available"))
    if active:
        note = ""
    elif wanted:
        note = ("both detectors are chosen, but the second one cannot run on this PC ("
                + str(st.get("why") or "unknown reason").rstrip(".")
                + "), so the first one decides alone, as before")
    else:
        note = ""
    return {"setting": "both" if wanted else "one", "active": active,
            "available": bool(st.get("available")), "why": str(st.get("why") or ""),
            "engine": "microWakeWord (pymicro-wakeword)",
            "agree_seconds": getattr(jarvis_microwake, "AGREE_SECONDS", 1.0)
            if jarvis_microwake is not None else 1.0,
            "note": note}


# ---------------------------------------------------------------------------
# clean_dictation() - adapted from Handy (https://github.com/cjpais/Handy,
# src-tauri/src/audio_toolkit/text.rs: remove_filler_words,
# collapse_stutters, normalize_transcription_output), ported from Rust to
# Python. MIT License, Copyright (c) 2025 CJ Pais - the full notice is in
# THIRD-PARTY-NOTICES.txt at the top of this repository. Only the English
# lists are used: the speech-to-text model on this PC is English.
# ---------------------------------------------------------------------------

#: Handy's UNIVERSAL_FILLER_WORDS (never a real word in any language) plus
#: its English-only list ("um", "ah", "eh").
_FILLER_WORDS = ("uh", "uhm", "umm", "uhh", "uhhh", "ehh", "ehm", "ahm", "hmm", "hm",
                 "mmm", "um", "ah", "eh")
_FILLER_PATTERNS = tuple(re.compile(r"\b" + re.escape(w) + r"\b[,.]?", re.IGNORECASE)
                         for w in _FILLER_WORDS)
_MULTI_SPACE = re.compile(r"\s{2,}")


def _opens_sentence(kept: str) -> bool:
    t = kept.rstrip()
    return not t or t[-1] in ".!?…"


def _remove_filler_matches(text: str, pattern) -> str:
    """Deletes every match; a capitalised filler that opened a sentence
    hands its capital on ("Um, so I think" -> "So I think")."""
    kept = []
    owed = False
    resume = 0

    def push(segment: str) -> None:
        nonlocal owed
        if owed:
            for i, ch in enumerate(segment):
                if ch.isalnum():
                    owed = False
                    kept.append(segment[:i] + ch.upper() + segment[i + 1:])
                    return
        kept.append(segment)

    for m in pattern.finditer(text):
        push(text[resume:m.start()])
        if m.group(0)[:1].isupper() and _opens_sentence("".join(kept)):
            owed = True
        resume = m.end()
    push(text[resume:])
    return "".join(kept)


def _collapse_stutters(text: str) -> str:
    """Three or more of the same word in a row become one ("I I I" -> "I")."""
    words = text.split()
    if not words:
        return text
    out, i = [], 0
    while i < len(words):
        w = words[i]
        low = w.lower()
        n = 1
        if low.isalpha():
            while i + n < len(words) and words[i + n].lower() == low:
                n += 1
        out.append(w)
        i += n if n >= 3 else 1
    return " ".join(out)


def clean_dictation(text: str) -> str:
    """What talk-to-type types: the words without "um"/"uh", a stutter
    collapsed, spaces tidied. Never adds a word."""
    out = str(text or "")
    for pattern in _FILLER_PATTERNS:
        out = _remove_filler_matches(out, pattern)
    out = _collapse_stutters(out)
    return _MULTI_SPACE.sub(" ", out).strip()

# ---------------------------------------------------------------------------
# Dictation finishing (2026-12-10): the owner's own words, and spoken layout.
#
# The speech-to-text model (Parakeet) has no word list to bias it, so a name
# or a project word it has never seen comes out as the nearest common words.
# These two steps run on the TEXT, after the model, on dictation clips only
# (talk-to-type). Neither adds a word the owner did not say, nor reaches a
# network: they are fixed rules over a list in `[voice] dictation_words`.
#
#   dictation_words = ["Atlas", "Tailscale", "Kokoro", "Mario", "Aida=Ayda"]
#
# A plain entry fixes the spelling and capitals of that word when the model
# heard it with at most one letter wrong (words of 5+ letters only, so short
# real words are never rewritten). "heard=meant" replaces exactly what the
# model tends to write, whole words, any capitals.
# ---------------------------------------------------------------------------

_LAYOUT_PATTERNS = (
    (re.compile(r"[ \t]*\bnew[ -]?paragraph\b[,.]?[ \t]*", re.I), "\n\n"),
    (re.compile(r"[ \t]*\b(?:new|next)[ -]?line\b[,.]?[ \t]*", re.I), "\n"),
    (re.compile(r"[ \t]*[,.]?[ \t]*\bquestion mark\b[,.]?", re.I), "?"),
    (re.compile(r"[ \t]*[,.]?[ \t]*\bexclamation (?:point|mark)\b[,.]?", re.I), "!"),
    (re.compile(r"[ \t]*[,.]?[ \t]*\bfull stop\b[,.]?", re.I), "."),
)


def apply_spoken_layout(text: str) -> str:
    """"new line" / "new paragraph" / "question mark" / "exclamation point" /
    "full stop" spoken in the middle of dictation become the thing itself.
    "period" and "comma" are NOT touched: they are real words too ("the
    Jurassic period"), and the model already punctuates by itself."""
    out = str(text or "")
    for pat, repl in _LAYOUT_PATTERNS:
        out = pat.sub(repl, out)
    # What follows a break or a mark starts a sentence.
    out = re.sub(r"([.?!]|\n)([ \t]*)([a-z])",
                 lambda m: m.group(1) + m.group(2) + m.group(3).upper(), out)
    out = re.sub(r"[ \t]+\n", "\n", out)
    out = re.sub(r"\n[ \t]+", "\n", out)
    return out.strip()


def _dictation_entries() -> list:
    raw = _cfg("dictation_words", [])
    if not isinstance(raw, (list, tuple)):
        return []
    out = []
    for item in raw[:500]:
        item = str(item or "").strip()
        if 0 < len(item) <= 60:
            out.append(item)
    return out


def _one_letter_off(a: str, b: str) -> bool:
    """True when a and b (same case-folding) differ by one insert, delete or
    substitute, or one adjacent swap."""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        diffs = [i for i in range(la) if a[i] != b[i]]
        if len(diffs) == 1:
            return True
        return (len(diffs) == 2 and diffs[1] == diffs[0] + 1
                and a[diffs[0]] == b[diffs[1]] and a[diffs[1]] == b[diffs[0]])
    if la > lb:
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]


_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'\u2019-]*")


def apply_dictation_words(text: str, entries: Optional[list] = None) -> str:
    """Spell the owner's own words the way the owner spells them. Never adds,
    removes or reorders a word."""
    entries = _dictation_entries() if entries is None else entries
    if not entries or not text:
        return text
    mapped, plain = {}, []
    for e in entries:
        if "=" in e:
            heard, meant = (x.strip() for x in e.split("=", 1))
            if heard and meant:
                mapped[heard.lower()] = meant
        else:
            plain.append(e)
    exact = {w.lower(): w for w in plain}

    def fix(m):
        word = m.group(0)
        low = word.lower()
        if low in mapped:
            return mapped[low]
        if low in exact:
            return exact[low]
        if len(low) >= 5:
            for target_low, target in exact.items():
                if len(target_low) >= 5 and _one_letter_off(low, target_low):
                    return target
        return word

    out = _WORD_RE.sub(fix, text)
    # A multi-word "heard=meant" (e.g. "tail scale=Tailscale").
    for heard_low, meant in mapped.items():
        if " " in heard_low:
            out = re.sub(r"\b" + re.escape(heard_low).replace(r"\ ", r"\s+") + r"\b",
                         lambda _m, meant=meant: meant, out, flags=re.I)
    return out


def finish_dictation(text: str) -> str:
    """The two steps above, in order. Used for talk-to-type only."""
    try:
        return apply_spoken_layout(apply_dictation_words(text))
    except Exception:
        return text


def _tap_to_fix(cleaned: str) -> tuple:
    """Dictation's last step (jarvis_voice_fixes.py): the owner's words from
    Settings spelled their way, the learned fixes, and one row per word for the
    app's tap-to-fix strip. Without that module, plain dictation."""
    try:
        import jarvis_voice_fixes
    except Exception:
        return finish_dictation(cleaned), "", []
    own = _dictation_entries()
    try:
        added = jarvis_voice_fixes.view()["words"]
    except Exception:
        added = []
    try:
        text = apply_spoken_layout(apply_dictation_words(cleaned, own + added))
    except Exception:
        text = cleaned
    return jarvis_voice_fixes.finish(
        text, [e.split("=", 1)[-1].strip() for e in own])


#: A clip longer than this (the VAD's speech span, which keeps 0.3 s either
#: side - so about 1.4 s of words) is never a stop: "Hey Jarvis, stop the
#: timer" is a request, and goes through every check.
STOP_MAX_SECONDS = 2.0
#: While Jarvis itself said "stop" this recently (its own voice may reach
#: the microphone), the stop word is not trusted.
STOP_ECHO_SECONDS = 30.0
_RECENT_SAYS: list = []           # [(monotonic time, text, mic)], newest last
_SAYS_LOCK = threading.Lock()
#: The WHOLE word (T11). r"\bstop" also matched "stopped", "stops",
#: "stopwatch", so any sentence with one of those made the owner's real
#: "stop" be ignored for 30 seconds.
_STOP_WORD = re.compile(r"\bstop\b", re.I)
#: say() takes `mic`: the route can say which app will play the words, so
#: Jarvis saying "stop" to the phone does not silence the desktop's stop word.
SAY_TAKES_MIC = True


def _norm_mic(mic) -> str:
    mic = str(mic or "").strip().lower()
    return mic if mic in ("phone", "desktop") else ""


def _jarvis_said_stop(mic: str = "") -> Optional[tuple]:
    """(seconds ago, what Jarvis said) when Jarvis itself said the word
    "stop" within STOP_ECHO_SECONDS, where its voice could reach `mic`;
    else None. Kept per app: words said for one app ("phone" or "desktop")
    only count against that app's microphone. Words said with no app named
    (what the say route does today) count against both, and a clip with no
    microphone named is checked against everything."""
    mic = _norm_mic(mic)
    now = time.monotonic()
    with _SAYS_LOCK:
        for t, s, said_to in reversed(_RECENT_SAYS):
            if now - t >= STOP_ECHO_SECONDS or not _STOP_WORD.search(s):
                continue
            if mic and said_to and said_to != mic:
                continue
            return now - t, s
    return None


def _remember_said(text: str, mic: str = "") -> None:
    now = time.monotonic()
    with _SAYS_LOCK:
        _RECENT_SAYS.append((now, text[:500], _norm_mic(mic)))
        del _RECENT_SAYS[:-20]


#: `[voice] stop_word_ends_work` (default true, 2026-12-15): a bare "stop" -
#: heard by the stop-word model, with no "Hey Atlas" first - also ends the
#: running task and the answer being written, not only the speech. Turning it
#: off only takes that away again: "stop" then silences speech, as before.
STOP_ENDS_WORK_KEY = "stop_word_ends_work"


def _stop_ends_work_on() -> bool:
    v = _cfg(STOP_ENDS_WORK_KEY, True)
    if isinstance(v, str):
        return v.strip().lower() not in ("false", "off", "no", "0")
    return v is not False


def _stop_work(mic: str = "") -> dict:
    """The fields a bare "stop" adds to its Heard: {} when nothing was running,
    the switch is off, or this PC predates jarvis_stop_all.stop_work. Only
    called once the stop word was heard AND the echo guard passed. Never
    raises: a failure here must not lose the stop of the speech itself."""
    if not _stop_ends_work_on():
        return {}
    try:
        import jarvis_stop_all as SA
    except Exception:
        return {}
    if not hasattr(SA, "stop_work"):
        return {}
    try:
        if not SA.work_running():
            return {}
        out = SA.stop_work(by=f"{_norm_mic(mic) or 'a microphone'}, a spoken stop")
    except Exception:
        return {}
    return {"stopped_work": bool(out.get("stopped")),
            "stopped_said": str(out.get("message") or "")}


#: F3 (the 2026-10-18 frontiers audit; landed 2026-10-20). Jarvis's own
#: spoken answer can reach the microphone through open speakers, and CAM++ can
#: verify a cloned voice as the owner. So say() records when its sound should
#: have finished - the WAV's own length - plus this acoustic tail, and hear()
#: refuses the AUTOMATIC "the owner said something" path while that window is
#: open. The explicit barge-in answers are decided before the gate: barge_in()
#: (source=barge_in) and the "stop" word check below still work during
#: playback; only turning Jarvis's own words into a command is blocked.
ECHO_TAIL_SECONDS = 0.25
_SPEAKING_UNTIL: dict = {}       # mic ("" = every app) -> monotonic end
_SPEAK_LOCK = threading.Lock()
ECHO_REFUSAL = ("Jarvis is still speaking, or has just stopped, so this could be "
                "its own voice through the speakers. The clip was not checked and "
                "not acted on - say it again once it is quiet.")


def _mark_speaking(mic: str = "", seconds: float = 0.0) -> None:
    """Record that Jarvis's sound for `mic` ends `seconds` from now, plus the
    acoustic tail. Called by say() after synthesis; never raises."""
    m = _norm_mic(mic)
    try:
        end = time.monotonic() + max(0.0, float(seconds or 0.0)) + ECHO_TAIL_SECONDS
    except (TypeError, ValueError):
        return
    with _SPEAK_LOCK:
        if end > _SPEAKING_UNTIL.get(m, 0.0):
            _SPEAKING_UNTIL[m] = end


def is_speaking(mic: str = "") -> bool:
    """True while Jarvis's own playback (or its 250 ms tail) may still reach
    `mic`'s microphone; `mic` empty asks about any app. Public so status and
    tests can see the window without playing anything."""
    m = _norm_mic(mic)
    now = time.monotonic()
    with _SPEAK_LOCK:
        if m:
            return (_SPEAKING_UNTIL.get(m, 0.0) > now
                    or _SPEAKING_UNTIL.get("", 0.0) > now)
        return any(end > now for end in _SPEAKING_UNTIL.values())


def _reset_speaking_for_tests() -> None:
    """Clear the playback windows and the stop-word memory (test helper)."""
    with _SPEAK_LOCK:
        _SPEAKING_UNTIL.clear()
    with _SAYS_LOCK:
        _RECENT_SAYS.clear()


#: hear() takes `mic` (voice-mic.patch checks for this before passing it, so
#: a jarvis_hud.py patched against a newer jarvis_speech.py never calls an
#: older one with an argument it does not know).
TAKES_MIC = True


@dataclass
class Heard:
    is_owner: bool
    text: str = ""
    score: float = 0.0
    threshold: float = 0.0
    available: bool = True
    source: str = "push_to_talk"
    reason: str = ""
    mode: str = "owner"
    seconds: float = 0.0
    engine: str = ""
    #: source=wake_word only: "hey Jarvis" was in this clip (spotter AND
    #: transcript), or the clip came inside the follow-up window. False on a
    #: wake-word clip means "not for Jarvis": a client drops it silently.
    wake_heard: bool = False
    wake_score: float = 0.0
    #: The clip held only "hey Jarvis": the next wake-word clip within
    #: `awake_seconds` needs no phrase of its own.
    awake: bool = False
    awake_seconds: float = 0.0
    #: Which voice print decided: "phone", "desktop", "general" (the old
    #: single print) or "" - see jarvis_voice.py, "ONE VOICE PRINT PER
    #: MICROPHONE". Shown, never branched on by a client.
    voice_print: str = ""
    #: source=wake_word only: the clip was the stop word. Silence the reply
    #: being spoken and do nothing else (no words, no owner check).
    stop: bool = False
    #: source=wake_word only: the clip sounded like "stop", but Jarvis had
    #: just said the word itself, so it was NOT acted on. `reason` says so,
    #: in words an app can show as they are.
    stop_ignored: bool = False
    #: A bare "stop" (no wake phrase needed) also ended Atlas's own work: the
    #: running task and the answer being written (2026-12-15, the owner's
    #: "always-on quick phrases"; jarvis_stop_all.stop_work). Never a focus
    #: session, Live or screen watching. `stopped_said` is the PC's sentence,
    #: for an app to show as it is. Additive: an older app ignores both.
    stopped_work: bool = False
    stopped_said: str = ""
    #: Since 2026-09-24 (the stricter voice check). The clip had less speech
    #: than a command needs (`min_seconds`, jarvis_voice.MIN_COMMAND_SECONDS)
    #: and was refused before any voice check - "say a little more".
    too_short: bool = False
    min_seconds: float = 0.0
    #: The first 400 ms of this clip were EXACT digital zeros: the microphone
    #: is deaf (voice.rs re-opens the device ONCE at the START of a recording
    #: when it sees this then). `reason` carries MIC_SILENT_WORDS; a client
    #: shows it and records nothing. Additive: an older client ignores it, and
    #: an older PC never sends it.
    silent: bool = False
    #: source=wake_word only (2026-09-27): the owner's "hey Jarvis" clip,
    #: but another microphone's copy of the same words (within
    #: SAME_WAKE_SECONDS) was already acted on. No words, `wake_heard`
    #: false: both apps drop it without a word.
    other_device: bool = False
    #: Jarvis Live only (2026-11-05). While the session's latch is on, a clip
    #: of `jarvis_live.RADIO_GUARD_S` of speech or more is still put to the
    #: CAM++ embedding, and this is True when it did not sound like the owner:
    #: a radio, a television, a call in the room. It was DROPPED - not
    #: transcribed, not sent to the model - and it is not a failure, so an app
    #: shows nothing at all. `reason` is
    #: "background_media_rejected"; see `jarvis_live.IGNORED_BACKGROUND` for
    #: the shape the route answers. Additive: an older client ignores it.
    ignored_unmatched_speaker: bool = False
    #: The strictness the voice was checked at: "very_strict" or "balanced"
    #: ("" when no check ran).
    strictness: str = ""
    #: May an answer that draws on email, calendar, notes or memory be READ
    #: ALOUD for this request? (jarvis_voice.may_speak, from the owner's
    #: "private answers" setting.) False: show such an answer on screen only.
    private_aloud: bool = False
    #: May an answer that uses what Jarvis REMEMBERS (the chat route's
    #: `injected_facts`) be read aloud, when nothing else about it is
    #: private? jarvis_voice.memory_aloud(): yes by default (the owner's
    #: choice, 2026-09-24), no with the "memory_on_screen" setting. An app
    #: that finds no such field (an older PC) treats it as false.
    memory_aloud: bool = False
    #: May an answer that uses a SENSITIVE saved fact (the chat route's
    #: `injected_sensitive` > 0) be read aloud? True only when the owner chose
    #: "sensitive_aloud" (jarvis_voice.sensitive_aloud()) AND this voice
    #: passed a real check - never in broad mode. Not implied by
    #: memory_aloud or private_aloud (the owner's decision, 2026-09-24). An
    #: app that finds no such field treats it as false.
    #: All three *_aloud are false, too, when the owner chose "only trust the
    #: talk button" (jarvis_voice `hands_free: button_only`) and this clip's
    #: source is not `push_to_talk` - "hey Jarvis", or no source said.
    sensitive_aloud: bool = False
    #: May an answer about the SCREEN (the `read_screen` read, "Look at
    #: this" / "Watch with me") be read aloud for this request, as far as
    #: the hands-free settings go? jarvis_voice.screen_aloud(source): true
    #: for the talk button, and for every clip under "same as the talk
    #: button" (the default); under "only trust the talk button", true for
    #: any other clip only when the owner chose `screen_aloud` (the owner's
    #: decision, 2026-09-28). Every earlier rule (a sensitive fact, a private
    #: question or tool) still comes first in the apps. An app that finds no
    #: such field (an older PC) treats it as false.
    screen_aloud: bool = False
    #: The words asked about something private (the router's private-topic
    #: backstop). A hint for the app, not a guarantee - see JARVIS-API.md.
    question_private: bool = False
    #: Jarvis Live (since 2026-09-28, jarvis_live.py). "" for a clip that has
    #: nothing to do with Live. For a `live` clip: the session after it -
    #: "on", "paused" (the clip was not looked at), "off" (no session on this
    #: device: `available` is false too - stop sending), "ended" (the owner's
    #: words ended it). For any clip whose words started Live: "started" -
    #: or "refused", with `reason` in words, when Live could not start (no
    #: real voice check yet, or standby).
    live: str = ""
    #: Why Live is paused, when it is: "card" or "other_voices"
    #: (jarvis_live.PAUSE_WORDS). The app shows the words, not this code.
    live_pause: str = ""
    #: "other_voices" after a few clips in a row that were not the owner's.
    live_hint: str = ""
    #: A FIXED line for the app to say now (jarvis_live.LINES): "I'm
    #: listening.", "Say a bit more, so I can tell it's you." (at most once a
    #: minute), "Okay. Live ended.", "Okay, 20 more minutes.". Never anything
    #: heard, so it is safe in any room and says nothing private.
    live_say: str = ""
    #: Why Live ended with this clip ("bye"), from jarvis_live.END_WORDS.
    live_ended: str = ""
    #: A too-short Live clip, put to the voice check only (NEVER to
    #: speech-to-text): "owner" - probably the owner, so both apps show
    #: "Didn't catch that - say a bit more"; "other" - counted as another
    #: voice, and nothing is shown or said.
    live_short: str = ""
    #: The owner's "hey Jarvis" at THIS device while Live is on the OTHER one
    #: ("phone" / "desktop"): the app offers "Live is on your phone - move it
    #: here?" instead of answering. `other_device` is true with it.
    live_elsewhere: str = ""
    #: The FIXED line to say if Live's answer to THIS clip cannot be had
    #: (2026-12-10; "" while `[live] say_failures` is off, the default).
    #: Never anything heard. An older app ignores it.
    live_fail_say: str = ""
    #: Live errands (2026-12-19, jarvis_live_errands.py): the owner's words
    #: asked for an ERRAND in so many words ("in the background, ..."), and
    #: `text` is the job with that phrase taken off. The app starts it (POST
    #: /api/voice/live {"do": "errand"}), says the PC's fixed line and LISTENS
    #: AGAIN, rather than answering it as a turn. Additive: an older app
    #: answers `text` as an ordinary Live question, as it always did.
    live_errand: bool = False
    #: Talk-to-type, polished only (2026-12-02): the words were tidied by the
    #: model (False: the plainly cleaned words, because there was no usable
    #: model answer). `rewrite`: these words REPLACE the last `replaces_chars`
    #: characters this PC gave the desktop - select that many in the same
    #: window and paste over them. Additive: an older client ignores all
    #: three, and an older PC never sends them.
    polished: bool = False
    rewrite: bool = False
    replaces_chars: int = 0
    #: Dictation only (tap-to-fix, 2026-12-22, jarvis_voice_fixes.py): one row
    #: per word of `text` - {"w", "after", "was", "suggest"} - with `lead`
    #: being what comes before the first word, so `lead + w + after + ...` is
    #: `text` exactly. `was` is what was heard where a learned fix changed it.
    #: Empty for every other source; an older app ignores both.
    lead: str = ""
    words: list = field(default_factory=list)

    def as_dict(self) -> dict:
        """What /api/voice/utterance sends back - assuming, as the desktop's
        voice.rs also does, that the route sends this dict as it is (the
        route's reply line is not in this repository to check).

        Carries BOTH clients' names for the same facts. The desktop reads
        `is_owner` / `available` (voice.rs HeardRaw). The phone reads `ok` /
        `owner` (VoiceModels.kt Heard). `ok` means a transcript was actually
        produced: the owner check passed AND there was an engine to turn the
        words into text. The phone tells "that didn't sound like you" apart
        from "too short" by `threshold > 0`, which only a clip that reached
        the voice check has.
        """
        d = asdict(self)
        d["owner"] = bool(self.is_owner)
        d["ok"] = bool(self.is_owner and self.available)
        return d


def _takes(fn, name: str) -> bool:
    """Whether `fn` accepts keyword `name` - jarvis_voice / jarvis_wakeword on
    the PC may be older than this file (`sample_rate` came 2026-09-23,
    `mic` 2026-09-24)."""
    try:
        import inspect
        return name in inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False


def _takes_rate(fn) -> bool:
    return _takes(fn, "sample_rate")


def _min_command_seconds() -> float:
    """The least speech a command needs (jarvis_voice, "MIN_COMMAND_SECONDS"),
    or 0 - no minimum - for a jarvis_voice.py older than it, or in broad
    mode, where no voice is being checked."""
    if jarvis_voice is None or not hasattr(jarvis_voice, "min_command_seconds"):
        return 0.0
    if str(_cfg("mode", "owner") or "owner").strip().lower() == "broad":
        return 0.0
    try:
        return float(jarvis_voice.min_command_seconds())
    except Exception:
        return 0.0


def _has_print(mic: str) -> bool:
    try:
        return jarvis_voice.find_profile(mic)[0] is not None
    except Exception:
        return False


def _note_short(mic: str) -> None:
    """Counts a too-short clip towards the owner's repeat rate."""
    try:
        jarvis_voice.note_outcome(False, jarvis_voice.settings()["strictness"], mic,
                                  too_short=True)
    except Exception:
        pass


def _note_for_history(words: str, verdict, embedder, source: str = "") -> None:
    """Tell the chat history (jarvis_chat_log) that THIS PC's speech route
    produced these words from a voice that passed the check, so the chat
    turn that carries them is recorded as "voice" rather than
    "voice_unverified". A hash is kept, never the words (see
    jarvis_chat_log.note_transcript). Never raises: history must never be
    the reason a spoken turn fails.

    `source` - how the clip started, "push_to_talk" or "wake_word" - goes
    with it (since 2026-09-24), so automatic learning can honour the
    owner's "hands-free" voice setting (jarvis_auto_learn.check_voice). A
    jarvis_chat_log.py older than that is not given it."""
    try:
        import jarvis_chat_log
        kw = {}
        if _takes(jarvis_chat_log.note_transcript, "source"):
            kw["source"] = str(source or "")
        jarvis_chat_log.note_transcript(
            words, strictness=str(getattr(verdict, "strictness", "") or ""),
            model=_deciding_model(verdict, embedder),
            mode=str(getattr(verdict, "mode", "") or ""), **kw)
    except Exception:
        pass


def _deciding_model(verdict, embedder) -> str:
    """Which speaker model decided the check, in words: the model of the
    verdict's last check (jarvis_voice.plan lists the deciding one last) -
    "the stronger voice-ID model" when that was it. `embedder` is only the
    SMALL model hear() built, so its name said "small" even when the
    stronger one decided, and automatic learning (which trusts voice only
    when the stronger model decided, very strict, mode owner - GUARDS L8)
    could not tell. Falls back to the embedder's name."""
    try:
        checks = list(getattr(verdict, "checks", None) or [])
        last = checks[-1] if checks else None
        if isinstance(last, dict) and last.get("model"):
            return str(last["model"])
    except Exception:
        pass
    return str(getattr(embedder, "name", "") or "")


def _session_trusted(verdict) -> bool:
    """Is this clip covered by an Atlas Live session the owner opened
    (`_SessionTrusted`)? Enough for an ordinary remembered fact to be read
    aloud; never enough for a private or sensitive one."""
    return str(getattr(verdict, "mode", "") or "") == "session"


def _really_checked(verdict, *, very: bool = False) -> bool:
    """Did the owner's voice pass a real check - not broad mode, which lets
    every voice in - and, with `very`, at the very strict setting?"""
    if str(getattr(verdict, "mode", "") or "") == "broad":
        return False
    strictness = str(getattr(verdict, "strictness", "") or "")
    if very:
        return strictness == "very_strict"
    return bool(strictness)


#: The one clip that skips the owner check (the owner's request of
#: 2026-11-02): the phone's own mic press. BOTH the source and the
#: microphone must say so - the desktop's talk button sends the same
#: `push_to_talk` with `mic=desktop` and is still checked, and a clip that
#: does not name its microphone is treated as unknown, so it is checked too
#: (fail closed).
QUICK_MESSAGE_SOURCE = "push_to_talk"
QUICK_MESSAGE_MIC = "phone"


def _is_quick_message(source: str, mic: str) -> bool:
    """Is this the phone's mic press - the one surface with no owner check?
    See `QUICK_MESSAGE_SOURCE` and `_QuickMessage`."""
    return (str(source or "") in (QUICK_MESSAGE_SOURCE, SOURCE_DICTATE)
            and str(mic or "") == QUICK_MESSAGE_MIC)


def _memory_aloud() -> bool:
    try:
        return bool(jarvis_voice.memory_aloud())
    except Exception:
        return False


def _sensitive_aloud() -> bool:
    try:
        return bool(jarvis_voice.sensitive_aloud())
    except Exception:
        return False                # an older jarvis_voice.py: on screen


def _source_trusted(source: str) -> bool:
    """Is a clip from `source` trusted like the talk button? (The owner's
    "hands-free" voice setting, jarvis_voice.hands_free_trusted.) A
    jarvis_voice.py older than that setting: yes, as it always was. One that
    cannot answer: no - the answer stays on screen."""
    fn = getattr(jarvis_voice, "hands_free_trusted", None)
    if fn is None:
        return True
    try:
        return bool(fn(source))
    except Exception:
        return False


def _screen_aloud(source: str, trusted: bool) -> bool:
    """May an answer about the screen be read aloud for a clip from
    `source`? (jarvis_voice.screen_aloud, the owner's decision of
    2026-09-28.) A jarvis_voice.py older than that setting: the same as the
    hands-free trust (`trusted`) - the setting is not there, so it is off.
    One that cannot answer: no - the answer stays on screen."""
    fn = getattr(jarvis_voice, "screen_aloud", None)
    if fn is None:
        return bool(trusted)
    try:
        return bool(fn(source))
    except Exception:
        return False


def _private_aloud() -> bool:
    try:
        return bool(jarvis_voice.may_speak(True, "voice")["speak"])
    except Exception:
        return False


def _question_private(text: str) -> bool:
    try:
        return bool(jarvis_voice.looks_private(text))
    except Exception:
        return False


def _live_fields(mic: str) -> dict:
    """The Live session as a clip's reply carries it: state, pause, hint."""
    if jarvis_live is None:
        return {"live": "off"}
    try:
        st = jarvis_live.ENGINE.status()
    except Exception:
        return {"live": "off"}
    on = bool(st.get("on")) and st.get("device") == _norm_mic(mic)
    fail = ""
    try:
        if on and jarvis_live.fail_line_enabled():
            fail = jarvis_live.SAY_FAILED
    except Exception:
        fail = ""
    return {"live": (str(st.get("state") or "off") if on else
                     ("ended" if st.get("state") == "ended" else "off")),
            "live_pause": str(st.get("paused") or "") if on else "",
            "live_hint": str(st.get("hint") or "") if on else "",
            "live_fail_say": fail}


def _owner_cosine(samples, sample_rate, mic: str):
    """How much this clip sounds like the enrolled owner (0.0-1.0), or None.

    THE CHEAP HALF OF THE OWNER CHECK, and the one the Live latch may not
    skip (2026-11-05): one CAM++ embedding and one `cosine` against the
    enrolled print's own centroid - about 15 ms of work on a clip already in
    RAM, no strict check, no cohort, no thresholds per condition, nothing
    written and nothing kept. `jarvis_voice.find_profile` reads the print the
    same way the real check does, so the guard compares against the print the
    owner enrolled, per microphone.

    None means "could not tell": no voice module, no print, no model, or a
    clip the embedder cannot use. A guard that cannot measure must not
    swallow the owner's words, so None is never a rejection - see `hear`.
    """
    if jarvis_voice is None:
        return None
    try:
        prof = jarvis_voice.find_profile(mic)
    except Exception:
        return None
    centroid = getattr(prof, "centroid", None) if prof is not None else None
    if not centroid:
        return None
    try:
        try:
            emb = jarvis_voice.EcapaEmbedder()
        except Exception:
            emb = jarvis_voice.Embedder()
        vec = jarvis_voice.embed_with(emb, samples, sample_rate)
        if not vec:
            return None
        got = float(jarvis_voice.cosine(vec, centroid))
    except Exception:
        return None
    return got if got == got else None          # NaN is "could not tell"


def _live_refusal(mic: str, source: str) -> tuple:
    """(refusal or None, check-only). A `live` clip is looked at only while
    THIS microphone's Live session is on and not paused; anything else is
    refused here - before the file is read, before any speech is looked for,
    never checked, never turned into words. The one exception is a VOICE
    pause (other voices, or trouble with the owner's voice): then the clip
    may be put to the voice check - check-only is True - so the owner's own
    voice carries Live on without a tap. Still never transcribed unless it
    passes."""
    if jarvis_live is None:
        return Heard(False, source=source, available=False, live="off",
                     reason="jarvis_live.py is not in the backend folder"), False
    try:
        acc = jarvis_live.ENGINE.accepts(mic)
    except Exception as exc:
        return Heard(False, source=source, available=False, live="off",
                     reason=f"Jarvis Live could not be read ({type(exc).__name__})"), False
    if acc.get("ok"):
        return None, False
    if acc.get("check"):
        return None, True
    if acc.get("state") == "paused":
        return Heard(False, source=source, live="paused", live_pause=str(acc.get("code") or ""),
                     live_hint=_live_fields(mic).get("live_hint", ""),
                     reason=str(acc.get("words") or "")), False
    return Heard(False, source=source, available=False, live="off",
                 reason=str(acc.get("words") or "")), False


def _near_miss(verdict) -> bool:
    """A refusal close to the bar: probably the owner, recognised badly."""
    try:
        th, sc = float(verdict.threshold or 0.0), float(verdict.score or 0.0)
    except (TypeError, ValueError):
        return False
    return th > 0 and sc < th and sc >= th * jarvis_live.NEAR_MISS


def _live_elsewhere(mic: str) -> str:
    """The device Live is on, when that is not `mic`'s; else ""."""
    if jarvis_live is None:
        return ""
    try:
        return jarvis_live.ENGINE.on_elsewhere(mic)
    except Exception:
        return ""


def _offer_move(mic: str, engine: str, common: dict) -> Optional[Heard]:
    """The owner said "hey Jarvis" to THIS device while Live runs on the
    OTHER one: not answered here - the app offers "Live is on your phone -
    move it here?" (a tap moves it). Never silently dropped (the voice play
    test, 2026-09-28). Nothing from the words is kept."""
    elsewhere = _live_elsewhere(mic)
    if not elsewhere:
        return None
    return Heard(True, text="", engine=engine, wake_heard=False, other_device=True,
                 live_elsewhere=elsewhere,
                 reason=f"Live is on your {jarvis_live.device_words(elsewhere)}", **common)


def _live_phrase(text: str):
    if jarvis_live is None:
        return None
    try:
        return jarvis_live.phrase(text)
    except Exception:
        return None


def _wake_alone_starts() -> bool:
    if jarvis_live is None:
        return False
    try:
        return bool(jarvis_live.wake_alone_starts())
    except Exception:
        return False

def _live_errand(text: str) -> Optional[str]:
    """The job, when a Live sentence asks for an errand in so many words
    (jarvis_live_errands.match - plain code, no model); else None."""
    try:
        import jarvis_live_errands
        return jarvis_live_errands.match(text)
    except Exception:
        return None


def _live_start(mic: str, locked: Optional[bool] = None) -> Optional[dict]:
    """Starts Live on `mic` (the owner's own words, checked; `started_by`
    voice). None when there is nothing to start it on - no device named (an
    older app), or no jarvis_live.py; else jarvis_live's answer, which says
    why it did not start (no real voice check, standby) when it did not."""
    if jarvis_live is None or not _norm_mic(mic):
        return None
    try:
        if locked is None:
            return jarvis_live.ENGINE.start(mic, by="voice")
        return jarvis_live.ENGINE.start(mic, by="voice", locked=locked)
    except Exception:
        return None


def _live_trust_source(mic: str) -> str:
    try:
        return jarvis_live.ENGINE.trust_source(mic)
    except Exception:
        return "live_voice"          # cannot tell how it started: the stricter


class _SessionTrusted:
    """A clip allowed by the session's own strict check - no speaker model.

    Jarvis Live's session is verified by ONE real check (the owner's request of
    2026-11-01), so every later clip runs on that verification: no speaker
    model, nothing said about it, and no ask to verify again.

    `strictness` is the strictness of the check that verified the session
    ("very_strict" / "balanced", "" when the session cannot say). Carrying it
    is what keeps `_really_checked` answering for these clips exactly as it
    answered for the check that earned them: an answer that uses what Jarvis
    remembers may be read aloud, instead of Live saying "it's on your screen"
    about an answer it could say. It is the SESSION's verified check, never a
    claim that this particular clip was checked - `mode` stays "session", so
    nothing can mistake it for a fresh check, and the settings that gate a
    private answer (`_private_aloud`, `_sensitive_aloud`) are still asked.
    """
    is_owner = True
    score = 1.0
    threshold = 0.0
    mode = "session"
    voice_print = ""
    reason = "session trust"

    def __init__(self, strictness: str = ""):
        self.strictness = str(strictness or "")


def _wake_unchecked(mic: str) -> bool:
    """May this unlocked phone's "Hey Atlas" skip the voice check? Any doubt
    is no."""
    try:
        return not jarvis_live.voice_check_needed(
            jarvis_live.TRIGGER_WAKE, device=mic, locked=False)
    except Exception:
        return False


class _UnlockedPhone:
    """"Hey Atlas" on an unlocked phone, deliberately NOT voice-checked (the
    owner, 2026-11-03 and 2026-12-23). Not a passed check: no strictness and no
    voice print, so nothing private is read aloud on it and nothing is learned
    on its say-so (the same as `_QuickMessage`)."""
    is_owner = True
    score = 0.0
    threshold = 0.0
    mode = "unlocked_phone"
    voice_print = ""
    strictness = ""
    reason = "unlocked phone"


class _QuickMessage:
    """The phone's mic press: a clip that is deliberately NOT voice-checked.

    The owner's request of 2026-11-02: "when i do the mic press to make a
    short verbal message to jarvis, dont have it confirm my voice through the
    voice id". The press on his own paired phone is the act (like typing a
    message), so this verdict lets the words through without
    `jarvis_voice.verify()` ever being called - and the "say a little more"
    refusal, which exists only to give a speaker model enough audio, goes
    with it (`hear()`'s `short` is false for this clip).

    What it deliberately is NOT is a passed check. `mode` is not "owner",
    `strictness` and `voice_print` are empty, and `score`/`threshold` are 0,
    so:

      * `_really_checked()` answers False: no answer that draws on email,
        the calendar, notes or memory, and no answer that uses a saved fact,
        is READ ALOUD on this clip's say-so (`private_aloud`, `memory_aloud`
        and `sensitive_aloud` are all false - the answer is on the phone's
        screen). `screen_aloud` is the one that was never conditioned on the
        voice check, so it is unchanged.
      * automatic learning (`jarvis_auto_learn.check_voice`, GUARDS L8)
        refuses it for the same reason: a fact it mentions waits for the
        owner's card instead of being learned silently.
      * `threshold` 0 is also what the phone reads as "no check ran": a
        refusal that DID run the check has `threshold > 0`, and that is how
        the app tells "that didn't sound like you" from a short or unusable
        clip (`Heard.Outcome` in VoiceModels.kt).
      * it cannot open Jarvis Live: "let's talk" from this clip is an
        ordinary message (`hear()` does not read Live's phrases for it), so
        the one way into a session stays a passed check or the app's own
        Start control.

    Nothing may mistake it for a fresh check - `mode` says "quick_message" in
    the reply, in the chat log's `voice_check` facts, and in the delay table.
    """
    is_owner = True
    score = 0.0
    threshold = 0.0
    mode = "quick_message"
    voice_print = ""
    strictness = ""
    reason = ""


def _live_started(out: dict, engine: str, wake: bool, common: dict,
                  mic: str = "", verdict=None) -> Heard:
    """The reply to "let's talk": started, or refused in words.

    A Live session started BY THE OWNER'S VOICE is already verified, and this
    is where that is recorded (the owner's report of 2026-11-02: "I only have
    to verify my voice once at the beginning of Jarvis Live"). `_live_start`
    only runs for a clip that passed the owner check (the phrase is not looked
    at before it, and a short clip never reaches it), so the check that
    started Live IS the session's one check: asking the first `source=live`
    clip for a full sentence as well would be the second verification of the
    same session. `note_verified` is jarvis_live's own session verification -
    the same call a full Live sentence uses - so the strictness and the print
    that passed travel with it, and every later guard (a private or remembered
    answer read aloud, a re-enrolled print, a failed check) answers exactly as
    it did before.

    A start whose check was not a REAL one records nothing, so that session
    still earns its check on a full sentence: in broad mode every voice is let
    in, and `_really_checked` is what says so. (jarvis_live's own
    `_default_voice_ready` refuses to start Live in broad mode at all; this
    keeps the rule true for a caller that supplies its own voice_ready.)
    """
    if out.get("ok"):
        if mic and verdict is not None and getattr(verdict, "is_owner", False) \
                and _really_checked(verdict):
            try:
                jarvis_live.ENGINE.note_verified(
                    mic, strictness=str(getattr(verdict, "strictness", "") or ""),
                    label=str(getattr(verdict, "voice_print", "") or ""))
            except Exception:
                pass
        return Heard(True, text="", engine=engine, wake_heard=wake, live="started",
                     live_say=str(out.get("say") or jarvis_live.SAY_STARTED),
                     reason="Jarvis Live started", **common)
    return Heard(True, text="", engine=engine, wake_heard=wake, live="refused",
                 reason=str(out.get("error") or "Jarvis Live could not start"), **common)


def _too_short_reason(spoken: float, need: float) -> str:
    return (f"that was too short to be sure it was you ({spoken:.1f} seconds of "
            f"speech; a command needs at least {need:.1f}) - say a little more")


class _EarlyStt:
    """Speech-to-text started BESIDE the owner check (2026-10-20).

    The owner chose the voice-latency work order's Opt 3.1: `hear()` used to
    run the owner check (CAM++, ~140 ms) and then, only if it passed, the
    transcription (Parakeet TDT, ~219 ms) - one after the other, ~360 ms on
    every clip he speaks. Both read the SAME in-memory float samples and
    neither waits on the other's answer, so they now run at the same time
    and a verified clip costs ~219 ms instead of ~360 ms (~140 ms saved).

    THE PRIVACY RULE IS NOT MOVED, only made true of "used" instead of
    "made". If the check fails, `discard()` throws the words away before
    `hear()` returns: they are never returned, logged, stored, learned from
    or passed to any model. Three costs are said plainly, because a faster
    turn must not be bought with a hidden one:
      - a stranger's clip now also costs one local transcription whose
        answer is dropped unread - the model is on this PC, the words never
        leave this object, and nothing reads them;
      - a REFUSED clip answers a little later, not sooner: `discard()` waits
        for the worker it started, so a refusal costs the longer of the two
        steps (~219 ms instead of ~140 ms) rather than returning at once;
      - the first clip after a restart may load the speech-to-text model
        before the check instead of after it (Live's Start already pre-warms
        it, so in practice this is the desktop's first push-to-talk).

    One worker thread rather than a pool: exactly one job, and its lifetime
    is one `hear()` call. `join()` re-raises the engine's own error
    unchanged, so `hear()`'s existing "transcription failed" handling is
    exactly what it was when the call was inline.
    """

    def __init__(self, samples, sample_rate: int):
        self._samples = samples
        self._sample_rate = sample_rate
        self._text = ""
        self._error: Optional[BaseException] = None
        #: The transcription's own length, not how long `join()` waited:
        #: the delay numbers must still say what speech-to-text cost.
        self.ms = 0.0
        self._thread = threading.Thread(target=self._work, name="jarvis-stt-beside-check",
                                        daemon=False)
        self._thread.start()

    def _work(self) -> None:
        t0 = time.monotonic()
        try:
            self._text = _transcribe(self._samples, self._sample_rate)
        except BaseException as exc:      # noqa: BLE001 - join() re-raises it
            self._error = exc
        finally:
            self.ms = round((time.monotonic() - t0) * 1000.0, 1)
            # A finished worker holds no audio: the clip is the caller's
            # local, and this reference goes as soon as the words exist.
            self._samples = None

    def join(self) -> str:
        """Wait for the words and return them, or raise the engine's error."""
        self._thread.join()
        if self._error is not None:
            raise self._error
        return self._text

    def discard(self) -> None:
        """Not the owner: wait for the worker, then drop what it made.

        `text = ""` is the whole guarantee - the caller never sees the words,
        and this object is the only place they ever were. Waiting first is
        deliberate: a thread left behind would hold the clip's audio and keep
        a model running after the request said no.
        """
        self._thread.join()
        self._text = ""
        self._error = None


# --------------------------------------------------------------------------
#   Start working early: a Live DRAFT (the owner's pick 3B, 2026-12-14)
# --------------------------------------------------------------------------
#: The source the phone sends a draft under (`?source=live_draft`). Only sent
#: when Live's status says `limits.early_start` is on, so a PC older than this
#: is never sent one.
SOURCE_LIVE_DRAFT = "live_draft"
#: How long a draft's words are kept waiting for the real turn. The app waits
#: at most 4 s (`[live].max_pause_ms`' top), so 10 s is ample and nothing a
#: draft made outlives it by more.
DRAFT_KEEP_S = 10.0
DRAFT_KEPT = "kept for a moment, in case you have finished"
DRAFT_OFF = "starting early is switched off on this PC"
DRAFT_NOT_NOW = "not while Live is paused for a voice check"
DRAFT_NO_SPEECH = "no speech in that recording"


class _Draft:
    """The words of ONE Live draft, made while the app waits to be sure the
    owner has finished, and kept for at most DRAFT_KEEP_S.

    Why this keeps Opt 3.1's privacy rule (2026-10-20): the words are made
    BESIDE nothing and USED only by `hear()`, for a clip of exactly the same
    bytes, after that clip has passed everything a Live clip must pass - the
    session's state, the voice check or the session's trust, the radio guard.
    A clip that fails is `discard()`ed exactly as Opt 3.1's own words are. A
    draft nobody claims - the owner carried on, so the real clip is longer and
    different - is thrown away unread when the next clip arrives or when it
    goes stale. The words are never returned by the draft's own request,
    never logged, stored, learned from or sent to a model, and nothing but
    this one slot holds them.

    What a draft does NOT do, so nothing in it can act early: no voice check
    and none of the session's trust steps, no Live phrase ("goodbye" in a
    draft ends nothing), no history, no delay row, no model, no tool, no
    sound. Those all run once, on the real clip, exactly as before.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._key = ""
        self._at = 0.0
        self._worker: Optional[_EarlyStt] = None

    @staticmethod
    def key(raw: bytes, mic: str) -> str:
        import hashlib                                           # noqa: PLC0415
        return f"{mic}:{hashlib.sha256(raw or b'').hexdigest()}"

    def _drop(self, worker) -> None:
        # Off the request's own thread: `discard()` waits for the worker, and
        # a request must never wait on words it will not use.
        if worker is None:
            return
        threading.Thread(target=worker.discard, name="jarvis-draft-drop",
                         daemon=True).start()

    def put(self, raw: bytes, mic: str, samples, sample_rate: int) -> None:
        worker = _EarlyStt(samples, sample_rate)
        with self._lock:
            old, self._worker = self._worker, worker
            self._key, self._at = self.key(raw, mic), time.monotonic()
        self._drop(old)

    def take(self, raw: bytes, mic: str) -> Optional[_EarlyStt]:
        """The draft's worker when `raw` is the very clip the draft was made
        from, else None - and the slot is emptied either way, so a draft is
        used at most once and never kept past the next clip."""
        with self._lock:
            worker, key, at = self._worker, self._key, self._at
            self._worker, self._key, self._at = None, "", 0.0
        if worker is None:
            return None
        if key == self.key(raw, mic) and time.monotonic() - at <= DRAFT_KEEP_S:
            return worker
        self._drop(worker)
        return None

    def clear(self) -> None:
        with self._lock:
            worker, self._worker, self._key, self._at = self._worker, None, "", 0.0
        self._drop(worker)

    def held(self) -> bool:
        """For the tests: is a draft waiting?"""
        with self._lock:
            return self._worker is not None


_DRAFTS = _Draft()


def _hear_draft(raw: bytes, mic: str) -> "Heard":
    """POST /api/voice/utterance?source=live_draft: make the words of the clip
    so far and keep them, answering with NO words at all. See `_Draft`."""
    src = SOURCE_LIVE_DRAFT
    try:
        on = jarvis_live is not None and jarvis_live.early_start_on()
    except Exception:
        on = False
    if not on:
        return Heard(False, source=src, available=False, reason=DRAFT_OFF)
    refused, check_only = _live_refusal(mic, src)
    if refused is not None:
        return refused
    if check_only:
        # A voice pause: the next clip is a real voice check, and nothing is
        # turned into words before it passes.
        return Heard(False, source=src, reason=DRAFT_NOT_NOW)
    if _stt_engine() is None:
        return Heard(False, source=src, available=False,
                     reason="no speech-to-text model is installed here yet")
    parsed = _read_wav(raw)
    if parsed is None:
        return Heard(False, source=src, available=False,
                     reason="could not read that as a 16-bit PCM WAV clip")
    samples, sample_rate = parsed
    span = _speech_span(samples, sample_rate)
    if span is None:
        return Heard(False, source=src, reason=DRAFT_NO_SPEECH)
    if span != "skip":
        samples = samples[span[0]:span[1]]
    try:
        _DRAFTS.put(raw, mic, samples, sample_rate)
    except Exception:
        return Heard(False, source=src, available=False,
                     reason="the words could not be started early")
    return Heard(False, source=src, reason=DRAFT_KEPT)


# --------------------------------------------------------------------------
#   The early window: the owner check, started while speech is still arriving
#   (2026-10-21, the genuinely new half of the audit's V1-Path A)
# --------------------------------------------------------------------------

#: How much of the owner's voice the early check gets. The audit's argument
#: (and the reason a speaker model works at all): one clean second of speech
#: carries nearly all of the speaker information a full clip does, and the
#: check costs a fraction of what it costs on eight seconds. 0 disables the
#: path completely - everything then behaves exactly as it did before this
#: change, which is what `[voice] early_verify_window = 0` is for.
EARLY_VERIFY_SECONDS = 1.2
#: A score this far past the bar decides on the window alone. Inside the
#: band the FULL clip is checked at the end, exactly as before - the honest
#: extra cost of asking a shorter question.
EARLY_VERIFY_MARGIN = 0.06
#: Shorter than this is not a speaker check; the window is not tried at all.
EARLY_VERIFY_MIN_SECONDS = 0.6
#: What counts as voiced while the audio is streaming in (RMS of a 10 ms
#: frame). Deliberately low: the VAD has already said there is speech.
EARLY_VERIFY_RMS = 0.01


def _early_verify_window() -> float:
    """How many seconds of voice the early check gets, 0 when it is off."""
    try:
        got = float(_cfg("early_verify_window", EARLY_VERIFY_SECONDS))
    except (TypeError, ValueError):
        got = EARLY_VERIFY_SECONDS
    if not math.isfinite(got) or got <= 0:
        return 0.0
    return min(3.0, max(EARLY_VERIFY_MIN_SECONDS, got))


def _early_verify_margin() -> float:
    try:
        got = float(_cfg("early_verify_margin", EARLY_VERIFY_MARGIN))
    except (TypeError, ValueError):
        return EARLY_VERIFY_MARGIN
    if not math.isfinite(got):
        return EARLY_VERIFY_MARGIN
    return min(0.25, max(0.0, got))


def _rms(samples) -> float:
    if not len(samples):
        return 0.0
    total = 0.0
    for v in samples:
        f = float(v)
        total += f * f
    return math.sqrt(total / len(samples))


def _early_window(samples, sample_rate: int):
    """The first `window` seconds of VOICE in a clip, or None.

    For the single-shot path (`hear()` has the whole clip already): skip any
    leading quiet frames, then take the window. The clip `hear()` sees has
    already been trimmed to the VAD's speech span, so this is usually a very
    short skip; it exists so the check is on voice and not on the pad.
    """
    window = _early_verify_window()
    rate = float(sample_rate or 16000)
    need = int(EARLY_VERIFY_MIN_SECONDS * rate)
    if window <= 0 or len(samples) < need:
        return None
    hop = max(1, int(0.01 * rate))
    start = 0
    for i in range(0, len(samples), hop):
        if _rms(samples[i:i + hop]) >= EARLY_VERIFY_RMS:
            start = i
            break
    else:
        return None
    out = samples[start:start + int(window * rate)]
    return out if len(out) >= need else None


def _owner_check(samples, sample_rate: int, mic: str = ""):
    """The existing owner check on whatever audio it is given: (verdict, model).

    The single place the call is written, so the windowed check, the full
    check and the streaming check cannot drift apart. `jarvis_voice.verify`
    may be older than this file (see `_takes_rate`), hence the two conditionals.
    """
    try:
        emb = jarvis_voice.EcapaEmbedder()
    except Exception:
        emb = jarvis_voice.Embedder()
    kw = {}
    if _takes_rate(jarvis_voice.verify):
        kw["sample_rate"] = sample_rate
    if mic and _takes(jarvis_voice.verify, "mic"):
        kw["mic"] = mic
    return jarvis_voice.verify(samples, emb, **kw), emb


def _early_decides(verdict) -> str:
    """"owner" / "other" when a window's score decides on its own, else "".

    DECIDES ONLY OUTSIDE THE BAND: a score at least `margin` past the bar one
    way, or at least `margin` below it the other. Inside it the answer could
    go either way on a full clip, so the full clip is checked at the end,
    exactly as before. Not the owner's voice is decided too: a window that is
    clearly someone else's does not get a second chance at the end, which is
    the same answer the full check gives and keeps the refusal honest.
    """
    if verdict is None:
        return ""
    margin = _early_verify_margin()
    try:
        score = float(getattr(verdict, "score", 0.0) or 0.0)
        threshold = float(getattr(verdict, "threshold", 0.0) or 0.0)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(score) or not math.isfinite(threshold) or threshold <= 0:
        return ""
    if bool(getattr(verdict, "is_owner", False)) and score >= threshold + margin:
        return "owner"
    if not bool(getattr(verdict, "is_owner", False)) and score <= threshold - margin:
        return "other"
    return ""


class _EarlyVerify:
    """The owner check, started on the first window while audio keeps coming.

    `hear()` cannot use this one (its clip is already complete when it is
    called) - it uses `_decide_owner` below on the clip's first window. A
    STREAMING caller (the shape `StreamingAsr` documents) feeds chunks and
    starts this as soon as there is a window of voice, so the answer is
    already there when the owner stops speaking.

    The verify-first rule is untouched: this only makes a verdict; no words
    exist here, nothing is transcribed, and a caller must still run the
    transcription only for the audio it is allowed to use.

    ONE INSTANCE IS ONE RECORDING (Gemini's ruling 10.4, 2026-10-21): the
    window's samples and its verdict live only in this call's `_EarlyVerify`.
    They are copied in, dropped after the answer (or in `discard()`), and no
    module-level or class-level attribute ever holds them - so a second
    `hear()` call, or one whose recording is abandoned while its worker runs,
    cannot inherit the first recording's early verdict. Nothing here is cached
    between calls.
    """

    def __init__(self, samples, sample_rate: int, mic: str = ""):
        self._samples = samples
        self._rate = int(sample_rate or 16000)
        self._mic = mic
        self.verdict = None
        self.embedder = None
        self.ms = 0.0
        self._error = None
        self._thread = threading.Thread(target=self._work,
                                        name="jarvis-verify-beside-check",
                                        daemon=False)
        self._thread.start()

    def _work(self) -> None:
        t0 = time.monotonic()
        try:
            self.verdict, self.embedder = _owner_check(self._samples, self._rate,
                                                       self._mic)
        except BaseException as exc:      # noqa: BLE001 - join() re-raises it
            self._error = exc
        finally:
            self.ms = round((time.monotonic() - t0) * 1000.0, 1)
            # The window's audio goes as soon as the answer exists.
            self._samples = None

    def join(self):
        """Wait for the window's verdict: (verdict, model), or raise."""
        self._thread.join()
        if self._error is not None:
            raise self._error
        return self.verdict, self.embedder

    def discard(self) -> None:
        """Not used: wait (no thread outlives the call), then drop it."""
        self._thread.join()
        self.verdict = None
        self.embedder = None
        self._error = None


def _decide_owner(samples, sample_rate: int, mic: str, full_check):
    """(verdict, model, used_early, ms) - window first, full clip when borderline.

    `full_check()` is `hear()`'s own closure, so the fallback is byte-for-byte
    the call that was there before. A worker that fails is not a refusal: the
    full clip is checked, exactly as today. A clear window answer is used;
    anything inside the band costs the full check (said plainly in `hear()`'s
    docstring: the window is a saving, not a different standard).

    OWNERSHIP: the window and its verdict exist only inside this function's
    own `_EarlyVerify` (created a few lines below, joined or discarded before
    returning). There is no module or class cache for either, so one
    recording's early answer can never be read by the next `hear()` call - the
    next call builds a new worker over new audio (ruling 10.4, tested in
    `backend/test_voice_parallel.py`).
    """
    window = _early_window(samples, sample_rate)
    early = None
    if window is not None:
        try:
            early = _EarlyVerify(window, sample_rate, mic)
        except Exception:
            early = None
    if early is not None:
        try:
            verdict, embedder = early.join()
            early_ms = early.ms
        except Exception:
            early.discard()
            verdict, embedder, early_ms = None, None, 0.0
        if verdict is not None and _early_decides(verdict):
            return verdict, embedder, True, early_ms
        early.discard()
    t = time.monotonic()
    verdict, embedder = full_check()
    return verdict, embedder, False, (time.monotonic() - t) * 1000.0


class StreamingVerify:
    """The early window for a caller that gets audio in chunks.

    The shape `StreamingAsr` documents and the desktop listener already has
    internally: 16-bit PCM chunks arrive while the owner speaks. Feed them;
    once `window` seconds of voice have arrived the EXISTING owner check is
    started on that window on the beside-check worker. At end of speech
    `verdict()` answers at once when the window was decisive, and checks the
    full clip exactly as today when it was not (`_early_decides`).

    It produces NO words and keeps no audio after `verdict()`: it is the
    check half of a streaming `hear()`, and the transcription must still be
    run only for audio the rule allows and thrown away when the answer is no.

    ONE UTTERANCE AT A TIME (ruling 10.4, 2026-10-21). Each recording gets its
    own token: the early worker is started from a COPY of that utterance's
    first window and is bound to the token in force when it started; a
    verdict is only consumed while that same token is still the current one.
    `verdict()` clears everything in a `finally:` - worker joined/discarded,
    the voice buffer emptied, `started` false, token gone - so a caller may
    reuse one instance for the next sentence (and gets a fresh check), and an
    ABORTED recording (`abort()`, or simply never calling `verdict()`) cannot
    leave a verdict or audio behind for the next one. The class holds nothing
    at module level.
    """

    def __init__(self, sample_rate: int = 16000, mic: str = "", window=None):
        self.sample_rate = int(sample_rate or 16000)
        self.mic = str(mic or "")
        self.window = (_early_verify_window() if window is None else float(window))
        self._voiced = []
        self._early = None
        self._token = None          # the recording this instance is on now
        self._early_token = None    # the recording its worker was started for
        self.started = False
        self.last = {"verdict": None, "early": False, "ms": 0.0}

    def reset(self) -> None:
        """Drop this recording: join/forget its worker, empty the buffer.

        Called in `verdict()`'s `finally:` and by `abort()`. Safe to call at
        any point; the instance is immediately usable for the next recording.
        """
        early, self._early = self._early, None
        if early is not None:
            early.discard()
        self._voiced = []
        self._token = None
        self._early_token = None
        self.started = False
        self.last = {"verdict": None, "early": False, "ms": 0.0}

    def abort(self) -> None:
        """The recording was abandoned (stop, hang-up): leave nothing behind."""
        self.reset()

    @property
    def voiced_seconds(self) -> float:
        return len(self._voiced) / float(self.sample_rate)

    def feed(self, pcm: bytes, *, silence_s: float = 0.0) -> dict:
        """Append one 16 kHz mono int16 chunk; start the check on the window."""
        import array
        raw = bytes(pcm or b"")
        if len(raw) % 2:
            raw = raw[:-1]
        a = array.array("h")
        if raw:
            a.frombytes(raw)
        x = [v / 32768.0 for v in a]
        if x and _rms(x) >= EARLY_VERIFY_RMS:
            if self._token is None:
                # A new recording starts here: its check (when it starts) is
                # bound to THIS token, and nothing from an earlier sentence is
                # in the buffer (a finished or aborted one was cleared).
                self._token = object()
            self._voiced.extend(x)
            need = int(self.window * self.sample_rate)
            if not self.started and self.window > 0 and need and len(self._voiced) >= need:
                token = self._token
                try:
                    self._early = _EarlyVerify(self._voiced[:need], self.sample_rate,
                                               self.mic)
                    self.started = True
                except Exception:
                    self._early = None
                else:
                    self._early_token = token
        return {"seconds": round(self.voiced_seconds, 2),
                "started": self.started, "verifying": self._early is not None}

    def verdict(self, samples=None, sample_rate: int = None, full_check=None):
        """At end of speech: (verdict, model, used_early, ms). No words.

        Everything this recording put in the instance is gone when this
        returns (or raises): the worker is joined/discarded and the buffer and
        token are cleared in a `finally:`. A second call without feeding again
        therefore cannot answer from the first sentence.
        """
        if full_check is None:
            def full_check(s, r):
                return _owner_check(s, r, self.mic)
        token = self._token
        try:
            if self._early is not None:
                # Only an answer from THIS recording's worker is ever consumed.
                if getattr(self, "_early_token", None) is token:
                    try:
                        v, emb = self._early.join()
                        early_ms = self._early.ms
                    except Exception:
                        v, emb, early_ms = None, None, 0.0
                    if v is not None and _early_decides(v):
                        self.last = {"verdict": v, "early": True, "ms": early_ms}
                        return v, emb, True, early_ms
                self._early.discard()
            t = time.monotonic()
            audio = samples if samples is not None else list(self._voiced)
            rate = int(sample_rate or self.sample_rate)
            v, emb = full_check(audio, rate)
            ms = (time.monotonic() - t) * 1000.0
            self.last = {"verdict": v, "early": False, "ms": round(ms, 1)}
            return v, emb, False, ms
        finally:
            # Ruling 10.4: no audio, no verdict and no worker outlives the
            # recording, however the call above ended.
            self.reset()


#: The share of the wake bar a PHONE's clip must reach on the PC's second
#: look (field test 2026-12-18, finding 3). The phone's own spotter already
#: passed the full bar on the room's sound; the PC then scores a VAD-trimmed
#: copy with digital silence around it, whose 80 ms steps line up differently,
#: so a real "Hey Atlas" that scored 0.52 on the phone could score 0.45 here and
#: be refused as "your PC didn't hear it in the recording" (4 of 6 phone wakes
#: in that test). The owner check and the transcript check still follow, and
#: the owner's own wake verifier, where there is one, still decides alone.
PHONE_WAKE_RECHECK_SHARE = 0.8


def _phone_already_heard(spot, mic: str) -> bool:
    """A phone's clip the PC scored just under its bar: taken as heard when it
    reaches PHONE_WAKE_RECHECK_SHARE of the bar and no verifier decided.
    Never for the PC's own microphone or a clip naming no device."""
    if mic != "phone" or getattr(spot, "verified", False):
        return False
    thr = float(getattr(spot, "threshold", 0.0) or 0.0)
    score = float(getattr(spot, "score", 0.0) or 0.0)
    return thr > 0.0 and score >= PHONE_WAKE_RECHECK_SHARE * thr


def hear(raw: bytes, source: str = "push_to_talk", mic: str = "",
         waited_ms=None) -> Heard:
    """One complete WAV utterance in. Never USES a transcript before the
    speaker is checked - see the module docstring for the whole order and
    why it is load-bearing, not a style choice. Since 2026-10-20 the words
    may be MADE beside the check (Opt 3.1) and are discarded unless it
    passes; nothing on the way out ever carries them (`_EarlyStt`).

    `mic`: "phone" or "desktop" (anything else counts as none named) - the
    clip is checked against that microphone's own voice print, and its own
    "hey Jarvis" verifier, falling back as jarvis_voice.lookup_order says.

    `source="barge_in"` (since 2026-09-24): Jarvis is talking and the app
    heard speech. Answered by barge_in() - stop or not - and NEVER
    transcribed; voice-flow.patch sends those clips there without coming
    here, and this is the same answer for a route that does not.

    `waited_ms`: how long the app waited for the owner to finish before
    sending (its Smart Turn wait), for the delay's numbers only."""
    mic = str(mic or "").strip().lower()
    if mic not in ("phone", "desktop"):
        mic = ""
    phone_locked = None
    if source in (SOURCE_WAKE_UNLOCKED, SOURCE_WAKE_LOCKED):
        if mic == "phone":
            phone_locked = source == SOURCE_WAKE_LOCKED
        source = SOURCE_WAKE_WORD
    # Unlocked phone, and the owner's own setting says not to check there
    # (jarvis_live.voice_check_needed, the one rule).
    unchecked = phone_locked is False and _wake_unchecked(mic)
    # The phone's own mic press, and only that, skips the owner check below
    # (the owner's request of 2026-11-02; the whole rule and its cost are in
    # the module docstring and in `_QuickMessage`).
    quick = _is_quick_message(source, mic)
    if source == SOURCE_LIVE_DRAFT:
        # Start working early (2026-12-14): words made and KEPT, never
        # returned, and nothing else run. See `_Draft`.
        return _hear_draft(raw, mic)
    if source == SOURCE_BARGE_IN:
        b = barge_in(raw, mic=mic)
        return Heard(False, source=source, available=bool(b.get("available")),
                     stop=bool(b.get("stop")), reason=str(b.get("reason") or ""),
                     seconds=float(b.get("seconds") or 0.0))
    live = source == SOURCE_LIVE
    check_only = False
    if live:
        # Jarvis Live: only while THIS microphone's session is on and not
        # paused. Otherwise nothing below runs - no speech found, no voice
        # check, no words. During a voice pause the clip is CHECKED (not
        # transcribed) so the owner's own voice carries Live on.
        refused, check_only = _live_refusal(mic, source)
        if refused is not None:
            return refused
    talk_type = source in _TALK_TYPE_SOURCES or source == SOURCE_DICTATE
    if source in _TALK_TYPE_SOURCES and not _talk_type_on():
        # Before the WAV is even read: with the owner's switch off, a
        # talk-to-type clip is not checked, not transcribed, not kept.
        return Heard(False, source=source, available=False, reason=TALK_TYPE_OFF_REASON)
    t_in = time.monotonic()
    steps = {}
    cold = _stt_cache is _UNSET
    parsed = _read_wav(raw)
    if parsed is None:
        return Heard(False, source=source, available=False,
                      reason="could not read that as a 16-bit PCM WAV clip")
    samples, sample_rate = parsed
    # Pillar 28: remember this attempt's peak RMS and input device, never its
    # audio, so PC help can spot a microphone gone digitally deaf (three
    # 0.0-RMS attempts in a row; after sleep is the usual cause).
    _note_voice_attempt(samples, mic)
    seconds = round(len(samples) / float(sample_rate or 16000), 2)
    wake = source == SOURCE_WAKE_WORD


    # 2. Is there any speech at all? Silero VAD, when installed. A cough, a
    #    door, the fan: refused here, before anything else looks at it.
    t = time.monotonic()
    span = _speech_span(samples, sample_rate)
    steps["vad"] = (time.monotonic() - t) * 1000.0
    if span is None:
        # A clip whose first 400 ms are EXACT digital zeros came from a deaf
        # microphone, not a quiet room: say that, instead of the misleading
        # "no speech in that recording" - and PC help's digital_zero_mic
        # section (Pillar 28) keeps counting the attempt either way. The
        # desktop retries the device once at the START of a recording
        # (voice.rs); this catches a device that went deaf mid-session, and any
        # client whose capture does not probe.
        silent_mic = digital_zero_prefix(samples, sample_rate)
        return Heard(False, source=source, seconds=seconds,
                     reason=MIC_SILENT_WORDS if silent_mic
                     else "no speech in that recording",
                     silent=silent_mic)
    if span != "skip":
        samples = samples[span[0]:span[1]]
    # How much was said: the VAD's span, or (no VAD installed) the whole
    # clip, which the client already cut at a pause.
    spoken = len(samples) / float(sample_rate or 16000)
    live_trust = ""
    need = _min_command_seconds()
    # Only once there is a print to check against: with none, the owner
    # needs "train your voice first", not "say a little more". Not for the
    # phone's mic press: nothing is checked there, so a short message is
    # taken (the owner's request of 2026-11-02 - a "short verbal message"
    # was being refused as too short to check).
    short = need > 0 and spoken < need and _has_print(mic) and not quick
    short = short and not unchecked

    # 3. The wake word. Switched on? Then: is "hey Jarvis" in it?
    via_window = False
    via_question = False
    spot = None
    t = time.monotonic()
    if wake:
        if not _wake_enabled():
            # available=False: not "this clip was not for Jarvis" but "this
            # PC takes no wake-word clips" - both clients stop listening on it.
            return Heard(False, source=source, available=False, seconds=seconds,
                         reason="the wake word is switched off on the PC")
        if spoken <= STOP_MAX_SECONDS and jarvis_wakeword is not None \
                and hasattr(jarvis_wakeword, "spot_stop"):
            stop = jarvis_wakeword.spot_stop(samples, sample_rate)
            if stop.ran and stop.heard:
                echo = _jarvis_said_stop(mic)
                if echo is not None:
                    # Jarvis's own voice said "stop" a moment ago; this may be
                    # that, heard through the speakers. Not acted on.
                    ago, said = echo
                    left = max(1, int(round(STOP_ECHO_SECONDS - ago)))
                    return Heard(False, source=source, seconds=seconds, stop_ignored=True,
                                 reason=(f"that sounded like \"stop\", but Jarvis said the "
                                         f"word \"stop\" itself {int(ago)} seconds ago "
                                         f"(\"{said[:80]}\"), and its own voice may have "
                                         f"reached the microphone, so it was ignored. Say "
                                         f"it again in {left} seconds, or press stop"))
                return Heard(False, source=source, seconds=seconds, stop=True,
                             reason="stop", **_stop_work(mic))
        if _take_awake(mic, spoke_for=seconds):
            via_window = True
        elif _question_open(mic):
            # Jarvis's last sentence asked something (see _note_said): no
            # phrase needed. Used up only by a clip that passes the owner
            # check (below), never by Jarvis's own voice or the TV.
            via_window = via_question = True
        else:
            if jarvis_wakeword is None:
                return Heard(False, source=source, available=False, seconds=seconds,
                             reason="jarvis_wakeword.py is not in the backend folder")
            if mic and _takes(jarvis_wakeword.spot, "mic"):
                spot = jarvis_wakeword.spot(samples, sample_rate, mic=mic)
            else:
                spot = jarvis_wakeword.spot(samples, sample_rate)
            if not spot.ran:
                return Heard(False, source=source, available=False, seconds=seconds,
                             reason=(f"the PC cannot listen for \"{_wake_words()}\": "
                                     + spot.why))
            if not spot.heard and not _phone_already_heard(spot, mic):
                # Not for Jarvis. Not checked, not transcribed, not kept.
                return Heard(False, source=source, seconds=seconds,
                             wake_score=spot.score,
                             reason=f"no \"{_wake_words()}\" in that recording")
            # 3a (2026-09-28, "Better voice"). With the owner's "both
            # detectors" setting, the second, differently-built detector
            # must have heard it too, within a second of the first. It can
            # only say no - never make a wake out of nothing - and it runs
            # before the voice check and before any words exist, like the
            # first. Not installed: the first decides alone, as before, and
            # status() says so (the setting could not be chosen then).
            confirm = _wake_confirm(samples, sample_rate, spot.at)
            if confirm == "disagreed":
                return Heard(False, source=source, seconds=seconds,
                             wake_score=spot.score,
                             reason=("the second \"hey Jarvis\" detector did not hear it, "
                                     f"so it was not taken as \"{_wake_words()}\""))
        steps["wake"] = (time.monotonic() - t) * 1000.0

    # Jarvis Live: "stop" in a short clip silences Jarvis, exactly as it
    # does for a "hey Jarvis" clip - no voice check needed to stop speech,
    # never transcribed, nothing else done.
    if live and spoken <= STOP_MAX_SECONDS and jarvis_wakeword is not None \
            and hasattr(jarvis_wakeword, "spot_stop"):
        stop = jarvis_wakeword.spot_stop(samples, sample_rate)
        if stop.ran and stop.heard and _jarvis_said_stop(mic) is None:
            return Heard(False, source=source, seconds=seconds, stop=True, reason="stop",
                         **_stop_work(mic), **_live_fields(mic))

    # F3: an automatic clip heard while Jarvis's own sound (or its tail) can
    # still reach the microphone is not checked, not transcribed and not
    # acted on. The stop checks above are before this line ON PURPOSE: a
    # spoken "stop" (or the 2 s barge-in detector's source=barge_in answer)
    # still stops Jarvis during playback.
    if is_speaking(mic):
        if live:
            return Heard(False, source=source, seconds=seconds,
                         reason=ECHO_REFUSAL, **_live_fields(mic))
        return Heard(False, source=source, seconds=seconds, reason=ECHO_REFUSAL)

    # Session verification (the owner's request of 2026-11-01): ONE successful
    # strict check verifies the whole Jarvis Live session. Before it, the first
    # clip must be a full sentence (>= 2.0 s) and is checked; after it, nothing
    # in the session asks the owner to verify again - a 1.5 s+ clip runs on the
    # session's own trust. A >= 2.0 s clip still gets the silent spot check
    # below (that is what refuses another voice, and what a private answer
    # needs before it may be read aloud). A session whose verification was
    # voided - a failed check, or a re-enrolled print - asks once more, exactly
    # like a new session.
    live_trust = ""
    live_trust_words = ""
    live_trust_info: dict = {}
    if live:
        try:
            _d = jarvis_live.ENGINE.trust_decision(mic, spoken)
        except Exception:
            _d = {"action": "refuse_stale", "words": jarvis_live.SAY_RECHECK}
        live_trust_info = _d if isinstance(_d, dict) else {}
        live_trust = str(_d.get("action") or "")
        live_trust_words = str(_d.get("words") or "")
        if check_only:
            # A voice pause is re-entered by the owner's voice: always a real
            # check, never session trust (the wake/tap paths stay strict too).
            live_trust = "check"
        if live_trust in ("refuse_first", "refuse_stale"):
            words = live_trust_words or jarvis_live.SAY_RECHECK
            return Heard(False, source=source, seconds=seconds, too_short=True,
                         min_seconds=jarvis_live.TRUST_FIRST_S, reason=words,
                         live_say=words, **_live_fields(mic))

    if live_trust == "trusted":
        # THE RADIO/TV IMPOSTOR GUARD (the owner's report of 2026-11-05; the
        # regression of #1104 / DEF-028). The session's latch covers this clip
        # - and until now that meant NO speaker model at all, which is how a
        # radio, a television or a call in the room came to be transcribed and
        # answered as the owner. The cheap half of the owner check is not a
        # privilege the latch may skip: a clip with RADIO_GUARD_S of speech or
        # more is put to the CAM++ embedding and compared with the enrolled
        # print (~15 ms, one `_owner_cosine`), and a clip that is not the
        # owner is DROPPED IN SILENCE - not transcribed, not sent to the
        # model, and nothing said about it. An honest answer to a background
        # voice is no answer.
        #
        # ONLY THIS ACTION NEEDS IT. A 1.2-1.5 s clip already runs the full
        # short-clip check at step 3b below (`check_owner`), and a >= 2.0 s
        # clip already gets the strict spot check (`trust_decision` answers
        # "check"). This closes the 1.5-2.0 s band: the one place a latched
        # clip reached the microphone's words with nothing measured at all.
        # A short confirmation ("yes", "do it") is under the guard's floor
        # and passes exactly as before - the owner is never asked to repeat
        # himself to answer a card.
        try:
            _g = jarvis_live.ENGINE.radio_guard(
                mic, spoken, had_wake=bool(wake or via_window))
        except Exception:
            _g = {"needed": False}
        if isinstance(_g, dict) and _g.get("needed"):
            _cos = _owner_cosine(samples, sample_rate, mic)
            if _cos is not None and _cos < float(_g.get("min_cosine") or 0.0):
                return Heard(False, source=source, seconds=seconds,
                             ignored_unmatched_speaker=True,
                             reason=str(jarvis_live.IGNORED_BACKGROUND["reason"]),
                             **_live_fields(mic))
        # The session is verified: no "say a bit more" and no speaker model.
        short = False
    if jarvis_voice is None:
        return Heard(False, source=source, available=False, seconds=seconds,
                      reason="jarvis_voice is not importable; refusing "
                             "rather than skipping the owner check")

    def check_owner():
        # 4. The owner check.
        try:
            emb = jarvis_voice.EcapaEmbedder()
        except Exception:
            emb = jarvis_voice.Embedder()
        # The real sample rate goes with the clip. Both clients send 16 kHz
        # now, but an older desktop (before 2026-09-24) sent its
        # microphone's own rate, and the speaker model resamples when told.
        # Only to a jarvis_voice.py that takes it - an older copy on the PC
        # would raise TypeError here, and this call is not wrapped.
        kw = {}
        if _takes_rate(jarvis_voice.verify):
            kw["sample_rate"] = sample_rate
        if mic and _takes(jarvis_voice.verify, "mic"):
            kw["mic"] = mic
        return jarvis_voice.verify(samples, emb, **kw), emb

    # 3b. Long enough to be sure it is the owner? (2026-09-24.) A speaker
    #     model has little to go on in a second of speech, so a command
    #     that short is refused HERE - before the owner check, never
    #     transcribed - and the owner is asked to say a little more. The one
    #     exception is a "hey Jarvis" clip, which is the wake path, not a
    #     command: it may open the listening window (step 6), and nothing
    #     more - a command inside a clip that short is refused after all.
    if short and (not wake or via_window):
        _note_short(mic)
        extra = {}
        if live:
            # Jarvis Live (the voice play test, 2026-09-28): the clip is put
            # to the voice check ONLY - never to speech-to-text - to decide
            # whether it was probably the owner. The owner hears "say a bit
            # more" at most once a minute and sees "Didn't catch that" every
            # time; anyone else (the TV) makes Jarvis say nothing and counts
            # as another voice. The reason stays as the caption.
            extra = _live_fields(mic)
            try:
                v_short, _ = check_owner()
            except Exception:
                v_short = None
            if v_short is not None and v_short.is_owner and _really_checked(v_short):
                extra["live_short"] = "owner"
                try:
                    jarvis_live.ENGINE.carry_on_by_voice(mic)
                    if jarvis_live.ENGINE.short_line_due():
                        extra["live_say"] = jarvis_live.SAY_SHORT
                except Exception:
                    pass
            else:
                extra["live_short"] = "other"
                try:
                    jarvis_live.ENGINE.note_refused(
                        mic, near_miss=v_short is not None and _near_miss(v_short))
                except Exception:
                    pass
            extra.update({k: v for k, v in _live_fields(mic).items() if k != "live"})
        return Heard(False, source=source, seconds=seconds, too_short=True,
                     min_seconds=need, reason=_too_short_reason(spoken, need), **extra)

    # 4 + 5. The owner check and the words BESIDE it (2026-10-20, Opt 3.1),
    #        with the check itself started on the clip's FIRST window
    #        (2026-10-21, V1-Path A). Only when there is an engine to run:
    #        with none, `hear()` still answers its own "no speech-to-text
    #        installed" after the check and nothing is started. The check-only
    #        path of a Live voice pause is left exactly as it was (checked,
    #        and only a passing clip turned into words) - it exists to spend
    #        as little as possible on a clip that may not be the owner. If a
    #        thread cannot be started, the words are made after the check,
    #        exactly as before, and the full clip is checked exactly as before.
    #        For the phone's mic press there is no check to run beside; the
    #        worker still makes the words, and step 5 joins it as usual.
    early = None
    if not check_only and _stt_engine() is not None:
        # Start working early (2026-12-14): a Live clip that is the very clip
        # the app sent as a draft a moment ago takes the draft's words, which
        # are already made or nearly so. Used under exactly the rule Opt 3.1's
        # own words are: only if this clip passes below, else discarded. Any
        # other clip empties the slot, so a draft never outlives the turn.
        if live:
            try:
                early = _DRAFTS.take(raw, mic)
            except Exception:
                early = None
        if early is None:
            try:
                early = _EarlyStt(samples, sample_rate)
            except Exception:
                early = None

    if live_trust == "trusted":
        # The session's own verification covers this clip: no speaker model
        # runs, and the strictness the session's real check earned is carried
        # so `_really_checked` answers as it did for that check - which is what
        # lets an answer that uses what Jarvis remembers be READ ALOUD instead
        # of "it's on your screen" (the owner's report of 2026-11-01). It is
        # still not a new check: nothing private is read aloud on the say-so of
        # a setting alone, and the settings that gate it (`_private_aloud`,
        # `_memory_aloud`, `_sensitive_aloud`) are asked exactly as before.
        verdict = _SessionTrusted(
            strictness=str(live_trust_info.get("strictness") or ""))
        embedder = None
        steps["owner_check"] = 0.0
        steps["owner_check_early"] = 0.0
    elif unchecked:
        # "Hey Atlas" on an unlocked phone: no speaker model, and, like the
        # mic press, nothing that needs a real check is granted.
        verdict = _UnlockedPhone()
        embedder = None
    elif quick:
        # The phone's mic press: no speaker model is run, at all - the one
        # surface the owner asked for on 2026-11-02. `_QuickMessage` is
        # `is_owner` True so the words below are used, and answers "no real
        # check" to everything that would grant a privilege for one. No
        # `steps["owner_check"]`: the step did not run, and `note_heard` omits
        # a step that is not in `steps`, so the delay table's "checking it is
        # you" row counts only clips that were really checked.
        verdict = _QuickMessage()
        embedder = None
    else:
        try:
            verdict, embedder, used_early, check_ms = _decide_owner(
                samples, sample_rate, mic, check_owner)
        except Exception as exc:
            # The clip never became a word the request could use: drop what
            # the worker made (and wait for it) before answering as before.
            if early is not None:
                early.discard()
            if live:
                try:
                    jarvis_live.ENGINE.abort_trust("check_error")
                except Exception:
                    pass
                return Heard(False, source=source, seconds=seconds,
                             available=False,
                             reason=("the voice check could not run, so Live refused "
                                     "this clip and its trust is off (" + type(exc).__name__ + ")"),
                             live_say=jarvis_live.SAY_RECHECK, **_live_fields(mic))
            raise
        steps["owner_check"] = check_ms
        #: 1.0 = the first-window check answered; 0.0 = the full clip did.
        #: In the delay numbers only, so the table says which question ran.
        steps["owner_check_early"] = 1.0 if used_early else 0.0
    # What this clip is trusted as. A Live clip asks as "live" when the owner
    # pressed Start, or like "hey Jarvis" when Live was started by voice
    # (jarvis_live.trust_source - one switch there decides).
    trust_src = _live_trust_source(mic) if live else source
    trusted = _source_trusted(trust_src)
    common = dict(score=verdict.score, threshold=verdict.threshold,
                  source=source, mode=verdict.mode, seconds=seconds,
                  wake_score=spot.score if spot else 0.0,
                  voice_print=str(getattr(verdict, "voice_print", "") or ""),
                  strictness=str(getattr(verdict, "strictness", "") or ""),
                  # Only after a REAL check of the owner's voice: in broad
                  # mode verify() lets every voice in, and "voice check is
                  # enough" (the card the owner approved) says "whenever your
                  # voice passes the very strict check". Nothing private is
                  # read aloud to a voice nobody checked (voice audit,
                  # 2026-09-24).
                  #
                  # And only for a clip the owner's "hands-free" setting
                  # trusts: under "only trust the talk button", a clip that
                  # did not come from the talk button (hey Jarvis, or no
                  # source said) reads none of these aloud - a recording of
                  # the owner played near the microphone passes the voice
                  # check (the owner's decision, 2026-09-24).
                  private_aloud=(_private_aloud() and _really_checked(verdict, very=True)
                                 and trusted),
                  # An ordinary remembered fact is read aloud in a Live session
                  # the owner opened, even one whose trigger needed no voice
                  # check (`_SessionTrusted`, mode "session"). The owner's
                  # report of 2026-12-13: Live kept answering only "That answer
                  # used things I remember, so it's on your screen" - "it should
                  # just read it out loud unless I specify otherwise". The
                  # "keep them on screen" setting (`_memory_aloud`) and the
                  # hands-free trust still decide; a SENSITIVE fact (health,
                  # money, passwords) still needs a real check below.
                  memory_aloud=(_memory_aloud() and trusted
                                and (_really_checked(verdict)
                                     or _session_trusted(verdict))),
                  sensitive_aloud=(_sensitive_aloud() and _really_checked(verdict)
                                   and trusted),
                  # An answer about the screen is read aloud like a web
                  # search's - no voice check asked of it, as before - but
                  # under "only trust the talk button" a clip from anywhere
                  # else keeps it on screen unless the owner allowed it (the
                  # owner's decision, 2026-09-28).
                  screen_aloud=_screen_aloud(trust_src, trusted))

    if not verdict.is_owner:
        # Not the owner: the words made beside the check are thrown away
        # UNREAD - never returned, logged, stored, learned from or sent to a
        # model. `discard()` waits for the worker first, so no thread outlives
        # this request holding the clip's audio.
        if early is not None:
            early.discard()
        if live:
            # Not the owner's voice: counted (the sign says so after a few,
            # and Live pauses after many), its words dropped unread (made
            # beside the check, discarded above), and the quiet clock does
            # not move - the TV cannot keep Live open. A failed >= 2.0 s spot
            # check also ends session trust at once.
            if live_trust == "check":
                try:
                    jarvis_live.ENGINE.abort_trust("low_score")
                except Exception:
                    pass
            try:
                jarvis_live.ENGINE.note_refused(mic, near_miss=_near_miss(verdict))
            except Exception:
                pass
            return Heard(False, reason=verdict.reason, **common, **_live_fields(mic))
        return Heard(False, reason=verdict.reason, **common)
    if live and live_trust == "check":
        # A >= 2.0 s clip passed the full strict check: this IS the spot
        # check, and it verifies the whole session (the owner's request of
        # 2026-11-01). Its own strictness and the print that passed travel
        # with it, so the clips that follow on session trust carry what this
        # real check proved, and a re-enrolled print can void it.
        try:
            jarvis_live.ENGINE.note_verified(
                mic, strictness=str(getattr(verdict, "strictness", "") or ""),
                label=str(getattr(verdict, "voice_print", "") or ""))
        except Exception:
            pass
    if check_only:
        # A voice pause, and this was the owner: Live carries on without a
        # tap, and this sentence is taken like any other.
        try:
            jarvis_live.ENGINE.carry_on_by_voice(mic)
        except Exception:
            pass

    # A Live clip that was the owner's but could not become words keeps the
    # session's fields, so the app keeps listening and says so rather than
    # taking "not available" as Live being over (bug 2 of the review,
    # 2026-09-28).
    live_extra = _live_fields(mic) if live else {}
    if _stt_engine() is None:
        return Heard(True, available=False, wake_heard=wake,
                     reason="that was you, but no speech-to-text model is "
                            "installed here yet - see jarvis_speech.status()",
                     **common, **live_extra)

    # 5. The words. When an engine is installed they were already being made
    #    beside the owner check (Opt 3.1), so this join is usually a few
    #    milliseconds; without one the call is exactly what it always was.
    t = time.monotonic()
    try:
        text = early.join() if early is not None else _transcribe(samples, sample_rate)
    except Exception as exc:
        return Heard(True, available=False, wake_heard=wake,
                     reason=f"transcription failed ({type(exc).__name__})",
                     **common, **live_extra)
    # The number is the transcription's OWN length - the delay table must not
    # report the short join as if speech-to-text had become free.
    steps["stt"] = early.ms if early is not None else (time.monotonic() - t) * 1000.0
    engine = f"{STT_ENGINE}:{_stt_files()[0]}"
    if live and live_trust == "trusted":
        try:
            jarvis_live.ENGINE.note_trusted_short(mic)
        except Exception:
            pass

    def timed(words: str) -> None:
        # One row of numbers for the delay (jarvis_voice_flow): only for a
        # clip that became words, which is a turn the owner waits on.
        if words:
            _flow("note_heard", t_in, steps, source=source, mic=mic,
                  waited_ms=waited_ms, cold=cold)
            _note_for_history(words, verdict, embedder, trust_src)

    def other_device() -> Heard:
        # The same words, heard by the owner's other device and already
        # acted on there. Nothing from this copy is kept.
        return Heard(True, text="", engine=engine, wake_heard=False, other_device=True,
                     reason=OTHER_DEVICE_REASON, **common)

    if live:
        # Jarvis Live: the owner's words (step 4 passed). "Hey Jarvis" said
        # anyway is taken off. Live's own phrases are answered here, on the
        # device that heard them, and go no further; anything else is a
        # spoken question like any other.
        try:
            found, rest = jarvis_wakeword.split_wake(text)
        except Exception:
            found, rest = False, text
        if found and rest:
            text = rest
        said = _live_phrase(text)
        if said is not None and said[0] == "end":
            try:
                jarvis_live.ENGINE.stop("bye", device=mic)
            except Exception:
                pass
            return Heard(True, text="", engine=engine, live="ended", live_ended="bye",
                         live_say=jarvis_live.SAY_BYE, reason="Jarvis Live ended", **common)
        if said is not None and said[0] == "extend":
            try:
                out = jarvis_live.ENGINE.extend(said[1])
            except Exception:
                out = {"ok": False}
            fields = _live_fields(mic)
            if out.get("ok"):
                fields["live_say"] = jarvis_live.SAY_EXTENDED.format(n=out.get("minutes"))
            return Heard(True, text="", engine=engine, reason="more time", **common, **fields)
        if said is not None and said[0] == "hold":
            # "Hold on" (only when `[live] hold_words = "on"`): the quiet clock
            # waits; no model turn, nothing learned.
            try:
                out = jarvis_live.ENGINE.hold(said[1])
            except Exception:
                out = {"ok": False}
            fields = _live_fields(mic)
            if out.get("ok"):
                fields["live_say"] = jarvis_live.SAY_HOLD
            return Heard(True, text="", engine=engine, reason="holding", **common, **fields)
        if said is not None and said[0] == "start":
            # Already on: nothing to start, and not a question either.
            return Heard(True, text="", engine=engine, reason="Jarvis Live is already on",
                         **common, **_live_fields(mic))
        try:
            jarvis_live.ENGINE.note_owner(mic)
        except Exception:
            pass
        timed(text)
        errand = _live_errand(text)
        if errand:
            # "In the background, ..." (Live errands, 2026-12-19): the job,
            # without the phrase, for the app to start and keep listening.
            return Heard(True, text=errand, engine=engine, live_errand=True,
                         question_private=_question_private(errand), **common,
                         **_live_fields(mic))
        return Heard(True, text=text, engine=engine,
                     question_private=_question_private(text), **common, **_live_fields(mic))

    if talk_type:
        # Typed into another program, never a chat turn: not noted for chat
        # history, not a row in the delay table, nothing read aloud. The
        # words go back to the desktop app once, in this reply, and are not
        # kept here.
        quiet = {**common, "private_aloud": False, "memory_aloud": False,
                 "sensitive_aloud": False, "screen_aloud": False}
        cleaned = apply_dictation_words(clean_dictation(text))
        if source in (SOURCE_TALK_POLISHED, SOURCE_TALK_POLISHED_REDO):
            try:
                import jarvis_polish
                done = jarvis_polish.handle(cleaned, redo_ok=source == SOURCE_TALK_POLISHED_REDO)
            except Exception:
                # No jarvis_polish.py, or it failed: the plainly cleaned words,
                # which is what talk-to-type has always typed.
                done = None
            if done is not None:
                if not done.get("rewrite"):
                    done = {**done, "text": finish_dictation(done["text"])}
                return Heard(True, text=done["text"], engine=engine, reason=done["reason"],
                             polished=done["polished"], rewrite=done["rewrite"],
                             replaces_chars=done["replaces_chars"], **quiet)
        if source == SOURCE_DICTATE:
            typed, lead, words = _tap_to_fix(cleaned)
            return Heard(True, text=typed, engine=engine, lead=lead, words=words, **quiet)
        return Heard(True, text=finish_dictation(cleaned), engine=engine, **quiet)

    if not wake or via_window:
        if via_question:
            _close_question()
            # "Hey Jarvis, ..." said anyway: the words after it are the answer.
            try:
                found, rest = jarvis_wakeword.split_wake(text)
            except Exception:
                found, rest = False, text
            if found and rest:
                text = rest
        if wake and text.strip() and not _claim_wake(mic, t_in, spot.score if spot else 0.0):
            return other_device()
        # "Let's talk" starts Live only from a clip that was really checked.
        # The phone's mic press is not (2026-11-02), so on that one surface the
        # words are an ordinary message: opening Live still needs a passed
        # check (there or "Hey Jarvis"), or the app's own Start control - the
        # owner's 2026-09-28 rule "NO LIVE WITHOUT A REAL VOICE CHECK" is not
        # loosened by a route that skips the check.
        said = None if quick else _live_phrase(text)
        started = (_live_start(mic, locked=phone_locked)
               if said is not None and said[0] == "start" else None)
        if started is not None:
            # "Let's talk" - with the talk button, or in the window after a
            # bare "Hey Jarvis." - starts Live on this device. No card: the
            # owner's own act, and the owner check just passed (which is what
            # verifies the session - see _live_started).
            return _live_started(started, engine, wake, common, mic=mic,
                                 verdict=verdict)
        if wake and text.strip():
            offer = _offer_move(mic, engine, common)
            if offer is not None:
                return offer
        timed(text)
        return Heard(True, text=text, engine=engine, wake_heard=wake,
                     question_private=_question_private(text), **common)

    # 6. Wake word: the transcript must start with it. The words are the
    #    owner's own (step 4 passed); a clip that was not addressed to
    #    Jarvis is dropped, not answered.
    found, rest = jarvis_wakeword.split_wake(text)
    if not found:
        return Heard(True, text="", engine=engine,
                     reason=(f"that did not start with "
                             f"\"{jarvis_wakeword.phrase_title().lower()}\", so it was ignored"),
                     **common)
    if not rest:
        # "Hey Jarvis." on its own, heard by two devices: only the first
        # opens a window (its own), so the owner's next sentence is taken by
        # that device alone.
        if not _claim_wake(mic, t_in, spot.score if spot else 0.0):
            return other_device()
        offer = _offer_move(mic, engine, common)
        if offer is not None:
            return offer
        # A plain "Hey Atlas" starts Atlas Live (the owner's choice of
        # 2026-12-13; `[live] wake_alone_starts`, on by default). Only from a
        # clip long enough for a full owner check - the bar "let's talk" has:
        # a short one was let through as the wake path only (step 3b), so it
        # still just opens the window. Refused (Live already on elsewhere, the
        # hands-free Live setting, standby) or no device named: the window,
        # as before, so a quick question still works.
        # On a locked phone a plain "Hey Atlas" only listens: Live takes
        # "Hey Atlas, let's talk" there (the owner, 2026-12-23).
        if not short and phone_locked is not True and _wake_alone_starts():
            started = _live_start(mic, locked=phone_locked)
            if started is not None and started.get("ok"):
                return _live_started(started, engine, True, common, mic=mic,
                                     verdict=verdict)
        secs = _open_awake(mic)
        return Heard(True, text="", engine=engine, wake_heard=True, awake=True,
                     awake_seconds=secs, reason="listening", **common)
    if short:
        # "Hey Jarvis" was allowed through as the wake path only (step 3b);
        # a command in a clip this short is not taken.
        _note_short(mic)
        return Heard(True, text="", engine=engine, wake_heard=True, too_short=True,
                     min_seconds=need, reason=_too_short_reason(spoken, need), **common)
    if not _claim_wake(mic, t_in, spot.score if spot else 0.0):
        return other_device()
    said = _live_phrase(rest)
    started = (_live_start(mic, locked=phone_locked)
               if said is not None and said[0] == "start" else None)
    if started is not None:
        # "Hey Jarvis, let's talk": Jarvis Live starts on the device that
        # heard it (docs/LIVE-DESIGN.md section 2). No card - and this
        # check is the session's verification (see _live_started).
        return _live_started(started, engine, True, common, mic=mic,
                             verdict=verdict)
    offer = _offer_move(mic, engine, common)
    if offer is not None:
        return offer
    timed(rest)
    return Heard(True, text=rest, engine=engine, wake_heard=True,
                 question_private=_question_private(rest), **common)


def say(text: str, mic: str = "") -> Optional[bytes]:
    """Text in, one WAV out - or None, meaning "no engine", which the route
    turns into a 503 the client may answer with its own on-device voice.

    Empty text also returns None. It is a client bug rather than a real
    request to speak nothing, and folding it into the same "nothing to send
    back" answer the route already has is simpler than inventing a third
    outcome for a case that should not occur in practice.
    """
    text = (text or "").strip()
    if not text:
        return None
    # Remembered (in memory, for STOP_ECHO_SECONDS) only so Jarvis saying
    # "stop" itself is not taken for the owner's stop word. `mic`: which app
    # plays it ("phone" / "desktop"), when the route says; "" counts for both.
    _remember_said(text, mic)
    t0 = time.monotonic()
    # Anything said closes the window after a question until this sentence's
    # sound is known (a sentence without sound leaves it closed).
    _close_question()
    # The delay (jarvis_voice_flow): the first sentence of a spoken turn's
    # answer marks when its first sound was ready. Numbers only.
    mark = _flow("say_started")
    mouth: list = []
    # A crisis answer is said in the plain built-in voice, not an animal's
    # (plain_voice_now; the owner's decision of 2026-09-28). The mouth track
    # is made the same either way.
    samples, rate, engine, voice, fallback, note, failed = _synthesise(
        text, mouth=mouth, plain=plain_voice_now(text))
    if samples is None:
        _note_timing("none", voice, text, t0, 0.0, fallback, note, failed=failed)
        return None
    _note_timing(engine, voice, text, t0, len(samples) / float(rate), fallback, note)
    # F3: this sentence's sound starts in the app shortly after the route
    # hands it back, so the automatic hear() path stays closed for its own
    # length plus the 250 ms acoustic tail. Not for the stop detector: that is
    # decided before this gate (see hear()).
    _mark_speaking(mic, len(samples) / float(rate or 16000))
    # Jarvis asked something aloud: the next wake-word clip needs no phrase.
    _note_said(text, len(samples) / float(rate or 16000), mic)
    # Jarvis Live's quiet clock starts again from Jarvis speaking - but not
    # from "Say a bit more": asking for more words is no conversation.
    if jarvis_live is not None:
        try:
            jarvis_live.ENGINE.note_spoke(mic, text)
        except Exception:
            pass
    wav = _write_wav(samples, rate)
    if mouth and mouth[0]:
        # The mouth shapes from Kokoro's own timing, as a "jmth" block after
        # the sound (jarvis_mouth.py; docs/JARVIS-API.md). None: no block.
        wav = _mouth("add_chunk", wav, mouth[0]) or wav
    if mark is not None:
        try:
            mark.audio_ready((time.monotonic() - t0) * 1000.0)
        except Exception:
            pass
    return wav


def say_mine(text: str, mic: str = "", voices_module=None) -> Optional[bytes]:
    """One of the owner's OWN messages, read aloud in the voice for their
    messages (jarvis_voices.mine_voice; "Same as Atlas" by default). Like say(),
    with two differences: passwords and codes the paste guard would hide are
    hidden FIRST, so a secret is never spoken; and Jarvis does not treat it as
    something it said (no "asked a question" window, no Live quiet clock).
    None: no voice on this PC, empty text, or the guard is missing."""
    try:
        import jarvis_paste_guard
        text = jarvis_paste_guard.guard(str(text or ""))[0].strip()
    except Exception:
        return None  # never speak what could not be checked for secrets
    if not text:
        return None
    _remember_said(text, mic)
    _close_question()
    V = _voices_mod(voices_module)
    kind, what = ("same", None)
    if V is not None and hasattr(V, "mine_voice") and not plain_voice_now(text):
        kind, what = V.mine_voice()
    samples, rate, mouth = None, 0, []
    try:
        if kind == "builtin":
            engine = _tts_engine()
            made = kokoro_speak(engine, text, what[0], what[1], 0.0, mouth=mouth) if engine else None
            if made is not None:
                samples, rate = made
        elif kind == "custom":
            got = V.speak(text, voice=what)
            if got is not None and got.ok:
                samples, rate = got.samples, got.sample_rate
    except Exception:
        samples = None
    if samples is None:
        mouth = []
        samples, rate = _synthesise(text, mouth=mouth, plain=plain_voice_now(text))[:2]
    if samples is None:
        return None
    _mark_speaking(mic, len(samples) / float(rate or 16000))
    wav = _write_wav(samples, rate)
    if mouth and mouth[0]:
        wav = _mouth("add_chunk", wav, mouth[0]) or wav
    return wav


def _voices_mod(voices_module=None):
    if voices_module is not None:
        return voices_module
    try:
        import jarvis_voices
        return jarvis_voices
    except Exception:
        return None


def plain_voice_now(text: str = "") -> bool:
    """Say `text` in the PLAIN built-in voice - the owner's own choice, no
    animal voice, no pitch rise? True while a crisis answer is being given
    or spoken, and for the crisis help message's own words
    (jarvis_wellbeing.speak_plainly: "At serious moments the animals drop
    the cute gestures", the owner's decision of 2026-09-28). A missing or
    older jarvis_wellbeing.py answers False - the voice as before. Never
    raises."""
    try:
        import jarvis_wellbeing
        fn = getattr(jarvis_wellbeing, "speak_plainly", None)
        return bool(fn(text)) if fn is not None else False
    except Exception:
        return False


def tts_voice(voices_module=None, *, plain: bool = False) -> tuple:
    """(Kokoro voice number, speed, pitch rise) for the built-in voice, read
    ONCE - so one sentence never mixes two faces' settings if the face
    changes halfway through reading them. `plain=True` (a crisis answer,
    plain_voice_now): the face left out - the owner's own built-in choice
    and speaking speed (jarvis_voices.speaker/speed), no pitch rise. Never
    raises.

    THE OWNER'S CHOICE IS THE ONLY VOICE READ HERE (2026-10-28). Until then a
    chosen personality with "switch Jarvis's spoken voice" on returned the
    preset's fallback voice and speed BEFORE this function ever asked
    jarvis_voices - so the Voices screen in both apps, the `voices` event and
    `voices/state.json` all said one voice while the reply was spoken in
    another, and changing the voice in either app changed nothing that was
    heard (the owner's report of 2026-10-28). There is now one PC-wide voice
    setting and this reads it; a personality applies its voice TO that setting
    (jarvis_manner._apply_personality_voice) so the two can never disagree.
    test_voice_one_state.py holds both halves to it."""
    V = _voices_mod(voices_module)
    if plain:
        if V is not None and hasattr(V, "speaker") and hasattr(V, "speed"):
            try:
                # (speaker_speed: the speaking speed times the chosen voice's
                # own pace - Ashby's 0.95; an older jarvis_voices has speed().)
                pace = getattr(V, "speaker_speed", V.speed)
                return int(V.speaker()), float(pace()), 0.0
            except Exception:
                pass
        # No jarvis_voices to ask: the config's own speaker and speed,
        # never an animal's.
        try:
            sid = int(_cfg("tts_speaker_id", 0) or 0)
        except Exception:
            sid = 0
        try:
            pace = float(_cfg("tts_speed", 1.0) or 1.0)
        except Exception:
            pace = 1.0
        return max(0, sid), (pace if 0.5 <= pace <= 2.0 else 1.0), 0.0
    if V is not None and hasattr(V, "builtin_voice"):
        try:
            sid, speed, semis, _face = V.builtin_voice()
            return int(sid), float(speed), _pitch_range(semis)
        except Exception:
            pass
    return tts_speaker(V), tts_speed(V), 0.0


def tts_pitch(voices_module=None) -> float:
    """How many semitones higher (below 0: deeper) the built-in voice
    speaks: 0, except while "Voice follows the face" speaks for an animal
    face (jarvis_voices.builtin_voice()), then that animal's pitch - its own,
    or the one the owner picked for it. Never raises."""
    V = _voices_mod(voices_module)
    if V is not None and hasattr(V, "builtin_voice"):
        try:
            return _pitch_range(V.builtin_voice()[2])
        except Exception:
            pass
    return 0.0


#: The pitch the built-in voice may be moved by, in semitones - the range
#: the owner may pick per animal (jarvis_voices.MIN_SEMITONES/MAX_SEMITONES).
PITCH_MIN, PITCH_MAX = -3.0, 4.0


def _pitch_range(semis) -> float:
    """`semis` held to PITCH_MIN..PITCH_MAX; anything that is not a finite
    number is 0 (no change). Never raises."""
    try:
        v = float(semis)
    except (TypeError, ValueError):
        return 0.0
    if v != v or v in (float("inf"), float("-inf")):
        return 0.0
    return max(PITCH_MIN, min(PITCH_MAX, v))


def pitch_up(samples, semitones: float):
    """The sound `semitones` higher, by playing it faster: every frequency
    rises by 2^(semitones/12) and the sound gets shorter by the same factor
    (which is also what makes a voice sound SMALLER - the cute part). Below
    0 it is the other way round: played slower, deeper and longer, by the
    same rule (f below 1). The caller asks Kokoro for slower (or, deeper,
    faster) speech first (kokoro_speak), so the pace comes out as chosen,
    and jarvis_mouth divides its times by the same f. numpy only,
    milliseconds. 0, or no numpy, hands the samples back untouched."""
    if np is None or not semitones:
        return samples
    x = np.asarray(samples, dtype=np.float32)
    if len(x) < 2:
        return x
    f = 2.0 ** (float(semitones) / 12.0)
    n = int(len(x) / f)
    return np.interp(np.arange(n, dtype=np.float64) * f,
                     np.arange(len(x), dtype=np.float64), x).astype(np.float32)


def kokoro_speak(engine, text: str, sid: int, speed: float, semitones: float = 0.0,
                 mouth: Optional[list] = None):
    """(samples, sample_rate) from Kokoro in the built-in voice, with the
    animal's pitch applied (higher, or below 0 deeper) - or None. THE one
    way the built-in voice is made: the spoken answer (_synthesise) and
    jarvis_voice_flow's two copies of it (the "One moment." clip and the
    barge-in reference voice) all come through here, so all three sound the
    same - and so does an animal's "Try it" (jarvis_voices.try_face_animal).

    `mouth`: a list to receive the mouth shapes (jarvis_mouth.py) - the
    "jmth" payload, or None - when the caller wants them (say() does). The
    sound is the same either way: jarvis_mouth asks sherpa-onnx for it with
    its pause-shortening off and shortens the pauses with an exact copy of
    sherpa-onnx's own (checked byte for byte, docs/LIPSYNC.md); whenever it
    cannot, this speaks exactly as it always did."""
    if mouth is not None:
        try:
            import jarvis_mouth
            # Kokoro v1.0's British voices are read with (and asked of
            # sherpa-onnx as) their own espeak voice, exactly as
            # _kokoro_generate asks; every other voice, and all of v0.19,
            # is read with the engine's own language as before.
            accent = accent_lang(sid)
            got = jarvis_mouth.speak(engine, text, sid, speed, semitones, pitch_up=pitch_up,
                                     silence_scale=_TTS_SILENCE_SCALE,
                                     lang=accent or str(_cfg("tts_lang", "en-us") or "en-us"),
                                     paths=_sherpa_tts_paths(), extra_lang=accent)
        except Exception:
            got = False  # anything at all: speak exactly as before
        if got is None:
            return None
        if got:
            mouth.append(got[2])
            return got[0], got[1]
    f = 2.0 ** (float(semitones or 0.0) / 12.0)
    audio = _kokoro_generate(engine, text, int(sid), float(speed) / f)
    if audio is None or len(audio.samples) == 0:
        return None
    return pitch_up(audio.samples, semitones), audio.sample_rate


def accent_lang(sid: int) -> Optional[str]:
    """The espeak voice to ask Kokoro for with voice number `sid`, or None
    for the engine's own default: Kokoro v1.0's British voices are asked for
    British English (jarvis_voices.accent_lang -> jarvis_kokoro), everything
    else - the old pack, an American voice, a PC with no jarvis_voices.py -
    is spoken exactly as before. Never raises."""
    V = _voices_mod()
    fn = getattr(V, "accent_lang", None) if V is not None else None
    if fn is None:
        return None
    try:
        lang = fn(int(sid))
    except Exception:
        return None
    return lang if isinstance(lang, str) and lang.strip() else None


def _kokoro_generate(engine, text: str, sid: int, speed: float):
    """engine.generate(...) for one sentence, asking for the voice's accent
    when it has one (a per-call `lang`, Kokoro v1.0 only). Falls back to the
    plain call - the engine's own language - when this sherpa-onnx cannot be
    asked (no GenerationConfig) or answers with no sound for the accent."""
    lang = accent_lang(sid)
    if lang:
        try:
            cfg = sherpa_onnx.GenerationConfig()
            cfg.sid = int(sid)
            cfg.speed = float(speed)
            cfg.extra = {"lang": lang}
            audio = engine.generate(text, cfg)
            if audio is not None and len(audio.samples) > 0:
                return audio
        except Exception:
            pass  # speak as before, in the engine's own language
    return engine.generate(text, sid=int(sid), speed=float(speed))


def tts_speed(voices_module=None) -> float:
    """How fast the built-in voice speaks: the owner's speaking-speed setting
    (jarvis_voices.speed(), both apps' "How fast Atlas speaks") - times the
    animal's own pace while "Voice follows the face" speaks for an animal
    face (jarvis_voices.builtin_voice()) - or, with an older
    jarvis_voices.py, or none, `[voice] tts_speed`, as before."""
    V = _voices_mod(voices_module)
    if V is not None and hasattr(V, "builtin_voice"):
        try:
            return float(V.builtin_voice()[1])
        except Exception:
            pass
    if V is not None and hasattr(V, "speed"):
        try:
            return float(V.speed())
        except Exception:
            pass
    try:
        v = float(_cfg("tts_speed", 1.0) or 1.0)
    except (TypeError, ValueError):
        return 1.0
    return v if 0.5 <= v <= 2.0 else 1.0


def tts_speaker(voices_module=None) -> int:
    """Which of Kokoro's own voices the built-in voice uses: the owner's
    voice-choice setting (jarvis_voices.speaker(), both apps' "Jarvis's
    built-in voice") - or the animal's own voice while "Voice follows the
    face" speaks for an animal face (jarvis_voices.builtin_voice()) - or,
    with an older jarvis_voices.py, or none, `[voice] tts_speaker_id`, as
    before (ease-of-use audit row 13)."""
    V = _voices_mod(voices_module)
    if V is not None and hasattr(V, "builtin_voice"):
        try:
            return int(V.builtin_voice()[0])
        except Exception:
            pass
    if V is not None and hasattr(V, "speaker"):
        try:
            return int(V.speaker())
        except Exception:
            pass
    try:
        v = int(_cfg("tts_speaker_id", 0) or 0)
    except (TypeError, ValueError):
        return 0
    return v if v >= 0 else 0


# --------------------------------------------------------------------------
#   The reflex confirmations: a quick command's fixed answer, made once per
#   voice and handed back without running ONNX again (2026-10-21)
# --------------------------------------------------------------------------
#
# THE PREMISE, CHECKED BEFORE ANY OF THIS WAS WRITTEN. The audit this slice
# came from said "Kokoro waits for a full sentence before it can start; split
# the first fragment at four words". That is not true of this backend: nothing
# here waits for a sentence. The one route that speaks, /api/voice/say
# (voice-503.patch), hands the client's text straight to say() -> _synthesise()
# -> kokoro_speak(), and each speaks exactly the text it was given. The
# first-piece rule lives in the CLIENTS and both already cut the first piece
# short (the desktop's speech-pieces.js: first comma after 10 characters, owner
# decision 2026-09-24; the phone's SpeechText.kt is its own stream2sentence
# port). So no splitter is added here - only the second half of the audit's
# idea, which is genuinely missing.
#
# WHAT IT IS. jarvis_quick.py answers its own fixed commands in plain words,
# without the model: "Added to your to-do list.", "Marked done.", "Resumed."
# and the rest of REFLEX_TEXTS below - every one a literal in that file. The
# words never change and hold nothing private, so the SOUND need not be made
# twice either: the first time one is spoken in a voice it is kept, and a
# repeat in the same voice is handed back as the same PCM with NO ONNX call.
#
# WHAT IT IS NOT, on purpose - this is the speak path, not a general cache:
#   * ONLY the exact strings in REFLEX_TEXTS, and only while the BUILT-IN
#     Kokoro voice speaks them. An owner's custom voice makes its own sound
#     every time (different engine; this slice keeps nothing it made).
#   * A confirmation with a number, a name or a list in it ("Timer set for 10
#     minutes.", "Added 3 items to your shopping list.") is NOT here: its text
#     changes, so it is synthesised normally - and never cached.
#   * NOTHING derived from any other text can enter. A private answer, a
#     recalled fact or anything the model wrote is synthesised every time; the
#     whitelist is the whole of what may be kept (rule #492/#504's spirit: a
#     private turn is never served out of a cache).
#   * say()'s own rules are NOT skipped on a hit - the stop-word echo, "is
#     Jarvis speaking", the quiet clock and the timing row all run exactly as
#     before; only the synthesis is skipped.
#   * the key is the whole sound recipe (active voice, engine, speaker, speed,
#     pitch, crisis/plain voice, and the three Kokoro model files' sizes), so
#     another voice, another speed or a replaced voice pack can never reuse a
#     sound made for an older one - and since a chosen personality applies its
#     voice to `voices/state.json` rather than beside it (2026-10-28), the
#     speaker/speed in the key really are the voice that was heard.
#     reload_engines() empties it too.
#   * bounded: REFLEX_MAX entries, the least recently used goes first.

#: The fixed confirmations jarvis_quick.py writes itself. Every one is a
#: literal in that file; the audit's own list ("Done.", "Timer set.",
#: "Reminder saved.", "Added to Today.", "Stopped.", "Muted.") was checked
#: against the tree and only "Done." exists there - the rest of the real list
#: is below.
REFLEX_TEXTS = (
    "Added to your to-do list.",
    "That is already on your to-do list.",
    "Marked done.",
    "Resumed.",
    "No timer is running.",
    "No alarm is set.",
    "Thinking is currently off.",
    "Here you go.",
    "I've stopped watching.",
    "No briefing is set up.",
    "Done.",
)
#: Most sounds kept - about two voices' worth of the list above, so a voice
#: the owner switched away from is still there if they switch back, and the
#: memory cannot grow without bound.
REFLEX_MAX = 24


def reflex_texts() -> tuple:
    """The fixed confirmations that may be kept: the quick list above, plus the
    chosen personality's FIXED reflex acks (ones with no number or name in
    them), so an in-character "Reminder saved, sir." is instant too.

    Never private text: every extra string is a literal from the shipped
    personality contract, and the numbers-style ones (a timer's duration, a
    walk's count) are deliberately left out because their text changes."""
    texts = list(REFLEX_TEXTS)
    try:
        import jarvis_manner
        if jarvis_manner.personality_chosen():
            preset = jarvis_manner.current_preset()
            for kind in ("reminder_saved", "done", "stopped", "muted"):
                text = str((preset.get("reflex_acks") or {}).get(kind) or "").strip()
                if text and "{" not in text and text not in texts:
                    texts.append(text)
    except Exception:
        pass
    return tuple(texts)

_REFLEX: "dict[tuple, tuple]" = {}       # (voice key, text) -> (samples, rate, mouth payload)
_REFLEX_ORDER: list = []                 # the same keys, oldest used first
_REFLEX_LOCK = threading.Lock()
_REFLEX_STATS = {"hits": 0, "misses": 0}
_REFLEX_WARM: dict = {"key": None, "busy": False}


def _reflex_key(voices_module, voice_now, *, plain: bool) -> Optional[tuple]:
    """The whole sound recipe a kept confirmation belongs to, or None when it
    cannot be read (then nothing is cached or reused).

    Anything that would make the sound differ is in here: which voice and
    engine is active (a custom voice's brief), the built-in speaker number,
    speed and pitch rise, whether this is the plain crisis voice, and the
    sizes of the three Kokoro model files - so a replaced voice pack or model
    is a different key, not a stale hit.

    The chosen personality's recipe is NOT in here any more (2026-10-28):
    since the preset applies its voice to `voices/state.json` instead of
    overriding the sound at speech time, a personality cannot make the sound
    differ without the speaker number or speed above changing first - and
    those are already keyed."""
    if not voice_now:
        return None
    try:
        sid, speed, semis = voice_now
        active, engine = "builtin", "kokoro"
        if voices_module is not None and hasattr(voices_module, "brief"):
            try:
                b = voices_module.brief() or {}
                active = str(b.get("active") or "builtin")
                engine = str(b.get("engine") or "kokoro")
            except Exception:
                active, engine = "builtin", "kokoro"
        paths = _sherpa_tts_paths()
        sizes = []
        for name in ("model", "voices", "tokens"):
            try:
                sizes.append(os.path.getsize(paths[name]))
            except Exception:
                sizes.append(-1)
        # The chosen personality's voice is not part of the key: it is applied
        # to `voices/state.json` (jarvis_manner._apply_personality_voice), so a
        # personality switch that changes the sound changes the speaker number
        # or the speed above, and one that does not cannot make a different
        # sound (2026-10-28).
        return (active, engine, int(sid), round(float(speed), 4),
                round(float(semis), 4), bool(plain), tuple(sizes))
    except Exception:
        return None


def _reflex_lookup(text, voices_module, voice_now, *, plain: bool) -> Optional[tuple]:
    """(samples, rate, mouth payload) kept for this exact confirmation in this
    voice, or None. Only a reflex_texts() string is ever looked up."""
    if text not in reflex_texts():
        return None
    key = _reflex_key(voices_module, voice_now, plain=plain)
    if key is None:
        return None
    with _REFLEX_LOCK:
        got = _REFLEX.get((key, text))
        if got is None:
            _REFLEX_STATS["misses"] += 1
            return None
        try:
            _REFLEX_ORDER.remove((key, text))
        except ValueError:
            pass
        _REFLEX_ORDER.append((key, text))
        _REFLEX_STATS["hits"] += 1
        return got


def _reflex_remember(text, voices_module, voice_now, audio, mouth, *, plain: bool) -> None:
    """Keep the sound just made for one confirmation in this voice. Called only
    from the built-in Kokoro path, with the result it really made."""
    if audio is None or text not in reflex_texts() or audio[0] is None:
        return
    try:
        if len(audio[0]) == 0:
            return
    except Exception:
        return
    key = _reflex_key(voices_module, voice_now, plain=plain)
    if key is None:
        return
    payload = (mouth[0] or None) if mouth else None
    with _REFLEX_LOCK:
        _REFLEX[(key, text)] = (audio[0], audio[1], payload)
        try:
            _REFLEX_ORDER.remove((key, text))
        except ValueError:
            pass
        _REFLEX_ORDER.append((key, text))
        while len(_REFLEX_ORDER) > REFLEX_MAX:
            oldest = _REFLEX_ORDER.pop(0)
            _REFLEX.pop(oldest, None)


def reflex_clear() -> None:
    """Throw every kept confirmation away (reload_engines calls this: a new
    voice pack or model path is a different sound). Tests use it too."""
    with _REFLEX_LOCK:
        _REFLEX.clear()
        _REFLEX_ORDER.clear()
        _REFLEX_STATS.update(hits=0, misses=0)
        _REFLEX_WARM.update(key=None, busy=False)


def _reflex_ready(voices_module, voice_now, *, plain: bool = False) -> int:
    """How many of REFLEX_TEXTS are already kept for this voice."""
    key = _reflex_key(voices_module, voice_now, plain=plain)
    if key is None:
        return 0
    with _REFLEX_LOCK:
        return sum(1 for t in reflex_texts() if (key, t) in _REFLEX)


def reflex_status() -> dict:
    """Numbers only, in memory: what the reflex cache holds right now. Never
    the text of anything (it only ever holds the fixed list above anyway)."""
    with _REFLEX_LOCK:
        return {"texts": len(reflex_texts()), "max": REFLEX_MAX,
                "entries": len(_REFLEX), "voices": len({k for k, _t in _REFLEX}),
                "hits": _REFLEX_STATS["hits"], "misses": _REFLEX_STATS["misses"],
                "warm": {"key": _REFLEX_WARM["key"], "busy": bool(_REFLEX_WARM["busy"])}}


def reflex_warm(*, wait: bool = True, spawn: Optional[Callable] = None) -> dict:
    """Make and keep every reflex confirmation in the voice in use now.

    Called on its own thread after a sound is made in a new voice, so the next
    quick command is instant; `wait=False` starts that thread. A custom voice
    is skipped - it makes its own sound every time. Never raises; without a
    Kokoro voice there is nothing to make."""
    try:
        V = _voices_mod()
        active = "builtin"
        if V is not None and hasattr(V, "brief"):
            try:
                active = str((V.brief() or {}).get("active") or "builtin")
            except Exception:
                active = "builtin"
        if active != "builtin":
            return {"ok": True, "ready": 0, "made": 0,
                    "skipped": "a custom voice speaks; it makes its own sound every time"}
        if not wait:
            def work():
                try:
                    reflex_warm(wait=True)
                finally:
                    with _REFLEX_LOCK:
                        _REFLEX_WARM.update(busy=False)
            try:
                (spawn or _reflex_spawn)(work)
            except Exception:
                with _REFLEX_LOCK:
                    _REFLEX_WARM.update(busy=False)
            return {"ok": True, "ready": _reflex_ready(V, tts_voice(V)), "made": 0}
        engine = _tts_engine()
        if engine is None:
            return {"ok": False, "ready": 0, "made": 0,
                    "why": "no Kokoro voice is installed on this PC"}
        voice_now = tts_voice(V)
        key = _reflex_key(V, voice_now, plain=False)
        if key is None:
            return {"ok": False, "ready": 0, "made": 0,
                    "why": "the voice settings could not be read"}
        made = 0
        for text in reflex_texts():
            with _REFLEX_LOCK:
                if (key, text) in _REFLEX:
                    continue
            try:
                audio = kokoro_speak(engine, text, *voice_now)
            except Exception:
                continue
            if audio is None or audio[0] is None:
                continue
            try:
                if len(audio[0]) == 0:
                    continue
            except Exception:
                continue
            _reflex_remember(text, V, voice_now, audio, None, plain=False)
            made += 1
        with _REFLEX_LOCK:
            _REFLEX_WARM.update(key=key, busy=False)
        return {"ok": True, "ready": _reflex_ready(V, voice_now), "made": made, "key": key}
    except Exception:
        with _REFLEX_LOCK:
            _REFLEX_WARM.update(busy=False)
        return {"ok": False, "ready": 0, "made": 0, "why": "the warm-up failed"}


def _reflex_spawn(fn: Callable[[], None]) -> None:
    # NOT a daemon thread: like jarvis_voice_flow's own warm-up, this runs the
    # ONNX engine, and a daemon thread still inside it when Python exits aborts
    # the process. It is waited for instead - a second or two, once per voice.
    threading.Thread(target=fn, name="jarvis-reflex", daemon=False).start()


def _reflex_warm_soon(voices_module=None) -> None:
    """Start making the confirmations for the voice in use now, once, after a
    sound was made in it. Never raises and never blocks the caller."""
    try:
        if not _cfg("warm_engines", True):
            return
        V = voices_module if voices_module is not None else _voices_mod()
        if V is not None and hasattr(V, "brief"):
            try:
                if str((V.brief() or {}).get("active") or "builtin") != "builtin":
                    return
            except Exception:
                pass
        # Only when a Kokoro voice is really installed: a suite's stand-in
        # engine, or a PC with no voice pack, has nothing to warm.
        try:
            paths = _sherpa_tts_paths()
            if not _files_present(paths["model"], paths["voices"], paths["tokens"]):
                return
        except Exception:
            return
        voice_now = tts_voice(V)
        key = _reflex_key(V, voice_now, plain=False)
        if key is None:
            return
        with _REFLEX_LOCK:
            if _REFLEX_WARM["busy"]:
                return
            done = sum(1 for t in reflex_texts() if (key, t) in _REFLEX)
            if _REFLEX_WARM["key"] == key and done == len(reflex_texts()):
                return
            _REFLEX_WARM.update(key=key, busy=True)
        reflex_warm(wait=False)
    except Exception:
        with _REFLEX_LOCK:
            _REFLEX_WARM.update(busy=False)


def _synthesise(text: str, *, start_better: bool = True,
                mouth: Optional[list] = None, plain: bool = False) -> tuple:
    """The sound for `text`, and nothing else - no timing row, nothing
    remembered: (samples | None, sample_rate, engine, voice, fallback, note,
    failed). say() is this plus its bookkeeping; jarvis_voice_flow makes the
    "One moment." clip with it.

    A custom voice first (jarvis_voices.py, since 2026-09-24). None means
    the built-in voice is the one chosen; a result without audio means the
    custom voice could not be used, and says why - then Kokoro speaks.
    `start_better=False` never STARTS the better voice's program on the
    second card for this sound (it is used if it is already running).
    `mouth`: a list that receives the Kokoro mouth shapes' payload (say()
    only; kokoro_speak) - nothing is added for a custom voice.
    `plain=True` (say(), for a crisis answer - plain_voice_now): the
    built-in voice without the face's animal voice and pitch rise. A custom
    voice the owner chose still speaks first, as always."""
    voice, fallback, note = "builtin", "", ""
    try:
        import jarvis_voices
    except Exception:
        jarvis_voices = None
    if jarvis_voices is not None:
        try:
            if not start_better and _takes(jarvis_voices.speak, "start_better"):
                custom = jarvis_voices.speak(text, start_better=False)
            else:
                custom = jarvis_voices.speak(text)
        except Exception as exc:
            custom = None
            fallback = f"the custom voice failed ({type(exc).__name__})"
        if custom is not None:
            voice, note = custom.voice, custom.note
            if custom.ok:
                return (custom.samples, custom.sample_rate, custom.engine, voice, "",
                        note, "")
            fallback = custom.why
    engine = _tts_engine()
    if engine is None:
        return None, 0, "none", voice, fallback, note, "no Kokoro voice is installed"
    voice_now: Optional[tuple] = None
    try:
        # The animal's pitch rise (tts_pitch) is 0 unless "Voice follows the
        # face" speaks for an animal face - and never for a crisis answer
        # (`plain`), which the owner's own built-in voice says.
        # (`plain` is passed only when set, so a stand-in tts_voice with the
        # older one-argument shape still works for every other sentence.)
        voice_now = tts_voice(jarvis_voices, plain=True) if plain else tts_voice(jarvis_voices)
        # A fixed quick confirmation this voice has already said: hand back the
        # same PCM. Only the exact REFLEX_TEXTS strings can hit; everything
        # else is synthesised as always and never kept (see the section above).
        kept = _reflex_lookup(text, jarvis_voices, voice_now, plain=plain)
        if kept is not None:
            samples, rate, payload = kept
            if mouth is not None and payload:
                mouth.append(payload)
            return samples, rate, "kokoro", voice, fallback, note, ""
        audio = kokoro_speak(engine, text, *voice_now, mouth=mouth)
    except Exception:
        return None, 0, "none", voice, fallback, note, "Kokoro failed"
    if audio is None:
        return None, 0, "none", voice, fallback, note, "Kokoro made no sound"
    # Kept only if it is one of the fixed confirmations (a no-op otherwise), and
    # the rest of the list is made in the background for the next quick command.
    _reflex_remember(text, jarvis_voices, voice_now, audio, mouth, plain=plain)
    _reflex_warm_soon(jarvis_voices)
    return audio[0], audio[1], "kokoro", voice, fallback, note, ""


# --------------------------------------------------------------------------
#   jarvis_voice_flow.py: interrupting by talking, the delay, "One moment."
# --------------------------------------------------------------------------

SOURCE_BARGE_IN = "barge_in"
#: hear() takes `waited_ms` (voice-flow.patch checks this before passing it).
TAKES_WAIT = True


def _flow(name: str, *args, **kwargs):
    """Calls jarvis_voice_flow.<name>, or None when that file is missing or
    the call fails - the delay is bookkeeping, and bookkeeping must never be
    the reason a voice turn fails."""
    try:
        import jarvis_voice_flow
        return getattr(jarvis_voice_flow, name)(*args, **kwargs)
    except Exception:
        return None


def barge_in(raw: bytes, mic: str = "") -> dict:
    """POST /api/voice/utterance?source=barge_in: "should Jarvis stop
    talking?" - `{"stop": bool, "available": bool, "why", "reason", ...}`,
    never words. jarvis_voice_flow.barge_in says how it decides. Without
    that file the answer is always "do not stop"."""
    try:
        import jarvis_voice_flow
    except Exception:
        return {"stop": False, "available": False, "source": SOURCE_BARGE_IN,
                "why": "not_installed", "seconds": 0.0, "ms": 0.0,
                "reason": "jarvis_voice_flow.py is not in the backend folder"}
    return jarvis_voice_flow.barge_in(raw, mic=mic)


def moment_reply() -> tuple:
    """GET /api/voice/moment -> (200, WAV bytes) or (503, {"available":
    false, "error", "why"}). The "One moment." clip in the voice in use now."""
    try:
        import jarvis_voice_flow
    except Exception:
        return 503, {"available": False, "error": "the \"One moment.\" clip is not installed "
                     "on this PC", "why": "jarvis_voice_flow.py is not in the backend folder"}
    got = jarvis_voice_flow.moment()
    if got.get("ok") and got.get("wav"):
        return 200, got["wav"]
    return 503, {"available": False, "error": "no \"One moment.\" clip right now",
                 "why": str(got.get("why") or "")}


def _flow_status(voice: Optional[dict] = None) -> dict:
    """status()'s `flow` block; the same shape, all off, without the file."""
    got = _flow("status", voice=voice)
    if isinstance(got, dict):
        return got
    why = "jarvis_voice_flow.py is not in the backend folder"
    return {"available": False,
            "barge_in": {"enabled": False, "available": False, "why": why, "min_seconds": 0.0,
                         "bar": "", "stop_word": False},
            "moment": {"enabled": False, "text": "", "key": "", "ready": False, "voice": "",
                       "engine": "", "seconds": None, "after_ms": 0, "why": why},
            "warm": {"enabled": False, "state": "off", "seconds": None, "steps": {}},
            "timings": [], "summary": []}


# --------------------------------------------------------------------------
#   How long say() took - numbers only, in memory
# --------------------------------------------------------------------------

#: The last say() calls, newest last: which engine spoke, how many
#: characters, how long it took to make the sound, and how long the sound
#: lasts. Never the text. Read by status() (tts.timings),
#: jarvis_voices.status() and `python jarvis_voices.py --time`, and by
#: whatever later works on cutting the delay before Jarvis speaks.
TIMINGS_KEPT = 20
_TIMINGS: list = []
_TIMINGS_LOCK = threading.Lock()


def _note_timing(engine: str, voice: str, text: str, t0: float, audio_seconds: float,
                 fallback: str = "", note: str = "", failed: str = "") -> None:
    """One row. `engine`: "kokoro", "zipvoice", "f5", or "none" (nothing was
    said - `failed` says why). `fallback`: why the chosen custom voice was
    not used, when it was not. `seconds`: from say() being called to the
    sound being ready, loading included - what a listener waits."""
    took = time.monotonic() - t0
    row = {"at": int(time.time()), "engine": engine, "voice": voice, "chars": len(text),
           "seconds": round(took, 3), "audio_seconds": round(audio_seconds, 3),
           "rtf": round(took / audio_seconds, 3) if audio_seconds > 0 else None,
           "fallback": str(fallback or "")[:300], "note": str(note or "")[:300],
           "failed": str(failed or "")[:300]}
    with _TIMINGS_LOCK:
        _TIMINGS.append(row)
        del _TIMINGS[:-TIMINGS_KEPT]


def say_timings() -> list:
    """Copies of the timing rows, oldest first."""
    with _TIMINGS_LOCK:
        return [dict(r) for r in _TIMINGS]


def _mouth_status() -> dict:
    got = _mouth("status")
    if isinstance(got, dict):
        return got
    return {"available": False, "made": 0, "skipped": 0, "last_skip_why": "", "last_ms": None,
            "status": "jarvis_mouth.py is not in the backend folder: the apps work the "
                      "mouth out from the sound"}


def _custom_voice_brief() -> dict:
    try:
        import jarvis_voices
        return jarvis_voices.brief()
    except Exception:
        return {"active": "builtin", "name": "Built-in voice", "engine": "kokoro",
                "fallback": ""}


def _self_test() -> int:
    """`python jarvis_speech.py --test`: speaks a sentence with the installed
    voice, then hears it back with the installed speech-to-text - the owner
    check is skipped for this one clip ONLY because the clip is Jarvis's own
    synthetic voice, made here, never a recording. Prints what it heard and
    where it saved the WAV. Nothing is sent anywhere."""
    sentence = "Hey Jarvis, what is the weather like tomorrow?"
    print(f"1. Speaking: {sentence!r}")
    t = time.time()
    wav = say(sentence)
    if not wav:
        print("   No voice: the Kokoro files are not installed (see status below).")
        return 1
    out = _config_dir() / "voice" / "self-test.wav"
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(wav)
    except OSError:
        out = None
    print(f"   ok, {len(wav)} bytes in {time.time() - t:.1f} s"
          + (f" - saved to {out}" if out else ""))
    samples, sr = _read_wav(wav)
    if jarvis_wakeword is not None:
        s = jarvis_wakeword.spot(samples, sr)
        print(f"2. Wake word: {'HEARD' if s.heard else 'not heard'} "
              f"(score {s.score:.2f}, needs {s.threshold:.2f})" if s.ran
              else f"2. Wake word: cannot listen - {s.why}")
    print("3. Speech-to-text:")
    if _stt_engine() is None:
        print("   No speech-to-text: " + _stt_state()[2])
        return 1
    t = time.time()
    heard = _transcribe(samples, sr)
    print(f"   heard {heard!r} in {time.time() - t:.1f} s")
    return 0


if __name__ == "__main__":
    import sys
    if "--test" in sys.argv:
        code = _self_test()
        print()
    else:
        code = 0
    for k, v in status().items():
        print(f"  {k:<28} {v}")
    raise SystemExit(code)
