#!/usr/bin/env python3
"""find_gate_block_position.py - brute-force where the vault _TOOL_ACTIONS block
can live without breaking the two patch reversals that test_github_tools runs."""
import shutil
import subprocess
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent
GATE = REPO / "jarvis-backend" / "jarvis_gate.py"
PATCHES = {"github": REPO / "backend" / "github-tools.patch",
           "websearch": REPO / "backend" / "web-search-grant.patch"}

text = GATE.read_text(encoding="utf-8")
marker = "\n# --------------------------------------------------------------------------\n#   The whole-vault composites"
start = text.index(marker)
block = text[start:]
trimmed = text[:start].rstrip("\n") + "\n"


def run_rev(apply_to: bytes, patch: Path) -> tuple[int, str]:
    box = Path(tempfile.mkdtemp(prefix="gatepos-"))
    try:
        (box / "jarvis_gate.py").write_bytes(apply_to)
        subprocess.run(["git", "init", "-q"], cwd=box, capture_output=True)
        subprocess.run(["git", "config", "core.autocrlf", "false"], cwd=box,
                       capture_output=True)
        r = subprocess.run(["git", "apply", "-R", str(patch)], cwd=box,
                           capture_output=True, text=True)
        return r.returncode, r.stderr[-200:]
    finally:
        shutil.rmtree(box, ignore_errors=True)


print("no-block result:")
for name, patch in PATCHES.items():
    print(" ", name, run_rev(trimmed.encode(), patch))

lines = trimmed.splitlines(keepends=True)
block_lines = block.splitlines(keepends=True)
candidates = []
for i, line in enumerate(lines):
    if line.startswith("if __name__"):
        candidates.append((i, "before __main__ guard"))
    if line.startswith("_RISK.update({") or line.startswith("_TOOL_ACTIONS.update({"):
        candidates.append((i, f"before {line.strip()[:20]} at {i}"))
# also absolute EOF
print("\ncandidate results (both patches must return 0):")
for idx, label in candidates:
    new = "".join(lines[:idx]) + block + "".join(lines[idx:])
    ok = {name: run_rev(new.encode(), patch)[0] for name, patch in PATCHES.items()}
    status = "PASS" if all(v == 0 for v in ok.values()) else "fail"
    if status == "PASS" or label.startswith("before __main__"):
        print(f"  {status} {label} {ok}")
print("\nabsolute EOF:", {name: run_rev(text.encode(), p)[0] for name, p in PATCHES.items()})
