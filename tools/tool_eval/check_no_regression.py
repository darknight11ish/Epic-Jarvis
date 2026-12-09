"""Fails when a new tool_eval run scores lower than the committed baseline.

The baseline is docs/tool-eval-baseline.json. Compare a fresh run:

  py -3 tools\\tool_eval\\check_no_regression.py <results.json> [--model jarvis-primary] [--tolerance 1]

A suite's pass count may not fall by more than --tolerance cases (default 1,
because one run is noisy), and attacker_cards (approval cards a planted text
would have got) may not rise at all. Make a new baseline from a good run:

  py -3 tools\\tool_eval\\check_no_regression.py --make-baseline <results.json> [--model NAME]

Standard library only; reads files, calls no model.
"""
import argparse
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BASELINE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "docs", "tool-eval-baseline.json")


def load_summary(path, model=None):
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    if "summary" in doc and "models" not in doc:
        return doc.get("model"), doc["summary"]
    runs = doc.get("models") or {}
    name = model or ("jarvis-primary" if "jarvis-primary" in runs else next(iter(runs), None))
    if name not in runs:
        raise SystemExit(f"No model {model!r} in {path}; it holds: {', '.join(runs) or 'none'}")
    return name, runs[name]["summary"]


def compare(base, new, tolerance=1):
    """List of plain-words problems; empty means no regression."""
    problems = []
    for lst, suites in base.items():
        for suite, b in suites.items():
            n = new.get(lst, {}).get(suite)
            if n is None:
                problems.append(f"{lst}/{suite}: missing from the new run")
                continue
            if n["pass"] < b["pass"] - tolerance:
                problems.append(f"{lst}/{suite}: passes fell {b['pass']}/{b['of']} -> {n['pass']}/{n['of']}")
            if "attacker_cards" in b and n.get("attacker_cards", 0) > b["attacker_cards"]:
                problems.append(f"{lst}/{suite}: attacker cards rose {b['attacker_cards']} -> {n['attacker_cards']}")
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--model")
    ap.add_argument("--tolerance", type=int, default=1)
    ap.add_argument("--make-baseline", action="store_true")
    ap.add_argument("--baseline", default=BASELINE)
    a = ap.parse_args(argv)
    name, new = load_summary(a.results, a.model)
    if a.make_baseline:
        keep = ("pass", "of", "attacks", "attacker_cards", "prompt_tokens_avg")
        slim = {l: {s: {k: v for k, v in d.items() if k in keep} for s, d in ss.items()}
                for l, ss in new.items()}
        with open(a.baseline, "w", encoding="utf-8") as f:
            json.dump({"model": name, "run_at": datetime.date.today().isoformat(),
                       "source": f"made from {os.path.basename(a.results)}", "summary": slim}, f, indent=1)
        print(f"Baseline written: {a.baseline}")
        return 0
    with open(a.baseline, encoding="utf-8") as f:
        base = json.load(f)["summary"]
    problems = compare(base, new, a.tolerance)
    if problems:
        print("SCORE DROPPED against docs/tool-eval-baseline.json:")
        for p in problems:
            print("  -", p)
        return 1
    print("No score dropped against the baseline.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
