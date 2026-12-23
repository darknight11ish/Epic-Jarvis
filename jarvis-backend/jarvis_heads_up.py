"""jarvis_heads_up.py - "which approvals will this need?", said ahead of time,
and a plain notice when a job goes off what was said.

IT NEVER APPROVES ANYTHING. Nothing here is read by the gate, by
jarvis_grants or by the tool loop's run/refuse decisions. It only counts the
cards a job is expected to raise and writes sentences. Every card is raised,
and answered by a person, exactly as it would be without this module.

WHAT IT DOES
1. Heads-up. When the owner's words look like a job with several steps, the
   AI model is offered one extra call, `approvals_ahead`, listing the tools it
   expects to use. It reads nothing and runs nothing. The code (never the
   model) works out which of them ask for approval, and says so. The model is
   also not needed when one reply already asks for two or more such tools:
   that is counted straight from the calls.
2. Off the plan. Once a heads-up was given, a card that was not in it is
   said so before it is raised. A GitHub plan card (jarvis_trusted.py) that
   finds a write it did not name is reported the same way.

The words are built from this repository's own card titles
(jarvis_card_words.TITLES), never from anything the model or an email wrote,
so they are safe on a lock screen. Both apps get them as the `heads_up` event
and raise a notification only when the owner's switch for that place is on
([heads_up] popup / phone in jarvis-framework.toml; the chat line is said
either way).

LIMITS
- Only one heads-up is taken per answer, so it cannot be widened part way
  through to hide a later card.
- It is not offered or accepted after this answer has read outside text (an
  email, a page, a file), so planted words cannot write the forecast.
- It is a forecast by a small local model: it can miss steps. The off-the-plan
  notice is what covers that.
"""
from __future__ import annotations

import re
from typing import Callable, Optional

try:
    import jarvis_framework as fw
except Exception:                                    # pragma: no cover
    fw = None

#: The extra call's name. Not a tool in jarvis_agent.TOOLS: it has no gate
#: action, runs nothing and raises no card, exactly like `more_tools`.
TOOL = "approvals_ahead"

#: The most steps one forecast may name, and the most off-the-plan notices.
MAX_STEPS = 12
MAX_NOTICES = 3

#: Words that make a request read like several steps, or ask about approvals.
_JOB = re.compile(
    r"\b(and then|then|after that|afterwards|also|as well|first\b.*\bnext|"
    r"step by step|several|all of|approvals?|permissions?|heads[- ]?up|warn me)\b", re.I)


def looks_like_a_job(text: str) -> bool:
    """True when the owner's own words read like more than one step."""
    return bool(_JOB.search(str(text or "")))


def schema(names) -> dict:
    """The extra call's schema, naming only tools this turn really offers."""
    return {"type": "function", "function": {
        "name": TOOL,
        "description": ("Call this FIRST when a job has several steps that change or "
                        "send something: list the tools you expect to use, in order "
                        "(repeat one for each time). It only tells the owner which "
                        "approvals are coming; it approves and runs nothing. Then do "
                        "the job as usual."),
        "parameters": {"type": "object", "properties": {
            "steps": {"type": "array", "items": {"type": "string",
                                                 "enum": sorted(names)}}},
            "required": ["steps"]}}}


def words_for(action: str) -> str:
    """The card's own short words for a gate action, e.g. "send an email"."""
    try:
        import jarvis_card_words
        phrase = jarvis_card_words.TITLES.get(str(action))
        if phrase:
            return phrase
    except Exception:                                # noqa: BLE001
        pass
    name = " ".join(re.sub(r"[^A-Za-z0-9 ]+", " ", str(action).replace("_", " ")).split())
    return name[:60] or "something that asks for your yes"


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


def ahead_line(phrases: list) -> str:
    """The heads-up sentence. `phrases` is one entry per expected card."""
    said: list = []
    for p in phrases:
        for row in said:
            if row[0] == p:
                row[1] += 1
                break
        else:
            said.append([p, 1])
    parts = [p if n == 1 else f"{p} ({n} times)" for p, n in said]
    return (f"Heads up: I expect to ask for your yes {_count(len(phrases), 'time')}: "
            + "; ".join(parts) + ". Nothing is approved yet - each one still asks.")


def off_plan_line(phrase: str) -> str:
    return (f"This was not in the heads-up: I am about to ask to {phrase}. "
            "Check that card before you say yes.")


GITHUB_OFF_PLAN = ("The job has left the plan you approved. A GitHub step needs a new "
                   "card; it says what is new.")


def settings() -> dict:
    """{"popup": bool, "phone": bool}; a missing line reads as on."""
    node = {}
    try:
        node = dict((fw.load_framework() or {}).get("heads_up") or {}) if fw else {}
    except Exception:                                # noqa: BLE001
        node = {}

    def on(key):
        raw = node.get(key, True)
        return raw is True or str(raw).strip().lower() in ("true", "1", "on", "yes")
    return {"popup": on("popup"), "phone": on("phone")}


def publish(kind: str, line: str) -> None:
    """Tell both apps (the `heads_up` event). Never raises."""
    try:
        import jarvis_events
        jarvis_events.BUS.publish("heads_up", dict(settings(), kind=kind, line=line))
    except Exception:                                # noqa: BLE001
        pass


class Tracker:
    """One answer's forecast and what it has seen since."""

    def __init__(self) -> None:
        self.expected: Optional[list] = None        # tool names still to come
        self.notices = 0

    @property
    def given(self) -> bool:
        return self.expected is not None

    def forecast(self, names: list, asks: Callable[[str], Optional[str]],
                 tell: Optional[Callable[[str], None]] = None) -> str:
        """Take ONE forecast. `asks(name)` gives the gate action when that tool
        would put a card in front of a person, else None. Returns the sentence
        given to the owner, or "" when there was nothing to warn about."""
        if self.given:
            return ""
        names = [n for n in (names or []) if isinstance(n, str)][:MAX_STEPS]
        wanted, phrases = [], []
        for n in names:
            action = asks(n)
            if action:
                wanted.append(n)
                phrases.append(words_for(action))
        self.expected = wanted
        if not phrases:
            return ""
        line = ahead_line(phrases)
        publish("ahead", line)
        if tell is not None:
            tell(line)
        return line

    def card_coming(self, name: str, action: str,
                    tell: Optional[Callable[[str], None]] = None) -> str:
        """Called just before a card is raised. Says so when it was not in the
        forecast. Returns the sentence, or "". Changes nothing about the card."""
        if not self.given:
            return ""
        if name in self.expected:
            self.expected.remove(name)
            return ""
        return self._notice(off_plan_line(words_for(action)), tell)

    def left_github_plan(self, tell: Optional[Callable[[str], None]] = None) -> str:
        return self._notice(GITHUB_OFF_PLAN, tell)

    def _notice(self, line: str, tell) -> str:
        if self.notices >= MAX_NOTICES:
            return ""
        self.notices += 1
        publish("off_plan", line)
        if tell is not None:
            tell(line)
        return line
