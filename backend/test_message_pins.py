"""test_message_pins.py - pinned MESSAGES (the owner's ask of 2026-12-15: "Can
atlas pin messages within a conversation? And have a list of pinned messages I
can view that puts all of the pinned messages from a variety of
conversations?"; docs/JARVIS-API.md section 18.8).

    py -3 backend/test_message_pins.py

Not the same thing as a pinned CHAT (test_chat_pins.py): this is one message
inside a kept chat, and one list gathers them from every chat. The store is a
`message_pins` table in the same encrypted chat-history.db, so the phone and
the PC read the same pins.

What this proves, against the real jarvis_chat_log.ChatLog in a temporary
folder with a test key (no network, no model):

  * pinning by turn number and by the message's words (what an app has for
    the answer on its screen) both land on the same turn, the owner's message
    or Atlas's answer;
  * the list gathers pins from several chats, newest pin first, each row with
    the chat's title, the turn number, who said it, a SHORT copy of the words
    and both moments; the copy is sealed on disk, never plain;
  * pinning twice is pinning once (first moment kept); unpinning works by
    number and by words; the opened conversation carries `pinned_turns`;
  * the cap refuses (409) instead of dropping the oldest pin;
  * deleting a chat takes its pins with it, and "Forget a time frame"'s Undo
    puts them back;
  * the refusals: bad bodies (400), a chat that is gone (404 not_found), a
    message that is not kept (404 not_kept), and 423 for EVERY body while App
    lock or the hidden lists are on, with the list withheld;
  * the route is reachable through jarvis_brain_reads (the door that needs no
    patch) and the contract is written down in section 18.8.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_chat_log.py")
require_shipped("jarvis_brain_reads.py")
import jarvis_chat_log as H  # noqa: E402
import jarvis_brain_reads as B  # noqa: E402

KEY = bytes(range(32))
PASSED, FAILED, SKIPPED = [], [], []
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-message-pins-"))
_N = [0]
PIN = H.MESSAGE_PIN_PATH
PINS = H.MESSAGE_PINS_PATH


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    SKIPPED.append(why)
    print(f"skip  {why}")


class Clock:
    def __init__(self, t=1_790_000_000.0):
        self.t = float(t)

    def __call__(self):
        return self.t


def new_log():
    _N[0] += 1
    d = _TMP / f"h{_N[0]}"
    d.mkdir()
    log = H.ChatLog(d / "chat-history.db", d / "chat-history.json", lambda: KEY,
                    clock=Clock())
    H.use(log)
    return log


def turn(log, cid, words, *, answer="Sure."):
    t = {"answer": answer, "finish_reason": "stop"}
    log.record_turn({"conversation_id": cid, "device": "phone", "messages": [
        {"role": "user", "content": words, "provenance": "typed"}]}, lane="test", turn=t)


def post(body):
    return H.handle_post(PIN, body)


def pins():
    return H.handle_get(PINS, "")


def _no_crypto():
    if H.AESGCM is None:
        skip("the cryptography package is not installed")
        return True
    return False


def t_pin_by_number_and_by_words():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "chat-aaaa", "what is the boiling point of water", answer="It boils at 100 C.")
    conv = log.get("chat-aaaa")
    idx = {t["role"]: t["idx"] for t in conv["turns"]}
    check("a new chat has no pinned turns, and the field is always there",
          conv.get("pinned_turns") == [], str(conv.get("pinned_turns")))
    code, out = post({"id": "chat-aaaa", "pinned": True, "idx": idx["user"]})
    check("pinning the owner's own message by number answers 200",
          code == 200 and out["pinned"] is True and out["role"] == "user", str(out))
    code, out = post({"id": "chat-aaaa", "pinned": True,
                      "text": "  It boils\nat   100 C.  ", "role": "assistant"})
    check("pinning Atlas's answer by its WORDS finds that turn (whitespace ignored)",
          code == 200 and out["idx"] == idx["assistant"] and out["role"] == "assistant",
          str(out))
    check("the opened conversation says which turns are pinned",
          log.get("chat-aaaa")["pinned_turns"] == sorted(idx.values()))
    code, out = post({"id": "chat-aaaa", "pinned": True, "idx": idx["user"]})
    first = [p for p in pins()[1]["pins"] if p["idx"] == idx["user"]][0]["pinned_at"]
    log._clock.t += 500
    post({"id": "chat-aaaa", "pinned": True, "idx": idx["user"]})
    again = [p for p in pins()[1]["pins"] if p["idx"] == idx["user"]][0]["pinned_at"]
    check("pinning twice is pinning once, and keeps the first moment",
          code == 200 and first == again and pins()[1]["count"] == 2, f"{first} {again}")
    code, out = post({"id": "chat-aaaa", "pinned": False, "text": "It boils at 100 C."})
    check("unpinning by words works", code == 200 and out["pinned"] is False
          and log.get("chat-aaaa")["pinned_turns"] == [idx["user"]], str(out))
    code, out = post({"id": "chat-aaaa", "pinned": False, "idx": idx["user"]})
    check("unpinning by number works, and the list is empty again",
          code == 200 and pins()[1]["pins"] == [], str(pins()))


def t_the_list_gathers_every_chat_newest_first():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "chat-bbbb", "plan the garden beds", answer="Tomatoes go at the back.")
    turn(log, "chat-cccc", "how do I reset the router", answer="Hold the button 10 s.")
    post({"id": "chat-bbbb", "pinned": True, "text": "Tomatoes go at the back."})
    log._clock.t += 60
    post({"id": "chat-cccc", "pinned": True, "text": "how do I reset the router"})
    code, out = pins()
    got = out.get("pins") or []
    check("the list answers 200 with both pins, from two chats",
          code == 200 and len(got) == 2 and {p["id"] for p in got} == {"chat-bbbb", "chat-cccc"},
          str(out)[:300])
    check("newest pin first", [p["id"] for p in got] == ["chat-cccc", "chat-bbbb"])
    row = got[0]
    check("a row carries the chat's title, turn number, who said it, words and times",
          row["title"] == "how do I reset the router" and row["role"] == "user"
          and row["text"] == "how do I reset the router" and row["at"] > 0
          and row["pinned_at"] > 0 and isinstance(row["idx"], int), str(row))
    check("the list says its cap", out.get("cap") == H.MESSAGE_PIN_MAX == 200)
    # The fingerprint the phone compares with the answer on its screen: the
    # same vector its JVM test holds (MessagePinsTest), so the two agree.
    check("a row carries the message's fingerprint, taken from its whole words",
          got[1]["match"] == "dec6d00a34174999"
          and got[1]["match"] == H._pin_match("  Tomatoes  go\nat the back. "), str(got[1]))
    raw = log.db_path.read_bytes()
    for f in log.db_path.parent.glob("chat-history.db*"):
        raw += f.read_bytes()
    check("the pinned words are sealed on disk, never plain", b"Tomatoes" not in raw)


def t_a_long_message_keeps_a_short_copy():
    if _no_crypto():
        return
    log = new_log()
    long = "word " * 1500
    turn(log, "chat-dddd", "tell me a long story", answer=long)
    code, out = post({"id": "chat-dddd", "pinned": True,
                      "text": long[:H.MESSAGE_PIN_MATCH + 50], "role": "assistant"})
    check("a long answer is found from its first characters alone", code == 200, str(out))
    text = pins()[1]["pins"][0]["text"]
    check("the list keeps a short copy, cut with an ellipsis",
          len(text) <= H.MESSAGE_PIN_WORDS + 1 and text.endswith("…"), str(len(text)))


def t_the_cap_refuses_rather_than_dropping():
    if _no_crypto():
        return
    log = new_log()
    was = H.MESSAGE_PIN_MAX
    H.MESSAGE_PIN_MAX = 2
    try:
        turn(log, "chat-eeee", "one", answer="two")
        turn(log, "chat-eeee", "three", answer="four")
        post({"id": "chat-eeee", "pinned": True, "idx": 0})
        post({"id": "chat-eeee", "pinned": True, "idx": 1})
        code, out = post({"id": "chat-eeee", "pinned": True, "idx": 2})
        check("past the cap, pinning answers 409 full", code == 409
              and out["error"] == "full" and "Unpin one" in out["message"], str(out))
        check("... and no older pin was dropped", pins()[1]["count"] == 2)
    finally:
        H.MESSAGE_PIN_MAX = was


def t_deleting_a_chat_takes_its_pins_and_undo_brings_them_back():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "chat-ffff", "keep this", answer="Kept.")
    turn(log, "chat-gggg", "and this", answer="Also kept.")
    post({"id": "chat-ffff", "pinned": True, "idx": 1})
    post({"id": "chat-gggg", "pinned": True, "idx": 0})
    held = log.take_out(["chat-gggg"])
    check("Forget a time frame takes the chat's pin out with it",
          [p["id"] for p in pins()[1]["pins"]] == ["chat-ffff"], str(pins())[:200])
    log.put_back(held)
    check("... and its Undo puts the pin back",
          {p["id"] for p in pins()[1]["pins"]} == {"chat-ffff", "chat-gggg"})
    log.delete("chat-ffff")
    check("deleting a chat deletes its pins (no 'chat deleted' row is left)",
          [p["id"] for p in pins()[1]["pins"]] == ["chat-gggg"], str(pins())[:200])


def t_the_refusals():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "chat-hhhh", "hello", answer="Hi.")
    bad = [
        {"id": "chat-hhhh", "pinned": True},                         # no message named
        {"id": "chat-hhhh", "pinned": True, "idx": 0, "text": "hello"},  # both
        {"id": "chat-hhhh", "pinned": "yes", "idx": 0},
        {"id": "chat-hhhh", "pinned": True, "idx": -1},
        {"id": "chat-hhhh", "pinned": True, "idx": True},
        {"id": "chat-hhhh", "pinned": True, "text": "   "},
        {"id": "chat-hhhh", "pinned": True, "idx": 0, "extra": 1},
        {"id": "chat-hhhh", "pinned": True, "idx": 0, "role": "system"},
        {"id": "x", "pinned": True, "idx": 0},
        ["chat-hhhh"],
    ]
    for body in bad:
        code, out = post(body)
        check(f"400 for {json.dumps(body)[:70]}",
              code == 400 and out.get("error") == "bad_request", str((code, out)))
    code, out = post({"id": "chat-zzzz", "pinned": True, "idx": 0})
    check("a chat that is gone: 404 not_found", code == 404 and out["error"] == "not_found")
    code, out = post({"id": "chat-hhhh", "pinned": True, "text": "never said this"})
    check("words that are not a kept message: 404 not_kept, said plainly",
          code == 404 and out["error"] == "not_kept" and "not kept" in out["message"],
          str(out))
    code, out = post({"id": "chat-hhhh", "pinned": True, "idx": 0, "role": "assistant"})
    check("a role that does not match the turn is not that message (404)", code == 404)
    check("nothing was written by any refusal", pins()[1]["pins"] == [])


def t_locked_lists_withhold_and_the_route_refuses():
    if _no_crypto():
        return
    try:
        import jarvis_private_view as pv
    except Exception:
        skip("jarvis_private_view is not importable here")
        return
    log = new_log()
    turn(log, "chat-iiii", "my secret plan", answer="Noted.")
    post({"id": "chat-iiii", "pinned": True, "idx": 0})
    was = pv.state()
    try:
        pv.note_state(app_locked=True)
        code, out = pins()
        check("while App lock is on, the list has NO rows but keeps the count",
              code == 200 and out["pins"] == [] and out.get("hidden") is True
              and out.get("hidden_count") == 1, str(out))
        check("... and no words or title leave", "secret" not in json.dumps(out))
        here = post({"id": "chat-iiii", "pinned": False, "idx": 0})
        there = post({"id": "chat-nope0", "pinned": True, "idx": 9})
        check("while locked, every pin request answers the SAME 423",
              here[0] == there[0] == 423 and here[1] == there[1], f"{here} {there}")
        pv.note_state(app_locked=False, hide_memory_lists=True)
        check('the same for "Hide memory lists and chat history"',
              pins()[1].get("hidden") is True and post(
                  {"id": "chat-iiii", "pinned": False, "idx": 0})[0] == 423)
    finally:
        pv.note_state(app_locked=was.get("app_locked"),
                      hide_memory_lists=was.get("hide_memory_lists"))
    check("with the lock off, the pin is still there", pins()[1]["count"] == 1)


def t_the_door_through_brain_reads():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "chat-jjjj", "door check", answer="Open.")
    check("the list path is one of brain_reads' GET paths, the pin one of its POSTs",
          B.MESSAGE_PINS_PATH in B.PATHS and B.MESSAGE_PIN_PATH in B.POST_PATHS)
    check("... with the same spelling as jarvis_chat_log's",
          B.MESSAGE_PINS_PATH == H.MESSAGE_PINS_PATH and B.MESSAGE_PIN_PATH == H.MESSAGE_PIN_PATH)
    code, out = B.handle_post(B.MESSAGE_PIN_PATH, {"id": "chat-jjjj", "pinned": True, "idx": 1})
    check("a pin through the door lands", code == 200 and out["pinned"] is True, str(out))
    code, out = B.handle_get(B.MESSAGE_PINS_PATH, "")
    check("the list through the door has it", code == 200 and out["count"] == 1, str(out))


def t_no_card_and_nothing_else_changes():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "chat-kkkk", "a fact", answer="Okay.")
    before = log.get("chat-kkkk")
    called = []
    was = H._gate
    H._gate = lambda *a, **k: called.append(a)
    try:
        post({"id": "chat-kkkk", "pinned": True, "idx": 0})
    finally:
        H._gate = was
    after = log.get("chat-kkkk")
    check("pinning raises no approval card", called == [])
    check("pinning does not move the chat's updated time, title or pin flag",
          before["updated"] == after["updated"] and before["title"] == after["title"]
          and after["pinned"] is False)


def t_the_contract_is_written_down():
    api = (HERE.parent / "docs" / "JARVIS-API.md").read_text(encoding="utf-8")
    check("JARVIS-API has section 18.8", "### 18.8 Pinned messages" in api)
    sec = api.split("### 18.8 Pinned messages", 1)[-1][:9000]
    for needle in ("GET /api/history/message-pins", "POST /api/history/message-pin",
                   "not_kept", "423", "200", "pinned_turns"):
        check(f"section 18.8 names {needle}", needle in sec)


if __name__ == "__main__":
    try:
        for name, fn in list(globals().items()):
            if name.startswith("t_") and callable(fn):
                print(f"\n--- {name} ---")
                try:
                    fn()
                except Exception:
                    FAILED.append(name)
                    traceback.print_exc()
    finally:
        H.use(None)
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
