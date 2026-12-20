"""Does every switch on the desktop Settings page have a row in the table?

    python3 test_settings_rows.py

WHY THIS EXISTS

`backend/jarvis_settings_registry.py`'s SETTINGS_ROWS is the one table behind
the desktop page's switch rows, the contract fixture both apps read, and the
phone's generated `SettingsCatalog.kt` (`tools/gen_settings_cases.py`). Three
other things already hold it in place:

  * `tools/gen_settings_cases.py --check` - the four generated files are what
    the table says, and every row on the page renders from it byte for byte;
  * `jarvis-desktop/tests/settings-catalogue.mjs` - the page, the fixture and
    the desktop catalogue agree, row order included;
  * `jarvis-client/.../SettingsCatalogTest.kt` - the phone's copy is the
    fixture.

All three read the SAME table, so all three agree with each other even when
the table itself is wrong. This file is the one that asks the question from
the other end: **is a switch on the page missing from the table?** Before it,
a toggle added by hand to `settings.html` - with no registry row, no fixture
entry and no catalogue entry - passed every guard in the repository, because
every guard started from the table.

WHAT IT CHECKS

  1. every `<label class="toggle">` on the page has a SETTINGS_ROWS row;
  2. ...and no SETTINGS_ROWS row names a toggle the page does not have;
  3. the page's own order IS the rows' `order` (row order was unprotected
     before this work);
  4. each row's `indent` is the page's real indentation - the number the
     generator needs to put the row back where it found it;
  5. the count is stated out loud, so a number that moves is noticed rather
     than absorbed. It is **31** (29 until the two Learning rows joined on
     2026-10-28, 28 until "Making pictures" was added on 2026-10-11, 26
     before "Click through to what is behind" on 2026-10-10), and it has been
     mis-reported as 19: a bare `<label class="toggle">` string match misses
     the rows that also carry a label id;
  6. every row's `setting` names a real BoolSetting, or is None. None is the
     normal case (13 of the 31): those rows have no spoken "adjust", and
     putting them in BOOL_SETTINGS would make the phrase match and the
     dispatch then fail - `jarvis_quick.py:2788` matches on that table and
     `:3703` dispatches on the same key. Eighteen desktop rows ARE the same
     switch as a spoken setting ("Making pictures" joined them on 2026-10-11:
     "turn on making pictures" and the row are one switch through one
     function, `set_pictures`; the two Learning rows joined on 2026-10-28 for
     the settings audit's G1).

WHAT IT DOES NOT CHECK

  It does not read the two apps' words: `settings-catalogue.mjs` and
  `SettingsCatalogTest.kt` do that. It does not prove the switches work - that
  needs the app running. And it does not check the ten rows whose visible
  words the PC sends at read time: for those the table holds a FALLBACK, and
  what the owner reads is decided on the PC.

Needs nothing from the owner's PC; runs anywhere, including CI.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

import jarvis_settings_registry as R  # noqa: E402

SETTINGS_HTML = REPO / "jarvis-desktop" / "src" / "settings.html"

#: The number of `<label class="toggle">` rows the page has. Stated rather
#: than computed so that a row quietly disappearing is a failure here rather
#: than a smaller number that every other check happily agrees with.
#:
#: 28 since "Making pictures" (the owner's decision of 2026-09-27; the
#: Pictures card, JARVIS-API section 129) joined the page on 2026-10-11. The
#: row and its fixture were added first and this number was left behind, which
#: is exactly what this constant is here to catch.
#: 29 since LM-1C (2026-10-18) gave the data and maths sandbox its own card
#: and its one switch - the row that makes the sandbox clickable on the PC.
#: 31 since the settings audit's G1 (2026-10-28) gave the two learning switches
#: their own Settings card - the only real switch features with no Settings row
#: on either app before that.
#: 32 since "Save facts even when Jarvis had to reword them" joined that card
#: (2026-11-02, option C1 of the memory-card research): one more toggle row,
#: one more spoken setting, both generated from SETTINGS_ROWS.
#: 33 since Wave B's "Personalize Jarvis" (2026-11-03) gave the setup reminder
#: its switch in Notification Preferences (`notif-setup`, Ruling Q4): one more
#: toggle row, one more spoken setting, both generated from SETTINGS_ROWS.
#: 34 since hands-free mode (2026-11-04, JARVIS-API section 191) added its one
#: switch (`hf-enabled`) to the sandbox's position: one more toggle row, one
#: more spoken setting, both generated from SETTINGS_ROWS. It adds NO phone row
#: - the phone's own hands-free row is the Android lane's separate change.
# 35 since 2026-12-03: "Hide Atlas from screen capture", one more bare toggle.
# 36 since 2026-12-04: "Floating progress box", one more bare toggle.
# 38 since 2026-12-14: "Keep the progress box on screen when nothing is
# running" and "Show the model servers' windows", two more bare toggles.
EXPECTED_ROWS = 38

#: The rows that are not settings switches, with the reason. These are in
#: SETTINGS_ROWS (so the page and the table still agree) but carry
#: `setting_row=False`.
NOT_SWITCHES = {
    "spd-accept": "the spending screen's hidden 'accept every column' control",
}

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def page_rows():
    """The page's toggle rows, in page order, as
    `(dom_id, indent, row_id)` - read the same way the generator reads them."""
    html = SETTINGS_HTML.read_text(encoding="utf-8")
    out = []
    for m in re.finditer(r'^([ \t]*)<label([^>]*\bclass="toggle[^"]*"[^>]*)>[ \t]*$',
                         html, re.M):
        indent = len(m.group(1))
        attrs = m.group(2)
        end = html.index("</label>", m.end())
        body = html[m.end():end]
        found = re.search(r'<input\b[^>]*\bid="([^"]+)"', body)
        row_id = re.search(r'\bid="([^"]+)"', attrs)
        out.append((found.group(1) if found else "", indent,
                    row_id.group(1) if row_id else ""))
    return out


def t_every_toggle_has_a_row():
    """The direction nothing else checked: the page may not grow a switch the
    table has never heard of."""
    page = page_rows()
    known = {r.dom_id for r in R.SETTINGS_ROWS}
    missing = [dom for dom, _, _ in page if dom not in known]
    check("every <label class=\"toggle\"> on the page has a SETTINGS_ROWS row",
          not missing,
          f"{missing} - add a SettingRow for each, then run "
          f"python3 tools/gen_settings_cases.py")


def t_no_row_without_a_toggle():
    """...and the table may not name a switch the page does not draw.

    The phone's three rows are the named exception: the phone has them and the
    desktop page does not, which is the whole point of `owner`."""
    page = {dom for dom, _, _ in page_rows()}
    extra = [r.dom_id for r in R.DESKTOP_ROWS if r.dom_id not in page]
    check("every desktop SETTINGS_ROWS row is a real toggle on the page",
          not extra, f"{extra} - the row was deleted from settings.html")
    phone = [r.dom_id for r in R.SETTINGS_ROWS if r.owner == "phone"]
    check("the phone's own rows are the only rows with no desktop toggle",
          sorted(phone) == ["phone-notify", "sandbox", "watch-notify"], phone)


def t_the_count_is_what_it_is():
    """The number, said out loud.

    It has been wrong twice: "19" (a bare-string match that misses the rows
    carrying a label id) and "12 PC-worded rows" (which counted
    `spd-accept`, whose span starts empty and is filled by a local constant).
    A test cannot know the right number by itself, so it pins the measured one
    and explains what to re-measure if it moves."""
    page = page_rows()
    check(f"the page has exactly {EXPECTED_ROWS} toggle rows",
          len(page) == EXPECTED_ROWS,
          f"found {len(page)} - if a switch was really added or removed, "
          f"re-count and update EXPECTED_ROWS and SETTINGS_ROWS together")
    bare = len(re.findall(r'^[ \t]*<label class="toggle">[ \t]*$',
                          SETTINGS_HTML.read_text(encoding="utf-8"), re.M))
    # 2026-11-03: the setup row carries a label id too, so 25 bare + 8 with id.
    # 2026-11-04: hands-free mode's `hf-enabled` is one more BARE toggle
    # (`<label class="toggle">` with no id), so 26 bare + 8 with id.
    # 2026-12-14: two more bare rows (the progress box's "keep on screen" and
    # the model servers' windows), so 30 bare + 8 with id.
    check("30 of them are bare `<label class=\"toggle\">`, 8 carry a label id",
          bare == 30 and len(page) - bare == 8,
          f"bare={bare}, with-id={len(page) - bare} - this is the trap that "
          f"produced the wrong '19'")
    check(f"all {EXPECTED_ROWS} desktop rows are described",
          len(R.DESKTOP_ROWS) == EXPECTED_ROWS, str(len(R.DESKTOP_ROWS)))
    check("the three phone rows are described too",
          len(R.SETTINGS_ROWS) == EXPECTED_ROWS + 3, str(len(R.SETTINGS_ROWS)))


def t_row_order_matches_the_page():
    """Row-level order was unprotected before this work: a switch that moved
    to another card, or two rows that swapped, were both silent."""
    page = [dom for dom, _, _ in page_rows()]
    want = [r.dom_id for r in sorted(R.DESKTOP_ROWS, key=lambda r: r.order)]
    check("the page's row order is the rows' own `order`", page == want,
          f"page: {page}\ntable: {want}")


def t_indent_matches_the_page():
    """The generator puts each row back at ITS depth - the rows are not all at
    one - so a recorded indent that is wrong silently re-indents the page."""
    page = {dom: indent for dom, indent, _ in page_rows()}
    wrong = [f"{r.dom_id}: table {r.indent}, page {page.get(r.dom_id)}"
             for r in R.DESKTOP_ROWS if page.get(r.dom_id) != r.indent]
    check("every row's recorded indent is the page's real indentation",
          not wrong, "; ".join(wrong))


def t_label_ids_match_the_page():
    """The eight label ids are how a module hides or relabels a whole row
    (`briefing-settings.js:115` and friends), and the six span ids are how the
    PC's own words are written in. Both are read off the page."""
    page = {dom: row_id for dom, _, row_id in page_rows()}
    wrong = [f"{r.dom_id}: table {r.row_id!r}, page {page.get(r.dom_id)!r}"
             for r in R.DESKTOP_ROWS if page.get(r.dom_id, "") != r.row_id]
    check("every row's <label> id is the page's own", not wrong, "; ".join(wrong))
    with_ids = sorted(r.dom_id for r in R.DESKTOP_ROWS if r.row_id)
    check("eight rows carry a <label> id", len(with_ids) == 8, str(with_ids))


def t_setting_links_are_real():
    """A row's `setting` must name a BoolSetting, or be None.

    None is the normal case and NOT a gap: `jarvis_quick.py:2788` matches a
    spoken phrase against `BOOL_SETTINGS`'s names and `:3703` dispatches on
    the same key, so a row added there without a working setter would match
    and then fail - a silent lie, and nothing checks that today."""
    keys = {b.key for b in R.BOOL_SETTINGS}
    bad = [f"{r.dom_id} -> {r.setting!r}" for r in R.SETTINGS_ROWS
           if r.setting and r.setting not in keys]
    check("every row's `setting` names a real BoolSetting", not bad, "; ".join(bad))
    linked = sorted(r.dom_id for r in R.DESKTOP_ROWS if r.setting)
    check("twenty-two desktop rows are the same switch as a spoken setting",
          len(linked) == 22, f"{linked} - if this grew, the row was given a setter")
    # TWENTY-TWO SINCE 2026-11-04: `hf-enabled` (hands-free mode) joined the
    # linked rows with its own spoken setting, `handsfree`, so the switch can be
    # flipped by talking as well as by tapping.
    # TWENTY SINCE 2026-11-02: `learning-paraphrase` joined the linked
    # rows with its own spoken setting, `learn_paraphrase`.
    # NINETEEN SINCE 2026-11-01: `voice-one-moment` ("Say \"One moment\" if I'm
    # kept waiting") became a real switch, `one_moment`, on the owner's own ask
    # ("...includimg no longer saying one moment while it comprehends or
    # calculates something"). Its setter calls jarvis_voice_flow's own
    # `request_one_moment`, and the value both apps obey
    # (`flow.moment.enabled`) is read from it. It LEFT `NOT_BY_ASKING` at the
    # same time, which is what `t_the_deliberate_open_only_switches_stay_
    # unreachable` in test_settings_registry.py now checks for the remaining
    # nine.
    # The spoken settings with no desktop toggle. Two have no switch row at
    # all on this page (one is a row inside "What asks first", one is the
    # 30B coder's own opt-in), two are the phone's own, and the rest are
    # hand-written cards rather than generated toggle rows. `big_coder` joined
    # them on 2026-10-11. `sandbox_exec` was one of these from LM-1 until
    # LM-1C (2026-10-18) gave it the real card and row - so it is linked now.
    # `media_index` joined on 2026-10-19 (F5 S2): the owner chose readable
    # transcript text kept ON by default; its desktop Settings card is a
    # hand-written panel (disclosure, switch, one Delete) drawn from its own
    # route rather than a generated toggle row, and the phone has no card yet
    # (ARCHITECTURE section 8 records that follow-up). The universal-control pass
    # (2026-10-22) added eight switches with no toggle row of their own (chat
    # history, Write like me, three big-model switches, the second card's
    # combined mode and two suggestion switches). `background_learning` and
    # `learn_sensitive_topics` LEFT this list on 2026-10-28, when the settings
    # audit's G1 gave them the `learning` card and its two rows - they are
    # linked above now. `antislop` joined on the same day: its desktop control
    # is the bespoke card in "How Jarvis talks", not a generated toggle row, so
    # the list was fourteen. `jarvis_calendar` joined on 2026-10-29 for the same
    # reason (typed switch built with the store; the Settings card is the UI
    # slice), so it is fifteen. `voice_check_locked` joined on 2026-11-03: the
    # typed switch and the phone's Voice card are built, and no desktop
    # SETTINGS_ROWS row exists yet, so it is sixteen. `wifi_auto_reconnect`
    # joined on 2026-11-08 (ruling Q4): its desktop control is the Wi-Fi
    # feature's own card plus the settings registry row, not a generated
    # toggle row, so it is seventeen. `price_radar` joined on 2026-11-27: the
    # typed switch is real, but neither app draws a Settings control for it yet
    # (the contract records that gap with owner setup-ui), so it is eighteen.
    orphans = sorted(keys - {r.setting for r in R.DESKTOP_ROWS if r.setting})
    check("...and the BoolSettings with no desktop row are the known thirty-three (chat_fullness_line joined 2026-12-13: both apps draw it in the A new conversation starts after card from the PC's own answer, not a generated toggle row; routines_enabled joined 2026-12-13: the Routines card draws its switch from the PC's own answer, not a generated toggle row; search everywhere's four places joined 2026-12-13: their desktop control is the Search everywhere card, drawn from the PC's own list; checkin_list joined 2026-12-12: its desktop control is the check-in card's own Turn on button, because turning it on only asks; the coaching pause joined 2026-12-12: its control in both apps is a Pause button with a length and a Turn-coaching-back-on button, not a generated toggle row; call recording's three joined 2026-12-12: their control is the Call notes card on both apps, not a generated toggle row; the two chat-tidy suggestion switches joined 2026-12-15, typed switch real, no Settings control yet; hands_off_enabled joined 2026-12-19: the PC's Hands off card draws its switch from the PC's answer; switch every time joined 2026-12-14: its desktop and phone control is the Limits screen's [model_pick] row, not a generated toggle row; the full tool list switch and gap_watch joined 2026-12-13: full_tool_list's control is the Limits screen's row, gap_watch's is the generated Limits row; the pull request worker joined 2026-12-15, typed switch real, no Settings control yet; the five smart memory switches joined 2026-12-13: their desktop control is the Smart memory block's own card, not a generated toggle row; the vault organizer and the three timeline sources joined 2026-12-11, typed switch real, no Settings control yet; product_check joined 2026-12-03 like price_radar: the typed switch is real, no Settings control yet; talk_to_type joined 2026-12-02: its desktop control is the Talk-to-type choice box, not a generated toggle row)",
          orphans == ["antislop", "big_coder", "big_model",
                      "big_model_deep_questions", "big_model_wiki", "call_recording",
                      "call_recording_consent", "call_recording_keep_audio",
                      "chat_continue_suggestions", "chat_fullness_line", "chat_history", "chat_tidy_weekly",
                      "checkin_list", "coaching_paused", "fade_unused", "full_tool_list", "gap_watch", "hands_off_enabled", "jarvis_calendar", "lights_without_card",
                      "live_wake_alone_starts",
                      "media_index",
                      "merge_repeats", "model_switch_every_time", "phone_notifications", "pr_worker", "price_radar",
                      "product_check", "quiet_recall", "routines_enabled", "search_everywhere_chats",
                      "search_everywhere_facts", "search_everywhere_files",
                      "search_everywhere_notes", "second_card_combined",
                      "second_card_suggest_correction", "second_card_suggest_struggle",
                      "skip_questions", "smartwatch_notifications", "talk_to_type", "timeline_chats",
                      "timeline_habits", "timeline_mood", "vault_organizer",
                      "voice_check_locked", "wifi_auto_reconnect", "worth_cards",
                      "write_like_me"], str(orphans))
    phone_linked = sorted(r.setting for r in R.SETTINGS_ROWS
                          if r.owner == "phone" and r.setting)
    check("the three phone rows name the three phone-side spoken settings",
          phone_linked == ["phone_notifications", "sandbox_exec",
                           "smartwatch_notifications"], str(phone_linked))


def t_not_switches_are_the_known_one():
    """`spd-accept` looks exactly like a settings toggle and is not one: it is
    the spending screen's hidden accept-all control, filled in at runtime."""
    not_setting = sorted(r.dom_id for r in R.SETTINGS_ROWS if not r.setting_row)
    check("exactly one row is flagged as not being a setting",
          not_setting == sorted(NOT_SWITCHES), str(not_setting))
    for dom, why in NOT_SWITCHES.items():
        row = R.setting_row(dom)
        check(f"{dom} is still the row described as {why!r}",
              row is not None and row.hidden and not row.setting_row,
              f"hidden={getattr(row, 'hidden', None)} "
              f"setting_row={getattr(row, 'setting_row', None)}")


def t_fallback_rows_are_the_known_eleven():
    """Eleven rows get their visible words from the PC at read time, so the
    words in the table are a FALLBACK. The list is a claim about the desktop
    JavaScript, so it is pinned here and explained."""
    want = ["sky-show", "voice-one-moment", "voice-heard-sound", "mn-humor",
            "coach-enabled", "sec-app-lock", "sec-private", "cv-face-switch",
            "ws-enabled", "ws-ask", "hf-enabled"]
    got = sorted(r.dom_id for r in R.DESKTOP_ROWS if r.fallback)
    check("eleven rows are marked as PC-worded, and they are the right eleven",
          got == sorted(want), f"{got}\nexpected {sorted(want)}")
    check("spd-accept is NOT one of them (its words are a local constant)",
          not R.setting_row("spd-accept").fallback)
    check("cv-better-switch is NOT one of them (nothing rewrites its detail)",
          not R.setting_row("cv-better-switch").fallback)


def t_bool_settings_is_the_measured_thirteen():
    """The spoken table, pinned.

    Thirteen since 2026-10-11, when TWO names joined it on the same day from
    two different branches, and both are GAINS this check must keep:

      * "Making pictures" (`pictures`) - the row on the Pictures card and the
        spoken "turn on making pictures" are one switch through one function,
        `set_pictures`, so the two tables overlap by seven rows rather than six.
      * the 30B coder's opt-in (`big_coder`) - the row the big-coder mode
        turns on, which the spoken table answers for too.

    Twenty-one since 2026-10-13, when EIGHT names joined it (the settings a
    chat turn could not reach before - the audit in
    `.dsh-scratch/settings-reachability-audit.md`): the five notification
    switches, humour, "Voice follows the face" and the better voice. Every one
    already had a route and a tier; the change adds the PHRASE and nothing
    else, and each setter calls the same function the Settings screen calls.
    They raise the rows they are the same switch as from seven to fifteen,
    and the two Learning rows took that to eighteen on 2026-10-28 (the
    settings audit's G1) - this text is only the history of the number.
    which this file's other check states.

    Twenty-two since 2026-10-18 (LM-1): `sandbox_exec`, the data and maths
    sandbox - a spoken switch with a real approval card. LM-1C gave it a real
    clickable card and row on both apps, so it is now one of the linked rows
    above rather than an orphan.

    Twenty-three since 2026-10-19 (F5 S2): `media_index`, "searchable
    recordings and videos". The owner chose to keep READABLE transcript text
    and to ship the switch ON; OFF is instant and turning it back on is one
    normal approval card. It has no generated toggle row (its desktop Settings
    card is the hand-written panel that draws the disclosure, the switch and
    the one Delete from its route), so it is one of the orphans above rather
    than a linked row; the phone has no card yet, recorded in ARCHITECTURE
    section 8.

    Neither is a row added "beside" the spoken table: each is a switch the
    owner can say out loud, which is what this table is. The growth is argued
    where each lives - the BoolSetting's own comment and the setter's docstring
    say why neither direction raises a card - and `jarvis_quick.py` matches the
    phrase and dispatches on the same key, so both phrases really work. Any
    further growth has to be argued the same way.

    Thirty-two since 2026-10-28: `antislop`, the Anti-Slop filter. A cardless
    preference in both directions (it changes the words Jarvis writes, opens no
    network door and loosens no gate), so it is one of the orphans above rather
    than a linked row: its desktop control is the bespoke card in "How Jarvis
    talks" (master switch, three scopes, the During/After choice, the Delivery
    Gate and three dials), not one of the generated `<label class="toggle">`
    rows this file counts. Its `section` is "manner", so "open how jarvis
    talks" lands on the card that draws it.

    Thirty-five since 2026-11-02: `learn_paraphrase`, "Save facts even when
    Jarvis had to reword them". One of the twenty linked rows above, because
    `learning-paraphrase` was added to the page with its setter.

    Thirty-three since 2026-10-29: `jarvis_calendar`, the Jarvis-owned local
    calendar's switch. Cardless either way, ON by default, OFF keeps every
    event; an orphan above too, because the Calendar Settings card that will
    draw it is the UI slice's.

    Thirty-four since 2026-11-01: `one_moment`, "Say \"One moment\" if I'm kept
    waiting". Cardless either way (one cosmetic sentence in Jarvis's own
    voice), and NOT an orphan: it is one of the nineteen linked rows above,
    because `voice-one-moment` already existed on the page - only the setter
    was missing. Its `section` is None, like antislop's, because that field
    says which FEATURE a switch belongs to and the "voice" card is the wake
    word's; its own comment says so.

    Thirty-six since 2026-11-03: `pc_setup_notification`, Wave B's
    "Personalize Jarvis" reminder. It is one of the twenty-two linked rows
    above, because `notif-setup` joined the page with its setter - the same
    shape as the other five PC-notification switches.

    Thirty-seven since 2026-11-03: `voice_check_locked`, "Check my voice when my
    phone is locked" (the owner's ask; the rule is jarvis_live's one function).
    ONE OF THE ORPHANS ABOVE, said plainly rather than hidden: no desktop
    SETTINGS_ROWS row draws it yet - the desktop's half was not part of this
    lane - while the typed phrases and the phone's Voice switch are real.
    `section` is None for one_moment's reason: the "voice" card belongs to the
    wake-word feature.

    Thirty-eight since 2026-11-04: `handsfree`, the spoken name for the
    hands-free switch behind `hf-enabled` (jarvis_handsfree.py, JARVIS-API
    section 191).

    Thirty-nine since 2026-11-08: `wifi_auto_reconnect`, the auto Wi-Fi
    reconnect (ruling Q4). ONE OF THE ORPHANS ABOVE, said plainly: its desktop
    control is the Wi-Fi feature's own card, not a generated toggle row, while
    the chat phrases, the Live path and the phone contract are real.
    """
    check("BOOL_SETTINGS holds its seventy spoken settings (sixteen more when the twelve settings pull requests merged together, 2026-12-20; vault_organizer and the three timeline sources joined 2026-12-11; the five smart memory switches, full_tool_list and gap_watch 2026-12-13; pr_worker joined 2026-12-15; model_switch_every_time 2026-12-14)",
          len(R.BOOL_SETTINGS) == 70, str(len(R.BOOL_SETTINGS)))


def main() -> int:
    for fn in (t_every_toggle_has_a_row, t_no_row_without_a_toggle,
               t_the_count_is_what_it_is, t_row_order_matches_the_page,
               t_indent_matches_the_page, t_label_ids_match_the_page,
               t_setting_links_are_real, t_not_switches_are_the_known_one,
               t_fallback_rows_are_the_known_eleven, t_bool_settings_is_the_measured_thirteen):
        fn()
    print()
    if FAILED:
        print(f"{len(FAILED)} FAILED, {len(PASSED)} passed")
        for name in FAILED:
            print(f"  - {name}")
        return 1
    print(f"all {len(PASSED)} checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())

