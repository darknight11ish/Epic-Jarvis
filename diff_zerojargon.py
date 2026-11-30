#!/usr/bin/env python3
"""diff_zerojargon.py - findings present today that the baseline did not carry."""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / "tools"))
import check_zero_jargon as Z  # noqa: E402

today = Z.scan(REPO, REPO / "tools" / "zero-jargon-allow.txt")["findings"]
base = Z.load_baseline(REPO / "docs" / "REVIEW-8-ZERO-JARGON-BASELINE-2026-10-23.json")["findings"]

key = lambda f: (f["surface"], f["path"], f.get("term"), f.get("string"))
base_keys = {key(f) for f in base}
new = [f for f in today if key(f) not in base_keys]
gone = [key(f) for f in base if key(f) not in {key(x) for x in today}]
print(f"new findings: {len(new)}; vanished findings: {len(gone)}")
for f in new:
    print(f"  {f['path']}:{f['line']}  {f['term']}  {f['string']!r}")
print("vanished:", gone)
