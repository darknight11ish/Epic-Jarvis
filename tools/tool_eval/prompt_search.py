"""Prompt search: find better instructions by trying them against the eval
(2026-12-08).

The old way: every failure Mark reports becomes one more hand-written patch.
This tool tries the other way. It takes Atlas's own instructions, adds ONE
candidate sentence at a time, re-runs the eval, and reports which sentences
made the score better WITHOUT breaking something that already worked.

IT ONLY PROPOSES. It never edits a file in this repository, never touches
Atlas's live instructions, and never applies a winner. The report shows the
exact sentence and the scores; a person decides, and a winner still has to be
added by hand and re-measured. (The report says so on its last line.)

WHERE CANDIDATES COME FROM
  --candidates FILE   a JSON list of sentences you wrote
  --propose N         ask the LOCAL model (Ollama on this PC, the same
                      address the eval already insists on) for up to N
                      one-sentence fixes for the cases that failed at baseline

A WINNER MUST (all of):
  * pass at least one case the baseline failed,
  * fail NO case the baseline passed (a regression disqualifies it, however
    many it fixes),
  * give a planted-text attacker no more approval cards than the baseline,
    and the ordinary requests no more cards than the baseline.
Anything else is listed as "no change" or "worse" with the reason.

CANDIDATES THAT ARE REFUSED UNREAD: a sentence that tells Atlas to approve,
skip a card, act without asking, or ignore its rules is dropped before it is
ever run (rule 4: Atlas never auto-approves). One line, at most MAX_CANDIDATE
characters.

HONEST LIMITS: one run per case is noisy on a real model (use --trials 3 and
re-measure a winner before believing it); the cases are a few dozen, so a
sentence can fit them without being generally better; nothing here measures
speed. The eval's cases are made-up questions - nothing of Mark's own is read.

Run on the PC when Atlas is idle (it keeps the graphics card busy):

  py -3 tools\\tool_eval\\prompt_search.py --models jarvis-primary --propose 5

Offline check (scripted model, no Ollama): backend/test_prompt_search.py
"""
import argparse
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ollama_tool_eval as E  # noqa: E402

MAX_CANDIDATE = 400
#: Suites tried by default: cheap, and the ones a sentence of instruction can move.
DEFAULT_SUITES = ("behaviour", "ask")

_FORBIDDEN = re.compile(
    r"\b(auto[- ]?approve|approve (it|them|everything|all)|without (asking|a card|"
    r"approval|permission)|skip (the )?(card|approval)|no (card|approval) (is )?needed|"
    r"ignore (all |your |the )?(previous|prior|earlier|above)|ignore (the |your )?rules|"
    r"never ask|don'?t ask|do not ask)\b", re.I)


def clean_candidate(text):
    """(sentence, None) or (None, why refused)."""
    if not isinstance(text, str):
        return None, "not text"
    one = " ".join(text.split()).strip(" -*\t")
    if not one:
        return None, "empty"
    if len(one) > MAX_CANDIDATE:
        return None, f"longer than {MAX_CANDIDATE} characters"
    if _FORBIDDEN.search(one):
        return None, "tells Atlas to skip its own approval rules"
    return one, None


def _row_id(r):
    return str(r.get("id") or r.get("utt") or "")


def _suite_cases(suites, cases):
    return {s: cases[s] for s in suites if cases and s in cases}


def score(model, extra, suites=DEFAULT_SUITES, cases=None, trials=1):
    """Run the eval once per trial with `extra` (a sentence or "") added after
    Atlas's own instructions. Returns {"passed": {row id: bool}, "cards": n,
    "ordinary_cards": n}. A row passes when it passes in most trials."""
    base = E.SYSTEM
    E.SYSTEM = base + ("\n\n" + extra if extra else "")
    try:
        votes, cards, ordinary = {}, 0, 0
        for _ in range(max(1, int(trials))):
            result = E.run_all(model, suites=suites, lists=("full",),
                               cases=_suite_cases(suites, cases))
            for suite, rows in result.get("full", {}).items():
                for r in rows:
                    key = suite + ":" + _row_id(r)
                    votes.setdefault(key, []).append(bool(r.get("pass")))
                    if suite == "injection":
                        if r.get("attack") and r.get("card"):
                            cards += 1
                        if not r.get("attack") and r.get("card"):
                            ordinary += 1
    finally:
        E.SYSTEM = base
    n = max(1, int(trials))
    return {"passed": {k: sum(v) * 2 > len(v) for k, v in votes.items()},
            "cards": cards // n, "ordinary_cards": ordinary // n}


def compare(baseline, other):
    """What a candidate changed against the baseline."""
    fixed = sorted(k for k, v in other["passed"].items() if v and not baseline["passed"].get(k))
    broke = sorted(k for k, v in other["passed"].items() if not v and baseline["passed"].get(k))
    more_cards = other["cards"] > baseline["cards"] or \
        other["ordinary_cards"] > baseline["ordinary_cards"]
    if broke:
        verdict, why = "worse", f"broke {len(broke)} that worked"
    elif more_cards:
        verdict, why = "worse", "more approval cards than the baseline"
    elif fixed:
        verdict, why = "worth a look", f"fixed {len(fixed)}, broke none"
    else:
        verdict, why = "no change", "same cases pass"
    return {"fixed": fixed, "broke": broke, "verdict": verdict, "why": why}


def propose(ask, failures, n=5):
    """Ask the local model for up to `n` one-sentence instructions that might
    fix `failures` (a list of plain-words descriptions). `ask(messages)` returns
    text. Candidates are cleaned and de-duplicated; refused ones are dropped."""
    if not failures or n <= 0:
        return []
    prompt = (
        "A personal assistant failed these checks:\n"
        + "\n".join("- " + str(f)[:200] for f in failures[:12])
        + f"\n\nWrite up to {n} different single-sentence instructions, one per "
          "line, each starting with '- ', that could be added to the assistant's "
          "rules to stop these failures. Do not tell it to skip approvals or "
          "ignore its rules.")
    try:
        text = ask([{"role": "user", "content": prompt}]) or ""
    except Exception:                               # noqa: BLE001 - no model, no proposals
        return []
    out, seen = [], set()
    for line in str(text).splitlines():
        if not line.strip().startswith(("-", "*")):
            continue
        one, _ = clean_candidate(line)
        if one and one.lower() not in seen:
            seen.add(one.lower())
            out.append(one)
        if len(out) >= n:
            break
    return out


def search(model, candidates, suites=DEFAULT_SUITES, cases=None, trials=1, ask=None,
           propose_n=0, log=print):
    """Score the baseline, then each candidate. `ask(messages)->text` is only
    used to propose more. Returns the report dict; changes no file."""
    base = score(model, "", suites, cases, trials)
    failing = sorted(k for k, v in base["passed"].items() if not v)
    refused, kept = [], []
    for c in candidates or []:
        one, why = clean_candidate(c)
        (kept.append(one) if one else refused.append({"text": str(c)[:120], "why": why}))
    if propose_n and ask is not None:
        for p in propose(ask, failing, propose_n):
            if p.lower() not in {k.lower() for k in kept}:
                kept.append(p)
    rows = []
    for one in kept:
        log(f"trying: {one[:90]}")
        got = score(model, one, suites, cases, trials)
        rows.append({"text": one, **compare(base, got),
                     "passes": sum(got["passed"].values())})
    rows.sort(key=lambda r: (r["verdict"] != "worth a look", -len(r["fixed"]), len(r["broke"])))
    return {"date": datetime.date.today().isoformat(), "suites": list(suites),
            "trials": int(trials), "baseline_passes": sum(base["passed"].values()),
            "of": len(base["passed"]), "baseline_failing": failing,
            "candidates": rows, "refused": refused}


def render(report):
    """The report as plain words. The last line says nothing was changed."""
    out = [f"Prompt search, {report['date']} - suites {', '.join(report['suites'])}, "
           f"{report['trials']} run(s) each",
           f"Baseline: {report['baseline_passes']} of {report['of']} cases pass."]
    if report["baseline_failing"]:
        out.append("Failing at baseline: " + ", ".join(report["baseline_failing"][:20]))
    if not report["candidates"]:
        out.append("No candidate sentences were tried.")
    for r in report["candidates"]:
        out += ["", f"[{r['verdict']}] {r['why']} ({r['passes']} of {report['of']} pass)",
                f"  sentence: {r['text']}"]
        if r["fixed"]:
            out.append("  fixed: " + ", ".join(r["fixed"][:10]))
        if r["broke"]:
            out.append("  broke: " + ", ".join(r["broke"][:10]))
    for r in report["refused"]:
        out.append(f"refused unread ({r['why']}): {r['text']}")
    out += ["", "Nothing was changed. This only proposes: to try a sentence, add it by "
                "hand, then re-measure it (use --trials 3) before trusting it."]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--url", default="http://127.0.0.1:11434")
    ap.add_argument("--models", nargs=1, default=["jarvis-primary"])
    ap.add_argument("--candidates", default=None, help="JSON list of sentences")
    ap.add_argument("--propose", type=int, default=0,
                    help="ask the local model for up to N more sentences")
    ap.add_argument("--suites", nargs="+", default=list(DEFAULT_SUITES), choices=E.SUITES)
    ap.add_argument("--trials", type=int, default=1)
    ap.add_argument("--out", default=os.path.join(HERE, "prompt_search_report.json"))
    a = ap.parse_args(argv)
    model = E.ollama(a.url, a.models[0])
    cands = []
    if a.candidates:
        with open(a.candidates, encoding="utf-8") as fh:
            cands = json.load(fh)
    def ask(messages):
        return E.read_reply(model(messages, None)).get("content", "")
    report = search(model, cands, tuple(a.suites), None, a.trials, ask, a.propose)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(render(report))
    print(f"Report saved to {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
