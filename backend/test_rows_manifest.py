#!/usr/bin/env python3
"""The settings rows, by name: `test_rows_manifest.txt`, one row per line.

Five suites used to pin how MANY rows there are, as numbers typed into each.
Any two pull requests adding a setting rewrote the same lines and conflicted.
The list of names is stricter (a row swapped for another fails too, and the
failure names it) and two branches adding different rows change different lines.

A line is `<kind> <name>`: `bool`, `choice`, `number` (the registry's three
tables), `toggle` (a `<label class="toggle">` row on the desktop Settings page),
`toggle-id` (a toggle whose label carries an id) and `toggle-linked` (a toggle
that is the same switch as a spoken setting), `bool-no-toggle` (a bool
setting with no desktop toggle row). Keep the file sorted.

Adding or removing a setting on purpose: add or remove its lines there.
"""
from __future__ import annotations

import sys
from pathlib import Path

PATH = Path(__file__).resolve().with_suffix(".txt")
KINDS = ("bool", "choice", "number", "toggle", "toggle-id", "toggle-linked",
         "bool-no-toggle")


def lines() -> list:
    return PATH.read_text(encoding="utf-8").split("\n")[:-1]


def compare(found: dict) -> tuple:
    """(ok, what differs) for {kind: the names the code really has}."""
    want = {tuple(line.split(" ", 1)) for line in lines()
            if line.split(" ", 1)[0] in found}
    got = [(kind, name) for kind, names in found.items() for name in names]
    missing = sorted(" ".join(x) for x in want - set(got))
    extra = sorted(" ".join(x) for x in set(got) - want)
    twice = sorted({" ".join(x) for x in got if got.count(x) > 1})
    problems = [f"{label}: {', '.join(names)}" for label, names in (
        (f"in {PATH.name} but gone from the code", missing),
        (f"in the code but not in {PATH.name}", extra),
        ("listed twice by the code", twice)) if names]
    return (not problems, "; ".join(problems))


def main() -> int:
    got = lines()
    bad = [line for line in got
           if len(line.split(" ")) != 2 or line.split(" ")[0] not in KINDS]
    ok = bool(got) and not bad and got == sorted(set(got))
    print(("PASS " if ok else "FAIL ") + f"{PATH.name} is sorted, unique and "
          f"well-formed" + (f": {bad}" if bad else ""))
    print(f"{int(ok)} passed, {int(not ok)} failed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
