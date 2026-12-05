"""test_jobs_restart_said.py - a job started again says so in its name (2026-12-04)."""
import tempfile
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
    J.shutdown()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
