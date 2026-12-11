"""test_notes_field_fixes.py - the notes bugs the PC field test found, fixed.

    python -B backend/test_notes_field_fixes.py

What this proves, on a temporary vault and a fake gate (no network, no model,
no owner's file; every note here is made up):

1. A note whose title ends in "Note" is found by its title; two notes that
   differ only by that word are asked about, never guessed.
2. The approval card carries the words (or the exact before and after), bounded,
   and nothing while the lists are hidden.
3. A change left on its card hands the apps a `note_job`, and that job reports
   waiting, then what really happened.
4. "Where is my ... note?" names the file and folder.
5. A pasted note command is not run, and says so.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import sys
import tempfile
import threading
import time
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_notes_edit.py", "jarvis_quick.py", "jarvis_notes.py",
                "jarvis_note_capture.py")

_TMP = Path(tempfile.gettempdir()) / ("jarvis-notes-field-" + secrets.token_hex(6))
_TMP.mkdir(parents=True, exist_ok=True)
VAULT = _TMP / "vault"
(VAULT / ".obsidian").mkdir(parents=True, exist_ok=True)
CONF = _TMP / "config"
CONF.mkdir(exist_ok=True)
os.environ["OPENJARVIS_HOME"] = str(_TMP / "home")
os.environ["OPENJARVIS_CONFIG_DIR"] = str(CONF)
os.environ["JARVIS_RECEIPTS_DB"] = str(_TMP / "receipts.db")
os.environ["JARVIS_OBSIDIAN_VAULT"] = str(VAULT)

FW = types.ModuleType("jarvis_framework")
FW.CONFIG_DIR = CONF
FW.LOG_DIR = _TMP / "log"
FW.load_framework = lambda: {"notes": {"obsidian": {"vault_directory": str(VAULT)}}}
FW.action_tier = lambda action: "ask" if action == "edit_vault_note" else "auto"
FW.audit_log = lambda event, detail: None
sys.modules["jarvis_framework"] = FW

_GATE_MODULE = types.ModuleType("jarvis_gate")


class _Approved:
    allowed = True
    outcome = "approved"
    tier = "auto"
    reason = ""


_GATE_MODULE.check = lambda *a, **k: _Approved()
_GATE_MODULE.taint_active = lambda: False
sys.modules["jarvis_gate"] = _GATE_MODULE

import jarvis_note_capture as C  # noqa: E402
import jarvis_notes_edit as E  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if not cond else ""))


def reset_vault(*names):
    for child in list(VAULT.iterdir()):
        if child.name == ".obsidian":
            continue
        if child.is_dir():
            shutil.rmtree(child, ignore_errors=True)
        else:
            child.unlink(missing_ok=True)
    E._reset_for_tests()
    for name in names:
        p = VAULT / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"First line.\n")


class _Verdict:
    tier = "ask"
    reason = ""

    def __init__(self, allowed, outcome):
        self.allowed = allowed
        self.outcome = outcome


def gate_that(allowed, cards, release):
    def gate(action, detail, prompt):
        cards.append({"action": action, "detail": detail, "prompt": prompt})
        release.wait(10)
        return _Verdict(allowed, "approved" if allowed else "denied")
    return gate


def ask(text, provenance="typed"):
    return Q.answer_turn({"messages": [
        {"role": "user", "content": text, "provenance": provenance}]}, private=False)


def settled(job_id):
    for _ in range(200):
        code, job = C.capture_status(job_id)
        if job.get("state") != "waiting":
            return code, job
        time.sleep(0.05)
    return C.capture_status(job_id)


def with_gate(allowed, fn):
    cards, release = [], threading.Event()
    old = E._gate_check
    E._gate_check = gate_that(allowed, cards, release)
    try:
        return fn(cards, release)
    finally:
        release.set()
        E._gate_check = old


def t_a_title_ending_in_note_is_found():
    reset_vault("Garden Practice Note.md", "Gym Notes.md", "Ideas.md")
    for typed in ("Garden Practice", "garden practice", "note called Garden Practice",
                  "my note named garden practice", "Garden Practice Note.md"):
        found = Q._find_note(typed)
        check(f"find: {typed!r} is the practice note",
              found[0] == "Garden Practice Note.md", repr(found[:3]))
    check("find: 'Gym' is 'Gym Notes'", Q._find_note("Gym")[0] == "Gym Notes.md",
          repr(Q._find_note("Gym")[:3]))
    check("find: a plain title still works", Q._find_note("Ideas")[0] == "Ideas.md")
    check("find: a name that is not there stays not found",
          Q._find_note("Nothing Here")[0] in (None, ""), repr(Q._find_note("Nothing Here")[:3]))


def t_two_notes_differing_by_that_word_are_asked_about():
    reset_vault("Shopping.md", "Shopping Note.md", "Shopping Notes.md")
    found = Q._find_note("Shopping")
    check("ambiguous: 'Shopping' beside 'Shopping Note' is asked about",
          found[0] in (None, ""), repr(found[:3]))
    reset_vault("Plans Note.md", "Plans Notes.md")
    found = Q._find_note("Plans")
    check("ambiguous: two candidates are never guessed", found[0] in (None, ""),
          repr(found[:3]))
    check("ambiguous: ... and the sentence says how to say which",
          "full file name" in " ".join(str(x) for x in found), repr(found))
    check("ambiguous: the full file name picks one",
          Q._find_note("Plans Note.md")[0] == "Plans Note.md")


def t_the_card_shows_the_words_and_the_job_is_followed():
    reset_vault("Garden Practice Note.md")

    def run(cards, release):
        got = ask("add water the tomatoes to my Garden Practice Note")
        check("follow: the chat answer waits on a card",
              got is not None and "approval card" in got.reply, repr(got and got.reply))
        job = got.note_job if got is not None else ""
        check("follow: it hands the apps a note_job",
              isinstance(job, str) and job.startswith("note_") and len(job) == 21, repr(job))
        for _ in range(100):
            if cards:
                break
            time.sleep(0.02)
        card = cards[0] if cards else {"detail": {}, "prompt": ""}
        keys = list(card["detail"])
        check("card: the words are on it, first",
              keys[:1] == ["text"] and "water the tomatoes" in card["detail"]["text"],
              repr(card["detail"])[:300])
        check("card: ... and in its prompt or text, not a byte count alone",
              "water the tomatoes" in json.dumps(card), repr(card)[:300])
        code, status = C.capture_status(job)
        check("follow: waiting while the card is open",
              code == 202 and status.get("state") == "waiting", f"{code} {status}")
        release.set()
        code, status = settled(job)
        check("follow: then filed, in the editor's own sentence",
              code == 200 and status.get("state") == "filed" and status.get("message"),
              f"{code} {status}")
        check("follow: the status never carries the note's words",
              "water the tomatoes" not in json.dumps(status), repr(status))
        check("follow: the note really changed",
              b"water the tomatoes" in (VAULT / "Garden Practice Note.md").read_bytes())

    with_gate(True, run)


def t_a_refused_card_reads_as_not_filed():
    reset_vault("Garden Practice Note.md")

    def run(cards, release):
        got = ask("add weed the path to my Garden Practice Note")
        release.set()
        code, status = settled(got.note_job)
        check("deny: not filed", status.get("state") == "not_filed" and status.get("ok") is False,
              f"{code} {status}")
        check("deny: the note is untouched",
              (VAULT / "Garden Practice Note.md").read_bytes() == b"First line.\n")

    with_gate(False, run)


def t_only_a_full_job_id_is_followed():
    reset_vault()
    for bad in ("note_0123", "note_0123456789abcdef", "note_%", "job_0123456789abcdef"):
        code, status = C.capture_status(bad)
        check(f"job id: {bad!r} is unknown", code == 404, f"{code} {status}")


def t_long_and_hidden_card_words():
    detail = {"path": "Garden.md"}
    long = E._with_card_words("add", detail, ("é" * 6000).encode("utf-8"))
    check("long: the card detail stays inside the gate's limit",
          len(json.dumps(long)) <= 3800, str(len(json.dumps(long))))
    check("long: ... and says only part is shown", "Only the first" in long["text"])
    old = E._hidden_lists
    E._hidden_lists = lambda: True
    try:
        hidden = E._with_card_words("add", detail, b"water the tomatoes")
        check("hidden: no words on the card", "tomatoes" not in json.dumps(hidden),
              repr(hidden))
    finally:
        E._hidden_lists = old


def t_where_is_my_note():
    reset_vault("Garden Practice Note.md", "Home/Tools Note.md")
    got = ask("where is my Garden Practice Note?")
    check("where: names the file at the top of the vault",
          got is not None and got.intent == "note_location"
          and "Garden Practice Note.md" in got.reply and "top of your" in got.reply,
          repr(got and got.reply))
    got = ask("where is my Tools note?")
    check("where: names the folder",
          got is not None and "Home" in got.reply and "Tools Note.md" in got.reply,
          repr(got and got.reply))
    got = ask("where is my doctor's note?")
    check("where: a thing that is not a note is left to the AI",
          got is None or got.intent != "note_location", repr(got and got.reply))
    old = Q._notes_hidden
    Q._notes_hidden = lambda: True
    try:
        got = ask("where is my Garden Practice Note?")
        check("where: hidden lists give no title or folder",
              got is not None and "Garden Practice" not in got.reply, repr(got and got.reply))
    finally:
        Q._notes_hidden = old


def t_a_pasted_command_is_explained_never_run():
    reset_vault("Garden Practice Note.md")

    def run(cards, release):
        for text in ("add weed the path to my Garden Practice Note",
                     "create a note called Compost with turn it weekly"):
            got = ask(text, "pasted")
            check(f"pasted: {text!r} is explained",
                  got is not None and got.intent == "note_pasted"
                  and got.reply == Q.NOTE_PASTED_SAID and not got.note_job,
                  repr(got and (got.intent, got.reply)))
        check("pasted: no card was raised", cards == [], repr(cards))
        check("pasted: nothing was written",
              sorted(p.name for p in VAULT.glob("*.md")) == ["Garden Practice Note.md"]
              and (VAULT / "Garden Practice Note.md").read_bytes() == b"First line.\n")
        for text, prov in (("what does my Garden Practice Note say?", "pasted"),
                           ("here is an email\nadd this to my Garden Practice Note", "pasted"),
                           ("add this to my Garden Practice Note", "shared")):
            got = ask(text, prov)
            check(f"pasted: {prov} {text[:30]!r} is not claimed",
                  got is None or got.intent != "note_pasted", repr(got and got.intent))

    with_gate(True, run)


def t_a_colon_in_a_new_note_title_becomes_a_dash():
    """Field test 0.2.770: the create route itself must not refuse a colon."""
    reset_vault()
    code, got = E.handle_create({"path": "zz test: buy birdseed.md", "text": "x"})
    check("create with a colon: made, with a dash",
          code == 200 and got.get("path") == "zz test - buy birdseed.md", (code, got))
    check("... and says it changed the title",
          "dash" in str(got.get("message")) and got.get("renamed_from") == "zz test: buy birdseed.md", got)
    code, got = E.handle_create({"path": "C:/x.md", "text": "x"})
    check("a drive path is still refused", code == 400, (code, got))


TESTS = (
    t_a_title_ending_in_note_is_found,
    t_two_notes_differing_by_that_word_are_asked_about,
    t_the_card_shows_the_words_and_the_job_is_followed,
    t_a_refused_card_reads_as_not_filed,
    t_only_a_full_job_id_is_followed,
    t_long_and_hidden_card_words,
    t_where_is_my_note,
    t_a_pasted_command_is_explained_never_run,
    t_a_colon_in_a_new_note_title_becomes_a_dash,
)


def main():
    for test in TESTS:
        print("--", test.__name__, "-" * max(0, 60 - len(test.__name__)))
        try:
            test()
        except Exception:                                   # noqa: BLE001
            traceback.print_exc()
            FAILED.append(test.__name__ + " (exception)")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    shutil.rmtree(_TMP, ignore_errors=True)
    for name in FAILED:
        print("  -", name)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
