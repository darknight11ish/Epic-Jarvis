"""Fit, speed, tool test and quality test for each model, on a private Ollama server.
Usage: run_bench.py <out_dir> model@window [model@window ...]"""
import json, os, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = "http://127.0.0.1:11499"
OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)

def api(path, body=None, timeout=1800):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())

def smi():
    return subprocess.run(["nvidia-smi", "--query-gpu=index,memory.used", "--format=csv,noheader"],
                          capture_output=True, text=True).stdout.strip().replace("\n", "; ")

def unload():
    for m in api("/api/ps").get("models", []):
        api("/api/generate", {"model": m["name"], "keep_alive": 0})
    time.sleep(8)

PROSE = "Write a detailed explanation of how a refrigerator works, in plain words."

def fit(model, ctx):
    """Load at the preset's window; report GPU share and words per second (3 runs)."""
    unload()
    t = time.time()
    api("/api/generate", {"model": model, "options": {"num_ctx": ctx}})
    load = time.time() - t
    runs = []
    for _ in range(3):
        r = api("/api/generate", {"model": model, "prompt": PROSE, "stream": False, "think": False,
                                  "options": {"num_ctx": ctx, "num_predict": 160, "temperature": 0}})
        toks, secs = r["eval_count"], r["eval_duration"] / 1e9
        words = len((r.get("response") or "").split())
        runs.append({"tok_s": round(toks / secs, 1), "words_s": round(words / secs, 1),
                     "tokens": toks, "words": words})
    p = api("/api/ps")["models"][0]
    return {"window": ctx, "load_s": round(load, 1), "size_gb": round(p["size"] / 1e9, 1),
            "vram_gb": round(p["size_vram"] / 1e9, 1),
            "gpu_pct": round(100 * p["size_vram"] / p["size"]), "cards_used_mib": smi(), "runs": runs}

# spec = model@presetwindow[,presetwindow]; every model is also loaded at the common 16K window
for spec in sys.argv[2:]:
    model, windows = spec.rsplit("@", 1)
    slug = "".join(c if c.isalnum() else "_" for c in model)
    print("=== MODEL", model, time.strftime("%H:%M:%S"), flush=True)
    fits = []
    for ctx in dict.fromkeys([16384] + [int(w) for w in windows.split(",")]):
        try:
            res = fit(model, ctx)
        except Exception as e:
            res = {"window": ctx, "error": repr(e)}
            if hasattr(e, "read"):
                res["body"] = e.read().decode(errors="replace")[:500]
        fits.append(res)
        print("FIT", json.dumps(res), flush=True)
    json.dump({"model": model, "fits": fits}, open(os.path.join(OUT, "fit-%s.json" % slug), "w"), indent=1)
    if "error" in fits[0]:
        continue
    env = dict(os.environ, BENCH_URL=BASE, PYTHONUTF8="1")
    env.pop("JARVIS_BACKEND", None)  # test with the repository copy, as on Dec 10
    # quality test, then the tool test - both at the 16K window used on Dec 10
    unload()
    with open(os.path.join(OUT, "quality-%s.log" % slug), "w") as log:
        subprocess.run([sys.executable, os.path.join(HERE, "quality_bench.py"), model], env=env, stdout=log, stderr=log)
    print("QUALITY done", time.strftime("%H:%M:%S"), flush=True)
    with open(os.path.join(OUT, "tools-%s.log" % slug), "w", encoding="utf-8") as log:
        code = subprocess.run([sys.executable, os.path.join(HERE, "repo", "tools", "tool_eval", "ollama_tool_eval.py"),
                               "--url", BASE, "--models", model, "--allow-short-context",
                               "--out", os.path.join(OUT, "tools-%s.json" % slug)], env=env, stdout=log, stderr=log).returncode
    print("TOOLS done", code, time.strftime("%H:%M:%S"), flush=True)
unload()
print("ALL DONE", flush=True)
