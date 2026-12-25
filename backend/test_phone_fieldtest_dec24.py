#!/usr/bin/env python3
"""Phone field test, 2026-12-24: goals added and stopped by chat, a pick from
Atlas's own list, "do not search", and a leaked thought label."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# Never the owner's real settings or change journal, even when run directly.
_HOME = tempfile.mkdtemp()
for _key in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR", "OPENJARVIS_HOME", "JARVIS_HOME",
             "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
    os.environ[_key] = _HOME

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from _where import require_shipped  # noqa: E402
require_shipped("jarvis_quick.py", "jarvis_agent.py", "jarvis_goals.py")

import jarvis_agent as AG  # noqa: E402
import jarvis_goals as G  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    sched = S.Scheduler(tmp / "jobs.db")
    store = G.Goals(tmp / "goals.db", scheduler=sched)
    Q._goals_store = lambda: store

    def ask(text, before=(), private=False):
        msgs = list(before) + [{"role": "user", "content": text}]
        r = Q.answer(text, sched=sched, conversation="c1", peer="127.0.0.1", local=True,
                     messages=msgs, private=private)
        return (r.intent, r.reply) if r else ("model", "")

    # --- goals --------------------------------------------------------------
    got = ask("Add a goal: learn to juggle five purple kumquats by March")
    check("add a goal saves it", got[0] == "goal_add" and
          [g["text"] for g in store.list()] == ["learn to juggle five purple kumquats by March"], got)
    check("... open at once", store.list()[0]["status"] == "active")
    got = ask("yes, accept it", [{"role": "assistant", "content": "Would you like to accept that goal?"}])
    check("yes, accept it says a chat yes saves nothing", got[0] == "goal_accept", got)
    got = ask("what goals do I have?")
    check("the goal is listed", got[0] == "goal_list" and "kumquats" in got[1], got)
    got = ask("delete the kazoo goal")
    check("an unknown goal changes nothing", got[1].startswith("Nothing was changed"), got)
    got = ask("delete the kumquats goal")
    check("delete stops tracking and says so", got[0] == "goal_stop" and "Nothing was deleted" in got[1]
          and store.list()[0]["status"] == "stopped", got)
    check("a stopped goal is not listed", "kumquats" not in ask("what goals do I have?")[1])
    ask("add a goal: secret thing", private=True)
    check("a private chat saves no goal", len(store.list()) == 1, store.list())

    # --- the second one -----------------------------------------------------
    for words in ("wobble-test purple kazoo", "wobble-test zebra crayons"):
        sched.add_todo(words, source="app")
    listed = [{"role": "user", "content": "mark it done"},
              {"role": "assistant", "content": "Which one do you mean?\n1. wobble-test purple kazoo\n"
                                               "2. wobble-test zebra crayons"}]
    got = ask("the second one", listed)
    check("the second one is ticked", got[0] == "todo_done" and
          [t["text"] for t in sched.todos() if not t.get("done")] == ["wobble-test purple kazoo"],
          (got, sched.todos()))
    n = len(sched.todos())
    got = ask("the first one", [{"role": "user", "content": "what is on my list?"}, listed[1]])
    check("no change when nothing was asked to be changed",
          got[0] not in ("todo_done", "todo_remove") and len(sched.todos()) == n, got)

    # --- do not search ------------------------------------------------------
    for words in ("from memory only, do not search, who won the cheese cup?",
                  "don't search, just guess", "answer without looking it up",
                  "who won? no web search please", "don’t google it"):
        check(f"no search: {words!r}", AG.said_no_search(words))
    for words in ("search the web for otters", "why don't you search for it?",
                  "don't search my files", "there were no search results", "what did you find?"):
        check(f"still may search: {words!r}", not AG.said_no_search(words))

    import jarvis_claims as C
    check("a goal 'draft' with nothing run is a claim",
          C.claims_done("I've drafted that goal for you. Would you like to accept it?"))

    # --- the thought label --------------------------------------------------
    def fed(pieces, had_words=False):
        s = AG._ThinkStripper(had_words=had_words)
        return "".join(s.feed(p) for p in pieces) + s.flush()

    leak = ["tho", "ught", " I don't know.", " I'll search."]
    check("a repeated thought after words is dropped", fed(leak, True) == "", fed(leak, True))
    check("... alone, the label goes and the words stay",
          fed(leak) == "I don't know. I'll search.", fed(leak))
    check("a labelled thought with its closer is dropped",
          fed(["thought\n", "secret<chan", "nel|>Answer"]) == "Answer")
    for plain in ("thought about it, yes.", "Thought experiments help.", "The cup.", "th", "Ok"):
        check(f"ordinary words stay: {plain!r}", fed(list(plain)) == plain, fed(list(plain)))
    # A thought on a later line, after the answer (after a denied card).
    later = "I don't know.\nthought I don't know. I'll have to search for it."
    for size in (1, 4, len(later)):
        got = fed([later[i:i + size] for i in range(0, len(later), size)])
        check(f"a later thought line is dropped (pieces of {size})", got == "I don't know.", got)
    for plain in ("Two ideas.\nthought is free.", "One\nthought", "A\nB\n"):
        check(f"an ordinary later line stays: {plain!r}", fed(list(plain)) == plain, fed(list(plain)))

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
