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
    listed two to six short options and asked which. The apps draw a QUESTION
    CARD (2026-12-21, the owner's "question cards like Claude's"): the owner
    selects, then ticks Send, or presses Skip; what is sent is only words.
    ``descriptions`` (the text after each option's name, when the answer wrote
    any) sits under each choice, ``multi: true`` (the question says to pick
    several) allows more than one, and ``question`` (on every kind) is the
    card's heading.
  * ``{"kind": "number", "min": 1, "max": 10, "step": 1, "value": 5}`` - the
    question asks for a number in a range ("from 1 to 10", "between 0 and
    100", "on a scale of 1 to 5"). The apps draw a slider and a Send button;
    Send sends the number.
  * ``{"kind": "confirm", "yes": "Do it", "no": "Not now", "send_yes": ...,
    "send_no": ...}`` - the answer ends with "Should I ...?", "Want me to
    ...?" and the like. "Do it" sends "Yes, go ahead." and "Not now" sends
    "No, not now."

NEEDS INPUT (2026-12-21). `GET /api/needs-input` lists the kept chats whose
LAST message is Atlas asking something - the same test as above, run over the
chat history (`jarvis_chat_log.last_answers`), so nothing new is stored. An
app answers one by continuing that chat and sending the words.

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

THE OWNER'S CHOICES (2026-12-14: "Give the toggeable options a lot of
customization that I can change through talking to atlas chat or in the
settings. Like average number of options, or details, or more"). Eight
choices, kept in `answer-buttons.json` beside the other settings and read
fresh on every answer:

  show     on | off                 whether answers get buttons at all
  count    auto | 2 | 3 | 4 | 5     how many options Atlas usually offers
  detail   auto | names | short | full   how much each option says
  pick     auto | mark | none       whether Atlas puts its own pick first
  often    auto | less | more       how readily Atlas offers choices
  other    on | off                 a "Something else" button that opens typing
  kinds    all | choices            which questions get buttons
  layout   auto | row | list        side by side, or one under another

Every default adds NOTHING to what the model is sent (`note_text()` is "" until
the owner changes count, detail, pick or often), so the request bytes are what
they were before this existed. `GET`/`POST /api/answer-buttons` (served by
`jarvis_answer_style.install`, the same drop-in, so no patch and no new
plug-in folder) is what both apps' Settings draw; the chat sentence "set the
number of answer choices to 3" reaches the same `save()` through
`jarvis_settings_registry` (one row per choice, `answer_buttons_<key>`).
Cardless both ways: it changes how a question is worded and drawn, never what
Atlas does, asks or remembers.

Standard library only, and no patch: `jarvis_agent.py` imports it.
"""

from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path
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
#: or a longer option is a paragraph, and a paragraph is not a button. Six
#: since 2026-12-14, so "5 options" plus a list the model ran one over still
#: draws; the owner's own count is asked of the model, never cut here.
MAX_OPTIONS = 6
MAX_OPTION_CHARS = 48
#: A number slider only for a range a slider can show sensibly.
MAX_RANGE = 1000

#: How much of the end of an answer is read. A question with buttons is always
#: at the end; reading less also keeps this cheap on a long answer.
TAIL_CHARS = 1200


# ---------------------------------------------------------------------------
#   The owner's choices (2026-12-14)
# ---------------------------------------------------------------------------

FILE_NAME = "answer-buttons.json"
NEEDS_PATH = "/api/needs-input"
#: What Skip sends. Words only, like every other button.
SKIP_WORDS = "Skip that question."
#: The longest description under a choice, and the longest card heading.
MAX_DESC_CHARS = 300
MAX_QUESTION_CHARS = 200
#: The Needs input list looks at this many newest chats, no older than this.
NEEDS_CHATS = 20
NEEDS_DAYS = 14
STATE_PATH = "/api/answer-buttons"

#: The "Something else" button: it sends nothing, it only opens typing.
OTHER_LABEL = "Type your answer"

CHOICES = {
    "show": ("on", "off"),
    "count": ("auto", "2", "3", "4", "5"),
    "detail": ("auto", "names", "short", "full"),
    "pick": ("auto", "mark", "none"),
    "often": ("auto", "less", "more"),
    "other": ("on", "off"),
    "kinds": ("all", "choices"),
    "layout": ("auto", "row", "list"),
    # The quiet chat tools (2026-12-26, the owner asked for them "without it
    # being too flashy", each one switchable). Nothing here reaches the model:
    # the apps read these and draw, or do not draw, the tool.
    "again": ("on", "off"),
    "follow": ("off", "on"),
    "reply": ("on", "off"),
    "side": ("on", "off"),
    # Where a shopping list's prices and pictures come from
    # (jarvis_products.py, 2026-12-27). "none" until the owner picks.
    "prices": ("none", "pages", "serpapi"),
}
DEFAULTS = {"show": "on", "count": "auto", "detail": "auto", "pick": "auto",
            "often": "auto", "other": "on", "kinds": "all", "layout": "auto",
            "again": "on", "follow": "off", "reply": "on", "side": "on", "prices": "none"}
KEYS = tuple(CHOICES)

TITLE = "Answer buttons"
DETAIL = ("When Atlas asks you to choose, its answer shows a question card: pick, "
          "then press Send, or Skip. It only sends those words, so anything it "
          "starts still asks first. The other choices here are the small chat "
          "tools on messages and answers.")

#: What "Try again", "Shorter", "Simpler" and "More detail" send, in both apps.
#: A button is typing, never approving. Each one says not to act again, so
#: asking for a shorter answer never repeats what the first answer did.
FOLLOW_UPS = (
    {"id": "again", "label": "Try again",
     "send": "Answer my last question again, a different way. Do not repeat anything you already did."},
    {"id": "shorter", "label": "Shorter",
     "send": "Give me your last answer again, shorter. Only rewrite it, do not do anything again."},
    {"id": "simpler", "label": "Simpler",
     "send": "Give me your last answer again in simpler words. Only rewrite it, do not do anything again."},
    {"id": "longer", "label": "More detail",
     "send": "Give me your last answer again with more detail. Do not repeat anything you already did."},
)
LABELS = {
    "show": {"title": "Question cards",
             "on": "On - pick an answer when Atlas asks you to choose (default)",
             "off": "Off - type every answer"},
    "count": {"title": "How many options",
              "auto": "Atlas decides, usually 2 to 4 (default)",
              "2": "2 options", "3": "3 options", "4": "4 options", "5": "5 options"},
    "detail": {"title": "How much each option says",
               "auto": "Atlas decides (default)",
               "names": "Just the names",
               "short": "A name and one short line",
               "full": "A name, one line, and pros and cons"},
    "pick": {"title": "Atlas's own pick",
             "auto": "Atlas decides (default)",
             "mark": "Put its pick first, with a star",
             "none": "No pick - just the options"},
    "often": {"title": "How often Atlas offers choices",
              "auto": "When it needs your decision (default)",
              "less": "Only when it has to ask you",
              "more": "Whenever a decision is yours"},
    "other": {"title": "\"Type your answer\" line",
              "on": "Show it, to write your own answer (default)",
              "off": "Don't show it"},
    "kinds": {"title": "Which questions get buttons",
              "all": "Choices, yes or no, and number sliders (default)",
              "choices": "Only lists of choices"},
    "layout": {"title": "Button layout",
               "auto": "Side by side when short, stacked when long (default)",
               "row": "Always side by side",
               "list": "Always one under another"},
    "again": {"title": "Try again, Shorter and Simpler",
              "on": "In the answer's menu (default)",
              "off": "Off"},
    "follow": {"title": "Follow-up buttons under the newest answer",
               "off": "Off - only in the answer's menu (default)",
               "on": "On - show them under the answer"},
    "reply": {"title": "Edit and reply buttons",
              "on": "Show them (default)",
              "off": "Off"},
    "side": {"title": "\"Side chat from here\" on an answer",
             "on": "In the answer's menu (default)",
             "off": "Off"},
    "prices": {"title": "Product prices and pictures",
               "none": "None - just names and links (default)",
               "pages": "From the shops' own pages - each shop sees this PC",
               "serpapi": "From SerpApi - it sees what you search; needs your key and the "
                          "cloud switch"},
}

#: What the model is told for each non-default choice. Only these four reach
#: the model; show, other, kinds and layout change only what the apps draw.
_NOTES = {
    ("count", "2"): "When you offer the owner options to choose from, give 2 options.",
    ("count", "3"): "When you offer the owner options to choose from, give 3 options.",
    ("count", "4"): "When you offer the owner options to choose from, give 4 options.",
    ("count", "5"): "When you offer the owner options to choose from, give 5 options.",
    ("detail", "names"): "Give each option as a short name only, with no explanation.",
    ("detail", "short"): ("When you offer the owner options to choose from, give each a short "
                          "name, then a colon and one short sentence."),
    ("detail", "full"): ("Give each option a short bold name, then a colon, one sentence on "
                         "what it means, then Pros and Cons in a few words each - all on "
                         "that option's one line."),
    ("pick", "mark"): "Put the option you recommend first and end its name with (recommended).",
    ("pick", "none"): "Do not recommend any option; just list them.",
    ("often", "less"): ("Only list options for the owner to choose from when you cannot go "
                        "on without their decision."),
    ("often", "more"): ("Whenever your answer leaves the owner a decision, end it with a short "
                        "question and the options as a list they can tap."),
}
_NOTE_ORDER = ("often", "count", "detail", "pick")
_LIST_SHAPE = ("Write the options as a list after the question, one per line, each "
               "starting with \"- \". If more than one can be picked, say \"pick any\" in "
               "the question.")

_LOCK = threading.Lock()
_PICK_MARK = re.compile(r"\s*[(\[]\s*(?:recommended|my pick|my recommendation|best)\s*[)\]]\s*"
                        r"|\s+[-–—]\s*recommended\s*$", re.IGNORECASE)


def _config_dir() -> Path:
    override = str(os.environ.get("JARVIS_CONFIG_DIR", "") or "").strip()
    if override:
        return Path(override)
    for name in ("jarvis_manner", "jarvis_search"):
        try:
            return __import__(name)._config_dir()
        except Exception:                                # noqa: BLE001
            continue
    return Path.home() / ".openjarvis"


def path() -> Path:
    """Computed every time, so a test can point JARVIS_CONFIG_DIR at a temp folder."""
    return _config_dir() / FILE_NAME


#: Words an owner (or a model) may use for a value, beyond its own id.
_ALIASES = {
    "show": {"true": "on", "yes": "on", "enabled": "on", "false": "off", "no": "off",
             "disabled": "off"},
    "other": {"true": "on", "yes": "on", "show": "on", "false": "off", "no": "off",
              "hide": "off"},
    "count": {"two": "2", "three": "3", "four": "4", "five": "5", "default": "auto"},
    "detail": {"name": "names", "just the names": "names", "brief": "short",
               "one line": "short", "pros and cons": "full", "detailed": "full",
               "default": "auto"},
    "pick": {"recommend": "mark", "recommended": "mark", "on": "mark", "off": "none",
             "no pick": "none", "default": "auto"},
    "often": {"fewer": "less", "rarely": "less", "often": "more", "default": "auto"},
    "kinds": {"everything": "all", "lists": "choices", "only choices": "choices"},
    "layout": {"side by side": "row", "stacked": "list", "column": "list",
               "default": "auto"},
    "again": {"true": "on", "yes": "on", "show": "on", "false": "off", "no": "off", "hide": "off"},
    "follow": {"true": "on", "yes": "on", "show": "on", "false": "off", "no": "off", "hide": "off"},
    "reply": {"true": "on", "yes": "on", "show": "on", "false": "off", "no": "off", "hide": "off"},
    "side": {"true": "on", "yes": "on", "show": "on", "false": "off", "no": "off", "hide": "off"},
    "prices": {"off": "none", "no": "none", "shop pages": "pages", "shops": "pages",
               "serp api": "serpapi"},
}


def normalize(key: str, value) -> Optional[str]:
    """The clean value for `key`, or None when it is not one of the allowed ones."""
    if key not in CHOICES or isinstance(value, (dict, list)) or value is None:
        return None
    if isinstance(value, bool):
        value = "on" if value else "off"
    text = " ".join(str(value).strip().casefold().split())
    if text in CHOICES[key]:
        return text
    text = _ALIASES.get(key, {}).get(text, text)
    return text if text in CHOICES[key] else None


def _read() -> dict:
    try:
        raw = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def load() -> dict:
    """Only the choices the owner has saved (valid ones); {} means the defaults."""
    raw = _read()
    out = {}
    for key in KEYS:
        if key in raw and normalize(key, raw[key]) is not None:
            out[key] = normalize(key, raw[key])
    return out


def current() -> dict:
    """Every choice in force: the saved ones over the defaults. A damaged file
    reads as the defaults, never as an error."""
    return {**DEFAULTS, **load()}


def save(changes: dict) -> dict:
    """Validate and save `changes`; return `current()`. Raises ValueError for an
    unknown key or a value that is not allowed - never a quiet default."""
    if not isinstance(changes, dict) or not changes:
        raise ValueError("nothing to change")
    clean = {}
    for key, value in changes.items():
        if key not in CHOICES:
            raise ValueError(f"Answer buttons have no setting called {key}")
        got = normalize(key, value)
        if got is None:
            raise ValueError(f"{key}: not one of {', '.join(CHOICES[key])}")
        clean[key] = got
    target = path()
    with _LOCK:
        try:
            doc = _read()
            doc.update(clean)
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp, target)
        except OSError as exc:
            raise ValueError(f"the answer button settings could not be saved: {exc}") from exc
    return current()


def label(key: str, value: str) -> str:
    return LABELS.get(key, {}).get(str(value), str(value))


def said(key: str, value: str) -> str:
    """The one sentence a change answers with, in both apps and in chat."""
    title = LABELS[key]["title"]
    return f"Done - {title}: {label(key, value)}."


def note_text(prefs: Optional[dict] = None) -> str:
    """What the model is told about choices, or "" (the default: nothing at all).

    Empty when buttons are off, and when count, detail, pick and often are all
    on auto - so an owner who changed nothing sends the same bytes as before."""
    p = prefs if isinstance(prefs, dict) else current()
    if p.get("show") == "off":
        return ""
    parts = [_NOTES[(k, p.get(k))] for k in _NOTE_ORDER if (k, p.get(k)) in _NOTES]
    if not parts:
        return ""
    return " ".join(parts + [_LIST_SHAPE])


def state() -> dict:
    """What both apps draw: each choice's title, its options in plain words, and
    the one in force."""
    cur = current()
    return {"ok": True, "title": TITLE, "detail": DETAIL, "defaults": dict(DEFAULTS),
            "settings": [{"key": k, "title": LABELS[k]["title"], "value": cur[k],
                          "choices": [{"id": v, "label": LABELS[k][v]} for v in CHOICES[k]]}
                         for k in KEYS],
            "follow_ups": [dict(f) for f in FOLLOW_UPS],
            **cur}


def handle_set(body) -> tuple:
    """(ok, said) for ONE or more changes - the route and the chat both use it."""
    try:
        now = save(body)
    except ValueError as exc:
        return False, f"Not changed - {exc}."
    keys = list(body)
    if len(keys) == 1:
        return True, said(keys[0], now[keys[0]])
    return True, "Saved. Your next answers will use these."


def needs_input(chats: Optional[list] = None, prefs: Optional[dict] = None) -> dict:
    """The kept chats whose last message is Atlas asking something, newest
    first. `chats` (tests) is `jarvis_chat_log.last_answers`'s list."""
    p = prefs if isinstance(prefs, dict) else _prefs_or_defaults()
    out = {"ok": True, "items": [], "count": 0, "hidden": False, "why": ""}
    if p.get("show") == "off":
        out["why"] = "Question cards are off (Settings, Answer buttons)."
        return out
    if chats is None:
        try:
            import jarvis_chat_log
            got = jarvis_chat_log.last_answers(limit=NEEDS_CHATS, days=NEEDS_DAYS)
        except Exception as exc:                          # noqa: BLE001 - words, never a 500
            out["why"] = f"Chat history could not be read ({type(exc).__name__})."
            return out
        out["hidden"] = bool(got.get("hidden"))
        out["why"] = str(got.get("why") or "")
        chats = got.get("chats") or []
    for chat in chats:
        buttons = buttons_for(str(chat.get("text") or ""), prefs=p)
        if not buttons:
            continue
        out["items"].append({"id": chat.get("id"), "title": chat.get("title") or "",
                             "at": int(chat.get("at") or 0),
                             "question": buttons.get("question") or "", "buttons": buttons})
    out["count"] = len(out["items"])
    return out


def handle_get(route: str, query: str = "") -> tuple:
    if route == NEEDS_PATH:
        return 200, needs_input()
    if route != STATE_PATH:
        return 404, {"ok": False, "error": "not_found"}
    return 200, state()


def handle_post(route: str, body: object) -> tuple:
    """POST /api/answer-buttons {"<key>": "<value>", ...} -> (200, state + said)."""
    if route != STATE_PATH:
        return 404, {"ok": False, "error": "not_found"}
    if not isinstance(body, dict) or not body:
        return 400, {"ok": False, "error": "bad_body",
                     "message": "send a JSON object with one of: " + ", ".join(KEYS)}
    ok, words = handle_set(body)
    if not ok:
        return 400, {"ok": False, "error": "bad_value", "message": words}
    out = state()
    out["said"] = words
    return 200, out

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


#: A question that asks for more than one of the options.
_MULTI = re.compile(
    r"\bwhich ones\b|\ball that apply\b|\bone or (?:more|several)\b|\bany of (?:these|them|those)\b"
    r"|\b(?:pick|choose|select|tick)\s+(?:any|all|as many|several|more than one)\b",
    re.IGNORECASE)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", _MARKUP.sub("", text)).strip()


def _option_label(item: str) -> Optional[str]:
    """The words a button shows (and sends) for one list item, or None when
    the item is not a short choice. "**Tuesday**: the quiet day" -> "Tuesday";
    "Tuesday - the quiet day" -> "Tuesday"; a plain short item is itself. A
    "(recommended)" mark is not part of the words (see `_is_pick`)."""
    if _NOT_AN_OPTION.search(item):
        return None
    bold = _BOLD.match(item.strip())
    if bold:
        label = bold.group(1) or bold.group(2) or ""
    else:
        label = re.split(r":\s|\s[-–—]\s(?!\s*recommended\s*$)", item, maxsplit=1)[0]
    label = _PICK_MARK.sub(" ", _clean(label)).strip().rstrip(":.,;")
    if not label or len(label) > MAX_OPTION_CHARS:
        return None
    return label


def _description(item: str) -> str:
    """What one list item says after its name, for under the choice ("" when
    the item is only a name)."""
    text = item.strip()
    bold = _BOLD.match(text)
    if bold:
        rest = text[bold.end():]
    else:
        parts = re.split(r":\s|\s[-–—]\s(?!\s*recommended\s*$)", text, maxsplit=1)
        rest = parts[1] if len(parts) > 1 else ""
    rest = _PICK_MARK.sub(" ", _clean(rest)).strip().lstrip(":-–—,. ").strip()
    if len(rest) > MAX_DESC_CHARS:
        rest = rest[:MAX_DESC_CHARS - 1].rstrip() + "\u2026"
    return rest


def _question(line: str) -> str:
    """The card's heading: the whole line that asks (a one-line question, maybe
    with "Pick any." after it), cut to a card's width."""
    return _clean(line)[:MAX_QUESTION_CHARS]


def _is_pick(item: str) -> bool:
    """Did the answer mark this item as its own pick ("(recommended)")?"""
    head = re.split(r":\s", _clean(item), maxsplit=1)[0]
    return bool(_PICK_MARK.search(head))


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
    found = {"kind": "choices", "options": labels}
    question = _question(lines[-1] if question_after else lines[start - 1])
    if question:
        found["question"] = question
        if _MULTI.search(question):
            found["multi"] = True
    descriptions = [_description(it) for it in items]
    if any(descriptions):
        found["descriptions"] = descriptions
    picks = [i for i, it in enumerate(items) if _is_pick(it)]
    if len(picks) == 1:
        found["pick"] = picks[0]
    return found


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


def buttons_for(text: str, *, spoken: bool = False, crisis: bool = False,
                prefs: Optional[dict] = None) -> Optional[dict]:
    """The buttons for the end of one finished answer, or None.

    None for a spoken answer (the owner is talking, not tapping), a crisis
    answer (nothing in it may look like a shortcut), when the owner turned the
    buttons off, and any answer that does not end by asking something with an
    obvious set of answers. Choices win over a number, and a number over a
    plain yes or no. `prefs` is the owner's choices (read fresh when None)."""
    if spoken or crisis or not isinstance(text, str):
        return None
    p = prefs if isinstance(prefs, dict) else _prefs_or_defaults()
    if p.get("show") == "off":
        return None
    found = _raw_buttons(text)
    if not found:
        return None
    if p.get("kinds") == "choices" and found["kind"] != "choices":
        return None
    if found["kind"] == "choices":
        if p.get("pick") == "none":
            found.pop("pick", None)
        if p.get("other", "on") == "on":
            found["other"] = OTHER_LABEL
    if p.get("layout") in ("row", "list"):
        found["layout"] = p["layout"]
    return found


def _prefs_or_defaults() -> dict:
    try:
        return current()
    except Exception:                                    # noqa: BLE001
        return dict(DEFAULTS)


#: "Want to compare them or check wall chargers?" (2026-12-27): two next
#: steps offered in one sentence become two buttons.
_EITHER = re.compile(
    r"^(?:so\s+)?(?:(?:do\s+you\s+)?want(?:\s+me)?\s+to|would\s+you\s+like(?:\s+me)?\s+to|"
    r"should\s+i|shall\s+i)\s+(?P<a>[^,?]{3,70}?),?\s+or\s+(?P<b>[^,?]{3,70}?)\?$",
    re.IGNORECASE)


def _either(question: str) -> Optional[list]:
    m = _EITHER.match(question.strip())
    if not m:
        return None
    options = []
    for part in (m.group("a"), m.group("b")):
        part = part.strip()
        # Two verbs and something each: "compare them", "check chargers". A
        # lone "not" or a number range is a yes-or-no question, not two steps.
        if len(part.split()) < 2 or part.lower().startswith(("not ", "no ")) \
                or _NOT_AN_OPTION.search(part):
            return None
        options.append(part[0].upper() + part[1:])
    return options


def _raw_buttons(text: str) -> Optional[dict]:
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
        return {**found, "question": question[:MAX_QUESTION_CHARS]}
    either = _either(question)
    if either:
        return {"kind": "choices", "options": either,
                "question": question[:MAX_QUESTION_CHARS]}
    if _CONFIRM.match(question):
        return {"kind": "confirm", "question": question[:MAX_QUESTION_CHARS],
                "yes": YES_LABEL, "no": NO_LABEL,
                "send_yes": SEND_YES, "send_no": SEND_NO}
    return None


def stream_line(text: str, *, spoken: bool = False, crisis: bool = False,
                prefs: Optional[dict] = None) -> bytes:
    """The bytes to write into an SSE stream for this answer: the comment line
    and its blank line, or nothing at all."""
    found = buttons_for(text, spoken=spoken, crisis=crisis, prefs=prefs)
    if not found:
        return b""
    body = json.dumps(found, ensure_ascii=False, separators=(",", ":"))
    return (STREAM_MARK + body + "\n\n").encode("utf-8")
