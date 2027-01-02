"""Gemini's free Live voice, relayed through the PC (jarvis_live_gemini.py).

    python3 backend/test_live_gemini.py

PROVES (the owner's pick of 2026-12-19, and the five rules):
  1. nothing is sent unless the voice setting is Gemini's, Lockdown is off,
     the free tier has not run out and a key is saved; each refusal keeps
     the PC's own voice and says why in plain words;
  2. the card: "each_time" asks every start, "once_per_session" asks once and
     then not again that session, "standing" does not ask; a refused card
     opens no connection at all;
  3. the key goes only to the pinned host, in the x-goog-api-key header,
     never in the address;
  4. the handshake: a wrong Sec-WebSocket-Accept is refused; 429 marks the
     free tier used up (until its Retry-After); 401/403 says the key was
     refused;
  5. the setup carries NO tools, the fixed instruction and both transcripts,
     and asks for proactive audio only when speak-up is not "never";
  6. frames: client frames are masked; server fragments are joined; a ping
     is answered; a close with a quota reason marks the tier used up;
  7. the privacy guard: once Google's transcript of what it heard trips the
     PC's check, the microphone stops for that turn, Google's reply for that
     turn is dropped, and the caller is told to answer on the PC; the next
     turn is relayed again;
  8. Google's audio, transcripts, interruptions and goAway become plain events;
  9. the command line saves and forgets the key through the store, never
     echoes it, and the status never carries it;
 10. the twins are identical.

Hermetic: a fake socket stands in for Google; no network, no real key.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRATCH = Path(tempfile.mkdtemp(prefix="jarvis-live-gemini-"))
for k in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[k] = str(SCRATCH)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))

import jarvis_live_cloud as LC  # noqa: E402
import jarvis_live_gemini as LG  # noqa: E402

# Batch 2 (2027-01-02): as shipped every cloud send asks with a tap
# (test_live_cloud_approval.py). The other approval choices are kept for the one
# cloud switch, and the checks below that use them switch them on.
LC.EVERY_SEND_ASKS = False

FAILED, PASSED = [], []
KEY = "AIzaFAKE-test-key-0123456789"
SESSION = "live-session-1"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def clean(**settings):
    for f in (LC.SETTINGS_FILE, LC.SESSIONS_FILE, LC.USED_UP_FILE):
        try:
            (SCRATCH / f).unlink()
        except FileNotFoundError:
            pass
    rows = dict(LC.DEFAULTS)
    rows.update(settings)
    (SCRATCH / LC.SETTINGS_FILE).write_text(json.dumps(rows), encoding="utf-8")
    # The egress gate (2026-12-25) needs the standing cloud switch on.
    (SCRATCH / "escalate-cloud.json").write_text('{"on": true}', encoding="utf-8")


# ---------------------------------------------------------------------------
#   A fake Google
# ---------------------------------------------------------------------------

def server_frame(opcode, payload, fin=True):
    n = len(payload)
    head = bytes([(0x80 if fin else 0) | opcode])
    if n < 126:
        head += bytes([n])
    elif n < 65536:
        head += bytes([126]) + struct.pack("!H", n)
    else:
        head += bytes([127]) + struct.pack("!Q", n)
    return head + payload


def js(doc):
    return server_frame(0x1, json.dumps(doc).encode())


def decode_client(buf):
    """Every client frame in `buf`, unmasked: [(opcode, masked, payload)]."""
    out, i = [], 0
    while i < len(buf):
        b0, b1 = buf[i], buf[i + 1]
        i += 2
        n = b1 & 0x7F
        if n == 126:
            n = struct.unpack("!H", buf[i:i + 2])[0]
            i += 2
        elif n == 127:
            n = struct.unpack("!Q", buf[i:i + 8])[0]
            i += 8
        masked = bool(b1 & 0x80)
        mask = buf[i:i + 4] if masked else b"\0\0\0\0"
        i += 4 if masked else 0
        data = bytes(b ^ mask[j % 4] for j, b in enumerate(buf[i:i + n]))
        i += n
        out.append((b0 & 0x0F, masked, data))
    return out


class FakeGoogle:
    def __init__(self, *, status=101, retry_after=None, bad_accept=False, after_setup=b"",
                 reply_setup=True):
        self.status, self.retry_after, self.bad_accept = status, retry_after, bad_accept
        self.after_setup, self.reply_setup = after_setup, reply_setup
        self.request = b""
        self.client = b""
        self.inbox = b""
        self.handshook = False
        self.opened = 0
        self.closed = False

    def opener(self, timeout):
        self.opened += 1
        return self

    def sendall(self, data):
        if not self.handshook:
            self.request += data
            if b"\r\n\r\n" in self.request:
                self.handshook = True
                key = [ln.split(b":", 1)[1].strip() for ln in self.request.split(b"\r\n")
                       if ln.lower().startswith(b"sec-websocket-key:")][0].decode()
                if self.status != 101:
                    extra = (f"Retry-After: {self.retry_after}\r\n" if self.retry_after else "")
                    self.inbox += f"HTTP/1.1 {self.status} No\r\n{extra}\r\n".encode()
                    return
                acc = "wrong" if self.bad_accept else LG.accept_for(key)
                self.inbox += ("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                               f"Connection: Upgrade\r\nSec-WebSocket-Accept: {acc}\r\n\r\n").encode()
            return
        self.client += data
        frames = decode_client(self.client)
        if (self.reply_setup and frames and frames[0][0] == 0x1
                and b'"setup"' in frames[0][2] and not getattr(self, "_set", False)):
            self._set = True
            self.inbox += js({"setupComplete": {}}) + self.after_setup

    def recv(self, n):
        if not self.inbox:
            return b""
        out, self.inbox = self.inbox[:n], self.inbox[n:]
        return out

    def close(self):
        self.closed = True

    def frames(self):
        return decode_client(self.client)

    def jsons(self):
        return [json.loads(p) for op, _m, p in self.frames() if op == 0x1]


class Verdict:
    def __init__(self, allowed):
        self.allowed = allowed
        self.outcome = "approved" if allowed else "denied"


class Gate:
    def __init__(self, allowed=True):
        self.allowed, self.calls = allowed, []

    def __call__(self, action, detail, prompt):
        self.calls.append((action, detail, prompt))
        return Verdict(self.allowed)


def voice(google, *, gate=None, key=KEY, private=lambda t: "", lockdown=lambda: False):
    return LG.GeminiVoice(opener=google.opener, read_key=lambda: key,
                          gate_check=gate or Gate(), stays_here=private,
                          lockdown=lockdown)


def audio_doc(pcm=b"\x01\x00" * 4):
    return {"serverContent": {"modelTurn": {"parts": [{"inlineData": {
        "mimeType": "audio/pcm;rate=24000", "data": base64.b64encode(pcm).decode()}}]}}}


# ---------------------------------------------------------------------------

def test_refusals():
    clean()
    g = FakeGoogle()
    r = voice(g).start(SESSION)
    check("1. voice still 'local': nothing opened, the PC's voice stays",
          not r["ok"] and r["fallback"] and g.opened == 0 and r["said"] == LG.WORDS["not_chosen"])
    clean(voice="gemini_free", approval="standing")
    r = voice(g, lockdown=lambda: True).start(SESSION)
    check("1. Lockdown refuses", not r["ok"] and g.opened == 0 and r["said"] == LG.WORDS["lockdown"])
    r = voice(g, lockdown=lambda: None).start(SESSION)
    check("1. an unknown Lockdown state fails closed", not r["ok"] and r["said"] == LG.WORDS["no_check"])
    r = voice(g, key="").start(SESSION)
    check("1. no key: says where to make one and how to save it",
          not r["ok"] and g.opened == 0 and LG.KEYS_FROM in r["said"] and "save-key" in r["said"])
    r = voice(g, key=None).start(SESSION)
    check("1. an unreadable key store refuses", not r["ok"] and r["said"] == LG.WORDS["key_unreadable"])
    LC.note_used_up(LG.USED_UP_ID, retry_after=3600)
    r = voice(g).start(SESSION)
    check("1. a used-up free tier is skipped", not r["ok"] and g.opened == 0 and "run out" in r["said"])


def test_card():
    clean(voice="gemini_free", approval="each_time")
    gate = Gate(False)
    g = FakeGoogle()
    r = voice(g, gate=gate).start(SESSION)
    check("2. a refused card opens nothing", not r["ok"] and r["card"] and g.opened == 0
          and gate.calls and gate.calls[0][0] == LG.ACTION)
    text = gate.calls[0][1]["text"]
    check("2. the card says what goes, to whom, and the free tier's terms",
          LG.HOST in text and "people may read it" in text and "never sent" in text)
    gate = Gate(True)
    for _ in range(2):
        voice(FakeGoogle(), gate=gate).start(SESSION)
    check("2. each_time asks every start", len(gate.calls) == 2)
    clean(voice="gemini_free", approval="once_per_session")
    gate = Gate(True)
    a = voice(FakeGoogle(), gate=gate).start(SESSION)
    b = voice(FakeGoogle(), gate=gate).start(SESSION)
    c = voice(FakeGoogle(), gate=gate).start("another-session")
    check("2. once_per_session asks once per session", a["ok"] and b["ok"] and c["ok"]
          and len(gate.calls) == 2 and a["card"] and not b["card"])
    clean(voice="gemini_free", approval="standing")
    gate = Gate(True)
    r = voice(FakeGoogle(), gate=gate).start(SESSION)
    check("2. standing does not ask", r["ok"] and not gate.calls and not r["card"])


def test_key_and_handshake():
    clean(voice="gemini_free", approval="standing")
    g = FakeGoogle()
    r = voice(g).start(SESSION)
    first = g.request.split(b"\r\n")[0].decode()
    check("3. opened, at the pinned path, with no key in the address",
          r["ok"] and first == f"GET {LG.WS_PATH} HTTP/1.1" and KEY not in first)
    check("3. the key rides only in the x-goog-api-key header, to the pinned host",
          f"{LG.KEY_HEADER}: {KEY}".encode() in g.request
          and f"Host: {LG.HOST}".encode() in g.request
          and g.request.count(KEY.encode()) == 1 and KEY.encode() not in g.client)
    check("3. the pinned host is Google's Generative Language API",
          LG.HOST == "generativelanguage.googleapis.com" and LG.PORT == 443)
    r = voice(FakeGoogle(bad_accept=True)).start(SESSION)
    check("4. a wrong accept answer is refused", not r["ok"] and r["said"] == LG.WORDS["unreachable"])
    r = voice(FakeGoogle(status=401)).start(SESSION)
    check("4. 401 says the key was refused", not r["ok"] and r["said"] == LG.WORDS["bad_key"])
    r = voice(FakeGoogle(status=429, retry_after=120)).start(SESSION)
    until = LC.used_up_until(LG.USED_UP_ID)
    check("4. 429 marks the free tier used up until its Retry-After",
          not r["ok"] and until is not None and 60 < until - __import__("time").time() <= 121)
    clean(voice="gemini_free", approval="standing")
    r = voice(FakeGoogle(reply_setup=False)).start(SESSION)
    check("4. no setupComplete: the PC's voice stays", not r["ok"] and r["said"] == LG.WORDS["no_setup"])


def test_setup():
    clean(voice="gemini_free", approval="standing")
    g = FakeGoogle()
    voice(g).start(SESSION)
    setup = g.jsons()[0]["setup"]
    check("5. the setup carries no tools and the fixed instruction",
          "tools" not in setup and setup["systemInstruction"]["parts"][0]["text"] == LG.INSTRUCTION)
    check("5. audio answers and both transcripts",
          setup["generationConfig"]["responseModalities"] == ["AUDIO"]
          and "inputAudioTranscription" in setup and "outputAudioTranscription" in setup)
    check("5. speak-up 'never' asks for no proactive audio", "proactivity" not in setup)
    clean(voice="gemini_free", approval="standing", speak_up="pauses")
    g = FakeGoogle()
    voice(g).start(SESSION)
    check("5. speak-up on asks for proactive audio",
          g.jsons()[0]["setup"].get("proactivity") == {"proactiveAudio": True})
    check("5. the model name is the one setting's",
          g.jsons()[0]["setup"]["model"] == "models/" + LC.GEMINI_FREE["model"])


def test_frames():
    check("6. client frames are masked (short, medium, long)",
          all(decode_client(LG.encode_frame(0x2, b"x" * n))[0][1:] == (True, b"x" * n)
              for n in (5, 300, 70000)))
    clean(voice="gemini_free", approval="standing")
    payload = json.dumps(audio_doc()).encode()
    frag = (server_frame(0x1, payload[:10], fin=False) + server_frame(0x9, b"hi")
            + server_frame(0x0, payload[10:]))
    g = FakeGoogle(after_setup=frag)
    v = voice(g)
    v.start(SESSION)
    ev = next(v.events())
    check("6. fragments are joined (a ping between them)", ev["t"] == "audio" and ev["rate"] == 24000)
    check("6. the ping is answered with a pong",
          any(op == 0xA and data == b"hi" for op, _m, data in g.frames()))
    clean(voice="gemini_free", approval="standing")
    close = server_frame(0x8, struct.pack("!H", 1011) + b"RESOURCE_EXHAUSTED: quota")
    g = FakeGoogle(after_setup=close)
    v = voice(g)
    v.start(SESSION)
    evs = list(v.events())
    check("6. a close with a quota reason ends the relay and marks the tier used up",
          evs[-1]["t"] == "ended" and evs[-1]["fallback"]
          and LC.used_up_until(LG.USED_UP_ID) is not None and g.closed)


def test_privacy_guard():
    clean(voice="gemini_free", approval="standing")
    g = FakeGoogle()
    v = voice(g, private=lambda t: "it touches something private" if "email" in t else "")
    v.start(SESSION)
    check("7. the microphone goes while nothing is private", v.send_audio(b"\0\0" * 100))
    out = v.handle({"serverContent": {"inputTranscription": {"text": "read my "}}})
    check("7. what Google heard is shown", out == [{"t": "heard", "text": "read my "}])
    out = v.handle({"serverContent": {"inputTranscription": {"text": "email"}}})
    check("7. private: the caller is told to answer here",
          out and out[0]["t"] == "private" and out[0]["said"] == LG.WORDS["private"])
    check("7. private: the microphone stream is ended at once",
          g.jsons()[-1] == LG.AUDIO_END)
    sent = len(g.frames())
    check("7. private: no more microphone for that turn",
          not v.send_audio(b"\0\0" * 100) and len(g.frames()) == sent)
    out = v.handle(audio_doc()) + v.handle({"serverContent": {"outputTranscription": {"text": "Sure"}}})
    check("7. private: Google's reply for that turn is dropped", out == [])
    out = v.handle({"serverContent": {"turnComplete": True}})
    check("7. the turn ends", out == [{"t": "turn_done"}])
    check("7. the next turn is relayed again", v.send_audio(b"\0\0" * 10)
          and v.handle(audio_doc())[0]["t"] == "audio")


def test_events():
    evs = LG.parse_server({"serverContent": {"interrupted": True}})
    check("8. an interruption is an event", evs == [{"t": "interrupted"}])
    evs = LG.parse_server({"goAway": {"timeLeft": "12.5s"}})
    check("8. goAway says how long is left", evs == [{"t": "go_away", "seconds": 12.5}])
    evs = LG.parse_server({"serverContent": {"modelTurn": {"parts": [
        {"inlineData": {"mimeType": "image/png", "data": "AAAA"}}, {"text": "x"}]}}})
    check("8. anything but PCM audio is ignored", evs == [])
    check("8. junk is no event", LG.parse_server("nope") == [] and LG.parse_server(None) == [])
    ev = LG.parse_server({"serverContent": {"outputTranscription": {"text": "Hello"}}})
    check("8. what Gemini said is a transcript event", ev == [{"t": "said", "text": "Hello"}])


class Store:
    def __init__(self):
        self.value = None

    def read(self):
        return self.value

    def write(self, v):
        self.value = v

    def delete(self):
        self.value = None
        return True


def test_cli_and_status():
    st = Store()
    LG._store = lambda: st
    lines = []
    rc = LG._main(["save-key"], ask_secret=lambda prompt: KEY, out=lines.append)
    check("9. save-key stores the key and never echoes it",
          rc == 0 and st.value == KEY and not any(KEY in ln for ln in lines))
    rc = LG._main(["save-key"], ask_secret=lambda prompt: "a b", out=lines.append)
    check("9. a key with a space is refused", rc == 1 and st.value == KEY)
    clean(voice="gemini_free")
    s = LG.status()
    check("9. status says ready, not wired, and never carries the key",
          s["key_saved"] is True and s["ready"] and s["wired"] is False
          and KEY not in json.dumps(s))
    check("9. jarvis_live_cloud's state reads the same status",
          LC.gemini_voice_status()["key_saved"] is True)
    rc = LG._main(["forget-key"], out=lines.append)
    check("9. forget-key removes it", rc == 0 and st.value is None and LG.key_saved() is False)
    check("9. a bad command prints the usage", LG._main(["nope"], out=lines.append) == 2)


def test_twins():
    for name in ("jarvis_live_gemini.py", "jarvis_live_cloud.py"):
        a = (HERE / name).read_bytes()
        b = (HERE.parent / "jarvis-backend" / name).read_bytes()
        check(f"10. {name} and its twin are identical",
              hashlib.sha256(a).digest() == hashlib.sha256(b).digest())


def main():
    for t in (test_refusals, test_card, test_key_and_handshake, test_setup, test_frames,
              test_privacy_guard, test_events, test_cli_and_status, test_twins):
        try:
            t()
        except Exception:                                       # noqa: BLE001
            FAILED.append(t.__name__)
            print(f"FAIL  {t.__name__} raised\n{traceback.format_exc()}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
