"""test_model_lab_phrasings.py - two model-lab sentences read right (2026-12-01).

    python -B backend/test_model_lab_phrasings.py

Found by an offline probe while reviewing "models through chat":

1. "run a benchmark on llama3.1" opened a program called "benchmark on
   llama3.1" ("run" is an open verb). It is now the model lab's bench, the
   same as "benchmark llama3.1"; "open notepad" and the bare "run a benchmark"
   keep their own answers.
2. "recommend a model for my pc" searched the catalogue for a model NAMED
   "my pc". A request whose only subject is this machine is now the
   "which models fit my cards" answer; "find a model for coding" still searches.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py")
os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="labphr_")

import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def name_of(text):
    i = Q.match(text)
    return (i.name if i is not None else None), (i.f if i is not None else {})


def t_run_a_benchmark_on_a_model():
    for said, ref in (("run a benchmark on llama3.1", "llama3.1"),
                      ("run a speed test on qwen3:8b", "qwen3:8b"),
                      ("please do a benchmark of qwen3:8b", "qwen3:8b")):
        n, f = name_of(said)
        check(f"{said!r} is the model lab's bench of {ref}",
              n == "model_lab_bench" and f.get("ref") == ref, f"{n} {f}")
    check("'benchmark qwen3:8b' is unchanged",
          name_of("benchmark qwen3:8b")[0] == "model_lab_bench")
    check("'open notepad' still opens a program", name_of("open notepad")[0] == "open_app")
    check("a bare 'run a benchmark' is not taken by the model lab",
          name_of("run a benchmark")[0] != "model_lab_bench")


def t_a_model_for_this_machine():
    for said in ("recommend a model for my pc", "recommend a model for my graphics card",
                 "suggest a model for this computer"):
        n, f = name_of(said)
        check(f"{said!r} asks which models fit the cards",
              n == "model_lab_fit" and f.get("cards_only") is True, f"{n} {f}")
    n, f = name_of("find a model for coding")
    check("'find a model for coding' still searches the catalogue",
          n == "model_lab_search" and f.get("query") == "coding", f"{n} {f}")


if __name__ == "__main__":
    for fn in (t_run_a_benchmark_on_a_model, t_a_model_for_this_machine):
        print(f"\n--- {fn.__name__} ---")
        fn()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + "; ".join(FAILED))
    sys.exit(1 if FAILED else 0)
