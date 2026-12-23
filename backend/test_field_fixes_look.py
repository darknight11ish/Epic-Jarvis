"""Field test of 2026-12-22: colour and text-size asks, and where switches are.

    python -B backend/test_field_fixes_look.py
"""
from __future__ import annotations

import sys

import _where  # noqa: F401  (puts the backend folder on the path)
import jarvis_agent as AG
import jarvis_quick as Q

FAILED: list = []


def check(name, cond, detail=""):
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + ("" if cond else f"\n        {detail}"))
    if not cond:
        FAILED.append(name)


got = Q.match("make everything look green instead of blue")
check("a colour ask is answered in code", got is not None and got.name == "colour_ask", got)
got = Q.match("the text is too small for me can you make it bigger")
check("too small for me makes the text bigger",
      got is not None and got.f == {"key": "text_size", "value": "bigger"}, got)
check("a switched-off tool points at a page that exists",
      "Settings, What asks first" in AG.OFF_TOOL_CORRECTION, AG.OFF_TOOL_CORRECTION)

for words in ("it's too small for me", "this is too small for me to read",
              "I can't read this, it's too small"):
    got = Q.match(words)
    check(f"{words!r} makes the text bigger",
          got is not None and got.f == {"key": "text_size", "value": "bigger"}, got)
for words in ("change the font to something else", "can you use a different font"):
    got = Q.match(words)
    check(f"{words!r} says there is no font choice", got is not None and got.name == "font_ask", got)
check("a font size is still a text size",
      Q.match("change the font to large").f == {"key": "text_size", "value": "120"})
check("a plain \"I can't read this\" is left to the model", Q.match("I can't read this") is None)

print("FAILED: " + "; ".join(FAILED) if FAILED else "all passed")
sys.exit(1 if FAILED else 0)
