"""Every cloud send of the main chat and of Gemini Live passes the one check.

    python3 backend/test_cloud_one_check.py

WHY (2026-12-25, the cloud-gap audit). The egress gate
(jarvis_egress_gate.check_egress) is the PC's one question before words leave.
The main chat's cloud route never asked it, and Gemini's Live voice relay had
its own checks only. Both ask it now; this suite is what fails when one of them
stops, or when a new way round is written.

PROVES:
  1. the main chat: jarvis_chatbot_api.lane_state() - the only place the chat
     gets a cloud address and key - gives neither unless the router decided
     "go" for that lane in this turn;
  2. with the router's decision it gives both; Lockdown, Offline mode, a
     private chat, a reached money limit and a gate that cannot be asked each
     take them away again, even with that decision on record;
  3. the router writes the decision only when it really decided "go"; asking it
     for advice (jarvis_auto_router) leaves no yes behind;
  4. nothing else writes that record, and nothing else reads a cloud address or
     key for the chat (the source is read);
  5. Gemini's voice: no connection and no sound unless the gate allows;
  6. the app sources: a new file naming an AI service fails the checker.

Hermetic: a scratch settings folder, a fake money check, no socket, no key.
"""
from __future__ import annotations

import ast
import json
import os
import re
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRATCH = Path(tempfile.mkdtemp(prefix="jarvis-one-check-"))
for k in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[k] = str(SCRATCH)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))
from _where import REPO  # noqa: E402

sys.path.insert(0, str(REPO / "tools"))
import check_egress_gate as C  # noqa: E402
import jarvis_asks_first as ASKS  # noqa: E402
import jarvis_chatbot_api as API  # noqa: E402
import jarvis_egress_gate as G  # noqa: E402
import jarvis_live_cloud as LC  # noqa: E402
import jarvis_live_gemini as LG  # noqa: E402
import jarvis_offline as OFF  # noqa: E402
import jarvis_presets as P  # noqa: E402
import jarvis_private_chat as PC  # noqa: E402
import jarvis_router as R  # noqa: E402

FAILED, PASSED = [], []
LANE = P.CLOUD_LANE
HARD = ("Compare the trade-offs of optimistic and pessimistic locking, then design a "
        "migration plan, explain why each step is safe, and analyse the failure modes.")


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


# The key store and the money file, stood in for: a saved key and room to spend.
API.ready_for = lambda pid: ""
API._read_key = lambda pid: "sk-test-not-a-real-key"
API.money_check = lambda pid, model, **kw: ("", 0)


def switch(on):
    (SCRATCH / "escalate-cloud.json").write_text(json.dumps({"on": on}), encoding="utf-8")


def sendable(lane=LANE):
    s = API.lane_state(lane)
    return bool(s["url"] or s["key"])


def test_no_decision_no_send():
    switch(True)
    G.clear_router_yes()
    s = API.lane_state(LANE)
    check("1. switch on but the router never decided: no address, no key",
          not s["url"] and not s["key"] and s["problem"], s)
    check("1. ... and nothing is left for the Authorization header",
          not API.last_lane_state()["key"])
    G.note_router_yes("some-other-lane")
    check("1. a decision for another lane does not count", not sendable())


def test_decision_and_refusals():
    switch(True)
    G.note_router_yes(LANE)
    s = API.lane_state(LANE)
    check("2. with the router's decision: address and key",
          s["url"].startswith("https://") and s["key"] and not s["problem"], s)
    switch(False)
    check("2. the owner's one-question yes (switch off) is the router's decision too",
          sendable())
    old = ASKS.lockdown_on
    ASKS.lockdown_on = lambda: True
    try:
        check("2. Lockdown refuses", not sendable())
    finally:
        ASKS.lockdown_on = old
    old = OFF.on
    OFF.on = lambda: True
    try:
        check("2. Offline mode refuses", not sendable())
    finally:
        OFF.on = old
    old = PC.in_private_turn
    PC.in_private_turn = lambda: True
    try:
        check("2. a private chat refuses", not sendable())
    finally:
        PC.in_private_turn = old
    old_money = API.money_check
    API.money_check = lambda pid, model, **kw: (
        ("", 0) if kw.get("next_messages") else ("The limit is reached.", 0))
    try:
        check("2. the gate's own money question refuses", not sendable())
    finally:
        API.money_check = old_money
    old = G.check_egress

    def broken(*a, **kw):
        raise RuntimeError("no")

    G.check_egress = broken
    try:
        check("2. a gate that cannot be asked refuses", not sendable())
    finally:
        G.check_egress = old
    sys.modules["jarvis_egress_gate"] = None     # the module cannot be loaded
    try:
        check("2. a gate that cannot be loaded refuses", not sendable())
    finally:
        sys.modules["jarvis_egress_gate"] = G


def _choose(**kw):
    kw.setdefault("lanes", [LANE])
    return R.choose(HARD, local_model="qwen3.5:9b", **kw)


def test_router_writes_it():
    switch(False)
    G.note_router_yes(LANE)
    d = _choose(owner_said_yes=False)
    check("3. no yes, switch off: kept or offered, and an old record is cleared",
          d.gate != "escalate" and G.router_yes() == "" and not sendable(), vars(d))
    d = _choose(owner_said_yes=True)
    check("3. the owner's tap: go, recorded, sendable",
          d.gate == "escalate" and G.router_yes() == LANE and sendable(), vars(d))
    d = _choose(owner_said_yes=True, has_image=True)
    check("3. a picture: kept, nothing recorded", G.router_yes() == "" and not sendable(), vars(d))
    d = _choose(owner_said_yes=True, conversation_tainted=True)
    check("3. outside text: kept, nothing recorded", not sendable(), vars(d))
    switch(True)
    G.clear_router_yes()
    d = _choose(words_shown=True)
    check("3. the old standing switch left on: only offered, nothing recorded",
          d.gate == "offer" and not sendable(), vars(d))
    helpfile = SCRATCH / "cloud-help.json"
    helpfile.write_text(json.dumps({"mode": "once_per_chat"}), encoding="utf-8")
    _choose(owner_said_yes=True, conversation="chat-1")
    G.clear_router_yes()
    d = _choose(conversation="chat-1")
    check("3. Ask once per chat: the next one goes and is recorded",
          d.gate == "escalate" and d.auto is False and sendable(), vars(d))
    G.clear_router_yes()
    d = _choose(conversation="chat-2")
    check("3. ... but not in another chat", d.gate == "offer" and not sendable(), vars(d))
    helpfile.unlink()
    switch(False)
    G.clear_router_yes()
    with G.keep_router_yes():
        _choose(owner_said_yes=True)
        check("3. inside the advice window the router did decide", G.router_yes() == LANE)
    check("3. ... and nothing is left behind for a send", G.router_yes() == "" and not sendable())
    tree = ast.parse((HERE / "jarvis_auto_router.py").read_text(encoding="utf-8"))
    asks = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
            and ast.unparse(n.func) == "router.choose"]
    inside = [c for w in ast.walk(tree) if isinstance(w, ast.With)
              and "keep_router_yes" in ast.unparse(w.items[0].context_expr)
              for c in ast.walk(w) if c in asks]
    check("3. every router.choose() in the advice module is inside that window",
          asks and len(inside) == len(asks), (len(asks), len(inside)))


def _code_refs(path, names):
    """The names from `names` that real code in `path` refers to."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return {"unreadable"}
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in names:
            out.add(node.id)
        elif isinstance(node, ast.Attribute) and node.attr in names:
            out.add(node.attr)
    return out


def _modules():
    for folder in (HERE, HERE / "rebuilt", REPO / "jarvis-backend"):
        for p in sorted(folder.glob("*.py")):
            if not p.name.startswith("test_"):
                yield p


def test_no_way_round():
    writers = {p.name for p in _modules() if _code_refs(p, {"note_router_yes"})}
    check("4. only the router writes the router's yes",
          writers == {"jarvis_router.py"}, writers)
    # As another module would reach them (API.cloud_lane), or by bare name
    # inside the module that defines them.
    readers = {p.name for p in _modules()
               if any(isinstance(n, ast.Attribute) and n.attr in ("cloud_lane", "lane_key")
                      for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))))
               or (p.name == "jarvis_chatbot_api.py"
                   and _code_refs(p, {"cloud_lane", "lane_key"}))}
    check("4. nothing but the lane resolver takes a lane's address or key",
          readers == {"jarvis_chatbot_api.py"}, readers)
    bad = []
    for patch in sorted(HERE.glob("*.patch")):
        for line in patch.read_text(encoding="utf-8", errors="replace").splitlines():
            code = line[1:].split("#", 1)[0] if line.startswith("+") else ""
            if re.search(r"\b(cloud_lane|lane_key|note_router_yes|_read_key)\(|\.base_url", code):
                bad.append(f"{patch.name}: {line.strip()}")
    check("4. no patch of the HUD reaches round lane_state()", not bad, bad)


class _Google:
    opened = 0

    def opener(self, timeout):
        self.opened += 1
        raise OSError("fake")


def _voice(google, **kw):
    return LG.GeminiVoice(opener=google.opener, read_key=lambda: "AIzaFAKE",
                          gate_check=lambda *a: type("V", (), {"allowed": True})(),
                          stays_here=lambda t: "", lockdown=lambda: False, **kw)


def test_gemini_voice():
    (SCRATCH / LC.SETTINGS_FILE).write_text(
        json.dumps(dict(LC.DEFAULTS, voice="gemini_free", approval="standing")), encoding="utf-8")
    switch(False)
    g = _Google()
    r = _voice(g).start("s")
    check("5. cloud switch off: no connection", not r["ok"] and g.opened == 0, r)
    switch(True)
    r = _voice(g).start("s")
    check("5. switch on: the connection is tried", g.opened == 1, r)
    old = OFF.on
    OFF.on = lambda: True
    try:
        g = _Google()
        check("5. Offline mode: no connection",
              not _voice(g).start("s")["ok"] and g.opened == 0)
    finally:
        OFF.on = old
    sent = []

    class Ws:
        def send_json(self, m):
            sent.append(m)

        def close(self):
            pass

    v = _voice(_Google())
    v.ws, v.open = Ws(), True
    check("5. sound goes while the gate allows", v.send_audio(b"\0\0") and len(sent) == 1)
    switch(False)
    check("5. switched off mid-session: no more sound, and the session closes",
          v.send_audio(b"\0\0") is False and len(sent) == 1 and not v.open)


def test_apps():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        src = root / "jarvis-client/app/src/main/java/x"
        src.mkdir(parents=True)
        (src / "Sneaky.kt").write_text('val u = "https://api.openai.com/v1"\n', encoding="utf-8")
        (src / "Talk.kt").write_text("// api.openai.com\n/**\n * api.x.ai\n */\n", encoding="utf-8")
        bad, stale = C.check_apps(root, {})
        check("6. a new app file naming an AI service is a violation; comments are not",
              [b[0].rsplit("/", 1)[1] for b in bad] == ["Sneaky.kt"] and not stale, bad)
        said = []
        code = C.main([], repo=root, allowed={}, say=said.append, app_allowed={})
        check("6. ... and the checker fails", code == 1, said)
    bad, stale = C.check_apps(REPO, C.APP_ALLOWED)
    check("6. this checkout's apps are accounted for", not bad and not stale, (bad, stale))


def main() -> int:
    for fn in (test_no_decision_no_send, test_decision_and_refusals, test_router_writes_it,
               test_no_way_round, test_gemini_voice, test_apps):
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
