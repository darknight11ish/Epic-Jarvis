#!/usr/bin/env python3
"""The sentences a person reads say Atlas, not Jarvis (the owner's ruling of
2026-11-18; chat gaps report item 8, 2026-12-12).

What is guarded here is the part that is finished: every plain-words string in
`jarvis_github.py` and `jarvis_connect_account.py`, and the phone's calendar
widget name. Module and file names, the repository name, the Windows credential
target are IDENTIFIERS and stay (the git author name, which GitHub shows, says
Atlas since 2026-12-13) (the same rule as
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

# --- The voice and Live modules (field test 2026-12-12, finding 5) -----------
# What a person hears or reads about voice and Atlas Live says Atlas. What is
# left is deliberate, and each kept string is matched by WHY it may stay:
#  - a header or credential name (identifiers, never sentences);
#  - the second "hey Jarvis" detector (microWakeWord): its only model really
#    hears "hey Jarvis", so a sentence about IT must name that phrase;
#  - PHRASE_TITLES' "Hey Jarvis", the title of a phrase this build still knows;
#  - the speaking voice's self-test sentence, which is never shown or stored.
VOICE_MODULES = ("jarvis_live.py", "jarvis_voice_enroll.py", "jarvis_voice_training.py",
                 "jarvis_wakeword.py", "jarvis_speech.py", "rebuilt/jarvis_voice.py")
KEPT = ("X-Jarvis-Token", "Jarvis Backend/", "detector", "its own model only hears")
KEPT_WHOLE = {"Hey Jarvis", "Hey Jarvis, what is the weather like tomorrow?"}
for module in VOICE_MODULES:
    bad = [(line, text[:80]) for line, text in visible_strings(HERE / module)
           if "Jarvis" in text and text not in KEPT_WHOLE
           and not any(k in text for k in KEPT)]
    check(f"{module}: no voice or Live sentence names Jarvis as the assistant", not bad, bad)

import_ok = True
try:
    sys.path.insert(0, str(HERE))
    sys.path.append(str(HERE / "rebuilt"))
    import jarvis_github as G
    check("the git author name a person sees on GitHub is Atlas (2026-12-13)", G.COMMIT_NAME == "Atlas", G.COMMIT_NAME)
except Exception as exc:                         # noqa: BLE001
    import_ok = False
    check("jarvis_github imports", False, exc)

print(f"{PASSED} passed, {FAILED} failed")
sys.exit(1 if FAILED else 0)
