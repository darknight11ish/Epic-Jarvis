"""Wake my PC, the PC's half (jarvis_wake_pc), and its chat door.

    python3 test_wake_pc.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_wake_pc.py")
require_shipped("jarvis_quick.py")
import jarvis_wake_pc as W  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


GETMAC = (
    '"Wi-Fi","Intel(R) Wi-Fi 6 AX200 160MHz","A0-B1-C2-D3-E4-F5","\\Device\\Tcpip_{1}"\n'
    '"Ethernet","Realtek PCIe 2.5GbE Family Controller","3C-7C-3F-12-34-56","\\Device\\Tcpip_{2}"\n'
    '"Tailscale","Tailscale Tunnel","N/A","Hardware not present"\n'
    '"vEthernet (WSL)","Hyper-V Virtual Ethernet Adapter","00-15-5D-01-02-03","\\Device\\Tcpip_{3}"\n'
    '"Ethernet 2","Realtek USB GbE","11-22-33-44-55-66","Media disconnected"\n'
    'garbage line\n')

cards = W.adapters(lambda: GETMAC)
check("only real cards, wired and connected first",
      [c["address"] for c in cards] == ["3C:7C:3F:12:34:56", "A0:B1:C2:D3:E4:F5", "11:22:33:44:55:66"], cards)
check("Wi-Fi is marked", cards[1]["wifi"] and not cards[0]["wifi"])
check("a disconnected card is marked", not cards[2]["connected"])
ans = W.address_answer(lambda: GETMAC)
check("the answer names the wired card first", ans.startswith("This PC's wake address is 3C:7C:3F:12:34:56 (Ethernet"), ans)
check("the answer says where to type it on the phone", "Wake my PC" in ans)
check("a virtual card is never named", "00:15:5D" not in ans)
wifi_only = '"Wi-Fi","Intel Wireless","A0-B1-C2-D3-E4-F5","\\Device\\Tcpip_{1}"\n'
check("a Wi-Fi-only PC is told plainly", "cannot be woken over Wi-Fi" in W.address_answer(lambda: wifi_only))
check("nothing readable says where to look", "Physical address" in W.address_answer(lambda: ""))
check("off Windows there is no list", W.adapters(lambda: "") == [])
check("setup changes nothing and says so", "I have not changed either" in W.chat("setup"))


def route(t):
    r = Q.match(t)
    return (r.name, (r.f or {}).get("do")) if r else None


for t, do in (("what is my PC's wake address?", "address"), ("what's my pc wake address", "address"),
              ("tell me this computer's network card address", "address"),
              ("how do I wake my PC from my phone?", "setup"), ("how do I set up waking my PC", "setup"),
              ("set up wake on lan", "setup")):
    check(f"{t!r} reaches the door as {do}", route(t) == ("wake_pc", do), route(t))
for t in ("wake me up at 7", "what is my address", "is my pc awake"):
    got = route(t)
    check(f"not ours: {t!r}", got is None or got[0] != "wake_pc", got)
check("read-only intent", "wake_pc" in Q.READ_ONLY_INTENTS)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
