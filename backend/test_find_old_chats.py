"""Finding an old chat by asking (field test 2026-12-23)."""
import json
import re
import sys
import time
import types

import _where  # noqa: F401  (puts the backend on the path)

_where.require_shipped("jarvis_agent.py")
import jarvis_agent as A

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"\n        {detail}"))


now = time.time()
# "now" is a long chat with an ordinary title, so only its id can leave it out:
# the earlier-try filter does not catch it.
ROWS = [{"id": "now", "title": "our pets", "updated": now, "turns": 12},
        {"id": "first-try", "title": "find my chat about the hamster", "updated": now, "turns": 2},
        {"id": "real", "title": "what do hamsters eat", "updated": now, "turns": 4}]
asked = []


def search(query, limit=10, kind=None):
    asked.append(query)
    return {"query_ok": True, "conversations": ROWS, "more": False}


saved = {m: sys.modules.get(m) for m in ("jarvis_chat_log", "jarvis_self_portrait")}
sys.modules["jarvis_chat_log"] = types.SimpleNamespace(search=search)
sys.modules["jarvis_self_portrait"] = types.SimpleNamespace()


class Out:
    gone = False

    def set_status(self, *_):
        pass

    def card_answered(self, *_):
        pass


class Yes:
    allowed, outcome, tier, action, reason = True, "auto", "auto", "read_self", ""
    request_id = None


def through_the_tool_call():
    """The road a model's call really takes - the chat's id comes from the
    TURN, so calling _run_conversation_find directly cannot prove it arrives."""
    watch = A._TurnWatch()
    watch.conversation_id = "now"
    convo = []
    A._one_call({"id": "1", "function": {"name": "conversation_find", "arguments":
                                         json.dumps({"query": "hamster"})}},
                ["conversation_find"], convo, [], lambda *a, **k: Yes(), None,
                Out(), lambda *a, **k: None, watch=watch)
    return convo[-1]["content"]


try:
    got = A._run_conversation_find({"query": "my chat about the hamster"}, "now")
    words = list(asked)
    told = through_the_tool_call()
finally:
    for name, mod in saved.items():
        if mod is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = mod
check("only the words of the thing are searched", words == ["hamster"], words)
check("the real tool call skips the chat it was asked in",
      '"real"' in told and '"now"' not in told, told)
check("neither this chat nor an earlier try is offered",
      [c["id"] for c in got["conversations"]] == ["real"], got)
check("a chat from today says today", got["conversations"][0]["when"].startswith("today, "))
check("yesterday says yesterday", A._chat_when(now - 86400).startswith("yesterday, "))


for words in ("when did I ask about why leaves change colour?",
              "what did you tell me about cooking eggs and rice?"):
    check(f"the finder is offered for {words!r}",
          any(re.search(p, words, re.I) for p in A.TOOL_HINTS["conversation_find"]))

print(f"{passed} passed, {failed} failed")
raise SystemExit(1 if failed else 0)
