"""The learner's model call names the window the model already runs at (2026-12-08).

    python3 test_learner_window.py

Why: 22 learning passes "took too long" in two days and nothing was saved
after about 2026-11-29. `jarvis_extract._local_llm` sent no `options.num_ctx`,
so Ollama sized the runner from its own default and reloaded the everyday 26B
smaller each pass - a load that outlasts 60 s. These tests read the REAL
`jarvis-backend/jarvis_extract.py` with the model lane faked out; no network.
"""
import importlib.util, json, sys, types
sys.dont_write_bytecode = True
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "jarvis-backend"
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(BASE))

FAILED = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (f"  {detail}" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


def load(lane_ps, lane_ctx):
    """Import jarvis_extract with a fake lane and a fake urlopen."""
    sys.modules.pop("jarvis_extract", None)
    fake = types.ModuleType("jarvis_power_switch")

    class Lane:
        def __init__(self, url=None): pass
        def ps(self): return lane_ps
        def context_for(self, name, timeout=3.0): return lane_ctx
    fake.EverydayOllama = Lane
    fake._same = lambda a, b: str(a).replace(":latest", "") == str(b).replace(":latest", "")
    sys.modules["jarvis_power_switch"] = fake
    spec = importlib.util.spec_from_file_location("jarvis_extract", BASE / "jarvis_extract.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["jarvis_extract"] = mod
    spec.loader.exec_module(mod)
    seen = {}

    class Resp:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return json.dumps({"response": '{"facts":[]}'}).encode()

    def fake_urlopen(req, timeout=None):
        seen["body"] = json.loads(req.data.decode())
        seen["timeout"] = timeout
        return Resp()
    mod.urllib.request.urlopen = fake_urlopen
    return mod, seen


m, seen = load(["gemma4:26b"], 65536)
m._local_llm("x", model="gemma4:26b")
check("a loaded model is asked at its own window", seen["body"]["options"].get("num_ctx") == 65536, seen)
check("a loaded model keeps the short wait", seen["timeout"] == 60, seen)

m, seen = load([], 65536)
m._local_llm("x", model="gemma4:26b")
check("a model not loaded still names the lane window", seen["body"]["options"].get("num_ctx") == 65536, seen)
check("a model not loaded gets the cold-load wait", seen["timeout"] >= 240, seen)

m, seen = load(None, None)
m._local_llm("x", model="gemma4:26b")
check("nothing known: no num_ctx is invented", "num_ctx" not in seen["body"]["options"], seen)

m, seen = load(["gemma4:26b"], 65536)
m._local_llm("x", model="gemma4:26b", timeout=500)
check("a longer wish is never shortened", seen["timeout"] == 500, seen)

print(f"\n{len(FAILED)} failed" if FAILED else "\nall passed")
sys.exit(1 if FAILED else 0)
