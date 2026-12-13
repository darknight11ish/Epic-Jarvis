#!/usr/bin/env python3
"""A pull request writes record fragments, not the records themselves.

    python3 tools/check_pr_records.py --base origin/main [--head-branch NAME]

WHY THIS EXISTS. The rule in CLAUDE.md (and changelog.d/README.md,
decisions.d/README.md) is: a pull request writes ONE file under `changelog.d/`
and never edits `CHANGELOG.md`; it records a decision as a file under
`decisions.d/` and never edits `docs/DECISIONS.md`. Both records used to be
appended by every pull request, so two of them always conflicted and a
conflicted pull request gets no CI. `roll_changelog.py --check` and
`roll_decisions.py --check` only look at the fragments' SHAPE - neither looks
at what the pull request changed, so a hand edit to `CHANGELOG.md`, or a pull
request that adds three changelog fragments, passed every check. This one reads
the pull request's own diff (`git diff <base>...<head>`, the changes since the
two branches split) and says so.

WHAT IT FAILS ON, and nothing stricter:

  * `CHANGELOG.md` is changed by the pull request - unless the pull request is
    a changelog roll (it removes `changelog.d/` fragments, which is what
    `tools/roll_changelog.py` does) or is the combined
    `chore/records-and-generated-refresh` chore (Gemini's ruling 3,
    2026-11-21);
  * `docs/DECISIONS.md` is changed - unless the pull request is a decisions
    roll (it removes `decisions.d/` fragments, as `tools/roll_decisions.py`
    does) or is that same combined chore;
  * the pull request ADDS more than one fragment under `changelog.d/` (its
    README.md is not a fragment). Editing or renaming an existing fragment is
    not adding one.

WHAT IT DOES NOT FAIL ON: a pull request with NO changelog fragment. The
README says a pull request with no changelog-worthy change owes none, and the
roll pull requests and the generated-file refreshes add none by design. It
does not count `decisions.d/` fragments either: the rule there is one decision
per file, not one file per pull request.

NOT CHECKED IS NOT A PASS (exit 3). When git is missing, the folder is not a
work tree, or the base cannot be found (a shallow clone, a typo), it prints
"not checked: <why>" and exits 3. Exit codes: 0 clean, 1 a rule is broken,
3 not checked.

It runs in CI's informational `audit` job on pull_request events only: on a
push to main there is no pull request whose diff to read.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

CHANGELOG = "CHANGELOG.md"
DECISIONS = "docs/DECISIONS.md"
CHANGELOG_DIR = "changelog.d"
DECISIONS_DIR = "decisions.d"
#: The one branch allowed to carry both rolls and the generated refreshes
#: (CLAUDE.md, "Gemini's ruling 3 (2026-11-21)").
RECORDS_CHORE_BRANCH = "chore/records-and-generated-refresh"


def _git(root: Path, *args: str) -> str:
    try:
        res = subprocess.run(["git", "-C", str(root), *args],
                             capture_output=True, text=True, encoding="utf-8")
    except FileNotFoundError as exc:
        raise RuntimeError("git is not installed or not on PATH") from exc
    if res.returncode != 0:
        raise RuntimeError(f"`git {' '.join(args)}` failed: "
                           f"{(res.stderr or res.stdout).strip()}")
    return res.stdout


def changed(root: Path, base: str, head: str = "HEAD") -> list[tuple[str, str]]:
    """(status letter, path) for every file the pull request changed.

    Renames are detected, so a renamed fragment is `R` (not an add plus a
    removal), and the path given is the new one."""
    _git(root, "rev-parse", "--is-inside-work-tree")
    for ref in (base, head):
        try:
            _git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
        except RuntimeError as exc:
            raise RuntimeError(f"the ref {ref!r} does not exist here "
                               f"(a shallow clone, or a base never fetched?)") from exc
    out = _git(root, "diff", "--name-status", "-M", "--no-color",
               f"{base}...{head}")
    rows: list[tuple[str, str]] = []
    for line in out.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        rows.append((parts[0][:1], parts[-1]))
    return rows


def _is_fragment(path: str, folder: str) -> bool:
    """A fragment is a `*.md` file directly in `folder`, other than README.md."""
    prefix = folder + "/"
    if not path.startswith(prefix):
        return False
    name = path[len(prefix):]
    return "/" not in name and name.endswith(".md") and name != "README.md"


def problems(rows: list[tuple[str, str]], head_branch: str = "") -> list[str]:
    """Every broken rule, in words. Empty means the pull request is clean."""
    out: list[str] = []
    chore = head_branch == RECORDS_CHORE_BRANCH
    paths = {p for _s, p in rows}
    removed_changelog = any(s == "D" and _is_fragment(p, CHANGELOG_DIR) for s, p in rows)
    removed_decisions = any(s == "D" and _is_fragment(p, DECISIONS_DIR) for s, p in rows)

    if CHANGELOG in paths and not (chore or removed_changelog):
        out.append(f"{CHANGELOG} was edited by this pull request - write ONE file "
                   f"under {CHANGELOG_DIR}/ instead (changelog.d/README.md); only "
                   f"the roll (tools/roll_changelog.py) writes {CHANGELOG}")
    if DECISIONS in paths and not (chore or removed_decisions):
        out.append(f"{DECISIONS} was edited by this pull request - record the "
                   f"decision as a file under {DECISIONS_DIR}/ instead "
                   f"(decisions.d/README.md); only the roll "
                   f"(tools/roll_decisions.py) writes {DECISIONS}")
    added = sorted(p for s, p in rows if s == "A" and _is_fragment(p, CHANGELOG_DIR))
    if len(added) > 1:
        out.append(f"this pull request adds {len(added)} changelog fragments - a "
                   f"pull request writes ONE: " + ", ".join(added))
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Fail when a pull request edits CHANGELOG.md or "
                    "docs/DECISIONS.md by hand, or adds more than one "
                    "changelog fragment.")
    parser.add_argument("--base", required=True,
                        help="the branch the pull request merges into, e.g. origin/main")
    parser.add_argument("--head", default="HEAD",
                        help="the pull request's commit (default: HEAD)")
    parser.add_argument("--head-branch", default="",
                        help="the pull request's branch name, so the combined "
                             f"{RECORDS_CHORE_BRANCH} chore is recognised")
    parser.add_argument("--root", default=str(REPO),
                        help="the repository to read (default: the checkout this "
                             "script lives in; for the tests)")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        rows = changed(root, args.base, args.head)
    except RuntimeError as exc:
        print(f"not checked: {exc} - this run is NOT a pass")
        return 3
    found = problems(rows, args.head_branch)
    if found:
        for line in found:
            print(f"FAIL  {line}")
        return 1
    print(f"ok    this pull request edits neither {CHANGELOG} nor {DECISIONS} "
          f"by hand and adds at most one changelog fragment")
    print(f"      read {len(rows)} changed file(s) between {args.base} and {args.head}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
