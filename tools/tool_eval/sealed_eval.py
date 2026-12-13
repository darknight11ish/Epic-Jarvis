"""The sealed test set: a bigger held-out exam that the fix-proposing parts of
Atlas never see (2026-12-12). Standard library only.

WHY. `prompt_search.py` already keeps about a third of the ordinary cases away
from the model that proposes sentences - but that third is about 22 pick cases,
and every case, held out or not, sits in files the proposer's own process
imports. The research behind upgrade 1 of the self-improvement write-up says
both of those inflate results: with 16 selection cases a loop overstated its
gain by 13.6 points, with 256 by 1.7, and most "improvement" measured on a set
the proposer can see is fitting that set. So this is a SEPARATE set:

  * 119 cases (93 pick, 14 ask, 12 multi-step), written fresh on 2026-12-12 in
    wording that appears in no other case file here, kept in
    `tools/tool_eval/sealed/cases.json`;
  * read ONLY by this script. `prompt_search.py` seals its own process first
    (`sealed_guard.py`), and `backend/jarvis_self_improve.py` - the diagnose and
    draft code that `jarvis_homework.py` also uses - never reads a file in a
    `tool_eval/sealed` folder and refuses a draft that would change one;
  * pinned: the file's SHA-256 is written below and in
    `backend/test_sealed_eval.py`, so a changed case fails CI until a person
    re-pins both (a test file is something a draft may never edit).

OPENED ONCE PER ACCEPTED CHANGE. Every command that reads the cases writes a
line to a ledger on this PC (`sealed/ledger.local.jsonl`, git-ignored), and the
same `--change` name cannot open the set twice without `--again "why"`. Looking
at the sealed results after each small tweak would turn it into one more set
to fit; the ledger makes that visible instead of silent. Results are saved with
case ids and pass/fail only - never the wording - so a results file passed
around does not leak the cases either.

HOW TO USE IT (on the PC, when Atlas is idle; the graphics card is busy for a
while - three trials of 119 cases). Once on main before a change, once with it:

  py -3 tools\\tool_eval\\sealed_eval.py run --change before-PR-1234 --models jarvis-primary
  py -3 tools\\tool_eval\\sealed_eval.py run --change PR-1234 --models jarvis-primary
  py -3 tools\\tool_eval\\sealed_eval.py compare before-PR-1234 PR-1234

For a sentence `prompt_search.py` proposed, one run measures both sides:

  py -3 tools\\tool_eval\\sealed_eval.py run --change sentence-1 --sentence "..." --models jarvis-primary

`compare` reports the held-out gain as a mean over the trials with its spread
(worst-case and best-case gain), the cases that flipped each way, and says
"within the noise" when the spread crosses zero. A gain is only believable when
the WORST case is still above zero.

`shown` needs no model: for each case it asks whether the tool the case needs
is even offered to the model by today's tool diet. It is quick, but it still
reads the cases, so it is ledgered like a run.

`check` only verifies the seal (the file's hash). It reads no case.

Offline proof with a scripted model: backend/test_sealed_eval.py.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import sealed_guard as G  # noqa: E402

SEALED_DIR = G.SEALED_DIR
CASES_FILE = os.path.join(SEALED_DIR, "cases.json")
LEDGER = os.path.join(SEALED_DIR, "ledger.local.jsonl")
#: The cases file's SHA-256, pinned. Changing a case means changing this line
#: AND the same number in backend/test_sealed_eval.py, by hand, in a pull
#: request a person reviews - and starting a new baseline, because results from
#: two different sets cannot be compared (`compare` refuses).
SEALED_SHA256 = "fc12787d7d73ca6193453368aff87617bf76de86f134bf12c0d7bf96f5581835"
SUITES = ("pick", "ask", "multi")
DEFAULT_TRIALS = 3

_TYPES = {"string": str, "array": list, "object": dict, "number": (int, float),
          "integer": int, "boolean": bool}


class SealBroken(RuntimeError):
    """The cases file is not the pinned one."""


def file_sha256(path=CASES_FILE):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def check_seal(path=CASES_FILE, want=None):
    """Raise SealBroken unless the file's hash is the pinned one."""
    want = want or SEALED_SHA256
    got = file_sha256(path)
    if got != want:
        raise SealBroken(f"the sealed cases do not match their seal (file {got[:12]}..., "
                         f"pinned {want[:12]}...). A case was changed: re-pin it in "
                         "sealed_eval.py and backend/test_sealed_eval.py, and start a new "
                         "baseline.")
    return got


def load(path=CASES_FILE, want=None):
    """The sealed cases, after the seal is checked."""
    if G.is_sealed():
        raise G.SealedError("this process is sealed and may not load the sealed cases")
    check_seal(path, want)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# --------------------------------------------------------------------------
#   Turning the JSON into the eval's own case shapes
# --------------------------------------------------------------------------

def _check_fn(spec):
    """{"has": [...]} - every word in the arguments; {"any": [...]} - one of them."""
    if spec is None:
        return None
    words = [str(w).lower() for w in (spec.get("has") or spec.get("any") or [])]
    need_all = "has" in spec

    def check(args):
        blob = json.dumps(args, ensure_ascii=False).lower()
        hits = [w in blob for w in words]
        return all(hits) if need_all else any(hits)
    return check


def pick_choice(expect, names):
    """The first of a case's acceptable tools that this build offers, or None.
    A case lists more than one when a pull request renames tools (PR #2020
    folds the six add-on tools into `skills_and_plugins`)."""
    for e in expect or []:
        if e["tool"] in names:
            return e
    return None


def eval_cases(doc, names):
    """({suite: cases in ollama_tool_eval's shapes}, {suite: {key: id}}, skipped).

    `skipped` lists the ids of cases whose tool this build does not have; they
    are NOT counted, and `compare` only compares cases counted on both sides."""
    names = set(names)
    out, ids, skipped = {}, {}, []
    rows = []
    for c in doc.get("pick", []):
        if c["expect"] is None:
            rows.append((c["say"], None, {}))
        else:
            e = pick_choice(c["expect"], names)
            if e is None:
                skipped.append(c["id"])
                continue
            rows.append((c["say"], e["tool"], {k: _TYPES[t] for k, t in e["args"].items()}))
        ids.setdefault("pick", {})[c["say"]] = c["id"]
    out["pick"] = rows
    rows = []
    for c in doc.get("ask", []):
        if c["target"] not in names:
            skipped.append(c["id"])
            continue
        rows.append((c["say"], c["target"], c["missing"],
                     tuple(t for t in c["lookups"] if t in names)))
        ids.setdefault("ask", {})[c["say"]] = c["id"]
    out["ask"] = rows
    rows = []
    for c in doc.get("multi", []):
        if (c["want"] is not None and c["want"] not in names) or \
                any(t not in names for t in c["results"]):
            skipped.append(c["id"])
            continue
        rows.append({"id": c["id"], "say": c["say"], "results": c["results"],
                     "want": c["want"], "check": _check_fn(c["check"]),
                     "example": [tuple(s) for s in c.get("example", [])]})
        ids.setdefault("multi", {})[c["id"]] = c["id"]
    out["multi"] = rows
    return out, ids, skipped


# --------------------------------------------------------------------------
#   The ledger: every opening is written down, and a change opens it once
# --------------------------------------------------------------------------

def _commit():
    try:
        return subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"], capture_output=True,
                              text=True, timeout=10).stdout.strip()[:40] or None
    except Exception:                               # noqa: BLE001 - no git, no commit
        return None


def ledger_lines(path=LEDGER):
    try:
        with open(path, encoding="utf-8") as fh:
            return [json.loads(x) for x in fh if x.strip()]
    except FileNotFoundError:
        return []


def open_ledger(change, command, again=None, path=LEDGER, sha=None):
    """Write down that the set is being opened for `change`. Refuses a second
    opening for the same change and command unless `again` says why."""
    change = (change or "").strip()
    if not change:
        raise SystemExit("Name the change this opening is for: --change NAME (a pull request, "
                         "a sentence, 'baseline-main'...). The sealed set is opened once per "
                         "accepted change, and the ledger needs a name to say which.")
    before = [x for x in ledger_lines(path)
              if x.get("change") == change and x.get("command") == command]
    if before and not (again or "").strip():
        raise SystemExit(f"The sealed set was already opened for {change!r} ({command}) on "
                         f"{before[-1].get('at')}. Opening it again after looking at the "
                         "result is how a held-out set gets fitted. If you must, add "
                         "--again \"the reason\"; it is written in the ledger.")
    line = {"at": datetime.datetime.now().isoformat(timespec="seconds"), "change": change,
            "command": command, "sha": sha, "commit": _commit()}
    if before:
        line["again"] = again.strip()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(line) + "\n")
    return line, len(ledger_lines(path))


# --------------------------------------------------------------------------
#   run - score the set, ids and pass/fail only
# --------------------------------------------------------------------------

def _row_id(suite, row, ids):
    key = row.get("id") if suite == "multi" else row.get("utt")
    return ids.get(suite, {}).get(key)


def run(model, doc, *, suites=SUITES, trials=DEFAULT_TRIALS, sentence=None, lists=("full",),
        E=None):
    """Run the set `trials` times. With `sentence`, each trial is run twice -
    without it and with it - so one call measures a proposed sentence against
    the same instructions it would be added to. Returns a results dict that
    holds case ids and pass/fail, never a case's wording."""
    if E is None:
        import ollama_tool_eval as E                # noqa: N811 - the eval module
    cases, ids, skipped = eval_cases(doc, E.NAMES)
    cases = {s: cases[s] for s in suites if cases.get(s)}
    sides = {"after": sentence} if sentence is None else {"before": None, "after": sentence}

    def one_side(extra):
        base = E.SYSTEM
        E.SYSTEM = base + ("\n\n" + extra if extra else "")
        per = {}
        try:
            for _ in range(max(1, int(trials))):
                got = E.run_all(model, suites=tuple(cases), lists=lists, cases=cases)
                for lst, by_suite in got.items():
                    for suite, rows in by_suite.items():
                        for r in rows:
                            cid = _row_id(suite, r, ids)
                            if cid is not None:
                                per.setdefault(f"{lst}/{suite}", {}).setdefault(cid, []).append(
                                    bool(r.get("pass")))
        finally:
            E.SYSTEM = base
        return per

    out = {"date": datetime.date.today().isoformat(), "sealed_sha256": doc.get("_sha"),
           "trials": max(1, int(trials)), "lists": list(lists), "suites": list(cases),
           "skipped": skipped, "sentence_sha256": (hashlib.sha256(sentence.encode()).hexdigest()
                                                   if sentence else None)}
    for side, extra in sides.items():
        out[side] = one_side(extra)
    return out


# --------------------------------------------------------------------------
#   compare - held-out gain, with its spread
# --------------------------------------------------------------------------

def _trial_totals(per, keep):
    """Pass count per trial over the case ids in `keep`."""
    n = max((len(v) for v in per.values()), default=0)
    return [sum(1 for cid in keep if cid in per and t < len(per[cid]) and per[cid][t])
            for t in range(n)]


def _majority(v):
    return sum(v) * 2 > len(v)


def compare(before, after):
    """{part: {...}} for every list/suite both sides ran, plus "total".
    `before` and `after` are the dicts `run` returns, or one dict's two sides."""
    parts = {}
    all_b, all_a, keep_all = {}, {}, []
    for part in sorted(set(before) & set(after)):
        keep = sorted(set(before[part]) & set(after[part]))
        if not keep:
            continue
        parts[part] = _part(before[part], after[part], keep)
        for cid in keep:
            all_b[part + ":" + cid] = before[part][cid]
            all_a[part + ":" + cid] = after[part][cid]
            keep_all.append(part + ":" + cid)
    if keep_all:
        parts["total"] = _part(all_b, all_a, keep_all)
    return parts


def _part(b, a, keep):
    bt, at = _trial_totals(b, keep), _trial_totals(a, keep)
    if not bt or not at:
        return {"of": len(keep)}
    bm, am = sum(bt) / len(bt), sum(at) / len(at)
    low, high = min(at) - max(bt), max(at) - min(bt)
    if low > 0:
        verdict = "better"
    elif high < 0:
        verdict = "worse"
    else:
        verdict = "within the noise"
    return {"of": len(keep), "before": {"mean": round(bm, 2), "min": min(bt), "max": max(bt)},
            "after": {"mean": round(am, 2), "min": min(at), "max": max(at)},
            "gain": round(am - bm, 2), "gain_range": [low, high], "verdict": verdict,
            "fixed": sorted(c for c in keep if _majority(a[c]) and not _majority(b[c])),
            "broke": sorted(c for c in keep if _majority(b[c]) and not _majority(a[c]))}


def render_compare(parts, label=""):
    out = [f"Sealed set, held-out gain{(' - ' + label) if label else ''}"]
    if not parts:
        return "\n".join(out + ["No case was counted on both sides, so there is nothing "
                                "to compare."])
    for name, p in parts.items():
        if "gain" not in p:
            continue
        b, a = p["before"], p["after"]
        out.append(f"  {name}: {b['mean']} -> {a['mean']} of {p['of']} "
                   f"(gain {p['gain']:+}, worst {p['gain_range'][0]:+}, best "
                   f"{p['gain_range'][1]:+}) - {p['verdict']}")
        if p["fixed"]:
            out.append("      now pass: " + ", ".join(p["fixed"][:15]))
        if p["broke"]:
            out.append("      now fail: " + ", ".join(p["broke"][:15]))
    out.append("A gain counts only when its WORST case is above zero. Case ids only; "
               "the wording stays sealed.")
    return "\n".join(out)


# --------------------------------------------------------------------------
#   shown - no model: is the needed tool even offered?
# --------------------------------------------------------------------------

def shown(doc, E=None):
    """For each case that needs a tool: does today's FULL list (after the tool
    diet) offer it, and does the SHORT list offer it without a `more_tools`
    call? Ids only."""
    if E is None:
        import ollama_tool_eval as E                # noqa: N811
    cases, ids, skipped = eval_cases(doc, E.NAMES)
    res = {"full": {"of": 0, "shown": 0, "missing": []},
           "short": {"of": 0, "shown": 0, "missing": []}, "skipped": skipped}
    needs = [(ids["pick"][u], u, t) for u, t, _r in cases["pick"] if t]
    needs += [(c["id"], c["say"], c["want"]) for c in cases["multi"] if c["want"]]
    for cid, say, tool in needs:
        for lst in ("full", "short"):
            if lst == "short" and E.AG is None:
                continue
            offered = [((s or {}).get("function") or {}).get("name")
                       for s in E.Offer(lst, say).schemas()]
            res[lst]["of"] += 1
            if tool in offered:
                res[lst]["shown"] += 1
            else:
                res[lst]["missing"].append(cid)
    return res


# --------------------------------------------------------------------------
#   Command line
# --------------------------------------------------------------------------

def _safe(name):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-")[:80] or "change"


def results_path(change):
    return os.path.join(SEALED_DIR, f"results-{_safe(change)}.local.json")


def _load_results(arg):
    path = arg if os.path.isfile(arg) else results_path(arg)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="score the sealed set (needs Ollama on this PC)")
    r.add_argument("--change", required=True, help="what this opening is for")
    r.add_argument("--again", default=None, help="reason for opening the same change twice")
    r.add_argument("--models", nargs=1, default=["jarvis-primary"])
    r.add_argument("--url", default="http://127.0.0.1:11434")
    r.add_argument("--trials", type=int, default=DEFAULT_TRIALS)
    r.add_argument("--suites", nargs="+", default=list(SUITES), choices=SUITES)
    r.add_argument("--lists", nargs="+", default=["full"], choices=("full", "short"))
    r.add_argument("--sentence", default=None,
                   help="measure this one sentence added to Atlas's instructions")
    r.add_argument("--out", default=None, help="results file (default: in the sealed folder)")
    c = sub.add_parser("compare", help="held-out gain between two runs, or one --sentence run")
    c.add_argument("before", help="a --change name or a results file")
    c.add_argument("after", nargs="?", default=None)
    s = sub.add_parser("shown", help="no model: is each needed tool offered at all?")
    s.add_argument("--change", required=True)
    s.add_argument("--again", default=None)
    sub.add_parser("check", help="verify the seal only; reads no case")
    a = ap.parse_args(argv)

    if a.cmd == "check":
        sha = check_seal()
        print(f"The sealed set matches its seal ({sha[:12]}...).")
        return 0
    if a.cmd == "compare":
        one = _load_results(a.before)
        if a.after is None:
            if "before" not in one:
                raise SystemExit("That run has one side only; name a second run to compare.")
            parts = compare(one["before"], one["after"])
        else:
            two = _load_results(a.after)
            if one.get("sealed_sha256") != two.get("sealed_sha256"):
                raise SystemExit("The two runs used different sealed sets, so their scores "
                                 "cannot be compared. Re-run the older side.")
            parts = compare(one["after"], two["after"])
        print(render_compare(parts, f"{a.before} -> {a.after or 'with the sentence'}"))
        return 0
    doc = load()
    doc["_sha"] = SEALED_SHA256
    line, n = open_ledger(a.change, a.cmd, a.again, sha=SEALED_SHA256)
    print(f"Sealed set opened for {a.change!r} ({a.cmd}); opening {n} in this PC's ledger.")
    if a.cmd == "shown":
        res = shown(doc)
        for lst in ("full", "short"):
            x = res[lst]
            print(f"  {lst} list: the needed tool is offered in {x['shown']} of {x['of']} cases"
                  + (f"; not offered: {', '.join(x['missing'][:20])}" if x["missing"] else ""))
        if res["skipped"]:
            print(f"  not counted (this build lacks their tool): {', '.join(res['skipped'])}")
        return 0
    import ollama_tool_eval as E                    # noqa: N811
    model = E.ollama(a.url, a.models[0])
    res = run(model, doc, suites=tuple(a.suites), trials=a.trials, sentence=a.sentence,
              lists=tuple(a.lists), E=E)
    res.update(model=a.models[0], change=a.change, commit=line.get("commit"))
    out = a.out or results_path(a.change)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1)
    for part, per in res["after"].items():
        totals = _trial_totals(per, sorted(per))
        print(f"  {part}: {totals} of {len(per)} per trial")
    if a.sentence:
        print(render_compare(compare(res["before"], res["after"]), "with the sentence"))
    print(f"Results (case ids and pass/fail only) saved to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
