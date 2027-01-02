"""jarvis_agent.py: every tool call gated before it runs, nothing real touched.

Three things are proven, not just the happy path: a denied tool never
executes, an unclassified/ungated tool fails CLOSED rather than running
anyway, and the answer the app receives is exactly the words the model
wrote - streamed as they arrive, asked for once, never synthesised here.

The model's side of every streamed turn below is Ollama's REAL
/v1/chat/completions body, built by _ollama_wire.py from Ollama's own source
- not an invented `{"done":true}`.

    python3 test_agent.py
"""
import atexit
import json
import os
import sys
import tempfile
from unittest import mock
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
# ...and the ten modules this repository ships WHOLE, from backend/rebuilt/.
# On the owner's PC apply-patches.ps1 copies each one BESIDE jarvis_hud.py, and
# run_suites.py flattens the same ten into the staged backend it hands every
# suite - so in both of those the whole backend sits in one folder, which is
# what CI's Ubuntu job runs against. Run this file directly instead and they are
# the one thing missing: `import jarvis_framework` fails inside
# jarvis_inbox_tidy (its own `try:` makes `fw` None), `tier_of()` then answers
# its fail-closed default "ask" for EVERY action, and tidy_inbox refuses at the
# email_read pre-gate before the tier check these tests drive is reached - 5
# failures that say nothing about the product ("tidy_inbox at auto: the model is
# told why" x3, and two `at tier ask ... runs`). Flattened in here, so that
# `python backend/test_agent.py` measures the shipped tiers rather than that
# default. Seen through `python backend/run_suites.py test_agent.py`, which
# stages the backend this way, the same suite is 202 passed, 0 failed.
sys.path.insert(0, str(Path(__file__).resolve().parent / "rebuilt"))

# THIS SUITE'S OWN EMPTY CONFIG FOLDER, and why it is here (Gemini review item
# 5, 2026-11-01).
#
# The checks below pin the exact request a turn sends. Two things in that
# request are read from THIS PC's saved state at request time, so on the
# owner's workstation they arrive in the middle of the messages and every
# exact-list check around them fails - while CI, which has no owner config,
# stays green. That is the suite reading the desk it runs on, not a wrong
# answer:
#
#   * the Cloud preset line. With a provider chosen
#     (~/.openjarvis/cloud-choice.json, written by the Presets menu) the turn
#     carries "The Cloud preset is set to DeepSeek (api.deepseek.com, model
#     deepseek-flash); ...", added by jarvis_agent.with_cloud_state_note()
#     through jarvis_presets (owner-reported bug 2026-10-31, so the line is
#     CORRECT to add - just not inside a test that pins the prompt bytes);
#   * the run_data_script sandbox tool. Its switch is sandbox.json in the JARVIS
#     settings folder ({"enabled": true} on this PC), and ON adds it to the
#     offered list wherever the enabled set does or does not name it - so
#     `enabled_tools={"calculator"}` still offers it, and "an empty enabled set
#     offers no tools at all" stops being true.
#
# MEASURED, 2026-11-01, this PC, origin/main c1b5c5236:
#   * OPENJARVIS_CONFIG_DIR unset (so ~/.openjarvis): 304 passed, 11 failed;
#   * OPENJARVIS_CONFIG_DIR pointed at an empty folder: 311 passed, 4 failed.
# The 7 that move are the cloud line and the data-script switch. The 4 that do
# not are `jarvis_gate._TOOL_ACTIONS` entries missing for four newer tools - a
# different fault, separate from this folder, and it is not hidden here.
#
# So the folder is made empty for this process BEFORE any module of the
# product is imported (so none of them can cache ~/.openjarvis first), the way
# test_schedule.py and test_manner.py do it. Nothing is written to the owner's
# real config, and the setting is put back on the way out. A relative "temp
# folder" would not be enough: ~/.openjarvis is what every `_config_dir()`
# falls back to, and several modules resolve it at import time.
_CFG = tempfile.TemporaryDirectory(prefix="jarvis-agent-cfg-")
_SAVED_CONFIG_DIR = os.environ.get("OPENJARVIS_CONFIG_DIR")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name


def _restore_config_dir():
    if _SAVED_CONFIG_DIR is None:
        os.environ.pop("OPENJARVIS_CONFIG_DIR", None)
    else:
        os.environ["OPENJARVIS_CONFIG_DIR"] = _SAVED_CONFIG_DIR
    _CFG.cleanup()


atexit.register(_restore_config_dir)

# On a real install (JARVIS_BACKEND set), the backend's own copy must be
# there and be this one - see _where.require_shipped.
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_agent.py")
import jarvis_agent as AG

# The model/preset knowledge line comes from THIS PC's live state (2026-10-31).
# These tests pin the rules block and the request around it, not the host's
# installed model, so the line is stubbed here; the new suite
# backend/test_model_self_knowledge.py proves the line with a fake PC.
try:
    import jarvis_model_knowledge as _model_knowledge
    _model_knowledge.prompt_line = lambda: ""
except Exception:
    pass
# The owner's manner line (jarvis_manner.py) has its own suite, test_manner.py;
# this one checks the rest of the request word for word, so it is left out here.
AG._manner_now = lambda *a, **k: None
# The Personalize Atlas line (jarvis_agent.with_setup_state_note, Wave B
# 2026-11-03) is ONE system line added to every local turn while the quiz is
# unfinished - correct to send, but not inside a test that pins the rules block
# and the request around it. test_setup_quiz.py proves that line and its placing.
AG.setup_state_note = lambda: None
import _ollama_wire as W  # noqa: E402

# Every turn in this file would otherwise reach the default end-of-turn
# recorder, which writes to the real audit log and may raise a real skill
# card on the owner's machine. Captured here instead, for every test.
RECORDED = []
AG._record_chain = RECORDED.append
# Likewise the default step sink (the event bus, for Brain -> Live): the real
# one is kept for the one test that checks it, and every other turn lands
# here instead of on whatever jarvis_events this process can import.
REAL_PUBLISH_STEP = AG._publish_step
PUBLISHED_STEPS = []
AG._publish_step = PUBLISHED_STEPS.append

FAILED, PASSED = [], []
SKIPPED = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    """A check this machine cannot run: printed as `skip`, counted on its own,
    never as a pass. (It used to be check("SKIP - ...", True) - a condition of
    the constant True, so it printed as a pass and was counted as one.)"""
    SKIPPED.append(why)
    print(f"skip  {why}")


class NoRealIO:
    """Fail loudly if the real (network-touching) post/stream ever runs."""

    def __enter__(self):
        self.real_post, self.real_stream = AG._post, AG._open_stream
        self.real_get = AG._get_json
        def boom_post(*a, **k):
            raise AssertionError("a real HTTP POST ran")
        def boom_stream(*a, **k):
            raise AssertionError("a real streaming request ran")
        def no_lookup(*a, **k):
            # The context-length lookup (/api/ps, /api/show). Failing here is
            # the "Ollama cannot say" case: the conservative default is used.
            raise OSError("no network in this test")
        AG._post, AG._open_stream, AG._get_json = boom_post, boom_stream, no_lookup
        AG._CTX_CACHE.clear()
        AG._TOOLS_CACHE.clear()
        return self

    def __exit__(self, *a):
        AG._post, AG._open_stream = self.real_post, self.real_stream
        AG._get_json = self.real_get
        return False


class FakeStream:
    """A context manager standing in for urllib's response object."""
    def __init__(self, chunks):
        self._chunks = list(chunks) + [b""]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, _n=1024):
        return self._chunks.pop(0) if self._chunks else b""


def allow(*_a, **_k):
    class _Ok:
        allowed = True
        reason = "approved"
    return _Ok()


def deny(*_a, **_k):
    class _No:
        allowed = False
        reason = "denied by a human"
    return _No()


def _events(resp):
    """A scripted whole response, as the events Ollama would stream for it."""
    msg = ((resp.get("choices") or [{}])[0].get("message")) or {}
    ev = []
    text = msg.get("content") or ""
    if len(text) > 1:
        half = len(text) // 2
        ev += [("content", text[:half]), ("content", text[half:])]
    elif text:
        ev.append(("content", text))
    calls = msg.get("tool_calls") or []
    if calls:
        ev.append(("tool_calls", [{"id": c.get("id"), "name": c["function"]["name"],
                                   "arguments": c["function"].get("arguments")}
                                  for c in calls]))
    ev.append(("done", "stop"))
    return ev


def scripted_stream(responses, legacy=False):
    """Like scripted_post, but each round is streamed: the opener hands back
    Ollama's real SSE body for the next scripted response."""
    calls = []
    it = iter(responses)
    def opener(url, payload):
        calls.append(payload)
        return W.FakeResponse(W.stream(_events(next(it)), legacy=legacy))
    return opener, calls


def answer_text(streamed) -> str:
    """The words an app would show, read out of what the turn wrote."""
    text = []
    for line in b"".join(streamed).split(b"\n"):
        line = line.strip()
        if not line.startswith(b"data:") or line[5:].strip() == b"[DONE]":
            continue
        obj = json.loads(line[5:])
        delta = obj["choices"][0].get("delta") or {}
        text.append(delta.get("content") or "")
    return "".join(text)


def scripted_post(responses):
    """Returns a `post` that answers each call with the next scripted
    response, and records every payload it was given."""
    calls = []
    it = iter(responses)
    def caller(url, payload):
        calls.append(payload)
        return next(it)
    return caller, calls


def t_no_tool_call_streams_straight_through():
    responses = [{"choices": [{"message": {"role": "assistant", "content": "hi there"}}]}]
    opener, calls = scripted_stream(responses)
    streamed = []
    with NoRealIO():
        AG.run_local_turn(
            [{"role": "user", "content": "hello"}], "qwen3:8b", ollama_url="http://127.0.0.1:11434",
            stream_out=streamed.append, gate_check=allow, open_stream=opener)
    # The bug this guards against: every turn with tools on used to be
    # generated TWICE - once whole and unseen to look for tool calls, then
    # thrown away and generated again as a stream. Silence, then a different
    # answer. A round that asks for no tool now IS the answer.
    check("exactly ONE request when no tool is requested - the answer is not asked for twice",
          len(calls) == 1, repr(len(calls)))
    check("that one request streams", bool(calls) and calls[0]["stream"] is True, repr(calls))
    check("the words the app gets are the model's own",
          answer_text(streamed) == "hi there", repr(streamed))
    blob = b"".join(streamed)
    check("the answer ends the way Ollama ends one: a finish_reason, then [DONE]",
          blob.rstrip().endswith(b"data: [DONE]") and b'"finish_reason":"stop"' in blob,
          repr(blob[-200:]))
    check("thinking is switched off on the request (reasoning_effort none)",
          bool(calls) and calls[0].get("reasoning_effort") == "none", repr(calls))
    check("an answer length is always set, the same for every window",
          bool(calls) and calls[0].get("max_tokens") == AG.DEFAULT_MAX_TOKENS, repr(calls))


def t_a_drafting_turn_gets_the_style_block_only_when_asked():
    """Q4: the style block rides on a DRAFTING turn only, as a data system
    message before the answer. Temporary chat gets nothing; an ordinary
    question gets nothing. The block arrives through the real seam in
    run_local_turn, not by a test calling it."""
    import jarvis_voiceprint as VP

    content = "Here is how the owner has written about similar things before.\n- a sample"
    opened = []

    def once():
        responses = [{"choices": [{"message": {"role": "assistant", "content": "done"}}]}]
        opener, calls = scripted_stream(responses)
        return opener, calls

    with mock.patch.object(VP, "drafting_request", return_value=True), \
            mock.patch.object(VP, "drafting_block", return_value=content):
        opener, calls = once()
        with NoRealIO():
            AG.run_local_turn([{"role": "user", "content": "write this in my voice"}],
                              "qwen3:8b", ollama_url="http://127.0.0.1:11434",
                              stream_out=lambda b: None, gate_check=allow,
                              open_stream=opener)
        msgs = calls[0]["messages"]
        style_at = next((i for i, m in enumerate(msgs)
                         if m.get("role") == "system" and m.get("content") == content), -1)
        user_at = next((i for i, m in enumerate(msgs) if m.get("role") == "user"), -1)
        check("a drafting turn carries the style block as a DATA system message",
              style_at >= 0, repr(msgs[:3])[:200])
        check("... and the block is before the owner's words",
              style_at >= 0 and 0 <= style_at < user_at, (style_at, user_at))

    opener, calls = once()
    with NoRealIO():
        AG.run_local_turn([{"role": "user", "content": "what is 2+2"}],
                          "qwen3:8b", ollama_url="http://127.0.0.1:11434",
                          stream_out=lambda b: None, gate_check=allow,
                          open_stream=opener)
    check("an ordinary question does not gain a style message",
          all(m.get("content") != content for m in calls[0]["messages"]),
          repr(calls[0]["messages"][:3])[:200])

    opener, calls = once()
    seen = {}

    def block_for(about, *, temporary=False, external=False, store=None):
        seen["temporary"] = temporary
        seen["external"] = external
        return "" if temporary else content

    with mock.patch.object(VP, "drafting_request", return_value=True), \
            mock.patch.object(VP, "drafting_block", side_effect=block_for):
        with NoRealIO():
            AG.run_local_turn([{"role": "user", "content": "write this in my voice"}],
                              "qwen3:8b", ollama_url="http://127.0.0.1:11434",
                              stream_out=lambda b: None, gate_check=allow,
                              request={"temporary": True}, open_stream=opener)
    check("a Temporary chat asks drafting_block with temporary=True",
          seen.get("temporary") is True, repr(seen))
    check("... and Temporary chat gets no style message",
          all(m.get("content") != content for m in calls[0]["messages"]),
          repr(calls[0]["messages"][:3])[:200])
    check("... and the external-chatbot flag is never set by this path",
          seen.get("external") is False, repr(seen))


def t_a_denied_tool_never_executes():
    executed = []
    real = AG.TOOLS["shell_exec"].execute
    AG.TOOLS["shell_exec"].execute = lambda args, state, **kw: executed.append(args) or {"ok": True}
    try:
        responses = [
            {"choices": [{"message": {"role": "assistant", "tool_calls": [
                {"id": "1", "function": {"name": "shell_exec",
                 "arguments": json.dumps({"command": "rm -rf /"})}}]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "I could not do that."}}]},
        ]
        post, calls = scripted_post(responses)
        with NoRealIO():
            AG.run_local_turn(
                [{"role": "user", "content": "delete everything"}], "qwen3:8b",
                ollama_url="http://127.0.0.1:11434", stream_out=lambda b: None, post=post,
                gate_check=deny,
                open_stream=lambda url, payload: FakeStream([b'{"done":true}\n']))
        check("a denied tool call never runs the real tool", executed == [], repr(executed))
        check("the model sees a refusal, not a silent success",
              "refused" in calls[1]["messages"][-1]["content"], repr(calls[1]["messages"][-1]))
    finally:
        AG.TOOLS["shell_exec"].execute = real


def t_an_approved_tool_actually_runs_and_feeds_back_the_result():
    real = AG.TOOLS["calculator"].execute
    AG.TOOLS["calculator"].execute = lambda args, state, **kw: {"ok": True, "value": 4}
    try:
        responses = [
            {"choices": [{"message": {"role": "assistant", "tool_calls": [
                {"id": "1", "function": {"name": "calculator",
                 "arguments": json.dumps({"expression": "2+2"})}}]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "It's 4."}}]},
        ]
        post, calls = scripted_post(responses)
        with NoRealIO():
            AG.run_local_turn(
                [{"role": "user", "content": "what is 2+2"}], "qwen3:8b",
                ollama_url="http://127.0.0.1:11434", stream_out=lambda b: None, post=post,
                gate_check=allow,
                open_stream=lambda url, payload: FakeStream([b'{"done":true}\n']))
        check("two rounds: the tool call, then the answer using its result", len(calls) == 2)
        tool_msg = calls[1]["messages"][-1]
        check("the tool's real result is fed back as a tool message",
              tool_msg["role"] == "tool" and '"value": 4' in tool_msg["content"],
              repr(tool_msg))
    finally:
        AG.TOOLS["calculator"].execute = real


def _cut_off_turn(responses):
    ran = []
    real = AG.TOOLS["calculator"].execute
    AG.TOOLS["calculator"].execute = lambda args, state, **kw: ran.append(args) or {"ok": True, "value": 4}
    sent = []
    try:
        post, calls = scripted_post(responses)
        with NoRealIO():
            AG.run_local_turn(
                [{"role": "user", "content": "what is 2+2"}], "qwen3:8b",
                ollama_url="http://127.0.0.1:11434", stream_out=sent.append, post=post,
                gate_check=allow, context_length=32768,
                open_stream=lambda url, payload: FakeStream([b'{"done":true}\n']))
    finally:
        AG.TOOLS["calculator"].execute = real
    return ran, calls, b"".join(x if isinstance(x, bytes) else str(x).encode() for x in sent).decode("utf-8", "replace")


def _cut(arguments=None):
    msg = {"role": "assistant", "content": ""}
    if arguments is not None:
        msg["tool_calls"] = [{"id": "1", "function": {"name": "calculator", "arguments": arguments}}]
    return {"choices": [{"message": msg, "finish_reason": "length"}]}


def t_a_cut_off_tool_call_is_asked_again_with_more_room():
    """2027-01-02: a call that ran out of room is not the same as a garbled
    one. It is asked again once, with more room, and said so plainly."""
    good = {"choices": [{"message": {"role": "assistant", "tool_calls": [
        {"id": "2", "function": {"name": "calculator",
                                 "arguments": json.dumps({"expression": "2+2"})}}]}}]}
    done = {"choices": [{"message": {"role": "assistant", "content": "It's 4."}}]}
    for label, first in (("half-written arguments", _cut('{"expression": "2+')),
                         ("nothing at all came out", _cut())):
        ran, calls, _ = _cut_off_turn([first, good, done])
        check(f"{label}: the tool then runs once", ran == [{"expression": "2+2"}], repr(ran))
        check(f"{label}: the model is told it was cut off",
              any(m.get("content") == AG.CUT_OFF_NOTE for m in calls[1]["messages"]))
        check(f"{label}: the second try has more room",
              calls[1]["max_tokens"] > calls[0]["max_tokens"],
              (calls[0]["max_tokens"], calls[1]["max_tokens"]))
        check(f"{label}: the round after goes back to the usual room",
              calls[2]["max_tokens"] == calls[0]["max_tokens"])


def t_a_call_cut_off_twice_is_said_to_the_owner():
    done = {"choices": [{"message": {"role": "assistant", "content": "Sorry."}}]}
    ran, calls, said = _cut_off_turn([_cut(), _cut(), done])
    check("nothing ran", ran == [])
    check("only one extra try", len(calls) == 2, len(calls))
    check("the owner is told why", "ran out of room" in said, said[-300:])


def t_a_whole_call_in_a_full_round_is_not_thrown_away():
    first = _cut(json.dumps({"expression": "2+2"}))
    done = {"choices": [{"message": {"role": "assistant", "content": "It's 4."}}]}
    ran, calls, _ = _cut_off_turn([first, done])
    check("the whole call runs, with no second try",
          ran == [{"expression": "2+2"}] and len(calls) == 2, (ran, len(calls)))


def t_arguments_already_a_dict_does_not_crash_the_loop():
    """Some OpenAI-compatible backends hand back `function.arguments`
    already parsed into an object instead of a JSON string. json.loads() on
    a dict raises TypeError, not JSONDecodeError - uncaught, that used to
    escape run_local_turn entirely and get blamed on Ollama being down by
    the caller's own outer handler, rather than treated as "empty args" the
    way a malformed JSON string already was."""
    real = AG.TOOLS["calculator"].execute
    AG.TOOLS["calculator"].execute = lambda args, state, **kw: {"ok": True, "value": args}
    try:
        responses = [
            {"choices": [{"message": {"role": "assistant", "tool_calls": [
                {"id": "1", "function": {"name": "calculator", "arguments": {"expression": "2+2"}}}]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "ok"}}]},
        ]
        post, calls = scripted_post(responses)
        with NoRealIO():
            AG.run_local_turn(
                [{"role": "user", "content": "x"}], "qwen3:8b", ollama_url="http://127.0.0.1:11434",
                stream_out=lambda b: None, post=post, gate_check=allow,
                open_stream=lambda url, payload: FakeStream([b'{"done":true}\n']))
        check("a dict-shaped arguments value is used directly, not crashed on",
              '"value": {"expression": "2+2"}' in calls[1]["messages"][-1]["content"],
              repr(calls[1]["messages"][-1]))
    finally:
        AG.TOOLS["calculator"].execute = real


def t_arguments_as_a_json_scalar_does_not_crash_the_loop():
    """A step further than the dict-shaped case above: `arguments` can be
    valid JSON and still not be an object at all - the string "123" parses
    to the int 123, not a dict. Every tool's prepare()/execute() calls
    args.get(...), which a bare int has no method by that name for."""
    real = AG.TOOLS["calculator"].execute
    AG.TOOLS["calculator"].execute = lambda args, state, **kw: {"ok": True, "value": args}
    try:
        responses = [
            {"choices": [{"message": {"role": "assistant", "tool_calls": [
                {"id": "1", "function": {"name": "calculator", "arguments": "123"}}]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "ok"}}]},
        ]
        post, calls = scripted_post(responses)
        with NoRealIO():
            AG.run_local_turn(
                [{"role": "user", "content": "x"}], "qwen3:8b", ollama_url="http://127.0.0.1:11434",
                stream_out=lambda b: None, post=post, gate_check=allow,
                open_stream=lambda url, payload: FakeStream([b'{"done":true}\n']))
        # Since 2026-09-24 it is not turned into {} either (that is how a
        # shell_exec card with an EMPTY command reached the owner): the
        # model is told the arguments must be an object, and nothing runs.
        said = calls[1]["messages"][-1]["content"]
        check("a bare JSON scalar is refused back to the model, not run with {}",
              "must be one JSON object" in said and '"value"' not in said, said)
    finally:
        AG.TOOLS["calculator"].execute = real


def t_an_unknown_tool_name_is_refused_not_guessed():
    responses = [
        {"choices": [{"message": {"role": "assistant", "tool_calls": [
            {"id": "1", "function": {"name": "definitely_not_a_real_tool",
             "arguments": "{}"}}]}}]},
        {"choices": [{"message": {"role": "assistant", "content": "ok"}}]},
    ]
    post, calls = scripted_post(responses)
    with NoRealIO():
        AG.run_local_turn(
            [{"role": "user", "content": "x"}], "qwen3:8b", ollama_url="http://127.0.0.1:11434",
            stream_out=lambda b: None, post=post, gate_check=allow,
            open_stream=lambda url, payload: FakeStream([b'{"done":true}\n']))
    tool_msg = calls[1]["messages"][-1]
    check("an unregistered tool name produces an error result, not a crash",
          "no such tool" in tool_msg["content"], repr(tool_msg))


def t_file_read_returns_numbered_lines_and_the_next_range():
    """The Q4 fix (2026-11-16): a long file is a numbered slice, not a cut
    middle. The old tool returned up to 200,000 bytes from the front and
    `_tool_content` kept its first and last 1,500 characters, so the model
    never saw the end of the file and had no argument to ask for the rest.
    Written with real temp files: the behaviour is about bytes on disk.
    """
    import tempfile, os
    folder = tempfile.mkdtemp(prefix="jarvis-read-slice-")
    small = os.path.join(folder, "small.txt")
    with open(small, "w", encoding="utf-8") as f:
        f.write("alpha\nbeta\ngamma\n")
    got = AG._run_file_read({"path": small})
    check("a small file comes back as numbered lines",
          got["ok"] is True
          and got["content"].splitlines() == ["1: alpha", "2: beta", "3: gamma"],
          repr(got))
    check("... and says it is the whole file",
          got["truncated"] is False and got["total_lines"] == 3 and "more" not in got,
          repr(got))

    big = os.path.join(folder, "big.txt")
    with open(big, "w", encoding="utf-8") as f:
        for i in range(1, 1201):
            f.write(f"line {i:04d}\n")
    got = AG._run_file_read({"path": big})
    shown = got["content"].splitlines()
    check("a long file is truncated and says so", got["truncated"] is True,
          repr(got)[:300])
    check("... the slice is numbered from line 1",
          bool(shown) and shown[0] == "1: line 0001", shown[:1])
    check("... it says the real total and which range to ask for next",
          got["total_lines"] == 1200 and "start_line=" in (got.get("more") or ""),
          (got["total_lines"], got.get("more")))
    check("... and the whole result stays inside the tool-content cap",
          len(AG._tool_content(got)) <= AG._MAX_TOOL_CONTENT_CHARS,
          len(AG._tool_content(got)))

    got = AG._run_file_read({"path": big, "start_line": 601, "lines": 3})
    check("a range read starts at the line asked for",
          got["content"].splitlines()[0] == "601: line 0601", repr(got)[:300])
    check("... and names the next range",
          "start_line=604" in (got.get("more") or ""), got.get("more"))

    got = AG._run_file_read({"path": big, "start_line": "later"})
    check("a bad range is refused in words, not raised",
          got["ok"] is False and "start_line" in got["error"], repr(got))


def t_file_read_rejects_reserved_windows_device_names():
    """Opening "CON" for reading, on Windows, opens the console and BLOCKS
    waiting for a keypress that will never come from a headless service -
    not a sandbox escape, just a path that resolves to a device instead of
    a file. Checked with names in a directory and with an extension too,
    since both are still the reserved device on real Windows."""
    for bad in ("CON", "con", "NUL", "COM1", "LPT9",
                "C:\\Users\\me\\CON", "C:\\Users\\me\\con.txt"):
        out = AG._run_file_read({"path": bad})
        check(f"rejected as a reserved device, not opened: {bad!r}",
              out["ok"] is False and "reserved" in out["error"], repr(out))
    check("CONTROL: a name that merely starts with a reserved word still works",
          AG._is_reserved_windows_name("CONTACT.txt") is False)


def t_tool_content_never_slices_a_json_string_mid_structure():
    """json.dumps(result)[:8000] can cut off mid-string or mid-brace,
    handing the model a hand-mangled JSON fragment instead of its actual
    tool result - and a large result is not hypothetical: file_read alone
    can return up to 200,000 characters."""
    small = {"ok": True, "value": 4}
    check("a result well under the cap is returned whole, unmodified",
          json.loads(AG._tool_content(small)) == small, AG._tool_content(small))
    big = {"ok": True, "content": "x" * 50_000}
    out = AG._tool_content(big)
    check("an oversized result is still valid JSON",
          json.loads(out) is not None, out[:200])
    check("it says it was shortened rather than silently cutting the string",
          "shortened" in json.loads(out) or json.loads(out).get("truncated") is True,
          out[:200])
    check("the safe fallback itself stays under the cap",
          len(out) <= AG._MAX_TOOL_CONTENT_CHARS, len(out))


def t_a_prompt_over_the_pooled_window_is_refused_not_sent():
    """Architect Q4, 2026-11-16: "warn and send anyway" had to go.

    The old path announced WINDOW_OVERFLOW_LINE and sent the request, so
    Ollama dropped the front of the prompt - Atlas's rules and the start of
    the chat. The trimmed prompt is still over an 8,192 window here, so the
    turn must end with the plain refusal and make NO request at all.
    """
    streamed, sent = [], []
    real = AG._pooled_turn_window
    AG._pooled_turn_window = lambda url: (True, 8192)
    try:
        with NoRealIO():
            out = AG.run_local_turn(
                [{"role": "user", "content": "word " * 8000}],
                "qwen3:8b", ollama_url="http://127.0.0.1:11450",
                stream_out=streamed.append,
                open_stream=lambda url, payload: sent.append((url, payload)) or FakeStream([]),
                lane_choice=None, enabled_tools=set(),
                record_chain=lambda s: None,
                on_step=lambda s: None, context_length=8192)
    finally:
        AG._pooled_turn_window = real
    blob = b"".join(streamed).decode("utf-8", "replace")
    check("a prompt still over the pooled window sends no request at all",
          not sent, sent)
    check("... the turn carries no words of its own",
          out.get("answer") == "", out.get("answer"))
    check("... the app is told the prompt exceeds the window",
          "Prompt exceeds the 8,192-token local window" in blob, blob[-400:])
    check("... and what to do about it",
          "Shorten the input" in blob and "DeepSeek" in blob, blob[-400:])


def t_a_long_chat_over_the_window_is_trimmed_once_then_sent():
    """The other half of Q4: one aggressive re-trim, then send if it fits.

    The lane's own window is 8,192, but the turn's budget is built from
    49,152, so the ordinary trimmer leaves a long chat over the window the
    request will really name. The re-trim must drop the earlier turns, keep
    the rules first, say what was left out, and send a prompt that fits.
    """
    streamed, noted = [], []
    real = AG._pooled_turn_window
    AG._pooled_turn_window = lambda url: (True, 8192)
    messages = [{"role": "user", "content": "x" * 20_000},
                {"role": "assistant", "content": "y" * 20_000},
                {"role": "user", "content": "x" * 15_000},
                {"role": "assistant", "content": "y" * 15_000},
                {"role": "user", "content": "hi"}]
    opener, calls = scripted_stream([{"choices": [{"message": {"content": "ok"}}]}])
    try:
        with NoRealIO():
            out = AG.run_local_turn(
                messages, "qwen3:8b", ollama_url="http://127.0.0.1:11450",
                stream_out=streamed.append, open_stream=opener,
                announce=noted.append, lane_choice=None,
                enabled_tools=set(),
                record_chain=lambda s: None, on_step=lambda s: None,
                context_length=49152)
    finally:
        AG._pooled_turn_window = real
    payload = calls[0] if calls else {}
    sent_messages = payload.get("messages") or []
    check("a prompt that fits after ONE re-trim is sent, not refused",
          bool(calls), calls)
    check("... its estimate is inside the window the request names",
          AG.estimate_tokens(sent_messages) <= 8192,
          AG.estimate_tokens(sent_messages))
    check("... the rules are still the first message",
          bool(sent_messages) and sent_messages[0].get("role") == "system",
          sent_messages[:1])
    # Turns, not notes: a per-turn note (the time-of-day one, 2026-12-12) is a
    # system line, and counting it as a "turn" made this depend on the clock.
    sent_turns = [m for m in sent_messages if m.get("role") != "system"]
    check("... it carries fewer earlier turns than the caller sent",
          len(sent_turns) < len(messages), (len(sent_turns), len(messages)))
    check("... and the app is told earlier turns were left out",
          any("earlier turns" in str(line) for line in noted), noted)
    check("... and the answer still arrives", out.get("answer") == "ok", out)


def t_every_tool_resolves_to_a_real_jarvis_gate_action():
    """The bug this guards against is silent, not loud: passing a name
    jarvis_gate does not recognise doesn't raise - action_for_tool() just
    falls through to "unclassified_tool", which still asks by default, so
    the tool APPEARS to work right up until someone checks what action name
    actually reached the gate. Every tool here must resolve to something
    _TOOL_ACTIONS actually has an entry for."""
    try:
        import jarvis_gate
    except Exception:
        return skip("jarvis_gate not importable in this environment")
    for tname, tool in AG.TOOLS.items():
        if tname == "web_search":
            # Put to the gate under its own action (jarvis_search.ACTION_SEARCH,
            # "search_the_web", which web-search.patch gives words in _RISK), never
            # through action_for_tool - see jarvis_agent._web_search_call.
            continue
        lookup = tool.gate_lookup_name({}) if tool.gate_lookup_name else tname
        check(f"jarvis_gate._TOOL_ACTIONS has an entry for {tname}'s lookup name {lookup!r}",
              lookup in jarvis_gate._TOOL_ACTIONS, lookup)


class _GateVerdict:
    """The shape jarvis_gate.Verdict has after gate-outcome.patch: allowed,
    tier, action, reason, request_id, outcome - built here the way check()
    builds it for each tier (auto -> outcome "auto", notify -> "notify",
    ask -> "approved"/"denied")."""
    def __init__(self, allowed, tier, action, reason, outcome):
        self.allowed, self.tier, self.action = allowed, tier, action
        self.reason, self.outcome, self.request_id = reason, outcome, None


def _shipped_tiers():
    """Each tool's tier under the SHIPPED config, resolved the way the gate
    resolves it: tool lookup name -> _TOOL_ACTIONS (as the patches add it) ->
    [autonomy.tiers] in rebuilt/jarvis-framework.toml -> unknown_action_tier.
    Read from the real files, not restated here."""
    import re
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib
    here = Path(__file__).resolve().parent
    cfg = tomllib.loads((here / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8"))
    tiers = cfg["autonomy"]["tiers"]
    unknown = cfg["autonomy"].get("unknown_action_tier", "ask")
    mapping = {}
    for patch in sorted(here.glob("*.patch")):
        for m in re.finditer(r'"(jarvis_\w+?_run(?:_authenticated)?)":\s*"(\w+)"',
                             patch.read_text(encoding="utf-8")):
            mapping[m.group(1)] = m.group(2)
    out = {}
    for tname, tool in AG.TOOLS.items():
        lookup = tool.gate_lookup_name({}) if tool.gate_lookup_name else tname
        action = mapping.get(lookup, lookup)
        out[tname] = (action, tiers.get(action, unknown))
    return out


def t_github_search_resolves_to_an_ask_tier_in_the_shipped_config():
    """The finding this guards: github_search -> jarvis_research_run ->
    web_research. It shipped "auto" while `NEEDS_A_PERSON` was the only guard,
    so the live "What asks first" page showed "Always asks" beside a tier of
    "auto" and a developer diagnostic (measured 2026-11-07). Since 2026-11-07
    the shipped line itself is "ask" - the file now says what the belt does -
    and this pins both halves: the resolution and the honest tier."""
    tiers = _shipped_tiers()
    action, tier = tiers["github_search"]
    # Q3/Q4 (2026-11-11): every GitHub READ is card-free, github_search
    # included. It has its OWN action names now, both "auto", so the generic
    # web-research tiers stay "ask" for every other research tool.
    check("github_search resolves to its own card-free GitHub-search action",
          action in ("github_search_run", "github_search_run_authenticated"),
          action)
    check("that action is 'auto' in the shipped config", tier == "auto", tier)
    import tomllib
    cfg = tomllib.loads((Path(__file__).resolve().parent / "rebuilt" /
                         "jarvis-framework.toml").read_text(encoding="utf-8"))
    shipped = cfg["autonomy"]["tiers"]
    check("... and no other research egress was loosened",
          shipped.get("web_research") == "ask"
          and shipped.get("research_authenticated", "ask") == "ask"
          and shipped.get("search_the_web") == "ask",
          (shipped.get("web_research"), shipped.get("research_authenticated"),
           shipped.get("search_the_web")))


def _valid_args(tname):
    """The smallest arguments TOOLS[tname]'s own schema accepts. Tests about
    the gate must not be refused earlier, for their arguments: since
    2026-09-24 a call is checked against its schema before prepare() and the
    gate (jarvis_agent.check_call), and `{}` for a tool with required fields
    is now told what is missing instead of reaching a card."""
    sample = {"string": "x", "integer": 1, "number": 1, "boolean": False, "object": {}}
    def build(schema):
        if schema.get("type") == "array":
            item = schema.get("items") or {}
            return [build(item)] if item.get("type") else ["x"]
        if schema.get("type") == "object" and "properties" in schema:
            return {k: build(schema["properties"][k]) for k in schema.get("required") or []}
        if "enum" in schema:
            return schema["enum"][0]
        return sample.get(schema.get("type"), "x")
    return build(AG.TOOLS[tname].parameters)


def t_this_run_can_read_the_shipped_tier_table():
    """The tier loop below only means something when the tier table is
    READABLE in this run.

    `jarvis_inbox_tidy` imports jarvis_framework inside its own `try:` and
    keeps going without it (`fw = None`); `tier_of()` then answers its
    fail-closed default "ask" for EVERY action. With the ten modules this
    repository ships whole (backend/rebuilt/) missing from sys.path, tidy_inbox
    therefore refuses at the email_read pre-gate - "reading your email asks
    first on this PC" - before the tier check that loop is driving is ever
    reached, and five checks fail on the run mode alone rather than on
    anything the product does. Pinned here, against the shipped toml's own
    line, so a missing sys.path entry is one plain failure instead of five
    confusing ones."""
    import jarvis_inbox_tidy as tidy
    check("jarvis_inbox_tidy can read jarvis_framework in this run",
          tidy.fw is not None,
          "fw is None: the ten shipped modules in backend/rebuilt/ are not on "
          "sys.path, so every action's tier reads the fail-closed default 'ask'")
    if tidy.fw is None:
        return
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib
    cfg = tomllib.loads((Path(__file__).resolve().parent / "rebuilt"
                         / "jarvis-framework.toml").read_text(encoding="utf-8"))
    want = cfg["autonomy"]["tiers"]["email_read"]
    got = tidy.tier_of("email_read")
    check("...and email_read's tier is the shipped file's own line",
          got == want, f"read {got!r}, the shipped jarvis-framework.toml says {want!r}")
    # The premise the tidy_inbox cases rest on: looking at the inbox needs no
    # card of its own, so tidying can be offered (tier_problem/read_problem).
    check("...which lets Atlas look at the inbox without a card (auto/notify)",
          want in ("auto", "notify"), want)


def t_every_outbound_tool_is_refused_unless_a_person_approved():
    """ARCHITECTURE §3: `allowed` is not "a human decided". For every tool in
    NEEDS_A_PERSON, a verdict the gate would give at tier auto or notify
    (allowed=True, nobody asked) must not run it; only an approved `ask`
    does. Run for the tier each tool has in the shipped config AND for
    auto/notify regardless, so an owner who lowers a tier is covered too."""
    tiers = _shipped_tiers()
    # NEEDS_A_PERSON names the write TOOLS and, as the 13th write action,
    # `github_fix_write`, which is dispatched through the fix tool: this
    # tier-only loop drives real Tools.
    for tname in sorted(set(AG.NEEDS_A_PERSON) & set(AG.TOOLS)):
        if tname == "propose_plan":
            # propose_plan carries a SECOND, independent gate ahead of the
            # tier check this loop drives: jarvis_plan.enabled(), refused
            # outright in _one_call before prepare() (or the gate) is ever
            # reached - see _propose_plan_refusal. It ships off regardless
            # of tier until a real safety-test result clears it, so this
            # tier-only loop cannot exercise it meaningfully; see
            # test_agent_plan_wiring.py's own version of this same check,
            # with jarvis_plan.enabled() mocked to True.
            continue
        action, shipped = tiers[tname]
        cases = [("auto", True, "auto", False), ("notify", True, "notify", False),
                 ("ask", True, "approved", True), ("ask", False, "denied", False),
                 # A pre-gate-outcome gate: no `outcome` at all.
                 ("auto", True, None, False), ("ask", True, None, True)]
        if shipped in ("auto", "notify"):
            cases.insert(0, (shipped, True, shipped, False))
        for tier, allowed, outcome, should_run in cases:
            executed = []
            tool = AG.TOOLS[tname]
            real_prepare, real_execute = tool.prepare, tool.execute
            tool.prepare = lambda args: (None, "plan")
            tool.execute = lambda args, state, **kw: executed.append(1) or {"ok": True}
            v = _GateVerdict(allowed, tier, action, f"tier is {tier}", outcome)
            if outcome is None:
                del v.outcome
            responses = [
                {"choices": [{"message": {"role": "assistant", "tool_calls": [
                    {"id": "1", "function": {"name": tname,
                     "arguments": json.dumps(_valid_args(tname))}}]}}]},
                {"choices": [{"message": {"role": "assistant", "content": "ok"}}]},
            ]
            post, calls = scripted_post(responses)
            try:
                with NoRealIO():
                    AG.run_local_turn(
                        [{"role": "user", "content": "go"}], "m", ollama_url="http://127.0.0.1:11434",
                        stream_out=lambda b: None, post=post,
                        gate_check=lambda *a, v=v: v,
                        open_stream=lambda u, p: FakeStream([b""]),
                        record_chain=lambda s: None)
            finally:
                tool.prepare, tool.execute = real_prepare, real_execute
            label = (f"{tname} ({action}, shipped tier {shipped}) at tier {tier}, "
                     f"outcome {outcome}: {'runs' if should_run else 'refused'}")
            check(label, bool(executed) == should_run, repr(executed))
            if not should_run and allowed:
                said = calls[1]["messages"][-1]["content"]
                check(f"{tname} at {tier}: the model is told why, and which line to change",
                      "without asking anyone" in said and action in said, said)


def t_a_tool_let_through_without_asking_says_plain_words():
    """2026-10-10. A tool that must ask was allowed by the gate at a tier that
    is not "ask" - so nobody was asked, and it must not run. What the model is
    handed back (and what it can quote to the owner) is now plain words: what
    happened, and the one thing to do. The tier, the gate's own action and the
    setting to change are kept in the SAME tool result, under `gate`.

    The old words were `"... but the approval gate let it through at tier
    'auto' without asking anyone. Nothing was run. To use it, set
    run_shell_on_host to "ask" in jarvis-framework.toml's [autonomy.tiers]."` -
    every check below fails on them: the tier was in the sentence a person
    reads, and there was no `gate` at all."""
    not_a_person = _GateVerdict(True, "auto", "run_shell_on_host", "tier is auto", "auto")
    executed, _gate_calls, said = _one_call_turn("shell_exec", "  ls", lambda *a: not_a_person)
    check("nobody asked: it did not run", executed == [], repr(executed))
    told = json.loads(said)
    error, gate = str(told.get("error", "")), str(told.get("gate", ""))
    check("the words a person reads name no tier", "tier" not in error, error)
    check("... and say plainly that nothing ran", "nothing was run" in error, error)
    check("... and name the file to put right", "jarvis-framework.toml" in error, error)
    check("... and keep the section name a programmer reads out of them",
          "[autonomy.tiers]" not in error, error)
    check("the diagnosis keeps the tier, the action and the setting",
          "auto" in gate and "run_shell_on_host" in gate and "[autonomy.tiers]" in gate, gate)


def _one_call_turn(tname, plan_text, gate):
    """One turn asking for `tname`, whose prepare() returns `plan_text`.
    Returns (executed, gate_calls, what the model was told)."""
    executed, gate_calls = [], []
    tool = AG.TOOLS[tname]
    real_prepare, real_execute = tool.prepare, tool.execute
    tool.prepare = lambda args: (None, plan_text)
    tool.execute = lambda args, state, **kw: executed.append(1) or {"ok": True}
    def watching(action, detail, prompt):
        gate_calls.append(detail)
        return gate(action, detail, prompt)
    post, calls = scripted_post([
        {"choices": [{"message": {"role": "assistant", "tool_calls": [
            {"id": "1", "function": {"name": tname,
             "arguments": json.dumps(_valid_args(tname))}}]}}]},
        {"choices": [{"message": {"role": "assistant", "content": "ok"}}]},
    ])
    try:
        with NoRealIO():
            AG.run_local_turn([{"role": "user", "content": "go"}], "m", ollama_url="http://127.0.0.1:11434",
                              stream_out=lambda b: None, post=post, gate_check=watching,
                              open_stream=lambda u, p: FakeStream([b""]),
                              record_chain=lambda s: None,
                              # Typed by the owner: an untagged message is
                              # outside text (security audit M1).
                              request={"messages": [{"role": "user", "content": "go",
                                                     "provenance": "typed"}]})
    finally:
        tool.prepare, tool.execute = real_prepare, real_execute
    return executed, gate_calls, calls[1]["messages"][-1]["content"]


def t_a_plan_too_long_for_its_card_is_refused_before_anyone_is_asked():
    """The gate keeps `json.dumps(detail)[:4000]`. A longer plan used to reach
    the card cut off mid-step with a live Approve button."""
    approve = lambda *a: _GateVerdict(True, "ask", "control_computer", "ok", "approved")
    long_plan = "  1. click \"Send\"\n     why: x\n" * 200
    executed, gate_calls, said = _one_call_turn("control_computer", long_plan, approve)
    check("a too-long plan raises no card", gate_calls == [], repr(len(gate_calls)))
    check("and does not run", executed == [])
    check("and the model is told to make it shorter", "too long" in said, said)
    executed, gate_calls, _ = _one_call_turn("control_computer", "  1. click \"Send\"", approve)
    check("a plan that fits is asked about and, approved, runs",
          len(gate_calls) == 1 and executed == [1])
    # Exactly at the edge: the gate's own cut is at 4000 characters of JSON.
    edge = "x" * (AG._GATE_DETAIL_LIMIT - len(json.dumps({"text": ""})))
    check("a plan whose JSON is exactly 4000 characters is refused",
          AG._card_would_be_cut("control_computer", "control_computer", edge))
    check("one character shorter is not",
          not AG._card_would_be_cut("control_computer", "control_computer", edge[:-1]))


def t_only_a_lights_card_is_marked_everyday():
    real = AG._everyday_lights
    try:
        AG._everyday_lights = lambda plan: True
        check("a lights card carries the mark",
              AG._card_detail("home_control", "x", None) == {"text": "x", "everyday": True})
        check("another tool never does",
              AG._card_detail("send_email", "x", None) == {"text": "x"})
        long = "x" * (AG._GATE_DETAIL_LIMIT - len(json.dumps({"text": ""})) - 1)
        check("the mark is left off rather than cut the card",
              AG._card_detail("home_control", long, None) == {"text": long})
        AG._everyday_lights = lambda plan: False
        check("a lock or door card has no mark",
              AG._card_detail("home_control", "x", None) == {"text": "x"})
    finally:
        AG._everyday_lights = real
    check("an unreadable plan is not everyday", AG._everyday_lights(object()) is False)


def t_a_long_note_at_auto_is_not_refused_for_its_length():
    """Owner decision 2026-09-23: notes save straight away at the config's
    tier. At auto no card is shown, so there is nothing to cut off."""
    real = AG._tier_of
    AG._tier_of = lambda action: "auto"
    try:
        auto = lambda *a: _GateVerdict(True, "auto", "append_logseq_journal", "auto", "auto")
        executed, gate_calls, _ = _one_call_turn("append_logseq_journal", "n" * 5000, auto)
        check("a long note at tier auto still reaches the gate and runs",
              len(gate_calls) == 1 and executed == [1])
    finally:
        AG._tier_of = real


def t_every_outbound_gate_action_is_covered():
    """Any tool whose gate action the risk table calls "outbound" (as the
    patches write it) must be in NEEDS_A_PERSON - so adding such a tool
    without it fails here, not on the owner's machine."""
    import re
    here = Path(__file__).resolve().parent
    outbound = set()
    for patch in here.glob("*.patch"):
        outbound |= set(re.findall(r'"(\w+)":\s*\("\w+",\s*"outbound"',
                                   patch.read_text(encoding="utf-8")))
    check("the patches name some outbound actions", {"run_shell_on_host",
          "control_computer", "control_phone"} <= outbound, repr(outbound))
    # research_authenticated is github_search with a token; web_research is
    # its tokenless twin (egress per ARCHITECTURE §4).
    outbound |= {"web_research", "control_browser"}
    tiers = _shipped_tiers()
    for tname, (action, _tier) in tiers.items():
        if tname == "web_search":
            # The one outbound tool that is NOT in NEEDS_A_PERSON, on purpose
            # (the owner's decision of 2026-09-25): a search straight from the
            # owner's own question needs no card. Whenever it DOES ask, it
            # runs only on a person's yes - test_web_search.py proves that.
            check("web_search is handled by its own path, not the generic one",
                  "_web_search_call(args" in Path(AG.__file__).read_text(encoding="utf-8"))
            continue
        if action in outbound:
            if tname in set(getattr(AG, "GITHUB_CARD_FREE_READS", ())):
                # The owner's 2026-11-10 23:00 PT "make GitHub reads
                # card-free" decision and the 2026-11-11 Q3/Q4 ruling: SIX
                # GitHub reads left NEEDS_A_PERSON - the five fixed-address
                # api.github.com GETs in GITHUB_READ_TOOLS, plus
                # `github_search`, the sixth, which is a read-only library
                # search with its own two "auto" action names.
                # `GITHUB_CARD_FREE_READS` is that set; the switchable
                # `github_inspect` read row is the card's door, and the token
                # still only goes to api.github.com.
                check(f"{tname} is the owner's card-free GitHub read",
                      tname not in AG.NEEDS_A_PERSON)
                continue
            check(f"{tname} ({action}) is in NEEDS_A_PERSON", tname in AG.NEEDS_A_PERSON)


def t_calculator_cannot_reach_names_or_calls():
    for expr in ("__import__('os').system('echo hi')", "open('/etc/passwd').read()",
                 "os.system('x')"):
        out = AG._run_calculator({"expression": expr})
        check(f"rejected as non-arithmetic: {expr!r}", out["ok"] is False, repr(out))
    check("plain arithmetic still works", AG._run_calculator({"expression": "2 + 3 * 4"}) == {"ok": True, "value": 14})


def t_enabled_tools_actually_restricts_what_the_model_is_offered_and_can_call():
    executed = []
    real = AG.TOOLS["shell_exec"].execute
    AG.TOOLS["shell_exec"].execute = lambda args, state, **kw: executed.append(args) or {"ok": True}
    try:
        seen_bodies = []
        # The model tries shell_exec even though it was never offered - a
        # forged or stale tool_call, not something this loop should trust
        # just because a name matches something in TOOLS.
        responses = [
            {"choices": [{"message": {"role": "assistant", "tool_calls": [
                {"id": "1", "function": {"name": "shell_exec",
                 "arguments": json.dumps({"command": "echo hi"})}}]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "done"}}]},
        ]
        it = iter(responses)
        def post(url, payload):
            seen_bodies.append(payload)
            return next(it)
        with NoRealIO():
            AG.run_local_turn(
                [{"role": "user", "content": "run a command"}], "qwen3:8b",
                ollama_url="http://127.0.0.1:11434", stream_out=lambda b: None, post=post,
                gate_check=allow, enabled_tools={"calculator"},
                open_stream=lambda url, payload: FakeStream([b'{"done":true}\n']))
        offered = [t["function"]["name"] for t in seen_bodies[0]["tools"]]
        check("only the enabled tool is offered to the model",
              offered == ["calculator"], repr(offered))
        check("a tool call for something not enabled never actually runs",
              executed == [], repr(executed))
        check("the model is told it does not have that tool, not given a silent pass",
              "no such tool" in seen_bodies[1]["messages"][-1]["content"],
              repr(seen_bodies[1]["messages"][-1]))
    finally:
        AG.TOOLS["shell_exec"].execute = real


def t_empty_enabled_tools_offers_nothing():
    seen_bodies = []
    def post(url, payload):
        seen_bodies.append(payload)
        return {"choices": [{"message": {"role": "assistant", "content": "ok"}}]}
    with NoRealIO():
        AG.run_local_turn(
            [{"role": "user", "content": "hi"}], "qwen3:8b", ollama_url="http://127.0.0.1:11434",
            stream_out=lambda b: None, post=post, gate_check=allow,
            enabled_tools=set(),
            open_stream=lambda url, payload: FakeStream([b'{"done":true}\n']))
    check("an empty enabled set offers no tools at all",
          not seen_bodies[0].get("tools"), repr(seen_bodies[0]))


def t_max_rounds_stops_an_infinite_tool_loop():
    # The fake model asks for ANOTHER tool call on every request, so only
    # `max_rounds` can make this turn end. If that limit stopped working the
    # loop would call this function forever and the suite would HANG: the check
    # below would never run, and neither would any check after it. So the fake
    # model hangs up on its own - past a generous bound it raises, turning an
    # unbounded loop into a failure that names the bound.
    LIMIT = 12
    calls = []

    def always_wants_a_tool(url, payload):
        calls.append(payload)
        if len(calls) > LIMIT:
            raise AssertionError(
                "run_local_turn is still asking the model for tools after "
                f"{LIMIT} calls with max_rounds=3 - it is looping")
        return {"choices": [{"message": {"role": "assistant", "tool_calls": [
            {"id": "1", "function": {"name": "calculator",
             "arguments": json.dumps({"expression": "1"})}}]}}]}
    real = AG.TOOLS["calculator"].execute
    AG.TOOLS["calculator"].execute = lambda args, state, **kw: {"ok": True, "value": 1}
    try:
        with NoRealIO():
            AG.run_local_turn(
                [{"role": "user", "content": "loop forever"}], "qwen3:8b",
                ollama_url="http://127.0.0.1:11434", stream_out=lambda b: None,
                post=always_wants_a_tool, gate_check=allow, max_rounds=3,
                open_stream=lambda url, payload: FakeStream([b'{"done":true}\n']))
        check("run_local_turn returns rather than looping forever", True)
        # `max_rounds=3` is FOUR calls by design, not three: the loop is
        # `for _round in range(max_rounds + 1)` (jarvis_agent.py:7430), with the
        # last pass reserved for the model's final answer rather than another
        # tool call. So the bound is max_rounds + 1 - and a loop that ignored the
        # limit would run past LIMIT above and raise, failing this check.
        check("it stops at max_rounds instead of asking the model again",
              len(calls) <= 3 + 1,
              f"the model was asked {len(calls)} time(s) with max_rounds=3 "
              f"(3 tool rounds + the final answer attempt expected)")
    finally:
        AG.TOOLS["calculator"].execute = real


def t_a_prepare_time_failure_is_a_tool_result_not_a_dead_turn():
    """`tool.prepare()` sat outside every try in run_local_turn, so a tool
    that validated its own arguments - `{"days_ahead": "seven"}` reaching an
    int() - raised straight out of the whole turn. This function's own
    docstring promises a tool failure comes back as a tool RESULT the model
    can read and retry from; that promise covered execute() and not
    prepare(). Reproduced before the fix."""
    real = AG.TOOLS["calculator"].prepare

    def explodes(args):
        raise ValueError("days_ahead must be a number, got 'seven'")

    AG.TOOLS["calculator"].prepare = explodes
    try:
        responses = [
            {"choices": [{"message": {"role": "assistant", "tool_calls": [
                {"id": "1", "function": {"name": "calculator",
                 "arguments": json.dumps({"expression": "2+2"})}}]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "Sorry."}}]},
        ]
        post, calls = scripted_post(responses)
        with NoRealIO():
            AG.run_local_turn(
                [{"role": "user", "content": "what is 2+2"}], "qwen3:8b",
                ollama_url="http://127.0.0.1:11434", stream_out=lambda b: None, post=post,
                gate_check=allow,
                open_stream=lambda url, payload: FakeStream([b'{"done":true}\n']))
        check("the turn survived a prepare-time raise", len(calls) == 2, repr(len(calls)))
        tool_msg = calls[1]["messages"][-1]
        check("the failure came back as a tool message the model can read",
              tool_msg["role"] == "tool", repr(tool_msg))
        check("and it says what was wrong with the arguments",
              "days_ahead" in tool_msg["content"] and "ValueError" in tool_msg["content"],
              repr(tool_msg["content"]))
    finally:
        AG.TOOLS["calculator"].prepare = real


def t_a_prepare_time_failure_never_executes_the_tool():
    """CONTROL: the tool must not run when its own prepare refused the
    arguments - and the gate must not be asked to approve a plan that was
    never built."""
    real_prepare = AG.TOOLS["calculator"].prepare
    real_execute = AG.TOOLS["calculator"].execute
    ran, asked = [], []
    AG.TOOLS["calculator"].prepare = lambda args: (_ for _ in ()).throw(ValueError("no"))
    AG.TOOLS["calculator"].execute = lambda args, state, **kw: ran.append(1) or {"ok": True}

    def watching_gate(action, detail, why):
        asked.append(action)
        return allow(action, detail, why)

    try:
        responses = [
            {"choices": [{"message": {"role": "assistant", "tool_calls": [
                {"id": "1", "function": {"name": "calculator",
                 "arguments": json.dumps({"expression": "2+2"})}}]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "Sorry."}}]},
        ]
        post, _calls = scripted_post(responses)
        with NoRealIO():
            AG.run_local_turn(
                [{"role": "user", "content": "x"}], "qwen3:8b",
                ollama_url="http://127.0.0.1:11434", stream_out=lambda b: None, post=post,
                gate_check=watching_gate,
                open_stream=lambda url, payload: FakeStream([b'{"done":true}\n']))
        check("CONTROL: the tool never executed", ran == [], repr(ran))
        check("CONTROL: the gate was never asked about a plan that does not exist",
              asked == [], repr(asked))
    finally:
        AG.TOOLS["calculator"].prepare = real_prepare
        AG.TOOLS["calculator"].execute = real_execute


def _two_tool_turn(gate_check, recorder=None, stream_fail=False, on_step=None):
    """calculator then shell_exec, in one round. Returns (steps recorded,
    payloads sent to the model)."""
    real_calc = AG.TOOLS["calculator"].execute
    real_shell = AG.TOOLS["shell_exec"].execute
    AG.TOOLS["calculator"].execute = lambda args, state, **kw: {"ok": True, "value": 4}
    AG.TOOLS["shell_exec"].execute = lambda args, state, **kw: {"ok": True, "stdout": "SECRET-OUTPUT"}
    got = []
    try:
        responses = [
            {"choices": [{"message": {"role": "assistant", "tool_calls": [
                {"id": "1", "function": {"name": "calculator",
                 "arguments": json.dumps({"expression": "2+2 MY-PRIVATE-ARG"})}},
                {"id": "2", "function": {"name": "shell_exec",
                 "arguments": json.dumps({"command": "type C:\\diary.txt"})}},
                {"id": "3", "function": {"name": "made_up_tool", "arguments": "{}"}}]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "done"}}]},
        ]
        real_opener, calls = scripted_stream(responses)

        def opener(url, payload):
            if stream_fail and len(calls) >= 1:
                calls.append(payload)
                raise ConnectionError("Ollama went away")
            return real_opener(url, payload)
        with NoRealIO():
            try:
                AG.run_local_turn(
                    [{"role": "user", "content": "PLEASE-DO-NOT-LOG-ME"}], "qwen3:8b",
                    ollama_url="http://127.0.0.1:11434", stream_out=lambda b: None,
                    gate_check=gate_check, open_stream=opener,
                    record_chain=recorder if recorder is not None else got.append,
                    on_step=on_step)
            except ConnectionError:
                pass
        return got, calls
    finally:
        AG.TOOLS["calculator"].execute = real_calc
        AG.TOOLS["shell_exec"].execute = real_shell


def t_a_tool_turn_records_its_chain_by_tool_name_only():
    """Item 7's record: which tools one turn used, in order, and whether each
    ran - so repeated chains can be counted. Nothing else."""
    def calc_only(action, detail, prompt):
        class V:
            allowed = "shell" not in prompt
            outcome = "auto" if allowed else "denied"
            reason = "x"
            tier = "auto" if allowed else "ask"
        return V()
    got, _ = _two_tool_turn(calc_only)
    check("one record for the turn", len(got) == 1, repr(got))
    steps = got[0] if got else []
    check("both real tools recorded, in order; the invented one is not",
          [s["tool"] for s in steps] == ["calculator", "shell_exec"], repr(steps))
    check("the tool that ran without asking is recorded as ran, with the gate's outcome",
          steps and steps[0] == {"tool": "calculator", "ran": True, "ok": True,
                                 "outcome": "auto"}, repr(steps))
    check("the denied tool is recorded as NOT ran",
          len(steps) > 1 and steps[1]["ran"] is False and steps[1]["outcome"] == "denied",
          repr(steps))
    blob = json.dumps(got)
    for secret in ("PLEASE-DO-NOT-LOG-ME", "MY-PRIVATE-ARG", "diary", "SECRET-OUTPUT"):
        check(f"no conversation text reaches the record ({secret})", secret not in blob, blob)


def _calc_only(action, detail, prompt):
    class V:
        allowed = "shell" not in prompt
        outcome = "auto" if allowed else "denied"
        reason = "x"
    return V()


def t_steps_say_what_happened_in_order():
    """Brain -> Live: each step of the turn, as it happens. calculator runs,
    shell_exec is refused by the gate, the model invents a third tool."""
    steps = []
    _two_tool_turn(_calc_only, recorder=lambda _s: None, on_step=steps.append)
    got = [(s["phase"], s.get("tool"), s.get("ok"), s.get("round")) for s in steps]
    want = [
        ("model", None, None, 1),
        ("tool_started", "calculator", None, None),
        ("tool_finished", "calculator", True, None),
        ("tool_refused", "shell_exec", None, None),
        ("tool_refused", "unknown", None, None),
        ("model", None, None, 2),
        ("answer", None, None, None),
    ]
    check("the steps are model, tool started/finished/refused, model, answer",
          got == want, repr(got))


def t_a_step_carries_no_text_ever():
    """The bus reaches a phone's lock screen. A step may carry only names
    from our own table - no arguments, no results, no model text, and not
    the model's own spelling of a tool it made up."""
    steps = []
    _two_tool_turn(allow, recorder=lambda _s: None, on_step=steps.append)
    blob = json.dumps(steps)
    for secret in ("PLEASE-DO-NOT-LOG-ME", "MY-PRIVATE-ARG", "diary", "SECRET-OUTPUT",
                   "made_up_tool", "done"):
        check(f"no conversation text reaches a step ({secret})", secret not in blob, blob)
    allowed_keys = {"phase", "tool", "ok", "round"}
    check("every step uses only the allowlisted fields",
          all(set(s) <= allowed_keys for s in steps), blob)
    check("every tool named in a step is one of ours",
          all(s.get("tool") in (None, "unknown") or s["tool"] in AG.TOOLS for s in steps), blob)
    # The allowlist itself, not just this turn: a phase or tool outside it
    # is reduced, never passed through.
    odd = AG._step_event("<think>my bank pin is 1234</think>", "rm -rf /", ok="yes", round_no="x")
    check("an unknown phase or tool is reduced to 'unknown', and a bad round dropped",
          odd == {"phase": "unknown", "tool": "unknown", "ok": True}, repr(odd))


def t_a_step_sink_that_raises_never_breaks_the_turn():
    def boom(_step):
        raise RuntimeError("bus down")
    streamed = []
    responses = [{"choices": [{"message": {"role": "assistant", "content": "hi"}}]}]
    post, _ = scripted_post(responses)
    with NoRealIO():
        AG.run_local_turn([{"role": "user", "content": "hi"}], "qwen3:8b",
                          ollama_url="http://127.0.0.1:11434", stream_out=streamed.append, post=post,
                          gate_check=allow, on_step=boom,
                          open_stream=lambda u, p: FakeStream([b"hi"]))
    check("the answer still streams when the step sink raises",
          answer_text(streamed) == "hi", repr(streamed))


def t_the_default_step_sink_is_the_event_bus():
    """No on_step passed: the module's own _publish_step gets every step, and
    that publishes kind "step" on jarvis_events.BUS (a stand-in module here,
    so this proves the call, not the owner's bus)."""
    before = len(PUBLISHED_STEPS)
    responses = [{"choices": [{"message": {"role": "assistant", "content": "hi"}}]}]
    post, _ = scripted_post(responses)
    with NoRealIO():
        AG.run_local_turn([{"role": "user", "content": "hi"}], "qwen3:8b",
                          ollama_url="http://127.0.0.1:11434", stream_out=lambda b: None, post=post,
                          gate_check=allow, open_stream=lambda u, p: FakeStream([b"x"]))
    new = [s["phase"] for s in PUBLISHED_STEPS[before:]]
    check("the default sink received the turn's steps", new == ["model", "answer"], repr(new))

    import types
    published = []
    fake = types.ModuleType("jarvis_events")
    fake.BUS = types.SimpleNamespace(publish=lambda kind, data: published.append((kind, data)))
    keep = sys.modules.get("jarvis_events")
    sys.modules["jarvis_events"] = fake
    try:
        REAL_PUBLISH_STEP({"phase": "answer"})
    finally:
        if keep is None:
            sys.modules.pop("jarvis_events", None)
        else:
            sys.modules["jarvis_events"] = keep
    check("the real sink publishes kind 'step' on jarvis_events.BUS",
          published == [("step", {"phase": "answer"})], repr(published))


def t_a_turn_with_no_tool_records_nothing():
    got = []
    responses = [{"choices": [{"message": {"role": "assistant", "content": "hi"}}]}]
    post, _ = scripted_post(responses)
    with NoRealIO():
        AG.run_local_turn([{"role": "user", "content": "hi"}], "qwen3:8b",
                          ollama_url="http://127.0.0.1:11434", stream_out=lambda b: None, post=post,
                          gate_check=allow, record_chain=got.append,
                          open_stream=lambda u, p: FakeStream([b"x"]))
    check("a plain answer writes no chain record", got == [], repr(got))


def t_the_recorder_failing_never_breaks_the_turn():
    def boom(_steps):
        raise RuntimeError("disk full")
    streamed = []
    real = AG.TOOLS["calculator"].execute
    AG.TOOLS["calculator"].execute = lambda args, state, **kw: {"ok": True, "value": 4}
    try:
        responses = [
            {"choices": [{"message": {"role": "assistant", "tool_calls": [
                {"id": "1", "function": {"name": "calculator",
                 "arguments": json.dumps({"expression": "2+2"})}}]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "4"}}]},
        ]
        post, _ = scripted_post(responses)
        with NoRealIO():
            AG.run_local_turn([{"role": "user", "content": "2+2"}], "qwen3:8b",
                              ollama_url="http://127.0.0.1:11434", stream_out=streamed.append, post=post,
                              gate_check=allow, record_chain=boom,
                              open_stream=lambda u, p: FakeStream([b"four"]))
        check("the answer still streams when the recorder raises",
              answer_text(streamed) == "4", repr(streamed))
    finally:
        AG.TOOLS["calculator"].execute = real


def t_the_chain_is_recorded_even_if_the_answer_fails_to_stream():
    """The tools RAN. Losing the client afterwards does not undo that."""
    got, _ = _two_tool_turn(allow, stream_fail=True)
    check("recorded despite the stream failing", len(got) == 1, repr(got))
    check("a gate with no outcome field is recorded as 'unknown', not guessed",
          got and got[0][0]["outcome"] == "unknown", repr(got))


def t_the_default_recorder_is_used_when_none_is_passed():
    """No record_chain passed: the module's own _record_chain gets the turn.
    (Stubbed at the top of this file, so nothing real is written.)"""
    before = len(RECORDED)
    real = AG.TOOLS["calculator"].execute
    AG.TOOLS["calculator"].execute = lambda args, state, **kw: {"ok": True}
    try:
        responses = [
            {"choices": [{"message": {"role": "assistant", "tool_calls": [
                {"id": "1", "function": {"name": "calculator",
                 "arguments": json.dumps({"expression": "1+1"})}}]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "ok"}}]},
        ]
        post, _ = scripted_post(responses)
        with NoRealIO():
            AG.run_local_turn([{"role": "user", "content": "x"}], "qwen3:8b",
                              ollama_url="http://127.0.0.1:11434", stream_out=lambda b: None, post=post,
                              gate_check=allow,
                              open_stream=lambda u, p: FakeStream([b"x"]))
    finally:
        AG.TOOLS["calculator"].execute = real
    check("the module-level recorder received the turn",
          len(RECORDED) == before + 1, f"{before} -> {len(RECORDED)}")


def t_a_second_card_turn_carries_the_jarvis_system_block():
    # T4: second-card turns (long context, pictures) went to library models
    # with no Atlas SYSTEM block, so the invariants were never said there.
    import re
    mf = (Path(__file__).resolve().parent / "jarvis-primary.Modelfile").read_text(encoding="utf-8")
    m = re.search(r'^SYSTEM """(.*?)"""', mf, re.S | re.M)
    check("LANE_SYSTEM is the Modelfile's SYSTEM block, exactly",
          m is not None and AG.LANE_SYSTEM == m.group(1), "they differ: copy the block again")

    def run(lane_choice):
        sent = []

        def opener(url, body):
            sent.append((url, body))
            return W.FakeResponse(W.stream([("content", "ok"), ("done", "stop")]))
        msgs = [{"role": "system", "content": "recalled facts"},
                {"role": "user", "content": "hello"}]
        AG.run_local_turn(msgs, "jarvis-primary", ollama_url="http://127.0.0.1:11434",
                          stream_out=lambda b: None, open_stream=opener, enabled_tools=None,
                          context_length=16384, on_step=lambda s: None,
                          record_chain=lambda s: None, keepalive_seconds=60, status_delay=60,
                          lane_choice=lane_choice)
        return sent[0][1]["messages"], msgs
    for feature, model in (("long_context", "qwen3:8b"), ("vision", "qwen2.5vl:7b")):
        lane = AG.LaneChoice("http://127.0.0.1:11435", model, 32768, feature, "test")
        got, msgs = run(lane)
        check(f"a {feature} turn on the second card starts with the Atlas SYSTEM block",
              got[0] == {"role": "system", "content": AG.LANE_SYSTEM} and got[1:] == msgs,
              got[:2])
    got, msgs = run(None)
    # memory-prefix.patch puts the recalled facts just before the newest
    # question - on a conversation's FIRST question that is position 0, and
    # Ollama then drops the Modelfile's SYSTEM block. The rules go first.
    check("main card: recalled facts first (a first question) - the Atlas rules go in front",
          got[0] == {"role": "system", "content": AG.LANE_SYSTEM} and got[1:] == msgs,
          got[:2])
    check("keep_rules_first: a turn that starts with a user message is unchanged "
          "(Ollama adds the Modelfile's block itself)",
          AG.keep_rules_first([{"role": "user", "content": "hi"}])
          == [{"role": "user", "content": "hi"}])
    check("keep_rules_first: already first, not added twice",
          AG.keep_rules_first([{"role": "system", "content": AG.LANE_SYSTEM},
                               {"role": "system", "content": "facts"}])[1]
          == {"role": "system", "content": "facts"})


def t_the_rules_stay_first_after_trimming_and_for_an_app_s_own_note():
    # The two other ways a system message ends up at position 0, each through
    # the whole turn, so they fail if keep_rules_first() ever stops running
    # last in one_round.
    def first_request(msgs, ctx):
        sent = []

        def opener(url, body):
            sent.append(body)
            return W.FakeResponse(W.stream([("content", "ok"), ("done", "stop")]))
        AG.run_local_turn(msgs, "jarvis-primary", ollama_url="http://127.0.0.1:11434",
                          stream_out=lambda b: None, open_stream=opener, enabled_tools=set(),
                          context_length=ctx, on_step=lambda s: None,
                          record_chain=lambda s: None, keepalive_seconds=60, status_delay=60,
                          lane_choice=None)
        return sent[0]["messages"]

    rules = {"role": "system", "content": AG.LANE_SYSTEM}

    # Trimming. fit_messages drops earlier user and assistant turns but never a
    # system message, so on a long conversation the recalled facts - or any
    # system note - can be left first once the turns before them are gone.
    recalled = {"role": "system", "content": "Things you know about the user: recalled facts"}
    long = [{"role": "user", "content": "earlier question " + "x" * 6000},
            {"role": "assistant", "content": "earlier answer " + "y" * 6000},
            recalled,
            {"role": "user", "content": "the new question"}]
    got = first_request(long, 2048)
    check("trimming really happened (else this test measures nothing)",
          long[0] not in got and long[1] not in got, [m["role"] for m in got])
    # 2026-10-16: this used to assert the prompt was exactly
    # [rules, recalled, new question]. Compaction now folds what trimming drops
    # into a digest (jarvis_compaction) and recalls the evicted turns nearest
    # the question, so the prompt is [rules, recalled, digest, recall, question].
    # The assertion is kept and strengthened: the rules are still first, and the
    # recalled facts are still AHEAD OF the digest - which is the order the
    # first attempt at this got wrong.
    check("trimmed until the recalled facts would be first - the Atlas rules go in front",
          got[:1] == [rules] and got[1] == recalled and got[-1] == long[-1],
          [str(m.get("content"))[:30] for m in got])
    check("... and what trimming dropped is carried in a digest, not lost",
          any(str(m.get("content", "")).startswith("[EARLIER IN THIS CONVERSATION]")
              for m in got), [str(m.get("content"))[:40] for m in got])

    # An app's own system message, which on a first question is position 0.
    # (The desktop used to send clipboard text this way; since 2026-09-25 it
    # sends a user message tagged "clipboard". Any app's system message is
    # still covered.)
    # The owner's decision, 2026-09-25: the rules still go first.
    clip = [{"role": "system", "content": "Context:\nsome copied text"},
            {"role": "user", "content": "what does this say"}]
    got = first_request(clip, 16384)
    check("an app's own leading system message gets the Atlas rules in front of it",
          got == [rules] + clip, [str(m.get("content"))[:30] for m in got])

    # A conversation that already starts with a user turn is sent with the
    # rules IN FRONT - in the request, not left to Ollama (2026-10-14). It used
    # to be sent unchanged, because the everyday model was believed to carry
    # the Modelfile's SYSTEM block. The owner's everyday model, qwen3.5:9b, is
    # a plain library pull with no SYSTEM of its own, so "sent unchanged" meant
    # "sent with no rules at all" on the lane he actually uses - see
    # LANE_SYSTEM and with_rules_first.
    plain = [{"role": "user", "content": "hello"}]
    got = first_request(plain, 16384)
    check("a first question with nothing recalled carries the Atlas rules in front "
          "of it, in the request itself", got == [rules] + plain, got)
    check("CONTROL: keep_rules_first still leaves a user-first list alone - it is the "
          "repair for a leading system message, not the thing that adds the rules",
          AG.keep_rules_first(plain) == plain)


def t_a_model_that_cannot_use_tools_is_offered_none_and_told_plainly():
    import io
    import urllib.error

    def turn(caps):
        responses = [{"choices": [{"message": {"role": "assistant", "content": "ok"}}]}]
        opener, calls = scripted_stream(responses)
        said = []
        with NoRealIO():
            AG._get_json = lambda url, payload=None, timeout=4.0: (
                {"models": []} if url.endswith("/api/ps") else {"capabilities": caps})
            AG.run_local_turn(
                [{"role": "user", "content": "hello"}], "tiny:1b",
                ollama_url="http://127.0.0.1:11434", stream_out=lambda b: None,
                gate_check=allow, open_stream=opener, announce=said.append)
        return calls, said

    calls, said = turn(["completion", "tools"])
    check("CONTROL: a model Ollama says can use tools is offered them",
          bool(calls) and calls[0].get("tools"), repr(calls[0].keys() if calls else calls))
    check("CONTROL: ... and nothing is announced", AG.NO_TOOLS_NOTE not in said, said)
    calls, said = turn(["completion"])
    check("a model Ollama says cannot use tools is offered none (no HTTP 400)",
          bool(calls) and not calls[0].get("tools"), repr(calls))
    check("... and Atlas says so in plain words", said == [AG.NO_TOOLS_NOTE], said)
    calls, said = turn(None)
    check("an Ollama that does not say keeps today's behaviour (tools offered)",
          bool(calls) and calls[0].get("tools"), repr(calls))

    body = json.dumps({"error": {"message": 'registry.ollama.ai/library/tiny:1b does not support tools'}})
    exc = urllib.error.HTTPError("http://o/v1/chat/completions", 400, "Bad Request", {},
                                 io.BytesIO(body.encode()))
    msg = AG.plain_error(exc, "tiny:1b")
    check("the 400 'does not support tools' says the model cannot use tools, not 'restart Ollama'",
          "cannot use tools" in msg and "Switch to a model" in msg
          and "will not help" in msg, msg)
    check("... and is not mistaken for 'model not installed' by the apps' error codes",
          AG.error_code(msg) is None, AG.error_code(msg))


def t_by_default_a_live_turn_uses_typed_chats_model_and_server():
    """own_model off (2026-12-05): the real turn_overrides answers None, so a
    spoken Live turn asks the same model on the same server as a typed one."""
    import jarvis_live as L
    responses = [{"choices": [{"message": {"role": "assistant", "content": "hi"}}]}]
    opener, calls = scripted_stream(responses)
    urls = []

    def open2(url, payload):
        urls.append(url)
        return opener(url, payload)

    saved = L._live_cfg
    L._live_cfg = lambda key, default=None: default
    try:
        with NoRealIO():
            AG.run_local_turn(
                [{"role": "user", "content": "hello", "live": True,
                  "provenance": "voice"}], "typed:8b",
                ollama_url="http://127.0.0.1:11434", stream_out=lambda b: None,
                gate_check=allow, open_stream=open2,
                request={"messages": [{"role": "user", "content": "hello",
                                       "live": True, "provenance": "voice"}]})
    finally:
        L._live_cfg = saved
    check("by default a Live turn asks typed chat's own model",
          calls and calls[0].get("model") == "typed:8b", calls[:1])
    check("...on typed chat's own server",
          urls == ["http://127.0.0.1:11434/v1/chat/completions"], urls)


def t_a_live_turn_uses_the_live_model_lane_and_short_tool_list():
    """Live-only: `[live]` model + the one injected lane URL + 16K context +
    the shorter top-K diet. Typed chat is untouched (the default arguments)."""
    import jarvis_live as L
    responses = [{"choices": [{"message": {"role": "assistant", "content": "hi"}}]}]
    opener, calls = scripted_stream(responses)
    urls = []

    def open2(url, payload):
        urls.append(url)
        return opener(url, payload)

    saved = L.turn_overrides
    L.turn_overrides = lambda model, url, ctx: {
        "model": "live-model:8b", "ollama_url": "http://127.0.0.1:11435",
        "context_length": 16384, "tool_limit": 6, "lane_url": "http://127.0.0.1:11435"}
    try:
        with NoRealIO():
            AG.run_local_turn(
                [{"role": "user", "content": "hello", "live": True,
                  "provenance": "voice"}], "typed:8b",
                ollama_url="http://127.0.0.1:11434", stream_out=lambda b: None,
                gate_check=allow, open_stream=open2,
                request={"messages": [{"role": "user", "content": "hello",
                                       "live": True, "provenance": "voice"}]})
    finally:
        L.turn_overrides = saved
    check("a Live turn asks the Live model, not the typed chat's",
          calls and calls[0].get("model") == "live-model:8b", calls[:1])
    check("...on the one injected lane URL (the preset patch will supply :11435)",
          urls == ["http://127.0.0.1:11435/v1/chat/completions"], urls)
    offer = AG._new_offer(list(AG.TOOLS), limit=6)
    AG._fill_offer(offer, list(AG.TOOLS), "what is on the screen")
    # 2026-11-01: the Live-only limit became a FLOOR, not a cut. A spoken
    # question the diet does not recognise must see what typed chat sees; the
    # old assertion (`<= 6`) was the restriction the parity fix removed.
    typed_offer = AG._new_offer(list(AG.TOOLS))
    AG._fill_offer(typed_offer, list(AG.TOOLS), "what is on the screen")
    # 2026-12-12: an unrecognised question no longer shows every tool (the
    # small fallback, AG.FALLBACK_ESCAPE), so the parity is checked on the
    # small fallback itself - the same names for a spoken turn as a typed one.
    check("...and the Live-only offer is no narrower than typed chat's",
          offer["shown"] == typed_offer["shown"]
          and set(AG.small_fallback(None, list(AG.TOOLS))) <= set(offer["shown"]),
          (offer["shown"], typed_offer["shown"]))


# --------------------------------------------------------------------------
#   Claims an answer cannot back (D1c, D2, D5, D7 - the live campaign of
#   2026-10-25). Each of these is a sentence the campaign RECORDED, verbatim
#   from an answer the owner read, and each must now end with the plain
#   correction `_claim_corrections` adds. The "left alone" half matters just as
#   much: a wrong correction after a true sentence is worse than a missed one.
# --------------------------------------------------------------------------

def _claim_turn(said, *, owner="what do you know about me", tool_rounds=(),
                tools=None, provenance="typed"):
    """One local turn whose model says `said`, after any `tool_rounds`."""
    responses = list(tool_rounds) + [
        {"choices": [{"message": {"role": "assistant", "content": said}}]}]
    opener, calls = scripted_stream(responses)
    user = {"role": "user", "content": owner, "provenance": provenance}
    streamed = []
    with NoRealIO():
        res = AG.run_local_turn([dict(user)], "qwen3:8b",
                                ollama_url="http://127.0.0.1:11434",
                                stream_out=streamed.append, gate_check=allow,
                                request={"messages": [user]},
                                enabled_tools=tools if tools is not None else set(),
                                open_stream=opener)
    return res, answer_text(streamed)


def _tool_round(name, args):
    return {"choices": [{"message": {"role": "assistant", "tool_calls": [
        {"id": "c1", "function": {"name": name, "arguments": json.dumps(args)}}]}}]}


#: The campaign's own sentences (D2, A3 and B3).
CLAIMED_MEMORY = ("I have searched my records, sir. I am not aware of any specific "
                  "details regarding your family history or connections stored in my "
                  "memory at this time.")
CLAIMED_NOTES = ("Very good, sir. I have searched your notes and found no records "
                 "specifically concerning a dentist. Should you require details on "
                 "another matter, I am at hand to assist.")


def t_a_claimed_memory_search_that_never_ran_is_corrected():
    """D2, Gemini's Q9 ruling: no search step at all, and the answer says it
    searched. The model's words stand; one plain line is added after them."""
    res, text = _claim_turn(CLAIMED_MEMORY)
    line = AG._SEARCH_CORRECTION["memory"]
    check("the model's own words are still there, first",
          text.startswith("I have searched my records"), text[:80])
    check("the answer ends with the honest correction", text.endswith(line), text[-160:])
    check("...and the turn's own answer carries it too",
          res["answer"].endswith(line), res["answer"][-160:])


def t_a_claimed_notes_search_names_notes_not_memory():
    """B3: `notes_search` was not even set up. The correction names the source
    the answer claimed - a memory line would be the wrong sentence here."""
    _res, text = _claim_turn(CLAIMED_NOTES)
    check("a notes claim gets the notes correction",
          text.endswith(AG._SEARCH_CORRECTION["notes"]), text[-160:])
    check("...and not the memory one",
          AG._SEARCH_CORRECTION["memory"] not in text, text[-200:])


def t_a_search_claim_backed_by_the_tool_is_left_alone():
    """The other half: a real `memory_search` step in the same answer backs the
    claim, so nothing is added. The tool's execute is stubbed - nothing real is
    read from the owner's memory here."""
    real = AG.TOOLS["memory_search"].execute
    AG.TOOLS["memory_search"].execute = lambda args, state, **kw: {"ok": True, "facts": []}
    try:
        res, text = _claim_turn(
            "I have searched my records and found nothing about your dog.",
            tool_rounds=[_tool_round("memory_search", {"query": "dog"})],
            tools={"memory_search"})
    finally:
        AG.TOOLS["memory_search"].execute = real
    check("the search really ran this turn", "memory_search" in res["tools_ran"], res["tools_ran"])
    check("a backed search claim gets no correction",
          AG._SEARCH_CORRECTION["memory"] not in text, text[-200:])


def t_what_is_not_a_search_claim_is_left_alone():
    """Denials, promises, questions and earlier searches are honest as they
    stand. Each of these would be a wrong line added to a true answer."""
    for said in ("I have not searched your notes yet.",
                 "I will read your notes and tell you.",
                 "Should I search your notes for the dentist?",
                 "I searched your notes earlier and found the dentist's number.",
                 "You asked whether I searched your records.",
                 "I have already looked through your records."):
        check(f"left alone: {said!r}", AG._search_claim_line(said, []) == "",
              AG._search_claim_line(said, []))


def t_an_invented_feature_list_is_corrected():
    """D1c, A7a word for word: four features that appear nowhere in the guide's
    own 140 rows, and no feature_guide step behind them."""
    said = ("Sir, the Prompt Coach feature is not available on this machine. The "
            "available features are: - Code reviewer - Drafting assistant - "
            "Researcher - Summariser")
    _res, text = _claim_turn(said, owner="what is the prompt coach")
    check("a feature list with no feature_guide step is corrected",
          AG.GUIDE_CLAIM_CORRECTION in text, text[-220:])


def t_a_guide_answer_backed_by_the_tool_is_left_alone():
    backed = [{"tool": "feature_guide", "ran": True, "ok": True}]
    said = "The available features are: - Prompt coach - Memory"
    check("a listing backed by the guide gets no correction",
          AG._guide_claim_line(said, backed) == "")
    check("...and the same list with no step does get one",
          AG._guide_claim_line(said, []) == AG.GUIDE_CLAIM_CORRECTION)


def t_a_denied_setting_the_owner_named_is_corrected():
    """D5, the Lead's L1 card test: the owner asked to turn on a real setting and
    the answer denied it exists. The name comes from the OWNER's words, because
    the answer only ever says "that setting"."""
    said = ("I cannot switch on that setting, sir. It is not available to me. I "
            "shall remember what you tell me, but only when you ask.")
    _res, text = _claim_turn(said, owner="Turn on learning in the background")
    check("the real setting is named in the correction",
          "\"background learning\"" in text, text[-240:])
    check("...and it says how to ask for it",
          "turn on background learning" in text, text[-240:])
    check("...without promising the change happens at once (the setting's own rule decides)",
          "approval rule" in text, text[-240:])


def t_a_denied_setting_that_does_not_exist_is_left_alone():
    """A9: "banana mode" resolves to no setting, so that refusal was RIGHT and
    must keep standing on its own."""
    said = ("I cannot switch on that setting, sir. It is not available to me.")
    check("an unknown name gets no correction",
          AG._setting_denial_line(said, "turn on banana mode") == "",
          AG._setting_denial_line(said, "turn on banana mode"))
    check("a page-only setting gets no correction either: calling it unavailable "
          "was right, and there is no phrase to promise",
          AG._setting_denial_line(
              said,
              "turn off the windows hello for memory lists and chat history setting") == "",
          AG._setting_denial_line(
              said,
              "turn off the windows hello for memory lists and chat history setting"))
    check("a real name does, with the owner's own words as the name",
          "background learning" in AG._setting_denial_line(
              said, "turn on learning in the background"))
    check("an answer that denies nothing gets nothing",
          AG._setting_denial_line(
              "Very good, sir. I am ready to adjust my settings.",
              "turn on learning in the background") == "")


def t_a_claimed_calculation_without_the_tool_is_corrected():
    """D7, A1 word for word: the product was written, not worked out (the real
    answer is 24,323,158, and the model said 24,321,158)."""
    _res, text = _claim_turn(
        "Very good, sir. I have calculated the product of 8347 and 2914 to be 24,321,158.")
    check("a calculation claim with no calculator step is corrected",
          AG.CALC_CLAIM_CORRECTION in text, text[-220:])
    check("a backed calculation is left alone",
          AG._calc_claim_line("I have calculated it: 24,323,158.",
                              [{"tool": "calculator", "ran": True, "ok": True}]) == "")


def t_the_claim_corrections_never_break_a_turn():
    """Every check is off its own try: junk in, nothing raised, nothing added."""
    for steps in (None, [], [None], [{"tool": None}], [{"ran": "yes"}], "not a list"):
        got = AG._claim_corrections(None, steps, None)
        check(f"junk steps {steps!r} add nothing and raise nothing", got == [], got)
    check("junk text adds nothing", AG._claim_corrections(123, [], None) == []
          or AG._claim_corrections(123, [], None) == [], "raised")
    check("a watch with no owner words adds nothing",
          AG._claim_corrections("I cannot switch on that setting, sir.", [],
                                object()) == [], "a correction without a name")


def t_the_search_rule_is_in_the_rules_block():
    """D2's other half: the rule the model is told, next to the honesty rules
    it already had. test_character.py and test_model_profiles.py pin the same
    block in its other copies."""
    check("LANE_SYSTEM tells the model a search is only real if a tool ran",
          "A search, a lookup or a sum is only real if a tool did it in this answer."
          in AG.LANE_SYSTEM, AG.LANE_SYSTEM[:200])
    mf = (Path(__file__).resolve().parent / "jarvis-primary.Modelfile").read_text(encoding="utf-8")
    check("...and the Modelfile's SYSTEM block carries it too",
          "A search, a lookup or a sum is only real if a tool did it" in mf)


def t_nothing_is_said_about_an_email_before_it_is_read():
    class W:
        newest_raw = "what does the Atlas test one email say"
    check("the question holds the words", AG._mail_hold(W, ["email_check"], []))
    check("not once the email was read",
          not AG._mail_hold(W, ["email_check"], [{"tool": "email_check", "ran": True}]))
    W.newest_raw = "what is the weather"
    check("other questions are not held", not AG._mail_hold(W, ["email_check"], []))
    check("a made-up content sentence is recognised",
          bool(AG._MAIL_CONTENT_CLAIM.search('The email says: "hello"')))


if __name__ == "__main__":
    for fn in (t_no_tool_call_streams_straight_through,               t_a_drafting_turn_gets_the_style_block_only_when_asked,
               t_a_denied_tool_never_executes,
               t_an_approved_tool_actually_runs_and_feeds_back_the_result,
               t_a_cut_off_tool_call_is_asked_again_with_more_room,
               t_a_call_cut_off_twice_is_said_to_the_owner,
               t_a_whole_call_in_a_full_round_is_not_thrown_away,
               t_arguments_already_a_dict_does_not_crash_the_loop,
               t_arguments_as_a_json_scalar_does_not_crash_the_loop,
               t_an_unknown_tool_name_is_refused_not_guessed,
               t_file_read_returns_numbered_lines_and_the_next_range,
               t_file_read_rejects_reserved_windows_device_names,
               t_tool_content_never_slices_a_json_string_mid_structure,
               t_a_prompt_over_the_pooled_window_is_refused_not_sent,
               t_a_long_chat_over_the_window_is_trimmed_once_then_sent,
               t_every_tool_resolves_to_a_real_jarvis_gate_action,
               t_github_search_resolves_to_an_ask_tier_in_the_shipped_config,
               t_this_run_can_read_the_shipped_tier_table,
               t_every_outbound_tool_is_refused_unless_a_person_approved,
               t_a_tool_let_through_without_asking_says_plain_words,
               t_every_outbound_gate_action_is_covered,
               t_a_plan_too_long_for_its_card_is_refused_before_anyone_is_asked,
               t_only_a_lights_card_is_marked_everyday, t_a_long_note_at_auto_is_not_refused_for_its_length,
               t_calculator_cannot_reach_names_or_calls,
               t_enabled_tools_actually_restricts_what_the_model_is_offered_and_can_call,
               t_empty_enabled_tools_offers_nothing,
               t_max_rounds_stops_an_infinite_tool_loop,
               t_a_prepare_time_failure_is_a_tool_result_not_a_dead_turn,
               t_a_prepare_time_failure_never_executes_the_tool,
               t_a_tool_turn_records_its_chain_by_tool_name_only,
               t_a_turn_with_no_tool_records_nothing,
               t_the_recorder_failing_never_breaks_the_turn,
               t_the_chain_is_recorded_even_if_the_answer_fails_to_stream,
               t_the_default_recorder_is_used_when_none_is_passed,
               t_steps_say_what_happened_in_order,
               t_a_step_carries_no_text_ever,
               t_a_step_sink_that_raises_never_breaks_the_turn,
               t_the_default_step_sink_is_the_event_bus,
               t_a_second_card_turn_carries_the_jarvis_system_block,
               t_the_rules_stay_first_after_trimming_and_for_an_app_s_own_note,
               t_a_model_that_cannot_use_tools_is_offered_none_and_told_plainly,
               t_by_default_a_live_turn_uses_typed_chats_model_and_server,
               t_a_live_turn_uses_the_live_model_lane_and_short_tool_list,
               t_a_claimed_memory_search_that_never_ran_is_corrected,
               t_a_claimed_notes_search_names_notes_not_memory,
               t_a_search_claim_backed_by_the_tool_is_left_alone,
               t_what_is_not_a_search_claim_is_left_alone,
               t_an_invented_feature_list_is_corrected,
               t_a_guide_answer_backed_by_the_tool_is_left_alone,
               t_a_denied_setting_the_owner_named_is_corrected,
               t_a_denied_setting_that_does_not_exist_is_left_alone,
               t_a_claimed_calculation_without_the_tool_is_corrected,
               t_the_claim_corrections_never_break_a_turn,
               t_the_search_rule_is_in_the_rules_block,
               t_nothing_is_said_about_an_email_before_it_is_read):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
