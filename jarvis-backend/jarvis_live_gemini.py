#!/usr/bin/env python3
"""jarvis_live_gemini.py - Gemini's free Live voice, relayed through this PC.

THE OWNER'S PICK (2026-12-19, "I want all of these built as options"): one of
Atlas Live's four free cloud routes is Gemini's own Live voice - Google hears
the owner and answers in its own voice, full duplex, with its own
interruptions. The setting is `jarvis_live_cloud`'s `voice` (local /
gemini_free); this module is the relay that setting names.

WHAT LEAVES THE PC, AND WHAT NEVER DOES.
  * Leaves: the owner's speech in THIS Live session, as 16 kHz PCM, to
    generativelanguage.googleapis.com and nowhere else, after the card
    (below). On Google's free tier Google may use it to improve its products
    and people may read it; the card says so in those words.
  * Never leaves: memory, email, files, passwords, settings, chat history.
    Gemini is opened with NO tools, NO memory and a fixed instruction, so it
    has nothing of the owner's to read. A question that touches something
    private is answered HERE: the PC reads Gemini's own transcript of what it
    heard, and the moment its privacy check trips it stops sending the
    microphone for that turn, drops Gemini's reply for that turn, and tells
    the caller to answer on this PC (the `private` event).
  * The key: the owner's own Google AI Studio key, in Windows Credential
    Manager (`KEY_TARGET`), saved from the command line only (no route can
    carry it), never logged, sent only to `HOST` in the `x-goog-api-key`
    header - never in the address, so no log line can hold it.

THE CARD. Raised under `ACTION` (`live_cloud_voice`, tier "ask", a risky
approval: what is said cannot be unsaid). `jarvis_live_cloud`'s `approval`
setting decides how often: `each_time` = one card every time Gemini's voice is
opened; `once_per_session` = one card per Live session (the "yes for this
session" grant); `standing` = the owner's own standing yes, no card. Lockdown
always refuses. A free tier that has run out is skipped until its retry time
or the owner's next midnight, and Live stays on the PC's own voice.

WHY A HAND-ROLLED CLIENT. The backend is stdlib-only (the same reason
`jarvis_live_stream.py` hand-rolls the server side). This is the client half:
TLS to the one pinned host, the RFC 6455 handshake with its accept check,
masked frames, fragments joined, ping answered, close read.

NOT WIRED YET, SAID PLAINLY. Nothing opens this relay during a Live turn yet:
it still has to be plugged into the phone's Live stream.
`jarvis_live_cloud.gemini_voice_status()` reports what is ready.

Command line (on the PC, for the owner):
    py -3 jarvis_live_gemini.py save-key     paste the key; it does not show
    py -3 jarvis_live_gemini.py forget-key
    py -3 jarvis_live_gemini.py status
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import socket
import ssl
import struct
import sys
import time
from typing import Callable, Iterator, Optional

HOST = "generativelanguage.googleapis.com"
PORT = 443
WS_PATH = ("/ws/google.ai.generativelanguage.v1beta.GenerativeService."
           "BidiGenerateContent")
KEY_HEADER = "x-goog-api-key"
KEY_TARGET = "Jarvis Backend/Google Gemini API key"
KEYS_FROM = "https://aistudio.google.com/apikey"
ACTION = "live_cloud_voice"
#: The id `jarvis_live_cloud.note_used_up` keeps this free tier's "ran out" under.
USED_UP_ID = "gemini_free"

IN_RATE = 16000
OUT_RATE = 24000
IN_MIME = f"audio/pcm;rate={IN_RATE}"
#: One microphone send is at most this many bytes (2 s of 16 kHz int16).
MAX_SEND_BYTES = IN_RATE * 2 * 2
#: A single message from Google is never allowed to grow past this.
MAX_MESSAGE_BYTES = 4 * 1024 * 1024
SETUP_WAIT_S = 10.0
CONNECT_TIMEOUT_S = 10.0
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

INSTRUCTION = (
    "You are Atlas, a friendly voice assistant speaking with one person. Keep "
    "answers short and easy to listen to. You have no tools, and you cannot "
    "see their files, email, calendar, memory, passwords, accounts or "
    "settings. If they ask about any of those, say in one short sentence that "
    "Atlas will answer that one on their PC.")

_KEY_RE = re.compile(r"^[\x21-\x7e]{8,300}$")

WORDS = {
    "not_chosen": ("Gemini's free Live voice is not chosen, so Live keeps your "
                   "PC's own voice."),
    "lockdown": "Lockdown is on, so nothing from Live goes to the cloud.",
    "no_check": ("This PC could not run its privacy checks, so Live keeps your "
                 "PC's own voice."),
    "no_key": ("There is no Gemini key on this PC yet. Make one at "
               f"{KEYS_FROM}, then on the PC run: py -3 jarvis_live_gemini.py "
               "save-key"),
    "key_unreadable": ("This PC could not read its saved Gemini key, so Live "
                       "keeps your PC's own voice."),
    "refused_card": "Not sent. Live keeps your PC's own voice.",
    "bad_key": ("Google refused the saved Gemini key. Make a new one at "
                f"{KEYS_FROM} and save it again on the PC."),
    "unreachable": ("Gemini's Live voice could not be reached, so Live keeps "
                    "your PC's own voice."),
    "no_setup": ("Gemini's Live voice did not answer in time, so Live keeps "
                 "your PC's own voice."),
    "private": "That one touches something private, so Atlas answers it on your PC.",
    "ended": "Gemini's Live voice ended, so Live is back on your PC's own voice.",
}


def used_up_words(until: float) -> str:
    when = time.strftime("%H:%M", time.localtime(until))
    return (f"Gemini's free Live voice has run out for now (until about {when}), "
            "so Live keeps your PC's own voice.")


# ---------------------------------------------------------------------------
#   The key (Credential Manager, through jarvis_token_store)
# ---------------------------------------------------------------------------

def _store():
    import jarvis_token_store as T                              # noqa: PLC0415
    return T.default_store(KEY_TARGET)


def key_problem(value) -> str:
    if not isinstance(value, str) or not value.strip():
        return "the key is empty"
    if not _KEY_RE.match(value.strip()):
        return ("the key must be 8 to 300 plain characters with no spaces - check "
                "that the whole key was copied, and nothing else")
    return ""


def read_key() -> Optional[str]:
    """The saved key, "" when none is saved, None when it cannot be asked.
    Never logged and never returned to an app."""
    try:
        st = _store()
    except Exception:                                           # noqa: BLE001
        return None
    if isinstance(st, Exception):
        return None
    try:
        value = (st.read() or "").strip()
    except Exception:                                           # noqa: BLE001
        return None
    return "" if key_problem(value) else value


def key_saved() -> Optional[bool]:
    got = read_key()
    return None if got is None else bool(got)


def save_key(value: str) -> dict:
    problem = key_problem(value)
    if problem:
        return {"ok": False, "error": problem}
    st = _store()
    if isinstance(st, Exception):
        return {"ok": False, "error": "Windows Credential Manager could not be opened"}
    try:
        st.write(value.strip())
    except Exception:                                           # noqa: BLE001
        return {"ok": False, "error": "Windows Credential Manager refused it"}
    return {"ok": True, "said": "Saved your Gemini key in Windows Credential Manager. "
                                f"It is sent only to {HOST}."}


def forget_key() -> dict:
    st = _store()
    if isinstance(st, Exception):
        return {"ok": False, "error": "Windows Credential Manager could not be opened"}
    try:
        st.delete()
    except Exception:                                           # noqa: BLE001
        return {"ok": False, "error": "Windows Credential Manager refused it"}
    return {"ok": True, "said": "Removed your Gemini key from this PC."}


# ---------------------------------------------------------------------------
#   The smallest honest WebSocket client (RFC 6455, client role)
# ---------------------------------------------------------------------------

class HandshakeError(Exception):
    def __init__(self, status: int, retry_after: Optional[float] = None):
        super().__init__(f"HTTP {status}")
        self.status = status
        self.retry_after = retry_after


class Closed(Exception):
    def __init__(self, code: Optional[int], reason: str):
        super().__init__(f"closed {code}")
        self.code = code
        self.reason = reason


def accept_for(key_b64: str) -> str:
    return base64.b64encode(hashlib.sha1((key_b64 + WS_GUID).encode("ascii")).digest()).decode()


def encode_frame(opcode: int, payload: bytes, *, mask: Optional[bytes] = None) -> bytes:
    """One final, masked client frame (every client frame must be masked)."""
    m = mask if mask is not None else os.urandom(4)
    n = len(payload)
    head = bytes([0x80 | (opcode & 0x0F)])
    if n < 126:
        head += bytes([0x80 | n])
    elif n < 65536:
        head += bytes([0x80 | 126]) + struct.pack("!H", n)
    else:
        head += bytes([0x80 | 127]) + struct.pack("!Q", n)
    body = bytes(b ^ m[i % 4] for i, b in enumerate(payload))
    return head + m + body


def _open_tls(timeout: float):
    raw = socket.create_connection((HOST, PORT), timeout=timeout)
    ctx = ssl.create_default_context()
    return ctx.wrap_socket(raw, server_hostname=HOST)


class WsClient:
    def __init__(self, sock):
        self.sock = sock
        self._buf = b""

    # -- the handshake -----------------------------------------------------
    def handshake(self, path: str, headers: dict) -> None:
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        lines = [f"GET {path} HTTP/1.1", f"Host: {HOST}", "Upgrade: websocket",
                 "Connection: Upgrade", f"Sec-WebSocket-Key: {key}",
                 "Sec-WebSocket-Version: 13"]
        lines += [f"{k}: {v}" for k, v in headers.items()]
        self.sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("ascii"))
        head = self._read_until(b"\r\n\r\n", 16 * 1024)
        text = head.decode("iso-8859-1")
        first, *rest = text.split("\r\n")
        parts = first.split(" ")
        status = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
        fields = {}
        for line in rest:
            if ":" in line:
                k, v = line.split(":", 1)
                fields[k.strip().lower()] = v.strip()
        if status != 101:
            ra = fields.get("retry-after", "")
            raise HandshakeError(status, float(ra) if ra.isdigit() else None)
        if (fields.get("upgrade", "").lower() != "websocket"
                or fields.get("sec-websocket-accept") != accept_for(key)):
            raise HandshakeError(0)

    # -- reading -----------------------------------------------------------
    def _recv(self, n: int) -> bytes:
        chunk = self.sock.recv(n)
        if not chunk:
            raise Closed(None, "the connection was dropped")
        return chunk

    def _read_until(self, marker: bytes, cap: int) -> bytes:
        while marker not in self._buf:
            if len(self._buf) > cap:
                raise HandshakeError(0)
            self._buf += self._recv(4096)
        head, self._buf = self._buf.split(marker, 1)
        return head

    def _read_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            self._buf += self._recv(max(4096, n - len(self._buf)))
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def _frame(self) -> tuple:
        b0, b1 = self._read_exact(2)
        fin, opcode, masked, n = b0 & 0x80, b0 & 0x0F, b1 & 0x80, b1 & 0x7F
        if b0 & 0x70:
            raise Closed(1002, "an extension this client does not speak")
        if n == 126:
            n = struct.unpack("!H", self._read_exact(2))[0]
        elif n == 127:
            n = struct.unpack("!Q", self._read_exact(8))[0]
        if n > MAX_MESSAGE_BYTES:
            raise Closed(1009, "a message too large to read")
        mask = self._read_exact(4) if masked else None
        data = self._read_exact(n)
        if mask:
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        return bool(fin), opcode, data

    def recv_message(self) -> tuple:
        """(opcode, bytes) of the next whole text or binary message. Answers
        pings, joins fragments, and raises Closed on a close frame."""
        kind, parts, size = None, [], 0
        while True:
            fin, op, data = self._frame()
            if op == 0x9:
                self.sock.sendall(encode_frame(0xA, data[:125]))
                continue
            if op == 0xA:
                continue
            if op == 0x8:
                code = struct.unpack("!H", data[:2])[0] if len(data) >= 2 else None
                reason = data[2:].decode("utf-8", "replace")
                try:
                    self.sock.sendall(encode_frame(0x8, data[:2]))
                except OSError:
                    pass
                raise Closed(code, reason)
            if op in (0x1, 0x2):
                kind, parts, size = op, [data], len(data)
            elif op == 0x0 and kind is not None:
                parts.append(data)
                size += len(data)
            else:
                raise Closed(1002, "a frame out of order")
            if size > MAX_MESSAGE_BYTES:
                raise Closed(1009, "a message too large to read")
            if fin:
                return kind, b"".join(parts)

    # -- writing -----------------------------------------------------------
    def send_json(self, doc: dict) -> None:
        self.sock.sendall(encode_frame(0x1, json.dumps(doc, separators=(",", ":")).encode("utf-8")))

    def close(self) -> None:
        try:
            self.sock.sendall(encode_frame(0x8, struct.pack("!H", 1000)))
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


# ---------------------------------------------------------------------------
#   The messages
# ---------------------------------------------------------------------------

def setup_message(model: str, *, proactive: bool = False) -> dict:
    """The one setup: audio answers, both transcripts (the PC's privacy check
    reads what Google heard), a fixed instruction, and NO tools."""
    m = model if model.startswith("models/") else f"models/{model}"
    setup = {
        "model": m,
        "generationConfig": {"responseModalities": ["AUDIO"]},
        "systemInstruction": {"parts": [{"text": INSTRUCTION}]},
        "inputAudioTranscription": {},
        "outputAudioTranscription": {},
    }
    if proactive:
        setup["proactivity"] = {"proactiveAudio": True}
    return {"setup": setup}


def audio_message(pcm: bytes) -> dict:
    return {"realtimeInput": {"audio": {"data": base64.b64encode(pcm).decode("ascii"),
                                        "mimeType": IN_MIME}}}


AUDIO_END = {"realtimeInput": {"audioStreamEnd": True}}


def _goaway_seconds(v) -> Optional[float]:
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        m = re.fullmatch(r"\s*([0-9]+(?:\.[0-9]+)?)s\s*", v)
        if m:
            return float(m.group(1))
    return None


def parse_server(doc) -> list:
    """Google's one message as plain events, in order."""
    out = []
    if not isinstance(doc, dict):
        return out
    if "setupComplete" in doc:
        out.append({"t": "setup_done"})
    sc = doc.get("serverContent")
    if isinstance(sc, dict):
        it = sc.get("inputTranscription")
        if isinstance(it, dict) and isinstance(it.get("text"), str) and it["text"]:
            out.append({"t": "heard", "text": it["text"]})
        turn = sc.get("modelTurn")
        for p in (turn.get("parts") if isinstance(turn, dict) else None) or []:
            inline = p.get("inlineData") if isinstance(p, dict) else None
            if isinstance(inline, dict) and isinstance(inline.get("data"), str):
                mime = str(inline.get("mimeType") or "")
                if mime and not mime.startswith("audio/pcm"):
                    continue
                try:
                    pcm = base64.b64decode(inline["data"], validate=True)
                except (ValueError, TypeError):
                    continue
                rate = OUT_RATE
                m = re.search(r"rate=(\d+)", mime)
                if m:
                    rate = int(m.group(1))
                out.append({"t": "audio", "pcm": pcm, "rate": rate})
        ot = sc.get("outputTranscription")
        if isinstance(ot, dict) and isinstance(ot.get("text"), str) and ot["text"]:
            out.append({"t": "said", "text": ot["text"]})
        if sc.get("interrupted") is True:
            out.append({"t": "interrupted"})
        if sc.get("turnComplete") is True:
            out.append({"t": "turn_done"})
    ga = doc.get("goAway")
    if isinstance(ga, dict):
        out.append({"t": "go_away", "seconds": _goaway_seconds(ga.get("timeLeft"))})
    return out


def _ran_out(reason: str) -> bool:
    r = (reason or "").lower()
    return any(w in r for w in ("quota", "resource_exhausted", "rate limit", "exceeded"))


# ---------------------------------------------------------------------------
#   One relay session
# ---------------------------------------------------------------------------

def _lc():
    import jarvis_live_cloud as LC                              # noqa: PLC0415
    return LC


def _card_text() -> str:
    return ("Send what you say in this Live session to Google's Gemini Live "
            f"voice ({HOST}), until the session ends. On Google's free tier "
            "Google may use it to improve its products and people may read it. "
            "Memory, email, files, passwords and your settings are never sent, "
            "and anything private you ask is answered on this PC instead. What "
            "you say cannot be taken back once it is sent.")


class GeminiVoice:
    """One Live session's relay. Every check runs in `start()`; nothing is
    sent before it answers ok."""

    def __init__(self, *, opener: Optional[Callable] = None,
                 read_key: Optional[Callable] = None,
                 gate_check: Optional[Callable] = None,
                 stays_here: Optional[Callable] = None,
                 lockdown: Optional[Callable] = None,
                 egress: Optional[Callable] = None,
                 clock: Callable = time.time):
        self._opener = opener or _open_tls
        self._read_key = read_key or globals()["read_key"]
        self._gate = gate_check
        self._stays_here = stays_here
        self._lockdown = lockdown
        self._egress = egress
        self._clock = clock
        self.ws: Optional[WsClient] = None
        self.open = False
        self._heard = ""
        self._muted = False

    # -- the checks --------------------------------------------------------
    def _lockdown_on(self) -> Optional[bool]:
        if self._lockdown is not None:
            return self._lockdown()
        R = _lc()._router()
        if R is None:
            return None
        try:
            return bool(R.lockdown_on())
        except Exception:                                       # noqa: BLE001
            return None

    def _egress_refusal(self) -> str:
        """THE ONE CHECK (jarvis_egress_gate), asked before the connection
        opens and before every piece of sound: "" when it may go. It needs the
        standing cloud switch on, Lockdown and Offline mode off and a chat that
        is not private. A gate that cannot be asked is a refusal."""
        try:
            check = self._egress
            if check is None:
                import jarvis_egress_gate                       # noqa: PLC0415
                check = jarvis_egress_gate.check_egress
            d = check("jarvis_live_gemini", f"https://{HOST}{WS_PATH}", "", "live_voice",
                      no_money_cap="jarvis_live_gemini")
            return "" if d.allowed else str(d.words)
        except Exception:                                       # noqa: BLE001
            return WORDS["no_check"]

    def _private(self, text: str) -> str:
        if self._stays_here is not None:
            return self._stays_here(text)
        return _lc()._stays_here(text)

    def _gate_check(self, detail: dict, prompt: str):
        if self._gate is not None:
            return self._gate(ACTION, detail, prompt)
        return _lc()._gate(ACTION, detail, prompt)

    def _no(self, words: str, *, card: bool = False) -> dict:
        return {"ok": False, "said": words, "fallback": True, "card": card}

    def start(self, session: str) -> dict:
        LC = _lc()
        if LC.setting("voice") != "gemini_free":
            return self._no(WORDS["not_chosen"])
        lock = self._lockdown_on()
        if lock is None:
            return self._no(WORDS["no_check"])
        if lock:
            return self._no(WORDS["lockdown"])
        until = LC.used_up_until(USED_UP_ID, self._clock())
        if until:
            return self._no(used_up_words(until))
        key = self._read_key()
        if key is None:
            return self._no(WORDS["key_unreadable"])
        if not key:
            return self._no(WORDS["no_key"])
        no = self._egress_refusal()
        if no:
            return self._no(no)
        card = False
        rule = LC.setting("approval")
        if rule == "each_time" or (rule == "once_per_session" and not LC.session_yes(session)):
            card = True
            verdict = self._gate_check({"text": _card_text(), "host": HOST},
                                       "use Gemini's free Live voice for this session")
            if not getattr(verdict, "allowed", False):
                return self._no(WORDS["refused_card"], card=True)
            if rule == "once_per_session":
                LC.grant_session(session)
        # Again: the card can wait a long time, and a switch can change meanwhile.
        no = self._egress_refusal()
        if no:
            return self._no(no, card=card)
        try:
            sock = self._opener(CONNECT_TIMEOUT_S)
            ws = WsClient(sock)
            ws.handshake(WS_PATH, {KEY_HEADER: key})
        except HandshakeError as e:
            if e.status == 429:
                LC.note_used_up(USED_UP_ID, retry_after=e.retry_after)
                return self._no(used_up_words(LC.used_up_until(USED_UP_ID) or self._clock()),
                                card=card)
            if e.status in (401, 403):
                return self._no(WORDS["bad_key"], card=card)
            return self._no(WORDS["unreachable"], card=card)
        except (OSError, Closed):
            return self._no(WORDS["unreachable"], card=card)
        self.ws = ws
        try:
            ws.send_json(setup_message(LC.GEMINI_FREE["model"],
                                       proactive=LC.setting("speak_up") != "never"))
            deadline = self._clock() + SETUP_WAIT_S
            while self._clock() < deadline:
                _op, data = ws.recv_message()
                if any(e["t"] == "setup_done" for e in parse_server(_loads(data))):
                    self.open = True
                    try:
                        # One entry per session: the sound itself is not sized.
                        import jarvis_send_record as record
                        record.record("Atlas Live voice", "https://" + HOST, "voice", 0,
                                      "live", record.SENT)
                    except Exception:                       # noqa: BLE001
                        pass
                    return {"ok": True, "said": "", "fallback": False, "card": card}
        except Closed as c:
            self._closed(c)
            ws.close()
            self.ws = None
            return self._no(used_up_words(LC.used_up_until(USED_UP_ID) or self._clock())
                            if _ran_out(c.reason) else WORDS["no_setup"], card=card)
        except OSError:
            pass
        ws.close()
        self.ws = None
        return self._no(WORDS["no_setup"], card=card)

    # -- the microphone ----------------------------------------------------
    def send_audio(self, pcm: bytes) -> bool:
        """Forward one piece of 16 kHz mono int16 audio. False (and nothing
        sent) while a private turn is being answered here, or when closed."""
        if not self.open or self.ws is None or self._muted:
            return False
        if self._egress_refusal():
            self.close()
            return False
        for i in range(0, len(pcm), MAX_SEND_BYTES):
            self.ws.send_json(audio_message(pcm[i:i + MAX_SEND_BYTES]))
        return True

    def end_audio(self) -> None:
        if self.open and self.ws is not None and not self._muted:
            self.ws.send_json(AUDIO_END)

    # -- Google's side -----------------------------------------------------
    def _closed(self, c: Closed) -> None:
        if _ran_out(c.reason):
            _lc().note_used_up(USED_UP_ID)

    def handle(self, doc) -> list:
        """Google's one message, after the privacy guard: what the caller
        plays, shows or does."""
        out = []
        for ev in parse_server(doc):
            t = ev["t"]
            if t == "heard":
                self._heard += ev["text"]
                if not self._muted:
                    why = self._private(self._heard)
                    if why:
                        self._muted = True
                        try:
                            self.ws.send_json(AUDIO_END)
                        except (OSError, AttributeError):
                            pass
                        out.append({"t": "private", "why": why, "said": WORDS["private"]})
                        continue
                if not self._muted:
                    out.append(ev)
            elif t in ("audio", "said"):
                if not self._muted:
                    out.append(ev)
            elif t in ("turn_done", "interrupted"):
                if t == "turn_done":
                    self._heard = ""
                    self._muted = False
                out.append(ev)
            elif t == "setup_done":
                continue
            else:
                out.append(ev)
        return out

    def events(self) -> Iterator[dict]:
        """Read Google until the session ends; the last event is `ended`."""
        while self.open and self.ws is not None:
            try:
                _op, data = self.ws.recv_message()
            except Closed as c:
                self._closed(c)
                break
            except OSError:
                break
            yield from self.handle(_loads(data))
        self.close()
        yield {"t": "ended", "said": WORDS["ended"], "fallback": True}

    def close(self) -> None:
        self.open = False
        if self.ws is not None:
            self.ws.close()
            self.ws = None


def _loads(data: bytes):
    try:
        return json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None


# ---------------------------------------------------------------------------
#   Status, for jarvis_live_cloud.gemini_voice_status()
# ---------------------------------------------------------------------------

def status(*, key_is_saved: Optional[Callable] = None) -> dict:
    """What Gemini's voice still needs, in plain words. Never the key."""
    LC = _lc()
    chosen = LC.setting("voice") == "gemini_free"
    saved = (key_is_saved or key_saved)()
    until = LC.used_up_until(USED_UP_ID)
    if saved is None:
        why = "This PC could not check for a saved Gemini key."
    elif not saved:
        why = WORDS["no_key"]
    elif until:
        why = used_up_words(until)
    else:
        why = ""
    return {"chosen": chosen, "key_saved": saved, "relay_built": True,
            "model": LC.GEMINI_FREE["model"], "host": HOST,
            "ready": bool(saved) and not until,
            "wired": False,
            "why": why or ("The relay and your key are ready. Live turns don't use "
                           "it yet: plugging it into the Live stream is the next "
                           "Atlas update.")}


USAGE = ("Usage: py -3 jarvis_live_gemini.py save-key | forget-key | status")


def _main(argv, *, ask_secret=None, out=print) -> int:
    if len(argv) != 1:
        out(USAGE)
        return 2
    cmd = argv[0]
    if cmd == "save-key":
        if ask_secret is None:
            import getpass                                      # noqa: PLC0415
            ask_secret = getpass.getpass
        value = ask_secret("Paste your Gemini API key from Google AI Studio (it "
                           "will not show), then press Enter: ")
        r = save_key(value or "")
    elif cmd == "forget-key":
        r = forget_key()
    elif cmd == "status":
        s = status()
        out(("Key saved. " if s["key_saved"] else "") + s["why"])
        return 0
    else:
        out(USAGE)
        return 2
    out(r.get("said") or f"Not saved: {r.get('error')}.")
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
