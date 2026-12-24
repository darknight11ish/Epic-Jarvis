"""test_chat_tidy.py - fewer stray chats: "continue there?" and the weekly tidy
(jarvis_chat_tidy.py, 2026-12-15). Atlas only ever suggests.

    python3 -B backend/test_chat_tidy.py

Pinned, against the real jarvis_chat_log.ChatLog in a temporary folder with a
test key (no network, no model):

  1. the matcher: a clear match gives ONE line; a vague, short, ambiguous or
     too-common match gives none;
  2. "continue there?" is said only on a new chat's first message, once, and
     never in a private, temporary, Live or crisis turn, never toward a
     support, chatbot, comparison, Live, archived, old, crisis or hushed chat;
  3. it is on by default and "stop suggesting old chats" turns it off;
  4. the weekly line is OFF by default; on, it is said at most once a week and
     only with 3 or more small, idle, unpinned, untagged chats;
  5. "tidy my chats" lists; "archive small chat 2", "keep small chat 1",
     "archive all small chats" and "undo the tidy" do exactly that - archive is
     the reversible put-away, nothing is deleted, kept chats never come back;
  6. nothing archives on its own: no line or list changes a chat;
  7. the state file holds chat ids and times only, never a title or a word;
  8. the fast path (jarvis_quick) and the local answer (jarvis_agent
     postscript) both carry the line; the settings registry reaches both
     switches by chat.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "rebuilt"))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_chat_log.py", "jarvis_chat_tidy.py", "jarvis_quick.py",
                "jarvis_agent.py", "jarvis_settings_registry.py")
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-chat-tidy-"))
for _k in ("JARVIS_CONFIG_DIR", "OPENJARVIS_CONFIG_DIR"):
    os.environ[_k] = str(_TMP)
os.environ["JARVIS_RECEIPTS_DB"] = str(_TMP / "receipts.db")

import jarvis_chat_log as H  # noqa: E402
import jarvis_chat_tidy as CT  # noqa: E402

KEY = bytes(range(32))
PASSED, FAILED, SKIPPED = [], [], []
DAY = 86400.0
NOW = time.mktime((2026, 12, 15, 12, 0, 0, 0, 0, -1))
_N = [0]


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail!r}" if detail and not cond else ""))


def skip(why):
    SKIPPED.append(why)
    print(f"skip  {why}")


class Clock:
    def __init__(self, t):
        self.t = float(t)

    def __call__(self):
        return self.t


def new_log():
    _N[0] += 1
    d = _TMP / f"h{_N[0]}"
    d.mkdir()
    clk = Clock(NOW - 5 * DAY)
    log = H.ChatLog(d / "chat-history.db", d / "chat-history.json", lambda: KEY, clock=clk)
    H.use(log)
    CT.STATE_PATH = d / "chat_tidy.json"
    CT._reset_for_tests()
    return log, clk


def turn(log, cid, words, *, provenance="typed", live=False, crisis=False, temporary=False):
    m = {"role": "user", "content": words, "provenance": provenance}
    if live:
        m["live"] = True
    t = {"answer": "Sure.", "finish_reason": "stop"}
    if crisis:
        t["crisis"] = True
    body = {"conversation_id": cid, "device": "desktop", "messages": [m]}
    if temporary:
        body["temporary"] = True
    return log.record_turn(body, lane="test", turn=t)


def chat(log, clk, cid, words, *, ago=2.0, **kw):
    clk.t = NOW - ago * DAY
    for w in words:
        turn(log, cid, w, **kw)
    return cid


ROOF = ("roof repair budget for the garage", "which roofing contractors should I call")
ROOF_NEW = "more on the garage roof repair budget and contractors"


def _no_crypto():
    if H.AESGCM is None:
        skip("the cryptography package is not installed")
        return True
    return False


def line_for(cid, words, log, **kw):
    return CT.after_answer(cid, words, first_turn=kw.pop("first_turn", True),
                           off=kw.pop("off", False), now=NOW, log=log, **kw)


# ------------------------------------------------------------------ 1. matcher

def t_words_and_matcher():
    w = CT.words_of("What's the best ROOF repair budget? Budgets, roofs!")
    check("words_of drops common words and folds plurals",
          w == {"roof", "repair", "budget"}, w)
    cands = [{"id": "a", "words": {"roof", "repair", "budget", "garage"}},
             {"id": "b", "words": {"poker", "sim", "calibration"}}]
    check("a clear match is found",
          (CT.best_match({"roof", "repair", "budget"}, cands) or {}).get("id") == "a")
    check("two shared words are not enough",
          CT.best_match({"roof", "repair", "weather"}, cands) is None)
    check("under half the message covered is not enough",
          CT.best_match({"roof", "repair", "budget", "a1", "b2", "c3", "d4", "e5"},
                        cands) is None)
    tie = cands + [{"id": "c", "words": {"roof", "repair", "budget", "shed"}}]
    check("a near tie between two chats gives nothing",
          CT.best_match({"roof", "repair", "budget"}, tie) is None)
    common = [{"id": str(i), "words": {"poker", "hand", "range", str(i)}} for i in range(8)]
    common.append({"id": "x", "words": {"poker", "hand", "range", "icm", "bubble"}})
    common[-1]["words"].add("satellite")
    got = CT.best_match({"poker", "hand", "range", "icm", "bubble", "satellite"}, common)
    check("words found in most chats do not count, distinctive ones still do",
          (got or {}).get("id") == "x", got)
    check("...and with only common words there is no match",
          CT.best_match({"poker", "hand", "range"}, common) is None)


# ------------------------------------------------------------------ 2. continue there

def t_continue_line():
    if _no_crypto():
        return
    log, clk = new_log()
    chat(log, clk, "roof-chat-01", ROOF, ago=3)
    chat(log, clk, "poker-chat-01", ("poker simulator calibration for river bets",), ago=1)
    line = line_for("new-chat-0001", ROOF_NEW, log)
    check("a new chat that matches a recent one gets ONE line naming it",
          '"roof repair budget for the garage"' in line and "open it from History" in line
          and "stop suggesting old chats" in line, line)
    check("...said once per chat", line_for("new-chat-0001", ROOF_NEW, log) == "")
    check("not on a later message of the chat",
          line_for("new-chat-0002", ROOF_NEW, log, first_turn=False) == "")
    check("not in a private or temporary chat",
          line_for("new-chat-0003", ROOF_NEW, log, off=True) == "")
    check("not in Live", line_for("new-chat-0004", ROOF_NEW, log, live=True) == "")
    check("not on a crisis turn", line_for("new-chat-0005", ROOF_NEW, log, crisis=True) == "")
    check("not for a message that does not clearly match",
          line_for("new-chat-0006", "what's the weather like", log) == "")
    spoken = line_for("new-chat-0007", ROOF_NEW, log, spoken=True)
    check("the spoken line has no quotes or brackets",
          spoken and '"' not in spoken and "(" not in spoken, spoken)
    check("the matched chat's own id is never the one the line is about",
          line_for("roof-chat-01", ROOF_NEW, log) == "")
    check("nothing about either chat changed",
          not any(r["archived"] for r in log.list()["conversations"]))


def t_continue_never_toward_these():
    if _no_crypto():
        return
    for label, make in (
            ("a support record", lambda log, clk: log.record_support(
                "supp-chat-01", "roof repair budget for the garage",
                [{"text": ROOF[0], "provenance": "support_owner"}])),
            ("an other-AI chat", lambda log, clk: log.record_chatbot(
                "bot-chat-001", "roof repair budget for the garage",
                [{"text": ROOF[0], "provenance": "chatbot_jarvis"}])),
            ("a Live session", lambda log, clk: chat(log, clk, "live-chat-01", ROOF,
                                                       provenance="voice", live=True)),
            ("an archived chat", lambda log, clk: (chat(log, clk, "arch-chat-01", ROOF),
                                                    log.set_archived("arch-chat-01", True))),
            ("a chat older than 30 days", lambda log, clk: chat(log, clk, "old-chat-001",
                                                                 ROOF, ago=45)),
            ("a crisis chat", lambda log, clk: chat(log, clk, "cris-chat-01", ROOF,
                                                     crisis=True)),
            ("a chat whose words were all pasted", lambda log, clk: chat(
                log, clk, "past-chat-01", ROOF, provenance="pasted")),
            ("a hushed chat", lambda log, clk: (chat(log, clk, "hush-chat-01", ROOF),
                                                log.note_hush("hush-chat-01"))),
    ):
        log, clk = new_log()
        try:
            make(log, clk)
        except Exception as exc:
            check(f"setup for {label}", False, repr(exc))
            continue
        check(f"never toward {label}", line_for("new-chat-0100", ROOF_NEW, log) == "")


def t_continue_switch():
    if _no_crypto():
        return
    log, clk = new_log()
    chat(log, clk, "roof-chat-02", ROOF)
    check("on by default", CT.continue_on() is True)
    said = CT.handle(CT.parse("stop suggesting old chats"), now=NOW, log=log)
    check("'stop suggesting old chats' turns it off", CT.continue_on() is False
          and "won't suggest" in said, said)
    check("...and then no line", line_for("new-chat-0200", ROOF_NEW, log) == "")
    CT.handle(CT.parse("start suggesting old chats again"), now=NOW, log=log)
    check("'start suggesting old chats again' turns it back on", CT.continue_on() is True)


def t_history_off_reads_nothing():
    if _no_crypto():
        return
    log, clk = new_log()
    chat(log, clk, "roof-chat-03", ROOF)
    log.set_enabled(False)
    check("history off: no line", line_for("new-chat-0300", ROOF_NEW, log) == "")


# ------------------------------------------------------------------ 4-6. the tidy

def _small_chats(log, clk, n, ago=20):
    ids = []
    for i in range(n):
        ids.append(chat(log, clk, f"small-chat-{i:02d}", (f"quick question number {i}",),
                        ago=ago + i))
    return ids


def t_weekly_line():
    if _no_crypto():
        return
    log, clk = new_log()
    _small_chats(log, clk, 4)
    check("the weekly tidy is off by default", CT.tidy_on() is False)
    check("...so no weekly line", line_for("x-chat-0400", "hello", log, first_turn=False) == "")
    CT.set_tidy(True)
    line = line_for("x-chat-0401", "hello", log, first_turn=False)
    check("on: one line naming how many small chats", "4 small chats" in line
          and "tidy my chats" in line and "Nothing is archived unless you say so" in line, line)
    check("...and not again the same week",
          CT.after_answer("x", "hi", first_turn=False, off=False, now=NOW + 2 * DAY,
                          log=log) == "")
    check("...but again after a week",
          "4 small chats" in CT.after_answer("x", "hi", first_turn=False, off=False,
                                            now=NOW + 8 * DAY, log=log))
    check("never in a private or temporary chat",
          CT.after_answer("x", "hi", first_turn=False, off=True, now=NOW + 20 * DAY,
                          log=log) == "")
    check("no chat was archived by the line",
          not any(r["archived"] for r in log.list()["conversations"]))


def t_weekly_needs_three():
    if _no_crypto():
        return
    log, clk = new_log()
    _small_chats(log, clk, 2)
    chat(log, clk, "cris-chat-03", ("a small one",), ago=30, crisis=True)
    CT.set_tidy(True)
    check("fewer than 3 small chats (a difficult moment is never counted): no weekly line",
          line_for("x-chat-0500", "hello", log, first_turn=False) == "")


def t_which_chats_are_small():
    if _no_crypto():
        return
    log, clk = new_log()
    small = _small_chats(log, clk, 1)[0]
    chat(log, clk, "big-chat-0001", ("one", "two", "three"), ago=30)
    chat(log, clk, "fresh-chat-01", ("just now",), ago=2)
    chat(log, clk, "pin-chat-0001", ("pinned one",), ago=30)
    log.set_pin("pin-chat-0001", True)
    chat(log, clk, "tag-chat-0001", ("tagged one",), ago=30)
    tid = ((log.tags().get("tags") or [{}])[0]).get("id")
    if tid is not None:
        log.set_tag("tag-chat-0001", tid)
    chat(log, clk, "cris-chat-02", ("a small one",), ago=30, crisis=True)
    log.record_support("supp-chat-02", "help", [{"text": "hi", "provenance": "support_owner"}])
    ids = [r["id"] for r in CT.tidy_candidates(log, now=NOW)]
    check("only the small, idle, unpinned, untagged ordinary chat is suggested",
          ids == [small], ids)
    if tid is None:
        skip("could not make a tag in this build; the tagged case was not set up")


def t_tidy_by_chat():
    if _no_crypto():
        return
    log, clk = new_log()
    ids = _small_chats(log, clk, 4)          # listed oldest first: 3, 2, 1, 0
    check("'archive small chat 2' before a list asks for the list first",
          CT.handle(CT.parse("archive small chat 2"), now=NOW, log=log) == CT.NO_LIST)
    said = CT.handle(CT.parse("tidy my chats"), now=NOW, log=log)
    check("'tidy my chats' lists them numbered, oldest first",
          said.startswith("4 small chats have sat untouched") and "1. \"quick question number 3\""
          in said and "4. \"quick question number 0\"" in said, said)
    said = CT.handle(CT.parse("archive small chats 1 and 3"), now=NOW, log=log)
    rows = {r["id"]: r for r in log.list(archived=True)["conversations"]}
    check("'archive small chats 1 and 3' archives exactly those two",
          set(rows) == {ids[3], ids[1]} and "Archived 2 chats" in said, (said, list(rows)))
    said = CT.handle(CT.parse("undo the tidy"), now=NOW, log=log)
    check("'undo the tidy' puts them back", "Put 2 chats back" in said
          and log.list(archived=True)["conversations"] == [], said)
    said = CT.handle(CT.parse("keep small chat 2"), now=NOW, log=log)
    check("'keep small chat 2' keeps it", "Kept 1 chat" in said, said)
    listed = CT.handle(CT.parse("tidy my chats"), now=NOW, log=log)
    check("...and a kept chat is never listed again",
          "quick question number 2" not in listed and listed.startswith("3 small chats"),
          listed)
    CT.handle(CT.parse("keep small chat 3"), now=NOW, log=log)
    CT.handle(CT.parse("archive all small chats"), now=NOW, log=log)
    check("'archive all small chats' archives the listed ones only, never a kept one",
          {r["id"] for r in log.list(archived=True)["conversations"]}
          == {ids[3], ids[1]}, sorted(r["id"] for r in log.list(archived=True)["conversations"]))
    check("nothing was deleted", len(log.list()["conversations"])
          + len(log.list(archived=True)["conversations"]) == 4)
    said = CT.handle(CT.parse("archive small chat 9"), now=NOW, log=log)
    check("a number not on the list changes nothing", "Nothing was changed" in said, said)


def t_state_holds_no_words():
    if _no_crypto():
        return
    log, clk = new_log()
    _small_chats(log, clk, 3)
    chat(log, clk, "roof-chat-04", ROOF)
    CT.set_tidy(True)
    line_for("new-chat-0700", ROOF_NEW, log)
    CT.handle(CT.parse("tidy my chats"), now=NOW, log=log)
    CT.handle(CT.parse("keep small chat 1"), now=NOW, log=log)
    CT.handle(CT.parse("archive small chat 2"), now=NOW, log=log)
    raw = CT.state_path().read_text(encoding="utf-8")
    check("the state file holds no title or word",
          not any(w in raw for w in ("quick question", "roof", "garage", "budget")), raw)
    data = json.loads(raw)
    check("...only switches, times and chat ids",
          set(data) == {"continue_on", "tidy_on", "checked", "nudged", "kept", "list",
                        "archived"}, sorted(data))


def t_counts():
    if _no_crypto():
        return
    log, clk = new_log()
    ids = _small_chats(log, clk, 3)
    chat(log, clk, "big-chat-0002", ("one", "two", "three"), ago=30)
    log.set_archived(ids[0], True)
    got = CT.counts(log, NOW)
    check("counts: in the list, small, archived, ready to tidy",
          got == {"active": 3, "small": 2, "archived": 1, "tidy": 2}, got)
    said = CT.counts_words(log, NOW)
    check("...in words", said.startswith("In your list: 3 chats, 2 of them small")
          and "Archived: 1." in said and "tidy my chats" in said, said)


def t_phrases():
    for words, act in (("tidy my chats", "list"), ("Tidy up my chats.", "list"),
                       ("clean up my old chats", "list"), ("show me my small chats", "list"),
                       ("archive small chat 2", "archive"),
                       ("archive small chats 1, 3 and four", "archive"),
                       ("archive all small chats", "archive_all"),
                       ("keep small chats 1 and 2", "keep"), ("keep all small chats", "keep_all"),
                       ("undo the tidy", "undo"), ("put those chats back", "undo"),
                       ("stop suggesting old chats", "continue_off"),
                       ("don't suggest old chats", "continue_off")):
        got = CT.parse(words)
        check(f"phrase: {words!r} -> {act}", (got or {}).get("act") == act, got)
    check("numbers are read in order, words too",
          CT.parse("archive small chats 1, 3 and four")["n"] == [1, 3, 4])
    for words in ("archive this email", "tidy my desk", "keep going", "clear old chats",
                  "how many chats do I have", "archive small"):
        check(f"not ours: {words!r}", CT.parse(words) is None)


# ------------------------------------------------------------------ 8. the hooks

def t_fast_path_and_agent_hooks():
    if _no_crypto():
        return
    import jarvis_quick as Q
    import jarvis_agent as AG
    log, clk = new_log()
    chat(log, clk, "roof-chat-05", ROOF)
    for words in ("tidy my chats", "archive small chat 1", "stop suggesting old chats"):
        got = Q.match(words, NOW)
        check(f"jarvis_quick routes {words!r} here",
              got is not None and got.name == "chat_tidy", got and got.name)
    body = {"conversation_id": "new-chat-0800", "messages": [
        {"role": "user", "content": ROOF_NEW, "provenance": "typed"}]}
    check("fast path: the line for a first message",
          "roof repair budget" in CT.after_quick(body, ROOF_NEW.lower(), "", NOW))
    priv = dict(body, conversation_id="new-chat-0801", private=True)
    check("fast path: never in a private chat", CT.after_quick(priv, ROOF_NEW, "", NOW) == "")
    temp = dict(body, conversation_id="new-chat-0802", temporary=True)
    check("fast path: never in a temporary chat", CT.after_quick(temp, ROOF_NEW, "", NOW) == "")
    req = {"conversation_id": "new-chat-0803", "messages": [
        {"role": "user", "content": ROOF_NEW, "provenance": "typed"}]}
    watch = AG._TurnWatch(req["messages"], req)
    check("the turn watch knows a first message", watch.first_turn is True
          and watch.off_record is False)
    kinds = AG.postscript_lines("Here is what I know.", (), watch=watch)
    check("the line is not glued to the local answer any more (2026-12-24)",
          not any("roof repair" in line for _k, line in kinds), kinds)
    line = AG._chat_tidy_line(watch, ROOF_NEW.lower(), True, "old")
    check("the pause after it words it, with no brackets", "roof repair budget" in line.lower() and "(" not in line, line)
    w2 = AG._TurnWatch(req["messages"], dict(req, private=True, conversation_id="new-chat-0804"))
    check("...and not in a private chat", not any(
        "roof repair" in line for _k, line in AG.postscript_lines("Hi.", (), watch=w2)))
    check("a watch made with no request is off the record", AG._TurnWatch().off_record is True)
    check("a cloud answer adds none (no conversation to read)",
          not any("roof" in line for _k, line in AG.cloud_postscript("Hi.", req["messages"])))


def t_settings_registry():
    if _no_crypto():
        return
    import jarvis_settings_registry as R
    new_log()
    b = R.find_bool_setting("the weekly chat tidy")
    check("the weekly tidy is a chat setting", b is not None and b.key == "chat_tidy_weekly")
    out = b.set(True)
    check("...turning it on works at once, no card", out.ok and not out.waiting
          and CT.tidy_on() is True, out)
    c = R.find_bool_setting("continue there suggestions")
    out = c.set(False)
    check("the continue line is a chat setting too", c.key == "chat_continue_suggestions"
          and out.ok and CT.continue_on() is False, out)


def main():
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("t_") and callable(f)]
    for name, fn in tests:
        try:
            fn()
        except Exception:
            FAILED.append(name)
            print(f"FAIL {name} raised\n{traceback.format_exc()}")
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    H.use(None)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
