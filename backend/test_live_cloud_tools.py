""""The cloud asks, this PC runs" for Atlas Live (jarvis_live_cloud_tools.py).

    python3 backend/test_live_cloud_tools.py

PROVES (the owner's picks of 2026-12-19: both result modes as a setting,
private-safe first):
  1. the router: with tools "cloud_asks", a Live question that needs a tool is
     kept on this PC with gate "live_cloud_tools" and the turn is marked for
     the cloud; with tools "on_pc" it is "live_tools" and not marked; every
     privacy gate still runs first; the approval setting still asks first;
     a new turn clears the mark;
  2. the clean request: only the fixed instruction, the owner's newest
     question and this turn's tool calls and results go - never the PC's own
     system turns, recalled facts or earlier answers;
  3. private-safe: only not-private tools are offered and only their results
     go; anything else is replaced with a fixed sentence;
  4. any-with-card: every result raises ONE card showing exactly the text
     that would go (cut to the limit), once per result; a refusal sends a
     fixed sentence; a password-like result never goes in either mode;
  5. the round: the free service's address and key come from
     jarvis_chatbot_api.lane_state; the local model's own format, no ready
     service, an egress refusal, a 429 (which marks the service used up) or
     an unreachable service all send the round to the local model instead;
  6. for_turn: nothing changes unless the router marked the turn;
  7. the jarvis_agent hook is in place in both copies, and the twins match;
  8. the owner's limit of 2026-12-22: private results only after a card that
     shows the text, every time, never on a standing or once-per-session yes;
     email and files only;
  9. once a round is answered here, the turn stays here;
 10. a cloud ask that the cloud answers with tools is not reported as unsent.

Hermetic: stand-ins for the gate, the service and the local model.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import sys
import tempfile
import traceback
import urllib.error
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRATCH = Path(tempfile.mkdtemp(prefix="jarvis-live-cloud-tools-"))
for k in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[k] = str(SCRATCH)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))

import jarvis_live_cloud as LC  # noqa: E402
import jarvis_live_cloud_tools as T  # noqa: E402
import jarvis_private_chat as PC  # noqa: E402
import jarvis_presets as P  # noqa: E402
import jarvis_router as R  # noqa: E402

# Batch 2 (2027-01-02): as shipped every cloud send asks with a tap
# (test_live_cloud_approval.py). The other approval choices are kept for the one
# cloud switch, and the checks below that use them switch them on.
LC.EVERY_SEND_ASKS = False

FAILED, PASSED = [], []
LC._key_saved = lambda pid: True
# ...and a monthly money limit, which a free service needs too.
LC._money_why = lambda pid, company: ""


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def settings(**rows):
    for f in (LC.SETTINGS_FILE, LC.SESSIONS_FILE, LC.USED_UP_FILE):
        try:
            (SCRATCH / f).unlink()
        except FileNotFoundError:
            pass
    # "The cloud asks" also needs the standing cloud switch on.
    (SCRATCH / "escalate-cloud.json").write_text('{"on": true}', encoding="utf-8")
    doc = dict(LC.DEFAULTS)
    doc.update(rows)
    (SCRATCH / LC.SETTINGS_FILE).write_text(json.dumps(doc), encoding="utf-8")


def live(text):
    PC.is_private({"messages": [{"role": "user", "content": text, "live": True}],
                   "conversation_id": "c-1"})


def choose(text, **kw):
    return R.choose(text, local_model="qwen3.5:9b", lanes=P.cloud_lanes(), **kw)


class Verdict:
    # The real jarvis_gate.Verdict always carries an outcome.
    def __init__(self, allowed, outcome=""):
        self.allowed = allowed
        self.outcome = outcome or ("approved" if allowed else "denied")


class Gate:
    def __init__(self, allowed=True):
        self.allowed, self.calls = allowed, []

    def __call__(self, action, detail, prompt):
        self.calls.append((action, detail, prompt))
        return Verdict(self.allowed)


def payload(results=(("web_search", "Tokyo is the capital."),), extra_tools=("file_read",)):
    msgs = [{"role": "system", "content": "RULES and the owner's recalled facts: lives at 42 Elm"},
            {"role": "user", "content": "earlier question"},
            {"role": "assistant", "content": "earlier answer naming 42 Elm"},
            {"role": "user", "content": "search the web for Japan's capital"}]
    calls = [{"id": f"c{i}", "type": "function", "function": {"name": n, "arguments": "{}"}}
             for i, (n, _r) in enumerate(results)]
    if calls:
        msgs.append({"role": "assistant", "content": "", "tool_calls": calls})
        for i, (_n, r) in enumerate(results):
            msgs.append({"role": "tool", "tool_call_id": f"c{i}", "content": r})
    tools = [{"type": "function", "function": {"name": n, "parameters": {}}}
             for n in ("web_search", "calculator") + tuple(extra_tools)]
    return {"model": "qwen3.5:9b", "messages": msgs, "tools": tools, "stream": True,
            "options": {"num_ctx": 196608}, "keep_alive": "30m"}


def test_router():
    settings(brain="free", approval="standing", tools="cloud_asks")
    live("search the web for Japan's capital")
    d = choose("search the web for Japan's capital")
    check("1. cloud asks: kept here with gate live_cloud_tools, and marked",
          d.gate == "live_cloud_tools" and d.lane == "qwen3.5:9b" and LC.cloud_tools_turn(), vars(d))
    live("what is the capital of Japan")
    check("1. a new turn clears the mark", not LC.cloud_tools_turn())
    d = choose("what is the capital of Japan")
    check("1. a question that needs no tool still goes to Live's lane",
          d.lane == LC.LIVE_LANE and not LC.cloud_tools_turn(), vars(d))
    settings(brain="free", approval="standing", tools="on_pc")
    live("search the web for Japan's capital")
    d = choose("search the web for Japan's capital")
    check("1. tools on the PC: live_tools, not marked", d.gate == "live_tools" and not LC.cloud_tools_turn(), vars(d))
    settings(brain="free", approval="standing", tools="cloud_asks")
    live("search the web for my password hunter2")
    d = choose("search the web for my password hunter2", has_screen=True)
    check("1. every privacy gate still runs first", d.gate == "screen" and not LC.cloud_tools_turn(), vars(d))
    settings(brain="free", approval="each_time", tools="cloud_asks")
    live("search the web for Japan's capital")
    d = choose("search the web for Japan's capital")
    check("1. a tap each time: offered, not marked", d.gate == "offer" and not LC.cloud_tools_turn(), vars(d))
    d = choose("search the web for Japan's capital", owner_said_yes=True)
    check("1. ... and the tap marks it", d.gate == "live_cloud_tools" and LC.cloud_tools_turn(), vars(d))


def test_clean():
    r = T.Relay(lambda u, p: "LOCAL", mode="private_safe", gate_check=Gate())
    body = r.clean(payload())
    text = json.dumps(body)
    check("2. only the fixed instruction and the newest question, as said",
          body["messages"][0] == {"role": "system", "content": T.INSTRUCTION}
          and body["messages"][1] == {"role": "user", "content": "search the web for Japan's capital"})
    check("2. no PC rules, recalled facts, earlier questions or answers",
          "42 Elm" not in text and "RULES" not in text and "earlier" not in text)
    check("2. none of the local model's own fields", "options" not in body and "keep_alive" not in body)
    check("2. this turn's tool call and its result go",
          body["messages"][2]["tool_calls"][0]["function"]["name"] == "web_search"
          and body["messages"][3]["content"] == "Tokyo is the capital.")


def test_private_safe():
    r = T.Relay(lambda u, p: "LOCAL", mode="private_safe", gate_check=Gate())
    body = r.clean(payload(results=(("web_search", "ok"), ("file_read", "my tax return"))))
    names = [t["function"]["name"] for t in body["tools"]]
    check("3. only not-private tools are offered", "file_read" not in names and "web_search" in names)
    check("3. a private tool's result never goes", body["messages"][-1]["content"] == T.KEPT_PRIVATE
          and "tax return" not in json.dumps(body))
    check("3. the agent is told to offer only the allowed tools",
          T.allowed_tools({"web_search", "file_read", "email_check"}, "private_safe") == {"web_search"}
          and T.allowed_tools(None, "private_safe") == set(T.SAFE_TOOLS))
    check("3. no email, file, memory or password tool is on the not-private list",
          not ({"email_check", "file_read", "my_files", "memory_search", "vault_read",
                "notes_search", "calendar_read"} & T.SAFE_TOOLS))


def test_any_with_card():
    g = Gate(True)
    r = T.Relay(lambda u, p: "LOCAL", mode="any_with_card", gate_check=g)
    long = "x" * (T.MAX_RESULT_CHARS + 500)
    body = r.clean(payload(results=(("file_read", long),)))
    check("4. any result: every tool may be offered",
          "file_read" in [t["function"]["name"] for t in body["tools"]])
    check("4. one card, under its own action, showing exactly the text that goes",
          len(g.calls) == 1 and g.calls[0][0] == T.RESULT_ACTION
          and ("x" * T.MAX_RESULT_CHARS) in g.calls[0][1]["text"]
          and body["messages"][-1]["content"] == "x" * T.MAX_RESULT_CHARS)
    r.clean(payload(results=(("file_read", long),)))
    check("4. the same result is asked about once per turn", len(g.calls) == 1)
    r2 = T.Relay(lambda u, p: "LOCAL", mode="any_with_card", gate_check=Gate(False))
    body = r2.clean(payload(results=(("file_read", "my tax return"),)))
    check("4. a refusal sends a fixed sentence", body["messages"][-1]["content"] == T.KEPT_REFUSED)
    g = Gate(True)
    for mode in ("private_safe", "any_with_card"):
        r3 = T.Relay(lambda u, p: "LOCAL", mode=mode, gate_check=g)
        body = r3.clean(payload(results=(("web_search", "key sk-proj-abcdefghijklmnopqrstuvwx1234"),)))
        check(f"4. {mode}: a key-like result never goes",
              body["messages"][-1]["content"] == T.KEPT_SECRET and "sk-proj" not in json.dumps(body))


class Resp(io.BytesIO):
    pass


def state(**kw):
    s = {"pid": "groq_api", "model": "openai/gpt-oss-20b", "url": "https://service.invalid/chat",
         "key": "k-123", "problem": ""}
    s.update(kw)
    return lambda lane: s


def test_owner_limit():
    """The owner's ruling of 2026-12-22: a private result leaves only after a
    card that shows the text, every time. No standing or approve-once yes."""
    mail = (("email_check", "From Sam: the boiler man comes Tuesday"),)
    for approval in ("each_time", "once_per_session", "standing"):
        settings(brain="free", approval=approval, tools="cloud_asks", results="any_with_card")
        live("what is the capital of Japan")
        if approval == "once_per_session":
            check("8. the session yes is in place", LC.grant_session("c-1")[0] == 200)
        g = Gate(True)
        for turn in (1, 2):
            T.Relay(lambda u, p: "LOCAL", mode="any_with_card",
                    gate_check=g).clean(payload(results=mail))
        check(f"8. {approval}: a card for the email on every turn, showing its text",
              len(g.calls) == 2 and all(mail[0][1] in c[1]["text"] for c in g.calls), g.calls)
    g = Gate(True)
    r = T.Relay(lambda u, p: "LOCAL", mode="any_with_card", gate_check=g)
    body = r.clean(payload(results=mail + mail))
    check("8. two calls with the same answer are two cards", len(g.calls) == 2, len(g.calls))

    for outcome in ("auto", "notify", ""):
        def standing(action, detail, prompt, outcome=outcome):
            v = Verdict(True)
            v.outcome = outcome
            return v

        r = T.Relay(lambda u, p: "LOCAL", mode="any_with_card", gate_check=standing)
        body = r.clean(payload(results=mail))
        check(f"8. an allowed verdict that no person gave ({outcome or 'no outcome'}) sends nothing",
              body["messages"][-1]["content"] == T.KEPT_REFUSED and "boiler" not in json.dumps(body))

    for name, text in (("plain", "x" * 9000), ("escaped", "\u00e9\n\"" * 3000),
                       ("astral", "\U0001f600" * 4000)):
        g = Gate(True)
        r = T.Relay(lambda u, p: "LOCAL", mode="any_with_card", gate_check=g)
        sent = r.clean(payload(results=(("file_read", text),)))["messages"][-1]["content"]
        detail = g.calls[0][1]
        check(f"8. {name}: the card fits the 4,000 the gate keeps, and shows exactly what goes",
              len(json.dumps(detail)) <= T.CARD_DETAIL_LIMIT < 4000
              and detail["text"].endswith(":\n\n" + sent) and sent and text.startswith(sent),
              (len(json.dumps(detail)), len(sent)))

    for tool in ("memory_search", "vault_read", "notes_search", "calendar_read", "product_check"):
        g = Gate(True)
        r = T.Relay(lambda u, p: "LOCAL", mode="any_with_card", gate_check=g)
        body = r.clean(payload(results=((tool, "stored words"),), extra_tools=(tool,)))
        check(f"8. {tool}: no card can release it, and it is never offered",
              not g.calls and body["messages"][-1]["content"] == T.KEPT_PRIVATE
              and tool not in [t["function"]["name"] for t in body["tools"]])

    r = T.Relay(lambda u, p: "LOCAL", mode="private_safe", gate_check=Gate())
    body = r.clean(payload(results=(("web_search", "Your bank account password reset"),)))
    check("8. private-safe: a public tool's result with private words stays",
          body["messages"][-1]["content"] == T.KEPT_PRIVATE)

    import jarvis_asks_first as AF
    check("8. the card can never be switched off in What asks first",
          T.RESULT_ACTION in AF.MUST_ASK and T.RESULT_ACTION in AF.HARD_LIMITS)
    for toml in (HERE / "rebuilt" / "jarvis-framework.toml",
                 HERE.parent / "jarvis-backend" / "jarvis-framework.toml"):
        check(f"8. {toml.parent.name}: it ships as \"ask\"",
              'live_cloud_tool_result   = "ask"' in toml.read_text(encoding="utf-8"))
    check("8. online is off to start", LC.DEFAULTS["brain"] == "local"
          and LC.DEFAULTS["voice"] == "local" and LC.DEFAULTS["results"] == "private_safe")


def test_stays_local():
    """Once a round is answered on the PC, the turn stays there: the local
    model has read the PC's rules and recalled facts."""
    sent = []

    def send(req):
        sent.append(req)
        return Resp(b"data: [DONE]\n")

    settings()
    ready = [state(url="", key="", problem="no key")]
    r = T.Relay(lambda u, p: "LOCAL", mode="private_safe", gate_check=Gate(),
                lane_state=lambda lane: ready[0](lane), send=send, egress=lambda u, b: "")
    url = "http://127.0.0.1:11434/v1/chat/completions"
    r(url, payload(results=()))
    ready[0] = state()
    check("9. a later round does not go to the cloud", r(url, payload()) == "LOCAL" and not sent)

    r = T.Relay(lambda u, p: "LOCAL", mode="private_safe", gate_check=Gate(),
                lane_state=state(), send=send, egress=lambda u, b: "")
    body = {"messages": [{"role": "user", "content": "what is my password"}]}
    check("9. a private question never goes, whatever marked the turn",
          r(url, body) == "LOCAL" and not sent)


def test_held_ask():
    settings(brain="free", approval="standing", tools="cloud_asks")
    text = "search the web for Japan's capital, use the cloud"
    live(text)
    d = choose(text)
    check("10. an ask the cloud answers with tools is not told \"nothing was sent\"",
          d.gate == "live_cloud_tools"
          and R.take_held_ask_reply([{"role": "user", "content": text}]) == "", d.gate)


def test_round():
    sent = []

    def send(req):
        sent.append(req)
        return Resp(b"data: [DONE]\n")

    local = []
    r = T.Relay(lambda u, p: local.append(u) or "LOCAL", mode="private_safe",
                gate_check=Gate(), lane_state=state(), send=send, egress=lambda u, b: "")
    got = r("http://127.0.0.1:11434/v1/chat/completions", payload())
    body = json.loads(sent[0].data)
    check("5. the round goes to the free service, with its own key and model",
          sent[0].full_url == "https://service.invalid/chat"
          and sent[0].get_header("Authorization") == "Bearer k-123"
          and body["model"] == "openai/gpt-oss-20b" and r.used_cloud and isinstance(got, Resp))
    check("5. the answer length is capped", body.get(T._api().PRESETS["groq_api"].cap_field) == T.MAX_ANSWER_TOKENS)
    for name, kw, url in (
            ("the local model's own format", {}, "http://127.0.0.1:11434/api/chat"),
            ("no ready service", {"lane_state": state(url="", key="", problem="no key")}, None),
            ("an egress refusal", {"egress": lambda u, b: "Nothing was sent."}, None)):
        local.clear()
        sent.clear()
        args = dict(gate_check=Gate(), lane_state=state(), send=send, egress=lambda u, b: "")
        args.update(kw)
        r = T.Relay(lambda u, p: local.append(u) or "LOCAL", mode="private_safe", **args)
        got = r(url or "http://127.0.0.1:11434/v1/chat/completions", payload())
        check(f"5. {name}: the local model answers that round", got == "LOCAL" and not sent and r.fell_back)

    def busy(req):
        raise urllib.error.HTTPError(req.full_url, 429, "busy", {"Retry-After": "120"}, None)

    settings()
    r = T.Relay(lambda u, p: "LOCAL", mode="private_safe", gate_check=Gate(),
                lane_state=state(), send=busy, egress=lambda u, b: "")
    got = r("http://127.0.0.1:11434/v1/chat/completions", payload())
    check("5. a 429: the local model answers, and the service is marked used up",
          got == "LOCAL" and LC.used_up_until("groq_api") is not None)

    def down(req):
        raise urllib.error.URLError("down")

    r = T.Relay(lambda u, p: "LOCAL", mode="private_safe", gate_check=Gate(),
                lane_state=state(), send=down, egress=lambda u, b: "")
    check("5. unreachable: the local model answers",
          r("http://127.0.0.1:11434/v1/chat/completions", payload()) == "LOCAL")


def test_keep_nothing():
    """OpenRouter is asked to keep nothing on Atlas Live's tool rounds too
    (the owner, 2026-12-30), and a refusal is said in plain words."""
    sent = []

    def send(req):
        sent.append(json.loads(req.data))
        return Resp(b"data: [DONE]\n")

    orouter = dict(pid="openrouter_api", model="openrouter/free")
    url = "http://127.0.0.1:11434/v1/chat/completions"
    r = T.Relay(lambda u, p: "LOCAL", mode="private_safe", gate_check=Gate(),
                lane_state=state(**orouter), send=send, egress=lambda u, b: "")
    mine = payload()
    mine["provider"] = {"zdr": False, "order": ["someone"]}
    r(url, mine)
    check("11. OpenRouter is asked to keep nothing, and nothing loosens it",
          sent[0].get("provider") == {"zdr": True}, sent[0])
    r = T.Relay(lambda u, p: "LOCAL", mode="private_safe", gate_check=Gate(),
                lane_state=state(), send=send, egress=lambda u, b: "")
    r(url, payload())
    check("11. another service gets no provider field", "provider" not in sent[1], sent[1])
    for code in (404, 503):
        def refuse(req, code=code):
            raise urllib.error.HTTPError(req.full_url, code, "none", {}, None)

        settings()
        r = T.Relay(lambda u, p: "LOCAL", mode="private_safe", gate_check=Gate(),
                    lane_state=state(**orouter), send=refuse, egress=lambda u, b: "")
        check(f"11. {code}: this PC answers, and says nobody there keeps nothing",
              r(url, payload()) == "LOCAL" and "keep nothing" in r.notice
              and "This PC answered instead." in r.notice, r.notice)
    for where in (HERE / "jarvis_agent.py", HERE.parent / "jarvis-backend" / "jarvis_agent.py"):
        check(f"11. {where.parent.name}: the turn says the notice",
              "tell_owner(streamer.notice)" in where.read_text(encoding="utf-8"))


def test_for_turn():
    settings(brain="free", approval="standing", tools="cloud_asks")
    live("what is the capital of Japan")
    check("6. an unmarked turn changes nothing", T.for_turn({"web_search"}, lambda u, p: None) is None)
    choose("search the web for Japan's capital")
    hook = T.for_turn({"web_search", "file_read"}, lambda u, p: None)
    check("6. a marked turn gets the relay and the allowed tools",
          hook is not None and isinstance(hook[0], T.Relay) and hook[1] == {"web_search"})


def test_hook_and_twins():
    for where in (HERE / "jarvis_agent.py", HERE.parent / "jarvis-backend" / "jarvis_agent.py"):
        src = where.read_text(encoding="utf-8")
        check(f"7. the agent hook is in {where.parent.name}/jarvis_agent.py",
              "_lct.for_turn(enabled_tools, streamer)" in src)
    for name in ("jarvis_live_cloud_tools.py", "jarvis_live_cloud.py", "jarvis_agent.py"):
        a = (HERE / name).read_bytes()
        b = (HERE.parent / "jarvis-backend" / name).read_bytes()
        check(f"7. {name} and its twin are identical",
              hashlib.sha256(a).digest() == hashlib.sha256(b).digest())


def main():
    for t in (test_router, test_clean, test_private_safe, test_any_with_card, test_round,
              test_keep_nothing, test_for_turn, test_owner_limit, test_stays_local, test_held_ask,
              test_hook_and_twins):
        try:
            t()
        except Exception:                                       # noqa: BLE001
            FAILED.append(t.__name__)
            print(f"FAIL  {t.__name__} raised\n{traceback.format_exc()}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
