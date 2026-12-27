"""test_chatbot_more.py - the 2026-12-26 chatbot additions, with no browser and
no network: more official routes (Gemini, Poe, your own address, "Sign in with
ChatGPT"), teaching Atlas a website, the terms warning, and "ask Gemini ..."
from chat.

    python3 backend/test_chatbot_more.py
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import random
import sys
import tempfile
import threading
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-chatbot-more-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(_TMP)

import jarvis_chatbot as CB                     # noqa: E402
import jarvis_chatbot_api as API                # noqa: E402
import jarvis_chatbot_ask as ASK                # noqa: E402
import jarvis_chatbot_chatgpt_plan as PLAN      # noqa: E402
import jarvis_chatbot_taught as TAUGHT          # noqa: E402
import jarvis_chatbot_terms as TERMS            # noqa: E402
import jarvis_chatbot_web as W                  # noqa: E402
import jarvis_egress_gate as GATE               # noqa: E402
import jarvis_quick as Q                        # noqa: E402
import jarvis_token_store as TOKENS             # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"ok   {name}")
    else:
        FAIL += 1
        print(f"FAIL {name} {detail!r}"[:600])


class Verdict:
    def __init__(self, ok):
        self.allowed, self.outcome = ok, "approved" if ok else "denied"


# ---- the official services ---------------------------------------------------

def t_new_services():
    for pid, host in (("gemini_api", "generativelanguage.googleapis.com"),
                      ("poe_api", "api.poe.com")):
        info = CB.ADAPTERS.get(pid)
        check(f"{pid}: listed as an API route on {host}",
              info is not None and info.kind == "api" and info.host == host)
    check("Gemini's card says the free tier is used by Google",
          "FREE" in CB.ADAPTERS["gemini_api"].card_note)
    check("Gemini's default model has a price, the higher 2027 one",
          API.DEFAULT_PRICES[("gemini_api", "gemini-3.8-flash")] == (1.50, 7.50))
    check("Poe has no guessed dollar price",
          not any(k[0] == "poe_api" for k in API.DEFAULT_PRICES))
    check("neither new route carries a terms warning",
          not CB.ADAPTERS["gemini_api"].terms and not CB.ADAPTERS["poe_api"].terms)


def t_custom_address():
    good = API.custom_preset({"custom_api_url": "https://api.example.com/v1/",
                              "custom_api_name": "Example"})
    check("an https address becomes a service named for it",
          good is not None and good.host == "api.example.com" and good.base_url
          == "https://api.example.com/v1" and good.name == "Example (your own address)")
    check("its key is kept under the HOST, so it never goes to another one",
          good is not None and good.company == "Custom api.example.com")
    for bad in ("", "http://api.example.com/v1", "https://user:pw@example.com",
                "https://api.openai.com/v1", "https://x.example.com/v1?key=1",
                "ftp://example.com", "https://example.com:abc"):
        check(f"refused as a custom address: {bad!r}",
              API.custom_preset({"custom_api_url": bad}) is None)
    check("with nothing in the settings file, there is no custom service",
          "custom_api" not in API.PRESETS)


# ---- Sign in with ChatGPT ------------------------------------------------------

class FakeStore:
    def __init__(self):
        self.value = None

    def read(self):
        return self.value

    def write(self, v):
        self.value = v

    def delete(self):
        had, self.value = self.value is not None, None
        return had


def _prime(rng, bits):
    while True:
        n = rng.getrandbits(bits) | (1 << (bits - 1)) | 1
        d, r = n - 1, 0
        while d % 2 == 0:
            d, r = d // 2, r + 1
        for a in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
            x = pow(a, d, n)
            if x in (1, n - 1):
                continue
            for _ in range(r - 1):
                x = x * x % n
                if x == n - 1:
                    break
            else:
                break
        else:
            return n


def _b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


_RNG = random.Random(7)
_P, _Q = _prime(_RNG, 512), _prime(_RNG, 512)
_N, _E = _P * _Q, 65537
_D = pow(_E, -1, (_P - 1) * (_Q - 1))
_KEYS = [{"kid": "k1", "kty": "RSA", "n": _b64(_N.to_bytes(128, "big")),
          "e": _b64(_E.to_bytes(3, "big"))}]


def _id_token(claims, *, kid="k1", alg="RS256"):
    head = _b64(json.dumps({"alg": alg, "kid": kid}).encode())
    body = _b64(json.dumps(claims).encode())
    signed = f"{head}.{body}".encode()
    tail = PLAN._SHA256_DER + hashlib.sha256(signed).digest()
    block = b"\x00\x01" + b"\xff" * (128 - len(tail) - 3) + b"\x00" + tail
    sig = pow(int.from_bytes(block, "big"), _D, _N).to_bytes(128, "big")
    return f"{head}.{body}.{_b64(sig)}"


def t_id_token():
    claims = {"iss": PLAN.ISSUER, "aud": "cid", "exp": 2000, "nonce": "n1", "sub": "u1"}
    good = PLAN.check_id_token(_id_token(claims), client_id="cid", nonce="n1", keys=_KEYS,
                               now=1000)
    check("a signed ID token with the right claims is accepted", good["sub"] == "u1")
    bad = [("another audience", dict(claims, aud="x"), {}),
           ("another issuer", dict(claims, iss="https://evil.example"), {}),
           ("another nonce", dict(claims, nonce="n2"), {}),
           ("an expired one", dict(claims, exp=1), {}),
           ("an unsigned algorithm", claims, {"alg": "none"}),
           ("an unknown key", claims, {"kid": "k2"})]
    for why, c, head in bad:
        try:
            PLAN.check_id_token(_id_token(c, **head), client_id="cid", nonce="n1",
                                keys=_KEYS, now=1000)
            check(f"refused: {why}", False)
        except PLAN.PlanUnavailable:
            check(f"refused: {why}", True)
    tampered = _id_token(claims).split(".")
    tampered[1] = _b64(json.dumps(dict(claims, sub="u2")).encode())
    try:
        PLAN.check_id_token(".".join(tampered), client_id="cid", nonce="n1", keys=_KEYS,
                            now=1000)
        check("refused: a changed body under the old signature", False)
    except PLAN.PlanUnavailable:
        check("refused: a changed body under the old signature", True)


def _sse(*events):
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


def t_sign_in_then_talk():
    store = FakeStore()
    TOKENS._STORE_FACTORY = lambda target: store
    old_http, old_gate = PLAN._HTTP, PLAN._egress_refusal
    PLAN._egress_refusal = lambda url, payload: ""
    seen, state = [], {}
    try:
        def http(req, timeout):
            seen.append((req.full_url, req.data, dict(req.header_items())))
            url = req.full_url
            if url == PLAN.TOKEN_URL:
                form = dict(urllib.parse.parse_qsl(req.data.decode()))
                state.setdefault("forms", []).append(form)
                if form["grant_type"] == "authorization_code":
                    claims = {"iss": PLAN.ISSUER, "aud": "client-1", "exp": 2 ** 33,
                              "nonce": state["nonce"], "sub": "user-1"}
                    return 200, json.dumps({
                        "access_token": "access-aaaaaaaa", "refresh_token": "refresh-1111",
                        "expires_in": 3600, "scope": PLAN.SCOPES,
                        "id_token": _id_token(claims)}).encode()
                return 200, json.dumps({"access_token": "access-bbbbbbbb",
                                        "refresh_token": "refresh-2222",
                                        "expires_in": 3600}).encode()
            if url == PLAN.DISCOVERY_URL:
                return 200, json.dumps({"jwks_uri": PLAN.ISSUER + "/keys"}).encode()
            if url == PLAN.ISSUER + "/keys":
                return 200, json.dumps({"keys": _KEYS}).encode()
            if url == PLAN.MODELS_URL:
                return 200, json.dumps({"models": [
                    {"slug": "hidden", "visibility": "hide"},
                    {"slug": "plan-model", "visibility": "list"}]}).encode()
            return 200, _sse({"type": "response.output_text.delta", "delta": "Hello "},
                             {"type": "response.output_text.delta", "delta": "there."},
                             {"type": "response.completed"})

        PLAN._HTTP = http

        def browser(url):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
            state["query"], state["nonce"] = q, q["nonce"]
            direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            back = q["redirect_uri"] + "?" + urllib.parse.urlencode(
                {"code": "code-1", "state": q["state"], "client_id": "client-1"})
            threading.Thread(target=lambda: direct.open(back, timeout=5).read(),
                             daemon=True).start()

        said = []
        check("not signed in: ready() says the one line", PLAN.ready() == PLAN.NOT_SIGNED_IN)
        code = PLAN.sign_in(out=said.append, open_browser=browser, wait=20)
        check("sign-in succeeds through the loopback callback", code == 0, said)
        q = state.get("query", {})
        check("the first sign-in registers Atlas as its own app, on this PC's loopback",
              q.get("client_id") == PLAN.FIRST_CLIENT and q.get("agent_name_hint") == "Atlas"
              and q.get("redirect_uri", "").startswith("http://127.0.0.1:")
              and q.get("code_challenge_method") == "S256")
        kept = json.loads(store.value or "{}")
        check("kept: client id, refresh token, account id and host id - no access token",
              set(kept) == {"client_id", "host_id", "sub", "refresh_token"}
              and kept["client_id"] == "client-1", kept)
        check("signed in: ready() is quiet", PLAN.ready() == "")

        PLAN._ACCESS.update(token="", until=0.0)
        a = PLAN.PlanChatbot()
        a.open()
        check("open() refreshes, keeps the NEW refresh token, and picks a listed model",
              a.model == "plan-model" and json.loads(store.value)["refresh_token"]
              == "refresh-2222")
        a.send("What is 2 plus 2?")
        reply = None
        for _ in range(100):
            reply = reply or a.read_reply(0.1)
        check("the streamed answer comes back whole", reply == "Hello there.", reply)
        url, data, headers = seen[-1]
        body = json.loads(data)
        check("sent to the Responses API with store off and streaming on",
              url == PLAN.RESPONSES_URL and body["store"] is False and body["stream"] is True
              and body["input"] == [{"role": "user", "content": "What is 2 plus 2?"}]
              and headers.get("Authorization") == "Bearer access-bbbbbbbb")
    finally:
        PLAN._HTTP, PLAN._egress_refusal = old_http, old_gate
        PLAN._ACCESS.update(token="", until=0.0)
        TOKENS._STORE_FACTORY = None


def t_stream_errors():
    for why, events in (("an unfinished stream",
                         [{"type": "response.output_text.delta", "delta": "Half"}]),
                        ("a failed one", [{"type": "response.failed", "response": {"error": {
                            "code": "subscription_sharing_usage_limit_exceeded"}}}])):
        try:
            PLAN.read_stream(_sse(*events))
            check(f"refused: {why}", False)
        except PLAN.PlanUnavailable as exc:
            check(f"refused: {why}", True)
            if "failed" in why:
                check("... and a used-up plan says so", exc.owner_words == PLAN.LIMIT_USED)


def t_gate_plan_claim():
    import jarvis_asks_first as ASKS
    import jarvis_presets as PRESETS
    old = ASKS.lockdown_on, PRESETS.escalate_on
    ASKS.lockdown_on = lambda: False
    PRESETS.escalate_on = lambda: True
    try:
        ok = GATE.check_egress(PLAN.CALLER, PLAN.RESPONSES_URL, "x", "chatbot",
                               local_only=False, plan_usage=PLAN.CALLER)
        check("the plan caller may reach api.openai.com with the switch on", ok.allowed, ok)
        other = GATE.check_egress("jarvis_chatbot_api", PLAN.RESPONSES_URL, "x", "chatbot",
                                  local_only=False, plan_usage="jarvis_chatbot_api")
        check("no other caller can claim it", not other.allowed, other)
        away = GATE.check_egress(PLAN.CALLER, "https://example.com/v1", "x", "chatbot",
                                 local_only=False, plan_usage=PLAN.CALLER)
        check("the claim covers OpenAI's two hosts only", not away.allowed, away)
        PRESETS.escalate_on = lambda: False
        off = GATE.check_egress(PLAN.CALLER, PLAN.RESPONSES_URL, "x", "chatbot",
                                local_only=False, plan_usage=PLAN.CALLER)
        check("the cloud switch off still stops it", not off.allowed, off)
        PRESETS.escalate_on = lambda: True
        ASKS.lockdown_on = lambda: True
        locked = GATE.check_egress(PLAN.CALLER, PLAN.RESPONSES_URL, "x", "chatbot",
                                   local_only=False, plan_usage=PLAN.CALLER)
        check("Lockdown still stops it", not locked.allowed, locked)
    finally:
        ASKS.lockdown_on, PRESETS.escalate_on = old


# ---- the terms warning ---------------------------------------------------------

def _card_note_of(cid):
    info = CB.ADAPTERS[cid]
    return TERMS.card_note(cid, info.card_note, info.terms)


def t_terms_warning():
    for cid, info in CB.ADAPTERS.items():
        if info.kind == "website" and not info.test_only:
            check(f"{cid}: has a terms sentence, inside its card note",
                  bool(info.terms) and info.terms in info.card_note, info.terms)
            check(f"{cid}: has a label", TERMS.label_of(cid, info.kind)
                  in ("forbids", "unsaid", "unchecked"))
    check("an API route is official", TERMS.label_of("gemini_api", "api") == "official")
    old_gate = CB.DEPS.gate
    cards = []
    try:
        CB.DEPS.gate = lambda action, detail, prompt: cards.append((action, detail)) \
            or Verdict(False)
        TERMS.set_warning(False, "chatgpt_web", "ChatGPT", spawn=lambda f: f())
        check("switching a warning off raises one card", len(cards) == 1
              and cards[0][0] == TERMS.ACTION and "ChatGPT" in cards[0][1]["text"])
        check("a no leaves it on", TERMS.warning_on("chatgpt_web"))
        CB.DEPS.gate = lambda action, detail, prompt: Verdict(True)
        TERMS.set_warning(False, "chatgpt_web", "ChatGPT", spawn=lambda f: f())
        check("a yes switches it off, for that chatbot only",
              not TERMS.warning_on("chatgpt_web") and TERMS.warning_on("claude_web"))
        note = _card_note_of("chatgpt_web")
        check("... the sentence leaves the card; the rest stays",
              "OpenAI's terms forbid" not in note and "blocked or closed" in note
              and "captcha" in note, note)
        TERMS.set_warning(False, "all", spawn=lambda f: f())
        check("all of them can be switched off", not TERMS.warning_on("claude_web"))
        TERMS.set_warning(True, "claude_web", everyone=list(CB.ADAPTERS))
        check("one can be switched back on at once, the others stay off",
              TERMS.warning_on("claude_web") and not TERMS.warning_on("grok_web"))
        TERMS.set_warning(True, "all")
        check("all back on at once, no card", TERMS.warning_on("grok_web"))
        TERMS.path().write_text("not json", encoding="utf-8")
        check("an unreadable settings file means the warning is on",
              TERMS.warning_on("chatgpt_web"))
        TERMS.path().unlink()
    finally:
        CB.DEPS.gate = old_gate


# ---- from chat -----------------------------------------------------------------

def t_sentences():
    cases = {
        "ask gemini what is a good pasta recipe": "What is a good pasta recipe",
        "Ask ChatGPT about the Roman Empire": "Tell me about the Roman Empire",
        "ask grok to explain tides": "Explain tides",
        "ask deepseek for a haiku": "Give me a haiku",
        "start a chat with copilot about Excel": "Tell me about Excel",
        "hey atlas, ask le chat what cheese is, please": "What cheese is",
        "ask perplexity: best hikes near Leeds": "Best hikes near Leeds",
        "ask gemini whether cats dream": "Tell me whether cats dream",
    }
    for said, goal in cases.items():
        got = ASK.parse(said)
        check(f"{said!r} sends {goal!r}", got is not None and got["do"] == "ask"
              and got["goal"] == goal, got)
        i = Q.match(said, now=0)
        check(f"... and the chat's fast path takes it", i is not None
              and i.name == "chatbot_ask", None if i is None else i.name)
    check("a question that only ends in \"it\" is still sent",
          (ASK.parse("ask gemini what time is it") or {}).get("goal") == "What time is it")
    for said in ("what did gemini say", "ask gemini", "ask mom what time dinner is",
                 "ask claude to review this", "ask chatgpt about that",
                 "ask claude's opinion", "turn off the sign-in warning"):
        check(f"not a chatbot command: {said!r}", ASK.parse(said) is None, ASK.parse(said))


def t_starting():
    sent = []

    def start(body):
        sent.append(body)
        return 202, {"ok": True}

    old = CB.ADAPTERS["claude_web"], CB.ADAPTERS["anthropic_api"], ASK._cloud_off
    ASK._cloud_off = lambda chatbot: False
    try:
        import dataclasses
        CB.ADAPTERS["claude_web"] = dataclasses.replace(old[0], ready=lambda: "")
        CB.ADAPTERS["anthropic_api"] = dataclasses.replace(old[1], ready=lambda: "")
        said = ASK.handle(ASK.parse("ask claude what jazz is"), start=start)
        check("an official route is used first", sent[-1]["chatbot"] == "anthropic_api", sent)
        check("the answer says a card is up and nothing is sent yet",
              "approval card" in said and "\"What jazz is\"" in said, said)
        ASK.handle(ASK.parse("ask claude on the website what jazz is"), start=start)
        check("\"on the website\" picks the website", sent[-1]["chatbot"] == "claude_web")
        CB.ADAPTERS["anthropic_api"] = dataclasses.replace(old[1], ready=lambda: "no key")
        ASK.handle(ASK.parse("ask claude what jazz is"), start=start)
        check("with no key, the website is used", sent[-1]["chatbot"] == "claude_web")
        CB.ADAPTERS["claude_web"] = dataclasses.replace(old[0], ready=lambda: "Sign in first.")
        n = len(sent)
        said = ASK.handle(ASK.parse("ask claude what jazz is"), start=start)
        check("nothing set up: says how, raises nothing", len(sent) == n
              and "Sign in first." in said, said)
        said = ASK.handle(ASK.parse("ask claude what jazz is"), private=True, start=start)
        check("a private chat starts nothing", len(sent) == n and "private" in said, said)
        ASK._cloud_off = lambda chatbot: True
        CB.ADAPTERS["claude_web"] = dataclasses.replace(old[0], ready=lambda: "")
        said = ASK.handle(ASK.parse("ask claude what jazz is"), start=start)
        check("the cloud switch off: says so, raises nothing",
              len(sent) == n and "cloud switch" in said, said)
    finally:
        CB.ADAPTERS["claude_web"], CB.ADAPTERS["anthropic_api"], ASK._cloud_off = old


def t_other_sentences():
    said = ASK.handle(ASK.parse("teach a chatbot website at https://chat.example.com"))
    check("teaching from chat gives the one line for the PC",
          "py -3 jarvis_chatbot_taught.py teach https://chat.example.com" in said, said)
    said = ASK.handle(ASK.parse("teach a chatbot website at http://chat.example.com"))
    check("... and refuses an address that is not https", "https://" in said
          and "py -3" not in said, said)
    said = ASK.handle(ASK.parse("what do the chatbots' terms say"))
    check("the terms list names what forbids and what is official",
          "The terms forbid it" in said and "An official route" in said
          and "not legal advice" in said, said)
    said = ASK.handle(ASK.parse("turn off the terms warning for gemini"), spawn=lambda f: None)
    check("switching off from chat says a card asks first", "approval card" in said, said)


# ---- teaching a website ----------------------------------------------------------

def t_addresses():
    check("an https site can be taught", TAUGHT.url_problem("https://chat.example.com/c") == "")
    for bad in ("http://chat.example.com", "https://127.0.0.1/", "https://192.168.1.4/",
                "https://localhost/", "https://nas.local/", "https://a:b@example.com",
                "https://example.com:8443/", "file:///etc/passwd", "https://printer/"):
        check(f"refused: {bad}", TAUGHT.url_problem(bad) != "")


def t_selectors():
    def probe_for(good, typed=()):
        return lambda css: {"visible": 1 if css in good else 2, "hit": css in good,
                            "typed": css in typed}

    box = [{"tag": "textarea", "attrs": {"placeholder": "Ask me anything", "id": "r9a8xQ2"},
            "classes": ["css-1abc", "box"]}]
    got = TAUGHT.choose("input", box, probe_for({"textarea[placeholder=\"Ask me anything\"]"}))
    check("the message box is named by a lasting attribute", got
          == "textarea[placeholder=\"Ask me anything\"]", got)
    check("made-up ids and class names are never used",
          not any("r9a8xQ2" in c or "css-1abc" in c for c in TAUGHT.candidates(box[0])),
          TAUGHT.candidates(box[0]))
    button = [{"tag": "button", "attrs": {}, "classes": []},
              {"tag": "form", "attrs": {}, "classes": ["composer"]}]
    got = TAUGHT.choose("send", button, probe_for({"form.composer button"}))
    check("a bare button is named inside its form", got == "form.composer button", got)
    chain = [{"tag": "p", "attrs": {}, "classes": [], "typed": False},
             {"tag": "div", "attrs": {}, "classes": ["md"], "typed": False},
             {"tag": "div", "attrs": {"data-role": "assistant"}, "classes": ["msg"],
              "typed": False},
             {"tag": "div", "attrs": {}, "classes": ["chat"], "typed": True}]
    got = TAUGHT.choose("reply", chain, lambda css: {
        "visible": 3, "hit": True, "typed": css == "div.msg"})
    check("the answer is named by its whole bubble, never one that holds what was typed",
          got == "div[data-role=\"assistant\"]", got)
    check("nothing that fits: nothing is guessed",
          TAUGHT.choose("reply", chain, lambda css: {"hit": True, "typed": True}) == "")


class FakePage:
    """Just enough of a page for teach(): each click 'lands' on a scripted chain."""

    def __init__(self, chains, url):
        self.chains, self.url, self.role = dict(chains), url, ""

    def evaluate(self, js, arg=None):
        if js == TAUGHT.PICK_JS:
            self.role = arg[1]
            return None
        if js == TAUGHT.PROBE_JS:
            return {"visible": 1, "hit": True, "typed": False}
        return self.chains.get(self.role)

    def locator(self, css):
        class L:
            first = None
        return L()


class FakeAdapter:
    def __init__(self, page):
        self._page, self.profile = page, None

    def open(self):
        pass

    def close(self):
        pass

    def _call(self, fn, timeout):
        return fn()

    def _page_alive(self):
        return True

    def _input_text(self, box):
        return "Say the word banana"


def t_teach():
    chains = {"input": [{"tag": "textarea", "attrs": {"name": "q"}, "classes": []}],
              "send": [{"tag": "button", "attrs": {"aria-label": "Send"}, "classes": [],
                        "label": "Send"}],
              "reply": [{"tag": "div", "attrs": {"data-role": "bot"}, "classes": [],
                         "typed": False}]}
    page = FakePage(chains, "https://chat.example.com/")
    checked = []
    old_check = W.self_check
    W.self_check = lambda site, cls, **kw: checked.append((site, cls)) or 0
    said = []
    try:
        code = TAUGHT.teach("https://chat.example.com/", "Example Chat", out=said.append,
                            ask=lambda p: "", make_adapter=lambda site: FakeAdapter(page),
                            wait=2.0)
        check("teaching ends with the site's own self-check", code == 0 and len(checked) == 1,
              said)
        saved = json.loads(TAUGHT.path().read_text(encoding="utf-8"))["sites"][0]
        check("kept: the name, address and three selectors only",
              set(saved) == {"name", "start_url", "input", "send", "reply", "taught_on",
                             "checked"} and saved["checked"] is True
              and saved["input"] == "textarea[name=\"q\"]", saved)
        info = CB.ADAPTERS.get("site_example_chat")
        check("it joins the chatbot list as a website on its one host",
              info is not None and info.kind == "website" and info.host == "chat.example.com")
        check("its card warns that nobody checked its terms",
              info is not None and "Nobody has checked Example Chat's terms" in info.card_note
              and TERMS.label_of("site_example_chat", "website") == "unchecked")
        check("chat can ask it by name",
              (ASK.parse("ask Example Chat what time is") or {}).get("name") == "Example Chat")
        a = info.factory()
        check("it is driven by the shared visible-window base, opening nothing yet",
              isinstance(a, W.WebAdapter) and a._ctx is None and a.chat_hosts
              == ("chat.example.com",))
        a.close()
        said2 = ASK.handle(ASK.parse("forget the example chat chatbot"))
        check("forgetting it is at once", "Forgot Example Chat" in said2
              and "site_example_chat" not in CB.ADAPTERS and not TAUGHT.load(), said2)

        W.self_check = lambda site, cls, **kw: 1
        TAUGHT.teach("https://chat.example.com/", "Example Chat", out=said.append,
                     ask=lambda p: "", make_adapter=lambda site: FakeAdapter(page), wait=2.0)
        why = CB.ADAPTERS["site_example_chat"].ready()
        check("a site that fails its check is never used", "has not passed its check" in why, why)
        TAUGHT.forget("example chat")

        page.chains["send"][0]["label"] = "Buy credits"
        said.clear()
        code = TAUGHT.teach("https://chat.example.com/", "Example Chat", out=said.append,
                            ask=lambda p: "", make_adapter=lambda site: FakeAdapter(page),
                            wait=2.0)
        check("a button that pays is never taken as the send button",
              code == 1 and not TAUGHT.load(), said)
    finally:
        W.self_check = old_check
    said.clear()
    code = TAUGHT.teach("https://chatgpt.com/", out=said.append, ask=lambda p: "",
                        make_adapter=lambda site: None)
    check("a chatbot Atlas already knows is not taught again",
          code == 1 and "already knows ChatGPT" in said[0], said)


def t_no_tricks():
    words = ("stealth", "webdriver", "user_agent", "capsolver", "2captcha", "socks5",
             "headless=True")
    for f in ("jarvis_chatbot_taught.py", "jarvis_chatbot_chatgpt_plan.py",
              "jarvis_chatbot_ask.py", "jarvis_chatbot_terms.py"):
        src = (HERE / f).read_text(encoding="utf-8").lower()
        found = [w for w in words if w.lower() in src]
        check(f"{f}: no hiding, proxy or captcha-solving code", not found, found)


def main() -> int:
    for t in (t_new_services, t_custom_address, t_id_token, t_sign_in_then_talk,
              t_stream_errors, t_gate_plan_claim, t_terms_warning, t_sentences, t_starting,
              t_other_sentences, t_addresses, t_selectors, t_teach, t_no_tricks):
        print(f"\n== {t.__name__}")
        try:
            t()
        except Exception as exc:
            import traceback
            traceback.print_exc()
            check(f"{t.__name__} ran", False, repr(exc))
    print(f"\n{PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
