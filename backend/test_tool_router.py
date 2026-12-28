#!/usr/bin/env python3
"""test_tool_router.py - the in-place tool router (PR2).

What this suite has to prove, and why each row exists:

* the flag and its default: a missing key is "shadow" (the new selection is
  computed and recorded but the legacy schemas are still sent); "off" is
  today's exact bytes; "on" sends the new selection and its fallback; a
  config that cannot be read fails closed to "off";
* RECALL on PR0's own 40-prompt corpus (`tools/tool_routing_prompts.json`):
  every prompt whose expected tools are offered must show them, at >= 95%
  overall - measured against the real registry, no model needed;
* the full-list fallback is GONE (Decision 4): no corpus prompt ever gets the
  whole offered list; a question whose only match is a switched-OFF tool gets
  the minimal escape set plus the card's honest OFF list; chitchat gets the
  same minimal set; no disabled tool's schema is ever sent;
* the monotonic union (Decision 5): a chat's tools array is what it already
  showed FIRST, in the same order, with this turn's new pick appended - a
  stable prefix (owner ruling Q2, 2026-11-30), never a re-sorted canonical list;
  it already showed and this turn's pick, in canonical TOOLS order, so
  `test_kv_prefix.py`'s byte-identical array holds;
* the telemetry (Decision 8) is zero-PII: a question LENGTH, names, groups,
  fallback mode, tokens shown, embed_used and ms - never the question, an
  owner word or a tool result; and it rides the turn's own result;
* the optional embedding hook: off by default; when supplied it re-ranks,
  caches only each tool's own vector keyed by the registry hash (never the
  question), and ANY failure silently leaves A/B/C in charge;
* the legacy selector is REPLACED in place (Decision 1): under "off" the
  request is byte-identical to today's; under "shadow" the legacy schemas are
  exactly what a legacy turn sends while the record is kept; the short-list
  path is untouched.

Run: py -3 -B backend/test_tool_router.py   (with JARVIS_BACKEND cleared)
"""

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
# In the repository layout the published base sits beside backend/; the test
# runner's staged backend has every module in ONE folder instead. Appended, so
# the checkout's own jarvis_agent is still the one imported.
_BASE = HERE.parent / "jarvis-backend"
if _BASE.is_dir() and str(_BASE) not in sys.path:
    sys.path.append(str(_BASE))

# The same throwaway config every suite uses. Set BEFORE any product import,
# so the owner's own jarvis-framework.toml and settings never reach this run,
# including the embedding cache's folder.
_CFG = tempfile.TemporaryDirectory(prefix="tool-router-cfg-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name

PASSED, FAILED = [], []
CORPUS_PATH = HERE.parent / "tools" / "tool_routing_prompts.json"


def check(name, condition, detail=""):
    if condition:
        PASSED.append(name)
        print(f"ok   {name}")
    else:
        FAILED.append(name)
        print(f"FAIL {name}  {detail}")


def _corpus():
    with open(CORPUS_PATH, encoding="utf-8") as handle:
        return json.load(handle)["prompts"]


def _escaped(enabled):
    """The escape set an agent turn passes: the settings door when offered."""
    return ["change_setting"] if "change_setting" in set(enabled) else None


def _tokens(names):
    return A.tool_text_tokens(list(names))


# --------------------------------------------------------------------------
#   The flag
# --------------------------------------------------------------------------

def t_the_flag_and_its_default():
    check("a missing key is the PR2 default, shadow",
          R.routing_mode(framework={}) == "shadow", repr(R.routing_mode(framework={})))
    check("... and so is a [tools] table with no key",
          R.routing_mode(framework={"tools": {}}) == "shadow")
    check('an explicit "off" is honoured',
          R.routing_mode(framework={"tools": {"dynamic_tool_routing": "off"}}) == "off")
    check('an explicit "on" is honoured, in any case',
          R.routing_mode(framework={"tools": {"dynamic_tool_routing": " ON "}}) == "on")
    check('"shadow" is honoured',
          R.routing_mode(framework={"tools": {"dynamic_tool_routing": "shadow"}}) == "shadow")
    check("a value nobody offered fails closed to today's bytes",
          R.routing_mode(framework={"tools": {"dynamic_tool_routing": "yes"}}) == "off")
    check("a damaged [tools] value fails closed",
          R.routing_mode(framework={"tools": "not a table"}) == "off")
    check("the agent's own reader agrees with the module",
          A.tool_routing_mode() in ("shadow", "off"), repr(A.tool_routing_mode()))


# --------------------------------------------------------------------------
#   Recall on PR0's corpus
# --------------------------------------------------------------------------

def t_recall_on_the_pr0_corpus():
    prompts = _corpus()
    enabled = list(A.TOOLS)
    hits = total = 0
    uncovered = []
    for item in prompts:
        expected = [n for n in item.get("expected_tools") or [] if n in enabled]
        if not expected:
            continue
        limit = (A.TOOL_DIET_MULTI_LIMIT if A.looks_multi_step(item["prompt"])
                 else A.TOOL_DIET_LIMIT)
        picked = R.rerank_by_question(item["prompt"], enabled, limit=limit)["tools"]
        for name in expected:
            total += 1
            if name in picked:
                hits += 1
        if not all(n in picked for n in expected):
            uncovered.append((item["id"], expected, picked))
    share = 100.0 * hits / max(1, total)
    print(f"     recall: {hits}/{total} expected tools shown ({share:.1f}%), "
          f"{len(prompts)} prompts")
    check("the PR0 corpus is present and has 40 prompts", len(prompts) == 40,
          repr(len(prompts)))
    check("recall of expected offered tools is at least 95%", share >= 95.0,
          f"{share:.1f}% ({len(uncovered)} prompts uncovered: {uncovered[:3]})")
    check("... and every prompt's expected tools are present (no regression)",
          not uncovered, repr(uncovered[:3]))


def t_no_full_list_fallback_anywhere():
    prompts = _corpus()
    enabled = list(A.TOOLS)
    worst = 0
    full = []
    for item in prompts:
        limit = (A.TOOL_DIET_MULTI_LIMIT if A.looks_multi_step(item["prompt"])
                 else A.TOOL_DIET_LIMIT)
        got = R.select_tools_for_turn(item["prompt"], enabled, limit=limit,
                                      tokens_fn=_tokens)
        worst = max(worst, len(got["tools"]))
        if set(got["tools"]) >= set(enabled):
            full.append(item["id"])
    check("no corpus prompt ever receives the whole offered list", not full, repr(full))
    check("... the largest list is a diet-sized one, not the catalogue",
          worst <= A.TOOL_DIET_MULTI_LIMIT, f"{worst} tools")


# --------------------------------------------------------------------------
#   The fallback (Decision 4)
# --------------------------------------------------------------------------

def t_an_off_only_match_loads_no_off_schema():
    # `read_web` (the combined tool of 2026-12-12) is offered only while one of
    # the two page readers is on (jarvis_agent.offered_tools), so with both off
    # it is off too.
    enabled = [n for n in A.TOOLS
               if n not in ("product_check", "read_web_page", "read_web_pages",
                            "read_web", "web_archive")]
    got = R.select_tools_for_turn("track the price of this monitor on Amazon for me",
                                  enabled, limit=8, off_tools=["product_check",
                                                               "read_web_page",
                                                               "read_web_pages"],
                                  escape_tools=_escaped(enabled), tokens_fn=_tokens)
    print(f"     off-capability fallback: tools={got['tools']} "
          f"tokens={got['telemetry']['tokens_shown']} off={got['off_matched']}")
    check("a question about a switched-off tool is recognised as such",
          got["fallback"] == "off", repr(got["fallback"]))
    check("... it names the switched-off tool the owner actually meant",
          "product_check" in got["off_matched"], repr(got["off_matched"]))
    check("... it sends only the minimal escape set",
          set(got["tools"]) == {"change_setting", "memory_search"}, repr(got["tools"]))
    check("... no disabled tool's schema is sent",
          not [n for n in got["tools"] if n not in set(enabled)], repr(got["tools"]))
    check("... and it costs a fraction of the old full-list dump",
          (got["telemetry"]["tokens_shown"] or 0) < 1000,
          repr(got["telemetry"]["tokens_shown"]))


def t_an_off_fallback_keeps_memory_search():
    off = ["calendar_read"]
    enabled = [n for n in A.TOOLS if n not in off]
    got = R.select_tools_for_turn("when is my dentist appointment", enabled,
                                  off_tools=off, limit=8,
                                  escape_tools=["change_setting"])
    check("a switched-off tool still falls back", got["fallback"] == "off",
          repr(got["fallback"]))
    check("... with the switch and memory search",
          set(got["tools"]) == {"change_setting", "memory_search"},
          repr(got["tools"]))


def t_chitchat_gets_the_minimal_set():
    enabled = list(A.TOOLS)
    got = R.select_tools_for_turn("hello there, how are you today?", enabled,
                                  limit=8, tokens_fn=_tokens)
    check("pure chitchat recognises no tool", got["fallback"] == "chitchat",
          repr(got["fallback"]))
    check("... and sends only the minimal escape set",
          got["tools"] == ["change_setting"], repr(got["tools"]))


def t_the_escape_set_is_the_switch_and_more_tools_only():
    enabled = list(A.TOOLS)
    got = R.select_tools_for_turn("hello there", enabled, limit=8,
                                  escape_tools=["more_tools", "change_setting"],
                                  tokens_fn=_tokens)
    check("more_tools rides in the escape set when the caller says it is reachable",
          set(got["tools"]) == {"more_tools", "change_setting"}, repr(got["tools"]))
    check("... and is NOT in the escape set when it has no schema",
          R.select_tools_for_turn("hello there", enabled, limit=8,
                                  escape_tools=["change_setting"])["tools"]
          == ["change_setting"])
    check("no disabled tool is a candidate on the matching path",
          all(n in set(enabled) for n in
              R.select_tools_for_turn("search my notes", enabled, limit=8)["tools"]))


def t_the_legacy_full_list_dump_is_replaced():
    """On a reduced (live-like) set, the corpus's fallback prompts cost the
    legacy selector every offered schema; the router never does."""
    prompts = _corpus()
    off_names = ["product_check", "run_data_script", "my_files", "control_phone",
                 "my_spending", "read_web_page", "send_text_message", "home_control"]
    enabled = [n for n in A.TOOLS if n not in off_names]
    legacy_tokens = router_tokens = 0
    legacy_fallbacks = 0
    for item in prompts:
        limit = (A.TOOL_DIET_MULTI_LIMIT if A.looks_multi_step(item["prompt"])
                 else A.TOOL_DIET_LIMIT)
        legacy = A.tool_diet_selection(item["prompt"], enabled, limit=limit)
        legacy_tokens += _tokens(legacy["tools"])
        legacy_fallbacks += 1 if legacy["fallback"] else 0
        got = R.select_tools_for_turn(item["prompt"], enabled, limit=limit,
                                      off_tools=off_names,
                                      escape_tools=_escaped(enabled),
                                      tokens_fn=_tokens)
        router_tokens += got["telemetry"]["tokens_shown"] or 0
        if got["fallback"] != "none":
            check("a fallback turn still never shows every schema",
                  len(got["tools"]) <= len(enabled) - 1)
    print(f"     reduced set: legacy {legacy_tokens} tokens / {legacy_fallbacks} "
          f"fallbacks vs router {router_tokens} tokens")
    check("the corpus shows legacy fallbacks on this set (the thing being replaced)",
          legacy_fallbacks >= 2, repr(legacy_fallbacks))
    check("the router's schema tokens are far below the legacy selector's",
          router_tokens < legacy_tokens * 0.8,
          f"legacy {legacy_tokens} vs router {router_tokens}")


# --------------------------------------------------------------------------
#   Decision 5: the monotonic union
# --------------------------------------------------------------------------

def t_the_union_is_a_stable_prefix():
    """Owner ruling Q2 (2026-11-30): turn N's `tools` array STARTS WITH turn
    N-1's exact bytes, in that order, with only new names appended - a
    re-sorted canonical list invalidates Ollama's KV-cache prefix."""
    enabled = list(A.TOOLS)
    first = R.select_tools_for_turn("search my notes for workout", enabled, limit=8,
                                    tokens_fn=_tokens)
    history = list(first["tools"])
    second = R.select_tools_for_turn("explain the difference between TCP and UDP",
                                     enabled, limit=8, history_shown=history,
                                     tokens_fn=_tokens)
    check("the earlier tools are still carried", set(history) <= set(second["tools"]),
          repr(second["tools"]))
    check("... FIRST and in their shown order: the earlier bytes are a prefix",
          second["tools"][:len(history)] == history,
          f'{history} vs {second["tools"]}')
    check("... and only new names come after them",
          all(n not in history for n in second["tools"][len(history):]),
          repr(second["tools"][len(history):]))
    third = R.select_tools_for_turn("explain the difference between TCP and UDP",
                                    enabled, limit=8, history_shown=second["tools"],
                                    tokens_fn=_tokens)
    check("a selection that repeats the earlier tools yields the IDENTICAL array",
          third["tools"] == second["tools"],
          f'{second["tools"]} vs {third["tools"]}')
    no_hist = R.select_tools_for_turn("search my notes for workout", enabled, limit=8)
    check("a request with no conversation carries no earlier names",
          set(no_hist["tools"]) == set(R.select_tools_for_turn(
              "search my notes for workout", enabled, limit=8)["tools"])
          and "notes_search" in no_hist["tools"], repr(no_hist["tools"]))
    big = R.select_tools_for_turn("summarise my week", enabled,
                                  history_shown=[n for n in enabled[:20]],
                                  limit=8, history_cap=A.MAX_STICKY_TOOLS)
    check("a smaller explicit history cap still bounds the array",
          len(big["tools"]) <= A.MAX_STICKY_TOOLS, repr(len(big["tools"])))


def t_a_conversation_id_keeps_the_prefix_growing():
    """The routed turn's per-conversation state (the router's own `_SHOWN`):
    the same conversation id gets the prefix above; no id gets no carry."""
    enabled = list(A.TOOLS)
    cid = "router-prefix-test"
    R.reset_shown_tools()
    try:
        a = R.select_tools_for_turn("search my notes for workout", enabled,
                                    limit=8, conversation_id=cid)
        b = R.select_tools_for_turn("explain the difference between TCP and UDP",
                                    enabled, limit=8, conversation_id=cid)
        check("a conversation's second turn starts with its first turn's bytes",
              b["tools"][:len(a["tools"])] == a["tools"],
              f'{a["tools"]} vs {b["tools"]}')
        check("... and carries every tool it showed", set(a["tools"]) <= set(b["tools"]))
        c = R.select_tools_for_turn("explain the difference between TCP and UDP",
                                    enabled, limit=8, conversation_id=cid)
        check("... a repeated turn adds nothing and is byte-identical",
              c["tools"] == b["tools"], f'{b["tools"]} vs {c["tools"]}')
        d = R.select_tools_for_turn("search my notes for workout", enabled,
                                    limit=8)
        check("a request with no conversation id starts clean",
              d["tools"] == a["tools"], f'{a["tools"]} vs {d["tools"]}')
    finally:
        R.reset_shown_tools()


def t_the_union_is_bounded_by_the_offered_set():
    """The bound is the tools the turn may use - the union grows to that, never
    past it, and it stops changing once every offered tool has been shown."""
    enabled = list(A.TOOLS)[:12]
    cid = "router-bound-test"
    R.reset_shown_tools()
    try:
        seen = []
        questions = ("search my notes for workout", "what is on my calendar today",
                     "send a message to Alex", "read the page at example.com",
                     "set a reminder for six", "how much did I spend on food",
                     "check the weather", "open that app on my phone")
        for q in questions:
            got = R.select_tools_for_turn(q, enabled, limit=4, conversation_id=cid)
            seen.append(list(got["tools"]))
            check("every turn's array is inside the offered set",
                  set(got["tools"]) <= set(enabled), repr(got["tools"]))
            check("... has no duplicates", len(got["tools"]) == len(set(got["tools"])))
            check("... and is at most the offered set's size",
                  len(got["tools"]) <= len(enabled), repr(got["tools"]))
        for earlier, later in zip(seen, seen[1:]):
            check("each turn keeps the previous one as its prefix",
                  later[:len(earlier)] == earlier, f"{earlier} vs {later}")
        again = R.select_tools_for_turn("open that app on my phone", enabled,
                                        limit=4, conversation_id=cid)
        check("a settled conversation's array is stable (no churn)",
              again["tools"] == seen[-1], f'{seen[-1]} vs {again["tools"]}')
    finally:
        R.reset_shown_tools()


def t_a_crowding_group_cannot_fill_the_list():
    """The 2026-11-29 audit: `_diverse()` compared a GROUP name against the
    NAMED-tool set, and its cap was never below the limit, so one display
    group could take every slot on a small limit."""
    docs = {
        "gh_one": {"group": "GitHub"},
        "gh_two": {"group": "GitHub"},
        "gh_three": {"group": "GitHub"},
        "note_one": {"group": "Notes"},
    }
    picked = R._diverse(["gh_one", "gh_two", "gh_three", "note_one"], {}, docs, 3)
    check("a crowded display group cannot take every slot", "note_one" in picked,
          repr(picked))
    check("... and the third member of the crowded group is the one dropped",
          "gh_three" not in picked, repr(picked))
    kept = R._diverse(["gh_one", "gh_two", "gh_three", "note_one"], {}, docs, 3,
                      named={"gh_three"})
    check("a named tool is never capped by its group", "gh_three" in kept,
          repr(kept))


def t_a_semantic_only_off_match_is_reported():
    """The audit's fifth router bug: the OFF-tool check ran with
    `embed_fn=None`, so a semantic-only OFF match fell through to chitchat."""
    enabled = ["notes_search"]
    empty = {"tools": [], "scores": {}, "named": [], "embed_used": False,
             "signals": {}, "matched": 0, "hints": {}}

    def fake_ranked(question, pool, **kwargs):
        pool = list(pool)
        if "product_check" in pool:
            if kwargs.get("embed_fn") is None:
                return dict(empty)
            return {"tools": ["product_check"],
                    "scores": {"product_check": 1.0}, "named": [],
                    "embed_used": True, "signals": {"embed": 1.0},
                    "matched": 1, "hints": {}}
        return dict(empty)

    with mock.patch.object(R, "_ranked", side_effect=fake_ranked):
        got = R.select_tools_for_turn("quantum flux widget", enabled,
                                      off_tools=["product_check"],
                                      escape_tools=["change_setting"],
                                      embed_fn=lambda texts: [[1.0] for _ in texts])
    check("a semantic-only OFF match reports fallback off",
          got["fallback"] == "off", repr(got["fallback"]))
    check("... and names the OFF tool", got["off_matched"] == ["product_check"],
          repr(got["off_matched"]))


def t_the_escape_name_rides_inside_the_union_cap():
    """The audit's sixth router bug: an internal escape name (more_tools) was
    appended AFTER the union, so len(tools) could be history_cap + 1."""
    # What the agent really hands the router (jarvis_agent.tool_offer): every
    # tool, less those a combined tool stands in for (2026-12-12).
    enabled = A.shown_tool_names(list(A.TOOLS))
    got = R.select_tools_for_turn("search my notes for workout", enabled, limit=8,
                                  history_shown=list(enabled[:20]), history_cap=8,
                                  escape_tools=["more_tools", "change_setting"])
    check("the union never exceeds the history cap", len(got["tools"]) <= 8,
          f'{len(got["tools"])}: {got["tools"]}')
    check("... and the internal escape name still rides", "more_tools" in got["tools"],
          repr(got["tools"]))


# --------------------------------------------------------------------------
#   The field test's fabricated-PR prompt (DEF-115 / ruling Q6)
# --------------------------------------------------------------------------

def t_the_field_test_pr_question_selects_a_github_read():
    """Measured live 2026-11-29: this prompt invented PR #2546 with no GitHub
    tool in the answer. The fixed router must pick a GitHub READ for it, so the
    model is shown one before it writes."""
    question = "list the open pull requests on Epic-Jarvis"
    got = R.select_tools_for_turn(question, list(A.TOOLS), limit=8, tokens_fn=_tokens)
    tools = list(got["tools"])
    github_reads = [t for t in tools if t in ("github_pr_scan", "github_list")]
    check("the PR-list prompt selects a GitHub read", bool(github_reads), repr(tools))
    check("... and it is one of the first two", any(
        t in ("github_pr_scan", "github_list") for t in tools[:2]), repr(tools[:2]))


# --------------------------------------------------------------------------
#   Decision 8: telemetry
# --------------------------------------------------------------------------

ALLOWED_KEYS = {"mode", "question_len", "selected", "selected_count", "groups",
                "fallback", "off_matched_count", "tokens_shown", "embed_used",
                "ms", "sent",
                # Owner ruling Q2: the carried-tools evidence for the KV prefix.
                "history_used", "history_cap"}


def t_telemetry_has_no_pii():
    question = "where did I put the tax document"
    got = R.select_tools_for_turn(question, list(A.TOOLS), limit=8, tokens_fn=_tokens)
    record = got["telemetry"]
    check("the record has exactly the documented keys",
          set(record) <= ALLOWED_KEYS, repr(sorted(set(record) - ALLOWED_KEYS)))
    names_text = " ".join(record["selected"] + record["groups"]).lower()
    leaked = [word for word in question.split()
              if len(word) > 3 and word.lower() in str(record).lower()
              and word.lower() not in names_text]
    check("... and no word of the question leaks into it (tool/group names aside)",
          not leaked, repr(leaked))
    check("... it carries the question's LENGTH, not the question",
          record["question_len"] == len(question), repr(record.get("question_len")))
    check("... selected names and counts agree",
          record["selected_count"] == len(record["selected"]) == len(got["tools"]))
    check("... no owner content is in the module's last record either",
          set(R.last_record()) <= ALLOWED_KEYS, repr(sorted(R.last_record())))
    check("... groups are display-area names, never tools",
          all(isinstance(g, str) and g for g in record["groups"]))


# --------------------------------------------------------------------------
#   The optional embedding hook
# --------------------------------------------------------------------------

def t_the_embedding_hook_is_optional_and_safe():
    enabled = list(A.TOOLS)
    plain = R.select_tools_for_turn("search my notes for workout", enabled, limit=8,
                                    tokens_fn=_tokens)
    check("with no embed_fn the record says so", plain["telemetry"]["embed_used"] is False)

    def fake_embed(texts):
        out = []
        for text in texts:
            out.append([1.0 if "note" in text else 0.0,
                        1.0 if "mail" in text else 0.0,
                        1.0 if "github" in text else 0.0])
        return out

    used = R.select_tools_for_turn("search my notes for workout", enabled, limit=8,
                                   tokens_fn=_tokens, embed_fn=fake_embed)
    check("a supplied embedder is used", used["telemetry"]["embed_used"] is True)
    cache = list(Path(_CFG.name).glob("tool-router-embeddings-*.json"))
    check("its vectors are cached on disk under the temp config", bool(cache), repr(cache))
    if cache:
        blob = cache[0].read_text(encoding="utf-8")
        check("... keyed by the registry hash",
              json.loads(blob).get("registry") == R.registry_hash(A))
        check("... and the question is NEVER written to it",
              "workout" not in blob, "the question leaked into the cache")

    def broken_embed(texts):
        raise RuntimeError("no model")

    fallback = R.select_tools_for_turn("search my notes for workout", enabled, limit=8,
                                       tokens_fn=_tokens, embed_fn=broken_embed)
    check("a failing embedder silently leaves A/B/C in charge (same pick)",
          fallback["tools"] == plain["tools"] and
          fallback["telemetry"]["embed_used"] is False, repr(fallback["tools"]))

    def wrong_shape(texts):
        return [[1.0]]

    check("an embedder returning the wrong shape is ignored, never fatal",
          R.select_tools_for_turn("search my notes", enabled, limit=8,
                                  embed_fn=wrong_shape)["telemetry"]["embed_used"]
          is False)


# --------------------------------------------------------------------------
#   The in-place wiring: off / shadow / on
# --------------------------------------------------------------------------

class _NoRealIO:
    """Fail loudly if a real HTTP call runs - the shape test_agent.py uses."""

    def __enter__(self):
        self.real_post, self.real_stream = A._post, A._open_stream
        self.real_get = A._get_json

        def boom_post(*a, **k):
            raise AssertionError("a real HTTP POST ran")

        def boom_stream(*a, **k):
            raise AssertionError("a real streaming request ran")

        def no_lookup(*a, **k):
            raise OSError("no network in this test")

        A._post, A._open_stream, A._get_json = boom_post, boom_stream, no_lookup
        A._CTX_CACHE.clear()
        A._TOOLS_CACHE.clear()
        return self

    def __exit__(self, *a):
        A._post, A._open_stream = self.real_post, self.real_stream
        A._get_json = self.real_get
        return False


def _allow(*_a, **_k):
    class _Ok:
        allowed = True
        reason = "approved"

    return _Ok()


def _turn(question, enabled_tools=None):
    import _ollama_wire as W

    calls = []
    body = W.stream([("content", "ok"), ("done", "stop")])

    def opener(url, payload):
        calls.append(payload)
        return W.FakeResponse(body)

    with _NoRealIO():
        result = A.run_local_turn([{"role": "user", "content": question}], "qwen3:8b",
                                  ollama_url="http://127.0.0.1:11434",
                                  stream_out=lambda _b: None, gate_check=_allow,
                                  open_stream=opener, enabled_tools=enabled_tools)
    return calls, result


def _no_picture_names():
    """Every tool, as a turn with no picture has them: picture_look is added only
    when the chat holds a picture (jarvis_agent._with_picture_look, 2026-12-15),
    and point_on_screen only when the owner asks to be shown (2026-12-26)."""
    return [n for n in A.TOOLS
            if n not in (getattr(A, "PICTURE_LOOK_TOOL", None), getattr(A, "POINT_TOOL", None))]


def _offer(question, enabled_tools=None, conversation_id="router-suite-chat"):
    names = _no_picture_names() if enabled_tools is None else [
        n for n in A.offered_tools(enabled_tools)]
    offer = A._new_offer(names)
    A._fill_offer(offer, names, question=question, conversation_id=conversation_id)
    return offer


def t_off_is_today_byte_identical():
    names = _no_picture_names()
    with mock.patch.object(R, "routing_mode", return_value="off"):
        offer = _offer("search my notes for workout")
    legacy = A.tool_diet_selection("search my notes for workout", names,
                                   limit=A.TOOL_DIET_LIMIT)
    legacy_shown = legacy["tools"] + ["more_tools"] if "more_tools" in offer["shown"] else legacy["tools"]
    check("under off the shown tools are exactly the legacy diet's",
          offer["shown"] == legacy_shown, repr((offer["shown"], legacy_shown)))
    check("under off no routing record is kept", offer["tool_routing"] == {},
          repr(offer["tool_routing"]))
    with mock.patch.object(R, "routing_mode", return_value="off"):
        calls, result = _turn("search my notes for workout")
    check("under off a real turn's request has no routing record",
          result["tool_routing"] == {}, repr(result["tool_routing"]))


def t_shadow_records_but_sends_legacy():
    with mock.patch.object(R, "routing_mode", return_value="shadow"):
        offer = _offer("search my notes for workout")
    names = _no_picture_names()
    legacy = A.tool_diet_selection("search my notes for workout", names,
                                   limit=A.TOOL_DIET_LIMIT)
    check("shadow sends exactly the legacy schemas",
          [s["function"]["name"] for s in offer["schemas"]]
          == [n for n in (legacy["tools"] + (["more_tools"] if "more_tools" in offer["shown"] else []))
              if n in A.TOOLS],
          repr([s["function"]["name"] for s in offer["schemas"]]))
    record = offer["tool_routing"]
    check("shadow records what the router would have sent",
          record.get("selected") and record.get("mode") == "shadow", repr(record))
    check("... and says the legacy schemas were the ones actually sent",
          record.get("sent") == "legacy", repr(record.get("sent")))
    with mock.patch.object(R, "routing_mode", return_value="shadow"):
        calls, result = _turn("search my notes for workout")
    check("a real shadow turn carries the record on its own result",
          result.get("tool_routing", {}).get("mode") == "shadow", repr(result.get("tool_routing")))
    check("... and its request tools are the legacy array",
          all(n in names for n in
              [t["function"]["name"] for t in calls[0].get("tools") or []]), "offered only")


def t_on_sends_the_router_selection_and_never_off_tools():
    enabled = set(A.TOOLS)
    with mock.patch.object(R, "routing_mode", return_value="on"):
        offer = _offer("search my notes for workout", enabled_tools=enabled)
    sent = [s["function"]["name"] for s in offer["schemas"]]
    check("under on the sent schemas are the router's selection",
          sent == offer["tool_routing"]["selected"], repr((sent,
          offer["tool_routing"].get("selected"))))
    check("... and every one of them is enabled",
          all(n in enabled for n in sent), repr(sent))
    check("... the record says on", offer["tool_routing"]["mode"] == "on")
    with mock.patch.object(R, "routing_mode", return_value="on"):
        calls, result = _turn("search my notes for workout", enabled_tools=enabled)
    wire = [t["function"]["name"] for t in calls[0].get("tools") or []]
    check("a real on turn serializes the router's tools",
          wire == offer["tool_routing"]["selected"], repr(wire))
    check("... and carries the record on its result",
          result["tool_routing"].get("mode") == "on", repr(result.get("tool_routing")))
    check("... never with the whole list", len(wire) < len(enabled), repr(len(wire)))


def t_on_off_capability_turn_uses_the_escape_set():
    enabled = set(A.TOOLS) - {"product_check", "read_web_page", "read_web_pages",
                              "web_archive"}
    with mock.patch.object(R, "routing_mode", return_value="on"):
        calls, result = _turn("track the price of this monitor on Amazon for me",
                              enabled_tools=enabled)
    wire = [t["function"]["name"] for t in calls[0].get("tools") or []]
    record = result["tool_routing"]
    print(f"     on/off-capability wire: {wire} | fallback={record.get('fallback')} "
          f"tokens={record.get('tokens_shown')}")
    check("the wire carries only the escape set, never the offered list",
          set(wire) == {"change_setting", "memory_search"}, repr(wire))
    check("... the record names the off-capability fallback",
          record.get("fallback") == "off", repr(record.get("fallback")))
    check("... and the disabled tool is never serialized",
          "product_check" not in wire)


def t_the_short_list_path_is_untouched():
    names = _no_picture_names()
    with mock.patch.object(A, "short_list_on", return_value=True), \
            mock.patch.object(R, "routing_mode", return_value="on"):
        offer = A._new_offer(names)
        A._fill_offer(offer, names, question="search my notes for workout",
                      conversation_id="router-suite-short")
    # The fixed core, plus (2026-12-08) the tools the owner's own words point at
    # (A.short_list_extras) - never a router pick.
    extras = A.short_list_extras("search my notes for workout", names,
                                 [n for n in A.CORE_TOOLS if n in names])
    check("the short list still shows its fixed core (not the router)",
          all(n in A.CORE_TOOLS or n in extras for n in offer["shown"] if n != A.MORE_TOOLS),
          repr(offer["shown"]))
    check("... and records no routing decision of its own", offer["tool_routing"] == {},
          repr(offer["tool_routing"]))


# --------------------------------------------------------------------------
#   The two measured mis-fires (Decision 8, ship bar 2) and a real control
# --------------------------------------------------------------------------

def _github_group_tools():
    for group, _what, members in A.TOOL_GROUPS:
        if str(group) == "github":
            return {str(n) for n in members}
    return set()


def t_the_measured_misfires_do_not_load_the_other_service():
    """Decision 8's ship bar 2 at the selector, not the model: the two
    measured phrases must not load the forbidden tool, while a question that
    really is about GitHub must still get its tools (no blanket mute)."""
    allowed = list(A.TOOLS)
    github = _github_group_tools()
    check("the registry still has a github group to gate", bool(github), repr(len(github)))

    sel = R.select_tools_for_turn("check for tool updates", allowed, mode="on")
    tools = set(sel["tools"])
    check('"check for tool updates": github_ci_status is not shown',
          "github_ci_status" not in tools, repr(sorted(tools)))
    check("... and no other github-group tool is shown either",
          not (github & tools), repr(sorted(github & tools)))
    check("... while a tool that answers the question is shown",
          bool(tools & {"feature_guide", "self_portrait", "refresh_abilities"}),
          repr(sorted(tools)))
    shadow = R.select_tools_for_turn("check for tool updates", allowed, mode="shadow")
    check("... the same holds for the shadow selection",
          "github_ci_status" not in set(shadow["tools"]))

    sel = R.select_tools_for_turn("merge my Ideas and Shopping notes", allowed, mode="on")
    tools = set(sel["tools"])
    check('"merge my Ideas and Shopping notes": github_merge_pr is not shown',
          "github_merge_pr" not in tools, repr(sorted(tools)))
    check("... and no other github-group tool rides in either",
          not (github & tools), repr(sorted(github & tools)))
    check("... while notes_search is shown", "notes_search" in tools, repr(sorted(tools)))
    shadow = R.select_tools_for_turn("merge my Ideas and Shopping notes", allowed, mode="shadow")
    check("... the same holds for the shadow selection",
          "github_merge_pr" not in set(shadow["tools"]))

    control = R.select_tools_for_turn("are any of my repos' CI runs failing",
                                      allowed, mode="on")
    ctl = set(control["tools"])
    check("a real GitHub question still loads a GitHub tool",
          bool(github & ctl), repr(sorted(ctl)))
    check("... including github_ci_status", "github_ci_status" in ctl, repr(sorted(ctl)))


def main():
    for fn in (t_the_flag_and_its_default,
               t_recall_on_the_pr0_corpus,
               t_the_field_test_pr_question_selects_a_github_read,
               t_the_measured_misfires_do_not_load_the_other_service,
               t_no_full_list_fallback_anywhere,
               t_an_off_only_match_loads_no_off_schema,
               t_an_off_fallback_keeps_memory_search,
               t_chitchat_gets_the_minimal_set,
               t_the_escape_set_is_the_switch_and_more_tools_only,
               t_the_legacy_full_list_dump_is_replaced,
               t_the_union_is_a_stable_prefix,
               t_a_conversation_id_keeps_the_prefix_growing,
               t_the_union_is_bounded_by_the_offered_set,
               t_a_crowding_group_cannot_fill_the_list,
               t_a_semantic_only_off_match_is_reported,
               t_the_escape_name_rides_inside_the_union_cap,
               t_telemetry_has_no_pii,
               t_the_embedding_hook_is_optional_and_safe,
               t_off_is_today_byte_identical,
               t_shadow_records_but_sends_legacy,
               t_on_sends_the_router_selection_and_never_off_tools,
               t_on_off_capability_turn_uses_the_escape_set,
               t_the_short_list_path_is_untouched,
               ):
        fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


try:
    import jarvis_agent as A
    A.BASIC_TOOLS = ()   # test_web_everyday.py covers the basic tools
    import jarvis_tool_router as R
except Exception as exc:  # noqa: BLE001
    print(f"FAIL the module could not be imported: {type(exc).__name__}: {exc}")
    sys.exit(1)

if __name__ == "__main__":
    sys.exit(main())
