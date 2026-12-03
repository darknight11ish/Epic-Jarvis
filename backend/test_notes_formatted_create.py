"""test_notes_formatted_create.py - smart note creation: the date in the title and a styled body.

    python -B backend/test_notes_formatted_create.py

The owner's sentence of 2026-12-03 ("make a grocery list note with today's date
in the title and on the list make it bullet pointed with the items of milk,
chicken, dog food") reached the language model, because no grammar read it.
This suite pins the grammar that reads it now - no model, no network, a
temporary vault, a fake gate:

1. The owner's sentence makes `2026-12-03 Grocery list.md` (the date FIRST) with
   "- milk", "- chicken", "- dog food".
2. Numbered lists, checklists, block quotes, quotation marks, dated logs, the
   date and time written into the body, a heading, a blank line and an extra
   part, "pin it".
3. The older sentences are read exactly as before ("make a quick note ...",
   "a note called Salt and Pepper", the owner's Workout Log sentence).
4. The permission model is unchanged: a NEW note is card-free, the file is never
   overwritten, and "undo the last note change" removes it.
5. The records agree: byte-identical twin, documented in NOTES-HOW-TO.md.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import sys
import tempfile
import time
import types
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
# The live backend's copy of jarvis_quick.py is OLDER than this branch's until
# the deploy pass, and `_where.require_shipped` would refuse to run for that
# reason alone. This suite is about the repository's own code, so the ambient
# install is ignored exactly as test_notes_write.py ignores it.
os.environ.pop("JARVIS_BACKEND", None)
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_notes_edit.py", "jarvis_quick.py")

_TMP = Path(tempfile.gettempdir()) / ("jarvis-notes-fmt-" + secrets.token_hex(6))
_TMP.mkdir(parents=True, exist_ok=True)
VAULT = _TMP / "vault"
(VAULT / ".obsidian").mkdir(parents=True, exist_ok=True)
CONF = _TMP / "config"
CONF.mkdir(exist_ok=True)
os.environ["OPENJARVIS_HOME"] = str(_TMP / "home")
os.environ["OPENJARVIS_CONFIG_DIR"] = str(CONF)
os.environ["JARVIS_RECEIPTS_DB"] = str(_TMP / "receipts.db")
os.environ["JARVIS_OBSIDIAN_VAULT"] = str(VAULT)
# Hermetic: a mutating fast-path answer writes the change journal, and that
# journal's memory module may reach for its embedding model. Offline is what
# keeps this suite at "no network", the same rule every suite here follows;
# the journal's own failure is swallowed by jarvis_quick, as it is on a PC
# with no model downloaded.
os.environ.setdefault("HF_HUB_OFFLINE", "1")

FW = types.ModuleType("jarvis_framework")
FW.CONFIG_DIR = CONF
FW.LOG_DIR = _TMP / "log"
FW_STATE = {"notes": {"obsidian": {"vault_directory": str(VAULT)}}}
FW.load_framework = lambda: json.loads(json.dumps(FW_STATE))
FW.action_tier = lambda action: "ask" if action == "edit_vault_note" else "auto"
AUDIT = []
FW.audit_log = lambda event, detail: AUDIT.append((event, detail))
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

import jarvis_notes_edit as E  # noqa: E402
import jarvis_quick as Q  # noqa: E402

try:
    import jarvis_receipts as RC
except Exception:                                           # noqa: BLE001
    RC = None

#: A fixed clock: 2026-11-09, 10:30 local time. Every date assertion below is
#: read from THIS instant, so "today"/"yesterday"/"tomorrow" are fixed facts
#: and not whatever day the suite happens to run on.
NOW = time.mktime(time.strptime("2026-12-03 10:30:00", "%Y-%m-%d %H:%M:%S"))
TODAY = "2026-12-03"
YESTERDAY = "2026-12-02"
TOMORROW = "2026-12-04"

FAILED, PASSED, SKIPPED = [], [], []


def skip(name: str, why: str) -> None:
    SKIPPED.append(name)
    print(f"skip  {name}: {why}")


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if not cond else ""))


def reset_vault() -> None:
    for child in list(VAULT.iterdir()):
        if child.name == ".obsidian":
            continue
        if child.is_dir():
            shutil.rmtree(child, ignore_errors=True)
        else:
            child.unlink(missing_ok=True)
    E._reset_for_tests()


def write_note(rel: str, text: str) -> Path:
    p = VAULT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def read(rel: str) -> str:
    return (VAULT / rel).read_text(encoding="utf-8")


def ask(text: str):
    return Q.answer(text, sched=Stub(), now=NOW, peer="127.0.0.1", local=True)


class Verdict:
    def __init__(self, allowed, tier="ask", outcome="approved", reason=""):
        self.allowed = allowed
        self.tier = tier
        self.outcome = outcome
        self.reason = reason


class Gate:
    """A fake approval card: records every call, answers without a person."""

    def __init__(self, allowed=True, outcome="approved"):
        self.allowed = allowed
        self.outcome = outcome
        self.calls = []

    def __call__(self, action, detail, prompt):
        self.calls.append((action, dict(detail or {}), prompt))
        return Verdict(self.allowed, "ask", self.outcome)


def set_gate(gate) -> None:
    E._gate_check = gate                 # the module's own fail-closed wrapper


class Stub:
    def mark_command(self, text):
        pass

    def forget_set(self, conversation):
        pass

    def note_set(self, *a, **k):
        pass

    def last_set(self, *a, **k):
        return None

    def add_at(self, kind, at, text, source="quick", steps=None):
        return {"id": "stub-" + kind, "text": text, "due": at, "kind": kind}

    def add_todo(self, text, *a, **k):
        return {"id": "stub-todo", "text": text}

    def add_note(self, text, *a, **k):
        return {"id": "stub-note", "text": text}



def made(sentence, name):
    reset_vault()
    gate = Gate()
    set_gate(gate)
    got = ask(sentence)
    ok = got is not None and got.intent == "note_created"
    check("fast path creates it: " + sentence[:48], ok, got.intent if got else "model")
    files = sorted(p.name for p in VAULT.glob("*.md"))
    check("  -> one note, named " + name, files == [name], files)
    check("  -> no card asked", gate.calls == [], gate.calls)
    return read(name) if (VAULT / name).is_file() else None


def t_the_owner_sentence():
    text = made("make a grocery list note with today's date in the title and on the list "
                "make it bullet pointed with the items of milk, chicken, dog food",
                TODAY + " Grocery list.md")
    check("owner: bulleted body", text == "- milk\n- chicken\n- dog food\n", repr(text))


def t_styles():
    cases = [
        ("make a note called Dinner ideas as a numbered list with pasta, tacos and soup",
         "Dinner ideas.md", "1. pasta\n2. tacos\n3. soup\n"),
        ("create a packing list note as a checklist with socks, shoes, charger",
         "Packing list.md", "- [ ] socks\n- [ ] shoes\n- [ ] charger\n"),
        ("make a todo list note with buy stamps, call mom",
         "Todo list.md", "- [ ] buy stamps\n- [ ] call mom\n"),
        ("make a note called Wisdom as a quote with be kind",
         "Wisdom.md", "> be kind\n"),
        ("make a note called Quotes with be kind in quotes",
         "Quotes.md", "\"be kind\"\n"),
        ("make a mood log note as a date and time log with felt great",
         "Mood log.md", "- " + TODAY + " 10:30 AM: felt great\n"),
        ("make a grocery list note with milk, eggs and bread",
         "Grocery list.md", "- milk\n- eggs\n- bread\n"),
    ]
    for sentence, name, want in cases:
        text = made(sentence, name)
        check("  -> body is " + repr(want), text == want, repr(text))


def t_date_and_time():
    text = made("make a todo list note with the date and time at the top of the note and "
                "buy stamps, call mom", "Todo list.md")
    check("stamp: Date and Time lines, then the checklist",
          text == "Date: " + TODAY + "\nTime: 10:30 AM\n\n- [ ] buy stamps\n- [ ] call mom\n",
          repr(text))
    made("make a packing list note with tomorrow's date at the end of the title as a checklist "
         "with socks", "Packing list " + TOMORROW + ".md")
    text = made("make a note called Trip with the title as a heading and a bullet list of maps, tickets",
                "Trip.md")
    check("heading: # Trip then bullets", text == "# Trip\n\n- maps\n- tickets\n", repr(text))


def t_blank_line_and_extra_part():
    text = made("make a grocery list note with milk, eggs and put a blank line underneath this "
                "and then add this extra part that says remember the coupons",
                "Grocery list.md")
    check("blank line: list, one empty line, then the extra words",
          text == "- milk\n- eggs\n\nremember the coupons\n", repr(text))


def t_pin_still_works():
    reset_vault()
    set_gate(Gate())
    got = ask("make a grocery list note with milk, eggs, pin it")
    check("pin: created", got is not None and got.intent == "note_created")
    text = read("Grocery list.md") if (VAULT / "Grocery list.md").is_file() else ""
    check("pin: front matter plus bullets", text == "---\npinned: true\n---\n- milk\n- eggs\n", repr(text))


def t_older_sentences_are_unchanged():
    for s in ("make a quick note to call mom", "make a note called Salt and Pepper"):
        got = Q._note_formatted_create(s, NOW)
        check("older sentence not taken: " + s, got is None, got)
    reset_vault()
    set_gate(Gate())
    ask("create a new note called Workout Log, pin it, and add using todays date that i used the punching bag")
    check("older: the Workout Log sentence still writes its note",
          (VAULT / "Workout Log.md").is_file(), sorted(p.name for p in VAULT.glob("*.md")))


def t_audit_sentences_are_read_as_before():
    """The 2026-12-03 audit: sentences the smart reader wrongly took over."""
    for s in ("make a note about the date in the title",
              "make a note with the date in the title, saying hello",
              "make a note numbered with a, b",
              "make a note as a numbered list of a, b",
              "make a note in quotes",
              "make a note with bullet points a, b",
              "make a note and put a blank line below it and add x",
              "make a funny note", "write a thank you note", "make a sticky note",
              "write a suicide note", "create a project note",
              "make a grocery list note about dinner",
              "make a task list note that reminds me to call bob",
              "make a shopping list note and remind me at 5pm",
              "make a shopping list note for tomorrow"):
        got = Q._note_formatted_create(s, NOW)
        check("audit: not taken: " + s, got is None, got)
    # "and" inside a name stays inside the name
    for s, name, body in (
            ("make a note called Salt and Pepper as a checklist with x", "Salt and Pepper.md", "- [ ] x\n"),
            ("make a note called Rock and roll as a numbered list with a, b", "Rock and roll.md", "1. a\n2. b\n"),
            ("make a note called Pros and cons with the date in the title", TODAY + " Pros and cons.md", "")):
        text = made(s, name)
        check("audit: body of " + name, text == body, repr(text))
    # capital letters in items and in the extra part are kept
    text = made("make a grocery list note with Milk, Eggs, Dog Food", "Grocery list.md")
    check("audit: item capitals kept", text == "- Milk\n- Eggs\n- Dog Food\n", repr(text))
    text = made("make a numbered list note with a, b", "Numbered list.md")
    check("audit: numbered list title gives numbers", text == "1. a\n2. b\n", repr(text))
    got = Q._note_formatted_create("make a grocery list note", NOW)
    check("audit: a bare list note is still made empty", got is not None and got.f["name"] == "Grocery list")


def t_bare_undo_asks_a_card_before_removing_a_new_note():
    """Owner's choice 2026-12-03: bare "undo" asks first; the explicit sentence does not."""
    reset_vault()
    gate = Gate(allowed=False, outcome="denied")
    set_gate(gate)
    ask("make a grocery list note with milk")
    check("bare undo setup: the note exists", (VAULT / "Grocery list.md").is_file())
    gate.calls.clear()
    ask("undo")
    check("bare undo: asked a card", [c[0] for c in gate.calls] == ["undo_action"], gate.calls)
    check("bare undo: a denied card leaves the note", (VAULT / "Grocery list.md").is_file())
    gate.allowed, gate.outcome = True, "approved"
    ask("undo")
    check("bare undo: an approved card removes the note", not (VAULT / "Grocery list.md").exists())
    reset_vault()
    gate = Gate()
    set_gate(gate)
    ask("make a grocery list note with milk")
    ask("undo the last note change")
    check("explicit undo: no card, note removed", gate.calls == [] and not (VAULT / "Grocery list.md").exists(), gate.calls)


def t_collision():
    reset_vault()
    set_gate(Gate())
    ask("make a grocery list note with milk")
    first = read("Grocery list.md")
    ask("make a grocery list note with eggs")
    check("collision: the existing note is never overwritten", read("Grocery list.md") == first)


def t_blank_line_on_an_existing_note():
    reset_vault()
    gate = Gate()
    set_gate(gate)
    write_note("Ideas.md", "# Ideas\n\nfirst idea\n")
    for sentence in ("in my ideas note put a blank line underneath this and then add this extra part that says second idea",
                     "put a blank line underneath this in my ideas note and add that says second idea"):
        write_note("Ideas.md", "# Ideas\n\nfirst idea\n")
        gate.calls.clear()
        got = ask(sentence)
        check("existing note: answered by the fast path: " + sentence[:40],
              got is not None and got.intent in ("note_changed", "note_appended"), got.intent if got else "model")
        check("  -> ONE edit card", len(gate.calls) == 1, gate.calls)
        text = read("Ideas.md")
        check("  -> a blank line, then the extra words",
              text == "# Ideas\n\nfirst idea\n\nsecond idea\n", repr(text))


def _same_text(a, b):
    try:
        return Path(a).read_bytes() == Path(b).read_bytes()
    except OSError:
        return False


def t_twins_and_docs_agree():
    check("records: jarvis_quick.py twin is byte-identical",
          _same_text(HERE / "jarvis_quick.py", REPO / "jarvis-backend" / "jarvis_quick.py"))
    docs = (REPO / "docs" / "NOTES-HOW-TO.md").read_text(encoding="utf-8")
    check("docs: NOTES-HOW-TO.md has the smart create section", "Notes with a date in the title" in docs)


TESTS = [t_the_owner_sentence, t_styles, t_date_and_time, t_blank_line_and_extra_part,
         t_pin_still_works, t_older_sentences_are_unchanged, t_audit_sentences_are_read_as_before, t_bare_undo_asks_a_card_before_removing_a_new_note, t_collision, t_blank_line_on_an_existing_note,
         t_twins_and_docs_agree]


def main():
    for test in TESTS:
        print("--", test.__name__)
        try:
            test()
        except Exception:                                   # noqa: BLE001
            FAILED.append(test.__name__ + " (exception)")
            import traceback
            traceback.print_exc()
    print()
    print("passed %d, failed %d, skipped %d" % (len(PASSED), len(FAILED), len(SKIPPED)))
    shutil.rmtree(_TMP, ignore_errors=True)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
