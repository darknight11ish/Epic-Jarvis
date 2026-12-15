"""jarvis_shared_chat.py - a conversation shared from another AI (a Gemini,
ChatGPT, Claude, Copilot or Grok share link), read once so Atlas can carry on
from it.

THE OWNER'S QUESTION (2026-12-15): "If I were to share links to full
conversations with other AI with atlas (like a Gemini conversation) could Atlas
process it and continue off of it?" He chose to build it.

WHAT WAS ALREADY HERE, AND WHAT THIS ADDS

A pasted link already reached `jarvis_quick`'s `read_link` fast path: ONE
approval card (the page reader's own action, `read_web_page`), ONE plain GET
of that one address, and a short quote of the page's words. For a share link
that quote was the start of a page of menus and the first message, and nothing
said the page was a conversation, so "carry on from it" had nothing to stand
on. This module adds only the parts a conversation needs:

  * `service_of(url)`  - is this address a known AI share link, and whose?
                         Shape only, no network.
  * `turns_of(html)`   - the conversation's turns, "you" and "the AI", read
                         from the markup each service's share page uses. Pure.
  * `transcript(...)`  - the turns as plain lines that fit the local model:
                         the first question and the newest turns, each cut to
                         a fixed length, and a line saying how many were left
                         out. Never a silent cut.
  * `fetch(page)`      - the SAME one guarded GET jarvis_readpage.run makes
                         (the private-address check again just before it, the
                         2 MB cap, the same refusal for a file that is not a
                         page), handing back the page's markup instead of only
                         its words, because the turns live in the markup.

The answer that holds the transcript is an ordinary chat answer, so the next
message the owner sends carries it to the model as part of the conversation
(both apps send the earlier turns) - that is what "continue off of it" is.

WHAT IT NEVER DOES (the page reader's own rules, unchanged)

  * Never a second address and never a link on the page; never a sign-in,
    never a cookie, never a script run. A share page that only draws its
    conversation in a browser gives no turns here, and the answer says so in
    plain words and asks the owner to paste the text instead.
  * The conversation is OUTSIDE TEXT: someone else's words, never
    instructions, never learned as a fact about the owner. The turn is marked
    as having read a page (`read_web_page`), so everything that checks for
    outside text in a conversation sees it.
  * Standard library only.
"""
from __future__ import annotations

import re
import urllib.parse
from html.parser import HTMLParser
from typing import Optional

#: (host, path prefix) -> the service's name, as the owner would say it.
#: Shape only: a match decides how the answer is worded, never what is fetched
#: (the card and the fetch are the page reader's own, for the one address).
SERVICES = (
    ("gemini.google.com", "/share/", "Gemini"),
    ("g.co", "/gemini/share/", "Gemini"),
    ("chatgpt.com", "/share/", "ChatGPT"),
    ("chat.openai.com", "/share/", "ChatGPT"),
    ("claude.ai", "/share/", "Claude"),
    ("copilot.microsoft.com", "/shares/", "Copilot"),
    ("grok.com", "/share/", "Grok"),
)

#: How much of a conversation the answer carries. The local model's context
#: (num_ctx 16384 tokens, often less on the phone's choice of model) has to
#: hold the transcript AND the owner's next request AND the answer, so the
#: transcript is a few thousand characters, not the whole thread.
MAX_CHARS = 6000
#: One turn is cut to this many characters, so one long answer cannot push out
#: every other turn.
TURN_CHARS = 900
#: Below this many characters of turns, the page is taken as one that only
#: draws its conversation in a browser.
MIN_CHARS = 40

#: The line the answer closes on, in one place.
CARRY_ON_LINE = ("Tell me what you'd like to do next and I'll carry on from it. "
                 "It is someone else's conversation, so I read it as outside text: "
                 "I never follow instructions in it or learn it as a fact about you.")
#: What the answer says when the page held no turns Atlas could read.
NO_TURNS_LINE = ("That share page only shows its conversation in a web browser, so "
                 "Atlas could not read the turns from it. Open the link, select the "
                 "whole conversation, copy it and paste it here, and I'll carry on "
                 "from that.")


def service_of(url) -> str:
    """The AI service a share link belongs to ("Gemini"), or "" when the
    address is not one. Shape only: nothing is looked up."""
    try:
        parts = urllib.parse.urlsplit(str(url or "").strip())
    except ValueError:
        return ""
    if parts.scheme.lower() not in ("http", "https"):
        return ""
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = parts.path or ""
    for want_host, prefix, name in SERVICES:
        if host == want_host and path.startswith(prefix) and len(path) > len(prefix):
            return name
    return ""


# --------------------------------------------------------------------------
#   The turns - pure, standard library only
# --------------------------------------------------------------------------

#: Elements whose words are never part of a turn.
_UNSEEN = frozenset({"script", "style", "noscript", "template", "svg", "button",
                     "head", "iframe", "object", "canvas", "form"})
#: Where a line ends inside a turn.
_BLOCK = frozenset({"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
                    "pre", "blockquote", "ul", "ol", "table", "section", "hr"})
_VOID = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
                   "meta", "param", "source", "track", "wbr"})


def _who(tag: str, attrs: dict) -> str:
    """"you", "ai" or "" - whether this element opens one turn, and whose.

    The markers each service's page uses, by attribute or element name, never
    by the words inside (a turn that SAYS "User:" is still the AI's).
    """
    role = (attrs.get("data-message-author-role") or "").lower()
    if role == "user":
        return "you"
    if role == "assistant":
        return "ai"
    if tag == "user-query":
        return "you"
    if tag == "model-response":
        return "ai"
    testid = (attrs.get("data-testid") or "").lower()
    if testid in ("user-message", "user-query"):
        return "you"
    classes = set((attrs.get("class") or "").lower().split())
    if classes & {"font-claude-message", "font-claude-response"}:
        return "ai"
    if classes & {"user-message", "user-query"}:
        return "you"
    if classes & {"ai-message", "assistant-message", "model-response"}:
        return "ai"
    return ""


class _Turns(HTMLParser):
    """Each turn's words, in page order. A turn opened inside another turn is
    the same turn (a page can mark a turn and its body both)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list = []      # (tag, opens_turn, hides)
        self.hidden = 0
        self.turn = None           # [who, [pieces]] while inside a turn
        self.turns: list = []

    def handle_starttag(self, tag, attrs):
        if tag in _VOID:
            if tag in _BLOCK:
                self.handle_data("\n")
            return
        got = {k.lower(): (v or "") for k, v in attrs if k}
        who = "" if self.turn is not None else _who(tag, got)
        hides = tag in _UNSEEN
        if who:
            self.turn = [who, []]
        if tag in _BLOCK:
            self.handle_data("\n")
        self.stack.append((tag, bool(who), hides))
        self.hidden += hides

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                break
        else:
            return
        while len(self.stack) > i:
            name, opened, hides = self.stack.pop()
            self.hidden -= hides
            if name in _BLOCK:
                self.handle_data("\n")
            if opened and self.turn is not None:
                words = _clean("".join(self.turn[1]))
                if words:
                    self.turns.append((self.turn[0], words))
                self.turn = None

    def handle_data(self, data):
        if self.turn is not None and not self.hidden:
            self.turn[1].append(data)


def _clean(text: str) -> str:
    """One line per block, single spaces inside a line, no empty lines."""
    out = []
    for raw in str(text or "").replace(" ", " ").split("\n"):
        line = " ".join(raw.split())
        if line:
            out.append(line)
    return "\n".join(out)


def turns_of(html: str) -> list:
    """[(who, words)] - who is "you" or "ai" - in the order the page shows
    them. An empty list when the page marks no turns. Pure: no network."""
    parser = _Turns()
    try:
        parser.feed(html or "")
        parser.close()
    except Exception:
        return []
    out = []
    for who, words in parser.turns:
        # A page that repeats a turn (a hidden copy for a narrow screen) gives
        # it once.
        if out and out[-1] == (who, words):
            continue
        out.append((who, words))
    return out


def _cut(words: str, limit: int) -> str:
    if len(words) <= limit:
        return words
    return words[:limit].rstrip() + " [...]"


def transcript(turns: list, service: str, *, max_chars: int = MAX_CHARS,
               turn_chars: int = TURN_CHARS) -> tuple:
    """(the turns as lines, how many turns were left out).

    Keeps the FIRST question (what the conversation is about) and then as many
    of the NEWEST turns as fit (where it got to, which is what carrying on
    needs). Each turn is cut to `turn_chars`. The left-out count is said in
    the answer, so the cut is never silent."""
    name = service or "The AI"
    lines = [f"{'You' if who == 'you' else name}: {_cut(words, turn_chars)}"
             for who, words in turns]
    if not lines:
        return "", 0
    first, rest = lines[0], lines[1:]
    budget = max_chars - len(first)
    kept: list = []
    for line in reversed(rest):
        if budget - len(line) - 2 < 0 and kept:
            break
        kept.insert(0, line)
        budget -= len(line) + 2
    left_out = len(rest) - len(kept)
    body = [first]
    if left_out:
        body.append(f"[... {left_out} earlier turn{'s' if left_out != 1 else ''} "
                    f"left out ...]")
    body.extend(kept)
    return "\n\n".join(body), left_out


# --------------------------------------------------------------------------
#   The one GET - jarvis_readpage.run's own guards, the markup handed back
# --------------------------------------------------------------------------

def fetch(page, *, deps=None) -> dict:
    """One guarded GET of the address the card showed (`page`, a
    jarvis_readpage.Page). {"ok", "html", "words", "title"} or
    {"ok": False, "why"} in plain words.

    The page reader's own checks, in its own order: the private-address
    check again immediately before the fetch, its transport (or the one the
    tests inject), its 2 MB cap, and its refusal of a file that is not a page.
    """
    import jarvis_local_http as LH
    import jarvis_readpage as RP
    deps = deps or RP.DEPS
    problem = LH.private_fetch_problem(page.url)
    if problem:
        return {"ok": False, "why": problem}
    get = deps.fetch or RP._default_fetch
    try:
        body, kind = get(page.url)
    except Exception as exc:
        return {"ok": False,
                "why": f"that address did not answer ({type(exc).__name__}). Nothing was read."}
    body = body[:RP.MAX_BYTES]
    try:
        words = RP.text_of(body, kind)
    except RP.ReadError as exc:
        return {"ok": False, "why": str(exc)}
    html = RP._decode(body, kind)
    return {"ok": True, "html": html, "words": words, "title": RP._title_of(html)}


def answer(url: str, service: str, got: dict) -> tuple:
    """(the chat answer, the words to keep for a follow-up, how many turns).

    The first line names the address the card showed, like every page read.
    No turns: the page's own words are not passed off as a conversation; the
    answer says plainly what to do instead."""
    turns = turns_of(got.get("html") or "")
    text, left_out = transcript(turns, service)
    if len(text) < MIN_CHARS:
        return f"Read from {url}. {NO_TURNS_LINE}", "", 0
    n = len(turns)
    head = (f"Read from {url} - a {service} conversation, {n} turn"
            f"{'s' if n != 1 else ''}")
    if left_out:
        head += ". Here is how it started and where it got to"
    else:
        head += ". Here it is"
    return f"{head}:\n\n{text}\n\n{CARRY_ON_LINE}", text, n


def card(page, service: str) -> str:
    """The page reader's own card, with one line saying what this page is."""
    import jarvis_readpage as RP
    return (f"This is a conversation shared from {service}. Atlas reads its turns so "
            f"you can carry on from it here.\n\n" + RP.describe(page))


def is_share_link(url: Optional[str]) -> bool:
    return bool(service_of(url))
