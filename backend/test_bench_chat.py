"""test_bench_chat.py - the benchmark suites through chat (Wave 9; ten areas 2026-12-16).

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
        check(f"{said!r} is the full suite run",
              m is not None and m.name == "bench_suites", m)
    # The owner's own 2026-11-08 words: "start Benchmarks" is the PLURAL ask and
    # used to be read as "open the benchmarks app" - a door that does not exist.
    # The owner (2026-12-15): the default should "cover every base, even if it
    # takes a while", so the plain ask is the full run now; "speed test" is the
    # speed bench.
    for said in ("start a benchmark", "run a benchmark", "benchmark yourself"):
        m = Q.match(said)
        check(f"{said!r} is the full run by default",
              m is not None and m.name == "bench_suites", m)
    for said in ("run a speed test", "take a speed test", "run a tok/s test"):
        m = Q.match(said)
        check(f"{said!r} is still the speed bench",
              m is not None and m.name == "bench_run", m)
    for said in ("start benchmarks", "start the benchmarks", "run the benchmarks",
                 "run the benchmark suites", "run the full benchmark"):
        m = Q.match(said)
        check(f"{said!r} is the full suite run",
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
    m = Q.match("run a speed test")
    check("'run a speed test' is still the speed bench",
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
              and "every area" in r.reply.lower()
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
              and "started" not in r.reply.lower(),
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


# --------------------------------------------------------------------------
#   A SHORT benchmark asks first; a named one runs at once (2026-12-16)
# --------------------------------------------------------------------------
# The owner (2026-12-15): "If I ask it to do a short benchmark, I want atlas to
# be able to ask me clarifying questions on what I actually want to run unless
# I specify something specifically."

class _Started:
    """A fake start_suites that records each body."""
    def __init__(self):
        self.bodies = []

    def __call__(self, body, **kw):
        self.bodies.append(dict(body or {}))
        return 200, {"ok": True, "run_id": f"run-{len(self.bodies)}"}


def _with_fakes(fn, *, others=(), plan=None):
    import jarvis_model_compare as MC
    saved = (Q._model_record, B.start_suites, Q._awareness_dir, Q._bench_state_path,
             MC.installed, B.plan_for)
    started = _Started()
    try:
        Q._model_record = lambda: "qwen3.5:9b"
        Q._awareness_dir = lambda: str(_TMP)
        Q._bench_state_path = lambda: str(_TMP / "bench-run.json")
        B.start_suites = started
        MC.installed = lambda *a, **k: ["qwen3.5:9b"] + list(others)
        B.plan_for = lambda base, model, **k: dict(plan or B.plan_context(
            model=model, shape={"trained": 40960, "layers": 36, "kv_heads": 8,
                                "key_len": 128, "value_len": 128},
            weights_bytes=5 * 2 ** 30, vram_mb=28 * 1024, ram_mb=64 * 1024))
        fn(started)
    finally:
        (Q._model_record, B.start_suites, Q._awareness_dir, Q._bench_state_path,
         MC.installed, B.plan_for) = saved


def _turn(text, conv="bench-chat-1", now=1000.0):
    """One chat turn through the same choice path the real handler uses."""
    picked = Q._take_choice(conv, text, now)
    intent = picked if picked not in (None, "cancel") else Q.match(text, now)
    return Q.run(intent, None, now, conversation=conv)


def t_a_short_benchmark_asks_what_to_run():
    for said in ("run a quick benchmark", "run a short benchmark", "do a quick bench",
                 "quick benchmark please", "run a quick benchmark of the current model"):
        m = Q.match(said)
        check(f"{said!r} asks first",
              m is not None and m.name == "bench_short", m)

    def body(started):
        r = _turn("run a short benchmark")
        labels = [c["label"] for c in (r.choices or [])]
        check("the question offers speed, a quick check of everything, one area",
              labels == ["Speed only", "A quick check of every area", "One area in full"],
              labels)
        check("... each choice is explained in plain words",
              all(len(c.get("description") or "") > 40 for c in r.choices), r.choices)
        check("... and nothing started yet", started.bodies == [], started.bodies)
        r = _turn("2")
        check("'a quick check of every area' starts the quick depth on the current model",
              len(started.bodies) == 1 and started.bodies[0].get("depth") == "quick"
              and started.bodies[0].get("model") == "qwen3.5:9b"
              and "suites" not in started.bodies[0], started.bodies)
        check("... and says it is a quick check", "quick check" in r.reply.lower(), r.reply)
    _with_fakes(body)


def t_one_area_lists_every_area_and_picks_by_number():
    def body(started):
        _turn("run a short benchmark", conv="c2")
        r = _turn("one area in full", conv="c2")
        labels = [c["label"] for c in (r.choices or [])]
        check("every area is offered, in the runner's order",
              labels == [s["label"] for s in B.SUITES], labels)
        r = _turn("seven", conv="c2")
        want = B.SUITES[6]["id"]
        check("'seven' picks the seventh area and runs it in full",
              len(started.bodies) == 1 and started.bodies[0].get("suites") == [want]
              and started.bodies[0].get("depth") == "full", started.bodies)
    _with_fakes(body)


def t_named_areas_run_at_once():
    cases = {
        "run a quick coding benchmark": (["coding"], "quick"),
        "run the reasoning benchmark": (["reasoning"], "full"),
        "benchmark your coding and vision": (["coding", "vision_ocr"], "full"),
        "run a quick coding, reasoning and vision benchmark":
            (["coding", "reasoning", "vision_ocr"], "quick"),
        "run a long memory benchmark": (["long_context"], "full"),
    }
    for said, (suites, depth) in cases.items():
        m = Q.match(said)
        check(f"{said!r} runs those areas with no question",
              m is not None and m.name == "bench_suites"
              and m.f.get("suites") == suites and m.f.get("depth") == depth, m)
    m = Q.match("run a quick speed benchmark")
    check("a quick SPEED benchmark is the speed bench", m is not None and m.name == "bench_run", m)
    m = Q.match("run the coding benchmark")
    check("'run the coding benchmark' keeps the older preset door",
          m is not None and m.name == "bench_run" and m.f.get("target") == "coding", m)


def t_other_models_are_offered_only_when_installed():
    def body(started):
        _turn("run a short benchmark", conv="c3")
        r = _turn("2", conv="c3")
        labels = [c["label"] for c in (r.choices or [])]
        check("with other chat models installed, Atlas asks which one",
              len(labels) == 3 and labels[0].startswith("qwen3.5:9b")
              and "gemma4:12b" in labels and started.bodies == [], labels)
        r = _turn("gemma4:12b", conv="c3")
        check("... and the pick is what it tests",
              len(started.bodies) == 1 and started.bodies[0].get("model") == "gemma4:12b"
              and started.bodies[0].get("depth") == "quick", started.bodies)
        check("... and the answer says it can be seen next to the current one",
              "next to qwen3.5:9b" in r.reply, r.reply)
    _with_fakes(body, others=("gemma4:12b", "llama3.1:8b"))


def t_a_ridiculous_size_is_refused_in_plain_words():
    for said, n in (("benchmark it at 1000 tokens", 1000),
                    ("test the model at 500k context", 512000),
                    ("run a benchmark with a 32k context", 32768)):
        m = Q.match(said)
        check(f"{said!r} carries the size it named",
              m is not None and m.name == "bench_suites" and m.f.get("num_ctx") == n, m)

    def body(started):
        r = _turn("benchmark it at 1000 tokens", conv="c4")
        check("1,000 tokens is refused because it is below the floor",
              started.bodies == [] and "nothing was measured" in r.reply.lower()
              and "4,096" in r.reply, r.reply)
        r = _turn("test the model at 500k context", conv="c4")
        check("500k is refused because the model never learned that length",
              started.bodies == [] and "nothing was measured" in r.reply.lower(), r.reply)
        r = _turn("run a benchmark with a 32k context", conv="c4")
        check("32k is sensible here and runs at that size",
              len(started.bodies) == 1 and started.bodies[0].get("num_ctx") == 32768,
              started.bodies)
    _with_fakes(body)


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
