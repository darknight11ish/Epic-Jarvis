#!/usr/bin/env python3
"""test_schedule_upcoming.py - the ONE "Coming up" read both apps use (PR-S2).

WHAT THIS PROVES. `jarvis_schedule_upcoming.upcoming()` is the only place the
"today / tomorrow / this week / overdue" arithmetic lives. A fake scheduler is
injected (no real DB, no clock, no network), so each group, the overdue flag,
the cap and the empty case are checked exactly. The HUD route is proved the way
every other route patch is: the patch is applied to the state the stack leaves
before it, must compile, must carry the same origin/token checks as
/api/schedule, and must reverse cleanly - no live backend, no card, no write.

Run with no ambient JARVIS_BACKEND (as run_suites.py does by default).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    if not cond:
        print(f"FAIL  {name}\n      {detail}")


def skip(name, why):
    print(f"skip  {name} - {why}")


def main():
    import jarvis_schedule_upcoming as UP
    import jarvis_schedule as S

    # ---- a fake scheduler: the clock and the three reads it provides ------
    class Fake:
        def __init__(self, now, listed, went):
            self._now, self._listed, self._went = now, listed, went

        def now(self):
            return self._now

        def listed(self):
            return list(self._listed)

        def went_off(self, now=None):
            return list(self._went)

    real_get = S.get
    real_tz = getattr(S, "_tz_name", None)
    base = datetime(2026, 11, 30, 9, 0, 0)

    def ts(d):
        return d.timestamp()

    def run(fake):
        S.get = lambda: fake
        try:
            return UP.upcoming()
        finally:
            S.get = real_get

    today_job = {"id": "a", "kind": "reminder", "text": "ring Alex",
                 "state": "active", "due": ts(base + timedelta(hours=2)),
                 "created": ts(base), "source": "typed", "repeats": False,
                 "when": "in 2 hours"}
    tomorrow_job = {"id": "b", "kind": "alarm", "text": "wake up",
                    "state": "active",
                    "due": ts(base + timedelta(days=1, hours=1)),
                    "created": ts(base), "source": "voice", "repeats": False,
                    "when": "tomorrow at 10:00"}
    week_job = {"id": "c", "kind": "reminder", "text": "water plants",
                "state": "active",
                "due": ts(base + timedelta(days=4, hours=2)),
                "created": ts(base), "source": "typed", "repeats": True,
                "when": "in 4 days", "next": ["Monday 09:00"]}
    far_job = {"id": "d", "kind": "reminder", "text": "taxes",
               "state": "active",
               "due": ts(base + timedelta(days=30)),
               "created": ts(base), "source": "typed", "repeats": False}
    paused_job = {"id": "e", "kind": "reminder", "text": "paused one",
                  "state": "paused", "due": None, "created": ts(base),
                  "source": "typed", "repeats": False}
    past_job = {"id": "f", "kind": "timer", "text": "pasta",
                "state": "active",
                "due": ts(base - timedelta(minutes=5)),
                "created": ts(base), "source": "typed", "repeats": False}
    gone = {"id": "g", "kind": "reminder", "text": "missed call",
            "state": "fired",
            "due": ts(base - timedelta(hours=1)), "created": ts(base),
            "source": "typed", "repeats": False,
            "fired_at": ts(base - timedelta(minutes=45)), "age_s": 2700.0,
            "late": False, "went_off_at": "08:15",
            "missed": "missed at 08:00"}

    got = run(Fake(ts(base), [today_job, tomorrow_job, week_job, far_job,
                              paused_job, past_job], [gone]))
    check("the document says it is available, and carries the PC's own clock",
          got.get("available") is True and got.get("now") == ts(base)
          and bool(got.get("generated_at")), got)
    check("today / tomorrow / this_week / overdue are all lists",
          all(isinstance(got.get(k), list)
              for k in ("today", "tomorrow", "this_week", "overdue")))
    check("today holds the one due later that same day",
          [e["id"] for e in got["today"]] == ["a"], got["today"])
    check("tomorrow holds the next day's",
          [e["id"] for e in got["tomorrow"]] == ["b"], got["tomorrow"])
    check("this_week holds the rest of the seven days and NOT the far one",
          [e["id"] for e in got["this_week"]] == ["c"], got["this_week"])
    check("an active job whose time already passed is OVERDUE, not today",
          any(e["id"] == "f" and e.get("overdue") for e in got["overdue"])
          and all(e["id"] != "f" for e in got["today"]), got["overdue"])
    check("a fired one is in overdue with its age and its own words",
          any(e["id"] == "g" and e.get("overdue") for e in got["overdue"])
          and any(e.get("age_s") == 2700.0 and e.get("went_off_at") == "08:15"
                  for e in got["overdue"]), got["overdue"])
    check("paused jobs with no time, and jobs past the window, are left out",
          all(e["id"] not in ("d", "e") for k in
              ("today", "tomorrow", "this_week")
              for e in got[k]),
          [e["id"] for k in ("today", "tomorrow", "this_week")
           for e in got[k]])
    entry = got["today"][0]
    check("every entry carries the fields both apps draw",
          all(k in entry for k in ("id", "kind", "text", "state", "due_iso",
                                   "repeats", "source")) and
          entry["due_iso"].startswith("2026-11-30T"), entry)
    check("the count and the limit are the document's own",
          got["count"] == len(got["overdue"]) + len(got["today"])
          + len(got["tomorrow"]) + len(got["this_week"])
          and got["limit"] == UP.MAX_ENTRIES and got["truncated"] is False,
          got.get("count"))
    check("the read hands no note text and carries the next runs it was given",
          entry.get("when") == "in 2 hours"
          and got["this_week"][0].get("next") == ["Monday 09:00"], entry)

    empty = run(Fake(ts(base), [], []))
    check("an empty scheduler is an empty, available document",
          empty["available"] is True and empty["count"] == 0
          and empty["today"] == [] and empty["overdue"] == [], empty)

    many = [dict(today_job, id=f"j{i}",
                 due=ts(base + timedelta(minutes=30 + i)))
            for i in range(60)]
    capped = run(Fake(ts(base), many, []))
    check("more than the cap is cut to the limit and truncated says so",
          capped["count"] == UP.MAX_ENTRIES and capped["truncated"] is True
          and len(capped["today"]) == UP.MAX_ENTRIES, capped["count"])

    # ---- handle_get: 200 for a real read, 503 with the NAME only --------
    S.get = lambda: Fake(ts(base), [today_job], [])
    try:
        code, out = UP.handle_get("")
        check("handle_get answers 200 with the read",
              code == 200 and out.get("available") is True
              and out["today"][0]["id"] == "a", (code, out))
    finally:
        S.get = real_get
    real_upcoming = UP.upcoming

    def boom(*a, **k):
        raise RuntimeError("a message that could quote a row")
    UP.upcoming = boom
    try:
        code, out = UP.handle_get("")
        check("a failure is 503, says available:false, and leaks no message",
              code == 503 and out.get("available") is False
              and out.get("error") == "RuntimeError"
              and "quote a row" not in str(out), (code, out))
    finally:
        UP.upcoming = real_upcoming

    # ---- the HUD route: one patch, same checks as /api/schedule ---------
    _route_patch()

    _deploy_rule()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


#: Patches from before this check (2026-12-27): their addresses were all found on
#: the owner's PC that day, so they have no rule. Do not add to this list.
ADDS_ROUTE_WITHOUT_RULE = {
    "accounts.patch",
    "appearance.patch",
    "asks-first.patch",
    "attention-settings.patch",
    "big-coder.patch",
    "big-model.patch",
    "chat-history.patch",
    "data-health.patch",
    "draft-email.patch",
    "email-send.patch",
    "feedback.patch",
    "focus.patch",
    "hardware.patch",
    "limits-read.patch",
    "limits-settings.patch",
    "manner.patch",
    "memory-entities.patch",
    "memory-erase.patch",
    "memory-intake.patch",
    "memory-pane.patch",
    "memory-profile.patch",
    "memory-shared.patch",
    "note-capture.patch",
    "phone-apps.patch",
    "power-mode.patch",
    "prompt-coach.patch",
    "reach.patch",
    "sayable.patch",
    "schedule.patch",
    "second-card-suggest.patch",
    "second-card.patch",
    "skill-suggest.patch",
    "task-control.patch",
    "tasks.patch",
    "temporary-chat.patch",
    "thinking.patch",
    "tools-enable.patch",
    "voice-enroll.patch",
    "voice-flow.patch",
    "voice-turn.patch",
    "voices.patch",
    "web-search.patch",
    "wiki.patch",
    "work.patch",
}


def _route_patch():
    import _stack
    patch = (HERE / "schedule-upcoming.patch").read_text(encoding="utf-8")
    check("the route patch is ONE hunk in jarvis_hud.py, no new file",
          patch.count("\n@@ ") == 1 and "--- a/jarvis_hud.py" in patch
          and "--- a/" not in patch.replace("--- a/jarvis_hud.py", ""), patch[:120])
    order = _stack.order()
    check("the patch is in the install order", "schedule-upcoming.patch" in order,
          order[-4:])
    check("... immediately before plugin-loader.patch, which stays last",
          order.index("schedule-upcoming.patch") + 1 == len(order) - 1
          and order[-1] == "plugin-loader.patch", order[-4:])
    before, log = _stack.stand_in("jarvis_hud.py", order[:order.index("schedule-upcoming.patch")])
    check("the HUD state before this patch can be built from the stack",
          before is not None, "; ".join(log))
    if before is None:
        return
    # The real proof: apply and reverse on a copy, as the other patch tests do.
    git = shutil.which("git")
    if not git:
        skip("the route patch applies and reverses", "git is not installed")
        return
    d = Path(tempfile.mkdtemp(prefix="sched-upcoming-test-"))
    try:
        (d / "jarvis_hud.py").write_text(before, encoding="utf-8", newline="\n")
        (d / "p.patch").write_text(patch, encoding="utf-8", newline="\n")
        r = subprocess.run([git, "apply", "--include", "jarvis_hud.py", "p.patch"],
                           cwd=d, capture_output=True, text=True)
        check("the route patch applies to the stack's own state", r.returncode == 0, r.stderr)
        if r.returncode == 0:
            after_text = (d / "jarvis_hud.py").read_text(encoding="utf-8")
            i = after_text.index('        if path == "/api/schedule/upcoming":')
            blk = after_text[i:after_text.index('        if path == "/api/briefing":', i)]
            check("the route checks origin and token, then hands over",
                  "_origin_ok(self)" in blk and "_token_ok(self)" in blk
                  and "jarvis_schedule_upcoming.handle_get(" in blk, blk[:200])
            try:
                compile("def f(self, path):\n" + blk, "<route>", "exec")
                check("the route block compiles", True)
            except SyntaxError as exc:
                check("the route block compiles", False, str(exc))
            r = subprocess.run([git, "apply", "-R", "--include", "jarvis_hud.py", "p.patch"],
                               cwd=d, capture_output=True, text=True)
            check("... and it reverses cleanly",
                  r.returncode == 0 and (d / "jarvis_hud.py").read_text(encoding="utf-8") == before,
                  r.stderr)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _deploy_rule():
    """The update tool must add the route to a PC that lacks it (2026-12-27: one
    common line, `if not _token_ok(self):`, was enough to call it present)."""
    import importlib.util
    path = HERE.parent / "tools" / "reconcile_live_backend.py"
    if not path.is_file():
        skip("the update tool carries the route", "no tools folder here")
        return
    spec = importlib.util.spec_from_file_location("reconcile_up", path)
    R = importlib.util.module_from_spec(spec)
    sys.modules["reconcile_up"] = R
    spec.loader.exec_module(R)
    name = "schedule-upcoming.patch"
    patch = (HERE / name).read_text(encoding="utf-8")
    added = R.parse_patch_files(patch)["jarvis_hud.py"]["added"]
    pre = R.patch_pre_image(patch, "jarvis_hud.py")
    without = "            if not _token_ok(self):\n"
    state, _ = R.patch_presence(name, "jarvis_hud.py", added, without,
                                pre_image=pre)
    check("a PC without the route is not 'already present'", state == R.ABSENT, state)
    state, _ = R.patch_presence(name, "jarvis_hud.py", added, "\n".join(added),
                                pre_image=pre)
    check("a PC with the route is left alone", state == R.PRESENT, state)

    # The same trap for the next one: a patch that adds an address needs its own
    # rule in DELTA_TABLE, or the tool may call it present without adding it.
    import re
    import _stack
    missing = []
    for other in _stack.order():
        text = (HERE / other).read_text(encoding="utf-8")
        new = R.parse_patch_files(text).get("jarvis_hud.py", {}).get("added") or []
        old = R.patch_pre_image(text, "jarvis_hud.py")
        routes = {r for line in new if not line.strip().startswith("#")
                  for r in re.findall(r'"(/api/[a-z0-9_/-]+)"', line) if r not in old}
        if routes and "jarvis_hud.py" not in R.DELTA_TABLE.get(other, {}):
            missing.append(other)
    fresh = sorted(set(missing) - ADDS_ROUTE_WITHOUT_RULE)
    check("every new patch that adds an address has its own DELTA_TABLE rule",
          not fresh, fresh)

if __name__ == "__main__":
    sys.exit(main())
