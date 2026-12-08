"""test_mood_chat.py - the mood log answers in chat, on the model-free fast
path (2026-12-08; backend/jarvis_mood.py parse_phrase/run_phrase, reached
through jarvis_schedule's seam and jarvis_quick's `mood_phrase` intent).

    python3 backend/test_mood_chat.py

Proves, on a real SQLite file in a temporary folder:
  - "log my mood as 4" and its natural variants save ONE row for today, a
    second one the same day replaces it, and "show my mood" reads the rows back
    with no average, no trend and no verdict word;
  - "clear today's mood" removes today's row only;
  - a NUMBER ONLY is taken: a sentence with words after the number, a number
    outside 1-5, or a crisis sentence does not match at all, so it falls through
    to ordinary chat where the one crisis path lives;
  - the answer is private (never learned as a fact) and the intent is not a
    model tool: jarvis_agent.py still never names the mood module.
"""
from __future__ import annotations

import ast
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_mood.py", "jarvis_quick.py", "jarvis_schedule.py")

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-mood-chat-"))
os.environ["JARVIS_MOOD_DB"] = str(_TMP / "mood.db")

import jarvis_mood as M  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []
BANNED = ("streak", "score", "average", "trend", "diagnos", "you seem", "great job")


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def say(text):
    return Q.answer(text, sched=None)


def t_log_variants_parse():
    for text, want in (("log my mood as 4", 4), ("Log my mood as 4.", 4),
                       ("my mood is 3 today", 3), ("mood: 2", 2), ("mood 5/5", 5),
                       ("i'd say my mood is four", 4), ("record my mood as one", 1)):
        check(f"parses {text!r}", M.parse_phrase(text) == ("log", {"value": want}),
              str(M.parse_phrase(text)))


def t_only_a_bare_number_matches():
    for text in ("my mood is 1, i want to die", "log my mood as 3 because work",
                 "my mood is 6", "my mood is 0", "what is mood", "mood swings are odd",
                 "log my mood as 4 and tell my boss"):
        check(f"does not match {text!r}", M.parse_phrase(text) is None)


def t_chat_logs_replaces_shows_clears():
    r = say("log my mood as 4")
    check("log answers on the fast path as a private mood intent",
          r is not None and r.intent == "mood_phrase" and r.private is True)
    check("log says what was saved", "4 of 5" in r.reply and "Saved" in r.reply, r.reply)
    r = say("my mood is 2 today")
    check("a second entry the same day replaces", "replaced" in r.reply.lower(), r.reply)
    check("one row only for the day", len(M.history(30)) == 1 and M.get()["value"] == 2)
    shown = say("show my mood")
    check("show lists the row as saved", "2 of 5" in shown.reply, shown.reply)
    check("show says no verdict word",
          not any(w in shown.reply.lower() for w in BANNED), shown.reply)
    gone = say("clear today's mood")
    check("clear removes today's row", gone.reply == "Removed." and M.get() is None, gone.reply)
    empty = say("show my mood")
    check("an empty log says how to start", "log my mood" in empty.reply, empty.reply)


def t_a_crisis_sentence_is_left_to_ordinary_chat():
    check("crisis sentence is not taken by the mood grammar",
          say("my mood is 1, i want to die") is None)
    check("nothing was written by it", M.get() is None)


def _imports(path, wanted):
    """True when the module at `path` imports `wanted` (read with ast, not text)."""
    tree = ast.parse((HERE / path).read_text(encoding="utf-8", errors="replace"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name == wanted for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and node.module == wanted:
            return True
    return False


def t_not_a_model_tool_and_not_learned():
    check("jarvis_agent does not import the mood module",
          not _imports("jarvis_agent.py", "jarvis_mood"))
    check("jarvis_quick reaches mood only through the scheduler seam",
          not _imports("jarvis_quick.py", "jarvis_mood"))


def main():
    for fn in (t_log_variants_parse, t_only_a_bare_number_matches,
               t_chat_logs_replaces_shows_clears,
               t_a_crisis_sentence_is_left_to_ordinary_chat,
               t_not_a_model_tool_and_not_learned):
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
