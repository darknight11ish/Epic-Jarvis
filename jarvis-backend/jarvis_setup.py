"""jarvis_setup.py - the setup questionnaire: a guided path through settings
that already exist.

NEW MODULE, shipped whole (no patch of its own). `setup.patch` adds ONE route
install block to `jarvis_hud.py`, the same shape as `tutorials.patch`:

    GET  /api/setup          the questions, the current values and last answers
    POST /api/setup/plan     {"answers": {...}}          -> what WOULD change
    POST /api/setup/apply    {"answers": {...}, "confirm": true} -> what changed
    POST /api/setup/progress where the owner is in the card (desktop only)

WAVE B, "Personalize Atlas" (2026-11-03). The questionnaire is now 25
questions in seven sections (`QUIZ_VERSION` 2), every one still mapping to a
setter that already exists - no quiz-only setting, and no new gate action or
tier. `state()` is versioned (`completed_version`, `runs`, `dismissed_at`) and
`POST /api/setup/progress` records where the owner is in the card. That route
is CARDLESS and GATELESS by design: it stores the owner's own Option ids and
the section/question they are on, so it calls no setter, raises no card, does
not read the taint latch, and can never apply anything. `apply()` still merges
its answers into the saved ones, so a retake of one question no longer wipes
the answers it did not ask about; it marks the set finished only when every
question has an answer (DEF-043, 2026-11-04).

WHAT THIS IS, AND THE ONE THING IT MUST NEVER BECOME. The owner asked for a
first-run questionnaire (their words, 2026-10-20): "there should be a setup
questionnaire when someone first starts jarvis (or can be filled out again) if
they want jarvis to act a different way overall ... a series of questions with
multiple choices and jarvis sets the settings with a summary for the user at
the end ... that the user can choose to accept afterwards". The design is
`.dsh-scratch/DESIGN-SETUP-QUESTIONNAIRE-2026-10-20.md`.

This module is a GUIDE, not a second settings system. Every option maps to a
function in `jarvis_settings_registry.py` (or, for the "how careful" bundle,
`jarvis_asks_first.py`), and those functions call the EXACT function the
matching Settings control calls - the same tier check, the same approval card,
the same PC-only refusal, the same words. Nothing here writes a settings file
directly, invents a gate action or tier, approves anything, clears a latch,
switches a model, or applies a preset. The preset answer is a RECOMMENDATION
only: applying a preset is the existing `POST /api/work/apply` route and its
own ONE `switch_model` card, and this module never calls it.

THE RULES, kept by construction:

* `plan()` is READ-ONLY. It reads current values and returns what would
  change; it writes nothing and raises no card.
* `apply()` refuses unless `confirm is True`. It then calls the existing
  setters in a fixed, safest-first order, ONE AT A TIME. A loosening setting
  still raises its OWN existing card; a carded change is awaited so a second
  card is never on screen at the same time (no combined/bulk card, ever).
  A denied or missing setting never aborts the rest, and the per-setting
  outcome says exactly what happened in plain words.
* `apply()` ALSO refuses, before any setter runs, when the approval gate says
  outside text may be steering this turn (`jarvis_gate.taint_active()`, the
  same latch every other change refuses under). It fails CLOSED: a gate that
  cannot be asked means "tainted", never "go ahead".
* PC-only settings stay PC-only. The answers that can only be changed on this
  PC (loosening "what asks first", offering a reading tool, the face's sky
  switch) are marked `pc_only` in the plan; a request from another device
  whose answers touch one of them is refused WHOLE, before any setter runs.
  A local apply still goes through the existing setter, so the card and the
  Windows Hello check those settings require are untouched by this module.
* `GET /api/setup` is read-only settings metadata: question text and current
  values (booleans, words, a provider name, an animal-switch list). It reads
  no folder, no account and no lock/hide list, so it cannot expose one; the
  suite pins that no answer value is a path or an account identifier.
* `effect` is "card" exactly where the existing setter would ask. It is read
  from the same machinery the setters use: the action's tier in
  `jarvis-framework.toml` (`jarvis_framework.action_tier`, read-only) and the
  module's own direction rule (e.g. web search ON is one card, OFF is
  instant). If the tier is not "ask" the setter itself refuses (503); plan
  reports that as skipped, never as a change that will happen.

STORAGE. Only the owner's own answers and a completed timestamp, in
`<CONFIG_DIR>/setup.json` (the folder `jarvis_framework.CONFIG_DIR` names -
never the owner's toml, which no route may write). No chat, no facts, no
voice, no files. `jarvis_data_health.py` already parses every `*.json` in that
folder, so a damaged file is reported there; this repository has no
"delete my data" path that removes CONFIG_DIR files to add it to (searched
2026-10-19 - the closest, `jarvis_forget_range.py`, deletes facts/chats and
never settings files).

WHAT IS NOT HERE, on purpose: the desktop Settings page and the phone screens
(S2/S3), the first-run offer, and any UI. `state()` is what they will read.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Callable, Optional

try:  # the framework module, when it is there (the real backend, not a suite)
    import jarvis_framework as fw
except Exception:  # pragma: no cover - a suite sets the environment instead
    fw = None

#: The routes `install()` answers. Everything else goes to the server's own
#: handler untouched, so this module stands in front of nothing else.
PATH = "/api/setup"
PLAN_PATH = "/api/setup/plan"
APPLY_PATH = "/api/setup/apply"
PROGRESS_PATH = "/api/setup/progress"

ANSWERS_NAME = "setup.json"
ROUTES_GET = (PATH,)
ROUTES_POST = (PLAN_PATH, APPLY_PATH, PROGRESS_PATH)

#: The QUESTION-SET version (2026-11-03, Wave B). It is bumped ONLY when a
#: question is added, removed, or reworded in a way that changes what an answer
#: means - never for a cosmetic edit. `state()` reports it as `version`; the
#: file records `completed_version`, and the first launch after a bump offers
#: the quiz once more (`completed_version < version`), with the old answers
#: still pre-filled. Version 1 was the original fourteen questions; version 2 is
#: the 25-question "Personalize Atlas" set. Version 3 (2026-12-31) adds the
#: usage history choice, so an owner who finished version 2 is told once.
QUIZ_VERSION = 3

#: The FILE's own schema version (`setup.json`'s `version` key), not the
#: question set's. 1 is the old three-key file; 2 adds `completed_version`,
#: `runs`, `dismissed_at` and `in_progress`. They are equal today because both
#: changed in the same wave, and they are kept apart because they answer
#: different questions: one is "which questions", the other "which shape".
SCHEMA_VERSION = 2

#: How long `apply()` waits for ONE raised card before it moves on. The gate's
#: own card timeout is 900 s; this is the questionnaire's patience, not a
#: refusal - a card still waiting when it runs out is left on screen and the
#: outcome says so. Tests inject their own waiter; the environment variable is
#: for a local rehearsal, never set on the owner's PC by anything here.
CARD_WAIT_S = 300.0
CARD_WAIT_ENV = "JARVIS_SETUP_CARD_WAIT_S"
CARD_POLL_S = 0.25

_WRITE_LOCK = threading.Lock()


class Unavailable(Exception):
    """A module this PC does not have - answered in words, never a traceback."""


#: Refusals added 2026-10-20 (the Gemini high-impact audit, Area 1B). Both are
#: plain sentences and neither invents a gate action, a latch or a card.
TAINTED_APPLY = ("Atlas read something from outside that may be trying to take "
                 "over, so settings cannot be changed right now. Nothing was "
                 "changed and no card was raised.")
PC_ONLY_APPLY = ("One or more of these answers can only be changed on the PC "
                 "itself, so nothing was changed. Open Atlas on the PC and run "
                 "the questionnaire there.")
#: Wave B (2026-11-03). Where the owner is in the card is the card's own state,
#: so it is recorded on the PC alone - the same desktop-only rule `apply()`
#: enforces, and the reason the phone reads this state but never writes it.
PC_ONLY_PROGRESS = ("Where you are in the questionnaire can only be recorded on "
                    "the PC itself, so nothing was recorded. Open Atlas on the "
                    "PC and carry on there.")


def _tainted() -> bool:
    """True when outside text may be steering this turn. Fails CLOSED.

    `jarvis_gate.taint_active()` is the project's one latch for this; this module
    only READS it (no latch_taint, no clear_taint, no card). A backend that
    cannot be asked is treated as tainted.
    """
    try:
        import jarvis_gate
        return bool(jarvis_gate.taint_active())
    except Exception:
        return True


def _from_this_pc(peer, local) -> bool:
    """Is this request from this PC? Fails CLOSED: no helper, no answer."""
    try:
        import jarvis_owner_check
        return bool(jarvis_owner_check.from_this_pc(peer, local))
    except Exception:
        return False


def _here(peer, local) -> bool:
    """The request's own placement. `peer is None and local is None` is the
    project's documented in-process convention (a direct call, no request), and
    is this PC; EVERYTHING else goes through the one owner check, fail closed."""
    if peer is None and local is None:
        return True
    return _from_this_pc(peer, local)


def _pc_only_change(ch: dict) -> bool:
    """True for the answers Settings itself only lets the PC change.

    Loosening "what asks first" and offering a reading tool are in
    `jarvis_owner_check.PC_ONLY_ACTIONS` (one card approved on the PC, with
    Windows Hello); the face's sky switch is the desktop's own visual, and the
    small-approval fingerprint's loosening (2026-11-03) is this PC's own check.
    Since the owner's ruling of 2026-12-13 the setters themselves let a phone
    ASK for these loosenings one at a time, each through its own card that
    needs the phone's fingerprint or PIN. The setup plan still keeps them for
    the PC, so one plan applied from a phone never raises several loosening
    cards at once; it lets a remote apply be refused whole before anything runs.
    """
    kind = str(ch.get("kind") or "")
    if kind == "asks_first":
        return ch.get("ask") is False            # loosening is PC-only
    if kind == "reading_tool":
        return bool(ch.get("to"))                # offering the tool is PC-only
    if kind == "sky_show":
        return True                              # the PC face's own sky
    if kind == "choice":
        # The fingerprint on small approvals is turned OFF from the setup plan
        # on this PC only (a phone may ask for it on its own, one card,
        # set_small_approvals, 2026-12-13). Turning it back on asks for more,
        # which any device may do. The loosening is the row's False value; the
        # question names it with the option id "skip".
        return (str(ch.get("setting")) == "small_approvals"
                and (ch.get("to") is False or str(ch.get("to")) == "skip"))
    return False


# ---------------------------------------------------------------------------
#   The questions, in order. Pure data: no import is run at module load.
#
#   Each option carries the changes it means. A change is one of:
#     {"kind": "bool", "setting": <BoolSetting key>, "to": True|False}
#     {"kind": "manner", "to": "warm"|"plain"}
#     {"kind": "card_mode", "to": "start_short"|"always_full"}
#     {"kind": "provider", "to": <search provider id>}
#     {"kind": "asks_first", "action": <jarvis_asks_first action>, "ask": bool}
#     {"kind": "reading_tool", "tool": <reading tool action>, "to": bool}
#     {"kind": "animal", "key": <jarvis_animal switch id>, "to": bool}
#     {"kind": "sky_show", "to": True|False}
#     {"kind": "preset", "to": <jarvis_presets preset id>}   RECOMMENDATION only
#     {"kind": "choice", "setting": <CHOICE_SETTINGS key>, "to": <option id>}
#     {"kind": "number", "setting": <NUMBER_SETTINGS key>, "to": <int>}
#
#   The last two were added by Wave B (2026-11-03) so a question can reach the
#   newer registry setters without a second settings system. `choice` resolves
#   the row out of `jarvis_settings_registry.CHOICE_SETTINGS` by key and calls
#   the row's OWN setter with the row's own value (`choice_from_words`, the same
#   step jarvis_quick's write path makes); `number` does the same through
#   `NUMBER_SETTINGS`. Neither invents a route: both are the functions the
#   matching Settings control calls.
#
#   A multi question also accepts the two data-level answers "all" and "none";
#   `plan()` expands them here, so both apps get the same behaviour without
#   special-casing them.
# ---------------------------------------------------------------------------


def _b(setting: str, to: bool) -> dict:
    return {"kind": "bool", "setting": setting, "to": bool(to)}


def _choice(setting: str, to) -> dict:
    return {"kind": "choice", "setting": setting, "to": to}


def _num(setting: str, to: int) -> dict:
    return {"kind": "number", "setting": setting, "to": int(to)}


def _asks(action: str, ask: bool) -> dict:
    return {"kind": "asks_first", "action": action, "ask": bool(ask)}


def _tool(tool: str, to: bool = True) -> dict:
    return {"kind": "reading_tool", "tool": tool, "to": bool(to)}


def _animal(key: str, to: bool = True) -> dict:
    return {"kind": "animal", "key": key, "to": bool(to)}


#: The seven "what asks first" actions the carefulness answer covers. They are
#: jarvis_asks_first.LOOSE's own action names (`_ASKS_FIRST_TARGETS` in the
#: registry has the same seven), kept here as data so this module imports
#: nothing at load time.
ASKS_FIRST_ACTIONS = ("calendar_read", "email_read", "notes_search", "home_read",
                      "append_obsidian_daily", "append_logseq_journal",
                      "create_joplin_note")

#: The four reading tools an app may offer the AI model
#: (jarvis_asks_first.TOOLS_SWITCHABLE's actions).
READING_TOOLS = ("calendar_read", "email_read", "notes_search", "home_read")

#: The eight shared animal switches (jarvis_animal.SWITCHES).
ANIMAL_SWITCHES = ("still", "nods", "focus_buddy", "acks", "petting",
                   "cute_moments", "sleepy", "seasonal")

#: The work presets, by the ids `jarvis_presets.PRESETS` uses. The answer
#: to "what will you mostly use it for" only RECOMMENDS one; test_setup.py and
#: test_setup_quiz.py fail if an id here leaves the preset table. Widened from
#: five on 2026-11-03 (Wave B): the registry already lists all nine, and the
#: missing four were a real gap in the recommendation question. Widened from
#: nine on 2026-11-09, when Medical Expert was added. Reflective Coach and
#: Browser & Forms left on 2026-11-30 as copies of other presets.
PRESET_IDS = {"general": "General", "general_uncensored": "General Uncensored",
              "coding": "Coding", "medical": "Medical Expert",
              "tasks_documents": "Tasks & Documents",
              "pictures": "Pictures & Screens"}

#: Saved "what will you mostly use it for" answers whose preset was retired,
#: and the answer that recommends its replacement.
RETIRED_MAIN_USE = {"reflect": "general", "browser": "agentic",
                    "quick": "agentic", "documents": "agentic"}

#: The seven sections of the quiz, in the order the card shows them:
#: (id, title). A question's own `section` is one of these ids. The id is what
#: `GET /api/setup` hands both apps - the phone groups by it too - so it is a
#: stable word, never a label that may be reworded.
SECTIONS: tuple = (
    ("talking", "How it talks"),
    ("reading", "What it may read"),
    ("learning", "Learning & privacy"),
    ("notifications", "Notifications"),
    ("voice", "Voice & Live"),
    ("models", "Models & speed"),
    ("screen", "Screen & sound"),
)
_SECTION_IDS = frozenset(sid for sid, _title in SECTIONS)
_SECTION_TITLES = dict(SECTIONS)

#: The ten built-in personality presets, by the ids `jarvis_manner` uses, with
#: the title it gives each one. Data only: nothing is imported at module load.
#: test_setup_quiz.py pins the ids against `jarvis_manner.all_personalities()`,
#: so a preset renamed there fails at the desk rather than on the owner's screen.
PERSONALITY_IDS = ("warm_peer", "classic_butler", "tactical_ops", "dry_wit",
                   "friday_partner", "socratic_mentor", "devils_advocate",
                   "calm_stoic", "advocate", "reflect")

QUESTIONS: tuple = (
    {
        "id": "talk_style",
        "section": "talking",
        "version": 1,
        "title": "How should Atlas talk?",
        "help": ("This changes only how answers are worded. It never changes what "
                 "Atlas does or what it asks you first."),
        "multi": False,
        "options": (
            {"id": "warm", "label": "Warm and brief (default)",
             "detail": "Friendly and short, like a helpful person.",
             "changes": ({"kind": "manner", "to": "warm"},)},
            {"id": "plain", "label": "Plain",
             "detail": "Neutral and businesslike - just the answer.",
             "changes": ({"kind": "manner", "to": "plain"},)},
        ),
    },
    {
        "id": "humour",
        "section": "talking",
        "version": 1,
        "title": "Should Atlas use a little humour?",
        "help": ("Occasional light humour when it fits. Never on cards, errors, or "
                 "serious topics."),
        "multi": False,
        "options": (
            {"id": "on", "label": "Yes, a little humour",
             "changes": (_b("humor", True),)},
            {"id": "off", "label": "No, keep it plain (default)",
             "changes": (_b("humor", False),)},
        ),
    },
    {
        "id": "carefulness",
        "section": "reading",
        "version": 1,
        "title": "How careful should Atlas be before it acts?",
        "help": ("Which of your things Atlas may read, and whether it asks first. "
                 "Making it MORE careful happens at once; making it LESS careful asks "
                 "you on its own card, one for each thing."),
        "multi": False,
        "options": (
            {"id": "strict",
             "label": "Strict - ask me first for all seven",
             "detail": "Calendar, email, notes, home status, and writing to Obsidian, "
                       "Logseq and Joplin: always ask first.",
             "changes": tuple(_asks(a, True) for a in ASKS_FIRST_ACTIONS)},
            {"id": "balanced",
             "label": "Balanced - leave my current first-time choices alone",
             "detail": "The setup changes none of the \"what asks first\" rows; you "
                       "can see and change them in Settings, What asks first.",
             "changes": ()},
            {"id": "trusting",
             "label": "Trusting - go ahead without a card",
             "detail": "Atlas may read and write those seven without asking. Each one "
                       "still asks you on its own card before it changes, and it can "
                       "only be changed from the PC.",
             "changes": tuple(_asks(a, False) for a in ASKS_FIRST_ACTIONS)},
        ),
    },
    {
        "id": "learning",
        "section": "learning",
        "version": 1,
        "title": "How should Atlas learn?",
        "help": ("Facts about you and your projects are learned from YOUR own words "
                 "only. Turning learning on, or letting sensitive topics be learned "
                 "automatically, asks you on a card. Turning things off is instant."),
        "multi": False,
        "options": (
            {"id": "learn",
             "label": "Learn automatically (recommended)",
             "detail": "Facts are saved without a per-fact yes; sensitive topics still "
                       "wait for your yes.",
             "changes": (_b("background_learning", True),
                         _b("learn_sensitive_topics", False))},
            {"id": "learn_all",
             "label": "Learn automatically, including sensitive topics",
             "detail": "Health, money and private details about other people are also "
                       "saved without asking. Turning this on raises its own card.",
             "changes": (_b("background_learning", True),
                         _b("learn_sensitive_topics", True))},
            {"id": "learn_off",
             "label": "Don't learn automatically; ask me for each fact",
             "changes": (_b("background_learning", False),
                         _b("learn_sensitive_topics", False))},
        ),
    },
    {
        "id": "reading_tools",
        "section": "reading",
        "version": 1,
        "title": "Which of your things may the AI model read when you ask?",
        "help": ("These are the tools Atlas may be offered at all. Turning one on "
                 "shows its own approval card and asks for Windows Hello, on the PC; "
                 "turning one off is instant. All / None applies to the whole list."),
        "multi": True,
        "options": (
            {"id": "calendar", "label": "My calendar",
             "changes": (_tool("calendar_read"),)},
            {"id": "email", "label": "My email",
             "changes": (_tool("email_read"),)},
            {"id": "notes", "label": "My notes",
             "changes": (_tool("notes_search"),)},
            {"id": "home", "label": "Home status",
             "changes": (_tool("home_read"),)},
        ),
    },
    {
        "id": "web_search",
        "section": "reading",
        "version": 1,
        "title": "Should Atlas be able to search the web?",
        "help": ("A search still shows its exact words on a card first when private "
                 "things could slip in. Turning web search on raises its one card; "
                 "turning it off is instant."),
        "multi": False,
        "options": (
            {"id": "on", "label": "Yes, search the web when it helps",
             "changes": (_b("web_search", True),)},
            {"id": "off", "label": "No web search",
             "changes": (_b("web_search", False),)},
        ),
    },
    {
        "id": "search_asking",
        "section": "reading",
        "version": 1,
        "title": "How often should Atlas ask before a web search?",
        "help": ("By default a search asks only when it could include something "
                 "private. Asking before EVERY search is stricter and instant; turning "
                 "that back off raises a card."),
        "multi": False,
        "options": (
            {"id": "ask_every", "label": "Ask before every search (strictest)",
             "changes": (_b("ask_before_every_search", True),)},
            {"id": "ask_private", "label": "Ask only when private things could slip in (default)",
             "changes": (_b("ask_before_every_search", False),)},
        ),
    },
    {
        "id": "search_provider",
        "section": "reading",
        "version": 1,
        "title": "Which search service should Atlas use?",
        "help": ("The service only sees the words of a search Atlas decides to make. "
                 "Some need a key you add later in Settings; changing this is instant."),
        "multi": False,
        "options": (
            {"id": "searxng", "label": "SearXNG on this PC (default, no key)",
             "changes": ({"kind": "provider", "to": "searxng"},)},
            {"id": "duckduckgo", "label": "DuckDuckGo (no key)",
             "changes": ({"kind": "provider", "to": "duckduckgo"},)},
            {"id": "exa", "label": "Exa (needs a key)",
             "changes": ({"kind": "provider", "to": "exa"},)},
            {"id": "tavily", "label": "Tavily (needs a key)",
             "changes": ({"kind": "provider", "to": "tavily"},)},
            {"id": "brave", "label": "Brave Search (needs a key and a card)",
             "changes": ({"kind": "provider", "to": "brave"},)},
            {"id": "deepseek", "label": "DeepSeek web search (needs a key)",
             "changes": ({"kind": "provider", "to": "deepseek"},)},
        ),
    },
    {
        "id": "screen_pictures",
        "section": "screen",
        "version": 1,
        "title": "What may Atlas look at or draw on this PC?",
        "help": ("Each of these has its own existing card or switch. Picture mode and "
                 "the headless browser each raise their own card when turned on. All / "
                 "None applies to the whole list."),
        "multi": True,
        "options": (
            {"id": "screen_picture", "label": "Picture mode - read the words on my screen",
             "changes": (_b("screen_picture", True),)},
            {"id": "headless_browser", "label": "The headless browser (Obscura)",
             "changes": (_b("headless_browser", True),)},
            {"id": "pictures", "label": "Let me ask Atlas to make pictures",
             "changes": (_b("pictures", True),)},
            {"id": "sandbox", "label": "Data and maths sandbox (small Python runs)",
             "changes": (_b("sandbox_exec", True),)},
        ),
    },
    {
        "id": "notifications",
        "section": "notifications",
        "version": 1,
        "title": "Which notifications do you want?",
        "help": ("Each switch only changes when this PC or your phone speaks up; none "
                 "of them raises a card, and none of them is ever a way out of your "
                 "own devices. All / None applies to the whole list."),
        "multi": True,
        "options": (
            {"id": "phone", "label": "Read notifications on my phone",
             "changes": (_b("phone_notifications", True),)},
            {"id": "watch", "label": "Show notifications on my smartwatch",
             "changes": (_b("smartwatch_notifications", True),)},
            {"id": "senders", "label": "Show who new emails are from in the morning briefing",
             "changes": (_b("briefing_senders", True),)},
            {"id": "alarm", "label": "Alarm sounds",
             "changes": (_b("pc_alarm_sounds", True),)},
            {"id": "reminder", "label": "Reminder sounds",
             "changes": (_b("pc_reminder_sounds", True),)},
            {"id": "briefing", "label": "A notification when the briefing is ready",
             "changes": (_b("pc_briefing_notification", True),)},
            {"id": "handoff", "label": "\"A website needs you\" notifications",
             "changes": (_b("pc_handoff_notification", True),)},
            {"id": "quiet", "label": "Quiet hours on the PC",
             "changes": (_b("pc_quiet_hours", True),)},
        ),
    },
    {
        "id": "card_size",
        "section": "talking",
        "version": 1,
        "title": "How much of an approval card should be shown at first?",
        "help": ("This only changes how much of the card is open when it appears: the "
                 "same card, the same words underneath, the same buttons. Instant "
                 "either way."),
        "multi": False,
        "options": (
            {"id": "short", "label": "Start short, with \"Explain more\" (default)",
             "changes": ({"kind": "card_mode", "to": "start_short"},)},
            {"id": "full", "label": "Always show the whole card",
             "changes": ({"kind": "card_mode", "to": "always_full"},)},
        ),
    },
    {
        "id": "voice",
        "section": "voice",
        "version": 1,
        "title": "Which voice options should be on?",
        "help": ("These only change how Atlas sounds. This questionnaire never starts "
                 "voice training - that stays your own step, in Settings. All / None "
                 "applies to the whole list."),
        "multi": True,
        "options": (
            {"id": "prompt_coach", "label": "Prompt coach",
             "changes": (_b("prompt_coach", True),)},
            {"id": "face_voice", "label": "Voice follows the face",
             "changes": (_b("voice_follows_face", True),)},
            {"id": "better_voice", "label": "Better voice on the second card",
             "detail": "Turning this on raises its own card, and needs a second card.",
             "changes": (_b("better_voice", True),)},
        ),
    },
    {
        "id": "animal_faces",
        "section": "screen",
        "version": 1,
        "title": "How should the animal faces behave?",
        "help": ("Small cosmetic switches, shared by the PC and the phone. None of "
                 "them raises a card. All / None applies to the whole list."),
        "multi": True,
        "options": (
            {"id": "still", "label": "Keep the animal still",
             "changes": (_animal("still"),)},
            {"id": "nods", "label": "Listening nods",
             "changes": (_animal("nods"),)},
            {"id": "focus_buddy", "label": "Focus buddy",
             "changes": (_animal("focus_buddy"),)},
            {"id": "acks", "label": "Small acknowledgements",
             "changes": (_animal("acks"),)},
            {"id": "petting", "label": "Petting",
             "changes": (_animal("petting"),)},
            {"id": "cute_moments", "label": "Cute idle moments",
             "changes": (_animal("cute_moments"),)},
            {"id": "sleepy", "label": "Doze in quiet hours",
             "changes": (_animal("sleepy"),)},
            {"id": "seasonal", "label": "Seasonal touches",
             "changes": (_animal("seasonal"),)},
            {"id": "sky", "label": "Show the sun and moon behind the face",
             "changes": ({"kind": "sky_show", "to": True},)},
        ),
    },
    {
        "id": "main_use",
        "section": "models",
        "version": 1,
        "title": "What will you mostly use Atlas for?",
        "help": ("This recommends one of the existing work presets. It changes NO "
                 "model by itself: a preset is only applied by choosing it in the "
                 "preset selector, where its own ONE card asks you."),
        "multi": False,
        "options": (
            {"id": "general", "label": "Everyday questions, writing and life admin",
             "changes": ({"kind": "preset", "to": "general"},)},
            {"id": "agentic", "label": "Tasks, documents and multi-step work",
             "changes": ({"kind": "preset", "to": "tasks_documents"},)},
            {"id": "coding", "label": "Coding and long jobs with tools",
             "changes": ({"kind": "preset", "to": "coding"},)},
            {"id": "medical", "label": "Medical and clinical reading",
             "changes": ({"kind": "preset", "to": "medical"},)},
            {"id": "uncensored", "label": "Uncensored answers",
             "changes": ({"kind": "preset", "to": "general_uncensored"},)},
            # Widened to every built-in preset on 2026-11-03: the table above
            # had five of the nine, so four real answers could not be given;
            # Medical Expert joined on 2026-11-09. Still a RECOMMENDATION only -
            # plan() reports it and never applies it.
            {"id": "pictures", "label": "Making and reading pictures",
             "changes": ({"kind": "preset", "to": "pictures"},)},
        ),
    },
    # ------------------------------------------------------------------
    #   The eleven added by Wave B (2026-11-03). Every one maps to a setter
    #   that ALREADY exists in jarvis_settings_registry.py (or jarvis_manner /
    #   jarvis_owner_check through it) - there is no quiz-only setting here.
    #   `version` 2 is what the "show only new / unanswered" filter reads: a
    #   question is new when `completed_version` is below its version, so an
    #   owner who finished the fourteen is offered exactly these eleven once.
    # ------------------------------------------------------------------
    {
        "id": "personality",
        "section": "talking",
        "version": 2,
        "title": "Which personality should Atlas have?",
        "help": ("The personality changes how Atlas words things - its tone and "
                 "character - and nothing else: not what it does, not what it asks "
                 "you first, and no approval card. It is the same choice the "
                 "Personality control in Settings makes."),
        "multi": False,
        "options": (
            {"id": "warm_peer", "label": "The Keeper",
             "detail": "Calm, warm and brief - the default.",
             "changes": (_choice("personality", "warm_peer"),)},
            {"id": "classic_butler", "label": "Classic British Butler",
             "detail": "Formal, precise and discreet.",
             "changes": (_choice("personality", "classic_butler"),)},
            {"id": "tactical_ops", "label": "Tactical Mission Control",
             "detail": "Short, clipped and operational.",
             "changes": (_choice("personality", "tactical_ops"),)},
            {"id": "dry_wit", "label": "Dry & Deadpan",
             "detail": "Understated humour, never at your expense.",
             "changes": (_choice("personality", "dry_wit"),)},
            {"id": "friday_partner", "label": "Sharp Tech Partner",
             "detail": "Direct, technical and quick to the point.",
             "changes": (_choice("personality", "friday_partner"),)},
            {"id": "socratic_mentor", "label": "Socratic Coach & Tutor",
             "detail": "Asks the next question and teaches as it goes.",
             "changes": (_choice("personality", "socratic_mentor"),)},
            {"id": "devils_advocate", "label": "No-Nonsense Critic",
             "detail": "Finds the weak spot and says so plainly.",
             "changes": (_choice("personality", "devils_advocate"),)},
            {"id": "calm_stoic", "label": "Calm & Grounded",
             "detail": "Steady and unhurried, even under pressure.",
             "changes": (_choice("personality", "calm_stoic"),)},
            {"id": "advocate", "label": "Patient Advocate",
             "detail": "Takes your side and explains the options.",
             "changes": (_choice("personality", "advocate"),)},
            {"id": "reflect", "label": "Reflective Coach",
             "detail": "Helps you think it through before deciding.",
             "changes": (_choice("personality", "reflect"),)},
        ),
    },
    {
        "id": "antislop",
        "section": "talking",
        "version": 2,
        "title": "Should Atlas avoid AI-sounding writing?",
        "help": ("The Anti-Slop filter takes out the phrases that make writing sound "
                 "machine-made. It changes only the words, so neither direction asks "
                 "on a card. \"During\" filters as Atlas writes; \"after\" audits "
                 "the answer and lists what it would change instead."),
        "multi": False,
        "options": (
            {"id": "off", "label": "No, leave the writing as it is (default)",
             "changes": (_b("antislop", False),)},
            {"id": "during", "label": "Yes, filter it as Atlas writes",
             "detail": "The filter works while the answer is written.",
             "changes": (_b("antislop", True),
                         _choice("antislop_mode", "during"))},
            {"id": "after", "label": "Yes, but only list what it would change first",
             "detail": "Atlas answers normally, then audits its own wording.",
             "changes": (_b("antislop", True),
                         _choice("antislop_mode", "after"))},
        ),
    },
    {
        "id": "lights_without_card",
        "section": "reading",
        "version": 2,
        "title": "May Atlas switch lights, plugs and fans without a card?",
        "help": ("On means a light, plug or fan in your home can be switched "
                 "without a card each time. Turning that on raises ONE approval "
                 "card first; turning it back off is instant. Nothing else in "
                 "your home changes."),
        "multi": False,
        "options": (
            {"id": "on", "label": "Yes, switch them without a card each time",
             "detail": "Turning this on raises its own card once.",
             "changes": (_b("lights_without_card", True),)},
            {"id": "off", "label": "No, ask me first every time (default)",
             "changes": (_b("lights_without_card", False),)},
        ),
    },
    {
        "id": "reworded_memories",
        "section": "learning",
        "version": 2,
        "title": "Should Atlas save a fact when it had to reword it?",
        "help": ("Facts are normally learned from your own words. With this on, "
                 "Atlas may also save a fact whose words are its own - which is "
                 "how it can keep something you implied rather than said. Off by "
                 "default; turning it on raises its own card."),
        "multi": False,
        "options": (
            {"id": "on", "label": "Yes, save a reworded fact too",
             "detail": "Turning this on raises its own card once.",
             "changes": (_b("learn_paraphrase", True),)},
            {"id": "off", "label": "No, only my own words (default)",
             "changes": (_b("learn_paraphrase", False),)},
        ),
    },
    {
        "id": "usage_history",
        "section": "learning",
        "version": 3,
        "title": "Should Atlas keep a usage history on your PC?",
        "help": ("Nothing is recorded unless you turn this on. It would keep numbers "
                 "only, never your words or audio: when each answer or voice turn "
                 "happened, which AI model answered, how long each step took, how much "
                 "text it handled, how often speech was missed and how sure Atlas was of each "
                 "answer. Nothing from private "
                 "or Incognito chats, and it stays on your PC. Turn it off or delete it "
                 "at any time under \"How Atlas is doing\" in the Brain window."),
        "multi": False,
        "options": (
            {"id": "off", "label": "No, record nothing (default)",
             "changes": (_b("usage_history", False),)},
            {"id": "on", "label": "Yes, keep the numbers on my PC",
             "detail": "Turning this on raises its own card once.",
             "changes": (_b("usage_history", True),)},
        ),
    },
    {
        "id": "chat_history",
        "section": "learning",
        "version": 2,
        "title": "Should Atlas keep your chats and voice transcripts on this PC?",
        "help": ("On keeps the conversation on this PC so Atlas can pick it up "
                 "later; it is kept encrypted. Off means nothing is written. "
                 "Turning it back on raises its own card; turning it off is "
                 "instant."),
        "multi": False,
        "options": (
            {"id": "on", "label": "Yes, keep them on this PC (default)",
             "changes": (_b("chat_history", True),)},
            {"id": "off", "label": "No, do not keep them",
             "changes": (_b("chat_history", False),)},
        ),
    },
    {
        "id": "media_index",
        "section": "learning",
        "version": 2,
        "title": "Should recordings and videos be searchable by their words?",
        "help": ("On keeps readable words from recordings and videos in the "
                 "folders you listed, so Atlas can find them later. Off stops "
                 "keeping them and is instant; turning it back on raises its own "
                 "card."),
        "multi": False,
        "options": (
            {"id": "on", "label": "Yes, make them searchable (default)",
             "changes": (_b("media_index", True),)},
            {"id": "off", "label": "No, do not keep their words",
             "changes": (_b("media_index", False),)},
        ),
    },
    {
        "id": "small_approvals",
        "section": "learning",
        "version": 2,
        "title": "Should the small approvals ask for your fingerprint too?",
        "help": ("A small read-only card - a web search, a page, the news - can be "
                 "approved by the card alone, or every card can ask for your "
                 "fingerprint as well. Turning the fingerprint on is instant; "
                 "turning it off can only be done on this PC."),
        "multi": False,
        "options": (
            {"id": "ask", "label": "Yes, ask for my fingerprint on the small cards too",
             "changes": (_choice("small_approvals", "ask"),)},
            {"id": "skip", "label": "No, the card alone is enough (default)",
             "detail": "This can only be chosen on the PC itself.",
             "changes": (_choice("small_approvals", "skip"),)},
        ),
    },
    {
        "id": "voice_speed",
        "section": "voice",
        "version": 2,
        "title": "How fast should Atlas speak?",
        "help": ("This only changes how fast spoken answers are read. It never "
                 "changes what Atlas says, and no card either way."),
        "multi": False,
        "options": (
            {"id": "slower", "label": "Slower",
             "changes": (_choice("voice_speed", "slower"),)},
            {"id": "normal", "label": "Normal (default)",
             "changes": (_choice("voice_speed", "normal"),)},
            {"id": "faster", "label": "Faster",
             "changes": (_choice("voice_speed", "faster"),)},
        ),
    },
    {
        "id": "one_moment",
        "section": "voice",
        "version": 2,
        "title": "Should Atlas say \"One moment\" while it thinks?",
        "help": ("The short spoken line before a slower answer. Off hides it "
                 "everywhere both apps speak, and no card either way."),
        "multi": False,
        "options": (
            {"id": "on", "label": "Yes, say \"One moment\" (default)",
             "changes": (_b("one_moment", True),)},
            {"id": "off", "label": "No, stay quiet while it thinks",
             "changes": (_b("one_moment", False),)},
        ),
    },
    {
        "id": "live_idle_seconds",
        "section": "voice",
        "version": 2,
        "title": "How long should Atlas Live wait before it turns itself off?",
        "help": ("How long Live keeps listening after it last hears you. This "
                 "never starts Live and never opens the microphone; no card "
                 "either way."),
        "multi": False,
        "options": (
            {"id": "60", "label": "1 minute",
             "changes": (_num("live_idle_seconds", 60),)},
            {"id": "120", "label": "2 minutes",
             "changes": (_num("live_idle_seconds", 120),)},
            {"id": "300", "label": "5 minutes",
             "changes": (_num("live_idle_seconds", 300),)},
            {"id": "600", "label": "10 minutes",
             "changes": (_num("live_idle_seconds", 600),)},
        ),
    },
    {
        "id": "bigger_model_hints",
        "section": "models",
        "version": 2,
        "title": "Should Atlas offer the bigger model when it would help?",
        "help": ("These only decide whether Atlas OFFERS a bigger model at a "
                 "moment it might help. Every offer still needs your yes, and no "
                 "model is switched by this answer. All / None applies to the "
                 "whole list."),
        "multi": True,
        "options": (
            {"id": "struggle", "label": "When I seem to be struggling",
             "changes": (_b("second_card_suggest_struggle", True),)},
            {"id": "correction", "label": "After I correct it",
             "changes": (_b("second_card_suggest_correction", True),)},
        ),
    },
)

#: question id -> question, for the plan/apply code.
_QUESTIONS_BY_ID = {q["id"]: q for q in QUESTIONS}


# ---------------------------------------------------------------------------
#   Where the answers live, and the one file they write
# ---------------------------------------------------------------------------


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


def answers_path() -> Path:
    return _config_dir() / ANSWERS_NAME


def _clean_progress(raw) -> dict:
    """`in_progress` as this module stores it, or {} when it holds nothing
    usable: `{section, question, started_at, draft_answers}`. Only a real
    question id and a real section id survive, and the draft runs through
    `_clean_answers` like every other answer - an Option id, never a value."""
    if not isinstance(raw, dict):
        return {}
    out = {}
    qid = str(raw.get("question") or "")
    if qid in _QUESTIONS_BY_ID:
        out["question"] = qid
    sid = str(raw.get("section") or "")
    if sid in _SECTION_IDS:
        out["section"] = sid
    elif out.get("question"):
        out["section"] = _QUESTIONS_BY_ID[out["question"]]["section"]
    at = raw.get("started_at")
    if isinstance(at, (int, float)) and not isinstance(at, bool):
        out["started_at"] = float(at)
    draft = raw.get("draft_answers")
    if isinstance(draft, dict):
        out["draft_answers"] = _clean_answers(draft)
    return out


def _read_saved() -> dict:
    """The whole `setup.json`, defaulted and never raised.

    Shape (schema 2, 2026-11-03)::

        {"version": 1|2, "completed_version": int, "runs": int,
         "dismissed_at": float|None, "in_progress": {...},
         "answers": {...}, "completed_at": float|None, "outcomes": [...]}

    BACKWARD COMPATIBILITY, precisely. A file with only `answers`,
    `completed_at` and `outcomes` (every file written before Wave B) reads as
    `version` 1. If it has a `completed_at`, it reads as
    `completed_version` 1 and `runs` 1 - the truth: those fourteen answers were
    completed under question-set version 1, so the first launch after this
    lands makes ONE correct new-version offer (`1 < QUIZ_VERSION`) instead of
    none or a permanent nag. A file with no `completed_at` reads as
    `completed_version` 0, `runs` 0. A damaged file reads as the empty
    defaults. THIS FUNCTION NEVER WRITES - it is called by `state()` on every
    GET, and a read must not change the file.
    """
    out = {"version": 1, "completed_version": 0, "runs": 0,
           "dismissed_at": None, "in_progress": {},
           "answers": {}, "completed_at": None, "outcomes": []}
    try:
        doc = json.loads(answers_path().read_text(encoding="utf-8"))
    except Exception:
        return out
    if not isinstance(doc, dict):
        return out
    answers = doc.get("answers")
    if isinstance(answers, dict):
        out["answers"] = {str(k): v for k, v in answers.items()
                          if isinstance(v, (str, list, tuple))}
        used = out["answers"].get("main_use")
        if isinstance(used, str):
            out["answers"]["main_use"] = RETIRED_MAIN_USE.get(used, used)
        elif isinstance(used, (list, tuple)):
            out["answers"]["main_use"] = [RETIRED_MAIN_USE.get(str(u), str(u))
                                          for u in used]
    at = doc.get("completed_at")
    if isinstance(at, (int, float)) and not isinstance(at, bool):
        out["completed_at"] = float(at)
    rows = doc.get("outcomes")
    if isinstance(rows, list):
        out["outcomes"] = [r for r in rows if isinstance(r, dict)][:40]
    version = doc.get("version")
    if isinstance(version, int) and not isinstance(version, bool) and version >= 1:
        out["version"] = version
    completed_version = doc.get("completed_version")
    if (isinstance(completed_version, int)
            and not isinstance(completed_version, bool) and completed_version >= 0):
        out["completed_version"] = completed_version
    elif out["completed_at"] is not None:
        out["completed_version"] = 1
    runs = doc.get("runs")
    if isinstance(runs, int) and not isinstance(runs, bool) and runs >= 0:
        out["runs"] = runs
    elif out["completed_at"] is not None:
        out["runs"] = 1
    dismissed = doc.get("dismissed_at")
    if isinstance(dismissed, (int, float)) and not isinstance(dismissed, bool):
        out["dismissed_at"] = float(dismissed)
    out["in_progress"] = _clean_progress(doc.get("in_progress"))
    return out


def _save_saved(doc: dict) -> bool:
    """Atomic write beside the other settings. False (and nothing changed) on
    any error - the questionnaire must never take a setting down with it."""
    p = answers_path()
    try:
        with _WRITE_LOCK:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_name(p.name + ".tmp")
            tmp.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n",
                           encoding="utf-8")
            os.replace(tmp, p)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
#   The existing setters, imported lazily (same style as the registry)
# ---------------------------------------------------------------------------


def _registry():
    try:
        import jarvis_settings_registry as R
        return R
    except Exception as exc:
        raise Unavailable(f"the settings registry is not installed ({type(exc).__name__})")


def _module(name: str):
    try:
        return __import__(name)
    except Exception as exc:
        raise Unavailable(f"{name} is not installed ({type(exc).__name__})")


def _tier(action: str) -> str:
    """The action's tier, read-only, exactly as the setters read it."""
    try:
        if fw is not None:
            t = str(fw.action_tier(action))
            return t if t in ("auto", "notify", "ask", "never") else "ask"
    except Exception:
        pass
    return "ask"


def _bool_action(key: str) -> Optional[str]:
    """The gate action a BoolSetting's carded direction uses, from the module
    that owns it - never a second copy of the tier. None for one that never
    asks. Raises Unavailable only for a module this PC does not have, which is
    what the plan reports as "not available on this PC"."""
    try:
        if key in ("background_learning", "learn_sensitive_topics"):
            AL = _module("jarvis_auto_learn")
            return AL.action_for("auto" if key == "background_learning" else "sensitive")
        if key == "web_search":
            return _module("jarvis_search").ACTION_ENABLE
        if key == "ask_before_every_search":
            return _module("jarvis_search").ACTION_ASK_LESS
        if key == "smartwatch_notifications":
            return _module("jarvis_watch_notify").ACTION
        if key == "phone_notifications":
            return _module("jarvis_phone_notifications").ACTION
        if key == "screen_picture":
            return _module("jarvis_screen_picture").ACTION
        if key == "headless_browser":
            return _module("jarvis_browser_engine").ACTION
        if key == "sandbox_exec":
            return _module("jarvis_sandbox_exec").SWITCH_ACTION
        if key == "briefing_senders":
            return _module("jarvis_briefing").SENDERS_ACTION
        if key == "big_coder":
            return _module("jarvis_big_coder").ACTION_ON
        if key == "better_voice":
            return _module("jarvis_voices").BETTER_ACTION
        # The four carded BoolSettings Wave B wired (2026-11-03). Each is the
        # action constant of the module that raises the card - never a second
        # copy of the tier.
        if key == "learn_paraphrase":
            return _module("jarvis_auto_learn").PARAPHRASE_ACTION
        if key == "usage_history":
            return _module("jarvis_speed").ACTION_ON
        if key == "chat_history":
            return _module("jarvis_chat_log").ACTION
        if key == "media_index":
            return _module("jarvis_media_index").SWITCH_ACTION
        if key == "lights_without_card":
            return _module("jarvis_asks_first").LIGHTS_ACTION
        # Talk-to-type (2026-12-02): ON is the voice settings' one
        # `change_own_config` card (jarvis_voice_enroll.ACTION).
        if key == "talk_to_type":
            return _module("jarvis_voice_enroll").ACTION
    except Unavailable:
        raise
    except Exception:
        return None
    return None


def _asks_first_action() -> str:
    try:
        return _module("jarvis_asks_first").LOOSEN_ACTION
    except Exception:
        raise Unavailable("jarvis_asks_first.py is not installed")


def _tool_action() -> str:
    try:
        return _module("jarvis_asks_first").ENABLE_TOOL_ACTION
    except Exception:
        raise Unavailable("jarvis_asks_first.py is not installed")


#: Which DIRECTION of each BoolSetting raises its own existing card. Read from
#: the setters' own docstrings/request functions in
#: jarvis_settings_registry.py (e.g. set_web_search: "OFF at once; ON raises
#: the one approval card"; set_ask_every_search: ON instant, OFF one card).
#: Anything absent never asks. The four rows Wave B added (2026-11-03) are the
#: ones `jarvis_feature_guide.CARD_ON_LOOSENING` already records as carded-on,
#: read from each setter's own words and cross-checked by test_setup_quiz.py.
BOOL_CARDED = {
    "background_learning": "on",
    "job_helper": "on",                # ON is one card (2026-12-26); OFF is instant
    "story_backup": "on",              # the same shape (the Story desk folder in backups)
    "learn_sensitive_topics": "on",
    "learn_paraphrase": "on",          # AL.request(kind="paraphrase"): ON is one card
    "usage_history": "on",             # jarvis_speed.request_recording: ON is one card
    "web_search": "on",
    "ask_before_every_search": "off",
    "smartwatch_notifications": "on",
    "phone_notifications": "on",
    "screen_picture": "on",
    "headless_browser": "on",
    "sandbox_exec": "on",
    "briefing_senders": "on",
    "big_coder": "on",
    "better_voice": "on",
    "chat_history": "on",              # "OFF at once, ON is its own card"
    "media_index": "on",               # "ON is ONE normal approval card"
    "lights_without_card": "on",       # request_lights: "ON through ONE approval card"
    # The price and flight radar (2026-11-27): ON is ONE `price_radar_enable`
    # card and nothing is read until it is approved; OFF is instant. Listed here
    # because the guide's CARD_ON_LOOSENING records it, and test_setup.py keeps
    # the two records equal - one record, no drift.
    "price_radar": "on",
    "product_check": "on",             # 2026-12-03: ON is ONE `product_check_enable` card
    # Talk-to-type (2026-12-02): ON is ONE `change_own_config` card, OFF is
    # instant - the guide's CARD_ON_LOOSENING records the same.
    "talk_to_type": "on",
    # Settings by chat (2026-12-11): the vault organizer and the timeline's three
    # sources each call a setter whose ON is ONE approval card (OFF is instant) -
    # the guide's CARD_ON_LOOSENING records the same.
    "vault_organizer": "on",
    "timeline_chats": "on",
    "timeline_habits": "on",
    "timeline_mood": "on",
    # Call recording's three switches (2026-12-12): ON is ONE card, OFF instant.
    "call_recording": "on",
    "call_recording_keep_audio": "on",
    "call_recording_consent": "on",

    # The file cleaner (2026-12-26): ON is one `raise_a_limit` card, OFF instant.
    "file_cleaner": "on",
    # Screenshot search (2026-12-26): the same shape.
    "screenshot_search": "on",
    # The check-in list (2026-12-12): ON is one approval card, OFF is instant.
    "checkin_list": "on",
}

#: Which DIRECTION of a named CHOICE raises its own existing card. EMPTY on
#: purpose: every choice question this quiz asks is cardless by the setter's own
#: words - personality ("Cardless by design"), anti-slop mode ("CARDLESS IN BOTH
#: DIRECTIONS"), voice speed, and small approvals (whose loosening is PC-only,
#: not carded). A future choice whose setter asks must be listed here, or plan()
#: would promise "Instant" for a change that really waits on a card. While it is
#: listed, effect_of() answers "blocked" rather than lying (fail closed).
CHOICE_CARDED: dict = {}

#: The same for a NUMBER_SETTINGS row. Empty: the one number question is the
#: Atlas Live timeout, and `jarvis_limits`' own row says `loosening = "none"`
#: (measured 2026-11-03 - the spec's open question §11.4), so neither direction
#: asks. A future number row that asks must be listed here.
NUMBER_CARDED: dict = {}

#: Plain labels for every change, so the summary reads like a person talking.
BOOL_LABELS = {
    "background_learning": "Learn facts automatically",
    "learn_sensitive_topics": "Also remember sensitive topics automatically",
    "prompt_coach": "Prompt coach",
    "web_search": "Web search",
    "ask_before_every_search": "Ask before every web search",
    "smartwatch_notifications": "Smartwatch notifications",
    "phone_notifications": "Phone notifications",
    "screen_picture": "Picture mode",
    "headless_browser": "Headless browser",
    "sandbox_exec": "Data and maths sandbox",
    "pictures": "Making pictures",
    "briefing_senders": "Senders in the morning briefing",
    "big_coder": "Big coding model",
    "pc_alarm_sounds": "Alarm sounds on the PC",
    "pc_reminder_sounds": "Reminder sounds on the PC",
    "pc_briefing_notification": "Briefing notification",
    "pc_handoff_notification": "\"A website needs you\" notification",
    "pc_quiet_hours": "Quiet hours on the PC",
    "humor": "Light humour",
    "voice_follows_face": "Voice follows the face",
    "better_voice": "Better voice on the second card",
    "antislop": "Avoid AI-sounding writing",
    "one_moment": "Say \"One moment\" while it thinks",
    "learn_paraphrase": "Save facts Atlas had to reword",
    "usage_history": "Keep usage history (numbers only)",
    "chat_history": "Keep chats and voice transcripts on this PC",
    "media_index": "Searchable recordings and videos",
    "lights_without_card": "Lights, plugs and fans without a card",
    "second_card_suggest_struggle": "Offer the bigger model when you are struggling",
    "second_card_suggest_correction": "Offer the bigger model after a correction",
}
#: Plain labels for the two newer change kinds, so a summary reads like a
#: person talking and never shows a registry key.
CHOICE_LABELS = {
    "personality": "Personality",
    "antislop_mode": "Anti-Slop mode",
    "voice_speed": "How fast Atlas speaks",
    "small_approvals": "The fingerprint on small approvals",
}
NUMBER_LABELS = {"live_idle_seconds": "How long Atlas Live waits"}
#: How each choice's real value is said back. The personality's title is read
#: from jarvis_manner (the module that owns the presets), never typed here.
CHOICE_VALUE_WORDS = {
    "antislop_mode": {"during": "filter as it writes", "after": "audit first"},
    "voice_speed": {"slower": "slower", "normal": "normal", "faster": "faster"},
    "small_approvals": {True: "ask for the fingerprint too",
                        False: "the card alone"},
}
ASKS_LABELS = {
    "calendar_read": "Reading my calendar",
    "email_read": "Reading my email",
    "notes_search": "Searching my notes",
    "home_read": "Reading home status",
    "append_obsidian_daily": "Writing my Obsidian daily note",
    "append_logseq_journal": "Writing my Logseq journal",
    "create_joplin_note": "Creating a Joplin note",
}
TOOL_LABELS = dict(ASKS_LABELS)
ANIMAL_LABELS = {
    "still": "Keep the animal still",
    "nods": "Listening nods",
    "focus_buddy": "Focus buddy",
    "acks": "Small acknowledgements",
    "petting": "Petting",
    "cute_moments": "Cute idle moments",
    "sleepy": "Doze in quiet hours",
    "seasonal": "Seasonal touches",
}
PROVIDER_LABELS = {
    "searxng": "SearXNG on this PC",
    "duckduckgo": "DuckDuckGo",
    "exa": "Exa",
    "tavily": "Tavily",
    "brave": "Brave Search",
    "deepseek": "DeepSeek web search",
}
CARD_MODE_LABELS = {"start_short": "Start short, with \"Explain more\"",
                    "always_full": "Always show the whole card"}
MANNER_LABELS = {"warm": "Warm and brief", "plain": "Plain"}


def change_key(ch: dict) -> str:
    """A stable key for one change, so two questions cannot silently fight."""
    kind = str(ch.get("kind") or "")
    if kind == "bool":
        return f"bool:{ch.get('setting')}"
    if kind == "asks_first":
        return f"asks:{ch.get('action')}"
    if kind == "reading_tool":
        return f"tool:{ch.get('tool')}"
    if kind == "animal":
        return f"animal:{ch.get('key')}"
    if kind == "preset":
        return f"preset:{ch.get('to')}"
    if kind in ("choice", "number"):
        return f"{kind}:{ch.get('setting')}"
    return kind


def change_label(ch: dict) -> str:
    kind = str(ch.get("kind") or "")
    if kind == "bool":
        return BOOL_LABELS.get(str(ch.get("setting")), str(ch.get("setting")))
    if kind == "asks_first":
        return ASKS_LABELS.get(str(ch.get("action")), str(ch.get("action")))
    if kind == "reading_tool":
        return "Offer the AI model: " + ASKS_LABELS.get(str(ch.get("tool")),
                                                       str(ch.get("tool")))
    if kind == "animal":
        return ANIMAL_LABELS.get(str(ch.get("key")), str(ch.get("key")))
    if kind == "sky_show":
        return "Sun and moon behind the face"
    if kind == "manner":
        return MANNER_LABELS.get(str(ch.get("to")), str(ch.get("to")))
    if kind == "card_mode":
        return CARD_MODE_LABELS.get(str(ch.get("to")), str(ch.get("to")))
    if kind == "provider":
        return PROVIDER_LABELS.get(str(ch.get("to")), str(ch.get("to")))
    if kind == "preset":
        return "Work preset (recommendation only)"
    if kind == "choice":
        key = str(ch.get("setting"))
        return CHOICE_LABELS.get(key, key)
    if kind == "number":
        key = str(ch.get("setting"))
        return NUMBER_LABELS.get(key, key)
    return kind


# ---------------------------------------------------------------------------
#   Reading the CURRENT value of a change. Used by plan() and by apply()'s
#   waiter. A module this PC does not have raises Unavailable; any other read
#   failure is None ("could not read"), never a guessed value.
# ---------------------------------------------------------------------------


def _read_bool(key: str):
    if key in ("background_learning", "learn_sensitive_topics"):
        s = _module("jarvis_auto_learn").settings()
        return bool(s["auto"] if key == "background_learning" else s["auto_sensitive"])
    if key == "prompt_coach":
        s = _module("jarvis_prompt_coach").status()
        return bool(s.get("on", s.get("enabled")))
    if key == "usage_history":
        return bool(_module("jarvis_speed").recording_on())
    if key in ("web_search", "ask_before_every_search"):
        s = _module("jarvis_search").settings()
        return bool(s["enabled"] if key == "web_search" else s["ask_every_time"])
    if key == "smartwatch_notifications":
        return bool(_module("jarvis_watch_notify").settings()["enabled"])
    if key == "phone_notifications":
        return bool(_module("jarvis_phone_notifications").settings()["enabled"])
    if key == "screen_picture":
        return bool(_module("jarvis_screen_picture").settings()["enabled"])
    if key == "headless_browser":
        return bool(_module("jarvis_browser_engine").settings()["obscura"])
    if key == "sandbox_exec":
        return bool(_module("jarvis_sandbox_exec").settings()["enabled"])
    if key == "pictures":
        v = _module("jarvis_settings_registry").pictures_on()
        return v
    if key == "briefing_senders":
        return bool(_module("jarvis_briefing").senders_setting()["on"])
    if key == "big_coder":
        # enabled() opens the switch file; status() would run nvidia-smi and
        # ask the model lanes - far too much for a settings read.
        return bool(_module("jarvis_big_coder").enabled())
    if key == "better_voice":
        return bool(_module("jarvis_voices").status()["better_voice"]["enabled"])
    if key == "humor":
        return bool(_module("jarvis_manner").humor_enabled())
    if key == "voice_follows_face":
        fv = _module("jarvis_voices").face_voice_view()
        return fv.get("enabled") is True
    if key in ("pc_alarm_sounds", "pc_reminder_sounds", "pc_briefing_notification",
               "pc_handoff_notification", "pc_quiet_hours"):
        LIM = _module("jarvis_limits")
        return bool(LIM.value_of(LIM.find(_NOTIFY_LIMIT[key])))
    if key in _FEATURE_GUIDE_BOOLS:
        # The four switches Wave B wired (2026-11-03) plus the two bigger-model
        # hints have no bespoke reader in this module. `jarvis_feature_guide`
        # owns ONE reader per BoolSetting (its own suite fails if that table and
        # BOOL_SETTINGS drift), so the value is read there rather than copied
        # here - the same choice jarvis_settings_registry._bool_now makes.
        value = _module("jarvis_feature_guide").read_state(key)
        if isinstance(value, bool):
            return value
        raise Unavailable(f"no reader for {key}")
    raise Unavailable(f"no reader for {key}")


#: The BoolSettings this module reads through jarvis_feature_guide's table.
_FEATURE_GUIDE_BOOLS = ("antislop", "one_moment", "learn_paraphrase", "chat_history",
                        "media_index", "lights_without_card", "usage_history",
                        "second_card_suggest_struggle",
                        "second_card_suggest_correction")


_NOTIFY_LIMIT = {
    "pc_alarm_sounds": "notif_alarms",
    "pc_reminder_sounds": "notif_reminders",
    "pc_briefing_notification": "notif_briefing",
    "pc_handoff_notification": "notif_handoff",
    "pc_quiet_hours": "notif_quiet_enabled",
}


def _choice_row(ch: dict):
    """(the registry, the CHOICE_SETTINGS row this change names). Raises
    Unavailable for a row this PC does not have."""
    R = _registry()
    key = str(ch.get("setting"))
    row = next((c for c in R.CHOICE_SETTINGS if c.key == key), None)
    if row is None:
        raise Unavailable(f"this PC does not know the setting {key!r}")
    return R, row


def _number_row(ch: dict):
    """(the registry, the NUMBER_SETTINGS row this change names)."""
    R = _registry()
    key = str(ch.get("setting"))
    row = next((n for n in R.NUMBER_SETTINGS if n.key == key), None)
    if row is None:
        raise Unavailable(f"this PC does not know the setting {key!r}")
    return R, row


def _choice_value(ch: dict):
    """The real value `ch["to"]` names in its own row, or None when it names
    none. Resolved through `choice_from_words` - the same step jarvis_quick's
    write path makes - so the option id the question offers is never handed to
    a setter raw (a choice's spoken words and the value it takes can differ,
    e.g. small approvals' "ask"/"skip" are True/False)."""
    try:
        R, row = _choice_row(ch)
        return R.choice_from_words(row, str(ch.get("to")))
    except Unavailable:
        raise
    except Exception:
        return None


def _number_value(ch: dict):
    try:
        return int(ch.get("to"))
    except (TypeError, ValueError):
        return None


def _read_choice(key: str):
    """One CHOICE_SETTINGS row's value as its setter takes it, from the module
    that OWNS it - never a copy kept here. None means "could not read it"."""
    if key == "personality":
        return str(_module("jarvis_manner").current_personality() or "") or None
    if key == "antislop_mode":
        return str((_module("jarvis_antislop").get_state() or {}).get("mode") or "") or None
    if key == "voice_speed":
        return str((_module("jarvis_voices").speed_view() or {}).get("choice") or "") or None
    if key == "small_approvals":
        OC = _module("jarvis_owner_check")
        return OC.approvals_mode() != OC.MODE_SMALL
    raise Unavailable(f"no reader for {key}")


def _read_number(key: str):
    """One NUMBER_SETTINGS row's value, from the engine's own reader."""
    if key == "live_idle_seconds":
        # The reader the Live session itself obeys, not a second copy of it.
        return int(_module("jarvis_live").quiet_seconds())
    raise Unavailable(f"no reader for {key}")


def _choice_words(setting: str, value) -> str:
    """One choice value in the owner's words. Never raises."""
    words = CHOICE_VALUE_WORDS.get(setting)
    if isinstance(words, dict) and isinstance(value, (str, int, float, bool)):
        if value in words:
            return str(words[value])
    if setting == "personality":
        try:
            row = _module("jarvis_manner").preset(str(value))
        except Exception:
            row = None
        title = str((row or {}).get("title") or "") if isinstance(row, dict) else ""
        return title or str(value)
    return str(value)


def _number_words(ch: dict, value) -> str:
    """One number value with the row's own unit ("2 minutes"), when it has one.
    Never raises."""
    try:
        _R, row = _number_row(ch)
        unit = str(row.unit() or "")
    except Exception:
        unit = ""
    return f"{value} {unit}".strip() if unit else str(value)


def _current(ch: dict):
    """The current value of one change, in the same form `to` uses - or None
    when it cannot be read (not the same as "off")."""
    kind = str(ch.get("kind") or "")
    try:
        if kind == "bool":
            return _read_bool(str(ch.get("setting")))
        if kind == "manner":
            return _module("jarvis_manner").current()
        if kind == "card_mode":
            return _module("jarvis_card_summary").card_mode()
        if kind == "provider":
            return _module("jarvis_search").settings()["provider"]
        if kind == "asks_first":
            tier = _tier(str(ch.get("action")))
            return {"tier": tier, "asks": tier == "ask"}
        if kind == "reading_tool":
            AF = _module("jarvis_asks_first")
            tool = str(ch.get("tool"))
            return AF.real_tool(tool) in AF.tools_enabled_set()
        if kind == "animal":
            return bool(_module("jarvis_animal").values()[str(ch.get("key"))])
        if kind == "sky_show":
            return bool(_module("jarvis_sky").view()["show"])
        if kind == "choice":
            return _read_choice(str(ch.get("setting")))
        if kind == "number":
            return _read_number(str(ch.get("setting")))
        if kind == "preset":
            return None
    except Unavailable:
        raise
    except Exception:
        return None
    return None


def _same(ch: dict, current) -> bool:
    """Is `current` already the change's target? False when unreadable."""
    if current is None:
        return False
    kind = str(ch.get("kind") or "")
    if kind == "asks_first":
        cur = bool(current.get("asks")) if isinstance(current, dict) else bool(current)
        return cur == bool(ch.get("ask"))
    if kind in ("bool", "reading_tool", "animal", "sky_show"):
        return bool(current) == bool(ch.get("to"))
    if kind == "choice":
        try:
            want = _choice_value(ch)
        except Unavailable:
            return False                      # cannot resolve it: do not claim it is set
        return want is not None and current == want
    if kind == "number":
        want = _number_value(ch)
        return want is not None and current == want
    return current == ch.get("to")


def _from_words(ch: dict, current) -> str:
    if current is None:
        return "could not read it now"
    kind = str(ch.get("kind") or "")
    if kind == "bool" or kind == "reading_tool" or kind == "animal" or kind == "sky_show":
        return "on" if current is True else "off" if current is False else str(current)
    if kind == "asks_first":
        cur = bool(current.get("asks")) if isinstance(current, dict) else bool(current)
        return "asks me first" if cur else "goes ahead without asking"
    if kind == "choice":
        return _choice_words(str(ch.get("setting")), current)
    if kind == "number":
        return _number_words(ch, current)
    return str(current)


def _to_words(ch: dict) -> str:
    kind = str(ch.get("kind") or "")
    if kind == "asks_first":
        return "asks me first" if ch.get("ask") else "goes ahead without asking"
    if kind in ("bool", "reading_tool", "animal", "sky_show"):
        return "on" if ch.get("to") is True else "off"
    if kind == "preset":
        return PRESET_IDS.get(str(ch.get("to")), str(ch.get("to")))
    if kind == "choice":
        try:
            want = _choice_value(ch)
        except Unavailable:
            want = None
        return _choice_words(str(ch.get("setting")),
                             want if want is not None else ch.get("to"))
    if kind == "number":
        return _number_words(ch, ch.get("to"))
    return str(ch.get("to"))


# ---------------------------------------------------------------------------
#   Would the existing rule ask? The same tier machinery the setters use,
#   read-only. "blocked" means the setter itself would refuse (it checks the
#   tier before raising a card), so the app must not promise the change.
# ---------------------------------------------------------------------------


def effect_of(ch: dict, *, tier_of: Optional[Callable[[str], str]] = None) -> str:
    """'instant' | 'card' | 'blocked' | 'recommendation'."""
    tier_of = tier_of or _tier
    kind = str(ch.get("kind") or "")
    if kind == "preset":
        return "recommendation"
    if kind == "asks_first":
        if ch.get("ask"):
            return "instant"                      # stricter: never a card
        try:
            action = _asks_first_action()
        except Unavailable:
            return "blocked"
        return "card" if str(tier_of(action)) == "ask" else "blocked"
    if kind == "reading_tool":
        if not ch.get("to"):
            return "instant"                      # narrowing: never a card
        try:
            action = _tool_action()
        except Unavailable:
            return "blocked"
        return "card" if str(tier_of(action)) == "ask" else "blocked"
    if kind == "choice":
        # No choice this quiz asks is carded today (see CHOICE_CARDED). A row
        # listed there fails CLOSED: plan() must never promise "Instant" for a
        # change whose setter really waits on a card.
        if CHOICE_CARDED.get(str(ch.get("setting"))) != str(ch.get("to")):
            return "instant"
        return "blocked"
    if kind == "number":
        if NUMBER_CARDED.get(str(ch.get("setting"))) != ch.get("to"):
            return "instant"
        return "blocked"
    if kind != "bool":
        return "instant"
    direction = "on" if ch.get("to") else "off"
    if BOOL_CARDED.get(str(ch.get("setting"))) != direction:
        return "instant"
    try:
        action = _bool_action(str(ch.get("setting")))
    except Unavailable:
        return "blocked"
    if not action:
        return "instant"
    return "card" if str(tier_of(action)) == "ask" else "blocked"


# ---------------------------------------------------------------------------
#   Answers -> the changes they mean
# ---------------------------------------------------------------------------


def _expand_question(q: dict, selected) -> tuple:
    """(picked option ids, changes, warnings). Handles "all"/"none" here, so
    both apps get the same behaviour from the same data."""
    choices = {str(o["id"]): o for o in q["options"]}
    if isinstance(selected, str):
        selected = [selected]
    if not isinstance(selected, (list, tuple)):
        return [], [], [f"{q['title']}: the answer was not a list of choices"]
    picked, changes, warnings = [], [], []
    for raw in selected:
        sid = str(raw or "").strip()
        if not sid:
            continue
        if sid in ("all", "none"):
            want_on = sid == "all"
            if not q["multi"]:
                warnings.append(f"{q['title']}: \"All\" is only for a choose-any "
                                "question")
                continue
            for o in q["options"]:
                if str(o["id"]) not in picked:
                    picked.append(str(o["id"]))
                for ch in o["changes"]:
                    changes.append(_flip(ch, want_on))
            continue
        if sid not in choices:
            warnings.append(f"{q['title']}: {sid!r} is not one of its choices")
            continue
        if sid in picked:
            continue
        picked.append(sid)
        changes.extend(dict(ch) for ch in choices[sid]["changes"])
    if not q["multi"] and len(picked) > 1:
        warnings.append(f"{q['title']}: one answer only; used the first")
        picked = picked[:1]
        changes = []
        for ch in choices[picked[0]]["changes"]:
            changes.append(dict(ch))
    return picked, changes, warnings


def _flip(ch: dict, want_on: bool) -> dict:
    """The same change for the 'none' side of a multi question: the switch is
    turned OFF. Only the on/off kinds appear in multi questions."""
    out = dict(ch)
    kind = str(out.get("kind") or "")
    if kind in ("bool", "reading_tool", "animal", "sky_show"):
        out["to"] = bool(want_on)
    elif kind == "asks_first":
        out["ask"] = bool(want_on)
    return out


def _read_for(readers, ch: dict, key: str):
    """One current value, through the caller's readers when given (the suite's
    own), otherwise through this module's real readers."""
    if readers is None:
        return _current(ch)
    if callable(readers):
        return readers(ch)
    fn = readers.get(key) if isinstance(readers, dict) else None
    if fn is None:
        return _current(ch)
    return fn(ch)


def _planned(answers, *, tier_of=None, readers=None):
    """[(question, option_id, change, current)] and skipped rows - shared by
    plan() and apply() so a summary and an apply can never disagree."""
    tier_of = tier_of or _tier
    if not isinstance(answers, dict):
        raise ValueError('the answers must be one object, like {"talk_style": "warm"}')
    rows = []
    by_key = {}
    skipped = []
    for q in QUESTIONS:
        if q["id"] not in answers:
            continue
        picked, changes, warnings = _expand_question(q, answers[q["id"]])
        for w in warnings:
            skipped.append({"setting": q["id"], "reason": w})
        for ch in changes:
            key = change_key(ch)
            if key in by_key:
                # A later answer for the same setting wins, in the first
                # position - never silently planned twice.
                i = by_key[key]
                rows[i] = (rows[i][0], rows[i][1], ch, rows[i][3])
                continue
            try:
                cur = _read_for(readers, ch, key)
            except Unavailable:
                skipped.append({"setting": key, "reason":
                                f"{change_label(ch)}: not available on this PC"})
                continue
            except Exception:
                cur = None
            by_key[key] = len(rows)
            rows.append((q, picked[0] if picked else "", ch, cur))
    return rows, skipped


def plan(answers, *, tier_of: Optional[Callable[[str], str]] = None,
         readers=None) -> dict:
    """READ-ONLY: what the answers would change, in plain words. Writes
    nothing, raises nothing, and never claims a carded change is instant."""
    changes, summary, skipped = [], [], []
    recommendation = None
    try:
        rows, skipped = _planned(answers, tier_of=tier_of, readers=readers)
    except ValueError as exc:
        return {"ok": False, "error": str(exc),
                "changes": [], "summary": [], "skipped": [], "recommendation": None}
    for q, _pick, ch, cur in rows:
        kind = str(ch.get("kind") or "")
        if kind == "preset":
            pid = str(ch.get("to"))
            title = PRESET_IDS.get(pid, pid)
            recommendation = {"id": pid, "title": title,
                              "why": "A preset changes models, so it is only a "
                                     "recommendation here - apply it from the preset "
                                     "selector if you want it."}
            summary.append(f"Recommended setup: {title} (this changes no models).")
            continue
        try:
            effect = effect_of(ch, tier_of=tier_of)
        except Unavailable as exc:
            skipped.append({"setting": change_key(ch),
                            "reason": f"{change_label(ch)}: {exc}"})
            continue
        if effect == "blocked":
            skipped.append({"setting": change_key(ch), "reason":
                            f"{change_label(ch)}: this PC's settings file does not ask "
                            "for this change, so it cannot be made from here"})
            continue
        if _same(ch, cur):
            skipped.append({"setting": change_key(ch), "reason":
                            f"{change_label(ch)}: already {_to_words(ch)}"})
            continue
        sentence = (f"{change_label(ch)}: {_from_words(ch, cur)} -> {_to_words(ch)}")
        changes.append({
            "setting": change_key(ch),
            "label": change_label(ch),
            "question": q["id"],
            "from": cur,
            "to": ch.get("to", ch.get("ask")),
            "effect": effect,
            "pc_only": _pc_only_change(ch),
            "sentence": sentence,
            "change": ch,
        })
        summary.append(("Will ask you on a card: " if effect == "card"
                        else "Takes effect immediately: ") + sentence)
    return {"ok": True, "changes": changes, "summary": summary,
            "skipped": skipped, "recommendation": recommendation}


# ---------------------------------------------------------------------------
#   Applying one change through the EXISTING setter. Returns
#   {"ok", "waiting", "message", "unavailable"?} - never raises.
# ---------------------------------------------------------------------------


def _apply_change(ch: dict, *, peer=None, local=None) -> dict:
    kind = str(ch.get("kind") or "")
    try:
        R = _registry()
    except Unavailable as exc:
        return {"ok": False, "waiting": False, "unavailable": True,
                "message": f"{change_label(ch)}: {exc}"}
    try:
        if kind == "bool":
            key = str(ch.get("setting"))
            setting = next((b for b in R.BOOL_SETTINGS if b.key == key), None)
            if setting is None:
                return {"ok": False, "waiting": False,
                        "message": f"{change_label(ch)}: this PC does not know that "
                                   "setting"}
            out = setting.set(bool(ch.get("to")), peer=peer, local=local)
        elif kind == "manner":
            out = R.set_manner(str(ch.get("to")), peer=peer, local=local)
        elif kind == "card_mode":
            out = R.set_card_mode(str(ch.get("to")), peer=peer, local=local)
        elif kind == "provider":
            out = R.set_web_search_provider(str(ch.get("to")), peer=peer, local=local)
        elif kind == "asks_first":
            out = R.set_asks_first(str(ch.get("action")), bool(ch.get("ask")),
                                   peer=peer, local=local)
        elif kind == "reading_tool":
            out = R.set_reading_tool(str(ch.get("tool")), bool(ch.get("to")),
                                     peer=peer, local=local)
        elif kind == "animal":
            out = R.set_animal_switch(str(ch.get("key")), bool(ch.get("to")),
                                      peer=peer, local=local)
        elif kind == "sky_show":
            out = R.set_sky_show(bool(ch.get("to")), peer=peer, local=local)
        elif kind == "choice":
            # The row's OWN setter, with the row's own value: `choice_from_words`
            # is the step jarvis_quick's write path makes, so an option id whose
            # spoken word differs from the value it takes (small approvals'
            # "ask"/"skip" are True/False) reaches the setter as the value.
            key = str(ch.get("setting"))
            setting = next((c for c in R.CHOICE_SETTINGS if c.key == key), None)
            if setting is None:
                return {"ok": False, "waiting": False,
                        "message": f"{change_label(ch)}: this PC does not know that "
                                   "setting"}
            value = R.choice_from_words(setting, str(ch.get("to")))
            if value is None:
                return {"ok": False, "waiting": False,
                        "message": f"{change_label(ch)}: that is not one of its "
                                   "choices, so nothing was changed."}
            out = setting.set(value, peer=peer, local=local)
        elif kind == "number":
            key = str(ch.get("setting"))
            setting = next((n for n in R.NUMBER_SETTINGS if n.key == key), None)
            if setting is None:
                return {"ok": False, "waiting": False,
                        "message": f"{change_label(ch)}: this PC does not know that "
                                   "setting"}
            value = _number_value(ch)
            if value is None:
                return {"ok": False, "waiting": False,
                        "message": f"{change_label(ch)}: that is not a whole number, "
                                   "so nothing was changed."}
            out = setting.set(value, peer=peer, local=local)
        else:
            return {"ok": False, "waiting": False,
                    "message": f"{change_label(ch)}: nothing to apply"}
    except Exception as exc:
        return {"ok": False, "waiting": False, "failed": True,
                "message": f"{change_label(ch)}: the change could not be made "
                           f"({type(exc).__name__})"}
    ok = bool(getattr(out, "ok", False))
    waiting = bool(getattr(out, "waiting", False))
    message = str(getattr(out, "said", "") or "")
    if getattr(out, "refused_pc_only", False):
        return {"ok": False, "waiting": False, "pc_only": True,
                "message": message or f"{change_label(ch)}: that can only be changed "
                                      "on the PC."}
    return {"ok": ok, "waiting": waiting, "message": message}


# ---------------------------------------------------------------------------
#   Waiting for ONE card, so a second card is never raised on top of it.
#   Each state reader below is the module's own reported state - the same
#   thing its settings screen shows - never a second gate path.
# ---------------------------------------------------------------------------


def _card_state(ch: dict) -> Optional[dict]:
    """{'waiting': bool, 'outcome': str, 'message': str} from the module that
    owns this card, or None when it does not report one."""
    kind = str(ch.get("kind") or "")
    try:
        if kind == "bool":
            key = str(ch.get("setting"))
            if key in ("background_learning", "learn_sensitive_topics"):
                AL = _module("jarvis_auto_learn")
                st = AL.state("auto" if key == "background_learning" else "sensitive")
                return _state_row(st)
            if key == "web_search":
                st = _module("jarvis_search").enable_card_state()
                return {"waiting": bool(st.get("enable_waiting")),
                        "outcome": (st.get("enable_last") or {}).get("outcome", ""),
                        "message": (st.get("enable_last") or {}).get("message", "")}
            if key == "ask_before_every_search":
                return _state_row(_module("jarvis_search").card_state())
            if key == "smartwatch_notifications":
                return _state_row(_module("jarvis_watch_notify").state())
            if key == "phone_notifications":
                return _state_row(_module("jarvis_phone_notifications").state())
            if key == "screen_picture":
                return _state_row(_module("jarvis_screen_picture").view())
            if key == "headless_browser":
                return _state_row(_module("jarvis_browser_engine").view())
            if key == "sandbox_exec":
                return _state_row(_module("jarvis_sandbox_exec").view())
            if key == "briefing_senders":
                return _state_row(_module("jarvis_briefing").senders_status())
            if key == "better_voice":
                row = _module("jarvis_voices").status().get("better_voice") or {}
                return {"waiting": bool(row.get("pending")),
                        "outcome": str((row.get("last") or {}).get("outcome", "")),
                        "message": str((row.get("last") or {}).get("why", ""))}
            # big_coder's setter answers synchronously; no waiting card.
            return None
        if kind == "asks_first":
            AF = _module("jarvis_asks_first")
            st = AF.view(here=True)
            wait = st.get("waiting") or {}
            last = st.get("last") or {}
            return {"waiting": bool(wait),
                    "outcome": str(last.get("outcome", "")),
                    "message": str(last.get("why") or last.get("message") or "")}
        if kind == "reading_tool":
            AF = _module("jarvis_asks_first")
            rows = (AF.tools_status(here=True).get("items") or [])
            row = next((r for r in rows if r.get("id") == str(ch.get("tool"))), None)
            if row is None:
                return None
            return {"waiting": bool(row.get("waiting")),
                    "outcome": str((row.get("last") or {}).get("outcome", "")),
                    "message": str((row.get("last") or {}).get("why", ""))}
    except Exception:
        return None
    return None


def _state_row(st) -> Optional[dict]:
    if not isinstance(st, dict):
        return None
    last = st.get("last") or {}
    if not isinstance(last, dict):
        last = {}
    return {"waiting": bool(st.get("waiting")),
            "outcome": str(last.get("outcome", "")),
            "message": str(last.get("message") or last.get("why") or "")}


_APPROVED = ("approved", "enabled", "changed", "created", "switched", "loosened",
             "added")
_DENIED = ("denied", "timed_out", "withdrawn", "refused", "failed", "error")


def _await_card(ch: dict, deadline: float) -> dict:
    """Wait for the card this change raised. The change itself is already
    raised by the existing setter; this only reads what the module reports and
    the setting's own new value. Never raises and never approves anything."""
    while time.monotonic() < deadline:
        try:
            if _same(ch, _current(ch)):
                return {"state": "asked-and-approved", "message": ""}
        except Exception:
            pass
        st = _card_state(ch)
        if st is not None and not st["waiting"]:
            outcome = str(st.get("outcome") or "").lower()
            if outcome in _APPROVED:
                return {"state": "asked-and-approved", "message": st.get("message", "")}
            if outcome in _DENIED:
                return {"state": "asked-and-denied",
                        "message": st.get("message") or
                        "The card was not approved, so it stays as it was."}
        time.sleep(CARD_POLL_S)
    return {"state": "asked-no-answer",
            "message": "The card is still waiting - answer it and the change is made."}


def _card_wait_s() -> float:
    try:
        want = float(os.environ.get(CARD_WAIT_ENV, "") or CARD_WAIT_S)
    except Exception:
        want = CARD_WAIT_S
    return max(5.0, min(900.0, want))


#: Safest first: tightening and cosmetic changes at once, then the carded ones;
#: within the carded group a single ON-card setting goes before the bundles.
_KIND_ORDER = {"asks_first": 1, "reading_tool": 2, "manner": 3, "card_mode": 4,
               "provider": 5, "choice": 5, "number": 5, "animal": 6,
               "sky_show": 7, "bool": 8, "preset": 9}


def _order(ch: dict, effect: str) -> tuple:
    kind = str(ch.get("kind") or "")
    tightening = (kind == "asks_first" and ch.get("ask")) or \
                 (kind == "reading_tool" and not ch.get("to"))
    return (1 if effect == "card" else 0,
            0 if tightening else 1,
            _KIND_ORDER.get(kind, 8),
            change_key(ch))


def apply(answers, confirm: bool = False, *, peer=None, local=None,
          tier_of: Optional[Callable[[str], str]] = None,
          readers=None, appliers=None,
          wait: Optional[Callable[[dict, float], dict]] = None,
          timeout_s: Optional[float] = None,
          taint: Optional[Callable[[], bool]] = None,
          here: Optional[Callable[[], bool]] = None) -> dict:
    """Apply the questionnaire's answers through the existing setters.

    Refuses unless `confirm is True`; the summary must have been accepted by a
    person first. Carded changes are handled ONE AT A TIME: the card that
    change raises is awaited before the next carded change is attempted, so
    there is never a combined approval. A denied, unavailable or failed change
    never aborts the rest, and every outcome is recorded in the same plain
    words the owner reads.

    `wait`, `readers`, `appliers` and `tier_of` exist so the suite can drive
    every branch without a card, a module or the owner's PC; the shipped route
    passes none of them.

    On the accepted answer the answers are MERGED into the ones already saved
    (submitted wins), `runs` gains one, and `in_progress` is cleared.
    `completed_version` becomes `QUIZ_VERSION` ONLY when every question now has
    an answer - the module's own `answered_count()` against `len(QUESTIONS)`.
    A partial apply saves what it was given and leaves completion where it was
    (DEF-043, 2026-11-04): before this, one answered question marked the whole
    quiz finished, so the offer, the HUD banner and the chat line all stopped
    while the count still said "1 of 25". A partial retake of a file that
    already completed an OLDER version keeps that version - a run that answers
    less than everything is not a claim that a newer set is done.
    """
    if confirm is not True:
        return {"ok": False, "confirmed": False,
                "error": "Nothing was changed. Send confirm: true to apply these "
                         "settings.",
                "outcomes": [], "completed_at": None}
    # Before a single setter runs: outside text could be steering this turn.
    if (taint or _tainted)():
        return {"ok": False, "confirmed": False, "tainted": True,
                "error": TAINTED_APPLY, "outcomes": [], "completed_at": None}
    try:
        planned = plan(answers, tier_of=tier_of, readers=readers)
    except Exception as exc:
        return {"ok": False, "confirmed": False,
                "error": f"The answers could not be read ({type(exc).__name__}).",
                "outcomes": [], "completed_at": None}
    if not planned.get("ok"):
        return {"ok": False, "confirmed": False,
                "error": planned.get("error") or "The answers could not be read.",
                "outcomes": [], "completed_at": None}
    changes = list(planned["changes"])
    # PC-only answers from another device: refuse the whole batch before any
    # setter runs. A local apply goes ahead and still uses the same setter, so
    # that setter's own card and Windows Hello check are never bypassed.
    is_here = here() if here is not None else _here(peer, local)
    if not is_here and any(row.get("pc_only") for row in changes):
        return {"ok": False, "confirmed": True, "pc_only": True,
                "error": PC_ONLY_APPLY, "outcomes": [], "completed_at": None}
    changes.sort(key=lambda row: _order(row["change"], row["effect"]))
    deadline_s = float(timeout_s if timeout_s is not None else _card_wait_s())
    outcomes = []
    applied_ok = 0
    for row in changes:
        ch = row["change"]
        effect = row["effect"]
        if appliers is not None:
            fn = appliers.get(change_key(ch))
            if fn is None:
                out = {"ok": False, "waiting": False,
                       "message": f"{change_label(ch)}: not available on this PC"}
            else:
                try:
                    out = fn(ch) or {}
                except Exception as exc:
                    out = {"ok": False, "waiting": False, "failed": True,
                           "message": f"{change_label(ch)}: failed "
                                      f"({type(exc).__name__})"}
        else:
            out = _apply_change(ch, peer=peer, local=local)
        state = "failed"
        message = str(out.get("message") or "")
        if out.get("unavailable") or out.get("pc_only"):
            state = "not-available"
            message = message or f"{change_label(ch)}: not available on this PC"
        elif out.get("failed"):
            state = "failed"
            message = message or f"{change_label(ch)}: did not change."
        elif out.get("waiting"):
            waiter = wait or _await_card
            try:
                got = waiter(ch, time.monotonic() + deadline_s) or {}
            except Exception:
                got = {"state": "asked-no-answer", "message": ""}
            state = str(got.get("state") or "asked-no-answer")
            message = str(got.get("message") or "")
        elif out.get("ok"):
            state = "changed"
            applied_ok += 1
        else:
            state = "not-changed"
        outcomes.append({"setting": change_key(ch), "label": change_label(ch),
                         "question": row.get("question", ""), "effect": effect,
                         "state": state,
                         "message": message or _outcome_words(state),
                         "waited": bool(out.get("waiting"))})
    saved = _read_saved()
    at = time.time()
    # MERGE, never replace (Wave B, 2026-11-03). Before this, a one-question
    # retake replaced `answers` with only the ids just submitted, so every
    # answer it did not ask about disappeared from the prefill. The rule is
    # existing ∪ submitted, and a submitted answer wins; `_clean_answers` is
    # still the only cleaner, so an invalid answer is dropped and the OLD value
    # survives rather than being lost. A refused or denied card still saves the
    # answers: they are the owner's own words, not a claim that every setting
    # changed (`test_setup.py` pins that).
    merged = dict(saved["answers"])
    merged.update(_clean_answers(answers))
    # FINISHED MEANS EVERY QUESTION HAS AN ANSWER, never "Apply was pressed"
    # (DEF-043, 2026-11-04). `answered_count()` is the one number both apps and
    # the HUD read, so completion is defined by it rather than by a second
    # count here: `{"answers": merged}` is the document this save is about to
    # write (with `in_progress` cleared below), and a question id no longer in
    # the quiz does not count. A partial apply keeps whatever version the file
    # had already completed; it never downgrades a legitimate older run, and on
    # a fresh file it stays 0, so the offer/banner/chat line continue.
    complete = answered_count({"answers": merged}) >= len(QUESTIONS)
    doc = {"version": SCHEMA_VERSION,
           "completed_version": (QUIZ_VERSION if complete
                                 else int(saved.get("completed_version") or 0)),
           "runs": int(saved.get("runs") or 0) + 1,
           "dismissed_at": saved.get("dismissed_at"),
           "in_progress": {},
           "answers": merged,
           "completed_at": at,
           "outcomes": outcomes}
    if not _save_saved(doc):
        return {"ok": False, "confirmed": True,
                "error": "The settings were attempted, but the answers could not be "
                         "saved. Nothing else changed.",
                "outcomes": outcomes, "completed_at": None}
    return {"ok": True, "confirmed": True, "completed_at": at,
            "outcomes": outcomes, "recommendation": planned.get("recommendation"),
            "changed_count": applied_ok,
            "summary": [f"{o['label']}: {o['message']}" for o in outcomes]}


def _outcome_words(state: str) -> str:
    return {
        "changed": "changed.",
        "asked-and-approved": "you approved the card, so it changed.",
        "asked-and-denied": "the card was not approved, so it stays as it was.",
        "asked-no-answer": "the card is still waiting; answer it and it changes.",
        "not-available": "not available on this PC.",
        "not-changed": "not changed.",
        "failed": "did not change.",
    }.get(state, "")


def _clean_answers(answers) -> dict:
    out = {}
    if not isinstance(answers, dict):
        return out
    for q in QUESTIONS:
        if q["id"] in answers:
            v = answers[q["id"]]
            if isinstance(v, str):
                out[q["id"]] = v
            elif isinstance(v, (list, tuple)):
                out[q["id"]] = [str(x) for x in v if isinstance(x, (str, int))]
    return out


# ---------------------------------------------------------------------------
#   What the apps read: the questions, current values and the last answers
# ---------------------------------------------------------------------------


def current_values(*, readers=None) -> dict:
    """Every change's current value, by change_key. Unreadable entries are
    left OUT rather than guessed - an app shows it could not be read."""
    out = {}
    seen = set()
    for q in QUESTIONS:
        for o in q["options"]:
            for ch in o["changes"]:
                key = change_key(ch)
                if key in seen:
                    continue
                seen.add(key)
                if str(ch.get("kind")) == "preset":
                    continue
                try:
                    cur = _read_for(readers, ch, key)
                except Exception:
                    continue
                if cur is None:
                    continue
                if str(ch.get("kind")) == "asks_first" and isinstance(cur, dict):
                    cur = bool(cur.get("asks"))
                out[key] = cur
    return out


def answered_count(saved: Optional[dict] = None) -> int:
    """How many questions have an answer - the last accepted `answers` plus the
    answers drafted but not applied yet, counted by QUESTION id (an id that is
    no longer in the quiz does not count). Both apps and the HUD say "N of
    len(QUESTIONS) answered" from this one number."""
    doc = _read_saved() if saved is None else saved
    answers = doc.get("answers") if isinstance(doc, dict) else None
    where = doc.get("in_progress") if isinstance(doc, dict) else None
    draft = where.get("draft_answers") if isinstance(where, dict) else None
    ids = set(answers) if isinstance(answers, dict) else set()
    if isinstance(draft, dict):
        ids |= set(draft)
    return len([qid for qid in ids if qid in _QUESTIONS_BY_ID])


def state(*, readers=None) -> dict:
    """GET /api/setup: the questions (in order), the current values, the last
    answers and when they were accepted. Never raises.

    Wave B (2026-11-03) adds the versioning the first-open offer and the
    "show only new/unanswered" filter read: the question-set `version`, the
    `completed_version` the owner last finished (every question answered) or
    explicitly kept with `{"keep_current": true}`, `runs`,
    `dismissed_at`, the card's `in_progress` place and `answered_count`. Each
    question carries its `section` and its own `version`; `sections` is the
    seven (id, title) pairs in card order, so neither app types them again.
    """
    saved = _read_saved()
    try:
        available = True
        _registry()
    except Unavailable:
        available = False
    return {
        "available": available,
        "version": QUIZ_VERSION,
        "completed_version": saved["completed_version"],
        "runs": saved["runs"],
        "dismissed_at": saved["dismissed_at"],
        "in_progress": saved["in_progress"],
        "answered_count": answered_count(saved),
        "sections": [{"id": sid, "title": title} for sid, title in SECTIONS],
        "questions": [{
            "id": q["id"], "title": q["title"], "help": q["help"],
            "section": q["section"], "version": q["version"],
            "multi": bool(q["multi"]),
            "options": [{"id": o["id"], "label": o["label"],
                         "detail": o.get("detail", "")} for o in q["options"]],
            "all_none": bool(q["multi"]),
        } for q in QUESTIONS],
        "current": current_values(readers=readers),
        "answers": saved["answers"],
        "completed_at": saved["completed_at"],
        "last_outcomes": saved["outcomes"],
        "storage": "setup.json in the Atlas settings folder",
        "card_wait_s": _card_wait_s(),
        "about": ("A guided path through settings that already exist. Applying is "
                  "one change at a time; anything that loosens a rule still shows "
                  "its own approval card."),
    }


# ---------------------------------------------------------------------------
#   The routes: GET /api/setup, POST /api/setup/plan, POST /api/setup/apply and
#   POST /api/setup/progress (setup.patch wraps the HUD's Handler with
#   install(); same origin/token checks as every other write).
# ---------------------------------------------------------------------------


def _progress_not_saved() -> tuple:
    return 503, {"ok": False, "available": False,
                 "error": "The questionnaire's progress could not be saved, so "
                          "nothing was recorded."}


def progress(body, *, peer=None, local=None,
             here: Optional[Callable[[], bool]] = None) -> tuple:
    """POST /api/setup/progress - where the owner is in the card. (code, body).

    CARDLESS AND GATELESS BY DESIGN (Wave B, 2026-11-03). It records the
    owner's own Option ids and the section/question they are on - the same
    class of state as tutorial progress - so it calls NO setter, raises NO
    card, changes NO setting, and never calls `apply()`. It deliberately does
    not read the gate's taint latch: progress is not a change, and a tainted
    turn must not lock the owner out of recording where they are.

    DESKTOP-ONLY, failing closed exactly as `apply()` does: the card's own
    place is the PC's state, and the phone reads it but never moves it.

    Writes ONLY `setup.json`, through the one `_save_saved()`; every other key
    (answers, completed_at, outcomes, completed_version, runs, dismissed_at)
    is preserved by construction because the whole read document is written
    back. `draft_answers` is cleaned by `_clean_answers` - an unknown question
    id or a value that is not a string/list is dropped, never stored - and the
    draft is never applied.

    Bodies:
      {"section": "...", "question": "...", "draft_answers": {...}}
          record the place and stage/merge draft answers. An explicit empty
          `draft_answers` ({}) CLEARS the stored draft, which is what "take it
          again" needs; a non-empty one is merged, so a staged choice from chat
          and the card's own answer both survive.
      {"dismiss": true}         set `dismissed_at` (the 24 h "Not now").
      {"keep_current": true}    set `completed_version = QUIZ_VERSION` without
                                touching a single setting or answer.
    """
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "send a JSON object"}
    on_pc = bool(here()) if here is not None else _here(peer, local)
    if not on_pc:
        return 403, {"ok": False, "pc_only": True, "error": PC_ONLY_PROGRESS}
    saved = _read_saved()
    at = time.time()
    if body.get("dismiss") is True:
        saved["version"] = SCHEMA_VERSION
        saved["dismissed_at"] = at
        if not _save_saved(saved):
            return _progress_not_saved()
        return 200, {"ok": True, "dismissed_at": at}
    if body.get("keep_current") is True:
        # "Keep current settings / Don't remind me again": one press, one POST,
        # no setter and no card. The answers are not touched - this is not a
        # quiz answer, it is the owner saying they are happy as they are.
        saved["version"] = SCHEMA_VERSION
        saved["dismissed_at"] = at
        saved["completed_version"] = QUIZ_VERSION
        if not _save_saved(saved):
            return _progress_not_saved()
        return 200, {"ok": True, "completed_version": QUIZ_VERSION,
                     "dismissed_at": at}
    qid = str(body.get("question") or "").strip()
    if not qid:
        return 400, {"ok": False,
                     "error": "say which question you are answering, with its "
                              "section and any answers so far, or dismiss the "
                              "offer, or keep the current settings"}
    q = _QUESTIONS_BY_ID.get(qid)
    if q is None:
        return 400, {"ok": False,
                     "error": f"{qid!r} is not one of the questionnaire's questions"}
    supplied_draft = body.get("draft_answers")
    if supplied_draft is not None and not isinstance(supplied_draft, dict):
        return 400, {"ok": False,
                     "error": "the answers must be one entry per question id"}
    where = dict(saved["in_progress"])
    if isinstance(supplied_draft, dict):
        cleaned = _clean_answers(supplied_draft)
        if supplied_draft:
            merged = dict(where.get("draft_answers") or {})
            merged.update(cleaned)
            where["draft_answers"] = merged
        else:
            where["draft_answers"] = {}
    section = str(body.get("section") or "")
    where["section"] = section if section in _SECTION_IDS else q["section"]
    where["question"] = qid
    started = where.get("started_at")
    supplied_started = body.get("started_at")
    if isinstance(supplied_started, (int, float)) and not isinstance(supplied_started, bool):
        started = float(supplied_started)
    if not isinstance(started, (int, float)) or isinstance(started, bool):
        started = at
    where["started_at"] = float(started)
    where = _clean_progress(where)
    if not where:
        return 400, {"ok": False, "error": "that progress could not be read"}
    saved["version"] = SCHEMA_VERSION
    saved["in_progress"] = where
    if not _save_saved(saved):
        return _progress_not_saved()
    return 200, {"ok": True, "in_progress": where}


def handle_get() -> tuple:
    return 200, state()


def handle_post_plan(body) -> tuple:
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "send a JSON object"}
    answers = body.get("answers")
    if not isinstance(answers, dict):
        return 400, {"ok": False,
                     "error": 'send {"answers": {...}} - one answer per question you '
                              "want to change"}
    out = plan(answers)
    return (200 if out.get("ok") else 400), out


def handle_post_apply(body, *, peer=None, local=None) -> tuple:
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "send a JSON object"}
    answers = body.get("answers")
    if not isinstance(answers, dict):
        return 400, {"ok": False,
                     "error": 'send {"answers": {...}, "confirm": true}'}
    # `peer`/`local` are the request's own addresses, read by install() the same
    # way owner-check.patch's wrappers read them and passed all the way down to
    # the existing setters. Loosening a rule and offering a reading tool are
    # PC-only: jarvis_asks_first.request_tier/request_tool_enable refuse from
    # another device and fail closed when they cannot tell. `peer is None` is
    # the project's documented IN-PROCESS convention (a direct call, no network
    # request) - never what a routed request should look like.
    out = apply(answers, confirm=body.get("confirm") is True,
                peer=peer, local=local)
    if out.get("tainted"):
        return 409, out
    if out.get("pc_only"):
        return 403, out
    if not out.get("confirmed"):
        return 400, out
    return (200 if out.get("ok") else 500), out


def handle_post_progress(body, *, peer=None, local=None) -> tuple:
    """POST /api/setup/progress - the thin route wrapper, same rules as
    `progress()`. It never calls `apply()` and never consults the taint latch."""
    return progress(body, peer=peer, local=local)


def install(Handler, *, origin_ok, token_ok, read_body):
    """Wire the four /api/setup routes onto the HUD's Handler. Every other
    request goes untouched. Origin and token are checked FIRST, exactly like
    every other route, and nothing is read before both pass."""
    if getattr(getattr(Handler, "do_POST", None), "_jarvis_setup", False):
        return "  setup      Setup questionnaire (already on)"
    # The welcome setup (jarvis_welcome.py, 2026-12-26: scan, presets as jobs,
    # downloads, tests) rides on this ONE call, so it adds no patch. It wraps the
    # handler FIRST, so these routes sit on top and pass every other request down
    # to it; its own install() checks origin and token first, like these routes.
    welcome = ""
    try:
        import jarvis_welcome
        welcome = "\n" + jarvis_welcome.install(Handler, origin_ok=origin_ok,
                                                token_ok=token_ok, read_body=read_body)
    except Exception as exc:
        welcome = (f"\n  welcome    NOT ON ({type(exc).__name__}) - the welcome setup is off"
                   "\n             until jarvis_welcome.py is back: run apply-patches.ps1 again")
    # Phone notes, reminders and chats coming back to the PC
    # (jarvis_phone_sync.py, 2026-12-27) rides on this call too, the same way.
    try:
        import jarvis_phone_sync
        welcome += "\n" + jarvis_phone_sync.install(Handler, origin_ok=origin_ok,
                                                   token_ok=token_ok, read_body=read_body)
    except Exception as exc:
        welcome += (f"\n  phone sync NOT ON ({type(exc).__name__}) - phone items stay on the phone"
                    "\n             until jarvis_phone_sync.py is back: run apply-patches.ps1 again")
    # The phone-and-PC version check (jarvis_match.py, 2026-12-27) rides on the
    # same ONE call, for the same reason: no patch of its own.
    try:
        import jarvis_match
        welcome += "\n" + jarvis_match.install(Handler, origin_ok=origin_ok,
                                               token_ok=token_ok, read_body=read_body)
    except Exception as exc:
        welcome += (f"\n  match      NOT ON ({type(exc).__name__}) - phone and PC versions are"
                    "\n             not compared until jarvis_match.py is back")
    get0 = getattr(Handler, "do_GET", None)
    post0 = getattr(Handler, "do_POST", None)

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        split = str(getattr(self, "path", "") or "").split("?", 1)[0].rstrip("/")
        if split != PATH:
            if get0 is None:
                return self._send(404, {"error": "not found"})
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get()
        except Exception as exc:
            code, out = 503, {"available": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        split = str(getattr(self, "path", "") or "").split("?", 1)[0].rstrip("/")
        if split not in ROUTES_POST:
            if post0 is None:
                return self._send(404, {"error": "not found"})
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception as exc:
            return self._send(400, {"ok": False, "error": type(exc).__name__})
        try:
            if split == PLAN_PATH:
                code, out = handle_post_plan(body)
            elif split == PROGRESS_PATH:
                # Cardless and gateless: where the owner is in the card. The
                # request's own addresses are passed the same way apply's are,
                # so the desktop-only rule is the same one (fail closed).
                peer = (getattr(self, "client_address", None) or ("",))[0]
                try:
                    local = self.connection.getsockname()[0]
                except Exception:
                    local = None
                code, out = handle_post_progress(body, peer=peer, local=local)
            else:
                # The request's own addresses, read exactly as the asks-first
                # and owner-check routes read them: the existing PC-only rules
                # must see where this request really came from, not the
                # in-process `None` convention (which says "this PC").
                peer = (getattr(self, "client_address", None) or ("",))[0]
                try:
                    local = self.connection.getsockname()[0]
                except Exception:
                    local = None
                code, out = handle_post_apply(body, peer=peer, local=local)
        except Exception as exc:
            code, out = 503, {"ok": False, "available": False,
                              "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_setup = True
    do_POST._jarvis_setup = True
    Handler.do_GET = do_GET
    Handler.do_POST = do_POST
    return ("  setup      Personalize Atlas questionnaire "
            "(GET /api/setup, POST /api/setup/plan, POST /api/setup/apply, "
            "POST /api/setup/progress)" + welcome)
