"""test_catch_up.py - "catch me up on this chat" (jarvis_catch_up.py), and the
two Loose ends lists read from the owner's own chats (jarvis_loose_ends.py:
"meant" and "unanswered").

Proves, with a temporary encrypted history, a stand-in model and no network:
* the sentences chat understands, and that plain "catch me up" still means
  "what did I miss?";
* "this chat" is answered only when it is saved and long enough, and is left
  to ordinary chat otherwise;
* a long chat is read in pieces and nothing is cut silently;
* a chat that read outside text marks the answer as holding it;
* the off switch;
* the two chat lists are off to start, read only the owner's own words, skip
  cloud answers, and "pick up loose end 1" only asks.

Run: python -B backend/test_catch_up.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "rebuilt"))

from _where import require_shipped  # noqa: E402

require_shipped("jarvis_catch_up.py", "jarvis_loose_ends.py", "jarvis_chat_log.py",
                "jarvis_quick.py")

PASSED: list = []
FAILED: list = []
SKIPPED: list = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


TMP = tempfile.mkdtemp(prefix="catch-up-")
os.environ["JARVIS_LOOSE_ENDS_FILE"] = str(Path(TMP) / "loose_ends.json")
os.environ.setdefault("OPENJARVIS_CONFIG_DIR", TMP)

import jarvis_catch_up as CU  # noqa: E402
import jarvis_chat_log as H  # noqa: E402
import jarvis_loose_ends as L  # noqa: E402
import jarvis_quick as Q  # noqa: E402

NOW = 1_790_000_000.0
KEY = bytes(range(32))
CID = "conv-000001"


def world():
    H._reset_for_tests()
    d = Path(tempfile.mkdtemp(prefix="jarvis-history-", dir=TMP))
    clock = {"t": NOW - 3 * 86400}
    log = H.ChatLog(d / "chat-history.db", d / "chat-history.json", lambda: KEY,
                    clock=lambda: clock["t"])
    H.use(log)
    return log, clock


def say(log, text, answer="Noted.", *, cid=CID, prov="typed", lane="qwen3:8b", tools=()):
    body = {"messages": [{"role": "user", "content": text, "provenance": prov}],
            "conversation_id": cid, "device": "phone"}
    turn = None if answer is None else {"finish_reason": "stop", "client_gone": False,
                                        "rounds": 1, "answer": answer, "tools_ran": list(tools)}
    log.record_turn(body, lane=lane, turn=turn)


def settings_off():
    p = Path(os.environ["JARVIS_LOOSE_ENDS_FILE"])
    if p.exists():
        p.unlink()


def t_phrases():
    name = lambda t: getattr(Q.match(t, conversation=CID), "name", None)
    check("catch me up alone is still what did I miss", name("catch me up") == "missed")
    for t, f in (("catch me up on our chat about the garden", {"about": "the garden"}),
                 ("sum up yesterday's chat", {"day": "yesterday"})):
        got = Q.match(t, conversation=CID)
        check(t, got is not None and got.name == "chat_catch_up" and got.f == f, str(got))
    log, _ = world()
    try:
        check("this chat, nothing saved: ordinary chat", name("sum up this chat") is None)
        say(log, "Let us plan the garden.")
        for t in ("catch me up on this chat", "where were we?", "recap this conversation"):
            check(t, name(t) == "chat_catch_up")
        check("switching it off", name("turn catch me up off") == "loose_ends")
        CU_set = L.handle_post({"set": {"catch_up": False}})
        check("off: this chat goes to ordinary chat", name("sum up this chat") is None, str(CU_set))
        said, _ = CU.run({"about": "garden"}, CID, ask=lambda p, n: "x", now=NOW)
        check("off: another chat says it is off", said == CU.OFF_WORDS, said)
    finally:
        settings_off()
        H.use(None)


def t_summary():
    log, _ = world()
    try:
        say(log, "Let us plan the garden.", "Sure. Where is it?")
        say(log, "Behind the shed.", "Good spot.", tools=["web_search"])
        asked = []

        def ask(prompt, tokens):
            asked.append(prompt)
            return "About: the garden.\n\nDecided: behind the shed.\nStill open: Nothing."

        said, outside = CU.run({"this": True}, CID, ask=ask, context=8192, now=NOW)
        check("short chat: one model call", len(asked) == 1)
        check("the answer is headed and complete",
              said.startswith("Catching you up on this chat:\nAbout: the garden.\nDecided:"), said)
        check("the chat is in the prompt", "OWNER: Behind the shed." in asked[0])
        check("outside text is marked", outside is True)
        said, _ = CU.run({"this": True}, CID, temporary=True, ask=ask, now=NOW)
        check("temporary chat is not read back", "temporary" in said, said)
        log.note_money(CID, keep=True)
        said, _ = CU.run({"about": "the shed"}, "conv-999999", ask=ask, context=8192, now=NOW)
        check("another chat is named", said.startswith('Catching you up on "'), said)
        check("a money chat's care goes with its summary",
              log.conversation_money("conv-999999") is True)
        got = Q._run_catch_up({"this": True}, "no-such-chat", False)
        check("no such chat says so", "nothing saved" in got.reply.lower()
              or "nothing to catch up" in got.reply.lower(), got.reply)
    finally:
        H.use(None)


def t_long_chat():
    turns = [("user" if i % 2 == 0 else "assistant", f"line {i} " + "word " * 300)
             for i in range(60)]
    seen = []

    def ask(prompt, tokens):
        seen.append(prompt)
        return "About: much."

    out, left_out = CU.summarize(turns, ask=ask, context=4096)
    check("a long chat is read in pieces", 1 < len(seen) <= CU.MAX_PIECES + 1, str(len(seen)))
    check("leaving part out is said", left_out is True)
    check("the newest line is read", any("line 59 " in p for p in seen))
    check("the first line is read", any("line 0 " in p for p in seen))
    budget = (4096 - CU.ANSWER_TOKENS - CU.PROMPT_TOKENS) * CU.CHARS_PER_TOKEN
    got, _ = CU.pieces(turns, budget)
    check("every piece fits", all(len(p) <= budget for p in got))


def t_meant_words():
    for line, want in (
            ("I need to email Sam the file.", ["email Sam the file"]),
            ("I should fix the gate latch, and nothing else", ["fix the gate latch, and nothing else"]),
            ("I want to know why it failed", []),
            ("Should I call the bank?", []),
            ("I don't want to renew it", []),
            ("I'll see", []),
            ("remind me to call Sam tomorrow", []),
    ):
        got = L.meant_in(line)
        check(f"meant: {line!r}", got == want, str(got))


def t_chat_lists():
    settings_off()
    log, clock = world()
    try:
        say(log, "I need to email Sam the file.")
        say(log, "I need to pick up the parcel.", cid="conv-000002", prov="pasted")
        say(log, "I should book the doctor about my diabetes.", cid="conv-000005")
        say(log, "Draft the letter to the council please", None, cid="conv-000003")
        say(log, "What is the tallest hill", None, cid="conv-000004", lane="claude cloud")
        st = L.status(NOW)
        check("off to start: nothing from chats",
              not [i for i in st["items"] if i["type"] in L.OPT_IN], str(st["items"]))
        check("both chat lists are offered, switched off",
              [t["on"] for t in st["types"] if t["id"] in L.OPT_IN] == [False, False])
        reply = L.handle(L.parse("turn on loose ends from chats"), NOW)
        check("turned on by asking", "saved chats" in reply, reply)
        st = L.status(NOW)
        titles = {i["type"]: i["title"] for i in st["items"] if i["type"] in L.OPT_IN}
        check("what I said I would do", titles.get("meant") == "email Sam the file", str(titles))
        check("pasted words are not mine",
              not any("parcel" in i["title"] for i in st["items"]))
        check("a message with no answer",
              titles.get("unanswered") == "Draft the letter to the council please", str(titles))
        check("a health line stays off the list",
              not any("diabetes" in i["title"] for i in st["items"]))
        check("a cloud answer is not 'unanswered'",
              not any("hill" in i["title"] for i in st["items"]))
        check("they are guesses, not counted",
              st["count"] == 0 and all(i["guess"] for i in st["items"] if i["type"] in L.OPT_IN))
        listed = L.handle({"do": "list"}, NOW)
        check("the list is numbered and offers to pick up",
              "1. " in listed and "pick up loose end 1" in listed, listed)
        picked = L.handle(L.parse("pick up loose end 1"), NOW)
        check("picking up only asks", "Do you want help" in picked and "not done anything" in picked,
              picked)
        check("a number that is not there",
              "no loose end" in L.handle(L.parse("pick up loose end 9"), NOW))
        L.handle(L.parse("turn off loose ends from chats"), NOW)
        check("off again", not [i for i in L.status(NOW)["items"] if i["type"] in L.OPT_IN])
    finally:
        settings_off()
        H.use(None)


def main():
    for fn in (t_phrases, t_summary, t_long_chat, t_meant_words, t_chat_lists):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            check(fn.__name__, False, repr(exc))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
