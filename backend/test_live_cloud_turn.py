"""Atlas Live's free cloud brain, wired into the Live turn (2026-12-19).

    python3 backend/test_live_cloud_turn.py

PROVES (the owner's picks: a pure cloud brain for Live, approval as a setting,
tools staying on this PC to start, never DeepSeek):
  1. the seam: jarvis_private_chat.is_private(body) remembers whether the
     newest user message is a spoken Live one, and which conversation;
  2. jarvis_presets.cloud_lanes(): Live's own lane, and only it, during a Live
     turn whose brain is not "local"; a typed turn, a Live turn with the brain
     "local" and a private Live turn are exactly what they were;
  3. jarvis_router.choose(): every privacy gate still runs first (private
     words, a secret, a picture, the screen, a file, taint, Lockdown); a
     question that needs Atlas's tools stays here; "a tap every time" offers
     the lane and a yes sends it; "once per Live
     session" asks once and then not again in that conversation; an easy
     question is not held back by the complexity gate or the budget;
  4. jarvis_chatbot_api: Live's lane resolves to the next ready FREE service
     (Groq, then OpenRouter's free models), never the Presets provider and
     never DeepSeek, and it is not held back for having no price;
  5. "the cloud asks, this PC runs" is used by Live turns now, so saving it
     says nothing about later;
  6. the twins are identical.

Hermetic: a scratch settings folder; no socket, no model, no key.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRATCH = Path(tempfile.mkdtemp(prefix="jarvis-live-cloud-turn-"))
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
import jarvis_chatbot_api as API  # noqa: E402

FAILED, PASSED = [], []
EASY = "What is the capital of Japan?"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def settings(**rows):
    for f in (LC.SETTINGS_FILE, LC.SESSIONS_FILE, LC.USED_UP_FILE):
        try:
            (SCRATCH / f).unlink()
        except FileNotFoundError:
            pass
    doc = dict(LC.DEFAULTS)
    doc.update(rows)
    (SCRATCH / LC.SETTINGS_FILE).write_text(json.dumps(doc), encoding="utf-8")
    # Live follows Cloud help's main choice.
    mode = "once_per_chat" if doc.get("approval") == "once_per_session" else "each_time"
    (SCRATCH / "cloud-help.json").write_text(json.dumps({"mode": mode}), encoding="utf-8")


def body(text=EASY, live=True, private=False, convo="c-1"):
    msg = {"role": "user", "content": text}
    if live:
        msg.update(live=True, provenance="voice")
    b = {"messages": [{"role": "user", "content": "earlier"}, {"role": "assistant", "content": "x"}, msg],
         "conversation_id": convo}
    if private:
        b["private"] = True
    return b


# Every free service has a key, so the plan has one to name.
LC._key_saved = lambda pid: True
# ...and a monthly money limit, which a free service needs too.
LC._money_why = lambda pid, company: ""


def choose(text=EASY, **kw):
    return R.choose(text, local_model="qwen3.5:9b", lanes=P.cloud_lanes(), **kw)


def test_seam():
    PC.is_private(body())
    check("1. a spoken Live message is remembered as a Live turn, with its conversation",
          LC.in_live_turn() and LC.turn_session() == "c-1")
    PC.is_private(body(live=False))
    check("1. a typed message is not a Live turn", not LC.in_live_turn() and LC.turn_session() == "")
    PC.is_private({"not": "a chat"})
    check("1. a body with no messages moves nothing", not LC.in_live_turn())


def test_lanes():
    settings(brain="free")
    PC.is_private(body())
    check("2. Live turn, free brain: Live's own lane and only it", P.cloud_lanes() == [LC.LIVE_LANE])
    PC.is_private(body(live=False))
    check("2. a typed turn never gets Live's lane", LC.LIVE_LANE not in P.cloud_lanes())
    settings(brain="local")
    PC.is_private(body())
    check("2. Live turn, brain 'local': not Live's lane", LC.LIVE_LANE not in P.cloud_lanes())
    settings(brain="free")
    PC.is_private(body(private=True))
    check("2. a private Live turn has no cloud lane at all", P.cloud_lanes() == [])


def test_router():
    settings(brain="free", approval="standing")
    PC.is_private(body())
    d = choose()
    check("3. an old 'standing' value only offers: there is no tap-less choice",
          d.lane != LC.LIVE_LANE and d.gate == "offer", vars(d))
    d = choose(owner_said_yes=True)
    check("3. the tap sends it to Live's lane, without memory",
          d.lane == LC.LIVE_LANE and d.gate == "escalate" and not d.inject_memory, vars(d))
    for text, gate in (("What is my password hunter2 for?", None),
                       ("open spotify and play jazz", "live_tools"),
                       ("what's the weather tomorrow", "live_tools")):
        d = choose(text)
        check(f"3. stays here: {text[:30]!r}", d.lane != LC.LIVE_LANE
              and (gate is None or d.gate == gate), vars(d))
    for kw, gate in ((dict(has_image=True), "image"), (dict(has_screen=True), "screen"),
                     (dict(has_file=True), "file"), (dict(conversation_tainted=True), "taint")):
        d = choose(**kw)
        check(f"3. the {gate} gate still runs first", d.lane != LC.LIVE_LANE and d.gate == gate, vars(d))
    settings(brain="free", approval="each_time")
    PC.is_private(body())
    d = choose()
    check("3. a tap every time: offered, not sent", d.lane != LC.LIVE_LANE and d.gate == "offer"
          and getattr(d, "offer", None) == LC.LIVE_LANE, vars(d))
    d = choose(owner_said_yes=True)
    check("3. ... and the tap sends it", d.lane == LC.LIVE_LANE and d.gate == "escalate", vars(d))
    d = choose()
    check("3. ... and the next question asks again", d.gate == "offer", vars(d))
    settings(brain="free", approval="once_per_session")
    PC.is_private(body(convo="s-1"))
    first = choose()
    yes = choose(owner_said_yes=True)
    after = choose()
    PC.is_private(body(convo="s-2"))
    other = choose()
    check("3. once per Live session: asked once, then not again in that conversation",
          first.gate == "offer" and yes.gate == "escalate" and after.lane == LC.LIVE_LANE
          and other.gate == "offer", [first.gate, yes.gate, after.gate, other.gate])


def test_service():
    settings(brain="free")
    pid, model = API.lane_service(LC.LIVE_LANE)
    check("4. Live's lane is Groq's free model first", (pid, model) == ("groq_api", "openai/gpt-oss-20b"))
    LC.note_used_up("groq_api", retry_after=3600)
    pid, model = API.lane_service(LC.LIVE_LANE)
    check("4. then OpenRouter's free models when Groq ran out", (pid, model) == ("openrouter_api", "openrouter/free"))
    check("4. never DeepSeek", all("deepseek" not in r["pid"] for r in LC.FREE_BRAIN))
    real = API._chosen_service
    API._chosen_service = lambda: ("openai_api", "gpt-5-mini")
    try:
        check("4. the Presets provider never replaces Live's free lane",
              API.lane_service(LC.LIVE_LANE)[0] == "openrouter_api")
    finally:
        API._chosen_service = real
    real_ready, real_money = API.ready_for, API.money_check
    API.ready_for = lambda pid: ""
    API.money_check = lambda *a, **k: ("no price", 0)
    try:
        how = API.cloud_lane(LC.LIVE_LANE)
        check("4. Live's free lane is not held back for having no price",
              how is not None and how["pid"] == "openrouter_api", how)
        check("4. ... while a paid lane still is", API.cloud_lane("jarvis-escalate") is None)
    finally:
        API.ready_for, API.money_check = real_ready, real_money
    LC.note_used_up("openrouter_api", retry_after=3600)
    check("4. no free service ready: no service at all", API.lane_service(LC.LIVE_LANE) == ("", ""))
    settings(brain="free", approval="standing")
    LC.note_used_up("groq_api", retry_after=3600)
    LC.note_used_up("openrouter_api", retry_after=3600)
    PC.is_private(body())
    d = choose()
    check("4. ... and the router keeps the question here, saying why",
          d.lane != LC.LIVE_LANE and "no free cloud service is ready" in d.reason, vars(d))


def test_names():
    check("0. the three modules name Live's lane the same way",
          LC.LIVE_LANE == R.LIVE_LANE == API.LIVE_LANE == "jarvis-live-free")


def test_tools_words():
    check("5. 'the cloud asks' is used now: no 'later' sentence",
          LC.not_wired_words("tools", "cloud_asks") == ""
          and LC.not_wired_words("results", "any_with_card") == "")
    check("5. the brain is used now: no 'later' sentence", LC.not_wired_words("brain", "free") == "")
    check("5. paying for hard questions is not connected, and says so",
          LC.not_wired_words("brain", "free_plus_paid") == LC.PAID_NOT_WIRED)


def test_twins():
    for name, a in (("jarvis_live_cloud.py", HERE / "jarvis_live_cloud.py"),
                    ("jarvis_private_chat.py", HERE / "jarvis_private_chat.py"),
                    ("jarvis_presets.py", HERE / "jarvis_presets.py"),
                    ("jarvis_chatbot_api.py", HERE / "jarvis_chatbot_api.py"),
                    ("jarvis_router.py", HERE / "rebuilt" / "jarvis_router.py")):
        b = HERE.parent / "jarvis-backend" / name
        check(f"6. {name} and its twin are identical",
              hashlib.sha256(a.read_bytes()).digest() == hashlib.sha256(b.read_bytes()).digest())


def main():
    for t in (test_names, test_seam, test_lanes, test_router, test_service, test_tools_words, test_twins):
        try:
            t()
        except Exception:                                       # noqa: BLE001
            FAILED.append(t.__name__)
            print(f"FAIL  {t.__name__} raised\n{traceback.format_exc()}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
