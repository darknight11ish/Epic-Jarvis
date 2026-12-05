"""Every test function written is a test function that runs.

    python3 backend/test_every_test_runs.py

WHY (2026-12-05 audit): the suites here run their `t_` functions from a list
written by hand, so a function left off the list never ran and nothing said so.
Seven had never run, and two files defined one name twice, so the first was
silently replaced by the second.
"""
import ast
import re
import sys
import warnings
from pathlib import Path

HERE = Path(__file__).resolve().parent
#: A file that collects its own tests needs no list.
SELF_COLLECTING = re.compile(r"""startswith\(\s*\(?\s*["'](t_|test_)|unittest\.main|pytest\.main""")


def problems(source: str) -> tuple:
    """(never used, defined twice) for one suite's source."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        tree = ast.parse(source)
    names = [n.name for n in tree.body
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
             and re.match(r"(t_|test_)", n.name)]
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    used |= {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    unused = [] if SELF_COLLECTING.search(source) else [n for n in names if n not in used]
    return unused, sorted({n for n in names if names.count(n) > 1})


def main() -> int:
    bad = []
    unused, twice = problems("def t_a():\n    pass\ndef t_b():\n    pass\n"
                             "def t_b():\n    pass\nfor f in (t_b,):\n    f()\n")
    if unused != ["t_a"] or twice != ["t_b"]:
        bad.append(f"the checker itself misses the planted faults: {unused} {twice}")
    files = sorted(HERE.glob("test_*.py"))
    for path in files:
        unused, twice = problems(path.read_text(encoding="utf-8", errors="replace"))
        if unused:
            bad.append(f"{path.name}: written but never run: {', '.join(unused)}")
        if twice:
            bad.append(f"{path.name}: defined twice, so one is lost: {', '.join(twice)}")
    for line in bad:
        print("FAIL ", line)
    if not bad:
        print(f"ok    every test function in {len(files)} suites is run, once")
    print(f"\n{len(files)} suites checked, {len(bad)} failed")
    return 1 if bad or len(files) < 100 else 0


if __name__ == "__main__":
    sys.exit(main())
