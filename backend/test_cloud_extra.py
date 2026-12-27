"""test_cloud_extra.py - cloud help for what a tool group found (the owner's
pick "D", 2026-12-27): private groups off until switched on, every send its own
card holding the exact words, and screens, pictures, memory, passwords and
never-send words never.

    python3 -B backend/test_cloud_extra.py

No network, no model: a temporary settings folder, stand-in cards and sender.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="jarvis-cloud-extra-"))
for _k in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[_k] = str(TMP)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
os.environ["JARVIS_NTFY_TOPIC"] = ""
os.environ["JARVIS_NTFY_SERVER"] = ""
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "rebuilt"))

import jarvis_cloud_check as CC  # noqa: E402
import jarvis_cloud_extra as CX  # noqa: E402
import jarvis_cloud_kinds as CK  # noqa: E402
import jarvis_presets as P  # noqa: E402
import jarvis_quick as Q  # noqa: E402

CC.known_names = lambda: []
PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name
          + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    def __init__(self, allowed):
        self.allowed, self.outcome, self.tier = allowed, "approved" if allowed else "denied", "ask"


class Gate:
    def __init__(self, allowed):
        self.allowed, self.calls = allowed, []

    def __call__(self, action, detail, prompt=""):
        self.calls.append((action, dict(detail or {}), prompt))
        return Verdict(self.allowed)


def clean():
    for child in TMP.iterdir():
        if child.is_file():
            child.unlink()
    (TMP / P.CLOUD_CHOICE_FILE).write_text(json.dumps({"provider": "deepseek_api"}),
                                           encoding="utf-8")
    (TMP / CK.HELP_FILE).write_text(json.dumps({"mode": "each_time"}), encoding="utf-8")
    CX.forget()


def history(answer="Your flight is on Tuesday.", question="when is my flight?"):
    return [{"role": "user", "content": question}, {"role": "assistant", "content": answer},
            {"role": "user", "content": "ask the cloud about that"}]


SENT = []


def fake_send(pid, groups, text, gate_check):
    SENT.append((pid, sorted(groups), text))
    return "sent"


def ask(cid="c1", msgs=None, **kw):
    return CX.ask(cid, msgs or history(), send=fake_send, **kw)


def t_groups():
    clean()
    on, ok = CX.read_on()
    check("public groups on, private ones off",
          ok and all(on[g] for g in ("web", "coding", "study", "projects"))
          and not any(on[g] for g in CX.LABELS if g not in ("web", "coding", "study", "projects")))
    check("screens, pictures and memory have no switch",
          CX.group_of("picture_look") == "never" and CX.group_of("memory_search") == "never"
          and "never" not in CX.LABELS)
    check("an add-on's tool is its own, off", CX.group_of("some_plugin_thing") == "addons")
    no = Gate(False)
    CX.set_group("mail_calendar", True, gate_check=no)
    check("turning a private group on is one card with a plain warning, and a no keeps it off",
          len(no.calls) == 1 and "private" in no.calls[0][1]["text"].lower()
          and not CX.read_on()[0]["mail_calendar"], no.calls)
    CX.set_group("mail_calendar", True, gate_check=Gate(True))
    check("a yes turns it on", CX.read_on()[0]["mail_calendar"])
    g = Gate(True)
    CX.set_group("mail_calendar", False, gate_check=g)
    check("off is at once, no card", g.calls == [] and not CX.read_on()[0]["mail_calendar"])
    (TMP / CX.FILE).write_text("{bad", encoding="utf-8")
    check("a file that cannot be read is all off", not any(CX.read_on()[0].values()))


def t_refusals():
    clean()
    check("a chat that used no tool goes the normal way", ask() is None)
    CX.note_turn("c1", ["calendar_read"], "Your flight is on Tuesday.")
    out = ask()
    check("a group that is off sends nothing and says which",
          "Email and calendar" in out and not SENT, out)
    CX.set_group("mail_calendar", True, gate_check=Gate(True))
    CX.note_turn("c1", ["picture_look"], "Your flight is on Tuesday.")
    check("a chat with a picture never sends", "never goes" in ask() and not SENT)
    clean()
    CX.note_turn("c2", ["web_search"], "The password: hunter2 is on the page.")
    check("a password never goes",
          "password" in ask("c2", history("The password: hunter2 is on the page.")) and not SENT)
    CK.never_add(["Falcon"])
    CX.note_turn("c3", ["web_search"], "Project Falcon is delayed.")
    check("a never-send word never goes",
          "never-send" in ask("c3", history("Project Falcon is delayed.")) and not SENT)
    CX.note_turn("c4", ["web_search"], "The sky is blue.")
    check("only the last tool answer can be sent",
          "only send the last answer" in ask("c4", history("Something else.")) and not SENT)
    CX.note_turn("c5", ["read_web_page", "github_list"], "Both.")
    check("code goes only to the code service",
          "code goes only to" in ask("c5", history("Both.")) and not SENT)


def t_send():
    clean()
    CX.note_turn("c1", ["web_search"], "The sky is blue because of scattering.")
    out = ask("c1", history("The sky is blue because of scattering.", "why is the sky blue"))
    check("a public group goes to the card with the exact words",
          out == "sent" and SENT[-1][2].startswith("My question: why is the sky blue")
          and "scattering" in SENT[-1][2], SENT)
    gate = Gate(False)
    out = CX._send("deepseek_api", {"web"}, "My question: x", gate)
    check("the card shows the words; a no sends nothing",
          ("Nothing was sent" in out)
          and (not gate.calls or "My question: x" in gate.calls[0][2]), out)


def t_chat():
    clean()
    i = Q.match("ask the cloud about that")
    check("\"ask the cloud about that\" is understood",
          i is not None and i.name == "cloud_extra_ask", i)
    i = Q.match("turn on cloud help for email")
    check("a group can be switched by saying it",
          i is not None and i.f.get("kind") == "extra_group" and i.f.get("word") == "mail_calendar"
          and i.f.get("on") is True, i)
    i = Q.match("never use the cloud for code")
    check("the code row sentence is unchanged", i is not None and i.f.get("kind") == "row", i)
    check("the settings card gets the groups",
          [g["id"] for g in CK.help_state()["extra"]["groups"]][:2] == ["web", "coding"])


def main():
    for t in (t_groups, t_refusals, t_send, t_chat):
        t()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("FAILED: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
