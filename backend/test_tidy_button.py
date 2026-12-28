"""The "Tidy up" button and tidied dictation (jarvis_polish.py, 2026-12-27).

    python3 test_tidy_button.py

No network and no model: the model is a stand-in. What it proves:
  1. Tidy up keeps only spelling, grammar, punctuation and capital changes: a
     new fact, name, number or "not" from the model never reaches the text.
  2. Line breaks stay exactly the writer's.
  3. No model answer changes nothing and says so.
  4. "Make it shorter" works for an ordinary box and never for a story.
"""
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import jarvis_polish as P  # noqa: E402

FAILED = []


PASSED = []


def check(name, ok):
    print(("ok    " if ok else "FAIL  ") + name)
    (PASSED if ok else FAILED).append(name)


def fixed(original, model_says):
    parts, _no = P.grammar_only(original, model_says)
    return "".join(p.get("t", p.get("n", "")) for p in parts)


def t_real_fixes_are_kept():
    for before, after in (
            ("i recieved it yesterday , and went to there house",
             "I received it yesterday, and went to their house."),
            ("She dont like it alot", "She doesn't like it a lot."),
            ("we could of gone to the the shop", "We could have gone to the shop."),
            ("the dog runned home", "The dog ran home."),
            ("grandpa bilt the barn", "Grandpa built the barn.")):
        check(f"kept: {after}", fixed(before, after) == after)


def t_new_facts_are_refused():
    for why, before, model in (
            ("a changed name", "Aunt May came.", "Aunt Mary came."),
            ("a changed number", "It was 1952.", "It was 1953."),
            ("an added word", "He was happy", "He was very happy"),
            ("an added detail", "He built the barn", "He built the red barn"),
            ("an added not", "I can go", "I can't go"),
            ("an opposite", "She was happy", "She was unhappy"),
            ("another word", "We ate soup", "We ate stew"),
            ("a dropped word", "We never went back", "We went back")):
        check(f"refused: {why}", fixed(before, model) == before)


def t_line_breaks_and_model():
    P.configure(call=lambda system, user: {"text": user[:1].upper() + user[1:] + "."})
    got = P.tidy("one thing\n\ntwo things\n")
    check("line breaks are the writer's", got["text"] == "One thing.\n\nTwo things.\n")
    check("changes are listed", got["ok"] and got["changed"] >= 2)
    P.configure(call=lambda s, u: (_ for _ in ()).throw(OSError("no model")))
    got = P.tidy("one thing")
    check("no model: nothing changed, said so", got == {"ok": False, "error": P.MODEL_AWAY})
    check("nothing written", P.tidy("  ")["error"] == P.NOTHING_WRITTEN)
    check("too long", P.tidy("a" * (P.TIDY_MAX + 1))["error"] == P.TOO_LONG)
    P.configure()


def t_shorter_never_on_a_story():
    P.configure(call=lambda s, u: {"text": "Short."})
    code, out = P.handle_post({"text": "A long sentence about the barn.", "how": "shorter"})
    check("an ordinary box is shortened", code == 200 and out["text"] == "Short.")
    code, out = P.handle_post({"text": "A long sentence about the barn.", "how": "shorter",
                               "where": "story"})
    check("a story is never rewritten", out == {"ok": False, "error": P.NO_REWRITE_HERE})
    check("a bad body is refused", P.handle_post(None)[0] == 400)
    P.configure()


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(name)
            try:
                fn()
            except Exception:
                traceback.print_exc()
                FAILED.append(name)
    print(f"{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)
