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

HOW IT IS USED (since the "Finish the About-you card" work, 2026-12-06)
    The served HUD (`jarvis_hud.py`) puts `message()` in a LOCAL, non-temporary
    chat as one system message just before the newest question - only while
    the owner's switch is on - and serves the card to both apps through
    `handle_get` / `handle_post` (GET and POST /api/about). Lines sit under
    sections ("Health" is local-only by rule), each carries the date the owner
    last confirmed it, and a weekly "still right?" check asks about at most
    five lines, one tap each. Nothing here calls a model, the network or
    another module that does.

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

import jarvis_safe_file as SF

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

#: Sections are open-ended names the owner (or a draft) puts a line under.
#: Facts the app drafts all go under the first one; the owner's own lines can
#: name any section. "Health" is special BY RULE, not by a setting: it is
#: local-only (see `is_local_only`), and the only text a cloud lane may ever
#: be offered is the style card, which holds no line of the About card.
SECTION_DEFAULT = "Everyday"
SECTION_HEALTH = "Health"
MAX_SECTION_CHARS = 40
MAX_SECTIONS = 12

#: The weekly "still right?" check: at most this many lines, one tap each.
CHECK_EVERY_DAYS = 7
CHECK_MAX_LINES = 5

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
            "approved": 0.0, "last_check": 0.0}


def _clean_line(text) -> str:
    one = " ".join(str(text or "").split())
    return one[:MAX_LINE_CHARS].strip()


def clean_section(name) -> str:
    """A section name as one short plain line; anything empty is the default."""
    one = " ".join(str(name or "").split())[:MAX_SECTION_CHARS].strip()
    return one or SECTION_DEFAULT


def is_local_only(section) -> bool:
    """A section that never leaves this PC. Health is local-only by rule."""
    return clean_section(section).lower() == SECTION_HEALTH.lower()


def load() -> dict:
    """The stored state, or the empty one when the file is missing or damaged."""
    try:
        raw = SF.read_json(path())
    except Exception:  # noqa: BLE001 - absent or damaged is "no card"
        return _empty()
    if not isinstance(raw, dict):
        return _empty()
    out = _empty()
    out["enabled"] = raw.get("enabled") is True
    out["approved"] = float(raw.get("approved") or 0.0) \
        if isinstance(raw.get("approved"), (int, float)) else 0.0
    out["last_check"] = float(raw.get("last_check") or 0.0) \
        if isinstance(raw.get("last_check"), (int, float)) \
        and not isinstance(raw.get("last_check"), bool) else 0.0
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
    conf = x.get("confirmed")
    conf = float(conf) if isinstance(conf, (int, float)) \
        and not isinstance(conf, bool) else 0.0
    return {"text": text, "by": by, "fact_id": fid,
            "section": clean_section(x.get("section")), "confirmed": conf}


def _save(state: dict) -> bool:
    try:
        SF.write_json(path(), state, ensure_ascii=False, indent=1)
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
    if meta.get("quiet"):
        # "Don't bring this up" (2026-12-06): the owner asked for this fact
        # only when a question touches it, and the card's core goes into
        # every local turn (the memory and health review of 2026-12-12).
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
        lines.append({"text": text, "by": BY_FACT, "fact_id": fact["id"],
                      "section": SECTION_DEFAULT, "confirmed": 0.0})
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


def make_draft(facts, pinned_ids=()) -> dict:
    """Make a draft from `facts` and keep it for the owner's yes, when it
    differs from the card in force. The owner's own lines are carried over
    first and never dropped. Returns {"changed": bool, "added": [...],
    "removed": [...]}, with "why": "not_saved" when it could not be kept.
    Does nothing while the switch is off."""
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
        else:
            state["draft"] = {"made": time.time(), "lines": lines}
        if not _save(state):
            return {"changed": False, "added": [], "removed": [], "why": "not_saved"}
        return {"changed": state["draft"] is not None, **change}


def approve() -> bool:
    """The owner's yes: the draft becomes the card. False when none waits."""
    with _LOCK:
        state = load()
        draft = state["draft"]
        if not draft:
            return False
        now = time.time()
        had = {(x["by"], x["fact_id"], x["text"]): x for x in state["about"]}
        kept = []
        for ln in draft["lines"]:
            old = had.get((ln["by"], ln["fact_id"], ln["text"]))
            # A line that was already on the card keeps its section and its
            # "last confirmed" date; a new one was just said yes to.
            kept.append(dict(ln, section=old["section"], confirmed=old["confirmed"])
                        if old else dict(ln, confirmed=now))
        state["about"] = kept
        state["draft"] = None
        state["approved"] = now
        if not state["last_check"]:
            # A card made just now is not asked "still right?" a second
            # later: the first check is a week after the first yes.
            state["last_check"] = now
        return _save(state)


def reject() -> bool:
    """The owner's no: the draft is thrown away, the card stays."""
    with _LOCK:
        state = load()
        if not state["draft"]:
            return False
        state["draft"] = None
        return _save(state)


def add_own_line(text, section=None) -> bool:
    """A line the owner wrote or edited. Highest trust; never overwritten.
    `section` is where it sits (any short name; Health stays on this PC)."""
    line = _clean_line(text)
    if not line:
        return False
    name = clean_section(section)
    with _LOCK:
        state = load()
        if any(x["text"] == line for x in state["about"]):
            return True
        if sum(len(x["text"]) + 3 for x in state["about"]) + len(line) > ABOUT_CHAR_CAP:
            return False
        names = {x["section"] for x in state["about"]}
        if name not in names and len(names) >= MAX_SECTIONS:
            return False
        state["about"].append({"text": line, "by": BY_YOU, "fact_id": None,
                               "section": name, "confirmed": time.time()})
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
        if gone and not _save(state):
            return 0
        return gone


# --------------------------------------------------------------------------
#   What a chat is given
# --------------------------------------------------------------------------

# A small core every time, the rest only when it fits (the owner's choice
# from the memory review, 2026-12-06, Decision 1 "B"). Research in 2026 ("the
# hidden costs of personalization", 13 models) found the PROFILE is the main
# reason memory makes answers drag in personal details and agree too much. So
# a chat turn with a question gets:
#   * the core: Everyday lines, the owner's own lines first, up to
#     CORE_CHAR_CAP characters (about 200 tokens) - so "what should I cook?"
#     still has "vegetarian";
#   * any other line (an Everyday line past the cap, or a line in Career,
#     Health or any other section) ONLY when the question shares a word with
#     that line or names its section.
# message() with no question is the whole card, as before (the apps' preview).
CORE_CHAR_CAP = 800
_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset((
    "about", "after", "again", "also", "been", "being", "could", "does", "doing",
    "from", "have", "having", "into", "just", "like", "likes", "make", "more",
    "most", "much", "only", "other", "over", "should", "some", "than", "that",
    "their", "them", "then", "there", "these", "they", "this", "very", "want",
    "what", "when", "where", "which", "while", "with", "would", "your", "owner",
    "owners", "help", "tell", "know", "need", "thing", "things", "good"))


def _stems(text) -> set:
    """Plain word stems of `text`: lower case, four letters or more, common
    words left out, a trailing s/es/ing/ed cut. Fixed rules, no model."""
    out = set()
    for w in _WORD.findall(str(text or "").lower()):
        if len(w) < 4 or w in _STOP:
            continue
        for suf in ("ing", "ed", "es", "s"):
            if len(w) - len(suf) >= 4 and w.endswith(suf):
                w = w[:-len(suf)]
                break
        out.add(w)
    return out


def _fits(line: dict, q: set) -> bool:
    return bool(q) and bool((_stems(line["text"]) | _stems(line["section"])) & q)


def _core(lines: list) -> tuple:
    """(the indexes of the core lines, the characters they take): Everyday,
    the owner's own lines first, within CORE_CHAR_CAP."""
    core_ids, used = set(), 0
    everyday = [i for i, x in enumerate(lines) if x["section"] == SECTION_DEFAULT]
    everyday.sort(key=lambda i: (lines[i]["by"] != BY_YOU, i))
    for i in everyday:
        n = len(lines[i]["text"]) + 3
        if used + n > CORE_CHAR_CAP:
            continue
        core_ids.add(i)
        used += n
    return core_ids, used


def core_chars() -> int:
    """How many characters the core lines take on a chat turn now, or 0 when
    the card is off or empty. jarvis_memory keeps this much of the one total
    cap for the card before it chooses facts (2026-12-13). Never raises."""
    try:
        state = load()
        if not state["enabled"] or not state["about"]:
            return 0
        return _core(state["about"])[1]
    except Exception:  # noqa: BLE001
        return 0


def _room_for_other_lines(core_used: int):
    """How many characters the card's non-core lines may take on this turn
    under the owner's one total cap: what jarvis_memory says is left after
    the facts it chose, or, when it chose none on this turn, the total less
    the core. None when that module or its cap cannot be read (no cap)."""
    try:
        import jarvis_memory as _mem
        room = _mem.recall_room()
        if room is None:
            room = _mem.recall_total_chars() - int(core_used)
        return max(0, int(room))
    except Exception:  # noqa: BLE001
        return None


def chosen_lines(lines: list, question, room=None) -> list:
    """Which card lines a chat turn about `question` gets, in card order:
    the core (Everyday, the owner's own lines first, within CORE_CHAR_CAP),
    plus every other line that shares a word with the question - and, when
    `room` is given (the owner's one total cap, 2026-12-13), only as many of
    those other lines, in card order, as fit in `room` characters. The core
    is always kept."""
    q = _stems(question)
    core_ids, _used = _core(lines)
    keep = set(core_ids)
    left = None if room is None else int(room)
    for i, x in enumerate(lines):
        if i in core_ids or not _fits(x, q):
            continue
        n = len(x["text"]) + 3
        if left is not None:
            if n > left:
                continue
            left -= n
        keep.add(i)
    return [x for i, x in enumerate(lines) if i in keep]


def message(question=None) -> dict | None:
    """The system message a LOCAL chat turn gets, or None (switch off, empty
    card, nothing that fits, or anything wrong). With `question`, the core
    plus the lines that fit it (chosen_lines); without, the whole card.
    Never raises."""
    try:
        state = load()
        if not state["enabled"] or not state["about"]:
            return None
        lines = state["about"]
        if question is not None:
            lines = chosen_lines(lines, question,
                                 room=_room_for_other_lines(_core(lines)[1]))
            if not lines:
                return None
        body = "\n".join(
            "- " + (x["text"] if x["section"] == SECTION_DEFAULT
                    else "(" + x["section"] + ") " + x["text"])
            for x in lines)
        return {"role": "system", "content": ABOUT_HEADER + "\n" + body}
    except Exception:  # noqa: BLE001
        return None


# --------------------------------------------------------------------------
#   Keeping the card true: Forget, and the weekly "still right?" check
# --------------------------------------------------------------------------

def _fact_is_live(row) -> bool:
    """A stored fact row that is current now, with its words still there."""
    if not isinstance(row, dict) or not _clean_line(row.get("text")):
        return False
    if row.get("retired_at") or row.get("erased_at"):
        return False
    if _meta(row).get("quiet"):
        # A line built from a fact the owner later marked "Don't bring this
        # up" comes off the card, as Forget's does (2026-12-12).
        return False
    valid_to = row.get("valid_to")
    return not (isinstance(valid_to, (int, float)) and valid_to <= time.time())


def reconcile_store(store) -> int:
    """`reconcile`, asking the memory store which facts are still current -
    so Forget, Erase and "wrong" take their card line with them. Never
    raises (a chat turn must not fail over the card); 0 when it cannot ask."""
    try:
        state = load()
        ids = {x["fact_id"] for x in state["about"] if x["by"] == BY_FACT}
        if state["draft"]:
            ids |= {x["fact_id"] for x in state["draft"]["lines"]
                    if x["by"] == BY_FACT}
        live = [i for i in ids if _fact_is_live(store.get(i))]
        return reconcile(live)
    except Exception:  # noqa: BLE001
        return 0


def check_due(now=None) -> bool:
    """Is it time for the weekly "still right?" check? Only with the card on,
    with something on it, and a week after the last one."""
    state = load()
    when = time.time() if now is None else now
    return (state["enabled"] and bool(state["about"])
            and when - state["last_check"] >= CHECK_EVERY_DAYS * 86400)


def check_items() -> list:
    """The lines to ask about: the ones confirmed longest ago, at most
    CHECK_MAX_LINES. Each is one tap - "Yes" or "Not any more"."""
    rows = sorted(load()["about"], key=lambda x: x["confirmed"])
    return [{"text": x["text"], "by": x["by"], "section": x["section"],
             "fact_id": x["fact_id"]} for x in rows[:CHECK_MAX_LINES]]


def check_answer(text, still_right) -> dict:
    """One answer. Right: the line's "last confirmed" date moves to now. Not
    any more: the line comes off the card, and the answer says which fact it
    was built from, so the caller can retire that fact too (otherwise the next
    draft would put it straight back). {"ok": bool, "fact_id": int | None}."""
    line = _clean_line(text)
    with _LOCK:
        state = load()
        hit = next((x for x in state["about"] if x["text"] == line), None)
        if hit is None:
            return {"ok": False, "fact_id": None}
        if still_right:
            hit["confirmed"] = time.time()
        else:
            state["about"] = [x for x in state["about"] if x is not hit]
        ok = _save(state)
        return {"ok": ok, "fact_id": hit["fact_id"] if not still_right else None}


def check_done() -> bool:
    """The check is finished: the next one is a week away."""
    with _LOCK:
        state = load()
        state["last_check"] = time.time()
        return _save(state)


def check_later() -> bool:
    """Not now: ask again tomorrow."""
    with _LOCK:
        state = load()
        state["last_check"] = time.time() - (CHECK_EVERY_DAYS - 1) * 86400
        return _save(state)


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


def _why(line: dict, lookup) -> str:
    """One plain sentence on where a line came from."""
    if line["by"] == BY_YOU:
        return "You wrote this."
    when = ""
    try:
        row = lookup(line["fact_id"]) if lookup else None
        created = row.get("created") if isinstance(row, dict) else None
        if isinstance(created, (int, float)) and created > 0:
            when = " on " + time.strftime("%d %b %Y", time.localtime(created))
    except Exception:  # noqa: BLE001
        when = ""
    return "Built from something you told Atlas" + when + "."


def view(lookup=None) -> dict:
    """What an app shows: the card (flat `about`, and `lines` with each line's
    section, source and last-confirmed date), a waiting draft with its change,
    the style card, the switch, and the weekly check. `lookup(fact_id)` may
    return the stored fact so a line can say where it came from."""
    state = load()
    change = (diff(state["about"], state["draft"]["lines"])
              if state["draft"] else None)
    sections = []
    for x in state["about"]:
        if x["section"] not in sections:
            sections.append(x["section"])
    return {"enabled": state["enabled"],
            "about": [x["text"] for x in state["about"]],
            "lines": [{"text": x["text"], "by": x["by"], "section": x["section"],
                       "why": _why(x, lookup), "confirmed": x["confirmed"],
                       "local_only": is_local_only(x["section"])}
                      for x in state["about"]],
            "sections": sections,
            "draft": ([x["text"] for x in state["draft"]["lines"]]
                      if state["draft"] else None),
            "change": change,
            "style": [x["text"] for x in state["style"]],
            "approved": state["approved"],
            "check": {"due": check_due(),
                      "last": state["last_check"],
                      "items": check_items() if check_due() else []}}


# --------------------------------------------------------------------------
#   The routes' work (jarvis_hud.py stays thin, like jarvis_memory.handle_*)
# --------------------------------------------------------------------------

_ACTIONS = {"switch", "propose", "approve", "reject", "add", "remove",
            "check_answer", "check_later", "check_done", "style"}


def handle_get(store=None) -> tuple:
    """GET /api/about -> (200, view). Drops a line whose fact is gone first."""
    if store is not None:
        reconcile_store(store)
    lookup = (lambda fid: store.get(fid)) if store is not None else None
    return 200, view(lookup)


def handle_post(body, store=None, retire=None) -> tuple:
    """POST /api/about -> (status, reply). ONE action per request:

      {"action": "switch", "enabled": true|false}
      {"action": "propose"}                       draft a card from facts
      {"action": "approve"} / {"action": "reject"}
      {"action": "add", "text": "...", "section": "Career"}
      {"action": "remove", "text": "..."}
      {"action": "check_answer", "text": "...", "still_right": true|false}
      {"action": "check_later"} / {"action": "check_done"}
      {"action": "style", "lines": ["..."]}

    `store` is the memory store (facts, pins); `retire(fact_id)` retires a
    fact the owner says is not true any more. Nothing here calls a model."""
    if not isinstance(body, dict) or body.get("action") not in _ACTIONS:
        return 400, {"ok": False, "error": "need an action: "
                     + ", ".join(sorted(_ACTIONS))}
    action = body["action"]
    bad = SF.problem(path())
    if bad:                    # said before anything is looked at or changed
        return 503, {"ok": False, "error": bad}
    ok = False
    extra = {}
    if action == "switch":
        if not isinstance(body.get("enabled"), bool):
            return 400, {"ok": False, "error": 'need "enabled": true or false'}
        ok = set_enabled(body["enabled"])
    elif action == "propose":
        if store is None:
            return 503, {"ok": False, "error": "memory is not available"}
        try:
            facts = store.current_facts(limit=400, topics="use")
            pins = [p["id"] for p in store.profile(topics="use")]
        except Exception:  # noqa: BLE001
            return 500, {"ok": False, "error": "could not read the facts"}
        extra = make_draft(facts, pins)
        ok = extra.get("why") != "not_saved"
        if not ok:
            extra["error"] = "The draft could not be saved, so nothing was changed. Try again."
    elif action == "approve":
        ok = approve()
    elif action == "reject":
        ok = reject()
    elif action in ("add", "remove", "check_answer"):
        text = body.get("text")
        if not isinstance(text, str) or not text.strip():
            return 400, {"ok": False, "error": 'need "text"'}
        if action == "add":
            sec = body.get("section")
            if sec is not None and not isinstance(sec, str):
                return 400, {"ok": False, "error": '"section" must be words'}
            ok = add_own_line(text, sec)
        elif action == "remove":
            ok = remove_line(text)
        else:
            right = body.get("still_right")
            if not isinstance(right, bool):
                return 400, {"ok": False, "error": 'say whether the line is still right: true or false'}
            out = check_answer(text, right)
            ok = out["ok"]
            fid = out["fact_id"]
            if ok and fid is not None and retire is not None:
                try:
                    retire(fid)
                except Exception:  # noqa: BLE001 - the line is already off
                    extra = {"retired": False}
    elif action == "check_later":
        ok = check_later()
    elif action == "check_done":
        ok = check_done()
    else:  # style
        lines = body.get("lines")
        if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
            return 400, {"ok": False, "error": 'need "lines": a list of words'}
        ok = set_style_lines(lines)
    lookup = (lambda fid: store.get(fid)) if store is not None else None
    return (200 if ok else 409), {"ok": bool(ok), "action": action, **extra,
                                  "view": view(lookup)}
