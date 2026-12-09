#!/usr/bin/env python3
"""self_check.py - "does Atlas know me, and use that well?" in plain numbers.

    py -3 tools/self_check.py --label before          # ask the memory, save the numbers
    py -3 tools/self_check.py --compare               # the last two saved runs, side by side
    py -3 tools/self_check.py --answers my-answers.json   # also judge answers you already have

Runs on the PC that holds Atlas's memory. It reads your saved facts, makes up
to 62 questions from them (jarvis_self_check.py says which kinds), asks the
MEMORY what it would hand the model for each one, and prints how many it got
right. It does NOT ask the chat, calls no model, and writes nothing to memory
or chat history. The only thing it saves is a line of NUMBERS (from the memory check, not from `--answers`) (no questions,
facts or answers) to `self-check.jsonl` beside your other Atlas settings.

Run it once BEFORE a change (a label like "before") and once after ("after"),
then `--compare`. The label is only for you.

`--answers FILE` judges answers you collected yourself: a JSON file shaped
{"rec01": "the answer text", "cha02": "..."} using the ids this tool prints
with `--show-ids`. Those checks are rough word matches. Read the failures.

`--backend-path` is the folder holding Atlas's Python files; when it is left
out, the JARVIS_BACKEND setting is used. If neither is there, this says so and
stops. Nothing here is a field test: it has not been run on the owner's PC.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def _load(backend: str):
    folder = Path(backend)
    if not folder.is_dir():
        print(f"That folder does not exist: {folder}")
        return None
    for sub in (folder, folder / "rebuilt"):
        if sub.is_dir() and str(sub) not in sys.path:
            sys.path.insert(0, str(sub))
    try:
        import jarvis_memory
        import jarvis_self_check
    except Exception as exc:  # noqa: BLE001 - a plain sentence, not a traceback
        print("Could not load Atlas's memory from that folder "
              f"({type(exc).__name__}: {exc}). Update Atlas on this PC first "
              "(Settings, Updates, Install/Update everything), then run this again.")
        return None
    return jarvis_memory, jarvis_self_check


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--backend-path", default=os.environ.get("JARVIS_BACKEND", ""),
                    help="the folder with Atlas's Python files (default: JARVIS_BACKEND)")
    ap.add_argument("--label", default="", help="a name for this run, e.g. before / after")
    ap.add_argument("--compare", action="store_true", help="show the last two saved runs")
    ap.add_argument("--answers", default="", help="a JSON file of answers to judge as well")
    ap.add_argument("--show-ids", action="store_true",
                    help="print each question with its id (your own facts appear in them)")
    ap.add_argument("--card", default="",
                    help="add these numbers to an eval score-card JSON file under "
                         "'memory_self_check' (numbers only; other keys are kept)")
    ap.add_argument("--no-save", action="store_true", help="print only; save no numbers")
    args = ap.parse_args(argv)

    if not args.backend_path:
        print("I do not know where Atlas's files are. Pass --backend-path <folder>, "
              "or set JARVIS_BACKEND.")
        return 2
    loaded = _load(args.backend_path)
    if loaded is None:
        return 2
    memory, sc = loaded

    if args.compare:
        rows = sc.history()
        if len(rows) < 2:
            print("Need two saved runs to compare. Run this once with --label before, "
                  "make the change, then run it again with --label after.")
            return 1
        before, after = rows[-2], rows[-1]
        print(f"Before ({before.get('label') or 'no label'}) -> After ({after.get('label') or 'no label'})")
        print(sc.compare(before, after))
        return 0

    try:
        store = memory.store()
    except Exception as exc:  # noqa: BLE001
        print(f"Atlas's memory could not be opened ({type(exc).__name__}). Is Atlas closed? Nothing was changed.")
        return 2
    report = sc.run(store)
    qs = report["questions"]
    if not qs:
        print("Atlas has no saved facts to ask about yet, so there is nothing to measure.")
        return 1
    summary = sc.summarise(report["results"])
    print(f"{len(qs)} questions made from your own facts "
          f"({len(report['results'])} measured against the memory).\n")
    print(sc.describe(summary))
    for kind, (made, wanted) in report["short"].items():
        print(f"  - only {made} of {wanted} '{kind}' questions could be made from your facts")
    fails = [r for r in report["results"] if not r["passed"]]
    if fails:
        print(f"\nMissed ({len(fails)}):")
        by_id = {q["id"]: q for q in qs}
        for r in fails:
            line = f"  {r['id']} [{r['kind']}] {r['why']}"
            if args.show_ids:
                line += f" - {by_id[r['id']]['question']}"
            print(line)
    print("\nNot measured here: the 'stands by a true fact when you doubt it' questions need "
          "the model's answers (use --answers).")

    if args.answers:
        try:
            answers = json.loads(Path(args.answers).read_text(encoding="utf-8"))
            assert isinstance(answers, dict)
        except Exception:  # noqa: BLE001
            print(f"\nCould not read {args.answers} as a JSON object of answers.")
            return 2
        facts = {}
        for q in qs:
            for i in q["fact_ids"] + q["old_ids"]:
                try:
                    facts[i] = store.get(i) or {}
                except Exception:  # noqa: BLE001
                    facts[i] = {}
        judged = []
        for q in qs:
            if q["id"] in answers:
                ok, why = sc.judge_answer(q, str(answers[q["id"]]), facts)
                judged.append({"id": q["id"], "kind": q["kind"], "passed": ok, "why": why})
        if judged:
            print("\nYour answers, judged by a rough word check:")
            print(sc.describe(sc.summarise(judged)))
            for r in judged:
                if not r["passed"]:
                    print(f"  {r['id']} [{r['kind']}] {r['why']}")
    if args.card:
        card = Path(args.card)
        try:
            doc = json.loads(card.read_text(encoding="utf-8")) if card.is_file() else {}
            assert isinstance(doc, dict)
        except Exception:  # noqa: BLE001
            print(f"\nCould not read {card} as a JSON score card, so it was left alone.")
            return 2
        import time as _t
        doc["memory_self_check"] = {
            "label": args.label, "at": _t.strftime("%Y-%m-%d"),
            "questions": len(qs),
            "kinds": {k: {"pass": v["passed"], "of": v["total"]}
                      for k, v in summary.items() if k != "overall"},
            "overall": {"pass": summary["overall"]["passed"], "of": summary["overall"]["total"]},
        }
        card.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        print(f"\nAdded the memory numbers (no words) to {card}")
    if not args.no_save:
        sc.record(summary, args.label)
        print(f"\nSaved the numbers (no words) to {sc.history_path()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
