"""jarvis_capability_card.py - the Live Capability Truth Card (PR1; card gate OFF).

THE PROBLEM THIS EXISTS FOR. On this PC the local model is offered a changing
subset of Atlas's 90 built-in tools, but it is told nothing about the rest: not
which tools are built in and switched off, and not that a screen of tools
exists at all. So it guesses - "I can only read your notes, not delete them",
"The Price Radar is off; all other tools are available", "I've proposed turning
on notes search ... approve the card in the HUD" - while no card exists. The
measured cost of that blindness is worse than a wrong sentence: when a question
mentions a TOOL that is switched off, the top-K tool selector finds no enabled
match and falls back to sending all 46 enabled schemas (14,500 tokens on this
PC). The card is the cheap, honest answer to "what can this Atlas actually do,
and what is merely off".

WHAT IT IS. A compact, deterministic, registry-generated DATA system
message: every one of the built-in tools, grouped by the same areas the
chat's own "what tools do you have" answer uses, split into ON (listed in
`[tools].enabled`) and OFF (built in, switched off), with one marker for
"may ask for an approval card". It is injected immediately after the rules
block (the same post-rules slot jarvis_manner.py and jarvis_answer_style.py
use), so Ollama's stable prefix stays a prefix and nothing volatile is added
to it.

SESSION-INVARIANT (the owner's 2026-11-30 11:00 ruling Q2). The text is a
PURE function of the owner's settings file, the tool registry and the gate's
validated tier table. The per-turn `offered` set is accepted on this module's
API for the callers that have it, but it NEVER changes a byte of the text or
the cache key: a card that varies with each turn's offered set mutates inside
the cached prompt prefix, which invalidates Ollama's KV cache between turn 1
and turn 2 and was measured as PR4's turn-2 TTFT regression. Per-turn routing
detail lives in the router's own selection/telemetry, never in this prefix.
The render is deterministic: the same registries and settings always produce
the same bytes, so one conversation's prefix stays hot to the end.

THE SWITCH. `[tools] dynamic_tool_routing` in the owner's jarvis-framework.toml:
`"off"`, `"shadow"` and `"on"`. This module's own reader (`routing_mode` below)
treats a missing/unreadable/unknown value as **"off"**: that is PR1's shipped
default, and with "off" the card message is not built, so the request is
byte-identical to before the module existed. PR2's `jarvis_tool_router.py`
reads the SAME key with **"shadow"** as its default (it computes and records a
selection while the legacy schemas are still sent); the two defaults describe
different jobs - the card is extra prompt text, the router's shadow mode is
telemetry - and `jarvis_agent` wires them separately. "on" sends the card.

HONEST DEGRADATION. If the tool registry or the owner's enabled list cannot be
read, ONE line says the card is UNREADABLE - never a partial list dressed up
as complete (the repository's fail-closed rule). If only the approval gate
cannot be read, every tool is still listed and the card says the approval
markers are unavailable; it never guesses one.

SIZE. The faithful render of the real 90-tool registry measured 2,541 characters
before the vault/schedule tools were added; the ceiling is MAX_CHARS (3,200), set
by the owner's 2026-11-29 audit so the faithful render keeps every tool named
when those tools land. Every tool is named; nothing is ever dropped to fit. If a
faithful render would still exceed the ceiling the compact render is used and a
warning is logged (never a silent empty card). The render is deterministic: the
same registries and settings always produce the same bytes, so the prefix cache
stays hot.
"""
from __future__ import annotations

import threading
import warnings
from typing import Any, Callable, Optional

#: The values the owner's switch accepts. Anything else reads as "off".
MODES = ("off", "shadow", "on")

#: The hard ceiling for a faithful render of the real registry. The measured
#: naive render of this registry was 2,541 chars; PR1's ruling set 2,800, and the
#: owner's 2026-11-29 audit raised it to 3,200 so the vault/schedule tools still
#: fit with every tool named. Over it, the compact render is used and a warning
#: is logged; it is never a silent empty card.
MAX_CHARS = 3200

#: The first line, so a reader (and a test) can tell the card at a glance.
HEADER = "[ATLAS LIVE CAPABILITIES - read from this PC's own tool list]"

#: The one honest line sent when nothing can be read. Sent INSTEAD of a card.
UNREADABLE_TEXT = (
    HEADER + "\n"
    "UNREADABLE: Atlas could not read which tools are built in or switched on "
    "right now. Do not guess, and do not say a capability is missing - say you "
    "cannot check at the moment."
)

_LEGEND_MAY_ASK = "* = may ask for your approval before it acts."
_LEGEND_NO_MARKERS = ("(Approval markers unavailable on this build: every tool "
                      "is listed; do not guess whether one asks.)")
_RULES = (
    "RULES: 1. Every tool named below is built in - never say Atlas lacks one.",
    "2. A tool in an OFF list is built in but switched off in your settings: "
    "say that plainly, and offer to switch it on.",
    "3. Never say a card was raised or is waiting unless a tool call in this "
    "turn returned one.",
    "4. Only a tool that was actually offered to you may be called on this "
    "turn; this card says what this Atlas can do, not every schema it sent.",
)

_LOCK = threading.Lock()
_CACHE: dict = {}


def routing_mode(framework: Optional[dict] = None) -> str:
    """`[tools] dynamic_tool_routing` - "off", "shadow" or "on".

    A missing file, a missing key, an unreadable config or any unrecognised
    value means "off": an old settings file never changes behaviour silently.
    `framework` is injectable for tests; otherwise `jarvis_framework` is
    imported lazily (it is a base module, absent on an older install).
    """
    try:
        if framework is None:
            import jarvis_framework

            framework = jarvis_framework.load_framework() or {}
        raw = ((framework.get("tools") or {}).get("dynamic_tool_routing"))
    except Exception:                              # noqa: BLE001 - fail closed
        return "off"
    mode = str(raw if raw is not None else "").strip().lower()
    return mode if mode in MODES else "off"


def _nothing(reason: str) -> dict:
    return {"ok": False, "unreadable": True, "text": UNREADABLE_TEXT,
            "chars": len(UNREADABLE_TEXT), "reason": reason,
            "built": 0, "on": 0, "off": 0, "groups": 0,
            "may_ask": (), "held_back": (), "markers": False}


def _module(name: str):
    import importlib

    return importlib.import_module(name)


def _area_rows(agent, quick) -> list:
    """[(area, [tool, ...])] from jarvis_quick's own display grouping.

    The chat's "what groups of tools do you have" answer already builds its
    areas from `jarvis_quick._tool_area_rows`; the card uses the SAME mapping
    so the two can never disagree about a group's name or a tool's area. The
    mapper is required to account for every tool exactly once; a mapper that
    loses or duplicates a name is refused (the card would be a partial list).
    """
    names = list(agent.TOOLS)
    rows = list(quick._tool_area_rows(names))
    flat = [str(n) for _area, members in rows for n in members]
    if sorted(flat) != sorted(str(n) for n in names) or len(set(flat)) != len(flat):
        raise LookupError("the tool area mapping does not account for every tool")
    return [(str(area), [str(n) for n in members]) for area, members in rows]


def _fallback_rows(agent) -> list:
    """The agent's own TOOL_GROUPS, for an install whose display mapper is
    missing. Every name is still accounted for; a name in no group lands in
    "Other". This is a last resort, never preferred."""
    names = [str(n) for n in agent.TOOLS]
    known = set()
    rows = []
    for group, _what, members in getattr(agent, "TOOL_GROUPS", ()) or ():
        got = [str(n) for n in members if str(n) in agent.TOOLS and str(n) not in known]
        known.update(got)
        if got:
            rows.append((str(group), got))
    rest = [n for n in names if n not in known]
    if rest:
        rows.append(("Other", rest))
    return rows


def _markers_for(agent, gate) -> Optional[dict]:
    """{tool: bool may ask}, or None when the gate or its table cannot be read.

    One marker, `*`, and it can only ever mean "may ask": some tiers depend on
    a call's own arguments, and five read tools are card-free on purpose, so
    the card never promises that an unmarked tool cannot ask.

    Two sources, exactly the two the turn itself uses: the agent's own
    NEEDS_A_PERSON table (tools that only ever run on a person's yes) and the
    gate's validated tier table for the action the tool really looks up -
    `Tool.gate_lookup_name`, the SAME name the call passes to the gate. The
    tier table is read AFTER those lookups because the gate synthesises its
    per-tool rows from them (`jarvis_gate._tiers`; the Android builder reads it
    the same way). An action the gate does not know is forced to "ask" there
    too, so it is marked rather than guessed card-free. A gate that cannot be
    read means NO markers at all, said plainly - never a guess.
    """
    try:
        needs = getattr(agent, "NEEDS_A_PERSON", {}) or {}
        actions = {}
        for name in agent.TOOLS:
            lookup = str(name)
            tool = agent.TOOLS.get(name)
            fn = getattr(tool, "gate_lookup_name", None)
            if callable(fn):
                try:
                    lookup = str(fn({}) or name)
                except Exception:                  # noqa: BLE001 - keep the name
                    lookup = str(name)
            actions[str(name)] = gate.action_for_tool(lookup)[0]
        tiers = gate._tiers()                       # the gate's one validated table
        out = {}
        for name, action in actions.items():
            tier = str(tiers.get(action, "ask"))
            out[name] = (name in needs) or tier not in ("auto", "notify", "never")
        return out
    except Exception:                              # noqa: BLE001 - unknown, not guessed
        return None


def _render(rows, enabled, markers, *, compact: bool = False) -> str:
    """Render the SESSION-INVARIANT card: ON = in `[tools].enabled`, OFF = the rest.

    No per-turn `offered` set and no held-back marker reaches this text, on
    purpose: the card is the cached prompt prefix, so it must not change between
    the turns of one conversation (owner's 2026-11-30 11:00 ruling Q2 - a card
    that did was the measured PR4 turn-2 TTFT regression). Per-turn routing
    detail belongs to the router's own telemetry, never to this prefix.
    """
    on = [n for _a, members in rows for n in members if n in enabled]
    off = [n for _a, members in rows for n in members if n not in enabled]
    lines = [HEADER]
    if compact:
        lines.append("Built in: %d. ON (in your settings): %d. OFF (built in, "
                     "switched off): %d."
                     % (len(on) + len(off), len(on), len(off)))
    else:
        lines.append("Built in: %d tools. ON (in your settings): %d. OFF (built "
                     "in, switched off): %d."
                     % (len(on) + len(off), len(on), len(off)))
    if markers is None:
        lines.append(_LEGEND_NO_MARKERS)
    elif any(markers.get(n) for n in on):
        lines.append(_LEGEND_MAY_ASK)
    for area, members in rows:
        on_here = [n for n in members if n in enabled]
        off_here = [n for n in members if n not in enabled]
        if not on_here and not off_here:
            continue
        parts = []
        if on_here:
            parts.append("ON " + " ".join(_marked(n, markers) for n in on_here))
        if off_here:
            parts.append("OFF " + " ".join(off_here))
        lines.append("- %s: %s" % (area, " | ".join(parts)))
    lines.extend(_RULES if not compact else _RULES[:2] + (_RULES[3],))
    return "\n".join(lines)


def _marked(name: str, markers: Optional[dict]) -> str:
    if markers is not None and markers.get(name):
        return name + "*"
    return name


def build(*, agent: Any = None, quick: Any = None, gate: Any = None,
          enabled: Optional[set] = None, offered: Optional[list] = None,
          markers: Any = "auto") -> dict:
    """The session-invariant card for these settings, or the one honest UNREADABLE line.

    `agent`/`quick`/`gate` are injectable for tests; otherwise they are
    imported lazily so importing this module stays cheap and safe. `enabled` is
    the set of tool names the owner's settings file lists (None means "ask the
    agent's live `enabled_tools_for_turn`"). SENDS THE CARD INVARIANT: `offered`
    is accepted because callers have it, but it is deliberately unused - the
    text is built from `enabled` alone, so two turns of one conversation send
    identical card bytes (owner's 2026-11-30 11:00 ruling Q2). `markers` is
    "auto" to read the gate, a dict to use, or None to state the markers are
    unavailable.
    """
    try:
        agent = agent if agent is not None else _module("jarvis_agent")
        names = [str(n) for n in agent.TOOLS]
        if not names:
            return _nothing("the tool registry is empty")
    except Exception as exc:                       # noqa: BLE001 - fail closed
        return _nothing("the tool registry could not be read (%s)" % type(exc).__name__)
    try:
        if enabled is None:
            try:
                enabled = agent.enabled_tools_for_turn()
            except Exception:                  # noqa: BLE001 - fail closed
                return _nothing("the settings file could not be read")
        enabled_set = {str(n) for n in enabled}
    except Exception as exc:                       # noqa: BLE001 - fail closed
        return _nothing("the settings file could not be read (%s)"
                        % type(exc).__name__)
    enabled_set &= set(names)
    try:
        if quick is None:
            quick = _module("jarvis_quick")
        rows = _area_rows(agent, quick)
        mapping = "display-areas"
    except Exception:
        try:
            rows = _fallback_rows(agent)
            mapping = "tool-groups"
        except Exception as exc:                   # noqa: BLE001 - fail closed
            return _nothing("the tool grouping could not be read (%s)"
                            % type(exc).__name__)
    if markers == "auto":
        if gate is None:
            try:
                gate = _module("jarvis_gate")
            except Exception:                      # noqa: BLE001
                gate = None
        marker_map = _markers_for(agent, gate) if gate is not None else None
    elif markers is None:
        marker_map = None
    else:
        marker_map = dict(markers)
    text = _render(rows, enabled_set, marker_map)
    if len(text) > MAX_CHARS:
        # Kept as a safety net, but it must never be silent: the faithful render
        # is the designed card, so a compact fallback means the registry outgrew
        # the ceiling and somebody has to decide what to compress.
        shorter = _render(rows, enabled_set, marker_map, compact=True)
        if len(shorter) < len(text):
            warnings.warn(
                "capability card fell back to the compact render: the faithful "
                "render is %d chars, over the %d ceiling" % (len(text), MAX_CHARS),
                RuntimeWarning, stacklevel=2)
            text = shorter
    if len(text) > MAX_CHARS:
        warnings.warn(
            "capability card is UNREADABLE: even the compact render is %d chars, "
            "over the %d ceiling" % (len(text), MAX_CHARS),
            RuntimeWarning, stacklevel=2)
        return _nothing("the faithful render is %d chars, over the %d ceiling"
                        % (len(text), MAX_CHARS))
    may_ask = [n for n in names if marker_map and marker_map.get(n)]
    return {"ok": True, "unreadable": False, "text": text, "chars": len(text),
            "reason": "", "built": len(names), "on": len(enabled_set),
            "off": len(names) - len(enabled_set), "groups": len(rows),
            "may_ask": tuple(may_ask),
            # Per-turn detail moved to the router's telemetry (Q2); the card
            # itself can no longer hold it without breaking the prefix cache.
            "held_back": (),
            "markers": marker_map is not None, "mapping": mapping}


def _markers_key(markers) -> tuple:
    """A hashable, state-complete cache key for the `markers` argument.

    `"auto"`/None are their own keys. A dict is fingerprinted by its sorted
    (name, may-ask) pairs, so two different marker maps can never collide on a
    shared "dict" placeholder and be served each other's card.
    """
    if isinstance(markers, dict):
        return ("dict", tuple(sorted((str(k), bool(v)) for k, v in markers.items())))
    return (markers,)


def cached_build(*, agent=None, quick=None, gate=None, enabled=None,
                 offered=None, markers="auto") -> dict:
    """`build`, cached on the SESSION-INVARIANT inputs only.

    The card sits in the model prefix, so it is built once per distinct
    (settings, markers) state and reused: repeated rounds of one turn, a
    warm-up followed by the real first turn, and turn 2 of the same conversation
    must send identical bytes. `offered` is accepted for caller compatibility
    and DELIBERATELY not keyed or read - a per-turn offered set must never split
    this cache or change the text (owner's 2026-11-30 11:00 ruling Q2).
    If the live settings read fails, `build` produces the honest UNREADABLE card
    and the "unresolved" key caches that answer, never a stale readable one.
    """
    unresolved = "<unresolved>"
    resolved_enabled = enabled
    agent_module = agent
    try:
        agent_module = agent if agent is not None else _module("jarvis_agent")
        if resolved_enabled is None:
            resolved_enabled = set(agent_module.enabled_tools_for_turn())
    except Exception:                              # noqa: BLE001 - build fails closed
        resolved_enabled = None if resolved_enabled is None else resolved_enabled
    if resolved_enabled is None:
        key_enabled = (unresolved,)
    else:
        key_enabled = frozenset(str(n) for n in resolved_enabled)
    key = (key_enabled, _markers_key(markers))
    with _LOCK:
        got = _CACHE.get(key)
    if got is not None:
        return got
    made = build(agent=agent_module, quick=quick, gate=gate,
                 enabled=resolved_enabled, offered=None, markers=markers)
    with _LOCK:
        if len(_CACHE) > 8:
            _CACHE.clear()
        _CACHE[key] = made
    return made


def message(*, enabled: Optional[set] = None, agent: Any = None,
            quick: Any = None, gate: Any = None,
            offered: Optional[list] = None) -> dict:
    """The card as a system message: {"role": "system", "content": text}.

    Session-invariant: `offered` is accepted for compatibility and never
    reaches the text, so every turn of one conversation sends the same bytes.
    """
    got = cached_build(agent=agent, quick=quick, gate=gate, enabled=enabled,
                       offered=offered)
    return {"role": "system", "content": got["text"]}


def place(messages: list, card: Optional[dict]) -> list:
    """`messages` with `card` inserted immediately after the rules block.

    Pure: the input list is not changed. The card is placed only when the
    first message is the rules (a system message) - the documented shape
    `jarvis_agent.dress_messages` guarantees - and never twice.
    """
    if not card or not messages:
        return messages
    content = card.get("content") if isinstance(card, dict) else None
    if not content:
        return messages
    first = messages[0]
    if not (isinstance(first, dict) and first.get("role") == "system"):
        return messages
    for near in messages[:2]:
        if isinstance(near, dict) and near.get("content") == content:
            return messages
    return [first, {"role": "system", "content": content}] + list(messages[1:])
