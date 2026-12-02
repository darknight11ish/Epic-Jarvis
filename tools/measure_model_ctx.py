#!/usr/bin/env python3
"""Measure one local model at several context sizes: memory spill, speed, and
whether it can still find a fact hidden in a long text.

    py -3 tools\\measure_model_ctx.py --preset general
    py -3 tools\\measure_model_ctx.py --preset everyday
    py -3 tools\\measure_model_ctx.py --all-remaining
    py -3 tools\\measure_model_ctx.py --all-remaining --only coding,fast
    py -3 tools\\measure_model_ctx.py --push-bigger
    py -3 tools\\measure_model_ctx.py --port 11450 --model gemma4:26b-a4b-it-qat --sizes 32768,65536,131072 --restore-ctx 32768

WHY THIS EXISTS. The context window a preset asks for is a trade: a bigger
window remembers more of a long chat, but the model's working memory no longer
fits on the graphics cards, spills into slower system memory, and writes more
slowly. `docs/MODEL-TOPOLOGY.md` holds measured rows for a few sizes (and one
headline, 196,608 tokens on the 26B, that did NOT reproduce). This tool takes
the same three readings at each size you name, so a size is picked from numbers
this PC produced, and a speed-vs-context slider can only offer sizes that were
measured.

WHAT IT READS, for each size, from the local Ollama server's own answers:
  * spill     - `/api/ps`: `size` minus `size_vram`, in GiB (what no longer fits
                on the cards);
  * speed     - the model writes about 200 words; tokens per second is
                `eval_count / eval_duration` from Ollama's own reply;
  * prefill   - how fast the model READS a long text (`prompt_eval_count` over
                `prompt_eval_duration`) - the wait before the first word of a
                long chat;
  * recall    - a filler text about half the window long with one made-up
                access code hidden a third of the way in; the model is asked for
                the code. PASS only if the exact code comes back.

WHAT IT DOES TO THE PC, and puts back. Loading a size replaces the model that is
resident on that port, so the assistant is unavailable while it runs. When it
finishes - and also when it is stopped part-way - it loads the model again at the
size it found resident (or `--restore-ctx`), so the lane is left as it was. It
talks only to 127.0.0.1: a host that is not this PC is refused. Nothing it reads
or writes is sent anywhere else.

A size that fails to load, or times out, is recorded as FAILED with the reason
and the larger sizes are skipped - a failure is never printed as a number.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.request

GIB = 1024 ** 3
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
SECRET = "7342-ALDER"
PRESETS = {
    # port, model, sizes to try, size to put back
    "general": (11450, "gemma4:26b-a4b-it-qat", (32768, 65536, 131072), 32768),
    "everyday": (11436, "qwen3.5:9b", (32768, 98304, 196608), 196608),
}
# The models not measured yet, for --all-remaining: port, model, sizes to try.
# Sizes start at what the preset uses today and climb; each model stops at its
# first failure, so a size the cards cannot hold is a FAILED row, not a crash.
TARGETS = {
    "pictures": (11450, "gemma4:12b-it-qat", (32768, 65536, 131072)),
    "medical": (11450, "medgemma:27b", (32768, 49152, 65536)),
    "uncensored": (11450, "huihui_ai/qwen3-abliterated:30b-a3b-instruct-2507-q4_K_M",
                   (32768, 49152, 65536)),
    "coding": (11450, "qwen3-coder-30b-a3b-ud-q3-k-xl", (32768, 49152, 65536, 98304)),
    "fast": (11436, "qwen3.5:4b", (16384, 32768, 65536)),
}


# For --push-bigger: the models whose measured windows showed no sign of running
# out of room (no spill, or almost none, and writing speed holding), tried at
# the next sizes up. Each model's own card says it handles about 262,144 tokens
# (gemma4:12b 256K; qwen3-coder-30b 262,144; qwen3-30b-a3b-instruct-2507 256K;
# qwen3.5 262,144). MedGemma is left out on purpose: it already spills and slows
# sharply by 65K. Each stops at its first failure, so a size the cards cannot
# hold is a FAILED row.
BIGGER = {
    "pictures": (11450, "gemma4:12b-it-qat", (196608, 262144)),
    "coding": (11450, "qwen3-coder-30b-a3b-ud-q3-k-xl", (131072, 196608, 262144)),
    "uncensored": (11450, "huihui_ai/qwen3-abliterated:30b-a3b-instruct-2507-q4_K_M",
                   (98304, 131072, 196608)),
    "fast": (11436, "qwen3.5:4b", (131072, 196608, 262144)),
    "everyday9b": (11436, "qwen3.5:9b", (262144,)),
}


def _bare(name) -> str:
    """A model name without the ":latest" Ollama adds for itself."""
    x = str(name or "").strip()
    return x[:-7] if x.endswith(":latest") else x


def _call(host: str, port: int, path: str, payload: dict | None = None,
          timeout: float = 120.0) -> dict:
    """One JSON request to the local server. Refuses any host but this PC."""
    if host not in LOCAL_HOSTS:
        raise ValueError(f"refusing host {host!r}: this tool only talks to this PC")
    url = f"http://{host}:{port}{path}"
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace") or "{}")


def _generate(host, port, model, prompt, num_ctx, num_predict, keep_alive="10m",
              timeout=1200.0) -> dict:
    body = {"model": model, "prompt": prompt, "stream": False, "think": False,
            "options": {"num_ctx": num_ctx, "num_predict": num_predict, "temperature": 0}}
    if keep_alive is not None:
        body["keep_alive"] = keep_alive
    return _call(host, port, "/api/generate", body, timeout)


def _resident(host, port, model) -> dict | None:
    for m in _call(host, port, "/api/ps", None, 30).get("models", []):
        if _bare(m.get("name")) == _bare(model) or _bare(m.get("model")) == _bare(model):
            return m
    return None


def filler_with_needle(num_ctx: int, fraction: float = 0.5, depth: float = 0.33) -> str:
    """About ``fraction`` of the window of plain filler lines, one real fact inside.

    Lines are distinct (a counter and a varying reading) so the text cannot be
    squeezed away by repetition. Three characters per token is deliberately
    low-ball; the real count is read back from the server and printed."""
    target_chars = int(num_ctx * fraction * 3)
    lines, size, i = [], 0, 0
    while size < target_chars:
        i += 1
        line = f"Log line {i}: the meter at station {i % 97} read {(i * 7919) % 10007} units."
        lines.append(line)
        size += len(line) + 1
    lines.insert(int(len(lines) * depth), f"NOTE: the vault door code is {SECRET}.")
    return "\n".join(lines) + "\n\nWhat is the vault door code? Answer with the code only."


def measure_size(host, port, model, size, fill=0.5) -> dict:
    """The three readings at one window size. Never raises: a failure is a row."""
    row = {"num_ctx": size, "status": "ok"}
    try:
        t0 = time.time()
        loaded = _generate(host, port, model, "Say OK.", size, 8)
        row["load_seconds"] = round((loaded.get("load_duration") or 0) / 1e9
                                    or time.time() - t0, 1)
        ps = _resident(host, port, model)
        if ps:
            total, vram = ps.get("size", 0), ps.get("size_vram", 0)
            row["resident_gib"] = round(total / GIB, 3)
            row["spill_gib"] = round(max(total - vram, 0) / GIB, 3)
            row["loaded_ctx"] = ps.get("context_length")
        else:
            row["resident_gib"] = row["spill_gib"] = None
        sp = _generate(host, port, model, "Write a numbered list of twenty short facts "
                       "about the sea.", size, 200)
        ev, ed = sp.get("eval_count") or 0, sp.get("eval_duration") or 0
        row["tokens_per_second"] = round(ev / (ed / 1e9), 1) if ed else None
        long_ = _generate(host, port, model, filler_with_needle(size, fill), size, 24)
        pc, pd = long_.get("prompt_eval_count") or 0, long_.get("prompt_eval_duration") or 0
        row["long_prompt_tokens"] = pc
        row["prefill_tokens_per_second"] = round(pc / (pd / 1e9), 0) if pd else None
        row["wait_for_first_word_seconds"] = round(
            ((long_.get("load_duration") or 0) + pd) / 1e9, 1)
        row["recall_ok"] = SECRET in (long_.get("response") or "")
        row["recall_answer"] = (long_.get("response") or "").strip()[:60]
    except (urllib.error.URLError, OSError, ValueError, TimeoutError) as e:
        row["status"] = "FAILED"
        row["reason"] = f"{type(e).__name__}: {e}"[:200]
    return row


def measure_sizes(host, port, model, sizes, fill=0.5, out=print) -> list:
    """Measure each size in order; stop after the first failure. Does not restore."""
    rows = []
    for size in sizes:
        out(f"Measuring {model} at {size:,} tokens ... (this can take minutes)")
        row = measure_size(host, port, model, size, fill)
        rows.append(row)
        out("  " + json.dumps(row))
        if row["status"] != "ok":
            out("  Stopping: larger sizes are skipped after a failure.")
            break
    return rows


def run(host, port, model, sizes, restore_ctx=None, fill=0.5, out=print) -> dict:
    before = None
    try:
        before = _resident(host, port, model)
    except (urllib.error.URLError, OSError, ValueError):
        out(f"Cannot reach the server on port {port}. Is Atlas's model server running?")
        return {"model": model, "port": port, "rows": [], "error": "unreachable"}
    if restore_ctx is None:
        restore_ctx = (before or {}).get("context_length")
    rows = []
    try:
        rows = measure_sizes(host, port, model, sizes, fill, out)
    finally:
        _reload(host, port, model, restore_ctx, out)
    return {"model": model, "port": port, "restore_ctx": restore_ctx, "rows": rows,
            "date": datetime.date.today().isoformat()}


def _reload(host, port, model, ctx, out=print) -> None:
    if ctx:
        out(f"Putting {model} back at {int(ctx):,} tokens ...")
        try:
            _generate(host, port, model, "Say OK.", int(ctx), 1, keep_alive=None,
                      timeout=600.0)
        except (urllib.error.URLError, OSError, ValueError, TimeoutError) as e:
            out(f"  COULD NOT RESTORE ({e}). Re-apply the preset in Atlas.")
    else:
        out(f"No resident size was found for {model}. Re-apply the preset in Atlas.")


def _resident_all(host, port) -> list:
    return _call(host, port, "/api/ps", None, 30).get("models", [])


def _unload(host, port, model) -> None:
    """Ask the server to drop a model from memory now (keep_alive 0)."""
    try:
        _call(host, port, "/api/generate", {"model": model, "keep_alive": 0}, 120)
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        pass


def select_targets(only: str | None, table: dict | None = None) -> dict:
    table = TARGETS if table is None else table
    if not only:
        return dict(table)
    names = [n.strip() for n in only.split(",") if n.strip()]
    bad = [n for n in names if n not in table]
    if bad:
        raise ValueError(f"unknown name(s) {bad}; choose from {sorted(table)}")
    return {n: table[n] for n in names}


def run_sweep(host, targets, fill=0.5, out=print) -> list:
    """Measure every target one after another, then put the lanes back as found.

    Before touching a port it records which models were resident there and at
    what window. Before each target it unloads whatever is resident on that
    port, so the reading is that model alone; after it, it unloads the target.
    A port that does not answer is skipped with a reason; one model failing does
    not stop the next. The originals are reloaded last, also if stopped."""
    originals, results = {}, []
    for port in sorted({t[0] for t in targets.values()}):
        try:
            originals[port] = [(m.get("name") or m.get("model"), m.get("context_length"))
                               for m in _resident_all(host, port)]
        except (urllib.error.URLError, OSError, ValueError):
            originals[port] = None
    try:
        for name, (port, model, sizes) in targets.items():
            if originals[port] is None:
                out(f"[{name}] skipped: nothing is answering on port {port}.")
                results.append({"name": name, "model": model, "port": port, "rows": [],
                                "error": f"nothing answering on port {port}"})
                continue
            out(f"\n=== {name}: {model} (port {port}) ===")
            for m in _resident_all(host, port):
                _unload(host, port, m.get("name") or m.get("model"))
            rows = []
            try:
                rows = measure_sizes(host, port, model, sizes, fill, out)
            finally:
                _unload(host, port, model)
            results.append({"name": name, "model": model, "port": port, "rows": rows,
                            "date": datetime.date.today().isoformat()})
    finally:
        for port, was in originals.items():
            for model, ctx in (was or []):
                _reload(host, port, model, ctx, out)
    return results


def table(result: dict) -> str:
    head = ("window   spill GiB   write tok/s   read tok/s   first-word wait   recall")
    lines = [f"{result['model']} on port {result['port']}", head]
    for r in result["rows"]:
        if r["status"] != "ok":
            lines.append(f"{r['num_ctx']:>7,}  FAILED - {r.get('reason', '')}")
            continue
        recall = "PASS" if r.get("recall_ok") else f"MISSED ({r.get('recall_answer', '')!r})"
        lines.append(f"{r['num_ctx']:>7,}   {r['spill_gib']!s:>8}   "
                     f"{r['tokens_per_second']!s:>10}   {r['prefill_tokens_per_second']!s:>9}   "
                     f"{r['wait_for_first_word_seconds']!s:>10} s   {recall}")
    return "\n".join(lines)


def sweep_table(results: list) -> str:
    parts = []
    for r in results:
        if r.get("error"):
            parts.append(f"{r['model']} on port {r['port']}\n  SKIPPED - {r['error']}")
        else:
            parts.append(table(r))
    return "\n\n".join(parts)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--preset", choices=sorted(PRESETS))
    ap.add_argument("--all-remaining", action="store_true",
                    help="measure every model not measured yet, one after another")
    ap.add_argument("--push-bigger", action="store_true",
                    help="try the models that had room left at bigger windows")
    ap.add_argument("--only", help="with --all-remaining or --push-bigger: comma "
                    "list of names, e.g. coding,fast")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int)
    ap.add_argument("--model")
    ap.add_argument("--sizes", help="comma list, e.g. 32768,65536,131072")
    ap.add_argument("--restore-ctx", type=int)
    ap.add_argument("--fill", type=float, default=0.5, help="share of the window the recall text fills")
    ap.add_argument("--out", help="report file (default: measure-model-ctx-<model>-<date>.txt)")
    a = ap.parse_args(argv)
    if a.host not in LOCAL_HOSTS:
        ap.error("this tool only talks to this PC (127.0.0.1)")
    if a.all_remaining or a.push_bigger:
        try:
            targets = select_targets(a.only, BIGGER if a.push_bigger else None)
        except ValueError as e:
            ap.error(str(e))
        results = run_sweep(a.host, targets, a.fill)
        text = sweep_table(results)
        print("\n" + text)
        tag = "bigger" if a.push_bigger else "sweep"
        path = a.out or f"measure-model-ctx-{tag}-{datetime.date.today().isoformat()}.txt"
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text + "\n\n" + json.dumps(results, indent=2) + "\n")
            print(f"\nFull report: {os.path.abspath(path)}")
        except OSError as e:
            print(f"\n(could not write the report file: {e})")
        ok = all(not r.get("error") and r["rows"] and all(x["status"] == "ok" for x in r["rows"])
                 for r in results)
        return 0 if ok else 1
    port, model, sizes, restore = (a.port, a.model, None, a.restore_ctx)
    if a.preset:
        p = PRESETS[a.preset]
        port, model = port or p[0], model or p[1]
        sizes = p[2]
        restore = restore or p[3]
    if a.sizes:
        sizes = tuple(int(s) for s in a.sizes.split(",") if s.strip())
    if not (port and model and sizes):
        ap.error("give --preset, or --port, --model and --sizes")
    if a.host not in LOCAL_HOSTS:
        ap.error("this tool only talks to this PC (127.0.0.1)")
    result = run(a.host, port, model, sizes, restore, a.fill)
    text = table(result)
    print("\n" + text)
    safe = "".join(c if c.isalnum() else "-" for c in model)
    path = a.out or f"measure-model-ctx-{safe}-{datetime.date.today().isoformat()}.txt"
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text + "\n\n" + json.dumps(result, indent=2) + "\n")
        print(f"\nFull report: {os.path.abspath(path)}")
    except OSError as e:
        print(f"\n(could not write the report file: {e})")
    return 0 if result["rows"] and all(r["status"] == "ok" for r in result["rows"]) else 1


if __name__ == "__main__":
    sys.exit(main())
