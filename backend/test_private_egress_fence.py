"""test_private_egress_fence.py - a private chat's words stay on this PC (DEF-090).

    python3 backend/test_private_egress_fence.py

DEF-090: the egress gate could refuse a send for the reason "this is a private
chat" (`local_only=True`), but no live caller ever said so. This suite proves
the wiring that now exists: `jarvis_private_chat.turn(body)` marks the turn,
the gate reads it when its caller did not say, and `ApiChatbot` carries the
fact across the thread it sends on. It goes THROUGH the live wrapper
(`_egress_refusal`), not just the gate, as the register row asked.
"""
import os
import sys
import tempfile
import threading
from pathlib import Path

# The router is called below: keep it away from this PC's own config folder.
_SCRATCH = tempfile.mkdtemp(prefix="jarvis-fence-")
os.environ["OPENJARVIS_CONFIG_DIR"] = os.environ["JARVIS_CONFIG_DIR"] = _SCRATCH
os.environ["JARVIS_SUITE_RUNNING"] = "1"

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

sys.path.insert(0, str(Path(__file__).resolve().parent / "rebuilt"))
import jarvis_presets as PR
import jarvis_router as RT
import jarvis_chatbot_api as CA

# Incognito ("temporary": true) keeps the turn off the cloud (2026-12-22).
_msgs = [{"role": "user", "content": "hi"}]
# A PC with a cloud service chosen and the standing switch on.
_switch = Path(tempfile.mkdtemp()) / "escalate.json"
_switch.write_text('{"on": true}', encoding="utf-8")
_real = (PR.cloud_chosen, PR._escalate_path)
PR.cloud_chosen, PR._escalate_path = (lambda: True), (lambda: _switch)
PC.is_private({"messages": _msgs})
check("control: an ordinary turn has a cloud lane and the switch",
      PR.cloud_lanes() == [PR.CLOUD_LANE] and PR.escalate_on() is True)
PC.is_private({"messages": _msgs, "temporary": True})
check("an Incognito turn is not a private turn", PC.in_private_turn() is False)
check("an Incognito turn has no cloud lane", PR.cloud_lanes() == [])
check("an Incognito turn reads the standing switch as off", PR.escalate_on() is False)
check("an Incognito turn sends nothing to an AI service", CA._in_private_turn() is True)
PC.is_private({"messages": _msgs, "temporary": "yes"})
check("only JSON true is Incognito", PC.in_incognito_turn() is False)
PC.is_private({"messages": _msgs})
check("the next ordinary turn is not Incognito", PC.in_incognito_turn() is False)
PR.cloud_chosen, PR._escalate_path = _real

PC.is_private({"messages": _msgs, "temporary": True})
_ask = "send this to the cloud: how does a heat pump work?"
RT.choose(_ask, local_model="qwen3:8b", lanes=PR.cloud_lanes())
_said = RT.take_held_ask_reply([{"role": "user", "content": _ask}])
check("an ask for the cloud in Incognito says why it was kept here",
      "Incognito chat never uses the cloud" in _said, _said)
PC.is_private({"messages": _msgs})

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
