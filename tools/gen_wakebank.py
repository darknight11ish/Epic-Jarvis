#!/usr/bin/env python3
"""Writes backend/jarvis_wakebank.py: other voices saying the wake phrase, as
the numbers the owner's wake-word verifier is trained against.

    python3 tools/gen_wakebank.py <piper-voice-dir> <wakeword-model-dir> [speakers] [--phrase hey_atlas]

WHY. The verifier (backend/jarvis_wakeword.py, build_verifier) learns how the
owner says the wake phrase from the "Train my voice" sentences. Trained on the
owner alone it still let most OTHER voices through - it had never heard
another voice say the phrase. So it is also shown a bank of other voices
saying it, marked "not the owner". This script makes that bank.

ONE BANK PER PHRASE (2026-12-13). The verifier is built for the phrase the PC
is set to, so the other voices must say THAT phrase: a "Hey Atlas" PC trained
against voices saying "hey Jarvis" learns nothing about other people saying
"Hey Atlas". `--phrase` picks which bank this run makes (default
`hey_jarvis`, the first one); every other phrase's bank already in the file is
kept exactly as it is, so remaking one never moves the other.

DO NOT SHIP A "Hey Atlas" BANK YET (measured 2026-12-13). A run of
`--phrase hey_atlas` works, but on synthetic owners (8 Piper speakers not in
the bank, each giving the three wake sentences desktop training now records)
a verifier trained against it refused the OWNER every time (0 of 24 tries),
and balancing the owner's clips against the bank only traded one for the other
(owner 62% let in with other voices at 11%; owner 100% only with other voices
back at 65%). The "hey Jarvis" bank a "Hey Atlas" PC uses today lets about 87%
of other synthetic voices through, so it barely filters - but it never locks
the owner out, and the voice-ID check after the wake is what keeps strangers
out. Synthetic voices are closer to each other than real people are, so this
needs measuring on the owner's real recordings before a bank changes what the
PC refuses. jarvis_wakeword._bank() still reads `windows()` with no phrase.

WHERE THE VOICES COME FROM. Piper's LibriTTS-R voice (904 speakers,
`vits-piper-en_US-libritts_r-medium` from the sherpa-onnx releases:
https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/
vits-piper-en_US-libritts_r-medium.tar.bz2, SHA-256
10DC268F3E371696D721486123E2705A9FC1FAA113491979FDE4D88DBA1F1B1C), run by
sherpa-onnx. Speakers 0..N-1 each say the phrase in a question and on its
own ("Hey Atlas, what is the time?" and "Hey Atlas.") at a random speed and
loudness. Synthetic voices, not people: no recording of anyone is involved or
shipped. Use sherpa-onnx 1.12 (the "Hey Atlas" bank was made with 1.12.40);
2.0 refuses this voice's text with "Failed to convert ... to token IDs".

WHAT IS SHIPPED. Not audio. For each clip, the openWakeWord embeddings
(96 numbers per 80 ms) around the moments that phrase's own model scored at
least MIN_SCORE, at most MAX_WINDOWS such moments. The verifier looks at
windows of 16 consecutive embeddings; consecutive windows share 15 of
their 16, so storing the run of embeddings once instead of each window
separately is about six times smaller. 8 bits per number, one scale per
embedding dimension. Base64 in a Python file, so apply-patches.ps1 ships
it like any other module.

Needs sherpa-onnx, onnxruntime and numpy. NOT byte-for-byte repeatable:
measured 2026-12-13, two runs of the same command gave 1536 and 1545 windows,
because the voice model adds its own random variation to each clip. So a bank
is made once and kept; remaking the "hey Jarvis" one would change it for no
reason, which is why `--phrase` touches only the bank it names.
"""
import base64
import importlib.util
import random
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))
OUT = HERE.parent / "backend" / "jarvis_wakebank.py"

#: What each phrase's other voices say, in the order the banks are written.
PHRASES = {
    "hey_jarvis": ("Hey Jarvis, what is the time?", "Hey Jarvis."),
    "hey_atlas": ("Hey Atlas, what is the time?", "Hey Atlas."),
}
#: The variable names each bank is written under. `hey_jarvis` keeps the
#: names it always had, so an older jarvis_wakeword that reads `windows()`
#: with no phrase still gets the bank it was built against.
NAMES = {"hey_jarvis": "", "hey_atlas": "ATLAS_"}
MIN_SCORE = 0.3
MAX_WINDOWS = 10


def _existing() -> dict:
    """{phrase: (count, clips, scale, embedding lines)} for every bank the
    file already holds, read from the file itself."""
    if not OUT.is_file():
        return {}
    spec = importlib.util.spec_from_file_location("_old_wakebank", OUT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = {}
    for phrase, pre in NAMES.items():
        if hasattr(mod, pre + "COUNT"):
            # EMBEDDINGS is ONE string (adjacent literals in brackets join),
            # so it is cut back into the 100-character lines it was written in.
            b64 = "".join(getattr(mod, pre + "EMBEDDINGS"))
            out[phrase] = (getattr(mod, pre + "COUNT"), getattr(mod, pre + "CLIPS"),
                           getattr(mod, pre + "SCALE"),
                           [b64[i:i + 100] for i in range(0, len(b64), 100)])
    return out


def _make(phrase: str, voice: Path, wake: Path, speakers: int):
    import sherpa_onnx
    import jarvis_wakeword as W
    W.model_dir = lambda: wake
    W.phrase = lambda: phrase
    W.reload()
    models = W._load()
    if models is None:
        print("the wake-word models did not load from", wake)
        return None
    tts = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
        vits=sherpa_onnx.OfflineTtsVitsModelConfig(
            model=str(voice / "en_US-libritts_r-medium.onnx"), tokens=str(voice / "tokens.txt"),
            data_dir=str(voice / "espeak-ng-data")),
        num_threads=4)))
    rng = random.Random(0)
    runs, offsets = [], []
    for sid in range(speakers):
        for text in PHRASES[phrase]:
            a = tts.generate(text, sid=sid, speed=rng.choice((0.9, 1.0, 1.1)))
            x = np.asarray(a.samples, np.float32)
            if not len(x):
                continue
            x = W.to_16k(x, a.sample_rate)
            x = x / (float(np.abs(x).max()) or 1.0) * rng.uniform(0.3, 0.9)
            x = np.concatenate([np.zeros(4000, np.float32), x, np.zeros(4000, np.float32)])
            scores, windows = W._clip_steps(models, x, 16000)
            keep = [int(i) for i in np.argsort(scores)[::-1][:MAX_WINDOWS]
                    if scores[i] >= MIN_SCORE]
            if not keep:
                continue
            first, last = min(keep), max(keep)
            rows = [np.asarray(windows[first], np.float32)]
            rows += [np.asarray(windows[i], np.float32)[-1:] for i in range(first + 1, last + 1)]
            runs.append(np.concatenate(rows))
            offsets.append(sorted(i - first for i in keep))
    if not runs:
        print(f"no clip scored {MIN_SCORE} or more on the {phrase} model")
        return None
    emb = np.concatenate(runs)
    scale = (np.abs(emb).max(axis=0) / 127.0 + 1e-12).astype(np.float32)
    q = np.clip(np.round(emb / scale), -127, 127).astype(np.int8)
    count = sum(len(o) for o in offsets)
    b64 = base64.b64encode(q.tobytes()).decode()
    lines = [b64[i:i + 100] for i in range(0, len(b64), 100)]
    clips = [[len(r), o] for r, o in zip(runs, offsets)]
    return count, clips, [float(v) for v in scale], lines


def _write(banks: dict) -> None:
    said = ", ".join(
        f"{banks[p][0]} windows from {len(banks[p][1])} clips saying "
        f"\"{PHRASES[p][1].rstrip('.')}\" ({p})" for p in PHRASES if p in banks)
    parts = [
        '"""jarvis_wakebank.py - other voices saying the wake phrase, as numbers.\n\n'
        "GENERATED by tools/gen_wakebank.py - do not edit by hand; run that\n"
        "script to remake it. Shipped whole beside jarvis_hud.py\n"
        "(apply-patches.ps1 copies it); read only by jarvis_wakeword.build_verifier.\n\n"
        "openWakeWord embeddings of synthetic Piper LibriTTS-R voices, one bank\n"
        f"per wake phrase: {said}.\n"
        "16 x 96 numbers per window, stored as runs of embeddings, 8 bits per\n"
        "number. Not audio, and no real person's voice. The verifier is trained\n"
        "to say \"not the owner\" to the bank for the phrase the PC is set to.\n"
        "Licences: THIRD-PARTY-NOTICES.txt (LibriTTS-R is CC BY 4.0; the\n"
        "embedding model is openWakeWord's, CC BY-NC-SA 4.0).\n"
        '"""\n'
        "import base64\n\n"]
    for phrase, pre in NAMES.items():
        if phrase not in banks:
            continue
        count, clips, scale, lines = banks[phrase]
        parts.append(
            f"#: {phrase}: other voices saying \"{PHRASES[phrase][1].rstrip('.')}\".\n"
            f"{pre}COUNT = {count}\n"
            "#: [embeddings in the run, [window offsets in it]] per clip.\n"
            f"{pre}CLIPS = {clips!r}\n"
            f"{pre}SCALE = {scale!r}\n"
            f"{pre}EMBEDDINGS = (\n" + "\n".join(f'    "{l}"' for l in lines) + "\n)\n\n")
    table = ", ".join(f'"{p}": ({pre}COUNT, {pre}CLIPS, {pre}SCALE, {pre}EMBEDDINGS)'
                      for p, pre in NAMES.items() if p in banks)
    parts.append(
        "#: phrase -> (count, clips, scale, embeddings).\n"
        f"BANKS = {{{table}}}\n\n\n"
        'def windows(phrase="hey_jarvis"):\n'
        '    """float32 array, COUNT x 1536: each a window of 16 embeddings,\n'
        "    flattened, of other voices saying `phrase`. A phrase with no bank of\n"
        "    its own gets the hey_jarvis one, the only bank there was before\n"
        "    2026-12-13. numpy is imported here, not at the top, so importing this\n"
        '    module never fails where numpy is missing."""\n'
        "    import numpy as np\n"
        '    _count, clips, scale, embeddings = BANKS.get(str(phrase or ""), BANKS["hey_jarvis"])\n'
        '    q = np.frombuffer(base64.b64decode("".join(embeddings)), dtype=np.int8)\n'
        "    emb = q.reshape(-1, 96).astype(np.float32) * np.asarray(scale, dtype=np.float32)\n"
        "    out, at = [], 0\n"
        "    for rows, offsets in clips:\n"
        "        for o in offsets:\n"
        "            out.append(emb[at + o:at + o + 16].reshape(-1))\n"
        "        at += rows\n"
        "    return np.stack(out)\n")
    OUT.write_text("".join(parts), encoding="utf-8")


def main() -> int:
    args = list(sys.argv[1:])
    phrase = "hey_jarvis"
    if "--phrase" in args:
        i = args.index("--phrase")
        phrase = args[i + 1] if i + 1 < len(args) else ""
        del args[i:i + 2]
    if len(args) < 2 or phrase not in PHRASES:
        print(__doc__)
        return 2
    voice, wake = Path(args[0]), Path(args[1])
    speakers = int(args[2]) if len(args) > 2 else 150
    banks = _existing()
    made = _make(phrase, voice, wake, speakers)
    if made is None:
        return 1
    banks[phrase] = made
    _write(banks)
    print(f"wrote {OUT}: {phrase}: {made[0]} windows from {len(made[1])} clips, "
          f"{OUT.stat().st_size // 1024} KiB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
