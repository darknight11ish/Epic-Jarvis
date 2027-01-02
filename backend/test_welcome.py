"""The welcome setup: ask to scan, scan every Windows card, ask, presets as
jobs, downloads, each job's own tests, and checking the results.

    python3 test_welcome.py

Pins `jarvis_welcome.py`, the real coding pack in `jarvis_bench.py`
(`CODING_REAL_TASKS`), the Coding job's tests in `jarvis_model_test.py`, the
route wiring through `jarvis_setup.install()` and the chat doors in
`jarvis_quick.py`. The owner's five picks, 2026-12-26.

Everything runs in a temporary settings folder with stand-in cards, stand-in
cards and stand-in search results; no model is loaded, nothing is downloaded,
nothing is searched and nothing of the owner's is read.
"""
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_welcome.py", "jarvis_bench.py", "jarvis_model_test.py",
                "jarvis_setup.py", "jarvis_quick.py")
sys.path.append(str(HERE / "rebuilt"))

TMP = Path(tempfile.mkdtemp(prefix="jarvis-welcome-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_FRAMEWORK_TOML"] = str(TMP / "jarvis-framework.toml")

import jarvis_welcome as W  # noqa: E402
import jarvis_bench as B  # noqa: E402
import jarvis_model_test as T  # noqa: E402

W._config_dir = lambda: TMP          # never the owner's folder

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def reset():
    for name in (W.STATE_NAME, W.JOBS_NAME):
        try:
            (TMP / name).unlink()
        except FileNotFoundError:
            pass
    W._reset_for_tests()


DISKS = [{"drive": "C:\\", "free_gb": 400.0, "total_gb": 1000.0, "models_here": True}]
NV12 = {"name": "NVIDIA GeForce RTX 3060", "vendor": "nvidia", "total_gib": 12.0,
        "monitor": True, "route": "CUDA"}
NV8 = {"name": "NVIDIA GeForce RTX 2070", "vendor": "nvidia", "total_gib": 8.0,
       "monitor": False, "route": "CUDA"}
AMD16 = {"name": "AMD Radeon RX 7800 XT", "vendor": "amd", "total_gib": 16.0,
         "monitor": True, "route": ""}
IGPU = {"name": "Intel(R) UHD Graphics 770", "vendor": "intel", "total_gib": 2.0,
        "monitor": False, "route": ""}
ARC = {"name": "Intel(R) Arc(TM) A770", "vendor": "intel", "total_gib": 16.0,
       "monitor": True, "route": ""}

# --------------------------------------------------------------------------
print("\n-- the scan reads every Windows card --")
hw = W.summarise([NV12, IGPU], 32.0, "a processor", DISKS)
check("an NVIDIA card is usable and tested", hw["cards"][0]["usable"] and hw["cards"][0]["tested"])
check("the processor's own Intel graphics is listed, not planned for",
      not hw["cards"][1]["usable"] and "processor's own graphics" in hw["cards"][1]["why_not"])
check("room on the monitor card leaves the gap and the desktop's share",
      abs(hw["largest_room_gib"] - (12.0 - W.GAP_GIB - W.DESKTOP_GIB)) < 0.01, hw)
amd = W.summarise([AMD16], 16.0, "", DISKS)
check("an AMD card is usable but marked untested, in words",
      amd["cards"][0]["usable"] and not amd["cards"][0]["tested"]
      and "not been tested on an AMD card" in amd["cards"][0]["untested_words"]
      and amd["untested_vendors"] == ["amd"])
arc = W.summarise([ARC], 32.0, "", DISKS)
check("an Intel Arc card is usable, untested", arc["cards"][0]["usable"]
      and arc["untested_vendors"] == ["intel"])
none = W.summarise([], 16.0, "a processor", DISKS)
check("no card: the processor plan, said to be slow",
      none["usable_count"] == 0 and "processor" in none["words"]
      and none["cpu_room_gib"] == 10.0)
pair = W.summarise([NV12, NV8], 64.0, "", DISKS)
check("two NVIDIA cards pool their room", pair["pool_room_gib"] > pair["largest_room_gib"])
mixed = W.summarise([NV12, AMD16], 64.0, "", DISKS)
check("an NVIDIA and an AMD card are not pooled together", mixed["pool_room_gib"] == 0.0)
check("the free space of the models drive is in the words", "400 GB free on C:\\" in hw["words"])

# --------------------------------------------------------------------------
print("\n-- presets as jobs: the best model that fits --")
pick = W.pick_for_job("everyday", hw, "balanced")
check("12 GB card, balanced: the 9B everyday model on one card",
      pick["model"] == "qwen3.5:9b" and pick["fit"] == "one_card", pick)
check("quality on a pair of cards may use the pooled 26B",
      W.pick_for_job("everyday", pair, "quality")["model"] == "gemma4:26b-a4b-it-qat")
check("speed picks the smallest that fits",
      W.pick_for_job("everyday", hw, "speed")["model"] == "qwen3.5:4b")
cpu_pick = W.pick_for_job("everyday", none, "balanced")
check("no card: a model that runs on the processor", cpu_pick["fit"] == "processor", cpu_pick)
check("an estimate says it is one", "estimated" in W.pick_for_job("coding", hw)["words"])
plan = W.build_plan(hw, {"uses": ["coding", "medical"], "priority": "balanced",
                         "download": "everything"})
jobs = {j["job"]: j for j in plan["jobs"]}
check("everyday is always in the plan", "everyday" in jobs)
check("medical too big for one 12 GB card falls back to the everyday model",
      jobs["medical"]["model"] == jobs["everyday"]["model"]
      and jobs["medical"].get("shares") == "everyday")
check("uncensored names its opt-in", "opt-in" in W.pick_for_job("uncensored", hw)["words"])

# --------------------------------------------------------------------------
print("\n-- what to download, all three choices --")
dl = W.download_list(plan["jobs"], {"download": "everyday_only"}, hw)
check("everyday only: one model now, the rest later",
      [r["model"] for r in dl["now"]] == ["qwen3.5:9b"] and dl["later"], dl)
dl = W.download_list(plan["jobs"], {"download": "everything"}, hw)
check("everything: every distinct model, once",
      len(dl["now"]) == len({j["model"] for j in plan["jobs"]}), dl)
dl = W.download_list(plan["jobs"], {"download": "disk_limit", "limit_gb": 8}, hw)
check("a disk limit keeps the total under it", dl["now_gb"] <= 8 and dl["later"], dl)
tiny = W.summarise([NV12], 32.0, "", [{"drive": "C:\\", "free_gb": 12.0,
                                         "total_gb": 100.0, "models_here": True}])
dl = W.download_list(plan["jobs"], {"download": "everything"}, tiny)
check("nothing is suggested that would leave under 25 GB free", not dl["now"], dl)
import jarvis_storage  # noqa: E402
check("the plan keeps the same space free that every download is held to",
      W.DISK_RESERVE_GB == jarvis_storage.MIN_FREE_AFTER_DOWNLOAD / 1e9)

# --------------------------------------------------------------------------
print("\n-- the flow: nothing is read before the yes --")
reset()
W.scan = lambda **k: dict(W.summarise([NV12], 32.0, "cpu", DISKS), at=1)
v = W.view()
check("a new PC is offered the setup, with the scan question first",
      v["offer"] and v["step"] == "offer" and v["questions"][0]["id"] == "scan")
code, out = W.start_scan(None)
check("no yes: nothing is read", code == 200 and not out["scanned"] and not W.view()["scan"])
code, out = W.start_scan(True)
check("yes: scanned, then the questions after the scan",
      out["scanned"] and [q["id"] for q in out["questions"]]
      == ["uses", "priority", "keep_loaded", "download", "testing"], out)
check("keeping the model loaded is the default, and offered first",
      W.view()["settings"]["keep_loaded"] == "keep"
      and W.LOADED_QUESTION["options"][0]["id"] == "keep")
code, out = W.answer({"uses": ["coding", "pictures"], "priority": "balanced",
                      "download": "everyday_only", "testing": "quick"})
check("the answers build a plan and save no preset",
      code == 200 and out["plan"]["jobs"] and not W.job_presets()["jobs"])
code, out = W.accept({})
check("accept needs confirm", code == 400)
code, out = W.accept({"confirm": True})
check("accept saves the presets as jobs in job-presets.json",
      code == 200 and (TMP / W.JOBS_NAME).exists()
      and {j["job"] for j in W.job_presets()["jobs"]} == {"everyday", "coding", "pictures"})
check("after saving, the setup is no longer offered", not W.view()["offer"])

# --------------------------------------------------------------------------
print("\n-- downloads go one at a time through the download card --")
calls = []
code, out = W.start_downloads({"confirm": True}, install=lambda r: calls.append(r) or {"ok": True},
                              installed=lambda r: False, spawn=False)
check("everyday only downloads the everyday model", calls == ["qwen3.5:9b"], calls)
check("its status is kept", W.view()["downloads"]["qwen3.5:9b"]["status"] == "downloaded")
code, out = W.start_downloads({}, spawn=False)
check("downloads need confirm", code == 400)

# --------------------------------------------------------------------------
print("\n-- each job gets its own tests --")
check("Coding's quick check runs the real coding pack",
      W.tests_for("coding", "quick") == ["speed", "coding_real"])
check("Pictures is never judged on code",
      not any("coding" in t for t in W.tests_for("pictures", "everything")))
check("everything: every test of the job", set(W.tests_for("coding", "everything"))
      >= {"speed", "coding_real", "coding", "tools"})
check("speed only is speed only", W.tests_for("medical", "speed_only") == ["speed"])
plans = W.test_plans([{"job": "coding", "model": "c:7b"}, {"job": "pictures", "model": "v:8b"},
                      {"job": "everyday", "model": "c:7b"}], "quick")
by = {p["models"][0]: p for p in plans}
check("one plan per model, with only its jobs' tests",
      set(by) == {"c:7b", "v:8b"} and "coding_real" in by["c:7b"]["tests"]
      and "pictures" in by["v:8b"]["tests"] and "coding_real" not in by["v:8b"]["tests"], plans)
ran = []
code, out = W.start_tests({"confirm": True}, starter=lambda p: ran.append(p) or "ran",
                          spawn=False)
check("an NVIDIA PC tests through jarvis_model_test, one model at a time",
      code == 200 and len(ran) == len({j["model"] for j in W.job_presets()["jobs"]}), out)

# --------------------------------------------------------------------------
print("\n-- the real coding pack is coding-specific and really checks --")
check("eight tasks, none of the small six", len(B.CODING_REAL_TASKS) == 8
      and not {t["id"] for t in B.CODING_REAL_TASKS} & {t["id"] for t in B.CODING_TASKS})
check("it is not one of the five suites, so the promotion bar is unchanged",
      "coding_real" not in B.SUITE_KEYS and "coding_real" in B.EXTRA_SCORE_SUITES
      and any(s["id"] == "coding_real" for s in B.EXTRA_SUITES))
check("the Coding job runs it first", T.JOBS["coding"][1][0] == "coding_real")
median_task = next(t for t in B.CODING_REAL_TASKS if t["id"] == "fix_median")
job = dict(median_task, helpers=B.CODING_REAL_HELPERS)
good = ("```python\ndef median(values):\n    if not values:\n        raise ValueError()\n"
        "    v = sorted(values)\n    n = len(v); m = n // 2\n"
        "    return v[m] if n % 2 else (v[m - 1] + v[m]) / 2\n```")
buggy = ("```python\ndef median(values):\n    values.sort()\n    middle = len(values) // 2\n"
         "    return values[middle]\n```")
check("a correct fix passes", B.run_coding_answer(good, job)[0])
check("the original bug still fails", not B.run_coding_answer(buggy, job)[0])

def fake_generate(base, model, prompt, **k):
    return {"response": good if "median" in prompt else "no code", "done_reason": "stop"}

real_gen = B._generate
B._generate = fake_generate
# The owner's card before model-written code runs: test_batch1_coding_card.py.
B._may_run_code = lambda model, gate=None: True
got = B.run_one_suite("coding_real", "http://127.0.0.1:1", "m", 16384,
                      identity={"capabilities": ["completion"]})
B._generate = real_gen
check("the pack runs as a suite and scores what passed",
      got["suite"] == "coding_real" and got["ok"] and got["items"] == 8
      and got["items_passed"] == 1, got)

# --------------------------------------------------------------------------
print("\n-- checking against what others measured, only after asking --")
store = B.ScoreLog(TMP / "scores.jsonl")
store.append({"kind": "bench-suite", "run": "r1", "model": "qwen3.5:9b", "suite": "speed",
              "decode_tps": 12.0, "on_card_percent": 70, "ctx": 16384, "ok": True,
              "measured_on": "this_pc", "driver_version": "551.86"})
code, out = W.check(store=store)
check("the check names the spill and offers a lookup with a question",
      any("30%" in n for n in out["notes"]) and out["lookups"] and out["question"], out)
words = W.lookup_words("qwen3.5:9b", W._state()["scan"])
check("the search words hold only the model's and the card's names",
      words == "qwen3.5:9b NVIDIA GeForce RTX 3060 tokens per second ollama", words)
results = [{"title": "RTX 3060 qwen3.5 9b", "snippet": "I get 45 tokens/s on my 3060"},
           {"title": "bench", "snippet": "around 50 tok/s with q4"},
           {"title": "other", "snippet": "price 300 dollars"}]
check("expected speed is read only from numbers next to tokens a second",
      W.expected_from(results) == 47.5)
check("one number is not enough", W.expected_from(results[:1]) is None)
check("a big difference is called one", W.compare(12.0, 47.5)["verdict"] == "big_low"
      and W.compare(45, 47.5)["verdict"] == "close")
code, out = W.lookup({"confirm": True}, gate=lambda a, d, p: {"allowed": False},
                     search=lambda w: results, store=store)
check("a denied search card sends nothing", out["found"][0]["searched"] is False)
sent = []
code, out = W.lookup({"confirm": True},
                     gate=lambda a, d, p: sent.append((a, d)) or {"allowed": True},
                     search=lambda w: sent.append(w) or results, store=store)
check("the card is search_the_web and shows the exact words",
      sent[0][0] == "search_the_web" and sent[0][1]["query"] == words and sent[1] == words, sent)
check("a big difference offers to look into it", out["offer_diagnose"] and out["question"])
check("the comparison is in words", "much slower than expected" in out["found"][0]["said"])
W.change_settings({"lookup": "never"})
code, out = W.lookup({"confirm": True}, gate=lambda a, d, p: {"allowed": True},
                     search=lambda w: results, store=store)
check("switched off: no lookup", code == 409)
W.change_settings({"lookup": "ask"})

# --------------------------------------------------------------------------
print("\n-- diagnosing and fixing, only on a confirm --")
code, out = W.diagnose(store=store, health=lambda: [])
causes = {f["cause"] for f in out["findings"]}
check("the spill is explained, with fixes Atlas can make", "spill" in causes and any(
    x["id"] in ("lower_window", "smaller_model") for f in out["findings"] for x in f["fixes"]),
      out)
check("diagnosing changes nothing", W.job_preset("everyday")["context"] == 196608)
code, out = W.fix({"job": "everyday", "fix": "lower_window"})
check("a fix needs confirm", code == 400)
code, out = W.fix({"job": "everyday", "fix": "lower_window", "confirm": True})
check("a shorter window is saved, and marked as needing a new test",
      code == 200 and W.job_preset("everyday")["context"] == 98304
      and W.job_preset("everyday")["measured"] is None, out)
code, out = W.fix({"job": "everyday", "fix": "smaller_model", "confirm": True})
check("a smaller model for the job", code == 200
      and W.job_preset("everyday")["model"] == "gemma4:12b-it-qat", out)
amd_diag = W.summarise([AMD16], 16.0, "", DISKS)
s = W._state(); s["scan"] = amd_diag; W._save(s)
code, out = W.diagnose(store=store, health=lambda: [])
check("an untested card gets the Vulkan line to run, never run by Atlas",
      any(x.get("command", "").startswith("[Environment]::SetEnvironmentVariable('OLLAMA_VULKAN'")
          for f in out["findings"] for x in f["fixes"]))

# --------------------------------------------------------------------------
print("\n-- using a job preset --")
code, out = W.apply_job({"job": "coding"}, installed=lambda r: False)
check("a model that is not here is offered for download, never fetched",
      code == 409 and out["needs_download"])
switched = []
code, out = W.apply_job({"job": "coding"}, installed=lambda r: True,
                        switch=lambda ref, why: switched.append(ref) or {"ok": True})
check("an installed model switches through the owner's own click road",
      code == 200 and switched == [W.job_preset("coding")["model"]])

# --------------------------------------------------------------------------
print("\n-- changeable later, in settings and by chat --")
code, out = W.change_settings({"testing": "everything", "download": "disk_limit",
                               "limit_gb": 60, "keep_loaded": "unload_idle"})
check("settings change", code == 200 and out["settings"]["testing"] == "everything"
      and out["settings"]["limit_gb"] == 60.0 and out["settings"]["keep_loaded"] == "unload_idle")
check("the keep-loaded answer is readable by the unloading work",
      W.keep_loaded_choice() == "unload_idle")
check("nonsense changes nothing", W.change_settings({"testing": "lots"})[0] == 400)
code, out = W.restart()
check("starting again asks the scan question and keeps the presets",
      out["question"]["id"] == "scan" and W.job_presets()["jobs"])

import jarvis_quick as Q  # noqa: E402
for said, name, f in (
        ("scan my hardware", "welcome_scan", {}),
        ("run the welcome setup", "welcome_start", {}),
        ("show my job presets", "welcome_show", {}),
        ("set setup testing to speed only", "welcome_settings", {"testing": "speed_only"}),
        ("set setup downloads to a disk limit of 80 gb", "welcome_settings",
         {"download": "disk_limit", "limit_gb": 80}),
        ("set the welcome downloads to everyday only", "welcome_settings",
         {"download": "everyday_only"}),
        ("turn off looking up expected results", "welcome_settings", {"lookup": "never"}),
        ("keep the model loaded", "welcome_settings", {"keep_loaded": "keep"}),
        ("unload the model only for games", "welcome_settings",
         {"keep_loaded": "unload_for_games"})):
    got = Q.match(said)
    check(f"chat: {said!r}", got is not None and got.name == name and got.f == f,
          got)
check("an ordinary app launch still launches", Q.match("run notepad").name == "open_app")
res = Q._run_welcome("welcome_settings", {"testing": "quick"})
check("the chat change answers in words", "Testing: A quick check" in res.reply, res.reply)

# --------------------------------------------------------------------------
print("\n-- wiring: the routes ride on jarvis_setup.install, no patch --")
import jarvis_setup as SU  # noqa: E402
import ast  # noqa: E402
_tree = ast.parse((HERE / "jarvis_setup.py").read_text(encoding="utf-8"))
_install = next((n for n in ast.walk(_tree)
                 if isinstance(n, ast.FunctionDef) and n.name == "install"), None)
check("jarvis_setup.install calls jarvis_welcome.install",
      _install is not None and any(
          isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
          and n.func.attr == "install" and isinstance(n.func.value, ast.Name)
          and n.func.value.id == "jarvis_welcome" for n in ast.walk(_install)))


class Handler:
    def do_GET(self):
        return "old get"

    def do_POST(self):
        return "old post"


line = W.install(Handler, origin_ok=lambda h: True, token_ok=lambda h: False,
                 read_body=lambda h: b"{}")
check("install wires GET and POST", "welcome" in line
      and getattr(Handler.do_POST, "_jarvis_welcome", False))
sent_codes = []
h = Handler()
h.path = "/api/welcome"
h._send = lambda code, body: sent_codes.append(code)
Handler.do_GET(h)
check("a request without the token is refused before anything is read", sent_codes == [401])
h.path = "/api/other"
check("other routes go to the old handler", Handler.do_GET(h) == "old get")
check("the published copy is the same",
      (HERE / "jarvis_welcome.py").read_bytes()
      == (REPO / "jarvis-backend" / "jarvis_welcome.py").read_bytes())

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
