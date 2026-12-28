"""The phone and PC version check (jarvis_match.py, 2026-12-27).

Run: python3 test_match.py
"""
from __future__ import annotations

import ast
import json
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

import jarvis_match as M  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


KOTLIN = REPO / "jarvis-client" / "app" / "src" / "main" / "java"
GRADLE = REPO / "jarvis-client" / "app" / "build.gradle.kts"
VERSION_MATCH = KOTLIN / "com" / "jarvis" / "client" / "net" / "VersionMatch.kt"
BASE = REPO / "jarvis-backend"

print("\n-- finding an address in the installed code --")
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    (folder / "server.py").write_text('if path == "/api/status":\n    pass\n', encoding="utf-8")
    (folder / "module.py").write_text('PATH = "/api/quotes"\nROUTES = (PATH, PATH + "/next")\n',
                                      encoding="utf-8")
    (folder / "test_x.py").write_text('"/api/only-in-a-test"', encoding="utf-8")
    index = M.build_index(folder)
    check("a route written whole is served", M.is_served("/api/status", index))
    check("a route built from PATH + verb is served", M.is_served("/api/quotes/next", index))
    check("a verb nothing names is not", not M.is_served("/api/quotes/nothing", index))
    check("a new address is not", not M.is_served("/api/story-desk", index))
    check("a test file does not count", not M.is_served("/api/only-in-a-test", index))

# --------------------------------------------------------------------------
print("\n-- every address the phone calls is found on this PC's code --")
_LITERAL = re.compile(r"""["'](/api/[A-Za-z0-9_\-/]*)""")


def phone_routes() -> list:
    """The same rule as phoneRoutes() in build.gradle.kts."""
    found = set()
    for path in KOTLIN.rglob("*.kt"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.lstrip().startswith(("*", "//", "/*")):
                continue
            found.update(m.group(1).rstrip("/") for m in _LITERAL.finditer(line))
    return sorted(r for r in found if r.startswith("/api/") and not r.startswith("/api/v1/"))


if KOTLIN.is_dir() and BASE.is_dir():
    with tempfile.TemporaryDirectory() as tmp:
        # The server the owner runs is the base plus the patches, so the lines
        # a patch adds count too.
        folder = Path(tmp)
        for source in BASE.glob("*.py"):
            (folder / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        for patch in HERE.glob("*.patch"):
            added = [line[1:] for line in patch.read_text(encoding="utf-8").splitlines()
                     if line.startswith("+") and not line.startswith("+++")]
            (folder / (patch.stem + "_patch.py")).write_text("\n".join(added), encoding="utf-8")
        index = M.build_index(folder)
        routes = phone_routes()
        missing = [r for r in routes if not M.is_served(r, index)]
        check("the phone's list is not empty", len(routes) > 100, len(routes))
        check("none of them would be called missing", not missing, missing)
        check("every one passes the PC's own shape rule",
              all(M._ROUTE.match(r) for r in routes),
              [r for r in routes if not M._ROUTE.match(r)])
    gradle = GRADLE.read_text(encoding="utf-8")
    check("the app's build collects the list", '"PHONE_ROUTES"' in gradle and "fun phoneRoutes()" in gradle)
else:
    print("Not run: no phone sources beside this folder")

# --------------------------------------------------------------------------
print("\n-- the phone knows everything this PC can tell it --")


def kotlin_set(name: str) -> set:
    text = VERSION_MATCH.read_text(encoding="utf-8")
    block = re.search(rf"val {name} = setOf\((.*?)\n    \)", text, re.S)
    return set(re.findall(r'"([a-z_]+)"', block.group(1))) if block else set()


def function_source(module: str, name: str) -> str:
    text = (HERE / module).read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(text, node)
    return ""


if VERSION_MATCH.is_file():
    events = HERE / "rebuilt" / "jarvis_events.py"
    events = events if events.is_file() else BASE / "jarvis_events.py"
    text = events.read_text(encoding="utf-8")
    probe = next(ast.get_source_segment(text, n) for n in ast.walk(ast.parse(text))
                 if isinstance(n, ast.FunctionDef) and n.name == "_capability_probe")
    capabilities = set(re.findall(r'^        "([a-z_]+)":', probe, re.M))
    known = kotlin_set("KNOWN_CAPABILITIES")
    check("the capability names were found", len(capabilities) > 10, capabilities)
    check("the phone knows each capability name", capabilities <= known, capabilities - known)

    gate = (BASE / "jarvis_gate.py").read_text(encoding="utf-8")
    pending = next(ast.get_source_segment(gate, n) for n in ast.walk(ast.parse(gate))
                   if isinstance(n, ast.FunctionDef) and n.name == "pending")
    select = re.search(r'"SELECT ([a-z_,]+)"', pending)
    fields = set(select.group(1).split(",")) if select else set()
    fields |= set(re.findall(r'd\["([a-z_]+)"\] =', pending))
    # Modules that wrap pending() and add to each row (jarvis_card_risk). Missing
    # one pauses Approve on every card on the phone (2026-12-28: "rating").
    for path in sorted(HERE.glob("jarvis_*.py")):
        text = path.read_text(encoding="utf-8")
        if "gate.pending = " in text:
            fields |= set(re.findall(r'row\["([a-z_]+)"\] =', text))
    cards = kotlin_set("KNOWN_CARD_FIELDS")
    check("the card fields were found", {"id", "detail", "risk", "cost"} <= fields, fields)
    check("the phone knows each card field", fields <= cards, fields - cards)

# --------------------------------------------------------------------------
print("\n-- reports and the notice --")
INDEX = [({"/api/status", "/api/match"}, set())]
M._PHONES.clear()
check("nothing to say with no phone", M.notice(now=0)["words"] == "")
code, out = M.report("p1", {"routes": ["/api/status"], "phone_older": False}, index=INDEX, now=10)
check("a matching phone: 200, nothing missing", code == 200 and out["missing"] == [] and not out["pc_older"])
check("and nothing to say", M.notice(now=20)["which"] == "")
code, out = M.report("p1", {"routes": ["/api/status", "/api/newer"]}, index=INDEX, now=30)
check("a newer phone: the PC is older", out["pc_older"] and out["missing"] == ["/api/newer"])
check("the desktop says so", M.notice(now=31) == {"ok": True, "which": "pc_older", "words": M.PC_OLDER})
M.report("p1", {"routes": ["/api/status"], "phone_older": True}, index=INDEX, now=40)
check("a phone that says it is older", M.notice(now=41)["which"] == "phone_older")
M.report("p2", {"routes": ["/api/newer"]}, index=INDEX, now=42)
check("both at once", M.notice(now=43)["which"] == "both")
check("a report a day old is forgotten", M.notice(now=43 + M.FORGET_SECONDS + 1)["words"] == "")
M._PHONES.clear()
M.note_version("old", now=100)
check("just connected: nothing yet", M.notice(now=101)["words"] == "")
M.note_version("old", now=100 + M.GRACE_SECONDS + 1)
check("never reports: an older phone", M.notice(now=100 + M.GRACE_SECONDS + 2)["which"] == "phone_older")
M.report("old", {"routes": ["/api/status"]}, index=INDEX, now=500)
check("once it reports, that goes", M.notice(now=501)["words"] == "")
check("an unreadable folder calls nothing missing",
      M.report("p", {"routes": ["/api/x"]}, index=[], now=1)[1]["missing"] == [])
for bad in (None, {}, {"routes": "x"}, {"routes": [1]}, {"routes": ["http://x"]},
            {"routes": ["/api/a"] * (M.MAX_ROUTES + 1)}):
    check(f"refused: {str(bad)[:40]}", M.report("p", bad, index=INDEX)[0] == 400)

# --------------------------------------------------------------------------
print("\n-- wrapping the server --")


class Headers(dict):
    pass


class Handler:
    def __init__(self, path, surface="", token=True, body=b""):
        self.path, self.headers, self.token, self.body = path, Headers(), token, body
        if surface:
            self.headers["X-Jarvis-Surface"] = surface
        self.sent = None

    def _send(self, code, out):
        self.sent = (code, out)
        return self.sent

    def do_GET(self):
        return "old get"

    def do_POST(self):
        return "old post"


M._PHONES.clear()
M._INDEX = INDEX
M.install(Handler, origin_ok=lambda h: True, token_ok=lambda h: h.token,
          read_body=lambda h: h.body)
check("installing twice is safe",
      "already on" in M.install(Handler, origin_ok=None, token_ok=None, read_body=None))
check("another GET passes through", Handler("/api/status").do_GET() == "old get")
check("another POST passes through", Handler("/api/chat").do_POST() == "old post")
check("/api/version still reaches the server", Handler("/api/version", "phone").do_GET() == "old get")
check("and the phone was noted", "phone" in M._PHONES)
M._PHONES.clear()
Handler("/api/version", "phone", token=False).do_GET()
Handler("/api/version", "desktop").do_GET()
check("no key or not a phone: not noted", not M._PHONES)
h = Handler("/api/match", "phone", body=json.dumps({"routes": ["/api/newer"]}).encode())
h.do_POST()
check("a report is answered", h.sent[0] == 200 and h.sent[1]["pc_older"], h.sent)
h = Handler("/api/match")
h.do_GET()
check("the desktop's read is answered", h.sent[0] == 200 and h.sent[1]["which"] == "pc_older", h.sent)
h = Handler("/api/match", token=False)
h.do_GET()
check("no key, no answer", h.sent[0] == 401, h.sent)

# --------------------------------------------------------------------------
print("\n-- wiring: the route rides on jarvis_setup.install, no patch --")
install = function_source("jarvis_setup.py", "install")
check("jarvis_setup.install calls jarvis_match.install", "jarvis_match.install(" in install)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
