"""test_private_chat_on_disk.py - a private chat through the RUNNING server, then
every file it left on the disk.

    python -B backend/test_private_chat_on_disk.py

test_private_chat.py proves each guard by itself, lifted out of the server.
Nothing sent a private or incognito message to a real server and then looked at
the disk (2026-12-30). This does:

  * the server is the one a new PC gets: the published folder with the finished
    files `tools/finish_new_install.py` writes (the folder alone is NOT enough:
    without private-chat.patch it ignores the private mark, and this fails);
  * the messages go over HTTP to /api/chat, as the apps send them;
  * then every file under the server's whole home folder is read - databases,
    their -wal files, logs, the server's own output - while it runs and again
    after it has shut down.

A PRIVATE chat must leave not one byte changed anywhere. An INCOGNITO chat (the
app's "temporary") keeps small counts about the turn, but none of its words.

What makes a clean disk mean something: an ordinary chat goes first, and its
words ARE found - in the to-do file by the same search, and in the chat history
by asking the server for it (the history file itself is encrypted).

STAND-INS: the model (a small Ollama look-alike on this PC that repeats the
marker back) and Windows Credential Manager (a dictionary, so the encrypted chat
history can be kept at all). No real model, microphone, app or account.
"""
from __future__ import annotations

import http.client
import http.server
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import BACKEND, REPO, require_shipped  # noqa: E402

require_shipped("jarvis_private_chat.py", "jarvis_chat_log.py")
sys.path.insert(0, str(REPO / "tools"))

PASSED, FAILED = [], []
TOKEN = "S" * 43
#: The word the model is made to fail on.
BREAK = "BREAKTHEMODEL"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {str(detail)[:1500]}" if detail and not cond else ""))


try:
    import cryptography  # noqa: F401
except ImportError:
    print("Not run: cryptography is not installed, so the server cannot keep a chat history "
          "and a clean disk would prove nothing")
    sys.exit(1)


# --------------------------------------------------------- the pretend model

ASKED: list = []


class Model(http.server.BaseHTTPRequestHandler):
    """Ollama's few answers. Its reply repeats the last thing it was told."""

    def log_message(self, *_a):
        pass

    def _json(self, doc, status=200):
        raw = json.dumps(doc).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self._json({"version": "0.6.0", "models": [
            {"name": "local:latest", "model": "local:latest", "size": 1, "details": {}}]})

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(size) or b"{}")
        if self.path == "/api/show":
            return self._json({"model_info": {}, "details": {},
                               "capabilities": ["completion", "tools"]})
        if "embed" in self.path:
            return self._json({"embeddings": [[0.1] * 8], "embedding": [0.1] * 8})
        text = json.dumps(body)
        ASKED.append(text)
        if BREAK in text:
            return self._json({"error": f"it broke on {text[-200:]}"}, status=500)
        said = "You said: " + str((body.get("messages") or [{}])[-1].get("content"))
        self.send_response(200)
        if self.path.startswith("/v1/"):
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for part in ({"delta": {"content": said}, "index": 0},
                         {"delta": {}, "finish_reason": "stop", "index": 0}):
                self.wfile.write(b"data: " + json.dumps({"choices": [part]}).encode() + b"\n\n")
            self.wfile.write(b"data: [DONE]\n\n")
        else:
            self.send_header("Content-Type", "application/x-ndjson")
            self.end_headers()
            for doc in ({"message": {"role": "assistant", "content": said}, "done": False},
                        {"message": {"role": "assistant", "content": ""}, "done": True,
                         "done_reason": "stop"}):
                self.wfile.write(json.dumps(doc).encode() + b"\n")


model = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
threading.Thread(target=model.serve_forever, daemon=True).start()
MODEL_URL = f"http://127.0.0.1:{model.server_port}"

# --------------------------------------------------------- the real server

tmp = Path(tempfile.mkdtemp(prefix="jarvis-private-disk-"))
app, home = tmp / "app", tmp / "home"
config = home / ".openjarvis"
config.mkdir(parents=True)
if os.environ.get("JARVIS_BACKEND") and (BACKEND / "jarvis_hud.py").is_file():
    shutil.copytree(BACKEND, app, ignore=shutil.ignore_patterns("__pycache__"))
else:
    import finish_new_install as NEW
    shutil.copytree(REPO / "jarvis-backend", app, ignore=shutil.ignore_patterns("__pycache__"))
    for name, text in NEW.build(REPO).items():
        (app / name).write_text(text, encoding="utf-8", newline="")

(tmp / "launch.py").write_text("""
import runpy, sys
sys.path.insert(0, ".")
import jarvis_token_store as T
KEYS = {}
class Memory:
    def __init__(self, target=None, *a, **k): self.target = target
    def read(self): return KEYS.get(self.target)
    def write(self, value, *a, **k): KEYS[self.target] = value
    def delete(self): KEYS.pop(self.target, None)
T.WindowsStore = Memory
sys.argv = ["jarvis_hud.py"]
runpy.run_path("jarvis_hud.py", run_name="__main__")
""", encoding="utf-8")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


port = free_port()
# None of this machine's own settings, and TEMP inside the searched folder too,
# so a temporary file a turn leaves behind is found.
(home / "tmp").mkdir()
keep = ("PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "LANG",
        "PYTHONPATH", "PROGRAMFILES", "PROGRAMDATA", "NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE", "LD_LIBRARY_PATH")
env = {k: v for k, v in os.environ.items() if k.upper() in keep}
env.update(HOME=str(home), USERPROFILE=str(home), LOCALAPPDATA=str(home / "local"),
           APPDATA=str(home / "roaming"), TMP=str(home / "tmp"), TEMP=str(home / "tmp"),
           TMPDIR=str(home / "tmp"), OPENJARVIS_CONFIG_DIR=str(config),
           OPENJARVIS_HOME=str(config), JARVIS_HUD_BIND="127.0.0.1",
           JARVIS_HUD_PORT=str(port), HUD_TOKEN=TOKEN, OLLAMA_URL=MODEL_URL,
           OLLAMA_HOST=MODEL_URL, NO_PROXY="*", PYTHONUTF8="1")
output = open(home / "server-output.log", "w", encoding="utf-8")
server = subprocess.Popen([sys.executable, "-B", str(tmp / "launch.py")], cwd=app, env=env,
                          stdout=output, stderr=subprocess.STDOUT)


def ask(method, path, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
    try:
        conn.request(method, path, body=None if body is None else json.dumps(body),
                     headers={"X-Jarvis-Token": TOKEN, "X-Jarvis-Client": "hud",
                              "Content-Type": "application/json"})
        r = conn.getresponse()
        text = r.read().decode("utf-8", "replace")
        route = json.loads(r.headers.get("X-Jarvis-Route") or "{}")
        return r.status, route, text
    finally:
        conn.close()


def say(text, conversation, **marks):
    return ask("POST", "/api/chat", {
        "messages": [{"role": "user", "content": text, "provenance": "typed"}],
        "conversation_id": conversation,
        "device": "desktop", "stream": True, **marks})


def files() -> dict:
    """{path: bytes} for everything under the home folder and the program folder."""
    out = {}
    for root in (home, app):
        for path in root.rglob("*"):
            try:
                if path.is_file():
                    out[path.relative_to(tmp).as_posix()] = path.read_bytes()
            except OSError:
                out[path.relative_to(tmp).as_posix()] = b""      # open for writing on Windows
    return out


def holding(marker: str, disk=None) -> list:
    """The files that hold `marker`, in any of the ways a program would write it."""
    forms = [marker.encode("utf-8"), marker.lower().encode("utf-8"), marker.encode("utf-16-le")]
    return [name for name, raw in (disk or files()).items()
            if any(form in raw for form in forms)]


def quiet(seconds=3.0, limit=60.0) -> dict:
    """The disk once nothing has changed for `seconds`: the learner, the speed
    record and the history are written after the answer, on their own threads."""
    before, since = files(), time.monotonic()
    end = since + limit
    while time.monotonic() < end:
        time.sleep(0.5)
        now = files()
        if now != before:
            before, since = now, time.monotonic()
        elif time.monotonic() - since >= seconds:
            break
    return before


def changed(before: dict, after: dict) -> list:
    return sorted(n for n in set(before) | set(after) if before.get(n) != after.get(n))


#: What each hidden chat is sent: an ordinary question (it reaches the model, and
#: its answer holds the marker too), three that would each save something in an
#: ordinary chat, and one the model fails on (its error quotes the marker).
def turns(marker: str) -> list:
    return [f"What do you think of the {marker} wall colour?",
            f"Remember that my locker word is {marker}.",
            f"My favourite tea is {marker} tea, by the way.",
            f"Add {marker} milk to my to-do list",
            f"{BREAK} {marker}"]


def main() -> None:
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline and server.poll() is None:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            break
        except OSError:
            time.sleep(0.2)
    else:
        check("the server starts", False, (home / "server-output.log").read_text("utf-8")[-1500:])
        return
    quiet()

    # ---- an ordinary chat: the search can find words, and the history is on
    plain = "ZEBRAORDINARYMARK"
    status, route, text = say(f"What do you think of the {plain} wall colour?", "conv-ordinary-1")
    check("an ordinary message is answered through the running server",
          status == 200 and plain in text and not route.get("private")
          and not route.get("temporary"), (status, route, text[:300]))
    status, _route, text = say(f"Add {plain} milk to my to-do list", "conv-ordinary-1")
    quiet()
    where = holding(plain)
    check("CONTROL: the words of an ordinary chat are found on the disk by this search",
          any(name.endswith(".db") or "schedule" in name for name in where), (text[:200], where))
    status, _route, text = ask("GET", "/api/history")
    check("CONTROL: the chat history is being kept, and shows the ordinary chat",
          status == 200 and "conv-ordinary-1" in text and plain in text, text[:400])

    # ---- a private chat: nothing at all
    secret = "ZEBRAPRIVATEMARK"
    for marks, name in (({"private": True, "temporary": True}, "as the desktop sends it"),
                        ({"private": True}, "with only the private mark")):
        before = quiet()
        for line in turns(secret):
            asked = len(ASKED)
            status, route, text = say(line, "conv-private-1", **marks)
            check(f"private ({name}): \"{line[:32]}...\" is answered, marked private",
                  status == 200 and route.get("private") is True, (status, route, text[:200]))
            if line == turns(secret)[0]:
                check(f"private ({name}): it really reached the model, and the answer holds "
                      "the words", len(ASKED) > asked and secret in text, text[:300])
            if "to-do list" in line:
                check(f"private ({name}): it says it will not save the to-do",
                      "doesn't change" in text, text[:300])
        after = quiet()
        check(f"private ({name}): not one file on the disk changed",
              changed(before, after) == [], changed(before, after))
        check(f"private ({name}): its words are in no file", holding(secret, after) == [],
              holding(secret, after))
        check(f"private ({name}): nor its conversation id",
              holding("conv-private-1", after) == [], holding("conv-private-1", after))

    # ---- an incognito chat: no words
    hidden = "ZEBRAINCOGNITOMARK"
    for line in turns(hidden)[:3] + turns(hidden)[4:]:       # "add to my to-do list" is asked for
        status, route, text = say(line, "conv-incognito-1", temporary=True)
        check(f"incognito: \"{line[:32]}...\" is answered, marked temporary",
              status == 200 and route.get("temporary") is True, (status, route, text[:200]))
    after = quiet()
    check("incognito: its words are in no file", holding(hidden, after) == [],
          holding(hidden, after))
    status, _route, text = ask("GET", "/api/history")
    check("neither hidden chat is in the chat history",
          status == 200 and "conv-ordinary-1" in text and "conv-private-1" not in text
          and "conv-incognito-1" not in text, text[:500])
    status, _route, text = ask("GET", "/api/schedule")
    check("the to-do list holds the ordinary chat's item and neither hidden chat's",
          status == 200 and plain in text and secret not in text and hidden not in text,
          (status, text[:300]))

    # ---- and after it has shut down, with everything written out
    ask("POST", "/api/shutdown", {})
    try:
        server.wait(timeout=60)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=30)
    output.flush()
    disk = files()
    check("after the server has closed, neither chat's words are anywhere",
          holding(secret, disk) == [] and holding(hidden, disk) == [],
          (holding(secret, disk), holding(hidden, disk)))
    check("... while the ordinary chat's still are, so the search still works",
          holding(plain, disk) != [])
    check("the server's own output was searched too", "home/server-output.log" in disk
          and len(disk["home/server-output.log"]) > 0)


try:
    main()
finally:
    if server.poll() is None:
        server.kill()
        server.wait(timeout=30)
    output.close()
    model.shutdown()
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
if FAILED:
    print("failed: " + ", ".join(FAILED))
sys.exit(1 if FAILED else 0)
