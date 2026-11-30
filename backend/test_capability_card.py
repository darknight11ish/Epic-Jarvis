#!/usr/bin/env python3
"""test_capability_card.py - the Live Capability Truth Card (PR1, flag OFF).

What this suite has to prove, and why each row exists:

* the owner's switch decides everything, and "off" is the default: a missing
  key, an unreadable config or a value nobody offered reads as "off", so an old
  settings file never changes what the model is sent;
* with "off" NO card message is built and a real turn's request is
  byte-identical to before the module existed (proven on the real seam,
  jarvis_agent.run_local_turn, not by calling a helper);
* with "on" the card is a DATA system message directly after the rules block,
  before the owner's question - the slot shape jarvis_manner.py and
  jarvis_answer_style.py use - and the rules block itself is untouched
  (LANE_SYSTEM stays the Modelfile's block; test_agent.py pins that);
* the card is SESSION-INVARIANT (the owner's 2026-11-30 11:00 ruling Q2): its
  text is a pure function of `[tools].enabled`, the registry and the gate's
  stable tiers - the per-turn `offered` set never changes a byte or splits the
  cache, because a card that varied between turn 1 and turn 2 invalidated
  Ollama's cached prefix and was PR4's measured turn-2 TTFT regression;
* the card is built from the REAL registry and the chat's own display grouping:
  every tool is named exactly once, nothing is dropped, ON is the settings set,
  OFF is the rest, and the faithful render stays under the 3,200-character
  ceiling (the owner's 2026-11-29 audit raised it from 2,800);
* every tool is accounted for even when the display mapper is missing (the
  agent's own group table is the fallback), and a mapper that loses a tool is
  refused rather than trusted;
* a card-asking marker may only ever say "may ask" (tools where either the
  agent's NEEDS_A_PERSON says a person's yes is required, or the gate's own
  tier says "ask"), and an unreadable gate means no markers at all, said
  plainly - never a guessed marker;
* honest degradation: a registry or settings file that cannot be read sends ONE
  "UNREADABLE" line instead of a partial list dressed up as complete;
* the render is deterministic (same inputs, same bytes) and mentions no module
  name, so the prefix cache stays hot and nobody reads jargon;
* placing the card is pure and idempotent - the input list is never changed,
  the rules stay first, and the same card is never added twice.

Run: py -3 -B backend/test_capability_card.py   (with JARVIS_BACKEND cleared)
"""

import os
import sys
import tempfile
import types
import warnings
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

# The same isolation the other suites use: the owner's own jarvis-framework.toml
# and settings must not reach this suite's builds. Set BEFORE any product module
# is imported.
_CFG = tempfile.TemporaryDirectory(prefix="capability-card-cfg-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name

PASSED, FAILED = [], []


def check(name, condition, detail=""):
    if condition:
        PASSED.append(name)
        print(f"ok   {name}")
    else:
        FAILED.append(name)
        print(f"FAIL {name}  {detail}")


def _fresh_card():
    """The card module's process-wide text cache, emptied for one case."""
    CARD._CACHE.clear()


class _Tool:
    """The one attribute the card reads off a tool: its gate lookup name."""

    def __init__(self, lookup=None):
        if lookup is not None:
            self.gate_lookup_name = lambda _args: lookup


class _FakeAgent:
    def __init__(self, names, needs=(), groups=(), fails=False):
        self.TOOLS = {n: _Tool() for n in names}
        self.NEEDS_A_PERSON = {n: "test" for n in needs}
        self.TOOL_GROUPS = tuple(groups)
        self._fails = fails
        self.enabled_calls = 0

    def enabled_tools_for_turn(self):
        self.enabled_calls += 1
        if self._fails:
            raise OSError("settings unreadable")
        return set(self.TOOLS)

    def offered_tools(self, enabled):
        if self._fails:
            raise OSError("offered unreadable")
        if enabled is None:
            return list(self.TOOLS)
        return [n for n in self.TOOLS if n in set(enabled)]


class _FakeQuick:
    def __init__(self, rows):
        self._rows = rows

    def _tool_area_rows(self, names):
        wanted = [str(n) for n in names]
        return [(area, [n for n in members if n in wanted]) for area, members in self._rows]


class _FakeGate:
    def __init__(self, tiers):
        self._tiers_map = dict(tiers)

    def action_for_tool(self, lookup):
        return (str(lookup), True)

    def _tiers(self):
        return dict(self._tiers_map)


def t_the_switch_defaults_to_off():
    check("a config with no [tools] table is off",
          CARD.routing_mode(framework={}) == "off")
    check("a config with no dynamic_tool_routing key is off",
          CARD.routing_mode(framework={"tools": {}}) == "off")
    check("an unreadable config value is off",
          CARD.routing_mode(framework={"tools": {"dynamic_tool_routing": None}}) == "off")
    check("a value nobody offered is off, not a silent enable",
          CARD.routing_mode(framework={"tools": {"dynamic_tool_routing": "yes"}}) == "off")
    check("a wrong type is off",
          CARD.routing_mode(framework={"tools": {"dynamic_tool_routing": 1}}) == "off")
    check("a damaged framework value is off",
          CARD.routing_mode(framework={"tools": "not a table"}) == "off")

    off = _FakeAgent(["calculator"])
    got = CARD.build(agent=off, quick=_FakeQuick([]), markers=None,
                     enabled=None, offered=["calculator"])
    check("a real build under the default still works", got["ok"], repr(got))


def t_the_switch_reads_the_owner_file():
    check('"on" enables the card',
          CARD.routing_mode(framework={"tools": {"dynamic_tool_routing": "on"}}) == "on")
    check('"ON" is accepted in any case',
          CARD.routing_mode(framework={"tools": {"dynamic_tool_routing": "ON"}}) == "on")
    check('"shadow" is accepted (PR2 mode; behaves as off here)',
          CARD.routing_mode(framework={"tools": {"dynamic_tool_routing": " shadow "}}) == "shadow")
    fake = types.ModuleType("jarvis_framework")
    fake.load_framework = lambda: {"tools": {"dynamic_tool_routing": "on"}}
    with mock.patch.dict(sys.modules, {"jarvis_framework": fake}):
        check("the real reader path reads the same key through jarvis_framework",
              CARD.routing_mode() == "on", repr(CARD.routing_mode()))
    broken = types.ModuleType("jarvis_framework")

    def _raise():
        raise RuntimeError("damaged config")

    broken.load_framework = _raise
    with mock.patch.dict(sys.modules, {"jarvis_framework": broken}):
        check("a config that cannot be read is off, never a guess",
              CARD.routing_mode() == "off")


def t_the_real_registry_fits_under_the_ceiling():
    import jarvis_agent as AG
    import jarvis_quick as Q
    _fresh_card()
    got = CARD.build(agent=AG, quick=Q, markers=None, enabled=None,
                     offered=list(AG.TOOLS))
    check("the real registry builds a card", got["ok"] and not got["unreadable"],
          repr(got.get("reason")))
    check("the ceiling is the 2026-11-29 audit's 3,200 characters",
          CARD.MAX_CHARS == 3200, repr(CARD.MAX_CHARS))
    check("... and the faithful render stays under it", got["chars"] <= CARD.MAX_CHARS,
          f'{got["chars"]} chars')
    check("every built-in tool is counted", got["built"] == len(AG.TOOLS),
          f'{got.get("built")} vs {len(AG.TOOLS)}')
    check("ON plus OFF is every tool - nothing dropped",
          got["on"] + got["off"] == got["built"],
          f'{got.get("on")} + {got.get("off")} vs {got.get("built")}')
    text = got["text"]
    missing = [n for n in AG.TOOLS if n not in text]
    check("every tool is NAMED in the text, not only counted", not missing, repr(missing[:5]))
    import re as _re
    doubled = []
    for name in AG.TOOLS:
        # Standalone token only: "web_search" is a substring of
        # "approve_web_search_for_conversation", which is not a duplicate.
        hits = len(_re.findall(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % _re.escape(name), text))
        if hits != 1:
            doubled.append((name, hits))
    check("every tool is named exactly once (standalone)", not doubled, repr(doubled[:5]))
    check("the display grouping is used, not the raw group table",
          got["mapping"] == "display-areas", repr(got.get("mapping")))
    check("the card opens with its own header", text.startswith(CARD.HEADER), text[:60])
    check("... and carries no module name a person would have to decode",
          "jarvis_" not in text, "a module name leaked into the card")
    check("... and is never the unreadable line when the registry is readable",
          "UNREADABLE" not in text)
    check("the card tells the model never to say Atlas lacks a listed tool",
          "never say atlas lacks" in text.lower(), text[-300:])
    check("... and never to claim a card it did not get",
          "card was raised" in text.lower(), text[-300:])
    again = CARD.build(agent=AG, quick=Q, markers=None, enabled=None,
                       offered=list(AG.TOOLS))
    check("the same inputs produce the same bytes (deterministic prefix)",
          again["text"] == text)


def t_on_off_are_session_invariant():
    """ON is the settings set; the per-turn offered set changes nothing.

    The owner's 2026-11-30 11:00 ruling Q2: the card is the cached prompt
    prefix, so a tool's OFF state is the owner's settings file, never "not
    offered on this particular turn" - and no held-back (`^`) marker exists,
    because that marker was a per-turn fact living inside the cached prefix.
    """
    names = ["calculator", "notes_search", "send_email", "github_merge_pr"]
    rows = [("Everyday", ["calculator"]), ("Notes", ["notes_search"]),
            ("Email", ["send_email"]), ("GitHub", ["github_merge_pr"])]
    fake = _FakeAgent(names, needs=("send_email",), groups=rows)
    settings_on = ["calculator", "notes_search"]
    first = CARD.build(agent=fake, quick=_FakeQuick(rows), gate=_FakeGate({}),
                       enabled=settings_on, offered=["calculator"], markers=None)
    second = CARD.build(agent=fake, quick=_FakeQuick(rows), gate=_FakeGate({}),
                        enabled=settings_on,
                        offered=["calculator", "notes_search", "send_email"],
                        markers=None)
    check("ON is the settings set, not the offered set", first["on"] == 2,
          repr(first.get("on")))
    check("OFF is the rest of the built-ins", first["off"] == 2,
          repr(first.get("off")))
    check("two different offered sets produce IDENTICAL card bytes",
          first["text"] == second["text"], repr((first["text"][:200],
                                                 second["text"][:200])))
    check("no held-back detail is reported by the card", first["held_back"] == (),
          repr(first.get("held_back")))
    check("... and no held-back marker or legend is in the text",
          "^" not in first["text"] and "held back" not in first["text"].lower(),
          first["text"][:400])



def t_the_markers_only_say_may_ask():
    names = ["calculator", "send_email", "notes_search"]
    fake = _FakeAgent(names, needs=("send_email",))
    gate = _FakeGate({"calculator": "auto", "send_email": "ask",
                      "jarvis_notes_search_run": "auto"})
    got = CARD.build(agent=fake, quick=_FakeQuick([("Everyday", names)]),
                     gate=gate, enabled=names, offered=names)
    check("a card-free tool carries no marker", "calculator*" not in got["text"],
          got["text"])
    check("a tool that only runs on a person's yes carries the marker",
          "send_email*" in got["text"], got["text"])
    check("the marker's legend says it may ask, never that it will",
          "may ask" in got["text"], got["text"][:300])
    check("the marker is never on an OFF tool",
          "OFF [send_email*" not in got["text"]
          and not any(line.startswith("OFF") and "*" in line
                      for line in got["text"].splitlines()), got["text"])
    unknown = CARD.build(agent=fake, quick=_FakeQuick([("Everyday", names)]),
                         gate=None, enabled=names, offered=names)
    check("a gate that is not there means NO markers, never a guess",
          unknown["markers"] is False
          and not any("*" in line for line in unknown["text"].splitlines()
                      if line.startswith("- ")),
          repr(unknown["text"][:200]))
    check("... and the card says the markers are unavailable",
          "Approval markers unavailable" in unknown["text"], unknown["text"][:300])


def t_honest_unreadable_path():
    broken = _FakeAgent([], fails=True)
    got = CARD.build(agent=broken, quick=_FakeQuick([]), markers=None,
                     enabled=None, offered=None)
    check("an empty registry is not a card", got["unreadable"] and not got["ok"])
    check("... it is exactly one honest line", got["text"] == CARD.UNREADABLE_TEXT,
          repr(got["text"][:100]))
    check("... the line says UNREADABLE and tells the model not to guess",
          "UNREADABLE" in got["text"] and "do not guess" in got["text"].lower())
    raise_agent = _FakeAgent(["calculator"])
    raise_agent.enabled_tools_for_turn = lambda: (_ for _ in ()).throw(OSError("no file"))
    got2 = CARD.build(agent=raise_agent, quick=_FakeQuick([]), markers=None,
                      enabled=None, offered=None)
    check("a settings file that cannot be read is unreadable, not a partial card",
          got2["unreadable"] and got2["text"] == CARD.UNREADABLE_TEXT, repr(got2.get("reason")))
    offered_fail = _FakeAgent(["calculator"])
    offered_fail.offered_tools = lambda _enabled: (_ for _ in ()).throw(
        OSError("offered unreadable"))
    got3 = CARD.build(agent=offered_fail, quick=_FakeQuick([]), markers=None,
                      enabled={"calculator"}, offered=None)
    check("an offered read that fails cannot make the card unreadable - the"
          " card does not read it", got3["ok"] and not got3["unreadable"]
          and got3["text"].startswith(CARD.HEADER), repr(got3.get("reason")))


def t_every_name_survives_a_missing_or_bad_mapper():
    names = ["alpha", "beta", "gamma"]
    fake = _FakeAgent(names, groups=(("Group A", "why", ("alpha", "beta")),))
    good = CARD.build(agent=fake, quick=_FakeQuick([("Group A", ["alpha", "beta", "gamma"])]),
                      markers=None, enabled=names, offered=names)
    check("a full mapper keeps every name", good["mapping"] == "display-areas"
          and all(n in good["text"] for n in names), good["mapping"])

    class _BadQuick:
        def _tool_area_rows(self, names):
            return [("Group A", ["alpha"])]           # loses beta and gamma

    got = CARD.build(agent=fake, quick=_BadQuick(), markers=None,
                     enabled=names, offered=names)
    check("a mapper that LOSES a tool is refused, not trusted",
          got["mapping"] == "tool-groups", repr(got.get("mapping")))
    check("... and the agent's own group table still names every tool",
          all(n in got["text"] for n in names), got["text"])

    class _NoQuick:
        def _tool_area_rows(self, names):
            raise ImportError("older backend")

    got2 = CARD.build(agent=fake, quick=_NoQuick(), markers=None,
                      enabled=names, offered=names)
    check("a missing display mapper falls back to the agent's own groups",
          got2["ok"] and got2["mapping"] == "tool-groups" and "gamma" in got2["text"],
          repr(got2.get("mapping")))


def t_placing_the_card_is_pure_and_once():
    rules = {"role": "system", "content": "the rules"}
    plain = [rules, {"role": "user", "content": "hi"}]
    card = {"role": "system", "content": "the card"}
    placed = CARD.place(plain, card)
    check("the card goes directly after the rules", placed[1] == card, repr(placed))
    check("... the rules are still first", placed[0] is rules, repr(placed[:2]))
    check("... the owner's words are unchanged and after it",
          placed[2:] == plain[1:], repr(placed))
    check("... and the input list is not changed", plain == [rules, {"role": "user", "content": "hi"}])
    check("placing the same card twice adds nothing",
          CARD.place(placed, card) is placed)
    check("no card, no change", CARD.place(plain, None) is plain)
    check("a card with no text adds nothing",
          CARD.place(plain, {"role": "system", "content": ""}) is plain)
    check("a message list that does not start with a system message is left alone",
          CARD.place([{"role": "user", "content": "hi"}], card)
          == [{"role": "user", "content": "hi"}])


def t_message_is_a_system_message():
    import jarvis_agent as AG
    import jarvis_quick as Q
    _fresh_card()
    msg = CARD.message(agent=AG, quick=Q, offered=list(AG.TOOLS),
                       enabled=None, gate=None) if False else CARD.message(
        agent=AG, quick=Q, offered=list(AG.TOOLS), enabled=None)
    check("the card is a system message", msg.get("role") == "system", repr(msg)[:80])
    check("... whose content is the rendered card", msg["content"].startswith(CARD.HEADER))
    _fresh_card()
    broken = _FakeAgent([], fails=True)
    got = CARD.message(agent=broken, quick=_FakeQuick([]), enabled=None, offered=None)
    check("an unreadable registry still sends the one honest line",
          got["role"] == "system" and got["content"] == CARD.UNREADABLE_TEXT)


def _events(resp):
    msg = ((resp.get("choices") or [{}])[0].get("message")) or {}
    text = msg.get("content") or ""
    return [("content", text), ("done", "stop")]


def _scripted(responses):
    import _ollama_wire as W
    calls = []
    it = iter(responses)

    def opener(url, payload):
        calls.append(payload)
        return W.FakeResponse(W.stream(_events(next(it))))

    return opener, calls


class NoRealIO:
    """Fail loudly if a real HTTP call runs - the shape test_agent.py uses."""

    def __enter__(self):
        import jarvis_agent as AG
        self.real_post, self.real_stream = AG._post, AG._open_stream
        self.real_get = AG._get_json

        def boom_post(*a, **k):
            raise AssertionError("a real HTTP POST ran")

        def boom_stream(*a, **k):
            raise AssertionError("a real streaming request ran")

        def no_lookup(*a, **k):
            raise OSError("no network in this test")

        AG._post, AG._open_stream, AG._get_json = boom_post, boom_stream, no_lookup
        AG._CTX_CACHE.clear()
        AG._TOOLS_CACHE.clear()
        return self

    def __exit__(self, *a):
        import jarvis_agent as AG
        AG._post, AG._open_stream = self.real_post, self.real_stream
        AG._get_json = self.real_get
        return False


def _allow(*_a, **_k):
    class _Ok:
        allowed = True
        reason = "approved"

    return _Ok()


def _turn(question="hello", enabled_tools=None):
    import jarvis_agent as AG
    responses = [{"choices": [{"message": {"role": "assistant", "content": "hi there"}}]}]
    opener, calls = _scripted(responses)
    with NoRealIO():
        AG.run_local_turn([{"role": "user", "content": question}], "qwen3:8b",
                          ollama_url="http://127.0.0.1:11434",
                          stream_out=lambda _b: None, gate_check=_allow,
                          open_stream=opener, enabled_tools=enabled_tools)
    return calls


def t_the_seam_sends_nothing_extra_with_the_switch_off():
    import jarvis_agent as AG
    _fresh_card()
    with mock.patch.object(CARD, "routing_mode", return_value="off"):
        calls = _turn()
    sent = calls[0]["messages"]
    check("a turn under the default still sends the rules first",
          sent[0].get("role") == "system" and sent[0].get("content") == AG.LANE_SYSTEM,
          repr(sent[:2])[:200])
    check("... and NO card message anywhere in the request",
          all(m.get("content") != CARD.HEADER for m in sent)
          and all("ATLAS LIVE CAPABILITIES" not in str(m.get("content")) for m in sent),
          repr([m.get("role") for m in sent])[:200])
    check("... capability_card_message itself is None under the default",
          AG.capability_card_message(None) is None)


def t_the_seam_places_the_card_after_the_rules_when_on():
    import jarvis_agent as AG
    _fresh_card()
    with mock.patch.object(CARD, "routing_mode", return_value="on"):
        calls = _turn(question="what can you do", enabled_tools=None)
        sent = calls[0]["messages"]
        expected = CARD.message(enabled=None, offered=AG.offered_tools(None))["content"]
        check("the rules block is still the first message, word for word",
              sent[0].get("content") == AG.LANE_SYSTEM, repr(sent[0])[:160])
        check("the card is the SECOND message, directly after the rules",
              len(sent) > 1 and sent[1].get("role") == "system"
              and sent[1].get("content") == expected, repr(sent[1])[:160])
        check("... the owner's question is still after it",
              next(i for i, m in enumerate(sent)
                   if m.get("role") == "user") > 1)
        check("... and the card names this PC's real tools",
              "calculator" in sent[1]["content"]
              and "Built in: %d tools" % len(AG.TOOLS) in sent[1]["content"])
        check("... with a message that costs less than the 2,800-character ceiling",
              len(sent[1]["content"]) <= CARD.MAX_CHARS)
    check("a failure inside the card never breaks the turn",
          AG._place_capability_card([{"role": "user", "content": "hi"}], {"role": "system", "content": "x"})
          == [{"role": "user", "content": "hi"}])
    with mock.patch.object(CARD, "message", side_effect=RuntimeError("boom")):
        with mock.patch.object(CARD, "routing_mode", return_value="on"):
            check("a build that raises is 'no card', not a failed turn",
                  AG.capability_card_message(None) is None)


def t_the_warm_up_prefix_agrees_with_the_first_turn():
    import jarvis_agent as AG
    _fresh_card()
    with mock.patch.object(CARD, "routing_mode", return_value="on"):
        head, _schemas = AG.chat_prefix(None, ollama_url="http://127.0.0.1:11434",
                                        model="qwen3:8b")
        expected = CARD.message(enabled=None, offered=AG.offered_tools(None))["content"]
        check("the warm-up head starts with the rules", head[0].get("content") == AG.LANE_SYSTEM)
        check("... and carries the same card the real turn sends",
              head[1].get("content") == expected, repr(head[1])[:120])


def t_the_cache_key_tracks_the_live_settings():
    """The 2026-11-29 audit's first card bug: a `(None, None, "auto")` key
    served one card for every live state. A tool toggled at runtime must be
    reflected on the next `cached_build`, not hidden behind the old card."""
    _fresh_card()

    class _LiveAgent(_FakeAgent):
        def __init__(self, names, live):
            super().__init__(names)
            self.live = set(live)

        def enabled_tools_for_turn(self):
            return set(self.live)

        def offered_tools(self, enabled):
            wanted = set(self.TOOLS) if enabled is None else set(enabled)
            return [n for n in self.TOOLS if n in wanted]

    names = ["calculator", "notes_search"]
    fake = _LiveAgent(names, names)
    rows = [("Everyday", names)]
    quick = _FakeQuick(rows)
    first = CARD.cached_build(agent=fake, quick=quick, markers=None)
    check("the cache builds the first live state", first["ok"] and first["on"] == 2,
          repr((first["ok"], first.get("on"))))
    fake.live = {"notes_search"}
    second = CARD.cached_build(agent=fake, quick=quick, markers=None)
    check("... and a tool switched off at runtime is NOT served from the cache",
          second["ok"] and second["on"] == 1 and second["text"] != first["text"],
          repr((second.get("on"), first.get("on"))))


def t_the_cache_never_serves_one_marker_map_for_another():
    """Two distinct marker dicts must never collide on a shared "dict" key."""
    _fresh_card()
    names = ["calculator", "notes_search"]
    fake = _FakeAgent(names)
    quick = _FakeQuick([("Everyday", names)])
    plain = CARD.cached_build(agent=fake, quick=quick, enabled=names,
                              offered=names, markers={})
    marked = CARD.cached_build(agent=fake, quick=quick, enabled=names,
                               offered=names, markers={"calculator": True})
    check("two distinct marker maps do not collide in the cache",
          plain["may_ask"] == () and marked["may_ask"] == ("calculator",)
          and "calculator*" not in plain["text"]
          and "calculator*" in marked["text"],
          repr((plain.get("may_ask"), marked.get("may_ask"))))


def t_a_disabled_tool_is_off_not_held_back():
    """The 2026-11-29 audit's second card bug: `build(offered=[...])` without
    an explicit `enabled` used to read the enabled set as "every tool", so a
    disabled tool was marked held back (`^`) instead of OFF."""
    class _LiveAgent(_FakeAgent):
        def enabled_tools_for_turn(self):
            return {"notes_search"}

    names = ["notes_search", "product_check"]
    fake = _LiveAgent(names)
    rows = [("Notes", ["notes_search"]), ("The web", ["product_check"])]
    got = CARD.build(agent=fake, quick=_FakeQuick(rows), markers=None,
                     offered=["notes_search"])
    check("a disabled tool offered nowhere is OFF, not held back",
          got["held_back"] == () and "product_check" in got["text"],
          repr(got.get("held_back")))
    check("... and it does not wear the settings-held marker",
          "product_check^" not in got["text"], got["text"][:400])


def t_the_card_is_identical_across_per_turn_offered_sets():
    """The cached-prefix contract: turn 1 and turn 2 send the same card bytes.

    Two turns of one conversation may be offered different tool subsets (grants,
    private turns, a routed selection) while `[tools].enabled` is unchanged.
    The card must not notice: same text, same counts, same cache entry - and the
    per-turn detail lives in the router's telemetry, not here.
    """
    import jarvis_agent as AG
    import jarvis_quick as Q
    _fresh_card()
    enabled = list(AG.TOOLS)[:40]
    full = list(AG.TOOLS)
    small = list(AG.TOOLS)[:5]
    turn1 = CARD.build(agent=AG, quick=Q, enabled=enabled, offered=full,
                       markers=None)
    turn2 = CARD.build(agent=AG, quick=Q, enabled=enabled, offered=small,
                       markers=None)
    check("the two turns build the same readable card",
          turn1["ok"] and turn2["ok"], repr((turn1.get("reason"),
                                             turn2.get("reason"))))
    check("the card bytes are IDENTICAL across the two offered sets",
          turn1["text"] == turn2["text"], repr((turn1["text"][:160],
                                                turn2["text"][:160])))
    check("... and so are the ON/OFF counts",
          (turn1["on"], turn1["off"]) == (turn2["on"], turn2["off"]),
          repr((turn1.get("on"), turn2.get("on"))))
    _fresh_card()
    cached1 = CARD.cached_build(agent=AG, quick=Q, enabled=enabled,
                                offered=full, markers=None)
    cached2 = CARD.cached_build(agent=AG, quick=Q, enabled=enabled,
                                offered=small, markers=None)
    check("the cache serves the SAME card for both offered sets",
          cached1["text"] == cached2["text"] and cached1 is cached2,
          repr((cached1["text"][:120], cached2["text"][:120])))
    msg1 = CARD.message(agent=AG, quick=Q, enabled=enabled, offered=full,
                        gate=None)
    msg2 = CARD.message(agent=AG, quick=Q, enabled=enabled, offered=small,
                        gate=None)
    check("the system message is identical too", msg1 == msg2)
    text = turn1["text"]
    check("no per-turn held-back marker survives anywhere in the card",
          "^" not in text and "held back" not in text.lower(),
          text[:400])
    check("no per-turn offered wording survives either",
          "offered" not in text.lower() or "actually offered to you" in text.lower(),
          text[:400])


def t_the_compact_fallback_is_loud():
    """Over the ceiling the compact render is used - and a warning is logged,
    never a silent empty card."""
    _fresh_card()
    names = ["calculator", "notes_search", "send_email"]
    fake = _FakeAgent(names)
    rows = [("Everyday", ["calculator"]), ("Notes", ["notes_search"]),
            ("Email", ["send_email"])]
    with mock.patch.object(CARD, "MAX_CHARS", 700):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            got = CARD.build(agent=fake, quick=_FakeQuick(rows), markers=None,
                             enabled=names, offered=names)
    loud = any("compact render" in str(w.message) for w in caught)
    check("a card over the ceiling uses the compact render and WARNS",
          got["ok"] and loud, repr([str(w.message) for w in caught]))


def main():
    for fn in (t_the_switch_defaults_to_off,
               t_the_switch_reads_the_owner_file,
               t_the_real_registry_fits_under_the_ceiling,
               t_on_off_are_session_invariant,
               t_the_markers_only_say_may_ask,
               t_honest_unreadable_path,
               t_every_name_survives_a_missing_or_bad_mapper,
               t_placing_the_card_is_pure_and_once,
               t_message_is_a_system_message,
               t_the_seam_sends_nothing_extra_with_the_switch_off,
               t_the_seam_places_the_card_after_the_rules_when_on,
               t_the_warm_up_prefix_agrees_with_the_first_turn,
               t_the_cache_key_tracks_the_live_settings,
               t_the_cache_never_serves_one_marker_map_for_another,
               t_a_disabled_tool_is_off_not_held_back,
               t_the_card_is_identical_across_per_turn_offered_sets,
               t_the_compact_fallback_is_loud,
               ):
        fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


try:
    import jarvis_capability_card as CARD
except Exception as exc:  # noqa: BLE001
    print(f"FAIL the module could not be imported: {type(exc).__name__}: {exc}")
    sys.exit(1)

if __name__ == "__main__":
    sys.exit(main())
