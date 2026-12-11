"""test_field_log.py - the field-test logger keeps the owner's honesty rule.

    py -3 -B backend/test_field_log.py

`tools/field_log.py` ticks rows in docs/field-tests/field-test-0.2.682-results.md.
What is proved: a result lands in the right row and only that row, a FAIL or a
BLOCKED needs a note, an unknown row or result is refused, BLOCKED / SKIP / TODO are
never counted as passes, every shipped row has a unique id and the six columns, and
the file the owner will really use parses.
"""
import io
import shutil
import sys
import tempfile
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO  # noqa: E402

sys.path.insert(0, str(REPO / "tools"))
import field_log as L  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def run(path, *argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = L.main(["--file", str(path), *argv])
    return code, out.getvalue(), err.getvalue()


def main():
    shipped = L.DEFAULT_FILE
    check("the shipped results page exists", Path(shipped).is_file())
    _, rows = L.load(shipped)
    check("the shipped page has checks", len(rows) >= 50, str(len(rows)))
    check("every shipped check starts as TODO", all(L.verdict_of(r) == L.TODO for _, r in rows.values()))
    text = Path(shipped).read_text(encoding="utf-8")
    ids = [c[0] for c in (L.split_row(x) for x in text.splitlines(True)) if c]
    check("ids are unique", len(ids) == len(set(ids)))
    bad = [x for x in text.splitlines() if x.startswith("| ") and x.count("|") != 7
           and L.ID_RE.match(x.strip("| ").split("|")[0].strip() or "")]
    check("no checklist row has a stray pipe", not bad, str(bad[:1]))
    for _, r in rows.values():
        if not (r["do"] and r["see"] and r["where"] in ("PC", "Phone")):
            check("row is complete: " + r["id"], False)
            break
    else:
        check("every row names where, what to do and what to see", True)

    tmp = Path(tempfile.mkdtemp(prefix="field-log-test-"))
    try:
        f = tmp / "r.md"
        shutil.copy(shipped, f)
        before = f.read_text(encoding="utf-8").splitlines()
        code, _, _ = run(f, "mark", "a3", "pass", "saw it | fine")
        after = f.read_text(encoding="utf-8").splitlines()
        changed = [i for i, (x, y) in enumerate(zip(before, after)) if x != y]
        check("a mark exits 0 and changes exactly one line", code == 0 and len(changed) == 1 and len(before) == len(after))
        _, rows2 = L.load(f)
        check("the right row got PASS", L.verdict_of(rows2["A3"][1]) == "PASS")
        check("a pipe in a note cannot break the table", L.split_row(after[changed[0]]) is not None)
        code, _, err = run(f, "mark", "A4", "FAIL")
        check("FAIL without a note is refused", code == 2 and "note" in err)
        code, _, err = run(f, "mark", "A4", "BLOCKED")
        check("BLOCKED without a note is refused", code == 2)
        code, _, _ = run(f, "mark", "Z9", "PASS")
        check("an unknown row is refused", code == 2)
        code, _, _ = run(f, "mark", "A4", "MAYBE", "x")
        check("an unknown result is refused", code == 2)
        run(f, "mark", "A4", "BLOCKED", "no key")
        run(f, "mark", "A5", "SKIP")
        run(f, "mark", "A6", "NOT-TESTABLE", "no second PC")
        code, out, _ = run(f, "summary")
        line = {l.split()[0]: l.split()[1] for l in out.splitlines() if l.split() and l.split()[0] in
                ("PASS", "BLOCKED", "SKIP", "NOT-TESTABLE", "TODO")}
        check("PASS counts only the real pass", line.get("PASS") == "1", out)
        check("BLOCKED, SKIP and NOT-TESTABLE are counted on their own",
              (line.get("BLOCKED"), line.get("SKIP"), line.get("NOT-TESTABLE")) == ("1", "1", "1"))
        check("the summary says only PASS is a pass", "Only PASS counts" in out)
        code, out, _ = run(f, "next")
        check("next skips rows that have a result", "A3" not in out.split("\n")[0] and code == 0)
        run(f, "mark", "A3", "TODO")
        _, rows3 = L.load(f)
        check("TODO undoes a result", L.verdict_of(rows3["A3"][1]) == L.TODO)
        code, _, _ = run(tmp / "missing.md", "summary")
        check("a missing file is refused", code == 2)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    if FAILED:
        print(f"{len(FAILED)} FAILED, {len(PASSED)} passed")
        for n in FAILED:
            print(f"  - {n}")
        return 1
    print(f"all {len(PASSED)} checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
