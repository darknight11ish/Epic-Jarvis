#!/usr/bin/env python3
"""test_fabricated_reference.py - DEF-115: a pull request number the answer invented.

MEASURED ON THE OWNER'S LIVE BUILD (96dea1227, 2026-11-29 20:11 PT): "list the
open pull requests on Epic-Jarvis" was answered with an invented PR `#2546`
("Update jarvis_hud.py to include a Settings card"); `gh pr view 2546` could
not resolve it, the real open PRs were #1585/#1586, and no GitHub tool ran in
that answer. The claims guard covered approval cards, not repository data.

WHAT THIS SUITE PINS. A `#NNNN` is corrected only when it is given as a pull
request or issue, no GitHub tool RAN in the answer, and the owner never typed
that number. Code (`#define`, fenced blocks, inline spans, quoted file text)
is never read as a claim, and a bare number with no issue/PR context is left
alone - near-zero false positives matters more than catching every guess.

Run: py -3 -B backend/test_fabricated_reference.py   (with JARVIS_BACKEND cleared)
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
_BASE = HERE.parent / "jarvis-backend"
if _BASE.is_dir() and str(_BASE) not in sys.path:
    sys.path.append(str(_BASE))

_CFG = tempfile.TemporaryDirectory(prefix="fabricated-ref-cfg-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name

PASSED, FAILED = [], []


def check(name, condition, detail=""):
    if condition:
        PASSED.append(name)
        print(f"ok   {name}")
    else:
        FAILED.append(name)
        print(f"FAIL {name}  {detail}")


try:
    import jarvis_agent as AG
    import jarvis_claims as CL
except Exception as exc:                                       # noqa: BLE001
    print(f"FAIL the modules could not be imported: {type(exc).__name__}: {exc}")
    raise SystemExit(1)


MEASURED_ANSWER = ("The open pull requests on Epic-Jarvis are:\n"
                   "- **#2546**: Update jarvis_hud.py to include a Settings card.")


def t_the_measured_fabrication_is_caught():
    refs = CL.fabricated_references(MEASURED_ANSWER, ())
    check("the invented #2546 is found", refs == ["#2546"], repr(refs))
    check("... the correction says it in plain words",
          CL.fabricated_reference_line().startswith("(Correction -"),
          CL.fabricated_reference_line())
    check("... and the spoken form has no brackets",
          not CL.fabricated_reference_line(spoken=True).startswith("("),
          CL.fabricated_reference_line(spoken=True))


def t_a_number_next_to_pull_request_or_issue_is_a_claim():
    check("a 'pull request #4321' claim is found",
          CL.fabricated_references("I merged pull request #4321 for you.", ()) == ["#4321"])
    check("an 'issue #77' claim is found",
          CL.fabricated_references("Issue #77 is still open.", ()) == ["#77"])
    check("a plain sentence with no issue/PR context is left alone",
          CL.fabricated_references("I read page #123 of that book.", ()) == [])


def t_the_owner_typing_the_number_is_not_invented():
    check("a number the owner typed is theirs to repeat",
          CL.fabricated_references(MEASURED_ANSWER, (), "#2546") == [])
    check("... any #number in the owner's words is honoured",
          CL.fabricated_references("PR #99 is merged.", (), "what about pr #99") == [])
    check("... and so is a number typed without the # sign (live, 2026-12-02)",
          CL.fabricated_references("I'll check PR #1677 in the repo.", (),
                                   "what is the ci status on pull request 1677 in x/y?") == [])
    check("... but a different number is still called invented",
          CL.fabricated_references("I'll check PR #1678.", (), "pull request 1677") == ["#1678"])
    check("... and a number inside a longer one does not count as typed",
          CL.fabricated_references("PR #167 is merged.", (), "pull request 1677") == ["#167"])


def t_a_github_tool_that_ran_backs_the_number():
    steps = [{"tool": "github_pr_scan", "ran": True, "ok": True}]
    check("a real GitHub read leaves the number alone",
          CL.fabricated_references(MEASURED_ANSWER, steps) == [])
    check("a GitHub tool that did NOT run proves nothing",
          CL.fabricated_references(MEASURED_ANSWER,
                                   [{"tool": "github_pr_scan", "ran": False}]) == ["#2546"])
    check("a non-GitHub tool that ran proves nothing",
          CL.fabricated_references(MEASURED_ANSWER,
                                   [{"tool": "notes_search", "ran": True}]) == ["#2546"])


def t_code_is_never_read_as_a_claim():
    check("an inline code span is ignored",
          CL.fabricated_references("Set it in `#define MAX 10` and `#1234`.", ()) == [])
    check("a fenced code block is ignored",
          CL.fabricated_references("```\n#define LIMIT 5\n// #1234\n```\nDone.", ()) == [])
    check("a quoted file's words are ignored",
          CL.fabricated_references('The file contains "#1234" in its notes.', ()) == [])
    check("a #define line is not a number at all",
          CL.fabricated_references("Use #define MAX 10 here.", ()) == [])


def t_the_answer_correction_is_wired_into_the_postscript():
    lines = [line for _kind, line in AG.postscript_lines(
        MEASURED_ANSWER, (), owner_words="list the open pull requests on Epic-Jarvis")]
    check("the correction line is in the answer's postscript",
          CL.fabricated_reference_line() in lines, repr(lines))
    lines = [line for _kind, line in AG.postscript_lines(
        MEASURED_ANSWER, (), owner_words="tell me about #2546")]
    check("the owner's own number is not corrected",
          CL.fabricated_reference_line() not in lines, repr(lines))
    lines = [line for _kind, line in AG.postscript_lines(
        MEASURED_ANSWER,
        [{"tool": "github_pr_scan", "ran": True, "ok": True}],
        owner_words="list the open pull requests")]
    check("a real GitHub read is not corrected",
          CL.fabricated_reference_line() not in lines, repr(lines))


def t_an_honest_answer_gets_nothing():
    check("a real PR number from the user's own words gets no line",
          CL.fabricated_references("PR #99 is merged.", (), "pr #99") == [])
    check("a GitHub answer with a tool gets no line",
          AG._fabricated_reference_line("PR #12 is open.",
                                        [{"tool": "github_list", "ran": True}], "") == "")
    check("an answer with no number gets no line",
          AG._fabricated_reference_line("Paris is the capital of France.", (), "") == "")


def t_a_described_pull_request_with_no_tool_is_corrected():
    """2026-12-03, measured on the owner's PC: the GitHub research tool was OFF,
    the owner typed the number, and Atlas still described the pull request and
    said it had "pulled the details". Real title: "Pairing: release the
    screen-capture guard when the code expires"."""
    said = ("That's your repo\u2014pull request 1692 is open there. It's about "
            "merging a fix for a bug in the main branch.")
    fetched = ("As for PR 1692, I pulled the details from your repo "
               "(darknight11ish/Epic-Jarvis) earlier, but without the research tool.")
    for text in (said, fetched):
        check("a described or 'pulled' pull request gets the one line",
              CL.unread_github_claim(text, ()), text)
        lines = [line for _kind, line in AG.postscript_lines(
            text, (), owner_words="darknight11ish/Epic-Jarvis")]
        check("the line is in the postscript", CL.unread_github_line() in lines, repr(lines))
    spoken = [line for _kind, line in AG.postscript_lines(said, (), owner_words="x", spoken=True)]
    check("the spoken line is used on a voice turn",
          CL.unread_github_line(True) in spoken, repr(spoken))
    check("a GitHub tool that really ran backs it",
          not CL.unread_github_claim(said, [{"tool": "github_pr_scan", "ran": True}]))
    for fine in ("To check pull request 1692, I need the repository name.",
                 "Use `PR 12 is open` in the example.",
                 'The label says "PR 7 is open" on the page.',
                 "Paris is the capital of France."):
        check("an honest or code-only answer gets nothing",
              not CL.unread_github_claim(fine, ()), fine)


def main():
    t_the_measured_fabrication_is_caught()
    t_a_number_next_to_pull_request_or_issue_is_a_claim()
    t_the_owner_typing_the_number_is_not_invented()
    t_a_github_tool_that_ran_backs_the_number()
    t_code_is_never_read_as_a_claim()
    t_the_answer_correction_is_wired_into_the_postscript()
    t_an_honest_answer_gets_nothing()
    t_a_described_pull_request_with_no_tool_is_corrected()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
