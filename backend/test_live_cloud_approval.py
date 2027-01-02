"""The Live cloud approval fix and the "what is still needed" words (PR after
#2319).

    python3 backend/test_live_cloud_approval.py

Hermetic: a scratch settings folder; no socket, no model, no key.
"""
from __future__ import annotations

import ast
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRATCH = Path(tempfile.mkdtemp(prefix="jarvis-live-cloud-approval-"))
for k in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[k] = str(SCRATCH)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))

import jarvis_live_cloud as LC  # noqa: E402
import jarvis_private_chat as PC  # noqa: E402
import jarvis_presets as P  # noqa: E402
import jarvis_router as R  # noqa: E402

FAILED, PASSED = [], []
EASY = "What is the capital of Japan?"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def settings(**rows):
    for f in (LC.SETTINGS_FILE, LC.SESSIONS_FILE, LC.USED_UP_FILE, "escalate-cloud.json"):
        (SCRATCH / f).unlink(missing_ok=True)
    doc = dict(LC.DEFAULTS)
    doc.update(rows)
    (SCRATCH / LC.SETTINGS_FILE).write_text(json.dumps(doc), encoding="utf-8")


def switch_on():
    (SCRATCH / "escalate-cloud.json").write_text('{"on": true}', encoding="utf-8")


def live(text=EASY, convo="c-1"):
    PC.is_private({"messages": [{"role": "user", "content": text, "live": True,
                                 "provenance": "voice"}], "conversation_id": convo})


def choose(text=EASY, **kw):
    return R.choose(text, local_model="qwen3.5:9b", lanes=P.cloud_lanes(), **kw)


HAS_KEY = lambda pid: True                                      # noqa: E731
NO_KEY = lambda pid: False                                      # noqa: E731
NO_LIMIT = lambda pid, co: f"no monthly money limit is set for {co}"   # noqa: E731
FINE = lambda pid, co: ""                                       # noqa: E731
LC._key_saved = HAS_KEY
LC._money_why = FINE


def test_every_send_asks_as_shipped():
    """Batch 2 (2027-01-02): a tap every time, whatever an older file says."""
    for rule in ("standing", "once_per_session"):
        for tools in ("on_pc", "cloud_asks"):
            settings(brain="free", approval=rule, tools=tools)
            switch_on()
            text = EASY if tools == "on_pc" else "search the web for news"
            live(text)
            d = choose(text)
            check(f"0. {rule}, {tools}: still a tap", d.gate == "offer"
                  and d.lane != LC.LIVE_LANE and not LC.cloud_tools_turn(), vars(d))
            live(text)
            choose(text, owner_said_yes=True)
            live(text)
            d = choose(text)
            check(f"0. {rule}, {tools}: ...and again for the next question",
                  d.gate == "offer", vars(d))
        check(f"0. {rule} reads as a tap every time", LC.setting("approval") == "each_time")
        check(f"0. {rule}: a plan asks",
              LC.plan_turn(EASY, session="c-1", settings={"brain": "free", "approval": rule}
                           )["needs_card"] is True)
        check(f"0. {rule}: no session yes", LC.grant_session("c-1")[0] == 409
              and not LC.session_yes("c-1"))
        code, out = LC.set_option("approval", rule, gate_check=lambda *a, **k: True)
        check(f"0. {rule} cannot be chosen, and says why",
              code == 409 and "every" in out.get("error", "").lower(), out)
    row = next(r for r in LC.state()["settings"] if r["id"] == "approval")
    check("0. the apps are offered one choice", [c["id"] for c in row["choices"]] == ["each_time"],
          row["choices"])


def test_offer_has_a_button():
    for tools, text in (("on_pc", EASY), ("cloud_asks", "search the web for news")):
        settings(brain="free", approval="each_time", tools=tools)
        switch_on()
        live(text)
        d = choose(text)
        check(f"1. {tools}: a Live offer is shown whatever the PC answered",
              d.gate == "offer" and d.as_dict().get("show_words") is True, vars(d))


def test_session_yes_ends_with_the_session():
    # The once-per-session machinery, kept for the one cloud switch (batch 9).
    LC.EVERY_SEND_ASKS = False
    settings(brain="free", approval="once_per_session")
    live()
    choose()
    choose(owner_said_yes=True)
    check("2. one tap per session: the yes is remembered", choose().lane == LC.LIVE_LANE)
    LC.end_all_sessions()
    check("2. ... and forgotten when Live ends or starts again", choose().gate == "offer")
    import jarvis_live
    LC.grant_session("c-1")
    jarvis_live._forget_cloud_yes()
    check("2. jarvis_live's hook forgets it", not LC.session_yes("c-1"))
    tree = ast.parse((HERE / "jarvis_live.py").read_text(encoding="utf-8"))
    calls = [sum(isinstance(c, ast.Call) and getattr(c.func, "id", "") == "_forget_cloud_yes"
                 for c in ast.walk(f))
             for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)]
    check("2. ... from both the start and the end of a session",
          sorted(n for n in calls if n) == [1, 1], str(calls))
    LC.EVERY_SEND_ASKS = True


def test_money_limit():
    rows = dict(LC.DEFAULTS, brain="free")
    services = LC.free_services(key_saved=HAS_KEY, money_why=NO_LIMIT)
    check("3. a key without a money limit is not ready", not any(r["ready"] for r in services))
    said = " ".join(w for _a, w in LC.missing(rows, key_saved=HAS_KEY, money_why=NO_LIMIT))
    check("3. ... and the words name the limit and where to set it",
          "monthly money limit" in said and "Chatbot API keys" in said, said)
    said = " ".join(w for _a, w in LC.missing(rows, key_saved=NO_KEY, money_why=FINE))
    check("3. no key: says key AND limit", "key AND a monthly money limit" in said, said)
    check("3. nothing to say when it is ready",
          LC.missing(rows, key_saved=HAS_KEY, money_why=FINE) == [])
    check("3. nothing to say with everything off",
          LC.missing(dict(LC.DEFAULTS), key_saved=NO_KEY) == [])


def test_standing_switch():
    settings(brain="free", approval="each_time", tools="cloud_asks")
    said = LC.state()["wired_words"]
    check("4. the settings text says the standing switch is needed",
          "Escalate to the cloud when the work is too complex" in said, said)
    code, out = LC.set_option("tools", "cloud_asks")
    check("4. ... and so does the chat answer", code == 200
          and "Escalate to the cloud" in out["said"], out.get("said"))
    live("search the web for news")
    d = choose("search the web for news")
    check("4. switch off: no tap is offered that could send nothing",
          d.gate == "live_tools" and "Escalate to the cloud" in d.reason
          and not LC.cloud_tools_turn(), vars(d))
    check("4. ... and nothing was turned on", not (SCRATCH / "escalate-cloud.json").exists())
    switch_on()
    check("4. switch on: the sentence goes",
          "Escalate to the cloud" not in LC.state()["wired_words"])
    settings()
    check("4. everything off: the settings text is as before",
          LC.state()["wired_words"] == LC.WIRED_WORDS)


def test_apps_mark_the_tap():
    root = HERE.parent
    js = (root / "jarvis-desktop/src/main.js").read_text(encoding="utf-8")
    check("5. desktop: the tap is sent as a Live question",
          "live: Boolean(state.lastLive)" in js
          and "if (cloudYes && state.lastLive) state.liveTurn = true;" in js)
    kt = (root / "jarvis-client/app/src/main/java/com/jarvis/client/net/ChatSession.kt"
          ).read_text(encoding="utf-8")
    check("5. phone: the tap is sent as a Live question",
          "lastAskedLive = live" in kt and "live = lastAskedLive," in kt)


if __name__ == "__main__":
    for t in [v for k, v in list(globals().items()) if k.startswith("test_")]:
        t()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)
