"""jarvis_wake_pc.py - "what is my PC's wake address?" (2026-12-12).

WHAT IT IS FOR
Atlas stops when the PC sleeps. The phone app can wake a sleeping PC with a
small wake-up signal on the home Wi-Fi (jarvis-client's WakePc.kt), but it
needs the PC's network card address to do it. This module is the PC's half:
it reads that address from Windows and says it in plain words, and it explains
the two settings a PC needs before it will wake this way.

WHAT IT NEVER DOES
    * Never changes a setting: turning waking on stays the owner's own step,
      in Windows and in the PC's start-up settings.
    * Never sends anything anywhere. The address is only said in the answer.
    * Never names a virtual network card (Tailscale, NordVPN, Hyper-V and
      the like): those cannot wake the PC.

    python3 test_wake_pc.py
"""
from __future__ import annotations

import csv
import io
import re
import os
import subprocess
import sys
from typing import Callable, Optional

_SKIP = re.compile(r"tailscale|nord|vethernet|virtual|vmware|vbox|hyper-v|bluetooth|loopback|miniport|"
                   r"vpn|tap-|wireguard|zerotier|npcap|teredo|isatap", re.I)
_WIFI = re.compile(r"wi-?fi|wireless|wlan|802\.11", re.I)
_MAC = re.compile(r"^[0-9A-F]{2}(?:-[0-9A-F]{2}){5}$", re.I)

SETUP_STEPS = (
    "Two settings let the phone wake this PC. Both are yours to change, and I have not changed either.\n"
    "1. In Windows: open Device Manager, open Network adapters, double-click your wired network card, "
    "and on the Power Management tab tick \"Allow this device to wake the computer\" and \"Only allow a "
    "magic packet to wake the computer\". On the Advanced tab, set \"Wake on Magic Packet\" to Enabled "
    "if it is listed.\n"
    "2. In the PC's start-up settings (the screen you reach by pressing Delete or F2 as the PC starts), "
    "turn on the setting called \"Wake on LAN\" or \"Power on by PCI-E\", if your PC has one.\n"
    "Waking works best from sleep, and best over a cable: most PCs cannot be woken over Wi-Fi. The phone "
    "must be on the same home Wi-Fi as the PC.")


def _child_env() -> dict:
    """A narrow environment for getmac - never the whole parent, so the pairing
    token is not handed to a child program (the same shape as jarvis_wifi's)."""
    try:
        import jarvis_child_env  # type: ignore
        return jarvis_child_env.inherited(names=("PATH",))
    except Exception:                                         # noqa: BLE001
        return {name: os.environ[name] for name in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP")
                if os.environ.get(name)}


def _run_getmac() -> str:
    """Windows' own list of network cards, as CSV. '' anywhere else or on failure."""
    if not sys.platform.startswith("win"):
        return ""
    try:
        out = subprocess.run(["getmac", "/fo", "csv", "/nh", "/v"], capture_output=True, timeout=8,
                             env=_child_env(),
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return out.stdout.decode("utf-8", "replace") if out.returncode == 0 else ""
    except Exception:                                         # noqa: BLE001
        return ""


def adapters(run: Optional[Callable[[], str]] = None) -> list:
    """Real network cards on this PC: [{"name", "card", "address", "connected", "wifi"}], wired first."""
    text = (run or _run_getmac)()
    found = []
    for row in csv.reader(io.StringIO(text)):
        if len(row) < 4:
            continue
        name, card, mac, transport = (c.strip() for c in row[:4])
        if not _MAC.match(mac) or _SKIP.search(name + " " + card):
            continue
        address = mac.upper().replace("-", ":")
        if address in ("00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF"):
            continue
        found.append({"name": name, "card": card, "address": address,
                      "connected": "disconnected" not in transport.lower(),
                      "wifi": bool(_WIFI.search(name + " " + card))})
    found.sort(key=lambda a: (not a["connected"], a["wifi"]))
    return found


def address_answer(run: Optional[Callable[[], str]] = None) -> str:
    cards = adapters(run)
    if not cards:
        return ("I could not read this PC's network card address. In Windows, open Settings, Network and "
                "internet, your connection, and look for \"Physical address\". Type it in the phone app "
                "under Brain, PC help, Wake my PC.")
    best = cards[0]
    lines = [f"This PC's wake address is {best['address']} ({best['name']}"
             + (", connected now)." if best["connected"] else ", not connected now).")]
    if best["wifi"]:
        lines.append("That is a Wi-Fi card, and most PCs cannot be woken over Wi-Fi. A cable works far better.")
    others = [c for c in cards[1:] if c["connected"]][:2]
    for c in others:
        lines.append(f"Another card: {c['address']} ({c['name']}).")
    lines.append("Type it in the phone app under Brain, PC help, Wake my PC. Say \"how do I set up waking my "
                 "PC?\" for the two settings the PC needs first.")
    return " ".join(lines)


def chat(do: str, run: Optional[Callable[[], str]] = None) -> str:
    if do == "setup":
        return SETUP_STEPS
    return address_answer(run)
