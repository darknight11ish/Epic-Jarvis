"""What left this PC (jarvis_outside_log): the list, the hook, and what it never keeps.

    python3 backend/test_outside_log.py

A real socket hook against a server on this machine (the test tells the module
to treat loopback as "the internet" for its own run - the real module ignores
loopback, which is checked first).
"""
import json
import os
import socket
import sys
import tempfile
import threading
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_outside_log.py")
os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="jarvis-outside-")
import jarvis_outside_log as L  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


# -- naming -------------------------------------------------------------------
check("this PC talking to itself is never listed", L.where_of("127.0.0.1") == "this_pc" and L.where_of("::1") == "this_pc")
check("your own network and a tailnet are 'home', anything else the internet",
      L.where_of("192.168.1.20") == "home" and L.where_of("100.101.2.3") == "home"
      and L.where_of("8.8.8.8") == "internet" and L.where_of("not an ip") == "internet")
check("a host reads as its service", L.service_of("api.github.com") == "GitHub"
      and L.service_of("objects.githubusercontent.com") == "GitHub"
      and L.service_of("cdn-lfs.huggingface.co") == "Hugging Face"
      and L.service_of("odd.example.org") == "odd.example.org")
check("a feature reads in plain words", L.feature_of("jarvis_news") == "News"
      and L.feature_of("jarvis_some_new_thing") == "Some new thing")

# -- the hook on a real connection ----------------------------------------------
srv = socket.socket()
srv.bind(("127.0.0.1", 0))
srv.listen(5)
port = srv.getsockname()[1]


def serve():
    for _ in range(2):
        c, _ = srv.accept()
        data = c.recv(100)
        c.sendall(b"y" * 40 if data else b"")
        c.close()


threading.Thread(target=serve, daemon=True).start()
real_where = L.where_of
check("the hook starts", L.start() is True and L.view()["running"] is True)
c = socket.create_connection(("127.0.0.1", port))
c.sendall(b"x" * 10)
c.recv(100)
c.close()
check("a real loopback connection is ignored by the real rule", L.view()["total"] == 0, L.view())
L.where_of = lambda ip: "internet"          # this run only
fake = types.ModuleType("jarvis_fake_feature")
fake.__dict__["socket"] = socket
exec("def go(port):\n    c = socket.create_connection(('127.0.0.1', port))\n    c.sendall(b'x' * 10)\n    c.recv(100)\n    c.close()\n", fake.__dict__)
fake.go(port)
v = L.view()
row = v["items"][0] if v["items"] else {}
check("the connection is listed with its feature, size and number",
      v["total"] == 1 and row.get("feature") == "Fake feature" and row.get("connections") == 1
      and row.get("bytes_out") == 10 and row.get("bytes_in") == 40, v)
check("the list is kept on this PC, as host and counts only",
      all(set(json.loads(x)) == {"t", "feature", "host", "where", "n", "out", "in"}
          for x in L.path().read_text().splitlines()))
check("nothing of what was sent is in the file", "xxxx" not in L.path().read_text())
L.where_of = real_where
L.stop()
check("the hook comes out cleanly and the sockets work again", L.view()["running"] is False
      and getattr(socket.socket.connect, "__module__", "") != "jarvis_outside_log")

L.path().unlink()
# -- a reply read after the socket was closed (urllib does this) --------------------
import http.server  # noqa: E402
import urllib.request  # noqa: E402


class _Big(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "50000")
        self.end_headers()
        self.wfile.write(b"z" * 50000)

    def log_message(self, *a):
        pass


web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Big)
threading.Thread(target=web.serve_forever, daemon=True).start()
L.where_of = lambda ip: "internet"
L.start()
with urllib.request.urlopen(f"http://127.0.0.1:{web.server_port}/") as r:
    r.read()
v = L.view()
got_in = sum(i["bytes_in"] for i in v["items"])
check("every byte of a reply is counted, not just the first piece", got_in >= 50000, got_in)
L.where_of = real_where
L.stop()
web.shutdown()
L.path().unlink()
# -- the reading ------------------------------------------------------------------
L.record("News", "api.open-meteo.com", "internet", 100, 900, at=1_000_000)
L.record("News", "api.open-meteo.com", "internet", 50, 100, at=1_000_030)
L.record("Email", "imap.gmail.com", "internet", 10, 20, at=1_000_000 + 7200)
v = L.view(days=30, now=1_000_000 + 8000)
check("rows in one hour for one feature and service are one row, newest first",
      [i["feature"] for i in v["items"]] == ["Email", "News"] and v["items"][1]["connections"] == 2
      and v["items"][1]["bytes_out"] == 150 and v["items"][1]["service"] == "Open-Meteo", v["items"])
check("the totals add up", v["bytes_out"] == 160 and v["bytes_in"] == 1020)
check("it says in words what it cannot see", len(v["cannot_see"]) >= 5
      and any("update check" in s for s in v["cannot_see"]) and any("phone" in s for s in v["cannot_see"]))
check("an old row is dropped from the file", L.prune(now=1_000_000 + 40 * 86400) == 0)
code, out = L.handle_get(L.PATH, "days=3")
check("GET /api/outside-log answers with the list", code == 200 and out["ok"] and out["days"] == 3)
check("the base copy is the same file",
      (HERE / "jarvis_outside_log.py").read_bytes() == (HERE.parent / "jarvis-backend" / "jarvis_outside_log.py").read_bytes())
src = (HERE / "jarvis_outside_log.py").read_text(encoding="utf-8")
check("the module never sends anything anywhere", not any(f"import {w}" in src for w in ("urllib", "requests", "subprocess", "http")))

# -- the route's install ---------------------------------------------------------------
class _H:
    sent = []

    def __init__(self, path):
        self.path = path

    def do_GET(self):
        return "other"

    def _send(self, code, body):
        _H.sent.append((code, body))
        return code


L.install(_H, origin_ok=lambda h: True, token_ok=lambda h: True, read_body=None)
check("every other route goes straight on", _H("/api/other").do_GET() == "other")
check("its own route answers with the list", _H("/api/outside-log?days=2").do_GET() == 200
      and _H.sent[-1][1]["days"] == 2)
class _H2(_H):
    pass


_H2.do_GET = lambda self: "other"
L.install(_H2, origin_ok=lambda h: True, token_ok=lambda h: False, read_body=None)
check("a request without the token is refused, not answered", _H2("/api/outside-log").do_GET() == 401
      and _H.sent[-1][0] == 401)
L.stop()

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
