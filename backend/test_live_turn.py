"""test_live_turn.py - one whole Live turn on the PC (Slice G, G2b).

    python3 backend/test_live_turn.py

What this proves, with every slow/private step stubbed except the network hop
itself, which runs on 127.0.0.1:

  1. THE PATH: a WAV goes into `hear()`, its words into the PC's own
     `/api/chat` with `live: true` AND `provenance: "voice"` (the shape both
     apps send, so the server treats it as a spoken Live turn) and the phone's
     token, its answer into `say()`, and the answer's WAV leaves as the
     design's 64 ms PCM frames.
  2. THE SILENT OUTCOMES ARE SILENT: a voice that is not the owner, and a clip
     that made no words, produce NO answer and NO speech - never a guess.
  3. THE FAILURES ARE PLAIN: no voice engine, no chat, no token -> a plain
     sentence, no half turn.
  4. THE REAL LOOPBACK: a real HTTP server on 127.0.0.1, checked to receive
     the token header, the HUD client header and a message marked `live`, and
     to answer in the OpenAI-style SSE chunks the route really produces.
  5. The frame shape, the WAV header stripping, the shipped list and the base
     twin.

No model, no voice check, no TTS engine, no phone, and no audio ever written
to a file: the stand-ins are plain Python objects.
"""
from __future__ import annotations

import io
import time
import json
import sys
import threading
import traceback
import types
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tools"))
from _where import REPO, SHIPPED, require_shipped  # noqa: E402

require_shipped("jarvis_live.py")

if "jarvis_framework" not in sys.modules:
    fw = types.ModuleType("jarvis_framework")
    fw.CONFIG_DIR = HERE
    fw.LOG_DIR = HERE
    fw.load_framework = lambda: {}
    fw.audit_log = lambda event, detail=None, **k: None
    fw.action_tier = lambda action: "ask"
    sys.modules["jarvis_framework"] = fw

import jarvis_live_turn as T  # noqa: E402

PASSED, FAILED = [], []
SKIPPED = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    SKIPPED.append(why)
    print(f"SKIP {why}")


def make_wav(pcm: bytes, rate: int = T.SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(pcm))
    return buf.getvalue()


class Heard:
    def __init__(self, *, owner=True, text="what time is it"):
        self.owner, self.text = owner, text

    def as_dict(self):
        return {"is_owner": self.owner, "owner": self.owner, "text": self.text}


def with_hooks(*, hear=None, chat=None, say=None):
    old = (T.HEAR, T.CHAT, T.SAY)
    T.forget()
    T.HEAR = hear if hear is not None else (lambda wav: Heard())
    T.CHAT = chat if chat is not None else (
        lambda text, *, token, port, history=None: {"ok": True, "text": "It is nine."})
    T.SAY = say if say is not None else (lambda text: make_wav(b"\x05\x00" * 4096))
    return old


def restore(old):
    T.HEAR, T.CHAT, T.SAY = old


# ---------------------------------------------------------------- checks ----

def t_one_whole_turn_with_stubs():
    old = with_hooks(say=lambda text: make_wav(b"\x07\x00" * 3000))
    try:
        out = T.turn(b"RIFFxx", {"token": "t0ken", "port": 4321, "device": "phone"})
    finally:
        restore(old)
    check("a whole turn returns its answer words",
          out.get("ok") is True and out.get("text") == "It is nine.", out)
    check("the answer leaves as 2,048-byte PCM frames (last one short)",
          [len(f) for f in out.get("speech") or []] == [2048, 2048, 1904],
          [len(f) for f in out.get("speech") or []])
    check("the frames carry the WAV's samples, not its header",
          all(f[:2] == b"\x07\x00" for f in out.get("speech") or []),
          (out.get("speech") or [b""])[0][:4])


def t_not_owner_and_no_words_are_silent():
    old = with_hooks(hear=lambda wav: Heard(owner=False))
    try:
        out = T.turn(b"RIFFxx", {"token": "t", "port": 1})
    finally:
        restore(old)
    check("a voice that is not the owner is silent (no words, no answer)",
          out.get("ok") is True and out.get("not_owner") is True
          and out.get("speech") == [] and not out.get("text"), out)
    old = with_hooks(hear=lambda wav: Heard(text=""))
    try:
        out = T.turn(b"RIFFxx", {"token": "t", "port": 1})
    finally:
        restore(old)
    check("a clip that made no words is silent too",
          out.get("ok") is True and out.get("speech") == []
          and not out.get("not_owner"), out)


def t_failures_are_plain_and_never_half_a_turn():
    old = with_hooks(say=lambda text: None)
    try:
        out = T.turn(b"RIFFxx", {"token": "t", "port": 1})
    finally:
        restore(old)
    check("no text-to-speech engine: a plain sentence, no speech",
          out.get("ok") is False and "voice engine" in str(out.get("why"))
          and out.get("speech") == [], out)
    old = with_hooks(chat=lambda text, *, token, port: {"ok": False, "why": "chat down"})
    try:
        out = T.turn(b"RIFFxx", {"token": "t", "port": 1})
    finally:
        restore(old)
    check("a chat that failed: a plain sentence, no speech",
          out.get("ok") is False and "chat down" in str(out.get("why")), out)
    old = with_hooks()
    try:
        out = T.turn(b"RIFFxx", {})
    finally:
        restore(old)
    check("no token or port: it refuses instead of linking itself",
          out.get("ok") is False and "lost the link" in str(out.get("why")), out)


def t_wav_and_frames_helpers():
    pcm = bytes(range(256)) * 8
    check("pcm_from_wav strips a real mono 16-bit WAV's header",
          T.pcm_from_wav(make_wav(pcm)) == pcm)
    check("raw PCM is passed through untouched",
          T.pcm_from_wav(b"\x01\x02\x03") == b"\x01\x02\x03")
    check("a damaged RIFF file is refused, not guessed at",
          T.pcm_from_wav(b"RIFF" + b"\x00" * 40) == b"")
    frames = T.speech_frames(b"\x00\x00" * 3000)
    check("frames are 2,048 bytes and the last one is the remainder",
          [len(f) for f in frames] == [2048, 2048, 1904], [len(f) for f in frames])


class _ChatHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    seen = {}

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        _ChatHandler.seen = {
            "path": self.path,
            "token": self.headers.get("X-Jarvis-Token"),
            "client": self.headers.get("X-Jarvis-Client"),
            "surface": self.headers.get("X-Jarvis-Surface"),
            "live": (body.get("messages") or [{}])[0].get("live"),
            "provenance": (body.get("messages") or [{}])[0].get("provenance"),
            "text": (body.get("messages") or [{}])[0].get("content"),
            "stream": body.get("stream"),
        }
        if self.path != "/api/chat" or not _ChatHandler.seen["token"]:
            self.send_response(401)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        for line in (
            'data: {"choices":[{"delta":{"content":"It is "}}]}',
            'data: {"choices":[{"delta":{"content":"nine."}}]}',
            'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}',
            "data: [DONE]",
        ):
            self.wfile.write((line + "\n\n").encode("utf-8"))
        self.wfile.flush()


def t_the_real_loopback_chat_call():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _ChatHandler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        out = T.ask_pc("what time is it", token="phone-token", port=port)
        seen = _ChatHandler.seen
    finally:
        httpd.shutdown()
        httpd.server_close()
    check("the PC's own chat route is asked over 127.0.0.1",
          seen.get("path") == "/api/chat", seen)
    check("it carries the phone's token and the HUD client header",
          seen.get("token") == "phone-token" and seen.get("client") == "hud", seen)
    check("it says the turn came from the phone (X-Jarvis-Surface), so the PC's "
          "device-aware answers use the phone's wording",
          seen.get("surface") == "phone", seen)
    check("the message is marked live and asks for the streaming answer",
          seen.get("live") is True and seen.get("stream") is True
          and seen.get("text") == "what time is it", seen)
    check("...and it is marked as SPOKEN too, the shape both apps send "
          "(live without provenance is not a Live turn - jarvis_agent._TurnWatch)",
          seen.get("provenance") == "voice", seen)
    check("the SSE chunks are joined into the answer",
          out.get("ok") is True and out.get("text") == "It is nine.", out)


def t_a_24khz_answer_becomes_16khz_frames():
    # The voice engine makes 24 kHz audio (jarvis_voices.SAMPLE_RATE); the stream's
    # frames are 16 kHz. Cut as-is they would play at two thirds speed.
    import array, math
    n24 = 24000  # one second
    tone = array.array("h", [int(8000 * math.sin(2 * math.pi * 440 * i / 24000)) for i in range(n24)])
    pcm = T.pcm_from_wav(make_wav(tone.tobytes(), rate=24000))
    check("one second at 24 kHz comes out as one second at 16 kHz (32,000 bytes)",
          abs(len(pcm) - 32000) <= 4, len(pcm))
    out = array.array("h"); out.frombytes(pcm)
    # a 440 Hz tone has about 440 rising zero crossings a second whatever the rate
    rises = sum(1 for a, b in zip(out, out[1:]) if a < 0 <= b)
    check("the pitch is kept (about 440 rising crossings, not 293)", 430 <= rises <= 450, rises)
    check("a rate nobody makes speech at is refused",
          T.pcm_from_wav(make_wav(b"\x01\x00" * 400, rate=1000)) == b"")
    old = with_hooks(say=lambda text: make_wav(tone.tobytes(), rate=24000))
    try:
        res = T.turn(b"RIFFxx", {"token": "t", "port": 1})
    finally:
        restore(old)
    check("a whole turn with a 24 kHz voice sends about one second of frames",
          abs(sum(len(f) for f in res.get("speech") or []) - 32000) <= 4, res.get("ok"))


def t_a_live_session_remembers_its_last_turns():
    T.forget()
    seen = []

    def chat(text, *, token, port, history=None):
        seen.append((text, list(history or [])))
        return {"ok": True, "text": "Answer to " + text}

    old = with_hooks(chat=chat)
    try:
        for q in ("first question", "and the second"):
            T.HEAR = (lambda wav, q=q: Heard(text=q))
            T.turn(b"RIFFxx", {"token": "t", "port": 1, "device": "phone"})
        T.HEAR = lambda wav: Heard(text="other phone")
        T.turn(b"RIFFxx", {"token": "t", "port": 1, "device": "other"})
    finally:
        restore(old)
        T.forget()
    check("the first turn is sent with no history", seen[0][1] == [], seen[0])
    check("the second turn carries the first question and its answer, in order",
          seen[1][1] == [{"role": "user", "content": "first question"},
                         {"role": "assistant", "content": "Answer to first question"}], seen[1])
    check("another device starts clean", seen[2][1] == [], seen[2])
    T._remember("d", "q0", "a0", now=0.0)
    for i in range(10):
        T._remember("d", f"q{i+1}", f"a{i+1}", now=1.0)
    kept = T._history_for("d", now=2.0)
    check("only the newest six turns are kept",
          len(kept) == 12 and kept[0]["content"] == "q5" and kept[-1]["content"] == "a10", kept[:1])
    check("a session that went quiet is forgotten", T._history_for("d", now=2.0 + T.HISTORY_IDLE_S + 1) == [])
    T.forget()
    T._remember("d", "x" * 5000, "y", now=0.0)
    check("one long message is cut", len(T._history_for("d", now=1.0)[0]["content"]) == T.HISTORY_CHARS)
    T.forget()


def t_side_talk_and_failures_are_not_remembered():
    T.forget()
    old = with_hooks(chat=lambda text, *, token, port, history=None:
                     {"ok": False, "why": "chat down"})
    try:
        T.turn(b"RIFFxx", {"token": "t", "port": 1, "device": "phone"})
    finally:
        restore(old)
    check("a failed turn is not remembered", T._history_for("phone") == [])
    T.forget()


class _HangHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(n)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            for _ in range(200):          # keep-alive lines forever, never an answer
                self.wfile.write(b": keepalive\n\n")
                self.wfile.flush()
                time.sleep(0.05)
        except Exception:
            pass


def t_a_hung_model_is_given_up_on_even_with_keepalives():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _HangHandler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        t0 = time.monotonic()
        out = T.ask_pc("hello", token="t", port=port, deadline=0.5)
        took = time.monotonic() - t0
    finally:
        httpd.shutdown()
        httpd.server_close()
    check("the turn ends at its deadline with a plain sentence",
          out.get("ok") is False and out.get("why") == T.WORDS["too_long"], out)
    check("...and quickly, not after the 15 minutes it used to allow", took < 5, took)
    check("the whole-answer limit is three minutes and one read may wait a minute",
          T.CHAT_DEADLINE_S == 180.0 and T.CHAT_TIMEOUT_S == 60.0)


def t_history_goes_in_front_of_the_live_message():
    seen = {}

    class H(_ChatHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            seen["body"] = json.loads(self.rfile.read(n) or b"{}")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(b'data: {"choices":[{"delta":{"content":"ok"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n')
            self.wfile.flush()

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        T.ask_pc("and that one?", token="t", port=httpd.server_address[1],
                 history=[{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}])
    finally:
        httpd.shutdown()
        httpd.server_close()
    msgs = seen["body"]["messages"]
    check("earlier turns come first and carry no live mark",
          [m["role"] for m in msgs] == ["user", "assistant", "user"]
          and not msgs[0].get("live") and not msgs[1].get("live"), msgs)
    check("only the newest question is marked live and spoken",
          msgs[-1].get("live") is True and msgs[-1].get("provenance") == "voice"
          and msgs[-1]["content"] == "and that one?", msgs)



def t_shipped_list_and_base_twin():
    check("the turn module is in the SHIPPED list", "jarvis_live_turn.py" in SHIPPED,
          "add it to backend/_where.py AND scripts/apply-patches.ps1 $SHIPPED")
    check("the published base carries the module file",
          (REPO / "jarvis-backend" / "jarvis_live_turn.py").is_file())
    check("the turn module has no logger and no audit channel",
          not any(hasattr(T, n) for n in ("logging", "audit_log", "_audit")))


def _sse_server(pieces, pause=0.0, then_drop=False):
    """A fake chat route that sends `pieces` one by one, `pause` seconds apart."""
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(n)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Connection", "close")
            self.end_headers()
            for piece in pieces:
                data = json.dumps({"choices": [{"delta": {"content": piece}}]})
                try:
                    self.wfile.write(("data: " + data + "\n\n").encode("utf-8"))
                    self.wfile.flush()
                except OSError:
                    return
                time.sleep(pause)
            if not then_drop:
                try:
                    self.wfile.write(b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n')
                    self.wfile.write(b"data: [DONE]\n\n")
                    self.wfile.flush()
                except OSError:
                    pass   # the reader already had its last sentence and hung up

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def t_sentences_split_as_the_answer_arrives():
    got = list(T.sentences(iter(["It is nine. And ", "3.5 degrees", "! Ok", "ay"])))
    check("sentences end at . ! ? and a decimal never splits one",
          got == ["It is nine.", "And 3.5 degrees!", "Okay"], got)
    got = list(T.sentences(iter(["Well, that depends on what you mean by that, so tell me. Done."])))
    check("only the FIRST piece may end at a long-enough comma",
          got == ["Well, that depends on what you mean by that,", "so tell me.", "Done."], got)
    check("short first clause does not end at its comma",
          list(T.sentences(iter(["Yes, sure. Ok."]))) == ["Yes, sure.", "Ok."])
    check("nothing is dropped: the joined pieces equal the whole answer",
          " ".join(T.sentences(iter(["A b. C d? ", "E f"]))) == "A b. C d? E f")


def t_sound_starts_after_the_first_sentence():
    httpd = _sse_server(["First one. ", "Second one. ", "Third."], pause=0.3)
    port = httpd.server_address[1]
    said = []

    def say(text):
        said.append((text, time.monotonic()))
        return make_wav(b"\x05\x00" * 100)

    old = (T.HEAR, T.CHAT, T.SAY)
    T.forget()
    T.HEAR, T.CHAT, T.SAY = (lambda wav: Heard()), None, say
    try:
        t0 = time.monotonic()
        out = T.turn(b"RIFFxx", {"token": "t", "port": port, "device": "phone"})
        returned = time.monotonic() - t0
        check("the turn is answered after the FIRST sentence, not the whole answer",
              out.get("ok") is True and out.get("text") == "First one."
              and returned < 0.7 and len(said) == 1, (out.get("text"), returned, said))
        frames = list(out["speech"])
        check("every sentence is spoken, in order",
              [t for t, _ in said] == ["First one.", "Second one.", "Third."], said)
        check("frames from all three sentences arrive", len(frames) == 3, len(frames))
        check("the whole spoken answer is remembered for the next turn",
              T._history_for("phone")[-1]["content"] == "First one. Second one. Third.",
              T._history_for("phone"))
    finally:
        T.HEAR, T.CHAT, T.SAY = old
        T.forget()
        httpd.shutdown()
        httpd.server_close()


def t_a_chat_that_dies_midway_ends_the_speech_where_it_got_to():
    httpd = _sse_server(["First one. ", "Second"], then_drop=True)
    port = httpd.server_address[1]
    old = (T.HEAR, T.CHAT, T.SAY)
    T.forget()
    T.HEAR, T.CHAT, T.SAY = (lambda wav: Heard()), None, (lambda t: make_wav(b"\x05\x00" * 100))
    try:
        out = T.turn(b"RIFFxx", {"token": "t", "port": port, "device": "phone"})
        frames = list(out["speech"])
        check("a dropped connection after sentence one still speaks what it has",
              out.get("ok") is True and len(frames) >= 1, out.get("ok"))
    finally:
        T.HEAR, T.CHAT, T.SAY = old
        T.forget()
        httpd.shutdown()
        httpd.server_close()


def t_streaming_failures_before_any_sound_are_still_plain_refusals():
    old = (T.HEAR, T.CHAT, T.SAY)
    T.forget()
    T.HEAR, T.CHAT, T.SAY = (lambda wav: Heard()), None, (lambda t: None)
    httpd = _sse_server(["Hello there. "])
    try:
        out = T.turn(b"RIFFxx", {"token": "t", "port": httpd.server_address[1]})
        check("no voice engine: a plain refusal, nothing spoken",
              out.get("ok") is False and "voice engine" in str(out.get("why")), out)
        out = T.turn(b"RIFFxx", {"token": "t", "port": 1})
        check("no chat route at all: a plain refusal",
              out.get("ok") is False and out.get("speech") == [], out)
    finally:
        T.HEAR, T.CHAT, T.SAY = old
        T.forget()
        httpd.shutdown()
        httpd.server_close()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn) and fn.__module__ == "__main__":
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
