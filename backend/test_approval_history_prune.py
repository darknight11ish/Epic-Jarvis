"""Resolved approval rows are kept for a day, then pruned.

    python -B backend/test_approval_history_prune.py

The audit of 2026-12-30 (LOG-POLICY, step 2 / P0-3) asked the gate to keep only
pending approvals and the taint latch. PR #2732 closed the first half: a card
that expired or was withdrawn forgets its prompt and detail. Its resolved row
still lived for ever. This suite proves the second half against the published
base (`jarvis-backend/jarvis_gate.py`), with its own scratch config and no
product code from this PC:

  * a resolved row (approved, denied, expired, withdrawn, and a legacy row
    whose `decided` is NULL) older than the 24-hour grace is deleted, and
    pruning again is a no-op;
  * a recent resolved row - including one approved recently after a long wait -
    and a pending row of ANY age (including a ceremony card with no
    `waited_until`) are kept;
  * `history()` returns only rows that are still kept, and still hides an old
    row when the prune itself fails;
  * start-up, a queue read and a history read all prune; a prune that raises
    breaks none of them;
  * the taint latch is untouched;
  * old resolved rows can be pruned while a real `check()` request waits, and
    that request still approves and runs.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import threading
import time
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "jarvis-backend"

# A scratch home, before anything is imported: jarvis_gate reads its database
# path at import time. The owner's own ~/.openjarvis is never touched.
SCRATCH = Path(tempfile.mkdtemp(prefix="jarvis-approval-prune-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(SCRATCH)
os.environ["JARVIS_CONFIG_DIR"] = str(SCRATCH)
os.environ["JARVIS_APPROVALS_DB"] = str(SCRATCH / "approvals.db")
os.environ["JARVIS_APPROVAL_TIMEOUT"] = "2.0"
os.environ["JARVIS_NTFY_TOPIC"] = ""
os.environ["JARVIS_NTFY_SERVER"] = ""

_SAVED_PATH = list(sys.path)
_SAVED_DONT_WRITE_BYTECODE = sys.dont_write_bytecode
sys.dont_write_bytecode = True
sys.path.insert(0, str(BASE))
import jarvis_gate as G  # noqa: E402
import jarvis_owner_check as OWNER  # noqa: E402
sys.path[:] = _SAVED_PATH
sys.dont_write_bytecode = _SAVED_DONT_WRITE_BYTECODE

PASSED, FAILED = [], []

#: Passed straight into check() so the suite never reads the owner's settings.
TIERS = {"autonomy": {"tiers": {"send_email": "ask", "pair_device": "ask",
                                "restore_backup": "ask"}}}


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def _wipe():
    """An empty approvals table and no latch: every case starts from zero."""
    G._init()
    with closing(G._connect()) as c:
        c.execute("DELETE FROM approvals")
        c.execute("DELETE FROM taint")
    G.clear_taint()


def _insert(card_id, state, *, created, decided=None, action="send_email",
            waited_until=None, prompt="the request's words",
            detail='{"to":"a@example.com"}', decided_by=None):
    with closing(G._connect()) as c:
        c.execute(
            "INSERT INTO approvals (id,action,tier,detail,prompt,state,created,"
            "decided,decided_by,waited_until) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (card_id, action, "ask", detail, prompt, state, created, decided,
             decided_by, waited_until))


def _ids():
    with closing(G._connect()) as c:
        return {r["id"] for r in c.execute("SELECT id FROM approvals")}


def _row(card_id):
    with closing(G._connect()) as c:
        r = c.execute("SELECT * FROM approvals WHERE id=?", (card_id,)).fetchone()
    return dict(r) if r is not None else None


def _broken_prune():
    """A prune that fails the way a locked database would."""
    def fail(_c, now=None):
        raise RuntimeError("database is locked")
    return fail


def t_constant_and_the_prune_itself():
    _wipe()
    now = time.time()
    grace = G.RESOLVED_HISTORY_GRACE_SECONDS
    check("the grace is one named 24-hour constant", grace == 24 * 60 * 60, grace)

    old = now - grace - 600
    # Resolved rows past the grace: every settled state, plus a legacy row whose
    # `decided` is NULL (aged by `created`).
    _insert("old-approved", "approved", created=old - 100, decided=old)
    _insert("old-denied", "denied", created=old - 100, decided=old)
    _insert("old-expired", "expired", created=old - 100, decided=old)
    _insert("old-withdrawn", "withdrawn", created=old - 100, decided=old)
    _insert("old-legacy", "denied", created=old, decided=None)
    # Resolved rows still inside the grace. The third was raised three days ago
    # and settled an hour ago: age is counted from the decision, not from birth.
    _insert("recent-approved", "approved", created=now - 600, decided=now - 60)
    _insert("recent-denied", "denied", created=now - 4800, decided=now - 3600)
    _insert("recent-withdrawn", "withdrawn", created=now - 300, decided=now - 10)
    _insert("recent-from-old-request", "approved", created=now - 3 * grace,
            decided=now - 3600)
    # Pending rows OLDER than the grace: the four ceremonies can wait for as
    # long as the owner needs, and a caller-bounded request may also be old.
    _insert("pending-live", "pending", created=now - 3 * grace,
            waited_until=now + 600, prompt="keep this prompt",
            detail='{"keep":"this detail"}')
    _insert("pending-ceremony", "pending", created=now - 3 * grace,
            action="pair_device", prompt="pair this phone",
            detail='{"device":"phone"}')

    with closing(G._connect()) as c:
        gone = G._prune_resolved(c)
    left = _ids()
    check("the five old resolved rows are deleted", gone == 5, gone)
    check("only the recent resolved rows and the pending rows remain",
          left == {"recent-approved", "recent-denied", "recent-withdrawn",
                   "recent-from-old-request", "pending-live",
                   "pending-ceremony"}, sorted(left))
    check("a pending row keeps its prompt and detail through the prune",
          _row("pending-live")["prompt"] == "keep this prompt"
          and _row("pending-live")["detail"] == '{"keep":"this detail"}',
          _row("pending-live"))
    check("a ceremony card older than the grace is still pending",
          _row("pending-ceremony")["state"] == "pending")

    with closing(G._connect()) as c:
        again = G._prune_resolved(c)
    check("pruning again is a no-op", again == 0 and _ids() == left,
          (again, sorted(_ids())))


def t_the_grace_boundary_is_decided():
    _wipe()
    now = time.time()
    grace = G.RESOLVED_HISTORY_GRACE_SECONDS
    _insert("inside", "denied", created=now - grace - 10, decided=now - grace + 5)
    _insert("outside", "denied", created=now - grace - 10, decided=now - grace - 5)
    with closing(G._connect()) as c:
        gone = G._prune_resolved(c, now=now)
    left = _ids()
    check("a row inside the grace survives", "inside" in left, sorted(left))
    check("...and a row just past the grace is deleted", "outside" not in left,
          sorted(left))
    check("...the boundary prune removed exactly the old one", gone == 1, gone)


def t_history_returns_only_kept_rows_and_prunes():
    _wipe()
    now = time.time()
    grace = G.RESOLVED_HISTORY_GRACE_SECONDS
    _insert("history-old", "approved", created=now - 3 * grace,
            decided=now - grace - 60)
    _insert("history-recent", "denied", created=now - 600, decided=now - 60)
    _insert("history-pending", "pending", created=now - 3 * grace,
            waited_until=now + 600)
    _insert("history-ceremony", "pending", created=now - 3 * grace,
            action="pair_device")

    rows = G.history(50)
    seen = {r["id"] for r in rows}
    check("history() omits an old resolved row", "history-old" not in seen,
          sorted(seen))
    check("...because reading history() pruned it", "history-old" not in _ids(),
          sorted(_ids()))
    check("history() still shows a recent resolved row", "history-recent" in seen,
          sorted(seen))
    check("history() still shows pending rows of any age",
          {"history-pending", "history-ceremony"} <= seen, sorted(seen))
    expected = {"id", "action", "tier", "state", "created", "decided", "decided_by"}
    check("...with the seven columns Activity reads",
          all(set(r) == expected for r in rows),
          [sorted(r) for r in rows])
    one = G.history(1)
    check("history(limit) still limits the kept rows",
          len(one) == 1 and one[0]["id"] in seen, one)

    # A prune that cannot run must not break history(), and the WHERE alone
    # must still keep the old row out of the answer.
    _wipe()
    now = time.time()
    _insert("fail-old", "approved", created=now - 3 * grace,
            decided=now - grace - 60)
    _insert("fail-recent", "approved", created=now - 60, decided=now - 60)
    real = G._prune_resolved
    G._prune_resolved = _broken_prune()
    try:
        rows = G.history(50)
    finally:
        G._prune_resolved = real
    seen = {r["id"] for r in rows}
    check("with the prune failing, history() still returns kept rows",
          "fail-recent" in seen, sorted(seen))
    check("...and still hides the old row from the answer", "fail-old" not in seen,
          sorted(seen))
    check("...while the old row is left for the next successful prune",
          "fail-old" in _ids(), sorted(_ids()))


def t_pending_prunes_without_serving_or_dropping_a_card():
    _wipe()
    now = time.time()
    grace = G.RESOLVED_HISTORY_GRACE_SECONDS
    _insert("pending-old", "approved", created=now - 3 * grace,
            decided=now - grace - 60)
    _insert("pending-recent", "denied", created=now - 600, decided=now - 60)
    _insert("pending-live", "pending", created=now - 3 * grace,
            waited_until=now + 600)
    _insert("pending-ceremony", "pending", created=now - 3 * grace,
            action="pair_device")

    listed = [r["id"] for r in G.pending()]
    check("pending() serves the live cards",
          {"pending-live", "pending-ceremony"} <= set(listed), listed)
    check("...and prunes an old resolved row while doing so",
          "pending-old" not in _ids(), sorted(_ids()))
    check("...while a recent resolved row stays for history()",
          "pending-recent" in _ids(), sorted(_ids()))

    _wipe()
    now = time.time()
    _insert("fail-pending-old", "approved", created=now - 3 * grace,
            decided=now - grace - 60)
    _insert("fail-pending-live", "pending", created=now - 3 * grace,
            waited_until=now + 600)
    real = G._prune_resolved
    G._prune_resolved = _broken_prune()
    try:
        listed = [r["id"] for r in G.pending()]
        error = None
    except Exception as exc:                        # pragma: no cover
        listed, error = [], exc
    finally:
        G._prune_resolved = real
    check("with the prune failing, pending() still answers",
          error is None and listed == ["fail-pending-live"], (error, listed))
    check("...and its row is still there", "fail-pending-live" in _ids(),
          sorted(_ids()))


def t_start_up_prunes_and_a_failed_prune_does_not_stop_it():
    _wipe()
    now = time.time()
    grace = G.RESOLVED_HISTORY_GRACE_SECONDS
    _insert("init-old", "expired", created=now - 3 * grace,
            decided=now - grace - 60)
    _insert("init-pending", "pending", created=now - 3 * grace,
            waited_until=now + 600)
    _insert("init-ceremony", "pending", created=now - 3 * grace,
            action="pair_device")
    G._inited = False
    G._init()
    check("start-up prunes an old resolved row", "init-old" not in _ids(),
          sorted(_ids()))
    check("...and leaves pending rows of any age alone",
          {"init-pending", "init-ceremony"} <= _ids(), sorted(_ids()))
    check("...and marks the gate started", G._inited is True)

    _wipe()
    now = time.time()
    _insert("init-fail-old", "approved", created=now - 3 * grace,
            decided=now - grace - 60)
    _insert("init-fail-pending", "pending", created=now - 3 * grace,
            waited_until=now + 600)
    real = G._prune_resolved
    G._prune_resolved = _broken_prune()
    try:
        G._inited = False
        G._init()
        started = G._inited
        error = None
    except Exception as exc:                        # pragma: no cover
        started, error = False, exc
    finally:
        G._prune_resolved = real
    check("a start-up prune that fails does not stop the gate starting",
          error is None and started is True, (error, started))
    check("...the pending row is still there", "init-fail-pending" in _ids(),
          sorted(_ids()))
    check("...and the old row is left for the next successful prune",
          "init-fail-old" in _ids(), sorted(_ids()))


def t_the_taint_latch_is_untouched():
    _wipe()
    now = time.time()
    grace = G.RESOLVED_HISTORY_GRACE_SECONDS
    check("the latch is off before the case", G.taint_active() is False)
    check("latch_taint latches", G.latch_taint(minutes=30, why="retention test") is True)

    def taint_rows():
        with closing(G._connect()) as c:
            return [tuple(r) for r in c.execute(
                "SELECT key, until, why FROM taint ORDER BY key")]

    before = taint_rows()
    _insert("taint-old", "approved", created=now - 3 * grace,
            decided=now - grace - 60)
    _insert("taint-pending", "pending", created=now - 3 * grace,
            waited_until=now + 600)
    with closing(G._connect()) as c:
        gone = G._prune_resolved(c)
    after = taint_rows()
    check("the prune deleted the old approval row",
          gone == 1 and "taint-old" not in _ids(), (gone, sorted(_ids())))
    check("...and the taint latch is byte for byte what it was",
          after == before and len(after) == 1, (before, after))
    check("...and taint_active() is still True", G.taint_active() is True)
    check("the pending row is still there beside the latch",
          "taint-pending" in _ids(), sorted(_ids()))
    check("clear_taint still works after a prune",
          G.clear_taint() is True and G.taint_active() is False)


def t_pruning_an_old_row_cannot_break_a_waiting_request():
    _wipe()
    now = time.time()
    grace = G.RESOLVED_HISTORY_GRACE_SECONDS
    _insert("wait-old-approved", "approved", created=now - 3 * grace,
            decided=now - grace - 60)
    _insert("wait-old-expired", "expired", created=now - 3 * grace,
            decided=now - grace - 30)

    box = {}

    def wait():
        try:
            box["v"] = G.check("send_email", {"to": "a@example.com"},
                               prompt="Send the report?", timeout=15.0,
                               framework=TIERS)
        except Exception as exc:                    # pragma: no cover
            box["error"] = exc

    t = threading.Thread(target=wait, name="prune-waiting-request", daemon=True)
    t.start()
    rid, deadline = None, time.time() + 8
    while time.time() < deadline and rid is None:
        with closing(G._connect()) as c:
            row = c.execute(
                "SELECT id FROM approvals WHERE action='send_email'"
                " AND state='pending'").fetchone()
        if row is not None:
            rid = row["id"]
        else:
            time.sleep(0.02)
    check("the waiting request raised its card", rid is not None, box)
    if rid is not None:
        served = {r["id"] for r in G.pending()}
        seen = {r["id"] for r in G.history(50)}
        left = _ids()
        check("the old resolved rows are pruned while the request waits",
              "wait-old-approved" not in left and "wait-old-expired" not in left,
              sorted(left))
        check("...the waiting card is still served by pending()", rid in served,
              sorted(served))
        check("...and still returned by history()", rid in seen, sorted(seen))
        check("...and its row is still pending", _row(rid)["state"] == "pending",
              _row(rid))
        OWNER.stamp(rid, "send_email")
        check("the waiting card can still be approved",
              G.decide(rid, True, by="test") is True)
    t.join(20)
    v = box.get("v")
    check("the waiting request ran on the approval and was allowed",
          bool(v) and v.allowed is True and v.outcome == "approved",
          (v, box.get("error")))
    if t.is_alive():                                # pragma: no cover
        check("the waiting thread finished", False, "still alive")


def main() -> int:
    try:
        t_constant_and_the_prune_itself()
        t_the_grace_boundary_is_decided()
        t_history_returns_only_kept_rows_and_prunes()
        t_pending_prunes_without_serving_or_dropping_a_card()
        t_start_up_prunes_and_a_failed_prune_does_not_stop_it()
        t_the_taint_latch_is_untouched()
        t_pruning_an_old_row_cannot_break_a_waiting_request()
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
