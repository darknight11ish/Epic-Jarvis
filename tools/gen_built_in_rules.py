#!/usr/bin/env python3
"""Write docs/BUILT-IN-RULES.md, and the copy each app shows on its Help page
(Rules), from backend/jarvis_rules.py.

    py -3 tools/gen_built_in_rules.py

backend/test_rules.py fails when the document and the module disagree.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import jarvis_rules  # noqa: E402

#: The two copies the apps ship (the Help page's "Rules" tab).
APP_COPIES = (ROOT / "jarvis-desktop" / "src" / "built-in-rules.json",
              ROOT / "jarvis-client" / "app" / "src" / "main" / "assets" / "built-in-rules.json")


def app_words() -> str:
    """Titles and plain sentences only: the switches' live state is not here."""
    groups = [{"title": name,
               "rules": [{"title": r["title"], "what": r["what"]}
                         for r in jarvis_rules.RULES if r["group"] == gid]}
              for gid, name in jarvis_rules.GROUPS]
    return json.dumps({"groups": groups}, indent=1, ensure_ascii=False) + "\n"


def main() -> None:
    out = ROOT / "docs" / "BUILT-IN-RULES.md"
    for path, words in [(out, jarvis_rules.doc_words())] + [(p, app_words()) for p in APP_COPIES]:
        path.write_text(words, encoding="utf-8", newline="\n")
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
