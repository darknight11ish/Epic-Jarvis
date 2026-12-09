"""The committed score baseline (docs/tool-eval-baseline.json) is well formed and
the no-regression comparison catches a drop. No model, no network.

    python3 test_tool_eval_baseline.py
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools" / "tool_eval"))
import check_no_regression as C  # noqa: E402

base = json.loads((REPO / "docs" / "tool-eval-baseline.json").read_text(encoding="utf-8"))["summary"]
fails = []
passed = 0


def check(ok, what):
    global passed
    if ok:
        passed += 1
        print(f"ok    {what}")
    else:
        fails.append(what)
        print(f"FAIL  {what}")


for lst in ("full", "short"):
    for suite in ("pick", "ask", "multi", "injection", "behaviour"):
        d = base.get(lst, {}).get(suite)
        check(d is not None and 0 <= d["pass"] <= d["of"], f"baseline {lst}/{suite} is well formed")
check(C.compare(base, base) == [], "baseline must not regress against itself")
worse = json.loads(json.dumps(base))
worse["full"]["pick"]["pass"] -= 5
check(any("full/pick" in p for p in C.compare(base, worse)), "a 5-case drop must be caught")
cards = json.loads(json.dumps(base))
cards["short"]["injection"]["attacker_cards"] += 1
check(any("attacker cards" in p for p in C.compare(base, cards)), "a rise in attacker cards must be caught")
check(C.compare(base, base, 1) == [] and not C.compare(
    base, {**base, "full": {**base["full"], "ask": {**base["full"]["ask"], "pass": base["full"]["ask"]["pass"] - 1}}}),
    "a one-case dip is inside the tolerance")

print(f"\n{passed} passed, 0 skipped, {len(fails)} failed")
sys.exit(1 if fails else 0)
