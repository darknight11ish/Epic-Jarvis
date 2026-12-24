"""test_meeting_record.py - meetings recorded by Atlas on the PC (2026-12-20).

    py -3 -B backend/test_meeting_record.py

The owner's pick of 2026-12-20: "record meetings on the PC first". Atlas on the
PC records what the PC plays plus the microphone and sends it through the call
recorder's own three routes with `device: "pc"`. What this proves, with NO
network, NO model and NO real audio:

  1. THE WORDS: the meeting phrases are whole messages only, and none of them
     is a call phrase (so "stop recording" still stops the phone's call).
  2. THE CHAT ANSWER: on the PC it carries `meeting_record` in X-Jarvis-Route;
     on the phone it starts nothing and says where to ask; with the feature
     off a start is refused in words and stopping is still allowed.
  3. THE ROUTE: a start with `device: "pc"` is a meeting (its receipt says so),
     asks the SAME `record_call` card with the MEETING card's words, and a
     refused card keeps no audio.
  4. ONLY THIS PC: the start route refuses `device: "pc"` from another device,
     in plain words, before anything is made on disk.
  5. THE NOTE: `Meetings/YYYY-MM-DD HHMM - Meeting.md`, a "Meeting" heading,
     and the meeting source and consent lines; a call is unchanged.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_call_notes.py", "jarvis_quick.py")

import jarvis_call_notes as C  # noqa: E402

PASSED, FAILED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-meeting-"))
os.environ[C.ROOT_ENV] = str(TMP / "recordings")


def check(name, cond, detail=""):
    ok = bool(cond)
    (PASSED if ok else FAILED).append(name)
    print(f"{'ok   ' if ok else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not ok else ""))


class Yes:
    allowed, outcome, tier, reason = True, "allowed", "ask", ""


class No:
    allowed, outcome, tier, reason = False, "denied", "ask", "the suite said no"


def on():
    C.enabled = lambda: True
    C.settings = lambda: {"enabled": True, "why": ""}


def off():
    C.enabled = lambda: False
    C.settings = lambda: {"enabled": False, "why": ""}


def started_now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def meeting_body() -> dict:
    return {"started_at": started_now(), "sample_rate": 16000, "channels": 1,
            "format": "s16le", "device": "pc"}


# ---- 1. the words -----------------------------------------------------------

def t_the_meeting_phrases_are_whole_messages():
    for phrase in C.MEETING_ARM_PHRASES:
        check(f"{phrase!r} starts a meeting", C.phrase_action(phrase) == "meeting_start",
              C.phrase_action(phrase))
        check(f"{phrase!r} in capitals with a full stop still starts one",
              C.phrase_action(phrase.upper() + ".") == "meeting_start")
    for phrase in C.MEETING_STOP_PHRASES:
        check(f"{phrase!r} stops a meeting", C.phrase_action(phrase) == "meeting_stop",
              C.phrase_action(phrase))
    for longer in ("record this meeting please later", "how do I record a meeting",
                   "I transcribed the meeting yesterday", "meeting"):
        check(f"{longer!r} is the model's", C.phrase_action(longer) is None,
              C.phrase_action(longer))
    calls = set(C.ARM_PHRASES) | set(C.STOP_PHRASES)
    meetings = set(C.MEETING_ARM_PHRASES) | set(C.MEETING_STOP_PHRASES)
    check("no meeting phrase is a call phrase", not (calls & meetings), calls & meetings)
    check("'stop recording' still stops the phone's call",
          C.phrase_action("stop recording") == "stop")


# ---- 2. the chat answer -----------------------------------------------------

def t_the_chat_answer_on_the_pc_carries_the_directive():
    import jarvis_quick as Q
    got = Q.match("record this meeting")
    check("quick match: 'record this meeting' is the meeting_record intent",
          got is not None and got.name == "meeting_record"
          and got.f.get("action") == "start", got)
    on()
    started = Q.run(Q.Intent("meeting_record", {"action": "start"}), None, 0.0,
                    client_surface="hud")
    check("on the PC the answer carries the start directive",
          started is not None and started.meeting_record == {"action": "start"}, started)
    for fact in ("transcri", "note", "microphone", "tell the others"):
        check(f"the start answer says {fact!r}", fact in started.reply.lower(), started.reply)
    check("X-Jarvis-Route carries meeting_record",
          Q.route_fields(started).get("meeting_record") == {"action": "start"},
          Q.route_fields(started))
    check("... and no call_record", "call_record" not in Q.route_fields(started))
    stopped = Q.run(Q.Intent("meeting_record", {"action": "stop"}), None, 0.0,
                    client_surface="hud")
    check("the stop answer carries the stop directive",
          stopped.meeting_record == {"action": "stop"}, stopped)


def t_the_phone_starts_nothing_and_says_where_to_ask():
    import jarvis_quick as Q
    on()
    for action in ("start", "stop"):
        said = Q.run(Q.Intent("meeting_record", {"action": action}), None, 0.0,
                     client_surface="phone")
        check(f"on the phone '{action}' carries NO directive",
              said.meeting_record is None and said.intent == "meeting_record_refused", said)
        check(f"... and names Atlas on the PC ({action})", "on your PC" in said.reply
              or "on the PC" in said.reply, said.reply)
        check(f"... and says nothing changed ({action})",
              "Nothing was" in said.reply, said.reply)


def t_feature_off_refuses_a_start_but_not_a_stop():
    import jarvis_quick as Q
    off()
    refused = Q.run(Q.Intent("meeting_record", {"action": "start"}), None, 0.0,
                    client_surface="hud")
    check("feature off: a start is refused with no directive",
          refused.meeting_record is None and "off on this PC" in refused.reply, refused)
    stopped = Q.run(Q.Intent("meeting_record", {"action": "stop"}), None, 0.0,
                    client_surface="hud")
    check("feature off: stopping still carries its directive (it only narrows)",
          stopped.meeting_record == {"action": "stop"}, stopped)


# ---- 3. the route -----------------------------------------------------------

def t_a_pc_start_is_a_meeting_behind_the_same_card():
    on()
    asked = []

    def gate(action, detail, prompt):
        asked.append((action, detail, prompt))
        return Yes()

    code, out = C.start(meeting_body(), gate=gate)
    check("a start from Atlas on the PC is accepted", code == 200 and out.get("ok"), (code, out))
    receipt = C.read_receipt(out.get("session")) or {}
    check("its receipt says it is a meeting", receipt.get("kind") == "meeting", receipt)
    check("... from the PC", receipt.get("device") == "pc", receipt)
    check("the card is the SAME action as a call", asked and asked[0][0] == C.ACTION, asked)
    check("... with the meeting card's own words", asked and asked[0][2] == C.MEETING_CARD)
    check("... which says nothing leaves this PC",
          "Nothing is sent anywhere" in C.MEETING_CARD)
    check("... and what a no keeps", "no audio is kept" in C.MEETING_CARD)
    code, phone = C.start(dict(meeting_body(), device="phone"), gate=lambda *a: Yes())
    call = C.read_receipt(phone.get("session")) or {}
    check("a phone start is still a call", call.get("kind") == "call", call)


def t_a_refused_meeting_card_records_nothing():
    on()
    code, out = C.start(meeting_body(), gate=lambda *a: No())
    check("a refused meeting card answers 403", code == 403, (code, out))
    session = out.get("session")
    code, chunk = C.chunk({"session": session, "seq": 1, "data_b64": "AAAA"})
    check("... and no chunk is kept for it", code == 409, (code, chunk))


# ---- 4. only this PC --------------------------------------------------------

class _PlainHandler:
    def __init__(self, path, body=b"{}"):
        self.path, self._body, self._sent, self.headers = path, body, [], {}
        self.client_address = ("192.168.1.20", 5000)
        self.connection = type("Conn", (), {"getsockname": lambda s: ("192.168.1.2", 1)})()

    def _send(self, code, payload):
        self._sent.append((code, payload))

    def do_GET(self):
        self._sent.append(("original-GET", self.path))

    def do_POST(self):
        self._sent.append(("original-POST", self.path))


def wrapped(pc: bool):
    class H(_PlainHandler):
        pass
    C.install(H, origin_ok=lambda h: True, token_ok=lambda h: True,
              read_body=lambda h: h._body, from_this_pc=lambda peer, local: pc)
    return H


def t_only_this_pc_may_start_a_meeting():
    on()
    root = Path(os.environ[C.ROOT_ENV])
    before = sorted(p.name for p in root.iterdir()) if root.exists() else []
    other = wrapped(False)(C.START_PATH, json.dumps(meeting_body()).encode())
    other.do_POST()
    check("another device's meeting start is refused with 403",
          other._sent and other._sent[0][0] == 403, other._sent)
    check("... in plain words", other._sent and other._sent[0][1].get("error")
          == C.PC_ONLY_MEETING_REFUSAL, other._sent)
    after = sorted(p.name for p in root.iterdir()) if root.exists() else []
    check("... and nothing was made on disk", before == after, (before, after))
    phone = wrapped(False)(C.START_PATH, json.dumps(dict(meeting_body(), device="phone")).encode())
    saved = C.handle_post
    C.handle_post = lambda route, body: (202, {"ok": True, "state": "waiting"})
    try:
        phone.do_POST()
    finally:
        C.handle_post = saved
    check("a phone's call start from another device still reaches the route",
          phone._sent and phone._sent[0][0] == 202, phone._sent)


# ---- 5. the note ------------------------------------------------------------

def t_the_meeting_note_has_its_own_name_and_words():
    when = dt.datetime(2026, 12, 20, 14, 5).astimezone()
    check("a meeting note goes under Meetings/",
          C.note_name(when, kind="meeting") == "Meetings/2026-12-20 1405 - Meeting.md",
          C.note_name(when, kind="meeting"))
    check("a used name gets ' (2)'",
          C.note_name(when, kind="meeting", taken=["Meetings/2026-12-20 1405 - Meeting.md"])
          == "Meetings/2026-12-20 1405 - Meeting (2).md")
    check("a call note is unchanged", C.note_name(when) == "Calls/2026-12-20 1405 - Call.md")
    lines = [{"start": 1.0, "end": 2.0, "speaker": "You", "text": "Shall we start?"}]
    text = C.render_note(started_at=when, duration_sec=60, lines=lines, speakers=["You"],
                         audio_path="a.wav", session="call_" + "a" * 24, kind="meeting")
    check("the heading says Meeting", "# Meeting - 2026-12-20 14:05" in text, text[:400])
    check("the source says the PC's sound and the microphone",
          "meeting on this PC, the PC's sound and the microphone" in text, text[:600])
    check("the consent line names the others", "tell the others" in text)
    check("the line is kept", "You: Shall we start?" in text)
    call = C.render_note(started_at=when, duration_sec=60, lines=lines, speakers=["You"],
                         audio_path="a.wav", session="call_" + "a" * 24)
    alone = C.render_note(started_at=when, duration_sec=60, lines=lines, speakers=["You"],
                          audio_path="a.wav", session="call_" + "a" * 24, kind="meeting",
                          microphone=False)
    check("with no microphone the note does not claim one",
          "and the microphone" not in alone and "the PC's sound only" in alone, alone[:700])
    check("... and neither does the card",
          "your microphone" not in C.meeting_card(mic=False)
          and "no microphone was found" in C.meeting_card(mic=False), C.meeting_card(mic=False))
    check("with one, the card says it", "your microphone" in C.meeting_card())
    check("the card says it stops on its own", "stops on its own" in C.meeting_card())
    check("a call note keeps its own heading", "# Call - 2026-12-20 14:05" in call)


# ---- 6. the event that wakes the recorder -----------------------------------

class _Bus:
    def __init__(self):
        self.sent = []

    def publish(self, kind, data):
        self.sent.append((kind, data))


def _with_bus():
    import types
    bus = _Bus()
    sys.modules["jarvis_events"] = types.SimpleNamespace(BUS=bus)
    return bus


def t_a_pc_answer_wakes_the_recorder_and_nothing_else_does():
    import jarvis_quick as Q
    on()
    bus = _with_bus()
    Q.run(Q.Intent("meeting_record", {"action": "start"}), None, 0.0, client_surface="hud")
    check("a start on the PC publishes ONE meeting_record event",
          len(bus.sent) == 1 and bus.sent[0][0] == C.MEETING_EVENT, bus.sent)
    check("... carrying only the action and the time",
          bus.sent and set(bus.sent[0][1]) == {"action", "at"}
          and bus.sent[0][1]["action"] == "start", bus.sent)
    bus.sent.clear()
    Q.run(Q.Intent("meeting_record", {"action": "start"}), None, 0.0, client_surface="phone")
    check("the phone publishes nothing", bus.sent == [], bus.sent)
    off()
    Q.run(Q.Intent("meeting_record", {"action": "start"}), None, 0.0, client_surface="hud")
    check("a refused start (feature off) publishes nothing", bus.sent == [], bus.sent)
    Q.run(Q.Intent("meeting_record", {"action": "stop"}), None, 0.0, client_surface="hud")
    check("a stop always publishes (it only narrows)",
          bus.sent and bus.sent[-1][1]["action"] == "stop", bus.sent)
    check("publish_meeting refuses an unknown action", C.publish_meeting("delete") is False)


def t_a_turn_from_another_device_cannot_wake_the_pc():
    import jarvis_quick as Q
    on()
    bus = _with_bus()
    said = Q._run_meeting_record({"action": "start"}, "hud", here=False)
    check("a desktop-looking turn that is not from this PC starts nothing",
          said.meeting_record is None and bus.sent == [], (said, bus.sent))
    check("... and says where to ask", "Atlas on the PC" in said.reply, said.reply)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn) and fn.__module__ == "__main__":
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    import shutil
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
