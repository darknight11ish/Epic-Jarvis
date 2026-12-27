"""A "keep this on my PC" said in a message is obeyed.

    python3 backend/test_router_keep_local.py

PROVES (2026-12-27):
  1. clear requests to stay local are read as such, and questions ABOUT the
     cloud are not;
  2. chat: such a turn stays here with no offer, even with the standing switch
     on, and a tap cannot send it either;
  3. Atlas Live with "no tap: a standing setting" sends nothing for it;
  4. "keep this chat local" holds for the rest of that conversation only, until
     the owner asks for the cloud again;
  5. it ends that conversation's "yes for this session".

Hermetic: a scratch settings folder; no socket, no model, no key.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRATCH = Path(tempfile.mkdtemp(prefix="jarvis-keep-local-"))
for k in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[k] = str(SCRATCH)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))

import jarvis_router as RT  # noqa: E402
import jarvis_cloud_kinds as CK  # noqa: E402
import jarvis_live_cloud as LC  # noqa: E402
import jarvis_private_chat as PC  # noqa: E402
import jarvis_presets as P  # noqa: E402

FAILED, PASSED = [], []
LOCAL = "qwen3.5:9b"
HARD = (" Explain in detail, step by step, why the difference matters and how the "
        "two approaches compare, with trade-offs.")

ASKS = ["Don't use the cloud for this.", "Keep this local.", "Do not send this anywhere.",
        "No cloud please.", "Answer on my PC only.", "Without using the cloud:",
        "Local only.", "Don't ask DeepSeek.", "Please don't send it to the cloud,",
        "Hey Atlas, keep this chat private.", "Never use the cloud.",
        "Don\u2019t use the cloud!", "Explain X without using the cloud."]

NOT_ASKS = ["How do I use the cloud for backups?", "Why don't you use the cloud?",
            "I don't use the cloud much, explain backups.",
            "How do I build an app that works without the cloud?",
            "Can you use the cloud for this?", "Use the cloud for this: why is the sky blue?",
            "How do I keep my data local in Python?", "No clouds today, is it sunny?",
            "Do not send this email yet, I want to edit it.", "Keep it simple."]


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def choose(text, **kw):
    kw.setdefault("lanes", [RT.CLOUD_LANE])
    return RT.choose(text, local_model=LOCAL, **kw)


def t_reading():
    for q in ASKS:
        check(f"1. a request to stay local: {q!r}", RT.keep_local_request(q) != "")
    for q in NOT_ASKS:
        check(f"1. not a request: {q!r}", RT.keep_local_request(q) == "",
              RT.keep_local_request(q))


def t_chat():
    for q in ASKS:
        d = choose(q + HARD)
        check(f"2. stays here with no offer: {q!r}",
              d.gate == "kept_local" and not d.offer and not d.offer_if_failed,
              f"{d.gate} {d.offer}")
    d = choose("Keep this local." + HARD, owner_said_yes=True, words_shown=True)
    check("2. a tap cannot send it either", d.gate == "kept_local", d.gate)
    d = choose("Keep this local. What is 2+2?")
    check("2. an easy question gets no quiet offer", d.gate == "kept_local"
          and not d.offer_if_failed, d.gate)
    d = choose("Send this to the cloud:" + HARD + " Keep it local.")
    check("2. asking both ways stays here", d.gate == "kept_local", d.gate)
    said = RT.take_held_ask_reply([{"role": "user", "content":
                                    "Send this to the cloud:" + HARD + " Keep it local."}])
    check("2. ...and says so", "Nothing was sent" in said and "on your PC" in said, said)
    d = choose(HARD)
    check("2. the next message is offered as before", d.gate == "offer", d.gate)


def t_live():
    LC._key_saved = lambda pid: True
    LC._money_why = lambda pid, company: ""
    doc = dict(LC.DEFAULTS)
    doc.update(brain="free", approval="standing")
    (SCRATCH / LC.SETTINGS_FILE).write_text(json.dumps(doc), encoding="utf-8")
    (SCRATCH / CK.HELP_FILE).write_text(json.dumps({"mode": "each_time"}), encoding="utf-8")

    def live(text, convo="live-1"):
        msg = {"role": "user", "content": text, "live": True, "provenance": "voice"}
        PC.is_private({"messages": [msg], "conversation_id": convo})
        return RT.choose(text, local_model=LOCAL, lanes=P.cloud_lanes(), conversation=convo)

    d = live("What is the capital of Japan?")
    check("3. Live: an ordinary question is offered to the cloud brain",
          d.gate == "offer" and d.offer == RT.LIVE_LANE, f"{d.gate} {d.offer}")
    d = live("Don't use the cloud. What is the capital of Japan?")
    check("3. Live: 'don't use the cloud' sends nothing",
          d.gate == "kept_local" and d.lane != RT.LIVE_LANE, f"{d.gate} {d.lane}")
    PC.is_private({"not": "a chat"})


def t_whole_chat():
    d = choose("Keep this chat local." + HARD, conversation="a")
    check("4. 'this chat' keeps this turn", d.gate == "kept_local", d.gate)
    d = choose(HARD, conversation="a")
    check("4. ...and the next one in the same chat", d.gate == "kept_local", d.gate)
    d = choose(HARD, conversation="b")
    check("4. ...but not another chat", d.gate == "offer", d.gate)
    d = choose("You can use the cloud again." + HARD, conversation="a")
    check("4. 'you can use the cloud again' ends it", d.gate == "offer", d.gate)
    choose("Don't send anything to the cloud from now on." + HARD, conversation="c")
    d = choose("Use the cloud for this:" + HARD, conversation="c", words_shown=True)
    check("4. asking for the cloud ends it too", d.gate != "kept_local", d.gate)
    choose("Keep this local." + HARD, conversation="d")
    d = choose(HARD, conversation="d")
    check("4. a one-message 'keep this local' does not carry on", d.gate == "offer", d.gate)


def t_session_yes():
    (SCRATCH / CK.HELP_FILE).write_text(json.dumps({"mode": "once_per_chat"}),
                                        encoding="utf-8")
    ok, _ = CK.grant_session("s-1", "question")
    check("5. a session yes is recorded", ok == 200 and CK.session_yes("s-1", "question"))
    choose("Keep this local." + HARD, conversation="s-1")
    check("5. 'keep this local' ends it", not CK.session_yes("s-1", "question"))


def t_twins():
    root = HERE.parent
    a, b = root / "backend/rebuilt/jarvis_router.py", root / "jarvis-backend/jarvis_router.py"
    if a.is_file() and b.is_file():
        check("6. the router and its twin are identical", a.read_bytes() == b.read_bytes())


def main() -> int:
    for t in (t_reading, t_chat, t_live, t_whole_chat, t_session_yes, t_twins):
        try:
            t()
        except Exception as exc:                                  # noqa: BLE001
            check(f"{t.__name__} ran", False, f"{type(exc).__name__}: {exc}")
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
