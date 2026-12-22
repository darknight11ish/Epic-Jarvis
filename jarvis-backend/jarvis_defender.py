"""jarvis_defender.py - ask Windows Defender to check a file, and say what it said.

THE OWNER'S ASK (2026-12-21): "scan downloaded files with Windows Defender and
say the result (verify Defender is available, say so when not)". Atlas has no
virus scanner of its own and does not pretend to: this runs Defender's own
command-line tool on one file and reports its answer. "Clean" means Defender
found nothing, not that the file is safe.

Nothing is sent anywhere by this module; what Defender itself does (cloud
protection, quarantining a threat) is the owner's Windows setting.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Callable, Optional

import jarvis_child_env

TIMEOUT = 180

CLEAN = "clean"
THREAT = "threat"
UNAVAILABLE = "unavailable"
FAILED = "failed"

NOT_HERE = ("Windows Defender's scanner is not available on this PC, so the file was "
            "NOT checked for viruses.")


def scanner_path() -> Optional[str]:
    """MpCmdRun.exe, newest platform copy first. None when there is none."""
    if os.name != "nt":
        return None
    found = []
    platform = Path(os.environ.get("ProgramData", r"C:\ProgramData"),
                    "Microsoft", "Windows Defender", "Platform")
    try:
        found = sorted(platform.glob("*/MpCmdRun.exe"), reverse=True)
    except OSError:
        pass
    found.append(Path(os.environ.get("ProgramFiles", r"C:\Program Files"),
                      "Windows Defender", "MpCmdRun.exe"))
    for path in found:
        if path.is_file():
            return str(path)
    return None


def _run(argv: list) -> tuple:
    done = subprocess.run(argv, capture_output=True, text=True, errors="replace",
                          timeout=TIMEOUT, env=jarvis_child_env.inherited(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return done.returncode, (done.stdout or "") + (done.stderr or "")


def scan(path, *, run: Optional[Callable] = None, exe: Optional[str] = None) -> dict:
    """{"status": clean|threat|unavailable|failed, "said": one plain sentence}."""
    name = os.path.basename(str(path))
    exe = exe if exe is not None else scanner_path()
    if not exe:
        return {"status": UNAVAILABLE, "said": NOT_HERE}
    if not os.path.isfile(str(path)):
        return {"status": FAILED, "said": f"{name} is not there, so it was not checked."}
    try:
        code, out = (run or _run)([exe, "-Scan", "-ScanType", "3", "-File",
                                   os.path.abspath(str(path))])
    except Exception as exc:                                 # noqa: BLE001 - said
        return {"status": FAILED, "said": f"Windows Defender could not check {name} "
                                          f"({type(exc).__name__}), so treat it as unchecked."}
    if code == 0 and "found no threats" in out.lower():
        return {"status": CLEAN, "said": f"Windows Defender checked {name} and found nothing."}
    if code == 2 and re.search(r"found \d+ threats?|threat\s+information", out, re.I):
        return {"status": THREAT, "said": f"Windows Defender found a threat in {name}. Do not "
                                          "open it; check Windows Security to see what it did."}
    # Exit 2 also means "the scan itself failed" (for example, Defender is off
    # because another antivirus is in charge): that is never "clean".
    return {"status": FAILED, "said": f"Windows Defender could not finish checking {name}, so "
                                      "treat it as unchecked."}


def status(*, run: Optional[Callable] = None) -> str:
    """Is Defender on? One plain sentence."""
    try:
        code, out = (run or _run)(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                                   "$s=Get-MpComputerStatus; \"$($s.AntivirusEnabled) "
                                   "$($s.RealTimeProtectionEnabled)\""])
    except Exception:                                        # noqa: BLE001
        code, out = 1, ""
    words = out.split()
    if code != 0 or len(words) < 2:
        return ("I could not ask Windows Defender whether it is on. Check Windows Security "
                "yourself.")
    antivirus, realtime = words[-2] == "True", words[-1] == "True"
    if antivirus and realtime:
        return "Windows Defender is on, with real-time protection."
    if antivirus:
        return "Windows Defender is on, but real-time protection is OFF."
    return ("Windows Defender is not the active antivirus on this PC. Another program may be "
            "protecting it, or nothing is.")
