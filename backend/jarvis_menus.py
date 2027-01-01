"""jarvis_menus.py - "Show or hide menus": the ONE list of menus both apps may
hide or fold away, the feature groups, the never-hideable list, the words, and
a small reference state machine (docs/MENU-VISIBILITY-DESIGN.md, the owner's
decision of 2026-09-30; docs/JARVIS-API.md section 109).

NEW MODULE, shipped whole, NO PATCH and NO ROUTE. Hiding is per device: each app
keeps its own set of hidden and folded ids (the desktop in localStorage, the
phone in SharedPreferences). Nothing about menus is sent anywhere, so there is
no HTTP route, no approval card and nothing on jarvis_gate.py. This module is
read by exactly three things:

  * jarvis_quick.py - "hide the finance menu" / "show the quiz menu" / "collapse
    the goals menu" / "show everything", answered with no model. The reply is the
    same for every device (the backend does not know which app asked), and the
    answer's X-Jarvis-Route carries `menu_visibility: {"action", "target"}` so
    each app that hears it applies it to itself.
  * tools/gen_menu_cases.py - writes the shared fixture menu-cases.json for the
    desktop and the phone (ids, groups, never-hideable list, words, defaults,
    migration rules, worked cases of the state machine below), so neither app
    can carry a different list.
  * tools/check_registry_phone.py - the reverse check (the parity audit of
    2026-10-10). It fails when an id this file calls desktop-only is one the
    phone really has, when a desktop-only id has no recorded reason, and when
    this file and jarvis_settings_registry.py disagree about the same section.

WHAT `apps` MEANS, AND WHAT IT DOES NOT. It says which app HAS the feature, not
which app draws a row the owner can hide. The two came apart in eight places
the parity audit of 2026-10-10 found - `settings.animal-options`,
`settings.briefing-settings`, `settings.voices`, `settings.updates`,
`settings.about`, `brain.history.tags`, `brain.work.undo` and
`brain.work.activity` were all marked desktop-only while the phone really drew
them - and "desktop-only" in these files is read by people as "the phone does
not have this", which is how a real gap hides behind a wrong row.

So a feature both apps have but with no separate phone row is written as BOTH
with `hide=False` and a `why` naming the phone menu that hides it instead (the
phone's "Updates" is a row of Platform checks; its "Animal options" is inside
Appearance). That keeps `apps` honest AND keeps the phone from growing a hide
row that hides nothing. A `(DESKTOP,)` id must have a reason the phone lacks
it, recorded in tools/check_registry_phone.py's PHONE_LACKS.

WHAT HIDING IS: hiding only tidies. Nothing is turned off; the feature still
works when the owner asks Atlas. A menu has two independent states -
HIDDEN (gone from the rail / list / jump links) and COLLAPSED (header stays,
body folds to a line).

IDS (design section 5): stable, lower-case, never reused, never renamed. The
design wrote "dot-free" and then gave dotted examples (`settings.voice`,
`brain.work.quiz`, `group.study`); the examples are followed, because the
desktop already carries `data-menu-id="brain.memory.topics"`,
`"brain.work.retirement"` and `"brain.projects.progress"`. ONE id means ONE
feature: where both apps have the feature it has the same id, even if the phone
draws it somewhere else (the phone's Second graphics card is a Brain plate but
keeps the id `settings.second-card`); `apps` says which app has it.

NEVER HIDEABLE (design section 5, the fixed list): approvals; security, App
lock; "What asks first"; the connection and the stale-link banner (rule 4);
crisis help; Stop everything; Settings and Help themselves; the "Show or hide
menus" control; Trust and Watch on the Brain rail. A few more are kept visible
because hiding them could strand something (Devices - removing a lost phone;
Coming up - a due reminder; facts waiting for a yes). Every one is in NEVER_HIDE with its reason, and a test in each app
fails the build if one is ever put on the hideable list.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Optional

VERSION = 1

#: The two apps. "both" is written as ("desktop", "phone").
DESKTOP = "desktop"
PHONE = "phone"
BOTH = (DESKTOP, PHONE)


@dataclass(frozen=True)
class Menu:
    id: str
    title: str                      # the words in the Show-or-hide list
    about: str                      # one line under the title
    apps: tuple = BOTH
    area: str = "settings"          # settings | brain | entry | safety
    view: str = ""                  # for area "brain": the desktop rail view (memory, work ...)
    group: Optional[str] = None     # a feature group id, without the "group." prefix
    parent: Optional[str] = None    # a menu that contains this one (hidden with it)
    hide: bool = True               # False: never hideable (then `why` says why)
    collapse: bool = True           # False: cannot be folded (its body may hold a warning)
    why: str = ""                   # the reason, for a menu that stays visible
    names: tuple = ()               # what the owner may call it ("the quiz menu")
    kind: str = "card"              # card | tab | plate | row | entry | answer


@dataclass(frozen=True)
class Group:
    id: str                         # without the "group." prefix
    title: str
    about: str
    names: tuple = ()


def _m(id, title, about, apps=BOTH, **kw) -> Menu:
    return Menu(id=id, title=title, about=about, apps=tuple(apps), **kw)


# --------------------------------------------------------------------------
#   The groups (design section 4). Members are the menus whose `group` names
#   it. A group with no member in an app is not listed there.
#
#   The "home" group was removed 2026-10-08 (the cohesion audit of that day):
#   it had the name "Home" and the aliases "home"/"smart home" but NO member in
#   either app, so "hide the home menu" could only ever answer "There is no
#   Home menu yet." - a group id and two spoken names for nothing, and the
#   stored-state machinery (sanitize, hidden_count) carried it too. Every group
#   below has a member today; a stored "group.home" is now simply a stale id
#   and is dropped silently, like any other id that is gone.
# --------------------------------------------------------------------------
GROUPS: tuple = (
    Group("study", "Study", "Quiz and Review decks.", ("study", "studying")),
    Group("goals-projects", "Goals and projects", "Goals, Projects and Progress.",
          ("goals and projects", "goals & projects", "projects and goals")),
    Group("graphics-cards", "Graphics cards",
          "Hardware, the second card's switches and the big model.",
          ("graphics cards", "graphics card", "gpu", "gpus")),
    Group("chatbots", "Chatbots", "Talk to a chatbot for me, and customer-support chats.",
          ("chatbots", "chatbot")),
    Group("finance", "Finance", "Spending summaries and the retirement what-if.",
          ("finance", "finances", "money and spending")),
)

# --------------------------------------------------------------------------
#   The menus. Order is the order the Show-or-hide list draws them.
#   "settings.*"  - Settings cards (desktop) / Settings rows (phone), and the
#                   phone's Brain plates for the same features (see module doc)
#   "brain.tab.*" - the desktop's Brain rail
#   "brain.<view>.*" - Brain cards / plates
#   "entry.*"     - a button or row that only leads to another screen
# --------------------------------------------------------------------------
MENUS: tuple = (
    # ---- Settings ------------------------------------------------------
    _m("settings.connection", "Connection",
       "The pairing key, the server address and the link status.",
       hide=False, collapse=False, kind="card",
       why="Acting is blocked when the link is stale (rule 4), so its status is always visible.",
       names=("connection", "connection settings", "pairing", "the server address")),
    # "Set up Atlas" (the parity audit of 2026-10-10). This card, "Starting
    # Atlas for you" and "Hang and crash notes" were the three of the audit's
    # FOUR cards that appeared in no registry that tools/check_feature_list.py
    # reads (`settings.notifications`, the fourth, is below and is the one the
    # audit's GAP list came from). They are all here now, desktop-only and with
    # the reason written down, so their absence from the phone is a recorded
    # decision rather than silence - and `tools/check_registry_phone.py` fails
    # if a future card is left out of the registry again.
    _m("settings.first-run", "Set up Atlas",
       "The first-run card: the five choices that matter on a new install.", (DESKTOP,),
       hide=False, collapse=False,
       why="Desktop only, and never hideable: it is the page a new owner meets first.",
       names=("set up atlas", "first run setup", "the setup page",
              "getting started with atlas")),
    # "First-time setup" (S2, 2026-10-20; JARVIS-API section 147): the fourteen
    # questions in one card, with the read-only plan before anything is applied.
    # A MENU on BOTH apps, and never hideable - like "Set up Atlas" above, it
    # is a start-here card. The phone's row is the same questions and the same
    # read-only plan (its changes are applied on the PC, ARCHITECTURE section
    # 8), so the phone really has this menu; being never-hideable is the same
    # answer on both apps.
    _m("settings.setup-questionnaire", "First-time setup",
       "Fourteen questions about how you want Atlas to behave, with a read-only plan before anything is applied.",
       hide=False, collapse=False,
       why="Never hideable on either app: it is a start-here setup card. The phone's row is the read-only plan; the changes are applied on the PC.",
       names=("first time setup", "the setup questionnaire", "the setup questions")),
    # "All features and abilities" (2026-10-22, #749): the phone's read-only,
    # searchable directory of all 140 features. PHONE only: the desktop's own
    # card has no `<section class="card" id>` (it is a generated index, not a
    # settings section), so there is no desktop menu id to give; the desktop
    # page shows it unconditionally. NEVER hideable, for the same reason the
    # safety rows are: it is the phone's built-in map of where every feature and
    # setting lives, so hiding it would strand the way to find the rest (the
    # screen keeps its Settings search too, but the map is the guarantee). Row
    # kind with no fold: it is a list, not a card body to collapse into a
    # heading. "feature list" has no menu-id feature row to cover it, and that
    # is the truthful shape: the directory is navigation, not an ability.
    _m("settings.all-features", "All features and abilities",
       "Every ability Atlas has, in the PC's own words, and where to change it.",
       (PHONE,), kind="row", collapse=False, hide=False,
       why="Never hideable: it is the phone's map of where every feature and setting lives, so hiding it would strand the way to find the rest.",
       names=("all features and abilities", "all features", "abilities and commands",
              "the feature directory")),
    # "Atlas Calendar" (2026-10-29, the owner's ask: a full calendar of
    # Atlas's own, ON by default and "disableable in Settings"). PHONE ONLY for
    # this slice, like the row above: the phone's Settings row
    # (SettingsScreen.kt, item "calendar"; CalendarSettingsPlate.kt) holds the
    # feature's own ON/OFF switch, and `jarvis_settings_registry.SECTIONS` names
    # the same phone-only Section `calendar`. Every registry Section must be a
    # menu (test_menu_visibility) and this one MUST NOT be hideable - hiding the
    # row that turns the feature back on would leave a switched-off calendar
    # with no way to switch it on, which the phone's own MenuVisibilityTest
    # writes down in the same words - so it is always drawn, like Security and
    # Limits, with `kind="row"` and no fold (a row is not a card body).
    _m("settings.calendar", "Atlas Calendar",
       "Your own events, kept on your PC: the month view, the day list and the home-screen widget.",
       (PHONE,), kind="row", collapse=False, hide=False,
       why="Never hideable: it is the feature's own ON/OFF switch, and hiding the row that turns the feature back on would leave a switched-off calendar with no way to switch it on.",
       names=("atlas calendar", "the atlas calendar",
              "atlas calendar", "the atlas calendar")),
    _m("settings.devices", "Devices", "Every paired device with its own key.",
       hide=False, kind="card", names=("devices", "paired devices"),
       why="Removing a lost phone must stay reachable."),
    # "Protected from Atlas" (2026-10-31, the owner's own request): the list of
    # folders, files and programs Atlas may not touch. A card on the desktop and
    # the same row on the phone. Never hideable matters here more than anywhere:
    # hiding the row that READS the list would leave a blocklist the owner could
    # not see, and removing an entry is the only way to loosen it.
    _m("settings.protection", "Protected from Atlas",
       "The folders, files and programs Atlas may not touch, and what it may do with them.",
       hide=False, kind="card",
       names=("protected from atlas", "the protected list", "protection",
              "what atlas may not touch"),
       why="Removing an entry always needs this row; hiding it would hide the list itself."),
    # "File from your PC" (2026-10-31, the owner's ask; Gemini Q7; docs/JARVIS-API.md
    # section 172): the ONE file Atlas sent to this phone after its own approval
    # card, with View and Save to Downloads. PHONE ONLY on purpose - a Windows PC
    # has no reason to fetch a file it already has, and the desktop's half is the
    # chat request and the same card (docs/ARCHITECTURE.md section 8). Never
    # hideable: it is the only place the sent file is listed and downloaded.
    _m("settings.files", "File from your PC",
       "The one file Atlas sent to this phone, with View and Save to Downloads.",
       (PHONE,), kind="row", collapse=False, hide=False,
       why="Never hideable: this row is the only place the sent file is listed, viewed or saved.",
       names=("file from your pc", "files from your pc", "the file atlas sent")),
    # "settings.faq" ("Help and FAQ") lived here until 2026-10-08. It was NOT a
    # duplicate way in - it held the fifteen questions only the desktop answers
    # (Quiet against Standby, Alt+Space, "I closed the window but Atlas is
    # still running", the pairing token, a lost phone), it was the palette's
    # only Help destination, and it was the only non-tray way in to "Everything
    # Atlas can do". So the owner chose to fold it PROPERLY rather than delete
    # it: the questions moved, word for word, into the desktop's own half of the
    # Brain's "Tutorials and the FAQ" (jarvis-desktop/src/desktop-help.js), the
    # button moved with them, and Help itself now names that place. One Help
    # place, not two - and nothing was lost.
    _m("settings.appearance-card", "Appearance", "Theme, faces and how it all looks.",
       names=("appearance", "the theme", "themes", "faces")),
    # "Animal options" (the parity audit of 2026-10-10): the phone HAS this
    # card, drawn inside Appearance (jarvis-client AnimalOptionsPlate.kt
    # `AnimalOptionsSection`, reached from the Appearance row), so it is a
    # BOTH feature - the same shape `settings.second-card` already uses (a
    # phone Brain plate keeping the desktop's id). It is NOT separately
    # hideable on the phone: there is one Appearance row, and hiding that is
    # how the owner hides both, so `hide` is False here.
    _m("settings.animal-options", "Animal options",
       "Every animal-face option in one place.", BOTH,
       hide=False, collapse=False,
       why="On the phone it is drawn inside Appearance; the Appearance menu is how it is hidden.",
       names=("animal options", "animal settings")),
    # "Approval cards" (the owner's request of 2026-10-09: "a more simple
    # summary, with an explain more button ... and approval card preferences
    # such as this should be changeable in the settings"). Both apps since
    # 2026-12-20; the setting is the PC's (GET/POST /api/card-prefs).
    _m("settings.approval-cards", "Approval cards",
       "How much of a card is shown at first: a short summary, or everything.",
       names=("approval cards", "the approval cards", "explain more",
              "the explain more button", "how much of a card is shown")),
    _m("settings.voice", "Voice", "Talk, read aloud, hands-free and sounds.",
       names=("voice", "voice settings")),
    _m("settings.manner", "How Atlas talks",
       "Ten personalities and four dials, warm and brief by default.",
       names=("how atlas talks", "manner")),
    # "A new conversation starts after" (the audit of 2026-10-08): the one
    # timing the owner could not change anywhere. A CLIENT-SIDE choice, the
    # same five on both apps - 30 minutes (the default), 10 minutes, 1 hour,
    # 4 hours, or never (a conversation then ends only when the owner starts a
    # new one). Each app keeps its own; nothing about it is sent anywhere.
    _m("settings.idle-new", "A new conversation starts after",
       "How long a chat can sit idle before the next message starts a new one.",
       names=("a new conversation starts after", "new conversation timing",
              "the idle timeout")),
    # "How full is this chat" (2026-12-13, jarvis_chat_fullness.py): its
    # switch is drawn INSIDE the "A new conversation starts after" card on
    # both apps, so - like settings.animal-options inside Appearance - it is
    # not hideable on its own; hiding that card hides both.
    _m("settings.chat-fullness", "How full is this chat",
       "The line under the chat that says how full it is.", BOTH,
       hide=False, collapse=False,
       why="It is drawn inside A new conversation starts after; that menu is how it is hidden.",
       names=("the chat fullness settings", "the how full is this chat settings")),
    # The phone draws this card inside its Morning briefing plate
    # (jarvis-client BriefingPlate.kt, `menus.shows("settings.briefing-settings")`
    # around the "When it arrives" block), so the feature is on both apps and
    # hideable on both under this one id. The plate ITSELF is a different menu,
    # `brain.work.briefing`: it keeps the phone's Brain item key "briefing" and
    # its `MenuFrame(menus, "brain.work.briefing")` in BrainScreen.kt. This id
    # has no item key of its own and belongs in MenuPlaces.INSIDE; pointing the
    # "briefing" key at this id instead (2026-10-10) left `brain.work.briefing`
    # with no place and broke MenuVisibilityTest.
    _m("settings.briefing-settings", "Morning briefing settings",
       "What the morning briefing includes.", BOTH,
       names=("briefing settings", "morning briefing settings")),
    _m("settings.shortcuts", "Shortcuts", "Keyboard shortcuts.", (DESKTOP,),
       names=("shortcuts", "keyboard shortcuts", "hotkeys")),
    _m("settings.security", "Security", "App lock and unlocking with your fingerprint, face or PIN.",
       hide=False, collapse=False, kind="card",
       why="Safety: the lock and fingerprint settings must always be reachable.",
       names=("security", "security settings", "app lock", "windows hello")),
    # "Learning" (2026-10-28, the settings audit's G1): the two learning
    # switches. A real card on BOTH apps - desktop settings.html
    # `<section id="learning">` (learning-settings.js), phone SettingsScreen.kt
    # `item(key = "learning")` - where before this they lived only in the
    # Brain's Memory tab with no Settings row on either app. An ordinary card,
    # so it is hideable like the rest of the Settings list.
    _m("settings.learning", "Learning",
       "The two learning switches: what Atlas learns by itself.",
       names=("learning", "the learning switches", "background learning",
              "automatic learning", "learn automatically")),
    # "Search everywhere" (2026-12-13, jarvis_search_everywhere.py): which of
    # the owner's own places one "search everywhere for ..." looks in. An
    # ordinary card, hideable like the rest.
    _m("settings.search-everywhere", "Search everywhere",
       "Which places one search looks in: old chats, facts, files, notes.",
       names=("search everywhere menu", "show search everywhere")),
    # "Reading new things" (2026-12-26, jarvis_reading_log.py): when Atlas
    # reads in the background and what happens then. An ordinary card.
    _m("settings.reading-new", "Reading new things",
       "When Atlas reads new or changed things, and what happens then.",
       names=("reading new things menu", "show reading new things")),
    # "Atlas's voice" (the parity audit of 2026-10-10). ONE id for ONE
    # feature: it was `(DESKTOP,)` here while the phone had the SAME feature
    # under a second id, `entry.voices` ("Atlas's voice row", further down),
    # which broke this file's own rule that one id means one feature. The
    # second id is gone and this one is what both apps use: the desktop's
    # Settings card, and the phone's "Atlas's voice" button, which
    # SettingsScreen.kt draws INSIDE its Voice item and hides with
    # `menus.shows("settings.voices")`. The phone keeps that button hideable
    # under this id, exactly as it was hideable under the old one.
    #
    # It has NO `item(key = ...)` of its own on the phone. The Voice item's key
    # "voice" belongs to `settings.voice` above - a DIFFERENT menu (Talk, read
    # aloud, hands-free and sounds). Two menus can share one item key and only
    # one owns it, so writing `"voice" to "settings.voices"` in MenuPlaces.kt
    # beside `"voice" to "settings.voice"` did not move the row: it deleted the
    # Voice section's place, because Kotlin's `mapOf` keeps the last duplicate
    # and drops the rest (MenuVisibilityTest, 2026-10-10). This id belongs in
    # MenuPlaces.INSIDE.
    # "Wi-Fi reconnect" (2026-11-08): the desktop card that repairs THIS PC's
    # own Wi-Fi link while it is offline, so its menu is desktop-only with the
    # section itself (jarvis_settings_registry.Section app="desktop").
    _m("settings.wifi-reconnect", "Wi-Fi reconnect",
       "Reconnect to a saved Wi-Fi network while this PC has no internet.",
       (DESKTOP,), names=("wi-fi reconnect", "wifi reconnect",
                          "the auto wi-fi reconnect")),
    # "VoiceStudio" (2026-11-13): settings.html's id="voicestudio" card, the
    # second voice program the awareness audit's GAP-9 asked for. Desktop-only,
    # like the section itself (jarvis_settings_registry.Section app="desktop").
    # Without this entry `test_menu_visibility` refuses the new section: every
    # registry section must have a menu, or be one of the four that never can.
    _m("settings.voicestudio", "VoiceStudio",
       "The second voice program, and what it can be asked to do.",
       (DESKTOP,), names=("voicestudio", "voice studio",
                          "the second voice program")),
    _m("settings.voices", "Atlas's voice", "Custom voices and the voice pack.",
       names=("atlas's voice", "atlas's voices", "custom voices")),
    _m("settings.prompt-coach", "Prompt coach",
       "Checks a prompt before you send it.",
       names=("prompt coach menu", "show the prompt coach")),
    # "Hands off, you take over" (2026-12-19, jarvis_hands_off.py): your own
    # mouse or key pauses a job Atlas is doing. The PC's card only.
    _m("settings.hands-off", "Hands off, you take over",
       "Your own mouse or key pauses a job Atlas is doing in another program.",
       (DESKTOP,), names=("hands off menu", "show the hands off settings")),

    # "Routines" (2026-12-13, jarvis_routines.py): the routines the owner saved
    # by chat or Atlas Live, and the switch that runs them. An ordinary card.
    _m("settings.routines", "Routines",
       "Names that run a few of your own sentences, one after another.",
       names=("routines menu", "show routines settings")),
    # "Show me where to click" (2026-12-13, jarvis_show_where.py): the switch
    # for outlining a button in another program. The PC's card only.
    _m("settings.show-where", "Show me where to click",
       "Outlines a button in another program so you can press it yourself.",
       (DESKTOP,), names=("show me where to click menu", "show the show me where to click settings")),
    _m("settings.web-search", "Web search", "Which search provider Atlas uses.",
       names=("web search", "search settings", "the search provider")),
    _m("settings.account-secrets", "Accounts", "Keys and account details kept on this PC.",
       (DESKTOP,), names=("accounts", "account secrets", "credentials")),
    # "Chatbot API keys" (docs/ACCOUNT-KEYS-DESIGN.md steps 1-2, 2026-10-06):
    # the six API services the chatbot driver can use. Each key is typed on
    # the PC and written straight into Windows Credential Manager - the phone
    # is never asked for an account secret, so this is a desktop card.
    _m("settings.chatbot-api-keys", "Chatbot API keys",
       "The six chatbot services' API keys, kept on this PC.",
       (DESKTOP,), names=("chatbot api keys", "the api keys", "chatbot keys")),
    _m("settings.hardware", "Hardware and models", "Your graphics cards and the three setups.",
       group="graphics-cards", names=("hardware", "hardware and models")),
    # "Focus presets" (the owner's preset selector, 2026-10-18): the ten
    # presets the PC sends, with the model, graphics card, context, cost and
    # the honest "worse at" line. BOTH apps have it: the desktop draws the
    # Settings card and command-bar chip, the phone draws FocusPresetsSection
    # inside HardwarePlate. It is not a fold of its own on either app, so it
    # is never hideable - hiding Hardware hides the phone's copy.
    _m("settings.focus-presets", "Focus presets",
       "The presets the PC sends, with the model, card, cost and what each is worse at.",
       names=("focus presets", "the focus presets", "presets",
              "the preset selector", "choose a focus preset"),
       hide=False, why="Drawn inside the Hardware card on the phone and above Hardware and models on the PC; neither app has a separate row to hide."),
    _m("settings.second-card", "Second graphics card",
       "The second card's switches and its own copy of Ollama.", group="graphics-cards",
       names=("second graphics card", "second card", "second gpu")),
    _m("settings.second-card.study-helper", "Study helper (second card switch)",
       "One row inside the second graphics card.", group="graphics-cards",
       parent="settings.second-card", kind="row",
       names=("study helper", "the study helper switch")),
    _m("settings.second-card.referee", "Referee suggestions (second card switch)",
       "One row inside the second graphics card.", group="graphics-cards",
       parent="settings.second-card", kind="row",
       names=("referee", "referee suggestions", "the referee switch")),
    _m("settings.second-card.third-card", "Third graphics card",
       "The section for a third card, when one is capable.", group="graphics-cards",
       parent="settings.second-card", kind="row",
       names=("third graphics card", "third card")),
    # "Everyday chat runs on" (the owner's decision, 2026-10-05): which
    # graphics card runs everyday chat - Ollama's own choice by default, or
    # one the owner pins (one approval card).
    _m("settings.second-card.chat-card", "Everyday chat runs on",
       "One row inside the second graphics card.", group="graphics-cards",
       parent="settings.second-card", kind="row",
       names=("everyday chat runs on", "which card runs chat", "the chat card",
              "leave it to ollama", "pin everyday chat")),
    _m("settings.big-model", "Big model (slow)", "One bigger model split across both cards.",
       group="graphics-cards", names=("big model", "the big model")),
    _m("settings.folders", "Folders Atlas may look in", "The folders and the Notion export.",
       names=("folders", "folders atlas may look in")),
    _m("settings.spending", "Spending", "Spending summaries from a bank file you drop in.",
       group="finance", names=("spending", "spending summaries")),
    _m("settings.screen-look", "Look at this and Watch with me",
       "The screen feature's lists and picture mode.",
       names=("look at this", "watch with me", "screen settings")),
    # "Docker" (jarvis_docker.py): the containers Atlas itself uses on this
    # PC - today SearXNG - start and stop, and "Start web search by itself".
    _m("settings.docker", "Docker",
       "The containers Atlas uses on this PC, and starting or stopping one.",
       names=("docker", "docker settings", "the containers", "containers")),
    _m("settings.browser-engine", "Browser without a window",
       "Which browser Atlas uses for plain reading.",
       names=("browser without a window", "headless browser", "browser settings")),
    # "Pictures" (the owner's decision of 2026-09-27; pictures.patch,
    # JARVIS-API section 129): the switch ("Making pictures"), which program on
    # this PC draws them (ComfyUI or stable-diffusion.cpp - a setting with
    # named supported values, never guessed at), and the folder they are kept
    # in. The gallery itself is Brain -> Projects -> Pictures
    # (`brain.projects.pictures`), which is where the owner asks for one and
    # sees the ones they kept; this card is the PC's own setup for it.
    _m("settings.pictures", "Pictures",
       "Making pictures, which program draws them, and where they are kept.",
       (DESKTOP,),
       names=("pictures", "making pictures", "the pictures", "my pictures",
              "the picture gallery", "drawing pictures")),
    # "When the phone does not answer" (the owner's decision of 2026-10-08:
    # "make this a setting for both options with 1 as the default"): how long
    # the captcha hand-off - a live picture of one of the owner's browser
    # windows, shown only to their own phone - stays on offer. "Stop early" is
    # the default; "Keep offering it" is one approval card on the PC with
    # Windows Hello. Same id in both apps, like every other settings row.
    _m("settings.handoff", "When the phone does not answer",
       "How long the captcha hand-off stays on offer.",
       names=("when the phone does not answer", "the captcha hand-off",
              "how long the hand-off stays on offer", "solve it here settings")),
    # "When a captcha stops Atlas" (the owner's decision of 2026-10-09: "1 by
    # default with the option for 2 in the settings of Atlas"): what a captcha
    # does about the browser window it is blocking - leave that one window
    # exactly where it is (the default, touching nothing) or bring it to the
    # front, which takes the owner's screen and keyboard and is therefore one
    # approval card on the PC with Windows Hello. Its own section, not a row
    # inside "When the phone does not answer": that one is about how long the
    # phone may watch a window; this one is about whether the window moves at
    # all. Same id in both apps, like every other settings row.
    _m("settings.handoff-front", "When a captcha stops Atlas",
       "Whether the stuck browser window comes to the front.",
       names=("when a captcha stops atlas", "the captcha window",
              "does the browser window come to the front",
              "bring the window to the front", "leave it where it is")),
    _m("settings.backup", "Backups", "One locked backup file into a folder you pick.",
       names=("backups", "backup settings")),
    # "Free up space" (2026-12-29, the owner approved the mock-up): both apps.
    _m("settings.free-space", "Free up space",
       "Clear temporary files, after one approval card.",
       names=("free up space", "clear temporary files")),
    # "Updates" (the parity audit of 2026-10-10): the phone HAS its own update
    # card - net/UpdateCheck.kt, platform/UpdateChecker.kt, the "Check for new
    # versions" row on Platform checks (ReadinessScreen.kt, item "this-app"),
    # and the FAQ's own answer. Each app checks its OWN release page, so this
    # is one feature both apps have. It has no separate phone Settings row to
    # hide: the Platform checks card is where it lives, so `hide` is False.
    #
    # "update" (singular) joined the names on 2026-10-27: the owner searched
    # "update" in Settings and Updates was not the first card. The desktop's
    # settings search ranks a card's title and these names above its detail
    # text, so this is the alias that puts the card he means at the top - and
    # "open update" now names it too, which it did not before.
    _m("settings.updates", "Updates", "New versions of this app.", BOTH,
       hide=False, collapse=False,
       why="On the phone it is the \"Check for new versions\" row on Platform checks; there is no separate row to hide.",
       names=("updates", "app updates", "update")),
    _m("settings.atlas-status", "What's built and tested", "Every feature and tool, and what has been tried.",
       BOTH, hide=False, collapse=False,
       why="The phone draws it inside the Roadmap plate on Brain, which is always drawn.",
       names=("built and tested", "testing status")),
    _m("settings.tool-updates", "Check for tool updates", "Outdated packages and tools.",
       (DESKTOP,), names=("tool updates",)),
    _m("settings.more-options", "More options", "Startup, logs and crash notes.", (DESKTOP,),
       hide=False, collapse=False, kind="card",
       why="Already a fold of its own; it stays where it is."),
    # "Starting Atlas for you" and "Hang and crash notes" (the parity audit of
    # 2026-10-10, the other two of the four cards no registry knew about). Both
    # are rows inside the desktop's "More options" fold, so they are
    # never-hideable: the fold itself is the thing the owner hides. The phone
    # has the same two things in its own way - it can neither start the PC's
    # process nor watch it, and it keeps its own crash screen
    # (CrashScreen.kt, platform/CrashLog.kt), which is its own id, not this one.
    _m("settings.start-jarvis", "Starting Atlas for you",
       "Let Atlas start and stop the backend on this PC.", (DESKTOP,),
       hide=False, collapse=False,
       why="A row inside the desktop's own More options fold, which is what is hidden.",
       names=("starting atlas for you", "start atlas automatically")),
    _m("settings.crash-notes", "Hang and crash notes",
       "What the PC's own process wrote when it hung or crashed.", (DESKTOP,),
       hide=False, collapse=False,
       why="A row inside the desktop's own More options fold; the phone keeps its own crash notes.",
       names=("crash notes", "hang and crash notes", "the crash notes")),
    _m("settings.permissions", "Atlas's access at a glance", "Pause, device access and recent activity.",
       hide=False, collapse=False, kind="card",
       why="Safety: it holds Pause everything, so it must always be reachable.",
       names=("atlas permissions", "permissions page", "access at a glance")),
    _m("settings.asks-first", "What asks first", "Every action and whether it asks.",
       hide=False, collapse=False, kind="card",
       why="Safety: what asks first must always be reachable.",
       names=("what asks first", "asks first", "what asks first settings")),
    _m("settings.reach", "What Atlas can reach", "Which tools Atlas may use.",
       names=("what atlas can reach", "reach")),
    # The skills menu (2026-11-02, JARVIS-API section 178): the PC's Settings
    # card that lists the skills Atlas may follow, installs one from a folder
    # or a .zip, imports what is in the PC's own Hermes folder, turns one off
    # and back on and edits one. Desktop only - every door that writes runs the
    # PC's scanner and raises ONE card on the PC - so the phone's
    # MenuVisibilityTest/FindAnythingTest must not treat it as a phone menu it
    # cannot reach (OpenPlace.kt has the same decision in PC_ONLY).
    _m("settings.skills-menu", "Skills",
       "The skills Atlas may follow: check one is safe, install one, import "
       "your Hermes skills, turn one off and back on, and edit one.", (DESKTOP,),
       names=("skills", "the skills menu", "my skills", "hermes skills",
              "install a skill", "check an add-on")),
    # "Data and maths sandbox" (LM-1C, 2026-10-18): the switch that offers the
    # small read-only Python tool to the AI model. A card on the desktop and a
    # row on the phone, both from GET /api/sandbox; the plugin folder
    # plugins/ready/sandbox/ answers that route.
    _m("settings.sandbox", "Data and maths sandbox",
       "Let the AI model run small Python scripts for sums and averages.",
       names=("data sandbox", "the data sandbox", "python sandbox",
              "the python sandbox", "data and maths sandbox")),
    # "Hands-free mode" (2026-11-04, the owner's own request; jarvis_handsfree.py,
    # JARVIS-API section 191): the PC's Settings card holding the one switch,
    # with its own GET/POST /api/handsfree. DESKTOP-only, and the registry says
    # the same (`app="desktop"`): the phone lane's own Settings row is a
    # separate change, so there is no phone row here to hide yet and the
    # phone's MenuVisibilityTest must not be told about a menu it cannot reach.
    _m("settings.handsfree", "Hands-free mode",
       "Read your approval cards out and answer one with a spoken yes or no.",
       (DESKTOP,), names=("hands-free mode", "hands free", "handsfree",
                          "hands-free settings", "the hands-free page")),
    # "Searchable recordings and videos" (F5 S2, 2026-10-19; JARVIS-API
    # section 149): the desktop's Settings card holding the disclosure, the
    # switch, the stored counts and the one Delete. Since 2026-12-12 the phone
    # shows the same state, counts and disclosure READ-ONLY inside its Folders
    # row (MediaIndexPlate.kt) - the PC refuses a phone's POST, so the switch
    # is spoken in chat and Delete stays on the PC - so this is a menu of both.
    _m("settings.media-index", "Searchable recordings and videos",
       "Keep readable words from the recordings and videos in your listed "
       "folders, so you can search them - until you delete them.",
       names=("searchable recordings", "searchable recordings and videos",
              "the recording index", "the media index")),
    # "Limits and frequency" (2026-10-08): the numbers the owner can change,
    # ONE table on the PC behind one read route and one write route. The
    # Both apps have a screen for it, so this is one menu for both.
    _m("settings.limits", "Limits and frequency",
       "How long an Undo stays possible, how much Atlas gets on with at once, "
       "and the other numbers you can change.",
       names=("limits", "the limits", "limits and frequencies",
              "limits and frequency", "how often atlas does things")),
    _m("settings.email-sending", "Sending email", "Sending email, one card per email.",
       names=("sending email", "email sending")),
    # "About Atlas" (the parity audit of 2026-10-10): the phone HAS this card
    # - FaqScreen.kt's `AboutCard()` at the end of Help, described in its own
    # comment as mirroring the desktop's About section, and reached by "open
    # about" (OpenPlace.kt) - so it is a BOTH feature, not a desktop one.
    # Neither app can hide it: it is the version and the licence, and hiding
    # it on the phone would mean hiding the whole Help screen. `hide` is False
    # on both apps for that reason (the desktop's own About card is the only
    # place its version is shown since the Help card was folded away, 2026-10-08).
    _m("settings.about", "About Atlas", "Version, licences and credits.", BOTH,
       hide=False, collapse=False,
       why="The version and the licence: on the phone it is the end of the Help screen, which is not hideable.",
       names=("about atlas", "about")),
    # "Notifications" (the parity audit of 2026-10-10, and the card six real
    # desktop controls were missing from the phone behind). The card was in NO
    # registry that tools/check_feature_list.py reads, so nothing failed when
    # it changed and nothing noticed it had no phone form at all.
    #
    # BOTH, not desktop-only (2026-10-29, the settings wrong-app audit's
    # finding 7): the phone really does change the SAME seven kinds. Its
    # "Notifications from Atlas" row draws SettingsScreen.kt's PcNotifySection
    # under the PC's own words, every line saying "(on your PC)" - and the
    # desktop's card already promises it ("Your phone can change them too, in
    # its own Settings"). Android's own per-channel screen sits beside them, so
    # an earlier reading counted the phone's controls as Android's alone. It is
    # still not hideable on either app (`hide` False), because the PC's card is
    # the PC's and the phone's row is a way in, not a menu.
    _m("settings.notifications", "Notifications",
       "Which notifications Atlas shows on this PC, quiet hours, and a test.",
       BOTH, hide=False, collapse=False,
       why="Both apps change the same seven kinds: on the phone they are drawn under "
           "\"Notifications from Atlas\", each row saying it is the PC's; neither app has a "
           "hide row for them, so `hide` is False on both.",
       names=("notifications", "notification settings", "desktop notifications")),
    # "To-do list carry-over" (2026-11-02, the todo-carry-over lane; JARVIS-API
    # section 179): the desktop's Settings card for how the to-do list is drawn.
    # DESKTOP ONLY, and the phone's placement is what decides it: the phone
    # draws the same two choices INSIDE its Limits card (SettingsScreen.kt's
    # TodoCarryoverSection under LimitsSection), whose menu is settings.limits,
    # so a row here with "phone" in `apps` would offer to hide something that
    # has no row of its own on the phone - the rule settings.floating-avatar's
    # note gives, in reverse. Hideable like every other ordinary Settings card:
    # settings.js reads `settings.<card id>` for a card that carries no
    # data-menu-id, so hiding this row really hides the card.
    _m("settings.todo-carryover", "To-do list carry-over",
       "Whether yesterday's unfinished to-do items carry into today's list, or each day keeps "
       "its own.",
       (DESKTOP,),
       names=("to-do list carry-over", "the to-do carry-over", "the to-do list mode")),
    _m("settings.backend-supports", "What this backend supports",
       "The capability list the app branches on.",
       names=("what this backend supports", "backend capabilities", "this backend")),
    _m("settings.watch-notify", "Smartwatch notifications",
       "Whether notifications show on a watch.", (PHONE,),
       names=("smartwatch notifications", "watch notifications")),
    _m("settings.phone-notify", "Phone notifications",
       "Reading phone notifications, and the apps allowed.", (PHONE,),
       names=("phone notifications",)),
    # Both apps really have a floating face (2026-10-29, the settings wrong-app
    # audit's finding 6): `features/features.json` and the contract now say
    # `surface: both`, because the PC's half is the "Floating face" toggle
    # inside Appearance.
    #
    # This row stays PHONE, and not out of stubbornness: `apps` here is read by
    # the desktop's own hide list (menu-visibility-settings.js filters
    # `has(m, "desktop") && m.hide`), so a desktop entry would offer to hide a
    # card settings.html does not draw - which `test_menu_visibility.py` refuses
    # ("every settings.* id with desktop in apps is a real Settings card"). The
    # PC's place is already recorded, honestly, as settings.appearance-card. One
    # feature, two shapes, two menu rows - the same shape as
    # settings.animal-options, which is the phone's row inside Appearance.
    _m("settings.floating-avatar", "Floating Atlas", "The floating face or bubble.", (PHONE,),
       names=("floating atlas", "floating face", "the bubble")),
    # "Picture-in-picture" (2026-10-30, docs/PIP-DESIGN.md; the owner's choice of
    # 2026-10-11, §9.3): Android's own PiP window - a small Atlas that stays on
    # screen while other apps are in front, showing the face and the answer, the
    # conversation, or Atlas Live. It is its OWN Settings row next to Floating
    # Atlas, and the two may both be on (§2.2).
    #
    # PHONE ONLY, and the reason is the platform's: picture-in-picture is an
    # Android window over other APPS. The desktop's nearest equivalent is the
    # floating face over other windows (`docs/JARVIS-API.md` §57), which is not
    # an OS-managed miniature of the app and has no Settings row of the same
    # name - docs/ARCHITECTURE.md §8's one-sided table says so. No route, no
    # command, no capability: the mode is saved on that phone only, so a
    # desktop menu row would offer to hide a card neither app draws.
    _m("settings.pip-mode", "Picture-in-picture",
       "A small Atlas window that stays on screen over other apps: the face and the answer, "
       "the conversation, or Atlas Live.", (PHONE,),
       names=("picture in picture", "picture-in-picture", "pip", "the small window",
              "the little window over other apps", "the floating window")),
    _m("settings.quick-tiles", "Quick Settings tiles", "The tiles in the phone's quick panel.",
       (PHONE,), names=("quick settings tiles", "quick tiles")),
    # "Screen refresh rate" (2026-10-09): what the PANEL is asked to run at
    # while Atlas is on screen (jarvis-client's data/ScreenRate.kt and
    # ui/screens/ScreenRatePlate.kt). Phone only, and deliberately so: it is
    # about a phone's own display modes, read from that phone's
    # Display.getSupportedModes(), and the desktop draws on a monitor the
    # Windows app already owns - so there is no desktop row to generate and
    # none is invented. It is NOT the animal's frame rate (the face editor
    # under settings.appearance-card), which is how often the animal is DRAWN;
    # ScreenRate.kt's own doc says why the two must never be merged.
    _m("settings.screen-rate", "Screen refresh rate",
       "The rate the screen is asked to run at while Atlas is on screen.",
       (PHONE,), names=("screen refresh rate", "refresh rate", "the refresh rate")),
    _m("settings.menu-visibility", "Show or hide menus",
       "The list you are looking at.", kind="card",
       hide=False, collapse=False,
       why="Otherwise nothing hidden could be shown again.",
       names=("show or hide menus", "menus", "the menu list")),
    # The big "Jarvis" window (the owner's request of 2026-10-06): its own chat
    # box, and the one switch for whether the "Open the Atlas bar" button is
    # drawn beside it. Desktop only, like the card itself.
    _m("settings.hud-window", "The big HUD window",
       "Its own chat box, and the button that opens the Atlas bar.", (DESKTOP,),
       names=("the big hud window", "big hud window", "the hud window", "hud window",
              "the big atlas window", "big atlas window")),

    # ---- Brain: the desktop's rail ------------------------------------
    _m("brain.tab.memory", "Memory", "What Atlas knows and how it learns.", (DESKTOP,),
       area="brain", view="memory", kind="tab", names=("memory",)),
    _m("brain.tab.history", "History", "Your past chats.", (DESKTOP,),
       area="brain", view="history", kind="tab", names=("history", "chat history")),
    _m("brain.tab.faculties", "Model", "The models, compute and skills.", (DESKTOP,),
       area="brain", view="faculties", kind="tab", names=("model",)),
    _m("brain.tab.tasks", "Tasks", "Running, scheduled, finished and approved.", (DESKTOP,),
       area="brain", view="tasks", kind="tab", hide=False,
       why="A job or a reminder that needs you shows here; it must stay reachable.",
       names=("tasks",)),
    _m("brain.tab.myday", "My day", "Today, the briefing, the calendar and Coming up.",
       (DESKTOP,), area="brain", view="myday", kind="tab", hide=False,
       why="A reminder that is due shows here; it must stay reachable.",
       names=("my day",)),
    _m("brain.tab.work", "Work", "Focus, chatbots, coaches, quiz and the rest.", (DESKTOP,),
       area="brain", view="work", kind="tab", names=("work",)),
    _m("brain.tab.projects", "Projects", "Projects, their notes, benchmarks and goals.",
       area="brain", view="projects", kind="tab", group="goals-projects", names=("projects",)),
    # Named as the phone's plate is named (the cohesion audit of 2026-10-08:
    # this one place was "Tutorials" on the PC and "Tutorials and the FAQ" on
    # the phone). Both draw the same catalogue - tutorials and the questions
    # and answers - so both say the same words now, and the rail label in
    # brain.html says them too. Two menus MAY answer to one spoken name when
    # it is the same words in both apps (test_menu_visibility.py, "no spoken
    # name means two things"): they are one place in two layouts.
    # Privacy (the owner's screen rework of 2026-12-30): a page that gathers
    # the main privacy controls and what may leave this PC, with a way to where
    # each is changed. The phone reaches its own from More, which is a screen
    # rather than a menu.
    _m("brain.tab.privacy", "Privacy",
       "The main privacy controls: what may leave this PC, what Atlas remembers, and what it may do.",
       (DESKTOP,), area="brain", view="privacy", kind="tab", names=("privacy", "the privacy page")),
    _m("brain.tab.tutorials", "Tutorials and the FAQ",
       "How Atlas works, step by step, and the answers to the usual questions.",
       (DESKTOP,), area="brain", view="tutorials", kind="tab",
       # "faq", "the faq" and "frequently asked questions" moved here from the
       # Settings card "Help and FAQ" on 2026-10-08: they are the names the
       # owner already says for Help, and this is the place those names now
       # answer with. Nothing else in the catalogue claims them.
       names=("tutorials", "tutorials and the faq", "faq", "the faq",
              "frequently asked questions")),
    _m("brain.tab.modes", "Modes", "One mode for this PC and the phone.", (DESKTOP,),
       area="brain", view="modes", kind="tab", names=("modes",)),
    _m("brain.tab.galaxy", "Galaxy", "The map of what Atlas knows.", (DESKTOP,),
       area="brain", view="galaxy", kind="tab", names=("galaxy",)),
    _m("brain.tab.now", "Now", "What Atlas is doing right now.", (DESKTOP,),
       area="brain", view="now", kind="tab", names=("now",)),
    _m("brain.tab.trust", "Trust", "Content risk and the audit chain.",
       (DESKTOP,), area="brain", view="trust", kind="tab", hide=False,
       why="It holds pending attention, so it can never be hidden."),
    _m("brain.tab.watch", "Watch", "The GitHub watchlist and what needs you.",
       (DESKTOP,), area="brain", view="watch", kind="tab", hide=False,
       why="It holds pending attention, so it can never be hidden."),

    # ---- Brain: Memory -------------------------------------------------
    _m("brain.memory.learning", "Learning", "How much Atlas remembers and whether it learns.",
       area="brain", view="memory", names=("learning", "memory counts")),
    _m("brain.memory.history-import", "Bring in old chats", "Import chats from another AI.",
       (DESKTOP,), area="brain", view="memory", names=("bring in old chats", "history import")),
    _m("brain.memory.topics", "Topics", "A mode for each topic of what Atlas learns.",
       area="brain", view="memory", names=("topics",)),
    _m("brain.memory.auto", "Saved automatically", "Facts Atlas saved without asking.",
       area="brain", view="memory", names=("saved automatically",)),
    _m("brain.memory.profile", "Always keep in mind", "Facts pinned to every answer.",
       area="brain", view="memory", names=("always keep in mind", "pinned facts")),
    _m("brain.memory.between-us", "Between us", "Inside jokes and shared references.",
       area="brain", view="memory", names=("between us", "inside jokes")),
    _m("brain.memory.people-things", "People and things",
       "The people and things Atlas has heard about.", (PHONE,), area="brain", view="memory",
       names=("people and things", "people")),
    _m("brain.memory.waiting", "Waiting for you", "Facts waiting for your yes.",
       area="brain", view="memory", hide=False, kind="card",
       why="Something is waiting on you; it must not be hidden away."),
    _m("brain.memory.known", "What Atlas knows about you", "The facts, by topic.",
       (DESKTOP,), area="brain", view="memory", names=("what atlas knows about you",)),
    _m("brain.memory.wiki", "Wiki", "The wiki Atlas builds from your notes.",
       area="brain", view="memory", names=("wiki", "the wiki")),
    _m("brain.memory.deep", "Deep questions", "Slow questions and their answers.",
       area="brain", view="memory", names=("deep questions",)),
    _m("brain.memory.as-of", "What did I believe on this date?",
       "Ask what a fact said on a past day.", (PHONE,), area="brain", view="memory",
       names=("what did i believe", "as of a date")),

    # ---- Brain: History ------------------------------------------------
    _m("brain.history.conversations", "Chat history and conversations",
       "The list of your past chats and how long they are kept.", (DESKTOP,),
       area="brain", view="history", names=("conversations", "past chats")),
    # "Chat tags" (the parity audit of 2026-10-10): the phone HAS the tag
    # chips, the tag editor and "Suggest tags overnight" - HistoryTags.kt and
    # HistoryScreen.kt's own `TagsEditor` - and it reads the same route
    # (`/api/history/tags`, which tools/check_parity.py already classifies
    # "ported"). So both apps have the feature, under this one id.
    #
    # NOT separately hideable on the phone, and that is a recorded choice
    # rather than silence: the editor takes the whole History screen over
    # (`editorOpen`, so it draws under no `item(key = ...)` of its own), which
    # is exactly the shape `brain.tab.tutorials` already has - a BOTH menu with
    # `hide=False` and a reason. The one menu that hides the phone's tags is
    # the History entry (`entry.history`), which that screen already reads.
    _m("brain.history.tags", "Chat tags", "The tag chips and the tag editor.", BOTH,
       area="brain", view="history", hide=False, collapse=False,
       why="On the phone the editor takes the History screen over and is hidden by the History entry; there is no separate row to hide.",
       names=("chat tags", "tags")),
    _m("brain.history.tag-suggestions", "Suggest tags overnight",
       "The overnight tag suggestions switch.", area="brain", view="history",
       parent="brain.history.tags", kind="row",
       names=("tag suggestions", "suggest tags overnight")),
    _m("brain.history.forget-range", "Forget a time frame",
       "Pick days, tick what to forget, one card, 10 minutes to undo.",
       area="brain", view="history", names=("forget a time frame",)),

    # ---- Brain: Model --------------------------------------------------
    _m("brain.model.models", "Models", "The models Atlas can use.",
       area="brain", view="faculties", names=("models list", "model list")),
    # The two cards the owner asked for on 2026-11-08 (JARVIS-API sections
    # 160.1 and 160.2). Both answer from THIS PC's own reads. They were the
    # desktop's alone until 2026-12-12, when the owner made the phone their
    # main app: the phone now shows the PC's own words for both, read-only
    # (jarvis_model_recommendations.PHONE_READABLE; ModelStatusPlate.kt).
    _m("brain.model.resources", "Loaded now / Resources",
       "What is loaded into Atlas right now, on which graphics card, at which "
       "context, and what Atlas itself is using.",
       area="brain", view="faculties",
       names=("loaded now", "resources")),
    _m("brain.model.measured", "Measured results",
       "What benchmarks have already measured on this PC: the speed runs and "
       "the five-suite scorecards.",
       area="brain", view="faculties",
       names=("measured results", "benchmark results")),
    _m("brain.model.compute", "Compute", "The graphics card plan.",
       area="brain", view="faculties", names=("compute",)),
    _m("brain.model.skills", "Skills", "Installed skills with scan verdicts.",
       area="brain", view="faculties", names=("skills",)),
    _m("brain.model.memory", "Memory (model view)", "The memory summary on the Model page.",
       (DESKTOP,), area="brain", view="faculties", names=("model memory",)),
    _m("brain.model.pc-help", "PC help", "Five plain answers about the PC.", (PHONE,),
       area="brain", view="faculties", names=("pc help",)),
    # Tutorials and the FAQ (the owner's request of 2026-10-05; JARVIS-API
    # section 114, docs/TUTORIALS-DESIGN.md). One catalogue for BOTH apps and
    # the owner's reading progress, kept on the PC: an intro, a tutorial for
    # each major part, and the questions and answers.
    #
    # The desktop draws them as its own "Tutorials and the FAQ" rail tab
    # (`brain.tab.tutorials`); the phone draws the same catalogue as a plate
    # inside its Model view, and this is that plate. The two now say the same
    # words on purpose (the cohesion audit of 2026-10-08 renamed the rail tab
    # to match this one): they are one place in two layouts, not two names for
    # it. The cost, said plainly: the shared long name now resolves to the tab
    # (first in MENUS), so "hide the tutorials and the faq menu" is applied by
    # the PC and, on the phone, names an id the phone does not have - the old
    # arrangement made that trade the other way round. This plate keeps
    # "tutorial" as its own short spoken name, which still works on the phone.
    # It is the phone's alone - the desktop has no Model-view tutorials card,
    # only the tab.
    _m("brain.model.tutorials", "Tutorials and the FAQ",
       "The intro, a tutorial for each part, and the answers to the usual questions.",
       (PHONE,), area="brain", view="tutorials",
       names=("tutorials and the faq", "tutorial")),

    # ---- Brain: Work ---------------------------------------------------
    _m("brain.work.focus", "Focus session", "Start and stop a focus session.",
       area="brain", view="work", names=("focus", "focus session")),
    _m("brain.work.chatbot", "Talk to a chatbot for me",
       "Atlas holds a conversation with another AI for you.", area="brain", view="work",
       group="chatbots", names=("chatbot driver", "talk to a chatbot")),
    _m("brain.work.support", "Chat with customer support for me",
       "Customer-support chats, one card per offer.", area="brain", view="work",
       group="chatbots", names=("customer support", "support chats")),
    _m("brain.work.today", "Today", "Your own cards for the day.", area="brain", view="myday",
       names=("today",)),
    _m("brain.work.widgets", "Widgets", "Widgets you described.", area="brain", view="work",
       names=("widgets",)),
    _m("brain.work.coming-up", "Coming up", "Reminders, alarms, timers and repeating jobs.",
       area="brain", view="myday", hide=False,
       why="A reminder that is due shows here; it must stay reachable.",
       names=("coming up",)),
    _m("brain.work.goals", "Goals", "Plans you edit, with a weekly check-in.",
       area="brain", view="projects", group="goals-projects", names=("goals",)),
    _m("brain.work.habits", "Habits", "Habits you tick off, with no score or streak.",
       area="brain", view="work", names=("habits", "habit check-ins", "habit tracker")),
    _m("brain.work.mood", "Mood", "One 1 to 5 tap a day, with optional words.",
       area="brain", view="work", names=("mood", "mood log")),
    _m("brain.work.workout", "Workout coach", "Your own training style and the coach's settings.",
       area="brain", view="work", names=("workout coach", "workout style", "workout settings")),
    _m("brain.work.quiz", "Quiz me on a text", "Questions on a text you paste or a YouTube link.",
       area="brain", view="work", group="study", names=("quiz", "quizzes")),
    _m("brain.work.quiz.youtube", "Quiz from a YouTube link",
       "The YouTube link box inside the quiz.", area="brain", view="work", group="study",
       parent="brain.work.quiz", kind="row", names=("youtube link", "quiz youtube link")),
    _m("brain.work.quiz.watch", "Watch a video together",
       "Follow a YouTube video with Atlas while it plays.", area="brain", view="work", group="study",
       parent="brain.work.quiz", kind="row", names=("watch a video together", "watch together")),
    _m("brain.work.decks", "My study decks", "Questions kept to study again.",
       area="brain", view="work", group="study", names=("decks", "review decks", "study decks")),
    _m("brain.work.retirement", "Retirement what-if", "A simple what-if from numbers you typed.",
       area="brain", view="work", group="finance", names=("retirement", "retirement what-if")),
    _m("brain.work.briefing", "Morning briefing", "What the morning briefing said.",
       area="brain", view="work", names=("morning briefing", "briefing")),
    _m("brain.work.jobs", "Background jobs", "Long jobs Atlas is running.",
       area="brain", view="tasks", names=("background jobs", "background work")),
    # The Story desk (2026-12-25, jarvis_story_desk.py): a row that opens the desk -
    # its own window on the PC, its own screen on the phone.
    _m("brain.work.stories", "Story desk",
       "Record your family's stories and write them in your own words.",
       area="brain", view="work", names=("story desk", "the story desk", "stories", "family stories")),
    # "Undo shelf" (`brain.work.undo`) was retired on 2026-12-13: nothing ever
    # put an entry on it (jarvis_undo.py's record() has no caller), so both
    # apps drew an empty shelf. A change is now undone from under the answer
    # that made it - the Undo button both apps draw from jarvis_receipts.py.
    # "Activity" (the parity audit of 2026-10-10): the phone HAS the
    # read-only list of cards already decided - its own "Past approvals"
    # screen (ApprovalsScreen.kt, net/PastApprovals.kt, reached from the
    # Inbox's ACTIVITY row) with its own Screen.APPROVALS destination. So it
    # is a BOTH feature. NOT separately hideable on the phone: the Inbox is a
    # never-hideable screen of its own and this is a row on it, the same shape
    # `settings.about` (above) and `brain.history.tags` (below) have.
    _m("brain.work.activity", "Activity", "What Atlas did lately.", BOTH,
       area="brain", view="tasks", hide=False, collapse=False,
       why="On the phone it is one row on Jobs and approvals, which is never hideable; there is no separate row to hide.",
       names=("activity",)),

    # ---- Brain: Projects -----------------------------------------------
    _m("brain.projects.progress", "Progress", "The activity heatmap and balance chart.",
       area="brain", view="projects", group="goals-projects", names=("progress", "heatmap")),
    # "Ask for a picture, and keep it" (the owner's decision of 2026-09-27;
    # pictures.patch, JARVIS-API section 129). The id is the SAME in both apps
    # even though the phone draws it in Brain -> Pictures and the PC draws it
    # above the project list (the module's own rule: one id means one feature).
    # Both draw the gallery, the prompts and "Make another"; the PC also has
    # the switch, the drawing program and the folder, which are the PC's own
    # business. The prompts are the owner's own words, so it hides with the
    # private lists.
    _m("brain.projects.pictures", "Pictures",
       "Ask for a picture in your own words, and see the ones you kept.",
       area="brain", view="projects", group="goals-projects",
       names=("pictures", "the pictures", "my pictures", "the picture gallery",
              "making pictures")),

    # ---- Brain: Now, Trust, Watch --------------------------------------
    _m("brain.now.right-now", "Right now", "What Atlas is doing and its power state.",
       area="brain", view="now", names=("right now",)),
    _m("brain.now.budget", "Attention budget", "How many interruptions are left.",
       area="brain", view="now", hide=False, kind="card",
       why="Pending attention is counted here, so it stays visible."),
    _m("brain.now.trace", "What Atlas is doing", "The tool steps, newest last.",
       area="brain", view="now", names=("trace", "what atlas is doing")),
    _m("brain.now.findings", "Findings", "What Atlas noticed on its own.", (PHONE,),
       area="brain", view="now", names=("findings",)),
    _m("brain.trust.rush-latch", "Rush latch banner", "Outside text that tried to raise the tier.",
       (PHONE,), area="brain", view="trust", hide=False, collapse=False, kind="answer",
       why="Safety: it must never vanish from the screen."),
    _m("brain.trust.content-risk", "Content risk", "Read-only content risk.", (DESKTOP,),
       area="brain", view="trust", hide=False,
       why="Inside Trust, which can never be hidden."),
    _m("brain.trust.ledger", "Audit chain", "The ledger's chain status.",
       area="brain", view="trust", hide=False,
       why="Inside Trust, which can never be hidden."),
    _m("brain.watch.watchlist", "GitHub watchlist", "The repos Atlas watches.",
       area="brain", view="watch", hide=False,
       why="Inside Watch, which can never be hidden."),

    # ---- Entry points (a button or row that only leads to a screen) ----
    # The phone's Home row drew this button until 2026-11-02. The owner then
    # asked for Appearance to be reachable only in Settings, and for a Reminders
    # button in the place the Appearance one left (the phone's `HomeNavRowTest`
    # is where that arrangement is held). So the id STAYS - ids are never reused
    # or renamed, and this phone still HAS Appearance - but it is `hide=False`
    # rather than the switch over a button that no longer exists: the Settings
    # Appearance row has its own id, `settings.appearance-card`, and THAT is the
    # one "Show or hide menus" offers. Left hideable, this would have been a
    # switch that turns nothing off.
    _m("entry.appearance", "Appearance",
       "Theme, faces and how it all looks; on the phone it is a row in Settings.",
       (PHONE,), area="entry", kind="entry", hide=False,
       why="Its Home button went on 2026-11-02 - Appearance is Settings-only on the "
           "phone now - so hiding this id would hide nothing. The Settings "
           "Appearance row has its own id, settings.appearance-card.",
       names=("appearance button",)),
    _m("entry.voice-check", "Voice check row", "The row that opens the voice check.", (PHONE,),
       area="entry", kind="entry", names=("voice check", "voice check row")),
    _m("entry.history", "History entry in Brain", "The row that opens your past chats.", (PHONE,),
       area="entry", kind="entry", names=("history entry",)),
    _m("entry.checks", "Connection status line", "The status line that opens Platform checks.",
       (PHONE,), area="safety", kind="entry", hide=False, collapse=False,
       why="It is the connection status (rule 4)."),
    _m("entry.help", "Help",
       "The Help entry: the Brain's \"Tutorials and the FAQ\".",
       area="brain", view="tutorials", kind="entry",
       hide=False, collapse=False, why="Settings and Help themselves always stay reachable.",
       names=("help", "the help button")),
    _m("entry.settings", "Settings", "The Settings entry.", area="safety", kind="entry",
       hide=False, collapse=False, why="Settings and Help themselves always stay reachable.",
       names=("settings", "the settings button")),

    # ---- The buttons under the chat box (2026-12-31: the phone shows only the
    # microphone there and keeps these in More). Hiding one takes it out of More
    # (phone) or off the chat bar (PC); the microphone is not on this list.
    _m("entry.dictate", "Dictate button",
       "Speak, and your words are typed into the chat box, not sent.",
       area="entry", kind="entry", names=("dictate", "dictate button", "dictation button")),
    _m("entry.voice-draft", "Voice draft button",
       "Record a message in pieces, play them back, then type it into the chat box.",
       (PHONE,), area="entry", kind="entry", names=("voice draft", "voice draft button")),
    _m("entry.tidy-up", "Tidy up button",
       "Fix spelling, grammar and punctuation of the words in the chat box.",
       area="entry", kind="entry", names=("tidy up", "tidy up button", "tidy button")),

    # ---- Safety areas that are not menus but are listed so nobody hides them
    _m("safety.approvals", "Approvals", "Approval cards, the widget, the notification.",
       area="safety", kind="answer", hide=False, collapse=False,
       why="Approvals must always be reachable.", names=("approvals", "the inbox", "inbox")),
    _m("safety.stale-link", "Stale-link banner", "The warning that the link is old.",
       area="safety", kind="answer", hide=False, collapse=False,
       why="Rule 4: acting is blocked when the event stream is stale."),
    _m("safety.crisis-help", "Crisis help", "The help line shown in an answer.",
       area="safety", kind="answer", hide=False, collapse=False,
       why="It lives in the answer itself and is never a menu.", names=("crisis help",)),
    _m("safety.stop-everything", "Stop everything", "The hotkey, tray entry and phone control.",
       area="safety", kind="answer", hide=False, collapse=False,
       why="Stop must always work.", names=("stop everything",)),
    _m("safety.live-stop", "Stop button in Atlas Live", "End Live.", (PHONE,),
       area="safety", kind="answer", hide=False, collapse=False,
       why="Stop must always work."),
)

# A card inside a Brain view is contained by that view's tab (hidden with it); a
# tab, a row and an entry cannot be folded (nothing to fold).
_VIEW_TAB = {"memory": "brain.tab.memory", "history": "brain.tab.history",
             "faculties": "brain.tab.faculties", "work": "brain.tab.work", "tasks": "brain.tab.tasks",
             "projects": "brain.tab.projects", "galaxy": "brain.tab.galaxy",
             "now": "brain.tab.now", "trust": "brain.tab.trust", "watch": "brain.tab.watch",
             "privacy": "brain.tab.privacy"}


def _finish(m: Menu) -> Menu:
    parent = m.parent
    if parent is None and m.area == "brain" and m.kind != "tab" and m.view in _VIEW_TAB:
        parent = _VIEW_TAB[m.view]
    collapse = m.collapse and m.kind in ("card", "plate")
    return replace(m, parent=parent, collapse=collapse)


MENUS = tuple(_finish(m) for m in MENUS)

# --------------------------------------------------------------------------
#   Look-ups
# --------------------------------------------------------------------------
_BY_ID = {m.id: m for m in MENUS}
_GROUP_BY_ID = {g.id: g for g in GROUPS}
GROUP_PREFIX = "group."

#: The buttons by the chat box (2026-12-31): "menu" reads "button" for these.
CHAT_BUTTON_IDS = ("entry.dictate", "entry.voice-draft", "entry.tidy-up")

#: The fixed never-hideable list: (id, reason), in menu order.
NEVER_HIDE: tuple = tuple((m.id, m.why) for m in MENUS if not m.hide)

#: The ids a person may hide, in list order.
HIDEABLE: tuple = tuple(m.id for m in MENUS if m.hide)


def menu(id_: str) -> Optional[Menu]:
    return _BY_ID.get(id_)


def group(id_: str) -> Optional[Group]:
    """A group by its id, with or without the "group." prefix."""
    if id_.startswith(GROUP_PREFIX):
        id_ = id_[len(GROUP_PREFIX):]
    return _GROUP_BY_ID.get(id_)


def group_id(g: Group) -> str:
    return GROUP_PREFIX + g.id


def members(group_: str, app: Optional[str] = None) -> tuple:
    """The menu ids in a group (with or without the prefix), for one app or all."""
    gid = group_[len(GROUP_PREFIX):] if group_.startswith(GROUP_PREFIX) else group_
    return tuple(m.id for m in MENUS
                 if m.group == gid and (app is None or app in m.apps))


def is_group_id(id_: str) -> bool:
    return id_.startswith(GROUP_PREFIX) and id_[len(GROUP_PREFIX):] in _GROUP_BY_ID


def children(id_: str) -> tuple:
    return tuple(m.id for m in MENUS if m.parent == id_)


def ancestors(id_: str) -> tuple:
    """The chain of parents, nearest first."""
    out = []
    m = _BY_ID.get(id_)
    while m is not None and m.parent:
        out.append(m.parent)
        m = _BY_ID.get(m.parent)
    return tuple(out)


def known(id_: str, app: Optional[str] = None) -> bool:
    """Is `id_` a menu or a group this app can act on?"""
    if is_group_id(id_):
        return bool(members(id_, app))
    m = _BY_ID.get(id_)
    return m is not None and (app is None or app in m.apps)


# --------------------------------------------------------------------------
#   Words (both apps show these, word for word; the fixture carries them)
# --------------------------------------------------------------------------
WORDS: dict = {
    "title": "Show or hide menus",
    "device_note": "This hides menus on this device only.",
    "help": ("Hiding a menu only tidies it away. Nothing is turned off, and Atlas can still "
             "do it when you ask. Asking Atlas to hide or show a menu changes every device "
             "that hears it."),
    "never_note": ("Some things always stay visible: approvals, security, What asks first, "
                   "and the connection status."),
    "tray_note": "The system-tray menu is not affected.",
    "none_hidden": "Nothing is hidden.",
    "hidden_line_one": "1 hidden - Show",
    "hidden_line_many": "{n} hidden - Show",
    "hidden_speech_one": "1 menu hidden. Show or hide menus.",
    "hidden_speech_many": "{n} menus hidden. Show or hide menus.",
    "show_everything": "Show everything",
    "visit_banner": "Shown for now.",
    "visit_keep": "Keep it visible",
    "visit_again": "Hide again",
    "state_expanded": "Expanded",
    "state_collapsed": "Collapsed",
    "hide_switch": "Hide {title}",
    "group_hides": "Hides {members}",
    "collapse": "Fold",
    "expand": "Open",
    "folded_line": "Folded. Tap Open to see it.",
    "edit": "Edit",
    "done_editing": "Done",
    "edit_help": ("Pin what you use most, or hide what you don't. Stop, approvals, privacy and "
                  "safety controls stay where they are."),
    "pin": "Pin",
    "unpin": "Unpin",
    "hide": "Hide",
    "show": "Show",
    "pinned_title": "Pinned",
    "hidden_title": "Hidden ({n})",
}

#: What Atlas says (jarvis_quick.py). The same for every device: the backend
#: does not know which app asked, so the words say "on the devices that are open".
REPLIES: dict = {
    "hide": "Done. On the devices that are open, the {title} menu is hidden. Nothing is turned "
            "off. Say \"show the {title} menu\" to bring it back.",
    "show": "Done. On the devices that are open, the {title} menu is showing.",
    "collapse": "Done. On the devices that are open, the {title} menu is folded to one line.",
    "expand": "Done. On the devices that are open, the {title} menu is open.",
    "reset": "Done. On the devices that are open, every menu is showing again.",
    "unknown": "I don't know a menu called that.",
    "never": "That one stays visible so you can always reach it.",
    "empty": "There is no {title} menu yet.",
    "cannot_collapse": "That menu cannot be folded.",
    "always": "That one is always visible.",
    "pin": "Done. On the devices that are open, the {title} menu is pinned to the top.",
    "unpin": "Done. On the devices that are open, the {title} menu is unpinned.",
    "edit": ("Opening edit mode on the devices that are open. Pin or hide anything that is not "
             "essential; Hidden lists what you hid."),
    "cannot_pin": "Only things you can hide can be pinned. That one stays where it is.",
}

ACTIONS = ("hide", "show", "collapse", "expand", "reset", "pin", "unpin", "edit")

#: What has a place on a page it can be moved to the top of.
PINNABLE_KINDS = ("card", "plate", "row")

#: The actions that name no menu: their route's target is "all".
NO_TARGET = ("reset", "edit")

#: Ids that are never hideable have a refusal name too, so "hide the security menu"
#: is answered plainly instead of falling through to the model.
_NAME_SUFFIX = re.compile(r"\s+(?:menus?|sections?)$")
_NAME_PREFIX = re.compile(r"^(?:the|my|all\s+of\s+the|all\s+of\s+my)\s+")


def normalise_name(text: str) -> str:
    s = " ".join(str(text or "").lower().replace("’", "'").replace("‘", "'").split())
    s = s.strip(" .,!?")
    for _ in range(3):
        n = _NAME_PREFIX.sub("", s)
        n = _NAME_SUFFIX.sub("", n)
        if n == s:
            break
        s = n
    return s.strip()


def _alias_table() -> dict:
    table: dict = {}
    for g in GROUPS:
        for name in (g.title.lower(),) + tuple(g.names):
            table.setdefault(normalise_name(name), GROUP_PREFIX + g.id)
    for m in MENUS:
        for name in (m.title.lower(),) + tuple(m.names):
            table.setdefault(normalise_name(name), m.id)
    return table


_ALIASES = _alias_table()

#: Names that only make sense as a menu (not as a bare phrase) never appear here.
ALL_MENUS_PHRASES = re.compile(
    r"(?:show|unhide)\s+(?:me\s+)?everything"
    r"|(?:show|unhide|restore|reset)\s+(?:me\s+)?(?:all|every)(?:\s+of)?"
    r"(?:\s+(?:my|the))?(?:\s+(?:hidden|folded|collapsed))?\s+menus?"
    r"|show\s+(?:me\s+)?(?:my\s+)?hidden\s+menus"
    r"|(?:unhide|reset)\s+(?:my\s+)?menus")


#: "edit mode", "edit the menus", "what's hidden": opens edit mode and the Hidden list.
EDIT_PHRASES = re.compile(
    r"(?:(?:open|start|turn on|go into|enter)\s+)?edit\s+mode"
    r"|edit\s+(?:my\s+|the\s+)?menus"
    r"|(?:what(?:'s| is| have i)|show(?:\s+me)?\s+(?:what(?:'s| is)))\s+hidden"
    r"|show\s+(?:me\s+)?(?:the\s+)?hidden\s+(?:list|items)")


def aliases() -> dict:
    """name -> menu id or group id, every name Atlas understands."""
    return dict(_ALIASES)


def resolve(name: str) -> Optional[str]:
    """A spoken menu name -> a menu id or "group.<id>", or None (never guess)."""
    return _ALIASES.get(normalise_name(name))


def title_of(id_: str) -> str:
    g = group(id_) if is_group_id(id_) else None
    if g is not None:
        return g.title
    m = _BY_ID.get(id_)
    return m.title if m else id_


# --------------------------------------------------------------------------
#   The reference state machine. The desktop's menu-visibility.js and the
#   phone's MenuState.kt do exactly this; the fixture carries worked cases so
#   neither can drift. `state` = {"hidden": [...], "collapsed": [...]}, plus
#   "pinned": [...] (newest first) only when something is pinned.
# --------------------------------------------------------------------------
@dataclass
class State:
    hidden: set = field(default_factory=set)
    collapsed: set = field(default_factory=set)
    pinned: list = field(default_factory=list)

    def as_dict(self) -> dict:
        out = {"hidden": sorted(self.hidden), "collapsed": sorted(self.collapsed)}
        if self.pinned:
            out["pinned"] = list(self.pinned)
        return out

    @staticmethod
    def of(d: Optional[dict]) -> "State":
        d = d or {}
        return State(set(d.get("hidden") or ()), set(d.get("collapsed") or ()),
                     list(d.get("pinned") or ()))


def sanitize(state: State, app: Optional[str] = None) -> State:
    """Drop stale ids: unknown ids, ids from another app, and any never-hideable id
    (a stored id that no longer exists is ignored, silently, and dropped on the next save)."""
    hidden = set()
    for i in state.hidden:
        if is_group_id(i):
            if members(i, app):
                hidden.add(i)
        else:
            m = _BY_ID.get(i)
            if m is not None and m.hide and (app is None or app in m.apps):
                hidden.add(i)
    collapsed = set()
    for i in state.collapsed:
        m = _BY_ID.get(i)
        if m is not None and m.collapse and (app is None or app in m.apps):
            collapsed.add(i)
    out = State(hidden, collapsed)
    for i in state.pinned:
        m = _BY_ID.get(i)
        if (m is not None and _pinnable(m) and (app is None or app in m.apps)
                and i not in out.pinned and not is_hidden(out, i)):
            out.pinned.append(i)
    return out


def is_hidden(state: State, id_: str, visit: frozenset = frozenset()) -> bool:
    """Is this menu hidden right now? A never-hideable menu never is. A menu in `visit`
    (opened for one visit by a link) is shown. A menu is hidden when its own id, its
    group's id, or a parent's id is hidden."""
    m = _BY_ID.get(id_)
    if m is None or not m.hide:
        return False
    if id_ in visit:
        return False
    if id_ in state.hidden:
        return True
    if m.group and (GROUP_PREFIX + m.group) in state.hidden:
        return True
    return bool(m.parent) and is_hidden(state, m.parent, visit)


def is_collapsed(state: State, id_: str, visit: frozenset = frozenset()) -> bool:
    m = _BY_ID.get(id_)
    return bool(m and m.collapse and id_ in state.collapsed and id_ not in visit)


def hidden_count(state: State, app: str) -> int:
    """The N in "N hidden - Show": a hidden group is ONE switch (its members are not
    counted again), and a menu hidden under a hidden parent is not counted again."""
    n = 0
    for g in GROUPS:
        if (GROUP_PREFIX + g.id) in state.hidden and members(g.id, app):
            n += 1
    for m in MENUS:
        if app not in m.apps or not m.hide:
            continue
        if m.id not in state.hidden:
            continue
        if m.group and (GROUP_PREFIX + m.group) in state.hidden:
            continue
        if m.parent and (is_hidden(state, m.parent)):
            continue
        n += 1
    return n


def _all_members_of(cover: str) -> tuple:
    return members(cover) if is_group_id(cover) else children(cover)


def hide(state: State, id_: str, app: Optional[str] = None) -> str:
    """"ok" | "never" | "unknown"."""
    if is_group_id(id_):
        if not members(id_, app):
            return "unknown"
        state.hidden.add(id_)
        state.hidden.difference_update(members(id_))
        _drop_hidden_pins(state)
        return "ok"
    m = _BY_ID.get(id_)
    if m is None or (app is not None and app not in m.apps):
        return "unknown"
    if not m.hide:
        return "never"
    state.hidden.add(id_)
    _drop_hidden_pins(state)
    return "ok"


def _drop_hidden_pins(state: State) -> None:
    """Hiding something unpins it (and whatever is hidden with it)."""
    state.pinned[:] = [i for i in state.pinned if not is_hidden(state, i)]


def _pinnable(m) -> bool:
    """Only something that can be hidden AND has a place on a page: not a tab or a button."""
    return m.hide and m.kind in PINNABLE_KINDS


def pin(state: State, id_: str, app: Optional[str] = None) -> str:
    """"ok" | "cannot" | "unknown". Newest pin first; a hidden menu is shown again."""
    if is_group_id(id_):
        return "cannot" if members(id_, app) else "unknown"
    m = _BY_ID.get(id_)
    if m is None or (app is not None and app not in m.apps):
        return "unknown"
    if not _pinnable(m):
        return "cannot"
    if is_hidden(state, id_):
        show(state, id_, app)
    if id_ in state.pinned:
        state.pinned.remove(id_)
    state.pinned.insert(0, id_)
    return "ok"


def unpin(state: State, id_: str, app: Optional[str] = None) -> str:
    m = _BY_ID.get(id_)
    if m is None or (app is not None and app not in m.apps):
        return "unknown"
    if id_ in state.pinned:
        state.pinned.remove(id_)
    return "ok"


def show(state: State, id_: str, app: Optional[str] = None) -> str:
    """Showing a group clears the group id and its members. Showing one menu whose group
    or parent is hidden shows ONLY that menu: the cover's id is cleared and its other
    members are hidden one by one instead."""
    if is_group_id(id_):
        if not members(id_, app):
            return "unknown"
        state.hidden.discard(id_)
        state.hidden.difference_update(members(id_))
        return "ok"
    m = _BY_ID.get(id_)
    if m is None or (app is not None and app not in m.apps):
        return "unknown"
    state.hidden.discard(id_)
    covers = ([GROUP_PREFIX + m.group] if m.group else []) + list(ancestors(id_))
    for cover in covers:
        if cover in state.hidden:
            state.hidden.discard(cover)
            for other in _all_members_of(cover):
                if (other != id_ and other not in ancestors(id_)
                        and id_ not in ancestors(other) and _BY_ID[other].hide):
                    state.hidden.add(other)
    return "ok"


def collapse(state: State, id_: str, app: Optional[str] = None) -> str:
    """"ok" | "unknown" | "cannot"."""
    if is_group_id(id_):
        ids = [i for i in members(id_, app) if _BY_ID[i].collapse]
        if not members(id_, app):
            return "unknown"
        if not ids:
            return "cannot"
        state.collapsed.update(ids)
        return "ok"
    m = _BY_ID.get(id_)
    if m is None or (app is not None and app not in m.apps):
        return "unknown"
    if not m.collapse:
        return "cannot"
    state.collapsed.add(id_)
    return "ok"


def expand(state: State, id_: str, app: Optional[str] = None) -> str:
    if is_group_id(id_):
        if not members(id_, app):
            return "unknown"
        state.collapsed.difference_update(members(id_))
        return "ok"
    m = _BY_ID.get(id_)
    if m is None or (app is not None and app not in m.apps):
        return "unknown"
    state.collapsed.discard(id_)
    return "ok"


def reset(state: State) -> str:
    state.hidden.clear()
    state.collapsed.clear()
    return "ok"


def apply(state: State, action: str, id_: str = "", app: Optional[str] = None) -> str:
    if action == "hide":
        return hide(state, id_, app)
    if action == "show":
        return show(state, id_, app)
    if action == "collapse":
        return collapse(state, id_, app)
    if action == "expand":
        return expand(state, id_, app)
    if action == "reset":
        return reset(state)
    if action == "pin":
        return pin(state, id_, app)
    if action == "unpin":
        return unpin(state, id_, app)
    if action == "edit":
        return "ok"
    return "unknown"


def visit_set(id_: str) -> frozenset:
    """A link to a hidden menu shows THAT menu (and what contains it) for the visit
    only - not stored, and its group stays hidden."""
    if id_ not in _BY_ID:
        return frozenset()
    return frozenset((id_,) + ancestors(id_))


# --------------------------------------------------------------------------
#   Asking Atlas (jarvis_quick.py calls these; no model)
# --------------------------------------------------------------------------
def voice_change(action: str, name: str) -> tuple:
    """(reply, route) for "hide the finance menu". `route` is None when nothing is to
    be applied (unknown, refused, empty): `{"action", "target"}` otherwise."""
    if action in NO_TARGET:
        return REPLIES[action], {"action": action, "target": "all"}
    target = resolve(name)
    if target is None:
        return REPLIES["unknown"], None
    # The owner's own word for it ("quiz"), not the long card title.
    spoken = normalise_name(name)
    spoken = spoken[:1].upper() + spoken[1:] if spoken else title_of(target)
    if action == "pin" and (is_group_id(target) or not _pinnable(_BY_ID[target])):
        return REPLIES["cannot_pin"], None
    if is_group_id(target):
        if action == "unpin":
            return REPLIES["cannot_pin"], None
        if not members(target):
            return REPLIES["empty"].format(title=spoken), None
        if action == "hide" and not all(_BY_ID[i].hide for i in members(target)):
            return REPLIES["never"], None
        if action == "collapse" and not any(_BY_ID[i].collapse for i in members(target)):
            return REPLIES["cannot_collapse"], None
    else:
        m = _BY_ID[target]
        if action == "hide" and not m.hide:
            return REPLIES["never"], None
        if action == "show" and not m.hide:
            return REPLIES["always"], None
        if action == "collapse" and not m.collapse:
            return (REPLIES["never"] if not m.hide else REPLIES["cannot_collapse"]), None
        if action == "expand" and not m.collapse:
            return REPLIES["always"], None
    said = REPLIES[action].format(title=spoken)
    if target in CHAT_BUTTON_IDS:  # a button by the chat box, not a menu
        said = said.replace(" menu", " button")
    return said, {"action": action, "target": target}


def route_ok(route) -> bool:
    """Is `route` a well-formed `menu_visibility` value? (For tests and readers.)"""
    if not isinstance(route, dict) or route.get("action") not in ACTIONS:
        return False
    t = route.get("target")
    if route["action"] in NO_TARGET:
        return t == "all"
    return isinstance(t, str) and (t in _BY_ID or is_group_id(t))
