"""test_big_coder.py - the 30B coder's pause/restore contract, proved.

    python3 test_big_coder.py

WHAT THIS IS ABOUT

`jarvis_big_coder.py` is the one model on this PC that needs ALL THREE graphics
cards, so it can never sit beside the owner's one always-on lane. The whole
feature is therefore a contract about ORDER and EVIDENCE, and this suite is
what holds it:

  1. it is OFF by default, and a start while it is off touches nothing at all;
  2. the pause is ANNOUNCED before anything on the cards is touched, and the
     announcement names the everyday lane, its model and its context;
  3. the lane must be proved gone from /api/ps before the model is loaded - a
     lane that will not go means NOTHING is loaded;
  4. the model must load with ZERO spill at the measured context, or it is
     unloaded again and the lane is put back. This MODE passes no allowance,
     so for it zero spill is the whole rule; the Coding preset's pooled lane is
     the one measured exception and `load_coder`'s own test proves its bound;
  5. at NO point are the model and a lane model resident together (the trace
     below is checked step by step, not just at the end);
  6. stopping puts the everyday lane back EXACTLY: 11436
     qwen3.5:9b at 196608 on the RTX 2060, with zero spill, proved from
     /api/ps - right model,
     right context, spill within the allowance;
  7. a lane that does not come back is REPORTED as a failure, never glossed.

THE RETIRED SECOND LANE. The coding lane on port 11435 (`qwen3:8b` at 16384)
was retired on 2026-11-18 (the owner: "i dont need a separate coding lane on
any preset. each preset should be dedicated to one preset local ai model"), so
`LANES` holds ONE entry and this suite proves nothing pauses, restores or
starts a second one.

Nothing in the suite touches the owner's PC: every /api/ps and every load is a
fake world, and the suite's own config folder is a temporary directory it
removes. It also checks the delivery half - the patch applies to the published
base, the module is in both SHIPPED lists, and apply-patches.ps1 stays ASCII.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import BACKEND, REPO, missing  # noqa: E402

import jarvis_big_coder as B  # noqa: E402

FAILED, PASSED, SKIPPED = [], [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    SKIPPED.append(why)
    print(f"skip  {why}")


# --------------------------------------------------------------------------
#   A whole PC, in a dictionary: three ports, their /api/ps, and a trace
# --------------------------------------------------------------------------

LANE_11436 = B.LANES[0]


class World:
    """Two Ollama servers as dictionaries: the everyday lane on 11436 and the
    mode's own three-card server on 11450. `ports[port]` maps a model name
    to its /api/ps row, or is None when the server does not answer."""

    def __init__(self):
        self.ports = {
            11436: {LANE_11436.model: self.row(LANE_11436.model, LANE_11436.ctx,
                                              LANE_11436.spill_allowance)},
            11450: {},
        }
        self.trace = []          # every call, in order
        self.snapshots = []      # (what, coder_resident, lanes_resident)
        self.unload_refuses = set()   # ports whose unload silently does nothing
        self.load_ctx_override = {}   # port -> ctx the server really uses
        self.spill_bytes = 0          # bytes the coder loads with NOT in VRAM
        self.spill_unreadable = False  # the /api/ps row does not say size/size_vram
        self.lane_spill = {}          # port -> bytes a LANE loads back with, NOT in VRAM

    @staticmethod
    def row(name, ctx, spill=0):
        return {"name": name, "context_length": ctx,
                "size": 10_000_000_000, "size_vram": 10_000_000_000 - spill}

    def snapshot(self, what):
        code = B.MODEL in (self.ports.get(11450) or {})
        lanes = sorted(n for n in (self.ports.get(11436) or {}))
        self.snapshots.append((what, code, lanes))

    # -- the module's four HTTP faces, all faked ---------------------------
    def ps(self, url):
        port = self._port(url)
        rows = self.ports.get(port, None)
        return None if rows is None else [dict(r) for r in rows.values()]

    def unload(self, url, model):
        port = self._port(url)
        self.trace.append(("unload", port, model))
        if port in self.unload_refuses:
            self.snapshot(f"unload {model} on {port} (refused)")
            return True
        (self.ports.get(port) or {}).pop(model, None)
        self.snapshot(f"unload {model} on {port}")
        return True

    def load(self, url, model, num_ctx):
        port = self._port(url)
        self.trace.append(("load", port, model, int(num_ctx)))
        ctx = int(self.load_ctx_override.get(port, num_ctx))
        spill = self.spill_bytes if model == B.MODEL else int(self.lane_spill.get(port, 0))
        row = self.row(model, ctx, spill)
        if model == B.MODEL and self.spill_unreadable:
            row["size"], row["size_vram"] = "unknown", "unknown"
        self.ports.setdefault(port, {})[model] = row
        self.snapshot(f"load {model} on {port}")
        return True

    def known_on(self, url):
        port = self._port(url)
        if self.ports.get(port) is None:
            return None
        return port == 11450 or B.MODEL in (self.ports.get(port) or {})

    def server_start(self, port=B.BIG_PORT):
        self.trace.append(("server_start", int(port)))
        self.ports.setdefault(int(port), {})
        self.snapshot(f"server on {port}")
        return {"ok": True, "url": f"p{port}", "owned": True, "why": ""}

    def server_stop(self):
        self.trace.append(("server_stop",))
        self.ports[11450] = None
        self.snapshot("server stopped")
        return {"stopped": True, "why": ""}

    @staticmethod
    def _port(url):
        m = re.search(r"(\d+)$", str(url))
        return int(m.group(1)) if m else 0


class Wired:
    """Point the module at a World and remove it again afterwards."""

    def __init__(self, world, cfg):
        self.world, self.cfg = world, cfg
        self.saved = {}

    def __enter__(self):
        T = B
        for name, fn in (("ps", self.world.ps), ("unload", self.world.unload),
                         ("load", self.world.load), ("known_on", self.world.known_on),
                         ("server_start", self.world.server_start),
                         ("server_stop", self.world.server_stop),
                         ("config_dir", lambda: str(self.cfg)),
                         ("_url", lambda p: f"p{int(p)}")):
            self.saved[name] = getattr(T, name)
            setattr(T, name, fn)
        return self.world

    def __exit__(self, *exc):
        for name, fn in self.saved.items():
            setattr(B, name, fn)
        return False


class Verdict:
    def __init__(self, allowed, outcome=None, reason=""):
        self.allowed, self.outcome, self.reason = allowed, outcome, reason


def _fresh_switch(cfg):
    p = Path(cfg) / B.SWITCH_FILE
    if p.exists():
        p.unlink()


def _turn_on(cfg, *, gate=None):
    """The switch, through a card that is allowed (or not)."""
    return B.set_enabled(True, by="test", gate_check=gate or (lambda *a, **k: Verdict(True)))


# --------------------------------------------------------------------------
#   The states and the words
# --------------------------------------------------------------------------


def t_the_switch_is_off_by_default():
    """The whole feature rests on this: nothing is on until the owner says
    so, and a damaged file is OFF, never ON."""
    cfg = tempfile.mkdtemp(prefix="big-coder-cfg-")
    try:
        _fresh_switch(cfg)
        with Wired(World(), cfg):
            check("a machine that has never run this has the switch OFF", B.enabled() is False)
            Path(cfg, B.SWITCH_FILE).write_text("{ not json", encoding="utf-8")
            check("a damaged switch file is OFF, not on", B.enabled() is False)
            Path(cfg, B.SWITCH_FILE).write_text('{"on": false}', encoding="utf-8")
            check("an explicit false is OFF", B.enabled() is False)
    finally:
        shutil.rmtree(cfg, ignore_errors=True)


def t_the_card_names_the_everyday_lane():
    """The announcement has to say WHICH model stops and what it comes back at
    - the owner is deciding whether to interrupt his own assistant."""
    words = B.card_text_start()
    check("the card names the model and all three cards it needs",
          B.MODEL in words and "ALL THREE" in words)
    for lane in B.LANES:
        check(f"the card names {lane.model} at {lane.ctx:,} across {lane.card}",
              lane.model in words and f"{lane.ctx:,}" in words and lane.card in words,
              words)
    check("the card says the context is the largest with no spill", "spill" in words)
    check("the card says nothing is downloaded", "downloaded" in words)
    check("... and nothing in it claims a second lane is paused",
          words.count("pausing") == len(B.LANES), words)


def t_turning_it_on_is_one_card_and_off_is_immediate():
    cfg = tempfile.mkdtemp(prefix="big-coder-cfg-")
    try:
        _fresh_switch(cfg)
        seen = []

        def refusing(action, detail, prompt):
            seen.append(action)
            return Verdict(False, "denied")

        with Wired(World(), cfg):
            code, out = B.set_enabled(True, by="test", gate_check=refusing)
            check("a refused card leaves the switch OFF", B.enabled() is False and out["ok"] is False)
            check("... and asks the gate with an EXISTING action name",
                  seen == [B.ACTION_ON] and B.ACTION_ON == "change_own_config", seen)
            code, out = _turn_on(cfg)
            check("an allowed card turns it ON", B.enabled() is True and out["changed"] is True)
            calls = []

            def never(action, detail, prompt):
                calls.append(action)
                return Verdict(True)

            code, out = B.set_enabled(False, by="test", gate_check=never)
            check("turning it OFF is immediate - the gate is never asked", calls == [])
            check("... and it really is off", B.enabled() is False and out["changed"] is True)
            code, out = B.set_enabled(False, by="test", gate_check=never)
            check("asking for OFF twice is not a change", out["changed"] is False)
    finally:
        shutil.rmtree(cfg, ignore_errors=True)


# --------------------------------------------------------------------------
#   The contract
# --------------------------------------------------------------------------


def t_a_start_while_it_is_off_touches_nothing():
    cfg = tempfile.mkdtemp(prefix="big-coder-cfg-")
    try:
        _fresh_switch(cfg)
        w = World()
        with Wired(w, cfg):
            code, out = B.start(by="test", gate_check=lambda *a, **k: Verdict(True))
            check("a start while the switch is off is refused (409)", code == 409, str(out))
            check("... nothing was unloaded, loaded or started", w.trace == [], str(w.trace))
            check("... and the everyday lane is exactly as it was",
                  LANE_11436.model in w.ports[11436])
    finally:
        shutil.rmtree(cfg, ignore_errors=True)


def t_a_start_refuses_while_a_task_is_running():
    cfg = tempfile.mkdtemp(prefix="big-coder-cfg-")
    try:
        _fresh_switch(cfg)
        w = World()
        with Wired(w, cfg):
            _turn_on(cfg)
            code, out = B.start(by="test", gate_check=lambda *a, **k: Verdict(True),
                                tasks=lambda: [{"id": "t1"}])
            check("a running task stops the mode before anything is touched (409)",
                  code == 409, str(out))
            check("... and nothing was paused or loaded", w.trace == [], str(w.trace))
    finally:
        shutil.rmtree(cfg, ignore_errors=True)


def t_the_pause_is_announced_before_anything_is_touched():
    """The order is the contract. The announcement must come before the first
    unload - proved from the call trace, not from the wording."""
    cfg = tempfile.mkdtemp(prefix="big-coder-cfg-")
    try:
        _fresh_switch(cfg)
        w = World()
        published = []
        saved_pub = B._publish
        with Wired(w, cfg):
            _turn_on(cfg)
            # Every announcement leaves a mark IN the same trace as the unloads,
            # so "announced first" is a fact about one ordered list.
            B._publish = lambda kind, data: (published.append((kind, dict(data))),
                                             w.trace.append(("announce", data.get("state"))))
            try:
                code, out = B.start(by="test", gate_check=lambda *a, **k: Verdict(True))
            finally:
                B._publish = saved_pub
            check("the mode starts (200)", code == 200 and out.get("running") is True, str(out))
            kinds = [c[0] for c in w.trace]
            check("the pause is ANNOUNCED before the first unload",
                  "announce" in kinds and "unload" in kinds
                  and kinds.index("announce") < kinds.index("unload"), str(w.trace))
            check("... and before the three-card server is even started",
                  kinds.index("announce") < kinds.index("server_start"), str(w.trace))
            check("... and the announcement says the lane is pausing",
                  published and published[0][1].get("state") == "pausing", str(published))
            check("... and it carries the card's own words, lane by lane",
                  published and all(lane.model in published[0][1]["words"] for lane in B.LANES),
                  str(published))
    finally:
        shutil.rmtree(cfg, ignore_errors=True)


def t_the_pause_really_happens_before_the_load():
    cfg = tempfile.mkdtemp(prefix="big-coder-cfg-")
    try:
        _fresh_switch(cfg)
        w = World()
        with Wired(w, cfg):
            _turn_on(cfg)
            code, out = B.start(by="test", gate_check=lambda *a, **k: Verdict(True))
            order = [c[0] for c in w.trace]
            check("the everyday lane is unloaded before the model is loaded",
                  order.count("unload") == len(B.LANES) and order.index("load") > max(
                      i for i, k in enumerate(order) if k == "unload"), str(w.trace))
            check("every step was proved from /api/ps, and the proof is in the answer",
                  len(out.get("paused", [])) == len(B.LANES)
                  and len(out.get("proof", [])) == 1, str(out))
            check("the model is loaded at the measured context, naming it",
                  any(c[0] == "load" and c[2] == B.MODEL and c[3] == B.NUM_CTX for c in w.trace),
                  str(w.trace))
    finally:
        shutil.rmtree(cfg, ignore_errors=True)


def t_the_model_is_never_resident_beside_a_lane():
    """THE check. Every fake call takes a snapshot; no snapshot may hold the
    coder and a lane model at the same time."""
    cfg = tempfile.mkdtemp(prefix="big-coder-cfg-")
    try:
        _fresh_switch(cfg)
        w = World()
        with Wired(w, cfg):
            _turn_on(cfg)
            B.start(by="test", gate_check=lambda *a, **k: Verdict(True))
            together = [(what, lanes) for what, code, lanes in w.snapshots if code and lanes]
            check("at NO point are the model and a lane model loaded together",
                  not together, str(together))
            check("the snapshots cover the whole start (a run that recorded nothing "
                  "would pass the check above for the wrong reason)",
                  len(w.snapshots) >= 3
                  and any("unload" in what for what, _c, _l in w.snapshots)
                  and any("load" in what for what, _c, _l in w.snapshots),
                  str(w.snapshots))
            check("after the start, the model is loaded and the everyday lane is not",
                  B.MODEL in w.ports[11450] and not w.ports[11436])
    finally:
        shutil.rmtree(cfg, ignore_errors=True)


def t_a_lane_that_will_not_pause_stops_the_whole_start():
    """If the everyday lane will not unload, the mode must load NOTHING - it
    never runs beside a lane - and must put back what it did take."""
    cfg = tempfile.mkdtemp(prefix="big-coder-cfg-")
    try:
        _fresh_switch(cfg)
        w = World()
        w.unload_refuses = {11436}
        with Wired(w, cfg):
            _turn_on(cfg)
            code, out = B.start(by="test", gate_check=lambda *a, **k: Verdict(True))
            check("the start is refused (409), with the lane named",
                  code == 409 and LANE_11436.model in out.get("error", ""), str(out))
            check("NOTHING was loaded", not any(c[0] == "load" and c[2] == B.MODEL
                                                for c in w.trace), str(w.trace))
            check("the everyday lane is loaded back, so the PC is left as it was",
                  any(c[0] == "load" and c[2] == LANE_11436.model for c in w.trace),
                  str(w.trace))
            check("the everyday lane is resident again", bool(w.ports[11436]))
            check("the model is nowhere", not w.ports.get(11450))
    finally:
        shutil.rmtree(cfg, ignore_errors=True)


def t_a_load_that_spills_is_undone_and_the_lane_comes_back():
    """The measured promise is ZERO spill for this mode. If this machine cannot
    give it all three cards, the mode says so and leaves nothing behind."""
    cfg = tempfile.mkdtemp(prefix="big-coder-cfg-")
    try:
        _fresh_switch(cfg)
        w = World()
        w.spill_bytes = 200_000_000
        with Wired(w, cfg):
            _turn_on(cfg)
            code, out = B.start(by="test", gate_check=lambda *a, **k: Verdict(True))
            check("a spilled load is refused (503) and says why",
                  code == 503 and "spill" in out.get("error", ""), str(out))
            check("the model is unloaded again", not w.ports[11450])
            check("the everyday lane is back", bool(w.ports[11436]))
            check("and the answer carries the restored lane's proof",
                  len(out.get("restored", [])) == len(B.LANES), str(out))
    finally:
        shutil.rmtree(cfg, ignore_errors=True)


def t_a_load_at_the_wrong_context_is_undone():
    cfg = tempfile.mkdtemp(prefix="big-coder-cfg-")
    try:
        _fresh_switch(cfg)
        w = World()
        w.load_ctx_override = {11450: 8192}
        with Wired(w, cfg):
            _turn_on(cfg)
            code, out = B.start(by="test", gate_check=lambda *a, **k: Verdict(True))
            check("the wrong context is refused (503), with both numbers in the reason",
                  code == 503 and "8192" in out.get("error", "")
                  and str(B.NUM_CTX) in out.get("error", ""), str(out))
            check("nothing is left loaded", not w.ports[11450])
            check("the everyday lane is back", bool(w.ports[11436]))
    finally:
        shutil.rmtree(cfg, ignore_errors=True)


def t_the_measured_allowance_is_one_window_and_not_a_general_rule():
    """`load_coder` refuses ANY spill when no allowance is given - the rule
    every other caller gets - and accepts at most the ONE measured number the
    pooled lane passes for its own window. Above that, or when the server does
    not say how much spilled, it still refuses and unloads, and the reason
    names both the actual spill and the allowance."""
    cfg = tempfile.mkdtemp(prefix="big-coder-cfg-")
    try:
        _fresh_switch(cfg)
        w = World()
        with Wired(w, cfg):
            w.spill_bytes = 1
            out = B.load_coder(port=11450, num_ctx=32768)
            check("no allowance: even 1 byte of spill is refused",
                  out["ok"] is False and "spill" in out["why"], str(out))
            check("... and the model is unloaded again",
                  not w.ports.get(11450), str(w.ports))

            w.spill_bytes = 0
            out = B.load_coder(port=11450, num_ctx=32768)
            check("no allowance: a zero-spill load at the pooled rung still loads",
                  out["ok"] is True, str(out))

            allowance = 352 * 1024 * 1024
            w.spill_bytes = allowance
            out = B.load_coder(port=11450, num_ctx=32768, allow_spill=allowance)
            check("an allowance accepts spill up to the allowance itself",
                  out["ok"] is True, str(out))

            # 2026-12-08: a measured allowance has room (`spill_ceiling`), so a
            # load a few bytes over it is the measured load; "over" means past
            # that room.
            w.spill_bytes = allowance + 1
            out = B.load_coder(port=11450, num_ctx=32768, allow_spill=allowance)
            check("one byte over a MEASURED allowance is inside its room and loads",
                  out["ok"] is True, str(out))
            w.spill_bytes = B.spill_ceiling(allowance) + 1
            out = B.load_coder(port=11450, num_ctx=32768, allow_spill=allowance)
            why = str(out.get("why") or "")
            check("one byte over the allowance is refused, not accepted",
                  out["ok"] is False, str(out))
            check("... and the reason names the actual spill AND the allowance, "
                  "so it cannot read as the old message",
                  str(B.spill_ceiling(allowance) + 1) in why and str(allowance) in why, why)
            check("... and the model is unloaded again",
                  not w.ports.get(11450), str(w.ports))

            w.spill_bytes = 10_000_000
            w.spill_unreadable = True
            out = B.load_coder(port=11450, num_ctx=32768, allow_spill=allowance)
            check("an unreadable spill is refused even WITH an allowance - an "
                  "allowance can never be taken to mean 'spill is fine'",
                  out["ok"] is False and "allowance" in out["why"], str(out))

            # The allowance is ONE number for ONE window, not a new default.
            import inspect
            check("the default is NO allowance, so every other caller keeps the "
                  "zero-spill rule",
                  inspect.signature(B.load_coder).parameters["allow_spill"].default
                  is None, inspect.signature(B.load_coder))
            check("the big-coder mode's own start() cannot pass an allowance at all",
                  "allow_spill" not in inspect.signature(B.start).parameters,
                  inspect.signature(B.start))
    finally:
        shutil.rmtree(cfg, ignore_errors=True)


def t_stop_puts_the_everyday_lane_back_exactly():
    """The owner's own row, proved from /api/ps: right model, right context,
    spill within the measured allowance - and it goes through /api/ps the
    module really reads, not a summary of it."""
    cfg = tempfile.mkdtemp(prefix="big-coder-cfg-")
    try:
        _fresh_switch(cfg)
        w = World()
        with Wired(w, cfg):
            _turn_on(cfg)
            code, out = B.start(by="test", gate_check=lambda *a, **k: Verdict(True))
            check("it is running after the start", code == 200 and B.running() is True)
            code, out = B.stop(by="test")
            check("stop reports success", code == 200 and out["ok"] is True, str(out))
            check("the model is gone from /api/ps", B.MODEL not in (w.ports[11450] or {}))
            check("the three-card server this mode started is stopped", w.ports[11450] is None)
            for lane in (LANE_11436,):
                row = w.ports[lane.port].get(lane.model)
                check(f"port {lane.port} has {lane.model} back at {lane.ctx}",
                      row is not None and int(row["context_length"]) == lane.ctx, str(row))
                check("... and its spill is within the lane's measured allowance",
                      row is not None and 0 <= row["size"] - row["size_vram"]
                      <= lane.spill_allowance, str(row))
            check("the answer says the everyday model is back, with its row",
                  LANE_11436.model in out["message"]
                  and len(out["restored"]) == len(B.LANES), str(out))
            check("running() is now false - and it is read from /api/ps",
                  B.running() is False)
    finally:
        shutil.rmtree(cfg, ignore_errors=True)


def t_a_lane_that_does_not_come_back_is_reported():
    """The failure the feature must never hide: a lane that comes back at the
    wrong context, or with spill, is a 503 naming it."""
    cases = (
        ("wrong context", {"load_ctx_override": {11436: 2048}}, "2048"),
        ("spill over the measured allowance",
         {"lane_spill": {11436: LANE_11436.spill_allowance + 500_000_000}}, "spill"),
    )
    for why, setting, expect in cases:
        cfg = tempfile.mkdtemp(prefix="big-coder-cfg-")
        try:
            _fresh_switch(cfg)
            w = World()
            with Wired(w, cfg):
                _turn_on(cfg)
                B.start(by="test", gate_check=lambda *a, **k: Verdict(True))
                check(f"(setup) the mode is running before the {why} case",
                      B.running() is True)
                for k, v in setting.items():
                    setattr(w, k, v)
                code, out = B.stop(by="test")
                check(f"a lane coming back with {why} is a 503, not a success",
                      code == 503 and out["ok"] is False, str(out))
                check(f"... and the reason names it ({why})",
                      expect in out.get("error", ""), str(out))
                check(f"... and the lane it belongs to is named too ({why})",
                      LANE_11436.model in out.get("error", ""), str(out))
        finally:
            shutil.rmtree(cfg, ignore_errors=True)


def t_status_changes_nothing():
    cfg = tempfile.mkdtemp(prefix="big-coder-cfg-")
    try:
        _fresh_switch(cfg)
        w = World()
        with Wired(w, cfg):
            _turn_on(cfg)
            before = Path(cfg, B.SWITCH_FILE).read_bytes()
            code, out = B.handle_get()
            check("GET /api/big-coder answers 200", code == 200)
            check("it reports the switch, the model and the context",
                  out["on"] is True and out["model"] == B.MODEL and out["num_ctx"] == B.NUM_CTX)
            check("it reports the everyday lane and its live state",
                  len(out["lanes"]) == len(B.LANES)
                  and out["lanes"][0]["loaded"] == [LANE_11436.model], str(out["lanes"]))
            check("it says what a start would do, in order",
                  len(out["what_a_start_would_do"]) == len(B.LANES) + 1,
                  str(out["what_a_start_would_do"]))
            check("it loaded nothing and unloaded nothing", w.trace == [], str(w.trace))
            check("... and did not rewrite the switch",
                  Path(cfg, B.SWITCH_FILE).read_bytes() == before)
    finally:
        shutil.rmtree(cfg, ignore_errors=True)


def t_the_one_post_answers_and_refuses_what_it_should():
    cfg = tempfile.mkdtemp(prefix="big-coder-cfg-")
    try:
        _fresh_switch(cfg)
        w = World()
        with Wired(w, cfg):
            code, out = B.handle_post("not a dict")
            check("a body that is not a JSON object is a 400", code == 400, str(out))
            code, out = B.handle_post({"nonsense": 1})
            check("a body naming neither `on` nor an action is a 400", code == 400, str(out))
            code, out = B.handle_post({"action": "start"}, by="test")
            check("start while off is the same refusal the route gives (409)",
                  code == 409 and out["ok"] is False, str(out))
            saved_gate = B._gate
            B._gate = lambda *a, **k: Verdict(True)
            try:
                code, out = B.handle_post({"on": True}, by="test")
            finally:
                B._gate = saved_gate
            check("`on` turns the switch on through the gate", code == 200
                  and out["changed"] is True and B.enabled() is True, str(out))
            code, out = B.handle_post({"action": "stop"}, by="test")
            check("stop while it is not running is a plain no-op, not an error",
                  code == 200 and out["changed"] is False, str(out))
    finally:
        shutil.rmtree(cfg, ignore_errors=True)


# --------------------------------------------------------------------------
#   The delivery half: the patch, both lists, the base, ASCII
# --------------------------------------------------------------------------


def t_the_patch_applies_to_the_published_base():
    """The one thing a route patch must do: apply to the file the base folder
    carries, and leave a file that parses."""
    patch = HERE / "big-coder.patch"
    base = REPO / "jarvis-backend" / "jarvis_hud.py"
    if not patch.is_file():
        check("the patch is in backend/", False, str(patch))
        return
    if not base.is_file():
        skip("jarvis-backend/jarvis_hud.py is not in this checkout")
        return
    text = patch.read_text(encoding="utf-8")
    check("the patch targets jarvis_hud.py only", "--- a/jarvis_hud.py" in text
          and "--- a/" not in text.split("\n", 1)[1], text[:80])
    check("it adds BOTH routes (the read and the write)", text.count("/api/big-coder") == 2)
    added = "\n".join(line for line in text.splitlines() if line.startswith("+"))
    check("both blocks check origin and token, like every other route",
          added.count("_origin_ok(self)") == 2 and added.count("_token_ok(self)") == 2,
          f"origin={added.count('_origin_ok(self)')} token={added.count('_token_ok(self)')}")
    tmp = Path(tempfile.mkdtemp(prefix="big-coder-patch-"))
    try:
        shutil.copy2(base, tmp / "jarvis_hud.py")
        r = subprocess.run(["git", "apply", "-p1", str(patch)], cwd=str(tmp),
                           capture_output=True, text=True)
        if r.returncode != 0 and "not a git repository" in (r.stderr or ""):
            r = subprocess.run(["git", "apply", "-p1", "--unsafe-paths", str(patch)],
                               cwd=str(tmp), capture_output=True, text=True)
        check("git apply takes it against the published base", r.returncode == 0,
              (r.stderr or "").strip()[-300:])
        if r.returncode == 0:
            got = (tmp / "jarvis_hud.py").read_text(encoding="utf-8")
            check("... and the applied file carries the read route",
                  'if path == "/api/big-coder":' in got)
            check("... and the write route", 'if route == "/api/big-coder":' in got)
            check("... and it still parses as Python",
                  _parses(got))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _parses(text):
    import ast
    try:
        ast.parse(text)
        return True
    except SyntaxError:
        return False


def t_the_delivery_lists_carry_it():
    ps1 = REPO / "scripts" / "apply-patches.ps1"
    if not ps1.is_file():
        skip("scripts/apply-patches.ps1 is not in this checkout")
        return
    text = ps1.read_text(encoding="utf-8")
    order = re.findall(r"^\s*'([a-z0-9-]+\.patch)'", text, re.M)
    check("apply-patches.ps1 lists big-coder.patch", "big-coder.patch" in order)
    if "big-coder.patch" in order and "plugin-loader.patch" in order:
        check("... before plugin-loader.patch, which must stay last",
              order.index("big-coder.patch") < order.index("plugin-loader.patch"))
    check("... and lists jarvis_big_coder.py as shipped", "jarvis_big_coder.py" in text)
    check("apply-patches.ps1 is still pure ASCII",
          all(ord(c) < 128 for c in text),
          "a non-ASCII byte crept in - PowerShell 5.1 reads this by the code page")
    where = HERE / "_where.py"
    check("backend/_where.py lists it too", "jarvis_big_coder.py" in where.read_text(encoding="utf-8"))
    both = REPO / "jarvis-backend" / "jarvis_big_coder.py"
    check("the published base carries the same module, byte for byte",
          both.is_file() and both.read_bytes() == (HERE / "jarvis_big_coder.py").read_bytes(),
          str(both))


def t_the_patch_order_allow_lists_carry_it():
    """Each suite that pins the patch order must be told that this patch may
    come after its own - that is the trap that bit #248. There are FIVE, not
    four: test_gate_touches.py is the one that says plugin-loader.patch must
    stay last of all, and it has its own shortlist.

    This names THIS patch, which is no longer the newest one. The check below
    it asks the same question of whatever is newest, read from
    `_stack.order()` - so the trap this one was written for is caught for the
    next patch too, rather than once per release."""
    for name in ("test_devices.py", "test_referee.py", "test_gate_risk_rows.py",
                 "test_screen_attach.py", "test_gate_touches.py"):
        p = HERE / name
        if not p.is_file():
            skip(f"{name} is not in this checkout")
            continue
        text = p.read_text(encoding="utf-8")
        check(f"{name} allows big-coder.patch after its own", '"big-coder.patch"' in text
              or "'big-coder.patch'" in text)


def t_the_patch_order_allow_lists_carry_the_newest_patch_too():
    """The same trap, one release later: a patch appended after every other
    core patch must be named in all five order-pinning suites' allow-lists, or
    each of them goes red - which is exactly how #450's `backend` job failed on
    2026-10-15, with `initiative-payload.patch` (the phone's `checks` count on
    /api/initiative) missing from all five.

    Naming the FOUR FILES rather than "every file in backend" is on purpose.
    Four suites pin the newest core patch, read from `_stack.order()` rather
    than from a hand-written list - so the day another patch is appended last
    this check fails and says which files need the new name. `test_uncensored_optins.py`
    reads POSITION, not the newest entry, and says in its own words that
    asserting adjacency would assert a fact about the list's shape that nothing
    depends on; it is checked from the other side there, so it is not named here."""
    try:
        import _stack
        order = _stack.order()
    except Exception as exc:  # a checkout without backend/_stack.py
        skip(f"_stack.order() could not be read here: {exc}")
        return
    if not order or order[-1] != "plugin-loader.patch":
        skip("plugin-loader.patch is not last here, so the newest core patch "
             "cannot be worked out from the list")
        return
    newest = Path(order[-2]).name
    for name in ("test_devices.py", "test_referee.py", "test_gate_risk_rows.py",
                 "test_screen_attach.py", "test_gate_touches.py"):
        p = HERE / name
        if not p.is_file():
            skip(f"{name} is not in this checkout")
            continue
        text = p.read_text(encoding="utf-8")
        check(f"{name} allows {newest} (the last core patch) after its own",
              f'"{newest}"' in text or f"'{newest}'" in text)


def t_the_both_cards_server_is_the_one_this_mode_owns():
    """The server this mode starts must be a DIFFERENT process on a DIFFERENT
    port from the everyday lane, with CUDA_VISIBLE_DEVICES removed,
    OLLAMA_VULKAN=0 and OLLAMA_SCHED_SPREAD=1 - the three settings that make
    the load really use every card (measured 2026-11-07: without the spread
    flag Ollama fills only as many cards as it needs, and the third card sat
    empty)."""
    check("the mode's port is not the everyday lane's",
          B.BIG_PORT not in [lane.port for lane in B.LANES], str(B.BIG_PORT))
    env = B._child_env(B.BIG_PORT)
    check("CUDA_VISIBLE_DEVICES is REMOVED, so Ollama sees every card",
          "CUDA_VISIBLE_DEVICES" not in env)
    check("OLLAMA_VULKAN=0 is set, so CUDA is really used", env.get("OLLAMA_VULKAN") == "0")
    check("OLLAMA_SCHED_SPREAD=1 is set, so the third card is really filled",
          env.get("OLLAMA_SCHED_SPREAD") == "1")
    check("the KV cache format is the measured one, q8_0 (the lanes use it too)",
          env.get("OLLAMA_KV_CACHE_TYPE") == "q8_0", env.get("OLLAMA_KV_CACHE_TYPE"))
    check("it listens on loopback only", env.get("OLLAMA_HOST") == f"127.0.0.1:{B.BIG_PORT}")
    check("and it may never reach the cloud", env.get("OLLAMA_NO_CLOUD") == "1")


def t_a_direct_server_start_pauses_the_lanes_first():
    """2026-11-08 live defect: a `server_start()` that bypassed the apply path
    left a redundant copy of the 30B on the everyday lane (74% GPU / 26% CPU)
    beside the pooled copy. The pause is part of STARTING now."""
    real = (B.pause_lanes, B.ps, B.subprocess.Popen, B.time.sleep)
    calls, popped = [], []
    state = {"ps": 0}

    class FakeProc:
        returncode = None

        def poll(self):
            return None

    def fake_ps(url):
        state["ps"] += 1
        # first ask: no server yet; second: the child answers on /api/ps
        return None if state["ps"] == 1 else []

    def fake_pause(*, url_for=B._url):
        calls.append("pause")
        return {"ok": True, "why": "", "proof": ["the lane proved gone"]}

    def fake_popen(argv, **kw):
        popped.append((list(argv), dict(kw)))
        return FakeProc()

    try:
        B.pause_lanes = fake_pause
        B.ps = fake_ps
        B.subprocess.Popen = fake_popen
        B.time.sleep = lambda _s: None
        got = B.server_start()
    finally:
        (B.pause_lanes, B.ps, B.subprocess.Popen, B.time.sleep) = real
    check("a direct server_start pauses the everyday lane BEFORE it starts",
          got.get("ok") is True and calls == ["pause"] and len(popped) == 1,
          (got, calls, popped))
    check("... and its own answer says what it paused",
          (got.get("paused") or {}).get("ok") is True, got)
    check("... the child is still the three-card one (no card pin)",
          popped and "CUDA_VISIBLE_DEVICES" not in popped[0][1].get("env", {})
          and popped[0][1].get("env", {}).get("OLLAMA_SCHED_SPREAD") == "1",
          popped[0][1].get("env", {}) if popped else None)


def t_a_start_that_cannot_pause_starts_nothing():
    real = (B.pause_lanes, B.ps, B.subprocess.Popen)
    started = []

    def refuse(*, url_for=B._url):
        return {"ok": False, "why": f"{LANE_11436.model} on port 11436 is still resident"}

    def never_start(*a, **k):
        started.append(a)
        raise AssertionError("the three-card server was started beside a lane")

    try:
        B.pause_lanes = refuse
        B.ps = lambda url: None
        B.subprocess.Popen = never_start
        got = B.server_start()
    finally:
        (B.pause_lanes, B.ps, B.subprocess.Popen) = real
    check("a start that cannot pause the lane starts NOTHING",
          got.get("ok") is False and not started
          and "would not pause" in got.get("why", ""), got)


def t_a_model_that_needs_a_moment_to_leave_memory_is_waited_out():
    """2026-11-28, from the owner's own phone, on his Brain screen: "the pooled
    lane did not start: Jarvis did not pause every model it must ... still
    loaded - qwen3.5:9b on port 11436". The unload HAD been asked for and the
    model was on its way out - three reads of /api/ps still listed it and the
    fourth did not. That is a pause, and refusing it rolled the whole switch
    back."""
    real = (B.ps, B.unload, B.time.sleep)
    calls = {"reads": 0}
    unloaded = []

    def fake_ps(url):
        calls["reads"] += 1
        # three reads still carry the model; the fourth is empty
        return ([{"name": LANE_11436.model, "size": 6_000_000_000,
                  "size_vram": 6_000_000_000}]
                if calls["reads"] <= 3 else [])

    def fake_unload(url, model):
        unloaded.append((url, model))
        return True

    try:
        B.ps = fake_ps
        B.unload = fake_unload
        B.time.sleep = lambda _s: None
        got = B.pause_lanes()
    finally:
        (B.ps, B.unload, B.time.sleep) = real
    check("a lane that lists its model for three reads and is empty on the "
          "fourth is a PAUSE, not a refusal",
          got.get("ok") is True and not got.get("still")
          and unloaded == [(B._url(LANE_11436.port), LANE_11436.model)], got)
    check("... and its proof says when the model left, so a slow pause is visible",
          any("left /api/ps after 1.0 s" in str(p)
              for p in got.get("proof") or []), got.get("proof"))


def t_a_lane_that_never_clears_is_refused_with_the_window_it_waited():
    """The other half of the same live answer: when the lane really will not
    clear, the refusal must name how long it waited instead of reading like the
    pause was never attempted."""
    real = (B.ps, B.unload, B.time.sleep)
    calls = {"reads": 0, "sleeps": 0}

    def never(url):
        calls["reads"] += 1
        return [{"name": LANE_11436.model, "size": 1, "size_vram": 1}]

    def count_sleep(_s):
        calls["sleeps"] += 1

    try:
        B.ps = never
        B.unload = lambda url, model: True
        B.time.sleep = count_sleep
        got = B.pause_lanes()
    finally:
        (B.ps, B.unload, B.time.sleep) = real
    still = " ".join(str(s) for s in got.get("still") or [])
    check("a lane still loaded after the whole window is refused, and the answer "
          "names how long it waited",
          got.get("ok") is False and "still loaded after 15.0 s" in still
          and "did not pause every model" in got.get("why", ""), got)
    check("... the window really is the pause's own 15 s at a 500 ms poll",
          calls["sleeps"] == 30 and calls["reads"] == 32, calls)


def t_a_lane_that_stops_answering_is_never_called_paused():
    """`ps` returns None when the server did not answer, and that is not "nothing
    is loaded" - so a lane that goes quiet after the unload is NOT proved
    paused."""
    real = (B.ps, B.unload, B.time.sleep)
    reads = {"n": 0}

    def flaky(url):
        reads["n"] += 1
        if reads["n"] == 1:
            return [{"name": LANE_11436.model, "size": 1, "size_vram": 1}]
        return None

    try:
        B.ps = flaky
        B.unload = lambda url, model: True
        B.time.sleep = lambda _s: None
        got = B.pause_lanes()
    finally:
        (B.ps, B.unload, B.time.sleep) = real
    still = " ".join(str(s) for s in got.get("still") or [])
    check("a lane that stops answering after the unload is NOT counted paused",
          got.get("ok") is False and "stopped answering" in still, got)


def t_the_card_count_is_read_and_said_plainly():
    """2026-11-07: three cards ARE the measured minimum now.

    Measuring the 32,768-token window on all three cards gave 84.9 tok/s and a
    10.9 s cold load at zero spill; the same window on two cards gave 60.6
    tok/s and a 69.6 s load, and one card cannot carry it. So the sentences
    name three cards, a PC with fewer is refused in words, and a PC the code
    cannot read keeps the measured three-card words rather than inventing a
    count."""
    three_words = B.cards_words(None)
    check("unreadable hardware keeps the measured three-card words, exactly",
          three_words.startswith("It needs ALL THREE graphics cards,"), three_words)
    check("on today's three cards the sentence is the same too",
          B.cards_words([object(), object(), object()]) == three_words)
    one = B.cards_words([object()])
    check("one card: said plainly, and no claim it can run",
          "this PC has 1" in one and "at least three" in one, one)
    four = B.cards_words([object()] * 4)
    check("more than three cards: spread across all of them",
          "this PC has 4" in four and "split across all of them" in four, four)
    check("no extra-card sentence now the third card is measured",
          B.cards_note(None) == "" and B.cards_note([object()] * 4) == "")
    with mock.patch.object(B, "cards_in_pc", return_value=None):
        off = B.card_text_off()
    check("the switch's words say all three cards when the PC cannot be read",
          "all three graphics cards" in off, off)
    for n in (1, 4):
        with mock.patch.object(B, "cards_in_pc", return_value=[object()] * n):
            start, off = B.card_text_start(), B.card_text_off()
        check(f"{n} card(s): the start text says the real count",
              f"this PC has {n}" in start, start)
        check(f"{n} card(s): the switch text says the real count",
              f"this PC has {n}" in off, off)
    with mock.patch.object(B, "cards_in_pc", return_value=[object()] * 3):
        start = B.card_text_start()
    check("three cards: the measured token setting is named",
          f"{B.NUM_CTX:,} tokens" in start, start)


def main() -> int:
    for fn in (t_the_switch_is_off_by_default, t_the_card_names_the_everyday_lane,
               t_turning_it_on_is_one_card_and_off_is_immediate,
               t_a_start_while_it_is_off_touches_nothing,
               t_a_start_refuses_while_a_task_is_running,
               t_the_pause_is_announced_before_anything_is_touched,
               t_the_pause_really_happens_before_the_load,
               t_the_model_is_never_resident_beside_a_lane,
               t_a_lane_that_will_not_pause_stops_the_whole_start,
               t_a_load_that_spills_is_undone_and_the_lane_comes_back,
               t_a_load_at_the_wrong_context_is_undone,
               t_the_measured_allowance_is_one_window_and_not_a_general_rule,
               t_stop_puts_the_everyday_lane_back_exactly,
               t_a_lane_that_does_not_come_back_is_reported,
               t_status_changes_nothing,
               t_the_one_post_answers_and_refuses_what_it_should,
               t_the_patch_applies_to_the_published_base,
               t_the_delivery_lists_carry_it,
               t_the_patch_order_allow_lists_carry_it,
               t_the_patch_order_allow_lists_carry_the_newest_patch_too,
               t_the_card_count_is_read_and_said_plainly,
               t_a_direct_server_start_pauses_the_lanes_first,
               t_a_start_that_cannot_pause_starts_nothing,
               t_a_model_that_needs_a_moment_to_leave_memory_is_waited_out,
               t_a_lane_that_never_clears_is_refused_with_the_window_it_waited,
               t_a_lane_that_stops_answering_is_never_called_paused,
               t_the_both_cards_server_is_the_one_this_mode_owns):
        fn()
    print()
    if FAILED:
        print(f"{len(FAILED)} FAILED, {len(PASSED)} passed, {len(SKIPPED)} skipped")
        for name in FAILED:
            print(f"  - {name}")
        return 1
    print(f"all {len(PASSED)} checks passed, {len(SKIPPED)} skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
