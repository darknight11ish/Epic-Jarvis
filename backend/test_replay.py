"""test_replay.py - "repeat that" and "carry on" after a cut-off (2026-12-13,
Atlas Live up to Gemini Live: the owner's ask "complete with interruptions, and
more").

    python3 backend/test_replay.py   (run it through backend/run_suites.py)

What it proves, with no model and no network:

  * "REPEAT THAT" (and "say that again", "what did you say", "pardon", ...)
    answers with the LAST answer in the conversation the app sent, word for
    word, through the whole fast path (`jarvis_quick.answer_turn`), as intent
    `repeat_answer`. With no earlier answer it says so in one plain line.
  * "CARRY ON" (and "go on", "what were you saying", ...) answers with the REST
    of the last answer after the sentence the owner last heard - the
    `interrupted` field the apps already send after a cut-off - as intent
    `carry_on`. At the end of the answer it says that was the end.
  * WITHOUT a cut-off, "carry on" is NOT this path's: it goes to the model
    (None), so "continue" after an ordinary answer, and "carry on with the
    story", keep working as before.
  * The whole sentence must match: "repeat that number to my wife" and "what
    did you say about the weather" are not caught.
  * A PRIVATE chat is left to the model, like every other read on this path.
  * Both intents are reads (`READ_ONLY_INTENTS`), so "cancel that" can never
    take them as something to undo.
  * IT IS HERMETIC: its own config, home and log folders under a temp dir.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import traceback
import types
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-replay-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["OPENJARVIS_HOME"] = str(_TMP / "home")
os.environ["JARVIS_HOME"] = str(_TMP / "home")
os.environ["JARVIS_LOG_DIR"] = str(_TMP / "logs")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

PASSED: list = []
FAILED: list = []


def check(name, cond, detail=""):
    if cond:
        PASSED.append(name)
        print(f"ok    {name}")
    else:
        FAILED.append(name)
        print(f"FAIL  {name}" + (f"  [{detail}]" if detail else ""))


def _inside_tmp(value: str) -> bool:
    try:
        Path(value).resolve().relative_to(_TMP.resolve())
        return True
    except ValueError:
        return False


for _name in ("OPENJARVIS_CONFIG_DIR", "OPENJARVIS_HOME", "JARVIS_HOME", "JARVIS_LOG_DIR"):
    if not _inside_tmp(os.environ.get(_name, "")):
        raise SystemExit(f"refusing to run: {_name} is not inside this suite's own temp folder")

import jarvis_quick as Q                                    # noqa: E402

ANSWER = ("Sea otters hold hands while they sleep. They use rocks as tools, "
          "often keeping a favourite one. They have the densest fur of any animal.")


def _sched():
    return types.SimpleNamespace(
        mark_command=lambda *a, **k: None,
        note_set=lambda *a, **k: None,
        forget_set=lambda *a, **k: None,
    )


def _body(said, interrupted=None, answer=ANSWER, private=False):
    newest = {"role": "user", "content": said, "provenance": "voice", "live": True}
    if interrupted is not None:
        newest["interrupted"] = interrupted
    messages = [{"role": "user", "content": "tell me about sea otters", "provenance": "voice"}]
    if answer is not None:
        messages.append({"role": "assistant", "content": answer})
    messages.append(newest)
    body = {"messages": messages}
    if private:
        body["private"] = True
    return body


def _turn(said, **kw):
    return Q.answer_turn(_body(said, **kw), sched=_sched(), now=1765650000.0)


def t_repeat_says_the_last_answer_word_for_word():
    for said in ("repeat that", "Can you repeat that?", "Sorry, what did you say?",
                 "say that again please", "Pardon?", "Atlas, come again"):
        res = _turn(said)
        check(f"{said!r} repeats the last answer",
              res is not None and res.intent == "repeat_answer" and res.reply == ANSWER,
              getattr(res, "reply", res))


def t_repeat_with_nothing_said_yet():
    res = _turn("repeat that", answer=None)
    check("with no earlier answer it says so",
          res is not None and res.reply == Q.REPEAT_NOTHING, getattr(res, "reply", res))


def t_carry_on_says_the_rest_after_the_cut():
    res = _turn("carry on", interrupted="Sea otters hold hands while they sleep.")
    check("carry on gives the rest after the heard sentence",
          res is not None and res.intent == "carry_on"
          and res.reply == ("They use rocks as tools, often keeping a favourite one. "
                            "They have the densest fur of any animal."),
          getattr(res, "reply", res))
    res = _turn("Okay, what were you saying?",
                interrupted="They use rocks as tools, often keeping a favourite one.")
    check("what were you saying gives the rest too",
          res is not None and res.reply == "They have the densest fur of any animal.",
          getattr(res, "reply", res))


def t_carry_on_at_the_end_says_so():
    res = _turn("go on", interrupted="They have the densest fur of any animal.")
    check("cut at the last sentence: that was the end",
          res is not None and res.reply == Q.CARRY_ON_END, getattr(res, "reply", res))


def t_carry_on_finds_a_shortened_cut():
    res = _turn("keep going",
                interrupted="They use rocks as tools, often keeping a fav…")
    check("a cut-off the app shortened is still found",
          res is not None and res.reply == "They have the densest fur of any animal.",
          getattr(res, "reply", res))


def t_carry_on_without_a_cut_goes_to_the_model():
    check("carry on with no cut-off is the model's", _turn("carry on") is None)
    check("continue with no cut-off is the model's", _turn("continue") is None)
    check("a cut-off that is not in the answer is the model's",
          _turn("carry on", interrupted="Something never said.") is None)


def t_whole_sentence_only():
    for said in ("repeat that number to my wife", "what did you say about the weather",
                 "carry on with the story"):
        res = _turn(said, interrupted="Sea otters hold hands while they sleep.")
        check(f"{said!r} is not caught by this path",
              res is None or res.intent not in ("repeat_answer", "carry_on"),
              getattr(res, "intent", res))


def t_private_chat_is_left_to_the_model():
    check("private chat: repeat goes to the model",
          Q.replay("repeat that", _body("repeat that")["messages"], private=True) is None)


def t_both_are_reads():
    check("repeat_answer is a read", "repeat_answer" in Q.READ_ONLY_INTENTS)
    check("carry_on is a read", "carry_on" in Q.READ_ONLY_INTENTS)


def t_rest_after_helper():
    check("rest_after: not found is None", Q.rest_after(ANSWER, "Nothing like it.") is None)
    check("rest_after: spaces compared loosely",
          Q.rest_after("One.\n\nTwo  three.", "One.") == "Two  three.")


def main():
    functions = [(name, fn) for name, fn in list(globals().items())
                 if name.startswith("t_") and callable(fn)]
    for name, fn in functions:
        print(f"\n--- {name} ---")
        try:
            fn()
        except Exception:
            FAILED.append(name)
            traceback.print_exc()
    shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
