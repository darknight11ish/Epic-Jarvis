"""A new PC gets every drop-in feature, switched off (2026-12-26).

    python -B backend/test_new_pc_plugins.py

Proves tools/add_new_pc_plugins.py against throwaway folders:

  * a new PC gets a folder for every feature no patch wires, each one with its
    `disabled` marker, and the loader then starts none of them;
  * a PC already in use (an earlier run, or any jarvis_plugins folder) is not
    touched, because switching off also hides chat sentences and tools;
  * a feature the owner switched on stays on over a later run, and a feature
    that arrives later is added switched off;
  * nothing half-added is ever switched on;
  * apply-patches.ps1 really calls it.

No model, no network, no PowerShell, and the owner's own folder is never read.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO  # noqa: E402

sys.path.insert(0, str(REPO / "tools"))
import add_new_pc_plugins as A  # noqa: E402
import jarvis_plugins  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


READY = sorted(p.parent.name for p in (REPO / "plugins" / "ready").glob("*/plugin.json"))


def module_of(name):
    doc = json.loads((REPO / "plugins" / "ready" / name / "plugin.json")
                     .read_text(encoding="utf-8"))
    return doc["module"]


def backend(tmp: Path, hud: str = "") -> Path:
    """A backend folder as step 3 of apply-patches.ps1 leaves it: every module
    present (empty files will do) and jarvis_hud.py."""
    be = Path(tempfile.mkdtemp(dir=tmp))
    (be / "jarvis_hud.py").write_text(hud, encoding="utf-8")
    (be / "jarvis_plugins.py").write_text("", encoding="utf-8")
    for name in READY:
        (be / f"{module_of(name)}.py").write_text("", encoding="utf-8")
    return be


def folders(be: Path):
    root = be / "jarvis_plugins"
    return sorted(p.name for p in root.iterdir() if p.is_dir()) if root.is_dir() else []


def run(be, first_run, repo=REPO):
    lines = []
    code = A.add_switched_off(be, repo, first_run=first_run, out=lines.append)
    return code, "\n".join(lines)


def t_a_new_pc(tmp):
    wired = READY[0]
    be = backend(tmp, hud=f"{module_of(wired)}.install(Handler)\n")
    wired_too = [n for n in READY if module_of(n) == module_of(wired)]
    code, said = run(be, True)
    check("a new PC: the run succeeds", code == 0, said)
    check("a new PC: a folder for every feature no patch wires",
          folders(be) == sorted(set(READY) - set(wired_too)),
          f"{len(folders(be))} of {len(READY)}")
    on = sorted(n for n in folders(be) if not (be / "jarvis_plugins" / n / "disabled").is_file())
    want = sorted(n for n in A.ON_ON_A_NEW_PC if n in folders(be))
    check("a new PC: only modes, calendar, read aloud and update start on",
          on == want and len(want) == 4, on)
    found = jarvis_plugins.discover(be / "jarvis_plugins")
    check("the loader sees every folder and would start only those four",
          len(found) == len(folders(be))
          and sum(not e.get("disabled") for e in found) == 4,
          [e for e in found if not e.get("disabled")])
    check("the run says how to switch one on",
          "turn on plugin" in said and "-All -Enable" in said, said[-400:])


def t_a_pc_already_in_use(tmp):
    be = backend(tmp)
    code, said = run(be, False)
    check("an earlier run happened here: nothing is added",
          code == 0 and said == "" and not (be / "jarvis_plugins").exists(), said)

    be = backend(tmp)
    mine = be / "jarvis_plugins" / READY[1]
    mine.mkdir(parents=True)
    (mine / "plugin.json").write_text("{}", encoding="utf-8")
    code, said = run(be, True)
    check("a plug-in folder is already here: nothing is added or switched off",
          code == 0 and folders(be) == [READY[1]] and not (mine / "disabled").exists(),
          said)


def t_later_runs(tmp):
    repo = Path(tempfile.mkdtemp(dir=tmp))
    shutil.copytree(REPO / "plugins", repo / "plugins")
    later = READY[-1]
    held = Path(tempfile.mkdtemp(dir=tmp)) / later
    shutil.move(str(repo / "plugins" / "ready" / later), str(held))
    be = backend(tmp)
    run(be, True, repo)
    on = folders(be)[0]
    (be / "jarvis_plugins" / on / "disabled").unlink()
    shutil.move(str(held), str(repo / "plugins" / "ready" / later))
    code, said = run(be, False, repo)
    check("a later run leaves a switched-on feature on",
          code == 0 and not (be / "jarvis_plugins" / on / "disabled").exists(), said)
    check("a feature that arrives later is added switched off",
          (be / "jarvis_plugins" / later / "disabled").is_file(), said)


def t_a_pc_set_up_before_keeps_its_switches(tmp):
    be = backend(tmp)
    (be / "jarvis_plugins").mkdir()
    (be / "jarvis_plugins" / A.MARKER).write_text("set up before\n", encoding="utf-8")
    code, said = run(be, False)
    check("a PC set up before gets new folders switched off, even these four",
          code == 0 and all((be / "jarvis_plugins" / n / "disabled").is_file()
                            for n in folders(be)), said)


def t_a_missing_module_and_a_stopped_run(tmp):
    be = backend(tmp)
    name = READY[2]
    (be / f"{module_of(name)}.py").unlink()
    stale = be / "jarvis_plugins" / f"_adding-{READY[3]}"
    (be / "jarvis_plugins").mkdir()
    (be / "jarvis_plugins" / A.MARKER).write_text("x", encoding="utf-8")
    stale.mkdir()
    code, said = run(be, False)
    check("a missing module is named, and no folder is added for it",
          code == 1 and name in said and name not in folders(be), said[-400:])
    check("a half-added folder left by a stopped run is finished, switched off",
          not stale.exists() and (be / "jarvis_plugins" / READY[3] / "disabled").is_file())


def t_the_setup_script_calls_it():
    ps1 = (REPO / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8")
    check("apply-patches.ps1 works out whether this is a first run",
          "$FirstRunHere = -not (" in ps1)
    check("apply-patches.ps1 runs the tool, with --first-run only then",
          "add_new_pc_plugins.py" in ps1
          and "if ($FirstRunHere) { $addArgs += '--first-run' }" in ps1)
    check("it asks before the run record is written",
          ps1.index("$FirstRunHere = -not (") < ps1.index("add_new_pc_plugins.py")
          < ps1.index("[void](Write-Manifest"))


def main():
    tmp = Path(tempfile.mkdtemp(prefix="jarvis-new-pc-"))
    try:
        t_a_new_pc(tmp)
        t_a_pc_already_in_use(tmp)
        t_later_runs(tmp)
        t_a_pc_set_up_before_keeps_its_switches(tmp)
        t_a_missing_module_and_a_stopped_run(tmp)
        t_the_setup_script_calls_it()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
