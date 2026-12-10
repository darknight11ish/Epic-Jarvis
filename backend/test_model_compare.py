"""jarvis_model_compare: the one runner that compares local models (fake Ollama, no GPU).

    python3 test_model_compare.py
"""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_model_compare.py")
import jarvis_model_compare as C  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


# ---- pure helpers ----------------------------------------------------------
check("embedding models are not chat models",
      C.chat_models({"models": [{"name": "b:1"}, {"name": "nomic-embed-text"}, {"name": "a:2"}]}) == ["a:2", "b:1"])
check("trained context is read from model_info",
      C.trained_context({"model_info": {"gemma.context_length": 131072}}) == 131072
      and C.trained_context({}) is None)
check("ladder never exceeds the cap or the trained context",
      C.ladder(None, 16384) == [4096, 8192, 16384] and C.ladder(8192, 131072) == [4096, 8192]
      and C.ladder(1000, None) == [4096])
codes = C.make_codes("m/4096")
check("three different codes, stable per seed", len(set(codes)) == 3 and codes == C.make_codes("m/4096")
      and codes != C.make_codes("m/8192"))
hay = C.haystack(2000, codes)
check("all three codes are in the haystack, in order, spread out",
      all(c in hay for c in codes) and hay.index(codes[0]) < hay.index(codes[1]) < hay.index(codes[2])
      and hay.index(codes[2]) - hay.index(codes[0]) > len(hay) // 3)
check("score counts codes found", C.score_codes(f"{codes[0]} and {codes[2].upper()}", codes) == 2
      and C.score_codes("", codes) == 0)
check("general scoring matches whole answers", C.score_general("The answer is 391.", ("391",))
      and not C.score_general("3910 maybe", ("391",)))
r = C.rates({"eval_count": 100, "eval_duration": 2_000_000_000, "prompt_eval_count": 318,
             "prompt_eval_cached_count": 317, "prompt_eval_duration": 23_000_000, "load_duration": 5_000_000_000})
check("prompt speed counts only computed tokens (no 318x lie)", r["prompt_tps"] == round(1 / 0.023, 1)
      and r["decode_tps"] == 50.0 and r["load_ms"] == 5000)
check("absent counters are None, never 0", C.rates({})["decode_tps"] is None and C.rates({})["prompt_tps"] is None)
check("only this PC's Ollama is ever asked", C.is_loopback("http://127.0.0.1:11434")
      and not C.is_loopback("http://example.com:11434"))
try:
    C.run(["x"], base="http://example.com:11434")
    check("a remote address is refused", False)
except C.CompareError:
    check("a remote address is refused", True)


# ---- a fake Ollama ---------------------------------------------------------
class Fake:
    """Good model: finds codes up to 16k, errors at 32k. Unloads recorded."""
    def __init__(self, truncate_at=None):
        self.unloaded, self.truncate_at = [], truncate_at

    def get(self, base, path, timeout=10):
        if path == "/api/ps":
            return {"models": [{"name": "resident:1"}]}
        if path == "/api/version":
            return {"version": "0.0-test"}
        return {"models": []}

    def post(self, base, path, payload, timeout=900):
        if path == "/api/show":
            return {"model_info": {"x.context_length": 65536}}
        if path == "/api/generate":
            self.unloaded.append(payload["model"])
            return {}
        content = payload["messages"][0]["content"]
        ctx = (payload.get("options") or {}).get("num_ctx")
        if ctx and ctx >= 32768:
            raise OSError("out of memory")
        reply = {"eval_count": 50, "eval_duration": 1_000_000_000, "prompt_eval_count": len(content) // 4,
                 "prompt_eval_duration": 500_000_000, "load_duration": 1_000_000_000}
        if ctx:
            import re
            found = re.findall(r"vault code word is ([a-z]+-\d+)", content)
            if self.truncate_at and ctx >= self.truncate_at:
                found, reply["prompt_eval_count"] = [], 100
            reply["message"] = {"content": " ".join(found)}
        else:
            ans = {"391": "391", "canberra": "Canberra"}
            reply["message"] = {"content": next((v for k, v in ans.items() if k in content or
                                                 k == "canberra" and "Australia" in content), "no idea")}
        return reply


fk = Fake()
out = Path(tempfile.mkdtemp())
doc = C.run(["resident:1", "other:2"], ("speed", "context", "general"), out_dir=out,
            post=fk.post, get=fk.get, tool_eval_dir="/nonexistent")
m = doc["models"]["other:2"]
check("speed part reports a median decode rate", m["speed"]["decode_tps"] == 50.0 and m["speed"]["repeats"] == 3)
rows = m["context"]["rows"]
check("context ladder stops at the first failing rung and records it",
      [r["ctx"] for r in rows] == [4096, 8192, 16384, 32768] and rows[-1]["status"] == "error")
check("every rung that ran found all three codes", all(r["found"] == 3 for r in rows[:3]))
check("best perfect context is 16k", m["context"]["best_perfect_ctx"] == 16384)
check("general quality is counted, wrong answers are not passes",
      m["general"]["of"] == len(C.GENERAL_CASES) and 0 < m["general"]["pass"] < m["general"]["of"])
check("a model that was already loaded is left loaded; others are unloaded again",
      fk.unloaded == ["other:2"], str(fk.unloaded))

# truncated prompt must not be read as 'failed to find'
fk2 = Fake(truncate_at=8192)
d2 = C.run(["t:1"], ("context",), out_dir=out, post=fk2.post, get=fk2.get)
r2 = d2["models"]["t:1"]["context"]["rows"]
check("a cut-short prompt is flagged, and not counted as a perfect rung",
      r2[1]["truncated"] and "cut the prompt" in r2[1]["note"] and d2["models"]["t:1"]["context"]["best_perfect_ctx"] == 4096)

# tools part: not found is 'not run', never a pass
check("tool tests that could not run say so", m.get("tools") is None
      and C.part_tools(C.DEFAULT_BASE, "x", tool_eval_dir="/nonexistent")["status"] == "not_run")

# ---- the files -------------------------------------------------------------
files = sorted(out.glob("*.json"))
check("two runs make two dated files, nothing overwritten", len(files) == 2 and len(list(out.glob("*.md"))) == 2)
check("the saved file is the same document",
      any(json.loads(f.read_text())["models"].keys() == doc["models"].keys() for f in files))
check("progress ends done", C.progress()["state"] == "done")
tbl = C.table(C.load_all(out))
check("the table has one row per model, newest result for each",
      tbl.count("\n| ") >= 3 and "other:2" in tbl and "resident:1" in tbl and "t:1" in tbl and "16k perfect" in tbl, tbl)
check("context detail reads in plain words", "found 3 of 3" in C.context_detail(C.load_all(out), "other:2")
      and "failed" in C.context_detail(C.load_all(out), "other:2"))
check("no stored test is said plainly", "No context test" in C.context_detail([], "zzz"))
check("one run at a time", (lambda: (C._STATE.update(run={"state": "running"}),
                                      C.start(["x"])["started"] is False)[1])())

src = (HERE / "jarvis_model_compare.py").read_text(encoding="utf-8")
check("it never switches a model or preset",
      not any(w in src for w in ("jarvis_presets", "/api/pull", "switch_model", "ollama create")))
check("backend and published base copies are identical",
      (HERE / "jarvis_model_compare.py").read_bytes() == (HERE.parent / "jarvis-backend" / "jarvis_model_compare.py").read_bytes()
      if (HERE.parent / "jarvis-backend" / "jarvis_model_compare.py").exists() else False)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
