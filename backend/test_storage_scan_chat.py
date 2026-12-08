"""test_storage_scan_chat.py - "scan my storage" answers in chat, read-only
(2026-12-08; jarvis_quick `storage_scan` over jarvis_storage_health.scan).

    python3 backend/test_storage_scan_chat.py

Proves: the sentences match whole, the answer comes from the real scan on a
throwaway folder, NOTHING is deleted or moved (the junk files are still there
afterwards), no cleanup is planned or stored, the answer says it was a look
only, and a request to actually clear things is NOT taken by this path.
"""
from __future__ import annotations

import os
import sys
import tempfile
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
    for s in ("scan my storage", "what can you clean up", "what can you safely clear",
              "how much space is jarvis using", "how much space is atlas using",
              "check my temporary files"):
        i = Q._storage_scan(s)
        check(f"matches {s!r}", i is not None and i.name == "storage_scan")
    for s in ("clear my temp files", "delete my files", "scan my storage and delete it",
              "how much space is my disk using", "what can you do"):
        check(f"does not match {s!r}", Q._storage_scan(s) is None)


def t_read_only_and_honest():
    tmp = Path(tempfile.mkdtemp(prefix="jarvis-scanchat-"))
    cache = tmp / "pkg" / "__pycache__"
    cache.mkdir(parents=True)
    junk = cache / "a.cpython-313.pyc"
    junk.write_bytes(b"x" * 4096)
    before = SH.status()
    real = SH.scan
    SH.scan = lambda roots=None, **kw: real(roots=[{"id": SH.LIVE, "label": "Jarvis's own folder",
                                                  "path": tmp}], **kw)
    try:
        r = Q._run_storage_scan(Q.Intent("storage_scan", {}))
    finally:
        SH.scan = real
    check("answers as storage_scan", r.intent == "storage_scan", r.reply)
    check("says it was a look only", "nothing was deleted or moved" in r.reply, r.reply)
    check("says clearing needs its own card", "approval card" in r.reply, r.reply)
    check("the junk file is still there", junk.exists())
    after = SH.status()
    check("no cleanup was planned or left waiting",
          after["waiting"] is False and after["waiting"] == before["waiting"])
    check("is a read-only intent", "storage_scan" in Q.READ_ONLY_INTENTS)


def t_failure_is_plain():
    real = SH.scan
    def boom(*a, **k):
        raise OSError("disk gone")
    SH.scan = boom
    try:
        r = Q._run_storage_scan(Q.Intent("storage_scan", {}))
    finally:
        SH.scan = real
    check("a failed scan says so and does not guess", "could not scan" in r.reply, r.reply)


def main():
    for fn in (t_sentences, t_read_only_and_honest, t_failure_is_plain):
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
