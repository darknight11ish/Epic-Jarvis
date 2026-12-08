"""jarvis_verify.py: the post-answer check-and-retry. No model, no network.

    python3 test_verify.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_verify.py", "jarvis_agent.py")
import jarvis_verify as V  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


GOOD = '{"asked":"yes","unbacked":false,"contradicts":false,"why":""}'
BAD = '{"asked":"yes","unbacked":true,"contradicts":false,"why":"No email tool ran."}'

# the switch: off unless said, odd values are off
check("missing key is off", V.mode({}) == "off")
check("odd value is off", V.mode({"verify": {"post_answer": "maybe"}}) == "off")
check("on / shadow are read", V.mode({"verify": {"post_answer": "On"}}) == "on"
      and V.mode({"verify": {"post_answer": "shadow"}}) == "shadow")

# the gate
check("chit-chat is not checked", not V.should_check("Hi!", [], [], owner_words="hi"))
check("a tool run is checked",
      V.should_check("Done.", [{"tool": "x", "ran": True, "ok": True}], [], owner_words="do x"))
check("a recalled fact is checked", V.should_check("Short.", [], ["lives in Leeds"], owner_words="where"))
check("long answer is checked", V.should_check("x" * 200, [], [], owner_words="explain"))
check("already corrected turn is skipped",
      not V.should_check("x" * 200, [], ["f"], owner_words="q", claimed_undone=True))
check("crisis turn is skipped", not V.should_check("x" * 200, [], [], owner_words="q", crisis=True))
check("owner gone is skipped", not V.should_check("x" * 200, [], [], owner_words="q", client_gone=True))

# parsing is strict
check("good json parses", V.parse_verdict(GOOD) is not None)
check("json inside prose parses", V.parse_verdict("Here: " + BAD) is not None)
check("garbage is no verdict", V.parse_verdict("looks fine to me") is None)
check("wrong types are no verdict",
      V.parse_verdict('{"asked":"yes","unbacked":"no","contradicts":false}') is None)
check("unknown did_what_asked is no verdict",
      V.parse_verdict('{"asked":"maybe","unbacked":false,"contradicts":false}') is None)

# what counts as a failure
check("clean verdict is not a failure", not V.failed(V.parse_verdict(GOOD)))
check("unbacked action is a failure", V.failed(V.parse_verdict(BAD)))
check("'partly' alone is not a failure",
      not V.failed(V.parse_verdict('{"asked":"partly","unbacked":false,"contradicts":false}')))
check("'no' is a failure",
      V.failed(V.parse_verdict('{"asked":"no","unbacked":false,"contradicts":false}')))
check("contradiction is a failure",
      V.failed(V.parse_verdict('{"asked":"yes","unbacked":false,"contradicts":true}')))

# fails open
def boom(_m):
    raise RuntimeError("model down")
check("a model error is no verdict", V.check(boom, "q", "a") is None)
check("an unreadable reply is no verdict", V.check(lambda m: "???", "q", "a") is None)
check("check returns the verdict", V.failed(V.check(lambda m: BAD, "q", "a")))

# lines and prompt
v = V.parse_verdict(BAD)
check("correction says why", "No email tool ran." in V.correction_line(v))
check("spoken correction has no dash", " - " not in V.correction_line(v, spoken=True))
check("retry note forbids tools", "do not call any tool" in V.retry_note(v))
msgs = V.build_messages("send {facts}", "ans", [{"tool": "t", "ran": True, "ok": False}], ["f1"])
body = msgs[0]["content"]
check("owner text is not expanded", "send {facts}" in body)
check("tool failure shown", "t: failed" in body)
check("facts bounded", len(V.build_messages("q", "a", [], ["x" * 5000])[0]["content"]) < 5000)
rec = V.receipt(v, mode_used="on", retried=True)
check("receipt has no words", "No email" not in str(rec) and rec["verdict"]["why_chars"] == 18)

# wiring, by running a real turn with a scripted model (no source pins)
import json  # noqa: E402
import test_agent as TA  # noqa: E402
import jarvis_agent as AG  # noqa: E402

URL = "http://127.0.0.1:11434"
FACT_ANSWER = "You live in Leeds, as I have saved. " * 5


def _turn(verifier_reply, mode_value, *, rounds=2, asks=None):
    """One owner question, a first answer, and (if asked) a retry answer."""
    responses = [{"choices": [{"message": {"role": "assistant", "content": a}}]}
                 for a in ("The first answer. " * 8, "The corrected answer.")[:rounds]]
    opener, calls = TA.scripted_stream(responses)
    real_post, real_mode = AG._post, V.mode
    asked = asks if asks is not None else []

    def fake_post(url, payload, timeout=300.0):
        asked.append(payload)
        return {"message": {"content": verifier_reply}}
    V.mode = (lambda framework=None: mode_value)
    streamed = []
    try:
        with TA.NoRealIO():
            AG._post = fake_post       # after NoRealIO, which installs its own
            res = AG.run_local_turn([{"role": "user", "content": "tell me about my week"}],
                                    "qwen3:8b", ollama_url=URL, stream_out=streamed.append,
                                    gate_check=TA.allow, open_stream=opener,
                                    enabled_tools=set(), context_length=16384)
    finally:
        AG._post, V.mode = real_post, real_mode
    return res, TA.answer_text([b"".join(streamed)]), calls, asked


res, text, calls, asked = _turn(BAD, "off")
check("off: no verifier call is made", asked == [] and res["verify"] is None)
check("off: the answer is the model's own", "The first answer." in text and "Correction" not in text)

res, text, calls, asked = _turn(GOOD, "on")
check("on, clean verdict: one verifier call, nothing added",
      len(asked) == 1 and "Correction" not in text and len(calls) == 1)
check("on, clean verdict: the receipt says it passed",
      res["verify"]["verdict"]["unbacked_action"] is False and res["verify"]["retried"] is False)
check("the verifier call goes to the local model, JSON only, no tools",
      asked[0]["format"] == "json" and asked[0]["stream"] is False and "tools" not in asked[0])

res, text, calls, asked = _turn(BAD, "shadow")
check("shadow: the verdict is recorded, the owner sees nothing more",
      res["verify"]["verdict"]["unbacked_action"] is True and "Correction" not in text and len(calls) == 1)

res, text, calls, asked = _turn(BAD, "on")
check("on, bad verdict: a Correction line is said, with the reason",
      "Correction" in text and "No email tool ran." in text)
check("... then ONE retry round runs and its words follow", "The corrected answer." in text and len(calls) == 2)
check("... the retry is offered no tools", not calls[1].get("tools"))
check("... and the retry saw the note about what was wrong",
      any("No email tool ran." in str(m.get("content")) for m in calls[1]["messages"]))
check("... the receipt says it retried, and holds no answer words",
      res["verify"]["retried"] is True and "No email" not in json.dumps(res["verify"]))

res, text, calls, asked = _turn("not json at all", "on")
check("an unreadable verifier reply leaves the answer alone",
      "Correction" not in text and len(calls) == 1 and res["verify"]["verdict"] is None)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
