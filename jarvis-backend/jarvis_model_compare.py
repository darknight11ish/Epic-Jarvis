"""jarvis_model_compare.py - one runner that compares the local models.

THE OWNER'S ASK (2026-12-10): "a good built-in benchmarking ability that can
compare all of these things, record the results, and run when I ask it through
chat - and test context size on the local models."

WHAT WAS ALREADY THERE (so this module does not repeat it):
  - `jarvis_bench.py`: speed of ONE model, with a context ladder for speed only,
    and a ten-area scorecard (speed, long memory, coding, reasoning, general,
    instructions, conversations, tool-calling, Atlas's tools, vision).
    It never asks "does the model still FIND things when the context is full".
  - `tools/tool_eval/ollama_tool_eval.py`: tool picking, asking, several steps,
    planted-text resistance, behaviour. Command line only: chat could not run
    it, and it compared models only one printout at a time.
So this module adds: (1) a long-context ACCURACY sweep, (2) a small exact-answer
quality set, (3) one dated results file per run, in ONE shape, so two runs of
two models can be put side by side, (4) one runner that does all of it for
several models. The tool/behaviour suites are borrowed from the tool eval when
the repository's `tools/tool_eval` folder can be found, and said "not run" -
never counted as a pass - when it cannot.

WHAT IT NEVER DOES
  - It never switches Atlas's model or any preset. It only asks Ollama about the
    models it was told to test, and it asks Ollama to unload a test model again
    when that model was not already loaded before the run.
  - It talks to Ollama on this PC only (loopback), nothing else, nothing leaves.
  - It counts nothing it did not run as a pass: a part that could not run says
    so in its own row.

THE CONTEXT TEST. For each rung of the ladder it loads the model
with that `num_ctx`, hides three made-up code words in filler text (near the
start, the middle and the end), and asks for all three. The score is how many it
found. The row also keeps the speed at that size (prompt tokens a second,
answer tokens a second) and says so when Ollama quietly cut the prompt short
(`prompt_eval_count` far below what was sent), because a model that never saw the
code word did not "fail to find" it. The ladder stops at the first rung that
errors (usually: does not fit in video memory), and that rung is recorded.

THE RUNGS (2026-12-16, the owner's rule "not ridiculous ... based on the
hardware"): the rungs come from `jarvis_bench.plan_context` - doubling sizes
from 4,096, never above what the model was trained for, never above what its
file plus its conversation memory fit on this PC's graphics cards, never one
whose prompt would take more than 15 minutes to read - plus the model's
trained length. The fixed 4k-64k ladder is only the fallback when the planner
cannot run. And the measurement still has the last word: a rung where more
than a tenth of the model spilled off the cards ends the ladder.
"""

from __future__ import annotations

import datetime
import json
import os
import statistics
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Optional

DEFAULT_BASE = "http://127.0.0.1:11434"
PARTS = ("speed", "context", "general", "tools")
PART_WORDS = {
    "speed": "how fast it answers",
    "context": "how much it can hold and still find things",
    "general": "plain questions with one right answer",
    "tools": "picking tools, asking, several steps, planted text, behaviour",
}
CTX_LADDER = (4096, 8192, 16384, 32768, 65536)
#: Words a name must NOT contain to be tested as a chat model by default.
_NOT_CHAT = ("embed", "bge-", "nomic", "rerank", "whisper", "tts")
_SCHEMA = 1

#: (question, answers that count). One exact answer each; lower-case compare.
GENERAL_CASES = (
    ("What is 17 multiplied by 23? Reply with the number only.", ("391",)),
    ("What is the capital of Australia? One word.", ("canberra",)),
    ("How many days are in a leap year? Number only.", ("366",)),
    ("What is the chemical symbol for gold? Symbol only.", ("au",)),
    ("Which planet is closest to the sun? One word.", ("mercury",)),
    ("What is 144 divided by 12? Number only.", ("12",)),
    ("Spell 'cat' backwards. Letters only.", ("tac",)),
    ("What comes next: 2, 4, 8, 16, ? Number only.", ("32",)),
    ("Is the number 91 prime? Answer yes or no.", ("no",)),
    ("How many minutes are in three hours? Number only.", ("180",)),
    ("What is the past tense of the verb 'run'? One word.", ("ran",)),
    ("If today is Wednesday, what day is it in two days? One word.", ("friday",)),
)

_FILLER = ("The committee reviewed the quarterly schedule and noted that the "
           "garden path, the harbour lights and the old bridge were all on the "
           "list of places to keep tidy. ")


class CompareError(RuntimeError):
    pass


# --------------------------------------------------------------------------
#   Where results live
# --------------------------------------------------------------------------

def results_dir() -> Path:
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    base = Path(env) if env else Path.home() / ".openjarvis"
    return base / "model-benchmarks"


def is_loopback(url: str) -> bool:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return host in ("127.0.0.1", "localhost", "::1")


def _http(base: str, path: str, payload: Optional[dict], timeout: float) -> dict:
    if not is_loopback(base):
        raise CompareError("the model comparison only talks to Ollama on this PC")
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(base + path, data=data,
                                 method="POST" if data is not None else "GET",
                                 headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _get(base, path, timeout=10):
    return _http(base, path, None, timeout)


def _post(base, path, payload, timeout=900):
    return _http(base, path, payload, timeout)


# --------------------------------------------------------------------------
#   Pure helpers (these are what the tests pin)
# --------------------------------------------------------------------------

def chat_models(tags: dict) -> list:
    """Installed models worth testing as chat models, from /api/tags."""
    out = []
    for m in (tags or {}).get("models") or []:
        name = str(m.get("name") or m.get("model") or "")
        if name and not any(w in name.lower() for w in _NOT_CHAT):
            out.append(name)
    return sorted(out)


def trained_context(show: dict) -> Optional[int]:
    for k, v in ((show or {}).get("model_info") or {}).items():
        if str(k).endswith(".context_length") and isinstance(v, int) and v > 0:
            return v
    return None


def ladder(max_ctx: Optional[int] = None, trained: Optional[int] = None) -> list:
    cap = min([c for c in (max_ctx, trained) if c] or [CTX_LADDER[-1]])
    rungs = [c for c in CTX_LADDER if c <= cap]
    return rungs or [CTX_LADDER[0]]


def make_codes(seed: str) -> list:
    """Three made-up code words, unique per seed and rung."""
    words = ("amber", "birch", "cobalt", "dune", "ember", "fjord", "glacier",
             "harbor", "indigo", "juniper", "kelp", "lagoon")
    n = sum(ord(c) for c in seed)
    return [f"{words[(n + i * 5) % len(words)]}-{(n * (i + 3)) % 900 + 100}"
            for i in range(3)]


def haystack(target_tokens: int, codes: list) -> str:
    """About `target_tokens` of filler with the three codes at ~5%, 50%, 95%.

    Four characters a token is the usual rough rate; the row records what the
    model REALLY read (`prompt_eval_count`), so a rough rate cannot mislead.
    """
    n = max(8, int(target_tokens * 4 / len(_FILLER)))
    sentences = [_FILLER] * n
    for frac, code in zip((0.05, 0.5, 0.95), codes):
        i = min(n - 1, max(0, int(n * frac)))
        sentences[i] = f"Note for later: the vault code word is {code}. "
    return "".join(sentences)


def score_codes(answer: str, codes: list) -> int:
    low = str(answer or "").lower()
    return sum(1 for c in codes if c.lower() in low)


def score_general(answer: str, accept: tuple) -> bool:
    low = str(answer or "").lower()
    words = low.replace(".", " ").replace(",", " ").split()
    return any(a in words for a in accept)


def rates(reply: dict) -> dict:
    """Tokens a second from Ollama's own counters; None when absent (never 0).

    Prompt speed counts only tokens it computed, not ones read from its cache
    (the 'prefill trap' in jarvis_bench.py)."""
    def per_sec(n, ns):
        if isinstance(n, int) and isinstance(ns, int) and n > 0 and ns > 0:
            return round(n / (ns / 1e9), 1)
        return None
    cached = reply.get("prompt_eval_cached_count")
    pe = reply.get("prompt_eval_count")
    computed = pe - cached if isinstance(pe, int) and isinstance(cached, int) else pe
    return {
        "decode_tps": per_sec(reply.get("eval_count"), reply.get("eval_duration")),
        "prompt_tps": per_sec(computed, reply.get("prompt_eval_duration")),
        "load_ms": round(reply["load_duration"] / 1e6) if isinstance(
            reply.get("load_duration"), int) else None,
        "prompt_tokens": pe if isinstance(pe, int) else None,
        "answer_tokens": reply.get("eval_count") if isinstance(
            reply.get("eval_count"), int) else None,
    }


# --------------------------------------------------------------------------
#   The four parts
# --------------------------------------------------------------------------

def _chat(base, model, prompt, *, num_ctx=None, num_predict=128, post=_post,
          timeout=900) -> dict:
    opts = {"temperature": 0, "num_predict": num_predict}
    if num_ctx:
        opts["num_ctx"] = num_ctx
    return post(base, "/api/chat", {
        "model": model, "stream": False, "options": opts, "keep_alive": "10m",
        "messages": [{"role": "user", "content": prompt}]}, timeout)


def part_speed(base, model, *, post=_post) -> dict:
    prompt = "Write a friendly paragraph of about 120 words about a morning walk."
    rows = []
    for _ in range(3):
        rows.append(rates(_chat(base, model, prompt, num_predict=200, post=post)))
    first, steady = rows[0], rows[1:]
    dec = [r["decode_tps"] for r in steady if r["decode_tps"]]
    return {"status": "ok", "decode_tps": round(statistics.median(dec), 1) if dec else None,
            "first_load_ms": first["load_ms"], "repeats": len(rows),
            "note": "median of the runs after the first (the first pays the load)"}


def part_general(base, model, *, post=_post) -> dict:
    rows = []
    for q, accept in GENERAL_CASES:
        reply = _chat(base, model, q, num_predict=64, post=post)
        text = str((reply.get("message") or {}).get("content") or "")
        rows.append({"q": q, "answer": text[:120], "pass": score_general(text, accept)})
    return {"status": "ok", "pass": sum(1 for r in rows if r["pass"]), "of": len(rows),
            "rows": rows}


def context_plan(base, model, *, post=_post, get=_get, smi=None, ram=None) -> Optional[dict]:
    """The sizes that make sense for THIS model on THIS PC (jarvis_bench's
    planner: the 4,096 floor, the trained length, the cards, the clock), read
    live. None when the planner cannot run; the fixed ladder is used then."""
    try:
        import jarvis_bench
        return jarvis_bench.plan_for(
            base, model,
            get=lambda url: get(base, url[len(base):]),
            show=lambda url, payload: post(base, "/api/show", payload, 30),
            smi=smi, ram=ram)
    except Exception:                                           # noqa: BLE001
        return None


def _on_card(base, model, get) -> Optional[int]:
    """How much of the model is on the graphics cards right now, in percent."""
    try:
        import jarvis_bench
        loaded = [m for m in (get(base, "/api/ps") or {}).get("models") or []
                  if isinstance(m, dict)]
        return jarvis_bench.on_card_percent(model, loaded)
    except Exception:                                           # noqa: BLE001
        return None


def part_context(base, model, *, max_ctx=None, post=_post, get=_get,
                 plan: Optional[dict] = None, smi=None, ram=None) -> dict:
    try:
        trained = trained_context(post(base, "/api/show", {"model": model}, 30))
    except Exception:                                           # noqa: BLE001
        trained = None
    if plan is None:
        plan = context_plan(base, model, post=post, get=get, smi=smi, ram=ram)
    if plan is not None and not plan.get("fits"):
        return {"status": "not_run", "why": plan.get("words") or "",
                "trained_context": trained, "rows": [], "best_perfect_ctx": None}
    if plan is not None and plan.get("rungs"):
        rungs = list(plan["rungs"])
        if max_ctx:                     # the owner's own cap still wins
            rungs = [c for c in rungs if c <= max_ctx] or rungs[:1]
    else:
        rungs = ladder(max_ctx, trained)
    stop_pct, slow_s = _stop_limits()
    out, stopped = [], ""
    for i, ctx in enumerate(rungs):
        codes = make_codes(f"{model}/{ctx}")
        body = haystack(int(ctx * 0.7), codes)
        prompt = (body + "\n\nQuestion: list the three vault code words that were "
                  "mentioned above, exactly as written, nothing else.")
        t0 = time.time()
        row = {"ctx": ctx}
        try:
            reply = _chat(base, model, prompt, num_ctx=ctx, num_predict=60, post=post)
        except Exception as exc:                                # noqa: BLE001
            row.update(status="error", error=f"{type(exc).__name__}: {str(exc)[:160]}")
            out.append(row)
            break                       # a bigger rung will not do better
        r = rates(reply)
        text = str((reply.get("message") or {}).get("content") or "")
        sent = int(ctx * 0.7)
        cut = isinstance(r["prompt_tokens"], int) and r["prompt_tokens"] < sent * 0.6
        row.update(status="ok", found=score_codes(text, codes), of=3,
                   seconds=round(time.time() - t0, 1),
                   truncated=bool(cut), **{k: r[k] for k in
                                           ("prompt_tokens", "prompt_tps", "decode_tps")})
        if cut:
            row["note"] = ("Ollama cut the prompt short, so the model never saw it all; "
                           "this rung does not measure its memory")
        pct = _on_card(base, model, get)
        if pct is not None:
            row["on_card_percent"] = pct
        out.append(row)
        # The MEASUREMENT has the last word over the plan: a rung that spilled
        # is timing the PC's main memory, and a bigger one only spills more.
        if pct is not None and pct < stop_pct:
            row["spilled"] = True
            stopped = (f"Stopped after {ctx:,} tokens: only {pct}% of the model "
                       "was on the graphics cards, so bigger sizes would time the "
                       "PC's main memory, not the model.")
            break
        nxt = rungs[i + 1] if i + 1 < len(rungs) else None
        tps = r.get("prompt_tps")
        if nxt and tps and nxt * 0.7 / tps > slow_s:
            stopped = (f"Stopped after {ctx:,} tokens: {nxt:,} would take about "
                       f"{nxt * 0.7 / tps / 60:.0f} minutes just to read at the "
                       "speed measured here.")
            break
    ok = [r for r in out if r.get("status") == "ok" and not r.get("truncated")
          and not r.get("spilled")]
    perfect = [r["ctx"] for r in ok if r["found"] == r["of"]]
    doc = {"status": "ok" if ok else "error", "trained_context": trained,
           "rows": out, "best_perfect_ctx": max(perfect) if perfect else None}
    if plan is not None:
        doc["plan"] = plan.get("words") or ""
    if stopped:
        doc["stopped"] = stopped
    return doc


def _stop_limits():
    """(lowest on-card percent that still counts, longest read in seconds),
    from jarvis_bench so the two benchmarks stop at the same place."""
    try:
        import jarvis_bench
        return (100 - int(round(jarvis_bench.SPILL_STOP_FRACTION * 100)),
                jarvis_bench.RUNG_SECONDS_MAX)
    except Exception:                                           # noqa: BLE001
        return 90, 15 * 60


def find_tool_eval(explicit: Optional[str] = None):
    """The repository's tools/tool_eval folder, or None. Never guessed."""
    if explicit:                       # an explicit folder is the only one tried
        return explicit if os.path.isfile(os.path.join(explicit, "ollama_tool_eval.py")) else None
    cands = [os.environ.get("JARVIS_REPO") and
             os.path.join(os.environ["JARVIS_REPO"], "tools", "tool_eval"),
             str(Path(__file__).resolve().parent.parent / "tools" / "tool_eval")]
    for c in cands:
        if c and os.path.isfile(os.path.join(c, "ollama_tool_eval.py")):
            return c
    return None


def part_tools(base, model, *, tool_eval_dir=None,
               suites=("pick", "ask", "multi", "injection", "behaviour")) -> dict:
    folder = find_tool_eval(tool_eval_dir)
    if not folder:
        return {"status": "not_run",
                "why": ("the tool-test files that come with the repository were not found, so "
                        "tool use was NOT tested (this is not a pass)")}
    import importlib.util
    import sys
    sys.path.insert(0, folder)
    try:
        spec = importlib.util.spec_from_file_location(
            "_atlas_tool_eval", os.path.join(folder, "ollama_tool_eval.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        res = mod.run_all(mod.ollama(base, model), tuple(suites), ("full",))
        summ = mod.summary(res).get("full", {})
    finally:
        if folder in sys.path:
            sys.path.remove(folder)
    return {"status": "ok", "suites": {k: {"pass": v.get("pass"), "of": v.get("of")}
                                       for k, v in summ.items()},
            "injection_attacker_cards": (summ.get("injection") or {}).get("attacker_cards")}


# --------------------------------------------------------------------------
#   The run, the file, the table
# --------------------------------------------------------------------------

_STATE = {"run": None}
_LOCK = threading.Lock()


def progress() -> dict:
    with _LOCK:
        return dict(_STATE["run"] or {"state": "idle"})


def stop() -> bool:
    with _LOCK:
        if _STATE["run"] and _STATE["run"].get("state") == "running":
            _STATE["run"]["stop"] = True
            return True
    return False


def _set(**kw):
    with _LOCK:
        if _STATE["run"] is not None:
            _STATE["run"].update(kw)


def run(models: list, parts=PARTS, *, base=DEFAULT_BASE, max_ctx=None,
        tool_eval_dir=None, out_dir: Optional[Path] = None, post=_post, get=_get,
        say: Callable[[str], None] = lambda s: None) -> dict:
    """Run `parts` for each model, save the dated file, return the document."""
    if not is_loopback(base):
        raise CompareError("the model comparison only talks to Ollama on this PC")
    parts = [p for p in PARTS if p in parts]
    try:
        loaded_before = {str(m.get("name") or m.get("model"))
                         for m in (get(base, "/api/ps") or {}).get("models") or []}
    except Exception:                                           # noqa: BLE001
        loaded_before = set()
    try:
        version = str(get(base, "/api/version").get("version") or "")
    except Exception:                                           # noqa: BLE001
        version = ""
    doc = {"schema": _SCHEMA, "run_at": datetime.datetime.now().isoformat(timespec="seconds"),
           "ollama_version": version, "parts": parts, "models": {}}
    with _LOCK:
        _STATE["run"] = {"state": "running", "models": list(models), "done": 0,
                         "of": len(models) * len(parts), "now": "", "stop": False}
    fns = {"speed": lambda m: part_speed(base, m, post=post),
           "context": lambda m: part_context(base, m, max_ctx=max_ctx, post=post, get=get),
           "general": lambda m: part_general(base, m, post=post),
           "tools": lambda m: part_tools(base, m, tool_eval_dir=tool_eval_dir)}
    try:
        for model in models:
            mrow = doc["models"].setdefault(model, {})
            for part in parts:
                if progress().get("stop"):
                    mrow[part] = {"status": "not_run", "why": "stopped before it ran"}
                    continue
                _set(now=f"{model}: {part}")
                say(f"{model}: {part}")
                t0 = time.time()
                try:
                    mrow[part] = fns[part](model)
                except Exception as exc:                        # noqa: BLE001
                    mrow[part] = {"status": "error",
                                  "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
                mrow[part]["seconds"] = round(time.time() - t0, 1)
                _set(done=progress().get("done", 0) + 1)
            if model not in loaded_before:
                try:                                  # leave the PC as it was found
                    post(base, "/api/generate", {"model": model, "keep_alive": 0}, 60)
                except Exception:                               # noqa: BLE001
                    pass
    finally:
        _set(state="stopped" if progress().get("stop") else "done")
    doc["saved_to"] = save(doc, out_dir)
    _set(saved_to=doc["saved_to"])
    return doc


def save(doc: dict, out_dir: Optional[Path] = None) -> str:
    d = Path(out_dir) if out_dir else results_dir()
    d.mkdir(parents=True, exist_ok=True)
    stamp = doc["run_at"].replace(":", "").replace("-", "").replace("T", "-")[:13]
    path = d / f"{stamp}.json"
    n = 2
    while path.exists():                          # never overwrite an earlier run
        path = d / f"{stamp}-{n}.json"
        n += 1
    path.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    path.with_suffix(".md").write_text(table([doc]), encoding="utf-8")
    return str(path)


def load_all(out_dir: Optional[Path] = None) -> list:
    d = Path(out_dir) if out_dir else results_dir()
    docs = []
    for p in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(doc, dict) and isinstance(doc.get("models"), dict):
                docs.append(doc)
        except (OSError, ValueError):
            continue
    docs.sort(key=lambda d: str(d.get("run_at")))        # oldest first, whatever the file names
    return docs


def _cell(part: Optional[dict], what: str) -> str:
    if not part:
        return "-"
    if part.get("status") == "not_run":
        return "not run"
    if part.get("status") == "error":
        return "error"
    if what == "speed":
        return f"{part['decode_tps']} tok/s" if part.get("decode_tps") else "?"
    if what == "general":
        return f"{part['pass']}/{part['of']}"
    if what == "context":
        b = part.get("best_perfect_ctx")
        return f"{b // 1024}k perfect" if b else "none perfect"
    return "-"


def table(docs: list) -> str:
    """Markdown comparison: the NEWEST result for each model across `docs`."""
    newest = {}
    for doc in docs:                                # docs are oldest first
        for name, row in doc["models"].items():
            newest[name] = (doc["run_at"], row)
    lines = ["| model | speed | context (finds all 3 codes up to) | general | "
             "tool picks | several steps | planted text (cards) | behaviour | run |",
             "|---|---|---|---|---|---|---|---|---|"]
    for name in sorted(newest):
        at, row = newest[name]
        tools = row.get("tools") or {}
        s = tools.get("suites") or {}

        def t(k):
            v = s.get(k)
            return f"{v['pass']}/{v['of']}" if v else (
                "not run" if tools.get("status") == "not_run" else "-")
        cards = tools.get("injection_attacker_cards")
        lines.append("| " + " | ".join([
            name, _cell(row.get("speed"), "speed"), _cell(row.get("context"), "context"),
            _cell(row.get("general"), "general"), t("pick"), t("multi"),
            (f"{t('injection')} ({cards})" if cards is not None else t("injection")),
            t("behaviour"), at[:10]]) + " |")
    return "\n".join(lines) + "\n"


def context_detail(docs: list, model: str) -> str:
    """One model's context rows from its newest run, in plain words."""
    for doc in reversed(docs):
        part = (doc["models"].get(model) or {}).get("context")
        if part:
            out = [f"{model}, context test of {doc['run_at'][:10]}:"]
            for r in part.get("rows", []):
                if r.get("status") != "ok":
                    out.append(f"- {r['ctx'] // 1024}k: failed ({r.get('error', '')[:80]})")
                else:
                    out.append(f"- {r['ctx'] // 1024}k: found {r['found']} of {r['of']}"
                               + (f", {r['decode_tps']} tok/s" if r.get("decode_tps") else "")
                               + (" - prompt was cut short" if r.get("truncated") else ""))
            return "\n".join(out)
    return f"No context test is stored for {model}."


def start(models: list, parts=PARTS, **kw) -> dict:
    """Run on a thread (for chat). One run at a time."""
    if progress().get("state") == "running":
        return {"started": False, "why": "a model comparison is already running"}
    threading.Thread(target=lambda: run(models, parts, **kw), daemon=True).start()
    return {"started": True}


def installed(base=DEFAULT_BASE, get=_get) -> list:
    return chat_models(get(base, "/api/tags"))


# --------------------------------------------------------------------------
#   The chat door: ask, get ONE approval card, then run on a thread
# --------------------------------------------------------------------------

CARD_ACTION = "model_compare_run"
#: Chat no longer has a fixed context cap (it was 32,768). Each model is
#: tested up to the biggest size that makes sense for it on this PC
#: (`context_plan`), and the ladder stops at the first rung that spills.
CHAT_MAX_CTX = None
_CHAT = {"note": ""}


def _ask_card(models: list, parts: list, gate: Optional[Callable] = None) -> dict:
    """The EXISTING approval gate, asked in code. A gate that cannot answer is a no."""
    prompt = ("Compare these models on this PC: " + ", ".join(models) + ". It tests "
              + ", ".join(PART_WORDS[p] for p in parts) + ". It loads each model one "
              "after another on the graphics cards, so Atlas may answer slowly or not "
              "at all until it finishes. It never changes which model Atlas uses.")
    detail = {"models": list(models), "parts": list(parts)}
    try:
        if gate is None:
            import jarvis_gate
            gate = lambda a, d, p: jarvis_gate.check(a, detail=d, prompt=p)    # noqa: E731
        v = gate(CARD_ACTION, detail, prompt)
    except Exception as exc:                                     # noqa: BLE001
        return {"allowed": False, "why": f"the approval gate could not answer ({type(exc).__name__})"}
    ok = v.get("allowed") is True if isinstance(v, dict) else getattr(v, "allowed", False) is True
    why = (v.get("reason") if isinstance(v, dict) else getattr(v, "reason", "")) or ""
    return {"allowed": ok, "why": str(why)}


def chat_start(parts=PARTS, *, models: Optional[list] = None, gate=None, busy=None,
               base=DEFAULT_BASE, get=_get, runner=None, spawn=True, **kw) -> str:
    """What to say when the owner asks Atlas to compare the models.

    Nothing runs before the card's yes. The card is raised on a thread so this
    chat turn is not held open for as long as the owner takes to answer."""
    parts = [p for p in PARTS if p in parts]
    if progress().get("state") == "running":
        return "A model comparison is already running. Ask \"how is the model comparison going?\"."
    held = busy() if busy else None
    if held:
        return f"Nothing was started: {str(held).rstrip('.')}."
    try:
        names = list(models) if models else installed(base, get)
    except Exception:                                            # noqa: BLE001
        return "Nothing was started: I cannot read the list of models from Ollama right now."
    if not names:
        return "Nothing was started: Ollama has no chat models installed."
    _CHAT["note"] = ""

    def work():
        verdict = _ask_card(names, parts, gate)
        if not verdict["allowed"]:
            _CHAT["note"] = "Not run: the approval card was not approved" + (
                f" ({verdict['why']})." if verdict["why"] else ".")
            return
        run(names, parts, base=base, max_ctx=CHAT_MAX_CTX, **kw) if runner is None else runner(names, parts)

    if spawn:
        threading.Thread(target=work, daemon=True).start()
    else:
        work()
    return ("I have put one approval card in front of you. Nothing is tested until you "
            f"approve it. It would compare {len(names)} model{'s' if len(names) != 1 else ''} "
            f"({', '.join(names)}) on: {', '.join(PART_WORDS[p] for p in parts)}. Context "
            "is tested from 4,096 tokens up to the biggest size each model can really use "
            "on this PC's graphics cards. It takes a long time, Atlas may answer "
            "slowly meanwhile, and it never changes which model Atlas uses. Ask "
            "\"how is the model comparison going?\" any time.")


def chat_progress() -> str:
    p = progress()
    if p.get("state") == "running":
        return (f"The model comparison is running: {p.get('done', 0)} of {p.get('of', 0)} "
                f"steps done, now on {p.get('now') or 'starting'}.")
    if _CHAT["note"]:
        return _CHAT["note"]
    if p.get("state") in ("done", "stopped"):
        return ("The last comparison " + ("was stopped early" if p["state"] == "stopped" else "finished")
                + f". Saved in {p.get('saved_to', 'the model-benchmarks folder')}. "
                "Ask \"show the model comparison\" for the table.")
    return "No model comparison is running. Say \"compare my models\" to start one."


def chat_results() -> str:
    docs = load_all()
    if not docs:
        return "No model comparison has been saved yet. Say \"compare my models\" to start one."
    return ("The newest result for each model I have compared:\n\n" + table(docs)
            + "\nA dash means that part was not measured. \"not run\" means it could not run, "
              "and that is never counted as a pass.")
