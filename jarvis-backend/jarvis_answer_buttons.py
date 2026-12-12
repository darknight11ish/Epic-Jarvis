"""jarvis_answer_buttons.py - buttons inside Atlas's own answers.

THE OWNER'S ASK (2026-12-12): "Build all 7" of the UI ideas, the first being
"Buttons inside answers: Atlas shows tap-able choices, a 'Do it' button or a
slider right in the chat. Both apps." Atlas already drew buttons for ONE
question - "which note did you mean?" (`X-Jarvis-Route` `choices`, from the
quick lane). This module gives the same kind of help to any answer the model
writes, without asking the model for anything new.

WHAT IT DOES. After an answer is finished, `buttons_for(text)` reads the end of
it and, when the answer ends by asking the owner something with an obvious set
of answers, returns ONE small description of buttons:

  * ``{"kind": "choices", "options": ["Tuesday", "Thursday"]}`` - the answer
    listed two to four short options and asked which. A tap sends that option's
    words as the owner's next message.
  * ``{"kind": "number", "min": 1, "max": 10, "step": 1, "value": 5}`` - the
    question asks for a number in a range ("from 1 to 10", "between 0 and
    100", "on a scale of 1 to 5"). The apps draw a slider and a Send button;
    Send sends the number.
  * ``{"kind": "confirm", "yes": "Do it", "no": "Not now", "send_yes": ...,
    "send_no": ...}`` - the answer ends with "Should I ...?", "Want me to
    ...?" and the like. "Do it" sends "Yes, go ahead." and "Not now" sends
    "No, not now."

A BUTTON IS TYPING, NEVER APPROVING. Every button only puts words in the box
and sends them, exactly as the owner could type them, so the conversation reads
the same either way and anything a button leads to still raises its own
approval card (non-negotiable rule 4: nothing is ever auto-approved). Nothing
here runs a tool, holds a question on the PC or keeps anything: it is a pure
function of the answer's text.

WHERE IT GOES. `jarvis_agent.py` calls `stream_line(answer)` once, after the
answer and before the stream's last chunk, and writes the line it returns:
``: jarvis-buttons {json}`` - an SSE comment, which every reader that does not
know it skips. A `stream: false` body carries the same object as
`jarvis_buttons`. A spoken answer and a crisis answer get no buttons.

Standard library only, and no patch: `jarvis_agent.py` imports it.
"""

from __future__ import annotations

import json
import re
from typing import Optional

#: The SSE comment's prefix. The apps read everything after it as JSON.
STREAM_MARK = ": jarvis-buttons "

#: What "Do it" and "Not now" send. Plain words the model reads like any
#: other reply, so the answer to them is the same as to typed words.
SEND_YES = "Yes, go ahead."
SEND_NO = "No, not now."
YES_LABEL = "Do it"
NO_LABEL = "Not now"

#: At most this many option buttons, and each at most this long. A longer list
#: or a longer option is a paragraph, and a paragraph is not a button.
MAX_OPTIONS = 4
MAX_OPTION_CHARS = 48
#: A number slider only for a range a slider can show sensibly.
MAX_RANGE = 1000

#: How much of the end of an answer is read. A question with buttons is always
#: at the end; reading less also keeps this cheap on a long answer.
TAIL_CHARS = 1200

_BULLET = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+(.*\S)\s*$")
_CONFIRM = re.compile(
    r"^(?:so\s+|ok(?:ay)?,?\s+)?(?:should\s+i|shall\s+i|want\s+me\s+to|do\s+you\s+want\s+me\s+to|"
    r"would\s+you\s+like\s+me\s+to|can\s+i\s+go\s+ahead|ok(?:ay)?\s+to|is\s+it\s+ok(?:ay)?\s+if\s+i|"
    r"shall\s+we|should\s+we)\b",
    re.IGNORECASE)
_RANGE = re.compile(
    r"(?:from|between|scale\s+of)\s+(-?\d{1,4})\s+(?:to|and|-)\s+(-?\d{1,4})\b",
    re.IGNORECASE)
_BOLD = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
_MARKUP = re.compile(r"[*_`]")
#: Words that make an "option" something other than a choice to send back -
#: a link, a file path, a code line.
_NOT_AN_OPTION = re.compile(r"https?://|[\\/]\w+[\\/]|`|^\s*[{\[<]")


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", _MARKUP.sub("", text)).strip()


def _option_label(item: str) -> Optional[str]:
    """The words a button shows (and sends) for one list item, or None when
    the item is not a short choice. "**Tuesday**: the quiet day" -> "Tuesday";
    "Tuesday - the quiet day" -> "Tuesday"; a plain short item is itself."""
    if _NOT_AN_OPTION.search(item):
        return None
    bold = _BOLD.match(item.strip())
    if bold:
        label = bold.group(1) or bold.group(2) or ""
    else:
        label = re.split(r":\s|\s[-–—]\s", item, maxsplit=1)[0]
    label = _clean(label).rstrip(":.,;")
    if not label or len(label) > MAX_OPTION_CHARS:
        return None
    return label


def _last_sentence(line: str) -> str:
    parts = re.split(r"(?<=[.!?])\s+", line.strip())
    return parts[-1] if parts else line


def _lines(text: str) -> list:
    return [ln for ln in (text or "")[-TAIL_CHARS:].splitlines() if ln.strip()]


def _choices(lines: list) -> Optional[dict]:
    """A list of 2-4 short items at the end, with a question just before it
    or as the very last line."""
    end = len(lines)
    question_after = bool(lines) and lines[-1].rstrip().endswith("?") \
        and not _BULLET.match(lines[-1])
    if question_after:
        end -= 1
    start = end
    while start > 0 and _BULLET.match(lines[start - 1]):
        start -= 1
    items = [_BULLET.match(ln).group(1) for ln in lines[start:end]]
    if not 2 <= len(items) <= MAX_OPTIONS:
        return None
    if not question_after and (start == 0 or not lines[start - 1].rstrip().endswith("?")):
        return None
    labels = [_option_label(it) for it in items]
    if any(lab is None for lab in labels):
        return None
    if len({lab.lower() for lab in labels}) != len(labels):
        return None
    return {"kind": "choices", "options": labels}


def _number(question: str) -> Optional[dict]:
    m = _RANGE.search(question)
    if not m:
        return None
    lo, hi = int(m.group(1)), int(m.group(2))
    if hi <= lo or hi - lo > MAX_RANGE:
        return None
    step = 1 if hi - lo <= 100 else 5 if hi - lo <= 500 else 10
    value = lo + ((hi - lo) // 2 // step) * step
    return {"kind": "number", "min": lo, "max": hi, "step": step, "value": value}


def buttons_for(text: str, *, spoken: bool = False, crisis: bool = False) -> Optional[dict]:
    """The buttons for the end of one finished answer, or None.

    None for a spoken answer (the owner is talking, not tapping), a crisis
    answer (nothing in it may look like a shortcut), and any answer that does
    not end by asking something with an obvious set of answers. Choices win
    over a number, and a number over a plain yes or no."""
    if spoken or crisis or not isinstance(text, str):
        return None
    lines = _lines(text)
    if not lines:
        return None
    found = _choices(lines)
    if found:
        return found
    last = lines[-1].strip()
    if not last.endswith("?") or _BULLET.match(last):
        return None
    question = _clean(_last_sentence(last))
    found = _number(question)
    if found:
        return found
    if _CONFIRM.match(question):
        return {"kind": "confirm", "yes": YES_LABEL, "no": NO_LABEL,
                "send_yes": SEND_YES, "send_no": SEND_NO}
    return None


def stream_line(text: str, *, spoken: bool = False, crisis: bool = False) -> bytes:
    """The bytes to write into an SSE stream for this answer: the comment line
    and its blank line, or nothing at all."""
    found = buttons_for(text, spoken=spoken, crisis=crisis)
    if not found:
        return b""
    body = json.dumps(found, ensure_ascii=False, separators=(",", ":"))
    return (STREAM_MARK + body + "\n\n").encode("utf-8")
