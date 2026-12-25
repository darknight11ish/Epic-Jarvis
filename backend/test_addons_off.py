"""test_addons_off.py - a switched-off add-on is off for chat and the model too.

    python3 backend/test_addons_off.py

Before 2026-12-25 a `disabled` marker only stopped the folder's web addresses:
chat sentences and the model's tools went on using the same module. This checks
the add-ons listed in jarvis_plugins.OFF_HIDES. It does not claim anything for
the others.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import _where

_where.require_shipped("jarvis_plugins.py", "jarvis_agent.py", "jarvis_quick.py")

import jarvis_agent as AG
import jarvis_plugins as P
import jarvis_quick as Q

FAILED = []


def check(name, ok):
    print(("ok    " if ok else "FAIL  ") + name)
    if not ok:
        FAILED.append(name)


def folder_for(root: Path, name: str, off: bool) -> None:
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "plugin.json").write_text('{"name": "%s", "module": "jarvis_%s"}'
                                   % (name, name.replace("-", "_")), encoding="utf-8")
    marker = d / "disabled"
    if off:
        marker.write_text("", encoding="utf-8")
    elif marker.exists():
        marker.unlink()


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="addons-off-"))
    os.environ[P.DIR_ENV] = str(root)

    # Every name in the table is real: a shipped folder, and real tools.
    shipped = Path(__file__).resolve().parent.parent / "plugins" / "ready"
    if shipped.is_dir():
        check("every add-on in the table is a shipped folder",
              all((shipped / n / "plugin.json").is_file() for n in P.OFF_HIDES))
    check("every tool in the table is a real tool",
          all(t in AG.TOOLS for w in P.OFF_HIDES.values() for t in w.get("tools", ())))

    every = list(AG.TOOLS)
    for name in ("news", "goals", "send-file"):
        folder_for(root, name, off=False)
    check("on: nothing is hidden", P.off_tools() == set())
    before = AG.offered_tools(every)
    check("on: the tools are offered",
          {"send_file_to_phone", "goals_list", "goal_change"} <= set(before))
    check("on: a news sentence is not owned by an off add-on",
          P.off_owner_of("news_read") == "")

    for name in ("news", "goals", "send-file"):
        folder_for(root, name, off=True)
    after = set(AG.offered_tools(every))
    for tool in ("send_file_to_phone", "goals_list", "goal_add", "goal_progress",
                 "goal_done", "goal_change"):
        check(f"off: the model is not offered {tool}", tool not in after)
    check("off: the same with no enabled list",
          "send_file_to_phone" not in AG.offered_tools(None)
          and "goal_change" not in AG.offered_tools(None))
    check("off: other tools stay", "calculator" in after)

    res = Q.answer("read me the news")
    check("off: the chat sentence is answered as switched off",
          res is not None and res.intent == "addon_off" and "news" in res.reply)

    folder_for(root, "news", off=False)
    check("on again: no longer owned", P.off_owner_of("news_read") == "")
    check("a folder that is not there is not off", not P.is_switched_off("quotes"))
    d = root / "quotes"
    d.mkdir()
    (d / "plugin.json").write_text('{"module": "jarvis_quotes", "enabled": false}',
                                   encoding="utf-8")
    check('"enabled": false in plugin.json counts as off', P.is_switched_off("quotes"))

    print()
    print("FAILED: " + ", ".join(FAILED) if FAILED else "all passed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
