"""test_tool_exam.py - the tool exam's cases are real, and no score slips.

tools/tool_exam.py asks, for a fixed set of made-up requests, which ones a quick
command takes and which tools the model is shown for the rest. This suite runs
it with an empty settings folder and holds it to the floors recorded in
tools/tool_exam_cases.json: a change that makes Atlas find fewer tools, or adds
a known wrong quick answer, fails here. No model is called.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

_SCRATCH = tempfile.TemporaryDirectory(prefix="jarvis-tool-exam-test-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _SCRATCH.name
os.environ["JARVIS_CONFIG_DIR"] = _SCRATCH.name

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE / "rebuilt"))
import _where  # noqa: E402

_where.require_shipped("jarvis_agent.py", "jarvis_quick.py", "jarvis_tool_router.py")
sys.path.append(str(REPO / "tools"))

import jarvis_agent  # noqa: E402
import jarvis_quick  # noqa: E402
import tool_exam  # noqa: E402

PASSED: list = []
FAILED: list = []


def check(name: str, ok: bool, detail: str = "") -> None:
    # The runner's own shape (run_suites.py counts these lines and the summary).
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok or not detail else f": {detail}"))
    (PASSED if ok else FAILED).append(name)


def main() -> int:
    cases = tool_exam.load_cases()
    wrong = tool_exam.problems(cases, jarvis_agent)
    check("every case is well formed and names real tools", not wrong, "; ".join(wrong))

    # The judging itself, on made-up rows: each rule can fail a case.
    case = {"needs": [["a", "b"], ["c"]], "never": ["x"]}
    check("a case passes when every need is shown",
          tool_exam.judge(case, ["b", "c"])["passed"])
    check("a missing need fails it",
          tool_exam.judge(case, ["a"])["missing"] == [["c"]])
    check("a forbidden tool fails it",
          not tool_exam.judge(case, ["a", "c", "x"])["passed"])
    long_list = ["a", "c"] + [f"t{i}" for i in range(tool_exam.DUMP_LIMIT)]
    verdict = tool_exam.judge(case, long_list)
    check("a long list fails it but still counts the tool as visible",
          not verdict["passed"] and verdict["dumped"] and verdict["visible"])

    before = jarvis_agent.tool_routing_mode
    result = tool_exam.run(jarvis_agent, jarvis_quick, cases)
    check("the exam puts the picker setting back",
          jarvis_agent.tool_routing_mode is before)
    again = tool_exam.run(jarvis_agent, jarvis_quick, cases)
    check("the same tree gives the same score twice", again == result)

    floors = tool_exam.load_hard()["floors"]
    for picker in tool_exam.PICKERS:
        passed = result[picker]["passed"]
        check(f"{picker}: at least {floors[picker]} requests pass",
              passed >= floors[picker], f"only {passed} - run tools/tool_exam.py to see the misses")
    check(f"at most {floors['quick_wrong_max']} known wrong quick answers",
          len(result["quick_wrong"]) <= floors["quick_wrong_max"], str(result["quick_wrong"]))

    # A wrong-quick-answer entry that no longer happens must be removed, so the
    # list stays a list of faults that exist.
    listed = sorted(tool_exam.load_hard()["quick_wrong"])
    check("every listed wrong quick answer still happens (remove the fixed ones)",
          listed == result["quick_wrong"], f"listed {listed}, found {result['quick_wrong']}")

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
