"""jarvis_power_switch.py and power-mode.patch - Active / Quiet / Standby.

    python3 test_power_switch.py

No real gate, no Ollama. Uses the rebuilt jarvis_power.py from this
repository (backend/rebuilt/) unless the backend has its own. Pinned:

1. The mode changes ONLY on an allowed gate verdict, under the owner's own
   action name `power_manage`; denied, timed out or a broken gate change
   nothing and say so.
2. Standby unloads the model (what the desktop FAQ promises) and says which;
   it is refused while a multi-step task is running.
3. Nothing but the three modes is accepted.
4. The patch applies after note-capture.patch, and reverts.
5. (2026-09-25, with the standby schedule) Standby unloads EVERY model the
   everyday Ollama holds, not only the ones jarvis_models names, and says
   plainly what is still loaded; this PC's Ollama only. Leaving standby
   loads the chat model again (the warm-up) - never a cloud model, never
   another machine's Ollama, and unloaded again if Atlas went back on
   standby meanwhile. The answer comes when the mode has changed, not
   after every card is freed.
"""
import json
import sys
import tempfile
import threading
import traceback
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import BACKEND, REPO, missing, require_shipped  # noqa: E402

require_shipped("jarvis_power_switch.py")
fw = types.ModuleType("jarvis_framework")
fw.CONFIG_DIR = Path(tempfile.mkdtemp(prefix="jarvis-power-"))
fw.LOG_DIR = fw.CONFIG_DIR
fw.load_framework = lambda: {}
fw.audit_log = lambda *a, **k: None
sys.modules["jarvis_framework"] = fw
if missing("jarvis_power.py"):
    sys.path.append(str(HERE / "rebuilt"))
import jarvis_power as P  # noqa: E402
import jarvis_power_switch as S  # noqa: E402
import jarvis_presets as JP  # noqa: E402
import jarvis_task_control as TC  # noqa: E402

FAILED, PASSED = [], []
SKIPPED = []


def _block(src, marker):
    """The block `marker` opens, delimited by INDENTATION, not by a count.

    `w = out[i:i + 1200]` counted characters from the route header and hoped
    the origin check, the token check and the handler call were inside the
    next 1200 of them - a promise about how long the route stays, which has to
    be re-measured by hand whenever it grows (2026-10-03). The block ends
    where the indentation comes back to the marker's own level.

    The text here is a fragment of jarvis_hud.py assembled by the patch
    rehearsal, so it is not a parseable module and ast cannot be used on it;
    indentation is the structure that is available, and unlike a character
    count it is the same structure the Python parser reads.
    """
    at = src.find(marker)
    if at < 0:
        return ""
    start = src.rfind("\n", 0, at) + 1
    head = src[start:at]
    indent = len(head) - len(head.lstrip())
    lines = src[start:].split("\n")
    out = [lines[0]]
    for line in lines[1:]:
        if line.strip() and (len(line) - len(line.lstrip())) <= indent:
            break
        out.append(line)
    return "\n".join(out)


class FakeOllama:
    """The everyday Ollama: what /api/ps lists, and what was asked."""

    def __init__(self, loaded=(), stubborn=(), url="http://127.0.0.1:11434", slow=0.0):
        self.loaded = list(loaded)
        self.stubborn = set(stubborn)   # never let go
        self.url = url
        self.unloads, self.loads = [], []
        self.slow = slow

    def ps(self):
        return list(self.loaded)

    def unload(self, name):
        if self.slow:
            __import__("time").sleep(self.slow)
        self.unloads.append(name)
        if name not in self.stubborn:
            self.loaded = [n for n in self.loaded if n != name]

    def load(self, name):
        self.loads.append(name)
        if name not in self.loaded:
            self.loaded.append(name)


# No test here may reach a real Ollama: the default is an empty fake.
S.everyday_ollama = lambda: FakeOllama()


class FakeLane:
    """A tiny stand-in for the lane's own Ollama over real HTTP.

    The class fake above answers ps()/load()/unload(); only a real socket can
    show what a load would put ON THE WIRE, and that is the thing the 2026-10-10
    incident was: a `POST /api/generate` that named no `options.num_ctx` loaded
    a model that was not already loaded at Ollama's own default - 2,048 on the
    owner's PC - instead of the lane's `OLLAMA_CONTEXT_LENGTH` (196,608 on the
    everyday lane), silently shrinking the conversation window 96x.

    `loaded` is what GET /api/ps reports: {model name: context_length or None}.
    `modelfile` is the `parameters` text POST /api/show answers with. Every
    recorded POST is kept in `posts` as (path, parsed body).
    """

    def __init__(self, loaded=None, modelfile=""):
        self.loaded = dict(loaded or {})
        self.modelfile = modelfile
        self.posts: list = []
        self.lock = threading.Lock()
        lane = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, obj):
                data = json.dumps(obj).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path == "/api/ps":
                    return self._json({"models": [
                        {"name": n, "model": n, "context_length": c}
                        for n, c in lane.loaded.items()]})
                self.send_error(404)

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                body = json.loads(raw or b"{}")
                with lane.lock:
                    lane.posts.append((self.path, body))
                if self.path == "/api/generate" and "keep_alive" not in body:
                    # A real load puts the model in /api/ps, at the context the
                    # request named - which is the whole point of this fake.
                    lane.loaded[body.get("model")] = (body.get("options") or {}).get("num_ctx")
                return self._json({"done": True, "response": "",
                                   "parameters": lane.modelfile})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def bodies(self, path="/api/generate"):
        with self.lock:
            return [b for p, b in self.posts if p == path]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    """A check this machine cannot run: printed as `skip`, counted on its own,
    never as a pass. (It used to be check("SKIP - ...", True) - a condition of
    the constant True, so it printed as a pass and was counted as one.)"""
    SKIPPED.append(why)
    print(f"skip  {why}")


class Verdict:
    def __init__(self, allowed, outcome):
        self.allowed, self.outcome, self.reason = allowed, outcome, outcome


class FakeModels:
    def __init__(self):
        self.unloaded = []

    def resident_models(self):
        return ["jarvis-primary:8b"]

    def unload(self, name):
        self.unloaded.append(name)


def reset():
    for _ in range(300):                 # a change still finishing behind its answer
        if not getattr(S, "_PENDING", None):
            break
        __import__("time").sleep(0.02)
    with S._STANDBY_LOCK:
        S._STANDBY["pooled_stopped"] = False
    P.set_mode("active", "test")


def t_an_allowed_change_goes_through_the_gate():
    reset()
    asked = []

    def gate(action, detail, prompt):
        asked.append((action, detail["text"]))
        return Verdict(True, "auto")
    code, out = S.set_mode("quiet", by="phone", gate_check=gate)
    check("quiet: 200 and changed", code == 200 and out["changed"] and out["mode"] == "quiet",
          repr(out))
    check("asked under the owner's own action name", asked and asked[0][0] == "power_manage")
    check("the card says what the mode means and what refusing costs",
          "starts nothing on its own" in asked[0][1] and "If you say no" in asked[0][1])
    check("the power module really changed", P.current() == "quiet")


def t_refusals_change_nothing():
    for outcome in ("denied", "timed_out", "refused"):
        reset()
        code, out = S.set_mode("standby", gate_check=lambda *a, o=outcome: Verdict(False, o),
                               models=FakeModels())
        check(f"{outcome}: nothing changed, and it says so",
              P.current() == "active" and out["changed"] is False and "stays active" in out["message"],
              repr(out))
    reset()
    gm = types.ModuleType("jarvis_gate")

    def boom(*a, **k):
        raise RuntimeError("gate exploded")
    gm.check = boom
    sys.modules["jarvis_gate"] = gm
    try:
        S.set_mode("standby", models=FakeModels())
    finally:
        sys.modules.pop("jarvis_gate", None)
    check("a gate that raises changes nothing (fails closed)", P.current() == "active")


def t_standby_frees_the_card_and_says_so():
    reset()
    m = FakeModels()
    code, out = S.set_mode("standby", gate_check=lambda *a: Verdict(True, "auto"), models=m,
                           others=[], wait_s=WAIT_S)
    check("standby unloads the resident model", m.unloaded == ["jarvis-primary:8b"], repr(m.unloaded))
    check("and reports it", out.get("unloaded") == ["jarvis-primary:8b"], repr(out))
    check("and warns the next answer is slow", "5-15 seconds" in out["message"])
    code, out = S.set_mode("active", gate_check=lambda *a: Verdict(True, "auto"), models=m,
                           others=[], wait_s=WAIT_S)
    check("waking works the same way", P.current() == "active" and out["changed"])


def t_standby_frees_the_other_cards_too():
    # With two cards, "frees its graphics cards" has to cover the second
    # card's Ollama and the big model as well as the everyday model.
    reset()
    calls = []

    def engine(name, sentence=None, boom=False):
        def sleep(why):
            calls.append((name, why))
            if boom:
                raise RuntimeError("no")
            return {"stopped": bool(sentence), "sentence": sentence or ""}
        return types.SimpleNamespace(__name__=name, sleep=sleep)

    others = [engine("jarvis_second_card", "The second graphics card was freed too."),
              engine("jarvis_big_model"),
              engine("jarvis_other", boom=True)]
    code, out = S.set_mode("standby", gate_check=lambda *a: Verdict(True, "auto"),
                           models=FakeModels(), others=others)
    check("every engine is asked to sleep, once each, because of standby",
          [c[0] for c in calls] == ["jarvis_second_card", "jarvis_big_model", "jarvis_other"]
          and all("standby" in c[1] for c in calls), calls)
    check("what was freed is said, what had nothing to free says nothing",
          out.get("also", [])[:1] == ["The second graphics card was freed too."]
          and "The second graphics card was freed too." in out["message"]
          and len(out.get("also", [])) == 2, out)
    check("an engine that fails says so, and standby still happens",
          "Could not free jarvis_other" in out["also"][1] and P.current() == "standby", out)
    reset()
    calls.clear()
    S.set_mode("quiet", gate_check=lambda *a: Verdict(True, "auto"),
               models=FakeModels(), others=others)
    check("quiet frees nothing", calls == [])


def t_standby_asks_the_pooled_lane_to_sleep_too():
    """2026-11-04. Standby freed the second card's lane, the third's, the
    combined lane, the big model and the voices' engine - and left
    `jarvis_model_lanes` holding the Coding preset's 30B model on port 11450
    all night. The REAL default list is driven here, not a hand-made one: the
    only stand-in is `jarvis_model_lanes.sleep`, because the real one reads
    /api/ps on a lane nothing in a suite is running."""
    reset()
    import jarvis_model_lanes as L
    asked = []
    real = L.sleep

    def recorder(why="Atlas is on standby"):
        asked.append(why)
        return {"stopped": True,
                "sentence": "The pooled coding lane on port 11450 was stopped too."}

    L.sleep = recorder
    try:
        code, out = S.set_mode("standby", gate_check=lambda *a: Verdict(True, "auto"),
                               models=FakeModels(), ollama=FakeOllama())
    finally:
        L.sleep = real
    check("standby asks every engine its real list names, and the pooled lane is "
          "in that list", asked == ["Atlas is on standby"], (asked, code, out))
    check("... and it is asked BEFORE the answer is given, for the reason every "
          "other engine is asked: standby", asked == ["Atlas is on standby"], asked)
    check("... and the owner is told the big coding model was freed too",
          "The pooled coding lane on port 11450 was stopped too." in " ".join(out.get("also") or [])
          and "11450" in out.get("message", ""), out)
    check("... and standby REMEMBERS that it really stopped the lane, so waking "
          "can put the chosen Coding preset back (it used to be woken only by "
          "the owner re-applying the preset; 2026-11-05)",
          S._STANDBY["pooled_stopped"] is True, S._STANDBY)
    reset()
    asked.clear()
    L.sleep = recorder
    try:
        S.set_mode("quiet", gate_check=lambda *a: Verdict(True, "auto"),
                   models=FakeModels(), ollama=FakeOllama())
    finally:
        L.sleep = real
    check("... and Quiet does not stop the pooled lane", asked == [], asked)


def t_waking_restores_the_chosen_pooled_lane_only_when_standby_stopped_it():
    """2026-11-05. Standby stopped the Coding preset's 30B model on port 11450
    and nothing ever started it again: after any standby the still-chosen
    Coding preset pointed at a stopped port until the owner re-applied it.

    Waking now puts that lane back through
    `jarvis_model_lanes.start_pooled_lane(by="waking from standby")`, on the
    background seam the chat warm-up uses, and says so in the answer. Only
    when BOTH hold: the preset in `choice()` is the pooled one, and standby's
    own `stopped` flag says it really stopped the lane - a lane that was
    already down must not be auto-loaded.
    """
    import jarvis_model_lanes as L

    real_start, real_choice = L.start_pooled_lane, JP.choice
    started = []

    def start(**kw):
        started.append(kw)
        return 200, {"ok": True, "changed": True, "running": True}

    def engine(stopped, sentence=""):
        def sleep(why):
            return {"stopped": stopped, "sentence": sentence}
        return types.SimpleNamespace(__name__="jarvis_model_lanes", sleep=sleep)

    L.start_pooled_lane = start
    try:
        # (i) the chosen preset is the pooled one and standby stopped the lane.
        reset()
        JP.choice = lambda: "coding"
        S.set_mode("standby", gate_check=_auto, models=FakeModels(),
                   ollama=FakeOllama(), wait_s=WAIT_S,
                   others=[engine(True, "The pooled coding lane on port 11450 "
                                        "was stopped too.")])
        code, out = S.set_mode("active", gate_check=_auto, ollama=FakeOllama(),
                               warm=lambda fn: fn(), wait_s=WAIT_S)
        check("coding preset + a lane standby really stopped: waking starts it "
              "again through the lane's public entry point",
              code == 200 and len(started) == 1, (code, started, out))
        check("... and it says it is waking from standby, so the lane's own log "
              "names the reason",
              bool(started) and started[0].get("by") == "waking from standby",
              started)
        check("... through the same background seam the chat warm-up uses, so "
              "the power answer never waits for a model load",
              bool(started) and callable(started[0].get("gate"))
              and started[0]["gate"]("switch_model", {}, "prompt").allowed is True,
              started)
        check("... and the waking answer says what is happening, in plain words",
              "Standby stopped the Coding preset's pooled lane" in out.get("message", "")
              and "background on port 11450" in out.get("message", ""), out)

        # (ii) a preset that is not pooled: nothing is started.
        reset()
        started.clear()
        JP.choice = lambda: "documents"
        S.set_mode("standby", gate_check=_auto, models=FakeModels(),
                   ollama=FakeOllama(), others=[engine(True)], wait_s=WAIT_S)
        S.set_mode("active", gate_check=_auto, ollama=FakeOllama(),
                   warm=lambda fn: fn(), wait_s=WAIT_S)
        check("a preset that is not the pooled one: waking starts nothing",
              started == [], started)

        # (iii) the lane was already down: standby reports stopped=False, and
        # waking must not load a lane it did not put down.
        reset()
        started.clear()
        JP.choice = lambda: "coding"
        S.set_mode("standby", gate_check=_auto, models=FakeModels(),
                   ollama=FakeOllama(), others=[engine(False)], wait_s=WAIT_S)
        code, out = S.set_mode("active", gate_check=_auto, ollama=FakeOllama(),
                               warm=lambda fn: fn(), wait_s=WAIT_S)
        check("a lane that was already down is never auto-loaded on waking",
              started == [] and "pooled lane" not in out.get("message", ""),
              (started, out))
        # (iv) the owner goes back to Standby while the lane is still loading:
        # the background start stops it again, so standby's promise (the cards
        # are free) still holds.
        reset()
        started.clear()
        stopped = []
        real_stop = L.stop_pooled_lane

        def start_then_standby(**kw):
            started.append(kw)
            P.set_mode("standby", "test")     # the owner tapped Standby meanwhile
            return 200, {"ok": True, "changed": True, "running": True}

        def stop(**kw):
            stopped.append(kw)
            return 200, {"ok": True}

        L.start_pooled_lane, L.stop_pooled_lane = start_then_standby, stop
        try:
            JP.choice = lambda: "coding"
            S.set_mode("standby", gate_check=_auto, models=FakeModels(),
                       ollama=FakeOllama(), others=[engine(True)], wait_s=WAIT_S)
            S.set_mode("active", gate_check=_auto, ollama=FakeOllama(),
                       warm=lambda fn: fn(), wait_s=WAIT_S)
        finally:
            L.start_pooled_lane, L.stop_pooled_lane = start, real_stop
        check("... and if Standby comes back while the lane is still loading, "
              "the background start stops it again so the cards are free",
              len(stopped) == 1 and stopped[0].get("restore") is False, stopped)
    finally:
        L.start_pooled_lane, JP.choice = real_start, real_choice
        reset()


def t_standby_refused_while_a_task_runs():
    reset()
    TC.begin("appr_busy", "control_computer")
    try:
        m = FakeModels()
        code, out = S.set_mode("standby", gate_check=lambda *a: Verdict(True, "auto"), models=m)
    finally:
        TC.end("appr_busy")
    check("409 while a task runs, and nothing unloaded", code == 409 and m.unloaded == [], repr(out))


def t_only_the_three_modes():
    reset()
    for bad in ("sleeping", "", None, 3):
        code, out = S.set_mode(bad, gate_check=lambda *a: Verdict(True, "auto"))
        check(f"{bad!r} is refused with a 400", code == 400)
    check("a non-object body is a 400", S.handle_post(["quiet"])[0] == 400)
    code, out = S.set_mode("active", gate_check=lambda *a: Verdict(True, "auto"))
    check("asking for the mode it is already in changes nothing", out["changed"] is False)


def t_a_waiting_card_answers_202():
    import threading
    reset()
    release = threading.Event()

    def slow(*a):
        release.wait(3)
        return Verdict(True, "approved")
    code, out = S.set_mode("quiet", gate_check=slow, wait_s=0.05)
    check("while the card waits: 202, and not changed yet",
          code == 202 and out["changed"] is False and P.current() == "active", repr(out))
    release.set()


def t_one_power_card_at_a_time():
    # AP-8: with power_manage at tier "ask", three changes raised three cards,
    # and the one answered LAST decided the mode, not the one asked for last.
    import threading
    for _ in range(100):                      # the previous test's card ends
        if not getattr(S, "_PENDING", None):
            break
        __import__("time").sleep(0.02)
    reset()
    release, asked = threading.Event(), []

    def slow(action, detail, prompt):
        asked.append(prompt)
        release.wait(3)
        return Verdict(True, "approved")
    code, out = S.set_mode("standby", gate_check=slow, models=FakeModels(), wait_s=0.05)
    check("the first change: 202, a card waits, and it says 'your PC or phone'",
          code == 202 and "on your PC or phone" in out["message"]
          and "desktop" not in out["message"], repr(out))
    code2, out2 = S.set_mode("quiet", gate_check=slow, wait_s=0.05)
    check("a second change while it waits: 409, no second card",
          code2 == 409 and len(asked) == 1 and "already waiting" in out2["error"]
          and "standby" in out2["error"], repr(out2))
    release.set()
    for _ in range(100):
        if not S._PENDING:
            break
        __import__("time").sleep(0.02)
    check("once it is answered, a new change may raise a card", not S._PENDING)
    code3, _ = S.set_mode("active", gate_check=lambda *a: Verdict(True, "auto"))
    check("... and does", code3 == 200 and P.current() == "active")


def t_standby_rechecks_tasks_after_the_card():
    # AP-8: the running-task check ran only BEFORE the card. A task that
    # started while the card waited then had its model unloaded under it.
    import threading
    reset()
    release = threading.Event()
    m = FakeModels()
    done = {}

    def slow(action, detail, prompt):
        release.wait(3)
        return Verdict(True, "approved")
    real = S._running_tasks
    tasks = []
    S._running_tasks = lambda: list(tasks)
    try:
        box = {}
        t = threading.Thread(target=lambda: box.update(r=S.set_mode(
            "standby", gate_check=slow, models=m, wait_s=3)))
        t.start()
        __import__("time").sleep(0.1)
        tasks.append("task-1")                # a task starts while the card waits
        release.set()
        t.join(5)
        code, out = box["r"]
    finally:
        S._running_tasks = real
    check("approved after a task started: nothing unloaded, mode unchanged, 409 with why",
          m.unloaded == [] and P.current() == "active" and code == 409
          and "task started while the card waited" in out["message"], repr((code, out)))


def _auto(*a):
    return Verdict(True, "auto")


def _settled():
    for _ in range(300):
        if not S._PENDING:
            return
        __import__("time").sleep(0.02)


def t_standby_unloads_every_model_ollama_holds():
    reset()
    m = FakeModels()                                  # jarvis_models names only this one
    o = FakeOllama(["jarvis-primary:8b", "qwen2.5vl:7b", "nomic-embed-text:latest"])
    code, out = S.set_mode("standby", gate_check=_auto, models=m, ollama=o, others=[])
    check("every model /api/ps listed is asked to unload, not only jarvis_models' one",
          set(o.unloads) >= {"qwen2.5vl:7b", "nomic-embed-text:latest"} and o.loaded == [],
          repr((o.unloads, o.loaded)))
    check("... and all of them are said as unloaded, once each",
          sorted(out["unloaded"]) == ["jarvis-primary:8b", "nomic-embed-text:latest",
                                      "qwen2.5vl:7b"], repr(out))
    check("nothing still loaded: no 'still' sentence", "still_loaded" not in out
          and "Still loaded" not in out["message"], repr(out))

    reset()
    o = FakeOllama(["jarvis-primary:8b", "stuck:1b"], stubborn={"stuck:1b"})
    code, out = S.set_mode("standby", gate_check=_auto, models=FakeModels(), ollama=o,
                           others=[], wait_s=10)
    check("a model Ollama will not let go of is said plainly, and not claimed as unloaded",
          out.get("still_loaded") == ["stuck:1b"] and "stuck:1b" not in out["unloaded"]
          and "Still loaded after asking Ollama to unload it: stuck:1b." in out["message"],
          repr(out))

    reset()

    class NoUnload:
        def resident_models(self):
            return ["jarvis-primary:8b"]
    o = FakeOllama(["jarvis-primary:8b"])
    code, out = S.set_mode("standby", gate_check=_auto, models=NoUnload(), ollama=o, others=[])
    check("a jarvis_models without unload(): Ollama is asked directly, and it is freed",
          o.loaded == [] and out["unloaded"] == ["jarvis-primary:8b"] and "note" not in out,
          repr(out))


def t_only_this_pcs_ollama():
    for url, ok in (("http://127.0.0.1:11434", True), ("http://localhost:11434", True),
                    ("127.0.0.1:11434", True), ("http://0.0.0.0:11434", True),
                    ("http://10.0.0.5:11434", False), ("http://gpu-box.ts.net:11434", False),
                    ("https://ollama.com", False)):
        check(f"OLLAMA_URL {url}: {'this PC' if ok else 'refused'}",
              (S.EverydayOllama(url).url is not None) is ok)
    reset()
    o = FakeOllama(["jarvis-primary:8b"], url=None)
    code, out = S.set_mode("standby", gate_check=_auto, models=types.SimpleNamespace(),
                           ollama=o, others=[])
    check("another machine's Ollama is asked nothing, and that is said",
          o.unloads == [] and "OLLAMA_URL is not this PC" in out.get("note", ""), repr(out))
    src = (HERE / "jarvis_power_switch.py").read_text(encoding="utf-8")
    body = src[src.index("class EverydayOllama"):src.index("def everyday_ollama")]
    check("every call goes through jarvis_local_http (no proxy), never a bare urlopen",
          body.count("jarvis_local_http.urlopen(") == 2
          and "urllib.request.urlopen(" not in body)


#: How long a test here waits for the answer when it runs the warm-up in
#: place (`warm=lambda fn: fn()`). set_mode hands its work to a thread and
#: gives up after `wait_s` - 1.5 s by default - answering 202 "Waiting for
#: your approval on your PC or phone": a real answer for a real card, but one
#: with no `warm_up` in it. Running the warm-up in place puts jarvis_agent's
#: import (8,000-odd lines, and everything that pulls in) inside that same
#: 1.5 s, and a GitHub Windows runner compiles it from source every time
#: (PYTHONDONTWRITEBYTECODE=1, and no .pyc is shipped). On 2026-10-11 it
#: outran the 1.5 s and PR #265's backend-windows job failed on the 202 body:
#:
#:     FAIL  waking from standby loads the chat model at once
#:     KeyError: 'warm_up'
#:
#: This is patience, not a lower bar: every check below is the same check,
#: and the first now also asserts `code == 200`, so a timeout is named as the
#: timeout it is instead of surfacing as a KeyError.
WAIT_S = 30.0


def t_waking_loads_the_chat_model_again():
    import os
    reset()
    S.set_mode("standby", gate_check=_auto, models=FakeModels(), ollama=FakeOllama(), others=[])
    o = FakeOllama()
    os.environ["JARVIS_MODEL"] = "jarvis-primary"
    try:
        code, out = S.set_mode("active", gate_check=_auto, ollama=o,
                               warm=lambda fn: fn(), wait_s=WAIT_S)
    finally:
        os.environ.pop("JARVIS_MODEL", None)
    check("waking from standby loads the chat model at once",
          code == 200 and o.loads == ["jarvis-primary"]
          and S.warm_status()["state"] == "ready", repr((code, o.loads)))
    check("... and says so, naming it", out["warm_up"] == "jarvis-primary"
          and "Loading the chat model (jarvis-primary) again now" in out["message"], repr(out))
    o2 = FakeOllama()
    code, out = S.set_mode("quiet", gate_check=_auto, ollama=o2, warm=lambda fn: fn(),
                           wait_s=WAIT_S)
    check("active -> quiet loads nothing (the model was never unloaded)",
          o2.loads == [] and "warm_up" not in out, repr(out))
    reset()
    S.set_mode("standby", gate_check=_auto, models=FakeModels(), ollama=FakeOllama(), others=[])
    o3 = FakeOllama()
    os.environ["JARVIS_MODEL"] = "jarvis-primary"
    try:
        code, out = S.set_mode("quiet", gate_check=_auto, ollama=o3, warm=lambda fn: fn(),
                               wait_s=WAIT_S)
    finally:
        os.environ.pop("JARVIS_MODEL", None)
    check("standby -> quiet loads nothing: the apps let Quiet through on a stale link, "
          "so it must not start loading models (only Active, which they hold, does)",
          o3.loads == [] and "warm_up" not in out and P.current() == "quiet", repr(out))
    reset()


def t_the_warm_up_refuses_what_it_must():
    reset()
    o = FakeOllama()
    st = S.warm_up(P, o, "gpt-oss:120b-cloud")
    check("a cloud model is never loaded", o.loads == [] and st["state"] == "skipped"
          and "ollama.com" in st["why"], repr(st))
    st = S.warm_up(P, FakeOllama(url=None), "jarvis-primary")
    check("another machine's Ollama is never asked", st["state"] == "skipped"
          and "not this PC" in st["why"], repr(st))
    st = S.warm_up(P, o, None)
    check("no model known: nothing loaded, and the first answer's wait is said",
          st["state"] == "skipped" and "5-15 seconds" in st["why"], repr(st))

    class Boom(FakeOllama):
        def load(self, name):
            raise OSError("refused")
    st = S.warm_up(P, Boom(), "jarvis-primary")
    check("Ollama failing to load it is said, not raised", st["state"] == "failed", repr(st))

    class BackToSleep(FakeOllama):
        def load(self, name):
            super().load(name)
            P.set_mode("standby", "test")      # the owner chose Standby meanwhile
    o = BackToSleep()
    reset()
    st = S.warm_up(P, o, "jarvis-primary")
    check("back on standby while it loaded: unloaded again, standby's promise kept",
          o.loaded == [] and o.unloads == ["jarvis-primary"] and st["state"] == "skipped",
          repr((o.loaded, st)))
    reset()


def t_the_answer_comes_when_the_mode_has_changed():
    # Freeing the cards can take seconds. Waiting for it used to make the
    # answer "Waiting for your approval" when no card was up at all.
    reset()
    o = FakeOllama(["jarvis-primary:8b"], slow=0.5)
    code, out = S.set_mode("standby", gate_check=_auto, models=types.SimpleNamespace(),
                           ollama=o, others=[], wait_s=0.2)
    check("a slow unload: 200, changed, 'freeing the graphics card now' - not 202 waiting",
          code == 200 and out["changed"] is True and out.get("waiting") is None
          and "Freeing the graphics card now." in out["message"]
          and "approval" not in out["message"], repr((code, out)))
    check("... and the mode is already standby", P.current() == "standby")
    for _ in range(100):
        if not S._PENDING:
            break
        __import__("time").sleep(0.02)
    check("... and the unloading finishes behind it", o.loaded == [], repr(o.loaded))
    reset()


def t_why_is_the_callers_own():
    reset()
    S.set_mode("quiet", gate_check=_auto, by="the standby schedule", why="the standby schedule")
    check("the standby schedule is recorded as itself, not as 'the owner' (the tray would "
          "say 'set by hand')", P.status()["why"] == "the standby schedule", P.status())
    reset()
    S.set_mode("quiet", gate_check=_auto, by="phone")
    check("a tap in an app is still 'the owner, from ...'",
          P.status()["why"] == "the owner, from phone", P.status())
    reset()


def t_a_preload_names_the_lane_s_own_context():
    """The preload must carry `options.num_ctx`. Revert that and this fails:
    `{"model": name}` alone is the request that reloaded the owner's everyday
    lane at 2,048."""
    lane = FakeLane(loaded={"jarvis-primary:latest": 196608})
    try:
        got = S.EverydayOllama(lane.url).load("jarvis-primary")
        body = lane.bodies()
        check("a preload names the context the model is loaded at now (196608)",
              got == 196608 and len(body) == 1
              and (body[0].get("options") or {}).get("num_ctx") == 196608, (got, body))
        check("... so the request is never a bare {\"model\": name}",
              bool(body) and "options" in body[0], body)
        check("keep_alive is still left to Ollama's own setting",
              bool(body) and "keep_alive" not in body[0], body)
        check("nothing else is added - no prompt, no stream, no keep_alive",
              bool(body) and set(body[0]) == {"model", "options"}, body)
        check("... and the model name is unchanged", body and body[0]["model"] == "jarvis-primary", body)
    finally:
        lane.close()


def t_a_preload_after_standby_keeps_the_size_it_had():
    """The 00:51:30 load in the lane's own llama log: standby had unloaded the
    model at 00:45:52, so /api/ps was empty when the preload on waking went
    out - and it reloaded the model at `-c 2048`. What the lane was last SEEN
    at is what keeps the size."""
    lane = FakeLane(loaded={"qwen3.5:9b": 196608})
    try:
        o = S.EverydayOllama(lane.url)
        check("the lane is seen with its model loaded", o.ps() == ["qwen3.5:9b"], o.ps())
        lane.loaded.clear()                                   # standby unloaded it
        got = o.load("qwen3.5:9b")
        body = lane.bodies()
        check("the preload after standby keeps the context the lane had (196608), "
              "not Ollama's own 2,048 default",
              got == 196608 and (body[-1].get("options") or {}).get("num_ctx") == 196608,
              (got, body))
        check("and it is found by the bare name too (qwen3.5:9b / :latest are one model)",
              S.last_seen_context(lane.url, "qwen3.5:9b") == 196608
              and S.last_seen_context(lane.url, "qwen3.5:9b:latest") == 196608,
              S.last_seen_context(lane.url, "qwen3.5:9b:latest"))
    finally:
        lane.close()


def t_a_lane_never_seen_loaded_uses_the_models_own_num_ctx():
    lane = FakeLane(loaded={}, modelfile="num_ctx                        16384\ntemperature 0.6")
    try:
        got = S.EverydayOllama(lane.url).load("jarvis-primary")
        check("with nothing loaded, the model's own Modelfile num_ctx is named",
              got == 16384
              and (lane.bodies()[-1].get("options") or {}).get("num_ctx") == 16384,
              (got, lane.bodies()))
    finally:
        lane.close()


def t_no_context_known_means_no_preload_at_all():
    """A tag with no Modelfile num_ctx, on a lane this process has never seen
    loaded: sending the preload anyway IS the bug. Nothing goes out, and the
    first real question loads the model at the lane's own setting instead."""
    reset()
    lane = FakeLane(loaded={}, modelfile="stop                           <|endoftext|>")
    try:
        o = S.EverydayOllama(lane.url)
        raised = False
        try:
            o.load("qwen3.5:9b")
        except S.NoKnownContext:
            raised = True
        check("nothing can say which context the lane is set to: the preload is refused",
              raised, "load() sent something")
        check("... and NOTHING went to /api/generate (no context-blind load)",
              lane.bodies() == [], lane.bodies())
        st = S.warm_up(P, o, "qwen3.5:9b")
        check("the wake-up says the preload was skipped, and why",
              st["state"] == "skipped" and "no one could say which context" in st["why"], st)
        check("... and it still sends nothing", lane.bodies() == [], lane.bodies())
        check("... and it is not reported as a failure",
              st["state"] != "failed" and "load it instead" not in st["why"], st)
    finally:
        lane.close()
        reset()


def t_the_patch():
    import test_task_control as TT
    ok, out = TT.rehearse(["task-control.patch", "note-capture.patch", "power-mode.patch"],
                          TT.stack_skeleton())
    if ok is None:
        return skip(out)
    check("power-mode.patch applies after note-capture.patch, and reverts", ok is True, out)
    if ok:
        w = _block(out, 'if route == "/api/power":')
        check("the /api/power route is still there to check", bool(w))
        check("POST /api/power checks origin and token", "_origin_ok(self)" in w and "_token_ok(self)" in w)
        check("and hands it to jarvis_power_switch", "jarvis_power_switch.handle_post" in w)
    ps1 = (REPO / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8")
    start = ps1.index("$PATCHES = @(")
    names = [l.strip().strip("'") for l in ps1[start:ps1.index("\n)", start)].splitlines()
             if l.strip().startswith("'")]
    check("the script applies it right after note-capture.patch",
          "power-mode.patch" in names
          and names.index("power-mode.patch") == names.index("note-capture.patch") + 1)
    check("the script copies jarvis_power_switch.py in",
          "'jarvis_power_switch.py'" in ps1[ps1.index("$SHIPPED = @("):])


def t_the_real_file():
    if missing("jarvis_hud.py"):
        return skip("no jarvis_hud.py here; the rehearsal above is the proof")
    s = (BACKEND / "jarvis_hud.py").read_text(encoding="utf-8")
    check("the backend's jarvis_hud.py has POST /api/power (power-mode.patch applied)",
          'route == "/api/power"' in s)


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("t_") and callable(v)]
    for fn in tests:
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
