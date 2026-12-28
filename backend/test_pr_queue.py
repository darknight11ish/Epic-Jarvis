"""The queue planner: batches that merge cleanly, tried on a real git repo."""
import subprocess
import sys
import tempfile
from pathlib import Path

import _where  # noqa: F401  (puts the shipped modules on the path)
import jarvis_pr_queue as Q

failed = 0


def check(name, ok):
    global failed
    print(("ok   " if ok else "FAIL ") + name)
    failed += 0 if ok else 1


def git(d, *a):
    return subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t",
                           "-c", "commit.gpgsign=false", *a],
                          check=True, capture_output=True, text=True).stdout.strip()


with tempfile.TemporaryDirectory() as d:
    git(d, "init", "-q", "-b", "main")
    for f in ("a", "b"):
        Path(d, f).write_text("one\n")
    git(d, "add", ".")
    git(d, "commit", "-qm", "start")
    base = git(d, "rev-parse", "HEAD")

    def branch(name, path, text, frm=base):
        git(d, "checkout", "-q", "-B", name, frm)
        Path(d, path).write_text(text)
        git(d, "add", ".")
        git(d, "commit", "-qm", name)
        return git(d, "rev-parse", "HEAD")

    one = branch("one", "a", "from one\n")
    two = branch("two", "b", "from two\n")
    three = branch("three", "a", "from three\n")  # clashes with one, not main
    main = branch("main", "c", "moved\n")
    stale = branch("stale", "c", "other\n")        # clashes with main
    heads = git(d, "for-each-ref", "--format=%(refname) %(objectname)")
    prs = [{"number": 1, "head": one}, {"number": 2, "head": two},
           {"number": 3, "head": three}, {"number": 4, "head": stale},
           {"number": 5, "head": two, "draft": True}]
    got = Q.plan(prs, Q.git_merger(d, main))
    check("clean ones share a batch", got["batches"] == [[1, 2], [3]])
    check("one that clashes with main is named", got["clashes"] == [4])
    check("a draft is left out, with why", got["left"] == {5: "still a draft"})
    check("no branch moved", heads == git(d, "for-each-ref", "--format=%(refname) %(objectname)"))
    check("batch size is kept",
          Q.plan(prs[:2], Q.git_merger(d, main), max_batch=1)["batches"] == [[1], [2]])
    try:
        Q.git_merger(d, main)(None, "0" * 40)
        check("a head git does not have is an error, not a clash", False)
    except RuntimeError:
        check("a head git does not have is an error, not a clash", True)

check("job slots are shared", Q.minutes_of_checks(6, 205) == 62)
check("the words name the batches", "Batch 2: #3" in Q.words(got, 205))
print(f"{8 - failed} passed, 0 skipped, {failed} failed")
sys.exit(1 if failed else 0)
