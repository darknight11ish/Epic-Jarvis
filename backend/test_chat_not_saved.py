"""test_chat_not_saved.py - a full disk must not go unsaid (2027-01-01).

    py -3 backend/test_chat_not_saved.py

When a chat could not be written, History went on saying it was recording. This
makes SQLite itself answer "database or disk is full" (PRAGMA max_page_count, so
it is the real error, not a stand-in) and proves, against the real ChatLog:

  * the error still reaches the caller, which has always caught it;
  * History then says it is not recording, with a plain reason;
  * ONE notice goes to both apps, however many saves fail, and it is read back
    by its id without touching the schedule's own file;
  * the next good save clears it;
  * a temporary chat, which is never kept, raises no warning.
"""
from __future__ import annotations

import errno
import shutil
import sqlite3
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_chat_log.py")
import jarvis_chat_log as H  # noqa: E402
import jarvis_schedule as S  # noqa: E402

PASSED, FAILED = [], []
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-not-saved-"))


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class Log(H.ChatLog):
    """The real one, whose database may not grow while `full` is set."""
    full = False

    def _connect(self):
        c = super()._connect()
        if self.full:
            c.execute("PRAGMA max_page_count = 1")     # clamped to today's size
        return c


NOW = [1_790_000_000.0]
SENT: list = []


def new_log(name):
    d = _TMP / name
    d.mkdir()
    return Log(d / "chat-history.db", d / "chat-history.json", lambda: bytes(range(32)),
               clock=lambda: NOW[0])


def say(log, text="hello there", cid="conversation-one", **more):
    return log.record_turn({"messages": [{"role": "user", "content": text,
                                          "provenance": "typed"}],
                            "conversation_id": cid, "device": "pc", **more})


def fails(log, **more):
    try:
        say(log, text="word " * 20_000, **more)
    except sqlite3.Error as exc:
        return str(exc)
    return ""


def t_full_disk():
    log = new_log("full")
    check("a chat is saved first", say(log)["recorded"] is True)
    check("and History says recording", log.status()["recording"] is True)
    SENT.clear()
    log.full = True
    err = fails(log)
    check("the disk really refused, and the caller still hears it", "full" in err, err)
    st = log.status()
    check("History stops saying it is recording",
          st["recording"] is False and st["enabled"] is True, st)
    check("with a plain reason", "not being saved" in st["why_not"]
          and "disk on this PC is full" in st["why_not"], st["why_not"])
    check("the list says the same", log.list()["recording"] is False)
    for _ in range(3):
        fails(log)
    told = [d for k, d in SENT if k == "schedule"]
    check("one notice, not one per message", len(told) == 1, told)
    if told:
        code, got = S.handle_get(f"id={told[0]['id']}")
        check("its words are read back without the schedule's file",
              code == 200 and "not being saved" in got["job"]["text"]
              and got["job"]["kind"] == "notice" and S._SCHED is None, got)
    log.full = False
    check("the next save works", say(log, "back again")["recorded"] is True)
    st = log.status()
    check("and clears the warning", st["recording"] is True and st["why_not"] == "", st)
    SENT.clear()
    log.full = True
    fails(log)
    check("a new failure is told again", len(SENT) == 1)
    NOW[0] += H.SAVE_TELL_EVERY + 1
    fails(log)
    check("and once more if it lasts for hours", len(SENT) == 2)


def t_whole_records():
    log = new_log("whole")
    say(log)
    log.full = True
    try:
        log.record_support("support-chat-1", "Shop", [{"provenance": "support_company",
                                                       "text": "word " * 20_000}])
        check("a support chat that cannot be kept raises", False)
    except sqlite3.Error:
        check("a support chat that cannot be kept raises", True)
    check("and History says so", log.status()["recording"] is False)


def t_temporary_and_off():
    log = new_log("temporary")

    def broken(*_a, **_k):
        raise sqlite3.OperationalError("database or disk is full")
    log._seed = broken
    SENT.clear()
    fails(log, temporary=True)
    check("a temporary chat raises no warning",
          not SENT and log.status()["recording"] is True)
    log.set_enabled(False)
    fails(log)
    check("nor does history that is switched off", not SENT)
    check("which still says it is off", log.status()["why_not"] == "Chat history is off.")


def t_words():
    w = H.save_problem_words
    check("full, as the system says it", "full" in w(OSError(errno.ENOSPC, "No space")))
    check("held by another program", "holding" in w(sqlite3.OperationalError("database is locked")))
    check("damaged", "damaged" in w(sqlite3.DatabaseError("file is not a database")))
    was = H.shutil.disk_usage
    H.shutil.disk_usage = lambda _p: type("U", (), {"free": 0})()
    try:
        # What a really full disk made SQLite say, on a filled 6 MB one.
        check("full, when SQLite only says \"disk I/O error\"",
              "full" in w(sqlite3.OperationalError("disk I/O error"), _TMP))
    finally:
        H.shutil.disk_usage = was
    other = w(RuntimeError("C:\\Users\\someone\\secret"))
    check("anything else never quotes the error", "someone" not in other, other)


if __name__ == "__main__":
    was = S._publish
    S._publish = lambda kind, data: SENT.append((kind, data))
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
        S._publish = was
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
