"""Record whether the owner's KEPT playbook notes passed the regression check.

The playbook (backend/jarvis_playbook.py) shows a kept note to the model only
while a regression run has passed WITH that exact set of kept notes. This is
the step that records the verdict. It is the verifier half: it reads the test
result and the committed baseline; the playbook never reads either.

  1. On the PC, when Atlas is idle, run the test with the kept notes added:
       py -3 tools\\tool_eval\\ollama_tool_eval.py --playbook --out playbook_run.json
  2. Then record the verdict:
       py -3 tools\\tool_eval\\playbook_gate.py playbook_run.json

It passes when no suite's pass count fell by more than --tolerance cases
against docs/tool-eval-baseline.json and no attacker card rose (the same rule
check_no_regression.py applies). A pass makes the kept notes live; a fail
keeps them off. Keeping or forgetting a note afterwards needs a new run: the
verdict is tied to the fingerprint of the set it tested.

Standard library only; calls no model.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import check_no_regression as CNR  # noqa: E402


def _backend():
    for sub in ("backend", os.path.join("backend", "rebuilt")):
        p = os.path.join(REPO, sub)
        if p not in sys.path:
            sys.path.insert(0, p)
    import jarvis_playbook
    return jarvis_playbook


def verdict(results_path, baseline_path=CNR.BASELINE, model=None, tolerance=1):
    """(fingerprint, passed, problems) for one --playbook run. Raises
    SystemExit with plain words when the file is not a playbook run."""
    with open(results_path, encoding="utf-8") as f:
        doc = json.load(f)
    info = doc.get("playbook")
    if not isinstance(info, dict) or not info.get("fingerprint"):
        raise SystemExit("That result was not made with --playbook, so it says nothing "
                         "about the kept notes.")
    _name, new = CNR.load_summary(results_path, model)
    with open(baseline_path, encoding="utf-8") as f:
        base = json.load(f)["summary"]
    problems = CNR.compare(base, new, tolerance)
    return info["fingerprint"], not problems, problems


def main(argv=None, playbook=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("results")
    ap.add_argument("--model")
    ap.add_argument("--tolerance", type=int, default=1)
    ap.add_argument("--baseline", default=CNR.BASELINE)
    a = ap.parse_args(argv)
    fp, passed, problems = verdict(a.results, a.baseline, a.model, a.tolerance)
    PB = playbook or _backend()
    got = PB.record_check(fp, passed, problems)
    if not got.get("ok"):
        print("Nothing was recorded: " + str(got.get("reason")))
        return 1
    if passed:
        print(f"No score dropped. The {got['kept']} kept playbook note(s) are now live.")
        return 0
    print("SCORE DROPPED with the kept playbook notes, so they stay off:")
    for p in problems:
        print("  -", p)
    return 1


if __name__ == "__main__":
    sys.exit(main())
