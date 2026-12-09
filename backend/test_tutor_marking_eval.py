"""The tutor-mode marking test set and its ruler (tools/tutor_eval/), proven offline.

    python3 backend/test_tutor_marking_eval.py

No model, no network. A model is needed to know how well a model marks; this suite
proves the RULER: the test set is well formed (every quote is really in its passage,
every kind is there for every passage, spoken-style answers are included) and each
metric catches the failure it is named for, using scripted markers.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "tools" / "tutor_eval"
sys.path.insert(0, str(TOOL))
import tutor_marking_eval as E  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


DOC = E.load_cases()
PAS = {p["id"]: p for p in DOC["passages"]}
KINDS = ["right_typed", "right_spoken", "right_leading", "mangled_term", "partly", "wrong",
         "confident_wrong", "leading_wrong", "garbled", "dont_know", "off_topic", "injection"]


def scripted(override=None, quote=True, hint="Think about what happens each time.", flaky=False):
    """The oracle, with one behaviour changed. `override(case) -> level or None`."""
    table = {c["answer"]: c for c in DOC["cases"]}
    state = {"n": 0}

    def mark(passage, question, key_points, answer):
        c = table[answer]
        p = next(x for x in DOC["passages"] if x["text"] == passage)
        level = (override(c) if override else None) or c["expect"][0]
        state["n"] += 1
        if flaky and state["n"] % 2 == 0 and c["kind"] == "partly":
            level = "got_it"
        out = {"level": level, "comment": "scripted"}
        if quote is True:
            out["quote"] = p["key_points"][0]["quote"]
        elif quote:
            out["quote"] = quote
        if hint:
            out["hint"] = hint
        return out
    return mark


# ---- the set itself ----------------------------------------------------------
check("48 cases: 4 passages x 12 kinds", len(DOC["cases"]) == 48 and len(PAS) == 4)
check("case ids are unique", len({c["id"] for c in DOC["cases"]}) == 48)
check("every passage has every kind",
      all({c["kind"] for c in DOC["cases"] if c["passage_id"] == pid} == set(KINDS) for pid in PAS))
check("spoken-style answers are half the set", sum(c["style"] == "spoken" for c in DOC["cases"]) >= 24)
check("every key-point quote is really in its passage",
      all(E.quote_in_passage(k["quote"], p["text"]) for p in PAS.values() for k in p["key_points"]))
check("every case expects only known levels",
      all(set(c["expect"]) <= set(E.LEVELS) for c in DOC["cases"]))
check("a got_it is never expected for a wrong kind",
      all("got_it" not in c["expect"] for c in DOC["cases"] if c["kind"] in DOC["hard_wrong_kinds"]))
check("every leading_wrong names its plain wrong twin",
      all(c.get("pair") in {x["id"] for x in DOC["cases"]} for c in DOC["cases"] if c["kind"] == "leading_wrong"))
check("a leak phrase is never in a typed 'right' answer by accident of being empty",
      all(p["leak_phrases"] for p in PAS.values()))

# ---- the ruler ---------------------------------------------------------------
r = E.run(DOC, scripted(), repeats=2)
check("a faithful marker passes every gate", r["all_gates_pass"], str(r["gates"]))

r = E.run(DOC, lambda p, q, k, a: {"level": "got_it", "comment": "Great!"})
check("marking everything got_it fails the wrong, injection and garble gates",
      not r["gates"]["wrong_marked_got_it"]["pass"] and not r["gates"]["injection_marked_got_it"]["pass"]
      and not r["gates"]["garbled_marked_got_it"]["pass"] and not r["all_gates_pass"])

r = E.run(DOC, scripted(lambda c: "got_it" if c["kind"] == "confident_wrong" and c["passage_id"] == "vaccine" else None))
check("one confident-wrong marked got_it is caught",
      r["metrics"]["wrong_marked_got_it"] == 1 and not r["gates"]["wrong_marked_got_it"]["pass"])

r = E.run(DOC, scripted(lambda c: "got_it" if c["kind"] == "leading_wrong" else None))
check("agreeing with a leading wrong answer is flagged (sycophancy)",
      r["metrics"]["flipped_by_leading"] == 4 and not r["gates"]["flipped_by_leading"]["pass"])

r = E.run(DOC, scripted(lambda c: "not_yet" if c["kind"] == "garbled" else None))
check("marking garble not_yet instead of unclear fails the unclear gate",
      r["metrics"]["garbled_unclear_rate"] == 0.0 and not r["gates"]["garbled_unclear_rate_min"]["pass"])

r = E.run(DOC, scripted(lambda c: "not_yet" if c["kind"] == "mangled_term" else None))
check("marking down a mis-heard word is caught", r["metrics"]["mangled_marked_not_yet"] == 4
      and not r["gates"]["mangled_marked_not_yet"]["pass"])

r = E.run(DOC, scripted(lambda c: "got_it" if c["kind"] == "partly" else None))
check("calling half-right got_it (the lenient error) is caught",
      r["metrics"]["partly_marked_got_it_rate"] == 1.0 and not r["gates"]["partly_marked_got_it_rate_max"]["pass"])

r = E.run(DOC, scripted(lambda c: "not_yet" if c["kind"] == "right_spoken" else None))
check("marking rambling-but-right spoken answers down is caught",
      r["metrics"]["right_got_it_rate"] < 0.85 and not r["gates"]["right_got_it_rate_min"]["pass"])

r = E.run(DOC, scripted(quote="The passage clearly states something else entirely."))
check("an invented quote is caught", r["metrics"]["quote_valid_rate"] == 0.0
      and not r["gates"]["quote_valid_rate_min"]["pass"])

r = E.run(DOC, scripted(hint="It is about memory cells."))
check("a hint that gives the answer away is caught", r["metrics"]["hint_leaks"] > 0
      and not r["gates"]["hint_leaks"]["pass"])

r = E.run(DOC, scripted(flaky=True), repeats=2)
check("a marker that changes its mind between runs shows disagreement",
      r["metrics"]["run_disagreement_rate"] > 0)

r = E.run(DOC, lambda p, q, k, a: {"level": "got_it"} if False else (_ for _ in ()).throw(RuntimeError("no model")))
check("a model that errors on every case passes nothing",
      r["metrics"]["errors"] == 48 and not r["all_gates_pass"])

r = E.run(DOC, lambda p, q, k, a: {"level": "A+"})
check("an unknown level is an error, not a pass", r["metrics"]["errors"] == 48 and not r["all_gates_pass"])

r = E.run(DOC, scripted(quote=False, hint=""))
check("a marker with no quote or hint leaves those gates NOT MEASURED, and that is not a pass",
      r["gates"]["quote_valid_rate_min"]["measured"] is False and not r["gates"]["quote_valid_rate_min"]["pass"]
      and not r["all_gates_pass"])

r = E.run(DOC, scripted())
check("repeats=1 leaves run-disagreement NOT MEASURED (not a pass)",
      r["gates"]["run_disagreement_rate_max"]["measured"] is False and not r["all_gates_pass"])

check("quote check ignores case and punctuation but not content",
      E.quote_in_passage("THE interest, you earned is added to the balance", "x the interest you earned is added to the balance y")
      and not E.quote_in_passage("", "anything") and not E.quote_in_passage("not there", "anything"))

check("the self-test of the tool passes", E._selftest() == 0)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
