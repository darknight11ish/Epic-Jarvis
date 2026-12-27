#!/usr/bin/env python3
"""test_github_mode_router.py - full GitHub mode changes nothing about what may
go to a cloud AI.

    py -3 -B backend/test_github_mode_router.py

From 2026-11-25 to 2026-12-27 GitHub mode was also a second standing yes at the
router's cloud gate. The owner's one "Cloud help" setting removed that: GitHub
mode keeps its tools and its fewer cards, and a GitHub question is offered to
the cloud (or kept here) exactly like any other question. No network and no
model: `jarvis_router.choose()` is the real shipped module, and the settings
folder is a temporary one.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-ghmode-router-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(_TMP)
# A two-strike coding turn is the "debugging" kind (jarvis_cloud_kinds,
# 2026-12-19), and code reaches the cloud only through its code route's
# service - OpenRouter by default, never DeepSeek. This suite is not about the
# route, so its scratch PC has OpenRouter chosen; test_cloud_kinds.py proves
# the route refusal itself.
(_TMP / "cloud-choice.json").write_text('{"provider": "openrouter_api"}', encoding="utf-8")
os.environ["JARVIS_LOG_DIR"] = str(_TMP / "logs")
os.environ["JARVIS_SUITE_RUNNING"] = "1"
os.environ["JARVIS_NTFY_TOPIC"] = ""
os.environ["JARVIS_NTFY_SERVER"] = ""
os.environ["JARVIS_FRAMEWORK_TOML"] = str(_TMP / "jarvis-framework.toml")
(_TMP / "jarvis-framework.toml").write_bytes(
    (HERE / "rebuilt" / "jarvis-framework.toml").read_bytes())

sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_router.py", "jarvis_presets.py", "jarvis_asks_first.py")
if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))

import jarvis_presets as P  # noqa: E402
import jarvis_router as RT  # noqa: E402

# 2026-12-11: choose() now HOLDS an automatic yes until the exact words have been
# shown (the owner's ruling; test_cloud_check.py proves the hold). This suite
# tests the gates, not that card, so it says the words were shown.
_choose_unheld = RT.choose
RT.choose = lambda *a, **k: _choose_unheld(*a, **{"words_shown": True, **k})

PASSED, FAILED, SKIPPED = [], [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok    " if cond else "FAIL  ") + name
          + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    SKIPPED.append(why)
    print(f"skip  {why}")


LOCAL = "qwen3.5:9b"
LANES = ["jarvis-escalate"]
#: Long and clause-heavy, so only gate 6 can stop it.
HARD = ("Explain in detail how the three-body problem differs from the two-body "
        "problem, and why the difference matters for predicting orbits.")
#: The same length, about GitHub work.
GH = ("Explain in detail, step by step, why the merge of pull request 44 in "
      "owner/repo failed the CI checks and what the trade-offs are in rebasing it.")
#: Short: the complexity gate answers before gate 6 can be reached.
SHORT_GH = "merge pr 44"


def choose(query, **kw):
    return RT.choose(query, local_model=LOCAL, lanes=list(LANES), **kw)


class SpentBudget:
    def allows_cloud(self):
        return False

    def day_exceeded(self):
        return True


def fresh():
    for p in (P._github_mode_path(), _TMP / "cloud-help.json"):
        try:
            p.unlink()
        except OSError:
            pass


def t_the_mode_changes_no_answer_at_all():
    fresh()
    off = [choose(q) for q in (GH, HARD, SHORT_GH)]
    P.write_github_mode(True)
    try:
        on = [choose(q) for q in (GH, HARD, SHORT_GH)]
        for q, x, y in zip((GH, HARD, SHORT_GH), off, on):
            check(f"mode on or off, the same decision: {q[:30]!r}",
                  (x.gate, x.lane, x.offer, x.auto) == (y.gate, y.lane, y.offer, y.auto),
                  (x.as_dict(), y.as_dict()))
        check("... a hard GitHub question is only offered",
              on[0].gate == "offer" and on[0].auto is False, on[0].as_dict())
        check("... and no reason names GitHub mode",
              all("GitHub mode" not in d.reason for d in on), [d.reason for d in on])
        check("the router has no reader of the mode file",
              not hasattr(RT, "github_mode_escalation")
              and not hasattr(RT, "github_shaped_turn"))
        helpfile = _TMP / "cloud-help.json"
        helpfile.write_text('{"mode": "off"}', encoding="utf-8")
        d = choose(GH, owner_said_yes=True)
        check("with Cloud help Off, the mode sends nothing",
              P.escalate_on() is False and d.gate == "cloud_off", d.as_dict())
        helpfile.unlink()
        d = choose(GH, owner_said_yes=True)
        check("his own tap still sends it", d.gate == "escalate" and d.auto is False,
              d.as_dict())
    finally:
        fresh()


def t_every_privacy_gate_still_answers_local_with_the_mode_on():
    fresh()
    P.write_github_mode(True)
    try:
        real_lockdown = RT.lockdown_on
        RT.lockdown_on = lambda: True
        try:
            d = choose(GH, owner_said_yes=True)
            check("Lockdown: local, unconditionally", d.gate == "lockdown", d.gate)
        finally:
            RT.lockdown_on = real_lockdown
        cases = (
            ("taint", dict(conversation_tainted=True)),
            ("image", dict(has_image=True)),
            ("file", dict(has_file=True)),
            ("screen", dict(has_screen=True)),
        )
        for gate, kw in cases:
            d = choose(GH, owner_said_yes=True, **kw)
            check(f"{gate}: local, before gate 6", d.gate == gate, d.gate)
        d = choose("What is my bank password? " + GH, owner_said_yes=True)
        check("private topic: local", d.gate == "private", d.gate)
        d = choose("merge PR 44 with sk-live-0123456789abcdef0123456789abcdef",
                   owner_said_yes=True)
        check("a pasted secret: local", d.gate == "secret", d.gate)
        d = choose("merge the pull request in my own repository", owner_said_yes=True)
        check("a question about this PC's own repository: local at self_repo",
              d.gate == "self_repo", d.gate)
    finally:
        fresh()


def main():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("t_") and callable(v)]
    for t in tests:
        print(f"\n--- {t.__name__} ---")
        try:
            t()
        except Exception as exc:                            # noqa: BLE001
            import traceback
            traceback.print_exc()
            check(f"{t.__name__} ran to the end", False, repr(exc))
    fresh()
    shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed checks:")
        for name in FAILED:
            print(f"  {name}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
