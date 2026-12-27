#!/usr/bin/env python3
"""Writes "What asks first"'s contract file for both apps, and checks it.

    python3 tools/gen_asks_first_cases.py            # write both copies
    python3 tools/gen_asks_first_cases.py --check    # compare only

What GET /api/asks_first really answers (backend/jarvis_asks_first.py), in
named situations, made by the real code - nothing is written by hand - and
the words both apps show next to it:

    jarvis-desktop/tests/fixtures/asks-first-cases.json
    jarvis-client/app/src/test/resources/contract/asks-first-cases.json

(byte-identical). Both apps build against it: the desktop's Rust and
JavaScript tests (tests/asks-first.mjs), and the phone's AsksFirstTest.

Every tier is a fake made here, so the file is the same on every machine.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-asks-first-cases-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP)
for p in (BACKEND, BACKEND / "rebuilt"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import jarvis_asks_first as AF  # noqa: E402
import jarvis_security_level as SL  # noqa: E402

DESKTOP = ROOT / "jarvis-desktop" / "tests" / "fixtures" / "asks-first-cases.json"
PHONE = (ROOT / "jarvis-client" / "app" / "src" / "test" / "resources" / "contract"
         / "asks-first-cases.json")
COPIES = (DESKTOP, PHONE)

#: The shipped tiers (backend/rebuilt/jarvis-framework.toml), for the cases.
SHIPPED = {
    "web_research": "ask", "read_calendar": "auto", "calendar_read": "auto",
    "email_read": "auto", "notes_search": "auto", "home_read": "auto", "home_control": "ask",
    "read_files_readonly": "auto", "draft_email": "ask", "send_email": "ask",
    "edit_calendar_event": "ask", "delete_calendar_event": "ask", "delete_file": "ask",
    "run_shell_on_host": "ask", "spend_money": "ask", "control_computer": "ask",
    "change_own_config": "ask", "loosen_what_asks_first": "ask", "modify_own_code": "ask",
    "post_to_external_service": "never", "open_public_tunnel": "never",
    "read_joplin_note": "auto", "create_joplin_note": "notify", "edit_joplin_note": "ask",
    "delete_joplin_note": "never", "read_logseq_page": "auto", "append_logseq_journal": "auto",
    "create_logseq_page": "auto", "edit_logseq_page": "ask", "delete_logseq_page": "never",
    "append_obsidian_daily": "auto", "write_notes_after_outside_text": "ask",
    "browse_model_catalog": "auto", "download_model": "ask", "switch_model": "ask",
    "rollback_model": "auto", "models_create": "ask", "schedule_repeat": "ask",
    "search_the_web": "ask", "stop_asking_before_every_web_search": "ask",
    "power_manage": "auto", "second_card_enable": "ask", "second_card_browser_enable": "ask",
    "wiki_update": "ask", "big_model_enable": "ask", "learning_enable": "ask",
    "history_enable": "ask", "learning_auto_enable": "ask", "learning_sensitive_enable": "ask",
    "custom_voice": "ask", "better_voice_enable": "ask", "enable_reading_tool": "ask",
    # 2026-11-10 23:00 PT, the owner's "make GitHub reads card-free" (and the
    # 2026-11-11 union): the one action the five GitHub read tools share. The
    # shipped file itself says "auto" now, so the simulated PC must too.
    "github_inspect": "auto",
    # 2026-11-11 (Q3/Q4 and Q-D/Q7): the library search's own two actions and
    # the two local review gates all ship "auto" in both settings files, so the
    # simulated PC must say so too - otherwise every case draws "Asks you first,
    # every time" over a line the shipped file says never asks.
    "github_search_run": "auto",
    "github_search_run_authenticated": "auto",
    "review_changes": "auto",
    "check_records": "auto",
}


def _with(tiers: dict, *, lights=False, lights_waiting=False, loosen_waiting=None,
          search_every=False, tools_enabled=(), tool_waiting=None, lockdown=False,
          lockdown_waiting=False, level=None, level_waiting=None):
    AF._reset_for_tests()
    SL._reset_for_tests()
    SL._config_dir = lambda: _TMP
    (_TMP / "security_level.json").unlink(missing_ok=True)
    if level:
        SL.set_level(level)
    if level_waiting:
        SL._STATE["pending"].update(id="s1", level=level_waiting, since=0)
    # The vault organizer's switch keeps its own module-global pending state;
    # clear it too, or every generated case would inherit the previous case's
    # waiting card (2026-10-31, found by the desktop fixture test).
    try:
        import jarvis_vault_organizer as VO
        VO._PENDING.clear()
        VO._LAST_CARD.clear()
    except Exception:                       # noqa: BLE001 - older tree
        pass
    # The file's own tiers, and what Lockdown leaves of them (lockdown_tier).
    AF._file_tier = lambda a: tiers.get(a, "ask")
    AF._tier = lambda a: AF.lockdown_tier(a, SL.level_tier(a, tiers.get(a, "ask")))
    AF._search_asks_every_time = lambda: search_every
    AF._file_tiers = lambda: dict(tiers)
    AF._config_dir = lambda: _TMP
    AF.tools_enabled_set = lambda: set(tools_enabled)
    f = _TMP / "asks_first.json"
    if lights:
        f.write_text(json.dumps({"lights": True, "changed": 0}), encoding="utf-8")
    elif f.exists():
        f.unlink()
    if lights_waiting:
        AF._LS_STATE["pending"].update(id="l1", since=0)
    if loosen_waiting:
        AF._L_STATE["pending"].update(id="p1", action=loosen_waiting, since=0)
    if tool_waiting:
        AF._T_STATE["pending"].update(id="t1", tool=tool_waiting, since=0)
    k = _TMP / "lockdown.json"
    if lockdown:
        k.write_text(json.dumps({"on": True, "changed": 0}), encoding="utf-8")
    elif k.exists():
        k.unlink()
    if lockdown_waiting:
        AF._K_STATE["pending"].update(id="k1", since=0)


def cases() -> dict:
    out = {}
    _with(SHIPPED)
    out["pc_shipped"] = AF.view(here=True)
    out["phone_shipped"] = AF.view(here=False)
    stricter = dict(SHIPPED, calendar_read="ask", create_joplin_note="ask",
                    email_read="never", send_email="auto")
    _with(stricter, lights=True, search_every=True, tools_enabled=["calendar_read"])
    out["pc_stricter_lights_on"] = AF.view(here=True)
    _with(stricter, lights_waiting=True, loosen_waiting="calendar_read",
          tool_waiting="email_read")
    out["phone_cards_waiting"] = AF.view(here=False)
    # Lockdown (2026-09-28): on, as the PC and the phone see it, and with
    # the card to turn it off waiting.
    _with(SHIPPED, lockdown=True)
    out["pc_lockdown_on"] = AF.view(here=True)
    out["phone_lockdown_on"] = AF.view(here=False)
    _with(SHIPPED, lockdown=True, lockdown_waiting=True)
    out["pc_lockdown_off_card_waiting"] = AF.view(here=True)
    # The security level (2026-12-26): Maximum as each app sees it, and the
    # card to lower it waiting.
    _with(SHIPPED, level="maximum")
    out["pc_level_maximum"] = AF.view(here=True)
    out["phone_level_maximum"] = AF.view(here=False)
    _with(SHIPPED, level="maximum", level_waiting="moderate")
    out["pc_level_lower_waiting"] = AF.view(here=True)
    # D4, 2026-11-04: the Tools page may turn OFF anything that is on, and the
    # same day's decision made every KNOWN tool switchable ON. So what is left
    # in `tools.extra` is a name this PC does not know at all (plugin_scan, a
    # drop-in program's own tool) - and, where the file happens to name them,
    # the three whose own switch decides them. web_search is now one of the 48
    # switch rows and no longer appears in `extra`.
    _with(SHIPPED, tools_enabled=["web_search", "plugin_scan", "calendar_read"])
    out["pc_unlisted_tools_on"] = AF.view(here=True)
    # ... and the same page after the owner turned the unknown one OFF: the row
    # STAYS and says Off, rather than vanishing on the next read.
    _with(SHIPPED, tools_enabled=["web_search", "calendar_read"])
    AF._T_STATE["off_rows"]["plugin_scan"] = {
        "outcome": "disabled", "message": AF._tools_off_said("plugin_scan"), "at": 0}
    out["pc_unlisted_tool_turned_off"] = AF.view(here=True)
    # The master GitHub group switch (2026-11-10): all ten on (so the row is
    # truthfully ON), some of them on (truthfully PARTIAL, never "on"), and its
    # one card waiting. The per-tool list is the same in all three - the group
    # is a separate object, never an item.
    _with(SHIPPED, tools_enabled=list(AF.GITHUB_TOOLS))
    out["pc_github_group_on"] = AF.view(here=True)
    _with(SHIPPED, tools_enabled=list(AF.GITHUB_TOOLS[:4]))
    out["pc_github_group_partial"] = AF.view(here=True)
    _with(SHIPPED, tools_enabled=["web_search"],
          tool_waiting=AF.GITHUB_TOOLS_GROUP)
    out["pc_github_group_card_waiting"] = AF.view(here=True)
    _with(SHIPPED)
    AF._reset_for_tests()
    return {
        "cases": out,
        "switchable": list(AF.SWITCHABLE),
        "loose": dict(AF.LOOSE),
        "tools_switchable": list(AF.TOOLS_SWITCHABLE),
        "words": {
            "title": AF.TITLE, "detail": AF.DETAIL, "missing": AF.MISSING,
            "switch_label": AF.SWITCH_LABEL, "phone_loosen": AF.PHONE_LOOSEN,
            "waiting": AF.WAITING, "pc_only": AF.PC_ONLY, "not_on_list": AF.NOT_ON_LIST,
            "lights_label": AF.LIGHTS_LABEL, "lights_detail": AF.LIGHTS_DETAIL,
            "lights_waiting": AF.LIGHTS_WAITING, "says": dict(AF.SAYS),
            "says_search": AF.SAYS_SEARCH,
            "tools_label": AF.TOOLS_LABEL, "tools_detail": AF.TOOLS_DETAIL,
            "tools_pc_only": AF.TOOLS_PC_ONLY, "tools_not_on_list": AF.TOOLS_NOT_ON_LIST,
            # "Reading a website you named" (2026-12-12): its action, its three
            # modes, what the looser choices take (one card, from either app,
            # 2026-12-20) and what both apps say while Lockdown shuts them.
            "browser_action": AF.BROWSER_ACTION, "browser_modes": list(AF.BROWSER_MODES),
            "browser_card": AF.BROWSER_CARD, "browser_locked": AF.BROWSER_LOCKED,
            # "Remembering how to use an app" (2026-12-13): the same.
            "app_notes_action": AF.APP_NOTES_ACTION,
            "app_notes_modes": list(AF.APP_NOTES_MODES),
            "app_notes_card": AF.APP_NOTES_CARD, "app_notes_locked": AF.APP_NOTES_LOCKED,
            "tools_not_switched_why": AF.TOOLS_NOT_SWITCHED_WHY,
            "no_switch_note": dict(AF.NO_SWITCH_NOTE),
            # The master GitHub group switch's own words and id (2026-11-10).
            "github_group": AF.GITHUB_TOOLS_GROUP,
            "github_group_title": AF.GITHUB_TOOLS_GROUP_TITLE,
            "github_group_what": AF.GITHUB_TOOLS_GROUP_WHAT,
            "github_group_card_title": AF.GITHUB_TOOLS_GROUP_CARD_TITLE,
            "github_group_tools": list(AF.GITHUB_TOOLS),
            "lockdown_label": AF.LOCKDOWN_LABEL, "lockdown_detail": AF.LOCKDOWN_DETAIL,
            "lockdown_on_says": AF.LOCKDOWN_ON_SAYS, "lockdown_off_says": AF.LOCKDOWN_OFF_SAYS,
            "lockdown_on_label": AF.LOCKDOWN_ON_LABEL,
            "lockdown_off_label": AF.LOCKDOWN_OFF_LABEL,
            "lockdown_pc_only": AF.LOCKDOWN_PC_ONLY, "lockdown_waiting": AF.LOCKDOWN_WAITING,
            "lockdown_row_note": AF.LOCKDOWN_ROW_NOTE, "lockdown_action": AF.LOCKDOWN,
        },
    }


def render() -> str:
    return json.dumps(cases(), indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv) -> int:
    text = render()
    if "--check" in argv:
        stale = []
        for path in COPIES:
            have = path.read_text(encoding="utf-8") if path.is_file() else ""
            if have.replace("\r\n", "\n") != text:
                stale.append(str(path.relative_to(ROOT)))
        if stale:
            print("out of date (run python3 tools/gen_asks_first_cases.py): " + ", ".join(stale))
            return 1
        print("asks-first-cases.json: both copies up to date")
        return 0
    for path in COPIES:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
