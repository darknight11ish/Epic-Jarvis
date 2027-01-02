"""jarvis_asks_first.py - "What asks first": every action Atlas can take and
whether it asks you first, in plain words; "make stricter" switches; on the
PC only, loosening a short safe list; the "lights, plugs and fans without a
card" setting; and, on the PC only, offering a reading tool to the AI model
at all.

NEW MODULE, shipped whole. asks-first.patch adds the routes (jarvis_hud.py)
and the gate's words for the loosening card (jarvis_gate.py). Both apps show
the page: the desktop in Settings, "What asks first"; the phone on Mind.
docs/JARVIS-API.md section 32; backend/README.md "What asks first".

THE OWNER'S DECISIONS (2026-09-26, after the approvals audit,
docs/APPROVALS-AUDIT-2026-09-26.md; CLAUDE.md)
  * A "What asks first" page in both apps lists every action and whether it
    asks, in plain words, with "make stricter" switches. On the PC only,
    the owner may also loosen a short safe list - one card plus Windows
    Hello per change. Nothing outside that list can be loosened from an app.
  * Lights, plugs and fans: a setting, off by default, lets Atlas switch
    devices the owner names without a card. Turning it on raises a card;
    turning it off is immediate. Never after outside text in the turn.
    Locks, doors, alarms and covers always keep a card of their own.

OFFERING A READING TOOL TO THE AI MODEL AT ALL (2026-09-27, the owner's
answer to the ease-of-use audit, docs/OWNER-QUESTIONS-2026-09-27.md; CLAUDE.md;
extended 2026-11-10)
  * "Reading tools (calendar, email, notes, home status) can be switched on
    from the PC app, each with a card plus Windows Hello; other tools stay
    in the settings file." A DIFFERENT thing from loosening, above: loosening
    changes whether an offered tool asks first ([autonomy.tiers]); this
    changes whether the model is offered the tool AT ALL ([tools].enabled -
    jarvis_agent.offered_tools() only offers a tool named there).
  * SINCE 2026-11-04 every tool the AI can be offered has its own switch, one
    card at a time (ENABLE_TOOL_ACTION, "enable_reading_tool"), and the card
    NAMES that one tool.
  * The owner's ruling of 2026-11-10: "LET THE PHONE APPROVE TOOL SWITCHES
    TOO." The card is requested from the PC (the phone's page is read-only),
    and it is a RISKY card, not a PC-only one: on the PC it asks Windows Hello,
    and on the phone it needs that phone's own signed approval (a fingerprint
    or PIN) - a phone with no approval key is refused and offered turning
    signing on. Denying works from anywhere. Turning a tool OFF removes it
    from [tools].enabled at once, from either app, never a card - it only
    narrows what the model may do. Each USE of an offered tool still has its
    own "Ask me first" decision; this card approves no use.
  * Every other tool (github_search, send_email, home_control, browser_control,
    ...) stays file-only: it can only be added to [tools].enabled by hand
    (jarvis_reach.py's rows for them say so plainly).

THE TWO CARDS HERE MUST NOT NAME A FILE THE GATE PROTECTS (fixed 2026-10-10)
The loosening card (LOOSEN_ACTION, `loosen_card()`) and the reading-tool card
(ENABLE_TOOL_ACTION, `tool_enable_card()`) are both handed to
`jarvis_gate.check()` AS THE PROMPT. The gate's first rule, before it ever
looks at the tier table, searches that prompt and the `detail` beside it for
the names in its own `_PROTECTED` list (jarvis-framework.toml, jarvis_gate.py,
jarvis_hud.py and six more); a prompt that names one is refused at tier
"never", so NO CARD IS EVER RAISED - for anybody, on any device, with no
Windows Hello prompt and nothing the owner could do about it.

Both cards used to say "one line of your settings file on this PC
(jarvis-framework.toml)". The owner's own audit log holds 21 pairs of
`gate.refused_protected` lines naming a 21-character file for each of the two
actions (2026-10-03 to 2026-10-10), each followed by that card's own
`{"outcome": "refused"}`. So loosening anything from the app, and offering a
reading tool to the model, had never once worked - which is the whole point of
this module. They now say "one line of your settings file on this PC", which
means the same thing and is plainer; the exact `<action> = "<tier>"` line, or
the exact tool name added to [tools].enabled, is still shown, so the decision
the owner is making is unchanged. backend/test_asks_first.py holds both cards
(and the detail beside them) against the gate's own `_PROTECTED` list, read
out of `jarvis-backend/jarvis_gate.py` with `ast` - never imported, never a
hardcoded copy that could drift. `jarvis_backup.restore_card()` had the same
bug with jarvis_hud.py and was fixed first.

WHAT THE PAGE READS
The same things the gate reads: each action's tier in [autonomy.tiers] of
jarvis-framework.toml (jarvis_framework.action_tier - a missing line is
`unknown_action_tier`, "ask"), the tools jarvis_agent.py only ever runs on
a person's yes (NEEDS_A_PERSON), and the actions whose own module refuses
anything but "ask" (MUST_ASK below). Titles are the approval cards' own
words (jarvis_card_words.TITLES), so a row says what its card says.

MAKING SOMETHING STRICTER - immediate, no card, from either app
For an action on SWITCHABLE only (below): its line becomes "ask". It only
makes Atlas ask more, like every "turn off" switch in both apps. It also
withdraws a waiting card that would loosen the same action.

LOOSENING - the PC only, ONE card plus Windows Hello, SWITCHABLE only
Its line goes back to the tier this repository ships for it (LOOSE). The
backend refuses it - not only the apps:
  * for any action not on SWITCHABLE (403), which never holds anything in
    NEEDS_A_PERSON or HARD_LIMITS (the tests check the two never meet);
  * from any device but this PC (403, jarvis_owner_check.from_this_pc -
    loopback, the PC's own addresses, or anything that cannot be placed);
  * when this backend cannot ask Windows Hello itself (owner-check.patch
    not armed: 503) - the card must meet Windows Hello, and without the
    backend's own check a program holding the token could approve it;
  * unless LOOSEN_ACTION's tier is "ask" (a line cannot be the owner's yes).
The card is action LOOSEN_ACTION. jarvis_owner_check.PC_ONLY_ACTIONS makes
its approval need Windows Hello whatever its risk says, and refuses it from
any other device, so a phone (or anything pretending to be one) cannot
approve it. Only "approved" from a person writes the line (the stamp and
the gate's outcome - never `allowed` alone).

THE SHORT SAFE LIST, AND WHAT IS LEFT OFF IT
SWITCHABLE = reading your own calendar, email, notes, home status and files,
the four note writes (Obsidian daily note, Logseq journal, a new Joplin note,
a new Logseq page), and the power mode. Each acts only on the owner's own
things on this PC - the power mode is Atlas's own state, changed on this PC
and undone by one tap in either app. After outside text a note still waits
for a yes (write_notes_after_outside_text, which is not on the list, and see
NOTE_ROW for the one note write that rule does not name), and a read still
marks the chat as having read outside text.
The list grew on 2026-10-08, after an audit found seven rows running without
asking and switchable nowhere. Five of the seven are on it now (the file
reads, the two page reads, the Logseq page write and the power mode). The
other two are NOT here, said plainly:
  * browse_model_catalog is a way out of this PC (docs/ARCHITECTURE.md
    section 4; LOCKDOWN_ACTIONS), and nothing that leaves the PC may be
    loosened from an app - the only ways out on this list are the owner's own
    account reads, which test_lockdown.py pins. Its row keeps NOTE_FILE, "only
    your settings file changes this one", which is where it belongs.
  * rollback_model is the UNDO for a model switch and never waits on purpose:
    a revert that waits for permission arrives too late to be a revert
    (rebuilt/jarvis-framework.toml), and jarvis_tripwire.py's "keep the
    previous model" rolls back with no approval at all. A switch here would
    let the owner break the recovery from a model that broke on the swap.
The wiki was on the owner's list, and is NOT here, said plainly: since the
security audit (L1) jarvis_wiki.py writes the wiki only on a person's yes
whatever wiki_update's tier says, so a looser line would switch "Add to
wiki" off, not stop it asking. Its row says so.

WRITING THE SETTINGS FILE (set_tier)
Only the one `<action> = "<tier>"` line under [autonomy.tiers] changes - its
value, nothing else - or, when the file has no line for it, one new line is
added after the table's last line. Every other byte (comments, spacing,
line endings, a byte-order mark) is kept. The new text is parsed before it
is written, and it must parse to exactly the old settings with that one
tier changed, or nothing is written. Written to a temporary file beside it
and moved into place in one step (os.replace), so the file is never half
written. An unusual file (the table written some other way, the key twice,
not UTF-8) is refused with a sentence saying to edit it by hand.

THE LIGHTS SETTING ("Lights, plugs and fans without a card")
Off by default. The shape of every setting that trusts more
(jarvis_briefing.py SENDERS, jarvis_auto_learn.py): OFF is immediate and
withdraws a waiting ON card; ON is ONE card, action `change_own_config`,
tier "ask" only. Kept in `asks_first.json` in the Atlas settings folder:
{"lights": bool, "changed": epoch}. No file: off. A damaged file: off.
jarvis_agent.py asks lights_without_card() before it puts a home_control
call to the gate - see that function for every condition.

LOCKDOWN (2026-09-28, the owner's choice of the research audit's idea 10;
docs/JARVIS-API.md section 75)
One tap makes every way out of this PC (docs/ARCHITECTURE.md section 4) ask
first, or stop. It is not a second mechanism: it is this page's own
"stricter", for every way out at once, and its own "looser" to undo it.
  * ON: at once, no card, from either app (and by voice) - it only makes
    Atlas ask more. POST /api/asks_first/tier {"action": "lockdown",
    "ask": true}, the route every "Ask me first" switch already uses.
  * OFF: {"action": "lockdown", "ask": false} - the PC only, ONE card of the
    loosening action itself (LOOSEN_ACTION, so jarvis_owner_check.
    PC_ONLY_ACTIONS makes it need Windows Hello and refuses it from any other
    device) - the same path as loosening one action. The phone can turn
    Lockdown on, never off.
  * HOW IT BITES: lockdown_tier() below - rebuilt/jarvis_framework.
    action_tier() asks it on every lookup, so every module and the gate see
    "ask" for a way out (LOCKDOWN_ACTIONS) whose line says "auto" or
    "notify". A chat tool then asks with a card; anything that runs by
    itself - a "tell me when" look, a news feed, the briefing's calendar and
    email - accepts only "auto" and so STOPS until Lockdown is off. Nothing
    in jarvis-framework.toml is written: turning it off puts back exactly
    what the file says. What the tier table cannot reach is switched here
    or beside it: a web search always asks (jarvis_agent.
    web_search_card_lines), no cloud AI model is offered (rebuilt/
    jarvis_router.choose, gate "lockdown"), "Lights, plugs and fans without
    a card" is off (lights_without_card), a plug-in program asks at every
    start (jarvis_mcp), a "tell me when" on a web search stops
    (jarvis_tellme.readiness), and checking for tool updates asks again
    (jarvis_tool_updates). Loosening anything, or turning the lights
    setting on, is refused while it is on.
  * KEPT in lockdown.json in the Atlas settings folder: {"on": bool,
    "changed": epoch}. No file: off. A file that cannot be read, or holds
    anything else: ON (fails closed), and the page says why.

Standard library only. Nothing here opens a socket.
"""
from __future__ import annotations

import json
import os
import re
import stat
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Callable, Optional

import jarvis_safe_file as SF

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

try:
    import tomllib as _toml
except ModuleNotFoundError:  # pragma: no cover - Python before 3.11
    try:
        import tomli as _toml  # type: ignore
    except ModuleNotFoundError:
        _toml = None  # type: ignore

PATH = "/api/asks_first"

# ---------------------------------------------------------------------------
# The words both apps show
# ---------------------------------------------------------------------------

TITLE = "What asks first"
DETAIL = ("Everything Atlas can do that might need your OK, and whether it asks you first. "
          "The PC writes this list from its own settings - the AI model does not write it. "
          "\"Ask me first\" makes one ask every time, at once, from either app. Letting one "
          "go ahead without asking is only for the short list below, only on the PC, and "
          "takes an approval card and Windows Hello.")
MISSING = ("Your PC's Atlas cannot show what asks first yet - run apply-patches.ps1 on the "
           "PC.")
SWITCH_LABEL = "Ask me first"
PHONE_LOOSEN = ("To let this go ahead without asking, use the PC: Settings, What asks first. "
                "It takes an approval card and Windows Hello.")
WAITING = "Waiting for your yes on the approval card, and Windows Hello, on your PC."

#: How each tier is said.
SAYS = {
    "auto": "Does it without asking",
    "notify": "Does it, then tells you",
    "ask": "Asks you first, every time",
    "never": "Never allowed: switched off in your PC's settings file.",
}
#: An action that only ever runs on a person's yes, set looser in the file.
SAYS_REFUSED = "Refused - it only runs on your yes, so its line must say \"ask\""
#: The fixed rows (no tier: decided in the code, by the owner).
SAYS_NO_CARD = "Does it without asking"

#: The notes under a row.
NOTE_ALWAYS = "Always asks. This cannot be changed from an app."
#: The note under a row that cannot be made stricter with a switch and that no
#: app screen changes. IT MAY NOT SAY "THE APP CANNOT CHANGE THIS AT ALL"
#: (corrected 2026-10-09). It used to read "This can only be changed in your
#: PC's settings file (jarvis-framework.toml), not in the app." - and the page
#: says that under three rows that ARE changed in an app, each with ONE approval
#: card: raising one of the limits (`raise_a_limit`), raising the interruption
#: budget (`raise_attention_budget`, whose own row says so), and LOWERING the
#: voice check's bar (`lower_the_voice_check_bar`, the one limit whose loosening
#: goes down). So the sentence named the wrong place for the very changes the
#: owner makes from a Settings screen. What is true of every row it sits under is
#: narrower, and is what it now says. What IS true of every row it sits under,
#: and so the only thing it may claim: there is no "Ask me first" switch here,
#: and LOOSENING it cannot be done from a switch at all - it is a hand edit of
#: the settings file. The three rows changed from a Settings card raise their
#: own ONE approval card to do it, and that card is the card, not this line.
NOTE_FILE = ("There is no switch for this one: going looser is only possible by hand in your "
             "PC's settings file (jarvis-framework.toml).")

#: The note under a row whose action the gate has no risk line for (Gemini's
#: ruling Q2, 2026-10-30). It is the same rule the gate itself enforces: an
#: unclassified action is given the worst case and is forced to "ask", so no
#: switch, no app and no settings file may loosen it.
NOTE_NOT_CLASSIFIED = ("Atlas has not written down what this action can do, so it always "
                       "asks you first. No switch can loosen it until somebody adds its own "
                       "line to the gate's risk table.")

#: What the app answers when somebody asks to loosen one anyway. Plain words,
#: and it says the file was not touched, because it was not.
NOT_CLASSIFIED = ("This action is not classified yet, so it always asks you first, and nothing "
                  "was changed. Only a person, adding its line to the gate's own risk table, "
                  "can let it stop asking.")
NOTE_WIKI = ("Always asks: the wiki is written only on your yes (security audit), so it "
             "cannot be loosened - a looser line would switch \"Add to wiki\" off.")
#: "Check for tool updates" (2026-09-27, the owner's own request): a card
#: only the very first time it is ever run, never again after that - unlike
#: everything else in MUST_ASK, which really does ask every time.
SAYS_ONCE = "Asks the first time only, then never again"
NOTE_TOOL_UPDATES = ("Checking is read-only - it only reports, never installs anything. It "
                     "asks once, the first time you ever press the button; after that one "
                     "yes it never asks again, and this cannot be changed from an app.")
#: "Forget a time frame" (jarvis_forget_range.py, the owner's decision of
#: 2026-09-28): one card for the whole list, then 10 minutes to undo.
NOTE_FORGET_RANGE = ("Always asks, with ONE card giving the count and the days - every title "
                     "and date stays on the screen you ticked - approved by tapping, never by "
                     "voice. For 10 minutes afterwards, Undo puts it all back. This cannot be "
                     "changed from an app.")
NOTE_SUPPORT = ("Always asks: one card lists every detail Atlas may give in that chat. "
                "This cannot be changed from an app.")
NOTE_SUPPORT_OFFER = ("Always asks, one card per offer, showing the exact reply - nothing is "
                      "accepted without it. This cannot be changed from an app.")
NOTE_READ = ("Asking first also leaves it out of the morning briefing and \"tell me when\", "
             "which cannot stop to ask.")
NOTE_NOTE = "After Atlas has read outside text in a chat, a note still waits for your yes."
#: One line for a row the list grew by on 2026-10-08, used for the row AND for
#: the loosening card's last line (the same string twice, exactly as the three
#: note writes already do with NOTE_NOTE). NOTE_READ and NOTE_NOTE above were
#: written for the reads and the note writes that were on the list first, and
#: say the wrong thing on a file read, a Logseq page or the power mode.
#: A row's own note for an action that is NOT one of the switchable (LOOSE)
#: writes above and is not in MUST_ASK: the default is NOTE_FILE, which speaks
#: only about "no app switch". The organizer needs the other three promises
#: said too - the vault it touches, ONE card, and Undo.
#: Under a GitHub ACTION row (2026-11-10, the owner's ruling: never tell him
#: "there is no switch for this one" about a GitHub ability). The tool switches
#: DO exist now - one per ability plus the master group switch - so the note
#: names them and where they are, and keeps the one thing that is really true
#: for this row: its TIER is the ask-first decision, and loosening that is a
#: hand edit of the settings file.
NOTE_GITHUB_TOOL = ("One of the GitHub tools in the master switch's group. The AI model is offered it by its own "
                    "switch, and by the master switch that offers all twenty at once, in Settings, "
                    "What asks first, under \"Let the AI use this\" in \"Atlas's own tools\". "
                    "This line only decides whether each use asks you first; going looser "
                    "here is only possible by hand in your PC's settings file "
                    "(jarvis-framework.toml).")
#: Under one of the four abilities added to the page on 2026-11-11 (the library
#: search's own two actions and the two local review gates). All four ride the
#: GitHub master switch and all four ship "auto" (card-free), so the shared
#: "There is no switch for this one" note would be false about them, and
#: NOTE_GITHUB_TOOL's group sentence does not fit either (the search tool's own
#: switch sits in "Safety and sharing", the review gates in "Everyday
#: helpers"). Says only what is true for every one of the four.
NOTE_OFFERED_TOOL = ("It is card-free by default: the row says whether each use asks you first, and no card "
                     "stands in front of it. Whether the AI model is offered the ability at all is a "
                     "different switch, beside the GitHub master switch in Settings, What asks first; "
                     "making this one ask again would be a hand edit of your PC's settings file "
                     "(jarvis-framework.toml).")
NOTE_EXTRA = {
    # The seven GitHub gate actions (2026-11-10): each is the ask-first line
    # UNDER one of the twenty tools, so the shared "There is no switch for this
    # one" note was false about them - the switch is the tool's own row, and
    # the master group switch beside it. The owner's ruling: never say "no
    # switch" where a switch exists.
    "github_comment": NOTE_GITHUB_TOOL,
    "github_open_issue": NOTE_GITHUB_TOOL,
    "github_rerun_workflow": NOTE_GITHUB_TOOL,
    "github_create_repo": NOTE_GITHUB_TOOL,
    "github_merge_pr": NOTE_GITHUB_TOOL,
    "github_fix_and_push": NOTE_GITHUB_TOOL,
    "delete_call_recording": (
        "It removes ONE recording's own folder on this PC - the audio, the "
        "transcript and the row you see in the list - and it cannot be undone. "
        "The note it wrote in your vault is a document of its own and is NOT "
        "deleted here; the answer names it so you know what is left. It works "
        "with the feature switched off, because removing something only ever "
        "narrows what Atlas keeps."),
    "record_call": (
        "It records the phone's microphone with the call on speaker (Android does "
        "not let an app record the call's own audio), keeps the audio on this PC, "
        "transcribes it here, and writes ONE new note through the notes editor's "
        "own card. A meeting is recorded by Atlas on this PC instead - what the PC "
        "plays together with the microphone - under the same card. Nothing leaves "
        "this PC, every recording stays until you remove it, and the feature itself "
        "is off until the settings file says on - there is no app switch for turning "
        "it on."),
    "organize_obsidian_vault": (
        "It changes only notes inside the vault the owner named, under ONE card "
        "for the whole batch; nothing is deleted, and ONE Undo puts the vault "
        "back. There is no app switch for it - going looser is a hand edit of "
        "the settings file."),
    # 2026-11-11 (Q3/Q4 and Q7): four more actions a card can be raised under,
    # so the page must name them - the GitHub library search's own two actions
    # (card-free, "auto") and the two local review gates (card-free, "auto").
    "github_search_run": NOTE_OFFERED_TOOL,
    "github_search_run_authenticated": NOTE_OFFERED_TOOL,
    "review_changes": NOTE_OFFERED_TOOL,
    "check_records": NOTE_OFFERED_TOOL,
}

NOTE_ROW = {
    # The GitHub reads' ask-first row (2026-11-10): the owner's decision made
    # GitHub reads card-free, and this is the one app switch that does it. The
    # note says exactly what the switch does and does NOT do - reads only,
    # nothing on GitHub changes - and who can change it and how.
    "github_inspect": ("Reads only: it lists or reads your GitHub and nothing on GitHub "
                       "changes (it still sends your saved GitHub token to api.github.com). "
                       "This switch is whether each read asks you first: turning it off is "
                       "ONE approval card and Windows Hello on this PC, and turning it back "
                       "on asks first again at once, from either app."),
    "read_files_readonly": ("Reading happens on this PC and writes nothing back. A chat that "
                            "read a file counts as having read outside text, so a later web "
                            "search or note in it still asks."),
    "read_joplin_note": ("Reading happens on this PC and changes nothing in the vault. A chat "
                         "that read a note counts as having read outside text, so a later web "
                         "search or note in it still asks."),
    "read_logseq_page": ("Reading happens on this PC and changes nothing in the graph. A chat "
                         "that read a page counts as having read outside text, so a later web "
                         "search or note in it still asks."),
    "create_logseq_page": ("It only adds a page, and deleting it undoes it. It is a note "
                           "write like the Obsidian daily note, the Logseq journal and a "
                           "new Joplin note, so a chat that has read outside text waits for "
                           "a card before it writes. Turning \"Ask me first\" on is what "
                           "makes it ask every time."),
    "phone_everyday": ("Only on your own phone, only apps on your phone's app list that you "
                       "named in your own words, and only opening one, searching in it, or a "
                       "play, pause, skip or volume key. Never a bank, wallet, password, code, "
                       "Settings, dialer or messages app, and never after Atlas read outside "
                       "text in the chat. With \"Ask me first\" on, each of these waits for a "
                       "card again."),
    "phone_screen_read": ("A screenshot or the screen's text, only while an app you named is "
                          "in front - never a bank, wallet, password, code, Settings, dialer "
                          "or messages app. It comes to this PC and nowhere else. A chat that "
                          "read a screen counts as having read outside text. With \"Ask me "
                          "first\" on, every screen read waits for a card."),
    "computer_read_named": ("Only reading, never a click or typing, in one window on this PC "
                            "that you named in your own words. Never a window that looks like "
                            "a bank, wallet, password manager, mail or messages app, and never "
                            "after Atlas read outside text in the chat. It ships asking; with "
                            "\"Ask me first\" off, these reads skip their card."),
    "power_manage": ("Nothing leaves this PC, and Quiet or Standby only make Atlas do less. "
                     "With \"Ask me first\" on, every change - the standby schedule's at its "
                     "start, and waking - waits for a card."),
}

#: The web search row (the owner's decisions of 2026-09-25 and 2026-09-26;
#: jarvis_agent.py WEB_SEARCH_* are the reasons a search asks). It does not
#: ask every time, so "Asks you first, every time" was untrue (ease-of-use
#: audit 2026-09-27, #1a).
SAYS_SEARCH = "Asks only when something private could slip in"
NOTE_SEARCH = ("A search straight from your own question runs without a card. It asks "
               "first, showing the exact search words, after Atlas has read an email, a "
               "file, a note, a web page or other outside text in the chat, when your "
               "message was pasted or shared, when the search words repeat something you "
               "told Atlas, or when it used a sensitive saved fact. \"Ask before every web "
               "search\" (web search settings) makes it ask every time.")
NOTE_SEARCH_EVERY = ("\"Ask before every web search\" is on, so every search waits for your "
                     "yes. Turning it off (web search settings) takes an approval card.")
#: An older name in the settings file for the same thing as another row. The
#: page shows one row, under the name the tool is decided by (jarvis_reach.py
#: _FALLBACK_ACTIONS; backend/README.md's jarvis_gate.py table), so "Read
#: your calendar" is not listed twice.
OLDER_NAMES = {"read_calendar": "calendar_read"}
NOTE_OLDER = ("Your settings file also has an older line for this, {old} = \"{tier}\". "
              "The calendar tool follows this row ({new}).")

# ---------------------------------------------------------------------------
# The lists
# ---------------------------------------------------------------------------

#: The actions the apps may switch, and the tier this repository ships for
#: each - what "loosen" writes back. Nothing else can be loosened from an
#: app, by the backend's own refusal.
LOOSE = {
    "calendar_read": "auto",
    "email_read": "auto",
    "notes_search": "auto",
    "home_read": "auto",
    "append_obsidian_daily": "auto",
    "append_logseq_journal": "auto",
    "create_joplin_note": "notify",
    # The five rows the audit of 2026-10-08 found running without asking and
    # switchable nowhere (the header says which two of the seven are left out,
    # and why). The same test as the seven above: each acts only on the
    # owner's own things on this PC, or on Atlas's own power mode, and each
    # ships "auto" in rebuilt/jarvis-framework.toml - so "Ask me first" is the
    # only thing a switch here can change today, and loosening writes back
    # exactly what this repository ships.
    "read_files_readonly": "auto",   # file_read, my_files, PDFs and Word files
    "read_joplin_note": "auto",
    "read_logseq_page": "auto",
    "create_logseq_page": "auto",
    "power_manage": "auto",
    # The GitHub READS (2026-11-10 23:00 PT, the owner's "make GitHub reads
    # card-free"): github_inspect is the one action the five read tools share
    # (github_list, github_read_file, github_ci_status, the PR cockpit
    # github_pr_scan and the one-pull-request read github_pr_detail). It is here
    # so the owner can turn "ask first" off from the page - ONE card plus Windows
    # Hello on the PC - instead of the old "no switch for this one" dead end.
    # "auto" is what loosening writes back: READS ONLY, nothing on GitHub
    # changes. The twelve GitHub WRITES keep their own ask actions and did NOT
    # join this list.
    "github_inspect": "auto",
    # Trust levels for the phone (the owner's picks, 2026-12-12). Neither is a
    # gate action: jarvis_agent.py reads the line before it decides whether a
    # control_phone plan needs its card (PHONE_WITHOUT_CARD). Both act only on
    # the owner's own phone, on apps on their own list that they named, never
    # in a bank, wallet, password, code, Settings, dialer or messages app, and
    # Lockdown puts both back on their card. control_phone itself stays in
    # HARD_LIMITS and MUST_ASK: every other phone step keeps its card.
    "phone_everyday": "auto",
    "phone_screen_read": "auto",
    # Reading a window you named on this PC (2026-12-12). Ships "ask" in the
    # settings file, so nothing changes until the owner loosens it here.
    # jarvis_agent.py reads the line (COMPUTER_WITHOUT_CARD); control_computer
    # itself keeps its card for every click and keystroke.
    "computer_read_named": "auto",
}
SWITCHABLE = tuple(LOOSE)

#: The approval card for loosening one of them. jarvis_owner_check.
#: PC_ONLY_ACTIONS holds the same name.
LOOSEN_ACTION = "loosen_what_asks_first"

#: THE IN-APP SWITCH SURFACE. Until 2026-11-04 only Tier A and Tier B were
#: offered from inside the app: Gemini's 2026-10-31 ruling made it "tiered, not
#: indiscriminate", and Tier C and the unlisted tools stayed settings-file
#: choices. THE OWNER REVERSED THE ON HALF ON 2026-11-04: "few restrictions on
#: its tools beyond the core values of jarvis that have already been
#: established, particularly reverse engineer anything among other things".
#: Every tool the AI model can be offered is now switchable ON from the Tools
#: page, one approval card each. The one thing that did NOT change is the
#: shape: PC only, ONE card per change, Windows Hello, nothing written until a
#: person approves, and every use still decided by "Ask me first".
#:
#: THE TIER NAMES ARE KEPT. They no longer say what an app may switch - they
#: say what KIND of tool each row is, and the reports and the decision record
#: name them:
#:   TIER_A - the everyday notes/search/calendar/timer/sharing tools.
#:   TIER_B - "Connected accounts & home": email, home, spending, retirement.
#:   TIER_C - the raw/destructive/account set: shell, data scripts, computer
#:            and phone control, browser control, one web page, connecting an
#:            account, REA.
#:   TIER_UNLISTED - the everyday helpers the slice never offered before:
#:            calculator, memory_search, file_read, web_search, my_files,
#:            propose_plan, change_setting, feature_guide, and project_read
#:            (reading one file inside a listed folder, 2026-11-09).
#:   TIER_EXTRA - the rest of the model's own tools, which shipped ON and had
#:            no switch row at all: goals, old conversations, phone apps,
#:            plugins, the self portrait and the setup quiz.
TIER_A = (
    "calendar_read", "notes_search", "append_obsidian_daily", "create_joplin_note",
    "append_logseq_journal", "set_timer", "set_reminder", "todo_add", "todo_done",
    "coming_up", "cancel_scheduled", "snooze_scheduled", "edit_scheduled",
    "protect_from_jarvis", "github_search",
    "send_file_to_phone",
    # Changing the Atlas calendar from chat (2026-12-26): its own switch, and
    # every change still raises its ONE card.
    "calendar_write",
    # The Story desk from chat (2026-12-26): every addition raises its ONE card.
    "story_add",
    # The vault tools (2026-11-30, PR-N1): reading the owner's own Obsidian
    # vault, changing one note, and moving notes out of it. Each has its own
    # Tools-page switch here; the two changing ones still raise their ONE card.
    "vault_read", "vault_write", "vault_delete",
    # Quiz me (2026-12-02): its own switch; no card of its own
    "quiz_me",
)

#: The conversation web-search approval and its instant stop are NOT rows here
#: (changed 2026-11-02, after the live field test). They used to be, switched on
#: here like protect_from_jarvis beside them - and on the owner's own PC that
#: switch was never on, so the model was offered no way to ask, no card could
#: ever be raised, and a natural "you have full approval to search the web"
#: produced a plain "Search is approved" with nothing behind it. The ask is not
#: a capability: it raises ONE card, and that card is the permission, so it now
#: rides with web search instead (`jarvis_agent.GRANT_ASK_TOOLS` offered
#: whenever `web_search` is). A switch here whose state the turn ignored would
#: be a lie, which is why the rows are gone rather than left on. Turning web
#: search off in Settings still takes both with it. Kept as a name so the two
#: modules can be checked against each other (test_web_search_grant).
GRANT_ASK_TOOLS = ("approve_web_search_for_conversation", "stop_web_search_approval")

TIER_B = (
    "email_check", "send_email", "draft_email", "tidy_inbox", "home_read",
    "home_control", "my_spending", "retirement_whatif",
)
TIER_C = (
    "shell_exec", "run_data_script", "control_computer", "control_phone",
    "browser_control", "read_web_page", "read_web_pages", "web_archive", "connect_account", "rea_investigate",
    # The Android app builder's way in (DEF-068, 2026-11-14): "build" runs
    # Gradle, which runs other people's build code with the owner's own Windows
    # permissions, and "install" changes what is on the phone - the same class
    # as shell_exec and control_phone, which is why it is in this group and NOT
    # one of the shipped defaults. Its own switch here is REAL (the turn reads
    # `[tools].enabled`, and that line is the only way in), and each act still
    # raises its own card.
    "android_app",
)
TIER_UNLISTED = (
    # Writing ONE message in Slack or a phone app (jarvis_messaging.py,
    # 2026-12-10): not in the shipped [tools].enabled list, so it ships OFF, and
    # `[messaging] enabled` is a second switch that also ships off.
    "send_message",
    "calculator", "memory_search", "file_read", "web_search", "my_files",
    "propose_plan", "change_setting", "feature_guide",
    # A picture card in the answer (2026-12-26): it draws and changes nothing.
    "show_visual",
    # Reading one file inside a listed folder (jarvis_project_read.py,
    # 2026-11-09). A row here is REAL: the turn reads [tools].enabled, and this
    # is a read decided under read_files_readonly at tier "auto" - the same
    # line file_read and my_files sit on, which is why it is the same group.
    "project_read",
    # The two local review gates (jarvis_review.py, 2026-11-10, wave 16E): the
    # review packet and the repository record check. Both are READS of a
    # checkout on this PC - no token, no socket, no file written - so they sit
    # on the same "auto" line as project_read and raise NO card. The switch here
    # is real and it is the only way in: neither name is in the shipped
    # [tools].enabled list, so both ship OFF.
    "review_changes", "check_records",
)
#: The tools that shipped ON and had no switch row at all before 2026-11-04.
#: Each one really is decided by its line in [tools].enabled, so a switch here
#: is real - unlike the three the next comment names. test_asks_first.py holds
#: TIER_A + TIER_B + TIER_C + TIER_UNLISTED + TIER_EXTRA + NOT_A_SWITCH to
#: jarvis_agent.TOOLS, so a new tool cannot land nowhere.
TIER_EXTRA = (
    "goals_list", "goal_add", "goal_progress", "goal_done",
    # Looking at the Story desk from chat (2026-12-26): a read, no card.
    "story_look",
    "conversation_find", "conversation_open",
    "phone_apps", "plugin_list", "plugin_switch",
    # Packs (2026-11-05): the four shipped ON in [tools].enabled, each really
    # decided by its own line there - list and inspect only read, install and
    # remove each raise their ONE card. So a switch on this page is real, the
    # same reason every other row in this group is here.
    "pack_list", "pack_inspect", "pack_install", "pack_remove",
    "send_text_message",
    "refresh_abilities", "self_portrait", "setup_quiz",
    # Your own GitHub, on demand (jarvis_github.py, the owner's decision of
    # 2026-11-03: "Read + actions"). They joined this list when the GitHub
    # tools branch met the owner's 2026-11-04 decision - EVERY tool the model
    # can be offered is switchable from an app except the five NOT_A_SWITCH
    # names - so leaving them nowhere would have been the one hole in that
    # rule. The twelve WRITES each still raise their own card, and the ACTION the
    # five reads share (github_inspect) is the switchable READ row of
    # 2026-11-10: the owner can turn "Read your GitHub" to don't-ask from this
    # page (one card plus Windows Hello), because the owner chose card-free
    # GitHub reads. Loosening it changes only whether a READ asks first.
    "github_list", "github_read_file", "github_ci_status",
    "github_comment", "github_open_issue", "github_rerun_workflow",
    # Creating one new, empty repository (2026-11-09, the owner's "create a
    # repository called Fitness Band"). In this group because it is the AI
    # model's own GitHub tool: its own switch here, and its own action card.
    "github_create_repo",
    # The cockpit and the two carded writes of 2026-11-10 (the owner's
    # "Everything at once"). Same group and same reason: the model's own GitHub
    # tools, each with its own switch, each still raising its own card.
    "github_pr_scan", "github_merge_pr", "github_fix_and_push",
    # The 2026-11-10 22:30 ruling's Step 2 (full parity with DeepSeek): one
    # full pull-request read and five more carded writes, each with its own
    # switch here and each still raising its own card.
    "github_pr_detail", "github_open_pr", "github_workflow",
    "github_issue_labels", "github_edit_pr", "github_pr_review",
    # 2026-11-10 23:00 owner decision: ONE issue close/reopen, carded.
    "github_issue_state",
    # Changing what needs a card, a second yes or Windows Hello by talking to
    # Atlas (jarvis_approval_policy.py, the owner's ask of 2026-11-05). A
    # switch here offers the ability to the model at all; it never changes a
    # policy by itself, and every loosening still needs its own card.
    "approval_policy",
    # The plan store's eight typed tools (jarvis_agent.py, PM2, 2026-11-20).
    # They ship ON in [tools].enabled, and each really is decided by that line
    # (plus the shaped-turn rule in _one_call, which raises a card in a turn
    # outside text shaped), so a switch here is real - the same reason every
    # other row in this group is. The five owner-direct writes are cardless in
    # a clean turn, exactly like goal_add; the two proposal tools always raise
    # ONE card, and the hub note raises the notes editor's own edit_vault_note
    # card. None of them runs anything or deletes a row.
    "project_create", "project_seed_plan", "project_decompose_plan",
    "work_item_add", "work_item_update_status", "work_item_link_dependency",
    "project_checkpoint_reflect", "project_export_obsidian_hub",
)

#: The standing cloud escalation switch (2026-11-06) rides with
#: `change_setting` rather than being a row of its own: it is the only door in
#: chat to the Presets menu's Cloud row, and `offered_tools` adds it wherever
#: `change_setting` is offered - so a switch whose state the turn ignored would
#: be a lie, exactly like the two web-search grant tools above.
#: Full GitHub mode's chat tool (2026-11-25) rides with the same door for the
#: same reason: it is the chat half of a mode whose Settings half is the group
#: switch's neighbour, and `jarvis_agent.RIDES_WITH_SETTINGS` lists both. Written
#: as the literal because GITHUB_MODE_ID's own block is further down this file,
#: and this constant must be built here beside the grant tools.
#: `jarvis_agent.RIDES_WITH_SETTINGS` is the authority for the same list; it is
#: repeated here as a literal because this file must not import jarvis_agent at
#: import time (the same reason GRANT_ASK_TOOLS is a literal).
CLOUD_RIDES_WITH_SETTINGS = ("cloud_escalation", "github_mode")

#: Known tools that are deliberately NOT switches of their own on this page.
#: Each one is here for the same measured reason: the turn IGNORES the tool's
#: line in [tools].enabled, so a switch whose state the turn ignored would be a
#: lie - the rule that removed the web-search grant's two switches on
#: 2026-11-02. `run_data_script` is offered from its OWN switch (Settings, Data
#: sandbox): with that on the model is offered it whether or not the file names
#: it, and with it off the file cannot offer it. The two grant tools ride with
#: `web_search` (`jarvis_agent.GRANT_ASK_TOOLS`). `product_check` is offered
#: from ITS OWN switch too - the settings file's `[product_check] enabled`, off
#: by default: `offered_tools` drops it unless that line is on, so a
#: `[tools].enabled` line alone would change nothing, exactly as for the
#: sandbox. `cloud_escalation` rides with `change_setting` (2026-11-06).
#: Full GitHub mode's tool rides with it too (2026-11-25), and it belongs in
#: this tuple for the same reason: the TOOLS page has no switch of its own for
#: it. Its real switch is the mode's own row on "What asks first"
#: (`set_github_mode`), which `test_asks_first.py` proves beside this.
NOT_A_SWITCH = (("run_data_script", "product_check", "github_plan") + GRANT_ASK_TOOLS
                + CLOUD_RIDES_WITH_SETTINGS)

#: Every tool an app may switch ON - all of the model's own tools except the
#: ones above. 74 at 2026-11-11 (the union of wave 16E's two local review gates
#: and the 22:30/23:00 ruling's seven GitHub tools: 67 + 7; 60 at 2026-11-05:
#: 48 at 2026-11-04, plus the six GitHub tools the tool list had grown without a
#: row of their own, plus hands-free's send_text_message, plus the
#: approval-policy tool's own row, plus the four pack tools; 61 was wave 13's
#: carded github_create_repo, a model tool like the rest, 62 was project_read,
#: 63-65 were wave 16's three GitHub tools, 66-67 are wave 16E's review packet
#: and record check, 68-73 are the 22:30 ruling's full pull-request read and
#: five carded writes, and 74 is the 23:00 decision's carded issue close/reopen
#: (`github_issue_state`); the product check is the fourth exception rather than
#: a row, and the cloud escalation switch the fifth - it rides with
#: change_setting, so the count does not move with it).
TOOLS_SWITCHABLE = (TIER_A + TIER_B
                    + tuple(t for t in TIER_C if t not in NOT_A_SWITCH)
                    + TIER_UNLISTED + TIER_EXTRA)


TOOL_NAME = {"email_read": "email_check"}
#: Names an older build saved into [tools].enabled by mistake. Read as the
#: real tool, so an owner who switched email on before the fix keeps what they
#: chose.
LEGACY_TOOL_NAMES = {"email_read": "email_check"}


def real_tool(name: str) -> str:
    """The model's tool name for a page row / an old saved name."""
    return TOOL_NAME.get(name) or LEGACY_TOOL_NAMES.get(name) or name


#: The real tool names of every switchable row, legacy aliases resolved.
SWITCHABLE_TOOL_NAMES = tuple(real_tool(t) for t in TOOLS_SWITCHABLE)


def tool_label(tool: str) -> str:
    """The tool's human label and what it does, from jarvis_reach's own words."""
    real = real_tool(tool)
    if real == GITHUB_TOOLS_GROUP:
        return GITHUB_TOOLS_GROUP_TITLE
    try:
        import jarvis_reach as R
        words = getattr(R, "TOOL_NAMES", {}).get(real)
        if words:
            return str(words)
    except Exception:                        # noqa: BLE001 - module absent
        pass
    return real.replace("_", " ")


TOOL_GROUPS = (
    ("Notes and reading",
     ("calendar_read", "notes_search", "append_obsidian_daily",
      "create_joplin_note", "append_logseq_journal",
      # The three vault tools (2026-11-30, PR-N1): each has its own switch
      # here; the two changing ones still raise their ONE card.
      "vault_read", "vault_write", "vault_delete", "quiz_me",
      "story_look", "story_add")),
    ("Timers, lists and plans",
     ("set_timer", "set_reminder", "todo_add", "todo_done", "coming_up",
      "cancel_scheduled", "snooze_scheduled", "edit_scheduled", "calendar_write")),
    ("Connected accounts & home", TIER_B),
    ("Safety and sharing",
     ("protect_from_jarvis", "github_search", "send_file_to_phone")),
    # 2026-11-04: the tools that used to have no switch. The group names say
    # plainly what they are - the raw ones stay their own group so nobody turns
    # one on by skimming, and a card still stands in front of every one.
    ("Raw and powerful", tuple(t for t in TIER_C if t not in NOT_A_SWITCH)),
    ("Everyday helpers", TIER_UNLISTED),
    # story_look is drawn beside story_add, under "Notes and reading" (2026-12-26).
    ("Atlas's own tools", tuple(t for t in TIER_EXTRA if t != "story_look")),
)
#: The storage self-scan's own tools, appended ONLY when its module is really
#: on this PC (it ships since PR #1117 merged: the module is in _where.py's
#: SHIPPED set and the base carries it). The import stays PLAIN and GUARDED on
#: purpose - a PC whose install predates the module, or whose copy is damaged,
#: must not take this page down: it then has exactly the four shipped groups
#: and its start-up line says the storage scan is not installed. The two audit
#: exemptions this comment used to name (test_shipped_modules.py's
#: REPO_ONLY_IMPORTS and test_base_matches_repo.py's OPTIONAL_IMPORTS) were
#: removed in the same change, because the module is shipped now.
_storage_health = None
try:
    import jarvis_storage_health as _storage_health
except ImportError:                          # not installed on this PC (PR #1117)
    _storage_health = None
except Exception:                            # noqa: BLE001 - a damaged drop-in must
    _storage_health = None                   # not take the ask-first page down
if _storage_health is not None:
    TOOL_GROUPS = TOOL_GROUPS + tuple(_storage_health.TOOL_ROWS)

# The data removal tool's own category row (2026-11-26, PR 1 of 3), in the same
# shape and the same guarded way: a PC whose install predates
# `jarvis_privacy_removal.py` keeps exactly the groups it had, and nothing here
# errors. The row is what the OTHER work on categories can find - the owner's
# spec asks for one canonical `Privacy` category rather than a set of
# uncategorised tools - and it names only the tools that really exist in this
# slice: `privacy_explain`, which is read-only and raises no card, so
# `_app_can_switch` filters it out of SWITCHABLE_GROUPS (there is nothing to
# switch) and the Settings page draws no empty group. PR 2 and PR 3 add
# `privacy_status`, the batch sender and the Optery action to this same row,
# each as it becomes real; none of them is claimed here.
_privacy_removal = None
try:
    import jarvis_privacy_removal as _privacy_removal
except ImportError:                          # an install before 2026-11-26
    _privacy_removal = None
except Exception:                            # noqa: BLE001 - a damaged drop-in must
    _privacy_removal = None                   # not take the ask-first page down
if _privacy_removal is not None:
    TOOL_GROUPS = TOOL_GROUPS + tuple(_privacy_removal.TOOL_ROWS)
GROUP_FOR_TOOL = {tool: title for title, tools in TOOL_GROUPS for tool in tools}


def _app_can_switch(tool: str) -> bool:
    """True when POST /api/asks_first/tools accepts this row for ON - the same
    test request_tool_enable applies. A group row can be appended for a tool
    that raises a card but must never be switched from an app:
    jarvis_storage_health.py's scan and cleanup are one (a cleanup is a
    deletion, so storage_cleanup is in MUST_ASK) - and NOT_A_SWITCH's five are
    the others (their own switch decides them)."""
    return (tool in TOOLS_SWITCHABLE or tool in LEGACY_TOOL_NAMES
            or real_tool(tool) in SWITCHABLE_TOOL_NAMES)


#: TOOL_GROUPS narrowed to what an app may really switch. `tools_status` is the
#: SWITCH list; without this, PR #1117's appended storage rows appeared as two
#: switches whose POST answers 403 TOOLS_NOT_ON_LIST. A group with nothing
#: switchable in it is not shown at all.
SWITCHABLE_GROUPS = tuple((title, tuple(t for t in tools if _app_can_switch(t)))
                          for title, tools in TOOL_GROUPS)
SWITCHABLE_GROUPS = tuple((title, tools) for title, tools in SWITCHABLE_GROUPS if tools)


#: The TWENTY tools the master switch speaks for, in one place (2026-11-11,
#: the union of the switch door, full parity and the two local review gates):
#: the eighteen GitHub tools (github_search + five card-free reads + twelve
#: carded writes) and review_changes + check_records. The per-tool switch rows
#: are these names (SWITCHABLE_GROUPS); the master group switch below
#: offers/removes exactly this tuple, and `test_asks_first.py` holds it to
#: jarvis_agent.TOOLS and to the registry, so the group cannot speak for a tool
#: it does not cover (Q7 of the 2026-11-11 rulings: one master card switches the
#: GitHub tools AND both local review gates on together).
GITHUB_TOOLS = (
    "github_search", "github_list", "github_read_file", "github_ci_status",
    "github_pr_scan",
    "github_pr_detail", "github_comment", "github_open_issue",
    "github_rerun_workflow", "github_create_repo", "github_merge_pr",
    "github_fix_and_push", "github_open_pr", "github_workflow",
    "github_issue_labels", "github_edit_pr", "github_pr_review",
    "github_issue_state",
    # Q7 (2026-11-11): the two LOCAL review gates ride the SAME master switch,
    # so one approved master card offers the GitHub tools AND both of them on
    # together. They are read-only and card-free; their own switches still exist.
    "review_changes", "check_records",
)

#: The master group switch's id. It is sent to POST /api/asks_first/tools
#: exactly like a tool name - `{"tool": "github_tools_group", "enabled": true}`
#: - and is NOT a model tool: GITHUB_TOOLS are what it writes. request_tool_enable
#: and set_tools_enabled handle it themselves, so every other tool still takes
#: the one-line path.
GITHUB_TOOLS_GROUP = "github_tools_group"
GITHUB_TOOLS_GROUP_TITLE = "Offer GitHub tools to the AI model"
#: The group row's one sentence, in the same words both apps draw.
GITHUB_TOOLS_GROUP_WHAT = (
    "On: the AI model is offered all twenty tools in this group - the eighteen GitHub tools (the library search, five card-free reads and twelve carded writes) and both local review gates - and every use is still "
    "decided by \"Ask me first\" as its own row says, or by a plan card or trusted hour you approved. Off: instantly, none of them is "
    "offered.")
#: The group's own card title, and the sentence the last-answer line prints.
GITHUB_TOOLS_GROUP_CARD_TITLE = "Offer ALL TWENTY GitHub and review tools to the AI model?"


# ---------------------------------------------------------------------------
# Full GitHub mode (slice 1, 2026-11-25)
# ---------------------------------------------------------------------------
# THE OWNER'S ASK: "also add a full github mode that gives full parity with less
# restrictions and less cards, full parity with deepseek harness. it can be
# enabled in chat or settings and forwards anything necessary to the cloud api";
# "activating github mode needs a card"; "in github mode i still want the local
# ai model to do as much work as possible though".
#
# ONE MODE, ONE FILE, TWO DOORS. The state is `<settings>/github-mode.json`
# (jarvis_presets.github_mode_on / write_github_mode), and it is BOTH the mode
# and the second standing yes `jarvis_router.choose()` reads at gate 6. The
# design first wrote the mode as a setting and the standing yes as a second
# file; two facts one switch has to keep in step disagree on the day "off" is
# on, so there is one file. This module is the ONE writer of both halves of the
# mode - the file and the twenty names in `[tools].enabled` - and it writes them
# only after the `github_mode` card's verdict. The chat tool
# (`jarvis_agent._github_mode_call`) calls `set_github_mode`, so both doors run
# the same code and raise the same card; the Settings route spawns it in a
# thread so the HTTP request does not wait for a person, exactly as the group
# switch's own card does.
#
# WHY THE CARD IS A NEW ACTION. Reusing `enable_reading_tool` would put a card
# whose words say "offer ONE ability" in front of a change that also forwards
# GitHub questions to the cloud and removes a per-file card. A card that says
# something false is the failure jarvis_gate.py records around its notes editor
# block. `github_mode` is its own action, at tier "ask", with its own risk row
# at the end of jarvis_gate.py ("yes","outbound": reversible because OFF is
# instant, outbound because the words may leave), and in
# `jarvis_owner_check.PC_ONLY_ACTIONS`: the owner's instruction is that
# ACTIVATING it needs a card, and this project's shape for "a loosening only
# the PC may confirm" is that set plus Windows Hello.
#
# WHAT IT DOES NOT DO. It does not touch the tier of any GitHub tool, does not
# remove `github_fix_write` from NEEDS_A_PERSON, and does not lower
# `[routing] complexity_threshold`. The only card it removes is the per-file fix
# card, in ONE chat, capped at eight hours and dead on a new chat, a stop or a
# restart. Every irreversible GitHub write keeps its own card - that is the
# owner's "merge keeps its own card" and the reason this is a mode and not a
# blanket yes.
GITHUB_MODE_ID = "github_mode"
#: The gate action the activation card is raised under. It is also the model
#: tool's name (`jarvis_agent.GITHUB_MODE_TOOL`), so `_TOOL_ACTIONS` maps the
#: tool to it and the Reach page shows the mode's own action, not
#: `unclassified_tool`.
GITHUB_MODE_ACTION = "github_mode"
GITHUB_MODE_TITLE = "Full GitHub mode"
#: The one-line effect, in the same words the payload carries to both apps. THE
#: WORDS ARE THE LEAD'S CONTRACT (2026-11-25), not this module's own draft: the
#: desktop row, the phone row and the API page are built against this sentence,
#: so it is adopted verbatim and a change to it is a cross-lane change. **The
#: per-file half is stated as CHAT-ONLY ON PURPOSE:** only the chat door can give
#: that grant (it needs a conversation id to scope it to), the Settings door's
#: card says so in its own words, and a row sentence that promised it on the
#: Settings page would be a promise that page cannot keep.
GITHUB_MODE_EFFECT = (
    "Offers all twenty GitHub tools, and lets a GitHub question go to the cloud "
    "without asking again. Asked in chat, turning it on also makes the fix loop ask "
    "once for that chat, not once per file. Merge, push, open PR, comment, re-run, "
    "create a repo, labels, edit and review each keep their own card.")
#: Where the owner changes it, in plain words - also the lead's contract.
GITHUB_MODE_WHERE = ("Settings, What asks first, on this PC - turning it on needs "
                     "Windows Hello. Either app can turn it off.")
#: The payload's own paragraph, drawn under the row.
GITHUB_MODE_WHAT = (
    "On: the AI model is offered all twenty GitHub and review tools, a hard GitHub "
    "question is offered to the cloud service you chose (you see the exact words "
    "and tap before it goes), and in the chat you turned it on from the fix loop stops asking per "
    "file it changes in a pull request's scratch copy. Merge, push, open a pull "
    "request, comment, re-run a workflow, create a repository, use a workflow, "
    "change labels, edit a pull request and post a review each keep their own card; "
    "email, your files, credentials and stored memory still never leave this PC. "
    "Off: instantly, from either app, with no card - every card comes back at once "
    "and a GitHub question stays here until you say yes for it.")
#: The card's title line (the row the two apps draw).
GITHUB_MODE_CARD_TITLE = "Turn on full GitHub mode?"
#: What the owner reads after an approved card, and after the instant off. The
#: per-file sentence differs by door: only the chat door can give the grant,
#: because only a chat has a conversation id to scope it to.
GITHUB_MODE_ON = (
    "Full GitHub mode is on: the AI model is offered all twenty GitHub and review "
    "tools, and a hard GitHub question is offered to the cloud, going only when you "
    "tap Send it.")
GITHUB_MODE_ON_CHAT = (
    " In THIS chat, the fix loop's file writes now ask once - this approval - "
    "instead of per file. It ends when you turn full GitHub mode off, when this "
    "chat ends, after 8 hours, or when Atlas restarts.")
GITHUB_MODE_ON_NO_CHAT = (
    " The per-file approval was NOT given: turning the mode on from Settings offers "
    "the tools and the cloud offer only, and the fix loop still asks you for "
    "each file. Turn it on from a chat to give that per-file approval there.")
GITHUB_MODE_ON_NO_GRANT = (
    " The per-file approval could NOT be recorded by this backend, so the fix loop "
    "still asks you for each file; the mode itself is on.")
GITHUB_MODE_OFF_WORDS = (
    "Full GitHub mode is off: the standing cloud offer is gone, the per-file approval "
    "is gone, and a GitHub question stays on this PC until you say yes for it. The "
    "twenty tools may still be offered by the group's own switch - switch that off "
    "too if you want them hidden - and every card is back either way.")
GITHUB_MODE_PC_ONLY = (
    "Turning full GitHub mode on can only be asked for on the PC. Its one card needs "
    "Windows Hello there, or your phone's fingerprint. Turning it off is instant from either app.")
#: The last-answer line, keyed on the card's outcome (the group switch's own shape).
GITHUB_MODE_LAST_WORDS = {
    "enabled": "Turned on. The AI model is offered the twenty GitHub and review tools, the "
               "cloud is offered for a hard GitHub question, and in that chat the fix loop asks "
               "once instead of per file.",
    "disabled": "Turned off at once, with no card. Every card is back and a GitHub question "
                "stays on this PC until you say yes for it.",
    "denied": "You said no, so nothing changed: the twenty tools stay off, a GitHub question "
              "stays here, and every file still asks.",
    "timed_out": "Nobody answered the card, so nothing changed and full GitHub mode is still "
                 "off.",
    "withdrawn": "The card was withdrawn before it was answered, so nothing changed.",
    "refused": "The card could not be approved, so nothing changed.",
    "failed": "The mode could not be saved on this PC, so nothing changed.",
}


def _github_mode_card(with_chat: bool) -> str:
    """The ONE card's words for turning full GitHub mode on.

    Every sentence is one of the things the owner must be able to read before
    approving: what is offered, what the cloud may now do, what stops asking
    and for how long, exactly which cards stay, what still never leaves, that
    off is instant, and what a no costs. The per-file paragraph is the one
    difference between the two doors: only a chat has a conversation to scope
    that approval to, and a card that promised it from Settings would be a card
    that says something false.
    """
    if with_chat:
        per_file = (
            "In THIS chat, the fix loop stops asking you for each file it changes in a "
            "pull request's scratch copy: this one approval covers those file writes "
            "until you say stop (turn full GitHub mode off), this chat ends, 8 hours "
            "pass, or Atlas restarts. It covers nothing but those file writes.")
    else:
        per_file = (
            "The per-file approval is NOT part of this: turned on from Settings, the fix "
            "loop still asks you for each file. Turn full GitHub mode on from a chat to "
            "give that per-file approval in that chat.")
    return "\n\n".join([
        "Turn on full GitHub mode?",
        "Approving it needs Windows Hello on this PC, or your phone's fingerprint or PIN.",
        "If you approve, the AI model is offered all twenty GitHub and review tools - "
        "the eighteen GitHub tools and both local review gates. Every use is still "
        "decided by its own card, as each row of \"What asks first\" says.",
        "A hard GitHub question may then go to the cloud service you chose in the "
        "Presets menu, after you are shown the exact words and tap Send it. Only a "
        "GitHub-shaped one: every privacy rule still answers here.",
        per_file,
        "Merge, push, open a pull request, comment, re-run a workflow, create a "
        "repository, use a workflow, change labels, edit a pull request and post a "
        "review each keep their own card, and so does every other action.",
        "Email, your files, credentials and stored memory still never leave this PC.",
        "Turning full GitHub mode off is instant, from either app, with no card - "
        "every card comes back at once.",
        "If you say no: nothing changes - the twenty tools stay off, a GitHub question "
        "stays on this PC, and every file still asks.",
    ])


def _github_mode_on_words(with_chat: bool, granted: bool = False) -> str:
    """What the owner reads after an approved card, in the words that are true
    of THAT door: the chat door gave the per-file approval only when the grant
    really was recorded; the Settings door never had a chat to scope one to."""
    if with_chat and granted:
        return GITHUB_MODE_ON + GITHUB_MODE_ON_CHAT
    if with_chat:
        return GITHUB_MODE_ON + GITHUB_MODE_ON_NO_GRANT
    return GITHUB_MODE_ON + GITHUB_MODE_ON_NO_CHAT


def _github_mode_presets():
    """`jarvis_presets` when it is here, else None - a state, not a crash."""
    try:
        import jarvis_presets
        return jarvis_presets
    except Exception:                                        # noqa: BLE001
        return None


def _github_mode_on() -> bool:
    """The mode's own state, read from the file (and from nowhere else)."""
    P = _github_mode_presets()
    if P is None:
        return False
    try:
        return bool(P.github_mode_on())
    except Exception:                                        # noqa: BLE001
        return False


class _GithubModeWriteError(Exception):
    """The mode's own state could not be written; nothing (more) changed."""


def _write_mode_state(on: bool, write: Callable) -> None:
    """Write BOTH halves of the mode - the twenty names and the file - in ONE
    order that cannot leave a half-mode standing.

    ON: the tools first (they can fail on a hand-edited settings file, and a
    mode that says on while the tools are still off would lie), then the file;
    if the file cannot be written the group is put back off and the caller
    reports that nothing changed. OFF: the file first, because that is the
    permission half and it must not depend on the settings file being writable;
    then the tools, and a settings file that refuses to lose them is reported
    to the owner in plain words rather than hidden.

    Called ONLY from `set_github_mode`, after the `github_mode` card's verdict.
    """
    P = _github_mode_presets()
    if on:
        if P is None:
            raise _GithubModeWriteError(
                "this backend cannot save full GitHub mode (jarvis_presets.py is "
                "missing), so nothing was changed")
        write(GITHUB_TOOLS_GROUP, True)
        if not P.write_github_mode(True):
            try:
                write(GITHUB_TOOLS_GROUP, False)
            except Exception:                                # noqa: BLE001 - best effort
                pass
            raise _GithubModeWriteError(
                "the mode could not be saved on this PC, so the twenty tools were put "
                "back off and nothing changed")
        return
    if P is not None:
        P.write_github_mode(False)
    write(GITHUB_TOOLS_GROUP, False)


def _record_github_mode_grant(conversation_id) -> bool:
    """Store the per-file approval for ONE chat, in the agent's own store.

    THE STORE IS THE AGENT'S (jarvis_agent._GITHUB_MODE_GRANTS), because the
    agent is where the per-file card is raised and where the grant is read. This
    is called only from `set_github_mode`, after a person approved the card -
    the same rule the web-search grant's `_remember_web_search_grant` follows.
    A backend without that module answers False and the mode still turns on
    (the per-file approval simply was not given).
    """
    if not conversation_id:
        return False
    try:
        import jarvis_agent
        return bool(jarvis_agent.remember_github_mode_grant(conversation_id))
    except Exception:                                        # noqa: BLE001
        return False


def _clear_github_mode_grants() -> None:
    """Drop every live per-file approval. Best effort: the agent reads the mode
    file on every use as well, so an off is never outlived by a stale grant."""
    try:
        import jarvis_agent
        jarvis_agent.forget_github_mode_grants()
    except Exception:                                        # noqa: BLE001
        pass


def github_mode_view(*, here: bool = False) -> dict:
    """The `github_mode` object the desktop and the phone read.

    THE SHAPE IS THE LEAD'S CONTRACT (2026-11-25) - exactly `on`,
    `can_enable`, `effect` and `where`, in that order, beside `github_group` -
    because the desktop row, the phone row and the API page are built against
    it. `on` is the mode file's own answer (never a guess); `can_enable` is the
    route's PC-only rule (ON is requested from the PC; OFF is instant from
    either app); `effect` and `where` are the one-line sentence and the place it
    changes, in the words the card uses. `github_group` carries the extra
    `id`/`waiting`/`last` keys because its row predates the mode; this one
    deliberately does not, so a reader cannot come to depend on a key the two
    apps were not written against.
    """
    return {"on": _github_mode_on(),
            "can_enable": bool(here),
            "effect": GITHUB_MODE_EFFECT,
            "where": GITHUB_MODE_WHERE}


def _github_mode_finish(pid: str, outcome: str, why: str = "") -> None:
    """Record how the mode's card ended, for the payload's last line."""
    with _T_LOCK:
        if pid and _T_STATE["pending"].get("id") == pid:
            _T_STATE["pending"].clear()
        if pid:
            _T_STATE["withdrawn"].discard(pid)
        if pid and _T_STATE["latest"].get("id") not in (None, pid):
            return
        _T_STATE["last"].clear()
        _T_STATE["last"].update(outcome=outcome, tool=GITHUB_MODE_ID, why=why,
                                at=time.time(),
                                message=GITHUB_MODE_LAST_WORDS.get(outcome, ""))
    _audit("asks_first.github_mode.card", {"outcome": outcome})


def set_github_mode(on, *, gate_check=None, tier_of=None, conversation_id: str = "",
                    write: Optional[Callable] = None,
                    guard: Optional[Callable[[], bool]] = None) -> tuple:
    """Turn full GitHub mode ON (ONE card) or OFF (at once). -> (status, body).

    THE ONE WRITER of the mode, shared by the two doors the owner asked for:
    the Settings row (`POST /api/asks_first/tools` with
    `{"tool": "github_mode"}`) and the chat tool (`jarvis_agent.github_mode`,
    which is the chat door). Neither door can loosen anything else.

    ON is a loosening - it offers twenty tools, lets a GitHub-shaped question
    reach the cloud with no per-turn yes, and removes the per-file fix card in
    one chat - so it raises ONE `github_mode` card and writes NOTHING before a
    person approves it. The tier must be "ask": a looser line switches the
    feature off rather than remove the card (the same rule every MUST_ASK
    action keeps), and the card is PC-only at approval time
    (`jarvis_owner_check.PC_ONLY_ACTIONS`).

    OFF is a tightening and is instant, from either app, with no card: the file
    goes off first, every live per-file approval is dropped, and the twenty
    tools are removed by the group's own writer. A settings file that refuses
    the last step says so in the answer instead of pretending.

    `conversation_id`, when the door has one (every chat turn does), is what the
    per-file approval is scoped to. Without one - the Settings row - the mode
    still turns on, and the card says plainly that the per-file approval was
    NOT given. `guard`, when given, is asked after an approved verdict and
    before the writes; True means the request was withdrawn meanwhile (OFF was
    pressed while the card waited) and nothing is written.
    """
    want = bool(on)
    write = write or (lambda t, on: set_tools_enabled(t, on))
    tier_of = tier_of or _tier
    now = _github_mode_on()
    if want == now:
        return 200, {"ok": True, "on": now, "changed": False, "card": False,
                     "message": ("Full GitHub mode is already on." if want else
                                 "Full GitHub mode is already off."),
                     "github_mode": github_mode_view()}
    if want:
        t = tier_of(GITHUB_MODE_ACTION)
        if t != "ask":
            return 503, {"ok": False, "on": False, "changed": False, "card": False,
                         "error": (f"{GITHUB_MODE_ACTION} is tier {t!r} in "
                                   f"jarvis-framework.toml; turning full GitHub mode on "
                                   f"needs a person to say yes, so it must be 'ask'")}
        with_chat = bool(conversation_id)
        words = _github_mode_card(with_chat)
        detail = {"text": words, "what": "turn on full GitHub mode",
                  "setting": GITHUB_MODE_ID, "to": True, "leaves_this_pc": True}
        try:
            v = (gate_check or _gate)(GITHUB_MODE_ACTION, detail, words)
        except Exception as exc:                             # noqa: BLE001
            return 503, {"ok": False, "on": False, "changed": False, "card": False,
                         "error": (f"the approval gate failed "
                                   f"({type(exc).__name__}), so nothing was changed")}
        vtier = getattr(v, "tier", "unknown")
        if vtier != "ask" or not _person_said_yes(v):
            return 200, {"ok": False, "on": False, "changed": False, "card": True,
                         "outcome": str(getattr(v, "outcome", None) or "refused"),
                         "message": ("Not turned on - full GitHub mode stays off, a "
                                     "GitHub question stays on this PC, and every file "
                                     "still asks."),
                         "github_mode": github_mode_view()}
        if guard is not None and guard():
            return 200, {"ok": False, "on": False, "changed": False, "card": True,
                         "outcome": "withdrawn",
                         "message": "The card was withdrawn before it was answered, so "
                                    "nothing changed.",
                         "github_mode": github_mode_view()}
        try:
            _write_mode_state(True, write)
        except TierFileError as exc:
            return 409, {"ok": False, "on": False, "changed": False, "card": True,
                         "error": str(exc) + ".",
                         "github_mode": github_mode_view()}
        except _GithubModeWriteError as exc:
            return 503, {"ok": False, "on": False, "changed": False, "card": True,
                         "error": str(exc) + ".",
                         "github_mode": github_mode_view()}
        except Exception as exc:                             # noqa: BLE001
            return 500, {"ok": False, "on": False, "changed": False, "card": True,
                         "error": f"could not turn it on ({type(exc).__name__})",
                         "github_mode": github_mode_view()}
        granted = _record_github_mode_grant(conversation_id) if conversation_id else False
        _audit("asks_first.github_mode.enabled",
               {"granted": bool(granted), "chat": bool(conversation_id)})
        return 200, {"ok": True, "on": True, "changed": True, "card": True,
                     "granted": bool(granted), "chat": bool(conversation_id),
                     "message": _github_mode_on_words(bool(conversation_id), bool(granted)),
                     "github_mode": github_mode_view()}
    # OFF: instant, cardless, from either app.
    note = ""
    try:
        _write_mode_state(False, write)
    except TierFileError as exc:
        note = (" The standing yes is gone and every card is back, but the twenty tools "
                "could not be removed from your settings file: " + str(exc).lower()
                + ". Switch the group off on this page to hide them.")
    except Exception as exc:                                 # noqa: BLE001
        note = (f" The standing yes is gone and every card is back, but the twenty tools "
                f"could not be removed from your settings file "
                f"({type(exc).__name__}). Switch the group off on this page to hide them.")
    _clear_github_mode_grants()
    _audit("asks_first.github_mode.disabled", {})
    return 200, {"ok": True, "on": False, "changed": True, "card": False,
                 "message": GITHUB_MODE_OFF_WORDS + note,
                 "github_mode": github_mode_view()}


def _github_mode_decide(pid: str, conversation_id: str, gate: Callable,
                        tier_of: Callable, write: Callable) -> None:
    """The Settings door's card, waited on in its own thread (the shape
    `_tools_decide` uses: the HTTP request answers "waiting", the person
    answers the card, and the mode is written only then)."""
    def withdrawn() -> bool:
        with _T_LOCK:
            return pid in _T_STATE["withdrawn"]

    code, body = set_github_mode(True, gate_check=gate, tier_of=tier_of,
                                 conversation_id=conversation_id, write=write,
                                 guard=withdrawn)
    body = body if isinstance(body, dict) else {}
    outcome = str(body.get("outcome") or "")
    if body.get("changed"):
        outcome = "enabled"
    elif not outcome:
        outcome = "failed" if not body.get("ok") else "refused"
    _github_mode_finish(pid, outcome, str(body.get("error") or "")[:200])


def request_github_mode(body, *, peer=None, local=None, gate: Callable,
                        tier_of: Callable, spawn: Callable, write: Callable,
                        armed: Callable[[], bool],
                        here: Optional[bool] = None) -> tuple:
    """`POST /api/asks_first/tools {"tool": "github_mode", "enabled": ...}`.

    ON may be REQUESTED from either app (since 2026-12-13; it was 403 `pc_only`
    from a phone before), and raises ONE `github_mode` card - a phone's yes is
    its own signed fingerprint or PIN. OFF is
    instant and cardless from either app. `conversation_id` in the body is
    optional and only the apps that have one send it; without it the per-file
    approval is not given and the card says so.
    """
    enabled = bool(body.get("enabled")) if isinstance(body, dict) else False
    cid = str((body or {}).get("conversation_id") or "") if isinstance(body, dict) else ""
    if not enabled:
        # OFF: withdraw a waiting card first, then turn it off. Instant, no card.
        with _T_SWITCH:
            with _T_LOCK:
                p = _T_STATE["pending"]
                if p and real_tool(str(p.get("tool") or "")) == GITHUB_MODE_ID:
                    _T_STATE["withdrawn"].add(p["id"])
                    p.clear()
            code, out = set_github_mode(False, write=write)
        if code == 200:
            _github_mode_finish("", "disabled")
        return code, out
    # Either app may ASK (2026-12-13); github_mode is always checked, so a
    # phone's yes is its signed fingerprint or PIN (see PHONE_APPROVES).
    on_pc = _here(here, peer, local)
    if _github_mode_on():
        return 200, {"ok": True, "changed": False,
                     "message": "Full GitHub mode is already on.",
                     "github_mode": github_mode_view(here=True)}
    if not armed():
        return 503, {"ok": False, "error": TOOLS_NO_OWNER_CHECK}
    t = tier_of(GITHUB_MODE_ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": (
            f"{GITHUB_MODE_ACTION} is tier {t!r} in jarvis-framework.toml; turning full "
            f"GitHub mode on needs a person to say yes, so it must be 'ask'")}
    with _T_LOCK:
        if _T_STATE["pending"]:
            return 409, {"ok": False, "error": "A card to offer a tool is already "
                                               "waiting - answer it first."}
        pid = uuid.uuid4().hex
        _T_STATE["pending"].update(id=pid, tool=GITHUB_MODE_ID, since=time.time())
        _T_STATE["latest"]["id"] = pid
    try:
        spawn(lambda: _github_mode_decide(pid, cid, gate, tier_of, write))
    except Exception:                                        # noqa: BLE001
        with _T_LOCK:
            _T_STATE["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    if not on_pc:
        return 202, {"ok": True, "waiting": True,
                     "github_mode": github_mode_view(here=False),
                     "message": ("Waiting for your approval. " + PHONE_APPROVES
                                 + ", and full GitHub mode is on.")}
    return 202, {"ok": True, "waiting": True,
                 "github_mode": github_mode_view(here=True),
                 "message": ("Waiting for your approval. Approve the card on this PC - it "
                             "asks Windows Hello - and full GitHub mode is on.")}




def normalise_enabled(names) -> set:
    """[tools].enabled as a set, with legacy saved names read as the real tool."""
    out = set(names or [])
    for old, new in LEGACY_TOOL_NAMES.items():
        if old in out:
            out.add(new)
    return out

#: The approval card for offering one of them. It is NOT on
#: jarvis_owner_check.PC_ONLY_ACTIONS: since the owner's ruling of 2026-11-10
#: the phone may approve it too, and it is a RISKY card instead (the gate's
#: own `_RISK` row in jarvis_gate.py), so the PC asks Windows Hello and the
#: phone needs its own signed approval.
ENABLE_TOOL_ACTION = "enable_reading_tool"

#: Never loosened from an app, whatever else changes: anything that leaves
#: the PC, deletes, sends, spends, moves a lock or a door, touches secrets
#: or loosens a security or privacy setting - and the actions whose module
#: accepts only "ask". test_asks_first.py checks SWITCHABLE never meets it.
HARD_LIMITS = frozenset({
    "send_email", "draft_email", "tidy_inbox", "spend_money", "delete_file",
    "delete_calendar_event", "edit_calendar_event", "delete_joplin_note", "delete_logseq_page", "edit_joplin_note",
    "edit_logseq_page", "run_shell_on_host", "control_computer", "control_phone",
    "control_browser", "home_control", "post_to_external_service", "open_public_tunnel",
    "search_the_web", "web_research", "research_authenticated",
    "write_notes_after_outside_text", "change_own_config", "modify_own_code",
    LOOSEN_ACTION, "stop_asking_before_every_web_search", "web_search_enable", "learning_enable",
    # What needs a card, a second yes, or Windows Hello, changed by talking to
    # Atlas (jarvis_approval_policy.py, the owner's ask of 2026-11-05). The
    # card THAT changes a loosening must itself always ask: a looser line
    # would make "stop asking" cardless, which is the whole rule inverted.
    "change_approval_policy",
    "learning_auto_enable", "learning_sensitive_enable",
    "learning_paraphrase_enable", "learning_suggestions_enable", "history_enable",
    "second_card_enable", "second_card_browser_enable", "second_card_combined_enable",
    "second_card_third_assign", "chat_card_pin", "screen_picture_enable", "obscura_enable",
    "big_model_enable", "custom_voice",
    "better_voice_enable", "download_model", "switch_model", "models_create",
    "schedule_repeat", "wiki_update", "memory_manage", "user_profile_manage",
    # reminder-actions.patch (2026-10-27): Scheduler._fire_action refuses any
    # tier but "ask" for a reminder's own action, the same shape as
    # schedule_repeat above - a looser line switches the action off, not the
    # card - so it is never loosened from an app.
    "schedule_action",
    "agent_spawn", "agent_kill", "execute_pending_actions", "unclassified_tool",
    "watch_notifications_enable", ENABLE_TOOL_ACTION, "restore_backup", "check_tool_updates",
    # The price and flight radar's ONE switch (2026-11-27): jarvis_price_radar
    # refuses to raise the card at any tier but "ask" (a looser line would hide
    # the only consent for outbound page reads), the same shape as
    # web_search_enable above - so it is never loosened from an app.
    "price_radar_enable",
    # The product check's ONE switch (2026-12-03): the module refuses to raise
    # the card at any tier but "ask", so the page never offers to loosen it.
    "product_check_enable",
    # The pull request worker's ONE switch (2026-12-15): the same shape.
    "pr_worker_enable",
    # Making a new office file (jarvis_office.py, 2026-12-09): ONE card showing the full
    # text; a looser line would hide the only consent for a file write, so never loosened.
    "office_create_file",
    # Turning a recording into a NEW transcript file (jarvis_transcripts.py, 2026-12-12): ONE card
    # per recording or per folder; the module refuses any other tier, so the page never offers to loosen it.
    "recording_transcript_write",
    # Atlas's trash bin (jarvis_trash.py, 2026-12-13): deleting things in it for good (ONE card
    # listing every item) and a shorter keep time (ONE card naming what goes sooner). The module
    # refuses either at any tier but "ask", so the page never offers to loosen them.
    "trash_delete_for_good",
    "trash_keep_shorter",
    # Naming the speakers in a transcript (jarvis_transcripts.py step 3, 2026-12-12): ONE card per
    # transcript; the module refuses any other tier, so the page never offers to loosen it.
    "transcript_speaker_names",
    # Making a clean copy of a transcript (jarvis_transcripts.py step 4, 2026-12-12): ONE card each;
    # the module refuses any other tier, so the page never offers to loosen it.
    "transcript_clean_write",
    # Making a Word draft of a book from transcripts (jarvis_transcripts.py step 5, 2026-12-12): ONE card each;
    # the module refuses any other tier, so the page never offers to loosen it.
    "family_book_write",
    # A locked view copy (jarvis_view_copy.py, 2026-12-26): ONE card per copy, listing every item. The
    # module refuses any other tier, so the page never offers to loosen it.
    "make_view_copy",
    # The roadmap (jarvis_roadmap.py, 2026-12-16): ONE card before anything is pushed to the
    # public repository; the module refuses any tier but a person's yes.
    "roadmap_push",
    # Locking or unlocking a private file (jarvis_lock_card.py, 2026-12-11): ONE card per change;
    # locking is stricter, but unlocking is looser and both ride the one action, so never loosened.
    "lock_private_file",
    # Undoing a tool update (jarvis_tool_updates.py, 2026-12-13): ONE card listing every package
    # and the version it goes back to; the module refuses any other tier, so never loosened.
    "tool_update_undo",
    # Updating Atlas itself (2026-10-26): the module refuses anything but a
    # person's yes, and the card replaces this PC's executable and patches the
    # folder Atlas runs from. It must never become a standing yes.
    "desktop_update",
    "app_merge_change",
    # The app builder's last two steps (2026-10-30): a Gradle build on this PC
    # and an install on the phone. Both refuse any tier but "ask", and a "no"
    # must never become a standing rule (jarvis_gate._NO_RULE_FROM_DENIAL).
    "app_build_android", "app_install_android",
    "run_plan", "phone_notifications_read", "browser_form_submit", "topic_loosen", "referee_tick",
    # A saved website login's first use (jarvis_web_tasks.py, 2026-12-20): ONE
    # card per site, ever; a looser line would type a login nobody was asked
    # about, so it must stay "ask" and is never loosened from an app.
    "use_site_login",
    # The PAY card (jarvis_web_tasks.py part 5, 2026-12-20): one card per
    # payment, never a standing yes.
    "browser_pay_saved_card",
    "chat_tags_suggest_on", "chat_tag_suggest", "chat_notes_on", "email_notes_on",
    "chatbot_session", "memory_forget_range", "conversation_clear",
    "history_purge",
    "storage_cleanup", "file_cleanup_recycle", "pair_device", "unretire_shared_key",
    "register_approval_key",
    # Cleaning up duplicate/inactive devices (jarvis_devices.py, Gemini's
    # ruling 5.6, 2026-11-21): the route refuses any tier but "ask", so this
    # page must name it - removing pairing rows must never become a standing
    # yes. It is a one-off action the owner starts from Settings, Devices.
    "devices_cleanup",
    # Removing a model (jarvis_model_disk.py, 2026-12-21): it cannot be undone
    # except by downloading again, and the module refuses any tier but "ask".
    "remove_model",
    # Moving a model between drives (2026-12-26): asks every time.
    "move_model",
    "support_chat", "support_offer", "youtube_captions_read", "quiz_cloud_grade",
    "cloud_review", "live_cloud_voice", "live_cloud_tool_result",
    "read_web_page", "read_web_pages", "web_archive",
    # One outside skill download (jarvis_skill_import.py, 2026-12-19): the
    # module refuses any tier but "ask", so a card for it is always ONE card.
    "skill_market_fetch",
    # Replacing Ollama (jarvis_ollama_update.py, 2026-12-21): one card each time.
    "update_ollama",
    # The owner's uncensored opt-ins (jarvis_optin_models.py, the owner's OWN
    # decision of 2026-10-10, Decision 5): both modules refuse any tier but
    # "ask", so turning either one on is always ONE card and this page has to
    # name them. Neither leaves this PC; the module refuses outright if the
    # model store is not on this PC.
    "uncensored_models_enable", "fiction_roleplay_enable",
    # A file arriving from another device (jarvis_upload.py, 2026-11-05; the
    # owner's ask: "upload any documents through the jarvis app ... fully
    # processed as if I was uploading it to the jarvis desktop"). The module
    # refuses any tier but "ask" for its own card, so this page must name it -
    # and a standing "yes to any file from any device" is exactly the bulk
    # approval rule 4 forbids, which is why it is on this list as well.
    "receive_uploaded_document",
    # Picture conversion (jarvis_image_convert.py, 2026-11-18): writes ONE new
    # file on this PC per conversion, and its prepare() refuses any tier but
    # "ask" - a file write must never be possible with nobody asked.
    "convert_images",
    # Full GitHub mode (2026-11-25): its own module refuses any tier but "ask"
    # before raising the card, so this page must name it, and it is never
    # loosenable from an app for the same reason as change_approval_policy
    # above - it is the one card that removes a card.
    GITHUB_MODE_ID,
})

#: Actions whose own module refuses anything but "ask" (a looser line
#: switches the feature off rather than removing the card) - the toml's
#: "Must stay 'ask'" lines, and the gate actions of NEEDS_A_PERSON's tools.
MUST_ASK = frozenset({
    "send_email", "tidy_inbox", "run_shell_on_host", "control_computer", "control_phone", "control_browser",
    "home_control", "web_research", "research_authenticated", "write_notes_after_outside_text",
    "search_the_web", "stop_asking_before_every_web_search", "web_search_enable", "schedule_repeat",
    # reminder-actions.patch (2026-10-27): the toml's own "Must stay 'ask'"
    # line for schedule_action, and the scheduler refuses anything else.
    "schedule_action",
    "models_create", "second_card_enable", "second_card_browser_enable",
    "second_card_combined_enable", "second_card_third_assign", "chat_card_pin",
    "screen_picture_enable",
    "obscura_enable", "big_model_enable", "learning_enable", "learning_auto_enable", "learning_sensitive_enable",
    "learning_paraphrase_enable", "learning_suggestions_enable", "history_enable",
    "custom_voice", "better_voice_enable", "change_own_config", "modify_own_code",
    "wiki_update", LOOSEN_ACTION, "watch_notifications_enable", ENABLE_TOOL_ACTION,
    # The card that loosens one of the three policy dimensions
    # (jarvis_approval_policy.py, 2026-11-05). Its own module refuses a tier
    # other than "ask" before raising it, and this line is the page's half of
    # the same promise: it can never become a standing yes.
    "change_approval_policy",
    "restore_backup", "check_tool_updates", "desktop_update", "run_plan",
    "phone_notifications_read",
    "browser_form_submit", "use_site_login", "browser_pay_saved_card", "topic_loosen",
    "referee_tick", "chat_tags_suggest_on", "chat_notes_on", "email_notes_on",
    "chat_tag_suggest",
    "chatbot_session", "memory_forget_range", "conversation_clear",
    "history_purge",
    "storage_cleanup", "file_cleanup_recycle", "pair_device", "unretire_shared_key",
    "register_approval_key", "app_merge_change",
    # Gemini's ruling 5.6 (2026-11-21): the device-list cleanup route refuses
    # any tier but "ask" rather than take a looser line as consent.
    "devices_cleanup",
    "app_build_android", "app_install_android",
    "support_chat", "support_offer", "youtube_captions_read", "quiz_cloud_grade",
    "cloud_review", "live_cloud_voice", "live_cloud_tool_result",
    "read_web_page", "read_web_pages", "web_archive",
    # One outside skill download (jarvis_skill_import.py, 2026-12-19): the
    # module refuses any tier but "ask", so a card for it is always ONE card.
    "skill_market_fetch",
    "update_ollama",
    # The owner's uncensored opt-ins (2026-10-10, Decision 5): each module's
    # request() refuses a tier other than "ask" outright (503, no card), the
    # same shape phone_notifications_read already has.
    "uncensored_models_enable", "fiction_roleplay_enable",
    # A file arriving from another device (jarvis_upload.py, 2026-11-05): its
    # card is raised at `begin`, before a byte is written, and `request_begin`
    # refuses anything but tier "ask" rather than take a looser line as consent.
    "receive_uploaded_document",
    # Picture conversion (jarvis_image_convert.py, 2026-11-18; the owner's "to
    # pdf from an image"): ONE new file per conversion, and prepare() refuses
    # any tier but "ask" before the card, so it really does ask every time.
    "convert_images",
    # Full GitHub mode (2026-11-25): `set_github_mode` refuses a tier other than
    # "ask" BEFORE it raises the card, so a looser line switches the feature off
    # rather than removing the card. The page says "Always asks" for it.
    GITHUB_MODE_ID,
})

#: The page's groups, in order: (title, [action or fixed-row id]). A fixed
#: row (FIXED) has no tier: the owner decided it and the code does it.
GROUPS = (
    ("Reading your own things", ["calendar_read", "email_read", "notes_search", "home_read",
                                 "read_files_readonly",
                                 # M7 (2026-10-18): a sandbox run that reads the
                                 # files the owner listed raises its own card, so
                                 # the page must name it. Its shipped tier is
                                 # "ask"; there is no switch (it is not on LOOSE),
                                 # so the honest note is NOTE_FILE - going looser
                                 # would be a hand edit of the settings file.
                                 "sandbox_file_run",
                                 "read_joplin_note",
                                 "read_logseq_page",
                                 # The Story desk look-up from chat (2026-12-26).
                                 "story_look"]),
    ("Writing your notes", ["append_obsidian_daily", "append_logseq_journal",
                            "create_joplin_note", "create_logseq_page", "edit_joplin_note",
                            "edit_logseq_page", "delete_joplin_note", "delete_logseq_page",
                            "write_notes_after_outside_text", "wiki_update",
                            # A Notion export into an Obsidian vault
                            # (jarvis_notion_obsidian.py, 2026-10-16): it writes a NEW
                            # tree of the owner's own files into a vault that is on no
                            # approved-folder list, so its route asks on ONE card before
                            # anything is brought in and `import_notion_export` is that
                            # module's own GATE_ACTION. It sits here with the writes to
                            # the vault, not with the reads: what it makes is notes. Its
                            # tier is the file's own "ask" line ([autonomy.tiers]), and
                            # the page must name it because a card can - the other half
                            # of test_card_words.py's "every action a shipped module asks
                            # under". It is deliberately NOT in MUST_ASK: this module
                            # calls jarvis_gate.check and does not refuse a looser tier
                            # itself, so "Always asks" would be a claim the code does not
                            # keep. No switch either, so the honest note is NOTE_FILE -
                            # loosening this one is a hand edit, not an app setting.
                            # The Phase-2 Obsidian vault organizer
                            # (jarvis_vault_organizer.py, 2026-10-20): its writer
                            # changes the owner's own notes and folder shape under ONE
                            # card for the whole batch, after a read-only plan the owner
                            # saw. Like the converter's row it sits with the writes to
                            # the vault, its tier is the file's own "ask" line, and it
                            # is NOT in MUST_ASK for the same reason (the module calls
                            # jarvis_gate.check and does not refuse a looser tier
                            # itself). The plan route raises NO card at all.
                            # "Send a file to the phone" (2026-10-31, Gemini Q7):
                            # ONE file a card, up to 2 GB, fetched in 1 MiB
                            # pieces; one completed transfer uses the link up.
                            # "Protected from Atlas" (jarvis_protection.py,
                            # 2026-10-31): adding changes what Atlas may touch
                            # and removing is loosening, so both are ONE card
                            # every time. Their tier is the shipped "ask" line;
                            # because the gate has no risk row for a drop-in
                            # action it forces them to ask regardless. NOT in
                            # MUST_ASK: the module's own keep-out check is the
                            # refusal, and its card is the only yes.
                            # The Obsidian notes editor (jarvis_notes_edit.py,
                            # 2026-10-31; the owner's "the whole vault, both
                            # apps"): one save replaces the WHOLE text of one
                            # note in his own vault, so it is ONE card every
                            # time. Its tier is the shipped "ask" line; because
                            # the gate has no risk row for a drop-in action it
                            # forces it to ask regardless. NOT in MUST_ASK: the
                            # module does not refuse a looser tier itself.
                            "import_notion_export", "organize_obsidian_vault",
                            "send_file_to_phone",
                            "calendar_write",
                            "story_add",
                            "protect_item", "unprotect_item",
                            "edit_vault_note",
                            # Deleting notes (jarvis_notes_edit.py, 2026-11-23;
                            # the owner's "i want Atlas to be able to delete
                            # obsidian notes, even multiple at a time. but it
                            # will always require a card with fingerprint or
                            # windows hello confirmation"): up to twenty notes
                            # leave the vault on ONE card that names every one.
                            # Its own risk row says only Atlas's Trash can put one back
                            # (the bytes survive in the vault's .trash, which
                            # Obsidian hides), so the card needs Windows Hello or
                            # the asking phone's fingerprint - the owner asked for
                            # both. Its tier is the shipped "ask" line, and it is
                            # NOT in MUST_ASK for the same reason as the row above:
                            # the module raises its card through jarvis_gate.check
                            # and does not refuse a looser tier itself. There is no
                            # app switch (it is not on LOOSE), so the honest note is
                            # NOTE_FILE - loosening this one is a hand edit, not an
                            # app setting.
                            "delete_vault_notes",
                            # Emptying the vault's own .trash folder
                            # (jarvis_notes_edit.py, 2026-11-25; the owner's "full
                            # control ... with deletions requiring a card of
                            # approval"). This is the ONE note action that really
                            # destroys bytes - the files are unlinked, no Undo, no
                            # File Guardian copy (the trash IS the copy) - so its
                            # risk row is ("no", "local") and its own card lists
                            # every file with its age before anything goes. Its
                            # tier is the shipped "ask" line, and it is NOT in
                            # MUST_ASK for the same reason as the two rows above:
                            # the module raises its card through jarvis_gate.check
                            # and does not refuse a looser tier itself. No app
                            # switch either, so the honest note is NOTE_FILE.
                            "empty_vault_trash",
                            # Atlas's trash bin (jarvis_trash.py, 2026-12-13): deleting
                            # things in it for good, and a shorter keep time - one card
                            # each, never loosened (HARD_LIMITS).
                            "trash_delete_for_good", "trash_keep_shorter",
                            # The roadmap (2026-12-16): pushing a change to it.
                            "roadmap_push"]),
    ("Timers and reminders", ["fixed:timers", "todo_add", "fixed:repeats", "fixed:goals",
                              "referee_tick", "schedule_repeat",
                              # reminder-actions.patch (2026-10-27): a reminder
                              # may carry ONE action, and the kind that ACTS
                              # (`run-task`, the morning briefing) raises this
                              # ONE card at the moment the reminder goes off,
                              # every time it goes off - so the page promises
                              # to name it. Its toml line says "Must stay 'ask'"
                              # and the scheduler refuses any other tier, so it
                              # is in MUST_ASK and HARD_LIMITS as well.
                              "schedule_action"]),
    ("Your smart home", ["fixed:lights", "home_control"]),
    # Trust levels for phone control (2026-12-12): the two kinds of harmless
    # phone step the owner chose to run without a card, each its own switch.
    ("Your phone", ["phone_everyday", "phone_screen_read"]),
    ("Your PC", ["computer_read_named"]),
    # Projects (the owner's decision of 2026-09-28; jarvis_projects.py). Its
    # two cards are change_own_config cards, decided in the code; these rows
    # say so in plain words (the Projects feature audit, 2026-09-28).
    ("Projects", ["fixed:projects", "fixed:project_share", "fixed:project_unmark",
                  "fixed:app_tasks"]),
    ("Email and calendar", ["draft_email", "send_email", "tidy_inbox", "edit_calendar_event",
                            "delete_calendar_event",
                            # The Google Calendar sign-in's ONE write action
                            # (2026-10-28, jarvis_google_calendar.ACTION_WRITE):
                            # created, changed or deleted, ONE event, one card
                            # each. Added at the 2026-10-28 integration merge -
                            # test_asks_first.py requires every action a card can
                            # name to have a row on this page.
                            "google_calendar_write",
                            # Google Tasks' one write action (2026-12-10,
                            # jarvis_google_tasks.ACTION_WRITE): one card per task.
                            "google_tasks_write",
                            # Connecting a MAILBOX (jarvis_connect_account.py's
                            # Gmail row, DEF-096, 2026-11-25). A GATE ACTION
                            # rather than a tool, and a card can name it
                            # (`_RISK["connect_mail"]`), so the page promises it
                            # a row - the other half of what test_card_words.py
                            # requires. It sits beside the mail tools it
                            # configures: the switch on this row writes the very
                            # `[autonomy.tiers] connect_mail` line that
                            # `jarvis_connect_account.tier_problem()` reads, and
                            # that module refuses to raise the card at any tier
                            # but "ask".
                            "connect_mail"]),
    ("The internet", ["search_the_web",
                      # The conversation-scoped web-search approval and its
                      # instant stop (jarvis_agent.py, the owner's ask of
                      # 2026-11-01; JARVIS-API section 175). Both are actions a
                      # card can be raised under, so both are rows on this page:
                      # the grant is the ONE card that stands in for
                      # search_the_web for the rest of one chat, and the stop is
                      # the instant revocation (tier "auto", so its row says it
                      # does not ask). Neither has an app switch: the page lists
                      # the actions, and the two TOOLS are switched in "Safety
                      # and sharing" below.
                      "grant_web_search_conversation", "revoke_web_search_grant",
                      # The plan card for one job, and trusted mode's opening
                      # card (2026-12-23; jarvis_trusted.py).
                      "github_plan", "github_trusted_mode",
                      "web_search_enable", "web_research", "research_authenticated",
                      # The price and flight radar's ONE switch (jarvis_price_radar.py,
                      # 2026-11-27). A card can name it, so the page names it
                      # (test_asks_first.py); the switch writes the settings file's
                      # own [price_radar] enabled line only after that card.
                      "price_radar_enable",
                      # The product check's ONE switch (jarvis_product_check.py,
                      # 2026-12-03). A card can name it, so the page names it.
                      "product_check_enable",
                      # The pull request worker's ONE switch (jarvis_pr_worker.py, 2026-12-15).
                      "pr_worker_enable",
                      # Making a new office file (jarvis_office.py, 2026-12-09): a card can name it.
                      "office_create_file",
                      # A recording into a NEW transcript file (jarvis_transcripts.py, 2026-12-12).
                      "recording_transcript_write",
                      # Naming a transcript's speakers (jarvis_transcripts.py step 3, 2026-12-12).
                      "transcript_speaker_names",
                      # Making a clean copy of a transcript (jarvis_transcripts.py step 4, 2026-12-12).
                      "transcript_clean_write",
                      # Making a Word draft of a book from transcripts (jarvis_transcripts.py step 5, 2026-12-12).
                      "family_book_write",
                      # A locked view copy (jarvis_view_copy.py, 2026-12-26).
                      "make_view_copy",
                      # Locking or unlocking a private file (jarvis_lock_card.py, 2026-12-11).
                      "lock_private_file",
                      # Undoing a tool update (jarvis_tool_updates.py, 2026-12-13).
                      "tool_update_undo",
                      "control_browser", "browser_form_submit", "use_site_login",
                      "browser_pay_saved_card",
                      "obscura_enable",
                      "post_to_external_service",
                      "open_public_tunnel",
                      "news_read", "page_read", "read_web_page", "read_web_pages", "web_archive",
                      "job_page_read",
                      # Deep research (jarvis_deep_research.py, 2026-12-12): two cards per report.
                      "deep_research_search", "deep_research_read",
                      # Overnight research (jarvis_overnight.py, 2026-12-15): ONE card
                      # names tonight's question; the search runs after it is approved.
                      "overnight_research",
                      # Bedtime work (jarvis_bedtime.py, 2026-12-27): ONE card names
                      # every task and search word before a night's work starts.
                      "bedtime_work",
                      # Mini agents (jarvis_helpers.py): two questions per job at most (2026-12-24).
                      "helpers_start", "helpers_start_web", "helpers_read",
                      # Cloud help for one mini agent (2026-12-26): ONE card each time.
                      "helpers_cloud_help",
                      # Booking and buying (jarvis_payments.py, 2026-12-12): one card each, always.
                      "payments_enable", "purchase_page_read", "purchase_approve",
                      # The product check (jarvis_product_check.py, 2026-11-04):
                      # ONE PC-only card per Amazon product page, read once in
                      # the owner's own signed-in browser. A card can name it, so
                      # the page names it (test_asks_first.py); there is no app
                      # switch - the tool's own door is [product_check] enabled.
                      "product_check",
                      "github_read", "chatbot_session",
                      # Your own GitHub, on demand (jarvis_github.py, the owner's
                      # decision of 2026-11-03: "Read + actions"). All four are
                      # actions a card can be raised under, so all four are rows
                      # on this page (test_asks_first.py requires it). The READ
                      # is here too, not only the twelve writes: the five reads
                      # share this one row. Since 2026-11-10 it is also a
                      # SWITCHABLE row (LOOSE): the owner decided GitHub reads
                      # should be card-free, so "Read your GitHub" is turned to
                      # don't-ask from this page instead of the old "there is
                      # no switch for this one" dead end. It reads only -
                      # nothing on GitHub changes - and the switch's own note
                      # says so, and says the token is still sent.
                      "github_inspect", "github_comment", "github_open_issue",
                      "github_rerun_workflow",
                      # The one CREATE (2026-11-09, the owner's "create a
                      # repository called Fitness Band"): one new, empty
                      # repository on his own account, one card each. Its own
                      # action, so it has its own row here.
                      "github_create_repo",
                      # The two carded writes of 2026-11-10 (the owner's
                      # "Everything at once"): a merge and a PR-branch push both
                      # raise a card, so both are rows on this page. The cockpit
                      # (github_pr_scan) is a READ and shares github_inspect
                      # above, so it has no row of its own here. `github_fix_write`
                      # (wave 16B) is the fix tool's local write stage: it sends
                      # nothing, but it still raises a card and changes a file the
                      # owner will push, so the page names it too.
                      "github_merge_pr", "github_fix_and_push", "github_fix_write",
                      # The 2026-11-10 22:30/23:00 actions: each can be the
                      # action a card is raised under, so each has its own row
                      # here (the reads share github_inspect above).
                      "github_open_pr", "github_workflow",
                      "github_issue_labels", "github_edit_pr",
                      "github_pr_review", "github_issue_state",
                      # The 2026-11-11 union additions: the GitHub library
                      # search got its own two gate actions (card-free under
                      # `github_search_run` / `github_search_run_authenticated`,
                      # both "auto"; only the search words go to api.github.com),
                      # and the two local review gates are actions a card can
                      # name too. All four are rows here because the page
                      # promises every action a card can name
                      # (test_asks_first.py requires it).
                      "github_search_run", "github_search_run_authenticated",
                      "review_changes", "check_records",
                      "support_chat", "support_offer", "youtube_captions_read", "quiz_cloud_grade",
                      "cloud_review", "live_cloud_voice", "live_cloud_tool_result",
                      # One outside skill download (jarvis_skill_import.py,
                      # 2026-12-19): a card names it, so this page lists it.
                      "skill_market_fetch",
                      # Replacing Ollama (jarvis_ollama_update.py, 2026-12-21).
                      "update_ollama",
                      # The hand-off's own setting (jarvis_handoff_mode.py, the owner's
                      # decision of 2026-10-08): keeping the live picture of one of the
                      # owner's own browser windows on offer for 15 minutes instead of
                      # about a minute is a loosening, so a card can name it on this page.
                      "handoff_keep_offering",
                      # What a captcha does about its browser window
                      # (jarvis_handoff_front.py, the owner's decision of
                      # 2026-10-09): raising that one window takes the owner's
                      # screen and their keyboard away from what they were
                      # doing, which is a loosening, so a card can name it on
                      # this page too.
                      "handoff_bring_to_front",
                      "fixed:handoff"]),
    # Docker (jarvis_docker.py, the owner's request of 2026-10-09,
    # docs/DOCKER-INTEGRATION-DESIGN.md): the containers on Atlas's OWN list,
    # listed and started or stopped on this PC. A start gives Atlas more, so
    # its module refuses any tier but "ask" and it is always ONE card; a stop
    # gives it less and is expected to be instant, but it still goes through
    # the gate and takes tier "ask" on a fresh install (unknown_action_tier),
    # so a card can name it too. The page must name both because a card can:
    # test_card_words.py's "every action a shipped module asks under" put them
    # in jarvis_card_words.TITLES, and this is the other half of that - the
    # page promises every action a card can name.
    ("This PC and your phone", ["run_shell_on_host", "control_computer", "control_phone",
                                "run_plan", "fixed:plugin_start", "fixed:plugin_use",
                                "delete_file", "spend_money", "power_manage",
                                "docker_service_start", "docker_service_stop",
                                "docker_autostart_on",
                                "app_merge_change", "pair_device", "unretire_shared_key",
                                "register_approval_key",
                                # Cleaning up the device list (Gemini's ruling
                                # 5.6, 2026-11-21): the owner starts it with
                                # the button in Settings, Devices; it always
                                # asks, and the card lists the rows that go.
                                "devices_cleanup", "remove_model", "move_model",
                                # The app builder's last two steps (2026-10-30):
                                # ONE card each, on this PC only, and the card
                                # carries the exact command it will run.
                                "app_build_android", "app_install_android",
                                # Recording a phone call (jarvis_call_notes.py,
                                # 2026-11-04): the owner's own keyword asks the
                                # PHONE to record, and the start route raises
                                # this ONE card before a byte is kept. Its tier
                                # is the shipped "ask" line, and the gate also
                                # forces "ask" for an action with no _RISK row,
                                # so the page says "Always asks" honestly. The
                                # note below carries the two promises a card
                                # cannot: nothing leaves this PC, and the feature
                                # itself is off until the settings file says on.
                                "record_call",
                                # Deleting ONE recording (2026-11-05, the
                                # privacy audit's D4): the audio, the transcript
                                # and the row go, behind ONE card of its own at
                                # tier "ask" and PC-only. It cannot be undone, so
                                # the page promises it by name.
                                "delete_call_recording",
                                # Hands-free mode's text message (2026-11-04,
                                # JARVIS-API section 191): the phone sends it from
                                # its own contact list, so it is a phone action. Its
                                # words are jarvis_card_words.TITLES, its tier is the
                                # file's own "ask" line, and it is NOT in MUST_ASK
                                # (the module calls jarvis_gate.check and does not
                                # refuse a looser tier itself).
                                "send_text_message", "send_message",
                                # A file arriving from the owner's phone
                                # (jarvis_upload.py, 2026-11-05): ONE card per
                                # file, raised before a byte is written, and the
                                # card names the file, its size and the folder it
                                # goes into. It sits here with the other cards a
                                # device is the caller for.
                                "receive_uploaded_document",
                                # Picture conversion (jarvis_image_convert.py,
                                # 2026-11-18): ONE card per new file WRITTEN on
                                # this PC - pictures into one PDF, or one picture
                                # saved in another format. The card names every
                                # source and the exact new file, and says plainly
                                # whether the copy is lossless. Its one tier line
                                # is "ask" and the module refuses any other tier,
                                # so the page says "Always asks" honestly.
                                "convert_images"]),
    ("AI models and graphics cards", ["browse_model_catalog", "download_model",
                                      "switch_model", "rollback_model", "models_create", "model_compare_run", "model_test_run",
                                      # The owner's uncensored opt-ins (2026-10-10,
                                      # Decision 5; jarvis_optin_models.py, JARVIS-API
                                      # section 125). Both sit here with the other model
                                      # choices: one offers the abliterated models already
                                      # on this PC, the other sets one model aside for
                                      # fiction and role-play. Both are OFF by default,
                                      # turning either on is ONE card, and neither ever
                                      # changes the everyday assistant.
                                      "uncensored_models_enable", "fiction_roleplay_enable",
                                      "second_card_enable", "second_card_browser_enable",
                                      "second_card_combined_enable", "second_card_third_assign",
                                      "chat_card_pin",
                                      "screen_picture_enable", "big_model_enable",
                                      # Screen history (jarvis_screen_history.py, 2026-12-12):
                                      # OFF by default; ON is ONE card, the module refuses any
                                      # tier but "ask"; off, pause and delete need no card.
                                      "screen_history_on",
                                      # Usage history (jarvis_speed.py, 2026-12-31):
                                      # all analytics logging is opt-in; ON is ONE
                                      # card, off and delete need none.
                                      "usage_history_on"]),
    # Atlas Live (the owner's decision of 2026-09-28; jarvis_live.py): the
    # page promises every action, and starting Live is one (the review of
    # 2026-09-28). Decided in the code: no card, ever.
    ("Talking with Atlas", ["fixed:live", "fixed:screen",
                            # The switch that lets a spoken yes answer a card
                            # (2026-11-04, JARVIS-API section 191): ON is ONE
                            # ask-tier card, OFF is instant and cardless.
                            "handsfree_enable"]),
    ("Atlas's own settings, memory and voice", [
        "change_own_config", "stop_asking_before_every_web_search", "learning_enable",
        "learning_auto_enable", "learning_sensitive_enable",
        "learning_paraphrase_enable", "learning_suggestions_enable", "history_enable",
        "memory_manage", "memory_forget_range", "conversation_clear",
        # Clearing old chats by date (jarvis_history_purge.py, 2026-11-04): it
        # deletes the chats in a range from this PC and erases the words of the
        # facts they taught, so it is a page row - and a hard limit, so the page
        # offers no switch that could loosen it.
        "history_purge",
        # The storage self-scan's ONE tidy (jarvis_storage_health.py, a separate
        # 2026-11-03 drop-in): it deletes temporary files and moves old deploy
        # backups, so its card is a page row the moment the tier line exists -
        # even on a PC whose drop-in folder is not installed yet.
        "storage_cleanup",
        # The file cleaner (jarvis_file_cleaner.py, 2026-12-26): the owner's
        # old pictures to the Recycle Bin, one card a lot.
        "file_cleanup_recycle",
        "user_profile_manage", "custom_voice",
        # Action receipts (jarvis_receipts.py, 2026-10-14): putting ONE recorded
        # change back - what changed, from the receipt Atlas wrote before it
        # changed it. It sits in this group with the other actions over the
        # owner's own data on this PC (`memory_forget_range` is the nearest
        # neighbour), because that is what it acts on. It raises no tier of its
        # own: `[autonomy.tiers]` says "ask" (a line of its own since
        # 2026-10-16; the `unknown_action_tier` it took before that is also
        # "ask") - one card per undo. The page must name it because a card can.
        "undo_action",
        # The blind credential vault (jarvis_vault.py, 2026-10-14): keeping ONE
        # secret under a name, in Windows Credential Manager. It sits in this
        # group because what it acts on is the owner's own accounts and keys on
        # this PC. Like `undo_action` it raises no tier of its own:
        # `[autonomy.tiers]` says "ask" (its own line since 2026-10-16; the
        # `unknown_action_tier` it took before that is also "ask") - ONE card per
        # secret, and a denied, timed-out or refused card stores nothing. The
        # page must name it because a card can.
        "vault_put",
        "better_voice_enable", "watch_notifications_enable", "phone_notifications_read",
        "topic_loosen", "chat_tags_suggest_on", "chat_tag_suggest", "chat_notes_on", "email_notes_on",
        # The chatbot API money limits (chatbot-limits.patch, 2026-10-06): both
        # act on a Settings card, which is why they sit in this group rather
        # than beside spend_money. The page must name them because a card can:
        # raising a limit is a loosening, so it raises ONE card plus Windows
        # Hello on the PC; lowering one only ever spends less, so it asks
        # nothing. Their tiers come from the gate, not from here.
        "raise_api_limit", "lower_api_limit",
        # The terms warning on chatbot cards (jarvis_chatbot_terms.py,
        # 2026-12-26): only switching it OFF raises a card.
        "chatbot_terms_warning_off",
        # The interruption budget (attention-settings.patch, 2026-10-08): ONE
        # action, for the raise only - turning the budget DOWN asks nothing and
        # needs no card, so it has no action of its own. The raise is a
        # loosening (Atlas speaks up more often), so it raises ONE card; the
        # page must name it because a card can. It sits in this group, not
        # beside `power_manage`, because what it changes is an Atlas setting on
        # a Settings card - and its tier comes from the gate, not from here.
        "raise_attention_budget",
        # The limits and frequencies (limits-settings.patch, 2026-10-08): ONE
        # action for every one of them, again for the RAISE only - turning a
        # number down asks nothing. The card names the limit and both numbers,
        # so one page row covers the undo window, jobs at once, what counts as
        # news from a watched project, study questions a day, the
        # new-conversation window and whether a model looks for people and
        # things in what the owner saves. Its tier comes from the gate.
        "raise_a_limit",
        # The voice check's bar (jarvis_limits.py, the owner's decision of
        # 2026-10-08): the ONE limit whose loosening goes DOWN, because a lower
        # bar means more clips count as the owner's voice. So it is the one limit
        # whose card needs a name of its own - `raise_a_limit` says the opposite
        # of what the owner is agreeing to - and the page must name it because a
        # card can. Making the bar stricter asks nothing and has no action of its
        # own, exactly as raising any other row's number does not.
        "lower_the_voice_check_bar",
        "modify_own_code", LOOSEN_ACTION, ENABLE_TOOL_ACTION, "restore_backup",
        # What needs a card, a second yes or Windows Hello, changed by talking
        # to Atlas (jarvis_approval_policy.py, 2026-11-05). This row is the
        # ONE card a loosening raises - the three dimensions themselves are
        # shown under the row they change, and every loosening is approved on
        # this PC with Windows Hello. It sits with the other cards over
        # Atlas's own rules and has no switch: it can never become instant.
        "change_approval_policy",
        # Full GitHub mode (2026-11-25): the owner's "activating github mode
        # needs a card". This row is the page's half of that promise - always
        # asks, no switch, approved on the PC with Windows Hello - and it sits
        # with the other cards over Atlas's own rules. Its on/off state and the
        # one-line effect are drawn from the separate `github_mode` payload
        # object (tools_status), not from this row: this one says the CARD
        # exists, that one says whether the mode is on.
        GITHUB_MODE_ID,
        "check_tool_updates",
        # "Update Atlas" asked in chat (2026-10-26; jarvis_quick.py's
        # `desktop_update` card, run by the desktop's own update.rs): the one
        # card that replaces this app and patches the folder Atlas runs from.
        # It sits here with the other cards over Atlas's own code. Its module
        # refuses any tier but "ask", so it is in MUST_ASK too, and it has no
        # switch on this page for that reason - it can never become instant.
        "desktop_update",
        # Learning from a Reject click (the owner's decision of 2026-10-10;
        # jarvis_gate.py's _propose_constraint_from_denial). It raises no card
        # of its own - a "no" is the decision - so this is a fixed row, and the
        # page must name it because rule 3 of docs/RULE-FLEXIBILITY.md asks for
        # every relaxation to be findable in one place. Entry 003 there is the
        # written record: a rejection carries none of the owner's words, so the
        # rule is Atlas's guess, marked as one, for the owner to Keep or
        # Discard. It sits in this group because what it changes is what Atlas
        # may learn, beside the other learning settings.
        "fixed:playbook_rejection"]),
    ("Other", ["agent_spawn", "agent_kill", "execute_pending_actions", "unclassified_tool"]),
)

#: The fixed rows: (title, says, note).
FIXED = {
    "fixed:projects": ("Make, change or delete a project, and log your own numbers",
                       SAYS_NO_CARD,
                       "Your own taps or words. Deleting asks \"are you sure?\" in the app. A "
                       "coding project's folder and a benchmark's command are set on the PC "
                       "only."),
    "fixed:project_share": ("Make a project Shareable", "Asks you first, every time",
                            "Turning it off is instant. Nothing from a project is sent "
                            "anywhere yet."),
    "fixed:project_unmark": ("Take a private mark off a benchmark",
                             "Asks when Atlas made the mark",
                             "A mark you added yourself comes off at once. Afterwards its "
                             "numbers may be read aloud."),
    # An app Atlas builds, inside a project (jarvis_apps.py): everything short
    # of adding the change is a copy of the app that nothing runs. Adding it is
    # the card "Add its change to one of your apps" (app_merge_change, above).
    "fixed:app_tasks": ("Start an app task, throw one away, or paste a change in on the PC",
                        SAYS_NO_CARD,
                        "Nothing runs, and nothing reaches your app until you approve the "
                        "merge card (\"Add its change to one of your apps\" - it asks every "
                        "time). Pasting a change in is done on the PC only."),
    "fixed:timers": ("Set a timer, or a reminder or alarm that goes off once", SAYS_NO_CARD,
                     "Your own words only; deleting is immediate."),
    "fixed:repeats": ("Set up a repeating reminder or alarm, or the standby schedule",
                      SAYS_NO_CARD,
                      "Your own words only; the answer says when it next goes off, and "
                      "deleting is immediate. A repeating morning briefing and \"tell me when\" "
                      "still ask (below)."),
    # `todo_add` (2026-11-02): the cardless action the four goals tools resolve
    # under (jarvis_agent.GOAL_GATE_ACTION), and a real gate action of its own.
    # It is a row here because the card-words table names it ("add to your
    # to-do list") and this page lists every action a card can name; the row
    # says what is already true - adding to the to-do list never asks.
    "todo_add": ("Add an item to your to-do list", SAYS_NO_CARD,
                 "Your own words only; ticking it off and deleting it are immediate."),
    # Goals (jarvis_goals.py): the page promises every action, and none of a
    # goal's own actions asks (cohesiveness audit, 2026-09-29). Extended
    # 2026-11-02 with the progress log and the done/paused states the reminder
    # area uses: they are the same kind of cardless personal logging as ticking
    # off a to-do item, and the title says so.
    "fixed:goals": ("Make a goal, log progress on it, mark it done or paused, or stop tracking it",
                    SAYS_NO_CARD,
                    "Your own words only. A progress line is added to the log and never "
                    "replaces an earlier one; logging progress, ticking a step and stopping "
                    "are immediate. Accepting a plan sets up a weekly check-in that reads "
                    "nothing and acts on nothing. A step that does something (a search, an "
                    "email) still asks on its own card in ordinary chat. Nothing Atlas does "
                    "from chat deletes a goal or a progress line."),
    # The plug-in programs (jarvis_mcp.py): a program someone else wrote,
    # running as the owner - every use asks, in code, whatever the file says.
    "fixed:live": ("Start Atlas Live (a back-and-forth voice conversation)", SAYS_NO_CARD,
                   "Your own tap or words (\"Hey Atlas, let's talk\"). Your voice is checked "
                   "once per Live session and not again on each sentence; ending Live ends "
                   "that trust. A card that comes up during Live still waits for your tap. "
                   "How far Live is trusted is a Voice setting."),
    # "Look at this" and "Watch with me" (the owner's decision of 2026-09-28;
    # jarvis_screen.py): the page promises every action. Decided in the code: no
    # card - only the owner's own act on this PC, with a sign on screen. Removing
    # an app from the "Never look at" list is a card (change_own_config).
    "fixed:screen": ("Look at your screen (\"Look at this\") or watch with you (\"Watch with me\")",
                     SAYS_NO_CARD,
                     "Your own key or words, on this PC only. \"Watch with me\" shows a "
                     "\"Atlas is watching\" sign the whole time, pauses on password boxes and on apps "
                     "you exclude, and Stop or \"stop everything\" ends it at once. What it reads "
                     "counts as outside text and is never saved. Taking an app off the \"Never look "
                     "at\" list asks with a card."),
    # "Solve it here" (the owner's decision of 2026-09-28; jarvis_handoff.py):
    # the page promises every action. Decided in the code: no card - only
    # the owner's own taps and typing pass, only while Atlas is paused there.
    "fixed:handoff": ("Solve a captcha or sign-in page from your phone (\"Solve it here\")",
                      SAYS_NO_CARD,
                      "Your own taps and typing, passed to that one browser window on the PC "
                      "only while Atlas is paused at the page. Atlas never solves it, and "
                      "the picture is never saved. After you solve it, the paused job "
                      "only carries on after you approve a card."),
    "fixed:plugin_use": ("Use a tool from a plug-in program on this PC (MCP)",
                         "Asks you first, every time",
                         "Always asks, whatever your settings file says: it is someone "
                         "else's program. Only tools that read are offered for now."),
    # A Reject click (the owner's decision of 2026-10-10; entry 003 of
    # docs/RULE-FLEXIBILITY.md, and rule 3 of that file asks for this row).
    # The card is the proposal itself in Brain's Memory tab, where the owner
    # Keeps or Discards it - so nothing is "done without asking": nothing is
    # applied at all until the owner says so, and the row's own words say which
    # of the two it is.
    "fixed:playbook_rejection": ("Learn a rule from a Reject click",
                                 "Writes a guessed rule for you to Keep or Discard",
                                 "A Reject click carries none of your words, so the rule is "
                                 "worked out from the action's name and says so. It is a "
                                 "suggestion in Brain, never a saved fact, and it never "
                                 "changes what Atlas is allowed to do until you Keep it. "
                                 "Never from a card that timed out."),
}

#: The plug-in start row's words: the owner's open question 9 is answered in
#: one line of jarvis_mcp.py (CARD_EVERY_START), and this row follows it.
PLUGIN_START_ROW = "Start a plug-in program on this PC (MCP)"
PLUGIN_START_SAYS = "Asks you when it is new or has changed"
PLUGIN_START_NOTE = ("Asks when you add a program under [mcp] in your settings file, and again "
                     "whenever the program or its version changes.")
PLUGIN_START_EVERY_NOTE = "Asks every time a plug-in program starts."


def _plugin_card_every_start() -> bool:
    try:
        import jarvis_mcp
        every = getattr(jarvis_mcp, "card_every_start", None)
        return bool(every()) if callable(every) else bool(jarvis_mcp.CARD_EVERY_START)
    except Exception:
        return True

# ---------------------------------------------------------------------------
# What is read, replaceable for the tests
# ---------------------------------------------------------------------------


def _tier(action: str) -> str:
    try:
        t = str(fw.action_tier(action)) if fw is not None else "ask"
    except Exception:
        return "ask"
    return t if t in SAYS else "ask"


def _classified(action: str) -> bool:
    """Whether the gate has a risk line for `action`.

    Gemini's ruling of 2026-10-30: an action the gate has not classified is
    given the worst case and is forced to "ask" by `jarvis_gate.check()`, so no
    app and no settings line may stop it asking. This answers whether the page
    can PROVE that; it reads the gate's own table rather than a copy.

    A gate that cannot be read answers True, and that is deliberate rather than
    lazy: this is the refusal's evidence, and the enforcement is the gate's own
    forced "ask" - a loosened line changes nothing there while the gate runs.
    Every suite in this repository runs WITHOUT `jarvis_gate.py` (it is the
    owner's file, not shipped), so `False` on a missing module would disable
    every switch on the page in CI and test a behaviour the owner's PC does not
    have. The owner's PC always has the gate, where this reads the real table.
    """
    try:
        import jarvis_gate
        return bool(jarvis_gate.risk_for(action).get("classified"))
    except Exception:
        return True


def _search_asks_every_time() -> bool:
    """"Ask before every web search" (jarvis_search.settings - a damaged
    file reads as on there). False when web search is not on this PC."""
    try:
        import jarvis_search
        return bool(jarvis_search.settings().get("ask_every_time"))
    except Exception:
        return False


def _file_tiers() -> dict:
    try:
        return dict(fw.all_tiers()) if fw is not None else {}
    except Exception:
        return {}


#: A row whose card words are too short for a page that lists every action side by
#: side: it says what the action really is here (only these kinds still ask).
ROW_TITLES = {
    "schedule_repeat": "set up the morning briefing or a \"tell me when\" alert",
    # jarvis_history_purge.py (2026-11-04, the owner's own request). It raises no
    # card of its own - its two yeses and its Windows Hello / fingerprint ticket
    # are what approve it - so it has no jarvis_card_words.TITLES line and this
    # is the phrase the page shows for it. Kept honest to what the module does:
    # the chats from the days chosen, and the facts those chats taught.
    "history_purge": "delete the chats from the days you chose, and the facts they taught",
}


def _title(action: str) -> str:
    """The approval card's own words, as a row title: "Read your calendar"."""
    try:
        import jarvis_card_words as W
        phrase = ROW_TITLES.get(action) or W.TITLES.get(action)
    except Exception:
        phrase = None
    if not phrase:
        phrase = action.replace("_", " ")
    return phrase[:1].upper() + phrase[1:]


def _audit(event: str, detail: dict) -> None:
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


def _config_dir() -> Path:
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def _toml_path() -> Optional[Path]:
    try:
        p = fw.config_path() if fw is not None else None
    except Exception:
        p = None
    return Path(p) if p else None


def _reload() -> None:
    try:
        if fw is not None:
            fw.reload_framework()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------------


def _row(action: str, *, here: bool) -> dict:
    if action in FIXED:
        title, says, note = FIXED[action]
        return {"id": action, "title": title, "says": says, "note": note, "fixed": True}
    if action == "fixed:plugin_start":
        every = _plugin_card_every_start()
        return {"id": action, "title": PLUGIN_START_ROW,
                "says": SAYS["ask"] if every else PLUGIN_START_SAYS,
                "note": PLUGIN_START_EVERY_NOTE if every else PLUGIN_START_NOTE,
                "fixed": True}
    if action == "fixed:lights":
        on = lights_setting()["on"]
        return {"id": action, "title": LIGHTS_ROW,
                "says": SAYS_NO_CARD if on else SAYS["ask"],
                "note": LIGHTS_NOTE, "fixed": True, "lights": True}
    tier = _tier(action)
    row = {"id": action, "action": action, "title": _title(action), "tier": tier,
           "says": SAYS[tier], "fixed": False}
    if locked_down(action):
        # Lockdown (below) made this ask: said on the row, whatever else it says.
        row["lockdown"] = True
    if action == "search_the_web" and tier == "ask":
        every = _search_asks_every_time()
        row["says"] = SAYS["ask"] if every else SAYS_SEARCH
        row["note"] = NOTE_SEARCH_EVERY if every else NOTE_SEARCH
        return row
    if action in MUST_ASK:
        if tier in ("auto", "notify"):
            row["says"] = SAYS_REFUSED
        elif tier == "ask" and action == "check_tool_updates":
            row["says"] = SAYS_ONCE
        if action == "wiki_update":
            row["note"] = NOTE_WIKI
        elif action == "check_tool_updates":
            row["note"] = NOTE_TOOL_UPDATES
        elif action == "memory_forget_range":
            row["note"] = NOTE_FORGET_RANGE
        elif action == "support_chat":
            row["note"] = NOTE_SUPPORT
        elif action == "support_offer":
            row["note"] = NOTE_SUPPORT_OFFER
        else:
            row["note"] = NOTE_ALWAYS
        return row
    if action in LOOSE:
        if tier != "never":
            row["switch"] = {"asks": tier == "ask", "loose": LOOSE[action],
                             "can_loosen": bool(here) and not lockdown_on()}
            if not _classified(action):
                # Gemini's ruling Q2 (2026-10-30): nothing may loosen an action
                # the gate has no risk line for. Its own card would say so, and
                # the gate forces it to "ask" whatever this file says, so the
                # switch is not offered at all.
                row["switch"]["can_loosen"] = False
                row["not_classified"] = True
        row["note"] = NOTE_ROW.get(action) or (
            NOTE_READ if action.endswith(("_read", "_search")) else NOTE_NOTE)
        if not _classified(action):
            row["note"] = NOTE_NOT_CLASSIFIED
        if tier == "ask" and not here and not row.get("lockdown"):
            row["note"] += " " + PHONE_LOOSEN
        for old, new in OLDER_NAMES.items():
            had = _file_tiers().get(old) if new == action else None
            # Compared with the file's own line: Lockdown changes neither.
            own = _file_tier(action) if row.get("lockdown") else tier
            if had is not None and str(had) != own:
                row["note"] += " " + NOTE_OLDER.format(old=old, tier=had, new=new)
        if row.get("lockdown"):
            row["note"] += " " + LOCKDOWN_ROW_NOTE
        return row
    row["note"] = NOTE_EXTRA.get(action) or NOTE_FILE
    if row.get("lockdown"):
        row["note"] += " " + LOCKDOWN_ROW_NOTE
    return row


def _offline_status() -> Optional[dict]:
    """Offline mode as the apps show it, or None on an older PC."""
    try:
        import jarvis_offline
    except Exception:
        return None
    return jarvis_offline.status()


def view(*, here: bool = False) -> dict:
    """GET /api/asks_first. `here`: the request comes from this PC, so the
    page may offer loosening."""
    groups, seen = [], set()
    for title, ids in GROUPS:
        rows = [_with_rule(_row(a, here=here)) for a in ids]
        seen.update(ids)
        groups.append({"title": title, "rows": rows})
    # The browser choice has its own block ("browser" below), never a row.
    extra = sorted(a for a in _file_tiers() if a not in seen and a not in OLDER_NAMES
                   and a not in (BROWSER_ACTION, APP_NOTES_ACTION))
    if extra:
        # A line in the owner's file that no group names: shown, never hidden.
        groups[-1]["rows"].extend(_with_rule(_row(a, here=here)) for a in extra)
    # What needs a second yes or Windows Hello, under the row it applies to
    # (jarvis_approval_policy.py, the owner's ask of 2026-11-05). Read-only:
    # both apps draw the row's own note field, so this reaches the desktop's
    # page and the phone's page with no new control on either.
    try:
        import jarvis_approval_policy as AP
        for group in groups:
            for row in group["rows"]:
                AP.decorate(row)
    except Exception:                        # noqa: BLE001 - module absent
        pass
    with _L_LOCK:
        pending = dict(_L_STATE["pending"])
        last = dict(_L_STATE["last"]) or None
    return {"available": True, "title": TITLE, "detail": DETAIL, "switch_label": SWITCH_LABEL,
            "groups": groups, "switchable": list(SWITCHABLE), "can_loosen": bool(here),
            "waiting": ({"action": pending["action"], "title": _title(pending["action"]),
                         "said": WAITING} if pending else None),
            "last": last, "lights": lights_status(), "tools": tools_status(here=here),
            "lockdown": lockdown_status(here=here), "offline": _offline_status(),
            # Trusted mode's bar, in both apps (jarvis_trusted.status).
            "trusted": _trusted_status(),
            "browser": browser_status(here=here),
            "app_notes": app_notes_status(here=here), "rules": rules_words(),
            "permissions": permissions(groups)}


# ---------------------------------------------------------------------------
# The Permissions page (the owner, 2026-12-28): what Atlas did lately, and
# what it may do unasked but has not used.
# ---------------------------------------------------------------------------

_HOW = {"gate.auto": "Ran", "gate.approved": "You approved", "gate.denied": "You said no"}
_UNUSED_DAYS = 30
_PERM_CACHE: dict = {"at": 0.0, "events": [], "first": None}


def _gate_events(now: float) -> tuple:
    """(newest-first [(t, event, action)], oldest time seen) from the last 30 days
    of the PC's own log. Action names only, never what was in the request."""
    if now - _PERM_CACHE["at"] < 60:
        return _PERM_CACHE["events"], _PERM_CACHE["first"]
    events, first = [], None
    try:
        import jarvis_framework as fw
        where = fw.log_dir()
        for back in range(_UNUSED_DAYS, -1, -1):
            path = Path(where) / fw.log_name(now - back * 86400)
            if not path.is_file():
                continue
            with path.open(encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if '"gate.' not in line:
                        continue
                    try:
                        row = json.loads(line)
                        t = float(row["t"])
                        event = row["event"]
                        action = (row.get("detail") or {}).get("action")
                    except (ValueError, KeyError, TypeError, AttributeError):
                        continue
                    first = t if first is None else min(first, t)
                    if event in _HOW and action:
                        events.append((t, event, str(action)))
    except Exception:                        # noqa: BLE001 - no log: nothing to show
        events, first = [], None
    events.sort(reverse=True)
    _PERM_CACHE.update(at=now, events=events, first=first)
    return events, first


def permissions(groups: list, now: Optional[float] = None) -> dict:
    """{"recent": [{"at", "what", "how", "times"}], "unused": [{"action",
    "title"}], "unused_days": n}. "unused" lists only what has its own switch
    and runs unasked today, and only once the log is a week old."""
    now = time.time() if now is None else now
    events, first = _gate_events(now)
    recent: list = []
    for t, event, action in events:
        what, how = _title(action), _HOW[event]
        if recent and recent[-1]["what"] == what and recent[-1]["how"] == how:
            recent[-1]["times"] += 1
            continue
        if len(recent) == 12:
            break
        recent.append({"at": t, "what": what, "how": how, "times": 1})
    unused: list = []
    days = 0 if first is None else min(_UNUSED_DAYS, int((now - first) // 86400))
    if days >= 7:
        used = {action for _t, event, action in events if event != "gate.denied"}
        unused = [{"action": row["action"], "title": row["title"]}
                  for group in groups for row in group["rows"]
                  if row.get("action") in SWITCHABLE and row.get("action") not in used
                  and row.get("tier") == "auto"]
    return {"recent": recent, "unused": unused, "unused_days": days}


# ---------------------------------------------------------------------------
# Writing one tier line
# ---------------------------------------------------------------------------

_FILE_LOCK = SF.TOML_LOCK     # shared by every module that edits this file
_HEADER = re.compile(r"^[ \t]*\[[ \t]*autonomy[ \t]*\.[ \t]*tiers[ \t]*\][ \t]*(?:#.*)?$")
_ANY_HEADER = re.compile(r"^[ \t]*\[")
_KEY_LINE = re.compile(r"^[ \t]*(?:[A-Za-z0-9_-]+|\"[^\"]*\"|'[^']*')[ \t]*=")
_INSERTED_NOTE = "  # set in the app's \"What asks first\" page"


class TierFileError(Exception):
    """The settings file could not be changed. The message is a sentence for
    the owner."""


HAND_EDIT = ("Your settings file (jarvis-framework.toml) is written in a way this page "
             "cannot change safely, so nothing was changed. Edit the line by hand in "
             "Notepad, under [autonomy.tiers], then restart Atlas")


def _parse(text: str) -> dict:
    if _toml is None:
        raise TierFileError("This PC's Python cannot read the settings file (it needs "
                            "Python 3.11 or newer), so nothing was changed")
    try:
        return _toml.loads(text)
    except Exception:
        raise TierFileError("Your settings file (jarvis-framework.toml) has a mistake in "
                            "it, so nothing was changed. Open it in Notepad and fix it first")


def _tiers_of(doc: dict) -> dict:
    a = doc.get("autonomy")
    t = a.get("tiers") if isinstance(a, dict) else None
    return t if isinstance(t, dict) else {}


def rewrite(text: str, action: str, tier: str) -> str:
    """`text` with ONE tier line changed (or added). Raises TierFileError.
    Pure: no file is read or written here."""
    if tier not in SAYS or not re.fullmatch(r"[a-z][a-z0-9_]{1,60}", action or ""):
        raise TierFileError("That is not an action and a tier")
    before = _parse(text)
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    heads = [i for i, line in enumerate(lines) if _HEADER.match(line)]
    if len(heads) != 1:
        raise TierFileError(HAND_EDIT)
    start = heads[0] + 1
    end = next((i for i in range(start, len(lines)) if _ANY_HEADER.match(lines[i])),
               len(lines))
    key = re.compile(r"^(?P<lead>[ \t]*(?:" + re.escape(action) + r"|\"" + re.escape(action)
                     + r"\"|'" + re.escape(action) + r"')[ \t]*=[ \t]*)(?P<q>[\"'])"
                     r"(?P<val>[A-Za-z]*)(?P=q)(?P<rest>[ \t]*(?:#.*)?)$")
    hits = [i for i in range(start, end) if key.match(lines[i])]
    if len(hits) > 1:
        raise TierFileError(HAND_EDIT)
    if hits:
        i = hits[0]
        m = key.match(lines[i])
        lines[i] = f"{m.group('lead')}{m.group('q')}{tier}{m.group('q')}{m.group('rest')}"
    else:
        if action in _tiers_of(before):
            # The file has it, but not as one plain line in the table.
            raise TierFileError(HAND_EDIT)
        keys = [i for i in range(start, end) if _KEY_LINE.match(lines[i])]
        at = (keys[-1] + 1) if keys else start
        lines.insert(at, f'{action} = "{tier}"{_INSERTED_NOTE}')
    out = nl.join(lines)
    after = _parse(out)
    # Compared as JSON text: a date in the file (TOML has them) is written
    # the same way on both sides, and a change anywhere else is a difference.
    want = json.loads(json.dumps(before, default=str))
    want.setdefault("autonomy", {}).setdefault("tiers", {})[action] = tier
    if json.loads(json.dumps(after, default=str)) != want:
        raise TierFileError(HAND_EDIT)
    return out


def set_tier(action: str, tier: str, *, path: Optional[Path] = None) -> dict:
    """Change ONE tier line in the owner's jarvis-framework.toml, atomically.
    {"ok": True, "from": old, "to": tier}. Raises TierFileError."""
    p = path or _toml_path()
    if p is None or not Path(p).is_file():
        raise TierFileError("Atlas could not find your settings file "
                            "(jarvis-framework.toml), so nothing was changed")
    p = Path(p)
    with _FILE_LOCK:
        try:
            raw = p.read_bytes()
        except OSError as exc:
            raise TierFileError(f"Your settings file could not be read "
                                f"({type(exc).__name__}), so nothing was changed")
        bom = raw.startswith(b"\xef\xbb\xbf")
        try:
            text = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
        except UnicodeDecodeError:
            raise TierFileError(HAND_EDIT)
        old = str(_tiers_of(_parse(text)).get(action, "")) or "(no line)"
        new = rewrite(text, action, tier)
        data = (b"\xef\xbb\xbf" if bom else b"") + new.encode("utf-8")
        fd, tmp = tempfile.mkstemp(prefix=p.name + ".", suffix=".tmp", dir=str(p.parent))
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            try:
                # The file's own permissions, not the temporary file's.
                os.chmod(tmp, stat.S_IMODE(os.stat(p).st_mode))
            except OSError:
                pass
            os.replace(tmp, p)
        except OSError as exc:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise TierFileError(f"Your settings file could not be written "
                                f"({type(exc).__name__}), so nothing was changed")
    _reload()
    return {"ok": True, "from": old, "to": tier}


# ---------------------------------------------------------------------------
# Stricter (either app) and looser (the PC, one card plus Windows Hello)
# ---------------------------------------------------------------------------

_L_LOCK = threading.Lock()
_L_STATE: dict = {"pending": {}, "withdrawn": set(), "last": {}, "latest": {}}
#: Held from an approved card's "was it withdrawn?" check through writing the
#: line, and from a stricter press's withdrawing through ITS write - so a
#: stricter press in between is never overwritten by the card. Always taken
#: BEFORE _L_LOCK.
_L_SWITCH = threading.Lock()

LOOSEN_LAST_WORDS = {
    "loosened": "You approved the card, so it no longer asks first.",
    "denied": "The card was turned down, so it still asks first.",
    "timed_out": "Nobody answered the card in time, so it still asks first.",
    "refused": "Your PC's settings do not let this be approved, so it still asks first.",
    "withdrawn": "You made it ask again while the card waited, so approving it changed "
                 "nothing.",
    "failed": "It was approved, but the settings file could not be changed, so it still "
              "asks first.",
}

#: Where a loosening card raised from the PHONE is approved (the owner's ruling
#: of 2026-12-13: "I want the phone to have the fully approval abilities with
#: safe guards like cards and cards with fingerprint approval when
#: necessary"). The request may come from either app now; the CARD is what
#: decides, and from a phone it needs that phone's own signed fingerprint or
#: PIN approval (jarvis_owner_check: these actions are always checked, or are
#: risky), while this PC still asks Windows Hello. A spoken yes approves no
#: card anywhere in this project.
PHONE_APPROVES = ("Approve it on your phone with your fingerprint or PIN, or on the PC "
                  "with Windows Hello")

PC_ONLY = ("Letting Atlas do this without asking can only be done on the PC (Settings, "
           "What asks first), with an approval card and Windows Hello.")
NOT_ON_LIST = ("Only reading your calendar, email, notes, home status and files, adding to "
               "your notes, and the power mode, can be changed from an app. Everything else "
               "changes only in your settings file (jarvis-framework.toml), and some things "
               "always ask.")
NO_OWNER_CHECK = ("Your PC's Atlas cannot ask Windows Hello itself yet, so nothing can be "
                  "loosened from the app - run apply-patches.ps1 on the PC.")
TOOLS_NO_OWNER_CHECK = ("Your PC's Atlas cannot ask Windows Hello itself yet, so no tool can "
                       "be offered to the AI model from the app - run apply-patches.ps1 on "
                       "the PC.")


def loosen_card(action: str) -> str:
    # IT MUST NOT NAME A FILE THE GATE PROTECTS. This text is handed to
    # jarvis_gate.check() as the card's `prompt`, and the gate reads that
    # prompt (and the `detail` beside it) for the names in its own
    # `_PROTECTED` list - jarvis-framework.toml, jarvis_gate.py,
    # jarvis_hud.py and six more - BEFORE it looks at the tier table. A
    # prompt that names one is refused at tier "never", so no card is ever
    # raised, no Windows Hello is ever asked for, and nothing can approve it:
    # not the PC app, not the phone, not anybody (2026-10-10, the same bug
    # `jarvis_backup.restore_card()` had; that one was fixed first).
    #
    # Measured on the owner's PC, this line's old wording - "one line of your
    # settings file on this PC (jarvis-framework.toml)" - produced 21 pairs of
    # audit lines, `gate.refused_protected` for `loosen_what_asks_first`
    # naming a "<redacted 21 chars>" file (twenty-one characters is
    # "jarvis-framework.toml"), each followed by
    # `asks_first.loosen.card {"outcome": "refused"}`. So loosening anything
    # from the app has never once been possible.
    #
    # "your settings file on this PC" says the same thing without the name -
    # the line below still shows the owner the exact `<action> = "<tier>"`
    # they are agreeing to, so nothing about what they are deciding changed.
    # backend/test_asks_first.py keeps it that way by holding this text
    # against the gate's own list, read with `ast`.
    phrase = _title(action)
    phrase = phrase[:1].lower() + phrase[1:]
    loose = LOOSE[action]
    after = " and tell you afterwards" if loose == "notify" else ""
    extra = NOTE_ROW.get(action) or (
        NOTE_NOTE if action in ("append_obsidian_daily", "append_logseq_journal",
                                "create_joplin_note") else (
            "A chat where it reads something still counts as having read outside text, so a "
            "later web search or note in that chat still asks."))
    return "\n".join([
        f"Let Atlas {phrase} without asking you first?",
        "",
        f"From now on Atlas will {phrase} without an approval card{after}. This changes "
        f"one line of your settings file on this PC: "
        f"{action} = \"{loose}\". Nothing else in it changes.",
        "",
        extra,
        "",
        "Approving it needs Windows Hello on this PC, or your phone's fingerprint. You can make it ask again at any "
        "time from either app, and that is instant.",
        "",
        "If you did not just do this, say no.",
        "",
        "If you say no: nothing changes - it keeps asking first.",
    ])


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-asks-first-card", daemon=True).start()


def _owner_check_armed() -> bool:
    try:
        import jarvis_owner_check
        return bool(jarvis_owner_check.armed())
    except Exception:
        return False


def _from_this_pc(peer, local) -> bool:
    try:
        import jarvis_owner_check
        return bool(jarvis_owner_check.from_this_pc(peer, local))
    except Exception:
        # Cannot tell: not this PC, so nothing is loosened (fail closed).
        return False


def _finish(pid: str, action: str, outcome: str, why: str = "",
            words: Optional[dict] = None) -> None:
    with _L_LOCK:
        if _L_STATE["pending"].get("id") == pid:
            _L_STATE["pending"].clear()
        _L_STATE["withdrawn"].discard(pid)
        if _L_STATE["latest"].get("id") not in (None, pid):
            return
        _L_STATE["last"].clear()
        _L_STATE["last"].update(outcome=outcome, action=action, why=why, at=time.time(),
                                message=(words or LOOSEN_LAST_WORDS).get(outcome, ""))
    _audit("asks_first.loosen.card", {"action": action, "outcome": outcome})


def _person_said_yes(v) -> bool:
    if getattr(v, "allowed", False) is not True:
        return False
    outcome = getattr(v, "outcome", None)
    if outcome is not None:
        return outcome == "approved" and getattr(v, "tier", "ask") == "ask"
    return getattr(v, "tier", None) == "ask"


def _decide(pid: str, action: str, gate: Callable, tier_of: Callable,
            write: Callable) -> None:
    card = loosen_card(action)
    detail = {"text": card, "what": f"{_title(action).lower()} without asking you first",
              "setting": action, "to": LOOSE[action], "leaves_this_pc": False}
    try:
        v = gate(LOOSEN_ACTION, detail, card)
    except Exception as exc:
        return _finish(pid, action, "refused", f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    outcome = getattr(v, "outcome", None)
    if vtier != "ask" or tier_of(LOOSEN_ACTION) != "ask":
        return _finish(pid, action, "refused", f"the gate answered at tier {vtier!r}, which "
                                               f"is not a person saying yes")
    if not _person_said_yes(v):
        if outcome in ("denied", "timed_out"):
            return _finish(pid, action, outcome)
        return _finish(pid, action, "refused", str(getattr(v, "reason", "refused"))[:200])
    with _L_SWITCH:
        with _L_LOCK:
            withdrawn = pid in _L_STATE["withdrawn"]
        if withdrawn:
            return _finish(pid, action, "withdrawn")
        try:
            write(action, LOOSE[action])
        except TierFileError as exc:
            return _finish(pid, action, "failed", str(exc))
        except Exception as exc:
            return _finish(pid, action, "failed", type(exc).__name__)
    _audit("asks_first.tier", {"action": action, "to": LOOSE[action], "how": "loosened"})
    _finish(pid, action, "loosened")


def request_tier(body, *, peer=None, local=None, gate: Optional[Callable] = None,
                 tier_of: Optional[Callable[[str], str]] = None,
                 spawn: Optional[Callable] = None, write: Optional[Callable] = None,
                 armed: Optional[Callable[[], bool]] = None,
                 classified: Optional[Callable[[str], bool]] = None,
                 here: Optional[bool] = None) -> tuple:
    """POST /api/asks_first/tier {"action", "ask": bool}. (code, body).

    `classified` answers "does the gate have a risk line for this action?"
    (`_classified`, reading the gate's own table). It is injected the way the
    other dependencies are, so a suite can prove the refusal without a gate on
    the path."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    write = write or (lambda a, t: set_tier(a, t))
    armed = armed or _owner_check_armed
    classified = classified or _classified
    if isinstance(body, dict) and body.get("action") in PHONE_STEPS \
            and (body.get("ask") is True or body.get("choice") in ("ask", "block")):
        # "Ask me first" while the phone-steps card waits: approving it must
        # not loosen this line after all, even though none is written yet.
        with _P_LOCK:
            if _P_WAITING:
                _P_TIGHTENED.add(body["action"])
    if isinstance(body, dict) and "choice" in body:
        # "Allow, ask or block" (2026-12-19): the same route, one more word.
        return request_choice(body, peer=peer, local=local, gate=gate, tier_of=tier_of,
                              spawn=spawn, write=write, armed=armed, classified=classified,
                              here=here)
    if isinstance(body, dict) and body.get("action") == BROWSER_ACTION:
        return request_browser(body, peer=peer, local=local, gate=gate, tier_of=tier_of,
                               spawn=spawn, armed=armed, here=here, write=write)
    if isinstance(body, dict) and body.get("action") == APP_NOTES_ACTION:
        return request_app_notes(body, peer=peer, local=local, gate=gate, tier_of=tier_of,
                                 spawn=spawn, armed=armed, here=here)
    if not isinstance(body, dict) or not isinstance(body.get("ask"), bool) \
            or not isinstance(body.get("action"), str):
        return 400, {"ok": False, "error": 'need {"action": "<name>", "ask": true|false}'}
    action, ask = body["action"], body["ask"]
    if action == "offline":
        # Offline mode (2026-12-22, jarvis_offline.py): on at once, off with
        # one card. Its own module keeps the setting and the block.
        import jarvis_offline
        jarvis_offline.install()
        return jarvis_offline.request(ask, gate=gate, tier_of=tier_of, spawn=spawn)
    if action == LOCKDOWN:
        return request_lockdown(ask, peer=peer, local=local, gate=gate, tier_of=tier_of,
                                spawn=spawn, armed=armed, here=here)
    if action not in LOOSE or action in HARD_LIMITS or action in MUST_ASK:
        return 403, {"ok": False, "error": NOT_ON_LIST}
    if not ask and lockdown_on():
        return 409, {"ok": False, "error": LOCKDOWN_NO_LOOSEN, "lockdown": True}
    now_tier = tier_of(action)
    if ask and now_tier == "ask" and lockdown_on() and _file_tier(action) != "ask":
        # Lockdown makes it ask for now; "Ask me first" makes it ask for good:
        # the line is still written, so it keeps asking after Lockdown.
        now_tier = _file_tier(action)
    if now_tier == "never":
        return 409, {"ok": False, "error": "Your settings file switches this off (\"never\"), "
                                          "so the app leaves it alone."}
    if ask:
        # Stricter: at once, never a card - it only makes Atlas ask more.
        with _L_SWITCH:
            with _L_LOCK:
                p = _L_STATE["pending"]
                if p and p.get("action") == action:
                    _L_STATE["withdrawn"].add(p["id"])
                    p.clear()
            if now_tier == "ask":
                return 200, {"ok": True, "changed": False, "view": view(here=_here(here, peer, local)),
                             "message": "It already asks you first."}
            try:
                write(action, "ask")
            except TierFileError as exc:
                return 409, {"ok": False, "error": str(exc) + "."}
            except Exception as exc:
                return 500, {"ok": False, "error": f"could not change it ({type(exc).__name__})"}
        _audit("asks_first.tier", {"action": action, "to": "ask", "how": "stricter"})
        return 200, {"ok": True, "changed": True, "view": view(here=_here(here, peer, local)),
                     "message": "Done - it asks you first from now on."}
    # Looser: the PC only, one card plus Windows Hello.
    # ...and NOT AT ALL for an action the gate has no risk line for (Gemini's
    # ruling Q2, 2026-10-30): it is given the worst case and forced to "ask" by
    # the gate itself, so a looser line would only make the settings file and
    # the page disagree with what happens. Refused before the card is raised,
    # on whichever device asked, and nothing is written.
    if not classified(action):
        return 409, {"ok": False, "error": NOT_CLASSIFIED, "not_classified": True}
    # Either app may ASK (2026-12-13); the card decides (see PHONE_APPROVES).
    on_pc = _here(here, peer, local)
    if now_tier == LOOSE[action] or (now_tier == "auto" and LOOSE[action] == "notify"):
        return 200, {"ok": True, "changed": False, "view": view(here=True),
                     "message": "It already goes ahead without asking."}
    if not armed():
        return 503, {"ok": False, "error": NO_OWNER_CHECK}
    t = tier_of(LOOSEN_ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": (
            f"{LOOSEN_ACTION} is tier {t!r} in jarvis-framework.toml; loosening needs a "
            f"person to say yes, so it must be 'ask'")}
    with _L_LOCK:
        if _L_STATE["pending"]:
            return 409, {"ok": False, "error": "A card to loosen something is already waiting "
                                               "- answer it first."}
        pid = uuid.uuid4().hex
        _L_STATE["pending"].update(id=pid, action=action, since=time.time())
        _L_STATE["latest"]["id"] = pid
    try:
        spawn(lambda: _decide(pid, action, gate, tier_of, write))
    except Exception:
        with _L_LOCK:
            _L_STATE["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    if not on_pc:
        return 202, {"ok": True, "waiting": True, "view": view(here=False),
                     "message": ("Waiting for your approval. " + PHONE_APPROVES
                                 + ", and it stops asking first.")}
    return 202, {"ok": True, "waiting": True, "view": view(here=True),
                 "message": "Waiting for your approval. Approve the card on this PC - it "
                            "asks Windows Hello - and it stops asking first."}


def _here(here: Optional[bool], peer, local) -> bool:
    return bool(here) if here is not None else _from_this_pc(peer, local)


# ---------------------------------------------------------------------------
# Offering a reading tool to the AI model at all - the PC requests it, ONE
# card, and it is a RISKY card: Windows Hello on the PC, or the phone's own
# signed approval (the owner's ruling of 2026-11-10). A DIFFERENT thing from
# loosening (above): that changes whether a tool asks first once it is
# offered; this changes whether it is offered at all - one line of
# [tools].enabled, never [autonomy.tiers].
# ---------------------------------------------------------------------------

TOOLS_LABEL = "Let the AI use this"
TOOLS_DETAIL = ("Which abilities the AI can use at all. This is separate from asking first, "
                "above. Turning one on needs an approval card (Windows Hello, or your phone's "
                "fingerprint). Turning it off is instant. \"Offer GitHub tools to the "
                "AI model\" turns all twenty of them on or off together.")
TOOLS_PC_ONLY = ("Offering a tool to the AI model can only be turned on from the PC (Settings, "
                 "What asks first). It takes one approval card - approve it on the PC with "
                 "Windows Hello, or on your phone with its own fingerprint or PIN.")
TOOLS_NOT_ON_LIST = ("This PC does not know a tool by that name, so nothing was changed.")
#: The known tools that have no switch of their own (NOT_A_SWITCH). The page
#: lists them so nobody hunts for a switch that is not there, and the route
#: answers ON for one of them with the same sentence - never "does not know
#: that name", which would be false.
TOOLS_NOT_SWITCHED_WHY = (
    "A few tools are not switches here because the AI's own settings line does "
    "not decide them: the data and maths sandbox has its own switch under "
    "Settings, Data sandbox, the two conversation web-search tools ride with "
    "Web search, the product check is offered by its own settings-file line "
    "([product_check] enabled = true), and cloud escalation rides with Change one of "
    "Atlas's own settings - its card is the Presets menu's Cloud row. Each is named "
    "above; turning on its real switch offers it.")
NO_SWITCH_NOTE = {
    "run_data_script": (
        "The data and maths sandbox has its own switch: Settings, Data sandbox "
        "(or the sandbox row on the What asks first page). That switch is what "
        "offers this tool, so a line in [tools].enabled would change nothing. "
        "Nothing was changed here."),
    # The product check (jarvis_product_check.py, 2026-11-04): its own door is
    # the settings file's `[product_check] enabled` line, read fresh on every
    # turn; an ON switch here would write a line the turn ignores, which is the
    # lie this whole NOT_A_SWITCH mechanism exists to avoid.
    "product_check": (
        "The product check has its own switch: the line [product_check] enabled "
        "= true in jarvis-framework.toml. That line is what offers this tool, "
        "so a line in [tools].enabled would change nothing. Nothing was changed "
        "here."),
    "github_plan": (
        "This one rides with the GitHub tools that can change something: when one "
        "of them is offered, the AI is offered this too, so it can ask for a whole "
        "job on one card. It has no switch of its own, so nothing was changed here."),
    "approve_web_search_for_conversation": (
        "This one rides with Web search: with Web search offered, the AI is "
        "offered this too, and without it this tool could not search anyway. It "
        "has no switch of its own, so nothing was changed here."),
    "stop_web_search_approval": (
        "This one rides with Web search: with Web search offered, the AI is "
        "offered this too. It has no switch of its own, so nothing was changed "
        "here."),
    # The standing cloud escalation switch (2026-11-06): it rides with
    # `change_setting` for the reason CLOUD_RIDES_WITH_SETTINGS records, so a
    # switch here would be one the turn ignored.
    "cloud_escalation": (
        "This one is not a switch of its own: it rides with \"Change one of "
        "Atlas's own settings\", and while that tool is offered the AI is "
        "offered this too. Its card is the Presets menu's Cloud row switch, so "
        "nothing was changed here."),
}


def no_switch_note(tool: str) -> str:
    """The plain sentence for a known tool that has no switch of its own."""
    return NO_SWITCH_NOTE.get(real_tool(tool), "")
#: D4 (the owner, 2026-11-04): the Tools page may turn OFF EVERY tool that is
#: on, including one that is enabled in the settings file but is not one of the
#: switches this page draws. ON was reversed on 2026-11-04 too (see the tier
#: comment at the top), so `extra` is now only names this PC does not know - a
#: drop-in program's own tool - which can be turned off but not on.
TOOLS_EXTRA_GROUP = "Also on in your settings file"
TOOLS_EXTRA_WHY_UNKNOWN = (
    "Your settings file lists this one, but this PC has no row of its own for it - it may "
    "come from a part added to Atlas. It is on, so you can turn it off here; to offer it "
    "again, add it back to [tools].enabled in jarvis-framework.toml by hand.")
TOOLS_EXTRA_WHY_OFF = (
    "Off now. This page has no switch to turn it back on: add it back to [tools].enabled in "
    "jarvis-framework.toml on this PC by hand, then restart Atlas.")
TOOLS_OFF_A_TOOL_WITH_ITS_OWN_SWITCH = (
    "Done - the line naming it is gone. It has its own switch, which this page does not "
    "change: while Settings, Data sandbox is on, the AI is still offered this tool.")
TOOLS_OFF_A_TOOL_THAT_RIDES_ALONG = (
    "Done - the line naming it is gone. It rides with Web search, so while Web search is "
    "offered the AI is still offered this too.")
#: The same answer for the tool that rides with the settings tool rather than
#: with Web search (the standing cloud escalation switch, 2026-11-06).
TOOLS_OFF_A_TOOL_THAT_RIDES_WITH_SETTINGS = (
    "Done - the line naming it is gone. It is not a switch of its own: it rides with "
    "\"Change one of Atlas's own settings\", so while that tool is offered the AI is "
    "still offered this too.")
_TOOLS_HEADER = re.compile(r"^[ \t]*\[[ \t]*tools[ \t]*\][ \t]*(?:#.*)?$")
_ENABLED_LINE = re.compile(
    r'^(?P<lead>[ \t]*enabled[ \t]*=[ \t]*)\[(?P<items>[^\[\]]*)\](?P<rest>[ \t]*(?:#.*)?)$')
_QUOTED_ITEM = re.compile(r'"([^"\\]*)"|\'([^\']*)\'')
TOOLS_HAND_EDIT = ("Your settings file (jarvis-framework.toml) is written in a way this page "
                  "cannot change safely, so nothing was changed. Edit [tools] enabled by hand "
                  "in Notepad, then restart Atlas")


LIGHTS_ACTION = "change_own_config"
LIGHTS_ROW = "Switch lights, plugs and fans you name"
LIGHTS_LABEL = "Lights, plugs and fans without a card"
LIGHTS_DETAIL = ("When you name a light, plug or fan yourself - \"turn off the kitchen light\" "
                 "- Atlas switches it without an approval card. Locks, doors, alarms, covers "
                 "and garage doors always ask, each with a card of its own, and so does "
                 "everything after Atlas has read outside text in the chat. Turning this on "
                 "shows you an approval card first; turning it off happens at once.")
LIGHTS_NOTE = "Asks first unless you turn on the switch below (off by default)."
LIGHTS_WAITING = "Waiting for your yes on the approval card, on your PC or phone."
LIGHTS_CARD = "\n".join([
    "Let Atlas switch lights, plugs and fans without a card?",
    "",
    "When you name a light, plug or fan yourself - \"turn off the kitchen light\" - Atlas "
    "will switch it on or off without an approval card. Only lights, plugs (Home Assistant "
    "switches) and fans; only on, off or toggle; and only the ones your own words named in "
    "that message.",
    "",
    "Locks, doors, alarms, covers, garage doors, valves, cameras, scenes and scripts always "
    "get a card of their own. So does every change after Atlas has read outside text (an "
    "email, a web page, a file) in the chat, and anything you pasted or shared.",
    "",
    "Nothing leaves this PC except the switch itself, sent to your own Home Assistant. You "
    "can turn this off at any time from either app, and that is instant.",
    "",
    "If you did not just do this, say no.",
    "",
    "If you say no: nothing changes - every change in your home still asks.",
])
LIGHTS_LAST_WORDS = {
    "enabled": "You approved the card, so Atlas switches the lights, plugs and fans you "
               "name without a card.",
    "denied": "The card was turned down, so every change in your home still asks.",
    "timed_out": "Nobody answered the card in time, so every change in your home still asks.",
    "refused": "Your PC's settings do not let this be approved, so every change in your home "
               "still asks.",
    "withdrawn": "You turned it off while the card waited, so approving it changed nothing.",
    "failed": "It was approved, but the setting could not be saved, so every change in your "
              "home still asks.",
}
_LIGHTS_DAMAGED = ("the settings file for this page is damaged, so every change in your "
                   "home asks. Turn \"Lights, plugs and fans without a card\" on again to "
                   "rewrite it")


TOOL_ENABLE_LAST_WORDS = {
    "enabled": "You approved the card, so the AI model is offered this tool.",
    "denied": "The card was turned down, so the AI model is still not offered this tool.",
    "timed_out": "Nobody answered the card in time, so the AI model is still not offered this "
                "tool.",
    "refused": "Your PC's settings do not let this be approved, so the AI model is still not "
              "offered this tool.",
    "withdrawn": "You turned it off while the card waited, so approving it changed nothing.",
    "failed": "It was approved, but the settings file could not be changed, so the AI model "
             "is still not offered this tool.",
}
#: The same answers for the master GROUP card (2026-11-10). It writes ten
#: names in one step, so "this tool" would be the wrong words on it.
GITHUB_TOOLS_GROUP_LAST_WORDS = {
    "enabled": "You approved the card, so the AI model is offered all twenty tools of the group.",
    "denied": "The card was turned down, so nothing changed.",
    "timed_out": "Nobody answered the card in time, so nothing changed.",
    "refused": "Your PC's settings do not let this be approved, so nothing changed.",
    "withdrawn": "You turned it off while the card waited, so approving it changed nothing.",
    "failed": "It was approved, but the settings file could not be changed, so nothing "
              "changed.",
}


def tools_enabled_read() -> dict:
    """The tools the owner's settings file offers, or WHY it cannot be read.

    THE 2026-11-26 AWARENESS AUDIT'S H2. `tools_enabled_set()` used to answer
    `set()` for a read that FAILED - no `jarvis_framework` module on this PC,
    no `jarvis-framework.toml` found, no TOML parser, or a file that could not
    be parsed - so every tool answer built from it said "0 switched on ...
    your settings file names no tool" about a file nothing had read. The
    portrait's own promise is the opposite: `jarvis_self_portrait.
    tool_inventory()`'s `enabled` is None, never 0, when the file cannot be
    read (`jarvis_self_portrait.py:642-644`). This function is what makes that
    promise keepable, and the chat answers that already say "I cannot read
    which of them" when `enabled` is None (`jarvis_quick.py:28576`,
    `28806`, `29028`, `29064`, `29105`) then say the true thing.

    Returns `{"names": set|None, "why": str, "path": str}`:

      * `names` is the enabled set when the file WAS read. An empty set is a
        real answer there ("the file names no tool") and `why` is "";
      * `names` is None when it could not be read, and `why` is one plain
        sentence naming which read failed - words a screen may show, never a
        traceback and never an exception.

    It is the same read `tools_enabled_set()` makes (one framework, one
    cache), not a second parser: `config_path()` is asked FIRST so a PC with
    no settings file says "not found" instead of whatever an empty config
    means, and a file that exists but parses to nothing is proved against the
    file itself, because `load_framework()` returns `{}` both for an empty
    file and for one it could not parse.

    Read-only: it loads the parsed config and reads one section.
    """
    if fw is None:
        return {"names": None, "why": "the settings reader is not on this PC",
                "path": ""}
    try:
        found = fw.config_path()
    except Exception as exc:                # noqa: BLE001 - said as unknown
        return {"names": None, "why": (f"the settings file could not be found "
                                       f"({type(exc).__name__})"), "path": ""}
    if found is None:
        return {"names": None,
                "why": "no jarvis-framework.toml was found on this PC",
                "path": ""}
    path = str(found)
    try:
        cfg = fw.load_framework()
    except Exception as exc:                # noqa: BLE001 - said as unknown
        return {"names": None, "why": (f"jarvis-framework.toml could not be "
                                       f"read ({type(exc).__name__})"),
                "path": path}
    if not isinstance(cfg, dict):
        return {"names": None, "why": "the settings file did not answer",
                "path": path}
    tools = cfg.get("tools")
    if isinstance(tools, dict):
        return {"names": normalise_enabled(tools.get("enabled") or []),
                "why": "", "path": path}
    if cfg:
        # The file parsed and other sections came back; it simply has no
        # [tools] section, so "it names no tool" is true of it.
        return {"names": set(), "why": "", "path": path}
    # AN EMPTY RESULT IS AMBIGUOUS: a file that really is empty and one that
    # could not be parsed both give {}. Ask the file itself, so a damaged
    # settings file is "cannot read" and never "no tool is switched on".
    if _toml is None:
        return {"names": None, "why": "there is no TOML reader on this PC",
                "path": path}
    try:
        _toml.loads(Path(found).read_bytes().decode("utf-8-sig"))
    except Exception as exc:                # noqa: BLE001 - said as unknown
        return {"names": None, "why": (f"jarvis-framework.toml could not be "
                                       f"parsed ({type(exc).__name__})"),
                "path": path}
    return {"names": set(), "why": "", "path": path}


def tools_enabled_set() -> set:
    """The enabled tool names, or an empty set when the file cannot be read.

    Kept for the callers that only decide what to DRAW or what a card should
    say - `newly_off_tools`, the group card, the page's rows and the route's
    own before/after. Those have no place to put an "unknown" and every one of
    them only ever narrows what it offers.

    A caller that TELLS the owner a count must call `tools_enabled_read()`
    instead: on this shape a failed read and "none enabled" are the same empty
    set, and reporting that as a fact about the file is the 2026-11-26 H2
    defect. `jarvis_self_portrait.tool_inventory()` is that caller.
    """
    return set(tools_enabled_read()["names"] or ())


# ---------------------------------------------------------------------------
#   "New — currently off" (the owner's ruling of 2026-11-06, Q7)
# ---------------------------------------------------------------------------
#
# THE PROBLEM THE OWNER RULED ON. The shipped template offers the model 19
# abilities. The owner's live [tools].enabled names 14, because five were added
# after he last edited that line (approval_policy, pack_list, pack_inspect,
# pack_install, pack_remove - the 2026-11-05 packs work and the approval-policy
# reader). So a feature he asked for is in the program and switched off, and
# nothing tells him. The ruling (Q7): do NOT pop up a startup notification or
# an unsolicited chat card - that is noise. Instead, inside Settings -> "What
# asks first", show a subtle "New — currently off" pill at the top of the tools
# card for exactly those tools, so he can turn one on in one click (each is its
# own Windows Hello card).
#
# WHERE THE LIST COMES FROM, and why it is a constant. The SHIPPED template is
# `backend/rebuilt/jarvis-framework.toml` in this repository, and the deployed
# backend cannot read the repository from the owner's PC. So the 19 names are
# written here, and `backend/test_asks_first.py` parses the template and fails
# if this tuple stops matching it - the same shape as every other "the shipped
# file says X" pin in this project. It is a list of NAMES only: nothing here
# enables anything, and every enable still goes through request_tool_enable's
# one card.
TEMPLATE_TOOLS = (
    "web_search", "change_setting", "feature_guide", "phone_apps", "calculator",
    "memory_search", "my_files", "plugin_list", "plugin_switch", "pack_list",
    "pack_inspect", "pack_install", "pack_remove", "self_portrait",
    "conversation_find", "conversation_open", "refresh_abilities",
    "send_text_message", "approval_policy",
    # The two local review gates (the owner's Q-D/Q7 ruling): card-free,
    # ENABLED by default in both shipped settings files, and still switchable
    # off from the Tools page like every other shipped-on tool.
    "review_changes", "check_records",
    # The plan store's eight typed tools (2026-11-20, PM2), in the order the
    # shipped template names them. The five owner-direct writes are cardless
    # on a clean owner turn and ONE card after outside text; the import/seed
    # and the decomposed plan always ask ONE card; the hub note asks the
    # notes editor's own card. No name here enables anything by itself - the
    # page only says which shipped ability an older file has not named yet.
    "project_create", "project_seed_plan", "project_decompose_plan",
        "work_item_add", "work_item_update_status", "work_item_link_dependency",
        "project_checkpoint_reflect", "project_export_obsidian_hub",
    # The five scheduler tools (2026-11-24, the scheduling review's first
    # fix), in the order the shipped template names them. A fresh install used
    # to offer the model none of them, so a reminder the fast lane missed was
    # answered "set" with no row written.
    "set_timer", "set_reminder", "todo_add", "todo_done", "coming_up",
    # The four goal tools (the owner's choice, 2026-12-24).
    "goals_list", "goal_add", "goal_progress", "goal_done",
    # Picture cards in chat (the owner approved it; connected 2026-12-26).
    "show_visual",
)
#: The tools this build added on top of what the owner's live file named on
#: 2026-11-05/06. A name here that is NOT in the live list is offered with the
#: pill even on a PC whose template predates it - so the read stays honest on
#: an older install, where "enabled in the shipped template" cannot be known.
NEW_IN_THIS_BUILD = ("approval_policy", "pack_list", "pack_inspect",
                     "pack_install", "pack_remove",
                     # The plan store's eight (2026-11-20, PM2): added after the
                     # owner last edited his own [tools].enabled line, so an
                     # existing PC gets the pill for each of them too.
                     "project_create", "project_seed_plan", "project_decompose_plan",
                         "work_item_add", "work_item_update_status", "work_item_link_dependency",
                         "project_checkpoint_reflect", "project_export_obsidian_hub",
                     # The four goal tools, shipped on from 2026-12-24.
                     "goals_list", "goal_add", "goal_progress", "goal_done",
                     # Picture cards, shipped on from 2026-12-26.
                     "show_visual",
                     )
#: The pill's exact words, from the ruling. Both apps draw this string.
NEW_OFF_LABEL = "New — currently off"
NEW_OFF_WHY = ("This build offers it and your settings file does not name it yet, so "
               "the AI model is not offered it. Turning it on is one approval card "
               "(and Windows Hello) on this PC.")


def newly_off_tools(enabled: Optional[set] = None) -> list:
    """Tools this build offers that the owner's own [tools].enabled omits.

    Read-only, always: it is computed from the settings file and two tuples,
    and nothing here writes a line or raises a card. `enabled` is for a caller
    that already read the file (and for the suites). Order is the template's,
    then anything in NEW_IN_THIS_BUILD the template does not name, so the pill
    reads in the same order as the page.
    """
    on = tools_enabled_set() if enabled is None else set(enabled)
    on = {real_tool(str(n)) for n in on}
    wanted = list(TEMPLATE_TOOLS) + [t for t in NEW_IN_THIS_BUILD
                                     if t not in TEMPLATE_TOOLS]
    out, seen = [], set()
    for tool in wanted:
        real = real_tool(tool)
        if real in on or real in seen:
            continue
        seen.add(real)
        out.append({"id": real, "title": tool_label(real)})
    return out


#: For a tool whose own one-line label is a NAME rather than an action
#: ("Computer control", "Browser control"), the card says what using it means -
#: the owner is never asked to switch on a phrase they cannot picture.
CARD_USES = {
    "control_computer": "click and type in other programs on this PC, one approved plan at a time",
    "control_phone": "tap and type on your phone over the cable, one approved plan at a time",
    "browser_control": "open a web page and click or type in one browser tab",
}


def tool_enable_card(tool: str) -> str:
    """The ONE card's words for offering one tool to the AI model.

    It says the surface's honest facts, whatever the tool: what is being
    switched on, in the tool's own one-line description; one tool, one card +
    Windows Hello; each use is still decided by "Ask me first"; and - where
    ANOTHER switch must also be on for the tool to be offered at all - that
    switch is named, because otherwise "offered" would be a promise this card
    cannot keep. send-one-file keeps its own paragraph (its chat request is the
    normal door), and REA's second switch, which this same card turns on.
    """
    real = real_tool(tool)
    label = tool_label(tool)
    lines = [
        f'Offer this ability to the AI model: "{label}"?',
        "",
        "From now on the AI model may use this ability when it decides to. In plain "
        f"words: {label}. This changes one line in your settings file on this PC; "
        "nothing else changes.",
        "",
    ]
    if real in CARD_USES:
        lines += [f"What that means in use: it can {CARD_USES[real]}.", ""]
    lines += [
        "This is separate from whether it asks you first: that is set above, in "
        '"Ask me first", and is unchanged by this card.',
        "",
        "It does not approve any use of the ability: each time the AI uses it, "
        '"Ask me first" still decides whether you are asked.',
        "",
    ]
    if real == "send_file_to_phone":
        lines += ["Sending a file stays off by default on purpose: asking in chat "
                  '(\"send me the file ...\") is the normal door and works without '
                  "this switch. This switch only lets the AI model pick it on its own.",
                  ""]
    if real == "rea_investigate":
        lines += ["REA has a second switch of its own, [rea] enabled in your settings "
                  "file. Approving this card turns BOTH on in one change, so you do not "
                  "edit the file by hand. Turning this ability off turns both off. "
                  "It still approves no use: every call asks you first, and installing "
                  "its helper is its own card.",
                  ""]
    if real == "web_search":
        lines += ["Web search also has its own switch, in Settings, Web search. While that "
                  "one is off, the AI is not offered this even with this line in your "
                  "settings file - this card alone does not turn it back on.",
                  ""]
    if real == "browser_control":
        lines += ["Browser control also needs its own switch: Settings, Browser control (the "
                  "second card's browser lane), or the headless browser. This card alone does "
                  "not start either, and without one the AI is not offered it.",
                  ""]
    lines += [
        "Approving it needs a real person's check: Windows Hello on this PC, or your "
        "phone's own fingerprint or PIN (a phone with no approval key is refused). You "
        "can turn it off again at any time from either app, and that is instant.",
        "",
        "If you did not just do this, say no.",
        "",
        "If you say no: nothing changes - the AI model is still not offered this ability.",
    ]
    return "\n".join(lines)


def github_tools_group_card(*, on_now: Optional[set] = None) -> str:
    """The ONE card's words for offering the twenty tools in the group TOGETHER.

    Same honest facts as tool_enable_card, because the same rule applies: what
    is being switched on (all twenty, named), that it changes twenty lines in the
    settings file in one step, that it is separate from "Ask me first" and
    approves no use, how many are already on when some are, and what a no
    means. It never names the settings FILE - the gate refuses a card that
    names a protected file (the 2026-10-10 bug this page already carries).
    """
    have = {real_tool(t) for t in (on_now or ())}
    missing = [t for t in GITHUB_TOOLS if t not in have]
    lines = [
        GITHUB_TOOLS_GROUP_CARD_TITLE,
        "",
        "From now on the AI model may use ANY of the twenty tools in this group: "
        + ", ".join(GITHUB_TOOLS) + ".",
        "",
        "In plain words: read your GitHub (your repositories, pull requests, issues, CI "
        "status, one file and the pull request cockpit), comment, open an issue, re-run a "
        "workflow, create ONE new empty repository on your own account, merge ONE pull "
        "request with a merge commit, and push a fix to a pull request's own branch from an "
        "isolated folder on this PC. The twenty names are written into your settings file on "
        "this PC in ONE step; nothing else changes.",
        "",
        "This is separate from whether they ask you first: that is set above, in "
        '"Ask me first", and is unchanged by this card.',
        "",
        "It does not approve any use of them: each time the AI uses one, \"Ask me first\" "
        "still decides whether you are asked, and each of the six writes still raises its "
        "own card under that rule.",
        "",
    ]
    if have:
        lines += [f"{len(have)} of the twenty are already on. This card offers the other "
                  f"{len(missing)} and leaves those {len(have)} on.", ""]
    lines += [
        "Approving it needs Windows Hello on this PC, or your phone's fingerprint. You can turn all twenty off again at "
        "any time from either app, and that is instant.",
        "",
        "If you did not just do this, say no.",
        "",
        "If you say no: nothing changes - the AI model is still offered only the GitHub "
        "tools that are on now.",
    ]
    return "\n".join(lines)


def rewrite_tools(text: str, tool: str, on: bool, *, seed=()) -> str:
    """`text` with `tool` added to (on) or removed from (not on) the single
    `enabled = [...]` line under [tools]. Pure: no file is read or written
    here. Raises TierFileError. Mirrors rewrite() above, for an array
    instead of a scalar.

    NO [tools] TABLE YET (2026-10-06). The owner's own settings file has none,
    so this used to answer "edit it by hand" and change nothing - on the one
    switch the owner is told they can use, while the turn was in fact being
    offered tools from the inherited `config.toml` list. When the table has
    to be created, `seed` is what is already in use, so creating it cannot
    turn the tools in use today off: the new line is the seed plus this tool.
    """
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,60}", tool or ""):
        raise TierFileError("That is not a tool name")
    before = _parse(text)
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    heads = [i for i, line in enumerate(lines) if _TOOLS_HEADER.match(line)]
    if len(heads) > 1:
        raise TierFileError(TOOLS_HAND_EDIT)
    if not heads:
        if not on:
            return text  # nothing to remove from a table that does not exist
        want = sorted({str(x) for x in seed if x} | {tool})
        quoted = ", ".join('"%s"' % x for x in want)
        lines.extend(["", "[tools]", f"enabled = [{quoted}]{_INSERTED_NOTE}"])

        def _norm_new(doc):
            d = json.loads(json.dumps(doc, default=str))
            d.setdefault("tools", {})["enabled"] = sorted(
                str(x) for x in (d.get("tools", {}).get("enabled") or []))
            return d

        after = _parse(nl.join(lines))
        if set(after.get("tools", {}).get("enabled") or []) != set(want):
            raise TierFileError(TOOLS_HAND_EDIT)
        b = _norm_new(before)
        b["tools"]["enabled"] = sorted(want)
        if _norm_new(after) != b:
            raise TierFileError(TOOLS_HAND_EDIT)
        return nl.join(lines)
    start = heads[0] + 1
    end = next((i for i in range(start, len(lines)) if _ANY_HEADER.match(lines[i])),
               len(lines))
    hits = [i for i in range(start, end) if _ENABLED_LINE.match(lines[i])]
    if len(hits) > 1:
        raise TierFileError(TOOLS_HAND_EDIT)
    if hits:
        i = hits[0]
        m = _ENABLED_LINE.match(lines[i])
        items = [a or b for a, b in _QUOTED_ITEM.findall(m.group("items"))]
        if on:
            if tool not in items:
                items = items + [tool]
        else:
            items = [x for x in items if x != tool]
        rebuilt = ", ".join(f'"{x}"' for x in items)
        lines[i] = f"{m.group('lead')}[{rebuilt}]{m.group('rest')}"
    else:
        if not on:
            return text  # already absent: nothing to remove
        keys = [i for i in range(start, end) if _KEY_LINE.match(lines[i])]
        at = (keys[-1] + 1) if keys else start
        lines.insert(at, f'enabled = ["{tool}"]{_INSERTED_NOTE}')
    out = nl.join(lines)
    after = _parse(out)
    want = set(before.get("tools", {}).get("enabled") or [])
    if on:
        want.add(tool)
    else:
        want.discard(tool)
    got = set(after.get("tools", {}).get("enabled") or [])
    if got != want:
        raise TierFileError(TOOLS_HAND_EDIT)
    # Nothing else in the file may have changed: compare the two parses with
    # [tools].enabled normalised to a sorted list on both sides.
    def _norm(doc):
        d = json.loads(json.dumps(doc, default=str))
        d.setdefault("tools", {})["enabled"] = sorted(str(x) for x in
                                                       (d.get("tools", {}).get("enabled") or []))
        return d
    b = _norm(before)
    b["tools"]["enabled"] = sorted(want)
    if _norm(after) != b:
        raise TierFileError(TOOLS_HAND_EDIT)
    return out


_REA_HEADER = re.compile(r"^[ \t]*\[[ \t]*rea[ \t]*\][ \t]*(?:#.*)?$")
_REA_ENABLED_LINE = re.compile(
    r"^(?P<lead>[ \t]*enabled[ \t]*=[ \t]*)(?:true|false)(?P<rest>[ \t]*(?:#.*)?)$")
REA_TOOL_NAME = "rea_investigate"


def rewrite_rea_enabled(text: str, on: bool) -> str:
    """`text` with `[rea] enabled` set to true (on) or false. Pure. Raises TierFileError.

    The one-tap turn-on (2026-12-11): REA is offered only while BOTH
    `rea_investigate` is in [tools].enabled AND `[rea] enabled = true`. The page's
    ONE card for the tool now writes both, so nobody edits the file by hand. A
    missing [rea] table is created; only that one value may change - the file is
    parsed before and after and every other value must compare equal."""
    before = _parse(text)
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    heads = [i for i, line in enumerate(lines) if _REA_HEADER.match(line)]
    if len(heads) > 1:
        raise TierFileError(TOOLS_HAND_EDIT)
    word = "true" if on else "false"
    if not heads:
        if not on:
            return text  # no [rea] table already reads as off
        lines.extend(["", "[rea]", f"enabled = true{_INSERTED_NOTE}"])
    else:
        start = heads[0] + 1
        end = next((i for i in range(start, len(lines)) if _ANY_HEADER.match(lines[i])),
                   len(lines))
        keys = [i for i in range(start, end) if _KEY_LINE.match(lines[i])
                and re.match(r"^[ \t]*enabled[ \t]*=", lines[i])]
        if len(keys) > 1:
            raise TierFileError(TOOLS_HAND_EDIT)
        if keys:
            m = _REA_ENABLED_LINE.match(lines[keys[0]])
            if not m:
                raise TierFileError(TOOLS_HAND_EDIT)
            lines[keys[0]] = f"{m.group('lead')}{word}{m.group('rest')}"
        else:
            if not on:
                return text
            others = [i for i in range(start, end) if _KEY_LINE.match(lines[i])]
            at = (others[-1] + 1) if others else start
            lines.insert(at, f"enabled = true{_INSERTED_NOTE}")
    out = nl.join(lines)
    after = _parse(out)
    if (after.get("rea") or {}).get("enabled") is not on:
        raise TierFileError(TOOLS_HAND_EDIT)
    b = json.loads(json.dumps(before, default=str))
    b.setdefault("rea", {})["enabled"] = on
    if json.loads(json.dumps(after, default=str)) != b:
        raise TierFileError(TOOLS_HAND_EDIT)
    return out


def rewrite_tools_many(text: str, *, add=(), remove=(), seed=()) -> str:
    """`text` with SEVERAL tools added to / removed from the single
    `enabled = [...]` line under [tools]. Pure, atomic in the same sense as
    rewrite_tools: one rebuilt line, both sides parsed and compared.

    Added for the master GitHub group switch (2026-11-10), which writes the
    ten names in ONE step: a loop of ten rewrite_tools calls would rewrite the
    file ten times (ten crash windows and ten chances for a half-written
    list), so the whole change is built here and written once by
    set_tools_enabled_many. Names the owner's file already lists keep their
    exact spelling and order; the added names go on the end in the caller's
    order; a name that is already present (under an old saved alias too) is
    never added twice. Raises TierFileError on an unchangeable file.
    """
    add = tuple(str(a) for a in add if a)
    remove = tuple(str(r) for r in remove if r)
    for name in add + remove:
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,60}", name or ""):
            raise TierFileError("That is not a tool name")
    before = _parse(text)
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    heads = [i for i, line in enumerate(lines) if _TOOLS_HEADER.match(line)]
    if len(heads) > 1:
        raise TierFileError(TOOLS_HAND_EDIT)
    if not heads:
        if not add:
            return text  # nothing to remove from a table that does not exist
        want = sorted({str(x) for x in seed if x} | set(add))
        quoted = ", ".join('"%s"' % x for x in want)
        lines.extend(["", "[tools]", f"enabled = [{quoted}]{_INSERTED_NOTE}"])

        def _norm_new(doc):
            d = json.loads(json.dumps(doc, default=str))
            d.setdefault("tools", {})["enabled"] = sorted(
                str(x) for x in (d.get("tools", {}).get("enabled") or []))
            return d

        after = _parse(nl.join(lines))
        if set(after.get("tools", {}).get("enabled") or []) != set(want):
            raise TierFileError(TOOLS_HAND_EDIT)
        b = _norm_new(before)
        b["tools"]["enabled"] = sorted(want)
        if _norm_new(after) != b:
            raise TierFileError(TOOLS_HAND_EDIT)
        return nl.join(lines)
    start = heads[0] + 1
    end = next((i for i in range(start, len(lines)) if _ANY_HEADER.match(lines[i])),
               len(lines))
    hits = [i for i in range(start, end) if _ENABLED_LINE.match(lines[i])]
    if len(hits) > 1:
        raise TierFileError(TOOLS_HAND_EDIT)
    remove_real = {real_tool(r) for r in remove}
    if hits:
        i = hits[0]
        m = _ENABLED_LINE.match(lines[i])
        items = [a or b for a, b in _QUOTED_ITEM.findall(m.group("items"))]
        kept = [x for x in items if real_tool(x) not in remove_real]
        present = {real_tool(x) for x in kept}
        for name in add:
            if real_tool(name) not in present:
                kept.append(name)
                present.add(real_tool(name))
        rebuilt = ", ".join(f'"{x}"' for x in kept)
        lines[i] = f"{m.group('lead')}[{rebuilt}]{m.group('rest')}"
    else:
        if not add:
            return text  # already absent: nothing to remove
        keys = [i for i in range(start, end) if _KEY_LINE.match(lines[i])]
        at = (keys[-1] + 1) if keys else start
        want_line = ", ".join('"%s"' % x for x in add)
        lines.insert(at, f"enabled = [{want_line}]{_INSERTED_NOTE}")
    out = nl.join(lines)
    after = _parse(out)
    want = {str(x) for x in (before.get("tools", {}).get("enabled") or [])
            if real_tool(str(x)) not in remove_real}
    present = {real_tool(str(x)) for x in want}
    for name in add:
        if real_tool(name) not in present:
            want.add(name)
            present.add(real_tool(name))
    got = set(after.get("tools", {}).get("enabled") or [])
    if got != want:
        raise TierFileError(TOOLS_HAND_EDIT)

    def _norm(doc):
        d = json.loads(json.dumps(doc, default=str))
        d.setdefault("tools", {})["enabled"] = sorted(
            str(x) for x in (d.get("tools", {}).get("enabled") or []))
        return d

    b = _norm(before)
    b["tools"]["enabled"] = sorted(want)
    if _norm(after) != b:
        raise TierFileError(TOOLS_HAND_EDIT)
    return out


def _seed_tools(tool: str):
    """The tool names in use right now, minus the one being changed: what a
    `[tools]` table that has to be created must start from, so switching one
    reading tool on cannot turn the tools in use today off. Best effort - an
    unreadable answer seeds nothing, which is exactly the old behaviour."""
    try:
        import jarvis_agent
        return sorted(n for n in jarvis_agent.enabled_tools_for_turn() if n != tool)
    except Exception:
        return []


def _seed_tools_many(tools):
    """`_seed_tools` for a multi-tool change: everything in use EXCEPT the
    tools this change already owns."""
    mine = {real_tool(str(t)) for t in tools}
    try:
        import jarvis_agent
        return sorted(n for n in jarvis_agent.enabled_tools_for_turn()
                      if real_tool(str(n)) not in mine)
    except Exception:
        return []


def _write_tools_change(change: Callable[[str], str], *,
                        path: Optional[Path] = None) -> dict:
    """Read the settings file, apply `change` to its text, write it back.

    The one write discipline of every [tools].enabled change (and the same one
    set_tier uses): the text is parsed and compared inside rewrite_tools /
    rewrite_tools_many BEFORE this runs, then written to a temporary file and
    moved into place, so a crash can never leave a half-written list. Raises
    TierFileError with a sentence for the owner.
    """
    p = path or _toml_path()
    if p is None or not Path(p).is_file():
        raise TierFileError("Atlas could not find your settings file "
                            "(jarvis-framework.toml), so nothing was changed")
    p = Path(p)
    with _FILE_LOCK:
        try:
            raw = p.read_bytes()
        except OSError as exc:
            raise TierFileError(f"Your settings file could not be read "
                                f"({type(exc).__name__}), so nothing was changed")
        bom = raw.startswith(b"\xef\xbb\xbf")
        try:
            text = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
        except UnicodeDecodeError:
            raise TierFileError(TOOLS_HAND_EDIT)
        new = change(text)
        if new == text:
            _reload()
            return {"ok": True, "changed": False}
        data = (b"\xef\xbb\xbf" if bom else b"") + new.encode("utf-8")
        fd, tmp = tempfile.mkstemp(prefix=p.name + ".", suffix=".tmp", dir=str(p.parent))
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            try:
                os.chmod(tmp, stat.S_IMODE(os.stat(p).st_mode))
            except OSError:
                pass
            os.replace(tmp, p)
        except OSError as exc:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise TierFileError(f"Your settings file could not be written "
                                f"({type(exc).__name__}), so nothing was changed")
    _reload()
    return {"ok": True, "changed": True}


#: SEVERAL TOOLS, ONE CARD (the owner, 2026-12-01: "can you change the code so
#: one windows hello can activate as many as I want?"). 49 of 95 tools were off
#: on his PC and each needed its own card plus Windows Hello. A request may now
#: name several switchable tools; ONE card names every one of them, and ONE
#: Windows Hello (or the phone's own signed approval) turns exactly those on.
#: This is one change approved once, the same shape as the GitHub group switch
#: and `vault_delete`'s one card naming every note - it is NOT bulk approval of
#: separate pending cards, which this project never builds. The pending entry's
#: "tool" is this prefix plus the names, so the existing single-card state
#: (one card at a time, withdraw, last answer) carries it unchanged.
TOOLS_MANY_PREFIX = "tools_many:"
#: More than this in one card stops being readable; the owner can send two.
TOOLS_MANY_MAX = 60
TOOLS_MANY_LAST_WORDS = {
    "enabled": "You approved the card, so the AI model is offered every tool it named.",
    "denied": "The card was turned down, so none of the tools it named was switched on.",
    "timed_out": "Nobody answered the card in time, so none of the tools it named was "
                 "switched on.",
    "refused": "Your PC's settings do not let this be approved, so none of the tools it "
              "named was switched on.",
    "withdrawn": "You turned one of them off while the card waited, so approving it changed "
                 "nothing.",
    "failed": "It was approved, but the settings file could not be changed, so none of the "
             "tools it named was switched on.",
}


def tools_many_names(tool: str) -> tuple:
    """The real tool names a `tools_many:` id carries; () for any other id."""
    text = str(tool or "")
    if not text.startswith(TOOLS_MANY_PREFIX):
        return ()
    return tuple(n for n in text[len(TOOLS_MANY_PREFIX):].split(",") if n)


def tools_many_card(names, *, on_now: Optional[set] = None) -> str:
    """The ONE card's words for switching several tools on together: every tool
    named with its plain label, how many, that it is one change to the settings
    file, that it approves no USE of them, and what a no means."""
    names = [real_tool(n) for n in names]
    lines = [f"Offer these {len(names)} abilities to the AI model?", ""]
    lines += [f"- {tool_label(n)}" for n in names]
    lines += [
        "",
        f"From now on the AI model may use any of these {len(names)} abilities when it "
        "decides to. They are switched on together, in ONE change to your settings on "
        "this PC; nothing else changes.",
        "",
        "This is separate from whether they ask you first: that is set in \"Ask me "
        "first\", and is unchanged by this card. It does not approve any use of them: "
        "each time the AI uses one, \"Ask me first\" still decides whether you are asked, "
        "and every ability that raises its own card still does.",
        "",
        "Approving it needs a real person's check: Windows Hello on this PC, or your "
        "phone's own fingerprint or PIN. You can turn any of them off again at any time "
        "from either app, and that is instant.",
        "",
        "If you did not just do this, say no.",
        "",
        "If you say no: nothing changes - none of these is switched on.",
    ]
    return "\n".join(lines)


def set_tools_enabled(tool: str, on: bool, *, path: Optional[Path] = None) -> dict:
    """Add or remove ONE tool from [tools].enabled, atomically - the same
    write discipline as set_tier (parse, change, parse again and compare,
    write to a temporary file, move into place). Raises TierFileError.

    The master group id is the ONE exception: it is not a model tool but the
    documented short name for the twenty tools in the group, so it goes to
    set_tools_enabled_many and writes all twenty in one step (2026-11-10).
    """
    if real_tool(tool) == GITHUB_TOOLS_GROUP:
        return set_tools_enabled_many(GITHUB_TOOLS, on, path=path)
    if tools_many_names(tool):
        return set_tools_enabled_many(tools_many_names(tool), on, path=path)
    legacy = tool if tool in LEGACY_TOOL_NAMES else None
    tool = real_tool(tool)

    def change(text: str) -> str:
        new = rewrite_tools(text, tool, on, seed=_seed_tools(tool))
        # An older build wrote the row's action name ("email_read") instead of
        # the tool's name. Whatever the owner does now, that stale entry goes.
        for old, real in LEGACY_TOOL_NAMES.items():
            if real == tool:
                new = rewrite_tools(new, old, False)
        return new

    if tool == REA_TOOL_NAME:
        first = change

        def change(text: str) -> str:           # noqa: F811 - one write, both switches
            return rewrite_rea_enabled(first(text), on)

    return _log_switch((tool,), on, _write_tools_change(change, path=path))


def _log_switch(tools: tuple, on: bool, done: dict) -> dict:
    """One log line for a change that was really written, whatever asked for it
    (a card, the Settings page, "turn on tools for the task") - the history
    both apps show (jarvis_skill_discovery.tool_history)."""
    if done.get("changed"):
        _audit("tools.switch", {"tools": list(tools), "on": bool(on)})
    return done


def set_tools_enabled_many(tools, on: bool, *, path: Optional[Path] = None) -> dict:
    """Add (on) or remove (not on) SEVERAL tools from [tools].enabled in ONE
    atomic write - the master GitHub group switch's own writer (2026-11-10).

    On: every name is added if it is not there already (the owner's other
    names and order are untouched). Off: every name is removed and nothing
    else is touched. A change that would write nothing reports changed=False.
    Raises TierFileError, and then NOTHING was written - the old list is the
    list, never a half of one."""
    names = tuple(real_tool(str(t)) for t in tools)
    if not names:
        return {"ok": True, "changed": False}
    if on:
        def change(text: str) -> str:
            return rewrite_tools_many(text, add=names, seed=_seed_tools_many(names))
    else:
        def change(text: str) -> str:
            return rewrite_tools_many(text, remove=names)
    if REA_TOOL_NAME in names:
        many = change

        def change(text: str) -> str:           # noqa: F811 - one write, both switches
            return rewrite_rea_enabled(many(text), on)
    return _log_switch(names, on, _write_tools_change(change, path=path))


_T_LOCK = threading.Lock()
#: `off_rows`: the unlisted tools this page turned OFF, so their row can stay
#: on the page and say OFF truthfully instead of vanishing on the next read
#: (D4, 2026-11-04). Kept in memory only: the settings file is the truth, and
#: a tool the file lists again is shown as ON from the file, not from here.
_T_STATE: dict = {"pending": {}, "withdrawn": set(), "last": {}, "latest": {},
                  "off_rows": {}}
#: Held the same way _L_SWITCH is: from an approved card's "was it withdrawn?"
#: check through writing [tools].enabled, and from an OFF's withdrawing
#: through ITS write - so an OFF pressed in between is never overwritten by
#: the card. Always taken BEFORE _T_LOCK.
_T_SWITCH = threading.Lock()


def _tools_finish(pid: str, tool: str, outcome: str, why: str = "") -> None:
    words = (GITHUB_TOOLS_GROUP_LAST_WORDS
             if real_tool(tool) == GITHUB_TOOLS_GROUP
             else TOOLS_MANY_LAST_WORDS if tools_many_names(tool)
             else TOOL_ENABLE_LAST_WORDS)
    with _T_LOCK:
        if _T_STATE["pending"].get("id") == pid:
            _T_STATE["pending"].clear()
        _T_STATE["withdrawn"].discard(pid)
        if _T_STATE["latest"].get("id") not in (None, pid):
            return
        _T_STATE["last"].clear()
        _T_STATE["last"].update(outcome=outcome, tool=tool, why=why, at=time.time(),
                                message=words.get(outcome, ""))
    _audit("asks_first.tools.card", {"tool": tool, "outcome": outcome})


def _tool_enable_card(tool: str) -> str:
    """The ONE card's words for what `tool` names: the twenty-name group gets its
    own card (it writes twenty names), every other tool the single-tool card."""
    if real_tool(tool) == GITHUB_TOOLS_GROUP:
        return github_tools_group_card(on_now=tools_enabled_set())
    if tools_many_names(tool):
        return tools_many_card(tools_many_names(tool))
    return tool_enable_card(tool)


def _tools_decide(pid: str, tool: str, gate: Callable, tier_of: Callable,
                  write: Callable) -> None:
    card = _tool_enable_card(tool)
    what = (f"offer {len(tools_many_names(tool))} abilities to the AI model"
            if tools_many_names(tool)
            else f"offer {tool_label(tool).lower()} to the AI model")
    detail = {"text": card, "what": what,
              "setting": tool, "to": True, "leaves_this_pc": False}
    try:
        v = gate(ENABLE_TOOL_ACTION, detail, card)
    except Exception as exc:
        return _tools_finish(pid, tool, "refused",
                             f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    outcome = getattr(v, "outcome", None)
    if vtier != "ask" or tier_of(ENABLE_TOOL_ACTION) != "ask":
        return _tools_finish(pid, tool, "refused", f"the gate answered at tier {vtier!r}, "
                                                   f"which is not a person saying yes")
    if not _person_said_yes(v):
        if outcome in ("denied", "timed_out"):
            return _tools_finish(pid, tool, outcome)
        return _tools_finish(pid, tool, "refused", str(getattr(v, "reason", "refused"))[:200])
    with _T_SWITCH:
        with _T_LOCK:
            withdrawn = pid in _T_STATE["withdrawn"]
        if withdrawn:
            return _tools_finish(pid, tool, "withdrawn")
        try:
            write(real_tool(tool), True)
        except TierFileError as exc:
            return _tools_finish(pid, tool, "failed", str(exc))
        except Exception as exc:
            return _tools_finish(pid, tool, "failed", type(exc).__name__)
    _audit("asks_first.tools.enabled", {"tool": tool})
    _tools_finish(pid, tool, "enabled")


def _tools_off_said(tool: str) -> str:
    """The OFF answer for a tool the page has no switch row for (D4).

    Three truthful shapes, never one that overstates: a name this PC does not
    know (OFF works, putting it back on is a hand edit - nothing else can offer
    it); the data sandbox's tool, whose OWN switch still offers it; and the two
    web-search tools that ride with Web search. Saying "not offered any more"
    for either of those last two would be false.
    """
    real = real_tool(tool)
    if real == "run_data_script":
        return TOOLS_OFF_A_TOOL_WITH_ITS_OWN_SWITCH
    if real in GRANT_ASK_TOOLS:
        return TOOLS_OFF_A_TOOL_THAT_RIDES_ALONG
    if real in CLOUD_RIDES_WITH_SETTINGS:
        return TOOLS_OFF_A_TOOL_THAT_RIDES_WITH_SETTINGS
    return ("Done - it is off now, so the AI model is not offered it. This page has no "
            "switch to turn it back on: add \"" + real + "\" to the [tools] enabled list in "
            "the settings file on this PC (jarvis-framework.toml) if you want the model "
            "offered it again.")


def _remember_tool_off(tool: str, said: str) -> None:
    """Keep an unlisted tool's OFF row visible until Atlas restarts."""
    with _T_LOCK:
        _T_STATE["off_rows"][tool] = {"outcome": "disabled", "message": said,
                                      "at": time.time()}


#: A row of `github_prefs` is switched through the tool route with this in
#: front of its id (2026-12-26), the way `github_mode` rides it.
GITHUB_PREF_PREFIX = "github_pref:"
GITHUB_PREF_MERGE = "auto_merge:"


def github_prefs_view(*, here: bool = False) -> Optional[dict]:
    """The GitHub settings both apps draw: each row's words and whether it is
    on. None on a PC without the GitHub module."""
    try:
        import jarvis_github as GH
        import jarvis_trusted as JT
        explain = GH.explain_level() == GH.EXPLAIN_BEGINNER
        switches = {k: GH.switch_on(k) for k in GH.LOOSEN_SWITCHES}
        repos = GH.auto_merge_repos()
        main, chosen = GH.main_repo(), GH.chosen_main_repo()
    except Exception:                               # noqa: BLE001 - older PC
        return None

    def row(key, title, on, line, *, can_on):
        return {"id": GITHUB_PREF_PREFIX + key, "title": title, "on": on,
                "line": line, "can_turn_on": can_on,
                "waiting": key.split(":")[0] != "explain" and JT.loosen_waiting(key)}

    rows = [
        row("explain", "Explain GitHub in plain words", explain,
            "GitHub cards start with what a yes does and whether it can be undone. "
            "Words only: what asks stays the same.", can_on=True),
        row("job_card", "One card for a whole GitHub job", switches["job_card"],
            "A yes to a job's first card also covers its file changes, checks in "
            "the locked box, push and draft. Never a merge. Turning it on is one "
            "card, from the PC.", can_on=here),
        row("skip_low_risk", "No cards for low-risk GitHub steps",
            switches["skip_low_risk"],
            "Re-running a test or opening a draft happens without a card. Turning "
            "it on is one card, from the PC.", can_on=here),
    ]
    for repo in repos:
        rows.append(row(GITHUB_PREF_MERGE + repo, f"Merge {repo} by itself", True,
                        "Your own pull requests there merge once every check "
                        "passes.", can_on=False))
    if chosen:
        where = f"Your main project: {chosen}."
    elif main:
        where = f"Your main project: {main} (not chosen yet)."
    else:
        where = "Your main project: not chosen yet."
    return {"title": "GitHub shortcuts", "rows": rows,
            "note": (f"{where} To change it, say \"my main project is owner/name\" "
                     "in chat. To let a project merge by itself, say \"merge "
                     "owner/name by itself\".")}


def _request_github_pref(body, *, peer=None, local=None, here=None) -> tuple:
    """One `github_prefs` row switched. OFF at once from either app; ON of a
    shortcut is one card, asked from the PC (jarvis_trusted)."""
    key = body["tool"][len(GITHUB_PREF_PREFIX):]
    on = body["enabled"]
    here = _from_this_pc(peer, local) if here is None else here
    try:
        import jarvis_github as GH
        import jarvis_trusted as JT
    except Exception:                               # noqa: BLE001
        return 503, {"ok": False, "error": "GitHub tools are not installed on this PC."}
    repo = ""
    if key == "explain":
        code, out = GH.set_explain_level(GH.EXPLAIN_BEGINNER if on
                                         else GH.EXPLAIN_EXPERIENCED)
        if code != 200:
            return code, out
        return 200, {"ok": True, "changed": True, "message": out["said"],
                     "tools": tools_status(here=here)}
    if key.startswith(GITHUB_PREF_MERGE):
        repo, key = key[len(GITHUB_PREF_MERGE):], "auto_merge"
    elif key not in GH.LOOSEN_SWITCHES:
        return 403, {"ok": False, "error": TOOLS_NOT_ON_LIST}
    if on and not here:
        return 403, {"ok": False, "error": "That can only be turned on from your PC."}
    said = JT.request_loosen(key, on, repo, here=here)
    waiting = JT.loosen_waiting(f"{GITHUB_PREF_MERGE}{repo}" if repo else key)
    code = 202 if on and waiting else 200
    return code, {"ok": True, "waiting": code == 202, "message": said,
                  "tools": tools_status(here=here)}


def request_tool_enable(body, *, peer=None, local=None, gate: Optional[Callable] = None,
                        tier_of: Optional[Callable[[str], str]] = None,
                        spawn: Optional[Callable] = None, write: Optional[Callable] = None,
                        armed: Optional[Callable[[], bool]] = None,
                        here: Optional[bool] = None) -> tuple:
    """POST /api/asks_first/tools {"tool": "<name>", "enabled": bool}.
    (code, body). ON is requested from the PC only (the phone's page is
    read-only), and its ONE card NAMES that one tool. The card is RISKY, not
    PC-only (the owner's ruling of 2026-11-10, "let the phone approve tool
    switches too"): on the PC it asks Windows Hello, and on the phone it needs
    that phone's own signed approval (a fingerprint or PIN); a phone with no
    approval key is refused there, by jarvis_owner_check. Denying works from
    anywhere. OFF is instant, never a card, from either app.

    ON accepts EVERY tool the AI model can be offered (the owner's decision,
    2026-11-04): Tier A and B, the raw Tier C set, the everyday helpers and
    Atlas's own tools. The five names in NOT_A_SWITCH are refused with the
    sentence naming their real switch, never "does not know that name" - this
    PC does know them. A name it really does not know gets the plain
    "does not know" answer. Nothing is written until the person approves.

    OFF is unchanged from D4: allowed for a tool that is ON but is NOT one of
    the switches this page draws, because a tool enabled in [tools].enabled is
    offered to the model whether or not this page knows it."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    write = write or (lambda t, on: set_tools_enabled(t, on))
    armed = armed or _owner_check_armed
    if isinstance(body, dict) and isinstance(body.get("tools"), list):
        return request_tools_enable_many(body, peer=peer, local=local, gate=gate,
                                         tier_of=tier_of, spawn=spawn, write=write,
                                         armed=armed, here=here)
    if not isinstance(body, dict) or not isinstance(body.get("enabled"), bool) \
            or not isinstance(body.get("tool"), str):
        return 400, {"ok": False, "error": 'need {"tool": "<name>", "enabled": true|false}'}
    tool, enabled = body["tool"], body["enabled"]
    if tool.startswith(GITHUB_PREF_PREFIX):
        return _request_github_pref(body, peer=peer, local=local, here=here)
    if real_tool(tool) == GITHUB_MODE_ID:
        # FULL GITHUB MODE (2026-11-25): its own switch, riding this route the
        # way the master group switch does. ON is requested from the PC only and
        # raises ONE `github_mode` card; OFF is instant and cardless from either
        # app. The card, the words, the mode file and the group write all belong
        # to `set_github_mode` below, so the Settings row and the chat tool are
        # one implementation rather than two that can disagree.
        return request_github_mode(body, peer=peer, local=local, gate=gate,
                                   tier_of=tier_of, spawn=spawn, write=write,
                                   armed=armed, here=here)
    is_group = real_tool(tool) == GITHUB_TOOLS_GROUP
    real = GITHUB_TOOLS_GROUP if is_group else real_tool(tool)
    known = True if is_group else _app_can_switch(tool)
    on_now = tools_enabled_set()
    if is_group:
        group_have = [t for t in GITHUB_TOOLS if t in on_now]
        now_on = len(group_have) == len(GITHUB_TOOLS)   # all twenty: nothing to offer
        any_on = bool(group_have)                        # any on: something to remove
    else:
        now_on = real in on_now
        any_on = now_on
    if not enabled:
        # OFF: at once, never a card - it only narrows what the model may do.
        if not known and not now_on:
            # The old refusal still stands for a request that would change
            # nothing: a tool with no switch of its own that is not on cannot
            # be turned off here.
            note = no_switch_note(tool)
            if note:
                return 403, {"ok": False, "error": note, "not_a_switch": True}
            return 403, {"ok": False, "error": TOOLS_NOT_ON_LIST}
        with _T_SWITCH:
            with _T_LOCK:
                p = _T_STATE["pending"]
                if p and (real_tool(str(p.get("tool") or "")) == real
                          or real in tools_many_names(str(p.get("tool") or ""))):
                    _T_STATE["withdrawn"].add(p["id"])
                    p.clear()
            if not any_on:
                already = ("The AI model is already not offered any of the twenty tools in the group."
                           if is_group
                           else "The AI model is already not offered this tool.")
                return 200, {"ok": True, "changed": False, "tools": tools_status(here=True),
                             "message": already}
            try:
                write(real, False)
            except TierFileError as exc:
                return 409, {"ok": False, "error": str(exc) + "."}
            except Exception as exc:
                return 500, {"ok": False, "error": f"could not change it ({type(exc).__name__})"}
        said = (("Done - the AI model is not offered the twenty tools in the group any more.")
                if is_group else
                ("Done - the AI model is not offered this tool any more." if known
                 else _tools_off_said(tool)))
        if not known:
            _remember_tool_off(real, said)
        _audit("asks_first.tools.disabled", {"tool": tool})
        return 200, {"ok": True, "changed": True, "tools": tools_status(here=True),
                     "message": said}
    # ON: requested from the PC, ONE card, and that card is a RISKY approval
    # (Windows Hello on the PC; the phone's own signed approval, 2026-11-10).
    if not known:
        note = no_switch_note(tool)
        if note:
            return 403, {"ok": False, "error": note, "not_a_switch": True}
        return 403, {"ok": False, "error": TOOLS_NOT_ON_LIST}
    # Either app may ASK (2026-12-13); the card is risky, so a phone's yes is
    # its signed fingerprint or PIN and this PC's is Windows Hello.
    if now_on:
        already = ("The AI model is already offered all twenty tools in the group."
                   if is_group else "The AI model is already offered this tool.")
        return 200, {"ok": True, "changed": False, "tools": tools_status(here=True),
                     "message": already}
    if not armed():
        return 503, {"ok": False, "error": TOOLS_NO_OWNER_CHECK}
    t = tier_of(ENABLE_TOOL_ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": (
            f"{ENABLE_TOOL_ACTION} is tier {t!r} in jarvis-framework.toml; offering a tool "
            f"needs a person to say yes, so it must be 'ask'")}
    with _T_LOCK:
        if _T_STATE["pending"]:
            return 409, {"ok": False, "error": "A card to offer a tool is already waiting - "
                                               "answer it first."}
        pid = uuid.uuid4().hex
        _T_STATE["pending"].update(id=pid, tool=tool, since=time.time())
        _T_STATE["latest"]["id"] = pid
    try:
        spawn(lambda: _tools_decide(pid, tool, gate, tier_of, write))
    except Exception:
        with _T_LOCK:
            _T_STATE["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    waiting_words = ("Waiting for your approval. Approve the card on this PC - it asks "
                     "Windows Hello - and the AI model will be offered all twenty tools in the group."
                     if is_group else
                     "Waiting for your approval. Approve the card on this PC - it asks "
                     "Windows Hello - and the AI model will be offered this tool.")
    return 202, {"ok": True, "waiting": True, "tools": tools_status(here=True),
                 "message": "Waiting for your approval. Approve the card on this PC (Windows "
                            "Hello) or on your phone (its fingerprint or PIN), and the AI "
                            "model will be offered this tool."}


def request_tools_enable_many(body, *, peer=None, local=None, gate: Callable,
                              tier_of: Callable[[str], str], spawn: Callable,
                              write: Callable, armed: Callable[[], bool],
                              here: Optional[bool] = None) -> tuple:
    """POST /api/asks_first/tools {"tools": ["<name>", ...], "enabled": true}.

    ON only, from the PC, exactly like one tool: every name must be one this page
    may switch (an unknown name or one with its own switch refuses the WHOLE
    request and changes nothing - a card must never offer less than it says),
    names already on are dropped, and ONE card names every remaining tool. OFF of
    several at once is not offered here: OFF is instant per tool already."""
    if body.get("enabled") is not True:
        return 400, {"ok": False, "error": 'several tools at once is for switching ON: '
                                           'send {"tools": [...], "enabled": true}; turn '
                                           'each one off with its own switch (instant)'}
    raw = body.get("tools") or []
    if not raw or not all(isinstance(n, str) and n.strip() for n in raw):
        return 400, {"ok": False, "error": "need a list of tool names"}
    seen, names = set(), []
    for n in raw:
        real = real_tool(n.strip())
        if real not in seen:
            seen.add(real)
            names.append(real)
    if len(names) > TOOLS_MANY_MAX:
        return 400, {"ok": False, "error": f"at most {TOOLS_MANY_MAX} tools on one card"}
    for n in names:
        if n in (GITHUB_TOOLS_GROUP, GITHUB_MODE_ID) or not _app_can_switch(n):
            note = no_switch_note(n)
            return 403, {"ok": False, "tool": n,
                         "error": (note or TOOLS_NOT_ON_LIST)
                         + " Nothing was switched on."}
    # Either app may ASK (2026-12-13); the one card decides.
    on_now = tools_enabled_set()
    names = [n for n in names if n not in on_now]
    if not names:
        return 200, {"ok": True, "changed": False, "tools": tools_status(here=True),
                     "message": "The AI model is already offered every one of these tools."}
    if not armed():
        return 503, {"ok": False, "error": TOOLS_NO_OWNER_CHECK}
    t = tier_of(ENABLE_TOOL_ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": (
            f"{ENABLE_TOOL_ACTION} is tier {t!r} in jarvis-framework.toml; offering a tool "
            f"needs a person to say yes, so it must be 'ask'")}
    tool = TOOLS_MANY_PREFIX + ",".join(names)
    with _T_LOCK:
        if _T_STATE["pending"]:
            return 409, {"ok": False, "error": "A card to offer a tool is already waiting - "
                                               "answer it first."}
        pid = uuid.uuid4().hex
        _T_STATE["pending"].update(id=pid, tool=tool, since=time.time())
        _T_STATE["latest"]["id"] = pid
    try:
        spawn(lambda: _tools_decide(pid, tool, gate, tier_of, write))
    except Exception:
        with _T_LOCK:
            _T_STATE["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True, "count": len(names), "tools_named": names,
                 "tools": tools_status(here=True),
                 "message": (f"Waiting for your approval. ONE card names all {len(names)} "
                             "tools; approve it on this PC (Windows Hello) or on your phone "
                             "(its fingerprint or PIN), and the AI model will be offered "
                             "every one of them.")}


def _vault_switch_status(here: bool) -> dict:
    """The vault organizer's OWN switch - not a [tools].enabled toggle.

    It already has its own ONE-card route (POST /api/vault/organizer/enabled)
    and its own state; the switch page shows it beside the tool switches so the
    owner can see it, but it is not in SWITCHABLE_TOOL_NAMES and the tool route
    never accepts it.
    """
    try:
        import jarvis_vault_organizer as VO
        st = dict(VO.switch_status() or {})
    except Exception:                               # noqa: BLE001
        st = {}
    return {"id": "vault_organizer", "kind": "switch",
            "title": "Organize an Obsidian vault",
            "group": "Notes and reading",
            "on": bool(st.get("enabled")), "waiting": bool(st.get("waiting")),
            "can_enable": bool(here),
            "action": str(st.get("action") or "vault_organizer_enabled"),
            "what": ("Plan a tidy-up of the Obsidian vault, then ONE card writes the "
                     "whole batch; one Undo puts it back.")}


TOOLS_SANDBOX_LISTED_BUT_OFF = (
    "Off. Your settings file names it, but this tool is offered only while its own "
    "switch, Settings, Data sandbox, is on - and that is off, so the AI model is not "
    "offered it. Turn on Data sandbox to offer it.")


def _extra_tool_why(tool: str, on: bool) -> str:
    """The plain reason under an ON/OFF row that has no switch of its own."""
    if not on:
        return TOOLS_EXTRA_WHY_OFF
    note = no_switch_note(tool)
    if note:
        return note
    return TOOLS_EXTRA_WHY_UNKNOWN


def _extra_tool_rows(items: list, enabled: set) -> list:
    """Every tool that is ON but has no switch row - and any this page just
    turned OFF (D4, 2026-11-04).

    Since 2026-11-04 every tool this PC knows has a switch row, so what lands
    here is a name this PC does not know (a drop-in program's own tool) and the
    five NOT_A_SWITCH tools when the settings file happens to name them. The
    state is the settings file's own (`enabled`, from tools_enabled_set), never
    a guess. `switchable: False` says plainly that this page offers no ON
    switch for the row; the page draws it with an OFF switch only. A row turned
    off here stays in `_T_STATE["off_rows"]` so it can say OFF instead of
    vanishing; a tool the file lists again wins over that, because the file is
    the truth.
    """
    known = {real_tool(str(i.get("id") or "")) for i in items}
    with _T_LOCK:
        off_rows = dict(_T_STATE["off_rows"])
    # real_tool: an old "email_read" saved in the file is the email_check row,
    # not a second row of its own.
    on_now = {real_tool(str(n)) for n in enabled}
    names = {n for n in on_now if n not in known}
    names.update(n for n in off_rows if n not in known and n not in on_now)
    rows = []
    for name in sorted(names):
        on = name in on_now
        why = None
        if name == "run_data_script" and on:
            # 2026-12-08, live test 49: the settings file named this tool, so
            # the row said ON, while the real switch (Settings, Data sandbox)
            # was off and the AI was NOT offered it. The turn reads the sandbox
            # switch, so the row must too.
            try:
                import jarvis_sandbox_exec as _SB
                sandbox_on = bool(_SB.enabled())
            except Exception:                           # noqa: BLE001
                sandbox_on = False
            if not sandbox_on:
                on = False
                why = TOOLS_SANDBOX_LISTED_BUT_OFF
        row = {"id": name, "title": tool_label(name), "group": TOOLS_EXTRA_GROUP,
               "on": on, "waiting": False, "switchable": False,
               "why": why or _extra_tool_why(name, on)}
        if not on and isinstance(off_rows.get(name), dict):
            row["last"] = dict(off_rows[name])
        rows.append(row)
    return rows


def tools_status(*, here: bool = False) -> dict:
    """The switch list the desktop shows: every in-app switch, grouped.

    EVERY tool the AI model can be offered has a switch here since 2026-11-04
    (the owner's decision), in eight groups - the raw and everyday ones
    included. The vault organizer's own switch rides beside them as a different
    kind of row; the four tools whose own switch decides them are named in
    `not_switchable` with the plain reason, so the page points at the real
    switch instead of drawing one that would do nothing; and `extra` lists
    every OTHER name in the settings file - a drop-in program's own tool, or
    one of the four - with its real state and a plain reason (D4). `extra`
    rows can be turned OFF from the page; an ON switch exists for every tool
    this PC knows (`items`).

    `github_group` is the ONE master switch that speaks for several tools
    (2026-11-10, the owner's ruling): it is a SEPARATE object beside `vault`,
    NOT an item in `items`, so the per-tool list (and every app's pin on it)
    stays exactly what it is. It writes/removes the twenty GITHUB_TOOLS names in
    one atomic step; OFF is instant, ON is one card plus Windows Hello.

    `github_mode` (2026-11-25) is a second object beside `github_group`: full
    GitHub mode's own state, one line of effect and where it changes. It is not
    an item either - it is a mode, not a tool - and its ON is the same
    PC-requested card shape, while its OFF is instant from either app.
    """
    enabled = tools_enabled_set()
    with _T_LOCK:
        pending = dict(_T_STATE["pending"])
        last_all = dict(_T_STATE["last"])
    pending_tool = real_tool(str(pending.get("tool") or "")) if pending else ""
    items = []
    for title, tools in SWITCHABLE_GROUPS:
        for tool in tools:
            waiting = bool(pending) and (pending_tool == real_tool(tool)
                                         or real_tool(tool) in tools_many_names(pending_tool))
            last = dict(last_all) if (last_all.get("tool")
                                      and real_tool(str(last_all["tool"])) == real_tool(tool)) else None
            items.append({"id": tool, "title": tool_label(tool), "group": title,
                          "on": real_tool(tool) in enabled, "waiting": waiting,
                          "last": last})
    enabled_real = {real_tool(str(n)) for n in enabled}
    group_have = [t for t in GITHUB_TOOLS if t in enabled_real]
    group_waiting = bool(pending) and pending_tool == GITHUB_TOOLS_GROUP
    group_last = dict(last_all) if (
        last_all.get("tool")
        and real_tool(str(last_all["tool"])) == GITHUB_TOOLS_GROUP) else None
    github_group = {
        "id": GITHUB_TOOLS_GROUP,
        "title": GITHUB_TOOLS_GROUP_TITLE,
        # The group it is drawn in, read from the same table the per-tool rows
        # use, so it can never end up somewhere else than "Atlas's own tools".
        "group": GROUP_FOR_TOOL.get("github_list", "Atlas's own tools"),
        "what": GITHUB_TOOLS_GROUP_WHAT,
        "tools": list(GITHUB_TOOLS),
        "on": len(group_have) == len(GITHUB_TOOLS),
        # True only when SOME of the twenty are on: the row must say that, never
        # show "on" for a partial list.
        "partial": 0 < len(group_have) < len(GITHUB_TOOLS),
        "on_count": len(group_have),
        "total": len(GITHUB_TOOLS),
        "waiting": group_waiting,
        "can_enable": bool(here),
        "last": group_last,
    }
    return {"label": TOOLS_LABEL, "detail": TOOLS_DETAIL, "can_enable": bool(here),
            "items": items,
            "groups": [{"title": title, "ids": list(tools)}
                       for title, tools in SWITCHABLE_GROUPS],
            "vault": _vault_switch_status(here),
            # Full GitHub mode (2026-11-25) sits BESIDE the group object, not
            # inside it: `github_group` is one switch over twenty tools, and this
            # is the mode that happens to offer the same twenty. Both apps draw
            # its own row from these keys - `on`, `can_enable`, `effect` and
            # `where` - and OFF is instant from either app, so a phone may draw
            # the off half even though it can never draw the on.
            "github_mode": github_mode_view(here=here),
            "github_group": github_group,
            # 2026-12-26: the owner's GitHub shortcuts and explanation switch,
            # drawn as rows by both apps in the PC's own words.
            "github_prefs": github_prefs_view(here=here),
            "extra": _extra_tool_rows(items, enabled),
            # Q7 (2026-11-06): the tools this build offers that the owner's own
            # [tools].enabled does not name, with the pill's own words. Read
            # only - it never writes a line, and turning one on is still its
            # own card via request_tool_enable.
            "new_off": {"label": NEW_OFF_LABEL, "why": NEW_OFF_WHY,
                        "items": newly_off_tools(enabled)},
            "not_switchable": {
                "ids": list(NOT_A_SWITCH),
                "labels": {tool: tool_label(tool) for tool in NOT_A_SWITCH},
                "why": TOOLS_NOT_SWITCHED_WHY,
            }}


def settings_path() -> Path:
    """asks_first.json in the Atlas settings folder."""
    return _config_dir() / "asks_first.json"


_S_LOCK = threading.Lock()


def lights_setting() -> dict:
    """{"on": bool, "why": str}. No file: off (the default). Unreadable,
    not JSON, or not true/false: off, and `why` says so."""
    try:
        raw = settings_path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"on": False, "why": ""}
    except OSError as exc:
        return {"on": False, "why": f"the settings file for this page could not be read "
                                    f"({type(exc).__name__}), so every change in your home "
                                    f"asks"}
    try:
        doc = json.loads(raw)
        if not isinstance(doc, dict):
            raise ValueError
    except Exception:
        return {"on": False, "why": _LIGHTS_DAMAGED}
    on = doc.get("lights", False)
    if not isinstance(on, bool):
        return {"on": False, "why": _LIGHTS_DAMAGED}
    return {"on": on, "why": ""}


def set_lights(on: bool) -> dict:
    """Write the setting. Only request_lights() calls this with True, and
    only on an approved card."""
    with _S_LOCK:
        p = settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps({"lights": bool(on), "changed": time.time()}),
                       encoding="utf-8")
        os.replace(tmp, p)
    return dict(lights_setting(), ok=True)


_LS_LOCK = threading.Lock()
_LS_STATE: dict = {"pending": {}, "withdrawn": set(), "last": {}, "latest": {}}
_LS_SWITCH = threading.Lock()


def lights_on() -> bool:
    """What jarvis_agent.py asks: is the setting on? Fails to off."""
    try:
        return lights_setting()["on"] is True
    except Exception:
        return False


def lights_status() -> dict:
    """{"on", "waiting", "last", "why", "label", "detail"} - the switch as
    the apps show it."""
    st = lights_setting()
    with _LS_LOCK:
        waiting = bool(_LS_STATE["pending"])
        last = dict(_LS_STATE["last"]) or None
    return {"on": st["on"], "waiting": waiting, "last": last, "why": st["why"],
            "label": LIGHTS_LABEL, "detail": LIGHTS_DETAIL}


def _lights_finish(pid: str, outcome: str, why: str = "") -> None:
    with _LS_LOCK:
        if _LS_STATE["pending"].get("id") == pid:
            _LS_STATE["pending"].clear()
        _LS_STATE["withdrawn"].discard(pid)
        if _LS_STATE["latest"].get("id") not in (None, pid):
            return
        _LS_STATE["last"].clear()
        _LS_STATE["last"].update(outcome=outcome, why=why, at=time.time(),
                                 message=LIGHTS_LAST_WORDS.get(outcome, ""))
    _audit("asks_first.lights.card", {"outcome": outcome})


def _lights_decide(pid: str, apply: Callable[[bool], dict], gate: Callable,
                   tier_of: Callable[[str], str]) -> None:
    detail = {"text": LIGHTS_CARD, "what": "switch the lights, plugs and fans you name "
                                          "without a card", "setting": "lights without a card",
              "to": True, "leaves_this_pc": False}
    try:
        v = gate(LIGHTS_ACTION, detail, LIGHTS_CARD)
    except Exception as exc:
        return _lights_finish(pid, "refused", f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    outcome = getattr(v, "outcome", None)
    if vtier != "ask" or tier_of(LIGHTS_ACTION) != "ask":
        return _lights_finish(pid, "refused", f"the gate answered at tier {vtier!r}, which is "
                                              f"not a person saying yes")
    if not _person_said_yes(v):
        if outcome in ("denied", "timed_out"):
            return _lights_finish(pid, outcome)
        return _lights_finish(pid, "refused", str(getattr(v, "reason", "refused"))[:200])
    with _LS_SWITCH:
        with _LS_LOCK:
            withdrawn = pid in _LS_STATE["withdrawn"]
        if withdrawn:
            return _lights_finish(pid, "withdrawn")
        try:
            out = apply(True) or {}
        except Exception as exc:
            return _lights_finish(pid, "failed", type(exc).__name__)
        if out.get("ok") is False or out.get("on") is not True:
            return _lights_finish(pid, "failed", str(out.get("why") or ""))
        _lights_finish(pid, "enabled")


def request_lights(enabled, *, gate: Optional[Callable] = None,
                   tier_of: Optional[Callable[[str], str]] = None,
                   spawn: Optional[Callable] = None,
                   apply: Optional[Callable[[bool], dict]] = None) -> tuple:
    """POST /api/asks_first/lights {"enabled": bool}. (code, body). OFF at
    once; ON through ONE approval card."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    apply = apply or set_lights
    s = _LS_STATE
    if not isinstance(enabled, bool):
        return 400, {"ok": False, "error": 'need {"enabled": true|false}'}
    if not enabled:
        with _LS_SWITCH:
            with _LS_LOCK:
                if s["pending"]:
                    s["withdrawn"].add(s["pending"]["id"])
                    s["pending"].clear()
            try:
                apply(False)
            except Exception as exc:
                return 500, {"ok": False,
                             "error": f"could not save the setting ({type(exc).__name__})"}
        _audit("asks_first.lights.off", {})
        return 200, dict(ok=True, lights=lights_status(), waiting=False,
                         message="Done - every change in your home asks you first again.")
    if lockdown_on():
        return 409, {"ok": False, "error": LOCKDOWN_NO_LOOSEN, "lockdown": True}
    with _LS_LOCK:
        waiting = bool(s["pending"])
    if lights_setting()["on"] and not waiting:
        return 200, dict(ok=True, lights=lights_status(), waiting=False,
                         message="It is already on.")
    tier = tier_of(LIGHTS_ACTION)
    if tier != "ask":
        return 503, {"ok": False, "error": (
            f"{LIGHTS_ACTION} is tier {tier!r} in jarvis-framework.toml; this setting needs a "
            f"person to say yes, so it must be 'ask'")}
    with _LS_LOCK:
        pid = None if s["pending"] else uuid.uuid4().hex
        if pid is not None:
            s["pending"].update(id=pid, since=time.time())
            s["latest"]["id"] = pid
    if pid is None:
        return 202, dict(ok=True, lights=lights_status(), waiting=True,
                         message="A card to turn this on is already waiting for your "
                                 "approval.")
    try:
        spawn(lambda: _lights_decide(pid, apply, gate, tier_of))
    except Exception:
        with _LS_LOCK:
            s["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, dict(ok=True, lights=lights_status(), waiting=True,
                     message="Waiting for your approval. Nothing changes unless you approve "
                             "the card, on your PC or phone.")


#: The device words an entity's own name may hold without the owner saying
#: them ("light.kitchen_light" is named by "the kitchen light").
_DEVICE_WORDS = frozenset({"light", "lights", "lamp", "lamps", "bulb", "bulbs", "switch",
                           "switches", "plug", "plugs", "socket", "sockets", "fan", "fans",
                           "strip", "led", "leds", "the"})


def named_in(entity_id: str, words: str) -> bool:
    """Did the owner's own words name this device? Every word of its id,
    after the domain and the device words, must be there as a whole word
    ("light.kitchen_ceiling" needs "kitchen" and "ceiling"). An id with no
    such word ("light.light_2" needs "2") is named only by those."""
    _, _, obj = str(entity_id or "").lower().partition(".")
    need = [w for w in obj.split("_") if w and w not in _DEVICE_WORDS]
    if not need:
        return False
    have = set(re.findall(r"[a-z0-9]+", str(words or "").lower()))
    plural = {h[:-1] for h in have if h.endswith("s")} | {h + "s" for h in have}
    return all(w in have or w in plural for w in need)


def lights_without_card(plan, owner_words: str, *, shaped: str) -> str:
    """"" when this home_control call may run WITHOUT a card, else why not
    (for the audit log - the call then goes to the gate as before).

    Every condition must hold:
      * the setting is on (off by default; a damaged file is off);
      * `shaped` is "": nothing from outside shaped this turn (a reading
        tool ran, the conversation is tainted, the newest message was
        pasted, shared or not the owner's own, or the app sent text of its
        own - jarvis_agent._TurnWatch.note_needs_a_person(), the note
        writes' test);
      * the plan is lights, switches and fans only, on, off or toggle, none
        of them a lock, door, alarm, cover, gate or anything that stands
        alone (jarvis_home.everyday_problem);
      * every device was named in the owner's newest message (named_in)."""
    if not lights_on():
        return "the setting is off"
    if lockdown_on():
        return "Lockdown is on"
    if shaped:
        return "outside text shaped this turn"
    try:
        import jarvis_home as HOME
        problem = HOME.everyday_problem(plan)
    except Exception as exc:
        return f"the plan could not be checked ({type(exc).__name__})"
    if problem:
        return problem
    ids = [getattr(q, "entity_id", "") for q in getattr(plan, "queries", []) or []]
    if not ids or not all(named_in(e, owner_words) for e in ids):
        return "a device was not named in your own words"
    return ""


def record_no_card(plan) -> None:
    """The audit line for a home change made without a card: the devices
    and the service, never anything else.

    Only the requests that ACT are named. A service-call plan carries each
    device's read-only readback (`GET /api/states/<eid>`) beside its call, so
    naming every query's `entity_id` would name each device twice, and the
    service would be read off a readback that has none."""
    acts = [q for q in (getattr(plan, "queries", None) or [])
            if not getattr(q, "verify", False)]
    _audit("asks_first.lights.no_card", {
        "entities": list(dict.fromkeys(getattr(q, "entity_id", "") for q in acts)),
        "service": (getattr(acts[0] if acts else None, "url", "") or "")
        .rsplit("/api/services/", 1)[-1]})


# ---------------------------------------------------------------------------
# Lockdown - every way out of this PC asks first, or stops (2026-09-28)
# ---------------------------------------------------------------------------

#: The pseudo-action on POST /api/asks_first/tier: {"action": "lockdown",
#: "ask": true} turns it on, "ask": false asks to turn it off.
LOCKDOWN = "lockdown"

#: The ways out of this PC (docs/ARCHITECTURE.md section 4) that go through
#: the tier table: while Lockdown is on, each of these whose line says
#: "auto" or "notify" is "ask" (lockdown_tier). "never" stays "never". A
#: plug-in program's own tool (mcp__<server>__<tool>) is covered by its
#: prefix, though every such call already asks.
LOCKDOWN_ACTIONS = frozenset({
    # web search and research
    "search_the_web", "web_research", "research_authenticated",
    "jarvis_research_run", "jarvis_research_run_authenticated",
    # the owner's own accounts: calendar, email, Home Assistant
    "calendar_read", "read_calendar", "email_read", "home_read", "home_control",
    # sending, saving and tidying email
    "send_email", "draft_email", "tidy_inbox",
    # an address the owner typed, and GitHub watches
    "news_read", "page_read", "read_web_page", "read_web_pages", "web_archive", "github_read", "youtube_captions_read", "quiz_cloud_grade",
    # an outside skill market (jarvis_skill_import.py, 2026-12-19): a download
    # reaches clawhub.ai or GitHub, so Lockdown stops it
    "skill_market_fetch",
    # the official Ollama installer from GitHub (2026-12-21)
    "update_ollama",
    # your own GitHub, on demand (2026-11-03): all four leave this PC through
    # api.github.com with the owner's token. They ship as "ask", so Lockdown
    # changes nothing today - they are here so that a line loosened to
    # "notify" one day still asks while Lockdown is on, like every other way
    # out of this PC on this list.
    "github_inspect", "github_comment", "github_open_issue", "github_rerun_workflow",
    # The library search's own two actions. Both ship "auto" and both leave this
    # PC for api.github.com, so without these two names a search went out under
    # Lockdown with no card (found 2026-12-30).
    "github_search_run", "github_search_run_authenticated",
    # The one CREATE (2026-11-09): it makes a new repository on GitHub in the
    # owner's name, and Atlas cannot delete it afterwards. It ships as "ask";
    # it is here so a line loosened one day still asks while Lockdown is on.
    "github_create_repo",
    # The two WRITES of 2026-11-10: a merge changes GitHub in the owner's name,
    # and a push adds commits to one of his branches. Both leave this PC through
    # api.github.com with the saved token, and neither can be undone by Atlas.
    # They ship as "ask", so Lockdown changes nothing today; they are listed so
    # that a tier line loosened one day still asks while Lockdown is on, like
    # every other way out of this PC on this list.
    "github_merge_pr", "github_fix_and_push",
    # The 2026-11-10 22:30/23:00 writes: every one can change GitHub in the
    # owner's name with the saved token, so each is on the Lockdown list too.
    "github_open_pr", "github_workflow", "github_issue_labels",
    "github_edit_pr", "github_pr_review", "github_issue_state",
    # the browser, a cloud AI model, models and tool updates from the internet
    "control_browser", "cloud_model", "browse_model_catalog", "download_model",
    "check_tool_updates",
    # anything that would spend or post
    "spend_money", "post_to_external_service",
})
_LOCKDOWN_PREFIXES = ("mcp__",)

LOCKDOWN_LABEL = "Lockdown"
LOCKDOWN_DETAIL = ("One tap stops anything leaving your PC without asking: web, email, calendar, "
                   "smart home, news, cloud AI, chatbots, online weather and the rest. Turning it off needs an approval "
                   "card and Windows Hello on the PC.")
LOCKDOWN_ON_SAYS = ("Lockdown is on: everything that would leave this PC asks you first, and "
                    "anything that runs by itself (\"tell me when\", news, the briefing's "
                    "calendar and email, chatbot conversations, the online weather) has "
                    "stopped.")
LOCKDOWN_OFF_SAYS = "Lockdown is off: everything asks first as your settings say."
LOCKDOWN_ON_LABEL = "Turn on Lockdown"
LOCKDOWN_OFF_LABEL = "Turn off Lockdown"
LOCKDOWN_PC_ONLY = ("Lockdown can only be turned off on the PC (Settings, What asks first), "
                    "with an approval card and Windows Hello.")
LOCKDOWN_WAITING = "Waiting for your yes on the approval card, and Windows Hello, on your PC."
LOCKDOWN_ROW_NOTE = "Lockdown is on, so this asks you first - or stops, if it runs by itself."
LOCKDOWN_NO_LOOSEN = ("Lockdown is on, so nothing can be loosened - turn Lockdown off first "
                      "(on the PC, with an approval card and Windows Hello).")
LOCKDOWN_DONE = ("Lockdown is on. Everything that would leave this PC asks you first, and "
                 "anything that runs by itself has stopped. Turning it off takes the PC, an "
                 "approval card and Windows Hello.")
LOCKDOWN_ALREADY = "Lockdown is already on."
LOCKDOWN_ALREADY_OFF = "Lockdown is already off."
LOCKDOWN_NO_OWNER_CHECK = ("Your PC's Atlas cannot ask Windows Hello itself yet, so Lockdown "
                           "cannot be turned off from the app - run apply-patches.ps1 on the PC.")
_LOCKDOWN_DAMAGED = ("the Lockdown file on this PC could not be read, so Lockdown counts as ON. "
                     "Turn it off on the PC to rewrite it")

LOCKDOWN_CARD = "\n".join([
    "Turn off Lockdown?",
    "",
    "Lockdown makes every way out of this PC ask you first, or stop. Turning it off puts back "
    "what your settings file says: web search, research, your calendar, email and Home "
    "Assistant, news feeds and \"tell me when\" watches, plug-in programs, cloud AI models, "
    "chatbot conversations, the online weather and checking for tool updates go back to "
    "asking only when your settings say so.",
    "",
    "Nothing in your settings file changes - Lockdown only sits on top of it.",
    "",
    "Approving it needs Windows Hello on this PC, or your phone's fingerprint. You can turn Lockdown on again at any time "
    "from either app, and that is instant.",
    "",
    "If you did not just do this, say no.",
    "",
    "If you say no: nothing changes - Lockdown stays on.",
])

LOCKDOWN_LAST_WORDS = {
    "off": "You approved the card, so Lockdown is off.",
    "denied": "The card was turned down, so Lockdown is still on.",
    "timed_out": "Nobody answered the card in time, so Lockdown is still on.",
    "refused": "Your PC's settings do not let this be approved, so Lockdown is still on.",
    "withdrawn": "You turned Lockdown on again while the card waited, so approving it changed "
                 "nothing.",
    "failed": "It was approved, but the Lockdown file could not be changed, so Lockdown is "
              "still on.",
}


def lockdown_path() -> Path:
    """lockdown.json in the Atlas settings folder."""
    return _config_dir() / "lockdown.json"


_K_LOCK = threading.Lock()
_K_STATE: dict = {"pending": {}, "withdrawn": set(), "last": {}, "latest": {}}
_K_SWITCH = threading.Lock()
#: (path, mtime_ns, size) -> the setting, so the framework's every tier
#: lookup costs one os.stat, not a read.
_K_CACHE_LOCK = threading.Lock()
_K_CACHE: dict = {}


def lockdown_setting() -> dict:
    """{"on": bool, "why": str}. No file: off (the default). A file that
    cannot be read, is not JSON, or does not say true/false: ON - it fails
    closed, and `why` says so."""
    p = lockdown_path()
    try:
        st = os.stat(p)
    except FileNotFoundError:
        return {"on": False, "why": ""}
    except OSError:
        return {"on": True, "why": _LOCKDOWN_DAMAGED}
    key = (str(p), st.st_mtime_ns, st.st_size)
    with _K_CACHE_LOCK:
        if _K_CACHE.get("key") == key:
            return dict(_K_CACHE["value"])
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        on = doc.get("on") if isinstance(doc, dict) else None
        value = {"on": on, "why": ""} if isinstance(on, bool) else {"on": True,
                                                                     "why": _LOCKDOWN_DAMAGED}
    except FileNotFoundError:
        return {"on": False, "why": ""}
    except Exception:
        value = {"on": True, "why": _LOCKDOWN_DAMAGED}
    with _K_CACHE_LOCK:
        _K_CACHE["key"] = key
        _K_CACHE["value"] = dict(value)
    return value


def _trusted_status() -> dict:
    try:
        import jarvis_trusted
        return jarvis_trusted.status()
    except Exception:                                   # noqa: BLE001
        return {"on": False, "line": "", "ended": "", "ended_at": ""}


def lockdown_on() -> bool:
    """Is Lockdown on? What every other module asks. Never raises; anything
    odd reads as ON."""
    try:
        return lockdown_setting()["on"] is True
    except Exception:
        return True


def is_way_out(action: str) -> bool:
    a = str(action or "")
    return a in LOCKDOWN_ACTIONS or a.startswith(_LOCKDOWN_PREFIXES)


def lockdown_tier(action: str, tier: str) -> str:
    """The tier Lockdown leaves for `action` whose file line says `tier`:
    "ask" for a way out that would otherwise go ahead ("auto"/"notify")
    while Lockdown is on; `tier` itself otherwise. Only ever stricter.
    rebuilt/jarvis_framework.action_tier() calls this on every lookup."""
    if tier in ("auto", "notify") and is_way_out(action) and lockdown_on():
        return "ask"
    return tier


def locked_down(action: str) -> bool:
    """Is this action asking only because Lockdown is on?"""
    if not is_way_out(action) or not lockdown_on():
        return False
    return _file_tier(action) in ("auto", "notify")


def _file_tier(action: str) -> str:
    """The tier the settings file itself gives, without Lockdown."""
    try:
        if fw is not None and hasattr(fw, "file_action_tier"):
            t = str(fw.file_action_tier(action))
        else:
            t = str(_file_tiers().get(action) or _tier(action))
    except Exception:
        return "ask"
    return t if t in SAYS else "ask"


def set_lockdown(on: bool) -> dict:
    """Write the setting. Only request_lockdown() calls this with False, and
    only on an approved card."""
    with _S_LOCK:
        p = lockdown_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps({"on": bool(on), "changed": time.time()}), encoding="utf-8")
        os.replace(tmp, p)
    with _K_CACHE_LOCK:
        _K_CACHE.clear()
    return dict(lockdown_setting(), ok=True)


def _publish_lockdown(on: bool) -> None:
    """A doorbell for both apps: {"on": bool}, never anything else."""
    try:
        import jarvis_events
        jarvis_events.BUS.publish("lockdown", {"on": bool(on)})
    except Exception:
        pass


def lockdown_status(*, here: bool = False) -> dict:
    """{"on", "waiting", "last", "why", "says", "label", "detail",
    "can_turn_off"} - Lockdown as both apps show it. `can_turn_off` only for
    a request from this PC."""
    st = lockdown_setting()
    with _K_LOCK:
        waiting = bool(_K_STATE["pending"])
        last = dict(_K_STATE["last"]) or None
    return {"on": st["on"], "waiting": waiting, "last": last, "why": st["why"],
            "says": LOCKDOWN_ON_SAYS if st["on"] else LOCKDOWN_OFF_SAYS,
            "label": LOCKDOWN_LABEL, "detail": LOCKDOWN_DETAIL,
            "can_turn_off": bool(here) and st["on"]}


def _lockdown_finish(pid: str, outcome: str, why: str = "") -> None:
    with _K_LOCK:
        if _K_STATE["pending"].get("id") == pid:
            _K_STATE["pending"].clear()
        _K_STATE["withdrawn"].discard(pid)
        if _K_STATE["latest"].get("id") not in (None, pid):
            return
        _K_STATE["last"].clear()
        _K_STATE["last"].update(outcome=outcome, why=why, at=time.time(),
                                message=LOCKDOWN_LAST_WORDS.get(outcome, ""))
    _audit("asks_first.lockdown.card", {"outcome": outcome})


def _lockdown_decide(pid: str, gate: Callable, tier_of: Callable, write: Callable) -> None:
    detail = {"text": LOCKDOWN_CARD, "what": "turn off Lockdown", "setting": LOCKDOWN,
              "to": False, "leaves_this_pc": False}
    try:
        v = gate(LOOSEN_ACTION, detail, LOCKDOWN_CARD)
    except Exception as exc:
        return _lockdown_finish(pid, "refused", f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    outcome = getattr(v, "outcome", None)
    if vtier != "ask" or tier_of(LOOSEN_ACTION) != "ask":
        return _lockdown_finish(pid, "refused", f"the gate answered at tier {vtier!r}, which "
                                                f"is not a person saying yes")
    if not _person_said_yes(v):
        if outcome in ("denied", "timed_out"):
            return _lockdown_finish(pid, outcome)
        return _lockdown_finish(pid, "refused", str(getattr(v, "reason", "refused"))[:200])
    with _K_SWITCH:
        with _K_LOCK:
            withdrawn = pid in _K_STATE["withdrawn"]
        if withdrawn:
            return _lockdown_finish(pid, "withdrawn")
        try:
            out = write(False) or {}
        except Exception as exc:
            return _lockdown_finish(pid, "failed", type(exc).__name__)
        if out.get("ok") is False or out.get("on") is not False:
            return _lockdown_finish(pid, "failed", str(out.get("why") or ""))
    _audit("asks_first.lockdown", {"on": False})
    _publish_lockdown(False)
    _lockdown_finish(pid, "off")


#: The modules whose already-running work Lockdown ends at once, each by its
#: own stop_for_lockdown() (quick, never waits). Only a module already
#: loaded can have anything running, so none is imported here.
LOCKDOWN_STOPPERS = ("jarvis_chatbot_compare", "jarvis_chatbot", "jarvis_tellme")


def _stop_running_ways_out() -> list:
    """Lockdown just came on: end what is already talking to the outside by
    itself (a chatbot conversation or comparison, the instant email watch's
    open connection to the mail server). The online weather needs
    no stop - jarvis_sky reads Lockdown before every fetch. Returns the
    words of what was stopped; a stopper that fails is skipped (each also
    reads Lockdown itself before its next message)."""
    import sys
    said = []
    for name in LOCKDOWN_STOPPERS:
        mod = sys.modules.get(name)
        fn = getattr(mod, "stop_for_lockdown", None) if mod is not None else None
        if not callable(fn):
            continue
        try:
            words = fn()
        except Exception:
            continue
        if words:
            said.append(str(words))
    return said


def request_lockdown(on, *, peer=None, local=None, gate: Optional[Callable] = None,
                     tier_of: Optional[Callable[[str], str]] = None,
                     spawn: Optional[Callable] = None,
                     write: Optional[Callable[[bool], dict]] = None,
                     armed: Optional[Callable[[], bool]] = None,
                     here: Optional[bool] = None) -> tuple:
    """Lockdown ON (at once, from anywhere) or OFF (the PC only, ONE
    loosening card plus Windows Hello). (code, body)."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    write = write or set_lockdown
    armed = armed or _owner_check_armed
    if not isinstance(on, bool):
        return 400, {"ok": False, "error": 'need {"action": "lockdown", "ask": true|false}'}
    if on:
        # Stricter: at once, never a card - it only makes Atlas ask more. A
        # card waiting to turn it off is withdrawn.
        with _K_SWITCH:
            with _K_LOCK:
                p = _K_STATE["pending"]
                if p:
                    _K_STATE["withdrawn"].add(p["id"])
                    p.clear()
            already = lockdown_setting()
            if already["on"] and not already["why"]:
                return 200, {"ok": True, "changed": False, "message": LOCKDOWN_ALREADY,
                             "lockdown": lockdown_status(here=_here(here, peer, local))}
            try:
                write(True)
            except Exception as exc:
                return 500, {"ok": False,
                             "error": f"could not turn Lockdown on ({type(exc).__name__})"}
        _audit("asks_first.lockdown", {"on": True})
        _reset_browser_for_lockdown()
        _publish_lockdown(True)
        _stop_running_ways_out()
        return 200, {"ok": True, "changed": True, "message": LOCKDOWN_DONE,
                     "lockdown": lockdown_status(here=_here(here, peer, local))}
    # Off: the PC only, one card plus Windows Hello.
    if not _here(here, peer, local):
        return 403, {"ok": False, "error": LOCKDOWN_PC_ONLY, "pc_only": True}
    st = lockdown_setting()
    if not st["on"]:
        return 200, {"ok": True, "changed": False, "message": LOCKDOWN_ALREADY_OFF,
                     "lockdown": lockdown_status(here=True)}
    if not armed():
        return 503, {"ok": False, "error": LOCKDOWN_NO_OWNER_CHECK}
    t = tier_of(LOOSEN_ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": (
            f"{LOOSEN_ACTION} is tier {t!r} in jarvis-framework.toml; turning Lockdown off "
            f"needs a person to say yes, so it must be 'ask'")}
    with _K_LOCK:
        if _K_STATE["pending"]:
            return 409, {"ok": False, "error": "A card to turn Lockdown off is already waiting "
                                               "- answer it first."}
        pid = uuid.uuid4().hex
        _K_STATE["pending"].update(id=pid, since=time.time())
        _K_STATE["latest"]["id"] = pid
    try:
        spawn(lambda: _lockdown_decide(pid, gate, tier_of, write))
    except Exception:
        with _K_LOCK:
            _K_STATE["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True, "lockdown": lockdown_status(here=True),
                 "message": "Waiting for your approval. Approve the card on this PC - it asks "
                            "Windows Hello - and Lockdown turns off."}


# ---------------------------------------------------------------------------
# BROWSER TRUST: reading a site you named without a card (the owner's trust
# levels, 2026-12-12: "Build all of them with options and pros and cons
# clearly listed"). Three choices, each with its pros and cons on the page:
#
#   "ask"  - Always ask (the default). Every browser plan shows a card. The
#            settings-file line below is ignored, whatever it says.
#   "app"  - Switched on in the app: ONE approval card (Windows Hello on the
#            PC, or the phone's fingerprint or PIN). Choosing it writes the
#            line below as "auto".
#   "file" - Only while your settings file says so: the app never writes the
#            line; you add `browser_read_named = "auto"` under
#            [autonomy.tiers] in jarvis-framework.toml yourself, and taking it
#            out (or choosing "Always ask") puts the card back.
#
# Even when it is on, only a plan that READS a site the owner named in their
# own words, in a turn nothing from outside shaped, skips the card
# (jarvis_browser_control.read_named_problem says exactly which). Clicking,
# typing, forms, signing in, other sites and every bank, password manager,
# webmail and health site still ask or stay refused.
#
#   * Moving to "ask" is at once, from either app, by chat or by voice, and it
#     also writes the line back to "ask".
#   * Moving to "app" or "file" loosens: ONE card of LOOSEN_ACTION, always
#     checked (Windows Hello on the PC, or the phone's own signed fingerprint
#     or PIN), asked for from either app (the owner's pick, 2026-12-20, in line
#     with the 2026-12-13 "a phone may loosen with one card" change), and
#     refused while Lockdown is on.
#   * Turning Lockdown on RESETS it: the choice goes back to "ask" and the line
#     is written back to "ask", so turning Lockdown off later does not bring
#     it back by itself.
#   * Kept in browser_trust.json in the Atlas settings folder:
#     {"mode": "ask"|"app"|"file", "changed": epoch}. No file: "ask". A
#     damaged file: "ask", and the page says why.
# The choice travels on POST /api/asks_first/tier as
# {"action": "browser_read_named", "mode": "<choice>"} - the route every
# switch on this page already uses, so no new route is added.
# ---------------------------------------------------------------------------

BROWSER_ACTION = "browser_read_named"
BROWSER_MODES = ("ask", "app", "file")
BROWSER_LINE = 'browser_read_named = "auto"'
BROWSER_LABEL = "Reading a website you named"
BROWSER_DETAIL = ("Whether Atlas may open and read a website you named yourself - "
                  "\"read the BBC's front page\" - without a card. Only reading: clicking, "
                  "typing, forms and signing in always ask, and banks, password managers, "
                  "email and health sites stay refused at every choice. After Atlas reads a "
                  "page, the next step in that conversation asks again.")
BROWSER_CHOICES = (
    {"id": "ask", "label": "Always ask (recommended)",
     "pros": "You see every website Atlas opens before it opens it. Nothing to set up.",
     "cons": "One card each time, even for a page you just named."},
    {"id": "app", "label": "Let me switch it on in the app",
     "pros": "No card to read a site you named. Switched on with one approval card "
             "(your phone's fingerprint or PIN, or Windows Hello on the PC); switching "
             "back is instant from either app.",
     "cons": "Atlas chooses the exact page on that site, and a page you never saw can "
             "carry words meant to steer it (the next step then asks again)."},
    {"id": "file", "label": "Only while my settings file says so",
     "pros": "Two locks: one approval card, and then a line you add on the PC "
             "to your settings file by hand. Nothing in an app or a chat can add the line.",
     "cons": "Fiddly: you edit a text file on the PC. The same page risk as the choice "
             "above once the line is there."},
)
BROWSER_WAITING = ("Waiting for your yes on the approval card: your phone's fingerprint or "
                   "PIN, or Windows Hello on the PC.")
#: Shown instead of the looser choices while they cannot be asked for (Lockdown).
BROWSER_LOCKED = ("Lockdown is on, so Atlas can only ask before reading a website. Turn "
                  "Lockdown off first to choose one of the other two.")
#: What the looser choices take, said beside them on the phone.
BROWSER_CARD = ("The other two choices take one approval card: approve it on your phone with "
                "your fingerprint or PIN, or on the PC with Windows Hello. \"Always ask\" "
                "works at once, from either app.")
BROWSER_BAD = 'need {"action": "browser_read_named", "mode": "ask"|"app"|"file"}'
BROWSER_FILE_SAYS = ("Add this line under [autonomy.tiers] in jarvis-framework.toml on the PC: "
                     + BROWSER_LINE + ". Taking it out puts the card back.")
BROWSER_LAST_WORDS = {
    "chosen": "You approved the card, so the new choice is on.",
    "denied": "The card was turned down, so nothing changed.",
    "timed_out": "Nobody answered the card in time, so nothing changed.",
    "refused": "Your PC's settings do not let this be approved, so nothing changed.",
    "withdrawn": "You chose \"Always ask\" while the card waited, so approving it changed "
                 "nothing.",
    "failed": "It was approved, but the settings could not be saved, so nothing changed.",
}
_BROWSER_DAMAGED = ("the file that holds this choice is damaged, so Atlas always asks before "
                    "opening a website")

_B_LOCK = threading.Lock()
_B_STATE: dict = {"pending": {}, "withdrawn": set(), "last": {}, "latest": {}}
_B_SWITCH = threading.Lock()


def browser_trust_path() -> Path:
    """browser_trust.json in the Atlas settings folder (its own file, so the
    lights setting's writer never wipes it)."""
    return _config_dir() / "browser_trust.json"


def browser_setting() -> dict:
    """{"mode", "why"}. No file: "ask". Unreadable or damaged: "ask", and
    `why` says so."""
    try:
        raw = browser_trust_path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"mode": "ask", "why": ""}
    except OSError:
        return {"mode": "ask", "why": _BROWSER_DAMAGED}
    try:
        doc = json.loads(raw)
        mode = doc.get("mode") if isinstance(doc, dict) else None
    except Exception:
        mode = None
    if mode not in BROWSER_MODES:
        return {"mode": "ask", "why": _BROWSER_DAMAGED}
    return {"mode": mode, "why": ""}


def set_browser_mode(mode: str) -> dict:
    if mode not in BROWSER_MODES:
        raise ValueError(mode)
    with _S_LOCK:
        p = browser_trust_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps({"mode": mode, "changed": time.time()}), encoding="utf-8")
        os.replace(tmp, p)
    return dict(browser_setting(), ok=True)


def browser_reads_without_card(*, tier_of: Optional[Callable[[str], str]] = None) -> bool:
    """What jarvis_agent.py asks before a browser plan goes to the gate: has
    the owner chosen to let a read of a named site skip its card? Fails to
    False (a card) on any doubt, and always while Lockdown is on."""
    try:
        if lockdown_on():
            return False
        if browser_setting()["mode"] == "ask":
            return False
        return (tier_of or _tier)(BROWSER_ACTION) in ("auto", "notify")
    except Exception:
        return False


def browser_status(*, here: bool = False) -> dict:
    """The choice as both apps show it."""
    st = browser_setting()
    with _B_LOCK:
        pending = dict(_B_STATE["pending"])
        last = dict(_B_STATE["last"]) or None
    try:
        line = _file_tier(BROWSER_ACTION)
    except Exception:
        line = "ask"
    return {"mode": st["mode"], "why": st["why"], "label": BROWSER_LABEL,
            "detail": BROWSER_DETAIL, "choices": [dict(c) for c in BROWSER_CHOICES],
            "on": browser_reads_without_card(), "file_says": line,
            "file_line": BROWSER_LINE, "file_help": BROWSER_FILE_SAYS,
            "waiting": ({"mode": pending["mode"], "said": BROWSER_WAITING}
                        if pending else None),
            "last": last, "can_loosen": _can_ask_looser()}


def _browser_finish(pid: str, mode: str, outcome: str, why: str = "") -> None:
    with _B_LOCK:
        if _B_STATE["pending"].get("id") == pid:
            _B_STATE["pending"].clear()
        _B_STATE["withdrawn"].discard(pid)
        if _B_STATE["latest"].get("id") not in (None, pid):
            return
        _B_STATE["last"].clear()
        _B_STATE["last"].update(outcome=outcome, mode=mode, why=why, at=time.time(),
                                message=BROWSER_LAST_WORDS.get(outcome, ""))
    _audit("asks_first.browser.card", {"mode": mode, "outcome": outcome})


def _browser_card(mode: str) -> str:
    choice = next(c for c in BROWSER_CHOICES if c["id"] == mode)
    lines = [f"Change \"{BROWSER_LABEL}\" to: {choice['label']}", "",
             BROWSER_DETAIL, "", f"Good: {choice['pros']}", f"Watch out: {choice['cons']}"]
    if mode == "file":
        lines += ["", BROWSER_FILE_SAYS]
    lines += ["", "\"Always ask\" puts the card back at once, from either app. Turning "
                  "Lockdown on also puts it back."]
    return "\n".join(lines)


def _browser_decide(pid: str, mode: str, gate: Callable, tier_of: Callable,
                    apply: Callable[[str], dict], write: Callable) -> None:
    card = _browser_card(mode)
    detail = {"text": card, "what": "read a website you named without a card",
              "setting": BROWSER_ACTION, "to": mode, "leaves_this_pc": False}
    try:
        v = gate(LOOSEN_ACTION, detail, card)
    except Exception as exc:
        return _browser_finish(pid, mode, "refused",
                               f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    outcome = getattr(v, "outcome", None)
    if vtier != "ask" or tier_of(LOOSEN_ACTION) != "ask":
        return _browser_finish(pid, mode, "refused", f"the gate answered at tier {vtier!r}, "
                                                     f"which is not a person saying yes")
    if not _person_said_yes(v):
        if outcome in ("denied", "timed_out"):
            return _browser_finish(pid, mode, outcome)
        return _browser_finish(pid, mode, "refused", str(getattr(v, "reason", "refused"))[:200])
    with _B_SWITCH:
        with _B_LOCK:
            withdrawn = pid in _B_STATE["withdrawn"]
        if withdrawn:
            return _browser_finish(pid, mode, "withdrawn")
        if lockdown_on():
            return _browser_finish(pid, mode, "refused", LOCKDOWN_NO_LOOSEN)
        try:
            if mode == "app":
                write(BROWSER_ACTION, "auto")
            out = apply(mode) or {}
        except Exception as exc:
            return _browser_finish(pid, mode, "failed", str(exc)[:200] or type(exc).__name__)
        if out.get("mode") != mode:
            return _browser_finish(pid, mode, "failed", str(out.get("why") or ""))
    _audit("asks_first.browser", {"mode": mode, "how": "loosened"})
    _browser_finish(pid, mode, "chosen")


def _browser_back_to_ask(write: Callable, apply: Callable[[str], dict]) -> None:
    """Choice "ask", and the line written back to "ask" when it is looser. The
    line is tightened only when the file has it: an absent line already asks."""
    apply("ask")
    try:
        if _file_tier(BROWSER_ACTION) in ("auto", "notify"):
            write(BROWSER_ACTION, "ask")
    except TierFileError:
        raise
    except Exception:
        pass


def request_browser(body, *, peer=None, local=None, gate: Optional[Callable] = None,
                    tier_of: Optional[Callable[[str], str]] = None,
                    spawn: Optional[Callable] = None,
                    apply: Optional[Callable[[str], dict]] = None,
                    write: Optional[Callable] = None,
                    armed: Optional[Callable[[], bool]] = None,
                    here: Optional[bool] = None) -> tuple:
    """POST /api/asks_first/tier {"action": "browser_read_named", "mode"}.
    Also takes {"ask": true} (the page's own "Ask me first") as "ask".
    (code, body)."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    apply = apply or set_browser_mode
    write = write or (lambda a, t: set_tier(a, t))
    armed = armed or _owner_check_armed
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": BROWSER_BAD}
    mode = body.get("mode")
    if mode is None and body.get("ask") is True:
        mode = "ask"
    if mode not in BROWSER_MODES:
        return 400, {"ok": False, "error": BROWSER_BAD}
    is_here = _here(here, peer, local)
    if mode == "ask":
        # Stricter: at once, never a card, from anywhere.
        with _B_SWITCH:
            with _B_LOCK:
                p = _B_STATE["pending"]
                if p:
                    _B_STATE["withdrawn"].add(p["id"])
                    p.clear()
            was = browser_setting()["mode"]
            try:
                _browser_back_to_ask(write, apply)
            except TierFileError as exc:
                return 409, {"ok": False, "error": str(exc) + "."}
            except Exception as exc:
                return 500, {"ok": False, "error": f"could not save it ({type(exc).__name__})"}
        _audit("asks_first.browser", {"mode": "ask", "how": "stricter"})
        return 200, {"ok": True, "changed": was != "ask",
                     "browser": browser_status(here=is_here),
                     "message": "Done - Atlas asks before opening any website."}
    if lockdown_on():
        return 409, {"ok": False, "error": LOCKDOWN_NO_LOOSEN, "lockdown": True}
    if browser_setting()["mode"] == mode and (mode == "file" or browser_reads_without_card(
            tier_of=tier_of)):
        return 200, {"ok": True, "changed": False, "browser": browser_status(here=is_here),
                     "message": "That is already the choice."}
    if not armed():
        return 503, {"ok": False, "error": NO_OWNER_CHECK}
    t = tier_of(LOOSEN_ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": (
            f"{LOOSEN_ACTION} is tier {t!r} in jarvis-framework.toml; this choice needs a "
            f"person to say yes, so it must be 'ask'")}
    with _B_LOCK:
        if _B_STATE["pending"]:
            return 409, {"ok": False, "error": "A card for this choice is already waiting - "
                                               "answer it first."}
        pid = uuid.uuid4().hex
        _B_STATE["pending"].update(id=pid, mode=mode, since=time.time())
        _B_STATE["latest"]["id"] = pid
    try:
        spawn(lambda: _browser_decide(pid, mode, gate, tier_of, apply, write))
    except Exception:
        with _B_LOCK:
            _B_STATE["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True, "browser": browser_status(here=is_here),
                 "message": _loosen_waiting(is_here)}


def _reset_browser_for_lockdown() -> None:
    """Lockdown ON resets the browser choice (see BROWSER TRUST above). Best
    effort: browser_reads_without_card() is False under Lockdown anyway."""
    with _B_SWITCH:
        with _B_LOCK:
            p = _B_STATE["pending"]
            if p:
                _B_STATE["withdrawn"].add(p["id"])
                p.clear()
        try:
            if browser_setting()["mode"] != "ask" or _file_tier(BROWSER_ACTION) != "ask":
                _browser_back_to_ask(lambda a, t: set_tier(a, t), set_browser_mode)
                _audit("asks_first.browser", {"mode": "ask", "how": "lockdown"})
        except Exception:
            pass


# ---------------------------------------------------------------------------
# APP NOTES: remembering how to use an app (the owner's app-learning picks,
# 2026-12-12: "offer to save what it learned, one card each time (my pick),
# save it automatically with a Forget button, or don't remember"). Three
# choices on this page, each with its pros and cons:
#
#   "offer" - the default. Each note Atlas wants to keep is ONE approval card.
#   "auto"  - saved with no card, each listed here with a Forget. Choosing it
#             is ONE always-checked card of LOOSEN_ACTION (Windows Hello on
#             the PC, or the phone's own signed fingerprint or PIN; either app
#             may ask, 2026-12-20), because these notes come from what Atlas
#             SAW on a screen - the one exception to "learn only from the
#             owner's own words".
#   "off"   - nothing is saved, and saved notes are not shown to the model.
#
# "offer" and "off" are at once from either app, by chat or by voice. A Forget
# is at once from anywhere. Kept in app_notes_choice.json; the notes themselves
# are jarvis_phone_apps' (app_notes.json). Same route as every switch here:
# POST /api/asks_first/tier {"action": "app_notes", "mode"} or {"forget": id}.
# ---------------------------------------------------------------------------

APP_NOTES_ACTION = "app_notes"
APP_NOTES_MODES = ("offer", "auto", "off")
APP_NOTES_LABEL = "Remembering how to use an app"
APP_NOTES_DETAIL = ("When Atlas works out how to use an app on your phone - where its search "
                    "is, which tab holds your albums - it can keep a short note for next time. "
                    "Only apps on your phone's app list, never an address, code or password, "
                    "and every saved note is listed below with a Forget.")
APP_NOTES_CHOICES = (
    {"id": "offer", "label": "Offer to save, one card each time (recommended)",
     "pros": "You read every note before it is kept, so nothing odd slips in.",
     "cons": "One more card after Atlas learns something about an app."},
    {"id": "auto", "label": "Save automatically, with a Forget button",
     "pros": "No cards: Atlas gets better at your apps on its own. Switched on with one "
             "approval card: your phone's fingerprint or PIN, or Windows Hello on the PC.",
     "cons": "These notes come from what Atlas saw on a screen, not from your own words, "
             "so an app or page could plant a misleading one. It is the one exception to "
             "\"learn only from what you say\". Look over the list now and then."},
    {"id": "off", "label": "Don't remember",
     "pros": "Nothing about your apps is kept, and saved notes are not used.",
     "cons": "Atlas works each app out from scratch every time."},
)
#: Shown instead of "auto" while it cannot be asked for (Lockdown).
APP_NOTES_LOCKED = ("Lockdown is on, so Atlas cannot save app notes by itself. Turn Lockdown "
                    "off first to choose that.")
#: What "auto" takes, said beside it on the phone.
APP_NOTES_CARD = ("Saving automatically takes one approval card: approve it on your phone with "
                  "your fingerprint or PIN, or on the PC with Windows Hello. The other two "
                  "choices work at once, from either app.")
APP_NOTES_BAD = 'need {"action": "app_notes", "mode": "offer"|"auto"|"off"} or {"forget": id}'
APP_NOTES_WAITING = ("Waiting for your yes on the approval card: your phone's fingerprint or "
                     "PIN, or Windows Hello on the PC.")
_APP_NOTES_DAMAGED = ("the file that holds this choice is damaged, so Atlas offers each note "
                      "on a card")

_N_LOCK = threading.Lock()
_N_STATE: dict = {"pending": {}, "withdrawn": set(), "last": {}}


def app_notes_choice_path() -> Path:
    return _config_dir() / "app_notes_choice.json"


def app_notes_setting() -> dict:
    """{"mode", "why"}. No file: "offer". Damaged: "offer", and why."""
    try:
        doc = json.loads(app_notes_choice_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"mode": "offer", "why": ""}
    except Exception:
        return {"mode": "offer", "why": _APP_NOTES_DAMAGED}
    mode = doc.get("mode") if isinstance(doc, dict) else None
    if mode not in APP_NOTES_MODES:
        return {"mode": "offer", "why": _APP_NOTES_DAMAGED}
    return {"mode": mode, "why": ""}


def app_notes_mode() -> str:
    """"offer", "auto" or "off" - what the agent asks before saving a note."""
    try:
        return app_notes_setting()["mode"]
    except Exception:
        return "offer"


def set_app_notes_mode(mode: str) -> dict:
    if mode not in APP_NOTES_MODES:
        raise ValueError(mode)
    with _S_LOCK:
        p = app_notes_choice_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps({"mode": mode, "changed": time.time()}), encoding="utf-8")
        os.replace(tmp, p)
    return dict(app_notes_setting(), ok=True)


def app_notes_status(*, here: bool = False) -> dict:
    st = app_notes_setting()
    try:
        import jarvis_phone_apps as PA
        notes = [{"id": r["id"], "app": r["app"], "text": r["text"], "how": r["how"]}
                 for r in PA.read_notes()]
    except Exception:
        notes = []
    with _N_LOCK:
        pending = dict(_N_STATE["pending"])
        last = dict(_N_STATE["last"]) or None
    return {"mode": st["mode"], "why": st["why"], "label": APP_NOTES_LABEL,
            "detail": APP_NOTES_DETAIL, "choices": [dict(c) for c in APP_NOTES_CHOICES],
            "notes": notes,
            "waiting": ({"mode": pending["mode"], "said": APP_NOTES_WAITING}
                        if pending else None),
            "last": last, "can_loosen": _can_ask_looser()}


def _app_notes_finish(pid: str, mode: str, outcome: str, why: str = "") -> None:
    with _N_LOCK:
        if _N_STATE["pending"].get("id") == pid:
            _N_STATE["pending"].clear()
        _N_STATE["withdrawn"].discard(pid)
        _N_STATE["last"].clear()
        _N_STATE["last"].update(outcome=outcome, mode=mode, why=why, at=time.time(),
                                message=BROWSER_LAST_WORDS.get(outcome, "").replace(
                                    "\"Always ask\"", "another choice"))
    _audit("asks_first.app_notes.card", {"mode": mode, "outcome": outcome})


def _app_notes_decide(pid: str, mode: str, gate: Callable, tier_of: Callable,
                      apply: Callable[[str], dict]) -> None:
    choice = next(c for c in APP_NOTES_CHOICES if c["id"] == mode)
    card = "\n".join([f"Change \"{APP_NOTES_LABEL}\" to: {choice['label']}", "",
                      APP_NOTES_DETAIL, "", f"Good: {choice['pros']}",
                      f"Watch out: {choice['cons']}", "",
                      "Choosing \"Offer to save\" or \"Don't remember\" puts the cards back "
                      "at once, from either app."])
    detail = {"text": card, "what": "save app notes without a card",
              "setting": APP_NOTES_ACTION, "to": mode, "leaves_this_pc": False}
    try:
        v = gate(LOOSEN_ACTION, detail, card)
    except Exception as exc:
        return _app_notes_finish(pid, mode, "refused",
                                 f"the approval gate failed ({type(exc).__name__})")
    if getattr(v, "tier", "unknown") != "ask" or tier_of(LOOSEN_ACTION) != "ask":
        return _app_notes_finish(pid, mode, "refused", "not a person saying yes")
    if not _person_said_yes(v):
        outcome = getattr(v, "outcome", None)
        if outcome in ("denied", "timed_out"):
            return _app_notes_finish(pid, mode, outcome)
        return _app_notes_finish(pid, mode, "refused",
                                 str(getattr(v, "reason", "refused"))[:200])
    with _N_LOCK:
        withdrawn = pid in _N_STATE["withdrawn"]
    if withdrawn:
        return _app_notes_finish(pid, mode, "withdrawn")
    try:
        out = apply(mode) or {}
    except Exception as exc:
        return _app_notes_finish(pid, mode, "failed", str(exc)[:200] or type(exc).__name__)
    if out.get("mode") != mode:
        return _app_notes_finish(pid, mode, "failed", str(out.get("why") or ""))
    _audit("asks_first.app_notes", {"mode": mode, "how": "loosened"})
    _app_notes_finish(pid, mode, "chosen")


def request_app_notes(body, *, peer=None, local=None, gate: Optional[Callable] = None,
                      tier_of: Optional[Callable[[str], str]] = None,
                      spawn: Optional[Callable] = None,
                      apply: Optional[Callable[[str], dict]] = None,
                      armed: Optional[Callable[[], bool]] = None,
                      here: Optional[bool] = None) -> tuple:
    """POST /api/asks_first/tier {"action": "app_notes", "mode"} or
    {"action": "app_notes", "forget": "<note id>"}. (code, body)."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    apply = apply or set_app_notes_mode
    armed = armed or _owner_check_armed
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": APP_NOTES_BAD}
    is_here = _here(here, peer, local)
    if "forget" in body:
        note_id = body.get("forget")
        if not isinstance(note_id, str) or not note_id.strip():
            return 400, {"ok": False, "error": APP_NOTES_BAD}
        try:
            import jarvis_phone_apps as PA
            gone = PA.forget_note(note_id.strip())
        except Exception as exc:
            return 500, {"ok": False, "error": f"could not forget it ({type(exc).__name__})"}
        return (200, {"ok": True, "changed": gone, "app_notes": app_notes_status(here=is_here),
                      "message": "Forgotten." if gone else "That note was already gone."})
    mode = body.get("mode")
    if mode is None and isinstance(body.get("ask"), bool):
        mode = "offer" if body["ask"] else "auto"
    if mode not in APP_NOTES_MODES:
        return 400, {"ok": False, "error": APP_NOTES_BAD}
    if mode in ("offer", "off"):
        with _N_LOCK:
            p = _N_STATE["pending"]
            if p:
                _N_STATE["withdrawn"].add(p["id"])
                p.clear()
        was = app_notes_setting()["mode"]
        try:
            apply(mode)
        except Exception as exc:
            return 500, {"ok": False, "error": f"could not save it ({type(exc).__name__})"}
        _audit("asks_first.app_notes", {"mode": mode, "how": "stricter"})
        return 200, {"ok": True, "changed": was != mode,
                     "app_notes": app_notes_status(here=is_here),
                     "message": ("Done - Atlas offers each app note on a card." if mode == "offer"
                                 else "Done - Atlas will not remember how to use your apps.")}
    if lockdown_on():
        return 409, {"ok": False, "error": LOCKDOWN_NO_LOOSEN, "lockdown": True}
    if app_notes_setting()["mode"] == "auto":
        return 200, {"ok": True, "changed": False, "app_notes": app_notes_status(here=is_here),
                     "message": "That is already the choice."}
    if not armed():
        return 503, {"ok": False, "error": NO_OWNER_CHECK}
    t = tier_of(LOOSEN_ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": (
            f"{LOOSEN_ACTION} is tier {t!r} in jarvis-framework.toml; this choice needs a "
            f"person to say yes, so it must be 'ask'")}
    with _N_LOCK:
        if _N_STATE["pending"]:
            return 409, {"ok": False, "error": "A card for this choice is already waiting - "
                                               "answer it first."}
        pid = uuid.uuid4().hex
        _N_STATE["pending"].update(id=pid, mode=mode, since=time.time())
    try:
        spawn(lambda: _app_notes_decide(pid, mode, gate, tier_of, apply))
    except Exception:
        with _N_LOCK:
            _N_STATE["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True, "app_notes": app_notes_status(here=is_here),
                 "message": _loosen_waiting(is_here)}


def _can_ask_looser() -> bool:
    """`can_loosen` on the browser and app-notes blocks: either app may ask
    for the looser choice (2026-12-20), except while Lockdown is on."""
    try:
        return not lockdown_on()
    except Exception:                       # noqa: BLE001 - doubt keeps it shut
        return False


def _loosen_waiting(on_pc: bool) -> str:
    """The waiting line for the browser and app-notes cards, in the words
    request_tier uses for the same card."""
    if on_pc:
        return "Waiting for your approval. Approve the card on this PC - it asks Windows Hello."
    return "Waiting for your approval. " + PHONE_APPROVES + "."


# ---------------------------------------------------------------------------
# Routes (asks-first.patch hands the request here)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Allow, ask or block - one choice per action, on one screen (2026-12-19)
# ---------------------------------------------------------------------------
#
# THE OWNER'S ASK (2026-12-19, "Start all 5", item 5 of the competitor
# research): "one simple screen to set each kind of action to run freely, ask
# first, or never, copied from the big assistants. It sits on top of Atlas's
# existing approval cards."
#
# It is a SCREEN, not a new permission model. Every choice is one line of
# [autonomy.tiers] - the same line this page already writes - and the gate
# still reads that line on every action:
#   * "Run freely" (allow) is the loosening above, unchanged: the short safe
#     list only (LOOSE), classified actions only, never while Lockdown is on,
#     and ONE approval card (loosen_what_asks_first) that needs Windows Hello on
#     the PC or the phone's own fingerprint or PIN. Nothing else can be set to
#     run freely from an app, and the screen shows those rows LOCKED with the
#     reason in plain words (it always asks; it spends money; it sends something
#     off this PC; it drives a device; it is a hard limit; it is not classified;
#     only the settings file can loosen it).
#   * "Ask first" (ask) is stricter, so it is at once and never a card - for
#     ANY action on the page, not only the short safe list, because it can only
#     make Atlas ask more. The one exception is coming back from "Never": that
#     lets Atlas do something it could not do at all, so it is ONE card, the
#     same card action (loosen_what_asks_first) with its own words.
#   * "Never" (block) is the strictest a line can be: the gate refuses a
#     "never" action before any card, classified or not
#     (jarvis_gate.check: "never" is left exactly as it is). So it is at once
#     and never a card, from either app. A few actions can NOT be blocked,
#     because they are how Atlas undoes, stops, narrows or approves things
#     (NEVER_BLOCK) - blocking one would make Atlas harder to rein in, and
#     blocking the loosening card's own action would leave no way back.
#
# ONE SHARED SETTING PER ACTION (the owner's pick of 2026-12-19, relayed with
# the roadmap thread: "one shared setting per action, used by both the
# allow/ask/block screen and the first-use question"). That setting is the
# action's own [autonomy.tiers] line, and nothing else holds a copy of it:
# this screen, the "What asks first" rows, a chat change
# (jarvis_settings_registry.set_asks_first), the setup quiz and the first-use
# question (jarvis_setup.apply, which PR #2200's jarvis_first_use calls) all
# read the tier and write it through handle_tier() here - so an answer given
# anywhere shows on the screen at once, and every loosening meets the same card.
#
# No new route, no new gate action, no new tier, no new card action: the body
# of POST /api/asks_first/tier gains "choice", and GET /api/asks_first gains a
# "rule" on every row plus the screen's words under "rules".

RULES_TITLE = "Allow, ask or block"
RULES_DETAIL = ("For each kind of action, choose whether Atlas runs it freely, asks you first, "
                "or never does it. Asking first and blocking happen at once. Running freely, "
                "or unblocking something, shows one approval card first. A lock means that "
                "choice is not open here, and the line under it says why.")
CHOICES = ("allow", "ask", "block")
CHOICE_LABEL = {"allow": "Run freely", "ask": "Ask first", "block": "Never"}

#: The actions that cannot be blocked: each is how Atlas undoes, stops,
#: narrows or approves something. Every name is a row on the page (the tests
#: hold it), and none of them can ever run freely through this screen either.
NEVER_BLOCK = frozenset({
    LOOSEN_ACTION,               # the card that unblocks - blocking it leaves no way back
    ENABLE_TOOL_ACTION,          # the card behind every "let the AI use this" switch
    "change_approval_policy",    # which cards need a second yes or Windows Hello
    "register_approval_key",     # the phone's own fingerprint approvals
    "undo_action",               # Undo
    "rollback_model",            # the undo for a model switch
    "tool_update_undo",          # the undo for a tool update
    "agent_kill",                # stopping a helper that is running
    "docker_service_stop",       # stopping a service
    "lower_api_limit",           # making a limit tighter
    "revoke_web_search_grant",   # taking a web-search grant back
})

#: The lines this repository ships as "never" (backend/rebuilt/jarvis-framework.toml;
#: the tests hold the two equal). The screen never unblocks one: posting in
#: public and opening a public tunnel are non-negotiables (CLAUDE.md, rule 2),
#: and the two note deletions ship switched off on purpose. Only a hand edit of
#: the settings file on the PC changes them - the rule this page always kept
#: for a "never" line ("the app leaves it alone").
SHIPPED_NEVER = frozenset({"post_to_external_service", "open_public_tunnel",
                           "delete_joplin_note", "delete_logseq_page"})

WHY_SHIPPED_NEVER = ("Atlas comes with this switched off on purpose, so only your settings "
                     "file on the PC can switch it back on; this screen cannot.")
WHY_LOCKED_FIXED = ("Atlas's own code decides this one, so there is no choice to make here. "
                    "The line above says what it does.")
WHY_LOCKED_LIGHTS = ("This has its own switch: \"Lights, plugs and fans without a card\" on the "
                     "What asks first page.")
WHY_NO_ALLOW_MONEY = "It spends money, so Atlas always asks you first."
WHY_NO_ALLOW_OUT = ("It sends something off this PC to an outside service, so Atlas always "
                    "asks you first.")
WHY_NO_ALLOW_DEVICE = ("It drives a computer, phone, browser or home device, so it waits for "
                       "your tap every time.")
WHY_NO_ALLOW_ALWAYS = "Atlas always asks you first for this one, and no app can change that."
WHY_NO_ALLOW_HARD = ("It deletes, sends or changes something that is hard to undo, so Atlas "
                     "always asks you first.")
WHY_NO_ALLOW_FILE = ("Only your settings file on the PC can let this run on its own; this "
                     "screen cannot.")
WHY_NO_ALLOW_NOT_CLASSIFIED = ("Atlas has not written down what this action can do yet, so it "
                               "can never run on its own.")
WHY_NO_BLOCK = ("Atlas uses this to undo, stop or approve things, so it cannot be blocked: "
                "blocking it would make Atlas harder to rein in.")
WHY_CARD_ALLOW = "Needs one approval card first."
WHY_CARD_UNBLOCK = "Unblocking needs one approval card first."
RULES_NOT_ON_PAGE = "That is not an action on this page, so nothing was changed."
RULES_BAD_CHOICE = 'need {"action": "<name>", "choice": "allow" | "ask" | "block"}'
BLOCKED_DONE = ("Done - Atlas will never do this now. Unblocking it takes one approval "
                "card.")
ALREADY_BLOCKED = "It is already blocked."
ASK_DONE = "Done - it asks you first from now on."
ALREADY_ASKS = "It already asks you first."

UNBLOCK_LAST_WORDS = {
    "unblocked": "You approved the card, so it is no longer blocked.",
    "denied": "The card was turned down, so it stays blocked.",
    "timed_out": "Nobody answered the card in time, so it stays blocked.",
    "refused": "Your PC's settings do not let this be approved, so it stays blocked.",
    "withdrawn": "You changed it again while the card waited, so approving it changed "
                 "nothing.",
    "failed": "It was approved, but the settings file could not be changed, so it stays "
              "blocked.",
}

#: Device control and money, said apart from the generic "always asks".
_DEVICE_ACTIONS = frozenset({"control_computer", "control_phone", "control_browser",
                             "home_control", "browser_form_submit", "run_shell_on_host"})
_MONEY_ACTIONS = frozenset({"spend_money"})
#: Ways off this PC that Lockdown's list does not name (it covers the web and
#: the outside accounts): sending, posting, and the cloud helpers.
_OUT_ACTIONS = frozenset({"send_email", "post_to_external_service", "open_public_tunnel",
                          "cloud_review", "quiz_cloud_grade", "cloud_escalation",
                          "support_chat", "support_offer"})


#: Why a choice is locked, said once for the screen: a row names the reason by
#: its key, so the page's answer stays small (it is the same on every row).
WHY = {
    "fixed": WHY_LOCKED_FIXED,
    "lights": WHY_LOCKED_LIGHTS,
    "money": WHY_NO_ALLOW_MONEY,
    "out": WHY_NO_ALLOW_OUT,
    "device": WHY_NO_ALLOW_DEVICE,
    "always": WHY_NO_ALLOW_ALWAYS,
    "hard": WHY_NO_ALLOW_HARD,
    "file": WHY_NO_ALLOW_FILE,
    "not_classified": WHY_NO_ALLOW_NOT_CLASSIFIED,
    "no_block": WHY_NO_BLOCK,
    "shipped_never": WHY_SHIPPED_NEVER,
    "lockdown": LOCKDOWN_NO_LOOSEN,
}
#: The line under a choice that is open but shows a card first.
CARD_WORDS = {"allow": WHY_CARD_ALLOW, "ask": WHY_CARD_UNBLOCK}


def rules_words() -> dict:
    """The screen's own words, so both apps say what the PC says."""
    return {"title": RULES_TITLE, "detail": RULES_DETAIL, "choices": list(CHOICES),
            "labels": dict(CHOICE_LABEL), "why": dict(WHY), "card": dict(CARD_WORDS)}


def _rule_actions() -> set:
    """Every action this screen may change: the page's rows that have a tier
    line (not the fixed rows), plus any line in the owner's file that no group
    names - the same rows `view()` shows."""
    out = {a for _, ids in GROUPS for a in ids if a not in FIXED and not a.startswith("fixed:")}
    out.update(a for a in _file_tiers() if a not in OLDER_NAMES)
    # These two have their own boxes, with their own three choices.
    return out - {BROWSER_ACTION, APP_NOTES_ACTION}


def _choice_of(tier: str) -> str:
    return {"auto": "allow", "notify": "allow", "never": "block"}.get(tier, "ask")


def why_no_allow(action: str, *, classified: Optional[Callable[[str], bool]] = None) -> str:
    """The key in WHY for why `action` can never be set to run freely here, or ""
    when it can (Lockdown aside, which passes and is said separately)."""
    classified = classified or _classified
    if action in _MONEY_ACTIONS:
        return "money"
    if action in _DEVICE_ACTIONS:
        return "device"
    if action in MUST_ASK or action in HARD_LIMITS:
        if is_way_out(action) or action in _OUT_ACTIONS:
            return "out"
        return "always" if action in MUST_ASK else "hard"
    if action not in LOOSE:
        return "out" if (is_way_out(action) or action in _OUT_ACTIONS) else "file"
    if not classified(action):
        return "not_classified"
    return ""


def rule_for(row: dict, *, classified: Optional[Callable[[str], bool]] = None) -> dict:
    """The allow / ask / block choice for one page row:
    {"now": "allow"|"ask"|"block", "off": {choice: WHY key}, "card": [choices]},
    or {"now": None, "fixed": WHY key} for a row Atlas's own code decides.
    `off` lists only the locked choices; `card` the open ones that show one
    approval card first. Pure apart from the tier and Lockdown, like the row."""
    if row.get("fixed") or not row.get("action"):
        return {"now": None, "fixed": "lights" if row.get("lights") else "fixed"}
    action = row["action"]
    tier = _file_tier(action) if row.get("lockdown") else str(row.get("tier") or "ask")
    now = _choice_of(tier)
    off, card = {}, []
    no_allow = why_no_allow(action, classified=classified)
    if not no_allow and now != "allow" and lockdown_on():
        no_allow = "lockdown"
    if no_allow:
        # Said even when the file already runs it freely (a line set looser by
        # hand): the screen would never set it, so it is never offered.
        off["allow"] = no_allow
    elif now != "allow":
        card.append("allow")
    if now == "block":
        # Unblocking lets Atlas do something it could not do at all, so it is a
        # loosening: one card, and not while Lockdown is on - and never for a
        # line this repository ships as "never".
        if action in SHIPPED_NEVER:
            off["allow"] = off["ask"] = "shipped_never"
            card = []
        elif lockdown_on():
            off["ask"] = "lockdown"
        else:
            card.append("ask")
    if action in NEVER_BLOCK:
        off["block"] = "no_block"
    return {"now": now, "off": off, "card": card}


def _with_rule(row: dict) -> dict:
    try:
        row["rule"] = rule_for(row)
    except Exception:                         # noqa: BLE001 - the page must still draw
        row["rule"] = {"now": None, "fixed": "fixed"}
    return row


def unblock_card(action: str, to: str) -> str:
    """The card for "Never" -> "Ask first" or "Run freely". Like loosen_card()
    it MUST NOT NAME A FILE THE GATE PROTECTS: it is the gate's prompt."""
    phrase = _title(action)
    phrase = phrase[:1].lower() + phrase[1:]
    how = (", asking you first each time" if to == "ask"
           else " without asking you first" + (" and tell you afterwards" if to == "notify"
                                                else ""))
    return "\n".join([
        f"Let Atlas {phrase} again?",
        "",
        f"You blocked this. From now on Atlas may {phrase} again{how}. This changes one "
        f"line of your settings file on this PC: {action} = \"{to}\". Nothing else in it "
        f"changes.",
        "",
        "Approving it needs Windows Hello on this PC, or your phone's fingerprint. You can "
        "block it again at any time from either app, and that is instant.",
        "",
        "If you did not just do this, say no.",
        "",
        "If you say no: nothing changes - it stays blocked.",
    ])


def _decide_unblock(pid: str, action: str, to: str, gate: Callable, tier_of: Callable,
                    write: Callable) -> None:
    card = unblock_card(action, to)
    detail = {"text": card, "what": f"let Atlas {_title(action).lower()} again",
              "setting": action, "to": to, "leaves_this_pc": False}
    done = lambda outcome, why="": _finish(pid, action, outcome, why,  # noqa: E731
                                           words=UNBLOCK_LAST_WORDS)
    try:
        v = gate(LOOSEN_ACTION, detail, card)
    except Exception as exc:
        return done("refused", f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    outcome = getattr(v, "outcome", None)
    if vtier != "ask" or tier_of(LOOSEN_ACTION) != "ask":
        return done("refused", f"the gate answered at tier {vtier!r}, which is not a "
                               f"person saying yes")
    if not _person_said_yes(v):
        if outcome in ("denied", "timed_out"):
            return done(outcome)
        return done("refused", str(getattr(v, "reason", "refused"))[:200])
    with _L_SWITCH:
        with _L_LOCK:
            withdrawn = pid in _L_STATE["withdrawn"]
        if withdrawn:
            return done("withdrawn")
        try:
            write(action, to)
        except TierFileError as exc:
            return done("failed", str(exc))
        except Exception as exc:
            return done("failed", type(exc).__name__)
    _audit("asks_first.tier", {"action": action, "to": to, "how": "unblocked"})
    done("unblocked")


def _withdraw_card_for(action: str) -> None:
    """A waiting card for the same action is overtaken by a stricter press.
    Caller holds _L_SWITCH."""
    with _L_LOCK:
        p = _L_STATE["pending"]
        if p and p.get("action") == action:
            _L_STATE["withdrawn"].add(p["id"])
            p.clear()


def request_choice(body, *, peer=None, local=None, gate: Optional[Callable] = None,
                   tier_of: Optional[Callable[[str], str]] = None,
                   spawn: Optional[Callable] = None, write: Optional[Callable] = None,
                   armed: Optional[Callable[[], bool]] = None,
                   classified: Optional[Callable[[str], bool]] = None,
                   here: Optional[bool] = None) -> tuple:
    """POST /api/asks_first/tier {"action", "choice": "allow"|"ask"|"block"}.
    (code, body). The dependencies are injected exactly as for request_tier()."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    write = write or (lambda a, t: set_tier(a, t))
    armed = armed or _owner_check_armed
    classified = classified or _classified
    deps = dict(peer=peer, local=local, gate=gate, tier_of=tier_of, spawn=spawn, write=write,
                armed=armed, classified=classified, here=here)
    if not isinstance(body, dict) or not isinstance(body.get("action"), str) \
            or body.get("choice") not in CHOICES:
        return 400, {"ok": False, "error": RULES_BAD_CHOICE}
    action, choice = body["action"], body["choice"]
    if action not in _rule_actions():
        return 403, {"ok": False, "error": RULES_NOT_ON_PAGE}
    now_tier = tier_of(action)
    if lockdown_on() and now_tier == "ask" and _file_tier(action) != "ask":
        now_tier = _file_tier(action)      # Lockdown makes it ask for now, not for good
    on_pc = _here(here, peer, local)

    if choice == "block":
        if action in NEVER_BLOCK:
            return 403, {"ok": False, "error": WHY_NO_BLOCK}
        with _L_SWITCH:
            _withdraw_card_for(action)
            if now_tier == "never":
                return 200, {"ok": True, "changed": False, "view": view(here=on_pc),
                             "message": ALREADY_BLOCKED}
            try:
                write(action, "never")
            except TierFileError as exc:
                return 409, {"ok": False, "error": str(exc) + "."}
            except Exception as exc:
                return 500, {"ok": False, "error": f"could not change it ({type(exc).__name__})"}
        _audit("asks_first.tier", {"action": action, "to": "never", "how": "blocked"})
        return 200, {"ok": True, "changed": True, "view": view(here=on_pc),
                     "message": BLOCKED_DONE}

    if now_tier == "never":
        # Unblocking: to "ask", or straight to running freely - one card either way,
        # and never while Lockdown is on (it lets Atlas do more).
        if action in SHIPPED_NEVER:
            return 403, {"ok": False, "error": WHY_SHIPPED_NEVER, "why": "shipped_never"}
        if lockdown_on():
            return 409, {"ok": False, "error": LOCKDOWN_NO_LOOSEN, "lockdown": True}
        if choice == "allow":
            no = why_no_allow(action, classified=classified)
            if no:
                return 403, {"ok": False, "error": WHY[no], "why": no}
            to = LOOSE[action]
        else:
            to = "ask"
        return _request_unblock(action, to, on_pc=on_pc, **deps)

    if choice == "allow":
        no = why_no_allow(action, classified=classified)
        if no:
            return 403, {"ok": False, "error": WHY[no], "why": no}
        return request_tier({"action": action, "ask": False}, **deps)

    # choice == "ask": stricter, at once, for any action on the page.
    if action in LOOSE:
        return request_tier({"action": action, "ask": True}, **deps)
    with _L_SWITCH:
        _withdraw_card_for(action)
        if now_tier == "ask":
            return 200, {"ok": True, "changed": False, "view": view(here=on_pc),
                         "message": ALREADY_ASKS}
        try:
            write(action, "ask")
        except TierFileError as exc:
            return 409, {"ok": False, "error": str(exc) + "."}
        except Exception as exc:
            return 500, {"ok": False, "error": f"could not change it ({type(exc).__name__})"}
    _audit("asks_first.tier", {"action": action, "to": "ask", "how": "stricter"})
    return 200, {"ok": True, "changed": True, "view": view(here=on_pc), "message": ASK_DONE}


def _request_unblock(action: str, to: str, *, on_pc: bool, gate, tier_of, spawn, write,
                     armed, **_ignored) -> tuple:
    if not armed():
        return 503, {"ok": False, "error": NO_OWNER_CHECK}
    t = tier_of(LOOSEN_ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": (
            f"{LOOSEN_ACTION} is tier {t!r} in your settings file; unblocking needs a "
            f"person to say yes, so it must be 'ask'")}
    with _L_LOCK:
        if _L_STATE["pending"]:
            return 409, {"ok": False, "error": "An approval card from this page is already "
                                               "waiting - answer it first."}
        pid = uuid.uuid4().hex
        _L_STATE["pending"].update(id=pid, action=action, to=to, since=time.time())
        _L_STATE["latest"]["id"] = pid
    try:
        spawn(lambda: _decide_unblock(pid, action, to, gate, tier_of, write))
    except Exception:
        with _L_LOCK:
            _L_STATE["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    where = (PHONE_APPROVES + "," if not on_pc
             else "Approve the card on this PC - it asks Windows Hello -")
    return 202, {"ok": True, "waiting": True, "view": view(here=on_pc),
                 "message": f"Waiting for your approval. {where} and it is unblocked."}


def handle_get(peer=None, local=None) -> tuple:
    """GET /api/asks_first."""
    return 200, view(here=_from_this_pc(peer, local))


def handle_tier(body, peer=None, local=None) -> tuple:
    """POST /api/asks_first/tier."""
    return request_tier(body, peer=peer, local=local)


def handle_lights(body) -> tuple:
    """POST /api/asks_first/lights."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": 'need {"enabled": true|false}'}
    return request_lights(body.get("enabled"))


def handle_tools(body, peer=None, local=None) -> tuple:
    """POST /api/asks_first/tools."""
    return request_tool_enable(body, peer=peer, local=local)


# ---------------------------------------------------------------------------
# The two harmless phone steps: one card after an update (2026-12-30)
# ---------------------------------------------------------------------------
# The owner chose "stop asking for harmless phone actions" on 2026-12-12, and a
# new settings file says so. An older one never got the two lines, so it still
# asks. This raises ONE loosening card for the lines that are MISSING, once the
# PC starts. A line the owner has written, "ask" included, is left alone. It is
# a loosening card like any other: tier "ask", Windows Hello, only a person's
# yes writes anything.

PHONE_STEPS = ("phone_everyday", "phone_screen_read")
#: How many unanswered cards before it stops offering. A card lasts minutes
#: and one is raised per start at most, so this is days of being away.
PHONE_CARD_TRIES = 10
#: How long the start waits for the PC's Windows Hello check to be installed.
PHONE_CARD_WAIT_S = 600

_P_LOCK = threading.Lock()
_P_WAITING: set = set()          # non-empty while the card is up
_P_TIGHTENED: set = set()        # lines the owner made ask while it was up


def _phone_card_path() -> Path:
    return _config_dir() / "phone-steps-card.json"


def _phone_card_state() -> dict:
    try:
        doc = json.loads(_phone_card_path().read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except Exception:                                         # noqa: BLE001
        return {}


def _phone_card_save(doc: dict) -> None:
    p = _phone_card_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(doc), encoding="utf-8")
    os.replace(tmp, p)


def _missing_phone_lines(path: Optional[Path] = None) -> list:
    """The phone lines the settings file does not have at all. Cannot read it,
    or it has no table to add them to: none, so nothing is offered."""
    p = path or _toml_path()
    try:
        have = _tiers_of(_parse(Path(p).read_text(encoding="utf-8-sig")))
    except Exception:                                         # noqa: BLE001
        return []
    if not have:
        return []
    return [a for a in PHONE_STEPS if a not in have]


def phone_card(actions) -> str:
    lines = "\n".join(f'{a} = "auto": {NOTE_ROW[a]}' for a in actions)
    return "\n".join([
        "Stop asking for harmless phone steps?",
        "",
        "You chose this on 12 December, but this PC's settings file never got the "
        "lines, so Atlas still asks each time. Approving adds only these:",
        "",
        lines,
        "",
        "Lockdown still makes them ask. Approving it needs Windows Hello on this PC, or "
        "your phone's fingerprint. You can make them ask again at any time on \"What "
        "asks first\", and that is instant.",
        "",
        "If you say no: nothing changes, and Atlas does not ask about this again.",
    ])


def offer_phone_card(*, gate: Optional[Callable] = None,
                     tier_of: Optional[Callable[[str], str]] = None,
                     write: Optional[Callable] = None,
                     armed: Optional[Callable[[], bool]] = None,
                     classified: Optional[Callable[[str], bool]] = None,
                     path: Optional[Path] = None) -> str:
    """One card for the missing phone lines. -> "done", "set", "later",
    "approved", "denied" or "unanswered". Never raises."""
    try:
        gate = gate or _gate
        tier_of = tier_of or _tier
        armed = armed or _owner_check_armed
        classified = classified or _classified
        write = write or (lambda a, t: set_tier(a, t, path=path))
        state = _phone_card_state()
        if state.get("done") or int(state.get("tries") or 0) >= PHONE_CARD_TRIES:
            return "done"
        missing = _missing_phone_lines(path)
        if not missing:
            return "set"
        if lockdown_on() or not armed() or tier_of(LOOSEN_ACTION) != "ask" \
                or not all(classified(a) for a in missing):
            return "later"
        with _P_LOCK:
            if _P_WAITING:
                return "later"
            _P_WAITING.add("card")
            _P_TIGHTENED.clear()
        card = phone_card(missing)
        try:
            v = gate(LOOSEN_ACTION,
                     {"text": card, "what": "stop asking for harmless phone steps",
                      "setting": ", ".join(missing), "to": "auto",
                      "leaves_this_pc": False}, card)
        finally:
            with _P_LOCK:
                _P_WAITING.clear()
        if getattr(v, "tier", "unknown") != "ask" or not _person_said_yes(v):
            if getattr(v, "outcome", None) == "denied":
                _phone_card_save({"done": "denied"})
                return "denied"
            _phone_card_save({"tries": int(state.get("tries") or 0) + 1})
            return "unanswered"
        with _L_SWITCH:
            # Looked at again after the card: a line written meanwhile (made to
            # ask again, or set by hand) stays as it is, and Lockdown wins.
            if lockdown_on():
                return "later"
            for a in _missing_phone_lines(path):
                if a in missing and a not in _P_TIGHTENED:
                    write(a, "auto")
                    _audit("asks_first.tier", {"action": a, "to": "auto",
                                               "how": "loosened"})
        _phone_card_save({"done": "approved"})
        return "approved"
    except Exception as exc:                                  # noqa: BLE001
        _audit("asks_first.phone_card", {"outcome": "failed",
                                         "why": type(exc).__name__})
        return "later"


def _reset_for_tests() -> None:
    with _P_LOCK:
        _P_WAITING.clear()
        _P_TIGHTENED.clear()
    for st, lock in ((_L_STATE, _L_LOCK), (_LS_STATE, _LS_LOCK), (_T_STATE, _T_LOCK),
                     (_K_STATE, _K_LOCK), (_B_STATE, _B_LOCK), (_N_STATE, _N_LOCK)):
        with lock:
            for v in st.values():
                v.clear()
    with _K_CACHE_LOCK:
        _K_CACHE.clear()


def _phone_card_when_ready() -> None:
    """The PC installs its Windows Hello check after the scheduler starts, so
    wait for it on a thread of its own: an after-start job must not linger,
    because shutting down waits for those."""
    def run() -> None:
        end = time.monotonic() + PHONE_CARD_WAIT_S
        while not _owner_check_armed():
            if time.monotonic() >= end:
                return
            time.sleep(2)
        offer_phone_card()

    threading.Thread(target=run, daemon=True, name="atlas-phone-card").start()


try:
    import jarvis_schedule as _S
    _S.after_start(_phone_card_when_ready)
except Exception:                                             # noqa: BLE001
    pass
