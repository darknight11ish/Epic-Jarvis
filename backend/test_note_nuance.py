"""test_note_nuance.py - when a note command is unclear, Atlas asks; it never guesses.

    python -B backend/test_note_nuance.py

Written 2026-12-10 after the owner asked how well Atlas handles nuance and
clarifying questions. Every sentence is driven through the REAL fast path
(`jarvis_quick.answer`) against a throwaway vault (the harness of
`test_note_grammar_corpus.py`) and asserts the OUTCOME:

  * ASK  - nothing was written, and the reply is a question with tappable choices
           (`note_which`), whose answer re-runs the same request with the chosen
           note - so a delete still raises its approval card.
  * ACT  - the right note changed, and only that one.
  * TIDY - "consolidate my notes" shows a plan first and writes NOTHING until a
           choice is made; the choice raises cards, it never skips them.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_note_grammar_corpus as T  # noqa: E402

Q = T.Q
CONV = "nuance-1"


def seed():
    T.seed()
    T.put("Trip 2025.md", "# Trip 2025\n\nParis\n")
    T.put("Work/Meeting notes.md", "# Meeting notes\n\n## Agenda\n\n- budget\n")
    T.put("Home/Meeting notes.md", "# Meeting notes\n\nlandlord\n")
    T.put("Recipes.md", "# Recipes\n\n## Pasta\n\nboil\n\n## Soup\n\nsimmer\n")


def ask(text, conv=CONV):
    return Q.answer(text, sched=T.Stub(), now=T.NOW, peer="127.0.0.1", local=True,
                    conversation=conv)


def run(text, conv=CONV):
    seed()
    before = T.snapshot()
    res = ask(text, conv)
    after = T.snapshot()
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    return res, changed


def labels(res):
    return [c["label"] for c in (getattr(res, "choices", None) or [])]


def asks(text, *wanted):
    res, changed = run(text)
    got = labels(res)
    ok = T.intent_of(res) == "note_which" and not changed and all(w in got for w in wanted)
    T.check(f"ASK {text!r} -> {got}", ok, f"{T.intent_of(res)} {T.said(res)[:160]} changed={changed}")
    return res


def acts(text, note):
    res, changed = run(text)
    T.check(f"ACT {text!r} -> {note}", any(note in c for c in changed) and not any(
        note not in c and not c.startswith(".trash") for c in changed),
        f"{T.intent_of(res)} {T.said(res)[:160]} changed={changed}")
    return res


def main() -> int:
    # --- a name that is a typo, a prefix or a placeholder: ask, do not refuse --
    asks("add milk to my shoping note", "Shopping.md")
    asks("add milk to my trip note", "Trip 2025.md", "Trip 2026.md")
    asks("add a task to my note")
    asks("move my note to Archive")
    asks("open my note")
    asks("add milk to my meeting notes", "Home/Meeting notes.md", "Work/Meeting notes.md")
    asks("delete the meeting notes", "Home/Meeting notes.md", "Work/Meeting notes.md")
    asks("delete the trip note", "Trip 2025.md", "Trip 2026.md")
    asks("what's in my trip note", "Trip 2025.md", "Trip 2026.md")

    # --- choosing re-runs the same request; a delete still raises its card ----
    seed()
    T.GATE["calls"].clear()
    ask("add milk to my shoping note")
    res = ask("1")
    T.check("choosing 1 appends to Shopping.md", T.intent_of(res) == "note_appended"
            and "milk" in T.read("Shopping.md"), f"{T.intent_of(res)} {T.said(res)[:120]}")
    seed()
    ask("delete the trip note")
    res = ask("2")
    T.check("choosing a note to delete raises the delete card (never deletes on the tap alone)",
            "delete_vault_notes" in T.GATE["calls"], f"{T.GATE['calls']} {T.intent_of(res)}")
    seed()
    ask("add milk to my trip note")
    res = ask("cancel")
    T.check("cancel writes nothing", T.snapshot() == T.snapshot() and "milk" not in T.read("Trip 2026.md")
            and "milk" not in T.read("Trip 2025.md"), T.said(res))

    # --- words removed from a note, not a note deleted -----------------------
    res, changed = run("remove milk from my shopping note")
    T.check("'remove milk from my shopping note' edits Shopping, deletes nothing",
            changed == ["Shopping.md"] and "milk" not in T.read("Shopping.md")
            and T.here("Shopping.md"), f"{changed} {T.said(res)}")
    res, changed = run("remove the last line of my shopping note")
    T.check("'remove the last line' asks for the words, writes nothing",
            T.intent_of(res) == "note_remove_ask" and not changed, T.said(res))

    # --- the ordinary sentences still just work -------------------------------
    acts("add eggs to my shopping note", "Shopping.md")
    acts("change milk to oat milk in my shopping note", "Shopping.md")

    # --- reading notes back -------------------------------------------------
    def reads(text, *needles, intent="note_read"):
        res, changed = run(text)
        said = T.said(res)
        T.check(f"READ {text!r}", T.intent_of(res) == intent and not changed
                and all(n in said for n in needles), f"{T.intent_of(res)} {said[:200]} {changed}")
    reads("read my shopping note", "milk")
    reads("read my shopping note aloud", "milk")
    reads("what's under the Pasta heading in Recipes", "boil")
    reads("read me the Soup section of my Recipes note", "simmer")
    reads("show the last 2 lines of my Recipes note", "boil", "simmer")
    reads("read the last line of my shopping note", "#work")
    reads("read my latest note", "most recent note")
    reads("show my recent notes", "notes")
    reads("read all my notes", "won't read every note")
    Q._NOTE_RECENT.clear()
    reads("read that note back to me", "Which note")
    seed()
    ask("add eggs to my shopping note")
    res = ask("read that note back to me")
    T.check("'that note' after a change reads that note", "eggs" in T.said(res), T.said(res)[:160])

    # --- tidying a pile of notes: plan first, cards after the choice ----------
    seed()
    T.put("Shopping copy.md", "# Shopping\n\nmilk\n\n#work\n")
    T.put("Plan A.md", "# Plan\n\n" + " ".join(f"word{i}" for i in range(40)) + "\n")
    T.put("Plan B.md", "# Plan\n\n" + " ".join(f"word{i}" for i in range(40)) + " extra\n")
    before = T.snapshot()
    T.GATE["calls"].clear()
    res = ask("consolidate my notes")
    T.check("consolidate shows a plan and asks, writing nothing",
            T.intent_of(res) == "note_consolidate" and T.snapshot() == before
            and "Nothing has been changed yet" in T.said(res)
            and "Shopping" in T.said(res) and not T.GATE["calls"],
            f"{T.intent_of(res)} {T.said(res)[:300]}")
    got = labels(res)
    T.check("consolidate offers do-all / exact copies / near copies",
            "Do all of it" in got and "Trash the exact copies" in got, str(got))
    res = ask("1")
    # The stand-in gate approves instantly; the real one waits for a person. What
    # matters is that BOTH the trash and the merge went through the gate.
    T.check("choosing 'do all' goes through the gate for the trash AND the merge",
            T.GATE["calls"].count("delete_vault_notes") >= 2,
            f"{T.GATE['calls']} {T.said(res)[:300]}")
    for text in ("merge my duplicate notes", "tidy up my notes", "combine all my notes",
                 "merge my notes", "get rid of duplicate notes"):
        seed()
        res = ask(text)
        T.check(f"{text!r} is the batch tidy or a clear question",
                T.intent_of(res) in ("note_consolidate", "note_merge_ask", "note_duplicates"),
                T.intent_of(res))
    seed()
    res = ask("merge the pull requests 12 and 13")
    T.check("a pull-request merge is not the note tidy", T.intent_of(res) != "note_consolidate",
            T.intent_of(res))

    print()
    print(f"{len(T.PASSED)} passed, {len(T.FAILED)} failed")
    for name in T.FAILED:
        print("  FAILED:", name)
    return 0 if not T.FAILED else 1


if __name__ == "__main__":
    sys.exit(main())
