"""test_quiet_cloud_offer.py - the cloud is offered when a SHORT question's
local answer fails, and only a tap that carries that failed answer sends it.

    python3 backend/test_quiet_cloud_offer.py

PROVES (2026-12-12, "offer the cloud when the local answer fails, even on a
short question"):

  * an easy question that cleared every privacy gate stays on this PC
    (gate "complexity", exactly as before) and now names, in
    `offer_if_failed`, the lane an app may offer IF the local answer then
    fails its quick check;
  * no such name on a privacy gate, with no cloud lane, or with no budget;
  * a client's `cloud_yes` ALONE still keeps an easy question here - the HUD
    sends that flag while the PC's box is on, so a standing box must not send
    every short question out;
  * the tap carries the failed local answer: `choose()` re-checks it on this
    PC, a failing one escalates, a good one stays local ("checked");
  * the route (f01-manual-lane-gate.patch, the last patch writing that call)
    passes `local_answer` and `local_finish` to `choose()` from the request.
Pure functions plus the real `jarvis_router.choose()`; no socket, no model.
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRATCH = Path(tempfile.mkdtemp(prefix="jarvis-quiet-offer-"))
for k in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[k] = str(SCRATCH)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))

import jarvis_router as RT  # noqa: E402

FAILED, PASSED = [], []
LOCAL, CLOUD = "qwen3.5:9b", RT.CLOUD_LANE
EASY = "What is a semicolon?"
GOOD = "A semicolon joins two related clauses. " * 3
BAD = "I don't know."


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def choose(q, **kw):
    a = dict(local_model=LOCAL, lanes=[CLOUD], budget=RT.Budget(path=None))
    a.update(kw)
    return RT.choose(q, **a)


class Stub:
    def __init__(self, **fns): self.fns = fns
    def __enter__(self):
        self.old = {k: getattr(RT, k) for k in self.fns}
        for k, v in self.fns.items(): setattr(RT, k, v)
    def __exit__(self, *e):
        for k, v in self.old.items(): setattr(RT, k, v)


QUIET = dict(lockdown_on=lambda: False, standing_escalation=lambda: False)


class NoRoom:
    def allows_cloud(self): return False
    def day_exceeded(self): return True


def t_the_quiet_offer():
    with Stub(**QUIET):
        d = choose(EASY)
        check("an easy question stays on this PC, gate 'complexity' as before",
              d.gate == "complexity" and d.lane == LOCAL, (d.gate, d.lane))
        check("... and names the lane an app may offer if the answer fails",
              d.offer_if_failed == CLOUD and d.as_dict().get("offer_if_failed") == CLOUD, d.as_dict())
        check("... while `offer` itself stays empty, so no old reader shows a card",
              d.offer == "", d.offer)
        d = choose("what is my password")
        check("a privacy gate names nothing", d.gate == "private" and "offer_if_failed" not in d.as_dict(), d.as_dict())
        d = choose(EASY, lanes=[])
        check("no cloud lane: nothing named", "offer_if_failed" not in d.as_dict(), d.as_dict())
        d = choose(EASY, budget=NoRoom())
        check("no budget left: nothing named, so the app never offers a refusal",
              d.gate == "complexity" and "offer_if_failed" not in d.as_dict(), d.as_dict())
        d = choose(EASY, has_image=True)
        check("a picture names nothing", d.gate == "image" and "offer_if_failed" not in d.as_dict(), d.as_dict())


def t_only_the_tap_sends():
    with Stub(**QUIET):
        d = choose(EASY, owner_said_yes=True)
        check("cloud_yes ALONE keeps an easy question here (the HUD's box sends it every time)",
              d.gate == "complexity" and d.lane == LOCAL, (d.gate, d.lane))
        d = choose(EASY, owner_said_yes=True, local_answer=BAD, local_finish="stop")
        check("the tap with the FAILED answer escalates", d.gate == "escalate" and d.lane == CLOUD, (d.gate, d.reason))
        check("... and is a click, not an automatic send", d.auto is False, d.auto)
        d = choose(EASY, owner_said_yes=True, local_answer=GOOD, local_finish="stop")
        check("a GOOD answer sent back stays local, whatever the flag says",
              d.gate == "checked" and d.lane == LOCAL, (d.gate, d.lane))
        d = choose(EASY, local_answer=BAD, local_finish="stop")
        check("a failed answer with no tap is only an offer", d.gate == "offer" and d.offer == CLOUD, d.gate)
        d = choose("what is my password", owner_said_yes=True, local_answer="", local_finish="")
        check("a tap with a failed answer cannot lift a privacy gate", d.gate == "private" and d.lane == LOCAL, d.gate)


def t_the_route_passes_the_answer():
    text = (HERE / "f01-manual-lane-gate.patch").read_text(encoding="utf-8")
    added = [l[1:] for l in text.splitlines() if l.startswith("+") and not l.startswith("+++")]
    check("the route passes local_answer from the request, only when it is text",
          any('local_answer=(body.get("local_answer") if isinstance(body.get("local_answer"), str) else None)' in l
              for l in added))
    check("... and its finish reason, bounded",
          any('local_finish=str(body.get("local_finish") or "")[:40]' in l for l in added))


def t_twins():
    a = (HERE / "rebuilt" / "jarvis_router.py").read_bytes()
    b = (HERE.parent / "jarvis-backend" / "jarvis_router.py").read_bytes()
    check("the router's twin in the published base is identical", a == b)


TESTS = [t_the_quiet_offer, t_only_the_tap_sends, t_the_route_passes_the_answer, t_twins]


def main() -> int:
    for fn in TESTS:
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(f"{fn.__name__} raised"); traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
