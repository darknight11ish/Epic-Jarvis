"""test_note_compose.py - words the AI has to WRITE are never saved literally.

    python -B backend/test_note_compose.py

The owner's ruling "1A 2A" (2026-11-30): the AI may help write notes. Until now
"write a note summarizing our conversation" saved the words "summarizing our
conversation" as the note. Proven here, with made-up sentences and no model:

1. summaries, bullet or numbered lists, "with a checklist" and "turn this into
   a note" are the model's when the note tool is on;
2. with it off, one answer names the switch to turn on, and nothing is saved;
3. the owner's own dictation ("note: ...", "write a note saying ...",
   "write me a note about milk and eggs") is still saved as said;
4. a private chat still refuses to save anything.
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py", "jarvis_agent.py")
os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="notecompose_")

import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []
TOOLS = {"now": set()}
Q._enabled_tools_turn = lambda: set(TOOLS["now"])


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def said(text, private=False):
    body = {"messages": [{"role": "user", "content": text, "provenance": "typed"}]}
    if private:
        body["private"] = True
    return Q.answer_turn(body)


COMPOSE = {
    "write a note summarizing our conversation": "new",
    "make a note summarizing what we talked about": "new",
    "can you make a note summarizing our chat?": "new",
    "summarize this conversation into a note": "new",
    "create a note called Packing with a checklist for a camping trip": "new",
    "make a note with a packing checklist": "new",
    "create a note called Trip as a bullet list: tent, stove": "new",
    "turn this into a note": "new",
    "save that as a note": "new",
    "add a summary of this chat to my Garden Practice Note": "existing",
    "add these as a bullet list to my Garden Practice Note: tent, stove": "existing",
    "add a summary of today's conversation to my daily note": "daily",
    "put a recap of our discussion in a Joplin note": "joplin",
}

OWN_WORDS = (
    "write a note for me about the gym trip",
    "write me a note about milk and eggs",
    "write a note saying we talked about the chat",
    "add to my Garden Practice Note: bring a summary of our chat",
    "create a note called Packing Checklist",
    "note: summarize this conversation",
    "turn alpha into a checklist item in my chat",
    "organize my notes",
    "add milk to my shopping list",
    "remind me to make a note summarizing our chat",
    "summarize my Garden Practice Note",
)


def t_compose_sentences_are_recognised():
    for text, where in COMPOSE.items():
        got = Q.match(text)
        check(f"{text!r} asks the AI to write ({where})",
              got is not None and got.name == "note_compose" and got.f.get("where") == where,
              f"{got and (got.name, got.f)}")


def t_the_owners_own_words_are_left_alone():
    for text in OWN_WORDS:
        got = Q.match(text)
        check(f"{text!r} is not a compose request",
              got is None or got.name != "note_compose", f"{got and got.name}")


def t_with_the_tool_on_the_model_answers():
    TOOLS["now"] = {"vault_read", "vault_write"}
    for text in ("write a note summarizing our conversation",
                 "add a summary of this chat to my Garden Practice Note"):
        res = said(text)
        check(f"{text!r} goes to the model", res is None, f"{res and res.reply}")
    TOOLS["now"] = {"append_obsidian_daily"}
    res = said("add a summary of today's conversation to my daily note")
    check("the daily-note tool is enough for the daily note", res is None,
          f"{res and res.reply}")


def t_with_the_tool_off_it_says_how_to_switch_it_on():
    TOOLS["now"] = {"notes_search"}
    res = said("write a note summarizing our conversation")
    check("answered here", res is not None and res.intent == "note_compose_off",
          f"{res and (res.intent, res.reply)}")
    reply = res.reply if res else ""
    check("names the write switch", "Changing one note in your vault" in reply, reply)
    check("does not ask for the read switch for a new note",
          "Reading your Obsidian vault" not in reply, reply)
    check("says nothing was saved and how to save own words",
          "nothing was saved" in reply and 'say "note:"' in reply, reply)
    res = said("add a summary of this chat to my Garden Practice Note")
    reply = res.reply if res else ""
    check("adding to a note names both switches",
          "Changing one note in your vault" in reply
          and "Reading your Obsidian vault" in reply, reply)
    TOOLS["now"] = {"vault_write"}
    res = said("add a summary of this chat to my Garden Practice Note")
    reply = res.reply if res else ""
    check("only the missing switch is named",
          "Reading your Obsidian vault" in reply
          and "Changing one note in your vault" not in reply, reply)


def t_a_private_chat_saves_nothing():
    TOOLS["now"] = {"vault_read", "vault_write"}
    res = said("write a note summarizing our conversation", private=True)
    check("a private chat refuses", res is not None and res.private,
          f"{res and (res.intent, res.reply)}")


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            try:
                fn()
            except Exception as exc:  # noqa: BLE001
                FAILED.append(name)
                print(f"FAIL  {name}: {type(exc).__name__}: {exc}")
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        sys.exit(1)


if __name__ == "__main__":
    main()
