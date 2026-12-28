"""jarvis_make_your_own.py - "Make your own": say an idea, see how to build it.

THE OWNER'S ASK (2026-12-27): "I want users to know that imagination is the
only limit when it comes to building our own programs or customizing them
exactly to how we want them to work." The owner picked all of: a line in the
apps with three examples, a "Make your own" page, and Atlas answering "can you
do this?" with how to build it.

NEW MODULE, shipped whole. THE ONE SOURCE OF THE WORDS: the two apps carry a
generated copy of `view()` (tools/gen_make_your_own.py writes make-your-own.json
into each app, plus the shared test cases), so the pages also work on a phone
with no PC, and neither can say something the other does not.

NO MODEL, NO CARD, NOTHING CHANGED. `plan()` picks a way of building by
matching the person's words against short lists, and says what is in the way.
It never builds, installs or sends anything. The apps only put a sentence in
the chat box; the person presses send, and that sentence then takes its normal
road, with whatever card that road already asks for.

HONEST FIRST. Every "how" names a builder that exists today. Where none fits,
it says so (`OTHER`), and `BLOCKED` says plainly what no builder can do.

THE MATCHING RULE (the desktop's make-your-own.js and the phone's
MakeYourOwn.kt do the same, and are held to the same cases):
  * text and phrases are lower-cased, everything that is not a-z or 0-9
    becomes one space;
  * a phrase matches only as whole words;
  * an idea that STARTS with a way's own opening ("make me a widget ...") is
    that way;
  * otherwise a way's score is the number of words in all of its phrases that
    match, plus NAMED if the idea names the thing itself ("widget", "skill"),
    so "a widget showing my reminders" is a widget, not a reminder. The highest
    score wins, the earlier way on a tie; no score means OTHER.
"""
from __future__ import annotations

import re

#: The owner's line, on first launch and at the top of the page.
LINE = "Make Atlas yours. Build what you can imagine."
INTRO = ("Say what you want. Atlas shows you how to build it, or says plainly what is "
         "in the way.")
#: Said wherever LINE is, so it never promises more than is true.
HONEST = ("Atlas runs on the AI models on your own PC, and you can add a cloud one with "
          "your own key. Your PC and phone have limits, and anything risky still waits "
          "for your yes on a card.")
TITLE = "Make your own"
OPEN = "Make your own"
ASK = "What would you like Atlas to do?"
SHOW = "Show me how"
EXAMPLES_TITLE = "Try one of these"
HOW_LABEL = "How"
NEEDS_LABEL = "Good to know"
BLOCKED_LABEL = "In the way"
TRY_LABEL = "Try saying"
#: The button that only fills the chat box.
SEND = "Put it in the chat box"
SEND_NOTE = "Nothing is sent until you press send."
#: The most of an idea that is read.
MAX_IDEA = 300
#: What naming the thing itself is worth, over words about its contents.
NAMED = 10

#: Three things that really work today, one tap each. test_make_your_own.py
#: runs each through the chat's own grammar.
EXAMPLES = (
    "Make me a widget showing my next 3 reminders and a 10-minute timer button.",
    "When I say study time, focus for 30 minutes then add review notes to the to-do list.",
    "Make me a personality like a grumpy but caring mechanic.",
)

#: The same three, short, for the walkthrough's and the phone's first screen.
CHIPS = ("A widget for my reminders", "One phrase for study time", "A new personality")

#: Leading words dropped from an idea before it is slotted into a `box`.
FILLERS = (
    "i would like to", "i would like", "i want to", "i want", "i need", "can you", "could you",
    "please", "make me", "make", "build me", "build", "create me", "create", "set up", "give me",
)


def _way(wid: str, title: str, words: tuple, how: str, needs: str, example: str = "",
         starters: tuple = (), box: str = "", drop: tuple = (), names: tuple = ()) -> dict:
    return {"id": wid, "title": title, "words": list(words), "names": list(names),
            "how": how, "needs": needs,
            "example": example, "starters": list(starters), "box": box, "drop": list(drop)}


#: The ways of building, in tie-break order.
WAYS = (
    _way("widget", "A widget",
         ("widget", "widgets", "home screen", "at a glance", "tile"),
         "Say what it should show. Atlas drafts it and shows a preview under Brain, "
         "Widgets. Tap Add to keep it.",
         "Needs Atlas on your PC. A widget picks from a fixed set of things, such as "
         "reminders, timers, your to-do list and free disk space.",
         example=EXAMPLES[0],
         starters=("make me a widget", "make a widget", "create a widget"),
         box="make me a widget showing {idea}",
         names=("widget", "widgets"),
         drop=("a widget that shows", "a widget showing", "a widget with", "a widget for",
               "a widget of", "a widget", "widget", "showing")),
    _way("routine", "A routine",
         ("when i say", "routine", "routines", "one command", "all at once", "shortcut"),
         "Say \"when I say\", a name, then the steps. Say the name later to run them.",
         "Each step has to be something Atlas already does. A step that needs your yes "
         "still asks every time.",
         example=EXAMPLES[1],
         starters=("when i say",),
         names=("routine", "routines", "when i say")),
    _way("personality", "A personality",
         ("personality", "personalities", "persona", "talk like", "talks like", "sound like",
          "speak like", "act like", "tone", "character"),
         "Describe it. Atlas drafts it on your PC. Say \"save it\" to keep it.",
         "Needs Atlas on your PC. It changes how Atlas talks, never what it is allowed "
         "to do.",
         example=EXAMPLES[2],
         starters=("make me a personality", "make a personality", "create a personality"),
         box="make me a personality like {idea}",
         names=("personality", "personalities", "persona"),
         drop=("a personality that talks like", "a personality like", "a personality that",
               "a personality", "talks like", "talk like", "sound like", "speak like",
               "act like")),
    _way("watch", "An alert",
         ("tell me when", "let me know when", "notify me when", "alert me when", "watch for",
          "keep an eye on"),
         "Say \"tell me when\" and what to watch for.",
         "Atlas can only watch what it can reach, such as email you have connected.",
         example="Tell me when an email from Alex arrives.",
         starters=("tell me when",),
         box="tell me when {idea}",
         names=("tell me when", "let me know when", "notify me when", "alert me when"),
         drop=("tell me when", "let me know when", "notify me when", "alert me when")),
    _way("reminder", "A reminder or timer",
         ("remind", "reminds", "reminder", "reminders", "alarm", "timer", "every day at",
          "every morning", "every night", "every week"),
         "Ask in plain words, once or repeating.",
         "It goes off on the PC while Atlas is running, and on the phone from its own "
         "copy.",
         example="Remind me every day at 9pm to stretch.",
         starters=("remind me", "set a timer", "set an alarm")),
    _way("tracker", "A tracker",
         ("track", "tracker", "tracking", "keep track", "log my", "count my", "how much i spend"),
         "Say \"keep track of\" and what to count. Log entries in your own words.",
         "It stays on your PC.",
         example="Keep track of how much I spend on gas.",
         starters=("keep track of", "track my", "start tracking"),
         box="keep track of my {idea}",
         names=("tracker", "keep track"),
         drop=("keep track of my", "keep track of", "a tracker for", "a tracker", "track my",
               "track", "my")),
    _way("look", "A new look or voice",
         ("face", "faces", "theme", "themes", "colour", "color", "voice", "voices", "wake word",
          "appearance", "avatar"),
         "Open Settings. Appearance has faces, the Face studio and themes. Voice has the "
         "voice Atlas speaks with.",
         "The wake word is \"Hey Atlas\"."),
    _way("model", "A different AI model",
         ("model", "models", "llm", "llms", "cloud", "ai model", "gpt", "claude", "gemini",
          "deepseek", "openrouter", "ollama", "smarter"),
         "Under Brain, Model, switch between the models on your PC or install one by name. "
         "Cloud help is a separate switch with your own key.",
         "A model has to fit your graphics cards. Cloud help is off until you set it up, "
         "has a monthly limit, and private things stay on your PC."),
    _way("skill", "A skill",
         ("skill", "skills", "teach atlas", "teach you", "instructions for"),
         "Under Settings, Skills, add one from a folder or a .zip, or edit one you have.",
         "Each one asks on a card first. A risky one is set aside.",
         names=("skill", "skills")),
    _way("app", "A small app or script",
         ("app", "apps", "program", "script", "game", "code", "website", "tool", "automate"),
         "Start a project under Brain, Projects, and ask for it there. Atlas writes it, "
         "and asks before it builds or installs anything.",
         "Needs your PC. An Android app needs the Android tools set up and installs over a "
         "cable, not from the Play Store.",
         box="Help me plan how to build this: {idea}. Say plainly what is in the way.",
         names=("app", "apps", "script", "game", "website", "program")),
)

#: When nothing above fits.
OTHER = _way(
    "other", "Something new", (),
    "No ready-made builder fits this one. Ask Atlas to plan it with you, or to write it as "
    "code in a project.",
    "It may not be possible yet. Atlas will say what is missing.",
    box="Help me plan how to build this: {idea}. Say plainly what is in the way.")

#: What no builder here can do. Every match is shown.
BLOCKED = (
    {"id": "platform",
     "words": ["iphone", "ipad", "ios", "apple watch", "macbook", "mac", "linux"],
     "why": "Atlas runs on a Windows 11 PC and an Android phone, not on Apple devices or "
            "Linux."},
    {"id": "no_card",
     "words": ["without asking", "without approval", "without my approval", "without a card",
               "without permission", "auto approve", "approve itself", "approve everything",
               "approve all"],
     "why": "Anything risky waits for your yes on a card. There is no approve-all."},
    {"id": "money",
     "words": ["buy", "buys", "buying", "purchase", "purchases", "pay", "pays", "paying",
               "order food"],
     "why": "Atlas does not pay on its own. It can get a purchase ready, ask you, and leave "
            "the paying to you."},
    {"id": "public",
     "words": ["play store", "app store", "from anywhere", "public link", "public website",
               "tunnel", "publish"],
     "why": "Atlas opens no public link to your PC, and apps it builds do not go to an app "
            "store."},
)


def normalise(text) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).split())


def clean(idea) -> str:
    """The idea as one line, at most MAX_IDEA characters."""
    return " ".join(str(idea or "").split())[:MAX_IDEA].strip()


def _has(haystack: str, phrase: str) -> bool:
    return f" {normalise(phrase)} " in f" {haystack} "


def _starts(hay: str, way: dict) -> bool:
    return any(hay == normalise(s) or hay.startswith(normalise(s) + " ") for s in way["starters"])


def way_for(idea) -> dict:
    """The way `idea` asks for (the matching rule above), or OTHER."""
    hay = normalise(idea)
    for way in WAYS:
        if _starts(hay, way):
            return way
    best, best_score = OTHER, 0
    for way in WAYS:
        score = sum(len(normalise(w).split()) for w in way["words"] if _has(hay, w))
        if any(_has(hay, w) for w in way["names"]):
            score += NAMED
        if score > best_score:
            best, best_score = way, score
    return best


def blocked_for(idea) -> list:
    hay = normalise(idea)
    return [b["why"] for b in BLOCKED if any(_has(hay, w) for w in b["words"])]


def _strip_lead(text: str, leads) -> str:
    ordered = sorted(leads, key=len, reverse=True)
    changed = True
    while changed:
        changed = False
        low = text.lower()
        for lead in ordered:
            if low == lead or low.startswith(lead + " "):
                text = text[len(lead):].strip()
                changed = True
                break
    return text


def box_for(idea, way: dict) -> str:
    """The sentence to put in the chat box, or "" when this way is not asked
    for in chat."""
    idea = clean(idea)
    if not idea:
        return ""
    if _starts(normalise(idea), way):
        return idea
    if "{idea}" not in way["box"]:
        return ""
    rest = _strip_lead(_strip_lead(idea, FILLERS), way["drop"])
    rest = rest.rstrip(" .!?")
    return way["box"].replace("{idea}", rest) if rest else ""


def plan(idea) -> dict:
    """What the page shows for one idea. Never raises."""
    idea = clean(idea)
    way = way_for(idea)
    return {"way": way["id"], "title": way["title"], "how": way["how"], "needs": way["needs"],
            "blocked": blocked_for(idea), "example": way["example"], "box": box_for(idea, way)}


def overview() -> str:
    """The chat answer for "what can I build?"."""
    said = " ".join(f"\"{e}\"" for e in EXAMPLES)
    return (f"{LINE} {HONEST} Three to try: {said} For your own idea, open \"Make your own\" "
            "from \"Everything Atlas can do\".")


def answer(idea) -> str:
    """The chat answer for "can I build my own ...?"."""
    p = plan(idea)
    parts = [f"{p['title']}: {p['how']}", p["needs"]]
    parts += p["blocked"]
    if p["example"]:
        parts.append(f"Try saying: \"{p['example']}\"")
    return " ".join(x for x in parts if x)


def view() -> dict:
    """Everything the two apps draw, as plain data."""
    return {
        "line": LINE, "intro": INTRO, "honest": HONEST, "title": TITLE, "open": OPEN,
        "ask": ASK, "show": SHOW, "named": NAMED, "examples_title": EXAMPLES_TITLE, "how_label": HOW_LABEL,
        "needs_label": NEEDS_LABEL, "blocked_label": BLOCKED_LABEL, "try_label": TRY_LABEL,
        "send": SEND, "send_note": SEND_NOTE, "max_idea": MAX_IDEA,
        "examples": list(EXAMPLES), "chips": list(CHIPS), "fillers": list(FILLERS),
        "ways": [dict(w) for w in WAYS], "other": dict(OTHER),
        "blocked": [dict(b) for b in BLOCKED],
    }
