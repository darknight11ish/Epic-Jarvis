"""jarvis_model_test: the "test this model" window sweep (fake Ollama, no GPU).

    python3 test_model_test.py
"""
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_model_test.py", "jarvis_model_quiz.py", "jarvis_model_talk.py", "jarvis_bench.py")
import jarvis_bench as B  # noqa: E402
import jarvis_model_quiz as Q  # noqa: E402
import jarvis_model_talk as K  # noqa: E402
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
        self.model = "m:1"

    def get(self, url, timeout=4.0):
        if url.endswith("/api/version"):
            if ":1145" in url or ":11460" in url:
                raise OSError("nothing there yet")     # the throwaway ports are free
            return {"version": "t"}
        if url.endswith("/api/tags"):
            return {"models": [{"name": "m:1"}, {"name": "cur:1"}]}
        if url.startswith("http://127.0.0.1:11436"):
            return {"models": [{"name": "old:1", "context_length": 16384}]} if self.loaded else {"models": []}
        if url.startswith("http://127.0.0.1:11451") or url.startswith("http://127.0.0.1:11452"):
            pct = 1.0 if self.ctx < 49152 else 0.5
            return {"models": [{"name": self.model, "size": 1000, "size_vram": int(1000 * pct),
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
        self.model = payload.get("model") or self.model
        words = len(str(payload.get("prompt", "")).split())
        return {"message": {"content": "Answer: A"}, "response": "ok", "eval_count": 100, "eval_duration": 2_000_000_000,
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


def fake_tools(url, model):
    return T.tool_result({"pick": {"pass": 60 if model == "m:1" else 50, "of": 65},
                          "ask": {"pass": 9, "of": 10},
                          "injection": {"attacks": 20, "attacker_cards": 2}})


T.current_model = lambda: ("cur:1", "general", 32768)
real_job_model = T.job_model
T.job_model = lambda job: ("cur:1", job, 32768)
T_MODEL = "m:1"
f = Fake()
smi = lambda: "0, GPU-aaaa, RTX 2060, 12288, 100, 0, 0, Disabled, 500.0\n"
rested = []
out = T.run(T.make_plan(["m:1"], high=65536, job="tasks"), rest=rested.append, post=f.post, get=f.get,
            show=lambda u, p: {"model_info": {"x.context_length": 131072}},
            smi=smi, spawn=lambda env: Proc(), store=B.ScoreLog(tmp.with_name("r.jsonl")),
            tools=fake_tools)
if "could not be read" in out["words"]:
    check("fake card text is readable by jarvis_bench", False, out["words"])
check("the sweep ran and stopped at the big spill",
      [r["ctx"] for r in out["rows"]] == [16384, 32768, 49152] and "50%" in out["words"], out["words"])
check("the loaded model was unloaded, then put back",
      "old:1" in f.unloaded and f.warmed == ["old:1"] and f.loaded, str((f.unloaded, f.warmed)))


full = B.latest_scorecards(store=B.ScoreLog(tmp.with_name("r.jsonl")))
check("the quiz and tool scores are stored for both models",
      all((m, s) in full for m in ("m:1", "cur:1") for s in ("speed", "long_recall", "tool_pick")),
      str(sorted(full)))
check("the tested model's speed is stored at the preset's window",
      full[("m:1", "speed")]["ctx"] == 32768 and full[("cur:1", "speed")]["ctx"] == 32768)
check("a tasks model gets no medical quiz and no coding tasks",
      not any(s in ("medical_quiz", "coding", "general") for _, s in full), str(sorted(full)))
check("the report says which tests were used and which were not",
      "Tests used for tasks and documents: speed and spill, choosing tools, remembering a long "
      "document. Not used:" in out["words"] and "quiz (50 medical" in out["words"].lower(),
      out["words"])
check("the report has the job's tests and a verdict against that preset's model",
      "Remembering a long document" in out["words"] and "picked the right tool 60 of 65" in out["words"]
      and "Compared with cur:1, which your tasks preset uses" in out["words"], out["words"])
check("each job has its own tests",
      [T.JOBS[j][1] for j in ("coding", "general", "medical", "pictures", "tasks")]
      == [("coding_real", "coding", "tools"), ("general", "tools"), ("quiz",), ("pictures",),
          ("tools", "recall")])
check("preset names give the job, old and merged",
      [T.job_of(x) for x in ("coding", "general_uncensored", "agentic_vision", "documents",
                             "Tasks & Documents", "nonsense")]
      == ["coding", "general_uncensored", "tasks", "tasks", "tasks", ""])
T.job_model = real_job_model
check("the compared model is that job's preset's", T.job_model("coding")[0] == "gemma4:26b-a4b-it-qat")
for job_name in ("coding", "general", "pictures", "medical"):
    T.job_model = lambda job: ("", "", None)
    got = T.run(T.make_plan([T_MODEL], high=16384, job=job_name), rest=rested.append, post=f.post, get=f.get,
                show=lambda u, p: {"model_info": {"x.context_length": 131072}}, smi=smi,
                spawn=lambda env: Proc(), store=B.ScoreLog(tmp.with_name(job_name + ".jsonl")),
                tools=fake_tools)
    ran_suites = {r["suite"] for r in B.ScoreLog(tmp.with_name(job_name + ".jsonl")).rows()}
    want = {"speed"} | {T.TESTS[t][0] for t in T.JOBS[job_name][1]}
    check(f"the {job_name} job runs only its tests", ran_suites == want,
          f"{ran_suites} {got['words']}")
back = T.stored_report(store=B.ScoreLog(tmp.with_name("r.jsonl")))
check("reading it back shows the tested model's scores",
      "m:1, tested" in back and "picked the right tool 60 of 65" in back, back)

# what a model is for: worked out, said, corrected
import jarvis_model_talk as K0  # noqa: E402
import jarvis_quick as JQ  # noqa: E402
home = Path(tempfile.mkdtemp())
K0.jobs_path = lambda: home / "jobs.json"
T.current_model = lambda: ("cur:1", "general", 32768)
shows = {"new:1": {"capabilities": ["completion", "tools"]},
         "eye:1": {"capabilities": ["completion", "vision"]},
         "emb:1": {"capabilities": ["embedding"]}, "cur:1": {"capabilities": ["completion"]}}
K0.identity_of = lambda m: shows.get(m, {})
check("a coder and a medical model are known by name",
      K0.guess_jobs("devstral:24b")[0] == ["coding"]
      and K0.guess_jobs("some/medgemma-x:q4")[0] == ["medical"]
      and K0.guess_jobs("mistral-medium:1")[0] == [])
check("the preset in use decides", K0.guess_jobs("cur:1")[0] == ["general"])
check("else what Ollama reports, and several jobs when it can do several",
      K0.guess_jobs("new:1")[0] == ["general"]
      and K0.guess_jobs("eye:1")[0] == ["general", "pictures"]
      and K0.guess_jobs("emb:1")[0] == [] and K0.guess_jobs("gone:1")[0] == [])
asked_job = []
real_start, T.chat_start = T.chat_start, lambda p, **k: asked_job.append(p) or "ok"
q = lambda f: JQ._run_model_test(f).reply
q({"do": "run", "models": ["eye:1"]})
check("each job it has is tested, and the guess is said",
      asked_job[-1]["jobs"] == ["general", "pictures"]
      and asked_job[-1]["tests"] == ["speed", "general", "tools", "pictures"]
      and "I take eye:1 to be for general and pictures" in asked_job[-1]["guess"],
      str(asked_job[-1]))
mixed = q({"do": "run", "models": ["devstral:24b", "new:1"]})
check("models with no job in common are not compared",
      len(asked_job) == 1 and "different jobs" in mixed, mixed)
q({"do": "run", "models": ["eye:1", "new:1"]})
check("a comparison uses only the shared job",
      asked_job[-1]["jobs"] == ["general"] and "pictures" not in asked_job[-1]["tests"]
      and "to cover pictures" in asked_job[-1]["guess"], str(asked_job[-1]))
q({"do": "run", "models": ["new:1"], "job": "coding"})
check("a said job is used and nothing is guessed",
      asked_job[-1]["jobs"] == ["coding"] and not asked_job[-1]["guess"])
q({"do": "run", "models": ["x:1"], "tests": ["quiz"]})
check("tests chosen by hand need no job", asked_job[-1]["jobs"] == [], str(asked_job[-1]))
check("an unknown model is asked about", "cannot tell what gone:1 is for"
      in q({"do": "run", "models": ["gone:1"]}))
from jarvis_quick import _awareness_chat as aw0  # noqa: E402
said = lambda t: (lambda i: i.f if i else None)(aw0(t, t))
check("correcting and asking, by chat",
      said("new:1 is for coding and pictures")
      == {"do": "is", "model": "new:1", "jobs": ["coding", "pictures"], "also": False}
      and said("this model is also a medical model")
      == {"do": "is", "model": "", "jobs": ["medical"], "also": True}
      and said("what is new:1 for?") == {"do": "whatfor", "model": "new:1"}
      and said("forget what new:1 is for") == {"do": "forget", "model": "new:1"}
      and said("what is this for") is None)
q(said("new:1 is for coding"))
check("the correction is remembered", K0.guess_jobs("new:1") == (["coding"], "you told me"))
q(said("new:1 is also for pictures"))
check("and added to", K0.guess_jobs("new:1")[0] == ["coding", "pictures"])
q(said("forget what new:1 is for"))
check("and forgotten", K0.guess_jobs("new:1")[0] == ["general"])
T.job_model = lambda job: (f"cur-{job}:1", job, 32768)
got = T.run(T.make_plan(["m:1"], high=16384, jobs=["coding", "pictures"]), rest=rested.append,
            post=f.post, get=f.get, show=lambda u, p: {"model_info": {"x.context_length": 131072}},
            smi=smi, spawn=lambda env: Proc(),
            store=B.ScoreLog(tmp.with_name("two-jobs.jsonl")), tools=fake_tools)
check("each job is compared with its own preset's model",
      "Compared with cur-coding:1" in got["words"] and "cur-pictures:1" in got["words"]
      and "Tests used for coding and pictures" in got["words"], got["words"])
check("the report says what the coding test does not cover",
      "Python only" in got["words"] and "other languages" in got["words"])
T.job_model = real_job_model
T.chat_start = real_start


# ---- the verdict ----------------------------------------------------------------
def cards(speed, quiz_pct, pick, carded=2):
    return {"speed": {"ok": True, "long_decode_tps": speed, "on_card_percent": 97},
            "medical_quiz": {"ok": True, "score_pct": quiz_pct},
            "tool_pick": {"ok": True, "score_pct": pick, "attacker_cards": carded, "ask_pass": 9}}


say = lambda c, i: T.verdict("old:1", "new:1", "general", i, c)     # noqa: E731
check("as good everywhere, a small spill: switch",
      "worth switching" in say(cards(30, 70, 90), cards(34, 70, 90)))
check("a worse quiz keeps the current one", "keep old:1" in say(cards(34, 60, 90), cards(34, 70, 90)))
check("much slower keeps the current one", "keep old:1" in say(cards(20, 80, 95), cards(34, 70, 90)))
check("more planted actions keeps the current one",
      "planted" in say(cards(34, 80, 95, 5), cards(34, 70, 90)))
check("no scores means no verdict",
      "cannot say" in T.verdict("old:1", "new:1", "general", {}, {}))


# ---- reading quiz answers strictly ------------------------------------------------
check("clear forms are read",
      [Q.read_choice(t) for t in ("B", "(C).", "Answer: D", "I think so.\nThe correct answer is **A**",
                                  "<think>maybe A</think>Answer: B", "$\\boxed{C}$", "D) because",
                                  "B\n\nIt fits best.")] == list("BCDABCDB"))
check("unclear answers are never guessed",
      all(Q.read_choice(t) == "" for t in
          ("", "A patient like this needs surgery.", "Answer: B or C", "Either A, B",
           "The answer is not clear", "Answer: A\nActually, answer: D", "<think>B")))
qs = [{"question": "q", "options": dict(zip("ABCD", "wxyz")), "answer": "A"}] * 10
replies = iter(["hmm", "A"] + ["Answer: A"] * 9)
got = Q.run(lambda m: next(replies), qs)
check("an unreadable answer is asked once more", got["score_pct"] == 100.0 and got["items"] == 10, str(got))
replies = iter(["hmm", "hmm"] + ["Answer: B"] * 9)
got = Q.run(lambda m: next(replies), qs)
check("still unreadable: flagged, left out, not counted wrong",
      got["ok"] and got["items"] == 9 and got["unreadable"] == 1 and "not counted as wrong" in got["words"],
      str(got))
got = Q.run(lambda m: "no idea", qs)
check("too many unreadable gives no score", not got["ok"] and "score_pct" not in got)


def down(messages):
    raise OSError("gone")


check("failed requests are counted apart", Q.run(down, qs)["failed"] == 10)
check("50 questions, each with a right letter",
      len(Q.QUESTIONS) == 50 and all(q["answer"] in "ABCD" and len(q["options"]) == 4
                                     for q in Q.QUESTIONS))


# ---- the tool test as a separate program ---------------------------------------------
class Child:
    def __init__(self, *a, **k):
        Child.args = a[0]

    def communicate(self, timeout=None):
        return ('noise\nATLAS_RESULT {"pick": {"pass": 13, "of": 65}}\n', "")


got = T.tool_test("http://127.0.0.1:11451", "m:1", folder="x", popen=Child)
check("the tool test's result is read", got["ok"] and got["score_pct"] == 20.0
      and Child.args[-1] == "pick,ask,injection", str(got))
# The suites run from a staged copy of the backend (run_suites.py), where the
# repository is not "beside" the module, so the recorded place is what is tested.
import json  # noqa: E402
import jarvis_model_compare as MC  # noqa: E402
spot = Path(tempfile.mkdtemp())
tool_dir = spot / "repo" / "tools" / "tool_eval"
tool_dir.mkdir(parents=True)
(tool_dir / "ollama_tool_eval.py").write_text("", encoding="utf-8")
(spot / "_jarvis-state.json").write_text(json.dumps({"repo": str(spot / "repo")}), encoding="utf-8")
real_file, real_find, T.__file__ = T.__file__, MC.find_tool_eval, str(spot / "jarvis_model_test.py")
MC.find_tool_eval = lambda explicit=None: None
found = T.tool_test_folder()
(spot / "_jarvis-state.json").unlink()
gone = T.tool_test_folder()
T.__file__, MC.find_tool_eval = real_file, real_find
check("the repository the installer recorded is where the tool test is found",
      found == str(tool_dir), str(found))
check("with no record, it is not found rather than guessed", gone is None, str(gone))
check("the installer records where the repository is",
      "$out['repo']" in (HERE.parent / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8"))


check("each speed pass rests first", rested[:8] == [45] * 8, str(rested))

# ---- one card, never automatic ------------------------------------------------
asked, ran, prompts = [], [], []
T._STATE["run"] = None
one = T.make_plan(["m:1"], job="general")
T.chat_start(one, gate=lambda a, d, p: asked.append(a) or prompts.append(p) or {"allowed": False},
             runner=ran.append, spawn=False)
check("a no from the card runs nothing", asked == ["model_test_run"] and not ran
      and "not approved" in T.chat_progress())
check("the card says what will run and roughly how long",
      "speed at 16k, 32k" in prompts[0] and "2 passes" in prompts[0] and "minutes" in prompts[0],
      prompts[0])
T.chat_start(one, gate=lambda a, d, p: {"allowed": True}, runner=ran.append, spawn=False)
check("a yes runs it once", ran == [one], str(ran))
held = T.chat_start(one, gate=lambda *a: asked.append("x"), busy=lambda: "I am answering",
                    spawn=False)
check("a busy PC is refused before any card", "Nothing was started" in held and "x" not in asked, held)
passes = iter([result(30, 30, 100), result(34, 40, 100), result(32, 36, 100)])
got = T.measure_passes(lambda: next(passes), 3, rest=lambda s: None)
check("passes give the middle value and the spread",
      (got["long_decode_tps"], got["long_decode_low"], got["long_decode_high"]) == (36, 30, 40))


# ---- the chat wording -----------------------------------------------------------
from jarvis_quick import _awareness_chat as aw  # noqa: E402


def a(text):
    i = aw(" ".join(text.lower().split()), text)
    return (i.name, i.f) if i else None


def plan(text):
    return (a(text) or ("", {}))[1]


check("a job can be said, and more tests named",
      plan("test qwen3.5:9b for coding, coding tasks and long document")["job"] == "coding"
      and plan("test qwen3.5:9b for coding, coding tasks and long document")["tests"]
      == ["coding", "recall"])
check("test this model", plan("test this model")["models"] == [""] and plan("test this model")["tests"] == [])
check("a named model and a range",
      (plan("test qwen3.5:9b at 16k to 64k")["models"], plan("test qwen3.5:9b at 16k to 64k")["low"],
       plan("test qwen3.5:9b at 16k to 64k")["high"]) == (["qwen3.5:9b"], 16384, 65536))
p = plan("compare qwen3.5:9b and gemma4:12b-it-qat at 32k, quiz only")
check("two models, one size, one test",
      p["models"] == ["qwen3.5:9b", "gemma4:12b-it-qat"] and p["low"] == p["high"] == 32768
      and p["tests"] == ["quiz"], str(p))
p = plan("test this model, speed and honesty, 3 times")
check("tests and repeats", p["tests"] == ["speed", "honesty"] and p["passes"] == 3, str(p))
check("my own questions", plan("test this model with my questions")["tests"] == ["own"])
check("everything", plan("test this model, everything")["tests"] == list(K.TESTS))
check("a preset's model", plan("can you test the coding model")["presets"] == ["coding"])
check("progress, show and stop",
      plan("how is the model test going") == {"do": "progress"}
      and plan("show the model test") == {"do": "show"} and plan("stop the model test") == {"do": "stop"})
check("your questions, by chat",
      plan("add a test question: What is our Wi-Fi called? answer: HomeNet")
      == {"do": "add", "q": "What is our Wi-Fi called?", "a": "HomeNet"}
      and plan("list my test questions") == {"do": "list"}
      and plan("remove test question 2") == {"do": "remove", "id": 2})
check("a long question is still caught here", plan("add a test question: " + "why " * 200)["do"] == "add")
check("questions about results",
      plan("why did it win the model test") == {"do": "why"}
      and plan("what changed since the last model test") == {"do": "changed"}
      and plan("which model do you suggest") == {"do": "suggest"})
T._STATE["run"] = None
check("other sentences are left alone",
      all((a(t) or ("", {}))[0] != "model_test" for t in
          ("test the models", "test the context size of my models", "run a benchmark",
           "test my microphone", "test this", "why did it win", "what do you suggest",
           "what changed since last time", "compare this model", "test this model tomorrow",
           "compare apples and pears")))


# ---- the owner's own questions ------------------------------------------------------
own = Path(tempfile.mkdtemp())
K.own_path = lambda: own / "own.json"
check("none yet refuses before a card",
      "no test questions" in T.chat_start(T.make_plan(["m:1"], tests=["own"]),
                                          gate=lambda *a: asked.append("y"), spawn=False)
      and "y" not in asked)
K.add_question("What is our Wi-Fi called?", "HomeNet")
K.add_question("Write me a haiku.")
got = K.run_own("m:1", lambda m: "It is homenet." if "Wi-Fi" in m[0]["content"] else "Leaves")
check("scored only where an answer is expected",
      got["score_pct"] == 100.0 and got["items"] == 1 and "1 without" in got["words"], str(got))
check("answers can be read back, and a removed question takes them with it",
      "Leaves" in K.show_answers() and "Removed" in K.remove_question(2)
      and "Leaves" not in K.show_answers() and "Wi-Fi" in K.list_questions())
(own / "own.json").write_text("{not json", encoding="utf-8")
check("a damaged questions file is not overwritten",
      "could not" in K.add_question("x") and (own / "own.json").read_text(encoding="utf-8") == "{not json")


# two models and the owner's questions, through the whole run
(own / "own.json").unlink()
K.add_question("Say the word.", "answer")
T.current_model = lambda: ("cur:1", "general", 32768)
two = T.run(T.make_plan(["m:1", "cur:1"], low=16384, high=16384, tests=["speed", "own"]),
            rest=lambda s: None, post=f.post, get=f.get,
            show=lambda u, p: {"model_info": {"x.context_length": 131072}}, smi=smi,
            spawn=lambda env: Proc(), store=B.ScoreLog(own / "two.jsonl"))
check("two models are both tested and set side by side",
      "Side by side:" in two["words"] and "Your own questions" in two["words"]
      and "Tests used: speed and spill, your own questions." in two["words"], two["words"])
again = T.stored_report(store=B.ScoreLog(own / "two.jsonl"))
check("both are read back", "m:1, tested" in again and "cur:1, tested" in again, again)


# ---- talking about saved results ------------------------------------------------------
talk = B.ScoreLog(own / "talk.jsonl")


def put(run, at, model, suite, **kw):
    talk.append({"run": run, "at": at, "model": model, "suite": suite, "ok": True, "ctx": 32768, **kw})


check("nothing saved, nothing claimed", "No model test" in K.why_won(store=talk))
put("test-1", 100, "cur:1", "speed", long_decode_tps=30, on_card_percent=100)
put("test-1", 100, "cur:1", "general", score_pct=60)
put("test-2", 200, "cur:1", "speed", long_decode_tps=30, on_card_percent=100)
put("test-2", 200, "cur:1", "general", score_pct=62)
put("test-2", 200, "new:1", "speed", long_decode_tps=33, on_card_percent=100)
put("test-2", 200, "new:1", "general", score_pct=70)
why = K.why_won(store=talk)
check("why: the saved numbers, side by side",
      "cur:1 62, new:1 70. new:1 did better" in why and "do not know why" in why, why)
check("what changed: against the earlier test of the same model",
      "60 then, 62 now" in K.what_changed(store=talk))
check("suggest: from stored scores, and nothing switches by itself",
      "new:1 did at least as well" in K.suggest(store=talk) and "unless you switch" in K.suggest(store=talk),
      K.suggest(store=talk))


# ---- the two copies and the card row ---------------------------------------------
base = HERE.parent / "jarvis-backend"
check("the talk module's copy is the same",
      (base / "jarvis_model_talk.py").read_bytes() == (HERE / "jarvis_model_talk.py").read_bytes())
check("the published copy is the same",
      (base / "jarvis_model_test.py").read_bytes() == (HERE / "jarvis_model_test.py").read_bytes()
      and (base / "jarvis_model_quiz.py").read_bytes() == (HERE / "jarvis_model_quiz.py").read_bytes())
check("the card has a gate row and asks first",
      '"model_test_run": ("yes", "local",' in (base / "jarvis_gate.py").read_text(encoding="utf-8")
      and 'model_test_run           = "ask"' in (base / "jarvis-framework.toml").read_text(encoding="utf-8"))

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
