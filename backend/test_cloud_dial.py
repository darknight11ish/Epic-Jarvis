"""test_cloud_dial.py - the cloud dial (the owner's decision, 2026-12-06).

    python3 backend/test_cloud_dial.py

Proves: the dial's four positions and what an unreadable file reads as; looser
raises ONE card and writes nothing without a yes, tighter is instant; another
device may only tighten; what the router sends at each position; and that the
send record never holds the message.

The approval gate is stood in by the test. A scratch settings folder is used,
no key is read, no model and no network are called.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRATCH = Path(tempfile.mkdtemp(prefix="jarvis-cloud-dial-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(SCRATCH)
os.environ["JARVIS_CONFIG_DIR"] = str(SCRATCH)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
os.environ["JARVIS_NTFY_TOPIC"] = ""
os.environ["JARVIS_NTFY_SERVER"] = ""

sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))

import _where  # noqa: E402

_where.require_shipped("jarvis_presets.py", "jarvis_chatbot_api.py")

import jarvis_chatbot_api as API  # noqa: E402
import jarvis_presets as P  # noqa: E402
import jarvis_router as RT  # noqa: E402

FAILED, PASSED = [], []
LOCAL = "qwen3.5:9b"
LANES = ["jarvis-escalate"]
CHAT = "chat-12345678"
#: Long enough for the complexity gate, and plainly code in GitHub work. Not
#: "my repo" or "this repo": those stay on this PC (gate 3b), dial or no dial.
CODE = ("Explain in detail why the function in parser.py from that pull request is slow, "
        "and how to refactor it so that it stays correct and readable.")
GENERAL = ("Explain in detail how the three-body problem differs from the two-body "
           "problem, and why the difference matters for predicting orbits.")


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class _Verdict:
    def __init__(self, allowed):
        self.allowed = allowed
        self.outcome = "approved" if allowed else "denied"
        self.reason = ""


class _Gate:
    def __init__(self, allowed, meanwhile=None):
        self.allowed, self.meanwhile, self.seen = allowed, meanwhile, []

    def __call__(self, action, detail, prompt=""):
        self.seen.append((action, dict(detail or {})))
        if self.meanwhile:
            self.meanwhile()
        return _Verdict(self.allowed)


def clean(*, provider="deepseek_api", dial=None):
    for child in SCRATCH.iterdir():
        if child.is_file():
            child.unlink()
        else:
            shutil.rmtree(child, ignore_errors=True)
    if provider:
        (SCRATCH / P.CLOUD_CHOICE_FILE).write_text(
            json.dumps({"provider": provider}), encoding="utf-8")
    if dial:
        P._write_dial(dial)
    RT._TASK_GRANTS.clear()


def ask(query, **kw):
    kw.setdefault("conversation", CHAT)
    return RT.choose(query, local_model=LOCAL, lanes=LANES,
                     budget=RT.Budget(), **kw)


def t_reading_the_dial():
    clean()
    check("a PC that never moved it reads Ask every time", P.dial_mode() == "ask")
    (SCRATCH / P.CLOUD_DIAL_FILE).write_text("{nope", encoding="utf-8")
    check("a file that cannot be read is Off", P.dial_mode() == "off", P.dial_state())
    (SCRATCH / P.CLOUD_DIAL_FILE).write_text('{"mode": "always"}', encoding="utf-8")
    check("a position that does not exist is Off", P.dial_mode() == "off")


def t_looser_needs_a_card():
    clean()
    no = _Gate(False)
    code, out = P.set_dial(mode="github", gate_check=no)
    check("looser raises ONE change_own_config card",
          len(no.seen) == 1 and no.seen[0][0] == P.CLOUD_ACTION, no.seen)
    check("... and a no writes nothing",
          out["changed"] is False and P.dial_mode() == "ask"
          and not (SCRATCH / P.CLOUD_DIAL_FILE).exists(), out)
    yes = _Gate(True)
    code, out = P.set_dial(mode="github", gate_check=yes)
    check("a yes moves it", code == 200 and out["changed"] and P.dial_mode() == "github", out)
    never = _Gate(False)
    code, out = P.set_dial(mode="off", gate_check=never)
    check("tighter is instant, with no card",
          never.seen == [] and out["changed"] and P.dial_mode() == "off", out)


def t_no_card_when_it_could_not_work():
    clean(provider="")
    yes = _Gate(True)
    code, out = P.set_dial(mode="task", gate_check=yes)
    check("no cloud service chosen: refused before any card",
          code == 409 and yes.seen == [], (code, out))


def t_a_move_while_the_card_waits_wins():
    clean()
    gate = _Gate(True, meanwhile=lambda: P._write_dial("off"))
    code, out = P.set_dial(mode="github", gate_check=gate)
    check("a yes to an old card does not undo a newer, tighter choice",
          out["changed"] is False and P.dial_mode() == "off", out)


def t_another_device_only_tightens():
    clean(dial="ask")
    code, out = P.dial_from_body({"mode": "github"}, local=False)
    check("looser from another device is refused",
          code == 403 and P.dial_mode() == "ask", (code, out))
    code, out = P.dial_from_body({"mode": "off"}, local=False)
    check("tighter from another device is done", code == 200 and P.dial_mode() == "off", out)
    check("a body without a mode is a 400", P.dial_from_body({})[0] == 400)


def t_a_pc_that_never_moved_it():
    clean()
    never = _Gate(True)
    code, out = P.cloud_escalate(on=False, gate_check=never)
    check("an old 'off' on an untouched dial raises no card and writes nothing",
          never.seen == [] and out["changed"] is False
          and not (SCRATCH / P.CLOUD_DIAL_FILE).exists()
          and P.cloud_allowed() is False, (never.seen, out))
    code, out = P.dial_from_body({"mode": "ask"}, local=False)
    check("another device cannot ask for the wider 'Ask every time' there",
          code == 403 and P.cloud_allowed() is False, (code, out))
    no = _Gate(False)
    code, out = P.set_dial(mode="ask", gate_check=no)
    check("choosing it on the PC asks first, because it lets cloud features run",
          len(no.seen) == 1 and P.cloud_allowed() is False, (no.seen, out))


def t_what_the_router_sends():
    clean(dial="off")
    d = ask(CODE, owner_said_yes=True)
    check("Off: nothing goes, even after a tap, and nothing is offered",
          d.gate == "dial_off" and not d.offer, (d.gate, d.offer))

    clean(dial="ask")
    d = ask(CODE)
    check("Ask every time: offered, not sent", d.gate == "offer" and d.offer, d.gate)
    d = ask(CODE, owner_said_yes=True)
    check("... a tap sends that one", d.lane == LANES[0], (d.lane, d.gate))
    check("... and covers nothing after it", ask(CODE).gate == "offer")

    clean(dial="github")
    d = ask(CODE)
    check("Automatic: GitHub code goes by itself", d.lane == LANES[0] and d.auto,
          (d.lane, d.gate))
    check("... a general question still asks", ask(GENERAL).gate == "offer")
    d = ask(CODE + " My password is hunter2.")
    check("... a private word still keeps it here", d.lane == LOCAL and not d.offer, d.gate)
    d = ask("I have been having issues with my sleep. Explain in detail why that "
            "happens and what the code of good sleep habits would be.")
    check("... 'issues' and 'code' in ordinary words are not GitHub code",
          d.lane == LOCAL, (d.lane, d.gate))


def t_ask_once_per_task():
    clean(dial="task")
    d = ask(CODE)
    check("first GitHub code question is offered, and says what a yes covers",
          d.gate == "offer" and "8 hours" in d.offer_note, (d.gate, d.offer_note))
    ask(CODE, owner_said_yes=True)
    check("after one yes the next goes by itself", ask(CODE).lane == LANES[0])
    check("... not in another chat", ask(CODE, conversation="chat-87654321").gate == "offer")
    check("... and not for a general question", ask(GENERAL).gate == "offer")
    P._write_dial("task")
    check("moving the dial ends the yes", ask(CODE).gate == "offer")


def t_the_record_holds_no_message():
    clean(dial="github")
    secret_words = "parser.py"
    ask(CODE)
    API._record_lane_send({"host": "api.deepseek.com", "model": "deepseek-chat"})
    rows = P.cloud_sends(5)
    check("one send, one line", len(rows) == 1, rows)
    text = (SCRATCH / P.CLOUD_SENDS_FILE).read_text(encoding="utf-8")
    check("... with where, which model, why and how long",
          rows[0]["service"] == "api.deepseek.com" and rows[0]["model"] == "deepseek-chat"
          and rows[0]["how"] == "automatic for GitHub code" and rows[0]["words"] > 10, rows)
    check("... and none of the message", secret_words not in text, text)


for fn in [v for k, v in list(globals().items()) if k.startswith("t_")]:
    fn()
shutil.rmtree(SCRATCH, ignore_errors=True)
print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
