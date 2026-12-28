"""test_live_errands.py - Live errands (2026-12-19, jarvis_live_errands.py).

    python -B backend/test_live_errands.py

What it proves, with stand-ins for the chat route, the clock and the cards:

  1. THE PHRASE: "in the background, ...", "errand: ...", "... and tell me
     when you're done" are errands, with the phrase taken off and the owner's
     words kept; a trailing "in the background" counts only after a job verb
     ("what's that noise in the background" is a question); fewer than three
     words left is no job.
  2. THE STATUS RULE (`work`) and the shared table both apps read: both copies
     are current, and the words are the fixed ones.
  3. THE REGISTRY: a start says the fixed line and returns at once; at most
     MAX_WORKING run; it finishes done / failed / stopped; a card raised
     since it started makes it WAITING, an older card does not, unreadable
     cards claim nothing; the summary and every event carry ids, states and
     counts - never the question or the answer; answer / heard / stop.
  4. THE ROUTE'S HALF: an errand starts only while Live is on, on that
     device; the answer, heard and stop work with Live off.
  5. THE PC'S OWN CHAT, for real over 127.0.0.1: the app's token, the Live
     chat's id, `provenance: voice` and NOT `live`; a refusal or an error line
     is a failure; Stop stops reading.
  6. THE HOOKS: hear()'s Live branch hands back `live_errand` with the job's
     words; GET /api/voice/live carries `errands`; POST /api/voice/live with
     an errand `do` is answered with the request's own token and port.
  7. Both base twins match, and the module is registered where shipped
     modules are.
"""
from __future__ import annotations

import http.server
import json
import sys
import threading
import traceback
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tools"))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("jarvis_live.py", "jarvis_live_errands.py", "jarvis_speech.py")

import jarvis_live as L  # noqa: E402
import jarvis_live_errands as E  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


def registry(answer="Here are three monitors.", fail=False, cards=None, spawn_now=True):
    """A registry whose chat route is a stand-in. With `spawn_now` False the
    errand's thread is held until `.go()`."""
    clock = Clock()
    events, asked, held = [], [], []

    def ask(q, **kw):
        asked.append((q, kw))
        if fail:
            raise E._Failed("refused")
        return answer

    def spawn(fn):
        (fn() if spawn_now else held.append(fn))

    box = {"cards": cards if cards is not None else []}

    def read_cards():
        if isinstance(box["cards"], Exception):
            raise box["cards"]
        return box["cards"]

    r = E.Errands(ask=ask, cards=read_cards, publish=lambda k, d: events.append((k, d)),
                  spawn=spawn, clock=clock)
    r.clock_, r.events, r.asked, r.held, r.box = clock, events, asked, held, box
    r.go = lambda: [held.pop(0)() for _ in list(held)]
    return r


START = dict(device="desktop", token="tok-123", port=8765, conversation_id="c-live")


# ---------------------------------------------------------------- 1 ----

def t_phrase():
    cases = {
        "In the background, research the best budget 4K monitors.":
            "Research the best budget 4K monitors.",
        "Hey Atlas, errand: find me three Saturday dentists": "Find me three Saturday dentists",
        "compare these two phones and tell me when you're done": "Compare these two phones",
        "Find out who won the game and let me know when it's done": "Find out who won the game",
        "Research cheap flights to Lisbon in the background please":
            "Research cheap flights to Lisbon",
        "keep working on this: plan a weekend in Seattle": "Plan a weekend in Seattle",
        "okay so while we talk, look up the weather for Saturday":
            "Look up the weather for Saturday",
        "take your time and write a summary of my week": "Write a summary of my week",
        "as a background job, go through my notes for gift ideas":
            "Go through my notes for gift ideas",
    }
    for said, want in cases.items():
        check(f"errand: {said!r}", E.match(said) == want, E.match(said))
    for said in ("what's that noise in the background", "what time is it",
                 "in the background please", "errand", "errands are boring today",
                 "tell me when you're done", "", None, "background music please"):
        check(f"not an errand: {said!r}", E.match(said) is None, E.match(said))


# ---------------------------------------------------------------- 2 ----

def t_status_rule_and_table():
    on = {"on": True, "device": "desktop"}
    w = E.work({**on, "errands": {"working": 1, "waiting": 0, "ready": 0}}, "desktop")
    check("one working, on here: listening AND working, with Stop",
          w == {"state": "working", "words": "Listening - working on 1 errand", "stop": True}, w)
    w = E.work({**on, "errands": {"working": 0, "waiting": 1, "ready": 0}}, "desktop")
    check("a card waits on it: WAITING FOR YOU", w["state"] == "waiting"
          and w["words"] == E.SEEN["waiting"] and w["stop"], w)
    w = E.work({**on, "errands": {}}, "desktop")
    check("nothing running: Listening", w["words"] == "Listening", w)
    w = E.work({"on": False, "errands": {"working": 2}}, "phone")
    check("Live off, two still working: said so, with Stop",
          w["words"] == "Atlas is still working on 2 errands from Live" and w["stop"], w)
    w = E.work({"on": False, "errands": {"ready": 1}}, "phone")
    check("Live off, only a finished one: nothing (the notification says it)",
          w == {"state": "", "words": "", "stop": False}, w)
    w = E.work({**on, "errands": {"working": 1}}, "desktop", thinking=True)
    check("thinking: the sign already says it, so no words here", w["words"] == "", w)
    import gen_live_errand_cases as G
    doc = G.document()
    for p in G.COPIES:
        check(f"{p.relative_to(REPO)} is current (python3 tools/gen_live_errand_cases.py)",
              p.is_file() and p.read_text(encoding="utf-8") == doc)
    every = " ".join(list(E.SAY.values()) + list(E.SEEN.values()) + list(E.NOTICE.values()))
    check("no fixed line says Jarvis (the product is Atlas)", "Jarvis" not in every, every)


# ---------------------------------------------------------------- 3 ----

def t_registry():
    r = registry()
    out = r.start("Research budget 4K monitors", **START)
    check("a start says the fixed line and gives an id", out["ok"] and out["say"] == E.SAY["started"]
          and len(out["id"]) == 12, out)
    q, kw = r.asked[0]
    check("the chat is asked the owner's words, with the app's token, port, device and chat",
          q == "Research budget 4K monitors" and kw["token"] == "tok-123" and kw["port"] == 8765
          and kw["device"] == "desktop" and kw["conversation_id"] == "c-live", r.asked)
    s = r.summary()
    check("done: counted as ready until heard", s["ready"] == 1 and s["working"] == 0
          and s["items"][0]["state"] == "done", s)
    text = json.dumps(s) + json.dumps(r.events)
    check("the summary and the events never carry the question or the answer",
          "monitors" not in text and "Here are" not in text, text)
    check("two events: working, then done - id, state, device only",
          [d["state"] for _, d in r.events] == ["working", "done"]
          and all(k == E.EVENT and set(d) == {"id", "state", "device"} for k, d in r.events),
          r.events)
    a = r.answer(out["id"])
    check("the answer is there for the app that asked, with the question it answers",
          a["ok"] and a["text"] == "Here are three monitors." and a["say"] == E.SAY["done"]
          and a["question"] == "Research budget 4K monitors" and a["device"] == "desktop", a)
    r.heard(out["id"])
    check("heard: no longer ready", r.summary()["ready"] == 0)

    r = registry(spawn_now=False)
    a1 = r.start("Research budget 4K monitors", **START)
    a2 = r.start("Compare two phones for me", **START)
    a3 = r.start("Plan a weekend in Seattle", **START)
    check("at most two at once: the third is refused, in the fixed words",
          a1["ok"] and a2["ok"] and not a3["ok"] and a3["say"] == E.SAY["busy"], a3)
    check("two working", r.summary()["working"] == 2)
    r.go()
    check("both done when their turns end", r.summary()["ready"] == 2)

    r = registry(fail=True)
    out = r.start("Research budget 4K monitors", **START)
    a = r.answer(out["id"])
    check("a chat that fails: FAILED, the fixed line, no text",
          a["state"] == "failed" and a["say"] == E.SAY["failed"] and "text" not in a, a)
    r = registry(answer="   ")
    out = r.start("Research budget 4K monitors", **START)
    check("an empty answer is a failure, not a done", r.answer(out["id"])["state"] == "failed")

    check("too few words: refused", not registry().start("monitors", **START)["ok"])
    check("no token: refused", not registry().start("Research budget 4K monitors",
                                                     **{**START, "token": ""})["ok"])
    check("an unknown device: refused", not registry().start("Research budget 4K monitors",
                                                             **{**START, "device": "tv"})["ok"])


def t_waiting_and_stop():
    r = registry(spawn_now=False)
    out = r.start("Research budget 4K monitors", **START)
    t0 = r.clock_.t
    r.box["cards"] = [{"id": "old", "created": t0 - 60}]
    check("a card raised BEFORE the errand: still working", r.summary()["working"] == 1)
    r.box["cards"] = [{"id": "new", "created": t0 + 5}]
    s = r.summary()
    check("a card raised SINCE it started: WAITING FOR YOU", s["waiting"] == 1
          and s["working"] == 0 and s["items"][0]["state"] == "waiting", s)
    r.box["cards"] = [{"id": "no-time"}]
    check("a card with no readable time counts as new", r.summary()["waiting"] == 1)
    r.box["cards"] = RuntimeError("queue locked")
    check("cards that cannot be read claim nothing about waiting",
          r.summary()["working"] == 1 and r.summary()["waiting"] == 0)
    r.box["cards"] = []
    st = r.stop(out["id"])
    check("Stop: stopped at once, the fixed line, no card", st["ok"] and st["stopped"] == [out["id"]]
          and st["say"] == E.SAY["stopped"], st)
    r.go()
    a = r.answer(out["id"])
    check("...and a late answer is dropped, not kept", a["state"] == "stopped" and "text" not in a, a)
    check("stopping one that is gone says so", r.stop("nope")["say"] == E.SAY["gone"])
    check("an answer for one that is gone says so", r.answer("nope")["say"] == E.SAY["gone"])
    # Kept for KEEP_S, then forgotten.
    r.clock_.t += E.KEEP_S + 5
    check("forgotten after KEEP_S", r.summary()["items"] == [])


# ---------------------------------------------------------------- 4 ----

def t_route_half():
    r = registry()
    code, out = E.handle({"do": "errand", "device": "desktop", "text": "Research 4K monitors now"},
                         token="t", port=1, live_on=lambda d: False, errands=r)
    check("Live off: no errand starts (409, the fixed line)", code == 409
          and out["say"] == E.SAY["not_live"] and r.asked == [], out)
    code, out = E.handle({"do": "errand", "device": "desktop", "text": "Research 4K monitors now"},
                         token="t", port=1, live_on=lambda d: d == "phone", errands=r)
    check("Live on the OTHER device: no errand here either", code == 409, out)
    code, out = E.handle({"do": "errand", "device": "desktop", "text": "Research 4K monitors now",
                          "conversation_id": "c9"},
                         token="t", port=1, live_on=lambda d: d == "desktop", errands=r)
    check("Live on, on this device: started", code == 200 and out["ok"]
          and r.asked[-1][1]["conversation_id"] == "c9", out)
    eid = out["id"]
    code, out = E.handle({"do": "errand_answer", "id": eid}, token="", port=0,
                         live_on=lambda d: False, errands=r)
    check("the answer with Live off", code == 200 and out["text"], out)
    code, out = E.handle({"do": "errand_heard", "id": eid}, token="", port=0,
                         live_on=lambda d: False, errands=r)
    check("heard with Live off", out["ok"], out)
    code, out = E.handle({"do": "errand", "device": "tv"}, token="t", port=1,
                         live_on=lambda d: True, errands=r)
    check("a device that is not one: 400", code == 400, out)
    code, out = E.handle({"do": "errand_fly"}, token="t", port=1, live_on=lambda d: True,
                         errands=r)
    check("an unknown errand action: 400", code == 400, out)


# ---------------------------------------------------------------- 5 ----

class _Chat(http.server.BaseHTTPRequestHandler):
    seen: list = []
    reply = "ok"

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        _Chat.seen.append({"path": self.path, "body": body,
                           "token": self.headers.get("X-Jarvis-Token"),
                           "surface": self.headers.get("X-Jarvis-Surface"),
                           "client": self.headers.get("X-Jarvis-Client")})
        if _Chat.reply == "refuse":
            self.send_response(401)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        if _Chat.reply == "error":
            self.wfile.write(b'data: {"error": "boom"}\n\n')
            return
        try:
            for piece in ("Three ", "monitors ", "fit."):
                chunk = {"choices": [{"delta": {"content": piece}}]}
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
        except OSError:
            pass    # the "stopped" case closes the line early, on purpose


def t_the_pcs_own_chat():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Chat)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        _Chat.seen.clear()
        _Chat.reply = "ok"
        a = E.ask_pc("Research budget monitors", token="tok-9", port=port, device="phone",
                     conversation_id="c-1")
        s = _Chat.seen[-1]
        msg = s["body"]["messages"][-1]
        check("the whole answer, joined", a == "Three monitors fit.", a)
        check("POST /api/chat with the app's token, the device and the HUD client mark",
              s["path"] == "/api/chat" and s["token"] == "tok-9" and s["surface"] == "phone"
              and s["client"] == "hud", s)
        check("the Live chat's id, streamed", s["body"].get("conversation_id") == "c-1"
              and s["body"].get("stream") is True, s["body"])
        check("the owner said it (provenance voice) - and it is NOT a short spoken Live turn",
              msg == {"role": "user", "content": "Research budget monitors", "provenance": "voice"},
              msg)
        for mode in ("refuse", "error"):
            _Chat.reply = mode
            try:
                E.ask_pc("Research budget monitors", token="t", port=port, device="desktop")
                check(f"{mode}: a failure", False)
            except E._Failed:
                check(f"{mode}: a failure", True)
        _Chat.reply = "ok"
        got = E.ask_pc("Research budget monitors", token="t", port=port, device="desktop",
                       stopped=lambda: True)
        check("stopped: it stops reading and keeps nothing", got == "", got)
    finally:
        srv.shutdown()


# ---------------------------------------------------------------- 6 ----

def t_hooks():
    import jarvis_speech as S
    check("Heard carries live_errand, false by default",
          S.Heard(True).as_dict().get("live_errand") is False)
    check("hear()'s helper is the module's plain-code rule",
          S._live_errand("in the background, research budget monitors")
          == "Research budget monitors")

    # A real Live clip through hear(), with test_live's own stand-ins.
    try:
        import test_live as TL
    except Exception as exc:                                        # noqa: BLE001
        check("test_live's stand-ins load", False, repr(exc))
        return
    with TL.T.Temp() as t:
        sp = TL.Speech(t)
        sp.w.engine.start("phone")
        h = sp.hear(words="In the background, research the best budget 4K monitors")
        check("a Live errand clip: the owner's job, live_errand true, Live still on",
              h["ok"] and h["live_errand"] is True and h["live"] == "on"
              and h["text"] == "Research the best budget 4K monitors", h)
        h = sp.hear(words="what is the weather")
        check("an ordinary Live question: not an errand", h["ok"] and h["live_errand"] is False
              and h["text"] == "what is the weather", h)

    st = L.Live(clock=Clock(), run_loop=False, publish=lambda k, d: None,
                cards_waiting=lambda: [], windows_locked=lambda: False,
                voice_ready=lambda d: None, power_mode=lambda: "active",
                warm=lambda: None, warm_ready=lambda: True).status()
    check("Live's status carries the errand counts", isinstance(st.get("errands"), dict)
          and set(st["errands"]) >= {"working", "waiting", "ready", "items"}, st.get("errands"))

    # The route: an errand `do` is answered with the request's own token/port.
    class Handler:
        def __init__(self, path, body, token="tok-route"):
            self.path = path
            self.headers = {"X-Jarvis-Token": token}
            self.server = type("S", (), {"server_address": ("127.0.0.1", 4321)})()
            self._body = json.dumps(body).encode()
            self.sent = None

        def do_GET(self):
            self.sent = "orig get"

        def do_POST(self):
            self.sent = "orig post"

        def _send(self, code, out):
            self.sent = (code, out)

    L.install(Handler, origin_ok=lambda h: True, token_ok=lambda h: True,
              read_body=lambda h: h._body)
    seen = {}

    def fake_handle(body, *, token, port, live_on):
        seen.update(body=body, token=token, port=port, on=live_on("desktop"))
        return 200, {"ok": True}

    with mock.patch.object(E, "handle", fake_handle):
        h = Handler(L.ROUTE, {"do": "errand", "device": "desktop", "text": "x y z"})
        h.do_POST()
    check("POST /api/voice/live {do: errand}: answered by the errands, with the request's "
          "token and the server's port", h.sent == (200, {"ok": True}) and seen["token"] == "tok-route"
          and seen["port"] == 4321, (h.sent, seen))
    with mock.patch.object(L, "handle_post", lambda body: (200, {"session": True})):
        h = Handler(L.ROUTE, {"do": "extend"})
        h.do_POST()
    check("every other `do` still goes to the session", h.sent == (200, {"session": True}), h.sent)
    h = Handler("/api/elsewhere", {"do": "errand"})
    h.do_POST()
    check("another route is untouched", h.sent == "orig post", h.sent)


# ---------------------------------------------------------------- 7 ----

def t_slow_answers():
    """Slow Live answers (the owner's pick of 2026-12-26: "All of them should
    be built with ask me as the default")."""
    S = E.SLOW_SECONDS
    check("ask is the default, and an unknown choice reads as it",
          E.SLOW_DEFAULT == "ask" and E.slow_step("junk", S) == "ask"
          and E.slow_step(None, S) == "ask")
    check("ask: asked once, at the seconds, not before",
          E.slow_step("ask", S - 0.1) == "none" and E.slow_step("ask", S) == "ask"
          and E.slow_step("ask", S + 30, offered=True) == "none")
    check("hand off: moved at the seconds", E.slow_step("hand_off", S) == "hand_off")
    check("only when I say: never acts on its own", E.slow_step("said", 999) == "none")
    check("words already came, or a card waits on the owner: nothing",
          E.slow_step("hand_off", 60, words_came=True) == "none"
          and E.slow_step("hand_off", 60, card_shown=True) == "none"
          and E.slow_step("ask", 60, card_shown=True) == "none")
    check("a full errand list moves nothing",
          E.slow_step("hand_off", 60, working=E.MAX_WORKING) == "none"
          and E.slow_step("hand_off", 60, working=E.MAX_WORKING - 1) == "hand_off")
    for text in ("Yes.", "okay", "Um, yes please", "Atlas, keep going please",
                 "in the background", "Hand it off"):
        check(f"a yes moves it: {text!r}", E.slow_reply(text) == "move", E.slow_reply(text))
    for text in ("No.", "I'll wait", "I\u2019ll wait", "No thanks, Atlas", "not now"):
        check(f"a no waits: {text!r}", E.slow_reply(text) == "wait", E.slow_reply(text))
    for text in ("", "What's the weather in Paris?", "background music please",
                 "yes but also check my calendar for tomorrow please", "please"):
        check(f"anything else is an ordinary Live sentence: {text!r}",
              E.slow_reply(text) is None, E.slow_reply(text))
    every = " ".join(E.SAY[k] for k in ("slow_ask", "slow_moved", "slow_wait"))
    check("the slow lines are fixed words, ending in a question only for ask",
          E.SAY["slow_ask"].endswith("?") and not E.SAY["slow_moved"].endswith("?")
          and "Jarvis" not in every)
    import jarvis_live_cloud as LC
    check("the setting is Live's own, ask by default, three choices least to most on its own",
          [c for c, _ in LC.SETTINGS["slow"]] == list(E.SLOW_CHOICES)
          and LC.DEFAULTS["slow"] == "ask" and "slow" in LC.LOOSER_NEEDS_CARD
          and all(("slow", c) in LC.WIRED_NOW for c in E.SLOW_CHOICES))
    import jarvis_settings_registry as R
    check("telling Atlas changes it: a chat setting row for it",
          R._LIVE_CLOUD_KEYS.get("live_slow_answers") == "slow"
          and callable(getattr(R, "set_live_slow_answers", None)))
    r = E._reset_for_tests(ask=lambda *a, **k: "x")
    s = r.summary()
    check("Live's status carries the choice and the seconds for both apps",
          s.get("slow") in E.SLOW_CHOICES and s.get("slow_s") == S, s)
    E._reset_for_tests()


def t_twins_and_registration():
    for name in ("jarvis_live_errands.py", "jarvis_live.py", "jarvis_speech.py"):
        a = (REPO / "backend" / name).read_bytes()
        b = (REPO / "jarvis-backend" / name).read_bytes()
        check(f"{name}: backend/ and jarvis-backend/ are the same bytes", a == b)
    for where in ("backend/_where.py", "jarvis-backend/_where.py", "scripts/apply-patches.ps1",
                  "tools/gen_self_code_map.py"):
        text = (REPO / where).read_text(encoding="utf-8")
        check(f"registered in {where}", "jarvis_live_errands" in text)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
