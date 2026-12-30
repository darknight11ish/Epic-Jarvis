#!/usr/bin/env python3
"""finish_new_install.py - turn a fresh copy of jarvis-backend/ into today's backend.

    python tools/finish_new_install.py --backend-path DIR            # say what it would do
    python tools/finish_new_install.py --backend-path DIR --apply    # do it
    python tools/finish_new_install.py --refresh --from-ref REF      # maintainers, see below

`scripts/apply-patches.ps1` and `scripts/install-atlas-linux.sh` run this. You
do not need to.

WHY (2026-12-30). A new PC starts from the published folder, `jarvis-backend/`.
Five of its files are not finished: `jarvis_hud.py`, `jarvis_gate.py`,
`jarvis_extract.py`, `jarvis_models.py`, `jarvis_skills.py`. They hold every
change made straight to the published copy, but not everything the patch stack
adds. The patch stack can no longer be put on top of them (55 patches were
refused), so setup stopped at step 3. The Linux installer never tried, so a
Linux backend answered "not found" for about 30 addresses and had no private chat.

WHAT IT DOES. It builds the finished five files in memory:

    the published file
      + backend/new-install/<file>.diff   what the patch stack adds to it
      + any patch newer than that diff    by the deploy tool's own rules
      + tools/repair_live_backend_gaps.py the pieces no patch carries

then compiles them, backs up what is there and writes them. No git is needed: a
downloaded zip has none. If one piece does not fit, NOTHING is written.

WHICH FOLDERS IT TOUCHES. Only one whose five files are exactly a published copy
(this one, or an older one git still knows), or exactly what this tool left
there last time - so a new release replaces them whole. One changed byte in any
of the five and it leaves the folder alone (exit 3) for the patch stack. A PC
already in use is never touched.

EXIT CODES: 0 finished, or nothing to do; 1 a check found work to do; 2 refused,
nothing written; 3 not a new install.

FOR MAINTAINERS. `backend/test_fresh_install.py` builds the finished files on
every run. If a change to `jarvis-backend/` moves lines a diff needs, it fails
and says so. Then run `--refresh --from-ref <a commit where it still worked>`:
that merges your change into the finished files and rewrites the diffs. Read
the result before committing it.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reconcile_live_backend as DEPLOY  # noqa: E402
import repair_live_backend_gaps as GAPS  # noqa: E402

FILES = DEPLOY.PATCHED_FILES
MARKER = "_atlas-new-install.json"
DIFFS = Path("backend") / "new-install"
NOT_NEW = 3


class Refused(Exception):
    """Nothing was written, and this says why."""


def _text(path: Path) -> str:
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def published(repo: Path) -> dict:
    return {name: _text(repo / "jarvis-backend" / name) for name in FILES}


def apply_diff(text: str, diff: str, name: str) -> str:
    """`text` with every hunk of `diff` applied, or Refused.

    A hunk's old lines must be in the file exactly once. Line numbers are not
    trusted: an unrelated change above a hunk moves it and changes nothing."""
    body = "\n" + text
    for number, hunk in enumerate(diff.replace("\r\n", "\n").split("\n@@ ")[1:], 1):
        lines = hunk.split("\n")[1:]
        if lines and lines[-1] == "":
            lines.pop()
        old = "\n" + "".join(l[1:] + "\n" for l in lines if l[:1] in " -")
        new = "\n" + "".join(l[1:] + "\n" for l in lines if l[:1] in " +")
        # find, not count: two copies side by side share a line end.
        at = body.find(old)
        if at < 0 or body.find(old, at + 1) >= 0:
            raise Refused(
                f"{name}: part {number} of {DIFFS.as_posix()}/{Path(name).stem}.diff fits "
                f"{'no place' if at < 0 else 'more than one place'} in the published file")
        body = body.replace(old, new, 1)
    return body[1:]


def build(repo: Path) -> dict:
    """The five finished files, from this folder's own copy. Raises Refused."""
    repo = Path(repo)
    texts = {}
    for name, text in published(repo).items():
        diff = repo / DIFFS / (Path(name).stem + ".diff")
        texts[name] = apply_diff(text, _text(diff), name) if diff.is_file() else text
    script = (repo / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8")
    patches = DEPLOY.parse_powershell_list(script, "PATCHES")
    if not patches:
        raise Refused("the patch list could not be read from scripts/apply-patches.ps1")
    work = Path(tempfile.mkdtemp(prefix="atlas-new-install-"))
    try:
        for name, text in texts.items():
            (work / name).write_text(text, encoding="utf-8", newline="")
        _deltas, staged, refusals = DEPLOY.plan_deltas(
            work, patches, repo=repo, state_patches=(), literals=True,
            show=lambda _repo, _ref, patch: (repo / "backend" / patch).read_bytes())
        if refusals:
            raise Refused("; ".join(refusals))
        for name, text in staged.items():
            (work / name).write_text(text, encoding="utf-8", newline="")
        for repair in GAPS.REPAIRS.values():
            try:
                GAPS.apply_one(work, repair, stamp="new")
            except GAPS.Refused as exc:
                raise Refused(str(exc)) from exc
        for name in FILES:
            try:
                py_compile.compile(str(work / name), cfile=str(work / "out.pyc"), doraise=True)
            except py_compile.PyCompileError as exc:
                raise Refused(f"{name}: the finished file is not valid Python ({exc.msg})") from exc
        return {name: _text(work / name) for name in FILES}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _was_published(repo: Path, texts: dict) -> bool:
    """Is every one of the five an older published copy git still knows?"""
    for name, text in texts.items():
        blob = hashlib.sha1(b"blob %d\0" % len(text.encode("utf-8"))
                            + text.encode("utf-8")).hexdigest()
        try:
            run = subprocess.run(
                ["git", "-C", str(repo), "log", "-1", "--format=%H",
                 f"--find-object={blob}", "HEAD", "--", f"jarvis-backend/{name}"],
                capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.SubprocessError):
            return False
        if run.returncode != 0 or not run.stdout.strip():
            return False
    return True


def kind_of(repo: Path, live: Path) -> str:
    """"published", "finished" (this tool's own work), or "" for any other folder."""
    try:
        now = {name: _text(live / name) for name in FILES}
    except (OSError, UnicodeDecodeError):
        return ""
    if now == published(repo):
        return "published"
    try:
        left = json.loads((live / MARKER).read_text(encoding="utf-8"))["files"]
        if all(left.get(name) == _sha(now[name]) for name in FILES):
            return "finished"
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return "published" if _was_published(repo, now) else ""


def write(live: Path, texts: dict) -> list:
    """Write the changed files; on any failure put every one of them back."""
    changed = [name for name in FILES if _text(live / name) != texts[name]]
    stamp = time.strftime("_jarvis-backup-%Y-%m-%d-%H%M%S-new-install")
    backup = live / stamp
    try:
        if changed:
            # Two runs can share a second: never reuse another run's copies.
            for n in range(2, 100):
                try:
                    backup.mkdir()
                    break
                except FileExistsError:
                    backup = live / f"{stamp}-{n}"
        for name in changed:
            shutil.copy2(live / name, backup / name)
        for name in changed:
            temp = live / (name + ".new-install.tmp")
            temp.write_text(texts[name], encoding="utf-8", newline="")
            os.replace(temp, live / name)
        (live / MARKER).write_text(json.dumps(
            {"schema": 1, "files": {name: _sha(texts[name]) for name in FILES}},
            indent=1) + "\n", encoding="utf-8")
    except OSError as exc:
        for name in changed:
            if (backup / name).is_file():
                shutil.copy2(backup / name, live / name)
            (live / (name + ".new-install.tmp")).unlink(missing_ok=True)
        raise Refused(f"the files could not be written ({type(exc).__name__}: {exc}); "
                      "the old ones were put back") from exc
    return changed


def refresh(repo: Path, ref: str) -> int:
    """Carry a change to jarvis-backend/ into the diffs by a three-way merge."""
    clashes = 0
    for name, now in published(repo).items():
        path = repo / DIFFS / (Path(name).stem + ".diff")
        if not path.is_file():
            continue
        was = DEPLOY.git_show_path(repo, ref, f"jarvis-backend/{name}").decode("utf-8")
        old_diff = DEPLOY.git_show_path(repo, ref, path.relative_to(repo).as_posix())
        done = apply_diff(was, old_diff.decode("utf-8"), name)
        with tempfile.TemporaryDirectory() as tmp:
            parts = []
            for label, text in (("finished", done), ("was", was), ("now", now)):
                part = Path(tmp) / label
                part.write_text(text, encoding="utf-8", newline="")
                parts.append(str(part))
            run = subprocess.run(["git", "merge-file", "-p", *parts], capture_output=True)
        if run.returncode < 0 or run.returncode > 127:
            raise Refused(f"{name}: git merge-file failed")
        clashes += run.returncode
        merged = run.stdout.decode("utf-8")
        path.write_text("".join(difflib.unified_diff(
            now.splitlines(True), merged.splitlines(True), f"a/{name}", f"b/{name}")),
            encoding="utf-8", newline="")
        print(f"rewrote {path.relative_to(repo).as_posix()}"
              + (f" with {run.returncode} clash(es) marked <<<<<<< in it" if run.returncode else ""))
    if clashes:
        print("Fix the marked places in the diffs by hand, then run backend/test_fresh_install.py.")
    return 1 if clashes else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--backend-path", help="the folder holding jarvis_hud.py")
    ap.add_argument("--apply", action="store_true", help="write the finished files")
    ap.add_argument("--repo", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--refresh", action="store_true", help="maintainers: rewrite the diffs")
    ap.add_argument("--from-ref", default="", help="with --refresh: a commit where they fitted")
    ns = ap.parse_args(argv)
    repo = Path(ns.repo).resolve()
    try:
        if ns.refresh:
            if not ns.from_ref:
                ap.error("--refresh needs --from-ref")
            return refresh(repo, ns.from_ref)
        if not ns.backend_path:
            ap.error("--backend-path is needed")
        live = Path(ns.backend_path).expanduser()
        kind = kind_of(repo, live)
        if not kind:
            print("not a new install: the patch stack looks after this folder")
            return NOT_NEW
        texts = build(repo)
        todo = [name for name in FILES if _text(live / name) != texts[name]]
        if not ns.apply:
            print("would finish: " + ", ".join(todo) if todo else "ok: already finished")
            return 1 if todo else 0
        changed = write(live, texts)
        print("finished: " + ", ".join(changed) if changed else "ok: already finished")
        return 0
    except (Refused, DEPLOY.Refused) as exc:
        print(f"REFUSED: {exc}. Nothing was changed.")
        return 2
    except Exception as exc:                                 # noqa: BLE001
        # An unplanned error must never read as "work to do" (exit 1). A look
        # leaves the folder to the patch list; a write says it failed.
        print(f"could not check this folder ({type(exc).__name__}: {exc})")
        return 2 if ns.apply else NOT_NEW


if __name__ == "__main__":
    sys.exit(main())
