"""test_text_tool_calls.py - the Coding model's XML tool call must RUN.

    python3 -B test_text_tool_calls.py

MEASURED 2026-12-06 on the owner's PC with the Coding preset (Qwen3-Coder):
asked to refactor a repo, Atlas answered with the raw text
`<function=github_list><parameter=repo>...</parameter></function>` and nothing
ran. The model writes its call as XML; Ollama reads it only when the opening
`<tool_call>` tag is also present, and here it was not.

`jarvis_agent.text_tool_calls` reads such text into real calls, and only for a
tool that was OFFERED this round. The calls then pass the same gate and cards.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import require_shipped  # noqa: E402

import jarvis_agent as AG  # noqa: E402

FAILS = []
PASSED = []


def check(label, ok):
    print(("ok    " if ok else "      FAIL ") + label)
    (PASSED if ok else FAILS).append(label)


OFFERED = ["github_list", "github_pr_detail"]

t = ("I'll help. First, let's check what exists.\n\n<function=github_list>"
     "<parameter=repo>darknight11ish/jarvis-coding-field-test</parameter>"
     "</function> </tool_call>")
got = AG.text_tool_calls(t, OFFERED)
check("one call is read", len(got) == 1)
check("name and repo argument are right",
      bool(got) and got[0]["function"]["name"] == "github_list"
      and got[0]["function"]["arguments"] == {"repo": "darknight11ish/jarvis-coding-field-test"})

got = AG.text_tool_calls("<function=github_pr_detail><parameter=number>12</parameter>"
                         "<parameter=repo>a/b</parameter></function>", OFFERED)
check("a number stays a number", bool(got) and got[0]["function"]["arguments"]["number"] == 12)

check("a tool that was NOT offered is ignored",
      AG.text_tool_calls("<function=send_email><parameter=to>x</parameter></function>", OFFERED) == [])
check("ordinary text is untouched", AG.text_tool_calls("Here is the plan.", OFFERED) == [])
check("non-text is untouched", AG.text_tool_calls(None, OFFERED) == [])
many = "".join("<function=github_list></function>" for _ in range(9))
check("at most four calls", len(AG.text_tool_calls(many, OFFERED)) == 4)
src = Path(AG.__file__).read_text(encoding="utf-8")
check("the agent loop uses it only when no real call came back",
      "if not calls and not final and offer[\"schemas\"]:" in src and "text_tool_calls(" in src)

# 2026-12-15: the same call written as JSON (the owner's Dec 14 chat).
js = ('I will prepare it now.\n```json\n{"name": "github_pr_detail", '
      '"arguments": {"repo": "a/b", "number": "2148"}}\n```')
got = AG.text_tool_calls(js, OFFERED)
check("a JSON-written call is read", bool(got)
      and got[0]["function"] == {"name": "github_pr_detail",
                                 "arguments": {"repo": "a/b", "number": "2148"}})
check("a JSON call with \"parameters\" is read too",
      len(AG.text_tool_calls('{"name": "github_list", "parameters": {"repo": "a/b"}}', OFFERED)) == 1)
check("a JSON call to a tool not offered is ignored",
      AG.text_tool_calls('{"name": "send_email", "arguments": {"to": "x"}}', OFFERED) == [])
check("plain JSON that is not a call is untouched",
      AG.text_tool_calls('Result: {"name": "Mario", "age": 3}', OFFERED) == [])
check("the GitHub fix kit adds fix and merge once the PR list is shown",
      AG.with_github_fix_kit(["github_pr_scan"], ["github_pr_scan", "github_fix_and_push",
                                                  "github_merge_pr"])
      == ["github_pr_scan", "github_fix_and_push", "github_merge_pr"])
check("the kit never adds a tool the turn does not allow",
      AG.with_github_fix_kit(["github_pr_scan"], ["github_pr_scan"]) == ["github_pr_scan"])
check("the kit leaves a list with no GitHub tool alone",
      AG.with_github_fix_kit(["web_search"], AG.GITHUB_FIX_KIT) == ["web_search"])

print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
