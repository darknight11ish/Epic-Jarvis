"""jarvis_settings_registry.py - "open" and "adjust" any setting, by voice or
chat, on either app.

NEW MODULE, shipped whole (no patch of its own). jarvis_quick.py (already
SHIPPED) is the only importer: its grammar matches "open web search" or
"turn on background learning" and calls straight into this file, which
calls straight into the EXACT function the matching UI toggle already
calls - the same route, the same tier check, the same approval card, the
same jarvis_owner_check.PC_ONLY_ACTIONS refusal. This file adds NO new way
to change a setting; it only gives the existing ways a second door, from
plain English. docs/JARVIS-API.md section 58.

THE OWNER'S SCOPE (their own words, confirmed 2026-09-27)
1. "Open" a settings screen/section is pure navigation - Atlas jumps the
   app to that screen; the owner still makes the change by hand if they
   want to. Safe by construction: SECTIONS below is read-only data, and
   opening one runs no code that could change anything.
2. "Adjust" a setting means calling the EXACT SAME function the UI toggle
   already calls - never a new, parallel mutation path. ADJUSTABLE below
   holds, for each covered setting, a reference to that existing function
   (imported lazily, so a backend missing one module just answers "not
   there yet" for that one setting rather than failing to import at all).
   A setting already gated by an approval card still raises one; a setting
   on jarvis_owner_check.PC_ONLY_ACTIONS still needs Windows Hello and still
   refuses from the phone - `peer`/`local` (the request's own address, read
   the same way owner-check.patch's do_POST wrapper reads them) are passed
   all the way down to the real gate (jarvis_asks_first.request_tier's and
   request_tool_enable's own `_here(here, peer, local)`), never invented
   and never given a laxer or stricter meaning than that function already
   has.

WHAT IS COVERED, AND WHAT IS NOT (said plainly - CLAUDE.md, "do not claim
more than the evidence supports")

SECTIONS covers every top-level settings.html card id (desktop) that also
has a home on the phone (Settings screen items share the SAME ids since the
2026-09-27 Settings-screen build - SettingsScreen.kt's own `item(key = ...)`
calls) - so ids read straight from both files, not guessed. A phone-only or
desktop-only place is marked in its `app` field, for `sections_for()` and
this file's own tests - but the ANSWER this file gives is the same
sentence on both apps ("Opening <name> in Settings."), because the backend
does not know which app is asking (`/api/chat`'s body carries no client
kind). Saying "open backups" on the phone opens its one Settings screen
AND scrolls to the real backup row it has there - Voice, Security,
Appearance and Backups are ordinary `item(key = ...)` rows on the phone,
same as on the desktop. Where a section is NOT a Settings row on the phone,
the phone decides for itself (jarvis-client's ui/OpenPlace.kt, 2026-09-27):
Help, Checks, Brain or "Atlas's voice" for the ones it has elsewhere -
including hardware, second-card, big-model and backend-supports, marked
"desktop" here but shown on the phone's Brain - and a plain "only on your
PC" line for the ones it has nowhere. Its OpenPlaceTest reads SECTIONS
from this file, so a new section needs a phone decision too. Said plainly here rather than
claimed as a feature: a per-app wording would need the backend to read
`X-Jarvis-Client` for this, which it does not do today.

ADJUSTABLE covers a dozen settings behind a SINGLE existing boolean or
choice function, picked because each already has a proven `handle_*`/
`request_*` entry point this file can call exactly as the REST route does:
  * web_search_provider  - jarvis_search.use()            (already a quick
                            path: jarvis_quick._web_search/_run_search; kept
                            registered here for "open web search" and so
                            this file's tests can check it end to end)
  * manner                - jarvis_manner.handle_set()      (already a quick
                            path: "from now on ..."; registered the same way)
  * background_learning   - jarvis_auto_learn.handle_post()
  * learn_sensitive_topics- jarvis_auto_learn.handle_post()
  * learn_paraphrase      - jarvis_auto_learn.handle_post()  (2026-11-02)
  * lights_without_card   - jarvis_asks_first.handle_lights()
  * ask_before_every_search - jarvis_search.request_ask_every_time()
  * web_search            - jarvis_search.request_enabled() (2026-09-30): OFF at once,
                            ON is one card (web_search_enable)
  * smartwatch_notifications - jarvis_watch_notify.request()
  * phone_notifications   - jarvis_phone_notifications.request() (2026-09-28)
  * screen_picture        - jarvis_screen_picture.request() (2026-09-29): ON is one card
  * headless_browser      - jarvis_browser_engine.request() (2026-09-29): ON is one card
  * topic mode            - jarvis_topics.set_mode() (2026-09-30): the four-choice
                            picker's own function. Stricter is at once; looser on a
                            private topic raises its ONE card (topic_loosen). "Switch
                            off my work topic" is ambiguous, so jarvis_quick opens the
                            picker instead of guessing (find_topic / set_topic_mode).
  * briefing_senders      - jarvis_briefing.handle_senders()
  * loosen_asks_first     - jarvis_asks_first.handle_tier()   (PC_ONLY_ACTIONS)
  * enable_reading_tool   - jarvis_asks_first.handle_tools()  (PC_ONLY_ACTIONS)

ANIMAL OPTIONS (2026-09-28, the owner's "Atlas can change any of them when
asked") are adjustable too, each through the exact function its switch
already calls - see "Animal options" at the end of this file:
  * the shared switches ("Keep the animal still", listening nods, focus
    buddy, small acknowledgements, petting, seasonal touches)
                          - jarvis_animal.set_switch()   (at once, no card)
  * the sun and moon      - jarvis_sky.handle_post({"show": ...})
  * the weather source    - jarvis_sky.handle_post({"weather": ...}): off
                            and Home Assistant at once; Open-Meteo raises
                            its ONE approval card, never skipped
  * sharpness and frame rate are per device, so the PC changes nothing:
    jarvis_quick.py names the change in X-Jarvis-Route (`face_tuning`) and
    the app that asked changes itself (jarvis_animal.step_device).

UNIVERSAL CONTROLS (2026-10-22, the owner's requirement: "make sure i can
turn off or adjust any function or feature or turn it on by typing it into
jarvis on either the desktop or android phone"). The tables above grew with
every switch and named choice whose control ALREADY existed but had no
spoken name - each setter calls the same function its control/route calls, so
its card, tier, stale-link and PC-only rules are unchanged:
  * the switches: chat history, "Write like me", the big model and its wiki /
    deep-question jobs, the second card's combined mode and its two
    bigger-model suggestion switches (BOOL_SETTINGS at the end);
  * the named choices (CHOICE_SETTINGS, "set <name> to <value>"): how long
    chats are kept (0/30/90/365 days), the captcha hand-off (stop early or
    keep offering), whether that window is brought to the front, voice speed,
    the built-in voice the pack really offers - by its own id, its picker
    label, or, for Ashby and Clara, the short name the owner says ("change
    your voice to Ashby", 2026-10-28) - and the focus presets (its
    apply still raises the one switch_model card it always did);
  * the sandbox and media-index switches now name their real Settings cards,
    so "is the sandbox on?" maps to the switch the page draws.

Multi-field boards that need a FILE PICKER, several values at once, or a
SECRET are still open-only, and each is named with its reason in
`jarvis_feature_guide.NO_COMMAND_REASON` (never a silent omission). An
ambiguous value is refused with the real options, never guessed.

Left OUT of "adjust", on purpose, said plainly rather than guessed at:
  * Accounts/API keys and the pairing token - a secret the owner should
    never be asked to say aloud (rule 3), Settings-only by owner decision
    (2026-10-22);
  * Restore backup - replaces memory, chat history, settings and notes with
    an older save; Settings-only by owner decision (2026-10-22) because a
    beginner owner saying the wrong thing by voice should not be one
    sentence away from it;
  * multi-field panels whose control needs a file/folder picked on the PC or
    several values at once (folders, spending layouts, backup folder, custom
    voice enrolment, per-face voice choices, hardware/model lane assignment,
    the appearance theme the desktop's own store owns): "open" reaches them,
    and their NO_COMMAND_REASON row says why a typed value cannot reach the
    same setter safely yet.
All of these are still "open"-only: SECTIONS jumps the app there.
  * `restore_backup` - also PC_ONLY_ACTIONS and already wired
    (jarvis_backup.py), but deliberately not offered as a spoken "adjust":
    it replaces memory, chat history, settings and notes with an older
    save, and a beginner owner saying the wrong thing by voice should not
    be one sentence away from that. Reachable only from Settings, by hand.
  * Everything jarvis_quick.py already answers through its OWN grammar
    with no need for a registry (timers, reminders, focus, media, "tell me
    when", the to-do list, ...) stays exactly as it is; this file is not a
    second version of any of that.

WRITTEN AGAINST test_settings_registry.py, which is the source of truth for
exact wording and exact refusal shapes - read it before changing either.
"""
from __future__ import annotations

import contextvars
import functools
import re
import threading
import uuid
from dataclasses import dataclass, field
from typing import Callable, Optional

#: A leading "the"/"my"/"a"/"an" is not part of a section's or a target's
#: name for matching purposes - jarvis_quick.py's own verb patterns
#: sometimes strip one before calling in here, sometimes do not.
_LEAD_ARTICLE = re.compile(r"^(?:the|my|a|an)\s+")


@functools.lru_cache(maxsize=8192)
def _bare(words: str) -> str:
    return _LEAD_ARTICLE.sub("", " ".join(str(words or "").split()))


def _choice_key(words: str) -> str:
    """A spoken value's identity: letters and digits only, lower case.

    Both a row's own labels/ids and the tail of a typed sentence go through
    this, so "American (female) - Heart", "american female heart" and
    "the American female Heart" are one choice. Punctuation is never part of
    a value - a person says the words, not the hyphens."""
    cleaned = " ".join(re.sub(r"[^a-z0-9]+", " ", str(words or "").lower()).split())
    return _LEAD_ARTICLE.sub("", cleaned)

# --------------------------------------------------------------------------
#   "Open": every settings screen/section this file knows how to name -
#   read-only data, no import, no side effect.
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Section:
    id: str                    # settings.html's id, and SettingsScreen.kt's item key
    names: tuple                # plain-English things the owner might call it
    app: str = "both"           # "both" | "desktop" | "phone"
    where: str = "settings"     # "settings" (Settings) or "brain" (the Brain/Mind)
    #: False for a row that is the FEATURE's own switch rather than a place to
    #: open. The two "open" matchers - jarvis_quick._settings_open and
    #: jarvis_open._section_for - then leave those words to the feature that
    #: already owns them instead of answering a Settings jump; `find_section`
    #: still names the section, because every Section must be nameable
    #: (test_settings_registry pins that).
    openable: bool = True


#: Desktop: jarvis-desktop/src/settings.html's own `<section class="card"
#: id="...">` ids (and its jump list's own grouping/labels). Phone: the ids
#: SettingsScreen.kt's LazyColumn already uses as `item(key = "...")`, or,
#: for a phone screen reached a different way (Brain, "Platform checks"),
#: the id it is reached BY on this list, kept the same as the desktop's
#: nearest equivalent so one spoken phrase works on both apps.
SECTIONS: tuple = (
    # "Set up Atlas" (2026-10-06): the first-run card at the top of the
    # desktop Settings screen, holding the five choices that matter on a
    # first run. Desktop only - the phone has no such page, so OpenPlace.kt
    # lists it PC-only and the phone answers "only on your PC".
    # "set up atlas" joined 2026-11-13 (the visible-only rename): the card's
    # own heading and jump link now say Atlas, and the owner may call it that.
    # Its old "jarvis" spelling left with the 2026-12-20 rename (the owner wants
    # the old name gone, not kept as an alias); `test_self_portrait` pins
    # the FIRST alias.
    Section("first-run", ("set up atlas", "first run setup", "the setup page",
                          "getting started with atlas"),
            app="desktop"),
    # "Phone settings backup" (2026-11-13, the copy-over wave; PR #1233): the
    # phone's own Settings row that seals THIS phone's settings into a
    # password-locked file and restores them. Phone only - the PC's Backups
    # card is a different file with a different recovery code and cannot read
    # or write this one (docs/ARCHITECTURE.md section 8 records the one-sided
    # decision). It is a Section because the feature row's own words name it
    # ("Settings, Phone settings backup"), and a feature's Settings place has
    # to be a place the registry can prove; it is deliberately given NO menu
    # entry (`test_menu_visibility.py`'s `inside` list), so the row is always
    # drawn - hiding the only place that saves and restores this phone's
    # settings could strand the owner.
    Section("phone-backup", ("phone settings backup", "back up my phone settings",
                             "restore my phone settings"), app="phone"),
    # "Personalize Atlas" (Wave B, 2026-11-03): the setup questionnaire, now 25
    # questions in seven sections in the SAME card. BOTH apps - the desktop card
    # is settings.html's id="setup-questionnaire", and the phone has its own
    # READ-ONLY row with the same item key (SettingsScreen.kt). Opening it is
    # pure navigation on either app; applying is the PC's step, where every
    # loosening change raises its own existing approval card
    # (docs/ARCHITECTURE.md section 8).
    #
    # THE ID STAYS "setup-questionnaire": it is the card's own id, and OpenPlace
    # and both apps reach it by it. Only the WORDS a person says grew, and they
    # are what `jarvis_quick._settings_open` -> `find_section` resolves, so "open
    # personalize jarvis" and "open the setup quiz" reach the same card with no
    # new intent and no new place.
    Section("setup-questionnaire", ("first time setup", "the setup questionnaire",
                                    "the setup questions", "how atlas behaves",
                                    "personalize atlas", "customization quiz",
                                    "setup quiz", "retake setup quiz"),
            app="both"),
    # The welcome setup (2026-12-26, JARVIS-API section 275): settings.html's
    # id="welcome-setup"; the phone draws it inside the setup-questionnaire row
    # (MenuPlaces.SETTINGS_ALIAS maps it there).
    Section("welcome-setup", ("welcome setup", "the welcome setup", "the hardware scan",
                              "scan this pc", "presets as jobs"),
            app="both"),
    # "Reading texts" (the owner's decision of 2026-12-26; jarvis_texts.py): the
    # phone's own switch. Phone-only: the texts are on that phone.
    Section("read-texts", ("reading texts", "the reading texts switch", "my text settings"),
            app="phone"),
    Section("connection", ("connection", "the connection settings", "where atlas is running")),
    # Paired devices (docs/PAIRING-DESIGN.md section 7.2): a card on both apps
    # (settings.html id="devices"; the phone's item(key = "devices")).
    Section("devices", ("devices", "paired devices", "my devices", "my paired devices")),
    # "the faq" / "frequently asked questions" / "help" were here until
    # 2026-10-08, naming the Settings card "Help and FAQ" (settings.html
    # id="faq"). That card was a SECOND way in to the same help the Brain
    # answers, and the owner folded it into one place: the desktop questions
    # moved to the Brain's "Tutorials and the FAQ" (jarvis-desktop/src/
    # desktop-help.js) and the card is gone, so there is no `faq` section left
    # for "open the faq" to name. The questions BOTH apps answer were never
    # this card - the backend serves those at GET /api/faq, exactly as before.
    Section("appearance-card", ("appearance", "the theme", "how atlas looks", "the face",
                                "the face studio", "face studio",
                                "faces", "the faces", "face models", "the face models",
                                "the faces window", "faces window")),
    # "Approval cards" (the owner's request of 2026-10-09): how much of an
    # approval card is shown at first - "Start short" with an "Explain more"
    # control, or "Always show everything".
    #
    # Both apps since 2026-12-20: settings.html has its card (id="approval-cards")
    # and the phone its row; the setting itself is the PC's (GET/POST /api/card-prefs).
    Section("approval-cards", ("approval cards", "the approval cards",
                               "how much of a card is shown", "explain more",
                               "the explain more button", "cards read short",
                               "the short summary")),
    # "Animal options" (2026-09-28): every animal-face option in one place.
    # Desktop: its own card in settings.html. Phone: inside Appearance, so
    # the phone's Settings scrolls to its Appearance row (SettingsScreen.kt
    # SETTINGS_ITEM_INDEX), whose button opens it.
    Section("animal-options", ("animal options", "the animal's options", "animal settings",
                               "the animal's settings", "the animal settings")),
    Section("voice", ("voice", "voice settings", "my voice", "how atlas listens")),
    Section("manner", ("how atlas talks", "manner", "warm and brief", "plain mode")),
    # Coaching (2026-12-12, jarvis_coaching.py): the push dial (off / gentle /
    # firm) and the pause for every habit and goal nudge. A card in Settings on
    # BOTH apps - the desktop's settings.html id="coaching" and the phone's
    # SettingsScreen.kt item(key = "coaching").
    Section("coaching", ("coaching", "the coaching settings", "coaching settings",
                         "the push dial", "push dial")),
    # "A new conversation starts after" (the audit of 2026-10-08): how long a
    # conversation can sit idle before the next message starts a new one - the
    # one timing the owner could not change anywhere. It is a CLIENT-SIDE
    # choice: the PC serves no route for it (`jarvis_limits.py` says so in its
    # own words), so this is "open"-only. Opening it jumps the app to its own
    # Settings row, where the five choices are made by hand; there is no spoken
    # "adjust", on purpose - there is no existing function to call, and a
    # spoken change would have to be a new, parallel mutation path.
    Section("idle-new", ("a new conversation starts after", "when a new conversation starts",
                         "new conversation timing", "how long a chat stays open",
                         "how long before a new chat", "the quiet minutes",
                         "the idle timeout")),
    # "How full is this chat" (2026-12-13, jarvis_chat_fullness.py): its own
    # section id so its switch is its own feature row, but drawn INSIDE the
    # "A new conversation starts after" card on both apps (the desktop's
    # `<div id="chat-fullness">` in #idle-new; the phone's idle-new item,
    # aliased in SETTINGS_ITEM_INDEX like animal-options is to appearance).
    Section("chat-fullness", ("the chat fullness settings", "how full is this chat")),
    Section("briefing-settings", ("the morning briefing", "briefing settings")),
    Section("shortcuts", ("shortcuts", "keyboard shortcuts", "hotkeys"), app="desktop"),
    Section("security", ("security", "app lock", "windows hello")),
    # "Learning" (2026-10-28, the settings audit's G1). The two learning
    # switches had a real route and a spoken name but no Settings card on
    # either app: they lived only in Brain -> Memory -> Learning, which is why
    # SETTINGS_GAPS recorded them. The card is drawn by learning-settings.js
    # from the SAME two routes the Brain and the typed sentence use.
    Section("learning", ("learning", "the learning switches", "background learning",
                         "automatic learning", "learn automatically",
                         "what atlas learns")),
    # "Wi-Fi reconnect" (2026-11-08, the owner's ask: a feature that defaults on,
    # changeable in Settings or chat, that every 2 hours while this PC has no
    # internet asks Windows to reconnect to a saved password-protected Wi-Fi
    # network it already knows). DESKTOP ONLY by nature: it repairs THIS PC's own
    # Wi-Fi link, so the phone neither shows nor changes it (ARCHITECTURE section
    # 8; tools/check_parity.py carries the route as deliberate). The card is
    # drawn by wifi-reconnect-settings.js from the same route the chat sentences
    # read and write.
    Section("wifi-reconnect", ("wi-fi reconnect", "wifi reconnect",
                               "the auto wi-fi reconnect",
                               "reconnect wi-fi automatically",
                               "automatic wi-fi reconnection"), app="desktop"),
    # A second voice program (VoiceStudio), 2026-11-13: settings.html's
    # id="voicestudio" card. The card is the honest row the awareness audit's
    # GAP-9 asked for - the switch itself is typed (one change_own_config card
    # on, instant off), and the card says so until the Tauri command that would
    # give it a checkbox exists.
    Section("voicestudio", ("voicestudio", "voice studio", "the second voice program",
                            "a second voice program"), app="desktop"),
    Section("voices", ("atlas's voice", "atlas's voices", "custom voices",
                       "how atlas sounds")),
    Section("web-search", ("web search", "search settings", "the search provider")),
    Section("account-secrets", ("accounts", "account secrets", "credentials"), app="desktop"),
    # "Chatbot API keys" (docs/ACCOUNT-KEYS-DESIGN.md steps 1-2, 2026-10-06):
    # the six API services the chatbot driver can use, each key typed on the
    # PC and written straight into Windows Credential Manager. Desktop only -
    # the phone is never asked for an account secret.
    Section("chatbot-api-keys", ("chatbot api keys", "the api keys",
                                 "chatbot keys", "my api keys"), app="desktop"),
    # "Hardware and models" (corrected 2026-10-10, the parity audit): this said
    # "desktop" while `backend/jarvis_menus.py` said both and the phone drew
    # the plate - the disagreement §6.3 of the audit found. The phone HAS this
    # section: BrainScreen.kt `item(key = "hardware")`, menu
    # `settings.hardware`, drawn by HardwarePlate.kt. What is desktop-only is
    # the memory bars, the "Details" arithmetic, Copy and the Modelfile, which
    # ARCHITECTURE section 8 keeps off the phone - a limit of the section, not
    # of its existence.
    Section("hardware", ("hardware and models", "hardware", "graphics cards"), app="both"),
    # "Focus presets" (the owner's preset selector, 2026-10-18): the card
    # settings.html carries above "Hardware and models", showing the five
    # presets the PC sends. DESKTOP ONLY for now - the phone's equivalent
    # selector is not on this tree, and OpenPlace.kt must not claim it. When
    # the phone lands its selector this becomes `app="both"` in the same
    # one-word way the approval-cards row above says.
    Section("focus-presets", ("focus presets", "the focus presets", "presets",
                              "the preset selector", "choose a focus preset",
                              "what are you about to work on"), app="desktop"),
    # "Startup preset" (2026-11-22, the startup-preset settings PR): the preset
    # Atlas loads by itself when it starts - the focus presets plus "No
    # preset". The Settings CARD is the desktop's (settings.html
    # id="startup-preset", written through the narrow `set_startup_preset`
    # command in focus_presets.rs), so this row stays app="desktop" the same
    # way the focus-presets row above does: the phone has no Settings row for
    # either. Since 2026-12-12 the phone sets it too, from its own "Load at
    # start-up" rows under the focus presets inside the Brain's Hardware plate
    # (FocusPresetsPlate.kt), posting the same ONE route
    # (/api/work/startup-preset): setting one raises the PC's one card,
    # clearing is instant. OpenPlace.kt opens that plate for this id, and
    # tools/check_parity.py classifies the route "ported".
    Section("startup-preset", ("startup preset", "the startup preset",
                               "the preset atlas starts with",
                               "which preset atlas starts with",
                               "the start-up preset"), app="desktop"),
    # "Your second graphics card" (corrected 2026-10-10, the parity audit): the
    # phone has SecondCardPlate.kt - all four rows, `MenuPlaces.INSIDE` - under
    # the same menu id `settings.second-card`, which `jarvis_menus.py` already
    # marks both. The phone cannot create the second card's own copy of Ollama
    # or measure the card, and arch/ARCHITECTURE section 8 says so; the section
    # itself is on both apps.
    Section("second-card", ("the second graphics card", "second card", "second gpu"),
            app="both"),
    # "Big model (slow)" (corrected 2026-10-10, the parity audit): the phone has
    # BigModelPlate.kt, menu `settings.big-model`, marked both in
    # `jarvis_menus.py`. The phone can switch it on and off like the desktop;
    # `colibri` itself runs on the PC.
    Section("big-model", ("the big model", "big model settings"), app="both"),
    Section("folders", ("folders atlas may look in", "folders", "the notion export")),
    Section("backup", ("backups", "backup settings")),
    Section("free-space", ("free up space", "the free up space card", "storage cleanup")),
    # "Updates" (corrected 2026-10-10, the parity audit): the phone HAS its own
    # update card - net/UpdateCheck.kt, platform/UpdateChecker.kt and the
    # "Check for new versions" row on Platform checks (ReadinessScreen.kt, item
    # "this-app"), which is where OpenPlace.kt sends "open updates". Each app
    # checks its own release page. `jarvis_menus.py`'s `settings.updates` is
    # both for the same reason. `tool-updates` below really is the PC's.
    # "What's built and tested" (2026-12-30): desktop Settings; the phone draws it
    # on Brain (RoadmapPlate.kt).
    Section("atlas-status", ("what's built and tested", "built and tested", "testing status"), app="both"),
    Section("updates", ("updates", "app updates"), app="both"),
    Section("tool-updates", ("tool updates", "check for tool updates"), app="desktop"),
    Section("more-options", ("more options", "startup and logs"), app="desktop"),
    Section("start-jarvis", ("starting atlas for you", "start atlas automatically"),
            app="desktop"),
    Section("permissions", ("atlas permissions", "the permissions page", "access at a glance")),
    Section("asks-first", ("what asks first", "asks first settings")),
    # "Allow, ask or block" (2026-12-19, jarvis_asks_first.rule_for): its own
    # card on the desktop; on the phone it is drawn inside the "asks-first"
    # row, so OpenPlace.kt sends it there.
    Section("action-rules", ("allow ask or block", "allow, ask or block",
                             "run freely or block", "block an action")),
    Section("prompt-coach", ("prompt coach settings", "the prompt coach page")),
    # Hands off, you take over (2026-12-19, jarvis_hands_off.py): it listens to
    # the PC's own mouse and keyboard, so its card is the PC's alone.
    Section("hands-off", ("hands off settings", "the hands off page",
                          "you take over settings"),
            app="desktop"),

    # Show me where to click (2026-12-13, jarvis_show_where.py): the outline is
    # drawn on the PC's own screen, so its card is the PC's alone.
    Section("show-where", ("show me where to click settings", "the show me where to click page"),
            app="desktop"),
    # Search everywhere (2026-12-13, jarvis_search_everywhere.py): its four
    # switches, one card on each app.
    # Reading new things (2026-12-26, jarvis_reading_log.py): when Atlas looks,
    # what it does with what it finds, and re-reading with a better model.
    Section("reading-new", ("reading new things", "reading new things settings",
                            "what atlas reads")),
    Section("search-everywhere", ("search everywhere", "search everywhere settings",
                                  "the search everywhere page")),

    # Routines you say once (2026-12-13, jarvis_routines.py): the saved
    # routines and the switch that runs them, one card on each app.
    Section("routines", ("routines settings", "the routines page", "my routines page")),
    # Hands-free mode (2026-11-04, the owner's own request; jarvis_handsfree.py,
    # JARVIS-API section 191): the PC's own Settings card. `app="desktop"` until
    # the phone lane's own Settings row lands, so "open hands-free" opens the
    # one card that exists today and the phone is told nothing it cannot do.
    Section("handsfree", ("hands-free mode", "hands free mode", "hands-free settings",
                          "the hands-free page"), app="desktop"),
    Section("reach", ("what atlas can reach", "what atlas can access")),
    # The skills menu (2026-11-02, JARVIS-API section 178): the PC's Settings
    # card that lists the skills Atlas may follow, installs one from a folder
    # or a .zip, imports what is in %USERPROFILE%\.hermes\skills, turns one
    # off and back on, and edits one. `app="desktop"` because every door that
    # writes runs on the PC: the scanner, the ONE approval card and the files
    # are all there. The phone keeps the list and Remove it always had, and
    # docs/ARCHITECTURE.md section 8 records that one-sided slice.
    Section("skills-menu", ("skills", "the skills menu", "my skills",
                            "hermes skills", "install a skill"),
            app="desktop"),
    # "Data and maths sandbox" (LM-1C, 2026-10-18): the switch that offers the
    # small read-only Python tool to the AI model. A card on the desktop and a
    # row on the phone, both drawn from GET /api/sandbox, so the two apps say
    # the same words and only a person's approved card flips it.
    Section("sandbox", ("the data sandbox", "the data and maths sandbox",
                        "the python sandbox", "the sandbox")),
    # "Searchable recordings and videos" (F5 S2, the owner's decision of
    # 2026-10-19: readable transcript text kept, ON by default). A card on the
    # desktop drawn from GET /api/media-index; the phone has NO card yet, so
    # this Section is app="desktop" (the phone's own OpenPlace.kt answers
    # "only in Atlas on your PC"), and docs/ARCHITECTURE.md section 8 records
    # that follow-up. The spoken switch is the BoolSetting later in this file,
    # so "open searchable recordings" opens the right place on the PC.
    Section("media-index", ("searchable recordings",
                            "searchable recordings and videos",
                            "the recording index", "the media index",
                            "the recordings index"), app="desktop"),
    # "Limits and frequency" (2026-10-08): the numbers the owner can change,
    # ONE table on the PC (backend/jarvis_limits.py) behind one read route and
    # one write route (limits-read.patch + limits-settings.patch). BOTH apps
    # have a screen for it - the PC's Settings card (src-tauri/src/limits.rs,
    # src/limits-settings.js) and the phone's Settings row
    # (ui/screens/LimitsPlate.kt, item "limits") - so this is ONE entry,
    # app="both", carrying both sets of words.
    Section("limits", ("limits", "the limits", "limits and frequencies",
                       "limits and frequency",
                       "limits and how often atlas does things",
                       "how often atlas does things"),
            app="both"),
    Section("email-sending", ("sending email", "email sending settings")),
    # "About Atlas" (corrected 2026-10-10, the parity audit): the phone HAS
    # this card - FaqScreen.kt's `AboutCard()` at the end of Help, reached by
    # "open about" (OpenPlace.kt) - so it is on both apps, and
    # `jarvis_menus.py`'s `settings.about` is both for the same reason.
    Section("about", ("about atlas", "about"), app="both"),
    # "Hang and crash notes": inside "More options" on the desktop (its own
    # <section id="crash-notes">). The phone has no such list - its own
    # crash screen only appears after a crash - so OpenPlace.PC_ONLY says so.
    Section("crash-notes", ("crash notes", "hang and crash notes", "the crash notes"),
            app="desktop"),
    # "What this backend supports" (corrected 2026-10-10, the parity audit):
    # this said "desktop" while `jarvis_menus.py` said both AND the phone drew
    # the plate - BrainScreen.kt `item(key = "capabilities")`, menu
    # `settings.backend-supports` - which the audit's section 6.3 found. Only
    # the capability LIST is read (the app branches on it); nothing here is a
    # desktop-only control.
    Section("backend-supports", ("what this backend supports", "backend capabilities"),
            app="both"),
    Section("watch-notify", ("smartwatch notifications", "watch notifications"),
            app="phone"),
    # The phone's Quick Settings tiles (SettingsScreen.kt item "quick-tiles").
    Section("quick-tiles", ("quick tiles", "quick settings tiles", "the quick tiles"),
            app="phone"),
    # "File from your PC" (2026-10-31, the owner's ask; Gemini Q7;
    # docs/JARVIS-API.md section 172; SettingsScreen.kt item "files",
    # SettingsJump.kt "File from your PC", SendFilePlate.kt): the ONE file
    # Atlas sent to this phone after its own approval card, with View and
    # Save to Downloads. PHONE ONLY on purpose (docs/ARCHITECTURE.md
    # section 8): a Windows PC has no reason to fetch a file it already has,
    # and the desktop's half of the feature is the CHAT REQUEST and the same
    # approval card - it has no Settings card for this row, so the app field
    # is "phone", never "both".
    Section("files", ("file from your pc", "files from your pc",
                      "a file from my pc", "the file atlas sent",
                      "downloads from atlas"),
            app="phone"),
    # "Screen refresh rate" (2026-10-09): the rate the PANEL is asked to run at
    # while Atlas is on screen (jarvis-client's SettingsScreen.kt item
    # "screen-rate"; data/ScreenRate.kt, ui/screens/ScreenRatePlate.kt).
    # Phone-only: the rates come from that phone's own
    # Display.getSupportedModes(), which a desktop does not have, so there is no
    # desktop row and none is invented. Not the animal's frame rate - that lives
    # in the face editor under "appearance-card" and is how often the animal is
    # DRAWN; ScreenRate.kt's own doc says why the two must never be merged.
    Section("screen-rate", ("screen refresh rate", "refresh rate", "the refresh rate",
                            "screen rate", "the screen refresh rate"),
            app="phone"),
    # "Floating Atlas" (2026-09-27): the phone's own Settings row
    # (SettingsScreen.kt's `item(key = "floating-avatar")` - saved on that phone
    # only, so it needs no `canAct` gate). It had NO section here until
    # 2026-10-08, although `features/features.json` claims
    # `settings.floating-avatar`: `jarvis_quick._run_settings_open` reads such an
    # id through `section_by_id`, and the fallback says the raw id, so "open
    # Floating Atlas" answered "Opening floating-avatar in Settings." and named
    # a place neither app could find. The new check in
    # test_settings_registry.py keeps the next one from going missing the same
    # way.
    #
    # The section stays the PHONE's (2026-10-29, the settings wrong-app audit's
    # finding 6): the PC has the same feature as the "Floating face" toggle
    # inside Appearance (settings.html's `floating-enabled`), but it has no
    # section of its own - the PC's control is a row of Appearance, which has
    # its own section and id. `app` here says which app draws this SECTION, so
    # "both" would claim a desktop card that does not exist.
    Section("floating-avatar", ("floating atlas", "the floating face",
                                "the floating avatar", "the bubble"),
            app="phone"),
    # "Picture-in-picture" (2026-10-30, docs/PIP-DESIGN.md; the owner's settled
    # design of 2026-10-11, §9): Android's own PiP window - a small Atlas that
    # stays on screen while the owner uses other apps, showing the face and the
    # answer, the conversation, or Atlas Live. Its own Settings row next to
    # Floating Atlas (§9.3) and the two may both be on (§2.2); the mode is
    # saved on this phone only, so it needs no `canAct` gate and nothing about
    # it reaches the PC.
    #
    # PHONE ONLY, and the platform is the reason: picture-in-picture is an
    # Android window over other APPS. The desktop's nearest equivalent is the
    # floating face over other windows (`docs/JARVIS-API.md` §57) - a window of
    # the app's own, not an OS-managed miniature of the whole activity, and it
    # has no Settings card of the same name. `app="both"` would claim a desktop
    # card that does not exist, which is the exact class of mistake
    # `test_settings_registry.py`'s wrong-app audit exists to catch (and §8 of
    # docs/ARCHITECTURE.md records the one-sided decision).
    Section("pip-mode", ("picture in picture", "picture-in-picture", "pip",
                         "the small window", "the little window over other apps",
                         "the floating window"),
            app="phone"),
    Section("phone-notify", ("phone notifications", "reading phone notifications",
                            "notifications on my phone"), app="phone"),
    # "Look at this and Watch with me" (2026-09-29: its own card on the
    # desktop, holding the Never look at list and picture mode; on the phone
    # its own Settings row for picture mode).
    Section("screen-look", ("look at this and watch with me", "look at this", "watch with me", "looking at my screen",
                            "watch with me settings", "the screen settings")),
    # "Docker" (the owner's request of 2026-10-09: "add more docker integration
    # into jarvis that can be toggled with settings inside both the android app
    # and desktop program"; docs/DOCKER-INTEGRATION-DESIGN.md). Docker is used
    # for exactly one thing today - SearXNG, the default web-search provider
    # (jarvis_search.py:121-122, needs_docker at :1303) - and it is started by
    # hand. This is the section for managing that: the containers on Atlas's
    # own list (jarvis_docker.py's SERVICES), their state, and a start or stop
    # for one. A card on the desktop and a Settings row on the phone, both fed
    # by the same words from the PC - `jarvis_docker.WORDS`, one table.
    Section("docker", ("docker", "docker settings", "the containers", "containers")),
    # The headless browser, Obscura (2026-09-29): its own card on the desktop
    # and its own Settings row on the phone - the switch, which browser Atlas
    # uses, and the install line.
    Section("browser-engine", ("headless browser settings", "which browser atlas uses",
                               "browser settings", "the browser settings")),
    # "Pictures" (the owner's decision of 2026-09-27; pictures.patch,
    # JARVIS-API section 129): "Making pictures", which program on this PC draws
    # them (ComfyUI or stable-diffusion.cpp - a setting with named supported
    # values, never guessed at), the folder the pictures are kept in and its
    # size, and the gallery. Desktop-only as a Settings CARD: the phone reaches
    # the same gallery through the Brain's Pictures plate, and it has no drawing
    # program of its own to configure.
    Section("pictures", ("pictures", "making pictures", "the pictures",
                         "my pictures", "the picture gallery", "drawing pictures"),
            app="desktop"),
    # "When the phone does not answer" (2026-10-08): how long the captcha
    # hand-off stays on offer (jarvis_handoff_mode.py; the owner's own decision
    # of that day, "make this a setting for both options with 1 as the default").
    # A card on the desktop and a Settings row on the phone, both fed by the
    # same words from the PC.
    Section("handoff", ("when the phone does not answer", "the captcha hand-off",
                        "how long the hand-off stays on offer", "solve it here settings")),
    # "When a captcha stops Atlas" (2026-10-09): what a captcha does about the
    # browser window it is blocking (jarvis_handoff_front.py; the owner's own
    # decision of that day, "1 by default with the option for 2 in the settings
    # of Atlas"). A card on the desktop and a Settings row on the phone, both
    # fed by the same words from the PC - the same shape as the row above, and
    # deliberately its own id: this is a different question (does the window
    # come forward) from that one (how long the phone may watch it).
    Section("handoff-front", ("when a captcha stops atlas", "the captcha window",
                              "does the browser window come to the front",
                              "bring the window to the front", "leave it where it is")),
    # "Show or hide menus" (2026-09-30): a card on the desktop and Settings row on the phone.
    Section("menu-visibility", ("menu visibility", "show or hide menus", "hidden menus",
                                "the menus", "menus")),
    # "The big HUD window" (the owner's request of 2026-10-06): the one switch
    # that shows or hides the "Open the Atlas bar" button in the big "Jarvis"
    # window. Desktop only - the phone has no such row, so OpenPlace.kt lists it
    # PC-only. Cosmetic, so it is "open"-only here: the change itself is made by
    # the page (jarvis-desktop/src/hud-window.js, in this computer's
    # localStorage) the moment the switch is clicked, with no route, no approval
    # card and nothing for a spoken "adjust" to call - the same treatment the
    # floating face and "Interrupt Atlas while it talks" get.
    Section("hud-window", ("the big hud window", "big hud window", "the hud window",
                           "hud window", "the big atlas window", "big atlas window"),
            app="desktop"),
    # Spending (2026-09-30): the phone draws this plate itself (BrainScreen.kt
    # `item(key = "spending")`, menu `settings.spending`, which
    # `contract/menu-cases.json` marks available on the phone, and
    # OpenPlace.kt sends "open spending" there). Corrected from "desktop" to
    # "both" on 2026-10-10 (the parity audit): only the bank-file layouts and
    # the categories editor are the PC's (SpendingPlate.kt says "Set up on the
    # PC"); the summaries themselves are on both.
    Section("spending", ("spending", "spending settings", "my spending", "bank files"),
            app="both"),
    # Notifications (2026-10-01): the PC's card, per kind - alarms, reminders,
    # the briefing and the captcha hand-off each on or off, plus quiet hours and
    # a Test button (notifications-settings.js; the toasts themselves are raised
    # in Rust, src-tauri/src/notifications.rs, which is why the choices are
    # pushed to it). The phone's own Android per-channel screen is separate
    # (strings.xml "channel_alarm", "channel_schedule", "channel_approval",
    # "channel_handoff" - one per kind, which is what the owner asked for on
    # 2026-09-30: "per kind: on/off, style, Test button, quiet hours").
    #
    # BOTH since 2026-10-29 (the settings wrong-app audit's finding 7), which is
    # not the "both" the 2026-10-09 settings-coverage audit cleared: the phone's
    # "Notifications from Atlas" row draws SettingsScreen.kt's PcNotifySection -
    # the SAME seven kinds, read and written through the one limits route, every
    # row saying "(on your PC)". Its OpenPlace.PC_ONLY entry stays, because that
    # answers where the CARD is, not what the phone can change.
    Section("notifications", ("notifications", "notification settings", "desktop notifications"),
            app="both"),
    # "To-do list carry-over" (2026-11-02, the todo-carry-over lane; JARVIS-API
    # section 179). The owner chose BOTH ways of showing the to-do list, with
    # full daily rollover as the default, and this Section is the card that
    # changes it. A card of its own on the desktop
    # (settings.html#todo-carryover, src/todo-carryover-settings.js), drawn from
    # GET /api/schedule and written through the SAME POST /api/schedule/act
    # {"do": "todo_mode"} a spoken sentence reaches - so a tap and a sentence
    # cannot disagree, and no approval card is raised either way because it
    # moves no item.
    #
    # BOTH, but with no phone row of its own: the phone draws the same two
    # choices INSIDE its Limits row (SettingsScreen.kt's TodoCarryoverSection
    # under LimitsSection), so "open the to-do list carry-over" on the phone
    # lands there - OpenPlace.kt maps this id to the phone's "limits" item.
    # That is also why contract/feature-controls.json records in_phone_settings
    # false: the evidence list only sees rows keyed by this id, and the phone
    # has no such row by design, not by omission.
    Section("todo-carryover", ("to-do list carry-over", "the to-do carry-over",
                               "the to-do list mode", "the to-do list's own day")),
    # "All features and abilities" (2026-10-22, #749): the phone's directory of the
    # 140 features. PHONE ONLY, and the reason is the same one the desktop page
    # gives: the desktop's own directory card has NO `<section class="card" id>`
    # (settings.html says so beside the card - it is a generated, read-only index,
    # not a settings section, and it calls nothing). The phone's directory is a
    # real `item(key = "all-features")` row (SettingsScreen.kt), so "open all
    # features and abilities" can name it there; a phone-only row therefore, like
    # "Approval cards" and the notification rows above. It changes nothing.
    Section("all-features", ("all features and abilities", "all features",
                             "abilities and commands", "the feature directory"),
            app="phone"),
    # "Atlas Calendar" (2026-10-29, both apps since 2026-10-30; the owner's
    # ask: a full calendar of Atlas's own, ON by default, "disableable in
    # Settings"; JARVIS-API section 168; backend jarvis_local_calendar.py).
    # BOTH apps now draw it, and each in its own idiom: the phone's row is a
    # real `item(key = "calendar")` on SettingsScreen.kt
    # (CalendarSettingsPlate.kt), the desktop's is the "Atlas Calendar" card in
    # settings.html (src/calendar-settings.js), and the two reach the SAME value
    # through the same route (POST /api/calendar/settings, one field) - the phone
    # directly, the desktop through the `calendar_settings` command
    # (src-tauri/src/calendar_settings.rs), which also drops the calendar's
    # events from the read so the Settings page cannot see an event at all.
    # `app="both"` was made true by that card, not by a copy of the phone's row.
    # The switch itself is the PC's (`calendar-settings.json` beside the other
    # little settings files, no file = on), so both apps read one value, and OFF
    # never deletes an event.
    #
    # (2026-10-29, the chain integration) NOT A PLACE TO OPEN. "open my
    # calendar" is the feature's own sentence: `jarvis_open.py` answers it with
    # `open_app` (docs/JARVIS-API.md section 21.13 says so - "'Open my calendar'
    # still opens it"), and this row is the switch that turns the feature back
    # on rather than the calendar itself. So `openable=False`: the two "open"
    # matchers leave those words to the feature that already owns them, while
    # `find_section` still names the row (every Section must be nameable) and
    # the typed switch ("turn off the Atlas calendar") still reaches it.
    #
    # The names stay, and "the calendar" is in them on purpose for
    # `tools/check_feature_controls.py`: it decides whether the desktop has this
    # section by looking for those words in settings.html - which now carries
    # the "Atlas Calendar" card's own title and sentence - so this row records
    # in_desktop_settings true in contract/feature-controls.json.
    Section("calendar", ("the calendar", "atlas calendar", "my calendar",
                         "appointments"),
            app="both", openable=False),
    # "Protected from Atlas" (2026-10-31, the owner's request): the list
    # of folders, files and programs Atlas may not touch. A card on the
    # desktop (settings.html id="protection", src/protected-settings.js)
    # and a row on the phone with the SAME item key (SettingsScreen.kt) -
    # the ids match because SettingsScreen.kt's own item(key = ...) is the
    # phone id, so one Section names both. Opening it is pure navigation
    # on both apps; adding is the PC's pickers or a chat request with ONE
    # card, and removing asks ONE card whichever app asks.
    Section("protection", ("protected from atlas", "the protected list",
                           "protected items", "what atlas may not touch"),
            app="both"),
    # "Limits and how often Atlas does things" (2026-10-08): the limits and
)

#: id -> Section, for a direct lookup once a name has matched.
_BY_ID = {s.id: s for s in SECTIONS}


def section_by_id(section_id: str) -> Optional[Section]:
    return _BY_ID.get(section_id)


def sections_for(app: str) -> tuple:
    """Every Section this `app` ("desktop" or "phone") actually has."""
    return tuple(s for s in SECTIONS if s.app in ("both", app))


def find_section(words: str) -> Optional[Section]:
    """The one Section `words` (already lower-cased and tidied, as
    jarvis_quick.normalise() leaves a sentence) names, or None - never a
    fuzzy guess: an exact alias (a leading "the"/"my"/"a"/"an" ignored
    either side), because "open settings" said with the wrong noun should
    say so, not jump somewhere unexpected."""
    bare = _bare(words)
    if not bare:
        return None
    for s in SECTIONS:
        if bare == _bare(s.id.replace("-", " ")) or any(bare == _bare(n) for n in s.names):
            return s
    return None


# --------------------------------------------------------------------------
#   "Adjust": a small, real function per setting - never a new one.
# --------------------------------------------------------------------------


@dataclass
class Outcome:
    """What happened, in the owner's own words - never invented here; every
    `said` is read straight off the real function's own return value."""
    ok: bool
    said: str
    waiting: bool = False       # a card is up; nothing changed yet
    refused_pc_only: bool = False
    #: The action receipt the setting's OWN module wrote for this change, when
    #: it writes one (the Anti-Slop filter does: `jarvis_antislop._change`
    #: records a row and hands its id back). "" means "no row was written".
    #: Callers must use THIS id rather than guessing "the newest row in the
    #: database": two changes can land in the same clock tick, and the newest
    #: row may be another surface's change entirely (2026-11-03 review, BUG 2).
    receipt_id: str = ""


def _say(code: int, out: dict, *, on_ok: Optional[str] = None) -> Outcome:
    """The common shape every one of these `handle_*`/`request_*` functions
    already returns: (http code, {"ok"?, "message"|"said"?, "error"?,
    "waiting"?, "pc_only"?, "receipt_id"?}). Never invents a sentence: falls
    back to a plain "that did not work" only when the function gave none at
    all.

    A module that records its OWN action receipt hands the row's id back in
    `receipt_id`; it is carried through here unchanged, so a caller can point a
    chat's "undo" at exactly that row instead of inferring it from what is
    newest (2026-11-03 review, BUG 2)."""
    out = out if isinstance(out, dict) else {}
    if out.get("pc_only"):
        return Outcome(False, str(out.get("error") or "That can only be changed on the PC."),
                       refused_pc_only=True)
    said = str(out.get("message") or out.get("said") or "")
    if code >= 400 or out.get("ok") is False:
        return Outcome(False, said or str(out.get("error") or "That did not work."))
    waiting = bool(out.get("waiting"))
    if not said:
        said = on_ok or ("Waiting for your approval." if waiting else "Done.")
    return Outcome(True, said, waiting=waiting,
                   receipt_id=str(out.get("receipt_id") or ""))


def _missing(name: str) -> Outcome:
    return Outcome(False, f"Your PC's Atlas does not have {name} yet - run "
                          "apply-patches.ps1 on the PC.")


# --- Atlas Live's cloud and speak-up options (jarvis_live_cloud.py, 2026-12-19)
#: ChoiceSetting key -> the jarvis_live_cloud setting it changes.
_LIVE_CLOUD_KEYS = {"live_cloud_brain": "brain", "live_cloud_voice": "voice",
                    "live_cloud_approval": "approval", "live_speak_up": "speak_up",
                    "live_cloud_tools": "tools", "live_cloud_results": "results",
                    "live_slow_answers": "slow"}


def _live_cloud_setter(name: str, plain: str) -> Callable[..., Outcome]:
    """The setter for one Live cloud setting: `jarvis_live_cloud.set_option`,
    the SAME door the route and both apps use, so a sentence and a tap cannot
    disagree. Toward more cloud it raises the one card; toward less it is
    instant."""

    def setter(value, *, peer=None, local=None) -> Outcome:
        try:
            import jarvis_live_cloud as LC                      # noqa: PLC0415
        except Exception:
            return _missing(plain)
        code, out = LC.set_option(name, str(value))
        return _say(code, out)

    setter.__name__ = f"set_live_cloud_{name}"
    return setter


set_live_cloud_brain = _live_cloud_setter("brain", "Live's cloud brain")
set_live_cloud_voice = _live_cloud_setter("voice", "Live's voice choice")
set_live_cloud_approval = _live_cloud_setter("approval", "the Live cloud approval setting")
set_live_speak_up = _live_cloud_setter("speak_up", "the Live speak-up setting")
set_live_cloud_tools = _live_cloud_setter("tools", "where Live's tools run")
set_live_cloud_results = _live_cloud_setter("results", "which tool results may go to Live's cloud brain")
set_live_slow_answers = _live_cloud_setter("slow", "the slow Live answers setting")



# --- hands-free mode (jarvis_handsfree.py, 2026-11-04) ----------------

def set_handsfree(on: bool, *, peer=None, local=None) -> Outcome:
    """Turn hands-free mode on or off - through the module's own writer.

    ONE card to turn it ON (`handsfree_enable`, a risky approval: it changes
    what an approval needs from then on), instant and cardless to turn it OFF.
    `jarvis_handsfree.request_enabled` is the ONE implementation the chat
    phrase, the Settings row and the Live voice path all reach, and it is the
    same function the module's own route calls - never a second writer.
    """
    try:
        import jarvis_handsfree as HF
    except Exception:
        return _missing("hands-free mode")
    code, out = HF.request_enabled(bool(on), peer=peer, local=local)
    if code >= 400 or out.get("ok") is False:
        said = str(out.get("error") or out.get("message") or "").strip()
        return Outcome(False, said or "That did not work.")
    return _say(code, out or {}, on_ok="Hands-free mode is on.")


# --- the prompt coach (jarvis_prompt_coach.py) ----------------------------

def set_prompt_coach(on: bool, *, peer=None, local=None) -> Outcome:
    """Off at once, on at once. Neither direction asks: this reads words the
    chat is about to send to the same local model anyway, takes no action, and
    opens no way out of the PC."""
    try:
        import jarvis_prompt_coach as PC
    except Exception:
        return _missing("the prompt coach")
    try:
        out = PC.set_enabled(bool(on))
    except PC.Refused as exc:
        return Outcome(False, str(exc))
    except Exception as exc:
        return Outcome(False, "The prompt coach's setting could not be saved "
                              f"({type(exc).__name__}).")
    return _say(200, out or {})


# --- the Anti-Slop filter (jarvis_antislop.py, 2026-10-28) ----------------
#
# CARDLESS IN BOTH DIRECTIONS, and that is the same class as the prompt coach:
# this changes the WORDS Atlas writes. It opens no network door, reads no
# folder, takes no action and loosens no gate, so neither direction asks and
# neither waits. Every change still leaves ONE action receipt with a one-click
# Undo (the module's own record, jarvis_receipts.py).
#
# The three setters below are the SAME functions the module's own routes call,
# so a spoken sentence, a tap in Settings and a phone POST cannot disagree.

def set_antislop(on: bool, *, peer=None, local=None) -> Outcome:
    """Turn the Anti-Slop filter on or off. No card either way.

    The module records its OWN action receipt for the write and returns its id,
    which `_say` carries on `Outcome.receipt_id` - a caller that keeps an undo
    pointer (the chat's "undo") points at that exact row, never at "whatever is
    newest" (2026-11-03 review, BUG 2)."""
    try:
        import jarvis_antislop as AS
    except Exception:
        return _missing("the Anti-Slop filter")
    try:
        out = AS.set_enabled(bool(on))
    except Exception as exc:
        return Outcome(False, "The Anti-Slop filter's setting could not be "
                              f"saved ({type(exc).__name__}).")
    return _say(200, out or {})


def set_antislop_mode(value: str, *, peer=None, local=None) -> Outcome:
    """`during` (filter as it writes) or `after` (audit and list findings).

    The module's own receipt id is handed back on `Outcome.receipt_id`, exactly
    as `set_antislop` does."""
    try:
        import jarvis_antislop as AS
    except Exception:
        return _missing("the Anti-Slop filter")
    try:
        out = AS.set_mode(str(value or ""))
    except ValueError as exc:
        return Outcome(False, str(exc))
    except Exception as exc:
        return Outcome(False, "The Anti-Slop mode could not be saved "
                              f"({type(exc).__name__}).")
    return _say(200, out or {})


def set_antislop_scope(scope: str, on: bool, *, peer=None, local=None) -> Outcome:
    """One of copy / code / ui inside the filter.

    The module's own receipt id is handed back on `Outcome.receipt_id`, exactly
    as `set_antislop` does."""
    try:
        import jarvis_antislop as AS
    except Exception:
        return _missing("the Anti-Slop filter")
    try:
        out = AS.set_scope(str(scope or ""), bool(on))
    except ValueError as exc:
        return Outcome(False, str(exc))
    except Exception as exc:
        return Outcome(False, "The Anti-Slop scope could not be saved "
                              f"({type(exc).__name__}).")
    return _say(200, out or {})


def antislop_mode_choices() -> dict:
    """The two modes in the owner's words, for anything that asks a question.

    NOT the row's option table: `CHOICE_SETTINGS`' `antislop_mode` entry holds
    the bare `{"during": ..., "after": ...}` pair, because the contract the two
    apps read requires exactly those two values. This helper stays for a
    caller that wants to offer the familiar synonyms without putting them in
    the table (nothing dispatches on it today; kept, not wired, rather than
    deleted and re-invented).
    """
    return {"during": "during", "live": "during", "filter": "during",
            "filter live": "during", "after": "after", "audit": "after",
            "audit only": "after", "audit first": "after"}


def antislop_words() -> str:
    """What the filter is doing now - the module's own sentence, or a plain
    "not on this PC" that never claims a state."""
    try:
        import jarvis_antislop as AS
    except Exception:
        return ("The Anti-Slop filter is not on this PC yet - run "
                "apply-patches.ps1 on the PC.")
    try:
        return AS.status_words()
    except Exception as exc:                # noqa: BLE001 - said, never swallowed
        return (f"I could not read the Anti-Slop filter's setting "
                f"({type(exc).__name__}), so I will not guess whether it is on.")


# --- the Atlas-owned local calendar (jarvis_local_calendar.py, 2026-10-29) --
#
# A PREFERENCE, CARDLESS EITHER WAY, the same class as the prompt coach and the
# Anti-Slop filter: OFF only hides the calendar and KEEPS every event, ON shows
# the same ones again, and it opens no network door, reads no folder and takes
# no action. The typed sentence and the HUD/phone switch call the SAME module
# function, so they cannot disagree about the state.

def set_jarvis_calendar(on: bool, *, peer=None, local=None) -> Outcome:
    """Turn the owner's own calendar on or off. No card either way."""
    try:
        import jarvis_local_calendar as LC
    except Exception:
        return _missing("the Atlas calendar")
    try:
        code, out = LC.handle_settings({"on": bool(on)})
    except Exception as exc:                # noqa: BLE001 - said, never swallowed
        return Outcome(False, "The Atlas calendar's setting could not be saved "
                              f"({type(exc).__name__}).")
    return _say(code, out or {})


# --- background learning (jarvis_auto_learn.py) ---------------------------

def set_background_learning(on: bool, *, peer=None, local=None) -> Outcome:
    try:
        import jarvis_auto_learn as AL
    except Exception:
        return _missing("automatic learning")
    code, out = AL.handle_post("/api/memory/learning/auto", {"enabled": bool(on)})
    return _say(code, out)


def set_learn_sensitive(on: bool, *, peer=None, local=None) -> Outcome:
    try:
        import jarvis_auto_learn as AL
    except Exception:
        return _missing("automatic learning")
    code, out = AL.handle_post("/api/memory/learning/sensitive", {"enabled": bool(on)})
    return _say(code, out)


def set_learn_paraphrase(on: bool, *, peer=None, local=None) -> Outcome:
    """Save facts even when Atlas had to reword them (2026-11-02)."""
    try:
        import jarvis_auto_learn as AL
    except Exception:
        return _missing("automatic learning")
    code, out = AL.handle_post("/api/memory/learning/paraphrase", {"enabled": bool(on)})
    return _say(code, out)


# --- usage history (jarvis_speed.py, 2026-12-31: all analytics is opt-in) --

def set_usage_history(on: bool, *, peer=None, local=None) -> Outcome:
    try:
        import jarvis_speed as SP
    except Exception:
        return _missing("usage history")
    code, out = SP.request_recording(bool(on))
    return _say(code, out)


# --- lights, plugs and fans without a card (jarvis_asks_first.py) ---------

def set_lights_without_card(on: bool, *, peer=None, local=None) -> Outcome:
    try:
        import jarvis_asks_first as AF
    except Exception:
        return _missing("\"lights, plugs and fans\"")
    code, out = AF.handle_lights({"enabled": bool(on)})
    return _say(code, out)


# --- web search: "ask before every search" (jarvis_search.py) -------------

def set_ask_every_search(on: bool, *, peer=None, local=None) -> Outcome:
    try:
        import jarvis_search as WS
    except Exception:
        return _missing("web search")
    code, out = WS.request_ask_every_time(bool(on))
    return _say(code, out)


# --- web search on/off (jarvis_search.py, 2026-09-30) ----------------------

def set_web_search(on: bool, *, peer=None, local=None) -> Outcome:
    """OFF at once; ON raises the one approval card (web_search_enable) - the
    same jarvis_search.request_enabled the Settings switch calls."""
    try:
        import jarvis_search as WS
    except Exception:
        return _missing("web search")
    code, out = WS.request_enabled(bool(on))
    return _say(code, out)


def set_web_archive(on: bool, *, peer=None, local=None) -> Outcome:
    """The web-archive switch: immediate both ways, the same
    jarvis_search.set_archive the Settings switch calls. No card: every single
    lookup raises its own."""
    try:
        import jarvis_search as WS
    except Exception:
        return _missing("web search")
    code, out = WS.set_archive(bool(on))
    return _say(code, out)


# --- smartwatch notifications (jarvis_watch_notify.py) ---------------------

def set_watch_notify(on: bool, *, peer=None, local=None) -> Outcome:
    try:
        import jarvis_watch_notify as WN
    except Exception:
        return _missing("smartwatch notifications")
    code, out = WN.request(bool(on), WN.set_enabled)
    return _say(code, out)


# --- reading phone notifications (jarvis_phone_notifications.py) ----------

def set_phone_notifications(on: bool, *, peer=None, local=None) -> Outcome:
    try:
        import jarvis_phone_notifications as PN
    except Exception:
        return _missing("reading phone notifications")
    code, out = PN.request(bool(on), PN.set_enabled)
    return _say(code, out)


# --- picture mode for the screen (jarvis_screen_picture.py) ----------------

def set_screen_picture(on: bool, *, peer=None, local=None) -> Outcome:
    try:
        import jarvis_screen_picture as SP
    except Exception:
        return _missing("picture mode for the screen")
    code, out = SP.request(bool(on), SP.set_enabled)
    return _say(code, out)


# --- the 30B coder, both cards, Atlas paused (jarvis_big_coder.py) --------

def set_big_coder(on: bool, *, peer=None, local=None) -> Outcome:
    """Turn the big coding model's opt-in switch on or off. ON is ONE approval
    card inside jarvis_big_coder (action change_own_config, tier "ask"); OFF is
    immediate. This does not START the mode - that is its own call, and it
    pauses the two live lanes first."""
    try:
        import jarvis_big_coder as BC
    except Exception:
        return _missing("the big coding model")
    code, out = BC.set_enabled(bool(on))
    return _say(code, out)


# --- the headless browser, Obscura (jarvis_browser_engine.py) --------------

def set_browser_engine(on: bool, *, peer=None, local=None) -> Outcome:
    try:
        import jarvis_browser_engine as BE
    except Exception:
        return _missing("the headless browser")
    code, out = BE.request(bool(on), BE.set_obscura)
    return _say(code, out)


# --- the data and maths sandbox (jarvis_sandbox_exec.py, LM-1 2026-10-18) --

def set_sandbox_exec(on: bool, *, peer=None, local=None) -> Outcome:
    """Offer (or stop offering) the local data-and-maths sandbox to the AI
    model. OFF is immediate; ON is ONE normal approval card
    (`change_own_config`, tier ask) and nothing is written before a person says
    yes - the module's own `request_enabled()` does both, exactly as a route
    would. There is no static Settings toggle wired to this yet (LM-1C); the
    reachable door tonight is this spoken one, on both apps."""
    try:
        import jarvis_sandbox_exec as SANDBOX
    except Exception:
        return _missing("the data and maths sandbox")
    code, out = SANDBOX.request_enabled(bool(on))
    return _say(code, out)


# --- searchable recordings and videos (jarvis_media_index.py, F5 S2 2026-10-19) --

def set_media_index(on: bool, *, peer=None, local=None) -> Outcome:
    """Keep (or stop keeping) readable words from recordings and videos in the
    owner's listed folders (F5 S2; owner decision of 2026-10-19: readable
    transcript text, ON by default).

    OFF is immediate; ON is ONE normal approval card (`change_own_config`, tier
    ask) raised by the module's own `request_enabled()` - the same function the
    desktop Settings card and its route call, so a direct POST cannot bypass
    the card. ON asks because it starts keeping readable private speech on the
    PC again; OFF never asks, like every narrowing."""
    try:
        import jarvis_media_index as MI
    except Exception:
        return _missing("searchable recordings")
    code, out = MI.request_enabled(bool(on))
    return _say(code, out)


# --- making pictures (jarvis_pictures.py, JARVIS-API section 129) ----------

def set_pictures(on: bool, *, peer=None, local=None) -> Outcome:
    """The one switch the picture feature has. BOTH directions happen at once
    and neither asks for a card.

    Said plainly, because it is the kind of thing that gets "fixed" wrongly
    later: this is NOT one of the switches that must ask. It opens no way out
    of the PC (a picture is drawn by a program on this PC and saved in a
    folder on this PC), changes no account, and loosens no rule - it is the
    same shape as "web search" or "prompt coach", which both flip at once.
    Turning it ON does mean the drawing program will take the second card when
    the owner asks for a picture, which is exactly why it starts OFF and why
    the owner has to say so once (CLAUDE.md: a feature using the second card
    keeps its own switch, off until that feature is measured).

    An Atlas without jarvis_pictures.py answers in words, never silently.
    """
    try:
        import jarvis_pictures as P
    except Exception:
        return _missing("making pictures")
    path = P.settings_path()
    values = P.load_settings(path)
    values["enabled"] = bool(on)
    P.save_settings(values, path)
    if on and not values.get("runtime"):
        # Switched on, but there is nothing to draw with yet. Say both things:
        # the switch moved, AND nothing can be drawn until a program is named.
        return Outcome(True, "Making pictures is on. " + P.NOT_CONFIGURED)
    return Outcome(True, "Making pictures is on." if on
                   else "Making pictures is off.")


def pictures_on() -> Optional[bool]:
    """Is "Making pictures" switched on? Read here, never by a caller.

    `jarvis_pictures` is imported by exactly one module in this tree, on
    purpose (`test_pictures.py`'s pin): any second importer would make the
    drawing module reachable from a model turn. The Feature Guide needs this
    switch's current state to answer "is making pictures on?", so the read
    lives here, where the import already exists for `set_pictures`, and the
    caller gets None when the answer cannot be read - so it says it could not
    be read rather than guessing "off".
    """
    try:
        import jarvis_pictures as P
        return P.load_settings().get("enabled") is True
    except Exception:
        return None


# --- topic controls: a topic's mode (jarvis_topics.py) ---------------------

def find_topic(words: str) -> Optional[dict]:
    """The one topic `words` names exactly (case ignored), or None."""
    try:
        import jarvis_topics as T
        want = _bare(words).casefold()
        with T._db() as c:
            for t in T.topics_of(c):
                if t["name"].casefold() == want:
                    return t
    except Exception:
        return None
    return None


def set_topic_mode(topic_id: int, mode: str, *, peer=None, local=None) -> Outcome:
    """The exact function the picker calls (POST /api/topics/mode). Stricter:
    at once. Looser on a private topic: its one card, and nothing changes until
    it is approved. Never asked from outside text (jarvis_quick refuses first)."""
    try:
        import jarvis_topics as T
    except Exception:
        return _missing("topic controls")
    code, out = T.set_mode(topic_id, mode)
    if code == 202:
        return Outcome(True, T.WORDS["waiting"] + " Approve the card and the change is made.",
                       waiting=True)
    if code >= 400 or out.get("ok") is False:
        return Outcome(False, str(out.get("message") or "That did not work."))
    row = next((t for t in out.get("topics", []) if t["id"] == int(topic_id)), None)
    name = row["name"] if row else "That topic"
    return Outcome(True, T.WORDS["moved_line"].format(name=name, mode=T.MODE_NAME[mode]))


# --- morning briefing: senders shown (jarvis_briefing.py) -----------------

def set_briefing_senders(on: bool, *, peer=None, local=None) -> Outcome:
    try:
        import jarvis_briefing as BR
    except Exception:
        return _missing("the morning briefing")
    code, out = BR.handle_senders({"enabled": bool(on)})
    return _say(code, out)


# --------------------------------------------------------------------------
#   The settings that were reachable only by opening Settings (2026-10-13).
#
#   Every one of these already had a working route and its own tier before
#   this file named it - the audit of 2026-10-13 (settings-reachability-audit)
#   found that none of them was missing a route or a gate, only a phrase. So
#   each setter below calls the EXACT function the screen calls, and invents
#   no tier of its own:
#
#     * the six notification switches ride jarvis_limits.change(), the same
#       route the phone's Settings rows use. All eight of those rows are
#       `loosening="none"` on purpose (jarvis_limits.py:406-414): a bigger
#       quiet window or a switch turned on only changes when this PC shows its
#       owner a toast, so nothing here raises a card - and an alarm must never
#       fail to ring because a card about it was not answered.
#     * humour is jarvis_manner.handle_set(), at once either way, like manner.
#       (`handle_set`, not `handle_post`: this header named a function that has
#       never existed until 2026-10-13, which is one of the places the wrong name
#       was copied from - see set_humor below.)
#     * "Voice follows the face" is jarvis_voices.set_face_voice(), at once.
#     * the better voice is jarvis_voices.set_better(), OFF at once and ON
#       through its OWN card (better_voice_enable) - unchanged here.
# --------------------------------------------------------------------------

#: The six notification switches, and the `jarvis_limits` key each one is.
_NOTIFY_LIMIT = {
    "pc_alarm_sounds": "notif_alarms",
    "pc_reminder_sounds": "notif_reminders",
    "pc_briefing_notification": "notif_briefing",
    "pc_handoff_notification": "notif_handoff",
    # Wave B, "Personalize Atlas" (2026-11-03): the reminder that the quiz is
    # still unfinished. Same shape as the other five - cardless both ways.
    "pc_setup_notification": "notif_setup",
    "pc_quiet_hours": "notif_quiet_enabled",
}

#: What each of the six is called in plain words, for the sentence when that
#: backend does not have the row (an older PC) - never invented here.
_NOTIFY_PLAIN = {
    "pc_alarm_sounds": "alarm sounds on your PC",
    "pc_reminder_sounds": "reminder sounds on your PC",
    "pc_briefing_notification": "the briefing notification on your PC",
    "pc_handoff_notification": "the \"a website needs you\" notification",
    "pc_setup_notification": "the \"Personalize Atlas\" reminder",
    "pc_quiet_hours": "quiet hours on your PC",
}


def _set_notify(key: str, on: bool, *, peer=None, local=None) -> Outcome:
    """One of the six `[notifications]` switches, through jarvis_limits.change.

    The same route the phone's own Settings row calls. `loosening="none"` on
    all six, so no card - a change here only moves when this PC speaks up."""
    try:
        import jarvis_limits as LIM
    except Exception:
        return _missing(_NOTIFY_PLAIN.get(key, "that notification setting"))
    limit_key = _NOTIFY_LIMIT[key]
    code, out = LIM.change({"key": limit_key, "value": bool(on)}, peer=peer, local=local)
    return _say(code, out, on_ok=("Done." if on else "Done - Atlas stays quiet about that."))


def set_pc_alarm_sounds(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_notify("pc_alarm_sounds", on, peer=peer, local=local)


def set_pc_reminder_sounds(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_notify("pc_reminder_sounds", on, peer=peer, local=local)


def set_pc_briefing_notification(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_notify("pc_briefing_notification", on, peer=peer, local=local)


def set_pc_handoff_notification(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_notify("pc_handoff_notification", on, peer=peer, local=local)


def set_pc_setup_notification(on: bool, *, peer=None, local=None) -> Outcome:
    """The "Personalize Atlas" reminder switch (Wave B, 2026-11-03).

    The same route as the other five: `_set_notify` -> `jarvis_limits.change`,
    `loosening="none"`, so OFF takes effect at once and no card stands between
    the owner and their own choice."""
    return _set_notify("pc_setup_notification", on, peer=peer, local=local)


def set_pc_quiet_hours(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_notify("pc_quiet_hours", on, peer=peer, local=local)


#: The `jarvis_limits` row for "a plain Hey Atlas starts Atlas Live".
LIVE_WAKE_ALONE_LIMIT_KEY = "live_wake_alone_starts"


def set_live_wake_alone_starts(on: bool, *, peer=None, local=None) -> Outcome:
    """Whether a plain "Hey Atlas" starts Atlas Live (the owner's choice of
    2026-12-13, changeable "in settings and through chat").

    `jarvis_limits.change`, the same function both apps' Live rows POST to.
    No card either way (the row's own comment says why): it only changes which
    words start Live, never the owner check that must pass first."""
    try:
        import jarvis_limits as JL
    except Exception:
        return _missing("the plain \"Hey Atlas\" switch")
    if JL.find(LIVE_WAKE_ALONE_LIMIT_KEY) is None:
        return _missing("the plain \"Hey Atlas\" switch")
    code, out = JL.change({"key": LIVE_WAKE_ALONE_LIMIT_KEY, "value": bool(on)},
                          peer=peer, local=local)
    return _say(code, out, on_ok=(
        "Done - a plain \"Hey Atlas\" now starts Atlas Live." if on else
        "Done - a plain \"Hey Atlas\" now listens for one sentence. "
        "\"Hey Atlas, let's talk\" still starts Live."))


def set_upload_resume(on: bool, *, peer=None, local=None) -> Outcome:
    """Whether a dropped file send from the phone carries on (2026-12-26):
    `jarvis_limits.change`, the same function both apps' Limits rows POST to.
    No card either way (the row's own comment says why)."""
    try:
        import jarvis_limits as JL
    except Exception:
        return _missing("the dropped-send switch")
    code, out = JL.change({"key": "upload_resume", "value": bool(on)},
                          peer=peer, local=local)
    return _say(code, out, on_ok=(
        "Done - a file send from your phone that loses its connection now carries "
        "on where it stopped." if on else
        "Done - a dropped file send from your phone now starts again from the "
        "beginning."))


def set_screenshot_search(on: bool, *, peer=None, local=None) -> Outcome:
    """Screenshot word search (2026-12-26): `jarvis_limits.change`, the same
    function both apps' Limits rows POST to. ON raises that row's one card,
    OFF is at once."""
    try:
        import jarvis_limits as JL
    except Exception:
        return _missing("the screenshot search switch")
    code, out = JL.change({"key": "screenshot_search", "value": bool(on)},
                          peer=peer, local=local)
    return _say(code, out, on_ok=(
        "Done - screenshot search is on. Say \"read my screenshots\"." if on else
        "Done - screenshot search is off."))


def set_file_cleaner(on: bool, *, peer=None, local=None) -> Outcome:
    """The file cleaner's switch (2026-12-26): `jarvis_limits.change`, the same
    function both apps' Limits rows POST to. ON raises that row's one card,
    OFF is at once."""
    try:
        import jarvis_limits as JL
    except Exception:
        return _missing("the file cleaner switch")
    code, out = JL.change({"key": "file_cleaner", "value": bool(on)},
                          peer=peer, local=local)
    return _say(code, out, on_ok=(
        "Done - the file cleaner is on. Say \"clean up my Screenshots folder\"." if on else
        "Done - the file cleaner is off."))


#: The Limits row that holds the owner's own words that start Atlas Live.
LIVE_START_WORDS_LIMIT_KEY = "live_start_words"


def live_start_words_now() -> list:
    """The owner's own Live start phrases, as they wrote them ([] for none)."""
    try:
        import jarvis_limits as JL
        import jarvis_live as L
        row = JL.find(LIVE_START_WORDS_LIMIT_KEY)
        return L.split_start_words(JL.value_of(row)) if row is not None else []
    except Exception:
        return []


def _start_words_list(phrases) -> str:
    return "; ".join(f"\"{p}\"" for p in phrases)


def set_live_start_words(op: str, words: str = "", *, peer=None,
                         local=None) -> Outcome:
    """Add, remove, list or clear the owner's own words that start Atlas Live
    (2026-12-13: "the ability to change it to other terms in settings and
    through chat").

    Every change goes through `jarvis_limits.change`, the same function both
    apps' "Your own words that start Atlas Live" row POSTs to, so chat and
    Settings can never disagree, and the phrase rules (2 to 8 words, not an
    end phrase, at most 10) are `jarvis_live.check_start_words`'s alone. No
    card: a phrase only adds a sentence that starts Live after the same owner
    check "let's talk" needs."""
    try:
        import jarvis_limits as JL
        import jarvis_live as L
    except Exception:
        return _missing("your own Live start words")
    if JL.find(LIVE_START_WORDS_LIMIT_KEY) is None:
        return _missing("your own Live start words")
    now = live_start_words_now()
    phrase = str(words or "").strip().strip("\"'").strip()
    if op == "list":
        if not now:
            return Outcome(True, "You have no start words of your own yet. "
                                 "\"Hey Atlas\" and \"Hey Atlas, let's talk\" start "
                                 "Live. Say \"add let's chat to my Live start words\" "
                                 "to add one.")
        return Outcome(True, "These start Atlas Live, said after \"Hey Atlas\": "
                             + _start_words_list(now) + ". \"Let's talk\" always works too.")
    if op == "add":
        if not phrase:
            return Outcome(False, "Say the words you want to add.")
        key = L.normalise(phrase)
        if key in L.START_PHRASES:
            return Outcome(True, f"\"{phrase}\" already starts Atlas Live. Nothing was changed.")
        if any(L.normalise(p) == key for p in now):
            return Outcome(True, f"\"{phrase}\" is already one of your start words. "
                                 "Nothing was changed.")
        want = now + [phrase]
        done = f"Done - \"Hey Atlas, {phrase}\" now starts Atlas Live."
    elif op == "remove":
        if not phrase:
            return Outcome(False, "Say which words to remove.")
        key = L.normalise(phrase)
        want = [p for p in now if L.normalise(p) != key]
        if len(want) == len(now):
            if key in L.START_PHRASES:
                return Outcome(False, f"\"{phrase}\" is built in, so it always starts "
                                      "Live. Nothing was changed.")
            return Outcome(False, f"\"{phrase}\" isn't one of your start words"
                                  + (f" ({_start_words_list(now)})" if now else "")
                                  + ". Nothing was changed.")
        done = f"Done - \"{phrase}\" no longer starts Atlas Live."
    elif op == "clear":
        if not now:
            return Outcome(True, "You have no start words of your own. Nothing was changed.")
        want = []
        done = ("Done - your own start words are gone. \"Hey Atlas, let's talk\" "
                "still starts Live.")
    else:
        return Outcome(False, "Say add, remove or list.")
    code, out = JL.change({"key": LIVE_START_WORDS_LIMIT_KEY, "value": "; ".join(want)},
                          peer=peer, local=local)
    return _say(code, out, on_ok=done)


def set_full_tool_list(on: bool, *, peer=None, local=None) -> Outcome:
    """The shorter tool list's one switch (2026-12-13): `[tools]
    full_list_fallback`, through jarvis_limits.change - the same route the
    Limits row on both apps calls. ON sends every allowed tool when a question
    matches no tool hint; OFF (the default) sends the short list. No card
    either way: the gate reads the allowed list, so nothing new is let through."""
    try:
        import jarvis_limits as LIM
    except Exception:
        return _missing("the full tool list switch")
    code, out = LIM.change({"key": "tools_full_list_fallback", "value": bool(on)},
                           peer=peer, local=local)
    return _say(code, out, on_ok=("Done. A question that matches no tool now gets "
                                  "every tool, which is slower." if on else
                                  "Done. A question that matches no tool gets the "
                                  "short list again."))
def set_steady_picking(on: bool, *, peer=None, local=None) -> Outcome:
    """"Steadier tool picking" (2026-12-27): `[tools] steady_picking`, through
    jarvis_limits.change. No card either way: it changes only how random the
    model is while it chooses a tool."""
    try:
        import jarvis_limits as LIM
    except Exception:
        return _missing("the steadier tool picking switch")
    code, out = LIM.change({"key": "steady_tool_picking", "value": bool(on)},
                           peer=peer, local=local)
    return _say(code, out, on_ok=("Done. Atlas now chooses tools more steadily." if on else
                                  "Done. Atlas chooses tools with your usual creativity "
                                  "setting."))


def set_missed_tool_line(on: bool, *, peer=None, local=None) -> Outcome:
    """The "a switched-off tool might have helped" line (2026-12-27):
    `[tools] say_missed_tool`. No card either way: it only says something."""
    try:
        import jarvis_limits as LIM
    except Exception:
        return _missing("the switched-off tool line")
    code, out = LIM.change({"key": "say_missed_tool", "value": bool(on)},
                           peer=peer, local=local)
    return _say(code, out, on_ok=("Done. Atlas will say when a switched-off tool might "
                                  "have helped." if on else
                                  "Done. Atlas will not mention switched-off tools that "
                                  "might have helped."))


# --- model auto-pick (jarvis_model_pick.py, 2026-12-13) --------------------
#
# The owner's ask: the quick model (Everyday's, the 9B when built) for quick
# requests, the big model (General's, the 26B) for multi-step tasks, as
# a suggestion or by itself, with an override. All four values are rows in
# jarvis_limits (`[model_pick]`), so these setters call `jarvis_limits.change`
# - the same function both apps' Limits screens POST to. That function decides
# every card: turning auto-pick ON is its loosening and raises ONE
# `raise_a_limit` card; everything else is at once.

def _set_model_pick(key: str, value, what: str, *, peer=None, local=None) -> Outcome:
    try:
        import jarvis_limits as LIM
    except Exception:
        return _missing(what)
    if LIM.find(key) is None:
        return _missing(what)
    try:
        code, out = LIM.change({"key": key, "value": value}, peer=peer, local=local)
    except Exception as exc:                # noqa: BLE001 - said, never swallowed
        return Outcome(False, f"The {what} could not be saved "
                              f"({type(exc).__name__}), so nothing was changed.")
    return _say(code, out)


def set_model_pick_mode(value, *, peer=None, local=None) -> Outcome:
    """The ONE model-pick setting (2026-12-19): 0 never ask or switch, 1 always
    ask, 2 suggest only, 3 pick by itself. Only choosing 3 asks one card."""
    return _set_model_pick("model_pick_mode", int(value), "model pick setting",
                           peer=peer, local=local)


def set_model_switch_every_time(on: bool, *, peer=None, local=None) -> Outcome:
    """Auto-pick's "switch every time" mode. No card either way: the one card
    that turned auto-pick on already approved its switches."""
    return _set_model_pick("model_pick_every_time", bool(on),
                           "switch-every-time setting", peer=peer, local=local)


def set_model_pick_pin(value, *, peer=None, local=None) -> Outcome:
    """Auto-pick's pin: 0 (let Atlas choose), 9 or 26. No card: it narrows."""
    return _set_model_pick("model_pick_pin", int(value), "auto-pick pin",
                           peer=peer, local=local)


def set_model_pick_idle(value, *, peer=None, local=None) -> Outcome:
    """When auto-pick goes back to the quick model, in minutes (0 = next quick request)."""
    return _set_model_pick("model_pick_idle_minutes", int(value),
                           "auto-pick return time", peer=peer, local=local)


def set_model_pick_move_up(value, *, peer=None, local=None) -> Outcome:
    """What moves auto-pick up: 1 only clear multi-step tasks, 2 the usual,
    3 more often. No card either way: it only picks which messages use the
    switch that auto-pick's own card already approved."""
    return _set_model_pick("model_pick_move_up", int(value),
                           "auto-pick move-up rule", peer=peer, local=local)


def set_forms_after_search(on: bool, *, peer=None, local=None) -> Outcome:
    """"Search, then book" (jarvis_web_tasks.py, 2026-12-20): `[web_tasks]
    book_after_search`, through jarvis_limits.change - the same route the Limits
    row on both apps calls. ON is a loosening and raises its one card there;
    OFF is at once."""
    try:
        import jarvis_limits as LIM
    except Exception:
        return _missing("the forms after a web search switch")
    code, out = LIM.change({"key": "web_book_after_search", "value": bool(on)},
                           peer=peer, local=local)
    return _say(code, out, on_ok=("Done. Atlas may now fill in a form after a web search "
                                  "in the same request. The form still waits for your yes."
                                  if on else
                                  "Done. Atlas no longer fills in a form after a web "
                                  "search."))


def set_website_logins(on: bool, *, peer=None, local=None) -> Outcome:
    """Logins for named websites (jarvis_web_tasks.py part 2, 2026-12-20):
    `[web_tasks] site_logins`, through jarvis_limits.change. ON is a loosening
    and raises its one card there; OFF is at once and keeps the saved logins,
    unused, until they are forgotten."""
    try:
        import jarvis_limits as LIM
    except Exception:
        return _missing("the website logins switch")
    code, out = LIM.change({"key": "web_site_logins", "value": bool(on)},
                           peer=peer, local=local)
    return _say(code, out, on_ok=("Done. Atlas may now use a login you saved for a "
                                  "website, on that website only, and asks once before "
                                  "it first uses each one." if on else
                                  "Done. Atlas will not use any saved website login. "
                                  "They stay saved until you ask me to forget them."))


def set_auto_tools(on: bool, *, peer=None, local=None) -> Outcome:
    """Tools that turn on by themselves for the task (jarvis_web_tasks.py part
    3, 2026-12-20): `[web_tasks] auto_tools`, through jarvis_limits.change. ON
    is a loosening and raises its one card there; OFF is at once."""
    try:
        import jarvis_limits as LIM
    except Exception:
        return _missing("the switch for turning on the tools a request needs")
    code, out = LIM.change({"key": "web_auto_tools", "value": bool(on)},
                           peer=peer, local=local)
    return _say(code, out, on_ok=("Done. Read-only tools (the web, the calculator) now "
                                  "switch on by themselves for the request that needs them. "
                                  "Anything else still asks you first." if on else
                                  "Done. Atlas asks you first before switching on any tool."))


def set_live_view(on: bool, *, peer=None, local=None) -> Outcome:
    """Watching a website job (jarvis_web_tasks.py part 4, 2026-12-20):
    `[web_tasks] live_view`, through jarvis_limits.change. ON asks its one card
    there; OFF is at once."""
    try:
        import jarvis_limits as LIM
    except Exception:
        return _missing("the live view switch")
    code, out = LIM.change({"key": "web_live_view", "value": bool(on)},
                           peer=peer, local=local)
    return _say(code, out, on_ok=("Done. While Atlas works on a website, both apps can show "
                                  "a picture of it after every step." if on else
                                  "Done. Website jobs are no longer shown as pictures."))


def set_app_control(on: bool, *, peer=None, local=None) -> Outcome:
    """The PC's App control switch (jarvis_app_control.py): `[app_control]
    enabled`, through jarvis_limits.change. ON asks its one card there; OFF is
    at once."""
    try:
        import jarvis_limits as LIM
    except Exception:
        return _missing("the App control switch")
    code, out = LIM.change({"key": "app_control", "value": bool(on)},
                           peer=peer, local=local)
    return _say(code, out, on_ok=("Done. App control is on on this PC. Every tap or typing "
                                  "still asks with its own card, and your phone's own App "
                                  "control switch and app list still apply." if on else
                                  "Done. App control is off on this PC."))


def set_background_web(on: bool, *, peer=None, local=None) -> Outcome:
    """Website jobs in the background (2026-12-20): `[web_tasks] background`.
    At once either way: it only changes whether the browser starts minimized."""
    try:
        import jarvis_limits as LIM
    except Exception:
        return _missing("the background switch for website jobs")
    code, out = LIM.change({"key": "web_background", "value": bool(on)},
                           peer=peer, local=local)
    return _say(code, out, on_ok=("Done. The browser Atlas works in will start minimized "
                                  "from the next time it starts." if on else
                                  "Done. The browser Atlas works in will open normally."))


def set_pay_saved_card(on: bool, *, peer=None, local=None) -> Outcome:
    """Paying with a card the website saved (jarvis_web_tasks.py part 5,
    2026-12-20): `[web_tasks] pay_saved_card`, through jarvis_limits.change.
    ON asks its one card there; OFF is at once."""
    try:
        import jarvis_limits as LIM
    except Exception:
        return _missing("the switch for paying with a saved card")
    code, out = LIM.change({"key": "web_pay_saved_card", "value": bool(on)},
                           peer=peer, local=local)
    return _say(code, out, on_ok=("Done. At a payment page Atlas will show you the total on a "
                                  "card, and pay with the website's saved card only after "
                                  "your yes." if on else
                                  "Done. At a payment page Atlas will stop and leave the page "
                                  "for you."))


def set_keep_next_model_ready(on: bool, *, peer=None, local=None) -> Outcome:
    """"Keep the next model ready in memory" (jarvis_swap_warm, 2026-12-14): a
    `[swap_warm]` Limits row. It never loads a model and nothing leaves the PC,
    so no card either way."""
    return _set_model_pick("swap_warm", bool(on), "keep-the-next-model-ready setting",
                           peer=peer, local=local)


def set_humor(on: bool, *, peer=None, local=None) -> Outcome:
    """The humour switch: `jarvis_manner.handle_set({"humor": ...})`, the same
    function Settings calls. At once either way - it changes wording only.

    `handle_set`, NOT `handle_post` (fixed 2026-10-13). This called
    `MN.handle_post(...)`, and jarvis_manner.py has never defined a function of
    that name - it has `handle_get` and `handle_set`. So the phrase this file
    exists to add ("turn on humour") raised AttributeError out of `set`, while
    the Settings page's own route, POST /api/manner, went through handle_set and
    worked. `manner.patch` and `thinking.patch` and this file's own set_manner
    (below) all call handle_set; set_humor was the only caller in the tree
    naming handle_post. backend/test_settings_tool.py now walks every setter's
    own imports with `ast` and fails on any module attribute that does not
    exist, which is the check that catches this whole class of mistake. (It does
    NOT call the real setters - they would write the owner's live settings; all
    21 are recording stand-ins in that suite. Said plainly because an earlier
    version of this line claimed it "calls every setter", which it does not.)"""
    try:
        import jarvis_manner as MN
    except Exception:
        return _missing("the humour switch")
    code, out = MN.handle_set({"humor": bool(on)})
    return _say(code, out, on_ok=("Done." if on else "Done - no jokes."))


def set_match_style(on: bool, *, peer=None, local=None) -> Outcome:
    """"Match my style" (the owner's "All of the above", 2026-12-12): the same
    `jarvis_manner.handle_set` the Settings switch calls, at once either way -
    it changes wording only, so no card."""
    try:
        import jarvis_manner as MN
    except Exception:
        return _missing("matching your style")
    code, out = MN.handle_set({"match_style": bool(on)})
    return _say(code, out, on_ok=("Done." if on else "Done - I'll stop matching your style."))


def set_read_moment(on: bool, *, peer=None, local=None) -> Outcome:
    """"Read the moment" (the owner's "All of the above", 2026-12-12): gentler
    and shorter late at night, quicker in the morning, extra short by voice.
    The same `jarvis_manner.handle_set` the Settings switch calls, at once
    either way - it changes wording only, so no card."""
    try:
        import jarvis_manner as MN
    except Exception:
        return _missing("reading the moment")
    code, out = MN.handle_set({"read_moment": bool(on)})
    return _say(code, out, on_ok=("Done." if on else "Done - same tone at any hour."))


def set_pick_up(on: bool, *, peer=None, local=None) -> Outcome:
    """"Picks up where you left off" (the owner's "All of the above",
    2026-12-12): whether a new chat offers the last one, in one line. The same
    `jarvis_manner.handle_set` the Settings switch calls, at once either way -
    it only shows or hides a line in the apps, so no card."""
    try:
        import jarvis_manner as MN
    except Exception:
        return _missing("offering to pick up your last chat")
    code, out = MN.handle_set({"pick_up": bool(on)})
    return _say(code, out, on_ok=("Done." if on else "Done - no more offers to pick up your last chat."))


def set_learn_corrections(on: bool, *, peer=None, local=None) -> Outcome:
    """"Learns from corrections quietly" (the owner's "All of the above",
    2026-12-12): whether "too long" or "too formal" moves a wording dial and
    says so once. The same `jarvis_manner.handle_set` the Settings switch
    calls, at once either way - it changes wording only, so no card."""
    try:
        import jarvis_manner as MN
    except Exception:
        return _missing("learning from your corrections")
    code, out = MN.handle_set({"learn_corrections": bool(on)})
    return _say(code, out, on_ok=("Done." if on else "Done - I won't change my wording when you correct me."))


def set_follow_through(on: bool, *, peer=None, local=None) -> Outcome:
    """"Follow-through" (the owner's "All of the above", 2026-12-12): whether
    Atlas asks once how something the owner mentioned went. The same
    `jarvis_manner.handle_set` the Settings switch calls, at once either way -
    a gentle line under an answer, so no card. Off also forgets what was
    waiting to be asked."""
    try:
        import jarvis_manner as MN
    except Exception:
        return _missing("asking how things went")
    code, out = MN.handle_set({"follow_through": bool(on)})
    return _say(code, out, on_ok=("Done." if on else "Done - I won't ask how things went."))


def set_just_results(on: bool, *, peer=None, local=None) -> Outcome:
    """"Tell me less": the same `jarvis_manner.handle_set` the Settings switch
    calls, at once either way - wording only, so no card."""
    try:
        import jarvis_manner as MN
    except Exception:
        return _missing("telling you less")
    code, out = MN.handle_set({"just_results": bool(on)})
    return _say(code, out, on_ok="Done.")


def set_voice_follows_face(on: bool, *, peer=None, local=None) -> Outcome:
    """`jarvis_voices.set_face_voice({"enabled": ...})` - at once, no card
    either way (jarvis_voices.py:1340)."""
    try:
        import jarvis_voices as JV
    except Exception:
        return _missing("\"voice follows the face\"")
    code, out = JV.set_face_voice({"enabled": bool(on)})
    return _say(code, out)


def set_better_voice(on: bool, *, peer=None, local=None) -> Outcome:
    """`jarvis_voices.set_better({"enabled": ...})`: OFF at once, ON through
    its own card (better_voice_enable). Nothing about that tier is changed
    here - this file adds the phrase, not the rule."""
    try:
        import jarvis_voices as JV
    except Exception:
        return _missing("the better voice")
    code, out = JV.set_better({"enabled": bool(on)})
    return _say(code, out)


def set_one_moment(on: bool, *, peer=None, local=None) -> Outcome:
    """`jarvis_voice_flow.request_one_moment({"enabled": ...})` - the PC's own
    answer to "One moment.", at once, no card either way (2026-11-01).

    WHAT THIS FIXES, IN THE OWNER'S WORDS: "id like the ability to tell jarvis
    in jarvis live to adjust any settings, includimg no longer saying one
    moment while it comprehends or calculates something". Until today this row
    was in `NOT_BY_ASKING` - refused in words, because the row's own value was
    kept by each app and this backend had no function to call. The PC now keeps
    the owner's answer itself (jarvis_voice_flow.py's own `voice-flow.json`),
    and `/api/voice/status` reports it as `flow.moment.enabled`, which is the
    value BOTH apps already obey - so one sentence here silences the desktop
    bar and the phone with no client change.

    No card: cosmetic, it sends nothing and acts on nothing, and turning it off
    only takes something away - jarvis_voice_flow.py's own rule for its three
    voice switches. Turning it back on can never override
    `[voice] one_moment_enabled = false`, the PC's hand-edited hard switch: it
    stays off and the answer says so."""
    try:
        import jarvis_voice_flow as VF
    except Exception:
        return _missing("\"One moment.\"")
    try:
        code, out = VF.request_one_moment({"enabled": bool(on)})
    except Exception as exc:
        return Outcome(False, f"That could not be saved ({type(exc).__name__}), "
                              f"so nothing was changed.")
    out = out if isinstance(out, dict) else {}
    if code >= 400:
        return Outcome(False, str(out.get("error") or "That could not be saved, "
                                                      "so nothing was changed."))
    return _say(code, out)


def set_voice_check_locked(on: bool, *, peer=None, local=None) -> Outcome:
    """`jarvis_live.request_voice_check`: OFF at once, ON is ONE card.

    THE OWNER'S 2026-11-03 ASK, in their words: "my voice should only need to
    be confirmed if i say hi jarvis when the phone is locked ... when i start
    jarvis live on my unlocked phone i dont want it to need to confirm my
    voice. make this a setting i can change". The rule itself is
    `jarvis_live.voice_check_needed()` - ONE function, read by the phone and
    by the PC - and this switch changes the ONE thing it is allowed to change:
    the EXEMPTION that rule grants, never the check itself. ON (the default,
    and the owner's own rule) means an UNLOCKED phone's "hi Atlas" and an
    UNLOCKED phone's Live start are not asked to prove themselves; OFF
    withdraws that exemption and gives back the OLD, FULL checks, with the
    phone's "I am unlocked" then IGNORED. OFF is never "no checks":
    withdrawing an exemption must not quietly weaken a gate, so OFF is the
    stricter direction and applies at once, while turning ON is the looser
    direction and asks first - ONE card, nothing changes until it is
    approved. THE WAKE WORD'S HALF IS NOT APPLIED YET (DEF-033, 2026-11-03):
    the wake route cannot carry the phone's lock state until the patch wave,
    so a wake clip is still checked on an unlocked phone - MORE checks than
    the rule asks, never fewer. Nothing here re-implements the rule: the
    phone's Settings switch shows the answer the PC's one function gives, and
    the Live route asks that same function."""
    try:
        import jarvis_live as LV
    except Exception:
        return _missing("the voice check on your phone")
    try:
        code, out = LV.request_voice_check({"enabled": bool(on)})
    except Exception as exc:
        return Outcome(False, f"That could not be saved ({type(exc).__name__}), "
                              f"so nothing was changed.")
    return _say(code, out)


def set_live_untrained(on: bool, *, peer=None, local=None) -> Outcome:
    """"Use Atlas Live without voice training" (the owner, 2026-12-30), off by
    default: `jarvis_live.request_untrained`, OFF at once, ON is ONE card."""
    try:
        import jarvis_live as LV
    except Exception:
        return _missing("Atlas Live without voice training")
    try:
        code, out = LV.request_untrained({"enabled": bool(on)})
    except Exception as exc:
        return Outcome(False, f"That could not be saved ({type(exc).__name__}), "
                              f"so nothing was changed.")
    return _say(code, out)


# --- the voice-check group (jarvis_voice_enroll.stage, 2026-12-02) --------
# The review of 2026-12-02 (docs: claude project "settings by chat and Live")
# found nine voice settings the Settings -> Voice page changes through
# `jarvis_voice_enroll.stage` that chat and Live could not reach at all -
# "turn on talk to type" even answered "no switch needed". They are all the
# SAME function the voice page's POST /api/voice/enroll calls, and that function
# already owns the rule: tightening is at once, loosening raises ONE
# `change_own_config` card and changes nothing until it is approved. These
# setters only hand it the same {"mode", "value"} body - no new way to change
# anything, no tier of their own.

def _voice_mode(mode: str, value: str, *, on_ok: str) -> Outcome:
    try:
        import json
        import jarvis_voice_enroll as VE
    except Exception:
        return _missing("the voice settings")
    try:
        code, out = VE.stage(json.dumps({"mode": mode, "value": value}).encode("utf-8"))
    except Exception as exc:
        return Outcome(False, f"That could not be saved ({type(exc).__name__}), "
                              f"so nothing was changed.")
    out = out if isinstance(out, dict) else {}
    if code >= 400 or out.get("ok") is False:
        return Outcome(False, str(out.get("error") or "That did not work."))
    if out.get("pending"):
        return Outcome(True, str(out.get("message") or "Waiting for your approval."),
                       waiting=True)
    if out.get("changed") is False:
        return Outcome(True, "It was already set that way.")
    return Outcome(True, str(out.get("message") or on_ok))


def set_talk_to_type(on: bool, *, peer=None, local=None) -> Outcome:
    """Talk-to-type on the PC: ON is ONE card, OFF is at once."""
    return _voice_mode("talk_to_type", "on" if on else "off",
                       on_ok="Talk-to-type is " + ("on." if on else "off."))


def set_voice_strictness(value: str, *, peer=None, local=None) -> Outcome:
    return _voice_mode("strictness", str(value), on_ok="Done - that applies now.")


def set_voice_privacy(value: str, *, peer=None, local=None) -> Outcome:
    return _voice_mode("privacy", str(value), on_ok="Done - that applies now.")


def set_voice_memory(value: str, *, peer=None, local=None) -> Outcome:
    return _voice_mode("memory", str(value), on_ok="Done - that applies now.")


def set_voice_sensitive_memory(value: str, *, peer=None, local=None) -> Outcome:
    return _voice_mode("sensitive_memory", str(value), on_ok="Done - that applies now.")


def set_voice_hands_free(value: str, *, peer=None, local=None) -> Outcome:
    return _voice_mode("hands_free", str(value), on_ok="Done - that applies now.")


def set_voice_hands_free_screen(value: str, *, peer=None, local=None) -> Outcome:
    return _voice_mode("hands_free_screen", str(value), on_ok="Done - that applies now.")


def set_voice_hands_free_live(value: str, *, peer=None, local=None) -> Outcome:
    return _voice_mode("hands_free_live", str(value), on_ok="Done - that applies now.")


def set_voice_live_end(value: str, *, peer=None, local=None) -> Outcome:
    return _voice_mode("live_end", str(value), on_ok="Done - that applies now.")


def set_wake_sensitivity(value: str, *, peer=None, local=None) -> Outcome:
    """How easily "Hey Atlas" wakes (2026-12-12). The same stage() route as the
    voice choices above: "fewer false wakes" and "normal" apply at once, "more
    sensitive" is ONE card, because it lets more sounds that are not the wake
    phrase start a turn."""
    return _voice_mode("wake_sensitivity", str(value), on_ok="Done - that applies now.")


def set_voice_id_model(value: str, *, peer=None, local=None) -> Outcome:
    return _voice_mode("voice_id_model", str(value), on_ok="Done - that applies now.")


def set_live_phone_open_apps(value: str, *, peer=None, local=None) -> Outcome:
    """Where "open Spotify" opens from Live on the phone (2026-12-13, the
    owner's pick 5A, built to be changeable): `jarvis_live.set_open_apps_on`,
    the one writer. No card either way - neither choice opens anything, and
    opening on the phone still asks the `control_phone` card each time."""
    try:
        import jarvis_live as L
    except Exception:
        return _missing("where apps open from Live")
    out = L.set_open_apps_on(value)
    if not out.get("ok"):
        return Outcome(False, str(out.get("error") or "That did not work."))
    if out.get("changed") is False:
        return Outcome(True, "It was already set that way. " + str(out.get("message") or ""))
    return Outcome(True, str(out.get("message") or "Done - that applies now."))


# --- the universal-control pass (2026-10-22) ------------------------------
# The owner's requirement: every function or feature can be turned on or off
# by typing at Atlas on either app. These switches already had a real route
# and a real control somewhere; what they lacked was a spoken name. Each
# setter below calls the EXACT function the control/route already calls (or
# its own route handler, when that is where the gating lives) - never a new
# mutation path, and never a weaker tier than the control's own.

def set_chat_history(on: bool, *, peer=None, local=None) -> Outcome:
    """`jarvis_chat_log.request_settings`: OFF at once, ON is its own card."""
    try:
        import jarvis_chat_log as CL
    except Exception:
        return _missing("chat history")
    code, out = CL.request_settings({"enabled": bool(on)})
    return _say(code, out)


def set_write_like_me(on: bool, *, peer=None, local=None) -> Outcome:
    """`jarvis_voiceprint.handle_post` at its ENABLED_PATH: the one switch the
    "Write like me" control writes. No card either way (it changes whether a
    profile is used, not what may leave the PC)."""
    try:
        import jarvis_voiceprint as VP
    except Exception:
        return _missing("\"Write like me\"")
    code, out = VP.handle_post(VP.ENABLED_PATH, {"enabled": bool(on)})
    return _say(code, out)


def _set_big_model_switch(switch: str, on: bool) -> Outcome:
    try:
        import jarvis_big_model as BM
    except Exception:
        return _missing("the big model")
    code, out = BM.request_change(switch, bool(on))
    return _say(code, out)


def set_big_model(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_big_model_switch("master", on)


def set_big_model_wiki(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_big_model_switch("wiki", on)


def set_big_model_deep_questions(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_big_model_switch("deep_questions", on)


def _set_second_card_feature(feature: str, on: bool) -> Outcome:
    try:
        import jarvis_second_card as SC
    except Exception:
        return _missing("the second graphics card")
    code, out = SC.request_change(feature, bool(on))
    return _say(code, out)


def set_second_card_combined(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_second_card_feature("combined", on)


def _set_second_card_suggestion(signal: str, on: bool) -> Outcome:
    try:
        import jarvis_second_card as SC
    except Exception:
        return _missing("the second graphics card")
    code, out = SC.handle_suggest_post({"signal": signal, "enabled": bool(on)})
    return _say(code, out)


def set_second_card_suggest_struggle(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_second_card_suggestion("struggle", on)


def set_second_card_suggest_correction(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_second_card_suggestion("correction", on)


# --- "what asks first": loosening a named action, the PC only -------------
# jarvis_owner_check.PC_ONLY_ACTIONS holds "loosen_what_asks_first" itself
# (the CARD's approval is PC-only+Hello); the REQUEST to raise that card is
# ALSO refused off this PC by jarvis_asks_first.request_tier itself
# (`_here(here, peer, local)`), which is what `peer`/`local` here feed.

#: What the owner might call each of the four readable things and the three
#: note-writes jarvis_asks_first.LOOSE already lists (its own action names).
_ASKS_FIRST_TARGETS = {
    # The GitHub READS switch (`github_inspect`, a LOOSE row since 2026-11-10
    # 23:00) had no spoken names at all until 2026-11-13, so the owner's own
    # sentences - the awareness audit's CONTROL-MATRIX C-3, the one cell that
    # matrix marked NOT VERIFIED - resolved to nothing and went to the model.
    # These are NAMES only, exactly like the seven below: the tier, the card,
    # the Windows Hello step and the PC-only refusal are all still
    # `jarvis_asks_first.request_tier`'s, and nothing here loosens anything.
    # ON is "ask me first" (the row's own ON), OFF is "stop asking" - the same
    # two states the Settings row has, reached by the same two cards.
    "github_inspect": ("my github", "reading my github", "the github reads",
                       "github reads", "my github reads", "you read my github",
                       "you read my git hub", "reading your github"),
    "calendar_read": ("my calendar", "the calendar", "reading my calendar"),
    "email_read": ("my email", "reading my email", "my mail"),
    "notes_search": ("my notes", "reading my notes", "searching my notes"),
    "home_read": ("home status", "reading home status", "my home assistant"),
    "append_obsidian_daily": ("my obsidian daily note", "writing my obsidian daily note"),
    "append_logseq_journal": ("my logseq journal", "writing my logseq journal"),
    "create_joplin_note": ("a joplin note", "a new joplin note", "writing a joplin note"),
    # The owner's trust levels (2026-12-12). The two phone rows are ordinary
    # LOOSE rows: "ask me first" is instant, "stop asking" is the PC's card
    # plus Windows Hello. The browser row is its own three-choice box
    # (jarvis_asks_first.BROWSER_ACTION); by asking, "ask me first" is its
    # "Always ask" and "stop asking" is its "Let me switch it on in the app" -
    # still one card plus Windows Hello on the PC, refused from the phone and
    # under Lockdown. The settings-file choice is only chosen in Settings.
    "phone_everyday": ("opening apps on my phone", "opening my phone apps",
                       "opening an app on my phone", "my phone's media keys"),
    "phone_screen_read": ("reading my phone screen", "reading my phone's screen",
                          "reading an app on my phone", "my phone screen"),
    "computer_read_named": ("reading a window i name", "reading a window i named",
                            "reading windows i name", "reading my pc windows"),
    "browser_read_named": ("reading websites i name", "reading a website i named",
                           "reading websites i named", "reading a website i name",
                           "the browser reads"),
}


def asks_first_targets() -> dict:
    """A copy, for jarvis_quick.py's grammar to build its own alias regex
    from - never hand-typed twice."""
    return dict(_ASKS_FIRST_TARGETS)


def find_asks_first_target(words: str) -> Optional[str]:
    bare = _bare(words)
    for action, names in _ASKS_FIRST_TARGETS.items():
        if any(bare == _bare(n) for n in names):
            return action
    return None


def set_asks_first(action: str, ask: bool, *, peer=None, local=None) -> Outcome:
    """`ask=True` is "ask me first again" (stricter, works from anywhere);
    `ask=False` is "stop asking" (looser, the PC only, one card plus
    Windows Hello - jarvis_asks_first.request_tier's own refusal, not a
    second one invented here)."""
    try:
        import jarvis_asks_first as AF
    except Exception:
        return _missing("\"what asks first\"")
    body = {"action": action, "ask": bool(ask)}
    if action == getattr(AF, "BROWSER_ACTION", None):
        # The browser box takes a choice, not a yes/no: "ask me first" is
        # "Always ask", "stop asking" is the in-app switch (card + Hello).
        body = {"action": action, "mode": "ask" if ask else "app"}
    code, out = AF.handle_tier(body, peer, local)
    return _say(code, out)


# --- offering a tool to the AI model at all (jarvis_asks_first.py) ----------
#
# SPOKEN NAMES FOR EVERY SWITCHABLE TOOL (2026-11-07, the live-parity audit's
# H7/LP-2). This table used to name the four reading tools alone, so 56 of the
# 60 switches Settings draws could not be reached by asking: measured, "Turn on
# the browser control tool." went to the model in typed chat and got an
# outside-text refusal in Atlas Live. The table is GENERATED from
# `jarvis_asks_first.TOOLS_SWITCHABLE` between the two markers below by
# `tools/gen_tool_targets.py` - do not edit the block by hand; run that tool
# (its `--check` mode fails the build when a tool is added, renamed or removed
# and the table was not regenerated).
#
# THE CARDS ARE UNCHANGED. This is only a NAME table: every switch still runs
# through `jarvis_asks_first.request_tool_enable` - ON is the PC only, one
# approval card plus Windows Hello; OFF is instant. Nothing here approves or
# loosens anything.
#
# THE CLOSED-WORLD RULE, and the whole safety of the sentences that read this
# table: `find_tool_target` matches a WHOLE alias and returns None otherwise,
# so a sentence naming no switchable tool falls through untouched. The tool
# grammar in jarvis_quick.py also demands the word "tool" in the sentence, so
# "turn off the kitchen light" and "turn off the timer" are still other
# features' (or the model's) and are never read as a tool switch
# (backend/test_settings_registry.py and backend/test_live_settings_parity.py
# pin that).
# BEGIN GENERATED: tool target names (tools/gen_tool_targets.py)
# The master GitHub group switch is the LAST row: find_tool_target
# walks this table in order, so any sentence naming one tool keeps it.
_TOOL_TARGETS = {
    'calendar_read': ('the calendar tool', 'calendar', 'my calendar', 'the calendar read tool', 'calendar read tool', 'the calendar read', 'calendar read'),
    'notes_search': ('the notes tool', 'notes', 'my notes', 'the notes search tool', 'notes search tool', 'the notes search', 'notes search'),
    'append_obsidian_daily': ('the append obsidian daily tool', 'append obsidian daily tool', 'the append obsidian daily', 'append obsidian daily', 'obsidian daily note', 'obsidian note'),
    'create_joplin_note': ('the create joplin note tool', 'create joplin note tool', 'the create joplin note', 'create joplin note', 'joplin note'),
    'append_logseq_journal': ('the append logseq journal tool', 'append logseq journal tool', 'the append logseq journal', 'append logseq journal', 'logseq journal'),
    'set_timer': ('the set timer tool', 'set timer tool', 'the set timer', 'set timer', 'timer'),
    'set_reminder': ('the set reminder tool', 'set reminder tool', 'the set reminder', 'set reminder', 'reminder'),
    'todo_add': ('the todo add tool', 'todo add tool', 'the todo add', 'todo add'),
    'todo_done': ('the todo done tool', 'todo done tool', 'the todo done', 'todo done'),
    'coming_up': ('the coming up tool', 'coming up tool', 'the coming up', 'coming up'),
    'cancel_scheduled': ('the cancel scheduled tool', 'cancel scheduled tool', 'the cancel scheduled', 'cancel scheduled'),
    'snooze_scheduled': ('the snooze scheduled tool', 'snooze scheduled tool', 'the snooze scheduled', 'snooze scheduled'),
    'edit_scheduled': ('the edit scheduled tool', 'edit scheduled tool', 'the edit scheduled', 'edit scheduled'),
    'protect_from_jarvis': ('the protect from atlas tool', 'protect from atlas tool', 'the protect from atlas', 'protect from atlas'),
    'github_search': ('the github search tool', 'github search tool', 'the github search', 'github search'),
    'send_file_to_phone': ('the send file to phone tool', 'send file to phone tool', 'the send file to phone', 'send file to phone', 'file to phone'),
    'calendar_write': ('the calendar write tool', 'calendar write tool', 'the calendar write', 'calendar write', 'calendar changing'),
    'story_add': ('the story add tool', 'story add tool', 'the story add', 'story add', 'story adding'),
    'vault_read': ('the vault read tool', 'vault read tool', 'the vault read', 'vault read'),
    'vault_write': ('the vault write tool', 'vault write tool', 'the vault write', 'vault write'),
    'vault_delete': ('the vault delete tool', 'vault delete tool', 'the vault delete', 'vault delete'),
    'quiz_me': ('the quiz me tool', 'quiz me tool', 'the quiz me', 'quiz me', 'the quiz tool', 'quiz tool'),
    'email_check': ('the email check tool', 'email check tool', 'the email check', 'email check'),
    'send_email': ('the send email tool', 'send email tool', 'the send email', 'send email'),
    'draft_email': ('the draft email tool', 'draft email tool', 'the draft email', 'draft email'),
    'tidy_inbox': ('the tidy inbox tool', 'tidy inbox tool', 'the tidy inbox', 'tidy inbox'),
    'home_read': ('the home status tool', 'home status', 'the home read tool', 'home read tool', 'the home read', 'home read'),
    'home_control': ('the home control tool', 'home control tool', 'the home control', 'home control'),
    'my_spending': ('the my spending tool', 'my spending tool', 'the my spending', 'my spending', 'spending summary', 'spending'),
    'retirement_whatif': ('the retirement whatif tool', 'retirement whatif tool', 'the retirement whatif', 'retirement whatif'),
    'shell_exec': ('the shell exec tool', 'shell exec tool', 'the shell exec', 'shell exec'),
    'control_computer': ('the control computer tool', 'control computer tool', 'the control computer', 'control computer'),
    'control_phone': ('the control phone tool', 'control phone tool', 'the control phone', 'control phone'),
    'browser_control': ('the browser control tool', 'browser control tool', 'the browser control', 'browser control'),
    'read_web_page': ('the read web page tool', 'read web page tool', 'the read web page', 'read web page', 'one web page', 'web page'),
    'read_web_pages': ('the read web pages tool', 'read web pages tool', 'the read web pages', 'read web pages', 'web pages', 'three web pages'),
    'web_archive': ('the web archive tool', 'web archive tool', 'the web archive', 'web archive', 'an old web page'),
    'connect_account': ('the connect account tool', 'connect account tool', 'the connect account', 'connect account'),
    'rea_investigate': ('the rea investigate tool', 'rea investigate tool', 'the rea investigate', 'rea investigate'),
    'android_app': ('the android app tool', 'android app tool', 'the android app', 'android app', 'the android builder', 'android builder', 'android app builder', 'android app building'),
    'send_message': ('the send message tool', 'send message tool', 'the send message', 'send message'),
    'calculator': ('the calculator tool', 'calculator tool', 'the calculator', 'calculator'),
    'memory_search': ('the memory search tool', 'memory search tool', 'the memory search', 'memory search'),
    'file_read': ('the file read tool', 'file read tool', 'the file read', 'file read'),
    'web_search': ('the web search tool', 'web search tool', 'the web search', 'web search'),
    'my_files': ('the my files tool', 'my files tool', 'the my files', 'my files'),
    'propose_plan': ('the propose plan tool', 'propose plan tool', 'the propose plan', 'propose plan'),
    'change_setting': ('the change setting tool', 'change setting tool', 'the change setting', 'change setting'),
    'feature_guide': ('the feature guide tool', 'feature guide tool', 'the feature guide', 'feature guide'),
    'show_visual': ('the picture cards tool', 'picture cards', 'picture card', 'the show visual tool', 'show visual tool', 'the show visual', 'show visual'),
    'project_read': ('the project read tool', 'project read tool', 'the project read', 'project read'),
    'review_changes': ('the review changes tool', 'review changes tool', 'the review changes', 'review changes'),
    'check_records': ('the check records tool', 'check records tool', 'the check records', 'check records'),
    'goals_list': ('the goals list tool', 'goals list tool', 'the goals list', 'goals list'),
    'goal_add': ('the goal add tool', 'goal add tool', 'the goal add', 'goal add'),
    'goal_progress': ('the goal progress tool', 'goal progress tool', 'the goal progress', 'goal progress'),
    'goal_done': ('the goal done tool', 'goal done tool', 'the goal done', 'goal done'),
    'story_look': ('the story look tool', 'story look tool', 'the story look', 'story look', 'story reading'),
    'conversation_find': ('the conversation find tool', 'conversation find tool', 'the conversation find', 'conversation find'),
    'conversation_open': ('the conversation open tool', 'conversation open tool', 'the conversation open', 'conversation open'),
    'phone_apps': ('the phone apps tool', 'phone apps tool', 'the phone apps', 'phone apps'),
    'plugin_list': ('the plugin list tool', 'plugin list tool', 'the plugin list', 'plugin list'),
    'plugin_switch': ('the plugin switch tool', 'plugin switch tool', 'the plugin switch', 'plugin switch'),
    'pack_list': ('the pack list tool', 'pack list tool', 'the pack list', 'pack list'),
    'pack_inspect': ('the pack inspect tool', 'pack inspect tool', 'the pack inspect', 'pack inspect'),
    'pack_install': ('the pack install tool', 'pack install tool', 'the pack install', 'pack install'),
    'pack_remove': ('the pack remove tool', 'pack remove tool', 'the pack remove', 'pack remove'),
    'send_text_message': ('the send text message tool', 'send text message tool', 'the send text message', 'send text message'),
    'refresh_abilities': ('the refresh abilities tool', 'refresh abilities tool', 'the refresh abilities', 'refresh abilities'),
    'self_portrait': ('the self portrait tool', 'self portrait tool', 'the self portrait', 'self portrait'),
    'setup_quiz': ('the setup quiz tool', 'setup quiz tool', 'the setup quiz', 'setup quiz'),
    'github_list': ('the github list tool', 'github list tool', 'the github list', 'github list'),
    'github_read_file': ('the github read file tool', 'github read file tool', 'the github read file', 'github read file'),
    'github_ci_status': ('the github ci status tool', 'github ci status tool', 'the github ci status', 'github ci status'),
    'github_comment': ('the github comment tool', 'github comment tool', 'the github comment', 'github comment'),
    'github_open_issue': ('the github open issue tool', 'github open issue tool', 'the github open issue', 'github open issue'),
    'github_rerun_workflow': ('the github rerun workflow tool', 'github rerun workflow tool', 'the github rerun workflow', 'github rerun workflow'),
    'github_create_repo': ('the github create repo tool', 'github create repo tool', 'the github create repo', 'github create repo'),
    'github_pr_scan': ('the github pr scan tool', 'github pr scan tool', 'the github pr scan', 'github pr scan', 'the github pull request scan tool', 'github pull request scan tool', 'the github pull request scan', 'github pull request scan'),
    'github_merge_pr': ('the github merge pr tool', 'github merge pr tool', 'the github merge pr', 'github merge pr', 'the github pull request merge tool', 'github pull request merge tool', 'the github pull request merge', 'github pull request merge'),
    'github_fix_and_push': ('the github fix and push tool', 'github fix and push tool', 'the github fix and push', 'github fix and push', 'the github pull request fix tool', 'github pull request fix tool', 'the github pull request fix', 'github pull request fix'),
    'github_pr_detail': ('the github pr detail tool', 'github pr detail tool', 'the github pr detail', 'github pr detail', 'the github pull request detail tool', 'github pull request detail tool', 'the github pull request detail', 'github pull request detail'),
    'github_open_pr': ('the github open pr tool', 'github open pr tool', 'the github open pr', 'github open pr', 'the github open pull request tool', 'github open pull request tool', 'the github open pull request', 'github open pull request'),
    'github_workflow': ('the github workflow tool', 'github workflow tool', 'the github workflow', 'github workflow'),
    'github_issue_labels': ('the github issue labels tool', 'github issue labels tool', 'the github issue labels', 'github issue labels', 'the github labels tool', 'github labels tool'),
    'github_edit_pr': ('the github edit pr tool', 'github edit pr tool', 'the github edit pr', 'github edit pr', 'the github pull request edit tool', 'github pull request edit tool', 'the github pull request edit', 'github pull request edit'),
    'github_pr_review': ('the github pr review tool', 'github pr review tool', 'the github pr review', 'github pr review', 'the github pull request review tool', 'github pull request review tool', 'the github pull request review', 'github pull request review'),
    'github_issue_state': ('the github issue state tool', 'github issue state tool', 'the github issue state', 'github issue state'),
    'approval_policy': ('the approval policy tool', 'approval policy tool', 'the approval policy', 'approval policy'),
    'project_create': ('the project create tool', 'project create tool', 'the project create', 'project create'),
    'project_seed_plan': ('the project seed plan tool', 'project seed plan tool', 'the project seed plan', 'project seed plan'),
    'project_decompose_plan': ('the project decompose plan tool', 'project decompose plan tool', 'the project decompose plan', 'project decompose plan'),
    'work_item_add': ('the work item add tool', 'work item add tool', 'the work item add', 'work item add'),
    'work_item_update_status': ('the work item update status tool', 'work item update status tool', 'the work item update status', 'work item update status'),
    'work_item_link_dependency': ('the work item link dependency tool', 'work item link dependency tool', 'the work item link dependency', 'work item link dependency'),
    'project_checkpoint_reflect': ('the project checkpoint reflect tool', 'project checkpoint reflect tool', 'the project checkpoint reflect', 'project checkpoint reflect'),
    'project_export_obsidian_hub': ('the project export obsidian hub tool', 'project export obsidian hub tool', 'the project export obsidian hub', 'project export obsidian hub'),
    'email_read': ('the email tool', 'email', 'my email'),
    'github_tools_group': ('the github tools', 'github tools', 'all the github tools', 'the github and review tools', 'the github group', 'github'),
}
# END GENERATED: tool target names (tools/gen_tool_targets.py)


def tool_targets() -> dict:
    return dict(_TOOL_TARGETS)


_PREFERRED_TOOL_TARGETS = ("calendar_read", "email_read", "notes_search",
                           "home_read")


def find_tool_target(words: str) -> Optional[str]:
    """The tool a spoken name belongs to, preferring the four reading tools.

    The four reading tools were the first ones a sentence could switch, and
    their own suites pin the sentences ("don't let the ai model read my email").
    The generated targets from every switchable tool can share a bare alias with
    one of them ("email" is both `email_read` and `email_check`), so the four are
    searched first and a collision never re-routes an old sentence (caught on
    the merged wave-8 branch, 2026-11-07).
    """
    bare = _bare(words)
    order = [t for t in _PREFERRED_TOOL_TARGETS if t in _TOOL_TARGETS]
    order += [t for t in _TOOL_TARGETS if t not in _PREFERRED_TOOL_TARGETS]
    for tool in order:
        if any(bare == _bare(n) for n in (_TOOL_TARGETS.get(tool) or ())):
            return tool
    return None


def set_reading_tool(tool: str, enabled: bool, *, peer=None, local=None) -> Outcome:
    """ON is the PC only, one card plus Windows Hello
    (jarvis_asks_first.request_tool_enable's own refusal); OFF is instant,
    from either app."""
    try:
        import jarvis_asks_first as AF
    except Exception:
        return _missing("offering a reading tool to the AI model")
    code, out = AF.handle_tools({"tool": tool, "enabled": bool(enabled)}, peer, local)
    return _say(code, out)


# --- already-covered by jarvis_quick.py's own grammar - registered here so
#     "open web search"/"open how jarvis talks" resolve, and so this file's
#     own tests can prove the two paths agree, never duplicated. ------------

def set_web_search_provider(provider: str, *, peer=None, local=None) -> Outcome:
    try:
        import jarvis_search as WS
    except Exception:
        return _missing("web search")
    return Outcome(True, WS.use(provider))


def set_personality(personality: str, *, peer=None, local=None) -> Outcome:
    """One of the ten personality presets (jarvis_manner.py, 2026-10-22).

    Cardless by design, like the manner: it changes how Atlas words things,
    never what it does, asks, approves or remembers. An unknown name is refused
    with the real ones, never guessed."""
    try:
        import jarvis_manner as MN
    except Exception:
        return _missing("\"the personality\"")
    ok, said = MN.set_personality(personality)
    if not ok:
        return Outcome(False, said)
    return Outcome(True, said)


def _personality_choices() -> dict:
    """Every spoken/typed name that really switches a preset -> its id.

    Read FRESH from jarvis_manner (the same callable shape the voices row
    uses), so a built-in renamed in the contract, or a saved "My Personalities"
    preset, appears here without a second hand-typed list."""
    try:
        import jarvis_manner as MN
        out = {}
        for preset in MN.all_personalities():
            for word in [preset["id"], preset.get("title") or ""] + list(
                    preset.get("aliases") or []):
                word = str(word or "").strip()
                if word:
                    out[word] = preset["id"]
        return out
    except Exception:
        return {"warm": "warm_peer", "plain": "tactical_ops"}


def set_manner(manner: str, *, peer=None, local=None) -> Outcome:
    try:
        import jarvis_manner as MN
    except Exception:
        return _missing("\"how atlas talks\"")
    code, out = MN.handle_set({"manner": manner})
    if code != 200 or not out.get("ok"):
        return Outcome(False, "Atlas could not change that setting just now.")
    word = "plainly" if manner == "plain" else "warmly and briefly"
    return Outcome(True, f"Done - Atlas now answers {word}.")


# The typed answer's layout (jarvis_answer_style.py, 2026-11-25): the same
# cardless dial as the manner, changed from Settings or through chat. The
# three labels and the change sentence are that module's OWN words, so this
# row, the Settings picker and the chat sentence cannot drift.
def _answer_style_choices() -> dict:
    """The three styles by their labels first (so the answer says the label),
    then the short ids and the words an owner actually types."""
    try:
        import jarvis_answer_style as AS
    except Exception:
        return {}
    out = {AS.LABEL[s]: s for s in AS.STYLES}
    out.update({"auto": AS.AUTO, "bullets": AS.BULLETS, "prose": AS.PROSE,
                "bullet points": AS.BULLETS, "bullets when it helps": AS.AUTO,
                "plain paragraphs": AS.PROSE})
    return out


def set_answer_style(style: str, *, peer=None, local=None) -> Outcome:
    try:
        import jarvis_answer_style as AS
    except Exception:
        return _missing("\"how a long answer is laid out\"")
    ok, _now, said = AS.handle_set({"style": style})
    return Outcome(bool(ok), said)


# What the microphone button does while Atlas is busy (jarvis_mic_press.py,
# 2026-12-21). Unlike its neighbours a chat change raises ONE card in either
# direction (the owner's ruling); the two apps' Settings taps go straight to
# that module's route.
def set_mic_press(mode: str, *, peer=None, local=None) -> Outcome:
    try:
        import jarvis_mic_press as MP
    except Exception:
        return _missing("\"the microphone button while Atlas is busy\"")
    ok, waiting, said = MP.request_from_chat(mode)
    return Outcome(bool(ok), said, waiting=waiting)


# The answer-button choices (jarvis_answer_buttons.py, 2026-12-14; the owner's
# "give the toggeable options a lot of customization that I can change through
# talking to atlas chat or in the settings"). Eight rows, one per choice, each
# reading its labels and ids from that module and saving through its ONE
# `handle_set` - the same function POST /api/answer-buttons calls - so a
# sentence and a tap cannot disagree. Cardless: wording and drawing only.
_ANSWER_BUTTONS_NAME = "the answer buttons' settings"


def _answer_buttons_choices(key: str):
    def build() -> dict:
        try:
            import jarvis_answer_buttons as JAB
        except Exception:
            return {}
        out = {JAB.LABELS[key][v]: v for v in JAB.CHOICES[key]}
        out.update({v: v for v in JAB.CHOICES[key]})
        out.update({k: v for k, v in JAB._ALIASES.get(key, {}).items()
                    if v in JAB.CHOICES[key]})
        return out
    return build


def _set_answer_buttons(key: str, value) -> Outcome:
    try:
        import jarvis_answer_buttons as JAB
    except Exception:
        return _missing(_ANSWER_BUTTONS_NAME)
    ok, said = JAB.handle_set({key: value})
    return Outcome(bool(ok), said)


def set_answer_buttons_show(value, *, peer=None, local=None) -> Outcome:
    return _set_answer_buttons("show", value)


def set_answer_buttons_count(value, *, peer=None, local=None) -> Outcome:
    return _set_answer_buttons("count", value)


def set_answer_buttons_detail(value, *, peer=None, local=None) -> Outcome:
    return _set_answer_buttons("detail", value)


def set_answer_buttons_pick(value, *, peer=None, local=None) -> Outcome:
    return _set_answer_buttons("pick", value)


def set_answer_buttons_often(value, *, peer=None, local=None) -> Outcome:
    return _set_answer_buttons("often", value)


def set_answer_buttons_other(value, *, peer=None, local=None) -> Outcome:
    return _set_answer_buttons("other", value)


def set_answer_buttons_kinds(value, *, peer=None, local=None) -> Outcome:
    return _set_answer_buttons("kinds", value)


def set_answer_buttons_layout(value, *, peer=None, local=None) -> Outcome:
    return _set_answer_buttons("layout", value)


def set_answer_buttons_again(value, *, peer=None, local=None) -> Outcome:
    return _set_answer_buttons("again", value)


def set_answer_buttons_follow(value, *, peer=None, local=None) -> Outcome:
    return _set_answer_buttons("follow", value)


def set_answer_buttons_reply(value, *, peer=None, local=None) -> Outcome:
    return _set_answer_buttons("reply", value)


def set_answer_buttons_side(value, *, peer=None, local=None) -> Outcome:
    return _set_answer_buttons("side", value)


# --------------------------------------------------------------------------
#   The desktop Settings page's own switch rows (2026-10-09): every
#   `<label class="toggle">` in jarvis-desktop/src/settings.html, in the
#   order the page has them, with the words the page shows.
#
#   WHY THIS IS NOT `BOOL_SETTINGS` ABOVE. `BOOL_SETTINGS` is the SPOKEN
#   table: jarvis_quick.py's grammar reads its `names` (jarvis_quick.py:2788)
#   and dispatches on its `set` (:3703-3709). A row here is a thing on a
#   SCREEN. They overlap on ten rows, and the overlap is 2-way on purpose:
#
#     * a row with no `setting` - 15 of the 26 - has NO spoken "adjust" and
#       no setter in this file at all (the switch is acted on by its own
#       desktop module, or by a Tauri command). Adding it to BOOL_SETTINGS
#       would make "turn on autostart" MATCH the grammar and then fail at
#       dispatch; nothing checks that today (backend/test_settings_registry.py
#       only round-trips two keys), so it would be a silent lie.
#     * a `BoolSetting` with no desktop row is the phone's own
#       ("phone_notifications") or lives on the Brain's Memory tab
#       ("background_learning", "learn_sensitive_topics").
#
#   Nothing in this table is ever spoken: `names` and `set` stay exactly
#   where they were. tools/gen_settings_cases.py turns this table into the
#   two byte-identical contract fixtures, the phone's SettingsCatalog.kt and
#   the desktop's settings-catalog.js, and splices the rows back into
#   settings.html between two markers - so the page, the fixtures and both
#   apps cannot drift apart. backend/test_settings_rows.py fails when a
#   hand-added toggle has no row here.
#
#   WORDS ARE A FALLBACK, NOT A SECOND OWNER - see `fallback` below. ELEVEN
#   rows have their visible words sent by the PC at read time
#   (`fallback=True`); for those, the text carried here is the sentence the
#   page shows before the read answers, exactly as the markup has it today.
#   Nothing may be changed HERE to change what the owner reads on those
#   rows: that is the PC's to say. (An earlier count of "12" in the handoff
#   added `spd-accept`; it does NOT belong - its span starts EMPTY and is
#   filled by a local constant, spending.js's BOX.acceptTick, so the PC
#   never sends it and the markup was never a fallback for it.)
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class SettingRow:
    """One `<label class="toggle">` row on the desktop's Settings page."""

    #: This row's identity: the `<input>`'s own id in settings.html, which
    #: is also what the desktop JavaScript looks the switch up by. Stable -
    #: never renamed.
    dom_id: str
    #: The BoolSetting this row is (side of) the same switch as, or None.
    #: None means no spoken "adjust" exists for it - see the note above.
    setting: Optional[str]
    #: The `<label>`'s own id, when the page puts one there so a module can
    #: hide or relabel the whole row. "" when the label carries no id.
    row_id: str
    #: The id of the `<span>` the label's words sit in, when it is NOT the
    #: `<input>`'s own id. "" when the span has no id (its parent `<label>`
    #: is then the only handle).
    label_span_id: str
    #: The id of the `class="toggle-detail"` span, or "" when that span
    #: carries no id of its own (two rows - `face-auto` and
    #: `cv-better-switch` - never got one). Separate from `has_detail`: a span
    #: without an id still exists and still has to be written back.
    detail_span_id: str
    #: What the page shows as the row's title, and its one-line detail, in
    #: PLAIN TEXT (the fixture is JSON, not markup - a detail containing
    #: `<code>` appears here as the words between the tags).
    label: str
    detail: str
    #: Position on the page, 1-based, top to bottom. Checked against the
    #: page's real order by the generator, the --check mode, the Python test
    #: and the desktop Node test - row order was unprotected before this.
    order: int
    #: The `<section class="card" id="...">` (or `<details id="more-options">`)
    #: this row sits inside. Checked to be a real card AND a SECTIONS id.
    section: str
    #: "desktop" (this row is the desktop's) or "phone" (the words belong to
    #: the phone; the desktop has no such row).
    owner: str
    #: How far the row's own `<label>` is indented in settings.html, in
    #: spaces. The rows do NOT all sit at one depth - `supervise` is three
    #: levels inside "More options", `face-auto` two - and the generated page
    #: has to put each one back exactly where it was, so the depth is
    #: recorded here rather than assumed. Checked against the page on every
    #: run of the generator, which fails loudly if it drifts.
    indent: int = 8
    #: True when the row has a `class="toggle-detail"` span at all. Five rows
    #: have none (`notif-quiet-enabled`, `sp-switch`, `be-switch`, `supervise`,
    #: `autostart`) - the page keeps those to a single line - and a span can
    #: exist without an id of its own (`face-auto`, `cv-better-switch`), which
    #: is why this is a flag rather than "detail_span_id is not empty".
    has_detail: bool = False
    #: The `<input ... />` tag VERBATIM, whitespace collapsed.
    #:
    #: This is the one place the table does not describe a row field by field.
    #: Twenty-five rows spell the tag the same way - `type="checkbox"`, the id,
    #: then any of `checked`/`data-live` - and could be built from flags. The
    #: twenty-second (`spd-accept`) cannot: the page writes
    #: `<input type="checkbox" id="spd-accept" />`, with the type first and the
    #: id second, and every other row the other way round. Rather than invent a
    #: flag meaning "the other word order", the tag itself is recorded, so the
    #: page cannot drift from it and no reader has to work out which flag
    #: produced which ordering.
    input_open: str = ""
    #: True when the label's `<span id="...">` shares its line with the words
    #: instead of opening a line above them. One row does this - `spd-accept`,
    #: whose span starts empty and is filled later by spending-settings.js.
    label_span_inline: bool = False
    #: True when `label_span_id` is the id of the WRAPPER span itself rather
    #: than of a child span inside it. One row does this - `spd-accept`, whose
    #: `<span id="spd-accept-text"></span>` IS the row's only span - and the
    #: renderer must then put the id on the line it already writes instead of
    #: wrapping it in a second span.
    label_span_is_wrapper: bool = False
    #: True when a row with no child span and no detail span still opens the
    #: wrapping `<span>` on a line of its own instead of sharing that line
    #: with the words. One row does this - `notif-quiet-enabled` - and the
    #: difference is whitespace INSIDE the span, so it cannot be worked out
    #: from the words; the page is the only thing that knows.
    span_on_own_line: bool = False
    #: For a phone-owned row: SettingsScreen.kt's `item(key = "...")`.
    phone_key: str = ""
    #: True when the PC sends this row's visible words at read time, so the
    #: text above is the FALLBACK the page starts with, never the words the
    #: owner ends up reading.
    fallback: bool = False
    #: Extra attributes on the `<input>`, reproduced verbatim in settings.html.
    checked: bool = False
    hidden: bool = False
    data_live: bool = False
    #: False for the ONE `<label class="toggle">` that is not a settings
    #: switch at all: `spd-accept` is the spending screen's "accept every
    #: column" control, and its label carries `hidden`. It is described here
    #: (so the page and this table still agree, and the count stays honest)
    #: and flagged `setting_row=False` so nothing treats it as a preference.
    setting_row: bool = True
    #: For a phone-owned row: the Kotlin the words above are copied FROM, so
    #: the two can be compared by eye (there is no build step that reads the
    #: Kotlin, and the phone may one day read the catalogue for it instead).
    source: str = ""


#: The desktop page's 31 toggle rows, in page order. The PAGE-OWNED rows
#: (owner="desktop") are generated into settings.html between its
#: "settings-toggles:begin/end" markers; the two phone rows are carried for
#: the phone's SettingsCatalog.kt only.
SETTINGS_ROWS: tuple = (
    # ------------------------------------------------------------------
    #   The desktop page's own 31 rows, in page order. Every field that
    #   the page can answer for itself (the ids, and the label and detail
    #   words, line breaks included) was read FROM settings.html; the
    #   rest - which BoolSetting a row is the same switch as, which card
    #   it sits in - was written by hand and is checked, not guessed, by
    #   tools/gen_settings_cases.py.
    # ------------------------------------------------------------------
    SettingRow(
        "voice-one-moment",
        "one_moment",
        "",
        "",
        "voice-one-moment-detail",
        'Say "One moment" if I\'m kept waiting',
        '',
        1,
        "voice",
        "desktop",
        indent=8,
        has_detail=True,
        fallback=True),
    SettingRow(
        "voice-heard-sound",
        None,
        "",
        "",
        "voice-heard-sound-detail",
        'Play a short sound when I finish speaking',
        '',
        2,
        "voice",
        "desktop",
        indent=8,
        has_detail=True,
        fallback=True),
    # "Click through to what is behind" (2026-10-10, the integration
    # evaluation, docs/INTEGRATION-EVAL-2026-10-10.md): the floating face stops
    # taking clicks everywhere except on the animal itself. Off by default and
    # applied at once, and it has no spoken "adjust" of its own - it is a
    # cosmetic switch on the row below "Floating face", so it needs no entry
    # in BOOL_SETTINGS (see that list's own note).
    SettingRow(
        "cv-face-switch",
        "voice_follows_face",
        "",
        "cv-face-title",
        "cv-face-detail",
        'Voice follows the face',
        '',
        3,
        "voices",
        "desktop",
        indent=12,
        has_detail=True,
        fallback=True),
    # The floating progress box (2026-12-04): this computer's own switch.
    SettingRow(
        "cv-better-switch",
        "better_voice",
        "",
        "",
        "",
        'Make custom voices on the second graphics card',
        'A more natural copy of the voice. Turning it on shows you an approval card first; turning it off happens at once.',
        4,
        "voices",
        "desktop",
        indent=12,
        has_detail=True),
    # 2026-12-14 ("the atlas background job window even when blank remains
    # open in the bottom right corner even though nothing is running"): the box
    # now hides when nothing is really running; this keeps it up anyway.
    SettingRow(
        "hf-enabled",
        "handsfree",
        "",
        "hf-enabled-label",
        "hf-enabled-detail",
        'Hands-free mode',
        '',
        5,
        "handsfree",
        "desktop",
        indent=10,
        has_detail=True,
        fallback=True),
    # 2026-12-14 ("two powershell windows always open when i restart my
    # computer. i want this to not be visible"): the model servers' console
    # windows, hidden by default (model_windows.rs, scripts/hide-lane-window.ps1).
    SettingRow(
        "mn-humor",
        "humor",
        "",
        "",
        "mn-humor-detail",
        'Occasional light humour in answers',
        '',
        6,
        "manner",
        "desktop",
        indent=10,
        has_detail=True,
        fallback=True,
        data_live=True),
    SettingRow(
        "mn-match-style",
        "match_style",
        "",
        "",
        "mn-match-style-detail",
        'Match my style',
        '',
        7,
        "manner",
        "desktop",
        indent=10,
        has_detail=True,
        fallback=True,
        data_live=True),
    SettingRow(
        "mn-read-moment",
        "read_moment",
        "",
        "",
        "mn-read-moment-detail",
        'Read the moment',
        '',
        8,
        "manner",
        "desktop",
        indent=10,
        has_detail=True,
        fallback=True,
        data_live=True),
    SettingRow(
        "mn-pick-up",
        "pick_up",
        "",
        "",
        "mn-pick-up-detail",
        'Offer to pick up where we left off',
        '',
        9,
        "manner",
        "desktop",
        indent=10,
        has_detail=True,
        fallback=True,
        data_live=True),
    SettingRow(
        "mn-learn-corrections",
        "learn_corrections",
        "",
        "",
        "mn-learn-corrections-detail",
        'Adjust my wording when I correct it',
        '',
        10,
        "manner",
        "desktop",
        indent=10,
        has_detail=True,
        fallback=True,
        data_live=True),
    SettingRow(
        "mn-follow-through",
        "follow_through",
        "",
        "",
        "mn-follow-through-detail",
        'Ask how things went',
        '',
        11,
        "manner",
        "desktop",
        indent=10,
        has_detail=True,
        fallback=True,
        data_live=True),
    SettingRow(
        "mn-just-results",
        "just_results",
        "",
        "",
        "mn-just-results-detail",
        'Tell me less',
        '',
        12,
        "manner",
        "desktop",
        indent=10,
        has_detail=True,
        fallback=True,
        data_live=True),
    SettingRow(
        "coach-enabled",
        "prompt_coach",
        "",
        "coach-enabled-label",
        "coach-enabled-detail",
        'Prompt coach',
        '',
        13,
        "prompt-coach",
        "desktop",
        indent=10,
        has_detail=True,
        fallback=True),
    SettingRow(
        "learning-background",
        "background_learning",
        "",
        "learning-background-label",
        "",
        'Background learning',
        "",
        14,
        "learning",
        "desktop",
        indent=10,
        label_span_is_wrapper=True),
    SettingRow(
        "learning-sensitive",
        "learn_sensitive_topics",
        "",
        "learning-sensitive-label",
        "",
        'Also remember sensitive topics automatically',
        "",
        15,
        "learning",
        "desktop",
        indent=10,
        label_span_is_wrapper=True),
    SettingRow(
        "learning-paraphrase",
        "learn_paraphrase",
        "",
        "learning-paraphrase-label",
        "",
        'Save facts even when Atlas had to reword them',
        "",
        16,
        "learning",
        "desktop",
        indent=10,
        label_span_is_wrapper=True),
    SettingRow(
        "br-senders",
        "briefing_senders",
        "br-senders-row",
        "",
        "",
        'Show who new emails are from',
        'The briefing lists who your newest unread emails are from (up to 5), next to how many there are. Off: the number only. Turning it on shows you an approval card first; turning it off happens at once.',
        17,
        "briefing-settings",
        "desktop",
        indent=10,
        has_detail=True),
    SettingRow(
        "notif-alarms",
        "pc_alarm_sounds",
        "notif-alarms-row",
        "",
        "",
        'Alarms and urgent alerts',
        'Alarms and urgent "tell me when" alerts ring until dismissed. They break through Windows Focus Assist so you do not miss them.',
        18,
        "notifications",
        "desktop",
        indent=8,
        has_detail=True,
        checked=True),
    SettingRow(
        "notif-reminders",
        "pc_reminder_sounds",
        "notif-reminders-row",
        "",
        "",
        'Reminders, timers and to-dos',
        'Timers, reminders and to-do items chime once when they are due and offer Snooze.',
        19,
        "notifications",
        "desktop",
        indent=8,
        has_detail=True,
        checked=True),
    SettingRow(
        "notif-briefing",
        "pc_briefing_notification",
        "notif-briefing-row",
        "",
        "",
        'Morning briefing',
        'Tells you when your morning briefing is ready to read in the Brain.',
        20,
        "notifications",
        "desktop",
        indent=8,
        has_detail=True,
        checked=True),
    SettingRow(
        "notif-handoff",
        "pc_handoff_notification",
        "notif-handoff-row",
        "",
        "",
        'Website needs you (Solve it here)',
        'Tells you when a website or support chat pauses at a captcha or sign-in page.',
        21,
        "notifications",
        "desktop",
        indent=8,
        has_detail=True,
        checked=True),
    SettingRow(
        "notif-setup",
        "pc_setup_notification",
        "notif-setup-row",
        "",
        "",
        'Personalize Atlas',
        'Reminds you, once at launch, that the Personalize Atlas quiz is still unfinished.',
        22,
        "notifications",
        "desktop",
        indent=8,
        has_detail=True,
        checked=True),
    SettingRow(
        "notif-quiet-enabled",
        "pc_quiet_hours",
        "notif-quiet-row",
        "",
        "",
        'Turn on quiet hours',
        "",
        23,
        "notifications",
        "desktop",
        indent=8,
        span_on_own_line=True),
    SettingRow(
        "pc-switch",
        "pictures",
        "",
        "pc-switch-label",
        "",
        'Making pictures',
        "",
        24,
        "pictures",
        "desktop",
        indent=10,
        label_span_is_wrapper=True),
    SettingRow(
        "sp-switch",
        "screen_picture",
        "",
        "sp-switch-label",
        "",
        'Turn on Picture mode (slow)',
        "",
        25,
        "screen-look",
        "desktop",
        indent=10,
        label_span_is_wrapper=True),
    SettingRow(
        "ws-enabled",
        "web_search",
        "",
        "ws-enabled-label",
        "ws-enabled-detail",
        'Web search',
        '',
        26,
        "web-search",
        "desktop",
        indent=10,
        has_detail=True,
        fallback=True),
    SettingRow(
        "ws-archive",
        "web_archive",
        "",
        "ws-archive-label",
        "ws-archive-detail",
        'Look up old pages in the web archive',
        '',
        27,
        "web-search",
        "desktop",
        indent=10,
        has_detail=True,
        fallback=True),
    SettingRow(
        "ws-ask",
        "ask_before_every_search",
        "",
        "ws-ask-label",
        "ws-ask-detail",
        'Ask before every web search',
        '',
        28,
        "web-search",
        "desktop",
        indent=10,
        has_detail=True,
        fallback=True),
    SettingRow(
        "dk-auto-box",
        None,
        "",
        "dk-auto-label",
        "dk-auto-detail",
        'Start web search by itself',
        '',
        29,
        "docker",
        "desktop",
        indent=12,
        has_detail=True,
        fallback=True),
    # "Learning" (2026-10-28, the settings audit's G1): the switches that had
    # a route and a spoken name but no Settings row anywhere. Each is the SAME
    # switch as the Brain's: `set_background_learning` posts
    # /api/memory/learning, `set_learn_sensitive` posts
    # /api/memory/learning/sensitive and `set_learn_paraphrase` (2026-11-02)
    # posts /api/memory/learning/paraphrase, through the same Rust commands the
    # Brain uses (learning-settings.js). ON raises one approval card; OFF is at
    # once.
    # The row's own words are this page's, always: the state line under each
    # row is the PC's (GET /api/memory/learning), so no fallback flag.
    SettingRow(
        "be-switch",
        "headless_browser",
        "",
        "be-switch-label",
        "",
        'Let Atlas use the windowless browser (Obscura)',
        "",
        30,
        "browser-engine",
        "desktop",
        indent=10,
        label_span_is_wrapper=True),
    SettingRow(
        "adblock-switch",
        None,
        "",
        "adblock-switch-label",
        "",
        'Block ads and trackers',
        "",
        31,
        "browser-engine",
        "desktop",
        indent=10,
        label_span_is_wrapper=True),
    SettingRow(
        "spd-accept",
        None,
        "spd-accept-wrap",
        "spd-accept-text",
        "",
        '',
        "",
        32,
        "spending",
        "desktop",
        indent=12,
        input_open='<input type="checkbox" id="spd-accept" />',
        label_span_inline=True,
        label_span_is_wrapper=True,
        setting_row=False,
        hidden=True),
    SettingRow(
        "sbx-switch",
        "sandbox_exec",
        "",
        "sbx-switch-label",
        "",
        'Let Atlas run small Python scripts for sums and averages',
        "",
        33,
        "sandbox",
        "desktop",
        indent=10,
        label_span_is_wrapper=True),
    SettingRow(
        "follow-system",
        None,
        "",
        "",
        "follow-system-detail",
        'Match Windows light or dark mode',
        (
        'Daylight when Windows is light, your dark theme when it is dark.\n'
        'A switch waits until Atlas is idle, never mid-approval.\n'),
        34,
        "appearance-card",
        "desktop",
        indent=8,
        has_detail=True),
    SettingRow(
        "floating-enabled",
        None,
        "",
        "",
        "floating-detail",
        'Floating face',
        (
        "A small window, always on top, that shows only Atlas's face -\n"
        'no text box. Drag it anywhere. Say "open a chat", or press\n'
        'Alt+Space, to bring up the real Atlas bar. Alt+Shift+F shows\n'
        'or hides this face (see Shortcuts below to change either key).\n'),
        35,
        "appearance-card",
        "desktop",
        indent=8,
        has_detail=True),
    SettingRow(
        "floating-click-through",
        None,
        "",
        "floating-click-through-label",
        "floating-click-through-detail",
        'Click through to what is behind',
        (
        "Clicks on the floating face go to whatever is behind it, except on\n"
        'the animal itself - so it can still be dragged, and the face stops\n'
        'getting in the way of whatever is underneath. Off to start.\n'),
        36,
        "appearance-card",
        "desktop",
        indent=8,
        has_detail=True),
    SettingRow(
        "progress-box-show",
        None,
        "",
        None,
        "progress-box-detail",
        'Floating progress box',
        (
        "A small box in the bottom right corner, shown only while Atlas is\n"
        'working on something. On to start.\n'),
        37,
        "appearance-card",
        "desktop",
        indent=8,
        has_detail=True),
    SettingRow(
        "progress-box-always",
        None,
        "",
        None,
        "progress-box-always-detail",
        'Keep the progress box on screen when nothing is running',
        (
        'Off to start: the box hides itself once nothing is running, and\n'
        'comes back when Atlas starts on something.\n'),
        38,
        "appearance-card",
        "desktop",
        indent=8,
        has_detail=True),
    SettingRow(
        "model-windows-show",
        None,
        "",
        None,
        "model-windows-detail",
        "Show the model servers' windows",
        (
        'The two black windows the model servers run in at start-up. Off\n'
        'to start, so they run out of sight; their logs are kept either\n'
        'way. On is only for fixing a problem.\n'),
        39,
        "appearance-card",
        "desktop",
        indent=8,
        has_detail=True),
    SettingRow(
        "sky-show",
        None,
        "",
        "sky-show-label",
        "sky-show-detail",
        'Show the sun and moon behind the face',
        '',
        40,
        "animal-options",
        "desktop",
        indent=12,
        has_detail=True,
        fallback=True),
    SettingRow(
        "face-auto",
        None,
        "",
        "",
        "",
        'Auto adjust',
        (
        'Picks quality and frame rate for this computer, and steps down\n'
        'if the face runs slow. On a capable graphics chip an animal can\n'
        'go up to Maximum.\n'),
        41,
        "animal-options",
        "desktop",
        indent=10,
        has_detail=True),
    SettingRow(
        "hud-open-bar-show",
        None,
        "",
        "",
        "hud-open-bar-detail",
        'Show the "Open the Atlas bar" button',
        (
        "On: the button sits beside the big window's own chat box, and\n"
        'opens the Atlas bar ready to type. Off: the button is not drawn\n'
        'there. The chat box, its Send and the microphone button are\n'
        'unchanged, and Alt+Space still opens the Atlas bar.\n'),
        42,
        "hud-window",
        "desktop",
        indent=8,
        has_detail=True),
    # "Making pictures" (the owner's decision of 2026-09-27; pictures.patch,
    # JARVIS-API section 129). The one switch that belongs to the Pictures card
    # and, with the record button above it, the one row on the page whose
    # subject is a whole feature rather than a behaviour. It is linked to its
    # BoolSetting (`pictures`), so "turn on making pictures" and this row are
    # the same switch through the same function.
    #
    # The words are NOT a fallback: `set_pictures` answers in its own sentence
    # and the paragraph above the row carries the PC's own state line, but the
    # row's own label is this page's, always.
    #
    # WHERE IT SITS (2026-10-28, the settings audit's G3): the switch is back in
    # its OWN card, id="pictures", inside that card's `pc-body`. A bad merge on
    # 2026-10-11 (7380ad8f8) had swapped it into the id-less "Startup and logs"
    # card and moved `supervise` into `pc-body`, so the Pictures card held the
    # wrong switch and the registry was the only record of where each belonged.
    SettingRow(
        "sec-app-lock",
        None,
        "",
        "",
        "sec-app-lock-detail",
        'App lock',
        '',
        43,
        "security",
        "desktop",
        indent=8,
        has_detail=True,
        fallback=True),
    SettingRow(
        "sec-private",
        None,
        "",
        "",
        "sec-private-detail",
        'Windows Hello for memory lists and chat history',
        '',
        44,
        "security",
        "desktop",
        indent=8,
        has_detail=True,
        fallback=True),
    SettingRow(
        "sec-hide-capture",
        None,
        "",
        "",
        "sec-hide-capture-detail",
        'Hide Atlas from screen capture',
        (
        "Off by default. On: Atlas is left out of\n"
        'screenshots, recordings and screen sharing while a pairing code or\n'
        'recovery code is showing, or while a lock has something hidden. On\n'
        'a remote screen it then looks black or missing. Off: anything that\n'
        'can see your screen can see those too.'),
        45,
        "security",
        "desktop",
        indent=8,
        has_detail=True),
    # "Data and maths sandbox" (LM-1C, 2026-10-18). The row's own label is this
    # page's; the state line under it is the PC's (GET /api/sandbox), so both
    # apps show the same sentence and the same card result. The row is last on
    # the page and sits in its own card, id="sandbox".
    SettingRow(
        "supervise",
        None,
        "",
        "",
        "",
        'Let Atlas Desktop start and stop Atlas',
        "",
        46,
        "start-jarvis",
        "desktop",
        indent=10),
    SettingRow(
        "autostart",
        None,
        "",
        "",
        "",
        'Start Atlas Desktop when Windows starts',
        "",
        47,
        "more-options",
        "desktop",
        indent=10),
    # Hands-free mode (2026-11-04; jarvis_handsfree.py, JARVIS-API section 191).
    # The last row on the page: appended, never inserted, so every other row's
    # own position is untouched. The row is the switch; the card above it in
    # Settings says what it does, and the words are the PC's own.
    # ------------------------------------------------------------------
    #   The phone's own two rows. There is no desktop toggle for
    #   either, so they are never spliced into settings.html; the
    #   phone reads their words from SettingsCatalog.kt. `source`
    #   records the Kotlin the words were copied from, so the two can
    #   be compared by eye - nothing checks it automatically.
    # ------------------------------------------------------------------
    SettingRow(
        dom_id="watch-notify",
        setting="smartwatch_notifications",
        row_id="",
        label_span_id="",
        detail_span_id="",
        label='Show notifications on a compatible watch',
        detail='Off by default: every notification (approval cards, timers, reminders, "tell me when") stays on this phone only.',
        order=1,
        indent=8,
        section="watch-notify",
        owner="phone",
        phone_key="watch-notify",
        source="WatchNotifyPlate.kt:87-90",
    ),
    SettingRow(
        dom_id="phone-notify",
        setting="phone_notifications",
        row_id="",
        label_span_id="",
        detail_span_id="",
        label='Let your phone read notifications',
        detail='Off by default. Atlas never sees a phone notification unless you turn this on AND add at least one app below.',
        order=2,
        indent=8,
        section="phone-notify",
        owner="phone",
        phone_key="phone-notify",
        source="PhoneNotificationsPlate.kt:107-110",
    ),
    # "Data and maths sandbox" (LM-1C, 2026-10-18): the phone's own row, drawn
    # by SandboxPlate.kt from the SAME answer as the desktop's card.
    SettingRow(
        dom_id="sandbox",
        setting="sandbox_exec",
        row_id="",
        label_span_id="",
        detail_span_id="",
        label='Data and maths sandbox',
        detail='Off by default. Let the AI model run a small Python script for sums, averages and percentages, in its own sandbox with no network and no file writes. Turning it on asks first.',
        order=3,
        indent=8,
        section="sandbox",
        owner="phone",
        phone_key="sandbox",
        source="SandboxPlate.kt:120-126",
    ),
)

#: The rows that belong on the desktop page, in page order.
DESKTOP_ROWS: tuple = tuple(r for r in SETTINGS_ROWS if r.owner == "desktop")

#: dom id -> row, for a direct lookup.
_ROWS_BY_ID = {r.dom_id: r for r in SETTINGS_ROWS}


def setting_row(dom_id: str) -> Optional[SettingRow]:
    return _ROWS_BY_ID.get(dom_id)


# --------------------------------------------------------------------------
#   The plain, simple on/off settings: one alias table, one setter each.
#   jarvis_quick.py's grammar looks a name up here, then calls `set`.
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class BoolSetting:
    key: str
    names: tuple
    #: The matching SECTIONS id, for "open <section>" and for the feature list's
    #: "can I change this, and where?" link. None only when the switch has no
    #: card of its own anywhere (none today: the two learning switches gained
    #: the `learning` card on 2026-10-28, the settings audit's G1). Kept
    #: Optional so a future switch can say plainly that it has no page yet
    #: rather than point at a place that does not exist.
    section: Optional[str]
    set: Callable[..., Outcome] = field(repr=False)
    #: What each state is called, for "is background learning on?" - not
    #: built yet (open question for a later pass); kept here so the table
    #: is the one place that would grow it.
    on_word: str = "on"
    off_word: str = "off"


# --- smart memory (jarvis_smart_memory.py, 2026-12-13) ---------------------

def _set_smart(key: str, label: str, on: bool) -> Outcome:
    """One of the five smart memory switches, through the module's ONE writer
    (`jarvis_smart_memory.set_switch`) - the same call the Settings rows on
    both apps make through POST /api/memory/smart. Cardless either way: each
    switch only decides whether Atlas asks (or saves a passing question), and
    none removes anything by itself."""
    try:
        import jarvis_smart_memory as SM
    except Exception:
        return _missing(f"smart memory ({label})")
    out = SM.set_switch(key, bool(on))
    return _say(200 if out.get("ok") else 400, out)


def set_skip_questions(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_smart("skip_questions", "skip passing questions", on)


def set_worth_cards(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_smart("worth_cards", "ask about old trivia", on)


def set_quiet_recall(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_smart("quiet_recall", "quieter recall", on)


def set_fade_unused(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_smart("fade_unused", "ask about facts Atlas never uses", on)


def set_merge_repeats(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_smart("merge_repeats", "ask about facts said twice", on)


# --- the auto Wi-Fi reconnect (jarvis_wifi.py, 2026-11-08; ruling Q4) ------

def set_wifi_auto_reconnect(on: bool, *, peer=None, local=None) -> Outcome:
    """Turn the auto Wi-Fi reconnect on or off - through the module's own door.

    RULING Q4 GUARDRAIL 4 (2026-11-08): turning it ON is exactly ONE
    `change_own_config` card and nothing is written until the owner answers it;
    turning it OFF is instant and cardless. `jarvis_wifi.request_enabled` is the
    ONE implementation the chat phrase, the Settings switch and the Live voice
    path all reach, and it is the same function the module's own route calls.
    """
    try:
        import jarvis_wifi as WIFI
    except Exception:
        return _missing("the auto Wi-Fi reconnect")
    code, out = WIFI.request_enabled(bool(on))
    return _say(code, out)


# --- the job helper (jarvis_job_hunt.py, 2026-12-27) -----------------------

def set_job_helper(on: bool, *, peer=None, local=None) -> Outcome:
    """The job helper's ONE switch. This setter raises no card of its own, so turning it
    ON in chat gets the registry's one `change_own_config` card; OFF is at once."""
    try:
        import jarvis_job_hunt as JH
        JH.set_enabled(bool(on))
    except Exception:
        return _missing("the job helper")
    return _say(200, {"message": "Done. The job helper is on." if on else
                      "Done. The job helper is off. What you saved is kept."})


def set_story_backup(on: bool, *, peer=None, local=None) -> Outcome:
    """"Also back up my story folders" (jarvis_backup.py, 2026-12-27). This setter raises
    no card of its own, so turning it ON in chat gets the registry's one card; OFF is at
    once."""
    try:
        import jarvis_backup as B
        B.set_stories(bool(on))
    except Exception:
        return _missing("the story folder backup")
    return _say(200, {"message": "Done. Each backup now copies your Story desk folder too." if on
                      else "Done. Story folders are no longer backed up."})


# --- the price and flight radar (jarvis_price_radar.py, 2026-11-27) --------

def set_price_radar(on: bool, *, peer=None, local=None) -> Outcome:
    """The radar's ONE switch: OFF at once, ON is ONE approval card.

    `jarvis_price_radar.request_enabled` is the ONE implementation this chat
    phrase, any Settings row and the module's own route all reach - never a
    second writer. It raises the `price_radar_enable` card only on the way ON
    and writes nothing until the owner approves it; OFF is instant, cardless
    and withdraws a waiting card. No scheduled check runs until this switch is
    on (the owner's ruling of 2026-11-27)."""
    try:
        import jarvis_price_radar as R
    except Exception:
        return _missing("the price and flight radar")
    code, out = R.request_enabled(bool(on))
    return _say(code, out)


# --- the product check (jarvis_product_check.py, 2026-12-03) ----------------

def set_product_check(on: bool, *, peer=None, local=None) -> Outcome:
    """The product check's ONE switch: OFF at once, ON is ONE approval card.

    `jarvis_product_check.request_enabled` is the ONE implementation this chat
    phrase, any Settings row and the module's own route reach - never a second
    writer. It raises the `product_check_enable` card only on the way ON and
    writes nothing until the owner approves it."""
    try:
        import jarvis_product_check as P
    except Exception:
        return _missing("the product check")
    code, out = P.request_enabled(bool(on))
    return _say(code, out)


# --- the vault organizer (jarvis_vault_organizer.py, 2026-12-11) -----------

def set_vault_organizer(on: bool, *, peer=None, local=None) -> Outcome:
    """The vault organizer's ONE switch: OFF at once, ON is ONE approval card.

    `jarvis_vault_organizer.request_enabled` is the ONE implementation the
    spoken sentence, the module's own route and this registry reach - never a
    second writer. The registry row only gives chat, Atlas Live, "what can you
    change" and the model's `change_setting` tool the same door (2026-12-11
    settings-by-chat audit)."""
    try:
        import jarvis_vault_organizer as V
    except Exception:
        return _missing("the vault organizer")
    code, out = V.request_enabled(bool(on))
    return _say(code, out)


# --- check-ins you write yourself (jarvis_checkin_list.py, 2026-12-12) ------

def set_checkin_list(on: bool, *, peer=None, local=None) -> Outcome:
    """The check-in list's ONE switch: OFF at once, ON is ONE approval card.

    `jarvis_checkin_list.request_enabled` is the ONE implementation the route
    (both apps' Settings), this row (chat, Atlas Live, the model's
    `change_setting` tool) and nothing else reach - never a second writer."""
    try:
        import jarvis_checkin_list as CL
    except Exception:
        return _missing("the check-in list")
    code, out = CL.request_enabled(bool(on))
    return _say(code, out)


#: How often the check-in list is looked at: the module's own EVERY_CHOICES,
#: in words. Changing it is at once (it changes how often, never what is read).
_CHECKIN_EVERY_CHOICES = {
    "every hour": "1", "1 hour": "1", "hourly": "1",
    "every 2 hours": "2", "2 hours": "2", "every two hours": "2",
    "every 3 hours": "3", "3 hours": "3", "every three hours": "3",
    "every 4 hours": "4", "4 hours": "4", "every four hours": "4",
    "every 6 hours": "6", "6 hours": "6", "every six hours": "6",
    "every 8 hours": "8", "8 hours": "8", "every eight hours": "8",
    "every 12 hours": "12", "12 hours": "12", "every twelve hours": "12",
    "once a day": "24", "every day": "24", "daily": "24", "24 hours": "24",
}


def set_checkin_every(value, *, peer=None, local=None) -> Outcome:
    """How often the check-in list is looked at, through the module's own
    `set_every` - the same call the route and the chat sentence make."""
    try:
        import jarvis_checkin_list as CL
    except Exception:
        return _missing("the check-in list")
    code, out = CL.set_every(value)
    return _say(code, out)


# --- the pull request worker (jarvis_pr_worker.py, 2026-12-15) -------------

def set_pr_worker(on: bool, *, peer=None, local=None) -> Outcome:
    """The pull request worker's ONE switch: OFF at once, ON is ONE card.

    `jarvis_pr_worker.request_enabled` is the ONE implementation the chat
    phrase, the Settings row and the route reach - never a second writer."""
    try:
        import jarvis_pr_worker as W
    except Exception:
        return _missing("the pull request worker")
    code, out = W.request_enabled(bool(on))
    return _say(code, out)


# --- the timeline's three sources (jarvis_timeline.py, 2026-12-11) ----------

def _set_timeline(source: str, label: str, on: bool) -> Outcome:
    """One timeline source: OFF at once, ON is ONE `change_own_config` card,
    decided by `jarvis_timeline.request` - the same call the chat sentence
    "turn on chats in my timeline" makes."""
    try:
        import jarvis_timeline as T
    except Exception:
        return _missing(f"the timeline ({label})")
    code, out = T.request(source, bool(on))
    return _say(code, out)


def set_timeline_chats(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_timeline("chats", "chats", on)


def set_timeline_habits(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_timeline("habits", "habits", on)


def set_timeline_mood(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_timeline("mood", "mood", on)


# --- hands off, you take over (jarvis_hands_off.py, 2026-12-19) -------------

def set_hands_off_enabled(on: bool, *, peer=None, local=None) -> Outcome:
    """"Hands off". At once in BOTH directions, no card: ON only adds a way for
    the owner to stop a job Atlas is doing in another program, and OFF puts the
    jobs back as they were (Stop everything still stops them).
    `jarvis_hands_off.set_enabled`, the same call the PC's Settings card makes."""
    try:
        import jarvis_hands_off as HO
    except Exception:
        return _missing("hands off")
    try:
        out = HO.set_enabled(bool(on))
    except Exception as exc:
        return Outcome(False, "The Hands off setting could not be saved "
                              f"({type(exc).__name__}).")
    return _say(200, out)


def set_hands_off_after(value: str, *, peer=None, local=None) -> Outcome:
    """What happens after the owner takes over: "ask" (wait for continue) or
    "resume" (carry on once the mouse and keys are still). At once, no card:
    either way Atlas only continues the job the owner already approved, and
    every step re-reads the window first."""
    try:
        import jarvis_hands_off as HO
    except Exception:
        return _missing("hands off")
    try:
        out = HO.set_after(str(value))
    except Exception as exc:
        return Outcome(False, "The Hands off choice could not be saved "
                              f"({type(exc).__name__}).")
    return _say(200, out)


# --- show me where to click (jarvis_show_where.py, 2026-12-13) --------------

def set_show_where_enabled(on: bool, *, peer=None, local=None) -> Outcome:
    """"Show me where to click". At once in BOTH directions, no card: it only
    ever reads one window when the owner asks, never clicks, and OFF only stops
    that read. `jarvis_show_where.set_enabled`, the same call the PC's Settings
    card makes."""
    try:
        import jarvis_show_where as SW
    except Exception:
        return _missing("show me where to click")
    try:
        out = SW.set_enabled(bool(on))
    except Exception as exc:
        return Outcome(False, "The Show me where to click setting could not be saved "
                              f"({type(exc).__name__}).")
    return _say(200, out)


def set_point_on_screen_enabled(on: bool, *, peer=None, local=None) -> Outcome:
    """"Pointing and notes on screen" (Skydive part 2). OFF by default; at once
    both ways, no card: it only draws marks, never clicks. The same call the
    PC's Settings card makes."""
    try:
        import jarvis_show_where as SW
    except Exception:
        return _missing("pointing and notes on screen")
    try:
        out = SW.set_point_enabled(bool(on))
    except Exception as exc:
        return Outcome(False, "The Pointing and notes on screen setting could not be saved "
                              f"({type(exc).__name__}).")
    return _say(200, out)


def set_show_targets_enabled(on: bool, *, peer=None, local=None) -> Outcome:
    """"Show targets before clicking" (Skydive part 3). OFF by default; at once
    both ways, no card: it only adds marks and a way to stop Atlas."""
    try:
        import jarvis_show_where as SW
    except Exception:
        return _missing("show targets before clicking")
    try:
        out = SW.set_targets_enabled(bool(on))
    except Exception as exc:
        return Outcome(False, "The Show targets before clicking setting could not be saved "
                              f"({type(exc).__name__}).")
    return _say(200, out)


# --- the checks between briefings (jarvis_initiative.gap_watch, 2026-12-13) -

def set_gap_watch(on: bool, *, peer=None, local=None) -> Outcome:
    """The checks between briefings: `jarvis_limits.change`, the same route the
    two apps' Limits rows call. Neither direction asks - it reads only this PC's
    to-do list and adds quiet lines to the daily list - so OFF and ON are both
    at once."""
    try:
        import jarvis_limits as LIM
    except Exception:
        return _missing("the checks between briefings")
    code, out = LIM.change({"key": "gap_watch", "value": bool(on)}, peer=peer, local=local)
    return _say(code, out, on_ok=("Done - I'll check for late to-dos a few times a day."
                                  if on else "Done - no checks between briefings."))


# --- cloud help for mini agents (jarvis_helpers.py, 2026-12-26) -------------

def set_helpers_cloud_help(on: bool, *, peer=None, local=None) -> Outcome:
    """Cloud help for mini agents: `[helpers] cloud_help`, through
    `jarvis_limits.change` - the same route the Limits row on both apps calls.
    ON is a loosening and raises its one card there; OFF is at once. Every send
    still asks its own `helpers_cloud_help` card."""
    try:
        import jarvis_limits as LIM
    except Exception:
        return _missing("cloud help for mini agents")
    code, out = LIM.change({"key": "helpers_cloud_help", "value": bool(on)},
                           peer=peer, local=local)
    return _say(code, out, on_ok=("Done. A mini agent that did not finish may now offer to ask "
                                  "the cloud, on one card each time that shows every word sent."
                                  if on else
                                  "Done. Mini agents no longer offer cloud help."))


# --- fewer stray chats (jarvis_chat_tidy.py, 2026-12-15) ---------------------

def _set_chat_tidy(which: str, on: bool) -> Outcome:
    """Either of the two chat-tidy suggestion switches, through the module's
    own setter - at once both ways, no card: each only adds or removes a
    suggestion line, and every archive is still the owner's own words."""
    try:
        import jarvis_chat_tidy as CT
    except Exception:
        return _missing("the chat tidy suggestions")
    said = (CT.set_continue if which == "continue" else CT.set_tidy)(bool(on))
    return Outcome(ok=True, said=said)


def set_chat_continue(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_chat_tidy("continue", on)


def set_chat_tidy_weekly(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_chat_tidy("weekly", on)


# --- when Atlas speaks up by itself (jarvis_offers.py, 2026-12-24) ----------

def _set_offers(which: str, on: bool) -> Outcome:
    """Either of the two things Atlas may bring up, through the module's own
    setter - at once both ways, no card: each only adds or removes an offer,
    and how many a day stays the "suggestions" number."""
    try:
        import jarvis_offers as OF
    except Exception:
        return _missing("Atlas's own suggestions")
    return Outcome(ok=True, said=OF.set_on(which, bool(on)))


def set_feature_questions(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_offers("questions", on)


def set_tool_ideas(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_offers("ideas", on)

# --- call recording's three switches (jarvis_call_notes.py, 2026-12-12) -----

def _set_call_recording(key: str, label: str, on: bool) -> Outcome:
    """One of call recording's switches: OFF at once, ON is ONE
    `change_own_config` card, decided by `jarvis_call_notes.request_choice` -
    the one door this table, Atlas Live and the settings tool all reach."""
    try:
        import jarvis_call_notes as CN
    except Exception:
        return _missing(label)
    code, out = CN.request_choice(key, bool(on))
    return _say(code, out)


def set_call_recording(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_call_recording("enabled", "call recording", on)


def set_call_recording_keep_audio(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_call_recording("keep_audio", "keeping the sound of recorded calls", on)


def set_call_recording_consent(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_call_recording("consent_handled", "the call-recording consent switch", on)

# --- the coaching dial and pause (jarvis_coaching.py, 2026-12-12) ----------

def _coaching_choices() -> dict:
    """The dial's three positions by their labels first, then the short ids
    and the words an owner actually says."""
    try:
        import jarvis_coaching as CO
    except Exception:
        return {}
    out = {CO.LABEL[p]: p for p in CO.PUSHES}
    out.update({"off": CO.OFF, "gentle": CO.GENTLE, "firm": CO.FIRM,
                "default": CO.GENTLE, "normal": CO.GENTLE, "strict": CO.FIRM})
    return out


def set_coaching_push(value: str, *, peer=None, local=None) -> Outcome:
    """The push dial. Cardless either way: it only narrows or restores the
    owner's own habit and goal nudges. The module's handle_set() is the one
    writer the chat sentence and both apps' Settings rows reach too."""
    try:
        import jarvis_coaching as CO
    except Exception:
        return _missing("coaching")
    ok, _now, said = CO.handle_set(value)
    return Outcome(bool(ok), said)


def set_coaching_paused(on: bool, *, peer=None, local=None) -> Outcome:
    """The pause: ON quiets every coaching nudge until it is turned off again
    (a pause for a number of days is the chat sentence or the apps' buttons);
    OFF resumes at once. No card either way."""
    try:
        import jarvis_coaching as CO
    except Exception:
        return _missing("the coaching pause")
    if on:
        ok, said = CO.handle_pause(None)
    else:
        ok, said = CO.handle_resume()
    return Outcome(bool(ok), said)

# --- search everywhere's four places (jarvis_search_everywhere.py, 2026-12-13) -

def _set_search_everywhere(source: str, on: bool) -> Outcome:
    """One place search everywhere looks in. At once in BOTH directions, no
    card: a switch only narrows or restores which of the owner's own places one
    search reads, and the answer never leaves the PC or reaches a model -
    `jarvis_search_everywhere.set_source`, the same call the Settings switch
    and the chat sentence make."""
    try:
        import jarvis_search_everywhere as SE
    except Exception:
        return _missing("search everywhere")
    try:
        out = SE.set_source(source, bool(on))
    except SE.Refused as exc:
        return Outcome(False, str(exc))
    except Exception as exc:
        return Outcome(False, "Search everywhere's setting could not be saved "
                              f"({type(exc).__name__}).")
    return _say(200, out)


# --- old chats by meaning (jarvis_chat_meaning.py, 2026-12-27) ---------------

def set_search_chats_by_meaning(on: bool, *, peer=None, local=None) -> Outcome:
    """"Find old chats by meaning". At once both ways, no card: nothing leaves
    the PC either way, and OFF deletes every fingerprint
    (`jarvis_chat_meaning.set_enabled`, the same call POST /api/find/settings
    makes)."""
    try:
        import jarvis_chat_meaning as CM
    except Exception:
        return _missing("meaning search for old chats")
    try:
        out = CM.set_enabled(bool(on))
    except Exception as exc:
        return Outcome(False, "The meaning search setting could not be saved "
                              f"({type(exc).__name__}).")
    return _say(200, out)


# --- routines you say once (jarvis_routines.py, 2026-12-13) -------------------

def set_routines_enabled(on: bool, *, peer=None, local=None) -> Outcome:
    """"Run routines by name". At once in BOTH directions, no card: a routine
    is only ever the owner's own sentences, each of which keeps its own card
    when it runs, and OFF only stops saved names from running - nothing is
    deleted. `jarvis_routines.set_enabled`, the same call both Settings cards
    make."""
    try:
        import jarvis_routines as RT
    except Exception:
        return _missing("routines")
    try:
        out = RT.set_enabled(bool(on))
    except Exception as exc:
        return Outcome(False, "The routines setting could not be saved "
                              f"({type(exc).__name__}).")
    return _say(200, out)


# --- how full is this chat (jarvis_chat_fullness.py, 2026-12-13) ------------

def set_chat_fullness_line(on: bool, *, peer=None, local=None) -> Outcome:
    """"Show how full the chat is". At once in BOTH directions, no card: it only
    shows or hides a line under the chat. `jarvis_chat_fullness.set_enabled`,
    the same call both apps' Settings switch makes."""
    try:
        import jarvis_chat_fullness as CF
    except Exception:
        return _missing("show how full the chat is")
    try:
        out = CF.set_enabled(bool(on))
    except Exception as exc:
        return Outcome(False, "The chat fullness setting could not be saved "
                              f"({type(exc).__name__}).")
    return _say(200, out)


# --- reading new things (jarvis_reading_log.py, 2026-12-26) -------------------

def _set_background(key: str, value: str) -> Outcome:
    """One of the three reading settings. At once, no card: it changes when and
    how the owner hears about things Atlas may already read, never what."""
    try:
        import jarvis_reading_log as RL
    except Exception:
        return _missing("reading new things")
    try:
        words = RL.set_setting(key, value)
    except RL.LogError as exc:
        return Outcome(False, str(exc))
    except Exception as exc:
        return Outcome(False, f"That reading setting could not be saved ({type(exc).__name__}).")
    return _say(200, {"ok": True, "message": words})


def set_chat_topic_notes(on: bool, *, peer=None, local=None) -> Outcome:
    """Topic notes from saved chats: ON is ONE card, OFF is at once."""
    try:
        import jarvis_chat_notes as CN
    except Exception:
        return _missing("chat topic notes")
    try:
        got = CN.set_enabled(bool(on))
    except Exception as exc:
        return Outcome(False, f"Chat topic notes could not be changed ({type(exc).__name__}).")
    return Outcome(bool(got.get("ok")), str(got.get("words") or ""), waiting=bool(got.get("waiting")))


def set_email_notes(on: bool, *, peer=None, local=None) -> Outcome:
    """Short notes about new email: ON is ONE card, OFF is at once."""
    try:
        import jarvis_mail_notes as MN
    except Exception:
        return _missing("email notes")
    try:
        got = MN.set_enabled(bool(on))
    except Exception as exc:
        return Outcome(False, f"Email notes could not be changed ({type(exc).__name__}).")
    return Outcome(bool(got.get("ok")), str(got.get("words") or ""), waiting=bool(got.get("waiting")))


def set_background_how_often(value: str, *, peer=None, local=None) -> Outcome:
    return _set_background("how_often", value)


def set_background_on_find(value: str, *, peer=None, local=None) -> Outcome:
    return _set_background("on_find", value)


def set_background_redo(value: str, *, peer=None, local=None) -> Outcome:
    return _set_background("redo", value)


def set_search_everywhere_chats(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_search_everywhere("chats", on)


def set_search_everywhere_facts(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_search_everywhere("facts", on)


def set_search_everywhere_files(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_search_everywhere("files", on)


def set_search_everywhere_notes(on: bool, *, peer=None, local=None) -> Outcome:
    return _set_search_everywhere("notes", on)


BOOL_SETTINGS: tuple = (
    BoolSetting("background_learning",
               ("background learning", "automatic learning", "learn automatically",
                "learning automatically"),
               "learning", set_background_learning),
    BoolSetting("learn_sensitive_topics",
               ("remembering sensitive topics automatically",
                "also remember sensitive topics automatically",
                "sensitive topics automatically", "auto-remembering sensitive topics",
                "remembering sensitive topics", "remember sensitive topics",
                "also remember sensitive topics",
                "remember sensitive topics automatically"),
               "learning", set_learn_sensitive),
    # 2026-11-02, "Save facts even when Atlas had to reword them" (off by
    # default). A spoken name like the other two, so "turn on saving facts in
    # Atlas's own words" reaches the same route the Brain's switch and the
    # phone post to. Its section is "learning": it is one of the learning
    # switches and it belongs in that card, not a new one.
    BoolSetting("learn_paraphrase",
               ("saving facts in Atlas's own words",
                "saving facts even when Atlas had to reword them",
                "facts in Atlas's own words", "reworded facts"),
               "learning", set_learn_paraphrase),
    # Usage history (2026-12-31). The switch itself sits on the "How Atlas is
    # doing" stats in the Brain window on both apps; ON is one card.
    BoolSetting("usage_history",
               ("usage history", "keeping usage history", "speed history",
                "timing history", "usage stats", "recording usage"),
               None, set_usage_history),
    BoolSetting("lights_without_card",
               ("lights without asking", "lights, plugs and fans without a card",
                "lights without a card", "switching lights without asking"),
               "asks-first", set_lights_without_card),
    BoolSetting("prompt_coach",
               ("prompt coach", "the prompt coach", "prompt coaching",
                "coaching my prompts"),
               "prompt-coach", set_prompt_coach),
    # Hands-free mode (2026-11-04, the owner's own request; jarvis_handsfree.py,
    # docs/JARVIS-API.md section 191). ONE card to turn it on
    # (`handsfree_enable`), instant to turn it off - the module's own
    # request_enabled decides that, never this table. Its section is the
    # Settings card that carries the switch, and the feature list's own row
    # covers `settings.handsfree`, so "how do I change this?" points at a real
    # switch. The names are exactly the words the owner used ("hands-free",
    # "handsfree"), including the spacing a speech-to-text engine may return.
    BoolSetting("handsfree",
               ("hands-free mode", "hands free mode", "hands-free", "hands free",
                "handsfree", "hands free setting"),
               "handsfree", set_handsfree),
    # The Anti-Slop filter (2026-10-28, `miqdadbadjuber/anti-slop` v3.2.23,
    # MIT, rules distilled into jarvis_antislop.py). A cardless preference in
    # both directions: it changes the WORDS Atlas writes and nothing else -
    # no network door, no folder, no action, no gate. OFF is also the state a
    # PC that has never run it is in, and the prompt block costs 0 tokens
    # while it is off.
    #
    # `section` IS None ON PURPOSE, and it already broke a suite once when it
    # was set to "manner" (2026-10-28). A BoolSetting's `section` does not mean
    # "the page this feature is described on": `jarvis_feature_guide.
    # switches_for()` reads it to decide WHICH SWITCHES A FEATURE ROW COVERS, so
    # naming "manner" made the "How Atlas talks" row carry TWO switches
    # (`anti-slop` and `humour`), and its own sentence degraded from "say turn
    # on humour" to "It has more than one switch". The Settings card this row's
    # switch is drawn on is bespoke (`contract/feature-controls.json` records
    # `desktop_row: null` for it for the same reason), so it is not a section
    # link. `backend/test_feature_guide.py`'s single-switch test is what caught
    # it; leave this None until a real generated row exists.
    #
    # THE NAMES ARE SHORT ON PURPOSE, and it is a merge decision rather than a
    # style one: `contract/feature-controls.json` holds these three for this
    # switch (written by the Settings half), and `tools/check_feature_controls.py`
    # requires them to be equal, word for word. The fuller phrasings a person
    # actually says - "the anti-slop filter", "ai slop filter" - are reached by
    # the registry's own tolerant matcher (`find_bool_setting_words`), which
    # accepts words that CONTAIN one whole name; `backend/test_antislop.py`
    # pins both of them, so the shorter list costs no reach.
    BoolSetting("antislop",
               ("anti-slop", "anti slop", "slop filter"),
               None, set_antislop),
    # Smart memory (2026-12-13, the owner's "build all of them with the
    # ability to turn them off"): five switches, each through
    # jarvis_smart_memory.set_switch, cardless either way. Section None: they are drawn as their
    # own "Smart memory" block inside the Learning card, and a section link
    # would hand them to the learning rows' own switches; the feature row
    # `smart-memory` links them by hand (jarvis_feature_guide.EXTRA_CONTROLS).
    BoolSetting("skip_questions",
               ("skip passing questions", "skipping passing questions",
                "skip trivia", "skipping trivia"),
               None, set_skip_questions),
    BoolSetting("worth_cards",
               ("ask about old trivia", "asking about old trivia",
                "worth keeping cards", "worth keeping questions"),
               None, set_worth_cards),
    BoolSetting("quiet_recall",
               ("quieter recall", "quiet recall", "the quieter recall"),
               None, set_quiet_recall),
    BoolSetting("fade_unused",
               ("ask about facts atlas never uses", "asking about unused facts",
                "ask about unused facts", "fading unused facts", "fade unused facts"),
               None, set_fade_unused),
    BoolSetting("merge_repeats",
               ("ask about facts said twice", "asking about facts said twice",
                "said twice cards", "merging repeats", "merge repeats"),
               None, set_merge_repeats),
    # The Atlas-owned local calendar (2026-10-29): ON when no settings file
    # says otherwise, OFF hides every surface and keeps every event. Its
    # `section` is None because the Settings card that will draw this switch
    # is the next slice - a SettingRow here would have to be spliced into
    # settings.html and driven by a Tauri command, and a page row with nothing
    # behind it is a dead control. The typed switch is real now, and the
    # contract records the desktop/phone halves as planned, honestly.
    BoolSetting("jarvis_calendar",
               ("local calendar", "the local calendar", "atlas local calendar",
                "my local calendar"),
               None, set_jarvis_calendar),
    BoolSetting("ask_before_every_search",
               ("asking before every web search", "ask before every search",
                "asking before every search"),
               "web-search", set_ask_every_search),
    BoolSetting("web_search",
               ("web search", "searching the web", "the web search", "web searching",
                "searching the internet"),
               "web-search", set_web_search),
    BoolSetting("web_archive",
               ("the web archive", "web archive", "web archive lookups",
                "looking up old pages", "the wayback machine", "wayback machine"),
               "web-search", set_web_archive),
    BoolSetting("smartwatch_notifications",
               ("smartwatch notifications", "watch notifications",
                "notifications on my watch"),
               "watch-notify", set_watch_notify),
    BoolSetting("phone_notifications",
               ("phone notifications", "reading phone notifications",
                "notifications on my phone"),
               "phone-notify", set_phone_notifications),
    BoolSetting("screen_picture",
               ("picture mode", "picture mode for my screen", "reading pictures of my screen",
                "looking at pictures of my screen"),
               "screen-look", set_screen_picture),
    BoolSetting("headless_browser",
               ("the headless browser", "headless browser", "obscura", "the obscura browser",
                "the browser with no window"),
               "browser-engine", set_browser_engine),
    # "The data and maths sandbox" (LM-1, 2026-10-18). The ONE tool whose
    # switch is its own rather than a line in [tools].enabled: default OFF, and
    # ON is one normal change_own_config card. Its `section` is the Settings
    # card that draws the switch (the owner approved a real control on
    # 2026-10-22; the feature guide maps "is the sandbox on?" to it).
    BoolSetting("sandbox_exec",
               ("the data sandbox", "data sandbox", "the data and maths sandbox",
                "the python sandbox", "the small python sandbox", "the sandbox",
                "small python scripts", "the data and maths tool"),
               "sandbox", set_sandbox_exec),
    # The auto Wi-Fi reconnect (2026-11-08; the owner's ask, ruling Q4). Default
    # ON; turning it ON is ONE `change_own_config` card, OFF is instant. Its
    # Section is the Settings card that draws the switch, so "open the Wi-Fi
    # reconnect" reaches a real place and "is wifi reconnect on?" is read from
    # the module's own state file.
    # "Searchable recordings and videos" (F5 S2, the owner's decision of
    # 2026-10-19: readable transcript text, ON by default). Its switch is the
    # shipped `[media_index] enabled = true`; the owner's own file wins, so OFF
    # is instant, and turning it back ON is one normal card (set_media_index,
    # above). The desktop's Settings card is the hand-written panel in
    # `media-index` (disclosure, switch and one Delete); the phone has no card
    # yet (ARCHITECTURE section 8 records that follow-up honestly).
    BoolSetting("media_index",
               ("searchable recordings", "the recording index", "the media index",
                "searchable media", "the recordings index", "searchable videos",
                "recording and video search", "search my recordings"),
               "media-index", set_media_index),
    # "Making pictures" (the owner's decision of 2026-09-27; pictures.patch,
    # JARVIS-API section 129). Its own switch, OFF by default: the second card
    # is shared with the everyday model, and CLAUDE.md's rule is that a feature
    # using the second card stays off until THAT feature is measured. Both
    # directions happen at once - see set_pictures above for why that is not a
    # loosening.
    BoolSetting("pictures",
               ("making pictures", "making pictures on the pc", "the picture maker",
                "drawing pictures", "asking for a picture"),
               "pictures", set_pictures),
    BoolSetting("briefing_senders",
               ("senders in my briefing", "showing senders in my briefing",
                "email senders in the morning briefing"),
               "briefing-settings", set_briefing_senders),
    # The 30B coder (2026-10-11, the owner asked for it by name). OFF by
    # default; turning it ON is ONE card (change_own_config), OFF is instant.
    # It is the one model here that needs BOTH cards, so it pauses the two
    # live lanes and puts them back when it stops - jarvis_big_coder.py.
    BoolSetting("big_coder",
               ("the big coding model", "the big coder", "the 30B coder",
                "the thirty billion coder", "the coder for big jobs"),
               None, set_big_coder),
    # --- the eight that used to be reachable only by opening Settings
    # (2026-10-13). Each already had a route and a tier; this adds the phrase
    # and nothing else. The `section` is the Settings card the owner is sent
    # to by "open ...", so a person can still finish the job by hand.
    BoolSetting("pc_alarm_sounds",
               ("alarm sounds", "the alarm sound", "alarms and urgent alerts",
                "notifications for alarms", "pc alarm sounds"),
               "notifications", set_pc_alarm_sounds),
    BoolSetting("pc_reminder_sounds",
               ("reminder sounds", "the reminder sound", "reminder chimes",
                "notifications for reminders", "reminders timers and to-dos"),
               "notifications", set_pc_reminder_sounds),
    BoolSetting("pc_briefing_notification",
               ("the briefing notification", "briefing notifications",
                "notify me when the briefing is ready",
                "the morning briefing notification"),
               "notifications", set_pc_briefing_notification),
    BoolSetting("pc_handoff_notification",
               ("the website needs me notification", "website needs you",
                "notifications when a website needs me",
                "the solve it here notification"),
               "notifications", set_pc_handoff_notification),
    # Wave B, "Personalize Atlas" (2026-11-03): the reminder that the setup
    # quiz is still unfinished. One row beside the other five PC-notification
    # switches, and cardless either way like them (`loosening="none"`).
    BoolSetting("pc_setup_notification",
               ("the personalize atlas reminder", "personalize atlas reminder",
                "the personalize atlas notification",
                "the setup reminder", "the setup notification"),
               "notifications", set_pc_setup_notification),
    BoolSetting("pc_quiet_hours",
               ("quiet hours", "the quiet hours", "quiet hours on the pc",
                "the pc's quiet hours"),
               "notifications", set_pc_quiet_hours),
    # The shorter tool list (2026-12-13): Settings, Limits on both apps.
    BoolSetting("full_tool_list",
               ("the full tool list", "full tool list", "every tool",
                "all the tools", "the whole tool list", "full tool list fallback"),
               None, set_full_tool_list),
    BoolSetting("steady_tool_picking",
               ("steadier tool picking", "steady tool picking", "steadier tools"),
               None, set_steady_picking),
    BoolSetting("say_missed_tool",
               ("saying when a tool would have helped", "missed tool hints",
                "switched-off tool hints", "the missed tool line"),
               None, set_missed_tool_line),
    # Model auto-pick (2026-12-13): both rows on the Limits screen of both apps.
    # Auto-pick's "switch every time" mode (the owner's pick, 2026-12-14).
    BoolSetting("model_switch_every_time",
               ("switching every time", "switch every time", "swap every time",
                "swapping every time", "model switching every time",
                "switching models every time"),
               None, set_model_switch_every_time),

    # A plain "Hey Atlas" starts Atlas Live (2026-12-13): "turn off plain hey
    # atlas starting live" goes back to one sentence. Its control is a ROW in
    # the Limits card on both apps (jarvis_limits' `live_wake_alone_starts`),
    # not a section switch, so section None - like `antislop`: with "limits"
    # it would become that card's ONLY switch, and "turn on limits and
    # frequency" would have flipped it.
    BoolSetting("live_wake_alone_starts",
               ("plain hey atlas starting live", "plain hey atlas opening live",
                "hey atlas starting live", "hey atlas opening live",
                "hey atlas on its own starting live",
                "starting live with just hey atlas",
                "opening live with just hey atlas",
                "a plain hey atlas starts live",
                "a plain hey atlas opens live"),
               None, set_live_wake_alone_starts),
    # A dropped file send from the phone carries on (2026-12-26). Its control
    # is a row in the Limits card on both apps, so section None.
    BoolSetting("upload_resume",
               ("resuming uploads", "resume uploads", "upload resume",
                "resuming dropped uploads", "resuming dropped file sends",
                "carrying on dropped file sends", "carry on dropped sends"),
               None, set_upload_resume),
    # Screenshot word search (2026-12-26), a Limits row on both apps.
    BoolSetting("screenshot_search",
               ("screenshot search", "screenshot word search", "searching my screenshots",
                "reading my screenshots"),
               None, set_screenshot_search),
    # The file cleaner (2026-12-26). Its controls are rows in the Limits card
    # on both apps, so section None.
    BoolSetting("file_cleaner",
               ("the file cleaner", "file cleaner", "the screenshot cleaner",
                "screenshot cleaner", "screenshot clean up"),
               None, set_file_cleaner),
    # "Search, then book" (jarvis_web_tasks.py, 2026-12-20): a Limits row on
    # both apps. ON asks one card (a loosening), OFF is at once.
    BoolSetting("forms_after_search",
               ("forms after a web search", "filling in forms after a web search",
                "fill in a form after a web search", "booking after a web search",
                "search then book", "search and book"),
               None, set_forms_after_search),
    # Cloud help for mini agents (jarvis_helpers.py, 2026-12-26): a Limits row on
    # both apps. ON asks one card (a loosening), OFF is at once.
    BoolSetting("helpers_cloud_help",
               ("cloud help for mini agents", "cloud help for the mini agents",
                "mini agents cloud help", "cloud help for helpers",
                "cloud help for my helpers", "mini agent cloud help"),
               None, set_helpers_cloud_help),
    # Logins for named websites (jarvis_web_tasks.py part 2, 2026-12-20).
    BoolSetting("website_logins",
               ("website logins", "web site logins", "logins for websites",
                "site logins", "saved website logins", "website sign-ins"),
               None, set_website_logins),
    # Tools that turn on by themselves for the task (2026-12-20).
    BoolSetting("auto_tools",
               ("turning on tools for a request", "automatic tools", "auto tools",
                "tools turning on by themselves", "turning on the tools a request needs",
                "tools on demand", "switching on read-only tools itself",
                "switch on read only tools yourself"),
               None, set_auto_tools),
    # Watching a website job, and running it in the background (2026-12-20).
    BoolSetting("live_view",
               ("the live view", "live view", "watching website jobs",
                "the website live view", "watching atlas on a website",
                "the browser live view"),
               None, set_live_view),
    # The PC's App control switch (2026-12-30).
    BoolSetting("app_control_pc",
               ("app control", "app control on this pc", "app control on the pc",
                "pc app control", "the pc's app control"),
               None, set_app_control),
    BoolSetting("background_web_jobs",
               ("website jobs in the background", "background website jobs",
                "background mode", "the background mode", "running website jobs in the background",
                "the minimized browser"),
               None, set_background_web),
    # Paying with a card the website saved (2026-12-20).
    BoolSetting("pay_saved_card",
               ("paying with a saved card", "pay with a saved card",
                "paying with the website's saved card", "paying on websites",
                "website payments", "saved card payments"),
               None, set_pay_saved_card),
    # "Keep the next model ready in memory" (2026-12-14): a Limits row in both
    # apps ([swap_warm] enabled), not a generated Settings toggle row.
    BoolSetting("keep_next_model_ready",
               ("keeping the next model ready",
                "keep the next model ready",
                "the next model ready in memory",
                "keeping the next model in memory",
                "faster model swaps",
                "fast model swaps",
                "the model swap speed-up"),
               None, set_keep_next_model_ready),
    # "Occasional light humour in answers" (settings.html id="mn-humor").
    # Wording only: it never changes what Atlas does, so no card either way.
    BoolSetting("humor",
               ("humour", "humor", "light humour", "light humor",
                "jokes in your answers", "the humour switch"),
               "manner", set_humor),
    # "Match my style" (settings.html id="mn-match-style", 2026-12-12): short
    # gets short, casual gets casual. Wording only, at once, no card.
    BoolSetting("match_style",
               ("matching my style", "match my style", "matching my writing style",
                "style matching", "mirroring my style", "the match my style switch"),
               "manner", set_match_style),
    # "Read the moment" (settings.html id="mn-read-moment", 2026-12-12): softer
    # late at night, quicker in the morning, shorter by voice. Wording only.
    BoolSetting("read_moment",
               ("reading the moment", "read the moment", "time of day tone",
                "adjusting to the time of day", "the read the moment switch"),
               "manner", set_read_moment),
    # "Offer to pick up where we left off" (settings.html id="mn-pick-up",
    # 2026-12-12): a new chat offers the last one in one line. No card.
    BoolSetting("pick_up",
               ("picking up where we left off", "pick up where we left off",
                "picking up where I left off", "pick up where I left off",
                "the offer to pick up my last chat", "offering my last chat"),
               "manner", set_pick_up),
    # "Adjust my wording when I correct it" (settings.html id="mn-learn-corrections",
    # 2026-12-12): "too long" moves a wording dial and says so once. No card.
    BoolSetting("learn_corrections",
               ("adjusting my wording when I correct it",
                "adjust my wording when I correct it",
                "adjusting my wording", "adjust my wording",
                "the adjust my wording switch"),
               "manner", set_learn_corrections),
    # "Ask how things went" (settings.html id="mn-follow-through", 2026-12-12):
    # one gentle "how did it go?" after something the owner mentioned. No card.
    BoolSetting("follow_through",
               ("asking how things went", "ask how things went",
                "follow-through", "follow through", "the follow-through switch",
                "asking how it went", "ask how it went"),
               "manner", set_follow_through),
    # "Tell me less" (settings.html id="mn-just-results", 2026-12-31).
    BoolSetting("just_results",
               ("tell me less", "the tell me less switch", "just the results",
                "just results", "shorter updates"),
               "manner", set_just_results),
    # "Voice follows the face" (settings.html id="cv-face-switch"): a face may
    # pick its own voice. Cosmetic, at once, no card.
    BoolSetting("voice_follows_face",
               ("voice follows the face", "the voice follows the face",
                "voice follows my face", "the face voice"),
               "voices", set_voice_follows_face),
    # "Make custom voices on the second graphics card" (id="cv-better-switch").
    # OFF at once; ON is its OWN card (better_voice_enable) - kept exactly.
    BoolSetting("better_voice",
               ("the better voice", "the better custom voice",
                "custom voices on the second card",
                "make custom voices on the second graphics card"),
               "voices", set_better_voice),
    # "Say \"One moment\" if I'm kept waiting" (id="voice-one-moment").
    # REACHABLE BY ASKING SINCE 2026-11-01 - the owner's own ask: "id like the
    # ability to tell jarvis in jarvis live to adjust any settings, includimg no
    # longer saying one moment while it comprehends or calculates something".
    # It used to be one of NOT_BY_ASKING's ten, refused in words, because the
    # value was each app's own. The PC keeps the owner's answer now
    # (jarvis_voice_flow.py) and reports it as `flow.moment.enabled`, which both
    # apps already obey - so the sentence reaches the thing they actually hear.
    # Cosmetic, no card either way (`set_one_moment` above says why).
    #
    # `section` IS None ON PURPOSE, and this is the SECOND switch where that is
    # the reason (see the anti-slop entry above for the first). The Settings
    # card this switch is drawn on ("voice") is ALSO the section the feature
    # "Say Hey Atlas" covers, and `jarvis_feature_guide.switches_for()` reads
    # `section` to decide WHICH SWITCHES A FEATURE ROW COVERS - so naming
    # "voice" here would put this switch under "turn on Say Hey Atlas" and
    # teach that phrase to change the wrong setting. The row link below
    # (`SETTINGS_ROWS`'s `setting="one_moment"`) is what "where is this row"
    # reads; `section` is not a place.
    #
    # THE NAMES a person really uses are here, including the three the old
    # page-only refusal listed ("the one moment sound", "say one moment if i am
    # kept waiting", "the one moment message") - those are now the phrases that
    # WORK, and `backend/test_setting_alias_phrasing.py` pins them.
    BoolSetting("one_moment",
               ("the one moment message", "one moment", "saying one moment",
                "the one moment sound", "say one moment if i am kept waiting",
                "the one moment clip", "one moment while you think"),
               None, set_one_moment),
    # "Only check my voice on a locked phone" (the owner's ask of 2026-11-03;
    # the rule is jarvis_live.voice_check_needed()). The phrases below name the
    # EXEMPTION the switch grants, not a check, because both states check a
    # LOCKED phone: ON (the default) is the relaxed rule - only a locked
    # phone's "hi Atlas" and a locked phone's Live start ask for the voice -
    # and OFF gives the OLD, FULL checks back with the phone's lock state
    # ignored. OFF is stricter and applies at once; ON is looser and asks
    # first, which is why the setter above calls the Live route's own function
    # rather than writing the file itself.
    #
    # `section` IS None ON PURPOSE, and this is the THIRD switch where that is
    # the reason (see the one-moment entry above and the anti-slop entry): the
    # "voice" Settings card this switch is drawn on is ALSO the section the
    # feature "Say Hey Atlas" covers, and `jarvis_feature_guide.switches_for()`
    # reads `section` to decide WHICH SWITCHES A FEATURE ROW COVERS - so naming
    # "voice" here would put this switch under "turn on Say Hey Atlas" and
    # teach that phrase to change the wrong setting. `tools/
    # check_feature_controls.py` caught exactly that when this row first
    # carried "voice". The row link (`SETTINGS_ROWS`) is what "where is this
    # row" reads; `section` is not a place.
    # Topic notes from saved chats (2026-12-26, jarvis_chat_notes.py). Section
    # None, like talk-to-type, so the reading row's own words keep pointing at
    # its three choices; the switch is drawn on the Reading new things card.
    BoolSetting("chat_topic_notes",
               ("chat topic notes", "topic notes", "chat notes", "notes from my chats"),
               None, set_chat_topic_notes),
    # Notes about new email (2026-12-26, jarvis_mail_notes.py), drawn the same way.
    BoolSetting("email_notes",
               ("email notes", "notes about my email", "notes from my email", "mail notes"),
               None, set_email_notes),
    BoolSetting("talk_to_type",
               ("talk to type", "talk-to-type", "talk to type on this pc",
                "dictation", "typing by voice", "typing what i say"),
               # None ON PURPOSE: a switch that names section "voice" would be
               # the ONLY switch the feature list finds for every feature that
               # covers settings.voice, and "turn on Say Hey Atlas" then
               # flipped talk-to-type (measured 2026-12-02,
               # t_the_wake_words_own_title_points_at_the_working_phrase).
               None, set_talk_to_type),
    BoolSetting("live_without_voice_training",
               ("atlas live without voice training", "live without voice training",
                "using atlas live without training my voice",
                "using atlas live without voice training"),
               None, set_live_untrained),
    BoolSetting("voice_check_locked",
               ("only checking my voice on a locked phone",
                "checking my voice only on a locked phone",
                "only asking for my voice on a locked phone",
                "confirming my voice only on my locked phone",
                "the unlocked phone voice check exemption",
                "skipping my voice check on my unlocked phone"),
               None, set_voice_check_locked),
    # --- the universal-control pass (2026-10-22): switches that had a real
    # route/control but no spoken name. See the setters above; every section
    # is the Settings card that already draws the control.
    # `chat_history`'s card is Security, where `ch-switch` / `ch-keep` are
    # drawn by chat-history-settings.js (2026-10-28: it said None while the
    # control had been there since 2026-10-22, so SETTINGS_GAPS["history"]
    # claimed no Settings control existed - the settings audit's G5).
    BoolSetting("chat_history",
               ("chat history", "keeping chat history", "saving my chats",
                "my conversation history", "keeping conversations"),
               "security", set_chat_history),
    BoolSetting("write_like_me",
               ("write like me", "the write like me switch", "my writing voice",
                "the writing style profile", "voiceprint", "my voiceprint"),
               None, set_write_like_me),
    BoolSetting("big_model",
               ("the big model", "the big slow model", "the big model on this pc"),
               "big-model", set_big_model),
    BoolSetting("big_model_wiki",
               ("the big model for the wiki builder", "the wiki builder on the big model",
                "the big model wiki builder"),
               "big-model", set_big_model_wiki),
    BoolSetting("big_model_deep_questions",
               ("the big model for deep questions", "deep questions on the big model",
                "the big model's deep questions"),
               "big-model", set_big_model_deep_questions),
    BoolSetting("second_card_combined",
               ("one bigger model on both cards", "the bigger model on both cards",
                "combining the two cards", "the combined model setting"),
               "second-card", set_second_card_combined),
    BoolSetting("second_card_suggest_struggle",
               ("bigger model suggestions when i am struggling",
                "suggesting a bigger model when i struggle",
                "the struggle suggestion for a bigger model"),
               "second-card", set_second_card_suggest_struggle),
    BoolSetting("second_card_suggest_correction",
               ("bigger model suggestions after a correction",
                "suggesting a bigger model after i correct you",
                "the correction suggestion for a bigger model"),
               "second-card", set_second_card_suggest_correction),
    BoolSetting("wifi_auto_reconnect",
               ("auto wifi reconnect", "automatic wifi reconnect",
                "auto wi-fi reconnect", "automatic wi-fi reconnect",
                "wi-fi reconnect", "the wi-fi reconnect", "wifi reconnect",
                "reconnect wi-fi automatically",
                "automatic wi-fi reconnection"),
               "wifi-reconnect", set_wifi_auto_reconnect),
    # The price and flight radar's one switch (2026-11-27, the owner's ruling).
    # OFF at once, never carded; ON is ONE approval card (`price_radar_enable`)
    # that writes the settings file's own `[price_radar] enabled` line only
    # after the owner says yes - the module's own `request_enabled` decides
    # that, never this table. `section` IS None ON PURPOSE: this build draws no
    # price-radar card on either Settings page, so naming a section would point
    # "open ..." at a control that does not exist (the fourth switch where None
    # is the reason - see anti-slop, one_moment and voice_check_locked above).
    # The feature list's row stays Command-Only (now you can turn it on by
    # asking), and its `gate` names the card so the catalogue's own card claim
    # stays true (tools/check_feature_list.py rule 9).
    BoolSetting("price_radar",
               ("price radar", "flight radar", "price and flight radar",
                "flight price radar"),
               None, set_price_radar),
    # "Also back up my story folders" (2026-12-27): the Backups card on the PC draws it.
    BoolSetting("story_backup",
               ("story backup", "story folder backup", "story folders backup",
                "back up my story folders", "backup of my stories"),
               None, set_story_backup),
    # The job helper's one switch (2026-12-27): no page draws it yet, so
    # `section` is None, like the radar's and the product check's.
    BoolSetting("job_helper",
               ("job helper", "the job helper", "job search helper", "job hunt helper",
                "resume helper"),
               None, set_job_helper),
    # The product check's one switch (2026-12-03, the owner's choice). OFF at
    # once; ON is ONE `product_check_enable` card, decided by the module's own
    # `request_enabled`. `section` is None for the same reason as the radar:
    # this build draws no product-check card on either Settings page yet.
    BoolSetting("product_check",
               ("product check", "review check", "the product check",
                "review checker"),
               None, set_product_check),
    BoolSetting("vault_organizer",
               ("the vault organizer switch", "the vault organizer", "vault organizer",
                "the obsidian vault organizer", "the vault tidy-up planner"),
               None, set_vault_organizer),
    # The timeline's three sources, each its own switch (`jarvis_timeline`:
    # all off until turned on; ON is one card, OFF at once). `section` is None:
    # neither Settings page draws a timeline card yet.
    BoolSetting("timeline_chats",
               ("the timeline chats", "chats in my timeline", "my chats in the timeline"),
               None, set_timeline_chats),
    BoolSetting("timeline_habits",
               ("the timeline habits", "habits in my timeline", "my habits in the timeline"),
               None, set_timeline_habits),
    BoolSetting("timeline_mood",
               ("the timeline mood", "mood in my timeline", "my mood in the timeline"),
               None, set_timeline_mood),
    # Show me where to click (2026-12-13): ON by default, at once both ways.
    BoolSetting("show_where_enabled",
               ("show me where to click", "show where to click", "outlining buttons",
                "pointing at buttons"),
               "show-where", set_show_where_enabled),
    BoolSetting("point_on_screen_enabled",
               ("pointing and notes on screen", "pointing on screen", "notes on screen",
                "pointing and notes", "marking the screen"),
               "show-where", set_point_on_screen_enabled),
    BoolSetting("show_targets_enabled",
               ("show targets before clicking", "showing targets before clicking",
                "target marks", "marking click targets"),
               "show-where", set_show_targets_enabled),
    # The pull request worker (2026-12-15, the owner's ask): OFF at once; ON is
    # ONE `pr_worker_enable` card. `section` is None: no Settings card yet.
    BoolSetting("pr_worker",
               ("pull request worker", "the pull request worker", "pr worker",
                "the pr worker", "auto merge worker", "pull request autopilot"),
               None, set_pr_worker),
    # The checks between briefings (2026-12-13): cardless both ways. Both apps
    # draw it as a row of the generated Limits table (jarvis_limits.LIMITS,
    # key `gap_watch`). `section` is None on purpose: naming "limits" here would
    # make "turn off limits and frequency" mean "turn off this one switch".
    BoolSetting("gap_watch",
               ("the checks between briefings", "checks between briefings",
                "the late to-do check", "late to-do checks",
                "check for things running late", "the gap watch"),
               None, set_gap_watch),
    # Fewer stray chats (jarvis_chat_tidy.py, 2026-12-15): "continue there?"
    # (on by default) and the weekly tidy line (off by default). Both at once,
    # no card. `section` is None: neither Settings page draws a card for them.
    BoolSetting("chat_continue_suggestions",
               ("continue there suggestions", "suggestions to continue an old chat",
                "old chat suggestions", "the continue there line"),
               None, set_chat_continue),
    BoolSetting("chat_tidy_weekly",
               ("the weekly chat tidy", "weekly chat tidy", "chat tidy suggestions",
                "the small chats suggestion"),
               None, set_chat_tidy_weekly),
    # When Atlas speaks up by itself (jarvis_offers.py, 2026-12-24): asking
    # whether they like a new feature, and pointing out a tool that fits. On,
    # at once both ways, no card. `section` is None: both apps draw them on
    # their own "When Atlas speaks up" card from GET /api/offers.
    BoolSetting("feature_questions",
               # Never bare "feature questions": "feature" is filler below, so
               # that name would take "turn on deep questions" for itself.
               ("questions about new features", "the questions about new features",
                "questions about features", "asking if i like new features"),
               None, set_feature_questions),
    BoolSetting("tool_ideas",
               ("tool ideas", "the tool ideas", "tool suggestions", "suggesting tools that fit"),
               None, set_tool_ideas),

    # Call recording's three switches (2026-12-12, the owner's ask). Each is
    # OFF at once and ON through ONE `change_own_config` card, decided by
    # `jarvis_call_notes.request_choice`. `section` is None: neither Settings
    # page draws a call-recording card yet, so asking is the only control.
    # No name here means the opposite of its switch: "the consent reminder"
    # is deliberately NOT a name of call_recording_consent, because turning
    # the reminder OFF would turn this switch ON.
    BoolSetting("call_recording",
               ("call recording", "recording calls", "the call recorder",
                "phone call recording"),
               None, set_call_recording),
    BoolSetting("call_recording_keep_audio",
               ("keeping call audio", "keep the call audio", "the call audio",
                "keeping the sound of calls", "keeping recorded call audio"),
               None, set_call_recording_keep_audio),
    BoolSetting("call_recording_consent",
               ("i get consent myself", "i get everyone's consent myself",
                "call recording consent", "getting consent myself"),
               None, set_call_recording_consent),

    # The coaching pause (2026-12-12, jarvis_coaching.py): ON quiets every
    # habit and goal nudge until it is turned off; OFF resumes at once. No card
    # either way.
    BoolSetting("coaching_paused",
               ("the coaching pause", "coaching pause", "pause on coaching",
                "the pause on coaching"),
               "coaching", set_coaching_paused, "paused", "not paused"),

    # Check-ins you write yourself (2026-12-12). OFF at once; ON is ONE
    # `change_own_config` card, decided by the module's own `request_enabled`.
    # Its card is drawn inside the desktop's Notifications card (beside the
    # quiet hours it obeys), so `section` names that card.
    BoolSetting("checkin_list",
               ("my check-in list", "the check-in list", "check-in list",
                "my checkin list", "the checkin list", "checkin list",
                "my check in list", "the check in list", "check in list",
                "check-ins i write myself", "my own check-ins"),
               "notifications", set_checkin_list),

    # Search everywhere's four places (2026-12-13): each its own switch, ON by
    # default, at once in both directions. One card on each Settings page.
    BoolSetting("search_everywhere_chats",
               ("old chats in search everywhere", "chats in search everywhere",
                "search everywhere old chats", "searching old chats everywhere"),
               "search-everywhere", set_search_everywhere_chats),
    BoolSetting("search_everywhere_facts",
               ("saved facts in search everywhere", "facts in search everywhere",
                "memories in search everywhere", "search everywhere saved facts"),
               "search-everywhere", set_search_everywhere_facts),
    BoolSetting("search_everywhere_files",
               ("files in search everywhere", "my files in search everywhere",
                "search everywhere files"),
               "search-everywhere", set_search_everywhere_files),
    BoolSetting("search_everywhere_notes",
               ("notes in search everywhere", "my notes in search everywhere",
                "search everywhere notes"),
               "search-everywhere", set_search_everywhere_notes),
    # Old chats found by meaning (2026-12-27): ON by default, at once both ways.
    BoolSetting("search_chats_by_meaning",
               ("meaning search for old chats", "chat meaning search",
                "search old chats by meaning", "finding old chats by meaning"),
               "search-everywhere", set_search_chats_by_meaning),
    # Hands off, you take over (2026-12-19): OFF by default, at once both ways.
    BoolSetting("hands_off_enabled",
               ("hands off", "hands off you take over", "you take over",
                "take over with the mouse", "pause when i touch the mouse"),
               "hands-off", set_hands_off_enabled),

    # Routines you say once (2026-12-13): ON by default, at once both ways.
    BoolSetting("routines_enabled",
               ("routines", "running routines by name", "routines by name",
                "run routines by name", "my routines"),
               "routines", set_routines_enabled),

    # How full is this chat (2026-12-13): ON by default, at once both ways. The
    # switch sits in both apps' "A new conversation starts after" card, under
    # its own section id "chat-fullness".
    BoolSetting("chat_fullness_line",
               ("show how full the chat is", "the chat fullness line", "how full the chat is",
                "the chat meter", "the how full is this chat line"),
               "chat-fullness", set_chat_fullness_line),
)

_BOOL_BY_NAME = {_bare(name): b for b in BOOL_SETTINGS for name in b.names}


def find_bool_setting(words: str):
    return _BOOL_BY_NAME.get(_bare(words))


# --------------------------------------------------------------------------
#   The same table, read by the AI MODEL's own wording (2026-10-13).
# --------------------------------------------------------------------------

#: Filler a MODEL puts around a setting's real name. ONLY
#: `find_bool_setting_words` below strips these. The spoken grammar must keep
#: using `find_bool_setting` above, which is an exact alias match on purpose:
#: a half-heard or half-typed sentence must fall through rather than change a
#: switch the owner did not name.
_SETTING_NOISE = frozenset({
    "a", "an", "the", "my", "our", "your", "please", "jarvis", "atlas", "setting",
    "settings", "option", "feature", "control", "switch", "toggle", "thing",
    "for", "to", "of", "in", "is", "it", "and", "or", "current", "currently",
})


@functools.lru_cache(maxsize=8192)
def _setting_words(words: str) -> str:
    """`words` lower-cased, punctuation dropped, filler removed - the one form
    the alias table and the model's own wording are both compared in."""
    text = re.sub(r"[^a-z0-9 ]+", " ", str(words or "").lower())
    return " ".join(w for w in text.split() if w and w not in _SETTING_NOISE)


def _one_setting(keys) -> Optional["BoolSetting"]:
    """The single BoolSetting `keys` names, or None when that is not exactly
    one. An ambiguous name is REFUSED, never guessed at: changing a switch the
    owner did not name is worse than changing nothing."""
    if len(keys) != 1:
        return None
    key = next(iter(keys))
    return next((b for b in BOOL_SETTINGS if b.key == key), None)


def _lost_control(name: str) -> bool:
    """True when dropping the filler word "control" leaves one bare word of a
    longer name ("app control" -> "app"), which must not match on its own."""
    return "control" in name.lower().split() and len(_setting_words(name).split()) == 1


def find_bool_setting_words(words: str) -> Optional["BoolSetting"]:
    """The ONE plain on/off setting `words` names, or None.

    FOR THE AI MODEL'S OWN WORDING, and never for the spoken grammar - see
    `_SETTING_NOISE` above. `find_bool_setting` is an exact alias match on
    purpose: it runs on a sentence a person spoke or typed, and a near miss
    there must fall through rather than change a switch nobody named. A model
    has no such excuse - it is told which settings exist and restates one in
    its own words ("stop showing me notifications on my watch") - so this
    ignores case, punctuation and that filler, and then accepts an answer ONLY
    while it stays unambiguous:

      1. the stripped words ARE a stripped alias, exactly; else
      2. the request CONTAINS every word of one alias - one direction only, and
         see the comment on the rule itself for the false positives that the
         other direction produced and why they were unacceptable.

    `None` means "no single setting is named", which the caller answers in
    words (see `cannot_change_setting_words`). Deliberately NOT a fuzzy score:
    a near miss must refuse, because the one thing this must never do is change
    a switch the owner did not ask for (2026-10-13)."""
    text = _setting_words(words)
    if not text:
        return None
    exact: dict = {}
    for b in BOOL_SETTINGS:
        for name in b.names:
            if _lost_control(name) and "control" not in str(words).lower():
                continue
            exact.setdefault(_setting_words(name), set()).add(b.key)
    if text in exact:
        return _one_setting(exact[text])
    if len(text.split()) < 2:
        # One bare word ("notifications", "sounds") names no ONE switch among
        # these, and guessing which is exactly the failure to avoid.
        return None
    theirs = set(text.split())
    # ONE rule, in ONE direction, and the direction is the whole safety of it
    # (2026-10-13). The request must CONTAIN a whole alias's words, so "stop
    # showing me notifications on my watch" reaches "watch notifications": the
    # request is MORE specific than the name, which is what a person restating a
    # setting does.
    #
    # THE OTHER DIRECTION WAS TRIED AND REMOVED, and this is why. "Every word of
    # the request fits inside one alias" also matched bare category nouns against
    # longer names, and every one of these reads as a switch that has nothing to
    # do with the words:
    #     "graphics card" / "second card"  -> better_voice
    #     "pc sounds"                      -> pc_alarm_sounds
    #     "screen mode"                    -> screen_picture
    #     "the big model"                  -> big_coder
    # The exact spoken matcher above returns None for all four. Worse, those
    # switches apply with NO card, so a phrase naming no setting at all would
    # have flipped a switch the owner never named - the one outcome this whole
    # function exists to prevent. A phrase that names no single setting must be
    # refused, never guessed at; backend/test_settings_tool.py keeps all four as
    # regression cases.
    found: set = set()
    for b in BOOL_SETTINGS:
        for name in b.names:
            mine = set(_setting_words(name).split())
            if _lost_control(name):
                continue
            if mine and mine <= theirs:
                found.add(b.key)
                break
    return _one_setting(found)


def cannot_change_setting_words(words: str = "") -> str:
    """What Atlas says when a setting it cannot change is named - never a
    claim that it was changed.

    Two shapes, because there are two kinds of "cannot": a switch that IS on
    the Settings page but has no route at all (`NOT_BY_ASKING`, which names the
    screen and the row), and everything else, which gets the list of what can
    be changed. The model is meant to pass this answer on as it stands."""
    asked = " ".join(str(words or "").split())[:80]
    lead = (f'I cannot change "{asked}" by asking.' if asked
            else "I cannot change that by asking.")
    # THE TOLERANT FORM (2026-10-26), not the exact one. The model restates a
    # name in its own words ("the windows hello for memory lists and chat
    # history setting"), and the exact lookup missed it - so the refusal listed
    # every changeable setting instead of naming the one page the owner meant.
    dom_id = find_not_by_asking_words(words or "")
    if dom_id is not None:
        if app_setting_for_row(dom_id) is not None:
            # The PC app changes this one itself when asked (2026-12-12), so
            # "I cannot change it by asking" would be false - only this tool
            # cannot.
            return (f'The settings tool cannot change "{asked}" itself. '
                    f"{not_by_asking_sentence(dom_id)}")
        return f"{lead} {not_by_asking_sentence(dom_id)}"
    app = find_app_setting(asked)
    if app is not None:
        where = (_APP_WORDS[app.apps[0]] if len(app.apps) == 1
                 else "each app (the PC app and the phone app)")
        return (f'"{asked}" is kept by {where} itself, so the settings tool '
                f'cannot change it - but asking does: say "{app.say_on()}" or '
                f'"{app.say_off()}" in {where}, typed or in Live, and it changes there.'
                if not app.choices else
                f'"{asked}" is kept by {where} itself, so the settings tool cannot '
                f'change it - but asking does: say "set {app.names[0]} to ..." in '
                f"{where}, typed or in Live, and it changes there.")
    choice = find_choice_setting(asked)
    if choice is not None:
        # A NAMED CHOICE is changeable by asking - just not by an on/off tool.
        # The old lead ("I cannot change it by asking") would be false here,
        # and the answer after it lists the setting among what CAN be changed
        # (2026-10-26: the face made that contradiction reachable).
        name = choice.names[0] if choice.names else choice.key
        return (f'"{asked}" is a choice rather than an on/off switch, so it is '
                f"set by naming a value: say \"set {name} to ...\" with one of "
                f"its values - ask \"what are the choices for {name}\" and I "
                f"will read them out.")
    return f"{lead} {changeable_words()}"


# --------------------------------------------------------------------------
#   Settings a chat turn CANNOT change yet, and the sentence that says so
#   (2026-10-13). THE DEFECT THIS FIXES: a settings request that matched no
#   phrase used to go to the AI model, which has no settings tool and is never
#   told it cannot - so "the failure looks like success". Every name below is
#   answered in words instead, and nothing is changed.
#
#   THE NINE NAMES ARE THE ONES WITH NO ROUTE AT ALL. Each is a real switch on
#   the desktop's Settings page whose value is kept by the DESKTOP APP (a
#   Tauri command, or `localStorage`), so this backend has no function to call
#   and a phrase alone could not work. Checked one by one: no `/api/theme`,
#   `/api/security`, `/api/autostart`, `/api/supervis*`, `hud_open_bar` or
#   `click_through` route exists in this backend.
#
#   NINE, NOT TEN, SINCE 2026-11-01: "Say \"One moment\" if I'm kept waiting"
#   (`voice-one-moment`) LEFT this table and became a real BoolSetting
#   (`one_moment`). The owner asked to be able to tell Atlas to stop saying it
#   ("...includimg no longer saying one moment while it comprehends or
#   calculates something"), so the PC keeps that answer itself now and both
#   apps already obey it through `flow.moment.enabled`. `voice-heard-sound`
#   STAYS, and the difference is real rather than an oversight: that sound is
#   made and played by each app alone (desktop `voice-flow.js`'s HEARD_SOUND,
#   phone `HeardSound`), the PC never makes it, serves it or hears it, so there
#   is still nothing here for a backend sentence to change.
#
#   "SHOW THE SUN AND MOON" STAYS OUT, deliberately, and this is the trap:
#   "Show the sun and moon behind the face" (`sky-show`) ALSO has no
#   BoolSetting, but it IS reachable by asking through the animal and sky
#   grammar (`jarvis_quick._animal`) - listing it here would take a working
#   phrase away, and its refusal would be false. It explains itself through
#   `find_explain_setting`'s own `sky` kind instead (2026-11-03). `spd-accept`
#   is not a preference at all.
#
#   "AUTO ADJUST" (`face-auto`) STAYS OUT TOO, for exactly the reason above, and
#   this one was caught while it was being built: it has no BoolSetting, but
#   "turn on auto adjust" and "set the sharpness back to auto" are REAL
#   sentences that change the per-device automatic quality
#   (`jarvis_quick._animal`'s per-device grammar,
#   `jarvis_animal.DEVICE_SAID["auto"]`). Listing it here would make its
#   refusal false - "I cannot change it by asking yet" is not true about that
#   sentence. It explains itself through `find_explain_setting`'s own `device`
#   kind instead (2026-11-03), which gives it a place, an honest "cannot read
#   the value back" line and the phrase that really works.
# --------------------------------------------------------------------------

#: `SETTINGS_ROWS` id -> the words the owner might use for it. Keyed by id so
#: the label and the Settings place come from the one table above.
NOT_BY_ASKING: dict = {
    "sec-app-lock": ("app lock", "the app lock"),
    "sec-private": ("windows hello for memory lists",
                    "windows hello for memory lists and chat history",
                    "hello for memory lists"),
    "floating-enabled": ("floating face", "the floating face"),
    "floating-click-through": ("click through", "click through to what is behind",
                               "click-through"),
    "progress-box-show": ("progress box", "the progress box", "floating progress box",
                          "the floating progress box"),
    "progress-box-always": ("keep the progress box on screen",
                            "keep the progress box up", "progress box always on"),
    "model-windows-show": ("the model server windows", "model server windows",
                           "the model servers' windows", "the powershell windows"),
    "follow-system": ("match windows light or dark mode", "follow windows light or dark mode",
                      "windows light or dark mode", "follow the windows theme"),
    "voice-heard-sound": ("the i heard you sound", "i heard you sound",
                          "the short sound when i finish speaking",
                          "the listening sound"),
    "hud-open-bar-show": ("the open the atlas bar button", "the atlas bar button"),
    "supervise": ("let jarvis desktop start and stop jarvis", "desktop supervision",
                  "supervision"),
    "autostart": ("autostart", "auto start", "start atlas when windows starts",
                  "start with windows", "run at startup", "start at login"),
    # NOT "face-auto": it is reachable by the per-device sentence, so its
    # refusal would be false. It has its own `device` kind - see the block above.
}


def _page_only_hits(words: str) -> dict:
    """`dom_id -> the name that matched` for every page-only row `words` names.

    ONE normaliser for both page-only lookups and the switch matcher that runs
    after them: `_setting_words` lower-cases, turns every non-alphanumeric
    character into a space, and strips the filler a model puts around a name.
    That is what makes "memory-lists" and "memory lists" the same words, so a
    hyphen or slash can never let the page-only refusal be beaten by the switch
    matcher reading a word inside it (2026-10-26).

    Two rules, the same two the switch matcher keeps:
      1. the stripped words ARE a stripped name, exactly; else
      2. the request CONTAINS every word of one name - one direction only, the
         request being more specific than the name.

    Returned as a dict rather than one id because the CALLER decides what an
    ambiguous sentence means. The model-text helper below refuses more than
    one; the spoken guard must refuse ANY page-only name before a switch can
    be touched, and a sentence naming two of them is still a sentence naming a
    page-only switch, not a licence to change a different one."""
    text = _setting_words(words)
    if not text:
        return {}
    exact: dict = {}
    for dom_id, names in NOT_BY_ASKING.items():
        for name in names:
            if text == _setting_words(name):
                exact[dom_id] = name
    if exact:
        return exact
    if len(text.split()) < 2:
        return {}
    theirs = set(text.split())
    found: dict = {}
    for dom_id, names in NOT_BY_ASKING.items():
        # THE LONGEST contained name wins, not the first. A row can carry a
        # short alias and a longer one that contains it ("windows hello for
        # memory lists" and "... and chat history"); keeping the short one
        # would leave "chat history" in the remainder, and `page_only_asked`
        # would report the plain sentence as MIXED because the switch matcher
        # finds those leftover words. Removing the longest name leaves only
        # what the owner really said beside it.
        best, best_len = "", 0
        for name in names:
            mine = set(_setting_words(name).split())
            if mine and mine <= theirs and len(mine) > best_len:
                best, best_len = name, len(mine)
        if best:
            found[dom_id] = best
    return found


def _one_dom(ids) -> Optional[str]:
    """The single `SETTINGS_ROWS` id `ids` names, or None when that is not
    exactly one. An ambiguous sentence is REFUSED, never guessed at - the same
    rule `_one_setting` keeps for the switches."""
    if len(ids) != 1:
        return None
    return next(iter(ids))


def find_not_by_asking_words(words: str) -> Optional[str]:
    """The `SETTINGS_ROWS` id `words` names in the MODEL's own wording, or None.

    THE SAME FILLER RULES `find_bool_setting_words` USES (2026-10-26), and for
    the same reason. The exact spoken lookup this replaced, so one natural
    filler word defeated it - "turn off the windows hello for memory lists and
    chat history setting" missed the page-only row, fell to the tolerant
    SWITCH matcher, and that matcher read `chat_history` inside the same words
    and turned chat-history retention off AT ONCE, with no card. The owner had
    named a switch this backend has no route for, and a privacy setting changed
    instead. So the page-only lookup gets the model's own rules too:

      1. the stripped words ARE a stripped name, exactly; else
      2. the request CONTAINS every word of one name - one direction only, the
         request being more specific than the name, exactly as the switch
         matcher's own safety comment explains.

    Ambiguity between two page-only rows is refused (`_one_dom`), never guessed
    at. This is the form the MODEL's own text uses; the spoken grammar calls
    `page_only_asked` below, which refuses the same way but also says when the
    sentence named something else beside the page-only row."""
    return _one_dom(_page_only_hits(words))


def page_only_asked(words: str) -> tuple:
    """`(dom_id, mixed)` for the SPOKEN grammar's page-only guard.

    `dom_id` is the page-only row the sentence names - ANY one, not only an
    unambiguous single one. That is deliberately stronger than the model-text
    lookup above (2026-10-26, found while adding the setting-alias fallback):
    a sentence naming TWO page-only rows ("turn off the app lock and windows
    hello for memory lists and chat history") used to return no page-only row
    at all, fall to the tolerant switch matcher, and turn `chat_history` off
    at once - the same privacy failure the single-row fix closed, one row
    further along. A page-only name is a refusal, never a licence to change a
    different switch.

    `mixed` is True when the sentence also names another setting the owner
    could change - a second page-only row, a switch, or a named choice. The
    refusal's own wording then offers the one next step a person needs: ask
    for that other setting separately. It is False for a plain page-only
    sentence (including the hyphenated and filler forms), so the pinned
    refusal sentence is unchanged for them."""
    hits = _page_only_hits(words)
    if not hits:
        return None, False
    ids = list(hits)
    dom_id = ids[0]
    if len(ids) > 1:
        return dom_id, True
    rest = list(_setting_words(words).split())
    for word in _setting_words(hits[dom_id]).split():
        if word in rest:
            rest.remove(word)
    leftover = " ".join(rest)
    if not leftover:
        return dom_id, False
    mixed = (find_bool_setting_words(leftover) is not None
             or find_choice_setting_words(leftover) is not None
             or bool(_page_only_hits(leftover)))
    return dom_id, mixed


def not_by_asking_sentence(dom_id: str) -> str:
    """What Atlas says instead of pretending. One sentence, plain words, and
    the exact place to change it by hand - never a claim that it was done.

    A row the PC APP can now change itself when asked (`APP_SETTINGS` below,
    2026-12-12) says so instead of "I cannot change it": the PC still has no
    route to it, but a sentence typed or spoken in the PC app reaches it."""
    row = setting_row(dom_id)
    label = row.label if row is not None and row.label else "that setting"
    where = "Settings"
    if row is not None:
        sec = section_by_id(row.section)
        if sec is not None and sec.names:
            where = f"Settings, {sec.names[0]}"
    app = app_setting_for_row(dom_id)
    if app is not None:
        return (f"That one is kept by the PC app itself, in {where} (\"{label}\"). "
                f"Ask in the PC app, typed or in Live - say \"{app.say_on()}\" "
                f"or \"{app.say_off()}\" - and it changes there.")
    return (f"That one lives in {where} on your PC and I cannot change it by "
            f"asking yet - open it and it is \"{label}\".")


# --------------------------------------------------------------------------
#   Each APP's own settings, changed by asking (2026-12-12, the owner's "make
#   sure that every setting and tool can be adjusted through chat or atlas
#   live on both the phone and desktop").
#
#   THE GAP THIS CLOSES. Some settings are kept by the app itself - the PC
#   app's floating face, its progress box, its theme; the phone's App lock,
#   its floating bubble, its picture-in-picture - so this backend has no
#   function to call and a sentence could only say where the switch is.
#
#   HOW IT WORKS. The same road `screenshots`, `menu_visibility` and
#   `face_tuning` already use: the answer names the wish in X-Jarvis-Route's
#   `app_setting` ({"key", "value"}) and the APP THAT ASKED applies it to its
#   own setting, through the same code its Settings screen uses. The PC
#   changes nothing and cannot read the app's value, so the words say what is
#   being done and how to undo it, never "done" about something it cannot see.
#   Typed chat and Live go through the same grammar, so both work.
#
#   SAFETY. A closed list: an app ignores any key or value it does not know.
#   A change that LOOSENS security (`loosens`) is applied by the phone only
#   after its own fingerprint or PIN check, the same check its Security screen
#   asks - never silently. The PC app's own App lock and Windows Hello rows,
#   "start with Windows" and supervision stay page-only (`NOT_BY_ASKING`).
# --------------------------------------------------------------------------

#: The two app surfaces, as `jarvis_quick._client_surface` names them.
APP_PC = "hud"
APP_PHONE = "phone"
_APP_WORDS = {APP_PC: "the PC app", APP_PHONE: "the phone app"}
_APP_PLACE = {APP_PC: "this computer", APP_PHONE: "this phone"}


@dataclass(frozen=True)
class AppSetting:
    """One setting an app keeps itself, changeable by asking."""

    #: The key both apps read from `app_setting` - stable, never renamed.
    key: str
    #: What the apps' Settings call it.
    label: str
    #: Which apps keep this setting: APP_PC, APP_PHONE or both.
    apps: tuple
    #: What a person may call it (whole names, like a switch's).
    names: tuple
    #: Spoken value -> the value sent, for a setting with named choices; empty
    #: for an on/off switch (its value is True/False).
    choices: tuple = ()
    #: For a choice setting, the values "turn on" and "turn off" mean ("" =
    #: that sentence does not apply).
    on_value: str = ""
    off_value: str = ""
    #: The value that LOOSENS security: True/False for a switch, a value for a
    #: choice, or None. The phone asks for its fingerprint or PIN first.
    loosens: object = None
    #: surface -> the `NOT_BY_ASKING` row to answer with on an app that does
    #: not keep this setting itself (its own page-only refusal).
    page_rows: tuple = ()
    #: The `SETTINGS_ROWS` id of the PC app's own row for it, when there is one.
    pc_row: str = ""
    #: How a sentence names it ("the floating face"); "" = the label.
    noun: str = ""

    def said(self) -> str:
        return self.noun or self.label

    def options(self) -> dict:
        return {_choice_key(k): v for k, v in self.choices}

    def value_words(self, value) -> str:
        """A value in words: "on"/"off", or the choice's first spoken name."""
        if not self.choices:
            return "on" if value else "off"
        for spoken, v in self.choices:
            if v == value:
                return spoken
        return str(value)

    def say_on(self) -> str:
        return f"turn on {self.names[0]}"

    def say_off(self) -> str:
        return f"turn off {self.names[0]}"

    def page_row(self, surface: str) -> str:
        return dict(self.page_rows).get(surface, "")


_THEME_CHOICES = (
    ("reactor", "reactor"), ("the reactor", "reactor"), ("default", "reactor"),
    ("dark", "reactor"), ("daylight", "daylight"), ("light", "daylight"),
    ("paper", "daylight"), ("high contrast", "contrast"), ("contrast", "contrast"),
)

#: The floating face's (PC) and small floating icon's (phone) sizes, by
#: name. Each app maps the four ids to its own steps (windows.rs
#: FLOATING_SIZES; FloatingIconSize.kt); "bigger"/"smaller" are one step from
#: where it is now, which only the app knows.
FLOATING_SIZE_CHOICES = (
    ("small", "small"), ("tiny", "small"), ("the smallest", "small"),
    ("smallest", "small"),
    ("medium", "medium"), ("normal", "medium"), ("the normal size", "medium"),
    ("large", "large"), ("big", "large"),
    ("extra large", "huge"), ("huge", "huge"), ("the biggest", "huge"),
    ("biggest", "huge"),
    ("bigger", "bigger"), ("larger", "bigger"),
    ("smaller", "smaller"),
)

#: The apps' own Text size (2026-12-22, "make the text bigger"). A percent of
#: normal, or one step from where it is now; each app moves to the nearest of
#: its OWN steps (settings.js TEXT_SIZES; AppearanceScreen.kt TEXT_SCALES).
TEXT_SIZE_CHOICES = (
    ("small", "90"), ("smallest", "90"), ("tiny", "90"),
    ("normal", "100"), ("default", "100"), ("medium", "100"), ("regular", "100"),
    ("large", "120"), ("big", "120"), ("130", "130"),
    ("extra large", "150"), ("huge", "150"), ("biggest", "150"), ("largest", "150"),
    ("bigger", "bigger"), ("larger", "bigger"), ("smaller", "smaller"),
)

#: The apps' own Font (2026-12-22, the owner chose "a few fonts"). "atlas" is
#: the look as shipped, "system" the device's plain font, "easy" Atkinson
#: Hyperlegible, a font made for easy reading (bundled in both apps).
TEXT_FONT_CHOICES = (
    ("atlas", "atlas"), ("normal", "atlas"), ("default", "atlas"), ("standard", "atlas"),
    ("system", "system"), ("plain", "system"),
    ("easy to read", "easy"), ("easy-to-read", "easy"), ("easier to read", "easy"),
    ("easy", "easy"), ("readable", "easy"), ("hyperlegible", "easy"),
    ("atkinson hyperlegible", "easy"),
)

#: The phone's own media volume (2026-12-22, "turn the volume down"). The PC's
#: volume is the PC's own (jarvis_media.volume), so it is not a row here.
PHONE_VOLUME_CHOICES = (
    ("up", "up"), ("louder", "up"), ("down", "down"), ("quieter", "down"),
    ("mute", "mute"), ("unmute", "unmute"),
) + tuple((str(n), str(n)) for n in range(0, 101, 10))

_GLASS_THEME_CHOICES = (
    ("off", "off"), ("on", "on"),
    ("more transparent", "more"), ("more see through", "more"), ("clearer", "more"),
    ("less transparent", "less"), ("less see through", "less"), ("more solid", "less"),
)

APP_SETTINGS: tuple = (
    AppSetting("text_size", "Text size", (APP_PC, APP_PHONE),
               ("the text size", "text size", "the font size", "font size",
                "the size of the text"),
               choices=TEXT_SIZE_CHOICES, noun="the text size"),
    AppSetting("text_font", "Font", (APP_PC, APP_PHONE),
               ("the font", "font", "the text font", "text font", "the typeface"),
               choices=TEXT_FONT_CHOICES, noun="the font"),
    AppSetting("phone_volume", "The phone's media volume", (APP_PHONE,),
               ("the phone volume", "phone volume", "my phone volume"),
               choices=PHONE_VOLUME_CHOICES, noun="the phone's volume"),
    AppSetting("floating_face", "Show the floating face", (APP_PC,),
               ("the floating face", "floating face", "the floating atlas face"),
               pc_row="floating-enabled",
               noun="the floating face"),
    AppSetting("floating_click_through", "Click through to what is behind", (APP_PC,),
               ("click through", "click through to what is behind", "click-through",
                "click through on the floating face"),
               pc_row="floating-click-through",
               noun="click-through on the floating face"),
    AppSetting("progress_box", "Show the floating progress box", (APP_PC,),
               ("the progress box", "progress box", "the floating progress box",
                "floating progress box"),
               pc_row="progress-box-show",
               noun="the floating progress box"),
    AppSetting("follow_system", "Follow the system light or dark mode", (APP_PC, APP_PHONE),
               ("match windows light or dark mode", "follow windows light or dark mode",
                "windows light or dark mode", "follow the windows theme",
                "follow the system theme", "follow the system",
                "follow system light or dark mode", "match the system theme",
                "match system light or dark mode", "automatic dark mode",
                "auto dark mode"),
               pc_row="follow-system",
               noun="following the system light or dark mode"),
    AppSetting("heard_sound", "Play a short sound when I finish speaking", (APP_PC, APP_PHONE),
               ("the i heard you sound", "i heard you sound",
                "the short sound when i finish speaking", "the listening sound",
                "the heard you sound", "heard sound", "the heard sound"),
               pc_row="voice-heard-sound",
               noun='the "I heard you" sound'),
    # "Tidy what I say" (2026-12-27): dictation arrives tidied by the PC's model.
    AppSetting("tidy_speech", "Tidy what I say", (APP_PC, APP_PHONE),
               ("tidy what i say", "tidying what i say", "tidy my dictation",
                "tidying my dictation", "tidy dictation"),
               pc_row="vt-tidy",
               noun="tidying what you say"),
    # The phone only: the desktop already reads on when a new message is sent.
    AppSetting("keep_reading", "When I send a new message, keep reading aloud", (APP_PHONE,),
               ("keep reading aloud when i send a new message", "keep reading aloud",
                "keep reading out loud", "reading on when i send a message"),
               noun="reading on when you send a new message"),
    AppSetting("open_bar_button", "The Open the Atlas bar button", (APP_PC,),
               ("the open the atlas bar button", "the atlas bar button",
                "the open the atlas bar button", "the atlas bar button"),
               pc_row="hud-open-bar-show",
               noun="the Open the Atlas bar button"),
    # How switches move (2026-12-20, the owner: "All, by importance", and
    # "customizable and flexible by chats and in the settings"). By importance
    # (the default): big switches charge up when turned on, everyday ones move
    # like a liquid drop. Each app keeps its own (desktop: switch-style.js;
    # phone: Look.toggleStyle). Paint and movement only, so no card. The names
    # all say "animation" or "style" on purpose: a bare "the switches" may mean
    # the smart home's.
    AppSetting("toggle_style", "Switch animation", (APP_PC, APP_PHONE),
               ("the switch animation", "switch animation", "the switch animations",
                "switch animations", "the toggle animation", "toggle animation",
                "the toggle animations", "toggle animations", "the switch style",
                "switch style", "the toggle style", "toggle style",
                "the switch animation style", "toggle animation style"),
               choices=(("by importance", "importance"), ("importance", "importance"),
                        ("default", "plain"), ("charge up", "charge"),
                        ("charge up everywhere", "charge"), ("charge", "charge"),
                        ("sparks", "charge"), ("sparks everywhere", "charge"),
                        ("liquid drop", "drop"), ("liquid drop everywhere", "drop"),
                        ("liquid", "drop"), ("drop", "drop"), ("plain", "plain"),
                        ("simple", "plain"), ("none", "plain"), ("off", "plain")),
               on_value="importance", off_value="plain",
               noun="the switch animation"),
    # The one Motion setting (2026-12-21, the owner: "one Motion setting",
    # "styles all of the above"). Still, Calm, Standard (the default), Lively,
    # Liquid, Sci-fi, or Custom. It can only reduce what Windows or Android
    # already allow, and Still keeps Stop and the working signs on screen. Each
    # app keeps its own (desktop: motion.js; phone: Look.motionStyle). Movement
    # only, so no card.
    AppSetting("motion", "Motion", (APP_PC, APP_PHONE),
               ("motion", "the motion", "the motion setting", "motion setting",
                "motion style", "the motion style", "animations", "the animations",
                "animation style", "the animation style"),
               choices=(("still", "still"), ("none", "still"), ("calm", "calm"),
                        ("standard", "standard"), ("normal", "standard"),
                        ("default", "standard"), ("full", "standard"),
                        ("lively", "lively"), ("bouncy", "lively"),
                        ("liquid", "liquid"), ("sci-fi", "scifi"), ("sci fi", "scifi"),
                        ("scifi", "scifi"), ("custom", "custom"), ("off", "still")),
               on_value="standard", off_value="still",
               noun="motion"),
    # How fast things move, how often they are drawn, and whose colours the
    # highlights use (2026-12-30, the owner: "Half speed looks like a good
    # default, but make it so the user can adjust the speed easily through
    # setting and chat"). Each app keeps its own (desktop: motion.js; phone:
    # Look.motionChoice and the Screen refresh rate pick). Movement only.
    AppSetting("animation_speed", "Animation speed", (APP_PC, APP_PHONE),
               ("animation speed", "the animation speed", "the speed of the animations",
                "the speed of animations"),
               choices=(("half speed", "half"), ("half", "half"), ("slow", "half"),
                        ("three quarters", "three_quarters"),
                        ("three quarter speed", "three_quarters"),
                        ("three quarters speed", "three_quarters"),
                        ("medium", "three_quarters"), ("full speed", "full"),
                        ("full", "full"), ("normal", "full"), ("fast", "full"),
                        ("faster", "faster"), ("slower", "slower")),
               noun="the animation speed"),
    AppSetting("animation_rate", "Animation frame rate", (APP_PC, APP_PHONE),
               ("animation frame rate", "the animation frame rate",
                "animation refresh rate", "the animation refresh rate"),
               choices=(("screens full rate", "screen"), ("the screens full rate", "screen"),
                        ("full rate", "screen"), ("full", "screen"), ("native", "screen"),
                        ("screen", "screen"), ("60", "60"), ("60 a second", "60"),
                        ("60 hz", "60"), ("60 fps", "60")),
               noun="the animation frame rate"),
    AppSetting("animation_theme_colours", "Theme colours in animations",
               (APP_PC, APP_PHONE),
               ("theme colours in animations", "theme colors in animations",
                "theme colours for animations", "theme colors for animations",
                "animation theme colours", "animation theme colors"),
               noun="theme colours in animations"),
    # The start-up animation (the owner, 2026-12-31: "Let me switch between
    # them", then the Atlas icon drawing itself as the usual one, a speed and a
    # colour). Each app keeps its own (desktop: startup-anim.js; phone:
    # Look.startupAnimation and its neighbours). Picture only, so no card.
    AppSetting("startup_animation", "Start-up animation", (APP_PC, APP_PHONE),
               ("startup animation", "the startup animation", "start-up animation",
                "the start-up animation", "start up animation", "the start up animation"),
               choices=(("atlas icon", "ribbon"), ("the atlas icon", "ribbon"),
                        ("icon", "ribbon"), ("ribbon", "ribbon"),
                        ("holding the sky", "sky"), ("sky", "sky"),
                        ("the map book", "map"), ("map book", "map"), ("map", "map"),
                        ("his daughters", "pleiades"), ("daughters", "pleiades"),
                        ("the pleiades", "pleiades"), ("pleiades", "pleiades"),
                        ("off", "off"), ("none", "off")),
               on_value="ribbon", off_value="off",
               noun="the start-up animation"),
    AppSetting("startup_colour", "Start-up colour", (APP_PC, APP_PHONE),
               ("startup colour", "the startup colour", "start-up colour",
                "startup color", "the startup color", "start-up color",
                "startup animation colour", "the startup animation colour",
                "start-up animation colour", "startup animation color",
                "the startup animation color", "start-up animation color"),
               choices=(("theme colour", "theme"), ("theme color", "theme"),
                        ("the theme colour", "theme"), ("theme", "theme"),
                        ("new colour each time", "change"),
                        ("new color each time", "change"),
                        ("a new colour each time", "change"),
                        ("a new color each time", "change")),
               noun="the start-up colour"),
    AppSetting("startup_speed", "Start-up speed", (APP_PC, APP_PHONE),
               ("startup speed", "the startup speed", "startup animation speed",
                "the startup animation speed", "start-up animation speed",
                "the start-up animation speed", "start up animation speed"),
               choices=(("quarter speed", "x025"), ("0.25", "x025"), ("0.25x", "x025"),
                        ("0.3x", "x030"), ("0.3", "x030"),
                        ("half speed", "x050"), ("half", "x050"), ("0.5", "x050"),
                        ("0.5x", "x050"), ("three quarter speed", "x075"),
                        ("0.75", "x075"), ("0.75x", "x075"),
                        ("normal speed", "x100"), ("normal", "x100"), ("1x", "x100"),
                        ("1", "x100"), ("full speed", "x100"),
                        ("1.25x", "x125"), ("1.25", "x125"), ("1.5x", "x150"),
                        ("1.5", "x150"), ("1.75x", "x175"), ("1.75", "x175"),
                        ("double speed", "x200"), ("double", "x200"), ("2x", "x200"),
                        ("2", "x200"), ("faster", "faster"), ("slower", "slower"),
                        ("its usual speed", "default"), ("usual", "default"),
                        ("default", "default")),
               noun="the start-up speed"),
    # Custom's areas: turning one off (or on) picks Custom.
    AppSetting("motion_faces", "Face animation", (APP_PC, APP_PHONE),
               ("face animations", "the face animations", "face motion", "face movement",
                "animated faces", "the animated faces"),
               noun="face animation"),
    AppSetting("motion_switches", "Switch movement", (APP_PC, APP_PHONE),
               ("switch motion", "switch movement", "toggle motion", "toggle movement"),
               noun="switch movement"),
    AppSetting("motion_pages", "Page and tab animation", (APP_PC, APP_PHONE),
               ("page animations", "the page animations", "tab animations",
                "page and tab animations", "page motion"),
               noun="page animation"),
    AppSetting("motion_cards", "Card animation", (APP_PC, APP_PHONE),
               ("card animations", "the card animations", "card motion"),
               noun="card animation"),
    # The six status pictures (2026-12-27, the owner: "Add all of these"), each
    # one a part of Custom like the four above. status-art.js / StatusArt.kt.
    AppSetting("motion_hourglass", "Waiting hourglass", (APP_PC, APP_PHONE),
               ("the hourglass", "hourglass animation", "the hourglass animation",
                "waiting animation", "the waiting animation"),
               noun="the waiting hourglass"),
    AppSetting("motion_checkmark", "Done checkmark", (APP_PC, APP_PHONE),
               ("checkmark animation", "the checkmark animation", "tick animation",
                "done animation", "the done animation"),
               noun="the done checkmark"),
    AppSetting("motion_plane", "Sending plane", (APP_PC, APP_PHONE),
               ("the paper plane", "paper plane animation", "the paper plane animation",
                "sending animation", "the sending animation"),
               noun="the paper plane"),
    AppSetting("motion_fill", "Download fill", (APP_PC, APP_PHONE),
               ("download animation", "the download animation", "download animations",
                "updating animation"),
               noun="the download fill"),
    AppSetting("motion_padlock", "Approval padlock", (APP_PC, APP_PHONE),
               ("padlock animation", "the padlock animation", "approval animation",
                "the approval animation"),
               noun="the approval padlock"),
    AppSetting("motion_moon", "Quiet-hours moon", (APP_PC, APP_PHONE),
               ("moon animation", "the moon animation", "quiet hours animation",
                "the drifting stars"),
               noun="the quiet-hours moon"),
    AppSetting("theme", "Theme", (APP_PC, APP_PHONE),
               ("the theme", "theme", "the colour theme", "the color theme",
                "colour theme", "color theme", "the colour scheme", "the color scheme"),
               choices=_THEME_CHOICES),
    # The one "Glass" setting (2026-12-30: "Glass look", "Glass
    # transparency", "Glass theme" and "How see-through" became one choice and
    # one slider). Off, Frosted (the floating things: the PC's bar and widget,
    # the phone's home screen widgets), Aurora or Liquid; "on" keeps the one
    # picked, or Frosted. Low / medium / high and more / less move the slider.
    # Each app keeps its own (desktop: glass-choice.js; phone:
    # Look.glassChoice). Paint only: it changes no permission, reaches nothing
    # and approves nothing.
    AppSetting("glass", "Glass", (APP_PC, APP_PHONE),
               ("the glass look", "glass look", "glass", "the glass style",
                "glass style", "the glass effect", "glass effect", "glass mode",
                "the frosted glass look", "frosted glass", "the frosted look",
                "frosted look",
                "the glass widgets", "glass widgets", "the glass widget", "glass widget",
                "the glass transparency", "glass transparency", "the glass strength",
                "glass strength"),
               choices=(("off", "off"), ("none", "off"), ("on", "on"),
                        ("full", "on"), ("full glass", "on"), ("lite", "on"),
                        ("lite glass", "on"),
                        ("frosted", "frosted"), ("frosted glass", "frosted"),
                        ("aurora", "aurora"), ("liquid", "liquid"),
                        # How see-through (2026-12-23): turns the look on too.
                        ("low", "low"), ("low transparency", "low"),
                        ("medium", "medium"), ("medium transparency", "medium"),
                        ("high", "high"), ("high transparency", "high"),
                        ("more transparent", "more"), ("more see through", "more"),
                        ("less transparent", "less"), ("less see through", "less")),
               on_value="on", off_value="off",
               noun="the glass"),
    # Aurora and Liquid keep their own words too, both on both apps. On picks
    # that glass, off drops back to Frosted, "more" or "less" moves the one
    # slider a step and picks that glass.
    AppSetting("liquid_glass", "Liquid Glass theme", (APP_PC, APP_PHONE),
               ("liquid glass", "the liquid glass", "the liquid glass theme",
                "liquid glass theme", "the liquid glass look", "liquid glass look",
                "the liquid glass transparency", "liquid glass transparency"),
               choices=_GLASS_THEME_CHOICES,
               on_value="on", off_value="off",
               noun="Liquid Glass"),
    AppSetting("aurora_glass", "Aurora Glass theme", (APP_PC, APP_PHONE),
               ("aurora glass", "the aurora glass", "the aurora glass theme",
                "aurora glass theme", "the aurora glass look", "aurora glass look",
                "the aurora glass transparency", "aurora glass transparency"),
               choices=_GLASS_THEME_CHOICES,
               on_value="on", off_value="off",
               noun="Aurora Glass"),
    # The floating "Atlas needs you" card (2026-12-19, the owner, of Claude
    # Duet's floating "Claude needs you" card: "I like this mini screen
    # preview that's interactive ... Can you integrate it into atlas for
    # android and the desktop app?"). Off by default; each app keeps its own
    # (phone: Look.needsYouCard; desktop: needs-you-card.js). It previews
    # waiting approval cards and only OPENS one - it decides nothing - so no
    # card is needed to turn it on or off.
    AppSetting("needs_you_card", "Floating needs-you card", (APP_PC, APP_PHONE),
               ("the floating needs you card", "floating needs you card",
                "the needs you card", "needs you card", "the floating card",
                "floating card", "the floating preview card", "floating preview card",
                "the preview card", "preview card", "the mini preview", "mini preview",
                "the mini preview card", "mini preview card"),
               noun="the floating needs-you card"),
    # Two of the Claude Duet ideas the owner chose (2026-12-19, "All of the
    # above"). Dots on the phone's tabs row (TabDots.kt) - the PC app has no
    # tabs row. Thumbs under answers: the existing Right/Wrong marks drawn as
    # thumbs (phone: under every answer; PC app: the bar's marks as thumbs).
    AppSetting("tab_dots", "Dots on tabs", (APP_PHONE,),
               ("tab dots", "the tab dots", "dots on tabs", "dots on the tabs",
                "the dots on the tabs", "tab badges", "the tab badges"),
               noun="dots on the tabs"),
    # Where Home's row of tabs sits (the owner, 2026-12-31: "have it either
    # way, but with starting at top being the default"). The phone only: the
    # PC app has no Home screen.
    AppSetting("tabs_position", "Tabs position", (APP_PHONE,),
               ("the tabs position", "tabs position", "the tabs", "the home tabs",
                "home tabs", "the tabs row", "tabs row", "the tab bar", "tab bar"),
               choices=(("top", "top"), ("the top", "top"),
                        ("bottom", "bottom"), ("the bottom", "bottom")),
               noun="the tabs"),
    # Simple Home (2026-12-26, the owner's "Tidy plus Simple Home"): the
    # phone's Home with only Atlas's face, the chat and the typing box
    # (jarvis-client ui/screens/SimpleHome.kt). The PC app has no Home screen.
    AppSetting("simple_home", "Simple Home", (APP_PHONE,),
               ("simple home", "the simple home", "simple home screen",
                "the simple home screen", "simple home mode", "the simple home mode"),
               noun="Simple Home"),
    AppSetting("answer_thumbs", "Thumbs under answers", (APP_PC, APP_PHONE),
               ("thumbs under answers", "the thumbs under answers", "answer thumbs",
                "the answer thumbs", "thumbs on answers", "the thumbs on answers",
                "thumbs up and down", "the thumbs", "thumbs up and down buttons",
                "the thumbs up and down buttons", "thumbs buttons", "the thumbs buttons",
                "thumb buttons", "the thumb buttons"),
               noun="thumbs under answers"),
    # Steps under answers (2026-12-19, another of the owner's Duet picks): a
    # short checklist of the tools an answer used, by name, folded from the
    # same `step` events both apps already show one at a time.
    AppSetting("answer_steps", "Steps under answers", (APP_PC, APP_PHONE),
               ("steps under answers", "the steps under answers", "answer steps",
                "the answer steps", "steps on answers", "the steps on answers",
                "the step checklist", "step checklist", "the steps checklist",
                "tool steps under answers", "the tool steps under answers",
                "tool steps under the answers", "the tool steps under the answers"),
               noun="steps under answers"),
    # Tokens and speed under answers (2026-12-22, the owner's ask): the
    # answer's token counts and tokens per second, from `: jarvis-usage`.
    AppSetting("answer_usage", "Tokens and speed under answers", (APP_PC, APP_PHONE),
               ("tokens and speed under answers", "tokens and speed", "the token count",
                "token count", "token counts", "the token counts", "tokens under answers",
                "the tokens under answers", "tokens per second", "speed under answers",
                "answer speed", "the answer speed"),
               noun="tokens and speed under answers"),
    # The task board (2026-12-19, another Duet pick): lanes with counts over
    # the background jobs - Needs you, Working, Stopped, Done. A view only.
    AppSetting("task_board", "Task board", (APP_PC, APP_PHONE),
               ("the task board", "task board", "the job board", "job board",
                "the jobs board", "jobs board", "the board view", "board view",
                "the kanban board", "kanban board", "kanban"),
               noun="the task board"),
    # Job cards under answers (2026-12-19, another Duet pick): what the PC is
    # doing for a long answer, from `GET /api/task`'s own `answer` item.
    AppSetting("job_card", "Job cards under answers", (APP_PC, APP_PHONE),
               ("job cards", "the job cards", "job cards under answers",
                "the job cards under answers", "job card", "the job card",
                "progress cards", "the progress cards", "work cards", "the work cards"),
               noun="job cards under answers"),
    # The small visual extras together (2026-12-24, the owner: "especially the
    # visual"): the glass look, job cards and, on the phone, dots on tabs. They
    # start on; this is the one sentence that turns them all on or off on an
    # app that had saved its look before that (jarvis_offers.py asks once).
    AppSetting("visual_extras", "Visual extras", (APP_PC, APP_PHONE),
               ("the visual extras", "visual extras", "the small visual extras",
                "small visual extras", "the extra looks"),
               noun="the visual extras"),
    AppSetting("floating_bubble", "Floating Atlas bubble", (APP_PHONE,),
               ("the floating bubble", "floating bubble", "the atlas bubble",
                "atlas bubble", "the floating atlas bubble", "floating atlas"),
               noun="the floating Atlas bubble"),
    # The small floating icon and its size (the owner's pick of 2026-12-16,
    # "Animated small icon on both apps, which you can resize in chat"). The
    # phone's icon is Floating Atlas's Overlay mode - its own key, because
    # "turn on the floating bubble" has always meant Bubble and still does.
    # The size is one key both apps keep: the PC's floating face and the
    # phone's small icon, each in its own four steps, plus "bigger" and
    # "smaller", which each app takes one step from where it is.
    AppSetting("floating_icon", "The small floating icon", (APP_PHONE,),
               ("the small floating icon", "small floating icon", "the floating icon",
                "floating icon", "the small atlas icon", "small atlas icon",
                "the floating atlas icon", "floating atlas icon"),
               noun="the small floating icon"),
    AppSetting("floating_size", "Floating face or icon size", (APP_PC, APP_PHONE),
               ("the floating size", "floating size", "the floating face size",
                "floating face size", "the size of the floating face",
                "the floating icon size", "floating icon size",
                "the size of the floating icon"),
               choices=FLOATING_SIZE_CHOICES,
               noun="the floating size"),
    AppSetting("pip", "Picture-in-picture", (APP_PHONE,),
               ("picture in picture", "picture-in-picture", "pip",
                "the picture in picture window"),
               choices=(("off", "off"), ("the face", "face"), ("face", "face"),
                        ("the conversation", "thread"), ("conversation", "thread"),
                        ("live", "live"), ("atlas live", "live")),
               on_value="face", off_value="off"),
    AppSetting("app_lock", "App lock", (APP_PHONE,),
               ("app lock", "the app lock"), loosens=False,
               page_rows=((APP_PC, "sec-app-lock"),)),
    AppSetting("private_lists", "Hide memory lists and chat history", (APP_PHONE,),
               ("hide memory lists", "hidden lists", "private lists",
                "hide memory lists and chat history", "the private lists"),
               loosens=False, page_rows=((APP_PC, "sec-private"),)),
    AppSetting("swipe_to_decide", "Swipe to approve or deny", (APP_PHONE,),
               ("swipe to approve or deny", "swipe to approve", "swipe to decide",
                "swiping on approval cards", "swipe on approval cards"),
               loosens=True,
               noun="swipe to approve or deny"),
)

_APP_BY_KEY = {a.key: a for a in APP_SETTINGS}
_APP_BY_ROW = {a.pc_row: a for a in APP_SETTINGS if a.pc_row}


def app_setting(key: str) -> Optional[AppSetting]:
    return _APP_BY_KEY.get(key)


def app_setting_for_row(dom_id: str) -> Optional[AppSetting]:
    """The app setting a PC Settings row is, or None (a truly page-only row)."""
    return _APP_BY_ROW.get(dom_id)


def find_app_setting(words: str) -> Optional[AppSetting]:
    """The app setting a WHOLE name belongs to, or None. Closed-world: a
    sentence naming nothing here falls through untouched."""
    # "under your answers" is "under answers": Atlas Live missed it and the
    # model then claimed a change (field test of 2026-12-23).
    def same(x):
        return re.sub(r"\bunder (?:your|my|the) (?:answers|replies)\b", "under answers",
                      _bare(x))

    bare = same(words)
    if not bare:
        return None
    for a in APP_SETTINGS:
        if any(bare == same(n) for n in a.names):
            return a
    return None


def app_setting_words(setting: AppSetting, value, surface: str) -> tuple:
    """`(words, directive)` for one app-setting wish asked on `surface`.

    `directive` is the `app_setting` dict to put on X-Jarvis-Route, or None
    when this app does not keep the setting (then nothing is sent and the
    words say where it lives). Never claims a change it cannot see."""
    surface = APP_PHONE if surface == APP_PHONE else APP_PC
    if surface not in setting.apps:
        row = setting.page_row(surface)
        if row:
            # The PC's own page-only row, its own refusal byte for byte.
            return not_by_asking_sentence(row), None
        other = _APP_WORDS[APP_PHONE if surface == APP_PC else APP_PC]
        return (f"\"{setting.label}\" is a setting in {other}, so I can only "
                f"change it when you ask from there."), None
    place = _APP_PLACE[surface]
    shown = setting.value_words(value)
    if setting.key == "glass":
        return _glass_words(value, place), {"key": setting.key, "value": value}
    if setting.key in ("liquid_glass", "aurora_glass"):
        return _liquid_words(setting.noun, value, place), {"key": setting.key, "value": value}
    if setting.key == "floating_size":
        return _floating_size_words(value, surface, place), {"key": setting.key, "value": value}
    if setting.key == "animation_speed":
        return _speed_words(value, place), {"key": setting.key, "value": value}
    if setting.key == "text_size":
        return _text_size_words(value, place), {"key": setting.key, "value": value}
    if setting.key == "text_font":
        return _text_font_words(value, surface, place), {"key": setting.key, "value": value}
    if setting.key == "phone_volume":
        return _phone_volume_words(value), {"key": setting.key, "value": value}
    if setting.choices:
        lead = f"On {place}, setting {setting.names[0]} to {shown}."
        others = []
        for _sp, v in setting.choices:
            if v != value and setting.value_words(v) not in others:
                others.append(setting.value_words(v))
        if setting.off_value == "off" and value in (setting.off_value, setting.on_value):
            # An on/off request: listing the other levels read as "those are
            # all you can have" (the field test of 2026-12-31, haptics).
            back = "on" if value == setting.off_value else "off"
            undo = f" To undo it, say \"turn {back} {setting.names[0]}\"."
        else:
            undo = (f" To change it back, say \"set {setting.names[0]} to ...\" with "
                    f"one of: {', '.join(others)}.") if others else ""
    else:
        lead = f"On {place}, turning {shown} {setting.said()}."
        back = setting.say_off() if value else setting.say_on()
        undo = f" To undo it, say \"{back}\"."
    if setting.loosens is not None and value == setting.loosens:
        lead += (" That loosens security, so your phone asks for your fingerprint "
                 "or PIN first - nothing changes unless you confirm.")
    if setting.key == "unlock_method":
        lead += (" Your phone asks for your current lock first, and a new PIN or "
                 "pattern is typed on the phone, never here - nothing changes unless "
                 "you confirm.")
    if setting.key == "assistant_call" and value in ("listen", "live_background"):
        lead += (" If that lets the button open the microphone when it did not before, "
                 "your phone asks for your fingerprint or PIN first.")
    if setting.key == "theme":
        lead += (" A theme you name turns off following the system light or dark mode. "
                 "To go back, say \"undo that\".")
    if setting.key == "needs_you_card" and value:
        lead += (" It shows while an approval card waits, on every screen but the "
                 "main one, and only opens the card - Approve and Deny stay on the card.")
    if setting.key == "floating_icon" and value:
        lead += (" If the phone has not been allowed to draw over other apps yet, it "
                 "says so and shows you where to allow it - Android asks you that once.")
    # On the wire a switch is the word "on" or "off" and a choice is its own
    # id - strings only, the closed list each app reads (app-settings-route.js,
    # AppSettingRoute.kt).
    wire = value if setting.choices else ("on" if value else "off")
    return lead + undo, {"key": setting.key, "value": wire}


def _glass_words(value: str, place: str) -> str:
    """The answer for the one "Glass" setting and its "How see-through" slider.
    A strength also turns the glass on, and the answer says so."""
    off = 'To undo it, say "turn off the glass".'
    if value == "off":
        return f"On {place}, turning off the glass. To undo it, say \"turn on the glass\"."
    if value == "on":
        return (f"On {place}, turning on the glass. For how see-through it is, say "
                f"\"set glass transparency to low\" (or medium or high). {off}")
    if value in ("frosted", "aurora", "liquid"):
        return f"On {place}, setting Glass to {value.capitalize()}. {off}"
    if value in ("more", "less"):
        back = "less" if value == "more" else "more"
        return (f"On {place}, turning on the glass and making it one step {value} "
                f"see-through, if there is a step left. To change it back, say "
                f"\"make the glass {back} transparent\".")
    return (f"On {place}, turning on the glass with {value} see-through. To change it, "
            f"say \"set glass transparency to low\" (or medium or high). {off}")


def _speed_words(value: str, place: str) -> str:
    """The answer for how fast animations play."""
    if value in ("faster", "slower"):
        back = "slower" if value == "faster" else "faster"
        return (f"On {place}, making the animations one step {value}, if there is a step "
                f"left. To change it back, say \"make the animations {back}\".")
    named = {"half": "half speed", "three_quarters": "three quarters speed",
             "full": "full speed"}[value]
    return (f"On {place}, playing animations at {named}. To change it, say \"set "
            "animation speed to half speed\" (or three quarters or full speed).")


def _liquid_words(name: str, value: str, place: str) -> str:
    """The answer for one of the two glass themes (2026-12-30)."""
    said = name.lower()
    if value == "off":
        return f"On {place}, turning off {name}. To undo it, say \"turn on {said}\"."
    if value in ("more", "less"):
        back = "less" if value == "more" else "more"
        return (f"On {place}, turning on {name} and making it one step {value} "
                f"see-through, if there is a step left. To change it back, say "
                f"\"make the {said} {back} transparent\".")
    return (f"On {place}, turning on {name}. For how see-through it is, say "
            f"\"make the {said} more transparent\" (or less). To undo it, say "
            f"\"turn off {said}\".")


def _text_size_words(value: str, place: str) -> str:
    """The answer for a text size. The PC cannot see the app's size, so it says
    what is being asked for and how to change it back."""
    if value in ("bigger", "smaller"):
        back = "smaller" if value == "bigger" else "bigger"
        return (f"On {place}, making the text one size {value}. To change it back, "
                f"say \"make the text {back}\".")
    named = {"90": "small", "100": "normal", "120": "large", "130": "about 130%",
             "150": "extra large"}[value]
    return (f"On {place}, making the text {named}. To change it, say \"make the text "
            "small\" (or normal, large or extra large).")


def _text_font_words(value: str, surface: str, place: str) -> str:
    """The answer for a font. On the phone "system" and "atlas" are one font
    (the phone's own), so it says that rather than claim a change."""
    back = 'say "use the atlas font".'
    if value == "easy":
        return f"On {place}, using the easy-to-read font. To change it back, {back}"
    if surface == APP_PHONE:
        return (f"On {place}, using the phone's own font, which is Atlas's usual one "
                'there. For the other one, say "set the font to easy to read".')
    if value == "system":
        return f"On {place}, using your computer's plain font. To change it back, {back}"
    return (f"On {place}, using Atlas's usual font. For another, say \"set the font "
            'to easy to read" or "set the font to system".')


def _phone_volume_words(value: str) -> str:
    if value in ("up", "down"):
        back = "down" if value == "up" else "up"
        return (f"Turning this phone's volume {value} a little. To change it back, "
                f"say \"turn the volume {back}\".")
    if value in ("mute", "unmute"):
        back = "unmute" if value == "mute" else "mute"
        word = "Muting" if value == "mute" else "Unmuting"
        return f"{word} this phone's media sound. To undo it, say \"{back} the volume\"."
    return f"Setting this phone's volume to {value}%."


def _floating_size_words(value: str, surface: str, place: str) -> str:
    """The answer for a floating size: the PC's floating face or the phone's
    small floating icon, each named as that app calls it."""
    thing = "the floating face" if surface == APP_PC else "the small floating icon"
    short = "the floating face" if surface == APP_PC else "the floating icon"
    if value in ("bigger", "smaller"):
        back = "smaller" if value == "bigger" else "bigger"
        return (f"On {place}, making {thing} one size {value}. To change it back, "
                f"say \"make {short} {back}\".")
    named = dict((v, sp) for sp, v in reversed(FLOATING_SIZE_CHOICES))[value]
    lead = f"On {place}, making {thing} {named}."
    if surface == APP_PHONE:
        lead += " It shows when Floating Atlas is set to the small icon."
    return (lead + f" To change it, say \"make {short} small\" (or medium, large "
            "or extra large).")


# --------------------------------------------------------------------------
#   Approval cards read short (the owner's request of 2026-10-09): "a more
#   simple summary, with an explain more button ... and approval card
#   preferences such as this should be changeable in the settings".
#
#   A CHOICE of two, not an on/off, so it is NOT a BoolSetting: "Start short"
#   (the default) or "Always show everything". Both are cosmetic and both are
#   at once, with no card - this changes which words a card draws and nothing
#   else: it approves nothing, starts nothing and reaches nothing. So there is
#   no direction that asks, and the PC-only rule for loosenings does not apply.
#
#   THE SAME FUNCTION THE APP'S OWN SWITCH CALLS (jarvis_card_summary.set_mode),
#   through the one route, so a spoken change and a tap cannot take two
#   different paths. words -> mode is jarvis_card_summary.spoken, which never
#   guesses: an unrecognised phrase answers None and the caller says so.
# --------------------------------------------------------------------------


def find_card_mode(words: str) -> Optional[str]:
    """The display mode `words` names exactly (jarvis_card_summary's own list -
    never typed twice here), or None."""
    try:
        import jarvis_card_summary as CS
    except Exception:
        return None
    return CS.spoken(words)


def set_card_mode(mode: str, *, peer=None, local=None) -> Outcome:
    """At once, from either app or by asking - cosmetic, so no card either way.
    The same jarvis_card_summary.set_mode POST /api/card-prefs calls."""
    try:
        import jarvis_card_summary as CS
    except Exception:
        return _missing("the approval card setting")
    code, out = CS.set_mode(mode)
    return _say(code, out)


def set_github_explain(value: str, *, peer=None, local=None) -> Outcome:
    """How much GitHub cards explain (the owner, 2026-12-26). Words only: no
    card either way, and it changes nothing about what asks."""
    try:
        import jarvis_github as GH
        code, out = GH.set_explain_level(value)
    except (ImportError, AttributeError):
        return _missing("the GitHub explanation setting")
    return _say(code, out)


# --------------------------------------------------------------------------
#   Settings with MORE THAN TWO choices (2026-10-22, the owner's "every
#   function or feature ... can be turned on, off or adjusted by typing").
# --------------------------------------------------------------------------
#
# The same second-door rule as BOOL_SETTINGS: a phrase resolves to a table
# row, and the row's setter calls the EXACT function the Settings control (or
# its own route handler, when the gating lives there) already calls. A change
# that loosens a rule still raises the card that control raises; a change the
# PC-only rule refuses is still refused; nothing here invents a tier.
#
# VALUES ARE NAMED, NOT GUESSED. Each row maps the words a person says to the
# value the existing function takes. An unrecognised value does NOT fall
# through to the model: jarvis_quick answers settings_choice_bad and says the
# options, so the owner is never told a change happened that did not. A row
# whose choices are read from a module (the voices pack, the presets) asks
# that module at match time, so a new voice or preset appears without editing
# this file.

def _choices_now(choices) -> dict:
    """The spoken->value map for a row: its dict, or a callable's answer.

    A module missing on an older PC gives {} - the name still resolves (so the
    answer can say the setting is not there) but no value can be accepted."""
    if callable(choices):
        try:
            got = choices()
        except Exception:
            return {}
        return dict(got or {})
    return dict(choices or {})


@dataclass(frozen=True)
class ChoiceSetting:
    """One setting whose value is a name from a real list (2+ choices)."""

    key: str
    #: What a person may call the setting. Exact aliases only, like a switch.
    names: tuple
    #: The SECTIONS id whose card draws the control, or None (Brain/History).
    where: Optional[str]
    #: Spoken value -> the value the existing function takes. A dict, or a
    #: callable returning one (read fresh, so new voices/presets appear).
    choices: object
    #: Calls the exact existing function; (value, *, peer, local) -> Outcome.
    set: Callable[..., Outcome] = field(repr=False)
    #: One line for "what can I change?" - never used to dispatch.
    describe: str = ""
    #: Said when this PC has NO choices for the setting at all, replacing the
    #: generic "Say one of: ." - see `_no_choices_words`. Empty for every
    #: setting whose list is built in, because those always have choices; the
    #: face is the only one whose list is a file read from beside the server.
    when_empty: str = ""

    def options(self) -> dict:
        """The spoken->value map, keys normalized the way speech arrives.

        jarvis_quick lower-cases a sentence before this file sees it, and a
        label or id may carry capital letters or a leading "the"; normalizing
        both sides HERE is what keeps "set the built-in voice to Heart" and
        the row's own "American (female) - Heart" the same choice."""
        return {_choice_key(key): value
                for key, value in _choices_now(self.choices).items()}

    def option_words(self) -> str:
        return ", ".join(sorted(set(self.options().keys())))

    def now(self) -> Optional[str]:
        """The value stored right now, in words from this row's own list.

        THE ONE READER PER ROW (2026-11-03, M6). Every branch of
        `_choice_now` is the public reader of the module that OWNS the value -
        never a copy of the value kept here, and never a default standing in
        for a value nothing could read.

        `None` means "I could not read it": the module is missing, the read
        raised, or the reader answered nothing. The caller then says the fixed
        honest sentence (`UNREADABLE_VALUE_WORDS`) rather than dressing a
        default up as the value. A row that WAS read and holds no choice (the
        face has none chosen, no focus preset is recorded) is a different,
        definite answer and says so in words.
        """
        return _choice_now(self)


def _voice_speed_choices() -> dict:
    return {"slower": "slower", "slow": "slower",
            "normal": "normal", "normal speed": "normal",
            "faster": "faster", "fast": "faster"}


def _voice_speaker_choices() -> dict:
    """The voices pack's own list, by name and by label - never typed twice."""
    try:
        import jarvis_voices as JV
        view = JV.speaker_view()
    except Exception:
        return {}
    out = {}
    rows = [r for r in view.get("choices") or () if isinstance(r, dict)]
    for row in rows:
        pid = str(row.get("id") or "").strip()
        if not pid:
            continue
        out[pid] = pid
        label = str(row.get("label") or "").strip()
        if label:
            out[_bare(label)] = pid
        accent = str(row.get("accent") or "").strip()
        if accent:
            out[_bare(f"{label} {accent}")] = pid
    # THE BLENDS' SHORT NAMES (2026-10-28). Ashby and Clara are labelled
    # "Ashby (made for Atlas)" in the picker, so their own label never matched
    # the sentence the owner actually says - "change your voice to Ashby". The
    # short name is the blend's own `name` in jarvis_kokoro.MIX, read from there
    # rather than typed again, and only for a blend this pack is really
    # OFFERING: a refused or unmade blend must not become selectable, and the
    # voice check's refusal stays exactly where it was.
    try:
        import jarvis_kokoro as K
        for pid in {str(r.get("id") or "").strip() for r in rows}:
            name = str((K.MIX.get(pid) or {}).get("name") or "").strip()
            if name:
                out.setdefault(_bare(name), pid)
    except Exception:
        pass
    return out


def _preset_choices() -> dict:
    """The focus presets' own ids and titles, read from jarvis_presets."""
    try:
        import jarvis_presets as JP
        rows = JP.PRESETS
    except Exception:
        return {}
    out = {}
    for preset in rows:
        pid = str(getattr(preset, "id", "") or "").strip()
        if not pid:
            continue
        out[pid] = pid
        title = str(getattr(preset, "title", "") or "").strip()
        if title:
            out[_bare(title)] = pid
            out[_bare(f"{title} preset")] = pid
            if "&" in title:            # "tasks and documents" is how it is said
                said = title.replace("&", "and")
                out[_bare(said)] = pid
                out[_bare(f"{said} preset")] = pid
    return out


def _hud_function(name: str):
    """The RUNNING server's own `name`, or None.

    `jarvis_hud.py` normally runs as `__main__`; under a test or an importer it
    is `jarvis_hud`. This is the same lookup `jarvis_events._hud_has` makes,
    and deliberately NOT a fresh `import jarvis_hud`: under `__main__` that
    would execute the server's file a second time. None is an answer, not a
    failure - every caller below says so in words instead of guessing."""
    import sys
    for modname in ("__main__", "jarvis_hud"):
        mod = sys.modules.get(modname)
        fn = getattr(mod, name, None) if mod is not None else None
        if callable(fn):
            return fn
    return None


def _faces_from_repo_spec() -> list:
    """The spec's faces read from a file, or [].

    A FALLBACK, and only for a process with no server in it: the checker and
    the suites import this file in a plain Python process, where the running
    `jarvis_hud` does not exist. The authority stays
    `jarvis_hud._appearance_faces()` - the list `_appearance_set_face`
    validates against - and it is used first whenever it is available.

    Three places, in the order they mean something: a real backend folder (the
    published base carries the spec beside the code), this repository's
    desktop source, and the published base itself. None found is [] - the face
    then cannot be named, and the answer says so."""
    import json
    from pathlib import Path
    here = Path(__file__).resolve().parent
    for path in (here / "jarvis-visual-spec.json",
                 here.parent / "jarvis-desktop" / "src" / "jarvis-visual-spec.json",
                 here.parent / "jarvis-backend" / "jarvis-visual-spec.json"):
        try:
            spec = json.loads(path.read_text(encoding="utf-8"))
        except Exception:                   # noqa: BLE001 - try the next one
            continue
        rows = spec.get("faces") if isinstance(spec, dict) else None
        out = []
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict) or not row.get("id"):
                continue
            out.append({"id": str(row["id"]),
                        "name": str(row.get("name") or row["id"])})
        if out:
            return out
    return []


def _face_rows() -> list:
    """The faces this PC really has: the running server's list, else the repo's."""
    fn = _hud_function("_appearance_faces")
    rows = []
    if fn is not None:
        try:
            rows = fn() or []
        except Exception:                   # noqa: BLE001 - [] is the answer
            rows = []
    return rows if rows else _faces_from_repo_spec()


def _face_choices() -> dict:
    """The face ids and the spec's own display names - never typed twice.

    A face added to `jarvis-visual-spec.json` appears here without editing this
    file, the same rule `_voice_speaker_choices` keeps for the voices pack. {}
    means this machine has no spec: then no face is accepted, and the answer
    says so rather than guessing an id the renderer may not know."""
    out = {}
    for row in _face_rows():
        fid = str(row.get("id") or "").strip()
        if not fid:
            continue
        out[fid] = fid
        label = str(row.get("name") or "").strip()
        if label:
            out[_bare(label)] = fid
    # The grammar's own short forms for the two animal faces
    # (jarvis_quick's _BEAST list says "red panda|panda|owl"): the owner
    # saying "the panda" or "the owl" means the same two faces.
    for short, fid in (("panda", "redpanda"), ("owl", "pygmyowl")):
        if fid in out:
            out.setdefault(short, fid)
    return out


def _face_label(face_id: str) -> str:
    """One face id's display name from the spec, or the id itself."""
    for row in _face_rows():
        if str(row.get("id") or "") == str(face_id):
            return str(row.get("name") or face_id)
    return str(face_id)


def _face_now():
    """The face in the stored document, in the spec's own words.

    None means the server cannot read it - the appearance patch is not
    installed, the read raised, or the stored file is there but unreadable
    just now. "no face chosen" is the different, definite answer: the document
    WAS read and it names no face.
    """
    fn = _hud_function("_appearance_view")
    if fn is None:
        return None
    try:
        view = fn() or {}
    except Exception:                       # noqa: BLE001 - cannot read is the answer
        return None
    if view.get("readable") is False:
        return None
    face = str(view.get("face") or "")
    return _face_label(face) if face else "no face chosen"


def face_words() -> str:
    """The answer to "what face are you using?" - a read, never a guess."""
    now = _face_now()
    if now is None:
        # Cannot read is NOT "nothing chosen": on a PC that has not applied
        # appearance.patch the face may still be stored by the clients, and
        # the honest answer is the write path's (run apply-patches.ps1).
        return ("This PC's Atlas cannot read the face yet - run "
                "apply-patches.ps1. I cannot say which face is stored.")
    if now == "no face chosen":
        return ("No face has been chosen, so each app draws its own default. "
                "Say \"change your face to Spiral\" to pick one.")
    return f"The face is {now}. The voice is separate and unchanged."


def _set_handoff_mode(mode: str) -> Outcome:
    try:
        import jarvis_handoff_mode as HM
    except Exception:
        return _missing("the captcha hand-off setting")
    code, out = HM.request(mode)
    return _say(code, out)


def set_handoff_mode(value: str, *, peer=None, local=None) -> Outcome:
    return _set_handoff_mode(str(value))


def _set_handoff_front(mode: str) -> Outcome:
    try:
        import jarvis_handoff_front as HF
    except Exception:
        return _missing("the captcha window setting")
    code, out = HF.request(mode)
    return _say(code, out)


def set_handoff_front(value: str, *, peer=None, local=None) -> Outcome:
    return _set_handoff_front(str(value))


def set_voice_speed(value: str, *, peer=None, local=None) -> Outcome:
    """The same `jarvis_voices.set_speed` POST /api/voice/voices/speed calls."""
    try:
        import jarvis_voices as JV
    except Exception:
        return _missing("the voice speed")
    code, out = JV.set_speed({"speed": str(value)})
    return _say(code, out)


def set_voice_speaker(value: str, *, peer=None, local=None) -> Outcome:
    """The same `jarvis_voices.set_speaker` the voices page's picker calls."""
    try:
        import jarvis_voices as JV
    except Exception:
        return _missing("the built-in voice")
    code, out = JV.set_speaker({"speaker": str(value)})
    return _say(code, out)


def _my_voice_choices() -> dict:
    """The same voice list, plus "same as Atlas" (jarvis_voices.mine_rows)."""
    try:
        import jarvis_voices as JV
        rows = JV.mine_rows()
    except Exception:
        return {}
    out = {"same as yours": "same", "same as atlas": "same", "same as": "same"}
    for row in rows:
        pid = str(row.get("id") or "").strip()
        label = str(row.get("label") or "").strip()
        if pid:
            out[pid] = pid
            if label:
                out[_bare(label)] = pid
    try:
        import jarvis_kokoro as K
        for row in rows:
            name = str((K.MIX.get(row.get("id")) or {}).get("name") or "")
            if name:
                out.setdefault(_bare(name), row["id"])
    except Exception:
        pass
    return out


def set_my_voice(value: str, *, peer=None, local=None) -> Outcome:
    """The same `jarvis_voices.set_mine` POST /api/read-aloud/mine calls."""
    try:
        import jarvis_voices as JV
        code, out = JV.set_mine({"voice": str(value)})
    except Exception:
        return _missing("the voice for your messages")
    return _say(code, out)


def _set_face_through_older_server():
    """`_appearance_set_face` for a server that can save the appearance but is
    too old to have it, or None.

    Field test of 2026-12-22: updates deliver this file, but a server already
    patched kept the older appearance code, so asking for a face told the owner
    to run a script. That older save REPLACES the whole document, so the stored
    state colours are sent back with the new face; if they cannot be read,
    nothing is saved.
    """
    save = _hud_function("_appearance_save")
    view = _hud_function("_appearance_view")
    if save is None or view is None:
        return None

    def set_face_now(face_id: str):
        rows = _face_rows()
        if not rows:
            return 503, {"reason": "The list of faces was not found on this PC, so "
                                   "nothing was changed."}
        if face_id not in {row["id"] for row in rows}:
            return 400, {"faces": [row["name"] for row in rows]}
        stored = view()
        if (not isinstance(stored, dict) or stored.get("available") is False
                or stored.get("error")):
            return 503, {"reason": "The saved appearance could not be read, so "
                                   "nothing was changed."}
        body = {"face": face_id, "bindings": dict(stored.get("bindings") or {})}
        if stored.get("galaxy"):
            body["galaxy"] = stored["galaxy"]
        return save(body)

    return set_face_now


def set_face(value: str, *, peer=None, local=None) -> Outcome:
    """ONE face, at once, from either app or by asking - cosmetic, no card.

    Calls the ONE function `POST /api/appearance` reaches
    (`_appearance_set_face` in appearance.patch), so there is one file write
    and one `appearance` event - which is what makes the other app follow.

    The VOICE is deliberately untouched, and the answer says so: a face never
    changes the voice by itself (the owner's rule, features.json), and the
    animal-voice question belongs to the Faces window, not to a chat turn that
    would be answering it for the owner.
    """
    fn = _hud_function("_appearance_set_face") or _set_face_through_older_server()
    if fn is None:
        # A server with no way to save a face at all. Words, never a traceback
        # and never a silent success.
        return Outcome(False, "This PC's copy of Atlas is too old to change the "
                              "face by asking. Pick it in the Faces window "
                              "instead. Nothing was changed.")
    code, out = fn(str(value))
    if code >= 400:
        out = out if isinstance(out, dict) else {}
        names = out.get("faces") or []
        if names:
            # The refusal lists the REAL faces - never a guess at the closest.
            return Outcome(False, "I cannot set the face to that. The faces on "
                                  "this PC are: "
                                  + ", ".join(str(n) for n in names)
                                  + ". Nothing was changed.")
        return Outcome(False, str(out.get("reason") or out.get("error")
                                  or "That face could not be set. Nothing was "
                                     "changed."))
    return Outcome(True, f"Face: {_face_label(str(value))}. It changed on both "
                         f"apps, and the voice stayed as it was.")


def set_focus_preset(value: str, *, peer=None, local=None) -> Outcome:
    """The same `jarvis_presets.apply_from_body` POST /api/work/apply calls -
    including its ONE switch_model card and its rollback."""
    try:
        import jarvis_presets as JP
    except Exception:
        return _missing("the focus presets")
    code, out = JP.apply_from_body({"preset": str(value)})
    return _say(code, out)


# --- the fingerprint on SMALL approvals (jarvis_owner_check.py) ------------
#
# THE OWNER'S REQUEST OF 2026-11-01: *"for small approvals like asking jarvis to
# search the web (for things like weather or the news or anything small) i
# would like to only have to approve the card, not necessarily use my
# fingerprint on top of approving the card. make this setting adjustable in
# settings or through chatting to jarvis."*
#
# The rule and the list of small actions live in jarvis_owner_check.py
# (`is_small`, `SMALL_ACTIONS`), which is the module that decides both prompts
# on this PC: the Windows Hello prompt for a risky card approved here, and the
# device signature a phone's approval needs. This is the ONE setting that
# turns the exemption off again ("ask me for my fingerprint on everything
# again"), so the two prompts can never disagree about which cards are small.
#
# IT IS NOT A SECOND WAY TO CHANGE ANYTHING. It calls exactly the function that
# stores the answer (`jarvis_owner_check.set_approvals_mode`), the same one the
# per-approval rule reads. Stricter - asking for the small ones too - is
# immediate, like every other change in the owner's direction. Looser - leaving
# the small ones alone, which is the shipped default - is this PC only:
# `peer`/`local` are passed through to `jarvis_owner_check.from_this_pc`, the
# same test the approval itself makes, so a phone cannot turn a check off.
def set_small_approvals(ask: bool, *, peer=None, local=None) -> Outcome:
    """Ask for the fingerprint/PIN on the small read-only cards as well.

    `ask=True`  - every risky approval asks, the small ones included (today's
                  rule before the owner's request; the stricter direction).
    `ask=False` - a small card is approved by the card alone (the default).
    """
    try:
        import jarvis_owner_check as OC
    except Exception:
        return _missing("the fingerprint for small approvals")
    try:
        here = OC.from_this_pc(peer, local)
    except Exception:
        here = False
    was = OC.approvals_mode()
    if not here and not ask and was != OC.MODE_SMALL:
        # THE OWNER'S RULING OF 2026-12-13: a phone may ask for the looser
        # setting too, through ONE card. The card's action is always checked,
        # so that phone's own signed fingerprint or PIN is the yes (this PC's
        # is Windows Hello). Nothing changes until it is approved. Asking for
        # MORE checks from the phone happens at once, below, like every other
        # tightening.
        return _small_approvals_card(OC)
    if ask and was in (OC.MODE_RISKY, OC.MODE_EVERY):
        return Outcome(True, "Every risky approval already asks for your fingerprint, "
                             "the small read-only ones too.")
    if not ask and was == OC.MODE_SMALL:
        return Outcome(True, "Small cards are already approved by the card "
                             "alone, and everything else that is risky still asks.")
    try:
        OC.set_approvals_mode(OC.MODE_RISKY if ask else OC.MODE_SMALL)
    except Exception as exc:
        return Outcome(False, "That setting could not be saved "
                              f"({type(exc).__name__}), so nothing was changed.")
    if ask:
        return Outcome(True, "Every risky approval asks for your fingerprint again, the "
                             "small ones included.")
    return Outcome(True, "Small cards - a web search, a page, a light, an email draft - "
                         "are approved by the card alone. Everything else that is risky "
                         "still asks.")


#: Said when a phone asked for the loosening and its card is up.
_SMALL_APPROVALS_WAITING = (
    "Waiting for your approval. Approve it on your phone with your fingerprint or "
    "PIN, or on the PC with Windows Hello, and small cards are approved by the "
    "card alone. Nothing has changed yet.")
_SMALL_APPROVALS_ONE = (
    "A card asking to skip the fingerprint on small approvals is already waiting. "
    "Answer that one first. Nothing was changed.")
_SMALL_APPROVALS_NO_CHECK = (
    "Approvals from your phone are not being checked on this PC right now, so the "
    "fingerprint for small approvals cannot be loosened from the phone. Nothing "
    "was changed.")
_SMALL_APPROVALS_CARD = (
    "Approve small read-only cards - a web search, a page, a light, an email "
    "draft - by the card alone, without your fingerprint or Windows Hello")

#: The one waiting phone card, if any. Never more than one.
_SA_LOCK = threading.Lock()
_SA_STATE: dict = {"pending": "", "last": {}}


def _small_approvals_gate(action, detail, prompt):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _small_approvals_spawn(fn) -> None:
    threading.Thread(target=fn, name="jarvis-small-approvals-card", daemon=True).start()


def _small_approvals_card(OC) -> Outcome:
    """Raise ONE always-checked card for "skip the fingerprint on small cards",
    asked from a phone. Changes nothing itself; `_small_approvals_decide`
    writes the setting only after a person's yes on the card."""
    try:
        armed = bool(OC.armed())
    except Exception:
        armed = False
    if not armed:
        return Outcome(False, _SMALL_APPROVALS_NO_CHECK)
    with _SA_LOCK:
        if _SA_STATE["pending"]:
            return Outcome(False, _SMALL_APPROVALS_ONE)
        pid = uuid.uuid4().hex
        _SA_STATE["pending"] = pid
    try:
        _small_approvals_spawn(lambda: _small_approvals_decide(pid, OC))
    except Exception:
        with _SA_LOCK:
            _SA_STATE["pending"] = ""
        return Outcome(False, "Atlas could not raise the approval card, so nothing "
                              "was changed.")
    return Outcome(True, _SMALL_APPROVALS_WAITING, waiting=True)


def _small_approvals_decide(pid: str, OC) -> None:
    import jarvis_approval_policy as AP
    detail = {"text": _SMALL_APPROVALS_CARD,
              "what": "stop asking your fingerprint on small approval cards",
              "setting": "small_approvals", "to": OC.MODE_SMALL,
              "leaves_this_pc": False}
    outcome = "refused"
    try:
        v = _small_approvals_gate(AP.ACTION, detail, _SMALL_APPROVALS_CARD)
        if AP._person_said_yes(v):
            # Only from the strictness it was asked from: if the owner chose
            # "every approval" meanwhile, this card does not undo that.
            if OC.approvals_mode() == OC.MODE_RISKY:
                OC.set_approvals_mode(OC.MODE_SMALL)
                outcome = "changed"
            else:
                outcome = "withdrawn"
        else:
            outcome = str(getattr(v, "outcome", None) or "refused")
    except Exception as exc:
        outcome = f"failed ({type(exc).__name__})"
    finally:
        with _SA_LOCK:
            if _SA_STATE["pending"] == pid:
                _SA_STATE["pending"] = ""
            _SA_STATE["last"] = {"id": pid, "outcome": outcome}

_SMALL_APPROVALS_CHOICES = {
    "ask": True, "ask me": True, "ask for them": True, "ask on them": True,
    "ask for small approvals": True, "fingerprint": True,
    "on": True, "yes": True,
    "skip": False, "skip them": False, "skip small cards": False,
    "skip the small ones": False, "leave them": False, "leave them alone": False,
    "do not ask": False, "off": False, "no": False,
}


# --- the to-do list's day carry-over (2026-11-02) --------------------------
#
# THE OWNER'S CHOICE (2026-11-02 ~00:41 PT): BOTH ways of showing the to-do
# list, with full daily rollover as the DEFAULT. So:
#
#   * "rollover" (the default): today's list is every open item written today or
#     earlier, and each older one says how old it is - "from yesterday", "from
#     Friday (3d ago)", "from Oct 26". A 3-day-old item never says "from
#     yesterday";
#   * "day": each item stays on the day it was written, grouped under that day's
#     heading, and yesterday's unfinished ones are not moved into today.
#
# IT IS NOT A SECOND WAY TO CHANGE ANYTHING. It calls
# `jarvis_schedule.set_todo_mode_here`, the same method the POST
# /api/schedule/todo-mode route calls and the same one both apps' Settings
# switch calls - so a sentence typed or said at Atlas and a tap cannot
# disagree about the state.
#
# CARDLESS EITHER WAY, and deliberately: it moves no item, deletes nothing,
# re-stamps no day and loosens no rule - it changes how the owner's own list is
# DRAWN. The switch is lossless by construction because `created_date` is only
# ever written once, when an item is created.
_TODO_CARRYOVER_CHOICES = {
    "rollover": "rollover", "daily rollover": "rollover",
    "full daily rollover": "rollover", "a full daily rollover": "rollover",
    "roll everything over": "rollover", "carry everything over": "rollover",
    "carry them over": "rollover", "carry over": "rollover",
    "carry yesterday over": "rollover", "roll over": "rollover",
    "day": "day", "day by day": "day", "each day": "day",
    "each day separately": "day", "day labelled": "day", "day labeled": "day",
    "one day at a time": "day", "separate days": "day",
}


def set_todo_carryover(value, *, peer=None, local=None) -> Outcome:
    """How the to-do list carries over: "rollover" (the default) or "day".

    Never moves, copies, deletes or re-dates an item - see the block above.
    `value` arrives as one of `_TODO_CARRYOVER_CHOICES`' values; the raw words
    are tolerated too, so the same function is safe to call directly."""
    want = str(value or "")
    mode = _TODO_CARRYOVER_CHOICES.get(want) or _TODO_CARRYOVER_CHOICES.get(_choice_key(want))
    if mode is None:
        return Outcome(False, "The to-do list can be either \"Daily rollover\" or "
                              "\"Day by day\". Nothing was changed.")
    try:
        import jarvis_schedule as JS
    except Exception:
        return _missing("the to-do list")
    try:
        was = JS.get().todo_mode()
    except Exception:
        was = ""
    try:
        now_mode = JS.set_todo_mode_here(mode)
    except Exception as exc:
        return Outcome(False, "That setting could not be saved "
                              f"({type(exc).__name__}), so nothing was changed.")
    if now_mode == was:
        if now_mode == "rollover":
            return Outcome(True, "The to-do list already shows everything still open, "
                                 "each item saying how old it is. Nothing was moved.")
        return Outcome(True, "The to-do list already keeps each day to itself. "
                             "Nothing was moved.")
    if now_mode == "rollover":
        return Outcome(True, "Today's list is everything still open, and each older item "
                             "says how old it is - \"from yesterday\", \"from Friday "
                             "(3d ago)\". Nothing was moved.")
    return Outcome(True, "Each day keeps its own list now: an item stays on the day it "
                         "was written. Nothing was moved and nothing was lost.")


# --- the ONE number setting (2026-11-01) -----------------------------------
#
# THE OWNER'S ASK: "also id likee to he able to tell jarvis to change the setting
# that turns off jarvos live by extending how long ot takestoo turn off when it
# doesntt hear anything". Until today the Atlas Live quiet window was a
# constant in jarvis_live.py (`QUIET_S = 90`), with its own comment saying the
# owner's call was pending. It is a real setting now, and every surface reads
# ONE key: `[live].quiet_s` in the owner's settings file.
#
# WHERE THE NUMBER LIVES, AND WHY NOT HERE. The row is in `jarvis_limits.py`'s
# table (`live_idle_seconds`), because that table already owns "a number in
# jarvis-framework.toml that a module reads", its route (`POST
# /api/limits/settings`), its range check, its words and BOTH Settings screens.
# This file carries the SPOKEN name and the setter, and reads the default, the
# range and the words FROM the row - so there is no second copy of 90/30/600
# anywhere, and the value the sentence writes is the value the engine reads.
#
# `jarvis_quick._run_live_idle_set` is the sentence's runner. It calls
# `set_live_idle` below, which calls `jarvis_limits.change` - the exact function
# the desktop's "Limits and frequency" card and the phone's Limits plate POST
# to. So a spoken change and a tapped change are ONE path, one range check, one
# write, and the spoken receipt reads the value back through
# `jarvis_live.quiet_seconds()`, the reader the engine itself uses.
LIVE_IDLE_LIMIT_KEY = "live_idle_seconds"


def set_live_idle(seconds, *, peer=None, local=None) -> Outcome:
    """Change how long Atlas Live waits before it turns itself off.

    `jarvis_limits.change({"key": "live_idle_seconds", "value": seconds})` -
    the same function `POST /api/limits/settings` calls for both apps, which
    owns the range check ("That has to be between 30 and 600."), the PC-only
    rule (this row is offered to both apps, so there is none) and the sentence.
    Nothing about that route's rules is decided here.

    No card either way: see the row's own comment in jarvis_limits.py. Live must
    already be running - the owner started it and the microphone was already
    open - and this only decides when an idle session ends. It cannot start
    Live, read anything, send anything or store anything, and the same
    session's time limit already extends at once ("give me twenty more
    minutes"), so asking a card to keep listening longer would be stricter than
    the control beside it."""
    try:
        import jarvis_limits as JL
    except Exception:
        return _missing("the Atlas Live quiet timeout")
    if JL.find(LIVE_IDLE_LIMIT_KEY) is None:
        return _missing("the Atlas Live quiet timeout")
    try:
        code, out = JL.change({"key": LIVE_IDLE_LIMIT_KEY, "value": int(seconds)},
                              peer=peer, local=local)
    except Exception as exc:                # noqa: BLE001 - said, never swallowed
        return Outcome(False, "The Atlas Live quiet timeout could not be "
                              f"saved ({type(exc).__name__}), so nothing was "
                              "changed.")
    return _say(code, out)


# --- how many suggestions Atlas makes on its own (2026-12-12) --------------
#
# THE OWNER'S ASK: "build all of it but make sure it doesn't become annoying".
# The value is the `nudges_per_day` row of jarvis_limits.LIMITS ([nudges].per_day:
# 0, 1 or 3), which jarvis_backoff reads before Atlas offers anything by itself.
# This is the spoken and Live name for that row, and it writes through
# jarvis_limits.change - the same function both apps' Limits screens POST to -
# so a sentence and a tap are one path. No card either way: fewer suggestions
# tighten, and more lets Atlas start nothing it could not already offer.
NUDGES_LIMIT_KEY = "nudges_per_day"


def set_nudges_per_day(value, *, peer=None, local=None) -> Outcome:
    """Set how many suggestions Atlas may make on its own in a day (0, 1 or 3)."""
    try:
        import jarvis_limits as JL
    except Exception:
        return _missing("how often Atlas suggests things")
    if JL.find(NUDGES_LIMIT_KEY) is None:
        return _missing("how often Atlas suggests things")
    try:
        code, out = JL.change({"key": NUDGES_LIMIT_KEY, "value": int(value)},
                              peer=peer, local=local)
    except Exception as exc:                # noqa: BLE001 - said, never swallowed
        return Outcome(False, "How often Atlas suggests things could not be saved "
                              f"({type(exc).__name__}), so nothing was changed.")
    return _say(code, out)

# --- the rest of Live's timings and switches (2026-12-12) --------------------
#
# THE OWNER'S ASK, in his words: "I also want everything throughout atlas
# adjustable in settings and through the chat or atlas live". Every Live timing
# and switch already had a row in `jarvis_limits.LIMITS`, drawn by both Settings
# screens - but only the quiet timeout above could be changed by asking. The
# rows below give the others a spoken name and ONE generic setter.
#
# THE SETTER IS THE ROUTE'S OWN, exactly like `set_live_idle`:
# `jarvis_limits.change` - the function `POST /api/limits/settings` calls for
# the desktop's limits card and the phone's Limits plate. So the range check, the
# card (the graphics-card voice asks one before it turns on) and the sentence are
# the ones Settings already gives. Nothing here decides a tier.
#
# THE UNIT EVERY SETTER TAKES IS SECONDS (or on/off for a switch), because that
# is what a person says and what the chat's settings tool already sends. A row
# stored in milliseconds (how long Live waits for you to finish talking) is
# converted here, once, so "one and a half seconds" is 1500 in the file.


def _limit_row_setter(limit_key: str, plain: str) -> Callable[..., Outcome]:
    """The setter for one `jarvis_limits` row: (seconds or on/off, *, peer,
    local) -> Outcome, through `jarvis_limits.change`."""

    def setter(value, *, peer=None, local=None) -> Outcome:
        try:
            import jarvis_limits as JL
        except Exception:
            return _missing(plain)
        row = JL.find(limit_key)
        if row is None:
            return _missing(plain)
        if row.kind == "bool":
            if not isinstance(value, bool):
                return Outcome(False, f"{_start_sentence(plain)} is on or off, so "
                                      "say on or off. Nothing was changed.")
            want = value
        else:
            if isinstance(value, bool) or value is None:
                return Outcome(False, f"{_start_sentence(plain)} needs a length of "
                                      "time. Nothing was changed.")
            try:
                seconds = float(value)
            except (TypeError, ValueError):
                return Outcome(False, f"{_start_sentence(plain)} needs a length of "
                                      "time. Nothing was changed.")
            want = (int(round(seconds * 1000)) if row.unit == "milliseconds"
                    else int(round(seconds)))
        try:
            code, out = JL.change({"key": limit_key, "value": want},
                                  peer=peer, local=local)
        except Exception as exc:            # noqa: BLE001 - said, never swallowed
            return Outcome(False, f"{_start_sentence(plain)} could not be saved "
                                  f"({type(exc).__name__}), so nothing was changed.")
        return _say(code, out)

    setter.__name__ = f"set_{limit_key}"
    return setter


def _limit_choice_setter(limit_key: str, plain: str) -> Callable[..., Outcome]:
    """The setter for a `jarvis_limits` row with NAMED choices (2026-12-14: the
    Live speed and Quick/Balanced/Patient). `value` is the row's own number for
    the choice, from the ChoiceSetting's list; the change goes through
    `jarvis_limits.change`, exactly as a tap on the row does."""

    def setter(value, *, peer=None, local=None) -> Outcome:
        try:
            import jarvis_limits as JL
        except Exception:
            return _missing(plain)
        row = JL.find(limit_key)
        if row is None:
            return _missing(plain)
        try:
            want = int(value)
        except (TypeError, ValueError):
            want = None
        if want not in row.choices:
            names = ", ".join(row.labels) if row.labels else ", ".join(map(str, row.choices))
            return Outcome(False, f"{_start_sentence(plain)} can be {names}. "
                                  "Nothing was changed.")
        try:
            code, out = JL.change({"key": limit_key, "value": want},
                                  peer=peer, local=local)
        except Exception as exc:            # noqa: BLE001 - said, never swallowed
            return Outcome(False, f"{_start_sentence(plain)} could not be saved "
                                  f"({type(exc).__name__}), so nothing was changed.")
        return _say(code, out)

    setter.__name__ = f"set_{limit_key}"
    return setter


#: The two named-choice Live rows, as module names so the feature-controls
#: contract can point at them (contract/feature-controls.json choice_settings).
set_live_speed = _limit_choice_setter("live_speed", "the Live speed")
set_live_finish_wait = _limit_choice_setter(
    "live_finish_wait", "how quickly Live answers after you pause")

#: ChoiceSettings that are rows of the limits table: key -> limit key.
_LIMIT_CHOICE_KEYS = {"live_speed": "live_speed", "live_finish_wait": "live_finish_wait"}


def limit_setter_value(setting, value):
    """`value` as `setting.set` takes it: seconds for a timing, True/False for a
    switch. The ONE place the stored unit is turned back into the setter's, so
    an undo receipt holds a value its own setter accepts."""
    row = setting.limit() if setting is not None else None
    if row is None:
        return value
    if row.kind == "bool":
        return bool(value)
    if row.unit == "milliseconds":
        seconds = float(value) / 1000.0
        return int(seconds) if seconds.is_integer() else seconds
    return value


@dataclass(frozen=True)
class NumberSetting:
    """One setting whose value is a whole number inside a real range - or, since
    2026-12-12, one of Live's on/off rows that live in the same
    `jarvis_limits` table (the `kind` of its row says which). The name is kept
    because every caller already reads this table; a switch row answers "on" or
    "off" and has no range.

    Distinct from `ChoiceSetting` on purpose: a choice is one of a fixed list
    and a number is `low..high` with a step for the two apps' -/+ controls. It
    is ALSO not a `BoolSetting`, so it cannot be read by
    `jarvis_feature_guide.read_state` (which answers True/False) - the spoken
    runner reads the value back through the engine's own reader instead.

    The DEFAULT, the RANGE and the WORDS are not stored here: `limit()` returns
    the `jarvis_limits.Limit` row that owns them, so this table cannot drift
    from the number the engine and both Settings screens act on.
    """

    key: str
    #: What a person may call the setting. Exact aliases only first; the
    #: tolerant matcher below is what a model's own wording goes through.
    names: tuple
    #: The `jarvis_limits.LIMITS` key that owns the value, the range and the
    #: words. The two keys are the same word today and are kept separate so a
    #: rename on either side is a deliberate edit rather than a silent one.
    limit_key: str
    #: Calls the exact existing function; (value, *, peer, local) -> Outcome.
    set: Callable[..., Outcome] = field(repr=False)

    def limit(self):
        """The row that owns this number, or None when this PC has no
        `jarvis_limits.py` (an older backend)."""
        try:
            import jarvis_limits as JL
        except Exception:
            return None
        return JL.find(self.limit_key)

    def default(self):
        row = self.limit()
        return None if row is None else row.default

    def low(self):
        row = self.limit()
        return None if row is None else row.low

    def high(self):
        row = self.limit()
        return None if row is None else row.high

    def unit(self) -> str:
        row = self.limit()
        return "" if row is None else row.unit

    def title(self) -> str:
        row = self.limit()
        return self.names[0] if row is None else row.title

    def is_switch(self) -> bool:
        """True when the row is one of Live's on/off rows, not a number."""
        row = self.limit()
        return row is not None and row.kind == "bool"

    def words(self, value) -> str:
        """The value in the PC's own words ("3 minutes"), from the row. A
        switch row says "on" or "off"."""
        row = self.limit()
        if row is None:
            return str(value)
        if row.kind == "bool":
            return "on" if value else "off"
        return row.words(value)

    def range_words(self) -> str:
        """The accepted range in the owner's words: "from 30 seconds to 10
        minutes". Empty when this PC has no row to read it from - a caller then
        says nothing about a range rather than inventing one - and for a switch,
        which has no range."""
        row = self.limit()
        if row is None or row.kind == "bool":
            return ""
        return f"from {row.words(row.low)} to {row.words(row.high)}"

    def now(self) -> Optional[str]:
        """How long Live waits right now, in the row's own words ("3 minutes").

        THE ENGINE'S OWN READER (2026-11-03, M6): `jarvis_live.quiet_seconds`
        is what the session itself acts on, so the number the answer shows is
        the number the microphone obeys. The words come from `jarvis_limits`'
        row (`words()`), never from a copy kept here.

        `None` means "I could not read it" - `jarvis_live` is missing or would
        not answer - and the caller says the fixed honest sentence instead of
        the row's default dressed up as the value.
        """
        return _number_now(self)


NUMBER_SETTINGS: tuple = (
    # "How long Atlas Live waits before it turns off" (2026-11-01).
    #
    # THE NAMES ARE THE SENTENCES THE OWNER REALLY SAYS, and every one of them
    # keeps the word "live" in it. That is deliberate: "the idle timeout" alone
    # is the chat's own "a new conversation starts after" row (Section
    # idle-new), which is CLIENT-SIDE and has no setter at all - a name without
    # "live" would make the same words mean two different things depending on
    # which table happened to answer first.
    #
    # "how long before jarvis live turns off when it hears nothing" is the
    # owner's own sentence and the ASK shape; with a length on the end ("...
    # to three minutes", "make it three minutes") it is the CHANGE shape.
    NumberSetting(
        "live_idle_seconds",
        ("how long atlas live waits before it turns off",
         "how long atlas live waits when it hears nothing",
         "how long before atlas live turns off when it hears nothing",
         "how long before atlas live turns off",
         "how long atlas live waits",
         "how long atlas live keeps listening",
         "how long atlas live listens",
         "the atlas live timeout",
         "the atlas live quiet timeout",
         "the live idle timeout",
         "the live quiet timeout",
         "the live timeout"),
        LIVE_IDLE_LIMIT_KEY,
        set_live_idle),
    # The rest of Live's timings and switches (2026-12-12). Every name keeps
    # "live" or "voice" in it, for the reason given above the first row: a
    # name without it would mean two things.
    NumberSetting(
        "live_finish_pause_ms",
        ("how long atlas live waits for me to finish talking",
         "how long atlas live waits for me to finish talking",
         "how long live waits for me to finish talking",
         "how long live waits for me to finish",
         "the live finish talking pause",
         "the live finish pause",
         "the finish talking pause in live",
         "the live end of turn pause"),
        "live_finish_pause_ms",
        _limit_row_setter("live_finish_pause_ms",
                          "how long Live waits for you to finish talking")),
    # Live speed (2026-12-19): the two rows the owner picked after the
    # 2026-12-18 field test. "live" stays in every name, as above.
    NumberSetting(
        "live_goes_first",
        ("live goes first",
         "the live goes first switch",
         "background work waiting while live is on",
         "background work waiting during live",
         "letting live go first"),
        "live_goes_first",
        _limit_row_setter("live_goes_first",
                          "background work waiting while Atlas Live is on")),
    NumberSetting(
        "live_sentence_end_ms",
        ("how long live waits after a finished sentence",
         "how long live waits after a sentence that sounds finished",
         "the live end of sentence wait",
         "the live sentence end wait",
         "the live sentence wait"),
        "live_sentence_end_ms",
        _limit_row_setter("live_sentence_end_ms",
                          "how long Live waits after a sentence that sounds finished")),
    NumberSetting(
        "live_hold_seconds",
        ("how long hold on waits in live",
         "how long a hold on waits in live",
         "how long live holds when i say hold on",
         "the live hold on time",
         "the live hold time",
         "the live hold on wait"),
        "live_hold_seconds",
        _limit_row_setter("live_hold_seconds",
                          'how long a plain "hold on" waits in Live')),
    NumberSetting(
        "live_think_hold_seconds",
        ("how long live stays open while atlas is thinking",
         "how long live stays open while it is thinking",
         "the live thinking hold",
         "the live think hold",
         "the live thinking wait"),
        "live_think_hold_seconds",
        _limit_row_setter("live_think_hold_seconds",
                          "how long Live stays open while Atlas is thinking")),
    NumberSetting(
        "live_hold_words",
        ("hold on in live",
         "saying hold on in live",
         "the live hold on words",
         "the hold on words in live",
         "pausing live by saying hold on"),
        "live_hold_words",
        _limit_row_setter("live_hold_words",
                          'pausing Live by saying "hold on"')),
    NumberSetting(
        "live_say_failures",
        ("saying it out loud when live cannot answer",
         "the live failure line",
         "the live cannot answer line",
         "live saying when it cannot answer",
         "the spoken failure line in live"),
        "live_say_failures",
        _limit_row_setter("live_say_failures",
                          "saying it out loud when Live cannot answer")),
    NumberSetting(
        "voice_on_graphics_card",
        ("the voice on the graphics card",
         "the voice on a graphics card",
         "making the voice on the graphics card",
         "the graphics card voice",
         "the gpu voice",
         "the voice on the gpu"),
        "voice_on_graphics_card",
        _limit_row_setter("voice_on_graphics_card",
                          "making Atlas's voice on a graphics card")),
    # Live speed's switches (2026-12-14, the owner's picks 1A, 3B and 5A).
    NumberSetting(
        "voice_graphics_card_auto",
        ("the automatic graphics card voice",
         "the auto graphics card voice",
         "the auto gpu voice",
         "picking the graphics card voice automatically",
         "letting atlas pick the graphics card for its voice"),
        "voice_graphics_card_auto",
        _limit_row_setter("voice_graphics_card_auto",
                          "letting Atlas pick the graphics card for its voice")),
    NumberSetting(
        "live_early_start",
        ("starting early in live",
         "the live early start",
         "live starting early",
         "starting on my words early in live",
         "starting work early in live"),
        "live_early_start",
        _limit_row_setter("live_early_start", "starting early in Live")),
    NumberSetting(
        "live_smaller_model",
        ("the smaller model in live",
         "the smaller live model",
         "the faster model in live",
         "the small model in live",
         "using the smaller model in live"),
        "live_smaller_model",
        _limit_row_setter("live_smaller_model", "the smaller model in Live")),
)


def find_number_setting(words: str):
    """The NumberSetting `words` names exactly, or None (never a guess)."""
    bare = _bare(words)
    for setting in NUMBER_SETTINGS:
        if any(bare == _bare(name) for name in setting.names):
            return setting
    return None


def find_number_setting_words(words: str):
    """The ONE number setting `words` names in the MODEL's own wording.

    The same two rules `find_bool_setting_words` uses, and for the same reason:
    filler and case are ignored, then the request must CONTAIN every word of one
    whole name, one direction only. Ambiguity is refused, never guessed at."""
    text = _setting_words(words)
    if not text:
        return None
    exact: dict = {}
    for setting in NUMBER_SETTINGS:
        for name in setting.names:
            exact.setdefault(_setting_words(name), set()).add(setting.key)
    if text in exact:
        return _one_number(exact[text])
    if len(text.split()) < 2:
        return None
    theirs = set(text.split())
    found: dict = {}
    for setting in NUMBER_SETTINGS:
        for name in setting.names:
            mine = frozenset(_setting_words(name).split())
            if mine and mine <= theirs:
                found.setdefault(setting.key, []).append(mine)
    # THE MORE SPECIFIC NAME WINS, and only when it is strictly more specific
    # (2026-12-12). "how long live waits for me to finish talking" contains the
    # quiet timeout's whole name ("how long live waits") AND the finish pause's;
    # the extra words were said, so a row whose every matching name is a strict
    # subset of another row's matching name steps aside. Two rows that each
    # match words the other does not are still refused, never guessed at.
    if len(found) > 1:
        def covered(key) -> bool:
            return all(any(mine < other for k2, names in found.items() if k2 != key
                           for other in names)
                       for mine in found[key])
        found = {k: v for k, v in found.items() if not covered(k)}
    return _one_number(set(found))


def _one_number(keys) -> Optional["NumberSetting"]:
    """The single NumberSetting `keys` names, or None when that is not exactly
    one - the same refusal `_one_setting` makes for the switches."""
    if len(keys) != 1:
        return None
    key = next(iter(keys))
    return next((n for n in NUMBER_SETTINGS if n.key == key), None)


# --- how much of a chat is read again (2026-12-13) ---------------------------

#: The `jarvis_limits` row this choice writes. One of the row's own `choices`.
HISTORY_LIMIT_KEY = "chat_history_exchanges"

_HISTORY_CHOICES = {
    "10": 10, "ten": 10, "20": 20, "twenty": 20, "30": 30, "thirty": 30,
    "40": 40, "forty": 40, "60": 60, "sixty": 60,
}


def set_history_exchanges(value, *, peer=None, local=None) -> Outcome:
    """How many earlier questions Atlas re-reads with each new one.

    `jarvis_limits.change({"key": "chat_history_exchanges", ...})` - the exact
    function both apps' Limits screens POST to, which owns the "one of 10, 20,
    30, 40 or 60" check and the sentence. No card either way: nothing new leaves
    the PC; it only decides how much of a chat the owner already had is read
    again, and the window fit still drops what does not fit."""
    try:
        import jarvis_limits as JL
    except Exception:
        return _missing("how many earlier questions Atlas re-reads")
    if JL.find(HISTORY_LIMIT_KEY) is None:
        return _missing("how many earlier questions Atlas re-reads")
    try:
        code, out = JL.change({"key": HISTORY_LIMIT_KEY, "value": int(value)},
                              peer=peer, local=local)
    except Exception as exc:                # noqa: BLE001 - said, never swallowed
        return Outcome(False, "How many earlier questions Atlas re-reads could "
                              f"not be saved ({type(exc).__name__}), so nothing "
                              "was changed.")
    return _say(code, out)


#: The `jarvis_limits` row for the one total cap on remembered text.
RECALL_LIMIT_KEY = "memory_total_chars"

_RECALL_CHOICES = {
    "2000": 2000, "two thousand": 2000, "4000": 4000, "four thousand": 4000,
    "6000": 6000, "six thousand": 6000, "8000": 8000, "eight thousand": 8000,
    "12000": 12000, "twelve thousand": 12000,
}


def set_recall_total(value, *, peer=None, local=None) -> Outcome:
    """The most remembered text one question may carry (2026-12-13).

    `jarvis_limits.change({"key": "memory_total_chars", ...})`, the same
    function both apps' Limits screens POST to. No card either way: memory
    only ever goes to this PC's own model, and the number only decides how
    much of it one prompt carries."""
    try:
        import jarvis_limits as JL
    except Exception:
        return _missing("the most remembered text in one question")
    if JL.find(RECALL_LIMIT_KEY) is None:
        return _missing("the most remembered text in one question")
    try:
        code, out = JL.change({"key": RECALL_LIMIT_KEY, "value": int(value)},
                              peer=peer, local=local)
    except Exception as exc:                # noqa: BLE001 - said, never swallowed
        return Outcome(False, "The most remembered text in one question could "
                              f"not be saved ({type(exc).__name__}), so nothing "
                              "was changed.")
    return _say(code, out)


def set_update_check_failure(value: str, *, peer=None, local=None) -> Outcome:
    """What the updater does when a check that is not a safety check fails."""
    try:
        import jarvis_update as U
        code, out = U.change_setting({"on_failed_check": value})
    except Exception as exc:                # noqa: BLE001 - said, never swallowed
        return Outcome(False, "That could not be saved "
                              f"({type(exc).__name__}), so nothing was changed.")
    return _say(code, out, on_ok=(
        "Saved. If an extra check fails after an update, the update is undone."
        if value == "undo" else
        "Saved. If an extra check fails after an update, it is kept and you are "
        "told. A failed safety check always undoes it."))


CHOICE_SETTINGS: tuple = (
    # Reading new things (2026-12-26): the owner asked that all of it be easy to
    # change by chat and Atlas Live.
    ChoiceSetting(
        "reading_how_often",
        ("reading new things", "how often you read new things", "how often you look for new things",
         "looking for new things", "the reading schedule"),
        "reading-new",
        {"nightly": "nightly", "every night": "nightly", "once a night": "nightly",
         "soon after arrival": "arrival", "soon after things arrive": "arrival", "arrival": "arrival",
         "every hour": "arrival", "hourly": "arrival",
         "only when i ask": "ask", "when i ask": "ask", "only when asked": "ask", "manual": "ask"},
        set_background_how_often,
        "when Atlas looks for new or changed things: nightly (and when you ask), soon after they "
        "arrive, or only when you ask"),
    ChoiceSetting(
        "reading_on_find",
        ("new finds", "what you do with new finds", "when you find something new",
         "new reading results"),
        "reading-new",
        {"morning briefing": "briefing", "the morning briefing": "briefing", "briefing": "briefing",
         "quiet": "quiet", "quiet notes": "quiet", "just keep notes": "quiet",
         "notification": "notify", "notify me": "notify", "send a notification": "notify"},
        set_background_on_find,
        "what happens when Atlas reads something new: the morning briefing, quiet notes, or a "
        "notification"),
    ChoiceSetting(
        "reading_redo",
        ("re-reading old things", "rereading old things", "reading old things again",
         "redoing old things"),
        "reading-new",
        {"only when i ask": "ask", "when i ask": "ask", "ask": "ask",
         "at night": "nightly", "nightly": "nightly", "slowly at night": "nightly",
         "never": "never", "off": "never"},
        set_background_redo,
        "what happens to old items when a better model can read them: only when you ask, at night, "
        "or never"),
    # GitHub cards: plain words for a beginner, or without them (2026-12-26).
    ChoiceSetting(
        "github_explain",
        ("github explanations", "the github explanations", "how github is explained",
         "github help level", "the github help level"),
        None, {"beginner": "beginner", "simple": "beginner", "full": "beginner",
               "on": "beginner", "experienced": "experienced", "expert": "experienced",
               "short": "experienced", "off": "experienced"},
        set_github_explain,
        "whether GitHub cards start with a plain explanation (beginner) or not (experienced)"),
    # Model auto-pick's override and its return time (2026-12-13). The values
    # are jarvis_limits rows (`[model_pick] pin` / `idle_minutes`).
    # The ONE model-pick setting (the owner's pick, 2026-12-19).
    ChoiceSetting(
        "model_pick_mode",
        ("model suggestions", "the model suggestions", "auto-pick", "auto pick",
         "model auto-pick", "model auto pick", "automatic model picking",
         "auto model switching", "automatic model switching", "model picking",
         "how atlas picks the model", "how atlas picks a model",
         "suggest the big model", "big model suggestions"),
        None, {"never": 0, "off": 0, "never ask": 0, "i pick": 0, "by hand": 0,
               "always ask": 1, "ask every time": 1, "ask me every time": 1,
               "suggest only": 2, "suggest": 2, "suggestions": 2, "on": 2,
               "pick by itself": 3, "by itself": 3, "auto": 3, "automatic": 3,
               "auto-pick": 3, "let atlas pick": 3},
        set_model_pick_mode,
        "how Atlas picks between the quick model and the big model: never ask or "
        "switch, always ask, suggest only (the starting choice), or pick by itself"),
    ChoiceSetting(
        "model_pick_pin",
        ("the auto-pick pin", "auto-pick's pin", "the model auto-pick pin",
         "which model auto-pick uses"),
        None, {"let atlas choose": 0, "atlas chooses": 0, "no pin": 0, "unpinned": 0,
               "the quick model": 9, "quick model": 9, "always the quick model": 9,
               "the 9b": 9, "9b": 9, "always the 9b": 9, "everyday": 9,
               "the big model": 26, "big model": 26, "always the big model": 26,
               "the 26b": 26, "26b": 26, "always the 26b": 26, "general": 26},
        set_model_pick_pin,
        "whether auto-pick chooses, or always uses the quick model (Everyday) or "
        "the big model (General)"),
    ChoiceSetting(
        "model_pick_idle",
        ("the auto-pick return time", "auto-pick's return time",
         "how long auto-pick keeps the big model"),
        None, {"the next quick request": 0, "next request": 0, "straight away": 0,
               "every time": 0, "5 minutes": 5, "five minutes": 5,
               "10 minutes": 10, "ten minutes": 10, "30 minutes": 30,
               "thirty minutes": 30, "an hour": 60, "1 hour": 60, "60 minutes": 60},
        set_model_pick_idle,
        "how long auto-pick keeps the big model before going back to the quick model"),
    ChoiceSetting(
        "model_pick_move_up",
        ("the auto-pick move-up rule", "auto-pick's move-up rule",
         "what moves auto-pick up", "when auto-pick moves up"),
        None, {"only clear multi-step tasks": 1, "only clear tasks": 1,
               "only clear ones": 1, "fewer tasks": 1, "less often": 1,
               "the usual": 2, "usual": 2, "the usual tasks": 2, "normal": 2,
               "more often": 3, "more tasks": 3, "longer writing too": 3},
        set_model_pick_move_up,
        "which requests are hard enough for auto-pick to move up to the big model"),
    ChoiceSetting(
        "mic_press",
        ("the mic button while atlas is busy", "the mic button while atlas is talking",
         "what the mic button does", "what the mic does while atlas is talking",
         "the microphone button while atlas is busy"),
        "voice", {"queue": "queue", "queue my message": "queue",
                  "queue it": "queue", "stop speaking and listen": "stop",
                  "stop and listen": "stop", "stop speaking": "stop",
                  "interrupt": "stop", "do nothing": "wait",
                  "do nothing until finished": "wait", "wait": "wait",
                  "wait until finished": "wait"},
        set_mic_press,
        describe="what the microphone button does while Atlas is thinking or speaking"),
    ChoiceSetting(
        "nudges_per_day",
        ("how often atlas suggests things", "atlas's own suggestions",
         "suggestions atlas makes on its own", "how often atlas nudges me",
         "atlas's nudges", "the nudges", "nudges", "suggestions"),
        "limits", {"no suggestions": 0, "none": 0, "off": 0, "never": 0,
                   "one a day": 1, "once a day": 1, "one": 1,
                   "up to three a day": 3, "a few": 3, "a few a day": 3,
                   "three": 3, "up to three": 3},
        set_nudges_per_day,
        "how many suggestions Atlas makes on its own in a day (none, one a day, "
        "or a few; your own reminders always go off)"),
    ChoiceSetting(
        "handoff_mode",
        ("the captcha hand-off", "the handoff", "the hand-off",
         "the hand-off when my phone does not answer", "handoff mode"),
        "handoff", {"stop early": "stop_early", "stop_early": "stop_early",
                    "quick": "stop_early",
                    "keep offering": "keep_offering",
                    "keep offering it": "keep_offering",
                    "keep_offering": "keep_offering",
                    "patient": "keep_offering",
                    "15 minutes": "keep_offering",
                    "fifteen minutes": "keep_offering"},
        set_handoff_mode,
        "how long the captcha hand-off stays on offer (stop early or 15 minutes)"),
    ChoiceSetting(
        "handoff_front",
        ("the captcha window", "the hand-off window", "the handoff window",
         "the captcha window in front"),
        "handoff-front", {"leave it where it is": "leave_in_place",
                          "leave it in place": "leave_in_place",
                          "leave_in_place": "leave_in_place",
                          "where it is": "leave_in_place",
                          "bring it to the front": "bring_to_front",
                          "bring to the front": "bring_to_front",
                          "bring_to_front": "bring_to_front",
                          "in front": "bring_to_front"},
        set_handoff_front,
        "whether a captcha brings its window to the front"),
    # --- the voice-check group (2026-12-02): the Settings -> Voice choices --
    ChoiceSetting(
        "voice_strictness",
        # No name here starts with "voice"/"the voice": the universal control
        # `voice` (speed, built-in voice) claims those words first.
        ("how strict the voice check is", "how strictly atlas checks my voice",
         "the strictness of my voice check"),
        "voice", {"very strict": "very_strict", "strict": "very_strict",
                  "balanced": "balanced"},
        set_voice_strictness,
        "how strictly Atlas checks your voice (very strict, or balanced; balanced asks one card)"),
    ChoiceSetting(
        "voice_private_answers",
        ("private answers by voice", "reading private answers aloud",
         "private answers aloud"),
        "voice", {"on screen": "private_on_screen", "only on screen": "private_on_screen",
                  "voice is enough": "voice_is_enough", "aloud": "voice_is_enough"},
        set_voice_privacy,
        "whether private answers are read aloud on a voice check alone (aloud asks one card)"),
    ChoiceSetting(
        "voice_memory_answers",
        ("what atlas remembers aloud", "remembered facts aloud",
         "memory answers by voice"),
        "voice", {"on screen": "memory_on_screen", "only on screen": "memory_on_screen",
                  "aloud": "memory_aloud", "read aloud": "memory_aloud"},
        set_voice_memory,
        "whether remembered facts are read aloud (aloud asks one card)"),
    ChoiceSetting(
        "voice_sensitive_memory_answers",
        ("sensitive remembered facts aloud", "sensitive memory answers by voice"),
        "voice", {"on screen": "sensitive_on_screen", "only on screen": "sensitive_on_screen",
                  "aloud": "sensitive_aloud", "read aloud": "sensitive_aloud"},
        set_voice_sensitive_memory,
        "whether sensitive remembered facts are read aloud (aloud asks one card)"),
    ChoiceSetting(
        "hands_free_voice_trust",
        ("how much hands-free voice is trusted", "hands-free voice trust",
         "hands free voice trust"),
        "voice", {"same as the talk button": "same_as_button",
                  "same as button": "same_as_button",
                  "button only": "button_only", "the button only": "button_only"},
        set_voice_hands_free,
        "whether a hands-free voice is trusted like the talk button (the same asks one card)"),
    ChoiceSetting(
        "hands_free_screen_answers",
        ("hands-free screen answers", "hands free screen answers",
         "reading the screen aloud by hands-free voice"),
        "voice", {"on screen": "screen_on_screen", "only on screen": "screen_on_screen",
                  "aloud": "screen_aloud", "read aloud": "screen_aloud"},
        set_voice_hands_free_screen,
        "whether what is on your screen may be read aloud after a hands-free voice (aloud asks one card)"),
    ChoiceSetting(
        "hands_free_live_start",
        ("how atlas live starts by voice", "hands-free live", "starting live by voice"),
        "voice", {"like hey jarvis": "live_like_hey_jarvis",
                  "like the wake word": "live_like_hey_jarvis",
                  "button start only": "live_button_start_only",
                  "button only": "live_button_start_only",
                  "trust fully": "live_trust_fully"},
        set_voice_hands_free_live,
        "how much a voice-started Live is trusted (looser choices ask one card)"),
    ChoiceSetting(
        "live_end_rule",
        ("when atlas live ends", "when live ends", "ending atlas live"),
        "voice", {"when app lock asks": "live_end_app_lock",
                  "app lock": "live_end_app_lock",
                  "when windows locks": "live_end_windows_lock",
                  "windows lock": "live_end_windows_lock"},
        set_voice_live_end,
        "when Atlas Live ends on the PC (only when Windows locks asks one card)"),
    ChoiceSetting(
        "live_phone_open_apps",
        ("where apps open from live on my phone", "where apps open in live",
         "where live opens apps", "opening apps from live on my phone"),
        "voice", {"phone": "phone", "on the phone": "phone", "on my phone": "phone",
                  "pc": "pc", "on the pc": "pc", "on my pc": "pc", "computer": "pc",
                  "on the computer": "pc"},
        set_live_phone_open_apps,
        "where \"open\" an app goes when you are in Live on your phone (the phone or the PC)"),
    ChoiceSetting(
        "wake_sensitivity",
        # Never "the wake phrase" or a bare "hey atlas": those already name the
        # phrase itself and the on/off switch.
        ("how easily hey atlas wakes", "the wake sensitivity",
         "hey atlas sensitivity", "the wake word sensitivity",
         "how sensitive hey atlas is"),
        "voice", {"more sensitive": "more_sensitive", "more_sensitive": "more_sensitive",
                  "normal": "normal",
                  "fewer false wakes": "fewer_false_wakes",
                  "fewer_false_wakes": "fewer_false_wakes",
                  "less sensitive": "fewer_false_wakes"},
        set_wake_sensitivity,
        "how easily Hey Atlas wakes (more sensitive asks one card)"),
    ChoiceSetting(
        "voice_id_model_choice",
        ("the model that recognizes my voice", "the recognition model", "which model recognizes my voice"),
        "voice", {"measured": "titanet", "titanet": "titanet",
                  "newer": "resnet221", "resnet221": "resnet221"},
        set_voice_id_model,
        "which model tells your voice from others (the newer, unmeasured one asks one card)"),
    ChoiceSetting(
        "voice_speed",
        ("the voice speed", "how fast atlas speaks", "atlas's speed",
         "the speed of the voice"),
        "voice", _voice_speed_choices, set_voice_speed,
        "how fast Atlas speaks (slower, normal, faster)"),
    ChoiceSetting(
        "voice_speaker",
        # THE OWNER'S OWN WORDS (2026-10-28): "change your voice to Ashby" is
        # the sentence he asked for. "your voice" and "his voice" are the two
        # the table did not have; "jarvis's voice" is added here as well so the
        # questions that name the setting ("what can I set jarvis's voice to?")
        # answer from this list too. All of them end at the SAME cardless,
        # PC-wide setter the Settings picker calls - no new route, no tier, no
        # card (see set_voice_speaker's own note).
        ("the built-in voice", "which voice atlas uses", "atlas's built-in voice",
         "the voice atlas speaks with", "the voice",
         "your voice", "his voice", "atlas's voice"),
        "voices", _voice_speaker_choices, set_voice_speaker,
        "which built-in voice Atlas speaks with"),
    ChoiceSetting(
        "voice_mine",
        ("the voice for my messages", "voice for my messages",
         "the voice that reads my messages", "my message voice",
         "the voice for reading my messages"),
        "voices", _my_voice_choices, set_my_voice,
        "which voice reads your own messages aloud (Same as Atlas until changed)"),
    ChoiceSetting(
        "personality",
        ("the personality", "the persona", "atlas's personality",
         "the character", "which personality"),
        "manner", _personality_choices, set_personality,
        "which of the ten personalities Atlas speaks in (no card)"),
    ChoiceSetting(
        "focus_preset",
        ("the focus preset", "atlas's preset", "the model preset",
         "which preset atlas uses"),
        "focus-presets", _preset_choices, set_focus_preset,
        "which focus preset Atlas runs (each apply raises its one card)"),
    ChoiceSetting(
        "face",
        ("the face", "your face", "atlas's face", "atlas face",
         "which face atlas wears", "the face atlas wears"),
        "appearance-card", _face_choices, set_face,
        "which face Atlas wears (the visual spec's own face names, no card)",
        when_empty=("This PC has no list of faces yet - the file "
                    "jarvis-visual-spec.json is not in the backend folder, so "
                    "I cannot name a face. Nothing was changed.")),
    # The Anti-Slop filter's mode (2026-10-28): filter as it writes, or audit
    # and list findings first. Cardless like its master switch. Its names and
    # its two options are the Settings half's own, word for word, because the
    # matrix check requires them equal; "anti-slop mode" without the leading
    # "the" is reached by the tolerant matcher. The options are a plain dict
    # rather than a table of extra aliases: two values exist, and the "set
    # <name> to <value>" grammar refuses anything else in words.
    ChoiceSetting(
        "antislop_mode",
        ("the anti-slop mode", "antislop mode"),
        "manner", {"during": "during", "after": "after"}, set_antislop_mode,
        "whether the Anti-Slop filter works as it writes (during) or audits "
        "first (after)"),
    # The typed answer's layout (2026-11-25, the owner's "if atlas has a long
    # response can it be put with bullet points", and "adjust it ... through
    # chat"): ONE row beside the manner/personality pair, its three choices and
    # its change sentence read from jarvis_answer_style.py itself. Cardless
    # either way - it changes only how a TYPED answer is laid out, never what
    # Atlas does, asks or remembers, and never a spoken answer.
    ChoiceSetting(
        "answer_style",
        ("the answer layout", "the answer style", "how answers are laid out",
         "the layout"),
        "manner", _answer_style_choices, set_answer_style,
        "how a typed answer is laid out (bullet points when it helps, always "
        "bullet points, or plain paragraphs)"),
    # The coaching dial (2026-12-12, jarvis_coaching.py): how hard Atlas nudges
    # about the owner's own habits and goals - off, gentle (the default, what
    # Atlas did before) or firm. Its labels and change sentence are that
    # module's own. Cardless either way.
    ChoiceSetting(
        "coaching_push",
        ("the push dial", "push dial", "coaching", "the coaching level",
         "coaching level", "how hard atlas pushes"),
        "coaching", _coaching_choices, set_coaching_push,
        "how hard Atlas nudges you about your habits and goals (off, gentle "
        "or firm)"),
    # THE FINGERPRINT ON SMALL APPROVALS (the owner's request of 2026-11-01).
    # One setting, two answers, and the SAME function the approval itself reads
    # (jarvis_owner_check.set_approvals_mode / approvals_mode) - so "ask me for
    # my fingerprint on everything again" changes the rule that actually asks,
    # not a second copy of it. "small" is the shipped default; see that
    # module's SMALL_ACTIONS for the exact list of cards it covers.
    ChoiceSetting(
        "small_approvals",
        ("the fingerprint for small approvals", "the fingerprint on small approvals",
         "the fingerprint for small things", "the fingerprint for small cards",
         "the fingerprint for small cards and approvals", "small approvals"),
        "security", dict(_SMALL_APPROVALS_CHOICES), set_small_approvals,
        "whether the small approvals (looking things up, lights and plugs, an "
        "email draft, tidying your inbox, GitHub labels, sending a file to your "
        "phone) ask for your fingerprint as well as the card's own yes",
    ),
    # THE TO-DO LIST'S DAY CARRY-OVER (the owner's choice of 2026-11-02: BOTH
    # ways, full daily rollover as the default). One setting, two answers, and
    # the SAME function the POST route and both apps' Settings switch call
    # (jarvis_schedule.set_todo_mode_here), so a sentence and a tap cannot
    # disagree. The names are the sentences he really says, and every one of
    # them keeps a word only this setting has ("to-do", "carry", "rollover"), so
    # "day" cannot swallow the idle-new row. `where` is the card this change
    # added to the desktop's Settings page; the phone draws the same two inside
    # its Limits row, which is where OpenPlace sends "open" for this id.
    # Live speed (2026-12-14, the owner's picks 2A and 5A). Rows of the limits
    # table with named choices; every name keeps "live" in it.
    ChoiceSetting(
        "live_speed",
        ("the live speed", "live speed", "the atlas live speed",
         "how fast live is", "the speed of live"),
        None, {"fastest": 1, "balanced": 2, "best answers": 3, "best": 3},
        set_live_speed,
        "how Live trades speed for answers: Fastest, Balanced (the default) or Best "
        "answers, which sets its pause and model at once"),
    ChoiceSetting(
        "live_finish_wait",
        ("how quickly live answers after i pause", "the live pause",
         "the live answer pause", "how quickly live answers"),
        None, {"quick": 900, "balanced": 1500, "patient": 2500},
        set_live_finish_wait,
        "how quickly Live answers after you pause: Quick, Balanced (today's 1.5 "
        "seconds) or Patient"),
    # ATLAS LIVE'S CLOUD AND SPEAK-UP OPTIONS (the owner's picks, 2026-12-19:
    # every choice a setting, the approval one also by chat; all four free
    # cloud routes). Every name keeps "live" and "cloud" or "speak up", so none
    # can swallow another row. Toward more cloud raises the one card.
    ChoiceSetting(
        "live_cloud_brain",
        ("the live cloud brain", "live's cloud brain", "the cloud brain in live",
         "where live thinks", "the live brain"),
        None, {"local": "local", "this pc": "local", "private": "local",
               "free": "free", "free cloud": "free", "free cloud brain": "free",
               "free plus paid": "free_plus_paid", "free plus cents": "free_plus_paid",
               "paid hard questions": "free_plus_paid"},
        set_live_cloud_brain,
        "where Atlas Live thinks: this PC only, a free cloud brain that gets only "
        "the words, or the free brain plus a few cents per hard question"),
    ChoiceSetting(
        "live_cloud_voice",
        ("the live cloud voice", "live's voice model", "the voice live uses",
         "gemini's free live voice", "the live voice model"),
        None, {"local": "local", "this pc": "local", "private": "local",
               "gemini": "gemini_free", "gemini free": "gemini_free",
               "gemini's free voice": "gemini_free"},
        set_live_cloud_voice,
        "who hears and answers in Atlas Live: this PC's voice, or Gemini's free "
        "Live voice, where Google may use and read what you say"),
    ChoiceSetting(
        "live_cloud_approval",
        ("the live cloud approval", "approving cloud help in live",
         "how live asks before the cloud", "the live cloud taps"),
        None, {"each time": "each_time", "every time": "each_time",
               "a tap every time": "each_time",
               "once per session": "once_per_session", "one tap per session": "once_per_session",
               "once a session": "once_per_session",
               "standing": "standing", "no tap": "standing", "never ask": "standing"},
        set_live_cloud_approval,
        "how a Live question is approved before it goes to the cloud: for now a "
        "tap every time"),
    ChoiceSetting(
        "live_speak_up",
        ("when atlas may speak up in live", "the live speak up setting",
         "live speaking up", "when live may speak up"),
        None, {"never": "never", "only when i finish": "never",
               "pauses": "pauses", "at my pauses": "pauses", "only at my pauses": "pauses",
               "urgent": "urgent", "mid-sentence": "urgent", "mid sentence": "urgent"},
        set_live_speak_up,
        "when Atlas may speak up on its own in Live: never, only at your pauses, "
        "or mid-sentence for something urgent"),
    ChoiceSetting(
        "live_cloud_tools",
        ("where live's tools run", "the live tools setting", "live's tools",
         "where live tools run", "tools in live"),
        None, {"on pc": "on_pc", "on this pc": "on_pc", "stay on pc": "on_pc",
               "tools stay on this pc": "on_pc", "local": "on_pc",
               "cloud asks": "cloud_asks", "cloud asks pc runs": "cloud_asks",
               "the cloud asks": "cloud_asks"},
        set_live_cloud_tools,
        "where Atlas's tools run while the free cloud brain answers Live: they stay "
        "on this PC, or the cloud asks and this PC runs the tool"),
    ChoiceSetting(
        "live_cloud_results",
        ("live's tool results", "the live tool results setting",
         "which tool results live sends", "live's cloud tool results"),
        None, {"private safe": "private_safe", "not private": "private_safe",
               "only results that aren't private": "private_safe",
               "only non-private results": "private_safe",
               "any result": "any_with_card", "any with a card": "any_with_card",
               "any result after a card": "any_with_card",
               "email and files": "any_with_card", "email and files too": "any_with_card"},
        set_live_cloud_results,
        "which tool results may go to Live's free cloud brain when the cloud asks "
        "and this PC runs the tool: only results that aren't private, or email "
        "and files too, each after a card showing exactly what leaves"),
    ChoiceSetting(
        "live_slow_answers",
        ("slow live answers", "the slow live answers setting", "slow answers in live",
         "when a slow live answer moves to the background", "live errands for slow answers"),
        None, {"ask": "ask", "ask me": "ask", "ask first": "ask",
               "ask me if an answer is slow": "ask",
               "said": "said", "only when i say": "said", "only when i say so": "said",
               "only when i say in the background": "said", "never on its own": "said",
               "hand off": "hand_off", "hand it off": "hand_off",
               "on their own": "hand_off", "automatically": "hand_off",
               "move them to the background": "hand_off"},
        set_live_slow_answers,
        "what Atlas does when a Live answer is slow: ask you first, move it to the "
        "background on its own, or only when you say \"in the background\""),
    ChoiceSetting(
        "todo_carryover",
        ("the to-do carry-over", "the todo carry-over", "the to-do list carry-over",
         "the to-do list carryover", "how the to-do list carries over",
         "the to-do list mode", "the to-do mode", "the todo list mode"),
        "todo-carryover", dict(_TODO_CARRYOVER_CHOICES), set_todo_carryover,
        "whether yesterday's unfinished items join today's to-do list with a tag "
        "saying how old they are (daily rollover, the default) or each day keeps "
        "its own list",
    ),
    # THE ANSWER BUTTONS' EIGHT CHOICES (2026-12-14, jarvis_answer_buttons.py):
    # one row each, every name keeping a word only these rows have ("answer
    # button", "answer choice", "something else"), so "the layout" stays the
    # typed answer's own row. Cardless; the setter is the module's handle_set.
    ChoiceSetting(
        "answer_buttons_show",
        ("the answer buttons", "answer buttons", "the buttons in answers",
         "the tap to answer buttons"),
        "manner", _answer_buttons_choices("show"), set_answer_buttons_show,
        "whether Atlas's answers show buttons to tap when it asks you to choose"),
    ChoiceSetting(
        "answer_buttons_count",
        ("the number of answer choices", "how many answer choices",
         "the answer choice count", "how many options atlas offers"),
        "manner", _answer_buttons_choices("count"), set_answer_buttons_count,
        "how many options Atlas usually offers when it asks you to choose (auto, 2 to 5)"),
    ChoiceSetting(
        "answer_buttons_detail",
        ("the answer choice detail", "how much each answer choice says",
         "the detail in answer choices"),
        "manner", _answer_buttons_choices("detail"), set_answer_buttons_detail,
        "how much each option says: just names, one short line, or pros and cons"),
    ChoiceSetting(
        "answer_buttons_pick",
        ("the answer choice pick", "atlas's pick in answer choices",
         "the recommended answer choice"),
        "manner", _answer_buttons_choices("pick"), set_answer_buttons_pick,
        "whether Atlas puts its own pick first and marks it recommended"),
    ChoiceSetting(
        "answer_buttons_often",
        ("how often atlas offers choices", "how often atlas offers answer choices",
         "the answer choice frequency"),
        "manner", _answer_buttons_choices("often"), set_answer_buttons_often,
        "how readily Atlas offers you choices to tap"),
    ChoiceSetting(
        "answer_buttons_other",
        ("the something else button", "the type my own answer button"),
        "manner", _answer_buttons_choices("other"), set_answer_buttons_other,
        "whether answer buttons include \"Something else\", which opens typing"),
    ChoiceSetting(
        "answer_buttons_kinds",
        ("which questions get answer buttons", "the answer button kinds"),
        "manner", _answer_buttons_choices("kinds"), set_answer_buttons_kinds,
        "whether yes-or-no questions and number sliders get buttons too, or only lists"),
    ChoiceSetting(
        "answer_buttons_layout",
        ("the answer button arrangement", "how answer buttons are arranged"),
        "manner", _answer_buttons_choices("layout"), set_answer_buttons_layout,
        "whether answer buttons sit side by side or one under another"),
    # HOW OFTEN THE CHECK-IN LIST IS LOOKED AT (2026-12-12). At once both ways:
    # it changes how often, never what is read. The same call as the route.
    ChoiceSetting(
        "checkin_every",
        ("how often my check-in list runs", "how often the check-in list runs",
         "the check-in list interval", "the check-in interval",
         "how often atlas checks in", "the check-in list timing"),
        "notifications", dict(_CHECKIN_EVERY_CHOICES), set_checkin_every,
        "how often Atlas looks at your check-in list (every hour up to once a day)",
    ),
    # THE QUIET CHAT TOOLS (2026-12-26): each one off or on by asking.
    ChoiceSetting(
        "answer_buttons_again",
        ("the try again buttons", "try again buttons",
         "the shorter and simpler buttons"),
        "manner", _answer_buttons_choices("again"), set_answer_buttons_again,
        "whether an answer's menu offers Try again, Shorter, Simpler and More detail"),
    ChoiceSetting(
        "answer_buttons_follow",
        ("the follow up buttons", "follow up buttons", "follow-up buttons"),
        "manner", _answer_buttons_choices("follow"), set_answer_buttons_follow,
        "whether the newest answer also shows those follow-up buttons under it"),
    ChoiceSetting(
        "answer_buttons_reply",
        ("the edit and reply buttons", "edit and reply buttons",
         "the reply and edit buttons"),
        "manner", _answer_buttons_choices("reply"), set_answer_buttons_reply,
        "whether messages show Edit and Reply buttons"),
    ChoiceSetting(
        "answer_buttons_side",
        ("the side chat button", "side chat button", "side chats from an answer"),
        "manner", _answer_buttons_choices("side"), set_answer_buttons_side,
        "whether an answer's menu offers Side chat from here"),
    # HOW MUCH OF A CHAT IS READ AGAIN (2026-12-13, the owner's "bigger chat
    # history"). The row lives in jarvis_limits (both apps' Limits screens draw
    # it); this gives chat and Atlas Live the same door. Every name keeps
    # "earlier questions" or "re-read" in it, so "chat history" stays the
    # switch that decides whether chats are KEPT at all.
    ChoiceSetting(
        "chat_history_exchanges",
        ("earlier questions", "the earlier questions",
         "earlier questions atlas re-reads", "earlier questions atlas re-reads",
         "how many earlier questions atlas re-reads",
         "how many earlier questions atlas re-reads",
         "how much of the chat atlas re-reads", "how much of a chat atlas re-reads",
         "how much of the chat atlas re-reads"),
        "limits", dict(_HISTORY_CHOICES), set_history_exchanges,
        "how many of a chat's earlier questions, with their answers, go with each "
        "new one (10, 20, 30, 40 or 60; the oldest still drop out when they do "
        "not fit the model)",
    ),
    # Hands off (2026-12-19): what happens after the owner takes over.
    ChoiceSetting(
        "hands_off_after",
        ("what happens after i take over", "after i take over",
         "hands off after a takeover", "after a takeover"),
        "hands-off", {"ask me first": "ask", "ask first": "ask", "ask": "ask",
                      "wait for me": "ask",
                      "carry on by itself": "resume", "carry on": "resume",
                      "resume": "resume", "carry on when i stop": "resume"},
        set_hands_off_after,
        "what Atlas does after you take over a job in another program (ask you "
        "first, or carry on by itself once you stop)",
    ),
    # 2026-12-13: the one total cap on what a turn recalls - the About card,
    # pinned facts and found facts together. A jarvis_limits row, like the
    # chat history above.
    ChoiceSetting(
        "memory_total_chars",
        ("remembered text", "the remembered text",
         "most remembered text", "the most remembered text",
         "most remembered text in one question",
         "the most remembered text in one question",
         "how much memory atlas uses", "how much memory atlas uses"),
        "limits", dict(_RECALL_CHOICES), set_recall_total,
        "the most remembered text one question carries, in characters: the "
        "About card, pinned facts and found facts together (2000, 4000, 6000, "
        "8000 or 12000)",
    ),
    # The update's one choice (2026-12-24). Cardless either way: a failed SAFETY
    # check is always undone, whatever this says.
    ChoiceSetting(
        "update_check_failure",
        ("what happens when an update check fails", "when an update check fails",
         "failed update checks", "the failed update check setting"),
        "updates", {"keep": "warn", "keep and warn": "warn", "warn": "warn",
                    "warn me": "warn", "undo": "undo", "undo the update": "undo",
                    "roll back": "undo", "rollback": "undo"},
        set_update_check_failure,
        "what happens when an extra check fails after an update: keep it and warn "
        "(the starting choice), or undo the update"),
)


def find_choice_setting(words: str):
    """The ChoiceSetting `words` names exactly, or None (never a guess)."""
    bare = _bare(words)
    for setting in CHOICE_SETTINGS:
        if any(bare == _bare(name) for name in setting.names):
            return setting
    return None


def find_choice_setting_words(words: str):
    """The ONE named-choice setting `words` names in the MODEL's own wording.

    The same two rules `find_bool_setting_words` uses, and for the same reason
    (2026-10-13): filler and case are ignored, because a model restates a
    setting in its own words; then the request must CONTAIN a whole name, in
    one direction only, so the request is more specific than the name rather
    than the other way round. An ambiguous answer is refused, never guessed:
    changing a setting the owner did not name is the one failure this must not
    have. `None` means "no single choice setting is named"."""
    text = _setting_words(words)
    if not text:
        return None
    exact: dict = {}
    for setting in CHOICE_SETTINGS:
        for name in setting.names:
            exact.setdefault(_setting_words(name), set()).add(setting.key)
    if text in exact:
        return _one_choice(exact[text])
    if len(text.split()) < 2:
        return None
    theirs = set(text.split())
    found: set = set()
    matched: list = []
    for setting in CHOICE_SETTINGS:
        for name in setting.names:
            mine = set(_setting_words(name).split())
            if mine and mine <= theirs:
                found.add(setting.key)
                matched.append(frozenset(mine))
                break
    # A LIVE ROW'S LONGER NAME WINS HERE TOO (2026-12-12). "the voice on the
    # graphics card" CONTAINS the voice choice's one-word name "voice", so it
    # read as a voice to pick - but every word of a Live row's whole name was
    # said. When some number-table name holds every matched choice name and
    # more, the choice steps aside and the caller goes on to the number table.
    if matched and _number_name_outranks(theirs, matched):
        return None
    return _one_choice(found)


def _number_name_outranks(theirs: set, matched: list) -> bool:
    """True when a NUMBER_SETTINGS name inside `theirs` strictly contains every
    name in `matched` - the request named that longer row, not the shorter."""
    for setting in NUMBER_SETTINGS:
        for name in setting.names:
            mine = frozenset(_setting_words(name).split())
            if mine and mine <= theirs and all(m < mine for m in matched):
                return True
    return False


def _one_choice(keys) -> Optional["ChoiceSetting"]:
    """The single ChoiceSetting `keys` names, or None when that is not exactly
    one - the same refusal `_one_setting` makes for the switches."""
    if len(keys) != 1:
        return None
    key = next(iter(keys))
    return next((c for c in CHOICE_SETTINGS if c.key == key), None)


def choice_from_words(setting: ChoiceSetting, words: str):
    """The value `words` names in this setting's own list, or None."""
    return setting.options().get(_choice_key(words))


# --------------------------------------------------------------------------
#   The closed (control, field) vocabulary for the ONE generic grammar
#   (Gemini ruling Q3, 2026-10-22): "set <control> <field> to <value>" /
#   "change ...". A pair here maps to the SAME ChoiceSetting (and therefore the
#   same existing setter, card, tier and PC-only gate) the Settings control
#   calls. There is no second mutation path: the handler stores nothing but
#   calls ChoiceSetting.set.
#
#   The grammar is CLOSED-WORLD: a control or field not in this table falls
#   through exactly as before; a control that is named with a missing or
#   ambiguous field, or a value not in its list, is answered deterministically
#   (list the fields / the valid values / the current values) and is NEVER
#   handed to the model.
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class ControlField:
    """One field of one multi-field control (a name for an existing choice)."""

    field: str          # the word the owner says for the field
    setting: ChoiceSetting
    aliases: tuple = ()


def _choice(key: str) -> ChoiceSetting:
    for choice in CHOICE_SETTINGS:
        if choice.key == key:
            return choice
    raise KeyError(key)


#: control -> its field rows, in the order the clarifying question lists them.
CONTROL_FIELDS: dict = {
    "voice": (
        ControlField("speed", _choice("voice_speed"),
                     ("speed", "speaking speed", "how fast", "pace")),
        ControlField("voice", _choice("voice_speaker"),
                     ("voice", "speaker", "built in voice", "built-in voice",
                      "which voice")),
    ),
    "captcha hand off": (
        ControlField("mode", _choice("handoff_mode"),
                     ("mode", "how long", "offer", "when")),
        ControlField("window", _choice("handoff_front"),
                     ("window", "front", "position")),
    ),
    "focus preset": (
        ControlField("preset", _choice("focus_preset"), ("preset",)),
    ),
    "face": (
        # One field, named the same as the control: "change your face to
        # Spiral" says the field by saying the face, so the clarifying question
        # can only ever be about the value.
        ControlField("face", _choice("face"),
                     ("face", "look", "character", "which face")),
    ),
}

#: The words a person may say for each control, longest first at match time.
#:
#: THE BUILT-IN VOICE'S NATURAL WORDS ARE NOT HERE, ON PURPOSE (2026-10-28).
#: "your voice" and "his voice" live in CHOICE_SETTINGS' voice_speaker `names`
#: instead. This table is the MULTI-FIELD control one, and a value it cannot
#: place answers with the FIELD names ("Its fields are: speed; voice"), while
#: the named-choice table answers with the REAL voice names - which is what
#: "change your voice to Ashby" must say when the name is wrong. Both end at
#: the same setter, so nothing about the change itself differs. "the voice" and
#: "jarvis's voice" stay here for the sentences that name no field.
CONTROL_NAMES = {
    "voice": ("the voice", "atlas's voice", "atlas voice", "voice"),
    "captcha hand off": ("the captcha hand-off", "the captcha handoff",
                         "the hand-off", "the handoff", "the captcha",
                         "captcha hand-off", "captcha handoff", "hand-off", "handoff"),
    "focus preset": ("the focus preset", "focus preset", "the model preset"),
    "face": ("which face atlas wears", "the face atlas wears", "your face",
             "atlas's face", "atlas face", "the face", "face"),
}


def _norm_control(words: str) -> str:
    cleaned = " ".join(re.sub(r"[^a-z0-9]+", " ", str(words or "").lower()).split())
    return _LEAD_ARTICLE.sub("", cleaned)


#: Built once, longest alias first, so "captcha hand-off" wins over "captcha".
_CONTROL_ALIASES = sorted(
    ((_norm_control(alias), control)
     for control, aliases in CONTROL_NAMES.items() for alias in aliases),
    key=lambda pair: len(pair[0]), reverse=True)


def find_control(words: str):
    """`(control, remainder)` when `words` starts with a real control name.

    The alias must be a whole word prefix ("voice" in "voice speed ..." yes,
    "voicemail ..." no), and the longest alias wins. None when no control is
    named - the caller then falls through exactly as before."""
    text = _norm_control(words)
    # "the voice for my messages" is its own setting (voice_mine), not a field
    # of Atlas's voice: let the named-choice rows answer it.
    if "message" in text and "voice" in text:
        return None
    for alias, control in _CONTROL_ALIASES:
        if text == alias:
            return control, ""
        if text.startswith(alias + " "):
            return control, text[len(alias):].strip()
    return None


def fields_for_control(control: str) -> tuple:
    return CONTROL_FIELDS.get(control, ())


def find_field(control: str, words: str):
    """`(ControlField, remainder)` when `words` starts with one of its fields."""
    text = _norm_control(words)
    for row in fields_for_control(control):
        names = sorted({_norm_control(row.field),
                        *(_norm_control(a) for a in row.aliases)},
                       key=len, reverse=True)
        for name in names:
            if not name:
                continue
            if text == name:
                return row, ""
            if text.startswith(name + " "):
                return row, text[len(name):].strip()
    return None


def resolve_control_sentence(control_words: str, value_words: str = None) -> dict:
    """Everything the generic handler needs to answer one sentence.

    `control_words` is the part before "to" ("voice speed", "the captcha
    hand-off", "voice"); `value_words` is the part after it, or None when the
    owner only said "adjust the voice".

    Returns one of:
      {"kind": "set",  "control", "field", "key", "value", "setting"}
      {"kind": "ask",  "control"}            - field/value missing or ambiguous
      {"kind": "bad",  "control", "field"}    - the value is wrong FOR THAT
                                                FIELD: a named field's value
                                                that is not in its list, or -
                                                when the control has exactly
                                                one field (2026-10-26) - a
                                                value that one field does not
                                                have. Answered with the field's
                                                real values, never its name.
      {"kind": "invalid", "control", "value"} - the control has SEVERAL fields
                                                and the value matches none of
                                                them
      {"kind": "none"}                       - no control in the closed table
    Never guesses: two matching fields is "ask"; no field matches and the
    control has more than one field is "invalid"; one field whose value the
    sentence does not name is "bad", so the answer can list the values to say
    instead of the field names (which told the owner nothing)."""
    found = find_control(control_words)
    if found is None:
        return {"kind": "none"}
    control, rest = found
    row = None
    if rest:
        by_field = find_field(control, rest)
        if by_field is not None:
            row, leftover = by_field
            if leftover and value_words is None:
                # "voice speed faster" with no "to": treat the leftover as the
                # value, exactly as the generic handler does with a "to" tail.
                value_words = leftover
    if value_words is None:
        return {"kind": "ask", "control": control}
    if row is not None:
        value = choice_from_words(row.setting, value_words)
        if value is None:
            return {"kind": "bad", "control": control, "field": row.field}
        return {"kind": "set", "control": control, "field": row.field,
                "key": row.setting.key, "value": value, "setting": row.setting}
    hits = []
    for candidate in fields_for_control(control):
        value = choice_from_words(candidate.setting, value_words)
        if value is not None:
            hits.append((candidate, value))
    if len(hits) == 1:
        candidate, value = hits[0]
        return {"kind": "set", "control": control, "field": candidate.field,
                "key": candidate.setting.key, "value": value,
                "setting": candidate.setting}
    if not hits:
        # A control with EXACTLY ONE field and a value that is not in that
        # field's list is a bad VALUE, not a missing field (2026-10-26). It used
        # to answer "its fields are: preset", which tells the owner nothing
        # about what to say; `control_bad_words` lists the real values instead.
        rows = fields_for_control(control)
        if len(rows) == 1:
            return {"kind": "bad", "control": control, "field": rows[0].field,
                    "value": value_words}
        return {"kind": "invalid", "control": control, "value": value_words}
    return {"kind": "ask", "control": control}


def control_current_words(setting: ChoiceSetting) -> str:
    """The current value in plain words, or "I could not read it" - never a
    guess. Used by the clarifying question the ruling asks for.

    ALL TEN CHOICES, ONE READER (2026-11-03, M5). This used to know six of the
    ten by hand and answer "unknown" for `personality`, `antislop_mode`,
    `small_approvals` and `todo_carryover`, so the clarifying question said
    "(currently unknown)" for four settings that all have a readable source. It
    now asks the row itself (`ChoiceSetting.now`), so a choice added to
    `CHOICE_SETTINGS` is readable with no edit here - and the words it answers
    with are always the row's own option words, the ones the owner may say
    back."""
    try:
        here = setting.now()
    except Exception:                       # noqa: BLE001 - said as unknown
        here = None
    return str(here) if here else "I could not read it"


def _no_choices_words(setting: ChoiceSetting) -> str:
    """Said when this PC has no choices for a setting at all.

    THE FACE IS THE ONE REAL CASE, and the only setting with its own sentence:
    its list is the owner's `jarvis-visual-spec.json`, read from beside the
    server (see `_face_choices`), so a PC without that file has nothing to
    offer and must say which file would supply them. The generic alternative
    printed "Say one of: ." - measured 2026-10-27 through "set the face to red
    panda" on a backend with no spec in it, which is worse than no answer."""
    if setting.when_empty:
        return setting.when_empty
    name = setting.names[0] if setting.names else setting.key
    return (f"{name} has no choices on this PC yet, so there is nothing to "
            f"set it to.")


def control_ask_words(control: str) -> str:
    """The deterministic clarifying question: valid fields + current values."""
    parts = []
    for row in fields_for_control(control):
        parts.append(f"{row.field} (currently {control_current_words(row.setting)})")
    listed = "; ".join(parts) if parts else "no fields"
    name = control
    return (f"Which part of {name} would you like to change? You can set: "
            f"{listed}.")


def control_bad_words(control: str, field: str) -> str:
    row = next((r for r in fields_for_control(control) if r.field == field), None)
    if row is None:
        return f"I do not have a field called {field} for {control}."
    options = sorted(row.setting.options().keys())
    if not options:
        return _no_choices_words(row.setting)
    return (f"That is not one of the values for {control}'s {field}. "
            f"Say one of: {', '.join(options)}.")


def control_invalid_words(control: str, words: str) -> str:
    rows = fields_for_control(control)
    if not rows:
        return f"I do not have fields for {control}."
    if len(rows) == 1:
        # One field means there is nothing to clarify: naming it back at the
        # owner ("Its fields are: face") is not an answer. The values are.
        options = sorted(rows[0].setting.options().keys())
        if options:
            return (f"I did not recognise \"{words}\" as a value for {control}. "
                    f"Say one of: {', '.join(options)}.")
        return _no_choices_words(rows[0].setting)
    fields = "; ".join(r.field for r in rows)
    return (f"I did not recognise \"{words}\" as a value for {control}. "
            f"Its fields are: {fields}.")


# --------------------------------------------------------------------------
#   The data removal mode dial (2026-11-26, PR 1 of 3)
# --------------------------------------------------------------------------
#
# THE OWNER'S ASK (2026-11-26): the personal-data removal tool has three modes -
# `local` (the default), `optery_api` and `hybrid` - and "the mode dial must be
# changeable". This is that row: the words a person types, the three values, and
# the ONE function behind them.
#
# WHY IT IS NOT ONE OF THE COUNTED TABLES. `BOOL_SETTINGS`, `CHOICE_SETTINGS`
# and `NUMBER_SETTINGS` are the rows both Settings screens draw, and every one
# of them is a cardless change: a choice is read back by `current_value` and
# undone by setting it to the other value. This row is neither. Two of its
# three values send the owner's name, address, phone number and email address
# to Optery's cloud, so they MUST raise a consent card and MUST be able to come
# back as "waiting" - and a Settings screen only exists for this tool from PR 2
# onwards. Putting it in CHOICE_SETTINGS would either make the card illegal or
# make the screen claim a switch it cannot draw yet, so it is its own small
# table with the SAME contract shape (`set(value, *, peer, local) -> Outcome`)
# and the SAME `_say()` reading of whatever the module returns.
#
# NO SECOND MUTATION PATH. `set_data_removal_mode` calls
# `jarvis_privacy_removal.set_mode()`, which is the only writer of
# `privacy-removal.json`. When PR 2 adds the Settings switch it calls this same
# setter, exactly as every other row on this page calls the function its own
# screen already called.


@dataclass(frozen=True)
class ModeSetting:
    """One setting whose values are modes rather than an on/off or a pick.

    The `set` callable has the same signature every other row's does -
    `(value, *, peer=None, local=None) -> Outcome` - so a caller that already
    knows how to adjust a setting needs no special case for this one.
    """

    key: str
    #: What a person may call the dial. Exact aliases; `jarvis_quick.py`'s
    #: sentence is matched against these, never against a guess.
    names: tuple
    #: The accepted values, in the order an answer lists them.
    modes: tuple
    #: Calls the module's own setter; (value, *, peer, local) -> Outcome.
    set: Callable[..., Outcome] = field(repr=False)
    #: What the dial decides, in one line, for the "what is this?" answer.
    what: str = ""


def set_data_removal_mode(value, *, peer=None, local=None) -> Outcome:
    """Change the personal-data removal mode through the module's ONE setter.

    `local` applies at once and raises no card. `optery_api` and `hybrid` raise
    the cloud-PII consent card and come back as `waiting`; a denial, a timeout
    or a withdrawal leaves the mode exactly as it was, and the words are the
    module's own - this file never invents a sentence about consent.
    """
    try:
        import jarvis_privacy_removal as PR
    except Exception:                       # noqa: BLE001 - an older PC
        return _missing("the data removal tool")
    try:
        code, body = PR.set_mode(value, peer=peer, local=local)
    except Exception as exc:                # noqa: BLE001 - said, never swallowed
        return Outcome(False, "The data removal mode could not be changed "
                              f"({type(exc).__name__}), so nothing was changed.")
    return _say(code, body)


MODE_SETTINGS: tuple = (
    ModeSetting(
        "data_removal",
        ("the data removal mode", "the data removal tool", "data removal",
         "the personal data removal mode", "the personal info removal mode",
         "the privacy removal mode", "the removal mode"),
        ("local", "optery_api", "hybrid"),
        set_data_removal_mode,
        "where the removal requests are made: on this PC only (local, the "
        "default), through Optery's paid cloud API, or both (hybrid). Only local "
        "keeps your details on this PC, so the other two raise a consent card.",
    ),
)


def find_mode_setting(words: str) -> Optional["ModeSetting"]:
    """The mode dial `words` names exactly, or None - never a fuzzy guess."""
    bare = _bare(words)
    if not bare:
        return None
    for setting in MODE_SETTINGS:
        if bare == _bare(setting.key.replace("_", " ")):
            return setting
        if any(bare == _bare(name) for name in setting.names):
            return setting
    return None


#: The owner's two Settings-only exceptions (ruling Q3.3, 2026-10-22): typing
#: a change to them is refused in plain words with the Settings pointer - never
#: handed to the model, never a card.
SETTINGS_ONLY = {
    "accounts": ("That is Settings-only, by your decision: Accounts and API "
                 "keys are never typed or spoken. Open Settings, Accounts on "
                 "the PC."),
    "restore": ("Restore backup is Settings-only, by your decision: it "
                "replaces memory, chat history, settings and notes. Open "
                "Settings, Backups on the PC."),
}


def settings_only_words(which: str) -> str:
    return SETTINGS_ONLY.get(str(which or ""), SETTINGS_ONLY["accounts"])


def choice_bad_words(setting: ChoiceSetting) -> str:
    """The honest answer when the value is not one this setting has."""
    options = setting.option_words()
    if not options:
        return _no_choices_words(setting)
    return (f"That is not one of the choices for "
            f"{setting.names[0] if setting.names else setting.key}. "
            f"Say one of: {options}.")


def choice_not_made_words(setting: ChoiceSetting, words: str) -> str:
    """The answer when `words` names an Atlas-made blend this PC has not made.

    The 2026-10-29 phone field test (REPORT.md B3): typing "change your voice
    to Ashby" answered with the generic "That is not one of the choices for the
    built-in voice. Say one of: <22 labels>." - which never said Ashby exists -
    while the Voices screen said "Ashby and Clara, two voices made for Atlas,
    are not made yet. To make them, run the one line under \"Make Ashby and
    Clara\"..." (`jarvis_kokoro.BLENDS_TO_MAKE`, the picker's own note). A blend
    the pack does not offer is not an UNKNOWN voice: it is a known voice that is
    absent, and the answer must say that, in the same words the picker shows.

    Empty string for every other case, so the caller keeps the generic refusal.
    Reads `jarvis_kokoro` only for the names - nothing about a voice is typed
    twice here, and a blend this PC really offers is never this answer's case.
    """
    if getattr(setting, "key", "") != "voice_speaker":
        return ""
    said = _choice_key(words)
    if not said:
        return ""
    try:
        import jarvis_kokoro as K
    except Exception:                        # noqa: BLE001 - no pack, no claim
        return ""
    try:
        offered = setting.options()
    except Exception:                        # noqa: BLE001 - say the generic words
        return ""
    for pid, row in K.MIX.items():
        if pid in offered:
            continue                          # this PC really has it - not absent
        names = {_choice_key(str(row.get("name") or "")),
                 _choice_key(str(row.get("label") or ""))}
        if said in names:
            return K.BLENDS_TO_MAKE
    return ""


# --------------------------------------------------------------------------
#   "What is its value RIGHT NOW?" - the fourth fact (2026-11-03, M3/M5/M6)
# --------------------------------------------------------------------------
#
# THE GAP THIS CLOSES. `explain_setting_words` gave the owner the real Settings
# place and one real phrase, and stopped there: the "where do I change it?"
# answer never said what the setting IS at the moment, which is one of the four
# facts he asked for ("what it is, where it lives, its current value, and the
# exact phrase"). Bools got a value elsewhere (`jarvis_feature_guide.state`),
# but the generic answer did not, and no choice or number row had a reader at
# all - `control_current_words` knew six of the ten choices by hand.
#
# THE SHAPE. ONE reader per row: `ChoiceSetting.now` / `NumberSetting.now`
# above, and `jarvis_feature_guide.STATE_READERS` for the 35 bools (the table
# that already answers "is it on?" and that `test_feature_guide.py` keeps in
# step with BOOL_SETTINGS). `current_value` is the one entry point the answer
# builders use, so there is no second read path.
#
# NEVER A DEFAULT DRESSED UP AS THE VALUE. `None` is the answer whenever the
# module that owns the setting is missing or will not answer, and the sentence
# then says `UNREADABLE_VALUE_WORDS` - fixed words, no guess. A reader's own
# normalisation (a damaged hand-edited file read through the module's own
# "this is the default I would use" rule) is NOT this case: that is the value
# the product itself acts on, and saying otherwise would be the second lie.

#: The exact sentence when a setting's value cannot be read on this PC. ONE
#: constant, used by every kind, so the promise cannot be worded three ways.
#: The plan's §4 wording, word for word.
UNREADABLE_VALUE_WORDS = ("I could not read its current value on this PC, so I "
                          "will not guess.")


def _option_words(setting: "ChoiceSetting", value) -> Optional[str]:
    """The row's OWN word for `value` - the first key of its own list that maps
    to it - or None when the list has no such value.

    Never a new label: the words an answer prints are the words the owner may
    say back (`choice_from_words` accepts them), so the value he hears and the
    value he says can never be two different vocabularies."""
    try:
        for words, val in setting.options().items():
            if val == value:
                return str(words)
    except Exception:                       # noqa: BLE001 - None is the answer
        return None
    return None


#: The ten voice-check choices (2026-12-02) -> the key `jarvis_voice` stores
#: each under. Read back through `jarvis_voice.settings()`, the same reader the
#: Settings -> Voice page draws from.
_VOICE_MODE_KEYS = {
    "voice_strictness": "strictness", "voice_private_answers": "privacy",
    "voice_memory_answers": "memory",
    "voice_sensitive_memory_answers": "sensitive_memory",
    "hands_free_voice_trust": "hands_free",
    "hands_free_screen_answers": "hands_free_screen",
    "hands_free_live_start": "hands_free_live", "live_end_rule": "live_end",
    "voice_id_model_choice": "voice_id_model",
}


def _choice_now(setting: "ChoiceSetting") -> Optional[str]:
    """One ChoiceSetting's value, from the module that owns it, or None.

    Each branch is that module's own public reader. Nothing is stored here and
    nothing is defaulted here: a module that is missing, a read that raises, or
    a reader that answers nothing all give None, which the caller turns into
    the fixed honest sentence."""
    key = str(getattr(setting, "key", "") or "")
    try:
        if key in _LIMIT_CHOICE_KEYS:
            # The limits table's own reader; "custom" is a real answer (the
            # rows hold a value none of the choices sets), not a missing one.
            import jarvis_limits as JL
            row = JL.find(_LIMIT_CHOICE_KEYS[key])
            value = JL.value_of(row) if row is not None else None
            if value is None:
                return None
            return _option_words(setting, value) or "custom"
        if key == "nudges_per_day":
            import jarvis_backoff as BO
            return _option_words(setting, BO.daily_cap())
        if key == "chat_history_exchanges":
            import jarvis_limits as JL
            row = JL.find(HISTORY_LIMIT_KEY)
            return None if row is None else _option_words(setting, int(JL.value_of(row)))
        if key == "memory_total_chars":
            import jarvis_limits as JL
            row = JL.find(RECALL_LIMIT_KEY)
            return None if row is None else _option_words(setting, int(JL.value_of(row)))
        if key in ("model_pick_mode", "model_pick_pin", "model_pick_idle",
                   "model_pick_move_up"):
            import jarvis_limits as LIM
            row = LIM.find({"model_pick_mode": "model_pick_mode",
                            "model_pick_pin": "model_pick_pin",
                            "model_pick_idle": "model_pick_idle_minutes",
                            "model_pick_move_up": "model_pick_move_up"}[key])
            # The row's OWN word (`_option_words`), never the Limits
            # sentence: the word he hears is the word he may say back, and
            # "undo" resolves it through `choice_from_words`.
            return None if row is None else _option_words(setting, LIM.value_of(row))
        if key.startswith("reading_"):
            import jarvis_reading_log as RL
            return _option_words(setting, RL.load()[key[len("reading_"):]])
        if key == "mic_press":
            import jarvis_mic_press as MP
            return _option_words(setting, MP.mode())
        if key == "handoff_mode":
            import jarvis_handoff_mode as HM
            mode = str((HM.view() or {}).get("mode") or "")
            return _option_words(setting, mode) if mode else None
        if key in _LIVE_CLOUD_KEYS:
            import jarvis_live_cloud as LC
            return _option_words(setting, LC.setting(_LIVE_CLOUD_KEYS[key]))
        if key == "live_phone_open_apps":
            import jarvis_live as L
            return _option_words(setting, L.open_apps_on())
        if key == "hands_off_after":
            import jarvis_hands_off as HO
            return _option_words(setting, HO.after())

        if key == "checkin_every":
            import jarvis_checkin_list as CL
            return _option_words(setting, str(CL.load()["every_hours"]))
        if key == "handoff_front":
            import jarvis_handoff_front as HF
            mode = str((HF.view() or {}).get("mode") or "")
            return _option_words(setting, mode) if mode else None
        if key == "wake_sensitivity":
            # The wake module's own reader; "custom" (a hand-set threshold in
            # the TOML) is no choice on the list, so it reads as None.
            import jarvis_wakeword as WW
            val = str(WW.sensitivity() or "")
            return _option_words(setting, val) if val else None
        if key in _VOICE_MODE_KEYS:
            import jarvis_voice as V
            val = str((V.settings() or {}).get(_VOICE_MODE_KEYS[key]) or "")
            return _option_words(setting, val) if val else None
        if key == "voice_speed":
            # The voices pack's own view: "choice" is the id it acts on.
            import jarvis_voices as JV
            speed = str((JV.speed_view() or {}).get("choice") or "")
            return _option_words(setting, speed) if speed else None
        if key == "voice_speaker":
            # The pack's own LABEL ("American (female) - Heart"), which is what
            # both apps draw, found in the pack's own choice rows; the voice's
            # name is the fallback when the pack offers no label for it.
            import jarvis_voices as JV
            view = JV.speaker_view() or {}
            choice = str(view.get("choice") or "")
            label = next((str(row.get("label") or "")
                          for row in view.get("choices") or ()
                          if isinstance(row, dict)
                          and str(row.get("id") or "") == choice), "")
            return label or choice or None
        if key == "voice_mine":
            import jarvis_voices as JV
            view = JV.mine_view() or {}
            choice = str(view.get("choice") or "")
            label = next((str(row.get("label") or "")
                          for row in view.get("choices") or ()
                          if isinstance(row, dict)
                          and str(row.get("id") or "") == choice), "")
            return label or choice or None
        if key == "face":
            # `_face_now` already distinguishes "cannot read" (None) from
            # "read, and no face is chosen" ("no face chosen").
            return _face_now()
        if key == "focus_preset":
            # `jarvis_presets.choice()` answers None for "no preset recorded",
            # which is a definite answer about this PC (nothing was applied),
            # so it is said - not dressed up as a chosen preset.
            import jarvis_presets as JP
            chosen = str(JP.choice() or "")
            if not chosen:
                return "no preset chosen"
            row = JP.by_id(chosen)
            return str(getattr(row, "title", "") or chosen)
        if key == "personality":
            # The preset the manner module is really using, in its own title
            # (the id when a title is missing). It never returns nothing: the
            # saved choice, else the contract default - which IS the preset
            # Atlas speaks in, not a guess made here.
            import jarvis_manner as MN
            pid = str(MN.current_personality() or "")
            if not pid:
                return None
            row = MN.preset(pid)
            title = str((row or {}).get("title") or "") if isinstance(row, dict) else ""
            return title or pid
        if key == "antislop_mode":
            import jarvis_antislop as AS
            mode = str((AS.get_state() or {}).get("mode") or "")
            return _option_words(setting, mode) if mode else None
        if key.startswith("answer_buttons_"):
            # The module's own current(), in the row's own label.
            import jarvis_answer_buttons as JAB
            return _option_words(setting, JAB.current()[key[len("answer_buttons_"):]])
        if key == "coaching_push":
            import jarvis_coaching as CO
            return _option_words(setting, CO.push())
        if key == "answer_style":
            # The module's own current(), in the row's own label (the first
            # key its list maps to the value), never a second wording here.
            import jarvis_answer_style as AS
            return _option_words(setting, AS.current())
        if key == "github_explain":
            import jarvis_github as GH
            return _option_words(setting, GH.explain_level())
        if key == "update_check_failure":
            import jarvis_update as UP
            return _option_words(setting, UP.update_preferences()["on_failed_check"])
        if key == "small_approvals":
            # The SAME function the approval itself reads. The mode is turned
            # into the row's own two words: asking for the small cards too
            # (MODE_RISKY / MODE_EVERY), or leaving them to the card alone
            # (MODE_SMALL, the shipped default).
            import jarvis_owner_check as OC
            mode = OC.approvals_mode()
            return _option_words(setting, mode != OC.MODE_SMALL)
        if key == "todo_carryover":
            # The schedule's own stored mode, in the label both apps draw.
            import jarvis_schedule as JS
            mode = str(JS.get().todo_mode() or "")
            if not mode:
                return None
            label = next((str(row.get("label") or "")
                          for row in getattr(JS, "TODO_MODE_WORDS", ())
                          if row.get("value") == mode), "")
            return label or _option_words(setting, mode)
    except Exception:                       # noqa: BLE001 - said as unreadable
        return None
    return None


def _number_now(setting: "NumberSetting") -> Optional[str]:
    """One NumberSetting's value, in the row's own words, or None.

    `jarvis_live.quiet_seconds()` is the reader the ENGINE uses, so the answer
    shows the number the session obeys; `jarvis_limits`' own `words()` turns it
    into "3 minutes". A module that is missing or a read that raises is None."""
    try:
        if setting.key == LIVE_IDLE_LIMIT_KEY:
            import jarvis_live as LV
            value = int(LV.quiet_seconds())
        else:
            # Every other row is read the way both Settings screens read it:
            # `jarvis_limits.value_of`, the value the owner's file holds now
            # (2026-12-12).
            import jarvis_limits as JL
            row = JL.find(setting.limit_key)
            if row is None:
                return None
            value = JL.value_of(row)
    except Exception:                       # noqa: BLE001 - said as unreadable
        return None
    try:
        return str(setting.words(value))
    except Exception:                       # noqa: BLE001 - said as unreadable
        return None


def _animal_now(key: str) -> Optional[bool]:
    """One animal switch's value from `jarvis_animal`'s own table, or None."""
    try:
        import jarvis_animal as AN
        values = AN.values() or {}
    except Exception:                       # noqa: BLE001 - said as unreadable
        return None
    value = values.get(str(key or ""))
    return value if isinstance(value, bool) else None


def _sky_show_now() -> Optional[bool]:
    """Whether the sun and moon are drawn, from `jarvis_sky`'s own view."""
    try:
        import jarvis_sky as SK
        return (SK.view() or {}).get("show") is True
    except Exception:                       # noqa: BLE001 - said as unreadable
        return None


def _weather_source_now() -> Optional[str]:
    """The weather source, in the sky module's own choice label, or None."""
    try:
        import jarvis_sky as SK
        source = str(((SK.view() or {}).get("weather") or {}).get("source") or "")
        if not source:
            return None
        for row in getattr(SK, "CHOICES", ()):
            if str(row.get("id") or "") == source:
                return str(row.get("label") or source)
        return source
    except Exception:                       # noqa: BLE001 - said as unreadable
        return None


# --- the rows that are not a Bool/Choice/Number setting --------------------
#
# Their VALUES, for the undo receipt (2026-11-03, the audit's BUG 6). The
# explain door reads them through `_animal_now`, `_sky_show_now` and
# `_weather_source_now` above, but a receipt has to hand the VALUE back to the
# setter - and the weather answer prints a LABEL ("My Home Assistant") while
# its setter takes the id ("home_assistant"). These five wrappers are that
# difference, read from the owning module's own table, never retyped here:
#
#   * `animal_switch_value` / `animal_switch_label` - `jarvis_animal`;
#   * `sky_show_value` - `jarvis_sky.view()["show"]`;
#   * `weather_source_id` / `weather_source_label` - `jarvis_sky`'s own source.
#
# None still means "I could not read it", and then no receipt is written.


def animal_switch_value(key: str) -> Optional[bool]:
    """One animal switch's value, from `jarvis_animal`'s own table."""
    return _animal_now(key)


def animal_switch_label(key: str) -> str:
    """One animal switch's own label ("Listening nods"), or its key."""
    try:
        import jarvis_animal as AN
        row = AN.switch(str(key or ""))
        return str(getattr(row, "label", "") or key or "that animal option")
    except Exception:                       # noqa: BLE001 - the key is the answer
        return str(key or "that animal option")


def sky_show_value() -> Optional[bool]:
    """Whether the sun and moon are drawn, from `jarvis_sky`'s own view."""
    return _sky_show_now()


def weather_source_id() -> Optional[str]:
    """The stored weather SOURCE ID ("off", "home_assistant", "open_meteo").

    THE VALUE `set_weather_source` TAKES - never the label an answer prints.
    Storing that label and handing it back is exactly the 2026-11-03 audit's
    word-for-value bug, so the receipt stores this instead."""
    try:
        import jarvis_sky as SK
        source = str(((SK.view() or {}).get("weather") or {}).get("source") or "")
        return source or None
    except Exception:                       # noqa: BLE001 - said as unreadable
        return None


def weather_source_label(source: str) -> str:
    """One weather source id in `jarvis_sky`'s own label, or the id itself."""
    try:
        import jarvis_sky as SK
        for row in getattr(SK, "CHOICES", ()):
            if str(row.get("id") or "") == str(source or ""):
                return str(row.get("label") or source or "")
    except Exception:                       # noqa: BLE001 - the id is the answer
        pass
    return str(source or "the weather source")


# --- the readers the chat receipts need for five more families (2026-11-03) --
#
# FIVE families are changed by a chat runner that calls its module's own setter
# directly, so there is no BoolSetting/ChoiceSetting/NumberSetting row and no
# `now()` for them. An undo receipt still needs the value BEFORE the change, and
# it must be the owning module's own answer - never a default invented here.
#
# Read-only, every one: no reader writes anything, raises a card, opens a route
# or changes a setter. Each answers the CURRENT effective value (the module's
# own default when nothing is stored) and returns None ONLY when it genuinely
# cannot read it. None means "no receipt" to `jarvis_quick.py`, never a guessed
# before.


def browser_mode_now() -> Optional[str]:
    """Which browser Atlas uses, from `jarvis_browser_engine.settings()`.

    The same read GET /api/browser/engine draws the picker from. The mode id
    ("auto", "visible", "headless"), never a display name. A damaged or
    unreadable settings file makes that module say why (`why`) - then this is
    None, because the stored choice is not readable, and a receipt must not
    guess it. The module's own "unknown mode reads as Automatic" answer is
    still an answer (why is empty), so it is returned."""
    try:
        import jarvis_browser_engine as BE
        got = BE.settings() or {}
        if str(got.get("why") or "").strip():
            return None
        mode = str(got.get("mode") or "")
        return mode if mode in tuple(getattr(BE, "MODES", ())) else None
    except Exception:                       # noqa: BLE001 - None is the answer
        return None


def asks_first_now(action: str) -> Optional[bool]:
    """Whether "What asks first" will ask first for `action`, or None.

    Read from `jarvis_asks_first.view()` - the same data GET /api/asks_first
    hands the page. Only a row with a real switch (the LOOSE table the setting
    may loosen or tighten) has an answer; a fixed or must-ask row has no switch
    to read, and then this is None."""
    wanted = str(action or "")
    if not wanted:
        return None
    try:
        import jarvis_asks_first as AF
        if wanted == getattr(AF, "BROWSER_ACTION", None):
            # Its own box: it "asks first" unless it reads without a card now.
            return not AF.browser_reads_without_card()
        view = AF.view() or {}
        for group in view.get("groups") or ():
            for row in (group or {}).get("rows") or ():
                if str((row or {}).get("id") or "") != wanted:
                    continue
                switch = (row or {}).get("switch")
                if isinstance(switch, dict) and isinstance(switch.get("asks"), bool):
                    return switch["asks"]
                return None
    except Exception:                       # noqa: BLE001 - None is the answer
        return None
    return None


def card_mode_now() -> Optional[str]:
    """How much of an approval card is shown now, from
    `jarvis_card_summary.card_mode()` - the same read GET /api/card-prefs draws.

    One of `jarvis_card_summary.MODES`. The module answers its own default when
    nothing is stored (and for a damaged file, which it deliberately reads as
    the default), so this is that module's effective answer; it is None only
    when the module cannot be imported or read at all."""
    try:
        import jarvis_card_summary as CS
        mode = str(CS.card_mode() or "")
        return mode if mode in tuple(getattr(CS, "MODES", ())) else None
    except Exception:                       # noqa: BLE001 - None is the answer
        return None


def reading_tool_now(tool: str) -> Optional[bool]:
    """Whether the AI model is offered `tool` at all, from `jarvis_asks_first`.

    The same `[tools].enabled` read GET /api/asks_first's tool list draws. The
    tool name may be the Settings page's own name: `real_tool()` maps it the
    way the route does. None when the module cannot be imported or the read
    itself raises."""
    wanted = str(tool or "")
    if not wanted:
        return None
    try:
        import jarvis_asks_first as AF
        # THE MASTER GROUP IS TWENTY NAMES, NOT ONE (2026-11-15). It is not in
        # `[tools].enabled` itself, so the plain answer below was False even with
        # all twenty on - which made an OFF-from-on receipt record "before:
        # False, after: False", a receipt that undoes nothing. The group reads as
        # on only when every one of its names is on, exactly like its Settings
        # row's own `on` flag.
        if AF.real_tool(wanted) == getattr(AF, "GITHUB_TOOLS_GROUP", ""):
            have = AF.tools_enabled_set()
            return all(t in have for t in AF.GITHUB_TOOLS)
        return AF.real_tool(wanted) in AF.tools_enabled_set()
    except Exception:                       # noqa: BLE001 - None is the answer
        return None


def antislop_scope_now(scope: str) -> Optional[bool]:
    """One Anti-Slop scope's state (copy / code / ui), from its own state file.

    `jarvis_antislop.get_state()["scopes"]` - the same read the filter itself
    obeys. None when the module or the scope cannot be read, never a default
    invented here."""
    wanted = str(scope or "")
    if not wanted:
        return None
    try:
        import jarvis_antislop as AS
        value = ((AS.get_state() or {}).get("scopes") or {}).get(wanted)
        return value if isinstance(value, bool) else None
    except Exception:                       # noqa: BLE001 - None is the answer
        return None


def current_value(setting) -> Optional[str]:
    """What `setting` is set to RIGHT NOW, in words, or None when unreadable.

    ONE entry point for every kind, used by `explain_setting_words` and by
    `jarvis_feature_guide`'s choice branches, so a value is read the same way
    wherever it is shown:

      * `BoolSetting`    -> its own on/off word, through the guide's readers;
      * `ChoiceSetting`  -> `ChoiceSetting.now()` (the module that owns it);
      * `NumberSetting`  -> `NumberSetting.now()` (the engine's own reader).

    `None` is the honest "I could not read it" and never a default. An object
    that is none of the three is not a setting this file knows -> None."""
    if setting is None:
        return None
    try:
        if isinstance(setting, BoolSetting):
            value = _bool_now(setting)
            if value is None:
                return None
            return str(setting.on_word if value else setting.off_word)
        if isinstance(setting, ChoiceSetting):
            value = setting.now()
            return str(value) if value else None
        if isinstance(setting, NumberSetting):
            value = setting.now()
            return str(value) if value else None
    except Exception:                       # noqa: BLE001 - said as unreadable
        return None
    return None


def _bool_now(setting: "BoolSetting") -> Optional[bool]:
    """One BoolSetting's value through `jarvis_feature_guide.STATE_READERS`.

    The guide owns the 35 readers (one per switch, and its suite fails if the
    table and `BOOL_SETTINGS` ever drift), so there is no second copy of "how do
    I read this switch" here. None - the guide missing, the reader missing, a
    reader that raises, or a reader answering something that is not a bool - is
    "could not read it"."""
    try:
        import jarvis_feature_guide as G
        value = G.read_state(setting.key)
    except Exception:                       # noqa: BLE001 - said as unreadable
        return None
    return value if isinstance(value, bool) else None


def _now_phrase(value: Optional[str]) -> str:
    """"Right now: ..." - the real value, or the ONE fixed honest sentence.

    `value` is what `current_value` returned. An empty or missing value is the
    unreadable case, and the sentence then ends with its own full stop rather
    than being given one - so the exact words the promise names are always
    there, byte for byte."""
    text = str(value or "").strip()
    if not text:
        return "Right now: " + UNREADABLE_VALUE_WORDS
    return f"Right now: {text.rstrip('.')}."


# --------------------------------------------------------------------------
#   "How/where do I change <a setting>?" - the settings-NAME fallback
#   (Gemini principal-architect ruling Q6 Step A, 2026-10-26)
# --------------------------------------------------------------------------
#
# THE GAP. The feature-talk fast path answers a how/where/explain question from
# the 140-row feature catalogue. Five names the owner really uses are NOT a
# catalogue title: `personality` ("the personality"), `voice speed` and
# `focus preset` are CHOICE_SETTINGS rows, `theme` and `hud layout` are
# desktop-only controls inside a Settings card. "how do i change the
# personality?" matched nothing, so it went to the local model (~2 s) instead
# of the fast path (<0.1 s), and the model has no settings tool to answer it.
#
# THE FIX THE RULING ASKED FOR. When no feature title or alias answers, match
# the subject against this registry's own names/aliases and answer HERE, with
# the real Settings place and a real example phrase - no model, no card,
# nothing changed. Only a name this file already owns may answer; an unknown
# subject still falls through to the model.
#
# ORDER IS SAFETY ORDER. A page-only row comes first: its refusal must beat a
# switch whose words the sentence happens to contain (the 2026-10-26 privacy
# failure). Then a plain switch, then a named choice, then the two desktop-only
# areas. The switch/choice/area lookups are exact aliases, like the spoken
# grammar everywhere else; the page-only guard keeps the tolerant form, so
# filler and a hyphen cannot defeat it.

#: Desktop-only controls that are NOT BOOL_SETTINGS/CHOICE_SETTINGS rows: each
#: lives inside a Settings card and is saved by the desktop itself, so this
#: backend has no setter and no route. Names only answer WHERE it is - never a
#: claim that a sentence changed it. (`theme` is the radio list inside
#: Appearance; `hud layout` is the "HUD layouts" fieldset inside The big HUD
#: window. Both were checked against jarvis-desktop/src/settings.html, which
#: draws them, and against jarvis_settings_registry.SECTIONS, which owns the
#: card.)
DESKTOP_ONLY_AREAS = (
    (("theme", "themes", "the theme", "the themes"),
     "appearance-card", "the theme"),
    (("hud layout", "hud layouts", "the hud layout", "the hud layouts"),
     "hud-window", "the HUD layout"),
)

#: The sun-and-moon switch's own names (2026-11-03, M2). It is a real Settings
#: row with a real route (`set_sky_show`) but no BoolSetting, so before this it
#: was the ONE reachable animal option the explain door could not name.
#:
#: These are the Settings label's words plus the words `jarvis_quick._animal`
#: already accepts for it (`_SKY_NAMES`); that grammar cannot be imported from
#: here without a circular import, so the two lists are kept equal by
#: `backend/test_setting_explain.py`, which runs the phrase this file prints
#: through the real `jarvis_quick` matcher and requires the sky intent back.
SKY_SHOW_NAMES = (
    "show the sun and moon behind the face",
    "the sun and moon behind the face",
    "the sun and moon",
    "the sun and the moon",
    "sun and moon",
    "sun and the moon",
    "sun and moon scene",
    "the sun and moon scene",
    "the sky",
    "sky",
)

#: The per-device automatic quality's own names (2026-11-03, M2's neighbour).
#: It is NOT a shared animal switch (`jarvis_animal.find_switch` returns None
#: for these words) and has no BoolSetting: it is one DEVICE option, answered
#: per device by `jarvis_quick._animal`'s `_DEV_AUTO` grammar and written by
#: `jarvis_animal.step_device({"change": "auto"})`. The Settings label is
#: "Auto adjust"; the words below are that label plus the ones the real
#: grammar accepts, so the phrase this file prints is a phrase that works.
DEVICE_AUTO_NAMES = (
    "auto adjust",
    "the auto adjust",
    "automatic adjustment",
    "automatic adjustment for the face",
    "auto adjust for the face",
    "auto quality",
    "automatic quality",
)

#: The weather source's own names (2026-11-03, M2). Same shape and same
#: reason as SKY_SHOW_NAMES: it has a real setter (`set_weather_source`) and no
#: BoolSetting/ChoiceSetting row, and the words are the ones
#: `jarvis_quick._animal` answers (`_WEATHER_NAMES`) plus the phrase the engine
#: itself uses for the setting ("the weather source").
WEATHER_SOURCE_NAMES = (
    "the weather source",
    "weather source",
    "which weather source atlas uses",
    "the weather behind the face",
    "weather behind the face",
    "the weather",
    "weather",
    "the weather scene",
    "weather scene",
    "weather in the scene",
    "rain and snow",
)


def _named(words: str, names) -> bool:
    """True when `words` ARE one of `names`, exactly but for case and a leading
    article - the same gate `find_bool_setting` keeps, so a half-heard sentence
    falls through rather than explaining a setting nobody named.

    The folding here is the shape `_setting_words` uses (lower case, punctuation
    and a leading article gone) but WITHOUT the filler stripping: an explain
    subject is the name the sentence named, and the two name tables above are
    matched exactly the way the spoken grammar matches them."""
    bare = _bare(re.sub(r"[^a-z0-9 ]+", " ", str(words or "").lower()))
    if not bare:
        return False
    return any(bare == _bare(re.sub(r"[^a-z0-9 ]+", " ", str(name).lower()))
               for name in names)


def _row_label(dom_id: str, fallback: str) -> str:
    """A Settings row's own label, or `fallback` when this file has no such row.

    The label the owner reads on the page is the one the answer uses, exactly as
    `not_by_asking_sentence` does, so a rename on the page reaches both."""
    row = setting_row(dom_id)
    if row is not None and row.label:
        return str(row.label)
    return fallback


def find_explain_setting(words: str) -> Optional[dict]:
    """The ONE setting a how/where/explain question names, or None.

    A small descriptor, never a sentence and never an action:
      {"kind": "page", "dom_id": ..., "mixed": bool}  a switch with no route
      {"kind": "bool", "key": ...}                    a plain on/off switch
      {"kind": "choice", "key": ...}                  a named-choice setting
      {"kind": "number", "key": ...}                  a whole-number setting
      {"kind": "animal", "key": ...}                  a shared animal switch
      {"kind": "device", "key": "auto"}               the per-device auto quality
      {"kind": "sky"}                                 show the sun and moon
      {"kind": "weather", "key": ...}                 the weather source
      {"kind": "area", "section": ..., "control": ...} a desktop-only control

    THE ORDER IS THE FOUR EXISTING KINDS' OWN ORDER, with the new ones slotted
    in after the named choices and before the desktop-only areas (2026-11-03):
    a page-only row still wins first (its refusal must beat a switch whose words
    the sentence contains), then a plain switch, then a named choice, then the
    three animal-option families, then the number, then the two desktop-only
    areas. Nothing here guesses: the animal switch goes through the animal
    module's own alias list, and the sky/weather names are matched exactly.

    `None` means no single registry name is the subject, and the caller keeps
    its old behaviour (unknown feature answer, or the model)."""
    dom_id, mixed = page_only_asked(words)
    if dom_id is not None:
        return {"kind": "page", "dom_id": dom_id, "mixed": bool(mixed)}
    setting = find_bool_setting(words)
    if setting is not None:
        return {"kind": "bool", "key": setting.key}
    choice = find_choice_setting(words)
    if choice is not None:
        return {"kind": "choice", "key": choice.key}
    animal = find_animal_switch(words)
    if animal is not None:
        return {"kind": "animal", "key": animal}
    if _named(words, DEVICE_AUTO_NAMES):
        return {"kind": "device", "key": "auto"}
    if _named(words, SKY_SHOW_NAMES):
        return {"kind": "sky"}
    if _named(words, WEATHER_SOURCE_NAMES):
        return {"kind": "weather", "key": "weather_source"}
    number = find_number_setting(words)
    if number is not None:
        return {"kind": "number", "key": number.key}
    bare = _bare(words)
    for names, section_id, control in DESKTOP_ONLY_AREAS:
        if any(bare == _bare(name) for name in names):
            return {"kind": "area", "section": section_id, "control": control}
    return None


def _section_place(section_id: Optional[str]) -> str:
    """`Settings, <the card's own first name>` - or plain `Settings`."""
    section = section_by_id(section_id or "")
    if section is not None and section.names:
        return f"Settings, {section.names[0]}"
    return "Settings"


def _start_sentence(words: str) -> str:
    """Capitalise the FIRST letter only - `capitalize()` would lowercase an
    acronym the owner reads in the UI ("HUD layout" -> "Hud layout")."""
    text = str(words or "")
    return text[:1].upper() + text[1:] if text else text


def _number_label(setting: "NumberSetting") -> str:
    """The row's own NOUN-PHRASE name - one that starts with "the", never a
    question ("how long atlas live waits ...") - so the change sentence reads
    "set the atlas live timeout to 3 minutes" rather than "set how long ... to 3".

    Read from the row's own `names`, so a rename there reaches the phrase: the
    test runs the printed sentence through the real grammar and the registry's
    own `find_number_setting_words`, and requires the same row back."""
    for name in getattr(setting, "names", ()) or ():
        if str(name).startswith("the "):
            return str(name)
    return setting.title() or setting.key


def _number_example(setting: "NumberSetting") -> str:
    """A length to put in the example sentence that the row really takes:
    "3 minutes" where the range allows it (the quiet timeout's own example),
    otherwise the row's default in its own words ("1.5 seconds" for how long
    Live waits for you to finish talking, 2026-12-12)."""
    row = setting.limit()
    if row is None:
        return "3 minutes"
    stored = 180 * (1000 if row.unit == "milliseconds" else 1)
    if row.unit in ("seconds", "milliseconds") and row.low <= stored <= row.high:
        return "3 minutes"
    return str(row.words(row.default))


def _weather_label() -> str:
    """The weather choice's label from `jarvis_sky`'s own table."""
    try:
        import jarvis_sky as SK
        label = str(getattr(SK, "WEATHER_LABEL", "") or "")
        return label or "the weather source"
    except Exception:                       # noqa: BLE001 - a plain fallback
        return "the weather source"


def explain_setting_words(found: dict) -> str:
    """The ruled answer: the real Settings place, its value, and one real
    example phrase.

    Built from the same tables the setters use, so the phrase it offers is a
    phrase jarvis_quick already routes and the place is the card the real
    control is drawn in. It says only what it can prove: a setting with no
    route is the page-only refusal, a desktop-only control is named with the
    sentence that says it cannot be changed by asking, and a value nothing
    could read is the ONE fixed "I could not read its current value on this PC,
    so I will not guess." - never a default dressed up as the value (M3)."""
    kind = str((found or {}).get("kind") or "")
    if kind == "page":
        return not_by_asking_sentence(str(found.get("dom_id") or ""))
    if kind == "bool":
        setting = next((b for b in BOOL_SETTINGS if b.key == found.get("key")), None)
        if setting is None:
            return ""
        label = setting.names[0] if setting.names else setting.key
        place = _section_place(setting.section)
        value = current_value(setting)
        return (f'"{label}" is an on/off setting in {place}. {_now_phrase(value)} '
                f'Say "turn on {label}" or "turn off {label}" and I will do it; a '
                f'change that loosens a rule still asks on a card first.')
    if kind == "choice":
        setting = next((c for c in CHOICE_SETTINGS if c.key == found.get("key")), None)
        if setting is None:
            return ""
        label = setting.names[0] if setting.names else setting.key
        options = sorted(set(setting.options().keys()))
        where = _section_place(setting.where)
        value = current_value(setting)
        if not options:
            return (f"{_start_sentence(label)} is a choice in {where}. "
                    f"{_now_phrase(value)} There is no choice to name on this PC "
                    f'yet, so ask "what are the choices for {label}?" to check.')
        return (f"{_start_sentence(label)} is a choice in {where}. "
                f"{_now_phrase(value)} Say \"set {label} "
                f'to {options[0]}\" and I will do it; a change that needs approval '
                f'still asks on a card first. To hear every value, ask "what are '
                f'the choices for {label}?".')
    if kind == "number":
        setting = next((n for n in NUMBER_SETTINGS if n.key == found.get("key")), None)
        if setting is None:
            return ""
        label = _number_label(setting)
        where = _section_place("limits")
        value = current_value(setting)
        if setting.is_switch():
            # One of Live's on/off rows in the limits table (2026-12-12).
            return (f'"{setting.title()}" is an on/off setting in {where}. '
                    f'{_now_phrase(value)} Say "turn on {label}" or "turn off '
                    f'{label}" and I will do it; a change that loosens a rule '
                    f'still asks on a card first.')
        span = setting.range_words()
        tail = f" It can be anything {span}." if span else ""
        return (f'"{setting.title()}" is a number in {where}. {_now_phrase(value)} '
                f'Say "set {label} to {_number_example(setting)}" to change it.{tail}')
    if kind == "animal":
        key = str(found.get("key") or "")
        try:
            import jarvis_animal as AN
            switch = AN.switch(key)
        except Exception:                   # noqa: BLE001 - explained without it
            switch = None
        names = tuple(getattr(switch, "names", ()) or ())
        label = str(getattr(switch, "label", "") or key.replace("_", " "))
        phrase = names[0] if names else key.replace("_", " ")
        value = _animal_now(key)
        now = None if value is None else ("on" if value else "off")
        return (f'"{label}" is an on/off option in {_section_place("animal-options")}. '
                f'{_now_phrase(now)} Say "turn on {phrase}" or "turn off {phrase}" '
                f'and I will do it at once - it is cosmetic, so no card is needed.')
    if kind == "device":
        label = _row_label("face-auto", "Auto adjust")
        where = _section_place("animal-options")
        try:
            import jarvis_animal as AN
            about = str((AN.view().get("device") or {}).get("title") or "")
        except Exception:                   # noqa: BLE001 - explained without it
            about = ""
        covers = f" It covers {about.lower()}." if about else ""
        # The value is kept by the app that draws the face, per device, and this
        # module has no reader for it - so it is the ONE fixed honest sentence,
        # never a default dressed up as the value (M3).
        return (f'"{label}" is the automatic sharpness and frame rate for one '
                f'device, in {where}.{covers} {_now_phrase(None)} Say "turn on '
                f'auto adjust" (or "set the sharpness back to auto") and it '
                f'changes at once, on that device only - it is cosmetic, so no '
                f'card is needed.')
    if kind == "sky":
        label = _row_label("sky-show", "the sun and moon")
        phrase = next((n for n in SKY_SHOW_NAMES if "behind" not in n),
                      SKY_SHOW_NAMES[0])
        value = _sky_show_now()
        now = None if value is None else ("on" if value else "off")
        return (f'"{label}" is an on/off option in {_section_place("animal-options")}. '
                f'{_now_phrase(now)} Say "turn on {phrase}" or "turn off {phrase}" '
                f'and I will do it at once - it is cosmetic, so no card is needed.')
    if kind == "weather":
        label = _weather_label()
        value = _weather_source_now()
        try:
            import jarvis_sky as SK
            sources = [str(s) for s in getattr(SK, "SOURCES", ()) or ()]
        except Exception:                   # noqa: BLE001 - explained without it
            sources = []
        if sources:
            phrases = "; ".join(f'"set the weather source to {s.replace("_", " ")}"'
                                for s in sources)
            change = (f"Say one of: {phrases} - and turning Open-Meteo on asks on "
                      f"a card first, because it sends your rough position to the "
                      f"internet.")
        else:
            change = ('Say "set the weather source to open meteo" to use the free '
                      'online one - it asks on a card first, because it sends your '
                      'rough position to the internet.')
        return (f'"{label}" is a choice in {_section_place("animal-options")}. '
                f'{_now_phrase(value)} {change}')
    if kind == "area":
        control = str(found.get("control") or "that control")
        where = _section_place(str(found.get("section") or ""))
        name = where.split(", ", 1)[1] if ", " in where else ""
        open_phrase = f"open {name} settings" if name else "open Settings"
        return (f"{_start_sentence(control)} is in {where}, on this PC only. Say "
                f'"{open_phrase}" to go there; I cannot change it by asking.')
    return ""


# --------------------------------------------------------------------------
#   "What can I change?" (the owner's decision, 2026-10-10)
# --------------------------------------------------------------------------
#
# The owner asked to change every setting by talking to Atlas. Most of the
# machinery was already here: BOOL_SETTINGS above is what "turn off web
# search" and ten more phrases act through, and each setting's own setter
# decides whether it needs a card. What was missing is that Atlas could not
# TELL him what he may change - "what can I change?" reached the AI model and
# came back with an invention rather than this answer.
#
# This list is DERIVED from the tables above, never typed out again: a switch
# added to BOOL_SETTINGS (or to the asks-first or tool tables) appears here by
# itself, and one removed stops being offered. A second, hand-written list would
# drift from the real switches and nobody would notice - the exact trap this
# project keeps fixing.
#
# IT MUST NOT UNDERSTATE EITHER (fixed 2026-10-13). It used to offer the 13
# BOOL_SETTINGS alone, which told the owner he could change 13 things while
# about 45 were reachable by asking - so most of what worked looked like it did
# not, and he would not try it. The families whose tables live in other modules
# are counted from those modules (see `_OTHER_REACHABLE`) rather than omitted.
#
# The earlier note here said loosening settings were "deliberately NOT
# promised". That reasoning was wrong and is gone: a loosening IS reachable - it
# is reached and then raises its card. Omitting it told the owner he could not
# do something he can do. The answer now says plainly that a change which
# loosens a rule still shows a card first, which is the honest form of the same
# protection (rule 4). The pick-one settings (web search provider, weather
# source) do have phrasings today, so they are listed as the families they are.
#
# STILL NOT LISTED, on purpose:
#   * the secrets themselves - API keys, account passwords, the pairing token.
#     Those are set on the PC only and are never spoken or typed into a chat
#     (rule 3, and the registry's own "left out on purpose" list), so no phrase
#     reaches them and they do not belong here.
#   * a TOPIC's mode (learn / use / off, per topic, `set_topic_mode`). It is
#     reachable, but `jarvis_quick` opens its picker rather than acting on a
#     guessed topic, so the phrasing is not a plain one-liner. Listing it would
#     promise a sentence that needs a picker first - the same reason the
#     pick-one settings used to be held back.

#: Plain short words for what a section is about, so the answer reads like a
#: person talking rather than the Settings screen being read out. Only the
#: sections that can appear below need an entry.
SECTION_PLAIN = {
    "web-search": "the web search",
    "appearance-card": "appearance",
    "permissions": "permissions",
    "asks-first": "what asks first",
    "voice": "the voice",
    "animals": "the animal faces",
    "screen-look": "looking at the screen",
    "briefing-settings": "the morning briefing",
    "browser-engine": "the browser",
    "sandbox": "the data sandbox",
    "phone-notify": "phone notifications",
    "watch-notify": "watch notifications",
    "prompt-coach": "the prompt coach",
    "todo-carryover": "the to-do list carry-over",
}

# --------------------------------------------------------------------------
#   Two switches the tables above cannot hold (2026-10-26)
# --------------------------------------------------------------------------
#
# THE WAKE WORD ("hey Atlas") and WHICH BROWSER JARVIS USES are both real
# switches with an existing route, and until now neither could be changed by
# asking. They are deliberately NOT BOOL_SETTINGS/CHOICE_SETTINGS rows:
#
#   * `SETTINGS_ROWS` records the desktop Settings page's `<label
#     class="toggle">` rows, and the wake word is not one of them: the Voice
#     card draws it as a status line plus a "Turn the wake word off" button
#     (`settings.html` #voice-wake / #voice-wake-off, settings.js's platform
#     row), so a BoolSetting for it would name a page row that does not exist.
#   * `contract/feature-controls.json` pins the KEYS of BOOL_SETTINGS and
#     CHOICE_SETTINGS - `tools/check_feature_controls.py` fails on a key the
#     contract does not know - and that contract is owned by another session.
#     A new row here would turn that check red on every branch until the
#     contract caught up.
#
# So they use the shape `_ASKS_FIRST_TARGETS` and `_TOOL_TARGETS` already use:
# a small table in this file, a finder, a setter that calls the EXACT function
# the route calls, and a `_OTHER_REACHABLE` row so "what can I change?" counts
# them honestly. Nothing here invents a tier or a card: each module's own
# function decides, and its own words are what come back.

#: The words a person uses for the PC's own "hey Atlas" switch.
#:
#: BOTH PHRASES (2026-12-12, the Hey Atlas review). A fresh PC ships
#: `[voice] wake_phrase = "hey_atlas"` and jarvis_quick's `_WAKE_WORD` grammar
#: took "hey atlas" on 2026-11-28, but this table - the one the settings tool
#: reads when the MODEL names the switch in its own words - still knew only the
#: old phrase, so "the hey atlas switch" was answered "no such setting". The
#: Atlas names stay: an existing PC is never re-pointed.
_WAKE_WORD_NAMES = (
    "the wake word", "wake word", "the wake word switch", "the hey atlas switch",
    "hey atlas", "listening for hey atlas", "waking atlas by voice",
    "waking atlas with my voice",
    "the hey atlas switch", "hey atlas", "listening for hey atlas",
    "waking atlas by voice", "waking atlas with my voice",
)


def _bare_lower(words: str) -> str:
    """`_bare` on a lower-cased copy: the spoken grammar lower-cases a
    sentence before it arrives, and a model may not, so both are one form."""
    return _bare(" ".join(str(words or "").lower().split()))


def wake_word_from_words(words: str) -> bool:
    """The model's own wording: True when it names the wake-word switch."""
    text = _setting_words(words)
    if not text:
        return False
    return text in {_setting_words(name) for name in _WAKE_WORD_NAMES}


def set_wake_word(on: bool, *, peer=None, local=None) -> Outcome:
    """The PC's "hey Atlas" switch: exactly `jarvis_speech.set_wake_enabled`,
    the function POST /api/voice/wake calls. OFF happens at once; ON raises the
    module's OWN approval card and changes nothing until a person answers it -
    its words are handed back as they are, so no answer can say it is on."""
    try:
        import jarvis_speech as SP
    except Exception:
        return _missing('the wake word')
    try:
        got = SP.set_wake_enabled(bool(on))
    except Exception:
        return Outcome(False, "Atlas could not change the wake word just now.")
    if not isinstance(got, dict):
        return Outcome(False, "Atlas could not change the wake word just now.")
    said = str(got.get("message") or got.get("error") or "").strip()
    pending = bool(got.get("pending"))
    if got.get("ok") and pending:
        return Outcome(True, said or "Approve the card to turn the wake word on.",
                       waiting=True)
    if got.get("ok"):
        return Outcome(True, said or ("The wake word is on." if on
                                      else "The wake word is off."))
    return Outcome(False, said or "The wake word could not be changed just now.")


#: Which browser Atlas uses - `jarvis_browser_engine.MODES`, three choices.
_BROWSER_MODE_NAMES = (
    "the browser mode", "browser mode", "the browser engine mode",
    "which browser atlas uses", "the browser atlas uses", "the default browser",
)

#: The three in plain words, for a refusal that lists them. The ids come from
#: the module; these are the words both apps already use for them.
_BROWSER_MODE_PLAIN = ("automatic", "visible", "headless", "windowless")


def browser_mode_named(words: str) -> bool:
    bare = _bare_lower(words)
    return any(bare == _bare_lower(name) for name in _BROWSER_MODE_NAMES)


def browser_mode_from_words(words: str) -> Optional[str]:
    """The mode `words` names in `jarvis_browser_engine`'s own list, or None."""
    return _browser_mode_choices().get(_choice_key(words))


def _browser_mode_choices() -> dict:
    """Spoken value -> mode, from the module's own MODES and picker titles.

    A module that is not on this PC gives the three ids plus the words the
    picker uses, so a name still resolves and the setter answers "not there
    yet" rather than inventing a mode."""
    fallback = {"auto": "auto", "automatic": "auto", "visible": "visible",
                "headless": "headless", "windowless": "headless",
                "windowless one": "headless", "no window": "headless",
                "visible one": "visible"}
    try:
        import jarvis_browser_engine as BE
    except Exception:
        return dict(fallback)
    out = dict(fallback)
    titles = (getattr(BE, "WORDS", {}) or {}).get("modes") or {}
    for mode in getattr(BE, "MODES", ("auto", "visible", "headless")):
        out[str(mode)] = mode
        if isinstance(titles, dict):
            title = str(titles.get(mode) or "").strip()
            if title:
                out[_choice_key(title)] = mode
    return out


def set_browser_mode(value: str, *, peer=None, local=None) -> Outcome:
    """Which browser Atlas uses: `jarvis_browser_engine.handle_post({"mode":...})`,
    the exact function POST /api/browser/engine calls. At once, no card either
    way - it picks which engine does the work and never widens what Atlas may
    reach (both engines go through the same gate and the same card)."""
    try:
        import jarvis_browser_engine as BE
    except Exception:
        return _missing("the windowless browser")
    try:
        code, out = BE.handle_post({"mode": str(value)})
    except Exception:
        return Outcome(False, "Atlas could not change which browser it uses just now.")
    out = out if isinstance(out, dict) else {}
    if code >= 400 or out.get("ok") is False:
        return Outcome(False, str(out.get("error") or "That did not work."))
    # THE MODULE'S OWN WORDS for the mode: WORDS["modes"] is what both apps
    # draw on the picker, so the answer cannot describe a mode differently from
    # the screen that shows it.
    titles = (getattr(BE, "WORDS", {}) or {}).get("modes") or {}
    title = str(titles.get(str(value)) or "").strip() if isinstance(titles, dict) else ""
    if title:
        # Lower-case only the first letter ("The windowless browser when it can
        # run" -> "the windowless browser when it can run"), so the sentence
        # reads as one sentence and the module's own words are unchanged.
        said_title = title[:1].lower() + title[1:]
        return Outcome(True, f"Done - which browser Atlas uses is now {said_title}. "
                             "That is a PC setting, so both apps follow it, and "
                             "it needed no card.")
    return _say(code, out)


def browser_mode_bad_words(words: str = "") -> str:
    """The honest answer when the mode named is not one of the three."""
    asked = " ".join(str(words or "").split())[:60]
    lead = (f'"{asked}" is not one of the browsers Atlas can use.' if asked
            else "That is not one of the browsers Atlas can use.")
    return (f"{lead} Which browser Atlas uses can be {_BROWSER_MODE_PLAIN[0]}, "
            f"the {_BROWSER_MODE_PLAIN[1]} browser, or the "
            f"{_BROWSER_MODE_PLAIN[3]} one - say for example \"set the browser "
            f"to headless\".")


#: Settings a chat turn genuinely reaches whose own table lives OUTSIDE this
#: registry - so "derive it from the tables" alone cannot see them, and the
#: answer used to leave every one of them out.
#:
#: Each entry is one row of the answer:
#: `(plain words, group, how many settings, module that owns it)`.
#: The count is how many separate settings that row covers, so the answer can
#: state a truthful number without reading out 43 names. `-1` means "count it
#: from that module" (see `_family_count`), which is what keeps the number from
#: drifting when a switch is added.
#:
#: This promises no phrasing that does not exist. Writing a family here without
#: a route behind it would be lying to the owner, so `test_settings_help.py`
#: runs each family's phrase through the real intent matcher and fails if it
#: reaches the model instead.
#:
#: WHY THESE ARE NOT IN `BOOL_SETTINGS`: they are not on/off booleans this
#: registry sets. The animal options come from `jarvis_animal.SWITCHES` and its
#: `DEVICE_CHANGES`; Lockdown, the menus, the thinking level, the card display,
#: the interruption budget and the manner are reached by `jarvis_quick.py`'s own
#: grammars.
_OTHER_REACHABLE: tuple = (
    # jarvis_animal.SWITCHES - the count is read from that module, never typed
    ("the animal faces: keeping it still, listening nods, a focus buddy, small "
     "acknowledgements, petting, idle moments, seasonal touches",
     "the animal faces", -1, "jarvis_animal"),
    # jarvis_quick.py's sky and weather grammar (jarvis_sky.py)
    ("the sun and moon behind the face", "the animal faces", 1, "jarvis_sky"),
    ("the weather behind the face, and where it comes from", "the animal faces",
     1, "jarvis_sky"),
    # jarvis_animal.DEVICE_CHANGES and LOOK_CHANGES - each device changes only
    # itself. Four settings, not nineteen: those tuples list the verbs and
    # values the grammar accepts ("sharper", "frame_rate:60", "smaller",
    # "slower"), and sharpness, frame rate, size and speed are the four
    # things being set (size and speed by asking: owner, 2026-12-12).
    ("how sharp, how smooth, how big and how fast the face is drawn, per device",
     "the animal faces", 4, "jarvis_animal"),
    # jarvis_card_summary.py, reached from jarvis_quick.py
    ("how much of an approval card is shown", "approval cards", 1,
     "jarvis_card_summary"),
    # jarvis_arbiter.py, reached from jarvis_quick.py
    ("how many times a day Atlas may speak up, and when the brief arrives",
     "when Atlas speaks up", 2, "jarvis_arbiter"),
    # jarvis_manner.py, reached from jarvis_quick.py. The phrase needs its
    # "from now on" prefix: _TO_PLAIN is only consulted after _FROM_NOW_ON, so
    # a bare "be plainer" reaches the model instead. Verified, not assumed.
    ("how Atlas talks: warm and brief, or plain (say \"from now on, be "
     "plainer\")", "how Atlas talks", 1, "jarvis_manner"),
    # jarvis_menus.HIDEABLE, reached from jarvis_quick.py. ONE setting, not 86:
    # HIDEABLE lists the menus it can be applied to, and the setting is
    # "show/hide a menu" with the menu as its parameter.
    ("showing or hiding a menu", "the menus", 1, "jarvis_menus"),
    # jarvis_thinking.py, reached from jarvis_quick.py
    ("how much a model thinks before answering", "thinking", 1,
     "jarvis_thinking"),
    # jarvis_quick.py's "search_use" grammar (Intent("search_use")): "switch to
    # brave for search", "use exa for the web search". A concrete value, so it
    # can be named without promising a phrasing that is not there.
    ("which service web search uses", "the web search", 1, "jarvis_search"),
    # jarvis_asks_first.py, reached from jarvis_quick.py
    ("Lockdown", "what asks first", 1, "jarvis_asks_first"),
    # The PC's own "hey Atlas" switch (jarvis_speech.set_wake_enabled, POST
    # /api/voice/wake). Not a BOOL_SETTINGS row - see the block above for why -
    # so it is counted here: ON is one approval card, OFF is at once.
    ("the wake word", "the voice", 1, "jarvis_speech"),
    # Which browser Atlas uses: automatic, the visible browser, or the
    # windowless one (jarvis_browser_engine.MODES, POST /api/browser/engine
    # with {"mode": ...}). A local behaviour choice, at once, no card.
    ("which browser Atlas uses: automatic, visible or windowless", "the browser",
     1, "jarvis_browser_engine"),
)

def _family_count(module_name: str, fallback: int) -> int:
    """How many settings that family covers, counted from its own module.

    Only the animal switches are counted this way, because that is a real table
    of separate on/off switches. A module that is not on this PC (an older
    install) must not make the whole answer fail, so the fallback is used and
    the number is never invented.
    """
    try:
        mod = __import__(module_name)
    except Exception:
        return fallback
    if module_name == "jarvis_animal":
        return len(getattr(mod, "SWITCHES", ()) or ()) or fallback
    return fallback


#: Said when the backend running on the PC cannot do something the app knows
#: about. It says TELL, never update: this detection does not update anything,
#: and the app's own updater carries the desktop binary only.
BACKEND_BEHIND = ("Your Atlas backend is behind this app: the app knows about "
                  "{expected} abilities and the backend running on this PC has {got} "
                  "of them. Updating the app does not update the backend. On the PC, "
                  "run apply-patches.ps1 to bring the backend up to date.")


def capability_keys() -> list:
    """The stable names of what THIS backend can change, sorted.

    KEYS, not the spoken names: `changeable_settings()` words its rows for
    reading aloud, so two builds can say the same thing in different words and a
    comparison on those strings would cry wolf. These are the switch `key`s, the
    asks-first targets, the reading tools, and the family tables by the module
    that owns them.

    This is the seam for "is my backend behind my app?". The app is built from
    one commit and the backend on the PC runs another, and neither knows the
    other's version - but each can say what it can DO, and that is comparable.
    """
    keys = [f"switch:{b.key}" for b in BOOL_SETTINGS]
    keys += [f"choice:{c.key}" for c in CHOICE_SETTINGS]
    # The one number setting (2026-11-01): "how long Atlas Live waits before
    # it turns off". Its own prefix, so an app built before it can tell the
    # backend has something new without mistaking it for a switch.
    keys += [f"limit:{n.key}" for n in NUMBER_SETTINGS]
    keys += [f"asks_first:{k}" for k in _ASKS_FIRST_TARGETS]
    keys += [f"tool:{k}" for k in _TOOL_TARGETS]
    for what, _where, _count, module in _OTHER_REACHABLE:
        keys.append(f"family:{module or what}")
    return sorted(set(keys))


def capability_report() -> dict:
    """What this backend can change, as the small thing both sides compare:
    {"keys": [...], "count": n}. `count` is the number the owner is told when he
    asks what he can change, so a report can be read out as-is."""
    return {"keys": capability_keys(), "count": changeable_settings()["count"]}


def behind(expected, reported) -> dict:
    """Is the backend behind the app? Two CAPABILITY sets and nothing else.

    `expected`: what the caller's build knows (the app's own report), or an
    "expected" list of keys; `reported`: what the running backend said, or its
    report. Returns {"behind", "missing", "extra", "line"} - `line` is empty
    when the backend is not behind, and plain words when it is.

    WHAT THIS DOES NOT COVER: it sees capability names, so it catches a backend
    that cannot do something the app knows about (the measured 13-vs-51 settings
    case), and it cannot see a difference in behaviour, wording, a bug that was
    fixed, or anything neither side names. It is not a version check.
    """
    if isinstance(expected, dict):
        expected = expected.get("keys") or ()
    if isinstance(reported, dict):
        reported = reported.get("keys") or ()
    want = {str(k) for k in (expected or ())}
    got = {str(k) for k in (reported or ())}
    missing = sorted(want - got)
    if not missing:
        return {"behind": False, "missing": [], "extra": sorted(got - want), "line": ""}
    return {"behind": True, "missing": missing, "extra": sorted(got - want),
            "line": BACKEND_BEHIND.format(expected=len(want), got=len(got))}


def changeable_settings() -> dict:
    """Everything the owner can change by talking, in plain words.

    {"switches": [(name, group), ...], "count": n, "words": "..."}

    `count` is the number of SETTINGS, not the number of rows: a row that covers
    a family states how many settings it covers, so the answer can be spoken
    without reading out 45 separate names.

    WHERE THE LIST COMES FROM, and why it is not just `BOOL_SETTINGS` any more
    (2026-10-13): this used to return the 13 on/off switches alone, so the
    answer told the owner he could change 13 things while far more were
    reachable by asking. The switches below are still derived from
    `BOOL_SETTINGS`, the asks-first rows from `_ASKS_FIRST_TARGETS` and the
    tool-switch rows from `_TOOL_TARGETS` (every switchable tool since
    2026-11-07); the rest are counted from the module
    that owns them. A switch added to any of those tables appears here by
    itself, and the count rises with it.
    """
    rows = []
    total = 0
    for b in BOOL_SETTINGS:
        name = b.names[0] if b.names else b.key
        where = SECTION_PLAIN.get(b.section or "", "")
        rows.append((name, where))
        total += 1

    # "What asks first" - one row per action, named the way a person says it.
    asks = len(_ASKS_FIRST_TARGETS)
    if asks:
        rows.append((f"what asks first, for {asks} things (my calendar, email, "
                     f"notes, home status, Obsidian, Logseq, Joplin)",
                     "what asks first"))
        total += asks
    # Offering a tool to the AI model at all (2026-11-07): this is now EVERY
    # switchable tool - the 60 Settings rows - not the four reading tools it
    # used to name. Saying "reading tools" would be a lie about 56 of them, and
    # naming the four would understate what the owner can change by asking.
    tools = len(_TOOL_TARGETS)
    if tools:
        rows.append((f"which of {tools} tools the AI model may use "
                     f"(the calendar, email, notes and home-status readers "
                     f"included, and browser control, shell commands, "
                     f"computer and phone control and the rest)",
                     "what asks first"))
        total += tools

    # The families whose table lives outside this registry.
    for what, where, count, module_name in _OTHER_REACHABLE:
        rows.append((what, where))
        total += _family_count(module_name, count) if count < 0 else count

    # The named-choice settings (2026-10-22): each row is ONE setting with a
    # list of values, so the count is one per row - never the number of choices.
    # The buttons on answers are one family here (2026-12-26): named one by
    # one, they made this answer too long to reach the owner whole.
    buttons = [c for c in CHOICE_SETTINGS if c.key.startswith("answer_buttons_")]
    if buttons:
        rows.append((f"{len(buttons)} settings for the buttons on answers (tap-to-answer "
                     "choices, Try again and follow-ups, Reply and side chats)",
                     SECTION_PLAIN.get(buttons[0].where or "", "")))
        total += len(buttons)
    for choice in CHOICE_SETTINGS:
        if choice in buttons:
            continue
        rows.append((choice.describe or choice.key,
                     SECTION_PLAIN.get(choice.where or "", "")))
        total += 1

    # The number settings (2026-11-01). One row each, named the way a person
    # says it, because "how long Atlas Live waits before it turns off" is a
    # setting the owner can now change by asking - leaving it out of this answer
    # would tell him it cannot be done.
    for number in NUMBER_SETTINGS:
        row = number.limit()
        where = SECTION_PLAIN.get("limits", "") if row is not None else ""
        rows.append((number.names[0], where))
        total += 1

    return {"switches": rows, "count": total,
            "words": changeable_words(rows, total)}


def changeable_words(rows=None, count=None) -> str:
    """The answer to "what can I change?", as one thing to say.

    Written as a spoken sentence - semicolons between items, no bullet list
    and no markdown - because this reply may be read aloud.

    `count` is how many SETTINGS the answer covers, which is not the number of
    rows: a family row stands for several. Passing it separately is what lets
    the sentence state a truthful number. Left out, the rows are counted, which
    is only right when every row is one setting.

    It leads with that number because the number is the whole point of the
    answer: it used to offer 13 while far more were reachable, so the owner
    reasonably concluded the rest could not be done by asking.
    """
    if rows is None:
        got = changeable_settings()
        rows, count = got["switches"], got["count"]
    if not rows:
        return ("Nothing can be changed by talking on this PC yet. Everything "
                "lives in Settings in the app.")
    if count is None:
        count = len(rows)
    # THE TWO NUMBERS ARE RECONCILED HERE (2026-11-04 self-awareness audit,
    # gap 9). "What can I change?" says 80 because a family row stands for
    # several settings and the permission/tool rows are real changes too;
    # GET /api/self lists 48 because the Settings cards carry exactly the
    # registry's 37 switches + 10 choices + 1 number. Both are true, and the
    # owner heard both from two doors with nothing saying how they relate, so
    # the sentence now says the difference out loud: 48 of the 80 are the
    # registry's own rows, and the rest are the permission rules, tool offers
    # and extra controls those cards do not list. The numbers are counted from
    # the tables, never typed - so the figures above are only what they read on
    # 2026-11-04, and the sentence always states the live counts.
    registry_rows = len(BOOL_SETTINGS) + len(CHOICE_SETTINGS) + len(NUMBER_SETTINGS)
    extra = count - registry_rows
    reconciliation = (f" {registry_rows} of them are the switches, named choices "
                      f"and numbers on the Settings cards themselves")
    if extra > 0:
        reconciliation += (f"; the other {extra} are permission rules, tool "
                           f"offers and controls those cards do not list.")
    else:
        reconciliation += "."
    names = [f"{name} ({where})" if where else name for name, where in rows]
    return (f"You can change {count} settings by asking. Here is what they "
            "cover: " + "; ".join(names) +
            ". A family that names a number covers that many separate settings."
            + reconciliation +
            " Anything that loosens a rule still shows you a card first, and "
            "say \"undo\" in the same chat if you change your mind.")


# --------------------------------------------------------------------------
#   Animal options (2026-09-28): the shared switches, the sun and moon and
#   the weather source - each through the function its own switch calls.
#   jarvis_quick._animal is the grammar; this is the one place it acts.
# --------------------------------------------------------------------------


def find_animal_switch(words: str) -> Optional[str]:
    """The shared animal switch `words` names exactly (jarvis_animal's own
    alias list - never typed twice), or None."""
    try:
        import jarvis_animal as AN
    except Exception:
        return None
    return AN.find_switch(words)


def set_animal_switch(key: str, on: bool, *, peer=None, local=None) -> Outcome:
    """At once, from either app or by asking: cosmetic, no card - the same
    jarvis_animal.set_switch POST /api/animal calls."""
    try:
        import jarvis_animal as AN
    except Exception:
        return _missing("the animal options")
    code, out = AN.set_switch(key, bool(on))
    return _say(code, out)


def set_face_extra(body: dict) -> Outcome:
    """What the face wears, where it is and how free it is to move: at once,
    no card - the same jarvis_face_extras function POST /api/face-extras calls."""
    try:
        import jarvis_face_extras as FE
    except Exception:
        return _missing("the face options")
    code, out = FE.act(body)
    return _say(code, out)


def set_face_colors(bindings, face: str = "") -> Outcome:
    """The whole set of the face's state colors, at once and with no card, as
    the Faces window saves them (jarvis_face_ask.save_bindings, through the
    server's own checks and flash limit) - what "undo" puts back."""
    try:
        import jarvis_face_ask as FA
    except Exception:
        return _missing("the face's colors")
    try:
        import jarvis_face_extras as FE
        if face and face != FE.shown_face():       # kept for a face that is not on show
            FE.keep_colors(face, dict(bindings or {}), FA.bindings() or {})
            return Outcome(True, "That face's colors are back to how they were.")
    except Exception:                               # noqa: BLE001 - said, not raised
        return Outcome(False, "The colors could not be saved. Nothing was changed.")
    code, out = FA.save_bindings(dict(bindings or {}))
    if code >= 400:
        return Outcome(False, str((out or {}).get("error") or "The colors could not be saved. Nothing was changed."))
    return Outcome(True, "The face's colors are back to how they were.")


def _sky_here(peer, local) -> bool:
    try:
        import jarvis_sky as SK
        return SK._from_this_pc(peer, local)
    except Exception:
        return False


def set_sky_show(on: bool, *, peer=None, local=None) -> Outcome:
    """"Show the sun and moon behind the face": at once either way, the
    same jarvis_sky.handle_post({"show": ...}) both apps' switch calls."""
    try:
        import jarvis_sky as SK
    except Exception:
        return _missing("the sun, moon and weather")
    code, out = SK.handle_post({"show": bool(on)}, here=_sky_here(peer, local))
    return _say(code, out)


def set_weather_source(source: str, *, peer=None, local=None) -> Outcome:
    """The weather source: "off" and "home_assistant" at once; "open_meteo"
    raises jarvis_sky's ONE approval card (it sends the rough position to
    the internet) and changes nothing until it is approved - the same
    jarvis_sky.handle_post({"weather": ...}) both apps' choices call."""
    try:
        import jarvis_sky as SK
    except Exception:
        return _missing("the sun, moon and weather")
    code, out = SK.handle_post({"weather": source}, here=_sky_here(peer, local))
    return _say(code, out)




# --------------------------------------------------------------------------
#   Every Limits row by asking (2026-12-15)
# --------------------------------------------------------------------------
#
# THE OWNER'S ASK, in his words: "I want as much fluidity and flexibility with
# every setting and tool in atlas through chat ... as long as it doesn't
# compromise safety, privacy, or efficiency." Both apps' Limits screens draw
# every row of `jarvis_limits.LIMITS`, but until now only Live's rows had a
# spoken name: thirteen rows (how long you can undo, how long an approval card
# waits, jobs at once, what counts as news, cards in a study run, the tag
# suggestion age, the people-and-things pass, the voice check's bar, trusted
# mode's uses, and the four "my hours" rows) could be changed in Settings and
# nowhere else.
#
# APPENDED HERE, AT THE END, ON PURPOSE. Twenty open pull requests add rows to
# the tables above, and a row typed into the middle of NUMBER_SETTINGS would
# conflict with every one of them. The table is extended once, below, and every
# reader (`find_number_setting`, the settings tool, the counts in "what can I
# change?") reads the module-level name at call time, so it sees these rows.
#
# THE WRITER IS STILL THE ROUTE'S OWN: `jarvis_limits.change`, the function
# `POST /api/limits/settings` calls for both Settings screens. So the range,
# the named choices, the PC-only rule (jobs at once) and the ONE approval card
# for a loosening (a longer undo window, a longer approval wait, fewer clips
# refused by the voice check, more uses in trusted mode, the people pass) are
# the ones Settings already applies. Nothing here decides a tier.
#
# WHAT THE SETTER TAKES. Live's rows above take seconds, because every one of
# them is a length of time. These rows are not all lengths, so the value a
# caller hands `set` is the row's own kind: seconds for a length (converted
# here to the hours or minutes the file keeps), a plain number for a count or a
# percentage, "HH:MM" for a clock time, and True/False for a switch.
# `number_value_from_words` turns the owner's words into that value, and both
# doors (the phrase grammar and the settings tool) call it, so "48" for the
# undo window means 48 hours, not 48 seconds.

#: A length the file keeps in a unit bigger than a second: seconds per unit.
_LIMIT_UNIT_SECONDS = {"seconds": 1, "minutes": 60, "hours": 3600}

#: The rows this block names, by `jarvis_limits` key, and what a person calls
#: each. Every name is one a person would say AND names nothing else: no name is
#: a bare word, and each keeps the word that makes it this row ("undo",
#: "approval", "jobs", "news", "study", "tags", "voice check", "trusted",
#: "my hours").
_MORE_LIMIT_NAMES: tuple = (
    ("undo_window",
     ("the undo window", "how long i can undo", "how long you can undo",
      "how long changes can be undone", "the undo time", "the undo limit",
      "how long undo lasts")),
    ("approval_wait",
     ("how long an approval card waits", "how long approval cards wait",
      "the approval wait", "the approval timeout", "the approval card timeout",
      "how long a card waits for my yes", "the approval card wait")),
    ("jobs_per_tick",
     ("jobs at once", "how many jobs run at once", "the jobs at once limit",
      "how many background jobs run at once", "the background jobs limit")),
    ("watch_star_jump",
     ("what counts as news the jump", "the news jump", "the watch star jump",
      "the star jump for news")),
    ("watch_star_floor",
     ("what counts as news the floor", "the news floor", "the watch star floor",
      "the star floor for news")),
    ("study_run_cards",
     ("cards in a study run", "how many cards in a study run",
      "the study run size", "study run cards", "the study run limit")),
    ("tag_suggest_age",
     ("suggest tags for chats older than", "the tag suggestion age",
      "when tags are suggested", "how old a chat is before tags are suggested")),
    ("memory_people",
     ("look for people and things in what you save",
      "looking for people and things in what i save",
      "the people and things pass")),
    ("voice_bar",
     ("the voice check bar", "the voice match bar", "the voice check threshold",
      "how sure atlas must be that it is my voice")),
    ("trusted_actions",
     ("trusted mode uses", "trusted mode uses of one action",
      "the trusted mode limit", "how many uses trusted mode allows",
      "the trusted actions limit")),
    ("standby_hours_on",
     ("keep atlas quiet during my hours",
      "quiet during my hours", "standby hours")),
    ("standby_hours_unload",
     ("unload the graphics cards during my hours",
      "unloading the graphics cards during my hours")),
    ("standby_hours_start",
     ("my hours start", "when my hours start", "the start of my hours",
      "standby hours start")),
    ("standby_hours_end",
     ("my hours end", "when my hours end", "the end of my hours",
      "standby hours end")),
)

#: The keys above, so the two doors know which rows read words this way and
#: leave every older row on the path it has always had.
MORE_LIMIT_KEYS = frozenset(key for key, _names in _MORE_LIMIT_NAMES)

_CLOCK = re.compile(r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ap>a\.?m\.?|p\.?m\.?)?")
_SWITCH_WORDS = {"on": True, "off": False, "yes": True, "no": False,
                 "true": True, "false": False, "enabled": True, "disabled": False}
_SMALL_WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
                "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
                "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
                "a hundred": 100, "one hundred": 100, "half": 0.5}


def _plain_number(words: str):
    """A number from "8", "8.5", "eight", "50%", "8 jobs" - or None.

    Only the FIRST token is the number; one trailing unit word is allowed
    ("20 cards", "65 percent") because a person says it. Anything longer is
    not guessed at."""
    text = " ".join(str(words or "").lower().replace(",", "").split()).strip(" .!?")
    if not text:
        return None, False
    if text in _SMALL_WORDS:
        return _SMALL_WORDS[text], False
    m = re.fullmatch(r"(?P<n>\d+(?:\.\d+)?)\s*(?P<pct>%|percent|per cent)?"
                     r"(?:\s+[a-z]+(?:\s+[a-z]+){0,2})?", text)
    if not m:
        first, _, rest = text.partition(" ")
        if first in _SMALL_WORDS and len(rest.split()) <= 3:
            return _SMALL_WORDS[first], False
        return None, False
    n = float(m.group("n"))
    return (int(n) if n.is_integer() else n), bool(m.group("pct"))


def _clock_from_words(words: str) -> Optional[str]:
    """"HH:MM" from "23:00", "11 pm", "11:30pm", "7 am", "noon", "midnight".

    A bare hour with no am or pm ("7") is refused, never guessed: 7 in the
    morning and 7 in the evening are both real choices for "my hours"."""
    text = " ".join(str(words or "").lower().split()).strip(" .!?")
    if text in ("noon", "midday", "12 noon"):
        return "12:00"
    if text in ("midnight", "12 midnight"):
        return "00:00"
    m = _CLOCK.fullmatch(text)
    if not m:
        return None
    hours, minutes, ap = int(m.group("h")), int(m.group("m") or 0), m.group("ap")
    if minutes > 59:
        return None
    if ap:
        if not 1 <= hours <= 12:
            return None
        pm = ap.startswith("p")
        hours = (hours % 12) + (12 if pm else 0)
    elif m.group("m") is None or hours > 23:
        return None
    return f"{hours:02d}:{minutes:02d}"


def number_value_from_words(setting, words):
    """(handled, value) - the value `setting.set` takes, from the owner's words.

    `handled` is False for a row this block does not name, so the caller keeps
    the path that row has always had (Live's rows read a length in seconds).
    For a row this block names, `value` is None when the words are not a value
    of the row's kind - the caller then refuses or falls through; it never
    guesses. The RANGE is not checked here: `jarvis_limits.change` owns it."""
    key = getattr(setting, "key", "")
    if key not in MORE_LIMIT_KEYS:
        return False, None
    row = setting.limit()
    if row is None:
        return True, None
    if isinstance(words, bool):
        return True, (words if row.kind == "bool" else None)
    text = " ".join(str(words or "").lower().split()).strip(" .!?")
    if row.kind == "bool":
        return True, _SWITCH_WORDS.get(text)
    if row.kind == "time":
        return True, _clock_from_words(text)
    if row.unit in _LIMIT_UNIT_SECONDS:
        number, _pct = _plain_number(text)
        if number is not None and not re.search(r"[a-z]", text.split(" ", 1)[-1]
                                                if " " in text else ""):
            # A bare number is in the row's OWN unit: "48" for the undo window
            # is 48 hours, the unit its Settings row shows.
            return True, float(number) * _LIMIT_UNIT_SECONDS[row.unit]
        try:
            import jarvis_quick as _Q
            seconds = _Q.parse_duration(text)
        except Exception:                   # noqa: BLE001 - no parser, no guess
            seconds = None
        return True, (None if seconds is None else float(seconds))
    number, pct = _plain_number(text)
    if number is None:
        return True, None
    if row.kind == "float" and row.high <= 1 and (pct or number > 1):
        # "What counts as news: the jump" is a share of the count (0.05 to 0.9);
        # "50%" and a bare "50" both mean a half.
        number = float(number) / 100.0
    return True, number


def _more_limit_setter(limit_key: str, plain: str) -> Callable[..., Outcome]:
    """The setter for one row this block names: (value, *, peer, local) ->
    Outcome, through `jarvis_limits.change`. `value` is what
    `number_value_from_words` returns (seconds for a length)."""

    def setter(value, *, peer=None, local=None) -> Outcome:
        try:
            import jarvis_limits as JL
        except Exception:
            return _missing(plain)
        row = JL.find(limit_key)
        if row is None:
            return _missing(plain)
        if row.kind == "bool":
            if not isinstance(value, bool):
                return Outcome(False, f"{_start_sentence(plain)} is on or off, so "
                                      "say on or off. Nothing was changed.")
            want = value
        elif row.kind == "time":
            want = _clock_from_words(value) if isinstance(value, str) else None
            if want is None:
                return Outcome(False, f"{_start_sentence(plain)} needs a time of "
                                      "day, like 11 pm or 07:00. Nothing was "
                                      "changed.")
        else:
            if isinstance(value, bool) or value is None:
                return Outcome(False, f"{_start_sentence(plain)} needs a number. "
                                      "Nothing was changed.")
            try:
                number = float(value)
            except (TypeError, ValueError):
                return Outcome(False, f"{_start_sentence(plain)} needs a number. "
                                      "Nothing was changed.")
            per = _LIMIT_UNIT_SECONDS.get(row.unit)
            if per:
                number = number / per
            if row.kind == "int":
                if abs(number - round(number)) > 1e-9:
                    return Outcome(False, f"{_start_sentence(plain)} is set in whole "
                                          f"{row.unit or 'numbers'}. Nothing was "
                                          "changed.")
                number = int(round(number))
            if row.choices and number not in row.choices:
                options = ", ".join(row.words(c) for c in row.choices)
                return Outcome(False, f"{_start_sentence(plain)} can be {options}. "
                                      "Nothing was changed.")
            want = number
        try:
            code, out = JL.change({"key": limit_key, "value": want},
                                  peer=peer, local=local)
        except Exception as exc:            # noqa: BLE001 - said, never swallowed
            return Outcome(False, f"{_start_sentence(plain)} could not be saved "
                                  f"({type(exc).__name__}), so nothing was changed.")
        return _say(code, out)

    setter.__name__ = f"set_{limit_key}"
    return setter


def _more_limit_rows() -> tuple:
    """One NumberSetting per row above whose `jarvis_limits` row exists here."""
    try:
        import jarvis_limits as JL
    except Exception:                       # noqa: BLE001 - older PC: none added
        return ()
    rows = []
    have = {n.key for n in NUMBER_SETTINGS}
    for key, names in _MORE_LIMIT_NAMES:
        row = JL.find(key)
        if row is None or key in have:
            continue
        rows.append(NumberSetting(key, names, key,
                                  _more_limit_setter(key, row.title.lower())))
    return tuple(rows)


NUMBER_SETTINGS = NUMBER_SETTINGS + _more_limit_rows()

_limit_setter_value_live = limit_setter_value


def limit_setter_value(setting, value):
    """`value`, as the file keeps it, in the unit `setting.set` takes - so an
    undo receipt holds a value its own setter accepts. The rows this block
    names keep hours and minutes in the file and take seconds; every other
    row keeps the conversion it always had."""
    if getattr(setting, "key", "") not in MORE_LIMIT_KEYS:
        return _limit_setter_value_live(setting, value)
    row = setting.limit()
    if row is None:
        return value
    if row.kind == "bool":
        return bool(value)
    per = _LIMIT_UNIT_SECONDS.get(row.unit)
    if per and isinstance(value, (int, float)) and not isinstance(value, bool):
        return value * per
    return value


# The explain answer for the Limits rows added above (2026-12-15). The general
# number sentence prints the row's default in the Limits table's own words
# ("keep undo for a day"), which reads badly inside "set ... to ...", and a
# clock or a pick-one row has no "from X to Y" range. These rows give a
# plain example that the grammar really takes, and the honest span.
_MORE_LIMIT_EXAMPLE = {
    "undo_window": ("a week", "1 hour, 1 day or 1 week"),
    "approval_wait": ("30 minutes", "5, 15, 30 or 60 minutes"),
    "jobs_per_tick": ("6", "from 1 to 16"),
    "watch_star_jump": ("40%", "from 5% to 90%"),
    "watch_star_floor": ("50", "from 1 to 500 stars"),
    "study_run_cards": ("40", "from 1 to 1000 cards"),
    "tag_suggest_age": ("1 hour", "from 0 minutes to 24 hours"),
    "voice_bar": ("50%", "25%, 35%, 50% or 65%"),
    "trusted_actions": ("10", "from 1 to 30 uses"),
    "standby_hours_start": ("11 pm", "any time, like 11 pm or 22:30"),
    "standby_hours_end": ("7 am", "any time, like 7 am or 06:30"),
}
_number_example_live = _number_example


def _number_example(setting: "NumberSetting") -> str:
    found = _MORE_LIMIT_EXAMPLE.get(getattr(setting, "key", ""))
    return found[0] if found else _number_example_live(setting)


_explain_setting_words_live = explain_setting_words


def explain_setting_words(found: dict) -> str:
    key = str((found or {}).get("key") or "")
    if str((found or {}).get("kind") or "") == "number" and key in _MORE_LIMIT_EXAMPLE:
        setting = next((n for n in NUMBER_SETTINGS if n.key == key), None)
        if setting is not None and not setting.is_switch():
            label = _number_label(setting)
            example, span = _MORE_LIMIT_EXAMPLE[key]
            return (f'"{setting.title()}" is a number in {_section_place("limits")}. '
                    f'{_now_phrase(current_value(setting))} Say "set {label} to '
                    f'{example}" and I will show you the change on a card first. '
                    f'It can be {span}.')
    return _explain_setting_words_live(found)


# --------------------------------------------------------------------------
# A card first for a change asked for in chat (2026-12-15)
# --------------------------------------------------------------------------
# The owner's decision of 2026-12-15 (decisions.d/2026-12-15-setting-change-
# cards.md): a setting changed BY ASKING shows a card in both directions, except
# (his choice of 2026-12-24) the OFF direction of the switches in `_OFF_AT_ONCE`.
# The direction that loosens already raises its own card inside its own module and
# keeps it. The direction that tightens used to apply at once with a line of
# text; asked for in chat (typed or Live) it now shows a card first naming the
# setting, the value now and the value asked for, and nothing is written until
# the owner approves it. A tap on the Settings screen itself is unchanged: that
# tap is already the owner's own deliberate choice.
#
# The card is `change_own_config`, the existing action for exactly this class
# of change (the model's change_setting tool is gated on it too), so there is
# no new tier, no new page row and no new card wording; the prompt carries the
# setting and both values. When a row's own setter is KNOWN to raise its own
# card in this direction, this one is not added, so a loosening never shows
# two cards. Anything not known to card itself gets this one: a mistake in
# that list can only add a card, never take one away.

#: On/off rows whose own setter raises an approval card on the way ON (each
#: setter's docstring says so: "OFF at once, ON is ONE approval card").
_CARDS_ITSELF_ON = frozenset({
    # The three learning switches: jarvis_auto_learn raises each one's own card
    # on the way ON. Without them here the owner got a generic settings card
    # first and the real one after it (field test 2026-12-31).
    "background_learning", "learn_sensitive_topics", "learn_paraphrase",
    "screenshot_search",
    "handsfree", "web_search", "web_archive", "sandbox_exec", "media_index", "big_coder",
    "better_voice", "talk_to_type", "voice_check_locked", "chat_history", "chat_topic_notes", "email_notes",
    "wifi_auto_reconnect", "price_radar", "product_check", "vault_organizer",
    "file_cleaner",
})

#: Switches where OFF only takes something away from what Atlas may do, so "off" asked
#: in chat happens at once (the owner's choice of 2026-12-24). A switch NOT named here
#: keeps its card when turned off - a safeguard (asking first, quiet hours, a way to
#: stop a job) or anything nobody has judged yet.
_OFF_AT_ONCE = frozenset("""
    background_learning learn_sensitive_topics learn_paraphrase lights_without_card prompt_coach
    handsfree worth_cards fade_unused merge_repeats jarvis_calendar web_search web_archive
    chat_topic_notes email_notes
    smartwatch_notifications phone_notifications screen_picture headless_browser sandbox_exec
    media_index pictures briefing_senders big_coder pc_alarm_sounds pc_reminder_sounds
    pc_briefing_notification pc_handoff_notification pc_setup_notification full_tool_list
    steady_tool_picking say_missed_tool
    model_switch_every_time live_wake_alone_starts forms_after_search website_logins auto_tools
    live_view background_web_jobs pay_saved_card keep_next_model_ready humor match_style
    read_moment pick_up learn_corrections follow_through voice_follows_face better_voice
    one_moment talk_to_type voice_check_locked chat_history write_like_me big_model
    big_model_wiki big_model_deep_questions second_card_combined second_card_suggest_struggle
    second_card_suggest_correction wifi_auto_reconnect price_radar product_check vault_organizer
    timeline_chats timeline_habits timeline_mood show_where_enabled routines_enabled pr_worker
    gap_watch chat_continue_suggestions chat_tidy_weekly feature_questions tool_ideas
    call_recording call_recording_keep_audio checkin_list search_everywhere_chats
    search_everywhere_facts search_everywhere_files search_everywhere_notes chat_fullness_line
    voice_on_graphics_card voice_graphics_card_auto live_early_start live_say_failures
    memory_people upload_resume helpers_cloud_help file_cleaner screenshot_search job_helper story_backup
""".split())


def _limit_cards_itself(setting) -> bool:
    """A web switch whose Limits row raises its own card when turned ON (field
    test 2026-12-24 round 3: one switch, two cards)."""
    key = _WEB_LIMIT.get(getattr(setting, "key", ""))
    if not key:
        return False
    try:
        import jarvis_limits as JL
        return JL.find(key).loosening == "up"
    except Exception:                       # noqa: BLE001 - keep the chat card
        return False


#: The gate action and the words used when it cannot ask or is refused.
CHAT_CHANGE_ACTION = "change_own_config"
_CHAT_CARD_FAILED = ("I could not put that change to you on a card just now, so "
                     "nothing was changed.")
_CHAT_CARD_REFUSED = {
    "denied": "You said no, so nothing was changed.",
    "timed_out": "The card was not answered in time, so nothing was changed.",
}


def _stored_from_setter(setting, value):
    """The inverse of `limit_setter_value`: a value as `setting.set` takes it,
    in the unit the Limits file keeps."""
    row = setting.limit()
    if row is None or row.kind in ("bool", "time"):
        return value
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return value
    if getattr(setting, "key", "") in MORE_LIMIT_KEYS:
        per = _LIMIT_UNIT_SECONDS.get(row.unit)
        if per:
            value = value / per
    elif row.unit == "milliseconds":
        value = value * 1000.0
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return value


def _number_chat_change(setting, value):
    """(needs our card, words now, words asked for) for a Limits row."""
    import jarvis_limits as JL
    row = setting.limit()
    if row is None:
        return False, "", ""
    now = JL.value_of(row)
    want = _stored_from_setter(setting, value)
    if row.kind == "bool":
        want = bool(want)
        if not want and setting.key in _OFF_AT_ONCE:
            return False, "", ""
    try:
        if want == now:
            return False, "", ""
        own_card = JL._must_ask(row, now, want)
    except TypeError:
        return True, str(row.words(now)), str(value)
    return (not own_card), str(row.words(now)), str(row.words(want))


def chat_title(setting) -> str:
    """The setting's name as a settings card says it."""
    title = setting.title() if callable(getattr(setting, "title", None)) else (
        setting.names[0] if getattr(setting, "names", ()) else setting.key)
    title = str(title)
    return title[:1].upper() + title[1:]


def chat_title_for_key(key: str) -> str:
    """`chat_title` of the setting called `key`, or "" for no such setting."""
    for table in (BOOL_SETTINGS, CHOICE_SETTINGS, NUMBER_SETTINGS):
        for setting in table:
            if setting.key == key:
                return chat_title(setting)
    return ""


def chat_change_needs_card(setting, value) -> tuple:
    """(needs a card first, the value now in words, the value asked for in
    words) for one change asked for in chat. False when the row's own setter
    already asks in this direction, or when nothing would change."""
    if isinstance(setting, NumberSetting):
        return _number_chat_change(setting, value)
    if isinstance(setting, BoolSetting):
        now = current_value(setting)
        want = (setting.on_word if value else setting.off_word)
        if now == want:
            return False, "", ""
        if not value and setting.key in _OFF_AT_ONCE:
            return False, "", ""
        if value and (setting.key in _CARDS_ITSELF_ON or _limit_cards_itself(setting)):
            return False, "", ""
        return True, str(now or "unknown"), want
    if isinstance(setting, ChoiceSetting):
        now = setting.now()
        if now is not None and str(now) == str(value):
            return False, "", ""
        return True, str(now or "unknown"), str(value)
    return False, "", ""


#: A stand-in for the gate, for a test that checks a setter's wiring and not
#: the card (test_chat_change_card.py proves the card). None in use. Called as
#: (action, detail, prompt) and answers the gate's verdict, or None to go on.
CHAT_CARD_GATE: Optional[Callable] = None


def _chat_card_gate(action: str, detail: dict, prompt: str):
    if CHAT_CARD_GATE is not None:
        return CHAT_CARD_GATE(action, detail, prompt)
    import jarvis_limits as JL
    if JL._tier(action) == "auto":
        return None                         # the owner's own tier: no card
    return JL._gate(action, detail, prompt)


#: How long a chat turn waits for its card. The phone gives up on a silent chat
#: after 90 seconds and says Atlas took too long (field test 2026-12-23: a Deny
#: tapped after 130 seconds), so the answer goes out well before that.
CHAT_CARD_WAIT_SECONDS = 60.0
#: Said in the past tense of what was done, so it stays true after the card is
#: answered: the chat keeps this line, and "still waiting" was still on screen
#: after a Deny (field test 2026-12-31).
CHAT_CARD_STILL_WAITING = ("I put that change on a card in your approvals list. Nothing "
                           "changes unless you approve it.")
_APPROVED_LATE = threading.local()


def chat_change_card(setting, value, again: Optional[Callable] = None) -> str:
    """Put one chat-asked change to the owner on a card first.

    "" means go ahead (approved, not needed, or the owner's own tier for this
    action is auto); otherwise the sentence to answer with, and nothing has
    been written.

    With `again` (the change, run once more from the start) the answer does not
    wait past `CHAT_CARD_WAIT_SECONDS`; a yes given later runs `again`."""
    if getattr(_APPROVED_LATE, "yes", False):
        return ""
    try:
        needs, was, now = chat_change_needs_card(setting, value)
    except Exception:                       # noqa: BLE001 - never guess a direction
        needs, was, now = True, "", str(value)
    if not needs:
        return ""
    title = chat_title(setting)
    if was:
        prompt = (f"{title}: change it from {was} to {now}? Nothing changes "
                  f"until you approve it.")
    else:
        prompt = f"{title}: change it to {now}? Nothing changes until you approve it."
    detail = {"text": prompt, "what": str(title).lower(), "was": was, "now": now,
              "setting": setting.key, "asked_in_chat": True,
              "leaves_this_pc": False}
    if again is None:
        return _chat_card_answer(detail, prompt)
    answer: list = []
    gave_up = threading.Event()
    done = threading.Event()
    lock = threading.Lock()

    def ask() -> None:
        said = _chat_card_answer(detail, prompt)
        with lock:
            answer.append(said)
            done.set()
            late = gave_up.is_set()
        if late and not said:
            _APPROVED_LATE.yes = True
            try:
                again()
            finally:
                _APPROVED_LATE.yes = False

    # The turn's own context (Incognito and the like) goes with it.
    threading.Thread(target=contextvars.copy_context().run, args=(ask,),
                     daemon=True, name="jarvis-chat-card").start()
    done.wait(CHAT_CARD_WAIT_SECONDS)
    with lock:
        if answer:
            return answer[0]
        gave_up.set()
    return CHAT_CARD_STILL_WAITING


def _chat_card_answer(detail: dict, prompt: str) -> str:
    """Ask, wait, and say "" for go ahead or why not."""
    try:
        verdict = _chat_card_gate(CHAT_CHANGE_ACTION, detail, prompt)
    except Exception:                       # noqa: BLE001 - said, never swallowed
        return _CHAT_CARD_FAILED
    if verdict is None:
        return ""
    import jarvis_limits as JL
    if JL._person_said_yes(verdict):
        return ""
    return _CHAT_CARD_REFUSED.get(getattr(verdict, "outcome", None),
                                  "That was not approved, so nothing was changed.")


#   "Atlas" in a setting's name, and a Limits row is not its neighbour
#   (2026-12-20, the settings review)
# --------------------------------------------------------------------------
#
# APPENDED AT THE END ON PURPOSE: about twenty open pull requests edit this
# file, and the end is the one place none of their hunks claim.
#
# 1. THE ATLAS NAME. The product is Atlas (the owner's ruling of 2026-11-18),
#    but twelve rows still spell a name "Jarvis ..." with no Atlas twin, so
#    "set when Atlas Live ends to Windows lock" named nothing while the Jarvis
#    sentence worked. The exact finders below accept the Atlas spelling of any
#    Atlas name: a sentence that already matches is untouched, and only a miss
#    is tried again with "atlas" read as "jarvis". The row tables and their
#    first names are unchanged, so nothing that pins them moves.
#
# 2. A LIMITS ROW IS NOT ITS NEIGHBOUR. The tolerant matcher accepts words that
#    CONTAIN a switch's whole name, so "keep Atlas quiet during my hours" - the
#    Limits row "Keep Atlas quiet during my hours", word for word - contained
#    "quiet hours" and turned on the PC's notification quiet hours instead. A
#    sentence that IS another Limits row's own title now names no switch here:
#    it is refused (the model is told it cannot change it this way), never
#    turned into a different setting.

_ATLAS_WORD = re.compile(r"\batlas('s|s)?\b")


def _jarvis_twin(words: str) -> str:
    return _ATLAS_WORD.sub(lambda m: "jarvis" + (m.group(1) or ""),
                           " ".join(str(words or "").lower().split()))


def _with_atlas_twin(finder):
    def find(words):
        got = finder(words)
        if got is None:
            twin = _jarvis_twin(words)
            if twin and twin != " ".join(str(words or "").lower().split()):
                got = finder(twin)
        return got

    find.__name__ = finder.__name__
    find.__doc__ = finder.__doc__
    find.__wrapped__ = finder
    return find


for _finder_name in ("find_bool_setting", "find_choice_setting", "find_number_setting",
                     "find_app_setting", "find_section"):
    if _finder_name in globals():
        globals()[_finder_name] = _with_atlas_twin(globals()[_finder_name])


def _limits_row_named(words: str):
    """The `jarvis_limits` row whose own title `words` is, or None."""
    try:
        import jarvis_limits as JL
    except Exception:                       # noqa: BLE001 - older PC
        return None
    text = _setting_words(_jarvis_twin(words))
    if not text:
        return None
    for row in tuple(getattr(JL, "LIMITS", ()) or ()):
        title = re.sub(r"\(on your pc\)", " ", str(getattr(row, "title", "")).lower())
        if title and _setting_words(_jarvis_twin(title)) == text:
            return row
    return None


def _not_a_neighbouring_limit(finder, linked):
    def find(words):
        got = finder(words)
        if got is None:
            return None
        row = _limits_row_named(words)
        if row is not None and row.key != linked(got):
            return None
        return got

    find.__name__ = finder.__name__
    find.__doc__ = finder.__doc__
    find.__wrapped__ = finder
    return find


#: The web task switches are the `jarvis_limits` rows of the same words, under
#: the rows' own `web_` keys.
_WEB_LIMIT = {
    "forms_after_search": "web_book_after_search",
    "website_logins": "web_site_logins",
    "auto_tools": "web_auto_tools",
    "live_view": "web_live_view",
    "background_web_jobs": "web_background",
    "app_control_pc": "app_control",
    "pay_saved_card": "web_pay_saved_card",
}
find_bool_setting_words = _not_a_neighbouring_limit(
    find_bool_setting_words,
    lambda b: _NOTIFY_LIMIT.get(b.key) or _WEB_LIMIT.get(b.key, b.key))
find_number_setting_words = _not_a_neighbouring_limit(
    find_number_setting_words, lambda n: n.limit_key)
find_choice_setting_words = _not_a_neighbouring_limit(
    find_choice_setting_words, lambda c: c.key)
#   The phone's own settings, by asking (2026-12-20, the settings review)
# --------------------------------------------------------------------------
#
# The review found about fifteen settings the phone keeps for itself with no
# chat or Live path at all - interrupting Atlas, what Live does when you talk
# over it, vibration, full-screen Live, update checks - and one the desktop
# keeps too (when a new conversation starts). The owner chose to bring them in
# ("7b", 2026-12-20). They are APP settings like the theme: the PC changes
# nothing, the answer names the wish in X-Jarvis-Route's `app_setting`, and the
# app that asked applies it through the same code its Settings screen uses
# (AppSettingRoute.kt `PHONE_KEYS`, app-settings-route.js `PC_KEYS`).
#
# Left out on purpose: the quick tile and Home widget slots (several values at
# once - Settings is clearer), and nothing here touches security, so none of
# these rows asks for the fingerprint.
#
# APPENDED AT THE END ON PURPOSE (about twenty open pull requests edit this
# file); the lookup tables are rebuilt from the longer tuple below.

_PHONE_ONLY_APP_SETTINGS: tuple = (
    AppSetting("interrupt", "Interrupting Atlas", (APP_PHONE,),
               ("interrupting atlas", "interrupting", "interrupting atlas while it talks",
                "interrupting atlas on this phone", "talking over atlas", "barge in",
                "interrupt atlas while it talks", "interrupt by voice"),
               choices=(("by voice", "voice"), ("voice", "voice"),
                        ("talking over it", "voice"), ("by button", "tap"),
                        ("by button only", "tap"), ("button only", "tap"), ("tap", "tap"),
                        ("off", "off"), ("never", "off"), ("don't interrupt", "off")),
               on_value="voice", off_value="off",
               noun="interrupting Atlas"),
    AppSetting("live_talk_over", "When you talk over Atlas in Live", (APP_PHONE,),
               ("when i talk over atlas in live", "talking over atlas in live",
                "what live does when i talk over it", "live talk over",
                "when i talk over atlas", "the live barge in style"),
               choices=(("pause", "pause"), ("pause at once", "pause"),
                        ("go quiet", "pause"), ("stop talking", "pause"),
                        ("lower its voice first", "lower"), ("lower its voice", "lower"),
                        ("lower", "lower"), ("quieter", "lower"), ("keep talking quietly", "lower")),
               noun="what Live does when you talk over Atlas"),
    AppSetting("haptics", "Vibration", (APP_PHONE,),
               ("vibration", "vibrations", "the vibration", "haptics", "the haptics",
                "haptic feedback", "the haptic feedback", "vibration strength",
                "the vibration strength", "how strongly the phone buzzes", "buzzing"),
               choices=(("off", "off"), ("none", "off"), ("light", "light"),
                        ("gentle", "light"), ("soft", "light"), ("normal", "normal"),
                        ("medium", "normal"), ("default", "normal"), ("strong", "strong"),
                        ("high", "strong"), ("stronger", "strong")),
               on_value="normal", off_value="off",
               noun="vibration"),
    AppSetting("activity_panel", "Live activity panel", (APP_PHONE,),
               ("the activity panel", "activity panel", "the live activity panel",
                "live activity panel", "the work panel"),
               choices=(("off", "off"), ("never", "off"), ("driving devices", "devices"),
                        ("devices", "devices"), ("when atlas drives a device", "devices"),
                        ("any work", "always"), ("always", "always"), ("all work", "always")),
               on_value="devices", off_value="off",
               noun="the live activity panel"),
    # The phone's connection (2026-12-26, the owner's "Build the adaptive
    # ping"): off keeps the usual 20-second ping at all times.
    AppSetting("idle_ping", "Ping less often when the phone is idle", (APP_PHONE,),
               ("ping less often when idle", "the idle ping", "idle ping",
                "the adaptive ping", "adaptive ping", "the idle phone ping",
                "how often the phone is pinged when idle"),
               choices=(("off", "off"), ("never", "off"), ("on", "60s"),
                        ("45 seconds", "45s"), ("45s", "45s"),
                        ("60 seconds", "60s"), ("60s", "60s"), ("1 minute", "60s"), ("a minute", "60s"),
                        ("2 minutes", "2m"), ("two minutes", "2m"), ("2m", "2m")),
               on_value="60s", off_value="off",
               noun="pinging an idle phone less often"),
    # Battery saving on the phone (2026-12-26, the owner's "All of the above
    # with flexibility on any of them"). Phone app net/BatteryRules.
    AppSetting("battery_notice", "Tell me when Battery Saver affects Atlas", (APP_PHONE,),
               ("the battery saver notice", "battery saver notice", "the battery saver warning",
                "battery saver warnings"),
               noun="telling you when Battery Saver affects Atlas"),
    AppSetting("battery_update_check", "Remind me about battery settings after an update",
               (APP_PHONE,),
               ("the battery settings reminder", "battery settings reminders",
                "the reminder to check battery settings"),
               noun="reminding you to check the battery settings"),
    AppSetting("battery_mode", "Battery saving mode", (APP_PHONE,),
               ("battery saving mode", "atlas battery saving", "the battery saving mode",
                "battery mode"),
               choices=(("off", "off"), ("never", "off"), ("on", "saver"),
                        ("with battery saver", "saver"), ("when battery saver is on", "saver"),
                        ("low battery", "low"), ("also on low battery", "low"),
                        ("under 30 percent", "low")),
               on_value="saver", off_value="off",
               noun="Atlas's battery saving mode"),
    AppSetting("battery_pause_wake", "Pause Hey Atlas while saving battery", (APP_PHONE,),
               ("pausing hey atlas to save battery", "pause hey atlas while saving battery",
                "pause the wake word to save battery"),
               noun="pausing \"Hey Atlas\" while saving battery"),
    AppSetting("offline_retry", "Longest wait between tries while my PC is off", (APP_PHONE,),
               ("the offline retry wait", "how often the phone retries my pc",
                "trying less often when my pc is off", "retrying while my pc is off"),
               choices=(("off", "30s"), ("30 seconds", "30s"), ("30s", "30s"), ("on", "5m"),
                        ("2 minutes", "2m"), ("two minutes", "2m"), ("2m", "2m"),
                        ("5 minutes", "5m"), ("five minutes", "5m"), ("5m", "5m")),
               on_value="5m", off_value="30s",
               noun="trying less often while your PC is off"),
    AppSetting("free_ai_memory", "Free the phone's model when memory is low", (APP_PHONE,),
               ("freeing the phone model when memory is low", "free memory when low",
                "unloading the phone model on low memory"),
               noun="freeing the phone's model when memory is low"),
    AppSetting("download_resume", "Resume model downloads", (APP_PHONE,),
               ("resuming downloads", "resume downloads", "download resume",
                "resuming model downloads"),
               noun="resuming model downloads"),
    AppSetting("idle_new", "A new conversation starts after", (APP_PC, APP_PHONE),
               ("a new conversation starts after", "when a new conversation starts",
                "when a new chat starts", "the new chat wait", "the new conversation wait",
                "starting a new chat when idle", "starting a new conversation when idle",
                "the idle new chat time"),
               choices=(("30 minutes", "30m"), ("half an hour", "30m"), ("30m", "30m"),
                        ("10 minutes", "10m"), ("ten minutes", "10m"), ("10m", "10m"),
                        ("1 hour", "1h"), ("an hour", "1h"), ("one hour", "1h"), ("1h", "1h"),
                        ("4 hours", "4h"), ("four hours", "4h"), ("4h", "4h"),
                        ("never", "never"), ("off", "never")),
               on_value="30m", off_value="never",
               noun="when a new conversation starts"),
    AppSetting("wake_away", "Listen while my PC is off", (APP_PHONE,),
               ("listen while my pc is off", "listening while my pc is off",
                "listening while the pc is off", "hey atlas while my pc is off",
                "the wake word while my pc is off"),
               noun="listening for \"Hey Atlas\" while your PC is off"),
    AppSetting("quick_stop", "Quick phrase \"Stop\"", (APP_PHONE,),
               ("quick stop", "the quick stop", "quick phrase stop", "the quick phrase stop",
                "saying stop without hey atlas", "the stop phrase"),
               noun="the quick phrase \"Stop\""),
    AppSetting("update_checks", "Check for new versions", (APP_PHONE,),
               ("update checks", "the update checks", "checking for updates",
                "check for new versions", "checking for new versions",
                "update notifications"),
               noun="checking for new versions"),
    AppSetting("live_look", "How Live looks", (APP_PHONE,),
               ("how live looks", "the live look", "live layout", "the live layout",
                "the live screen", "full screen live", "live full screen"),
               choices=(("full screen", "full"), ("full", "full"), ("fullscreen", "full"),
                        ("classic", "classic"), ("the old look", "classic"), ("boxed", "classic")),
               on_value="full", off_value="classic",
               noun="how Live looks"),
)

# The three Quick Settings tiles (2026-12-24): a field test found a tile could
# not be changed by asking, and the answer claimed it had. Each value is a
# `TileAction` the phone knows (data/QuickTiles.kt), plus "none"; all of them
# are one tap in the app already, so no card and no fingerprint.
_TILE_CHOICES = (
    ("nothing", "none"), ("none", "none"), ("empty", "none"),
    ("focus session", "focus"), ("focus", "focus"), ("a focus session", "focus"),
    ("10 minute timer", "timer"), ("10 min timer", "timer"), ("ten minute timer", "timer"),
    ("a 10 minute timer", "timer"), ("timer", "timer"),
    ("open briefing", "brief_me"), ("briefing", "brief_me"), ("brief me", "brief_me"),
    ("stop everything", "stop_everything"),
    ("play pause", "pc_play_pause"), ("play/pause", "pc_play_pause"),
    ("play pause pc", "pc_play_pause"), ("play/pause pc", "pc_play_pause"),
    ("play or pause the pc", "pc_play_pause"),
)
_PHONE_ONLY_APP_SETTINGS = _PHONE_ONLY_APP_SETTINGS + tuple(
    AppSetting(f"quick_tile_{n}", f"Quick tile {n}", (APP_PHONE,),
               (f"quick tile {n}", f"quick settings tile {n}", f"tile {n}",
                f"the quick tile {n}", f"quick tile {word}", f"tile {word}"),
               choices=_TILE_CHOICES, off_value="none", noun=f"quick tile {n}")
    for n, word in ((1, "one"), (2, "two"), (3, "three")))

APP_SETTINGS = APP_SETTINGS + _PHONE_ONLY_APP_SETTINGS
_APP_BY_KEY = {a.key: a for a in APP_SETTINGS}
_APP_BY_ROW = {a.pc_row: a for a in APP_SETTINGS if a.pc_row}


def app_setting_tool_words(words: str) -> Optional[str]:
    """For the model's settings tool: the plain answer when `words` name one of
    the settings an app keeps itself, or None.

    The tool cannot change these - the app applies the change from the answer's
    route, which is sent before a model turn runs - so it says which sentence
    does, instead of the general "cannot change" list (2026-12-20, the settings
    review). Exact names after filler is removed; never a guess."""
    text = _setting_words(words)
    if not text:
        return None
    found = [a for a in APP_SETTINGS
             if any(_setting_words(n) == text for n in a.names)]
    if len(found) != 1:
        return None
    a = found[0]
    where = " and ".join(_APP_WORDS[x] for x in a.apps)
    if a.choices:
        say = f"set {a.names[0]} to {a.value_words(a.choices[0][1])}"
    else:
        say = f"{a.say_on()}\" or \"{a.say_off()}"
    return (f"\"{a.label}\" is kept by {where} itself, so this tool cannot change it "
            f"and nothing was changed. Tell the owner to say \"{say}\" - typed or in "
            "Live - and the app that keeps it changes it.")


# The phone's lock for Atlas (2026-12-26, the owner: fingerprint, the phone's
# own lock, or an Atlas PIN or pattern, changeable by asking where that is
# safe). The PC changes nothing and never sees a PIN: the phone asks for its
# CURRENT lock before any change, and a new PIN or pattern is typed there.
_PHONE_LOCK_SETTINGS: tuple = (
    AppSetting("unlock_method", "What counts as you", (APP_PHONE,),
               ("what counts as me", "what counts as you", "the atlas lock",
                "atlas lock", "the unlock method", "unlock method",
                "how atlas checks it is me", "how atlas checks it's me"),
               choices=(("same as this phone", "phone"), ("same as my phone", "phone"),
                        ("the phone's lock", "phone"), ("fingerprint only", "fingerprint"),
                        ("just my fingerprint", "fingerprint"),
                        ("atlas pin", "atlas_pin"), ("its own pin", "atlas_pin"),
                        ("atlas pattern", "atlas_pattern"),
                        ("its own pattern", "atlas_pattern")),
               noun="what counts as you"),
    # "When I call the assistant (power button)" (2026-12-31). The phone only:
    # the PC has no such button. "Turn on/off the small panel" are the old
    # switch's sentences. The phone itself asks for its fingerprint or PIN when
    # the new choice opens the microphone and the old one did not.
    AppSetting("assistant_call", "When I call the assistant (power button)", (APP_PHONE,),
               ("what the power button does", "the power button", "power button",
                "the assistant button", "assistant button",
                "what happens when i call the assistant", "when i call the assistant",
                "the small panel", "small panel", "the atlas panel", "atlas panel",
                "the atlas panel over other apps", "the pop up", "the popup",
                "the pop-up", "pop-up"),
               choices=(("small panel", "listen"), ("the small panel", "listen"),
                        ("a small panel", "listen"), ("panel", "listen"),
                        ("listen", "listen"), ("atlas live", "live_background"),
                        ("live", "live_background"),
                        ("start atlas live", "live_background"),
                        ("live screen", "live_screen"), ("the live screen", "live_screen"),
                        ("open atlas", "chat"), ("just open atlas", "chat"),
                        ("just open the app", "chat"), ("open the app", "chat")),
               on_value="listen", off_value="chat",
               noun="what the power button does"),
)

APP_SETTINGS = APP_SETTINGS + _PHONE_LOCK_SETTINGS
_APP_BY_KEY = {a.key: a for a in APP_SETTINGS}
_APP_BY_ROW = {a.pc_row: a for a in APP_SETTINGS if a.pc_row}
