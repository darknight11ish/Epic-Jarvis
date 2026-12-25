#!/usr/bin/env python3
"""Does the installed server match the tested one?  READ-ONLY.

    py -3 -B tools/check_installed_matches.py
    py -3 -B tools/check_installed_matches.py --backend-path "<the backend folder>" --ref origin/main

The tests run on the code in this repository. The program on the PC is put
together from it by the installer and the deploy tool, so the two can differ.
This reads each installed file and compares it with the same file at `--ref`
(default origin/main - fetch first; the check does not). It writes, starts and
stops nothing, and never imports anything from the installed folder.

TWO KINDS OF FILE, and they do not mean the same thing:

  * the files this repository ships whole (apply-patches.ps1's $SHIPPED and the
    deploy's beside-files). Byte for byte, a difference is a real difference;
  * the five files the patch stack edits in place (jarvis_hud.py and four
    more). No commit holds the one right copy of those, so they are compared
    with the published copy in jarvis-backend/. A difference there means "not
    the copy the tests can read", not "broken".

Exit 0: every file of the first kind is the same. 1: something differs or is
missing. 2: it could not be checked - which is never a match.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import check_live_version_identity as VERSIONS  # noqa: E402
import reconcile_live_backend as DEPLOY  # noqa: E402

REPO = TOOLS.parent


def _same_but_line_ends(a: bytes, b: bytes) -> bool:
    return a.replace(b"\r\n", b"\n") == b.replace(b"\r\n", b"\n")


def compare(repo: Path, ref: str, live: Path) -> dict:
    """What matches and what does not. Raises DEPLOY.Refused when `ref` or its
    list of files cannot be read."""
    commit = DEPLOY.git_rev_parse(repo, ref)
    script = DEPLOY.git_show_path(repo, commit, "scripts/apply-patches.ps1").decode("utf-8-sig")
    shipped = DEPLOY.parse_powershell_list(script, "SHIPPED")
    listed = {Path(entry).name for entry in shipped}
    shipped += [n for n in DEPLOY.BESIDE_DEPLOY_FILES if n not in listed]
    got = {"commit": commit, "checked": 0, "same": [], "line_ends": [], "differs": [],
           "missing": [], "patched_same": [], "patched_differs": [], "patched_missing": []}
    for action in DEPLOY.plan_shipped(repo, commit, live, shipped):
        got["checked"] += 1
        if action.status == "add":
            got["missing"].append(action.live_name)
        elif action.status == "unchanged":
            got["same"].append(action.live_name)
        elif _same_but_line_ends((live / action.live_name).read_bytes(),
                                 DEPLOY.git_show(repo, commit, action.repo_path)):
            got["line_ends"].append(action.live_name)
        else:
            got["differs"].append(action.live_name)
    for name in DEPLOY.PATCHED_FILES:
        target = live / name
        if not target.is_file():
            got["patched_missing"].append(name)
            continue
        published = DEPLOY.git_show_path(repo, commit, "jarvis-backend/" + name)
        key = ("patched_same" if _same_but_line_ends(target.read_bytes(), published)
               else "patched_differs")
        got[key].append(name)
    return got


def report(got: dict, ref: str, live: Path) -> tuple:
    """(the words, the exit code)."""
    bad = got["differs"] + got["missing"] + got["patched_missing"]
    good = len(got["same"]) + len(got["line_ends"])
    lines = [f"Installed folder: {live}",
             f"Compared with:    {ref} ({got['commit'][:9]})", "",
             ("DOES NOT MATCH" if bad else "MATCHES")
             + f": {good} of {got['checked']} shipped files are the same, "
             f"{len(got['differs'])} differ, {len(got['missing'])} are missing."]
    if got["line_ends"]:
        lines.append(f"({len(got['line_ends'])} of the same ones differ only in line endings.)")
    for title, key in (("Different", "differs"), ("Missing", "missing")):
        if got[key]:
            lines += ["", title + ":"] + ["  " + n for n in sorted(got[key])]
    lines += ["", "Files the patches edit in place (compared with the published copy):"]
    for key, words in (("patched_same", "same as the published copy"),
                       ("patched_differs", "NOT the published copy - cannot tell from "
                                           "this whether it is wrong"),
                       ("patched_missing", "MISSING")):
        lines += [f"  {n}: {words}" for n in got[key]]
    return "\n".join(lines) + "\n", 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--backend-path", default=str(VERSIONS.DEFAULT_BACKEND_PATH),
                    help="the installed backend folder (only ever read)")
    ap.add_argument("--ref", default="origin/main", help="the tested commit")
    ap.add_argument("--repo", default=str(REPO))
    args = ap.parse_args(argv)
    live = Path(args.backend_path)
    if not (live / "jarvis_hud.py").is_file():
        print(f"NOT CHECKED: no backend (jarvis_hud.py) in {live}")
        return 2
    try:
        got = compare(Path(args.repo), args.ref, live)
    except (DEPLOY.Refused, OSError, UnicodeDecodeError) as exc:
        print(f"NOT CHECKED: {exc}")
        return 2
    text, code = report(got, args.ref, live)
    print(text)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
