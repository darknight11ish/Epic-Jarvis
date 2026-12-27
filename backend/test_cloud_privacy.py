"""test_cloud_privacy.py - what never goes to a cloud AI (the owner's "All of
the above", 2026-12-27).

    python3 -B backend/test_cloud_privacy.py

WHAT IS PROVED
  1. Names and contact details are found (and a few honest misses are not
     claimed), and can be taken out.
  2. "Don't send my names to the cloud" is understood; one that names a thing
     still in the words refuses the tap.
  3. The never-send list: adding is at once, taking off is one card, an
     unreadable list stops everything, and the router, Live and the shared
     outgoing gate all obey it.
  4. Under "Ask once per chat", a private detail still asks.
  5. The chat sentences and the card's check.

No network, no model: a temporary settings folder and stand-in cards.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="jarvis-cloud-privacy-"))
for _k in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[_k] = str(TMP)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
os.environ["JARVIS_NTFY_TOPIC"] = ""
os.environ["JARVIS_NTFY_SERVER"] = ""
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "rebuilt"))

import jarvis_cloud_check as CC  # noqa: E402
import jarvis_cloud_kinds as CK  # noqa: E402
import jarvis_egress_gate as G  # noqa: E402
import jarvis_live_cloud as LC  # noqa: E402
import jarvis_presets as P  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_router as RT  # noqa: E402

CC.known_names = lambda: ["Zuzu"]          # the people in memory, stood in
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


def clean(mode="each_time"):
    for child in TMP.iterdir():
        if child.is_file():
            child.unlink()
    (TMP / P.CLOUD_CHOICE_FILE).write_text(json.dumps({"provider": "deepseek_api"}),
                                           encoding="utf-8")
    (TMP / CK.HELP_FILE).write_text(json.dumps({"mode": mode}), encoding="utf-8")
    CK.end_all_sessions()


def choose(query=HARD, **kw):
    return RT.choose(query, local_model=LOCAL, lanes=[LANE],
                     budget=RT.Budget(path=None), **kw)


def kinds(text, names=()):
    return [(f["kind"], f["text"]) for f in CC.find_private(text, list(names))]


def t_finds_names_and_contacts():
    got = kinds("Email Priya Sharma at priya@x.com or call 425-555-0142 about my tenant Bob")
    check("a first name, an email, a phone number and a tenant",
          got == [("name", "Priya Sharma"), ("email", "priya@x.com"),
                  ("phone", "425-555-0142"), ("name", "Bob")], got)
    check("a titled name and a street address",
          kinds("write to Dr. Patel at 12 Oak Street")
          == [("name", "Patel"), ("address", "12 Oak Street")],
          kinds("write to Dr. Patel at 12 Oak Street"))
    check("a saved person, even in small letters",
          kinds("is zuzu free", ["Zuzu"]) == [("name", "zuzu")], kinds("is zuzu free", ["Zuzu"]))
    check("ordinary words that look like names are left alone",
          kinds("Can May and Will help me mark the grades in April?") == [])
    check("ordinary code questions have nothing private",
          kinds("How do I use Python to read a CSV in Windows?") == [])
    check("taken out, the words keep their shape",
          CC.cleaned("call Bob on 555-1234", names=[]) == "call [name] on [phone number]",
          CC.cleaned("call Bob on 555-1234", names=[]))


def t_dont_send_my_names():
    lv = CC.leave_out("why is the sky blue, but don't send my names to the cloud")
    check("\"don't send my names\" is read as names", lv["asked"] and lv["kinds"] == {"name"}, lv)
    check("\"keep this local\" is the whole-message rule, not this one",
          not CC.leave_out("keep this local")["asked"]
          and not CC.leave_out("don't send that to the cloud")["asked"])
    lv = CC.leave_out("ask the cloud about it but never send anything about Sarah to the cloud")
    check("a named word is read", lv["words"] == ["Sarah"], lv)
    q = "ask the cloud why Bob is late, but don't send my names to the cloud"
    check("a name still in the words refuses the tap",
          "name" in CC.still_there(q, CC.leave_out(q), []))
    check("once taken out, nothing is left",
          CC.still_there("ask the cloud why [name] is late", {"asked": True, "kinds": {"name"},
                                                            "words": [], "spans": []}, []) == "")


def t_never_list():
    clean()
    code, out = CK.never_add(["Project Falcon", "  Priya  "])
    check("adding is at once", code == 200 and out["changed"] and out["card"] is False, out)
    check("whole words, whatever the capitals",
          CK.never_hit("what is project falcon about") == "Project Falcon"
          and CK.never_hit("priya's car") == "Priya"
          and CK.never_hit("say the same thing") == "")
    code, out = CK.never_add(["priya"])
    check("the same word twice is one entry", out["changed"] is False
          and CK.never_words()[0] == ["Project Falcon", "Priya"], CK.never_words())
    no = Gate(False)
    CK.never_remove("Priya", gate_check=no)
    check("taking one off is one card, and a no keeps it",
          len(no.calls) == 1 and "Priya" in CK.never_words()[0], no.calls)
    CK.never_remove("Priya", gate_check=Gate(True))
    check("a yes takes it off", CK.never_words()[0] == ["Project Falcon"])
    check("a word that is not there is said so", CK.never_remove("Zed")[0] == 404)

    d = choose("ask the cloud why Project Falcon is slow and explain it in detail",
               owner_said_yes=True)
    check("the router keeps it here, even on a tap",
          d.gate == "never_send" and d.lane == LOCAL, d.as_dict())
    check("Atlas Live keeps it here too", "never-send" in LC._stays_here("about project falcon"))
    d = G.check_egress("jarvis_chatbot_api", "https://api.deepseek.com/v1",
                       json.dumps({"messages": [{"content": "Project Falcon status"}]}),
                       "chat")
    check("the shared outgoing gate refuses the payload",
          not d.allowed and d.reason == G.NEVER_SEND, d.words)
    d = G.check_egress("jarvis_chatbot_api", "http://127.0.0.1:11434/x", "Project Falcon", "chat")
    check("this PC itself is never stopped by the list", d.allowed, d.words)

    (TMP / CK.NEVER_FILE).write_text("{broken", encoding="utf-8")
    check("a list that cannot be read stops everything",
          CK.never_hit("hello") == CK.NEVER_UNREADABLE
          and choose(owner_said_yes=True).gate == "never_send")


def t_private_details_still_ask():
    clean("once_per_chat")
    first = choose(owner_said_yes=True, conversation="c1")
    check("the first tap goes", first.gate == "escalate", first.as_dict())
    again = choose(HARD.replace("orbits", "orbits please"), conversation="c1")
    check("a later plain question of that kind goes without a card",
          again.gate == "escalate", again.as_dict())
    named = choose("Explain in detail why my tenant Bob keeps paying late, how I should "
                   "ask about it, and why a gentle note works better than a warning.",
                   conversation="c1")
    check("one with a name is held for a tap, words shown",
          named.gate == "offer" and named.show_words is True, named.as_dict())
    left = choose("Explain orbits in detail for Bob, but don't send my names to the cloud",
                  owner_said_yes=True, conversation="c1")
    check("a tap that still carries the name is refused",
          left.gate == "leave_out" and left.lane == LOCAL, left.as_dict())


def t_chat_and_card():
    clean()
    i = Q.match("never send Priya to the cloud")
    check("\"never send Priya to the cloud\" adds it",
          i and i.name == "cloud_settings_change" and i.f.get("kind") == "never_add", i)
    check("\"never send this to the cloud\" is not a list word",
          Q.match("never send this to the cloud") is None)
    i = Q.match("never send my names to the cloud")
    check("a whole kind is explained, not added", i and i.f.get("kind") == "never_kind", i)
    i = Q.match("what is on my never-send list?")
    check("the list can be asked for", i and i.f.get("shape") == "never_list", i)
    CK.never_add(["Priya"])
    got = CK.check_words("email Priya at p@x.com")
    check("the card's check: a never-send word stops it, in words",
          got["can_send"] is False and "never-send" in got["why"], got["why"])
    got = CK.check_words("why is Bob late")
    check("the card's check: what is private, and the words without it",
          got["says"] == "This has a name (Bob)." and got["redacted"] == "why is [name] late", got)


def main():
    for t in (t_finds_names_and_contacts, t_dont_send_my_names, t_never_list,
              t_private_details_still_ask, t_chat_and_card):
        t()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("FAILED: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
