"""jarvis_reach.py - "What can Atlas reach right now?", written by CODE from
the PC's real settings, never by the AI model.

NEW MODULE, shipped whole. reach.patch adds `GET /api/reach` (both apps
show its list: the desktop in Settings, "What Atlas can reach"; the phone
on Mind), and jarvis_quick.py answers "what can you reach?" / "what can
Atlas access?" from sentence() below, without the model.

WHY (the Muse audit, docs/COMPETITORS-MUSE-2026-09-25.md, idea 1)
Meta's Muse described its own access wrongly, and its settings screen
disagreed with the user's choice. A model can say anything about itself;
this list cannot, because nothing in it is written by a model. Every line
is built here from the same settings the rest of Atlas reads:
  * which tools the model is offered: `[tools].enabled` in
    jarvis-framework.toml, through jarvis_agent.offered_tools() - the list
    the chat's tool loop uses (read the way jarvis_briefing.py reads it);
  * whether each tool asks first: its gate action (jarvis_gate's own table
    when it is there, else the same names backend/README.md lists) and that
    action's tier in [autonomy.tiers]; the tools jarvis_agent.py only
    ever runs on a person's yes (NEEDS_A_PERSON) say "every time" whatever
    the tier;
  * which accounts are set up: the same values each module reads
    (JARVIS_IMAP_HOST, JARVIS_CALDAV_URL, JARVIS_HOME_URL, ...) - for the
    IMAP username and password, the private calendar link, and the Home
    Assistant token, `_env` asks the module that owns each one
    (`jarvis_email.imap_user()`, ...), so a value saved in Windows
    Credential Manager instead of typed as an environment variable
    (ease-of-use audit row 15) shows here too; and for the ADDRESSES - the
    mail server, the sending server, Home Assistant and the calendar's CalDAV
    address - it reads the environment variable first and otherwise the value
    typed into Settings -> Accounts on this PC (accounts.json,
    jarvis_accounts.py; accounts.patch, 2026-10-06), so a row stops saying
    "not set up" the moment the owner fills that box in;
  * web search: jarvis_search.settings() and whether a key is SAVED;
  * the cloud lanes: `jarvis_chatbot_api.lane_status()` - each lane's real
    service and model, and whether the key and the month's limit allow it.
    (Until 2026-10-06 this read lane names out of `litellm-proxy.yaml`, the
    config of a proxy that was never installed; the lane is a service and a
    model in that module now - docs/ACCOUNT-KEYS-DESIGN.md section 5, part C);
  * the second card and the big model: their switch files (read only -
    nothing is started, woken or probed).

WHAT IT NEVER SHOWS
No password, key, token, private calendar link, ntfy topic or full address.
"Where it goes" is a HOST name only ("imap.example.com", "calendar.google.com",
"this PC"). Whether a key is saved is yes or no. test_reach.py builds fake
secrets and checks none of them reaches the list, the sentence or the route.

IT READS, AND ONLY READS
No socket, no file written, no switch changed, nothing woken. Never raises:
a part that cannot be read says so on its own line.

ADDING A WAY OUT
One entry in KINDS below: an id and a function that returns one row. (The
email-sending row is `_email_send`.)

    python3 test_reach.py
"""
from __future__ import annotations

import os
import re
import sys
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

PATH = "/api/reach"

#: The words both apps show above the list.
TITLE = "What Atlas can reach"
DETAIL = ("Every way Atlas can reach something outside itself, and whether each one is "
          "on right now. The PC writes this list from its own settings - the AI model does "
          "not write it, so it cannot be talked into saying something else. Passwords, keys "
          "and private links are never shown.")
MISSING = ("Your PC's Atlas cannot list what it can reach yet - run apply-patches.ps1 on "
           "the PC.")
WHERE_LABEL = "Goes to"
ASKS_LABEL = "Asks you first"
TOOLS_TITLE = "Tools the AI model is offered"
TOOLS_NONE = "None: the AI model is offered no tools, so it can only write answers."
EVERYTHING_ELSE = ("These are the ways out Atlas knows of. Programs it starts, and web pages "
                   "you open, make their own connections.")

#: How each state is shown.
STATE_WORDS = {
    "on": "On",
    "off": "Off",
    "not_set_up": "Not set up",
    "blocked": "Blocked by your settings",
}

ASK_EVERY = "Yes, every time"
ASK_NO = "No"
ASK_TOLD = "No - you are told afterwards"
ASK_NEVER = "Never allowed (your settings say never)"
ASK_NA = "-"

#: The tools, in plain words (jarvis_agent.TOOLS' names).
TOOL_NAMES = {
    "calculator": "Calculator",
    "memory_search": "Searching what it has learned about you",
    "file_read": "Reading files on this PC",
    "run_data_script": "Running a small Python script for data or maths (read-only, no network)",
    "shell_exec": "Running commands on this PC",
    "control_computer": "Computer control",
    "control_phone": "Phone control",
    "browser_control": "Browser control",
    "github_search": "GitHub research",
    # Your own GitHub, on demand (jarvis_github.py, the owner's decision of
    # 2026-11-03: "Read + actions"). Every one asks you first, and none of them
    # can merge, push, commit, delete or close anything.
    "github_list": "Listing your GitHub repositories, pull requests, issues or runs "
                   "(one card each)",
    "github_read_file": "Reading one file in a GitHub repository, or scanning one "
                        "in a bounded way that says what it skipped (one card each)",
    "github_ci_status": "Checking how CI went on GitHub (one card each)",
    "github_comment": "Posting a comment on GitHub (one card each)",
    "github_open_issue": "Opening a GitHub issue (one card each)",
    "github_rerun_workflow": "Running a GitHub workflow again (one card each)",
    # The one CREATE (2026-11-09): one new, empty repository on the owner's own
    # account, one card each, never an organization's and never bulk.
    "github_create_repo": "Creating one new empty repository on your GitHub (one card each)",
    # The read-only PR cockpit and the two carded writes of 2026-11-10 (the
    # owner's "Everything at once"). A merge and a push each have their own card.
    "github_pr_scan": "Looking at your open pull requests and whether they can be merged "
                      "(one card each)",
    "github_merge_pr": "Merging one pull request with a merge commit, pinned to its head "
                       "commit (one card each)",
    "github_fix_and_push": "Writing one file of a fix inside a pull request's own "
                           "scratch copy here, then pushing it to that pull "
                           "request's branch (one card for each change)",
    # The 2026-11-10 22:30 ruling's Step 2 surface: one full pull-request read
    # and five more carded writes.
    "github_pr_detail": "Reading one pull request in full: its body, files, "
                        "commits, comments and reviews (one card each)",
    "github_open_pr": "Opening one pull request for a new branch Atlas copies "
                      "and prepares here (one card each)",
    "github_workflow": "Cancelling one running workflow run, or re-running only "
                       "its failed jobs (one card each)",
    "github_issue_labels": "Adding or removing labels on one issue or pull "
                           "request (one card each)",
    "github_edit_pr": "Editing one pull request's title and/or body (one card each)",
    "github_pr_review": "Posting one pull request review, a comment or a request "
                        "for changes - never an approval (one card each)",
    "github_issue_state": "Closing one issue, or reopening one closed issue "
                          "(one card each)",
    "web_search": "Web search",
    "read_web_page": "Reading one web page out loud (one card each)",
    "read_web_pages": "Reading up to three web pages (one card for the set)",
    "web_archive": "Looking up old pages in the web archive (one card each)",
    "protect_from_jarvis": "Protecting a folder, file or program from Atlas (one card each)",
    "send_email": "Send an email (one card each)",
    "draft_email": "Save an email draft (one card each)",
    "tidy_inbox": "Tidy your inbox (one card lists every email)",
    "calendar_read": "Reading your calendar",
    "email_check": "Reading your email",
    "notes_search": "Searching your notes",
    "my_files": "Finding and reading files in the folders you listed",
    "project_read": "Reading one file of code, config or notes in a folder you listed",
    "my_spending": "Adding up spending from your bank files (shown on screen only)",
    "retirement_whatif": "A retirement what-if from numbers you type (shown on screen only)",
    "point_on_screen": "Marking things on your PC's screen with short notes (off until "
                       "you turn it on; it never clicks).",
    "picture_look": "Looking closer at a picture you attached: zooming into one part, "
                    "finding where something is, or comparing two (read-only)",
    "home_read": "Reading Home Assistant",
    "home_control": "Changing things in Home Assistant",
    "append_logseq_journal": "Adding to your Logseq journal",
    "append_obsidian_daily": "Adding to your Obsidian daily note",
    "create_joplin_note": "Making a Joplin note",
    "vault_read": "Reading your Obsidian vault",
    "quiz_me": "Quizzing you on your notes, a video or some text",
    "vault_write": "Changing one note in your vault",
    "vault_delete": "Moving notes out of your vault",
    "set_timer": "Timers",
    "set_reminder": "Reminders",
    "todo_add": "Adding to the to-do list",
    "todo_done": "Ticking off the to-do list",
    "coming_up": "Coming up (timers, alarms, reminders)",
    "cancel_scheduled": "Cancelling a timer, an alarm, a reminder or a to-do item",
    "snooze_scheduled": "Snoozing something that went off",
    "edit_scheduled": "Changing a timer, an alarm, a reminder or a to-do item",
    "propose_plan": "Running a short plan of its own tools (one card, several steps)",
    # "What asks" for this one is decided per setting, by the setting's own
    # rule - the row says so in words rather than claiming the tool's own
    # action name (SETTINGS_GATE_ACTION) is the whole truth.
    "cloud_escalation": "Cloud escalation (its card is the Presets menu's Cloud row switch)",
    # Full GitHub mode (2026-11-25): the mode switch, whose ONE card is the
    # Settings, "What asks first" row's own switch - the same shape as the Cloud
    # row above. Listed because test_reach.py requires every tool to have plain
    # words for the "What can Atlas reach" page.
    "github_plan": "One card for all the GitHub writes a job needs",
    "github_mode": "Full GitHub mode (its card is the Settings, What asks first row's "
                   "own switch; it can only be turned on from the PC)",
    "change_setting": "Changing one of Atlas's own settings when you ask (only a "
                      "loosening, or a switch that reads more, asks first)",
    # FEATURE_GUIDE_TOOL (2026-10-20): read-only, always no card - it lists and
    # explains the entries on the Features page and reads whether a switch is
    # on. Listed here because test_reach.py requires every tool to have plain
    # words for the "What can Atlas reach" page.
    "feature_guide": "Explaining and checking one of Atlas's own features (read-only)",
    "show_visual": "Drawing a card in the answer: flashcards, a chart, a flowchart, a quiz, a guide, a checklist or a plan",
    # Send one file to the phone (2026-10-31, the owner's ask; Gemini Q7): the
    # reach page lists every tool the model can offer, so this one has plain
    # words too. It SENDS (outbound) - one file, one card, up to 2 GB, fetched
    # in pieces that keep the link alive; one completed transfer uses it up.
    "send_file_to_phone": "Sending one file from your PC to your phone (one card each)",
    "calendar_write": "Adding, changing and removing calendar events, Atlas or Google (one card each)",
    # Text one contact (2026-11-04, hands-free mode). It SENDS a real message
    # in the owner's name from the owner's own number - one card each, and a
    # sent text cannot be unsent.
    "send_text_message": "Sending one text message from your phone (one card each)",
    "send_message": "Sending one message in Slack or a phone app (one card each)",
    # The goals and their progress (2026-11-02). No card on any of them: a goal
    # and a progress line are the owner's own words in the owner's own store,
    # the same shape as the to-do list above. Nothing here deletes anything.
    "goals_list": "Reading your goals and what you have recorded on them",
    "story_look": "Looking at your Story desk",
    "story_add": "Adding a person, idea or note to your Story desk (one card each)",
    "goal_add": "Adding a goal, in your words",
    "goal_progress": "Recording one progress line on one of your goals",
    "goal_done": "Marking one of your goals done (kept, with its progress)",
    # The plan store's typed tools (2026-11-20, PM2). They write the owner's
    # own plan rows in projects.db; the five owner-direct writes are cardless
    # in a clean turn and the two proposal tools and the hub note each raise
    # ONE card. test_reach.py requires every tool to have plain words here.
    "project_create": "Creating a project, in your words",
    "project_seed_plan": "Importing the goal steps and work-list items you already have into a project's plan (one card)",
    "project_decompose_plan": "Saving a whole plan - milestones, work items and their links - on one card",
    "work_item_add": "Adding one work item to a project",
    "work_item_update_status": "Moving one work item between backlog, ready, in progress, done and cancelled (one Undo receipt)",
    "work_item_link_dependency": "Linking two work items: one blocks the other, or contains it, or is related",
    "project_checkpoint_reflect": "Writing a checkpoint or a lesson into a project's own log",
    "project_export_obsidian_hub": "Writing a one-way copy of a project into your Obsidian vault (one card)",    # REA (2026-10-20; the full toolbox since 2026-11-04): the reverse-engineering
    # tool ships OFF and asks a person for every call; the page still needs plain
    # words for it, like every tool (test_reach.py). It is no longer read-only -
    # it can patch a local copy, write an export, install its own helper and start
    # a debugger - so the line says so.
    "rea_investigate": "Reverse-engineering, debugging, patching and instrumenting a program "
                       "or app on this PC with REA (one card every time; off unless you switch "
                       "it on)",
    # CONNECT_TOOL (2026-10-28): raising the connect card changes nothing until
    # the owner types the details and presses Save on that card, so its own ask
    # words are the card rather than a second approval card. Listed here because
    # test_reach.py requires every tool to have plain words for the page.
    "connect_account": "Connecting a calendar or GitHub (one card on this PC; you "
                       "type the details, never the model)",
    # PHONE_APPS (2026-11-02): the [phone_apps] allow-list's own management - the
    # list of apps `control_phone` is allowed to open. `list` reads the settings
    # file and changes nothing; `add` and `remove` write ONE line of it after an
    # approval card, one app per call. Listed here because test_reach.py
    # requires every tool to have plain words for the page.
    "phone_apps": "Managing the apps Atlas may open on your phone (one card per "
                  "app; the list itself stays in your settings file)",
    # The conversation-scoped web-search approval (jarvis_agent.py, the owner's
    # ask of 2026-11-01). The page lists every tool the model can offer, so both
    # halves get plain words - and the page's own sentence has to say what the
    # grant does NOT reach, because that is the whole safety story: it covers
    # web searches in one chat, and every other act keeps its own card.
    "approve_web_search_for_conversation": "Letting web searches in THIS chat run "
                                           "without a card each time (one card, once; search only - "
                                           "everything else still asks; until you say stop or 8 hours pass)",
    "stop_web_search_approval": "Putting the card back in front of every web search "
                                "in this chat (instant, no card)",
    # The two drop-in plugin tools (2026-11-02, the owner's decision: "Atlas may
    # list plugins and turn them on/off by chat, one card per change"). Listed
    # here because test_reach.py requires every tool to have plain words for the
    # "What can Atlas reach" page; the card is the existing modify_own_code row,
    # so the page's own asking words come from that action.
    "plugin_list": "Listing Atlas's drop-in plugins and why one is off (read-only)",
    "plugin_switch": "Switching ONE of Atlas's own drop-in plugins on (one card) "
                     "or off (instant); it takes effect the next time Atlas starts",
    # Packs (2026-11-05; jarvis_packs.py, JARVIS-API section 197). test_reach.py
    # requires plain words for every tool in jarvis_agent.TOOLS. Two of the four
    # only read; installing is ONE modify_own_code card showing the whole scan,
    # and removing is ONE card naming exactly the files it deletes.
    "pack_list": "Listing the skill packs on this PC, where each came from and "
                 "whether it is installed, off or removed (read-only)",
    "pack_inspect": "Scanning one skill pack before installing it: what it is, "
                    "what it changes, whether it is safe and whether it works here "
                    "(read-only, nothing written)",
    "pack_install": "Installing ONE skill pack from a folder or .zip on this PC "
                    "(one card showing the whole scan; nothing lands until you say yes)",
    "pack_remove": "Removing ONE skill pack: one card naming exactly the files it "
                   "would delete, and the files it did not write are kept",
    # The one tool shown in place of the six above (the tool cleanup of
    # 2026-12-12). It runs nothing itself: each job is the matching pack or
    # plugin tool, with that tool's own card.
    "skills_and_plugins": "Skill packs and plugins as one tool: each job is "
                          "done by one of the pack or plugin tools, with that "
                          "tool's own card",
    # The product check (2026-11-04, the owner's choice "wire the existing
    # product check"): ONE Amazon product page read in the owner's own
    # signed-in browser, behind one PC-only card. Listed here because
    # test_reach.py requires every tool to have plain words for the page.
    # The eight combined tools of the second tool cleanup (2026-12-12). Each
    # runs nothing itself: every job is one of the older tools, with that
    # tool's own card and limits.
    "github_pr_read": "Reading GitHub pull requests as one tool: which are "
                      "ready to merge, one pull request, or its checks (read-only)",
    "github_issue_edit": "Changing a GitHub issue's labels, or closing or "
                         "reopening it, as one tool (one card before each change)",
    "goal_change": "Adding a goal, logging progress on one, or marking one "
                   "done, as one tool",
    "notes_app_add": "Adding a line to your Obsidian or Logseq daily note, or "
                     "making a Joplin note, as one tool",
    "read_web": "Reading one web page, or a few, as one tool (read-only)",
    "atlas_abilities": "Describing what Atlas can do, or re-reading that "
                       "list, as one tool (read-only)",
    "project_plan": "Creating a project, planning its steps, saving a "
                    "checkpoint or copying it to Obsidian, as one tool",
    "work_items": "Adding a work item, setting its status or linking two, as "
                  "one tool",
    "product_check": "Checking one Amazon product page's reviews for sponsored-review "
                     "patterns (one page, one PC-only card, read-only; off unless you "
                     "switch it on)",
    # What Atlas is made of, and the owner's own old conversations (2026-11-03;
    # jarvis_self_portrait.py). test_reach.py requires plain words for every
    # tool; the two conversation reads change nothing and the clear is ONE card
    # per conversation, so that is said in its own line.
    "self_portrait": "Saying what it is made of on this PC (read-only)",
    "refresh_abilities": "Re-reading its own abilities and settings when you ask "
                         "(read-only, nothing restarted)",
    # Changing what asks, how many yeses and whether Windows Hello is needed,
    # by talking to Atlas (2026-11-05; jarvis_approval_policy.py). Listed here
    # because test_reach.py requires plain words for every tool: the sentence
    # has to say both halves - it can loosen, and a loosening is never free.
    "approval_policy": "Changing what needs a card, a second yes or Windows Hello",
    "conversation_find": "Finding your old conversations by their titles "
                         "(read-only, titles and dates only)",
    "conversation_open": "Opening one of your old conversations to read it "
                         "(read-only, on this PC)",
    # The "Personalize Atlas" quiz (Wave B, 2026-11-03; jarvis_setup.py).
    # test_reach.py requires plain words for every tool in jarvis_agent.TOOLS
    # and caught this one missing (2026-11-04). It reads the questions, the
    # owner's place and answers, and stages a draft choice; it never applies
    # anything, so it is described read-only here exactly as it is classified
    # read-only in jarvis_claims.py.
    "setup_quiz": "Explaining your Personalize Atlas quiz and staging a "
                  "choice in it (read-only; you press Apply on the PC)",
    "review_changes": "The review packet: what changed, and what usually goes wrong",
    "check_records": "The record check before a push: READY, or what is missing",
    # The Android app builder's way in (DEF-068, 2026-11-14). test_reach.py
    # requires plain words for every tool in jarvis_agent.TOOLS; both halves are
    # named because the tool does both, and neither is free.
    "android_app": "Building an Android app with Gradle in one of your app tasks, "
                   "or putting a built one on your phone (one card each)",
}

#: A tool's gate lookup name -> the action it is decided under, as
#: backend/README.md lists it - used only when jarvis_gate (on the PC) cannot
#: be asked. jarvis_gate's own table wins when it is there.
_FALLBACK_ACTIONS = {
    "jarvis_ui_control_run": "control_computer",
    "jarvis_android_control_run": "control_phone",
    "jarvis_browser_control_run": "control_browser",
    "jarvis_research_run": "web_research",
    "jarvis_research_run_authenticated": "research_authenticated",
    "jarvis_calendar_read_run": "calendar_read",
    "jarvis_email_read_run": "email_read",
    "jarvis_notes_search_run": "notes_search",
    "jarvis_home_read_run": "home_read",
    "jarvis_home_control_run": "home_control",
    "shell_exec": "run_shell_on_host",
    "file_read": "read_files_readonly",
}

#: Tools jarvis_agent.py runs only on a person's yes, if it cannot be read.
_NEEDS_A_PERSON = frozenset({"github_search", "browser_control", "control_computer",
                             "control_phone", "shell_exec", "home_control",
                             "send_email", "draft_email", "tidy_inbox"})
_NOTE_WRITES = frozenset({"append_logseq_journal", "append_obsidian_daily",
                          "create_joplin_note"})

# --------------------------------------------------------------------------
#   What is read, replaceable for the tests
# --------------------------------------------------------------------------


def _fw():
    try:
        import jarvis_framework as fw
        return fw
    except Exception:
        return None


def _inherited_config() -> dict:
    """`config.toml` from the config folder, as the turn's own fallback reads it.

    A copy of `jarvis_hud.py`'s reader, deliberately: the folder is the HUD's
    (`OPENJARVIS_CONFIG_DIR`, else `~/.openjarvis`), the file is `config.toml`,
    and only `[tools].enabled` is needed. The HUD is the program rather than a
    library, so it cannot be imported here - but the FILE must be the same one,
    or this page answers a question about a different settings file."""
    folder = Path(os.environ.get("OPENJARVIS_CONFIG_DIR") or (Path.home() / ".openjarvis"))
    path = folder / "config.toml"
    if not path.exists():
        return {}
    try:
        try:
            import tomllib
        except ImportError:
            import tomli as tomllib
        with open(path, "rb") as fh:
            return tomllib.load(fh)
    except Exception:
        pass
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    block = re.search(r"^\[tools\]\s*$(.*?)(?=^\[|\Z)", raw, re.M | re.S)
    names = re.findall(r'"([a-z0-9_]+)"', block.group(1)) if block else []
    return {"tools": {"enabled": names}}


def _tools_enabled() -> set:
    """The tools the model may be offered, from the place the turn reads.

    `jarvis-framework.toml`'s `[tools] enabled` wins as soon as it names
    anything. When it names nothing - which is what an owner who has never
    touched the switch has, and what the owner's PC had on 2026-10-08 - the
    turn falls back to the inherited `config.toml` list, and so must this page.
    It read only the settings file until then, so on that PC it said "None: the
    AI model is offered no tools, so it can only write answers" while a turn
    really offered web search, the calculator and memory search; the preflight
    read the same list and skipped its web-search check for the same wrong
    reason. The fallback is asked of `jarvis_agent` rather than copied, so the
    page and the turn cannot drift apart again."""
    fw = _fw()
    try:
        cfg = fw.load_framework() if fw is not None else {}
        names = set((cfg.get("tools") or {}).get("enabled") or [])
        # An older build saved the email row's action name ("email_read") for
        # the tool "email_check": read it as the tool (jarvis_asks_first).
        if "email_read" in names:
            names.add("email_check")
        if names:
            return names
    except Exception:
        return set()
    try:
        import jarvis_agent as ag
        return set(ag.enabled_tools_for_turn(_inherited_config()))
    except Exception:
        return set()


#: The gate's own two flags, and one sentence that never lets "available"
#: read as "on" (T slice, security audit F2). The pair is read from the SAME
#: file the gate reads; a caller may hand its own (`Ctx.enforcement`) so the
#: contract cases and the tests agree without touching the owner's config.
ENFORCEMENT_AVAILABLE_WIRED = (
    "Approval enforcement is ON: tool calls go through the gate, and the older "
    "approval path is wired to it."
)
ENFORCEMENT_AVAILABLE_NOT_WIRED = (
    "Approval enforcement is AVAILABLE but NOT WIRED into the older approval "
    "path - this app's own chat is gated, and the other path still approves by "
    "itself until patch_openjarvis.py is run on this PC."
)
ENFORCEMENT_OFF = (
    "Approval enforcement is OFF on this PC: no tool call is being checked by "
    "the gate right now."
)
ENFORCEMENT_UNKNOWN = (
    "The approval settings could not be read, so treat enforcement as NOT on."
)


def _enforcement_from_flags(available, wired) -> dict:
    """The honest pair and the one sentence that goes with it."""
    on = available is True
    connected = wired is True
    if on and connected:
        line = ENFORCEMENT_AVAILABLE_WIRED
    elif on:
        line = ENFORCEMENT_AVAILABLE_NOT_WIRED
    else:
        line = ENFORCEMENT_OFF
    return {"available": on, "wired": connected, "line": line}


def _enforcement(ctx) -> dict:
    given = getattr(ctx, "enforcement", None)
    if isinstance(given, dict):
        return _enforcement_from_flags(given.get("available"), given.get("wired"))
    try:
        fw = _fw()
        cfg = fw.load_framework() if fw is not None else {}
        gate = (cfg or {}).get("autonomy") or {}
        return _enforcement_from_flags(gate.get("enforcement_available"),
                                      gate.get("wired_into_approval_endpoint"))
    except Exception:
        return {"available": False, "wired": False, "line": ENFORCEMENT_UNKNOWN}


def _tier(action: str) -> str:
    fw = _fw()
    try:
        return str(fw.action_tier(action)) if fw is not None else "ask"
    except Exception:
        return "ask"


#: Four of "which accounts are set up"'s environment variables can also live
#: in Windows Credential Manager instead (ease-of-use audit row 15) -
#: `_env`'s default reads each through the module that actually owns it
#: (`imap_user`/`imap_password`/`_feed_url`/`_token`, all of which already
#: check the environment variable first) rather than a second copy of
#: `jarvis_token_store.resolve_secret`'s own order, so this can never drift
#: from what a real read actually does. A test's own `env=` callable (most
#: of test_reach.py's) replaces this whole function and is unaffected.
def _env(name: str) -> str:
    try:
        if name in ("JARVIS_IMAP_USER", "JARVIS_IMAP_PASSWORD"):
            import jarvis_email as _E
            return str((_E.imap_user() if name == "JARVIS_IMAP_USER" else _E.imap_password())
                       or "").strip()
        if name == "JARVIS_CALENDAR_ICS_SECRET_URL":
            import jarvis_calendar as _C
            return str(_C._feed_url() or "").strip()
        if name == "JARVIS_HOME_TOKEN":
            import jarvis_home as _H
            return str(_H._token() or "").strip()
    except Exception:
        pass
    # The environment variable still WINS, unchanged.
    got = str(os.environ.get(name, "") or "").strip()
    if got:
        return got
    # Otherwise an ADDRESS the owner typed into Settings -> Accounts on this PC
    # (accounts.patch, 2026-10-06), kept in accounts.json beside
    # web-search.json: the mail server and its port and mailbox, the sending
    # server and its port and how the email is encrypted, the Home Assistant
    # address and the calendar's CalDAV address. NO SECRET is here - the
    # username, the password, the private iCal link and the token come from
    # Credential Manager through the block above, and jarvis_accounts answers
    # "" for any name that is not one of its own eight. Without that module,
    # or on any error, this is exactly what it was before: the environment
    # variable alone.
    try:
        import jarvis_accounts
        return jarvis_accounts.env_or_file(name)
    except Exception:
        return ""


def _server_lanes() -> Optional[list]:
    """The chat route's own `_lane_names()`, when this runs inside the
    server (jarvis_hud.py); None otherwise."""
    for name in ("jarvis_hud", "__main__"):
        mod = sys.modules.get(name)
        fn = getattr(mod, "_lane_names", None) if mod is not None else None
        if callable(fn):
            try:
                return [str(x) for x in (fn() or [])]
            except Exception:
                return None
    return None


def _proxy_file() -> Optional[Path]:
    fw = _fw()
    try:
        base = Path(fw.CONFIG_DIR) if fw is not None else Path.home() / ".openjarvis"
    except Exception:
        return None
    return base / "litellm-proxy.yaml"


def _file_lanes(path: Optional[Path]) -> tuple:
    """([lane names], [providers]) from litellm-proxy.yaml, read as plain
    lines (no YAML library): `model_name:` lines, and the provider part of
    `model: provider/...` lines. ([], []) when there is no file."""
    if path is None or not path.is_file():
        return [], []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return [], []
    names = re.findall(r"^\s*-?\s*model_name\s*:\s*[\"']?([^\"'#\s]+)", text, re.M)
    provs = re.findall(r"^\s*model\s*:\s*[\"']?([A-Za-z0-9_.-]+)/", text, re.M)
    return names, provs


@dataclass
class Ctx:
    """Everything a row reads. The tests and tools/gen_reach_cases.py build
    their own; the server uses the defaults."""
    enabled: set = field(default_factory=_tools_enabled)
    tier: Callable[[str], str] = _tier
    env: Callable[[str], str] = _env
    lanes: Optional[list] = None            # cloud lanes; None: read them
    providers: Optional[list] = None
    search: Optional[dict] = None           # {"provider", "searxng_url", "ask_every_time", "why"}
    key_saved: Optional[Callable[[str], Optional[bool]]] = None
    second_card: Optional[dict] = None      # {"master": bool, "features": {id: bool}}
    big_model: Optional[dict] = None        # {"master": bool, ...}
    gate_action: Optional[Callable[[str], Optional[str]]] = None
    # The plug-in programs (jarvis_mcp.reach_status): {"servers", "running",
    # "problem", "card_every_start"}; None: read them.
    plugins: Optional[dict] = None
    # The loaded model's memory, in tokens, for the plug-in sizes; 0: unknown,
    # None: ask.
    model_window: Optional[int] = None
    # Chatbot conversations (jarvis_chatbot.py): {"routed": bool, "chatbots":
    # jarvis_chatbot.choices()}; None: read them.
    chatbot: Optional[dict] = None
    # Customer-support chats (jarvis_support.py): {"routed": bool, "ready":
    # "" or why not, "companies": [names]}; None: read them.
    support: Optional[dict] = None
    # Picture mode for the screen (jarvis_screen_picture.py): {"enabled": bool,
    # "model": tag}; None: read the switch file.
    screen_picture: Optional[dict] = None
    # The headless browser (jarvis_browser_engine.py): {"enabled": bool,
    # "ready": bool, "mode": str}; None: read it.
    browser_engine: Optional[dict] = None
    # YouTube captions for a quiz (jarvis_youtube.py): {"ready": True | False |
    # None} - the module is here and its caption reader installed / the module
    # is here but the reader is not / the module is not here; None: look.
    youtube: Optional[dict] = None
    # "Grade this better" on a quiz (jarvis_quiz_cloud.py): {"ready": True | False |
    # None} - the module is here and a cloud service is set up (a saved key AND a
    # monthly limit) / the module is here but no service is set up / the module
    # is not here; None: look.
    quiz_cloud: Optional[dict] = None
    #: The gate's own honest pair, read from jarvis-framework.toml unless a
    #: caller hands one: {"available": bool, "wired": bool} (the sentence is
    #: built here, never by the caller).
    enforcement: Optional[dict] = None


def _gate_action(lookup: str) -> Optional[str]:
    try:
        import jarvis_gate
        action, _ = jarvis_gate.action_for_tool(lookup, {})
        return str(action) if action else None
    except Exception:
        return None


def _agent():
    try:
        import jarvis_agent
        return jarvis_agent
    except Exception:
        return None


def action_of(tool: str, ctx: Ctx) -> str:
    """The gate action `tool` is decided under."""
    ag = _agent()
    lookup = tool
    try:
        t = ag.TOOLS.get(tool) if ag is not None else None
        if t is not None and t.gate_lookup_name:
            lookup = str(t.gate_lookup_name({}))
    except Exception:
        pass
    got = (ctx.gate_action or _gate_action)(lookup)
    if got:
        return got
    return _FALLBACK_ACTIONS.get(lookup, lookup)


#: home_control while the owner's "Lights, plugs and fans without a card" is on.
ASK_LIGHTS = ("Yes, every time - except the lights, plugs and fans you name yourself "
              "(your setting)")


def _lights_on() -> bool:
    try:
        import jarvis_asks_first
        return bool(jarvis_asks_first.lights_on())
    except Exception:
        return False


def _needs_a_person(tool: str) -> bool:
    ag = _agent()
    try:
        return tool in ag.NEEDS_A_PERSON if ag is not None else tool in _NEEDS_A_PERSON
    except Exception:
        return tool in _NEEDS_A_PERSON


def asks(tool: str, ctx: Ctx, *, after_outside: bool = False) -> tuple:
    """(tier, words) for whether `tool` asks the owner first."""
    action = action_of(tool, ctx)
    try:
        tier = str(ctx.tier(action))
    except Exception:
        tier = "ask"
    if tier == "never":
        return tier, ASK_NEVER
    if tool == "home_control" and _lights_on():
        # "Lights, plugs and fans without a card" (jarvis_asks_first.py,
        # 2026-09-26): on, and off by default.
        return tier, ASK_LIGHTS
    if _needs_a_person(tool) or tier == "ask":
        return tier, ASK_EVERY
    if after_outside:
        return tier, ("No - but yes after Atlas has read an email, a web page, a file "
                      "or other outside text")
    if tier == "notify":
        return tier, ASK_TOLD
    return tier, ASK_NO


def host_of(url) -> str:
    """The host alone - never a path, a query, a user or a password."""
    try:
        h = (urllib.parse.urlsplit(str(url or "").strip()).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""
    return h


def where_words(host: str) -> str:
    if not host:
        return ""
    if host in ("127.0.0.1", "localhost", "::1"):
        return "this PC"
    return host


def _row(id_: str, name: str, state: str, where: str, asks_words: str, line: str) -> dict:
    return {"id": id_, "name": name, "state": state, "on": state == "on",
            "state_words": STATE_WORDS.get(state, state), "where": where,
            "asks": asks_words, "line": line}


def _tool_row(id_: str, name: str, tool: str, ctx: Ctx, *, configured: bool,
              where: str, on_line: str, not_set_up: str, off_line: str,
              after_outside: bool = False) -> dict:
    """The common shape: on only when the model is offered the tool AND the
    account is set up; blocked when its tier is "never"."""
    tier, words = asks(tool, ctx, after_outside=after_outside)
    offered = tool in ctx.enabled
    if offered and configured and tier == "never":
        return _row(id_, name, "blocked", where, words,
                    "Set up and switched on, but your settings say never, so it never runs.")
    if offered and configured:
        return _row(id_, name, "on", where, words, on_line)
    if not configured:
        return _row(id_, name, "not_set_up", "", ASK_NA, not_set_up)
    return _row(id_, name, "off", "", ASK_NA, off_line)


def _tool_switchable(tool: str) -> bool:
    """Can this tool be offered to the model from an app at all?

    Since the owner's decision of 2026-11-04 (which replaced the ON half of
    the 2026-10-31 tiered ruling): YES for every tool the AI model can be
    offered except the three whose own switch decides them - run_data_script
    (Settings, Data sandbox) and the two conversation web-search tools (they
    ride with Web search). `tool` is the TOOL's name ("email_check"), not a
    row id."""
    try:
        import jarvis_asks_first
        return tool in jarvis_asks_first.SWITCHABLE_TOOL_NAMES
    except Exception:
        return False


def _only_in_file(tool: str) -> str:
    """The plain sentence for a tool with no ON switch in the app.

    Since 2026-11-04 that is only: a tool whose own switch decides it (the
    data sandbox, the two web-search grant tools - and their own sentence says
    which switch), or a name this PC does not know at all (adding it to the
    file would offer nothing). It is also the fallback when
    `jarvis_asks_first` cannot be imported at all - then it says the PC cannot
    tell which switches exist, rather than naming a file-only rule that no
    longer exists.
    """
    try:
        import jarvis_asks_first as AF
    except Exception:                       # noqa: BLE001 - module absent
        return ("It is not switched on from the app, and this PC's Atlas cannot say "
                "which tools an app can switch - run apply-patches.ps1 on the PC.")
    note = AF.no_switch_note(tool)
    if note:
        return note
    return (f"It is not a tool this PC's Atlas knows, so adding \"{tool}\" to the "
            f"[tools] enabled list in the settings file on this PC "
            f"(jarvis-framework.toml) would not offer anything.")


def _enable_line(tool: str) -> str:
    if _tool_switchable(tool):
        return ("Set up on this PC, but the AI model is not offered it yet. Switch it on in "
                "Settings, \"What asks first\", on your PC (one approval card and Windows "
                "Hello).")
    return "Set up on this PC, but the AI model is not offered it. " + _only_in_file(tool)


def _off_line(tool: str) -> str:
    if _tool_switchable(tool):
        return ("Off. Switch it on in Settings, \"What asks first\", on your PC (one "
                "approval card and Windows Hello).")
    return "Off. " + _only_in_file(tool)


def _join(items: list) -> str:
    items = [str(i) for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]

# --------------------------------------------------------------------------
#   The rows, one function each
# --------------------------------------------------------------------------


def _cloud_lane_status() -> dict:
    """What jarvis_chatbot_api can say about the cloud escalation lanes
    without sending anything: the lane names, the service and model each one
    means, and whether each can be used right now.

    THIS REPLACED READING `litellm-proxy.yaml` (2026-10-06, the owner's
    decision, docs/ACCOUNT-KEYS-DESIGN.md section 5 and part C). That file is
    the config of a LiteLLM proxy that was never installed, and the lane names
    in it went to JARVIS_URL - a request that could not work. The lane now
    goes through this module's own adapter family, so this is the only honest
    place left to ask. Opens no socket: ready_for() only checks a saved key,
    a price and this month's limit."""
    try:
        import jarvis_chatbot_api as A
        return A.lane_status()
    except Exception:
        return {"available": False, "lanes": [], "ready": []}


def _cloud_model(ctx: Ctx) -> dict:
    name = "Cloud model"
    # A caller that hands in its own lanes (most of test_reach.py's cases, and
    # tools/gen_reach_cases.py) still gets exactly what it passed. Only the
    # real reading - ctx.lanes is None - asks the module.
    if ctx.lanes is not None:
        lanes = [str(x)[:60] for x in (ctx.lanes or [])][:6]
        provs = sorted({str(p)[:40] for p in (ctx.providers or [])})
        if not lanes:
            return _row("cloud_model", name, "not_set_up", "", ASK_NA,
                        "No cloud model is set up, so every answer is written on this PC.")
        where = ", ".join(provs) if provs else "the cloud service named in its settings"
        return _row("cloud_model", name, "on", where, "Yes, every question",
                    f"Atlas may offer to send one question to a cloud model ({', '.join(lanes)}). "
                    f"It goes only after you allow it - a yes for that one question, or the "
                    f"standing escalation switch if it is on - and never with your memory, a "
                    f"picture, or a conversation that has read private or outside text.")
    st = _cloud_lane_status()
    lanes = st.get("lanes") or []
    ready = [r for r in lanes if r.get("ready")]
    if not st.get("available") or not lanes:
        return _row("cloud_model", name, "not_set_up", "", ASK_NA,
                    "No cloud model is set up, so every answer is written on this PC.")
    if not ready:
        # The TRUE reason, once, from the module that owns the rule.
        why = str((lanes[0].get("why") or "").strip())
        return _row("cloud_model", name, "not_set_up", "", ASK_NA,
                    ("Not set up: " + why) if why else
                    "No cloud model is set up, so every answer is written on this PC.")
    where = _join(sorted({str(r.get("host") or "") for r in ready}))
    models = sorted({f"{r.get('lane')} is {r.get('model')}" for r in ready})
    note = ""
    if len(ready) != len(lanes):
        note = (f" {len(lanes) - len(ready)} other lane(s) cannot be used yet; the line "
                f"beside each one says why.")
    return _row("cloud_model", name, "on", where, "Yes, every question",
                f"Atlas may offer to send one question to a cloud model "
                f"({_join(sorted(str(r.get('lane')) for r in ready))}). "
                f"Each lane means a real service and model - {_join(models)} - reached through "
                f"that service's own official API with the key saved on this PC, with the "
                f"same monthly money limit as any other chatbot conversation. A lane whose "
                f"limit is reached is not offered at all. It goes only after you allow it - a "
                f"yes for that one question, or the standing escalation switch if it is on - "
                f"and never with your memory, a picture, or a conversation that has read "
                f"private or outside text." + note)


def _search_where(provider: Optional[str], url: str) -> str:
    try:
        import jarvis_search as WS
        hosts = {"duckduckgo": WS.DDG_HOST, "exa": host_of(WS.EXA_URL),
                 "tavily": host_of(WS.TAVILY_URL), "brave": host_of(WS.BRAVE_URL),
                 "deepseek": host_of(WS.DEEPSEEK_URL)}
    except Exception:
        hosts = {}
    if provider == "searxng":
        w = where_words(host_of(url))
        return (f"{w} (SearXNG, which asks other search engines)" if w
                else "SearXNG (its address could not be read)")
    return hosts.get(provider or "", "")


def _web_search(ctx: Ctx) -> dict:
    name = "Web search"
    try:
        import jarvis_search as WS
    except Exception:
        return _row("web_search", name, "not_set_up", "", ASK_NA,
                    "Web search is not installed on this PC.")
    s = ctx.search if ctx.search is not None else WS.settings()
    provider = s.get("provider")
    if s.get("enabled", True) is not True:
        return _row("web_search", name, "off", "", ASK_NA,
                    "Off: you switched web search off. Turn it back on in Settings, Web "
                    "search (a card asks you first).")
    if "web_search" not in ctx.enabled:
        return _row("web_search", name, "off", "", ASK_NA,
                    "Off: \"web_search\" is missing from the tool list in the settings file "
                    "on your PC (jarvis-framework.toml, [tools] enabled), so the AI model is "
                    "not offered it. Adding it back is done in that file on the PC.")
    if provider is None:
        return _row("web_search", name, "blocked", "", ASK_NA,
                    "Its settings file is damaged, so Atlas searches nothing until it is "
                    "fixed in Settings, Web search.")
    label = WS.name(provider)
    key = ""
    if provider in WS.NEEDS_KEY:
        saved = (ctx.key_saved or WS.key_saved)(provider)
        key = (" A key is saved on this PC." if saved is True else
               " No key is saved yet, so searches fail until one is." if saved is False else
               " Whether a key is saved could not be checked.")
    if s.get("ask_every_time"):
        ask_words = "Yes, every search (you chose \"Ask before every web search\")"
    else:
        ask_words = ("Only when private things could slip in - after Atlas has read email, "
                     "files, notes, saved memories or other outside text")
    return _row("web_search", name, "on", _search_where(provider, s.get("searxng_url") or ""),
                ask_words,
                f"Searches with {label}. Only the search words are sent, and never to "
                f"another search quietly.{key}")


def _calendar(ctx: Ctx) -> dict:
    ics = ctx.env("JARVIS_CALENDAR_ICS_SECRET_URL")
    caldav = ctx.env("JARVIS_CALDAV_URL")
    if ics:
        host = host_of(ics)
        where = where_words(host) or "the calendar's private link"
        what = ("your Google Calendar through its private link"
                if host in ("calendar.google.com", "www.google.com") else
                "your calendar through its private link")
    else:
        where = where_words(host_of(caldav))
        what = "your calendar (CalDAV)"
    return _tool_row(
        "calendar", "Calendar (reading)", "calendar_read", ctx, configured=bool(ics or caldav),
        where=where,
        on_line=(f"Reads {what}: events in the days asked for. It never changes an event. "
                 f"The morning briefing reads it too, when one is set up."),
        not_set_up="No calendar is set up on this PC.",
        off_line=_enable_line("calendar_read"))


def _email_read(ctx: Ctx) -> dict:
    host = ctx.env("JARVIS_IMAP_HOST")
    user = ctx.env("JARVIS_IMAP_USER")
    where = where_words(host_of("imap://" + host)) if host else ""
    if where and user:
        where = f"{where} (as {user[:80]})"
    return _tool_row(
        "email_read", "Email (reading)", "email_check", ctx, configured=bool(host),
        where=where,
        on_line=("Reads the sender, subject, date and a short preview of recent emails, with "
                 "one-time codes and sign-in links hidden. It never marks anything as read, "
                 "moves, deletes or sends anything. The morning briefing reads the count and "
                 "senders too, when one is set up."),
        not_set_up="No email account is set up on this PC.",
        off_line=_enable_line("email_check"))


def _email_send(ctx: Ctx) -> dict:
    """Sending email (jarvis_email_send.py): the same account as reading, the
    outgoing server named in JARVIS_SMTP_HOST or worked out from the reading
    one (imap.X -> smtp.X), and one approval card per email."""
    user = ctx.env("JARVIS_IMAP_USER")
    configured = bool(user) and bool(ctx.env("JARVIS_IMAP_PASSWORD"))
    host = ctx.env("JARVIS_SMTP_HOST").strip().lower().rstrip(".")
    if not host:
        try:
            import jarvis_email_send as ES
            host = ES._guess_smtp_host(ctx.env("JARVIS_IMAP_HOST"))
        except Exception:
            host = ""
    where = where_words(host)
    if where and user:
        where = f"{where} (as {user})"
    return _tool_row(
        "email_send", "Email (sending)", "send_email", ctx, configured=configured and bool(host),
        where=where,
        on_line=("Sends one email at a time from your own account, only after you approve "
                 "a card showing the recipients, the subject and every word. It can attach "
                 "files you name from your listed folders."),
        not_set_up="No email account is set up on this PC for sending.",
        off_line=_enable_line("send_email"))


def _email_tidy(ctx: Ctx) -> dict:
    """Tidying the inbox (jarvis_inbox_tidy.py): the same account as reading,
    one approval card that lists every email, then 10 minutes to Undo. It
    changes the mailbox on the owner's mail server - archive, star, mark as
    read, or move to Trash - and deletes nothing for good."""
    host = ctx.env("JARVIS_IMAP_HOST")
    user = ctx.env("JARVIS_IMAP_USER")
    configured = bool(user) and bool(ctx.env("JARVIS_IMAP_PASSWORD")) and bool(host)
    where = where_words(host_of("imap://" + host)) if host else ""
    if where and user:
        where = f"{where} (as {user[:80]})"
    return _tool_row(
        "email_tidy", "Email (tidying)", "tidy_inbox", ctx, configured=configured,
        where=where,
        on_line=("Archives, stars, marks as read or moves to Trash the emails you name, in "
                 "your own mailbox, only after you approve a card that lists every one of "
                 "them - and for 10 minutes you can undo it with one tap. Nothing is ever "
                 "deleted for good, and Atlas never empties Trash."),
        not_set_up="No email account is set up on this PC for tidying.",
        off_line=_enable_line("tidy_inbox"))


def _home_read(ctx: Ctx) -> dict:
    url = ctx.env("JARVIS_HOME_URL")
    return _tool_row(
        "home_read", "Home Assistant (reading)", "home_read", ctx, configured=bool(url),
        where=where_words(host_of(url)),
        on_line=("Reads the state of things in your home (lights, sensors, locks), and the "
                 "weather forecast your Home Assistant already has. Changes nothing."),
        not_set_up="Home Assistant is not set up on this PC.",
        off_line=_enable_line("home_read"))


def _home_control(ctx: Ctx) -> dict:
    url = ctx.env("JARVIS_HOME_URL")
    return _tool_row(
        "home_control", "Home Assistant (changing things)", "home_control", ctx,
        configured=bool(url), where=where_words(host_of(url)),
        on_line="Can switch lights, locks and other things in your home - each change only "
                "after you say yes to it.",
        not_set_up="Home Assistant is not set up on this PC.",
        off_line=_enable_line("home_control"))


def _notes_where(ctx: Ctx) -> tuple:
    """(configured, where) for the notes Atlas can read."""
    try:
        import jarvis_notes as N
        vault_ok = not N.vault_problem(N.obsidian_vault())
        joplin = bool(N.joplin_token())
        obsidian_api = bool(ctx.env(N.OBSIDIAN_KEY_ENV))
        places = []
        if vault_ok:
            places.append("this PC (your Obsidian vault folder)")
        if joplin:
            places.append(f"{where_words(host_of(N.joplin_base()))} (Joplin)")
        if obsidian_api:
            url = ctx.env(N.OBSIDIAN_URL_ENV) or N._DEFAULT_OBSIDIAN_URL
            places.append(f"{where_words(host_of(url))} (Obsidian)")
        return bool(places), ", ".join(places)
    except Exception:
        return False, ""


def _notes_read(ctx: Ctx) -> dict:
    configured, where = _notes_where(ctx)
    return _tool_row(
        "notes_read", "Notes (searching)", "notes_search", ctx, configured=configured,
        where=where,
        on_line="Searches your own notes (Obsidian, Logseq or Joplin) and reads short pieces "
                "of the ones it finds.",
        not_set_up="No notes are set up on this PC (Obsidian, Logseq or Joplin).",
        off_line=_enable_line("notes_search"))


def _notes_write(ctx: Ctx) -> dict:
    name = "Notes (writing)"
    on = [t for t in ("append_obsidian_daily", "append_logseq_journal", "create_joplin_note")
          if t in ctx.enabled]
    if not on:
        return _row("notes_write", name, "off", "", ASK_NA,
                    "The AI model is not offered any way to write notes.")
    tiers = [asks(t, ctx, after_outside=True) for t in on]
    if all(t == "never" for t, _ in tiers):
        return _row("notes_write", name, "blocked", "this PC", ASK_NEVER,
                    "Switched on, but your settings say never, so no note is written.")
    words = ASK_EVERY if any(w == ASK_EVERY for _, w in tiers) else tiers[0][1]
    what = {"append_obsidian_daily": "your Obsidian daily note",
            "append_logseq_journal": "your Logseq journal",
            "create_joplin_note": "new Joplin notes"}
    return _row("notes_write", name, "on", "this PC (your notes apps)", words,
                "Can write to " + _join([what[t] for t in on]) + ".")


def _github(ctx: Ctx) -> dict:
    name = "GitHub research"
    try:
        import jarvis_research as R
        token = R.authenticated()
    except Exception:
        token = bool(ctx.env("JARVIS_GITHUB_TOKEN"))
    if "github_search" not in ctx.enabled:
        return _row("github", name, "off", "", ASK_NA, _off_line("github_search"))
    tier, words = asks("github_search", ctx)
    if tier == "never":
        return _row("github", name, "blocked", "api.github.com", words,
                    "Switched on, but your settings say never, so it never runs.")
    return _row("github", name, "on", "api.github.com", words,
                "Searches GitHub for existing code libraries, with the search words shown "
                "on the card." + (" A GitHub token is saved on this PC." if token else
                                  " No GitHub token is set, so it searches without one."))


def _youtube_ready() -> Optional[bool]:
    """Is jarvis_youtube here, and is its caption reader installed? None = the
    module itself is not on this PC. Opens no connection."""
    try:
        import importlib.util
        import jarvis_youtube  # noqa: F401
    except Exception:
        return None
    try:
        return importlib.util.find_spec("youtube_transcript_api") is not None
    except Exception:
        return False


def _youtube(ctx: Ctx) -> dict:
    """"Quiz me on a YouTube video" (jarvis_youtube.py, the owner's decision of
    2026-09-30): ONE approval card per link, then the video's CAPTION TEXT
    only is fetched from YouTube. It breaks YouTube's terms and may be blocked."""
    name = "YouTube captions (for a quiz)"
    ready = ctx.youtube.get("ready") if ctx.youtube is not None else _youtube_ready()
    if ready is None:
        return _row("youtube", name, "not_set_up", "", ASK_NA,
                    "Not set up: this PC's Atlas does not have the YouTube quiz yet - run "
                    "apply-patches.ps1.")
    tier = "ask"
    try:
        tier = str(ctx.tier("youtube_captions_read"))
    except Exception:
        pass
    if tier == "never":
        return _row("youtube", name, "blocked", "", ASK_NEVER,
                    "Your settings say never, so Atlas never reads a video's captions.")
    if not ready:
        return _row("youtube", name, "not_set_up", "", ASK_NA,
                    "Not set up: the caption reader (youtube-transcript-api) is not installed "
                    "on this PC yet - run apply-patches.ps1.")
    return _row("youtube", name, "on", "youtube.com", ASK_EVERY,
                "Reads the caption text (never the video or its sound) of a YouTube link you "
                "paste in the Quiz page, then quizzes you on it. One approval card per link "
                "shows the exact link. This breaks YouTube's terms and may be blocked. The "
                "captions are outside text.")


def _phone_push(ctx: Ctx) -> dict:
    """Where phone notifications go. Nowhere, unless the owner chose a place.

    Two settings, and both are the owner's: JARVIS_NTFY_TOPIC says which
    channel, JARVIS_NTFY_SERVER says where that channel lives. The server
    used to default to https://ntfy.sh, a public broker, so an owner who set
    only a topic - which is all the setup notes asked for - had every card
    title posted to a place he never chose. Rule 1 says private things stay
    on this PC, and a destination nobody picked is not one anybody agreed to.
    So both must be set, and this row says plainly that the default is
    nowhere. Changed 2026-10-05 (backend/gate-push.patch, _push's own guard).
    """
    name = "Phone notifications (ntfy)"
    topic = (ctx.env("JARVIS_NTFY_TOPIC") or "").strip()
    server = (ctx.env("JARVIS_NTFY_SERVER") or "").strip()
    if not topic or not server:
        missing = ("no ntfy topic is set" if not topic else "no ntfy server is set")
        return _row(
            "phone_push", name, "not_set_up", "", ASK_NA,
            "Not set up: " + missing + ", so nothing is pushed anywhere. The default is "
            "NOWHERE, so that alerts about this PC cannot leave it by accident: set both "
            "JARVIS_NTFY_TOPIC (which channel) and JARVIS_NTFY_SERVER (where that channel "
            "lives) to turn phone notifications on.")
    return _row("phone_push", name, "on", where_words(host_of(server)), ASK_NA,
                "When a card waits, it pushes \"Atlas wants to ...\" to your phone - never the "
                "details, and never while the conversation holds private text or while Lockdown "
                "is on.")


def _control(tool: str, id_: str, name: str, where: str, line: str):
    def row(ctx: Ctx) -> dict:
        if tool not in ctx.enabled:
            return _row(id_, name, "off", "", ASK_NA,
                        _off_line(tool))
        tier, words = asks(tool, ctx)
        if tier == "never":
            return _row(id_, name, "blocked", where, words,
                        "Switched on, but your settings say never, so it never runs.")
        return _row(id_, name, "on", where, words, line)
    return row


_computer = _control("control_computer", "computer", "Computer control",
                     "other programs on this PC",
                     "Can click and type in other programs on this PC, one approved plan at "
                     "a time. It never touches Atlas's own windows.")
_phone = _control("control_phone", "phone_control", "Phone control",
                  "your phone, over adb",
                  "Can tap and type on your phone plugged into this PC, one approved plan at "
                  "a time. It stops while an Atlas app is in front.")
_shell = _control("shell_exec", "shell", "Commands on this PC",
                  "this PC (a command can reach the internet)",
                  "Can run a command on this PC after you say yes to that exact command.")


def _call_recording(ctx: Ctx) -> dict:
    """Recording a phone call (jarvis_call_notes.py, 2026-11-04): the phone's own
    microphone, into this PC.

    It is a way out in exactly one sense - it reaches the PHONE, the device that
    holds the microphone - and no further: the audio is kept in this PC's
    settings folder, the words are made here, and the note is written through
    the notes editor's own card. The switch is read from the module, never
    copied, so this row and the routes cannot disagree.
    """
    name = "Call recording (your phone's microphone)"
    try:
        import jarvis_call_notes as C
    except Exception:                                       # noqa: BLE001
        return _row("call_recording", name, "not_set_up", "", ASK_NA,
                    "Not set up: this PC's Atlas does not have call recording yet - run "
                    "apply-patches.ps1.")
    try:
        on = C.enabled()
    except Exception:                                       # noqa: BLE001
        on = False
    if not on:
        return _row("call_recording", name, "off", "", ASK_NA,
                    "Off. Say \"turn on call recording\" in chat to turn it on - it asks on "
                    "one approval card.")
    tier, words = asks("record_call", ctx)
    if tier == "never":
        return _row("call_recording", name, "blocked",
                    "your phone's microphone, into this PC", words,
                    "Switched on, but your settings say never, so nothing is recorded.")
    return _row("call_recording", name, "on",
                "your phone's microphone, into this PC", words,
                "Records a call through the phone's microphone with the call on speaker "
                "(Android does not let an app record the call's own audio). The audio is "
                "kept in this PC's settings folder and transcribed here; the note is "
                "written through the notes editor's own card. Nothing is sent anywhere.")


def _browser_engine_status() -> dict:
    try:
        import jarvis_browser_engine as BE
        return BE.reach_status()
    except Exception:
        return {"enabled": False, "ready": False, "mode": "auto", "missing": True}


def _browser(ctx: Ctx) -> dict:
    name = "Browser control"
    sw = ctx.second_card if ctx.second_card is not None else _second_card_switches()
    feats = sw.get("features") or {}
    lane_on = bool(sw.get("master") and feats.get("browser_control")
                   and feats.get("long_context"))
    eng = ctx.browser_engine if ctx.browser_engine is not None else _browser_engine_status()
    headless_on = bool(eng.get("enabled") and eng.get("ready"))
    if "browser_control" not in ctx.enabled:
        return _row("browser", name, "off", "", ASK_NA,
                    _off_line("browser_control"))
    if not lane_on and not headless_on:
        return _row("browser", name, "off", "", ASK_NA,
                    "Off: it needs the second graphics card's \"Browser control\" switch (a "
                    "browser window you can see), or a browser with no window (Obscura), "
                    "and both are off.")
    tier, words = asks("browser_control", ctx)
    if tier == "never":
        return _row("browser", name, "blocked", "websites", words,
                    "Switched on, but your settings say never, so it never runs.")
    if lane_on and headless_on:
        how = ("in a browser window you can see or in a browser with no window (Obscura). "
               "Atlas picks for each task and names which on the card")
    elif headless_on:
        how = ("in a browser with no window (Obscura), for plain reading "
               "only. A task that needs you to sign in or take over needs the visible browser, "
               "which needs the second graphics card")
    else:
        how = "in a browser window you can see, only while the second graphics card is working"
    return _row("browser", name, "on", "the websites on each approved plan", words,
                f"Can work a web page {how}. Each step is approved first, one at a time. What "
                f"it types there reaches that website.")


def _second_card_switches() -> dict:
    try:
        import jarvis_second_card as SC
        return SC._read_switches()
    except Exception:
        return {"master": False, "features": {}}


def _big_model_switches() -> dict:
    try:
        import jarvis_big_model as BM
        return BM._read_switches()
    except Exception:
        return {"master": False}


def _second_card(ctx: Ctx) -> dict:
    name = "Second graphics card"
    sw = ctx.second_card if ctx.second_card is not None else _second_card_switches()
    if not sw.get("master"):
        return _row("second_card", name, "off", "", ASK_NA,
                    "Off. Switching it on asks you with an approval card.")
    try:
        import jarvis_second_card as SC
        names = {f["id"]: f["name"] for f in SC.FEATURES}
    except Exception:
        names = {}
    on = [names.get(k, k) for k, v in (sw.get("features") or {}).items() if v]
    what = ", ".join(on) if on else "no feature yet"
    return _row("second_card", name, "on", "this PC (a second copy of Ollama)", ASK_NA,
                f"Switched on for: {what}. It is a second model on this PC: nothing it "
                f"handles leaves the PC.")


def _big_model(ctx: Ctx) -> dict:
    name = "Big model (slow)"
    sw = ctx.big_model if ctx.big_model is not None else _big_model_switches()
    if not sw.get("master"):
        return _row("big_model", name, "off", "", ASK_NA,
                    "Off. Switching it on asks you with an approval card.")
    jobs = [j for j in ("wiki", "deep_questions") if sw.get(j)]
    words = {"wiki": "the wiki builder", "deep_questions": "deep questions"}
    what = ", ".join(words[j] for j in jobs) if jobs else "no job yet"
    return _row("big_model", name, "on", "this PC (colibri)", ASK_NA,
                f"Switched on for: {what}. It runs on this PC: nothing it handles leaves the PC.")


def _screen_picture_status() -> dict:
    try:
        import jarvis_screen_picture as SP
        return {"enabled": bool(SP.settings()["enabled"]), "model": SP.model()}
    except Exception:
        return {"enabled": False, "model": "", "missing": True}


def _screen_picture(ctx: Ctx) -> dict:
    """Picture mode (jarvis_screen_picture.py, the owner's decision of
    2026-09-29): a small picture model on the PROCESSOR, in its own copy of
    Ollama on this PC, that also looks at the picture of the screen. Not a way
    out of the PC - like the second card and the big model, it is listed so the
    page is honest about every model Atlas runs."""
    name = "Picture mode"
    st = ctx.screen_picture if ctx.screen_picture is not None else _screen_picture_status()
    if st.get("missing"):
        return _row("screen_picture", name, "not_set_up", "", ASK_NA,
                    "Not set up: this PC's Atlas is missing this feature. In PowerShell on the PC, in the "
                    "Atlas folder, run: .\\scripts\\apply-patches.ps1 . Then restart Atlas.")
    if not st.get("enabled"):
        return _row("screen_picture", name, "off", "", ASK_NA,
                    "Off: Atlas reads only the words on your screen. "
                    "Switching it on asks you with an approval card.")
    return _row("screen_picture", name, "on", "this PC (its own copy of Ollama, on your main "
                                              "chip, the CPU)", ASK_NA,
                "Switched on: when you ask Atlas to look at your screen, a small picture reader "
                "also looks at the picture, slowly. Secrets in it are blacked out first, it runs "
                "on your main chip (the CPU) and nothing leaves the PC or is saved.")


def _plugin_status() -> dict:
    try:
        import jarvis_mcp
        return jarvis_mcp.reach_status()
    except Exception:
        return {"servers": [], "running": [], "problem": "", "card_every_start": False,
                "missing": True}


def _model_window() -> int:
    """How many tokens the chat model can hold, or 0 when Ollama does not say.
    A question to Ollama only: nothing is loaded."""
    try:
        import jarvis_agent
        import jarvis_models
        model = jarvis_models.current_model()
        if not model:
            return 0
        return int(jarvis_agent._measured_context(
            jarvis_models.ollama_url_on_this_pc(), model) or 0)
    except Exception:
        return 0


#: A plug-in taking more than this share of the model's memory is called large.
_LARGE_SHARE = 10


def _plugin_sizes(ctx: Ctx, servers: list, sizes: dict) -> str:
    """One sentence per plug-in: how much of the model's memory its tool
    descriptions take while a question uses it. Numbers and names only."""
    known = [n for n in servers if isinstance(sizes.get(n), dict)]
    if not known:
        return " How much of the model's memory each takes shows after it has started once."
    window = ctx.model_window if ctx.model_window is not None else _model_window()
    parts = []
    for n in known:
        tools, tokens = int(sizes[n].get("tools") or 0), int(sizes[n].get("tokens") or 0)
        count = f"{tools} tool" + ("" if tools == 1 else "s")
        if window > 0:
            share = max(1, round(100 * tokens / window))
            large = ", which is large" if share > _LARGE_SHARE else ""
            parts.append(f"{n} about {share}%{large} ({count})")
        else:
            parts.append(f"{n} about {tokens:,} tokens ({count})")
    of = "Share of the model's memory" if window > 0 else "Model memory (in tokens, small pieces of words)"
    return f" {of} taken while a question uses it: " + "; ".join(parts) + "."


def _plugins(ctx: Ctx) -> dict:
    """Plug-in programs (MCP, jarvis_mcp.py): programs on this PC the owner
    listed under [mcp]. Names only - never anything a program wrote."""
    name = "Plug-in programs (MCP)"
    st = ctx.plugins if ctx.plugins is not None else _plugin_status()
    servers = [str(n) for n in st.get("servers") or []]
    if st.get("problem"):
        return _row("plugins", name, "off", "", ASK_NA,
                    "Off: the [mcp] part of jarvis-framework.toml has a mistake - "
                    + str(st["problem"]))
    if not servers:
        return _row("plugins", name, "not_set_up", "", ASK_NA,
                    "Not set up: no plug-in programs are listed under [mcp] in "
                    "jarvis-framework.toml.")
    if not ctx.enabled:
        return _row("plugins", name, "off", "", ASK_NA,
                    "Off: the AI model is offered no tools, so it cannot ask for these.")
    running = [n for n in st.get("running") or [] if n in servers]
    start = ("Starting one asks you every time." if st.get("card_every_start") else
             "Starting one asks you when it is new or has changed.")
    return _row("plugins", name, "on", "programs on this PC: " + _join(servers),
                ASK_EVERY,
                "Read-only tools from programs on this PC that you listed. " + start
                + " Every use asks you, every time, and what they send back is treated as "
                  "outside text. The programs themselves run with your account's "
                  "permissions." + (f" Running now: {_join(running)}." if running else "")
                + _plugin_sizes(ctx, servers, st.get("sizes") or {}))


def _skill_import(ctx: Ctx) -> dict:
    """One skill from an outside skill market (jarvis_skill_import.py, the
    owner's "Start all 5" of 2026-12-19): ClawHub or the official Hermes
    skills. ONE card before each download; only the skill's name and version
    are sent; nothing is installed, turned on or run by that card."""
    name = "Skill markets (one skill at a time)"
    try:
        import jarvis_skill_import  # noqa: F401
    except Exception:
        return _row("skill_import", name, "not_set_up", "", ASK_NA,
                    "Not set up: this PC's Atlas cannot import skills from a market yet - "
                    "run apply-patches.ps1.")
    tier = "ask"
    try:
        tier = str(ctx.tier("skill_market_fetch"))
    except Exception:
        pass
    if tier == "never":
        return _row("skill_import", name, "blocked", "", ASK_NEVER,
                    "Your settings say never, so Atlas never downloads a skill from a market.")
    if "pack_inspect" not in ctx.enabled:
        return _row("skill_import", name, "off", "", ASK_NA,
                    "Off: the AI model is not offered the pack tools, so it cannot ask to "
                    "download a skill.")
    return _row("skill_import", name, "on",
                "clawhub.ai, api.github.com and raw.githubusercontent.com", ASK_EVERY,
                "Downloads ONE skill you name from ClawHub or the official Hermes skills, "
                "after one card each time, and sends only that skill's name and version. "
                "The download is scanned and kept in a staging folder: installing it is "
                "its own card, it is installed turned off, and nothing in it is ever run.")

def _chatbot_status() -> dict:
    """jarvis_chatbot's own list of chatbots and whether it is routed. Opens
    nothing: each adapter's ready() only looks for Playwright and the
    browser profile folder."""
    try:
        import jarvis_chatbot as CB
        return {"routed": bool(getattr(CB, "ROUTED", False)), "chatbots": CB.choices()}
    except Exception:
        return {"routed": False, "chatbots": [], "missing": True}


def _chatbot(ctx: Ctx) -> dict:
    """Chatbot conversations (jarvis_chatbot.py and its website adapters -
    jarvis_chatbot_web.py and one site file per website, Gemini first; the
    owner's decisions of 2026-09-27/28): Atlas talks to an AI chatbot
    WEBSITE for the owner, one card per conversation. One row for all of
    them; `where` names every host that is set up, each its own way out.
    The API adapters have their own row (_chatbot_api); "a second AI on this
    PC" has none - it reaches nothing outside the PC."""
    name = "Chatbot conversations"
    st = ctx.chatbot if ctx.chatbot is not None else _chatbot_status()
    bots = [b for b in st.get("chatbots") or [] if b.get("built")
            and str(b.get("kind") or "website") == "website"]
    if st.get("missing") or not bots:
        return _row("chatbot", name, "not_set_up", "", ASK_NA,
                    "Not set up: no chatbot is built into this PC's Atlas yet.")
    names = _join([str(b.get("name") or b.get("id")) for b in bots])
    tier = "ask"
    try:
        tier = str(ctx.tier("chatbot_session"))
    except Exception:
        pass
    if tier == "never":
        return _row("chatbot", name, "blocked", "", ASK_NEVER,
                    "Your settings say never, so Atlas never talks to a chatbot for you.")
    ready = [b for b in bots if b.get("ready")]
    if not ready:
        why = str(bots[0].get("note") or "")
        if len(bots) > 1 and any(str(b.get("note") or "") != why for b in bots):
            # Each website is signed in on its own: say so, with the first
            # one's line, rather than let one site's words speak for all.
            why = ("none of them is set up on this PC yet; each is signed in on its own. "
                   + str(bots[0].get("name") or bots[0].get("id")) + ": " + why)
        return _row("chatbot", name, "not_set_up", "", ASK_NA,
                    ("Not set up (" + names + "): " + why).strip())
    ready_names = _join([str(b.get("name") or b.get("id")) for b in ready])
    if not st.get("routed"):
        return _row("chatbot", name, "off", "", ASK_NA,
                    "Ready on this PC (" + ready_names + "), but neither app can start a "
                    "conversation yet - that comes in a later step.")
    where = _join([str(b.get("host") or "") for b in ready]) + " (a browser window you can see)"
    return _row("chatbot", name, "on", where, ASK_EVERY,
                "Holds a conversation with an AI chatbot website for you: one approval card "
                "per conversation shows the goal word for word and the most messages and "
                "minutes. Nothing private is sent, and it stops and asks you at any captcha "
                "or sign-in page. What the chatbot says is outside text.")


def _support_status() -> dict:
    """jarvis_support's own companies and whether its window can open here
    (Playwright only - opens nothing)."""
    try:
        import jarvis_chatbot as CB
        import jarvis_support as S
        try:
            import jarvis_support_widget as SW
            why = str(SW.ready() or "")
        except Exception as exc:
            why = f"the support window is not on this PC ({type(exc).__name__})"
        return {"routed": bool(getattr(CB, "ROUTED", False)), "ready": why,
                "companies": [c.name for c in S.COMPANIES.values()]}
    except Exception:
        return {"routed": False, "ready": "", "companies": [], "missing": True}


def _support_chat(ctx: Ctx) -> dict:
    """Customer-support chats (jarvis_support.py and jarvis_support_widget.py,
    the owner's decisions of 2026-09-28): Atlas chats with a company's
    customer support in the owner's name, on the owner's own account, in a
    browser window the owner can see. One named way out: the help page of
    the company the owner picks on the card (Groupon first) and its chat
    maker's host."""
    name = "Customer-support chats"
    st = ctx.support if ctx.support is not None else _support_status()
    if st.get("missing"):
        return _row("support_chat", name, "not_set_up", "", ASK_NA,
                    "Not set up: this PC's Atlas has no customer-support chats yet.")
    tier = "ask"
    try:
        tier = str(ctx.tier("support_chat"))
    except Exception:
        pass
    if tier == "never":
        return _row("support_chat", name, "blocked", "", ASK_NEVER,
                    "Your settings say never, so Atlas never chats with customer support "
                    "for you.")
    why = str(st.get("ready") or "")
    if why:
        return _row("support_chat", name, "not_set_up", "", ASK_NA,
                    ("Not set up: " + why).strip())
    if not st.get("routed"):
        return _row("support_chat", name, "off", "", ASK_NA,
                    "Ready on this PC, but neither app can start a support chat yet - run "
                    "apply-patches.ps1 on the PC.")
    companies = _join([str(c) for c in st.get("companies") or []]) or "a company you pick"
    return _row("support_chat", name, "on",
                "the help page of the company on the card (" + companies + ", or one whose "
                "help page you type) and its chat window's own host (a browser window you "
                "can see)", ASK_EVERY,
                "Chats with a company's customer support for you, in your name, on your own "
                "account there: one approval card per chat lists every detail Atlas may "
                "give, and every offer (a refund, a credit, a cancellation) gets its own card "
                "- nothing is accepted without it. Identity checks and \"are you a bot?\" are "
                "handed to you. The company's words are outside text.")


#: jarvis_chatbot_api's own notes: no_key_words(), CANNOT_READ and
#: no_limit_words() (a key but no monthly money limit yet: not used until
#: one is set - the owner's decision of 2026-09-28).
_NO_KEY = re.compile(r"^No .+ API key\b")
_NO_STORE = re.compile(r"^Atlas cannot read Windows Credential Manager\b")
_NO_LIMIT = re.compile(r"^No monthly money limit is set for\b")


def _chatbot_api(ctx: Ctx) -> dict:
    """Chatbot conversations through an official API with a key
    (jarvis_chatbot_api.py, the owner's decision of 2026-09-28): one named
    way out per service - each service's host is listed once its key is
    saved. Whether a key is saved is yes or no; the key is never read here
    beyond that."""
    name = "Chatbot conversations with a key (API)"
    st = ctx.chatbot if ctx.chatbot is not None else _chatbot_status()
    bots = [b for b in st.get("chatbots") or [] if b.get("built")
            and str(b.get("kind") or "") == "api"]
    if st.get("missing") or not bots:
        return _row("chatbot_api", name, "not_set_up", "", ASK_NA,
                    "Not set up: this PC's Atlas has no chatbot API adapters yet.")
    tier = "ask"
    try:
        tier = str(ctx.tier("chatbot_session"))
    except Exception:
        pass
    if tier == "never":
        return _row("chatbot_api", name, "blocked", "", ASK_NEVER,
                    "Your settings say never, so Atlas never talks to a chatbot for you.")
    ready = [b for b in bots if b.get("ready")]
    if not ready:
        # Say the TRUE reason: "no key" only for the services whose own
        # note says so. A bad model line under [chatbot], or a Credential
        # Manager (the Windows password store) that cannot be read, is
        # named in that service's own words (jarvis_chatbot_api.ready_for).
        def names(group):
            return _join([str(b.get("name") or b.get("id")) for b in group])
        notes = [(b, str(b.get("note") or "").strip()) for b in bots]
        no_key = [b for b, n in notes if _NO_KEY.match(n)]
        no_store = [b for b, n in notes if _NO_STORE.match(n)]
        no_limit = [b for b, n in notes if _NO_LIMIT.match(n)]
        parts = [n for b, n in notes
                 if b not in no_key and b not in no_store and b not in no_limit and n]
        if no_store:
            parts.append("Atlas cannot read Windows Credential Manager (the Windows password "
                         "store) on this computer, where the key for " + names(no_store)
                         + " would be kept.")
        if no_limit:
            parts.append(("no monthly money limit" if not parts else "No monthly money limit")
                         + " is set on this PC for " + names(no_limit) + ", so Atlas does not "
                         "use it yet. A limit comes first, and is set on the PC only.")
        if no_key:
            parts.append(("no key" if not parts else "No key") + " is saved on this PC for "
                         + names(no_key) + ". Keys are added on the PC only.")
        return _row("chatbot_api", name, "not_set_up", "", ASK_NA,
                    "Not set up: " + " ".join(parts))
    ready_names = _join([str(b.get("name") or b.get("id")) for b in ready])
    if not st.get("routed"):
        return _row("chatbot_api", name, "off", "", ASK_NA,
                    "A key is saved on this PC for " + ready_names + ", but neither app "
                    "can start a conversation yet - that comes in a later step.")
    return _row("chatbot_api", name, "on", _join([str(b.get("host") or "") for b in ready]),
                ASK_EVERY,
                "Holds a conversation with an AI chatbot through its official API, with the "
                "key saved on this PC, sent only to that service: one approval card per "
                "conversation shows the service, the model, the goal word for word and the "
                "most messages and minutes, and about how much of the monthly money limit is "
                "left. Each message costs a little on that account; Atlas stops using a "
                "service when the monthly limit you set on the PC is reached (an estimate from "
                "a price list you can correct there), and asks each service it can to keep "
                "every answer short enough to stay within it. Nothing private is sent, and "
                "what the chatbot says is outside text.")


def _sky_weather(ctx: Ctx) -> dict:
    """The weather behind the animal faces (jarvis_sky.py, 2026-09-28): off
    by default; from the owner's own Home Assistant, or from Open-Meteo on
    the internet - the one choice that is a new way out (ARCHITECTURE
    section 4). Its settings file only: nothing is read or woken here."""
    name = "Weather behind the face"
    try:
        import jarvis_sky as SKY
        s = SKY.load()
    except Exception:
        return _row("sky_weather", name, "off", "", ASK_NA,
                    "Off: the sky settings are not on this PC.")
    if s["weather"] == "open_meteo":
        return _row("sky_weather", name, "on", SKY.OPEN_METEO_HOST,
                    "Asked once, when you switched it on",
                    "Sends only your rough position (about 11 km) to Open-Meteo, about every "
                    "20 minutes while a face is showing, and draws rain, snow or wind behind "
                    "the face. Nothing else is sent.")
    if s["weather"] == "home_assistant":
        url = ctx.env("JARVIS_HOME_URL")
        return _row("sky_weather", name, "on" if url else "not_set_up",
                    where_words(host_of(url)), ASK_NA,
                    "Reads the weather device your Home Assistant already has, on your home "
                    "network, and draws it behind the face." if url else
                    "Chosen, but Home Assistant is not set up on this PC, so no weather is "
                    "drawn.")
    return _row("sky_weather", name, "off", "", ASK_NA,
                "Off: no weather is drawn behind the face. The sun and moon never go "
                "online - they are worked out on your own devices.")


def _quiz_cloud_ready() -> Optional[bool]:
    """Is jarvis_quiz_cloud here, and is a cloud service set up for it (a key
    saved on this PC AND a monthly limit)? None = the module itself is not on
    this PC. Opens no connection."""
    try:
        import jarvis_quiz_cloud as QC
    except Exception:
        return None
    try:
        return bool(QC.status()[1].get("ready"))
    except Exception:
        return False


def _quiz_cloud(ctx: Ctx) -> dict:
    """"Grade this better" on a quiz (jarvis_quiz_cloud.py, the owner's decision of
    2026-09-30): ONE approval card per request lists exactly what would leave
    this PC; the quiz is then sent to the cheapest cloud service the chatbot
    driver has set up. Never for a private quiz or after a crisis answer."""
    name = "Quiz grading in the cloud"
    ready = ctx.quiz_cloud.get("ready") if ctx.quiz_cloud is not None else _quiz_cloud_ready()
    if ready is None:
        return _row("quiz_cloud", name, "not_set_up", "", ASK_NA,
                    "Not set up: this PC's Atlas does not have \"Grade this better\" yet - "
                    "run apply-patches.ps1.")
    tier = "ask"
    try:
        tier = str(ctx.tier("quiz_cloud_grade"))
    except Exception:
        pass
    if tier == "never":
        return _row("quiz_cloud", name, "blocked", "", ASK_NEVER,
                    "Your settings say never, so a quiz is never sent to a cloud service.")
    if not ready:
        return _row("quiz_cloud", name, "not_set_up", "", ASK_NA,
                    "Not set up: no cloud service has a saved key AND a monthly money limit on "
                    "this PC yet. See the chatbot API lines on the AI chatbots row.")
    return _row("quiz_cloud", name, "on", "your chosen AI service", ASK_EVERY,
                "Sends one quiz you have answered - the questions, your answers and the "
                "passages, shown word for word on the card - to the cheapest AI service you "
                "have set up, to be marked better. One card per request. Never for a quiz "
                "about money, health or anything private, and never after a crisis message. "
                "It costs a little, within your monthly limit.")


def _read_web_page(ctx: Ctx) -> dict:
    """"Read one web page out loud" (jarvis_readpage.py, the owner's request of
    2026-10-05; JARVIS-API section 115): ONE approval card per address, then ONE
    plain GET of that one page and its words read back as outside text. A way
    out of this PC (ARCHITECTURE section 4), so it has its row."""
    return _tool_row(
        "read_web_page", "Read one web page out loud", "read_web_page", ctx,
        configured=True,
        where="the one address the card shows",
        on_line=("Fetches the one address the card shows, once, and reads its words back as "
                 "outside text. Only the address is sent - no memory, no email, no files go "
                 "with it - and it never follows a link on the page or fetches a second one."),
        # Off because the model is not offered it yet: the owner's own one-line
        # step, said in the same words every other tool off for that reason uses
        # (the settings file only - it is a way out, so no app can switch it on).
        not_set_up=_off_line("read_web_page"), off_line=_off_line("read_web_page"))


def _read_web_pages(ctx: Ctx) -> dict:
    """"Read these few pages" (jarvis_readpages.py, 2026-12-02): up to three
    addresses a web search found, behind ONE approval card that lists them all,
    then one plain GET each, read back as outside text."""
    return _tool_row(
        "read_web_pages", "Read up to three web pages", "read_web_pages", ctx,
        configured=True,
        where="the addresses the card lists",
        on_line=("Fetches only the addresses the one card lists, once each, and reads their "
                 "words back as outside text. Only the addresses are sent - no memory, no "
                 "email, no files go with them - and it never follows a link on a page."),
        not_set_up=_off_line("read_web_pages"), off_line=_off_line("read_web_pages"))


def _web_archive(ctx: Ctx) -> dict:
    """"Look up old pages in the web archive" (jarvis_webarchive.py): ONE card
    per lookup, then archive.org is told that one address."""
    return _tool_row(
        "web_archive", "Look up old pages in the web archive", "web_archive", ctx,
        configured=True,
        where="archive.org, with the one address the card shows",
        on_line=("Tells the Internet Archive the one address the card shows and reads its "
                 "saved copy back as outside text. Private network addresses and ones "
                 "carrying a key are never sent. It never follows a link on the page."),
        not_set_up=_off_line("web_archive"), off_line=_off_line("web_archive"))


#: Every way Atlas can reach something outside itself, in the order both
#: apps show them. A new way out is ONE entry here.
KINDS = (
    ("cloud_model", _cloud_model),
    ("web_search", _web_search),
    ("read_web_page", _read_web_page),
    ("read_web_pages", _read_web_pages),
    ("web_archive", _web_archive),
    ("calendar", _calendar),
    ("email_read", _email_read),
    ("email_send", _email_send),
    ("email_tidy", _email_tidy),
    ("home_read", _home_read),
    ("home_control", _home_control),
    ("notes_read", _notes_read),
    ("notes_write", _notes_write),
    ("github", _github),
    ("youtube", _youtube),
    ("quiz_cloud", _quiz_cloud),
    ("phone_push", _phone_push),
    ("computer", _computer),
    ("browser", _browser),
    ("chatbot", _chatbot),
    ("chatbot_api", _chatbot_api),
    ("support_chat", _support_chat),
    ("phone_control", _phone),
    ("call_recording", _call_recording),
    ("shell", _shell),
    ("plugins", _plugins),
    ("skill_import", _skill_import),
    ("second_card", _second_card),
    ("big_model", _big_model),
    ("screen_picture", _screen_picture),
    ("sky_weather", _sky_weather),
)


# --------------------------------------------------------------------------
#   "What can go out" (the owner, 2026-12-30: "Is atlas transparent where
#   data goes for what tools and for what purposes?")
#
#   FIXED text, not read from settings: what each way out sends, why, whether
#   it asks, and what Offline mode and Lockdown do to it, checked against the
#   code on OUTBOUND_CHECKED. The rows above say which are on. A change to
#   what a feature sends changes its line here.
# --------------------------------------------------------------------------

OUTBOUND_TITLE = "What can go out"
OUTBOUND_CHECKED = "30 December 2026"
OUTBOUND_DETAIL = ("Each way something can leave your PC or phone: what is sent, why, whether "
                   "Atlas asks first, and what stops it. Checked against Atlas's code on "
                   + OUTBOUND_CHECKED + ". It does not change with your settings.")
OUTBOUND_NOTES = (
    "Atlas keeps no list of the exact words it sent, apart from chatbot conversations in History.",
    "Every OpenRouter request (chat, Live, chatbot conversations, the phone's free cloud) asks "
    "it to use only companies that keep nothing. When it has none for a model it refuses, so "
    "some free models may not work. What the other companies keep is up to their own terms.",
    "\"What left this PC\" shows the time, feature, website and size. It misses web searches "
    "through SearXNG, chatbot website windows, Atlas's own browser, commands, plug-ins, code "
    "pushes and model downloads. Switching the \"answer style\" plug-in off stops it recording.",
    "Every website also sees your internet address. What Windows, Android, Ollama, Docker, "
    "SearXNG and each company do by themselves is not covered here.",
)
OUTBOUND_LABELS = (("to", "Goes to"), ("sends", "Sends"), ("why", "Why"), ("asks", "Asks first"),
                   ("offline", "Offline mode"), ("lockdown", "Lockdown"))


def _lockdown_fix_installed() -> bool:
    """True once the Lockdown fixes for the GitHub library search, watches, flight
    prices, privacy removal and the email watch are on this PC, so their lines
    say what is true here."""
    try:
        import jarvis_asks_first
        return "github_search_run" in jarvis_asks_first.LOCKDOWN_ACTIONS
    except Exception:                                       # noqa: BLE001
        return False


def _f(name, to, sends, why, asks, offline="Stops it", lockdown="Stops it") -> dict:
    return {"name": name, "to": to, "sends": sends, "why": why, "asks": asks,
            "offline": offline, "lockdown": lockdown}


def outbound_groups() -> list:
    fixed = _lockdown_fix_installed()

    def lk(after: str, now: str) -> str:
        return after if fixed else now

    return [
        {"title": "Can happen as Atlas is shipped", "rows": [
            _f("Web search in chat",
               "SearXNG on this PC, which passes the words to search engines, or the search "
               "service you chose",
               "Search words Atlas writes; your town for \"near me\"", "To answer with current facts",
               "No for an ordinary question. Yes if private things could slip in, or you chose "
               "to be asked every time", "Stops it", "Asks"),
            _f("Opening the top 2 search results", "Those websites", "The page address",
               "Better answers", "No"),
            _f("\"Find me an app\"", "Your search service", "What you said the app should do "
               "(3 searches)", "To find apps", "A card every time, showing the words",
               "Stops it", "Asks"),
            _f("Parking prices", "OpenStreetMap and Seattle's map service",
               "The place you typed", "To answer the question", "No"),
            _f("Wi-Fi test", "Microsoft's connection-test page", "Nothing of yours",
               "To notice broken Wi-Fi", "No"),
            _f("Update and new-model checks", "GitHub, Hugging Face, Ollama",
               "Nothing of yours", "To tell you about new versions",
               "No for app updates (there is a switch); the model check is your press",
               "Stops them", "Does NOT stop them"),
            _f("First download of a missing memory-search or voice-check model", "Hugging Face",
               "The model's name", "A one-time download", "No", "Stops it", "Stops it"),
            _f("Installing an Atlas update", "GitHub, sometimes PyPI", "Nothing of yours",
               "To update", "Your press", "Does NOT stop it once an update was found",
               "Does NOT stop it"),
        ]},
        {"title": "Cloud AI (off until you set it up)", "rows": [
            _f("One chat question to a cloud model", "The company you chose",
               "Your newest question and a fixed instruction. No history, memory, files or "
               "pictures", "For an answer the PC model cannot give",
               "Yes, every time, showing the question (the card does not name the "
               "company)"),
            _f("Chatbot conversation (by key, your ChatGPT plan, or its website)",
               "That company",
               "Your goal, Atlas's follow-ups and that conversation", "To talk to it for you",
               "One card for the whole conversation"),
            _f("Atlas Live's cloud brain", "Groq or OpenRouter",
               "Your spoken question as text, and results of web, sums, timers and reminders. "
               "Email and file results only if you turn that on", "To answer in Live",
               "Yes, every time. Email or file results: a second card for each result"),
            _f("Grade this better, cloud code review, mini agents' cloud help",
               "The named company", "The quiz answers, the code change or that piece of the job",
               "A second opinion", "A card every time, with the words"),
        ]},
        {"title": "Your accounts (off until you set them up)", "rows": [
            _f("Reading email", "Your mail server", "Your sign-in and searches",
               "To read and watch your mail", "No for reading; one card for each watch",
               "Stops it", "Asks or stops"),
            _f("Sending or tidying email", "Your mail server", "The message, or which mails move",
               "Because you asked", "A card every time", "Stops it", "Asks"),
            _f("Calendar by private link or CalDAV", "Your calendar server",
               "Your sign-in or secret link, dates", "To read your calendar", "No", "Stops it", "Asks"),
            _f("Google Calendar and Tasks, reading", "Google", "Your access key, dates",
               "To read your day", "No", "Stops it", "Stops it"),
            _f("Google Calendar and Tasks, changing", "Google", "Title, time, place, notes",
               "Because you asked", "A card every time", "Stops it",
               "Asks to add. Changing or ticking off needs a read, which it stops"),
            _f("Checking an account works", "That service", "That account's own key",
               "You asked", "No", "Stops it", "Does NOT stop it"),
            _f("GitHub, reading (a plain question works even with GitHub tools off)", "GitHub",
               "Your GitHub key and project name", "To answer", "No", "Stops it", "Asks"),
            _f("GitHub library search", "GitHub", "A few words about the idea, and your key",
               "To find code", "No", "Stops it", lk("Asks", "Does NOT stop it")),
            _f("GitHub, changing things", "GitHub", "The text or code, in your name",
               "Because you asked",
               "A card every time, except shortcuts you switch on", "Stops it",
               "Asks; shortcuts stop"),
            _f("GitHub watches and the pull request worker", "GitHub",
               "Your key, project and topic words", "To tell you what changed",
               "One card, then by themselves", "Stops it",
               lk("Stops them", "Stops merging, not reading")),
            _f("Slack message", "Slack", "The message", "Because you asked",
               "A card every time", "Stops it", "Asks"),
            _f("Privacy removal", "Data brokers, through Gmail",
               "Your name, home address, phone and email", "To ask for removal",
               "One card for each batch", "Stops it",
               lk("Asks or stops", "Asks; reading replies is NOT stopped")),
            _f("Smart home", "Your own Home Assistant (home network)", "Device and command",
               "To run your home", "Reading no; changing yes", "Allowed (home network)", "Asks"),
            _f("Phone \"doorbell\" for cards", "A server you choose", "A fixed line, never the "
               "details", "So your phone knows a card waits", "No, once set up",
               "Stops it unless the server is private"),
        ]},
        {"title": "Web pages, watches and downloads (when you ask or switch on)", "rows": [
            _f("Reading a web page, old page or YouTube captions", "That site, archive.org or "
               "YouTube", "The address", "To read it", "A card each", "Stops it", "Asks"),
            _f("Research: deep, overnight, mini agents", "Your search service, then pages",
               "Search words, then page addresses", "To research for you",
               "One or two cards, then it runs by itself"),
            _f("News, \"tell me when\" and price watches", "Sites you added, your search service",
               "The address or product words, again and again", "To watch for you",
               "One card for each, then none"),
            _f("Flight prices", "Google Flights (looks like an ordinary Chrome browser)",
               "Route, dates, cabin", "To check fares", "One card to switch on", "Stops it",
               lk("Stops it", "Does NOT stop it")),
            _f("Weather behind the face", "Open-Meteo or your Home Assistant",
               "Location rounded to about 11 km", "To draw the weather", "One card for Open-Meteo"),
            _f("Downloading a model, skill or tool update", "Ollama, Hugging Face, ClawHub, "
               "GitHub, PyPI, crates.io", "The name", "Because you asked",
               "A card (tool update checks only the first time)", "Stops or pauses it", "Asks"),
            _f("Building an Android app", "Gradle, Google and Maven",
               "Nothing of yours is meant to go, but it runs other people's build code",
               "To build it", "A card each", "Does NOT stop it", "Asks"),
        ]},
        {"title": "Programs Atlas can drive (off as shipped; anything could leave)", "rows": [
            _f("Atlas's browser and support chats", "The websites on the card",
               "What is typed into them", "Because you asked",
               "A card with the steps; another before a form or offer", "Stops it", "Asks"),
            _f("A command on this PC", "Wherever the command goes", "Anything it does",
               "Because you asked", "A card every time, showing it",
               "Stops only simple commands", "Asks"),
            _f("Plug-in programs", "Whatever the program decides", "Whatever it decides",
               "What you added it for", "A card to add one and for each use",
               "Refuses new uses", "Asks"),
            _f("Extra backup places", "A cloud folder, USB stick or second PC",
               "One encrypted file", "To keep a copy", "One card for each place, then daily",
               "Does NOT stop it", "Does NOT stop it"),
            _f("Links and music in your own apps", "Your browser or player",
               "The address or search words", "Because you asked",
               "Your tap or sentence; queued music opens by itself",
               "Does NOT stop it", "Does NOT stop it"),
        ]},
        {"title": "Your phone", "rows": [
            _f("Everyday use", "Your own PC, over Tailscale, Meshnet or your home network",
               "Chat, voice clips, photos and files you send", "To work with your PC", "-",
               "-", "-"),
            _f("Free cloud when the PC is off (off as shipped)",
               "Groq, then Cerebras, then OpenRouter: up to three on one yes",
               "Your question, up to 2,000 characters; the card shows every word sent and names "
               "every company that may get it. \"Cloud first\" also sends this chat's earlier "
               "cloud messages", "To answer without the PC",
               "A card for each question, or a 2-hour yes. On \"Just this phone\" with \"Cloud "
               "first\", no card", "Phone Offline stops it", "As last heard from the PC"),
            _f("Model and app update downloads", "Hugging Face, GitHub, or a link you paste",
               "The address", "To get them", "Your tap (the update check is automatic)",
               "Phone Offline stops it", "Does NOT stop it"),
            _f("Text messages", "Your mobile network", "The words and number",
               "Because you asked", "A card on the PC", "Does NOT stop it",
               "Asks"),
            _f("Sharing and opening other apps", "The app you pick",
               "What you share or search", "Because you asked", "Your tap or sentence",
               "Does NOT stop it", "Does NOT stop it"),
        ]},
    ]


def outbound_view() -> dict:
    return {"title": OUTBOUND_TITLE, "detail": OUTBOUND_DETAIL,
            "labels": {k: v for k, v in OUTBOUND_LABELS},
            "notes": list(OUTBOUND_NOTES), "groups": outbound_groups()}


def tools_offered(ctx: Ctx) -> list:
    """[{"id", "name"}] - the tools the model is offered, in TOOLS order."""
    ag = _agent()
    enabled = set(ctx.enabled)
    try:
        names = ag.offered_tools(enabled - {"browser_control"}) if ag is not None \
            else sorted(enabled)
    except Exception:
        names = sorted(enabled)
    names = list(names)
    browser = _browser(ctx)
    if browser["state"] == "on":
        names.append("browser_control")
    return [{"id": n, "name": TOOL_NAMES.get(n, n)} for n in names]


def view(ctx: Optional[Ctx] = None) -> dict:
    """GET /api/reach. Never raises: a row that cannot be read says so."""
    ctx = ctx or Ctx()
    rows = []
    for id_, fn in KINDS:
        try:
            r = fn(ctx)
        except Exception as exc:
            r = _row(id_, id_.replace("_", " ").capitalize(), "off", "", ASK_NA,
                     f"Could not be read ({type(exc).__name__}).")
        rows.append(r)
    try:
        tools = tools_offered(ctx)
    except Exception:
        tools = []
    return {"available": True, "title": TITLE, "detail": DETAIL, "rows": rows,
            "enforcement": _enforcement(ctx),
            "tools": tools, "tools_title": TOOLS_TITLE,
            "tools_none": TOOLS_NONE, "everything_else": EVERYTHING_ELSE,
            "where_label": WHERE_LABEL, "asks_label": ASKS_LABEL,
            "outbound": outbound_view(),
            "on": sum(1 for r in rows if r["on"]),
            "written_by": "code"}


def handle_get() -> tuple:
    return 200, view()


def sentence(v: Optional[dict] = None) -> str:
    """The same list, as a short answer for "what can you reach?"
    (jarvis_quick.py). Host names only - no account names.

    THE TOOL BLOCK IS PART OF THE ANSWER (2026-11-04). `view()` has always held
    "Tools the AI model is offered"; the spoken answer dropped it, so the one
    place that knows which tools are on could not be asked about them. The same
    block is now said here, from the SAME `v["tools"]` rows `view()` built - so
    the API and the spoken form cannot disagree, and both come from
    `_tools_enabled()`, the read the turn itself makes.
    """
    v = v or view()
    on, off = [], []
    for r in v["rows"]:
        if r["on"]:
            where = r["where"].split(" (as ")[0]
            asks_ = r["asks"]
            bit = r["name"]
            if where:
                bit += f": {where}"
            if asks_.startswith("Yes"):
                bit += ", asking you first every time"
            elif asks_.startswith("Only when"):
                bit += ", asking first when private things could slip in"
            elif asks_.startswith("No - but yes after"):
                bit += ", asking first after outside text"
            on.append(bit)
        else:
            off.append(r["name"])
    head = ("Right now Atlas can reach: " + "; ".join(on) + "." if on else
            "Right now Atlas reaches nothing outside this PC.")
    tail = (" Off or not set up: " + ", ".join(off) + ".") if off else ""
    tools = [str(t.get("name") or t.get("id") or "")
             for t in (v.get("tools") or ()) if isinstance(t, dict)]
    if tools:
        tool_bit = (" " + TOOLS_TITLE + f" ({len(tools)}): " + "; ".join(tools) + ".")
    else:
        tool_bit = " " + TOOLS_NONE
    return (head + tail + tool_bit + " " + EVERYTHING_ELSE + " This list is written by the PC from "
            "its settings, not by the AI model - the full list is in Settings, "
            "\"What Atlas can reach\" (Brain on the phone).")
