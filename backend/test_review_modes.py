"""jarvis_review_modes: WHEN the self-review may start by itself.

Run: python3 test_review_modes.py
"""
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import _where

_where.require_shipped("jarvis_review_runner.py", "jarvis_review_steps.py", "jarvis_review_modes.py")
TMP = tempfile.mkdtemp(prefix="review_modes_")
os.environ["OPENJARVIS_CONFIG_DIR"] = TMP

import jarvis_review_runner as R  # noqa: E402
import jarvis_review_modes as M  # noqa: E402

R._config_dir = lambda: Path(TMP)
FAILS = []


RAN = []
def check(name, cond):
    RAN.append(name)
    print(("  ok   " if cond else "  FAIL ") + name)
    if not cond:
        FAILS.append(name)


def at(h, m=0):
    return datetime(2026, 12, 21, h, m)


QUIET = ("22:00", "07:00")
sig = dict(power=lambda: "active", chatting=lambda: False, busy=lambda: "",
           idle=lambda: 900.0, quiet=lambda n: M.in_quiet_hours(n, QUIET))

check("by default only when asked", M.modes() == {"quiet_idle": False, "any_idle": False})
ok, why = M.may_start(**sig)
check("so nothing starts by itself", not ok and why == "only when asked")

quiet = {"quiet_idle": True, "any_idle": False}
anyi = {"quiet_idle": False, "any_idle": True}
both = {"quiet_idle": True, "any_idle": True}
check("quiet hours: starts at night when idle", M.may_start(chosen=quiet, now=at(2), **sig)[0])
check("quiet hours: not in the afternoon", M.may_start(chosen=quiet, now=at(15), **sig) == (False, "it is not quiet hours"))
check("whenever idle: starts in the afternoon", M.may_start(chosen=anyi, now=at(15), **sig)[0])
check("combined: the wider one wins", M.may_start(chosen=both, now=at(15), **sig)[0])
check("the window crosses midnight", M.in_quiet_hours(at(23, 30), QUIET) and M.in_quiet_hours(at(6, 59), QUIET)
      and not M.in_quiet_hours(at(7), QUIET))

s2 = dict(sig, idle=lambda: 60.0)
check("not while somebody used the keyboard a minute ago",
      M.may_start(chosen=anyi, now=at(2), **s2) == (False, "the PC is in use"))
s3 = dict(sig, idle=lambda: None)
check("a keyboard that cannot be seen is never guessed idle",
      M.may_start(chosen=anyi, now=at(2), **s3) == (False, "the keyboard cannot be seen"))
for mode in ("quiet", "standby"):
    s4 = dict(sig, power=lambda mode=mode: mode)
    check(f"never starts on {mode}", not M.may_start(chosen=anyi, now=at(2), **s4)[0])
check("not while chatting", not M.may_start(chosen=anyi, now=at(2), **dict(sig, chatting=lambda: True))[0])
check("not while a task or card is open",
      M.may_start(chosen=anyi, now=at(2), **dict(sig, busy=lambda: "a task is running"))[1] == "a task is running")

check("a run stops when input arrives", M.stop_reason(idle=lambda: 2.0, power=lambda: "active", chatting=lambda: False)
      == "you started using the PC")
check("a run stops when you chat", M.stop_reason(idle=lambda: 900.0, power=lambda: "active", chatting=lambda: True)
      == "you started chatting")
check("a run stops if Atlas goes on standby", "standby" in M.stop_reason(idle=lambda: 900.0, power=lambda: "standby",
                                                                          chatting=lambda: False))
check("a run goes on when all is calm", M.stop_reason(idle=lambda: 900.0, power=lambda: "active", chatting=lambda: False) == "")

# The traps, read from the source: the chat-only idle timer is never used.
src = Path(M.__file__).read_text(encoding="utf-8")
code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
body = code.split('"""', 2)[2]
check("jarvis_power.idle_seconds (chats only) is not used", "idle_seconds()" not in body.replace("keyboard_idle_seconds()", "")
      .replace("def keyboard_idle_seconds", ""))
check("the power module's quiet hours (off by default) are not used", "in_quiet_hours(" in body and "jarvis_power.in_quiet" not in body)

# Choosing, and the job.
M.set_mode("any_idle", True)
check("a mode is kept", M.modes() == anyi)
M.set_mode("quiet_idle", True)
check("modes combine", M.modes() == both)
M.set_only_when_asked()
check("only when asked turns both off", M.modes() == {"quiet_idle": False, "any_idle": False})
try:
    M.set_mode("always", True)
    check("an unknown mode is refused", False)
except ValueError:
    check("an unknown mode is refused", True)
Path(M._file()).write_text("{nonsense", encoding="utf-8")
check("a damaged file reads as only when asked", M.modes() == {"quiet_idle": False, "any_idle": False})

class FakeSched:
    def __init__(self):
        self.jobs = []
    def jobs_of(self, kind):
        return list(self.jobs)
    def act(self, jid, what):
        self.jobs.remove(jid)
    def add_repeat(self, kind, rule, source=""):
        self.jobs.append("j%d" % len(self.jobs))

fs = FakeSched()
check("no mode, no job", M.ensure_job(fs) == "" and not fs.jobs)
M.set_mode("any_idle", True)
check("a mode adds one hourly look", M.ensure_job(fs) == "added" and len(fs.jobs) == 1)
check("and keeps only one", M.ensure_job(fs) == "kept")
M.set_only_when_asked()
check("turning both off removes the job", M.ensure_job(fs) == "removed" and not fs.jobs)

started = []
check("a look that may not start says why", M.look(chosen=quiet, now=at(15), spawn=lambda f: started.append(f), **sig) == "it is not quiet hours" and not started)
check("a look that may start starts the review", M.look(chosen=anyi, now=at(2), spawn=lambda f: started.append(f), **sig) == "started" and len(started) == 1)

# Chat and the routes.
import jarvis_quick as Q  # noqa: E402
for words, act in (("turn on the self-review in quiet hours", "quiet_idle"),
                   ("turn on the self review whenever the PC is idle", "any_idle"),
                   ("only run the self-review when I ask", "asked"),
                   ("when does the self-review run?", "state")):
    got = Q.match(words)
    check(f"chat: {words}", got is not None and got.name == "atlas_review" and got.f.get("mode_act") == act)
check("chat can set it", "quiet hours" in M.handle("quiet_idle").lower() and M.modes()["quiet_idle"])
code_, out = R.handle_post({"do": "mode", "mode": "any_idle", "on": True})
check("the route sets a mode", code_ == 200 and M.modes()["any_idle"] and out["auto"]["modes"]["any_idle"])
check("the route can go back to only when asked",
      R.handle_post({"do": "mode", "mode": "asked"})[0] == 200 and not any(M.modes().values()))
check("the route refuses a made-up mode", R.handle_post({"do": "mode", "mode": "x", "on": True})[0] == 400)
check("the view carries every word both apps draw", len(R.view()["auto"]["switches"]) == 2 and R.view()["line"])
print()
print(f"{len(RAN) - len(FAILS)} passed, 0 skipped, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
