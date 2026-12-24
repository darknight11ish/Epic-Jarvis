"""The Settings box's preview: it names a change and makes none."""
import io
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_setting_preview.py", "jarvis_quick.py", "jarvis_settings_registry.py")

import jarvis_quick as Q  # noqa: E402
import jarvis_setting_preview as P  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402

FAILED = []


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        FAILED.append(name)


def _boom(*a, **k):
    raise AssertionError("the preview ran something")


Q.run = _boom
for setting in R.BOOL_SETTINGS:
    object.__setattr__(setting, "set", _boom)
for setting in R.CHOICE_SETTINGS:
    object.__setattr__(setting, "set", _boom)

got = P.preview("turn off web search")["change"]
check("a switch is named", got is not None and got["to"] == "off" and "eb search" in got["what"])
got = P.preview("switch to the light theme")["change"]
check("an app setting is named", got is not None and got["now"] is None)
got = P.preview("turn on tokens and speed under answers")["change"]
check("a setting with 'and' in its name is offered", got is not None and got["to"] == "on")
check("two asks around that name are still refused",
      P.preview("turn on tokens and speed and turn off web search")["change"] is None)
for text in ["", "volume", "web search", "what is the weather?",
             "turn off web search and turn off web search", "x" * 300,
             "remind me to call the dentist at 5"]:
    check(f"no change for {text[:40]!r}", P.preview(text) == {"ok": True, "change": None})


class Server:
    sent = None

    def do_POST(self):
        self.sent = ("original", None)

    def _send(self, code, out):
        self.sent = (code, out)


body = {"raw": b""}
allow = {"token": True}
P.install(Server, origin_ok=lambda s: True, token_ok=lambda s: allow["token"],
          read_body=lambda s: body["raw"])


def post(path, raw=b"{}"):
    body["raw"] = raw
    s = Server()
    s.path = path
    s.do_POST()
    return s.sent


check("other routes pass through", post("/api/chat")[0] == "original")
code, out = post(P.PATH, json.dumps({"text": "turn off web search"}).encode())
check("the route answers", code == 200 and out["change"]["to"] == "off")
check("a bad body is refused", post(P.PATH, b"nonsense")[0] == 400)
allow["token"] = False
check("no token, no answer", post(P.PATH)[0] == 401)
twin = HERE.parent / "jarvis-backend" / "jarvis_setting_preview.py"
check("its twin is byte-identical",
      twin.read_bytes() == (HERE / "jarvis_setting_preview.py").read_bytes())

if FAILED:
    sys.exit(f"{len(FAILED)} failed")
print("all passed")
