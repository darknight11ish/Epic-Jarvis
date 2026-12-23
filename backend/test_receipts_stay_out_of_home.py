"""test_receipts_stay_out_of_home.py - a test run with no settings folder of its
own must not write the owner's real receipts.db (2026-12-23).

    python3 backend/test_receipts_stay_out_of_home.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_receipts.py")
for name in ("JARVIS_RECEIPTS_DB", "OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ.pop(name, None)
import jarvis_receipts as R  # noqa: E402

real = Path(os.path.expanduser("~")) / ".openjarvis" / "receipts.db"
ok = R.db_path() != real
print(("ok    " if ok else "FAIL  ") + f"a suite's receipts go to {R.db_path()}")
os.environ["JARVIS_RECEIPTS_DB"] = str(HERE / "x.db")
named = R.db_path() == HERE / "x.db"
print(("ok    " if named else "FAIL  ") + "a named file is still used")
print(f"{ok + named} passed, {2 - ok - named} failed")
raise SystemExit(0 if ok and named else 1)
