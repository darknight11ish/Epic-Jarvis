#!/usr/bin/env python3
"""tool_exam.py - the tool exam: does Atlas SHOW the model the tool a request needs?

WHAT THIS IS. Some requests are answered by Atlas's quick commands
(jarvis_quick.py) with no AI model at all. Every other request goes to the
model, and Atlas has more tools than fit in one turn, so a picker chooses
which ones the model is shown. A tool that is not shown is, in practice, a tool
the model does not know it has. This scores both pickers on everyday requests:

  today  - the picker that runs while `[tools] dynamic_tool_routing` is not "on"
  new    - the in-place router (jarvis_tool_router.py), which is built but off

It calls NO model, opens no socket and runs no tool. It asks the two functions a
real turn uses: `jarvis_quick.match` (would a quick command take this request?)
and `jarvis_agent._fill_offer` (what would the model be shown?), with every
built-in tool allowed so that only the PICKING is measured.

THE CASES come from three files, so nothing is written twice:
  tools/tool_exam_cases.json            note editing, unusual wording, follow-ups
  tools/tool_routing_prompts.json       the 40-prompt router corpus
  tools/tool_eval/jarvis_tool_cases.py  the model test's "right tool" cases

A PICKER IS SCORED only on requests that reach the model. A case passes when
every tool it needs is shown (each need is "any one of these"), no tool it
forbids is shown, and the picker did not give up and show a long list (more than
DUMP_LIMIT tools). A request that needs no tool passes when the picker did not
show a long list.

A WRONG QUICK ANSWER is counted when a quick command that is known to be wrong
for a request still takes it (`quick_wrong` in tools/tool_exam_cases.json).

WHAT IT DOES NOT SAY. Whether a model then calls the right tool: that needs a
model, on the owner's PC (tools/tool_eval/ollama_tool_eval.py and
tools/eval_tool_routing_ab.py). Nor whether every other quick answer is right:
only the listed wrong ones are checked.

USAGE (from the repository root, with JARVIS_BACKEND cleared):

    py -3 -B tools/tool_exam.py                 both pickers, with the misses
    py -3 -B tools/tool_exam.py --json out.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BACKEND = REPO / "backend"
BASE = REPO / "jarvis-backend"
TOOLS_DIR = REPO / "tools"
HARD_CASES = TOOLS_DIR / "tool_exam_cases.json"
ROUTER_CORPUS = TOOLS_DIR / "tool_routing_prompts.json"

#: Showing more than this many tools counts as the picker giving up: the model
#: is then reading a long list, which is the cost the picker exists to avoid.
DUMP_LIMIT = 24

#: The moment every request is read at, so a score never depends on the clock
#: (2026-12-01 10:00 UTC).
NOW = 1796119200.0
PICKERS = ("today", "new", "fast")
#: The picker's name -> the routing mode that produces it. "fast" is today's
#: picker on a small model (the Fast preset's shorter list, 2026-12-12).
MODE_OF = {"today": "off", "new": "on", "fast": "off"}
KINDS = ("plain", "unusual", "followup", "notool")


def load_hard() -> dict:
    return json.loads(HARD_CASES.read_text(encoding="utf-8"))


def load_cases() -> list:
    """Every case as {id, kind, turns, needs, never, quick_wrong}."""
    cases = []
    hard = load_hard()
    for row in hard["cases"]:
        cases.append({
            "id": row["id"], "kind": row["kind"],
            "turns": list(row.get("turns") or [row["prompt"]]),
            "needs": [list(group) for group in row.get("needs") or []],
            "never": list(row.get("never") or []),
        })
    corpus = json.loads(ROUTER_CORPUS.read_text(encoding="utf-8"))
    for row in corpus["prompts"]:
        expected = list(row.get("expected_tools") or [])
        cases.append({
            "id": "corpus-" + row["id"],
            "kind": "plain" if expected else "notool",
            "turns": [row["prompt"]],
            "needs": [expected] if expected else [], "never": [],
        })
    extra = str(TOOLS_DIR / "tool_eval")
    if extra not in sys.path:
        sys.path.append(extra)
    import jarvis_tool_cases
    for index, (prompt, expected, _checks) in enumerate(jarvis_tool_cases.CASES, start=1):
        cases.append({
            "id": f"pick-{index:02d}",
            "kind": "plain" if expected else "notool",
            "turns": [prompt],
            "needs": [[expected]] if expected else [], "never": [],
        })
    wrong = hard.get("quick_wrong") or {}
    for case in cases:
        case["quick_wrong"] = (wrong.get(case["id"]) or {}).get("intent", "")
    return cases


def problems(cases: list, agent) -> list:
    """Every mistake in the cases themselves, as plain sentences."""
    found, seen = [], set()
    for case in cases:
        where = f"case {case['id']!r}"
        if case["id"] in seen:
            found.append(f"{where}: duplicate id")
        seen.add(case["id"])
        if case["kind"] not in KINDS:
            found.append(f"{where}: kind {case['kind']!r} is not one of {KINDS}")
        if not case["turns"] or not all(str(t).strip() for t in case["turns"]):
            found.append(f"{where}: an empty request")
        if case["kind"] == "notool" and case["needs"]:
            found.append(f"{where}: a no-tool case names a tool")
        if case["kind"] != "notool" and not case["needs"]:
            found.append(f"{where}: names no tool it needs")
        if any(not group for group in case["needs"]):
            found.append(f"{where}: an empty need")
        for name in [n for g in case["needs"] for n in g] + case["never"]:
            if name not in agent.TOOLS:
                found.append(f"{where}: {name!r} is not a real tool")
    for name in (load_hard().get("quick_wrong") or {}):
        if name not in seen:
            found.append(f"quick_wrong names {name!r}, which is not a case")
    return found


def judge(case: dict, shown: list, reach=None) -> dict:
    """One case against the tools shown on its LAST request.

    `reach`, when given, is what those shown names put in reach: a combined
    tool (jarvis_agent.COMBINED_TOOLS, 2026-12-12) stands in for its members,
    so a case needing a member passes when the combined tool is shown. A long
    list is still judged on `shown`, the names the model really reads."""
    have = set(shown if reach is None else reach)
    missing = [group for group in case["needs"] if not have.intersection(group)]
    forbidden = [name for name in case["never"] if name in have]
    dumped = len(shown) > DUMP_LIMIT
    return {"passed": not missing and not forbidden and not dumped,
            "visible": not missing,
            "missing": missing, "forbidden": forbidden, "dumped": dumped}


def shown_for(case: dict, picker: str, agent) -> list:
    """The tool names the model would be shown for the case's last request."""
    conversation = f"tool-exam-{picker}-{case['id']}"
    mode = MODE_OF[picker]
    before = agent.tool_routing_mode
    agent.tool_routing_mode = lambda: mode
    try:
        # picture_look is offered only on a turn that holds a picture
        # (jarvis_agent.offered_tools drops it otherwise), and these requests
        # are all words, so it must not take a slot here.
        names = [n for n in agent.TOOLS
                 if n != getattr(agent, "PICTURE_LOOK_TOOL", None)]
        shown: list = []
        for turn in case["turns"]:
            offer = agent._new_offer(names)
            if picker == "fast":
                offer["small"] = True
            agent._fill_offer(offer, names, question=turn,
                              conversation_id=conversation)
            shown = [n for n in offer["shown"] if n != agent.MORE_TOOLS]
        return shown
    finally:
        agent.tool_routing_mode = before


def quick_intent(case: dict, quick) -> str:
    """The quick command that takes the case's last request, or "" for none."""
    intent = quick.match(case["turns"][-1], now=NOW)
    return "" if intent is None else intent.name


def run(agent, quick, cases: list) -> dict:
    took = {case["id"]: quick_intent(case, quick) for case in cases}
    to_model = [case for case in cases if not took[case["id"]]]
    result = {
        "cases": len(cases),
        "quick": {i: name for i, name in took.items() if name},
        "quick_wrong": sorted(c["id"] for c in cases
                              if c["quick_wrong"] and took[c["id"]] == c["quick_wrong"]),
    }
    for picker in PICKERS:
        rows = []
        for case in to_model:
            shown = shown_for(case, picker, agent)
            row = {"id": case["id"], "kind": case["kind"],
                   "request": case["turns"][-1], "shown": shown,
                   "tokens": agent.tool_text_tokens(shown) if shown else 0}
            reach = (agent.expand_shown(shown) if hasattr(agent, "expand_shown")
                     else shown)
            row.update(judge(case, shown, reach))
            rows.append(row)
        kinds = {}
        for kind in KINDS:
            of_kind = [r for r in rows if r["kind"] == kind]
            kinds[kind] = {"passed": sum(r["passed"] for r in of_kind),
                           "cases": len(of_kind)}
        result[picker] = {
            "rows": rows, "kinds": kinds,
            "passed": sum(r["passed"] for r in rows), "cases": len(rows),
            "needing_tool": sum(r["kind"] != "notool" for r in rows),
            "tool_visible": sum(r["visible"] for r in rows if r["kind"] != "notool"),
            "dumped": sum(r["dumped"] for r in rows),
            "forbidden": sum(bool(r["forbidden"]) for r in rows),
            "average_shown": round(sum(len(r["shown"]) for r in rows) / len(rows), 1),
            "average_tokens": round(sum(r["tokens"] for r in rows) / len(rows)),
        }
    return result


def report(result: dict, misses: bool = True) -> str:
    requests = {c["id"]: c["turns"][-1] for c in load_cases()}
    lines = ["TOOL EXAM - what reaches the model, and which tools it is shown (no model is called)",
             "",
             f"{result['cases']} requests: {len(result['quick'])} taken by quick commands (no AI), "
             f"{result['cases'] - len(result['quick'])} go to the model.",
             f"Known wrong quick answers: {len(result['quick_wrong'])}",
             "", "THE PICKERS, on the requests that go to the model:"]
    for picker in PICKERS:
        data = result[picker]
        lines.append(f"{picker:<6} {data['passed']}/{data['cases']} passed   "
                     f"long lists {data['dumped']}   forbidden tool shown {data['forbidden']}   "
                     f"average {data['average_shown']} tools, {data['average_tokens']} tokens")
        lines.append(f"       needed tool visible at all (long lists included): "
                     f"{data['tool_visible']}/{data['needing_tool']}")
        lines.append("       " + "   ".join(
            f"{kind} {v['passed']}/{v['cases']}" for kind, v in data["kinds"].items()))
    if misses:
        if result["quick_wrong"]:
            lines += ["", "WRONG QUICK ANSWERS"]
            wrong = load_hard()["quick_wrong"]
            for case_id in result["quick_wrong"]:
                lines.append(f"  {case_id:<14} {requests[case_id][:60]!r}: {wrong[case_id]['why']}")
        for picker in PICKERS:
            lines += ["", f"MISSES - {picker}"]
            for row in result[picker]["rows"]:
                if row["passed"]:
                    continue
                why = []
                if row["dumped"]:
                    why.append(f"long list ({len(row['shown'])})")
                if row["missing"]:
                    why.append("missing " + " and ".join("/".join(g) for g in row["missing"]))
                if row["forbidden"]:
                    why.append("showed forbidden " + ", ".join(row["forbidden"]))
                lines.append(f"  {row['id']:<14} {row['request'][:60]!r}: {'; '.join(why)}")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Score which tools Atlas shows.")
    parser.add_argument("--json", default="", help="write the full result here")
    parser.add_argument("--config-dir", default="",
                        help="read settings from this folder (default: an empty one)")
    args = parser.parse_args(argv)
    # An empty settings folder unless one is named: the exam measures the code,
    # and the same tree must always give the same score.
    scratch = None
    folder = args.config_dir
    if not folder:
        scratch = tempfile.TemporaryDirectory(prefix="jarvis-tool-exam-")
        folder = scratch.name
    os.environ["JARVIS_CONFIG_DIR"] = folder
    os.environ["OPENJARVIS_CONFIG_DIR"] = folder
    for path in (BASE, BACKEND):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    try:
        import jarvis_agent as agent
        import jarvis_quick as quick
        cases = load_cases()
        wrong = problems(cases, agent)
        if wrong:
            print("THE EXAM ITSELF IS WRONG:")
            for line in wrong:
                print("  - " + line)
            return 1
        result = run(agent, quick, cases)
        print(report(result))
        if args.json:
            Path(args.json).write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
        return 0
    finally:
        if scratch is not None:
            scratch.cleanup()


if __name__ == "__main__":
    sys.exit(main())
