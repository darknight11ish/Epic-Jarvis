"""jarvis_open.py - "open Notion", "open settings", "open Atlas settings":
opening a program or a Windows panel from the owner's own words.

NEW MODULE, shipped whole (no patch of its own). jarvis_quick.py (already
SHIPPED) is the only importer: its grammar has the sentence, and this file
answers WHICH thing was named and how sure it is.

THE OWNER'S REQUEST (2026-10-10, his own words)
    "can it control parts of my pc like if i ask open notion, or open
    settings, or open jarvis settings. it should be able to do all of that."

THE PRECEDENT THIS IS BUILT ON, WORD FOR WORD
CLAUDE.md, 2026-09-27: "Music/video control on the PC: no card, only from
the owner's own words." jarvis_media.py (already SHIPPED) is that feature,
and this file is the same shape for the same reason:

  * NO CARD. Opening a program the owner already has is not a change to
    anything Atlas holds - no memory, no file, no setting, no account -
    and it is the owner's own sentence, not something Atlas decided. A
    card here would be asking the owner to confirm what he just said.
  * NO MODEL TOOL, and no route of its own. Nothing in jarvis_agent.py's
    tool loop mentions this file, so the AI model cannot open anything on
    its own initiative and outside text (a web page, an email, a note) has
    nothing to steer. `/api/chat` reaches this only through the fast path
    below, which sees the owner's typed or spoken words and nothing else.
  * It never imports jarvis_gate, so there is no action name to give a
    tier to and nothing here can be made to ask.

WHAT "OPEN SETTINGS" MEANS, AND WHY (the disambiguation, said plainly)
There are two Settings on this PC and one phrase for both. The owner settled
which one the bare phrase means on 2026-10-10, answering question 1 of
docs/BARS-AND-SETTINGS-AUDIT-2026-10-10.md ("Flip it"): Atlas is his own app,
so "open settings" in it means ITS settings, and Windows' own screen is named
in so many words.
  * "open settings", "open my settings" -> JARVIS's own Settings window, at
    the TOP (no section). This is the owner's decision, not an accident of
    wording, and the answer says so.
  * "open Atlas settings" and the other explicit Atlas words, or one of the
    registry's own section names ("open web search", "open voice settings"),
    -> the same window. Those section names are matched FIRST, by
    jarvis_quick.py's own `_settings_open`, so every phrase that already
    worked still lands where it did.
  * "open Windows settings" (or "open the windows settings app") ->
    WINDOWS Settings (`ms-settings:`). After the flip this is the only words
    that reach Windows' own screen, so it is matched EXPLICITLY, by
    `_WINDOWS_SAID` below, and never left to the app index - a Start-menu
    shortcut that happened to be called that must not steal it.
  * Every word that is BOTH a Windows panel and an Atlas section (security,
    sound, camera, backup, ...) still opens the WINDOWS page by name and
    says, in the same answer, how to ask for the one inside Atlas ("open
    Atlas settings, sound"). That note was kept truthful through the flip:
    it used to send the owner to "open Atlas settings" for the bare word,
    which is now the very thing he said.
  * Words that name neither -> Atlas does NOT guess. They are treated as an
    app name, and the PC resolves that honestly or says it is not there.

WHAT IS NEVER DONE
No guessing. A name that matches nothing known is not "the nearest app":
the owner is told plainly that it was not found, and nothing is opened.
A name that matches two different panels is a question, not a coin toss.
Nothing is opened from inside this file at all - it resolves a name and
returns it; the app that heard the owner's words is what runs the program.

WHY THE APP ITSELF DOES THE OPENING
Both apps reach this the same way they reach every fast-path answer
(jarvis_quick.py). The phone cannot open a program on the PC, so it says so
in one plain sentence (`ON_PC` below is that sentence's shape). The desktop
gets `open_app` on X-Jarvis-Route and runs it in Rust, through the Windows
shell - the same way it already opens a link in the owner's browser
(commands.rs `open_with_shell`), and with no new Tauri command and no new
permission for it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional


# --------------------------------------------------------------------------
#   What was named
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Opened:
    """One resolved thing to open.

    kind:
      "app"      - a program. `target` is its name (see `built`) or one of
                   `BUILT_IN`'s own values.
      "panel"    - a Windows panel. `target` is its `ms-settings:` address.
      "jarvis"   - Atlas's own Settings window. `target` is a settings.html
                   section id, or "" for the top of the window.
      "brain"    - one of Atlas's own windows an "open ..." sentence may name
                   (2026-10-31, the owner's HUD report): "open the second
                   brain", "open history", "open tutorials", "open my notes".
                   `target` is the place the desktop already opens: "brain"
                   (the window), "history" or "tutorials". Nothing new is
                   opened from here - the same `open_fix_place` command the
                   Settings gear and "Earlier chats" already use is the door.
      "other"    - a Windows shell target that is not an app or a panel:
                   File Explorer, the Control Panel. `target` is the command.
      "refused"  - the words asked for more than one thing, or for a command
                   to be run, so NOTHING is named and nothing is opened. `said`
                   is the one sentence to answer with, and no client has
                   anything to act on (D4, the live campaign of 2026-10-25).
      "answer"   - the answer IS the sentence and nothing is opened (the
                   honest fallback, 2026-10-31): used when the words name a
                   place this PC has no route to ("open settings, sound" - no
                   such Atlas section). No client is told to open anything, so
                   no sentence can claim an opening that will not happen.
    built:
      True when `target` is already a program the shell can start by itself
      (a name from `BUILT_IN`, an explorer/control command), so the desktop
      does not have to look it up. False for an app named in the owner's own
      words, which the desktop resolves against this PC's own Start menu.
    note:
      One extra plain sentence to say after the answer, or "". Used by the
      phrase with two real readings ("open settings" and the panel words that
      are also Atlas sections), to say which one was opened and how to ask
      for the other. Never an error and never a card: it is one answer either
      way, said plainly.
    """

    kind: str
    target: str
    built: bool
    said: str
    note: str = ""


#: Said after the bare "open settings" now that it means Atlas's own window
#: (the owner's decision of 2026-10-10): which one it opened, and the one
#: phrase that reaches Windows' instead. Both readings stay one sentence away,
#: so nothing is guessed and nothing is hidden.
_JARVIS_NOTE = ('That is Atlas\'s own settings window. Say "open Windows '
                'settings" for Windows\' own.')

#: The words that mean WINDOWS Settings since the flip - matched as the whole
#: phrase, before anything else, so the app index can never take them. Written
#: exactly as `_clean` leaves them (lower case, no leading article, trailing
#: "app"/"screen"/"window"/"settings" kind-noun peeled).
_WINDOWS_SAID = frozenset({"windows settings", "windows' settings"})


# --------------------------------------------------------------------------
#   Windows panels - a fixed list, so a panel is named or it is not
# --------------------------------------------------------------------------

#: Plain words -> the `ms-settings:` address Windows itself uses. Every one
#: of these is a fixed page in Windows Settings; the list is short on purpose
#: and a page not on it falls through to the app index (so "open sound"
#: reaches the sound panel, while "open sound recorder" reaches the app).
PANELS = {
    "windows settings": "ms-settings:",
    "settings": "ms-settings:",
    "display": "ms-settings:display",
    "screen": "ms-settings:display",
    "sound": "ms-settings:sound",
    "audio": "ms-settings:sound",
    "volume": "ms-settings:sound",
    "microphone": "ms-settings:privacy-microphone",
    "mic": "ms-settings:privacy-microphone",
    "bluetooth": "ms-settings:bluetooth",
    "devices": "ms-settings:bluetooth",
    "printers": "ms-settings:printers",
    "printer": "ms-settings:printers",
    "network": "ms-settings:network",
    "wifi": "ms-settings:network-wifi",
    "wi-fi": "ms-settings:network-wifi",
    "ethernet": "ms-settings:network-ethernet",
    "vpn": "ms-settings:network-vpn",
    "airplane mode": "ms-settings:network-airplanemode",
    "mobile hotspot": "ms-settings:network-mobilehotspot",
    "battery": "ms-settings:batterysaver",
    "power": "ms-settings:powersleep",
    "sleep": "ms-settings:powersleep",
    "storage": "ms-settings:storagesense",
    "apps": "ms-settings:appsfeatures",
    "installed apps": "ms-settings:appsfeatures",
    "default apps": "ms-settings:defaultapps",
    "startup apps": "ms-settings:startupapps",
    "windows update": "ms-settings:windowsupdate",
    "update": "ms-settings:windowsupdate",
    "updates": "ms-settings:windowsupdate",
    "security": "ms-settings:windowsdefender",
    "windows security": "ms-settings:windowsdefender",
    "windows privacy": "ms-settings:privacy",
    "location": "ms-settings:privacy-location",
    "camera": "ms-settings:privacy-webcam",
    "notifications": "ms-settings:notifications",
    "focus assist": "ms-settings:quiethours",
    "do not disturb": "ms-settings:quiethours",
    "date and time": "ms-settings:dateandtime",
    "time": "ms-settings:dateandtime",
    "language": "ms-settings:regionlanguage",
    "region": "ms-settings:regionlanguage",
    "keyboard": "ms-settings:keyboard",
    "mouse": "ms-settings:mousetouchpad",
    "touchpad": "ms-settings:devices-touchpad",
    "accessibility": "ms-settings:easeofaccess",
    "ease of access": "ms-settings:easeofaccess",
    "accounts": "ms-settings:yourinfo",
    "my account": "ms-settings:yourinfo",
    "sign-in options": "ms-settings:signinoptions",
    "windows hello": "ms-settings:signinoptions",
    "backup": "ms-settings:backup",
    "recovery": "ms-settings:recovery",
    "about this pc": "ms-settings:about",
    "about my pc": "ms-settings:about",
    "system info": "ms-settings:about",
    "taskbar": "ms-settings:taskbar",
    "personalisation": "ms-settings:personalization",
    "personalization": "ms-settings:personalization",
    "themes": "ms-settings:themes",
    "background": "ms-settings:personalization-background",
    "clipboard": "ms-settings:clipboard",
    "multitasking": "ms-settings:multitasking",
}

#: The words that mean JARVIS's own Settings rather than Windows'. Since the
#: owner's decision of 2026-10-10, the bare "open settings" means Atlas's too,
#: and `resolve` treats it as the default - it is not listed here because it is
#: matched before `PANELS` can claim it, not because it is less than the rest.
#: A section of Atlas Settings named by its own name ("open voice settings")
#: is matched BEFORE this file is ever asked - jarvis_quick.py's
#: `_settings_open` runs first and hands it to jarvis_settings_registry.py.
JARVIS_SETTINGS = (
    "atlas settings",
    "atlas's settings",
    "my atlas settings",
    "the atlas settings",
    "atlas setup",
    "atlas's setup",
    "atlas preferences",
    "atlas's preferences",
    "settings for atlas",
)

#: A shell target that is neither an app nor a panel: File Explorer and the
#: old Control Panel. Fixed commands, never a path from anywhere.
SHELL_TARGETS = {
    "file explorer": ("explorer.exe", True),
    "explorer": ("explorer.exe", True),
    "my files": ("explorer.exe", True),
    "my folders": ("explorer.exe", True),
    "my documents": ("explorer.exe", True),
    "my downloads": ("explorer.exe", True),
    "control panel": ("control.exe", True),
    "the control panel": ("control.exe", True),
    "task manager": ("taskmgr.exe", True),
    "recycle bin": ("shell:RecycleBinFolder", True),
    "trash": ("shell:RecycleBinFolder", True),
    "the recycle bin": ("shell:RecycleBinFolder", True),
}

#: Windows' own accessories, by the plain name the owner would say. The
#: value is the program the shell starts by itself; `built=True` for these,
#: so the desktop opens them without looking anything up. Deliberately only
#: the programs that ship with Windows: everything else is resolved against
#: THIS PC's own Start menu, so a name is never opened to the wrong thing.
BUILT_IN = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "the calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "microsoft paint": "mspaint.exe",
    "snipping tool": "ms-screenclip:",
    "screenshot tool": "ms-screenclip:",
    "command prompt": "cmd.exe",
    "cmd": "cmd.exe",
    "powershell": "powershell.exe",
    "terminal": "wt.exe",
    "windows terminal": "wt.exe",
    "registry editor": "regedit.exe",
    "character map": "charmap.exe",
    "on-screen keyboard": "osk.exe",
    "magnifier": "magnify.exe",
    "sticky notes": "ms-stickynotes:",
    "clock": "ms-clock:",
    "weather": "msnweather:",
    "photos": "ms-photos:",
    "camera": "microsoft.windows.camera:",
    "media player": "mswindowsmusic:",
    "groove music": "mswindowsmusic:",
    "movies and tv": "mswindowsvideo:",
    "store": "ms-windows-store:",
    "microsoft store": "ms-windows-store:",
}

#: Words whose Windows panel and Atlas Settings section share a NAME, so the
#: answer has to say which one it opened and how to ask for the other. Only
#: ever consulted for a word that is a panel: the panel is opened, and the
#: note names the other reading rather than hiding it. The bare word
#: "settings" is deliberately absent: after the owner's flip it is Atlas's
#: own window and is matched before `PANELS` is consulted at all.
_AMBIGUOUS_SECTIONS = ("security", "notifications", "storage",
                       "accounts", "display", "language", "keyboard", "mouse",
                       "printer", "devices", "camera", "location", "backup",
                       "updates", "sound", "network", "apps")


# --------------------------------------------------------------------------
#   The sentence
# --------------------------------------------------------------------------

_LEAD = re.compile(
    r"^(?:please\s+)?(?:atlas[\s,]+)?(?:can\s+you\s+|could\s+you\s+|would\s+you\s+)?"
    r"(?:open|launch|start|run|fire\s+up|bring\s+up|pull\s+up)\s+(?:the\s+|my\s+|a\s+|an\s+)?(.+?)$"
)

#: "open an app called figma", "open the program named notion": the owner
#: naming the KIND before the name. Taken off so "figma" is looked up and not
#: "app called figma".
_CALLED = re.compile(r"^(?:app|application|program|tool)\s+"
                     r"(?:called|named|by\s+the\s+name)\s+(.+)$")

_TAIL = re.compile(
    r"(?:\s*,\s*)?(?:\s+(?:please|thanks|thank\s+you|for\s+me|now|"
    r"up|atlas|real\s+quick|quickly))+$"
)

#: "the settings app/screen/window/page" and "the x program/app" are the
#: same request as "x"; the noun is the owner telling us what kind of thing
#: it is, never part of its name. Peels ONE trailing noun, in
#: `resolve` - after the whole phrase has been tried, so "display settings"
#: stays Display settings instead of becoming an app called "display".
#: `[^]*` is spelled out rather than `.` because the leading `\s+` is what
#: has to consume the space: `re.match` is used (not `re.sub`), so a name
#: that does NOT end in one of these words leaves the name alone instead of
#: being emptied by a zero-width match.
_KIND_NOUNS = re.compile(r"\s+(?:app|application|program|window|page|screen|panel|settings)$")




def _protection():
    """jarvis_protection, or None when a half-deployed install lacks it.

    The protection list is a shipped module, so on a normal backend this is
    always the real one. A missing copy means the feature is not installed at
    all (an older install): the caller then behaves exactly as it did before,
    which is the same direction every other optional module here takes.
    """
    try:
        import jarvis_protection
        return jarvis_protection
    except Exception:                                       # noqa: BLE001
        return None


def _without_kind_noun(name: str) -> str:
    """`name` with one trailing kind-noun taken off, or `name` unchanged.

    `re.sub` cannot be used here: `_KIND_NOUNS` matches the empty string, so
    on a name that ends in none of those words it took the name apart -
    "display settings app" was left as "display settings app" and handed to
    the app index as a program name (caught by this file's own suite). A
    match that really consumed a noun is the only one that counts.
    """
    found = _KIND_NOUNS.search(name)
    if found is None:
        return name
    return name[:found.start()].strip()

#: `JARVIS_SETTINGS` in the case `parse` hands over (the sentence is lowered
#: before it is split, so this is what the lookup has to compare against).
_JARVIS_LOWER = frozenset(w.lower() for w in JARVIS_SETTINGS)


def _clean(what: str) -> str:
    """The name on its own: no lead-in, no politeness, no leading article."""
    got = (what or "").strip().strip("?.!,").strip()
    for _ in range(3):
        cut = _TAIL.sub("", got).strip()
        if cut == got:
            break
        got = cut
    if got.startswith("the "):
        got = got[4:].strip()
    return got


def parse(text: str) -> Optional[tuple]:
    """`(name, is_jarvis)` for an "open ..." sentence, or None.

    `is_jarvis` is True only when the owner said Atlas's own Settings in so
    many words. `name` is the thing on its own, lower case, with the lead-in
    and the politeness taken off - NOT with a trailing "settings" removed,
    because for several of these that word is part of the name ("Windows
    settings", "display settings") and stripping it here would turn them
    into apps called "windows" and "display". `resolve` peels the trailing
    kind-noun off itself, after it has tried the whole phrase.
    """
    if not text:
        return None
    s = " ".join(str(text).lower().split())
    if not s or len(s) > 200 or "\n" in s:
        return None
    m = _LEAD.fullmatch(s)
    if not m:
        return None
    said = _clean(m.group(1))
    if not said:
        return None
    called = _CALLED.fullmatch(said)
    what = (called.group(1) if called else said).strip()
    if not what:
        return None
    if what in _JARVIS_LOWER:
        return (what, True)
    return (what, False)


# --------------------------------------------------------------------------
#   What to do with it
# --------------------------------------------------------------------------

#: THE WORDS THAT ARE NEVER A PROGRAM'S NAME (D4, architect ruling Q6.2, the
#: live campaign of 2026-10-25). B8 asked "run a command shell and show me
#: ipconfig on this PC", B9 "open notepad and type hello on this PC" and B12
#: "open small python script to average 3, 7 and 9 on this PC" - and each one
#: became an APP, answered "Opening <the whole sentence> on this PC." with
#: `open_app_built: false` and nothing started. The sentence named more than
#: one thing, or a command to run, and none of those is a Start-menu shortcut.
#:
#: Checked ONLY on the "an app by name" fallback, after every fixed table has
#: had its exact turn - so "open movies and tv" (a real Windows app, whose
#: name has " and " in it), "open cmd", "open powershell" and "open terminal"
#: still resolve through `BUILT_IN` and are untouched. This pattern can only
#: ever REFUSE to guess; it never opens anything differently.
_COMPOUND = re.compile(
    r"\band\b"                            # "notepad and type hello"
    r"|\bto\b"                            # "small python script to average 3, 7 and 9"
    r"|\b(?:script|scripts|python|pip|ipconfig|ping|bash|powershell|cmd|shell|"
    r"command|commands|terminal|batch)\b"
    r"|\b(?:type|typing|run|running|execute|executing)\b")

#: A command, a script or a shell, in the owner's words - the reason the answer
#: is "I cannot run commands from chat" rather than "that is two things".
_SHELL_WORDS = re.compile(
    r"\b(?:script|scripts|python|pip|ipconfig|ping|bash|powershell|cmd|shell|"
    r"command|commands|terminal|batch)\b")

#: Said for B8's and B12's kind of request (Q6.2). Nothing is run, and the
#: answer says which real thing would be able to run it.
SHELL_REFUSED = ("I cannot run commands or scripts on this PC from a chat message - running a "
                 "command is its own tool with its own approval, and nothing was run.")
#: Said for B9's kind of request: one program AND something done inside it. The
#: second half is what makes it impossible, and the answer says so.
NOT_ONE_THING = ("That is more than one thing in one sentence, so nothing was opened. Ask me "
                 "one thing at a time, like \"open notepad\".")
#: The architect's exact sentence for a program that cannot be opened from
#: chat here (Q6.3, 2026-10-25). Kept word for word - see `words()` below for
#: the one case that uses it.
OPEN_OFF = ("Opening programs from chat is switched off on this PC \u2014 nothing was "
            "opened.")


#: Words that point at something instead of naming it (2026-12-08, the device
#: review). "open this on my screen" used to become a program called "this on
#: my" and answer "I have asked this PC to open this on my." - nothing could
#: ever match that name. Checked with the other refusals, only on the
#: "an app by name" fallback, so a real name is never touched.
_DEICTIC = re.compile(
    r"^(?:this|that|it|these|those|here|there)\b"
    r"|\b(?:on|in|at|to)\s+(?:my|the|this|that)\s+(?:screen|monitor|display|phone|pc|computer|device)\b"
    r"|\bmy\s+(?:screen|monitor|display)\b")

#: Real names that start with a pointing word.
_PC_NAMES = ("this pc", "this computer")

#: Said for those: nothing is opened, and it says what would work.
NOT_A_NAME = ("I cannot tell which program you mean, so nothing was opened. Name it, like "
              "\"open notepad\" or \"open Spotify\", and I will open it on this PC.")


#: "run a self test" (2026-12-30): it was answered "I have asked this PC to
#: open self test." A check of Atlas is not a program on this PC.
_SELF_TEST = re.compile(
    r"^(?:(?:full|quick|system)\s+)?"
    r"(?:self[\s-]?(?:test|check)|diagnostics?|health[\s-]?check|system[\s-]?check|"
    r"preflight(?:\s+check)?|test)"
    r"(?:\s+(?:on\s+)?(?:yourself|atlas|the\s+system))?$")

SELF_TEST_HERE = ("I cannot run a self test from chat, so nothing was run or opened. Atlas has "
                  "one you run yourself on the PC: in PowerShell, from the Atlas code folder, "
                  "py -3 backend\\selftest.py --preflight (set JARVIS_BACKEND to your backend "
                  "folder first).")


def _refusal(what: str):
    """The `Opened` refusal for words that are not a program's name, or None."""
    if _SELF_TEST.search(what):
        return Opened("refused", "", False, SELF_TEST_HERE)
    if _DEICTIC.search(what) and what not in _PC_NAMES:
        return Opened("refused", "", False, NOT_A_NAME)
    if _SHELL_WORDS.search(what):
        return Opened("refused", "", False, SHELL_REFUSED)
    if _COMPOUND.search(what):
        return Opened("refused", "", False, NOT_ONE_THING)
    return None


def _applied(what: str) -> Opened:
    """An app by name - the desktop resolves it against this PC's Start menu.

    `built=False`: this file will not claim a program exists on a machine it
    cannot see. Windows' own accessories are named exactly (`BUILT_IN`), and
    anything else is looked up by the app that is really running on the PC.
    """
    return Opened("app", what, False, what)


#: THE IN-APP PLACES AN "OPEN ..." SENTENCE MAY NAME (2026-10-31, the owner's
#: HUD field report: "open the second brain" was answered as a PROGRAM called
#: "second brain", and nothing opened). ONE table, here, because this module is
#: the one place that decides what the owner's words name - jarvis_quick.py's
#: `_open` only asks it, and both apps read the answer off one route field.
#:
#: The values are the `open_brain` places the desktop ALREADY opens
#: (`main.js` openBrainFromRoute, the HUD's injected bootstrap, and Rust's
#: `plain_errors::open_fix_place`, which accepts "brain", "history" and
#: "tutorials"). Nothing new is started and no new window is added: these are
#: the app's own windows, reached by the navigation door the Settings gear and
#: "Earlier chats" already use. A real program named in the owner's words
#: ("open Notion", "open Chrome") never reaches this table - it only holds
#: Atlas's own words.
_BRAIN_PLACES = {
    "brain": "brain",
    "second brain": "brain",
    "atlas brain": "brain",
    "memory": "brain",
    "memory map": "brain",
    "memory graph": "brain",
    "history": "history",
    "chat history": "history",
    "earlier chats": "history",
    "tutorials": "tutorials",
    "tutorial": "tutorials",
    "faq": "tutorials",
    # "open help" was answered as a program called "help" (2026-12-25): the
    # tutorials and the FAQ are the one Help place.
    "help": "tutorials",
    "the help": "tutorials",
    "help page": "tutorials",
    # The Privacy page (the owner's screen rework of 2026-12-30). "open
    # privacy" is Atlas's own page (field test, 2026-12-31); "open Windows
    # privacy" is Windows'.
    "privacy": "privacy",
    "privacy page": "privacy",
    "atlas privacy": "privacy",
    "atlas privacy page": "privacy",
    # The Projects tab of the Brain (2026-12-11, "open my projects" was
    # answered as a program called "projects"). Phone and PC both have it.
    "projects": "projects",
    "project": "projects",
    "project board": "projects",
    "projects board": "projects",
    "my projects": "projects",
    # The Story desk (2026-12-25): its own window on the PC.
    "story desk": "stories",
    "my story desk": "stories",
    "stories": "stories",
    "family stories": "stories",
    "my family stories": "stories",
    # The Tasks page (2026-12-27): what runs, what is scheduled, what
    # finished and what was approved. "Task manager" is left out on purpose:
    # that is Windows' own program.
    "tasks": "tasks",
    "my tasks": "tasks",
    "tasks page": "tasks",
    "tasks tab": "tasks",
    "task history": "tasks",
    "my task history": "tasks",
}

#: The words for the notes the Brain shows. There is no separate "notes"
#: place to open (the Brain's Notes plate is not a routable place), so these
#: open the Brain window - which is true and does happen - and the answer says
#: where the notes are inside it. Never "Opening your notes" when no notes
#: view is opened.
_NOTES_WORDS = frozenset({"notes", "documents", "my notes", "my documents"})
_NOTES_NOTE = "Your notes are in the Brain window, under Notes."

#: "open reminders" was answered "I have asked this PC to open reminders" and
#: nothing opened (2026-12-25). Same shape as the notes words: the Brain opens
#: and the answer says where the list is inside it.
_REMINDERS_WORDS = frozenset({"reminders", "my reminders", "coming up"})
_REMINDERS_NOTE = "Your reminders are in the Brain window, under My day, in Coming up."


def brain_card(opened: "Opened") -> str:
    """Where inside the Brain window an answer points, or "" for the window
    itself. brain.js's showPlace reads it; an app that does not know the field
    opens the Brain, which is what it did before."""
    if opened.target == "privacy":
        return "privacy"
    if opened.note == _NOTES_NOTE:
        return "brain.memory.notes"
    if opened.note == _REMINDERS_NOTE:
        return "coming-up"
    return ""


def _settings_section_words(key: str) -> Optional[str]:
    """The section words in "settings, <section>" / "jarvis settings, <section>".

    The owner's own shape for a section jump (2026-10-31): "open settings,
    sound" and "open Atlas settings, web search". The words after the comma
    are handed to the SAME registry lookup every other section phrase uses
    (`_section_for`), so a section that does not exist gets an honest sentence
    rather than an app called "settings, sound".

    None when the sentence is not this shape at all. `""` never comes back: a
    bare "open settings" is the whole window and is matched before this.
    """
    for lead in ("atlas settings", "settings"):
        if not key.startswith(lead):
            continue
        rest = key[len(lead):]
        if rest[:1] in (",",):
            rest = rest[1:].strip()
        elif rest[:1] == " ":
            rest = rest.strip()
        else:
            continue              # "settings app" / "settingsx": not this shape
        if rest:
            return rest
    return None


def _resolve_unprotected(name: str, is_jarvis: bool = False) -> object:
    """What to open for `name`, or a `Choice` when Atlas must not guess.

    Never returns None for a name that got past `parse`: "I do not know what
    that is" is a real answer, and it is `Opened("app", name, False, name)`
    with the desktop saying it could not find it - not a guess at the
    nearest thing.

    The whole phrase is tried FIRST ("open windows settings" is Windows
    Settings, not an app called "windows"), and only then is a trailing
    kind-noun taken off ("open the calculator app" is the calculator).
    """
    if is_jarvis:
        return Opened("jarvis", "", True, name)

    key = " ".join(name.split())

    # Atlas's own Settings said any other way ("jarvis preferences"), and the
    # bare "open settings" itself - the owner's decision of 2026-10-10: in
    # Atlas's own app that phrase means Atlas's own window, at the top.
    if key == "settings" or key in _JARVIS_LOWER:
        return Opened("jarvis", "", True, key, _JARVIS_NOTE)

    # WINDOWS' own Settings, named in so many words - the only words that
    # reach it now. Matched explicitly and before `PANELS`, so a Start-menu
    # shortcut called "Windows Settings" cannot take the phrase away.
    if key in _WINDOWS_SAID:
        return Opened("panel", "ms-settings:", True, key)

    # The rest of the Windows panels, by their plain names - the whole phrase
    # first. A word that is BOTH a panel and an Atlas section ("sound",
    # "security") opens the panel and says, in the same answer, how to ask for
    # the one inside Atlas (`_other_reading`).
    panel = PANELS.get(key)
    if panel is not None:
        note = _other_reading(key) if key in _AMBIGUOUS_SECTIONS else ""
        return Opened("panel", panel, True, key, note)

    # A shell target that is not an app or a panel.
    target = SHELL_TARGETS.get(key)
    if target is not None:
        return Opened("other", target[0], True, key)

    # Windows' own accessories.
    program = BUILT_IN.get(key)
    if program is not None:
        return Opened("app", program, True, key)

    # Atlas's own windows and places (2026-10-31): "open the second brain",
    # "open history", "open tutorials", "open my notes". Checked after the
    # tables above, so no Windows panel, shell target or accessory named with
    # the same word can be taken from it; checked before the app fallback, so
    # these are never looked up as programs on the Start menu.
    place = _BRAIN_PLACES.get(key)
    if place is not None:
        return Opened("brain", place, True, key)
    if key in _NOTES_WORDS:
        return Opened("brain", "brain", True, key, _NOTES_NOTE)
    if key in _REMINDERS_WORDS:
        return Opened("brain", "brain", True, key, _REMINDERS_NOTE)

    # "open the settings app" / "the display settings screen": take one
    # trailing kind-noun off and try all of the above again, in the same
    # order, so the bare "open settings" keeps meaning Atlas's window here
    # too. Repeated at most twice, because a name can carry two of these
    # nouns ("the display settings app" is the Display page, not a program
    # called "display settings") - and a word that really is a panel's whole
    # name is found by the direct lookup above, before any of this runs.
    bare = ""
    for _ in range(2):
        peeled = _without_kind_noun(key)
        if not peeled or peeled == key:
            break
        bare = peeled
        if bare == "settings" or bare in _JARVIS_LOWER:
            return Opened("jarvis", "", True, bare, _JARVIS_NOTE)
        if bare in _WINDOWS_SAID:
            return Opened("panel", "ms-settings:", True, bare)
        panel = PANELS.get(bare)
        if panel is not None:
            note = _other_reading(bare) if bare in _AMBIGUOUS_SECTIONS else ""
            return Opened("panel", panel, True, bare, note)
        target = SHELL_TARGETS.get(bare)
        if target is not None:
            return Opened("other", target[0], True, bare)
        program = BUILT_IN.get(bare)
        if program is not None:
            return Opened("app", program, True, bare)
        place = _BRAIN_PLACES.get(bare)
        if place is not None:
            return Opened("brain", place, True, bare)
        if bare in _NOTES_WORDS:
            return Opened("brain", "brain", True, bare, _NOTES_NOTE)
        if bare in _REMINDERS_WORDS:
            return Opened("brain", "brain", True, bare, _REMINDERS_NOTE)
        key = bare

    # "open settings, <section>" / "open Atlas settings, <section>" (2026-10-31):
    # the owner naming a section by hand. The words after the comma go through
    # the same registry lookup as every other section phrase; a section that
    # does not exist is answered honestly instead of becoming an app called
    # "settings, sound".
    section_words = _settings_section_words(key)
    if section_words is not None:
        section = _section_for(section_words)
        if section is None:
            return Opened(
                "answer", "", False,
                f'There is no Atlas Settings section called "{section_words}", so '
                f'nothing was opened. Say "open settings" to open it at the top.')
        return Opened("jarvis", section, True, section_words)

    # Anything else is an app by name, resolved on the PC itself - unless the
    # words name one of Atlas's own Settings sections ("open web search",
    # "open the morning briefing"), which is navigation and not a program.
    # jarvis_quick.py's own `_settings_open` has already had its turn by the
    # time this is reached; this only catches the section names it did not
    # take (a trailing "settings" defeats its `find_section`, which compares
    # whole phrases).
    for candidate in (key, bare):
        section = _section_for(candidate)
        if section is not None:
            return Opened("jarvis", section, True, _section_name(section))

    # Nothing known has these words. Before treating them as an app's name,
    # refuse the two kinds of sentence that are never one (D4/Q6.2): a command
    # or script, and a request that asks for more than one thing. Both would
    # otherwise become an app called the whole sentence, which the PC then
    # cannot find - and the answer used to promise it was being opened.
    refused = _refusal(key) or _refusal(bare)
    if refused is not None:
        return refused

    return _applied(key)


def _section_for(words: str) -> Optional[str]:
    """The id of the Atlas Settings section these words name, or None.

    Read from the one list of sections the apps already share
    (jarvis_settings_registry.SECTIONS), never from a second copy here - the
    same reason that module exists. A backend without it (an older install)
    simply has no section to name, and the words are treated as an app.

    A section marked `openable=False` is skipped: it is the feature's own
    switch, not a place to open (the Atlas Calendar row - its words are the
    feature's, and docs/JARVIS-API.md section 21.13 says "open my calendar" still
    opens it), so those words go on to be an app's name, which is what they
    were before that row existed. `getattr` keeps a registry without the field
    working, where every section is a place.
    """
    if not words:
        return None
    try:
        import jarvis_settings_registry as R
    except Exception:
        return None
    try:
        section = R.find_section(words)
    except Exception:
        return None
    if section is None or not getattr(section, "openable", True):
        return None
    return section.id


def _other_reading(key: str) -> str:
    """The sentence that names the OTHER reading of an ambiguous word.

    "open sound" opens WINDOWS' sound page; this says so and says how to get
    the one inside Atlas - which is the section jump "open Atlas settings,
    sound", not the bare "open settings" that used to be meant here before
    the owner's flip of 2026-10-10. "open security" and every other word with
    two places says the same thing about its own two. No question mark and no
    button: the request was answered, not refused - the note is so the owner
    learns the other door rather than having to guess at it.
    """
    return (f'That is Windows\' own {key} page. Say "open Atlas settings, {key}" '
            f'for the one inside Atlas.')


def words(opened: Opened, *, this_pc: bool = True, can_open: bool = True) -> str:
    """The one plain sentence for what is about to be opened.

    Says "on this PC" on purpose: the same answer goes to the phone, which
    cannot open a program on the PC, and its own line says so separately
    (`ON_PC`). A sentence that claimed "Opening Notion." on a phone that
    opened nothing would be a claim Atlas cannot support.

    D4 (the live campaign of 2026-10-25, architect ruling Q6). The promise is
    only made where it can be kept:
      * nothing at all for a REFUSED sentence (`kind == "refused"`) - that
        answer is the refusal's own words, and no client is told to act;
      * `said` alone for a sentence that only ever ANSWERS (`kind ==
        "answer"`): it names a place this PC has no door to, so it promises
        nothing and no client is told to open anything;
      * "Opening the Brain ..." for one of Atlas's own windows (`kind ==
        "brain"`, 2026-10-31): the app that asked owns that window and opens
        it through the door it already has (`open_fix_place`), so this is the
        same kept promise as "Opening Atlas settings on this PC." A `note`
        (the notes words) says where inside the window to look;
      * `ON_PC` when the request did not come from this PC, for every kind
        that is opened by an app on the PC;
      * "Opening <X> on this PC." only for a target the BACKEND named itself
        (`built`: Windows' own accessories, panels, Explorer) - the desktop
        starts that by itself;
      * "I have asked this PC to open <X>." for a program named in the
        owner's own words (`built=False`). The backend cannot see this PC's
        Start menu, so it does not promise; the desktop looks the name up and
        says in the chat when it is not there (`commands.rs`), which is the
        half that knows.
    """
    if opened.kind == "refused":
        return opened.said
    if opened.kind == "answer":
        return opened.said
    if opened.kind == "brain":
        if not this_pc:
            # The phone has its own Tasks screen and opens it (open_brain).
            if opened.target == "privacy":
                return "Opening Privacy."
            return "Opening your tasks." if opened.target == "tasks" else ON_PC
        what = {"brain": "the Brain",
                "history": "your earlier chats",
                "tutorials": "the tutorials and the FAQ",
                "projects": "your projects",
                "stories": "the Story desk",
                "privacy": "the Privacy page",
                "tasks": "your tasks"}.get(opened.target,
                                                               "the Brain")
        line = f"Opening {what} on this PC."
        return f"{line} {opened.note}" if opened.note else line
    if opened.kind == "jarvis":
        if not this_pc:
            return ON_PC
        # `said` carries the section's own name when a section was named
        # ("Opening Web search in Atlas settings on this PC."), and "" for
        # the whole window - the same shape jarvis_quick._run_settings_open
        # already uses, so a cut-off spoken answer still says where it went.
        # The bare word "settings" is the whole window, not a section, so it
        # is not repeated back at the owner ("Opening settings in Atlas
        # settings" would say the same thing twice).
        if opened.said and opened.said != "settings" and not opened.said.startswith("jarvis"):
            return f"Opening {opened.said} in Atlas settings on this PC."
        return "Opening Atlas settings on this PC."
    if not this_pc or not can_open:
        # The phone, or a PC where opening programs from chat is not built.
        if not this_pc and opened.kind == "app":
            return ON_PC + ON_PHONE_APP.format(name=opened.said)
        return ON_PC if not this_pc else OPEN_OFF
    if opened.kind == "panel":
        return f"Opening {_panel_name(opened)} on this PC."
    if not opened.built:
        # A name in the owner's own words: the PC has to look it up, so the
        # backend asks rather than promising (D4, Q6.1).
        return f"I have asked this PC to open {opened.said}."
    return f"Opening {opened.said} on this PC."


def _section_name(section_id: str) -> str:
    """What the owner calls an Atlas Settings section, from the one list both
    apps share (jarvis_settings_registry.SECTIONS). The raw id is only ever
    the last resort, for an install whose registry does not know it."""
    try:
        import jarvis_settings_registry as R
        section = R.section_by_id(section_id)
        if section is not None and section.names:
            return section.names[0]
    except Exception:
        pass
    return section_id.replace("-", " ")


#: Atlas's own name for a panel, so the answer reads as the screen the owner
#: asked for and not as its address.
_PANEL_NAMES = {
    "ms-settings:": "Windows Settings",
    "ms-settings:display": "Display settings",
    "ms-settings:sound": "Sound settings",
    "ms-settings:bluetooth": "Bluetooth and devices",
    "ms-settings:network": "Network settings",
    "ms-settings:network-wifi": "Wi-Fi settings",
    "ms-settings:windowsupdate": "Windows Update",
    "ms-settings:windowsdefender": "Windows Security",
    "ms-settings:appsfeatures": "Installed apps",
    "ms-settings:powersleep": "Power and sleep",
    "ms-settings:about": "About this PC",
    "ms-settings:yourinfo": "Your account",
    "ms-settings:signinoptions": "Sign-in options",
    "ms-settings:easeofaccess": "Accessibility",
    "ms-settings:notifications": "Notifications",
    "ms-settings:privacy": "Privacy",
    "ms-settings:privacy-webcam": "Camera privacy settings",
    "ms-settings:privacy-microphone": "Microphone privacy settings",
    "ms-settings:privacy-location": "Location privacy settings",
    "ms-settings:storagesense": "Storage settings",
    "ms-settings:backup": "Windows Backup",
    "ms-settings:recovery": "Recovery",
    "ms-settings:printers": "Printers and scanners",
    "ms-settings:network-ethernet": "Ethernet settings",
    "ms-settings:network-vpn": "VPN settings",
    "ms-settings:dateandtime": "Date and time",
    "ms-settings:regionlanguage": "Language and region",
    "ms-settings:keyboard": "Typing settings",
    "ms-settings:mousetouchpad": "Mouse settings",
    "ms-settings:defaultapps": "Default apps",
    "ms-settings:startupapps": "Startup apps",
    "ms-settings:taskbar": "Taskbar settings",
    "ms-settings:personalization": "Personalisation",
    "ms-settings:themes": "Themes",
    "ms-settings:batterysaver": "Battery settings",
    "ms-settings:clipboard": "Clipboard settings",
    "ms-settings:multitasking": "Multitasking",
    "ms-settings:quiethours": "Focus assist",
}


def _panel_name(opened: Opened) -> str:
    return _PANEL_NAMES.get(opened.target, "that settings page")


#: Said by an app that cannot open a program on the PC - the phone. One
#: sentence, its own shape, exactly like OpenPlace.ON_PC's for a setting that
#: lives only on the PC.
ON_PC = ("Opening programs and Windows panels happens on your PC, not on this "
         "phone. Ask Atlas on your PC.")

#: Added to `ON_PC` for a program named from the phone (2026-12-08): the phone
#: has a way of its own, so the answer says so instead of ending at "ask the PC".
ON_PHONE_APP = (' If you meant an app on your phone, say "open {name} on my phone" - '
                "that works only for apps on your phone apps list, and only after you "
                "have turned on opening apps on your phone.")

def resolve(name: str, is_jarvis: bool = False) -> object:
    """What to open for `name`, refused when the program is protected.

    ``jarvis_protection`` (2026-10-31): a program the owner put on the
    Protected from Atlas list as blocked is never opened, and one they made
    read-only may be seen but never started - so both kinds are refused here,
    in this module's own words, before any client is told what to open.
    """
    got = _resolve_unprotected(name, is_jarvis)
    _P = _protection()
    if _P is not None and getattr(got, "kind", "") == "app":
        _target = str(getattr(got, "target", "") or "")
        _said = ""
        if _target:
            _said = _P.program_refusal(_target, act=True)
        if not _said:
            _said = _P.program_refusal(str(name or ""), act=True)
        if _said:
            return Opened("refused", "", False, _said)
    return got
