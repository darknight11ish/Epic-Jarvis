"""Three notes bugs (2026-12-03).

    py -3 -B backend/test_notes_named_2026_12_03.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import _where  # noqa: E402

_where.require_shipped("jarvis_quick.py", "jarvis_notes.py", "jarvis_notes_edit.py")
sys.path.insert(0, str(_where.BACKEND))

import jarvis_notes as N  # noqa: E402
import jarvis_notes_edit as E  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []


def check(ok, what):
    (PASSED if ok else FAILED).append(what)
    print(("ok    " if ok else "FAIL  ") + what)


for said in ("add to the note workout log: did 20 push ups",
             "append to note workout log: did 20 push ups",
             "add to my note called workout log: did 20 push ups",
             "add to the note workout log - did 20 push ups",
             "add did 20 push ups to the note workout log"):
    got = Q.match(said)
    check(got is not None and got.name == "note_append" and got.f["name"] == "workout log"
          and got.f["text"] == "did 20 push ups", said)
check(getattr(Q.match("add to my note: buy milk"), "name", "") != "note_append"
      or Q.match("add to my note: buy milk").f.get("name") != "buy milk",
      "no name given: the words are not read as a name")
check(getattr(Q.match("add to my note buy milk, eggs"), "name", "") == "note_make",
      "a comma alone stays a daily capture")

with tempfile.TemporaryDirectory() as tmp:
    vault = Path(tmp)
    (vault / "a").mkdir()
    (vault / "b").mkdir()
    (vault / "a" / "Zebra.md").write_text("one\n", encoding="utf-8")
    (vault / "b" / "Zebra.md").write_text("two\n", encoding="utf-8")
    check(N.resolve_note("zebra", vault=str(vault)).get("code") == "ambiguous_note",
          "two notes with one title: it asks which")
    (vault / "b" / "Zebra.md").write_text("---\npinned: true\n---\ntwo\n", encoding="utf-8")
    got = N.resolve_note("zebra", vault=str(vault))
    check(got.get("ok") and got.get("path") == "b/Zebra.md", "the pinned one is used")

E._jobs["j1"] = {"state": "waiting"}
E._finish("j1", state="denied", outcome="timed_out", message="You said no, so nothing was added.")
check("ran out of time" in E._jobs["j1"]["message"], "an unanswered card is not 'you said no'")

print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
