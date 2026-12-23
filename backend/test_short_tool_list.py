"""The short tool list, more on request (feasibility audit I06):
jarvis_agent.CORE_TOOLS, TOOL_GROUPS and `more_tools`.

What is proven, with a scripted model and nothing real touched:
  - every tool is in the core or in exactly one group, so a new tool cannot
    land nowhere (the Upkeep reviewer's test);
  - it is OFF unless `[tools] short_list = true` (SHORT_LIST_DEFAULT), and
    off, the model is sent exactly what it was sent before;
  - on, a turn shows the enabled core tools in a fixed order plus
    `more_tools`; opening a group adds that group's ENABLED tools for the
    rest of that conversation - never a tool that is switched off, never
    for another conversation;
  - `more_tools` runs nothing, asks nobody, is not outside text and is not a
    step (so it neither taints the chat nor counts for skill discovery);
  - a group opened after outside text is named on the next card;
  - a model that cannot use tools gets no tools and no `more_tools`;
  - the tokens it saves, by Jarvis's own estimate_tokens.

    python3 test_short_tool_list.py
"""
import json
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_agent.py")
sys.path.append(str(HERE / "rebuilt"))
import jarvis_agent as AG  # noqa: E402
# The basic tools (jarvis_agent.BASIC_TOOLS, on every turn since 2026-12-22)
# are left out here: this suite is about the picker and the carried list
# underneath them. test_web_everyday.py covers the basic tools.
AG.BASIC_TOOLS = ()
from test_agent import NoRealIO, scripted_stream, RECORDED  # noqa: E402

AG._manner_now = lambda *a, **k: None
FAILED, PASSED = [], []
REAL_SHORT = AG.short_list_on


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def said(*calls):
    return {"choices": [{"message": {"role": "assistant", "tool_calls": [
        {"id": f"c{i}", "function": {"name": n, "arguments": json.dumps(a)}}
        for i, (n, a) in enumerate(calls)]}}]}


def answer(text="done"):
    return {"choices": [{"message": {"role": "assistant", "content": text}}]}


class Gate:
    def __init__(self):
        self.asked = []

    def __call__(self, action, detail, prompt):
        self.asked.append((action, detail.get("text", "")))

        class V:
            allowed = True
            outcome = "approved"
            tier = "ask"
            request_id = f"r{len(self.asked)}"
            reason = "approved"
        V.action = action
        return V()


def turn(responses, *, enabled=None, short=True, cid="conv-1", gate=None, user="hi",
         can_use_tools=None):
    AG.short_list_on = (lambda: short)
    opener, bodies = scripted_stream(responses)
    gate = gate or Gate()
    real_can = AG._model_can_use_tools
    if can_use_tools is not None:
        AG._model_can_use_tools = lambda url, model: can_use_tools
    try:
        with NoRealIO():
            out = AG.run_local_turn(
                [{"role": "user", "content": user}], "qwen3:8b",
                ollama_url="http://127.0.0.1:11434", stream_out=lambda b: None,
                open_stream=opener, gate_check=gate,
                enabled_tools=set(AG.TOOLS) - {"browser_control"} if enabled is None
                else enabled,
                request={"conversation_id": cid,
                         "messages": [{"role": "user", "content": user,
                                       "provenance": "typed"}]})
    finally:
        AG.short_list_on = REAL_SHORT
        AG._model_can_use_tools = real_can
    return out, bodies, gate


def names(body):
    return [t["function"]["name"] for t in body.get("tools") or []]


# --------------------------------------------------------------------------

def t_every_tool_is_in_the_core_or_exactly_one_group():
    for name in AG.TOOLS:
        homes = (1 if name in AG.CORE_TOOLS else 0) + sum(
            1 for _g, _w, m in AG.TOOL_GROUPS if name in m)
        check(f"{name} has exactly one home ({homes})", homes == 1)
    check("the core names only real tools", all(n in AG.TOOLS for n in AG.CORE_TOOLS))
    check("no group is called more_tools, and the names are unique",
          len({g for g, _w, _m in AG.TOOL_GROUPS}) == len(AG.TOOL_GROUPS)
          and AG.MORE_TOOLS not in AG.TOOLS)
    check("plug-in tools have a group of their own, empty here",
          any(g == AG.PLUGINS and not m for g, _w, m in AG.TOOL_GROUPS))


def t_it_is_off_until_the_owner_turns_it_on():
    check("off by default, until the PC's tool test says it costs nothing",
          AG.SHORT_LIST_DEFAULT is False)
    import jarvis_framework as FW
    real = FW.load_framework
    try:
        FW.load_framework = lambda *a, **k: {}
        check("no setting: off", REAL_SHORT() is False)
        FW.load_framework = lambda *a, **k: {"tools": {"short_list": True}}
        check("short_list = true: on", REAL_SHORT() is True)
        FW.load_framework = lambda *a, **k: {"tools": {"short_list": "yes"}}
        check("anything but a real true: off", REAL_SHORT() is False)

        def broken(*a, **k):
            raise OSError("unreadable")
        FW.load_framework = broken
        check("an unreadable settings file: the default (off)", REAL_SHORT() is False)
    finally:
        FW.load_framework = real


def t_off_the_model_is_sent_what_it_was_sent_before():
    # "hi" matches no tool, so with the short list off it is the diet's
    # FALLBACK. Since 2026-12-12 that fallback is small (AG.FALLBACK_ESCAPE);
    # the old full list is `[tools] full_list_fallback = true`, and with that
    # on the bytes are exactly what they were before the short list existed.
    enabled = set(AG.TOOLS) - {"browser_control"}
    saved = AG.full_list_fallback_on
    AG.full_list_fallback_on = lambda: True
    try:
        _o, bodies, _g = turn([answer()], short=False, enabled=enabled)
    finally:
        AG.full_list_fallback_on = saved
    # Every allowed tool, in order - less the members a combined tool stands
    # in for (COMBINED_TOOLS, the tool cleanup of 2026-12-12), which still
    # run when called by name but are not shown twice.
    # Each description is written against the SHOWN list, so a look-alike
    # hint names the combined tool rather than a hidden member (2026-12-12).
    shown = AG.shown_tool_names(AG.offered_tools(enabled))
    before = [AG.TOOLS[n].schema(shown) for n in shown]
    check("the same tools, the same words, the same order", bodies[0]["tools"] == before)
    check("no more_tools", AG.MORE_TOOLS not in names(bodies[0]))
    _o, bodies, _g = turn([answer()], short=False, enabled=enabled, cid="conv-small")
    small = AG.small_fallback("conv-small", AG.offered_tools(enabled))
    check("by default the fallback is the small one, in its fixed order",
          names(bodies[0]) == small and 0 < len(small) < len(before),
          repr(names(bodies[0])))


def t_on_the_core_in_a_fixed_order_and_more_tools():
    _o, bodies, _g = turn([answer()])
    want = [n for n in AG.CORE_TOOLS] + [AG.MORE_TOOLS]
    check("the core, in CORE_TOOLS order, then more_tools", names(bodies[0]) == want,
          repr(names(bodies[0])))
    _o, bodies2, _g = turn([answer()], cid="conv-other")
    check("the same list, word for word, on another turn", bodies2[0]["tools"] == bodies[0]["tools"])
    enabled = {"calculator", "notes_search", "send_email"}
    _o, bodies, _g = turn([answer()], enabled=enabled)
    check("only ENABLED core tools; more_tools only offers enabled groups",
          names(bodies[0]) == ["calculator", "notes_search", AG.MORE_TOOLS],
          repr(names(bodies[0])))
    enum = bodies[0]["tools"][-1]["function"]["parameters"]["properties"]["group"]["enum"]
    check("its groups are only the ones with an enabled tool", enum == ["send_email"],
          repr(enum))
    _o, bodies, _g = turn([answer()], enabled={"calculator", "memory_search"})
    check("nothing to open: no more_tools", names(bodies[0]) == ["calculator", "memory_search"])


def t_opening_a_group_adds_it_for_the_rest_of_that_chat_only():
    RECORDED.clear()
    AG._OPENED.clear()
    out, bodies, gate = turn([said(("more_tools", {"group": "timers"})),
                              said(("set_timer", {"minutes": 5})), answer()],
                             cid="conv-open")
    check("the next round shows the group's tools",
          all(n in names(bodies[1]) for n in ("set_timer", "todo_add", "todo_done",
                                              "coming_up")), repr(names(bodies[1])))
    reply = next(m for m in bodies[1]["messages"] if m.get("role") == "tool")
    body = json.loads(reply["content"])
    check("the model is told which tools are ready", "set_timer" in body.get("note", ""),
          repr(body))
    check("more_tools's answer is Jarvis's own, not outside text",
          AG.OUTSIDE_FIELD not in body)
    check("more_tools is not a step: only the timer is in the chain",
          [s["tool"] for s in (RECORDED[-1] if RECORDED else [])] == ["set_timer"],
          repr(RECORDED[-1:]))
    check("and it did not mark the turn as having read anything",
          out["tools_ran"] == ["set_timer"], repr(out["tools_ran"]))
    check("nobody was asked to open it", gate.asked == [])
    check("the groups order is fixed, not the order of opening",
          names(bodies[1]).index("set_timer") > names(bodies[1]).index("set_reminder"))
    _o, later, _g = turn([answer()], cid="conv-open")
    check("a later turn of the same chat still has it", "set_timer" in names(later[0]))
    _o, other, _g = turn([answer()], cid="conv-fresh")
    check("another chat does not", "set_timer" not in names(other[0]))
    check("more_tools's own text did not change when a group opened",
          later[0]["tools"][-1] == other[0]["tools"][-1])


def t_a_switched_off_tool_is_never_offered():
    enabled = set(AG.TOOLS) - {"browser_control", "send_email"}
    _o, bodies, _g = turn([said(("more_tools", {"group": "send_email"})), answer()],
                          enabled=enabled, cid="conv-off")
    reply = json.loads(next(m for m in bodies[1]["messages"] if m.get("role") == "tool")
                       ["content"])
    check("asking for a group of switched-off tools is refused",
          reply.get("ok") is False and "No such group" in reply.get("error", ""), repr(reply))
    check("and send_email is not offered", "send_email" not in names(bodies[1]))
    _o, bodies, _g = turn([said(("more_tools", {"group": "control"})), answer()],
                          cid="conv-browser")
    check("browser_control, not enabled here, never comes with its group",
          "browser_control" not in names(bodies[1]) and "control_phone" in names(bodies[1]),
          repr(names(bodies[1])))


def t_a_hidden_but_allowed_tool_still_works():
    real = AG.TOOLS["file_read"].execute
    ran = []
    AG.TOOLS["file_read"].execute = lambda args, state, **k: ran.append(args) or {
        "ok": True, "content": "hello"}
    try:
        _o, bodies, gate = turn([said(("file_read", {"path": "C:/notes/a.txt"})), answer()],
                                cid="conv-hidden")
    finally:
        AG.TOOLS["file_read"].execute = real
    check("a call to an allowed tool that is not shown goes to the gate as before",
          [a for a, _t in gate.asked] and ran == [{"path": "C:/notes/a.txt"}],
          repr((gate.asked, ran)))


def t_a_group_opened_after_outside_text_is_named_on_the_card():
    real = {n: AG.TOOLS[n].execute for n in ("calculator", "file_read")}
    AG.TOOLS["calculator"].execute = lambda a, s, **k: {"ok": True, "value": 2}
    AG.TOOLS["file_read"].execute = lambda a, s, **k: {"ok": True, "content": "x"}
    try:
        # notes_search reads outside text; its result is made up here.
        realn = AG.TOOLS["notes_search"].execute
        AG.TOOLS["notes_search"].execute = lambda a, s, **k: {"ok": True, "results": []}
        _o, bodies, gate = turn([said(("notes_search", {"query": "path"})),
                                 said(("more_tools", {"group": "files"})),
                                 said(("file_read", {"path": "C:/x.txt"})), answer()],
                                cid="conv-outside")
        AG.TOOLS["notes_search"].execute = realn
    finally:
        for n, f in real.items():
            AG.TOOLS[n].execute = f
    card = next((t for a, t in gate.asked if "x.txt" in t), "")
    check("the card for the tool it opened says so",
          AG.MORE_TOOLS_AFTER_OUTSIDE.format(groups="files") in card, card)


def t_a_model_without_tools_gets_no_more_tools():
    _o, bodies, _g = turn([answer()], can_use_tools=False)
    check("no tools and no more_tools", not bodies[0].get("tools"))


def t_bad_group_names_are_told_not_guessed():
    _o, bodies, _g = turn([said(("more_tools", {"group": "everything"})), answer()],
                          cid="conv-bad")
    reply = json.loads(next(m for m in bodies[1]["messages"] if m.get("role") == "tool")
                       ["content"])
    check("an unknown group is refused, listing the real ones",
          reply.get("ok") is False and "timers" in reply.get("error", ""), repr(reply))


def t_the_opened_memory_is_bounded():
    AG._OPENED.clear()
    for i in range(AG._OPENED_MAX + 25):
        AG._remember_opened(f"c{i}", {"timers"})
    check("at most _OPENED_MAX conversations are remembered",
          len(AG._OPENED) == AG._OPENED_MAX)
    check("the oldest go first", "c0" not in AG._OPENED and f"c{AG._OPENED_MAX + 24}"
          in AG._OPENED)
    check("an id that is not an id is never remembered",
          AG.opened_groups("../../x y") == frozenset())


def t_what_it_saves():
    every = [n for n in AG.TOOLS if n != "browser_control"]
    full = AG.tool_text_tokens(every)
    shown = AG.tool_offer(every, (), short=True)
    short = AG.estimate_tokens(AG._schemas_for(
        shown, AG.more_tools_groups(every, short=True), {}))
    print(f"      (info) every tool but browser_control: {full} tokens; short list: {short} "
          f"(saves {full - short}, {round(100 * (full - short) / full)}%)")
    check("the short list is well under half of the full one", short * 2 < full)
    # Pinned 1,760 -> 1,810 on 2026-11-29, and this is the whole of the
    # growth: `set_reminder` is a CORE tool (offered on every short-list turn)
    # and its schema grew to carry the owner's rulings - `when_iso` with strict
    # precedence, `repeat.every = "month"` and `repeat.day_of_month`. Measured on
    # this tree with this module's own rule: the short list reads 1,768, so
    # 1,810 leaves 42 tokens spare rather than 3.
    # 1,810 -> 1,850 on 2026-12-23: `email_check` is offered here and gained one
    # field, `account` (several mail accounts); the list read 1,807 before it.
    check("the short list stays small (pinned: at most 1,850 tokens)", short <= 1850,
          str(short))
        # Pinned 1,735 -> 1,760 on 2026-11-20, and this is the whole of the
    # growth: the plan store's eight typed tools (PM2) have their own `projects`
    # group - a question about goals must not also put eight plan writes in
    # front of the model, and every one of them is its own switch - so the
    # short list carries that group's name and its one line. Measured on this
    # tree with this module's own estimate_tokens rule: 1,735 + 22 = 1,757, so
    # 1,760 leaves 3 tokens spare; a group's MEMBERS cost nothing extra here,
    # only its name and description do. The cost is paid only with
    # `[tools] short_list = true`, which ships OFF, and only when one of the
    # eight is enabled (a fresh install enables all eight, so it pays).
        # Pinned 1,710 -> 1,735 on 2026-11-11 (the GitHub union, 0.2.448): the
    # `github` group's line gained the union's seven parity member names and
    # `more_tools` gained the two local review gates; measured 1720 here with
    # this module's own estimate_tokens rule (more_tools itself measured 511,
    # pinned 520). The cost is still paid only with `[tools] short_list =
    # true`, which ships OFF.
# Pinned 1,691 -> 1,710 on 2026-11-10 (the 22:30/23:00 ruling): the
    # `github` group's own line grew with the sixteen-tool surface and seven
    # new member names, measured 1,704 on this tree with this module's own
    # estimate_tokens rule. The cost is paid only with `[tools] short_list =
    # true`, which ships OFF.
    # Pinned 1,676 -> 1,691 on 2026-11-10 (wave 16), and the whole growth is
    # measured with this module's own estimate_tokens rule: the `github` group
    # gains the three GitHub tools of the owner's "Everything at once" decision
    # (github_pr_scan, github_merge_pr, github_fix_and_push) as member names in
    # `more_tools`' own schema, which the short list carries in full. Their own
    # schemas are only sent when the group is opened, never on every turn, so
    # nothing else here grows. 1,691 leaves the same 15 tokens of headroom the
    # 2026-11-09 pin used (1,676 over a measured 1,656). The cost is still paid
    # only with `[tools] short_list = true`, which ships OFF.
    # Pinned 1,635 -> 1,676 on 2026-11-09 (wave 13), and this is the whole of
    # the growth, measured with this module's own estimate_tokens rule: the
    # short list reads 1,656 here, where origin/main (d6df4022) reads 1,615.
    # All 41 tokens are `set_reminder`'s `text` parameter, whose description now
    # says the ACTION only and names the whole-request shape it must not take
    # (that tool reads 309 tokens, against 268 on main; it is the wave-13 fix
    # for the owner's live bug where the whole sentence became the reminder's
    # title). `set_reminder` is in CORE_TOOLS, so its whole schema is in the
    # short list and the short list pays it in full. `github_create_repo` adds
    # nothing here - it sits in the `github` group, whose own line did not grow
    # - and 1,615 + 41 = 1,656 is the same arithmetic the measurement prints.
    # 1,676 leaves 20 tokens spare, the same headroom the 2026-11-02 and
    # 2026-11-05 pins used. The cost is still paid only with
    # `[tools] short_list = true`, which ships OFF.
    # Pinned 1,600 -> 1,635 on 2026-11-05 (the combined six-PR tree), and the two
    # causes are both measured with this module's own estimate_tokens rule rather
    # than argued: the short list reads 1,615, where it read 1,579 when the
    # 2026-11-02 pin was set. The 36 tokens are 14 for the new `send_text`
    # group (handsfree: `send_text_message`, its own name and one line, in the
    # text of more_tools' schema) and 22 for the `github` group's own line
    # growing from "search GitHub for a library" to "search GitHub for a
    # library, or read your own GitHub and act on it" (github-tools, 2026-11-03)
    # - the short list carries more_tools' whole schema, so a longer group line
    # is paid twice. Measured by removing the group and re-measuring: 1,601 with
    # `send_text` taken out. 1,635 leaves 20 tokens spare, the same headroom the
    # 2026-11-02 pin used (1,579 measured, 1,600 pinned, 21 spare). The cost is
    # still paid only with `[tools] short_list = true`, which ships OFF, and
    # `send_text_message` is offered only while hands-free mode is on.
    # Pinned 1,560 -> 1,600 on 2026-11-02, by the same rule: the goals tools
    # (goals_list, goal_add, goal_progress, goal_done; jarvis_goals.py,
    # JARVIS-API section 182) get their own group rather than joining "timers"
    # ("a timer, the to-do list, what is coming up"), because that line would
    # tell the model something untrue about what the group opens. A group
    # costs its name and one short line in more_tools' description. Measured
    # with this module's own estimate_tokens rule on this tree: the short list
    # reads 1,555 -> 1,579, and 1,600 leaves 21 tokens spare. The cost is paid
    # only with `[tools] short_list = true`, which ships OFF, and the goal
    # tools are not offered at all until the owner enables them in Settings ->
    # Tools: a fresh install's list is unchanged (test_tool_defaults.py pins
    # that). The four tools' own schemas are only sent when the group is
    # opened, never on every turn.
    # Pinned 1,550 -> 1,560 on 2026-11-01, by the same rule and for the same
    # reason, and the numbers are measured on that tree with this module's own
    # estimate_tokens: `approve_web_search_for_conversation` (277 tokens) and
    # `stop_web_search_approval` (204) are the conversation-scoped web-search
    # approval and its instant stop (jarvis_agent.WEB_SEARCH_GRANT, JARVIS-API
    # section 175). They are NOT in the core: 481 tokens on EVERY turn would be
    # more than a third of the short list's whole budget, on a card whose total
    # working memory is about 8,000. Their own group costs 27 - the name "web
    # search grant" and its one line, in more_tools' description and in its
    # enum - so the short list reads 1,528 -> 1,555, and 1,560 leaves 5 tokens
    # spare. The cost is paid only with `[tools] short_list = true`, which ships
    # OFF, and neither tool is offered at all until the owner enables it in
    # Settings -> Tools ("Safety and sharing"): a fresh install's list is
    # unchanged, and test_tool_defaults.py pins that.
    # Pinned 300 -> 325 on 2026-10-05, and here is exactly why, because a pin
    # is a decision: `read_web_page` (jarvis_readpage.py, JARVIS-API section
    # 115) is a way out with a 289-token description of its own, so it must
    # live in a group rather than the core - and its own group costs more_tools
    # 23 tokens (298 -> 321: the group's name and its one-line "what it is
    # for", in the description and in the enum). The cost is paid only with
    # `[tools] short_list = true`, which ships OFF, and it is the smallest of
    # the three ways to place the tool: the core would have added all 289 to
    # every turn, and folding it into an existing group would have made that
    # group's own one line tell the model something untrue.
    # Pinned 325 -> 345 on 2026-10-13 by the SAME rule and the same reasoning:
    # `change_setting` (SETTINGS_TOOL, the model-facing settings tool) carries a
    # 295-token description (285 before the 2026-10-13 rewrite - see
    # test_settings_tool.py's own check on its text), so it goes in its own
    # group - the core would have added all 295 to every turn. Its group costs
    # more_tools +20 (321 -> 341) and the short list +20 (1421 -> 1441, still
    # inside that one's 1,450). This is the note
    # test_agent_retirement_wiring.py's own 325 pin points at.
    # Pinned 1450 -> 1550 on 2026-10-25, by the same rule and written down for
    # the same reason: `memory_search` gained a "Use when / Do NOT use when"
    # pair (D7, the live campaign of 2026-10-25 - the tool was never called in
    # that campaign's 24 model-tools turns, and the answers it cost were a
    # calculation "worked out" from nowhere and a question about the owner's
    # dog answered from a web search that found nothing). Measured with this
    # module's own estimate_tokens rule on this tree: the pair takes
    # `memory_search` from 100 to 168 and the short list from 1443 (the tree it
    # was branched from) to 1511, so the old 1450 had 7 tokens of room - not
    # enough to add a cue at all. 1550 leaves 39 tokens spare rather than 7.
    # `test_tool_text.py` raised its own MEASURED_BUDGET 2600 -> 2700 for the
    # same pair in the same change; its note carries the campaign evidence.
    # The cost is paid only with `[tools] short_list = true`, which ships OFF.
    # Pinned 345 -> 380 on 2026-10-28, and here is exactly why, because a pin is
    # a decision: `connect_account` (connecting a calendar or GitHub by talking
    # to Jarvis, JARVIS-API section 161) needed its own `more_tools` group -
    # raising that ONE card is a single deliberate act and no other group's
    # members may do it - and a group costs about 17 tokens in this text.
    # Measured with this module's own estimate_tokens rule on this tree: without
    # the tool the schema is 343 (2 tokens under the old pin, so there was no
    # room at all), and with it 360. 380 leaves 20 tokens spare rather than 0.
    # The cost is paid only with `[tools] short_list = true`, which ships OFF;
    # the deterministic answer in jarvis_quick.py needs no tool and no tokens.
    # Pinned 380 -> 395 on 2026-11-01, by the same rule and written down for the
    # same reason: the `web_search_grant` group ("let web searches in this chat
    # stop asking", the conversation-scoped web-search approval and its instant
    # stop, JARVIS-API section 175) is one more group name and one more line in
    # this text. Measured with this module's own estimate_tokens rule on this
    # tree: without the group 360, with it 387 - so the old 380 had 20 tokens
    # spare and the group needs 27. 395 leaves 8. The alternative was a wider
    # group whose own one line would tell the model something untrue about what
    # it opens, which this note has already turned down twice.
    # Pinned 395 -> 425 on 2026-11-02, for the goals group the note above
    # describes (jarvis_goals.py, JARVIS-API section 182). Measured with this
    # module's own estimate_tokens rule on this tree: without the group 387,
    # with it 411 - so the old 395 had 8 tokens spare and the group needs 24.
    # 425 leaves 14. The same alternative was turned down for the same reason:
    # a wider group's own line would be untrue.
    # Pinned 425 -> 460 on 2026-11-05 (the combined six-PR tree), and both
    # causes are the ones the short-list note above measures: the `send_text`
    # group costs this card 14 (measured: 433 with it taken out, 447 with it),
    # and the `github` group's longer own line costs the other 22 - "search
    # GitHub for a library" became "search GitHub for a library, or read your
    # own GitHub and act on it" with github-tools on 2026-11-03, after the 411
    # in the note below was measured. 447 + the same 14 tokens of headroom the
    # 2026-11-02 pin used = 461; the pin is 460, which leaves 13. The
    # alternative - folding `send_text_message` into the existing `send_email`
    # group - was turned down for the reason this note keeps giving: that
    # group's line says "send an email", and a text message is not one.
    # Pinned 460 -> 482 on 2026-11-10 (wave 16), by the same rule: the `github`
    # group's own line now lists the three GitHub tools the owner's "Everything
    # at once" decision added (github_pr_scan, github_merge_pr,
    # github_fix_and_push), and a member name costs this card its characters.
    # Measured on this tree with estimate_tokens: 495 (the 2026-11-10 22:30
    # ruling added seven more names to the `github` group's line and member
    # list; it read 482 before). 500 leaves 5 tokens spare; the next tool that
    # lands here must widen this pin with its own measurement, which is exactly
    # what this note is for. The cost is paid only with `[tools] short_list =
    # true`, which ships OFF.
    # 570 since 2026-12-02: the `quiz` group (the quiz_me tool, which needed a
    # group of its own so it does not displace the notes tools) adds one group
    # name and one line, and the card measures 562 on this tree with this
    # module's own estimate_tokens, against 548 without it. test_agent_retirement_wiring.py
    # carries a copy of this pin and moved with it.
    check("more_tools itself stays small (at most 570 tokens)",
          AG.estimate_tokens(AG.more_tools_schema(AG.more_tools_groups(every, short=True)))
          <= 570)


if __name__ == "__main__":
    for fn in (t_every_tool_is_in_the_core_or_exactly_one_group,
               t_it_is_off_until_the_owner_turns_it_on,
               t_off_the_model_is_sent_what_it_was_sent_before,
               t_on_the_core_in_a_fixed_order_and_more_tools,
               t_opening_a_group_adds_it_for_the_rest_of_that_chat_only,
               t_a_switched_off_tool_is_never_offered,
               t_a_hidden_but_allowed_tool_still_works,
               t_a_group_opened_after_outside_text_is_named_on_the_card,
               t_a_model_without_tools_gets_no_more_tools,
               t_bad_group_names_are_told_not_guessed,
               t_the_opened_memory_is_bounded,
               t_what_it_saves):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
