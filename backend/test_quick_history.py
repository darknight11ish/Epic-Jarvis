"""test_quick_history.py - an answer made without the model is kept in History.

    python3 backend/test_quick_history.py

The chat route answers a fast-path turn and returns before the block that
records model answers, so these turns never reached History (field test
2026-12-25). `jarvis_quick.answer_turn` records them now. Everything runs in a
temporary folder with a stand-in key; nothing of the owner's is read.
Needs the `cryptography` package.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-quick-history-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = os.environ["JARVIS_CONFIG_DIR"] = str(_TMP)
os.environ["OPENJARVIS_HOME"] = os.environ["JARVIS_HOME"] = str(_TMP)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_quick.py", "jarvis_chat_log.py")
import jarvis_chat_log as H  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []
ASK = "what time is it?"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def body(words=ASK, cid="conv-000001", history=(), **extra):
    return {"messages": [*history, {"role": "user", "content": words, "provenance": "typed"}],
            "conversation_id": cid, "device": "phone", **extra}


def ask(b):
    """As the chat route calls it: the request's address, no scheduler."""
    return Q.answer_turn(b, peer="127.0.0.1", local="127.0.0.1")


def turns(log, cid):
    got = log.get(cid)
    return [(t["role"], t["text"]) for t in (got or {}).get("turns", [])]


def main() -> int:
    log = H.ChatLog(_TMP / "chat-history.db", _TMP / "chat-history.json", lambda: bytes(range(32)))
    H.use(log)
    try:
        res = ask(body())
        check("the fast path answered", res is not None)
        check("the question and its answer are in History",
              turns(log, "conv-000001") == [("user", ASK), ("assistant", res.reply)],
              turns(log, "conv-000001"))

        history = [{"role": "user", "content": ASK, "provenance": "typed"},
                   {"role": "assistant", "content": res.reply}]
        again = ask(body(history=history))
        check("a second quick turn joins the same chat, once each",
              again is not None and len(turns(log, "conv-000001")) == 4,
              turns(log, "conv-000001"))

        # A model turn after quick ones: the PC has seen every earlier turn, so
        # the chat is not treated as having read outside text.
        later = body("and what is a heron?", history=history)["messages"]
        check("a chat that began with a quick answer is not marked outside text",
              log.conversation_tainted("conv-000001", later) is False)
        check("(without that record it would be: a chat this PC never saw)",
              log.conversation_tainted("conv-unseen", later) is True)

        ask(body(cid="conv-temporary", temporary=True))
        check("a temporary chat keeps nothing", turns(log, "conv-temporary") == [])
        ask(body(cid="conv-private", private=True))
        check("a private chat keeps nothing", turns(log, "conv-private") == [])
        check("and neither is listed", [c["id"] for c in log.list()["conversations"]]
              == ["conv-000001"], log.list())

        Q.answer_turn(body(cid="conv-direct"))
        check("a caller that is not the chat route records nothing",
              turns(log, "conv-direct") == [])

        model = ask(body("tell me about herons", cid="conv-model"))
        check("a question for the model is left to the model's own record",
              model is None and turns(log, "conv-model") == [])
    finally:
        H.use(None)
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
