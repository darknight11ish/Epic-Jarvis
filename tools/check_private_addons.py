#!/usr/bin/env python3
"""Private add-ons never reach GitHub.

    python3 tools/check_private_addons.py

WHY THIS EXISTS (2026-12-15). The owner keeps his own skills, plug-ins and
files in `<settings folder>/private` (`~/.openjarvis/private`), which Atlas
backs up and which must never be published - this repository is public. The
folder itself is outside every checkout. What this guards is a COPY of it, or
of the places it sits beside, landing inside a checkout and being swept in by a
plain `git add -A`:

  * the settings folder copied in whole          `.openjarvis/`
  * the private folder dropped in                `private/`, `backend/private/`,
                                                 `jarvis-backend/private/`
  * a live backend folder's plug-in folders      `jarvis_plugins/` anywhere
  * the skill menu's side folders                `skills-off/`, `skills-incoming/`,
                                                 `skills-quarantine/`

Two halves, the same shape as tools/check_no_scratch_in_the_tree.py: nothing
under those places is TRACKED, and `.gitignore` still IGNORES each of them (a
rule gone means the next `git add -A` brings them in). The second half asks git
itself (`git check-ignore --no-index`) about a sample path in each place, so a
rule that is present but no longer matches fails too.

WHAT TO DO IF THIS FAILS. Never "fix" it by editing this check. A tracked file
under one of these places is private: `git rm -r --cached <path>` (`--cached`
keeps it on disk), then move the file back to the private folder. If the
history already holds it and it is secret, treat it as published.
backend/test_private_addons.py runs this, so it gates a merge.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent

#: Where a private copy could land, each with a sample file git is asked about.
PLACES = (
    (".openjarvis/", ".openjarvis/private/skills/x/SKILL.md"),
    ("private/", "private/plugins/x/plugin.json"),
    ("backend/private/", "backend/private/x.txt"),
    ("jarvis-backend/private/", "jarvis-backend/private/x.txt"),
    ("jarvis_plugins/", "jarvis-backend/jarvis_plugins/x/plugin.json"),
    ("skills-off/", "skills-off/x/SKILL.md"),
    ("skills-incoming/", "skills-incoming/x/SKILL.md"),
    ("skills-quarantine/", "skills-quarantine/x/SKILL.md"),
)

#: Must stay trackable: the shipped plug-in folders the patcher copies.
MUST_NOT_BE_IGNORED = ("plugins/ready/news/plugin.json",)

FAILED: list = []
PASSED: list = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok    " if cond else "FAIL  ") + name
          + (("\n      " + str(detail)) if (detail and not cond) else ""))


def _git(*args):
    try:
        return subprocess.run(["git", *args], cwd=REPO, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
    except OSError:
        return None


def is_private_path(path: str) -> bool:
    """True when a repository path sits in one of PLACES."""
    p = "/" + path.replace("\\", "/").lstrip("/")
    for place, _sample in PLACES:
        if place in ("private/", "skills-off/", "skills-incoming/", "skills-quarantine/"):
            if p.startswith("/" + place):
                return True
        elif ("/" + place) in p:
            return True
    return False


def main() -> int:
    listed = _git("ls-files", "-z")
    if listed is None or listed.returncode != 0:
        print("skip  no git repository here - this check needs the repository")
        return 0
    tracked = [p for p in listed.stdout.split("\0") if p]
    hits = sorted(p for p in tracked if is_private_path(p))
    check("no private add-on file is tracked", not hits,
          "these are tracked: " + ", ".join(hits[:20])
          + " - `git rm -r --cached` them (keeps them on disk) and move them back "
            "to the private folder")

    for place, sample in PLACES:
        done = _git("check-ignore", "-q", "--no-index", sample)
        check(f".gitignore still ignores {place}",
              done is not None and done.returncode == 0,
              f"`git check-ignore` does not ignore {sample}, so a `git add -A` "
              f"would publish a private copy there")

    for sample in MUST_NOT_BE_IGNORED:
        done = _git("check-ignore", "-q", "--no-index", sample)
        check(f"... and the shipped plug-in folders are still trackable ({sample})",
              done is not None and done.returncode == 1,
              "a private-add-on rule now ignores a shipped plug-in folder")

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
