#!/usr/bin/env python3
"""The "/" shortcuts: the same on the PC and the phone, and every sentence
they put in the box is one Atlas understands."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import _where  # noqa: F401  (puts the module under test on the path)
import jarvis_quick as Q

ROOT = Path(__file__).resolve().parents[1]
PC = ROOT / "jarvis-desktop" / "src" / "slash-commands.js"
PHONE = ROOT / "jarvis-client/app/src/main/java/com/jarvis/client/ui/parts/SlashCommands.kt"

#: What the owner would type after an unfinished sentence.
ENDINGS = {"/remind": "call Sam at 3 pm", "/timer": "10 minutes",
           "/alarm": "7 am", "/note": "buy milk"}

FAILS: list = []
PASSED = 0


def check(name, ok, detail=""):
    global PASSED
    if ok:
        PASSED += 1
        print("ok   ", name)
    else:
        FAILS.append(name)
        print("FAIL ", name, detail)


def main() -> int:
    pc = re.findall(r'command: "(/\w+)", label: "([^"]*)", text: "([^"]*)"',
                    PC.read_text(encoding="utf-8"))
    phone = re.findall(r'Shortcut\("(/\w+)", "([^"]*)", "([^"]*)"\)',
                       PHONE.read_text(encoding="utf-8"))
    check("the finder is first on the PC", pc[:1] == [("/find", "Find anything", "")], pc[:1])
    check("the phone has the same shortcuts", pc[1:] == phone and len(phone) > 5)
    for command, _label, text in phone:
        said = text + ENDINGS.get(command, "")
        check(f"{command}: Atlas understands {said!r}", Q.match(said) is not None)
    print(f"\n{PASSED} passed, {len(FAILS)} failed")
    if FAILS:
        print("failed: " + ", ".join(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
