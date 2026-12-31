"""How fast each answer was, and the speed check on a model switch - numbers only.

    python3 test_speed_record.py

No pytest, no Ollama, no network: a socket opened by anything under test is a
failure. Streams are canned bytes in the three shapes /api/chat relays, split
at awkward places, and the clock is a fake one the test moves by hand.

What matters most, and is checked from more than one side: NO WORDS OF THE
CONVERSATION REACH THE FILE. A stream full of a distinctive secret sentence is
timed, and then the file is searched for every word of it.

Four parts:
  1. jarvis_speed.py's answer timing (item 11).
  2. jarvis_speed.py's model-switch speed check (item 12).
  3. speed-record.patch's context against what earlier patches wrote - git.
  4. The patched jarvis_hud.py - only where it exists (the owner's PC).
"""
import ast
import json
import re
import socket
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import BACKEND, missing, explain  # noqa: E402

# jarvis_speed.py is OURS - it ships in this repository. This folder first
# for it, so a stale copy in the backend folder cannot shadow it.
sys.path.insert(0, str(HERE))
# On a real install (JARVIS_BACKEND set), the backend's own copy must be
# there and be this one - see _where.require_shipped.
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_speed.py")
import jarvis_speed as S  # noqa: E402
import _skeleton  # noqa: E402

SRC = BACKEND / "jarvis_hud.py"
FAILED, PASSED = [], []
SKIPPED = []
SECRET = "Mario's bank PIN is 4471 and his sister lives on Rua Augusta"


def _leaks(text):
    """The words of SECRET that appear in `text` as WHOLE tokens.

    A plain substring search is flaky here, not weak: a number the speed record
    legitimately writes (a timestamp, a rate) can contain "4471" inside a
    longer number, and being inside another number is not the PIN. Matching
    whole tokens checks the PIN and the name the fixture is built around,
    while never flagging a digit run that merely contains those four digits.
    """
    found = []
    for word in SECRET.replace("'", " ").split():
        if len(word) > 3 and re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", text):
            found.append(word)
    return found


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    """A check this machine cannot run: printed as `skip`, counted on its own,
    never as a pass. (It used to be check("SKIP - ...", True) - a condition of
    the constant True, so it printed as a pass and was counted as one.)"""
    SKIPPED.append(why)
    print(f"skip  {why}")


class NoNetwork:
    """Any socket at all, in this block, is a failure."""

    def __enter__(self):
        self.real = socket.socket.connect

        def boom(*a, **k):
            raise AssertionError("a socket was opened")
        socket.socket.connect = boom
        return self

    def __exit__(self, *a):
        socket.socket.connect = self.real
        return False


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def sse(pieces, usage=None):
    out = []
    for p in pieces:
        out.append("data: " + json.dumps({"choices": [{"delta": {"content": p}}]}) + "\n\n")
    if usage:
        out.append("data: " + json.dumps({"choices": [], "usage": usage}) + "\n\n")
    out.append("data: [DONE]\n\n")
    return "".join(out).encode("utf-8")


def chop(b, n):
    return [b[i:i + n] for i in range(0, len(b), n)]


def tmplog():
    return S.SpeedLog(Path(tempfile.mkdtemp(prefix="jarvis-speed-")) / "speed.jsonl")


def t_timing_an_answer():
    clk = Clock()
    log = tmplog()
    with NoNetwork():
        m = S.Meter("jarvis-primary", clock=clk)
        clk.t += 0.8                                    # prompt being read
        # "Hello there, friend" split mid-word across pieces, and the bytes
        # chopped every 7 so JSON lines arrive in fragments.
        body = sse(["Hel", "lo there,", " fri", "end"])
        chunks = chop(body, 7)
        m.feed(chunks[0])
        clk.t += 0.0
        for c in chunks[1:]:
            m.feed(c)
            clk.t += 0.01
        row = m.finish(log=log, gpu=lambda name: 100, background=False)
    check("a streamed answer is timed", row is not None, f"{row}")
    check("first word is when the first piece arrived, not when asked",
          row["first_word_ms"] >= 800, f"{row.get('first_word_ms')}")
    check("a word split across two pieces counts once", row["words"] == 3,
          f"words={row.get('words')}")
    check("tokens are counted from the stream pieces", row["tokens"] == 4
          and row["token_source"] == "deltas", f"{row}")
    check("and a rate is worked out", isinstance(row.get("tokens_per_s"), float))
    check("the graphics-card share is recorded", row.get("on_gpu_percent") == 100)
    check("it says streaming was on", row["streamed"] is True)
    cur = S.current_answer()
    check("the current answer's speed is held in memory",
          cur is not None and cur.get("tokens_per_s") == row.get("tokens_per_s")
          and cur.get("total_ms") == row.get("total_ms"), f"{cur}")
    check("finishing an answer writes NOTHING to speed.jsonl",
          not log.path.exists() and log.tail() == [], f"{log.tail()}")
    check("finishing twice does not replace the answer or write twice",
          m.finish(log=log, background=False) is None
          and S.current_answer() == cur and not log.path.exists())
    with NoNetwork():
        for _ in range(3):
            mm = S.Meter("jarvis-primary", clock=clk)
            mm.feed(sse(["a b c"]))
            mm.finish(log=log, gpu=lambda name: None, background=False)
    check("three normal answers leave speed.jsonl with no row",
          not log.path.exists() and log.tail() == [], f"{log.tail()}")
    check("... and memory holds only the latest answer, not a list",
          len(S.recent_answers()) == 1
          and S.current_answer() == S.recent_answers()[0], S.recent_answers())


def t_no_words_ever_reach_the_file():
    log = tmplog()
    with NoNetwork():
        m = S.Meter("m", clock=Clock())
        for c in chop(sse([SECRET[i:i + 5] for i in range(0, len(SECRET), 5)]), 11):
            m.feed(c)
        row = m.finish(log=log, background=False)
        cur = S.current_answer()
        # A text field handed in by mistake is dropped from a memory row too.
        cleaned = S._clean({"kind": "answer", "model": "m", "text": SECRET,
                            "question": SECRET, "answer": SECRET, "note": SECRET,
                            "words": 3, "first_word_ms": SECRET})
        # And an automatic answer row cannot be put on disk at all.
        refused = log.append({"kind": "answer", "model": "m", "text": SECRET,
                              "question": SECRET, "answer": SECRET, "note": SECRET,
                              "words": 3, "first_word_ms": SECRET})
        unknown = log.append({"kind": SECRET, "model": "m"})
        bench = log.append({"kind": "bench", "model": "m", "tokens_per_s": 30.0,
                            "text": SECRET, "question": SECRET})
    raw = log.path.read_text(encoding="utf-8")
    leaked = _leaks(raw)
    check("NOT ONE WORD of the answer is in the file, the memory row or the cleaned row",
          not leaked and not _leaks(json.dumps(cur)) and not _leaks(json.dumps(row))
          and not _leaks(json.dumps(cleaned)), f"found {leaked}")
    check("a text field handed in by mistake is dropped",
          "text" not in cleaned and "question" not in cleaned
          and "text" not in raw and "question" not in raw)
    check("an automatic answer row is refused; an unknown kind is refused",
          refused is False and unknown is False, (refused, unknown))
    check("only the explicit bench row is written",
          [r.get("kind") for r in log.tail()] == ["bench"], log.tail())
    check("the model name is the only string that is not a fixed word",
          all(set(r) <= S._NUMBER_FIELDS | S._BOOL_FIELDS | S._NAME_FIELDS
              | set(S._ENUM_FIELDS) for r in log.tail()))


def t_was_the_model_loaded():
    log = tmplog()
    base = "http://127.0.0.1:11434"
    ps = lambda url: {"models": [{"name": "qwen3:8b"}]}
    S._current.meter = None
    asked = []
    rows = []
    check("no answer being timed: nothing is asked",
          S.note_loaded("qwen3:8b", base, get=lambda u: asked.append(u)) is None
          and not asked)
    for model, want in (("qwen3:8b", True), ("other:7b", False)):
        m = S.start("qwen3:8b")
        check(f"{model}: loaded is {want}", S.note_loaded(model, base, get=ps) is want)
        m.feed(b'data: {"choices":[{"delta":{"content":"hi there"}}]}\n')
        rows.append(m.finish(log=log, gpu=lambda _: None, background=False))
    def broken(url):
        raise OSError("down")
    m = S.start("qwen3:8b")
    S.note_loaded("qwen3:8b", base, get=broken)
    m.feed(b'data: {"choices":[{"delta":{"content":"hi there"}}]}\n')
    rows.append(m.finish(log=log, gpu=lambda _: None, background=False))
    check("the rows keep it, and unknown is left out",
          [r.get("model_was_loaded") for r in rows] == [True, False, None]
          and "model_was_loaded" not in rows[2], rows)
    check("... and speed.jsonl keeps none of them", log.tail() == [], log.tail())
    s = S.summary(rows)["qwen3:8b"]
    check("the summary splits first-word time by it",
          s["median_first_word_ms_loaded"] is not None
          and s["median_first_word_ms_not_loaded"] is not None, s)


def t_prompt_reuse_is_recorded():
    """I03 (feasibility audit step 0, 2026-09-26): how much of each prompt
    Ollama reused instead of reading again - numbers only."""
    log = tmplog()
    with NoNetwork():
        # A relayed stream that carries OpenAI's usage chunk (choices empty).
        m = S.Meter("m", clock=Clock())
        for c in chop(sse(["Hi", " there"], usage={
                "prompt_tokens": 900, "completion_tokens": 2,
                "prompt_tokens_details": {"cached_tokens": 850}}), 9):
            m.feed(c)
        row = m.finish(log=log, gpu=lambda n: None, background=False)
    check("a relayed stream's reused prompt tokens are recorded",
          row and row.get("prompt_tokens") == 900 and row.get("cached_tokens") == 850, row)

    # The chat tool loop: start() on the request thread, the loop's own
    # totals through note_prompt(), then the hook's finish().
    with NoNetwork():
        m = S.start("jarvis-primary")
        ok = S.note_prompt(prompt_tokens=4200, cached_tokens=3900,
                           completion_tokens=310, rounds=2)
        m.feed(sse(["Done", "."]))
        row = m.finish(log=log, gpu=lambda n: None, background=False)
    check("note_prompt() reaches the answer being timed on this thread", ok is True)
    check("... and its row has the turn's prompt, reused and request counts",
          row and row.get("prompt_tokens") == 4200 and row.get("cached_tokens") == 3900
          and row.get("prompt_rounds") == 2, row)
    check("... and the model's own completion count, under its own name (R7)",
          row and row.get("completion_tokens") == 310
          and row.get("tokens") == 310 and row.get("token_source") == "usage", row)
    check("... and the current answer in memory has the same fields",
          S.current_answer() and S.current_answer().get("prompt_tokens") == 4200
          and S.current_answer().get("completion_tokens") == 310, S.current_answer())
    check("after finish, nothing is being timed here: note_prompt() keeps nothing",
          S.note_prompt(prompt_tokens=1, cached_tokens=1, completion_tokens=1,
                        rounds=1) is False)
    m2 = S.start("x")
    S.note_prompt(prompt_tokens="a secret sentence", cached_tokens=-4,
                  completion_tokens=-1, rounds=True)
    m2.feed(sse(["ok", "ay"]))
    bad = m2.finish(log=log, gpu=lambda n: None, background=False)
    check("anything but a whole number is dropped, never written",
          bad and "prompt_tokens" not in bad and "cached_tokens" not in bad
          and "completion_tokens" not in bad and "prompt_rounds" not in bad, bad)
    raw = json.dumps(S.current_answer())
    check("no words in the current answer", "secret" not in raw and "there" not in raw)
    check("and speed.jsonl got no answer row", not log.path.exists() and log.tail() == [])


def t_the_tool_loop_asks_for_and_hands_over_prompt_reuse():
    """jarvis_agent asks Ollama for the usage chunk on every streamed round,
    sums the prompt, reused AND completion counts over the turn's rounds,
    returns them, and hands them to the answer being timed on this thread - so
    the speed record and the cloud cost of an answer read ONE number, and an
    answer that carries no count is recorded as unknown rather than as 0 (R7,
    2026-11-16)."""
    require_shipped("jarvis_agent.py")
    import jarvis_agent as AG
    import jarvis_confidence  # noqa: E402
    # The "how sure" line is test_confidence.py's subject; left out here so these
    # checks see the model's own answer (and a direct run writes no record).
    jarvis_confidence.after_answer = lambda *a, **k: ""

    class Fake:
        def __init__(self, body):
            self._chunks = [body, b""]

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, _n=1024):
            return self._chunks.pop(0) if self._chunks else b""

    def chunk(delta, finish=None):
        return {"id": "c1", "object": "chat.completion.chunk", "created": 1,
                "model": "m", "choices": [{"index": 0, "delta": delta,
                                           "finish_reason": finish}]}

    def body(chunks, prompt, cached, completion=None):
        """One streamed round ending in the usage chunk PROMPT_USAGE asks for.
        `completion` left None is an answer that carries no such count at all -
        the shape an older Ollama, or a service that omits it, sends."""
        usage = {"prompt_tokens": prompt,
                 "prompt_tokens_details": {"cached_tokens": cached}}
        if completion is not None:
            usage["completion_tokens"] = completion
        lines = [json.dumps(c) for c in chunks]
        lines.append(json.dumps({"id": "c1", "choices": [], "usage": usage}))
        return ("".join(f"data: {x}\n\n" for x in lines) + "data: [DONE]\n\n").encode()

    # Two rounds, so a total that is right by luck from one round cannot pass:
    # 3 + 4 = 7 completion tokens, 3000 + 3100 prompt tokens.
    rounds = [
        body([chunk({"role": "assistant", "tool_calls": [{"id": "t1", "index": 0,
              "type": "function", "function": {"name": "calculator",
                                               "arguments": "{\"expression\": \"2+2\"}"}}]}),
              chunk({}, "tool_calls")], 3000, 0, completion=3),
        body([chunk({"role": "assistant", "content": "It is 4."}), chunk({}, "stop")],
             3100, 2990, completion=4),
    ]
    # The same one-round answer from a model that reports no completion count.
    quiet = body([chunk({"role": "assistant", "content": "It is 4."}),
                  chunk({}, "stop")], 3100, 0)

    def allow(*_a, **_k):
        class _Ok:
            allowed, reason, outcome, tier = True, "approved", "approved", "auto"
        return _Ok()

    def one_turn(bodies):
        """A whole real turn, wired as jarvis_hud.py wires it: what the app is
        sent is fed to the meter, and the meter's row is what gets written."""
        sent = []

        def opener(url, payload):
            sent.append(payload)
            return Fake(bodies[len(sent) - 1])

        log = tmplog()
        meter = S.start("m")
        turn = AG.run_local_turn(
            [{"role": "user", "content": "what is 2+2"}], "m",
            ollama_url="http://127.0.0.1:1", stream_out=meter.feed, gate_check=allow,
            open_stream=opener, context_length=4096, lane_choice=None,
            model_waking=lambda u, m: False, manner=None)
        row = meter.finish(log=log, gpu=lambda n: None, background=False)
        return sent, turn, row, log, S.current_answer()

    real_rec, real_pub = AG._record_chain, AG._publish_step
    AG._record_chain = lambda steps: None
    AG._publish_step = lambda step: None
    try:
        sent, turn, row, log, cur = one_turn(rounds)
        quiet_sent, quiet_turn, quiet_row, quiet_log, quiet_cur = one_turn([quiet])
    finally:
        AG._record_chain, AG._publish_step = real_rec, real_pub
    check("every streamed round asks Ollama for the usage chunk",
          len(sent) == 2 and all(p.get("stream_options") == {"include_usage": True}
                                 for p in sent), [p.get("stream_options") for p in sent])
    check("the turn returns its prompt and reused tokens, summed over its rounds",
          turn.get("prompt_tokens") == 6100 and turn.get("cached_tokens") == 2990, turn)
    check("... and the model's own completion count, summed over the same rounds",
          turn.get("completion_tokens") == 7, turn.get("completion_tokens"))
    check("... and the speed row gets them, with the number of requests",
          row and row.get("prompt_tokens") == 6100 and row.get("cached_tokens") == 2990
          and row.get("prompt_rounds") == 2, row)
    check("the speed row carries that one completion number, not a count of pieces",
          row and row.get("completion_tokens") == 7 and row.get("tokens") == 7
          and row.get("token_source") == "usage", row)
    check("... and the current answer in memory keeps it, under its own name",
          bool(cur) and cur.get("completion_tokens") == 7, cur)
    check("... and speed.jsonl keeps no answer row for it",
          log.tail() == [], log.tail())
    check("the answer itself is unchanged", turn.get("answer") == "It is 4.", turn)

    # THE CLOUD COST PATH READS THE SAME ROW. Meter.finish() hands it to
    # jarvis_chatbot_api.note_answer_spend, whose completion term becomes
    # cost_of(pid, model, prompt_tokens, completion_tokens). The lane is stubbed
    # exactly as test_cloud_spend.py stubs it: a real local turn is never
    # priced, because a local lane has no service to charge.
    import jarvis_chatbot_api as API
    seen = []
    real_last, real_record = API.last_lane_state, API.record_spend

    def spy(pid, model, pt, ct, **kw):
        seen.append((pid, model, pt, ct, kw))
        return 0.0

    try:
        API.last_lane_state = lambda: {"lane": "jarvis-escalate", "pid": "openai_api",
                                       "model": "gpt-5-mini", "host": "api.openai.com",
                                       "url": "https://api.openai.com/v1/chat/completions",
                                       "key": "", "cap": 0, "problem": ""}
        API.record_spend = spy
        if row:
            API.note_answer_spend(row)
    finally:
        API.last_lane_state, API.record_spend = real_last, real_record
    check("the cost path prices the same completion count the record kept",
          len(seen) == 1 and seen[0][3] == 7 == row.get("completion_tokens")
          and seen[0][3] == turn.get("completion_tokens"), seen)
    check("... and the same prompt count", bool(seen) and seen[0][2] == 6100, seen)
    check("... and records it as exact, because the model reported it",
          bool(seen) and seen[0][4].get("guessed") is False, seen)

    # A MODEL THAT REPORTS NO COUNT: unknown is said as unknown, never 0.
    check("a turn whose answer carries no completion count records None",
          quiet_turn.get("completion_tokens") is None, quiet_turn.get("completion_tokens"))
    check("... the speed row leaves the field out rather than writing 0",
          quiet_row and "completion_tokens" not in quiet_row, quiet_row)
    check("... and the memory row has no 0 standing in for the unknown",
          bool(quiet_cur) and "completion_tokens" not in quiet_cur, quiet_cur)
    check("... and speed.jsonl has no answer row at all", quiet_log.tail() == [],
          quiet_log.tail())
    check("... while its speed figure says plainly that this PC counted pieces",
          quiet_row and quiet_row.get("token_source") == "deltas"
          and quiet_row.get("tokens") == 1, quiet_row)

    # THE OTHER WIRE says the same thing under another name: Ollama's NATIVE
    # reply carries `eval_count`, which `_native_as_chunk` puts into
    # `usage.completion_tokens` - the one key `_read_chunk` reads. So a pooled
    # lane's round and a /v1 round record the same number.
    rnd = AG._Round()
    AG._read_chunk(AG._native_as_chunk({
        "message": {"role": "assistant", "content": "It is 4."}, "done": True,
        "done_reason": "stop", "prompt_eval_count": 3100, "eval_count": 11}),
        rnd, lambda _t: None)
    check("Ollama's native eval_count lands in the same record as usage.completion_tokens",
          rnd.completion_tokens == 11 and rnd.prompt_tokens == 3100,
          (rnd.prompt_tokens, rnd.cached_tokens, rnd.completion_tokens))

    # THE NATIVE WIRE HAS NO cached_tokens (2026-12-08). The pooled 26B lane is
    # answered through it, so its rows could never say whether the prompt was
    # reused. What it does send is how long the prompt took to read and the
    # model to load (nanoseconds); those become milliseconds and reach the row.
    rnd2 = AG._Round()
    AG._read_chunk(AG._native_as_chunk({
        "message": {"role": "assistant", "content": "ok"}, "done": True,
        "prompt_eval_count": 8100, "eval_count": 5,
        "prompt_eval_duration": 84_300_000, "load_duration": 12_700_000}),
        rnd2, lambda _t: None)
    check("native prompt_eval_duration and load_duration become whole milliseconds",
          rnd2.prompt_eval_ms == 84 and rnd2.load_ms == 13
          and rnd2.cached_tokens is None, (rnd2.prompt_eval_ms, rnd2.load_ms))
    with NoNetwork():
        mm = S.start("gemma4:26b")
        S.note_prompt(prompt_tokens=8100, completion_tokens=5, rounds=1,
                      prompt_eval_ms=84, load_ms=13)
        mm.feed(sse(["Four", "."]))
        nrow = mm.finish(log=log, gpu=lambda n: None, background=False)
    check("... and the speed row carries them, with no invented cached count",
          nrow and nrow.get("prompt_eval_ms") == 84 and nrow.get("load_ms") == 13
          and "cached_tokens" not in nrow, nrow)
    check("... in memory, with no answer row written to speed.jsonl",
          S.current_answer() == S._clean(nrow) and log.tail() == [],
          (S.current_answer(), log.tail()))

    # The "Tokens and speed under answers" line (2026-12-22).
    rnd3 = AG._Round()
    AG._read_chunk(AG._native_as_chunk({
        "message": {"role": "assistant", "content": "ok"}, "done": True,
        "eval_count": 42, "eval_duration": 1_000_000_000}), rnd3, lambda _t: None)
    check("native eval_duration becomes eval_ms", rnd3.eval_ms == 1000, rnd3.eval_ms)
    line = AG._usage_line({"prompt": 812, "completion": 143,
                           "timed_tokens": 42, "timed_ms": 1000})
    check("the usage line carries the counts and the speed",
          line == ': jarvis-usage {"in":812,"out":143,"per_second":42.0}', line)
    check("an unknown count is left out, never 0",
          AG._usage_line({"prompt": None, "completion": 7}) == ': jarvis-usage {"out":7}')
    check("... and with nothing known there is no line",
          AG._usage_line({"prompt": None, "completion": None,
                          "timed_tokens": 0, "timed_ms": 0}) is None)


def t_reuse_share_on_the_screens():
    """Milestone 7 (2026-09-28) arithmetic still works over a list of rows;
    LOG-02 (2026-12-30) removes the retained answer history the screens used
    to build `by_model` from. Old answer rows already on disk are ignored."""
    # A row from before I03: no prompt_tokens, no cached_tokens.
    old = {"at": 1790000000, "first_word_ms": 700, "kind": "answer",
           "model": "qwen3:8b", "streamed": True, "tokens": 40,
           "tokens_per_s": 30.0, "v": 1, "words": 30, "words_per_s": 20.0}
    rows = [old]
    with NoNetwork():
        for prompt, cached in ((4000, 3600), (5000, 4750), (2000, 0)):
            clk = Clock()
            m = S.Meter("qwen3:8b", clock=clk)
            for c in chop(sse([SECRET[:20], SECRET[20:]], usage={
                    "prompt_tokens": prompt, "completion_tokens": 9,
                    "prompt_tokens_details": {"cached_tokens": cached}}), 11):
                m.feed(c)
            clk.t += 1.0
            rows.append(m.finish(gpu=lambda n: None, background=False))
    check("an older row with no prompt counts still sits next to new ones",
          len(rows) == 4 and "cached_tokens" not in rows[0]
          and rows[1].get("cached_tokens") == 3600, rows)
    check("each new row has the reused count from Ollama's usage chunk",
          [r.get("cached_tokens") for r in rows[1:]] == [3600, 4750, 0]
          and [r.get("prompt_tokens") for r in rows[1:]] == [4000, 5000, 2000], rows)
    check("the share of one answer is reused out of prompt",
          S.reused_percent(rows[1]) == 90.0 and S.reused_percent(rows[2]) == 95.0
          and S.reused_percent(rows[3]) == 0.0)
    check("an older row has no share, rather than 0%", S.reused_percent(rows[0]) is None)
    for bad in ({"prompt_tokens": 0, "cached_tokens": 0}, {"cached_tokens": 5},
                {"prompt_tokens": 10, "cached_tokens": True},
                {"prompt_tokens": 10, "cached_tokens": "9"}, None):
        check(f"no share from {bad}", S.reused_percent(bad) is None)
    check("never more than 100%",
          S.reused_percent({"prompt_tokens": 10, "cached_tokens": 12}) == 100.0)
    s = S.summary(rows)["qwen3:8b"]
    check("by_model gives the middle share of the answers that have one",
          s["median_reused_percent"] == 90.0 and s["reused_answers"] == 3
          and s["answers"] == 4, s)
    only_old = S.summary(rows[:1])["qwen3:8b"]
    check("CONTROL: only older rows - the share is None, not 0",
          only_old["median_reused_percent"] is None and only_old["reused_answers"] == 0,
          only_old)
    # The screen view now reads the current answer from memory, never a
    # retained answer history: no by_model, no slowdown, no old rows.
    v = S.view(limit=5, current="qwen3:8b")
    check("the view builds no by_model line from answer history",
          v["by_model"] == {} and v["slowdown"] is None, v)
    check("the view shows the current answer from memory only",
          len(v["recent"]) == 1 and v["recent"][0].get("cached_tokens") == 0
          and v["last_answer_note"] is not None, v)
    check("... and the note says it is memory-only, not a kept history",
          "memory" in v["note"] and "history" in v["note"], v["note"])
    # Old answer rows already on disk are not a history the screen shows.
    log = tmplog()
    log.path.parent.mkdir(parents=True, exist_ok=True)
    log.path.write_text(json.dumps(old) + "\n" + json.dumps(
        {"kind": "answer", "model": "qwen3:8b", "prompt_tokens": 4000,
         "cached_tokens": 3600, "tokens_per_s": 19.0, "at": 1790000001}) + "\n",
        encoding="utf-8")
    S.clear_memory()
    v2 = S.view(log=log, current="qwen3:8b")
    check("old answer rows on disk are ignored after a restart-like clear",
          v2["recent"] == [] and v2["by_model"] == {} and v2["last_answer_note"] is None
          and v2["slowdown"] is None, v2)
    check("no word of the conversation is in the view",
          not _leaks(json.dumps(v2)), v2)


def t_the_other_stream_shapes():
    clk = Clock()
    with NoNetwork():
        # OpenAI-style, with usage at the end - the exact count wins.
        m = S.Meter("m", clock=clk)
        m.feed(sse(["a b", " c"], usage={"completion_tokens": 9, "prompt_tokens": 40}))
        clk.t += 1.0
        r = m.row()
        check("usage.completion_tokens is used when sent",
              r["tokens"] == 9 and r["token_source"] == "usage", f"{r}")
        check("and the prompt size", r.get("prompt_tokens") == 40)

        # Ollama's own newline-delimited JSON, with its exact timings.
        m = S.Meter("m", clock=clk)
        lines = [{"message": {"content": "one two"}, "done": False},
                 {"message": {"content": " three"}, "done": False},
                 {"message": {"content": ""}, "done": True, "eval_count": 50,
                  "eval_duration": 2_000_000_000, "prompt_eval_count": 12,
                  "prompt_eval_duration": 100_000_000, "load_duration": 0}]
        m.feed(("\n".join(json.dumps(x) for x in lines) + "\n").encode())
        r = m.row()
        check("Ollama's own timing is used when it is there",
              r["token_source"] == "ollama" and r["tokens_per_s"] == 25.0, f"{r}")
        check("and words are still counted from the text", r["words"] == 3)

        # Streaming off: one JSON body.
        m = S.Meter("m", clock=clk)
        body = json.dumps({"choices": [{"message": {"content": "just four words here"}}],
                           "usage": {"completion_tokens": 5}}).encode()
        for c in chop(body, 13):
            m.feed(c)
        clk.t += 2.0
        r = m.row()
        check("a non-streamed answer is still counted", r["words"] == 4, f"{r}")
        check("and claims no first-word time it did not see",
              "first_word_ms" not in r and r["streamed"] is False, f"{r}")

        # Garbage never raises.
        m = S.Meter("m", clock=clk)
        for junk in (b"\xff\xfe", b"data: {not json\n", b"data: [1,2]\n", "text",
                     None, b"{\"choices\": 5}\n"):
            m.feed(junk)
        check("garbage in the stream never raises", m.finish(background=False,
              log=tmplog()) is None)


def t_tools_and_summaries():
    rows = []
    # More tool answers than plain ones, so a median that let them in would
    # land on the minute-long wait, not on 400 ms.
    for i in range(4):
        rows.append({"kind": "answer", "model": "a", "tools": False,
                     "first_word_ms": 400, "tokens_per_s": 40.0, "on_gpu_percent": 100})
    for i in range(5):
        rows.append({"kind": "answer", "model": "a", "tools": True,
                     "first_word_ms": 60000, "tokens_per_s": 40.0})
    s = S.summary(rows)["a"]
    check("an answer that waited for your approval does not count as a slow first word",
          s["median_first_word_ms"] == 400, f"{s}")
    check("but it does count as an answer", s["answers"] == 9)

    before = [{"kind": "answer", "model": "a", "tokens_per_s": 40.0}] * 20
    after = [{"kind": "answer", "model": "a", "tokens_per_s": 20.0}] * 10
    sd = S.slowdown(before + after, "a")
    check("half the speed over the last ten answers is flagged", sd and sd["slower"],
          f"{sd}")
    check("with the size of the drop", sd and sd["change_percent"] == -50.0, f"{sd}")
    check("no verdict from too few answers", S.slowdown(after, "a") is None)
    same = S.slowdown(before + before[:10], "a")
    check("CONTROL: no change is not flagged", same and not same["slower"], f"{same}")

    # LOG-02: the view never builds a history from answer rows. Legacy rows
    # already on disk are ignored; only the current answer (memory) and the
    # last explicit switch measurement (file) are shown.
    log = tmplog()
    log.path.parent.mkdir(parents=True, exist_ok=True)
    log.path.write_text("\n".join(json.dumps(r) for r in before + after) + "\n",
                        encoding="utf-8")
    S.clear_memory()
    v = S.view(limit=5, log=log, current={"ref": "a"})
    check("the screen view is available", v["available"] is True, f"{v}")
    check("legacy answer rows on disk are not shown as recent or as a slowdown",
          v["recent"] == [] and v["by_model"] == {} and v["slowdown"] is None
          and v["last_answer_note"] is None, v)
    with NoNetwork():
        clk = Clock()
        m = S.Meter("a", clock=clk)
        m.feed(sse(["one two three"]))
        clk.t += 1.0
        m.finish(gpu=lambda _: 100, background=False)
    v2 = S.view(limit=5, log=log, current="a")
    check("the current answer from memory is the only recent row",
          len(v2["recent"]) == 1 and v2["recent"][0].get("on_gpu_percent") == 100
          and v2["last_answer_note"] and v2["slowdown"] is None, v2)
    check("... and the note says memory-only, no answer history",
          "memory" in v2["note"] and "history" in v2["note"], v2["note"])
    S.clear_memory()
    v3 = S.view(log=S.SpeedLog(Path(tempfile.mkdtemp()) / "nothing-here.jsonl"))
    check("an empty history is not an error", v3["available"] is True
          and v3["recent"] == [] and v3["last_switch"] is None
          and v3["by_model"] == {}, f"{v3}")
    check("after a restart-like clear there is no current answer",
          S.current_answer() is None and S.recent_answers() == [])


def t_latency_statistics():
    """The three pure functions over a list of answer times: percentiles(),
    steady_state() and compare_latency(). Numbers in, numbers (or one plain
    sentence) out - no file, no clock, no network. compare_latency() is what
    the Tripwire says out loud, so the wording is checked word for word.

    It is `compare_latency`, not `compare`: this file already had a `compare`
    for the switch's probe summaries, and a second definition under that name
    silently won - the latency one was unreachable and its callers crashed on
    a list (the same clash, found and fixed in jarvis_speed.py itself).
    """
    # --- percentiles() ---
    check("no readings at all gives an empty answer, not a zero",
          S.percentiles([]) == {}, S.percentiles([]))
    check("no usable readings gives an empty answer too",
          S.percentiles([None, "700", float("nan"), float("inf"), -5]) == {},
          S.percentiles([None, "700", float("nan"), float("inf"), -5]))
    one = S.percentiles([1000])
    check("one reading is its own middle and its own tail",
          one == {50: 1000.0, 95: 1000.0}, one)
    four = S.percentiles([400, 600, 800, 1000])
    check("the middle of four readings is between the middle two",
          four[50] == 700.0, four)
    check("the bad tail sits above the middle",
          four[95] == 970.0 > four[50], four)
    check("both points are worked out in one pass",
          set(four) == {50, 95}, four)
    check("the points asked for are the points given",
          set(S.percentiles([1, 2, 3], points=(25, 90))) == {25, 90})
    check("a nonsense point is skipped, not raised on",
          S.percentiles([1, 2, 3], points=(50, "half", None)) == {50: 2.0},
          S.percentiles([1, 2, 3], points=(50, "half", None)))
    check("CONTROL: a negative reading would drag a mean below both figures, "
          "and is dropped instead",
          S.percentiles([400, 600, -10000]) == {50: 500.0, 95: 590.0},
          S.percentiles([400, 600, -10000]))

    # --- steady_state() ---
    check("nothing to average gives None, not 0",
          S.steady_state([]) is None)
    check("one reading is not a steady state when two are dropped",
          S.steady_state([5000]) is None)
    check("the cold first readings are the ones dropped",
          S.steady_state([5000, 4000, 1000, 1200, 1100]) == 1100.0,
          S.steady_state([5000, 4000, 1000, 1200, 1100]))
    check("dropping nothing averages everything",
          S.steady_state([5000, 4000], drop=0) == 4500.0,
          S.steady_state([5000, 4000], drop=0))
    check("usable numbers only, and it still says None when none are left",
          S.steady_state([None, "x"]) is None
          and S.steady_state([None, "x", 1000]) is None
          # Two unusable entries are not the two dropped readings: [1000, 2000,
          # 3000] arrives, the first two are dropped, and 3000 is the answer.
          and S.steady_state([None, "x", 1000, 2000, 3000]) == 3000.0,
          (S.steady_state([None, "x"]), S.steady_state([None, "x", 1000]),
           S.steady_state([None, "x", 1000, 2000, 3000])))
    check("whole numbers count as readings, not only decimals (a screen hands "
          "over 700, not 700.0)",
          S.steady_state([1000, 2000, 3000, 4000, 5000]) == 4000.0
          and S.steady_state([1000.0, 2000.0, 3000.0, 4000.0, 5000.0]) == 4000.0
          and S.percentiles([800, 1000, 1200]) == {50: 1000.0, 95: 1180.0}
          and S.compare_latency([1800, 1850, 1900], [1500, 1550, 1450])
          == "first word: before p50 1.9 s, after p50 1.5 s (faster)",
          (S.steady_state([1000, 2000, 3000, 4000, 5000]),
           S.percentiles([800, 1000, 1200])))

    # --- compare_latency() ---
    check("two lists of one say nothing at all",
          S.compare_latency([1800], [1500]) == "not enough numbers to compare yet",
          S.compare_latency([1800], [1500]))
    check("nor does one long list against one short one",
          S.compare_latency([1800] * 20, [1500, 1400]) == "not enough numbers to compare yet",
          S.compare_latency([1800] * 20, [1500, 1400]))
    check("nor two empty lists",
          S.compare_latency([], []) == "not enough numbers to compare yet")
    check("a clear improvement is called faster, with both figures in it",
          S.compare_latency([1800, 1900, 1850], [1500, 1550, 1450])
          == "first word: before p50 1.9 s, after p50 1.5 s (faster)",
          S.compare_latency([1800, 1900, 1850], [1500, 1550, 1450]))
    check("a clear regression is called slower, and never dressed up",
          S.compare_latency([1200, 1250, 1230], [2400, 2500, 2450])
          == "first word: before p50 1.2 s, after p50 2.5 s (slower)",
          S.compare_latency([1200, 1250, 1230], [2400, 2500, 2450]))
    check("a tenth of a second either way is about the same",
          S.compare_latency([1800, 1820, 1780], [1850, 1840, 1830])
          == "first word: before p50 1.8 s, after p50 1.8 s (about the same)",
          S.compare_latency([1800, 1820, 1780], [1850, 1840, 1830]))
    _one = S.compare_latency([1800, 1900, 1850], [1500, 1550, 1450])
    check("it is one sentence on one line, not a paragraph",
          "\n" not in _one and _one.startswith("first word: ") and _one.count(". ") == 0,
          _one)
    check("CONTROL: the middle is used, so one answer that waited on an "
          "approval card does not decide the verdict",
          S.compare_latency([1800, 1850, 1900, 60000], [1500, 1550, 1450, 60000])
          == "first word: before p50 1.9 s, after p50 1.5 s (faster)",
          S.compare_latency([1800, 1850, 1900, 60000], [1500, 1550, 1450, 60000]))
    check("CONTROL: unusable readings do not count towards the three needed",
          S.compare_latency([1800, None, "x"], [1500, None, "x"])
          == "not enough numbers to compare yet")
    check("no words from a conversation could arrive here at all - the "
          "arguments are numbers",
          S.compare_latency([1800, 1850, 1900], ["a secret sentence"])
          == "not enough numbers to compare yet")


def t_the_file_never_breaks_an_answer():
    d = Path(tempfile.mkdtemp())
    (d / "afile").write_text("x")
    bad = S.SpeedLog(d / "afile" / "speed.jsonl")         # parent is a file
    check("an unwritable place returns False instead of raising",
          bad.append({"kind": "bench", "model": "m", "tokens_per_s": 30.0}) is False)
    check("and reading it returns nothing instead of raising", bad.tail() == [])
    m = S.Meter("m", clock=Clock())
    m.feed(sse(["a b c"]))
    check("finish passes an unwritable log entirely (it writes no answer row)",
          m.finish(log=bad, background=False) is not None
          and not bad.path.exists() and S.current_answer() is not None)

    def gpu_breaks(_):
        raise RuntimeError("ollama gone")
    log = tmplog()
    m = S.Meter("m", clock=Clock())
    m.feed(sse(["a b c"]))
    m.finish(log=log, gpu=gpu_breaks, background=False)
    got = S.current_answer()
    check("a failed graphics-card lookup still keeps the answer in memory, without a share",
          got is not None and "on_gpu_percent" not in got, f"{got}")
    check("... and no answer row is written to speed.jsonl", log.tail() == [], log.tail())

    # A big file: only the end is read, and a half line at the cut is skipped.
    log = tmplog()
    with open(log.path, "w", encoding="utf-8") as f:
        for i in range(20000):
            f.write(json.dumps({"kind": "answer", "model": "m", "words": i}) + "\n")
    tail = log.tail(3, max_bytes=4096)
    check("the tail of a big file is read", [r["words"] for r in tail] == [19997, 19998, 19999],
          f"{tail}")


def t_the_file_has_a_size_limit():
    """2026-12-22: past MAX_BYTES the oldest rows go, whole rows only, the newest
    stay, and a trim that cannot happen loses nothing."""
    old = S.MAX_BYTES, S.KEEP_BYTES
    S.MAX_BYTES, S.KEEP_BYTES = 4000, 2000
    try:
        log = tmplog()
        for i in range(400):
            log.append({"kind": "bench", "model": "m", "words": i})
        raw = log.path.read_bytes()
        words = [json.loads(x)["words"] for x in raw.splitlines()]
        check("the file stays under its limit", len(raw) <= 4000, len(raw))
        check("the newest rows are kept, in order, with none missing",
              words and words == list(range(words[0], 400)), words[:3])
        check("no leftover file beside it", [p.name for p in log.path.parent.iterdir()]
              == [log.path.name], list(log.path.parent.iterdir()))
        real = S.os.replace
        S.os.replace = lambda *a: (_ for _ in ()).throw(PermissionError("in use"))
        try:
            while log.path.stat().st_size <= 4000:
                log.append({"kind": "bench", "model": "m", "words": 1})
            before = log.path.read_bytes()
            ok = log.append({"kind": "bench", "model": "m", "words": 777})
        finally:
            S.os.replace = real
        check("a trim that fails still records the measurement and drops nothing",
              ok is True and log.path.read_bytes().startswith(before)
              and log.tail(1)[0]["words"] == 777)
    finally:
        S.MAX_BYTES, S.KEEP_BYTES = old
    check("an answer row is refused by the same writer",
          tmplog().append({"kind": "answer", "model": "m", "words": 1}) is False)
    check("the real limit keeps what the token report reads",
          S.KEEP_BYTES >= 8 * 1024 * 1024 and S.MAX_BYTES > S.KEEP_BYTES)


def t_the_switch_speed_check():
    reply = {"eval_count": 64, "eval_duration": 1_600_000_000,
             "prompt_eval_duration": 50_000_000, "load_duration": 3_000_000_000,
             "prompt_eval_count": 20}
    t = S.timing_from_reply(reply)
    check("Ollama's reply timings are read", t and t["tokens_per_s"] == 40.0
          and t["load_ms"] == 3000 and t["first_word_ms"] == 3050, f"{t}")
    check("a reply without them gives None, not a guess",
          S.timing_from_reply({"choices": [{"message": {"content": "hi"}}]}) is None)

    log = tmplog()
    sp = S.SwitchSpeed("old:8b", "new:8b")
    for tps in (40, 41, 39):
        sp.add("old", {"eval_count": 40 * 1, "eval_duration": int(40 / tps * 1e9)})
    for tps in (20, 21, 19):
        sp.add("new", {"eval_count": 40, "eval_duration": int(40 / tps * 1e9),
                       "load_duration": 5_000_000_000})
    sp.add("sideways", reply)                               # ignored
    res = sp.finish(log=log)
    check("the old and new speeds are both there",
          res["old"]["tokens_per_s"] == 40.0 and res["new"]["tokens_per_s"] == 20.0, f"{res}")
    check("the change is worked out", res["change_percent"] == -50.0)
    check("and said in words", "slower" in res["note"] and "40" in res["note"]
          and "20" in res["note"], res["note"])
    check("and it says plainly it cannot judge quality",
          "speed only" in res["quality_note"])
    kinds = [r["kind"] for r in log.tail()]
    check("a switch row and a bench row for the new model are on file",
          kinds == ["bench", "switch"], f"{kinds}")

    # Next switch, away from new:8b, without measuring it again: the stored
    # bench row is used, and the result says so.
    sp2 = S.SwitchSpeed("new:8b", "third:8b")
    sp2.add("new", {"eval_count": 30, "eval_duration": 1_000_000_000})
    res2 = sp2.finish(log=log)
    check("the old model's number can come from its last measurement",
          res2["old"]["source"] == "stored" and res2["old"]["tokens_per_s"] == 20.0, f"{res2}")
    check("and the words say where it came from", "last time it was measured" in res2["note"])
    v = S.view(log=log)
    check("the Models screen gets the last switch, with its sentence ready-made",
          v["last_switch"]["new_model"] == "third:8b"
          and "50% faster" in v["last_switch_note"]
          and "speed only" in v["last_switch_note"], f"{v.get('last_switch_note')}")
    check("... and the view has no by_model or slowdown from answer history",
          v["by_model"] == {} and v["slowdown"] is None, v)

    sp3 = S.SwitchSpeed("never-seen", "x")
    sp3.add("new", {"eval_count": 30, "eval_duration": 1_000_000_000})
    res3 = sp3.finish(log=tmplog())
    check("with nothing on file, it says there is nothing to compare with",
          res3["old"] is None and "no earlier measurement" in res3["note"], f"{res3}")
    # Legacy answer rows are not a stored measurement, and after LOG-02 no new
    # ones are written; the honest answer is "nothing to compare with".
    legacy = tmplog()
    legacy.path.parent.mkdir(parents=True, exist_ok=True)
    legacy.path.write_text(json.dumps({"kind": "answer", "model": "never-seen",
                                       "tokens_per_s": 99.0, "first_word_ms": 1,
                                       "at": 1790000000}) + "\n", encoding="utf-8")
    sp3b = S.SwitchSpeed("never-seen", "x")
    sp3b.add("new", {"eval_count": 30, "eval_duration": 1_000_000_000})
    res3b = sp3b.finish(log=legacy)
    check("old answer rows on disk are not used as a stored speed measurement",
          res3b["old"] is None and "no earlier measurement" in res3b["note"], f"{res3b}")

    clk = Clock()
    sp4 = S.SwitchSpeed("a", "b", clock=clk)

    def probe():
        clk.t += 1.5
        return {"choices": [{"message": {"content": "ok"}}]}
    out = sp4.timed("new", probe)
    check("timed() hands the reply back untouched", out["choices"][0]["message"]["content"] == "ok")
    check("and, with no Ollama timings, records the wall clock only",
          sp4._samples["new"] == [{"first_word_ms": 1500, "tokens_per_s": None}],
          f"{sp4._samples}")


class FakePost:
    def __init__(self):
        self.calls = []

    def __call__(self, url, payload):
        self.calls.append((url, payload))
        return {"eval_count": 64, "eval_duration": 2_000_000_000,
                "prompt_eval_duration": 10_000_000, "load_duration": 0}


def t_measure_stays_on_this_pc():
    p = FakePost()
    with NoNetwork():
        out = S.measure("jarvis-primary", base="http://192.168.1.20:11434", post=p,
                        log=tmplog())
    check("a non-local Ollama address is refused before anything is sent",
          out["ok"] is False and p.calls == [], f"{out} {p.calls}")
    for base in ("http://10.0.0.1:11434", "http://example.com:11434",
                 "http://100.64.0.1:11434"):
        check(f"refused: {base}", S.measure("m", base=base, post=p,
                                            log=tmplog())["ok"] is False and not p.calls)

    log = tmplog()
    with NoNetwork():
        out = S.measure("jarvis-primary", base="http://127.0.0.1:11434", post=p, log=log)
    check("on this PC it measures", out["ok"] and out["tokens_per_s"] == 32.0, f"{out}")
    check("it only ever calls /api/generate",
          {u for u, _ in p.calls} == {"http://127.0.0.1:11434/api/generate"})
    check("only the fixed prompts are sent - nothing from any conversation",
          [b["prompt"] for _, b in p.calls] == list(S.FIXED_PROMPTS))
    check("it never sends num_ctx, which would reload the model",
          all("num_ctx" not in (b.get("options") or {}) and "num_ctx" not in b
              for _, b in p.calls))
    check("and a bench row is on file", [r["kind"] for r in log.tail()] == ["bench"])

    seen = []

    def get(url):
        seen.append(url)
        return {"models": [{"name": "jarvis-primary:latest"}]}
    check("is_loaded reads /api/ps", S.is_loaded("jarvis-primary", base="http://localhost:11434",
                                                 get=get) is True and seen == [
        "http://localhost:11434/api/ps"])
    check("is_loaded will not ask another machine",
          S.is_loaded("m", base="http://10.1.1.1:11434", get=get) is None and len(seen) == 1)


def t_private_and_temporary_keep_no_speed_row():
    """LOG-02: a private or temporary (Incognito) chat leaves no speed row at
    all - not on disk and not as the current answer in memory. The flags are
    set the way the HUD sets them (`jarvis_private_chat.is_private(body)`)."""
    import jarvis_private_chat as P
    with NoNetwork():
        normal = S.Meter("m", clock=Clock())
        normal.feed(sse(["one", " two"]))
        normal.finish(gpu=lambda _: None, background=False)
    before = S.current_answer()
    check("a normal answer is remembered first", before is not None, before)
    log = tmplog()
    try:
        P.is_private({"private": True,
                      "messages": [{"role": "user", "content": "secret"}]})
        with NoNetwork():
            m = S.Meter("m", clock=Clock())
            m.feed(sse(["secret", " words here"]))
            row = m.finish(log=log, gpu=lambda _: None, background=False)
        check("a private answer is timed but not remembered",
              row is not None and S.current_answer() == before,
              (row, S.current_answer()))
        check("... and leaves no speed row on disk",
              not log.path.exists() and log.tail() == [], log.tail())

        # A temporary chat is body `temporary: true` (Incognito). The HUD's
        # is_private() call marks the turn; it is not private, only incognito.
        P.is_private({"messages": [{"role": "user", "content": "hi"}]})
        P.is_private({"temporary": True,
                      "messages": [{"role": "user", "content": "secret"}]})
        with NoNetwork():
            m2 = S.Meter("m", clock=Clock())
            m2.feed(sse(["temporary", " words here"]))
            row2 = m2.finish(log=log, gpu=lambda _: None, background=False)
        check("a temporary (Incognito) answer is timed but not remembered",
              row2 is not None and S.current_answer() == before,
              (row2, S.current_answer()))
        check("... and leaves no speed row on disk",
              not log.path.exists() and log.tail() == [], log.tail())
    finally:
        P.is_private({"messages": []})          # reset both flags

    # The explicit benchmark is still a real measurement the owner started.
    with NoNetwork():
        out = S.measure("m", base="http://127.0.0.1:11434", post=FakePost(), log=log)
    check("an explicit benchmark still writes its bench row",
          out.get("ok") is True and [r["kind"] for r in log.tail()] == ["bench"],
          (out, log.tail()))
    check("... and does not become the current answer",
          S.current_answer() == before, S.current_answer())


def t_the_patch_context():
    ok, out = _skeleton.rehearse("speed-record.patch",
                                 "gpu-offload.patch", "tool-calling-wiring.patch")
    if ok is None:
        return skip(out)
    check("speed-record.patch applies to what gpu-offload and tool-calling-wiring wrote",
          ok is True, out)
    if ok:
        check("both answer paths are timed", out.count("_speed.feed(chunk)") == 2
              and out.count("_speed.finish(lane") == 2, "")
        check("the models screen gets the speed block", '"speed": speed,' in out)


def t_the_real_file():
    if missing("jarvis_hud.py"):
        return skip(explain())
    src = SRC.read_text(encoding="utf-8")
    if "jarvis_speed" not in src:
        return check("speed-record.patch is applied to jarvis_hud.py", False,
                     "run scripts/apply-patches.ps1 first")
    tree = ast.parse(src)
    mv = next((n for n in tree.body if isinstance(n, ast.FunctionDef)
               and n.name == "_models_view"), None)
    check("_models_view asks jarvis_speed for the speed block",
          mv is not None and "jarvis_speed.view" in ast.unparse(mv))
    check("both answer paths feed the meter", src.count("_speed.feed(chunk)") == 2)
    check("both answer paths record a finished answer",
          src.count("_speed.finish(lane") == 2)
    # A cut-off stream must not be recorded: no finish inside an except.
    bad = [h for h in ast.walk(tree) if isinstance(h, ast.ExceptHandler)
           and "_speed.finish" in ast.unparse(h)]
    check("a stream cut off mid-answer is never recorded", not bad)


def t_the_speed_meter_sentence():
    check("no answers, no sentence", S.last_answer_note([]) is None)
    rows = [{"kind": "answer", "total_ms": 2400, "tokens_per_s": 31.4}]
    n = S.last_answer_note(rows)
    check("a local answer says seconds and speed, and does not claim a cost",
          n == "Last answer: 2.4 s, 31 tokens a second, no cloud cost recorded.", n)
    rows.append({"kind": "answer", "total_ms": 1000, "cost_cents": 0.4})
    check("a cloud answer says its estimated cost",
          "under 1 cent" in S.last_answer_note(rows), S.last_answer_note(rows))
    rows.append({"kind": "answer", "total_ms": 1000, "cost_cents": 12.0})
    check("cents are shown whole", "about 12 cents (an estimate)" in S.last_answer_note(rows))
    check("cost is a number field, text is dropped",
          S._clean({"cost_cents": "5"}) == {} and S._clean({"cost_cents": 5}) == {"cost_cents": 5})


if __name__ == "__main__":
    for fn in (t_timing_an_answer, t_no_words_ever_reach_the_file,
               t_was_the_model_loaded, t_prompt_reuse_is_recorded, t_the_tool_loop_asks_for_and_hands_over_prompt_reuse,
               t_reuse_share_on_the_screens,
               t_the_other_stream_shapes, t_tools_and_summaries,
               t_latency_statistics, t_the_speed_meter_sentence,
               t_the_file_never_breaks_an_answer, t_the_file_has_a_size_limit, t_the_switch_speed_check,
               t_measure_stays_on_this_pc, t_private_and_temporary_keep_no_speed_row,
               t_the_patch_context, t_the_real_file):
        print(f"\n--- {fn.__name__} ---")
        S.clear_memory()
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
