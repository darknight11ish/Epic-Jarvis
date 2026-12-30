"""add_new_pc_plugins.py - on a NEW PC, add every drop-in feature.

    python tools/add_new_pc_plugins.py --backend-path DIR [--first-run]

apply-patches.ps1 runs this; you do not need to.

WHY. A drop-in feature is a folder in `jarvis_plugins\\` beside jarvis_hud.py
(plugins/README.md). apply-patches.ps1 copied the modules in but never the
folders, so a new PC was missing every feature that has no patch of its own.
The owner's choice of 2026-12-26: "Add them all, switched off ... everything is
there when you want it, and nothing new runs until you turn it on." Changed on
2026-12-30 ("Turn all on"): four of them start switched ON on a new PC - modes,
jarvis-calendar, read-aloud and update. Only the first setup does that; a PC
that was already set up keeps every switch exactly as it is.

WHICH PC COUNTS AS NEW. Only a backend folder that apply-patches.ps1 has never
finished a run in (`--first-run`) AND that has no `jarvis_plugins\\` folder.
Any other PC is left exactly as it is: switching a feature off also hides its
chat sentences and tools (jarvis_plugins.OFF_HIDES), so doing that to a PC in
use would take away things that work today. A marker file in the folder
remembers that this PC was set up this way, so a feature that arrives in a
later update is added switched off too, and an interrupted run is finished by
the next one.

Every folder is put together under a `_` name, which the loader ignores, with
its `disabled` marker already inside, and only then renamed into place: there
is no moment when a half-added folder is switched on. A folder that is already
there is never touched, so a feature you switched on stays on.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reconcile_live_backend as R  # noqa: E402

FOLDER = "jarvis_plugins"
#: A file (not a folder, so the loader never reads it) inside FOLDER.
MARKER = "_new-pc-setup.txt"
#: jarvis_plugins.py reads a file of this name beside plugin.json as "off".
OFF = "disabled"
#: Start switched on, on a new PC only (the owner, 2026-12-30).
ON_ON_A_NEW_PC = ("jarvis-calendar", "modes", "read-aloud", "update")
#: In the marker until the first setup has added everything, so a stopped run
#: is finished the same way. A marker without it is a PC already set up.
UNFINISHED = "first setup not finished"


def _manifest_module(repo: Path, name: str) -> str:
    import json
    path = repo / "plugins" / "ready" / name / "plugin.json"
    return str(json.loads(path.read_text(encoding="utf-8")).get("module") or "")


def add_switched_off(backend: Path, repo: Path, *, first_run: bool,
                     out=print) -> int:
    """Returns 0 when there was nothing to do or everything was added, else 1."""
    backend, repo = Path(backend), Path(repo)
    folder = backend / FOLDER
    marker = folder / MARKER
    new_pc = first_run and not folder.exists()
    if not new_pc and not marker.is_file():
        return 0
    if not (backend / "jarvis_plugins.py").is_file():
        out("Add-ons : not added, because jarvis_plugins.py (what reads them) "
            "is not in the backend folder.")
        return 1

    # The same plan the update tool makes: a feature an old patch already
    # wires into jarvis_hud.py gets no folder.
    missing, _present, broken, _wired = R.plan_plugins(backend, repo)
    folder.mkdir(parents=True, exist_ok=True)
    note = ("Atlas was set up on this PC with most drop-in features switched off.\n"
            "Features that arrive in later updates are added switched off too.\n")
    if not marker.is_file():
        marker.write_text(note + UNFINISHED + "\n", encoding="utf-8")
    first_setup = UNFINISHED in marker.read_text(encoding="utf-8")

    added, on, problems = [], [], list(broken)
    for name in missing:
        source = repo / "plugins" / "ready" / name
        staging = folder / f"_adding-{name}"
        try:
            module = _manifest_module(repo, name)
            if not (backend / f"{module}.py").is_file():
                problems.append(f"{name}: {module}.py is not in the backend folder")
                continue
            if staging.exists():
                shutil.rmtree(staging)
            shutil.copytree(source, staging)
            start_on = first_setup and name in ON_ON_A_NEW_PC
            if not start_on:
                (staging / OFF).write_bytes(b"")
            os.replace(staging, folder / name)
            (on if start_on else added).append(name)
        except (OSError, ValueError) as exc:
            problems.append(f"{name}: {type(exc).__name__}: {exc}")
            shutil.rmtree(staging, ignore_errors=True)

    if first_setup and not problems:
        marker.write_text(note, encoding="utf-8")
    if on:
        out(f"Add-ons : switched ON, as you chose for a new PC: {', '.join(on)}.")
    if added:
        out(f"Add-ons : added {len(added)} drop-in feature(s), all switched OFF: "
            f"{', '.join(added)}.")
        out("          To switch one on, tell Atlas \"turn on plugin habits\" (with "
            "the name you want),")
        out("          approve the card, and restart Atlas. To switch them all on "
            "at once:")
        out("          powershell -ExecutionPolicy Bypass -File "
            f"\"{repo / 'scripts' / 'add-plugin.ps1'}\" -All -Enable "
            f"-BackendPath \"{backend}\"")
    for line in problems:
        out(f"Add-ons : NOT added - {line}")
    return 1 if problems else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--backend-path", required=True,
                        help="the folder holding jarvis_hud.py")
    parser.add_argument("--first-run", action="store_true",
                        help="apply-patches.ps1 has never finished a run here")
    ns = parser.parse_args(argv)
    repo = Path(__file__).resolve().parent.parent
    return add_switched_off(Path(ns.backend_path), repo, first_run=ns.first_run)


if __name__ == "__main__":
    sys.exit(main())
