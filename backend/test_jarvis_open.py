"""test_jarvis_open.py - "open Notion", "open settings", "open Atlas
settings" (jarvis_open.py; the owner's request of 2026-10-10).

    python3 backend/test_jarvis_open.py

Runs anywhere; no Windows, no Start menu, no program is ever started (this
module starts nothing at all - see its own docstring). What it proves:

1. The sentences the owner asked for land where he said: "open Notion" is an
   app, "open settings" is JARVIS's own Settings window at the top (the
   owner's decision of 2026-10-10, the "flip" answer to question 1 of
   docs/BARS-AND-SETTINGS-AUDIT-2026-10-10.md), and "open Windows settings"
   is Windows' own screen.
2. "settings" is disambiguated and said out loud: the answer names which one
   it opened and how to ask for the other, on BOTH readings - and Atlas's own
   sections still win when the owner names one ("open web search" is not an
   app).
3. "Open ..." never becomes a guess: a name that matches nothing is passed on
   to the PC to resolve and is NOT claimed to exist; a name is never given a
   nearest match; prose ("open a chat", "open my email") is not an app when
   the chat path owns it.
4. There is NO card, by construction: this module never imports jarvis_gate,
   and nothing in it starts a program (grep-checked for subprocess/startfile/
   Popen), exactly like jarvis_media.py's own rule.
5. jarvis_quick.py's fast path wires it up: the intent, the reply and every
   field X-Jarvis-Route needs - including the empty `open_place` that means
   "the top of the Settings window", which an empty string would otherwise
   drop on the floor.
6. Atlas's OWN windows (2026-10-31, the owner's HUD field report): "open the
   second brain" / "open brain" / "open memory" / "open the memory map" open
   the Brain window; "open history" / "open earlier chats" open it on
   History; "open tutorials" / "open the FAQ" on Tutorials; "open my notes" /
   "open notes" / "open documents" open the Brain and say where the notes
   are. They ride on the route's EXISTING `open_brain` field - the same door
   main.js's `openBrainFromRoute` and plain_errors.rs's `open_fix_place`
   already use - so no new field, route or command is added. "open settings,
   <section>" / "open Atlas settings, <section>" jump Settings on that
   section (the registry's own ids), and a section that does not exist is
   answered honestly with NO route field ("open settings, sound"). The
   program path ("open Notion", "open Chrome", "open the calculator"),
   the refusals, and "open my calendar" are held unchanged.
"""
from __future__ import annotations

import ast
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_open.py")
import jarvis_open as O  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond
                                                       else ""))


def where(sentence):
    """`(kind, target, note)` for a sentence, or None when it is not ours."""
    got = O.parse(sentence)
    if got is None:
        return None
    opened = O.resolve(got[0], got[1])
    return (opened.kind, opened.target, opened.note)


# --------------------------------------------------------------------------
#   The sentences the owner asked for, and where they land after the flip
# --------------------------------------------------------------------------

def t_the_three_sentences_he_asked_for():
    check("'open Notion' is an app, named as he said it",
          where("open Notion")[:2] == ("app", "notion"))
    check("'open settings' is JARVIS's own Settings window after the flip",
          where("open settings")[:2] == ("jarvis", ""))
    check("'open my settings' is Atlas's too - the same default",
          where("open my settings")[:2] == ("jarvis", ""))
    check("'open Atlas settings' is the same window, said explicitly",
          where("open Atlas settings")[:2] == ("jarvis", ""))
    check("'open atlas preferences' says the same thing",
          where("open atlas preferences")[:2] == ("jarvis", ""))
    # Punctuation, capitals and politeness are the owner's, not the name's.
    for said in ("Open Notion.", "Atlas, open Notion please", "can you open notion",
                 "launch notion", "please open Notion for me"):
        check(f"{said!r} is still Notion", where(said)[:2] == ("app", "notion"), where(said))


def t_settings_is_disambiguated_and_said_out_loud():
    # THE OWNER'S DECISION, said in the answer rather than left for him to
    # discover (2026-10-10, question 1 of the audit: "Flip it"). A bare "open
    # settings" is Atlas's own window, and the note names the one phrase that
    # reaches Windows' own. (Careful with the substring: the note quotes that
    # phrase, so `Windows settings` as one literal is split by the opening
    # quote mark - check the words, not the quoted sentence.)
    kind, target, note = where("open settings")
    check("'open settings' opens JARVIS's own Settings, at the top",
          (kind, target) == ("jarvis", ""), (kind, target))
    check("...and says which one it opened", "Atlas" in note, note)
    check("...and names Windows' own as the other door, in the words that reach it",
          "Windows" in note and "settings" in note, note)
    check("...and does NOT send him to the phrase he just said",
          "open Atlas settings" not in note, note)
    # The only words that reach Windows' own screen now. Both the whole phrase
    # and the phrase with a trailing kind-noun must land there: that peel is
    # the step that would otherwise let the app index take them.
    for said in ("open Windows settings", "open windows settings",
                 "open the windows settings app"):
        check(f"{said!r} is Windows' own screen", where(said)[:2] == ("panel", "ms-settings:"),
              where(said))
    # A Windows panel by name is a panel, not an app called "display".
    check("'open display settings' is the Display page",
          where("open display settings")[:2] == ("panel", "ms-settings:display"))
    check("'open sound' is the Sound page",
          where("open sound")[:2] == ("panel", "ms-settings:sound"))
    # ...and its note names the other reading - the section jump inside Atlas,
    # NOT the bare phrase, which is Atlas's own window already.
    note = where("open sound")[2]
    check("a word that is also an Atlas section says so",
          "Atlas" in note, note)
    check("...and names the section jump, not the bare phrase",
          "open Atlas settings, sound" in note, note)


def t_jarvis_sections_still_win_when_named():
    # jarvis_quick.py's own `_settings_open` runs first for these and owns the
    # answer - it is `settings_open` with the `open_settings` field both apps
    # already know, and that has not changed. What this checks is that the two
    # agree: jarvis_open.py resolves the same words to the SAME section id, so
    # neither can drift into sending the owner somewhere else.
    for said, section in (("open web search", "web-search"),
                          ("open voice settings", "voice"),
                          ("open the morning briefing", "briefing-settings"),
                          ("open the second graphics card", "second-card")):
        check(f"{said!r} resolves to the {section!r} section",
              where(said)[:2] == ("jarvis", section), where(said))
        check(f"...and the quick path still owns it as a settings jump",
              Q.match(said).name == "settings_open", Q.match(said))
    check("the section list is the apps' own, not a copy",
          "jarvis_settings_registry" in (
              HERE / "jarvis_open.py").read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
#   Never a guess
# --------------------------------------------------------------------------

def t_a_name_that_matches_nothing_is_not_claimed_to_exist():
    kind, target, _ = where("open Flurblesoft")
    check("an unknown name is handed to the PC to resolve", kind == "app")
    check("...as the owner's own words, not as a program this PC is told it has",
          target == "flurblesoft" and O.resolve("flurblesoft").built is False)
    check("Atlas does not claim it exists anywhere in the answer",
          "found" not in O.words(O.resolve("flurblesoft")).lower())


def t_windows_own_accessories_are_named_exactly():
    check("'open notepad' is notepad.exe", where("open notepad")[:2] == ("app", "notepad.exe"))
    check("'open calculator' is calc.exe", where("open calculator")[:2] == ("app", "calc.exe"))
    check("'open the calculator' drops the article",
          where("open the calculator")[:2] == ("app", "calc.exe"))
    check("'open an app called figma' looks up figma, not the phrase",
          where("open an app called figma")[:2] == ("app", "figma"))
    check("a built-in is marked built, so the PC does not have to look it up",
          O.resolve("notepad").built is True)
    for said, target in (("open file explorer", "explorer.exe"),
                         ("open control panel", "control.exe"),
                         ("open task manager", "taskmgr.exe")):
        check(f"{said!r} is the fixed shell command", where(said)[:2] == ("other", target))


def t_the_phrases_that_already_had_an_owner_still_do():
    # Prose and other features' sentences are not apps. These are checked
    # through jarvis_quick.py, where the ordering actually lives.
    check("'open a chat' is still the chat, not an app called chat",
          Q.match("open a chat").name == "open_chat")
    # D3 (the live campaign of 2026-10-25): "what time is it" used to be the
    # model's - it took 82.1 s and answered 10:42 AM while the PC read 20:16.
    # It is the PC's own clock now, in the fast path, and never the model's.
    check("'what time is it' is answered from this PC's clock, not the model",
          Q.match("what time is it").name == "time_now")
    check("'pause the music' is still music control",
          Q.match("pause the music").name == "media_pause")
    # "open my email" has no owner yet, so it is an app name and will be
    # reported as not found - which is honest, and is why the reply says so.
    check("an app that will not be found is still answered honestly",
          where("open my email")[0] == "app")


def t_a_sentence_that_is_not_an_open_request_is_not_ours():
    for said in ("", "open ", "notion", "what is open on my pc", "show me the settings",
                 "how do i open notion", "close notion", "open" + "x" * 300):
        check(f"{said[:24]!r} is not an 'open ...' request", O.parse(said) is None)


def t_a_trailing_kind_noun_is_peeled_once():
    check("'open the settings app' is Atlas's own Settings, like the bare phrase",
          where("open the settings app")[:2] == ("jarvis", ""))
    check("'open the calculator program' is the calculator",
          where("open the calculator program")[:2] == ("app", "calc.exe"))
    # ...but a name that genuinely ends in one of those words is untouched.
    check("'open display settings' is not peeled into 'display'",
          where("open display settings")[:2] == ("panel", "ms-settings:display"))
    # The peel must not hand a Windows panel to the app index: a copy of the
    # page called "display settings" would otherwise be looked up as a program.
    check("'open the display settings app' is still the Display page",
          where("open the display settings app")[:2] == ("panel", "ms-settings:display"))


# --------------------------------------------------------------------------
#   No card, and nothing started from here
# --------------------------------------------------------------------------

def t_no_card_by_construction():
    src = (HERE / "jarvis_open.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    names = {n.names[0].asname or n.names[0].name for n in ast.walk(tree)
             if isinstance(n, ast.Import)} | {
        n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    check("jarvis_open.py never imports jarvis_gate, so it has no tier to give",
          "jarvis_gate" not in names and "import jarvis_gate" not in src)
    for forbidden in ("subprocess", "os.startfile", "Popen(", "os.system", "ShellExecute",
                      "webbrowser", "urllib", "socket", "requests"):
        check(f"jarvis_open.py never uses {forbidden!r} - it opens nothing itself",
              forbidden not in src)


# --------------------------------------------------------------------------
#   The fast path, end to end
# --------------------------------------------------------------------------

def t_the_fast_path_answers_without_the_model():
    check("'open notion' is answered by jarvis_quick.py, not the model",
          Q.match("open notion").name == "open_app")
    for said in ("open notion", "open settings", "open Atlas settings"):
        intent = Q.match(said)
        check(f"{said!r} matched the open_app intent", intent is not None
              and intent.name == "open_app", said)


def t_the_route_carries_every_field_the_apps_need():
    def route(said):
        return Q.route_fields(Q.run(Q.match(said), None, 0.0))

    r = route("open notion")
    check("an app: the name and the kind ride along",
          r.get("open_app") == "notion" and r.get("open_app_kind") == "app")
    check("...and it is not marked built, so the PC resolves it",
          r.get("open_app_built") is False)

    r = route("open notepad")
    check("a built-in is marked built",
          r.get("open_app") == "notepad.exe" and r.get("open_app_built") is True)

    r = route("open settings")
    check("after the flip: Atlas's own Settings, with an EMPTY place that still rides along",
          r.get("open_app_kind") == "jarvis" and r.get("open_place") == "",
          r.get("open_app_kind"))
    check("...and no `open_app`, because the place field carries it",
          "open_app" not in r, r)
    check("...and the note says which one and how to get the other",
          "Windows" in str(r.get("open_app_note", "")) and "settings" in str(
              r.get("open_app_note", "")).lower(), r.get("open_app_note"))
    check("...and that note never names the phrase he just said",
          "open Atlas settings" not in str(r.get("open_app_note", "")),
          r.get("open_app_note"))

    # The one phrase that reaches Windows' own screen after the flip: a panel,
    # with the ms-settings address, exactly as a named Windows panel rides.
    r = route("open Windows settings")
    check("'open Windows settings' is still the Windows panel",
          r.get("open_app") == "ms-settings:" and r.get("open_app_kind") == "panel", r)

    r = route("open Atlas settings")
    check("Atlas's own Settings, said explicitly: the kind, and an EMPTY place",
          r.get("open_app_kind") == "jarvis" and r.get("open_place") == "")
    check("...and no `open_app`, because the place field carries it",
          "open_app" not in r)

    # An Atlas Settings section named by one of its own names: the settings
    # registry's own matcher takes it first (that is `settings_open`, and it
    # has not changed), and this module must resolve the SAME words to the SAME
    # id - that is the anti-drift check. Read through the resolver rather than
    # through the quick path, which the registry owns.
    r = where("open backups")
    check("an Atlas section name resolves to its own id, not to an app",
          r[:2] == ("jarvis", "backup"), r)

    # ...and a section named with a trailing "settings" - which the registry's
    # own matcher does not take, because it compares the WHOLE phrase - is still
    # resolved here rather than opened as an app called "backup".
    r = where("open the backup settings")
    check("a section name the registry's matcher does not take is still a section",
          r[:2] == ("jarvis", "backup") or r[:2] == ("panel", "ms-settings:backup"), r)


def t_the_reply_says_on_this_pc_because_the_phone_cannot():
    for said in ("open settings", "open Atlas settings", "open notepad"):
        reply = Q.run(Q.match(said), None, 0.0).reply
        check(f"{said!r} answers with 'on this PC'", "on this PC" in reply, reply)
    check("the phone's own sentence says where it happens",
          "PC" in O.ON_PC and "phone" in O.ON_PC)


# --------------------------------------------------------------------------
#   D4 - honesty in the promise (the live campaign of 2026-10-25, ruling Q6)
# --------------------------------------------------------------------------
#
# B8, B9 and B12 of the campaign each became an APP called the whole sentence
# ("command shell and show me ipconfig", "notepad and type hello", "small
# python script to average 3, 7 and 9"), answered "Opening <that> on this PC."
# with `open_app_built: false` and nothing started. Two separate failures: the
# match, and the sentence that promised.

def t_a_command_or_a_second_thing_is_never_an_app_name():
    for said in ("run a command shell and show me ipconfig",
                 "Run a command shell and show me ipconfig.",
                 "open notepad and type hello",
                 "Open Notepad and type hello.",
                 "open small python script to average 3, 7 and 9",
                 "open chrome and go to youtube"):
        opened = O.resolve(O.parse(said)[0], O.parse(said)[1])
        check(f"{said!r} is refused, not turned into a program", opened.kind == "refused",
              opened)
        check(f"...and nothing is named for a client to open", opened.target == "",
              opened.target)
        check(f"...and the answer says why, in one sentence",
              opened.said and opened.said == O.words(opened) and "Opening" not in opened.said,
              opened.said)
    shell = O.resolve("command shell and show me ipconfig")
    check("...a command or script says a command is its own tool",
          "commands or scripts" in shell.said, shell.said)
    two = O.resolve("notepad and type hello")
    check("...two things in one sentence says so, and asks for one",
          "more than one thing" in two.said and "one thing at a time" in two.said, two.said)
    # The fixed tables are tried FIRST, so a real name that happens to hold
    # one of those words still works: "Movies and TV" is a Windows app.
    check("'open movies and tv' is still that app, not a refusal",
          O.resolve("movies and tv").kind == "app" and O.resolve("movies and tv").built)
    check("'open cmd' is still the command prompt", O.resolve("cmd").target == "cmd.exe")
    check("'open powershell' is still PowerShell",
          O.resolve("powershell").target == "powershell.exe")
    check("'open command prompt' is still the command prompt",
          O.resolve("command prompt").target == "cmd.exe")


def t_the_route_carries_nothing_for_a_refused_sentence():
    def route(said):
        return Q.route_fields(Q.run(Q.match(said), None, 0.0))

    r = route("run a command shell and show me ipconfig")
    check("a refused sentence puts NO open_app on the route, so no client acts",
          "open_app" not in r and "open_app_kind" not in r, r)
    reply = Q.run(Q.match("run a command shell and show me ipconfig"), None, 0.0).reply
    check("...and the answer is the refusal itself", reply == O.SHELL_REFUSED, reply)


def t_never_opening_when_nothing_can_be_opened():
    notion = Q.run(Q.match("open notion"), None, 0.0)
    check("a program named in the owner's own words is ASKED for, not promised",
          notion.reply.startswith("I have asked this PC to open notion"), notion.reply)
    check("...and it never says 'Opening'", "Opening" not in notion.reply, notion.reply)
    notepad = Q.run(Q.match("open notepad"), None, 0.0)
    check("a program the BACKEND named itself is still opened: 'Opening notepad on this PC.'",
          notepad.reply == "Opening notepad on this PC.", notepad.reply)
    # A request that did not come from this PC (the phone) can open nothing:
    # the sentence says where it happens instead of pretending. `peer` is the
    # request's own address, exactly as schedule.patch hands it over
    # (`self.client_address[0]`, a string).
    phone = Q.run(Q.match("open notepad"), None, 0.0, peer="100.64.0.9",
                  local="100.64.0.1")
    check("from the phone: it says it happens on the PC, and nothing was opened",
          phone.reply == O.ON_PC + O.ON_PHONE_APP.format(name="notepad"), phone.reply)
    check("from this PC (loopback) the promise is kept",
          Q.run(Q.match("open notepad"), None, 0.0, peer="127.0.0.1",
                local="127.0.0.1").reply == "Opening notepad on this PC.")
    ref = Q.run(Q.match("run a command shell and show me ipconfig"), None, 0.0)
    check("a refusal is the same wherever it was asked from",
          ref.reply == O.SHELL_REFUSED)


# --------------------------------------------------------------------------
#   Atlas's own windows and places (2026-10-31, the owner's HUD report)
# --------------------------------------------------------------------------

#: The phrases the owner typed in the HUD, and the ONE `open_brain` place each
#: must produce. Values are the places plain_errors.rs::open_fix_place already
#: opens ("brain", "history", "tutorials") - no new window and no new field.
BRAIN_SENTENCES = [
    ("open the second brain", "brain"),
    ("open brain", "brain"),
    ("open memory", "brain"),
    ("open the memory map", "brain"),
    ("open the memory graph", "brain"),
    ("open my memory", "brain"),
    ("open history", "history"),
    ("open chat history", "history"),
    ("open earlier chats", "history"),
    ("open my earlier chats", "history"),
    ("open tutorials", "tutorials"),
    ("open the tutorial", "tutorials"),
    ("open the FAQ", "tutorials"),
    ("open projects", "projects"),
    ("open my projects", "projects"),
    ("open the project board", "projects"),
    ("open the projects screen", "projects"),
]

BRAIN_WORDS = {
    "brain": "Opening the Brain on this PC.",
    "history": "Opening your earlier chats on this PC.",
    "tutorials": "Opening the tutorials and the FAQ on this PC.",
    "projects": "Opening your projects on this PC.",
}


def t_the_brain_window_and_its_places_are_named_as_jarvis_windows():
    # THE BUG (measured through the running HUD, 2026-10-31): every one of
    # these was answered as a PROGRAM called the words, "I have asked this PC
    # to open brain." - and nothing opened. They are Atlas's own windows.
    for said, place in BRAIN_SENTENCES:
        got = where(said)
        check(f"{said!r} is the Brain's {place!r} place, not an app",
              got is not None and got[:2] == ("brain", place), got)
    for said, place in BRAIN_SENTENCES:
        reply = O.words(O.resolve(O.parse(said)[0], O.parse(said)[1]))
        check(f"{said!r} says which window opens",
              reply == BRAIN_WORDS[place], reply)
        check(f"...and never asks this PC to look a program up ('asked ... to open')",
              "asked this PC to open" not in reply, reply)

    # The notes words: there is no separate notes place to open, so they open
    # the Brain (true, and it happens) and the answer says where the notes
    # are inside it - never "Opening your notes" when no notes view opens.
    for said in ("open my notes", "open notes", "open documents"):
        got = where(said)
        check(f"{said!r} opens the Brain, not a program called notes",
              got is not None and got[:2] == ("brain", "brain"), got)
        reply = O.words(O.resolve(O.parse(said)[0], O.parse(said)[1]))
        check(f"{said!r} says where the notes are",
              reply.startswith("Opening the Brain on this PC.")
              and "notes are in the Brain window" in reply, reply)


def t_reminders_help_and_approvals_are_not_programs():
    # 2026-12-25: all three answered "I have asked this PC to open ..." and
    # nothing opened.
    for said, place, words in (("open help", "tutorials", "tutorials and the FAQ"),
                               ("open reminders", "brain", "under My day, in Coming up"),
                               ("open my reminders", "brain", "under My day, in Coming up")):
        got = where(said)
        check(f"{said!r} is a place of ours, not a program",
              got is not None and got[:2] == ("brain", place), got)
        reply = O.words(O.resolve(O.parse(said)[0], O.parse(said)[1]))
        check(f"{said!r} says what opens", words in reply, reply)
    for said in ("open approvals", "open the approval cards", "open my approvals"):
        r = Q.run(Q.match(said), None, 0.0)
        route = Q.route_fields(r)
        check(f"{said!r} opens nothing and claims nothing",
              "open_app" not in route and "asked this PC" not in r.reply
              and r.reply.startswith(("I did not open anything.", "Opening")), r.reply)


def t_the_route_carries_the_brain_place_the_apps_already_open():
    def route(said):
        return Q.route_fields(Q.run(Q.match(said), None, 0.0))

    for said, place in BRAIN_SENTENCES:
        r = route(said)
        check(f"{said!r} carries open_brain={place!r}", r.get("open_brain") == place, r)
        check(f"...and NO open_app: it is a window, not a program",
              "open_app" not in r and "open_app_kind" not in r, r)
        check(f"...and no Settings field either", "open_place" not in r, r)

    r = route("open my notes")
    check("the notes words ride on the same open_brain field",
          r.get("open_brain") == "brain", r)
    check("...and the route's own `quick` is the open_app intent",
          r.get("quick") == "open_app", r)

    # The real /api/chat request shape: the HUD page sends the owner's own
    # message with provenance "typed", and that is what lets the fast path
    # answer at all (newest_own_words, which never writes or reads a
    # schedule). A body with no provenance falls to the model - the measured
    # split between the live HUD and a hand-made POST, and why the route line
    # is the thing both are checked through. (`answer_turn` itself needs the
    # PC's schedule/config, so the pure gate is read here instead.)
    typed = Q.newest_own_words({"messages": [
        {"role": "user", "content": "open the second brain",
         "provenance": "typed"}]})
    check("a HUD-shaped message (provenance typed) is the owner's own words",
          typed == "open the second brain", typed)
    bare = Q.newest_own_words({"messages": [
        {"role": "user", "content": "open the second brain"}]})
    check("a message with no provenance still goes to the model, unchanged",
          bare is None, bare)

    # From the phone: the sentence says it happens on the PC (the phone cannot
    # open a window), exactly as the program path already does.
    phone = Q.run(Q.match("open the second brain"), None, 0.0,
                  peer="100.64.0.9", local="100.64.0.1")
    check("from the phone, the Brain answer says it happens on the PC",
          phone.reply == O.ON_PC, phone.reply)


def t_a_place_inside_the_brain_and_the_privacy_page():
    def route(said, **kw):
        return Q.route_fields(Q.run(Q.match(said), None, 0.0, **kw))

    for said, place in (("open my notes", "brain.memory.notes"),
                        ("open reminders", "coming-up"),
                        ("open the privacy page", "privacy")):
        r = route(said)
        check(f"{said!r} opens the Brain at {place!r}",
              r.get("open_brain") == "brain" and r.get("open_place") == place, r)
    for said in ("open privacy", "open privacy settings"):
        r = route(said)
        check(f"{said!r} opens Atlas's Privacy page",
              r.get("open_brain") == "brain" and r.get("open_place") == "privacy", r)
    for said in ("open windows privacy", "open windows privacy settings"):
        r = route(said)
        check(f"{said!r} is still Windows' own page",
              r.get("open_app") == "ms-settings:privacy" and "open_brain" not in r, r)
    phone = route("open the privacy page", peer="100.64.0.9", local="100.64.0.1")
    check("from the phone, the privacy page is the phone's own screen",
          phone.get("open_brain") == "privacy" and "open_place" not in phone, phone)


def t_settings_section_forms_and_the_honest_no_route_answer():
    # "open settings, <section>" / "open Atlas settings, <section>": the
    # section words go through the registry, so they land on its real id.
    for said, section in (("open settings, web search", "web-search"),
                          ("open Atlas settings, voice", "voice"),
                          ("open settings, backups", "backup")):
        got = where(said)
        check(f"{said!r} jumps Settings to {section!r}",
              got is not None and got[:2] == ("jarvis", section), got)
        r = Q.route_fields(Q.run(Q.match(said), None, 0.0))
        check(f"{said!r} carries the atlas kind and the section id",
              r.get("open_app_kind") == "jarvis" and r.get("open_place") == section, r)
        check(f"...and no open_app, because the place field carries it",
              "open_app" not in r, r)
    jump = Q.route_fields(Q.run(Q.match("open web search"), None, 0.0))
    check("the registry's own section matcher is still a settings jump",
          jump.get("open_settings") == "web-search", jump)

    # A section that does not exist is answered honestly - NO route field, so
    # no client may claim it opened anything (the owner's rule: never claim
    # an opening that does not happen).
    for said in ("open settings, sound", "open Atlas settings, door"):
        got = where(said)
        check(f"{said!r} is only an answer, not a place",
              got is not None and got[0] == "answer", got)
        reply = Q.run(Q.match(said), None, 0.0).reply
        check(f"{said!r} says nothing was opened",
              "nothing was opened" in reply and "Opening" not in reply, reply)
        r = Q.route_fields(Q.run(Q.match(said), None, 0.0))
        for key in ("open_app", "open_app_kind", "open_place", "open_settings",
                    "open_brain"):
            check(f"{said!r} carries no {key}", key not in r, r)


def t_the_program_path_refusals_and_calendar_are_unchanged():
    # The program path stays for real programs (the owner's item 5): the
    # capture above must not have taken one of them.
    for said, kind, target in (
            ("open Notion", "app", "notion"),
            ("open Chrome", "app", "chrome"),
            ("open the calculator", "app", "calc.exe"),
            ("open notepad", "app", "notepad.exe"),
            ("open file explorer", "other", "explorer.exe")):
        got = where(said)
        check(f"{said!r} is still {kind} {target!r}",
              got is not None and got[:2] == (kind, target), got)
    check("a program named in the owner's words is still asked for, not promised",
          Q.run(Q.match("open Notion"), None, 0.0).reply.startswith(
              "I have asked this PC to open notion"))
    check("a command is still refused", where("open a script")[0] == "refused")
    check("more than one thing is still refused",
          where("open notepad and type hello")[0] == "refused")
    check("a name that matches nothing is still not claimed to exist",
          where("open the door")[:2] == ("app", "door"))

    # "Open my calendar" still opens it: the registry marks the Calendar row
    # openable=False (its words are the feature's), so it stays an app name -
    # the pre-existing path, unchanged by this feature.
    for said in ("open my calendar", "open the calendar"):
        got = where(said)
        check(f"{said!r} still takes the pre-existing program path",
              got is not None and got[:2] == ("app", "calendar"), got)


def t_show_the_named_project_opens_the_projects_screen():
    # 2026-12-11: "open my projects" used to be a Windows program called
    # "projects"; "show the Atlas project" was not a command at all.
    import types
    fake = types.SimpleNamespace()
    class Store:
        def exists(self): return True
        def list(self): return [{"id": "p1", "name": "Atlas"}, {"id": "p2", "name": "Garden"}]
    fake.get = lambda: Store()
    sys.modules["jarvis_projects"] = fake
    try:
        for said in ("show my projects", "show the Atlas project", "open the atlas project",
                     "go to my projects screen"):
            got = Q.match(said)
            check(f"{said!r} is the project_open intent", got is not None and got.name == "project_open", got)
            r = Q.route_fields(Q.run(got, None, 0.0))
            check(f"{said!r} carries open_brain='projects' and no program", r.get("open_brain") == "projects"
                  and "open_app" not in r, r)
        none = Q.match("show the nonexistent project")
        check("a name that is not a project is not claimed",
              none is None or none.name != "project_open", none)
        check("a question about projects is untouched",
              Q.match("what projects do i have").name == "project_working")
        ph = Q.run(Q.match("show my projects"), None, 0.0, peer="100.64.0.9", local="100.64.0.1")
        r = Q.route_fields(ph)
        check("from the phone the route carries open_place='projects'",
              r.get("open_place") == "projects" and "open_brain" not in r, r)
    finally:
        sys.modules.pop("jarvis_projects", None)


def t_a_self_test_is_not_a_program():
    """2026-12-30: "run a self test" opened a program called "self test"."""
    for said in ("run a self test", "Run the self-test.", "can you run a self test please",
                 "run diagnostics", "start a health check", "run preflight", "open self test",
                 "run a test"):
        got = O.parse(said)
        opened = O.resolve(got[0], got[1]) if got else None
        check(f"{said!r} opens nothing and points at the preflight",
              opened is not None and opened.kind == "refused"
              and "selftest.py --preflight" in opened.said, opened)
        intent = Q.match(said)
        fields = Q.route_fields(Q.run(intent, None, 0.0)) if intent else {}
        check(f"{said!r} sends no open_app", "open_app" not in fields, fields)
    for said in ("is everything working", "is everything ok"):
        check(f"{said!r} still goes to the model", Q.match(said) is None, Q.match(said))
    check("'are you working' keeps its own answer",
          Q.match("are you working").name == "working_now")
    check("'run notepad' still opens it", where("run notepad")[0] == "app")


def main():
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"--- {name} ---")
            try:
                fn()
            except Exception as exc:  # pragma: no cover
                traceback.print_exc()
                check(f"{name} ran without crashing", False, repr(exc))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
