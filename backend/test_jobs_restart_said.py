"""test_jobs_restart_said.py - a job started again says so in its name (2026-12-04)."""
import tempfile
import time
from pathlib import Path

import jarvis_jobs as J

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"\n        {detail}"))


def main() -> int:
    J.shutdown()
    J.DB_PATH = Path(tempfile.mkdtemp(prefix="restart-")) / "jobs.db"
    J._inited = False
    J.register("made_up", lambda ctx, params: {}, readonly=True)
    job = J.create("made_up", label="Look something up")
    jid = job if isinstance(job, str) else job["id"]

    def die(c):
        c.execute("UPDATE jobs SET state='running', heartbeat=0, attempts=1 WHERE id=?", (jid,))

    for _ in range(2):
        J._write(die)
        J._write(J._reclaim)
    row = J.get(jid)
    check("the job is queued again", row["state"] == "queued", row)
    check("its name says it was restarted, once",
          row["label"] == J.RESTARTED_PREFIX + "Look something up", row["label"])

    # A row marked running that never started and never beat (2026-12-13: one
    # sat in the owner's progress box for four weeks, because `heartbeat < ?`
    # is never true of NULL).
    old = time.time() - 27 * 86400
    never = J.create("made_up", label="watch the repo")
    nid = never if isinstance(never, str) else never["id"]

    def never_ran(c):
        c.execute("UPDATE jobs SET state='running', started=NULL, heartbeat=NULL, "
                  "created=? WHERE id=?", (old, nid))
    J._write(never_ran)
    J._write(J._reclaim)
    row = J.get(nid)
    check("a row that never ran is cleared on start-up, as failed, not requeued",
          row["state"] == "failed" and "never started" in (row.get("error") or ""), row)
    check("... and its name does not claim a restart",
          not row["label"].startswith(J.RESTARTED_PREFIX), row["label"])

    # Cancel in Work clears a quiet running row at once, not only flags it.
    quiet = J.create("made_up", label="Quiet one")
    qid = quiet if isinstance(quiet, str) else quiet["id"]

    def gone_quiet(c):
        c.execute("UPDATE jobs SET state='running', started=?, heartbeat=? WHERE id=?",
                  (old, old, qid))
    J._write(gone_quiet)
    J.cancel(qid)
    check("cancelling a running job that went quiet ends it straight away",
          J.get(qid)["state"] == "cancelled", J.get(qid))

    live = J.create("made_up", label="Live one")
    lid = live if isinstance(live, str) else live["id"]

    def still_beating(c):
        c.execute("UPDATE jobs SET state='running', started=?, heartbeat=? WHERE id=?",
                  (time.time(), time.time(), lid))
    J._write(still_beating)
    J.cancel(lid)
    row = J.get(lid)
    check("... while a job still beating is only flagged, for its runner to see",
          row["state"] == "running" and row["cancel"] == 1, row)
    J.shutdown()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
