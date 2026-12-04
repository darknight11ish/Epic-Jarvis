"""The backend is labelled with the release it was built from (2026-12-03).

    py -3 -B backend/test_update_version_label.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import update_backend as U  # noqa: E402

PASSED, FAILED = [], []


def check(ok, what):
    (PASSED if ok else FAILED).append(what)
    print(("ok    " if ok else "FAIL  ") + what)


def read(release, installed):
    return U.release_stamp_reader(release, lambda exe: installed)("x.exe")


check(read("0.2.605", "0.2.602") == "0.2.605", "the new release's label, not the old app's")
check(read("0.2.605", "0.2.605") == "0.2.605", "the same version stays")
check(read("0.2.605", "0.2.610") == "0.2.610", "a newer installed app is never labelled back")
check(read("0.2.605", None) is None, "no installed desktop, no label")
check(read("", "0.2.602") == "0.2.602", "no release version, the installed app's")

print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
