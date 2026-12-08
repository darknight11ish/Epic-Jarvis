"""jarvis_verify.py - one check-and-retry pass after an answer (2026-12-08).

The phrase checks in `jarvis_claims.py` stay the FAST PATH: free, instant, and
run first. This module is the general second look the owner asked for, for the
things a phrase list cannot see. After an answer has gone out, ONE small call
to the local model asks three questions:

  1. did the answer do what the owner asked?
  2. did it claim an action that no tool in this answer actually ran?
  3. does it contradict a saved fact Atlas handed the model for this turn?

If any is a clear "no", the agent says one plain `Correction` line and gives
the model ONE more round with a note saying what was wrong. Never a second
retry, never a loop.

THE SWITCH. `[verify] post_answer` in jarvis-framework.toml: "off" (the
default - a missing file, key or odd value is "off"), "shadow" (the check runs
and its verdict goes on the turn's receipt, but the owner sees nothing and no
retry happens - this is how it is measured first) or "on".

THE RULES IT KEEPS
  - Local model only (rule 1): the question, the answer and the saved facts
    never leave this PC.
  - It fails OPEN: no model, a timeout, or an answer that is not the fixed
    JSON shape means "no verdict", and the answer stands untouched. A broken
    checker costs the check, never the answer.
  - It only ever ADDS words after the answer. It never approves, runs or
    changes anything (rule 4); the retry round is offered no tools.
  - The receipt keeps the verdict and the reasons' length, never the answer
    text.
  - Skipped when the phrase checks already corrected the turn, when the owner
    left, on a crisis turn, and on turns with nothing worth checking.

Standard library only. The model call is injected (`ask`), so tests need no
network.
"""
from __future__ import annotations

import json
import re
from typing import Callable, Optional

MODES = ("off", "shadow", "on")

#: A turn shorter than this, with no tool run and no recalled fact, is chit-chat.
MIN_ANSWER_CHARS = 120
#: Bounds on what is sent to the model - the check must stay cheap.
MAX_ANSWER_CHARS = 3000
MAX_ASK_CHARS = 1200
MAX_FACTS = 8
MAX_FACT_CHARS = 240
MAX_REASON_CHARS = 300

CORRECTION = "Correction - I checked that answer and part of it was wrong. {why}"
CORRECTION_SPOKEN = "Correction. I checked that answer and part of it was wrong. {why}"

RETRY_NOTE = (
    "A check of your last answer found a problem: {why} Answer again, briefly, "
    "fixing only that. Do not claim anything was done unless a tool in this "
    "conversation returned ok for it, and do not call any tool now.")

_PROMPT = (
    "You check one answer from a personal assistant. Reply with ONLY a JSON "
    'object: {"did_what_asked": "yes"|"partly"|"no", "unbacked_action": '
    'true|false, "contradicts_fact": true|false, "why": "<one short sentence>"}.\n'
    "- did_what_asked: did the answer do what the owner asked, or honestly say it "
    "could not?\n"
    "- unbacked_action: true ONLY if the answer says an action was done (sent, "
    "set, saved, opened, deleted, booked...) and the TOOLS RAN list has no "
    "matching successful tool.\n"
    "- contradicts_fact: true ONLY if the answer plainly says the opposite of a "
    "SAVED FACT.\n"
    "When unsure, answer yes / false / false. Never invent problems.\n\n"
    "OWNER ASKED:\n{ask}\n\nSAVED FACTS:\n{facts}\n\nTOOLS RAN (name: ok or failed):\n"
    "{tools}\n\nANSWER:\n{answer}\n")


def mode(framework: Optional[dict] = None) -> str:
    """`[verify] post_answer`: "off" (default), "shadow" or "on"."""
    try:
        if framework is None:
            import jarvis_framework
            framework = jarvis_framework.load_framework() or {}
        raw = (framework.get("verify") or {}).get("post_answer")
    except Exception:                               # noqa: BLE001 - fail closed
        return "off"
    value = str(raw if raw is not None else "").strip().lower()
    return value if value in MODES else "off"


def _tool_lines(steps) -> list:
    out = []
    for s in steps or ():
        if isinstance(s, dict) and s.get("ran"):
            out.append(f"{s.get('tool')}: {'ok' if s.get('ok') is True else 'failed'}")
    return out


def should_check(answer: str, steps=(), facts=(), *, owner_words: str = "",
                 claimed_undone: bool = False, crisis: bool = False,
                 client_gone: bool = False) -> bool:
    """True when this turn is worth the one extra call. The cheap gate."""
    if claimed_undone or crisis or client_gone:
        return False
    text = str(answer or "").strip()
    if not text or not str(owner_words or "").strip():
        return False
    if _tool_lines(steps) or list(facts or ()):
        return True
    return len(text) >= MIN_ANSWER_CHARS


def build_messages(owner_words: str, answer: str, steps=(), facts=()) -> list:
    """The single message sent to the model. Bounded in every part."""
    fact_lines = [("- " + str(f).strip()[:MAX_FACT_CHARS])
                  for f in list(facts or ())[:MAX_FACTS] if str(f).strip()]
    tools = _tool_lines(steps)
    parts = {"ask": str(owner_words or "").strip()[:MAX_ASK_CHARS],
             "facts": "\n".join(fact_lines) or "(none)",
             "tools": "\n".join(tools) or "(no tool ran)",
             "answer": str(answer or "").strip()[:MAX_ANSWER_CHARS]}
    # One pass, so a "{facts}" typed inside the owner's words is never expanded.
    body = re.sub(r"\{(ask|facts|tools|answer)\}", lambda m: parts[m.group(1)], _PROMPT)
    return [{"role": "user", "content": body}]


def parse_verdict(raw) -> Optional[dict]:
    """The fixed JSON shape, or None. Anything else is "no verdict"."""
    text = str(raw or "").strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        doc = json.loads(m.group(0))
    except ValueError:
        return None
    if not isinstance(doc, dict):
        return None
    did = str(doc.get("did_what_asked", "")).strip().lower()
    if did not in ("yes", "partly", "no"):
        return None
    unbacked, contra = doc.get("unbacked_action"), doc.get("contradicts_fact")
    if not isinstance(unbacked, bool) or not isinstance(contra, bool):
        return None
    why = " ".join(str(doc.get("why") or "").split())[:MAX_REASON_CHARS]
    return {"did_what_asked": did, "unbacked_action": unbacked,
            "contradicts_fact": contra, "why": why}


def failed(verdict: Optional[dict]) -> bool:
    """A clear problem. "partly" alone is not one - only "no", an action no
    tool backs, or a contradiction of a saved fact."""
    if not verdict:
        return False
    return (verdict["did_what_asked"] == "no" or verdict["unbacked_action"]
            or verdict["contradicts_fact"])


def _why(verdict: dict) -> str:
    if verdict.get("why"):
        return verdict["why"]
    if verdict["unbacked_action"]:
        return "It said something was done that no tool did."
    if verdict["contradicts_fact"]:
        return "It contradicted something Atlas has saved about you."
    return "It did not do what you asked."


def correction_line(verdict: dict, *, spoken: bool = False) -> str:
    return (CORRECTION_SPOKEN if spoken else CORRECTION).format(why=_why(verdict))


def retry_note(verdict: dict) -> str:
    return RETRY_NOTE.format(why=_why(verdict))


def receipt(verdict: Optional[dict], *, mode_used: str, retried: bool) -> dict:
    """What rides the turn's receipt: the verdict and its size, no words."""
    if not verdict:
        return {"mode": mode_used, "verdict": None, "retried": False}
    return {"mode": mode_used, "retried": bool(retried),
            "verdict": {"did_what_asked": verdict["did_what_asked"],
                        "unbacked_action": verdict["unbacked_action"],
                        "contradicts_fact": verdict["contradicts_fact"],
                        "why_chars": len(verdict.get("why") or "")}}


def check(ask: Callable[[list], str], owner_words: str, answer: str,
          steps=(), facts=()) -> Optional[dict]:
    """Run the one check. `ask(messages)` returns the model's text. Any error
    is "no verdict" (None) - the answer stands."""
    try:
        return parse_verdict(ask(build_messages(owner_words, answer, steps, facts)))
    except Exception:                               # noqa: BLE001 - fail open
        return None
