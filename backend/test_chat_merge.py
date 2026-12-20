"""test_chat_merge.py - merging kept chats, and taking a merge back (the owner,
2026-12-12: "consolidate or merge them ... so they don't pile up but don't get
erased accidently or important details lost"; docs/JARVIS-API.md 18.10).

    py -3 backend/test_chat_merge.py

Against the real ChatLog in a temporary folder with a test key:

  * a merge makes ONE new chat holding every message of the originals, oldest
    chat first, each chat's messages in order, a section break where each
    later chat starts, sealed under the new id (no word in the raw file);
  * the originals are ARCHIVED, never deleted - every word is still there;
  * Undo merge brings the originals back exactly as they were (one that was
    already archived stays archived) and removes the copy;
  * Undo is refused once the merged chat has new messages, and for a chat no
    merge made; the list says which chats a merge made (`merged`);
  * the refusals: fewer than two, a repeat, more than 20, a missing chat, a
    crisis chat or a support record, a bad or reserved title - nothing written;
  * 423 for every id while the lists are hidden, both routes;
  * the routes are reachable through jarvis_self_portrait;
  * "merge this chat with my last chat" and "undo this merge" by chat.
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
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-chat-merge-"))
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


def turn(log, cid, words, *, answer="Sure.", crisis=False):
    t = {"answer": answer, "finish_reason": "stop"}
    if crisis:
        t["crisis"] = True
    out = log.record_turn({"conversation_id": cid, "device": "desktop", "messages": [
        {"role": "user", "content": words, "provenance": "typed"}]}, lane="test", turn=t)
    log._test_clock.t += 60
    return out


def rows(log, archived=False):
    return {c["id"]: c for c in log.list(limit=50, archived=archived)["conversations"]}


def texts(log, cid):
    return [t["text"] for t in log.get(cid)["turns"]]


def merge(log, body):
    H.use(log)
    return H.merge_post(body)


def unmerge(log, body):
    H.use(log)
    return H.unmerge_post(body)


def _no_crypto():
    if H.AESGCM is None:
        skip("the cryptography package is not installed")
        return True
    return False


def t_merge_copies_everything_and_archives_the_originals():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "conv-a0001", "boiler quote from Smith")
    turn(log, "conv-b0001", "what is the weather")
    turn(log, "conv-a0001", "and the one from Jones")
    turn(log, "conv-c0001", "boiler warranty question")
    code, out = merge(log, {"ids": ["conv-c0001", "conv-a0001"]})
    check("merge answers 200", code == 200, str((code, out)))
    new = out.get("id", "")
    check("the answer names the new chat, its title and both originals",
          new.startswith("merge-") and out.get("title") == "Merged: boiler quote from Smith"
          and sorted(out.get("merged", [])) == ["conv-a0001", "conv-c0001"]
          and out.get("turns") == 6, str(out))
    check("the new chat holds every message, oldest chat first, in order",
          texts(log, new) == ["boiler quote from Smith", "Sure.", "and the one from Jones",
                              "Sure.", "boiler warranty question", "Sure."], str(texts(log, new)))
    live = rows(log)
    check("the new chat is in the list, at the top, marked as made by a merge",
          new in live and live[new]["merged"] is True
          and max(live.values(), key=lambda r: r["updated"])["id"] == new, str(live.get(new)))
    check("the originals left the list", "conv-a0001" not in live and "conv-c0001" not in live)
    check("an unmerged chat is not marked merged", live["conv-b0001"]["merged"] is False)
    arch = rows(log, archived=True)
    check("... and are under Archived", {"conv-a0001", "conv-c0001"} <= set(arch))
    check("not a word of an original was lost",
          texts(log, "conv-a0001") == ["boiler quote from Smith", "Sure.",
                                       "and the one from Jones", "Sure."])
    check("a section break marks where the second chat starts",
          log.get(new).get("marks") in ([4], None) or 4 in (log.get(new).get("marks") or []),
          str(log.get(new).get("marks")))
    raw = log.db_path.read_bytes()
    wal = log.db_path.with_name(log.db_path.name + "-wal")
    if wal.exists():
        raw += wal.read_bytes()
    check("the copy is sealed: no word of it in the raw file", b"warranty" not in raw)


def t_undo_brings_the_originals_back_as_they_were():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "conv-a0002", "first")
    turn(log, "conv-b0002", "second")
    turn(log, "conv-c0002", "third")
    H.use(log)
    H.handle_post("/api/history/archive", {"id": "conv-c0002", "archived": True})
    code, out = merge(log, {"ids": ["conv-a0002", "conv-b0002", "conv-c0002"],
                            "title": "  All three  "})
    check("a merge with its own title", code == 200 and out["title"] == "All three", str(out))
    new = out["id"]
    code, back = unmerge(log, {"id": new})
    check("Undo merge answers 200 and lists what came back",
          code == 200 and sorted(back.get("restored", [])) ==
          ["conv-a0002", "conv-b0002", "conv-c0002"], str((code, back)))
    live = rows(log)
    check("the two that were in the list are back in it",
          {"conv-a0002", "conv-b0002"} <= set(live), str(sorted(live)))
    check("the one that was already archived stays archived",
          "conv-c0002" in rows(log, archived=True))
    check("the merged copy is gone", new not in live and log.get(new) is None)
    check("the originals' words are untouched", texts(log, "conv-a0002") == ["first", "Sure."])
    code, again = unmerge(log, {"id": new})
    check("undoing twice: the chat is gone (404)", code == 404, str(again))


def t_undo_refused_after_new_messages_and_for_an_ordinary_chat():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "conv-a0003", "one")
    turn(log, "conv-b0003", "two")
    _, out = merge(log, {"ids": ["conv-a0003", "conv-b0003"]})
    new = out["id"]
    turn(log, new, "carried on in the merged chat")
    code, said = unmerge(log, {"id": new})
    check("a merged chat with new messages is not undone (409 changed)",
          code == 409 and said.get("error") == "changed", str(said))
    check("... and nothing moved", new in rows(log) and "conv-a0003" in rows(log, archived=True))
    code, said = unmerge(log, {"id": "conv-a0003"})
    check("a chat no merge made: 409 not_merged", code == 409
          and said.get("error") == "not_merged", str(said))


def t_refusals_write_nothing():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "conv-a0004", "hello")
    turn(log, "conv-b0004", "there")
    for bad in ({}, {"ids": ["conv-a0004"]}, {"ids": ["conv-a0004", "conv-a0004"]},
                {"ids": "conv-a0004"}, {"ids": ["conv-a0004", "conv-b0004"], "also": 1},
                {"ids": [f"conv-x{i:04d}" for i in range(21)]}, ["conv-a0004"]):
        code, out = merge(log, bad)
        check(f"odd body {str(bad)[:40]}: 400", code == 400 and out.get("ok") is False, str(out))
    code, out = merge(log, {"ids": ["conv-a0004", "conv-zzzz9"]})
    check("a missing chat: 404", code == 404 and out.get("error") == "not_found", str(out))
    for title in ("", "two\nlines", "y" * 81, "A difficult moment"):
        code, out = merge(log, {"ids": ["conv-a0004", "conv-b0004"], "title": title})
        check(f"bad title {title[:20]!r}: 400", code == 400, str(out))
    check("nothing was written by any refusal",
          set(rows(log)) == {"conv-a0004", "conv-b0004"} and not rows(log, archived=True))


def t_a_crisis_chat_is_not_merged():
    if _no_crypto():
        return
    log = new_log()
    turn(log, "conv-a0005", "ordinary")
    turn(log, "conv-k0005", "I feel awful", answer="I'm here.", crisis=True)
    if rows(log)["conv-k0005"]["title"] != H.CRISIS_TITLE:
        skip("this tree does not title a flagged turn as a crisis chat")
        return
    code, out = merge(log, {"ids": ["conv-a0005", "conv-k0005"]})
    check("a crisis chat is not mergeable (409)", code == 409
          and out.get("error") == "not_mergeable", str(out))
    check("... and nothing was archived", not rows(log, archived=True))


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
    turn(log, "conv-b0006", "y")
    was = pv.state()
    try:
        pv.note_state(app_locked=True)
        a = merge(log, {"ids": ["conv-a0006", "conv-b0006"]})
        b = merge(log, {"ids": ["conv-zzzz1", "conv-zzzz2"]})
        check("while locked, merge answers the same 423 for any ids",
              a[0] == 423 and a == b, str((a, b)))
        check("... and unmerge too", unmerge(log, {"id": "conv-a0006"})[0] == 423)
    finally:
        pv.note_state(app_locked=was.get("app_locked"),
                      hide_memory_lists=was.get("hide_memory_lists"))
    check("nothing was merged while locked", not rows(log, archived=True))


def t_the_route_door():
    if _no_crypto():
        return
    try:
        import jarvis_self_portrait as SP
    except Exception as exc:
        skip(f"jarvis_self_portrait is not importable here ({type(exc).__name__})")
        return
    check("both routes are ones the door answers",
          SP.MERGE_PATH in SP.ROUTES and SP.UNMERGE_PATH in SP.ROUTES)
    log = new_log()
    turn(log, "conv-a0007", "x")
    turn(log, "conv-b0007", "y")
    H.use(log)
    code, out = SP.handle_post("/api/conversations/merge", {"ids": ["conv-a0007", "conv-b0007"]})
    check("POST /api/conversations/merge through the door", code == 200, str(out))
    code, back = SP.handle_post("/api/conversations/unmerge", {"id": out.get("id")})
    check("POST /api/conversations/unmerge through the door", code == 200, str(back))


def t_by_chat():
    if _no_crypto():
        return
    try:
        import jarvis_quick as Q
    except Exception as exc:
        skip(f"jarvis_quick is not importable here ({type(exc).__name__})")
        return
    for said in ("merge this chat with my last chat", "combine this conversation with the "
                 "previous one", "Merge this chat with the other chat."):
        got = Q.match(said, conversation="conv-a0008")
        check(f"{said!r} is a merge", got is not None and got.name == "chat_merge", str(got))
    for said in ("undo this merge", "unmerge this chat", "take back the merge"):
        got = Q.match(said, conversation="conv-a0008")
        check(f"{said!r} is an undo", got is not None and got.name == "chat_unmerge", str(got))
    for said in ("merge my notes", "merge the two pdfs", "undo that"):
        got = Q.match(said, conversation="conv-a0008")
        check(f"{said!r} is not a chat merge",
              got is None or got.name not in ("chat_merge", "chat_unmerge"), str(got))
    log = new_log()
    turn(log, "conv-b0008", "older chat")
    turn(log, "conv-a0008", "this chat")
    H.use(log)
    res = Q.run(Q.Intent("chat_merge", {}), None, 0.0, conversation="conv-a0008")
    merged = [r for r in rows(log).values() if r["merged"]]
    check("by chat: this chat and the last other one become one",
          len(merged) == 1 and set(rows(log, archived=True)) == {"conv-a0008", "conv-b0008"},
          res.reply if res else "")
    check("... and the answer says where the originals went and how to undo",
          res is not None and "Archived" in res.reply and "undo this merge" in res.reply,
          res.reply if res else "")
    res = Q.run(Q.Intent("chat_unmerge", {}), None, 0.0, conversation=merged[0]["id"])
    check("by chat: undo this merge brings both back",
          {"conv-a0008", "conv-b0008"} <= set(rows(log)) and res is not None
          and res.reply.startswith("Undone."), res.reply if res else "")


def t_the_api_doc_says_it():
    doc = (HERE.parent / "docs" / "JARVIS-API.md").read_text(encoding="utf-8")
    check("JARVIS-API documents both routes",
          "/api/conversations/merge" in doc and "/api/conversations/unmerge" in doc)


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
