"""test_chatbot_claude_api.py - Claude's own API as a cloud service
(2026-12-26, the owner's "Yes, as an option": cloud help may go straight to
Claude's API, off until he adds his own key, with the same card and privacy
checks, paid to Anthropic for what he uses).

    python3 backend/test_chatbot_claude_api.py

What this proves, with a fake network (`jarvis_chatbot_api._HTTP`) and a
scratch settings folder - no socket, no real key, no model:

  - the preset exists, is https, pinned to api.anthropic.com, speaks the
    Messages API ("messages"), names its own key page, price page and
    privacy words, and is OFF until a key is saved (ready_for says how);
  - its prices are Anthropic's own (Opus 5.6 $4 / $20 per million);
  - a request goes to <base>/messages with x-api-key and anthropic-version,
    never an Authorization header; a system message goes in `system`; the
    cap is always sent as max_tokens; nothing else (no temperature, no
    stream, no fallback) is sent;
  - an answer is read from its text blocks only (thinking never shown), its
    usage (cache tokens included) is counted against the money limit, a
    max_tokens stop is the shared cut-off, and a refusal ends in plain words
    and is never shown as an answer;
  - a cloud LANE (the chat's quick cloud answers) is never sent to it: the
    lane state has no address and no key, and says why;
  - it is a code route ("anthropic_direct"), so code reaches it only while it
    is the chosen service, like every route;
  - a sentence that only mentions Claude is not a request to switch service;
  - the desktop's key table and both twins agree.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SCRATCH = Path(tempfile.mkdtemp(prefix="jarvis-claude-api-"))
for k in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[k] = str(SCRATCH)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))

import jarvis_chatbot_api as API  # noqa: E402
import jarvis_cloud_kinds as CK  # noqa: E402

FAILED, PASSED = [], []
PID = "anthropic_api"
FAKE_KEY = "not-a-real-key-0123456789"


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail!r}"))


def _bot():
    bot = API.ApiChatbot(API.PRESETS[PID], "claude-opus-5-6")
    bot._key = FAKE_KEY
    bot._opened = True
    bot._cap = 1200
    return bot


def _reply(text="Here is the answer.", stop="end_turn", **usage):
    use = {"input_tokens": 100, "output_tokens": 40}
    use.update(usage)
    return json.dumps({"type": "message", "role": "assistant", "model": "claude-opus-5-6",
                       "content": [{"type": "thinking", "thinking": "", "signature": "x"},
                                   {"type": "text", "text": text}],
                       "stop_reason": stop, "usage": use}).encode("utf-8")


def t_preset():
    p = API.PRESETS.get(PID)
    check("an Anthropic preset exists", p is not None)
    check("it is pinned to api.anthropic.com over https",
          p.host == "api.anthropic.com" and p.base_url.startswith("https://"), p.base_url)
    check("it speaks the Messages API", p.protocol == "messages", p.protocol)
    check("every other preset still speaks Chat Completions",
          all(q.protocol == "chat" for k, q in API.PRESETS.items() if k != PID))
    check("its short name is claude", API.BY_SHORT.get("claude") == PID)
    check("its key page is Anthropic's own Console",
          p.key_where.startswith("https://platform.claude.com/"), p.key_where)
    check("it says what Anthropic does with what is sent",
          "train" in p.privacy and "30 days" in p.privacy, p.privacy)
    check("the cap field is max_tokens, with thinking counted inside it",
          p.cap_field == "max_tokens" and p.reasoning == "inside")
    check("its key is kept under its own Credential Manager name",
          API.KEY_TARGETS[PID] == "Jarvis Backend/Anthropic API key")
    check("the default model has Anthropic's own price ($4 in, $20 out)",
          API.DEFAULT_PRICES.get((PID, "claude-opus-5-6")) == (4.00, 20.00))
    check("the cheaper Claude models are priced too",
          API.DEFAULT_PRICES.get((PID, "claude-sonnet-5-6")) == (2.00, 10.00)
          and API.DEFAULT_PRICES.get((PID, "claude-haiku-5-5")) == (0.10, 0.50))


def t_off_until_a_key():
    saved = API.key_saved
    API.key_saved = lambda pid: False
    try:
        why = API.ready_for(PID)
    finally:
        API.key_saved = saved
    check("with no key saved it cannot be used, and says the one line that fixes it",
          "No Anthropic API key" in why and "key claude" in why, why)


def t_request():
    req = _bot()._request([{"role": "system", "content": "Be brief."},
                           {"role": "user", "content": "What is 2+2?"}])
    body = json.loads(req.data.decode("utf-8"))
    headers = {k.lower(): v for k, v in req.header_items()}
    check("the request goes to /v1/messages on the pinned host",
          req.full_url == "https://api.anthropic.com/v1/messages", req.full_url)
    check("the key goes in x-api-key, with the API version",
          headers.get("x-api-key") == FAKE_KEY
          and headers.get("anthropic-version") == API.ANTHROPIC_VERSION, sorted(headers))
    check("no Authorization header carries the key", "authorization" not in headers)
    check("the system message goes in `system`, not in the messages",
          body.get("system") == "Be brief."
          and body.get("messages") == [{"role": "user", "content": "What is 2+2?"}], body)
    check("the cap is sent as max_tokens", body.get("max_tokens") == 1200, body)
    check("nothing else is sent (no temperature, stream, tools or fallback)",
          set(body) == {"model", "max_tokens", "messages", "system"}, sorted(body))
    bot = _bot()
    bot._cap = 0
    body = json.loads(bot._request([{"role": "user", "content": "hi"}]).data)
    check("with no cap worked out, the most an answer may be is still sent",
          body.get("max_tokens") == API.MOST_REPLY_TOKENS and "system" not in body, body)


def t_reply():
    bot = _bot()
    text = bot._parse(_reply(), [{"role": "user", "content": "q"}])
    check("the answer is the text blocks only (thinking never shown)",
          text == "Here is the answer.", text)
    use = bot.usage()
    check("its tokens are counted", use.get("prompt_tokens") == 100
          and use.get("completion_tokens") == 40, use)
    check("and priced against the money limit", float(use.get("dollars") or 0) > 0, use)
    bot = _bot()
    bot._parse(_reply(cache_read_input_tokens=50, cache_creation_input_tokens=25),
               [{"role": "user", "content": "q"}])
    check("cache tokens count as input (the cautious direction for a limit)",
          bot.usage().get("prompt_tokens") == 175, bot.usage())
    bot = _bot()
    bot._parse(_reply(stop="max_tokens"), [{"role": "user", "content": "q"}])
    check("a max_tokens stop is the shared cut-off", bot.cut_off() is True)
    bot = _bot()
    try:
        bot._parse(_reply(text="", stop="refusal"), [{"role": "user", "content": "q"}])
        got = None
    except API.ApiUnavailable as exc:
        got = exc
    check("a refusal ends in plain words, never as an answer",
          got is not None and got.code == "refused" and "declined" in got.owner_words,
          getattr(got, "owner_words", got))
    check("and it is still counted, because it is billed",
          bot.usage().get("completion_tokens") == 40, bot.usage())
    bot = _bot()
    try:
        bot._parse(b'{"type": "error", "error": {"type": "overloaded_error"}}', [])
        got = None
    except API.ApiUnavailable as exc:
        got = exc
    check("an error body is unreadable, never an answer",
          got is not None and got.code == "unreadable", got)


def t_whole_send():
    seen = []

    def fake(req, timeout):
        seen.append(req.full_url)
        return 200, {}, _reply("Four.")

    old = API._HTTP
    API._HTTP = fake
    old_gate = API._egress_refusal
    API._egress_refusal = lambda *a, **k: ""
    try:
        got = _bot()._post([{"role": "user", "content": "What is 2+2?"}])
    finally:
        API._HTTP = old
        API._egress_refusal = old_gate
    check("a whole send goes to the Messages API once and reads the answer",
          got == "Four." and seen == ["https://api.anthropic.com/v1/messages"], (got, seen))
    calls = []
    API._HTTP = lambda req, t: calls.append(req) or (200, {}, _reply())
    API._egress_refusal = lambda *a, **k: "blocked by the gate"
    try:
        _bot()._post([{"role": "user", "content": "q"}])
        why = ""
    except API.ApiUnavailable as exc:
        why = exc.code
    finally:
        API._HTTP = old
        API._egress_refusal = old_gate
    check("the egress gate still decides before any socket", why == "egress_blocked"
          and not calls, (why, calls))


def t_no_lane():
    check("a cloud lane cannot be sent to Claude's API", API.lane_speaks_chat(PID) is False)
    check("every other service can carry a lane",
          all(API.lane_speaks_chat(k) for k in API.PRESETS if k != PID))
    old = API._chosen_service
    API._chosen_service = lambda: (PID, "claude-opus-5-6")
    try:
        state = API.lane_state("jarvis-escalate")
        how = API.cloud_lane("jarvis-escalate")
        status = API.lane_status()
    finally:
        API._chosen_service = old
        API.lane_state("")
    check("while Claude is chosen, the chat's lane has no address and no key",
          state["url"] == "" and state["key"] == "" and how is None, state)
    check("and says why, in plain words",
          "quick cloud answers" in state["problem"], state["problem"])
    check("the status shows the lane as not ready",
          all(not r["ready"] for r in status["lanes"]), status["lanes"])


def t_code_route():
    check("Claude's own API is a code route",
          CK.ROUTES.get("anthropic_direct", ("",))[0] == PID, CK.ROUTES)
    check("its words say no training and 30 days",
          "no training" in CK.ROUTES["anthropic_direct"][1]
          and "30 days" in CK.ROUTES["anthropic_direct"][1])
    check("the default code route is unchanged", CK.DEFAULT_ROUTE == "openrouter_zdr")


def t_mentions():
    import jarvis_quick as Q
    for text in ("use claude to review this", "use claude for this question"):
        check(f"{text!r} is not a service switch", Q._cloud_provider_prompt(text) is None)
    for text in ("switch to claude", "use claude as my cloud provider",
                 "set my cloud service to anthropic"):
        got = Q._cloud_provider_prompt(text)
        check(f"{text!r} asks to switch to Claude (one card asks first)",
              got is not None and got.name == "cloud_provider_choose"
              and got.f.get("pid") == PID, got)


def t_desktop_and_twins():
    rs = (REPO / "jarvis-desktop" / "src-tauri" / "src" / "token_store.rs").read_text(
        encoding="utf-8")
    check("the desktop can save a Claude key", '("claude", "Anthropic")' in rs)
    js = (REPO / "jarvis-desktop" / "src" / "chatbot-api-keys.js").read_text(encoding="utf-8")
    check("the desktop key page lists Claude", '"claude",' in js
          and "https://platform.claude.com/keys/api-keys" in js)
    for name in ("jarvis_chatbot_api.py", "jarvis_cloud_kinds.py", "jarvis_quick.py",
                 "jarvis_cloud_settings.py", "jarvis_auto_router.py"):
        check(f"{name} and its twin are identical",
              (HERE / name).read_bytes() == (REPO / "jarvis-backend" / name).read_bytes())


TESTS = [t_preset, t_off_until_a_key, t_request, t_reply, t_whole_send, t_no_lane,
         t_code_route, t_mentions, t_desktop_and_twins]


def main() -> int:
    for fn in TESTS:
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(f"{fn.__name__} raised")
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
