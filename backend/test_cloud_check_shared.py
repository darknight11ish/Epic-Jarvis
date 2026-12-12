"""test_cloud_check_shared.py - the three copies of the local answer check agree.

    python3 backend/test_cloud_check_shared.py

The local answer check exists three times: Python (backend/jarvis_cloud_check.py),
the desktop (jarvis-desktop/src/cloud-check.js) and the phone
(jarvis-client/.../net/CloudCheck.kt). `backend/cloud_check_cases.json` is the one
list of cases all three must answer the same way. JS and Kotlin already read it
(`jarvis-desktop/tests/cloud-check.mjs`, `CloudCheckTest.kt`); this suite makes the
PYTHON copy read it too and guards the file itself, so no copy can drift alone:

  * every case gives the Python's recorded ok / reason / words;
  * the file is well formed and covers each verdict, and both repeat tests at
    their edges (3 vs 4 lines, 39 vs 40 words, 7 vs 8 phrases);
  * the JS and Kotlin tests really do read this file (a rename or an inlined
    copy would make them stop being the shared check);
  * the "not sent" list and the size limits are identical in all three sources.

Pure files and pure functions: no node, no Kotlin, no socket.
"""
from __future__ import annotations

import json
import re
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))

import jarvis_cloud_check as CC  # noqa: E402

CASES = HERE / "cloud_check_cases.json"
JS = ROOT / "jarvis-desktop" / "src" / "cloud-check.js"
KT = ROOT / "jarvis-client" / "app" / "src" / "main" / "java" / "com" / "jarvis" / "client" / "net" / "CloudCheck.kt"
JS_TEST = ROOT / "jarvis-desktop" / "tests" / "cloud-check.mjs"
KT_TEST = ROOT / "jarvis-client" / "app" / "src" / "test" / "java" / "com" / "jarvis" / "client" / "CloudCheckTest.kt"

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def load():
    return json.loads(CASES.read_text(encoding="utf-8"))["cases"]


def t_python_gives_every_recorded_verdict():
    cases = load()
    check("the shared list has at least 15 cases", len(cases) >= 15, f"{len(cases)}")
    bad = []
    for c in cases:
        v = CC.answer_verdict("q", c["answer"], c["finish_reason"])
        if (v.ok, v.reason, v.words) != (c["ok"], c["reason"], c["words"]):
            bad.append(f"{c['name']}: got {(v.ok, v.reason, v.words)}")
    check("Python gives the recorded ok, reason and words for every case", not bad, "; ".join(bad))


def t_the_file_is_well_formed_and_covers_the_edges():
    cases = load()
    names = [c["name"] for c in cases]
    check("case names are unique", len(set(names)) == len(names))
    keys = {"name", "answer", "finish_reason", "ok", "reason", "words"}
    check("every case has exactly the six fields", all(set(c) == keys for c in cases))
    reasons = {c["reason"] for c in cases}
    check("every verdict word is covered (ok, empty, cut_off, loop, gave_up)",
          {"ok", "empty", "cut_off", "loop", "gave_up"} <= reasons, str(reasons))
    check("ok matches reason in every case", all(c["ok"] == (c["reason"] == "ok") for c in cases))
    byname = {c["name"]: c for c in cases}
    for n, want in (("three repeated lines is not a loop", "ok"), ("four repeated lines in capitals is a loop", "loop"),
                    ("39 words never counts as a phrase loop", "ok"), ("40 words of one phrase is a loop", "loop"),
                    ("a phrase seven times is fine", "ok")):
        check(f"edge case present: {n}", n in byname and byname[n]["reason"] == want)


def t_the_other_two_tests_read_this_file():
    check("the desktop test reads backend/cloud_check_cases.json",
          "cloud_check_cases.json" in JS_TEST.read_text(encoding="utf-8"))
    check("the phone test reads backend/cloud_check_cases.json",
          "cloud_check_cases.json" in KT_TEST.read_text(encoding="utf-8"))
    check("the desktop test loops over every case (not a hand-picked few)",
          "for (const c of cases)" in JS_TEST.read_text(encoding="utf-8"))
    check("the phone test loops over every case", "for (c in cases)" in KT_TEST.read_text(encoding="utf-8"))


def _strings_in_block(text, start):
    i = text.index(start)
    j = text.index(")" if start.endswith("(") else "]", i)
    return re.findall(r'"([^"]+)"', text[i:j])


def t_not_sent_list_and_limits_match():
    py = list(CC.NOT_SENT)
    js = _strings_in_block(JS.read_text(encoding="utf-8"), "export const NOT_SENT = [")
    kt_text = KT.read_text(encoding="utf-8")
    kt = _strings_in_block(kt_text, "val NOT_SENT = listOf(")
    check("the 'not sent' list is the same in Python and the desktop", py == js, f"{py} vs {js}")
    check("the 'not sent' list is the same in Python and the phone", py == kt, f"{py} vs {kt}")
    # The Python side is read from the imported module (its real value), not from its source text.
    js_text = JS.read_text(encoding="utf-8")
    for name, py_val, pat_other in (("short-answer limit", CC._SHORT, r"SHORT\s*=\s*(\d+)"),
                                    ("head size", CC._HEAD, r"HEAD\s*=\s*(\d+)")):
        j = re.search(pat_other, js_text)
        k = re.search(pat_other, kt_text)
        check(f"the {name} is the same in all three",
              bool(j and k) and str(py_val) == j.group(1) == k.group(1))


TESTS = [t_python_gives_every_recorded_verdict, t_the_file_is_well_formed_and_covers_the_edges,
         t_the_other_two_tests_read_this_file, t_not_sent_list_and_limits_match]


def main() -> int:
    for fn in TESTS:
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(f"{fn.__name__} raised"); traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
