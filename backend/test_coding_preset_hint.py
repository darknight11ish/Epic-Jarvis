"""test_coding_preset_hint.py - Atlas offers the Coding preset when GitHub work comes up.

    python3 -B test_coding_preset_hint.py

THE OWNER'S WORDS (2026-12-02): Atlas "should recommend a switch to that preset
when I bring up GitHub work". `jarvis_agent.postscript_lines` now adds ONE plain
line after an answer when the newest message is about GitHub work and the
Coding preset is not in use.

WHAT THIS SUITE PINS
  1. A GitHub message on another preset gets the one-line offer, once per
     conversation, and it names the chat sentence that already switches preset.
  2. Not on Coding already, not twice, not without a conversation id, not for a
     message that is not about GitHub, and never on a crisis turn.
  3. It only OFFERS: nothing is switched, no preset file is written.
  4. The spoken version carries no brackets.
  5. Both copies of jarvis_agent.py (backend/ and jarvis-backend/) carry it.

No socket, no model: only the owner's words, a temp config dir and the preset
file the app itself reads.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-coding-hint-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_LOG_DIR"] = str(_TMP / "logs")
os.environ["JARVIS_NTFY_TOPIC"] = ""
os.environ["JARVIS_FRAMEWORK_TOML"] = str(_TMP / "jarvis-framework.toml")
HERE = Path(__file__).resolve().parent
(_TMP / "jarvis-framework.toml").write_bytes((HERE / "rebuilt" / "jarvis-framework.toml").read_bytes())
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_agent.py", "jarvis_presets.py")
if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))

import types  # noqa: E402

import jarvis_agent as AG  # noqa: E402
import jarvis_presets as P  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok    " if cond else "FAIL  ") + name
          + (f"\n        {detail}" if detail and not cond else ""))


def use_preset(preset_id):
    path = P._choice_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if preset_id is None:
        path.unlink(missing_ok=True)
    else:
        path.write_text(json.dumps({"preset": preset_id}), encoding="utf-8")


def hint(words, cid, **kw):
    AG._CODING_HINTED.pop(cid, None) if kw.pop("fresh", False) else None
    watch = types.SimpleNamespace(newest_own_words=words, conversation_id=cid, cards=None)
    kinds = AG.postscript_lines("Here you go.", (), watch=watch, **kw)
    return [line for kind, line in kinds if kind == "hint"]


def t_a_github_message_on_another_preset_gets_the_offer_once():
    use_preset("general")
    first = hint("list the open pull requests on epic-jarvis", "c-a")
    check("the offer is added once", len(first) == 1 and "Coding preset" in first[0], str(first))
    check("it names the sentence that already switches preset", "switch to the coding preset" in first[0])
    check("a second GitHub message in the same conversation is not nagged",
          hint("merge pull request 12", "c-a") == [])
    check("another conversation is offered it again", len(hint("what is failing on github", "c-b")) == 1)


def t_it_stays_quiet_when_it_should():
    use_preset("coding")
    check("already on Coding: no offer", hint("review my pull request", "c-c") == [])
    use_preset("general")
    check("a message that is not about GitHub: no offer", hint("what is the weather", "c-d") == [])
    check("'merge' on its own is not GitHub work", hint("merge these two lists", "c-d2") == [])
    check("no conversation id: no offer", hint("open an issue on github", "") == [])
    kinds = AG.postscript_lines("Here you go.", (), watch=types.SimpleNamespace(
        newest_own_words="github help", conversation_id="c-e", cards=None), crisis=True)
    check("a crisis turn never gets it", not [1 for k, _ in kinds if k == "hint"])
    use_preset(None)
    check("no preset chosen yet: the offer is made", len(hint("check the CI status on github", "c-f")) == 1)


def t_it_only_offers_and_the_spoken_version_has_no_brackets():
    use_preset("general")
    before = P._choice_path().read_text(encoding="utf-8")
    spoken = hint("what is failing on github", "c-g", spoken=True)
    check("the spoken version has no brackets", len(spoken) == 1 and "(" not in spoken[0] and ")" not in spoken[0], str(spoken))
    check("the written version is in brackets like the other corrections",
          AG.CODING_PRESET_HINT.startswith("(") and AG.CODING_PRESET_HINT.endswith(")"))
    check("the offer switched nothing", P._choice_path().read_text(encoding="utf-8") == before)


def t_both_copies_carry_it():
    a = (HERE / "jarvis_agent.py").read_text(encoding="utf-8")
    b = (HERE.parent / "jarvis-backend" / "jarvis_agent.py").read_text(encoding="utf-8")
    check("backend/ and jarvis-backend/ agree on the hint", "_coding_preset_hint_line" in a and a == b)


if __name__ == "__main__":
    for fn in (t_a_github_message_on_another_preset_gets_the_offer_once, t_it_stays_quiet_when_it_should,
               t_it_only_offers_and_the_spoken_version_has_no_brackets, t_both_copies_carry_it):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
