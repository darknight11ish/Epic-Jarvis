"""test_chat_rename.py - renaming a kept chat (the owner, 2026-12-12: "dozens
upon dozens of conversations"; docs/JARVIS-API.md section 18.8).

    py -3 backend/test_chat_rename.py

A chat's title used to be its first words, sealed once and never changeable.
This proves the one way to change it, `POST /api/conversations/rename
{"id", "title"}` (jarvis_chat_log.rename_post, answered through
jarvis_self_portrait's route door), and the chat sentence that reaches the same
function ("rename this chat to Boiler quotes"), against the real ChatLog in a
temporary folder with a test key (no network, no model):

  * the new title is in the next list, in the opened chat and in a search, and
    a brand-new ChatLog on the same file reads it back (a restart);
  * the new title is SEALED like the first one: its words are not in the raw
    database file;
  * renaming changes nothing else - not `updated` (the list is not reshuffled),
    not the pin, the tag or the archive mark, not a single message;
  * the answer says the old name (`was`), so it can be put back, and renaming
    to the same name answers `changed: false`;
  * the refusals: a body that is not exactly {"id", "title"}, an empty, blank,
    two-line or over-long title (400), a chat that is not there (404), a chat
    titled "A difficult moment" (409 - that title is what keeps it out of
    Continue), and that title for any other chat (400);
  * while App lock or the private lists are hidden, the route answers the SAME
    423 for a chat that exists and one that never did;
  * the route is reachable through jarvis_self_portrait.handle_post;
  * the chat sentence renames the chat it was said in, keeps the owner's
    capitals, says the old name, and refuses with plain words when there is no
    chat or nothing is kept yet.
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
import jarvis_chat_log as H  # noqa: E402

KEY = bytes(range(32))
PASSED, FAILED, SKIPPED = [], [], []
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-chat-rename-"))
_N = [0]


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
    return H.ChatLog(d / "chat-history.db", d / "chat-history.json", lambda: KEY,
                     clock=Clock())


def turn(log, cid, words, *, answer="Sure."):
    t = {"answer": answer, "finish_reason": "stop"}
    return log.record_turn({"conversation_id": cid, "device": "desktop", "messages": [
        {"role": "user", "content": words, "provenance": "typed"}]}, lane="test", turn=t)


def rows(log, **kw):
    return {c["id"]: c for c in log.list(limit=50, **kw)["conversations"]}


def rename(log, body):
    H.use(log)
    return H.rename_post(body)


def _no_crypto():
    if H.AESGCM is None:
        skip("the cryptography package is not installed")
        return True
    return False


def t_rename_shows_everywhere_and_survives_a_restart():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "conv-aaaa1", "how much is a new boiler")
    turn(log, "conv-bbbb1", "what is the weather")
    before = rows(log)["conv-aaaa1"]
    code, out = rename(log, {"id": "conv-aaaa1", "title": "Boiler quotes"})
    check("rename answers 200", code == 200, str((code, out)))
    check("the answer is {ok, id, title, was, changed}",
          set(out) == {"ok", "id", "title", "was", "changed"} and out["ok"] is True
          and out["title"] == "Boiler quotes" and out["changed"] is True, str(out))
    check("... and `was` is the old title, so it can be put back",
          out["was"] == "how much is a new boiler", str(out))
    after = rows(log)
    check("the list shows the new title", after["conv-aaaa1"]["title"] == "Boiler quotes",
          str(after["conv-aaaa1"]))
    check("the other chat is untouched", after["conv-bbbb1"]["title"] == "what is the weather")
    check("`updated` did not move (the list is not reshuffled)",
          after["conv-aaaa1"]["updated"] == before["updated"])
    check("the opened chat carries it", log.get("conv-aaaa1")["title"] == "Boiler quotes")
    check("its messages are exactly as they were",
          [t["text"] for t in log.get("conv-aaaa1")["turns"]]
          == ["how much is a new boiler", "Sure."])
    found = log.search("boiler quotes")
    check("a search by the new title finds it",
          any(c["id"] == "conv-aaaa1" for c in found.get("conversations", [])), str(found)[:200])
    again = H.ChatLog(log.db_path, log.settings_path, lambda: KEY, clock=Clock())
    check("a restart reads the new title back",
          rows(again)["conv-aaaa1"]["title"] == "Boiler quotes")
    raw = log.db_path.read_bytes()
    wal = log.db_path.with_name(log.db_path.name + "-wal")
    if wal.exists():
        raw += wal.read_bytes()
    check("the new title is sealed: its words are not in the raw file", b"Boiler quotes" not in raw)
    code, out = rename(log, {"id": "conv-aaaa1", "title": "Boiler quotes"})
    check("the same name again: 200 and changed false", code == 200 and out["changed"] is False,
          str(out))


def t_rename_keeps_pin_tag_and_archive():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "conv-cccc1", "plan the garden")
    H.use(log)
    H.handle_post("/api/history/pin", {"id": "conv-cccc1", "pinned": True})
    H.handle_post("/api/history/archive", {"id": "conv-cccc1", "archived": True})
    code, _ = rename(log, {"id": "conv-cccc1", "title": "Garden plan"})
    got = rows(log, archived=True)["conv-cccc1"]
    check("a pinned, archived chat can be renamed", code == 200)
    check("... and it stays pinned and archived",
          got["pinned"] is True and got["archived"] is True and got["title"] == "Garden plan",
          str(got))


def t_title_cleaning():
    check("spaces are folded", H.clean_title("  Boiler    quotes ") == "Boiler quotes")
    check("quotes around the whole title come off", H.clean_title('"Boiler"') == "Boiler")
    check("curly quotes too", H.clean_title("“Boiler”") == "Boiler")
    check("empty is refused", H.clean_title("") is None)
    check("blank is refused", H.clean_title("   ") is None)
    check("two lines are refused", H.clean_title("a\nb") is None)
    check("a control character is refused", H.clean_title("a\x07b") is None)
    check("81 characters are refused", H.clean_title("x" * 81) is None)
    check("80 characters are fine", H.clean_title("x" * 80) == "x" * 80)
    check("not a string is refused", H.clean_title(5) is None)


def t_refusals():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "conv-dddd1", "hello there")
    for bad in ({}, {"id": "conv-dddd1"}, {"title": "x"}, {"id": "conv-dddd1", "title": "x",
                                                            "also": 1}, ["conv-dddd1"]):
        code, out = rename(log, bad)
        check(f"odd body {bad!r}: 400 bad_request", code == 400
              and out.get("error") == "bad_request", str(out))
    for bad in ("", "   ", "two\nlines", "y" * 81, 7, None):
        code, out = rename(log, {"id": "conv-dddd1", "title": bad})
        check(f"bad title {bad!r}: 400 bad_title", code == 400 and out.get("error") == "bad_title",
              str(out))
    code, out = rename(log, {"id": "conv-dddd1", "title": "a difficult moment"})
    check("the crisis title is kept for crisis chats: 400 reserved",
          code == 400 and out.get("error") == "reserved", str(out))
    code, out = rename(log, {"id": "no-such-chat", "title": "x"})
    check("a chat that is not there: 404", code == 404 and out.get("error") == "not_found")
    code, out = rename(log, {"id": "bad id!", "title": "x"})
    check("a malformed id: 400", code == 400)
    check("nothing was renamed by any refusal", rows(log)["conv-dddd1"]["title"] == "hello there")


def t_a_crisis_chat_keeps_its_title():
    if _no_crypto():
        return
    log = new_log()
    log.record_turn({"conversation_id": "conv-eeee1", "device": "desktop", "messages": [
        {"role": "user", "content": "I feel awful today", "provenance": "typed"}]},
        lane="test", turn={"answer": "I'm here.", "finish_reason": "stop", "crisis": True})
    title = rows(log)["conv-eeee1"]["title"]
    if title != H.CRISIS_TITLE:
        skip("this tree does not title a flagged turn as a crisis chat")
        return
    code, out = rename(log, {"id": "conv-eeee1", "title": "Tuesday"})
    check("a crisis chat cannot be renamed: 409 crisis",
          code == 409 and out.get("error") == "crisis", str(out))
    check("... and it keeps its title", rows(log)["conv-eeee1"]["title"] == H.CRISIS_TITLE)


def t_locked_answers_the_same_for_every_id():
    if _no_crypto():
        return
    try:
        import jarvis_private_view as pv
    except Exception:
        skip("jarvis_private_view is not importable here")
        return
    log = new_log()
    turn(log, "conv-ffff1", "my sister is visiting")
    was = pv.state()
    try:
        pv.note_state(app_locked=True)
        here = rename(log, {"id": "conv-ffff1", "title": "Visit"})
        there = rename(log, {"id": "conv-zzzz9", "title": "Visit"})
        check("while locked, a real chat answers 423", here[0] == 423, str(here))
        check("... and a chat that never was answers the SAME 423",
              there[0] == 423 and there[1] == here[1], str(there))
        pv.note_state(app_locked=False, hide_memory_lists=True)
        check("hidden lists refuse too",
              rename(log, {"id": "conv-ffff1", "title": "Visit"})[0] == 423)
    finally:
        pv.note_state(app_locked=was.get("app_locked"),
                      hide_memory_lists=was.get("hide_memory_lists"))
    check("nothing was renamed while locked",
          rows(log)["conv-ffff1"]["title"] == "my sister is visiting")


def t_the_route_door():
    if _no_crypto():
        return
    try:
        import jarvis_self_portrait as SP
    except Exception as exc:
        skip(f"jarvis_self_portrait is not importable here ({type(exc).__name__})")
        return
    check("the route is one the door answers", SP.RENAME_PATH in SP.ROUTES)
    log = new_log()
    turn(log, "conv-gggg1", "trip ideas")
    H.use(log)
    code, out = SP.handle_post("/api/conversations/rename",
                               {"id": "conv-gggg1", "title": "Trip to Lisbon"})
    check("POST /api/conversations/rename renames through the door",
          code == 200 and out.get("title") == "Trip to Lisbon", str((code, out)))
    check("... and the list says so", rows(log)["conv-gggg1"]["title"] == "Trip to Lisbon")


def t_the_chat_sentence():
    if _no_crypto():
        return
    try:
        import jarvis_quick as Q
    except Exception as exc:
        skip(f"jarvis_quick is not importable here ({type(exc).__name__})")
        return
    for said, want in (("rename this chat to Boiler quotes", "Boiler quotes"),
                       ("Rename this conversation Boiler quotes.", "Boiler quotes"),
                       ("call this chat Trip to Lisbon", "Trip to Lisbon"),
                       ("name this conversation \"Garden\"", "Garden"),
                       ("change the title of this chat to Car repair", "Car repair"),
                       ("please rename the chat to Taxes 2026", "Taxes 2026")):
        got = Q.match(said, conversation="conv-hhhh1")
        check(f"{said!r} is the rename sentence",
              got is not None and got.name == "chat_rename", str(got))
        if got is not None and got.name == "chat_rename":
            title = H.clean_title(got.f.get("title"))
            check(f"... with the owner's own title {want!r}", title == want, str(got.f))
    for said in ("rename this chat", "call this chat later", "what is this chat about",
                 "rename my file to notes.txt"):
        got = Q.match(said, conversation="conv-hhhh1")
        check(f"{said!r} is NOT a rename",
              got is None or got.name != "chat_rename", str(got))
    log = new_log()
    turn(log, "conv-hhhh1", "how do I fix a dripping tap")
    H.use(log)
    res = Q.run(Q.Intent("chat_rename", {"title": "Dripping tap"}), None, 0.0,
                conversation="conv-hhhh1")
    check("running it renames the chat it was said in",
          rows(log)["conv-hhhh1"]["title"] == "Dripping tap", res.reply if res else "")
    check("... and says the old name so it can be put back",
          res is not None and '"Dripping tap"' in res.reply
          and "how do I fix a dripping tap" in res.reply, res.reply if res else "")
    res = Q.run(Q.Intent("chat_rename", {"title": "X"}), None, 0.0, conversation=None)
    check("with no chat, it says so and renames nothing",
          res is not None and "nothing was renamed" in res.reply, res.reply if res else "")
    res = Q.run(Q.Intent("chat_rename", {"title": "X"}), None, 0.0,
                conversation="conv-notkept")
    check("a chat with nothing kept yet says so",
          res is not None and "Nothing in this chat is kept yet" in res.reply,
          res.reply if res else "")


def t_the_api_doc_says_it():
    doc = (HERE.parent / "docs" / "JARVIS-API.md").read_text(encoding="utf-8")
    check("JARVIS-API documents POST /api/conversations/rename",
          "/api/conversations/rename" in doc)
    i = doc.find("### 18.8")
    sec = doc[i:i + 6000] if i >= 0 else ""
    check("section 18.8 names the crisis refusal and the 423", "crisis" in sec and "423" in sec)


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
