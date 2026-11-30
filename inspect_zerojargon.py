#!/usr/bin/env python3
"""inspect_zerojargon.py - compare today's findings with the recorded baseline."""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / "tools"))
import check_zero_jargon as Z  # noqa: E402

report = Z.scan(REPO, REPO / "tools" / "zero-jargon-allow.txt")
base = Z.load_baseline(REPO / "docs" / "REVIEW-8-ZERO-JARGON-BASELINE-2026-10-23.json")
print("today keys:", list(report))
print("today findings sample:", report["findings"][:2])
print("base findings sample:", base["findings"][:2])
print("today counts:", {k: len(v) if isinstance(v, list) else v for k, v in report.items() if k in ("findings",)})
print("base counts:", {k: len(v) if isinstance(v, list) else v for k, v in base.items() if k in ("findings",)})
