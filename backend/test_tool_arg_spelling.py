"""test_tool_arg_spelling.py - the same value in the other spelling is accepted.

The tool-by-tool review of 2026-12-12 found ten GitHub tools whose pull request
number is a text field, so a model that wrote `"number": 1261` (the shape a
small model writes most often) was refused with "'number' must be text" and
lost its one retry. `jarvis_agent.check_call` now puts a value that is the SAME
value in another spelling the way the schema wants it, and nothing else:

  * a whole number where the field wants text      1261   -> "1261"
  * whole-number text where it wants a whole number "30"   -> 30
  * number text where it wants a number             "2.5"  -> 2.5
  * "true" / "false" where it wants true or false   "TRUE" -> True

Everything that is not the same value ("thirty", 12.5 for a text field, true
for a text field, a list) still gets the plain refusal it got before.

    python -B backend/test_tool_arg_spelling.py
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_agent.py")
sys.path.append(str(HERE / "rebuilt"))

import jarvis_agent as AG  # noqa: E402

FAILED, PASSED = [], []


def check(label, ok, detail=""):
    if ok:
        PASSED.append(label)
        print(f"  ok    {label}")
    else:
        FAILED.append(label)
        print(f"  FAIL  {label}  {detail!r}")


def _call(name, args):
    return AG.check_call(name, json.dumps(args), [name], AG.TOOLS)


def t_a_whole_number_is_accepted_as_the_pull_request_number():
    for tool, extra in (("github_merge_pr", {}),
                        ("github_pr_detail", {}),
                        ("github_comment", {"body": "Looks good"})):
        args, problem = _call(tool, dict({"repo": "Epic-Jarvis", "number": 1261}, **extra))
        check(f"{tool}: a bare 1261 is accepted", problem is None, problem)
        check(f"{tool}: ... and passed on as the text \"1261\"",
              (args or {}).get("number") == "1261", args)
    args, problem = _call("github_merge_pr", {"repo": "Epic-Jarvis", "number": 1261.0})
    check("a whole 1261.0 becomes \"1261\" too", problem is None
          and args["number"] == "1261", (args, problem))


def t_text_that_is_a_number_is_accepted_where_a_number_is_wanted():
    args, problem = _call("shell_exec", {"command": "dir", "timeout_seconds": "30"})
    check("\"30\" seconds is accepted", problem is None, problem)
    check("... and becomes the number 30", (args or {}).get("timeout_seconds") == 30, args)
    args, problem = _call("shell_exec", {"command": "dir", "timeout_seconds": " 2.5 "})
    check("\" 2.5 \" becomes 2.5", problem is None and args["timeout_seconds"] == 2.5,
          (args, problem))
    args, problem = _call("set_timer", {"minutes": "5"})
    check("a timer of \"5\" minutes is accepted", problem is None, problem)


def t_true_and_false_as_text_are_accepted():
    args, problem = _call("github_create_repo", {"name": "garden", "private": "TRUE"})
    check("\"TRUE\" is accepted as true", problem is None and args["private"] is True,
          (args, problem))
    args, problem = _call("github_create_repo", {"name": "garden", "private": "false"})
    check("\"false\" is accepted as false", problem is None and args["private"] is False,
          (args, problem))


def t_anything_that_is_not_the_same_value_is_still_refused():
    cases = [
        ("words, not a number", "shell_exec",
         {"command": "dir", "timeout_seconds": "thirty"}, "'timeout_seconds' must be a number"),
        ("a number with words after it", "shell_exec",
         {"command": "dir", "timeout_seconds": "30 seconds"}, "must be a number"),
        ("an exponent", "shell_exec",
         {"command": "dir", "timeout_seconds": "1e9"}, "must be a number"),
        ("true where text is wanted", "github_merge_pr",
         {"repo": "Epic-Jarvis", "number": True}, "'number' must be text"),
        ("a fraction where text is wanted", "github_merge_pr",
         {"repo": "Epic-Jarvis", "number": 12.5}, "'number' must be text"),
        ("a list where text is wanted", "github_merge_pr",
         {"repo": "Epic-Jarvis", "number": [1261]}, "'number' must be text"),
        ("\"yes\" is not true", "github_create_repo",
         {"name": "garden", "private": "yes"}, "'private' must be true or false"),
        ("a missing field is still missing", "github_merge_pr",
         {"repo": "Epic-Jarvis"}, "'number' is required"),
        ("an unknown field is still unknown", "github_merge_pr",
         {"repo": "Epic-Jarvis", "number": 5, "force": True}, "'force' is not one of"),
    ]
    for label, tool, args, words in cases:
        got, problem = _call(tool, args)
        check(f"{label}: refused", got is None and problem and words in problem,
              (got, problem))


def t_nested_values_are_left_alone():
    # A plan's steps are checked as they were: only top-level fields change.
    schema = {"type": "object", "properties": {
        "steps": {"type": "array", "items": {"type": "object", "properties": {
            "n": {"type": "string"}}}}}}
    out = AG._same_value_other_spelling(schema, {"steps": [{"n": 1}]})
    check("a number inside a list is not rewritten", out == {"steps": [{"n": 1}]}, out)
    check("a bad schema leaves the arguments as they are",
          AG._same_value_other_spelling(None, {"a": 1}) == {"a": 1})


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn) and fn.__module__ == "__main__":
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
