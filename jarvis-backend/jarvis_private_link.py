"""Is Tailscale ready for the phone? Read-only, answered on this PC.

    "is Tailscale on?"  "what is my PC's Tailscale address?"

WHAT IT DOES. It runs ``tailscale status --json --peers=false`` (a local,
read-only command), looks at the address the phone is told to use
(``JARVIS_HUD_BIND``, the Settings row "Let my phone reach this") and checks
that something answers there. It says so in plain words.

WHAT IT NEVER DOES. It never signs in or out, never switches Tailscale on or
off, never changes a setting, the firewall or the address, never runs
``tailscale serve`` or ``funnel``, and sends nothing anywhere. It reads no
key: of Tailscale's answer it uses the state, this PC's own name and this PC's
own addresses, and nothing about any other device.
"""
from __future__ import annotations

import ipaddress
import json
import os
import shutil
import socket
import subprocess
from pathlib import Path

_LIMIT = 3.0
#: Tailscale's (and NordVPN Meshnet's) address range.
_MESH = ipaddress.ip_network("100.64.0.0/10")


def _program():
    found = shutil.which("tailscale")
    if found:
        return found
    base = os.environ.get("ProgramFiles")
    path = Path(base) / "Tailscale" / "tailscale.exe" if base else None
    return str(path) if path and path.is_file() else None


def read_status():
    """("missing" | "unreadable" | "ok", the parsed answer or None)."""
    program = _program()
    if not program:
        return "missing", None
    try:
        import jarvis_child_env
        done = subprocess.run(
            [program, "status", "--json", "--peers=false"],
            capture_output=True, timeout=_LIMIT, stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            env=jarvis_child_env.inherited())
        data = json.loads(done.stdout.decode("utf-8", "replace"))
    except (OSError, subprocess.SubprocessError, ValueError):
        return "unreadable", None
    return ("ok", data) if isinstance(data, dict) else ("unreadable", None)


def _answers(address, port):
    try:
        with socket.create_connection((address, port), timeout=0.5):
            return True
    except (OSError, ValueError):
        return False


def _phone_address():
    """The address Atlas was told to listen on for the phone, or ""."""
    bind = os.environ.get("JARVIS_HUD_BIND", "").strip()
    if not bind:
        try:
            import jarvis_framework as framework
            bind = str(framework.load_framework().get("security", {})
                       .get("bind_address", "")).strip()
        except Exception:                                    # noqa: BLE001
            bind = ""
    if bind.startswith("127.") or bind in ("localhost", "::1"):
        return ""
    return bind


def _port():
    try:
        return int(os.environ.get("JARVIS_HUD_PORT", "") or 4719)
    except ValueError:
        return 4719


def _own_addresses(data):
    self_ = data.get("Self") or {}
    found = self_.get("TailscaleIPs") or data.get("TailscaleIPs") or []
    return [str(a) for a in found if a]


def _is_mesh(address):
    try:
        return ipaddress.ip_address(address) in _MESH
    except ValueError:
        return False


def _phone_line(ts_addresses, answers):
    """One sentence about the address the phone is told to use."""
    bind = _phone_address()
    port = _port()
    if not bind:
        return ('Letting your phone reach this PC is off. To turn it on, open '
                'Settings, Connection, "Let my phone reach this", and type this '
                "PC's Tailscale address.")
    listening = answers(bind, port)
    here = (f"Atlas is listening there now ({bind}, port {port})." if listening
            else f"Atlas is not listening on {bind}, port {port}, right now.")
    mine = [a for a in ts_addresses if _is_mesh(a)]
    if mine and bind not in mine:
        return (f"The phone address in Settings is {bind}, which is not this PC's "
                f"Tailscale address ({mine[0]}). {here} A phone that uses Tailscale "
                'needs the Tailscale one in "Let my phone reach this".')
    return f"The phone address in Settings is {bind}. {here}"


def words(state, data, what="status", answers=_answers) -> str:
    """The answer for one reading. `what` is "status" or "address"."""
    if state == "missing":
        return ("Tailscale is not installed on this PC. Atlas also works over NordVPN "
                "Meshnet. Nothing was changed.")
    if state != "ok":
        return ("I could not ask Tailscale how it is doing. Open its icon by the clock "
                "to see. Nothing was changed.")
    backend = str(data.get("BackendState") or "")
    if backend == "NeedsLogin":
        return ("Tailscale on this PC is logged out, so your phone cannot reach it that "
                "way. Click the Tailscale icon by the clock and choose Log in. I do not "
                "sign in for you. " + _phone_line([], answers))
    if backend == "Stopped":
        return ("Tailscale on this PC is switched off. Click its icon by the clock and "
                "choose Connect. " + _phone_line([], answers))
    if backend == "NeedsMachineAuth":
        return ("Tailscale is waiting for this PC to be approved on Tailscale's admin "
                "page. Until then the phone cannot reach it that way.")
    if backend != "Running":
        return (f"Tailscale on this PC is not ready yet (it says \"{backend or 'nothing'}\"). "
                "Give it a moment and ask again.")
    mine = _own_addresses(data)
    name = str((data.get("Self") or {}).get("DNSName") or "").rstrip(".").lower()
    address = next((a for a in mine if _is_mesh(a)), "")
    named = (f"This PC's Tailscale name is {name}" if name
             else "This PC has no Tailscale name (MagicDNS is off on Tailscale's admin page)")
    if address:
        named += f" and its address is {address}"
    if what == "address":
        return (named + ". On the phone, pair with the name. In Settings, \"Let my phone "
                "reach this\" takes the address.")
    return f"Tailscale is on and signed in. {named}. " + _phone_line(mine, answers)


def chat(what="status") -> str:
    state, data = read_status()
    return words(state, data, what)
