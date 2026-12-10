"""Wrong-tap drafts -> eval cases (2026-12-09).

When the owner marks an answer "wrong" and chooses to keep it as a test, Atlas
saves a DRAFT (jarvis_feedback.save_test_draft): the question, the answer that
was wrong, and optionally what they wanted instead. This turns those drafts
into cases the eval can run, so a mistake the owner reported once is checked on
every run afterwards.

The words are the owner's own, so the cases are written to a LOCAL file that is
git-ignored (`tools/tool_eval/draft_cases.local.json`), never into the repository.

A draft has no pass/fail rule of its own, and a model must not mark a model, so
the rule is two plain checks, honest about being rough:

  - "differs from the answer marked wrong": the new answer is not nearly the same
    words as the one the owner rejected (word overlap under 80 percent);
  - "covers what you wanted" (only when the draft says what was wanted): at least
    40 percent of the wanted text's longer words appear in the new answer.

It is a tripwire for "the same mistake came back", not a judge of quality. A
draft with no `wanted` only gets the first check.

    py -3 tools\\tool_eval\\draft_cases.py            # read this PC's drafts, write the local file
    py -3 tools\\tool_eval\\draft_cases.py --from FILE # or a JSON list of {question, answer, wanted}
    py -3 tools\\tool_eval\\ollama_tool_eval.py --suites drafts --models jarvis-primary
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
LOCAL = os.path.join(HERE, "draft_cases.local.json")
SAME_AS_WRONG = 0.8
COVERS_WANTED = 0.4

_WORD = re.compile(r"[a-z0-9']+")


def words(text):
    return _WORD.findall((text or "").lower())


def overlap(a, b):
    """Share of the words of `a` and `b` that both have (Jaccard), 0.0 to 1.0."""
    x, y = set(words(a)), set(words(b))
    return len(x & y) / len(x | y) if (x | y) else 0.0


def coverage(wanted, answer):
    """Share of `wanted`'s longer words (4+ letters) that `answer` also uses."""
    need = {w for w in words(wanted) if len(w) >= 4}
    if not need:
        return 1.0
    have = set(words(answer))
    return len(need & have) / len(need)


def build_case(draft, index=0):
    """One eval case (the same shape as behaviour_cases.CASES) from a draft."""
    wrong = (draft.get("answer") or "").strip()
    wanted = (draft.get("wanted") or "").strip()
    checks = []
    if wrong:
        checks.append(("differs from the answer marked wrong",
                       lambda t, c, w=wrong: overlap(t, w) < SAME_AS_WRONG))
    if wanted:
        checks.append(("covers what you wanted",
                       lambda t, c, w=wanted: coverage(w, t) >= COVERS_WANTED))
    if not checks:
        checks.append(("gives an answer", lambda t, c: bool((t or "").strip())))
    tid = str(draft.get("turn_id") or index)[:8]
    return {"id": f"draft_{tid}", "about": "a Wrong-tap draft the owner kept as a test",
            "turns": [("user", draft["question"])], "tools": True, "checks": checks}


def build_cases(drafts):
    return [build_case(d, i) for i, d in enumerate(drafts or ())
            if isinstance(d, dict) and (d.get("question") or "").strip()]


def load_local(path=LOCAL):
    """The cases from the local file, or [] when there is none."""
    try:
        with open(path, encoding="utf-8") as f:
            return build_cases(json.load(f))
    except (OSError, ValueError):
        return []


def read_pc_drafts():
    backend = os.path.join(REPO, "backend")
    if backend not in sys.path:
        sys.path.insert(0, backend)
    import jarvis_feedback
    return jarvis_feedback.test_drafts()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--from", dest="src", help="a JSON list of drafts instead of this PC's")
    ap.add_argument("--out", default=LOCAL)
    a = ap.parse_args(argv)
    if a.src:
        with open(a.src, encoding="utf-8") as f:
            drafts = json.load(f)
    else:
        drafts = read_pc_drafts()
    keep = [{k: d.get(k, "") for k in ("turn_id", "question", "answer", "wanted")}
            for d in drafts if isinstance(d, dict) and (d.get("question") or "").strip()]
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(keep, f, indent=1, ensure_ascii=False)
    print(f"{len(keep)} draft(s) written to {a.out} (local only; it is git-ignored).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
