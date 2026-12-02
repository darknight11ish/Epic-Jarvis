"""Five more calls to this PC's own model never use a proxy (audit 2026-12-02).

    python3 test_local_calls_no_proxy.py

THE BUG. `jarvis_local_http.py` exists because plain `urllib.request.urlopen`
sends even a 127.0.0.1 request through whatever proxy the machine names
(HTTP_PROXY, or on Windows Internet Options). Five calls to the local model
still used plain urllib: the picture card's prompt post, the model-resources
read, the presets lane check, the live lane's model list and the model-contract
"show" call. With a proxy set, the picture prompt (and the others) reached the
proxy, which is another machine (rule 1).

WHAT THIS PINS, with real sockets on 127.0.0.1 only:
  - with HTTP_PROXY pointing at a trap and NO_PROXY unset, the trap receives
    nothing and the real local service receives the request, for all five;
  - read from the source, none of the five calls urllib.request.urlopen.
"""
import ast
import os
import socket
import sys
import tempfile
import threading
import traceback
import types
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import BACKEND, require_shipped  # noqa: E402

require_shipped("jarvis_local_http.py", "jarvis_picture_card.py", "jarvis_model_resources.py",
                "jarvis_presets.py", "jarvis_live.py", "jarvis_ollama_contract.py")

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-local-calls-"))
if "jarvis_framework" not in sys.modules:
    fw = types.ModuleType("jarvis_framework")
    fw.CONFIG_DIR = _TMP
    fw.LOG_DIR = _TMP
    fw.load_framework = lambda: {}
    fw.audit_log = lambda e, d: None
    sys.modules["jarvis_framework"] = fw

import jarvis_live as LV  # noqa: E402
import jarvis_model_resources as MR  # noqa: E402
import jarvis_ollama_contract as OC  # noqa: E402
import jarvis_picture_card as PC  # noqa: E402
import jarvis_presets as PR  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class Trap:
    """A 'proxy' that records the first line of anything sent to it."""

    def __init__(self):
        self.got = []
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(16)
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            try:
                c.settimeout(2)
                data = c.recv(4096).decode("latin-1", "replace")
                self.got.append(data.splitlines()[0] if data else "(connected, sent nothing)")
                c.sendall(b"HTTP/1.0 200 OK\r\nContent-Type: application/json\r\n\r\n{}")
            except OSError:
                pass
            finally:
                c.close()


class Service:
    """The real local service."""

    def __init__(self):
        self.seen = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def _answer(self):
                n = int(self.headers.get("Content-Length") or 0)
                if n:
                    self.rfile.read(n)
                outer.seen.append(f"{self.command} {self.path}")
                body = b'{"models": [], "models_loaded": [], "version": "0", "capabilities": ["completion"]}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = _answer

            def log_message(self, *a):
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), H)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()


TRAP = Trap()
SVC = Service()
for k in ("NO_PROXY", "no_proxy"):
    os.environ.pop(k, None)
for k in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
    os.environ[k] = f"http://127.0.0.1:{TRAP.port}"

CALLS = (
    ("jarvis_picture_card._json", lambda: PC._json(SVC.base + "/api/generate", {"prompt": "SECRET-PROMPT"}, timeout=3)),
    ("jarvis_model_resources._get_json", lambda: MR._get_json(SVC.base + "/api/ps", 3)),
    ("jarvis_presets._lane_answers", lambda: PR._lane_answers(SVC.base, 3)),
    ("jarvis_live._installed_models", lambda: LV._installed_models(SVC.base)),
    ("jarvis_ollama_contract._ask", lambda: OC._ask(SVC.base, "m", timeout=3)),
)


def t_the_trap_is_real():
    import urllib.request
    TRAP.got.clear()
    try:
        urllib.request.urlopen(SVC.base + "/x", timeout=3).read()
    except Exception:
        pass
    check("plain urllib really does go to the proxy trap here", bool(TRAP.got), TRAP.got)


def t_every_call_skips_the_proxy():
    for name, call in CALLS:
        TRAP.got.clear()
        before = len(SVC.seen)
        try:
            call()
        except Exception:
            traceback.print_exc()
        check(f"{name}: the proxy trap receives nothing", not TRAP.got, TRAP.got)
        check(f"{name}: the local service receives the request", len(SVC.seen) > before)


def t_no_call_goes_back_to_plain_urllib():
    for fname, fn in (("jarvis_picture_card.py", "_json"), ("jarvis_model_resources.py", "_get_json"),
                      ("jarvis_presets.py", "_lane_answers"), ("jarvis_live.py", "_installed_models"),
                      ("jarvis_ollama_contract.py", "_ask")):
        tree = ast.parse((BACKEND / fname).read_text(encoding="utf-8"))
        node = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == fn), None)
        calls = [ast.unparse(c.func) for c in ast.walk(node or ast.Module(body=[]))
                 if isinstance(c, ast.Call)]
        if fname == "jarvis_ollama_contract.py":
            # Standard library only by its own test, so it builds an opener with
            # an empty proxy table itself.
            src = ast.unparse(node) if node is not None else ""
            check(f"{fname} {fn}() uses an opener with an empty proxy table, never plain urlopen",
                  "ProxyHandler({})" in src and "urllib.request.urlopen" not in calls, calls)
            continue
        check(f"{fname} {fn}() opens through jarvis_local_http.urlopen, and nothing else",
              "jarvis_local_http.urlopen" in calls
              and not any(c.endswith(("urlopen", "build_opener")) and c != "jarvis_local_http.urlopen"
                          for c in calls), calls)


if __name__ == "__main__":
    for fn in (t_the_trap_is_real, t_every_call_skips_the_proxy, t_no_call_goes_back_to_plain_urllib):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)
