#!/usr/bin/env python3
"""test_notes_hardening.py - the deferred notes hardening, proved.

    python3 backend/test_notes_hardening.py

WHAT THIS SUITE PROVES (the 2026-11-29 audit's notes tail):

1. STRICT UTF-8 ON THE READ-MODIFY-SAVE PATHS: a note whose bytes are not valid
   UTF-8 is refused with a plain sentence BEFORE any card and BEFORE any write,
   and the file on disk is left byte-identical. `handle_append` and the dated-
   entry helper are driven directly; the other write routes share the same
   strict decode (tag/surgical/merge are already pinned by their own suites).
2. `.txt` PARITY: a `.md` and a `.txt` note are both found by the vault walker
   and by the plain-folder search; a `.pdf` is not searched. The answer sentence
   no longer claims "only .md".
3. `ambiguous_note`: two notes answering to one name now carry the renamed
   resolver code (`ambiguous_note`), both candidates are still named, and the
   edit path still ACCEPTS the one-release-old code string as a caller guard.

A throwaway vault and config; no network, no card, no owner's files.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)

WORK = Path(tempfile.mkdtemp(prefix="jarvis-notes-hard-"))
VAULT = WORK / "vault"
VAULT.mkdir(parents=True, exist_ok=True)
(VAULT / ".obsidian").mkdir(exist_ok=True)
CONFIG = WORK / "config"
CONFIG.mkdir(parents=True, exist_ok=True)
os.environ["JARVIS_OBSIDIAN_VAULT"] = str(VAULT)
os.environ["OPENJARVIS_CONFIG_DIR"] = str(CONFIG)
os.environ["OPENJARVIS_HOME"] = str(WORK)

import jarvis_notes as N  # noqa: E402
import jarvis_notes_edit as E  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name
          + (("\n        " + str(detail)) if detail and not cond else ""))


# ------------------------------------------------------------------ 1. UTF-8
def t_non_utf8_append_is_refused_before_any_write():
    bad = VAULT / "Latin note.md"
    data = b"caf\xe9 in latin-1, not utf-8\n"
    bad.write_bytes(data)
    sha = hashlib.sha256(data).hexdigest()
    code, out = E.handle_append({"path": "Latin note.md", "text": " one more line",
                                 "expected_sha256": sha})
    said = json.dumps(out, ensure_ascii=False)
    check("a non-UTF-8 note is refused with 400, before any card", code == 400,
          (code, said[:240]))
    check("... the sentence says it is not valid UTF-8", "not valid UTF-8" in said,
          said[:320])
    check("... and the note is left byte-identical", bad.read_bytes() == data,
          bad.read_bytes())


def t_dated_entry_refuses_non_utf8():
    data = b"\xff\xfe not utf-8\n"
    new, at, block, why = E._dated_entry(data, "an entry", "2026-11-30")
    check("the dated-entry helper refuses non-UTF-8 bytes", new is None and bool(why), why)
    check("... naming the UTF-8 rule in plain words", "not valid UTF-8" in str(why), why)


def t_read_still_answers_non_utf8_without_writing():
    bad = VAULT / "Binary-ish.md"
    data = b"ok text \x80 with one bad byte\n"
    bad.write_bytes(data)
    code, out = E.handle_read("path=Binary-ish.md")
    check("reading a non-UTF-8 note still answers (read-only, replacement chars)",
          code == 200 and out.get("ok") is True, (code, str(out)[:200]))
    check("... and the read did not rewrite the bytes", bad.read_bytes() == data)


# ------------------------------------------------------------------ 2. .txt
def t_txt_and_md_are_both_notes():
    folder = WORK / "plain"
    folder.mkdir(exist_ok=True)
    (folder / "Alpha.md").write_text("needle alpha", encoding="utf-8")
    (folder / "Beta.txt").write_text("needle beta", encoding="utf-8")
    (folder / "Gamma.pdf").write_bytes(b"%PDF-1.4 needle gamma")
    p = N.Plan(backend="vault", query="needle", limit=5, folder=str(folder))
    out = N.run(p, approved=True)
    refs = sorted(str(r.get("ref") or "") for r in (out.get("results") or []))
    check("the plain-folder search reads .md AND .txt", refs == ["Alpha.md", "Beta.txt"], refs)
    check("... a .pdf is not searched", "Gamma.pdf" not in refs, refs)
    check("... and the count of files read is 2", out.get("files_searched") == 2,
          out.get("files_searched"))

    (VAULT / "Vault note.txt").write_text("a text note in the vault", encoding="utf-8")
    (VAULT / "Vault note.md").write_text("a markdown note in the vault", encoding="utf-8")
    rows = N._vault_notes(VAULT)
    paths = sorted(str(r.get("path") or "") for r in rows)
    check("the vault walker lists the .txt note too", "Vault note.txt" in paths, paths)
    check("... beside the .md note", "Vault note.md" in paths, paths)


def t_ambiguous_note_rename():
    v = WORK / "vault-two"
    (v / "A").mkdir(parents=True, exist_ok=True)
    (v / "B").mkdir(exist_ok=True)
    (v / "A" / "Note.md").write_text("# A\n", encoding="utf-8")
    (v / "B" / "Note.md").write_text("# B\n", encoding="utf-8")
    got = N.resolve_note("Note", vault=v)
    check("two notes answering to one name carry the renamed code ambiguous_note",
          got.get("ok") is False and got.get("code") == "ambiguous_note", got)
    check("... and both candidates are still named",
          len(got.get("candidates") or []) == 2, got.get("candidates"))
    import jarvis_note_capture as C
    old = N.resolve_note
    try:
        N.resolve_note = lambda name, **kw: {"ok": False,
                                             "code": "ambiguous_section",
                                             "reason": "Alpha and Beta both match"}
        why, code = C._existing_note_refusal("Note")
    finally:
        N.resolve_note = old
    check("the capture mapper still ACCEPTS the one-release-old code string",
          code == "ambiguous_note" and "Alpha and Beta both match" in str(why),
          (code, why))


def main() -> int:
    for fn in (t_non_utf8_append_is_refused_before_any_write,
               t_dated_entry_refuses_non_utf8,
               t_read_still_answers_non_utf8_without_writing,
               t_txt_and_md_are_both_notes,
               t_ambiguous_note_rename):
        try:
            fn()
        except Exception:                                   # noqa: BLE001
            FAILED.append(fn.__name__)
            print("FAIL " + fn.__name__ + " raised:")
            traceback.print_exc()
    print("\n%d passed, %d failed" % (len(PASSED), len(FAILED)))
    if FAILED:
        print("FAILED: " + ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

