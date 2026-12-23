"""jarvis_prompt_coach.py - "Coach this": what is missing from a prompt.

The owner asked, 2026-10-08: *"Are there any GitHub repos that would help me
write better prompts and give me feedback? I'd like to integrate this as a
feature I can turn off and on in Jarvis."* The four libraries they were
offered are all rejected, with the evidence in
`docs/PROMPT-COACH-DESIGN.md`; the one that matters is that `promptimal`
requires an OpenAI API key and has no local-model support, so adopting it
would send the owner's own words to OpenAI - rule 1 broken. This module does
the job with the model already on the PC, and adds no dependency at all.

WHAT IT IS. The owner writes a question and presses **Coach this**. This module
reads that question (and, by the owner's decision of 2026-10-08, the last few
turns of the conversation, so "it" and "that" have an antecedent) and returns a
strict JSON critique: a score, up to four things that are missing, questions it
would have to ask, and one rewritten prompt. Both apps then offer "Send mine"
and "Send the suggestion".

FOUR SETTINGS (the owner, 2026-10-09). The single on/off switch was not
enough: *"make sure it's effective and has multiple settings, including an
enable and disable."* So beside `enabled` there are four, in `SETTINGS` below -
**when it speaks up** (only when the prompt is genuinely weak, or whenever it
has anything to say), **how blunt it is**, **what it coaches on** (shape only,
or content too), and **per-platform behaviour** (whether the phone behaves the
same as the PC or stays quieter). Every one of them defaults to today's
behaviour, and every one is applied in ONE place (`parse` for the screen's half,
`prompt_for` for the model's) so the two apps cannot end up with different
rules.

The per-AI notes ("which AI is this for") that came with them were removed on
2026-12-23, the owner's decision: neither app ever sent a target.

WHAT IT IS NOT, and this is the part that must not drift:

* **It never sends anything.** It returns text. The owner sends either their
  own words or the suggestion, by pressing a button. There is no
  improve-and-send, and no mode where the coach is in the path of every
  message - the owner chose the button, with this switch as the master switch.
* **It approves nothing and acts on nothing.** No tool runs and no file of
  the owner's is touched. A critique is advice, never a decision, and the score
  is never a gate: a 1 out of 10 is still sendable. The ONE card this module can
  raise is for `counts_as_mine` (2026-12-23): turning on "a sent suggestion
  counts as my words" lets Atlas learn from words the coach wrote, so it asks.
* **It never leaves the PC.** The model is found the house way, and the address
  is checked with `jarvis_auto_learn.check_local_model()` **before** the
  request is built - `jarvis_entities.py`'s shape, and the check fails closed.
* **Nothing is kept.** The prompt, the critique and the score are not written
  to chat history, not saved as a fact, not learned from and not counted. The
  words are the owner's own, and the critique is not a fact about them.
* **It is off until the owner turns it on.** `enabled()` reads a file and fails
  to off - missing, unreadable, malformed or not-a-bool all mean off.

WHY THE JUDGE IS WEAK, SAID PLAINLY. The model is an 8B one on the owner's own
PC. It is a mediocre prompt critic: it will miss things a strong model catches
and will sometimes be confidently wrong. That is the reason for the button
rather than an interceptor, and for "a critique with nothing to say is a valid
answer" below. The app's own line under the switch says so.

NO NEW DEPENDENCY, AND NOTHING CLEVER. Standard library only. The one HTTP call
goes through jarvis_local_http.urlopen (the helper that ignores a proxy) and
the model name comes from jarvis_sensitive.learner_model(), so nothing is
hardcoded here.

WHAT IT IS GIVEN, AND WHAT IT IS NOT (measured 2026-10-16)

`prompt_for()` builds ONE prompt, in three parts: the base `PROMPT` above; the
four settings, as instructions; and **the last `MAX_TURNS` (6) turns of the
conversation verbatim, then the owner's question last** (`_turns`). That is the
whole of it. The active project, the names of the owner's documents and the
list of enabled tools are NOT in it.

A session on 2026-10-16 was asked to add them as a small "context header", and
measured before changing anything:

  * **"the recent turn topic" was ALREADY COVERED, and richer** - the six real
    turns are sent, not a summary of them. A topic field would carry LESS and
    add a second source of truth. Dropped on purpose; do not re-add it.
  * The other three fields are genuinely absent. A realistic header (one
    project name, five document names, six tool names) is 195 characters,
    about **48 tokens** - **6.5%** of this prompt, which is 2988 characters /
    about 747 tokens with four turns of history. Size is not the objection.
  * The objection is the one the project already runs on: **there is no way to
    prove on this PC that a header improves a gap.** It would take the live
    local model and a judgement of the words, prompt by prompt. A feature that
    uses an unmeasured capability stays off until THAT feature is measured, and
    the owner is not going to A/B prompts - so the header stays out.

ANY FUTURE VERSION must be exactly these THREE fields and no more: the active
project's NAME, **at most 5** document NAMES, and the enabled tools' names -
**names only, never a document's contents or a snippet**, because a watched
folder can hold hundreds of files and a list of filenames alone describes the
owner's life. And it must say plainly that the prompt leaves this module into
whatever serves the local URL: if that is Ollama, its own request logs are
outside this code's reach - the same exposure the owner's own words already
have, which is why this is not urgent and why it must not be widened casually.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable, Optional

#: The file that holds the switch, in the Jarvis settings folder. Any *.json
#: directly in that folder is picked up by the locked backup automatically
#: (jarvis_backup.py), so a new file needs no backup edit.
SETTINGS_NAME = "prompt-coach.json"

#: What the owner sees. Second person, plain, the default stated first and the
#: consequence of each direction spelled out - the house style (see
#: jarvis_search.ENABLED_DETAIL). Neither direction raises a card, and the
#: detail says why: this reads words the chat is about to send to the same
#: local model anyway, takes no action, and opens no way out of the PC.
LABEL = "Prompt coach"
DETAIL = (
    "Off (the default): nothing is read and there is no Coach this button. On: "
    "Coach this suggests a better version of your question. It never sends or "
    "changes anything by itself. It runs on your PC with a small model, so its "
    "advice can be wrong. Switching it on or off needs no approval card.")

HEADING = "Prompt coach"
BUTTON = "Coach this"
SEND_MINE = "Send mine"
SEND_SUGGESTION = "Send the suggestion"
OFF_LINE = "The prompt coach is switched off."

# --------------------------------------------------------------------------
#   The four settings (the owner's answers, 2026-10-09)
# --------------------------------------------------------------------------
#
# The owner's verdict on the single on/off switch was: *"make sure it's
# effective and has multiple settings, including an enable and disable."*
# These are the four they then chose, in their own words: "When it speaks up",
# "How blunt it is", "What it coaches on", "Per-platform behaviour". `on/off`
# stays the master switch above them and is unchanged.
#
# EVERY ONE OF THEM DEFAULTS TO TODAY'S BEHAVIOUR, so the switch the owner
# already has keeps meaning exactly what it meant before this file grew these
# - turning the coach on cannot silently change its character.
#
# Each is (key, names, default, {value: (word, line)}), and the words are the
# ONLY copy: `status()` hands them to both apps, so a screen never invents a
# choice's name or forgets one.
SETTINGS: tuple = (
    ("speaks_up", ("when it speaks up", "how often it speaks", "when the coach speaks"),
     "any",
     {"any": ("Whenever it has something to say",
              "The coach shows every gap it can see, even on a question that is "
              "already clear. This is how it has always worked."),
      "weak": ("Only when the prompt is weak",
               "A question it would score 7 or more is passed without advice - "
               "no gaps, no rewrite. Fewer interruptions, and the same advice on "
               "the questions that need it.")}),
    ("bluntness", ("how blunt it is", "how direct it is", "tone"),
     "gentle",
     {"gentle": ("A gentle nudge",
                 "The gaps are worded as suggestions, and the model is told to "
                 "keep the tone light. This is how it has always worked."),
      "direct": ("Direct about what is wrong",
                 "The same gaps, said plainly: what is wrong, and what to change. "
                 "No hedging, still no invented complaints.")}),
    ("coaches_on", ("what it coaches on", "how much it reads", "scope"),
     "shape",
     {"shape": ("Shape only - length and clarity",
                "How the question is built: one job at a time, what 'it' points "
                "at, what shape the answer should take, lengths and constraints. "
                "This is how it has always worked."),
      "content": ("Content too - missing details and the wrong task",
                  "Also whether the question asked for the right thing, and what "
                  "it left out that the answer needs.")}),
    ("platform", ("per-platform behaviour", "on my phone", "where it speaks up"),
     "same",
     {"same": ("The phone behaves the same as the PC",
               "One setting, both apps, the same advice. This is how it has "
               "always worked."),
      "quieter_phone": ("Quieter on the phone",
                        "On the phone the coach shows at most the two most important "
                        "gaps and two questions; the PC is unchanged.")}),
    # The owner's answer of 2026-12-23: whether a sent suggestion counts as
    # their own words is a choice of theirs. Turning it ON raises one approval
    # card (`request_learn`); OFF is immediate.
    ("counts_as_mine", ("does a sent suggestion count as your words",
                        "learn from suggestions"),
     "no",
     {"no": ("No - nothing is learned from it",
             "Words the coach wrote are never treated as yours, so Atlas learns "
             "nothing about you from them."),
      "yes": ("Yes - treat it as your own words (asks first)",
              "Atlas may learn facts from a suggestion you chose to send, though the "
              "coach wrote it. It never does when the question held pasted or shared "
              "text. Turning this on asks you to approve a card.")}),
)

#: The one setting that changes what Atlas may LEARN from.
LEARN_KEY = "counts_as_mine"
#: The gate's name for turning it on (jarvis-framework.toml: "ask").
LEARN_ACTION = "learning_suggestions_enable"
LEARN_CARD = (
    "Count a sent suggestion as your own words? The prompt coach wrote those words, "
    "not you. If you approve, Atlas may learn facts about you from a suggestion you "
    "chose to send. Text you pasted or shared still never counts, sensitive topics "
    "still wait for your yes, and turning this off again is instant.")
LEARN_WAITING = ("Waiting for your approval. It turns on only if you approve the card, "
                 "on your PC or phone.")

#: The value a setting falls back to when its file entry is missing or is not
#: one of the values above. Never a guess at what the owner meant.
SETTING_DEFAULTS = {key: dflt for key, _n, dflt, _v in SETTINGS}
#: Every key and every allowed value, for validation.
SETTING_KEYS = tuple(SETTING_DEFAULTS)
SETTING_CHOICES = {key: tuple(values) for key, _n, _d, values in SETTINGS}

WHOLE_PROMPT = ("The prompt is a whole, clear request. Put it back in "
                "`suggestion` as it is - do not rewrite what is already fine.")
NOTHING_WEAK = ("Nothing here was weak enough to flag. Your question is fine as "
               "it is - send it.")
NOTHING_WEAK_SHORT = "Nothing looked weak enough to flag. Send it."
#: "Only when the prompt is weak" (`speaks_up`): a question the model scores at
#: or above this is passed with no advice. 7 is the owner's own line - an
#: algorithmically-constructed question scoring 7 has one small gap at most,
#: and flagging that is the noise the setting exists to remove.
WEAK_BELOW = 7
#: "Quieter on the phone" (`platform`): how much the PHONE's screen shows -
#: the two gaps that matter most, and two questions rather than four. Notes,
#: not a shrink of the model's own answer (the PC's copy is untouched).
MAX_ISSUES_QUIET = 2
MAX_MISSING_QUIET = 2

#: The most gaps ever shown. A list of ten things wrong with a question is not
#: advice, it is a wall - and the model is not reliable enough to rank ten.
MAX_ISSUES = 4
#: How many earlier turns the critique may see. The owner's answer of
#: 2026-10-08: the last few turns, so pronouns have an antecedent, and no more.
MAX_TURNS = 6
TIMEOUT_SECONDS = 120.0
#: A question shorter than this is not worth a model call, and coaching "hi"
#: would only ever produce invented complaints.
MIN_WORDS = 3

#: The smallest context window Ollama gives a model that nothing told otherwise.
#: Used only when the PC cannot say what the loaded model has. A request longer
#: than the window is cut from the START, which is where the instructions are.
FALLBACK_WINDOW = 4096
#: Never plan for more than this, whatever is loaded: the coach needs no more.
MAX_WINDOW = 32768
#: Room for the answer: this much, plus about the length of the question (the
#: rewrite repeats it), up to the second number.
REPLY_TOKENS = 700
MAX_REPLY_TOKENS = 2000
#: The most of any ONE earlier turn that is sent, in characters.
MAX_TURN_CHARS = 1500
TOO_LONG = ("That question is too long for the coach on this PC's model. Send it as "
            "it is, or coach a shorter part of it.")
CUT_OFF = ("The answer was cut off before the coach finished, so there is nothing to "
           "show. Try a shorter question.")
REWRITE_DROPPED = ("The rewrite did not stick to your question, so it is not offered. "
                   "The advice above is still here.")

#: Ollama is given this as `format`, so the shape is constrained while it
#: decodes rather than parsed hopefully afterwards. This is the house norm -
#: every shipped module declares its own SCHEMA - and `jarvis_entities.py` is
#: the smallest module to copy the surrounding call from.
SCHEMA = {
    "type": "object",
    "properties": {
        "score": {"type": "integer", "minimum": 1, "maximum": 10},
        "clear": {"type": "boolean"},
        "issues": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"what": {"type": "string"},
                               "why": {"type": "string"},
                               "fix": {"type": "string"}},
                "required": ["what", "why", "fix"],
            },
        },
        "missing": {"type": "array", "items": {"type": "string"}},
        "suggestion": {"type": "string"},
    },
    "required": ["score", "clear", "issues", "missing", "suggestion"],
}

PROMPT = """You are checking ONE question a person is about to send to their \
own assistant. You are not answering it. You are telling them what is missing \
from it, so they can decide whether to improve it before sending.

The checks, in the order that matters:
1. WHAT IS IT ACTUALLY ASKING FOR? A question with more than one job in it, or \
with no clear ask, is the most common problem.
2. REFERENCES. Does it say "it", "that", "the file" with nothing to point at?
3. OUTPUT. Does it say what shape the answer should take - a list, a table, a \
short paragraph, a number - when that would change the answer?
4. CONSTRAINTS. Length, tone, what to leave out, what to do if it cannot.
5. ASSUMPTIONS. Anything it takes for granted that might be wrong.
6. EDGE CASES. What should happen when the answer is empty, missing or fails.

Be honest, not flattering. If the question is already clear, say so: set \
`clear` to true, keep `issues` empty, and put the question back almost \
unchanged in `suggestion`. INVENTING A COMPLAINT IS A FAILURE - an empty \
`issues` with `clear` true is a correct and expected answer.

Never add facts you were not given. Never answer the question. Never write \
more than four issues, and prefer the two that matter most. Each `fix` must be \
the smallest change that solves it.

Reply with JSON only, exactly this shape:
{"score": 1-10, "clear": true|false,
 "issues": [{"what": "...", "why": "...", "fix": "..."}],
 "missing": ["a question you would have to ask to do this well"],
 "suggestion": "the same request, rewritten"}

The question, and the few turns before it:

"""


class Refused(ValueError):
    """A plain-sentence refusal. str() is the reason, in words."""


# --------------------------------------------------------------------------
#   The switch
# --------------------------------------------------------------------------
_S_LOCK = threading.Lock()
_DAMAGED = ("The prompt coach's setting file could not be read, so the prompt "
            "coach stays off.")


def _config_dir() -> Path:
    """The Jarvis settings folder, the same one every other module uses:
    jarvis_framework's own answer first, then the environment, then the
    default. Read-only here - this module never creates it."""
    try:
        import jarvis_framework
        return Path(jarvis_framework.CONFIG_DIR)
    except Exception:
        pass
    for name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
        raw = os.environ.get(name)
        if raw:
            return Path(raw)
    return Path.home() / ".openjarvis"


def settings_path() -> Path:
    """prompt-coach.json in the Jarvis settings folder."""
    return _config_dir() / SETTINGS_NAME


def choices() -> dict:
    """The four settings as they stand, each validated against its own list.

    A key that is missing, or holds a value that is not one of that key's
    values, falls back to ITS OWN DEFAULT (`SETTING_DEFAULTS`) - today's
    behaviour - rather than to a guess at what the owner meant. So a damaged
    or half-written file can never move the coach somewhere the owner never
    chose."""
    try:
        doc = json.loads(settings_path().read_text(encoding="utf-8"))
    except Exception:
        doc = {}
    if not isinstance(doc, dict):
        doc = {}
    out = {}
    for key, _names, dflt, values in SETTINGS:
        got = doc.get(key)
        out[key] = got if isinstance(got, str) and got in values else dflt
    return out


def setting() -> dict:
    """{"on": bool, "why": str, ...the four settings}. No file: off, the
    default. Unreadable, not JSON, or `enabled` not a bool: off, and `why` says
    so - never a bare False. The four settings are keys beside `on`, so a
    caller that only reads `on` and `why` is unaffected by them."""
    try:
        raw = settings_path().read_text(encoding="utf-8")
    except FileNotFoundError:
        out = {"on": False, "why": ""}
        out.update(SETTING_DEFAULTS)
        return out
    except OSError as exc:
        out = {"on": False, "why": f"The prompt coach's setting file could not "
                                    f"be read ({type(exc).__name__}), so it stays off."}
        out.update(SETTING_DEFAULTS)
        return out
    try:
        doc = json.loads(raw)
        if not isinstance(doc, dict):
            raise ValueError
    except Exception:
        out = {"on": False, "why": _DAMAGED}
        out.update(SETTING_DEFAULTS)
        return out
    on = doc.get("enabled", False)
    if not isinstance(on, bool):
        out = {"on": False, "why": _DAMAGED}
        out.update(SETTING_DEFAULTS)
        return out
    out = {"on": bool(on), "why": ""}
    for key, _names, dflt, values in SETTINGS:
        got = doc.get(key)
        out[key] = got if isinstance(got, str) and got in values else dflt
    return out


def enabled() -> bool:
    """What every caller asks. Fails to off."""
    try:
        return setting()["on"] is True
    except Exception:
        return False


def _write(doc: dict) -> None:
    """The one writer. Atomic, under a lock, like every other setting here."""
    with _S_LOCK:
        path = settings_path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(json.dumps(doc), encoding="utf-8")
            os.replace(tmp, path)
        except OSError as exc:
            raise Refused(f"The prompt coach's setting could not be saved "
                          f"({type(exc).__name__}).")


def _on_disk() -> dict:
    """The file as it is, for a read-modify-write. Never raises: a file that
    cannot be read is treated as empty, so a bad file is REPAIRED by the next
    change rather than blocking it."""
    try:
        doc = json.loads(settings_path().read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except Exception:
        return {}


def set_enabled(on: bool) -> dict:
    """Write the master switch. Both directions are instant: nothing about this
    feature opens a way out of the PC, takes an action or loosens a rule, so
    neither direction asks. The four settings are kept as they were."""
    doc = _on_disk()
    doc["enabled"] = bool(on)
    doc["changed"] = time.time()
    _write(doc)
    return dict(setting(), ok=True)


# --------------------------------------------------------------------------
#   "Does a sent suggestion count as your words?" - ON is one approval card
# --------------------------------------------------------------------------
# The shape of jarvis_auto_learn's three switches: ON raises one card and
# answers "waiting" at once; only a person's yes on tier "ask" turns it on.
# OFF is immediate, never a card, and withdraws a waiting one.
_CARD_LOCK = threading.Lock()
_CARD: dict = {"pending": None}


def suggestions_count_as_mine() -> bool:
    """What jarvis_auto_learn asks about a turn tagged "suggestion". Fails to
    False - the coach's words are not the owner's unless they said so."""
    try:
        return choices().get(LEARN_KEY) == "yes"
    except Exception:
        return False


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _tier(action: str) -> str:
    try:
        import jarvis_framework
        return str(jarvis_framework.action_tier(action))
    except Exception as exc:
        return f"unreadable ({type(exc).__name__})"


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-coach-card", daemon=True).start()


def _save_choice(name: str, want: str) -> None:
    doc = _on_disk()
    doc[name] = want
    doc["changed"] = time.time()
    _write(doc)


def _decide_learn(card: object, gate: Callable, tier_of: Callable) -> None:
    try:
        v = gate(LEARN_ACTION, {"text": LEARN_CARD, "what":
                                "count a sent suggestion as your own words",
                                "leaves_this_pc": False}, LEARN_CARD)
        yes = (getattr(v, "tier", "") == "ask" and tier_of(LEARN_ACTION) == "ask"
               and getattr(v, "allowed", False) is True
               and getattr(v, "outcome", "approved") in (None, "approved"))
    except Exception:
        yes = False
    with _CARD_LOCK:
        # Turned off (or asked again) while the card waited: it changes nothing.
        if _CARD["pending"] is not card:
            return
        _CARD["pending"] = None
        if yes:
            try:
                _save_choice(LEARN_KEY, "yes")
            except Refused:
                pass


def set_learn(on: bool, *, gate: Optional[Callable] = None,
              tier_of: Optional[Callable] = None,
              spawn: Optional[Callable] = None) -> dict:
    tier_of = tier_of or _tier
    if not on:
        with _CARD_LOCK:
            _CARD["pending"] = None
            _save_choice(LEARN_KEY, "no")
        return dict(status(), ok=True)
    if suggestions_count_as_mine():
        return dict(status(), ok=True, message="It is already on.")
    tier = tier_of(LEARN_ACTION)
    if tier != "ask":
        raise Refused(f"{LEARN_ACTION} is tier {tier!r} in jarvis-framework.toml; "
                      "turning this on needs a person to say yes, so it must be 'ask'")
    with _CARD_LOCK:
        card = None if _CARD["pending"] else object()
        if card is not None:
            _CARD["pending"] = card
    if card is not None:
        try:
            (spawn or _spawn)(lambda: _decide_learn(card, gate or _gate, tier_of))
        except Exception:
            with _CARD_LOCK:
                _CARD["pending"] = None
            raise Refused("The approval card could not be raised, so it stayed off.")
    return dict(status(), ok=True, waiting=True, message=LEARN_WAITING)


def set_choice(key: object, value: object) -> dict:
    """Write ONE of the settings. Same rules as the master switch: at
    once, no card, either direction - none of the four opens a way out of the
    PC, takes an action, or changes what the coach is allowed to READ. The one
    exception is `LEARN_KEY`: turning it ON goes through `set_learn`.

    A key that is not one of the four, or a value that is not one of that key's
    values, is REFUSED in words rather than guessed at: guessing here would
    mean "your setting moved" when it did not. The reason names the real
    choices, taken from `SETTINGS` - the one place they are written."""
    name = str(key or "")
    row = next((r for r in SETTINGS if r[0] == name), None)
    if row is None:
        raise Refused("The prompt coach has no setting called "
                      f"\"{name}\". It has: {', '.join(SETTING_KEYS)}.")
    want = str(value or "")
    values = row[3]
    if want not in values:
        raise Refused(f"\"{want}\" is not one of the choices for {row[0]}; it "
                      f"has: {', '.join(values)}.")
    if name == LEARN_KEY:
        return set_learn(want == "yes")
    _save_choice(name, want)
    return dict(status(), ok=True)


# --------------------------------------------------------------------------
#   The model
# --------------------------------------------------------------------------
def _model() -> tuple:
    """(url, model) the house way, or (None, None). Never raises: this is the
    same shape jarvis_entities.py, jarvis_widgets.py and jarvis_tidy.py use."""
    try:
        import jarvis_sensitive
        url, model = jarvis_sensitive.learner_model()
    except Exception:
        return (None, None)
    if not url or not model:
        return (None, None)
    return (str(url), str(model))


NOT_HERE = ("Atlas could not confirm the coach's model is on this PC, so nothing was "
            "sent.")


def _local_check(url: str, model: str) -> str:
    """The mandatory gate before anything is sent. "" means the address is
    this PC; anything else is the plain sentence to show instead. Fails closed:
    if the checker cannot be imported, nothing is sent."""
    try:
        import jarvis_auto_learn
        why = jarvis_auto_learn.check_local_model(url, model)
        return NOT_HERE if why else ""
    except Exception:
        return NOT_HERE


def _loaded_window(url: str, model: str) -> int:
    """The context window the model is loaded with now, from Ollama on this PC
    (/api/ps). FALLBACK_WINDOW when it cannot say. Never raises."""
    import urllib.request
    try:
        req = urllib.request.Request(str(url).rstrip("/") + "/api/ps")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=2.0) as r:
            doc = json.loads(r.read().decode("utf-8") or "{}")
        wanted = {str(model), f"{model}:latest"}
        for row in doc.get("models") or ():
            got = row.get("context_length")
            if isinstance(got, int) and got > 0 and (
                    row.get("name") in wanted or row.get("model") in wanted):
                return min(got, MAX_WINDOW)
    except Exception:
        pass
    return FALLBACK_WINDOW


def _tokens(text: str) -> int:
    """A careful guess at how many tokens `text` is: three English characters
    each, and one for every character outside ASCII."""
    other = sum(1 for c in text if ord(c) > 127)
    return (len(text) - other) // 3 + other + 1


def _ask(url: str, model: str, prompt: str,
         num_predict: int = REPLY_TOKENS) -> Optional[str]:
    """One non-streamed answer from the local model, or None. Standard library
    plus jarvis_local_http (which is the helper that ignores a proxy)."""
    import urllib.error
    import urllib.request

    body = {"model": model, "prompt": prompt, "stream": False, "format": SCHEMA,
            "think": False, "options": {"temperature": 0.1, "num_predict": num_predict}}
    req = urllib.request.Request(str(url).rstrip("/") + "/api/generate",
                                 data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        try:
            import jarvis_local_http
            resp = jarvis_local_http.urlopen(req, TIMEOUT_SECONDS)
        except ImportError:
            resp = urllib.request.build_opener(
                urllib.request.ProxyHandler({})).open(req, timeout=TIMEOUT_SECONDS)
        with resp as r:
            out = json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        if exc.code == 400 and "think" in body:
            body.pop("think", None)
            try:
                resp = urllib.request.build_opener(
                    urllib.request.ProxyHandler({})).open(
                        urllib.request.Request(
                            str(url).rstrip("/") + "/api/generate",
                            data=json.dumps(body).encode("utf-8"), method="POST",
                            headers={"Content-Type": "application/json"}),
                        timeout=TIMEOUT_SECONDS)
                with resp as r:
                    out = json.loads(r.read().decode("utf-8") or "{}")
            except Exception:
                return None
        else:
            return None
    except Exception:
        return None
    if isinstance(out, dict) and out.get("done_reason") == "length":
        raise Refused(CUT_OFF)
    text = out.get("response") if isinstance(out, dict) else None
    return text if isinstance(text, str) else None


# --------------------------------------------------------------------------
#   Reading the answer
# --------------------------------------------------------------------------
def _clean(text: str) -> str:
    """Strip a ```json fence and any stray prose around one JSON object."""
    text = (text or "").strip()
    text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
    text = re.sub(r"\s*```$", "", text).strip()
    if not text.startswith("{"):
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            text = text[start:end + 1]
    return text


def parse(raw: object, *, speaks_up: str = "any", bluntness: str = "gentle",
          coaches_on: str = "shape", platform: str = "same") -> dict:
    """The critique, or Refused. Every field is checked for type, and the
    lists are trimmed to what the screen can show. A missing or malformed
    field is a refusal, never a half-filled card.

    The four settings are applied HERE, in one place, so both apps get the same
    answer and neither has to re-implement a rule:

    * `speaks_up` "weak" drops the advice for anything the model itself scored
      `WEAK_BELOW` or better - `advice_given` says which happened, so the
      screen can say "nothing to flag" instead of showing a list of nothing.
    * `platform` "quieter_phone" trims the screen's load (`MAX_ISSUES_QUIET`,
      `MAX_MISSING_QUIET`). The advice itself is not weakened: the same gaps
      are found, and the two that matter most are the ones shown.
    * `bluntness` and `coaches_on` are stated in the MODEL'S OWN prompt
      (`prompt_for`), which is where they can actually change the words."""
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", "replace")
    if not isinstance(raw, str):
        raise Refused("The prompt coach did not get an answer it could read.")
    try:
        doc = json.loads(_clean(raw))
    except Exception:
        if raw.strip().startswith("{") and not raw.strip().endswith("}"):
            raise Refused(CUT_OFF)
        raise Refused("The prompt coach's answer was not readable JSON.")
    if not isinstance(doc, dict):
        raise Refused("The prompt coach's answer was not the shape it should be.")

    score = doc.get("score")
    if not isinstance(score, int) or isinstance(score, bool):
        raise Refused("The prompt coach's answer had no score.")
    score = max(1, min(10, score))

    raw_issues = doc.get("issues")
    if not isinstance(raw_issues, list):
        raise Refused("The prompt coach's answer had no list of gaps.")
    limit = MAX_ISSUES_QUIET if platform == "quieter_phone" else MAX_ISSUES
    issues = []
    for item in raw_issues:
        if not isinstance(item, dict):
            continue
        what = item.get("what")
        if not isinstance(what, str) or not what.strip():
            continue
        issues.append({"what": what.strip(),
                       "why": str(item.get("why") or "").strip(),
                       "fix": str(item.get("fix") or "").strip()})
        if len(issues) >= limit:
            break

    raw_missing = doc.get("missing")
    missing = [str(m).strip() for m in raw_missing
               if isinstance(m, str) and m.strip()] if isinstance(raw_missing, list) else []
    if platform == "quieter_phone":
        missing = missing[:MAX_MISSING_QUIET]

    suggestion = doc.get("suggestion")
    if not isinstance(suggestion, str):
        suggestion = ""

    # `clear` is the model's own answer to "is this already fine?", and the
    # screen leans on it - but a model that says "clear" while listing four
    # gaps is contradicting itself, and the gaps are the more useful half.
    clear = doc.get("clear") is True and not issues

    # "Only when the prompt is weak": a question the model itself scored at or
    # above WEAK_BELOW is passed with no advice at all. This happens BEFORE
    # `clear` is decided, and it is what `advice_given` reports - so turning
    # this setting on is visible on screen rather than being a promise in a
    # settings paragraph.
    advice_given = True
    if speaks_up == "weak" and score >= WEAK_BELOW:
        issues, missing, advice_given = [], [], False
        clear = True
        suggestion = ""

    return {"score": score, "clear": clear, "issues": issues,
            "missing": missing, "suggestion": suggestion.strip(),
            "advice_given": advice_given,
            "said": "" if advice_given else NOTHING_WEAK}


#: Words that say nothing about WHAT a question is about.
_SMALL_WORDS = frozenset((
    "the and for with that this these those what how why when where which who can "
    "could would should will you your our their its from into about please tell "
    "give make show does did are was were have has had not but any some all more "
    "than then them they there here just like need want using use").split())
_ANSWER_START = re.compile(
    r"^\s*(sure\b|certainly\b|absolutely\b|yes[,.!]|no[,.!]|the answer\b|here(?:'s| is| are)\b|"
    r"as an ai\b)", re.I)


def _topic_words(text: str) -> set:
    return {w[:5] for w in re.findall(r"\w+", text.lower())
            if len(w) >= 3 and w not in _SMALL_WORDS and not w.isdigit()}


def rewrite_problem(question: str, suggestion: str) -> str:
    """Why a rewrite must not be offered, or "". Plain checks only: they catch a
    rewrite that answers the question, changes the subject, loses a number or
    balloons. They cannot catch a rewrite that quietly asks something a little
    different - the owner still reads it before sending."""
    said = str(suggestion or "").strip()
    asked = str(question or "").strip()
    if not said:
        return ""
    if _ANSWER_START.match(said) and not _ANSWER_START.match(asked):
        return "it reads like an answer"
    if len(said) > max(800, 5 * len(asked) + 400):
        return "it is far longer than the question"
    kept = said.replace(",", "")
    for number in re.findall(r"\d+(?:\.\d+)?", asked.replace(",", "")):
        if number not in kept:
            return "it loses a number"
    mine = _topic_words(asked)
    if len(mine) >= 3 and len(mine & _topic_words(said)) * 3 < len(mine):
        return "it is about something else"
    return ""


# --------------------------------------------------------------------------
#   The one entry point
# --------------------------------------------------------------------------
def _turns(history: object) -> list:
    """The last few turns, as (who, text) pairs. Anything unexpected is
    dropped rather than guessed at, and the coach never sees more than the
    owner allowed."""
    out = []
    if isinstance(history, (list, tuple)):
        for item in history:
            if isinstance(item, dict):
                who, text = item.get("who"), item.get("text")
            elif isinstance(item, (list, tuple)) and len(item) == 2:
                who, text = item
            else:
                continue
            if isinstance(text, str) and text.strip():
                out.append((str(who or "?"), text.strip()))
    return out[-MAX_TURNS:]


def prompt_for(text: str, history: object = (), *, choices_in: Optional[dict] = None,
               platform: str = "same") -> str:
    """The whole prompt the local model is asked. ONE place builds it, so what
    the settings do to the model's instructions can be read and tested rather
    than inferred.

    Order: the base PROMPT, then the settings that change how it speaks, then
    the conversation, then the owner's own question last."""
    sets = dict(choices_in or {})
    prompt = PROMPT
    prompt += "\n\nHOW TO SPEAK TO THE OWNER.\n"
    if sets.get("bluntness") == "direct":
        prompt += ("Be direct. Say what is wrong and what to change, in plain "
                   "words, with no hedging and no praise. Still never invent a "
                   "complaint, and still never answer the question.\n")
    else:
        prompt += ("Be a gentle nudge. Word each gap as a suggestion rather than a "
                   "fault, and keep the tone light. Still never invent a "
                   "complaint.\n")
    if sets.get("coaches_on") == "content":
        prompt += ("Also judge the CONTENT: whether the question asks for the right "
                   "thing at all, and what it left out that an answer would need "
                   "(the data, the dates, the file, the constraint that changes the "
                   "answer).\n")
    else:
        prompt += ("Judge the SHAPE only: one job at a time, references, the output "
                   "format, length and constraints. Do not judge whether the task "
                   "itself was the right one to ask for.\n")
    if sets.get("speaks_up") == "weak":
        prompt += (f"Only speak up when the question is genuinely weak. If your own "
                   f"score would be {WEAK_BELOW} or more, return no issues at all, "
                   "an empty `missing`, and `clear` true.\n")
    if platform == "quieter_phone":
        prompt += (f"This is being read on a phone. Return at most "
                   f"{MAX_ISSUES_QUIET} issues - the two that matter most - and at "
                   f"most {MAX_MISSING_QUIET} questions.\n")

    prompt += "\nThe question, and the few turns before it:\n\n"
    for who, said in _turns(history):
        prompt += f"{who}: {said}\n"
    prompt += f"owner: {str(text or '').strip()}\n"
    return prompt


def fit_history(history: object, room: int) -> list:
    """The newest turns that fit in `room` tokens, oldest first, each cut to
    MAX_TURN_CHARS."""
    out: list = []
    for who, said in reversed(_turns(history)):
        if len(said) > MAX_TURN_CHARS:
            said = said[:MAX_TURN_CHARS].rstrip() + " [cut]"
        room -= _tokens(f"{who}: {said}\n")
        if room < 0:
            break
        out.append((who, said))
    return out[::-1]


def coach(text: str, history: object = (), *,
          ask: Optional[Callable[[str, str, str], Optional[str]]] = None,
          url: Optional[str] = None, model: Optional[str] = None,
          asker: object = None,
          window: Optional[int] = None) -> dict:
    """Critique one prompt.

    `ask` is injectable so every test in test_prompt_coach.py runs with no
    model at all - the same seam jarvis_entities.py uses. Anything wrong is a
    Refused with a plain sentence; this never raises anything else.
"""
    words = str(text or "").strip()
    if len(words.split()) < MIN_WORDS:
        raise Refused("That is too short to coach - write a little more and try again.")
    if not enabled():
        raise Refused(OFF_LINE)

    sets = choices()
    # "Quieter on the phone" applies only when the PHONE asked: the phone says so
    # in its request (`asker`), and the PC's app says nothing.
    platform = ("quieter_phone" if sets.get("platform") == "quieter_phone"
                and asker == "phone" else "same")

    if url is None or model is None:
        found_url, found_model = _model()
        url = url or found_url
        model = model or found_model
    if not url or not model:
        raise Refused("Atlas could not find the model on this PC, so there is "
                      "nothing to coach with.")

    why = _local_check(str(url), str(model))
    if why:
        raise Refused(why)

    # The request must fit the model's window, answer included: Ollama cuts an
    # over-long request from the start, which is where the instructions are.
    size = window or (_loaded_window(str(url), str(model)) if ask is None
                      else FALLBACK_WINDOW)
    reply = min(MAX_REPLY_TOKENS, REPLY_TOKENS + _tokens(words))
    bare = _tokens(prompt_for(words, (), choices_in=sets, platform=platform))
    room = size - reply - bare - 100
    if room < 0:
        raise Refused(TOO_LONG)
    prompt = prompt_for(words, fit_history(history, room), choices_in=sets,
                        platform=platform)

    caller = ask or (lambda u, m, p: _ask(u, m, p, num_predict=reply))
    raw = caller(str(url), str(model), prompt)
    if raw is None:
        raise Refused("The model on this PC did not answer, so there is no "
                      "coaching to show. Nothing was sent anywhere.")
    out = parse(raw, speaks_up=sets["speaks_up"], bluntness=sets["bluntness"],
                coaches_on=sets["coaches_on"], platform=platform)
    out["suggestion_note"] = ""
    if rewrite_problem(words, out["suggestion"]):
        out["suggestion"] = ""
        out["suggestion_note"] = REWRITE_DROPPED
    out["settings"] = {k: sets[k] for k in SETTING_KEYS}
    return out


# --------------------------------------------------------------------------
#   The route's half
# --------------------------------------------------------------------------
def handle_post(body: object) -> tuple:
    """(status, dict). The house shape: the module answers the code itself and
    jarvis_hud.py forwards the pair without mapping any exception."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "The request was not the shape it should be."}
    try:
        out = coach(body.get("text") or "",
                    body.get("history") or (),
                    ask=None, url=body.get("url"), model=body.get("model"),
                    asker=body.get("platform"))
    except Refused as exc:
        return 409, {"ok": False, "error": str(exc)}
    return 200, {"ok": True, "coach": out}


def handle_setting(body: object) -> tuple:
    """(status, dict) for POST /api/prompt/coach/setting - the switch, and the
    four settings beside it.

    `{"enabled": true|false}` moves the master switch, exactly as before.
    `{"key": "<one of the four>", "value": "<one of its values>"}` moves that
    one setting. Both may be sent together; `enabled` is applied first, so a
    request that fails on the choice has still moved the switch it named - and
    the refusal says which half failed.

    Enabled must be a real true or false, and the value must be one of the
    key's real choices. Either is refused rather than guessed at, because
    guessing here would mean "your switch moved" when it did not.
    """
    if not isinstance(body, dict):
        return 400, {"ok": False,
                     "error": "The request needs an enabled true or false."}
    if "enabled" not in body and "key" not in body:
        return 400, {"ok": False,
                     "error": "The request needs an enabled true or false."}
    if "enabled" in body:
        if not isinstance(body.get("enabled"), bool):
            return 400, {"ok": False,
                         "error": "The request needs an enabled true or false."}
        try:
            set_enabled(body["enabled"])
        except Refused as exc:
            return 409, {"ok": False, "error": str(exc)}
    if "key" in body:
        try:
            out = set_choice(body.get("key"), body.get("value"))
            return (202 if out.get("waiting") else 200), out
        except Refused as exc:
            return 409, {"ok": False, "error": str(exc)}
    return 200, status()


def status() -> dict:
    """The switch's own state, for the settings screens and for
    "is the prompt coach on?" - the same shape as jarvis_search.settings().

    It carries the four settings and their own words too (`settings_rows()`),
    so BOTH apps read every choice's name and meaning from the PC and neither
    keeps a second copy that can drift. Every key that was here before is
    still here, unchanged, so an app that only knows `on` and `why` keeps
    working."""
    out = dict(setting())
    out.update({"label": LABEL, "detail": DETAIL, "heading": HEADING,
                "button": BUTTON, "send_mine": SEND_MINE,
                "send_suggestion": SEND_SUGGESTION, "ok": True,
                "settings": settings_rows()})
    return out


def settings_rows() -> list:
    """The settings as the screens draw them: one row each, with the
    value it has now, its own name, and every choice with the words that
    explain it. The ONLY copy of those words - both apps render this."""
    now = choices()
    rows = []
    for key, names, dflt, values in SETTINGS:
        rows.append({
            "key": key,
            "name": names[0],
            "names": list(names),
            "value": now[key],
            "default": dflt,
            "choices": [{"value": v, "name": values[v][0], "detail": values[v][1]}
                        for v in values],
        })
    return rows
