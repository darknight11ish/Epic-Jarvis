"""On Linux, a model lane is a systemd user unit, and Atlas starts it the same way.

On Windows each model lane (one Ollama pinned to one graphics card) is a
Task Scheduler task, and `jarvis_model_lanes` reads and starts it with
`schtasks`. On Linux `scripts/install-atlas-linux.sh --lanes` writes one
systemd USER unit per lane instead - `atlas-ollama-everyday.service` and
`atlas-ollama-coding.service` - and the module reads and starts those with
`systemctl --user` (2026-12-12).

What this proves, with a stand-in `systemctl` on a temporary PATH and a
temporary unit folder (nothing on this PC is read or started):
  - a Linux PC with no lane units is treated exactly as before: no units
    listed, and the "this is not Windows" sentence still stands;
  - with the units written, they are listed, matched to their lanes, read
    with `is-active`, and started with `systemctl --user start <unit>` -
    as argv, never a shell;
  - only a unit named from LANES' own keys is ever started; any other name is
    refused without running anything;
  - a refused start names systemctl in its sentence, not schtasks;
  - the module still runs nothing but `schtasks` and `systemctl`, and the
    two copies (backend/ and jarvis-backend/) are the same file.
On Windows the Linux half says NOT RUN - that is not a pass - and the suite
checks that the Linux branch stays switched off there.

    python3 test_model_lanes_linux.py
"""
from __future__ import annotations

import ast
import os
import stat
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("jarvis_model_lanes.py")
import jarvis_model_lanes as L  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


# The module passes a child program only a short list of environment
# variables (jarvis_child_env), so the stand-in reads its settings from files
# beside itself, and records which session variables reached it.
FAKE = r'''#!/usr/bin/env python3
import os, sys
here = os.path.dirname(os.path.abspath(sys.argv[0]))
def read(name, default):
    try:
        return open(os.path.join(here, name), encoding="utf-8").read().strip()
    except OSError:
        return default
with open(os.path.join(here, "log.txt"), "a", encoding="utf-8") as f:
    f.write("\t".join(sys.argv[1:]) + "\n")
with open(os.path.join(here, "env.txt"), "a", encoding="utf-8") as f:
    f.write(os.environ.get("XDG_RUNTIME_DIR", "-") + "\n")
args = sys.argv[1:]
if args[:2] == ["--user", "is-active"]:
    word = read("state", "inactive")
    print(word)
    sys.exit(0 if word == "active" else 3)
if args[:2] == ["--user", "start"]:
    sys.exit(int(read("start", "0")))
sys.exit(1)
'''


def linux_half(tmp: Path) -> None:
    bindir = tmp / "bin"
    bindir.mkdir()
    tool = bindir / "systemctl"
    tool.write_text(FAKE, encoding="utf-8")
    tool.chmod(tool.stat().st_mode | stat.S_IEXEC)
    log = bindir / "log.txt"
    log.write_text("", encoding="utf-8")
    setting = lambda name, value: (bindir / name).write_text(value, encoding="utf-8")
    cfg = tmp / "config"
    units = cfg / "systemd" / "user"

    old = {k: os.environ.get(k) for k in ("PATH", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR")}
    os.environ["PATH"] = f"{bindir}{os.pathsep}{old['PATH'] or ''}"
    os.environ["XDG_CONFIG_HOME"] = str(cfg)
    os.environ["XDG_RUNTIME_DIR"] = str(tmp / "run-user")
    try:
        calls = lambda: [line.split("\t") for line in log.read_text(encoding="utf-8").splitlines()]

        # No units written yet: exactly as before.
        check("with no lane units, Linux lanes are off", L._linux_lanes() is False)
        check("... and the 'not Windows' sentence still stands",
              "not Windows" in L._host_reason())

        units.mkdir(parents=True)
        (units / "atlas-ollama-everyday.service").write_text("[Service]\n", encoding="utf-8")
        check("one lane unit written switches Linux lanes on", L._linux_lanes() is True)
        check("... and nothing is refused for being off Windows", L._host_reason() == "")

        tasks = L.scheduled_tasks()
        check("the written unit is listed, and only it",
              tasks == ("atlas-ollama-everyday.service",), repr(tasks))
        every = L.lane_by_key("everyday")
        coding = L.lane_by_key("coding")
        check("the unit is matched to its lane", L.task_for(every, tasks) == "atlas-ollama-everyday.service")
        check("a lane with no unit has no task", L.task_for(coding, tasks) == "")
        check("listing ran no program (it reads the unit folder)", calls() == [], repr(calls()))

        setting("state", "active")
        check("an active unit reads as running", L.task_running("atlas-ollama-everyday.service") is True)
        setting("state", "inactive")
        check("an inactive unit reads as not running", L.task_running("atlas-ollama-everyday.service") is False)
        setting("state", "something-odd")
        check("an answer it does not know reads as unknown, never a guess",
              L.task_running("atlas-ollama-everyday.service") is None)
        check("... each read was `systemctl --user is-active <unit>`",
              all(c == ["--user", "is-active", "atlas-ollama-everyday.service"] for c in calls())
              and len(calls()) == 3, repr(calls()))

        log.write_text("", encoding="utf-8")
        code, _ = L._launch_task("atlas-ollama-everyday.service")
        check("a lane's unit is started", code == 0)
        check("... with `systemctl --user start <unit>`, as argv",
              calls() == [["--user", "start", "atlas-ollama-everyday.service"]], repr(calls()))
        seen = (bindir / "env.txt").read_text(encoding="utf-8").split()
        check("... and systemctl was given the session address it needs (XDG_RUNTIME_DIR)",
              seen and all(v == str(tmp / "run-user") for v in seen), repr(seen))

        log.write_text("", encoding="utf-8")
        code, _ = L._launch_task("atlas-ollama-something-else.service")
        check("a unit not named from LANES is refused", code == -1)
        check("... and nothing was run for it", calls() == [], repr(calls()))

        setting("start", "5")
        setting("state", "inactive")
        L.reset()
        status, body = L.start(every, probe_fn=lambda port: False, watch=False)
        text = str(body)
        check("a refused start is a 502", status == 502, f"{status} {body}")
        check("... whose sentence names systemctl, not schtasks",
              "systemctl exited 5" in text and "schtasks" not in text, text)
        L.reset()
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def main() -> int:
    try:
        if sys.platform.startswith("linux") and os.name != "nt":
            with tempfile.TemporaryDirectory() as d:
                linux_half(Path(d))
        else:
            print("NOT RUN  the Linux half: this is not Linux. It did NOT run, and it did NOT pass.")
            check("off Linux, the Linux lane branch stays switched off", L._linux_lanes() is False)

        tree = ast.parse((HERE / "jarvis_model_lanes.py").read_text(encoding="utf-8"))
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
        shell = [n.lineno for n in calls for k in n.keywords
                 if k.arg == "shell" and not (isinstance(k.value, ast.Constant)
                                              and k.value.value is False)]
        check("the module never uses a shell", shell == [], repr(shell))
        progs = set()
        for n in calls:
            f = n.func
            name = f.id if isinstance(f, ast.Name) else getattr(f, "attr", None)
            if name == "_run" and n.args and isinstance(n.args[0], ast.List) \
                    and n.args[0].elts and isinstance(n.args[0].elts[0], ast.Constant):
                progs.add(n.args[0].elts[0].value)
        check("the only programs it runs are schtasks and systemctl",
              progs <= {"schtasks", "systemctl"} and "systemctl" in progs, repr(progs))
        base = REPO / "jarvis-backend" / "jarvis_model_lanes.py"
        check("the published base carries the same module",
              base.read_bytes() == (HERE / "jarvis_model_lanes.py").read_bytes())
    except Exception:
        traceback.print_exc()
        FAILED.append("the suite raised")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
