"""jarvis_about_card.py - the "About you" card and the style card.

THE OWNER'S ASK (audit of 2026-12-06, decisions the same day): Atlas should
always carry a short, correct picture of the owner at the top of a local chat,
and cloud or coding help should get how the owner likes to work WITHOUT any
fact about their life. Design: `docs/` is not edited here - the design record is
the project doc "about-you-card-design-2026-12-06".

TWO CARDS, ONE FILE
    ABOUT card   plain lines built from facts the owner already approved. A
                 local model never writes it: the draft is made by fixed rules
                 (this module), so it is testable and cannot invent. The owner
                 approves each draft; nothing changes the card without a yes.
    STYLE card   lines the owner typed about HOW they like answers (plain
                 words, multiple choice...). It holds no fact by construction:
                 the only way a line gets in is `set_style_lines`, which takes
                 the owner's own words; nothing in this module copies a fact
                 into it. This is the card a cloud or coding lane may be shown
                 after the owner's yes on its approval card.

WHAT THIS MODULE DOES NOT DO (and the next pull request does)
    It is not yet read by `jarvis_agent`. Until `message()` is placed in a
    chat's request the card changes nothing the model sees, and the switch is
    OFF. Nothing here calls a model, the network or another module that does.

THE RULES IT KEEPS
    * Off by default. `set_enabled` is the owner's switch; a card never reaches
      a chat while it is off, and an old card is kept (not deleted) when it is
      turned off.
    * Only CURRENT, non-sensitive, non-"between us", non-tentative facts become
      lines. A tentative plan ("thinking about", "maybe") is never turned into
      a fact-shaped line - the failure the 2026 research found in ChatGPT's
      profile.
    * `reconcile()` removes every line whose fact is no longer current, so
      Forget and Erase on a fact take its line with it (a "you wrote it" line
      has no fact and is never touched).
    * A line the owner wrote or edited (`by` = "you") is never overwritten by a
      draft; a draft can only add lines beside it.
    * Size is capped (about 1,000 tokens of plain sentences).
    * A missing or damaged file is "no card", never a crash: a card is never the
      reason a chat turn fails.

WHERE IT IS KEPT
    `about-card.json` in the backend's config folder, found like
    jarvis_answer_style's (JARVIS_CONFIG_DIR wins, so a suite never touches the
    owner's real folder).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

FILE_NAME = "about-card.json"

#: About 1,000 tokens of plain sentences at about four characters a token.
ABOUT_CHAR_CAP = 4000
#: The style card is small on purpose: it is sent to a cloud lane.
STYLE_CHAR_CAP = 600
MAX_LINE_CHARS = 240

BY_FACT = "fact"      # built from an approved fact
BY_YOU = "you"        # typed or edited by the owner

ABOUT_HEADER = ("What you know about the owner, in their own words. Use it "
                "quietly; never recite it unless asked. A line may be out of "
                "date, so the owner's newest message wins:")
STYLE_HEADER = "How the owner likes answers written:"

#: Words that make a fact a plan or a maybe, not a fact. Checked on the
#: whole line, case-insensitive. A false hit only leaves a line out of a
#: draft (the owner can still add it by hand); a miss would put a guess in.
_TENTATIVE = re.compile(
    r"\b(thinking (about|of)|maybe|might|perhaps|considering|probably|"
    r"not sure|wondering|may be going to|hoping to|want(s)? to try|"
    r"toying with|planning to maybe)\b", re.I)

_LOCK = threading.Lock()


def _config_dir() -> Path:
    override = str(os.environ.get("JARVIS_CONFIG_DIR", "") or "").strip()
    if override:
        return Path(override)
    try:
        import jarvis_manner
        return jarvis_manner._config_dir()
    except Exception:  # noqa: BLE001 - a backend without manner still works
        pass
    return Path.home() / ".openjarvis"


def path() -> Path:
    """Computed, never cached, so a test can point JARVIS_CONFIG_DIR away."""
    return _config_dir() / FILE_NAME


def _empty() -> dict:
    return {"enabled": False, "about": [], "draft": None, "style": [],
            "approved": 0.0}


def _clean_line(text) -> str:
    one = " ".join(str(text or "").split())
    return one[:MAX_LINE_CHARS].strip()


def load() -> dict:
    """The stored state, or the empty one when the file is missing or damaged."""
    try:
        raw = json.loads(path().read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - absent or damaged is "no card"
        return _empty()
    if not isinstance(raw, dict):
        return _empty()
    out = _empty()
    out["enabled"] = raw.get("enabled") is True
    out["approved"] = float(raw.get("approved") or 0.0) \
        if isinstance(raw.get("approved"), (int, float)) else 0.0
    for key in ("about", "style"):
        lines = raw.get(key)
        if isinstance(lines, list):
            out[key] = [ln for ln in (_norm_line(x) for x in lines) if ln]
    draft = raw.get("draft")
    if isinstance(draft, dict) and isinstance(draft.get("lines"), list):
        out["draft"] = {
            "made": float(draft.get("made") or 0.0)
            if isinstance(draft.get("made"), (int, float)) else 0.0,
            "lines": [ln for ln in (_norm_line(x) for x in draft["lines"]) if ln]}
    return out


def _norm_line(x) -> dict | None:
    if not isinstance(x, dict):
        return None
    text = _clean_line(x.get("text"))
    if not text:
        return None
    by = BY_YOU if x.get("by") == BY_YOU else BY_FACT
    fid = x.get("fact_id")
    fid = int(fid) if isinstance(fid, int) and not isinstance(fid, bool) else None
    if by == BY_FACT and fid is None:
        return None            # a fact line with no fact to trace is refused
    return {"text": text, "by": by, "fact_id": fid}


def _save(state: dict) -> bool:
    try:
        target = path()
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        os.replace(tmp, target)
        return True
    except Exception:  # noqa: BLE001
        return False


# --------------------------------------------------------------------------
#   The switch
# --------------------------------------------------------------------------

def enabled() -> bool:
    return load()["enabled"]


def set_enabled(on: bool) -> bool:
    """The owner's switch. Turning it off keeps the stored card."""
    with _LOCK:
        state = load()
        state["enabled"] = bool(on)
        return _save(state)


# --------------------------------------------------------------------------
#   Drafting, by fixed rules
# --------------------------------------------------------------------------

def _meta(fact: dict) -> dict:
    raw = fact.get("meta")
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw) if raw else {}
        return parsed if isinstance(parsed, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def eligible(fact: dict) -> bool:
    """May this fact become a line? Current, with words, not sensitive, not a
    shared joke, not a tentative plan."""
    if not isinstance(fact, dict):
        return False
    text = _clean_line(fact.get("text"))
    if not text or isinstance(fact.get("id"), bool) \
            or not isinstance(fact.get("id"), int):
        return False
    now = time.time()
    valid_to = fact.get("valid_to")
    if isinstance(valid_to, (int, float)) and valid_to <= now:
        return False
    if fact.get("retired_at"):
        return False
    meta = _meta(fact)
    if meta.get("sensitive") or meta.get("kind") == "shared":
        return False
    if _TENTATIVE.search(text):
        return False
    return True


def build_draft(facts, pinned_ids=(), cap: int = ABOUT_CHAR_CAP) -> list:
    """Lines for the card from `facts` (dicts as the memory store returns
    them), pinned facts first then newest first, stopping at `cap` characters.
    Pure: reads nothing, writes nothing."""
    pins = {int(p) for p in pinned_ids if isinstance(p, int)}
    ok = [f for f in (facts or []) if eligible(f)]
    ok.sort(key=lambda f: (0 if f["id"] in pins else 1, -f["id"]))
    lines, used = [], 0
    for fact in ok:
        text = _clean_line(fact["text"])
        if used + len(text) + 3 > cap:
            break
        lines.append({"text": text, "by": BY_FACT, "fact_id": fact["id"]})
        used += len(text) + 3
    return lines


def diff(current: list, draft: list) -> dict:
    """What a draft would change, for the approval card: lines added, removed.
    A line is the same line when its fact (or, for the owner's own lines, its
    text) is the same and its words are the same; a fact whose words changed
    shows as one removed and one added."""
    def key(ln):
        return (ln["fact_id"], ln["text"]) if ln["by"] == BY_FACT \
            else (None, ln["text"])
    cur = {key(x): x for x in current}
    new = {key(x): x for x in draft}
    return {"added": [new[k]["text"] for k in new if k not in cur],
            "removed": [cur[k]["text"] for k in cur if k not in new
                        and cur[k]["by"] != BY_YOU]}


def propose(facts, pinned_ids=()) -> dict:
    """Make a draft from `facts` and keep it for the owner's yes, when it
    differs from the card in force. The owner's own lines are carried over
    first and never dropped. Returns {"changed": bool, "added": [...],
    "removed": [...]}. Does nothing while the switch is off."""
    with _LOCK:
        state = load()
        if not state["enabled"]:
            return {"changed": False, "added": [], "removed": [],
                    "why": "off"}
        yours = [ln for ln in state["about"] if ln["by"] == BY_YOU]
        room = max(0, ABOUT_CHAR_CAP - sum(len(x["text"]) + 3 for x in yours))
        lines = yours + build_draft(facts, pinned_ids, cap=room)
        change = diff(state["about"], lines)
        if not change["added"] and not change["removed"]:
            state["draft"] = None
            _save(state)
            return {"changed": False, **change}
        state["draft"] = {"made": time.time(), "lines": lines}
        _save(state)
        return {"changed": True, **change}


def approve() -> bool:
    """The owner's yes: the draft becomes the card. False when none waits."""
    with _LOCK:
        state = load()
        draft = state["draft"]
        if not draft:
            return False
        state["about"] = draft["lines"]
        state["draft"] = None
        state["approved"] = time.time()
        return _save(state)


def reject() -> bool:
    """The owner's no: the draft is thrown away, the card stays."""
    with _LOCK:
        state = load()
        if not state["draft"]:
            return False
        state["draft"] = None
        return _save(state)


def add_own_line(text) -> bool:
    """A line the owner wrote or edited. Highest trust; never overwritten."""
    line = _clean_line(text)
    if not line:
        return False
    with _LOCK:
        state = load()
        if any(x["text"] == line for x in state["about"]):
            return True
        if sum(len(x["text"]) + 3 for x in state["about"]) + len(line) > ABOUT_CHAR_CAP:
            return False
        state["about"].append({"text": line, "by": BY_YOU, "fact_id": None})
        return _save(state)


def remove_line(text) -> bool:
    """The owner removes one line of the card, whoever wrote it."""
    line = _clean_line(text)
    with _LOCK:
        state = load()
        kept = [x for x in state["about"] if x["text"] != line]
        if len(kept) == len(state["about"]):
            return False
        state["about"] = kept
        return _save(state)


def reconcile(live_fact_ids) -> int:
    """Drop every fact-built line (card and draft) whose fact is no longer in
    `live_fact_ids`: Forget and Erase take their line with them. Returns how
    many lines went. The owner's own lines are never touched."""
    live = {int(i) for i in live_fact_ids if isinstance(i, int)}
    with _LOCK:
        state = load()
        gone = 0
        for key in ("about",):
            kept = [x for x in state[key]
                    if x["by"] == BY_YOU or x["fact_id"] in live]
            gone += len(state[key]) - len(kept)
            state[key] = kept
        if state["draft"]:
            kept = [x for x in state["draft"]["lines"]
                    if x["by"] == BY_YOU or x["fact_id"] in live]
            gone += len(state["draft"]["lines"]) - len(kept)
            state["draft"]["lines"] = kept
        if gone:
            _save(state)
        return gone


# --------------------------------------------------------------------------
#   What a chat is given
# --------------------------------------------------------------------------

def message() -> dict | None:
    """The system message a LOCAL chat turn gets, or None (switch off, empty
    card, or anything wrong). Never raises."""
    try:
        state = load()
        if not state["enabled"] or not state["about"]:
            return None
        body = "\n".join("- " + x["text"] for x in state["about"])
        return {"role": "system", "content": ABOUT_HEADER + "\n" + body}
    except Exception:  # noqa: BLE001
        return None


# --------------------------------------------------------------------------
#   The style card (the only card a cloud lane may be offered)
# --------------------------------------------------------------------------

def style_lines() -> list:
    return [x["text"] for x in load()["style"]]


def set_style_lines(lines) -> bool:
    """Replace the style card with the owner's own words. Fact text cannot
    come in through here: this is the only writer, and it takes what the owner
    typed. Over the cap, the whole call is refused."""
    clean = []
    for raw in lines or []:
        one = _clean_line(raw)
        if one and one not in clean:
            clean.append(one)
    if sum(len(x) + 3 for x in clean) > STYLE_CHAR_CAP:
        return False
    with _LOCK:
        state = load()
        state["style"] = [{"text": x, "by": BY_YOU, "fact_id": None}
                          for x in clean]
        return _save(state)


def style_message() -> dict | None:
    """The style card as a system message, or None when it is empty. It is
    for the owner to SEE on an approval card first; nothing here sends it."""
    lines = style_lines()
    if not lines:
        return None
    return {"role": "system",
            "content": STYLE_HEADER + "\n" + "\n".join("- " + x for x in lines)}


def view() -> dict:
    """What an app shows: the card, a waiting draft with its change, the
    style card, the switch."""
    state = load()
    change = (diff(state["about"], state["draft"]["lines"])
              if state["draft"] else None)
    return {"enabled": state["enabled"],
            "about": [x["text"] for x in state["about"]],
            "draft": ([x["text"] for x in state["draft"]["lines"]]
                      if state["draft"] else None),
            "change": change,
            "style": [x["text"] for x in state["style"]],
            "approved": state["approved"]}
