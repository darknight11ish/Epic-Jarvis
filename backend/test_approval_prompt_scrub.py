"""An approval card that expires or is withdrawn keeps no prompt or detail.

    python -B backend/test_approval_prompt_scrub.py

decide() clears prompt/detail on a yes or no. The read-time expiry sweep and a
withdrawal used to change only the state, so a timed-out or cancelled card
kept its full prompt and detail for ever. This drives the published base
directly, with its own scratch database and no product code from this PC.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
import types
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "jarvis-backend"

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def main() -> int:
    cfg = Path(tempfile.mkdtemp(prefix="jarvis-approval-scrub-"))
    os.environ["JARVIS_APPROVALS_DB"] = str(cfg / "approvals.db")
    os.environ["JARVIS_NTFY_TOPIC"] = ""
    os.environ["JARVIS_NTFY_SERVER"] = ""

    fw = types.ModuleType("jarvis_framework")
    fw.CONFIG_DIR = cfg
    fw.LOG_DIR = cfg
    fw.load_framework = lambda: {
        "logging": {"redact_private_content_in_logs": True},
        "autonomy": {"unknown_action_tier": "ask", "approval_timeout_seconds": 900,
                     "tiers": {"send_email": "ask", "pair_device": "ask"}},
    }
    fw.audit_log = lambda *a, **k: None
    sys.modules["jarvis_framework"] = fw
    sys.path.insert(0, str(BASE))

    import jarvis_gate as G

    G._init()
    now = time.time()

    with closing(G._connect()) as c:
        c.execute(
            "INSERT INTO approvals (id,action,tier,detail,prompt,state,created,waited_until)"
            " VALUES (?,?,?,?,?,?,?,?)",
            ("expired-card", "send_email", "ask", '{"to":"a@example.com"}',
             "Send the report to a@example.com", "pending", now - 200, now - 120))
        G._expire_overdue(c)
    with closing(G._connect()) as c:
        row = c.execute(
            "SELECT state,prompt,detail FROM approvals WHERE id='expired-card'").fetchone()
    check("an expired card is marked expired", row["state"] == "expired", dict(row))
    check("...and keeps no prompt or detail", row["prompt"] is None and row["detail"] is None,
          dict(row))

    with closing(G._connect()) as c:
        c.execute(
            "INSERT INTO approvals (id,action,tier,detail,prompt,state,created,waited_until)"
            " VALUES (?,?,?,?,?,?,?,?)",
            ("withdrawn-card", "pair_device", "ask", '{"device":"phone"}',
             "Pair this phone", "pending", now - 10, None))
    check("withdraw reports that it removed a live card",
          G.withdraw("withdrawn-card", "test") is True)
    with closing(G._connect()) as c:
        row = c.execute(
            "SELECT state,prompt,detail FROM approvals WHERE id='withdrawn-card'").fetchone()
    check("a withdrawn card is marked expired", row["state"] == "expired", dict(row))
    check("...and keeps no prompt or detail", row["prompt"] is None and row["detail"] is None,
          dict(row))

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    shutil.rmtree(cfg, ignore_errors=True)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
