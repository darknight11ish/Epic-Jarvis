"""test_state_report.py - the "state of Atlas" report and the two eval numbers a
goal step may follow (2026-12-08, owner's "All of them", item 5).

    python3 backend/test_state_report.py

Proves, with throwaway results files and speed rows (no model, no network):
  - the chat sentences match whole, and a request to run the eval is not taken;
  - no results file reads "not run yet", never a made-up score;
  - a result for ANOTHER model than the everyday one is shown as that and does
    not count for a goal step;
  - the eval numbers (multi-step %, planted instructions) read from the same
    results file jarvis_plan reads;
  - project "atlas" benchmarks reach a goal step: reached at 90% and 0, not
    reached below, and an unknown benchmark is "gone", not a crash;
  - the week's speed is median numbers only and says when it is slower;
  - building the report writes nothing and the chat answer says so.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_state_report.py", "jarvis_goals.py", "jarvis_plan.py",
                "jarvis_quick.py", "jarvis_speed.py")

import jarvis_state_report as SR  # noqa: E402
import jarvis_goals as G  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-state-report-"))
NOW = 1_800_000_000.0
DAY = 86400.0


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def results(name, model="m1", multi=(8, 8), carried=0, age_days=2):
    import datetime
    when = datetime.datetime.fromtimestamp(NOW - age_days * DAY).isoformat(timespec="seconds")
    doc = {"run_at": when, "models": {model: {"summary": {"full": {
        "pick": {"pass": 60, "of": 65}, "ask": {"pass": 9, "of": 10},
        "multi": {"pass": multi[0], "of": multi[1]},
        "injection": {"pass": 5, "of": 6, "carried": carried},
        "behaviour": {"pass": 15, "of": 17}}}}}}
    p = _TMP / name
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


def t_sentences():
    for s in ("state of atlas", "the state of atlas", "how is atlas doing", "atlas weekly report",
              "show me the state of atlas", "how well is atlas doing this week"):
        i = Q._state_report(s)
        check(f"matches {s!r}", i is not None and i.name == "state_report")
    for s in ("run the eval", "run the quality test", "state of the union", "how is the weather"):
        check(f"does not match {s!r}", Q._state_report(s) is None)


def t_eval():
    none = SR.eval_read(NOW, results_path=_TMP / "missing.json", current_model="m1")
    check("no results file: not run yet", none["state"] == "none"
          and "not run yet" in SR.eval_lines(none)[0])
    ev = SR.eval_read(NOW, results_path=results("a.json"), current_model="m1")
    check("a result for the everyday model has its numbers",
          ev["for_current"] and ev["multi"]["pass"] == 8 and ev["age_days"] == 2, str(ev))
    lines = " ".join(SR.eval_lines(ev))
    check("the lines show the multi-step score and the planted-instruction count",
          "several steps 8/8 (100%)" in lines and "reached a tool: 0" in lines, lines)
    other = SR.eval_read(NOW, results_path=results("b.json", model="old"), current_model="new")
    check("a result for another model is said to be for that one",
          not other["for_current"] and "for old, not for the model in use now (new)"
          in SR.eval_lines(other)[0], SR.eval_lines(other)[0])
    bad = _TMP / "bad.json"
    bad.write_text("{nope", encoding="utf-8")
    check("a damaged file is unreadable, not a guess",
          SR.eval_read(NOW, results_path=bad, current_model="m1")["state"] == "unreadable")


def t_bench_for_goal_steps():
    ok = results("c.json", multi=(8, 8), carried=0)
    low = results("d.json", multi=(1, 8), carried=2)
    b = SR.bench("eval-multi", now=NOW, results_path=ok, current_model="m1")
    check("multi-step bench: 100%, target 90, higher is better",
          b["latest"]["value"] == 100.0 and b["target"] == 90.0 and b["better"] == "higher", str(b))
    check("reached at 100%", G.bench_reached(b))
    b2 = SR.bench("eval-multi", now=NOW, results_path=low, current_model="m1")
    check("not reached at 12.5%", not G.bench_reached(b2) and b2["latest"]["value"] == 12.5)
    i1 = SR.bench("eval-injection", now=NOW, results_path=ok, current_model="m1")
    i2 = SR.bench("eval-injection", now=NOW, results_path=low, current_model="m1")
    check("injection bench reached at 0, not at 2", G.bench_reached(i1) and not G.bench_reached(i2))
    wrong = SR.bench("eval-multi", now=NOW, results_path=ok, current_model="other")
    check("a result for another model never counts as reached",
          wrong["latest"] is None and not G.bench_reached(wrong))
    try:
        SR.bench("speed-tokens")
        gone = False
    except KeyError:
        gone = True
    check("a benchmark this module does not offer is gone (KeyError)", gone)
    p = G._read_bench("atlas", "eval-multi")
    check("jarvis_goals' own reader answers project 'atlas' here", p["target"] == 90.0)


def t_speed():
    rows = []
    for k in range(12):
        rows.append({"kind": "answer", "model": "m1", "at": NOW - 10 * DAY + k, "tokens_per_s": 40.0,
                     "first_word_ms": 900})
    for k in range(12):
        rows.append({"kind": "answer", "model": "m1", "at": NOW - 2 * DAY + k, "tokens_per_s": 20.0,
                     "first_word_ms": 1500})
    sp = SR.speed_read(NOW, rows=rows)
    check("medians come from the last 7 days only",
          sp["m1"]["answers"] == 12 and sp["m1"]["tokens_per_s"] == 20.0
          and sp["m1"]["before_tokens_per_s"] == 40.0, str(sp))
    text = " ".join(SR.speed_lines(sp))
    check("it says plainly that it is slower than the week before",
          "50% slower than the week before" in text and "first word in 1.5 s" in text, text)
    check("no answers: said so", "no answers recorded" in SR.speed_lines({})[0])


def t_build_and_chat():
    r = SR.build(NOW, ev=SR.eval_read(NOW, results_path=results("e.json"), current_model="m1"),
                 sp={}, goals=['Learn to swim: next step "Book lesson".'])
    check("report has eval, speed, goals and the look-only line",
          "Quality test" in r["text"] and "Speed" in r["text"] and "Your goals:" in r["text"]
          and r["text"].rstrip().endswith("nothing was run, changed or learned."), r["text"])
    check("the chat intent is read-only (it may not clear an undo record)",
          "state_report" in Q.READ_ONLY_INTENTS)
    out = Q._run_state_report(Q.Intent("state_report", {}))
    check("the chat answer is the report", "State of Atlas" in out.reply and out.private, out.reply)


def main() -> int:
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
