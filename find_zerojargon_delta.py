#!/usr/bin/env python3
"""find_zerojargon_delta.py - which scanned findings grew over the baseline."""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / "tools"))
import check_zero_jargon as Z  # noqa: E402

report = Z.scan(REPO, REPO / "tools" / "zero-jargon-allow.txt")
base = Z.load_baseline(REPO / "docs" / "REVIEW-8-ZERO-JARGON-BASELINE-2026-10-23.json")
print("baseline keys:", sorted(base)[:12])
today_files = report.get("files") or {}
base_files = base.get("files") or {}
for rel, found in sorted(today_files.items()):
    was = base_files.get(rel)
    n_today = len(found) if isinstance(found, list) else found
    n_was = (len(was) if isinstance(was, list) else was) if was is not None else 0
    if n_today > n_was:
        print(f"GREW {rel}: {n_was} -> {n_today}")
        if isinstance(found, list):
            for f in found:
                print("   ", f)
