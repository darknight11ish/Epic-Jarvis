"""jarvis_cloud_check.py - two small, honest helpers for cloud escalation.

WHAT THIS IS, IN PLAIN WORDS
Atlas answers on this PC first. Until now the cloud was offered because a
question LOOKED long (a word counter, `jarvis_router.complexity`), not because
the local answer was actually bad. This module adds the missing half, in two
pure functions that open no socket, read no file and write nothing:

  answer_verdict(question, answer, finish_reason="")
      "Was the answer this PC just gave good enough?" A cheap, deterministic
      check on the ANSWER (no model call): blank, cut off mid-thought, stuck in
      a loop, or the model saying it cannot / does not know. Used by
      `jarvis_router.choose(local_answer=...)` so the cloud is offered when the
      local answer FAILED, not merely when the question was long. It is a word
      check, not understanding: it says "looks wrong", and it can miss a wrong
      answer that sounds confident. It can never lift a privacy gate - those
      all run first in choose().

  what_leaves(question, lane="")
      "Exactly what would leave this PC if the owner says yes?" The newest
      question word for word, how long it is, and a plain list of what does NOT
      go (memory, earlier turns, files, email, tools, the screen). When the
      question itself could not go (a private topic, a pasted secret) it says
      so and `can_send` is False. The apps show this before any cloud send
      (the owner's ruling of 2026-12-11: always, even with the standing
      switch on).

Both fail toward "stay local": an unreadable input is "no verdict", never a yes.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, asdict
from typing import Optional

#: Said by a model that gave up. Matched only near the START of the answer or
#: when the whole answer is short, so a long, useful answer that happens to
#: mention "I'm not sure about the date" is not condemned for one sentence.
_GAVE_UP = re.compile(
    r"\b(?:i\s+(?:do\s*n[o']?t|don't|cannot|can't|can\s+not|am\s+unable\s+to|"
    r"'m\s+unable\s+to|am\s+not\s+able\s+to)\s+(?:know|have\s+(?:enough|access|that)|"
    r"help|answer|provide|find|see|tell)|"
    r"i'?m\s+not\s+sure|i\s+am\s+not\s+sure|i'?m\s+sorry,?\s+but\s+i\s+(?:can|do)|"
    r"as\s+an\s+ai(?:\s+language\s+model)?,?\s+i|no\s+idea)\b", re.I)

_SHORT = 400
_HEAD = 160

#: What never goes with a cloud question, as the apps read it to the owner.
NOT_SENT = (
    "your saved memory",
    "your earlier messages in this chat",
    "files, email, notes and the calendar",
    "your screen or any picture",
    "passwords, keys and account details",
    "anything the tools on this PC read",
)


@dataclass
class Verdict:
    ok: bool
    reason: str      # machine word: "ok", "empty", "cut_off", "loop", "gave_up", "unreadable"
    words: str       # one plain sentence for the owner

    def as_dict(self) -> dict:
        return asdict(self)


def _loops(text: str) -> bool:
    lines = [ln.strip().lower() for ln in text.splitlines() if len(ln.strip()) >= 8]
    if len(lines) >= 4 and max(Counter(lines).values()) >= 4:
        return True
    words = text.lower().split()
    if len(words) >= 40:
        for size in (3, 4, 5):
            grams = [" ".join(words[i:i + size]) for i in range(len(words) - size + 1)]
            if grams and max(Counter(grams).values()) >= 8:
                return True
    return False


def answer_verdict(question, answer, finish_reason="") -> Verdict:
    """Is this local answer good enough? Never raises; unsure reads as FAILED
    only for the shapes below, and as OK for everything else."""
    try:
        text = str(answer or "").strip()
        finish = str(finish_reason or "").strip().lower()
        if not text:
            return Verdict(False, "empty", "The local answer came back blank.")
        if finish == "length":
            return Verdict(False, "cut_off", "The local answer was cut off before it finished.")
        if _loops(text):
            return Verdict(False, "loop", "The local answer got stuck repeating itself.")
        head = text[:_HEAD]
        if _GAVE_UP.search(head) or (len(text) <= _SHORT and _GAVE_UP.search(text)):
            return Verdict(False, "gave_up", "The local model said it could not answer this one.")
        return Verdict(True, "ok", "The local answer looks complete.")
    except Exception:
        return Verdict(False, "unreadable", "The local answer could not be checked.")


def what_leaves(question, lane="") -> dict:
    """The exact words that would leave this PC for ONE cloud question.

    `words` is the newest question unchanged - the same single user turn
    cloud-one-turn.patch keeps - so what the owner reads is what is sent.
    `can_send` is False, with `why`, when a privacy check would have kept it
    local anyway. Never raises.
    """
    q = str(question or "")
    out = {"words": q, "chars": len(q), "lane": str(lane or ""),
           "not_sent": list(NOT_SENT), "can_send": True, "why": ""}
    try:
        import jarvis_router as r
        if not q.strip():
            out.update(can_send=False, why="There is nothing to send.")
        elif r.is_private(q):
            out.update(can_send=False, why="This matches a private topic, so it stays on this PC.")
        elif r.looks_like_a_secret(q):
            out.update(can_send=False, why="This looks like it holds a secret, so it stays on this PC.")
    except Exception:
        out.update(can_send=False, why="The privacy check could not run, so nothing is sent.")
    return out

