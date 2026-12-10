"""test_live_hold.py - Live's two opt-in holds ("hold on", and waiting while
Jarvis thinks). Both OFF by default; both capped.

    python -B backend/test_live_hold.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_live.py", "jarvis_speech.py", "jarvis_framework.py")
import jarvis_live as L  # noqa: E402

FAILED = []
TOTAL = 0


def check(name, ok, detail=""):
    global TOTAL
    TOTAL += 1
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"\n        {detail}"))
    if not ok:
        FAILED.append(name)


class Clock:
    t = 1_800_000_000.0

    def __call__(self):
        return self.t


def engine(clock):
    return L.Live(clock=clock, publish=lambda k, d: None, cards_waiting=lambda: [],
                  windows_locked=lambda: False, voice_ready=lambda d: None,
                  power_mode=lambda: "awake", warm=lambda: None, warm_ready=lambda: True,
                  end_on=lambda: "", run_loop=False)


def with_cfg(cfg, fn):
    real = L._live_cfg
    L._live_cfg = lambda k, d=None: cfg.get(k, d)
    try:
        return fn()
    finally:
        L._live_cfg = real


def main():
    # default: off
    check("hold phrases are not Live phrases by default", with_cfg({}, lambda: L.phrase("hold on")) is None)
    check("...and 'give me five minutes' neither", with_cfg({}, lambda: L.phrase("give me five minutes")) is None)
    on = {"hold_words": "on"}
    check("switched on, 'hold on' is a hold", with_cfg(on, lambda: L.phrase("Okay Atlas, hold on")) == ("hold", L.HOLD_DEFAULT_S))
    check("'give me five minutes' holds 300 s", with_cfg(on, lambda: L.phrase("give me five minutes")) == ("hold", 300))
    check("'give me ten minutes' is capped", with_cfg(on, lambda: L.phrase("give me ten minutes")) == ("hold", L.HOLD_MAX_S))
    check("a sentence containing 'wait' is not a hold", with_cfg(on, lambda: L.phrase("wait for me at six")) is None)
    check("'give me more time' is still extend", with_cfg(on, lambda: L.phrase("give me more time"))[0] == "extend")

    # engine hold
    c = Clock()
    e = engine(c)
    e.start("phone")
    out = e.hold(120)
    check("hold works while on", out["ok"] is True, out)
    for _ in range(119):          # the loop ticks every second
        c.t += 1
        e.tick()
    check("held: still on after 119 s of quiet (limit 90)", e.status()["on"] is True)
    c.t += 100
    e.tick()
    check("hold over: quiet ends it again", e.status()["ended"] == "quiet", e.status().get("ended"))
    check("hold on a Live that is off is refused", e.hold(60)["ok"] is False)
    c2 = Clock()
    e2 = engine(c2)
    e2.start("phone")
    e2.hold(99999)
    check("a hold is capped", e2.hold_until - c2.t <= L.HOLD_MAX_S, e2.hold_until - c2.t)

    # think hold
    def think(cfg):
        c3 = Clock()
        e3 = engine(c3)
        def run():
            e3.start("phone")
            e3.note_owner("phone")
            c3.t += 100
            e3.tick()
            return e3.status()["on"]
        return with_cfg(cfg, run)
    check("think hold off (default): ends 100 s after the question", think({}) is False)
    check("think hold 150: still on at 100 s", think({"think_hold_s": 150}) is True)
    check("think hold is capped", with_cfg({"think_hold_s": 99999}, L.think_hold_seconds) == L.THINK_HOLD_MAX_S)

    # 2026-12-10: the hold length is a setting, and the failure line is a switch.
    check("hold length defaults to 120 s", with_cfg({}, L.hold_default_seconds) == 120)
    check("hold_s 45 changes a bare 'hold on'", with_cfg({"hold_words": "on", "hold_s": 45}, lambda: L.phrase("hold on")) == ("hold", 45))
    check("hold_s is bounded both ways", (with_cfg({"hold_s": 5}, L.hold_default_seconds), with_cfg({"hold_s": 9999}, L.hold_default_seconds)) == (L.HOLD_MIN_S, L.HOLD_MAX_S))
    check("failure line is OFF by default", with_cfg({}, L.fail_line_enabled) is False)
    check("failure line switches on", with_cfg({"say_failures": "on"}, L.fail_line_enabled) is True)
    check("the failure line is fixed words and is in the shared LINES", L.LINES.get("failed") == L.SAY_FAILED and "heard" not in L.SAY_FAILED.lower())
    import jarvis_speech as S
    def fields(cfg):
        real = L.ENGINE.status
        L.ENGINE.status = lambda: {"on": True, "device": "phone", "state": "listening"}
        try:
            return with_cfg(cfg, lambda: S._live_fields("phone"))
        finally:
            L.ENGINE.status = real
    check("a clip's reply carries no failure line while the switch is off", fields({}).get("live_fail_say") == "")
    check("...and carries it once the switch is on", fields({"say_failures": "on"}).get("live_fail_say") == L.SAY_FAILED)

    print(f"\n{TOTAL - len(FAILED)} passed, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)


main()
