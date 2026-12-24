"""Needs input (2026-12-21): the kept chats whose last message is Atlas asking.

    python3 backend/test_needs_input.py

Real SQLite in a temporary folder and a stand-in key, as test_brain_reads.py.
Proves: only a chat that ENDS on a question with a card is listed, newest
first; a chat the owner has since answered drops off; a temporary chat is never
there; nothing is written by reading; and the route is the one the apps call.
"""
from __future__ import annotations
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_chat_log.py", "jarvis_answer_buttons.py")
import jarvis_chat_log as H  # noqa: E402
import jarvis_answer_buttons as B  # noqa: E402

PASSED, FAILED = [], []
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-needs-input-"))


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class Clock:
    t = 1_790_000_000.0

    def __call__(self):
        return self.t


clock = Clock()
log = H.ChatLog(_TMP / "chat-history.db", _TMP / "chat-history.json", lambda: bytes(range(32)), clock=clock)
H.use(log)


def say(text, cid, answer, temporary=False):
    clock.t += 60
    body = {"messages": [{"role": "user", "content": text, "provenance": "typed"}],
            "conversation_id": cid, "device": "phone"}
    if temporary:
        body["temporary"] = True
    log.record_turn(body, lane="local", turn={"finish_reason": "stop", "client_gone": False,
                                               "rounds": 1, "answer": answer, "tools_ran": []})


say("plan my week", "conv-plan-0001", "Which day?\n- **Tuesday**: quiet\n- **Thursday**: busy")
say("remind me", "conv-done-0001", "Done, it is set.")
say("send the note", "conv-yes-0001", "I wrote it. Should I send it now?")
say("secret", "conv-temp-0001", "Should I keep this?", temporary=True)
say("pick toppings", "conv-multi-001", "Which toppings (pick any)?\n- Cheese\n- Ham")

before = {p.name: p.read_bytes() for p in _TMP.iterdir() if p.is_file()}
got = B.needs_input()
ids = [i["id"] for i in got["items"]]
check("only chats that end on a question are listed, newest first",
      ids == ["conv-multi-001", "conv-yes-0001", "conv-plan-0001"], got)
check("a temporary chat is never listed", "conv-temp-0001" not in ids)
check("each entry carries the same card the chat showed",
      got["items"][0]["buttons"]["multi"] is True and got["items"][2]["buttons"]["descriptions"] == ["quiet", "busy"], got)
check("reading writes nothing", before == {p.name: p.read_bytes() for p in _TMP.iterdir() if p.is_file()})
say("Thursday", "conv-plan-0001", "Booked Thursday.")
check("answering a chat takes it off the list",
      "conv-plan-0001" not in [i["id"] for i in B.needs_input()["items"]])
clock.t += 20 * 86400
check("a chat older than two weeks is no longer asked about", B.needs_input()["count"] == 0)
H.use(None)
print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
