"""How fast each answer was - numbers only, in a file on this PC.

WHAT IT IS FOR

"Atlas got slow" has had no answer except a feeling. An Ollama update, a
game holding video memory, or a model that no longer fits on the graphics
card can each make every answer take three times as long, and nothing
records it. The only timings anywhere were one-off measurements written into
docs/MODEL-TOPOLOGY.md by hand.

This module keeps one small row per answer:

    which model   how long until the first word   how long in total
    words per second   tokens per second   how much of the model was on the
    graphics card   whether tools were used   how big the prompt was and
    how much of it Ollama reused from its prompt cache (counts only)

and, when the model is switched, one row comparing the old model's speed with
the new one's (item 12 - the Tripwire speed check, `SwitchSpeed` below).

THE LATENCY STATISTICS (the last section before "What the screens read")

The name of this module is misleading: what it records is how fast answers
WERE, so the arithmetic over a list of them belongs here too. Three pure
functions, each taking and returning numbers and nothing else:

    percentiles(values)          the middle (p50) and the bad tail (p95)
    steady_state(values)         the mean after the cold first answers
    compare_latency(before, after)   one plain sentence for the Tripwire

Down here rather than in a screen, so both screens and the Tripwire work the
same numbers out the same way. Nothing about what is recorded changes.

WHAT IT NEVER KEEPS

No words of the conversation. Not the question, not the answer, not a
summary, not a hash of either. That is enforced in code, not by convention:
every row passes through `_clean()`, which keeps only a fixed list of field
names and only numbers, booleans and a model name. A text field added by
mistake anywhere upstream is dropped on the floor rather than written. The
stream is read while it passes through to count words and time them; the
text itself is never held beyond the one line being parsed.

WHERE IT GOES

`speed.jsonl`, in the same settings folder everything else in Atlas uses
(`~/.openjarvis` unless OPENJARVIS_CONFIG_DIR says otherwise). Local file,
append only. Nothing here opens a network connection except `measure()`,
which talks to Ollama and refuses outright unless Ollama's address is this
machine. There is no upload, no leaderboard and no analytics, and there will
not be - OpenJarvis has all three and they are exactly the part not taken.

The file has a size limit (2026-12-22, the owner's yes): past `MAX_BYTES` the
OLDEST rows are dropped until `KEEP_BYTES` are left. At roughly 250 bytes a row
that keeps well over 30,000 answers, about a year at a hundred a day, and it is
as far back as the longest report here ever reads. A row is never changed.

Written fresh for Epic-Jarvis. The idea came from OpenJarvis's telemetry store
and latency bench (Apache-2.0); no code was copied from either.
"""
from __future__ import annotations

import ipaddress
import json
import math
import os
import re
import statistics
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Iterable, Optional

SCHEMA = 1
FILE_NAME = "speed.jsonl"
#: The size limit, and what is kept when it is reached. The gap between them
#: means a trim happens once in thousands of answers, not on every one.
#: KEEP_BYTES is what the token report reads (jarvis_quick, 8 MB).
MAX_BYTES = 10 * 1024 * 1024
KEEP_BYTES = 8 * 1024 * 1024

#: The fields a row may carry, and nothing else. `_clean()` enforces it.
#: There is deliberately no field that could hold text from a conversation.
_NUMBER_FIELDS = {
    "v", "at",
    # one answer
    "first_word_ms", "total_ms", "words", "words_per_s", "tokens",
    "tokens_per_s", "prompt_tokens", "on_gpu_percent",
    # how much of the prompt Ollama reused rather than read again (I03,
    # 2026-09-26): summed over the answer's requests to the model, and how
    # many requests that was (note_prompt)
    "cached_tokens", "prompt_rounds",
    # Ollama's own milliseconds reading the prompt and loading the model,
    # summed over the answer's requests (native /api/chat only - that wire
    # sends no cached_tokens, so this is how prompt reuse shows on the pooled
    # lane: a re-read 8,000-token prompt costs seconds, a reused one tens of ms).
    "prompt_eval_ms", "load_ms",
    # the MODEL'S OWN count of what it read back, from
    # `usage.completion_tokens` (which is Ollama's `eval_count`), summed over
    # the answer's requests to the model (note_prompt). The same figure
    # `tokens` carries when the model reported one, kept under its own name so
    # the speed record and the cost of an answer read ONE number. Absent -
    # never 0 - when no answer carried one (R7, 2026-11-16).
    "completion_tokens",
    # one speed measurement of one model (measure())
    "probes", "load_ms",
    # one model switch (SwitchSpeed)
    "old_tokens_per_s", "new_tokens_per_s", "old_first_word_ms",
    "new_first_word_ms", "change_percent",
    # what a PAID cloud answer cost, in cents (an estimate - see
    # jarvis_chatbot_api.note_answer_spend); absent on a local answer.
    "cost_cents",
    # one spoken turn (kind "voice", jarvis_voice_flow) and the phone's own
    # measure of it (kind "phone") - milliseconds only (2026-12-31)
    "end_wait_ms", "turn_ms", "vad_ms", "wake_ms", "owner_check_ms", "stt_ms",
    "heard_ms", "chat_ms", "first_token_ms", "first_sentence_ms", "say_start_ms",
    "say_ms", "first_audio_ms", "hearing_ms", "thinking_ms", "speaking_ms",
}
# model_was_loaded: was the model already in memory when this answer asked for
# it? False means the wait included loading it. Absent means not known.
# spoken: did this answer follow a spoken question? Absent means not known (a
# cloud answer). live: was it Atlas Live. cold: the voice engines were not
# loaded yet.
_BOOL_FIELDS = {"tools", "streamed", "model_was_loaded", "spoken", "live", "cold"}
_NAME_FIELDS = {"model", "old_model", "new_model"}
#: Small closed vocabularies. A value outside its list is dropped.
_ENUM_FIELDS = {
    # "voice": one spoken turn. "phone": the phone's own measure of one.
    # "missed": speech that became no question (2026-12-31).
    "kind": {"answer", "bench", "switch", "voice", "phone", "missed"},
    "source": {"push_to_talk", "wake_word", "live"},
    "mic": {"phone", "desktop"},
    "reason": {"not_owner", "too_short", "no_speech", "echo", "mic_silent",
               "failed", "no_words"},
    "token_source": {"ollama", "usage", "deltas"},
    "old_source": {"measured", "stored", "answers"},
}
_MAX_NAME = 120
#: A conversation id and the NAMES of the tools an answer ran (2026-12-06, the
#: token report): an id is a random handle and a tool name is a code word, so
#: neither can hold a word from a conversation. Anything that does not look
#: like one is dropped.
_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_TOOL_RE = re.compile(r"[a-z0-9_]{1,48}")
_MAX_TOOLS = 8


def _config_dir() -> Path:
    """Same rule as import_history._config_dir() and jarvis_speech: the real
    framework's CONFIG_DIR if importable, OPENJARVIS_CONFIG_DIR if set,
    otherwise ~/.openjarvis."""
    try:
        import jarvis_framework as fw  # type: ignore
        if getattr(fw, "CONFIG_DIR", None):
            return Path(fw.CONFIG_DIR)
    except Exception:
        pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def default_path() -> Path:
    return _config_dir() / FILE_NAME


def _clean(row: dict) -> dict:
    """Keep only the allowed fields, only in the allowed shapes."""
    out: dict = {}
    for k, v in (row or {}).items():
        if k in _NUMBER_FIELDS:
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                continue
            if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))):
                continue
            out[k] = round(v, 2) if isinstance(v, float) else v
        elif k in _BOOL_FIELDS:
            if isinstance(v, bool):
                out[k] = v
        elif k in _NAME_FIELDS:
            if isinstance(v, str) and v.strip():
                out[k] = v.strip()[:_MAX_NAME]
        elif k in _ENUM_FIELDS:
            if isinstance(v, str) and v in _ENUM_FIELDS[k]:
                out[k] = v
        elif k == "conversation":
            if isinstance(v, str) and _ID_RE.fullmatch(v):
                out[k] = v
        elif k == "tools_used":
            if isinstance(v, (list, tuple)):
                names = []
                for t in v:
                    if isinstance(t, str) and _TOOL_RE.fullmatch(t) and t not in names:
                        names.append(t)
                if names:
                    out[k] = names[:_MAX_TOOLS]
    return out


def _median(xs: Iterable) -> Optional[float]:
    vals = [x for x in xs if isinstance(x, (int, float)) and not isinstance(x, bool)]
    if not vals:
        return None
    return round(float(statistics.median(vals)), 1)


# ==========================================================================
#   The file
# ==========================================================================

# --- recording is OFF until the owner turns it on (2026-12-31) ---------------
#
# The owner's rule: all analytics logging is opt-in. Nothing below writes a row
# unless `usage-history.json`, beside the log, says {"on": true}. A missing or
# damaged file is OFF. Turning it on takes one approval card; off is immediate.
# Nothing already recorded is deleted by turning it off (`clear()` does that).

CONSENT_NAME = "usage-history.json"
ACTION_ON = "usage_history_on"

#: The same words wherever the switch is explained (both apps show them).
EXPLAIN = ("Atlas keeps no usage history unless you turn this on. If you do, it keeps "
           "numbers only: when each answer or voice turn happened, which AI model "
           "answered, how long each step took, how much text it handled, and how often "
           "speech was missed, and how sure Atlas was of each answer. Never your words or audio, and nothing from private or "
           "Incognito chats. It stays on your PC. You can turn it off or delete it at "
           "any time. While it is on, this PC's own log also keeps technical lines, such as "
           "which model started; those are deleted after 90 days.")

_CARD_LOCK = threading.RLock()
_CARD: dict = {"pending": None}


def consent_path(log_path: Optional[Path] = None) -> Path:
    return (Path(log_path) if log_path else default_path()).with_name(CONSENT_NAME)


def recording_on(log_path: Optional[Path] = None) -> bool:
    try:
        raw = json.loads(consent_path(log_path).read_text(encoding="utf-8"))
        return isinstance(raw, dict) and raw.get("on") is True
    except Exception:                                         # noqa: BLE001
        return False


def set_recording(on: bool, log_path: Optional[Path] = None) -> None:
    p = consent_path(log_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps({"on": bool(on)}), encoding="utf-8")
    os.replace(tmp, p)


def recording_status(log_path: Optional[Path] = None) -> dict:
    with _CARD_LOCK:
        waiting = _CARD["pending"] is not None
    return {"on": recording_on(log_path), "waiting": waiting, "explain": EXPLAIN}


def _tier(action: str) -> str:
    try:
        import jarvis_framework as fw
        return str(fw.action_tier(action))
    except Exception:                                         # noqa: BLE001
        return "unknown"


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail=detail, prompt=prompt)


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-usage-history-card", daemon=True).start()


def _lockdown() -> bool:
    try:
        import jarvis_asks_first
        return bool(jarvis_asks_first.lockdown_on())
    except Exception:                                         # noqa: BLE001
        return False


def _decide(pid: object, log_path, gate) -> None:
    ok = False
    try:
        v = gate(ACTION_ON, {"what": "keep usage history (numbers only)"},
                 "Turn on usage history. " + EXPLAIN)
        get = (lambda k, d=None: v.get(k, d)) if isinstance(v, dict) else (
            lambda k, d=None: getattr(v, k, d))
        ok = (get("tier", "ask") == "ask" and get("allowed") is True
              and get("outcome") in (None, "approved"))
    except Exception:                                         # noqa: BLE001
        ok = False
    with _CARD_LOCK:
        if _CARD["pending"] is not pid:
            return                    # turned off while the card was up
        try:
            if ok and not _lockdown():
                set_recording(True, log_path)
        finally:
            _CARD["pending"] = None


def request_recording(enabled, *, path: Optional[Path] = None,
                      gate: Optional[Callable] = None,
                      tier_of: Optional[Callable[[str], str]] = None,
                      spawn: Optional[Callable] = None,
                      lockdown: Optional[Callable[[], bool]] = None) -> tuple:
    """POST /api/voice-stats/recording {"enabled": bool}. (code, body). OFF at
    once; ON through ONE approval card."""
    if not isinstance(enabled, bool):
        return 400, {"ok": False, "error": 'need {"enabled": true|false}'}

    def out(code, message):
        return code, {"ok": True, "message": message, **recording_status(path)}

    if not enabled:
        with _CARD_LOCK:
            _CARD["pending"] = None   # approving a waiting card now does nothing
            try:
                set_recording(False, path)
            except Exception as exc:                          # noqa: BLE001
                return 500, {"ok": False,
                             "error": f"could not save the setting ({type(exc).__name__})"}
        return out(200, "Usage history is off. Nothing more is recorded. What was already "
                        "kept stays until you delete it.")
    if (lockdown or _lockdown)():
        return 409, {"ok": False, "error": "Lockdown is on, so nothing can be loosened - "
                                           "turn Lockdown off first."}
    if recording_on(path):
        return out(200, "Usage history is already on.")
    tier = (tier_of or _tier)(ACTION_ON)
    if tier != "ask":
        return 503, {"ok": False, "error": (
            f"{ACTION_ON} is tier {tier!r} in jarvis-framework.toml; this setting needs a "
            f"person to say yes, so it must be 'ask'")}
    with _CARD_LOCK:
        if _CARD["pending"] is not None:
            return out(202, "A card to turn this on is already waiting for your approval.")
        pid = _CARD["pending"] = object()
    try:
        (spawn or _spawn)(lambda: _decide(pid, path, gate or _gate))
    except Exception:                                         # noqa: BLE001
        with _CARD_LOCK:
            _CARD["pending"] = None
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return out(202, "Waiting for your approval. Nothing is recorded unless you approve "
                    "the card, on your PC or phone.")


class SpeedLog:
    """JSON lines, added at the end, oldest dropped past `MAX_BYTES`. Never raises: a speed log that can break an
    answer is worse than no speed log."""

    _lock = threading.Lock()

    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path) if path else default_path()

    def append(self, row: dict) -> bool:
        if not recording_on(self.path):
            return False              # usage history is opt-in: off writes nothing
        clean = _clean(row)
        if "kind" not in clean:
            return False
        clean["v"] = SCHEMA
        clean.setdefault("at", int(time.time()))
        line = json.dumps(clean, separators=(",", ":"), sort_keys=True) + "\n"
        try:
            with self._lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(line)
                    size = f.tell()
                if size > MAX_BYTES:
                    self._trim()
            return True
        except OSError:
            return False

    def _trim(self) -> None:
        """Keep the newest `KEEP_BYTES`, whole rows only. Written beside the file
        and swapped in, so a power cut leaves the old file or the new one. A
        trim that fails changes nothing and is tried again on the next row."""
        tmp = self.path.with_name(self.path.name + ".tmp")
        try:
            with open(self.path, "rb") as f:
                f.seek(-KEEP_BYTES, os.SEEK_END)
                f.readline()                    # probably cut in half
                kept = f.read()
            tmp.write_bytes(kept)
            os.replace(tmp, self.path)
        except OSError:
            try:
                tmp.unlink()
            except OSError:
                pass

    def tail(self, n: int = 200, kind: Optional[str] = None,
             max_bytes: int = 512 * 1024) -> list:
        """The last `n` rows (of one kind, if given), oldest first. Reads at
        most `max_bytes` from the end of the file, whatever its size."""
        try:
            with open(self.path, "rb") as f:
                f.seek(0, os.SEEK_END)
                size = f.tell()
                f.seek(max(0, size - max_bytes))
                raw = f.read()
        except OSError:
            return []
        lines = raw.split(b"\n")
        if len(raw) == max_bytes and size > max_bytes:
            lines = lines[1:]          # the first line is probably cut in half
        rows = []
        for ln in lines:
            ln = ln.strip()
            if not ln:
                continue
            try:
                r = json.loads(ln.decode("utf-8", "replace"))
            except ValueError:
                continue
            if not isinstance(r, dict):
                continue
            if kind and r.get("kind") != kind:
                continue
            rows.append(_clean(r))
        return rows[-n:] if n > 0 else []


# ==========================================================================
#   Item 11 - timing one answer while it streams past
# ==========================================================================

def _count_words(text: str, in_word: bool) -> tuple:
    """Words started in `text`, carrying whether the previous piece ended
    mid-word - a word split across two stream pieces is still one word."""
    n = 0
    for ch in text:
        if ch.isspace():
            in_word = False
        elif not in_word:
            in_word = True
            n += 1
    return n, in_word


class Meter:
    """Watches one answer's bytes go past and times them.

    Usage, in the chat route:

        meter = Meter(model)            # before the request to Ollama
        ...
        meter.feed(chunk)               # for every chunk relayed to the client
        ...
        meter.finish(lane)              # once, after the stream ends normally

    Understands the three shapes that reach /api/chat: OpenAI-style server
    sent events (`data: {...}` lines, what Ollama's /v1/chat/completions
    streams), Ollama's own newline-delimited JSON (`{"message":...}` lines,
    ending with a `done` line that carries Ollama's exact timings), and a
    single JSON body when streaming was off.

    `feed` and `finish` never raise. A stream that is cut off (the phone
    dropped out) is simply never finished, so it is never recorded - a
    half-answer's speed is not a speed.
    """

    _MAX_BUFFER = 1024 * 1024

    def __init__(self, model: str = "", *, tools: bool = False,
                 clock: Callable[[], float] = time.monotonic):
        self.model = model or ""
        self.tools = bool(tools)
        self._clock = clock
        self._t0 = clock()
        self._first = None          # clock() at the first word
        self._buf = b""
        self._saw_lines = False     # any SSE/NDJSON line parsed at all
        self._overflow = False
        self._in_word = False
        self.words = 0
        self.deltas = 0             # content pieces - roughly one per token
        self.usage_tokens = None    # OpenAI `usage.completion_tokens`
        self.prompt_tokens = None
        self.cached_tokens = None   # `usage.prompt_tokens_details.cached_tokens`
        self.noted = None           # note_prompt()'s totals, for a tool-loop answer
        self.ollama = None          # Ollama's own final timings, if sent
        self.was_loaded = None      # note_loaded()
        self.spoken = None          # note_voice()
        self.live = None
        self.keep = True            # do_not_record()
        self._done = False

    # -- reading -----------------------------------------------------------

    def feed(self, chunk: bytes) -> None:
        try:
            self._feed(chunk)
        except Exception:
            pass

    def _feed(self, chunk: bytes) -> None:
        if not chunk or self._done:
            return
        if isinstance(chunk, str):
            chunk = chunk.encode("utf-8", "replace")
        self._buf += chunk
        while b"\n" in self._buf:
            line, self._buf = self._buf.split(b"\n", 1)
            self._line(line.strip())
        if len(self._buf) > self._MAX_BUFFER:
            # A non-streamed body this large is not something we will parse;
            # drop it rather than hold it.
            self._buf = b""
            self._overflow = True

    def _line(self, line: bytes) -> None:
        if not line:
            return
        if line.startswith(b"data:"):
            line = line[5:].strip()
            if line == b"[DONE]":
                self._saw_lines = True
                return
        if not line.startswith(b"{"):
            return
        try:
            obj = json.loads(line.decode("utf-8", "replace"))
        except ValueError:
            return
        if isinstance(obj, dict):
            self._saw_lines = True
            self._object(obj, streamed=True)

    def _object(self, obj: dict, *, streamed: bool) -> None:
        text = ""
        choices = obj.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            part = choices[0].get("delta") if streamed else None
            if not isinstance(part, dict):
                part = choices[0].get("message")
            if isinstance(part, dict) and isinstance(part.get("content"), str):
                text = part["content"]
        msg = obj.get("message")
        if not text and isinstance(msg, dict) and isinstance(msg.get("content"), str):
            text = msg["content"]                           # Ollama native
        if not text and isinstance(obj.get("response"), str):
            text = obj["response"]                          # /api/generate
        if text:
            if self._first is None:
                self._first = self._clock()
            self.deltas += 1
            n, self._in_word = _count_words(text, self._in_word)
            self.words += n
        usage = obj.get("usage")
        if isinstance(usage, dict):
            ct, pt = usage.get("completion_tokens"), usage.get("prompt_tokens")
            if isinstance(ct, int) and not isinstance(ct, bool):
                self.usage_tokens = ct
            if isinstance(pt, int) and not isinstance(pt, bool):
                self.prompt_tokens = pt
            details = usage.get("prompt_tokens_details")
            cached = details.get("cached_tokens") if isinstance(details, dict) else None
            if isinstance(cached, int) and not isinstance(cached, bool):
                self.cached_tokens = cached
        if obj.get("done") is True:
            t = timing_from_reply(obj)
            if t:
                self.ollama = t

    def note_prompt(self, *, prompt_tokens=None, cached_tokens=None,
                    completion_tokens=None, rounds=None, conversation=None,
                    tools_used=None, prompt_eval_ms=None, load_ms=None) -> None:
        """The chat tool loop's own count (jarvis_agent.PROMPT_USAGE): the
        prompt tokens of every request this answer made to the model, how many
        of them Ollama reused instead of reading again, and how many tokens the
        model read back as its answers. The loop re-writes the stream the
        client sees, so those counts never pass through feed(). Numbers only;
        anything else is ignored."""
        def num(v):
            return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None
        self.noted = {"prompt_tokens": num(prompt_tokens), "cached_tokens": num(cached_tokens),
                      "completion_tokens": num(completion_tokens),
                      "prompt_rounds": num(rounds),
                      "conversation": conversation, "tools_used": tools_used,
                      "prompt_eval_ms": num(prompt_eval_ms), "load_ms": num(load_ms)}

    # -- the row -------------------------------------------------------------

    def row(self, model: Optional[str] = None, *, tools: Optional[bool] = None) -> dict:
        end = self._clock()
        streamed = self._saw_lines
        if not streamed and self._buf and not self._overflow:
            # Streaming was off: one JSON body. It has no "first word" of its
            # own - the whole answer arrived at once - so none is recorded.
            try:
                obj = json.loads(self._buf.decode("utf-8", "replace"))
                if isinstance(obj, dict):
                    self._object(obj, streamed=False)
            except ValueError:
                pass
            self._first = None
        self._buf = b""
        total_ms = max(0, int(round((end - self._t0) * 1000)))
        first_ms = (None if self._first is None
                    else max(0, int(round((self._first - self._t0) * 1000))))
        gen_s = (end - self._first) if self._first is not None else None

        wps = None
        if gen_s and gen_s >= 0.05 and self.words >= 2:
            wps = self.words / gen_s

        tokens, tps, source = None, None, None
        if self.ollama and self.ollama.get("tokens_per_s"):
            tokens, tps, source = (self.ollama.get("tokens"),
                                   self.ollama["tokens_per_s"], "ollama")
        elif self.usage_tokens:
            tokens, source = self.usage_tokens, "usage"
            if gen_s and gen_s >= 0.05:
                tps = self.usage_tokens / gen_s
        elif (self.noted or {}).get("completion_tokens"):
            # THE CHAT TOOL LOOP'S OWN TOTAL (R7, 2026-11-16). The model's own
            # `usage.completion_tokens`/`eval_count`, summed over this answer's
            # requests and handed over by note_prompt(). It is the MODEL's
            # figure, not one counted here, so it is called "usage" exactly
            # like one a relayed stream carried - and it is the same number the
            # cost of the answer is worked out from, instead of the content
            # pieces counted below. (The pieces stay the fallback: they are the
            # only thing there is when the model reports nothing.)
            tokens, source = self.noted["completion_tokens"], "usage"
            if gen_s and gen_s >= 0.05:
                tps = tokens / gen_s
        elif self.deltas:
            tokens, source = self.deltas, "deltas"
            if gen_s and gen_s >= 0.05 and self.deltas >= 2:
                tps = self.deltas / gen_s

        return _clean({
            "kind": "answer",
            "at": int(time.time()),
            "model": model if model is not None else self.model,
            "tools": self.tools if tools is None else bool(tools),
            "streamed": streamed,
            "model_was_loaded": self.was_loaded,
            "spoken": self.spoken,
            "live": self.live,
            "first_word_ms": first_ms,
            "total_ms": total_ms,
            "words": self.words,
            "words_per_s": wps,
            "tokens": tokens,
            "tokens_per_s": tps,
            "token_source": source,
            "prompt_tokens": (self.ollama or {}).get(
                "prompt_tokens", self.prompt_tokens
                if self.prompt_tokens is not None else (self.noted or {}).get("prompt_tokens")),
            "cached_tokens": (self.cached_tokens if self.cached_tokens is not None
                              else (self.noted or {}).get("cached_tokens")),
            "prompt_rounds": (self.noted or {}).get("prompt_rounds"),
            "prompt_eval_ms": (self.noted or {}).get("prompt_eval_ms"),
            "load_ms": (self.noted or {}).get("load_ms"),
            "conversation": (self.noted or {}).get("conversation"),
            "tools_used": (self.noted or {}).get("tools_used"),
            # The model's own count of what it read back, under its own name -
            # the same figure `tokens` carries when the model reported one, and
            # None when it reported none. Never 0 as a stand-in for "unknown":
            # a 0 here is a number the model sent, and an unknown is said as an
            # unknown (R7, 2026-11-16).
            "completion_tokens": tokens if source in ("ollama", "usage") else None,
        })

    def finish(self, model: Optional[str] = None, *, tools: Optional[bool] = None,
               log: Optional[SpeedLog] = None,
               gpu: Optional[Callable[[str], Optional[int]]] = None,
               background: bool = True) -> Optional[dict]:
        """Record this answer. Once only; never raises.

        The graphics-card share is looked up afterwards - it is a loopback
        call with its own timeout - and, by default, on a background thread,
        so the answer that has just finished is not held open for it.
        """
        if self._done:
            return None
        self._done = True
        if getattr(_current, "meter", None) is self:
            _current.meter = None
        try:
            row = self.row(model, tools=tools)
        except Exception:
            return None
        # E3: what this answer cost, when it was a paid cloud lane. Recorded
        # HERE, from the figures this Meter has just measured, because every
        # line of jarvis_hud.py's streaming loop belongs to a patch-stack hunk -
        # see jarvis_chatbot_api.note_answer_spend for the measurement that
        # showed it. Before the "nothing was said" return below on purpose: a
        # cloud answer that came back empty was still charged for its prompt.
        # A local turn writes nothing, and a failure here is never the reason an
        # answered turn reports an error.
        try:
            import jarvis_chatbot_api
            spent = jarvis_chatbot_api.note_answer_spend(row)
            if isinstance(spent, (int, float)) and not isinstance(spent, bool) and spent > 0:
                row["cost_cents"] = round(float(spent) * 100, 2)
        except Exception:
            pass
        if not row.get("words") and not row.get("tokens"):
            return None               # nothing was said; nothing to time
        if not self.keep:
            return None               # a private or Incognito turn
        target = log or SpeedLog()
        lookup = gpu or on_gpu_percent

        def _write():
            try:
                pct = lookup(row.get("model", ""))
                if isinstance(pct, int) and not isinstance(pct, bool):
                    row["on_gpu_percent"] = max(0, min(100, pct))
            except Exception:
                pass
            target.append(row)

        if background:
            threading.Thread(target=_write, name="jarvis-speed", daemon=True).start()
        else:
            _write()
        return row


#: The Meter start() made on this thread, until it finishes: where
#: note_prompt() puts the chat tool loop's counts. jarvis_hud.py calls
#: start(), jarvis_agent.run_local_turn and finish() on the one request
#: thread, so this links them without a change to jarvis_hud.py.
_current = threading.local()


def start(model: str = "", *, tools: bool = False) -> Optional[Meter]:
    """For the hook in jarvis_hud.py: a Meter, or None if anything at all
    goes wrong. Timing is bookkeeping and must never cost an answer."""
    try:
        m = Meter(model, tools=tools)
        _current.meter = m
        return m
    except Exception:
        return None


def note_prompt(*, prompt_tokens=None, cached_tokens=None,
                completion_tokens=None, rounds=None, conversation=None,
                tools_used=None, prompt_eval_ms=None, load_ms=None) -> bool:
    """jarvis_agent's prompt and answer counts for the answer being timed on
    this thread (Meter.note_prompt). False, and nothing kept, when no answer is
    being timed here. Never raises."""
    try:
        m = getattr(_current, "meter", None)
        if m is None or m._done:
            return False
        m.note_prompt(prompt_tokens=prompt_tokens, cached_tokens=cached_tokens,
                      completion_tokens=completion_tokens, rounds=rounds,
                      conversation=conversation, tools_used=tools_used,
                      prompt_eval_ms=prompt_eval_ms, load_ms=load_ms)
        return True
    except Exception:
        return False


def note_voice(spoken: bool, live: bool = False) -> None:
    """jarvis_agent: whether the answer being timed on this thread followed a
    spoken question, and an Atlas Live one. Never raises."""
    m = getattr(_current, "meter", None)
    if m is not None and not m._done:
        m.spoken, m.live = bool(spoken), bool(live)


def do_not_record() -> None:
    """jarvis_agent, for a private or Incognito turn: the answer being timed on
    this thread is not written to the file. What a paid cloud answer cost is
    still counted. Never raises."""
    m = getattr(_current, "meter", None)
    if m is not None:
        m.keep = False


def note_loaded(model: str, base: str,
                get: Optional[Callable[[str], dict]] = None) -> Optional[bool]:
    """For jarvis_agent, BEFORE its first request: is `model` already in memory
    at `base`? One /api/ps read on this PC (loads nothing, half a second at
    most), and only when an answer is being timed on this thread. It does not
    see a reload Ollama makes because the context size changed. Never raises."""
    try:
        m = getattr(_current, "meter", None)
        if m is None or m._done:
            return None
        m.was_loaded = is_loaded(model, base=base,
                                 get=get or (lambda u: _get_json(u, timeout=0.5)))
        return m.was_loaded
    except Exception:
        return None


def _same_model(a: str, b: str) -> bool:
    a, b = (a or "").strip(), (b or "").strip()
    if not a or not b:
        return False
    if a == b:
        return True
    strip = lambda s: s[:-7] if s.endswith(":latest") else s
    return strip(a) == strip(b)


def on_gpu_percent(model: str) -> Optional[int]:
    """How much of `model` is on the graphics card right now, from
    jarvis_models.offload_status() (gpu-offload.patch) - which asks Ollama's
    /api/ps on loopback and never loads anything. None when it cannot say."""
    try:
        import jarvis_models as MM  # type: ignore
        st = MM.offload_status(timeout=2.0)
    except Exception:
        return None
    for m in (st or {}).get("models") or []:
        if _same_model(str(m.get("name", "")), model):
            pct = m.get("on_gpu_percent")
            if isinstance(pct, int) and not isinstance(pct, bool):
                return pct
    return None


# ==========================================================================
#   Latency statistics - the middle and the steady state, not the average
# ==========================================================================
#
# Everything above records ONE answer. These three are the arithmetic over a
# list of them, and they are pure: they take numbers and give numbers back.
# They are here, next to the recording, because the module's name is
# misleading - what it keeps is how fast each answer WAS - and a percentile
# of those answers belongs beside them rather than in whatever screen happens
# to want one.
#
# WHY THE MIDDLE AND NOT THE MEAN: one answer that waited on a tool call, a
# model load or the owner's approval is minutes long, and a mean has no
# defence against it. p50 is the answer a person actually experiences; p95 is
# how bad the bad ones are.
#
# WHY A STEADY STATE: an answer after a fresh load pays seconds for the model
# coming back onto the card. Those first readings are not the model being
# slow, so a like-for-like comparison drops them rather than averaging them
# in. `switch(...)`'s own `_side()` already does this by hand for Tripwire
# probes (samples[1:]); `steady_state()` is the same idea for answer times,
# and `compare_latency()` is what the Tripwire sentence is built from.

#: Seconds per millisecond - the stored figures are milliseconds, and a
#: person reading a sentence thinks in seconds above about one.
_MS_PER_S = 1000.0
#: How much of a change counts as a change at all. Below this, two lists are
#: called "about the same" rather than being talked up into a win or a loss.
COMPARE_TOLERANCE = 0.05
#: How many readings each side needs before `compare_latency()` will say
#: anything.
#: Three, because two lists of two can differ by 40% from noise alone and a
#: single reading is a coin toss - "never a win from one sample".
MIN_EACH = 3


def _usable(values: Iterable) -> list:
    """The numbers in `values` that a timing may be worked out from: finite,
    not booleans, not negative. Anything else is dropped rather than allowed
    to poison an average.

    Whole numbers count. A list handed in from a screen often holds `700`
    rather than `700.0`, and a filter that took only floats would quietly
    throw most of a real list away - which is exactly the kind of silent
    wrong answer these three functions exist to avoid.
    """
    out = []
    for v in values or []:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            continue
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if math.isfinite(f) and f >= 0:
            out.append(f)
    return out


def percentiles(values: Iterable, *, points=(50, 95)) -> dict:
    """`{50: p50, 95: p95}` over the usable numbers in `values`.

    Usable means finite and not negative - a `None` from an answer that never
    reported a first word, a `nan`, an infinity or a `"700"` is dropped, not
    treated as zero. `{}` when nothing usable is left.

    Linear interpolation between the two nearest readings (the same rule
    numpy and statistics.quantiles use), so p50 of [400, 600] is 500 and p95
    of ten readings lands between the ninth and the tenth. A point outside
    0-100 is clamped, and a nonsense point is skipped rather than raising.
    """
    vals = sorted(_usable(values))
    out: dict = {}
    if not vals:
        return out
    for p in points or ():
        if isinstance(p, bool) or not isinstance(p, (int, float)):
            continue
        if not math.isfinite(float(p)):
            continue
        frac = min(100.0, max(0.0, float(p))) / 100.0
        if len(vals) == 1:
            val = vals[0]
        else:
            pos = frac * (len(vals) - 1)
            lo = int(math.floor(pos))
            hi = min(lo + 1, len(vals) - 1)
            val = vals[lo] + (pos - lo) * (vals[hi] - vals[lo])
        out[int(round(float(p)))] = round(float(val), 1)
    return out


def steady_state(values: Iterable, *, drop: int = 2) -> Optional[float]:
    """The mean of `values` after dropping the first `drop` readings.

    The first answers after a model is loaded pay for it coming back onto the
    graphics card (and for the first prompt being read cold), so they are not
    the model being slow. Dropping them gives a like-for-like number.

    `None` when nothing usable is left - an empty list, a single reading with
    the default drop of 2, or `drop` so large it eats the list. The count is
    taken over the USABLE readings, not the raw list, so a `None` left by an
    answer that reported no first word is not one of the two dropped and does
    not push a real reading out of the average. A `drop` of 0 or less means
    the whole list. Never raises.
    """
    vals = _usable(values)
    try:
        n = int(drop)
    except (TypeError, ValueError):
        n = 2
    if n > 0:
        vals = vals[n:]
    if not vals:
        return None
    return round(float(statistics.fmean(vals)), 1)


def compare_latency(before: Iterable, after: Iterable) -> str:
    """One plain sentence for the Tripwire: how two lists of first-word times
    compare, in seconds.

    NAMED `compare_latency`, NOT `compare` (2026-10-06): this file already has
    a `compare(old, new, old_model, new_model)` for the switch's own probe
    summaries, and a second definition under the same name silently won -
    leaving this one unreachable and its callers crashing on a list. One name,
    one job.

        "first word: before p50 1.8 s, after p50 1.5 s (faster)"

    The middle (p50) of each list is used, not the mean - one answer that
    waited on a model load or an approval card would carry a mean anywhere.
    Lower is better here: a first word that takes less time is faster.

    "not enough numbers to compare yet" until BOTH lists hold `MIN_EACH`
    (three) usable readings. A comparison from one sample each is a coin toss,
    so it is refused rather than guessed at - this never claims a win from one
    sample. A change smaller than `COMPARE_TOLERANCE` (5%) is "about the
    same", because a tenth of a second either way is noise.

    Always one sentence, never a number on its own: the verdict is spelled
    out after it in brackets, so no screen has to invent the wording.
    """
    b = _usable(before)
    a = _usable(after)
    if len(b) < MIN_EACH or len(a) < MIN_EACH:
        return "not enough numbers to compare yet"

    def p50(xs: list) -> float:
        pos = 0.5 * (len(xs) - 1)
        lo = int(math.floor(pos))
        hi = min(lo + 1, len(xs) - 1)
        return xs[lo] + (pos - lo) * (xs[hi] - xs[lo])

    was, now = p50(sorted(b)), p50(sorted(a))
    if not was:
        # Before was zero, so a ratio is meaningless; give the two figures and
        # say so, rather than dividing by nothing.
        return (f"first word: before p50 {was / _MS_PER_S:.1f} s, "
                f"after p50 {now / _MS_PER_S:.1f} s (no percentage: the earlier figure was zero)")
    change = (now - was) / was
    if abs(change) < COMPARE_TOLERANCE:
        verdict = "about the same"
    elif change < 0:
        verdict = "faster"
    else:
        verdict = "slower"
    return (f"first word: before p50 {was / _MS_PER_S:.1f} s, "
            f"after p50 {now / _MS_PER_S:.1f} s ({verdict})")


# ==========================================================================
#   What the screens read
# ==========================================================================

def usage_report(rows: list, *, conversation=None, since=None, until=None) -> dict:
    """Token totals from the answer rows, for "how many tokens did this chat use".

    `conversation` keeps one chat; `since`/`until` are epoch seconds (`until`
    exclusive). Only rows that carry a token count are added, and the rows that
    do not are counted as `uncounted`, so a total is never quietly low. Numbers
    only, taken from the rows - nothing is estimated here.
    """
    answers = prompt = completion = uncounted = 0
    by_model: dict = {}
    by_tool: dict = {}
    first = last = None
    for r in rows or ():
        if r.get("kind") != "answer":
            continue
        at = r.get("at")
        if conversation is not None and r.get("conversation") != conversation:
            continue
        if since is not None and not (isinstance(at, (int, float)) and at >= since):
            continue
        if until is not None and not (isinstance(at, (int, float)) and at < until):
            continue
        p, c = r.get("prompt_tokens"), r.get("completion_tokens")
        if c is None and r.get("token_source") in ("ollama", "usage"):
            c = r.get("tokens")
        answers += 1
        if p is None and c is None:
            uncounted += 1
            continue
        prompt += int(p or 0)
        completion += int(c or 0)
        m = by_model.setdefault(r.get("model") or "unknown", {"answers": 0, "tokens": 0})
        m["answers"] += 1
        m["tokens"] += int(p or 0) + int(c or 0)
        for t in r.get("tools_used") or ():
            by_tool[t] = by_tool.get(t, 0) + int(p or 0) + int(c or 0)
        if isinstance(at, (int, float)):
            first = at if first is None else min(first, at)
            last = at if last is None else max(last, at)
    return {"answers": answers, "uncounted": uncounted, "prompt_tokens": prompt,
            "completion_tokens": completion, "total_tokens": prompt + completion,
            "by_model": by_model, "by_tool": by_tool, "first_at": first, "last_at": last}


def summary(rows: list) -> dict:
    """Per model: how many answers, and the middle value of each speed.

    First-word time leaves out answers that used tools: those include the
    tool calls and any wait for your approval, so they would make a fast
    model look slow for reasons that have nothing to do with the model.
    """
    by: dict = {}
    for r in rows:
        if r.get("kind") != "answer" or not r.get("model"):
            continue
        by.setdefault(r["model"], []).append(r)
    out = {}
    for model, rs in by.items():
        out[model] = {
            "answers": len(rs),
            "median_first_word_ms": _median(r.get("first_word_ms") for r in rs
                                            if not r.get("tools")),
            # First-word time split by whether the model had to be loaded
            # (answers with no tools only, like the figure above).
            "median_first_word_ms_loaded": _median(
                r.get("first_word_ms") for r in rs
                if not r.get("tools") and r.get("model_was_loaded") is True),
            "median_first_word_ms_not_loaded": _median(
                r.get("first_word_ms") for r in rs
                if not r.get("tools") and r.get("model_was_loaded") is False),
            "median_tokens_per_s": _median(r.get("tokens_per_s") for r in rs),
            "median_words_per_s": _median(r.get("words_per_s") for r in rs),
            "median_on_gpu_percent": _median(r.get("on_gpu_percent") for r in rs),
            # Milestone 7 (2026-09-28): the middle share of the prompt Ollama
            # reused rather than read again - reused_percent() below. Only
            # answers that carry both counts; None when none do (older rows,
            # an older Ollama, or a turn that never asked for the counts).
            "median_reused_percent": _median(reused_percent(r) for r in rs),
            "reused_answers": sum(1 for r in rs if reused_percent(r) is not None),
            "last_at": max((r.get("at") or 0) for r in rs) or None,
        }
    return out


def reused_percent(row: dict) -> Optional[float]:
    """How much of one answer's prompt Ollama reused from its prompt cache,
    as a percentage: `cached_tokens` out of `prompt_tokens`.

    What the two numbers are (Ollama's own code, read 2026-09-28, not run):
    its OpenAI endpoint sends `usage.prompt_tokens` = the prompt's
    `prompt_eval_count`, and `usage.prompt_tokens_details.cached_tokens` =
    `prompt_eval_cached_count`, the part of it found already read from the
    last request (openai/openai.go). `prompt_eval_count` counts the WHOLE
    prompt, cached part included: Ollama's own `--verbose` printout works
    out the part actually read as `prompt_eval_count - cached`
    (api/types.go, Metrics.Summary). So this is "the share Ollama did not
    have to read again". For a tool turn both are summed over its requests
    to the model (prompt_rounds), so it is the share over the whole turn.

    None when either count is missing (an older row, an older Ollama, a
    relayed turn whose request never asked) or the prompt is empty. Capped at
    100, in case the two numbers ever come from different requests."""
    if not isinstance(row, dict):
        return None
    pt, ct = row.get("prompt_tokens"), row.get("cached_tokens")
    for v in (pt, ct):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0:
            return None
    if pt <= 0:
        return None
    return round(min(100.0, 100.0 * ct / pt), 1)


def slowdown(rows: list, model: str, *, recent: int = 10, before: int = 20,
             threshold: float = 0.30) -> Optional[dict]:
    """Has `model` got noticeably slower lately? Compares the middle speed of
    its last `recent` answers with the `before` answers ahead of them. Says
    nothing at all until there are enough answers for the comparison to mean
    something - a verdict from three answers would be noise."""
    rs = [r for r in rows if r.get("kind") == "answer" and _same_model(r.get("model", ""), model)
          and isinstance(r.get("tokens_per_s"), (int, float))]
    if len(rs) < recent + before:
        return None
    now = _median(r["tokens_per_s"] for r in rs[-recent:])
    then = _median(r["tokens_per_s"] for r in rs[-(recent + before):-recent])
    if not now or not then:
        return None
    drop = (then - now) / then
    return {
        "slower": drop >= threshold,
        "change_percent": round(-drop * 100, 1),
        "recent_tokens_per_s": now,
        "earlier_tokens_per_s": then,
    }


def last_answer_note(rows: list) -> Optional[str]:
    """One plain sentence about the newest answer, for the "speed meter".

    Said here so both apps draw the same words. Numbers only; None when no
    answer has been timed yet. A local answer says "no cloud cost recorded"; a
    paid cloud answer says the estimated cost, never a bare 0.
    """
    for r in reversed(rows or ()):
        if r.get("kind") != "answer":
            continue
        ms = r.get("total_ms")
        if not isinstance(ms, (int, float)) or isinstance(ms, bool) or ms <= 0:
            continue
        parts = [f"Last answer: {ms / 1000:.1f} s"]
        tps = r.get("tokens_per_s")
        if isinstance(tps, (int, float)) and not isinstance(tps, bool) and tps > 0:
            parts.append(f"{tps:.0f} tokens a second")
        c = r.get("cost_cents")
        if isinstance(c, (int, float)) and not isinstance(c, bool) and c > 0:
            parts.append("cloud cost about %s (an estimate)" % (
                "under 1 cent" if c < 1 else f"{c:.0f} cents"))
        else:
            parts.append("no cloud cost recorded")
        return ", ".join(parts) + "."
    return None


def view(limit: int = 20, log: Optional[SpeedLog] = None,
         current: Optional[str] = None) -> dict:
    """The `speed` block of GET /api/models. Numbers only, never raises."""
    try:
        lg = log or SpeedLog()
        rows = lg.tail(2000)      # spoken turns share the file with answers
        answers = [r for r in rows if r.get("kind") == "answer"][-500:]
        switches = [r for r in rows if r.get("kind") == "switch"]
        out = {
            "available": True,
            "recent": answers[-max(0, min(limit, 100)):],
            "by_model": summary(answers),
            "last_switch": switches[-1] if switches else None,
            # Said here, so no screen has to build its own sentence from the
            # numbers and get it subtly different from the other screen.
            "last_switch_note": None,
            "last_answer_note": last_answer_note(answers),
            "slowdown": None,
            "note": ("How fast recent answers were. Numbers only - no words "
                     "of any conversation are kept - in a file on this PC."),
        }
        if switches:
            s = switches[-1]
            old = ({"tokens_per_s": s.get("old_tokens_per_s"),
                    "source": s.get("old_source")}
                   if s.get("old_tokens_per_s") else None)
            new = ({"tokens_per_s": s.get("new_tokens_per_s")}
                   if s.get("new_tokens_per_s") else None)
            c = compare(old, new, s.get("old_model", ""), s.get("new_model", ""))
            out["last_switch_note"] = c["note"] + " " + c["quality_note"]
        # jarvis_models.current_model() is passed straight in by the hook;
        # its exact return shape is not visible from this repository, so a
        # name is dug out of a dict too, and anything else is ignored.
        if isinstance(current, dict):
            current = current.get("ref") or current.get("name") or current.get("model")
        if isinstance(current, str) and current.strip():
            sd = slowdown(answers, current.strip())
            if sd:
                out["slowdown"] = sd
                if sd["slower"]:
                    out["note"] = (
                        f"The last 10 answers were about {abs(sd['change_percent']):.0f}% "
                        f"slower than the 20 before them, on the same model. "
                        "Something changed: an Ollama update, another program "
                        "using the graphics card, or the model no longer fitting "
                        "on it. The graphics-card line above says which, if it "
                        "is the last one.")
        return out
    except Exception as exc:
        return {"available": False, "note": f"could not be read: {type(exc).__name__}"}


# ==========================================================================
#   Item 12 - the speed check when the model is switched
# ==========================================================================
#
# Tripwire (jarvis_tripwire.py, on the owner's PC, not in this repository)
# already runs a few fixed probes on the outgoing model before a swap and on
# the incoming one after it. Ollama's own replies carry exact timings, so the
# cheapest correct design is for Tripwire to hand each probe's reply here:
#
#     speed = jarvis_speed.SwitchSpeed(old_model, new_model)
#     ... before the swap, for each probe:   speed.add("old", reply)
#     ... after the swap, for each probe:    speed.add("new", reply)
#     result["speed"] = speed.finish()       # also writes one "switch" row
#
# If a probe goes through the OpenAI-compatible endpoint (whose replies carry
# no timings), wrap the call instead: `reply = speed.timed("old", lambda: ...)`.
#
# If Tripwire cannot be changed at all, `measure(model)` runs three fixed
# prompts of its own. Read the note on it about the OLD model first.

#: About nothing in particular, and nothing from any conversation - the same
#: rule the Tripwire probes follow (jarvis-framework.toml section 21).
FIXED_PROMPTS = (
    "Count from one to twenty in words, separated by commas.",
    "List the seven days of the week, one per line.",
    "In two sentences, explain what a thermometer measures.",
)


def timing_from_reply(reply: dict) -> Optional[dict]:
    """Ollama's own timings, from a native /api/generate or /api/chat reply
    (or the final `done` line of a stream). Durations there are nanoseconds.
    None when the reply does not carry them - the OpenAI-compatible
    endpoint's replies do not."""
    if not isinstance(reply, dict):
        return None
    ec, ed = reply.get("eval_count"), reply.get("eval_duration")
    if not isinstance(ec, int) or not isinstance(ed, int) or ed <= 0 or ec <= 0:
        return None
    ld = reply.get("load_duration") if isinstance(reply.get("load_duration"), int) else 0
    pd = (reply.get("prompt_eval_duration")
          if isinstance(reply.get("prompt_eval_duration"), int) else 0)
    pc = reply.get("prompt_eval_count")
    return {
        "tokens": ec,
        "tokens_per_s": round(ec / (ed / 1e9), 2),
        # Loading plus reading the prompt is what stands between asking and
        # the first word, on Ollama's own clock.
        "first_word_ms": int(round((ld + pd) / 1e6)),
        "load_ms": int(round(ld / 1e6)),
        "prompt_tokens": pc if isinstance(pc, int) and not isinstance(pc, bool) else None,
    }


def _side(samples: list, source: Optional[str] = None) -> Optional[dict]:
    if not samples:
        return None
    return {
        "probes": len(samples),
        "tokens_per_s": _median(s.get("tokens_per_s") for s in samples),
        # The first probe pays for loading the model; the middle of the rest
        # is the steady-state first-word time. With one probe, it is all
        # there is.
        "first_word_ms": _median(s.get("first_word_ms") for s in
                                 (samples[1:] if len(samples) > 1 else samples)),
        "load_ms": samples[0].get("load_ms"),
        "source": source,
    }


def compare(old: Optional[dict], new: Optional[dict], old_model: str = "",
            new_model: str = "") -> dict:
    """A plain-words result for Tripwire's screen. Speed only."""
    out = {
        "old_model": old_model, "new_model": new_model,
        "old": old, "new": new, "change_percent": None,
        "quality_note": ("This measures speed only. It cannot tell you whether "
                         "the new model's answers are better or worse."),
    }
    o = (old or {}).get("tokens_per_s")
    n = (new or {}).get("tokens_per_s")
    if n and o:
        pct = round((n - o) / o * 100, 1)
        out["change_percent"] = pct
        if abs(pct) < 10:
            verdict = "about the same speed"
        elif pct > 0:
            verdict = f"about {pct:.0f}% faster"
        else:
            verdict = f"about {abs(pct):.0f}% slower"
        how = {"measured": "", "stored": " (the old number is from the last time it was measured)",
               "answers": " (the old number is from its recent real answers)"}.get(
                   (old or {}).get("source") or "measured", "")
        out["note"] = (f"Old: {o:.0f} tokens/s. New: {n:.0f} tokens/s. "
                       f"The new model is {verdict}{how}.")
    elif n:
        out["note"] = (f"New: {n:.0f} tokens/s. There is no earlier measurement "
                       "of the old model to compare it with.")
    else:
        out["note"] = "Speed could not be measured this time."
    return out


class SwitchSpeed:
    """Collects Tripwire's probe timings for one model switch."""

    def __init__(self, old_model: str, new_model: str, *,
                 clock: Callable[[], float] = time.monotonic):
        self.old_model, self.new_model = old_model or "", new_model or ""
        self._clock = clock
        self._samples = {"old": [], "new": []}
        self.old_source: Optional[str] = "measured"

    def add(self, side: str, reply: Optional[dict] = None, *,
            wall_ms: Optional[float] = None) -> None:
        """One probe's reply. Never raises; an unknown side is ignored."""
        try:
            if side not in self._samples:
                return
            t = timing_from_reply(reply) if reply is not None else None
            if t is None and wall_ms is not None:
                # No Ollama timings: the wall clock is all there is, and it
                # can only give a first-word figure, not a rate.
                t = {"first_word_ms": int(round(wall_ms)), "tokens_per_s": None}
            if t is not None:
                self._samples[side].append(t)
        except Exception:
            pass

    def add_measured(self, side: str, m: dict) -> None:
        """A `measure()` result, for when Tripwire's own probes cannot be
        timed and this module ran its fixed prompts instead."""
        if side in self._samples and m and m.get("ok"):
            self._samples[side].append({"tokens_per_s": m.get("tokens_per_s"),
                                        "first_word_ms": m.get("first_word_ms"),
                                        "load_ms": m.get("load_ms")})

    def timed(self, side: str, call: Callable[[], dict]) -> dict:
        """Run one probe through `call`, timing it; returns its reply
        unchanged. Exceptions from `call` propagate - that is Tripwire's
        business, not this module's."""
        t0 = self._clock()
        reply = call()
        self.add(side, reply if isinstance(reply, dict) else None,
                 wall_ms=(self._clock() - t0) * 1000)
        return reply

    def use_stored_old(self, log: Optional[SpeedLog] = None) -> bool:
        """When the old model was not measured before the swap, fall back to
        what is on file: its last measurement, else its recent answers."""
        if self._samples["old"]:
            return True
        lg = log or SpeedLog()
        rows = lg.tail(500)
        bench = [r for r in rows if r.get("kind") == "bench"
                 and _same_model(r.get("model", ""), self.old_model)]
        if bench:
            b = bench[-1]
            self._samples["old"].append({"tokens_per_s": b.get("tokens_per_s"),
                                         "first_word_ms": b.get("first_word_ms"),
                                         "load_ms": b.get("load_ms")})
            self.old_source = "stored"
            return True
        s = summary(rows).get(self.old_model)
        if s and s.get("median_tokens_per_s"):
            self._samples["old"].append({"tokens_per_s": s["median_tokens_per_s"],
                                         "first_word_ms": s.get("median_first_word_ms")})
            self.old_source = "answers"
            return True
        self.old_source = None
        return False

    def result(self) -> dict:
        return compare(_side(self._samples["old"], self.old_source),
                       _side(self._samples["new"], "measured"),
                       self.old_model, self.new_model)

    def finish(self, log: Optional[SpeedLog] = None) -> dict:
        """The result, plus one "switch" row on file - and a "bench" row for
        the new model, so the NEXT switch away from it has a number to
        compare against without having to load it again."""
        try:
            if not self._samples["old"]:
                self.use_stored_old(log)
            res = self.result()
            lg = log or SpeedLog()
            old, new = res.get("old") or {}, res.get("new") or {}
            if new.get("tokens_per_s"):
                lg.append({"kind": "bench", "model": self.new_model,
                           "probes": new.get("probes"),
                           "tokens_per_s": new.get("tokens_per_s"),
                           "first_word_ms": new.get("first_word_ms"),
                           "load_ms": new.get("load_ms")})
            lg.append({"kind": "switch", "old_model": self.old_model,
                       "new_model": self.new_model,
                       "old_tokens_per_s": old.get("tokens_per_s"),
                       "new_tokens_per_s": new.get("tokens_per_s"),
                       "old_first_word_ms": old.get("first_word_ms"),
                       "new_first_word_ms": new.get("first_word_ms"),
                       "change_percent": res.get("change_percent"),
                       "old_source": old.get("source")})
            return res
        except Exception as exc:
            return {"note": f"Speed could not be measured: {type(exc).__name__}",
                    "old": None, "new": None, "change_percent": None}


def ollama_url() -> str:
    for name in ("OLLAMA_URL", "OLLAMA_HOST"):
        v = (os.environ.get(name) or "").strip()
        if v:
            if "://" not in v:
                v = "http://" + v
            # 0.0.0.0 is how a server is told to listen everywhere; it is not
            # an address anything can connect TO. This machine is.
            return v.rstrip("/").replace("://0.0.0.0", "://127.0.0.1")
    return "http://127.0.0.1:11434"


def is_loopback(url: str) -> bool:
    try:
        host = urllib.parse.urlsplit(url).hostname or ""
    except ValueError:
        return False
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _post_json(url: str, payload: dict, timeout: float = 120.0) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"},
                                 method="POST")
    with _urlopen(req, timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _get_json(url: str, timeout: float = 4.0) -> dict:
    with _urlopen(url, timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _urlopen(req, timeout: float):
    """Ollama on this PC, never through a proxy (CONN-1): a set HTTPS_PROXY
    would otherwise carry the request - model names and the fixed test
    prompts - to the proxy. jarvis_local_http is shipped alongside."""
    try:
        import jarvis_local_http
    except ImportError:
        return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            req, timeout=timeout)
    return jarvis_local_http.urlopen(req, timeout)


def is_loaded(model: str, *, base: Optional[str] = None,
              get: Optional[Callable[[str], dict]] = None) -> Optional[bool]:
    """Is `model` in memory right now? /api/ps, which loads nothing. None if
    Ollama did not answer or the address is not this machine."""
    base = (base or ollama_url()).rstrip("/")
    if not is_loopback(base):
        return None
    try:
        body = (get or _get_json)(f"{base}/api/ps")
    except Exception:
        return None
    return any(_same_model(str(m.get("name") or m.get("model") or ""), model)
               for m in (body or {}).get("models") or [])


def measure(model: str, *, base: Optional[str] = None,
            post: Optional[Callable[[str, dict], dict]] = None,
            prompts: Iterable[str] = FIXED_PROMPTS,
            log: Optional[SpeedLog] = None) -> dict:
    """Time `model` on the fixed prompts, through Ollama's native
    /api/generate, and put one "bench" row on file.

    THIS LOADS THE MODEL if it is not already loaded - that is what running a
    prompt means. So it is for the NEW model, after the switch, which is
    being loaded anyway. For the OLD model, call it only BEFORE the swap and
    only if `is_loaded(old)` is true: on an 8 GB card, loading the old model
    back after the switch pushes the new one off the card. `SwitchSpeed.
    use_stored_old()` is the answer when the old model is not loaded.

    Refuses unless Ollama's address is this machine. Sends no num_ctx: a
    different context size would make Ollama reload the model, and the
    measurement would then be of a different configuration from the one in
    use. The options sent (a 64-token cap, temperature 0, a fixed seed) are
    per-request and change nothing about the loaded model.
    """
    base = (base or ollama_url()).rstrip("/")
    if not is_loopback(base):
        return {"model": model, "ok": False, "probes": 0,
                "note": (f"Not measured: Ollama's address ({base}) is not this "
                         "PC, and the speed check only talks to this PC.")}
    call = post or _post_json
    samples = []
    for p in prompts:
        try:
            reply = call(f"{base}/api/generate", {
                "model": model, "prompt": p, "stream": False,
                "options": {"num_predict": 64, "temperature": 0, "seed": 7},
            })
        except Exception as exc:
            return {"model": model, "ok": False, "probes": len(samples),
                    "note": f"Ollama stopped answering during the check: {type(exc).__name__}"}
        t = timing_from_reply(reply)
        if t:
            samples.append(t)
    side = _side(samples, "measured")
    if not side:
        return {"model": model, "ok": False, "probes": 0,
                "note": "Ollama answered, but without timing numbers."}
    (log or SpeedLog()).append({"kind": "bench", "model": model,
                                "probes": side["probes"],
                                "tokens_per_s": side["tokens_per_s"],
                                "first_word_ms": side["first_word_ms"],
                                "load_ms": side["load_ms"]})
    return dict(side, model=model, ok=True)


# ==========================================================================
#   "How Atlas is doing" - the voice and Live stats page (2026-12-31)
# ==========================================================================
#
# The owner's choice: Atlas keeps the timing history (numbers only, on this
# PC) and shows it on a page, on the PC and the phone. Nothing new is kept
# here: the page reads the same speed.jsonl - the answer rows, the "voice"
# rows jarvis_voice_flow writes, the phone's "phone" rows and the "missed"
# rows. Only totals leave this module: no row, no conversation id.

#: A week of one comparison; the "before" week is the seven days before it.
STATS_DAYS = 7
#: Each side needs this many before a sentence says faster or slower.
STATS_MIN_EACH = 10
STATS_PATHS = ("/api/voice-stats", "/api/voice-stats/delete", "/api/voice-stats/phone")

#: (field, words) for the steps of a spoken turn, on this PC.
STAGE_WORDS = (
    ("end_wait_ms", "Waiting for you to finish"),
    ("stt_ms", "Turning speech into words"),
    ("owner_check_ms", "Checking it is you"),
    ("heard_ms", "From your words arriving to hearing them"),
    ("first_word_step_ms", "The model starting to write"),
    ("say_ms", "Making the first sentence's sound"),
    ("first_audio_ms", "From your words arriving to the first sound"),
)
PHONE_WORDS = (
    ("hearing_ms", "Sending and hearing"),
    ("thinking_ms", "Thinking"),
    ("speaking_ms", "Making and fetching the sound"),
)
MISSED_WORDS = (
    ("not_owner", "Did not sound like you"),
    ("too_short", "Too short to check"),
    ("no_speech", "No speech in the recording"),
    ("no_words", "No words came out"),
    ("echo", "Arrived while Atlas was talking"),
    ("mic_silent", "The microphone heard nothing at all"),
    ("failed", "The check or speech-to-text failed"),
)
NOT_COUNTED = (
    "Counted: questions the AI model answered, and spoken ones it answered. "
    "Not counted: private and Incognito chats, quick commands, cut-off "
    "answers, cloud answers' spoken timings, and anything your phone or PC "
    "never sent here (for example a \"Hey Atlas\" that was not noticed). "
    "Missed speech is counted by reason and time only; a sound refused during "
    "a private chat cannot be told apart, so it is counted too."
)


def _all_rows(log: SpeedLog) -> list:
    return log.tail(10 ** 9, max_bytes=MAX_BYTES + 1024 * 1024)


def _midnight(ts: float) -> float:
    t = time.localtime(ts)
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))


def _day_starts(now: float, count: int) -> list:
    """Local midnights, oldest first, ending with today's. Worked out one day
    at a time, so a clock change does not shift a day."""
    out = [_midnight(now)]
    for _ in range(count - 1):
        out.insert(0, _midnight(out[0] - 43200))
    return out


def _between(rows: list, start: float, end: float, kind: str) -> list:
    return [r for r in rows if r.get("kind") == kind
            and isinstance(r.get("at"), (int, float)) and start <= r["at"] < end]


def _block(rows: list, start: float, end: float) -> dict:
    answers = _between(rows, start, end, "answer")
    voice = _between(rows, start, end, "voice")
    plain = [r for r in answers if not r.get("tools")]
    model = None
    names = [r["model"] for r in answers if r.get("model")]
    if names:
        model = max(set(names), key=names.count)
    return {
        "answers": len(answers),
        "spoken": sum(1 for r in answers if r.get("spoken") is True),
        "typed": sum(1 for r in answers if r.get("spoken") is False),
        "live": sum(1 for r in answers if r.get("live") is True),
        "spoken_turns": len(voice),
        "first_sound_ms": _median(r.get("first_audio_ms") for r in voice),
        "total_first_sound_ms": _median(r.get("total_ms") for r in voice),
        "first_word_ms": _median(r.get("first_word_ms") for r in plain),
        "answer_ms": _median(r.get("total_ms") for r in plain),
        "missed": len(_between(rows, start, end, "missed")),
        "model": model,
    }


def _stage_value(row: dict, field: str):
    if field == "first_word_step_ms":
        a, b = row.get("first_token_ms"), row.get("chat_ms")
        return a - b if a is not None and b is not None and a >= b else None
    return row.get(field)


def _stages(rows: list, words) -> list:
    out = []
    for field, label in words:
        vals = [v for v in (_stage_value(r, field) for r in rows) if v is not None]
        if vals:
            out.append({"key": field, "label": label, "median_ms": _median(vals),
                        "turns": len(vals)})
    return out


def _sentence(now_block: dict, before: dict, values_now: list, values_before: list) -> str:
    """Faster, slower or about the same, in one sentence - only with
    STATS_MIN_EACH in both weeks."""
    if len(values_now) < STATS_MIN_EACH or len(values_before) < STATS_MIN_EACH:
        return ("Not enough spoken answers yet to compare this week with the "
                "week before (at least %d are needed in each)." % STATS_MIN_EACH)
    a, b = _median(values_now), _median(values_before)
    if not b or abs(a - b) / b < COMPARE_TOLERANCE:
        words = "Spoken answers started about as fast as the week before."
    elif a < b:
        words = "Spoken answers started faster than the week before."
    else:
        words = "Spoken answers started slower than the week before."
    if (now_block.get("model") and before.get("model")
            and not _same_model(now_block["model"], before["model"])):
        words += " You also changed the model."
    return words


def stats(log: Optional[SpeedLog] = None, now: Optional[float] = None) -> dict:
    """GET /api/voice-stats: totals for the last STATS_DAYS days against the
    STATS_DAYS before. Numbers and fixed words only. Never raises."""
    try:
        rows = _all_rows(log or SpeedLog())
        now = time.time() if now is None else now
        days = _day_starts(now, STATS_DAYS * 2)
        start, end = days[STATS_DAYS], now + 1
        before_start = days[0]
        this, before = _block(rows, start, end), _block(rows, before_start, start)
        voice = _between(rows, start, end, "voice")
        voice_before = _between(rows, before_start, start, "voice")
        by_day = []
        for i, day in enumerate(days[STATS_DAYS:]):
            nxt = days[STATS_DAYS + i + 1] if i + 1 < STATS_DAYS else end
            answers = _between(rows, day, nxt, "answer")
            by_day.append({"date": time.strftime("%Y-%m-%d", time.localtime(day + 43200)),
                           "answers": len(answers),
                           "spoken": sum(1 for r in answers if r.get("spoken") is True),
                           "today": i == STATS_DAYS - 1})
        missed = _between(rows, start, end, "missed")
        counts = [{"key": k, "label": label,
                   "count": sum(1 for r in missed if r.get("reason") == k)}
                  for k, label in MISSED_WORDS]
        ats = [r["at"] for r in rows if isinstance(r.get("at"), (int, float))]
        return {
            "available": True,
            "days": STATS_DAYS,
            "records_start": time.strftime("%Y-%m-%d", time.localtime(min(ats))) if ats else None,
            "this": this,
            "before": before,
            "sentence": _sentence(this, before,
                                  [r["first_audio_ms"] for r in voice
                                   if r.get("first_audio_ms") is not None],
                                  [r["first_audio_ms"] for r in voice_before
                                   if r.get("first_audio_ms") is not None]),
            "by_day": by_day,
            "stages": _stages(voice, STAGE_WORDS),
            "phone": {"turns": len(_between(rows, start, end, "phone")),
                      "first_sound_ms": _median(r.get("total_ms") for r in
                                                _between(rows, start, end, "phone")),
                      "stages": _stages(_between(rows, start, end, "phone"), PHONE_WORDS)},
            "missed": [c for c in counts if c["count"]],
            "note": NOT_COUNTED,
            "recording": recording_status((log or SpeedLog()).path),
        }
    except Exception as exc:
        return {"available": False, "why": f"The timing history could not be read "
                                           f"({type(exc).__name__}).",
                "recording": recording_status((log or SpeedLog()).path)}


def clear(log: Optional[SpeedLog] = None) -> tuple:
    """Deletes the whole timing history - every row kind. The owner's own
    button, so no card; the file is removed, not emptied of some rows.
    (status, reply); never raises."""
    lg = log or SpeedLog()
    try:
        with SpeedLog._lock:
            try:
                lg.path.unlink()
            except FileNotFoundError:
                pass
            try:
                lg.path.with_name(lg.path.name + ".tmp").unlink()
            except FileNotFoundError:
                pass
        return 200, {"ok": True, "said": "The timing history is deleted."}
    except OSError as exc:
        return 500, {"ok": False, "error": f"It could not be deleted ({type(exc).__name__})."}
