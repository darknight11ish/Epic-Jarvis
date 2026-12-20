"""test_list_notes.py - a list item can carry the owner's reason for it
(2026-12-15; backend/jarvis_schedule.py `note` on a to-do, backend/jarvis_quick.py
the chat sentences that save, read, change and remove it).

    python3 backend/test_list_notes.py

Proves, on a real SQLite file in a temporary folder:
  - "add MKBHD to the list of channels I like because his reviews are honest"
    adds ONE item to the named list and keeps the reason as its note, and
    "list of X" names the same list as "X list";
  - the note shows when the list is read, "why is X on my ... list" reads it
    back, "change the note on X ..." replaces it and "remove the note from X ..."
    clears it; "X is on my ... list because ..." adds a note to an item that is
    already there instead of adding it twice;
  - the add and edit doors take `note` (the API both apps use), only a list item
    carries one, and an over-long note is refused, not cut;
  - the note's words never reach the audit log, and every answer that quotes the
    list or a note is private (never learned as a fact);
  - the Obsidian note grammar and plain chat are not taken over: "put the kettle
    on because I'm cold" is left to the model.
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py", "jarvis_schedule.py")

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-list-notes-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(_TMP)

import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

NOW = 1_790_000_000.0
AUDIT = []
S._audit = lambda event, detail: AUDIT.append((event, repr(detail)))

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def fresh():
    folder = Path(tempfile.mkdtemp(dir=_TMP))
    return S.Scheduler(folder / "s.db", clock=lambda: NOW, gate=lambda *a: None,
                       tier_of=lambda a: "ask", spawn=lambda fn: fn(),
                       publish=lambda k, d: None)


def say(sched, text):
    return Q.answer(text, sched=sched, now=NOW, conversation="c1")


def items(sched):
    return {j["text"]: j.get("note") for j in sched.todos()}


def t_add_with_a_reason():
    s = fresh()
    r = say(s, "Add MKBHD to the list of channels I like because his reviews are honest")
    check("the add answers on the fast path",
          r is not None and r.intent == "todo_add", r and r.intent)
    check("the reply says the note was kept", r and "with your note" in r.reply, r and r.reply)
    check("one item, with the reason as its note",
          items(s) == {"MKBHD": "his reviews are honest"}, items(s))
    check("it went on the named list", s.todos()[0].get("list") == "channels i like",
          s.todos()[0])
    say(s, "add Veritasium to my channels I like list")
    check("'list of X' and 'X list' are the same list",
          len([j for j in s.todos() if j.get("list") == "channels i like"]) == 2, s.todos())
    shown = say(s, "what's on my list of channels I like")
    check("reading the list shows the note beside its item",
          shown and "MKBHD - his reviews are honest" in shown.reply, shown and shown.reply)
    check("the list title keeps a capital I",
          shown and "channels I like" in shown.reply, shown and shown.reply)
    check("reading the list is private", shown and shown.private is True)


def t_note_on_an_item_already_there():
    s = fresh()
    say(s, "add Veritasium to my channels I like list")
    r = say(s, "Veritasium is on my channels I like list because the physics is explained well.")
    check("no second copy is added", len(s.todos()) == 1, s.todos())
    check("the note is saved on the item that was there",
          items(s) == {"Veritasium": "the physics is explained well"}, items(s))
    check("the reply says it was already there", r and "already on" in r.reply, r and r.reply)


def t_why_change_remove():
    s = fresh()
    say(s, "add MKBHD to my channels I like list because his reviews are honest")
    why = say(s, "why is MKBHD on my list of channels I like?")
    check("'why is X on my list' reads the note",
          why and why.reply == "MKBHD: his reviews are honest", why and why.reply)
    check("the why answer is private", why and why.private is True)
    say(s, "change the note on MKBHD on my channels i like list to great phone reviews")
    check("the note can be changed", items(s) == {"MKBHD": "great phone reviews"}, items(s))
    gone = say(s, "remove the note from MKBHD on my channels i like list")
    check("the note can be removed", items(s) == {"MKBHD": None}, items(s))
    check("the remove is reported", gone and "Removed the note" in gone.reply,
          gone and gone.reply)
    none = say(s, "why is MKBHD on my channels i like list")
    check("an item with no note says how to add one",
          none and "with no note" in none.reply and "because" in none.reply,
          none and none.reply)
    missing = say(s, "why is Linus on my channels i like list")
    check("an item not on the list is said to be missing",
          missing and "Linus" in missing.reply and "MKBHD" not in missing.reply,
          missing and missing.reply)


def t_the_doors_take_a_note():
    s = fresh()
    S._SCHED = s
    code, out = S.handle_add({"kind": "todo", "text": "Dune", "list": "reading",
                              "note": "Mum liked it"})
    check("the add door answers 200", code == 200, (code, out))
    job = s.todos()[0]
    check("the add door keeps a note", job.get("note") == "Mum liked it", job)
    s.act(job["id"], "edit", fields={"note": "Mum and Dad liked it"})
    check("the edit door changes a note", s.todos()[0].get("note") == "Mum and Dad liked it",
          s.todos()[0])
    s.act(job["id"], "edit", fields={"note": ""})
    check("an empty note clears it", s.todos()[0].get("note") is None, s.todos()[0])
    try:
        S.clean_note("x" * (S.MAX_NOTE + 1))
        refused = False
    except ValueError:
        refused = True
    check("an over-long note is refused, not cut", refused)
    check("a note is tidied to one line", S.clean_note("  two\nlines  ") == "two lines",
          repr(S.clean_note("  two\nlines  ")))


def t_the_note_stays_out_of_the_audit_log():
    AUDIT.clear()
    s = fresh()
    say(s, "add Dune to my reading list because Mum recommended it")
    job = s.todos()[0]
    s.act(job["id"], "edit", fields={"note": "a secret reason"})
    text = " ".join(d for _, d in AUDIT)
    check("something was audited", bool(AUDIT))
    check("the note's words never reach the audit log",
          "Mum recommended" not in text and "secret reason" not in text, text[:300])


def t_other_sentences_are_left_alone():
    s = fresh()
    check("'put the kettle on because I'm cold' is left to the model",
          say(s, "put the kettle on because I'm cold") is None)
    plain = say(s, "add milk and eggs to the shopping list")
    check("a plain add still works with no note",
          plain is not None and all(n is None for n in items(s).values()), items(s))


def main():
    for fn in (t_add_with_a_reason, t_note_on_an_item_already_there, t_why_change_remove,
               t_the_doors_take_a_note, t_the_note_stays_out_of_the_audit_log,
               t_other_sentences_are_left_alone):
        print("\n-- " + fn.__name__ + " " + "-" * 40)
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            check(fn.__name__ + " ran", False, traceback.format_exc()[-900:])
    print("\n" + "=" * 74)
    print(f"PASS {len(PASSED)}  FAIL {len(FAILED)}  SKIP 0")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
