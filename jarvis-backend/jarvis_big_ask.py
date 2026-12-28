"""jarvis_big_ask.py - ask before a big task when a wrong guess would cost.

The owner asked (2026-12-15) whether Atlas asks clarifying questions on tasks
it should ask about, and whether that is tested. It had one rule in the model's
prompt ("If you cannot tell what the owner means, do not guess: ask one short
question with 2 to 4 numbered choices"), measured on ten small requests, and
nothing for the big ones. He picked (2026-12-16): "Atlas asks before big tasks
when a wrong guess would cost you, with about 20 new tests."

A small local model is the weakest at exactly this - judging whether a long,
many-step request is missing something - so this does not leave it to the
model. It is a fixed list of big-task shapes, each with the one detail a wrong
guess would cost, checked in plain code BEFORE the model starts:

  * CLEAN UP  - deleting, clearing or archiving many things ("clean up my
    downloads", "delete all my old files") with no say on which ones. A wrong
    guess can remove things that do not come back.
  * ORGANISE  - moving, sorting or renaming many files ("organize my photos")
    with no say on how. A wrong guess moves hundreds of files somewhere the
    owner did not expect.
  * GROUP SEND - a message to a loose group ("email everyone", "text the
    team") with no say on who. It goes out in the owner's name.
  * REPORT    - research written up ("research X and write me a report") with
    no say on how long. A long report on the local model takes minutes, and
    the wrong length is a wasted run.

When one matches and its detail is missing, the answer is ONE question with 2
to 4 numbered choices, and nothing has started. Everything else is left alone:

  * the detail is there ("older than 30 days", "by date", sam@example.com,
    "a short summary") - a clear request just starts;
  * the owner said to go ahead without asking ("just do it", "your call");
  * Atlas's own newest words are already one of these questions - the owner's
    answer (a number, or their own words) goes to the model with that question
    in the history, and is never asked again.

It only reads the sentence. It runs nothing, writes nothing and asks no card:
the cards a step needs (deleting, sending) are still asked by the tools
themselves once the work starts. Pure, no imports beyond the standard library:
`test_big_ask.py`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Ask:
    """One question before a big task: `kind` names the shape, `options` are
    (label, description) pairs, 2 to 4, the first being the safest pick."""
    kind: str
    question: str
    options: tuple

    def reply(self) -> str:
        lines = [self.question]
        lines += [f"{i}. {label}" for i, (label, _d) in enumerate(self.options, 1)]
        lines.append("Say the number, or tell me in your own words.")
        return "\n".join(lines)

    def choices(self) -> list:
        return [{"id": str(i), "label": label, "description": desc}
                for i, (label, desc) in enumerate(self.options, 1)]


# --------------------------------------------------------------------------
#   The questions (also how a repeat is recognised in Atlas's newest words)
# --------------------------------------------------------------------------

CLEANUP_Q = "Before I start, which {noun} should go? Some of this can't be undone."
ORGANISE_Q = "Before I start, how should I sort your {noun}? It moves a lot of files."
SEND_Q = "Before I start, who exactly should get it? It goes out in your name."
REPORT_Q = "Before I start, how long should it be? A long report takes a while on your PC."

#: The fixed start every question shares, so a repeat is easy to spot.
LEAD = "Before I start, "

_GO_AHEAD = re.compile(
    r"\b(?:just do it|just go ahead|go ahead and do it|your call|you decide|you choose|"
    r"you pick|up to you|whatever you think|don'?t ask|no need to ask|use your judge?ment)\b")

# --------------------------------------------------------------------------
#   Clean up: many things removed
# --------------------------------------------------------------------------

_FILE_NOUNS = ("files", "downloads", "documents", "photos", "pictures", "screenshots",
               "videos", "music", "folders", "desktop")
# Notes are not here: deleting notes has its own grammar, which names every
# note and asks "which one?" itself (`jarvis_quick` note_which).
_MAIL_NOUNS = ("emails", "e-mails", "mail", "inbox", "messages", "texts")
_LIST_NOUNS = ("reminders", "alarms", "timers", "tasks", "events", "to-dos", "todos")

_CLEANUP_VERB = (r"(?:delete|clean up|clean out|clear out|clear up|get rid of|remove|"
                 r"archive|purge|trash|wipe|empty)")
_CLEANUP = re.compile(
    rf"\b{_CLEANUP_VERB}\b(?:\s+[\w'-]+){{0,4}}?\s+"
    rf"(?P<noun>{'|'.join(map(re.escape, _FILE_NOUNS + _MAIL_NOUNS + _LIST_NOUNS))})\b")

# What says WHICH ones: a time, a place, a sender, a name, a kind.
_MONTHS = ("january|february|march|april|may|june|july|august|september|october|"
           "november|december")
_SCOPE = re.compile(
    rf"\b(?:older than|newer than|before|after|since|until|from (?:last|this|the past)|"
    rf"this (?:week|month|year)|last (?:week|month|year)|yesterday|today|"
    rf"\d+\s*(?:days?|weeks?|months?|years?)|{_MONTHS}|(?:19|20)\d\d|"
    rf"from [a-z][\w.'-]*|called|named|that say|that mention|about|containing|"
    rf"with the word|tagged|labell?ed|duplicates?|bigger than|larger than|over \d+|"
    rf"except|but keep|ending in|\.(?:jpg|png|pdf|zip|exe|mp4|docx?))\b"
    r"|[\"“‘']\w|[\\/]")
_VAGUE = re.compile(r"\b(?:old|older|junk|unneeded|unnecessary|useless|unused|stuff|extra|"
                    r"clutter|mess)\b")
_ALL = re.compile(r"\b(?:all|every|everything|each)\b")


def _cleanup(text: str) -> Optional[Ask]:
    m = _CLEANUP.search(text)
    if m is None:
        return None
    # A time, place, sender or name says which ones. "All" does too, unless a
    # loose word ("old", "junk") leaves it open: "delete all my old files"
    # still needs to know how old.
    if _SCOPE.search(text):
        return None
    if _ALL.search(text) and _VAGUE.search(text) is None:
        return None
    noun = m.group("noun")
    if noun in _LIST_NOUNS:
        options = (("Show me the list first", "Nothing is removed until you pick"),
                   ("Only the ones already past", "Anything still coming up stays"),
                   ("All of them", "You still see each card before it goes"))
    else:
        options = (("Show me the list first", "Nothing is removed until you pick"),
                   ("Only ones older than a year", "Anything newer stays"),
                   ("Only ones older than 30 days", "Anything newer stays"))
    shown = "ones" if noun in ("desktop", "inbox", "mail") else noun
    return Ask("cleanup", CLEANUP_Q.format(noun=shown), options)


# --------------------------------------------------------------------------
#   Organise: many files moved or renamed
# --------------------------------------------------------------------------

_ORGANISE = re.compile(
    r"\b(?:organi[sz]e|re-?organi[sz]e|sort(?: out| through)?|rename|move|tidy(?: up)?|"
    r"file away|rearrange)\b(?:\s+[\w'-]+){0,3}?\s+"
    rf"(?P<noun>{'|'.join(map(re.escape, _FILE_NOUNS))})\b")
_HOW = re.compile(
    r"\bby (?:date|day|week|month|year|type|kind|name|size|event|place|person|trip|"
    r"subject|project)\b|\b(?:into|to|in) (?:the |a |my |one )?[\w'-]+ folder\b|"
    r"\bto (?:the |my )?(?:desktop|documents|downloads|pictures|photos|archive|cloud|drive|"
    r"onedrive|dropbox|usb|backup)\b|"
    r"[\"“‘']\w|[\\/]|\bcalled\b|\bnamed\b")


def _organise(text: str) -> Optional[Ask]:
    m = _ORGANISE.search(text)
    if m is None or _HOW.search(text):
        return None
    noun = m.group("noun")
    shown = "files" if noun in ("desktop", "folders") else noun
    return Ask("organise", ORGANISE_Q.format(noun=shown), (
        ("Show me a plan first", "Nothing moves until you say yes"),
        ("Into folders by date", "A folder for each month"),
        ("Into folders by type", "Pictures, documents, and the rest"),
    ))


# --------------------------------------------------------------------------
#   Group send: one message to a loose group
# --------------------------------------------------------------------------

_GROUP = (r"(?:everyone|everybody|all my contacts|my contacts|all (?:of )?my friends|"
          r"my friends|the (?:whole )?team|my team|the group|the family|my family|"
          r"the class|the neighbou?rs|the club|all of them|the list|my list)")
_SEND = re.compile(
    rf"\b(?:e-?mail|message|text|ping|invite|tell|write to|send (?:an? )?"
    rf"(?:e-?mail|message|text|note|invite)? ?to)\s+(?:all of\s+)?{_GROUP}\b")


def _send(text: str) -> Optional[Ask]:
    if _SEND.search(text) is None or "@" in text:
        return None
    return Ask("group_send", SEND_Q, (
        ("Show me who I'd send it to first", "Nothing is sent until you pick"),
        ("I'll name the people", "Tell me their names next"),
    ))


# --------------------------------------------------------------------------
#   Report: research written up at an unknown length
# --------------------------------------------------------------------------

_PIECE = (r"(?:report|summary|doc|document|write-?up|overview|comparison|brief|briefing|"
          r"article|essay|deep dive|research paper)")
_REPORT = re.compile(
    rf"\b(?:research|look into|dig into|investigate|compare|find out about|read up on)\b"
    rf".*\b(?:write|make|put together|draft|create|give me|send me|prepare|do)\b.*\b{_PIECE}\b"
    rf"|\b(?:write|make|put together|draft|prepare)\s+(?:me\s+)?(?:an?|the)\s+"
    rf"(?:full\s+)?(?:report|write-?up|essay|deep dive|research paper|comparison)\s+"
    rf"(?:on|about|of|comparing)\b")
_LENGTH = re.compile(
    r"\b(?:short|shortish|brief|quick|one[- ]page|1[- ]page|a page|half a page|"
    r"\d+\s*(?:pages?|words?|paragraphs?|bullets?|points?|lines?|sentences?)|"
    r"(?:one|two|three|four|five|a few)\s+(?:pages?|paragraphs?|bullets?|points?|lines?|"
    r"sentences?)|detailed|in[- ]depth|long|thorough|full|paragraph|bullet|tl;?dr|"
    r"few lines|sentence)\b")


def _report(text: str) -> Optional[Ask]:
    if _REPORT.search(text) is None or _LENGTH.search(text):
        return None
    return Ask("report", REPORT_Q, (
        ("A short summary", "A few lines, ready quickly"),
        ("About one page", "The main points with some detail"),
        ("A detailed report", "Several pages, and this takes the longest"),
    ))


# --------------------------------------------------------------------------
#   "Send it" with nothing before it (the owner's pick of 2026-12-27: ask only
#   when a wrong guess would cost)
# --------------------------------------------------------------------------
# Only at the very start of a conversation, where "it" can point at nothing.
# Once Atlas has said anything, the model has the history to read "it" from.

_IT = re.compile(
    r"^(?:(?:hey\s+)?atlas[,:]?\s+)?(?:please\s+|can you\s+|could you\s+)?"
    r"(?P<verb>send|save|forward|share|delete|add)\s+(?:it|this|that)"
    r"(?:\s+(?:to|with|for|on|in|into)\s+(?:(?!(?:and|then|but)\b)[^\s,.?!]+\s*){1,4}?)?(?:\s+please)?[.!]*$")


def _nothing_to_point_at(text: str) -> Optional[Ask]:
    m = _IT.match(text)
    if m is None:
        return None
    verb = m.group("verb")
    return Ask("which_it", f"{LEAD}what should I {verb}? Nothing came before this.", (
        ("I'll paste or type it", "Send it as your next message"),
        ("It's a file or note", "Tell me its name next"),
    ))


# --------------------------------------------------------------------------
#   The one entry point
# --------------------------------------------------------------------------

_SHAPES = (_send, _report, _organise, _cleanup)

#: A question ABOUT a task ("how do I clean up my downloads?") is not the task.
_QUESTION_ABOUT = re.compile(
    r"^(?:how|what|why|when|where|which|who|whose|should i|is it|is there|are there|"
    r"do i|does|did|have i|has)\b")


def _norm(text) -> str:
    s = str(text or "").lower().replace("’", "'")
    return " ".join(s.split())


def question(text, newest_atlas: Optional[str] = None) -> Optional[Ask]:
    """The one question to ask before this big task, or None to just start.

    `newest_atlas`: Atlas's own newest words in this conversation. When they
    are already one of these questions, the owner is answering it, and this
    never asks again."""
    said = _norm(text)
    if not said or len(said) > 400:
        return None
    if newest_atlas and _norm(newest_atlas).startswith(LEAD.lower()):
        return None
    if _GO_AHEAD.search(said) or _QUESTION_ABOUT.search(said):
        return None
    shapes = _SHAPES if newest_atlas else (_nothing_to_point_at,) + _SHAPES
    for shape in shapes:
        ask = shape(said)
        if ask is not None:
            return ask
    return None
