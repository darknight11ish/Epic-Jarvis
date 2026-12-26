"""A browser with no app, against the REAL server (jarvis_browser.py).

The page suite for the browser adapter serves the page from a stand-in server
that asks for no key, so it could not see that a real PC answered a new iPad
with a "401" text page. This starts the real `jarvis_hud.py` and talks to it.

    python backend/test_browser.py
"""
from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import BACKEND, REPO, require_shipped  # noqa: E402

require_shipped("jarvis_browser.py", "jarvis_devices.py")

import jarvis_browser as B  # noqa: E402

PASSED, FAILED = [], []
SHARED = "S" * 43


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class Store:
    """Stands in for Credential Manager."""
    def __init__(self):
        self.value = None

    def write(self, v):
        self.value = v

    def read(self):
        return self.value


def free_pair() -> int:
    for _ in range(50):
        with socket.socket() as a:
            a.bind(("127.0.0.1", 0))
            port = a.getsockname()[1]
        try:
            with socket.socket() as b:
                b.bind(("127.0.0.1", port + 1))
        except OSError:
            continue
        return port
    raise RuntimeError("no two free ports in a row")


# ---------------------------------------------------------------- pure checks

check("a mesh name is accepted only when Origin is exactly where it was sent",
      B.mesh_name_origin("http://mypc.nord:4719", "mypc.nord:4719", https=False)
      == "http://mypc.nord:4719"
      and B.mesh_name_origin("https://a.tail1.ts.net:4720", "a.tail1.ts.net:4720", https=True)
      == "https://a.tail1.ts.net:4720")
check("...and nothing else is",
      not any(B.mesh_name_origin(o, h, https=False) for o, h in (
          ("http://evil.example", "evil.example"),
          ("http://evil.example", "mypc.nord:4719"),
          ("http://mypc.nord.evil.example:4719", "mypc.nord.evil.example:4719"),
          ("https://mypc.nord:4719", "mypc.nord:4719"),
          ("http://u@mypc.nord:4719", "u@mypc.nord:4719"),
          ("", "mypc.nord:4719"))))
for bad in (["example.com"], ["192.168.1.5"], ["8.8.8.8"], ["http://mypc.nord"], [], ["x.local"]):
    try:
        B.check_hosts(bad)
    except ValueError:
        check(f"a certificate is refused for {bad}", True)
    else:
        check(f"a certificate is refused for {bad}", False)

# ------------------------------------- learning a mesh name needs a real key
# 2026-12-26 security review: any mesh peer could add a name before any key
# check, and the list had no limit. A stand-in handler and stand-in devices
# module drive the real install() wrapper.
def _learning_checks():
    import types
    learn_dir = Path(tempfile.mkdtemp(prefix="jarvis-browser-learn-"))
    saved = (B.tls_dir, B.have_certificate, os.environ.get("JARVIS_HUD_ORIGINS"))
    B.tls_dir = lambda: learn_dir
    B.have_certificate = lambda: False
    os.environ["JARVIS_HUD_ORIGINS"] = "http://set-by-hand.example:4719"
    good = "jdk1.good"
    dev = types.SimpleNamespace(
        KEY_PREFIX="jdk1.",
        _peer_local=lambda h: ("100.64.0.9", False),
        from_this_pc=lambda peer, local: False,
        mesh_peer=lambda peer, local: "mesh",
        _is_https=lambda h: False,
        _bucket_blocked=lambda h: getattr(h, "blocked", False),
        _presented_key=lambda h: h.headers.get("X-Jarvis-Token") or "",
        check_device_key=lambda k: ("ipad", None) if k == good else (None, "device_removed"))

    class Handler:
        path = "/api/events"

        def __init__(self, host, key="", blocked=False):
            self.headers = {"Origin": f"http://{host}", "Host": host}
            if key:
                self.headers["X-Jarvis-Token"] = key
            self.blocked = blocked

        def do_GET(self):
            return "server"

        def do_POST(self):
            return "server"

    try:
        B.install(Handler, devices=dev, token_ok=lambda h: False)
        names = lambda: os.environ.get("JARVIS_HUD_ORIGINS", "").split(",")
        Handler("nokey.nord:4719").do_POST()
        check("a mesh peer with no key learns no name",
              "http://nokey.nord:4719" not in names(), names())
        Handler("badkey.nord:4719", key="jdk1.bad").do_POST()
        check("...nor with a wrong key", "http://badkey.nord:4719" not in names(), names())
        Handler("blocked.nord:4719", key=good, blocked=True).do_POST()
        check("...nor while the key check has blocked that peer",
              "http://blocked.nord:4719" not in names(), names())
        Handler("ipad.nord:4719", key=good).do_POST()
        check("a real device key's request is remembered", "http://ipad.nord:4719" in names(),
              names())
        for i in range(B.MAX_NAMES + 5):
            Handler(f"pc{i}.nord:4719", key=good).do_POST()
        mesh = [o for o in names() if o.endswith(":4719") and ".nord" in o]
        check(f"the learned names stop at {B.MAX_NAMES}, newest kept",
              len(mesh) == B.MAX_NAMES and f"http://pc{B.MAX_NAMES + 4}.nord:4719" in mesh,
              mesh)
        check("an origin set by hand is never dropped by the limit",
              "http://set-by-hand.example:4719" in names(), names())
    finally:
        B.tls_dir, B.have_certificate = saved[0], saved[1]
        if saved[2] is None:
            os.environ.pop("JARVIS_HUD_ORIGINS", None)
        else:
            os.environ["JARVIS_HUD_ORIGINS"] = saved[2]
        shutil.rmtree(learn_dir, ignore_errors=True)


_learning_checks()

# ------------------------------------------------------------- the real server

# A real install (JARVIS_BACKEND) has the server in it. The sweep's staged folder
# (run_suites.py) holds only the shipped modules, so it uses the published base.
SERVER = (BACKEND if os.environ.get("JARVIS_BACKEND") and (BACKEND / "jarvis_hud.py").is_file()
          else REPO / "jarvis-backend")
tmp = Path(tempfile.mkdtemp(prefix="jarvis-browser-"))
app, config = tmp / "app", tmp / "config"
shutil.copytree(SERVER, app, ignore=shutil.ignore_patterns("__pycache__"))
config.mkdir()

try:
    import cryptography  # noqa: F401
    HAVE_CRYPTO = True
except ImportError:
    HAVE_CRYPTO = False

store = Store()
if HAVE_CRYPTO:
    os.environ["OPENJARVIS_CONFIG_DIR"] = str(config)
    B.make_certificate(["mypc.nord", "100.64.0.5"], store=store)
    key_text = (config / "browser-https" / "server.key").read_text()
    check("the server's key is written encrypted", "ENCRYPTED PRIVATE KEY" in key_text)
    check("no authority key is kept",
          sorted(p.name for p in (config / "browser-https").iterdir() if p.suffix == ".key")
          == ["server.key"])
    from cryptography import x509
    ca = x509.load_pem_x509_certificate((config / "browser-https" / "ca.crt").read_bytes())
    limits = ca.extensions.get_extension_for_class(x509.NameConstraints)
    permitted = {str(n.value) for n in limits.value.permitted_subtrees}
    check("the authority can only vouch for these names and addresses",
          limits.critical and permitted == {"mypc.nord", "localhost", "100.64.0.5/32",
                                            "127.0.0.1/32", "::1/128"}, str(permitted))

port = free_pair()
env = dict(os.environ, HOME=str(tmp), USERPROFILE=str(tmp), OPENJARVIS_CONFIG_DIR=str(config),
           JARVIS_HUD_BIND="127.0.0.1", JARVIS_HUD_PORT=str(port), HUD_TOKEN=SHARED,
           JARVIS_BROWSER_TLS_PASSPHRASE=store.value or "", NO_PROXY="*")
env.pop("JARVIS_HUD_ORIGINS", None)

added = subprocess.run([sys.executable, "-B", "jarvis_devices.py", "--add-device", "iPad",
                        "--kind", "tablet"], cwd=app, env=env, capture_output=True,
                       text=True, timeout=120)
found = re.search(r"jdk1\.[A-Za-z0-9_.-]+", added.stdout)
check("a browser's key can be made on the PC", bool(found), added.stdout + added.stderr)
KEY = found.group(0) if found else ""

# The server is started through a small launcher that stands in for two things
# this machine cannot do, both only for the "Sign in a browser" checks below: a
# request carrying X-Test-Mesh counts as coming from another device on the mesh,
# and the pair_device card is answered "yes" after a moment (a real PC asks the
# owner with Windows Hello; test_devices.py drives the gate's own rules).
(tmp / "launch.py").write_text("""
import json, runpy, sys, time, types
sys.path.insert(0, ".")
import jarvis_devices as D
real = D._peer_local
CARD = sys.argv[1]
D._peer_local = lambda h: (("100.64.0.9", "100.64.0.5")
                           if h.headers.get("X-Test-Mesh") else real(h))
def card(action, detail, prompt):
    open(CARD, "w", encoding="utf-8").write(json.dumps([action, detail, prompt]))
    time.sleep(3)
    return types.SimpleNamespace(tier="ask", allowed=True, outcome="approved",
                                 request_id=None, reason="")
D._gate = card
sys.argv = ["jarvis_hud.py"]
runpy.run_path("jarvis_hud.py", run_name="__main__")
""", encoding="utf-8")

log = open(tmp / "server.log", "w", encoding="utf-8")
server = subprocess.Popen([sys.executable, "-B", str(tmp / "launch.py"),
                           str(tmp / "card.json")], cwd=app, env=env,
                          stdout=log, stderr=subprocess.STDOUT)


class ByName(http.client.HTTPSConnection):
    """Connects here, but checks the certificate against the PC's mesh name,
    the way an iPad on the mesh does."""
    def connect(self):
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname="mypc.nord")


#: Runs the sign-in page's OWN script in Node, as an iPad's Safari would:
#: stand-ins for the handful of page things it touches, and a fetch that sends
#: what Safari would (Host, Origin) to the real server, from the mesh.
PAGE_DRIVER = r"""
const fs = require("fs"), http = require("http");
const [page, port, hash, typed] = [process.argv[2], +process.argv[3], process.argv[4], process.argv[5]];
const script = /<script[^>]*>([\s\S]*)<\/script>/.exec(fs.readFileSync(page, "utf8"))[1];
const host = "mypc.nord:" + port, out = { cookie: "", words: "", errors: [] };
const els = {};
function el(id) {
  if (!els[id]) els[id] = { id, value: "", hidden: true, disabled: false, listeners: {},
    set textContent(v) { this.text = v; if (id === "w" && v) out.words = v;
      if (id === "e" && v) { out.errors.push(v); done(); } },
    get textContent() { return this.text || ""; },
    addEventListener(k, f) { this.listeners[k] = f; }, click() { this.listeners.click(); } };
  return els[id];
}
function done() { out.hash = location.hash; console.log(JSON.stringify(out)); process.exit(0); }
const location = { hash: hash, pathname: "/sign-in", replace: () => done() };
const history = { replaceState: () => { location.hash = ""; } };
const navigator = { userAgent: "Mozilla/5.0 (Macintosh; Intel Mac OS X) Safari", maxTouchPoints: 5 };
function fetch(path, opts) {
  return new Promise((resolve, reject) => {
    const headers = Object.assign({ Host: host, Origin: "http://" + host, "X-Test-Mesh": "1",
      "Content-Length": Buffer.byteLength(opts.body) }, opts.headers);
    const req = http.request({ host: "127.0.0.1", port, path, method: opts.method, headers }, (res) => {
      let body = "";
      res.on("data", (d) => { body += d; });
      res.on("end", () => {
        if (res.headers["set-cookie"]) out.cookie = res.headers["set-cookie"][0];
        if (path === "/api/pair/collect" && res.statusCode === 200) out.collected = body;
        resolve({ status: res.statusCode, ok: res.statusCode < 300,
                  json: () => Promise.resolve(JSON.parse(body)) });
      });
    });
    req.on("error", reject);
    req.end(opts.body);
  });
}
setTimeout(() => { out.errors.push("timed out"); done(); }, 40000);
new Function("document", "location", "history", "navigator", "fetch", script)(
  { getElementById: el }, location, history, navigator, fetch);
if (typed) { el("c").value = typed; el("go").click(); }
"""


def browser_sign_in_checks():
    """"Sign in a browser", end to end against the real server: the PC starts
    it, the page's own script claims, the card is answered, the cookie works."""
    node = shutil.which("node")
    status, _, body = ask("/sign-in", headers={"X-Test-Mesh": "1"})
    check("the QR code's page is served to a device on the mesh, with no key",
          status == 200 and "Sign in a browser" in body and SHARED not in body, f"{status}")
    check("...and only runs its own script",
          "default-src 'none'" in ask("/sign-in")[1].get("Content-Security-Policy", ""))
    if not node:
        print("Not run: node is not installed, so the page's script was not driven")
        return
    (tmp / "page.html").write_text(body, encoding="utf-8")
    (tmp / "driver.js").write_text(PAGE_DRIVER, encoding="utf-8")

    def start():
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        conn.request("POST", "/api/pair/start",
                     body=json.dumps({"address": "mypc.nord", "for": "browser"}),
                     headers={"X-Jarvis-Token": SHARED, "X-Jarvis-Client": "hud",
                              "Content-Type": "application/json"})
        r = conn.getresponse()
        got = json.loads(r.read())
        conn.close()
        return r.status, got

    for way in ("scanned link", "typed code"):
        status, started = start()
        check(f"{way}: the PC starts a browser sign-in", status == 200 and "qr" in started,
              f"{status} {started}")
        if status != 200:
            return
        link = urlsplit(started["qr"])
        args = [node, str(tmp / "driver.js"), str(tmp / "page.html"), str(port)]
        args += ["#" + link.fragment] if way == "scanned link" else ["", started["code"]]
        ran = subprocess.run(args, capture_output=True, text=True, timeout=120)
        try:
            seen = json.loads(ran.stdout.strip().splitlines()[-1])
        except Exception:
            check(f"{way}: the page's script runs", False, ran.stdout + ran.stderr)
            return
        card_file = tmp / "card.json"
        card = json.loads(card_file.read_text(encoding="utf-8")) if card_file.is_file() else ["", "", ""]
        words = seen["words"].split(" \u00b7 ")
        check(f"{way}: the page shows the same four words as the card",
              len(words) == 4 and card[0] == "pair_device" and " \u00b7 ".join(words) in card[2],
              f"{seen} {card}")
        key = seen["cookie"].split(";")[0].partition("=")[2]
        check(f"{way}: approved, the PC sets the cookie and the page never gets the key",
              key.startswith("jdk1.") and "HttpOnly" in seen["cookie"]
              and "jdk1." not in seen.get("collected", "jdk1."), str(seen))
        check(f"{way}: the secret left the address bar", seen.get("hash") == "", str(seen))
        status, _, page = ask("/", headers={"Cookie": f"jarvis_token={key}"})
        check(f"{way}: and that browser is signed in", status == 200
              and "hud-web-bridge.js" in page, str(status))


def ask(path, *, method="GET", headers=None, host=None, tls=None):
    if tls:
        conn = ByName("mypc.nord", port + 1, timeout=20, context=tls)
    else:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        head = dict(headers or {})
        if host:
            head["Host"] = host
        conn.request(method, path, headers=head)
        r = conn.getresponse()
        body = b"" if r.headers.get("Content-Type", "").startswith("text/event-stream") else r.read()
        return r.status, r.headers, body.decode("utf-8", "replace")
    finally:
        conn.close()


try:
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline and server.poll() is None:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            break
        except OSError:
            time.sleep(0.2)
    else:
        check("the server starts", False, f"exit code {server.poll()}")
        raise SystemExit(1)

    status, headers, body = ask("/")
    check("a browser with no key gets the sign-in page, not a text error",
          status == 401 and "Sign in to Atlas" in body
          and headers["Content-Type"].startswith("text/html"), f"{status} {body[:200]}")
    check("...which carries no key and nothing of the owner's",
          SHARED not in body and (not KEY or KEY not in body))
    policy = headers.get("Content-Security-Policy", "")
    check("...and may only run its own script",
          "default-src 'none'" in policy and "unsafe-inline" not in policy, policy)
    check("the rest of the server is still closed without a key",
          ask("/theme.css")[0] == 401
          and ask("/api/status", headers={"X-Jarvis-Client": "hud"})[0] == 401)

    check("the Home Screen name and icon come without a sign-in",
          ask("/manifest.webmanifest")[0] == 200 and ask("/apple-touch-icon.png")[0] == 200
          and ask("/icons/jarvis-192.png")[0] == 200)

    status, headers, _ = ask(f"/?token={KEY}")
    cookie = headers.get("Set-Cookie", "")
    check("a device key in the address is swapped for the cookie and leaves the address",
          status == 303 and headers.get("Location") == "/"
          and cookie.startswith(f"jarvis_token={KEY};") and "HttpOnly" in cookie
          and "Secure" not in cookie, f"{status} {headers}")
    check("a made-up device key is not",
          "Set-Cookie" not in ask("/?token=jdk1.d00000000." + "a" * 43)[1])

    signed = {"Cookie": f"jarvis_token={KEY}"}
    status, _, body = ask("/", headers=signed)
    check("signed in, the real page is served",
          status == 200 and "hud-web-bridge.js" in body, str(status))
    check("...with its files", ask("/theme.css", headers=signed)[0] == 200
          and ask("/hud-web-bridge.js", headers=signed)[0] == 200)
    check("...and live updates",
          ask("/api/events", headers=dict(signed, **{"X-Jarvis-Client": "hud"}))[0] == 200)

    name = f"mypc.nord:{port}"
    status, headers, body = ask("/api/devices/web-session", method="POST", host=name,
                                headers={"Origin": f"http://{name}", "X-Jarvis-Token": KEY,
                                         "X-Jarvis-Client": "hud", "Content-Length": "0"})
    check("signing in works by the PC's .nord name", status == 200
          and "jarvis_token=" in headers.get("Set-Cookie", ""), f"{status} {body}")
    status, _, body = ask("/api/devices/web-session", method="POST", host=name,
                          headers={"Origin": "http://evil.example", "X-Jarvis-Token": KEY,
                                   "Content-Length": "0"})
    check("another site's Origin is still refused", status == 403, f"{status} {body}")

    browser_sign_in_checks()

    if HAVE_CRYPTO:
        status, headers, body = ask("/atlas-certificate.crt")
        check("the public certificate can be downloaded to install it",
              status == 200 and "BEGIN CERTIFICATE" in body and "PRIVATE" not in body
              and headers["Content-Type"] == "application/x-x509-ca-cert", str(status))
        trust = ssl.create_default_context(cafile=str(config / "browser-https" / "ca.crt"))
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port + 1), timeout=0.5).close()
                break
            except OSError:
                time.sleep(0.2)
        status, headers, body = ask("/", tls=trust)
        check("https answers, with a certificate the installed authority vouches for",
              status == 401 and "Sign in to Atlas" in body, f"{status}")
        secure = f"mypc.nord:{port + 1}"
        status, headers, body = ask("/api/devices/web-session", method="POST", tls=trust,
                                    headers={"Origin": f"https://{secure}", "Content-Length": "0",
                                             "X-Jarvis-Token": KEY, "X-Jarvis-Client": "hud"})
        check("...and its cookie is marked for https only",
              status == 200 and "Secure" in headers.get("Set-Cookie", ""), f"{status} {body}")
    else:
        print("skip  https: the cryptography package is not installed here")
finally:
    server.terminate()
    try:
        server.wait(timeout=20)
    except subprocess.TimeoutExpired:
        server.kill()
    log.close()
    if FAILED or sys.exc_info()[0] is not None:
        print((tmp / "server.log").read_text(encoding="utf-8", errors="replace")[-3000:])
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
