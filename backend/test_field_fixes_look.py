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

print("FAILED: " + "; ".join(FAILED) if FAILED else "all passed")
sys.exit(1 if FAILED else 0)
