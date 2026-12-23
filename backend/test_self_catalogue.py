#!/usr/bin/env python3
"""test_self_catalogue.py - Atlas knows what its two apps have.

    python3 backend/test_self_catalogue.py

WHAT THIS PROVES (2026-12-21: the local model did not know there is a monkey
face):
  - jarvis_self_catalogue_data.py is what tools/gen_self_catalogue.py makes from
    the apps' source TODAY, and every face, theme, screen, tool, setting and
    typed example in the code is in the catalogue;
  - "do you have a monkey face?" is answered with no model, and a thing that
    does not exist is answered "no";
  - ordinary sentences are left alone;
  - the feature_guide tool answers the same way;
  - the quiz made from the catalogue has no wrong answer and no blind spot, and
    the scorer marks an invented "yes" wrong.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="jarvis-self-catalogue-")
for _k in ("JARVIS_DATA_DIR", "JARVIS_HOME", "OPENJARVIS_HOME"):
    os.environ[_k] = _TMP

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import _where                                                    # noqa: E402

_where.require_shipped("jarvis_self_catalogue.py", "jarvis_self_catalogue_data.py",
                       "jarvis_quick.py", "jarvis_feature_guide.py")

import jarvis_agent as A                                         # noqa: E402
import jarvis_feature_guide as FG                                # noqa: E402
import jarvis_quick as Q                                         # noqa: E402
import jarvis_self_catalogue as SC                               # noqa: E402
import jarvis_settings_registry as R                             # noqa: E402

FAILED = []


def check(name: str, ok, detail="") -> None:
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        FAILED.append(name)


def reply(text: str) -> str:
    got = Q.answer(text)
    return got.reply if got else ""


def names(kind: str) -> set:
    return {n for n, _apps in SC.items(kind)}


# --- the catalogue holds what the code holds ----------------------------------
gen = subprocess.run([sys.executable, str(ROOT / "tools" / "gen_self_catalogue.py"), "--check"],
                     capture_output=True, text=True)
check("the generated half matches the apps' source", gen.returncode == 0,
      gen.stdout + gen.stderr)

faces_kt = (ROOT / "jarvis-client/app/src/main/java/com/jarvis/client/face")
kt = "".join(p.read_text(encoding="utf-8") for p in faces_kt.glob("*.kt"))
in_code = set(re.findall(r'CritterFace\("\w+", "([^"]+)"', kt))
in_code |= set(re.findall(r'override val name = "([^"]+)"', kt))
check("every face the phone draws is catalogued", in_code and in_code <= names("face"),
      sorted(in_code - names("face")))
screens_dir = ROOT / "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens"
check("every phone screen file is catalogued",
      len([1 for _n, a in SC.items("screen") if a == "phone"]) == len(list(screens_dir.glob("*Screen.kt"))))
check("every desktop window is catalogued",
      len([1 for _n, a in SC.items("screen") if a == "desktop"])
      == len(list((ROOT / "jarvis-desktop/src").glob("*.html"))))
check("every tool is catalogued",
      {n.replace("_", " ") for n in A.TOOLS} == names("tool"))
check("every setting is catalogued",
      {s.names[0] for s in (*R.BOOL_SETTINGS, *R.CHOICE_SETTINGS, *R.NUMBER_SETTINGS)}
      == names("setting"))
check("every typed example is catalogued",
      set(FG.EXAMPLE_PHRASES.values()) == names("command"))
check("there are voices", names("voice"))

# --- answers ------------------------------------------------------------------
for q in ("do you have a monkey face?", "Atlas, do you have a monkey?",
          "can you be a monkey?", "got a sea otter face?"):
    check(f"yes: {q}", reply(q).startswith("Yes"), reply(q))
check("a river otter is not claimed, the Sea Otter is offered",
      reply("do you have a river otter face?").startswith("No")
      and "Sea Otter" in reply("do you have a river otter face?"),
      reply("do you have a river otter face?"))
for q in ("do you have a unicorn face?", "is there a neon theme?",
          "do you have a teleport tool?"):
    check(f"no: {q}", reply(q).startswith("No"), reply(q))
check("the face list names them all",
      all(n in reply("what faces do you have?") for n in names("face")))
for q in ("do you have a minute?", "do you have a dog?", "is there a problem?",
          "what faces did I see yesterday?", "got milk?"):
    got = Q.match(q)
    check(f"left alone: {q}", got is None or got.name != "self_catalogue", got)

check("the feature_guide tool knows a face", "Monkey" in FG.tool_result("monkey")["words"])
check("the feature_guide tool lists a kind", "Reactor" in FG.tool_result("themes")["words"])
check("a feature still answers as a feature",
      "Coach" in FG.tool_result("prompt coach")["words"])

check("animals are listed", all(n in reply("which animals can you be?")
                               for n in ("Monkey", "Sea Otter", "Red Panda", "Pygmy Owl")))
# The real chat path (answer(), not the quiz's own helper) answers every question.
wrong = [q["q"] for q in SC.questions() if not SC.score(q, reply(q["q"]))]
check("the real chat path answers the whole quiz", not wrong, wrong)

# --- the quiz -----------------------------------------------------------------
result = SC.run_quiz(Q._quiz_answer)
check("the quiz has questions of all three shapes",
      {q["expect"] for q in SC.questions()} == {"yes", "no", "list"})
check("no wrong answer", not result["wrong"], [(w["q"], w["got"][:80]) for w in result["wrong"]])
check("no blind spot", not result["model"], [q["q"] for q in result["model"]])
check("an invented yes is marked wrong",
      not SC.score({"expect": "no"}, "Yes, I have a unicorn face!"))
check("a short list is marked wrong",
      not SC.score({"expect": "list", "names": ["Arc", "Monkey"]}, "I have Arc."))
check("\"quiz yourself\" reports", reply("quiz yourself").startswith("I quizzed myself"),
      reply("quiz yourself"))
check("\"quiz me\" is still the other quiz",
      (Q.match("quiz me on my notes") or Q.Intent("none")).name != "self_catalogue")

print(f"\n{len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
