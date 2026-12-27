"""test_cloud_help.py - the one "Cloud help" setting (the owner's decision of
2026-12-27, built from docs/CLOUD-SETTINGS-DESIGN.md).

    python3 -B backend/test_cloud_help.py

WHAT IS PROVED
  1. Three choices: Off, Ask every time, Ask once per chat. Turning up raises
     ONE card and writes nothing before the yes; turning down is instant.
  2. Before anything is saved, a chosen service reads as "Ask every time" and
     no service as "Off" - never more open than before. A file that cannot be
     read is Off.
  3. Off stops everything: the router, the chatbot driver's gate, and Live.
  4. "Ask once per chat": one tap covers that row in that chat only, and a
     setting change or a restart forgets it.
  5. Each row shows the strictest of its kinds, and a row change is one card up,
     instant down.
  6. The chat sentences the design names.

No network, no model, no key store: a temporary settings folder and stand-in
cards.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="jarvis-cloud-help-"))
for _k in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[_k] = str(TMP)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
os.environ["JARVIS_NTFY_TOPIC"] = ""
os.environ["JARVIS_NTFY_SERVER"] = ""
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "rebuilt"))

import jarvis_cloud_kinds as CK  # noqa: E402
import jarvis_egress_gate as G  # noqa: E402
import jarvis_live_cloud as LC  # noqa: E402
import jarvis_presets as P  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_router as RT  # noqa: E402

PASSED, FAILED = [], []
LOCAL = "qwen3.5:9b"
LANE = P.CLOUD_LANE
HARD = ("Explain in detail how the three-body problem differs from the two-body "
        "problem, and why the difference matters for predicting orbits.")


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name
          + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    def __init__(self, allowed):
        self.allowed = allowed
        self.outcome = "approved" if allowed else "denied"


class Gate:
    def __init__(self, allowed):
        self.allowed, self.calls = allowed, []

    def __call__(self, action, detail, prompt=""):
        self.calls.append((action, dict(detail or {}), prompt))
        return Verdict(self.allowed)


def clean(*, service="deepseek_api", mode=None):
    for child in TMP.iterdir():
        if child.is_dir():
            shutil.rmtree(child, ignore_errors=True)
        else:
            child.unlink()
    if service:
        (TMP / P.CLOUD_CHOICE_FILE).write_text(json.dumps({"provider": service}),
                                               encoding="utf-8")
    if mode:
        (TMP / CK.HELP_FILE).write_text(json.dumps({"mode": mode}), encoding="utf-8")


def choose(query=HARD, **kw):
    return RT.choose(query, local_model=LOCAL, lanes=[LANE],
                     budget=RT.Budget(path=None), **kw)


def t_defaults_never_more_open():
    clean(service="")
    check("nothing saved, no service: Off", CK.mode() == "off", CK.mode())
    clean()
    check("nothing saved, a service chosen: Ask every time",
          CK.mode() == "each_time", CK.mode())
    (TMP / CK.HELP_FILE).write_text("{not json", encoding="utf-8")
    mode, readable, why = CK.mode_read()
    check("a file that cannot be read: Off, and it says so",
          mode == "off" and not readable and "cannot be read" in why, why)
    check("... and the router treats it as Off", choose(owner_said_yes=True).gate == "cloud_off")


def t_told_what_moved():
    clean()
    check("an older PC's settings: the move is said in plain words",
          "moved here" in CK.help_state()["moved"]
          and "Ask every time" in CK.help_state()["moved"], CK.help_state()["moved"])
    CK.set_mode("off")
    check("... and no longer once a choice is saved", CK.help_state()["moved"] == "")
    clean(service="")
    check("a PC with no cloud settings has nothing to be told",
          CK.help_state()["moved"] == "")


def t_up_is_one_card_down_is_instant():
    clean(mode="off")
    no = Gate(False)
    code, out = CK.set_mode("each_time", gate_check=no)
    check("turning up raises ONE change_own_config card",
          len(no.calls) == 1 and no.calls[0][0] == "change_own_config", no.calls)
    check("... that names the service", "DeepSeek" in no.calls[0][1]["text"],
          no.calls[0][1])
    check("... a no changes nothing", CK.mode() == "off" and out["changed"] is False, out)
    yes = Gate(True)
    CK.set_mode("once_per_chat", gate_check=yes)
    check("a yes saves it", CK.mode() == "once_per_chat" and len(yes.calls) == 1)
    down = Gate(False)
    CK.set_mode("each_time", gate_check=down)
    CK.set_mode("off", gate_check=down)
    check("turning down is instant, with no card",
          CK.mode() == "off" and down.calls == [], down.calls)
    code, out = CK.set_mode("sometimes")
    check("an unknown choice is refused", code == 400, out)


def t_off_stops_everything():
    clean(mode="off")
    d = choose(owner_said_yes=True)
    check("the router sends nothing, tap or not", d.gate == "cloud_off" and d.lane == LOCAL,
          d.as_dict())
    d = choose("Send this to the cloud: " + HARD, words_shown=True)
    check("... nor when asked in the message", d.gate == "cloud_off", d.as_dict())
    G.note_router_yes(LANE)
    got = G.check_egress("test", "https://api.deepseek.com/chat/completions", "hi", "test",
                         chat_lane=LANE)
    check("the outgoing gate refuses the chat lane", not got.allowed, got)
    got = G.check_egress("test_chatbot", "https://api.deepseek.com/chat/completions", "hi",
                         "chatbot")
    check("... and every other sender", not got.allowed and "Cloud help is Off" in got.words,
          got)
    (TMP / LC.SETTINGS_FILE).write_text(
        json.dumps(dict(LC.DEFAULTS, brain="free", voice="gemini_free")), encoding="utf-8")
    import jarvis_quiz_cloud as QC
    code, out = QC.start({"quiz_id": "x"})
    check("quiz grading says cloud help is Off, before any card",
          code == 409 and out["error"] == "cloud_off", (code, out))
    import jarvis_helpers as H
    offer = H.cloud_offer("web")
    check("a mini agent offers no cloud help and says why",
          offer["ok"] is False and "Cloud help is Off" in offer["why"], offer)
    check("Live stays on this PC",
          LC.setting("brain") == "local" and LC.setting("voice") == "local")


def t_once_per_chat():
    clean(mode="once_per_chat")
    d = choose(conversation="a")
    check("the first one is offered", d.gate == "offer", d.gate)
    check("... with the old 'for this session' button gone", d.session_ok is False)
    d = choose(conversation="a", owner_said_yes=True)
    check("the tap sends it", d.gate == "escalate", d.gate)
    d = choose(conversation="a")
    check("the next one in this chat goes", d.gate == "escalate" and d.auto is False,
          d.as_dict())
    check("... a different chat is asked again", choose(conversation="b").gate == "offer")
    d = choose("Debug this: why does my loop never end? Explain every step of the fix.",
               conversation="a", coding=True)
    check("... and a different row (code) is asked again", d.gate != "escalate", d.as_dict())
    CK.set_mode("each_time")
    check("a setting change forgets the yes", choose(conversation="a").gate == "offer")
    CK.set_mode("once_per_chat", gate_check=Gate(True))
    choose(conversation="c", owner_said_yes=True)
    CK.end_all_sessions()
    check("a restart forgets it too", choose(conversation="c").gate == "offer")
    clean(mode="each_time")
    choose(conversation="d", owner_said_yes=True)
    check("'Ask every time' remembers nothing", choose(conversation="d").gate == "offer")


def t_rows():
    clean(mode="each_time")
    rows = {r["id"]: r for r in CK.help_state()["rows"]}
    check("three rows", set(rows) == {"questions", "code", "writing"}, rows)
    check("research and writing starts at 'Only when I ask'",
          rows["writing"]["level"] == "ask_me", rows["writing"])
    CK.set_row("questions", level="never")
    check("a row can be turned down with no card",
          CK.level_for("question") == "never" and CK.level_for("second_try") == "never")
    check("... and then the router keeps it here", choose(owner_said_yes=True).gate
          == "kind_never")
    no = Gate(False)
    CK.set_row("questions", level="offer", gate_check=no)
    check("turning a row up is ONE card, and a no changes nothing",
          len(no.calls) == 1 and CK.level_for("question") == "never", no.calls)
    (TMP / CK.KINDS_FILE).write_text(
        json.dumps({"kinds": {"research": {"level": "offer"},
                              "writing": {"level": "never"}}}),
        encoding="utf-8")
    rows = {r["id"]: r for r in CK.help_state()["rows"]}
    check("a row shows the strictest of its kinds", rows["writing"]["level"] == "never",
          rows["writing"])


def reply(sentence):
    got = Q.match(sentence, now=0)
    if got is None:
        return "", None
    out = Q.run(got, None, 0, peer="127.0.0.1", local="127.0.0.1")
    return got.name, (out.reply if out else None)


def t_chat():
    real, real_p = CK._gate, P._gate
    CK._gate = P._gate = Gate(True)
    try:
        clean(mode="each_time")
        name, r = reply("what are my cloud settings?")
        check("'what are my cloud settings?' -> one reply", name == "cloud_settings"
              and "Ask every time" in r and "Research and long writing" in r, (name, r))
        name, r = reply("turn the cloud off")
        check("'turn the cloud off' is instant", CK.mode() == "off" and "Off" in r, r)
        reply("set the cloud to ask once per chat")
        check("'set the cloud to ask once per chat'", CK.mode() == "once_per_chat", CK.mode())
        reply("set the cloud to ask every time")
        check("'set the cloud to ask every time'", CK.mode() == "each_time", CK.mode())
        reply("never use the cloud for code")
        check("'never use the cloud for code'", CK.level_for("code_review") == "never")
        reply("only use the cloud for writing when I ask")
        check("'only use the cloud for writing when I ask'",
              CK.level_for("writing") == "ask_me")
        reply("send code to OpenAI")
        check("'send code to OpenAI'", CK.help_state()["code_route"] == "openai_direct",
              CK.help_state()["code_route"])
        clean(mode="off")
        reply("turn on cloud escalation")
        check("'turn on cloud escalation' means Ask every time", CK.mode() == "each_time")
    finally:
        CK._gate, P._gate = real, real_p


#: Real `GET /api/cloud/kinds` answers the two apps' tests read, so neither app
#: tests itself against a shape invented by hand. Rewrite after a change with
#: `python3 -B backend/test_cloud_help.py --write`.
FIXTURES = (HERE.parent / "jarvis-desktop" / "tests" / "fixtures" / "cloud-help-cases.json",
            HERE.parent / "jarvis-client" / "app" / "src" / "test" / "resources"
            / "contract" / "cloud-help-cases.json")


def cases() -> dict:
    out = {}
    clean(service="", mode="off")
    out["off"] = CK.state()
    clean(mode="each_time")
    out["each_time"] = CK.state()
    clean(service="openrouter_api", mode="once_per_chat")
    CK.set_row("code", level="never")
    out["once_per_chat"] = CK.state()
    clean()
    return out


def t_fixtures():
    if not FIXTURES[0].parent.is_dir():
        print("skip the app fixtures: the apps are not in this checkout - NOT a pass")
        return
    text = json.dumps({"cases": cases()}, indent=2, sort_keys=True) + "\n"
    for path in FIXTURES:
        if "--write" in sys.argv:
            path.write_text(text, encoding="utf-8", newline="\n")
        have = path.read_text(encoding="utf-8") if path.is_file() else ""
        check(f"{path.name} is the PC's real answer (run with --write if not)",
              have.replace("\r\n", "\n") == text, path)


def main():
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"--- {name} ---")
            try:
                fn()
            except Exception as exc:                        # noqa: BLE001
                import traceback
                traceback.print_exc()
                check(f"{name} ran to the end", False, repr(exc))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
