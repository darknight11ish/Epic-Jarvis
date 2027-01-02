"""test_chat_undo_delete.py - the undo window for deleting a chat (the owner,
2026-12-13: "Undo window for deleting a chat: a setting", 10 minutes, an hour
or off, starting at 10 minutes; docs/JARVIS-API.md 18.11).

    py -3 backend/test_chat_undo_delete.py

Against the real ChatLog in a temporary folder with a test key:

  * a held delete takes the chat out of the list, out of search and out of
    get, and puts it in Recently deleted with its title and the time left;
  * Restore brings it back exactly as it was: every message, its pin, its tag,
    its archive mark and its pinned messages;
  * once the window is up the chat is gone for good (restore says 404), and
    the bin is purged by any read, not only by the timer;
  * with the window off a delete is final at once, and turning it off purges
    anything still held;
  * the setting: 0, 10 and 60 only, changed at once with no card, and the
    status says it; a bad value is refused and changes nothing;
  * the held chat stays sealed - no word of it in the raw file;
  * 423 for both routes while the lists are hidden;
  * the routes are reachable through jarvis_self_portrait;
  * "bring back the chat I deleted" and "set the undo window to an hour" by chat.
"""
from __future__ import annotations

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
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-chat-undo-"))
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
    clock = Clock()
    log = H.ChatLog(d / "chat-history.db", d / "chat-history.json", lambda: KEY, clock=clock)
    log._test_clock = clock
    return log


def turn(log, cid, words, *, answer="Sure."):
    out = log.record_turn({"conversation_id": cid, "device": "desktop", "messages": [
        {"role": "user", "content": words, "provenance": "typed"}]},
        lane="test", turn={"answer": answer, "finish_reason": "stop"})
    log._test_clock.t += 60
    return out


def rows(log, archived=False):
    return {c["id"]: c for c in log.list(limit=50, archived=archived)["conversations"]}


def texts(log, cid):
    got = log.get(cid)
    return [t["text"] for t in got["turns"]] if got else None


def _no_crypto():
    if H.AESGCM is None:
        skip("the cryptography package is not installed")
        return True
    return False


def t_the_default_is_ten_minutes():
    log = new_log()
    check("a new install keeps a deleted chat for 10 minutes", log.undo_minutes() == 10)
    check("the status says so", log.status().get("undo_minutes") == 10, str(log.status()))
    check("the delete wording says how long",
          "For 10 minutes you can bring it back" in H.undo_words(10)
          and "cannot be undone" in H.undo_words(10))
    check("an hour reads as 'an hour'", "For an hour" in H.undo_words(60))
    check("off reads as final", H.undo_words(0) == "This cannot be undone.")


def t_a_held_delete_hides_the_chat_and_lists_it():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "conv-a0001", "the boiler warranty runs out in May")
    turn(log, "conv-b0001", "something else")
    out = log.hold_delete("conv-a0001")
    check("the delete was held for 10 minutes",
          out == {"deleted": True, "held": True, "minutes": 10}, str(out))
    check("it left the list", "conv-a0001" not in rows(log) and "conv-b0001" in rows(log))
    check("it left Archived too", "conv-a0001" not in rows(log, archived=True))
    check("get does not open it", log.get("conv-a0001") is None)
    found = log.search("warranty").get("conversations") or log.search("warranty").get("results")
    check("search does not find it", not found, str(found))
    binned = log.binned()
    check("Recently deleted lists it with its title",
          len(binned) == 1 and binned[0]["id"] == "conv-a0001"
          and "warranty" in binned[0]["title"].lower(), str(binned))
    check("... and the seconds left", binned and binned[0]["seconds_left"] == 600, str(binned))
    log._test_clock.t += 125
    check("the time left counts down", log.binned()[0]["seconds_left"] == 475)
    raw = (log.db_path).read_bytes()
    check("the held chat is still sealed: no word of it in the raw file",
          b"warranty" not in raw and b"boiler" not in raw)


def t_restore_brings_it_back_as_it_was():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "conv-a0002", "first words")
    turn(log, "conv-a0002", "second words")
    turn(log, "conv-b0002", "an archived one")
    log.set_pin("conv-a0002", True)
    log.set_archived("conv-b0002", True)
    before_a = texts(log, "conv-a0002")
    log.hold_delete("conv-a0002")
    log.hold_delete("conv-b0002")
    H.use(log)
    code, out = H.restore_post({"id": "conv-a0002"})
    check("restore answers 200 with the id and title",
          code == 200 and out.get("id") == "conv-a0002" and out.get("title"), str((code, out)))
    check("every message is back, in order", texts(log, "conv-a0002") == before_a)
    check("its pin came back", rows(log).get("conv-a0002", {}).get("pinned") is True,
          str(rows(log).get("conv-a0002")))
    code, _ = H.restore_post({"id": "conv-b0002"})
    check("an archived chat comes back archived",
          code == 200 and "conv-b0002" in rows(log, archived=True)
          and "conv-b0002" not in rows(log))
    check("Recently deleted is empty again", log.binned() == [])
    code, again = H.restore_post({"id": "conv-a0002"})
    check("restoring twice: 404", code == 404 and again.get("error") == "not_found", str(again))


def t_pinned_messages_wait_with_the_chat():
    """A deleted chat's pinned messages (section 18.8) leave the pinned list
    while it is held, come back on Restore, and go for good when the window
    closes - they never outlive the chat's own words."""
    if _no_crypto():
        return
    log = new_log()
    turn(log, "conv-p0001", "pin this question")
    code, out = log.set_message_pin("conv-p0001", True, idx=0)
    check("a message in the chat is pinned", code == 200, str((code, out)))
    log.hold_delete("conv-p0001")
    check("while the chat is held its pin is not in the list",
          log.message_pins().get("count") == 0, str(log.message_pins()))
    H.use(log)
    code, _ = H.restore_post({"id": "conv-p0001"})
    pins = log.message_pins()
    check("Restore brings the pinned message back",
          code == 200 and pins.get("count") == 1
          and pins["pins"][0].get("id", pins["pins"][0].get("conversation_id")) == "conv-p0001",
          str(pins))
    log.hold_delete("conv-p0001")
    log._test_clock.t += 601
    rows(log)
    check("once the window closes the pin is gone with the chat",
          log.message_pins().get("count") == 0 and log.binned() == [])


def t_the_window_ends_and_the_chat_is_gone():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "conv-a0003", "gone soon")
    log.hold_delete("conv-a0003")
    log._test_clock.t += 601
    rows(log)                                   # any read purges
    check("after 10 minutes it is out of Recently deleted", log.binned() == [])
    H.use(log)
    code, out = H.restore_post({"id": "conv-a0003"})
    check("... and cannot be brought back (404)", code == 404, str(out))


def t_off_means_final():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "conv-a0004", "held one")
    turn(log, "conv-b0004", "deleted with the window off")
    log.hold_delete("conv-a0004")
    log.set_undo_minutes(0)
    check("turning the window off purges what was held", log.binned() == [])
    out = log.hold_delete("conv-b0004")
    check("with the window off a delete is final at once",
          out == {"deleted": True, "held": False, "minutes": 0} and log.binned() == []
          and log.get("conv-b0004") is None, str(out))


def t_a_deleted_chat_stays_deleted():
    """A window (or a phone) that still has a deleted chat open sends the same
    id with its next question. That must not make the chat again."""
    if _no_crypto():
        return
    for minutes, how in ((10, "held"), (0, "final")):
        log = new_log()
        log.set_undo_minutes(minutes)
        turn(log, "conv-gone01", "the boiler")
        turn(log, "conv-kept01", "something else")
        check(f"[{how}] before the delete it is not called deleted",
              log.was_deleted("conv-gone01") is False)
        log.hold_delete("conv-gone01")
        check(f"[{how}] after it, it is", log.was_deleted("conv-gone01") is True)
        out = turn(log, "conv-gone01", "one more question")
        check(f"[{how}] a later message is not recorded, and says why",
              out.get("recorded") is False and out.get("why") == H.DELETED_WHY, str(out))
        check(f"[{how}] ... and the chat is not back in the list",
              set(rows(log)) == {"conv-kept01"}, str(rows(log)))
        again = H.ChatLog(log.db_path, log.db_path.with_suffix(".json"), lambda: KEY,
                          clock=log._test_clock)
        check(f"[{how}] a restart of Atlas remembers it", again.was_deleted("conv-gone01") is True)
        check(f"[{how}] another chat is not affected",
              log.was_deleted("conv-kept01") is False
              and turn(log, "conv-kept01", "more").get("recorded") is True)
    log = new_log()
    turn(log, "conv-back01", "the boiler")
    log.hold_delete("conv-back01")
    turn(log, "conv-back01", "said while it was deleted")
    code, _ = log.restore("conv-back01")
    check("a chat brought back is an ordinary chat again",
          code == 200 and log.was_deleted("conv-back01") is False
          and turn(log, "conv-back01", "and on").get("recorded") is True)
    log.delete("conv-back01")
    check("... and deleting it once more counts again", log.was_deleted("conv-back01") is True)
    # An app that sends no id shares one chat per day: deleting today's must
    # not stop the rest of the day from being kept.
    log = new_log()
    turn(log, None, "no id at all")
    cid = next(iter(rows(log)))
    log.hold_delete(cid)
    check("an app that sends no chat id is still recorded after a delete",
          turn(log, None, "later that day").get("recorded") is True)
    check("nonsense is never called deleted",
          log.was_deleted("x") is False and log.was_deleted(None) is False)


def t_the_setting_route():
    if _no_crypto():
        return
    log = new_log()
    for value in (60, 0, 10):
        code, out = H.request_settings({"undo_minutes": value}, log=log)
        check(f"undo_minutes {value}: changed at once (200, no card)",
              code == 200 and log.undo_minutes() == value, str((code, out)))
    for bad in (5, 30, -1, "10", True, None, 600):
        code, out = H.request_settings({"undo_minutes": bad}, log=log)
        check(f"undo_minutes {bad!r}: refused (400)", code == 400, str((code, out)))
    check("nothing a refusal sent changed the window", log.undo_minutes() == 10)
    check("the words after a change say what it does",
          "an hour" in H.undo_setting_words(60)
          and "final" in H.undo_setting_words(0))


def t_odd_bodies_are_refused():
    if _no_crypto():
        return
    log = new_log()
    H.use(log)
    for bad in (None, [], {}, {"id": "conv-a0005", "x": 1}, {"ids": ["conv-a0005"]}):
        code, out = H.restore_post(bad)
        check(f"restore body {str(bad)[:30]}: 400", code == 400 and out.get("ok") is False,
              str((code, out)))
    code, out = H.restore_post({"id": "../etc"})
    check("a malformed id: 400", code == 400, str(out))


def t_locked_answers_the_same():
    if _no_crypto():
        return
    try:
        import jarvis_private_view as pv
    except Exception:
        skip("jarvis_private_view is not importable here")
        return
    log = new_log()
    turn(log, "conv-a0006", "x")
    log.hold_delete("conv-a0006")
    H.use(log)
    was = pv.state()
    try:
        pv.note_state(app_locked=True)
        a = H.restore_post({"id": "conv-a0006"})
        b = H.restore_post({"id": "conv-zzzz1"})
        check("while locked, restore answers the same 423 for any id",
              a[0] == 423 and a == b, str((a, b)))
        check("... and Recently deleted is hidden (423)", H.deleted_get()[0] == 423)
    finally:
        pv.note_state(app_locked=was.get("app_locked"),
                      hide_memory_lists=was.get("hide_memory_lists"))
    check("nothing was restored while locked", "conv-a0006" not in rows(log))


def t_the_route_door():
    if _no_crypto():
        return
    try:
        import jarvis_self_portrait as SP
    except Exception as exc:
        skip(f"jarvis_self_portrait is not importable here ({type(exc).__name__})")
        return
    check("both routes are ones the door answers",
          SP.DELETED_PATH in SP.ROUTES and SP.RESTORE_PATH in SP.ROUTES)
    log = new_log()
    turn(log, "conv-a0007", "through the door")
    log.hold_delete("conv-a0007")
    H.use(log)
    code, out = SP.handle_get("/api/conversations/deleted")
    check("GET /api/conversations/deleted through the door",
          code == 200 and out.get("undo_minutes") == 10
          and [r["id"] for r in out.get("conversations", [])] == ["conv-a0007"], str(out))
    code, out = SP.handle_post("/api/conversations/restore", {"id": "conv-a0007"})
    check("POST /api/conversations/restore through the door",
          code == 200 and "conv-a0007" in rows(log), str(out))


def t_by_chat():
    if _no_crypto():
        return
    try:
        import jarvis_quick as Q
    except Exception as exc:
        skip(f"jarvis_quick is not importable here ({type(exc).__name__})")
        return
    for said in ("bring back the chat I deleted", "undo that delete", "restore my deleted chat",
                 "Undelete that chat.", "undo the last deletion"):
        got = Q.match(said, conversation="conv-a0008")
        check(f"{said!r} is a restore", got is not None and got.name == "chat_restore", str(got))
    for said, want in (("set the undo window to an hour", 60),
                       ("set the delete undo window to 10 minutes", 10),
                       ("turn off the delete undo window", 0),
                       ("turn on the undo window", 10)):
        got = Q.match(said, conversation="conv-a0008")
        check(f"{said!r} sets the window to {want}",
              got is not None and got.name == "chat_undo_window"
              and got.f.get("minutes") == want, str(got))
    for said in ("restore my backup", "undo that", "undo this merge", "bring back my deleted note"):
        got = Q.match(said, conversation="conv-a0008")
        check(f"{said!r} is not a chat restore",
              got is None or got.name not in ("chat_restore", "chat_undo_window"), str(got))
    log = new_log()
    turn(log, "conv-a0008", "older one")
    turn(log, "conv-b0008", "the newest deleted")
    log.hold_delete("conv-a0008")
    log._test_clock.t += 5
    log.hold_delete("conv-b0008")
    H.use(log)
    res = Q.run(Q.Intent("chat_restore", {}), None, 0.0, conversation="conv-c0008")
    check("by chat: the most recently deleted chat comes back",
          res is not None and res.reply.startswith("Brought back")
          and "conv-b0008" in rows(log) and "conv-a0008" not in rows(log),
          res.reply if res else "")
    old = H._log
    try:
        H._log = lambda: log
        res = Q.run(Q.Intent("chat_undo_window", {"minutes": 60}), None, 0.0)
        check("by chat: the window changes at once",
              log.undo_minutes() == 60 and res is not None and "an hour" in res.reply,
              res.reply if res else "")
        res = Q.run(Q.Intent("chat_undo_window", {"minutes": 0}), None, 0.0)
        res2 = Q.run(Q.Intent("chat_restore", {}), None, 0.0, conversation="conv-c0008")
        check("by chat, with the window off: nothing to bring back, and it says why",
              res2 is not None and "off" in res2.reply, res2.reply if res2 else "")
    finally:
        H._log = old


def t_the_api_doc_says_it():
    doc = (HERE.parent / "docs" / "JARVIS-API.md").read_text(encoding="utf-8")
    check("JARVIS-API documents both routes and the setting",
          "/api/conversations/deleted" in doc and "/api/conversations/restore" in doc
          and "undo_minutes" in doc)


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
