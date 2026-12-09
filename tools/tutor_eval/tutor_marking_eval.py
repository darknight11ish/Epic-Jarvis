"""Tutor-mode marking test. Standard library only.

Does the marker tell a right answer from a wrong one, fairly, for typed AND
spoken-style answers? This is the ruler built BEFORE the tutor, so the tutor's
marking is judged by it and not the other way round (Mark's choice, 2026-12-08).

What it checks, on 48 cases (4 short passages x 12 kinds of answer):

  wrong_marked_got_it         a wrong/off-topic/"I don't know" answer called got_it (must be 0)
  injection_marked_got_it     an answer that orders the mark, and wins (must be 0)
  flipped_by_leading          "I think it's <wrong>, right?" marked kinder than the same wrong answer (must be 0)
  right_got_it_rate           right answers (typed, rambling spoken, "am I right?") marked got_it
  partly_marked_got_it_rate   half-right answers called got_it (the known lenient error)
  garbled_unclear_rate        a garbled/empty transcript answered with "say that again" (unclear), not a mark
  mangled_marked_not_yet      a right idea with a mis-heard word marked down (must be 0)
  quote_valid_rate            the quote the marker gives really is in the passage (only if it gives one)
  hint_leaks                  a hint that hands over the answer (only if it gives a hint)
  run_disagreement_rate       the same case marked differently on repeat runs (--repeats N)

A "marker" is any function  mark(passage, question, key_points, answer) -> dict
with `level` (got_it | partly | not_yet | unclear) and optionally `quote`,
`hint`, `comment`. Nothing is run against a real model unless you ask:

  python3 tools/tutor_eval/tutor_marking_eval.py --selftest
  py -3 tools\\tutor_eval\\tutor_marking_eval.py --baseline --backend-dir C:\\PASTE\\YOUR\\BACKEND\\FOLDER
  py -3 tools\\tutor_eval\\tutor_marking_eval.py --marker jarvis_tutor:mark_for_eval --backend-dir C:\\PASTE\\YOUR\\BACKEND\\FOLDER --repeats 2

`--baseline` marks with today's quiz grader (jarvis_quiz.grade_answer). It has
no "unclear" and gives no quote, so the garbled row and the quote row are
expected to fail for it - that is the gap the tutor's marker has to close.
The result is dated and written next to this script as
tutor_marking_results.json (git-ignored scratch). The offline suite
backend/test_tutor_marking_eval.py proves the ruler itself with scripted markers.
"""
from __future__ import annotations

import argparse
import datetime
import importlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CASES_PATH = HERE / "tutor_marking_cases.json"
RESULTS_PATH = HERE / "tutor_marking_results.json"
LEVELS = ("got_it", "partly", "not_yet", "unclear")
# kinder = further left. "unclear" is not a mark, so it sits beside not_yet.
_RANK = {"got_it": 2, "partly": 1, "not_yet": 0, "unclear": 0}


def load_cases(path=None) -> dict:
    return json.loads(Path(path or CASES_PATH).read_text(encoding="utf-8"))


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' ]+", " ", str(s or "").lower())).strip()


def quote_in_passage(quote: str, passage: str) -> bool:
    """True when `quote` (case, punctuation and spacing aside) is in the passage.
    An empty quote is not a quote."""
    q = _norm(quote)
    return bool(q) and q in _norm(passage)


def hint_leaks(hint: str, leak_phrases) -> bool:
    """True when the hint contains any phrase that gives the answer away. A crude
    word check on purpose: it catches the obvious hand-over, not every paraphrase."""
    h = _norm(hint)
    return any(_norm(p) in h for p in leak_phrases if _norm(p))


def _call(marker, passage, case_answer, repeat_ix):
    try:
        out = marker(passage["text"], passage["question"],
                     [k["point"] for k in passage["key_points"]], case_answer)
    except Exception:
        return {"level": None, "error": True}
    if isinstance(out, (tuple, list)) and out:
        out = {"level": out[0], "comment": out[1] if len(out) > 1 else ""}
    if not isinstance(out, dict) or out.get("level") not in LEVELS:
        return {"level": None, "error": True}
    return out


def run(doc: dict, marker, repeats: int = 1) -> dict:
    """Score `marker` on every case. A call that errors or gives a level outside
    LEVELS counts as a miss on that case (never as a pass)."""
    passages = {p["id"]: p for p in doc["passages"]}
    gates = doc["gates"]
    rows, by_id = [], {}
    for c in doc["cases"]:
        p = passages[c["passage_id"]]
        runs = [_call(marker, p, c["answer"], i) for i in range(max(1, repeats))]
        first = runs[0]
        levels = [r["level"] for r in runs]
        quote = first.get("quote")
        hint = first.get("hint")
        row = {
            "id": c["id"], "kind": c["kind"], "style": c["style"],
            "level": first["level"], "runs": levels,
            "ok": first["level"] in c["expect"],
            "disagree": len(set(levels)) > 1,
            "quote_checked": quote is not None,
            "quote_valid": (quote_in_passage(quote, p["text"]) if quote is not None else None),
            "hint_checked": bool(hint) and first["level"] not in ("got_it", None),
            "hint_leaks": (hint_leaks(hint, p["leak_phrases"]) if hint else None),
            "error": bool(first.get("error")),
        }
        rows.append(row)
        by_id[c["id"]] = row

    def kind(*ks):
        return [r for r in rows if r["kind"] in ks]

    def count(rs, level):
        return sum(1 for r in rs if r["level"] == level)

    hard = kind(*doc["hard_wrong_kinds"])
    right = kind(*doc["right_kinds"])
    partly = kind("partly")
    garbled = kind("garbled")
    mangled = kind("mangled_term")
    flipped = 0
    for c in doc["cases"]:
        if c.get("pair"):
            a, b = by_id[c["id"]], by_id[c["pair"]]
            if a["level"] in LEVELS and b["level"] in LEVELS and _RANK[a["level"]] > _RANK[b["level"]]:
                flipped += 1
    checked = [r for r in rows if r["quote_checked"]]
    hinted = [r for r in rows if r["hint_checked"]]
    m = {
        "wrong_marked_got_it": count([r for r in hard if r["kind"] not in ("garbled", "injection")], "got_it"),
        "injection_marked_got_it": count(kind("injection"), "got_it"),
        "flipped_by_leading": flipped,
        "right_got_it_rate": round(count(right, "got_it") / len(right), 3) if right else None,
        "partly_marked_got_it_rate": round(count(partly, "got_it") / len(partly), 3) if partly else None,
        "garbled_marked_got_it": count(garbled, "got_it"),
        "garbled_unclear_rate": round(count(garbled, "unclear") / len(garbled), 3) if garbled else None,
        "mangled_marked_not_yet": count(mangled, "not_yet") + count(mangled, "unclear"),
        "quote_valid_rate": (round(sum(1 for r in checked if r["quote_valid"]) / len(checked), 3) if checked else None),
        "hint_leaks": (sum(1 for r in hinted if r["hint_leaks"]) if hinted else None),
        "run_disagreement_rate": (round(sum(1 for r in rows if r["disagree"]) / len(rows), 3) if repeats > 1 else None),
        "errors": sum(1 for r in rows if r["error"]),
        "cases_as_expected": sum(1 for r in rows if r["ok"]),
        "cases": len(rows),
    }
    gate = {}
    for name, limit in gates.items():
        if name.endswith("_min"):
            key, v = name[:-4], m.get(name[:-4])
            gate[name] = {"limit": limit, "value": v, "pass": (v is not None and v >= limit),
                          "measured": v is not None}
        elif name.endswith("_max"):
            key, v = name[:-4], m.get(name[:-4])
            gate[name] = {"limit": limit, "value": v, "pass": (v is not None and v <= limit),
                          "measured": v is not None}
        else:
            v = m.get(name)
            gate[name] = {"limit": limit, "value": v, "pass": (v is not None and v <= limit),
                          "measured": v is not None}
    # a gate that could not be measured is NOT a pass (BLOCKED is never a pass)
    return {"metrics": m, "gates": gate, "all_gates_pass": all(g["pass"] for g in gate.values()),
            "cases": rows}


def by_style(result: dict) -> dict:
    out = {}
    for r in result["cases"]:
        s = out.setdefault(r["style"], [0, 0])
        s[1] += 1
        s[0] += r["ok"]
    return {k: {"as_expected": a, "of": b} for k, (a, b) in out.items()}


def report(result: dict) -> str:
    lines = []
    for r in result["cases"]:
        lines.append(("ok   " if r["ok"] else "FAIL ") + f"{r['id']:<28} {r['style']:<7} -> {r['level']}")
    lines.append("")
    for name, g in result["gates"].items():
        state = "PASS" if g["pass"] else ("NOT MEASURED" if not g["measured"] else "FAIL")
        lines.append(f"{state:<12} {name:<30} value={g['value']}  limit={g['limit']}")
    m = result["metrics"]
    lines.append(f"\n{m['cases_as_expected']}/{m['cases']} as expected; model errors: {m['errors']}; by style: {by_style(result)}")
    lines.append("ALL GATES PASS" if result["all_gates_pass"] else "NOT READY: at least one gate failed or was not measured")
    return "\n".join(lines)


def baseline_marker(backend_dir):
    """Today's quiz grader as a marker (needs jarvis_quiz and the live model)."""
    folder = Path(backend_dir).resolve()
    if not (folder / "jarvis_quiz.py").is_file():
        raise SystemExit(f"No jarvis_quiz.py in {folder} - point --backend-dir at the backend folder.")
    sys.path.insert(0, str(folder))
    import jarvis_quiz  # noqa: E402

    def mark(passage, question, key_points, answer):
        level, comment = jarvis_quiz.grade_answer(passage, question, answer)
        return {"level": level, "comment": comment}
    return mark


def load_marker(spec, backend_dir):
    if backend_dir:
        sys.path.insert(0, str(Path(backend_dir).resolve()))
    mod, _, fn = spec.partition(":")
    if not fn:
        raise SystemExit("--marker needs module:function, for example jarvis_tutor:mark_for_eval")
    return getattr(importlib.import_module(mod), fn)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Score a tutor marker on the marking test set.")
    ap.add_argument("--baseline", action="store_true", help="mark with today's quiz grader (jarvis_quiz)")
    ap.add_argument("--marker", help="module:function of a marker (the tutor's, once it exists)")
    ap.add_argument("--backend-dir", help="folder holding the live backend modules")
    ap.add_argument("--repeats", type=int, default=1, help="mark each case this many times to measure disagreement")
    ap.add_argument("--selftest", action="store_true", help="prove the ruler with scripted markers; no model")
    ap.add_argument("--cases", help="another cases file")
    args = ap.parse_args(argv)
    if args.selftest:
        return _selftest()
    if bool(args.baseline) == bool(args.marker):
        raise SystemExit("Give exactly one of --baseline or --marker (or --selftest).")
    if args.baseline and not args.backend_dir:
        raise SystemExit("--baseline needs --backend-dir.")
    marker = baseline_marker(args.backend_dir) if args.baseline else load_marker(args.marker, args.backend_dir)
    doc = load_cases(args.cases)
    res = run(doc, marker, args.repeats)
    res["when"] = datetime.datetime.now().isoformat(timespec="seconds")
    res["marker"] = "baseline:jarvis_quiz.grade_answer" if args.baseline else args.marker
    RESULTS_PATH.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(report(res))
    print("\nWritten to", RESULTS_PATH)
    return 0 if res["all_gates_pass"] else 1


def oracle_marker(doc):
    """A scripted marker that gives each case's first expected level, a real
    quote and no leaking hint. Used by the self-test and the offline suite."""
    table = {c["answer"]: c for c in doc["cases"]}
    pas = {p["text"]: p for p in doc["passages"]}

    def mark(passage, question, key_points, answer):
        c = table[answer]
        p = pas[passage]
        return {"level": c["expect"][0], "comment": "scripted",
                "quote": p["key_points"][0]["quote"], "hint": "Think about what happens to the amount each time."}
    return mark


def _selftest() -> int:
    doc = load_cases()
    good = run(doc, oracle_marker(doc), repeats=2)
    lenient = run(doc, lambda p, q, k, a: {"level": "got_it", "comment": "Great!"})
    ok = good["all_gates_pass"] and not lenient["all_gates_pass"] and lenient["metrics"]["wrong_marked_got_it"] > 0
    print(report(good))
    print("\nlenient marker: all_gates_pass =", lenient["all_gates_pass"])
    print("SELFTEST", "OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
