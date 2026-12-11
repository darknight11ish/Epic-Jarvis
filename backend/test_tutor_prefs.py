"""jarvis_tutor_prefs: the teaching choices (piece size, hints, depth) kept on disk and
served at GET/POST /api/tutor-settings. No model, no network.

    python3 test_tutor_prefs.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_tutor_prefs.py")
import jarvis_tutor_prefs as P  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp()
check("a fresh install has no saved choice and reads as the defaults",
      P.load() == {} and P.current() == P.DEFAULTS and P.DEFAULTS == {"chunk": "short", "hints": 2, "depth": "normal", "length": "normal"})
st = P.state()
check("the state lists four settings with plain labels and the one in force",
      [s["key"] for s in st["settings"]] == ["chunk", "hints", "depth", "length"]
      and all(c["label"] for s in st["settings"] for c in s["choices"])
      and {s["key"]: s["value"] for s in st["settings"]} == {"chunk": "short", "hints": "2", "depth": "normal", "length": "normal"})
code, out = P.handle_post(P.STATE_PATH, {"chunk": "long", "hints": "1"})
check("a save returns the new state and says when it applies",
      code == 200 and out["chunk"] == "long" and out["hints"] == 1 and "next lesson" in out["said"], str(out)[:200])
check("it is on disk, and a second setting does not reset the first",
      P.save({"depth": "beginner"})["chunk"] == "long" and json.loads(P.path().read_text())["depth"] == "beginner")
check("the length choice saves and a made-up one is refused",
      P.save({"length": "deep"})["length"] == "deep" and P.normalize("length", "huge") is None
      and P.handle_post(P.STATE_PATH, {"length": "huge"})[0] == 400)
P.save({"length": "normal"})
for bad in ({"chunk": "huge"}, {"hints": 3}, {"hints": True}, {"hints": "x"}, {"depth": ""},
            {"colour": "red"}, {}, []):
    code, out = P.handle_post(P.STATE_PATH, bad)
    check(f"{bad!r} is refused in words, never replaced", code == 400 and out["ok"] is False and P.current()["chunk"] == "long")
P.path().write_text("{not json", encoding="utf-8")
check("a damaged file reads as the defaults", P.current() == P.DEFAULTS)
P.path().write_text(json.dumps({"chunk": "bogus", "hints": 9, "depth": "challenge"}), encoding="utf-8")
check("a bad value in the file is ignored, a good one kept", P.load() == {"depth": "challenge"})
check("a wrong route is a 404", P.handle_get("/api/other")[0] == 404 and P.handle_post("/api/other", {})[0] == 404)

src = (HERE / "jarvis_tutor_prefs.py").read_text(encoding="utf-8")
check("it has no model, memory, network or learner import",
      not any(w in src for w in ("socket", "urllib.request", "requests", "jarvis_memory", "jarvis_learner", "jarvis_quiz")))
plugin = json.loads((HERE.parent / "plugins" / "ready" / "tutor-settings" / "plugin.json").read_text())
check("the ready plug-in names this module and installs by handler",
      plugin["module"] == "jarvis_tutor_prefs" and plugin["install"] == "handler")
check("backend and published base copies are identical",
      (HERE / "jarvis_tutor_prefs.py").read_bytes() == (HERE.parent / "jarvis-backend" / "jarvis_tutor_prefs.py").read_bytes())


class H:
    """The least a handler class needs."""
    sent = None

    def do_GET(self):
        self.sent = ("orig", 200)

    def do_POST(self):
        self.sent = ("orig", 200)

    def _send(self, code, out):
        self.sent = (out, code)


P.install(H, origin_ok=lambda s: True, token_ok=lambda s: True, read_body=lambda s: b'{"hints": 0}')
h = H(); h.path = "/api/tutor-settings"; h.do_POST()
check("install answers its own route", h.sent[1] == 200 and h.sent[0]["hints"] == 0, str(h.sent))
h = H(); h.path = "/api/elsewhere"; h.do_GET()
check("install leaves every other route to the original", h.sent == ("orig", 200))
H2 = type("H2", (), {"do_GET": lambda self: None, "do_POST": lambda self: None,
                      "_send": lambda self, code, out: setattr(self, "sent", (out, code))})
P.install(H2, origin_ok=lambda s: True, token_ok=lambda s: False, read_body=lambda s: b"{}")
h = H2(); h.path = "/api/tutor-settings"; h.do_GET()
check("a bad token is refused", h.sent[1] == 401)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
