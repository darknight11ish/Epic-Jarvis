#!/usr/bin/env python3
"""test_tools_switch_many.py - several tools switched on by ONE card and ONE
Windows Hello (the owner, 2026-12-01).

    py -3 -B backend/test_tools_switch_many.py

WHAT THE OWNER ASKED: "Can you change the code so one windows hello can
activate as many as I want?" 49 of 95 tools were off on his PC, and each one
needed its own card and its own Windows Hello.

WHAT THIS IS, and what it is NOT. `POST /api/asks_first/tools` now also takes
`{"tools": [...], "enabled": true}`. That raises ONE card that names every tool
in it, and approving that card is ONE change to [tools].enabled. It is the
GitHub group switch's shape with the owner's own list. It is NOT a bulk
approval of separate cards - there is only ever one card, and it says every
name it will switch on.

WHAT THIS SUITE PINS:

  1. ONE card, and it NAMES every tool (by its plain label) and its count.
  2. Nothing is written before a person says yes; the write after a yes turns
     on exactly the names on the card, together.
  3. A name that cannot be switched here refuses the WHOLE request - a card
     never offers less than it says.
  4. Names already on are dropped from the card; all on = no card at all.
  5. From the phone: no card (ON is requested from the PC, as for one tool).
  6. OFF of several at once is refused here - OFF is per tool, and instant.
  7. A no writes nothing; a single tool turned off while the card waits
     withdraws the card, so a later yes writes nothing.
  8. While the card waits, every tool on it reads "waiting" on the page.

Stubs only: no network, no Windows Hello, no real settings file.
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-tools-many-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_LOG_DIR"] = str(_TMP / "logs")
os.environ["JARVIS_FRAMEWORK_TOML"] = str(_TMP / "jarvis-framework.toml")
os.environ.pop("JARVIS_BACKEND", None)
(_TMP / "config").mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_asks_first.py")
if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))

import jarvis_asks_first as AF  # noqa: E402

PASSED: list = []
FAILED: list = []


def check(name, fn):
    try:
        fn()
        PASSED.append(name)
        print(f"  PASS  {name}")
    except Exception:
        FAILED.append(name)
        print(f"  FAIL  {name}")
        traceback.print_exc()


class _V:
    def __init__(self, outcome):
        self.tier = "ask"
        self.outcome = outcome
        self.allowed = outcome == "approved"
        self.reason = outcome


class Rig:
    """One request's world: what is on, what the card said, what was written."""

    def __init__(self, on=(), answer="approved"):
        self.on = set(on)
        self.answer = answer
        self.cards = []
        self.writes = []
        self.spawned = []

    def gate(self, action, detail, card):
        self.cards.append((action, detail, card))
        return _V(self.answer)

    def write(self, tool, on):
        self.writes.append((tool, on))

    def run(self, body, here=True, run_spawned=True):
        AF._T_STATE["pending"].clear()
        AF._T_STATE["withdrawn"].clear()
        real_set = AF.tools_enabled_set
        AF.tools_enabled_set = lambda: set(self.on)
        try:
            code, out = AF.request_tool_enable(
                body, gate=self.gate, tier_of=lambda a: "ask",
                spawn=self.spawned.append, write=self.write,
                armed=lambda: True, here=here)
            if run_spawned:
                for fn in self.spawned:
                    fn()
            return code, out
        finally:
            AF.tools_enabled_set = real_set


def _two_off():
    names = [t for t in AF.SWITCHABLE_TOOL_NAMES if AF._app_can_switch(t)]
    assert len(names) >= 3, names
    return names[0], names[1], names[2]


def t_one_card_names_every_tool():
    a, b, _ = _two_off()
    r = Rig()
    code, out = r.run({"tools": [a, b], "enabled": True})
    assert code == 202, (code, out)
    assert out["count"] == 2 and out["tools_named"] == [a, b], out
    assert len(r.cards) == 1, "exactly ONE card"
    action, detail, card = r.cards[0]
    assert action == AF.ENABLE_TOOL_ACTION
    for n in (a, b):
        assert AF.tool_label(n) in card, (n, card)
    assert "these 2 abilities" in card, card
    assert "If you say no: nothing changes" in card


def t_one_write_after_yes():
    a, b, _ = _two_off()
    r = Rig()
    real_many = AF.set_tools_enabled_many
    seen = []
    AF.set_tools_enabled_many = lambda names, on, path=None: seen.append((tuple(names), on)) or {}
    try:
        r.write = lambda t, on: AF.set_tools_enabled(t, on)
        r.run({"tools": [a, b], "enabled": True})
    finally:
        AF.set_tools_enabled_many = real_many
    assert seen == [((a, b), True)], seen


def t_nothing_written_before_yes():
    a, b, _ = _two_off()
    r = Rig()
    r.run({"tools": [a, b], "enabled": True}, run_spawned=False)
    assert r.writes == [] and r.cards == []


def t_bad_name_refuses_everything():
    a, b, _ = _two_off()
    r = Rig()
    code, out = r.run({"tools": [a, "no_such_tool_at_all", b], "enabled": True})
    assert code == 403, (code, out)
    assert "Nothing was switched on" in out["error"]
    assert r.cards == [] and r.writes == []


def t_already_on_dropped():
    a, b, c = _two_off()
    r = Rig(on={a})
    code, out = r.run({"tools": [a, b, c], "enabled": True})
    assert code == 202 and out["tools_named"] == [b, c], out
    assert AF.tool_label(a) not in r.cards[0][2]
    r2 = Rig(on={a, b})
    code, out = r2.run({"tools": [a, b], "enabled": True})
    assert code == 200 and out["changed"] is False and r2.cards == []


def t_phone_may_request_with_one_card():
    # Since 2026-12-13 (the owner's ruling) the phone may ASK: it raises the
    # same ONE card, approved with that phone's fingerprint or PIN.
    a, b, _ = _two_off()
    r = Rig()
    code, out = r.run({"tools": [a, b], "enabled": True}, here=False)
    assert code == 202 and out.get("waiting") is True, (code, out)
    assert out.get("tools_named") == [a, b], out
    assert len(r.cards) == 1, r.cards


def t_off_many_refused():
    a, b, _ = _two_off()
    r = Rig(on={a, b})
    code, out = r.run({"tools": [a, b], "enabled": False})
    assert code == 400, (code, out)
    assert r.writes == []


def t_no_writes_nothing():
    a, b, _ = _two_off()
    r = Rig(answer="denied")
    r.run({"tools": [a, b], "enabled": True})
    assert r.writes == []
    assert AF._T_STATE["last"].get("outcome") == "denied", AF._T_STATE["last"]


def t_waiting_rows_and_withdraw():
    a, b, _ = _two_off()
    r = Rig()
    r.run({"tools": [a, b], "enabled": True}, run_spawned=False)
    rows = {i["id"]: i for i in AF.tools_status(here=True)["items"]}
    waiting = {AF.real_tool(k) for k, v in rows.items() if v["waiting"]}
    assert {a, b} <= waiting, waiting
    pid = AF._T_STATE["pending"]["id"]
    real_set = AF.tools_enabled_set
    AF.tools_enabled_set = lambda: {a}
    try:
        AF.request_tool_enable({"tool": a, "enabled": False}, write=lambda t, on: None,
                               armed=lambda: True, here=True)
    finally:
        AF.tools_enabled_set = real_set
    assert pid in AF._T_STATE["withdrawn"], "turning one off withdraws the card"
    for fn in r.spawned:
        fn()
    assert r.writes == [], r.writes


def main() -> int:
    print("test_tools_switch_many.py")
    for name, fn in [
        ("one card names every tool and the count", t_one_card_names_every_tool),
        ("a yes is ONE write of exactly those tools", t_one_write_after_yes),
        ("nothing is written before a person says yes", t_nothing_written_before_yes),
        ("an unswitchable name refuses the whole request", t_bad_name_refuses_everything),
        ("tools already on are dropped; all on = no card", t_already_on_dropped),
        ("the phone may request it, with one card", t_phone_may_request_with_one_card),
        ("several OFF at once is refused (OFF is per tool)", t_off_many_refused),
        ("a no writes nothing", t_no_writes_nothing),
        ("rows read waiting; one turned off withdraws the card", t_waiting_rows_and_withdraw),
    ]:
        check(name, fn)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
