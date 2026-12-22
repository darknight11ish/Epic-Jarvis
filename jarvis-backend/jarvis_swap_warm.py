"""jarvis_swap_warm.py - have the waiting model's file ready in normal memory,
so the next model swap reads it from memory instead of from the disk.

THE OWNER'S ASK (2026-12-14, option 1 of "should Atlas move its small jobs off
the graphics cards?"): "keeps the waiting model in normal memory so swaps take
seconds", under his standing rule, in his own words: *"Only one model should
run at once. Ever"*.

WHAT IT DOES. After a preset has loaded its model, and after a quiet pause so
the first answer is not slowed, this module READS the model file of the preset
Atlas is most likely to switch to next, start to end, and throws the bytes
away. Reading a file is enough: Windows keeps what was read in its file cache
(the "standby" memory Task Manager shows as Cached), so when Ollama later loads
that model it gets the bytes from memory instead of from the disk. Which model
is "most likely next":

  * the preset that was loaded just before this one (the one he just left), and
  * when the chosen preset is one of the two that auto-pick moves between
    (jarvis_model_pick.PAIR - Everyday and General), the other one of the two.

WHAT IT NEVER DOES - THE ONE-MODEL RULE. It never talks to Ollama, never loads,
starts, pulls or keeps a model, never starts a lane, and never touches a
graphics card. A file in the operating system's cache is not a loaded model:
nothing runs it, and Windows hands that memory to any program that asks for it,
without a word, the moment it is needed. So only one model is ever loaded, as
before. `backend/test_swap_warm.py` proves no network call is made at all.

WHEN IT HOLDS BACK, AND SAYS SO. It skips a model, and records why in plain
words (`status()`), when:

  * `[swap_warm] enabled` is false (the Limits row "Keep the next model ready
    in memory", on by default; turning it off is at once, either way no card);
  * the model's file cannot be found (the Ollama models folder is read from
    `[swap_warm] models_dir`, else the OLLAMA_MODELS setting, else
    ~/.ollama/models; the file names come from Ollama's own manifest);
  * the PC's free memory, less `[swap_warm] reserve_gb` (8 GB by default) kept
    back for everything else, is smaller than the file. The General preset's
    26B file is about 15.5 GiB, so on a PC with little free memory it is
    skipped rather than pushing other programs out;
  * the model is the one loaded right now (it is already in memory).

HOW HARD IT WORKS. One background thread, one file at a time, read in 8 MiB
pieces. On Windows the thread asks for BACKGROUND priority
(THREAD_MODE_BACKGROUND_BEGIN), which lowers its processor, disk and memory
priority together: a read never competes with Atlas answering, and the cached
pages are the first Windows gives back when something else needs memory. A
newer preset change cancels a read that is still going.

WHAT IS NOT MEASURED, SAID PLAINLY. How many seconds this saves on the owner's
PC is not known yet. A load is also the graphics cards being set up and, for
General, the pooled lane starting, and neither of those gets faster. The saving
is biggest when the model sits on a slow disk and smallest on a fast one. The
real-device check is docs/field-tests/2026-12-14-small-jobs-and-swaps.md, and
until it is run nothing in either app claims a number.

WHERE THE SMALL JOBS RUN (the other half of the same ask, read on main on
2026-12-14): speech to text, the voice, the wake word, the voice check, the
end-of-turn check and the memory search all run on the processor already, and
`backend/test_small_jobs_on_processor.py` fails if one of them is ever pointed
at a graphics card. `where_small_jobs_run()` is the same map in words.

Standard library only. Never raises into a caller.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Iterable, Optional

try:
    import jarvis_framework as fw
except Exception:                                   # noqa: BLE001 - feature quietly off
    fw = None

#: The table in jarvis-framework.toml and the Limits row that switches it.
SECTION = "swap_warm"
LIMIT_KEY = "swap_warm"
#: Memory kept back for everything else on the PC, in GB, unless the file says.
DEFAULT_RESERVE_GB = 8.0
#: Seconds to wait after a preset loads before reading, so the first answer's
#: own work (the warm-up of the rules and tools) goes first.
DEFAULT_DELAY_S = 20.0
#: One read's size. Big enough that the disk streams, small enough that a
#: cancel is noticed within a fraction of a second.
CHUNK = 8 * 1024 * 1024
#: The parts of an Ollama model that its load reads. The template, licence
#: and parameter layers are a few hundred bytes and not worth a read.
MODEL_LAYERS = ("application/vnd.ollama.image.model",
                "application/vnd.ollama.image.projector",
                "application/vnd.ollama.image.adapter")
DEFAULT_REGISTRY = "registry.ollama.ai"

_LOCK = threading.Lock()
_GEN = [0]                      # bumped by every new request: older reads stop
_STATUS: dict = {}


# --------------------------------------------------------------------------
#   Settings
# --------------------------------------------------------------------------

def _cfg(key: str, default=None):
    mod = sys.modules.get("jarvis_framework") or fw
    if mod is None:
        return default
    try:
        return (mod.load_framework().get(SECTION) or {}).get(key, default)
    except Exception:                               # noqa: BLE001
        return default


def enabled() -> bool:
    """The Limits row when the limits module is here, else the file, else on."""
    try:
        import jarvis_limits as LIM
        row = LIM.find(LIMIT_KEY)
        if row is not None:
            return LIM.value_of(row) is True
    except Exception:                               # noqa: BLE001
        pass
    raw = _cfg("enabled", True)
    return raw is True or str(raw).strip().lower() in ("true", "1", "on", "yes")


def reserve_bytes() -> int:
    try:
        gb = float(_cfg("reserve_gb", DEFAULT_RESERVE_GB))
    except (TypeError, ValueError):
        gb = DEFAULT_RESERVE_GB
    return int(max(0.0, min(gb, 512.0)) * (1024 ** 3))


def delay_s() -> float:
    try:
        return max(0.0, min(float(_cfg("delay_s", DEFAULT_DELAY_S)), 600.0))
    except (TypeError, ValueError):
        return DEFAULT_DELAY_S


def models_dir(env: Optional[dict] = None) -> Path:
    """Ollama's models folder: `[swap_warm] models_dir`, else OLLAMA_MODELS,
    else the folder Ollama uses when neither is set."""
    env = os.environ if env is None else env
    for raw in (_cfg("models_dir", ""), env.get("OLLAMA_MODELS", "")):
        if str(raw or "").strip():
            return Path(str(raw).strip()).expanduser()
    return Path.home() / ".ollama" / "models"


# --------------------------------------------------------------------------
#   Which files a model is
# --------------------------------------------------------------------------

def manifest_path(model: str, root: Path) -> Optional[Path]:
    """Where Ollama keeps `model`'s manifest under `root`, or None for a name
    that is not a plain model tag. "gemma4:26b" is
    manifests/registry.ollama.ai/library/gemma4/26b; "huihui_ai/x:tag" is
    .../huihui_ai/x/tag; a name with no tag means "latest"."""
    name = str(model or "").strip()
    if not name or ".." in name or "\\" in name or name.startswith("/"):
        return None
    tag = "latest"
    last = name.rsplit("/", 1)[-1]
    if ":" in last:
        base, tag = name.rsplit(":", 1)
    else:
        base = name
    parts = [p for p in base.split("/") if p]
    if not parts or not tag or any(p in (".", "..") for p in parts):
        return None
    if len(parts) >= 2 and "." in parts[0]:
        host, rest = parts[0], parts[1:]
    else:
        host, rest = DEFAULT_REGISTRY, parts
    if len(rest) == 1:
        rest = ["library"] + rest
    return root.joinpath("manifests", host, *rest, tag)


def blob_files(model: str, root: Optional[Path] = None) -> list:
    """The model's big files that exist on disk, as (path, size) pairs. An
    empty list when the manifest is missing or unreadable."""
    root = models_dir() if root is None else root
    path = manifest_path(model, root)
    if path is None:
        return []
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except Exception:                               # noqa: BLE001
        return []
    out = []
    for layer in doc.get("layers") or []:
        if not isinstance(layer, dict) or layer.get("mediaType") not in MODEL_LAYERS:
            continue
        digest = str(layer.get("digest") or "")
        algo, _, hexpart = digest.partition(":")
        if algo != "sha256" or not hexpart.isalnum():
            continue
        blob = root / "blobs" / f"sha256-{hexpart}"
        try:
            size = blob.stat().st_size
        except OSError:
            continue
        out.append((blob, size))
    return out


# --------------------------------------------------------------------------
#   Free memory
# --------------------------------------------------------------------------

def available_ram() -> Optional[int]:
    """Bytes of memory Windows (or Linux) says are free for a program to use
    now, counting the file cache it would give back. None when it cannot say."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return int(st.ullAvailPhys)
        except Exception:                           # noqa: BLE001
            return None
        return None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) * 1024
    except Exception:                               # noqa: BLE001
        return None
    return None


# --------------------------------------------------------------------------
#   Which models, and the plan
# --------------------------------------------------------------------------

def _preset_model(preset_id) -> str:
    try:
        import jarvis_presets as P
        p = P.by_id(P.current_id(preset_id))
        return str(getattr(p, "model", "") or "") if p is not None else ""
    except Exception:                               # noqa: BLE001
        return ""


def next_presets(current: str, previous: str = "") -> list:
    """The presets most likely to be loaded next, nearest first, never the
    one loaded now: the one he just left, then auto-pick's other model."""
    current, previous = str(current or ""), str(previous or "")
    out = []
    if previous and previous != current:
        out.append(previous)
    try:
        import jarvis_model_pick as MP
        pair = tuple(MP.PAIR)
    except Exception:                               # noqa: BLE001
        pair = ()
    if current in pair:
        out += [p for p in pair if p != current]
    seen, uniq = set(), []
    for p in out:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    return uniq


def _gib(n: int) -> str:
    return f"{n / (1024 ** 3):.1f} GB"


def plan(models: Iterable[str], *, loaded: str = "", avail: Optional[int],
         reserve: int, files_of: Callable[[str], list] = blob_files) -> list:
    """One row per model: {"model", "bytes", "do": bool, "why"}. Pure: the
    caller passes what the PC said, so a test can pass anything."""
    rows, budget = [], None if avail is None else max(0, int(avail) - int(reserve))
    for model in models:
        model = str(model or "")
        if not model:
            continue
        if loaded and model == loaded:
            rows.append({"model": model, "bytes": 0, "do": False,
                         "why": "it is the model loaded now"})
            continue
        files = files_of(model)
        size = sum(s for _, s in files)
        if not files:
            rows.append({"model": model, "bytes": 0, "do": False,
                         "why": "its file was not found in the Ollama models folder"})
            continue
        if budget is None:
            rows.append({"model": model, "bytes": size, "do": False,
                         "why": "this PC did not say how much memory is free"})
            continue
        if size > budget:
            rows.append({"model": model, "bytes": size, "do": False,
                         "why": f"it needs {_gib(size)} and only {_gib(budget)} is free "
                                f"after keeping {_gib(reserve)} for everything else"})
            continue
        budget -= size
        rows.append({"model": model, "bytes": size, "do": True, "why": "",
                     "files": [str(p) for p, _ in files]})
    return rows


# --------------------------------------------------------------------------
#   Reading
# --------------------------------------------------------------------------

def _background_priority(on: bool) -> None:
    """Windows only: background processor, disk and memory priority for THIS
    thread. Anywhere else it does nothing."""
    if os.name != "nt":
        return
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        k32.SetThreadPriority(k32.GetCurrentThread(), 0x00010000 if on else 0x00020000)
    except Exception:                               # noqa: BLE001
        pass


def read_file(path, *, keep_going: Callable[[], bool] = lambda: True,
              chunk: int = CHUNK) -> int:
    """Read `path` start to end and keep nothing. Returns the bytes read
    (fewer than the file when `keep_going` turned false)."""
    done = 0
    buf = bytearray(chunk)
    view = memoryview(buf)
    with open(path, "rb", buffering=0) as fh:
        while keep_going():
            n = fh.readinto(view)
            if not n:
                break
            done += n
    return done


def warm(models: Iterable[str], *, loaded: str = "", gen: Optional[int] = None,
         avail: Optional[int] = None, reserve: Optional[int] = None,
         files_of: Callable[[str], list] = blob_files,
         reader: Callable = read_file, clock: Callable[[], float] = time.monotonic) -> dict:
    """Plan, then read each model that fits. Records and returns the result."""
    if gen is None:
        with _LOCK:
            gen = _GEN[0]

    def keep_going() -> bool:
        return _GEN[0] == gen

    reserve = reserve_bytes() if reserve is None else reserve
    avail = available_ram() if avail is None else avail
    rows = plan(models, loaded=loaded, avail=avail, reserve=reserve, files_of=files_of)
    _background_priority(True)
    try:
        for row in rows:
            if not row.get("do"):
                continue
            started, read = clock(), 0
            try:
                for f in row.pop("files", []):
                    if not keep_going():
                        break
                    read += reader(f, keep_going=keep_going)
            except Exception as exc:                # noqa: BLE001
                row.update(do=False, why=f"its file could not be read ({type(exc).__name__})")
            row["seconds"] = round(clock() - started, 1)
            if row.get("do") and not keep_going():
                row.update(do=False, why="a newer model change stopped this read")
            row["read"] = read
    finally:
        _background_priority(False)
    result = {"at": time.time(), "loaded": loaded, "models": rows}
    with _LOCK:
        if _GEN[0] == gen:
            _STATUS.clear()
            _STATUS.update(result)
    return result


def after_apply(current_preset, previous_preset="", *, delay: Optional[float] = None,
                start: Callable[[Callable[[], None]], None] = None) -> bool:
    """Called after a preset has really loaded. Starts the background read and
    returns at once. True when a read was scheduled. Never raises."""
    try:
        if os.environ.get("JARVIS_SUITE_RUNNING") and start is None:
            return False
        if not enabled():
            with _LOCK:
                _GEN[0] += 1
                _STATUS.clear()
                _STATUS.update({"at": time.time(), "models": [],
                                "off": "Keeping the next model ready is turned off."})
            return False
        current = str(current_preset or "")
        targets = [m for m in (_preset_model(p) for p in next_presets(current, previous_preset))
                   if m]
        loaded = _preset_model(current)
        wait = delay_s() if delay is None else delay
        with _LOCK:
            _GEN[0] += 1
            gen = _GEN[0]

        def run() -> None:
            end = time.monotonic() + wait
            while time.monotonic() < end:
                if _GEN[0] != gen:
                    return
                time.sleep(min(0.5, max(0.0, end - time.monotonic())))
            try:
                warm(targets, loaded=loaded, gen=gen)
            except Exception:                       # noqa: BLE001 - a speed-up, never a failure
                pass

        if start is not None:
            start(run)
        else:
            threading.Thread(target=run, name="atlas-swap-warm", daemon=True).start()
        return True
    except Exception:                               # noqa: BLE001
        return False


def cancel() -> None:
    with _LOCK:
        _GEN[0] += 1


def status() -> dict:
    """The last read, in words a screen or a spoken answer can use."""
    with _LOCK:
        got = json.loads(json.dumps(_STATUS, default=str))
    got["enabled"] = enabled()
    got["words"] = words(got)
    return got


def words(st: dict) -> str:
    if st.get("off") or not st.get("enabled", True):
        return "Keeping the next model ready in memory is turned off."
    rows = st.get("models") or []
    if not rows:
        return "No model has been read into memory ahead of time yet."
    out = []
    for r in rows:
        if r.get("do"):
            out.append(f"{r['model']} ({_gib(int(r.get('read') or r.get('bytes') or 0))}) "
                       f"is ready in memory, read in {r.get('seconds', 0)} s")
        else:
            out.append(f"{r['model']} was not read ahead because {r.get('why')}")
    return ". ".join(out) + "."


# --------------------------------------------------------------------------
#   Where the small jobs run (read on main, 2026-12-14)
# --------------------------------------------------------------------------

#: Each small job, where it runs, and the module that decides it. The guard
#: test reads each module and fails if it ever names a graphics card provider.
SMALL_JOBS = (
    ("speech to text (Parakeet, sherpa-onnx)", "processor", "jarvis_speech.py"),
    ("Atlas's voice (Kokoro, sherpa-onnx)",
     "processor (two Limits switches, the graphics card one and Auto, can move "
     "it to a card; both off by default)",
     "jarvis_speech.py"),
    ("the \"Hey Atlas\" listener on the PC (openWakeWord)", "processor", "jarvis_wakeword.py"),
    ("the end-of-turn check (Smart Turn)", "processor", "jarvis_turn.py"),
    ("the memory and notes search (bge-small)", "processor", "jarvis_memory.py"),
    ("the writing-style check", "processor", "jarvis_voiceprint.py"),
    ("the face's mouth timing", "processor", "jarvis_mouth.py"),
)


def where_small_jobs_run() -> str:
    lines = [f"{job}: {where}" for job, where, _ in SMALL_JOBS]
    return ("Only the chat model uses the graphics cards. " + "; ".join(lines) + ".")
