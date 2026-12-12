"""test_private_chat_no_cloud_lane.py - a private chat is never offered the cloud.

    python3 -B backend/test_private_chat_no_cloud_lane.py

THE FINDING (A1, PC field run 2026-12-11 on 0.2.792): a chat sent with
`private: true` came back with route `private: true` but `gate: "escalate"`,
`where: "cloud"`, `auto: true` - answered by the cloud with no click, because
the PC's standing "send hard questions without asking" switch was on. The
egress fence (DEF-090) was never entered by any live caller.

WHAT IS PROVEN: the hud reads the body with `jarvis_private_chat.is_private`
at the top of every chat turn, in the thread serving it; that reading now
makes `jarvis_presets.cloud_lanes()` empty and `escalate_on()` False for the
rest of the turn, so the router is handed no lane and the standing switch
cannot pull the turn out. An ordinary chat is unchanged, and a later ordinary
chat on the same thread is not left private. NOT PROVEN: a click on the real
Incognito button (the field run did not click it), or the live router.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import require_shipped  # noqa: E402

PASSED, FAILS = [], []


def check(label, ok, detail=""):
    print(("ok    " if ok else "      FAIL ") + label + (f"  [{detail}]" if detail and not ok else ""))
    (PASSED if ok else FAILS).append(label)


tmp = tempfile.mkdtemp(prefix="jarvis-private-lane-")
os.environ["JARVIS_PRESETS_DIR"] = tmp
import jarvis_private_chat as PC  # noqa: E402
import jarvis_presets as P  # noqa: E402

# Put the PC in the state the field run found: a cloud service chosen and the
# standing escalation switch ON.
P.cloud_chosen = lambda: "deepseek"
P.escalate_on_orig = P.escalate_on
esc = Path(tmp) / "escalate-cloud.json"
P._escalate_path = lambda: esc
esc.write_text(json.dumps({"on": True}), encoding="utf-8")

CHAT = {"messages": [{"role": "user", "content": "a long hard question"}]}
check("baseline: an ordinary chat has the cloud lane", P.cloud_lanes() == [P.CLOUD_LANE], str(P.cloud_lanes()))
check("baseline: the standing switch reads on", P.escalate_on() is True)

private = dict(CHAT, private=True, temporary=True)
check("the hud's reading says private", PC.is_private(private) is True)
check("a private turn is offered NO cloud lane", P.cloud_lanes() == [], str(P.cloud_lanes()))
check("a private turn reads the standing switch as OFF", P.escalate_on() is False)

check("the next ordinary chat on the same thread is not left private",
      PC.is_private(dict(CHAT)) is False and P.cloud_lanes() == [P.CLOUD_LANE] and P.escalate_on() is True)

PC.is_private(private)
check("a stray call with a dict that is not a chat body cannot clear a private turn",
      (PC.is_private({"private": False}) is False) and P.cloud_lanes() == [])
check("only JSON true counts: the string 'true' is an ordinary chat",
      PC.is_private(dict(CHAT, private="true")) is False and P.cloud_lanes() == [P.CLOUD_LANE])

# The existing `with turn(body)` block still works the same.
PC.is_private(dict(CHAT))
with PC.turn({"private": True}):
    check("inside `with turn(...)` the lanes are gone too", P.cloud_lanes() == [])
check("after the block the lanes are back", P.cloud_lanes() == [P.CLOUD_LANE])

# NOT proven here on purpose: that the hud calls is_private(body) before it asks the
# router for a lane. That is private-chat.patch's first hunk (`_private = _private_chat(body)`
# right after the body check); a test may not pin source text (test_no_source_pins).

print(f"\n{len(PASSED)} passed, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
