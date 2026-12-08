"""test_promise_nudge.py - "I'll add it..." and then no tool ran.

    python3 -B backend/test_promise_nudge.py

THE FINDING (field test 2026-12-06, checks 46 and 52-57, finding 16): seven times the
model answered with a promise - "I'll add 'Zebra check'...", "I'll search your
notes...", "I'll check the work list..." - and the turn ended with NO tool run. The
continuation nudge that turns a promise into the call only fired after another tool
had run, or on the first reply for five card-free reads; the project, work-item,
quiz and GitHub-edit tools were in neither list and had no words the nudge could
match. The answer after a clarifying question ("a life project", "yes") is also a
first reply, so the same hole made those answers look lost.

WHAT THIS PROVES: a firm first-person commitment on the first reply is nudged to the
shown tool it names, one line, naming only a tool already shown; a permission offer,
a question, an honest refusal, a tool not shown and a tool that already ran are never
nudged; the older rules are unchanged. Pure functions, no model.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import require_shipped  # noqa: E402

import jarvis_agent as A  # noqa: E402

PASSED, FAILS = [], []


def check(label, ok, detail=""):
    print(("ok    " if ok else "      FAIL ") + label + (f"  [{detail}]" if detail and not ok else ""))
    (PASSED if ok else FAILS).append(label)


SHOWN = ["project_create", "work_item_add", "quiz_me", "github_edit_pr", "set_reminder",
         "github_comment", "notes_search", "goals_list"]


def nudge(text, shown=SHOWN, ran=(), first=True):
    return A.continuation_nudge(text, shown, ran, first_reply=first)


for text, tool in (
        ("I'll add 'Zebra check' to the Field Test App work list.", "work_item_add"),
        ("I'll create a project called Zebra Test Plan.", "project_create"),
        ("I'll quiz you on your Zebra note now.", "quiz_me"),
        ("I will change the title of pull request 1 to Zebra Title.", "github_edit_pr"),
        ("Let me check your goals.", "goals_list"),
        ("I'm going to post that comment now.", "github_comment")):
    got = nudge(text)
    check(f"a firm promise is turned into the call: {text!r}", tool in got, got)
    check("... in the one-line form that asks for a missing detail instead of announcing",
          "ask the owner for that one detail" in got, got)

for text in ("Would you like me to add it to the work list?",
             "Shall I create the project?",
             "I'll add it - which project do you mean?",
             "I can add it to the work list if you like.",
             "I can't add work items from here.",
             "I cannot create a project because that tool is off.",
             "Done. The work item is on the list."):
    check(f"never nudged: {text!r}", nudge(text) == "", nudge(text))

check("a tool that was not shown is never named",
      nudge("I'll add it to the work list.", ["set_reminder", "notes_search"]) == "")
check("a tool that already ran is never named again",
      nudge("I'll add it to the work list.", SHOWN, ["work_item_add"], first=False) == "")
check("without first_reply, before any tool has run, nothing changes",
      nudge("I'll add it to the work list.", first=False) == "")
check("a card-free write the model merely offers stays un-nudged (older rule)",
      nudge("I can set a reminder for you if you like.") == "")
check("a promise about a tool outside the new list is not nudged on the first reply",
      nudge("I'll set a reminder for tomorrow.") == "")
old = nudge("I can check the CI status for you if you'd like.",
            ["github_ci_status", "work_item_add"])
check("the older read-only first-reply nudge still names the read tool and keeps its wording",
      "github_ci_status" in old and "only reads and needs no approval" in old, old)
check("every commit tool is a real tool with nudge words",
      all(n in A.TOOLS and n in A._NUDGE_TOOL_WORDS for n in A.FIRST_REPLY_COMMIT_TOOLS),
      [n for n in A.FIRST_REPLY_COMMIT_TOOLS if n not in A.TOOLS or n not in A._NUDGE_TOOL_WORDS])
print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
