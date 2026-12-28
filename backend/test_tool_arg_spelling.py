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


def t_a_choice_written_another_way_is_accepted():
    args, problem = _call("vault_write", {"op": "Create", "path": "a.md", "text": "x"})
    check("\"Create\" is the choice \"create\"", problem is None and args["op"] == "create",
          (args, problem))
    schema = AG.TOOLS["browser_control"].parameters
    out = AG._same_value_other_spelling(schema, {"requests": [{"action": "Read Page"}]})
    check("\"Read Page\" inside a list is \"read_page\"",
          out["requests"][0]["action"] == "read_page", out)
    got, problem = _call("vault_write", {"op": "destroy"})
    check("a choice that is not listed is still refused",
          got is None and "must be one of" in problem, problem)


def t_an_optional_value_left_blank_is_left_out():
    args, problem = _call("memory_search", {"query": "dog", "k": ""})
    check("k=\"\" is left out", problem is None and "k" not in args, (args, problem))
    args, problem = _call("todo_add", {"text": "milk", "priority": "null"})
    check("priority \"null\" is left out", problem is None and "priority" not in args,
          (args, problem))
    args, problem = _call("calendar_write", {"do": "add", "title": "x", "repeat": "None"})
    check("\"None\" stays where \"none\" is a listed choice",
          problem is None and args["repeat"] == "none", (args, problem))
    got, problem = _call("memory_search", {"query": ""})
    check("a blank REQUIRED value is still refused",
          got is None and "'query' is required" in problem, problem)


def t_a_list_or_object_sent_as_json_text_is_read():
    args, problem = _call("read_web_pages", {"urls": '["https://example.com"]'})
    check("a list in quotes is read", problem is None
          and args["urls"] == ["https://example.com"], (args, problem))
    got, problem = _call("read_web_pages", {"urls": "https://example.com"})
    check("one bare word where a list is wanted is still refused",
          got is None and "'urls' must be a list" in problem, problem)


def t_a_wrong_tool_name_gets_a_hint_and_is_not_run():
    got, problem = AG.check_call("WebSearch", "{}", ["web_search", "calculator"])
    check("refused, with the right name offered",
          got is None and "Did you mean web_search?" in problem, problem)
    got, problem = AG.check_call("send_fax", "{}", ["web_search", "calculator"])
    check("nothing close: no hint", got is None and "Did you mean" not in problem, problem)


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
