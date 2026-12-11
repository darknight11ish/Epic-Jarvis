"""test_private_egress_fence.py - a private chat's words stay on this PC (DEF-090).

    python3 backend/test_private_egress_fence.py

DEF-090: the egress gate could refuse a send for the reason "this is a private
chat" (`local_only=True`), but no live caller ever said so. This suite proves
the wiring that now exists: `jarvis_private_chat.turn(body)` marks the turn,
the gate reads it when its caller did not say, and `ApiChatbot` carries the
fact across the thread it sends on. It goes THROUGH the live wrapper
(`_egress_refusal`), not just the gate, as the register row asked.
"""
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jarvis_private_chat as PC  # noqa: E402
import jarvis_egress_gate as G  # noqa: E402
import jarvis_chatbot_api as API  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        FAILS.append(name)


CLOUD = "https://api.deepseek.com/chat/completions"
LOCAL = "http://127.0.0.1:11434/v1/chat/completions"

check("outside any turn nothing is private", PC.in_private_turn() is False)
with PC.turn({"private": True}):
    check("inside a private turn the flag is on", PC.in_private_turn() is True)
    seen = []
    t = threading.Thread(target=lambda: seen.append(PC.in_private_turn()))
    t.start(); t.join()
    check("a new thread does NOT inherit it (so callers must pass it on)", seen == [False], seen)
    d = G.check_egress("suite", CLOUD, "hi", "suite")
    check("the gate refuses a cloud send with the private-chat reason",
          d.allowed is False and d.reason == G.LOCAL_ONLY, d)
    check("... explicit local_only=False still means what the caller said",
          G.check_egress("suite", CLOUD, "hi", "suite", local_only=False).reason != G.LOCAL_ONLY)
    check("this PC itself stays reachable", G.check_egress("suite", LOCAL, "hi", "suite").allowed)
    why = API._egress_refusal(CLOUD, b"hi", "chatbot")
    check("through the live wrapper, the words say it stays on this PC",
          "stays on this PC" in why, why)
    bot = API.ApiChatbot(API.PRESETS[next(iter(API.PRESETS))], "m")
check("the turn ended: the flag is off again", PC.in_private_turn() is False)
check("an adapter made inside a private turn stays private after it", bot._private is True)

with PC.turn({"private": "true"}):
    check("only JSON true is private (a string is an ordinary chat)", PC.in_private_turn() is False)
with PC.turn(None):
    check("no body is an ordinary chat", PC.in_private_turn() is False)
try:
    with PC.turn({"private": True}):
        raise RuntimeError("boom")
except RuntimeError:
    pass
check("an error inside a private turn still clears the flag", PC.in_private_turn() is False)

d = G.check_egress("suite", CLOUD, "hi", "suite")
check("an ordinary turn is not stopped for the private reason", d.reason != G.LOCAL_ONLY, d)
ordinary = API.ApiChatbot(API.PRESETS[next(iter(API.PRESETS))], "m")
check("an adapter made in an ordinary turn is not private", ordinary._private is False)
check("the wrapper passes the adapter's own fact on",
      "stays on this PC" in API._egress_refusal(CLOUD, b"hi", "chatbot", local_only=True))

print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
