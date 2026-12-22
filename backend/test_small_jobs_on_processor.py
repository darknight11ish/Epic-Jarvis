"""Atlas's small jobs stay on the processor, so the graphics cards are left for
the chat model.

    python -B backend/test_small_jobs_on_processor.py

THE OWNER'S QUESTION (2026-12-14): which of Atlas's jobs can run on the
processor and normal memory instead of the graphics cards? Read on main that
day, the answer was that every small job already did: speech to text, the
voice, the PC's "Hey Atlas" listener, the end-of-turn check, the memory search,
the writing-style check and the face's mouth timing. This suite keeps it that
way. It reads each module's own source and fails if one of them starts naming a
graphics card provider (CUDA, DirectML, TensorRT, ROCm), or if the one switch
that may move the voice to a card (`[voice] tts_provider`, the Limits row
"Make Atlas's voice on a graphics card") stops being off by default.

It reads text only: nothing is loaded, so it runs on a PC with no models and no
card. Both copies of each module are read - `backend/` (or `backend/rebuilt/`)
and the published base `jarvis-backend/` - because a twin that drifted onto a
card would ship.
"""
from __future__ import annotations

import ast
import re
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_swap_warm.py")

import jarvis_swap_warm as SW  # noqa: E402

FAILED, PASSED = [], []

GPU_PROVIDERS = re.compile(
    r"CUDAExecutionProvider|DmlExecutionProvider|TensorrtExecutionProvider|"
    r"ROCMExecutionProvider|MIGraphXExecutionProvider|CoreMLExecutionProvider")


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def _copies(module: str) -> list:
    out = []
    for d in (HERE, HERE / "rebuilt", REPO / "jarvis-backend"):
        if (d / module).is_file():
            out.append(d / module)
    return out


def _calls(tree, name: str):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            called = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            if called == name:
                yield node


def test_every_listed_job_has_both_copies():
    for job, where, module in SW.SMALL_JOBS:
        got = _copies(module)
        check(f"{job}: {module} is in this repository and the published base",
              len(got) >= 2, str(got))


def test_onnx_sessions_are_processor_only():
    for module in ("jarvis_wakeword.py", "jarvis_turn.py", "jarvis_memory.py",
                   "jarvis_voiceprint.py", "jarvis_mouth.py"):
        for path in _copies(module):
            src = path.read_text(encoding="utf-8")
            rel = path.relative_to(REPO)
            check(f"{rel} names no graphics card provider", not GPU_PROVIDERS.search(src))
            sessions = list(_calls(ast.parse(src), "InferenceSession"))
            check(f"{rel} builds at least one ONNX session", bool(sessions))
            for call in sessions:
                seg = ast.get_source_segment(src, call) or ""
                prov = [k for k in call.keywords if k.arg == "providers"]
                if prov:
                    text = ast.get_source_segment(src, prov[0].value) or ""
                    ok = text.strip() in ('["CPUExecutionProvider"]', "prov") or \
                        text.strip() == "['CPUExecutionProvider']"
                    if text.strip() == "prov":
                        ok = 'prov = ["CPUExecutionProvider"]' in src
                    check(f"{rel}:{call.lineno} asks for the processor only", ok, text)
                else:
                    check(f"{rel}:{call.lineno} names its provider", False, seg[:120])


def test_speech_to_text_never_asks_for_a_card():
    for path in _copies("jarvis_speech.py"):
        src = path.read_text(encoding="utf-8")
        rel = path.relative_to(REPO)
        tree = ast.parse(src)
        builds = [c for n in ("from_transducer", "from_sense_voice") for c in _calls(tree, n)]
        check(f"{rel} builds the speech-to-text engine", bool(builds))
        for call in builds:
            check(f"{rel}:{call.lineno} speech to text names no provider (the processor)",
                  not any(k.arg == "provider" for k in call.keywords))
        check(f"{rel} names no graphics card provider for ONNX",
              not GPU_PROVIDERS.search(src))


def test_the_voice_is_on_the_processor_unless_switched():
    for path in _copies("jarvis_speech.py"):
        src = path.read_text(encoding="utf-8")
        rel = path.relative_to(REPO)
        check(f"{rel}: the voice reads tts_provider with the processor as its default",
              '_cfg("tts_provider", "cpu")' in src)
        # Two owner switches can move it (2026-12-14 added Auto, off by
        # default and only after a timing on this PC said the card was faster),
        # and neither on a library without card support.
        check(f"{rel}: only the card switches move it, and only on a library that can",
              '== "cuda":' in src and '_cfg("tts_auto", "off")' in src
              and '"+cuda" in' in src and 'timed.get("faster_on_card") is not True' in src
              and src.count('return "cpu", TTS_NO_GPU_LIBRARY') >= 1
              and '("cpu", TTS_NO_GPU_LIBRARY)' in src)
    for toml in (HERE / "rebuilt" / "jarvis-framework.toml",
                 REPO / "jarvis-backend" / "jarvis-framework.toml"):
        text = toml.read_text(encoding="utf-8")
        voice = text.split("\n[voice]\n", 1)[-1].split("\n[", 1)[0]
        m = re.search(r'^\s*tts_provider\s*=\s*"([^"]*)"', voice, re.M)
        check(f"{toml.relative_to(REPO)} ships the voice on the processor",
              m is None or m.group(1).strip().lower() == "cpu", m.group(0) if m else "")
        auto = re.search(r'^\s*tts_auto\s*=\s*"([^"]*)"', voice, re.M)
        check(f"{toml.relative_to(REPO)} ships the voice's Auto switched off",
              auto is None or auto.group(1).strip().lower() == "off", auto.group(0) if auto else "")
    import jarvis_limits as LIM
    row = LIM.find("voice_on_graphics_card")
    check("the Limits switch for the voice on a card exists and is off by default",
          row is not None and row.default is False and row.on_text == "cuda")
    auto_row = LIM.find("voice_graphics_card_auto")
    check("...and its Auto switch is off by default too",
          auto_row is not None and auto_row.default is False)


def test_the_map_in_words():
    words = SW.where_small_jobs_run()
    check("the map says only the chat model uses the cards",
          words.startswith("Only the chat model uses the graphics cards."))
    for job, _, _ in SW.SMALL_JOBS:
        check(f"the map names {job}", job in words)


def main() -> int:
    for fn in (test_every_listed_job_has_both_copies, test_onnx_sessions_are_processor_only,
               test_speech_to_text_never_asks_for_a_card,
               test_the_voice_is_on_the_processor_unless_switched, test_the_map_in_words):
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
