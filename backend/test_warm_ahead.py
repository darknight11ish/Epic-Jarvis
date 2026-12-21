"""The warm-up while the owner types (jarvis_warm_ahead.py, 2026-12-21).

    python3 test_warm_ahead.py

The warm-up must send the same start a real next turn sends - the rules, the
tools and the chat so far - so this compares the bytes a real run_local_turn
sends to a fake Ollama with the bytes the warm-up sends. It also checks the
switch (off by default), the routes, the pause rule and that nothing typed is
ever sent.
"""

import json
import os
import sys
import tempfile
import threading
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_CFG = tempfile.mkdtemp(prefix="jarvis-warm-ahead-cfg-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG
os.environ["JARVIS_CONFIG_DIR"] = _CFG
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_agent.py", "jarvis_warm_ahead.py")
import _ollama_wire as W  # noqa: E402
import jarvis_agent as AG  # noqa: E402
import jarvis_warm_ahead as WA  # noqa: E402

MODEL = "jarvis-primary"
FAKE_WINDOW = 65536
FAILED, PASSED = [], []
AG._publish_step = lambda s: None
AG._record_chain = lambda steps: None


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class Fake:
    def __init__(self, loaded=True):
        self.posts: list = []
        self.loaded = loaded
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, obj):
                data = json.dumps(obj).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path == "/api/ps":
                    rows = [{"name": MODEL + ":latest", "model": MODEL + ":latest",
                             "context_length": FAKE_WINDOW}] if fake.loaded else []
                    return self._json({"models": rows})
                self.send_error(404)

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if self.path == "/api/show":
                    return self._json({"capabilities": ["completion", "tools"],
                                       "parameters": f"num_ctx {FAKE_WINDOW}"})
                fake.posts.append((self.path, raw))
                data = W.stream([("content", "ok"), ("done", "stop")], model=MODEL)
                self.send_response(200)
                self.send_header("Content-Type", W.CONTENT_TYPE_STREAM)
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def chats(self):
        return [json.loads(raw) for path, raw in self.posts if path == "/v1/chat/completions"]


def fresh():
    AG._CTX_CACHE.clear()
    AG._TOOLS_CACHE.clear()


HISTORY = [
    {"role": "user", "content": "What is a good name for a cat?"},
    {"role": "assistant", "content": "Miso is short and easy to say.  \n"},
    {"role": "user", "content": "And for a dog?"},
    {"role": "assistant", "content": "Biscuit suits a friendly one."},
]
EVERY = set(AG.TOOLS) - {"browser_control"}


def real_turn(fake, question, cid, history, **req_extra):
    fresh()
    msgs = list(history) + [{"role": "user", "content": question}]
    req = {"conversation_id": cid, "stream": True, "messages": msgs, **req_extra}
    before = len(fake.chats())
    AG.run_local_turn(msgs, MODEL, ollama_url=fake.url, stream_out=lambda b: None,
                      enabled_tools=EVERY, request=req, lane_choice=None)
    return fake.chats()[before]


def warm(fake, history, cid, **kw):
    fresh()
    before = len(fake.chats())
    out = AG.warm_prefix(MODEL, ollama_url=fake.url, enabled_tools=EVERY,
                         why="typing", history=history, conversation_id=cid, **kw)
    sent = fake.chats()[before:]
    return out, (sent[0] if sent else None)


def same_start(a: dict, b: dict) -> list:
    """What differs between a warm-up body and a real one, besides max_tokens."""
    return [k for k in set(a) | set(b)
            if k != "max_tokens" and a.get(k) != b.get(k)]


fake = Fake()

# A conversation that has had a turn: the warm-up is that start, byte for byte.
real = real_turn(fake, "hi", "conv-warm-ahead-1", HISTORY)
out, sent = warm(fake, HISTORY, "conv-warm-ahead-1")
check("the warm-up sends", out.get("state") == "warmed" and sent is not None, str(out))
if sent:
    check("the warm-up is the real turn's request except max_tokens",
          same_start(sent, real) == [], str(same_start(sent, real)))
    check("one token of answer", sent.get("max_tokens") == 1, str(sent.get("max_tokens")))

# Before any turn (a restart): the history is still a prefix of the real one.
fake2 = Fake()
AG._SHAPES.clear()
out, sent = warm(fake2, HISTORY, "conv-warm-ahead-2")
real = real_turn(fake2, "hi", "conv-warm-ahead-2", HISTORY)
check("with no earlier turn it still warms", sent is not None, str(out))
if sent:
    n = len(sent["messages"]) - 1
    check("the earlier messages are the real turn's earlier messages",
          sent["messages"][:n] == real["messages"][:n],
          json.dumps(sent["messages"][:n])[:400] + " / " + json.dumps(real["messages"][:n])[:400])

# Nothing typed goes: only the history and the fixed warm word.
out, sent = warm(fake, HISTORY, "conv-warm-ahead-1")
users = [m["content"] for m in sent["messages"] if m["role"] == "user"]
check("the newest message is only the fixed warm word", users[-1] == AG.WARM_WORD, str(users))

# A private chat: no tools, nothing remembered about it.
before_shapes = dict(AG._SHAPES)
out, sent = warm(fake, HISTORY, "conv-warm-private", private=True, temporary=True)
check("a private warm-up offers no tools", sent is not None and "tools" not in sent, str(out))
check("a warm-up remembers nothing", dict(AG._SHAPES) == before_shapes)

# Never loads a model, never while a turn runs, never on standby.
cold = Fake(loaded=False)
out, sent = warm(cold, HISTORY, "conv-x-000000")
check("a model that is not loaded is left alone",
      sent is None and out.get("state") == "skipped", str(out))
with AG._LIVE_LOCK:
    AG._LIVE["turns"] = 1
out, sent = warm(fake, HISTORY, "conv-warm-ahead-1")
with AG._LIVE_LOCK:
    AG._LIVE["turns"] = 0
check("no warm-up while a turn runs", sent is None and out.get("state") == "skipped", str(out))
real_standby = AG._power_is_standby
AG._power_is_standby = lambda: True
out, sent = warm(fake, HISTORY, "conv-warm-ahead-1")
AG._power_is_standby = real_standby
check("no warm-up on standby", sent is None and out.get("state") == "skipped", str(out))

# The switch: off by default, off means nothing is sent.
check("off by default", WA.is_on() is False)
calls = []
agent = types.SimpleNamespace(warm_target=lambda c: ("u", "m"),
                              enabled_tools_for_turn=lambda: set(),
                              warm_prefix=lambda *a, **k: calls.append(k) or {})
now = lambda fn: fn()
body = {"messages": HISTORY, "conversation_id": "conv-warm-ahead-1"}
code, out = WA.handle_post(WA.TYPING_PATH, body, spawn=now, agent=agent)
check("off: nothing happens", code == 200 and out["state"] == "off" and not calls, str(out))

code, out = WA.handle_post(WA.STATE_PATH, {"on": True})
check("turning it on", code == 200 and out["on"] is True and WA.is_on(), str(out))
code, out = WA.handle_post(WA.STATE_PATH, {"on": "yes"})
check("only true or false", code == 400, str(out))
code, out = WA.handle_get(WA.STATE_PATH)
check("the state says the power note", "power" in out.get("detail", ""), str(out))

WA._STATE["last"] = -1000.0
code, out = WA.handle_post(WA.TYPING_PATH, dict(body, private=True), spawn=now, agent=agent)
check("on: it warms", out["state"] == "started" and len(calls) == 1, str(out))
check("private is passed on", calls and calls[-1]["private"] is True
      and calls[-1]["temporary"] is True, str(calls))
code, out = WA.handle_post(WA.TYPING_PATH, body, spawn=now, agent=agent)
check("one per pause", out["state"] == "skipped" and len(calls) == 1, str(out))
code, out = WA.handle_post(WA.TYPING_PATH, {"messages": "hello"}, spawn=now, agent=agent)
WA._STATE["last"] = -1000.0
check("not a chat is refused", WA.handle_post(WA.TYPING_PATH, {"messages": "x"},
                                              spawn=now, agent=agent)[0] == 400)
WA.set_on(False)

fake.server.shutdown()
cold.server.shutdown()
fake2.server.shutdown()
print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
