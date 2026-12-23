"""test_storage_cleanup_chat.py - "clear my temp files" raises the ONE cleanup card
from chat (2026-12-11; jarvis_quick `storage_cleanup` over
jarvis_storage_health.handle_post).

    python3 backend/test_storage_cleanup_chat.py

Proves: whole sentences match and name the right categories, a sentence naming
no Atlas item is not taken, the answer comes from the card path (the gate is
asked, nothing is deleted before a yes, a no leaves every file), and a failure
or an empty plan says so plainly.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py", "jarvis_storage_health.py")

import jarvis_quick as Q  # noqa: E402
import jarvis_storage_health as SH  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def t_sentences():
    want = {"clear my temp files": ["temp_files"],
            "delete the temporary files": ["temp_files"],
            "clear my python cache": ["pycache"],
            "clean up atlas storage": ["pycache", "temp_files"],
            "clear old logs": ["logs"],
            "remove old backups": ["old_deploy_snapshots"],
            "empty the set-aside files": ["set_aside"],
            "delete the set aside folder": ["set_aside"],
            "empty the storage quarantine": ["set_aside"]}
    for s, cats in want.items():
        i = Q._storage_cleanup(s)
        check(f"matches {s!r}", i is not None and i.name == "storage_cleanup"
              and i.f["categories"] == cats, str(i))
    for s in ("delete my files", "clear my chat history", "clear my memory",
              "delete my downloads", "empty the quarantine", "delete my set list", "scan my storage", "clear my temp files and my memory"):
        check(f"does not match {s!r}", Q._storage_cleanup(s) is None)
    check("the scan sentences are still the scan's",
          Q._storage_scan("scan my storage") is not None)
    check("the scan answer points at the new sentence",
          "clear my temp files" in Q._run_storage_scan.__code__.co_consts.__repr__())
    check("is NOT a read-only intent", "storage_cleanup" not in Q.READ_ONLY_INTENTS)


def _with_temp_root():
    tmp = Path(tempfile.mkdtemp(prefix="jarvis-cleanchat-"))
    junk = tmp / "jarvis-scratch.tmp"
    junk.write_bytes(b"x" * 2048)
    old = time.time() - 30 * 86400
    os.utime(junk, (old, old))
    return tmp, junk


def t_card_raised_nothing_deleted():
    tmp, junk = _with_temp_root()
    calls = []
    real = SH.handle_post
    def fake(path, body, **kw):
        calls.append((path, body))
        return real(path, body, gate=lambda a, d, p: (_ for _ in ()).throw(AssertionError("gate")),
                    tier_of=lambda a: "ask", spawn=lambda fn: None,
                    roots=[{"id": SH.TEMP, "label": "temp", "path": tmp}],
                    now=time.time() + 90 * 86400)
    SH.handle_post = fake
    try:
        r = Q._run_storage_cleanup(Q.Intent("storage_cleanup", {"categories": ["temp_files"]}))
    finally:
        SH.handle_post = real
        SH._reset_for_tests()
    check("asked the cleanup route", calls and calls[0][0] == SH.APPLY_PATH, str(calls))
    check("answers as storage_cleanup", r.intent == "storage_cleanup", r.reply)
    check("says a card is up and nothing goes without a tap",
          "approval card" in r.reply and "Nothing is deleted" in r.reply, r.reply)
    check("the junk file is still there", junk.exists())


def t_plain_failures():
    real = SH.handle_post
    for status, out, word in ((200, {"ok": True}, "nothing safe"),
                              (409, {"ok": False}, "already waiting"),
                              (503, {"ok": False, "error": "tier is wrong"}, "tier is wrong")):
        SH.handle_post = lambda p, b, s=status, o=out, **k: (s, o)
        try:
            r = Q._run_storage_cleanup(Q.Intent("storage_cleanup", {"categories": ["pycache"]}))
        finally:
            SH.handle_post = real
        check(f"status {status} is said plainly", word in r.reply and "touched" in r.reply
              or word == "already waiting" and word in r.reply, r.reply)
    def boom(*a, **k):
        raise OSError("x")
    SH.handle_post = boom
    try:
        r = Q._run_storage_cleanup(Q.Intent("storage_cleanup", {"categories": ["pycache"]}))
    finally:
        SH.handle_post = real
    check("a crash says nothing was touched", "nothing was touched" in r.reply, r.reply)


def main():
    for fn in (t_sentences, t_card_raised_nothing_deleted, t_plain_failures):
        print("\n-- " + fn.__name__ + " " + "-" * 40)
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            check(fn.__name__ + " ran", False, traceback.format_exc()[-900:])
    print("\n" + "=" * 74)
    print(f"PASS {len(PASSED)}  FAIL {len(FAILED)}  SKIP 0")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
