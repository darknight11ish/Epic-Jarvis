#!/usr/bin/env python3
"""The upkeep chores, as plain code: no AI model and nothing sent anywhere.

    py -3 tools/tidy_records.py             the records chore
    py -3 tools/tidy_records.py --recount   fix totals after merging main in

THE RECORDS CHORE is CLAUDE.md's "records and generated files may be ONE chore
pull request", in its order, with its three commits:

    1. roll_changelog.py and roll_decisions.py
    2. gen_recent_changes.py
    3. gen_self_code_map.py and gen_docs_map.py

It commits on the branch you are on, so make the chore branch first. It never
pushes. `jarvis_upkeep.py` runs it in a scratch copy when the owner says
"tidy the project records".

--recount is for a feature branch after `main` has been merged into it: the
totals that two branches both change (the document count in docs/README.md and
the plug-in list) are worked out again from the files. It edits and does not
commit. It never edits a test: a total typed into a test stays a person's call.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: (commit message, the tools run before it) - the records chore, in order.
STEPS = (
    ("Records: roll the changelog and decision fragments",
     ("roll_changelog.py", "roll_decisions.py")),
    ("Records: refresh the recent-changes module", ("gen_recent_changes.py",)),
    ("Records: refresh the self-code map and the docs map",
     ("gen_self_code_map.py", "gen_docs_map.py")),
)

#: The two places docs/README.md states how many documents there are (the same
#: ones tools/check_docs_map.py reads).
_COUNT = (re.compile(r"(There are \*\*)([\d,]+)( markdown documents\*\*)"),
          re.compile(r"(\.Count\s*#\s*)([\d,]+)(\s+documents)"))


class Stopped(Exception):
    """A step failed; the message says which, in plain words."""


def _run(root: Path, *argv: str) -> str:
    done = subprocess.run(list(argv), cwd=str(root), capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        tail = (done.stderr or done.stdout or "").strip().splitlines()[-3:]
        raise Stopped("{0} did not finish: {1}".format(
            " ".join(Path(a).name for a in argv[:3]), " / ".join(tail)))
    return done.stdout


def _tool(root: Path, name: str) -> None:
    _run(root, sys.executable, "-B", str(root / "tools" / name))


def records(root: Path = ROOT, *, run_tool=_tool) -> list:
    """Run the chore and commit after each step. Returns the commit messages."""
    if _run(root, "git", "status", "--porcelain").strip():
        raise Stopped("the folder has changes that are not committed, so nothing "
                      "was run")
    made = []
    for message, tools in STEPS:
        for name in tools:
            run_tool(root, name)
        if not _run(root, "git", "status", "--porcelain").strip():
            continue
        _run(root, "git", "add", "-A")
        _run(root, "git", "commit", "-q", "-m", message)
        made.append(message)
    return made


def fix_docs_count(root: Path = ROOT) -> bool:
    """Write the real number of documents into docs/README.md. The stated size
    is left alone (CLAUDE.md: only the chore refreshes it)."""
    readme = root / "docs" / "README.md"
    real = sum(1 for p in (root / "docs").rglob("*")
               if p.is_file() and p.suffix.lower() == ".md")
    old = readme.read_bytes().decode("utf-8")
    new = old
    for rx in _COUNT:
        new = rx.sub(lambda m: m.group(1) + str(real) + m.group(3), new)
    if new == old:
        return False
    readme.write_bytes(new.encode("utf-8"))
    return True


def recount(root: Path = ROOT, *, run_tool=_tool) -> list:
    """Work out the clashing totals again. Returns the files that changed."""
    unmerged = _run(root, "git", "diff", "--name-only", "--diff-filter=U").split()
    if unmerged:
        raise Stopped("finish the merge first: {0} still has a conflict".format(unmerged[0]))
    before = set(_run(root, "git", "status", "--porcelain").splitlines())
    fix_docs_count(root)
    run_tool(root, "gen_plugin_catalogue.py")
    after = set(_run(root, "git", "status", "--porcelain").splitlines())
    return sorted(line[3:] for line in after - before)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--recount", action="store_true",
                    help="only work out the clashing totals again; do not commit")
    ap.add_argument("--root", default=str(ROOT))
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        if args.recount:
            changed = recount(root)
            print("Recounted. Changed: " + (", ".join(changed) if changed else "nothing"))
        else:
            made = records(root)
            print("\n".join(made) if made else "Nothing to tidy.")
    except Stopped as exc:
        print("STOPPED: {0}.".format(str(exc).rstrip(".")))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
