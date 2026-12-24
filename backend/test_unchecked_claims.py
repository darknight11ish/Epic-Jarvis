"""test_unchecked_claims.py - a licence nothing read, or a failed check, is
never passed off as checked (field test of 2026-12-23).

    python3 backend/test_unchecked_claims.py

No network, no model.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_claims.py", "jarvis_agent.py", "jarvis_repo_rating.py")

import jarvis_agent as A  # noqa: E402
import jarvis_claims as C  # noqa: E402
import jarvis_repo_rating as R  # noqa: E402

passed = failed = 0


def check(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"ok    {name}")
    else:
        failed += 1
        print(f"FAIL  {name}\n        {detail}")


BAD = {"tool": "feature_guide", "ran": True, "ok": False}
READ = {"tool": "github_read_file", "ran": True, "ok": True}

for said in ("Open WebUI is MIT licensed.", "It's released under the MIT license.",
             "Yes, the licence is Apache 2.0.", "It uses the BSD-3-clause license."):
    check(f"stated with nothing read: {said!r}",
          C.unchecked_claim_line(said, []) == C.UNCHECKED_LICENCE_LINE)
    check("... a failed call is not reading it",
          C.unchecked_claim_line(said, [BAD]) == C.UNCHECKED_LICENCE_LINE)
    check("... nothing to correct once the file was read",
          C.unchecked_claim_line(said, [READ]) == "")
for said in ("A licence says what you may do with code.", "I could not check its licence.",
             "Open the MIT page if you like."):
    check(f"left alone: {said!r}", C.unchecked_claim_line(said, []) == "")
check("a failed check reported as done is corrected",
      C.unchecked_claim_line("A tool check confirmed it.", [BAD] * 3) == C.FAILED_CHECK_LINE)
check("... not when something did work",
      C.unchecked_claim_line("I checked your reminders.",
                             [BAD, {"tool": "list_reminders", "ran": True, "ok": True}]) == "")

ask = [{"role": "system", "content": "s"},
       {"role": "user", "content": "What does its license allow?"}]
check("a licence question gets the note", A.with_licence_note(ask)[1]["content"] == A._LICENCE_NOTE)
other = [{"role": "user", "content": "What time is it?"}]
check("another question is unchanged", A.with_licence_note(other) == other)

why = str(R.rate({"license": {"spdx_id": "NOASSERTION"}}, [], [], found=0, read=0,
                 binaries=0, cut=False))
check("a custom licence is flagged", "not a standard one" in why, why)

print(f"{passed} passed, {failed} failed")
raise SystemExit(1 if failed else 0)
