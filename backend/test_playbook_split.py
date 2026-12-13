"""test_playbook_split.py - the playbook's maker never reads the tests (2026-12-12).

    python3 backend/test_playbook_split.py

The 10 Oct design (docs/EXPERIENTIAL-LEARNING-DESIGN.md) asks for a hard split:
the part that WRITES playbook notes (backend/jarvis_playbook.py) must never see
the questions that later CHECK them, or a note could be tuned to pass the test
instead of to help the owner. This test strips the module's docstrings and
comments and fails if its code names any test material: the tool evals, their
answer keys, the baseline, a fixture, or held-out / sealed test sets.

The checker side (tools/tool_eval/playbook_gate.py) may read the playbook - it
records the verdict - so it is not fenced here.
"""
from __future__ import annotations

import io
import sys
import tokenize
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_playbook.py")
SRC = HERE / "jarvis_playbook.py"

FORBIDDEN = ("tool_eval", "ollama_tool_eval", "check_no_regression", "baseline",
             "fixture", "golden", "held_out", "heldout", "held-out", "sealed_test",
             "sealed-test", "eval_set", "test_", "tests/", "answer_key")

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def code_only(text: str) -> str:
    """The module's code with comments and docstrings removed."""
    out, prev = [], tokenize.INDENT
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if tok.type == tokenize.COMMENT:
            continue
        if tok.type == tokenize.STRING and prev in (tokenize.INDENT, tokenize.NEWLINE,
                                                     tokenize.DEDENT, tokenize.NL):
            prev = tok.type
            continue                    # a docstring: a string standing alone
        out.append(tok.string)
        if tok.type not in (tokenize.NL, tokenize.COMMENT):
            prev = tok.type
    return " ".join(out).lower()


code = code_only(SRC.read_text(encoding="utf-8"))
check("the code was read", "def night" in code and "def match" in code)
hits = [w for w in FORBIDDEN if w in code]
check("the note maker names no test material", not hits, f"found: {hits}")
# The fence itself must catch a real slip, or it proves nothing.
slip = code_only('"""Doc mentions tool_eval."""\nimport ollama_tool_eval  # tool_eval\n')
check("the fence catches an import of the evals", "ollama_tool_eval" in slip)
check("the fence ignores docstrings and comments",
      code_only('"""tool_eval"""\nx = 1  # baseline\n').strip() == "x = 1")

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
