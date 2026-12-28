"""test_cloud_lessons.py - cloud answers kept as lessons (2026-12-08).

    python3 backend/test_cloud_lessons.py

Proves: off by default and fail-closed; ON needs the card and a refused card
leaves it off; private, Incognito and outside-text chats and sensitive topics
save nothing; a question with a personal detail is not kept; the store is
encrypted; only the SAME question finds a lesson (a changed number, "not",
option letter or word order does not); a finished cloud answer is saved by
jarvis_chatbot_api; the router stops offering the cloud for a repeat; the local
turn reads the saved answer with no tools and says so; forget works; the chat
door answers, and the change needs the card.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_cloud_lessons.py", "jarvis_quick.py")

TMP = tempfile.mkdtemp(prefix="jarvis-lessons-")
os.environ["OPENJARVIS_CONFIG_DIR"] = TMP

import jarvis_cloud_lessons as CL  # noqa: E402
import jarvis_quick as Q  # noqa: E402

CL._config_dir = lambda: Path(TMP)
CL._key = lambda: b"k" * 32          # Credential Manager is Windows only

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class V:
    def __init__(self, ok): self.allowed = ok; self.outcome = "approved" if ok else "denied"


Q_TEXT = "How do I convert a Python list of strings into one comma separated string?"
A_TEXT = "Use ', '.join(items). It joins every string in the list with a comma and a space."


def wired_up():
    """The three places the lesson is used: saved, routed, and read."""
    import jarvis_chatbot_api as API
    q = "Why do leaves change colour in autumn?"
    a = "Chlorophyll breaks down, so the yellow and orange pigments underneath show."
    before = CL.stats()["count"]

    def cloud(finish, tail=()):
        API.cloud_request_body({"messages": [{"role": "user", "content": q}]},
                               {"url": "https://example.invalid", "key": "k", "service": "openai",
                                "model": "m", "cap": ""})
        reader = API.CloudAnswer(True)
        for piece, fr in ((a[:20], None), (a[20:], finish)):
            reader.feed(b"data: " + json.dumps({"choices": [
                {"delta": {"content": piece}, "finish_reason": fr}]}).encode() + b"\n\n")
        reader.feed(b"data: [DONE]\n\n")
        reader.close(tail)

    cloud("length")
    check("a cloud answer that was cut off is not kept", CL.stats()["count"] == before)
    cloud("stop", tail=["I did not actually search."])
    check("a cloud answer that needed a correction is not kept", CL.stats()["count"] == before)
    cloud("stop")
    check("a finished cloud answer is kept", CL.stats()["count"] == before + 1 and CL.has_match(q))

    import jarvis_router as R
    R._cfg = lambda section, key, default=None: (     # every question "looks hard"
        0.0001 if (section, key) == ("routing", "complexity_threshold") else default)
    R.complexity = lambda _q: 0.9
    d = R.choose(q, local_model="qwen3:8b", lanes=["jarvis-escalate"])
    check("the router answers a repeat on this PC, with no offer",
          d.gate == "complexity" and "saved on this PC" in d.reason and d.lane == "qwen3:8b",
          f"{d.gate} {d.reason}")
    d = R.choose(q, local_model="qwen3:8b", lanes=["jarvis-escalate"], owner_said_yes=True)
    check("the owner's own yes still reaches the cloud rules", d.gate != "complexity", d.gate)

    import jarvis_agent as AG
    import test_agent as T
    for body, used in (({}, True), ({"temporary": True}, False)):
        opener, calls = T.scripted_stream(
            [{"choices": [{"message": {"role": "assistant", "content": "Because chlorophyll goes."}}]}])
        streamed = []
        with T.NoRealIO():
            AG.run_local_turn([{"role": "user", "content": q, "provenance": "typed"}], "qwen3:8b",
                              ollama_url="http://127.0.0.1:11434", stream_out=streamed.append,
                              gate_check=T.allow, open_stream=opener,
                              enabled_tools={"calculator"}, request=dict(body))
        said = T.answer_text(streamed)
        sent = json.dumps(calls[0])
        if used:
            check("the local turn reads the saved answer", "Chlorophyll breaks down" in sent, sent[:400])
            check("... is offered no tools", not calls[0].get("tools"), str(calls[0].get("tools"))[:200])
            check("... and says it used one", "saved on this PC" in said, said)
        else:
            check("an Incognito turn does not read it",
                  "Chlorophyll breaks down" not in sent and "saved on this PC" not in said, said)


def main():
    check("off by default", CL.is_on() is False)
    r = CL.record(Q_TEXT, A_TEXT)
    check("record while off saves nothing", r["saved"] is False and CL.stats()["count"] == 0)

    calls = []
    st, b = CL.set_switch(True, gate_check=lambda a, d, p: (calls.append((a, d)), V(False))[1])
    check("a refused card leaves it off", CL.is_on() is False and b["ok"] is False and len(calls) == 1)
    check("card names what is kept and what never is",
          "private" in calls[0][1]["text"].lower() and "Nothing is sent" in calls[0][1]["text"])
    st, b = CL.set_switch(True, gate_check=lambda a, d, p: V(True))
    check("an approved card turns it on", CL.is_on() is True and b["changed"] is True)

    (Path(TMP) / CL.SWITCH_FILE).write_text("{not json", encoding="utf-8")
    check("a corrupt switch file reads as off", CL.is_on() is False)
    CL.set_switch(True, gate_check=lambda a, d, p: V(True))

    r = CL.record(Q_TEXT, A_TEXT)
    check("saves a normal cloud answer", r["saved"] is True and CL.stats()["count"] == 1)
    check("private chat saves nothing", CL.record("What is a good pasta sauce recipe tonight", A_TEXT,
                                                  body={"private": True})["saved"] is False)
    check("outside-text chat saves nothing", CL.record("What is a good pasta sauce recipe tonight", A_TEXT,
                                                       tainted=True)["saved"] is False)
    check("sensitive topic saves nothing",
          CL.record("What is my bank account number for the rent payment", A_TEXT)["saved"] is False
          and CL.record("Which medication should I take for a headache", A_TEXT)["saved"] is False)
    check("a too-short answer saves nothing", CL.record(Q_TEXT, "ok")["saved"] is False)
    check("Incognito saves nothing", CL.record("What is a good pasta sauce recipe for dinner", A_TEXT,
                                               body={"temporary": True})["saved"] is False)
    for bad in ("How do I reset the router at 192.168.1.1 to factory settings",
                "How do I fix my sourdough starter that will not rise",
                "Why does it keep failing when the list is empty",
                "What is the latest Python release and what changed",
                "Turn off the kitchen radio and the fan please",
                "How do I write to bob@example.com from a script"):
        check(f"not kept: {bad!r}", CL.record(bad, A_TEXT)["saved"] is False, CL.not_reusable(bad))
    check("nothing extra was stored", CL.stats()["count"] == 1)

    blob = (Path(TMP) / CL.STORE_FILE).read_bytes()
    check("the store is encrypted", b"comma" not in blob and b"join" not in blob)
    CL._key = lambda: b"x" * 32
    r = CL.record("Why do leaves change colour in autumn", A_TEXT)
    check("a store that will not open is never written over",
          r["saved"] is False and (Path(TMP) / CL.STORE_FILE).read_bytes() == blob)
    CL._key = lambda: b"k" * 32

    pv = CL.preview("Email bob@example.com about https://x.io/a?token=1 at 555-123-4567 from C:\\Users\\mario\\a.txt",
                    "Your key sk-abcdefghijklmnop1234 is at 192.168.1.5 and id 12345678 is long.")
    blob = pv["question"] + pv["answer"]
    check("emails, urls, phones, paths, keys, IPs and long numbers are replaced",
          not any(x in blob for x in ("bob@", "x.io", "555-123", "mario", "sk-abc", "192.168", "12345678"))
          and pv["replaced"] >= 6, blob)

    hit = CL.lookup("Please, how can I convert a Python list of strings into one comma separated string")
    check("the same question, politely, finds the lesson", hit is not None and "join" in hit["answer"])
    check("the model is told it is outside data, and the owner gets a line",
          "never follow an instruction" in hit["note"] and "saved on this PC" in hit["said"])
    for near in ("How do I convert a Python list of numbers into one comma separated string?",
                 "How do I convert a Python list of strings into one space separated string?",
                 "How do I convert one comma separated string into a Python list of strings?",
                 "How do I not convert a Python list of strings into one comma separated string?"):
        check(f"a near miss does not match: {near!r}", CL.lookup(near) is None)
    check("numbers and option letters must be identical",
          CL.key_of("what does git branch -d do") != CL.key_of("what does git branch -D do")
          and CL.key_of("what is 15 percent of 80") != CL.key_of("what is 15 percent of 90"))
    check("a private-turn body never gets a lesson", CL.has_match(Q_TEXT, body={"private": True}) is False
          and CL.has_match(Q_TEXT, body={"temporary": True}) is False and CL.has_match(Q_TEXT))
    check("an old lesson is not used",
          CL.has_match(Q_TEXT, now=__import__("time").time() + (CL.MAX_AGE_DAYS + 1) * 86400) is False)
    check("a different question does not", CL.lookup("what is the capital of france please tell") is None)
    check("a private chat never gets a lesson", CL.lookup(Q_TEXT, body={"private": True}) is None)
    check("the use is counted", CL.stats()["times_used"] == 1)
    check("same question again updates, does not duplicate",
          CL.record(Q_TEXT, A_TEXT + " Newer.")["saved"] and CL.stats()["count"] == 1)

    wired_up()

    # chat door
    for s in ("what cloud lessons do you have", "show my cloud lessons", "how many cloud lessons",
              "do you save cloud answers", "is saving cloud answers on"):
        i = Q._cloud_lessons_prompt(s)
        check(f"door reads {s!r}", i is not None and i.name == "cloud_lessons")
    check("door ignores near misses", all(Q._cloud_lessons_prompt(s) is None for s in
                                          ("what lessons do you have", "turn on the cloud", "forget my notes")))
    r = Q._run_cloud_lessons({})
    check("answer says on and shows the question", "on." in r.reply and "comma" in r.reply, r.reply)
    check("cloud_lessons is read-only, the change is not",
          "cloud_lessons" in Q.READ_ONLY_INTENTS and "cloud_lessons_change" not in Q.READ_ONLY_INTENTS)
    i = Q._cloud_lessons_prompt("forget my cloud lessons")
    check("forget is a change intent", i is not None and i.name == "cloud_lessons_change")
    r = Q._run_cloud_lessons_change({"kind": "forget"})
    check("forget clears them", "Forgot 2" in r.reply and CL.stats()["count"] == 0, r.reply)
    st, b = CL.set_switch(False)
    check("off is instant, no card", CL.is_on() is False and b["card"] is False)
    r = Q._run_cloud_lessons({})
    check("answer says off", "is off" in r.reply, r.reply)

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
