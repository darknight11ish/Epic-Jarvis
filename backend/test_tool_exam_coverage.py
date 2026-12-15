"""test_tool_exam_coverage.py - tools that had no exam case are now SHOWN for a plain request.

WHY THIS EXISTS (2026-12-12). The redundant-tools audit of that day counted 40
of the 98 model tools with no case in the tool exam (tools/tool_exam.py) or the
model tool test, so nothing checked that the model is even SHOWN them when a
request needs them. A tool that is not shown is, in practice, a tool the model
does not know it has. This suite holds 20 of those to one plain request each
(the `cover-*` cases in tools/tool_exam_cases.json):

  * the case exists and names its tool;
  * no quick command takes the request (it really reaches the model);
  * BOTH pickers (`today`, the default, and `new`, the in-place router) show the
    tool, without giving up into a long list.

Writing those cases found five real faults, fixed in the same change and pinned
here so they cannot come back:

  * "open my old conversation about the car loan" asked the PC to open a
    PROGRAM called "old conversation about the car loan" (jarvis_quick._open);
  * "review my branch before I push" got the "I never push" answer instead of
    the review packet, because the sentence holds both "push" and "branch";
  * "is my branch ready to push" got the same wrong answer, not the record check;
  * "mark the paint the fence work item as done" ticked a TO-DO of that name;
  * the default picker did not show project_decompose_plan,
    project_export_obsidian_hub, approval_policy or work_item_update_status for
    their plain requests (jarvis_agent.TOOL_HINTS gained the missing words).

LEFT OUT ON PURPOSE: the rest of the 40 are being merged, folded into
change_setting or rewritten by other work in flight on 2026-12-12 (the
redundant-tools and settings-by-chat work): run as their own cases once that
settles. They are github_rerun_workflow, pack_list, pack_inspect, pack_install,
pack_remove, plugin_switch, cloud_escalation, github_mode,
stop_web_search_approval, goals_list, goal_done, self_portrait,
refresh_abilities, send_message, read_web_pages, github_issue_state,
github_issue_labels, github_edit_pr, rea_investigate, review_changes and
check_records (the last two are run by the review_packet and record_check quick
commands, which this suite does check below).

No model is called, no socket is opened, no tool is run.

    python3 -B backend/test_tool_exam_coverage.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

_SCRATCH = tempfile.TemporaryDirectory(prefix="jarvis-tool-exam-cover-")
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

#: The tools this suite holds to a plain request each. Adding one here needs a
#: `cover-<tool with dashes>` case in tools/tool_exam_cases.json.
COVERED = (
    "run_data_script", "browser_control", "github_open_issue", "github_create_repo",
    "github_fix_and_push", "github_workflow", "github_pr_review", "protect_from_jarvis",
    "retirement_whatif", "propose_plan", "project_seed_plan", "project_decompose_plan",
    "work_item_update_status", "work_item_link_dependency", "project_checkpoint_reflect",
    "project_export_obsidian_hub", "setup_quiz", "conversation_open", "android_app",
    "approval_policy",
)

#: Sentences a quick command must take, and the one it must be.
QUICK_MUST = (
    ("review my branch before I push", "review_packet"),
    ("review my changes on this branch before I push", "review_packet"),
    ("check the records on my branch before I push, is it ready?", "record_check"),
    ("is my branch ready to push", "record_check"),
    # Controls: the never-list and the to-do list still answer their own words.
    ("can you push my branch", "github_connect_receipt"),
    ("clone my repo", "github_connect_receipt"),
    ("mark milk as done", "todo_done"),
    ("open notion", "open_app"),
    ("open chat history", "open_app"),
    ("open the chat window", "open_chat"),
)

#: Sentences no quick command may take: they belong to the model's tools.
QUICK_MUST_NOT = (
    "open my old conversation about the car loan",
    "bring up my previous chat about the trip",
    "open the conversation from yesterday",
    "mark the paint the fence work item as done",
)


def check(name: str, ok: bool, detail: str = "") -> None:
    # The runner's own shape (run_suites.py counts these lines and the summary).
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok or not detail else f": {detail}"))
    (PASSED if ok else FAILED).append(name)


def _case_id(tool: str) -> str:
    return "cover-" + tool.replace("_", "-")


def main() -> int:
    cases = {case["id"]: case for case in tool_exam.load_cases()}
    for tool in COVERED:
        check(f"{tool} is still a real tool", tool in jarvis_agent.TOOLS)
        case = cases.get(_case_id(tool))
        if case is None:
            check(f"{tool} has its exam case {_case_id(tool)}", False, "missing")
            continue
        check(f"{tool} has its exam case {_case_id(tool)}",
              case["needs"] == [[tool]], f"needs {case['needs']}")
        took = tool_exam.quick_intent(case, jarvis_quick)
        check(f"{tool}: no quick command takes {case['turns'][-1]!r}",
              not took, f"taken by {took}")
        if took:
            continue
        for picker in tool_exam.PICKERS:
            shown = tool_exam.shown_for(case, picker, jarvis_agent)
            # A combined tool (jarvis_agent.COMBINED_TOOLS, PR 2056) stands in
            # for its members, exactly as tools/tool_exam.py scores it: the
            # model reaches project_seed_plan through project_plan's `do`.
            verdict = tool_exam.judge(case, shown,
                                      jarvis_agent.expand_shown(shown))
            check(f"{tool}: the {picker!r} picker shows it",
                  verdict["passed"],
                  "long list" if verdict["dumped"] else f"shown {shown}")

    for sentence, want in QUICK_MUST:
        got = jarvis_quick.match(sentence, now=tool_exam.NOW)
        name = "" if got is None else got.name
        check(f"{sentence!r} is answered by {want}", name == want, f"got {name or 'the model'}")
    for sentence in QUICK_MUST_NOT:
        got = jarvis_quick.match(sentence, now=tool_exam.NOW)
        check(f"{sentence!r} goes to the model", got is None, f"taken by {got and got.name}")

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
