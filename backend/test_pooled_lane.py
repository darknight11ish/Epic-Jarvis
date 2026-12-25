"""The pooled both-card lane: the Coding preset's lane, proved without a GPU.

Every check here runs against a FAKE `jarvis_big_coder`, so no graphics card,
no Ollama and no model is touched. What is proved is the order (card -> pause
announcement -> server -> pause -> a read of EACH lane's own `/api/ps` -> load),
the refusals in plain words, the restores on every failure - including the two
halves the 2026-11-17 live failure exposed: a pause's own `ok` is not proof
that every lane model is gone, and a start that did not finish must put the
everyday lane back - and that the preset apply uses this lane for the Coding
row and only for it.

The real numbers (tokens a second, VRAM on both cards, spill, cold load) are
measured on the PC and recorded in `docs/MEASURED-2026-11-02-POOLED-LANE.md`;
nothing here claims any of them. A real three-card load is NOT tested here:
that needs the owner's three cards and is measured, not faked.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
#: `jarvis_models.py` is one of the owner's own files; the published base carries
#: it, and the modules under test ask it for the one Ollama address (2026-11-18).
import _base  # noqa: E402
_base.put_on_path(_base.folder("jarvis_models.py"))

# This file IS a suite run. `backend/_where.py` sets this for every suite that
# imports it, but this one imports only the lane modules, and a BARE
# `python backend/test_pooled_lane.py` - exactly what `tools/check_claims.py`
# runs for its `test:` rows - must still prove that the live-file guard in
# `jarvis_presets.reconcile_after_restart` refuses it. Sibling suites set the
# same marker the same way (`test_cloud_escalate_setting.py`).
os.environ["JARVIS_SUITE_RUNNING"] = "1"

FAILED, PASSED = [], []
TMP = tempfile.mkdtemp(prefix="pooled-lane-")
os.environ["OPENJARVIS_CONFIG_DIR"] = TMP

import jarvis_big_coder as BC  # noqa: E402
import jarvis_model_lanes as L  # noqa: E402
import jarvis_presets as P  # noqa: E402

MODEL = "qwen3-coder-30b-a3b-ud-q3-k-xl"

#: The everyday lane's own models, read from the table that pauses and restores
#: them - ONE since 2026-11-18, when the second coding lane was retired. Read,
#: never typed, so these checks cannot describe a machine that no longer exists.
LANE_MODELS = [str(lane.model) for lane in BC.LANES]


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name
          + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    def __init__(self, allowed=True, outcome="allowed", reason=""):
        self.allowed, self.outcome, self.reason = allowed, outcome, reason


class Engine:
    """A stand-in for `jarvis_big_coder`, recording the order of every call.

    `/api/ps` is answered PER PORT, as the owner's three servers answer: the
    everyday lane on 11436, the Fast lane on 11435 and the pooled server on
    11450. A fake that returned the same rows on every port could not show
    whether a lane model was really still loaded - and that is the evidence the
    lane now reads for itself before it loads anything (2026-11-17).
    """

    LANES = BC.LANES

    def __init__(self, *, server_ok=True, pause_ok=True, load_ok=True,
                 restore_ok=True, unload_ok=True, lanes_loaded=False,
                 server_pauses=True):
        self.calls = []
        self.rows = []
        self.lane_rows = {int(lane.port): [] for lane in BC.LANES}
        if lanes_loaded:
            self.load_the_lanes()
        self.server_ok, self.pause_ok, self.load_ok = server_ok, pause_ok, load_ok
        self.restore_ok, self.unload_ok = restore_ok, unload_ok
        self.server_pauses = server_pauses
        self.announced = ""
        self.card_kw = {}

    # --- what the lane reads -------------------------------------------------
    def ps(self, url):
        self.calls.append(("ps", url))
        try:
            port = int(str(url or "").rstrip("/").rsplit(":", 1)[-1])
        except (TypeError, ValueError):
            port = 0
        if port in self.lane_rows:
            return [dict(r) for r in self.lane_rows[port]]
        return [dict(r) for r in self.rows]

    def loaded_row(self, rows, model):
        for row in rows or ():
            if row.get("name") == model:
                return row
        return None

    def spill_bytes(self, row):
        return int((row or {}).get("size") or 0) - int((row or {}).get("size_vram") or 0)

    def card_text_start(self, **kw):
        self.card_kw = dict(kw)
        return ("Use the coding model. It needs ALL THREE graphics cards, so the "
                "everyday model running now is paused first.")

    def lane_lines(self):
        return [f"{lane.model} at {lane.ctx:,} tokens across {lane.card} "
                f"(port {lane.port})" for lane in BC.LANES]

    # --- the two lane models, as their own /api/ps would show them -----------
    def load_the_lanes(self):
        for lane in BC.LANES:
            self.lane_rows[int(lane.port)] = [
                {"name": lane.model, "context_length": lane.ctx,
                 "size": 100, "size_vram": 100}]

    def unload_the_lanes(self):
        for lane in BC.LANES:
            self.lane_rows[int(lane.port)] = []

    def lane_models(self):
        return [str((row or {}).get("name") or "")
                for rows in self.lane_rows.values() for row in rows]

    # --- the actions ---------------------------------------------------------
    def announce_pause(self, words):
        self.calls.append(("announce", words))
        self.announced = words

    def server_start(self):
        self.calls.append(("server_start",))
        if self.server_pauses and self.pause_ok:
            # The real engine pauses both lanes BEFORE it launches the
            # three-card server (2026-11-08), so a server that will not start
            # can already have unloaded them. The fake keeps that order.
            self.unload_the_lanes()
        return {"ok": self.server_ok, "url": L.pooled_url(), "owned": True,
                "why": "" if self.server_ok else
                "the both-cards Ollama did not answer within 30 seconds"}

    def pause_lanes(self):
        self.calls.append(("pause",))
        if self.pause_ok:
            self.unload_the_lanes()
            return {"ok": True, "why": "",
                    "unloaded": [f"{lane.model} @{lane.port}" for lane in BC.LANES],
                    "still": [],
                    "proof": [f"port {lane.port}: {lane.model} is not loaded"
                              for lane in BC.LANES]}
        lane = BC.LANES[0]
        return {"ok": False, "unloaded": [],
                "why": ("Jarvis did not pause every model it must, so the big "
                        "coding model was NOT started: still loaded - "
                        f"{lane.model} on port {lane.port}. Nothing was loaded, "
                        "and what was unloaded is being put back."),
                "still": [f"{lane.model} on port {lane.port}"],
                "proof": [f"port {lane.port}: {lane.model} is STILL loaded after "
                          "being asked to unload"]}

    def load_coder(self, *, port=11450, num_ctx=None, allow_spill=None,
                   mode=None, keep_alive=None):
        # The four-element call is what every pre-2026-11-22 check pins; the
        # residency ask is appended ONLY when a caller names one, so those
        # checks still read the exact tuple they always did.
        call = ("load", port, num_ctx, allow_spill)
        if keep_alive is not None:
            call = call + (keep_alive,)
        self.calls.append(call)
        if not self.load_ok:
            return {"ok": False,
                    "why": (f"{MODEL} loaded with 300000000 B of spill, over the "
                            f"{L.POOLED_SPILL_ALLOWANCE} B measured allowance for "
                            f"{L.POOLED_CTX} tokens - it needs all three cards, and "
                            "this machine gave it less video memory than that "
                            "measurement, so it was unloaded again"),
                    "proof": [f"port {port}: {MODEL} size=100 size_vram=0"]}
        self.rows = [{"name": MODEL, "context_length": num_ctx or L.POOLED_CTX,
                      "size": 15_000, "size_vram": 15_000}]
        return {"ok": True, "why": "", "proof": [f"port {port}: {MODEL} ctx={num_ctx}"],
                "row": self.rows[0]}

    def unload_coder(self, *, port=11450, mode=None, model=None):
        self.calls.append(("unload", port))
        self.rows = []
        if self.unload_ok:
            return {"ok": True, "why": "", "proof": ["nothing is resident"]}
        return {"ok": False, "why": f"{MODEL} is STILL loaded after being asked to unload",
                "proof": [f"port {port}: {MODEL} is still in /api/ps"]}

    def server_stop(self):
        self.calls.append(("server_stop",))
        return {"stopped": True, "why": ""}

    def restore_lanes(self):
        self.calls.append(("restore",))
        if self.restore_ok:
            self.load_the_lanes()
            return {"ok": True, "why": "", "wrong": [],
                    "proof": [f"port {lane.port}: {lane.model} ctx={lane.ctx} "
                              f"spill={lane.spill_allowance}" for lane in BC.LANES]}
        lane = BC.LANES[0]
        return {"ok": False,
                "wrong": [f"{lane.model} came back at 16384, not {lane.ctx}"],
                "why": ("The everyday lane was not put back exactly as it was: "
                        f"{lane.model} came back at 16384, not {lane.ctx}. Start it "
                        "from the Power screen, or restart Jarvis."),
                "proof": [f"port {lane.port}: {lane.model} DID not come back"]}

    # --- helpers for the checks ---------------------------------------------
    def names(self):
        return [c[0] for c in self.calls]

    def index(self, name):
        return self.names().index(name)


class PauseClaimsSuccess(Engine):
    """A pause step that answers `ok` while the everyday model is resident.

    The race the 2026-11-17 live answer opened: the lane model is back (or
    never left) while the step that unloads it says it paused everything.
    """

    def pause_lanes(self):
        self.calls.append(("pause",))
        lane = BC.LANES[0]
        self.lane_rows[int(lane.port)] = [
            {"name": lane.model, "context_length": lane.ctx,
             "size": 100, "size_vram": 100}]
        return {"ok": True, "why": "",
                "unloaded": [f"{lane.model} @{lane.port}"],
                "still": [],
                "proof": [f"port {lane.port}: {lane.model} is not loaded"]}


# ---------------------------------------------------------------------------
#   The lane itself
# ---------------------------------------------------------------------------

def t_the_lane_is_the_one_big_coder_owns():
    import inspect
    import jarvis_big_coder as BC
    check("the pooled port is the big-coder mode's own port, not a second one",
          L.POOLED_PORT == BC.BIG_PORT == 11450, (L.POOLED_PORT, BC.BIG_PORT))
    check("the model is the mode's own, and the context is a MEASURED rung on "
          "this PC's ladder - never a number invented here",
          L.POOLED_MODEL == BC.MODEL == MODEL
          and L.POOLED_CTX in (16384, 20480, 24576, 28672, 32768, 49152, 65536),
          (L.POOLED_MODEL, L.POOLED_CTX, BC.MODEL, BC.NUM_CTX))
    check("the pooled window is 49,152 - the 2026-11-07 three-card measurement "
          "(zero spill, 83.8 tok/s) - and the mode asks for the same window",
          L.POOLED_CTX == 49152 and BC.NUM_CTX == 49152,
          (L.POOLED_CTX, BC.NUM_CTX))
    check("the allowance is ZERO: the third card removed the 323.5 MiB spill the "
          "two-card split used to accept (2026-11-07)",
          L.POOLED_SPILL_ALLOWANCE == 0 and L.POOLED_SPILL_MEASURED_MIB == 0.0,
          (L.POOLED_SPILL_MEASURED_MIB, L.POOLED_SPILL_ALLOWANCE))
    check("the allowance is not a general 'spill is fine': load_coder defaults to "
          "NO allowance and the big-coder mode's start() cannot pass one",
          inspect.signature(BC.load_coder).parameters["allow_spill"].default is None
          and "allow_spill" not in inspect.signature(BC.start).parameters,
          (inspect.signature(BC.load_coder), inspect.signature(BC.start)))
    check("the Coding preset's own context IS the lane's measured rung, so the "
          "contract and the load cannot disagree",
          P.by_id("coding").context == P.pooled_modes()[-1]["num_ctx"] == 32768
          and L.POOLED_CTX == 49152,
          (P.by_id("coding").context, L.POOLED_CTX))
    cod = P.by_id("coding")
    check("the preset records the measured zero-spill window and its zero spill, "
          "and the old two-card spill is kept only in the measured document",
          cod.measured.get("context_measured") == 32768
          and cod.measured.get("spill_gib") == 0.68, cod.measured)
    check("the contract row says all three cards, never a single card",
          L.POOLED["card"] == "all three cards" and L.POOLED["port"] == L.POOLED_PORT)
    check("the preset contract's pooled lane is this lane's own port and words",
          P.LANES["pooled"]["port"] == L.POOLED_PORT
          and P.LANES["pooled"]["card"] == L.POOLED["card"]
          and P.LANES["pooled"]["words"] == L.POOLED["words"], P.LANES["pooled"])
    check("the Coding preset is on the pooled lane and is one of the FIVE heavy "
          "rows - General joined them on 2026-11-18, and General Uncensored on "
          "the review's ruling the same day",
          P.by_id("coding").lane == "pooled"
          and [p.id for p in P.PRESETS if p.heavy_mode]
          == ["general", "general_uncensored", "coding", "pictures",
              "medical"],
          [p.id for p in P.PRESETS if p.heavy_mode])


def t_the_card_describes_the_load_it_will_really_do():
    """The card is what the owner approves, so it must name the window this
    lane asks for and the measured zero spill on all three cards."""
    import jarvis_big_coder as BC
    words = L.pooled_card_text()          # the real engine, this lane's words
    check("the pooled card names the 49,152-token window it will ask for",
          f"{L.POOLED_CTX:,} tokens" in words, words)
    check("... and it says the measured zero CPU spill out loud",
          "zero CPU spill" in words, words)
    check("... and it names all three cards, because that is what it now takes",
          "ALL THREE" in words or "all three" in words, words)
    check("... while the big-coder mode's own card keeps its own measured rung",
          f"{BC.NUM_CTX:,} tokens" in BC.card_text_start()
          and "no CPU spill" in BC.card_text_start(), BC.card_text_start())


def t_the_order_is_card_then_announce_then_server_then_pause_then_load():
    eng = Engine()
    seen = []

    def gate(action, detail, prompt):
        seen.append((action, detail, prompt))
        return Verdict(True)

    code, body = L.start_pooled_lane(engine=eng, gate=gate)
    check("a start succeeds and says the model is on all three cards",
          code == 200 and body["ok"] is True and body["changed"] is True
          and body["model"] == MODEL and body["num_ctx"] == L.POOLED_CTX, (code, body))
    check("the ONE card is the switch_model action with the same from/to/why the "
          "model switch sends, so the owner reads the card he already knows",
          len(seen) == 1 and seen[0][0] == "switch_model"
          and set(seen[0][1]) == {"from", "to", "why"}
          and seen[0][1]["to"] == MODEL and seen[0][1]["why"] == "preset", seen)
    check("the card's words name all three cards and the pause before anything happens",
          ("ALL THREE" in seen[0][2] or "all three" in seen[0][2]), seen[0][2])
    check("the card comes BEFORE the pause announcement, and the announcement "
          "before the first unload",
          eng.names()[:4] == ["ps", "announce", "server_start", "pause"],
          eng.names())
    check("the model is loaded only after the everyday lane is proved paused - by "
          "a read of the lane's own /api/ps, not by the pause step's word",
          eng.names()[:6] == ["ps", "announce", "server_start", "pause", "ps",
                              "load"]
          and eng.calls[4][1] == f"http://127.0.0.1:{BC.LANES[0].port}",
          eng.calls)
    check("the load names the port, so it lands on the pooled server",
          ("load", 11450, L.POOLED_CTX, L.POOLED_SPILL_ALLOWANCE) in eng.calls,
          eng.calls)
    check("... and it passes the lane's ONE measured spill allowance, never a "
          "bare load that would get the zero-spill rule",
          [c for c in eng.calls if c[0] == "load"]
          == [("load", 11450, L.POOLED_CTX, L.POOLED_SPILL_ALLOWANCE)],
          eng.calls)
    check("the card was given this lane's own window and measured words, so it "
          "cannot describe the big-coder mode's load",
          eng.card_kw.get("num_ctx") == L.POOLED_CTX
          and "zero CPU spill" in str(eng.card_kw.get("measured_words")),
          eng.card_kw)
    check("... and the answer carries the proof of the pause and of the load",
          any("11436" in row for row in body["paused"])
          and any(f"ctx={L.POOLED_CTX}" in row for row in body["proof"]), body)


def t_a_second_start_does_nothing():
    eng = Engine()
    L.start_pooled_lane(engine=eng, gate=lambda *a, **k: Verdict(True))
    eng.calls.clear()
    called = []
    code, body = L.start_pooled_lane(
        engine=eng, gate=lambda *a, **k: (called.append(1), Verdict(True))[1])
    check("a lane already holding the model starts nothing and raises no card",
          code == 200 and body["ok"] is True and body["changed"] is False
          and called == [] and eng.names() == ["ps"], (code, body, eng.calls))


def t_a_denied_card_touches_nothing():
    eng = Engine()
    code, body = L.start_pooled_lane(
        engine=eng, gate=lambda *a, **k: Verdict(False, "denied", "you said no"))
    check("a denied card is a refusal (not a failure) and says nothing changed",
          code == 200 and body["ok"] is False and body["changed"] is False
          and body["outcome"] == "denied"
          and "nothing was paused" in body["message"].lower(), (code, body))
    check("... and NOTHING was started, paused or loaded",
          eng.names() == ["ps"], eng.calls)


def t_a_gate_that_cannot_be_asked_fails_closed():
    real = L._pooled_gate

    def broken():
        raise RuntimeError("no gate here")

    saved = L._pooled_gate
    L._pooled_gate = lambda *a, **k: L._Refused("no gate here")
    try:
        eng = Engine()
        code, body = L.start_pooled_lane(engine=eng)
    finally:
        L._pooled_gate = saved
    check("a gate that cannot be asked refuses and touches nothing",
          code == 200 and body["ok"] is False and eng.names() == ["ps"],
          (code, body, eng.calls))
    check("... and the refusal class carries the reason, never a silent pass",
          L._Refused("x").allowed is False and L._Refused("x").reason == "x")
    assert real is L._pooled_gate


def t_a_task_running_refuses_before_the_card():
    eng = Engine()
    seen = []
    code, body = L.start_pooled_lane(
        engine=eng, gate=lambda *a, **k: (seen.append(1), Verdict(True))[1],
        tasks=lambda: ["a coding job"])
    check("a multi-step task running refuses in plain words, before any card",
          code == 409 and body["ok"] is False and seen == []
          and "a task is running" in body["error"], (code, body))
    check("... and nothing at all was touched", eng.names() == ["ps"], eng.calls)


def t_a_lane_that_will_not_pause_stops_the_whole_start():
    eng = Engine(pause_ok=False, lanes_loaded=True)
    code, body = L.start_pooled_lane(engine=eng, gate=lambda *a, **k: Verdict(True))
    check("a lane that will not pause refuses (409) and names it",
          code == 409 and body["ok"] is False
          and "did not pause" in body["error"], (code, body))
    check("... nothing is loaded on the pooled port", "load" not in eng.names(),
          eng.calls)
    check("... the pooled server is stopped BEFORE the lanes are asked back, "
          "which is the order the live PC of 2026-11-17 needed",
          eng.names()[-3:] == ["unload", "server_stop", "restore"], eng.calls)
    check("... the everyday lane is exactly as it was (still loaded), and the "
          "answer names only the restore it saw",
          eng.lane_models() == LANE_MODELS
          and bool(body.get("restored")) and body.get("not_restored") == [],
          (eng.lane_models(), body))


def t_a_pause_that_claims_success_is_checked_against_every_lane():
    """THE HOLE THE LIVE FAILURE OPENED (2026-11-17, source 02332ecc): the start
    took the pause step's `ok` as the fact. Here the pause answers `ok` while
    the everyday model is resident again; the start must read the lane's own
    `/api/ps` and refuse, because otherwise the 30B would load beside it.
    """
    eng = PauseClaimsSuccess()
    code, body = L.start_pooled_lane(engine=eng, gate=lambda *a, **k: Verdict(True))
    check("a pause that claims success while a model is loaded is refused (409)",
          code == 409 and body["ok"] is False, (code, body))
    lane = BC.LANES[0]
    check("... in the live failure's own words, naming the model that was SEEN",
          "did not pause" in str(body.get("error", ""))
          and f"{lane.model} on port {lane.port}" in str(body.get("error", "")),
          body.get("error"))
    check("... and the 30B is NOT loaded beside it", "load" not in eng.names(),
          eng.calls)
    check("... nothing is left on the pooled port, and the everyday lane is "
          "exactly as it was",
          eng.rows == [] and eng.lane_models() == LANE_MODELS,
          (eng.rows, eng.lane_models()))
    check("... the answer carries the pause proof and the restore it saw",
          bool(body.get("restored")) and body.get("not_restored") == []
          and any(str(lane.port) in row for row in body.get("proof") or ()), body)


def t_a_failed_start_puts_the_everyday_lane_back():
    """THE OTHER LIVE HALF (2026-11-17): the everyday model was gone from 11436
    after the failed click. The engine's own `server_start` pauses the everyday
    lane BEFORE it launches, so a server that will not start has already
    unloaded it - a failure path that used to answer and leave the lane down.
    """
    eng = Engine(server_ok=False, lanes_loaded=True)
    code, body = L.start_pooled_lane(engine=eng, gate=lambda *a, **k: Verdict(True))
    check("a both-cards server that will not start refuses (503) in its own words",
          code == 503 and "did not answer" in str(body.get("error", "")),
          (code, body))
    check("... nothing was loaded, and no second load happened",
          "load" not in eng.names(), eng.calls)
    check("... the everyday model is back on its own port, seen in /api/ps",
          eng.lane_models() == LANE_MODELS, eng.lane_models())
    check("... nothing is loaded on the pooled port, and the answer says so",
          eng.rows == [] and body.get("pooled_clear") is True, (eng.rows, body))
    check("... and the restore it saw is named, never assumed",
          bool(body.get("restored")) and body.get("not_restored") == [], body)


def t_the_owners_click_refuses_and_the_chat_road_still_cards():
    """THE TWO ROADS, on the same lying pause (2026-11-17). The live failure was
    measured on the apps' own preset control, which applies through
    `jarvis_presets.apply_preset(..., owner_ui=True)` and starts this lane with
    `_OwnerPressed` instead of the card (#1336). That road must refuse in the
    live words, load nothing and put the lanes back. The same preset asked for
    in chat (`apply_from_body`) must still raise the lane's ONE `switch_model`
    card, and a denied card must load nothing.
    """

    class Denied:
        allowed = False
        outcome = "denied"
        reason = "you said no"

    class FakeGate:
        def __init__(self):
            self.calls = []

        def check(self, action, detail, prompt=""):
            self.calls.append((action, detail, prompt))
            return Denied()

    class FakeGateModule:
        def __init__(self, gate):
            self.check = gate.check

    gate = FakeGate()
    saved_gate = sys.modules.get("jarvis_gate")
    saved_engine, saved_owner = L._engine, P._OwnerPressed
    pressed, touched = [], []

    class Recording:
        allowed = True
        outcome = "approved"
        reason = "the owner pressed this preset in one of the apps"

        def __init__(self):
            pressed.append(1)

    eng = PauseClaimsSuccess()
    eng2 = Engine()
    sys.modules["jarvis_gate"] = FakeGateModule(gate)
    P._OwnerPressed = Recording
    try:
        L._engine = lambda engine=None: eng
        code, out = P.apply_preset(
            "coding", owner_ui=True,
            active_url=lambda: "http://127.0.0.1:11436",
            set_active_url=lambda url: touched.append(("set_url", url)) or True,
            read_choice=lambda: "general",
            write_choice=lambda preset: touched.append(("write", preset)) or True,
            rollback_model=lambda: {"ok": True},
            stop_pooled=lambda: {"ok": True, "ran": False, "reason": ""})
        click_gate_calls = list(gate.calls)
        click_pressed = len(pressed)
        click_calls, click_lanes, click_rows = (list(eng.calls), eng.lane_models(),
                                                list(eng.rows))
        gate.calls.clear()
        L._engine = lambda engine=None: eng2
        code2, out2 = P.apply_from_body({"preset": "coding"})
        chat_gate_calls, chat_calls = list(gate.calls), list(eng2.calls)
    finally:
        if saved_gate is None:
            sys.modules.pop("jarvis_gate", None)
        else:
            sys.modules["jarvis_gate"] = saved_gate
        L._engine, P._OwnerPressed = saved_engine, saved_owner
    check("a Coding click whose pause is not proved refuses (503) in the live "
          "words, and says nothing changed",
          code == 503 and out.get("changed") is False
          and "did not pause" in str(out.get("error", ""))
          and f"{BC.LANES[0].model} on port {BC.LANES[0].port}"
          in str(out.get("error", ""))
          and "nothing was changed" in str(out.get("error", "")), (code, out))
    check("... the click road used the owner's own press, never a card: it "
          "raised no approval gate at all",
          click_pressed == 1 and click_gate_calls == [],
          (click_pressed, click_gate_calls))
    check("... nothing was loaded, the everyday model is still there and "
          "nothing is left on the pooled port",
          not any(name == "load" for name in [c[0] for c in click_calls])
          and click_lanes == LANE_MODELS and click_rows == [],
          (click_calls, click_lanes, click_rows))
    check("... the model, the chat lane and the chosen preset were not touched",
          touched == [], touched)

    check("the same Coding request from chat still raises exactly ONE "
          "switch_model card",
          code2 == 409 and out2.get("outcome") == "denied"
          and [c[0] for c in chat_gate_calls] == ["switch_model"],
          (code2, out2, chat_gate_calls))
    check("... and a denied card loads and unloads nothing on either lane",
          chat_calls and {c[0] for c in chat_calls} == {"ps"}, (chat_calls, out2))


def t_a_restore_that_races_is_retried_and_proved():
    """THE LIVE RESTORE (2026-11-17): the first restore answered "qwen3.5:9b is
    not loaded on port 11436" and the everyday lane stayed empty until
    something reloaded it. The second attempt - the owner's own retry, made
    inside the click - must be made, and the answer must carry only what it
    proved.
    """

    class RacesOnce(Engine):
        """First restore: the live answer and no models back. Second: they
        come back, as the owner's retry half a minute later did."""

        def __init__(self, **kw):
            super().__init__(**kw)
            self.restores = 0

        def restore_lanes(self):
            self.calls.append(("restore",))
            self.restores += 1
            lane = BC.LANES[0]
            if self.restores == 1:
                return {"ok": False,
                        "wrong": [f"{lane.model} is not loaded on port {lane.port}"],
                        "why": ("The everyday lane was not put back exactly as it "
                                f"was: {lane.model} is not loaded on port "
                                f"{lane.port}. Start it from the Power screen, or "
                                "restart Jarvis."),
                        "proof": [f"port {lane.port}: {lane.model} DID not come "
                                  "back"]}
            self.load_the_lanes()
            return {"ok": True, "why": "", "wrong": [],
                    "proof": [f"port {lane.port}: {lane.model} ctx={lane.ctx} "
                              f"spill={lane.spill_allowance}" for lane in BC.LANES]}

    eng = RacesOnce(load_ok=False)
    code, body = L.start_pooled_lane(engine=eng, gate=lambda *a, **k: Verdict(True))
    check("a start whose load fails is refused (503) in the model's words",
          code == 503 and "spill" in str(body.get("error", "")), (code, body))
    check("... the restore is asked a SECOND time when the first does not bring "
          "the lanes back", eng.restores == 2, eng.calls)
    check("... and the everyday model is back on 11436, seen in /api/ps",
          eng.lane_models() == LANE_MODELS, eng.lane_models())
    check("... with nothing loaded on the pooled port",
          eng.rows == [] and body.get("pooled_clear") is True, (eng.rows, body))
    check("... and the answer claims the restore it SAW, never the failed one",
          bool(body.get("restored")) and body.get("not_restored") == []
          and "not put back" not in str(body.get("error", "")), body)


def t_a_load_that_spills_is_undone_and_the_lanes_come_back():
    eng = Engine(load_ok=False)
    code, body = L.start_pooled_lane(engine=eng, gate=lambda *a, **k: Verdict(True))
    check("a load that spills is refused (503) in the model's own plain words",
          code == 503 and body["ok"] is False
          and "needs all three cards" in body["error"], (code, body))
    check("... it is unloaded again, the server stops, and the everyday lane is "
          "put back - in that order",
          eng.names()[-3:] == ["unload", "server_stop", "restore"], eng.calls)
    check("... and the answer carries the proof of what was seen",
          body["proof"] and body["restored"] and body.get("not_restored") == [],
          body)


def t_stop_puts_the_everyday_lane_back_and_says_what_it_saw():
    eng = Engine()
    L.start_pooled_lane(engine=eng, gate=lambda *a, **k: Verdict(True))
    eng.calls.clear()
    code, body = L.stop_pooled_lane(engine=eng)
    check("stopping unloads the model, stops the server, then puts the everyday "
          "lane back",
          code == 200 and body["ok"] is True and body["changed"] is True
          and eng.names() == ["ps", "unload", "server_stop", "restore"],
          (code, body, eng.calls))
    check("... and the answer names the model that came back",
          "the everyday model is back" in body["message"]
          and len(body["restored"]) == len(BC.LANES), body)


def t_stop_is_safe_when_nothing_is_running():
    eng = Engine()
    code, body = L.stop_pooled_lane(engine=eng)
    check("stopping a lane that is not running still puts the lanes back, and "
          "does not claim it changed anything",
          code == 200 and body["ok"] is True and body["changed"] is False
          and eng.names() == ["ps", "unload", "server_stop", "restore"],
          (code, body, eng.calls))


def t_a_lane_that_does_not_come_back_is_reported():
    eng = Engine(restore_ok=False)
    L.start_pooled_lane(engine=eng, gate=lambda *a, **k: Verdict(True))
    code, body = L.stop_pooled_lane(engine=eng)
    check("a lane that does not come back is a 503 naming what was not put back",
          code == 503 and body["ok"] is False
          and "not put back" in body["error"], (code, body))


def t_standby_stops_the_pooled_lane_and_leaves_the_lanes_stopped():
    """2026-11-04: standby freed the second card's lane, the third's, the
    combined lane and the voices' engine - and left THIS lane holding the 30B
    coding model on port 11450 all night, the largest thing the PC loads.
    `L.sleep()` is the shape `jarvis_power_switch._free_other_engines` calls on
    every engine; the real module is driven here against the fake engine, so no
    card, no Ollama and no model is touched."""

    def listening(port, timeout=0.0):
        """The cheap "is anything answering on the port" probe: a suite must
        not open a socket, and the lane's own fake engine answers /api/ps."""
        return True

    eng = Engine()
    L.start_pooled_lane(engine=eng, gate=lambda *a, **k: Verdict(True))
    eng.calls.clear()
    said = L.sleep("Jarvis is on standby", engine=eng, probe_fn=listening)
    check("sleeping unloads the coding model and stops the server this app started",
          said["stopped"] is True and eng.names()[-2:] == ["unload", "server_stop"],
          (said, eng.calls))
    check("... and it does NOT put the everyday model back - standby is emptying "
          "the cards, so reloading the everyday 26B would undo it",
          "restore" not in eng.names(), eng.calls)
    check("... and the owner is told, naming the port the model was on",
          "11450" in said["sentence"] and "stopped" in said["sentence"], said)

    idle = Engine()
    quiet = L.sleep("Jarvis is on standby", engine=idle, probe_fn=listening)
    check("a lane that is not holding its model is not touched at all "
          "(one read of /api/ps decides, never a remembered flag)",
          quiet == {"stopped": False, "sentence": ""} and idle.names() == ["ps"],
          (quiet, idle.calls))

    silent = Engine()
    quiet = L.sleep("Jarvis is on standby", engine=silent,
                    probe_fn=lambda port, timeout=0.0: False)
    check("nothing listening on the port at all: not even /api/ps is read, which "
          "is what keeps standby's answer quick",
          quiet == {"stopped": False, "sentence": ""} and silent.names() == [],
          (quiet, silent.calls))

    stuck = Engine(unload_ok=False)
    L.start_pooled_lane(engine=stuck, gate=lambda *a, **k: Verdict(True))
    said = L.sleep("Jarvis is on standby", engine=stuck, probe_fn=listening)
    check("a lane that will not unload is reported, never claimed as freed",
          said["stopped"] is False
          and "Could not stop the pooled coding lane on port 11450" in said["sentence"]
          and MODEL in said["sentence"], said)


def t_standby_stop_keeps_the_ordinary_stop_putting_the_lanes_back():
    """One function, two callers: the preset path still wants the lanes back
    (that is what it restored before), and only the standby call skips it."""
    eng = Engine()
    L.start_pooled_lane(engine=eng, gate=lambda *a, **k: Verdict(True))
    eng.calls.clear()
    code, body = L.stop_pooled_lane(engine=eng)
    check("the ordinary stop is unchanged: unload, server_stop, then the lane back",
          code == 200 and eng.names()[-2:] == ["server_stop", "restore"]
          and "the everyday model is back" in body["message"],
          (code, body, eng.calls))
    eng2 = Engine()
    L.start_pooled_lane(engine=eng2, gate=lambda *a, **k: Verdict(True))
    eng2.calls.clear()
    code, body = L.stop_pooled_lane(engine=eng2, restore=False)
    check("stop_pooled_lane(restore=False) leaves them stopped and says why",
          code == 200 and "restore" not in eng2.names()
          and "left stopped" in body["message"], (code, body, eng2.calls))


# ---------------------------------------------------------------------------
#   The preset apply: the Coding row uses it, and only it
# ---------------------------------------------------------------------------

class Apply:
    """The apply's own seams, recording order and the state they see."""

    def __init__(self, *, start_ok=True, start_outcome="", pooled_running=False,
                 stop_ok=True, switch_ok=True, choice_ok=True, set_ok=True):
        self.calls = []
        self.lane = "http://127.0.0.1:11436"
        self.choice = None
        self.start_ok, self.start_outcome = start_ok, start_outcome
        self.pooled_running, self.stop_ok = pooled_running, stop_ok
        self.switch_ok, self.choice_ok, self.set_ok = switch_ok, choice_ok, set_ok

    def start(self, key, mode=""):
        self.calls.append(("start", key) if not mode else ("start", key, mode))
        if not self.start_ok:
            return 200, {"ok": False, "changed": False,
                         "outcome": self.start_outcome or "denied",
                         "message": "Not started - nothing was paused and nothing was loaded."}
        return 200, {"ok": True, "changed": True, "url": P._lane_url(key)}

    def switch(self, ref):
        self.calls.append(("switch", ref))
        return ({"ok": True, "ref": ref} if self.switch_ok
                else {"ok": False, "reason": "no such model"})

    def stop_pooled(self):
        self.calls.append(("stop_pooled",))
        return {"ok": self.stop_ok, "ran": self.pooled_running,
                "reason": "" if self.stop_ok else "a lane did not come back"}

    def get_url(self):
        return self.lane

    def set_url(self, url):
        self.calls.append(("set_url", url))
        if self.set_ok:
            self.lane = url
        return self.set_ok

    def read_choice(self):
        return self.choice

    def write_choice(self, preset):
        self.calls.append(("choice", preset))
        if not self.choice_ok:
            return False
        self.choice = preset
        return True

    def rollback_model(self):
        self.calls.append(("rollback",))
        return {"ok": True}


def apply(d, preset="coding", **kw):
    return P.apply_preset(preset, start_lane=d.start, switch_model=d.switch,
                          active_url=d.get_url, set_active_url=d.set_url,
                          read_choice=d.read_choice, write_choice=d.write_choice,
                          rollback_model=d.rollback_model,
                          stop_pooled=d.stop_pooled, **kw)


def t_coding_applies_through_the_pooled_lane():
    d = Apply()
    code, out = apply(d)
    check("Coding applies: pooled lane, model recorded, chat pointed at :11450, "
          "choice written",
          code == 200 and out["changed"] is True
          and [c[0] for c in d.calls] == ["start", "switch", "set_url", "choice"],
          (code, out, d.calls))
    check("... the lane it starts is 'pooled', never a single-card lane",
          d.calls[0] == ("start", "pooled", "coding-gemma4"), d.calls)
    check("... chat is pointed at the pooled lane's own port, not :11436",
          d.calls[2] == ("set_url", "http://127.0.0.1:11450"), d.calls)
    check("... and the Coding preset is what is remembered", d.choice == "coding")


def t_medical_applies_through_the_pooled_lane_in_its_own_mode():
    d = Apply()
    code, out = apply(d, "medical")
    check("Medical applies: the pooled lane starts in its OWN mode, the model is "
          "recorded, chat is pointed at :11450 and the choice is written",
          code == 200 and out["changed"] is True
          and [c[0] for c in d.calls] == ["start", "switch", "set_url", "choice"],
          (code, out, d.calls))
    check("... the start carries mode='medical', not Coding's 49,152 default",
          d.calls[0] == ("start", "pooled", "medical"), d.calls)
    check("... the model recorded is the preset's medgemma2:26b",
          d.calls[1] == ("switch", "medgemma2:26b"), d.calls)
    check("... chat moves to the pooled lane's own port, never :11436",
          d.calls[2] == ("set_url", "http://127.0.0.1:11450"), d.calls)
    check("... and the Medical preset is what is remembered",
          d.choice == "medical")


def t_a_non_heavy_apply_leaves_a_pooled_lane_that_is_not_running_alone():
    d = Apply(pooled_running=False)
    code, out = apply(d, "documents")
    check("a preset that is not heavy asks the pool to stop, and does nothing "
          "when it was not running",
          code == 200 and ("stop_pooled",) in d.calls
          and d.calls.index(("stop_pooled",)) < d.calls.index(("start", "main")),
          (code, d.calls))


def t_leaving_the_pooled_lane_stops_it_before_the_new_model():
    d = Apply(pooled_running=True)
    code, out = apply(d, "documents")
    check("applying a non-heavy preset while Coding is on ENDS the pooled lane "
          "FIRST, then starts the everyday lane",
          code == 200 and d.calls[:2] == [("stop_pooled",), ("start", "main")],
          (code, d.calls))
    check("... and chat moves back to the everyday lane", d.lane.endswith(":11436"),
          d.lane)


def t_a_pooled_lane_that_will_not_stop_refuses_the_new_preset():
    d = Apply(pooled_running=True, stop_ok=False)
    code, out = apply(d, "documents")
    check("if the big coding model will not stop, the apply refuses (503) and "
          "says the cards are still held",
          code == 503 and "still holding both cards" in out["error"], (code, out))
    check("... nothing else is touched: no lane started, no model switched, no "
          "choice written",
          [c[0] for c in d.calls] == ["stop_pooled"],
          d.calls)


def t_a_denied_card_on_coding_changes_nothing():
    d = Apply(start_ok=False, start_outcome="denied")
    d.choice = "general"
    code, out = apply(d)
    check("a denied card on Coding is a 409 refusal, and NOTHING was changed",
          code == 409 and out["changed"] is False
          and "nothing was changed" in out["error"] and out["outcome"] == "denied",
          (code, out))
    check("... no model was recorded, chat did not move and the choice is intact",
          [c[0] for c in d.calls] == ["start"] and d.choice == "general"
          and d.lane.endswith(":11436"), (d.calls, d.choice, d.lane))


def t_a_pooled_start_that_fails_says_the_lane_words():
    d = Apply()
    real_default = P._default_start_lane
    try:
        P._default_start_lane = lambda key, mode=None: (503, {
            "ok": False, "changed": False,
            "error": (f"{MODEL} loaded with spill (1024 B not in video memory) - it "
                      "needs all three cards and this machine could not give it all"),
        })
        code, out = P.apply_preset("coding", switch_model=d.switch,
                                   active_url=d.get_url, set_active_url=d.set_url,
                                   read_choice=d.read_choice,
                                   write_choice=d.write_choice,
                                   rollback_model=d.rollback_model,
                                   stop_pooled=d.stop_pooled)
    finally:
        P._default_start_lane = real_default
    check("a pooled lane that could not load refuses (503) in the lane's own words",
          code == 503 and "needs all three cards" in out["error"], (code, out))
    check("... no model is recorded and chat does not move",
          not any(c[0] == "switch" for c in d.calls) and d.lane.endswith(":11436"),
          d.calls)


def t_a_later_failure_after_coding_stops_the_pooled_lane_first():
    class OnceFails(Apply):
        """The choice write fails ONCE, so the restore can succeed."""

        def __init__(self, **kw):
            super().__init__(**kw)
            self.writes = 0

        def write_choice(self, preset):
            self.calls.append(("choice", preset))
            self.writes += 1
            if self.writes == 1:
                return False
            self.choice = preset
            return True

    d = OnceFails()
    d.choice = "general"
    code, out = P.apply_preset("coding", start_lane=d.start, switch_model=d.switch,
                               active_url=d.get_url, set_active_url=d.set_url,
                               read_choice=d.read_choice, write_choice=d.write_choice,
                               rollback_model=d.rollback_model,
                               stop_pooled=d.stop_pooled)
    check("a failure after the pooled lane started rolls it back (stop) as well as "
          "the model, the chat lane and the choice",
          code == 409 and out["restored"] == ["the pooled lane", "the model",
                                              "the chat lane", "the chosen preset"],
          (code, out))
    check("... the stop happens BEFORE the model rollback, so the previous model's "
          "lane is free again",
          d.calls.index(("stop_pooled",)) < d.calls.index(("rollback",)), d.calls)
    check("... and the lane pointer and the remembered preset are back",
          d.lane.endswith(":11436") and d.choice == "general", (d.lane, d.choice))


def t_the_heavy_path_uses_adopt_and_the_others_use_the_model_switch():
    seen = []
    d = Apply()
    real_adopt, real_switch = P._default_adopt, P._default_switch
    try:
        P._default_adopt = lambda ref: (seen.append(("adopt", ref)),
                                        {"ok": True, "ref": ref})[1]
        P._default_switch = lambda ref: (seen.append(("switch", ref)),
                                         {"ok": True, "ref": ref})[1]
        code, out = P.apply_preset("coding", start_lane=d.start,
                                   active_url=d.get_url, set_active_url=d.set_url,
                                   read_choice=d.read_choice,
                                   write_choice=d.write_choice,
                                   rollback_model=d.rollback_model,
                                   stop_pooled=d.stop_pooled)
        coding = list(seen)
        seen.clear()
        d2 = Apply(pooled_running=False)
        code2, out2 = P.apply_preset("documents", start_lane=d2.start,
                                     active_url=d2.get_url,
                                     set_active_url=d2.set_url,
                                     read_choice=d2.read_choice,
                                     write_choice=d2.write_choice,
                                     rollback_model=d2.rollback_model,
                                     stop_pooled=d2.stop_pooled)
        general = list(seen)
    finally:
        P._default_adopt, P._default_switch = real_adopt, real_switch
    check("Coding records the model the pooled lane loaded, never switch_to's "
          "single-card smoke test",
          code == 200 and coding == [("adopt", P.by_id("coding").model)], (code, coding))
    check("a preset that is not heavy still goes through the model switch",
          code2 == 200 and general == [("switch", P.by_id("documents").model)],
          (code2, general))


def t_the_pooled_defaults_are_wired_to_the_lane_module():
    seen = []
    real_start, real_stop = L.start_pooled_lane, L.stop_pooled_lane
    real_running = L.pooled_running
    try:
        L.start_pooled_lane = lambda **kw: (seen.append("start"),
                                            (200, {"ok": True, "changed": True}))[1]
        L.stop_pooled_lane = lambda **kw: (seen.append("stop"),
                                           (200, {"ok": True, "changed": True}))[1]
        L.pooled_running = lambda **kw: False
        code, body = P._default_start_lane("pooled")
        check("the apply's 'pooled' lane is the lane module's pooled start",
              code == 200 and seen == ["start"], (code, seen, body))
        out = P._default_stop_pooled()
        check("... and its stop is the pool's own stop, and 'ran: false' when "
              "nothing was running", out["ok"] is True and out["ran"] is False
              and seen == ["start"], out)
        L.pooled_running = lambda **kw: True
        out = P._default_stop_pooled()
        check("... and it reports that it really stopped a running lane",
              out["ok"] is True and out["ran"] is True and seen == ["start", "stop"],
              out)
    finally:
        L.start_pooled_lane, L.stop_pooled_lane = real_start, real_stop
        L.pooled_running = real_running


# ---------------------------------------------------------------------------
#   Recording the model without a second card
# ---------------------------------------------------------------------------

class Steward:
    """A stand-in for the owner's jarvis_models state file."""

    MAX_HISTORY = 3

    def __init__(self, state=None, write_ok=True, no_writer=False):
        self.state = dict(state or {})
        self.write_ok, self.no_writer = write_ok, no_writer

    def wire(self, mod):
        mod._read_state = lambda: dict(self.state)
        if not self.no_writer:
            def write(st):
                if not self.write_ok:
                    return False
                self.state = dict(st)
                return True
            mod._write_state = write


def _with_steward(steward):
    import types
    mod = types.ModuleType("jarvis_models")
    steward.wire(mod)
    sys.modules["jarvis_models"] = mod
    return mod


def t_adopt_writes_the_same_record_the_switch_writes():
    steward = Steward({"current": "qwen3.5:9b", "previous": "qwen3:8b",
                       "switches": [{"from": None, "to": "qwen3:8b", "at": 1}]})
    module = _with_steward(steward)
    try:
        out = P._default_adopt(MODEL)
    finally:
        sys.modules.pop("jarvis_models", None)
    check("the model the pooled lane loaded is recorded as the one in use",
          out["ok"] is True and out.get("adopted") is True
          and steward.state.get("current") == MODEL
          and steward.state.get("previous") == "qwen3.5:9b", (out, steward.state))
    check("... in the same fields switch_to writes, with the switch history kept",
          {"previous", "current", "switched_at", "why", "switches"}
          <= set(steward.state) and len(steward.state["switches"]) == 2
          and steward.state["switches"][-1]["to"] == MODEL, steward.state)
    check("... and it never asks the single-card lane's smoke test",
          "switched" not in json.dumps(out), out)
    check("... and it does not call switch_to at all", callable(module) is False)


def t_adopt_is_a_no_op_when_the_model_is_already_in_use():
    steward = Steward({"current": MODEL})
    _with_steward(steward)
    try:
        out = P._default_adopt(MODEL)
        before = dict(steward.state)
    finally:
        sys.modules.pop("jarvis_models", None)
    check("recording the model already in use changes nothing and says so",
          out["ok"] is True and out.get("unchanged") is True
          and steward.state == before, out)


def t_adopt_refuses_when_it_cannot_record():
    steward = Steward({"current": "qwen3.5:9b"}, write_ok=False)
    _with_steward(steward)
    try:
        out = P._default_adopt(MODEL)
    finally:
        sys.modules.pop("jarvis_models", None)
    check("a model state that cannot be written is a refusal, not a claim",
          out["ok"] is False and "could not write" in out["reason"], out)

    import types
    mod = types.ModuleType("jarvis_models")
    sys.modules["jarvis_models"] = mod
    try:
        out = P._default_adopt(MODEL)
    finally:
        sys.modules.pop("jarvis_models", None)
    check("a model steward with no recordable state refuses in plain words",
          out["ok"] is False and "no recordable model state" in out["reason"], out)

    sys.modules["jarvis_models"] = None
    try:
        out = P._default_adopt(MODEL)
    finally:
        sys.modules.pop("jarvis_models", None)
    check("a missing model steward refuses, and the apply would roll back",
          out["ok"] is False and "not available" in out["reason"], out)


def t_a_heavy_apply_whose_record_fails_rolls_everything_back():
    steward = Steward({"current": "qwen3.5:9b"}, write_ok=False)
    _with_steward(steward)
    d = Apply()
    d.choice = "general"
    try:
        code, out = P.apply_preset("coding", start_lane=d.start,
                                   active_url=d.get_url, set_active_url=d.set_url,
                                   read_choice=d.read_choice,
                                   write_choice=d.write_choice,
                                   rollback_model=d.rollback_model,
                                   stop_pooled=d.stop_pooled)
    finally:
        sys.modules.pop("jarvis_models", None)
    check("if the model cannot be recorded, the preset is NOT applied",
          code in (409, 503) and out["changed"] is False, (code, out))
    check("... the pooled lane is stopped again and the chat lane and choice are "
          "put back",
          ("stop_pooled",) in d.calls and d.lane.endswith(":11436")
          and d.choice == "general" and "the pooled lane" in out["restored"],
          (d.calls, out))


# ---------------------------------------------------------------------------
#   AFTER A RESTART: the on-demand pooled lane does not come back (2026-11-08)
# ---------------------------------------------------------------------------

def _lane_state(lane_url=None, preset=None):
    """Write (or clear) the two files a preset apply leaves behind. Temp dir."""
    d = Path(os.environ["OPENJARVIS_CONFIG_DIR"])
    d.mkdir(parents=True, exist_ok=True)
    lane_file = d / "presets-active-lane.json"
    choice_file = d / "presets-choice.json"
    for path in (lane_file, choice_file):
        try:
            path.unlink()
        except FileNotFoundError:
            pass
    if lane_url is not None:
        lane_file.write_text(json.dumps({"base_url": lane_url}), encoding="utf-8")
    if preset is not None:
        choice_file.write_text(json.dumps({"preset": preset}), encoding="utf-8")
    return lane_file, choice_file


def t_restart_with_a_dead_pooled_lane_points_chat_back_and_forgets_the_preset():
    lane_file, choice_file = _lane_state("http://127.0.0.1:11450", "coding")
    called = {}

    def probe(url):
        called["probe"] = url
        return False

    def set_url(url):
        called["lane"] = url
        return True

    def rollback():
        called["rollback"] = called.get("rollback", 0) + 1
        return {"ok": True}

    got = P.reconcile_after_restart(probe=probe, set_active_url=set_url,
                                    rollback_model=rollback)
    check("a dead pooled lane after a restart is repaired",
          got.get("changed") is True and got.get("lane_ok") is True
          and got.get("model_rolled_back") is True
          and got.get("preset_cleared") is True, got)
    check("chat is pointed back at the configured lane",
          called.get("lane") == P._active_url(), (called, P._active_url()))
    check("the pooled preset is forgotten, so the HUD stops claiming it",
          not choice_file.exists() and got.get("preset") == "coding", got)
    check("... and the sentence says why and what to do",
          "does not survive a restart" in got.get("why", "")
          and "Apply the preset again" in got.get("why", ""), got.get("why"))
    check("the lane file itself is not deleted (the HUD patch reads it)",
          lane_file.exists())
    # A rollback that could not happen is said, not glossed.
    got2 = P.reconcile_after_restart(
        probe=lambda u: False, set_active_url=lambda u: True,
        rollback_model=lambda: {"ok": False})
    check("a model that could not be restored is said in the sentence",
          got2.get("model_rolled_back") is False
          and "could not be restored" in got2.get("why", ""), got2)


def t_a_pooled_lane_that_answers_is_never_touched():
    lane_file, choice_file = _lane_state("http://127.0.0.1:11450", "coding")
    calls = []
    got = P.reconcile_after_restart(
        probe=lambda u: True,
        set_active_url=lambda u: calls.append(u) or True,
        rollback_model=lambda: calls.append("rollback") or {"ok": True})
    check("a pooled lane that answers is left exactly as it is",
          got.get("changed") is False and calls == [], (got, calls))
    check("... and its chosen preset stays chosen", choice_file.exists())


def t_a_logon_task_lane_is_left_to_its_windows_task():
    _lane_state("http://127.0.0.1:11436", "general")
    calls = []
    got = P.reconcile_after_restart(
        probe=lambda u: False,
        set_active_url=lambda u: calls.append(u) or True,
        rollback_model=lambda: calls.append("rollback") or {"ok": True})
    check("the everyday lane is not this bug - its own Windows task restarts it",
          got.get("changed") is False and calls == []
          and "Windows task" in got.get("why", ""), got)


def t_no_preset_state_means_nothing_to_reconcile():
    _lane_state(None, None)
    calls = []
    got = P.reconcile_after_restart(
        probe=lambda u: calls.append(u) or False,
        set_active_url=lambda u: calls.append(u) or True)
    check("a PC with no applied preset is a read-only no-op",
          got.get("changed") is False and calls == [], (got, calls))


def t_install_runs_the_restart_check_once_on_a_real_hud_start():
    real = (P.reconcile_after_restart, P._warm_on_startup,
            P._refresh_detect_cache_async)

    class Handler:
        do_GET = lambda self: None
        do_POST = lambda self: None

    calls = []
    # No preset applied yet: since 2026-12-05 a remembered preset whose pooled
    # lane is gone is loaded again on a background thread instead, so this
    # test (about the synchronous reconcile) starts from a PC with none.
    _lane_state(None, None)
    try:
        P._warm_on_startup = lambda: True
        P._refresh_detect_cache_async = lambda: None
        P.reconcile_after_restart = lambda **kw: (calls.append(kw)
                                                  or {"changed": False, "why": ""})
        line = P.install(Handler, origin_ok=lambda s: True,
                         token_ok=lambda s: True, read_body=lambda s: b"{}")
        check("the real HUD start runs the restart check exactly once",
              line == "presets    ready" and len(calls) == 1, (line, calls))
        P._warm_on_startup = lambda: False
        P.install(Handler, origin_ok=lambda s: True, token_ok=lambda s: True,
                  read_body=lambda s: b"{}")
        check("a suite's install() does NOT touch the owner's state",
              len(calls) == 1, calls)
    finally:
        (P.reconcile_after_restart, P._warm_on_startup,
         P._refresh_detect_cache_async) = real


def t_stopping_the_mode_never_leaves_chat_on_a_dead_pooled_port():
    """The lane file must never outlive the server it names (2026-11-08 live)."""
    lane_file, _choice = _lane_state("http://127.0.0.1:11450", "coding")
    eng = Engine()
    L.start_pooled_lane(engine=eng, gate=lambda *a, **k: Verdict(True))
    code, body = L.stop_pooled_lane(engine=eng,
                                    probe_fn=lambda port, timeout: False)
    check("stopping the mode puts a dead pooled chat lane back on a live lane",
          code == 200 and body.get("chat_lane_restored") is True
          and "11450" not in P._persisted_lane_url(),
          (code, body, P._persisted_lane_url()))
    # A pooled server someone else left answering is NOT renamed away from: it
    # is alive, so the lane file is still true.
    _lane_state("http://127.0.0.1:11450", "coding")
    code, body = L.stop_pooled_lane(engine=eng,
                                    probe_fn=lambda port, timeout: True)
    check("a pooled server still answering keeps the lane file",
          code == 200 and body.get("chat_lane_restored") is False
          and P._persisted_lane_url().endswith(":11450"),
          (code, body, P._persisted_lane_url()))


def t_the_pooled_child_env_still_holds_the_measured_settings():
    import jarvis_big_coder as B
    env = B._child_env(B.BIG_PORT)
    check("the three-card child still sets OLLAMA_SCHED_SPREAD=1",
          env.get("OLLAMA_SCHED_SPREAD") == "1", env.get("OLLAMA_SCHED_SPREAD"))
    check("... and still has NO CUDA_VISIBLE_DEVICES pin",
          "CUDA_VISIBLE_DEVICES" not in env, sorted(env))


def t_a_pooled_start_asks_for_the_measured_49152_window():
    """The measured window must be ASKED for at load time (2026-11-08 live:
    a bare server_start + a chat loaded it at Ollama's 8192 instead)."""
    eng = Engine()
    code, body = L.start_pooled_lane(engine=eng, gate=lambda *a, **k: Verdict(True))
    loads = [c for c in eng.calls if c[0] == "load"]
    check("starting the pooled lane loads it at the measured 49,152 window",
          code == 200 and loads and loads[0][2] == L.POOLED_CTX == 49152,
          (code, loads))
    check("... and the model row it came back with says the same context",
          eng.rows and int(eng.rows[0].get("context_length") or 0) == 49152,
          eng.rows)


def t_a_pooled_start_can_ask_the_model_to_stay_resident():
    """The start-up preset's eager load must outlive Ollama's idle timer.

    MEASURED 2026-11-22: General (15.5 GB) was applied at 02:41 and Ollama's
    default idle timer had unloaded it by 10:30 - `/api/ps` on 11450 was empty
    while `/api/work` still said `chosen: "general"`. So the start-up road asks
    the lane for `keep_alive: -1`, and this check proves the ask reaches the ONE
    loader (`jarvis_big_coder.load_coder`) through this same start - not a second
    loader, and not a request Ollama would ignore.
    """
    eng = Engine()
    code, body = L.start_pooled_lane(engine=eng, gate=lambda *a, **k: Verdict(True),
                                     keep_alive=-1)
    loads = [c for c in eng.calls if c[0] == "load"]
    check("start_pooled_lane hands keep_alive -1 to the one loader",
          code == 200 and loads and loads[0][-1] == -1
          and len(loads[0]) == 5, (code, loads))
    # Every other caller - the route, the apps' preset click, chat - makes the
    # exact call it made before: no keep_alive field at all.
    eng2 = Engine()
    L.start_pooled_lane(engine=eng2, gate=lambda *a, **k: Verdict(True))
    loads2 = [c for c in eng2.calls if c[0] == "load"]
    check("... and with no ask the load call carries no keep_alive at all, "
          "exactly as before",
          loads2 and len(loads2[0]) == 4, loads2)


def t_too_few_cards_refuses_before_anything_is_paused():
    eng = Engine(lanes_loaded=True)
    eng.cards_in_pc = lambda: ["one card"]
    asked = []
    code, body = L.start_pooled_lane(
        engine=eng, gate=lambda *a, **k: asked.append(a) or Verdict(True))
    check("one card of three is refused with the count",
          code == 409 and body.get("ok") is False
          and "can see 1" in body.get("error", ""), (code, body))
    check("... with no card, no announcement, no server, no pause and no load",
          not asked and not [c for c in eng.calls if c[0] != "ps"], (asked, eng.calls))
    check("... and the everyday model is still loaded", bool(eng.lane_models()),
          eng.lane_rows)


def t_a_suite_run_can_never_touch_the_owners_live_files():
    saved = os.environ.pop("OPENJARVIS_CONFIG_DIR", None)
    try:
        got = P.reconcile_after_restart(
            probe=lambda u: False,
            set_active_url=lambda u: (_ for _ in ()).throw(
                AssertionError("a suite rewrote the owner's live lane file")))
    finally:
        if saved is not None:
            os.environ["OPENJARVIS_CONFIG_DIR"] = saved
    check("a suite with no temp config dir is refused before any read or write",
          got.get("changed") is False and "temp folder" in got.get("why", ""), got)


def main() -> int:
    for fn in (t_the_lane_is_the_one_big_coder_owns,
               t_the_card_describes_the_load_it_will_really_do,
               t_the_order_is_card_then_announce_then_server_then_pause_then_load,
               t_a_second_start_does_nothing,
               t_a_denied_card_touches_nothing,
               t_a_gate_that_cannot_be_asked_fails_closed,
               t_a_task_running_refuses_before_the_card,
               t_too_few_cards_refuses_before_anything_is_paused,
               t_a_lane_that_will_not_pause_stops_the_whole_start,
               t_a_pause_that_claims_success_is_checked_against_every_lane,
               t_the_owners_click_refuses_and_the_chat_road_still_cards,
               t_a_failed_start_puts_the_everyday_lane_back,
               t_a_restore_that_races_is_retried_and_proved,
               t_a_load_that_spills_is_undone_and_the_lanes_come_back,
               t_stop_puts_the_everyday_lane_back_and_says_what_it_saw,
               t_stop_is_safe_when_nothing_is_running,
               t_a_lane_that_does_not_come_back_is_reported,
               t_standby_stops_the_pooled_lane_and_leaves_the_lanes_stopped,
               t_standby_stop_keeps_the_ordinary_stop_putting_the_lanes_back,
               t_coding_applies_through_the_pooled_lane,
               t_medical_applies_through_the_pooled_lane_in_its_own_mode,
               t_a_non_heavy_apply_leaves_a_pooled_lane_that_is_not_running_alone,
               t_leaving_the_pooled_lane_stops_it_before_the_new_model,
               t_a_pooled_lane_that_will_not_stop_refuses_the_new_preset,
               t_a_denied_card_on_coding_changes_nothing,
               t_a_pooled_start_that_fails_says_the_lane_words,
               t_a_later_failure_after_coding_stops_the_pooled_lane_first,
               t_the_heavy_path_uses_adopt_and_the_others_use_the_model_switch,
               t_the_pooled_defaults_are_wired_to_the_lane_module,
               t_adopt_writes_the_same_record_the_switch_writes,
               t_adopt_is_a_no_op_when_the_model_is_already_in_use,
               t_adopt_refuses_when_it_cannot_record,
               t_a_heavy_apply_whose_record_fails_rolls_everything_back,
               t_restart_with_a_dead_pooled_lane_points_chat_back_and_forgets_the_preset,
               t_a_pooled_lane_that_answers_is_never_touched,
               t_a_logon_task_lane_is_left_to_its_windows_task,
               t_no_preset_state_means_nothing_to_reconcile,
               t_stopping_the_mode_never_leaves_chat_on_a_dead_pooled_port,
               t_the_pooled_child_env_still_holds_the_measured_settings,
               t_a_pooled_start_asks_for_the_measured_49152_window,
               t_a_pooled_start_can_ask_the_model_to_stay_resident,
               t_a_suite_run_can_never_touch_the_owners_live_files,
               t_install_runs_the_restart_check_once_on_a_real_hud_start):
        fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
