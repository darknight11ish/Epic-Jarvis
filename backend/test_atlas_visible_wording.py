#!/usr/bin/env python3
"""The sentences a person reads say Atlas, not Jarvis (the owner's ruling of
2026-11-18; chat gaps report item 8, 2026-12-12).

What is guarded here is the part that is finished: every plain-words string in
`jarvis_github.py` and `jarvis_connect_account.py`, and the phone's calendar
widget name. Module and file names, the repository name, the Windows credential
target and the git author name are IDENTIFIERS and stay (the same rule as
CLAUDE.md: nobody renames a `jarvis_*.py` module chasing this). Menu titles and
the feature directory are NOT guarded yet - they are generated and the phone's
screens quote them, so they move in their own change.

    python3 test_atlas_visible_wording.py
"""
import ast
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
PASSED = FAILED = 0


def check(name, cond, detail=""):
    global PASSED, FAILED
    if cond:
        PASSED += 1
    else:
        FAILED += 1
        print("FAIL", name, "|", detail)


#: Whole strings that are identifiers, never sentences.
IDENTIFIERS = {"darknight11ish/Epic-Jarvis", "Jarvis", "Jarvis Backend/GitHub token"}


def visible_strings(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = set()
    for n in ast.walk(tree):
        if (isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                and n.body and isinstance(n.body[0], ast.Expr)
                and isinstance(getattr(n.body[0], "value", None), ast.Constant)):
            docs.add(id(n.body[0].value))
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
            yield n.lineno, n.value


for module in ("jarvis_github.py", "jarvis_connect_account.py"):
    bad = []
    for line, text in visible_strings(HERE / module):
        if text in IDENTIFIERS:
            continue
        # The repository's own name is allowed inside a sentence.
        if "Jarvis" in text.replace("Epic-Jarvis", ""):
            bad.append((line, text[:80]))
    check(f"{module}: no sentence names Jarvis as the assistant", not bad, bad)
    twin = REPO / "jarvis-backend" / module
    check(f"{module}: the published twin is identical",
          twin.read_bytes() == (HERE / module).read_bytes())

strings = (REPO / "jarvis-client/app/src/main/res/values/strings.xml").read_text(encoding="utf-8")
m = re.search(r'<string name="widget_calendar_name">([^<]*)</string>', strings)
check("the phone's calendar widget is named Atlas Calendar", bool(m) and m.group(1) == "Atlas Calendar",
      m and m.group(1))

import_ok = True
try:
    sys.path.insert(0, str(HERE))
    sys.path.append(str(HERE / "rebuilt"))
    import jarvis_github as G
    check("the git author name stays an identifier", G.COMMIT_NAME == "Jarvis", G.COMMIT_NAME)
except Exception as exc:                         # noqa: BLE001
    import_ok = False
    check("jarvis_github imports", False, exc)

print(f"{PASSED} passed, {FAILED} failed")
sys.exit(1 if FAILED else 0)
