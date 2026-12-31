"""How fast the current answer was - numbers only, in memory on this PC.

WHAT IT IS FOR

"Atlas got slow" has had no answer except a feeling. An Ollama update, a
game holding video memory, or a model that no longer fits on the graphics
card can each make every answer take three times as long, and nothing
records it. The only timings anywhere were one-off measurements written into
docs/MODEL-TOPOLOGY.md by hand.

This module times one answer and keeps its row in PROCESS MEMORY ONLY:

    which model   how long until the first word   how long in total
    words per second   tokens per second   how much of the model was on the
    graphics card   whether tools were used   how big the prompt was and
    how much of it Ollama reused from its prompt cache (counts only)

so the Brain/Models speed line can show the answer that just finished.

LOG-02 (30 December 2026, the owner's no-log rule): automatic per-answer
history is gone. The speed of the current answer is not written to a file and
is gone when Atlas restarts. A private or temporary (Incognito) chat keeps no
speed row at all, not even in memory.

WHAT IS STILL WRITTEN TO speed.jsonl

Only measurements the owner explicitly starts:

  * one "bench" row from `measure()` - the Benchmark button or Tripwire's
    speed check; and
  * one "bench" row plus one "switch" row from `SwitchSpeed.finish()` - the
    speed check run when the model is switched.

`SpeedLog.append()` refuses a row of kind "answer", so automatic answer
history cannot quietly come back. Old answer rows already in a speed.jsonl
are ignored by the screens (`view()`): after a restart there is no answer
history to show.

THE LATENCY STATISTICS (the last section before "What the screens read")

The name of this module is misleading: what it records is how fast answers
WERE, so the arithmetic over a list of them belongs here too. Three pure
functions, each taking and returning numbers and nothing else:

    percentiles(values)          the middle (p50) and the bad tail (p95)
    steady_state(values)         the mean after the cold first answers
    compare_latency(before, after)   one plain sentence for the Tripwire

Down here rather than in a screen, so both screens and the Tripwire work the
same numbers out the same way. They take their own lists; the server no longer
keeps a list of answers.

WHAT IT NEVER KEEPS

No words of the conversation. Not the question, not the answer, not a
summary, not a hash of either. That is enforced in code, not by convention:
every row, in memory or on disk, passes through `_clean()`, which keeps only a
fixed list of field names and only numbers, booleans and a model name. A text
field added by mistake anywhere upstream is dropped on the floor rather than
written. The stream is read while it passes through to count words and time
them; the text itself is never held beyond the one line being parsed.

WHERE IT GOES

The current answer's row lives in this process's memory only
(`current_answer()`). Only the explicit benchmark and model-switch rows above
go to `speed.jsonl`, in the same settings folder everything else in Atlas
uses (`~/.openjarvis` unless OPENJARVIS_CONFIG_DIR says otherwise). That file
is local, append only, and has a size limit (2026-12-22, the owner's yes):
past `MAX_BYTES` the OLDEST rows are dropped until `KEEP_BYTES` are left.
Nothing here opens a network connection except `measure()`, which talks to
Ollama and refuses outright unless Ollama's address is this machine. There is
no upload, no leaderboard and no analytics, and there will not be - OpenJarvis
has all three and they are exactly the part not taken.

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
#: The only row kinds `SpeedLog.append()` accepts now. "answer" is absent on
#: purpose: automatic per-answer history is removed (LOG-02, 2026-12-30).
_WRITE_KINDS = frozenset({"bench", "switch"})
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
}
# model_was_loaded: was the model already in memory when this answer asked for
# it? False means the wait included loading it. Absent means not known.
_BOOL_FIELDS = {"tools", "streamed", "model_was_loaded"}
_NAME_FIELDS = {"model", "old_model", "new_model"}
#: Small closed vocabularies. A value outside its list is dropped.
_ENUM_FIELDS = {
    "kind": {"answer", "bench", "switch"},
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

class SpeedLog:
    """The explicit-measurement store: JSON lines for "bench" and "switch"
    rows, added at the end, oldest dropped past `MAX_BYTES`. Never raises: a
    speed log that can break an answer is worse than no speed log. Rows of
    kind "answer" are refused (LOG-02)."""

    _lock = threading.Lock()

    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path) if path else default_path()

    def append(self, row: dict) -> bool:
        clean = _clean(row)
        if clean.get("kind") not in _WRITE_KINDS:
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
        most `max_bytes` from the end of the file, whatever its size. Reading
        old "answer" rows still works; the screens simply no longer read them
        (`view()` asks for "switch" rows only)."""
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
    """Watches one answer's bytes go past, times them, and keeps the current
    answer's row in process memory (not on disk).

    Usage, in the chat route:

        meter = Meter(model)            # before the request to Ollama
        ...
        meter.feed(chunk)               # for every chunk relayed to the client
        ...
        meter.finish(lane)              # once, after the stream ends normally;
                                        # keeps the row in memory only

    Understands the three shapes that reach /api/chat: OpenAI-style server
    sent events (`data: {...}` lines, what Ollama's /v1/chat/completions
    streams), Ollama's own newline-delimited JSON (`{"message":...}` lines,
    ending with a `done` line that carries Ollama's exact timings), and a
    single JSON body when streaming was off.

    `feed` and `finish` never raise. A stream that is cut off (the phone
    dropped out) is simply never finished, so its speed is never remembered -
    a half-answer's speed is not a speed. `finish` writes NOTHING to
    `speed.jsonl`; only `measure()` and `SwitchSpeed.finish()` write the
    explicit benchmark/switch rows. A private or temporary (Incognito) chat
    is not remembered either.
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
        """Time this answer and keep its row in MEMORY for the current answer.
        Once only; never raises. Nothing is written to `speed.jsonl`.

        `log` is accepted only so an older caller passing one does not break;
        it is never written to for an answer row (LOG-02, 2026-12-30).

        The graphics-card share is looked up afterwards - it is a loopback
        call with its own timeout - and, by default, on a background thread,
        so the answer that has just finished is not held open for it. A
        private or temporary (Incognito) chat is not remembered at all.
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
        if _no_speed_row():
            return row                 # private/temporary: no row, even in memory
        seq = _remember_answer(row)
        lookup = gpu or on_gpu_percent

        def _apply_gpu():
            try:
                pct = lookup(row.get("model", ""))
                if isinstance(pct, int) and not isinstance(pct, bool):
                    row["on_gpu_percent"] = max(0, min(100, pct))
                    _update_answer(row, seq)
            except Exception:
                pass

        if background:
            threading.Thread(target=_apply_gpu, name="jarvis-speed", daemon=True).start()
        else:
            _apply_gpu()
        return row


#: The current answer's row, in PROCESS MEMORY ONLY - no file, no history.
#: The speed of the answer that just finished, for the Brain/Models speed
#: line. `finish()` replaces it; a private or temporary (Incognito) chat never
#: calls `_remember_answer()`. Gone when Atlas restarts.
_memory_lock = threading.Lock()
_latest_answer: Optional[dict] = None
_latest_seq = 0


def _no_speed_row() -> bool:
    """True for a private or temporary (Incognito) chat, which keeps no speed
    row at all - not on disk and not in memory. The flags come from
    `jarvis_private_chat`; when that module cannot answer, doubt reads as
    private (fail closed), exactly as its own gate does."""
    try:
        import jarvis_private_chat
        return bool(jarvis_private_chat.in_private_turn()
                    or jarvis_private_chat.in_incognito_turn())
    except ImportError:
        return False               # an older install without the gate module
    except Exception:
        return True


def _remember_answer(row: dict) -> int:
    """Replace the current answer, in memory only. Returns its sequence id so
    a late graphics-card lookup cannot overwrite a newer answer."""
    global _latest_answer, _latest_seq
    clean = _clean(row)
    with _memory_lock:
        _latest_seq += 1
        _latest_answer = clean
        return _latest_seq


def _update_answer(row: dict, seq: int) -> None:
    """Add the late graphics-card share to the current answer if it is still
    the same answer (same sequence id)."""
    global _latest_answer
    clean = _clean(row)
    with _memory_lock:
        if seq == _latest_seq:
            _latest_answer = clean


def current_answer() -> Optional[dict]:
    """The current answer's speed row, from process memory, or None. Numbers
    only; a copy, so a caller cannot change what the screens read. There is
    no answer history: after a restart this is None until the next answer."""
    with _memory_lock:
        return dict(_latest_answer) if _latest_answer is not None else None


def recent_answers() -> list:
    """This process's answers, which is at most the current one. Kept for
    callers that want the same shape as the old row list."""
    cur = current_answer()
    return [cur] if cur is not None else []


def clear_memory() -> None:
    """Forget the current answer held in memory. For tests and a fresh start;
    nothing on disk is touched."""
    global _latest_answer, _latest_seq
    with _memory_lock:
        _latest_answer = None
        _latest_seq = 0


#: The Meter start() made on this thread, until it finishes: where
#: note_prompt() puts the chat tool loop's counts. jarvis_hud.py calls
#: start(), jarvis_agent.run_local_turn and finish() on the one request
#: thread, so this links them without a change to jarvis_hud.py.
_current = threading.local()


def start(model: str = "", *, tools: bool = False) -> Optional[Meter]:
    """For the hook in jarvis_hud.py: a Meter, or None if anything at all
    goes wrong. Timing is bookkeeping and must never cost an answer. Its
    answer row stays in memory and is never written to a file."""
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
    """One plain sentence about the newest answer row given, for the "speed
    meter". `view()` passes the current answer from memory, so this is the
    answer that just finished and is not a history.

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
    """The `speed` block of GET /api/models. Numbers only, never raises.

    The current answer's speed comes from process memory (`current_answer()`),
    never from answer rows on disk; there is no answer history (LOG-02). The
    only thing read from `speed.jsonl` here is the last explicit model-switch
    measurement (`kind == "switch"`), which the owner started by switching
    model. `by_model` is therefore always empty and `slowdown` always None:
    both needed a retained history. `last_answer_note` is the current answer.
    """
    try:
        lg = log or SpeedLog()
        switches = lg.tail(500, kind="switch")
        cur = current_answer()
        answers = [cur] if cur is not None else []
        taken = answers[-max(0, min(limit, 100)):] if limit and limit > 0 else []
        out = {
            "available": True,
            # At most the current answer, from memory; never old file rows.
            "recent": taken,
            # Empty on purpose: no per-answer history is kept, so there is no
            # median over recent answers to show. Kept for older clients.
            "by_model": {},
            "last_switch": switches[-1] if switches else None,
            # Said here, so no screen has to build its own sentence from the
            # numbers and get it subtly different from the other screen.
            "last_switch_note": None,
            "last_answer_note": last_answer_note(answers),
            "slowdown": None,
            "note": ("How fast the current answer was. Kept in memory only "
                     "while Atlas is running - answer speed is not written to "
                     "a file, so after a restart there is no answer history. "
                     "Benchmark and model-switch measurements you started are "
                     "kept in speed.jsonl. Numbers only - no words of any "
                     "conversation."),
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
        the last explicit measurement of it on file (`kind == "bench"`).

        Answer rows are NOT read: automatic answer history is gone (LOG-02),
        and after a restart there is none to fall back to. A "bench" row is an
        explicit measurement (`measure()` or an earlier switch's new-model
        row), so it is the one stored number that is still a measurement."""
        if self._samples["old"]:
            return True
        lg = log or SpeedLog()
        bench = [r for r in lg.tail(500, kind="bench")
                 if _same_model(r.get("model", ""), self.old_model)]
        if bench:
            b = bench[-1]
            self._samples["old"].append({"tokens_per_s": b.get("tokens_per_s"),
                                         "first_word_ms": b.get("first_word_ms"),
                                         "load_ms": b.get("load_ms")})
            self.old_source = "stored"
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
