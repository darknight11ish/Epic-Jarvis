#!/usr/bin/env python3
"""Time Atlas's built-in voice (Kokoro) on the processor and on a graphics card.

Read-only: it loads the voice files, makes a few made-up sentences in memory,
prints how long each took, and keeps nothing. It does not touch Atlas.

The graphics card needs the "+cuda" build of sherpa-onnx and NVIDIA's CUDA
files, so run it from a separate Python environment, not the one Atlas uses:
see https://k2-fsa.github.io/sherpa/onnx/python/install.html for the version
that matches this PC. With the ordinary library it still times the processor
and says why the graphics card was skipped.

    py tools/measure_tts_gpu.py [--models FOLDER] [--card UUID-or-number] [--save]

FOLDER holds model.onnx, voices.bin, tokens.txt and espeak-ng-data
(default: .openjarvis/voice-models/tts in your user folder).

--save (2026-12-14) writes the two times, and nothing else, to
FOLDER/gpu-timing.json. That file is what the voice's "Auto" setting reads:
with Auto on, Atlas makes its voice on a graphics card only when this file says
the card was really used AND was faster. Without --save nothing is written.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path

SENTENCES = (
    "Sure.",
    "The meeting is at three, and the report is due on Friday.",
    "Here is a longer made-up answer, so we can see how the time grows when "
    "there is more to say than one short sentence.",
)


def card_memory(pid: int, run=subprocess.run) -> str:
    """Which graphics card holds memory for this program, in nvidia-smi's words."""
    try:
        out = run(["nvidia-smi", "--query-compute-apps=pid,gpu_uuid,used_memory",
                   "--format=csv,noheader"], capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return ""
    rows = [r.strip() for r in out.splitlines() if r.split(",")[0].strip() == str(pid)]
    return "; ".join(r.split(",", 1)[1].strip() for r in rows)


def build(sherpa, folder: Path, provider: str):
    kokoro = sherpa.OfflineTtsKokoroModelConfig(
        model=str(folder / "model.onnx"), voices=str(folder / "voices.bin"),
        tokens=str(folder / "tokens.txt"), data_dir=str(folder / "espeak-ng-data"),
        lang="en-us")
    model = sherpa.OfflineTtsModelConfig(kokoro=kokoro, num_threads=4, provider=provider)
    return sherpa.OfflineTts(sherpa.OfflineTtsConfig(model=model))


def time_provider(sherpa, folder: Path, provider: str, clock=time.perf_counter) -> dict:
    """Load once, then say each sentence twice. The second time is the one that
    counts: a graphics card's first run includes getting ready."""
    started = clock()
    engine = build(sherpa, folder, provider)
    rows, load = [], clock() - started
    for text in SENTENCES:
        times = []
        for _ in range(2):
            t = clock()
            audio = engine.generate(text, sid=0, speed=1.0)
            times.append(clock() - t)
        seconds = len(audio.samples) / float(audio.sample_rate or 1)
        rows.append({"chars": len(text), "audio": seconds,
                     "first": times[0], "again": times[1]})
    return {"load": load, "rows": rows}


#: The file the voice's "Auto" setting reads (jarvis_speech.TTS_TIMING_FILE).
TIMING_FILE = "gpu-timing.json"


def total(got: dict) -> float:
    """The time to make all the sentences once warm: the number compared."""
    return round(sum(r["again"] for r in got["rows"]), 3)


def timing(cpu: dict, cuda, version: str, card_used: bool, today=None) -> dict:
    """What --save writes: two totals, whether a card was really used, the
    library and the day. No sentence, no audio and nothing about this PC."""
    return {"cpu_s": total(cpu), "cuda_s": total(cuda) if cuda else None,
            "card_used": bool(card_used and cuda),
            "faster_on_card": bool(card_used and cuda and total(cuda) < total(cpu)),
            "library": version,
            "measured_on": str(today or datetime.date.today())}


def save(folder: Path, doc: dict) -> Path:
    path = folder / TIMING_FILE
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return path


def report(name: str, got: dict) -> list:
    lines = [f"{name}: loaded in {got['load']:.2f} s"]
    for r in got["rows"]:
        lines.append(f"  {r['chars']:3d} letters, {r['audio']:.1f} s of speech: "
                     f"{r['again']:.2f} s to make (first time {r['first']:.2f} s)")
    return lines


def main(argv=None, sherpa=None, out=print) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--models", default=str(Path.home() / ".openjarvis" / "voice-models" / "tts"))
    ap.add_argument("--card", default="", help="graphics card to use (CUDA_VISIBLE_DEVICES)")
    ap.add_argument("--save", action="store_true",
                    help="write the two times to FOLDER/gpu-timing.json for the voice's Auto setting")
    args = ap.parse_args(argv)
    folder = Path(args.models)
    if not (folder / "model.onnx").is_file():
        out(f"No voice files in {folder}. Name the folder with --models.")
        return 2
    if args.card:
        # Before the library loads: it always uses the first card it can see.
        os.environ["CUDA_VISIBLE_DEVICES"] = args.card
    if sherpa is None:
        try:
            import sherpa_onnx as sherpa
        except ImportError:
            out("The speech library (sherpa-onnx) is not installed in this Python.")
            return 2
    version = str(getattr(sherpa, "__version__", "?"))
    out(f"sherpa-onnx {version}, voice file {(folder / 'model.onnx').stat().st_size / 1e6:.0f} MB")
    cpu = time_provider(sherpa, folder, "cpu")
    for line in report("Processor", cpu):
        out(line)
    if "+cuda" not in version:
        out("Graphics card: skipped, because this speech library has no graphics card support.")
        if args.save:
            out(f"Saved to {save(folder, timing(cpu, None, version, False))}: "
                "no card time, so Auto keeps the voice on the processor.")
        return 0
    got = time_provider(sherpa, folder, "cuda")
    used = card_memory(os.getpid())
    for line in report("Graphics card", got):
        out(line)
    if used:
        out(f"Memory held on a card (card id, amount): {used}")
    else:
        out("Warning: no graphics card memory is held by this program, so the library "
            "probably fell back to the processor. Do not read the second table as a card time.")
    if args.save:
        doc = timing(cpu, got, version, bool(used))
        verdict = ("the card was faster, so Auto will use it" if doc["faster_on_card"]
                   else "the card was not faster, so Auto keeps the processor")
        out(f"Saved to {save(folder, doc)}: {verdict}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
