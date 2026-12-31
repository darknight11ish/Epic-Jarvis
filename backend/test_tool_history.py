"""test_tool_history.py - which tools were on, off, used or not used.

    python -B backend/test_tool_history.py

The owner asked on 2026-12-27 for a tool history in the log and the log page.
The log already held one line per turn that used tools; this checks the reader
(jarvis_skill_discovery.tool_history), the new line written for every switch
(jarvis_asks_first) and the answer behind GET /api/tools/history
(jarvis_brain_reads). No model, no network, a temp settings folder.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

_SCRATCH = tempfile.TemporaryDirectory(prefix="jarvis-tool-history-test-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _SCRATCH.name
os.environ["JARVIS_CONFIG_DIR"] = _SCRATCH.name

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE / "rebuilt"))
import _where  # noqa: E402

_where.require_shipped("jarvis_skill_discovery.py", "jarvis_brain_reads.py",
                       "jarvis_asks_first.py")

import jarvis_asks_first as AF  # noqa: E402
import jarvis_brain_reads as B  # noqa: E402
import jarvis_skill_discovery as SD  # noqa: E402

PASSED: list = []
FAILED: list = []


def check(name: str, ok: bool, detail="") -> None:
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok or not detail else f": {detail}"))
    (PASSED if ok else FAILED).append(name)


NOW = 1_800_000_000.0


def _log(folder: Path, rows: list) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    name = "jarvis-" + time.strftime("%Y-%m-%d", time.gmtime(NOW)) + ".jsonl"
    with open(folder / name, "w", encoding="utf-8") as fh:
        for t, event, detail in rows:
            fh.write(json.dumps({"t": t, "event": event, "detail": detail}) + "\n")
        fh.write("not json tools.switch\n")


def _step(tool, ran=True, ok=True):
    return {"tool": tool, "ran": ran, "ok": ok, "outcome": "auto"}


def main() -> int:
    logs = Path(_SCRATCH.name) / "history-logs"
    _log(logs, [
        (NOW - 500, "agent.chain", {"turn": "a", "steps": [
            _step("web_search"), _step("web_search", ok=False), _step("shell_exec", ran=False)]}),
        (NOW - 400, "asks_first.tools.enabled", {"tool": "file_read"}),
        (NOW - 399, "tools.switch", {"tools": ["file_read"], "on": True}),
        (NOW - 300, "tools.switch", {"tools": ["file_read"], "on": False}),
        (NOW - 200, "agent.chain", {"turn": "b", "steps": [_step("web_search")]}),
        (NOW - 100, "gate.auto", {"action": "x"}),
    ])
    got = SD.tool_history(90, log_dir=logs, now=NOW)
    web = got["tools"].get("web_search") or {}
    check("runs and failures are counted", web.get("used") == 3 and web.get("failed") == 1, web)
    check("the newest use is kept", web.get("last_used") == NOW - 200, web)
    shell = got["tools"].get("shell_exec") or {}
    check("a refused call is not counted as used",
          shell.get("used") == 0 and shell.get("not_run") == 1, shell)
    check("switch lines are read, oldest first",
          [s["on"] for s in got["switches"]] == [True, True, False], got["switches"])
    check("an empty folder answers empty",
          SD.tool_history(90, log_dir=logs / "none", now=NOW)
          == {"tools": {}, "switches": []})

    view = dict(history=got, enabled={"web_search", "calculator"},
                known=["web_search", "calculator", "file_read"],
                label=lambda n: n.replace("_", " ").title(), logging=True)
    code, out = B.tool_history_view({}, **view)
    rows = {r["tool"]: r for r in out.get("tools", [])}
    check("the route answers", code == 200 and out["ok"], (code, out))
    check("on and used", rows["web_search"]["on"] and rows["web_search"]["used"] == 3, rows)
    check("on and never used",
          rows["calculator"]["on"] and rows["calculator"]["used"] == 0, rows["calculator"])
    check("off, with when it was switched",
          not rows["file_read"]["on"] and rows["file_read"]["changed"] == NOW - 300,
          rows["file_read"])
    check("a tool in the log but no longer built in is still listed", "shell_exec" in rows)
    check("one change logged twice is shown once, newest first",
          [c["on"] for c in out["changes"]] == [False, True], out["changes"])
    # With the technical audit log off, the route says so and its note says
    # any counts are only old files on the PC (test_audit_log_consent covers
    # the real framework state; this pins the route's own words).
    code, off = B.tool_history_view({}, **{**view, "logging": False})
    check("logging off is reported and explained",
          code == 200 and off.get("logging") is False
          and off.get("note") == B.TOOL_HISTORY_NOTE_OFF
          and "old log files" in off.get("note", ""), (code, off.get("logging"),
                                                       off.get("note")))
    check("... while the old counts are still listed honestly",
          any(r["tool"] == "web_search" and r["used"] == 3 for r in off["tools"]),
          off.get("tools"))
    code, out = B.tool_history_view({"app_locked": ["1"]}, **view)
    check("App lock withholds it", out.get("withheld") is True and out["tools"] == [], out)
    check("the path is one of this module's",
          B.TOOL_HISTORY_PATH == "/api/tools/history" and B.TOOL_HISTORY_PATH in B.PATHS)

    # The switch line is written by the real writer, and only for a real change.
    settings = Path(_SCRATCH.name) / "jarvis-framework.toml"
    settings.write_text((HERE / "rebuilt" / "jarvis-framework.toml")
                        .read_text(encoding="utf-8"), encoding="utf-8")
    lines: list = []
    keep, AF._audit = AF._audit, lambda event, detail: lines.append((event, detail))
    try:
        AF.set_tools_enabled("calculator", False, path=settings)
        AF.set_tools_enabled("calculator", False, path=settings)
        AF.set_tools_enabled("calculator", True, path=settings)
    finally:
        AF._audit = keep
    switches = [d for e, d in lines if e == "tools.switch"]
    check("one line for each real change",
          switches == [{"tools": ["calculator"], "on": False},
                       {"tools": ["calculator"], "on": True}], lines)

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
