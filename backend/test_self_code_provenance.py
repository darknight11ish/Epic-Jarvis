"""The self-code map names a commit `main` keeps, not a branch's own tip (2026-11-28).

    python3 backend/test_self_code_provenance.py

WHAT THIS PROVES. `tools/gen_self_code_map.py` records the commit the map was
taken from, and `backend/test_self_code.py` requires that commit to exist and to
be `HEAD` or one of its ancestors. Both were right on a branch and wrong after a
SQUASH MERGE, which creates a new commit with no parent link to the branch: a map
taken at a branch's tip named a commit `main` could never reach, the required
`backend` job went red on `main`, and two unrelated pull requests inherited the
red.

The owner's ruling Q1 of 2026-11-28 changed what the generator records: the merge
base `git merge-base HEAD origin/main` - the nearest commit that is already in
`main`'s history - instead of `HEAD`. This suite proves that change on REAL git
repositories made in a temporary folder, never on a mock:

  1. a map taken on a branch records the merge base, with that commit's own
     committer date, and says the merge base is the rule it used;
  2. after a real squash merge the branch's tip is orphaned - which is the
     failure before the ruling - while the commit the map records is still in
     `main`'s history, so `test_self_code.py`'s strict ancestry checks still pass
     and `--check` still matches the tree;
  3. on `main` itself the merge base IS `HEAD`, so the recorded commit and date
     are exactly what the generator recorded before the ruling;
  4. when the merge base cannot be computed (no `origin/main` remote-tracking
     ref, or a history with no merge base at all) the recorded commit falls back
     to `HEAD` - again exactly what it recorded before - and `basis` says so;
  5. the live checkout records a commit that is reachable from `HEAD` and is an
     ancestor of `origin/main`, and the committed map's shape did not change (no
     new key, no new schema number).

Nothing here opens a socket, calls a model, or reads the owner's live backend
folder: every fixture is a throwaway repository under the system temp folder.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
GIT = shutil.which("git")

PASSED, FAILED, SKIPPED = [], [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    SKIPPED.append(why)
    print(f"skip  {why}")


def generator():
    """The generator module, loaded by path - it is a tool, not an importable one."""
    spec = importlib.util.spec_from_file_location(
        "gen_self_code_map", REPO / "tools" / "gen_self_code_map.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    return gen


GEN = generator()


# --------------------------------------------------------------------------
#   Real git repositories, made in a temporary folder
# --------------------------------------------------------------------------

def git(root, *args):
    """(exit code, stdout, stderr) for one git command against `root`."""
    try:
        done = subprocess.run(["git", "-C", str(root), *args],
                              capture_output=True, check=False)
    except OSError as exc:
        return 127, "", str(exc)
    return (done.returncode,
            done.stdout.decode("utf-8", "replace").strip(),
            done.stderr.decode("utf-8", "replace").strip())


def ran(root, *args):
    """git's stdout, or an AssertionError naming the command that failed."""
    code, out, err = git(root, *args)
    if code != 0:
        raise AssertionError(f"git {' '.join(args)} failed in the fixture "
                             f"(exit {code}): {err}")
    return out


def commit_date(root, ref):
    """The commit's own committer date, as the generator records it."""
    return ran(root, "show", "-s", "--format=%cI", ref)


def is_ancestor(root, older, newer):
    """True/False, or None when git could not answer (a shallow clone cannot)."""
    code, _out, _err = git(root, "merge-base", "--is-ancestor", older, newer)
    return None if code not in (0, 1) else code == 0


def check_ancestry(name, root, older, newer, detail):
    """Check `older` is in `newer`'s history, or honestly skip when git cannot say.

    A shallow clone can refuse this answer, and `backend/run_suites.py` counts a
    skipped check as a skip - never as a pass. Every fixture below is a full
    repository, so this only ever skips on the live checkout.
    """
    got = is_ancestor(root, older, newer)
    if got is None:
        return skip(f"{name}: git could not answer in this clone, so it was NOT "
                    f"checked ({older} against {newer})")
    check(name, got, detail)


def make_repo(tmp):
    """A real repository with a `main`, a branch commit, and `origin/main`.

    The remote-tracking ref is written directly with `git update-ref`: the thing
    under test is the REF'S NAME (`origin/main`) and the history behind it, not a
    network, and no fixture here touches one.
    """
    root = tmp / "repo"
    root.mkdir()
    ran(root, "init", "-q")
    ran(root, "symbolic-ref", "HEAD", "refs/heads/main")
    ran(root, "config", "user.name", "a fixture")
    ran(root, "config", "user.email", "fixture@example.invalid")
    (root / "VERSION").write_text("9.9.9\n", encoding="utf-8")
    (root / "backend").mkdir()
    (root / "backend" / "jarvis_quick.py").write_text(
        '"""A module."""\n\n\ndef one():\n    return 1\n', encoding="utf-8")
    # The map file itself is tracked from the start, as it is in the real
    # repository: it is excluded from the map's own file lists, so re-writing it
    # must not move the tree the map describes - and a fixture that left it
    # untracked would make `--check` drift for a reason that is the fixture's.
    (root / GEN.MAP_REL).write_text("{}\n", encoding="utf-8")
    ran(root, "add", "-A")
    ran(root, "commit", "-q", "-m", "the main commit")
    base = ran(root, "rev-parse", "HEAD")
    ran(root, "update-ref", "refs/remotes/" + GEN.MAIN_REF, base)
    ran(root, "checkout", "-q", "-b", "feature")
    (root / "backend" / "jarvis_quick.py").write_text(
        '"""A module."""\n\n\ndef one():\n    return 1\n\n\ndef two():\n    return 2\n',
        encoding="utf-8")
    ran(root, "commit", "-q", "-am", "the branch commit")
    tip = ran(root, "rev-parse", "HEAD")
    return {"root": root, "base": base, "tip": tip}


@contextlib.contextmanager
def one_part_table():
    """The generator's subsystem table replaced by ONE row, for a made-up tree.

    `build_map` refuses a tree holding a file no subsystem owns, so a fixture
    repository of two source files needs a table that owns exactly those two. The
    real table is restored in a `finally`: no check may leave the generator
    looking at a tree that is not this repository's.
    """
    real = GEN.SUBSYSTEMS
    GEN.SUBSYSTEMS = ({
        "id": "fixture",
        "title": "The one part a made-up tree has",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "Owns every file the fixture commits, so a map can be built from it.",
        "modules": ("jarvis_quick",),
        "paths": ("VERSION",),
        "key_modules": (),
        "tests": (),
        "docs": (),
    },)
    try:
        yield
    finally:
        GEN.SUBSYSTEMS = real


def squash_merge(root, branch="feature", message="the pull request (#1)"):
    """Land `branch` on `main` the way GitHub does: ONE new commit, no parent link.

    This is a real squash merge - `git merge --squash` stages the branch's tree
    on main's tip and `git commit` writes one ordinary commit - so the branch's
    own commits are in no part of `main`'s history afterwards. It is the exact
    shape that orphaned the map's provenance before the ruling.
    """
    ran(root, "checkout", "-q", "main")
    code, _out, err = git(root, "merge", "--squash", branch)
    if code != 0:
        raise AssertionError(f"the fixture's squash merge failed: {err}")
    ran(root, "commit", "-q", "-m", message)
    squash = ran(root, "rev-parse", "HEAD")
    # A fetch after the merge would move origin/main to the squash commit.
    ran(root, "update-ref", "refs/remotes/" + GEN.MAIN_REF, squash)
    return squash


# --------------------------------------------------------------------------
#   1. What a map taken on a branch records
# --------------------------------------------------------------------------

def t_a_map_taken_on_a_branch_records_the_merge_base():
    if not GIT:
        return skip("git is not installed, so the merge-base provenance cannot be exercised")
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_repo(Path(tmp))
        root, base, tip = fx["root"], fx["base"], fx["tip"]
        info = GEN.provenance(root)
        check("a map taken on a branch records the merge base as its commit",
              info["ref"] == base, f"{info['ref']} != {base}")
        check("... not the branch's own tip, which a squash merge replaces",
              info["ref"] != tip, f"recorded {info['ref'][:9]}, branch tip {tip[:9]}")
        check("... and it says the merge base is the rule it used",
              info["basis"] == "merge-base", str(info["basis"]))
        check("... with that commit's own committer date, not the branch's and not now",
              info["built_at"] == commit_date(root, base),
              f"{info['built_at']} != {commit_date(root, base)}")
        check("the recorded commit is reachable from HEAD",
              is_ancestor(root, info["ref"], "HEAD") is True,
              f"{info['ref']} is not in HEAD's history")
        check("... and is an ancestor of origin/main, so main's history keeps it",
              is_ancestor(root, info["ref"], GEN.MAIN_REF) is True,
              f"{info['ref']} is not in {GEN.MAIN_REF}'s history")
        check("two runs on one tree record the same commit, date and basis",
              GEN.provenance(root) == info, str(GEN.provenance(root)))
        # The MAP is what is committed, so generate() - not just provenance() -
        # has to carry the merge base into the file's own bytes.
        with one_part_table():
            doc = json.loads(GEN.generate(root))
        check("the map file itself records the merge base",
              doc["ref"] == base, str(doc["ref"]))
        check("... and its build date is that commit's own date",
              doc["built_at"] == info["built_at"], str(doc["built_at"]))
        check("the map's shape did not change: no 'basis' key, schema 1",
              "basis" not in doc and doc["schema"] == GEN.SCHEMA,
              str(sorted(doc)))
        # `main()` is the command a person runs, so it is proved as a consumer.
        out = Path(tmp) / "written-map.json"
        captured = io.StringIO()
        with one_part_table(), contextlib.redirect_stdout(captured):
            rc = GEN.main(["--map-out", str(out)], root=root)
        wrote = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
        check("the generator's own write path records the merge base",
              rc == 0 and wrote.get("ref") == base,
              f"exit {rc}; ref {wrote.get('ref')}; {captured.getvalue()[:300]}")


# --------------------------------------------------------------------------
#   2. The squash merge: the failure before the ruling, and the fix after it
# --------------------------------------------------------------------------

def t_a_squash_merge_keeps_the_commit_the_map_records():
    if not GIT:
        return skip("git is not installed, so a squash merge cannot be exercised")
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_repo(Path(tmp))
        root, base, tip = fx["root"], fx["base"], fx["tip"]
        # The map is taken ON THE BRANCH and committed there - what the re-take
        # workflow tells a person to do, and the shape that used to redden main.
        with one_part_table():
            taken = GEN.generate(root)
        (root / GEN.MAP_REL).write_text(taken, encoding="utf-8")
        ran(root, "add", GEN.MAP_REL)
        ran(root, "commit", "-q", "-m", "the map, taken on the branch")
        doc = json.loads((root / GEN.MAP_REL).read_text(encoding="utf-8"))
        recorded = doc["ref"]
        squash = squash_merge(root)
        check("after a real squash merge the branch's own tip is in no part of "
              "main's history (the failure the ruling fixes)",
              is_ancestor(root, tip, "HEAD") is False, f"{tip[:9]} is in main")
        check("... while the commit the map records still is",
              is_ancestor(root, recorded, "HEAD") is True,
              f"{recorded[:9]} is not in main's history")
        # The three strict ancestry checks `backend/test_self_code.py` makes on
        # the committed map, made the same way - unrelaxed.
        check("the map's commit exists in the repository",
              git(root, "cat-file", "-e", recorded + "^{commit}")[0] == 0, recorded)
        check("... is HEAD or one of its ancestors (test_self_code.py's strict check)",
              recorded != squash and is_ancestor(root, recorded, "HEAD") is True,
              f"{recorded} is neither HEAD nor an ancestor")
        check("... and the map's build date is that commit's own date, not now",
              doc["built_at"] == commit_date(root, recorded),
              f"{doc['built_at']} != {commit_date(root, recorded)}")
        check("... and it is an ancestor of origin/main, so a later merge keeps it too",
              is_ancestor(root, recorded, GEN.MAIN_REF) is True,
              f"{recorded} is not in {GEN.MAIN_REF}'s history")
        captured = io.StringIO()
        with one_part_table(), contextlib.redirect_stdout(captured):
            rc = GEN.check(root)
        said = captured.getvalue().strip()
        check("--check still passes on the merged tree: the map matches this tree "
              "with a merge base as the commit it names", rc == 0, said[:300])
        check("... and it says the map matches, rather than drifting",
              "matches this tree" in said, said[:300])


# --------------------------------------------------------------------------
#   3. On main, nothing changed
# --------------------------------------------------------------------------

def t_on_main_the_recorded_commit_is_still_HEAD():
    if not GIT:
        return skip("git is not installed, so the merge base cannot be exercised")
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_repo(Path(tmp))
        root = fx["root"]
        ran(root, "checkout", "-q", "main")
        head = ran(root, "rev-parse", "HEAD")
        info = GEN.provenance(root)
        check("on main the merge base IS HEAD, so the recorded commit is HEAD",
              info["ref"] == head, f"{info['ref']} != {head}")
        check("... and the recorded date is HEAD's own date",
              info["built_at"] == commit_date(root, head), str(info["built_at"]))
        check("... so a map taken on main records exactly what it recorded before "
              "the ruling",
              info["ref"] == fx["base"] and info["built_at"] == commit_date(root, "HEAD"),
              str(info))


# --------------------------------------------------------------------------
#   4. Honest degradation when the merge base cannot be computed
# --------------------------------------------------------------------------

def t_without_origin_main_the_fallback_records_HEAD_and_says_so():
    if not GIT:
        return skip("git is not installed, so the fallback cannot be exercised")
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_repo(Path(tmp))
        root, tip = fx["root"], fx["tip"]
        ran(root, "update-ref", "-d", "refs/remotes/" + GEN.MAIN_REF)
        info = GEN.provenance(root)
        check("with no origin/main the recorded commit falls back to HEAD",
              info["ref"] == ran(root, "rev-parse", "HEAD"),
              f"{info['ref']} is not HEAD")
        check("... which is exactly what the generator recorded before the ruling",
              info["ref"] == tip and info["built_at"] == commit_date(root, "HEAD"),
              str(info))
        check("... and the answer says which rule named it, so a reader can tell",
              info["basis"] == "HEAD", str(info["basis"]))
        check("... deterministically: the same tree gives the same answer twice",
              GEN.provenance(root) == info, str(GEN.provenance(root)))


def t_an_unrelated_history_falls_back_too():
    if not GIT:
        return skip("git is not installed, so the fallback cannot be exercised")
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_repo(Path(tmp))
        root = fx["root"]
        # A history that was never based on main: origin/main IS present, so the
        # only reason to fall back is git's own "no merge base" answer.
        ran(root, "checkout", "-q", "--orphan", "island")
        (root / "island.txt").write_text("a line\n", encoding="utf-8")
        ran(root, "add", "-A")
        ran(root, "commit", "-q", "-m", "an unrelated history")
        island = ran(root, "rev-parse", "HEAD")
        info = GEN.provenance(root)
        check("a HEAD with no merge base with origin/main falls back to HEAD",
              info["ref"] == island, f"{info['ref']} != {island}")
        check("... and says the fallback is the rule it used",
              info["basis"] == "HEAD", str(info["basis"]))


# --------------------------------------------------------------------------
#   5. The live checkout
# --------------------------------------------------------------------------

def repo_git(*args):
    """(exit code, stdout, stderr) for one git command in this repository."""
    return git(REPO, *args)


def t_the_live_checkout_records_a_commit_main_keeps():
    if not GIT:
        return skip("git is not installed, so the merge base cannot be exercised")
    code, _main_sha, _err = repo_git("rev-parse", "--verify",
                                     GEN.MAIN_REF + "^{commit}")
    if code != 0:
        return skip(f"this checkout has no {GEN.MAIN_REF} remote-tracking ref, so "
                    "the merge base cannot be asked for here")
    code, base, err = repo_git("merge-base", "HEAD", GEN.MAIN_REF)
    if code != 0:
        return skip(f"git cannot compute the merge base here ({err.splitlines()[0] if err else code})"
                    " - a shallow clone cannot, and the generator falls back to HEAD there")
    info = GEN.provenance(REPO)
    check("on this checkout the generator records the merge base with origin/main",
          info["ref"] == base, f"{info['ref']} != {base}")
    check("... and says the merge base is the rule it used",
          info["basis"] == "merge-base", str(info["basis"]))
    check_ancestry("the recorded commit is reachable from HEAD",
                   REPO, info["ref"], "HEAD", str(info["ref"]))
    check_ancestry("... and is an ancestor of origin/main, so a squash merge "
                   "cannot orphan it", REPO, info["ref"], GEN.MAIN_REF, str(info["ref"]))
    code, head, _err = repo_git("rev-parse", "HEAD")
    if code != 0 or not head:
        skip("this checkout's HEAD could not be read, so whether the recorded "
             "commit is the branch's tip was NOT checked")
    else:
        check("... and it equals HEAD exactly when HEAD already IS the merge base "
              "(so on a branch it is not the branch's own tip)",
              head == base or info["ref"] != head,
              f"recorded {info['ref']}, HEAD {head}, merge base {base}")
    doc = json.loads((REPO / GEN.MAP_REL).read_text(encoding="utf-8"))
    check("the committed map's shape did not change: no 'basis' key, schema 1",
          "basis" not in doc and doc["schema"] == 1, str(sorted(doc))[:200])
    check_ancestry("... and the committed map's commit is still in HEAD's history "
                   "(test_self_code.py's strict check, unrelaxed)",
                   REPO, doc["ref"], "HEAD", str(doc["ref"]))


# --------------------------------------------------------------------------

def main():
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"--- {name} ---")
            try:
                fn()
            except Exception as exc:  # pragma: no cover
                traceback.print_exc()
                check(f"{name} ran without crashing", False, repr(exc))
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
