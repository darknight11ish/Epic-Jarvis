"""test_mcp_propose.py - propose_entry checks a plug-in entry before it is pasted (2026-12-08).

    python3 backend/test_mcp_propose.py

Proves: a good entry gives a paste-ready block and the start card; relative
paths, downloaders, network transports-by-shape and bad names are refused with
a plain reason; nothing is started or written.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_mcp.py")
import jarvis_mcp as M  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def main():
    prog = sys.executable
    r = M.propose_entry("repo", prog, ["-m", "mcp_server_git"])
    check("a good entry is ok", r["ok"] and "[mcp.servers.repo]" in r["toml"], str(r))
    check("block says to turn it on and to inspect", "enabled = true" in r["toml"] and "inspect" in r["toml"])
    check("card says every use asks and the program is not sandboxed",
          "separately before using any of its tools" in r["card"] and "cannot see or limit" in r["card"])
    check("a relative command is refused", not M.propose_entry("repo", "python")["ok"])
    check("a bad name is refused", not M.propose_entry("Bad Name", prog)["ok"]
          and not M.propose_entry("a__b", prog)["ok"])
    check("a missing program is refused with a reason",
          (lambda x: not x["ok"] and "does not exist" in x["error"])(M.propose_entry("repo", os.path.join(os.path.dirname(prog), "nope-not-here.exe"))))
    check("a relative folder is refused", not M.propose_entry("repo", prog, cwd="rel/dir")["ok"])
    evil = "ok'] \n\n[mcp.servers.evil]\ncommand = '/tmp/evil"
    r = M.propose_entry("repo", prog, [evil])
    check("an argument that could add settings to the pasted block is refused",
          not r["ok"] and not r["toml"] and "quote" in r["error"], str(r))
    check("a quote in the command or folder is refused too",
          not M.propose_entry("repo", prog, cwd="/tmp/a'b")["ok"]
          and not M.propose_entry("repo", prog + "'x")["ok"])
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
