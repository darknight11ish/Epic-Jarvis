"""test_hide_lane_window.py - scripts/hide-lane-window.ps1, and the window it hides.

    python3 backend/test_hide_lane_window.py

WHAT THIS IS FOR. On 2026-10-28 the owner asked, with a screenshot of the HUD
saying his model was not running: *"why does a powershell open automatically? is
that necessary? can it be done behind the scenes"*. Measured on his PC that day:

  * the window is NOT the desktop app's child. The app starts the Python
    backend through `proctree::spawn`, which passes CREATE_NO_WINDOW, and the
    backend's own console never appears (`jarvis-desktop/src-tauri/src/
    proctree.rs`; `sidecar.rs`'s `start()` is the only caller);
  * it is his own lane task. `Get-CimInstance Win32_Process` showed
    `powershell.exe ... -File "C:\\Users\\<user>\\AppData\\Local\\JarvisOllama\\
    start-lane.ps1" ...` whose parent is `svchost.exe`, and Task Scheduler's
    own record for `Jarvis Ollama - Everyday model (RTX 2060)` names exactly
    that command line, with `LogonType=Interactive`. An interactive task's
    console program is drawn in his session, so it is a visible window - at
    every logon, and every time Jarvis restarts a lane (`schtasks /run`, from
    `backend/jarvis_model_lanes.py`).

The task lives in Windows, not in this repository, and this repository may not
change the owner's PC by itself. So the fix is one script HE runs, and this
suite is what stops it drifting into something that writes when it should only
look:

  * `-Check` is the DEFAULT and writes nothing - no `Set-ScheduledTask`, no
    `Register-ScheduledTask`, no `New-Item`, and it exits 0 either way. The
    one that writes is `-Apply`, named in the words the owner is told to type;
  * the only change is to that task's PowerShell action - run inside
    `conhost.exe --headless`, with `-WindowStyle Hidden` as well (or that flag
    alone where conhost.exe is missing) - and every other argument is kept
    exactly as it was (`start-lane.ps1`, the
    lane, its port, its card, its context). Nothing replaces the task;
  * the original task is exported to a dated backup BEFORE the write, `-Undo`
    restores it, and the new action is READ BACK from Task Scheduler - a write
    that did not take is reported, not assumed;
  * it never touches a task whose action is not PowerShell, and it refuses a
    task that already has a DIFFERENT `-WindowStyle` rather than guessing;
  * it names only the two `Jarvis Ollama*` tasks: no other task on the PC is
    read for writing, and the name is matched by a prefix so a renamed task
    (the 2026-10-10 accident) is still found;
  * since 2026-12-14 ("two powershell windows always open when i restart my
    computer. i want this to not be visible") the backend update runs it every
    time, with `-Apply` (no window: the task's PowerShell runs inside
    `conhost.exe --headless`) or `-Show` when the desktop's "Show the model
    servers' windows" switch is on, and the desktop's switch runs it at once.
    Since 2026-12-16 ("why does Atlas keep opening two powershell windows
    every time I restart my PC?") the desktop also runs it once at every start
    with the saved choice, because the update reaches it only after its file
    half is proved. Still never the installer, the patch stack or CI;
  * the output it hides still goes somewhere: `start-lane.ps1` writes
    `%LOCALAPPDATA%\\JarvisOllama\\logs\\main.log` and `coding.log`, and the
    script says so. A hidden window must not make a failure undiagnosable.

PowerShell 5.1 runs it on this PC, so this suite pins the spellings that only
work in 7 as ABSENT (`??`, `?.`, `-not $IsWindows` without a version guard).

Needs nothing but the standard library, and cannot change anything: every check
here reads a file. The one optional extra is a syntax parse, which runs only
where a PowerShell is installed and says SKIPPED (never "passed") where not.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SCRIPT = REPO / "scripts" / "hide-lane-window.ps1"
INSTALLER = REPO / "scripts" / "apply-patches.ps1"
RECONCILE = REPO / "tools" / "reconcile_live_backend.py"
PROCTREE = REPO / "jarvis-desktop" / "src-tauri" / "src" / "proctree.rs"
SIDECAR = REPO / "jarvis-desktop" / "src-tauri" / "src" / "sidecar.rs"
MAIN_RS = REPO / "jarvis-desktop" / "src-tauri" / "src" / "main.rs"
LANES = REPO / "backend" / "jarvis_model_lanes.py"
UPDATE = REPO / "tools" / "update_backend.py"
MODEL_WINDOWS_RS = REPO / "jarvis-desktop" / "src-tauri" / "src" / "model_windows.rs"
LIB_RS = REPO / "jarvis-desktop" / "src-tauri" / "src" / "lib.rs"
BACKEND_UPDATE_RS = REPO / "jarvis-desktop" / "src-tauri" / "src" / "backend_update.rs"

PASSED, FAILED, SKIPPED = [], [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skipped(name, why):
    SKIPPED.append(name)
    print(f"SKIPPED  {name}\n        {why} It did NOT run, and it did NOT pass.")


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def main() -> int:
    if not SCRIPT.is_file():
        print(f"FAIL  the script is missing: {SCRIPT}")
        return 1
    src = text(SCRIPT)

    # ---- the safe direction is the default ------------------------------
    check("the script exists and carries its own why",
          'THE OWNER' in src and "behind the scenes" in src
          and "i want this to not be visible" in src)
    check("`-Check` is the DEFAULT: no switch at all changes nothing",
          "if (-not $write) {" in src
          and "CHECK ONLY - nothing here changes anything" in src)
    check("only `-Apply` and `-Show` set the writing flag",
          "$write = ([bool]$Apply) -or ([bool]$Show)" in src
          and "[bool]$Check" not in src)
    check("two of `-Apply`, `-Show` and `-Undo` together are refused",
          "if ($picked -gt 1) {" in src and "exit 2" in src)

    # A -Check run has to be unable to write whatever the file does later, so
    # what matters is what is INSIDE the check-only branch, not where the write
    # helpers live (the -Undo branch writes too, and it comes first).
    check_only = src.index("if (-not $write) {")
    check_branch = src[check_only:src.index("\n}", src.index("exit 0", check_only))]
    for call in ("Set-ScheduledTask", "Register-ScheduledTask", "Export-ScheduledTask",
                 "New-Item", "New-ScheduledTaskAction"):
        check(f"`{call}` is not inside the check-only branch",
              call not in check_branch, f"`{call}` can run during -Check")
    check("the check-only branch ends by leaving 0",
          "exit 0" in check_branch)
    # Read-Lane and Show-Task are what -Check runs: they must only read.
    helpers = src[src.index("function Read-Lane"):src.index("function Is-Done")]
    for call in ("Set-ScheduledTask", "Register-ScheduledTask", "New-Item"):
        check(f"the reading helpers never call `{call}`", call not in helpers)

    # ---- no window at all, and every argument kept ----------------------
    check("-Apply runs the task's PowerShell inside Windows' own conhost.exe "
          "with --headless (no window is ever drawn)",
          "$Conhost = Join-Path $env:SystemRoot 'System32\\conhost.exe'" in src
          and "$Headless   = '--headless'" in src
          and "$newArgs = $Headless + ' ' + (Quote-Exe $script:lane.ps) + ' ' + $Hidden + ' ' + $inner" in src)
    check("a PC without conhost.exe falls back to `-WindowStyle Hidden`, and says so",
          "$newArgs = $Hidden + ' ' + $inner" in src
          and "this PC has no conhost.exe" in src)
    check("-Show puts the task's own PowerShell back with its own arguments",
          "$newExe = $script:lane.ps" in src and "$newArgs = $inner" in src
          and "$want = 'visible'" in src)
    check("only the exact flag this script adds is ever removed",
          r"-WindowStyle\s+Hidden(?=\s|$)" in src)
    check("the PowerShell inside a conhost action is recognised, so a second run "
          "changes nothing",
          r'--headless\s+("[^"]+"|\S+)' in src
          and "'  change    : none needed.'" in src)
    check("the working directory is passed only when the task has one",
          "if (\"$($action.WorkingDirectory)\" -ne '')" in src)
    check("a task with a DIFFERENT -WindowStyle is refused, not overwritten",
          "a DIFFERENT -WindowStyle is set on purpose" in src
          and "if ($form -eq 'other' -or $form -eq 'refused') { continue }" in src)
    check("a task whose action is not PowerShell is left alone",
          "not PowerShell - this script leaves it alone" in src)

    # ---- backup, undo, and a read-back ----------------------------------
    export_at = src.index("Export-ScheduledTask")
    set_at = src.index("Set-ScheduledTask -TaskName $task.TaskName -Action")
    check("the original task is exported BEFORE the write",
          export_at < set_at, f"Export at {export_at}, Set at {set_at}")
    check("the backup is dated and outside the repository",
          "lane-window-backup" in src and "$env:LOCALAPPDATA" in src
          and "yyyyMMdd-HHmmss" in src)
    check("no empty backup folder is left by a run that changes nothing "
          "(the update runs this every time)",
          src.index("if (-not (Test-Path $backupDir)) {") > src.index("if (Is-Done $form) {"))
    check("the new action is READ BACK from Task Scheduler, not assumed",
          "Read it BACK" in src and "Get-ScheduledTask -TaskName $task.TaskName" in src
          and "$script:lane.form -eq $expect -and $script:lane.args -eq $inner" in src)
    check("a write that does not read back is a failure, not a pass",
          "does not read back as" in src and "exit 1" in src)
    check("`-Undo` restores the exported task",
          "if ($restore) {" in src and "Register-ScheduledTask -TaskName $name -Xml $xml -Force" in src)

    # ---- it only ever names the owner's two lanes -----------------------
    check("the task name is the `Jarvis Ollama` prefix, not a fixed full name",
          "$Prefix     = 'Jarvis Ollama'" in src and "-TaskName ($Prefix + '*')" in src)
    check("a PC with no such task is not a fault",
          "there is no lane window to hide" in src)

    # ---- the failure stays diagnosable ----------------------------------
    check("it says where the hidden output still goes",
          "main.log" in src and "coding.log" in src)
    check("the same command line is what the lanes module already uses",
          "schtasks" in text(LANES) and "start-lane.ps1" in text(LANES))

    # ---- who runs it (2026-12-14) ---------------------------------------
    check("the installer still does not run it",
          "hide-lane-window" not in text(INSTALLER))
    check("the deploy tool still does not run it",
          RECONCILE.is_file() and "hide-lane-window" not in text(RECONCILE))
    update_src = text(UPDATE)
    check("the backend update runs it, from the release's own checkout",
          'HIDE_LANE_SCRIPT_REL = Path("scripts") / "hide-lane-window.ps1"' in update_src
          and "_release_file_step(model_windows, MODEL_WINDOWS_PREFIX" in update_src)
    check("... with one of two fixed switches and nothing else that varies",
          'switch = "-Show" if choice == "shown" else "-Apply"' in update_src)
    rs = text(MODEL_WINDOWS_RS)
    check("the desktop's switch runs the same script with the same two switches",
          'pub const SCRIPT_REL: &str = r"scripts\\hide-lane-window.ps1";' in rs
          and '"-Show"' in rs and '"-Apply"' in rs)
    check("... with no window of its own",
          ".creation_flags(CREATE_NO_WINDOW)" in rs)
    check("... and passes the choice to the update in a variable, never an option "
          "(an older update tool refuses an option it does not know)",
          "crate::model_windows::ENV" in text(BACKEND_UPDATE_RS)
          and 'pub const ENV: &str = "JARVIS_MODEL_WINDOWS";' in rs
          and 'MODEL_WINDOWS_ENV = "JARVIS_MODEL_WINDOWS"' in update_src)
    lib_rs = text(LIB_RS)
    check("the desktop also brings the tasks to the saved choice once at every start "
          "(2026-12-16: an update that stopped before step 2b never ran it)",
          "model_windows::spawn_startup_apply(&handle);" in lib_rs
          and "pub fn spawn_startup_apply" in rs
          and "let shown = is_shown(&handle);" in rs)
    check("... from the app's own carried copy when no program folder has one",
          'include_str!("../../../scripts/hide-lane-window.ps1")' in rs
          and "fn carried_script" in rs)
    check("hidden is the default on both sides",
          ".unwrap_or(false)" in rs
          and 'return "shown" if value == "shown" else "hidden"' in update_src)

    # ---- the update step, driven with a fake runner ----------------------
    sys.path.insert(0, str(REPO / "tools"))
    import update_backend as U
    seen = []

    def fake(argv, timeout):
        seen.append(list(argv))
        return 0, "  task : x\n\n2 task(s) changed. The next logon will not show a window.\n"

    lines = []
    got = U.apply_model_windows(REPO, REPO, None, say=lines.append, env={},
                                runner=fake, on_windows=True)
    check("by default the update asks for -Apply (no window)",
          seen and seen[-1][-1] == "-Apply" and got["done"] and got["choice"] == "hidden",
          repr(seen))
    check("... runs the release's own script by its full path",
          seen and seen[-1][-2] == str(REPO / "scripts" / "hide-lane-window.ps1"))
    check("... and its one line carries the script's own last sentence",
          len(lines) == 1 and lines[0].startswith("MODEL WINDOWS: ")
          and lines[0].endswith("2 task(s) changed. The next logon will not show a window."),
          repr(lines))
    lines.clear()
    U.apply_model_windows(REPO, REPO, None, say=lines.append,
                          env={"JARVIS_MODEL_WINDOWS": "shown"}, runner=fake,
                          on_windows=True)
    check("the desktop's switch on means -Show", seen[-1][-1] == "-Show")
    check("an unknown value is treated as hidden, never as shown",
          U.model_windows_choice({"JARVIS_MODEL_WINDOWS": "maybe"}) == "hidden")
    lines.clear()
    got = U.apply_model_windows(REPO, REPO, None, say=lines.append, env={},
                                runner=lambda argv, t: (1, "FAILED : nope"), on_windows=True)
    check("a script that fails is reported, and does not fail the update",
          not got["done"] and lines and "NOT DONE" in lines[0]
          and "unaffected" in lines[0], repr(lines))

    def boom(argv, timeout):
        raise OSError("no powershell")

    lines.clear()
    got = U.apply_model_windows(REPO, REPO, None, say=lines.append, env={},
                                runner=boom, on_windows=True)
    check("a script that cannot even start is reported in words, not a traceback",
          not got["done"] and lines and "could not be run" in lines[0], repr(lines))
    lines.clear()
    count = len(seen)
    got = U.apply_model_windows(REPO, REPO, None, say=lines.append, env={},
                                runner=fake, on_windows=False)
    check("off Windows it runs nothing and says nothing",
          len(seen) == count and not lines and got["why"] == "not Windows")
    lines.clear()
    got = U.apply_model_windows(REPO / "no-such-folder", REPO, None, say=lines.append,
                                env={}, runner=fake, on_windows=True)
    check("a release without the script says so and changes nothing",
          len(seen) == count and lines and "NOT DONE" in lines[0] and got["why"] == "no script")

    # ---- the app's own spawn is already hidden --------------------------
    proctree = text(PROCTREE)
    sidecar = text(SIDECAR)
    main_rs = text(MAIN_RS)
    check("the desktop's own child (the Python backend) is spawned with "
          "CREATE_NO_WINDOW",
          "CREATE_NO_WINDOW" in proctree
          and "creation_flags(CREATE_SUSPENDED | CREATE_NO_WINDOW" in proctree)
    check("the backend is started through that one spawn path",
          "proctree::spawn(&mut command)" in sidecar)
    check("a release build has no console of its own",
          'windows_subsystem = "windows"' in main_rs
          and "not(debug_assertions)" in main_rs)

    # ---- PowerShell 5.1 can run it --------------------------------------
    check("no PowerShell 7-only operators",
          "??" not in src and "?." not in src,
          "a `??` or `?.` would fail on the owner's PowerShell 5.1")
    is_windows_guard = "$PSVersionTable.PSVersion.Major -ge 6"
    check("`$IsWindows` is only read behind a version guard",
          "$IsWindows" not in src or is_windows_guard in src)

    pwsh = shutil.which("pwsh") or shutil.which("powershell")
    if not pwsh:
        skipped("the script parses as PowerShell",
                "There is no pwsh or powershell on this machine to parse it with.")
    else:
        parse = ("$e=$null;$t=$null;"
                 f"[System.Management.Automation.Language.Parser]::ParseFile('{SCRIPT}',"
                 "[ref]$t,[ref]$e)|Out-Null;"
                 "if($e.Count){$e|ForEach-Object{Write-Output $_.Message};exit 1};exit 0")
        done = subprocess.run([pwsh, "-NoProfile", "-NonInteractive", "-Command", parse],
                              capture_output=True, text=True, timeout=120)
        check("the script parses as PowerShell",
              done.returncode == 0, (done.stdout or "") + (done.stderr or ""))

    print()
    print(f"{len(PASSED)} passed, {len(FAILED)} failed, {len(SKIPPED)} skipped")
    if FAILED:
        print("\nFAILED:")
        for name in FAILED:
            print(f"  - {name}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
