"""test_chat_log.py - chat history on the PC: encrypted, fail closed, and the
patch that feeds it.

    python3 backend/test_chat_log.py

Runs anywhere: the database is in a temporary folder, the key comes from a
stand-in provider (or a stand-in Credential Manager), the approval gate is a
stand-in, and chat-history.patch is checked on the whole patch stack's
stand-in for jarvis_hud.py and jarvis_gate.py (backend/_stack.py). Needs the
`cryptography` package for everything except the fail-closed checks.
"""
from __future__ import annotations

import base64
import json
from contextlib import closing
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_chat_log.py", "jarvis_agent.py")
import jarvis_chat_log as H  # noqa: E402

PASSED, FAILED = [], []
SKIPPED = []
KEY = bytes(range(32))
SENTENCE = "my sister's birthday is on the ninth of March"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    """A check this machine cannot run: printed as `skip`, counted on its own,
    never as a pass. (It used to be check("SKIP - ...", True) - a condition of
    the constant True, so it printed as a pass and was counted as one.)"""
    SKIPPED.append(why)
    print(f"skip  {why}")


class Clock:
    def __init__(self, t=1_790_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class World:
    """One temporary history: its folder, clock and log."""

    def __init__(self, key=KEY, crypto=True, provider=None):
        H._reset_for_tests()
        self.dir = Path(tempfile.mkdtemp(prefix="jarvis-history-"))
        self.clock = Clock()
        self.log = H.ChatLog(self.dir / "chat-history.db", self.dir / "chat-history.json",
                             provider or (lambda: key), clock=self.clock, crypto=crypto)
        H.use(self.log)

    def raw(self) -> bytes:
        """Every byte of every file this history wrote."""
        return b"".join(p.read_bytes() for p in sorted(self.dir.iterdir()) if p.is_file())

    def done(self):
        H.use(None)
        shutil.rmtree(self.dir, ignore_errors=True)


def req(text, *, cid="conv-000001", device="phone", prov="typed", history=(), **extra):
    msg = {"role": "user", "content": text}
    if prov is not None:
        msg["provenance"] = prov
    body = {"messages": list(history) + [msg], "conversation_id": cid, "device": device}
    body.update(extra)
    return body


def local(answer="Noted.", tools=(), finish="stop", gone=False):
    return {"finish_reason": finish, "client_gone": gone, "rounds": 1 + bool(tools),
            "answer": answer, "tools_ran": list(tools)}


# ---------------------------------------------------------------- the module

def t_round_trip_and_no_plain_text_on_disk():
    w = World()
    try:
        out = w.log.record_turn(req(SENTENCE), lane="qwen3:8b", turn=local("I will remember that."))
        check("a local turn is recorded, answer kept", out.get("recorded") and out["answer_kept"], out)
        conv = w.log.get("conv-000001")
        check("it reads back: the words, then the answer",
              [(t["role"], t["text"]) for t in conv["turns"]]
              == [("user", SENTENCE), ("assistant", "I will remember that.")], conv)
        check("the title is the first user line", conv["title"] == SENTENCE, conv["title"])
        raw = w.raw()
        check("the database holds no plain text: not the sentence",
              SENTENCE.encode() not in raw and b"ninth of March" not in raw)
        check("... not the answer", b"remember that" not in raw)
        check("... and the key is not in the file either", KEY not in raw
              and base64.b64encode(KEY) not in raw)
        st = w.log.status()
        check("status: on, recording, encrypted, nothing waiting",
              st == {"enabled": True, "recording": True, "why_not": "", "waiting": False,
                     "keep_days": 0, "undo_minutes": 10, "encrypted": True}, st)
    finally:
        w.done()


def t_side_talk_in_live_is_not_kept():
    """The owner's answer of 2026-09-28: a remark the model called "not for
    me" in Atlas Live is not kept in chat history at all - not the words,
    not the marker - and the conversation around it is kept as usual."""
    w = World()
    try:
        w.log.record_turn(req("what's the weather", cid="conv-live01", prov="voice"),
                          turn=local("Sunny, 14 degrees."))
        turn = dict(local("[not for me]"), side_talk=True)
        out = w.log.record_turn(req("can you pass me the salt", cid="conv-live01", prov="voice"),
                                turn=turn)
        check("a side remark is not recorded, and says why",
              out == {"recorded": False, "why": H.SIDE_TALK_WHY}, out)
        conv = w.log.get("conv-live01")
        texts = [t["text"] for t in conv["turns"]]
        check("...neither the owner's words nor the marker are in the chat",
              "can you pass me the salt" not in texts and "[not for me]" not in texts
              and texts == ["what's the weather", "Sunny, 14 degrees."], texts)
        raw = w.raw()
        check("...nor anywhere on disk", b"salt" not in raw and b"not for me" not in raw)
        out = w.log.record_turn(req("and tomorrow?", cid="conv-live01", prov="voice"),
                                turn=local("Rain."))
        check("the next turn is kept as usual", out.get("recorded"), out)
        got = w.log.live_turn("conv-live01", "can you pass me the salt")
        check("...and the remark counts only as 'temporary' for learning (never a saved fact)",
              got is not None and got.get("provenance") == "temporary", got)
    finally:
        w.done()


def t_rows_cannot_be_moved_between_conversations():
    w = World()
    try:
        w.log.record_turn(req("first secret", cid="conv-aaaaaa"), turn=local("a"))
        w.log.record_turn(req("second secret", cid="conv-bbbbbb"), turn=local("b"))
        import sqlite3
        c = sqlite3.connect(str(w.log.db_path))
        blob = c.execute("SELECT text FROM turns WHERE conversation_id='conv-aaaaaa' AND idx=0"
                         ).fetchone()[0]
        c.execute("UPDATE turns SET text=? WHERE conversation_id='conv-bbbbbb' AND idx=0", (blob,))
        c.commit()
        c.close()
        got = w.log.get("conv-bbbbbb")["turns"][0]["text"]
        check("a row copied into another conversation does not open there",
              got != "first secret" and "could not be opened" in got, got)
    finally:
        w.done()


def t_fail_closed_without_a_key():
    def no_key():
        raise H.KeyUnavailable("there is no Windows Credential Manager on this system")
    w = World(provider=no_key)
    try:
        out = w.log.record_turn(req(SENTENCE), turn=local("x"))
        check("no key: nothing recorded", out["recorded"] is False, out)
        check("no key: not a byte of the sentence anywhere", SENTENCE.encode() not in w.raw())
        st = w.log.status()
        check("no key: status says recording false, and why, in words",
              st["recording"] is False and st["enabled"] is True
              and "Credential Manager" in st["why_not"], st)
        code, body = H.handle_get("/api/history", "")
        check("no key: the list says why rather than failing",
              code == 200 and body["conversations"] == [] and body["why_not"], body)
    finally:
        w.done()


def t_fail_closed_without_cryptography():
    w = World(crypto=False)
    try:
        out = w.log.record_turn(req(SENTENCE), turn=local("x"))
        st = w.log.status()
        check("no cryptography package: nothing recorded", out["recorded"] is False, out)
        check("... and no plain-text fallback on disk", SENTENCE.encode() not in w.raw())
        check("... status names the package and how to install it",
              st["recording"] is False and "cryptography" in st["why_not"]
              and "requirements.txt" in st["why_not"], st)
    finally:
        w.done()


def t_a_replaced_key_is_refused_not_mixed():
    w = World()
    try:
        w.log.record_turn(req("kept under the first key"), turn=local("ok"))
        other = H.ChatLog(w.log.db_path, w.log.settings_path, lambda: bytes(32), clock=w.clock)
        out = other.record_turn(req("under a second key"), turn=local("ok"))
        st = other.status()
        check("a key that does not open the kept history: nothing new recorded",
              out["recorded"] is False, out)
        check("... and status says so, and how to start again",
              "does not open" in st["why_not"] and "delete" in st["why_not"], st)
    finally:
        w.done()



def t_a_key_is_never_made_over_a_history_that_already_holds_something():
    """F1's provider rule (data-integrity audit, 2026-10-28): `get_or_create_key`
    mints ONLY for a brand-new, empty chat history. A history that already holds
    rows whose key is gone fails closed in plain words and writes nothing -
    because a fresh key cannot open it, and putting one in Credential Manager
    would replace the only thing that could ever have opened it.

    `get_existing_key` is the read-only half: it answers None and never writes."""
    import tempfile

    class Store:
        def __init__(self, value=None):
            self.value, self.writes = value, 0

        def read(self):
            return self.value

        def write(self, text):
            self.writes += 1
            self.value = text

    d = Path(tempfile.mkdtemp(prefix="jarvis-key-guard-"))
    db = d / "chat-history.db"
    made = Store()
    # 1. Nothing kept yet: a key may be made, once, and is read back.
    key = H.get_or_create_key(db, store_factory=lambda: made)
    check("a brand-new history (no file): a 32-byte key is made and saved once",
          len(key) == 32 and made.writes == 1 and base64.b64decode(made.value) == key)
    check("... and asking again returns it without writing again",
          H.get_existing_key(store_factory=lambda: made) == key and made.writes == 1)

    # 2. A history that holds rows, with no key: REFUSED, and nothing written.
    log = H.ChatLog(db, d / "chat-history.json", lambda: key)
    out = log.record_turn({"conversation_id": "guard-conv-01", "device": "desktop",
                           "messages": [{"role": "user", "content": "kept"}]},
                          lane="test", turn={"answer": "ok", "finish_reason": "stop"})
    check("the guard history really holds a turn", out.get("recorded") is True, out)
    empty = Store()
    try:
        H.get_or_create_key(db, store_factory=lambda: empty)
        check("an existing history with its key gone is refused", False)
    except H.KeyUnavailable as exc:
        check("an existing history with its key gone is refused, in plain words",
              "no chat history key" in str(exc) and str(db) in str(exc), str(exc))
    check("... and NOTHING was written to Credential Manager", empty.writes == 0
          and empty.value is None, (empty.writes, empty.value))
    check("get_existing_key on that empty store answers None and writes nothing",
          H.get_existing_key(store_factory=lambda: empty) is None and empty.writes == 0)

    # 3. A path that does not exist yet is a brand-new history: a key is allowed.
    fresh2 = d / "fresh2.db"
    fresh_store = Store()
    fresh_key = H.get_or_create_key(fresh2, store_factory=lambda: fresh_store)
    check("a path that does not exist yet is brand-new: a 32-byte key is allowed",
          len(fresh_key) == 32 and fresh_store.writes == 1, fresh_store.writes)


def t_credential_manager_key():
    class Store:
        def __init__(self, value=None, echo=True):
            self.value, self.echo, self.writes = value, echo, 0

        def read(self):
            return self.value

        def write(self, text):
            self.writes += 1
            if self.echo:
                self.value = text

    s = Store()
    key = H.CredentialKey(store_factory=lambda: s)()
    check("first use: a 32-byte key is made, saved once and read back",
          len(key) == 32 and s.writes == 1 and base64.b64decode(s.value) == key)
    check("next use: the same key, nothing written", H.CredentialKey(store_factory=lambda: s)()
          == key and s.writes == 1)
    for name, store in (("a key that does not read back", Store(echo=False)),
                        ("a stored key of the wrong length",
                         Store(base64.b64encode(b"short").decode()))):
        try:
            H.CredentialKey(store_factory=lambda st=store: st)()
            check(f"{name} is refused", False)
        except H.KeyUnavailable as exc:
            check(f"{name} is refused, in words", "key" in str(exc), str(exc))
    check("the key's name in Credential Manager",
          H.KEY_TARGET == "Jarvis Backend/chat history key"
          and H.CredentialKey().target == H.KEY_TARGET)
    try:
        import jarvis_token_store  # noqa: F401
        real = H.CredentialKey()
        try:
            real()
            check("off Windows the real store is not there", sys.platform == "win32")
        except H.KeyUnavailable as exc:
            check("off Windows: KeyUnavailable in words, not a crash",
                  "Credential Manager" in str(exc), str(exc))
    except ImportError:
        skip("jarvis_token_store not importable")


def t_only_the_newest_user_turn():
    w = World()
    try:
        history = [{"role": "user", "content": "old question one", "provenance": "typed"},
                   {"role": "assistant", "content": "old answer one"},
                   {"role": "system", "content": "context the app added"},
                   {"role": "user", "content": "old question two", "provenance": "voice"},
                   {"role": "assistant", "content": "old answer two"}]
        w.log.record_turn(req("the live question", history=history), turn=local("live answer"))
        turns = w.log.get("conv-000001")["turns"]
        check("only the newest user message and its answer are recorded",
              [t["text"] for t in turns] == ["the live question", "live answer"], turns)
        w.log.record_turn(req("next one", history=history + [
            {"role": "user", "content": "the live question", "provenance": "typed"},
            {"role": "assistant", "content": "live answer"}]), turn=local("next answer"))
        turns = w.log.get("conv-000001")["turns"]
        check("re-sent history is never recorded twice; turn numbers run on",
              [t["text"] for t in turns]
              == ["the live question", "live answer", "next one", "next answer"], turns)
    finally:
        w.done()


def t_shared_text_goes_with_its_typed_message():
    w = World()
    try:
        shared = {"role": "user", "content": "a long article from the browser",
                  "provenance": "shared"}
        w.log.record_turn(req("summarise this", history=[shared]), turn=local("Summary."))
        turns = w.log.get("conv-000001")["turns"]
        check("phone Share: the shared message and the typed one are both kept",
              [(t["text"], t.get("provenance")) for t in turns]
              == [("a long article from the browser", "shared"), ("summarise this", "typed"),
                  ("Summary.", None)], turns)
        w.log.record_turn(req("and in one line?", history=[
            shared, {"role": "user", "content": "summarise this", "provenance": "typed"},
            {"role": "assistant", "content": "Summary."}]), turn=local("One line."))
        texts = [t["text"] for t in w.log.get("conv-000001")["turns"]]
        check("next turn: the shared text is not picked up again",
              texts.count("a long article from the browser") == 1, texts)
    finally:
        w.done()


def t_provenance_is_checked_and_unknown_by_default():
    w = World()
    try:
        cases = [("typed", "typed"), ("pasted", "pasted"), ("clipboard", "clipboard"),
                 ("shared", "shared"), ("made-up", "unknown"), (None, "unknown"),
                 ("voice_unverified", "unknown"), (42, "unknown")]
        for i, (sent, want) in enumerate(cases):
            w.log.record_turn(req(f"words {i}", cid=f"conv-prov{i:02d}", prov=sent), turn=None)
            got = w.log.get(f"conv-prov{i:02d}")["turns"][0]["provenance"]
            check(f"provenance {sent!r} is recorded as {want!r}", got == want, got)
        pic = {"role": "user", "provenance": "typed", "content": [
            {"type": "text", "text": "what is this plant?"},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,QUJDREVGR0g="}}]}
        w.log.record_turn({"messages": [pic], "conversation_id": "conv-picture",
                           "device": "phone"}, turn=local("A fern."))
        t = w.log.get("conv-picture")["turns"][0]
        check("a picture turn: the words only, as picture_caption",
              t["text"] == "what is this plant?" and t["provenance"] == "picture_caption", t)
        check("... the picture itself is not stored", b"QUJDREVGR0g" not in w.raw())
    finally:
        w.done()


def t_voice_is_voice_only_when_the_pc_heard_it():
    w = World()
    try:
        w.log.note_transcript("turn the lights off", strictness="strict", model="3dspeaker",
                              mode="owner", source="wake_word")
        w.log.record_turn(req("turn the lights off", cid="conv-voice01", prov="voice"), turn=None)
        w.log.record_turn(req("something else", cid="conv-voice02", prov="voice"), turn=None)
        check("a transcript the PC's speech route made: recorded as voice",
              w.log.get("conv-voice01")["turns"][0]["provenance"] == "voice")
        check("claimed voice the PC never heard: voice_unverified",
              w.log.get("conv-voice02")["turns"][0]["provenance"] == "voice_unverified")
        import sqlite3
        c = sqlite3.connect(str(w.log.db_path))
        facts = c.execute("SELECT voice_check FROM turns WHERE conversation_id='conv-voice01'"
                          ).fetchone()[0]
        c.close()
        check("the voice check's facts are kept with the turn, with how the clip started",
              json.loads(facts) == {"strictness": "strict", "model": "3dspeaker",
                                    "mode": "owner", "source": "wake_word"}, facts)
        live = w.log.live_turn("conv-voice01", "turn the lights off")
        check("...and the live-turn registry has the source too (for automatic learning)",
              live and live["voice_check"]["source"] == "wake_word", live)
        # A speech route that did not say how the clip started: "" (which
        # automatic learning treats as hands-free).
        w.log.note_transcript("lights on please", strictness="very_strict", model="m",
                              mode="owner")
        w.log.record_turn(req("lights on please", cid="conv-voice04", prov="voice"), turn=None)
        live = w.log.live_turn("conv-voice04", "lights on please")
        check("no source said: kept as \"\"", live and live["voice_check"]["source"] == "", live)
        check("only a hash of the transcript is held in memory",
              all(len(h) == 64 for h in w.log._heard) and "turn the lights off"
              not in repr(w.log._heard))
        w.clock.t += H.VOICE_WINDOW + 1
        w.log.record_turn(req("turn the lights off", cid="conv-voice03", prov="voice"), turn=None)
        check("after ten minutes the same words are voice_unverified",
              w.log.get("conv-voice03")["turns"][0]["provenance"] == "voice_unverified")
        code, body = H.handle_get("/api/history", "")
        marks = {c["id"]: c["has_voice"] for c in body["conversations"]}
        check("has_voice marks the conversations with voice", all(marks.values()), marks)
    finally:
        w.done()


def t_answers_kept_only_from_the_local_loop():
    w = World()
    try:
        w.log.record_turn(req("to the cloud", cid="conv-cloud1"), lane="cloud-lane", turn=None)
        w.log.record_turn(req("the app left", cid="conv-gone01"), turn=local("half", gone=True))
        w.log.record_turn(req("ollama failed", cid="conv-fail01"), turn=local("", finish=None))
        for cid, what in (("conv-cloud1", "a cloud answer"), ("conv-gone01", "an answer nobody got"),
                          ("conv-fail01", "a failed answer")):
            turns = w.log.get(cid)["turns"]
            check(f"{what}: the user turn only, answer_kept false",
                  len(turns) == 1 and turns[0]["answer_kept"] is False, turns)
    finally:
        w.done()


def t_taint_from_a_turn_on():
    w = World()
    try:
        w.log.record_turn(req("hello"), turn=local("hi"))
        check("no tool yet: not tainted", w.log.get("conv-000001")["tainted"] is False
              and w.log.tainted_from("conv-000001") is None)
        w.log.record_turn(req("check my email"), turn=local("You have 2.", tools=["email_check"]))
        w.log.record_turn(req("thanks"), turn=local("You're welcome."))
        conv = w.log.get("conv-000001")
        check("a turn where a tool ran is marked read_outside",
              [t.get("read_outside") for t in conv["turns"] if t["role"] == "user"]
              == [False, True, False], conv["turns"])
        check("the conversation is tainted from that turn on",
              conv["tainted"] is True and w.log.tainted_from("conv-000001") == 2,
              w.log.tainted_from("conv-000001"))
        code, body = H.handle_get("/api/history", "")
        check("the list says tainted", body["conversations"][0]["tainted"] is True)
    finally:
        w.done()


def t_a_reading_tool_taints_before_the_turn_is_recorded():
    """Security audit 2026-10-18, I6: the conversation is marked tainted the
    moment a reading tool returns (`note_outside`), not only when a completed
    turn is recorded - so a turn that never finishes cannot leave the next one
    looking clean. Exactly once: an existing mark is never moved."""
    w = World()
    try:
        w.log.record_turn(req("hello"), turn=local("hi"))
        cid = "conv-000001"
        check("nothing read yet: not tainted",
              w.log.conversation_tainted(cid) is False)
        check("note_outside marks it at once",
              w.log.note_outside(cid) is True
              and w.log.conversation_tainted(cid) is True)
        before = w.log.tainted_from(cid)
        w.log.note_outside(cid)
        check("... once: a second call does not move the mark",
              w.log.tainted_from(cid) == before, w.log.tainted_from(cid))
        check("a bad conversation id is refused rather than guessed",
              w.log.note_outside("not a conversation id") is False)
    finally:
        w.done()


# ------------------------------------------ taint across a restart (G1)

EMAIL_ASKED = {"role": "user", "content": "check my email", "provenance": "typed"}
EMAIL_ANSWER = {"role": "assistant", "content": "You have 2 new emails."}
HELLO = {"role": "user", "content": "hello", "provenance": "typed"}
HI = {"role": "assistant", "content": "Hi."}


def _restarted(w):
    """A new ChatLog on the same files and key: what the backend holds after
    a restart. Nothing in memory carries over."""
    log = H.ChatLog(w.dir / "chat-history.db", w.dir / "chat-history.json",
                    lambda: KEY, clock=w.clock)
    H.use(log)
    return log


def t_taint_survives_a_restart():
    """Security review G1 (docs/feasibility-2026-09-26/security.md): the
    taint lived only in memory, so after a restart a conversation that had
    read an email counted as clean - note writes, web searches with saved
    facts and lights without a card stopped asking."""
    w = World()
    try:
        cid = "conv-restart1"
        w.log.record_turn(req("check my email", cid=cid),
                          turn=local("You have 2 new emails.", tools=["email_check"]))
        check("before the restart: tainted", w.log.conversation_tainted(cid))
        log = _restarted(w)
        nxt = req("write that down in my notes", cid=cid, history=[EMAIL_ASKED, EMAIL_ANSWER])
        check("history on: still tainted after a restart (seeded from the database)",
              log.conversation_tainted(cid, nxt["messages"]) is True)
        log.record_turn(nxt, turn=local("Done."))
        third = req("thanks", cid=cid, history=nxt["messages"] + [{"role": "assistant",
                                                                     "content": "Done."}])
        check("... and it stays tainted for the turns after it",
              log.conversation_tainted(cid, third["messages"]) is True)
        entry = log.live_turn(cid, "write that down in my notes")
        check("automatic learning sees the seeded taint too (a card, not a saved fact)",
              entry is not None and entry["tainted"] is True, entry)

        clean = "conv-restart2"
        w.log.record_turn(req("hello", cid=clean), turn=local("Hi."))
        log = _restarted(w)
        check("CONTROL: a conversation the database holds whole, that read nothing, "
              "is still clean after a restart",
              log.conversation_tainted(clean, req("and you?", cid=clean,
                                                  history=[HELLO, HI])["messages"]) is False)
        check("CONTROL: a brand-new conversation after a restart is clean",
              log.conversation_tainted("conv-restart3", req("hi")["messages"]) is False)
    finally:
        w.done()


def t_taint_after_a_restart_with_history_off_or_unreadable():
    w = World()
    try:
        w.log.set_enabled(False)
        cid = "conv-histoff1"
        w.log.record_turn(req("check my email", cid=cid),
                          turn=local("You have 2 new emails.", tools=["email_check"]))
        log = _restarted(w)
        msgs = req("write that down", cid=cid, history=[EMAIL_ASKED, EMAIL_ANSWER])["messages"]
        check("history off: a conversation this backend has not met, with earlier turns, "
              "counts as tainted", log.conversation_tainted(cid, msgs) is True)
        check("... through the module function the agent calls, too",
              H.conversation_tainted("conv-histoff2", msgs) is True)
        check("CONTROL: history off, a new conversation is clean",
              H.conversation_tainted("conv-histoff3", req("hello")["messages"]) is False)

        # A gap: the first turn was said while history was off, the second
        # with it on. The database cannot vouch for the first.
        gap = "conv-gap00001"
        w.log.set_enabled(False)
        w.log.record_turn(req("check my email", cid=gap),
                          turn=local("You have 2 new emails.", tools=["email_check"]))
        w.log.set_enabled(True)
        w.log.record_turn(req("ok", cid=gap, history=[EMAIL_ASKED, EMAIL_ANSWER]),
                          turn=local("Fine."))
        log = _restarted(w)
        msgs = req("note it", cid=gap, history=[EMAIL_ASKED, EMAIL_ANSWER,
                                                {"role": "user", "content": "ok"},
                                                {"role": "assistant", "content": "Fine."}])
        check("a database that is missing earlier turns cannot vouch: tainted",
              log.conversation_tainted(gap, msgs["messages"]) is True)

        (w.dir / "chat-history.db").write_bytes(b"this is not a database" * 100)
        log = _restarted(w)
        check("an unreadable database: tainted",
              log.conversation_tainted("conv-restart2", req("and you?", cid="conv-restart2",
                                       history=[HELLO, HI])["messages"]) is True)
        check("no conversation id and earlier turns: tainted (it cannot be looked up)",
              log.conversation_tainted(None, req("x", history=[HELLO, HI])["messages"]) is True
              and log.conversation_tainted("x", req("x", history=[HELLO, HI])["messages"]))
        check("CONTROL: no conversation id and no earlier turn: clean",
              log.conversation_tainted(None, req("x")["messages"]) is False)
    finally:
        w.done()


def t_taint_seeded_by_record_turn_alone():
    """A turn on a lane with no tool loop never asks conversation_tainted;
    record_turn must seed the taint itself, or the NEXT turn reads clean."""
    w = World()
    try:
        cid = "conv-cloud001"
        w.log.record_turn(req("check my email", cid=cid),
                          turn=local("You have 2 new emails.", tools=["email_check"]))
        log = _restarted(w)
        log.record_turn(req("say hi", cid=cid, history=[EMAIL_ASKED, EMAIL_ANSWER]),
                        lane="cloud", turn=None)
        check("after a restart, a turn recorded without the tool loop keeps the taint",
              log.conversation_tainted(cid, req("now write it down", cid=cid, history=[
                  EMAIL_ASKED, EMAIL_ANSWER, {"role": "user", "content": "say hi"}])["messages"]))
    finally:
        w.done()


def t_a_continued_chat_puts_its_own_typed_and_spoken_words_back():
    """The second chat audit (2026-09-28), finding 2 and the owner's answer:
    after a restart the live-turn registry is empty, so "Continue this chat"
    made every new fact a card for about ten questions. The PC now puts the
    chat's own typed and spoken messages back from its encrypted record."""
    w = World()
    try:
        cid = "conv-rehyd001"
        w.log.note_transcript("turn the lights off", strictness="very_strict", model="m",
                              mode="owner", source="push_to_talk")
        history = []
        for text, prov in (("I live in York", "typed"), ("turn the lights off", "voice"),
                           ("here is an article about Rome", "shared"),
                           ("my card is 4111 1111 1111 1111", "pasted"),
                           ("no mark on this one", None)):
            b = req(text, cid=cid, prov=prov, history=history)
            w.log.record_turn(b, turn=local("Noted."))
            history = b["messages"] + [{"role": "assistant", "content": "Noted."}]
        log = _restarted(w)
        check("after a restart the registry is empty", log.live_turn(cid, "I live in York") is None)
        nxt = req("I like jazz", cid=cid, history=history)
        log.record_turn(nxt, turn=local("Noted."))
        e = log.live_turn(cid, "I live in York")
        check("typed words are back: typed, from the record, not tainted",
              e is not None and e["provenance"] == "typed" and e["tainted"] is False
              and e["from_record"] is True and e["device"] == "phone", e)
        v = log.live_turn(cid, "turn the lights off")
        check("spoken words are back with the voice check's facts",
              v is not None and v["provenance"] == "voice"
              and v["voice_check"]["strictness"] == "very_strict"
              and v["voice_check"]["source"] == "push_to_talk", v)
        for text in ("here is an article about Rome", "my card is 4111 1111 1111 1111",
                     "no mark on this one"):
            check(f"{text[:26]!r} (shared, pasted or unmarked) is NOT put back",
                  log.live_turn(cid, text) is None)
        check("the new question is there as usual", log.live_turn(cid, "I like jazz") is not None)
        # Seq order: old turns come before the new one (taint is read by order).
        check("the old turns are older than the new one",
              e["seq"] < log.live_turn(cid, "I like jazz")["seq"])
        check("live_upto is the newest seq of the chat",
              log.live_upto(cid) == log.live_turn(cid, "I like jazz")["seq"]
              and log.live_upto("conv-nothing1") is None)
        raw = w.raw()
        check("nothing about it wrote plain words to disk", b"York" not in raw)
    finally:
        w.done()


def t_rehydrate_leaves_taint_to_the_record_and_skips_other_kinds():
    w = World()
    try:
        cid = "conv-rehyd002"
        b1 = req("check my email", cid=cid)
        w.log.record_turn(b1, turn=local("Two new.", tools=["email_check"]))
        h = b1["messages"] + [{"role": "assistant", "content": "Two new."}]
        b2 = req("I live in York", cid=cid, history=h)
        w.log.record_turn(b2, turn=local("Noted."))
        h = b2["messages"] + [{"role": "assistant", "content": "Noted."}]
        log = _restarted(w)
        log.record_turn(req("thanks", cid=cid, history=h), turn=local("Welcome."))
        e = log.live_turn(cid, "I live in York")
        check("a chat that read outside text comes back tainted (the record decides)",
              e is not None and e["tainted"] is True, e)
        # A support record, a chatbot record and a comparison are never put back.
        log.record_support("conv-support01", "Groupon refund",
                           [("support_owner", "Please refund order 123", 1_790_000_000.0)])
        log.record_chatbot("conv-chatbot01", "Ask Gemini",
                           [("chatbot_jarvis", "What is the capital of France?", 1_790_000_000.0)])
        log = _restarted(w)
        log.record_turn(req("hello", cid="conv-support01",
                            history=[{"role": "user", "content": "Please refund order 123"}]),
                        turn=local("Hi."))
        check("a support record's words are not put back",
              log.live_turn("conv-support01", "Please refund order 123") is None)
        log.record_turn(req("hello", cid="conv-chatbot01",
                            history=[{"role": "user", "content": "What is the capital of France?"}]),
                        turn=local("Hi."))
        check("a chatbot record's words are not put back",
              log.live_turn("conv-chatbot01", "What is the capital of France?") is None)
    finally:
        w.done()


def t_rehydrate_needs_the_record_and_never_raises():
    w = World()
    try:
        cid = "conv-rehyd003"
        w.log.record_turn(req("I live in York", cid=cid), turn=local("Noted."))
        hist = [{"role": "user", "content": "I live in York", "provenance": "typed"},
                {"role": "assistant", "content": "Noted."}]
        # Wrong key: the record cannot be opened, nothing comes back, no error.
        log = H.ChatLog(w.dir / "chat-history.db", w.dir / "chat-history.json",
                        lambda: b"\x07" * 32, clock=w.clock)
        H.use(log)
        try:
            log.record_turn(req("I like jazz", cid=cid, history=hist), turn=local("Ok."))
        except Exception as exc:                        # pragma: no cover
            check("a record that cannot be opened is not an error here", False, repr(exc))
        check("a record that cannot be opened brings nothing back",
              log.live_turn(cid, "I live in York") is None)
        # History off: the record is still there and still readable.
        log = _restarted(w)
        log.set_enabled(False)
        log.record_turn(req("I like jazz", cid=cid, history=hist), turn=local("Ok."))
        check("history off: the words already kept still come back",
              log.live_turn(cid, "I live in York") is not None)
        # A conversation that is not in the record at all.
        log = _restarted(w)
        log.record_turn(req("hello", cid="conv-brandnew1"), turn=local("Hi."))
        check("a new conversation brings nothing back and costs nothing",
              log.live_upto("conv-brandnew1") is not None and len(log._live) == 1)
    finally:
        w.done()


def t_rehydrate_is_bounded():
    w = World()
    try:
        cid = "conv-rehyd004"
        history = []
        for n in range(H.REHYDRATE_MAX + 15):
            b = req(f"fact number {n}", cid=cid, history=history[-4:])
            w.log.record_turn(b, turn=local("Ok."))
            history = b["messages"] + [{"role": "assistant", "content": "Ok."}]
        log = _restarted(w)
        log.record_turn(req("one more", cid=cid, history=history[-4:]), turn=local("Ok."))
        mine = [k for k in log._live if k[0] == cid]
        check("at most REHYDRATE_MAX old turns come back, plus the new one",
              len(mine) == H.REHYDRATE_MAX + 1, len(mine))
        check("the newest of the old ones are the ones that come back",
              log.live_turn(cid, f"fact number {H.REHYDRATE_MAX + 14}") is not None
              and log.live_turn(cid, "fact number 0") is None)
        check("the registry stays bounded", len(log._live) <= H.LIVE_MAX)
    finally:
        w.done()


def t_a_hush_is_kept_in_the_record_and_comes_back_with_the_turns():
    w = World()
    try:
        cid = "conv-hush0001"
        h = []
        for text in ("My sister is called Priya", "I live in York"):
            b = req(text, cid=cid, history=h)
            w.log.record_turn(b, turn=local("Ok."))
            h = b["messages"] + [{"role": "assistant", "content": "Ok."}]
        w.log.note_hush(cid, erased=False)
        b = req("I like jazz", cid=cid, history=h)          # said after the Forget
        w.log.record_turn(b, turn=local("Ok."))
        h = b["messages"] + [{"role": "assistant", "content": "Ok."}]
        w.log.note_hush("conv-nothere1", erased=True)        # not in the record: nothing kept
        with closing(w.log._connect()) as c:
            rows = c.execute("SELECT k FROM meta WHERE k LIKE 'hush:%'").fetchall()
        check("one hush row for the chat that is in the record, none for the one that is not",
              [r[0] for r in rows] == ["hush:" + cid], rows)
        log = _restarted(w)
        log.record_turn(req("and cooking", cid=cid, history=h), turn=local("Ok."))
        floor = log.hush_floor(cid)
        old = log.live_turn(cid, "I live in York")
        after = log.live_turn(cid, "I like jazz")
        check("the floor is the newest turn said before the Forget",
              floor is not None and floor["seq"] == old["seq"] and floor["erased"] is False, floor)
        check("a turn said after the Forget is above the floor",
              after["seq"] > floor["seq"])
        log.note_hush(cid, erased=True)
        log = _restarted(w)
        log.record_turn(req("and cooking", cid=cid, history=h), turn=local("Ok."))
        check("an Erase is remembered as an Erase, and a later Forget does not undo it",
              log.hush_floor(cid)["erased"] is True)
        check("the module functions reach the same log",
              H.hush_floor(cid)["erased"] is True and H.live_upto(cid) is not None)
        # Deleted with the chat, and put back with it by Undo.
        held = log.take_out([cid])
        with closing(log._connect()) as c:
            gone = c.execute("SELECT COUNT(*) FROM meta WHERE k=?", ("hush:" + cid,)).fetchone()[0]
        check("Forget a time frame's take_out removes the hush with the chat", gone == 0)
        log.put_back(held)
        with closing(log._connect()) as c:
            back = c.execute("SELECT COUNT(*) FROM meta WHERE k=?", ("hush:" + cid,)).fetchone()[0]
        check("Undo puts it back with the chat", back == 1)
    finally:
        w.done()


def t_taint_survives_live_max_eviction():
    """More than LIVE_MAX newer tainted conversations used to push an old
    one's taint out, and it then read clean."""
    w = World()
    try:
        w.log.set_enabled(False)          # no database to fall back on
        old = "conv-oldest01"
        w.log.record_turn(req("check my email", cid=old),
                          turn=local("You have 2 new emails.", tools=["email_check"]))
        for i in range(H.LIVE_MAX + 5):
            w.log.record_turn(req("check my email", cid=f"conv-other-{i:04d}"),
                              turn=local("Two.", tools=["email_check"]))
        msgs = req("write it down", cid=old, history=[EMAIL_ASKED, EMAIL_ANSWER])["messages"]
        check("an old tainted conversation pushed out of memory is still tainted",
              w.log.conversation_tainted(old, msgs) is True)
        check("the memory stays bounded", len(w.log._seen) <= H.LIVE_MAX
              and len(w.log._taint) <= H.LIVE_MAX and len(w.log._live) <= H.LIVE_MAX)
    finally:
        w.done()


def t_the_agent_fails_closed_when_the_log_breaks():
    import jarvis_agent as AG
    real = H.conversation_tainted

    def broken(*_a, **_k):
        raise RuntimeError("boom")

    H.conversation_tainted = broken
    try:
        check("the tool loop: an error with earlier turns means tainted",
              AG._conversation_tainted("conv-x0000001", [HELLO, HI, HELLO]) is True)
        check("CONTROL: an error on a first message is still clean",
              AG._conversation_tainted("conv-x0000001", [HELLO]) is False)
    finally:
        H.conversation_tainted = real
    w = World()
    try:
        w.log.record_turn(req("check my email", cid="conv-agent001"),
                          turn=local("You have 2 new emails.", tools=["email_check"]))
        _restarted(w)
        watch = AG._TurnWatch(None, req("write it down", cid="conv-agent001",
                                        history=[EMAIL_ASKED, EMAIL_ANSWER]))
        check("after a restart the tool loop's watch is tainted, so a note write asks",
              watch.tainted is True and watch.note_needs_a_person() == AG.NOTE_AFTER_READING,
              (watch.tainted, watch.note_needs_a_person()))
    finally:
        w.done()


def t_off_records_nothing():
    w = World()
    try:
        w.log.set_enabled(False)
        out = w.log.record_turn(req(SENTENCE), turn=local("x"))
        check("history off: nothing recorded", out["recorded"] is False
              and SENTENCE.encode() not in w.raw(), out)
        st = w.log.status()
        check("history off: status says so", st["enabled"] is False and st["recording"] is False
              and st["why_not"] == "Chat history is off.", st)
        (w.dir / "chat-history.json").write_text("{nope", encoding="utf-8")
        st = w.log.status()
        check("a damaged settings file: off, and why",
              st["enabled"] is False and "damaged" in st["why_not"], st)
    finally:
        w.done()


def t_paging_skips_nothing_in_the_same_second():
    """Three conversations updated within one second, one per page: every
    one of them is reached by "Load older" (the audit's case: page 2 came
    back empty and two conversations were never shown)."""
    w = World()
    try:
        for i, frac in enumerate((0.2, 0.5, 0.9)):
            w.clock.t = 1000 + frac
            w.log.record_turn(req(f"q {i}", cid=f"conv-same{i:02d}"), turn=local("a"))
        seen, before = [], None
        for _ in range(6):
            q = "limit=1" + (f"&before={before}" if before is not None else "")
            code, body = H.handle_get("/api/history", q)
            rows = body["conversations"]
            if not rows:
                break
            seen += [r["id"] for r in rows]
            before = body["conversations"][-1]["updated"]
        check("all three are reached, none skipped, none twice", sorted(seen) ==
              ["conv-same00", "conv-same01", "conv-same02"], seen)
        code, body = H.handle_get("/api/history", "limit=1")
        check("a page never splits a second: all three come on the first page",
              len(body["conversations"]) == 3, body)
    finally:
        w.done()


def t_list_paging_and_conversation_routes():
    w = World()
    try:
        for i in range(5):
            w.clock.t += 60
            w.log.record_turn(req(f"question {i}\nsecond line", cid=f"conv-page{i:02d}",
                                  device=("desktop", "hud", "phone", "watch", "phone")[i]),
                              turn=local(f"answer {i}"))
        code, body = H.handle_get("/api/history", "limit=2")
        ids = [c["id"] for c in body["conversations"]]
        check("newest first, limit honoured", code == 200 and ids == ["conv-page04", "conv-page03"],
              ids)
        first = body["conversations"][0]
        check("a list row: title (first line), when, turns, device",
              first["title"] == "question 4" and first["turns"] == 2
              and first["device"] == "phone" and first["started"] <= first["updated"], first)
        code, body = H.handle_get("/api/history", f"limit=2&before={body['conversations'][-1]['updated']}")
        check("before= pages on to older ones",
              [c["id"] for c in body["conversations"]] == ["conv-page02", "conv-page01"], body)
        code, body = H.handle_get("/api/history", "limit=all&before=soon")
        check("a bad limit or before is ignored, not an error",
              code == 200 and len(body["conversations"]) == 5, code)
        code, body = H.handle_get("/api/history", "limit=100000")
        check("limit is capped", code == 200 and len(body["conversations"]) == 5)
        check("a device name that is not one of the three is 'unknown'",
              w.log.get("conv-page03") and H.handle_get("/api/history", "")[1]["conversations"][1]
              ["device"] == "unknown")
        code, body = H.handle_get("/api/history/conversation", "id=conv-page01")
        check("one conversation", code == 200 and body["turns"][1]["text"] == "answer 1", body)
        check("user turns carry provenance and read_outside; answers do not",
              set(body["turns"][0]) >= {"role", "text", "at", "provenance", "read_outside"}
              and set(body["turns"][1]) == {"idx", "role", "text", "at"}, body["turns"])
        # "Continue this chat" warns when new messages will not be kept (the
        # owner, 2026-09-29): the conversation says whether history is keeping
        # them, with the list's own words for it.
        check("a conversation says history is on and recording",
              body.get("history") == {"enabled": True, "recording": True, "why_not": ""},
              body.get("history"))
        w.log.set_enabled(False)
        code, off = H.handle_get("/api/history/conversation", "id=conv-page01")
        check("with history off it still reads, and says new messages are not kept",
              code == 200 and off["turns"][1]["text"] == "answer 1"
              and off["history"]["enabled"] is False and off["history"]["recording"] is False
              and off["history"]["why_not"], off.get("history"))
        w.log.set_enabled(True)
        code, _ = H.handle_get("/api/history/conversation", "id=conv-nothere")
        check("an unknown conversation: 404", code == 404)
        code, _ = H.handle_get("/api/history/conversation", "id=../../etc")
        check("a malformed id: 400", code == 400)
    finally:
        w.done()


def t_untagged_requests_are_grouped():
    w = World()
    try:
        w.log.record_turn({"messages": [{"role": "user", "content": "from an old app"}]},
                          turn=local("hi"))
        w.log.record_turn({"messages": [{"role": "user", "content": "again"}],
                           "conversation_id": "bad id!", "device": "phone"}, turn=local("hi"))
        rows = H.handle_get("/api/history", "")[1]["conversations"]
        check("no conversation id: kept per app and per day, not lost",
              sorted(r["id"][:15] for r in rows) == ["untagged-phone-", "untagged-unknow"], rows)
    finally:
        w.done()


def t_delete_one_and_no_delete_all():
    w = World()
    try:
        w.log.record_turn(req(SENTENCE, cid="conv-delete1"), turn=local("ok"))
        w.log.record_turn(req("keep me", cid="conv-keep001"), turn=local("ok"))
        import sqlite3
        c = sqlite3.connect(str(w.log.db_path))
        blob = bytes(c.execute("SELECT text FROM turns WHERE conversation_id='conv-delete1'"
                               " AND idx=0").fetchone()[0])
        c.close()
        code, out = H.handle_post("/api/history/delete", {"id": "conv-delete1"})
        check("delete one: 200 ok", code == 200 and out == {"ok": True}, out)
        check("it is gone; the other stays", w.log.get("conv-delete1") is None
              and w.log.get("conv-keep001") is not None)
        check("its bytes are not left in the file's free pages", blob not in w.raw())
        code, _ = H.handle_post("/api/history/delete", {"id": "conv-delete1"})
        check("deleting it again: 404", code == 404)
        for bad in ({"ids": ["conv-keep001"]}, {"id": ["conv-keep001"]}, {"all": True}, {},
                    {"id": "conv-keep001", "also": "x"}):
            code, _ = H.handle_post("/api/history/delete", bad)
            check(f"no bulk or odd delete ({bad!r}): 400", code == 400)
        check("nothing else was deleted", w.log.get("conv-keep001") is not None)
    finally:
        w.done()


def t_archiving_one_chat_hides_it_and_unarchive_brings_it_back():
    """Archive (the owner, 2026-10-29: "make sure i can archive and delete
    chats (with a confirm step)"; JARVIS-API section 18.3): one reversible
    local flag, no card and no confirm step. The ordinary list is only the
    chats NOT archived; `?archived=1` is the second list, and the two are
    never mixed. Unarchive is the same route with `false`."""
    w = World()
    try:
        w.log.record_turn(req(SENTENCE, cid="conv-arch001"), turn=local("kept"))
        w.clock.t += 60
        w.log.record_turn(req("the other one", cid="conv-arch002"), turn=local("kept"))
        before = {c["id"]: c for c in H.handle_get("/api/history", "")[1]["conversations"]}
        check("before archiving both chats are in the ordinary list",
              sorted(before) == ["conv-arch001", "conv-arch002"], sorted(before))
        check("every row carries `archived` as a JSON boolean, false by default",
              all(c["archived"] is False for c in before.values()), str(before))
        check("the archive is empty before anything is put away",
              H.handle_get("/api/history", "archived=1")[1]["conversations"] == [])
        old_updated = before["conv-arch001"]["updated"]
        code, out = H.handle_post("/api/history/archive",
                                  {"id": "conv-arch001", "archived": True})
        check("POST /api/history/archive answers 200", code == 200, str((code, out)))
        check("its reply is exactly {ok, id, archived}",
              out == {"ok": True, "id": "conv-arch001", "archived": True}, str(out))
        code, body = H.handle_get("/api/history", "")
        check("the archived chat is gone from the ordinary list",
              [c["id"] for c in body["conversations"]] == ["conv-arch002"],
              str([c["id"] for c in body["conversations"]]))
        code, body = H.handle_get("/api/history", "archived=1")
        check("?archived=1 lists it, and only it",
              [c["id"] for c in body["conversations"]] == ["conv-arch001"],
              str([c["id"] for c in body["conversations"]]))
        check("its row there says archived: true",
              body["conversations"][0]["archived"] is True, str(body["conversations"]))
        check("?archived=true is the same list",
              [c["id"] for c in H.handle_get("/api/history", "archived=true")[1]
               ["conversations"]] == ["conv-arch001"])
        check("?archived=0 is the ordinary list",
              [c["id"] for c in H.handle_get("/api/history", "archived=0")[1]
               ["conversations"]] == ["conv-arch002"])
        check("a nonsense ?archived= is ignored, like kind and tag",
              [c["id"] for c in H.handle_get("/api/history", "archived=maybe")[1]
               ["conversations"]] == ["conv-arch002"])
        conv = H.handle_get("/api/history/conversation", "id=conv-arch001")[1]
        check("opening the archived chat says archived: true", conv["archived"] is True)
        check("... and its words are still there: archiving deletes nothing",
              conv["turns"][0]["text"] == SENTENCE, str(conv["turns"]))
        # It composes with the existing filters: one archived chat, tagged.
        tag = next(t for t in w.log.tags()["tags"] if t["name"] == "Work")["id"]
        H.handle_post("/api/history/tag", {"id": "conv-arch001", "tag_id": tag})
        check("?archived=1 composes with ?tag=",
              [c["id"] for c in H.handle_get("/api/history", f"archived=1&tag={tag}")[1]
               ["conversations"]] == ["conv-arch001"])
        check("... and the ordinary list with the same tag does not show it",
              H.handle_get("/api/history", f"tag={tag}")[1]["conversations"] == [])
        H.handle_post("/api/history/archive", {"id": "conv-arch002", "archived": True})
        code, body = H.handle_get("/api/history", "archived=1&limit=1")
        check("?archived=1 composes with ?limit= (newest archived first)",
              [c["id"] for c in body["conversations"]] == ["conv-arch002"]
              and body["conversations"][0]["archived"] is True,
              str([c["id"] for c in body["conversations"]]))
        code, body = H.handle_get(
            "/api/history", f"archived=1&limit=1&before={body['conversations'][-1]['updated']}")
        check("... and with ?before= (the older archived chat comes next)",
              [c["id"] for c in body["conversations"]] == ["conv-arch001"],
              str([c["id"] for c in body["conversations"]]))
        H.handle_post("/api/history/archive", {"id": "conv-arch002", "archived": False})
        code, out = H.handle_post("/api/history/archive",
                                  {"id": "conv-arch001", "archived": False})
        check("Unarchive is the same route with false, and answers 200",
              code == 200 and out == {"ok": True, "id": "conv-arch001",
                                      "archived": False}, str((code, out)))
        rows = [c["id"] for c in H.handle_get("/api/history", "")[1]["conversations"]]
        check("both are back in the ordinary list, in their old order",
              rows == ["conv-arch002", "conv-arch001"], rows)
        check("... and the archive is empty again",
              H.handle_get("/api/history", "archived=1")[1]["conversations"] == [])
        check("unarchiving did not move its `updated` (putting away is not an edit)",
              H.handle_get("/api/history", "")[1]["conversations"][1]["updated"]
              == old_updated, f"{old_updated} -> "
                            f"{H.handle_get('/api/history', '')[1]['conversations'][1]['updated']}")
        # The archive survives a restart because it is a column in the file.
        H.handle_post("/api/history/archive", {"id": "conv-arch001", "archived": True})
        again = H.ChatLog(w.log.db_path, w.log.settings_path, lambda: KEY, clock=w.clock)
        archived = [c["id"] for c in again.list(archived=True)["conversations"]]
        ordinary = [c["id"] for c in again.list()["conversations"]]
        check("a NEW ChatLog on the same file reads the archive back (restart)",
              archived == ["conv-arch001"] and ordinary == ["conv-arch002"],
              f"archived={archived}, ordinary={ordinary}")
        # The phone's Archived view sends its own filters WITH archived=1 and
        # expects the PC to AND them: one archived Live session, and ?kind=
        # narrows the archive rather than being ignored.
        w.clock.t += 60
        # Atlas Live marks the MESSAGE it sends (`live: true`), not the body:
        # that is what makes the conversation kind "live".
        w.log.record_turn({"conversation_id": "conv-archlive", "device": "hud",
                           "messages": [{"role": "user", "content": "a live session",
                                         "provenance": "voice", "live": True}]},
                          lane="t", turn=local("ok"))
        check("a Live session to put away",
              H.handle_post("/api/history/archive",
                            {"id": "conv-archlive", "archived": True})[0] == 200)
        code, body = H.handle_get("/api/history", "archived=1&kind=live")
        check("?archived=1 composes with ?kind=live",
              [c["id"] for c in body["conversations"]] == ["conv-archlive"],
              str([c["id"] for c in body["conversations"]]))
        code, body = H.handle_get("/api/history", "archived=1&kind=chat")
        check("... and ?kind=chat in the archive does not show the Live session",
              [c["id"] for c in body["conversations"]] == ["conv-arch001"],
              str([c["id"] for c in body["conversations"]]))
    finally:
        w.done()


def t_the_archive_exact_refusals_and_metadata_only():
    """The archive route's contract (section 18.3): 400 for a body that is not
    exactly {"id", "archived"} or an id/flag of the wrong type, 404 for a
    well-formed id that names no chat - and nothing written by any refusal.
    The flag is a number in the conversations table, never a word; the raw
    file holds no title text; archiving twice keeps the first moment."""
    w = World()
    try:
        w.log.record_turn(req("my sister Priya is visiting on Sunday",
                              cid="conv-arch-meta"), turn=local("ok"))
        cases = [
            ("a body that is not an object", "not an object", 400),
            ("a missing `archived`", {"id": "conv-arch-meta"}, 400),
            ("a missing `id`", {"archived": True}, 400),
            ("an extra key", {"id": "conv-arch-meta", "archived": True, "why": "because"},
             400),
            ("`archived` as a string", {"id": "conv-arch-meta", "archived": "yes"}, 400),
            ("`archived` as 1 (an int, not a JSON boolean)",
             {"id": "conv-arch-meta", "archived": 1}, 400),
            ("`archived` as null", {"id": "conv-arch-meta", "archived": None}, 400),
            ("an id that is not a string", {"id": 12345678, "archived": True}, 400),
            ("an empty id", {"id": "", "archived": True}, 400),
            ("an id longer than 128 characters", {"id": "x" * 129, "archived": True}, 400),
            # A well-formed string that names no chat is a 404, never a 400.
            ("a chat that is not there", {"id": "conv-zzzz", "archived": True}, 404),
            ("a path, taken as an id", {"id": "../etc/passwd", "archived": True}, 404),
            ("the cap's own length, naming no chat", {"id": "x" * 128, "archived": True},
             404),
        ]
        for label, body, want in cases:
            code, out = H.handle_post("/api/history/archive", body)
            check(f"refused: {label} -> {want}",
                  code == want and out.get("ok") is False
                  and out.get("error") == ("bad_request" if want == 400 else "not_found")
                  and out.get("message"), str((code, out)))
        check("none of the refusals archived anything",
              [c["id"] for c in H.handle_get("/api/history", "")[1]["conversations"]]
              == ["conv-arch-meta"])
        check("... and none of them invented a chat (no ghost row)",
              H.handle_get("/api/history", "archived=1")[1]["conversations"] == [])
        check("archiving it for real answers 200",
              H.handle_post("/api/history/archive",
                            {"id": "conv-arch-meta", "archived": True})[0] == 200)
        with closing(sqlite3.connect(str(w.log.db_path))) as c:
            cols = {r[1] for r in c.execute("PRAGMA table_info(conversations)")}
            stored = c.execute("SELECT archived_at FROM conversations WHERE id=?",
                               ("conv-arch-meta",)).fetchone()
        check("the table has the plain `archived_at` column", "archived_at" in cols, cols)
        check("... and archiving writes a number there, not a word",
              stored is not None and isinstance(stored[0], (int, float)) and stored[0] > 0,
              str(stored))
        first = stored[0]
        w.clock.t += 300
        H.handle_post("/api/history/archive", {"id": "conv-arch-meta", "archived": True})
        with closing(sqlite3.connect(str(w.log.db_path))) as c:
            again = c.execute("SELECT archived_at FROM conversations WHERE id=?",
                              ("conv-arch-meta",)).fetchone()[0]
        check("archiving twice keeps the FIRST moment it was archived", again == first,
              f"{first} then {again}")
        raw = w.raw()
        check("the raw history file holds no title text (the flag stores no words)",
              b"Priya" not in raw)
        # While App lock / "Hide memory lists and chat history" is on, the route
        # answers the SAME 423 for every id, so a locked PC is not an existence
        # oracle - exactly the pin route's rule.
        try:
            import jarvis_private_view as pv
        except Exception:
            skip("jarvis_private_view is not importable here")
            return
        H.use(w.log)
        was = pv.state()
        try:
            pv.note_state(app_locked=True)
            here = H.handle_post("/api/history/archive",
                                 {"id": "conv-arch-meta", "archived": False})
            there = H.handle_post("/api/history/archive",
                                  {"id": "conv-zzzz", "archived": True})
            check("while locked, archiving a chat that exists answers 423",
                  here[0] == 423 and here[1].get("error") == "locked", str(here))
            check("... and an id that does not exist answers the SAME 423",
                  there[0] == 423 and there[1] == here[1], str(there))
            code, out = H.handle_get("/api/history", "archived=1")
            check("... and the archived list withholds its rows too",
                  out.get("hidden") is True and out.get("conversations") == [], str(out)[:160])
        finally:
            pv.note_state(app_locked=was.get("app_locked"),
                          hide_memory_lists=was.get("hide_memory_lists"))
        check("with the lock off again, the archive is intact (nothing was written)",
              [c["id"] for c in H.handle_get("/api/history", "archived=1")[1]
               ["conversations"]] == ["conv-arch-meta"])
    finally:
        w.done()


def t_an_old_history_file_is_given_the_archived_column():
    """A history kept before archiving existed is migrated in place: the plain
    `archived_at` column is added on the first use, every chat it already
    holds reads `archived: false`, and it takes an archive straight away."""
    w = World()
    try:
        w.log.record_turn(req("what is on my list today", cid="conv-oldarch"),
                          turn=local("ok"))
        check("the fixture chat exists before the migration",
              [c["id"] for c in H.handle_get("/api/history", "")[1]["conversations"]]
              == ["conv-oldarch"])
        # A history kept before archiving: the same file, with the column
        # dropped. SQLite can drop a column since 3.35; if it cannot, the test
        # says so instead of pretending.
        try:
            with closing(sqlite3.connect(str(w.log.db_path))) as c:
                with c:
                    c.execute("ALTER TABLE conversations DROP COLUMN archived_at")
        except sqlite3.OperationalError as exc:
            skip(f"this SQLite cannot DROP COLUMN ({exc})")
            return
        check("the file really has no `archived_at` column now", "archived_at" not in {
            r[1] for r in sqlite3.connect(str(w.log.db_path)).execute(
                "PRAGMA table_info(conversations)")})
        old = H.ChatLog(w.log.db_path, w.log.settings_path, lambda: KEY, clock=w.clock)
        H.use(old)
        rows = H.handle_get("/api/history", "")[1]["conversations"]
        check("the migrated file still lists its chat", [c["id"] for c in rows]
              == ["conv-oldarch"], str(rows))
        check("... and that chat reads archived: false rather than failing",
              rows[0]["archived"] is False, str(rows[0]))
        code, out = H.handle_post("/api/history/archive",
                                  {"id": "conv-oldarch", "archived": True})
        check("the migrated file takes an archive", code == 200
              and out["archived"] is True, str((code, out)))
        check("... and the column is really there now", "archived_at" in {
            r[1] for r in sqlite3.connect(str(w.log.db_path)).execute(
                "PRAGMA table_info(conversations)")})
    finally:
        w.done()


def t_archive_leaves_pin_tag_delete_and_search_alone():
    """Archiving composes with what was already there: pin, tag and delete
    still act on an archived chat, search still finds its words (it is kept,
    not deleted), and a fork of it is NOT archived - a fork is a new chat the
    owner just made and must show in the list."""
    w = World()
    try:
        w.log.record_turn(req("the dentist is on Tuesday", cid="conv-mix0001"),
                          turn=local("ok"))
        w.clock.t += 60
        w.log.record_turn(req("the sea otter floats", cid="conv-mix0002"),
                          turn=local("ok"))
        check("a chat to put away",
              H.handle_post("/api/history/archive",
                            {"id": "conv-mix0001", "archived": True})[0] == 200)
        code, out = H.handle_post("/api/history/pin",
                                  {"id": "conv-mix0001", "pinned": True})
        check("pin still works on an archived chat",
              code == 200 and out["pinned"] is True, str((code, out)))
        tag = next(t for t in w.log.tags()["tags"] if t["name"] == "Work")["id"]
        code, out = H.handle_post("/api/history/tag",
                                  {"id": "conv-mix0001", "tag_id": tag})
        check("tag still works on an archived chat",
              code == 200 and out["tag_id"] == tag, str((code, out)))
        row = H.handle_get("/api/history", "archived=1")[1]["conversations"][0]
        check("the archived row carries the pin and the tag too",
              row["id"] == "conv-mix0001" and row["pinned"] is True
              and row["tag_id"] == tag and row["archived"] is True, str(row))
        found = w.log.search("dentist", limit=10)
        check("search still finds an archived chat (it is kept, not deleted)",
              found["conversations"] and found["conversations"][0]["id"] == "conv-mix0001"
              and found["conversations"][0]["archived"] is True,
              str(found["conversations"]))
        code, out = H.handle_post("/api/history/fork",
                                  {"id": "conv-mix0001", "upto": 1})
        check("a fork of an archived chat is made", code == 200, str((code, out)))
        if code == 200:
            rows = {c["id"]: c for c in H.handle_get("/api/history", "")[1]
                    ["conversations"]}
            check("... and the fork is NOT archived (a new chat shows in the list)",
                  rows[out["id"]]["archived"] is False, str(rows.get(out["id"])))
        code, out = H.handle_post("/api/history/delete", {"id": "conv-mix0001"})
        check("delete still deletes an archived chat",
              code == 200 and out == {"ok": True}, str((code, out)))
        check("... and it is gone from both lists",
              H.handle_get("/api/history", "archived=1")[1]["conversations"] == []
              and "conv-mix0001" not in [c["id"] for c in
                                         H.handle_get("/api/history", "")[1]
                                         ["conversations"]])
    finally:
        w.done()


def t_keep_days_sweep():
    w = World()
    try:
        w.log.record_turn(req("very old", cid="conv-old0001"), turn=local("x"))
        w.clock.t += 40 * 86400
        w.log.record_turn(req("recent", cid="conv-new0001"), turn=local("x"))
        code, out = H.request_settings({"keep_days": 30}, log=w.log)
        check("keep_days 30: 200, and the reply says one was deleted",
              code == 200 and out["deleted"] == 1 and out["keep_days"] == 30
              and "1 conversation was deleted" in out["message"], out)
        check("the old conversation is gone, the recent one stays",
              w.log.get("conv-old0001") is None and w.log.get("conv-new0001") is not None)
        w.clock.t += 31 * 86400
        w.log.list()
        check("once a day, the sweep runs again by itself", w.log.get("conv-new0001") is None)
        for bad in (7, "30", True, None, -1):
            code, _ = H.request_settings({"keep_days": bad}, log=w.log)
            check(f"keep_days {bad!r}: 400", code == 400)
        code, out = H.request_settings({"keep_days": 0}, log=w.log)
        check("keep_days 0 (keep until deleted)", code == 200 and out["keep_days"] == 0
              and "until you delete" in out["message"], out)
        fresh = H.ChatLog(w.log.db_path, w.log.settings_path, lambda: KEY, clock=w.clock)
        H.request_settings({"keep_days": 90}, log=w.log)
        fresh.record_turn(req("x", cid="conv-start01"), turn=None)
        w.clock.t += 100 * 86400
        again = H.ChatLog(w.log.db_path, w.log.settings_path, lambda: KEY, clock=w.clock)
        again.list()
        check("on start (first use), expired conversations are deleted",
              again.get("conv-start01") is None)
    finally:
        w.done()


def t_the_tag_suggesters_quiet_window_is_the_settings_files_number():
    """How long a kept chat must have been quiet before the overnight tag
    suggester may read it is [chat] tag_suggest_quiet_minutes in
    jarvis-framework.toml - 30 minutes is the default, not the only number -
    and a value that is missing, unreadable or nonsense falls back to 30."""
    real = H.fw

    class Settings:
        """A stand-in jarvis_framework holding just the [chat] table."""

        def __init__(self, cfg):
            self.cfg = cfg

        def load_framework(self):
            return self.cfg

    w = World()
    try:
        w.log.record_turn(req(SENTENCE), lane="qwen3:8b", turn=local("Noted."))
        at = w.clock.t
        H.fw = Settings({})
        check("no [chat] key at all: a chat quiet for 29 minutes is not read yet",
              w.log.suggest_candidates(now=at + 29 * 60)["chats"] == [])
        check("... and 30 minutes (the default window) is quiet enough",
              [c["id"] for c in w.log.suggest_candidates(now=at + 30 * 60 + 1)["chats"]]
              == ["conv-000001"])
        H.fw = Settings({"chat": {"tag_suggest_quiet_minutes": 5}})
        check("[chat] tag_suggest_quiet_minutes = 5 is used: 6 quiet minutes is enough",
              len(w.log.suggest_candidates(now=at + 6 * 60)["chats"]) == 1
              and w.log.suggest_candidates(now=at + 4 * 60)["chats"] == [])
        H.fw = Settings({"chat": {"tag_suggest_quiet_minutes": 0}})
        check("0 means no waiting at all: the chat is old enough at once",
              len(w.log.suggest_candidates(now=at + 1)["chats"]) == 1)
        for bad in ("lots", "", None, -5):
            H.fw = Settings({"chat": {"tag_suggest_quiet_minutes": bad}})
            check(f"[chat] tag_suggest_quiet_minutes = {bad!r} -> the default 30 minutes",
                  w.log.suggest_candidates(now=at + 5 * 60)["chats"] == []
                  and len(w.log.suggest_candidates(now=at + 31 * 60)["chats"]) == 1)
    finally:
        H.fw = real
        w.done()


# ------------------------------------------------------ the switch and card

class V:
    def __init__(self, outcome, tier="ask"):
        self.outcome, self.tier = outcome, tier
        self.allowed = outcome == "approved"
        self.reason = outcome


class Card:
    def __init__(self, world, verdict=None, tier="ask"):
        self.w, self.verdict, self.tier = world, verdict or V("approved"), tier
        self.cards, self.later = [], []

    def gate(self, action, detail, prompt):
        self.cards.append((action, detail, prompt))
        return self.verdict

    def req(self, body):
        return H.request_settings(body, gate=self.gate, tier_of=lambda a: self.tier,
                                  spawn=self.later.append, log=self.w.log)

    def run(self):
        for fn in list(self.later):
            fn()
        self.later.clear()


def t_off_is_instant_on_asks():
    w = World()
    try:
        c = Card(w)
        code, out = c.req({"enabled": False})
        check("OFF: 200 at once, no card, the owner's words",
              code == 200 and not c.later and out["enabled"] is False
              and out["message"] == H.OFF_TEXT, out)
        code, out = c.req({"enabled": True})
        check("ON: 202 waiting, nothing changed yet",
              code == 202 and out["waiting"] is True and out["enabled"] is False
              and w.log.settings()["enabled"] is False, out)
        check("status shows the waiting card", w.log.status()["waiting"] is True)
        c.run()
        action, detail, prompt = c.cards[0]
        check("the card: history_enable, stays on this PC, the agreed words",
              action == "history_enable" and detail["leaves_this_pc"] is False
              and "Turn chat history back on?" in prompt and "encrypted" in prompt
              and "Nothing leaves this PC." in prompt, c.cards)
        check("approved: history is on", w.log.settings()["enabled"] is True
              and H.state()["last"]["outcome"] == "enabled")
        code, out = c.req({"enabled": True})
        check("ON while already on: 200, no second card", code == 200 and not c.later, out)
    finally:
        w.done()


def t_no_yes_changes_nothing():
    for outcome in ("denied", "timed_out", "refused"):
        w = World()
        try:
            w.log.set_enabled(False)
            c = Card(w, V(outcome))
            c.req({"enabled": True})
            c.run()
            check(f"{outcome}: history stays off", w.log.settings()["enabled"] is False
                  and H.state()["last"]["outcome"] == outcome, H.state())
        finally:
            w.done()
    w = World()
    try:
        w.log.set_enabled(False)
        c = Card(w, V("approved", tier="auto"))
        c.req({"enabled": True})
        c.run()
        check("a gate that answered at tier auto is not a person saying yes",
              w.log.settings()["enabled"] is False and H.state()["last"]["outcome"] == "refused")
    finally:
        w.done()


def t_the_toml_cannot_make_it_automatic():
    for tier in ("auto", "notify", "never", "unreadable (KeyError)"):
        w = World()
        try:
            w.log.set_enabled(False)
            c = Card(w, tier=tier)
            code, out = c.req({"enabled": True})
            check(f"tier {tier!r}: 503, no card, still off",
                  code == 503 and not c.later and w.log.settings()["enabled"] is False
                  and "must be 'ask'" in out["error"], out)
        finally:
            w.done()
    toml = (HERE / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8")
    check('the shipped settings file has history_enable = "ask"',
          '\nhistory_enable            = "ask"\n' in toml)


def t_off_while_waiting_withdraws_it():
    w = World()
    try:
        w.log.set_enabled(False)
        c = Card(w)
        c.req({"enabled": True})
        code, out = c.req({"enabled": False})
        c.run()
        check("turned off while the card waited: the approval does not turn it on",
              code == 200 and w.log.settings()["enabled"] is False
              and H.state()["last"]["outcome"] == "withdrawn", H.state())
    finally:
        w.done()


def t_off_pressed_while_an_approved_card_writes_wins():
    """Red team R5 (2026-09-24): OFF landing between the approved card's
    "was it withdrawn?" check and its set_enabled(True) was answered "off" -
    and then the card turned chat history back on."""
    import threading as _th
    w = World()
    try:
        w.log.set_enabled(False)
        entered, release = _th.Event(), _th.Event()
        real = w.log.set_enabled

        def slow(on):
            if on:
                entered.set()
                release.wait(2)
            return real(on)

        w.log.set_enabled = slow
        c = Card(w)
        c.req({"enabled": True})
        card = _th.Thread(target=c.run)
        card.start()
        entered.wait(2)
        off = []
        t = _th.Thread(target=lambda: off.append(c.req({"enabled": False})))
        t.start()
        t.join(0.3)
        early = bool(off)
        release.set()
        card.join(2)
        t.join(2)
        check("OFF waits for the card's write, then chat history is OFF",
              off and off[0][0] == 200 and w.log.settings()["enabled"] is False and not early,
              (off, w.log.settings(), early))
    finally:
        w.done()


def t_audit_fixes_2026_09_24():
    """The chat history audit's findings, each reproduced before the fix."""
    # 1. Two requests on first use: one key, the one Credential Manager kept.
    import threading as _th
    import time as _time

    class SlowStore:
        def __init__(self):
            self.value, self.lock = None, _th.Lock()

        def read(self):
            _time.sleep(0.05)
            return self.value

        def write(self, text):
            self.value = text

    store = SlowStore()
    d = Path(tempfile.mkdtemp(prefix="jarvis-history-race-"))
    try:
        log = H.ChatLog(d / "h.db", d / "h.json", H.CredentialKey(store_factory=lambda: store))
        errs = []

        def use():
            try:
                log._cipher()
            except Exception as exc:
                errs.append(exc)
        ts = [_th.Thread(target=use) for _ in range(2)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        again = H.ChatLog(d / "h.db", d / "h.json", H.CredentialKey(store_factory=lambda: store))
        check("two requests on first use: no error, and after a restart the history opens",
              not errs and again._recording()[0] is not None, (errs, again._recording()[1]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    # 2. ON, OFF, ON: a fresh card, and OFF shows nothing waiting.
    w = World()
    try:
        w.log.set_enabled(False)
        c = Card(w)
        c.req({"enabled": True})
        c.req({"enabled": False})
        check("after OFF nothing is shown as waiting", H.state()["waiting"] is False)
        code, out = c.req({"enabled": True})
        check("a second ON raises its own card", code == 202 and len(c.later) == 2
              and "already waiting" not in out["message"], out)
        c.later[1]()
        c.later[0]()
        check("the new card turns history on; the old one changes nothing shown",
              w.log.settings()["enabled"] is True and H.state()["last"]["outcome"] == "enabled",
              H.state())
    finally:
        w.done()
    # 3. Words sent with a picture keep a less-trusted tag.
    w = World()
    try:
        pic = [{"type": "text", "text": "what is this email"},
               {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}}]
        for i, prov in enumerate(("pasted", "clipboard", "shared", None, "typed", "voice")):
            body = req("x", cid=f"conv-pic{i:03d}", prov=prov)
            body["messages"][-1]["content"] = pic
            w.log.record_turn(body)
        got = [w.log.get(f"conv-pic{i:03d}")["turns"][0]["provenance"] for i in range(6)]
        check("pasted/clipboard/shared keep their tag, missing is unknown, typed/voice -> caption",
              got == ["pasted", "clipboard", "shared", "unknown", "picture_caption",
                      "picture_caption"], got)
    finally:
        w.done()
    # 4. One real transcript verifies ONE voice turn.
    w = World()
    try:
        w.log.note_transcript("turn the lights off", strictness="very_strict",
                              model="m", mode="owner")
        w.log.record_turn(req("turn the lights off", cid="conv-voice01", prov="voice"))
        w.log.record_turn(req("turn the lights off", cid="conv-voice02", prov="voice",
                              device="hud"))
        a = w.log.get("conv-voice01")["turns"][0]["provenance"]
        b = w.log.get("conv-voice02")["turns"][0]["provenance"]
        check("the first claim is voice, a second claim of the same words is not",
              (a, b) == ("voice", "voice_unverified"), (a, b))
    finally:
        w.done()
    # 5. An id with a trailing newline is not a conversation id.
    check("a trailing newline is refused", H._CID.fullmatch("abcdefgh\n") is None
          and H._CID.fullmatch("abcdefgh") is not None)


def t_one_card_at_a_time_and_bad_input():
    w = World()
    try:
        w.log.set_enabled(False)
        c = Card(w)
        c.req({"enabled": True})
        code, out = c.req({"enabled": True})
        check("a second ON while one waits: no second card",
              code == 202 and len(c.later) == 1 and "already waiting" in out["message"], out)
        for bad in ({"enabled": "yes"}, {"enabled": 1}, {"enabled": None}, {},
                    {"enabled": False, "keep_days": 30}, {"delete_all": True}, [], "on"):
            code, _ = c.req(bad)
            check(f"{bad!r}: 400", code == 400)
    finally:
        w.done()


# ------------------------------------------------- run_local_turn's new fields

def t_run_local_turn_says_what_it_answered_and_ran():
    import jarvis_agent as AG
    real_rec, real_pub = AG._record_chain, AG._publish_step
    real_calc = AG.TOOLS["calculator"].execute
    AG._record_chain = lambda steps: None
    AG._publish_step = lambda step: None
    AG.TOOLS["calculator"].execute = lambda args, state, **kw: {"ok": True, "value": 4}

    def allow(*_a, **_k):
        return types.SimpleNamespace(allowed=True, reason="approved", outcome="approved",
                                     tier="auto")

    def scripted(responses):
        it = iter(responses)
        return lambda url, payload: next(it)

    try:
        plain = AG.run_local_turn(
            [{"role": "user", "content": "hello"}], "m", ollama_url="http://127.0.0.1:1",
            stream_out=lambda b: None, gate_check=allow, context_length=4096,
            post=scripted([{"choices": [{"message": {"role": "assistant", "content": "hi there"},
                                         "finish_reason": "stop"}]}]))
        check("run_local_turn returns the answer it sent, and no tools",
              plain.get("answer") == "hi there" and plain.get("tools_ran") == [], plain)
        tool = AG.run_local_turn(
            [{"role": "user", "content": "what is 2+2"}], "m", ollama_url="http://127.0.0.1:1",
            stream_out=lambda b: None, gate_check=allow, context_length=4096,
            post=scripted([
                {"choices": [{"message": {"role": "assistant", "tool_calls": [
                    {"id": "1", "function": {"name": "calculator",
                                             "arguments": json.dumps({"expression": "2+2"})}}]}}]},
                {"choices": [{"message": {"role": "assistant", "content": "It's 4."},
                              "finish_reason": "stop"}]}]))
        check("... and names a tool that ran", tool.get("tools_ran") == ["calculator"]
              and tool.get("answer") == "It's 4.", tool)
    finally:
        AG._record_chain, AG._publish_step = real_rec, real_pub
        AG.TOOLS["calculator"].execute = real_calc


# ------------------------------------------------------------- the patch

def _stack_texts():
    import _stack
    hud, log = _stack.stand_in("jarvis_hud.py")
    gate, glog = _stack.stand_in("jarvis_gate.py")
    return _stack, hud, log, gate, glog


def t_the_patch():
    """chat-history.patch, applied as apply-patches.ps1 applies the whole
    stack."""
    _stack, hud, log, gate, glog = _stack_texts()
    names = [str(p).replace("\\", "/").split("/")[-1] for p in _stack.order()]
    # After voice-flow.patch too: this patch adds its read routes straight
    # after voice-flow's /api/voice/moment block.
    check("chat-history.patch comes after learning-asks and voice-flow in apply-patches.ps1's order",
          "chat-history.patch" in names
          and names.index("chat-history.patch") > names.index("learning-asks.patch")
          and names.index("chat-history.patch") > names.index("voice-flow.patch"), names[-3:])
    check("the whole stack builds", hud is not None and gate is not None,
          "\n".join((log or []) + (glog or []))[-500:])
    if hud is None or gate is None:
        return
    check("every chat-history hunk found its context in the stack (none made up)",
          not any("chat-history" in l for l in log + glog), [l for l in log + glog
                                                               if "chat-history" in l])

    # The helper: lifted and run.
    lines = hud.splitlines()
    fields = next(l for l in lines if l.startswith("_CHAT_CLIENT_FIELDS = "))
    ns: dict = {}
    exec(fields + "\n" + _stack.function_text(hud, "_chat_client_fields_off"), ns)
    off = ns["_chat_client_fields_off"]
    msgs = [{"role": "user", "content": "hi", "provenance": "voice", "origin": "owner"},
            {"role": "assistant", "content": "yo"}, "odd"]
    got = off(msgs)
    check("provenance comes off every message; origin and content stay",
          got == [{"role": "user", "content": "hi", "origin": "owner"},
                  {"role": "assistant", "content": "yo"}, "odd"], got)
    check("... on a copy: the request as it arrived is untouched",
          msgs[0]["provenance"] == "voice")

    # _open(): the lines between building the request and sending it, run.
    frag = _stack.fragment_with(hud, 'body = dict(payload); body["model"] = lane')
    a = next(i for i, l in enumerate(frag) if 'body = dict(payload); body["model"] = lane' in l)
    b = next(i for i, l in enumerate(frag) if "return urllib.request.urlopen(" in l)
    snippet = textwrap.dedent("\n".join(frag[a:b]))
    for lane, where in (("qwen3:8b", "local"), ("cloud-lane", "cloud")):
        env = dict(ns, lane=lane, local_model="qwen3:8b",
                   payload={"model": "x", "stream": True, "conversation_id": "conv-000001",
                            "device": "phone",
                            "messages": [{"role": "user", "content": "q1", "provenance": "typed"},
                                         {"role": "assistant", "content": "a1"},
                                         {"role": "user", "content": "q2",
                                          "provenance": "voice"}]})
        exec(snippet, env)
        sent = json.dumps(env["body"])
        check(f"_open, {where} lane: no provenance, conversation_id or device is sent",
              "provenance" not in sent and "conversation_id" not in sent
              and "device" not in sent, sent)
        check(f"_open, {where} lane: the payload shared by every hop is not changed",
              env["payload"]["messages"][2].get("provenance") == "voice")
    check("... and a cloud lane still gets the newest question only (cloud-one-turn)",
          env["body"]["messages"] == [{"role": "user", "content": "q2"}], env["body"])

    # Before the local answering loop.
    frag = "\n".join(_stack.fragment_with(hud, "lane = decision.lane") or [])
    check("messages are cleaned before the local loop, and the turn's clock starts",
          "        messages = _chat_client_fields_off(messages)\n"
          "        _history = {\"turn\": None, \"at\": time.time()}" in frag
          and frag.index("_chat_client_fields_off(messages)") < frag.index("_degrade_hops ="))
    frag = "\n".join(_stack.fragment_with(hud, "_turn = jarvis_agent.run_local_turn(") or [])
    check("the local loop's result is kept for the record",
          '_turn = _turn or {}\n' in frag and '_history["turn"] = _turn' in frag
          and frag.index("_turn = _turn or {}") < frag.index('_history["turn"] = _turn')
          < frag.index("except (BrokenPipeError"))

    # The `finally`: run, with stand-ins for everything it touches.
    frag = _stack.fragment_with(hud, "jarvis_chat_log.record_turn(")
    a = next(i for i, l in enumerate(frag) if l.strip() == '_activity("idle")')
    b = max(i for i, l in enumerate(frag) if l.strip() == "pass") + 1
    snippet = textwrap.dedent("\n".join(frag[a:b]))
    body = {"messages": [{"role": "user", "content": "hi", "provenance": "typed",
                          "origin": "owner"}], "conversation_id": "conv-000001",
            "device": "phone"}
    for broken in (False, True):
        offered, recorded = [], []
        stub = types.ModuleType("jarvis_chat_log")

        def rec(b, **kw):
            if broken:
                raise RuntimeError("disk full")
            recorded.append((b, kw))
        stub.record_turn = rec
        real = sys.modules.get("jarvis_chat_log")
        sys.modules["jarvis_chat_log"] = stub
        try:
            # games-temporary.patch: the snippet calls _temporary_chat(body)
            # now, not body.get("temporary") directly - the real module
            # always has that name in scope; this isolated fragment needs
            # it in `env` too.
            env = {"_activity": lambda *a: None, "MEMORY": True, "jarvis_side_memory": False,
                   "LEARNER": types.SimpleNamespace(
                       offer=lambda m, origin="unknown", **kw: offered.append((m, origin))),
                   "_temporary_chat": lambda b: isinstance(b, dict) and b.get("temporary") is True,
                   "_private": False,
                   "body": body, "route_header": {"lane": "qwen3:8b"}, "lane": "qwen3:8b",
                   "_history": {"turn": {"answer": "hello"}, "at": 5.0}}
            try:
                exec(snippet, env)
                raised = None
            except Exception as exc:
                raised = exc
        finally:
            if real is None:
                sys.modules.pop("jarvis_chat_log", None)
            else:
                sys.modules["jarvis_chat_log"] = real
        if broken:
            check("a history that fails is never the reason a turn fails", raised is None,
                  repr(raised))
            continue
        check("the learner still gets the ORIGINAL messages (origin and provenance on them)",
              offered == [(body["messages"], "owner")], offered)
        check("the record gets the request as it arrived, the lane, the turn and its start",
              recorded == [(body, {"lane": "qwen3:8b", "turn": {"answer": "hello"}, "at": 5.0})],
              recorded)
    # auto-learn.patch (later in the order) moves the learner AFTER the
    # record: record_turn also writes the live-turn registry that automatic
    # learning checks each turn against. Each is still in its own try.
    check("record_turn and the learner are each in their own try, the record first",
          "\n".join(frag).index("record_turn(") < "\n".join(frag).index("LEARNER.offer("))

    # The routes.
    get_i = hud.find('if path in ("/api/history", "/api/history/conversation",')
    post_i = hud.find('if route in ("/api/history/delete", "/api/history/settings",')
    check("GET /api/history and /api/history/conversation are routed", get_i >= 0)
    check("POST /api/history/delete and /api/history/settings are routed", post_i >= 0)
    for name, at, call in (("GET", get_i, "jarvis_chat_log.handle_get("),
                           ("POST", post_i, "jarvis_chat_log.handle_post(route, body)")):
        block = hud[hud.rfind("\n", 0, at) + 1:hud.find("\n\n", at)]
        try:
            compile("def f(self, path, route):\n" + block, "<patched block>", "exec")
            check(f"the {name} route block compiles", True)
        except SyntaxError as exc:
            check(f"the {name} route block compiles", False, str(exc))
        check(f"{name}: token and origin first, a missing module is a 503 in words",
              block.index("_origin_ok(self)") < block.index("_token_ok(self)")
              < block.index("import jarvis_chat_log")
              and "return self._send(503, _NO_CHAT_LOG)" in block and call in block, block)
    check("the 503 says what is missing and how to fix it",
          "chat history is not installed on this PC" in hud
          and "apply-patches.ps1 does this" in hud)

    # jarvis_gate.py: the approval notice's words.
    risk = next((l for l in gate.splitlines() if l.strip().startswith('"history_enable":')), "")
    check("jarvis_gate.py: history_enable is local and reversible in the notice table",
          risk.strip().startswith('"history_enable": ("yes", "local",'), risk)


def t_the_patch_applies_forwards_and_backwards():
    git = shutil.which("git")
    if not git:
        return skip("git is not installed")
    import _stack
    order = _stack.order()
    before = order[:order.index("chat-history.patch")]
    upto = order[:order.index("chat-history.patch") + 1]
    d = Path(tempfile.mkdtemp(prefix="jarvis-history-patch-"))
    try:
        for target in ("jarvis_hud.py", "jarvis_gate.py"):
            text, log = _stack.stand_in(target, before)
            check(f"{target}: the stack before chat-history.patch builds", text is not None)
            if text is None:
                return
            (d / target).write_text(text, encoding="utf-8", newline="\n")
        (d / "p.patch").write_bytes((HERE / "chat-history.patch").read_bytes()
                                    .replace(b"\r\n", b"\n"))
        for extra in (["--check"], [], ["--check", "--reverse"], ["--reverse"], []):
            r = subprocess.run([git, "apply", *extra, "p.patch"], cwd=d, capture_output=True,
                               text=True)
            check(f"git apply {' '.join(extra) or '(forwards)'} chat-history.patch",
                  r.returncode == 0, r.stderr.strip())
        full, _ = _stack.stand_in("jarvis_gate.py", upto)
        check("forwards gives the stack's own text",
              (d / "jarvis_gate.py").read_text(encoding="utf-8") == full)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_listed_where_it_must_be():
    import _where
    ps1 = (HERE.parent / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8")
    check("shipped by apply-patches.ps1 and in _where.SHIPPED",
          "'jarvis_chat_log.py'" in ps1 and "jarvis_chat_log.py" in _where.SHIPPED)
    reqs = (HERE / "requirements.txt").read_text(encoding="utf-8")
    check("cryptography is in requirements.txt", "\ncryptography " in reqs)
    go = (HERE / "gate-outcome.patch").read_text(encoding="utf-8")
    check("a no on the history card proposes no memory (gate-outcome.patch)",
          '+    "history_enable",' in go)


def t_deleting_a_conversation_scrubs_its_words_from_receipts():
    """Audit DATA D5: an erased conversation must not reappear from a receipt.

    The chat store reads the conversation's own user words with its key before
    deleting the rows, then hands them to jarvis_receipts.purge_words. This
    drives the real delete() and the real receipts store."""
    import jarvis_receipts as R2
    scratch = Path(tempfile.mkdtemp(prefix="jarvis-history-receipts-"))
    saved = os.environ.get("JARVIS_RECEIPTS_DB")
    os.environ["JARVIS_RECEIPTS_DB"] = str(scratch / "receipts.db")
    w = None
    try:
        w = World()
        w.log.record_turn(req(SENTENCE), lane="qwen3:8b", turn=local("I will remember that."))
        rid = R2.record("note_write", "saved: " + SENTENCE,
                        before={"text": SENTENCE}, after={"text": SENTENCE})
        removed = w.log.delete("conv-000001")
        with closing(sqlite3.connect(os.environ["JARVIS_RECEIPTS_DB"])) as con:
            row = con.execute(
                "SELECT summary, before_snapshot_json FROM action_receipts"
                " WHERE receipt_id=?", (rid,)).fetchone()
        check("the conversation really is deleted", removed and w.log.get("conv-000001") is None)
        check("the receipt no longer holds one word of the erased conversation",
              row is not None and SENTENCE not in (row[0] or "")
              and SENTENCE not in (row[1] or ""), row)
        check("... it holds the fixed marker instead, never a hash",
              row is not None and R2.FORGOTTEN in ((row[0] or "") + (row[1] or "")), row)
    finally:
        if w is not None:
            w.done()
        if saved is None:
            os.environ.pop("JARVIS_RECEIPTS_DB", None)
        else:
            os.environ["JARVIS_RECEIPTS_DB"] = saved
        shutil.rmtree(scratch, ignore_errors=True)


def _receipt_row(db: Path, rid: str):
    with closing(sqlite3.connect(str(db))) as con:
        return con.execute("SELECT summary, before_snapshot_json, after_snapshot_json"
                           " FROM action_receipts WHERE receipt_id=?", (rid,)).fetchone()


def _with_scratch_receipts(fn):
    """Run `fn(receipts_db_path)` with jarvis_receipts pointed at a scratch file.

    The receipts store would otherwise use the config folder's real receipts.db
    - and a scrub is a WRITE (data-integrity audit F2)."""
    import jarvis_receipts as R2
    scratch = Path(tempfile.mkdtemp(prefix="jarvis-history-receipts-"))
    saved = os.environ.get("JARVIS_RECEIPTS_DB")
    os.environ["JARVIS_RECEIPTS_DB"] = str(scratch / "receipts.db")
    try:
        return fn(scratch / "receipts.db", R2)
    finally:
        if saved is None:
            os.environ.pop("JARVIS_RECEIPTS_DB", None)
        else:
            os.environ["JARVIS_RECEIPTS_DB"] = saved
        shutil.rmtree(scratch, ignore_errors=True)


def t_retention_deleting_a_conversation_also_scrubs_its_receipts():
    """F2 (data-integrity audit, 2026-10-28): a conversation the RETENTION
    sweep expires is deleted exactly like a hand delete, so its words must
    leave the receipts store too. `sweep()` went straight to `_drop()` and the
    receipts purge never heard about it."""
    def run(db, R2):
        w = World()
        try:
            w.log.record_turn(req(SENTENCE, cid="conv-old0001"),
                              lane="qwen3:8b", turn=local("Noted."))
            rid = R2.record("note_write", "saved: " + SENTENCE,
                            before={"text": SENTENCE}, after={"text": SENTENCE})
            w.clock.t += 40 * 86400
            code, out = H.request_settings({"keep_days": 30}, log=w.log)
            row = _receipt_row(db, rid)
            check("F2: the retention sweep really deleted the conversation",
                  code == 200 and out["deleted"] == 1
                  and w.log.get("conv-old0001") is None, out)
            check("F2: the receipt no longer holds a word of the expired conversation",
                  row is not None and SENTENCE not in (row[0] or "")
                  and SENTENCE not in (row[1] or "") and SENTENCE not in (row[2] or ""), row)
            check("F2: ... it holds the fixed marker instead",
                  row is not None and R2.FORGOTTEN in "".join(str(v or "") for v in row), row)
            # the sweep's own path (no setting change) does it too
            w.log.record_turn(req(SENTENCE + " again", cid="conv-old0002"),
                              lane="qwen3:8b", turn=local("Noted."))
            rid2 = R2.record("note_write", "saved: " + SENTENCE + " again",
                             before={"text": SENTENCE + " again"})
            w.clock.t += 40 * 86400
            check("F2: the daily sweep (no setting change) deletes it",
                  w.log.sweep() == 1 and w.log.get("conv-old0002") is None)
            row2 = _receipt_row(db, rid2)
            check("F2: ... and scrubs its words too",
                  row2 is not None and SENTENCE + " again" not in "".join(str(v or "") for v in row2),
                  row2)
        finally:
            w.done()
    _with_scratch_receipts(run)


def t_more_than_two_hundred_turns_are_all_scrubbed():
    """F2: the 200-turn cap is gone.

    A long conversation's later user turns used to be skipped by the receipts
    purge (`ORDER BY idx LIMIT 200`), so a receipt quoting something said at
    turn 240 survived the delete that was supposed to forget it."""
    def run(db, R2):
        w = World()
        try:
            marker = "the two hundred and fortieth thing"
            for i in range(240):
                text = marker if i == 239 else f"filler turn {i}"
                w.log.record_turn(req(text, cid="conv-long001"), turn=local("ok"))
            rid = R2.record("note_write", "saved: " + marker, before={"text": marker})
            check("the marker really is in the receipt before the delete",
                  marker in (_receipt_row(db, rid)[0] or ""))
            removed = w.log.delete("conv-long001")
            row = _receipt_row(db, rid)
            check("a 240-turn conversation is deleted as usual", removed is True)
            check("F2: a word from AFTER turn 200 is scrubbed too - no cap on the purge",
                  row is not None and marker not in (row[0] or "")
                  and R2.FORGOTTEN in (row[0] or ""), row)
        finally:
            w.done()
    _with_scratch_receipts(run)


def t_a_forget_range_purges_receipts_when_the_undo_expires():
    """F2: "Forget a time frame" holds the chats for the 10-minute Undo, so the
    receipts scrub waits for the expiry - and then it must happen."""
    def run(db, R2):
        w = World()
        try:
            w.log.record_turn(req(SENTENCE, cid="conv-frame01"),
                              lane="qwen3:8b", turn=local("Noted."))
            rid = R2.record("note_write", "saved: " + SENTENCE, before={"text": SENTENCE})
            held = w.log.take_out(["conv-frame01"])
            check("the chat is taken out for the Undo", bool(held) and w.log.get("conv-frame01") is None)
            check("... and its words are STILL in the receipt while the Undo is live "
                  "(a purge cannot be undone)",
                  SENTENCE in (_receipt_row(db, rid)[0] or ""))
            n = w.log.purge_held_receipts(held)
            row = _receipt_row(db, rid)
            check("F2: when the Undo expires, the held chats' words are scrubbed",
                  n == 1 and row is not None and SENTENCE not in (row[0] or "")
                  and R2.FORGOTTEN in (row[0] or ""), (n, row))
            # an Undo that is TAKEN puts the chat back with its receipts intact
            w.log.record_turn(req(SENTENCE, cid="conv-frame02"),
                              lane="qwen3:8b", turn=local("Noted."))
            rid2 = R2.record("note_write", "saved: " + SENTENCE, before={"text": SENTENCE})
            held2 = w.log.take_out(["conv-frame02"])
            back = w.log.put_back(held2)
            check("an Undo that is taken puts the conversation back",
                  back["restored"] == ["conv-frame02"], back)
            check("... and never touched the receipts (nothing had been scrubbed yet)",
                  SENTENCE in (_receipt_row(db, rid2)[0] or ""), _receipt_row(db, rid2))
        finally:
            w.done()
    _with_scratch_receipts(run)


def t_keep_days_sweeps_before_it_saves_the_window():
    """F5 (data-integrity audit, 2026-10-28): the sweep runs FIRST and the
    window is saved after.

    Before this, `set_keep_days` saved the window and then swept, so a sweep
    that raised left the new window saved while the caller answered "could not
    save the setting" - false, and it hid that the window had changed."""
    w = World()
    try:
        t0 = w.clock.t
        w.log.record_turn(req("very old", cid="conv-old0001"), turn=local("x"))
        w.clock.t = t0 + 40 * 86400
        w.log.record_turn(req("recent", cid="conv-new0001"), turn=local("x"))
        calls = []
        real_sweep, real_save = w.log.sweep, w.log._save_settings

        def spy_sweep(keep_days=None):
            calls.append(("sweep", keep_days))
            return real_sweep(keep_days)

        def spy_save(**kw):
            calls.append(("save", kw.get("keep_days")))
            return real_save(**kw)
        w.log.sweep, w.log._save_settings = spy_sweep, spy_save
        try:
            code, out = H.request_settings({"keep_days": 30}, log=w.log)
        finally:
            w.log.sweep, w.log._save_settings = real_sweep, real_save
        check("F5: the sweep for the NEW window runs before the window is saved",
              calls == [("sweep", 30), ("save", 30)], calls)
        check("F5: ... and the reply still says what was deleted",
              code == 200 and out["deleted"] == 1 and out["keep_days"] == 30, out)
        check("F5: ... the old conversation gone, the recent one kept",
              w.log.get("conv-old0001") is None and w.log.get("conv-new0001") is not None)

        # (2) A sweep that fails: NOTHING is saved, and the answer says the
        # deletion failed rather than the setting.
        w.log.record_turn(req("one more", cid="conv-mid0003"), turn=local("x"))

        def broken_sweep(keep_days=None):
            raise RuntimeError("the disk went away")
        w.log.sweep = broken_sweep
        try:
            code, out = H.request_settings({"keep_days": 90}, log=w.log)
        finally:
            w.log.sweep = real_sweep
        said = str(out.get("error") or "")
        check("F5: a failed sweep is a 500 whose words are about the DELETION",
              code == 500 and "could not be deleted" in said, out)
        check("F5: ... it says the window was NOT saved (true: it was not)",
              "NOT saved" in said and "could not save the setting" not in said, said)
        check("F5: ... and the window really is unchanged",
              w.log.settings()["keep_days"] == 30, w.log.settings())
        check("F5: ... and the conversation that was not deleted is still there",
              w.log.get("conv-mid0003") is not None)

        # (3) A save that fails AFTER a successful sweep says exactly that.
        w.clock.t = t0 + 80 * 86400           # conv-new0001 and conv-mid0003 are now 40 days old

        def broken_save(**kw):
            raise OSError("the settings file is read-only")
        w.log._save_settings = broken_save
        try:
            code, out = H.request_settings({"keep_days": 30}, log=w.log)
        finally:
            w.log._save_settings = real_save
        said = str(out.get("error") or "")
        check("F5: a save that fails after the sweep does NOT claim nothing happened",
              code == 500 and "could not be saved" in said
              and "2 conversations were already deleted" in said, out)
        check("F5: ... and it does not say 'could not save the setting'",
              "could not save the setting" not in said, said)
        check("F5: ... and the deletion it reports really happened",
              out.get("deleted") == 2 and w.log.get("conv-new0001") is None
              and w.log.get("conv-mid0003") is None, out)
        check("... and the window still in force is the OLD one (the save failed)",
              w.log.settings()["keep_days"] == 30, w.log.settings())
    finally:
        w.done()


def t_an_attached_files_body_is_never_stored():
    """An attached file is never written down (2026-10-30 review finding 1).

    docs/JARVIS-API.md section 163 says a file attached to a chat is read on
    this PC and kept nowhere. That is enforced in THIS module - record_turn
    takes the `attachment` field off a copy of the request before anything
    reads a message (strip_attachment_fields) - so it holds whatever a caller
    passes, not only for the HUD's current body. This proves it on the row that
    is really written and on the bytes that are really on disk.
    """
    secret = "The access code for the shed is 4417-QUARTZ"
    raw = b"%PDF-1.4\n" + secret.encode("utf-8") + b"\n%%EOF\n"
    att = {"name": "tenancy-notes.pdf", "mime": "application/pdf", "size": len(raw),
           "data": base64.b64encode(raw).decode("ascii")}
    w = World()
    try:
        body = req("what does this say?", cid="conv-attach01")
        body["messages"][-1]["attachment"] = att
        body["has_file"] = True
        out = w.log.record_turn(body, lane="qwen3:8b",
                                turn=local("It is the tenancy agreement."))
        check("the turn is recorded, so the checks below mean something",
              out.get("recorded"), out)
        conv = w.log.get("conv-attach01")
        texts = [t["text"] for t in conv["turns"]]
        check("the stored row is the owner's own words",
              texts == ["what does this say?", "It is the tenancy agreement."], texts)
        check("... and holds no part of the file's body", not any(secret in t for t in texts))
        check("... nor the file's name", not any("tenancy-notes.pdf" in t for t in texts))
        rawdb = w.raw()
        check("nothing on disk holds the file's words", secret.encode() not in rawdb)
        check("... nor its base64", att["data"].encode() not in rawdb)
        check("... nor its name", b"tenancy-notes.pdf" not in rawdb)
        check("... and the caller's request was not edited in place",
              "attachment" in body["messages"][-1], list(body["messages"][-1]))
        check("the helper's own contract: the field is gone from a COPY",
              "attachment" not in H.strip_attachment_fields([dict(body["messages"][-1])])[0])
        # A re-sent EARLIER turn carrying one is stripped before the taint /
        # live-registry walks see it, and never becomes a row of its own.
        body2 = req("and the second page?", cid="conv-attach01",
                    history=[{"role": "user", "content": "old question", "attachment": att},
                             {"role": "assistant", "content": "old answer"}])
        out2 = w.log.record_turn(body2, lane="qwen3:8b")
        check("a later turn in the same chat is recorded as usual", out2.get("recorded"), out2)
        texts2 = [t["text"] for t in w.log.get("conv-attach01")["turns"]]
        check("... and no row anywhere holds the file's body",
              not any(secret in t for t in texts2), texts2)
    finally:
        w.done()



def t_own_tools_do_not_mark_outside_text():
    """Field test 2026-12-18, finding 6: in Atlas Live, "put milk on my
    shopping list" and a timer were followed by "start a new project called
    garden redesign", and that raised a card saying Atlas had read an email,
    a file, a web page or a note. The timer and the list add answer with this
    PC's own sentence, so they are on jarvis_agent's _NOT_READING list, and
    the turn summary's `tools_read` (not `tools_ran`) is what marks a
    conversation as having read outside text."""
    import jarvis_agent as AG
    check("every scheduler write tool is not a read",
          AG.SCHEDULE_WRITE_TOOLS <= AG._NOT_READING,
          sorted(AG.SCHEDULE_WRITE_TOOLS - AG._NOT_READING))
    check("... but coming_up, which reads stored text back, still is",
          "coming_up" not in AG._NOT_READING)
    w = World()
    try:
        own = dict(local("Added milk to your shopping list.", tools=("todo_add", "set_timer")),
                   tools_read=[])
        w.log.record_turn(req("put milk on my shopping list", cid="conv-own001", prov="voice"),
                          turn=own)
        check("a timer and a list add leave the conversation clean",
              not w.log.conversation_tainted("conv-own001"))
        page = dict(local("The page says hello.", tools=("read_web_page",)),
                    tools_read=["read_web_page"])
        w.log.record_turn(req("read that page", cid="conv-own002", prov="voice"), turn=page)
        check("a reading tool still marks it", w.log.conversation_tainted("conv-own002"))
        w.log.record_turn(req("read that page", cid="conv-own003", prov="voice"),
                          turn=local("Done.", tools=("set_timer",)))
        check("a summary without tools_read counts every tool that ran, as before",
              w.log.conversation_tainted("conv-own003"))
    finally:
        w.done()

def t_the_agent_finds_the_conversation_of_a_copied_request():
    import jarvis_chat_log as CL
    cid = "11111111-2222-3333-4444-555555555555"
    msgs = [{"role": "user", "content": "set a timer", "provenance": "typed"}]
    CL.note_request({"conversation_id": cid, "messages": msgs})
    check("the same question gets its conversation id back",
          CL.noted_conversation(msgs) == cid)
    check("another question does not",
          CL.noted_conversation([{"role": "user", "content": "other"}]) == "")
    CL.note_request({"messages": msgs})
    check("a request with no id forgets the last one", CL.noted_conversation(msgs) == "")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
