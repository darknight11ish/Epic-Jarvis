"""jarvis_big_coder.py - the 30B coder: all three cards, with Atlas paused.

WHAT THIS IS, AND WHY IT EXISTS

One model the owner measured and asked for by name:
`qwen3-coder-30b-a3b-ud-q3-k-xl` (13,806,312,608 B, UD-Q3_K_XL, Apache 2.0). It
is the best coder and the fastest writer ever measured on this PC - 10/10 on
the project's coding test, ~101 / 76.5 / 76.3 tokens a second on the three
bench prompts, and no thinking mode to default on and return an empty answer.
Its cost is the whole reason it is a MODE and not a model: its GPU-resident
footprint is 14,813 MiB at the smallest context tested, against an 8,192 MiB
card, so it needs the whole pool and cannot sit beside anything. Measured for
it on 2026-11-07 with all three cards: zero CPU spill at 49,152 tokens,
83.8 tokens a second after a 900-word prompt, cold load 31.6 s. The same-night
two-card control (same q8_0 cache, 32,768 tokens) read 60.6 tokens a second and a
69.6 s cold load; the 2026-11-03 shipped record used the default f16 cache and
read 80.4 at 36.0 s, so it is not a like-for-like baseline and the gain over
today's lane is small - the wider zero-spill window is the change
(`docs/MEASURED-2026-11-07-THREE-GPU.md`).

THE OWNER'S DECISION, WHICH THIS FILE IMPLEMENTS AND DOES NOT RE-LITIGATE

  1. It is OFF by default. Nothing loads and nothing downloads until the owner
     turns the switch on AND asks for the mode.
  2. It is NEVER resident beside the everyday lane. That lane is paused (its
     model unloaded, proved from /api/ps) BEFORE it is loaded, and if the lane
     will not go, the mode refuses and loads NOTHING.
  3. The pause is announced BEFORE it starts - the card the owner sees names
     the everyday lane, its model and its context, and the sentence goes out
     before the first unload.
  4. When the mode ends, the everyday lane comes back EXACTLY as it was:
     11436 qwen3.5:9b at 196608 on the RTX 2060, with zero spill. That is
     PROVED from /api/ps - model, context and spill - and a lane that does
     not come back is reported as a failure rather than glossed over. Since
     2026-11-18 there is ONE always-on lane: the coding lane on 11435
     (`qwen3:8b` at 16384) is RETIRED, so nothing here pauses or restores a
     second lane. General's 26B is NOT on this lane - it is a heavy preset on
     the pooled lane (port 11450), because the everyday lane is pinned to the
     single 12 GB RTX 2060 and a 15.50 GiB model there would spill.

REUSE, NOT A SECOND SUPERVISOR

`jarvis_power_switch.py` already knows how to unload a lane, load a model and
prove it from /api/ps, and how to preload one at the lane's own context instead
of Ollama's small default. None of that is re-invented here. The one thing this
mode needs that nothing else does is a server that can SEE every card: the
everyday lane is the owner's own server on port 11436, and since 2026-11-18 it
is the one always-on lane, so a model can never be loaded beside it without
two copies fighting for the same cards. This file starts ONE `ollama serve` for
the mode, with no `CUDA_VISIBLE_DEVICES` (every card) and `OLLAMA_VULKAN=0`
(without which CUDA_VISIBLE_DEVICES silently falls back to Vulkan onto the
other card - `jarvis_picture_card.py` records that trap), on its own port, and
stops it when the mode ends. It never touches the lane server, which is the
owner's.

WHAT IS GATED (rule 4)

  * Turning the switch ON is ONE approval card, action `change_own_config`,
    tier "ask" - the same shape `jarvis_backup.py` and `jarvis_big_model.py`
    use for an opt-in setting. Turning it OFF is immediate.
  * Pausing the lanes and loading the model goes through `power_manage`, the
    action that already governs what is on the graphics cards (standby frees
    them). The owner's shipped tier is "auto"; set it to "ask" and a card
    appears, exactly as for standby.

REFUSED, WITH THE REASON, NEVER SILENTLY

  * the switch is off;
  * a multi-step task is running (pausing the everyday lane under it would
    break it);
  * a lane is still resident after being asked to unload - the mode will not
    run beside it, and nothing is loaded;
  * the model loads with any spill (`size_vram < size`) beyond the caller's own
    measured allowance - or at the wrong context - and it is unloaded again and
    the lane is restored. This mode never passes an allowance, so for it that
    is any spill at all; the one measured exception is the Coding preset's
    pooled lane, which passes its own cap to `load_coder` (2026-11-03);
  * a lane does not come back exactly as it was - said plainly, with what
    /api/ps shows instead.

NOTHING HERE DOWNLOADS ANYTHING, and nothing leaves this PC: every call is to
loopback through `jarvis_local_http`, and only model names and numbers are
sent.
"""
from __future__ import annotations

import collections
import json
import os
import re
import subprocess
import threading
import time
import urllib.request
from typing import Callable, NamedTuple, Optional

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

#: The model, the tag it is imported under, and the file it came from.
MODEL = "qwen3-coder-30b-a3b-ud-q3-k-xl"
MODEL_BYTES = 13806312608
MODEL_SHA256 = "69cd7578d77dffc0b17e34bad9ef998d08ae0e20ccceef21bad4e7eb3d8c553b"

#: The largest context measured to load with ZERO spill across ALL THREE cards
#: (2026-11-07, `docs/MEASURED-2026-11-07-THREE-GPU.md`): 49,152 tokens loaded
#: at 16.2 GiB with nothing in system RAM, 83.8 tok/s warm after a 900-word
#: prompt. 65,536 also loaded with zero spill but measured 59.06 tok/s, below
#: the 75 tok/s bar the owner set for this preset, so it is not the window this
#: mode asks for. The old two-card split measured 28,672 as its own ceiling.
NUM_CTX = 49152

#: The measured minimum is all three cards: on two cards the same 32,768 window
#: loaded with zero spill but at 60.6 tok/s and a 69.6 s cold load, and on one
#: card no context fits at all. The mode starts Ollama with no
#: `CUDA_VISIBLE_DEVICES` pin, so the engine sees every card; the count is read
#: from nvidia-smi for the words, never assumed.
NEEDS_CARDS = 3
BIG_PORT = 11450

#: The opt-in switch, and the two gate actions this mode uses. Both already
#: exist in jarvis_gate/jarvis_asks_first, so this feature invents no new
#: action for the owner's "What asks first" page to describe.
ACTION_ON = "change_own_config"
ACTION_POWER = "power_manage"

SWITCH_FILE = "big-coder.json"
SETTLE_S = 6.0

#: The PAUSE's own window and poll, and they are deliberately not SETTLE_S
#: (2026-11-28). The owner met this live on the phone's Brain screen: "the pooled
#: lane did not start: Atlas did not pause every model it must ... still loaded
#: - qwen3.5:9b on port 11436". `pause_lanes` did already poll before this
#: change, but only for SETTLE_S's 6 s at 0.25 s; a 9B holding a 196,608-token
#: KV cache can take longer than that to hand its VRAM back, and the read that
#: called it "still loaded" rolled back a start that would have worked a few
#: seconds later. So the pause now asks `/api/ps` every UNLOAD_POLL_S for up to
#: UNLOAD_SETTLE_S, and a lane that never clears is reported with how long it
#: waited instead of being called a failure after the sixth second.
#: `_settle`'s faster poll stays what it was: it settles the LOAD too, which is
#: a different question (a model that has not appeared yet).
UNLOAD_POLL_S = 0.5
UNLOAD_SETTLE_S = 15.0
STATE: dict = {}
_STATE_LOCK = threading.Lock()


class Lane(NamedTuple):
    port: int
    model: str
    ctx: int
    card: str
    uuid: str
    why: str
    #: Bytes of that lane's load this code will accept outside video memory.
    #: 0 is the rule for the everyday lane, as it always was: 11436 holds the
    #: 9B at 196,608 and it fits the 2060. (A HEAVY preset's measured spill is
    #: allowed by the pooled lane's own mode row, not here, because General's
    #: 26B runs on 11450 now - see `jarvis_presets`.)
    spill_allowance: int = 0


#: The owner's ONE always-on lane, exactly as it must come back. The coding
#: lane on port 11435 (`qwen3:8b` at 16384) is RETIRED as of 2026-11-18 - the
#: owner's words are "i dont need a separate coding lane on any preset. each
#: preset should be dedicated to one preset local ai model." - so this tuple
#: holds one entry and nothing here pauses, restores or starts a second lane.
#: It is the RTX 2060 at 11436 and it still exists because Documents & Notes
#: keeps the 9B at 196,608 tokens there. General's 26B is a
#: HEAVY preset on the pooled lane (11450), not on this one: the 2060 cannot
#: hold 15.50 GiB, and external review ruled on 2026-11-18 that it must not be
#: pointed here.
LANES = (
    Lane(11436, "qwen3.5:9b", 196608, "RTX 2060",
         "GPU-1ba04124-85de-3b44-bacc-7b7d9f0d8bee", "the everyday lane"),
)


# --------------------------------------------------------------------------
#   The modes ONE pooled three-card server can carry (Wave-9 Lane 3)
# --------------------------------------------------------------------------
#
# WHAT THIS IS. The pooled lane was the Coding preset's own lane: one Ollama
# across all three cards, one fixed model and window. The owner's Wave-9 packet
# asks for the same lane to be able to load the two models the 2026-11-07
# three-card sweep measured for the heavy presets, `deep_think`
# (`gemma4:31b-it-qat`) and `creative`
# (`orcarouter/Qwen3.8-27B-Uncensored:q4_K_M`), as well as `coding`.
#
# THE DEFAULTS DO NOT MOVE. `coding` is still what every existing caller gets
# when it passes no mode: same model, same 49,152-token window, same zero-spill
# rule. A mode is a CAPABILITY here, not a preset change - the packet is
# explicit that a shipped preset default may only change after a measured
# promotion result (the bar `jarvis_bench.PROMOTION_PAIRS` applies).
#
# WHERE THE NUMBERS COME FROM. Every window and measured sentence below is a
# row of docs/MEASURED-2026-11-07-THREE-GPU.md, run on THIS PC's three cards on
# 2026-11-07. A mode whose window was never measured does not exist here.

class Mode(NamedTuple):
    key: str
    label: str
    model: str
    num_ctx: int
    measured_words: str
    spill_allowance: int
    needs_cards: int
    suites: tuple
    decode_floor: Optional[float]
    model_bytes: Optional[int]
    model_sha256: str


#: Every mode the pooled lane can load, `coding` first because it is the
#: default. `suites`/`decode_floor` are the promotion bar for that domain
#: (`jarvis_bench.PROMOTION_PAIRS`); `None` means "not a preset default, so no
#: floor to clear".
MODES = (
    Mode("coding", "Coding", MODEL, NUM_CTX,
         "measured on all three cards with no CPU spill at 83.8 tokens a second",
         0, NEEDS_CARDS, ("speed", "coding"), 75.0, MODEL_BYTES, MODEL_SHA256),
    Mode("deep_think", "Deep think", "gemma4:31b-it-qat", 32768,
         "measured on all three cards with no CPU spill at 15.5 tokens a second",
         0, NEEDS_CARDS, ("speed", "general"), None, None, ""),
    Mode("creative", "Creative", "orcarouter/Qwen3.8-27B-Uncensored:q4_K_M",
         32768,
         "measured on all three cards with no CPU spill; the 2026-11-18 "
         "re-measurement read 9.04-13.05 tokens a second over seven clean "
         "samples (median 9.99), not the 17.7 first recorded",
         0, NEEDS_CARDS, ("speed", "general"), None, None, ""),
)

#: The mode a caller gets when it does not name one. Kept as a constant so a
#: test can prove the default did not move.
DEFAULT_MODE = "coding"

MODE_KEYS = tuple(m.key for m in MODES)


def _preset_modes() -> tuple:
    """The preset layer's pooled modes (`medical`, `general-uncensored` and the
    measured candidates), as `Mode` rows.

    `jarvis_presets.pooled_modes()` is read lazily; a backend without it keeps
    the three modes above. `MODES`, `MODE_KEYS` and `modes_view()` do NOT gain
    the preset rows - the big-coder route's `handle_post` still accepts only the
    three, so a preset mode can only be started through the preset apply.
    """
    try:
        import jarvis_presets as P
        rows = P.pooled_modes()
    except Exception:
        return ()
    out = []
    for r in rows:
        if not r.get("key") or not r.get("model") or not r.get("num_ctx"):
            continue
        out.append(Mode(str(r["key"]), str(r.get("label") or ""),
                        str(r["model"]), int(r["num_ctx"]),
                        str(r.get("measured_words") or ""),
                        int(r.get("spill_allowance") or 0),
                        int(r.get("needs_cards") or NEEDS_CARDS),
                        (), None, None, ""))
    return tuple(out)


def mode_profile(key: Optional[str] = None) -> Mode:
    """The named mode, or `coding`. An UNKNOWN key is not silently the coding
    mode: it raises, so a typo in a route is a refusal rather than a 30B model
    loaded under the wrong sentence."""
    want = str(key or DEFAULT_MODE).strip().lower()
    for m in tuple(MODES) + _preset_modes():
        if m.key == want:
            # Since 2026-12-21 the Coding PRESET runs Gemma 4 26B (mode
            # `coding-gemma4`) and its slider belongs to that row, so this
            # coder mode keeps its own measured window.
            return m
    raise ValueError(f"{key!r} is not one of the pooled modes: "
                     + ", ".join(m.key for m in tuple(MODES) + _preset_modes()))


def modes_view() -> list:
    """Every mode as plain data a screen can list. Read-only."""
    return [{"key": m.key, "label": m.label, "model": m.model,
             "num_ctx": m.num_ctx, "measured_words": m.measured_words,
             "needs_cards": m.needs_cards, "decode_floor": m.decode_floor,
             "is_default": m.key == DEFAULT_MODE} for m in MODES]



def _bare(name) -> str:
    """A model name without a ":latest" Ollama adds for itself."""
    x = str(name or "").strip()
    return x[:-7] if x.endswith(":latest") else x


def _same(a, b) -> bool:
    return _bare(a) == _bare(b)


def _url(port: int) -> str:
    return f"http://127.0.0.1:{int(port)}"


# --------------------------------------------------------------------------
#   This PC only: the config folder, the audit log, the event bus
# --------------------------------------------------------------------------


def config_dir():
    """The folder the owner's small settings files live in - the same one
    `jarvis_thinking.py` uses, so a backup of one folder keeps them all."""
    try:
        if fw is not None:
            return fw.CONFIG_DIR
    except Exception:
        pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return os.path.expanduser(env)
    return os.path.join(os.path.expanduser("~"), ".openjarvis")


def switch_path() -> str:
    return os.path.join(str(config_dir()), SWITCH_FILE)


def _read_switch() -> dict:
    try:
        with open(switch_path(), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_switch(data: dict) -> Optional[str]:
    try:
        p = switch_path()
        d = os.path.dirname(p)
        if d:
            os.makedirs(d, exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1, sort_keys=True)
        os.replace(tmp, p)
    except OSError as exc:
        return f"could not save the switch ({type(exc).__name__})"
    return None


def enabled() -> bool:
    """The owner's opt-in switch. OFF unless the file says otherwise - a
    missing, empty or damaged file is off, never on."""
    return bool(_read_switch().get("on") is True)


def _audit(event: str, detail: dict) -> None:
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


def _publish(kind: str, data: dict) -> None:
    try:
        import jarvis_events
        jarvis_events.BUS.publish(kind, data)
    except Exception:
        pass


def _gate(action: str, detail: dict, prompt: str):
    """jarvis_gate.check(), failing CLOSED on any error - the same shape
    jarvis_power_switch uses."""
    class _Refused:
        allowed = False
        outcome = "refused"

        def __init__(self, reason):
            self.reason = reason
    try:
        import jarvis_gate
    except Exception as exc:
        return _Refused(f"the approval gate is not available here ({exc})")
    try:
        return jarvis_gate.check(action, detail, prompt=prompt)
    except Exception as exc:
        return _Refused(f"the approval gate raised {type(exc).__name__}")


def _running_tasks() -> list:
    try:
        import jarvis_task_control
        return jarvis_task_control.running()
    except Exception:
        return []


# --------------------------------------------------------------------------
#   Loopback HTTP - a thin layer, so the whole world can be faked in a suite
# --------------------------------------------------------------------------


def _urlopen(req, timeout: float):
    import jarvis_local_http
    return jarvis_local_http.urlopen(req, timeout)


def _get_json(url: str, path: str, timeout: float = 4.0) -> Optional[dict]:
    """GET `path` on `url`, or None when it did not answer. Never raises."""
    try:
        req = urllib.request.Request(url + path, method="GET")
        with _urlopen(req, timeout) as r:
            body = r.read().decode("utf-8", "replace")
        out = json.loads(body or "{}")
        return out if isinstance(out, dict) else {}
    except Exception:
        return None


def _post_json(url: str, path: str, body: dict, timeout: float) -> Optional[dict]:
    """POST `body` to `path` on `url`, or None when it did not answer. A
    streamed reply (one JSON object per line) gives its first line."""
    try:
        req = urllib.request.Request(
            url + path, data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        with _urlopen(req, timeout) as r:
            raw = r.read().decode("utf-8", "replace").strip()
        try:
            out = json.loads(raw or "{}")
        except ValueError:
            out = json.loads((raw.splitlines() or ["{}"])[0] or "{}")
        return out if isinstance(out, dict) else {}
    except Exception:
        return None


def ps(url: str) -> Optional[list]:
    """What is loaded on `url` right now, as rows carrying at least
    `name`, `size`, `size_vram` and `context_length`. None when the server did
    not answer (which is not the same as "nothing is loaded"), [] when it
    answered and holds nothing."""
    body = _get_json(url, "/api/ps", 4.0)
    if body is None:
        return None
    out = []
    for m in (body.get("models") or []):
        if not isinstance(m, dict):
            continue
        name = str(m.get("name") or m.get("model") or "").strip()
        if name:
            out.append({"name": name,
                        "context_length": m.get("context_length"),
                        "size": m.get("size"),
                        "size_vram": m.get("size_vram")})
    return out


def _row_for(rows, model) -> Optional[dict]:
    for r in (rows or []):
        if _same(r.get("name"), model):
            return r
    return None


def _spill(row: dict) -> Optional[int]:
    """Bytes NOT in video memory, or None when the server did not say."""
    try:
        return int(row.get("size") or 0) - int(row.get("size_vram") or 0)
    except (TypeError, ValueError):
        return None


#: How much past a MEASURED spill figure a load may land and still count as the
#: measured load (2026-12-08). The slider's figures are one reading, rounded to
#: three decimals of a GiB (0.743 GiB = 797,790,175 B), and two loads of the same
#: model never spill the identical byte count: the live General apply spilled
#: 798,301,879 B, 511,704 B (0.06 %) over, and the old exact rule unloaded a
#: working model and left a 9B answering. The room is 10 % of the allowance, and
#: never less than 64 MiB - a rounding error and run-to-run drift, not a way to
#: let a worse load through (the next rung up, 128K, spills 1.674 GiB against
#: 0.743 GiB, and still fails). A ZERO allowance stays exactly zero: it was
#: measured as zero and means "all of it fits in video memory".
SPILL_TOLERANCE_FRACTION = 0.10
SPILL_TOLERANCE_MIN = 64 * 1024 * 1024


def spill_ceiling(allowed) -> int:
    """The most spill that still passes for a measured `allowed` figure.

    0 stays 0. A positive allowance gets `SPILL_TOLERANCE_FRACTION` of itself,
    or `SPILL_TOLERANCE_MIN`, whichever is larger. Never raises.
    """
    try:
        n = int(allowed or 0)
    except (TypeError, ValueError):
        return 0
    if n <= 0:
        return 0
    return n + max(int(n * SPILL_TOLERANCE_FRACTION), SPILL_TOLERANCE_MIN)


def loaded_row(rows, model):
    """That model's row in a `/api/ps` list, or None. Never raises.

    Public because the Coding preset's pooled lane
    (`jarvis_model_lanes.start_pooled_lane`) reads the SAME row off the same
    server before and after it loads - one matcher, so the two features cannot
    disagree about what "loaded" means.
    """
    return _row_for(rows, model)


def spill_bytes(row):
    """Bytes of that row not in video memory, or None when it did not say."""
    return _spill(row)


def known_on(url: str) -> Optional[bool]:
    """Is `model` imported on this server at all? None when it did not answer.
    Read-only: POST /api/show reads the model's own metadata and loads
    nothing."""
    body = _post_json(url, "/api/show", {"model": MODEL}, 8.0)
    if body is None:
        return None
    return bool(body)


def unload(url: str, model: str) -> bool:
    """Ollama's documented unload: a load with no prompt and keep_alive 0.
    Unloading needs no context - it loads nothing."""
    return _post_json(url, "/api/generate", {"model": model, "keep_alive": 0},
                      20.0) is not None


def load(url: str, model: str, num_ctx: int, keep_alive=None) -> bool:
    """Load `model` now, NAMING the context. A load that names no context
    loads at Ollama's own small default instead of the lane's setting, which
    is the trap jarvis_power_switch.py documents at length; so there is no
    code path here that omits it.

    `keep_alive` is the caller's own residency ask, in Ollama's own units: `-1`
    is its documented "keep it resident until something else evicts it", and
    `None` - the default every existing caller keeps - sends no field at all,
    exactly the request this made before 2026-11-22. It exists for the ONE
    caller that needs a load to outlive Ollama's idle timer: the start-up preset
    (`jarvis_presets.apply_startup_preset`), because a preset the owner marked to
    load at every start is evicted five minutes later otherwise. The option is
    part of THIS request, never a second loader.
    """
    body = {"model": model, "options": {"num_ctx": int(num_ctx)}}
    if keep_alive is not None:
        body["keep_alive"] = keep_alive
    return _post_json(url, "/api/generate", body, 240.0) is not None


def _settle(url: str, model: str, *, gone: bool, settle_s: float = SETTLE_S,
            sleep: Callable[[float], None] = time.sleep) -> Optional[list]:
    """Poll /api/ps until `model` is gone (gone=True) or present (False), or
    the settle time runs out. Returns the last rows read."""
    waited = 0.0
    rows = ps(url)
    while True:
        here = _row_for(rows, model) is not None
        if rows is None or here != (not gone):
            return rows
        if waited >= settle_s:
            return rows
        sleep(0.25)
        waited += 0.25
        rows = ps(url)


def _wait_unloaded(url: str, model: str, *,
                   settle_s: float = UNLOAD_SETTLE_S,
                   poll_s: float = UNLOAD_POLL_S,
                   sleep: Optional[Callable[[float], None]] = None) -> tuple:
    """Poll /api/ps until `model` is gone, or the pause's window runs out.

    `(rows, waited_s, reads)` - the last rows read, how long the poll waited, and
    how many times /api/ps was asked. `rows` is None when the LAST read got no
    answer at all, and that is NOT proof the model left memory: the caller must
    say so rather than count it a pause (the rule `ps` itself states - None is
    not "nothing is loaded").

    This is `pause_lanes`'s own poll and not `_settle`'s (2026-11-28). A lane
    model releasing a 196,608-token KV cache takes longer than SETTLE_S's six
    seconds sometimes, and the owner's phone answered a real Coding click with
    "still loaded - qwen3.5:9b on port 11436" while the model was on its way
    out. The window is generous on purpose: waiting three seconds longer costs
    nothing, and rolling a good start back costs the whole switch.
    """
    waited, reads = 0.0, 0
    sleeper = sleep or time.sleep
    while True:
        rows = ps(url)
        reads += 1
        if rows is not None and _row_for(rows, model) is None:
            return rows, waited, reads
        if waited >= settle_s:
            return rows, waited, reads
        sleeper(poll_s)
        waited += poll_s


# --------------------------------------------------------------------------
#   The one server this mode needs: all three cards, its own port
# --------------------------------------------------------------------------

_SERVER: dict = {}
_SERVER_LOCK = threading.Lock()


# --------------------------------------------------------------------------
#   The server's own log, small and capped
# --------------------------------------------------------------------------
#
# It used to be thrown away, so a model that would not load had no reason
# anywhere (2026-12-31). Ollama writes no prompts at its default level, and
# `_child_env` passes no OLLAMA_DEBUG, so this holds start-up and load lines.

LOG_NAME = "three-card-ollama.log"
LOG_MAX_BYTES = 256 * 1024
_LOG_LINES: collections.deque = collections.deque(maxlen=300)
_LOG_SEQ = 0
_LOG_LOCK = threading.Lock()

#: (what to look for, what it means in plain words), first match wins.
_REASONS = (
    (r"out of memory|cudamalloc failed|unable to allocate|insufficient memory|"
     r"requires more system memory",
     "there was not enough graphics memory (another program or model may be "
     "holding it)"),
    (r"model .{0,80}not found|try pulling it", "the model is not downloaded"),
    (r"only one usage of each socket|address already in use",
     "another program is already using its port"),
    (r"llama runner process has terminated|llama-server process has exited",
     "the part of Ollama that runs the model stopped"),
)


def log_path() -> str:
    return os.path.join(str(config_dir()), LOG_NAME)


def _write_log(line: str, path: str) -> None:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        big = os.path.exists(path) and os.path.getsize(path) > LOG_MAX_BYTES
        with open(path, "w" if big else "a", encoding="utf-8") as fh:
            # Over the cap: start again from the last lines, not from nothing.
            fh.write("".join(x + "\n" for _n, x in list(_LOG_LINES)) if big
                     else line + "\n")
    except OSError:
        pass            # the reason is still kept in memory


def _keep_log(stream, path: str) -> None:
    global _LOG_SEQ
    try:
        for raw in iter(stream.readline, b""):
            line = raw.decode("utf-8", "replace").rstrip()[:600]
            if not line:
                continue
            with _LOG_LOCK:
                _LOG_SEQ += 1
                _LOG_LINES.append((_LOG_SEQ, line))
                _write_log(line, path)
    except (OSError, ValueError):
        pass


def load_reason(since: int = 0) -> str:
    """Why the server's log says a load failed, in plain words; "" if it does
    not say. Only lines written after `since` (a `log_mark()`) are read."""
    with _LOG_LOCK:
        lines = [x for n, x in _LOG_LINES if n > since]
    text = "\n".join(lines).lower()
    for pattern, words in _REASONS:
        if re.search(pattern, text):
            return words
    for line in reversed(lines):
        if re.search(r"level=error|\berror\b", line, re.IGNORECASE):
            found = re.search(r'(?:err|error|msg)="([^"]+)"', line)
            return "Ollama said: " + (found.group(1) if found else line)[:160]
    return ""


def log_mark() -> int:
    with _LOG_LOCK:
        return _LOG_SEQ


def _why_from_log(since: int) -> str:
    reason = load_reason(since)
    if not reason:
        return ""
    return f": {reason}. Details are in {log_path()}"


def _child_env(port: int) -> dict:
    """What the mode's own `ollama serve` inherits. Windows needs its own
    variables and the model folder, so they come from jarvis_child_env (the
    same helper the second Ollama uses). `CUDA_VISIBLE_DEVICES` is REMOVED on
    purpose - leaving it unset is what lets Ollama see every card - and
    `OLLAMA_VULKAN=0` is set, without which that unset variable silently falls
    back to Vulkan onto one card (jarvis_picture_card.py records the trap).

    `OLLAMA_SCHED_SPREAD=1` is THE KNOB THAT MAKES THE THIRD CARD REAL
    (measured 2026-11-07): without it Ollama fills only as many cards as the
    model needs and leaves the rest empty, so the two-card split was what it
    chose; with it, the same model spread across 0, 1 and 2 and gained 24.3
    tokens a second and a 58.7 s faster cold load, at zero spill
    (`docs/MEASURED-2026-11-07-THREE-GPU.md`).
    """
    base = dict(os.environ)
    try:
        import jarvis_child_env
        env = jarvis_child_env.inherited(base, names=("OLLAMA_MODELS",))
    except Exception:
        env = base
    env.pop("CUDA_VISIBLE_DEVICES", None)
    env["OLLAMA_VULKAN"] = "0"
    env["OLLAMA_HOST"] = f"127.0.0.1:{int(port)}"
    env["OLLAMA_NO_CLOUD"] = "1"
    env["OLLAMA_SCHED_SPREAD"] = "1"
    # The rest of the environment the 2026-11-07 measurement ran with, so
    # the loaded model really stays until the owner stops it (the card says
    # exactly that) instead of unloading after Ollama's 5-minute default:
    env["OLLAMA_KEEP_ALIVE"] = "-1"
    env["OLLAMA_NUM_PARALLEL"] = "1"
    env["OLLAMA_MAX_LOADED_MODELS"] = "1"
    # The KV cache format the measurements used, and the same one the everyday
    # lane server runs (start-lane.ps1): q8_0. Measured on this PC 2026-11-07 at
    # 49,152 tokens across three cards: q8_0 = 16.17 GiB, the default f16 =
    # 18.07 GiB, both with zero spill, so the window fits either way - q8_0 is
    # chosen because it leaves 1.9 GiB more room on the 8 GB cards.
    env["OLLAMA_KV_CACHE_TYPE"] = "q8_0"
    env["LLAMA_ARG_CACHE_RAM"] = "3072"   # Q3 2026-11-09: 3 GB host-RAM prompt cache
    return env


def server_start(port: int = BIG_PORT, *, pause=None) -> dict:
    """Start the mode's own Ollama, or reuse one already answering there.

    {"ok", "url", "owned", "why", "paused"}. Never raises.

    THE MODE'S OWN PREMISE, ENFORCED HERE (2026-11-08). The card and the docs
    say this mode "pauses the everyday model" and never runs beside a lane.
    That was only done by the higher apply/preset path - so a DIRECT
    `server_start()` (a recovery, a fallback, a hand-run repair) started the
    three-card server while a lane still held a copy of the same 30B. Measured
    live tonight: 11436 held qwen3-coder at 10,679,610,244 B of 14,442,446,190 B
    (74%, 26% CPU) while 11450 held the same model fully in video memory - two
    copies of a 13.8 GB model on a 28 GB PC, and the HUD's spill warning. So the
    pause is part of STARTING the server now, not of one caller's flow: the
    everyday lane's model is unloaded and PROVED gone first, and if it will not
    go, NOTHING is started (the same refusal `start()` gives). `pause` is the
    injectable seam for the suites; it never touches the owner's PC there.

    A server already answering on the port is used as it is and NOT paused
    around: it is a live process from an earlier start, and killing the owner's
    cards by surprise at a read/recovery call would be worse than the duplicate
    this function cannot see from here - the mode's stop path and the startup
    reconcile repair that state.
    """
    url = _url(port)
    if ps(url) is not None:
        return {"ok": True, "url": url, "owned": False,
                "why": f"a server was already answering on port {port}, so it was used as it is"}
    try:
        paused = (pause or pause_lanes)()
    except Exception as exc:                     # noqa: BLE001 - said, never swallowed
        return {"ok": False, "url": url, "owned": False,
                "why": (f"the everyday lane could not be paused "
                        f"({type(exc).__name__}), so the three-card server was NOT started")}
    if not isinstance(paused, dict) or paused.get("ok") is not True:
        why = (paused or {}).get("why") if isinstance(paused, dict) else ""
        return {"ok": False, "url": url, "owned": False, "paused": paused,
                "why": ("the everyday lane would not pause, so the three-card "
                        "server was NOT started: " + (why or "a lane is still resident"))}
    env = _child_env(port)
    mark = log_mark()
    try:
        proc = subprocess.Popen(["ollama", "serve"], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if getattr(proc, "stdout", None) is not None:
            reader = threading.Thread(target=_keep_log, args=(proc.stdout, log_path()),
                                      name="three-card-ollama-log", daemon=True)
            reader.start()
    except Exception as exc:
        return {"ok": False, "url": url, "owned": False,
                "why": f"could not start the three-card Ollama ({type(exc).__name__})"}
    deadline = time.time() + 30.0
    while time.time() < deadline:
        if ps(url) is not None:
            with _SERVER_LOCK:
                _SERVER.clear()
                _SERVER.update(proc=proc, url=url, port=int(port))
            return {"ok": True, "url": url, "owned": True, "why": "",
                    "paused": paused}
        if proc.poll() is not None:
            return {"ok": False, "url": url, "owned": False,
                    "why": ("the three-card Ollama stopped as soon as it started"
                            + _why_from_log(mark))}
        time.sleep(0.5)
    try:
        proc.terminate()
    except Exception:
        pass
    return {"ok": False, "url": url, "owned": False,
            "why": "the three-card Ollama did not answer within 30 seconds"
                   + _why_from_log(mark)}


def server_stop() -> dict:
    """Stop the server this mode started. A server it did not start (one
    already answering on the port) is left alone."""
    with _SERVER_LOCK:
        held = dict(_SERVER)
        _SERVER.clear()
    proc = held.get("proc")
    if proc is None:
        return {"stopped": False, "why": "this mode had not started a server"}
    try:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
    except Exception as exc:
        return {"stopped": False, "why": f"could not stop it ({type(exc).__name__})"}
    return {"stopped": True, "why": ""}


# --------------------------------------------------------------------------
#   The words the owner reads
# --------------------------------------------------------------------------


def lane_lines() -> list:
    return [f"{lane.model} at {lane.ctx:,} tokens across {lane.card} (port {lane.port})"
            for lane in LANES]


def cards_in_pc() -> Optional[list]:
    """Every CUDA card in this PC, or None when it cannot be read.

    None is the honest answer on another operating system, with nvidia-smi
    missing, and in tests: the words below then keep their measured two-card
    form rather than inventing a count. Never raises.
    """
    try:
        import jarvis_hardware as H
        cards = [c for c in (H._smi_cards() or ())
                 if getattr(c, "route", "CUDA") == "CUDA"]
        return cards or None
    except Exception:
        return None


def cards_words(cards: Optional[list]) -> str:
    """What the big model needs of this PC's graphics cards, in plain words,
    for however many are in the PC (2026-10-17: N-card aware).

    Three is the measured minimum for the current 49,152-token window
    (2026-11-07): all three cards loaded it at zero spill, 83.8 tok/s and a
    31.6 s cold load; two cards carried 32,768 at 60.6 tok/s and a
    69.6 s load. The mode starts Ollama with no pin, so the engine sees every
    card, and `OLLAMA_SCHED_SPREAD=1` is what makes it use all of them.
    """
    n = None if cards is None else len(cards)
    if n is not None and n < NEEDS_CARDS:
        return (f"It needs at least three graphics cards, and this PC has {n}: the "
                "measured 32,768-token window does not fit on fewer, so this is not "
                "started.")
    if n is not None and n > NEEDS_CARDS:
        return (f"It needs all three graphics cards; this PC has {n}, so the big model is "
                "split across all of them, and the everyday model running now is paused "
                "first, and it is put back exactly as it is when you stop:")
    return ("It needs ALL THREE graphics cards, so the everyday model running now is "
            "paused first, and it is put back exactly as it is when you stop:")


def cards_note(cards: Optional[list], *, num_ctx: Optional[int] = None) -> str:
    """No extra-card sentence any more (2026-11-07): the third card is measured.

    Kept as a function because `card_text_start` composits it, and a future
    fourth card would want the same shape of sentence again. The measured
    window already includes every card this PC has.
    """
    return ""


def card_text_start(*, num_ctx: Optional[int] = None,
                    measured_words: Optional[str] = None,
                    mode: str = DEFAULT_MODE) -> str:
    """The card the owner reads, naming the window THIS start will ask for.

    The big-coder mode calls this with no arguments and gets the sentence it
    now has: `NUM_CTX` (49,152) measured on all three cards with no spill at
    83.8 tok/s. The Coding preset's pooled lane passes its own measured rung
    and the plain words for that measurement. Wave-9 adds `mode`: the pooled
    lane can also carry `deep_think` and `creative`, and each mode's own
    measured sentence comes from `MODES` rather than from a second copy here.
    One card text, one copy of the pause and the lane lines, each start's own
    number.
    """
    m = mode_profile(mode)
    cards = cards_in_pc()
    ctx = int(num_ctx or m.num_ctx)
    measured = measured_words or m.measured_words
    what = ("big coding model" if m.key == DEFAULT_MODE
            else f"{m.label} model")
    return "\n".join([
        f"Use the {what}: {m.model}.",
        "",
        cards_words(cards),
        "",
        *[f"  - pausing {line}" for line in lane_lines()],
        "",
        f"It loads at {ctx:,} tokens - {measured} - and it stays until you stop it."
        + cards_note(cards, num_ctx=ctx),
        "Nothing else changes, nothing leaves this PC, and nothing is downloaded.",
    ])


def card_text_off() -> str:
    cards = cards_in_pc()
    n = None if cards is None else len(cards)
    needs = ("all three graphics cards" if (n is None or n == NEEDS_CARDS)
             else f"at least three graphics cards (this PC has {n})")
    return ("Turn the big coding model on as a choice you can use. It is OFF until you "
            f"start it, it needs {needs}, and it pauses the everyday model while it is "
            "on. Nothing loads until you start it.")


def _announce(words: str) -> None:
    """The pause, said BEFORE anything is touched: on the event bus and in the
    audit log, which is the record the apps read."""
    _publish("big-coder", {"state": "pausing", "words": words})
    _audit("big_coder.pausing", {"words": words})


def announce_pause(words: str) -> None:
    """Say the pause, before the first unload. Public for the one other caller.

    The Coding preset's pooled lane (`jarvis_model_lanes.start_pooled_lane`)
    runs exactly this pause under its own approval card, so the announcement
    has one implementation and one wording - never a second copy.
    """
    _announce(words)


# --------------------------------------------------------------------------
#   The pause, the load, the restore - each proved from /api/ps
# --------------------------------------------------------------------------


def pause_lanes(*, url_for: Callable[[int], str] = _url) -> dict:
    """Unload the everyday lane's model and prove from /api/ps that it is gone.
    {"ok", "why", "unloaded", "still", "proof"}. Never raises.

    `ok` is False when ANY lane is still resident (since 2026-11-18 `LANES`
    holds one): the mode must not run beside a lane, so the caller refuses and
    puts back what this took.

    THE WAIT IS PART OF THE PROOF (2026-11-28). `keep_alive: 0` is a request,
    not an event: Ollama accepts it and hands the memory back a few seconds
    later. So every lane that was loaded is polled - each UNLOAD_POLL_S for up
    to UNLOAD_SETTLE_S - and only a lane whose model LEFT /api/ps is called
    paused. A lane that never clears names how long it waited and what is most
    likely holding it; a lane that stops answering is "not proved", never
    "paused".
    """
    unloaded, still, proof = [], [], []
    for lane in LANES:
        url = url_for(lane.port)
        before = ps(url)
        if before is None:
            still.append(f"{lane.model} on port {lane.port} (the lane did not answer)")
            proof.append(f"port {lane.port}: no answer, so it is NOT proved paused")
            continue
        if _row_for(before, lane.model) is not None:
            unload(url, lane.model)
            rows, waited, reads = _wait_unloaded(url, lane.model)
            if rows is None:
                still.append(f"{lane.model} on port {lane.port} (the lane stopped "
                             f"answering after the unload)")
                proof.append(f"port {lane.port}: the unload was accepted, then the "
                             f"lane stopped answering after {waited:.1f} s - it is "
                             f"NOT proved paused")
                continue
            if _row_for(rows, lane.model) is not None:
                still.append(f"{lane.model} on port {lane.port} (still loaded after "
                             f"{waited:.1f} s)")
                proof.append(f"port {lane.port}: {lane.model} is STILL loaded after "
                             f"being asked to unload - {reads} reads of /api/ps over "
                             f"{waited:.1f} s, so an active chat turn or a running "
                             f"job is holding it, or Ollama did not release it")
                continue
            unloaded.append(f"{lane.model} @{lane.port}")
            proof.append(f"port {lane.port}: {lane.model} left /api/ps after "
                         f"{waited:.1f} s and {reads} read(s) of it - the lane is "
                         f"paused")
            continue
        proof.append(f"port {lane.port}: {lane.model} is not loaded - the lane is paused")
    why = ""
    if still:
        why = ("Atlas did not pause every model it must, so the big coding model was NOT "
               "started: still loaded - " + "; ".join(still)
               + ". Nothing was loaded, and what was unloaded is being put back.")
    return {"ok": not still, "why": why, "unloaded": unloaded, "still": still,
            "proof": proof}


def load_coder(*, url_for: Callable[[int], str] = _url, port: int = BIG_PORT,
               num_ctx: Optional[int] = None,
               allow_spill: Optional[int] = None,
               mode: str = DEFAULT_MODE,
               keep_alive=None) -> dict:
    """Load the 30B on the three-card server and prove from /api/ps that it
    fits: present, at the context asked for, and with no spill beyond what the
    caller has measured and accepted. On anything else it is unloaded again and
    `ok` is False.

    `num_ctx` is the caller's own measured rung, and it defaults to this
    mode's `NUM_CTX`. It exists because a context is a MEASUREMENT, not a
    constant: on 2026-11-02 this PC's zero-spill ceiling had moved (28,672
    spilled 212 MiB; 16,384 fitted with none), and the Coding preset's pooled
    lane loads its own rung through this same function rather than a second
    copy of it. The requested name is what the answer is checked against, so a
    lane can never quietly come up at a different window than it asked for.

    `allow_spill` is a byte count of spill the CALLER has measured and accepts
    for its own measured rung. `None` - the default - and `0` both keep this
    function's exact original rule: ANY spill at all is refused, and every
    caller that does not pass a positive allowance still gets that rule. A
    positive number must be a measurement the caller can point at;
    `jarvis_model_lanes` passes 0 since 2026-11-07, because the three-card
    window loaded with zero spill (`docs/MEASURED-2026-11-07-THREE-GPU.md`).

    `keep_alive` goes straight to `load()` and is `None` for every caller but
    the start-up preset (2026-11-22): `-1` asks the lane to keep the model
    resident until something else evicts it, which is what makes an eager
    start-up load worth doing. Nothing else about the load changes - the name,
    the window, the spill proof and the unload-on-anything-wrong are the same.
    """
    m = mode_profile(mode)
    ctx_wanted = int(num_ctx or m.num_ctx)
    # A PC with fewer cards than this window was measured on is refused
    # BEFORE anything is loaded: the words already say it will not start,
    # and a load attempted anyway would spill or fail with a worse message.
    cards = cards_in_pc()
    if cards is not None and len(cards) < m.needs_cards:
        return {"ok": False,
                "why": (f"{m.model} needs all {m.needs_cards} graphics cards at "
                        f"{ctx_wanted:,} tokens, and this PC has {len(cards)}; "
                        "nothing was loaded."),
                "proof": []}
    url = url_for(port)
    # `keep_alive` is named ONLY when the caller asked for one: every other
    # caller makes the exact `load(...)` call it made before 2026-11-22, which
    # also keeps every suite that stands `load` in working unchanged.
    mark = log_mark()
    loaded_now = (load(url, m.model, ctx_wanted) if keep_alive is None
                  else load(url, m.model, ctx_wanted, keep_alive=keep_alive))
    if not loaded_now:
        return {"ok": False, "why": f"the three-card Ollama on port {port} did not load "
                                    f"{m.model}" + _why_from_log(mark),
                "proof": []}
    rows = _settle(url, m.model, gone=False)
    row = _row_for(rows, m.model)
    if row is None:
        return {"ok": False, "why": f"{m.model} is not in /api/ps after loading it",
                "proof": []}
    spill = _spill(row)
    ctx = row.get("context_length")
    proof = [f"port {port}: {m.model} ctx={ctx} size={row.get('size')} "
             f"size_vram={row.get('size_vram')} spill={spill}"]
    # allow_spill=None (every caller except the pooled lane) and
    # allow_spill=0 (the pooled lane since 2026-11-07) mean the same thing:
    # NO spill is accepted; a positive number is a measured allowance.
    allowed = int(m.spill_allowance if allow_spill is None else allow_spill)
    if spill is None or spill > spill_ceiling(allowed):
        unload(url, m.model)
        if spill is None:
            why = (f"{m.model} loaded and the server did not say how much of it was in "
                   f"video memory - " +
                   (f"the {allowed} B measured allowance for {ctx_wanted} tokens could "
                    f"not be checked" if allow_spill is not None else
                    f"this caller accepts no spill, so it could not be proved to fit") +
                   ", and it was unloaded again")
        elif allow_spill:
            why = (f"{m.model} loaded with {spill} B of spill, over the {allowed} B "
                   f"measured allowance for {ctx_wanted} tokens - it needs the whole three-card pool, "
                   f"and this machine gave it less video memory than that measurement, "
                   f"so it was unloaded again")
        else:
            why = (f"{m.model} loaded with spill ({spill} B not in video memory) - it "
                   f"needs all three cards and this machine could not give it all three, so it "
                   f"was unloaded again")
        return {"ok": False, "why": why, "proof": proof}
    try:
        if ctx is not None and int(ctx) != ctx_wanted:
            unload(url, m.model)
            return {"ok": False,
                    "why": (f"{m.model} loaded at {ctx} tokens, not the measured "
                            f"{ctx_wanted} - it was unloaded again"),
                    "proof": proof}
    except (TypeError, ValueError):
        pass
    return {"ok": True, "why": "", "proof": proof, "row": row}


def unload_coder(*, url_for: Callable[[int], str] = _url, port: int = BIG_PORT,
                 mode: str = DEFAULT_MODE,
                 model: Optional[str] = None) -> dict:
    """Unload one mode's model (or an explicit `model`) and prove it is gone.

    `model=` exists for `stop()`, which unloads whatever the three-card server
    is holding right now - including a mode this process did not start.
    """
    target = str(model or mode_profile(mode).model)
    url = url_for(port)
    unload(url, target)
    rows = _settle(url, target, gone=True)
    if rows is None:
        return {"ok": True, "why": "the server had already stopped, so nothing is loaded",
                "proof": [f"port {port}: no answer, so nothing is resident"]}
    if _row_for(rows, target) is not None:
        return {"ok": False, "why": f"{target} is STILL loaded after being asked to unload",
                "proof": [f"port {port}: {target} is still in /api/ps"]}
    return {"ok": True, "why": "", "proof": [f"port {port}: {target} is not loaded"]}


def restore_lanes(*, url_for: Callable[[int], str] = _url) -> dict:
    """Put the everyday lane back EXACTLY as it was and prove it from
    /api/ps: the right model, at the right context, with no spill beyond the
    lane's own measured allowance (0 for every lane but the everyday 26B).

    {"ok", "why", "proof", "wrong"}. Never raises. A lane that does not come
    back is named, and `ok` is False - the caller says so rather than claiming
    a restore it has not shown."""
    proof, wrong = [], []
    for lane in LANES:
        url = url_for(lane.port)
        load(url, lane.model, lane.ctx)
        rows = _settle(url, lane.model, gone=False)
        row = _row_for(rows, lane.model)
        if row is None:
            wrong.append(f"{lane.model} is not loaded on port {lane.port}")
            proof.append(f"port {lane.port}: {lane.model} did NOT come back")
            continue
        try:
            ctx = int(row.get("context_length"))
        except (TypeError, ValueError):
            ctx = None
        spill = _spill(row)
        proof.append(f"port {lane.port}: {lane.model} ctx={row.get('context_length')} "
                     f"(intended {lane.ctx}) size={row.get('size')} "
                     f"size_vram={row.get('size_vram')} spill={spill} "
                     f"(allowed {lane.spill_allowance})")
        if ctx is not None and ctx != lane.ctx:
            wrong.append(f"{lane.model} came back at {ctx}, not {lane.ctx}, on port "
                         f"{lane.port}")
        # 0 is the rule the everyday lane keeps: the 9B at 196,608 fits the
        # 2060 with no spill, so any spill is a failed restore. A heavy preset's
        # measured allowance lives on the pooled lane's own mode row instead.
        if spill is None or spill > lane.spill_allowance:
            wrong.append(f"{lane.model} came back with spill ({spill} B, allowed "
                         f"{lane.spill_allowance} B) on port {lane.port}")
    why = ""
    if wrong:
        why = ("The everyday lane was not put back exactly as it was: "
               + "; ".join(wrong) + ". Start it from the Power screen, or restart Atlas.")
    return {"ok": not wrong, "why": why, "proof": proof, "wrong": wrong}


# --------------------------------------------------------------------------
#   State, the mode itself, and the answers the apps read
# --------------------------------------------------------------------------


def running(mode: str = DEFAULT_MODE) -> bool:
    """Is THIS mode on NOW? Evidence first: the model in /api/ps on the
    three-card server. Only when that server does not answer does the
    in-memory record decide - and a server that does not answer holds
    nothing."""
    m = mode_profile(mode)
    rows = ps(_url(BIG_PORT))
    if rows is not None:
        return _row_for(rows, m.model) is not None
    with _STATE_LOCK:
        return (bool(STATE.get("running"))
                and STATE.get("mode", DEFAULT_MODE) == m.key)


def running_mode() -> Optional[str]:
    """Which pooled mode, if any, the three-card server holds right now.

    The three modes share one server and one model at a time, so this is
    also the answer to "is the big mode on at all" - `start()` refuses to
    load a second one beside it. A PRESET mode (Medical) is not reported
    here: `MODES` stays exactly the three and
    `jarvis_model_lanes.pooled_state()` is the authority for the preset lane.
    """
    rows = ps(_url(BIG_PORT))
    if rows is not None:
        for m in MODES:
            if _row_for(rows, m.model) is not None:
                return m.key
        return None
    with _STATE_LOCK:
        if STATE.get("running") and STATE.get("mode") in MODE_KEYS:
            return STATE.get("mode")
    return None


def state() -> dict:
    with _STATE_LOCK:
        return dict(STATE)


def _set_state(**kw) -> None:
    with _STATE_LOCK:
        STATE.clear()
        STATE.update(kw)


def status() -> dict:
    """GET /api/big-coder - read-only, and it changes nothing at all. It says
    what the switch is, what is loaded where right now, and what a start would
    touch."""
    big = _url(BIG_PORT)
    big_rows = ps(big)
    lanes = []
    for lane in LANES:
        rows = ps(_url(lane.port))
        lanes.append({"port": lane.port, "model": lane.model, "ctx": lane.ctx,
                      "card": lane.card, "why": lane.why,
                      "loaded": [r["name"] for r in rows] if rows is not None else None,
                      "ctx_now": (rows[0].get("context_length") if rows else None)})
    return {
        "available": True,
        "model": MODEL,
        "model_bytes": MODEL_BYTES,
        "model_sha256": MODEL_SHA256,
        "num_ctx": mode_profile("coding").num_ctx,
        "on": enabled(),
        "running": running(),
        "state": state(),
        "big_lane": {
            "port": BIG_PORT,
            "answering": big_rows is not None,
            "knows_the_model": known_on(big),
            "loaded": [r["name"] for r in (big_rows or [])],
        },
        "lanes": lanes,
        "modes": modes_view(),
        "running_mode": running_mode(),
        "words": card_text_start(),
        "off_words": card_text_off(),
        "what_a_start_would_do": [
            f"pause {lane.model} on port {lane.port}" for lane in LANES
        ] + [f"load {MODEL} at {mode_profile('coding').num_ctx:,} tokens on all three cards (port {BIG_PORT})"],
        "measured": ("10/10 on the project's coding test; about 101 / 76.5 / 76.3 tokens a "
                     "second on the three bench prompts; 28,672 tokens with zero spill; no "
                     "thinking mode to return an empty answer"),
    }


def set_enabled(on, *, by: str = "", gate_check: Optional[Callable] = None) -> tuple:
    """Turn the opt-in switch on or off. ON is ONE approval card, action
    `change_own_config` (tier "ask" as shipped); OFF is immediate. Returns
    (http status, body)."""
    want = bool(on)
    if want == enabled():
        return 200, {"ok": True, "on": want, "changed": False,
                     "message": f"The big coding model is already {'on' if want else 'off'}."}
    if want:
        verdict = (gate_check or _gate)(
            ACTION_ON, {"text": card_text_off()},
            f"turn ON the big coding model ({MODEL}), asked from {by or 'an app'}")
        if not getattr(verdict, "allowed", False):
            return 200, {"ok": False, "on": False, "changed": False,
                         "outcome": str(getattr(verdict, "outcome", "refused")),
                         "message": "Not turned on - the big coding model stays off."}
    data = _read_switch()
    data["on"] = want
    problem = _write_switch(data)
    if problem:
        return 503, {"ok": False, "on": enabled(), "changed": False, "error": problem}
    _audit("big_coder.switch", {"on": want, "by": by or "an app"})
    return 200, {"ok": True, "on": want, "changed": True,
                 "message": (card_text_off() if want else
                             "The big coding model is off. It will not be started.")}


def start(*, by: str = "", gate_check: Optional[Callable] = None,
          tasks: Optional[Callable] = None,
          url_for: Callable[[int], str] = _url,
          start_server: Optional[Callable] = None,
          mode: str = DEFAULT_MODE) -> tuple:
    """Start the mode: announce, pause the everyday lane, load the 30B on all
    three cards.

    The order is the contract, and it is why this function is one function:
    the announcement goes out BEFORE the first unload, the everyday lane is
    proved paused before anything is loaded, and ANY failure puts back what was
    taken and loads nothing. Returns (http status, body)."""
    try:
        m = mode_profile(mode)
    except ValueError as exc:
        return 400, {"ok": False, "running": False, "error": str(exc)}
    if not enabled():
        return 409, {"ok": False, "running": False,
                     "error": ("the big coding model is switched off - turn it on in "
                               "Settings first, or ask Atlas to")}
    current = running_mode()
    if current is not None:
        if current == m.key:
            return 200, {"ok": True, "running": True, "changed": False,
                         "mode": m.key, "model": m.model,
                         "message": (
                             "The big coding model is already running."
                             if m.key == DEFAULT_MODE else
                             f"The {m.label.lower()} model is already running.")}
        other = mode_profile(current)
        return 409, {"ok": False, "running": True, "changed": False,
                     "mode": current, "model": other.model,
                     "error": (f"the {other.label.lower()} model ({other.model}) "
                               "is already using the three-card server - stop it "
                               "before starting another mode")}
    live = (tasks or _running_tasks)()
    if live:
        return 409, {"ok": False, "running": False,
                     "error": ("a task is running - stop it first, or pausing the everyday "
                               "model would break it")}
    words = card_text_start(mode=m.key)
    verdict = (gate_check or _gate)(
        ACTION_POWER, {"text": words},
        f"pause the everyday lane and load {m.model}, asked from {by or 'an app'}")
    if not getattr(verdict, "allowed", False):
        return 200, {"ok": False, "running": False, "changed": False,
                     "outcome": str(getattr(verdict, "outcome", "refused")),
                     "message": "Not started - nothing was paused and nothing was loaded."}
    # THE ANNOUNCEMENT, before anything on the cards is touched.
    _announce(words)
    srv = (start_server or server_start)()
    if not srv.get("ok"):
        return 503, {"ok": False, "running": False, "error": srv.get("why") or
                                                          "could not start the three-card Ollama"}
    paused = pause_lanes(url_for=url_for)
    if not paused["ok"]:
        restore_lanes(url_for=url_for)
        server_stop()
        return 409, {"ok": False, "running": False, "error": paused["why"],
                     "paused": paused["proof"]}
    loaded = load_coder(url_for=url_for, port=_port_of(srv.get("url")),
                        mode=m.key)
    if not loaded["ok"]:
        unload_coder(url_for=url_for, port=_port_of(srv.get("url")),
                     mode=m.key)
        back = restore_lanes(url_for=url_for)
        server_stop()
        out = {"ok": False, "running": False, "error": loaded["why"],
               "proof": loaded["proof"], "restored": back["proof"]}
        if not back["ok"]:
            out["error"] = out["error"] + " " + back["why"]
        return 503, out
    _set_state(running=True, since=time.time(), by=by or "an app",
               mode=m.key, model=m.model, ctx=m.num_ctx,
               proof=list(paused["proof"]) + list(loaded["proof"]))
    _publish("big-coder", {"state": "running", "mode": m.key,
                           "model": m.model, "ctx": m.num_ctx})
    _audit("big_coder.start", {"mode": m.key, "model": m.model,
                               "ctx": m.num_ctx, "by": by or "an app"})
    return 200, {"ok": True, "running": True, "changed": True,
                 "mode": m.key, "model": m.model, "num_ctx": m.num_ctx,
                 "message": (
                     f"The big coding model is running on all three cards at "
                     f"{m.num_ctx:,} tokens. The everyday model is paused and comes "
                     f"back when you stop it."
                     if m.key == DEFAULT_MODE else
                     f"The {m.label.lower()} model ({m.model}) is running on all "
                     f"three cards at {m.num_ctx:,} tokens. The everyday model is "
                     f"paused and comes back when you stop it."),
                 "paused": paused["proof"], "proof": loaded["proof"]}


def stop(*, by: str = "", url_for: Callable[[int], str] = _url,
         mode: Optional[str] = None) -> tuple:
    """Stop the mode: unload the 30B, stop the server this mode started, and
    put the everyday lane back exactly as it was - proved from /api/ps. Returns
    (http status, body)."""
    current = running_mode()
    try:
        target = mode_profile(mode or current or DEFAULT_MODE)
    except ValueError as exc:
        return 400, {"ok": False, "running": current is not None,
                     "error": str(exc)}
    if current is None and not state().get("running"):
        back = restore_lanes(url_for=url_for)
        return 200, {"ok": back["ok"], "running": False, "changed": False,
                     "mode": target.key,
                     "message": ("The big coding model is not running."
                                 if target.key == DEFAULT_MODE else
                                 f"The {target.label.lower()} model is not "
                                 "running."),
                     "restored": back["proof"],
                     **({"error": back["why"]} if not back["ok"] else {})}
    gone = unload_coder(url_for=url_for, port=BIG_PORT,
                        mode=target.key, model=(target.model if current is None
                                                 else None))
    server_stop()
    back = restore_lanes(url_for=url_for)
    _set_state(running=False, since=None, mode=None, proof=back["proof"])
    _publish("big-coder", {"state": "stopped", "mode": target.key})
    _audit("big_coder.stop", {"restored": back["ok"], "by": by or "an app"})
    if not gone["ok"] or not back["ok"]:
        error = "; ".join(x for x in (gone["why"], back["why"]) if x)
        return 503, {"ok": False, "running": False, "changed": True, "error": error,
                     "unloaded": gone["proof"], "restored": back["proof"]}
    return 200, {"ok": True, "running": False, "changed": True,
                 "mode": target.key,
                 "message": (
                     "The big coding model is stopped and the everyday model is back: "
                     if target.key == DEFAULT_MODE else
                     f"The {target.label.lower()} model is stopped and the everyday "
                     "model is back: ") + "; ".join(lane_lines()),
                 "unloaded": gone["proof"], "restored": back["proof"]}


def _port_of(url: Optional[str]) -> int:
    try:
        tail = str(url or "").rstrip("/").rsplit(":", 1)[-1]
        return int(tail)
    except (TypeError, ValueError):
        return BIG_PORT


def handle_get() -> tuple:
    return 200, status()


def handle_post(body, *, by: str = "") -> tuple:
    """The one POST: {"on": bool} sets the switch; {"action": "start"|"stop"}
    runs the mode. Anything else is a 400, so a caller with a bug finds out."""
    if not isinstance(body, dict):
        return 400, {"error": "send a JSON object"}
    if "on" in body:
        return set_enabled(body.get("on"), by=by)
    action = str(body.get("action") or "").strip().lower()
    mode = str(body.get("mode") or DEFAULT_MODE).strip().lower()
    if action in ("start", "stop") and mode not in MODE_KEYS:
        return 400, {"error": (f"mode {mode!r} is not one of the pooled "
                                f"modes: " + ", ".join(MODE_KEYS))}
    if action == "start":
        return start(by=by, mode=mode)
    if action == "stop":
        return stop(by=by, mode=mode)
    return 400, {"error": "send {\"on\": true|false} or {\"action\": \"start\"|\"stop\"}"}
