"""jarvis_model_test: the "test this model" window sweep (fake Ollama, no GPU).

    python3 test_model_test.py
"""
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_model_test.py", "jarvis_bench.py")
import jarvis_bench as B  # noqa: E402
import jarvis_model_test as T  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def result(decode, long_, pct, ok=True, why=""):
    return {"ok": ok, "why": why, "decode_tps": decode, "long_decode_tps": long_,
            "long_prompt_tokens": 9000, "on_card_percent": pct, "passed": ok}


# ---- the pure part -------------------------------------------------------
check("sizes stop at the trained length and at the asked range",
      T.windows(65536) == [16384, 32768, 49152, 65536]
      and T.windows(None, 32768, 49152) == [32768, 49152]
      and T.windows(8192) == [])
rows = [T.window_row(16384, result(40, 40, 100)), T.window_row(32768, result(39, 36, 96)),
        T.window_row(49152, result(38, 20, 90))]
check("a few percent spill is kept when the speed holds", T.best_window(rows) == 32768)
check("a small spill does not stop the sweep", T.stop_reason(rows[1]) == "")
check("a large spill stops it, and says so",
      "22%" in T.stop_reason(T.window_row(65536, result(10, 8, 78))))
check("an unreadable long chat stops it",
      "not read in full" in T.stop_reason(T.window_row(65536, result(30, None, 100))))
check("a failed size stops it",
      "could not be measured" in T.stop_reason(T.window_row(65536, result(0, 0, None, False, "OOM"))))
check("nothing measured gives no window", T.best_window([]) is None)
words = T.report("m:1", rows, "")
check("the table names speed, split and verdict",
      "32k: empty chat 39, nearly full chat 36; 96% on the cards, 4% in ordinary memory" in words
      and "Verdict: 32k" in words and "Jarvis" not in words, words)


# ---- the sweep stops early -------------------------------------------------
calls = []


def measure(ctx):
    calls.append(ctx)
    return result(40, 40, 100 if ctx < 49152 else 70)


got_rows, got_results, why = T.sweep("m", [16384, 32768, 49152, 65536], measure)
check("a big spill ends the sweep after recording it",
      calls == [16384, 32768, 49152] and len(got_rows) == 3 and "30%" in why, str((calls, why)))


def boom(ctx):
    raise OSError("out of memory")


r2, _, why2 = T.sweep("m", [16384, 32768], boom)
check("an error is a row, not a crash", len(r2) == 1 and not r2[0]["ok"] and why2)


# ---- storing -----------------------------------------------------------------
tmp = Path(tempfile.mkdtemp()) / "s.jsonl"
store = B.ScoreLog(tmp)
res = [result(40, 38, 100), result(39, 36, 96), result(38, 20, 90)]
for x in res:
    x.update(spill_bytes=0, size=1, size_vram=1, repeats=2, seconds=1.0)
T.store_rows("m:1", rows, res, identity={}, choice={"indexes": [0, 1]}, store=store,
             preset_ctx=49152)
saved = store.rows()
check("every size is stored, only the preset's size is not a sweep row",
      len(saved) == 3 and [r["ctx"] for r in saved if not r.get("sweep")] == [49152]
      and saved[0]["long_decode_tps"] == 38, str(saved))
latest = B.latest_scorecards(store=store)
check("compare and recommend see the headline size only",
      latest[("m:1", "speed")]["ctx"] == 49152)
store2 = B.ScoreLog(tmp.with_name("t.jsonl"))
T.store_rows("m:1", rows, res, identity={}, choice={"indexes": [0]}, store=store2)
check("with no preset size, the best window is the headline",
      B.latest_scorecards(store=store2)[("m:1", "speed")]["ctx"] == 32768)
again = T.stored_report(store=store)
check("the table can be read back from the store", "Verdict: 32k" in again, again)


# ---- the whole run, against a fake Ollama --------------------------------------
class Fake:
    def __init__(self):
        self.unloaded, self.warmed, self.loaded = [], [], True
        self.ctx = 0

    def get(self, url, timeout=4.0):
        if url.endswith("/api/version"):
            if ":1145" in url or ":11460" in url:
                raise OSError("nothing there yet")     # the throwaway ports are free
            return {"version": "t"}
        if url.endswith("/api/tags"):
            return {"models": [{"name": "m:1"}]}
        if url.startswith("http://127.0.0.1:11436"):
            return {"models": [{"name": "old:1", "context_length": 16384}]} if self.loaded else {"models": []}
        if url.startswith("http://127.0.0.1:11451") or url.startswith("http://127.0.0.1:11452"):
            pct = 1.0 if self.ctx < 49152 else 0.5
            return {"models": [{"name": "m:1", "size": 1000, "size_vram": int(1000 * pct),
                                "context_length": self.ctx}]}
        return {"models": []}

    def post(self, url, payload, timeout=8.0):
        if payload.get("keep_alive") == 0:
            self.unloaded.append(payload["model"])
            self.loaded = False
            return {}
        if payload.get("keep_alive") == -1:
            self.warmed.append(payload["model"])
            self.loaded = True
            return {}
        self.ctx = (payload.get("options") or {}).get("num_ctx", self.ctx)
        words = len(str(payload.get("prompt", "")).split())
        return {"response": "ok", "eval_count": 100, "eval_duration": 2_000_000_000,
                "prompt_eval_count": int(words * 1.2), "prompt_eval_duration": 1_000_000_000,
                "load_duration": 1_000_000}


class Proc:
    pid = 0

    def poll(self):
        return None

    def terminate(self):
        pass

    def wait(self, timeout=None):
        pass


f = Fake()
smi = lambda: "0, GPU-aaaa, RTX 2060, 12288, 100, 0, 0, Disabled, 500.0\n"
out = T.run("m:1", high=65536, post=f.post, get=f.get,
            show=lambda u, p: {"model_info": {"x.context_length": 131072}},
            smi=smi, spawn=lambda env: Proc(), store=B.ScoreLog(tmp.with_name("r.jsonl")))
if "could not be read" in out["words"]:
    check("fake card text is readable by jarvis_bench", False, out["words"])
check("the sweep ran and stopped at the big spill",
      [r["ctx"] for r in out["rows"]] == [16384, 32768, 49152] and "50%" in out["words"], out["words"])
check("the loaded model was unloaded, then put back",
      "old:1" in f.unloaded and f.warmed == ["old:1"] and f.loaded, str((f.unloaded, f.warmed)))


# ---- one card, never automatic ------------------------------------------------
asked, ran = [], []
T._STATE["run"] = None
T.chat_start("m:1", gate=lambda a, d, p: asked.append(a) or {"allowed": False},
             runner=lambda *a: ran.append(a), spawn=False)
check("a no from the card runs nothing", asked == ["model_test_run"] and not ran
      and "not approved" in T.chat_progress())
T.chat_start("m:1", gate=lambda a, d, p: {"allowed": True}, runner=lambda *a: ran.append(a),
             spawn=False)
check("a yes runs it once", ran == [("m:1", None, None)], str(ran))
held = T.chat_start("m:1", gate=lambda *a: asked.append("x"), busy=lambda: "I am answering",
                    spawn=False)
check("a busy PC is refused before any card", "Nothing was started" in held and "x" not in asked, held)


# ---- the chat wording -----------------------------------------------------------
from jarvis_quick import _awareness_chat as aw  # noqa: E402


def a(text):
    i = aw(" ".join(text.lower().split()), text)
    return (i.name, i.f) if i else None


check("test this model", a("test this model") == ("model_test", {"do": "run", "target": "", "name": ""}), str(a("test this model")))
check("a named model and a range",
      a("test qwen3.5:9b at 16k to 64k") == ("model_test", {"do": "run", "target": "",
                                                          "name": "qwen3.5:9b", "lo": 16384, "hi": 65536}),
      str(a("test qwen3.5:9b at 16k to 64k")))
check("a preset's model", a("can you test the coding model")[1]["target"] == "coding")
check("progress, show and stop",
      a("how is the model test going")[1] == {"do": "progress"}
      and a("show the model test")[1] == {"do": "show"}
      and a("stop the model test")[1] == {"do": "stop"})
check("other sentences are left alone",
      all((a(t) or ("", {}))[0] != "model_test" for t in
          ("test the models", "test the context size of my models", "run a benchmark",
           "test my microphone", "test this")))

# ---- the two copies and the card row ---------------------------------------------
base = HERE.parent / "jarvis-backend"
check("the published copy is the same",
      (base / "jarvis_model_test.py").read_bytes() == (HERE / "jarvis_model_test.py").read_bytes())
check("the card has a gate row and asks first",
      '"model_test_run": ("yes", "local",' in (base / "jarvis_gate.py").read_text(encoding="utf-8")
      and 'model_test_run           = "ask"' in (base / "jarvis-framework.toml").read_text(encoding="utf-8"))

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
