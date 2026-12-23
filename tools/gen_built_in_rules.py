#!/usr/bin/env python3
"""Write docs/BUILT-IN-RULES.md from backend/jarvis_rules.py.

    py -3 tools/gen_built_in_rules.py

backend/test_rules.py fails when the document and the module disagree.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import jarvis_rules  # noqa: E402

out = ROOT / "docs" / "BUILT-IN-RULES.md"
out.write_text(jarvis_rules.doc_words(), encoding="utf-8", newline="\n")
print(f"wrote {out}")
