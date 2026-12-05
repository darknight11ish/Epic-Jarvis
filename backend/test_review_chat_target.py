"""Chat must not review this PC's folder when another repository was named.

Measured on the owner's PC, 2026-12-04: "review the changes in pull request 1
on <practice repo>" answered with the local checkout's diff.
"""
import sys

import _where  # noqa: F401

import jarvis_quick as Q

FAILED = []


def check(name, ok, detail=None):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"  {detail!r}"))
    if not ok:
        FAILED.append(name)


for said in ("review the changes in pull request 1 on jarvis-coding-field-test",
             "review pr 3 on owner/some-repo"):
    got = Q._self_review(said)
    check("another repository is not answered from this folder: " + said,
          got is None, got)
got = Q._self_review("review the changes in pull request 7")
check("a pull request number is not dropped",
      got is not None and got.f.get("pr") == 7, got)
got = Q._self_review("review my changes")
check("the plain sentence still works",
      got is not None and got.name == "review_packet", got)
print(f"\n{len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
