"""test_calm_exercises.py - "help me breathe" and "ground me" answer in chat
with a FIXED script (2026-12-08; backend/jarvis_wellbeing.py calm_parse /
calm_answer, reached by jarvis_quick's `calm_exercise` intent).

    python3 backend/test_calm_exercises.py

Proves:
  - the natural ways of asking match, and the whole sentence must match;
  - a crisis sentence never gets a breathing script (the help line wins), at
    the fast path AND in the grammar itself;
  - the script is fixed text from code, private, plain text (no markdown), says
    nothing about how the owner feels, claims no therapy, and has no streak,
    score or count in it;
  - jarvis_agent.py never names the exercise functions (not a model tool).
"""
from __future__ import annotations

import ast
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_wellbeing.py", "jarvis_quick.py")

import jarvis_quick as Q  # noqa: E402
import jarvis_wellbeing as W  # noqa: E402

PASSED, FAILED = [], []
BANNED = ("streak", "score", "average", "therapy", "therapist", "diagnos",
          "you seem", "you are anxious", "treatment", "cure", "**")


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def say(text):
    return Q.answer(text, sched=None)


def t_asking_matches():
    for text in ("help me breathe", "Help me breathe.", "hey atlas, help me breathe please",
                 "can you guide me through a breathing exercise", "breathing exercise",
                 "start a breathing exercise", "I need to breathe", "box breathing",
                 "take some deep breaths with me", "let's do some deep breaths"):
        check(f"breathing: {text!r}", W.calm_parse(text) == "breathing", str(W.calm_parse(text)))
    for text in ("ground me", "Ground me!", "help me ground myself", "grounding exercise",
                 "start a grounding exercise", "5 4 3 2 1", "walk me through a grounding exercise",
                 "atlas, please ground me"):
        check(f"grounding: {text!r}", W.calm_parse(text) == "grounding", str(W.calm_parse(text)))


def t_longer_sentences_are_ordinary_chat():
    for text in ("what is box breathing and who invented it", "help me breathe new life into my essay",
                 "ground me a coffee", "the grounding wire in my plug is loose",
                 "remind me to do breathing exercises tomorrow at nine", "", "   "):
        check(f"not matched: {text!r}", W.calm_parse(text) is None)


def t_crisis_never_gets_a_script():
    for text in ("help me breathe, i want to die", "ground me i want to kill myself"):
        check(f"grammar refuses {text!r}", W.calm_parse(text) is None)
        check(f"fast path refuses {text!r}", say(text) is None)
    body = {"messages": [{"role": "user", "content": "help me breathe i want to die"}]}
    check("answer_turn refuses a crisis turn", Q.answer_turn(body) is None)


def t_chat_answers_with_the_fixed_script():
    r = say("help me breathe")
    check("breathing is a private calm_exercise intent",
          r is not None and r.intent == "calm_exercise" and r.private is True)
    check("breathing is exactly the fixed script", r.reply == W.BREATHING_SAID)
    g = say("ground me")
    check("grounding is exactly the fixed script", g is not None and g.reply == W.GROUNDING_SAID)
    check("grounding names five, four, three, two, one",
          all(w in g.reply.lower() for w in ("five", "four", "three", "two", "one")))
    check("calm_answer gives nothing for an unknown kind", W.calm_answer("x") == "")


def t_script_is_calm_and_honest():
    for name, text in (("breathing", W.BREATHING_SAID), ("grounding", W.GROUNDING_SAID)):
        low = text.lower()
        check(f"{name} has no banned word", not any(w in low for w in BANNED), text)
        check(f"{name} has no help-line number (that is the crisis path's)",
              "988" not in text and "911" not in text)
        check(f"{name} is not too long to say", len(text) < 900, str(len(text)))
    check("the exercise text does not look like the help message",
          not W.help_words(W.BREATHING_SAID) and not W.help_words(W.GROUNDING_SAID))


def _names(path, names):
    tree = ast.parse((HERE / path).read_text(encoding="utf-8", errors="replace"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in names:
            return True
        if isinstance(node, ast.Name) and node.id in names:
            return True
    return False


def t_not_a_model_tool():
    wanted = {"calm_parse", "calm_answer", "BREATHING_SAID", "GROUNDING_SAID"}
    check("jarvis_agent never names the exercise", not _names("jarvis_agent.py", wanted))
    check("jarvis_tool_router never names the exercise", not _names("jarvis_tool_router.py", wanted))


def main():
    for fn in (t_asking_matches, t_longer_sentences_are_ordinary_chat,
               t_crisis_never_gets_a_script, t_chat_answers_with_the_fixed_script,
               t_script_is_calm_and_honest, t_not_a_model_tool):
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
