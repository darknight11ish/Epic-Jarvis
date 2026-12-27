"""jarvis_chatbot_terms.py - what each chatbot's terms say about being used by a
program, and the owner's switch for the warning on the approval card.

NEW MODULE, shipped whole (2026-12-26). The owner asked for Atlas to drive any
chatbot, even where the company's terms may forbid it: "I want the user to
know that that might be the case, but that is on the user to decide."

WHAT THIS IS
  * One label per chatbot: an official route, the terms forbid it, the terms do
    not say, not checked, or a model on this PC. Atlas never calls a WEBSITE
    "allowed": the best a website gets is "the terms do not say".
  * The warning sentence itself lives where the card gets it (each site file's
    `terms`, carried as AdapterInfo.terms). Switching a warning off removes
    that ONE sentence from the card. The card itself, the words that will be
    sent, the limits, and the "may be blocked or closed" line all stay.
  * The switch: on unless the owner turns it off, per chatbot or for all.
    Turning it OFF raises one approval card (it hides a warning); turning it
    back ON is immediate. A settings file that cannot be read means ON.

WHAT IT NEVER DOES
  It does not decide whether a conversation may run, and nothing here gets
  past a captcha, a sign-in page, a usage limit or a block: the adapters stop
  and ask the owner there, warning or no warning.

Standard library only. No I/O at import.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Callable, Optional

#: The gate action of the card that switches a warning off. Deliberately not in
#: the gate's table: an unknown action asks, which is what this must always do.
ACTION = "chatbot_terms_warning_off"

#: When the built-in labels below were read.
READ_ON = "2026-12-26"

#: {chatbot id: (label, what the owner is told when they ask)}. A chatbot not
#: listed gets its label from how it is reached (label_of).
SITES = {
    "gemini_web": ("forbids", "Google's terms forbid automated access that ignores a site's "
                              "rules for programs."),
    "chatgpt_web": ("forbids", "OpenAI's terms forbid automatically extracting ChatGPT's "
                               "answers."),
    "claude_web": ("forbids", "Anthropic's terms forbid automated access to Claude's "
                              "website without an API key."),
    "copilot_web": ("forbids", "Microsoft's terms say not to use bots to access Copilot."),
    "grok_web": ("forbids", "xAI's usage policy forbids using bots to access Grok."),
    "deepseek_web": ("forbids", "DeepSeek's terms forbid copying content by automatic means."),
    "lechat_web": ("unsaid", "I found no line about bots in Mistral's terms; they bar taking "
                             "content out except as the product allows."),
    "perplexity_web": ("unsaid", "Perplexity's usage policy names no bots; its main terms "
                                 "page could not be read."),
    "metaai_web": ("unchecked", "Meta's terms have not been read."),
}

LABELS = {
    "official": "an official route",
    "forbids": "the terms forbid it",
    "unsaid": "the terms do not say",
    "unchecked": "not checked",
    "local": "on this PC",
}

_LOCK = threading.RLock()


def path() -> Path:
    try:
        import jarvis_chatbot_web as W
        return W.config_dir() / "chatbot" / "terms-warning.json"
    except Exception:       # pragma: no cover - shipped beside it on the PC
        base = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.path.expanduser("~/.openjarvis")
        return Path(base) / "chatbot" / "terms-warning.json"


def _read() -> dict:
    """{"all_off": bool, "off": [ids]}. Anything unreadable is "nothing is off"."""
    try:
        got = json.loads(path().read_text(encoding="utf-8"))
        off = [str(x) for x in got.get("off", []) if isinstance(x, str)]
        return {"all_off": got.get("all_off") is True, "off": sorted(set(off))}
    except Exception:
        return {"all_off": False, "off": []}


def _write(data: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def warning_on(chatbot: str) -> bool:
    got = _read()
    return not (got["all_off"] or str(chatbot or "") in got["off"])


def label_of(chatbot: str, kind: str = "") -> str:
    """"official", "forbids", "unsaid", "unchecked" or "local"."""
    if chatbot in SITES:
        return SITES[chatbot][0]
    if kind == "api":
        return "official"
    if kind == "local":
        return "local"
    return "unchecked"


def card_note(chatbot: str, note: str, terms: str) -> str:
    """The card's note for this chatbot: `note` as written, or without its
    terms sentence when the owner switched that warning off."""
    note, terms = str(note or ""), str(terms or "").strip()
    if not terms or warning_on(chatbot):
        return note
    return " ".join(note.replace(terms, " ").split())


# ============================================================================
#   The switch
# ============================================================================

def _turn_on(target: str, everyone: list) -> None:
    with _LOCK:
        got = _read()
        if target == "all":
            got = {"all_off": False, "off": []}
        else:
            if got["all_off"]:
                got = {"all_off": False, "off": sorted(set(everyone))}
            got["off"] = [x for x in got["off"] if x != target]
        _write(got)


def _turn_off(target: str) -> None:
    with _LOCK:
        got = _read()
        if target == "all":
            got = {"all_off": True, "off": []}
        elif target not in got["off"]:
            got["off"] = sorted(got["off"] + [target])
        _write(got)


def off_card_words(name: str) -> str:
    who = "every chatbot" if not name else name
    return "\n".join([
        f"Stop showing the terms warning on chatbot cards for {who}?",
        "",
        "The warning is the sentence that says the company's terms forbid, or may forbid, "
        "a program using the chatbot. Its account can still be blocked or closed.",
        "",
        "Every approval card stays: you still see the words before anything is sent.",
        "",
        "If you say no: the warning stays.",
    ])


def _ask_card(target: str, name: str) -> str:
    """One card. Returns what happened, in words."""
    try:
        import jarvis_chatbot as CB
        verdict = CB.DEPS.gate(ACTION, {"text": off_card_words(name), "chatbot": target},
                               f"chatbot terms warning off ({target})")
        yes = CB._a_person_said_yes(verdict)
    except Exception:
        yes = False             # a card that fails is a no
    if not yes:
        return "The terms warning stays on."
    try:
        _turn_off(target)
    except OSError as exc:
        return f"The setting could not be saved ({type(exc).__name__}), so the warning stays."
    return "The terms warning is off" + (f" for {name}." if name else " for every chatbot.")


def set_warning(on: bool, target: str = "all", name: str = "", *,
                everyone: Optional[list] = None, spawn: Optional[Callable] = None) -> str:
    """Change the switch and say what happens. `target` is "all" or a chatbot
    id; `everyone` is every chatbot id (needed to switch ONE back on while all
    are off)."""
    who = f" for {name}" if name else " for every chatbot"
    if on:
        try:
            _turn_on(target, everyone or [])
        except OSError as exc:
            return f"The setting could not be saved ({type(exc).__name__})."
        return f"The terms warning is on{who}."
    if target != "all" and not warning_on(target):
        return f"The terms warning is already off{who}."
    run = lambda: _ask_card(target, name)  # noqa: E731
    if spawn is None:
        threading.Thread(target=run, name="jarvis-chatbot-terms", daemon=True).start()
    else:
        spawn(run)
    return (f"An approval card asks before the terms warning is switched off{who}. Nothing "
            "has changed yet.")
