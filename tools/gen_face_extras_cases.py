#!/usr/bin/env python3
"""The Face studio's contract, for both apps' tests: what GET /api/face-extras
answers on a fixed day, made by the real code (backend/jarvis_face_extras.py).

    python3 tools/gen_face_extras_cases.py          write both copies
    python3 tools/gen_face_extras_cases.py --check  fail if either is behind
"""
import datetime as dt
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
OUT = [ROOT / "jarvis-desktop/tests/fixtures/face-extras.json",
       ROOT / "jarvis-client/app/src/test/resources/face-extras.json"]


def build() -> str:
    import jarvis_animal as AN
    import jarvis_face_extras as FE
    with tempfile.TemporaryDirectory() as tmp:
        AN._config_dir = lambda: Path(tmp)
        FE.clock = lambda: dt.datetime(2026, 12, 22, 12, 0).timestamp()
        FE.ring = lambda: None
        FE._weather, FE._focus_on = (lambda: ""), (lambda: False)
        import jarvis_face_made as M
        M.clock = FE.clock
        FE.handle_post({"made_save": "Juniper"})        # one saved character, so its list has a row
        FE.handle_post({"made_size_tall": 0.5})          # and a step back
        view = FE.view()
    return json.dumps({"_made_by": "tools/gen_face_extras_cases.py", "view": view, "rules": FE.RULES,
                       "home": FE.HOME, "wears": {k: v[2] for k, v in FE.HOLIDAYS.items()}}, indent=1) + "\n"


def main() -> int:
    text = build()
    if "--check" in sys.argv:
        bad = [str(p.relative_to(ROOT)) for p in OUT if not p.exists() or p.read_text(encoding="utf-8") != text]
        print("FAIL: run python3 tools/gen_face_extras_cases.py - behind: " + ", ".join(bad) if bad else "ok: both copies match")
        return 1 if bad else 0
    for p in OUT:
        p.write_text(text, encoding="utf-8", newline="\n")
        print("wrote", p.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
