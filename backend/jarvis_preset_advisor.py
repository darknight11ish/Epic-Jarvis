"""jarvis_preset_advisor.py - "this task would suit another preset": ONE suggestion, never a switch.

THE OWNER'S ASK (Mark, 2026-12-10): *"Can atlas intelligently recommend
switching preset models?"* This module is the thinking half. It looks at one
task (the words, how much conversation is already open) and at the preset that
is active, and either says nothing or offers ONE other preset in one line, with
the reason and the numbers that were really recorded for it.

WHAT IT NEVER DOES

  * It never switches anything. A suggestion carries the id of a preset; the
    "Switch" tap is the EXISTING preset change (`jarvis_presets.apply_from_body`,
    the `settings_choice` / `focus_preset` road), which raises its ordinary
    approval card. Nothing here loads, unloads, downloads or applies a model.
  * It never invents a number. Every figure in a "why" is read from the preset
    row's own `measured` record (`jarvis_presets.PRESETS`) or from `EVIDENCE`
    below, which is the dated benchmark record quoted from the field test. A
    model with no record is said to have none. "Better" is only ever said about
    a thing a recorded number backs.
  * It never suggests the cloud. The cloud is its own dial and its own card
    (`jarvis_presets.cloud_state`). A medical or private-looking task also never
    makes the advisor suggest anything that is not a local preset.
  * It never nags. A target the owner said "don't suggest this again" to is
    never offered again (`preset-advisor.json` in the config folder); "Not now"
    quiets that same suggestion for `SNOOZE_SECONDS` in that conversation only;
    and one suggestion is shown per conversation per `SPACING_SECONDS`.

WHAT IT LOOKS AT (all plain words, no model, no network, deterministic):

    story         a life story, memoir, the Story desk       -> General
    coding        code words, a code fence, a file name       -> Coding
    long          the task will not fit the active window     -> Tasks & Documents
    pictures      a screenshot / photo / picture to read      -> Pictures & Screens
    medical       a clinical question                         -> Medical Expert
    accuracy      "carefully", "double check", a puzzle       -> General
                  (only when the active preset is a small one)

A target must exist, not be "pending", be a LOCAL preset, differ from the
active one and (when Ollama can be asked) have its model installed - otherwise
the switch could not work, so it is not offered.

Standard library only. The only write is this module's own small JSON file.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Callable, Optional

#: How long "Not now" quiets one suggestion, in one conversation.
SNOOZE_SECONDS = 30 * 60
#: One suggestion per conversation per this long, so it never feels like nagging.
SPACING_SECONDS = 10 * 60
#: A task whose text alone is this long (in tokens, 4 characters each) is "long".
LONG_TASK_TOKENS = 6000
#: How much of the active window a task may fill before it counts as "long".
WINDOW_FILL = 0.75

STORE_NAME = "preset-advisor.json"

#: The recorded benchmark rows (field test on 0.2.682, 2026-12-10, Mark's PC;
#: tool-use via tools/tool_eval/ollama_tool_eval.py, quality = 16 short
#: reasoning/format questions, one run each). `names` are the Ollama refs a row
#: speaks for. A preset only gets a row when its model ref matches EXACTLY - a
#: base model's row is never lent to a different tag. Today none of these three
#: is a preset's model, which is itself a fact the advisor reports (`note`).
EVIDENCE = (
    {"names": ("jarvis-primary", "jarvis-primary:latest"),
     "label": "jarvis-primary", "tools": (44, 65), "multi_step": (4, 8),
     "quality": (11, 16), "tok_s": 47.0, "on": "2026-12-10"},
    {"names": ("qwen4-35b-a3b",),
     "label": "Qwen4 36 GB", "tools": (47, 65), "multi_step": (6, 8),
     "quality": (16, 16), "tok_s": 15.0, "on": "2026-12-10"},
    {"names": ("orcarouter/qwen4-35b-a3b-abliterated:mix-31g",),
     "label": "Qwen4 uncensored", "tools": (57, 65), "multi_step": (8, 8),
     "quality": (14, 16), "tok_s": 17.9, "on": "2026-12-10"},
)

_CODE = re.compile(
    r"```|\b(?:code|coding|debug|bug|stack ?trace|traceback|compile[rd]?|refactor|"
    r"function|class|unit test|kotlin|python|rust|javascript|typescript|powershell|"
    r"git|repo|repository|pull request|pr|script|regex|sql|api)\b|"
    r"\b\w+\.(?:py|kt|rs|js|ts|ps1|java|cs|cpp|json|toml|gradle)\b", re.I)
_PICTURE = re.compile(
    r"\b(?:screenshot|screen ?shot|photo|picture|image|this (?:chart|graph|diagram)|"
    r"look at (?:this|the) (?:screen|page|image|picture))\b", re.I)
#: A request to MAKE a picture is not one to read (field test of 2026-12-22:
#: "create a photo of a red fox" offered the Pictures & Screens preset).
_MAKE_PICTURE = re.compile(
    r"\b(?:create|make|draw|generate|paint|design|render)\b(?:\s+(?:me|us))?\s+"
    r"(?:(?:a|an|some|another)\s+)?(?:\w+\s+){0,2}?(?:photo|picture|image)s?\b", re.I)

#: Work on a family story or memoir (the owner, 2026-12-30). A programmer's "user
#: story" is not one.
_STORY = re.compile(
    r"\b(?:story ?desk|life ?story|memoirs?|family (?:stor(?:y|ies)|history)|"
    r"(?:my|her|his|their|our) (?:life )?stor(?:y|ies)|"
    r"(?:nana|grandma|grandpa|granny|gran|grandad|granddad|mum|mom|dad|auntie|aunt|uncle)(?:'|\u2019)?s "
    r"(?:life )?(?:story|board)|"
    r"(?:write|writing|finish|finishing|edit|editing|work on|working on) (?:a|the|this) (?:short )?story|"
    r"chapter (?:of|in) (?:the|my|her|his|their|our) (?:book|story))\b", re.I)
#: The presets that are not set up for writing.
_NOT_FOR_WRITING = frozenset({"coding", "tasks_documents", "medical", "pictures"})

_MEDICAL = re.compile(
    r"\b(?:symptom|symptoms|diagnosis|prescription|lab result|lab results|blood test|"
    r"medication|dosage|clinical|patient|my doctor|medical)\b", re.I)
_ACCURACY = re.compile(
    r"\b(?:carefully|double[- ]check|think (?:hard|carefully|it through)|be (?:precise|accurate)|"
    r"prove|puzzle|riddle|calculate|work it out|reason through|make sure (?:it is|it's) right)\b",
    re.I)

#: signal -> (preset id, one-line reason)
_TARGETS = {
    "story": ("general", "this is story work"),
    "coding": ("coding", "this looks like coding work"),
    "long": ("tasks_documents", "this is too long for the active preset's window"),
    "pictures": ("pictures", "there is a picture or screenshot to read"),
    "medical": ("medical", "this is a clinical question"),
    "accuracy": ("general", "this needs careful, accurate work and the active preset is small"),
}
#: The order a task's signals are weighed in: the most specific first.
_ORDER = ("story", "medical", "pictures", "coding", "long", "accuracy")

#: Presets small enough that "careful work" would be better on General.
_SMALL = frozenset({"tasks_documents"})

_SHOWN: dict = {}        # conversation -> (at, target, reason)
_SNOOZED: dict = {}      # (conversation, target, reason) -> until


# --------------------------------------------------------------------------
#   The owner's own "don't suggest this again" (one small JSON file)
# --------------------------------------------------------------------------

def store_path() -> Path:
    base = os.environ.get("OPENJARVIS_CONFIG_DIR") or (Path.home() / ".openjarvis")
    return Path(base) / STORE_NAME


def _read_store() -> dict:
    try:
        data = json.loads(store_path().read_text(encoding="utf-8"))
        if isinstance(data, dict):
            never = data.get("never")
            return {"off": bool(data.get("off")),
                    "never": [str(x) for x in never] if isinstance(never, list) else []}
    except Exception:           # noqa: BLE001 - missing or unreadable reads as "no preference"
        pass
    return {"off": False, "never": []}


def _write_store(data: dict) -> bool:
    try:
        path = store_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(tmp, path)
        return True
    except Exception:           # noqa: BLE001 - said by the caller, never raised
        return False


def _key(target: str, reason: str) -> str:
    return f"{target}:{reason}"


def status() -> dict:
    """What the owner has chosen: suggestions on or off, and what is silenced."""
    s = _read_store()
    return {"on": not s["off"], "never": list(s["never"])}


def set_on(on: bool) -> bool:
    s = _read_store()
    s["off"] = not bool(on)
    return _write_store(s)


def never_again(target: str, reason: str) -> bool:
    s = _read_store()
    k = _key(str(target), str(reason))
    if k not in s["never"]:
        s["never"].append(k)
    return _write_store(s)


def not_now(conversation, target: str, reason: str, now: Optional[float] = None) -> None:
    now = time.time() if now is None else now
    _SNOOZED[(conversation, str(target), str(reason))] = now + SNOOZE_SECONDS


def forget_session() -> None:
    """For tests: drop the in-memory spacing and snoozes."""
    _SHOWN.clear()
    _SNOOZED.clear()


# --------------------------------------------------------------------------
#   Reading the task
# --------------------------------------------------------------------------

def _tokens(text) -> int:
    return max(0, len(str(text or "")) // 4)


def signals(text, context_tokens: int = 0, active: Optional[dict] = None) -> list:
    """The reason ids this task raises, most specific first. Never raises."""
    t = str(text or "")
    out = set()
    if _STORY.search(t):
        out.add("story")
    if _MEDICAL.search(t):
        out.add("medical")
    if _PICTURE.search(t) and not _MAKE_PICTURE.search(t):
        out.add("pictures")
    if _CODE.search(t):
        out.add("coding")
    window = int((active or {}).get("context") or 0)
    need = _tokens(t) + max(0, int(context_tokens or 0))
    if _tokens(t) >= LONG_TASK_TOKENS or (window and need > window * WINDOW_FILL):
        out.add("long")
    if _ACCURACY.search(t):
        out.add("accuracy")
    return [s for s in _ORDER if s in out]


# --------------------------------------------------------------------------
#   The evidence, said in plain words
# --------------------------------------------------------------------------

def evidence_for(model) -> Optional[dict]:
    ref = str(model or "").strip().lower()
    for row in EVIDENCE:
        if ref in row["names"]:
            return row
    return None


def _speed(row: dict) -> Optional[float]:
    v = (row.get("measured") or {}).get("tok_s")
    try:
        return float(v) if v else None
    except (TypeError, ValueError):
        return None


def _on_date(row: dict) -> str:
    return str((row.get("measured") or {}).get("tok_s_on") or "")


def _preset_numbers(row: dict) -> str:
    """The recorded numbers for ONE preset, or an honest 'none'."""
    parts = []
    tok = _speed(row)
    if tok:
        when = _on_date(row)
        parts.append(f"{tok:g} tokens a second measured on this PC"
                     + (f" ({when})" if when else ""))
    ev = evidence_for(row.get("model"))
    if ev:
        t, m, q = ev["tools"], ev["multi_step"], ev["quality"]
        parts.append(f"{ev['label']} scored {t[0]}/{t[1]} on tool picking, "
                     f"{m[0]}/{m[1]} on multi-step jobs and {q[0]}/{q[1]} on quality ({ev['on']})")
    ctx = row.get("context")
    if ctx:
        parts.append(f"a {int(ctx):,}-token window")
    return "; ".join(parts) if parts else "no speed or score is recorded for it on this PC yet"


def _best_unpreset_note(reason: str) -> str:
    """When a recorded model beat the others but is not a preset, say so once -
    information only, with nothing to tap (there is no preset to switch to)."""
    if reason not in ("tools", "accuracy"):
        return ""
    best = max(EVIDENCE, key=lambda r: r["tools"][0] / r["tools"][1])
    try:
        import jarvis_presets as _P
        running = {str(p.model).lower() for p in _P.PRESETS}
        if running & {str(n).lower() for n in best["names"]}:
            return ""          # a preset runs it now: nothing to add
    except Exception:           # noqa: BLE001 - the note is extra, never required
        return ""
    return (f" For the record, {best['label']} scored best on tool picking "
            f"({best['tools'][0]}/{best['tools'][1]}) and multi-step jobs "
            f"({best['multi_step'][0]}/{best['multi_step'][1]}) in the {best['on']} test, "
            "but no preset runs it yet, so there is nothing to switch to.")


def _story_note(active: dict, target: dict) -> str:
    """Said plainly: what a switch for story work does and does not change."""
    same = (" Both run the same model, so what changes is how Atlas is set up, not the model."
            if active.get("model") == target.get("model") else "")
    return same + " No writing test is recorded for either on this PC."


#: Where "once when the Story desk is opened" is remembered (with _SHOWN's spacing).
STORY_DESK = "story-desk"


def story_opened(*, rows: Optional[list] = None, active_id: Optional[str] = None,
                 installed=None, now: Optional[float] = None) -> Optional[dict]:
    """The one offer for opening the Story desk on a preset not set up for writing,
    or None. Same rules as every other offer: off, "not now", "don't suggest"."""
    try:
        if active_id is None:
            import jarvis_model_knowledge as K
            active_id = K.chosen_preset_id()
        if active_id not in _NOT_FOR_WRITING:
            return None
        got = advise("story desk", conversation=STORY_DESK, rows=rows, active_id=active_id,
                     installed=installed, now=now)
        if not got.get("offered"):
            return None
        return {"line": got["line"], "why": got["why"],
                "choices": [{"id": act, "label": c["label"]} for act, c in
                            zip(("switch", "not_now", "never"), got["choices"])]}
    except Exception:           # noqa: BLE001 - advice must never break the desk
        return None


# --------------------------------------------------------------------------
#   The suggestion
# --------------------------------------------------------------------------

def _rows() -> list:
    try:
        import jarvis_model_knowledge as K
        return list(K.presets())
    except Exception:           # noqa: BLE001 - an older PC has no rows: no advice
        return []


def _active_row(rows: list) -> Optional[dict]:
    try:
        import jarvis_model_knowledge as K
        pid = K.chosen_preset_id()
    except Exception:           # noqa: BLE001
        pid = ""
    return next((r for r in rows if r.get("id") == pid), None)


def _installed() -> Optional[set]:
    try:
        import jarvis_work as W
        got = W.installed()
        return None if got is None else {str(x).lower() for x in got}
    except Exception:           # noqa: BLE001 - unknown, not "nothing installed"
        return None


def _is_installed(model, names: Optional[set]) -> bool:
    if names is None:
        return True            # cannot ask Ollama: let the switch card say so
    ref = str(model or "").lower()
    return ref in names or (":" not in ref and f"{ref}:latest" in names)


def _worth_it(reason: str, active: Optional[dict], target: dict) -> bool:
    aid = (active or {}).get("id")
    if reason == "story":
        return aid in _NOT_FOR_WRITING
    if reason == "accuracy":
        return aid in _SMALL
    if reason == "long":
        return int(target.get("context") or 0) > int((active or {}).get("context") or 0)
    return True


def advise(text, *, context_tokens: int = 0, conversation=None,
           now: Optional[float] = None, rows: Optional[list] = None,
           active_id: Optional[str] = None, installed=None,
           respect_spacing: bool = True) -> dict:
    """One suggestion for this task, or `{"offered": False, "why": ...}`.

    `rows`, `active_id` and `installed` are for tests and for a caller that
    already has them; by default they are read from this PC. `respect_spacing`
    is True for an unprompted nudge (spacing and "Not now" apply) and False when
    the owner asked ("should I switch?"), which always answers. Never raises,
    never switches, never writes.
    """
    now = time.time() if now is None else now
    try:
        return _advise(text, context_tokens, conversation, now, rows, active_id,
                       installed, respect_spacing)
    except Exception as exc:    # noqa: BLE001 - advice must never break a turn
        return {"offered": False, "why": f"error:{type(exc).__name__}"}


def _advise(text, context_tokens, conversation, now, rows, active_id, installed,
            respect_spacing) -> dict:
    s = _read_store()
    if s["off"]:
        return {"offered": False, "why": "off"}
    rows = _rows() if rows is None else list(rows)
    active = (next((r for r in rows if r.get("id") == active_id), None)
              if active_id is not None else _active_row(rows))
    if active is None:
        return {"offered": False, "why": "no active preset"}
    names = _installed() if installed is None else (
        None if installed is False else {str(x).lower() for x in installed})
    by_id = {r.get("id"): r for r in rows}
    for reason in signals(text, context_tokens, active):
        target_id, short = _TARGETS[reason]
        target = by_id.get(target_id)
        if (target is None or target_id == active.get("id") or target.get("pending")
                or not target.get("model")):
            continue
        if _key(target_id, reason) in s["never"]:
            continue
        if respect_spacing and _SNOOZED.get((conversation, target_id, reason), 0) > now:
            continue
        if not _worth_it(reason, active, target) or not _is_installed(target["model"], names):
            continue
        last = _SHOWN.get(conversation)
        if respect_spacing and last and now - last[0] < SPACING_SECONDS:
            return {"offered": False, "why": "spaced"}
        if respect_spacing:
            _SHOWN[conversation] = (now, target_id, reason)
        title, atitle = str(target.get("title")), str(active.get("title"))
        line = (f"{short[0].upper()}{short[1:]}: the {title} preset would suit it better "
                f"than {atitle}. Switch?")
        why = (f"{title}: {_preset_numbers(target)}. {atitle}: {_preset_numbers(active)}."
               + _best_unpreset_note(reason)
               + (_story_note(active, target) if reason == "story" else "")
               + " Nothing changes unless you say yes, and a switch asks for its approval card.")
        return {
            "offered": True, "target": target_id, "title": title, "reason": reason,
            "active": active.get("id"), "line": line, "why": why, "switched": False,
            "choices": [
                {"id": "1", "label": f"Switch to {title}",
                 "description": "Asks for the usual approval card first."},
                {"id": "2", "label": "Not now",
                 "description": "Stay on this preset; ask again later."},
                {"id": "3", "label": "Don't suggest this again",
                 "description": f"Never offer {title} for this kind of task."},
            ],
        }
    return {"offered": False, "why": "no better preset"}


# --------------------------------------------------------------------------
#   "This model cannot use tools" - an offer the turn itself raises
# --------------------------------------------------------------------------

#: The presets offered when the active preset's model cannot call tools, most
#: useful first (2026-12-12, fix 6 of the tool-chat queue). Only a preset whose
#: model is RECORDED (or reported by Ollama) to use tools is ever offered.
_TOOL_TARGETS = ("general", "general_uncensored", "tasks_documents", "coding",
                 "pictures")

#: The offer's reason ids, kept apart from the task signals so a "don't suggest
#: this again" on one never silences the other.
NO_TOOLS = "no_tools"
#: A tool step went wrong this turn (fix 7): it ran and failed, repeated itself,
#: or named a tool that does not exist.
TOOL_TROUBLE = "tool_trouble"
#: The answer scored "not sure" (jarvis_confidence.py, the owner's ask of
#: 2026-12-23).
LOW_ANSWER = "low_answer"


def recorded_tool_score(row: dict) -> str:
    """The tool test recorded for this preset's model, in its own words up to
    the first detail, or "" when none is recorded. Never invents one."""
    measured = (row or {}).get("measured") or {}
    text = str(measured.get("tool_calls") or "").strip()
    if text:
        return text.split(" (")[0].split(";")[0].strip()
    ev = evidence_for((row or {}).get("model"))
    if ev:
        t = ev["tools"]
        return f"{t[0]}/{t[1]} on tool picking ({ev['on']})"
    return ""


def row_can_use_tools(row: dict, can_use_tools: Optional[Callable] = None) -> Optional[bool]:
    """True/False when this preset's model is recorded (or reported) to call
    tools or not, None when nothing says. Never raises."""
    measured = (row or {}).get("measured") or {}
    caps = measured.get("capabilities")
    if isinstance(caps, list) and caps:
        return "tools" in caps
    if measured.get("tools") == 0:
        return False
    if can_use_tools is not None:
        try:
            got = can_use_tools(row.get("model"))
        except Exception:       # noqa: BLE001 - unknown, not "no"
            got = None
        if got is not None:
            return bool(got)
    return None


def tools_offer(kind: str = NO_TOOLS, *, conversation=None, now: Optional[float] = None,
                rows: Optional[list] = None, active_id: Optional[str] = None,
                installed=None, can_use_tools: Optional[Callable] = None,
                respect_spacing: bool = True) -> dict:
    """ONE preset that can use tools, offered because this turn needed a tool
    and the active preset's model has none - or `{"offered": False, "why"}`.

    The same rules as `advise`: off means off, "don't suggest this again" is
    kept, "Not now" and the spacing apply to this unprompted offer, the target
    must be a local, installed, ready preset - and here it must also be one
    whose model is recorded or reported to call tools. Never raises, never
    switches, never writes."""
    now = time.time() if now is None else now
    try:
        return _tools_offer(str(kind), conversation, now, rows, active_id, installed,
                            can_use_tools, respect_spacing)
    except Exception as exc:    # noqa: BLE001 - advice must never break a turn
        return {"offered": False, "why": f"error:{type(exc).__name__}"}


def _tools_offer(kind, conversation, now, rows, active_id, installed, can_use_tools,
                 respect_spacing) -> dict:
    s = _read_store()
    if s["off"]:
        return {"offered": False, "why": "off"}
    rows = _rows() if rows is None else list(rows)
    active = (next((r for r in rows if r.get("id") == active_id), None)
              if active_id is not None else _active_row(rows))
    if active is None:
        return {"offered": False, "why": "no active preset"}
    names = _installed() if installed is None else (
        None if installed is False else {str(x).lower() for x in installed})
    by_id = {r.get("id"): r for r in rows}
    last = _SHOWN.get(conversation)
    if respect_spacing and last and now - last[0] < SPACING_SECONDS:
        return {"offered": False, "why": "spaced"}
    # General Uncensored is never pushed at the owner (2026-12-24): its offer
    # landed under an unrelated question. He asks for it, or nothing does.
    order = [t for t in _TOOL_TARGETS if t != "general_uncensored"]
    if kind == TOOL_TROUBLE:
        # After a tool step went wrong, only a preset with a RECORDED tool test
        # is worth the switch - or General, when the active preset is a small
        # one. "Better" is never said without a number behind it.
        scored = [t for t in order if recorded_tool_score(by_id.get(t) or {})]
        order = scored + (["general"] if active.get("id") in _SMALL and "general" not in scored else [])
    elif kind == LOW_ANSWER:
        # Only a preset with a recorded result on this PC, and never one whose
        # result is no better than the running one's.
        def _ratio(row) -> float:
            m = re.match(r"\s*(\d+)\s*/\s*(\d+)", recorded_tool_score(row or {}))
            return int(m.group(1)) / int(m.group(2)) if m and int(m.group(2)) else -1.0
        order = [t for t in order if recorded_tool_score(by_id.get(t) or {})
                 and (_ratio(active) < 0 or _ratio(by_id.get(t)) > _ratio(active))]
    for target_id in order:
        target = by_id.get(target_id)
        if (target is None or target_id == active.get("id") or target.get("pending")
                or not target.get("model") or target.get("where") not in (None, "", "local")):
            continue
        if target.get("model") == active.get("model"):
            continue            # the same model cannot do better
        if _key(target_id, kind) in s["never"]:
            continue
        if respect_spacing and _SNOOZED.get((conversation, target_id, kind), 0) > now:
            continue
        if not _is_installed(target["model"], names):
            continue
        if row_can_use_tools(target, can_use_tools) is not True:
            continue
        if respect_spacing:
            _SHOWN[conversation] = (now, target_id, kind)
        title, atitle = str(target.get("title")), str(active.get("title"))
        score = recorded_tool_score(target)
        if kind == LOW_ANSWER:
            line = (f"I am not sure about that answer. The {title} preset's model has a "
                    f"recorded tool test on this PC ({score}). Switch?")
        elif kind == TOOL_TROUBLE:
            if score:
                line = (f"A tool step went wrong on the {atitle} preset. The {title} preset's "
                        f"model has a recorded tool test on this PC ({score}). Switch?")
            else:
                line = (f"A tool step went wrong on the {atitle} preset, which runs a small "
                        f"model. The {title} preset runs a bigger one that can use tools. Switch?")
        else:
            line = (f"That needed a tool, and the {atitle} preset's model cannot use tools, "
                    f"so nothing could be looked up or done. The {title} preset can. Switch?")
        why = (f"{title}: {_preset_numbers(target)}"
               + (f"; tool test: {score}" if score else "")
               + f". {atitle}: {_preset_numbers(active)}."
               " Nothing changes unless you say yes, and a switch asks for its approval card.")
        return {
            "offered": True, "target": target_id, "title": title, "reason": kind,
            "active": active.get("id"), "line": line, "why": why, "switched": False,
            "choices": [
                {"id": "1", "label": f"Switch to {title}",
                 "description": "Asks for the usual approval card first."},
                {"id": "2", "label": "Not now",
                 "description": "Stay on this preset; ask again later."},
                {"id": "3", "label": "Don't suggest this again",
                 "description": f"Never offer {title} for this again."},
            ],
        }
    return {"offered": False, "why": "no preset can use tools"}

# --------------------------------------------------------------------------
#   The chat door: "should I switch presets?" - the words, not the model
# --------------------------------------------------------------------------

#: The presets named when the owner asks "should I switch?" with no task to read
#: (B18, field run 2026-12-11): the everyday alternatives, most useful first.
_OVERVIEW_ORDER = ("coding", "tasks_documents", "pictures")


def overview(*, rows: Optional[list] = None, active_id: Optional[str] = None,
             installed=None) -> dict:
    """An offer for a bare "should I switch presets?" - no task to read.

    The field run answered "tell me what you are about to do" and offered
    nothing to tap. This names the active preset, says plainly it cannot tell
    which one suits without a task, and offers up to two other presets that are
    ready on this PC plus "Stay on <active>". Never switches, never raises;
    `{"offered": False}` when there is nothing honest to offer (suggestions
    off, no active preset, no other preset ready).
    """
    try:
        if _read_store()["off"]:
            return {"offered": False, "why": "off"}
        rows = _rows() if rows is None else list(rows)
        active = (next((r for r in rows if r.get("id") == active_id), None)
                  if active_id is not None else _active_row(rows))
        if active is None:
            return {"offered": False, "why": "no active preset"}
        names = _installed() if installed is None else (
            None if installed is False else {str(x).lower() for x in installed})
        by_id = {r.get("id"): r for r in rows}
        picks = []
        for pid in _OVERVIEW_ORDER:
            r = by_id.get(pid)
            if (r is None or pid == active.get("id") or r.get("pending") or not r.get("model")
                    or not _is_installed(r["model"], names)):
                continue
            picks.append(r)
            if len(picks) == 2:
                break
        if not picks:
            return {"offered": False, "why": "no better preset"}
        atitle = str(active.get("title"))
        line = (f"You are on {atitle}. Tell me what you are about to do and I will say whether "
                "another preset would suit it better, or pick one now.")
        why = " ".join(f"{r.get('title')}: {_preset_numbers(r)}." for r in picks)
        why += f" {atitle}: {_preset_numbers(active)}. Nothing changes unless you pick one, and a switch asks for its approval card."
        return {"offered": True, "line": line, "why": why, "switched": False,
                "targets": [r.get("id") for r in picks],
                "choices": [{"id": str(i), "label": f"Switch to {r.get('title')}",
                             "description": "Asks for the usual approval card first."}
                            for i, r in enumerate(picks, 1)]
                           + [{"id": str(len(picks) + 1), "label": f"Stay on {atitle}",
                               "description": "Nothing changes."}]}
    except Exception as exc:    # noqa: BLE001 - advice must never break a turn
        return {"offered": False, "why": f"error:{type(exc).__name__}"}


_ASK = re.compile(
    r"(?:should i (?:switch|change|swap)(?: to)? (?:the |my |a )?(?:another |a different |different )?(?:preset|model)s?"
    r"|(?:is|are) (?:this|that|the current|my current) (?:the )?(?:right|best|good|wrong)(?: (?:preset|model))"
    r"(?: for (?:this|that|it|what i(?:'| a)?m doing))?"
    r"|(?:is there|do you have|any) (?:a )?(?:better|different) (?:preset|model) for (?:this|that|it|what i(?:'| a)?m doing)"
    r"|which preset (?:fits|suits|is (?:right|best)) (?:for )?(?:this|that|it)"
    r"|(?:am i|are we) on the right (?:preset|model))",
    re.I)
# Field test 2026-12-22: "stop suggesting that i switch presets" reached the model,
# which said it would and saved nothing.
_OFF = re.compile(
    r"(?:please )?(?:stop|quit|don't|do not|no more) "
    r"(?:suggesting|recommending|offering|(?:telling|asking) me to (?:switch|change|swap)(?: to)?) "
    r"(?:(?:that )?i (?:should )?(?:switch|change|swap)(?: to)? |(?:switching|changing|swapping) )?"
    r"(?:the |my |a )?(?:another |different )?(?:presets?|models?)(?: to me)?(?: please)?", re.I)
_ON = re.compile(r"(?:start|resume|keep|begin) (?:suggesting|recommending|offering) (?:presets?|models?)(?: again| to me)?|"
                 r"(?:suggest|recommend) (?:presets?|models?) (?:to me )?again", re.I)


def door(raw) -> Optional[str]:
    """Which of the door's three shapes this sentence is: 'ask', 'off', 'on', or None."""
    s = " ".join(str(raw or "").lower().replace("?", " ").replace("!", " ").split()).strip(" .,")
    if not s:
        return None
    if _OFF.fullmatch(s):
        return "off"
    if _ON.fullmatch(s):
        return "on"
    if _ASK.fullmatch(s):
        return "ask"
    return None


def nothing_to_say(why: str) -> str:
    if why == "off":
        return ('Preset suggestions are off. Say "suggest presets again" to turn them back on.')
    if why == "no active preset":
        return ("I cannot tell which preset is active on this PC right now, so I will not guess a better one.")
    return ("I looked at what you are doing and the active preset still looks like the right one. "
            "Nothing was changed.")
