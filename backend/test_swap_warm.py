"""Keeping the next model ready in memory (jarvis_swap_warm.py), without ever
loading a second model.

    python -B backend/test_swap_warm.py

The owner's rule this file guards, in his words (2026-12-14): *"Only one model
should run at once. Ever"*. What these checks pin, with a made-up Ollama models
folder and made-up model files (no real model is read and nothing is
downloaded):

  * a model's files are found from Ollama's own manifest, for a plain name, a
    name with a namespace, and a name with no tag; a name that tries to climb
    out of the folder is refused;
  * the plan reads the model he just left and auto-pick's other model, never
    the one loaded now, and skips - with a reason in words - a model whose
    file is missing or does not fit in the free memory less the reserve;
  * a read really reads every byte, and a newer preset change stops it;
  * the switch off means nothing is read;
  * NO NETWORK: the whole run, plan and read, opens no socket at all - so it
    cannot have asked Ollama to load anything.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_swap_warm.py")

import jarvis_swap_warm as SW  # noqa: E402

FAILED, PASSED = [], []
TMP = Path(tempfile.mkdtemp(prefix="atlas-swapwarm-"))


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


GIB = 1024 ** 3


def _fake_model(root: Path, rel: str, tag: str, sizes: dict) -> None:
    """A manifest at manifests/<rel>/<tag> whose layers name blobs of `sizes`
    (mediaType -> bytes); the blobs are written for real, small."""
    layers = []
    for i, (media, size) in enumerate(sizes.items()):
        digest = f"{abs(hash((rel, tag, i))):064x}"[:64]
        (root / "blobs").mkdir(parents=True, exist_ok=True)
        (root / "blobs" / f"sha256-{digest}").write_bytes(b"x" * size)
        layers.append({"mediaType": media, "digest": f"sha256:{digest}", "size": size})
    man = root.joinpath("manifests", *rel.split("/"), tag)
    man.parent.mkdir(parents=True, exist_ok=True)
    man.write_text(json.dumps({"schemaVersion": 2, "layers": layers}), encoding="utf-8")


ROOT = TMP / "models"
_fake_model(ROOT, "registry.ollama.ai/library/gemma4", "26b-a4b-it-qat",
            {"application/vnd.ollama.image.model": 300_000,
             "application/vnd.ollama.image.projector": 20_000,
             "application/vnd.ollama.image.template": 50})
_fake_model(ROOT, "registry.ollama.ai/library/qwen3.5", "9b",
            {"application/vnd.ollama.image.model": 100_000})
_fake_model(ROOT, "registry.ollama.ai/huihui_ai/qwen3-abliterated", "latest",
            {"application/vnd.ollama.image.model": 5_000})


def test_manifest_paths():
    p = SW.manifest_path("gemma4:26b-a4b-it-qat", ROOT)
    check("a plain name is under library/",
          p == ROOT / "manifests/registry.ollama.ai/library/gemma4/26b-a4b-it-qat", str(p))
    p = SW.manifest_path("huihui_ai/qwen3-abliterated", ROOT)
    check("a namespaced name with no tag means latest",
          p == ROOT / "manifests/registry.ollama.ai/huihui_ai/qwen3-abliterated/latest", str(p))
    p = SW.manifest_path("hf.co/someone/model:q4", ROOT)
    check("a name with its own host keeps it",
          p == ROOT / "manifests/hf.co/someone/model/q4", str(p))
    for bad in ("", "../../etc:passwd", "/abs:1", "a\\b:c", "x/../y:z"):
        check(f"a name that climbs out is refused: {bad!r}", SW.manifest_path(bad, ROOT) is None)


def test_blob_files():
    got = SW.blob_files("gemma4:26b-a4b-it-qat", ROOT)
    check("the model and its picture part are found, the template is not",
          sorted(s for _, s in got) == [20_000, 300_000], str(got))
    check("a model that is not downloaded has no files", SW.blob_files("nope:1", ROOT) == [])
    check("the Ollama folder setting is read",
          SW.models_dir({"OLLAMA_MODELS": str(ROOT)}) == ROOT)


def test_next_presets():
    import jarvis_model_pick as MP
    every, big = MP.PAIR
    check("on the big model, the quick one is next",
          SW.next_presets(big, "") == [every], str(SW.next_presets(big, "")))
    check("the one he just left comes first",
          SW.next_presets(every, "coding") == ["coding", big])
    check("the model loaded now is never a target",
          big not in SW.next_presets(big, big))
    check("outside the pair only the one he left", SW.next_presets("coding", "medical") == ["medical"])


def _files(model):
    return SW.blob_files(model, ROOT)


def test_plan():
    rows = SW.plan(["gemma4:26b-a4b-it-qat", "qwen3.5:9b"], loaded="", avail=10 * GIB,
                   reserve=8 * GIB, files_of=_files)
    check("both fit in 2 GB of headroom", all(r["do"] for r in rows), str(rows))
    rows = SW.plan(["gemma4:26b-a4b-it-qat"], loaded="", avail=8 * GIB + 1000,
                   reserve=8 * GIB, files_of=_files)
    check("a file bigger than the free memory less the reserve is skipped",
          rows[0]["do"] is False and "free" in rows[0]["why"], str(rows))
    rows = SW.plan(["qwen3.5:9b"], loaded="qwen3.5:9b", avail=99 * GIB, reserve=0,
                   files_of=_files)
    check("the loaded model is never read", rows[0]["do"] is False, str(rows))
    rows = SW.plan(["missing:1"], avail=99 * GIB, reserve=0, files_of=_files)
    check("a missing model is said in words", "not found" in rows[0]["why"], str(rows))
    rows = SW.plan(["qwen3.5:9b"], avail=None, reserve=0, files_of=_files)
    check("unknown free memory reads nothing", rows[0]["do"] is False, str(rows))
    rows = SW.plan(["qwen3.5:9b", "gemma4:26b-a4b-it-qat"], avail=200_000, reserve=0,
                   files_of=_files)
    check("the budget is shared: the nearer model wins, the bigger one is skipped",
          rows[0]["do"] and not rows[1]["do"], str(rows))


def test_read_and_cancel():
    seen = []

    def reader(path, *, keep_going):
        seen.append(path)
        return SW.read_file(path, keep_going=keep_going, chunk=4096)

    res = SW.warm(["gemma4:26b-a4b-it-qat"], avail=99 * GIB, reserve=0, files_of=_files,
                  reader=reader)
    row = res["models"][0]
    check("every byte of the model's files is read", row["read"] == 320_000, str(row))
    check("both files were read", len(seen) == 2)
    check("the status says it is ready", "ready in memory" in SW.status()["words"],
          SW.status()["words"])

    path = _files("gemma4:26b-a4b-it-qat")[0][0]
    calls = [0]

    def stop_after_two():
        calls[0] += 1
        return calls[0] <= 2

    n = SW.read_file(path, keep_going=stop_after_two, chunk=4096)
    check("a cancel stops the read part way", 0 < n < path.stat().st_size, str(n))

    def cancelling_reader(path, *, keep_going):
        SW.cancel()                                 # a newer preset change
        return SW.read_file(path, keep_going=keep_going, chunk=4096)

    res = SW.warm(["qwen3.5:9b"], avail=99 * GIB, reserve=0, files_of=_files,
                  reader=cancelling_reader)
    check("a newer change marks the read as stopped",
          res["models"][0]["do"] is False and "newer" in res["models"][0]["why"], str(res))


def test_after_apply_schedules_and_switch_off():
    ran = []
    SW_enabled = SW.enabled
    try:
        SW.enabled = lambda: True
        ok = SW.after_apply("general", "agentic_vision", delay=0, start=lambda fn: ran.append(fn))
        check("a preset change schedules one background read", ok and len(ran) == 1)
        SW.enabled = lambda: False
        ran.clear()
        ok = SW.after_apply("general", "agentic_vision", delay=0, start=lambda fn: ran.append(fn))
        check("switched off, nothing is scheduled", ok is False and not ran)
        check("switched off, the status says so", "turned off" in SW.status()["words"])
    finally:
        SW.enabled = SW_enabled


def test_no_network_at_all():
    """The one-model rule, proved by construction: no socket is opened, so
    Ollama is never asked to load anything."""
    opened = []
    real = socket.socket

    class Refuse(real):
        def __init__(self, *a, **k):
            opened.append(a)
            raise AssertionError("jarvis_swap_warm opened a socket")

    socket.socket = Refuse
    try:
        SW.warm(["gemma4:26b-a4b-it-qat", "qwen3.5:9b"], avail=99 * GIB, reserve=0,
                files_of=_files)
        ran = []
        SW.after_apply("general", "agentic_vision", delay=0, start=lambda fn: ran.append(fn))
        for fn in ran:
            fn()
    finally:
        socket.socket = real
    check("no socket was opened by a plan, a read or a scheduled run", not opened, str(opened))
    src = (HERE / "jarvis_swap_warm.py").read_text(encoding="utf-8")
    for word in ("urllib", "http.client", "requests", "/api/", "11436", "11450", "keep_alive"):
        check(f"the module never names {word!r}", word not in src)


def test_shipped_default_is_on():
    toml = (HERE / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8")
    check("the shipped settings file has a [swap_warm] table", "\n[swap_warm]\n" in toml)
    block = toml.split("\n[swap_warm]\n", 1)[-1].split("\n[", 1)[0]
    check("it ships on, with an 8 GB reserve",
          "enabled = true" in block and "reserve_gb = 8" in block, block)


def main() -> int:
    for fn in (test_manifest_paths, test_blob_files, test_next_presets, test_plan,
               test_read_and_cancel, test_after_apply_schedules_and_switch_off,
               test_no_network_at_all, test_shipped_default_is_on):
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
