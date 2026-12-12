"""test_update_finds_python.py - the deploy-managed update route must not need the
`py` launcher on PATH (2026-12-11, owner's PC: "the py launcher is not on PATH, so
tools\\update_backend.py cannot be run", still 0.2.792).

    python3 backend/test_update_finds_python.py

Source-text pins on scripts/update-jarvis.ps1 (the script is PowerShell and runs on
Windows only): the route asks Find-Python, which RUNS each candidate (py -3,
python, python3) and returns the interpreter's full path, and no longer stops on
a missing `py`.
"""
import re
import sys
from pathlib import Path

SRC = (Path(__file__).resolve().parent.parent / "scripts" / "update-jarvis.ps1").read_text(encoding="utf-8")
FAILED = []


def check(name, cond):
    print(("ok    " if cond else "FAIL  ") + name)
    if not cond:
        FAILED.append(name)


start = SRC.index("1b. the deploy route")
end = SRC.index("# --- 2. the newest code")
route = SRC[start:end]

check("the route uses Find-Python", "$py = Find-Python" in route)
check("it runs the interpreter Find-Python found", "Invoke-NativeLogged $py.Exe" in route)
check("it no longer stops just because `py` is missing",
      "Get-Command 'py'" not in route and "py launcher is not on PATH" not in route)
check("it still says plainly when no Python works at all",
      "no working Python was found" in route and "Finish-Run 'stopped'" in route)
check("-B is kept so no __pycache__ lands in the repository", "'-B', $deployTool" in route)
fp = SRC[SRC.index("function Find-Python"):]
check("Find-Python tries py -3, python and python3 and runs each",
      "'py -3', 'python', 'python3'" in fp.split("# --- is anything")[0]
      and "sys.executable" in fp.split("# --- is anything")[0])
print(f"\n{len([1])*0 + 6 - len(FAILED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
