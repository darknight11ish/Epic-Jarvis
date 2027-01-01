"""update-jarvis.ps1 on a deploy-managed install updates BOTH halves or says so.

    python3 backend/test_update_script_both_halves.py

The measured fault (2026-12-24): the deploy route ran the backend tool and then
exited, so the desktop app stayed one release behind and the run said "done".

The real script is run in a temporary folder with every function that could
touch this PC replaced first (process list, process stop and start, the
registry read, the download and the installer), and a stand-in backend tool. It
reads no real install and starts nothing.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO  # noqa: E402

SHELL = shutil.which("powershell") or shutil.which("pwsh")
PASSED: list = []
FAILED: list = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


#: Everything that could reach the real PC, replaced. Defined after the script's
#: own functions, so these win.
STUBS = r"""
$script:Fake = Join-Path (Split-Path -Parent $PSScriptRoot) 'fake'
function Note($what) { Add-Content -LiteralPath (Join-Path $script:Fake 'calls.txt') -Value $what }
function Get-Process { throw 'the test must not read this PC''s processes' }
function Invoke-WebRequest { throw 'the test must not use the network' }
function Stop-Process { param($Id, [switch]$Force, $ErrorAction) Note "stop $Id"; Remove-Item (Join-Path $script:Fake 'running') }
function Start-Process { param($FilePath, $ArgumentList, [switch]$PassThru, $ErrorAction) Note 'start app' }
function Start-Sleep { param($Seconds, $Milliseconds) }
function Get-DesktopApp { if (Test-Path (Join-Path $script:Fake 'running')) { return [pscustomobject]@{ Id = 4242; Path = 'fake.exe' } }; return $null }
function Get-RunningBackend($Backend) { return @() }
function Get-InstalledDesktop { return @{ Exe = $PSCommandPath; Version = ([string](Get-Content -Raw (Join-Path $script:Fake 'app-version'))).Trim(); Where = 'a test' } }
function Get-UpdateEndpoint($Repo) { return 'https://example.invalid/latest.json' }
function Get-DesktopRelease($Endpoint) {
    if (Test-Path (Join-Path $script:Fake 'offline')) { return $null }
    return @{ Version = '2.0.0'; Url = 'https://example.invalid/x-setup.exe'; Signature = 's'; Commit = '' } }
function Install-DesktopFromRelease($Release, $Repo, [switch]$DryRun) {
    Note 'install'
    $how = ([string](Get-Content -Raw (Join-Path $script:Fake 'installer'))).Trim()
    if ($how -eq 'fails') { return $false }
    if ($how -eq 'works') { Set-Content (Join-Path $script:Fake 'app-version') $Release.Version }
    return $true
}
function Build-AndInstallDesktop($Repo, [switch]$DryRun) { Note 'build'; return $false }
function Find-Python { return @{ Exe = '__PYTHON__'; Via = 'the test' } }
function Restore-MissingEnvironment { return @() }
"""


def run(*, app="1.0.0", installer="works", tool_exit=0, tool_says="",
        running=True, extra=(), offline=False, live_version="2.0.0"):
    root = Path(tempfile.mkdtemp(prefix="jarvis-both-halves-"))
    try:
        for name in ("scripts", "tools", "backend", "fake"):
            (root / name).mkdir()
        live = root / "live"
        live.mkdir()
        (live / "jarvis_hud.py").write_text("# hud\n", encoding="utf-8")
        (live / "DEPLOY-MANIFEST").write_text("{}", encoding="utf-8")
        (live / "VERSION").write_text(live_version, encoding="utf-8")
        (root / "scripts" / "apply-patches.ps1").write_text("# not used\n",
                                                            encoding="utf-8")
        text = (Path(REPO) / "scripts" / "update-jarvis.ps1").read_text(
            encoding="utf-8-sig")
        marker = "# The run\n"
        assert text.count(marker) == 1
        stubs = STUBS.replace("__PYTHON__", sys.executable.replace("'", "''"))
        text = text.replace(marker, marker + stubs + "\n")
        script = root / "scripts" / "update-jarvis.ps1"
        script.write_text(text, encoding="utf-8-sig")
        (root / "tools" / "update_backend.py").write_text(
            f"import sys\nprint({tool_says!r})\nsys.exit({tool_exit})\n",
            encoding="utf-8")
        (root / "fake" / "app-version").write_text(app, encoding="utf-8")
        (root / "fake" / "installer").write_text(installer, encoding="utf-8")
        if offline:
            (root / "fake" / "offline").write_text("1", encoding="utf-8")
        if running:
            (root / "fake" / "running").write_text("1", encoding="utf-8")
        got = subprocess.run(
            [SHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             str(script), "-BackendPath", str(live), "-Force", "-NoCheck", *extra],
            capture_output=True, text=True, errors="replace", timeout=120)
        calls = root / "fake" / "calls.txt"
        called = calls.read_text(encoding="utf-8-sig").split("\n") if calls.exists() else []
        lines = [line.strip() for line in got.stdout.splitlines() if line.strip()]
        return got.returncode, got.stdout + got.stderr, [c.strip() for c in called if c.strip()], lines
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main() -> int:
    if os.name != "nt" or not SHELL:
        # The script is a Windows program. Elsewhere only its words are read;
        # the Windows CI job runs it.
        text = (Path(REPO) / "scripts" / "update-jarvis.ps1").read_text(
            encoding="utf-8-sig")
        check("the script names a half-done update",
              "HALF DONE: the backend is on" in text)
        check("the script keeps the undo sentence for last", "UNDO: " in text)
        print("SKIPPED  the script was not run: it needs Windows PowerShell.")
        print(f"\n{len(PASSED)} passed, 1 skipped, {len(FAILED)} failed")
        return 1 if FAILED else 0
    code, out, calls, _ = run()
    check("an older app is closed, updated and started again",
          code == 0 and calls == ["stop 4242", "install", "start app"], (code, calls, out[-900:]))
    check("... and only then is it called done",
          "both halves are on 2.0.0" in out
          and "the backend is patched and the desktop app is up to date" in out, out[-900:])

    for label, installer in (("the installer fails", "fails"),
                             ("the installer changes nothing", "lies")):
        code, out, calls, _ = run(installer=installer)
        check(f"{label}: exit 1, HALF DONE, naming both versions",
              code == 1 and "HALF DONE: the backend is on 2.0.0, but the desktop app "
              "was not updated (it is 1.0.0)" in out, (code, out[-900:]))
        check(f"{label}: nothing says it all finished",
              "ALL DONE" not in out and "DONE WITH PROBLEMS" in out, out[-900:])

    code, out, calls, _ = run(offline=True)
    check("with no release to be had, the app is never closed",
          code == 1 and calls == [] and "left as it is" in out
          and "HALF DONE" in out, (code, calls, out[-900:]))

    code, out, calls, _ = run(tool_says='JARVIS-EVENT {"phase": "testing"}')
    check("the backend tool's progress lines reach this script's output",
          'JARVIS-EVENT {"phase": "testing"}' in out, out[-900:])

    code, out, calls, _ = run(app="2.0.0")
    check("an app already on the same version is left running, and that is done",
          code == 0 and calls == [] and "already 2.0.0" in out, (code, calls, out[-600:]))

    code, out, calls, _ = run(app="2.0.0", offline=True)
    check("same number but no release to read is not called done",
          code == 1 and calls == [] and "NOT CHECKED" in out
          and "ALL DONE" not in out, (code, calls, out[-900:]))

    code, out, calls, _ = run(app="1.0.0", live_version="1.0.0")
    check("a newer published release is installed even when the numbers match",
          code == 1 and calls == ["stop 4242", "install", "start app"]
          and "HALF DONE: the desktop app is on the newer 2.0.0" in out,
          (code, calls, out[-900:]))

    last = "UNDO: Update undone: Atlas is back on 1.0.0. Your data was not touched."
    code, out, calls, lines = run(tool_exit=1, tool_says=last)
    check("a failed backend half never touches the app",
          code == 1 and calls == [], (code, calls, out[-600:]))
    check("... and the undo sentence is the last line, for the phone's status",
          lines and lines[-1] == last, lines[-3:])

    code, out, calls, _ = run(extra=("-SkipDesktop",))
    check("-SkipDesktop still leaves the app alone and says so",
          code == 0 and calls == [] and "desktop app was left alone" in out,
          (code, calls, out[-600:]))

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
