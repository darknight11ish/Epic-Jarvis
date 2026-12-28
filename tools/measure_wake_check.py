#!/usr/bin/env python3
"""Does "Hey Atlas" wake for you, and not for someone else? Run on the PC.

    py -3 tools/measure_wake_check.py

Added 2026-12-27 (the owner: "Yes, add it", to a wake check test with his own
voice). The wake check's bank of other voices says "hey Jarvis", and a bank
saying "Hey Atlas" made from computer voices locked the owner out (see
gen_wakebank.py). Only real voices can say how the check does today, so this
records you and one other person and counts who gets through:

  * the wake check (jarvis_wakeword.spot, your own verifier included), and
  * the voice print (jarvis_voice.judge, which counts nothing against you).

Nothing is changed and nothing is sent anywhere. Each recording is deleted as
soon as it has been scored; only the counts are written to a text file in the
folder you run this from. The other person has to agree to being recorded.

`--folder DIR` scores ready-made 16-bit WAV files in DIR/you and DIR/other
instead of recording (nothing in DIR is deleted). Recording uses Windows' own
recorder calls, so nothing has to be installed.
"""
import argparse
import datetime
import os
import sys
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

TRIES = 10
SECONDS = 4
SENTENCE = "Hey Atlas, what time is it?"
WHO = (("you", "You"), ("other", "The other person"))
#: A recording quieter than this is silence: the wrong microphone, or muted.
QUIET = 0.01


def _find_backend() -> None:
    """The PC's installed backend (JARVIS_BACKEND) first: its config, models
    and voice training are what Atlas really uses."""
    repo = Path(__file__).resolve().parent.parent
    dirs = [os.environ.get("JARVIS_BACKEND") or "", repo / "backend",
            repo / "backend" / "rebuilt", Path.cwd() / "backend"]
    sys.path[1:1] = [str(d) for d in dirs if d and Path(d).is_dir()]


def read_wav(path: Path):
    """(samples in -1..1, rate) from a 16-bit WAV, mixed to one channel."""
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError(f"{path.name} is not a 16-bit WAV file")
        rate, channels = w.getframerate(), w.getnchannels()
        raw = w.readframes(w.getnframes())
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if channels > 1:
        x = x[: len(x) // channels * channels].reshape(-1, channels).mean(axis=1)
    return x, rate


def record(path: Path, seconds: float) -> None:
    """One clip from Windows' default microphone into `path`."""
    import ctypes
    winmm = ctypes.windll.winmm

    def say(command: str) -> None:
        code = winmm.mciSendStringW(command, None, 0, None)
        if code:
            words = ctypes.create_unicode_buffer(256)
            winmm.mciGetErrorStringW(code, words, 256)
            raise RuntimeError(f"Windows could not record: {words.value or code}")

    say("open new type waveaudio alias atlaswake")
    try:
        say("set atlaswake time format ms bitspersample 16 channels 1 "
            "samplespersec 16000 bytespersec 32000 alignment 2")
        say("record atlaswake")
        time.sleep(seconds)
        say("stop atlaswake")
        say(f'save atlaswake "{path}"')
    finally:
        winmm.mciSendStringW("close atlaswake", None, 0, None)


def recorded_clips(label: str, folder: Path):
    print(f"\n{label}: {TRIES} recordings of {SECONDS} seconds each.")
    print(f'Say "{SENTENCE}" in your normal voice, from where you usually talk to Atlas.')
    n = 0
    while n < TRIES:
        input(f"  Press Enter, then speak ({n + 1} of {TRIES}) ")
        path = folder / "clip.wav"
        try:
            record(path, SECONDS)
            samples, rate = read_wav(path)
        finally:
            path.unlink(missing_ok=True)
        if not len(samples) or float(np.abs(samples).max()) < QUIET:
            print("  I heard nothing. Check the microphone, then try that one again.")
            continue
        n += 1
        yield samples, rate


def score(samples, rate: int, W, V) -> tuple:
    """(woke, voice print passed, why the voice print could not be asked)."""
    spot = W.spot(samples, rate, mic="desktop")
    if not spot.ran:
        raise RuntimeError(f"The wake word check could not run: {spot.why}")
    if V is None:
        return spot.heard, False, "the voice check module did not load"
    try:
        emb = V.EcapaEmbedder()
    except Exception:
        emb = V.Embedder()
    verdict, vector, _model = V.judge(samples, emb, sample_rate=rate, mic="desktop",
                                      strictness=V.settings()["strictness"])
    return spot.heard, bool(verdict.is_owner), "" if vector is not None else verdict.reason


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--folder", help="score WAV files in FOLDER/you and FOLDER/other")
    args = parser.parse_args(argv)
    if not args.folder and sys.platform != "win32":
        print("Recording works on Windows only. Use --folder with WAV files instead.")
        return 2
    _find_backend()
    try:
        import jarvis_wakeword as W
    except Exception as exc:
        print(f"Atlas's wake word module did not load ({type(exc).__name__}: {exc}).")
        return 2
    try:
        import jarvis_voice as V
    except Exception:
        V = None

    ver = W.verifier_status("desktop")
    lines = [f"Wake check test, {datetime.date.today().isoformat()}",
             ("Your own wake check is in use." if ver["trained"] else
              "Your own wake check is NOT in use: " + str(ver["why"]))]
    print(lines[-1])
    if not args.folder:
        print("Quit Atlas first (the icon by the clock), so it does not answer.")

    # Not %TEMP%: it refuses writes on the owner's PC.
    held = None if args.folder else tempfile.TemporaryDirectory(
        prefix="wake-test-", dir=Path.home(), ignore_cleanup_errors=True)
    scratch = Path(held.name) if held else None
    problem, counts = "", {}
    try:
        for key, label in WHO:
            if args.folder:
                clips = (read_wav(p) for p in sorted((Path(args.folder) / key).glob("*.wav")))
            else:
                clips = recorded_clips(label, scratch)
            total = woke = voice = both = 0
            for samples, rate in clips:
                w, v, why = score(samples, rate, W, V)
                total, woke, voice, both = total + 1, woke + w, voice + v, both + (w and v)
                problem = why or problem
            counts[key] = total
            lines.append(f"{label}: {total} tries. Woke Atlas {woke}, passed the voice print "
                         f"{voice}, got through both {both}.")
    except (RuntimeError, OSError, ValueError, wave.Error) as exc:
        print(f"Stopped: {exc}")
        return 1
    finally:
        if held is not None:
            held.cleanup()
    if problem:
        lines.append(f"The voice print could not be checked every time: {problem}")
    if not all(counts.values()):
        print("No WAV files to score in " + str(args.folder))
        return 1

    print("\n" + "\n".join(lines))
    out = Path.cwd() / f"wake-check-result-{datetime.date.today().isoformat()}.txt"
    try:
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\nSaved (counts only, no sound) to {out}")
    except OSError:
        print("\nThe counts could not be saved to a file, so copy them from above.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
