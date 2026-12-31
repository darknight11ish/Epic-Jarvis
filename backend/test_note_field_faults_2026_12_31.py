"""test_note_field_faults_2026_12_31.py - faults found field-testing notes.

    python -B backend/test_note_field_faults_2026_12_31.py

Made-up notes in a temporary vault, a fake gate, no network and no model.

1. "search my notes for X" read only the first 500 notes of a bigger vault.
2. "in my <name> note, change Friday to Monday" matched nothing, so the model
   said it would and nothing happened; and "I've changed ..." was not caught.
3. "open to-dos in my notes, which three first?" answered Notion-import help.
4. `add "- [ ] x" to my note` saved the quotes.
5. A "Rule: ..." line after an answer stopped the choice buttons.
6. The undo card named a hash, not what would change.
"""
from __future__ import annotations

import os
import secrets
import shutil
import sys
import tempfile
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_notes_edit.py", "jarvis_quick.py")

_TMP = Path(tempfile.gettempdir()) / ("jarvis-note-faults-" + secrets.token_hex(6))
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

PROMPTS: list = []


class _Approved:
    allowed = True
    outcome = "approved"
    tier = "ask"
    reason = ""


def _gate_check(action, detail, prompt, *a, **k):
    PROMPTS.append(str(prompt))
    return _Approved()


_GATE_MODULE = types.ModuleType("jarvis_gate")
_GATE_MODULE.check = _gate_check
_GATE_MODULE.taint_active = lambda: False
sys.modules["jarvis_gate"] = _GATE_MODULE

import jarvis_answer_buttons as AB  # noqa: E402
import jarvis_claims as C  # noqa: E402
import jarvis_notes_edit as E  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED: list = []


def check(name, cond, detail=""):
    print(("ok    " if cond else "FAIL  ") + name + ("" if cond else f": {detail}"))
    if not cond:
        FAILED.append(name)


def write(name, text):
    p = VAULT / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode("utf-8"))
    return p


def ask(said):
    got = Q.match(said)
    return got, (Q.run(got, None, time.time()) if got is not None else None)


def wait_for(cond, seconds=10.0):
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


def test_search_reads_every_note():
    old = write("oldest.md", "the spare key is under the zebra pot\n")
    os.utime(old, (1_000_000, 1_000_000))
    for i in range(1012):
        write(f"filler/n{i:04d}.md", f"made up note {i}\n")
    start = time.time()
    code, body = E.chat_search_notes("zebra pot")
    took = time.time() - start
    check("search: the oldest of 1,013 notes is found",
          code == 200 and body.get("titles") == ["oldest"], body)
    check("search: every note was read", body.get("scanned") == 1013
          and not body.get("capped"), body)
    check("search: it takes under 20 seconds", took < 20, f"{took:.1f}s")
    shutil.rmtree(VAULT / "filler")


def test_in_my_note_change():
    note = write("Trip.md", "# Plan\nLeave on Friday\n")
    for said in ("In my Trip note, change Friday to Monday.",
                 "in my Trip note change Friday to Monday",
                 "in my Trip note, can you change Friday to Monday?"):
        note.write_bytes(b"# Plan\nLeave on Friday\n")
        PROMPTS.clear()
        got, res = ask(said)
        check(f"edit: {said!r} is a note change", got is not None
              and got.name == "note_replace", got)
        if got is None or got.name != "note_replace":
            continue
        check(f"edit: {said!r} raises the card and then writes",
              wait_for(lambda: b"Monday" in note.read_bytes()) and PROMPTS,
              (res and res.reply, PROMPTS))
    for said in ("in my Trip note change the dentist line from Friday to Monday",
                 "change the dentist from Friday to Monday in my Trip note"):
        note.write_bytes(b"Call the dentist Friday\nPay rent Friday\n")
        got, res = ask(said)
        check(f"edit: {said!r} changes that line only",
              wait_for(lambda: note.read_bytes()
                       == b"Call the dentist Monday\nPay rent Friday\n"),
              (got, res and res.reply, note.read_bytes()))


def test_claims():
    for said in ("I've changed Friday to Monday in your Trip note.",
                 "I have replaced it in the note.",
                 "Your Trip note has been changed."):
        check(f"claims: {said!r} is a claim", C.claims_done(said), said)
    check("claims: a question is not one",
          not C.claims_done("Should I change it in your note?"))


def test_open_todos():
    write("Jobs.md", "- [ ] pay rent \U0001F4C5 2020-01-01\n- [ ] call mum\n"
                     "- [ ] buy bread\n- [ ] sweep \U0001F53D\n")
    said = ("what are the open to-dos in my notes, and which three should I "
            "do first?")
    got, res = ask(said)
    check("to-dos: the question is read as the notes' to-do list",
          got is not None and got.name == "notes_todo", got)
    if res is not None and got.name == "notes_todo":
        check("to-dos: it lists them", "pay rent" in res.reply
              and "call mum" in res.reply, res.reply)
        check("to-dos: it says which three first",
              "first three" in res.reply.lower() or "these three first" in res.reply.lower(),
              res.reply)
    for s in ("what are the open to-dos in my notes?",
              "show me all the tasks in my notes"):
        g = Q.match(s)
        check(f"to-dos: {s!r}", g is not None and g.name == "notes_todo", g)


def test_quoted_add():
    note = write("Shopping.md", "list\n")
    ask('add "- [ ] call the roofer" to my Shopping note')
    ok = wait_for(lambda: b"call the roofer" in note.read_bytes())
    text = note.read_bytes().decode()
    check("add: the quotes are not saved", ok and '"' not in text
          and "\n- [ ] call the roofer" in text, text)
    g = Q.match('add "yes" and "no" to my Shopping note')
    check("add: two quoted words keep their quotes",
          g is not None and g.f.get("text") == '"yes" and "no"', g and g.f)


def test_rule_line_and_buttons():
    answer = ("Which day?\n\n- Tuesday\n- Thursday\n\n"
              "Rule: Never invent features, shortcuts, or settings.")
    got = AB.buttons_for(answer, prefs=dict(AB.DEFAULTS))
    check("buttons: a Rule line after the list does not hide them",
          got is not None and got.get("options") == ["Tuesday", "Thursday"], got)
    got = AB.buttons_for("Should I add it?\n*Rule: never invent.*",
                         prefs=dict(AB.DEFAULTS))
    check("buttons: nor after a yes/no question",
          got is not None and got.get("kind") == "confirm", got)


def test_undo_card_says_what_changes():
    note = write("Garden.md", "water on Friday\n")
    ask("replace Friday with Monday in my Garden note")
    wait_for(lambda: b"Monday" in note.read_bytes())
    PROMPTS.clear()
    ask("undo the last note change")
    wait_for(lambda: b"Friday" in note.read_bytes())
    card = next((p for p in PROMPTS if "Put back" in p), "")
    check("undo: the card shows what will change",
          "water on Monday" in card and "water on Friday" in card, card)
    check("undo: no hash on the card",
          not __import__("re").search(r"\b[0-9a-f]{12}\b", card), card)


def main() -> int:
    try:
        for t in (test_search_reads_every_note, test_in_my_note_change,
                  test_claims, test_open_todos, test_quoted_add,
                  test_rule_line_and_buttons, test_undo_card_says_what_changes):
            try:
                t()
            except Exception as exc:                        # noqa: BLE001
                check(t.__name__, False, repr(exc))
    finally:
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
