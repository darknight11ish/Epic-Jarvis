"""jarvis_pr_queue.py - which pull requests can safely go together.

THE OWNER'S ASK (2026-12-27). Atlas should manage a long pull request queue
without the owner correcting it. Every pull request checked on its own costs a
full run of the checks, and many of them clash once one has merged. This plans
small batches instead: a pull request joins a batch only if it merges cleanly
on top of the ones already in it.

IT ONLY READS. It builds no branch, pushes nothing and merges nothing. The
trial merges are `git merge-tree`, which writes objects into the local copy and
changes no branch and no working file. A clean text merge is NOT a promise that
the checks pass; only the checks say that.
"""
from __future__ import annotations

import subprocess
from typing import Callable, Optional

import jarvis_child_env

#: Small on purpose: when a batch fails, a small one is quick to take apart.
MAX_BATCH = 5
#: GitHub's limit on jobs running at once for a free account.
HOSTED_JOBS_AT_ONCE = 20


def git_merger(repo_dir: str, base: str) -> Callable:
    """`merge(tip, head)` -> the new tip, or None when the two clash.
    `tip` None means `base`."""
    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", "-C", repo_dir, "-c", "user.name=atlas-planner",
             "-c", "user.email=planner@localhost", *args],
            capture_output=True, text=True, timeout=120,
            env=jarvis_child_env.inherited())

    def merge(tip: Optional[str], head: str) -> Optional[str]:
        tip = tip or base
        for commit in (tip, head):
            # merge-tree answers 1 for a missing commit too, the same as a clash.
            if git("cat-file", "-e", commit + "^{commit}").returncode != 0:
                raise RuntimeError(f"this copy does not have commit {commit[:12]}")
        tree = git("merge-tree", "--write-tree", tip, head)
        if tree.returncode == 1:
            return None
        if tree.returncode != 0:
            raise RuntimeError("git could not try the merge: " + tree.stderr.strip()[:200])
        made = git("commit-tree", tree.stdout.split()[0], "-p", tip, "-p", head, "-m", "trial")
        if made.returncode != 0:
            raise RuntimeError("git could not record the trial: " + made.stderr.strip()[:200])
        return made.stdout.strip()

    return merge


def plan(prs: list, merge: Callable, *, max_batch: int = MAX_BATCH) -> dict:
    """`prs`: dicts with `number`, `head` and optionally `draft`, `held`.
    Given in the order the owner wants them. Returns
    `{"batches": [[n, ...]], "clashes": [n], "left": {n: why}}`.

    A pull request that clashes with the base itself goes in `clashes`. One
    that only clashes with others in a batch waits for a later batch."""
    size = max(1, int(max_batch))
    left: dict = {}
    batches: list = []  # [(tip, [numbers])]
    clashes: list = []
    for pr in prs:
        number = pr["number"]
        if pr.get("draft"):
            left[number] = "still a draft"
            continue
        if pr.get("held"):
            left[number] = "on hold"
            continue
        if merge(None, pr["head"]) is None:
            clashes.append(number)
            continue
        for i, (tip, members) in enumerate(batches):
            if len(members) >= size:
                continue
            new_tip = merge(tip, pr["head"])
            if new_tip is not None:
                batches[i] = (new_tip, members + [number])
                break
        else:
            batches.append((merge(None, pr["head"]), [number]))
    return {"batches": [m for _, m in batches], "clashes": clashes, "left": left}


def minutes_of_checks(runs: int, job_minutes_each: float,
                      at_once: int = HOSTED_JOBS_AT_ONCE) -> int:
    """The least time `runs` full check runs can take, sharing GitHub's job
    slots. A floor, not a forecast: it ignores other work in the line."""
    return int(round(max(0, runs) * max(0.0, job_minutes_each) / max(1, at_once)))


def words(result: dict, job_minutes_each: float = 0) -> str:
    batches, clashes, left = result["batches"], result["clashes"], result["left"]
    ready = sum(len(b) for b in batches)
    out = [f"{ready} pull request(s) can go in {len(batches)} batch(es)."]
    for i, b in enumerate(batches, 1):
        out.append(f"Batch {i}: " + ", ".join(f"#{n}" for n in b))
    if clashes:
        out.append("Clash with the main branch and need fixing first: "
                   + ", ".join(f"#{n}" for n in clashes))
    if left:
        out.append("Left out: " + ", ".join(f"#{n} ({why})" for n, why in left.items()))
    if job_minutes_each and ready:
        out.append(
            f"Checks: at least {minutes_of_checks(len(batches), job_minutes_each)} minutes "
            f"in batches, against {minutes_of_checks(ready, job_minutes_each)} one at a time.")
    return "\n".join(out)
