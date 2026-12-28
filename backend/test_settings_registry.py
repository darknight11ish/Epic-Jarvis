"""test_settings_registry.py - "open" and "adjust" any setting, by voice or
chat, on either app (jarvis_settings_registry.py, jarvis_quick.py; the
owner's decisions of 2026-09-27; docs/JARVIS-API.md section 58).

    python3 backend/test_settings_registry.py

Runs anywhere; no Home Assistant, no model, no network, no Windows Hello
(jarvis_owner_check.set_verifier stands in for it). What it proves:

1. SECTIONS matches the real UI - every id is really a settings.html
   section (desktop) and, where marked "both" or "phone", really an
   `item(key = ...)` in SettingsScreen.kt - never a hand-typed list that
   drifted from the pages it claims to open.
2. "Open <a section>" is pure navigation: it changes nothing, and an
   unknown noun ("open the door") falls straight through to the model
   rather than answering with an invented place.
3. "Turn on/off <a setting>" calls the EXACT function the matching UI
   toggle already calls - never a new mutation path - proved by import
   identity, not by re-implementing each function's own tests.
4. A setting on jarvis_owner_check.PC_ONLY_ACTIONS (today:
   loosen_what_asks_first, enable_reading_tool) genuinely REFUSES this new
   voice/chat path from a simulated phone request, and genuinely goes
   through - raising the SAME approval card, needing the SAME Windows
   Hello confirmation - from this PC. Nothing is changed by the refused
   attempt.
5. A setting already gated by an approval card (lights without asking,
   background learning, "also remember sensitive topics automatically")
   still raises that card through this new path - never applies silently -
   whichever device asks; turning the same setting OFF is still immediate,
   with no card, exactly as the existing route behaves.
6. Ambiguous or unrecognised phrasing: a named control asks/refuses here;
   a sentence that names no control in the closed table matches nothing and falls through
   to the model) rather than guessing at a setting or a value.
7. `jarvis_quick.answer_turn`'s own peer/local plumbing (schedule.patch)
   reaches this file unchanged - proved end to end, not only at run()'s own
   boundary - and `is_command()` recognises every new sentence, so
   jarvis_intake.owner_turns never learns one of these as a fact.
8. The settings.html jump list is still a map of that page, after the
   owner's 2026-10-06 tidy-up: all the editable cards first, then the
   page's one remaining heading ("What Jarvis does") and its cards, every
   link a real card on the page, none listed twice and none missing
   (t_jump_list_matches_the_page). The Everyday/Rare bands went on
   2026-10-27 - see that test's docstring.
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_quick.py", "jarvis_settings_registry.py", "jarvis_asks_first.py",
                "jarvis_owner_check.py", "jarvis_auto_learn.py", "jarvis_watch_notify.py",
                "jarvis_briefing.py", "jarvis_search.py", "jarvis_manner.py",
                "jarvis_schedule.py")
sys.path.append(str(HERE / "rebuilt"))
import jarvis_quick as Q  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402
import jarvis_settings_registry as _chat_card_R  # noqa: E402
import test_rows_manifest as ROWS  # noqa: E402
# 2026-12-15: a setting change asked for in chat shows a card first (the
# owner's decision, decisions.d/2026-12-15-setting-change-cards.md). This suite
# checks what happens once that card is approved, so the card answers yes
# here; test_chat_change_card.py proves the card itself.
_chat_card_R.CHAT_CARD_GATE = lambda action, detail, prompt: None
import jarvis_menus as M  # noqa: E402
import jarvis_asks_first as AF  # noqa: E402
import jarvis_auto_learn as AL  # noqa: E402
import jarvis_watch_notify as WN  # noqa: E402
import jarvis_briefing as BR  # noqa: E402
import jarvis_search as WS  # noqa: E402
import jarvis_manner as MN  # noqa: E402
import jarvis_owner_check as OC  # noqa: E402

# THE OWNER'S STATE IS LEFT ALONE (run_suites.py's own private_state()'s own
# rule, followed the same way here): every module this file drives writes a
# real settings file. jarvis_framework.config_path() - which
# jarvis_asks_first.py's tier lookups and writes go through - falls back to
# this repository's OWN backend/rebuilt/jarvis-framework.toml when no
# override is set ("beside the module" search), so a run of this file
# WITHOUT the env vars below really did edit a file this repository tracks
# once, while this test was being written; see this task's own report.
# JARVIS_FRAMEWORK_TOML (a copy of the real file, so every OTHER tier keeps
# its real value) and OPENJARVIS_CONFIG_DIR/JARVIS_CONFIG_DIR (the plain
# on/off settings' own JSON files) are pointed at a temporary directory,
# exactly as run_suites.py's private_state() does for every other suite.
import os  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402
TMP = Path(tempfile.mkdtemp(prefix="jarvis-settings-registry-"))
_TOML_COPY = TMP / "jarvis-framework.toml"
shutil.copyfile(REPO / "backend" / "rebuilt" / "jarvis-framework.toml", _TOML_COPY)
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_FRAMEWORK_TOML"] = str(_TOML_COPY)
# The receipts store needs its OWN variable: jarvis_receipts prefers the
# framework module's CONFIG_DIR over the two config-dir variables above, so a
# run at the owner's desk would otherwise write real change_setting rows into
# his real receipts.db (measured 2026-11-03).
os.environ["JARVIS_RECEIPTS_DB"] = str(TMP / "receipts.db")
for _mod in (AF, AL, WN, BR, WS, MN):
    _mod._config_dir = lambda _tmp=TMP: _tmp

# THE FACE'S CHOICES ARE THE OWNER'S PC DATA - `jarvis-visual-spec.json`, read
# from beside the server (`jarvis_settings_registry._face_choices`). A staged
# run of this suite (the way run_suites.py and CI run it) holds the shipped
# MODULES only, so that file is not beside them and the face's options would be
# {} - a fact about the staging, not about the grammar this file proves. Point
# the registry's file fallback at this repository's own measured spec (the same
# file test_appearance.py pins) so every check below runs on real face names;
# the EMPTY case - a PC with no spec at all - is proved in words by
# t_a_pc_with_no_face_spec_says_why, which stubs it back out itself.
def _repo_face_rows():
    import json
    spec = json.loads((REPO / "jarvis-desktop" / "src" / "jarvis-visual-spec.json")
                      .read_text(encoding="utf-8"))
    return [{"id": str(row["id"]), "name": str(row.get("name") or row["id"])}
            for row in spec.get("faces") or []
            if isinstance(row, dict) and row.get("id")]


_FACE_ROWS_FROM_THE_SPEC = _repo_face_rows()
R._face_rows = lambda: _FACE_ROWS_FROM_THE_SPEC


FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def go(text, *, peer=None, local="127.0.0.1", now=None):
    body = {"messages": [{"role": "user", "content": text, "provenance": "typed"}]}
    return Q.answer_turn(body, now=now or time.time(), peer=peer, local=local)


#: `settings.` ids `features/features.json` claims that are ROWS INSIDE a
#: section rather than sections of their own, with the reason. Everything else
#: it claims must name a real Section.
SUB_ROWS = {
    "second-card.chat-card": "a row inside the second-card card",
    "second-card.referee": "a row inside the second-card card",
    "second-card.study-helper": "a row inside the second-card card",
    "second-card.third-card": "a row inside the second-card card",
}


def t_every_feature_settings_claim_names_a_section():
    """"Open <a feature's setting>" must be able to name the place.

    `features/features.json` says where each feature can be changed (`covers`),
    and `jarvis_quick._run_settings_open` turns such an id into the words it
    says and the place it opens through `section_by_id` - falling back to the
    raw id when the section is missing. That fallback hid a real gap for
    months: `settings.floating-avatar` was claimed with no Section, so "open
    Floating Jarvis" answered "Opening floating-avatar in Settings." and named
    nothing either app could find (measured 2026-10-08: five claimed ids had no
    section - four are rows inside the second-card card, listed above with the
    reason, and the fifth was this one)."""
    import json
    try:
        rows = json.loads((REPO / "features" / "features.json").read_text(encoding="utf-8"))
    except Exception as exc:
        return check("features/features.json is readable", False,
                     f"{type(exc).__name__}: {exc}")
    claims: dict = {}
    for row in rows:
        for cover in (row.get("covers") or []):
            if isinstance(cover, str) and cover.startswith("settings."):
                claims.setdefault(cover.split(".", 1)[1], row.get("id"))
    missing = sorted(i for i in claims if R.section_by_id(i) is None and i not in SUB_ROWS)
    check("every settings.* id a feature claims names a Section (or a listed sub-row)",
          not missing,
          "; ".join(f"{i} (claimed by {claims[i]})" for i in missing)
          + " - add it to jarvis_settings_registry.SECTIONS, or to SUB_ROWS above "
            "with the section it sits in")
    stale = sorted(i for i in SUB_ROWS if R.section_by_id(i) is not None)
    check("...and no SUB_ROWS entry has quietly become a section of its own", not stale,
          f"{stale} - drop it from SUB_ROWS")


PC, PHONE = "127.0.0.1", "100.100.5.9"

# ======================================================== 1. SECTIONS matches the real UI


def t_sections_match_the_real_ui():
    settings_html = (REPO / "jarvis-desktop" / "src" / "settings.html").read_text(encoding="utf-8")
    # A top-level card is `<section class="card" id="...">`; "More options"
    # (the folded group start-jarvis, "Startup and logs" and crash-notes sit
    # inside) is the one `<details ... id="more-options">` instead.
    desktop_ids = set(re.findall(r'<(?:section class="card"|details[^>]*)[^>]*\bid="([^"]+)"',
                                 settings_html))
    kt = (REPO / "jarvis-client" / "app" / "src" / "main" / "java" / "com" / "jarvis" / "client"
          / "ui" / "screens" / "SettingsScreen.kt").read_text(encoding="utf-8")
    phone_keys = set(re.findall(r'item\(key\s*=\s*"([^"]+)"\)', kt))
    # A section drawn INSIDE another card has an element id of its own there,
    # not a card id: "chat-fullness" (2026-12-13) is a <div> in #idle-new.
    # settings.js's applyPlace scrolls to any element id and unfolds the card
    # round it, so the id is a real place all the same.
    DESKTOP_INSIDE = {"chat-fullness": "idle-new"}
    for inner, card in DESKTOP_INSIDE.items():
        card_at = settings_html.find(f'id="{card}"')
        inner_at = settings_html.find(f'id="{inner}"')
        nxt = settings_html.find('<section class="card"', card_at + 1)
        check(f"{inner!r} is an element inside the {card!r} card on settings.html",
              card_at >= 0 and card_at < inner_at and (nxt < 0 or inner_at < nxt))
    desktop_missing = [s.id for s in R.SECTIONS if s.app in ("both", "desktop")
                       and s.id not in desktop_ids and s.id not in DESKTOP_INSIDE]
    check("every 'both'/'desktop' section is a real settings.html <section id>",
          not desktop_missing, desktop_missing)
    phone_missing = [s.id for s in R.SECTIONS if s.app in ("both", "phone")
                     and s.id not in phone_keys and s.id not in desktop_ids]
    # Bug audit 2026-09-27, finding #2: Security, Voice and Appearance are
    # ordinary `item(key = ...)` rows on SettingsScreen.kt, same as every
    # other phone section - the regex above already matches them by their
    # literal keys ("security", "voice", "appearance"). Only "appearance-card"
    # needs listing here at all: that is this registry's own section id, kept
    # different from the phone's literal item key ("appearance") because the
    # desktop's settings.html uses "appearance-card" for its own <section id>.
    # "security" and "voice" are named below too, defensively, since they are
    # never missing to begin with; anything else missing is a real drift.
    # "animal-options" (2026-09-28): on the phone the section is inside
    # Appearance, so it maps to the Appearance row (SETTINGS_ITEM_INDEX).
    # "chat-fullness" (2026-12-13) is drawn inside the idle-new item.
    ALLOWED_NO_KEY = {"security", "appearance-card", "voice", "animal-options",
                      "chat-fullness"}
    phone_missing = [i for i in phone_missing if i not in ALLOWED_NO_KEY]
    check("every 'both'/'phone' section (bar the appearance-card id spelling) "
          "is a real SettingsScreen.kt item key", not phone_missing, phone_missing)
    check("no id is listed twice", len(R.SECTIONS) == len({s.id for s in R.SECTIONS}))
    check("no alias is claimed by two sections",
          len([n for s in R.SECTIONS for n in s.names])
          == len({n for s in R.SECTIONS for n in s.names}))
    _check_settings_item_index(kt)


def t_every_real_settings_card_is_listed():
    """The other direction (settings audit 2026-09-30): "devices" and
    "crash-notes" were real cards on the apps that "open ..." could not name.
    Every top-level desktop card, and every phone Settings row, must be in
    SECTIONS - or be one of the few named exceptions below."""
    settings_html = (REPO / "jarvis-desktop" / "src" / "settings.html").read_text(encoding="utf-8")
    # Cards only (nested <details> such as "link-tech" are parts of a card);
    # "More options" is the one top-level <details>.
    desktop_ids = set(re.findall(r'<section class="card"[^>]*\bid="([^"]+)"', settings_html))
    desktop_ids.add("more-options")
    kt = (REPO / "jarvis-client" / "app" / "src" / "main" / "java" / "com" / "jarvis" / "client"
          / "ui" / "screens" / "SettingsScreen.kt").read_text(encoding="utf-8")
    phone_keys = set(re.findall(r'item\(key\s*=\s*"([^"]+)"', kt))
    listed = {s.id for s in R.SECTIONS}
    # The phone's "appearance" row is the registry's "appearance-card"; "tail" is
    # a spacer; "floating-avatar" and "voice-switches"/"jump-list" are rows of
    # the same screen reached through Appearance / Voice / the top.
    # "jarvis-notify" (2026-10-09) is the same shape for the same reason: it is a
    # row that opens Android's OWN per-app notification screen and is
    # deliberately not a Jarvis setting at all (the owner's decision of
    # 2026-10-09, docs/SETTINGS-COVERAGE-AUDIT-2026-10-09.md's GAP 1). The
    # registry's "notifications" Section stays desktop-only, because the five
    # per-kind switches and quiet hours really are the PC's, and
    # _check_phone_declines_the_pc_only_cards below still holds the phone to
    # that.
    # "app-control" (2026-10-19) is the same shape once more: the phone's
    # accessibility service is a phone-only capability, so the desktop registry
    # has no menu for it and the row is always drawn.
    # "model-lane" (2026-10-31) joined them when the owner asked for the
    # automatic-restart sentence and switch to leave the top of Home and live
    # in Settings ("it should be in settings"): it is the same lane-auto route
    # Home used (no new setting, no new registry setter), so it is a phone-only
    # card with no desktop settings card and no registry Section - deliberately
    # named here rather than given a registry id it would not use.
    # "edit-hud" (2026-11-02) is the same shape once more: the phone's own
    # "Home screen" row opens the phone's own Edit HUD (EditHudScreen.kt), a
    # display preference saved on this phone only - no route, no approval card,
    # nothing sent to the PC - so the desktop registry has no card for it and
    # the row is always drawn.
    # "phone-backup" (2026-11-13, the copy-over wave) is NOT one of these: the
    # phone's settings backup is a real Jarvis Settings card, so it has its own
    # phone-only Section ("phone-backup") and is deliberately left out of this
    # allow-list - take that Section away and the check above fails rather than
    # quietly passing. Its desktop half really does not exist (no route, no
    # approval card, nothing sent to the PC), which the Section's app="phone"
    # says.
    # "live" (2026-12-14, the owner's "2b") is "model-lane"'s shape: Atlas
    # Live's own phone section is the PC's existing `live_*` limit rows drawn
    # apart from the Limits card - the same /api/limits route, no new setting
    # and no registry setter - so it has no Section of its own.
    # "reach-atlas" (2026-12-26, #2503) is a phone-only page of Android's own
    # ways in (assistant, tile, widget, share sheet): each button opens
    # Android's own question, nothing is saved on or sent to the PC, so it
    # has no Section of its own.
    phone_ok = {"appearance", "tail", "floating-avatar", "jump-list", "jarvis-notify",
                "app-control", "model-lane", "on-device-model", "edit-hud", "live",
                "reach-atlas", "car-reader"}
    check("every desktop settings card is a SECTION",
          not (desktop_ids - listed), sorted(desktop_ids - listed))
    check("every phone Settings row is a SECTION (bar the named spacers)",
          not (phone_keys - listed - phone_ok), sorted(phone_keys - listed - phone_ok))
    for sid in ("devices", "crash-notes"):
        check(f"'open {sid.replace('-', ' ')}' finds its section",
              R.find_section(sid.replace("-", " ")) is not None)
    check("'devices' is on both apps, 'crash-notes' is desktop only",
          R.section_by_id("devices").app == "both" and R.section_by_id("crash-notes").app == "desktop")
    _check_phone_declines_the_pc_only_cards()


def _check_phone_declines_the_pc_only_cards():
    """A section this file says the phone has must really be on the phone.

    Settings-coverage audit, 2026-10-09: `notifications` was declared
    `app="both"` for months while the phone appeared to have no notifications
    screen at all - its controls looked like Android's own, per channel.
    Nothing failed, because the phone half of the two checks above is satisfied
    by an id that is a desktop card (`s.id not in phone_keys and s.id not in
    desktop_ids`), so one id could be "both" for a reason that only ever held
    on the PC. `jarvis-client`'s own `ui/OpenPlace.kt` had the right answer all
    along ("notifications" is in its PC_ONLY set, so the phone answers "only in
    Atlas on your PC"); this reads that same file as text and holds the
    registry to it, the way OpenPlaceTest reads this file.

    2026-10-29 (the settings wrong-app audit's finding 7): the 2026-10-09
    reading was itself incomplete. The phone DOES change the PC's own seven
    kinds - SettingsScreen.kt's `PcNotifySection`, drawn inside the phone's
    "Notifications from Jarvis" row, every line saying "(on your PC)" - and the
    desktop's card says so out loud ("Your phone can change them too"). So the
    section is `app="both"` again, and "notifications" left OpenPlace.PC_ONLY
    for a real phone place (the `jarvis-notify` row). Both halves are pinned
    together below.
    """
    kt = (REPO / "jarvis-client" / "app" / "src" / "main" / "java" / "com" / "jarvis" / "client"
          / "ui" / "OpenPlace.kt").read_text(encoding="utf-8")
    block = re.search(r"val PC_ONLY: Set<String> = setOf\((.*?)\n    \)", kt, re.S)
    pc_only = set(re.findall(r'"([\w-]+)"', block.group(1))) if block else set()
    check("OpenPlace.kt's own PC_ONLY set was found and parsed", bool(pc_only), sorted(pc_only))
    lying = sorted(s.id for s in R.SECTIONS
                   if s.app in ("both", "phone") and s.id in pc_only)
    check("no section claims the phone has it while the phone says 'only on your PC'",
          not lying, f"{lying} - set app=\"desktop\" on each, or take it out of OpenPlace.PC_ONLY")
    check("'notifications' is on both apps, and the phone opens its own row for it",
          R.section_by_id("notifications").app == "both"
          and "notifications" not in pc_only
          and R.section_by_id("notifications") in R.sections_for("phone"))



def t_jump_list_matches_the_page():
    """The settings.html jump list, held to the page it is a map of.

    The owner, 2026-10-06: "organize the jump to settings in the settings
    menu? This is really disorganized" - about forty links in eleven flat
    rows. The fix groups them into short place rows,
    `docs/ease-audit-2026-09-27/customize.md`'s groups and `critic.md:199`'s
    "target order of the jump list", still in that order.

    THE EVERYDAY / RARE SPLIT WENT ON 2026-10-27. The owner: "get rid of the
    general clasification of everyday settings with things like everyday or
    rare in settings, search bar should search for matching terms." The page
    used to divide the same cards into three bands (Everyday, Rare, What
    Jarvis does) and this test held the list to all three. The two frequency
    bands are gone from the page AND from the list; the one heading left is a
    fact about those cards (they report, they change nothing), not a guess
    about how often you need them. The list still has two groups because the
    page still has that one heading - all the editable cards first, then the
    read-only ones - and every id, anchor and card is unchanged.

    WHY THIS TEST AND NOT A REGISTRY FIELD. Checked before the grouping was
    chosen: `jarvis_settings_registry.py`'s SECTIONS carries an id, its
    spoken names, `app` and `where` - and NO group and NO order - and
    `jarvis_menus.py`'s groups (graphics-cards, finance, study, chatbots,
    goals-projects, home) are feature groups for the hide-a-menu list, not
    places on this page (most settings cards, and all but three of the jump
    list's own links, are in no group at all). So there was no grouping to
    use, and adding one would have made the backend a second, quieter owner
    of where a card sits on one desktop page. What is checked instead is the
    two things that can really drift apart: the page's own group order, and
    the jump list's agreement with it.

    Proves, and does NOT prove:
      * every jump link points at a real `<section class="card" id=...>` (or
        the one `<details id="more-options">`) on this page;
      * no link is listed twice, and none is missing - all of them are still
        there, which is what "every existing link must keep working" means
        for a list that only ever adds an anchor;
      * each group's links ARE that group's cards, in the page's own order -
        a link that floated to another group, or a card inserted in the wrong
        place, fails here;
      * every link is in SECTIONS with app "both"/"desktop", so nothing on
        this list is a place "open <name>" cannot name.
    It does NOT prove that clicking a link scrolls anywhere: that needs the
    page in a browser, and Playwright is not installed here.
    """
    settings_html = (REPO / "jarvis-desktop" / "src" / "settings.html").read_text(encoding="utf-8")

    # The page's one heading, with the exact text it carries.
    headings = [(m.start(), m.group(1)) for m in
                re.finditer(r'<h2 class="settings-group-heading">([^<]+)</h2>', settings_html)]
    check("the page has one group heading, the read-only one",
          [h for _, h in headings] == ["What Atlas does"],
          [h for _, h in headings])

    # Every card the page has, in page order, split by the heading it sits
    # under (or under none, which is where every editable card now lives).
    card_ids = [m.group(1) for m in
                re.finditer(r'<section class="card"[^>]*\bid="([^"]+)"', settings_html)]
    card_ids.append("more-options")          # the one top-level <details>
    card_pos = {cid: settings_html.index(f'id="{cid}"') for cid in card_ids}
    band_of = {}
    for n, (at, name) in enumerate(headings):
        end = headings[n + 1][0] if n + 1 < len(headings) else len(settings_html)
        for cid, pos in card_pos.items():
            # "start-jarvis" and "crash-notes" are cards INSIDE the folded "More
            # options" (<details id="more-options">), whose own row is the jump
            # link - they are reached through it, so they are not rows here.
            # (The same two are the named exceptions in
            # t_every_real_settings_card_is_listed.)
            if at < pos < end and cid not in ("start-jarvis", "crash-notes"):
                band_of[cid] = name

    nav_at = settings_html.index('class="settings-jump"')
    nav_end = settings_html.index("</nav>", nav_at)
    nav = settings_html[nav_at:nav_end]

    # Read the list back the way a person does: each
    # `<div class="settings-jump-group">` is one group, a group may carry ONE
    # label, and the links belong to the group that holds them.
    groups = []
    for block in re.findall(
            r'<div class="settings-jump-group">(.*?)\n        </div>', nav, re.S):
        label = re.search(r'<span class="settings-jump-label">([^<]+)</span>', block)
        groups.append({
            "label": label.group(1) if label else None,
            "links": re.findall(r'<a href="#([\w-]+)">', block),
        })
    check("the jump list has two groups: the settings, then the read-only group",
          [g["label"] for g in groups] == [None, "What Atlas does"],
          [g["label"] for g in groups])

    editable = [cid for cid in card_ids
                if cid not in band_of and cid not in ("start-jarvis", "crash-notes")]
    read_only = [cid for cid in card_ids if band_of.get(cid) == "What Atlas does"]
    for want, got, label in ((editable, groups[0]["links"] if groups else [], "settings"),
                             (read_only, groups[1]["links"] if len(groups) > 1 else [],
                              "What Atlas does")):
        check(f"the {label} group lists every card that belongs to it, "
              f"in the page's own order",
              got == want,
              f"listed {got}, page has {want}")

    every = [cid for g in groups for cid in g["links"]]
    check("no jump link is listed twice", len(every) == len(set(every)),
          sorted({c for c in every if every.count(c) > 1}))
    # Every href really is on this page - an anchor to nothing scrolls nowhere.
    check("every jump link points at a real card on this page",
          all(cid in card_pos for cid in every),
          sorted(c for c in every if c not in card_pos))

    # ...and every one of them is a place "open <name>" can name.
    unopenable = [c for c in every
                  if R.section_by_id(c) is None
                  or R.section_by_id(c).app not in ("both", "desktop")]
    check("every jump link is a SECTION this app has", not unopenable, unopenable)

    # The grouping is short rows inside a group, never a third level: a
    # group's own direct children are its `.settings-jump-place` rows and
    # its own label, nothing else.
    for g in re.findall(r'<div class="settings-jump-group">(.*?)\n        </div>', nav, re.S):
        check("a group holds only jump rows and its own label",
              not re.search(r'<a\s', re.sub(r'<div class="settings-jump-place">.*?</div>', "", g, flags=re.S)),
              g[:80])
    check("no jump row is empty",
          all(re.search(r'<a href="#', p) for p in
              re.findall(r'<div class="settings-jump-place">(.*?)</div>', nav, re.S)))


#: A row's `item(key = ...)`: either a quoted string or a `SettingsJump`
#: constant. The search box (2026-10-09) names `SettingsJump.SEARCH_KEY`, and
#: the jump list's own row names `SettingsJump.LIST_KEY`, so the screen and
#: the tests that read it cannot disagree about those two keys by spelling
#: them twice. `SettingsJumpTest` reads the same two shapes
#: (jarvis-client/app/src/test/java/com/jarvis/client/SettingsJumpTest.kt,
#: its own ROW_KEY) - this reader mirrors it, because a reader that only
#: understood quoted keys silently SKIPPED both rows and then reported the
#: whole map as shifted by two.
_ROW_KEY = re.compile(r'item\(key\s*=\s*(?:"([\w.-]+)"|SettingsJump\.(\w+))')

#: A declared position is a plain number OR a `SettingsJump` constant
#: (`"search" to SettingsJump.SEARCH_KEY_INDEX`), so `SEARCH_KEY_INDEX` is
#: held to the row it names rather than trusted.
_JUMP_CONST = re.compile(r'const val (\w+) = "([\w.-]+)"')
_JUMP_INT = re.compile(r'const val (\w+) = (\d+)')


def _settings_jump_source() -> str:
    return (REPO / "jarvis-client" / "app" / "src" / "main" / "java" / "com" / "jarvis"
            / "client" / "ui" / "SettingsJump.kt").read_text(encoding="utf-8")


def _check_settings_item_index(kt: str):
    """`SettingsScreen.kt`'s own `SETTINGS_ITEM_INDEX` claims a `LazyColumn`
    position for each key it lists - checked here against the REAL, current
    order of `item(key = ...)` calls in the same file, never trusted as
    still accurate.

    Bug audit 2026-09-27: this map went stale the moment a concurrent piece
    of work inserted "floating-avatar" at position 3 - every index below it
    was one item too early, and nothing caught it because the map was never
    checked against the file's real order, only checked (by the test above)
    for which keys it lists at all. A silent, plausible-looking wrong
    number is exactly what a presence-only check misses.

    Settings search, 2026-10-09: the search box became the FIRST row and the
    jump list's own row started naming `SettingsJump.LIST_KEY`. Both are real
    `item(key = ...)` rows, but neither spells its key as a quoted string, so
    the old quoted-only reader counted NEITHER: every declared position then
    looked two too high. The map itself was right (search 0, jump-list 1,
    voice 2, ... limits 22) - the reader was the stale half. A row key and a
    declared position may now both be a `SettingsJump` constant, resolved
    from `SettingsJump.kt` itself, so the map is still held to every row it
    names - the two rows the old reader skipped are now counted rather than
    ignored. This is what SettingsJumpTest's own ROW_KEY already does."""
    jump_src = _settings_jump_source()
    keys = dict(_JUMP_CONST.findall(jump_src))
    numbers = dict(_JUMP_INT.findall(jump_src))
    real_order = [quoted or keys.get(const) for quoted, const in _ROW_KEY.findall(kt)]
    unresolved = sorted({c for q, c in _ROW_KEY.findall(kt) if not q and c not in keys})
    check("every SettingsJump constant a row key names is a real const val",
          not unresolved, f"{unresolved} - SettingsJump.kt has no such constant")
    real_index = {key: i for i, key in enumerate(real_order)}
    map_block = re.search(r"SETTINGS_ITEM_INDEX[^{(]*\(\s*(.*?)\n\)", kt, re.S)
    declared, unresolved_numbers = {}, []
    if map_block:
        for key, value in re.findall(r'"([\w-]+)"\s+to\s+([\w.]+)', map_block.group(1)):
            if value.isdigit():
                declared[key] = value
            else:
                name = value.split(".")[-1]
                if name in numbers:
                    declared[key] = numbers[name]
                else:
                    unresolved_numbers.append(key)
    check("SETTINGS_ITEM_INDEX's own map block was found and parsed", bool(declared))
    check("every declared position is a number or a real SettingsJump constant",
          not unresolved_numbers,
          f"{unresolved_numbers} - SettingsJump.kt has no such const val, so that "
            "row's position would go unchecked")
    # "appearance-card" is the desktop's own id, deliberately aliased to the
    # phone's own item key "appearance" (docs/JARVIS-API.md section 58.1's
    # own note on this one intentional name mismatch) - checked against
    # "appearance" instead of expecting the wire id to appear verbatim.
    ALIAS = {"appearance-card": "appearance", "animal-options": "appearance",
             "chat-fullness": "idle-new", "welcome-setup": "setup-questionnaire"}
    wrong = []
    for key, declared_i in declared.items():
        real_i = real_index.get(ALIAS.get(key, key))
        if real_i is None or str(real_i) != declared_i:
            wrong.append(f"{key}: map says {declared_i}, real position is {real_i}")
    check("SETTINGS_ITEM_INDEX's positions match the real item(key=...) order",
          not wrong, wrong)


# ======================================================== 2. "open" is pure navigation


def t_open_is_pure_navigation():
    for phrase, want in (("open web search", "web-search"),
                        ("show me the security settings", "security"),
                        ("go to accounts", "account-secrets"),
                        ("take me to what asks first", "asks-first"),
                        ("show me how jarvis talks", "manner")):
        i = Q.match(phrase)
        check(f"{phrase!r} opens {want!r}", i is not None and i.name == "settings_open"
              and i.f.get("id") == want, i)
    # "open the faq" opened the Settings card "Help and FAQ" until 2026-10-08.
    # The card is gone (its questions moved to the Brain's "Tutorials and the
    # FAQ"), so the phrase must no longer name a settings section - there is no
    # #faq element left for the window to scroll to, and a section that names a
    # card that no longer exists is the drift this test is for. What DID stay is
    # the help itself: the Brain's own menu answers to "faq", "the faq" and
    # "frequently asked questions" (backend/jarvis_menus.py), which is where the
    # owner is sent instead - checked right here rather than left implied.
    i = Q.match("open the faq")
    check("'open the faq' no longer names a Settings section (the card is gone)",
          i is None or i.f.get("id") != "faq", i)
    check("the Brain's Help place still answers to the names 'open the faq' used",
          {"faq", "the faq", "frequently asked questions"}
          <= set(M.menu("brain.tab.tutorials").names),
          M.menu("brain.tab.tutorials").names)
    for phrase in ("open the door", "open the pod bay doors", "show me the money",
                   "go to sleep"):
        i = Q.match(phrase)
        # What this suite is about: none of them names a SECTION, so none of
        # them is a settings jump. Since 2026-10-10 the two "open ..." ones are
        # claimed by the other feature that owns those words (jarvis_open.py:
        # "open the pod bay doors" is a program name this PC will not find, and
        # it is reported plainly rather than guessed at), so what is checked is
        # that the answer is NOT a settings jump - never that the phrase is
        # nobody's.
        check(f"{phrase!r} names no section, so it is not a settings jump",
              (i is None) or not i.f.get("id"), i)
    for phrase in ("open the door", "open the pod bay doors"):
        got = Q.match(phrase)
        check(f"{phrase!r} is the app opener's, not this module's",
              got is not None and got.name == "open_app", got)
    for phrase in ("show me the money", "go to sleep"):
        check(f"{phrase!r} is still nobody's", Q.match(phrase) is None, Q.match(phrase))
    r = go("open web search", peer=PHONE)
    check("the reply names the place and carries open_settings, nothing else runs",
          r is not None and r.open_settings == "web-search" and "web search" in r.reply.lower())
    rf = Q.route_fields(r)
    check("X-Jarvis-Route carries open_settings", rf.get("open_settings") == "web-search")
    r2 = go("set a timer for 5 minutes", peer=PHONE)
    rf2 = Q.route_fields(r2)
    check("an ordinary quick answer carries no open_settings key at all",
          "open_settings" not in rf2, rf2)


def t_reach_wins_over_open_reach_settings():
    # Bug audit 2026-09-27, finding #8: the "reach" section's own aliases
    # ("what jarvis can reach/access") are word-for-word what the older,
    # already-established _REACH grammar already matches for a different
    # purpose - reading the list aloud (jarvis_reach.py), not opening
    # Settings. _settings_open used to run first in _match's dispatch
    # chain, so those exact sentences opened Settings instead and the
    # older phrase became silently unreachable.
    for phrase in ("show me what jarvis can reach", "show me what jarvis can access",
                  "what can jarvis reach", "tell me what jarvis can access"):
        i = Q.match(phrase)
        check(f"{phrase!r} still reads the reach list aloud, not Settings",
              i is not None and i.name == "reach_list", (phrase, i))
    # Said plainly rather than silently accepted: the "reach" section's
    # own two declared aliases are BOTH exactly what _REACH now wins
    # against, so this fix trades "the wrong intent every time" for "no
    # voice alias opens this one section at all" - still strictly better
    # (reach_list is the more useful, more specific answer), but a real
    # gap, not a false "everything still works". A future alias for this
    # section that does not repeat _REACH's own wording would close it.
    for phrase in ("show me what jarvis can reach", "show me what jarvis can access"):
        i = Q.match(phrase)
        check(f"{phrase!r} no longer opens Settings (traded away on purpose)",
              i is None or i.name != "settings_open", i)


# ======================================================== 3. "adjust" calls the real function


def t_adjust_calls_the_real_function():
    check("web_search_provider's registry entry IS jarvis_search.use",
          R.set_web_search_provider.__module__ == "jarvis_settings_registry")
    import jarvis_search as WS
    check("... and calling it really calls WS.use (import identity, not a copy)",
          R.set_web_search_provider("duckduckgo", peer=None, local=None).said
          == WS.use("duckduckgo"))
    import jarvis_manner as MN
    before = MN.current()
    try:
        out = R.set_manner("plain")
        check("manner's registry entry really flips jarvis_manner's own setting",
              out.ok and MN.current() == "plain")
    finally:
        MN.handle_set({"manner": before})


BOOL_CASES = (
    ("background_learning", "turn off background learning", "turn on background learning"),
    ("smartwatch_notifications", "turn off smartwatch notifications",
     "turn on smartwatch notifications"),
)


def t_bool_settings_round_trip():
    for key, off_phrase, on_phrase in BOOL_CASES:
        setting = next(b for b in R.BOOL_SETTINGS if b.key == key)
        i_off = Q.match(off_phrase)
        check(f"{off_phrase!r} matches {key} off", i_off is not None
              and i_off.name == "settings_bool" and i_off.f == {"key": key, "on": False})
        i_on = Q.match(on_phrase)
        check(f"{on_phrase!r} matches {key} on", i_on is not None
              and i_on.name == "settings_bool" and i_on.f == {"key": key, "on": True})
        check(f"{key} is spelled the same as jarvis_quick's Intent name",
              setting.key == i_off.f["key"] == i_on.f["key"])


def t_ambiguous_phrasing_is_left_alone():
    # A near-miss of a real bool setting's wording, and a made-up setting -
    # neither may be guessed at.
    for phrase in ("turn on the learning thing", "turn off my calendar",
                  "enable the special mode", "turn on jarvis"):
        i = Q.match(phrase)
        check(f"{phrase!r} is not guessed at", i is None or i.name != "settings_bool", i)


# ======================================================== 4. PC_ONLY_ACTIONS genuinely refuses


def t_loosen_asks_first_from_a_phone_is_one_card():
    check("loosen_what_asks_first is really on PC_ONLY_ACTIONS (not invented for this test)",
          "loosen_what_asks_first" in OC.PC_ONLY_ACTIONS)
    AF._reset_for_tests()
    OC.set_verifier(lambda m, t: OC.CONFIRMED)
    OC._ARMED = True
    try:
        # calendar_read ships "auto" - already loosened - so there is
        # nothing to loosen until it is made stricter first.
        r = go("ask me before my calendar", peer=PHONE)
        check("stricter works from anywhere, immediately, no card",
              r is not None and (r.reply == "Done - it asks you first from now on."
                                 or "already asks" in r.reply))
        check("... and the tier really is 'ask' now", AF._tier("calendar_read") == "ask")
        r = go("stop asking before my calendar", peer=PHONE)
        # The owner's ruling of 2026-12-13: a phone may ask to loosen too, but
        # only through ONE card that the phone's own fingerprint or PIN (or
        # Windows Hello on the PC) approves. Nothing changes before that yes.
        check("looser, from a phone-shaped peer: ONE card, approved by the phone's "
              "fingerprint or PIN or by Windows Hello",
              r is not None and "Waiting for your approval" in r.reply
              and "fingerprint or PIN" in r.reply and "Windows Hello" in r.reply,
              r and r.reply)
        check("... and the tier is still 'ask' - nothing changes before the yes",
              AF._tier("calendar_read") == "ask")
        AF._reset_for_tests()
        r = go("stop asking before my calendar", peer=PC)
        check("looser, from this PC: the SAME card jarvis_asks_first.request_tier raises",
              r is not None and "approval" in r.reply.lower() and "Windows Hello" in r.reply)
        check("... nothing applies until the card is approved", AF._tier("calendar_read") == "ask")
    finally:
        AF._reset_for_tests()
        AF.set_tier("calendar_read", "auto")   # leave the sandboxed toml as it shipped
        OC.set_verifier(None)
        OC._ARMED = False


def t_enable_reading_tool_is_risky_not_pc_only():
    """The owner's ruling of 2026-11-10: the phone may approve tool switches.

    The action left PC_ONLY_ACTIONS and became a RISKY card instead (the gate's
    own `_RISK` row), so a person still confirms it - Windows Hello on the PC,
    this phone's signature on the phone. Since the owner's ruling of 2026-12-13
    a phone may RAISE that card too, and OFF is still instant from anywhere. This fails on the old code at the first check."""
    check("enable_reading_tool is NOT on PC_ONLY_ACTIONS any more",
          "enable_reading_tool" not in OC.PC_ONLY_ACTIONS, sorted(OC.PC_ONLY_ACTIONS))
    import test_approval_contract as AC
    rev, reach, _why = AC._risk_table()["enable_reading_tool"]
    check("... it is a RISKY gate row instead (reversible 'no'), so a person is still "
          "in the loop", rev == "no", (rev, reach))
    AF._reset_for_tests()
    OC.set_verifier(lambda m, t: OC.CONFIRMED)
    OC._ARMED = True
    try:
        before = set(AF.tools_enabled_set())
        r = go("let the ai model read my calendar", peer=PHONE)
        check("ON, from a phone-shaped peer: ONE card, approved on the phone or the PC "
              "(the owner's ruling of 2026-12-13)",
              r is not None and "Waiting for your approval" in r.reply
              and "fingerprint or PIN" in r.reply, r and r.reply)
        check("... and [tools].enabled is unchanged", AF.tools_enabled_set() == before)
        AF._reset_for_tests()
        r = go("let the ai model read my calendar", peer=PC)
        check("ON, from this PC: the SAME card jarvis_asks_first.request_tool_enable raises",
              r is not None and ("approval" in r.reply.lower() or "already offered" in r.reply))
        AF._reset_for_tests()
        r = go("don't let the ai model read my calendar", peer=PHONE)
        check("OFF works from anywhere, immediately, no card",
              r is not None and "not offered" in r.reply)
    finally:
        AF._reset_for_tests()
        OC.set_verifier(None)
        OC._ARMED = False


# ================================================== 5. card-gated, not device-restricted


def t_lights_still_raises_its_card():
    check("lights_without_card is NOT on PC_ONLY_ACTIONS - it is gated by a card only, "
          "from either device", "loosen_what_asks_first" != AF.LIGHTS_ACTION
          and AF.LIGHTS_ACTION not in OC.PC_ONLY_ACTIONS)
    AF._reset_for_tests()
    before = AF.lights_setting()["on"]
    r = go("turn on lights without asking", peer=PHONE)
    check("ON, from the phone: a card is raised, nothing applied yet",
          r is not None and "approval" in r.reply.lower()
          and AF.lights_setting()["on"] == before)
    AF._reset_for_tests()
    r = go("turn off lights without asking", peer=PHONE)
    check("OFF is immediate, from the phone, no card",
          r is not None and AF.lights_setting()["on"] is False)


def t_background_learning_still_raises_its_card():
    AL._reset_for_tests()
    go("turn off background learning", peer=PC)
    check("OFF is immediate", AL.settings()["auto"] is False)
    r = go("turn on background learning", peer=PHONE)
    check("ON, from the phone: a card (or an unreadable-tier refusal in this bare test "
          "environment), never a silent flip", AL.settings()["auto"] is False, r.reply if r else None)


# ================================================== 6. is_command(), so the learner skips it


def t_is_command_recognises_every_new_sentence():
    for phrase in ("open web search", "turn on background learning",
                  "stop asking before my calendar", "let the ai model read my calendar"):
        check(f"is_command({phrase!r})", Q.is_command(phrase))


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("t_") and callable(v)]
    for t in tests:
        print(f"--- {t.__name__} ---")
        t()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("\nFAILED:")
        for f in FAILED:
            print(f"  {f}")
    return 1 if FAILED else 0



def t_the_backend_behind_check():
    """Does the app know about something the backend on this PC cannot do?

    The capability seam (task-55): the app is built from one commit and the
    backend on the PC runs another, and the measured symptom is a backend that
    offers 13 settings where the app's build knows 51. This detects a CAPABILITY
    mismatch - nothing more, which is what its own words say."""
    import jarvis_settings_registry as R

    full = R.capability_report()
    check("the report names what this backend can change",
          bool(full["keys"]) and full["count"] >= 1, full)
    check("the count is the one the owner is told when he asks what he can change",
          full["count"] == R.changeable_settings()["count"], full)
    same = R.behind(full["keys"], full)
    check("a backend that can do everything the app knows is NOT behind",
          same["behind"] is False, same)
    check("...and then there is nothing to say to the owner", same["line"] == "", same)

    old = [k for k in full["keys"] if k.startswith("switch:")]
    verdict = R.behind(full["keys"], old)
    check("a backend that only offers the on/off switches IS behind",
          verdict["behind"] is True, verdict)
    check("...and it names everything that is missing",
          len(verdict["missing"]) == len(full["keys"]) - len(old), verdict)
    check("...and the line says TELL, never update, and names the script to run",
          "behind this app" in verdict["line"]
          and "does not update the backend" in verdict["line"]
          and "apply-patches.ps1" in verdict["line"], verdict["line"])
    check("...and it never claims anything is automatic",
          "automatic" not in verdict["line"].lower(), verdict["line"])

    one = R.behind(full["keys"] + ["switch:a_setting_this_backend_does_not_have"], full)
    check("one capability the backend does not have is enough to be behind",
          one["behind"] is True
          and one["missing"] == ["switch:a_setting_this_backend_does_not_have"], one)
    more = R.behind(full["keys"][:-1], full)
    check("a backend that can do MORE than the app knows is not behind",
          more["behind"] is False and bool(more["extra"]), more)
    check("a report dict can be passed where a key list is expected",
          R.behind({"keys": full["keys"]}, full)["behind"] is False, full)



# ================================== 7. the universal-control pass (2026-10-22)
#
# The owner's requirement: every function or feature can be turned on, off or
# adjusted by typing at Jarvis on either app. These tests prove the COMMAND
# side is real: every switch's phrase resolves and dispatches to its own
# registered setter (a spy), every named-choice option resolves and dispatches
# to its own setter, an unknown value is answered with the real options rather
# than guessed at, the deliberate open-only switches never become speakable,
# and nothing branches on which app asked.

def t_every_bool_setting_resolves_on_and_off_and_reaches_its_own_setter():
    import dataclasses
    import jarvis_quick as Q
    import jarvis_settings_registry as R
    names = [n for b in R.BOOL_SETTINGS for n in b.names]
    check("no two switches claim the same spoken name", len(names) == len(set(names)),
          sorted({n for n in names if names.count(n) > 1}))
    for b in R.BOOL_SETTINGS:
        label = b.names[0]
        for want_on, phrase in ((True, f"turn on {label}"), (False, f"turn off {label}")):
            got = Q.match(phrase)
            check(f"{phrase!r} resolves to the {b.key} switch",
                  got is not None and got.name == "settings_bool"
                  and got.f.get("key") == b.key and got.f.get("on") is want_on,
                  got)
            if got is None or got.name != "settings_bool":
                continue
            calls = []

            def spy(on, *, peer=None, local=None):
                calls.append((bool(on), peer, local))
                return R.Outcome(True, "spy")

            swapped = dataclasses.replace(b, set=spy)
            saved = R.BOOL_SETTINGS
            R.BOOL_SETTINGS = tuple(swapped if x.key == b.key else x for x in saved)
            try:
                out = Q._run_settings_bool({"key": b.key, "on": want_on}, "peer-a", True)
            finally:
                R.BOOL_SETTINGS = saved
            # 2026-11-07 no-op rule (F13): a turn asking for the value a switch
            # already has says "already ... Nothing was changed." and calls no
            # setter. That is the correct outcome, so the loop accepts it and
            # holds the sentence instead of demanding the spy call.
            if not calls and out is not None and "already" in str(out.reply).lower():
                check(f"...and an unchanged {b.key} says 'already', calling no setter",
                      "nothing was changed" in str(out.reply).lower(), out.reply)
                continue
            check(f"...and dispatch calls {b.key}'s own setter with the value",
                  calls == [(want_on, "peer-a", True)], calls)
            check(f"...and reports the setter's own sentence ({b.key})",
                  out is not None and out.reply == "spy", out)


def t_a_pc_with_no_face_spec_says_why():
    """A PC with no visual spec has no faces to choose - and must SAY SO.

    MEASURED 2026-10-27, through the staged runner: with no spec beside the
    backend the generic control refusal read "That is not one of the values for
    face's face. Say one of: ." - an empty list of choices, which is worse than
    no answer. The face is the one choice setting whose list is a file
    (`_face_choices`), so it is the one that can have no choices at all on a
    real PC; the fix words that case instead of printing an empty list.
    """
    import jarvis_quick as Q
    import jarvis_settings_registry as R
    saved = R._face_rows
    R._face_rows = lambda: []
    try:
        check("a PC with no visual spec has no face choices at all",
              R._face_choices() == {}, R._face_choices())
        got = Q.match("set the face to red panda")
        check("...so that sentence is a refusal, not a guess",
              got is not None and got.name == "control_bad", got)
        refused = (Q._run_control_bad(dict(got.f))
                   if got is not None and got.name == "control_bad" else None)
        replied = refused.reply if refused is not None else ""
        check("...and the refusal names the file that would supply the faces",
              "jarvis-visual-spec.json" in replied, replied)
        check("...and never prints an empty 'Say one of:' list",
              "say one of: ." not in replied.lower(), replied)
        check("...and says nothing was changed",
              "nothing was changed" in replied.lower(), replied)
        said = R.choice_bad_words(R._choice("face"))
        check("the settings-choice refusal path says the same thing",
              "jarvis-visual-spec.json" in said, said)
    finally:
        R._face_rows = saved


def t_every_choice_setting_resolves_its_options_and_reaches_its_own_setter():
    import dataclasses
    import jarvis_quick as Q
    import jarvis_settings_registry as R
    for c in R.CHOICE_SETTINGS:
        options = c.options()
        check(f"{c.key} has at least two named choices", len(options) >= 2, options)
        check(f"{c.key}'s setter is this registry's own (no copied path)",
              getattr(c.set, "__module__", "") == "jarvis_settings_registry", c.set)
        # THESE CHECKS HAD NEVER RUN until 2026-10-26: they sat after the file's
        # `if __name__ == "__main__"` block, so a script run - the way
        # run_suites.py runs a suite - never defined them. Moving that block to
        # the end of the file is what surfaced the three stale expectations
        # below; each is repaired to the grammar as it really is, never weakened.
        for value_word, value in list(options.items())[:3]:
            phrase = f"set {c.names[0]} to {value_word}"
            got = Q.match(phrase)
            # THREE real grammars can own this sentence since 2026-10-22, and
            # every one of them changes the SAME setting: `settings_choice` (the
            # named-choice table), `control_set` (the generic control/field
            # grammar, which names the voice, the captcha hand-off and the focus
            # preset) and `personality_set` (the older personality grammar,
            # which owns "set the personality to X"). Accept whichever wins, and
            # insist it carries THIS setting and THIS value - never another one.
            if got is not None and got.name == "personality_set":
                check(f"{phrase!r} resolves to personality={value!r}",
                      c.key == "personality" and got.f.get("personality") == value, got)
                continue
            check(f"{phrase!r} resolves to {c.key}",
                  got is not None and got.name in ("settings_choice", "control_set")
                  and got.f.get("key") == c.key and got.f.get("value") == value, got)
            if got is None or got.name not in ("settings_choice", "control_set"):
                continue
            calls = []

            def spy(chosen, *, peer=None, local=None):
                calls.append((chosen, peer, local))
                return R.Outcome(True, "spy")

            swapped = dataclasses.replace(c, set=spy)
            saved = R.CHOICE_SETTINGS
            R.CHOICE_SETTINGS = tuple(swapped if x.key == c.key else x for x in saved)
            try:
                if got.name == "control_set":
                    out = Q._run_control_set({"key": c.key, "value": got.f["value"]},
                                             "peer-b", False)
                else:
                    out = Q._run_settings_choice({"key": c.key, "value": got.f["value"]},
                                                 "peer-b", False)
            finally:
                R.CHOICE_SETTINGS = saved
            check(f"...and dispatch calls {c.key}'s own setter with the value",
                  calls and calls[0][0] == value and calls[0][1:] == ("peer-b", False),
                  calls)
            check(f"...and reports the setter's own sentence ({c.key})",
                  out is not None and out.reply == "spy", out)
        bad = Q.match(f"set {c.names[0]} to zzzz-not-a-real-choice")
        check(f"{c.key}: an unknown value is a refusal, not a guess",
              bad is not None and bad.name in ("settings_choice_bad", "control_bad"), bad)
        refused = None
        if bad is not None and bad.name == "settings_choice_bad":
            refused = Q._run_settings_choice_bad(bad.f)
        elif bad is not None and bad.name == "control_bad":
            refused = Q._run_control_bad(bad.f)
        if bad is not None and bad.name == "control_bad" and not bad.f.get("field"):
            # A control with MORE THAN ONE field (the captcha hand-off) cannot
            # answer with values: the value may belong to either field, so the
            # honest answer names the fields. The values belong to a field, and
            # `control_bad` answers with them once one is named.
            fields = [row.field for row in R.fields_for_control(bad.f.get("control"))]
            check(f"{c.key}: an unrecognised value names the fields to choose from",
                  refused is not None and all(f in refused.reply for f in fields),
                  (fields, refused.reply if refused else None))
            ask = Q.match(f"what are the choices for {c.names[0]}")
            check(f"{c.key}: 'what are the choices' answers without changing anything",
                  ask is not None and ask.name == "settings_choice_help", ask)
            continue
        first = sorted(options)[0]
        check(f"{c.key}: the refusal names the real options",
              refused is not None and first in refused.reply.lower()
              and "not one of the" in refused.reply.lower(),
              refused.reply if refused else None)
        ask = Q.match(f"what are the choices for {c.names[0]}")
        check(f"{c.key}: 'what are the choices' answers without changing anything",
              ask is not None and ask.name == "settings_choice_help", ask)


def t_the_natural_voice_sentences_reach_the_one_builtin_voice_setter():
    """The owner's own wording (2026-10-28): "change your voice to Ashby".

    THE GAP THIS CLOSES. That sentence matched nothing, so it went to the
    model - which has no voice control - while "set the built-in voice to X"
    already changed the same setting with no card. The fix is ALIASES, not a
    route: "your voice" and "his voice" are the missing names of the one
    `voice_speaker` choice, plus one closed-world sentence shape ("use the
    Clara voice") that only fires on a name the pack really offers. Every
    path here ends at `jarvis_settings_registry.set_voice_speaker`, which is
    the same cardless, PC-wide setter the Settings picker calls.

    The blend ids are supplied from `jarvis_kokoro.MIX` rather than typed, so
    "the real speaker id" means the id the voice pack itself uses.
    """
    import dataclasses
    import jarvis_kokoro as K
    import jarvis_quick as Q
    import jarvis_settings_registry as R
    import jarvis_voices as JV

    ashby = next(k for k, row in K.MIX.items() if row.get("name") == "Ashby")
    clara = next(k for k, row in K.MIX.items() if row.get("name") == "Clara")
    check("Ashby and Clara are real blend ids, not names guessed at",
          ashby in K.MIX_SLOTS and clara in K.MIX_SLOTS, (ashby, clara))

    for words in ("your voice", "his voice", "jarvis's voice"):
        found = R.find_choice_setting(words)
        check(f"{words!r} names the built-in voice setting",
              found is not None and found.key == "voice_speaker", found)
        check(f"...and the model's own wording finds the same setting",
              R.find_choice_setting_words(f"the {words}") is found, words)

    # A v1.0 pack's own rows (the shorter pack this PC may have does not offer
    # the blends at all). The registry reads the pack at match time, so this
    # exercises the real `_voice_speaker_choices` map, including the short
    # name the owner says.
    real_view = JV.speaker_view

    def v1_view():
        view = dict(real_view() or {})
        view["choices"] = [{"id": "af_bella",
                            "label": "American (female) - Bella"},
                           {"id": ashby, "label": K.MIX[ashby]["label"]},
                           {"id": clara, "label": K.MIX[clara]["label"]}]
        return view

    JV.speaker_view = v1_view
    try:
        check("the blend answers to the short name the owner says",
              R.choice_from_words(R._choice("voice_speaker"), "Ashby") == ashby,
              R._voice_speaker_choices())
        for sentence, value in (
                ("change your voice to Ashby", ashby),
                ("set your voice to Ashby", ashby),
                ("change his voice to Ashby", ashby),
                ("change jarvis's voice to Ashby", ashby),
                ("use the Clara voice", clara),
                ("switch to the Ashby voice", ashby)):
            got = Q.match(sentence)
            # Two grammars can own the sentence ("jarvis's voice" is also a
            # control name), and every one of them settles on this setting's
            # own setter - accept whichever wins, never another setting.
            check(f"{sentence!r} changes the built-in voice to {value}",
                  got is not None
                  and got.name in ("settings_choice", "control_set")
                  and got.f.get("key") == "voice_speaker"
                  and got.f.get("value") == value, got)

        # ...and the sentence really dispatches to that setting's own setter,
        # with the pack's real id - never a made-up value.
        calls = []

        def spy(chosen, *, peer=None, local=None):
            calls.append((chosen, peer, local))
            return R.Outcome(True, "spy said it changed")

        saved = R.CHOICE_SETTINGS
        R.CHOICE_SETTINGS = tuple(
            dataclasses.replace(c, set=spy) if c.key == "voice_speaker" else c
            for c in saved)
        try:
            got = Q.match("change your voice to Ashby")
            out = (Q._run_settings_choice({"key": "voice_speaker",
                                           "value": got.f["value"]}, "phone", False)
                   if got is not None else None)
        finally:
            R.CHOICE_SETTINGS = saved
        check("the sentence calls the setting's own setter with the real id",
              calls == [(ashby, "phone", False)]
              and out is not None and out.reply == "spy said it changed", calls)

        # An unknown name changes nothing and says the names this PC has.
        got = Q.match("change your voice to Nobody")
        check("an unknown voice is a refusal, not a guess",
              got is not None and got.name == "settings_choice_bad", got)
        said = Q._run_settings_choice_bad(got.f).reply if got is not None else ""
        check("...and the answer names the real voices to say instead",
              "not one of the choices" in said
              and "ashby" in said.lower() and "clara" in said.lower(), said)
    finally:
        JV.speaker_view = real_view

    # The near misses must keep reaching whatever they reached before. "change
    # the voice on the phone" is the multi-field control's question about
    # WHICH part (it never set anything, before or now), and "use the passive
    # voice" is a writing request, not a voice change.
    for sentence in ("change the voice on the phone", "change the volume",
                     "use the passive voice", "change your voice louder"):
        got = Q.match(sentence)
        check(f"{sentence!r} never reaches the built-in voice setter",
              got is None or got.f.get("key") != "voice_speaker", got)

    # The recorded/custom voice is a DIFFERENT, carded feature (a clip plus
    # the `custom_voice` card, Voices screen only). It is untouched: its own
    # action still exists, and no chat sentence can select a recorded voice.
    check("a recorded voice still has its own card action",
          JV.ACTION == "custom_voice", JV.ACTION)
    got = Q.match("change your voice to the voice I recorded")
    check("...and asking for a recorded voice in chat changes no voice",
          got is None or got.name in ("settings_choice_bad", "control_bad"), got)


def t_the_deliberate_open_only_switches_stay_unreachable():
    import jarvis_quick as Q
    import jarvis_settings_registry as R
    for dom_id, names in R.NOT_BY_ASKING.items():
        for name in names:
            got = Q.match(f"turn on {name}")
            check(f"{name!r} is not changed by asking (NOT_BY_ASKING: {dom_id})",
                  got is None or got.name not in ("settings_bool", "settings_choice"),
                  got)
            got = Q.match(f"turn off {name}")
            check(f"...nor turned off ({name!r})",
                  got is None or got.name not in ("settings_bool", "settings_choice"),
                  got)


def t_the_new_controls_do_not_branch_on_which_client_asked():
    """The backend never reads a client kind: the same phrase, the same setter,
    the same gate on both apps (the app is told apart only by peer/local, which
    the setters already receive).

    READ AS CODE, NOT AS TEXT (2026-10-26). This used to scan the source for the
    two names, so a DOCSTRING that explains why per-app wording is not done
    ("would need the backend to read `X-Jarvis-Client`") failed the check while
    no code read anything. It now walks the syntax tree and ignores docstrings,
    which is the claim the test is actually making."""
    import ast
    import inspect
    import jarvis_settings_registry as R
    repo = Path(__file__).resolve().parents[1]

    def _code_mentions(tree, needle: str) -> bool:
        docstrings = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef,
                                 ast.ClassDef)):
                body = getattr(node, "body", [])
                if (body and isinstance(body[0], ast.Expr)
                        and isinstance(body[0].value, ast.Constant)
                        and isinstance(body[0].value.value, str)):
                    docstrings.add(id(body[0].value))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                    and id(node) not in docstrings and needle in node.value):
                return True
            if isinstance(node, ast.Name) and node.id == needle:
                return True
            if isinstance(node, ast.Attribute) and node.attr == needle:
                return True
        return False

    for name in ("jarvis_settings_registry.py", "jarvis_quick.py"):
        tree = ast.parse((repo / "backend" / name).read_text(encoding="utf-8"))
        for needle in ("X-Jarvis-Client", "client_kind"):
            check(f"{name} does not branch on the client kind ({needle})",
                  not _code_mentions(tree, needle), needle)
    for key in ("chat_history", "write_like_me", "big_model", "second_card_combined"):
        setting = next(b for b in R.BOOL_SETTINGS if b.key == key)
        params = inspect.signature(setting.set).parameters
        check(f"{key}'s setter takes peer and local, not a client kind",
              "peer" in params and "local" in params and "client" not in params,
              list(params))
    for c in R.CHOICE_SETTINGS:
        params = inspect.signature(c.set).parameters
        check(f"{c.key}'s setter takes peer and local too",
              "peer" in params and "local" in params, list(params))


def t_the_new_rows_link_to_real_controls():
    """Every feature the matrix calls command-controllable must name a real
    BoolSetting/ChoiceSetting key - never a string typed only in the matrix."""
    import jarvis_feature_guide as FG
    import jarvis_settings_registry as R
    bool_keys = {b.key for b in R.BOOL_SETTINGS}
    choice_keys = {c.key for c in R.CHOICE_SETTINGS}
    for fid, keys in FG.EXTRA_CONTROLS.items():
        for key in keys:
            check(f"{fid}'s extra control {key} is a real BoolSetting",
                  key in bool_keys, key)
    for row in FG.control_matrix():
        for key in row["switch_keys"]:
            check(f"{row['id']} names the real switch {key}", key in bool_keys, key)
        for entry in row["adjust"]:
            check(f"{row['id']}'s adjust proof {entry['phrase']!r} works",
                  bool(entry["intent"]), entry)
    check("the matrix has one row per catalogue feature",
          len(FG.control_matrix()) == FG.feature_count(),
          (len(FG.control_matrix()), FG.feature_count()))
    known = bool_keys | choice_keys
    check("every extra-control key is a real switch", known, known)


# ================================== 8. the generic multi-field grammar (Q3)

def t_the_generic_control_grammar_is_closed_world_and_asks_on_ambiguity():
    import jarvis_quick as Q
    import jarvis_settings_registry as R
    # the closed vocabulary itself: every field points at a real choice setting
    choice_keys = {c.key for c in R.CHOICE_SETTINGS}
    for control, fields in R.CONTROL_FIELDS.items():
        check(f"{control!r} has at least one field", bool(fields), control)
        for field in fields:
            check(f"{control}/{field.field} points at a real choice setting",
                  field.setting.key in choice_keys, field.setting.key)
    # unambiguous: control + field + value
    for phrase, key, value in (
            ("set voice speed to faster", "voice_speed", "faster"),
            ("change the voice speed to normal", "voice_speed", "normal"),
            ("set the captcha hand-off window to bring it to the front",
             "handoff_front", "bring_to_front"),
            ("set the captcha hand-off mode to patient", "handoff_mode", "keep_offering"),
                        ("set the focus preset to coding", "focus_preset", "coding")):
        got = Q.match(phrase)
        check(f"{phrase!r} resolves to {key}={value!r}",
              got is not None and got.name == "control_set"
              and got.f.get("key") == key and got.f.get("value") == value, got)
    # no field, value names exactly one field - still deterministic
    got = Q.match("change voice to faster")
    check("an omitted field is resolved when the value names exactly one",
          got is not None and got.name == "control_set"
          and got.f.get("key") == "voice_speed", got)
    # no field and no unique value -> a deterministic question, never a guess
    got = Q.match("set voice to something else")
    check("an ambiguous control asks, never guesses",
          got is not None and got.name in ("control_ask", "control_bad"), got)
    got = Q.match("adjust voice")
    check("'adjust voice' alone asks which field",
          got is not None and got.name == "control_ask", got)
    # a named field with an invalid value names the real values
    got = Q.match("set voice speed to turbo")
    check("a bad value is refused with the real options",
          got is not None and got.name == "control_bad"
          and got.f.get("field") == "speed", got)
    # a sentence naming no control is somebody else's exactly as before
    for phrase in ("set a timer to 5 minutes", "change my alarm to 8am",
                   "set my security settings"):
        got = Q.match(phrase)
        check(f"{phrase!r} is not read as a control-field change",
              got is None or got.name != "control_set", got)


def t_the_generic_control_handler_calls_the_same_setter_and_answers_deterministically():
    import dataclasses
    import jarvis_quick as Q
    import jarvis_settings_registry as R
    setting = next(c for c in R.CHOICE_SETTINGS if c.key == "voice_speed")
    calls = []

    def spy(value, *, peer=None, local=None):
        calls.append((value, peer, local))
        return R.Outcome(True, "spy")

    swapped = dataclasses.replace(setting, set=spy)
    saved = R.CHOICE_SETTINGS
    R.CHOICE_SETTINGS = tuple(swapped if c.key == setting.key else c for c in saved)
    try:
        out = Q._run_control_set({"key": "voice_speed", "value": "faster"}, "peer-q", True)
    finally:
        R.CHOICE_SETTINGS = saved
    check("the generic handler calls the setting's OWN setter",
          calls == [("faster", "peer-q", True)], calls)
    check("...and reports the setter's own sentence", out is not None and out.reply == "spy", out)
    ask = Q._run_control_ask({"control": "voice"})
    check("the clarifying question lists the fields",
          ask is not None and "speed" in ask.reply and "voice" in ask.reply, ask)
    check("...and their current values", "currently" in ask.reply.lower(), ask)
    bad = Q._run_control_bad({"control": "voice", "field": "speed", "value": ""})
    check("an invalid value answer names the valid values",
          bad is not None and "faster" in bad.reply and "slower" in bad.reply, bad)
    weird = Q._run_control_bad({"control": "voice", "field": "", "value": "something else"})
    check("an unknown value names the fields rather than guessing",
          weird is not None and "speed" in weird.reply, weird)


def t_the_two_settings_only_exceptions_are_refused_in_plain_words():
    import jarvis_quick as Q
    import jarvis_settings_registry as R
    for phrase, which in (("restore my backup", "restore"),
                          ("restore from a backup", "restore"),
                          ("change my openai api key", "accounts"),
                          ("add an api key", "accounts"),
                          ("show me my password", "accounts")):
        got = Q.match(phrase)
        check(f"{phrase!r} is a Settings-only refusal",
              got is not None and got.name == "settings_only"
              and got.f.get("which") == which, got)
        if got is None or got.name != "settings_only":
            continue
        out = Q._run_settings_only(got.f)
        check(f"{phrase!r} names Settings and the right card",
              out is not None and "Settings" in out.reply
              and ("Backups" in out.reply if which == "restore" else "Accounts" in out.reply),
              out.reply if out else None)
        check(f"{phrase!r} never claims a change happened",
              out is not None and "changed" not in out.reply.lower(), out.reply if out else None)
    check("the two Settings-only messages exist",
          set(R.SETTINGS_ONLY) == {"accounts", "restore"}, sorted(R.SETTINGS_ONLY))
    # Lead review 2026-10-22: the chat-retention typed control is deliberately
    # NOT shipped - that route deletes stored conversations at once, so it needs
    # an owner decision, not a spoken one-liner.
    check("the chat-retention typed control is deferred, not shipped",
          "chat_keep_days" not in {c.key for c in R.CHOICE_SETTINGS}
          and "chat history" not in R.CONTROL_FIELDS,
          [c.key for c in R.CHOICE_SETTINGS])


# ================================== 9. the two settings outside the tables
#
# 2026-10-26. The PC's own "hey Jarvis" switch and which browser Jarvis uses
# are real routes, but they are not BOOL_SETTINGS/CHOICE_SETTINGS rows (the
# contract pins those keys, and the desktop draws the wake word as a button,
# not a toggle). They are reachable by asking all the same, and that is what
# this section proves - phrases, values, refusals and the honest count.

def t_the_wake_word_changes_by_asking_and_says_whether_it_asked():
    import jarvis_quick as Q
    import jarvis_settings_registry as R
    for phrase, want_on in (
            ("turn on the wake word", True),
            ("turn the wake word on", True),
            ("enable the wake word", True),
            ("turn off the wake word", False),
            ("turn the wake word off", False),
            ("disable the wake word", False)):
        got = Q.match(phrase)
        check(f"{phrase!r} changes the wake word",
              got is not None and got.name == "settings_wake_word"
              and got.f.get("on") is want_on, got)

    calls = []

    def spy(on, *, peer=None, local=None):
        calls.append((bool(on), peer, local))
        return R.Outcome(True, "Approve the card on your PC or phone to turn it "
                               "on. Nothing changes until you do.", waiting=bool(on))

    real = R.set_wake_word
    R.set_wake_word = spy
    try:
        off = Q._run_settings_wake_word({"on": False}, "peer-w", True)
        on = Q._run_settings_wake_word({"on": True}, "peer-w", True)
    finally:
        R.set_wake_word = real
    check("the runner calls the setting's own setter, with the request's peer/local",
          calls == [(False, "peer-w", True), (True, "peer-w", True)], calls)
    check("turning it ON repeats the module's own 'waiting for the card' words",
          on is not None and "Nothing changes until you do" in on.reply, on)
    check("turning it OFF repeats the module's own words too",
          off is not None and "Approve the card" in off.reply, off)


def t_the_wake_words_own_title_points_at_the_working_phrase():
    """The feature's own TITLE used to get the false "Command-Only" sentence
    (review of 2026-10-26).

    `jarvis_feature_guide.switch_target` cannot see a switch for the wake-word
    row - its switch is not a BoolSetting - so "turn on Say "Hey Jarvis"" fell
    to the old refusal, which said the ability is Command-Only and "there is no
    fixed sentence for it" while "turn on the wake word" does work. The row now
    names that phrase instead, and changes nothing."""
    import jarvis_quick as Q
    for verb in ("turn on", "turn off"):
        phrase = f'{verb} Say "Hey Jarvis"'
        got = Q.match(phrase)
        words = str(((got.f or {}) if got is not None else {}).get("words") or "")
        check(f"{phrase!r} names the real phrase, not the Command-Only sentence",
              got is not None and got.name == "feature_switch_refused"
              and "turn on the wake word" in words and "Command-Only" not in words,
              got)
    # The phrase the refusal points at is the real control, so the pointer is
    # true rather than another sentence with nothing behind it.
    got = Q.match("turn on the wake word")
    check("...and the phrase it names really changes the wake word",
          got is not None and got.name == "settings_wake_word"
          and got.f.get("on") is True, got)


def t_which_browser_jarvis_uses_changes_by_asking():
    import jarvis_quick as Q
    import jarvis_settings_registry as R
    for phrase, want in (
            ("set the browser to headless", "headless"),
            ("set the browser mode to automatic", "auto"),
            ("change the browser engine to visible", "visible"),
            ("use the windowless browser", "headless"),
            ("only use the visible browser", "visible")):
        got = Q.match(phrase)
        check(f"{phrase!r} picks {want}",
              got is not None and got.name == "settings_browser_mode"
              and got.f.get("mode") == want, got)
    bad = Q.match("set the browser to the kitchen sink")
    check("a browser Jarvis does not have is a refusal, not a guess",
          bad is not None and bad.name == "settings_browser_mode_bad", bad)
    refused = Q._run_settings_browser_mode_bad(bad.f if bad else {})
    check("the refusal names the three real ones",
          refused is not None and "headless" in refused.reply
          and "visible" in refused.reply and "automatic" in refused.reply,
          refused.reply if refused else None)
    check("...and says nothing was changed",
          refused is not None and "not one of the browsers" in refused.reply,
          refused.reply if refused else None)

    calls = []

    def spy(mode, *, peer=None, local=None):
        calls.append((mode, peer, local))
        return R.Outcome(True, "Done - which browser Jarvis uses is now the "
                               "windowless browser when it can run. That is a PC "
                               "setting, so both apps follow it, and it needed no card.")

    real = R.set_browser_mode
    R.set_browser_mode = spy
    try:
        out = Q._run_settings_browser_mode({"mode": "headless"}, "peer-b", False)
    finally:
        R.set_browser_mode = real
    check("the runner calls the setting's own setter",
          calls == [("headless", "peer-b", False)], calls)
    check("a success says what changed, that both apps follow it, and that no card was needed",
          out is not None and "which browser Jarvis uses" in out.reply
          and "both apps" in out.reply and "no card" in out.reply,
          out.reply if out else None)


def t_the_honest_count_includes_them():
    import jarvis_settings_registry as R
    data = R.changeable_settings()
    words = data["words"].lower()
    check("the answer to 'what can I change?' names the wake word",
          "wake word" in words, data["words"][:400])
    check("...and which browser Jarvis uses",
          "which browser jarvis uses" in words, data["words"][:400])
    check("the count is at least the switches + the two families",
          data["count"] >= len(R.BOOL_SETTINGS) + 2, data["count"])
    check("the number in the sentence is the measured number",
          f"You can change {data['count']} settings" in data["words"],
          data["words"][:120])


def t_every_registry_row_resolves_from_a_natural_phrase():
    """A setting added to any table WITHOUT a phrase that reaches it fails here.

    THE COMPLETENESS CHECK the machinery never had: the tables are what
    "what can I change?" reads, and a row nothing can reach is a promise the
    owner will try and be refused. One natural phrase per row (its own first
    name), through the real matcher, and the intent must carry that row's own
    key and value - a phrase reaching a DIFFERENT setting is worse than none."""
    import jarvis_quick as Q
    import jarvis_settings_registry as R
    for b in R.BOOL_SETTINGS:
        for want_on, verb in ((True, "turn on"), (False, "turn off")):
            phrase = f"{verb} {b.names[0]}"
            got = Q.match(phrase)
            check(f"{phrase!r} reaches the {b.key} switch",
                  got is not None and got.name in ("settings_bool", "feature_switch")
                  and got.f.get("key") == b.key and got.f.get("on") is want_on, got)
    for c in R.CHOICE_SETTINGS:
        options = c.options()
        check(f"{c.key} declares at least one value to try", bool(options), c.key)
        value_word = sorted(options)[0] if options else ""
        phrase = f"set {c.names[0]} to {value_word}"
        got = Q.match(phrase)
        ok = got is not None and (
            (got.name in ("settings_choice", "control_set")
             and got.f.get("key") == c.key)
            or (got.name == "personality_set" and c.key == "personality"
                and got.f.get("personality") == options[value_word]))
        check(f"{phrase!r} reaches {c.key}", ok, got)
    for action, names in R.asks_first_targets().items():
        phrase = f"stop asking before {names[0]}"
        got = Q.match(phrase)
        check(f"{phrase!r} reaches asks-first {action}",
              got is not None and got.name == "settings_asks_first"
              and got.f.get("action") == action and got.f.get("ask") is False, got)
    for tool, names in R.tool_targets().items():
        phrase = f"let the ai model read {names[0]}"
        got = Q.match(phrase)
        check(f"{phrase!r} reaches the {tool} tool switch",
              got is not None and got.name == "settings_tool"
              and got.f.get("tool") == tool and got.f.get("on") is True, got)
    # The two that are not table rows (this section's own subject).
    for phrase, want_on in (("turn on the wake word", True),
                            ("turn off the wake word", False)):
        got = Q.match(phrase)
        check(f"{phrase!r} reaches the wake-word switch",
              got is not None and got.name == "settings_wake_word"
              and got.f.get("on") is want_on, got)
    for phrase, want in (("set the browser to headless", "headless"),
                         ("set the browser to visible", "visible"),
                         ("set the browser to automatic", "auto")):
        got = Q.match(phrase)
        check(f"{phrase!r} reaches which-browser mode {want}",
              got is not None and got.name == "settings_browser_mode"
              and got.f.get("mode") == want, got)


def t_a_page_only_switch_is_not_stolen_by_the_tolerant_matcher():
    """THE REGRESSION THIS FOUND (2026-10-26, in a suite that had never run).

    "turn on windows hello for memory lists and chat history" is an exact
    NOT_BY_ASKING name - a real switch this backend has no route for - and the
    word-tolerant switch matcher read "chat history" inside it and would have
    switched the setting on. The page-only answer is decided first now, and
    nothing is changed.

    AND THE FILLER FORMS, from the review of the same day: the first fix used
    the EXACT page-only lookup, so one natural filler word defeated it again -
    "turn off the windows hello for memory lists and chat history setting" fell
    to the tolerant switch matcher and turned `chat_history` off AT ONCE, with
    no card. The page-only lookup now strips the same filler the switch matcher
    strips, and it is checked BEFORE any switch - so every tail below is the
    named refusal, and none of them carries a switch key."""
    import jarvis_quick as Q
    import jarvis_settings_registry as R
    for name in ("windows hello for memory lists and chat history",
                 "windows hello for memory lists"):
        for verb in ("turn on", "turn off"):
            # "setting" and "please" are the matcher's own filler words;
            # "now" is NOT filler, so it exercises the containment rule (the
            # request contains the whole page-only name).
            for tail in ("", " setting", " please", " now"):
                phrase = f"{verb} {name}{tail}"
                got = Q.match(phrase)
                check(f"{phrase!r} is answered as a page-only setting",
                      got is not None and got.name == "settings_not_by_asking", got)
                check(f"...and it is not read as the switch whose words it contains",
                      got is None or got.f.get("key") != "chat_history", got)
    check("the tolerant page-only lookup strips the switch matcher's own filler",
          R.find_not_by_asking_words(
              "the windows hello for memory lists and chat history setting")
          == "sec-private",
          R.find_not_by_asking_words(
              "the windows hello for memory lists and chat history setting"))
    check("...and a different page-only row with filler is still that row",
          R.find_not_by_asking_words("the app lock please") == "sec-app-lock",
          R.find_not_by_asking_words("the app lock please"))
    got = Q.match("turn off the app lock please")
    # Since 2026-12-12 "app lock" is also the PHONE's own App lock, which the
    # phone changes itself when asked (APP_SETTINGS). Asked on the PC it is
    # still the PC's page-only row and gets that row's own refusal.
    check("a page-only name plus filler is never read as a PC switch",
          got is not None and got.name == "app_setting"
          and got.f.get("key") == "app_lock", got)
    import time as _t
    pc = Q.run(got, None, _t.time(), client_surface="hud")
    check("...and asked on the PC it answers as the page, changing nothing",
          pc is not None and pc.app_setting is None
          and pc.reply.startswith(R.not_by_asking_sentence("sec-app-lock")), pc)
    said = R.cannot_change_setting_words(
        "windows hello for memory lists and chat history setting")
    check("the tool's refusal names the page and the row, never the whole list",
          "Settings" in said
          and "Windows Hello for memory lists and chat history" in said
          and "You can change" not in said, said)
    # The tolerant matcher still works for the owner's own words (D5), so the
    # fix did not take a working phrase away.
    got = Q.match("turn on learning in the background")
    check("the owner's own words still reach background learning",
          got is not None and got.name == "settings_bool"
          and got.f.get("key") == "background_learning" and got.f.get("on") is True,
          got)
    check("that phrase really was the tolerant matcher's",
          R.find_bool_setting("learning in the background") is None
          and R.find_bool_setting_words("learning in the background") is not None)


def t_a_blend_that_is_not_made_says_so_instead_of_the_voice_list():
    """B3, phone field test 2026-10-29 (REPORT.md): "change your voice to Ashby"
    answered "That is not one of the choices for the built-in voice. Say one of:
    af bella, ... british male lewis." - a 22-name refusal that never said Ashby
    exists - while the Voices screen said "Ashby and Clara, two voices made for
    Jarvis, are not made yet. To make them, run the one line under 'Make Ashby
    and Clara'..." (jarvis_kokoro.BLENDS_TO_MAKE, the picker's own note).

    The two chat shapes the owner uses both answer with that picker sentence,
    and an unknown name still gets the real voice list.
    """
    import jarvis_kokoro as K
    import jarvis_quick as Q
    import jarvis_settings_registry as R
    import jarvis_voices as JV

    ashby = next(k for k, row in K.MIX.items() if row.get("name") == "Ashby")
    clara = next(k for k, row in K.MIX.items() if row.get("name") == "Clara")
    # A pack without the blends: the exact state the field test was in. The
    # registry reads the pack at match time, so this drives the real map.
    real_view = JV.speaker_view

    def no_blends_view():
        view = dict(real_view() or {})
        view["choices"] = [{"id": "af_bella",
                            "label": "American (female) - Bella"},
                           {"id": "bm_george",
                            "label": "British (male) - George"}]
        return view

    JV.speaker_view = no_blends_view
    try:
        check("this pack really does not offer the blends",
              all(pid not in R._voice_speaker_choices() for pid in (ashby, clara)),
              R._voice_speaker_choices())
        said = R.choice_not_made_words(R._choice("voice_speaker"), "Ashby")
        check("the blend is named, in the picker's own words",
              said == K.BLENDS_TO_MAKE, said)
        said = R.choice_not_made_words(R._choice("voice_speaker"), "Ashby (made for Jarvis)")
        check("...and by its picker label too", said == K.BLENDS_TO_MAKE, said)
        check("a name that is no blend is left to the generic refusal",
              R.choice_not_made_words(R._choice("voice_speaker"), "Nobody") == "", None)

        for sentence, word in (
                ("change your voice to Ashby", "Ashby"),
                ("set your voice to Ashby", "Ashby"),
                ("change his voice to Ashby", "Ashby"),
                ("change your voice to Clara", "Clara")):
            got = Q.match(sentence)
            check(f"{sentence!r} is answered, not refused by the voice list",
                  got is not None and got.name in ("settings_choice_bad", "control_bad"),
                  got)
            reply = (Q._run_settings_choice_bad(got.f).reply
                     if got is not None and got.name == "settings_choice_bad" else "")
            check(f"...and {word} is said to be not made yet, as the Voices screen says",
                  reply.startswith(K.BLENDS_TO_MAKE), reply)

        # The second chat shape: "use the Ashby voice" used to fall through to
        # the model when the blend was absent; it must answer the same way.
        got = Q.match("use the Ashby voice")
        check("'use the Ashby voice' is answered, not handed to the model",
              got is not None and got.name == "settings_choice_bad"
              and got.f.get("key") == "voice_speaker", got)
        reply = Q._run_settings_choice_bad(got.f).reply if got is not None else ""
        check("...with the same not-made-yet sentence", reply == K.BLENDS_TO_MAKE, reply)

        # An unknown voice keeps the generic refusal with the real names, which
        # is the answer the 2026-10-28 work already made honest.
        got = Q.match("change your voice to Nobody")
        reply = (Q._run_settings_choice_bad(got.f).reply if got is not None else "")
        check("an unknown voice still gets the real voice list, not the blend note",
              "not one of the choices" in reply and K.BLENDS_TO_MAKE not in reply, reply)
        check("...and the passive voice is still not a voice request",
              Q.match("use the passive voice") is None
              or Q.match("use the passive voice").f.get("key") != "voice_speaker", None)
    finally:
        JV.speaker_view = real_view


# ------------------------- the fingerprint on the small approvals (2026-11-01) --
#
# THE OWNER'S REQUEST: "make this setting adjustable in settings or through
# chatting to jarvis". The phone's Security screen draws it; on the PC it is this
# setting, and it is ONE rule, stored where the approval itself reads it
# (jarvis_owner_check.approvals_mode). This test drives the REAL setter, so what
# it proves is what happens when the owner says it - not a copy of the rule.

def t_the_small_approvals_setting_is_one_rule():
    setting = R.find_choice_setting("the fingerprint for small approvals")
    check("the setting is named the way the owner would say it",
          setting is not None and setting.key == "small_approvals",
          setting and setting.key)
    if setting is None:
        return
    check("it belongs to the Security card, with the other check settings",
          setting.where == "security", setting.where)
    sent = Q.match("set the fingerprint for small approvals to ask")
    check("the chat sentence reaches it, with no model and no guessing",
          sent is not None and sent.name == "settings_choice"
          and sent.f.get("key") == "small_approvals", sent)
    check("a value it does not have is refused, and its real ones work",
          R.choice_from_words(setting, "maybe") is None
          and R.choice_from_words(setting, "ask") is True
          and R.choice_from_words(setting, "leave them alone") is False,
          setting.options())

    # ---- the shipped default: the small read-only cards are card-only.
    check("out of the box the small cards are approved by the card alone",
          OC.approvals_mode() == OC.MODE_SMALL and OC.asks_for_small() is False,
          OC.approvals_mode())

    # ---- asking for them again: stricter, so instant.
    out = setting.set(True)
    check("'ask' is taken at once, in the owner's words",
          out.ok and not out.waiting and "asks" in out.said, out)
    check("...and the answer the approval itself reads really moved",
          OC.approvals_mode() == OC.MODE_RISKY and OC.asks_for_small() is True,
          OC.approvals_mode())
    out = setting.set(True)
    check("...saying it again changes nothing and says it is already so",
          out.ok and "already" in out.said, out)

    # ---- a phone may ASK to turn the check off (the owner's ruling of
    # 2026-12-13), but only through ONE always-checked card: nothing changes
    # until a person approves it, and a refusal leaves it as it was.
    phone = dict(peer="100.101.102.103", local="100.64.0.5")
    old_armed, old_gate, old_spawn = OC.armed, R._small_approvals_gate, R._small_approvals_spawn
    asked, queued = [], []
    try:
        OC.armed = lambda: False
        out = R.set_small_approvals(False, **phone)
        check("with approvals unchecked on this PC, a phone cannot loosen it",
              (not out.ok) and OC.approvals_mode() == OC.MODE_RISKY,
              (out, OC.approvals_mode()))
        OC.armed = lambda: True
        R._small_approvals_spawn = lambda fn: queued.append(fn)
        out = R.set_small_approvals(False, **phone)
        check("a phone's ask raises a card and changes nothing yet",
              out.ok and out.waiting and OC.approvals_mode() == OC.MODE_RISKY,
              (out, OC.approvals_mode()))
        check("...and the sentence names the phone's fingerprint and Windows Hello",
              "fingerprint" in out.said and "Windows Hello" in out.said, out.said)
        again = R.set_small_approvals(False, **phone)
        check("a second ask while the card waits raises no second card",
              (not again.ok) and len(queued) == 1, (again, len(queued)))
        R._small_approvals_gate = lambda action, detail, prompt: (
            asked.append((action, detail)) or type("V", (), {"outcome": "refused"})())
        queued.pop()()
        check("the card goes through the gate as an approval-policy card",
              len(asked) == 1 and asked[0][1].get("setting") == "small_approvals", asked)
        check("a refused card leaves the check exactly as it was",
              OC.approvals_mode() == OC.MODE_RISKY, OC.approvals_mode())
        out = R.set_small_approvals(False, **phone)
        R._small_approvals_gate = lambda action, detail, prompt: type(
            "V", (), {"allowed": True, "outcome": "approved", "tier": "ask"})()
        queued.pop()()
        check("an approved card is what moves it to card-only small approvals",
              out.waiting and OC.approvals_mode() == OC.MODE_SMALL, OC.approvals_mode())
        OC.set_approvals_mode(OC.MODE_RISKY)
    finally:
        OC.armed, R._small_approvals_gate, R._small_approvals_spawn = old_armed, old_gate, old_spawn

    # ---- back to the default, from this PC.
    out = R.set_small_approvals(False, peer="127.0.0.1", local="127.0.0.1")
    check("this PC can leave the small cards alone again",
          out.ok and OC.approvals_mode() == OC.MODE_SMALL, (out, OC.approvals_mode()))
    out = R.set_small_approvals(False, peer="127.0.0.1", local="127.0.0.1")
    check("...and saying that twice changes nothing",
          out.ok and "already" in out.said, out)


def t_the_small_rule_is_the_shipped_list():
    """The list the setting covers is an explicit one, and its actions are reads.

    Nothing here guesses from the words on a card: the list is
    `jarvis_owner_check.SMALL_ACTIONS`, and each entry must also have a risk row
    in the gate's table that says it changes nothing - that is the second half
    of `is_small`."""
    import test_approval_contract as AC
    table = AC._risk_table()
    live_only = {"web_research", "read_calendar", "read_files_readonly", "read_joplin_note",
                 # its row is the base's end-of-file block (2026-12-23), not a patch's
                 "check_tool_updates"}
    for action in sorted(OC.SMALL_ACTIONS):
        row = table.get(action)
        if row is None:
            check(f"{action}: no patch adds its row (the owner's own file carries it)",
                  action in live_only, action)
            continue
        reversible, reach = row[0], row[1]
        check(f"{action}: the gate says it changes nothing ({reversible}, {reach})",
              reversible == "yes" and reach in ("local", "outbound"), row)
    # And what must never be on it.
    for action in ("send_email", "spend_money", "delete_calendar_event",
                   "docker_service_stop", "change_own_config", "run_shell_on_host",
                   "pair_device"):
        check(f"{action} is not a small approval", action not in OC.SMALL_ACTIONS)


# --------------------------------------------------------------------------
#   What every setting is set to RIGHT NOW (2026-11-03; F5 M3/M5/M6)
# --------------------------------------------------------------------------
def _private_config_dirs():
    """Point every module this check reads at THIS suite's temp folder.

    The same rule the top of this file states for the modules it already
    redirects: a check must not read (or, worse, write) the owner's real
    settings from a test run. These modules each keep `_config_dir()` and every
    reader below goes through it, so patching it is enough - and it is put back
    in the caller's `finally`."""
    import importlib
    patched = []
    for name in ("jarvis_handoff_mode", "jarvis_handoff_front", "jarvis_voices",
                 "jarvis_presets", "jarvis_manner", "jarvis_antislop",
                 "jarvis_animal", "jarvis_sky", "jarvis_schedule"):
        try:
            mod = importlib.import_module(name)
        except Exception:                   # noqa: BLE001 - a module not here
            continue
        if hasattr(mod, "_config_dir"):
            patched.append((mod, mod._config_dir))
            mod._config_dir = lambda *a, **k: TMP
    return patched


def t_every_setting_reads_back_and_never_guesses():
    """The value readers this slice added, on every row that has one.

    2026-11-03 (M3/M5/M6): `explain_setting_words` gained a "Right now: ..."
    line, `control_current_words` stopped answering "unknown" for four of the
    ten choices, and `choice`/`number`/`bool` rows each got ONE reader behind
    `jarvis_settings_registry.current_value`. What is proved here:

      * every `ChoiceSetting.now` answers one of its OWN option words, or None -
        never a value from outside that row's list, and never the string
        "unknown" that the old hand-written reader returned;
      * the number row reads back in the row's own words and refuses to guess
        when the engine's module is not there;
      * `current_value` is the ONE entry point, and a bool answers on/off from
        the guide's own reader table rather than a second copy of the truth.
    """
    import jarvis_feature_guide as FG
    import jarvis_live as LV

    patched = _private_config_dirs()
    try:
        # Which rows exist is pinned by name in test_rows_manifest.txt.
        ok, why = ROWS.compare({"choice": [c.key for c in R.CHOICE_SETTINGS]})
        check("the named-choice settings are the manifest's", ok, why)
        # 2026-12-12: the rest of Live's timings and switches joined the quiet
        # timeout (three lengths and three on/off rows), 1 -> 7.
        # 2026-12-15: the last fourteen Limits rows joined, so every row of the
        # Limits table can be changed by asking, 7 -> 21.
        check("twenty-six number settings (every Limits row by asking, 2026-12-15; three "
              "more when the twelve settings pull requests merged together, 2026-12-20; two Live speed rows)",
              len(R.NUMBER_SETTINGS) == 26,
              len(R.NUMBER_SETTINGS))
        unreadable = []
        for choice in R.CHOICE_SETTINGS:
            here = choice.now()
            check(f"{choice.key}: now() never answers the old 'unknown'",
                  here != "unknown", here)
            if here is None:
                unreadable.append(choice.key)
                check(f"{choice.key}: unreadable is said, not guessed",
                      R.control_current_words(choice) == "I could not read it",
                      R.control_current_words(choice))
                continue
            options = choice.options()
            # TWO DEFINITE ANSWERS ARE NOT VALUES FROM THE LIST, and both are
            # reads rather than guesses: the face document was read and names no
            # face, and the preset file was read and records no applied preset.
            # Both are true statements about this PC, in the words the old
            # hand-written reader used, so they stay - named here rather than
            # quietly widening the rule.
            nothing_chosen = {"no face chosen", "no preset chosen"}
            check(f"{choice.key}: now() is one of the row's OWN option words "
                  f"(or the definite 'nothing chosen' answer)",
                  R._choice_key(here) in options or here in nothing_chosen,
                  (here, sorted(options)[:4]))
            check(f"{choice.key}: the clarifying question prints that value",
                  R.control_current_words(choice) == here,
                  (R.control_current_words(choice), here))
            # A choice that reads back must also be explainable, with the value.
            found = R.find_explain_setting(choice.names[0])
            check(f"{choice.key}: the explain answer is that row",
                  found is not None and found.get("kind") == "choice"
                  and found.get("key") == choice.key, found)
            words = R.explain_setting_words(found or {})
            check(f"{choice.key}: ...and carries the value it just read",
                  str(here) in words, words)
        print(f"        (choices whose reader could not answer here: "
              f"{', '.join(unreadable) if unreadable else 'none'})")

        # --- the one number row.
        number = R.NUMBER_SETTINGS[0]
        row = number.limit()
        check("the number row's limit row is on this PC", row is not None)
        here = number.now()
        check("the number reads back in the row's own words",
              here is not None and here == row.words(int(LV.quiet_seconds())), here)
        check("...and the range it prints comes from the row",
              number.range_words() != "" and
              number.range_words().startswith("from "), number.range_words())
        saved = sys.modules.get("jarvis_live", "absent")
        sys.modules["jarvis_live"] = None
        try:
            check("a missing engine module makes the number unreadable, not defaulted",
                  number.now() is None, number.now())
            check("...and the explain answer says the fixed sentence",
                  R.UNREADABLE_VALUE_WORDS in R.explain_setting_words(
                      R.find_explain_setting("the jarvis live timeout") or {}))
        finally:
            if saved == "absent":
                sys.modules.pop("jarvis_live", None)
            else:
                sys.modules["jarvis_live"] = saved
        check("the engine module is back for every other check",
              number.now() is not None, number.now())

        # --- one bool, through the guide's own readers.
        coach = next(b for b in R.BOOL_SETTINGS if b.key == "prompt_coach")
        backup = dict(FG.STATE_READERS)
        try:
            FG.STATE_READERS["prompt_coach"] = lambda: True
            check("a switch set to on reads back as its own on word",
                  R.current_value(coach) == coach.on_word, R.current_value(coach))
            FG.STATE_READERS["prompt_coach"] = lambda: False
            check("...and off reads back as its own off word",
                  R.current_value(coach) == coach.off_word, R.current_value(coach))
            FG.STATE_READERS["prompt_coach"] = lambda: None
            check("a switch that cannot be read is None, never a default",
                  R.current_value(coach) is None, R.current_value(coach))
        finally:
            FG.STATE_READERS.clear()
            FG.STATE_READERS.update(backup)
        check("LV is the reader the number goes through",
              hasattr(LV, "quiet_seconds"))
    finally:
        for mod, original in patched:
            mod._config_dir = original


def t_the_quiz_tool_answers_to_the_way_a_person_says_it():
    """Field test 2026-12-03: "turn on the quiz tool" went to the model, which
    guessed at where the switch lives. The tool is quiz_me; a person says "the
    quiz tool". The setup quiz must stay its own switch."""
    import jarvis_settings_registry as R

    for phrase in ("the quiz tool", "quiz tool", "the quiz me tool", "quiz me"):
        check(f"'{phrase}' names the quiz me tool",
              R.find_tool_target(phrase) == "quiz_me", R.find_tool_target(phrase))
    check("the setup quiz tool is still the setup quiz",
          R.find_tool_target("the setup quiz tool") == "setup_quiz",
          R.find_tool_target("the setup quiz tool"))


if __name__ == "__main__":
    raise SystemExit(main())
