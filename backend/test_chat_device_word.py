"""test_chat_device_word.py - Atlas can say whether a chat was on the phone or the PC.

    python3 -B backend/test_chat_device_word.py

The chat log has always stored `device` (phone, desktop, hud) on each chat and each
message, and the desktop History list shows it, but `conversation_find` and
`conversation_open` dropped it, so Atlas could say where the CURRENT message came
from and nothing about older chats (field test 2026-12-06, finding 46, the owner's
requirement R3). This proves the two tools now carry it, that `device` filters the
list, and that no message text leaks into the find answer. The store is stubbed.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import require_shipped  # noqa: E402

import jarvis_agent as A  # noqa: E402
import jarvis_chat_log as CL  # noqa: E402
import jarvis_self_portrait as SP  # noqa: E402

PASSED, FAILS = [], []


def check(label, ok):
    print(("ok    " if ok else "      FAIL ") + label)
    (PASSED if ok else FAILS).append(label)


def noon(d):
    return int(time.mktime((2026, 12, d, 12, 0, 0, 0, 0, -1)))


ROWS = [
    {"id": "a", "title": "From phone", "updated": noon(6), "turns": 2, "device": "phone"},
    {"id": "b", "title": "From desktop app", "updated": noon(5), "turns": 3, "device": "desktop"},
    {"id": "c", "title": "From browser page", "updated": noon(4), "turns": 1, "device": "hud"},
    {"id": "d", "title": "Old chat", "updated": noon(3), "turns": 1},
]
had = SP.conversation_list, CL.search, SP.conversation_get
SP.conversation_list = lambda q="": (200, {"conversations": list(ROWS)})
CL.search = lambda query, limit=20, kind=None: {"query_ok": True, "conversations": list(ROWS)}
SP.conversation_get = lambda cid: (200, {"id": cid, "title": "t", "kind": "chat",
                                         "updated": noon(6), "device": "phone",
                                         "turns": [{"role": "user", "text": "hi", "at": 1,
                                                    "device": "phone"},
                                                   {"role": "assistant", "text": "yo", "at": 2,
                                                    "device": "desktop"}]})
try:
    got = A._run_conversation_find({})
    words = {c["id"]: c["device"] for c in got["conversations"]}
    check("phone, desktop and hud read as phone / PC / PC, a missing one as unknown",
          words == {"a": "phone", "b": "PC", "c": "PC", "d": "unknown"})
    got = A._run_conversation_find({"device": "phone"})
    check("device=phone keeps only phone chats", [c["id"] for c in got["conversations"]] == ["a"])
    got = A._run_conversation_find({"device": "pc"})
    check("device=pc keeps the desktop app and the browser page",
          [c["id"] for c in got["conversations"]] == ["b", "c"])
    got = A._run_conversation_find({"device": "desktop"})
    check("'desktop' is accepted as the PC", got["ok"] and got["count"] == 2)
    got = A._run_conversation_find({"device": "tablet"})
    check("an unknown device is said, not guessed",
          got["ok"] is False and "phone or pc" in got["error"])
    got = A._run_conversation_find({"query": "chat", "device": "phone"})
    check("a topic word and a device combine", [c["id"] for c in got["conversations"]] == ["a"])
    got = A._run_conversation_find({})
    check("still no message text in a find answer",
          all(set(c) == {"id", "title", "updated", "when", "turns", "device"}
              for c in got["conversations"]))
    got = A._run_conversation_open({"id": "a"})
    check("open names the chat's device and each turn's own",
          got["ok"] and got["device"] == "phone"
          and [t["device"] for t in got["turns"]] == ["phone", "PC"])
finally:
    SP.conversation_list, CL.search, SP.conversation_get = had

src = Path(A.__file__).read_text(encoding="utf-8")
check("the find tool schema offers device", '"device": {"type": "string", "enum": ["phone", "pc"]' in src)
print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
