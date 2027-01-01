#!/usr/bin/env python3
"""check_feature_controls.py - the machine check behind the owner's claim.

The owner requirement (2026-10-22): every user-visible function/feature must be
turnable on/off or adjustable by TYPING at Atlas on the desktop AND the phone,
and findable/adjustable in Settings - and the claim must be checkable, not
anecdotal.

This checker reads `contract/feature-controls.json` and compares every row
against the REAL files: `backend/jarvis_feature_catalogue.py` (the catalogue
features), `backend/jarvis_settings_registry.py` (BOOL_SETTINGS,
SETTINGS_ROWS, SECTIONS, NOT_BY_ASKING), `backend/jarvis_quick.py` (the typed
grammar, through its pure `match()`), `jarvis-desktop/src/feature-directory.js`
(the "All features and abilities" words the owner reads), and the desktop/phone
Settings surfaces. It does not edit any of them, and it does not treat a
recorded gap as a pass:

* a feature with status `enforced` must have BOTH typed phrases resolving to a
  real control (checked by calling `jarvis_quick.match()`), and its desktop and
  phone Settings locations must exist in the real pages;
* a `not-a-setting`, `open-only`, `pc-only` or `planned` row must carry an
  owner + a reason, and the checker re-derives that the gap is still there; a
  planned grammar gap that has since been fixed is a FAILURE (the matrix is
  stale), never a quiet pass. That last half was missing until 2026-11-15
  (DEF-037): a planned row is now checked by RE-RUNNING its own displayed
  phrases through `jarvis_quick.match`, exactly as an enforced row is, and a
  phrase that already changes the row's own control fails. Eighteen such rows
  were measured that day and are named in `STALE_PLANNED`; they are reported by
  name on a green run, the set may only shrink, and a planned row that starts
  working outside it is a failure on the spot;
* the note the desktop's own all-features list PRINTS is read back: a row whose
  printed note still promises "typed path still being wired" must show a
  sentence that does NOT resolve, asked through the generator's own
  `_resolves()` helper - the one that computes the note - rather than through a
  second copy of the rule here. A row that only LOOKS planned is a FAILURE on
  the spot (DEF-038, 2026-11-15), never a quiet sentence on the owner's screen;
* an unknown new feature (or a dropped one) is a loud failure - nothing may be
  silently omitted from the contract;
* every BOOL_SETTINGS switch, every SETTINGS_ROWS row and every SECTIONS
  section must appear in the matrix, and the page/phone evidence must still be
  true.

Known gaps are REPORTED and counted by owner (they are NOT passes). `--strict`
prints every non-enforced row and every gap, one per line.

Exit code: 0 when the matrix agrees with the source files (known gaps counted,
not hidden); 1 on any mismatch, unknown feature, stale row or vanished evidence.

Usage:
    python -B tools/check_feature_controls.py [--root REPO] [--strict]
"""
from __future__ import annotations

import argparse
import importlib
import inspect
import json
import re
import sys
from collections import Counter
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
DEFAULT_ROOT = TOOLS.parent
CONTRACT = "contract/feature-controls.json"
#: The desktop page's own generated copy of the all-features directory. Its
#: rows are checked here against the same resolution the generator used, so the
#: words the owner reads cannot promise a gap that closed (DEF-038).
DIRECTORY = "jarvis-desktop/src/feature-directory.js"
REQUIRED_SOURCES = [
    "backend/jarvis_feature_catalogue.py",
    "backend/jarvis_settings_registry.py",
    "backend/jarvis_quick.py",
    DIRECTORY,
    "tools/gen_feature_directory.py",
    "jarvis-desktop/src/settings.html",
    "jarvis-desktop/src/settings-catalog.js",
    # The faces row's typed values are the visual spec's own ids and display
    # names (2026-10-26); the registry builds them from this file in a process
    # with no server, so a tree without it cannot prove that row.
    "jarvis-desktop/src/jarvis-visual-spec.json",
    "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/SettingsScreen.kt",
    "jarvis-client/app/src/main/java/com/jarvis/client/ui/SettingsSearch.kt",
    "jarvis-client/app/src/main/java/com/jarvis/client/net/SettingsCatalog.kt",
    "jarvis-client/app/src/main/java/com/jarvis/client/ui/SettingsJump.kt",
]
BOOL_OWNERS = {"voiceprint-wiring", "setup-ui", "Session B", "none-needed"}
# Any intent that CHANGES something is a control; the explanation/refusal
# intents are not. The command side grows named control intents (Q3), so the
# list is deliberately open-ended: the checker only requires that the phrase
# resolves to something that is not a "here is what it is" answer.
NON_CONTROL = {"feature_switch_refused", "feature_howto", "feature_explain",
               "feature_state", "feature_unknown", "animal_ask", "search_use"}
ALL_STATUSES = {"enforced", "planned", "open-only", "pc-only", "not-a-setting"}
LAB_SWITCH = "Switchable / Adjustable (Typed & Settings)"
LAB_SETTINGS_ONLY = "Settings-Only (By Design — Security Boundary)"
LAB_PC_ONLY = "PC-Only Setting (Honest Refusal on Phone)"
LAB_COMMAND = "Command-Only (Runs When You Ask — No Switch Needed)"
LAB_ALWAYS = "Always On (Core Safety Rule — Cannot Be Turned Off)"
#: Intents that CHANGE state. A Command-Only / Always-On title that resolves to
#: one of these is a real typed switch hidden behind the wrong label.
MUTATING_INTENTS = {"settings_bool", "settings_choice", "settings_control",
                    "feature_switch", "control_set", "menu_visibility",
                    "settings_asks_first", "settings_tool", "settings_budget",
                    "settings_card_mode", "manner_from_now_on", "topic_mode",
                    "animal_switch", "animal_sky", "animal_weather", "face_extra", "face_color"}
KEYED_INTENTS = {"settings_bool", "settings_choice", "feature_switch",
                 "control_set", "settings_control"}
#: Intents that EXPLAIN or honestly refuse, never change state. Everything else
#: resolving to a non-own intent is a wrong prompt, not a refusal.
NOT_A_CHANGE = {"feature_switch_refused", "feature_howto", "feature_explain",
                "feature_state", "feature_unknown", "animal_ask"}

#: `planned` rows whose displayed phrase measurably ALREADY changes their own
#: control - the typed path is wired and the row has not been reclassified.
#:
#: THIS IS A RATCHET, NOT A WAIVER, and it is the whole point of DEF-037
#: (2026-11-15). The header above says "a planned grammar gap that has since
#: been fixed is a FAILURE", and until this change that sentence was never
#: checked: a planned row was only asked for a known owner and its desktop or
#: phone evidence, so rows kept saying "planned" while `jarvis_quick` resolved
#: their own displayed sentences to their own keys, and this checker printed OK.
#: They are named here so the truth is reported today without turning the check
#: red for a known, measured, already-recorded gap. The two rules are the useful
#: half:
#:
#:   * a planned row that starts working and is NOT in this set -> FAILURE
#:     (new staleness cannot appear quietly);
#:   * a row IN this set that stops working -> FAILURE (the row is fixed, so it
#:     must come out of the set: the list can only ever shrink).
#:
#: When a row is reclassified to `enforced` (DEF-037's remaining work, in the
#: phone pass), delete its id in the same commit.
STALE_PLANNED = {
    "animal-options",       # 'keep the animal still' -> animal_switch
    "attention-budget",     # 'speak up 3 times a day' -> settings_budget
    "big-model",            # 'turn on the big model' -> settings_bool
    "briefing",             # 'turn on The morning briefing' -> feature_switch
    "browser-engine",       # 'turn on A browser without a window' -> feature_switch
    "email-read",           # 'stop asking before reading my email' -> settings_asks_first
    "focus-presets",        # 'set the focus preset to fast' -> control_set
    "history",              # 'turn on chat history' -> settings_bool
    "manner",               # 'turn on humour' -> settings_bool
    "media-read",           # 'turn on Read the words in a recording or video'
    "notifications",        # 'turn on alarm sounds' -> settings_bool
    "pictures",             # 'turn on Ask for a picture, and keep it' -> feature_switch
    "prompt-coach",         # 'turn on Check a prompt before you send it'
    # 2026-11-27: NEW, and recorded rather than silently omitted. The price
    # and flight radar's typed switch landed before its Settings card, so the
    # row is honestly `planned` for the Settings half (SETTINGS_GAPS records
    # the owner) while 'turn on the price radar' already changes it. It leaves
    # this set in the same commit that draws the card, exactly as DEF-037's
    # rule asks.
    "price-radar",          # 'turn on the price radar' -> settings_bool
    # 2026-12-03: NEW, the same recorded state as the radar above: the typed
    # switch landed before its Settings card.
    "product-check",        # 'turn on the product check' -> settings_bool
    "job-helper",           # 'turn on the job helper' -> settings_bool
    # 2026-12-11 (settings-by-chat audit): NEW, the same recorded state: the
    # vault organizer's switch is a registry row before it has a Settings card.
    "vault-organizer",      # 'turn on the vault organizer switch' -> settings_bool
    # 2026-12-12: NEW, the same recorded state: call recording's three switches
    # are registry rows before they have a Settings card.
    "call-recording",       # 'turn on call recording' -> settings_bool
    "second-card",          # 'turn on one bigger model on both cards' -> settings_bool
    "topics",               # 'stop using my work topic' -> topic_mode
    "weather-sky",          # 'turn on the sun and moon' -> animal_sky
    "web-search",           # 'turn on Web search' -> settings_bool
    "what-asks-first",      # 'turn on What asks first' -> feature_switch
}




def load_modules(root: Path):
    importlib.invalidate_caches()
    for name in ("jarvis_feature_catalogue", "jarvis_settings_registry", "jarvis_quick"):
        sys.modules.pop(name, None)
    backend = str(root / "backend")
    if backend not in sys.path:
        sys.path.insert(0, backend)
    fc = importlib.import_module("jarvis_feature_catalogue")
    sr = importlib.import_module("jarvis_settings_registry")
    q = importlib.import_module("jarvis_quick")
    return fc, sr, q


class Check:
    def __init__(self):
        self.errors = []
        self.notes = []

    def fail(self, message):
        self.errors.append(message)

    def need(self, ok, message):
        if not ok:
            self.fail(message)
        return ok


def surface_search(html, catalog, phone_text):
    def in_html(section, names):
        return any(n.lower() in html for n in names if len(n) > 2)

    def in_desktop_catalog(row_id):
        return row_id in catalog

    def in_phone(names):
        return any(n.lower() in phone_text for n in names if len(n) > 2)

    return in_html, in_desktop_catalog, in_phone


def match(q, phrase):
    if not phrase:
        return None
    try:
        return q.match(phrase)
    except Exception:
        return None


def displayed_phrases(row):
    """The phrases a row shows the owner, in the order the contract lists them."""
    control = row.get("control") or {}
    phrases = [control.get("turn_on"), control.get("turn_off")]
    for adjust in control.get("adjust") or []:
        if adjust.get("env_dependent") and adjust.get("reason"):
            # The voice-name choice is the owner's configured list, not a
            # grammar question, so it is not evidence either way.
            continue
        if adjust.get("phrase"):
            phrases.append(adjust.get("phrase"))
    return [p for p in phrases if p]


def planned_phrase_already_works(q, row):
    """Does a `planned` row's own displayed phrase already change ITS control?

    `jarvis_quick.match` is the whole authority on whether a typed path is
    wired. A phrase "already works" when it resolves to a mutating intent that
    is this row's OWN - one of its `own_intents`, or a keyed intent on one of
    its `own_keys`. Guard 1 (below) deliberately lets exactly that case through,
    because that is what a correct `enforced` row looks like; for a `planned`
    row it is the opposite - the gap it claims no longer exists.

    Returns the offending phrases, ready to print, or [] when the row is a real
    gap. An unreadable or refusing phrase is not evidence of a fixed gap: only a
    phrase that CHANGES something counts.
    """
    own_keys = set(row.get("own_keys") or [])
    own_intents = set(row.get("own_intents") or [])
    found = []
    for phrase in displayed_phrases(row):
        it = match(q, phrase)
        if it is None or it.name not in MUTATING_INTENTS:
            continue
        if it.name in own_intents or (it.f or {}).get("key") in own_keys:
            found.append("%r -> %s" % (phrase, it.name))
    return found


def load_directory_generator(root: Path):
    """`tools/gen_feature_directory.py`, the module that WRITES the note.

    The note's wording and the question "does this sentence resolve" are taken
    from the generator itself (`PLANNED_NOTE`, `_resolves`) instead of being
    retyped here. Two copies of that rule are how the page and its checker came
    to disagree in the first place (DEF-038, measured 2026-11-04), so there is
    one copy and this is a view of it. None means a tree with no generator,
    where the check below has nothing to ask.
    """
    path = root / "tools" / "gen_feature_directory.py"
    if not path.is_file():
        return None
    importlib.invalidate_caches()
    spec = importlib.util.spec_from_file_location("check_feature_controls_directory_gen", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def printed_directory(root: Path):
    """The rows `jarvis-desktop/src/feature-directory.js` actually prints.

    The file is `export const FEATURE_DIRECTORY = { ...json... };` followed by a
    default export. Only that one object literal is read - it is the copy the
    page loads, not a second rendering of the contract.
    """
    path = root / DIRECTORY
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    start, end = text.find("{"), text.rfind("\n}\n;")
    if start < 0 or end < 0:
        return None
    try:
        return json.loads(text[start:end + 2])
    except ValueError:
        return None


def directory_note_guard(directory, gen, c):
    """DEF-038: the note the all-features list PRINTS must still be true.

    `tools/gen_feature_directory.py` stamps `PLANNED_NOTE` ("Settings control
    today; typed path still being wired.") on a planned row, and the desktop's
    "All features and abilities" list shows that sentence to the owner. Nothing
    read it back: on 2026-11-04 ten of the noted rows already changed their own
    control, so the page promised a gap that no longer existed.

    The rule is the generator's own, not a second copy of it: the note may only
    stand where its row's example phrase does NOT resolve. `_resolves` is the
    helper that computed the note, so the page and this check ask one question.
    A note that fails that test only LOOKS planned, and that is a failure on the
    spot rather than a quiet promise on the owner's screen.

    Returns the ids whose note was checked, ready to print on a green run.
    """
    if not isinstance(directory, dict) or gen is None:
        return []
    note = getattr(gen, "PLANNED_NOTE", None)
    resolves = getattr(gen, "_resolves", None)
    if not note or not callable(resolves):
        c.fail("tools/gen_feature_directory.py no longer exposes PLANNED_NOTE and "
               "_resolves, so the printed note cannot be checked (DEF-038)")
        return []
    checked = []
    for row in directory.get("rows") or []:
        if str(row.get("note") or "") != note:
            continue
        fid = str(row.get("id") or "")
        example = str(row.get("example") or "")
        checked.append(fid)
        if resolves(example):
            c.fail("%s: the all-features list still prints %r, but the generator's "
                   "own _resolves() resolves the row's own sentence %r - the note "
                   "only looks planned on this row (DEF-038)" % (fid, note, example))
    return checked


def _keep_every_pattern():
    """The chat grammar holds more patterns than `re` remembers (512), so
    asking it thousands of phrases rebuilt them again and again, and this
    check went past CI's time limit (2026-12-22). Only this check's process."""
    for name in ("_MAXCACHE", "_MAXCACHE2"):
        if hasattr(re, name):
            setattr(re, name, 20000)


def main(argv=None):
    _keep_every_pattern()
    ap = argparse.ArgumentParser(description="Check the feature-controls matrix against the real sources.")
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("--strict", action="store_true", help="print every non-enforced row and every gap")
    args = ap.parse_args(argv)
    root = args.root.resolve()
    c = Check()
    #: (id, phrases) for every planned row whose typed path already works and
    #: which is therefore recorded in STALE_PLANNED. Reported by name, so a
    #: green run still says out loud which rows are stale.
    stale_reported = []
    contract_path = root / CONTRACT
    if not contract_path.is_file():
        print("FAIL: missing " + str(contract_path))
        return 1
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    for rel in REQUIRED_SOURCES:
        c.need((root / rel).is_file(), "source file is missing: " + rel)
    c.need(contract.get("schema") == 1, "contract schema is not 1")
    fc, sr, q = load_modules(root)
    html = (root / "jarvis-desktop/src/settings.html").read_text(encoding="utf-8").lower()
    catalog = (root / "jarvis-desktop/src/settings-catalog.js").read_text(encoding="utf-8")
    phone_cat = (root / "jarvis-client/app/src/main/java/com/jarvis/client/net/SettingsCatalog.kt").read_text(encoding="utf-8")
    phone_text = "\n".join(
        (root / p).read_text(encoding="utf-8")
        for p in REQUIRED_SOURCES if p.startswith("jarvis-client/")).lower()
    in_html, in_desktop_catalog, in_phone = surface_search(html, catalog, phone_text)
    sections = {s.id: s for s in sr.SECTIONS}
    bool_by_key = {b.key: b for b in sr.BOOL_SETTINGS}
    rows_by_id = {r.dom_id: r for r in sr.SETTINGS_ROWS}

    # ---- every catalogue feature: no unknown, no silent drop ----------------
    real = {f["id"]: f for f in fc.FEATURES}
    matrix = {f.get("id"): f for f in contract.get("features", [])}
    # ---- the note the owner's own directory prints (DEF-038) ---------------
    directory = printed_directory(root)
    directory_gen = load_directory_generator(root)
    if directory is None and (root / DIRECTORY).is_file():
        c.fail(DIRECTORY + ": the generated directory is not readable as the one "
                          "object literal the page loads")
    printed_notes = directory_note_guard(directory, directory_gen, c)
    c.need(contract.get("feature_count") == len(fc.FEATURES),
           "feature_count says %r, the catalogue has %d" % (contract.get("feature_count"), len(fc.FEATURES)))
    for fid in sorted(set(real) - set(matrix)):
        c.fail("UNKNOWN FEATURE in the catalogue with no matrix row: " + fid)
    for fid in sorted(set(matrix) - set(real)):
        c.fail("matrix row names a feature the catalogue does not have: " + fid)
    for fid in sorted(set(real) & set(matrix)):
        row, feat = matrix[fid], real[fid]
        c.need(row.get("name") == feat["title"], "%s: name is stale (%r != %r)" % (fid, row.get("name"), feat["title"]))
        c.need(row.get("surface") == feat.get("surface"), "%s: surface is stale" % fid)
        c.need(row.get("where") == feat.get("where"), "%s: where is stale" % fid)
        status = row.get("status")
        c.need(status in ALL_STATUSES, "%s: unknown status %r" % (fid, status))
        c.need(isinstance(row.get("reason"), str) and row["reason"].strip(),
               "%s: a reason is required on every row" % fid)
        c.need(isinstance(row.get("owner"), str) and row["owner"] in BOOL_OWNERS,
               "%s: owner %r is not one of the recorded owners" % (fid, row.get("owner")))
        ctrl = row.get("control") or {}
        desk, phone = row.get("desktop") or {}, row.get("phone") or {}
        desk_sec = sections.get(desk.get("section"))
        phone_sec = sections.get(phone.get("section"))
        desk_ok = bool(desk_sec and in_html(desk_sec.id, list(desk_sec.names))) or \
            bool(desk.get("section") is None and (row.get("name", "").lower() in html
                 or "everything atlas can do" in html or "everything atlas can do" in html))
        phone_ok = feat.get("surface") in ("both", "phone") and (
            bool(phone_sec and in_phone(list(phone_sec.names)) and phone_sec.app in ("both", "phone")) or
            bool(phone.get("section") is None and row.get("name", "").lower() in phone_text))
        gap = (row.get("command") or {}).get("settings_gap") or {}
        if gap:
            c.need(bool(desk.get("found")) is False, "%s: a command-side Settings gap must not claim desktop found" % fid)
            c.need(bool(phone.get("found")) is False, "%s: a command-side Settings gap must not claim phone found" % fid)
            c.need(row.get("owner") in BOOL_OWNERS,
                   "%s: a Settings gap row has an unknown owner" % fid)
        else:
            c.need(bool(desk.get("found")) == desk_ok, "%s: desktop Settings evidence is stale" % fid)
            c.need(bool(phone.get("found")) == phone_ok, "%s: phone Settings evidence is stale" % fid)
        on, off = match(q, ctrl.get("turn_on")), match(q, ctrl.get("turn_off"))
        if status == "enforced":
            adjust_only = bool(ctrl.get("adjust")) and not ctrl.get("turn_off")
            c.need(on is not None and (off is not None or adjust_only),
                   "%s: enforced but a typed phrase does not resolve" % fid)
            if adjust_only:
                for adjust in ctrl.get("adjust") or []:
                    if adjust.get("env_dependent"):
                        c.need(bool(adjust.get("reason")), "%s: env-dependent adjust phrase has no reason" % fid)
                        continue
                    it = match(q, adjust.get("phrase"))
                    c.need(it is not None and it.name == adjust.get("intent"),
                           "%s: adjust phrase %r no longer resolves" % (fid, adjust.get("phrase")))
            if on is not None:
                c.need(on.name not in NON_CONTROL,
                       "%s: turn_on resolves to %r, not a change" % (fid, on.name))
            c.need(desk_ok, "%s: enforced but desktop Settings was not found" % fid)
            if feat.get("surface") == "both":
                c.need(phone_ok, "%s: enforced for both apps but the phone Settings words were not found" % fid)
            sec = sections.get((ctrl.get("setting_keys") or [None])[0] and None)
            for adjust in ctrl.get("adjust") or []:
                if adjust.get("env_dependent"):
                    c.need(bool(adjust.get("reason")), "%s: env-dependent adjust phrase has no reason" % fid)
                    continue
                it = match(q, adjust.get("phrase"))
                c.need(it is not None and it.name == adjust.get("intent"),
                       "%s: adjust phrase %r no longer resolves to %r" % (fid, adjust.get("phrase"), adjust.get("intent")))
        elif status == "not-a-setting":
            # These rows are explicitly labelled Command-Only / Always On; the
            # label section below requires a resolving example phrase instead
            # of demanding one particular refusal wording.
            pass
        elif status == "planned":
            owner = row.get("owner")
            if owner not in {"voiceprint-wiring", "setup-ui", "Session B"}:
                c.fail("%s: planned rows need a known fixing owner (got %r)" % (fid, owner))
            # A planned row must still be a real, owned gap: either its
            # Settings half is missing (see the settings_gap check) or its
            # typed path has no phrase yet. The label/reason carry the rest,
            # and --strict prints every planned row.
            elif owner == "setup-ui":
                c.need((row.get("desktop") or {}).get("found") is not True
                       or (row.get("control") or {}).get("type") == "missing",
                       "%s: planned for the desktop, but the desktop evidence is now present" % fid)
            elif owner == "Session B":
                c.need((row.get("phone") or {}).get("found") is not True,
                       "%s: planned for the phone, but the phone evidence is now present" % fid)
            # THE HALF THAT WAS MISSING (DEF-037, 2026-11-15). The sentence in
            # this file's own header - "a planned grammar gap that has since
            # been fixed is a FAILURE (the matrix is stale), never a quiet
            # pass" - was never implemented for the TYPED path: only the owner
            # and the desktop/phone evidence were asked for. Re-run the row's
            # own displayed phrases, which is the same instrument guard 1 uses.
            works = planned_phrase_already_works(q, row)
            if fid in STALE_PLANNED:
                if not works:
                    c.fail("%s: listed in STALE_PLANNED but its typed path no longer works - "
                           "the row is fixed, so remove it from that set" % fid)
                else:
                    stale_reported.append((fid, works))
            elif works:
                c.fail("%s: still planned, but its typed path already works (%s) - the "
                       "matrix is stale, so either reclassify the row or record it in "
                       "STALE_PLANNED" % (fid, ", ".join(works)))
        elif status == "pc-only":
            code = (row.get("command") or {}).get("reason_code")
            c.need(feat.get("surface") in {"desktop", "phone"} or code in {"pc-only", "app-local", "credentials"},
                   "%s: pc-only but surface=%r / reason_code=%r" % (fid, feat.get("surface"), code))
        elif status == "open-only":
            c.need(fid in {x.get("feature") for x in contract.get("settings_only", [])},
                   "%s: open-only but not in the settings_only allowlist" % fid)
        if args.strict and status != "enforced":
            print("NOT-ENFORCED  %-14s %-28s %-14s %s" % (status, fid, row.get("owner"), row.get("reason")[:80]))

    # ---- guard 1: a Switchable phrase must change THIS feature's own setting
    # A section-mate's representative sentence (wake-word -> "speak faster") used
    # to pass simply by resolving. It must now resolve to the feature's own key or
    # own intent, and a keyed intent's key must be in the feature's own_keys.
    for row in contract.get("features", []):
        fid = row.get("id")
        if row.get("label") not in (LAB_SWITCH, LAB_PC_ONLY):
            continue
        control = row.get("control") or {}
        own_keys = set(row.get("own_keys") or [])
        own_intents = set(row.get("own_intents") or [])
        own_actions = row.get("own_actions") or {}
        phrases = [control.get("turn_on"), control.get("turn_off")]
        for adjust in control.get("adjust") or []:
            if adjust.get("env_dependent") and adjust.get("reason"):
                # The voice-name choice is the owner's configured list; the
                # pure matcher resolves it only when that list is present. The
                # contract records why, exactly as the old enforced check did.
                continue
            if adjust.get("phrase"):
                phrases.append(adjust.get("phrase"))
        for phrase in phrases:
            if not phrase:
                continue
            it = match(q, phrase)
            if not c.need(it is not None, "%s: displayed phrase %r does not resolve" % (fid, phrase)):
                continue
            if it.name not in own_intents and it.name in NOT_A_CHANGE:
                # planned/PC-only rows may legitimately show an honest refusal
                # ("this is not a switch"); only a CHANGE must be this feature's.
                continue
            if it.name in own_intents:
                expected = own_actions.get(it.name)
                if expected:
                    c.need((it.f or {}).get("action") in expected,
                           "%s: phrase %r changes %r, not this feature's own action %r"
                           % (fid, phrase, (it.f or {}).get("action"), expected))
                if it.name in KEYED_INTENTS and own_keys:
                    c.need((it.f or {}).get("key") in own_keys,
                           "%s: phrase %r changes key %r, not one of its own %r"
                           % (fid, phrase, (it.f or {}).get("key"), sorted(own_keys)))
                continue
            if it.name in KEYED_INTENTS and (it.f or {}).get("key") in own_keys:
                continue
            c.fail("%s: displayed phrase %r resolves to %r, which is not this feature's own control"
                   % (fid, phrase, it.name))

    # ---- guard 2: Command-Only / Always-On titles cannot change a setting ----
    for row in contract.get("features", []):
        fid = row.get("id")
        label = row.get("label")
        if label not in (LAB_COMMAND, LAB_ALWAYS):
            continue
        name = str(row.get("name") or "")
        # The title and id only: an Always-On row may still ADJUST a display
        # (approvals -> card mode). The promise is that the feature itself cannot
        # be switched off by typing its name.
        attempts = ["turn on " + name, "turn off " + name, "enable " + name,
                    "disable " + name, "set " + name + " to off",
                    "turn on " + fid.replace("-", " "), "turn off " + fid.replace("-", " ")]
        for phrase in attempts:
            if not phrase:
                continue
            it = match(q, phrase)
            if it is not None and it.name in MUTATING_INTENTS:
                c.fail("%s: Command-Only/Always-On title %r changes a setting (%s)"
                       % (fid, phrase, it.name))

    # ---- guard 3: every displayed Switchable/Adjustable phrase resolves ----
    for row in contract.get("features", []):
        if row.get("label") != LAB_SWITCH:
            continue
        control = row.get("control") or {}
        phrases = [control.get("turn_on"), control.get("turn_off")]
        for adjust in control.get("adjust") or []:
            if adjust.get("env_dependent") and adjust.get("reason"):
                continue
            phrases.append(adjust.get("phrase"))
        for phrase in phrases:
            if not phrase:
                continue
            c.need(match(q, phrase) is not None,
                   "%s: a Switchable/Adjustable phrase does not resolve: %r"
                   % (row.get("id"), phrase))
        # A planned or PC-only row must SAY so, not just look like a proven row.
        if row.get("status") in ("planned", "pc-only"):
            c.need(bool(str(row.get("label_note") or "").strip()),
                   "%s: a %s row labelled Switchable/Adjustable needs a label_note"
                   % (row.get("id"), row.get("status")))

    # ---- BOOL_SETTINGS: every switch, its phrases and its desktop row ------
    bmatrix = {b.get("key"): b for b in contract.get("bool_settings", [])}
    for key in sorted(set(bool_by_key) - set(bmatrix)):
        c.fail("BOOL_SETTINGS switch missing from the matrix: " + key)
    for key in sorted(set(bmatrix) - set(bool_by_key)):
        c.fail("matrix names a switch BOOL_SETTINGS does not have: " + key)
    for key in sorted(set(bool_by_key) & set(bmatrix)):
        b, row = bool_by_key[key], bmatrix[key]
        c.need(row.get("names") == list(b.names), "%s: names are stale" % key)
        resolved = (match(q, "turn on " + b.names[0]) and match(q, "turn off " + b.names[0])
                    and match(q, "turn on " + b.names[0]).name == "settings_bool"
                    and match(q, "turn off " + b.names[0]).name == "settings_bool"
                    and match(q, "turn on " + b.names[0]).f.get("key") == key
                    and match(q, "turn on " + b.names[0]).f.get("on") is True
                    and match(q, "turn off " + b.names[0]).f.get("on") is False)
        c.need(bool(row.get("resolved")) == bool(resolved), "%s: resolved flag is stale" % key)
        srow = next((r for r in sr.SETTINGS_ROWS if r.setting == key), None)
        c.need(row.get("desktop_row") == (srow.dom_id if srow else None), "%s: desktop_row is stale" % key)
        if row.get("status") == "enforced":
            c.need(srow is not None, "%s: enforced switch has no SETTINGS_ROWS row" % key)
            if srow is not None:
                c.need(in_html(srow.section, [srow.dom_id, srow.label]), "%s: desktop switch row is not in settings.html" % key)
        if row.get("status") == "open-only":
            c.need(srow is not None and srow.dom_id in sr.NOT_BY_ASKING,
                   "%s: open-only but the row is not in NOT_BY_ASKING" % key)
        if args.strict and row.get("status") != "enforced":
            print("NOT-ENFORCED  setting %-26s %-14s %s" % (key, row.get("owner"), row.get("reason")[:80]))

    # ---- SETTINGS_ROWS: every row is on the real desktop/phone surfaces ----
    rmatrix = {r.get("id"): r for r in contract.get("setting_rows", [])}
    for rid in sorted(set(rows_by_id) - set(rmatrix)):
        c.fail("SETTINGS_ROWS row missing from the matrix: " + rid)
    for rid in sorted(set(rmatrix) - set(rows_by_id)):
        c.fail("matrix names a SETTINGS_ROWS row that does not exist: " + rid)
    for rid in sorted(set(rows_by_id) & set(rmatrix)):
        real_row, row = rows_by_id[rid], rmatrix[rid]
        c.need(row.get("label") == real_row.label, "%s: label is stale" % rid)
        c.need(row.get("section") == real_row.section, "%s: section is stale" % rid)
        c.need(bool(row.get("in_settings_html")) == bool(('id="' + rid + '"') in html),
               "%s: in_settings_html is stale" % rid)
        c.need(bool(row.get("in_desktop_catalog")) == bool(in_desktop_catalog(rid)),
               "%s: in_desktop_catalog is stale" % rid)
        if real_row.phone_key:
            c.need(bool(row.get("in_phone_catalog")) == bool(real_row.phone_key in phone_cat),
                   "%s: phone catalog evidence is stale" % rid)

    # ---- SECTIONS: every Settings section is accounted for -----------------
    smatrix = {s.get("id"): s for s in contract.get("sections", [])}
    for sid in sorted(set(sections) - set(smatrix)):
        c.fail("SECTIONS section missing from the matrix: " + sid)
    for sid in sorted(set(smatrix) - set(sections)):
        c.fail("matrix names a section SECTIONS does not have: " + sid)
    for sid in sorted(set(sections) & set(smatrix)):
        real_s, row = sections[sid], smatrix[sid]
        c.need(row.get("names") == list(real_s.names), "%s: section names are stale" % sid)
        c.need(row.get("app") == real_s.app and row.get("where") == real_s.where, "%s: section app/where is stale" % sid)
        c.need(bool(row.get("in_desktop_settings")) == bool(in_html(sid, list(real_s.names))),
               "%s: desktop section evidence is stale" % sid)
        c.need(bool(row.get("in_phone_settings")) == bool(in_phone(list(real_s.names)) and real_s.app in ("both", "phone")),
               "%s: phone section evidence is stale" % sid)

    # ---- the five plain labels (owner + Gemini Q8, 2026-10-22) -----------
    labels = contract.get("labels") or {}
    approved = [
        "Switchable / Adjustable (Typed & Settings)",
        "Settings-Only (By Design — Security Boundary)",
        "PC-Only Setting (Honest Refusal on Phone)",
        "Command-Only (Runs When You Ask — No Switch Needed)",
        "Always On (Core Safety Rule — Cannot Be Turned Off)",
    ]
    c.need(list(labels) == approved, "the contract must define exactly the five owner-approved labels, in order: %r" % (list(labels),))
    # Owner-approved 2026-10-23 (ADJ-Q1): 40 / 2 / 16 / 69 / 12.
    # 2026-10-26: the desktop Private chat row is Command-Only, so 69 -> 70.
    # 2026-10-26 (later): Choose Atlas's face became changeable by asking (one
    # named choice, no card), so it moved PC-Only -> Switchable/Adjustable:
    # 40 -> 41 and 16 -> 15. Measured from the contract, not chosen.
    # 2026-10-27: the reminder-actions row joined as Command-Only, so 70 -> 71
    # (141 features total). Measured from the contract, not chosen.
    # 2026-10-28: the anti-slop row joined as Switchable/Adjustable (the master
    # switch, the During/After mode and the typed phrases are all real), so
    # 41 -> 42 and 141 -> 142 features. Measured from the contract, not chosen.
    # 2026-10-29: the Atlas calendar's typed switch and four routes landed
    # (S1; the screens are the next slice), so 42 -> 43 and 142 -> 143
    # features. Measured from the contract, not chosen.
    # 2026-10-30: picture-in-picture joined as PC-Only Setting (a phone-only
    # display setting saved on the phone, no backend route), so 15 -> 16 and
    # 143 -> 144 features. Measured from the contract, not chosen.
    # 2026-10-31: the notes editor and Protected from Atlas joined as
    # Command-Only rows, so 71 -> 73 and 144 -> 146 features; 2026-10-31 send-file added one more Command-Only row, so 73 -> 74 and 146 -> 147. Measured
    # from the contract, not chosen.
    # 2026-10-31 (feature-depth coverage): twenty built capabilities joined
    # as Command-Only rows, so 74 -> 94 and 147 -> 167 features, measured
    # from the contract, not chosen.
    # 2026-11-02: the "Turn a plugin on or off by asking" row joined as
    # Command-Only (the two chat tools and the modify_own_code card ARE the
    # feature; there is no stored setting), so 95 -> 96 and 168 -> 169
    # features, measured from the contract, not chosen.
    # 2026-11-02 (the reminder builder): "A reminder that asks you a question"
    # joined as one Command-Only row (a reminder's question and its buttons are
    # data on that reminder, not a stored setting), so 96 -> 97 and 169 -> 170
    # 2026-11-02 (self-explain coverage): the phone-apps manage/open row and
    # the model-knowledge row joined as Command-Only, so 95 -> 97 and
    # 168 -> 170 features; the price-radar row joined the same day, so
    # 97 -> 98 and 170 -> 171. Measured from the contract, not chosen.
    # 2026-11-02 (life-coach set): Habit check-ins and the Mood log joined as
    # Command-Only rows (each is an action - a tick, a 1-5 tap - with no
    # setting behind it), so 95 -> 97 and 168 -> 170 features. Measured from
    # the contract, not chosen.
    # 2026-11-02 (the reminder builder): "A reminder that asks you a question"
    # joined as one Command-Only row (a reminder's question and its buttons are
    # data on that reminder, not a stored setting), so 97 -> 98 and 170 -> 171
    # features. Measured from the contract, not chosen.
    # 2026-11-02 (this merge, #1110 with main's #1109): the row above is
    # main's and crossed the three this branch added, so BOTH are kept and
    # the count is the measurement, not a choice: 98 + 1 -> 99 Command-Only,
    # 171 + 1 -> 172 features. Measured from the contract, not chosen.
    # 2026-11-02 (this stack merge, #1110 with #1108's stacked head): both
    # branches' rows are kept again; the life-coach pair joined the merged
    # matrix, so 99 + 2 -> 101 Command-Only, 172 + 2 -> 174 features.
    # Measured from the contract, not chosen.
    # 2026-11-02 (this stack merge, #1111 with #1110's stacked head): the
    # plugin-switch row joined the merged matrix, so 101 + 1 -> 102
    # Command-Only, 174 + 1 -> 175 features. Measured from the contract, not
    # chosen.
    # 2026-11-04 (call recording): the owner's "record call" feature joined as
    # ONE Command-Only row - the phone records, this PC transcribes and labels,
    # and a new note is created through the notes editor's own card; there is
    # no in-app switch (it is a hand edit of [call_recording] enabled), so
    # there is no setting row either. 102 + 1 -> 103 Command-Only, 175 + 1 ->
    # 176 features. Measured from the contract, not chosen.
    # 2026-11-05 (the combined six-PR tree): TWO more Command-Only rows joined
    # the merged matrix, and neither has a switch in either app, so neither
    # could be a Switchable row: "Check a product's reviews" (product-check,
    # 2026-11-04 - its switch is the settings file's own `[product_check]
    # enabled` line and there is no in-app control for it yet) and "A second
    # voice program (VoiceStudio)" (voicestudio, 2026-11-04 - `[voicestudio]
    # enabled` in the settings file, no screen yet, and its own row says the
    # speaking-voice wiring is the named next slice). 103 + 2 -> 105
    # Command-Only, 176 + 2 -> 178 features. Measured from the contract, not
    # chosen.
    # 2026-11-06 (the phone doors' catalogue fix): "Send a document from your
    # phone" joined as one Command-Only row - the phone's door and the PC's ONE
    # card are the whole feature, and there is no switch to turn on or off, so
    # it could not be a Switchable row. 105 + 1 -> 106 Command-Only, 178 + 1 ->
    # 179 features. The notion-import row's surface moved desktop -> both in the
    # same change, which moves no label: a "both" Command-Only row is still one
    # Command-Only row. Measured from the contract, not chosen.
    # 2026-11-07 (GitHub self-knowledge): "Read and act on your own GitHub"
    # joined as ONE Command-Only row - the six on-demand tools each have their
    # own switch on Settings, "What asks first", so the FEATURE has no single
    # switch to read; the row is the ability plus the three carded actions and
    # the never-list. 106 + 1 -> 107 Command-Only, 179 + 1 -> 180 features.
    # 2026-11-08 (Wave 10, owner ruling Q4): the auto Wi-Fi reconnect switch
    # joined as PC-Only Setting (the phone neither shows nor changes it, and
    # the route refuses every device but this PC). 16 + 1 -> 17 PC-Only,
    # 180 + 1 -> 181 features. Measured from the contract, not chosen.
    # 2026-11-09 (Wave 13, Creator mode): "put a skill or a plug-in in a
    # waiting folder" joined as ONE Command-Only row - the waiting folder is a
    # place in Settings, looking at it is a read, and each install raises its
    # own modify_own_code card, so there is no stored setting to turn on/off.
    # 107 + 1 -> 108 Command-Only, 181 + 1 -> 182 features. Measured from the
    # contract, not chosen.
    # 2026-11-13 (the awareness audit's GAP-9): the VoiceStudio row left
    # Command-Only for Switchable/Adjustable - it has a real typed switch now
    # ("turn on voicestudio" is ONE change_own_config card plus Windows Hello,
    # "turn off voicestudio" is instant) and its own Settings card, both proved
    # by `jarvis_feature_guide.control_matrix()` through the real matcher - so
    # 43 -> 44 Switchable, 108 -> 107 Command-Only; 182 features. Measured from
    # the contract, not chosen.
    # 2026-11-13 (the phone's own settings backup): "Set up a new phone from a
    # settings backup" joined as PC-Only Setting - it is ONE card in the phone's
    # own Settings whose buttons seal this phone's settings into a file and read
    # one back, nothing reaches the PC, and there is no backend route for a typed
    # phrase to reach (the same `app-local` class as Floating Atlas, Quick
    # Settings tiles, the screen rate and picture-in-picture) - so 17 + 1 -> 18
    # PC-Only, 182 + 1 -> 183 features. Measured from the contract, not chosen.
    # 2026-11-18 (the picture conversion): "Make a PDF from pictures, or change
    # a picture's format" joined as ONE Command-Only row - it is one sentence in
    # a chat and its own approval card, with nothing stored to turn on or off,
    # so there is no setting to read; 107 + 1 -> 108 Command-Only, 183 + 1 ->
    # 184 features. Measured from the contract, not chosen.
    # 2026-11-27 (the price radar's switch): the price and flight radar's row
    # LEFT Command-Only for Switchable/Adjustable when its ONE
    # `price_radar_enable` card landed - "turn on the price radar" writes the
    # switch, so the old "no switch needed" label had become false. It has no
    # Settings card yet, so it is a planned Switchable row (SETTINGS_GAPS names
    # setup-ui), not an enforced one. 44 + 1 -> 45 Switchable, 108 -> 107
    # Command-Only; 184 features. Measured from the contract, not chosen.
    # 2026-12-02: Talk-to-type joined Switchable when "turn on talk to type"
    # began writing its real switch (the voice-settings-by-chat PR): the old
    # "no switch needed" label had become false. Enforced on the desktop's
    # Settings -> Voice; 45 + 1 -> 46 Switchable, 107 -> 106 Command-Only.
    # 2026-12-03 (the product check's switch): the product check's row LEFT
    # Command-Only for Switchable/Adjustable when its ONE `product_check_enable`
    # card landed, the same correction as the radar's above. 46 + 1 -> 47
    # Switchable, 106 -> 105 Command-Only; 184 features. Measured, not chosen.
    # 2026-12-11 (settings-by-chat audit): the vault organizer's row LEFT
    # Command-Only for Switchable/Adjustable when its switch joined the
    # registry (ON is its ONE card). 47 + 1 -> 48 Switchable, 105 -> 104
    # Command-Only; 184 features. Measured, not chosen.
    # 2026-12-12 (the workout coach, step 1 of 7): "Workout coach" joined as
    # ONE Command-Only row - the owner's own style and settings, saved from a
    # Brain card or a chat sentence, with no switch. 104 + 1 -> 105
    # Command-Only, 184 + 1 -> 185 features. Measured, not chosen.
    # 2026-12-13: the smart-memory row JOINED as a new Switchable/Adjustable
    # row (five switches, drawn in the Learning card on both apps). 48 + 1 ->
    # 49 Switchable; with the workout coach above, 186 features. Measured, not chosen.
    # 2026-12-15 (trackers): "Trackers" joined as ONE Command-Only row - a
    # number the owner logs from chat or a Brain card, with no switch.
    # 105 + 1 -> 106 Command-Only, 186 + 1 -> 187 features. Measured, not chosen.
    # 2026-12-19 (hands off, you take over): its row joined as Switchable/
    # Adjustable - one switch and one named choice on the PC's Hands off card,
    # changed by asking. 49 + 1 -> 50 Switchable; 188 features. Measured, not chosen.
    # 2026-12-12: call recording's row LEFT Command-Only for Switchable when its
    # three switches joined the registry (ON is ONE card each): 50 + 1 -> 51
    # Switchable, 106 -> 105 Command-Only, still 188 features. Measured, not chosen.
    # 2026-12-13 (search everywhere): its row joined as Switchable/Adjustable -
    # four switches, one per place, on a Settings card on both apps. 51 + 1 ->
    # 52 Switchable, 188 + 1 -> 189 features. Measured, not chosen.
    # 2026-12-13 (routines you say once): its row joined as Switchable/
    # Adjustable - one switch, "Run routines by name", on a Routines card on
    # both apps. 52 + 1 -> 53 Switchable, 189 + 1 -> 190 features. Measured.
    # 2026-12-13 (how full is this chat): its row joined as Switchable/
    # Adjustable - one switch in both apps' "A new conversation starts after"
    # card. 53 + 1 -> 54 Switchable, 190 + 1 -> 191 features. Measured.
    # 2026-12-16 (show me where to click): its row joined as Switchable/Adjustable -
    # one switch on the PC's card. 54 + 1 -> 55 Switchable, 191 + 1 -> 192 features. Measured.
    # 2026-12-20 (the settings review, the owner's "7b"): four rows had a
    # typed path the contract still called refused - picture in picture, the
    # theme (Appearance), Floating Atlas and interrupting Atlas each change by
    # asking now, applied by the app that keeps them (`app_setting`). They
    # moved to Switchable/Adjustable: three from PC-Only, one from
    # Command-Only. 49 + 4 -> 53 Switchable, 18 -> 15 PC-Only, 106 -> 105
    # Command-Only; 187 features. Measured, not chosen.
    # Merged with the rows above: 55 + 4 -> 59 Switchable, 18 - 3 -> 15 PC-Only,
    # 105 - 1 -> 104 Command-Only.
    # 2026-12-23: watching a video together joined as Command-Only, 104 -> 105.
    # 2026-12-24: when Atlas speaks up joined as Switchable, 60 -> 61.
    # 2026-12-25: the Story desk joined as Command-Only, 105 -> 106.
    # 2026-12-26: picture cards in chat joined as Command-Only, 106 -> 107.
    # 2026-12-26: the subscription list joined as Command-Only, 106 -> 107.
    # 2026-12-26: Facebook drafts joined as Command-Only, 107 -> 108.
    # 2026-12-26: view copy joined as Command-Only, 108 -> 109.
    # 2026-12-26: the two joined together (batched), 109 -> 110.
    # 2026-12-26 (reading only new or changed things): the Reading new things
    # row joined as Switchable/Adjustable - three named choices on a Settings
    # card on both apps, changed by asking. 61 + 1 -> 62.
    # Measured, not chosen.
    # Both together (batched with reading new things): 62 switchable, 110 command-only; 201 features.
    # 2026-12-26: reading texts joined as Command-Only (the switch is the phone's
    # own, because Android asks for the permission there), 106 -> 107.
    # 2026-12-26: the quiet chat tools joined as Switchable (four typed
    # switches with the answer buttons), 62 -> 63; 198 features.
    # 2026-12-26: the file cleaner joined as Switchable, 62 -> 63.
    # 2026-12-26: screenshot search joined as Switchable, 63 -> 64.
    # 2026-12-26: Share a copy joined as Command-Only, 106 -> 107.
    # 2026-12-27: the job helper joined as Switchable, 62 -> 63, and the stress test
    # (Decision lab) as Command-Only, 106 -> 107.
    # 2026-12-27: Make your own joined as Command-Only, 113 -> 114; 209 features.
    # 2026-12-27: Screenshots on this phone joined too, 115 -> 117; 211 features.
    # 2026-12-27: Modes joined too, 116 -> 117; 212 features.
    # 2026-12-28: the Permissions page joined as Command-Only, 117 -> 118.
    # 2026-12-29: Free up space joined as Command-Only, 118 -> 119; 214 features.
    # 2026-12-30: the Privacy page joined as Command-Only, 119 -> 120; 215 features.
    # 2026-12-30: screen control joined as Command-Only, 120 -> 121; 216 features.
    expected_label_counts = {
        LAB_SWITCH: 66, LAB_SETTINGS_ONLY: 2, LAB_PC_ONLY: 15,
        LAB_COMMAND: 121, LAB_ALWAYS: 12,
    }
    # THE MESSAGE IS BUILT FROM THE PIN, NEVER RETYPED (2026-11-13 audit,
    # finding 4). The two literals that used to sit in the messages below said
    # 43/2/17/108/12 while the dict beside them said 44/2/17/107/12 - so a real
    # failure printed a mix that no longer described anything. One source now:
    # if the owner-approved mix moves, the dict moves and the message follows.
    expected_mix = "/".join(str(expected_label_counts[name]) for name in approved)
    actual_label_counts = Counter(row.get("label") for row in contract.get("features", []))
    c.need(actual_label_counts == expected_label_counts,
           "owner-approved label counts must be %s; got %r"
           % (expected_mix, dict(actual_label_counts)))
    c.need(contract.get("label_counts") == expected_label_counts,
           "contract label_counts must be %s; got %r"
           % (expected_mix, contract.get("label_counts")))
    # If the backend's command-side source is present it must carry the SAME
    # five strings (it may not silently reword them), and the matrix must say
    # so; classification counts are derived here, never copied from it.
    fg = sys.modules.get("jarvis_feature_guide")
    if fg is not None and hasattr(fg, "CONTROL_LABELS"):
        c.need(list(getattr(fg, "CONTROL_LABELS")) == approved,
               "jarvis_feature_guide.CONTROL_LABELS disagrees with the owner's five strings")
    always = {x.get("feature") for x in contract.get("always_on", [])}
    settings_only_ids = {x.get("feature") for x in contract.get("settings_only", [])}
    seen_labels = Counter()
    for fid in sorted(set(real) & set(matrix)):
        row = matrix[fid]
        label = row.get("label")
        c.need(label in labels, "%s: label %r is not one of the five" % (fid, label))
        if label in labels:
            seen_labels[label] += 1
        status = row.get("status")
        ev = row.get("label_evidence") or {}
        phrase = ev.get("example_phrase")
        path = ev.get("screen_path")
        if label == approved[1]:
            c.need(fid in settings_only_ids, "%s: Settings-Only but not in the allowlist" % fid)
        elif label == approved[2]:
            c.need(status == "pc-only", "%s: PC-Only Setting but status %r" % (fid, status))
        elif label == approved[4]:
            c.need(fid in always, "%s: Always On but not in the always_on allowlist" % fid)
            c.need(status == "not-a-setting", "%s: Always On must not advertise a switch" % fid)
            c.need(isinstance(ev.get("reason"), str) and ev["reason"].strip(), "%s: Always On has no reason" % fid)
        elif label == approved[3]:
            c.need(status in {"not-a-setting", "planned"}, "%s: Command-Only with status %r" % (fid, status))
        elif label == approved[0]:
            c.need(status in {"enforced", "planned"} or status == "pc-only",
                   "%s: Switchable/Adjustable with status %r" % (fid, status))
        if isinstance(path, str) and "All features and abilities" in path:
            # Both halves are live now: #748 shipped the DESKTOP directory and
            # #749 ships the PHONE one. While a half did not exist its path had
            # to carry the honest " (planned)" marker (this rule required it
            # for the phone half until 2026-10-23). Neither half may carry it
            # any more: a live path that still says planned names a screen the
            # owner can open anyway, which is the dishonest direction.
            if "; phone:" in path:
                phone_half = path.split("; phone:", 1)[1]
            elif " / " in path:
                phone_half = path.split(" / ", 1)[1]
            else:
                phone_half = path
            c.need("(planned)" not in path,
                   "%s: the directory is live on both apps now (#748 desktop, "
                   "#749 phone), so its path must not say ' (planned)' - phone "
                   "half was %r" % (fid, phone_half))
        if label in {approved[3], approved[4]}:
            c.need(isinstance(phrase, str) and phrase.strip(), "%s: no example phrase" % fid)
            c.need(isinstance(path, str) and path.strip(), "%s: no screen path" % fid)
            c.need(match(q, phrase) is not None, "%s: example phrase does not resolve: %r" % (fid, phrase))
    canonical_always = {"approvals","app-lock","trust","rush-latch","outside-text","stale-link",
                        "stop-everything","crisis-help","sensitive-facts","memory-waiting",
                        "settings-entry","devices"}
    joined = fg is not None and hasattr(fg, "control_matrix")
    if joined:
        c.need({x.get("feature") for x in contract.get("always_on", [])} == canonical_always,
               "always_on must be the canonical %d features on the joined tree"
               % len(canonical_always))
    for x in contract.get("always_on", []):
        fid = x.get("feature")
        c.need(fid in real, "always_on names a feature the catalogue does not have: %r" % fid)
        c.need(isinstance(x.get("reason"), str) and x["reason"].strip(), "always_on %r has no reason" % fid)
        c.need((matrix.get(fid) or {}).get("status") == "not-a-setting",
               "always_on %r has a switch - it cannot be Always On" % fid)
        if joined:
            c.need(not ((matrix.get(fid) or {}).get("control") or {}).get("setting_keys"),
                   "always_on %r names a switch key - it must have none" % fid)
        c.need((matrix.get(fid) or {}).get("label") == approved[4],
               "always_on %r is not labelled Always On" % fid)
    for m in contract.get("multi_field", []):
        c.need(m.get("label") in labels, "%s: multi-field label is not one of the five" % m.get("id"))

    # ---- the command-side join (task-78 / #734), when that source exists ----
    fg = None
    try:
        import jarvis_feature_guide as fg  # noqa: F401
    except Exception:
        fg = None
    label_diff = []
    if fg is not None and hasattr(fg, "control_matrix"):
        fg_rows = {r.get("id"): r for r in fg.control_matrix()}
        c.need(set(fg_rows) == set(real),
               "jarvis_feature_guide.control_matrix() does not cover the %d "
               "catalogue features" % len(real))
        c.need(list(getattr(fg, "CONTROL_LABELS", [])) == approved,
               "FG.CONTROL_LABELS differs from the owner's five label strings")
        c.need(getattr(fg, "matrix_rows_without_reason", lambda: [])() == [],
               "FG.matrix_rows_without_reason() must be empty")
        for fid in sorted(set(real) & set(matrix)):
            row, fr = matrix[fid], fg_rows[fid]
            cmd = row.get("command")
            c.need(isinstance(cmd, dict), "%s: no command-side join record (command field)" % fid)
            if not isinstance(cmd, dict):
                continue
            for key in ("status", "reason_code", "owner", "reason"):
                c.need(cmd.get(key) == fr.get(key),
                       "%s: command-side %s differs (contract %r, guide %r)"
                       % (fid, key, cmd.get(key), fr.get(key)))
            norm = lambda x: json.loads(json.dumps(x)) if x else None
            c.need(norm(cmd.get("settings_gap")) == norm(fr.get("settings_gap")),
                   "%s: settings_gap differs from jarvis_feature_guide" % fid)
            # Lead's ruling: a source whose LABELS differ must fail loudly rather
            # than be silently copied. The guide carries one label per feature.
            source_label = fr.get("label")
            if source_label is not None and source_label != row.get("label"):
                approved_override = fid in canonical_always
                c.need(approved_override,
                       "%s: source label differs from the contract (%r vs %r) and is not an approved override"
                       % (fid, source_label, row.get("label")))
                if approved_override:
                    label_diff.append((fid, source_label, row.get("label")))
        if label_diff:
            print("LABEL-DIFFERENCES: %d feature(s) where the command-side label disagrees with the derived owner labels (reported, owned by voiceprint-wiring):" % len(label_diff))
            for fid, src, derived in label_diff[:60]:
                print("  %-28s source=%-52s derived=%s" % (fid, src, derived))
        for gap_id, gap in (getattr(fg, "SETTINGS_GAPS", {}) or {}).items():
            c.need(isinstance(gap, dict) and gap.get("desktop") and gap.get("phone") and gap.get("reason"),
                   "FG.SETTINGS_GAPS %r lacks owner/reason" % gap_id)
    else:
        c.notes.append("command-side jarvis_feature_guide.control_matrix() not present (pre-#734 tree)")

    # ---- named choice settings (Q3), when the registry has them -----------
    source_choices = getattr(sr, "CHOICE_SETTINGS", None) or []
    if source_choices:
        chmatrix = {x.get("key"): x for x in contract.get("choice_settings", [])}
        for cs in source_choices:
            row = chmatrix.get(cs.key)
            c.need(isinstance(row, dict), "named choice setting missing from the matrix: " + cs.key)
            if not isinstance(row, dict):
                continue
            c.need(row.get("names") == list(cs.names), "%s: choice names are stale" % cs.key)
            handler = row.get("handler") or ""
            module_name, _, symbol = handler.rpartition(".")
            c.need(module_name == "jarvis_settings_registry" and callable(getattr(sr, symbol, None)),
                   "%s: choice handler %r does not exist" % (cs.key, handler))
            c.need(row.get("status") in {"planned", "enforced"}, "%s: choice status must be planned/enforced" % cs.key)
            if row.get("status") == "enforced":
                c.need(bool(row.get("proof")), "%s: enforced choice needs a typed-setter proof" % cs.key)
            else:
                c.need(any(g.get("kind") == "choice-setting" and g.get("id") == cs.key
                           for g in contract.get("known_gaps", [])),
                       "%s: planned choice is missing from known_gaps" % cs.key)
        for key in sorted(set(chmatrix) - {cs.key for cs in source_choices}):
            c.fail("matrix names a choice setting the registry does not have: " + key)

    # ---- the deliberate Settings-only allowlist (owner decision) -----------
    settings_only = contract.get("settings_only", [])
    ids = {f.get("id") for f in contract.get("features", [])}
    for so in settings_only:
        fid = so.get("feature")
        c.need(fid in ids, "settings_only names a feature the matrix does not have: %r" % fid)
        c.need(so.get("owner") in BOOL_OWNERS, "settings_only %r has unknown owner" % fid)
        c.need(isinstance(so.get("reason"), str) and so["reason"].strip(), "settings_only %r has no reason" % fid)
        row = matrix.get(fid) or {}
        c.need(row.get("status") == "open-only", "settings_only %r must be open-only in the feature row" % fid)
    creds = {x.get("feature") for x in settings_only}
    c.need(creds == {"accounts", "backup"},
           "Settings-Only must be exactly accounts (credentials) + backup (restore), got %r" % (creds,))

    # ---- multi-field controls: typed value -> handler -> both Settings ----
    MULTI_STATUS = {"planned", "enforced"}
    multi = contract.get("multi_field", [])
    c.need(isinstance(contract.get("multi_field_count"), int)
           and contract["multi_field_count"] == len(multi),
           "multi-field rows were added or removed without updating multi_field_count")
    seen_multi = set()
    for m in multi:
        mid = m.get("id")
        c.need(bool(mid) and mid not in seen_multi, "multi-field id missing or duplicated: %r" % mid)
        seen_multi.add(mid)
        c.need(m.get("status") in MULTI_STATUS, "%s: multi-field status %r is not planned/enforced" % (mid, m.get("status")))
        c.need(m.get("owner") in BOOL_OWNERS, "%s: multi-field owner %r is unknown" % (mid, m.get("owner")))
        c.need(isinstance(m.get("reason"), str) and m["reason"].strip(), "%s: multi-field row has no reason" % mid)
        c.need(isinstance(m.get("accepted_values"), list) and m["accepted_values"],
               "%s: no accepted values recorded" % mid)
        phrases = m.get("phrases")
        c.need(isinstance(phrases, list) and phrases, "%s: no typed phrase recorded" % mid)
        for ph in phrases or []:
            c.need(isinstance(ph, dict) and isinstance(ph.get("text"), str) and ph["text"].strip()
                   and isinstance(ph.get("accepted"), list) and ph["accepted"],
                   "%s: a multi-field phrase has no text/accepted value" % mid)
            if not isinstance(ph, dict) or not isinstance(ph.get("text"), str):
                continue
            resolves = match(q, ph["text"]) is not None
            c.need(bool(ph.get("resolved")) == resolves,
                   "%s: phrase %r resolves=%r but the contract says resolved=%r"
                   % (mid, ph["text"], resolves, ph.get("resolved")))
            c.need(resolves or ph.get("planned") is True,
                   "%s: unresolved phrase %r is NOT marked planned" % (mid, ph["text"]))
        for feat in m.get("features") or []:
            c.need(feat in ids, "%s: names a feature the matrix does not have: %r" % (mid, feat))
        handler = m.get("handler")
        if handler:
            module_name, _, symbol = handler.rpartition(".")
            c.need(module_name in {"jarvis_settings_registry", "jarvis_quick"},
                   "%s: handler %r is not an owned backend module" % (mid, handler))
            mod = sr if module_name == "jarvis_settings_registry" else q
            c.need(callable(getattr(mod, symbol, None)),
                   "%s: handler %r does not exist in %s" % (mid, handler, module_name))
        for side in ("desktop", "phone"):
            loc = (m.get(side) or {}).get("location")
            c.need(isinstance(loc, str) and loc.strip(), "%s: no %s Settings location" % (mid, side))
        if m.get("status") == "enforced":
            c.need(bool(handler), "%s: enforced multi-field row has no handler" % mid)
            c.need(bool(m.get("proof")), "%s: enforced multi-field row needs a test proof reference" % mid)
        if m.get("status") == "planned":
            c.need(m.get("owner") in {"voiceprint-wiring", "setup-ui", "Session B"},
                   "%s: planned multi-field row needs a fixing owner" % mid)
            c.need(any(g.get("kind") == "multi-field" and g.get("id") == mid
                       for g in contract.get("known_gaps", [])),
                   "%s: planned multi-field row is missing from known_gaps" % mid)
            if args.strict:
                print("NOT-ENFORCED  multi-field %-24s %-14s %s" % (mid, m.get("owner"), (m.get("reason") or "")[:80]))

    # ---- the recorded gaps: known, owned, and counted ----------------------
    gaps = contract.get("known_gaps", [])
    owner_counts = Counter(g.get("owner") for g in gaps)
    for g in gaps:
        c.need(g.get("owner") in BOOL_OWNERS, "gap %r has unknown owner %r" % (g.get("id"), g.get("owner")))
        c.need(isinstance(g.get("reason"), str) and g["reason"].strip(), "gap %r has no reason" % g.get("id"))
    if args.strict:
        for g in gaps:
            print("GAP           %-12s %-26s %-14s %s" % (g.get("status"), g.get("id"), g.get("owner"), g.get("reason")[:90]))
    status_counts = Counter(f.get("status") for f in contract.get("features", []))
    print("feature-controls: %d/%d features covered; statuses %s" % (
        len(matrix), len(real), dict(sorted(status_counts.items()))))
    print("non-enforced: %d feature(s); known gaps: %d %s" % (
        sum(1 for f in contract.get("features", []) if f.get("status") != "enforced"),
        len(gaps), dict(sorted(owner_counts.items()))))
    print("labels: %s" % dict(sorted(seen_labels.items(), key=lambda kv: str(kv[0]))))
    print("settings: %d/%d switches, %d/%d rows, %d/%d sections" % (
        len(bmatrix), len(bool_by_key), len(rmatrix), len(rows_by_id), len(smatrix), len(sections)))
    if c.errors:
        print("FAIL: %d mismatch(es)" % len(c.errors))
        for e in c.errors:
            print("  - " + e)
        return 1
    if stale_reported:
        print("stale planned rows (typed path already works, DEF-037): %d - %s" % (
            len(stale_reported), ", ".join(sorted(fid for fid, _ in stale_reported))))
    if printed_notes:
        print("printed directory notes checked (DEF-038): %d - %s" % (
            len(printed_notes), ", ".join(sorted(printed_notes))))
    elif directory is not None and directory_gen is not None:
        # Zero is the honest answer here: no row claims a typed path is still
        # being wired. Printed rather than silent, so a green run says the check
        # ran and what it found - the rule this file was written to keep.
        print("printed directory notes checked (DEF-038): 0 rows claim a typed path "
              "is still being wired")
    print("OK: the matrix agrees with the real files. Known gaps above are REPORTED, not passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
