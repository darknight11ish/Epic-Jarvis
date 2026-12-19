"""Atlas picks the model for each task: the 9B for quick things, the 26B for
multi-step work (the owner's ask, 2026-12-13).

THE OWNER'S WORDS. *"I want both of these options picked 1. Auto-pick with a
setting to override: Atlas sends quick one-tool requests to the 9B and
multi-step tasks to the 26B, based on its own measurements. You can turn it off
or pin a model. 2. Suggest only: Atlas says "this looks like a job for the 26B,
switch?"* and then *"Both options built"*.

TWO MODES, BOTH OFF BY DEFAULT, BOTH ROWS ON THE LIMITS SCREEN OF BOTH APPS.

* SUGGEST (`[model_pick] suggest`). When the Everyday preset (the 9B) is
  loaded and a message reads as a multi-step task, Atlas asks first: "This
  looks like a job for the 26B. Switch?" with three answers - switch to the
  26B, answer on the 9B now, or stop suggesting this. Whichever he picks, his
  ORIGINAL message is then answered (`take_replay`): he never has to type it
  again. Switching goes through the ordinary carded preset switch, exactly as
  "use the General preset" does in chat. No card to turn it on or off: it only
  asks a question.

* AUTO (`[model_pick] auto`). Atlas switches by itself: a multi-step task moves
  the chat up to the 26B; it STAYS there while he keeps working, and the next
  quick request after `idle_minutes` with nothing sent drops back to the 9B
  (0 = drop back on the very next quick request, which is "switch every
  time"). Turning it ON raises ONE card, under the Limits screen's existing
  `raise_a_limit` action - the standing-setting pattern of ARCHITECTURE section
  2: off by default, ON with one card, OFF at once, and narrow (it only ever
  moves between these TWO presets, and only when one of them is already the
  chosen preset). That card is the approval for the switches it makes, the same
  way the start-up preset's one card approves its load at every start. Every
  switch writes the presets' own receipt, so Undo works as for a click.
  `pin` (0 / 9 / 26) holds auto-pick on one model.

WHY "MOVE UP, DROP BACK WHEN IDLE" AND NOT A SWITCH PER REQUEST. The owner's
rule since 2026-11-18 is ONE preset's model loaded at a time, and a switch
reloads: the General preset's cold load was measured at 49.9 s on this PC.
Switching per request would make every change of task cost that wait, so the
default only moves when the task changes kind, and idle time decides when it
comes back. `idle_minutes = 0` is there for an owner who wants the other way.

NOT IN LIVE, NOT ON A PICTURE, NOT IN A CRISIS. A switch pauses the answer for
up to a minute; in Atlas Live that is a minute of silence, so auto-pick never
moves the model during a Live turn (Live keeps the model that is loaded). A
picture turn already has its own lane rule (jarvis_agent.choose_lane), and a
crisis turn is answered at once, never after a load.

THE EVIDENCE, NOT A GUESS. The two rows are the presets' own measured receipts
(`jarvis_presets.PRESETS`), and the reason a multi-step task goes up is the
blind battery of 2026-11-17 (docs/MODEL-TOPOLOGY.md): the 26B scored 22/24 and
the 9B 19/24, and the 9B made the only app-breaking failure - no tool call for
a two-effect instruction.

DETERMINISTIC. `classify` reads the words and nothing else: no model is asked,
nothing leaves this PC, and the same message always gets the same answer.
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

#: The two presets this feature moves between, by their ids in jarvis_presets.
#: The quick model is WHATEVER the Everyday preset runs, and the big one whatever
#: General runs: every sentence below names them from the preset's own model tag
#: (short_name), so when the Everyday preset moves to another model (the owner
#: picked Gemma 4 12B for it, 2026-12-13) auto-pick follows it with no change here.
EVERYDAY = "agentic_vision"      # qwen3.5:9b today, one card
BIG = "general"                  # gemma4:26b-a4b-it-qat today, three cards
PAIR = (EVERYDAY, BIG)

#: The rows in jarvis_limits.LIMITS. The file's table is `[model_pick]`.
SECTION = "model_pick"
#: ONE setting for how Atlas picks (the owner's pick, 2026-12-19): 0 never ask
#: or switch (you pick by hand), 1 always ask before a multi-step task, 2
#: suggest only (the starting choice), 3 pick by itself.
KEY_MODE = "model_pick_mode"
MODE_OFF, MODE_ASK, MODE_SUGGEST, MODE_AUTO = 0, 1, 2, 3
MODE_CHOICES = (MODE_OFF, MODE_ASK, MODE_SUGGEST, MODE_AUTO)
MODE_DEFAULT = MODE_SUGGEST
KEY_EVERY = "model_pick_every_time"
KEY_PIN = "model_pick_pin"
KEY_IDLE = "model_pick_idle_minutes"
KEY_MOVE_UP = "model_pick_move_up"

#: 9 = the quick model (Everyday), 26 = the big model (General). The numbers are
#: codes kept from the first build; the model each one means is the preset's own.
PIN_CHOICES = (0, 9, 26)
PIN_PRESET = {9: EVERYDAY, 26: BIG}
IDLE_DEFAULT = 10

#: What counts as hard enough to move up (the owner's "with flexibility and
#: preferences I can choose", 2026-12-14). 1 = only clear multi-step tasks,
#: 2 = the usual (the shipped rules), 3 = more often. Suggest-only uses the
#: same level, so it asks exactly when auto-pick would move.
MOVE_UP_CHOICES = (1, 2, 3)
MOVE_UP_DEFAULT = 2
#: Level 3 also treats a message over this many words as a task.
EAGER_WORDS = 30

#: Suggest mode asks at most once in this long, across every conversation, and
#: not again in a conversation where the owner said "answer on the 9B".
SPACING_SECONDS = 600
STAY_SECONDS = 1800
#: How long an asked question waits for its answer - the quick path's own
#: CHOICE_TTL (5 minutes), so the replay can never outlive the question.
REPLAY_SECONDS = 5 * 60
#: A message longer than this many words is treated as a task, not a quick ask.
LONG_WORDS = 60

#: The words a multi-step task is written in. Deliberately narrow: each one is
#: a shape the 9B was measured to drop or a plan the owner asks for by name.
_STEPS = re.compile(
    r"(?:\bthen\b.+\bthen\b)"
    r"|(?:\b(?:first|1[.)])\b.+\b(?:second|then|2[.)])\b.+\b(?:third|finally|lastly|3[.)])\b)"
    r"|\b(?:step[- ]by[- ]step|multi-?step|several steps|in steps)\b"
    r"|\b(?:make|write|draw up|build|put together) (?:me )?(?:a |an )?(?:plan|schedule|itinerary|checklist)\b"
    r"|\b(?:plan out|plan my|research|compare|investigate|troubleshoot|debug|"
    r"go through|work through|figure out|organi[sz]e)\b"
    r"|\b(?:fill (?:in|out)|log ?in to|book (?:a|me)|automate)\b",
    re.I | re.S)


#: Level 1 keeps only the shapes that are plainly several steps.
_STRICT = re.compile(
    r"(?:\bthen\b.+\bthen\b)"
    r"|(?:\b(?:first|1[.)])\b.+\b(?:second|then|2[.)])\b.+\b(?:third|finally|lastly|3[.)])\b)"
    r"|\b(?:step[- ]by[- ]step|multi-?step|several steps|in steps)\b",
    re.I | re.S)

#: Level 3 adds the asks that make a long piece of work, not a one-line answer.
_EAGER = re.compile(
    r"\b(?:write|draft) (?:me )?(?:a |an )?(?:essay|email|e-mail|letter|report|story|"
    r"post|article|summary|proposal|speech|cover letter)\b"
    r"|\b(?:summari[sz]e|analy[sz]e|review|rewrite|proofread|outline|brainstorm)\b"
    r"|\bexplain (?:how|why|in detail)\b"
    r"|\b(?:pros and cons|in detail|in depth|thorough(?:ly)?)\b",
    re.I | re.S)


@dataclass
class Verdict:
    kind: str          # "multi_step" | "quick"
    why: str           # one plain sentence, for the card, the log and a test


@dataclass
class Plan:
    target: str        # the preset id to move to
    why: str


def classify(text, level: Optional[int] = None) -> Verdict:
    """Quick one-tool request, or multi-step task? Words only; never raises.

    `level` is the owner's "what moves auto-pick up" (1 only clear multi-step
    tasks, 2 the usual, 3 more often); None reads the setting."""
    level = move_up() if level is None else level
    level = level if level in MOVE_UP_CHOICES else MOVE_UP_DEFAULT
    t = " ".join(str(text or "").split())
    if not t:
        return Verdict("quick", "there is nothing to read")
    try:
        import jarvis_quick
        parts = jarvis_quick._multi_clauses(t)
    except Exception:                                   # noqa: BLE001
        parts = []
    if len(parts) >= 2:
        return Verdict("multi_step",
                       f"the message asks for {len(parts)} separate things")
    if level == 1:
        if _STRICT.search(t):
            return Verdict("multi_step", "the message asks for a task in several steps")
        return Verdict("quick", "the message is not plainly several steps")
    if _STEPS.search(t):
        return Verdict("multi_step", "the message asks for a task in several steps")
    long_words = EAGER_WORDS if level == 3 else LONG_WORDS
    if len(t.split()) > long_words:
        return Verdict("multi_step", f"the message is longer than {long_words} words")
    if level == 3 and _EAGER.search(t):
        return Verdict("multi_step", "the message asks for a longer piece of work")
    return Verdict("quick", "the message is one short request")


# --------------------------------------------------------------------------
#   The settings: read through jarvis_limits, the one place they are written
# --------------------------------------------------------------------------

def _value(key: str, default):
    try:
        import jarvis_limits as LIM
        row = LIM.find(key)
        return default if row is None else LIM.value_of(row)
    except Exception:                                   # noqa: BLE001
        return default


def mode() -> int:
    try:
        v = int(_value(KEY_MODE, MODE_DEFAULT))
    except (TypeError, ValueError):
        return MODE_DEFAULT
    return v if v in MODE_CHOICES else MODE_DEFAULT


def mode_words(v) -> str:
    try:
        v = int(v)
    except (TypeError, ValueError):
        v = MODE_DEFAULT
    return {MODE_OFF: "never ask or switch - you pick the model",
            MODE_ASK: "always ask before a multi-step task",
            MODE_SUGGEST: "suggest the big model, switch only if you say so",
            MODE_AUTO: "pick the model by itself"}.get(v, "suggest the big model, "
                                                         "switch only if you say so")


def suggest_on() -> bool:
    """Atlas asks before a multi-step task (always ask, or suggest only)."""
    return mode() in (MODE_ASK, MODE_SUGGEST)


def always_ask_on() -> bool:
    """"Always ask": every multi-step task is asked about, with no spacing."""
    return mode() == MODE_ASK


def auto_on() -> bool:
    return mode() == MODE_AUTO


def every_time_on() -> bool:
    """"Switch every time": a quick request on the 26B goes back to the 9B at
    once, whatever the return time says (the owner's pick, 2026-12-14)."""
    return _value(KEY_EVERY, False) is True


def pin() -> int:
    try:
        v = int(_value(KEY_PIN, 0))
    except (TypeError, ValueError):
        return 0
    return v if v in PIN_CHOICES else 0


def idle_minutes() -> int:
    try:
        return max(0, int(_value(KEY_IDLE, IDLE_DEFAULT)))
    except (TypeError, ValueError):
        return IDLE_DEFAULT


def move_up() -> int:
    try:
        v = int(_value(KEY_MOVE_UP, MOVE_UP_DEFAULT))
    except (TypeError, ValueError):
        return MOVE_UP_DEFAULT
    return v if v in MOVE_UP_CHOICES else MOVE_UP_DEFAULT


def move_up_words(v) -> str:
    try:
        v = int(v)
    except (TypeError, ValueError):
        v = MOVE_UP_DEFAULT
    return {1: "only clear multi-step tasks",
            3: "more often, also for longer writing and reviews"}.get(
                v, "the usual multi-step tasks")


def pin_words(v) -> str:
    v = int(v or 0)
    if v == 9:
        return f"always {quick_name()} (Everyday)"
    if v == 26:
        return f"always {big_name()} (General)"
    return "let Atlas choose"


def idle_words(v) -> str:
    v = int(v or 0)
    if v == 0:
        return f"back to {quick_name()} on the next quick request"
    return f"back to {quick_name()} after {v} minute{'s' if v != 1 else ''} with no requests"


def active_preset() -> Optional[str]:
    try:
        import jarvis_presets
        return jarvis_presets.choice()
    except Exception:                                   # noqa: BLE001
        return None


def preset_model(preset_id: str) -> str:
    try:
        import jarvis_presets
        p = jarvis_presets.by_id(preset_id)
        return str(p.model) if p is not None else ""
    except Exception:                                   # noqa: BLE001
        return ""


def preset_window(preset_id: str) -> int:
    try:
        import jarvis_presets
        p = jarvis_presets.by_id(preset_id)
        return int(jarvis_presets._window_of(p)) if p is not None else 0
    except Exception:                                   # noqa: BLE001
        return 0


_SIZE = re.compile(r"(?<![a-z0-9.])(\d+(?:\.\d+)?)b(?![a-z0-9])", re.I)


def size_of(model: str) -> str:
    """'9B' from 'qwen3.5:9b', '26B' from 'gemma4:26b-a4b-it-qat', '12B' from
    'gemma4:12b-it-qat'; '' when the tag names no size. Reads the part after
    the colon first, so a family number ('qwen3.5', 'gemma4') is never taken."""
    m = str(model or "").strip()
    tag = m.split(":", 1)[1] if ":" in m else m
    for part in (tag, m):
        hit = _SIZE.search(part)
        if hit:
            return hit.group(1) + "B"
    return ""


def short_name(preset_id: str) -> str:
    """'the 9B': the size of the model the preset runs NOW, from its own tag."""
    size = size_of(preset_model(preset_id))
    if size:
        return f"the {size}"
    return {EVERYDAY: "the quick model", BIG: "the big model"}.get(preset_id, "that model")


def quick_name() -> str:
    return short_name(EVERYDAY)


def big_name() -> str:
    return short_name(BIG)


def load_words(preset_id: str) -> str:
    """'about 50 seconds' from the preset's own measured load, or ''."""
    try:
        import jarvis_presets
        p = jarvis_presets.by_id(preset_id)
        s = jarvis_presets.usual_load_seconds(p) if p is not None else None
    except Exception:                                   # noqa: BLE001
        s = None
    if not s:
        return ""
    s = int(round(float(s) / 10.0) * 10) or int(s)
    return f"about {s} seconds"


# --------------------------------------------------------------------------
#   Auto-pick: what to move to, if anything
# --------------------------------------------------------------------------

_STATE = {"last_request": None, "asked_at": None}
_STAY: dict = {}          # conversation -> when "answer on the 9B" was said
_REPLAY: dict = {}        # conversation -> {"at", "content", "provenance"}
_LOCK = threading.Lock()


def plan(text, *, now: Optional[float] = None, live: bool = False,
         note: bool = True, active: Optional[str] = None) -> Optional[Plan]:
    """The preset auto-pick would move to for this message, or None.

    None whenever auto-pick is off, the chosen preset is not one of the two,
    the turn is a Live turn, or the right model is already loaded. `note`
    records this request's time (the idle clock) - a test can leave it off."""
    now = time.time() if now is None else now
    last = _STATE["last_request"]
    if note:
        _STATE["last_request"] = now
    if not auto_on() or live:
        return None
    here = active_preset() if active is None else active
    if here not in PAIR:
        return None
    pinned = PIN_PRESET.get(pin())
    if pinned:
        if pinned != here:
            return Plan(pinned, f"auto-pick is pinned to {short_name(pinned)}")
        return None
    verdict = classify(text)
    if verdict.kind == "multi_step":
        if here == BIG:
            return None
        return Plan(BIG, verdict.why)
    if here == EVERYDAY:
        return None
    wait = 0 if every_time_on() else idle_minutes() * 60
    if wait == 0 or last is None or now - last >= wait:
        return Plan(EVERYDAY, "a quick request after a quiet spell")
    return None


def switch(target: str, *, apply: Optional[Callable[[str], tuple]] = None) -> tuple:
    """Move to `target` for auto-pick. (ok, sentence). One switch at a time.

    Refuses unless auto-pick is on and the target is one of the two presets -
    the same check jarvis_presets.apply_for_model_pick makes again itself."""
    if target not in PAIR:
        return False, f"Auto-pick only moves between {quick_name()} and {big_name()}."
    if not auto_on():
        return False, "Auto-pick is off, so the model was not changed."
    with _LOCK:
        if active_preset() == target:
            return True, ""
        try:
            if apply is None:
                import jarvis_presets
                apply = jarvis_presets.apply_for_model_pick
            code, out = apply(target)
        except Exception as exc:                        # noqa: BLE001 - said
            return False, (f"Atlas could not switch to {short_name(target)} "
                           f"({type(exc).__name__}), so the model already loaded answers.")
        out = out if isinstance(out, dict) else {}
        if code in (200, 202) and out.get("ok") is True and not out.get("error"):
            return True, f"Switched to {short_name(target)} for this task."
        why = str(out.get("error") or out.get("said") or "").strip()
        return False, (f"Atlas could not switch to {short_name(target)}"
                       + (f": {why}" if why else ".")
                       + " The model already loaded answers.")


# --------------------------------------------------------------------------
#   Suggest only: the question, and the message it was about
# --------------------------------------------------------------------------

def question() -> str:
    """The owner's own wording, with the big model's size as it is now."""
    return f"This looks like a job for {big_name()}. Switch?"


def should_suggest(text, conversation, *, now: Optional[float] = None,
                   active: Optional[str] = None) -> Optional[Verdict]:
    """The reason to ask, or None. Asks only on the 9B, only for a multi-step
    task, never while auto-pick is on (it would just switch), never twice in a
    conversation where he said "answer on the 9B", and at most once in
    SPACING_SECONDS."""
    now = time.time() if now is None else now
    if not suggest_on() or auto_on():
        return None
    here = active_preset() if active is None else active
    if here != EVERYDAY:
        return None
    if conversation and now - float(_STAY.get(conversation, -1e18)) < STAY_SECONDS:
        return None
    asked = _STATE["asked_at"]
    if (not always_ask_on() and asked is not None
            and 0 <= now - asked < SPACING_SECONDS):
        return None
    verdict = classify(text)
    return verdict if verdict.kind == "multi_step" else None


def options_text() -> list:
    """(label, description) for the three answers, in order."""
    wait = load_words(BIG)
    return [
        (f"Switch to {big_name()}",
         "Loads the General preset, then answers this message on it"
         + (f". Loading takes {wait}" if wait else "") + ". You approve the switch on a card."),
        (f"Answer on {quick_name()}",
         "Answers this message now on the model already loaded."),
        ("Stop suggesting this",
         f"Turns these suggestions off and answers on {quick_name()}. You can "
         "turn them back on in Settings, Limits."),
    ]


def asked(conversation, newest_message: Optional[dict], *, now: Optional[float] = None) -> None:
    """Note the question was put, and keep the message it was about."""
    now = time.time() if now is None else now
    _STATE["asked_at"] = now
    if conversation and isinstance(newest_message, dict):
        _REPLAY[conversation] = {
            "at": now, "content": newest_message.get("content"),
            "provenance": newest_message.get("provenance"), "armed": False}


def arm_replay(conversation, *, now: Optional[float] = None, stay: bool = False) -> bool:
    """He answered: the NEXT model turn in this conversation answers the
    original message. False when there is nothing to replay."""
    now = time.time() if now is None else now
    row = _REPLAY.get(conversation or "")
    if row is None or not 0 <= now - float(row["at"]) <= REPLAY_SECONDS:
        _REPLAY.pop(conversation or "", None)
        return False
    row["armed"] = True
    row["at"] = now
    if stay and conversation:
        _STAY[conversation] = now
    return True


def take_replay(messages: list, conversation, *, now: Optional[float] = None) -> list:
    """The conversation with its newest user message put back to the one the
    question was about, when he has just answered it; otherwise unchanged.

    Only the CONTENT (and its pasted mark) comes back: the answer's own other
    marks stay, so a Live answer is still a Live turn. Used once, then gone."""
    now = time.time() if now is None else now
    row = _REPLAY.get(conversation or "")
    if row is None or not row.get("armed"):
        return messages
    _REPLAY.pop(conversation, None)
    if not 0 <= now - float(row["at"]) <= REPLAY_SECONDS:
        return messages
    msgs = list(messages or [])
    for i in range(len(msgs) - 1, -1, -1):
        m = msgs[i]
        if isinstance(m, dict) and m.get("role") == "user":
            new = dict(m, content=row["content"])
            if row.get("provenance") == "pasted":
                new["provenance"] = "pasted"
            msgs[i] = new
            return msgs
    return messages


def forget(conversation=None) -> None:
    """Drop the per-conversation state (a test, or a conversation that ended)."""
    if conversation is None:
        _STAY.clear()
        _REPLAY.clear()
        _STATE.update({"last_request": None, "asked_at": None})
        return
    _STAY.pop(conversation, None)
    _REPLAY.pop(conversation, None)


# --------------------------------------------------------------------------
#   Status, in the owner's words ("is auto-pick on?")
# --------------------------------------------------------------------------

def status_words() -> str:
    auto, sug = auto_on(), suggest_on()
    if auto:
        p = pin()
        if p:
            return f"Auto-pick is on and pinned: {pin_words(p)}."
        back = (f"back to {quick_name()} on every quick request" if every_time_on()
                else idle_words(idle_minutes()))
        what = {1: "only clear multi-step tasks",
                3: "multi-step tasks and longer writing"}.get(move_up(), "multi-step tasks")
        return (f"Auto-pick is on: {what} move up to {big_name()}, and "
                f"Atlas goes {back}.")
    if sug:
        how = "every time" if always_ask_on() else "now and then"
        return (f"Auto-pick is off. Atlas asks {how}: on {quick_name()}, before a "
                f"multi-step task, whether to switch to {big_name()}.")
    return "Auto-pick and its suggestions are both off. Atlas keeps the model you chose."


def overview() -> dict:
    """What the settings say now, for a test, a status line or an app."""
    return {"mode": mode(), "suggest": suggest_on(), "auto": auto_on(), "pin": pin(),
            "idle_minutes": idle_minutes(), "every_time": every_time_on(),
            "move_up": move_up(),
            "active": active_preset(),
            "said": status_words()}
