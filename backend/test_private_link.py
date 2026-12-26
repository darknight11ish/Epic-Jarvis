"""Tailscale and Atlas: the chat answer, and a start-up that survives a missing
phone address.

    python3 test_private_link.py

No Tailscale, no network beyond 127.0.0.1 and no HUD process is used.
"""
import ast
import errno
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_private_link.py")
require_shipped("jarvis_quick.py")
import jarvis_private_link as P  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


RUNNING = {"BackendState": "Running",
           "Self": {"DNSName": "My-PC.tail1.ts.net.", "TailscaleIPs": ["100.101.2.3", "fd7a::1"]}}


def t_words():
    import os
    old = os.environ.get("JARVIS_HUD_BIND")
    try:
        os.environ["JARVIS_HUD_BIND"] = "100.101.2.3"
        said = P.words("ok", RUNNING, answers=lambda a, p: True)
        check("running: name, address and listening are said",
              "my-pc.tail1.ts.net" in said and "100.101.2.3" in said and "listening there now" in said, said)
        said = P.words("ok", RUNNING, "address", answers=lambda a, p: True)
        check("address question: the name to pair with", "pair with the name" in said, said)
        os.environ["JARVIS_HUD_BIND"] = "100.75.0.1"
        said = P.words("ok", RUNNING, answers=lambda a, p: False)
        check("another network's address is pointed out",
              "not this PC's Tailscale address" in said and "not listening" in said, said)
        os.environ["JARVIS_HUD_BIND"] = "127.0.0.1"
        said = P.words("ok", RUNNING, answers=lambda a, p: True)
        check("phone access off is said", "is off" in said, said)
        for state, word in (("NeedsLogin", "logged out"), ("Stopped", "switched off"),
                            ("NeedsMachineAuth", "approved"), ("Starting", "not ready")):
            said = P.words("ok", {"BackendState": state}, answers=lambda a, p: False)
            check(f"{state} is put in plain words", word in said, said)
        check("not installed", "not installed" in P.words("missing", None))
        check("unreadable", "could not ask" in P.words("unreadable", None))
    finally:
        if old is None:
            os.environ.pop("JARVIS_HUD_BIND", None)
        else:
            os.environ["JARVIS_HUD_BIND"] = old


def t_phrases():
    for text, do in (("is Tailscale on?", "status"), ("Is tailscale connected", "status"),
                     ("is tailscale logged out?", "status"), ("tailscale status", "status"),
                     ("am I signed in to Tailscale", "status"),
                     ("what is my PC's Tailscale address?", "address"),
                     ("what's this computer's tailscale name", "address")):
        got = Q.match(text)
        check(f"matched: {text}", got is not None and got.name == "private_link"
              and got.f.get("do") == do, got)
    for text in ("open tailscale", "turn on tailscale", "turn off tailscale",
                 "is tailscale safer than a VPN", "set up tailscale funnel"):
        got = Q.match(text)
        check(f"not claimed: {text}", got is None or got.name != "private_link", got)


def _hud_functions():
    src = (REPO / "jarvis-backend" / "jarvis_hud.py").read_text(encoding="utf-8")
    wanted = {"_PHONE_RETRY_SECONDS", "_address_not_here", "_PhoneListenerLater",
              "_serve_or_wait_for_phone"}
    nodes = [n for n in ast.parse(src).body
             if getattr(n, "name", None) in wanted
             or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in wanted)]
    ns = {}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "jarvis_hud.py", "exec"), ns)
    return ns


def t_the_start():
    ns = _hud_functions()

    def not_here():
        raise OSError(errno.EADDRNOTAVAIL, "not here")

    def taken():
        raise OSError(errno.EADDRINUSE, "taken")

    for name, build in (("a taken port is still a failure", taken),
                        ("with no listener for this PC it still fails", not_here)):
        try:
            ns["_serve_or_wait_for_phone"](build, "100.99.99.99")
            check(name, False, "no error")
        except OSError:
            check(name, True)

    stop = threading.Event()
    companion = threading.Thread(target=stop.wait, name="hud-loopback", daemon=True)
    companion.start()
    try:
        waiting = ns["_serve_or_wait_for_phone"](not_here, "100.99.99.99")
        check("a missing address waits instead of stopping Atlas",
              type(waiting).__name__ == "_PhoneListenerLater", waiting)
    finally:
        stop.set()

    class Ok(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(204)
            self.end_headers()

        def log_message(self, *a):
            pass

    tries, built = [], []

    def later():
        tries.append(1)
        if len(tries) < 3:
            raise OSError(errno.EADDRNOTAVAIL, "not yet")
        built.append(ThreadingHTTPServer(("127.0.0.1", 0), Ok))
        return built[0]

    waiting = ns["_PhoneListenerLater"](later, every=0.05)
    thread = threading.Thread(target=waiting.serve_forever, daemon=True)
    thread.start()
    for _ in range(200):
        if built:
            break
        threading.Event().wait(0.05)
    answered = False
    if built:
        with socket.create_connection(("127.0.0.1", built[0].server_port), timeout=5) as s:
            s.sendall(b"GET / HTTP/1.0\r\n\r\n")
            answered = b"204" in s.recv(100)
    check("it serves once the address appears", answered and len(tries) == 3, tries)
    waiting.shutdown()
    thread.join(5)
    check("shutdown ends it", not thread.is_alive())
    if built:
        built[0].server_close()

    idle = ns["_PhoneListenerLater"](not_here, every=60)
    thread = threading.Thread(target=idle.serve_forever, daemon=True)
    thread.start()
    idle.shutdown()
    thread.join(5)
    check("shutdown while still waiting ends it at once", not thread.is_alive())


def t_the_deploy_carries_it():
    sys.path.insert(0, str(REPO / "tools"))
    import reconcile_live_backend as R
    source = (REPO / "jarvis-backend" / "jarvis_hud.py").read_text(encoding="utf-8")
    helpers = "\n".join(R._delta_lines(R.PHONE_WAIT_HELPERS_FILE))
    base = [ast.dump(n) for n in ast.parse(source).body]
    check("the helper delta is the base's own code",
          all(base.count(ast.dump(n)) == 1 for n in ast.parse(helpers).body))
    check("the base's main() uses it",
          any(isinstance(n, ast.Call) and getattr(n.func, "id", None) == "_serve_or_wait_for_phone"
              for f in ast.parse(source).body if getattr(f, "name", None) == "main"
              for n in ast.walk(f)))
    order = list(R.DELTA_TABLE)
    check("the start delta comes after the phone-listener start delta",
          order.index("hud-phone-listener-start.patch") < order.index("hud-phone-wait-start.patch"))


if __name__ == "__main__":
    for fn in (t_words, t_phrases, t_the_start, t_the_deploy_carries_it):
        fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)
