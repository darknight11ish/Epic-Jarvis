"""A new way out cannot arrive unnoticed (the owner's "cover EVERY exit path", 2026-12-21).

    python3 backend/test_outside_exits.py

Every backend module that imports a network library must be named in
docs/OUTSIDE-EXITS.md, the inventory behind "What left this PC". The list itself is
watched at the socket (jarvis_outside_log), so it covers a new module anyway - this
test keeps the INVENTORY, and the plain sentences under the list, honest.
"""
import glob
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
NET = re.compile(r"^\s*(?:import|from)\s+(urllib\.request|urllib3|requests|http\.client|httpx|smtplib|"
                 r"imaplib|poplib|ftplib|aiohttp|websockets?|socket|telnetlib|xmlrpc\.client|paramiko)\b", re.M)
doc = (REPO / "docs" / "OUTSIDE-EXITS.md").read_text(encoding="utf-8")
PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


mods = []
for f in sorted(glob.glob(str(HERE / "jarvis_*.py")) + glob.glob(str(HERE / "rebuilt" / "jarvis_*.py"))):
    if NET.search(Path(f).read_text(encoding="utf-8", errors="replace")):
        mods.append(os.path.basename(f))
missing = [m for m in mods if f"`{m}`" not in doc]
check("every backend module that imports a network library is in the inventory", not missing,
      "add to docs/OUTSIDE-EXITS.md, Door A: " + ", ".join(missing))
check("the inventory names every door, including the ones the list cannot see",
      all(d in doc for d in ("Door A", "Door B", "Door C", "Door D", "Door E", "Door F"))
      and "NOT watched" in doc)
sys.path.insert(0, str(HERE))
os.environ.setdefault("JARVIS_CONFIG_DIR", str(Path(os.environ.get("TEMP", ".")) / "jarvis-exits-test"))
import jarvis_outside_log as L  # noqa: E402
check("the screen says what it cannot see, in words that match the inventory",
      any("update check" in s for s in L.CANNOT_SEE) and any("phone" in s for s in L.CANNOT_SEE))
print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
