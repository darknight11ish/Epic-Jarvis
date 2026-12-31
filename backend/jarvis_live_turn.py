#!/usr/bin/env python3
"""jarvis_live_turn.py - one whole Live turn over the persistent stream (G2b).

WHAT THIS IS. G2 (`jarvis_live_stream.py`) carries the phone's audio frames and
hands one complete WAV to a speech sink. This module is that sink: it turns the
WAV into one answer and gives the answer back as 16 kHz mono PCM frames, so
`end_turn` -> words -> an answer -> speech happens on the PC while the phone
just plays what arrives.

THE PATH, step by step (all local, all on this PC):
  1. `jarvis_speech.hear(wav, source="live", mic="phone")` - the SAME one-shot
     check every Live clip goes through: session on for this device, cards,
     mute, the owner check, then words. A clip that fails the owner check
     never reaches the model and its words are discarded, exactly as there.
  2. The answer is asked for over the PC's own loopback `/api/chat` route -
     the same route both apps already use - with the chat message marked
     `"live": True`, which is how `jarvis_agent` knows to add the Live note and
     the side-talk rules. WHY A SELF-CALL: that answer chain is written inline
     in the HUD server's route body (base `jarvis_hud.py` + patches), not a
     reusable function, and re-implementing it here would be a second, less
     tested path. Reusing the route means no HUD base or patch edit, and the
     cost - one extra loopback hop per turn - is measured in the design's G4
     slice rather than assumed cheap.
  3. `jarvis_speech.say(sentence)` - the same text-to-speech the apps call -
     once per SENTENCE as the model finishes it (changed 2026-12-02; before
     that the whole answer was spoken in one go), each WAV split into the
     design's 64 ms PCM frames and sent while the next sentence is still
     being written.

WHAT IT DOES NOT DO (honest limits, said here so no doc can overclaim):
  * Speech starts after the first finished sentence (or a long-enough first
    clause ending in a comma). It is NOT yet audio streamed inside a
    sentence, and nothing here was timed on a real phone: the gain is shown
    by a test on a fake chat, not measured. While a long answer is still
    being spoken the stream reads nothing from the phone, so a `cancel` sent
    in that time is seen only when the speech ends; the phone stops its own
    playback at once, the PC finishes making the rest.
  * No audio is written to a file, logged or kept: WAVs exist in RAM for the
    length of one turn.
  * The switch `[live] stream` must still be ON (it ships OFF) before anything
    in this file is reachable at all; and G4 measures the real phone before
    any of it is claimed as working.
"""

from __future__ import annotations

import array
import http.client
import io
import json
import sys
import time
import wave

#: The design's frame shape (same as jarvis_live_stream.py).
SAMPLE_RATE = 16000
FRAME_BYTES = 2048
#: How long ONE read from the loopback chat may sit still. The route sends a
#: keep-alive line every few seconds while the model works, so this alone never
#: ends a hung turn - CHAT_DEADLINE_S below does.
CHAT_TIMEOUT_S = 60.0
#: The whole answer's limit, checked on every line that arrives. It used to be
#: 900 s (15 minutes) as a per-read timeout, which keep-alive lines kept
#: resetting, so a stuck model could hold the phone's stream for as long as it
#: stayed stuck. 180 s covers a cold model load plus a long answer.
CHAT_DEADLINE_S = 180.0

#: What a Live session remembers between turns, per device, in memory only: the
#: last few questions and answers, so "what about that one?" has something to
#: mean. The chat route keeps no history of its own - the caller sends it, as
#: both apps do - so without this every phone-stream turn was a first turn.
HISTORY_TURNS = 6
HISTORY_IDLE_S = 600.0
HISTORY_CHARS = 1500
_HISTORY: dict = {}

#: Plain sentences the phone may show; the same shape as jarvis_live_stream.WORDS.
WORDS = {
    "no_voice": "Atlas can't speak the answer yet - the voice engine is not "
                "installed here.",
    "chat_failed": "Atlas could not finish that answer - try once more.",
    "no_link": "Atlas lost the link to its own brain - press Live again.",
    "too_long": "That took too long - try once more.",
}

#: Hooks, injected by the suite so the whole path runs with no model, no voice
#: check and no TTS engine. `None` means "use the real one" at call time.
HEAR = None
CHAT = None
SAY = None


# ------------------------------------------------------------------ defaults ----

def _default_hear(wav: bytes):
    import jarvis_speech
    return jarvis_speech.hear(wav, source="live", mic="phone")


def _default_say(text: str):
    import jarvis_speech
    return jarvis_speech.say(text, mic="phone")


def _delta(chunk: dict) -> str:
    """The text a chat chunk adds, from the shapes the PC's route can send."""
    choices = chunk.get("choices")
    if isinstance(choices, list) and choices:
        first = choices[0] if isinstance(choices[0], dict) else {}
        for part in ("delta", "message"):
            box = first.get(part)
            if isinstance(box, dict) and isinstance(box.get("content"), str):
                return box["content"]
        if isinstance(first.get("text"), str):
            return first["text"]
    for name in ("content", "response", "text"):
        if isinstance(chunk.get(name), str):
            return chunk[name]
    return ""


def _terminal(chunk: dict) -> bool:
    if chunk.get("done") is True or chunk.get("finished") is True:
        return True
    choices = chunk.get("choices")
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        if choices[0].get("finish_reason"):
            return True
    return False


class _ChatFailed(Exception):
    """The loopback chat could not give an answer; `why` is a plain sentence."""

    def __init__(self, why: str):
        super().__init__(why)
        self.why = why


def _chat_deltas(text: str, *, token: str, port: int, timeout: float = CHAT_TIMEOUT_S,
                 history=None, deadline: float = CHAT_DEADLINE_S):
    """Ask the PC's own `/api/chat` and YIELD each piece of the answer as it
    arrives. Raises _ChatFailed (a plain sentence) when the route refuses, an
    error line comes, or the whole answer is not in by `deadline` seconds.

    It sends the same token the phone's stream arrived with (never logged),
    marks the message `live: true` AND `provenance: "voice"` - the two marks
    both apps already put on a spoken Live message - so this turn is a real
    spoken Live turn (the Live note, side talk) and not an untagged typed one,
    and reads the OpenAI-style SSE chunks the route already produces. It talks
    to 127.0.0.1 only - the same listener that is serving this stream.

    `history` is the earlier turns of this Live session as [{"role", "content"}]
    pairs (see `_history_for`); they go in front of the newest question, which
    alone carries the live and voice marks.
    """
    earlier = [{"role": m["role"], "content": m["content"]}
               for m in (history or []) if isinstance(m, dict)
               and m.get("role") in ("user", "assistant") and m.get("content")]
    body = json.dumps({"messages": earlier + [{"role": "user", "content": text,
                                               "live": True, "provenance": "voice"}],
                       "stream": True}).encode("utf-8")
    end_by = time.monotonic() + float(deadline)
    conn = http.client.HTTPConnection("127.0.0.1", int(port), timeout=timeout)
    try:
        try:
            conn.request("POST", "/api/chat", body=body, headers={
                "Content-Type": "application/json",
                "X-Jarvis-Token": token,
                "X-Jarvis-Client": "hud",
                # The phone's own stream is the only caller, so say so: the
                # PC's chat route reads this once per request (jarvis_surface)
                # and without it a spoken phone turn was "unknown", so
                # device-aware answers fell back to the desktop wording.
                "X-Jarvis-Surface": "phone",
            })
            resp = conn.getresponse()
        except Exception:
            raise _ChatFailed(WORDS["chat_failed"])
        if resp.status != 200:
            raise _ChatFailed(WORDS["chat_failed"])
        while True:
            if time.monotonic() > end_by:
                raise _ChatFailed(WORDS["too_long"])
            try:
                line = resp.readline()
            except Exception:
                raise _ChatFailed(WORDS["chat_failed"])
            if not line:
                break
            line = line.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                chunk = json.loads(data)
            except Exception:
                continue
            if not isinstance(chunk, dict):
                continue
            if chunk.get("error"):
                raise _ChatFailed(WORDS["chat_failed"])
            piece = _delta(chunk)
            if piece:
                yield piece
            if _terminal(chunk):
                break
    finally:
        try:
            conn.close()
        except Exception:
            pass


def ask_pc(text: str, *, token: str, port: int, timeout: float = CHAT_TIMEOUT_S,
           history=None, deadline: float = CHAT_DEADLINE_S) -> dict:
    """Ask the PC's own `/api/chat` for one whole answer -> {"ok", "text"|"why"}.

    A turn past `deadline` seconds is a plain "took too long", not a wait.
    """
    try:
        answer = "".join(_chat_deltas(text, token=token, port=port, timeout=timeout,
                                      history=history, deadline=deadline)).strip()
    except _ChatFailed as exc:
        return {"ok": False, "why": exc.why}
    if not answer:
        return {"ok": False, "why": WORDS["chat_failed"]}
    return {"ok": True, "text": answer}


#: The first spoken piece may end at a comma once it is this long, so sound
#: starts sooner (the apps' own first-comma rule); every later piece waits for
#: a sentence end.
FIRST_COMMA_CHARS = 30


def sentences(pieces):
    """Group a stream of answer pieces into speakable sentences, yielding each
    as soon as it is complete. A sentence ends at . ! ? or an ellipsis followed
    by a space or the end of a line; "3.5" never splits. The first piece may
    also end at a comma after FIRST_COMMA_CHARS characters. Whatever is left
    at the end is yielded too. Nothing is dropped or reworded."""
    buf = ""
    first = True
    for piece in pieces:
        buf += piece
        while True:
            cut = -1
            for i, ch in enumerate(buf):
                if ch in ".!?\u2026" and (i + 1 == len(buf) or buf[i + 1].isspace()):
                    if i + 1 == len(buf):
                        break   # the next piece may continue it ("3." then "5")
                    cut = i + 1
                    break
                if first and ch == "," and i + 1 >= FIRST_COMMA_CHARS \
                        and i + 1 < len(buf) and buf[i + 1].isspace():
                    cut = i + 1
                    break
            if cut < 0:
                break
            out, buf = buf[:cut].strip(), buf[cut:]
            if out:
                first = False
                yield out
    tail = buf.strip()
    if tail:
        yield tail


def _to_16k(pcm: bytes, rate: int) -> bytes:
    """Mono 16-bit PCM at `rate` as PCM at SAMPLE_RATE, by straight-line blending
    between neighbouring samples. Plain standard library, no new package.

    The voice engine makes 24 kHz audio, and the stream's frames are 16 kHz by
    contract: frames cut from 24 kHz samples and labelled 16 kHz play at two
    thirds speed, lower and slower, with no error anywhere. Empty for a rate
    nobody makes speech at, so a damaged header is refused rather than guessed.
    """
    if rate == SAMPLE_RATE:
        return bytes(pcm)
    if not 8000 <= rate <= 96000:
        return b""
    src = array.array("h")
    src.frombytes(bytes(pcm[: len(pcm) - (len(pcm) % 2)]))
    if sys.byteorder == "big":
        src.byteswap()
    n = len(src)
    if n < 2:
        return b""
    out_n = int(n * SAMPLE_RATE / rate)
    step = rate / SAMPLE_RATE
    out = array.array("h", bytes(2 * out_n))
    last = n - 1
    for i in range(out_n):
        pos = i * step
        j = int(pos)
        if j >= last:
            out[i] = src[last]
            continue
        f = pos - j
        out[i] = int(src[j] * (1.0 - f) + src[j + 1] * f)
    if sys.byteorder == "big":
        out.byteswap()
    return out.tobytes()


def pcm_from_wav(wav: bytes) -> bytes:
    """The WAV's samples as 16 kHz mono 16-bit PCM, header stripped; empty when
    it is not mono 16-bit.

    `say()` promises a WAV; anything else is refused rather than guessed at,
    except that raw PCM is passed through untouched (a shorter path with the
    same frame shape is a legitimate future optimisation). A WAV at another
    rate (the voice engine's own is 24 kHz) is converted to 16 kHz first.
    """
    if not wav:
        return b""
    if not (wav[:4] == b"RIFF" and wav[8:12] == b"WAVE"):
        return b"" if wav[:4] == b"RIFF" else bytes(wav)
    try:
        with wave.open(io.BytesIO(bytes(wav)), "rb") as w:
            if w.getnchannels() != 1 or w.getsampwidth() != 2:
                return b""
            return _to_16k(w.readframes(w.getnframes()), int(w.getframerate()))
    except Exception:
        return b""


def speech_frames(pcm: bytes, size: int = FRAME_BYTES) -> list:
    """One answer's PCM as the design's frames (the last one may be shorter)."""
    return [bytes(pcm[i:i + size]) for i in range(0, len(pcm), size) if pcm[i:i + size]]


# ------------------------------------------------------------ session memory ----

def _history_for(device: str, now: float | None = None) -> list:
    """This device's earlier turns, oldest first; [] when none or gone quiet."""
    now = time.monotonic() if now is None else now
    for key in [k for k, v in _HISTORY.items() if now - v["at"] > HISTORY_IDLE_S]:
        _HISTORY.pop(key, None)
    kept = _HISTORY.get(device)
    return [dict(m) for m in kept["msgs"]] if kept else []


def _remember(device: str, question: str, answer: str, now: float | None = None) -> None:
    """Keep one finished question and answer, newest HISTORY_TURNS only."""
    now = time.monotonic() if now is None else now
    kept = _HISTORY.setdefault(device, {"at": now, "msgs": []})
    kept["at"] = now
    kept["msgs"] += [{"role": "user", "content": str(question)[:HISTORY_CHARS]},
                     {"role": "assistant", "content": str(answer)[:HISTORY_CHARS]}]
    del kept["msgs"][: max(0, len(kept["msgs"]) - 2 * HISTORY_TURNS)]


def forget(device: str | None = None) -> None:
    """Drop a device's remembered turns (all devices when none is named)."""
    if device is None:
        _HISTORY.clear()
    else:
        _HISTORY.pop(device, None)


def _is_side_talk(answer: str) -> bool:
    try:
        import jarvis_live
        return bool(jarvis_live.is_side_talk(answer))
    except Exception:
        return False


# --------------------------------------------------------------------- turn ----

def _speak(sentence: str):
    """One sentence as PCM frames, or [] when no voice could make it."""
    try:
        raw = (SAY or _default_say)(sentence)
    except Exception:
        raw = None
    pcm = pcm_from_wav(raw) if raw else b""
    return speech_frames(pcm) if pcm else []


def _turn_streaming(text: str, token: str, port: int, device: str, earlier: list) -> dict:
    """The real answer path: speak each sentence as soon as the model has
    finished it, instead of waiting for the whole answer.

    The FIRST sentence is made here, before the function returns, so every
    failure before any sound (chat down, took too long, no voice engine) is
    still a plain refusal and nothing is half-answered. The rest of the
    answer is a generator the stream layer drains frame by frame: if the chat
    or the voice fails part-way, the speech simply ends where it got to - the
    same as the owner cutting it off - and what was said is what is
    remembered for the next turn. `text` in the result is the first sentence.
    """
    pieces = sentences(_chat_deltas(text, token=token, port=port,
                                    **({"history": earlier} if earlier else {})))
    try:
        first = next(pieces, "")
    except _ChatFailed as exc:
        return {"ok": False, "why": exc.why, "speech": []}
    if not first:
        return {"ok": False, "why": WORDS["chat_failed"], "speech": []}
    first_frames = _speak(first)
    if not first_frames:
        pieces.close()
        return {"ok": False, "why": WORDS["no_voice"], "speech": []}

    def speech():
        said = [first]
        try:
            yield from first_frames
            for sentence in pieces:
                frames = _speak(sentence)
                if not frames:
                    break
                said.append(sentence)
                yield from frames
        except _ChatFailed:
            pass
        finally:
            pieces.close()
            answer = " ".join(said)
            if not _is_side_talk(answer):
                _remember(device, text, answer)

    return {"ok": True, "text": first, "speech": speech()}


def turn(wav: bytes, ctx: dict | None = None) -> dict:
    """One WAV in, one answer out: {"ok", "text"?, "speech", "not_owner"?}.

    `ctx` carries what `jarvis_live_stream.serve` knows about the request:
    `token` (the phone's own token, for the loopback call), `port` (this
    server's listener) and `device`. A failed step returns `ok: False` and a
    plain sentence in `why`; nothing is ever half-answered.
    """
    ctx = ctx or {}
    heard = (HEAR or _default_hear)(wav)
    facts = heard.as_dict() if hasattr(heard, "as_dict") else heard
    if not isinstance(facts, dict):
        return {"ok": False, "why": WORDS["chat_failed"], "speech": []}
    # A voice that is not the owner is a normal, silent outcome: no words are
    # made of it and the PC says so in fixed words (never anything heard).
    if facts.get("is_owner") is False or facts.get("owner") is False:
        return {"ok": True, "not_owner": True, "speech": []}
    if facts.get("unverified_voice") is True:
        # This stream speaks every sentence, private ones included, and keeps
        # its own short history: not for a voice nobody checked.
        forget(str(ctx.get("device") or "phone"))
        return {"ok": False, "why": "This Live connection needs your voice trained first.",
                "speech": []}
    text = str(facts.get("text") or "").strip()
    if not text:
        return {"ok": True, "text": "", "speech": []}
    token = str(ctx.get("token") or "")
    port = int(ctx.get("port") or 0)
    if not token or port <= 0:
        return {"ok": False, "why": WORDS["no_link"], "speech": []}
    device = str(ctx.get("device") or "phone")
    earlier = _history_for(device)
    if CHAT is None:
        return _turn_streaming(text, token, port, device, earlier)
    asked = (CHAT or ask_pc)(text, token=token, port=port,
                             **({"history": earlier} if earlier else {}))
    if not asked.get("ok"):
        return {"ok": False, "why": asked.get("why") or WORDS["chat_failed"],
                "speech": []}
    answer = str(asked.get("text") or "").strip()
    if not answer:
        return {"ok": False, "why": WORDS["chat_failed"], "speech": []}
    try:
        raw = (SAY or _default_say)(answer)
    except Exception:
        raw = None
    if not raw:
        return {"ok": False, "why": WORDS["no_voice"], "speech": []}
    pcm = pcm_from_wav(raw)
    if not pcm:
        return {"ok": False, "why": WORDS["no_voice"], "speech": []}
    if not _is_side_talk(answer):
        _remember(device, text, answer)
    return {"ok": True, "text": answer, "speech": speech_frames(pcm)}
