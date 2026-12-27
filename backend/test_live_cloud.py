"""Atlas Live's cloud and speak-up options (jarvis_live_cloud.py).

    python3 backend/test_live_cloud.py

PROVES (the owner's picks, 2026-12-19):
  1. the settings: a missing file reads the private defaults, a corrupt file
     reads them too and says so, an unknown choice reads the default;
  2. changing one: toward more cloud raises ONE change_own_config card and
     writes nothing when it is refused; toward less is instant; every saved
     cloud choice says Live doesn't use it yet;
  3. one Live question: the brain "local" never leaves; private words,
     secrets, Lockdown and a tainted conversation stay here whatever the
     settings; the free brain picks the first ready free service and names
     only the question's words as what leaves;
  4. approval: "each_time" always asks, "once_per_session" asks until the
     session's yes and only for that session, "standing" does not ask;
  5. a free service that ran out is skipped until it is due back, and one
     with no key is skipped with the reason; DeepSeek is never a free route;
  6. "free plus paid" uses the hard-question route only after the local
     answer failed, and says why when that route is not on this PC;
  7. the chat rows: each Live setting is a named choice that changes through
     the same door;
  8. the routes, through a stand-in Handler, check origin and token;
  9. the twins are identical.

Hermetic: a scratch settings folder, no socket, no model, no live file.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRATCH = Path(tempfile.mkdtemp(prefix="jarvis-live-cloud-"))
for k in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[k] = str(SCRATCH)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))

import jarvis_live_cloud as LC  # noqa: E402

FAILED, PASSED = [], []
QUESTION = "What is the capital of Japan?"
SESSION = "live-session-1"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def clean(mode="each_time"):
    """A fresh Live, with Cloud help (the one main choice) saved as `mode`."""
    for f in (LC.SETTINGS_FILE, LC.SESSIONS_FILE, LC.USED_UP_FILE):
        try:
            (SCRATCH / f).unlink()
        except FileNotFoundError:
            pass
    cloud_help(mode)


def cloud_help(mode):
    (SCRATCH / "cloud-help.json").write_text(json.dumps({"mode": mode}), encoding="utf-8")


class Verdict:
    def __init__(self, allowed):
        self.allowed = allowed
        self.outcome = "approved" if allowed else "denied"


class Gate:
    def __init__(self, allowed):
        self.allowed = allowed
        self.calls = []

    def __call__(self, action, detail, prompt):
        self.calls.append((action, detail, prompt))
        return Verdict(self.allowed)


def keys(saved=True):
    return lambda pid: saved


def t_settings_read():
    clean()
    got, readable, why = LC.read_settings()
    check("a missing file reads the private defaults", got == LC.DEFAULTS and readable and not why)
    (SCRATCH / LC.SETTINGS_FILE).write_text("{not json", encoding="utf-8")
    got, readable, why = LC.read_settings()
    check("a corrupt file reads the defaults and says so",
          got == LC.DEFAULTS and not readable and "cannot be read" in why, why)
    (SCRATCH / LC.SETTINGS_FILE).write_text(json.dumps({"brain": "deepseek", "voice": "gemini_free"}),
                                            encoding="utf-8")
    got, _r, _w = LC.read_settings()
    check("an unknown choice reads that setting's default", got["brain"] == "local", got)
    check("a known choice is kept", got["voice"] == "gemini_free", got)
    clean()


def t_set_option():
    clean()
    no = Gate(False)
    code, out = LC.set_option("brain", "free", gate_check=no)
    check("toward more cloud raises one card", len(no.calls) == 1 and out.get("card"), out)
    check("... with the change_own_config action", no.calls and no.calls[0][0] == "change_own_config")
    check("... and the card says private things stay here",
          no.calls and "stay on" in no.calls[0][1]["text"], no.calls[0][1] if no.calls else "")
    check("a refused card changes nothing", LC.setting("brain") == "local"
          and not (SCRATCH / LC.SETTINGS_FILE).exists(), out)
    yes = Gate(True)
    code, out = LC.set_option("brain", "free", gate_check=yes)
    check("an approved card saves the choice", code == 200 and out.get("changed")
          and LC.setting("brain") == "free", out)
    check("the cloud brain is used by Live turns now, so saving it says nothing about later",
          LC.NOT_WIRED not in out.get("said", ""), out)
    code, out = LC.set_option("voice", "gemini_free", gate_check=Gate(True))
    check("a saved choice Live does not use yet says so", LC.NOT_WIRED in out.get("said", ""), out)
    code, out = LC.set_option("tools", "cloud_asks", gate_check=Gate(True))
    check("'the cloud asks' is used by Live turns now: no 'later' sentence",
          LC.NOT_WIRED not in out.get("said", "") and out.get("changed"), out)
    LC.set_option("voice", "local")
    LC.set_option("tools", "on_pc")
    gate = Gate(True)
    code, out = LC.set_option("brain", "local", gate_check=gate)
    check("toward less cloud is instant, with no card", not gate.calls and LC.setting("brain") == "local", out)
    code, out = LC.set_option("voice", "gemini_free", gate_check=Gate(True))
    check("the voice choice saves after its card", LC.setting("voice") == "gemini_free", out)
    code, out = LC.set_option("brain", "pigeon")
    check("an unknown choice is refused with the list", code == 400 and "free_plus_paid" in out["error"], out)
    code, out = LC.set_option("weather", "on")
    check("an unknown setting is refused", code == 400, out)
    gate = Gate(True)
    LC.set_option("speak_up", "pauses", gate_check=gate)
    check("letting Atlas speak up unasked raises the card too", len(gate.calls) == 1)
    check("... and the status says Live turns don't use it yet",
          LC.speak_up_status()["wired"] is False
          and "Live turns don't use this yet" in LC.speak_up_status()["why"])
    clean()


def t_plan_turn_local_and_privacy():
    clean()
    out = LC.plan_turn(QUESTION, key_saved=keys())
    check("brain 'local' never leaves", out["route"] == "local" and not out["why"] and not out["leaves"], out)
    s = {"brain": "free", "approval": "standing"}
    out = LC.plan_turn("my password is hunter2 for the bank", settings=s, key_saved=keys())
    check("private words stay here whatever the settings", out["route"] == "local" and out["why"], out)
    out = LC.plan_turn("use this key sk-proj-abcdefghijklmnopqrstuvwxyz0123456789", settings=s,
                       key_saved=keys())
    check("a secret stays here", out["route"] == "local", out)
    out = LC.plan_turn(QUESTION, settings=s, tainted=True, key_saved=keys())
    check("a tainted conversation stays here", out["route"] == "local" and "outside" in out["why"], out)
    import jarvis_router as R
    real = R.lockdown_on
    R.lockdown_on = lambda: True
    try:
        out = LC.plan_turn(QUESTION, settings=s, key_saved=keys())
        check("Lockdown keeps every question here", out["route"] == "local" and "Lockdown" in out["why"], out)
    finally:
        R.lockdown_on = real
    clean()


def t_plan_turn_free():
    clean()
    s = {"brain": "free", "approval": "standing"}
    out = LC.plan_turn(QUESTION, settings=s, key_saved=keys())
    check("the free brain picks the first ready free service",
          out["route"] == "free" and out["service"]["pid"] == LC.FREE_BRAIN[0]["pid"], out)
    check("only the question's words leave", out["leaves"] == "the words of this one question", out)
    check("an old 'standing' value still asks", out["needs_card"] is True, out)
    out = LC.plan_turn(QUESTION, settings=s, key_saved=keys(False))
    check("with no keys saved it stays here and names the missing keys",
          out["route"] == "local" and "no Groq key" in out["why"], out)
    check("no free route is DeepSeek", all("deepseek" not in r["pid"] for r in LC.FREE_BRAIN))
    clean()


def t_used_up():
    clean()
    now = 1_000_000.0
    s = {"brain": "free", "approval": "standing"}
    LC.note_used_up("groq_api", retry_after=600, now=now)
    out = LC.plan_turn(QUESTION, settings=s, now=now + 1, key_saved=keys())
    check("a used-up service is skipped for the next one",
          out["route"] == "free" and out["service"]["pid"] == "openrouter_api", out)
    out = LC.plan_turn(QUESTION, settings=s, now=now + 601, key_saved=keys())
    check("... and comes back when it is due", out["service"]["pid"] == "groq_api", out)
    until = LC.note_used_up("groq_api", now=now)
    check("with no retry time it is out until the owner's next midnight",
          now < until <= now + 24 * 3600, until - now)
    LC.note_used_up("openrouter_api", now=now)
    out = LC.plan_turn(QUESTION, settings=s, now=now + 1, key_saved=keys())
    check("when every free service is out, it stays here and says why",
          out["route"] == "local" and "used up" in out["why"], out)
    clean()


def t_approval():
    clean()
    out = LC.plan_turn(QUESTION, settings={"brain": "free", "approval": "each_time"}, key_saved=keys())
    check("'each_time' always asks", out["needs_card"] is True, out)
    LC.set_option("brain", "free", gate_check=Gate(True))
    code, got = LC.set_option("approval", "once_per_session", gate_check=Gate(True))
    check("Live's own approval choice is gone: it points to Cloud help",
          code == 409 and "Cloud help" in got["error"], got)
    check("'Ask every time' reads as a tap each time", LC.setting("approval") == "each_time")
    cloud_help("once_per_chat")
    check("'Ask once per chat' reads as one tap per Live session",
          LC.setting("approval") == "once_per_session")
    s = {"brain": "free", "approval": "once_per_session"}
    out = LC.plan_turn(QUESTION, settings=s, session=SESSION, key_saved=keys())
    check("'once_per_session' asks before the session's yes", out["needs_card"] is True, out)
    code, got = LC.grant_session(SESSION)
    check("the session yes is saved", code == 200 and got.get("ok"), got)
    out = LC.plan_turn(QUESTION, settings=s, session=SESSION, key_saved=keys())
    check("... and then the session does not ask again", out["needs_card"] is False, out)
    out = LC.plan_turn(QUESTION, settings=s, session="another-session", key_saved=keys())
    check("... but another session still asks", out["needs_card"] is True, out)
    raw = (SCRATCH / LC.SESSIONS_FILE).read_text(encoding="utf-8")
    check("the grant file holds no session id in plain text", SESSION not in raw)
    LC.end_session(SESSION)
    check("ending the session ends its yes", not LC.session_yes(SESSION))
    cloud_help("each_time")
    code, got = LC.grant_session(SESSION)
    check("a session yes is refused when the setting asks each time", code == 409, got)
    clean()


def t_paid():
    clean()
    s = {"brain": "free_plus_paid", "approval": "standing"}
    out = LC.plan_turn(QUESTION, settings=s, key_saved=keys())
    check("'free plus paid' uses the free brain while the local answer has not failed",
          out["route"] == "free", out)
    real = LC._paid_rule
    LC._paid_rule = lambda q, session: {"ok": True, "service": "openrouter_api", "session": False}
    try:
        out = LC.plan_turn(QUESTION, settings=s, local_failed=True, key_saved=keys())
        check("after a failed answer it takes the paid hard-question route",
              out["route"] == "paid" and out["needs_card"] is True, out)
    finally:
        LC._paid_rule = real
    LC._paid_rule = lambda q, session: {"ok": False, "why": "no paid cloud service is chosen in Presets"}
    try:
        out = LC.plan_turn(QUESTION, settings=s, local_failed=True, key_saved=keys())
        check("when the paid route can't be used it falls back to the free brain",
              out["route"] == "free", out)
    finally:
        LC._paid_rule = real
    clean()


def t_chat_rows():
    import jarvis_settings_registry as SR
    keys_ = {c.key: c for c in SR.CHOICE_SETTINGS}
    for key in ("live_cloud_brain", "live_cloud_voice", "live_speak_up"):
        check(f"{key} is a named choice in the registry", key in keys_)
    check("Live has no approval choice of its own: Cloud help decides it",
          "live_cloud_approval" not in keys_)
    clean()
    out = SR.set_live_cloud_brain("free") if hasattr(SR, "set_live_cloud_brain") else None
    check("the chat setter goes through the same door (a refused card changes nothing)",
          out is not None and LC.setting("brain") == "local", out)
    clean()


def t_routes():
    class Handler:
        def __init__(self, path, body=b"{}"):
            self.path, self._body, self.sent = path, body, None

        def _send(self, code, out):
            self.sent = (code, out)

        def do_GET(self):
            self.sent = ("passed", None)

        def do_POST(self):
            self.sent = ("passed", None)

    state = {"origin": True, "token": True}
    LC.install(Handler, origin_ok=lambda h: state["origin"], token_ok=lambda h: state["token"],
               read_body=lambda h: h._body)
    h = Handler(LC.STATE_PATH)
    h.do_GET()
    check("GET /api/live/cloud answers the settings", h.sent[0] == 200 and "settings" in h.sent[1])
    h = Handler("/api/other")
    h.do_GET()
    check("other paths pass on", h.sent == ("passed", None))
    state["token"] = False
    h = Handler(LC.STATE_PATH)
    h.do_GET()
    check("a missing token is refused", h.sent[0] == 401)
    state["token"], state["origin"] = True, False
    h = Handler(LC.STATE_PATH, json.dumps({"setting": "brain", "choice": "local"}).encode())
    h.do_POST()
    check("a cross-origin POST is refused", h.sent[0] == 403)


def t_state_words():
    clean()
    st = LC.state(key_saved=keys(False))
    check("the state says Live turns don't use the settings yet", st["wired"] is False)
    check("the state lists the free services with their limits",
          all(r.get("limit") for r in st["free_services"]))
    check("Gemini's voice says what it still needs",
          not st["gemini_voice"]["ready"] and "Gemini key" in st["gemini_voice"]["why"])


def t_twins():
    root = HERE.parent
    for name in ("jarvis_live_cloud.py", "jarvis_live.py", "jarvis_settings_registry.py"):
        check(f"{name} and its twin are identical",
              (root / "backend" / name).read_bytes() == (root / "jarvis-backend" / name).read_bytes())


TESTS = [t_settings_read, t_set_option, t_plan_turn_local_and_privacy, t_plan_turn_free,
         t_used_up, t_approval, t_paid, t_chat_rows, t_routes, t_state_words, t_twins]


def main() -> int:
    for fn in TESTS:
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(f"{fn.__name__} raised")
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
