"""test_bench_chat.py - the five-suite benchmark through chat (Wave 9).

    python -B backend/test_bench_chat.py

THE OWNER'S ASK (2026-11-07): "jarvis to be able to run its own benchmarks for
both quality and speed", and he chose the full scope (speed, coding, general,
tool-calling, vision). `jarvis_bench.py` grew the five-suite runner in Wave 9,
but a runner with no door is not a feature: this suite holds the CHAT door.

WHAT IT PROVES, with fakes (no model is run, no throwaway server is started):

  - the owner's own sentences for the full run route to `bench_suites`, and the
    older speed-bench sentences keep their own intents (no sentence is stolen);
  - the runner calls the REAL `jarvis_bench.start_suites` once, with the model
    it read from the same record the speed bench uses, the lane, owner mode and
    an explicit `may_evict` consent - a run that may pause a live lane must say
    so, and the code never invents the consent;
  - the run id and its kind are written where progress reads them, so
    "how is the benchmark going?" reads `suite_view` (not the speed view) and
    "stop the benchmark" cancels the suite runner;
  - a refusal from the runner is relayed in its own words, never a claim that
    something was measured.

Hermetic: its own temp config dir and a temp bench-state file; only the
`jarvis_bench` functions are replaced, and every replacement is restored.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-bench-chat-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_SCHEDULE_DB"] = str(_TMP / "schedule.db")
_HOME = _TMP / "home"
_HOME.mkdir(parents=True, exist_ok=True)
os.environ["OPENJARVIS_HOME"] = str(_HOME)
os.environ["JARVIS_HOME"] = str(_HOME)

import jarvis_bench as B  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []


def check(name: str, ok: bool, detail=None) -> None:
    if ok:
        PASSED.append(name)
        print(f"ok    {name}")
    else:
        FAILED.append(name)
        print(f"FAIL  {name}" + (f" | {detail!r}" if detail is not None else ""))


def t_the_owner_sentences_route_to_the_full_run():
    for said in ("run the full benchmark",
                 "run all the benchmark suites",
                 "run the benchmark suites",
                 "benchmark your quality and speed",
                 "measure your quality and speed",
                 "start the complete benchmark"):
        m = Q.match(said)
        check(f"{said!r} is the five-suite run",
              m is not None and m.name == "bench_suites", m)
    # The owner's own 2026-11-08 words: "start Benchmarks" is the PLURAL ask and
    # used to be read as "open the benchmarks app" - a door that does not exist.
    for said in ("start a benchmark", "run a benchmark", "benchmark yourself"):
        m = Q.match(said)
        check(f"{said!r} is still the speed bench",
              m is not None and m.name == "bench_run", m)
    for said in ("start benchmarks", "start the benchmarks", "run the benchmarks",
                 "run the benchmark suites", "run the full benchmark"):
        m = Q.match(said)
        check(f"{said!r} is the five-suite run",
              m is not None and m.name == "bench_suites", m)
    # A NAMED benchmark went to the model or to the app launcher before this;
    # it is the speed bench of that preset's model now.
    for said in ("benchmark the coding model", "run the coding benchmark",
                 "start a benchmark on the fast model"):
        m = Q.match(said)
        check(f"{said!r} is a named speed bench",
              m is not None and m.name == "bench_run", m)
    m = Q.match("how do i start a benchmark")
    check("'how do i start a benchmark' is the explanation, not a run",
          m is not None and m.name == "bench_how", m)
    # ... and the older sentences keep their own owner.
    m = Q.match("run a benchmark")
    check("'run a benchmark' is still the speed bench",
          m is not None and m.name == "bench_run", m)
    m = Q.match("how is the benchmark going?")
    check("progress still belongs to bench_progress",
          m is not None and m.name == "bench_progress", m)
    m = Q.match("benchmark history")
    check("history still belongs to bench_history",
          m is not None and m.name == "bench_history", m)


def t_the_run_uses_the_real_suite_runner_with_consent():
    old_model, old_start = Q._model_record, B.start_suites
    old_dir, old_path = Q._awareness_dir, Q._bench_state_path
    seen = {}
    state_file = _TMP / "bench-run.json"

    def fake_start(body, **kw):
        seen["body"] = dict(body or {})
        return 200, {"ok": True, "run_id": "suite-run-1"}

    try:
        Q._model_record = lambda: "qwen3.5:9b"
        Q._awareness_dir = lambda: str(_TMP)
        Q._bench_state_path = lambda: str(state_file)
        B.start_suites = fake_start
        r = Q._run_bench_suites()
        body = seen.get("body") or {}
        check("the chat door calls jarvis_bench.start_suites",
              bool(seen) and callable(fake_start), seen)
        check("... with the model it read, never a guessed one",
              body.get("model") == "qwen3.5:9b", body)
        check("... in owner mode with the explicit may_evict consent",
              body.get("mode") == "owner"
              and isinstance(body.get("confirm"), dict)
              and body["confirm"].get("may_evict") is True, body)
        check("... and the answer says the five suites and the pause rule",
              r is not None and r.intent == "bench_suites"
              and "five-suite" in r.reply.lower()
              and "may pause" in r.reply.lower(), None if r is None else r.reply[:240])
        state = json.loads(state_file.read_text(encoding="utf-8"))
        check("the run id and the SUITE kind are written for progress",
              state.get("run_id") == "suite-run-1" and state.get("kind") == "suites",
              state)
        check("... with no measured number invented in the answer",
              r is not None and "tokens a second" not in r.reply.lower(),
              None if r is None else r.reply[:160])
    finally:
        Q._model_record, Q._awareness_dir, Q._bench_state_path = old_model, old_dir, old_path
        B.start_suites = old_start


def t_progress_and_stop_read_the_suite_runner():
    old_view, old_suite, old_cancel, old_cancel_suite = (
        B.view, B.suite_view, B.cancel, B.cancel_suite)
    old_dir, old_path, old_snapshot = Q._awareness_dir, Q._bench_state_path, Q._bench_progress_snapshot
    state_file = _TMP / "bench-run.json"
    asked = {}
    try:
        Q._awareness_dir = lambda: str(_TMP)
        Q._bench_state_path = lambda: str(state_file)
        state_file.write_text(json.dumps({"run_id": "suite-run-1", "model": "qwen3.5:9b",
                                          "kind": "suites"}), encoding="utf-8")

        def fake_view(run_id):
            asked["speed_view"] = run_id
            return 404, {"error": "wrong runner"}

        def fake_suite_view(run_id):
            asked["suite_view"] = run_id
            return 200, {"state": "running", "step": 2, "of": 5, "kind": "suites"}

        B.view = fake_view
        B.suite_view = fake_suite_view
        r = Q._run_bench_progress()
        check("progress reads suite_view, never the speed view",
              asked.get("suite_view") == "suite-run-1" and "speed_view" not in asked,
              asked)
        check("... and names the step and the model",
              r is not None and "step 2 of 5" in r.reply
              and "qwen3.5:9b" in r.reply, None if r is None else r.reply[:200])

        def fake_cancel(run_id):
            asked["cancel"] = run_id
            return 200, {"ok": True}

        def fake_cancel_suite(run_id):
            asked["cancel_suite"] = run_id
            return 200, {"ok": True, "cancelled": True}

        B.cancel = fake_cancel
        B.cancel_suite = fake_cancel_suite
        r = Q._run_bench_stop()
        check("stop cancels the suite runner",
              asked.get("cancel_suite") == "suite-run-1" and "cancel" not in asked,
              asked)
        check("... and says it was asked to stop", r is not None, None if r is None else r.reply[:160])
    finally:
        (B.view, B.suite_view, B.cancel, B.cancel_suite) = (
            old_view, old_suite, old_cancel, old_cancel_suite)
        Q._awareness_dir, Q._bench_state_path, Q._bench_progress_snapshot = (
            old_dir, old_path, old_snapshot)


def t_a_preset_is_measured_on_its_own_lane():
    for pid, lane in (("general", "pooled"), ("coding", "pooled"),
                      ("fast", "everyday"), ("", "everyday")):
        check(f"preset {pid!r} benchmarks on the {lane} lane",
              Q._bench_lane(pid) == lane, Q._bench_lane(pid))


def t_a_refusal_is_relayed_in_its_own_words():
    old_start, old_model = B.start_suites, Q._model_record
    try:
        Q._model_record = lambda: "qwen3.5:9b"
        B.start_suites = lambda body, **kw: (409, {"error": "an answer is streaming right now"})
        r = Q._run_bench_suites()
        check("a refusal is relayed, and nothing is claimed measured",
              r is not None and r.intent == "bench_suites"
              and "nothing was measured" in r.reply.lower()
              and ("answering" in r.reply.lower()
                   or "streaming" in r.reply.lower())
              and "five-suite" not in r.reply.lower(),
              None if r is None else r.reply[:220])
    finally:
        B.start_suites, Q._model_record = old_start, old_model


def t_the_asking_turn_does_not_refuse_itself():
    import types
    had = sys.modules.get("jarvis_power")
    P = sys.modules["jarvis_power"] = types.ModuleType("jarvis_power")
    asked = []
    try:
        P.in_flight = lambda **kw: asked.append(kw) or None
        B.note_answer_start()
        check("one turn (the one asking) is not a refusal", B.own_turn_hold() is None)
        check("... and its own busy mark is ignored",
              asked and asked[-1].get("include_activity") is False, asked)
        B.note_answer_start()
        check("a second turn still refuses", B.own_turn_hold() == B.ANSWER_STREAMING)
        B.note_answer_end()
        P.in_flight = lambda **kw: "a Live conversation is running"
        check("a Live conversation still refuses",
              "Live conversation" in str(B.own_turn_hold()))
    finally:
        B.note_answer_end()
        if had is None:
            sys.modules.pop("jarvis_power", None)
        else:
            sys.modules["jarvis_power"] = had


def t_the_owner_can_name_the_benchmark_choices_in_chat():
    # 2026-12-16, the owner: "Add to the PR now" - narrower runs from chat.
    cases = {
        "run only the coding suite": ("bench_suites", {"suites": ["coding"]}),
        "run the speed and tool-calling suites":
            ("bench_suites", {"suites": ["speed", "tool_calling"]}),
        "speed test at 32k with 5 repeats":
            ("bench_run", {"num_ctx": 32768, "repeats": 5}),
        "benchmark the coding model with a 40k prompt":
            ("bench_run", {"target": "coding", "prefill_tokens": 40960}),
        "run the coding, general and vision suites at 16k":
            ("bench_suites", {"suites": ["coding", "general", "vision_ocr"],
                              "num_ctx": 16384}),
        "run the benchmark suites with 3 repeats and 128-token answers":
            ("bench_suites", {"repeats": 3, "num_predict": 128}),
    }
    for said, (intent, want) in cases.items():
        m = Q.match(said)
        got = dict(m.f or {}) if m is not None else {}
        check(f"{said!r} is {intent} with {want}",
              m is not None and m.name == intent
              and all(got.get(k) == v for k, v in want.items()), (m and m.name, got))
    for said in ("run a benchmark", "start the benchmark suites", "run the coding benchmark",
                 "benchmark the coding model"):
        m = Q.match(said)
        check(f"{said!r} keeps its old meaning, with no choices added",
              m is not None and not any(k in (m.f or {}) for k in
                                        ("suites", "num_ctx", "repeats", "prefill_tokens")),
              m and (m.name, m.f))
    for said in ("run the unit tests at 8k", "what is the best benchmark for coding",
                 "run the benchmark suites for my cousin"):
        check(f"{said!r} is not read as benchmark choices", Q.bench_options(said) is None,
              Q.bench_options(said))


def t_the_choices_reach_the_runner_and_moved_sizes_are_said():
    old_model, old_start, old_suites = Q._model_record, B.start, B.start_suites
    old_dir, old_path = Q._awareness_dir, Q._bench_state_path
    seen = {}
    try:
        Q._model_record = lambda: "qwen3.5:9b"
        Q._awareness_dir = lambda: str(_TMP)
        Q._bench_state_path = lambda: str(_TMP / "bench-run.json")

        def fake_suites(body, **kw):
            seen["suites"] = dict(body)
            return 200, {"ok": True, "run_id": "r2",
                         "notes": ["a 40,000-token window is not on the measured "
                                   "ladder: using 32,768"]}
        B.start_suites = fake_suites
        r = Q._run_bench_suites({"suites": ["coding", "tool_calling"], "num_ctx": 40000,
                                 "repeats": 5})
        body = seen.get("suites") or {}
        check("the chosen suites, window and repeats are sent to the suite runner",
              body.get("suites") == ["coding", "tool_calling"]
              and body.get("num_ctx") == 40000 and body.get("repeats") == 5, body)
        check("... with the same consent as before",
              body.get("confirm", {}).get("may_evict") is True and body.get("mode") == "owner")
        check("the answer names the suites and says where a size moved",
              "coding and tool-calling suites" in r.reply and "32,768" in r.reply,
              r.reply[:300])

        def fake_start(body, **kw):
            seen["run"] = dict(body)
            return 200, {"ok": True, "run_id": "r3",
                         "notes": ["prefill depth 40960 is not one of the measured "
                                   "depths: using 32768"]}
        B.start = fake_start
        r2 = Q._run_bench_run({"num_ctx": 49152, "prefill_tokens": 40960, "repeats": 5})
        body2 = seen.get("run") or {}
        check("a speed test sends its window, prompt length and repeats",
              body2.get("num_ctx") == 49152 and body2.get("prefill_tokens") == 40960
              and body2.get("repeats") == 5, body2)
        check("... and says where the prompt length moved", "32768" in r2.reply, r2.reply)
    finally:
        Q._model_record, B.start, B.start_suites = old_model, old_start, old_suites
        Q._awareness_dir, Q._bench_state_path = old_dir, old_path


def t_the_apps_choice_sentences_read_back_as_the_same_choices():
    # contract/bench-choices.json: the sentence each app builds from its
    # benchmark choices box, and what this PC must read from it.
    doc = json.loads((HERE.parent / "contract" / "bench-choices.json").read_text(encoding="utf-8"))
    for case in doc["cases"]:
        got = Q.bench_options(case["sentence"])
        if got is not None:
            got.pop("kind", None)
        check(f"{case['sentence']!r} reads back as the box's choices",
              got == case["parsed"], got)
        m = Q.match(case["sentence"])
        check(f"... and {case['sentence']!r} starts the suite runner",
              m is not None and m.name == "bench_suites", m and m.name)
    check("the box offers only sizes the PC measures",
          set(doc["num_ctx"]) - {0} <= set(B.CTX_LADDER)
          and set(doc["prefill_tokens"]) <= set(B.PREFILL_CHOICES)
          and set(doc["num_predict"]) <= set(B.NUM_PREDICT_CHOICES)
          and min(doc["repeats"]) >= B.REPEATS_MIN and max(doc["repeats"]) <= B.REPEATS_MAX)
    check("the box's suites are the PC's suites",
          [x["id"] for x in doc["suites"]] == list(B.SUITE_KEYS))


def t_atlas_describes_the_choices_it_really_reads():
    # The help answer and the feature guide name example sentences; each one
    # must really be read as choices, and both name the Benchmark choices box.
    import jarvis_feature_guide as G
    how = Q._run_bench_how().reply
    guide = G.SELF_FACTS["model_benchmarks"]["sentence"]
    for said in ("run only the coding suite", "run the speed and tool-calling suites",
                 "speed test at 32k with 5 repeats"):
        check(f"the help names {said!r}", said in how, how)
        check(f"... and {said!r} is really read as choices",
              Q.bench_options(said) is not None, Q.bench_options(said))
    check("the help names the Benchmark choices box and where it is",
          "Benchmark choices" in how and "Brain, Model, Measured results" in how, how)
    check("the help says the box only fills the chat box",
          "puts the request in the chat box for you to send" in how, how)
    check("the help says the speed test times long conversations",
          "long conversations" in how, how)
    speed = next(s for s in B.SUITES if s["id"] == "speed")
    check("the speed suite's own words name the long conversations",
          "longer conversations" in speed["words"] and "fresh prompt" in speed["words"],
          speed["words"])
    check("the feature guide names the same choices",
          "run only the coding suite" in guide and "Benchmark choices" in guide, guide)


def main() -> int:
    home = os.environ.get("OPENJARVIS_HOME") or ""
    try:
        same = bool(home) and Path(home).resolve() == _HOME.resolve()
    except OSError:
        same = False
    if not same:
        print("FAIL  the suite's OPENJARVIS_HOME is not its own temp folder")
        return 1
    try:
        for name, fn in list(globals().items()):
            if name.startswith("t_") and callable(fn):
                print(f"--- {name} ---")
                try:
                    fn()
                except Exception as exc:  # pragma: no cover
                    traceback.print_exc()
                    check(f"{name} ran without crashing", False, repr(exc))
    finally:
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
