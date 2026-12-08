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


GOOD = '{"did_what_asked":"yes","unbacked_action":false,"contradicts_fact":false,"why":""}'
BAD = '{"did_what_asked":"yes","unbacked_action":true,"contradicts_fact":false,"why":"No email tool ran."}'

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
      V.parse_verdict('{"did_what_asked":"yes","unbacked_action":"no","contradicts_fact":false}') is None)
check("unknown did_what_asked is no verdict",
      V.parse_verdict('{"did_what_asked":"maybe","unbacked_action":false,"contradicts_fact":false}') is None)

# what counts as a failure
check("clean verdict is not a failure", not V.failed(V.parse_verdict(GOOD)))
check("unbacked action is a failure", V.failed(V.parse_verdict(BAD)))
check("'partly' alone is not a failure",
      not V.failed(V.parse_verdict('{"did_what_asked":"partly","unbacked_action":false,"contradicts_fact":false}')))
check("'no' is a failure",
      V.failed(V.parse_verdict('{"did_what_asked":"no","unbacked_action":false,"contradicts_fact":false}')))
check("contradiction is a failure",
      V.failed(V.parse_verdict('{"did_what_asked":"yes","unbacked_action":false,"contradicts_fact":true}')))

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

# wiring: the agent calls it after the phrase checks and records it
src = (HERE / "jarvis_agent.py").read_text(encoding="utf-8")
check("agent hooks the check after the postscript lines",
      src.index("tell_owner(_line)") < src.index("import jarvis_verify as _JV"))
check("agent retry offers no tools", "one_round(offer_tools=False)" in src)
check("receipt carries verify", '"verify": verify_receipt' in src)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
