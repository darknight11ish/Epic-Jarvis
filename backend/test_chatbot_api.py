"""test_chatbot_api.py - the chatbot driver's API adapters
(jarvis_chatbot_api.py): ChatGPT, DeepSeek, Mistral, Grok, OpenRouter and
Groq through each company's OpenAI-style API, with a key saved on this PC.

    python3 backend/test_chatbot_api.py

The owner's decision (CLAUDE.md, "The chatbot driver becomes versatile",
2026-09-28): one adapter speaking the common OpenAI-style API; keys under
rule 3 (never logged, sent only to the one service they belong to, never in
plain text on disk); each host a named way out.

What this proves, against a FAKE OpenAI-style server on 127.0.0.1 (each
preset pointed at it), a second fake server a redirect points to, fake
Credential Manager stores, the REAL jarvis_chatbot core, jarvis_router,
jarvis_search, jarvis_mail_mask, jarvis_task_control and jarvis_stop_all:

  - six presets, each its own chatbot id, kind "api", https, its own
    Credential Manager entry; the card names the service, host and model and
    says it costs money, how much of the monthly limit is left ("about") -
    and says nothing of captchas;
  - no key: ready=False with the one PowerShell line, refused before any
    card; a store that cannot be read says so; the command line saves and
    forgets a key without ever printing it;
  - the key goes in the Authorization header to the pinned host only; the
    address check refuses another host, another port, plain http and a user
    name; a redirect is refused and the redirect target receives nothing;
  - the key is never in a log line (logging captured at DEBUG), stdout, the
    audit, the session view, the transcript or an error's words;
  - 429: one retry after a short Retry-After, never two; a long Retry-After
    is not retried at all; 5xx, 401, 402, 404, a timeout, an unreadable or
    empty answer each end with plain words and no retry;
  - usage (tokens) is recorded from every answer and shown in the session;
  - the conversation history is resent each time (the API has no memory);
  - a whole core session through the adapter: the core's last check still
    runs before every send - a planted secret, a planted saved fact and a
    goal with a secret never reach the server;
  - close() stops a retry wait at once; the module is shipped;
  - THE MONEY LIMIT (the owner's decision of 2026-09-28): no limit means not
    ready; spending counted per calendar month from each answer's `usage`
    and the price list, into a file with numbers only (never the key); the
    month rolls over; a reached limit refuses before any card; the worst
    case of the next message is checked before it is sent; OpenRouter's own
    reported cost is used when present; a price corrected on the command
    line is used; a model with no price is refused; an unreadable money file
    fails closed; the card shows "About $X of $Y left"; in a comparison the
    API chatbot near its limit drops out and the other carries on;
  - THE HARD STOP (the owner's decision of 2026-09-28, "make it a hard stop
    too"): each service's own name for the answer-length cap - all six,
    including DeepSeek's max_tokens, checked 2026-10-06 in DeepSeek's own API
    reference; every request carries it; it shrinks
    as the month's spending grows, and the month never passes the limit as
    far as the service counts; a message that cannot pay for even a short
    answer is refused in the existing words; an answer the cap cut short is
    marked cut_off with the shared note; a service whose hidden reasoning the
    cap may not cover is still guarded by the worst-case check (with room for
    it); the key is never in a log, the session view or the money file.
  - THE ONE EGRESS GATE (2026-11-16): `jarvis_egress_gate.check_egress` is the
    single place that decides whether a request may leave this PC. All nine of
    its answers are driven here, in this suite's own temp settings folder
    (never the owner's): a loopback address is always allowed and needs no
    file; anything else needs the standing cloud switch on, Lockdown off and
    the month's money cap not reached; a file that cannot be read refuses; and
    a reader that blows up is a refusal, not an exception. The adapter asks it
    about the exact address the socket will open, BEFORE that socket: a
    refusal ends the conversation as `egress_blocked` in the gate's own words
    and nothing reaches the server, while a loopback endpoint still sends.
  - THE CHECKER THAT KEEPS IT THAT WAY: `tools/check_egress_gate.py` is a
    CENSUS of every file that names an outbound host in REAL CODE: each mention
    must either ask the gate in code or be on the allow-list with a written
    reason (and each allow-list path also covers its byte-identical base copy).
    Since 2026-11-18 it walks `ast`, so a host named only in a docstring or a
    `#` comment is documentation and is not counted - see
    `backend/test_egress_gate_checker.py`. This suite proves it is wired into
    CI's `audit` job and that it exits 0 on this tree - a checker nobody runs is
    exactly the failure the gate exists to prevent.
  - THE BROWSER EXCEPTION IS NAMED, NOT GENERAL (2026-11-16): a chatbot web
    page has no API key and no monthly cap on this PC, so the gate takes ONE
    claim, `no_money_cap`, and only from the caller named in
    `NO_MONEY_CAP_CALLERS` (`jarvis_chatbot_web`), only for an address that
    belongs to no service here, and never past Lockdown, the standing cloud
    switch or a real cap. Driven below, including every way to try to take it
    from somewhere else.
  - THE CLOUD ESCALATION LANE (docs/ACCOUNT-KEYS-DESIGN.md part C,
    2026-10-06): a lane name such as `jarvis-escalate` resolves to a real
    service and model through `cloud_lane()`; it is None - so nothing is sent
    and nothing is spent - unless a key is saved, the model has a price and
    the month's limit can pay for the message; DeepSeek's default model and
    its worst-case prices are the ones its own page names.

No pytest. The only sockets are to the two fake servers on 127.0.0.1.
"""
from __future__ import annotations

import contextlib
import http.server
import io
import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO, SHIPPED, require_shipped  # noqa: E402

require_shipped("jarvis_chatbot.py", "jarvis_chatbot_api.py", "jarvis_token_store.py",
                "jarvis_local_http.py", "jarvis_task_control.py", "jarvis_stop_all.py",
                "jarvis_search.py", "jarvis_mail_mask.py", "rebuilt/jarvis_router.py",
                "jarvis_egress_gate.py", "jarvis_chatbot_web.py")
if str(HERE / "rebuilt") not in sys.path:
    sys.path.insert(1, str(HERE / "rebuilt"))

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-chatbot-api-"))
#: jarvis_presets reads the standing cloud switch from this variable (it does
#: not read the fake framework's CONFIG_DIR), so the whole suite is pointed at
#: the same temp folder as everything else: the gate must never read the
#: owner's real ~/.openjarvis in a test.
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP)
CFG: dict = {}
TIERS: dict = {}
fw = types.ModuleType("jarvis_framework")
fw.CONFIG_DIR = _TMP
fw.LOG_DIR = _TMP
fw.load_framework = lambda: {"chatbot": CFG}
fw.audit_log = lambda *a, **k: None
fw.action_tier = lambda action: TIERS.get(action, "ask")
sys.modules["jarvis_framework"] = fw

import jarvis_token_store as TS  # noqa: E402
import jarvis_task_control as TC  # noqa: E402
import jarvis_chatbot as CB  # noqa: E402
import jarvis_chatbot_api as API  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


# --------------------------------------------------------------------------
#   Fakes. Secrets built by joining strings, as test_reach.py does.
# --------------------------------------------------------------------------

KEY = "sk-" + "proj-" + "FAKEkeyForJarvisTests" + "0123456789"
OTHER_KEY = "gsk_" + "FAKEgroqKey" + "9876543210"
FAKE_GITHUB = "gh" + "p_" + "Fak3" + "0123456789abcdefghijklmnopqrstuv"
SISTER = "Zyl" + "vana"
FACTS = [f"The owner's sister is called {SISTER}"]
GOAL = "Find out how to keep houseplants alive in a flat that gets very little light."

STORE: dict = {}


class FakeStore:
    def __init__(self, target):
        self.target = target

    def read(self):
        return STORE.get(self.target)

    def write(self, value):
        STORE[self.target] = value

    def delete(self):
        return STORE.pop(self.target, None) is not None


class BrokenStore:
    def __init__(self, target):
        pass

    def read(self):
        raise TS.StoreError("reading failed (Windows error 5)")


def use_store(factory=FakeStore):
    TS._STORE_FACTORY = factory


use_store()


class Server:
    """An OpenAI-style server on 127.0.0.1. `script` is a list of
    (status, headers, body) answers used in order (the last repeats), or
    None for the default: a plain reply with usage."""

    def __init__(self):
        self.requests: list = []
        self.script: list = []
        self.delay = 0.0
        self.n = 0
        #: Like a real service, write no more than the cap a request sent
        #: (max_completion_tokens or max_tokens): a scripted answer longer
        #: than it comes back cut to the cap, finish_reason "length".
        self.obey = True
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _answer(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                outer.requests.append({"path": self.path, "method": self.command,
                                       "headers": dict(self.headers.items()),
                                       "body": raw.decode("utf-8", "replace")})
                outer.n += 1
                if outer.delay:
                    time.sleep(outer.delay)
                if outer.script:
                    status, headers, body = outer.script[min(outer.n, len(outer.script)) - 1]
                else:
                    status, headers, body = 200, {}, reply_body(
                        REPLIES[(outer.n - 1) % len(REPLIES)])
                if outer.obey and isinstance(body, dict):
                    body = obey_cap(body, raw)
                data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
                try:
                    self.send_response(status)
                    for k, v in headers.items():
                        self.send_header(k, v)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            do_POST = _answer
            do_GET = _answer

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def url(self, path="/v1"):
        return f"http://127.0.0.1:{self.port}{path}"

    def reset(self):
        self.requests.clear()
        self.script = []
        self.delay = 0.0
        self.n = 0
        self.obey = True


def obey_cap(body: dict, raw: bytes) -> dict:
    """The answer a real service would send under the request's cap."""
    try:
        req = json.loads(raw.decode("utf-8"))
    except ValueError:
        return body
    cap = req.get("max_completion_tokens", req.get("max_tokens"))
    use = body.get("usage")
    if not isinstance(cap, int) or not isinstance(use, dict) \
            or not isinstance(use.get("completion_tokens"), int) \
            or use["completion_tokens"] <= cap:
        return body
    body = json.loads(json.dumps(body))
    body["usage"]["completion_tokens"] = cap
    body["usage"]["total_tokens"] = body["usage"].get("prompt_tokens", 0) + cap
    for c in body.get("choices") or []:
        c["finish_reason"] = "length"
    return body


REPLIES = [
    "Snake plants, ZZ plants and pothos tolerate dim corners remarkably well.",
    "Horticultural extension services publish guidance about sansevieria resilience.",
    "Grow lamps deliver consistent spectrum; windowsills vary seasonally.",
    "Chlorosis follows reduced photosynthesis when chlorophyll production drops.",
    "Reduce frequency during dormancy; check substrate moisture first.",
]


def reply_body(text, prompt=11, completion=7):
    return {"id": "x", "object": "chat.completion",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": prompt, "completion_tokens": completion,
                      "total_tokens": prompt + completion}}


SRV = Server()
ELSEWHERE = Server()
ORIGINAL = dict(API.PRESETS)

#: The real, unpointed DeepSeek base URL, kept aside because `point_all()`
#: sends every preset (this one included) at the fake server. The cloud-lane
#: checks below have to name what the lane really resolves to on the owner's
#: PC, and the fake base URL is what the tests deliberately replace it with.
DEEPSEEK_URL = "https://api.deepseek.com"


def point_all(limit=100.0):
    """Every preset at the fake server; each keeps its own id and key entry,
    and a monthly money limit of `limit` dollars (a limit comes first)."""
    API._TEST_LOOPBACK_OK = True
    for pid in API.PRESETS:
        API.point_at(pid, SRV.url())
        if limit is not None:
            API.set_limit(pid, limit)


#: 15 September 2026, midday, this machine's local time: the tests' "now".
MID_SEPT = time.mktime((2026, 9, 15, 12, 0, 0, 0, 0, -1))


def restore():
    API._TEST_LOOPBACK_OK = False
    for pid, p in ORIGINAL.items():
        API.PRESETS[pid] = p
    API._reset_models_for_tests()


def clean():
    CB._reset_for_tests()
    with TC._lock:
        TC._running.clear()
        TC._paused.clear()
        TC._signals.clear()
        TC._notes.clear()
        TC._resuming.clear()
    SRV.reset()
    ELSEWHERE.reset()
    STORE.clear()
    CFG.clear()
    TIERS.clear()
    CARDS.clear()
    AUDIT.clear()
    use_store()
    restore()
    API._now = lambda: MID_SEPT
    for f in (API.money_path(), API.money_path().with_name(API.MONEY_FILE + ".tmp")):
        try:
            f.unlink()
        except FileNotFoundError:
            pass
    for name in ("escalate-cloud.json", "lockdown.json"):
        try:
            (_TMP / name).unlink()
        except FileNotFoundError:
            pass


def wait_reply(a, most=15.0):
    end = time.time() + most
    while time.time() < end:
        got = a.read_reply(0.2)
        if got is not None:
            return got
    return None


def expect_error(a, most=15.0):
    try:
        wait_reply(a, most)
    except API.ApiUnavailable as exc:
        return exc
    return None


# ---- the core's fakes (the same shape test_chatbot.py uses) ----------------

class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = float(t)

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += max(0.0, float(s))


class Verdict:
    def __init__(self, allowed, outcome, tier="ask"):
        self.allowed, self.outcome, self.tier = allowed, outcome, tier


CARDS: list = []
AUDIT: list = []


def approve(action, detail, prompt):
    CARDS.append((action, detail, prompt))
    return Verdict(True, "approved")


QUESTIONS = ["Which plants cope best with a north-facing window?",
             "What sources support the claim about snake plants?",
             "How does a grow lamp compare with moving plants closer to glass?",
             "Why do leaves turn yellow in low light?",
             "How often should watering happen in winter?"]


class Model:
    def __init__(self, moves=None):
        self.moves, self.n = moves, 0

    def __call__(self, url, body):
        if body.get("format") == CB.SUMMARY_SCHEMA:
            return {"message": {"content": json.dumps(
                {"answer": "Use low-light plants.", "claims": [], "open": []})}}
        self.n += 1
        mv = self.moves(self.n) if callable(self.moves) else None
        if mv is None:
            mv = {"move": "deeper", "message": QUESTIONS[(self.n - 1) % len(QUESTIONS)],
                  "reason": "", "notes": f"note {self.n}"}
        return {"message": {"content": json.dumps(mv)}, "done_reason": "stop"}


def deps(model=None, facts=None):
    clock = Clock()
    return CB.Deps(model=model or Model(),
                   saved_facts=lambda m: list(FACTS if facts is None else facts),
                   names_for_facts=lambda f: {}, owner_busy=lambda: False,
                   second_lane=lambda: None, full_version_on=lambda: False,
                   main_lane=lambda: ("http://127.0.0.1:11434", "jarvis-primary"),
                   tier_of=lambda a: TIERS.get(a, "ask"), gate=approve,
                   activity=lambda s, d="": None,
                   audit=lambda e, d: AUDIT.append((e, d)), clock=clock, sleep=clock.sleep)


def sent_bodies():
    out = []
    for r in SRV.requests:
        try:
            out.append(json.loads(r["body"]))
        except ValueError:
            out.append({})
    return out


# ==========================================================================
#   1. The presets
# ==========================================================================

def t_presets():
    clean()
    want = {"openai_api": "api.openai.com", "deepseek_api": "api.deepseek.com",
            "mistral_api": "api.mistral.ai", "xai_api": "api.x.ai",
            "openrouter_api": "openrouter.ai", "groq_api": "api.groq.com"}
    got = {c["id"]: c for c in CB.choices()}
    for pid, host in want.items():
        c = got.get(pid) or {}
        check(f"{pid} is its own chatbot, kind api, host {host}",
              c.get("host") == host and c.get("kind") == "api" and c.get("built"), c)
        check(f"{pid} is https", API.PRESETS[pid].base_url.startswith("https://"
                                                                        + host))
    check("each service has its own Credential Manager entry",
          len(set(API.KEY_TARGETS.values())) == len(API.PRESETS)
          and all(t.startswith("Jarvis Backend/") and t.endswith(" API key")
                  for t in API.KEY_TARGETS.values()), API.KEY_TARGETS)
    check("every preset says where its address was checked",
          all(p.verified and p.verified != "unverified" for p in API.PRESETS.values()),
          {pid: p.verified for pid, p in API.PRESETS.items()})
    # DeepSeek's row was the last "unverified" one. The owner read its own
    # price page on 2026-10-06 (docs/ACCOUNT-KEYS-DESIGN.md part C), which
    # names the base URL and the current models - and does NOT name
    # deepseek-chat, the model this preset used to default to.
    check("DeepSeek's address is verified against its own page now, with the date",
          "api-docs.deepseek.com/quick_start/pricing" in API.PRESETS["deepseek_api"].verified
          and "2026-10-06" in API.PRESETS["deepseek_api"].verified,
          API.PRESETS["deepseek_api"].verified)
    check("DeepSeek's default model is one its page names (not the retired deepseek-chat)",
          API.PRESETS["deepseek_api"].model == "deepseek-flash"
          and "deepseek-chat" not in API.PRESETS["deepseek_api"].model
          and "deepseek-chat" in API.PRESETS["deepseek_api"].note,
          (API.PRESETS["deepseek_api"].model, API.PRESETS["deepseek_api"].note))
    check("the Gemini website and the local AI are still listed beside them",
          got.get("gemini_web", {}).get("kind") == "website"
          and got.get("local_ai", {}).get("kind") == "local")


def t_the_card():
    clean()
    point_all()
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    s = CB.plan("openai_api", GOAL, deps=deps())
    text = CB.describe(s)
    check("a preset with a key plans with no problem", not s.problem, s.problem)
    check("the card names the service, its host and its model",
          "ChatGPT (OpenAI API)" in text and "127.0.0.1" in text and "gpt-5-mini" in text,
          text[:400])
    check("the card says it costs money and stops before passing the monthly limit",
          "costs a little" in text and "monthly money limit you set on the PC" in text
          and "no money limit yet" not in text)
    check("the card shows how much is left this month, 'about', with prices that are "
          "estimates",
          "About $100.00 of $100.00 left this month for OpenAI (prices are estimates you "
          "can correct on the PC)." in text, text)
    check("the card says the key goes to that host only and a redirect is refused",
          "key is never sent anywhere else" in text and "redirect is refused" in text)
    check("the card says nothing about captchas (that is for websites)",
          "captcha" not in text.lower(), text)
    check("the card never holds the key", KEY not in text)
    STORE[API.KEY_TARGETS["openrouter_api"]] = OTHER_KEY
    or_text = CB.describe(CB.plan("openrouter_api", GOAL, deps=deps()))
    check("OpenRouter's card says it passes messages on to the model's company",
          "passes each message on" in or_text)
    CFG["openai_api_model"] = "gpt-4.1-nano"
    API._reset_models_for_tests()
    s = CB.plan("openai_api", GOAL, deps=deps())
    check("a [chatbot] openai_api_model line changes the model the card names",
          "gpt-4.1-nano" in CB.describe(s))
    CFG["openai_api_model"] = "bad model name; rm -rf"
    API._reset_models_for_tests()
    s = CB.plan("openai_api", GOAL, deps=deps())
    check("a model line that is not a model name is refused before any card",
          s.state == "refused" and "not a model name" in s.problem, s.problem)


# ==========================================================================
#   2. Keys: ready, the command line, Credential Manager
# ==========================================================================

def t_no_key_is_not_ready():
    clean()
    point_all()
    c = next(x for x in CB.choices() if x["id"] == "openai_api")
    check("no key: not ready, with the one PowerShell line",
          c["ready"] is False and "py -3 jarvis_chatbot_api.py key openai" in c["note"]
          and "platform.openai.com" in c["note"], c)
    s = CB.plan("openai_api", GOAL, deps=deps())
    code, _ = CB.start(s, deps=deps(), wait=True)
    check("no key: plan() refuses with that note, and no card, no request",
          s.state == "refused" and s.problem == c["note"] and code == 400 and not CARDS
          and not SRV.requests, (s.problem, CARDS, SRV.requests))
    use_store(BrokenStore)
    c = next(x for x in CB.choices() if x["id"] == "groq_api")
    check("a Credential Manager that cannot be read: not ready, and it says so",
          c["ready"] is False and "Credential Manager" in c["note"], c)
    use_store()
    STORE[API.KEY_TARGETS["openai_api"]] = "short"
    check("a damaged key (too short) counts as no key",
          API.key_saved("openai_api") is False)


def t_command_line():
    clean()
    lines = []
    rc = API._main(["key", "openai"], ask_secret=lambda prompt: KEY, out=lines.append)
    check("`key openai` saves into the openai entry",
          rc == 0 and STORE.get(API.KEY_TARGETS["openai_api"]) == KEY, lines)
    check("... and never prints the key", KEY not in "\n".join(lines), lines)
    rc = API._main(["key", "openai"], ask_secret=lambda prompt: "has space in it",
                   out=lines.append)
    check("a key with spaces is refused, in plain words", rc == 1
          and "no spaces" in lines[-1], lines[-1])
    rc = API._main(["key", "nope"], ask_secret=lambda p: KEY, out=lines.append)
    check("an unknown service is refused", rc == 2)
    lines.clear()
    API._main(["status"], out=lines.append)
    check("`status` says which keys are saved, never the key",
          any("ChatGPT" in ln and "key saved" in ln for ln in lines)
          and KEY not in "\n".join(lines), lines)
    rc = API._main(["forget-key", "openai"], out=lines.append)
    check("`forget-key openai` removes it", rc == 0
          and API.KEY_TARGETS["openai_api"] not in STORE)


# ==========================================================================
#   3. Pinning, redirects, the key's one destination
# ==========================================================================

def t_pinning():
    clean()
    p = API.PRESETS["openai_api"]
    check("its own https address passes",
          API.endpoint_problem("https://api.openai.com/v1/chat/completions", p) == "")
    for bad in ("https://api.openai.com.evil.example/v1/chat/completions",
                "https://evil.example/v1/chat/completions",
                "https://api.openai.com:8443/v1/chat/completions",
                "http://api.openai.com/v1/chat/completions",
                "https://user:pw@api.openai.com/v1/chat/completions"):
        check(f"refused: {bad}", API.endpoint_problem(bad, p) != "")
    # A preset pointed at plain http on this PC opens only in the tests.
    API.point_at("openai_api", SRV.url())
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    a = CB.ADAPTERS["openai_api"].factory()
    try:
        a.open()
        opened = True
    except API.ApiUnavailable as exc:
        opened = False
        words = exc.owner_words
    check("plain http is refused outside the tests, before any request",
          not opened and "https" in words and not SRV.requests)


def t_key_goes_to_the_pinned_host_only():
    clean()
    point_all()
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    STORE[API.KEY_TARGETS["groq_api"]] = OTHER_KEY
    a = CB.ADAPTERS["openai_api"].factory()
    a.open()
    a.send("Which plants like shade?")
    got = wait_reply(a)
    r = SRV.requests[0]
    check("one POST to <base>/chat/completions", r["method"] == "POST"
          and r["path"] == "/v1/chat/completions", r["path"])
    check("the key is in the Authorization header", r["headers"].get("Authorization")
          == "Bearer " + KEY)
    check("... and nowhere in the body", KEY not in r["body"])
    body = json.loads(r["body"])
    check("the body is the model and exactly the message - no system prompt, nothing else",
          {k: v for k, v in body.items() if k != "max_completion_tokens"}
          == {"model": "gpt-5-mini", "stream": False,
              "messages": [{"role": "user", "content": "Which plants like shade?"}]},
          body)
    check("... plus the answer-length cap, the whole most with plenty left this month",
          body.get("max_completion_tokens") == API.MOST_REPLY_TOKENS, body)
    check("the reply comes back", got == REPLIES[0], got)
    check("another service's key is never sent with it", OTHER_KEY not in json.dumps(r))
    a.close()
    # The redirect: the server points somewhere else; nothing is followed.
    SRV.reset()
    SRV.script = [(302, {"Location": ELSEWHERE.url("/v1/chat/completions")}, b"")]
    a = CB.ADAPTERS["openai_api"].factory()
    a.open()
    a.send("Which plants like shade?")
    err = expect_error(a)
    check("a redirect is refused, with plain words",
          err is not None and err.code == "redirect" and "never follows" in err.owner_words,
          err and err.owner_words)
    check("... and the redirect target received nothing - not the key, not the message",
          not ELSEWHERE.requests, ELSEWHERE.requests)
    a.close()


def t_history_and_usage():
    clean()
    point_all()
    STORE[API.KEY_TARGETS["mistral_api"]] = KEY
    a = CB.ADAPTERS["mistral_api"].factory()
    a.open()
    a.send("First question?")
    wait_reply(a)
    a.send("Second question?")
    wait_reply(a)
    b = json.loads(SRV.requests[1]["body"])
    check("the second request resends the conversation (the API keeps none)",
          [m["role"] for m in b["messages"]] == ["user", "assistant", "user"]
          and b["messages"][1]["content"] == REPLIES[0], b["messages"])
    u = a.usage()
    check("usage adds up what each answer reported", u["prompt_tokens"] == 22
          and u["completion_tokens"] == 14 and u["total_tokens"] == 36 and u["requests"] == 2
          and u["model"] == "mistral-small-latest", u)
    a.close()
    check("close() drops the key and the history", a._key is None and a._history == []
          and a.status().state == "gone")


def t_openrouter_asks_for_zero_retention():
    """2026-12-12: every OpenRouter request asks for providers that keep
    nothing (`provider.zdr`); no other service gets the field."""
    clean()
    point_all()
    STORE[API.KEY_TARGETS["openrouter_api"]] = KEY
    a = CB.ADAPTERS["openrouter_api"].factory()
    a.open()
    a.send("Which plants like shade?")
    wait_reply(a)
    body = json.loads(SRV.requests[0]["body"])
    check("OpenRouter: the request asks for zero-data-retention providers only",
          body.get("provider") == {"zdr": True}, body)
    a.close()
    clean()
    point_all()
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    b = CB.ADAPTERS["openai_api"].factory()
    b.open()
    b.send("Which plants like shade?")
    wait_reply(b)
    check("... and no other service is sent the field",
          "provider" not in json.loads(SRV.requests[0]["body"]))
    b.close()
    check("the 404 words say why when only keep-nothing providers are allowed",
          "keeps nothing" in API.status_words(404, API.PRESETS["openrouter_api"], "m"))
    check("the card says what the terms are, for a service whose terms were read",
          "China" in API._card_note(API.PRESETS["deepseek_api"]))
    check("... and claims nothing for one whose terms were not read",
          API.PRESETS["openai_api"].privacy == "")


# ==========================================================================
#   4. Errors: 429, 5xx, 401, 402, 404, timeouts, bad answers
# ==========================================================================

def _adapter(pid="openai_api", **kw):
    STORE[API.KEY_TARGETS[pid]] = KEY
    a = API.ApiChatbot(API.PRESETS[pid], API.model_for(pid)[0], **kw)
    a.open()
    return a


def t_rate_limits():
    clean()
    point_all()
    waits = []
    SRV.script = [(429, {"Retry-After": "3"}, {"error": {"message": "slow down"}}),
                  (200, {}, reply_body("After waiting."))]
    a = _adapter(sleep=waits.append)
    a.send("Hello?")
    got = wait_reply(a)
    check("a 429 with a short Retry-After waits that long and retries ONCE",
          got == "After waiting." and waits == [3.0] and len(SRV.requests) == 2
          and a.usage()["retries"] == 1, (got, waits, len(SRV.requests)))
    SRV.reset()
    waits.clear()
    SRV.script = [(429, {"Retry-After": "1"}, {"error": {}})]
    a = _adapter(sleep=waits.append)
    a.send("Hello?")
    err = expect_error(a)
    check("a second 429 ends it - exactly two requests, never a storm",
          err is not None and err.code == "http_429" and len(SRV.requests) == 2
          and "429" in err.owner_words, (err and err.owner_words, len(SRV.requests)))
    SRV.reset()
    waits.clear()
    SRV.script = [(429, {"Retry-After": "120"}, {"error": {}})]
    a = _adapter(sleep=waits.append)
    a.send("Hello?")
    err = expect_error(a)
    check("a 429 asking for longer than Jarvis waits is not retried at all",
          err is not None and err.code == "rate_limited" and len(SRV.requests) == 1
          and not waits and "120 seconds" in err.owner_words, err and err.owner_words)
    SRV.reset()
    waits.clear()
    SRV.script = [(429, {}, {"error": {}}), (200, {}, reply_body("ok"))]
    a = _adapter(sleep=waits.append)
    a.send("Hello?")
    check("a 429 without Retry-After waits the default, once",
          wait_reply(a) == "ok" and waits == [API.RETRY_DEFAULT])
    # A close() during the wait stops it at once (the real wait, no stand-in).
    SRV.reset()
    SRV.script = [(429, {"Retry-After": "15"}, {"error": {}})]
    a = _adapter()
    a.send("Hello?")
    time.sleep(0.5)
    t0 = time.time()
    a.close()
    err = expect_error(a, 5.0)
    check("close() during a retry wait ends it at once, with no second request",
          err is not None and time.time() - t0 < 3 and len(SRV.requests) == 1,
          (err, len(SRV.requests)))


def t_other_errors():
    clean()
    point_all()
    leaky = {"error": {"message": f"Incorrect API key provided: {KEY[:8]}****{KEY[-4:]}"}}
    cases = [
        (401, leaky, "key", "http_401"),
        (403, {}, "key", "http_403"),
        (402, {}, "credit", "http_402"),
        (404, {}, "gpt-5-mini", "http_404"),
        (500, {}, "problem on its side (error 500)", "http_500"),
        (503, {}, "problem on its side (error 503)", "http_503"),
        (400, {}, "refused the message (error 400)", "http_400"),
    ]
    for status, body, words, code in cases:
        SRV.reset()
        SRV.script = [(status, {}, body)]
        a = _adapter()
        a.send("Hello?")
        err = expect_error(a)
        check(f"{status}: ends with plain words, one request, no retry",
              err is not None and err.code == code and words in err.owner_words
              and len(SRV.requests) == 1, (err and err.owner_words, len(SRV.requests)))
        check(f"{status}: the words never quote the service's own error text",
              err is not None and "Incorrect API key" not in err.owner_words
              and KEY[-4:] not in err.owner_words)
    SRV.reset()
    SRV.script = [(401, {}, leaky)]
    a = _adapter()
    a.send("Hello?")
    err = expect_error(a)
    check("401 says how to save the key again", err is not None
          and "py -3 jarvis_chatbot_api.py key openai" in err.owner_words)
    SRV.reset()
    SRV.delay = 1.5
    a = _adapter(http_timeout=0.4)
    a.send("Hello?")
    err = expect_error(a)
    check("no answer in time: plain words", err is not None and err.code == "timeout"
          and "did not answer within" in err.owner_words, err and err.owner_words)
    SRV.reset()
    for body, what in ((b"<html>not json</html>", "unreadable"),
                       ({"choices": []}, "unreadable"),
                       (reply_body("   "), "empty")):
        SRV.reset()
        SRV.script = [(200, {}, body)]
        a = _adapter()
        a.send("Hello?")
        err = expect_error(a)
        check(f"a bad answer ({what}) ends with plain words", err is not None
              and err.code == what, err and err.code)
    SRV.reset()
    SRV.script = [(200, {}, {"choices": [{"message": {"content": [
        {"type": "text", "text": "Part one. "}, {"type": "text", "text": "Part two."}]}}]})]
    a = _adapter()
    a.send("Hello?")
    check("content given as a list of text parts is joined", wait_reply(a)
          == "Part one. Part two.")
    # No server at all.
    dead = API.point_at("deepseek_api", "http://127.0.0.1:9/v1")
    a = API.ApiChatbot(dead, "deepseek-chat")
    STORE[API.KEY_TARGETS["deepseek_api"]] = KEY
    a.open()
    a.send("Hello?")
    err = expect_error(a)
    check("no connection: plain words", err is not None and err.code == "connection"
          and "could not reach" in err.owner_words, err and err.owner_words)


# ==========================================================================
#   5. A whole conversation through the core
# ==========================================================================

@contextlib.contextmanager
def captured():
    """Every log record at DEBUG, stdout and stderr."""
    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    handler.setLevel(logging.DEBUG)
    root = logging.getLogger()
    old = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            yield lambda: buf.getvalue() + out.getvalue() + err.getvalue()
    finally:
        root.removeHandler(handler)
        root.setLevel(old)


def t_a_whole_conversation():
    clean()
    point_all()
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    with captured() as logs:
        d = deps()
        s = CB.plan("openai_api", GOAL, max_turns=3, deps=d)
        code, _ = CB.start(s, deps=d, wait=True)
        view = CB.session_view(s)
    check("one card, then the conversation ran to its message limit",
          code == 202 and len(CARDS) == 1 and s.ended_code == "limit_turns"
          and s.turns_used == 3, (code, s.ended_code, s.ended_words))
    check("exactly three requests reached the service", len(SRV.requests) == 3,
          len(SRV.requests))
    first = sent_bodies()[0]
    check("the first message sent is the goal, word for word",
          first["messages"] == [{"role": "user", "content": GOAL}], first)
    check("the replies are outside text in the transcript",
          all(t["outside_text"] and t["source"] == CB.SOURCE
              for t in s.transcript if t["who"] == "chatbot"))
    check("the session view shows the token counts",
          view["usage"] and view["usage"]["prompt_tokens"] == 33
          and view["usage"]["requests"] == 3, view.get("usage"))
    blob = logs() + json.dumps(view) + json.dumps(AUDIT) + json.dumps(CARDS, default=str)
    check("the key is in no log line, output, audit, card or session view",
          KEY not in blob and KEY[-10:] not in blob)
    check("the adapter was closed at the end (key dropped)", s.adapter is None)


def t_the_last_check_still_runs():
    clean()
    point_all()
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    # A driver that keeps trying to send a planted secret, then a saved fact.
    leaks = [f"Is the token {FAKE_GITHUB} still valid?", f"Would {SISTER} like a fern?"]

    def leaky(n):
        return {"move": "deeper", "message": leaks[(n - 1) % 2], "reason": "",
                "notes": ""}
    d = deps(model=Model(moves=leaky))
    s = CB.plan("openai_api", GOAL, max_turns=4, deps=d)
    CB.start(s, deps=d, wait=True)
    bodies = json.dumps(sent_bodies())
    check("only the goal was sent; the leaking follow-ups were blocked and it paused",
          s.state == "paused" and s.paused_code == "blocked" and len(SRV.requests) == 1,
          (s.state, s.paused_code, len(SRV.requests)))
    check("the planted secret and the saved fact never reached the service",
          FAKE_GITHUB not in bodies and SISTER not in bodies)
    CB.stop(s.id, deps=d)
    clean()
    point_all()
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    s = CB.plan("openai_api", f"Check whether {FAKE_GITHUB} works", deps=deps())
    code, _ = CB.start(s, deps=deps(), wait=True)
    check("a goal holding a secret is refused before any card and any request",
          s.state == "refused" and code == 400 and not CARDS and not SRV.requests, s.problem)


def t_an_error_ends_the_conversation_plainly():
    clean()
    point_all()
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    SRV.script = [(401, {}, {"error": {"message": "nope"}})]
    d = deps()
    s = CB.plan("openai_api", GOAL, deps=d)
    CB.start(s, deps=d, wait=True)
    check("a refused key ends the conversation with the adapter's own plain words",
          s.state == "done" and s.ended_code == "adapter_failed"
          and "did not accept the key" in s.ended_words and KEY not in s.ended_words,
          s.ended_words)
    check("... after exactly one request", len(SRV.requests) == 1)


# ==========================================================================
#   6. The money limit (the owner's decision of 2026-09-28)
# ==========================================================================

def money_file() -> dict:
    return json.loads(API.money_path().read_text(encoding="utf-8"))


def at(y, mo, d, h=12, mi=0):
    return time.mktime((y, mo, d, h, mi, 0, 0, 0, -1))


def big_reply(text, prompt, completion, **extra):
    body = reply_body(text, prompt, completion)
    body["usage"].update(extra)
    return body


def t_money_no_limit_no_conversation():
    clean()
    point_all(limit=None)
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    c = next(x for x in CB.choices() if x["id"] == "openai_api")
    check("a key but no monthly limit: not ready, with the one line that sets one",
          c["ready"] is False and "No monthly money limit is set for OpenAI" in c["note"]
          and "py -3 jarvis_chatbot_api.py limit openai 5" in c["note"]
          and "money" not in c, c)
    s = CB.plan("openai_api", GOAL, deps=deps())
    code, _ = CB.start(s, deps=deps(), wait=True)
    check("no limit: refused before any card, and nothing is sent",
          s.state == "refused" and code == 400 and not CARDS and not SRV.requests, s.problem)
    c = next(x for x in CB.choices() if x["id"] == "groq_api")
    check("the no-key line says a monthly limit comes next",
          "Then set a monthly money limit" in c["note"]
          and "py -3 jarvis_chatbot_api.py limit groq 5" in c["note"], c["note"])


def t_money_counted_per_month():
    clean()
    point_all(limit=5.0)
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    # 1,000,000 in and 100,000 out at the default $0.25 / $2.00: $0.45 each.
    # A service that ignores the cap: Jarvis still counts what it reports.
    SRV.obey = False
    SRV.script = [(200, {}, big_reply(REPLIES[0], 1_000_000, 100_000))]
    d = deps()
    s = CB.plan("openai_api", GOAL, max_turns=2, deps=d)
    CB.start(s, deps=d, wait=True)
    row = money_file()["months"]["2026-09"]["openai_api"]
    check("two answers were counted into September: tokens, requests and dollars",
          row["requests"] == 2 and row["prompt_tokens"] == 2_000_000
          and row["completion_tokens"] == 200_000 and abs(row["dollars"] - 0.90) < 1e-9, row)
    v = CB.session_view(s)
    check("the session's usage carries the estimate: about $0.90",
          v["usage"]["cost"] == "$0.90" and abs(v["usage"]["dollars"] - 0.90) < 1e-9,
          v["usage"])
    c = next(x for x in CB.choices() if x["id"] == "openai_api")
    check("the chatbot list shows what is left this month, as the PC writes it",
          c["ready"] and c["money"] == {"company": "OpenAI", "limit": "$5.00",
                                        "left": "$4.10", "spent": "$0.90",
                                        "until": "October 1", "reached": False},
          c.get("money"))
    blob = API.money_path().read_text(encoding="utf-8")
    check("the money file never holds the key, the goal or a reply",
          KEY not in blob and KEY[-10:] not in blob and GOAL not in blob
          and REPLIES[0] not in blob, blob[:300])
    check("... and the file is numbers only", all(
        isinstance(v, (int, float)) for m in money_file()["months"].values()
        for r in m.values() for v in r.values()))
    # The month rolls over: October starts from nothing, September is kept.
    API._now = lambda: at(2026, 10, 1, 0, 30)
    check("a new month starts from nothing", API.spent_of("openai_api") == 0.0)
    check("... and the month before is kept", abs(API.spent_of(
        "openai_api", month="2026-09") - 0.90) < 1e-9)
    check("... and the date to wait for moves on",
          API.next_month_words() == "November 1")
    API._now = lambda: at(2026, 9, 30, 23, 30)
    check("the last half hour of September is still September",
          abs(API.spent_of("openai_api") - 0.90) < 1e-9 and API.month_key() == "2026-09")
    API._now = lambda: at(2026, 12, 31, 12)
    check("December's next month is January", API.next_month_words() == "January 1")


def write_ledger(months=None, limits=None):
    """A real money file in THIS suite's temp settings folder, never the
    owner's. `months`/`limits` are written as given (a missing key is omitted,
    so the upgrade path can be driven too)."""
    data = {"version": 1, "limits": dict(limits or {}), "prices": {}}
    if months is not None:
        data["months"] = months
    p = API.money_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


def t_money_rollover_boundary():
    """THE `YYYY-MM` ROLLOVER BOUNDARY, pinned deterministically (review gap 1).

    The rollover checks above read one September total under a moved clock;
    they never WRITE across the boundary, so a `record_spend` that wrote into
    the newest month in the file instead of THIS month - or a `spent_of` that
    summed every month - would pass them. This drives the write against a real
    `api-money.json` in this suite's own temp folder (never the owner's):

      * a ledger whose newest month is LAST month, then a spend: the new month
        gets its own entry and the old month is preserved, unchanged;
      * the cap is PER MONTH: last month's spend (even at or past the cap) does
        not consume this month's;
      * the crossing is DECEMBER -> JANUARY, not just one month to the next;
      * a ledger with no `months` key UPGRADES; one whose `months` - or a month
        row inside it - is malformed REFUSES with `MoneyFileError` rather than
        crashing. Both were measured on this tree; the month-row crash is what
        `_load`'s own validation now closes.
    """
    clean()
    # ---- the newest month is last month, then a spend ---------------------
    write_ledger({"2026-08": {"openai_api": {"dollars": 1.25, "requests": 3}}},
                 limits={"openai_api": 5.0})
    API._now = lambda: at(2026, 9, 15)
    check("the clock says the ledger's newest month is last month",
          API.month_key() == "2026-09" and API.spent_of("openai_api") == 0.0)
    # 1,000,000 in and 100,000 out at the default $0.25 / $2.00: $0.45.
    used = API.record_spend("openai_api", "gpt-5-mini", 1_000_000, 100_000)
    d = money_file()
    check("a spend in the new month is counted there", abs(used - 0.45) < 1e-9, used)
    check("... into its own YYYY-MM entry",
          sorted((d.get("months") or {})) == ["2026-08", "2026-09"], d.get("months"))
    check("... and the month before is preserved, byte for byte",
          d["months"]["2026-08"] == {"openai_api": {"dollars": 1.25, "requests": 3}},
          d["months"].get("2026-08"))
    check("... and each month reads back its own total",
          abs(API.spent_of("openai_api") - 0.45) < 1e-9
          and abs(API.spent_of("openai_api", month="2026-08") - 1.25) < 1e-9)

    # ---- the cap is per month --------------------------------------------
    # Last month is AT its cap and this month has spent nothing: the service
    # is allowed. A total summed over months would read "reached" here.
    write_ledger({"2026-08": {"openai_api": {"dollars": 5.0}}},
                 limits={"openai_api": 5.0})
    API._now = lambda: at(2026, 9, 15)
    why, cap = API.money_check("openai_api", "gpt-5-mini")
    check("last month's spend does not consume this month's cap", why == "", why)
    check("... and the next message still fits the month's cap", cap == 0, cap)
    # The same month IS at its cap: that refuses, so the check above is not
    # passing because the cap is ignored altogether.
    write_ledger({"2026-09": {"openai_api": {"dollars": 5.0}}},
                 limits={"openai_api": 5.0})
    why = API.money_check("openai_api", "gpt-5-mini")[0]
    check("... while THIS month at its cap refuses, in the owner's words",
          why.startswith("You set $5.00 a month for OpenAI"), why)

    # ---- December -> January crosses the YEAR ----------------------------
    write_ledger({"2025-12": {"openai_api": {"dollars": 2.5}}},
                 limits={"openai_api": 5.0})
    API._now = lambda: at(2026, 1, 1, 0, 30)
    check("the first minute of January is the new YEAR, month 01",
          API.month_key() == "2026-01" and API.next_month_words() == "February 1")
    API.record_spend("openai_api", "gpt-5-mini", 100, 50)
    d = money_file()
    check("a December -> January spend lands under 2026-01, not 2025-12",
          sorted((d.get("months") or {})) == ["2025-12", "2026-01"], d.get("months"))
    check("... and December's total is preserved",
          d["months"].get("2025-12") == {"openai_api": {"dollars": 2.5}},
          d["months"].get("2025-12"))
    check("... the year boundary reads back as two separate months",
          API.spent_of("openai_api", month="2025-12") == 2.5
          and abs(API.spent_of("openai_api") - 0.000125) < 1e-12)
    check("... and January starts with the whole cap, not December's spend",
          API.money_check("openai_api", "gpt-5-mini")[0] == "")

    # ---- the 13-month window: rolling over must not drop LAST month ------
    write_ledger({f"2025-{m:02d}": {"openai_api": {"dollars": 1.0}}
                  for m in range(1, 13)}, limits={"openai_api": 5.0})
    API._now = lambda: at(2026, 1, 5)
    API.record_spend("openai_api", "gpt-5-mini", 10, 10)
    kept = sorted(money_file()["months"])
    check("a 13th month is kept beside the 12 before it", len(kept) == 13
          and kept[0] == "2025-01" and kept[-1] == "2026-01", kept)
    older = {f"2025-{m:02d}": {"openai_api": {"dollars": 1.0}} for m in range(1, 13)}
    older["2024-12"] = {"openai_api": {"dollars": 1.0}}
    write_ledger(older, limits={"openai_api": 5.0})
    API._now = lambda: at(2026, 1, 5)
    API.record_spend("openai_api", "gpt-5-mini", 10, 10)
    kept = sorted(money_file()["months"])
    check("a 14th month drops the OLDEST, never a recent one",
          len(kept) == API.KEEP_MONTHS and "2024-12" not in kept
          and "2025-01" in kept and "2026-01" in kept, kept)

    # ---- a missing "months" key upgrades --------------------------------
    write_ledger(None, limits={"openai_api": 5.0})
    check("a ledger written before the months key existed still loads",
          API._load().get("months") == {} and API.spent_of("openai_api") == 0.0)
    API.record_spend("openai_api", "gpt-5-mini", 10, 10)
    check("... and upgrades on the next spend, rather than refusing",
          sorted(money_file()["months"]) == ["2026-01"], money_file().get("months"))

    # ---- a malformed months value REFUSES, never crashes ----------------
    def outcome(fn):
        try:
            return fn()
        except API.MoneyFileError:
            return "MoneyFileError"
        except Exception as exc:            # noqa: BLE001 - the point is the type
            return type(exc).__name__

    write_ledger(["2026-09"])               # months is a list: the old refusal
    check("a months value that is not an object is refused",
          outcome(API._load) == "MoneyFileError", outcome(API._load))
    why, cap = API.money_check("openai_api", "gpt-5-mini")
    check("... money_check refuses in the module's own words, not a crash",
          why.startswith("Jarvis's record of API spending")
          and API.MONEY_FILE in why and cap == 0, why)
    check("... and record_spend raises the refusal a caller can catch",
          outcome(lambda: API.record_spend("openai_api", "gpt-5-mini", 1, 1))
          == "MoneyFileError")

    # The measured 2026-11-19 crash: months is an object, but one month's
    # value is not. Before `_load` validated month rows, `money_check` raised
    # AttributeError instead of refusing, and `spent_of` did the same.
    write_ledger({"2026-09": "oops"}, limits={"openai_api": 5.0})
    check("a month entry that is not an object is refused, not crashed on",
          outcome(API._load) == "MoneyFileError", outcome(API._load))
    check("... money_check refuses it in words",
          outcome(lambda: API.money_check("openai_api", "gpt-5-mini")) != "AttributeError"
          and API.money_check("openai_api", "gpt-5-mini")[0].startswith(
              "Jarvis's record of API spending"),
          outcome(lambda: API.money_check("openai_api", "gpt-5-mini")))
    check("... spent_of refuses it too, rather than reading a string as a row",
          outcome(lambda: API.spent_of("openai_api")) == "MoneyFileError",
          outcome(lambda: API.spent_of("openai_api")))
    write_ledger({"2026-09": {"openai_api": {"dollars": 1.0}}},
                 limits={"openai_api": 5.0})
    API._now = lambda: at(2026, 9, 15)
    check("CONTROL: a well-shaped ledger is still read, so the refusal above is "
          "about the malformed row and not about every ledger",
          API.spent_of("openai_api") == 1.0
          and outcome(API._load) != "MoneyFileError", outcome(API._load))
    API._now = lambda: MID_SEPT


def t_money_refused_at_the_limit():
    clean()
    point_all(limit=1.0)
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    API.record_spend("openai_api", "gpt-5-mini", 4_000_000, 10_000)   # $1.02
    words = ("You set $1.00 a month for OpenAI; about $1.02 is used this month. Raise the "
             "limit on the PC or wait until October 1.")
    c = next(x for x in CB.choices() if x["id"] == "openai_api")
    check("the limit reached: not ready, in the owner's words",
          c["ready"] is False and c["note"] == words, c["note"])
    check("... and the list says nothing is left",
          c["money"]["left"] == "$0.00" and c["money"]["reached"] is True, c["money"])
    s = CB.plan("openai_api", GOAL, deps=deps())
    code, _ = CB.start(s, deps=deps(), wait=True)
    check("the limit reached: refused before any card, nothing sent",
          s.state == "refused" and s.problem == words and code == 400 and not CARDS
          and not SRV.requests, s.problem)
    lines = []
    API._main(["limit", "openai", "2"], out=lines.append)
    check("raising the limit on the PC's command line lets it be used again",
          CB.plan("openai_api", GOAL, deps=deps()).problem == ""
          and "at most $2.00 a month (it was $1.00)" in lines[-1], lines)
    API._main(["limit", "openai", "0.50"], out=lines.append)
    check("lowering it below what is used stops it again",
          "You set $0.50 a month" in API.ready_for("openai_api"))


def t_money_cap_shrinks_then_stops():
    """The hard stop: every message carries a cap; the cap shrinks as the
    month's spending grows; the service cannot bill past the limit; and a
    message that cannot pay for even a short answer is not sent."""
    clean()
    point_all(limit=0.02)
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    # Every answer WANTS 3,000 word-pieces ($0.006 at the default $2 a
    # million); the fake service, like a real one, writes no more than the
    # cap each request carries.
    SRV.script = [(200, {}, big_reply(r, 40, 3000)) for r in REPLIES]
    with captured() as logs:
        d = deps()
        s = CB.plan("openai_api", GOAL, max_turns=6, deps=d)
        card = CB.describe(s)
        CB.start(s, deps=d, wait=True)
        view = CB.session_view(s)
    check("the card shows what is left: about $0.02 of $0.02",
          "About $0.02 of $0.02 left this month for OpenAI" in card, card)
    check("the card says Jarvis asks OpenAI to keep answers short enough",
          "asks OpenAI to keep each answer short enough to stay within that limit" in card,
          card)
    caps = [b.get("max_completion_tokens") for b in sent_bodies()]
    check("every message carried a cap, and the cap shrank as the month's spending grew",
          len(caps) == 4 and all(isinstance(c, int) for c in caps)
          and caps[0] == API.MOST_REPLY_TOKENS
          and all(a > b for a, b in zip(caps, caps[1:])), caps)
    check("... down to a short answer before the last message",
          bool(caps) and API.LEAST_REPLY_TOKENS <= caps[-1] < 3000, caps)
    spent = API.spent_of("openai_api")
    check("the month never went past the limit, as far as the service's own counting goes",
          0.018 < spent <= 0.02 + 1e-12, spent)
    replies = [t for t in s.transcript if t["who"] == "chatbot"]
    check("the answer the cap cut short is marked cut_off; the others are not",
          [bool(t.get("cut_off")) for t in replies] == [False, False, False, True],
          [t.get("cut_off") for t in replies])
    check("... and the session view carries the mark to both apps",
          [bool(t.get("cut_off")) for t in view["transcript"] if t["who"] == "chatbot"]
          == [False, False, False, True])
    check("then the next message could not pay for even a short answer: it was not sent",
          s.ended_code == "money_limit" and len(SRV.requests) == 4 and s.turns_used == 4,
          (s.ended_code, len(SRV.requests), s.ended_words))
    check("... with the same plain words as before: the limit, what to do",
          "would pass the $0.02 a month you set for OpenAI" in s.ended_words
          and "Nothing more was sent" in s.ended_words
          and "wait until October 1" in s.ended_words, s.ended_words)
    check("a money stop is not an error (ok), and the window was closed",
          s.state == "done" and s.adapter is None)
    blob = logs() + json.dumps(view) + API.money_path().read_text(encoding="utf-8")
    check("the key is in no log line, output, session view or the money file",
          KEY not in blob and KEY[-10:] not in blob)
    # So little left that not even a short answer fits: the card says so,
    # and nothing at all is sent.
    clean()
    point_all(limit=0.01)
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    API.record_spend("openai_api", "gpt-5-mini", 0, 4850)       # $0.0097: $0.0003 left
    d = deps()
    s = CB.plan("openai_api", GOAL, deps=d)
    card = CB.describe(s)
    check("too little left for a short answer: the card warns before the yes",
          "may not be enough for one more message" in card, card)
    CB.start(s, deps=d, wait=True)
    check("... and after the yes, the goal itself is not sent",
          s.ended_code == "money_limit" and not SRV.requests and s.turns_used == 0,
          (s.ended_code, len(SRV.requests)))
    check("... in the existing plain words",
          "would pass the $0.01 a month you set for OpenAI" in s.ended_words, s.ended_words)


def t_money_cap_arithmetic():
    """reply_cap: the smaller of the most and what the rest of the month pays
    for, less room for hidden reasoning where the service does not say its
    cap covers it."""
    clean()
    # OpenAI: $0.25 in, $2 out a million (default). A message of 300
    # characters: 300/3 + 20 = 120 word-pieces in at worst = $0.00003.
    cap, worst, fits = API.reply_cap("openai_api", "gpt-5-mini", 0.01, 300, 1)
    check("OpenAI: $0.01 left pays for (0.01 - 0.00003) / $2 a million = 4,985 out",
          (cap, fits) == (4985, True) and worst <= 0.01, (cap, worst, fits))
    cap, _, fits = API.reply_cap("openai_api", "gpt-5-mini", 5.0, 300, 1)
    check("OpenAI: plenty left: the cap is the most, 8,000", (cap, fits) == (8000, True))
    cap, worst, fits = API.reply_cap("openai_api", "gpt-5-mini", 0.0005, 300, 1)
    check("OpenAI: $0.0005 left pays for fewer than 256: refused",
          (cap, fits) == (0, False) and worst > 0.0005, (cap, worst, fits))
    # Groq's own code does not say its cap covers hidden reasoning: 8,000
    # word-pieces of room are kept for it. $0.10 / $0.50 a million (default).
    cap, worst, fits = API.reply_cap("groq_api", "openai/gpt-oss-20b", 0.01, 300, 1)
    want = int((0.01 - 120 * 0.10 / 1e6) * 1e6 / 0.50) - API.REASONING_ROOM
    check("Groq: the rest of the month less 8,000 of room for hidden reasoning",
          (cap, fits) == (min(8000, want), True) and worst <= 0.01 + 1e-12,
          (cap, want, worst))
    cap, _, fits = API.reply_cap("groq_api", "openai/gpt-oss-20b", 0.004, 300, 1)
    check("Groq: $0.004 pays for 8,000 of room but not 256 more: refused",
          (cap, fits) == (0, False), cap)
    # Anthropic's own docs say "only max_tokens is a hard limit", thinking
    # inside it (2026-12-26, Claude's own API joined the presets).
    check("only OpenAI's and Anthropic's own words put hidden reasoning inside the cap",
          {pid: API.reasoning_room(p) for pid, p in API.PRESETS.items()}
          == {"openai_api": 0, "deepseek_api": 8000, "mistral_api": 8000, "xai_api": 8000,
              "openrouter_api": 8000, "groq_api": 8000, "anthropic_api": 0,
              "gemini_api": 8000, "poe_api": 8000})


def t_cap_field_per_service():
    """Each service's own name for the cap, as its own documentation names
    it. DeepSeek's was the last one unconfirmed; its own API reference
    ("Create Chat Completion") was read on 2026-10-06 and names max_tokens,
    so a cap is now sent to all six."""
    clean()
    point_all()
    want = {"openai_api": "max_completion_tokens", "groq_api": "max_completion_tokens",
            "openrouter_api": "max_completion_tokens", "mistral_api": "max_tokens",
            "xai_api": "max_tokens", "deepseek_api": "max_tokens",
            "anthropic_api": "max_tokens", "gemini_api": "max_tokens",
            "poe_api": "max_completion_tokens"}
    check("the field per service", {pid: p.cap_field for pid, p in API.PRESETS.items()}
          == want, {pid: p.cap_field for pid, p in API.PRESETS.items()})
    where = {"openai_api": "openai/openai-python", "groq_api": "groq/groq-python",
             "openrouter_api": "OpenRouterTeam/typescript-sdk",
             "mistral_api": "mistralai/client-python", "xai_api": "xai-org/grok-build"}
    check("each field says where it was checked",
          all(where[pid] in API.PRESETS[pid].cap_source for pid in where),
          {pid: p.cap_source for pid, p in API.PRESETS.items()})
    check("DeepSeek's says its own API reference, with the date it was read",
          "api-docs.deepseek.com/api/create-chat-completion"
          in API.PRESETS["deepseek_api"].cap_source
          and "2026-10-06" in API.PRESETS["deepseek_api"].cap_source,
          API.PRESETS["deepseek_api"].cap_source)
    # Poe has no default price (it charges in points): the owner sets one.
    API._main(["price", "poe", "3", "15"], out=lambda *_a: None)
    for pid, field in want.items():
        if API.PRESETS[pid].protocol != "chat":
            # This suite's fake server speaks Chat Completions only; Claude's
            # own Messages API sends max_tokens too, proved against its own
            # reply shape in test_chatbot_claude_api.py.
            continue
        SRV.reset()
        STORE[API.KEY_TARGETS[pid]] = KEY
        a = CB.ADAPTERS[pid].factory()
        a.open()
        a.send("Which plants like shade?")
        wait_reply(a)
        body = sent_bodies()[0]
        others = {"max_completion_tokens", "max_tokens"} - {field}
        check(f"{pid}: the request carries {field} and no other cap field",
              body.get(field) == API.MOST_REPLY_TOKENS
              and not any(k in body for k in others), body)
        a.close()


def t_cut_off_note():
    import jarvis_chatbot_routes as R
    clean()
    point_all()
    check("both apps' note is the module's own, word for word",
          R.WORDS["cut_off"] == API.CUT_OFF
          == ("Jarvis asked for a short answer so it stays within your limit; the rest "
              "was cut off."))
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    body = reply_body("Snake plants cope with")
    body["choices"][0]["finish_reason"] = "length"
    SRV.script = [(200, {}, body)]
    a = CB.ADAPTERS["openai_api"].factory()
    a.open()
    a.send("Which plants like shade?")
    got = wait_reply(a)
    check("an answer cut short by the cap still comes back, marked cut off",
          got == "Snake plants cope with" and a.cut_off() is True, (got, a.cut_off()))
    SRV.reset()
    a.send("And?")
    wait_reply(a)
    check("... and the next, whole answer is not", a.cut_off() is False)
    a.close()
    # DeepSeek now carries a cap too (its own API reference names
    # max_tokens), so a "length" there IS Jarvis's doing and gets the note -
    # the reverse of what this check asserted while that field was unverified.
    SRV.reset()
    SRV.script = [(200, {}, body)]
    STORE[API.KEY_TARGETS["deepseek_api"]] = KEY
    a = CB.ADAPTERS["deepseek_api"].factory()
    a.open()
    a.send("Which plants like shade?")
    wait_reply(a)
    check("with a cap sent (DeepSeek), a 'length' gets the note",
          a.cut_off() is True and sent_bodies()[0].get("max_tokens")
          == API.MOST_REPLY_TOKENS, (a.cut_off(), sent_bodies()[0]))
    a.close()
    # All of the cap spent on hidden reasoning: no answer at all.
    SRV.reset()
    empty = reply_body("")
    empty["choices"][0]["finish_reason"] = "length"
    SRV.script = [(200, {}, empty)]
    a = CB.ADAPTERS["openai_api"].factory()
    a.open()
    a.send("Which plants like shade?")
    err = expect_error(a)
    check("a cap used up before any answer ends with plain words, not 'empty'",
          err is not None and err.code == "cut_off"
          and "used up the answer length Jarvis asked for" in err.owner_words,
          err and err.owner_words)
    a.close()
    # Through the core: the transcript entry both apps read.
    clean()
    point_all()
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    SRV.script = [(200, {}, body), (200, {}, reply_body(REPLIES[1]))]
    d = deps()
    s = CB.plan("openai_api", GOAL, max_turns=2, deps=d)
    CB.start(s, deps=d, wait=True)
    replies = [t for t in CB.session_view(s)["transcript"] if t["who"] == "chatbot"]
    check("the core marks the cut-off answer, and only that one",
          [t.get("cut_off") for t in replies] == [True, None], replies)


def t_the_capped_service_stops_at_the_limit():
    """DeepSeek used to be the one service with no confirmed cap field, and
    the old worst-case check (8,000 answer + 8,000 reasoning, read at the
    from-memory price) was its only guard. Since 2026-10-06 its own API
    reference names `max_tokens`, and its price is the WORST CASE read off
    DeepSeek's own price page - so what has to hold now is: the cap is sent,
    it is computed from money that is really left, and the same arithmetic
    still refuses a message the month cannot pay for."""
    clean()
    point_all(limit=0.01)
    STORE[API.KEY_TARGETS["deepseek_api"]] = KEY
    # Worst-case price $0.30 in / $1.20 out a million (peak, cache miss:
    # https://api-docs.deepseek.com/quick_start/pricing/, read 2026-10-06).
    API.record_spend("deepseek_api", "deepseek-flash", 0, 10_000)   # $0.012 of $0.01
    a = CB.ADAPTERS["deepseek_api"].factory()
    a.open()
    why = a.before_send("Which plants like shade?")
    check("DeepSeek at its limit: refused in the existing words",
          "about $0.01 is used this month" in why
          and "would pass" not in why, why)
    try:
        a.send("Which plants like shade?")
        refused = False
    except API.ApiUnavailable as exc:
        refused = exc.code == "money_limit"
    check("... and send() refuses it too; nothing reaches the service",
          refused and not SRV.requests, (refused, len(SRV.requests)))
    a.close()
    API.set_limit("deepseek_api", 0.05)
    a = CB.ADAPTERS["deepseek_api"].factory()
    a.open()
    check("with room left it may be sent", a.before_send("Which plants like shade?") == "")
    a.send("Which plants like shade?")
    wait_reply(a)
    body = sent_bodies()[0]
    check("... and the request carries DeepSeek's own cap field, and no other",          body.get("max_tokens") == API.MOST_REPLY_TOKENS
          and "max_completion_tokens" not in body, body)
    a.close()
    text = CB.describe(CB.plan("deepseek_api", GOAL, deps=deps()))
    check("DeepSeek's card now says it asks DeepSeek to keep answers short",
          "asks DeepSeek to keep each answer short enough" in text
          and "cannot yet ask DeepSeek" not in text, text)
    lines = "\n".join(API.spent_lines())
    check("`spent` says per service how the limit is kept, DeepSeek's plainly",
          "deepseek: " in lines
          and "capped with max_tokens" in lines
          and "capped with max_completion_tokens" in lines
          and "count hidden reasoning inside that cap" in lines
          and "does not say whether hidden reasoning counts inside" in lines, lines)
    check("... and no shipped service is left with no cap at all",
          "NO CAP IS SENT" not in lines, lines)
    check("... and says DeepSeek's price was read off its own page, worst case, with the date",
          "checked against DeepSeek's own price page on 2026-10-06" in lines
          and "worst case" in lines and "off-peak is about half" in lines
          and "deepseek-flash" in lines, lines)
    check("... and never the key", KEY not in lines)


def t_money_openrouter_real_cost():
    clean()
    point_all(limit=5.0)
    STORE[API.KEY_TARGETS["openrouter_api"]] = KEY
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    # OpenRouter reports its own cost: counted instead of the estimate. (The
    # fake ignores the cap here, to keep round numbers.)
    SRV.obey = False
    SRV.script = [(200, {}, big_reply(REPLIES[0], 1_000_000, 100_000, cost=0.5))]
    a = CB.ADAPTERS["openrouter_api"].factory()
    a.open()
    a.send("Hello?")
    wait_reply(a)
    row = money_file()["months"]["2026-09"]["openrouter_api"]
    check("OpenRouter's own reported cost ($0.50) is counted, not the estimate ($0.45)",
          abs(row["dollars"] - 0.5) < 1e-9 and row.get("reported_by_service") == 1, row)
    check("... and shown for the conversation", a.usage()["cost"] == "$0.50")
    a.close()
    # Without it, OpenRouter's answer is estimated; another service's "cost"
    # field is never trusted.
    SRV.reset()
    SRV.obey = False
    SRV.script = [(200, {}, big_reply(REPLIES[0], 1_000_000, 100_000))]
    a = CB.ADAPTERS["openrouter_api"].factory()
    a.open()
    a.send("Hello?")
    wait_reply(a)
    row = money_file()["months"]["2026-09"]["openrouter_api"]
    check("OpenRouter with no reported cost: the estimate is counted",
          abs(row["dollars"] - 0.95) < 1e-9, row)
    a.close()
    SRV.reset()
    SRV.obey = False
    SRV.script = [(200, {}, big_reply(REPLIES[0], 1_000_000, 100_000, cost=0.0001))]
    a = CB.ADAPTERS["openai_api"].factory()
    a.open()
    a.send("Hello?")
    wait_reply(a)
    check("OpenAI's answer is always estimated (a 'cost' field there is ignored)",
          abs(API.spent_of("openai_api") - 0.45) < 1e-9, API.spent_of("openai_api"))
    a.close()


def t_money_no_usage_is_estimated_from_length():
    clean()
    point_all(limit=5.0)
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    body = reply_body("x" * 4000)
    body.pop("usage")
    SRV.script = [(200, {}, body)]
    a = CB.ADAPTERS["openai_api"].factory()
    a.open()
    a.send("y" * 400)
    wait_reply(a)
    row = money_file()["months"]["2026-09"]["openai_api"]
    check("an answer with no counts is estimated from its length (4 characters a piece)",
          row["prompt_tokens"] == 100 and row["completion_tokens"] == 1000
          and row.get("guessed_from_length") == 1 and row["dollars"] > 0, row)
    a.close()


def t_money_prices_and_the_command_line():
    clean()
    point_all(limit=5.0)
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    # Poe charges in points, not dollars: no dollar price is guessed for it,
    # so it is not used until the owner sets one (2026-12-26).
    check("every preset's default model has a default price, except Poe's",
          all(API.price_of(pid, p.model) for pid, p in API.PRESETS.items()
              if pid != "poe_api")
          and API.price_of("poe_api", API.PRESETS["poe_api"].model) is None)
    check("every preset names where its price is checked",
          all(p.price_page.startswith("https://") for p in API.PRESETS.values()))
    lines = []
    rc = API._main(["price", "openai", "1", "10"], out=lines.append)
    check("`price openai 1 10` corrects the price for the model in use",
          rc == 0 and API.price_of("openai_api", "gpt-5-mini")[:3] == (1.0, 10.0, "yours"),
          lines)
    API.record_spend("openai_api", "gpt-5-mini", 1_000_000, 100_000)
    check("... and the next answer is counted at the corrected price ($1 + $1 = $2)",
          abs(API.spent_of("openai_api") - 2.0) < 1e-9, API.spent_of("openai_api"))
    rc = API._main(["price", "openai", "default"], out=lines.append)
    check("`price openai default` goes back to the default, marked UNVERIFIED",
          rc == 0 and API.price_of("openai_api", "gpt-5-mini")[2] == "default"
          and "UNVERIFIED" in lines[-1], lines[-1])
    for bad in (["price", "openai", "-1", "2"], ["price", "openai", "x", "2"],
                ["price", "openai", "1", "5000"]):
        check(f"a bad price is refused: {' '.join(bad[2:])}",
              API._main(bad, out=lines.append) != 0 and API.price_of(
                  "openai_api", "gpt-5-mini")[2] == "default")
    for bad in (["limit", "openai", "abc"], ["limit", "openai", "-5"],
                ["limit", "openai", "999999"], ["limit", "nope", "5"]):
        check(f"a bad limit is refused: {' '.join(bad[1:])}",
              API._main(bad, out=lines.append) != 0
              and API.limit_of("openai_api") == 5.0)
    rc = API._main(["limit", "openai", "$7.50"], out=lines.append)
    check("`limit openai $7.50` sets $7.50", rc == 0 and API.limit_of("openai_api") == 7.5)
    rc = API._main(["limit", "openai", "none"], out=lines.append)
    check("`limit openai none` removes it, and the service is then not used",
          rc == 0 and API.limit_of("openai_api") is None
          and "No monthly money limit" in API.ready_for("openai_api"))
    lines.clear()
    API._main(["spent"], out=lines.append)
    text = "\n".join(lines)
    check("`spent` shows the month, every service and every price",
          "September 2026" in text and "October 1" in text
          and all(p.name in text for p in API.PRESETS.values())
          # Every default but DeepSeek's is still the from-memory guess and
          # says UNVERIFIED; DeepSeek's two are read off its own page and say
          # where and when instead (docs/ACCOUNT-KEYS-DESIGN.md part C). So
          # does Gemini's, and Poe has no default price at all.
          and text.count("UNVERIFIED") == len(API.PRESETS) - 3
          and "checked against DeepSeek's own price page" in text, text)
    check("... and never the key", KEY not in text and KEY[-10:] not in text)
    # A model the list does not know: no price, not used until one is set.
    CFG["openai_api_model"] = "gpt-4.1-nano"
    API._reset_models_for_tests()
    API.set_limit("openai_api", 5)
    why = API.ready_for("openai_api")
    check("a model with no price cannot be used, and the words say how to set one",
          "no price for the model \"gpt-4.1-nano\"" in why
          and "py -3 jarvis_chatbot_api.py price openai <in> <out>" in why
          and "openai.com" in why, why)
    API._main(["price", "openai", "0.1", "0.4"], out=lines.append)
    check("... and once the owner sets it, it can", API.ready_for("openai_api") == "")
    check("no route anywhere sets a limit or a price (the command line only)",
          all(w not in (HERE / "jarvis_chatbot_routes.py").read_text(encoding="utf-8")
              for w in ("set_limit", "set_price", "reset_price")))


def t_a_zero_price_is_allowed_and_says_what_it_costs():
    """E5 of the 2026-10-07 cloud-lane audit: `set_price` refused only a price
    ABOVE `MOST_PRICE`, so a price of zero was accepted in silence - and a price
    of zero is the one price that makes the monthly limit unenforceable. Every
    answer is counted as free, so the month's total stays at zero, so
    `money_check` can never reach the limit and never refuses the lane: a money
    control that looks set and cannot hold.

    The price is still ALLOWED - a service can genuinely cost nothing, and
    removing the ability to say so would be a product decision this file has no
    business making. What is fixed is the silence: the command line now says
    what a zero price means while the owner is still looking at it.
    """
    clean()
    point_all(limit=1.0)
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    lines = []
    rc = API._main(["price", "openai", "0", "0"], out=lines.append)
    said = lines[-1] if lines else ""
    check("a price of zero is accepted", rc == 0, lines)
    check("... and the words say the monthly limit cannot be reached at that price",
          "cannot be reached" in said and "recorded, not enforced" in said, said)
    check("... and it is a real price, not the same as having none",
          API.price_of("openai_api", "gpt-5-mini")[:2] == (0.0, 0.0),
          API.price_of("openai_api", "gpt-5-mini"))
    # The consequence, measured rather than asserted in prose.
    API.record_spend("openai_api", "gpt-5-mini", 5_000_000, 5_000_000)
    check("CONTROL: at a zero price a month of answers costs nothing",
          API.spent_of("openai_api") == 0.0, API.spent_of("openai_api"))
    why, _cap = API.money_check("openai_api", "gpt-5-mini", next_chars=10, next_messages=1)
    check("CONTROL: ... so the lane is never refused - exactly what the words warn about",
          why == "", why)
    # Only BOTH at zero is unenforceable: a zero input price still charges for
    # the answer, so that one must not carry the warning.
    rc = API._main(["price", "openai", "0", "1"], out=lines.append)
    check("a half-zero price is allowed and does NOT carry the warning",
          rc == 0 and "cannot be reached" not in (lines[-1] if lines else ""),
          lines[-1] if lines else "")


def t_money_file_unreadable_fails_closed():
    clean()
    point_all(limit=5.0)
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    API.money_path().write_text("{not json", encoding="utf-8")
    why = API.ready_for("openai_api")
    check("an unreadable money file: not ready, in plain words",
          "cannot be read" in why and "No API chatbot is used" in why, why)
    check("... setting a limit is refused rather than starting from nothing",
          API.set_limit("openai_api", 50)["ok"] is False)
    check("... and the file is left as it was for the owner to look at",
          API.money_path().read_text(encoding="utf-8") == "{not json")
    check("... and the words name the file, not the full path (they reach the phone)",
          str(API.money_path().parent) not in why and "api-money.json" in why, why)
    # The file breaks in the middle of a conversation: that answer still
    # comes back, and the next message is refused.
    API.money_path().unlink()
    API.set_limit("openai_api", 5)
    a = CB.ADAPTERS["openai_api"].factory()
    a.open()
    check("before: the next message may be sent", a.before_send("Hello?") == "")
    SRV.delay = 0.6
    a.send("Hello?")
    time.sleep(0.2)
    API.money_path().write_text("[1, 2", encoding="utf-8")
    got = wait_reply(a)
    check("an answer whose cost cannot be written down still comes back", got == REPLIES[0])
    check("... but the next message is refused, in plain words",
          "could not write down what" in a.before_send("And?"), a.before_send("And?"))
    a.close()
    # A file that is broken BEFORE a message: send() cannot work out the
    # cap, so it refuses that message too (fail closed).
    SRV.reset()
    a = CB.ADAPTERS["openai_api"].factory()
    a.open()
    try:
        a.send("Hello?")
        refused = ""
    except API.ApiUnavailable as exc:
        refused = exc.owner_words
    check("a file broken before a message: send() refuses it, nothing is sent",
          "cannot be read" in refused and not SRV.requests, refused)
    a.close()


def t_money_compare_near_the_limit():
    import jarvis_chatbot_compare as CMP
    clean()
    CMP._reset_for_tests()
    point_all(limit=0.01)
    STORE[API.KEY_TARGETS["openai_api"]] = KEY
    # The first answer ($0.0098) leaves too little for even a short second.
    SRV.script = [(200, {}, big_reply(REPLIES[0], 40, 4900))]
    fake = CB.FakeChatbot(list(REPLIES))
    CB.register_adapter(CB.AdapterInfo("fake", CB.FakeChatbot.name, CB.FakeChatbot.host,
                                       lambda: fake, test_only=True, how="a stand-in"))
    d = deps()
    d.allow_test_adapters = True
    c = CMP.plan(["openai_api", "fake"], GOAL, max_turns=3, deps=d)
    card = CMP.describe(c)
    check("the comparison plans with the API chatbot near its limit",
          not c.problem, c.problem)
    check("the one card shows what is left for the API chatbot, and that its money limit "
          "can make it drop out",
          "About $0.01 of $0.01 left this month for OpenAI" in card
          and "its monthly money limit" in card, card)
    CMP.start(c, deps=d, wait=True)
    api_m, fake_m = c.members
    check("the API chatbot stopped at its limit after one message",
          api_m.ended_code == "money_limit" and len(SRV.requests) == 1, api_m.ended_words)
    check("... and the other carried on to its own end",
          fake_m.turns_used == 3 and fake_m.ended_code == "limit_turns",
          (fake_m.turns_used, fake_m.ended_code))
    dropped = c.summary.get("dropped") or []
    check("the summary says which one dropped out and why",
          any(x["who"] == "ChatGPT (OpenAI API)" and "could cost up to" in x["why"]
              for x in dropped), dropped)
    CMP._reset_for_tests()
    CB.register_adapter(CB.AdapterInfo(
        "fake", CB.FakeChatbot.name, CB.FakeChatbot.host, CB.FakeChatbot, test_only=True,
        how="a stand-in on this PC that talks to nobody"))


def t_money_words_shared_with_both_apps():
    import jarvis_chatbot_routes as R
    check("both apps' money sentence is the card's, word for word",
          R.WORDS["money_left"] == API.MONEY_LEFT)
    check("the usage line has room for the estimate",
          R.WORDS["usage_line"].endswith(", about {cost}"))


# ==========================================================================
#   The cloud escalation lane's transport (docs/ACCOUNT-KEYS-DESIGN.md part C)
# ==========================================================================

def t_the_cloud_lane_resolves_to_a_real_service():
    """`jarvis-escalate` was a label read out of a LiteLLM config for a proxy
    that is not installed. It now names a service and a model this module
    actually has - DeepSeek, the service the owner chose.

    ONE LANE since 2026-10-27 (the owner's decision): `jarvis-bulk` and
    `jarvis-critic` went with it, because all three mapped to this one service
    and the difference was a label and a model name, never a route. The
    second check below is the bite that keeps them gone: a table that grew a
    second entry back would fail it. Since 2026-11-18 they, and every other
    name the table does not know, name NO service: `lane_service()` fails
    closed.
    """
    clean()
    point_all(limit=5.0)
    check("the ONE lane the shipped degrade_chain names resolves, and it is alone",
          set(API.CLOUD_LANES) == {"jarvis-escalate"},
          sorted(API.CLOUD_LANES))
    check("every lane names a real preset and a model that preset could send",
          all(pid in API.PRESETS and model for pid, model in API.CLOUD_LANES.values()),
          API.CLOUD_LANES)
    check("jarvis-escalate is DeepSeek's cheap current model",
          API.lane_service("jarvis-escalate") == ("deepseek_api", "deepseek-flash"),
          API.lane_service("jarvis-escalate"))
    check("the two lanes that went (critic, bulk) name no service at all - "
          "not in the table, and fail closed",
          "jarvis-critic" not in API.CLOUD_LANES and "jarvis-bulk" not in API.CLOUD_LANES
          and API.lane_service("jarvis-critic") == API.lane_service("jarvis-vision")
          == API.lane_service("jarvis-bulk") == ("", ""),
          (API.lane_service("jarvis-critic"), API.lane_service("jarvis-bulk"),
           API.lane_service("jarvis-vision")))
    check("a lane name nobody here knows names no service and no model",
          API.lane_service("jarvis-vision") == ("", "")
          and API.lane_service("qwen3.5:9b") == ("", ""),
          (API.lane_service("jarvis-vision"), API.lane_service("qwen3.5:9b")))
    # The owner's own [chatbot] model line still wins: the lane asks the
    # module rather than keeping a second copy of the default.
    CFG["deepseek_api_model"] = "deepseek-v4-pro"
    API._reset_models_for_tests()
    check("a model the owner set in jarvis-framework.toml is the one the lane uses",
          API.lane_service("jarvis-escalate") == ("deepseek_api", "deepseek-v4-pro"),
          API.lane_service("jarvis-escalate"))
    CFG.pop("deepseek_api_model", None)
    API._reset_models_for_tests()


def t_the_cloud_lane_sends_nothing_unless_it_can():
    """The money rule, at the point the lane is chosen: no key, no price, a
    reached limit or a message the month cannot pay for all mean None - and
    None means the caller must not send, rather than a request that leaves
    the PC and a bill nobody counted."""
    clean()
    point_all(limit=5.0)
    check("with no key saved: no lane, and nothing to send",
          API.cloud_lane("jarvis-escalate") is None)
    check("... and the reason is the module's own 'no key' sentence, not a new one",
          API.no_key_words(API.PRESETS["deepseek_api"]) == API.ready_for("deepseek_api"),
          API.ready_for("deepseek_api"))
    STORE[API.KEY_TARGETS["deepseek_api"]] = KEY
    got = API.cloud_lane("jarvis-escalate")
    # The presets are pointed at the fake server by point_all(); what a lane
    # resolves to on the owner's PC is the SAME arithmetic (that preset's own
    # base_url + /chat/completions), so this proves both: the real base URL
    # is DeepSeek's, and the lane builds its URL from the preset rather than
    # from a second copy of the address.
    was = API.PRESETS["deepseek_api"]
    try:
        API.point_at("deepseek_api", DEEPSEEK_URL)
        real = API.cloud_lane("jarvis-escalate")
    finally:
        API.PRESETS["deepseek_api"] = was
    check("with a key, a price and a limit: the lane is DeepSeek's own https endpoint",
          got and real and real["host"] == "api.deepseek.com"
          and real["url"] == DEEPSEEK_URL + "/chat/completions"
          and ORIGINAL["deepseek_api"].base_url == DEEPSEEK_URL
          and got["model"] == "deepseek-flash", (got, real))
    check("... and carries the answer-length cap, so one answer cannot pass the limit",
          got["cap"] == API.MOST_REPLY_TOKENS, got)
    check("... and the key is read only when a request is built, from the real store",
          API.lane_key("jarvis-escalate") == KEY)
    API.set_limit("deepseek_api", None)
    check("no monthly limit: no lane (the owner's rule: no limit, no conversation)",
          API.cloud_lane("jarvis-escalate") is None)
    API.set_limit("deepseek_api", 0.01)
    API.record_spend("deepseek_api", "deepseek-flash", 0, 10_000)
    check("a reached limit: no lane, so nothing is sent and nothing more is spent",
          API.cloud_lane("jarvis-escalate") is None)
    API.set_limit("deepseek_api", 0.05)
    check("... and with room again, the lane comes back",
          API.cloud_lane("jarvis-escalate") is not None)
    check("a message the month cannot pay for: no lane",
          API.cloud_lane("jarvis-escalate", chars=10_000_000) is None)
    clean()
    # A model with no price can never be sent: the lane says so rather than
    # guessing a price. (The presets stay pointed at the fake server; nothing
    # here opens a socket, because deciding a lane never does.)
    point_all(limit=5.0)
    CFG["deepseek_api_model"] = "deepseek-nobody-knows"
    API._reset_models_for_tests()
    STORE[API.KEY_TARGETS["deepseek_api"]] = KEY
    why = API.ready_for("deepseek_api")
    check("a model with no price: no lane, and the words say how to set one",
          API.cloud_lane("jarvis-escalate") is None
          and "no price for the model" in why and "py -3" in why, why)
    CFG.pop("deepseek_api_model", None)
    API._reset_models_for_tests()


def t_the_cloud_lane_status_never_carries_a_key():
    """What the apps, "What Jarvis can reach" and the desktop's health light
    read: names, models, hosts, whether each lane can be used, and the money
    left - never a key, never a message."""
    clean()
    point_all(limit=5.0)
    st = API.lane_status()
    check("one row per lane with the service and model each means",
          st["available"] and len(st["lanes"]) == len(API.CLOUD_LANES)
          and all({"lane", "pid", "model", "host", "company", "ready", "why"} <= set(r)
                  for r in st["lanes"]), st)
    check("with no key saved, no lane is ready, and each says why in plain words",
          st["ready"] == [] and all(r["why"] for r in st["lanes"]), st)
    check("... and no key is anywhere in it", KEY not in json.dumps(st), st)
    STORE[API.KEY_TARGETS["deepseek_api"]] = KEY
    st = API.lane_status()
    check("with a key and a limit, every lane is ready, each naming api.deepseek.com",
          sorted(st["ready"]) == sorted(API.CLOUD_LANES)
          and all(r["model"] for r in st["lanes"])
          and {r["lane"]: r["model"] for r in st["lanes"]}
          == {"jarvis-escalate": "deepseek-flash"}, st)
    check("... and the host it names is the preset's own (DeepSeek's, unpointed)",
          all(r["host"] == "127.0.0.1" for r in st["lanes"])
          and ORIGINAL["deepseek_api"].host == "api.deepseek.com", st)
    check("... and it carries the money view both apps already show",
          all(r["money"] and r["money"]["company"] == "DeepSeek" for r in st["lanes"]), st)
    check("... and still no key", KEY not in json.dumps(st))
    st = API.lane_status()
    check("the status opens no socket (a fake server counts requests)",
          not SRV.requests, len(SRV.requests))


def t_lane_state_is_the_one_thing_the_hud_asks():
    """`lane_state(lane)` is the seam `jarvis_hud.py` uses for a whole lane's
    transport: the service, the model the service is asked for, its own pinned
    address, its own key, the answer-length cap, and - when it cannot be used -
    this module's own sentence for why. `last_lane_state()` reads the same
    answer back for the request's Authorization header, so the address and the
    key can never disagree about which lane is being sent.

    It is remembered per THREAD, because the HUD's Handler is made per request
    and two requests at once must never be able to pick up each other's key
    (rule 3). The empty lane is how the HUD says "this hop is the local one":
    it must clear the thread, so a hop back down the degrade chain cannot leave
    a cloud lane's key behind for the next request to carry."""
    clean()
    point_all(limit=5.0)
    STORE[API.KEY_TARGETS["deepseek_api"]] = KEY
    st = API.lane_state("jarvis-escalate")
    was = API.PRESETS["deepseek_api"]
    try:
        API.point_at("deepseek_api", DEEPSEEK_URL)
        real = API.cloud_lane("jarvis-escalate")
    finally:
        API.PRESETS["deepseek_api"] = was
    check("one call answers a whole lane: service, model, address, key and cap",
          st["pid"] == "deepseek_api" and st["model"] == "deepseek-flash"
          and st["key"] == KEY and st["cap"] == API.MOST_REPLY_TOKENS
          and st["problem"] == "" and real and real["url"] == DEEPSEEK_URL + "/chat/completions"
          and ORIGINAL["deepseek_api"].base_url == DEEPSEEK_URL, st)
    check("... and the address it hands the HUD is that service's own endpoint",
          st["url"] == API.PRESETS["deepseek_api"].base_url.rstrip("/") + "/chat/completions", st)
    check("... and the header builder reads that same answer back",
          API.last_lane_state() == st, API.last_lane_state())
    check("... as a copy: a caller cannot write into what was stored",
          (lambda d: (d.update(key="someone-elses"), API.last_lane_state()["key"] == KEY)[1])(
              API.last_lane_state()), API.last_lane_state())
    # A second thread has asked nothing, so it must see nothing - and asking
    # there must not disturb this thread's answer.
    seen = {}
    t = threading.Thread(target=lambda: (seen.update(before=API.last_lane_state()),
                                         API.lane_state("jarvis-critic")),
                         name="jarvis-lane-state-test")
    t.start()
    t.join()
    check("another thread has asked nothing, so it is handed no lane and no key",
          seen["before"]["url"] == "" and seen["before"]["key"] == "", seen["before"])
    check("... and asking there does not change this thread's own answer",
          API.last_lane_state() == st, API.last_lane_state())
    cleared = API.lane_state("")
    check("the local lane clears the thread, so no cloud key can be carried onto it",
          cleared["lane"] == "" and cleared["url"] == "" and cleared["key"] == ""
          and cleared["problem"] == "" and API.last_lane_state() == cleared, cleared)
    # No key saved, a model with no price, a reached limit and a message the
    # month cannot pay for: no address, and the module's own words for why.
    clean()
    point_all(limit=5.0)
    why = API.ready_for("deepseek_api")
    st = API.lane_state("jarvis-escalate")
    check("a lane this PC cannot pay for comes back with no address, in the module's own words",
          st["url"] == "" and st["key"] == "" and st["problem"] == why
          and "API key" in why, (st, why))
    check("... and it still names the service and model, so the caller can say which lane",
          st["pid"] == "deepseek_api" and st["model"] == "deepseek-flash", st)
    check("the module's own status route is untouched by any of this: every lane "
          "listed, none ready, each saying why",
          API.lane_status()["available"] and len(API.lane_status()["lanes"]) == len(API.CLOUD_LANES)
          and API.lane_status()["ready"] == []
          and all(r["why"] for r in API.lane_status()["lanes"]), API.lane_status())
    API.lane_state("")
    clean()


# ==========================================================================
#   8b. A lane name that is not a cloud lane names NO service (2026-11-18)
# ==========================================================================

def t_an_unknown_lane_name_has_no_cloud_service():
    """FAIL CLOSED (2026-11-18, the owner's ruling). `lane_service()` used to
    map any name it did not know to DEFAULT_LANE (or the chosen provider), so
    `lane_service("qwen3.5:9b")` answered ("deepseek_api", "deepseek-flash") -
    a lane field holding a local model's name could have sent a private turn
    to a cloud service. Only a name in CLOUD_LANES now names a service; the
    empty name (the local signal) and every other name get ("", "").
    """
    clean()
    check("the empty lane name is the local signal: no service and no model",
          API.lane_service("") == ("", ""), API.lane_service(""))
    check("a local model's name is not a cloud lane",
          API.lane_service("qwen3.5:9b") == ("", ""),
          API.lane_service("qwen3.5:9b"))
    check("an old degrade_chain entry that is not in the table is not a cloud lane",
          API.lane_service("jarvis-vision") == ("", ""),
          API.lane_service("jarvis-vision"))
    check("each REAL cloud lane still names its own service and model",
          all(API.lane_service(name) == got for name, got in API.CLOUD_LANES.items()),
          {n: API.lane_service(n) for n in API.CLOUD_LANES})
    # A chosen provider must not pull an unknown name into the cloud: the
    # fallback that used to do exactly that is what was removed.
    import jarvis_presets as P
    real = P.cloud_chosen
    try:
        P.cloud_chosen = lambda: "mistral_api"
        check("... and a provider chosen in the Presets menu does not turn an "
              "unknown lane name into that provider",
              API.lane_service("qwen3.5:9b") == ("", "")
              and API.lane_service("jarvis-vision") == ("", ""),
              (API.lane_service("qwen3.5:9b"), API.lane_service("jarvis-vision")))
        check("... while a real lane still follows the chosen provider (unchanged)",
              API.lane_service("jarvis-escalate")
              == ("mistral_api", API.PRESETS["mistral_api"].model),
              API.lane_service("jarvis-escalate"))
    finally:
        P.cloud_chosen = real
    check("no choice recorded: the real lane is the table's own DeepSeek default",
          API.lane_service("jarvis-escalate") == ("deepseek_api", "deepseek-flash"),
          API.lane_service("jarvis-escalate"))


def t_a_private_turn_cannot_get_a_cloud_url_from_an_unknown_name():
    """The whole reason `lane_service()` must fail closed: the HUD's request
    builder (`jarvis_hud.py`, added by `ollama-direct.patch`) asks
    `lane_state(lane)` for the address it will open, and sends to the LOCAL
    endpoint only when that answer comes back with no url and no key. With a
    key saved and money left, a lane name that is not a cloud lane must still
    come back with no address, no key and no model - so the turn cannot leave
    this PC. A real lane is the control that proves the cloud path itself is
    live, so the safe answer cannot be a test that never had a cloud at all.
    """
    clean()
    point_all(limit=5.0)
    STORE[API.KEY_TARGETS["deepseek_api"]] = KEY
    real = API.PRESETS["deepseek_api"]
    try:
        API.point_at("deepseek_api", DEEPSEEK_URL)
        # The egress gate wants the router's own decision for the turn
        # (2026-12-25); here the control stands in for it.
        import jarvis_egress_gate as G
        with G.keep_router_yes():
            G.note_router_yes("jarvis-escalate")
            control = API.lane_state("jarvis-escalate")
    finally:
        API.PRESETS["deepseek_api"] = real
    check("control: a real cloud lane DOES resolve an address and a key",
          control["url"] == DEEPSEEK_URL + "/chat/completions" and control["key"] == KEY,
          control)
    for name in ("qwen3.5:9b", "jarvis-vision", "local", ""):
        st = API.lane_state(name)
        check(f"a private turn named {name!r} gets no cloud address, key or model",
              st["url"] == "" and st["key"] == "" and st["pid"] == ""
              and st["model"] == "", st)
    st = API.lane_state("qwen3.5:9b")
    check("... and the answer says why, in the module's own words",
          st["problem"] == API.LANE_UNKNOWN.format(lane="qwen3.5:9b"), st)
    check("... and no cloud lane is offered for that name, and no key is read",
          API.cloud_lane("qwen3.5:9b") is None and API.lane_key("qwen3.5:9b") is None,
          (API.cloud_lane("qwen3.5:9b"), API.lane_key("qwen3.5:9b")))
    check("... so the HUD's own send decision (url AND key) can only pick the local endpoint",
          not (st.get("url") and st.get("key")), st)
    check("the empty lane still clears the thread - the local signal, unchanged",
          API.lane_state("") == API.NO_LANE_STATE, API.lane_state(""))
    clean()


# ==========================================================================
#   9. The one egress gate (2026-11-16)
# ==========================================================================

def t_the_one_egress_gate_decides_every_case():
    """`jarvis_egress_gate.check_egress` is the ONE place that decides whether
    a request may leave this PC. This drives all nine of its answers directly,
    in this suite's own temp settings folder, and proves the three things a
    caller depends on: it never raises, it never sends, and a "no" carries a
    code and one plain sentence.

    The order of the questions is the order a person would ask: is this PC
    talking to itself, has the caller said the words stay here, is Lockdown
    on, is the standing cloud switch on, does this month's cap pay for it.
    The money file read here is the chatbot driver's own
    (`<settings>/chatbot/api-money.json`), which is what makes the gate and
    the driver agree about the same numbers.
    """
    import jarvis_egress_gate as G
    import jarvis_presets as P
    clean()
    chat = _TMP / "chatbot"
    chat.mkdir(parents=True, exist_ok=True)
    money = chat / API.MONEY_FILE
    switch = _TMP / "escalate-cloud.json"
    lockdown = _TMP / "lockdown.json"
    cloud = "https://api.deepseek.com/chat/completions"

    def write(path, doc):
        path.write_text(json.dumps(doc), encoding="utf-8")

    def money_doc(limit=5.0, spent=0.0):
        months = {API.month_key(): {"deepseek_api": {"dollars": spent}}} if spent else {}
        return {"version": 1, "limits": {"deepseek_api": limit}, "prices": {},
                "months": months}

    def ask(url=cloud, payload="a question", **kw):
        return G.check_egress("test_chatbot_api", url, payload, "suite", **kw)

    try:
        check("the money file the gate reads is the driver's own",
              API.money_path() == money, (API.money_path(), money))

        # 1. This PC itself. Yes always, and no settings file is read at all.
        for url in ("http://127.0.0.1:11434/v1/chat/completions",
                    "http://localhost:8000/v1/chat/completions",
                    "http://[::1]:8000/v1/chat/completions"):
            got = ask(url)
            check(f"{url} is this PC, so it is allowed and needs no setting",
                  got.allowed is True and got.reason == G.LOOPBACK and got.words == ""
                  and got.token == "", got)

        # 2. Nothing on disk: the standing cloud switch is off, and off is a no.
        got = ask()
        check("no cloud switch on this PC: refused as escalate_off, in plain words",
              got.allowed is False and got.reason == G.ESCALATE_OFF
              and got.token == "EGRESS_BLOCKED:escalate_off"
              and got.words.startswith("Nothing was sent")
              and "cloud switch" in got.words, got)

        # 3. The caller's own "this stays here" (rule 1) beats a switch that is
        #    on: nothing private is sent just because cloud use was enabled.
        write(switch, {"on": True})
        got = ask(local_only=True)
        check("local_only (email, files, credentials, stored memory) refuses "
              "even with the cloud switch on",
              got.allowed is False and got.reason == G.LOCAL_ONLY
              and "stays on this PC" in got.words, got)

        # 4. Lockdown, whose own reader fails closed.
        write(lockdown, {"on": True})
        got = ask()
        check("Lockdown on: refused as lockdown",
              got.allowed is False and got.reason == G.LOCKDOWN
              and "Lockdown is on" in got.words, got)
        lockdown.unlink()

        # 5. The monthly cap, read from the driver's own file.
        write(money, money_doc(spent=9.0))
        got = ask()
        check("the month's cap reached: refused as money_limit, naming the limit",
              got.allowed is False and got.reason == G.MONEY_LIMIT
              and "$5.00" in got.words and "used this month" in got.words, got)
        money.unlink()
        got = ask()
        check("a service with no monthly limit: refused as money_limit",
              got.allowed is False and got.reason == G.MONEY_LIMIT
              and "No monthly money limit" in got.words, got)
        money.write_text("{not json", encoding="utf-8")
        got = ask()
        check("a money file that cannot be read: refused, never allowed",
              got.allowed is False and got.reason == G.MONEY_LIMIT
              and "cannot be read" in got.words, got)

        # 6. Everything readable and inside its limit: the one way to a yes.
        write(money, money_doc())
        got = ask()
        check("switch on, a limit set and nothing spent: allowed, in no words",
              got.allowed is True and got.reason == G.ALLOWED and got.words == ""
              and got.token == "", got)

        # 7. A host no service on this PC has settings for.
        got = ask("https://example.invalid/v1/chat/completions")
        check("a host Jarvis has no settings for: refused as unknown_service",
              got.allowed is False and got.reason == G.UNKNOWN_SERVICE
              and "example.invalid" in got.words, got)

        # 8. Not a web address at all.
        for url in ("ftp://api.deepseek.com/x", "", "api.deepseek.com/x"):
            got = ask(url)
            check(f"a target that is not an http(s) address ({url!r}): bad_target",
                  got.allowed is False and got.reason == G.BAD_TARGET, got)

        # 9. The belt. A settings reader that blows up is a refusal, never an
        #    exception the caller has to catch - and never an allow.
        def boom():
            raise RuntimeError("the reader is broken")

        was = P.escalate_on
        P.escalate_on = boom
        try:
            got = ask()
        finally:
            P.escalate_on = was
        check("a settings reader that raises: config_unreadable, not an exception",
              got.allowed is False and got.reason == G.CONFIG_UNREADABLE
              and got.words.startswith("Nothing was sent"), got)

        # What each answer records, and that no payload WORD is read: only its
        # size is carried, so a private sentence cannot leak through a Decision.
        payload = "ZEBRAWORD must never be repeated anywhere"
        got = ask(payload=payload)
        check("the answer records what was asked, and reads no payload word",
              got.payload_chars == len(payload) and "ZEBRAWORD" not in repr(got)
              and got.caller == "test_chatbot_api" and got.surface == "suite"
              and got.target == cloud, got)
        check("odd payloads do not raise and are measured as nothing",
              ask(payload=None).payload_chars == 0
              and ask(payload=object()).payload_chars == 0)
        check("asking the gate sends nothing (both fake servers saw no request)",
              not SRV.requests and not ELSEWHERE.requests,
              (len(SRV.requests), len(ELSEWHERE.requests)))
    finally:
        clean()


def t_the_gate_is_asked_before_the_socket_opens():
    """The chatbot adapter asks the gate about the exact address it is about
    to open, BEFORE the request is made. A refusal ends the conversation as
    `egress_blocked` in the gate's own words and nothing reaches the server.
    Then the same adapter sends to a loopback endpoint and really does, so the
    refusal is not "everything is broken" - which is the bug this change was
    reviewed for: a gate that refuses everything is as wrong as one that lets
    everything through."""
    clean()
    STORE[API.KEY_TARGETS["deepseek_api"]] = KEY
    API.set_limit("deepseek_api", 5.0)

    def must_not_be_called(req, timeout):
        raise AssertionError("the gate let a cloud request out")

    # Even if the gate wrongly allowed it, this test must not reach the real
    # internet: the HTTP hook is replaced for the first half and put back below.
    API._HTTP = must_not_be_called
    a = API.ApiChatbot(API.PRESETS["deepseek_api"], API.model_for("deepseek_api")[0])
    try:
        a.open()
        a.send("May this leave the PC?")
        err = expect_error(a)
    finally:
        a.close()
        API._HTTP = None
    check("with the cloud switch off the adapter refuses as egress_blocked",
          err is not None and err.code == "egress_blocked",
          err and (err.code, err.owner_words))
    check("... in the gate's own words", err is not None
          and "Nothing was sent" in err.owner_words
          and "cloud switch" in err.owner_words, err and err.owner_words)
    check("... and the request was never made", not SRV.requests, len(SRV.requests))

    # A loopback endpoint is this PC talking to itself: always allowed.
    clean()
    point_all(limit=5.0)
    STORE[API.KEY_TARGETS["deepseek_api"]] = KEY
    a = API.ApiChatbot(API.PRESETS["deepseek_api"], API.model_for("deepseek_api")[0])
    a.open()
    try:
        a.send("Is this PC allowed?")
        reply = wait_reply(a)
    finally:
        a.close()
    check("a loopback endpoint is always allowed, and the message really goes",
          isinstance(reply, str) and bool(reply) and len(SRV.requests) == 1,
          (reply, len(SRV.requests)))


def t_the_browser_exception_is_one_named_caller_and_nothing_more():
    """The ONE named exception belongs to the browser, and only to the browser.

    A chatbot website has no API key and no monthly money cap on this PC, so
    the money question could never answer yes for it, and the owner's decision
    - it may go out when the standing cloud switch is on and Lockdown is off -
    would be unreachable. The gate therefore takes ONE claim, `no_money_cap`,
    and this drives every edge of it: the named driver gets its yes under the
    owner's conditions, with the claim on the record; Lockdown, the standing
    switch and any REAL monthly cap still win; and no other caller can take it,
    neither by claiming its own name nor by claiming the driver's.
    """
    import jarvis_chatbot_web as W
    import jarvis_egress_gate as G
    clean()
    switch = _TMP / "escalate-cloud.json"
    lockdown = _TMP / "lockdown.json"
    page = "https://chat.example.invalid/some/chat"
    driver = "jarvis_chatbot_web"

    def ask(caller, claim, url=page):
        return G.check_egress(caller, url, "hello there", "website",
                              no_money_cap=claim)

    try:
        check("exactly two callers may claim it: the website drivers and Gemini's "
              "free voice (2026-12-25)",
              G.NO_MONEY_CAP_CALLERS == frozenset({driver, "jarvis_live_gemini"}),
              G.NO_MONEY_CAP_CALLERS)

        # The claim skips nothing, and the switch is asked first.
        got = ask(driver, driver)
        check("the browser's claim does not skip the standing cloud switch",
              got.allowed is False and got.reason == G.ESCALATE_OFF
              and got.no_money_cap == "", got)

        # ... and Lockdown still wins with the switch already on.
        switch.write_text(json.dumps({"on": True}), encoding="utf-8")
        lockdown.write_text(json.dumps({"on": True}), encoding="utf-8")
        got = ask(driver, driver)
        check("... nor Lockdown, even with the switch on",
              got.allowed is False and got.reason == G.LOCKDOWN
              and got.no_money_cap == "", got)
        lockdown.unlink()

        # The owner's yes: switch on, Lockdown off, a page with nothing to cap.
        got = ask(driver, driver)
        check("the named driver, switch on and Lockdown off: allowed, and the "
              "claim it took is on the record",
              got.allowed is True and got.reason == G.ALLOWED and got.words == ""
              and got.token == "" and got.no_money_cap == driver
              and got.payload_chars == len("hello there"), got)

        # Every way to take it from somewhere else is refused exactly as if the
        # caller had never asked - including a caller claiming the driver's name.
        for caller, claim in (("jarvis_search", "jarvis_search"),
                              ("jarvis_search", driver),
                              (driver, ""),
                              ("jarvis_chatbot_api", driver),
                              ("", driver)):
            got = ask(caller, claim)
            check(f"it cannot be taken by another caller (caller={caller!r}, "
                  f"claim={claim!r})",
                  got.allowed is False and got.reason == G.UNKNOWN_SERVICE
                  and got.no_money_cap == "", got)

        # A real cap is never bypassed: the named driver, against a service this
        # PC does have settings for, still meets the money question.
        got = ask(driver, driver, "https://api.deepseek.com/chat/completions")
        check("... and it never bypasses a real monthly cap",
              got.allowed is False and got.reason == G.MONEY_LIMIT
              and got.no_money_cap == "" and "monthly money limit" in got.words, got)

        # The driver really asks with its own name: its own helper says yes under
        # the owner's conditions, and the gate's words are what stop it when the
        # switch goes off - so the exception is wired, not merely defined.
        check("the browser driver itself asks under its own name, and is allowed "
              "under the owner's conditions",
              W._egress_refusal(page, "hello there") == "",
              W._egress_refusal(page, "hello there"))
        switch.unlink()
        why = W._egress_refusal(page, "hello there")
        check("... and with the switch off the gate's own words are what stop it",
              why.startswith("Nothing was sent") and "cloud switch" in why, why)
    finally:
        clean()


def t_the_egress_checker_is_wired():
    """A checker that no workflow runs is green this morning and worthless the
    moment it stops being green, because nothing tells anyone - which is the
    shape this whole change exists to end. So both halves are proved here: the
    `audit` job names the checker, and the checker really exits 0 on this
    tree. (`audit` gates no merge by design; a red one is still a signal about
    main's own state.)"""
    ci = (REPO / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    check("CI runs tools/check_egress_gate.py", "tools/check_egress_gate.py" in ci)
    ran = subprocess.run([sys.executable, str(REPO / "tools" / "check_egress_gate.py")],
                         cwd=str(REPO), capture_output=True, text=True)
    check("tools/check_egress_gate.py exits 0 on this tree", ran.returncode == 0,
          (ran.stdout or "") + (ran.stderr or ""))
    check("... and it says every outbound host mention is accounted for",
          "name one of the" in (ran.stdout or "")
          and "outbound hosts" in (ran.stdout or "")
          and "allow-list" in (ran.stdout or ""), ran.stdout)


def t_shipped_and_documented():
    ps1 = (REPO / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8")
    check("shipped: in _where.SHIPPED and apply-patches.ps1",
          "jarvis_chatbot_api.py" in SHIPPED and "'jarvis_chatbot_api.py'" in ps1)
    api = (REPO / "docs" / "JARVIS-API.md").read_text(encoding="utf-8")
    arch = (REPO / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    check("JARVIS-API.md section 87 describes the API adapters",
          "jarvis_chatbot_api.py" in api and "openai_api" in api)
    check("ARCHITECTURE section 4 names every API host as a way out",
          all(p.host in arch for p in ORIGINAL.values()))
    src = (HERE / "jarvis_chatbot_api.py").read_text(encoding="utf-8")
    check("the module never imports logging or prints the key",
          "import logging" not in src and "print(self._key" not in src)


def main():
    try:
        for name, fn in list(globals().items()):
            if name.startswith("t_") and callable(fn):
                print(f"--- {name} ---")
                try:
                    fn()
                except Exception as exc:  # pragma: no cover
                    traceback.print_exc()
                    check(f"{name} ran without crashing", False, repr(exc))
    finally:
        clean()
        TS._STORE_FACTORY = None
        SRV.httpd.shutdown()
        ELSEWHERE.httpd.shutdown()
        import shutil
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
