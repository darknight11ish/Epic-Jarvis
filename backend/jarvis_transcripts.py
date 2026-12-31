"""jarvis_transcripts.py - turn a long recording into one transcript file, on this PC.

WHAT IT IS, IN PLAIN WORDS (the owner's request, 2026-12-12: a family book with
their grandma, so "every recording analyzed and turned into a transcript")
    You name ONE recording (or, since step 2, a whole folder of them) inside a
    folder you listed under "Folders Jarvis may look in". After one approval card, Atlas turns its speech into words on this
    PC and saves them as a NEW file beside it, `<recording> - transcript.md`,
    with a time stamp on every line and who was speaking ("You" for your own
    trained voice, "Speaker 1", "Speaker 2" ... for everyone else). The
    recording itself is never changed, moved or copied anywhere else, and
    nothing is sent off the PC.

WHAT IT REUSES, NEVER A NEW MODEL
    * Speech-to-text: the existing reader (`jarvis_media_read.read_media`, the
      sherpa-onnx Parakeet model, English only), fed in 9-minute parts by
      `jarvis_call_notes.transcribe_wav`, because that reader stops at 10
      minutes. So a recording of up to MAX_SECONDS (4 hours) works.
    * Who spoke: `jarvis_call_notes.label_defaults` and `label_segments` - the
      owner's voice print first, then clusters of the other voices, and plainly
      "Speaker" on every line when no speaker model or voice print is here.
      Never a guessed name.
    * Decoding: the PC's own ffmpeg, as a bounded child process with no network
      protocols, into ONE private temporary WAV that is deleted afterwards.
      A WAV that is already 16 kHz mono 16-bit needs no ffmpeg.

A WHOLE FOLDER AT ONCE (step 2, the same day)
    Name a folder instead of a recording and ONE card lists every recording
    directly inside it (not its sub-folders), in name order, leaving out any
    that already have a transcript (a transcript beside it whose header names
    it) or are already in the list - at most MAX_BATCH per card. They are done
    one at a time, `status()` says "7 of 23 done" per folder, and after a
    restart the ready plug-in `transcripts` calls `install()`, which picks the
    list back up a minute later: waiting recordings carry on, and the one that
    was half-done starts again from its beginning (a transcript is written in
    one go at the end, so a half-written one is never left behind).

THE TWO STEPS (the approval card sits between them)
    prepare(args)  checks the request and returns the card's words and the plan
                   (which recording, which new file). Writes nothing.
    run(plan)      queues the work after the card said yes and returns at once;
                   ONE background worker does one recording at a time, so the
                   chat is never blocked, and `status()` says where each one is.

THE RULES IT KEEPS
    * Only inside a folder you listed (`jarvis_documents.allowed_path`, the one
      folder rule), so nothing happens until you have listed one.
    * The write asks every time: gate action ACTION at tier "ask", refused here
      at any other tier as a belt under the card.
    * A NEW file only: an existing transcript is never overwritten (a second
      one gets " (2)"), and the file is opened with O_EXCL.
    * `[transcripts] enabled = "off"` in jarvis-framework.toml switches it off.
    * Local only: no network, no learner, no memory fact. The transcript is
      other people's words, so it is never learned from and never sent to a
      cloud model by this module; the tool's answer carries only file names
      and counts, never the words.

HONEST LIMITS
    * English speech only (the reader's own model). Time stamps are per
      ~10-second window, so two people inside one window get one label.
    * Speaker labels need the speaker model and your own trained voice print.
    * While Atlas is listening or speaking the reader is busy; a part that
      stays busy is written into the transcript as "(not transcribed: ...)"
      instead of invented words.
    * Nothing here was run on the owner's PC when it was written.

Standard library only (numpy is not needed here). No model is loaded at import.
"""
from __future__ import annotations

import datetime as _dt
import contextlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
import wave
from pathlib import Path
from typing import Callable, Optional

ACTION = "recording_transcript_write"
TOOL_VERB = "transcribe"
STATUS_VERB = "transcripts"
SUFFIX = " - transcript.md"

AUDIO_EXTS = (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma")
VIDEO_EXTS = (".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v")
MEDIA_EXTS = AUDIO_EXTS + VIDEO_EXTS

MAX_SECONDS = 4 * 60 * 60                 # the call recorder's own ceiling
MAX_BYTES = 4 * 1024 * 1024 * 1024        # 4 GB of source file
RATE = 16000
#: The decoded WAV can be at most this big: MAX_SECONDS of 16 kHz mono 16-bit.
MAX_WAV_BYTES = MAX_SECONDS * RATE * 2 + 1024
#: ffmpeg gets this long per hour of sound it may produce, plus a floor.
DECODE_SECONDS_FLOOR = 300.0
DECODE_SECONDS_PER_HOUR = 600.0
MAX_JOBS_KEPT = 200
MAX_BATCH = 200                           # recordings per folder card
CARD_NAMES = 25                           # names spelled out on that card

STATE_FOLDER = "recording-transcripts"
STATE_FILE = "jobs.json"
CONFIG_DIR_ENV = ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR")
STATE_ENV = "JARVIS_TRANSCRIPTS_STATE"

OFF_MESSAGE = ("Turning recordings into transcripts is switched off in the settings file "
               "(`[transcripts] enabled = \"off\"`). Remove that line and ask again.")
NOT_ASKED = ("I will not save a transcript unless it asks you first, and \"What asks first\" "
             "is set to {tier} for this. Put it back to ask.")
NO_FFMPEG = ("This PC has no ffmpeg, so this recording's sound cannot be read. Install "
             "ffmpeg (a free audio tool), or use a 16 kHz mono WAV, which needs none.")
NOT_MEDIA = ("that is not a recording this reader knows (wav, mp3, m4a, aac, flac, ogg, "
             "opus, wma, mp4, mkv, mov, webm, avi, m4v)")

_LOCK = threading.RLock()
_WAKE = threading.Event()
_WORKER: dict = {"thread": None, "resumed": False}


class Refused(Exception):
    """One plain sentence, and nothing else."""


# --------------------------------------------------------------------------
#   Settings, tier, folders - each the project's own, never a copy
# --------------------------------------------------------------------------

def _framework():
    try:
        import jarvis_framework
        return jarvis_framework
    except Exception:                                       # noqa: BLE001
        return None


def enabled(framework: Optional[dict] = None) -> bool:
    """On unless `[transcripts] enabled` says "off". The real switches are the
    folder list (empty by default) and the card on every recording."""
    cfg = framework
    if cfg is None:
        fw = _framework()
        try:
            cfg = fw.load_framework() if fw is not None else {}
        except Exception:                                   # noqa: BLE001
            cfg = {}
    section = (cfg or {}).get("transcripts") if isinstance(cfg, dict) else None
    if isinstance(section, dict):
        value = section.get("enabled")
        if value is False or str(value).strip().lower() in ("off", "false", "no"):
            return False
    return True


def _tier(action: str) -> str:
    fw = _framework()
    if fw is not None:
        try:
            return str(fw.action_tier(action) or "ask").strip().lower()
        except Exception:                                   # noqa: BLE001
            pass
    return "ask"


def _allowed(path: str):
    """(real path, listed folder) or None - `jarvis_documents.allowed_path`."""
    import jarvis_documents as DOCS
    return DOCS.allowed_path(path)


def _may(path: str, *, write: bool = False) -> None:
    """Refuse a path on the "Protected from Atlas" list. Asked again when the
    job runs: the list may have changed since the card, and `_allowed()` lets a
    read-only folder through because reading there is fine."""
    import jarvis_documents as DOCS
    why = DOCS.off_limits(str(path), write=write)
    if why:
        raise Refused(why)


def _audit(event: str, detail: dict) -> None:
    fw = _framework()
    if fw is None:
        return
    try:
        fw.audit_log("transcripts." + event, detail)
    except Exception:                                       # noqa: BLE001
        pass


def _config_dir() -> Path:
    for name in CONFIG_DIR_ENV:
        value = os.environ.get(name, "").strip()
        if value:
            return Path(os.path.expanduser(value))
    fw = _framework()
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:                                   # noqa: BLE001
            pass
    return Path(os.path.expanduser("~")) / ".openjarvis"


def state_dir() -> Path:
    value = os.environ.get(STATE_ENV, "").strip()
    if value:
        return Path(os.path.expanduser(value))
    return _config_dir() / STATE_FOLDER


# --------------------------------------------------------------------------
#   The job list - file names and states only, never the words
# --------------------------------------------------------------------------

def _state_path() -> Path:
    return state_dir() / STATE_FILE


def _load_jobs() -> list:
    try:
        data = json.loads(_state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    jobs = data.get("jobs") if isinstance(data, dict) else None
    return [j for j in jobs if isinstance(j, dict)] if isinstance(jobs, list) else []


def _trim(jobs: list) -> list:
    """Keep every job still to do, and the newest MAX_JOBS_KEPT finished ones -
    a big folder must never push a waiting recording out of the list."""
    finished = [i for i, j in enumerate(jobs) if j.get("state") not in ("waiting", "working")]
    drop = set(finished[:max(0, len(finished) - MAX_JOBS_KEPT)])
    return [j for i, j in enumerate(jobs) if i not in drop]


def _save_jobs(jobs: list) -> None:
    path = _state_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"jobs": _trim(jobs)}, indent=1), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass


def _update_job(job_id: str, **fields) -> dict:
    with _LOCK:
        jobs = _load_jobs()
        for job in jobs:
            if job.get("id") == job_id:
                job.update(fields)
                job["updated_at"] = _now()
                _save_jobs(jobs)
                return dict(job)
    return {}


def _now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


# --------------------------------------------------------------------------
#   Names
# --------------------------------------------------------------------------

def transcript_path(recording: str, *, exists: Callable = os.path.exists,
                    taken=()) -> str:
    """`<folder>/<recording name> - transcript.md`, with " (2)", " (3)" ... when
    that name is already used on disk or by a job waiting in the list."""
    src = Path(recording)
    stem = src.stem
    used = {str(t).casefold() for t in taken}
    for number in range(1, 1000):
        tail = SUFFIX if number == 1 else f" - transcript ({number}).md"
        candidate = str(src.with_name(stem + tail))
        if not exists(candidate) and candidate.casefold() not in used:
            return candidate
    raise Refused("there are too many transcripts of that recording already")


def _waiting_outputs() -> list:
    return [str(j.get("output") or "") for j in _load_jobs()
            if j.get("state") in ("waiting", "working")]


# --------------------------------------------------------------------------
#   prepare / run - the my_files door's two halves
# --------------------------------------------------------------------------

def prepare(args: dict, *, tier_of: Optional[Callable] = None,
            allowed: Optional[Callable] = None,
            framework: Optional[dict] = None):
    """(plan, the card's words) for one recording, or for every recording
    directly inside one folder (step 2), or ValueError with ONE plain
    sentence. Writes nothing; `run()` happens only after the card said yes."""
    if not enabled(framework):
        raise ValueError(OFF_MESSAGE)
    tier = (tier_of or _tier)(ACTION)
    if tier != "ask":
        raise ValueError(NOT_ASKED.format(tier=tier))
    raw = args.get("path")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("say which recording to turn into a transcript - its full path, "
                         "or the folder that holds the recordings")
    check = allowed or _allowed
    try:
        got = check(raw.strip())
    except Exception as exc:                                # noqa: BLE001
        raise ValueError(f"the folder list could not be read ({type(exc).__name__}), "
                         f"so nothing was opened")
    if not got:
        raise ValueError("that recording is not inside a folder on your list, so it was "
                         "not opened")
    real = str(got[0])
    if os.path.isdir(real):
        return _prepare_folder(real, check)
    if Path(real).suffix.lower() not in MEDIA_EXTS:
        raise ValueError(NOT_MEDIA)
    if not os.path.isfile(real):
        raise ValueError("that recording is not there any more")
    try:
        size = os.path.getsize(real)
    except OSError as exc:
        raise ValueError(f"that recording could not be read ({type(exc).__name__})")
    if size <= 0:
        raise ValueError("that recording is empty")
    if size > MAX_BYTES:
        raise ValueError("that recording is bigger than 4 GB, which is this reader's limit")
    folder = os.path.dirname(real)
    if not os.access(folder, os.W_OK):
        raise ValueError(f"I cannot write in {folder}, so I could not save the transcript "
                         f"there")
    try:
        output = transcript_path(real, taken=_waiting_outputs())
    except Refused as exc:
        raise ValueError(str(exc))
    plan = {"recording": real, "output": output, "bytes": size, "action": ACTION}
    card = "\n".join([
        f"Turn one recording into a transcript on this PC: {os.path.basename(real)}",
        f"Folder: {folder}",
        f"New file: {os.path.basename(output)}",
        "Every line gets a time stamp and who was speaking (\"You\" for your own trained "
        "voice, \"Speaker 1\", \"Speaker 2\" ... for others). English speech only.",
        "The recording is not changed, no existing file is overwritten, and nothing is "
        "sent off this PC. A long recording takes a while; ask \"how are my transcripts "
        "going?\" at any time.",
    ])
    return plan, card


def already_transcribed(recording: str) -> bool:
    """True when a transcript beside `recording` names it in its header - so a
    folder asked for twice does not do the same recording twice. Reads at most
    the first 600 bytes of each `<name> - transcript*.md` beside it."""
    src = Path(recording)
    try:
        names = os.listdir(src.parent)
    except OSError:
        return False
    head_line = f"recording: {json.dumps(src.name)}"
    prefix = (src.stem + " - transcript").casefold()
    for name in names:
        low = name.casefold()
        if not (low.startswith(prefix) and low.endswith(".md")):
            continue
        try:
            with open(src.parent / name, "r", encoding="utf-8", errors="replace") as handle:
                head = handle.read(600)
        except OSError:
            continue
        if head_line in head.splitlines():
            return True
    return False


def _prepare_folder(folder: str, check: Callable):
    """Step 2: every recording DIRECTLY inside `folder` (not its sub-folders),
    in name order, minus any that already have a transcript or are already in
    the list. One card for all of them; at most MAX_BATCH per card."""
    if not os.access(folder, os.W_OK):
        raise ValueError(f"I cannot write in {folder}, so I could not save transcripts "
                         f"there")
    try:
        names = sorted(os.listdir(folder), key=lambda n: (n.casefold(), n))
    except OSError as exc:
        raise ValueError(f"that folder could not be read ({type(exc).__name__})")
    in_list = {str(j.get("recording") or "").casefold() for j in _load_jobs()
               if j.get("state") in ("waiting", "working")}
    taken = _waiting_outputs()
    items, done_before, queued_before, unreadable = [], 0, 0, 0
    more = 0
    for name in names:
        if Path(name).suffix.lower() not in MEDIA_EXTS:
            continue
        path = os.path.join(folder, name)
        try:
            got = check(path)
        except Exception:                                   # noqa: BLE001
            got = None
        if not got or not os.path.isfile(str(got[0])):
            continue
        real = str(got[0])
        if os.path.dirname(real) != folder:
            continue                                         # a link out of the folder
        if real.casefold() in in_list:
            queued_before += 1
            continue
        if already_transcribed(real):
            done_before += 1
            continue
        try:
            size = os.path.getsize(real)
        except OSError:
            unreadable += 1
            continue
        if size <= 0 or size > MAX_BYTES:
            unreadable += 1
            continue
        if len(items) >= MAX_BATCH:
            more += 1
            continue
        try:
            output = transcript_path(real, taken=taken)
        except Refused:
            unreadable += 1
            continue
        taken.append(output)
        items.append({"recording": real, "output": output, "bytes": size})
    if not items:
        why = []
        if done_before:
            why.append(f"{done_before} already have a transcript")
        if queued_before:
            why.append(f"{queued_before} are already being done")
        if unreadable:
            why.append(f"{unreadable} could not be used (empty, over 4 GB or unreadable)")
        raise ValueError("there are no recordings to transcribe directly inside that folder"
                         + (" (" + "; ".join(why) + ")" if why else "")
                         + ". Sub-folders are not looked in; name one of them to do it.")
    plan = {"folder": folder, "items": items, "action": ACTION,
            "bytes": sum(i["bytes"] for i in items)}
    shown = [os.path.basename(i["recording"]) for i in items[:CARD_NAMES]]
    lines = [f"Turn {len(items)} recording(s) in one folder into transcripts on this PC.",
             f"Folder: {folder}",
             "Recordings: " + ", ".join(shown)
             + (f", and {len(items) - len(shown)} more" if len(items) > len(shown) else "")]
    skipped = []
    if done_before:
        skipped.append(f"{done_before} that already have a transcript")
    if queued_before:
        skipped.append(f"{queued_before} already being done")
    if unreadable:
        skipped.append(f"{unreadable} that could not be used")
    if skipped:
        lines.append("Skipped: " + "; ".join(skipped) + ".")
    if more:
        lines.append(f"{more} more recording(s) wait for next time (at most {MAX_BATCH} "
                     f"per card); ask for this folder again once these are done.")
    lines += [
        "Each gets a NEW file beside it, \"<name> - transcript.md\", with a time stamp "
        "and who was speaking on every line. English speech only. Sub-folders are not "
        "looked in.",
        "No recording is changed, no existing file is overwritten, and nothing is sent "
        "off this PC. They are done one at a time; ask \"how are my transcripts going?\" "
        "at any time, and if Atlas restarts it carries on where it left off.",
    ]
    return plan, "\n".join(lines)


def run(plan: dict, *, spawn: Optional[Callable] = None) -> dict:
    """Queue the approved recording(s) and return at once (the my_files run
    half). A folder plan queues every recording under one batch id."""
    _resume_once(spawn)
    if isinstance(plan, dict) and isinstance(plan.get("items"), list) and plan.get("items"):
        return _run_folder(plan, spawn)
    if not isinstance(plan, dict) or not plan.get("recording") or not plan.get("output"):
        return {"ok": False, "error": "that recording was not worked out, so nothing was "
                                      "started."}
    job = _new_job(plan["recording"], plan["output"])
    with _LOCK:
        jobs = _load_jobs()
        jobs.append(job)
        _save_jobs(jobs)
    _audit("queued", {"job": job["id"]})
    _ensure_worker(spawn)
    ahead = sum(1 for j in _load_jobs() if j.get("state") in ("waiting", "working")) - 1
    queue = f" {ahead} other recording(s) are ahead of it." if ahead > 0 else ""
    return {"ok": True, "job": job["id"], "recording": os.path.basename(job["recording"]),
            "output": job["output"],
            "say": (f"Started turning {os.path.basename(job['recording'])} into a transcript "
                    f"on this PC.{queue} It will be saved as "
                    f"{os.path.basename(job['output'])} beside the recording. A long "
                    f"recording takes a while; ask how your transcripts are going any time.")}


def _new_job(recording: str, output: str, batch: str = "", folder: str = "") -> dict:
    job = {"id": "tr_" + uuid.uuid4().hex[:16], "recording": str(recording),
           "output": str(output), "state": "waiting", "created_at": _now(),
           "updated_at": _now(), "message": "Waiting its turn."}
    if batch:
        job["batch"] = batch
        job["folder"] = str(folder)
    return job


def _run_folder(plan: dict, spawn: Optional[Callable]) -> dict:
    folder = str(plan.get("folder") or "")
    batch = "trb_" + uuid.uuid4().hex[:12]
    new = []
    with _LOCK:
        jobs = _load_jobs()
        busy = {str(j.get("recording") or "").casefold() for j in jobs
                if j.get("state") in ("waiting", "working")}
        for item in plan["items"][:MAX_BATCH]:
            if not isinstance(item, dict) or not item.get("recording") or not item.get("output"):
                continue
            if str(item["recording"]).casefold() in busy:
                continue                                     # queued since the card
            new.append(_new_job(item["recording"], item["output"], batch, folder))
        jobs.extend(new)
        _save_jobs(jobs)
    if not new:
        return {"ok": False, "error": "those recordings are already being done, so nothing "
                                      "new was started."}
    _audit("queued", {"batch": batch, "count": len(new)})
    _ensure_worker(spawn)
    return {"ok": True, "batch": batch, "count": len(new),
            "folder": os.path.basename(folder) or folder,
            "say": (f"Started turning {len(new)} recording(s) from "
                    f"{os.path.basename(folder) or folder} into transcripts on this PC, one "
                    f"at a time. Each is saved beside its recording as \"<name> - "
                    f"transcript.md\". This can take a long while; ask how your transcripts "
                    f"are going any time, and if Atlas restarts it carries on where it left "
                    f"off.")}


def status(limit: int = 20) -> dict:
    """Where each recording is: waiting, working, done or failed. Names and
    counts only - the transcript's words are never part of this answer."""
    _resume_once()
    jobs = _load_jobs()
    rows = []
    for job in reversed(jobs[-max(1, int(limit)):]):
        rows.append({"recording": os.path.basename(str(job.get("recording") or "")),
                     "state": str(job.get("state") or ""),
                     "transcript": str(job.get("output") or "")
                     if job.get("state") == "done" else "",
                     "lines": int(job.get("lines") or 0),
                     "speakers": list(job.get("speakers") or []),
                     "message": str(job.get("message") or "")})
    counts = {}
    for job in jobs:
        counts[str(job.get("state") or "")] = counts.get(str(job.get("state") or ""), 0) + 1
    return {"ok": True, "jobs": rows, "counts": counts, "batches": batches(jobs),
            "what": "the recordings being turned into transcripts on this PC"}


def batches(jobs: Optional[list] = None) -> list:
    """One row per folder request, newest first: how many are done of how many
    ("7 of 23 done"), and how many failed. Names and counts only."""
    jobs = _load_jobs() if jobs is None else jobs
    order, rows = [], {}
    for job in jobs:
        bid = str(job.get("batch") or "")
        if not bid:
            continue
        if bid not in rows:
            order.append(bid)
            rows[bid] = {"batch": bid, "folder": str(job.get("folder") or ""),
                         "total": 0, "done": 0, "failed": 0, "waiting": 0, "working": 0}
        row = rows[bid]
        row["total"] += 1
        state = str(job.get("state") or "")
        if state in ("done", "failed", "waiting", "working"):
            row[state] += 1
    out = []
    for bid in reversed(order):
        row = rows[bid]
        finished = row["done"] + row["failed"]
        row["progress"] = (f"{row['done']} of {row['total']} done"
                           + (f", {row['failed']} could not be made" if row["failed"] else "")
                           + ("" if finished < row["total"] else " - finished"))
        out.append(row)
    return out


# --------------------------------------------------------------------------
#   The worker - one recording at a time
# --------------------------------------------------------------------------

def _ensure_worker(spawn: Optional[Callable] = None) -> None:
    with _LOCK:
        thread = _WORKER.get("thread")
        if thread is not None and thread.is_alive():
            _WAKE.set()
            return
        if spawn is not None:
            spawn(work_queue)
            return
        thread = threading.Thread(target=work_queue, name="jarvis-transcripts",
                                  daemon=True)
        _WORKER["thread"] = thread
        thread.start()


def _next_job() -> Optional[dict]:
    with _LOCK:
        jobs = _load_jobs()
        for job in jobs:
            if job.get("state") == "waiting":
                job["state"] = "working"
                job["message"] = "Turning the speech into words."
                job["updated_at"] = _now()
                _save_jobs(jobs)
                return dict(job)
    return None


def work_queue(**seams) -> int:
    """Run every waiting job, one after another, then return how many ran."""
    done = 0

    def read():
        with _LOCK:
            waiting = sum(1 for j in _load_jobs() if j.get("state") == "waiting")
        return {"step": done + 1, "of": done + 1 + waiting}

    try:
        import jarvis_task_control as TC
        listed = TC.busy("transcripts", "Turning a recording into words", read=read, tell=True)
    except Exception:                                       # noqa: BLE001
        listed = contextlib.nullcontext()
    job = _next_job()
    if job is None:
        return done
    with listed:
        while job is not None:
            transcribe_job(job, **seams)
            done += 1
            job = _next_job()
    return done


def _ffmpeg() -> Optional[str]:
    return shutil.which("ffmpeg")


def _child_env() -> dict:
    try:
        import jarvis_child_env
        return jarvis_child_env.inherited()
    except Exception:                                       # noqa: BLE001
        return {k: v for k, v in os.environ.items()
                if k in ("PATH", "SYSTEMROOT", "WINDIR") and v}


def _is_plain_wav(path: str) -> bool:
    """A WAV that is already what the reader wants: 16 kHz, mono, 16-bit."""
    if Path(path).suffix.lower() != ".wav":
        return False
    try:
        with wave.open(path, "rb") as handle:
            return (handle.getframerate() == RATE and handle.getnchannels() == 1
                    and handle.getsampwidth() == 2)
    except (OSError, wave.Error, EOFError):
        return False


def decode_to_wav(source: str, target: str, *, runner: Optional[Callable] = None) -> float:
    """Write `target` as a 16 kHz mono 16-bit WAV of `source` and return its
    length in seconds. Raises Refused with one plain sentence."""
    if _is_plain_wav(source):
        shutil.copyfile(source, target)
    else:
        exe = _ffmpeg()
        if not exe and runner is None:
            raise Refused(NO_FFMPEG)
        argv = [exe or "ffmpeg", "-nostdin", "-v", "error", "-y",
                "-protocol_whitelist", "file,pipe", "-i", source,
                "-vn", "-ac", "1", "-ar", str(RATE), "-c:a", "pcm_s16le",
                "-t", str(MAX_SECONDS), "-f", "wav", target]
        timeout = DECODE_SECONDS_FLOOR + DECODE_SECONDS_PER_HOUR * (MAX_SECONDS / 3600.0)
        if runner is not None:
            code = runner(argv, timeout)
        else:
            code = _run_child(argv, timeout, target)
        if code != 0 or not os.path.isfile(target):
            raise Refused("the decoder could not read this recording, so nothing was "
                          "transcribed.")
    try:
        if os.path.getsize(target) > MAX_WAV_BYTES:
            raise Refused("the decoded sound was bigger than this reader allows.")
        with wave.open(target, "rb") as handle:
            seconds = handle.getnframes() / float(handle.getframerate() or RATE)
    except Refused:
        raise
    except (OSError, wave.Error, EOFError) as exc:
        raise Refused(f"the decoded sound could not be read ({type(exc).__name__}).")
    if seconds <= 0:
        raise Refused("no sound was found in that recording.")
    return seconds


def _run_child(argv: list, timeout: float, target: str) -> int:
    """ffmpeg as a child: no shell, no stdin, a scrubbed environment, a wall
    clock, and stopped if its output grows past MAX_WAV_BYTES."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, env=_child_env(),
                                creationflags=flags)
    except Exception as exc:                                # noqa: BLE001
        raise Refused(f"the decoder could not start ({type(exc).__name__}).")
    deadline = time.monotonic() + float(timeout)
    while proc.poll() is None:
        if time.monotonic() > deadline:
            proc.kill()
            raise Refused("the decoder took too long and was stopped.")
        try:
            if os.path.getsize(target) > MAX_WAV_BYTES:
                proc.kill()
                raise Refused("the decoded sound grew past this reader's limit.")
        except OSError:
            pass
        time.sleep(0.5)
    return int(proc.returncode or 0)


def _stamp(seconds: float) -> str:
    total = max(0, int(float(seconds or 0)))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def _length_words(seconds: float) -> str:
    total = max(0, int(round(float(seconds or 0))))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}h {minutes:02d}m {secs:02d}s"
    if minutes:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


def render(*, recording: str, seconds: float, lines: list, speakers: list,
           speaker_why: str = "", gaps: Optional[list] = None,
           made_at: Optional[str] = None) -> str:
    """The transcript file: a small header, then `[HH:MM:SS] Speaker: words`.
    The time is how far into the recording the line was said."""
    name = os.path.basename(recording)
    head = [
        "---",
        f"recording: {json.dumps(name)}",
        f"length: {json.dumps(_length_words(seconds))}",
        f"length_seconds: {int(round(float(seconds or 0)))}",
        f"speakers: {json.dumps(list(speakers))}",
        f"transcribed_at: {json.dumps(made_at or _now())}",
        "transcribed_on: \"this PC (Atlas)\"",
        "english_only: true",
        "---",
        f"# Transcript - {Path(name).stem}",
        "",
        f"Recording: {name} ({_length_words(seconds)}). Transcribed on this PC.",
        "Speakers: " + (", ".join(speakers) if speakers else "Speaker")
        + (f" ({speaker_why})" if speaker_why else "") + ".",
        "",
    ]
    rows = [(float(line.get("start") or 0.0),
             f"[{_stamp(line.get('start'))}] {line.get('speaker') or 'Speaker'}: "
             f"{str(line.get('text') or '').strip()}") for line in lines]
    for gap in gaps or []:
        rows.append((float(gap.get("start") or 0.0),
                     f"[{_stamp(gap.get('start'))}] (not transcribed: "
                     f"{gap.get('reason') or 'not available'})"))
    rows.sort(key=lambda r: r[0])
    body = [r[1] for r in rows]
    if not lines:
        body += ["", "(No words were recognised in this recording.)"]
    return "\n".join(head + body) + "\n"


def write_new(path: str, text: str, recording: str = "") -> str:
    """Write `text` to a NEW file (O_EXCL). If the name was taken meanwhile, the
    next free " (n)" name beside `recording`. Returns the path written."""
    _may(path, write=True)
    target, tried = path, [path]
    for _ in range(50):
        try:
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            if not recording:
                raise Refused("a transcript with that name is already there")
            target = transcript_path(recording, taken=tried)
            tried.append(target)
            continue
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        return target
    raise Refused("a new file name could not be found for the transcript")


def transcribe_job(job: dict, *, decode: Optional[Callable] = None,
                   transcribe: Optional[Callable] = None,
                   labels: Optional[Callable] = None) -> dict:
    """Do one job end to end. Never raises; the job list is the report."""
    job_id = str(job.get("id") or "")
    source = str(job.get("recording") or "")
    output = str(job.get("output") or "")
    work = tempfile.mkdtemp(prefix="jarvis-transcript-")
    try:
        import jarvis_call_notes as CN
        wav = os.path.join(work, "audio.wav")
        try:
            if not os.path.isfile(source):
                raise Refused("the recording is not there any more")
            _may(source)
            _may(output, write=True)
            seconds = (decode or decode_to_wav)(source, wav)
        except Refused as exc:
            return _update_job(job_id, state="failed", message=str(exc))
        read = (transcribe or CN.transcribe_wav)(wav)
        if labels is not None:
            labelled = labels(read.get("segments") or [], wav)
        else:
            embedder, profile, why = CN.label_defaults()
            labelled = {"lines": [], "speakers": ["Speaker"], "method": "none", "why": why}
            if read.get("segments"):
                handle = None
                try:
                    handle = CN.WavReader(wav)
                    labelled = CN.label_segments(read["segments"], wav=handle,
                                                 embedder=embedder, profile=profile,
                                                 rate=RATE)
                finally:
                    if handle is not None:
                        handle.close()
        text = render(recording=source, seconds=seconds, lines=labelled.get("lines") or [],
                      speakers=labelled.get("speakers") or ["Speaker"],
                      speaker_why=labelled.get("why") or read.get("why") or "",
                      gaps=read.get("gaps") or [])
        written = write_new(output, text, source)
        lines = len(labelled.get("lines") or [])
        gaps = len(read.get("gaps") or [])
        message = (f"Saved {lines} lines to {os.path.basename(written)}."
                   + (f" {gaps} part(s) could not be read and are marked in the file."
                      if gaps else "")
                   + (" Only the first 4 hours were read; the rest of the recording "
                      "is not in this transcript." if seconds >= MAX_SECONDS - 1 else ""))
        _audit("done", {"job": job_id, "lines": lines, "gaps": gaps})
        return _update_job(job_id, state="done", output=written, lines=lines,
                           speakers=list(labelled.get("speakers") or []),
                           seconds=round(float(seconds), 1), message=message)
    except Exception as exc:                                # noqa: BLE001
        _audit("failed", {"job": job_id, "why": type(exc).__name__})
        return _update_job(job_id, state="failed",
                           message=f"The transcript could not be made ({type(exc).__name__}). "
                                   f"The recording is unchanged.")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _resume_once(spawn: Optional[Callable] = None) -> None:
    with _LOCK:
        if _WORKER.get("resumed"):
            return
        _WORKER["resumed"] = True
    resume(spawn)


def resume(spawn: Optional[Callable] = None) -> int:
    """After a restart, a job that was 'working' starts again from its beginning
    (a half-written transcript is never left: the file is written in one go at
    the end). Returns how many jobs are waiting now; starts the worker if any."""
    with _LOCK:
        jobs = _load_jobs()
        changed = False
        for job in jobs:
            if job.get("state") == "working":
                job["state"] = "waiting"
                job["message"] = "Atlas restarted; starting this one again."
                changed = True
        if changed:
            _save_jobs(jobs)
        waiting = sum(1 for j in jobs if j.get("state") == "waiting")
    if waiting:
        _ensure_worker(spawn)
    return waiting


# --------------------------------------------------------------------------
#   Step 3 - name the speakers ("Speaker 1" -> "Grandma")
# --------------------------------------------------------------------------

NAMES_ACTION = "transcript_speaker_names"
NAMES_VERB = "name_speakers"
MAX_TRANSCRIPT_BYTES = 8 * 1024 * 1024
MAX_NAME_CHARS = 40
ATLAS_MARK = 'transcribed_on: "this PC (Atlas)"'
_LINE = re.compile(r"^(\[\d{2}:\d{2}:\d{2}\] )([^:\n]+): (.*)$")
_PAIR = re.compile(r"^\s*(.+?)\s*(?:=|->|→)\s*(.+?)\s*$")


def parse_names(words: str) -> list:
    """`Speaker 1 = Grandma; Speaker 2 -> Uncle Joe` into [(old, new), ...].
    ValueError with one plain sentence when a part cannot be read."""
    if not isinstance(words, str) or not words.strip():
        raise ValueError("say who is who, for example: Speaker 1 = Grandma; Speaker 2 = Joe")
    pairs = []
    for part in re.split(r"[;\n]|,(?=[^,]*(?:=|->|→))", words):
        if not part.strip():
            continue
        got = _PAIR.match(part)
        if not got:
            raise ValueError(f"I could not read \"{part.strip()[:60]}\" - write it as "
                             f"Speaker 1 = Grandma")
        old, new = got.group(1).strip().strip('"'), got.group(2).strip().strip('"')
        if not new or len(new) > MAX_NAME_CHARS:
            raise ValueError(f"a name must be 1 to {MAX_NAME_CHARS} characters")
        if any(ch in new for ch in ":[]\r\n\t") or new.startswith("(") \
                or any(ord(ch) < 32 for ch in new):
            raise ValueError(f"\"{new[:40]}\" cannot be a name here (no colons, brackets "
                             f"or line breaks)")
        pairs.append((old, new))
    if not pairs:
        raise ValueError("say who is who, for example: Speaker 1 = Grandma")
    if len({old.casefold() for old, _ in pairs}) != len(pairs):
        raise ValueError("each speaker can be given one name at a time")
    return pairs


def _is_transcript(text: str) -> bool:
    return text.startswith("---\n") and ATLAS_MARK in text[:1200]


def _read_transcript(path: str) -> tuple:
    """(text, bytes) of an Atlas transcript file, or ValueError."""
    if not os.path.isfile(path):
        raise ValueError("that transcript is not there any more")
    size = os.path.getsize(path)
    if size > MAX_TRANSCRIPT_BYTES:
        raise ValueError("that transcript is bigger than 8 MB, which is more than this "
                         "can change")
    with open(path, "rb") as handle:
        data = handle.read()
    try:
        text = data.decode("utf-8").replace("\r\n", "\n")  # a Windows editor
    except UnicodeDecodeError:
        raise ValueError("that file is not a transcript Atlas made")
    if not _is_transcript(text):
        raise ValueError("that file is not a transcript Atlas made, so I will not change it")
    return text, data


def _header_list(text: str, key: str) -> list:
    for line in text.split("\n")[:20]:
        if line.startswith(key + ": "):
            try:
                value = json.loads(line[len(key) + 2:])
            except ValueError:
                return []
            return [str(v) for v in value] if isinstance(value, list) else []
    return []


def apply_names(text: str, pairs: list) -> tuple:
    """(new text, {old: lines changed}). Only the speaker label at the start of
    a `[HH:MM:SS] label: words` line and the header's speaker list change;
    the words people said are never touched."""
    mapping = {old: new for old, new in pairs}
    counts = {old: 0 for old in mapping}
    out = []
    lines = text.split("\n")
    in_head = lines[:1] == ["---"]
    closing = out_closing = 0
    for index, line in enumerate(lines):
        if in_head and index > 0 and line == "---":
            in_head = False
            closing, out_closing = index, len(out)
            out.append(line)
            continue
        if in_head:
            if line.startswith("speakers: "):
                names = _header_list(text, "speakers")
                renamed = []
                for name in names:
                    name = mapping.get(name, name)
                    if name not in renamed:
                        renamed.append(name)
                out.append("speakers: " + json.dumps(renamed))
                continue
            if line.startswith("named_speakers: "):
                continue                              # rewritten below
            out.append(line)
            continue
        got = _LINE.match(line)
        if got and got.group(2) in mapping:
            counts[got.group(2)] += 1
            out.append(got.group(1) + mapping[got.group(2)] + ": " + got.group(3))
            continue
        if line.startswith("Speakers: ") and index < closing + 8:
            names = _header_list(text, "speakers")
            renamed = []
            for name in names:
                name = mapping.get(name, name)
                if name not in renamed:
                    renamed.append(name)
            out.append("Speakers: " + (", ".join(renamed) if renamed else "Speaker") + ".")
            continue
        out.append(line)
    # The names given so far, kept in the header so the book (step 5) and a
    # later rename both know them. Earlier ones are carried forward.
    earlier = {}
    for line in lines[:closing]:
        if line.startswith("named_speakers: "):
            try:
                earlier = dict(json.loads(line[len("named_speakers: "):]))
            except (ValueError, TypeError):
                earlier = {}
    for old, new in mapping.items():
        source = next((k for k, v in earlier.items() if v == old), old)
        earlier[source] = new
    if closing:
        out.insert(out_closing, "named_speakers: " + json.dumps(earlier, ensure_ascii=False))
    return "\n".join(out), counts


def prepare_names(args: dict, *, tier_of: Optional[Callable] = None,
                  allowed: Optional[Callable] = None,
                  framework: Optional[dict] = None):
    """(plan, card) for giving names to the speakers in ONE transcript Atlas
    made. Writes nothing."""
    if not enabled(framework):
        raise ValueError(OFF_MESSAGE)
    tier = (tier_of or _tier)(NAMES_ACTION)
    if tier != "ask":
        raise ValueError(NOT_ASKED.format(tier=tier).replace("save a transcript",
                                                              "change a transcript"))
    raw = args.get("path")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("say which transcript - its full path")
    pairs = parse_names(args.get("words") or args.get("names") or "")
    try:
        got = (allowed or _allowed)(raw.strip())
    except Exception as exc:                                # noqa: BLE001
        raise ValueError(f"the folder list could not be read ({type(exc).__name__}), "
                         f"so nothing was opened")
    if not got:
        raise ValueError("that transcript is not inside a folder on your list, so it was "
                         "not opened")
    real = str(got[0])
    if Path(real).suffix.lower() != ".md":
        raise ValueError("that is not a transcript file (they end in .md)")
    text, data = _read_transcript(real)
    if not os.access(real, os.W_OK):
        raise ValueError("I cannot change that file (it is read-only)")
    new_text, counts = apply_names(text, pairs)
    missing = [old for old, n in counts.items() if n == 0
               and old not in _header_list(text, "speakers")]
    if missing:
        have = _header_list(text, "speakers") or ["Speaker"]
        raise ValueError(f"{', '.join(missing)} is not a speaker in that transcript; it has "
                         f"{', '.join(have)}")
    if new_text == text:
        raise ValueError("those names are already in that transcript, so nothing would change")
    import hashlib
    plan = {"transcript": real, "pairs": [list(p) for p in pairs],
            "sha256": hashlib.sha256(data).hexdigest(), "action": NAMES_ACTION}
    rows = [f"{old} becomes {new} ({counts[old]} line(s))" for old, new in pairs]
    plain = "Speaker" in [old for old, _ in pairs] and \
        _header_list(text, "speakers") in (["Speaker"], [])
    card = "\n".join(
        [f"Give names to the speakers in one transcript: {os.path.basename(real)}",
         f"Folder: {os.path.dirname(real)}"]
        + rows
        + (["This transcript could not tell the voices apart, so EVERY line gets that "
            "name."] if plain else [])
        + ["Only the speaker names change - never the words people said. The version "
           "before is saved by the File Guardian first, so it can be put back. Nothing is "
           "sent off this PC."])
    return plan, card


def run_names(plan: dict, *, snapshot: Optional[Callable] = None) -> dict:
    """After the card: check the file is unchanged since the card, save the old
    version through the File Guardian, then replace the file in one go."""
    import hashlib
    if not isinstance(plan, dict) or not plan.get("transcript") or not plan.get("pairs"):
        return {"ok": False, "error": "that change was not worked out, so nothing was changed."}
    path = str(plan["transcript"])
    try:
        _may(path, write=True)
        text, data = _read_transcript(path)
    except (ValueError, OSError, Refused) as exc:
        return {"ok": False, "error": f"{str(exc).rstrip('.')}. Nothing was changed."}
    if hashlib.sha256(data).hexdigest() != plan.get("sha256"):
        return {"ok": False, "error": "that transcript changed after the card was shown, so "
                                      "nothing was changed. Ask again to see the new card."}
    pairs = [(str(a), str(b)) for a, b in plan["pairs"]]
    new_text, counts = apply_names(text, pairs)
    try:
        if snapshot is not None:
            kept = snapshot(path)
        else:
            import jarvis_file_guardian as FG
            kept = FG.snapshot_before_write(
                path, reason="transcript speaker names: before an approved rename")
    except Exception as exc:                                # noqa: BLE001
        kept = {"ok": False, "error": type(exc).__name__}
    if not isinstance(kept, dict) or not kept.get("ok"):
        return {"ok": False, "error": "the copy of the old version could not be saved, so "
                                      "nothing was changed."}
    try:
        _replace_file(path, new_text)
    except OSError as exc:
        return {"ok": False, "error": f"the transcript could not be saved "
                                      f"({type(exc).__name__}); the old version is unchanged."}
    _audit("named", {"lines": sum(counts.values())})
    done = "; ".join(f"{old} is now {new} on {counts[old]} line(s)" for old, new in pairs)
    return {"ok": True, "transcript": path, "changed": counts,
            "say": (f"Done in {os.path.basename(path)}: {done}. The version before is kept "
                    f"by the File Guardian, so it can be put back.")}


def _replace_file(path: str, text: str) -> None:
    folder = os.path.dirname(path) or "."
    fd, tmpname = tempfile.mkstemp(prefix="." + os.path.basename(path) + ".",
                                   suffix=".atlas-save", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmpname, path)
    except BaseException:
        try:
            os.unlink(tmpname)
        except OSError:
            pass
        raise


# --------------------------------------------------------------------------
#   Step 4 - a clean copy: no "um"s, the original kept beside it
# --------------------------------------------------------------------------

CLEAN_ACTION = "transcript_clean_write"
CLEAN_VERB = "clean_transcript"
CLEAN_TAIL = " (clean)"


def _head_value(text: str, key: str) -> str:
    lines = text.split("\n")
    for line in lines[1:30]:
        if line == "---":
            break
        if line.startswith(key + ": "):
            try:
                return str(json.loads(line[len(key) + 2:]))
            except ValueError:
                return line[len(key) + 2:]
    return ""


def clean_line_words(words: str) -> str:
    """One line's words without "um"/"uh" and stutters, through the same rules
    talk-to-type uses (`jarvis_speech.clean_dictation`, from Handy). It never
    adds a word; a line left with no words comes back empty."""
    import jarvis_speech as SPEECH
    out = SPEECH.clean_dictation(words)
    out = re.sub(r"\s+([,.!?;:])", r"\1", out)
    out = re.sub(r"([,;:])(?=[,.!?;:])", "", out)
    out = out.lstrip(" ,;:.-").strip()
    if out and out[0].isalpha() and out[0].islower():
        out = out[0].upper() + out[1:]
    return out if re.search(r"\w", out) else ""


def clean_text(text: str, source_name: str) -> tuple:
    """(clean transcript text, words removed, lines dropped). Only the words
    after `[time] Name: ` change; the header says what this file is."""
    removed = dropped = 0
    out = []
    lines = text.split("\n")
    in_head = lines[:1] == ["---"]
    for index, line in enumerate(lines):
        if in_head and index > 0 and line == "---":
            in_head = False
            out.append(f"cleaned_from: {json.dumps(source_name, ensure_ascii=False)}")
            out.append('cleaned: "um, uh and repeated words taken out by fixed rules; '
                       'nothing added; the original transcript is kept beside this file"')
            out.append(line)
            continue
        if in_head:
            out.append(line)
            continue
        if line.startswith("# Transcript - "):
            out.append("# Transcript (clean) - " + line[len("# Transcript - "):])
            continue
        got = _LINE.match(line)
        if got:
            before = got.group(3)
            after = clean_line_words(before)
            removed += max(0, len(before.split()) - len(after.split()))
            if not after:
                dropped += 1
                continue
            out.append(got.group(1) + got.group(2) + ": " + after)
            continue
        out.append(line)
    return "\n".join(out), removed, dropped


def _clean_path(transcript: str, taken=()) -> str:
    src = Path(transcript)
    used = {str(t).casefold() for t in taken}
    for number in range(1, 1000):
        tail = CLEAN_TAIL if number == 1 else f"{CLEAN_TAIL} ({number})"
        candidate = str(src.with_name(src.stem + tail + ".md"))
        if not os.path.exists(candidate) and candidate.casefold() not in used:
            return candidate
    raise Refused("there are too many clean copies of that transcript already")


def _has_clean_copy(transcript: str) -> bool:
    src = Path(transcript)
    mark = f"cleaned_from: {json.dumps(src.name, ensure_ascii=False)}"
    prefix = (src.stem + CLEAN_TAIL).casefold()
    try:
        names = os.listdir(src.parent)
    except OSError:
        return False
    for name in names:
        if not (name.casefold().startswith(prefix) and name.casefold().endswith(".md")):
            continue
        try:
            with open(src.parent / name, "r", encoding="utf-8", errors="replace") as handle:
                if mark in handle.read(1500).split("\n"):
                    return True
        except OSError:
            continue
    return False


def _source_transcript(path: str) -> Optional[str]:
    """`path` when it is an Atlas transcript that is not itself a clean copy."""
    try:
        if os.path.getsize(path) > MAX_TRANSCRIPT_BYTES:
            return None
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            head = handle.read(1500)
    except OSError:
        return None
    if not _is_transcript(head) or _head_value(head, "cleaned_from"):
        return None
    return path


def prepare_clean(args: dict, *, tier_of: Optional[Callable] = None,
                  allowed: Optional[Callable] = None,
                  framework: Optional[dict] = None):
    """(plan, card) for a clean copy of ONE transcript, or of every transcript
    directly inside one folder that has no clean copy yet. Writes nothing."""
    if not enabled(framework):
        raise ValueError(OFF_MESSAGE)
    tier = (tier_of or _tier)(CLEAN_ACTION)
    if tier != "ask":
        raise ValueError(NOT_ASKED.format(tier=tier).replace("save a transcript",
                                                              "save a clean copy"))
    raw = args.get("path")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("say which transcript to clean up - its full path, or its folder")
    check = allowed or _allowed
    try:
        got = check(raw.strip())
    except Exception as exc:                                # noqa: BLE001
        raise ValueError(f"the folder list could not be read ({type(exc).__name__}), "
                         f"so nothing was opened")
    if not got:
        raise ValueError("that is not inside a folder on your list, so it was not opened")
    real = str(got[0])
    if os.path.isdir(real):
        folder, sources, had = real, [], 0
        try:
            names = sorted(os.listdir(folder), key=lambda n: (n.casefold(), n))
        except OSError as exc:
            raise ValueError(f"that folder could not be read ({type(exc).__name__})")
        for name in names:
            if not name.casefold().endswith(".md"):
                continue
            path = os.path.join(folder, name)
            inner = check(path) if os.path.isfile(path) else None
            if not inner or os.path.dirname(str(inner[0])) != folder:
                continue
            if _source_transcript(str(inner[0])) is None:
                continue
            if _has_clean_copy(str(inner[0])):
                had += 1
                continue
            sources.append(str(inner[0]))
        if not sources:
            raise ValueError("there are no transcripts to clean up directly inside that "
                             "folder" + (f" ({had} already have a clean copy)" if had else ""))
        sources = sources[:MAX_BATCH]
    else:
        if Path(real).suffix.lower() != ".md":
            raise ValueError("that is not a transcript file (they end in .md)")
        if not os.path.isfile(real):
            raise ValueError("that transcript is not there any more")
        if _source_transcript(real) is None:
            raise ValueError("that file is not a transcript Atlas made (or it is already a "
                             "clean copy), so I will not clean it")
        folder, sources, had = os.path.dirname(real), [real], 0
    if not os.access(folder, os.W_OK):
        raise ValueError(f"I cannot write in {folder}, so I could not save the clean copy")
    items, taken, words = [], [], 0
    for source in sources:
        try:
            text, _data = _read_transcript(source)
            output = _clean_path(source, taken=taken)
        except (ValueError, Refused, OSError):
            continue
        taken.append(output)
        _clean, removed, _dropped = clean_text(text, os.path.basename(source))
        words += removed
        items.append({"transcript": source, "output": output})
    if not items:
        raise ValueError("none of those transcripts could be read, so nothing was planned")
    plan = {"folder": folder, "items": items, "action": CLEAN_ACTION}
    shown = [os.path.basename(i["output"]) for i in items[:CARD_NAMES]]
    card = "\n".join(
        [f"Make a clean copy of {len(items)} transcript(s) on this PC.",
         f"Folder: {folder}",
         "New file(s): " + ", ".join(shown)
         + (f", and {len(items) - len(shown)} more" if len(items) > len(shown) else ""),
         f"About {words} word(s) would come out: um, uh, hmm and the same word said three "
         f"or more times in a row. Nothing is added or reworded."]
        + ([f"Skipped {had} that already have a clean copy."] if had else [])
        + ["The original transcripts stay exactly as they are, beside the clean copies. "
           "Nothing is sent off this PC."])
    return plan, card


def run_clean(plan: dict) -> dict:
    """After the card: write each clean copy as a NEW file (O_EXCL)."""
    if not isinstance(plan, dict) or not isinstance(plan.get("items"), list) \
            or not plan["items"]:
        return {"ok": False, "error": "that clean-up was not worked out, so nothing was "
                                      "written."}
    made, failed, removed_total = [], [], 0
    for item in plan["items"][:MAX_BATCH]:
        source = str((item or {}).get("transcript") or "")
        output = str((item or {}).get("output") or "")
        try:
            text, _data = _read_transcript(source)
            clean, removed, _dropped = clean_text(text, os.path.basename(source))
            written = _write_clean(output, clean, source)
        except (ValueError, Refused, OSError) as exc:
            failed.append(f"{os.path.basename(source)} ({str(exc) or type(exc).__name__})")
            continue
        removed_total += removed
        made.append(os.path.basename(written))
    _audit("cleaned", {"made": len(made), "failed": len(failed)})
    if not made:
        return {"ok": False, "error": "no clean copy could be made: " + "; ".join(failed[:5])}
    shown = ", ".join(made[:10]) + (f" and {len(made) - 10} more" if len(made) > 10 else "")
    return {"ok": True, "made": made, "failed": failed, "words_removed": removed_total,
            "say": (f"Made {len(made)} clean cop{'y' if len(made) == 1 else 'ies'}: {shown}. "
                    f"{removed_total} word(s) came out. The original transcripts are "
                    f"unchanged beside them."
                    + (f" {len(failed)} could not be made: " + "; ".join(failed[:3]) + "."
                       if failed else ""))}


def _write_clean(path: str, text: str, source: str) -> str:
    _may(path, write=True)
    target, tried = path, [path]
    for _ in range(50):
        try:
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            target = _clean_path(source, taken=tried)
            tried.append(target)
            continue
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        return target
    raise Refused("a new file name could not be found for the clean copy")


# --------------------------------------------------------------------------
#   Step 5 - stories and a Word draft of the book
# --------------------------------------------------------------------------

BOOK_ACTION = "family_book_write"
BOOK_VERB = "make_book"
BOOK_TITLE = "Family book - first draft"
MAX_BOOK_PARAS = 40000
MAX_HEADING = 120
_GAP_LINE = re.compile(r"^\[(\d{2}:\d{2}:\d{2})\] \(not transcribed: .*\)$")


def _book_sources(folder: str, check: Callable) -> tuple:
    """([(recording name, transcript path, used the clean copy?)], skipped)
    for every Atlas transcript directly inside `folder`, one per recording:
    the clean copy when there is one, else the transcript itself."""
    by_recording, skipped = {}, 0
    try:
        names = sorted(os.listdir(folder), key=lambda n: (n.casefold(), n))
    except OSError as exc:
        raise ValueError(f"that folder could not be read ({type(exc).__name__})")
    for name in names:
        if not name.casefold().endswith(".md"):
            continue
        path = os.path.join(folder, name)
        got = check(path) if os.path.isfile(path) else None
        if not got or os.path.dirname(str(got[0])) != folder:
            continue
        real = str(got[0])
        try:
            if os.path.getsize(real) > MAX_TRANSCRIPT_BYTES:
                skipped += 1
                continue
            with open(real, "r", encoding="utf-8", errors="replace") as handle:
                head = handle.read(1500)
        except OSError:
            skipped += 1
            continue
        if not _is_transcript(head):
            continue
        recording = _head_value(head, "recording") or name
        clean = bool(_head_value(head, "cleaned_from"))
        have = by_recording.get(recording.casefold())
        if have is None or (clean and not have[2]):
            by_recording[recording.casefold()] = (recording, real, clean)
    rows = sorted(by_recording.values(), key=lambda r: (r[0].casefold(), r[0]))
    return rows[:MAX_BATCH], skipped + max(0, len(rows) - MAX_BATCH)


def _interviewer(text: str) -> str:
    """The owner's label in this transcript: "You", or the name given to it."""
    for line in text.split("\n")[1:30]:
        if line == "---":
            break
        if line.startswith("named_speakers: "):
            try:
                return str(dict(json.loads(line[len("named_speakers: "):])).get("You", "You"))
            except (ValueError, TypeError):
                return "You"
    return "You"


#: "Tell me about the farm." asks for a story as much as a question does, and it is how
#: good interviewers open one, so it starts a story too (2026-12-25).
_OPENER = re.compile(r"(?:(?:so|ok|okay|and|now|well|alright|please|can you|could you|will you|would you)[,\s]+)*"
                     r"(?:tell (?:me|us)|describe|talk (?:to (?:me|us) )?about|talk (?:me|us) through|"
                     r"walk (?:me|us) through|take (?:me|us) back)\b", re.I)


def _asks_for_a_story(words: str) -> bool:
    return words.endswith("?") or bool(_OPENER.match(words))


def _who_asks(text: str) -> str:
    """Who asks the questions in this transcript. The owner ("You", or their name) when
    they speak in it; otherwise - a cousin held the microphone - the ONE speaker who
    asks most often, at least twice. Counted, never guessed: with a tie it is nobody."""
    owner, asked, spoke = _interviewer(text), {}, set()
    for line in text.split("\n"):
        got = _LINE.match(line)
        if got:
            spoke.add(got.group(2))
            if _asks_for_a_story(got.group(3).strip()):
                asked[got.group(2)] = asked.get(got.group(2), 0) + 1
    if owner in spoke:
        return owner
    top = sorted(asked.items(), key=lambda kv: -kv[1])[:2]
    # Someone alone with the microphone asks questions out loud too; that is no interview.
    if len(spoke) > 1 and top and top[0][1] >= 2 and (len(top) == 1 or top[0][1] > top[1][1]):
        return top[0][0]
    return owner


def chapter_of(text: str, recording: str) -> list:
    """One chapter's paragraphs as (style, words) pairs, from one transcript.

    The stories: every question the interviewer asks (`_who_asks`: "You", or the name
    step 3 gave it, or whoever asks most when the owner is not in the recording), and
    every "tell me about ...", starts a new story, headed by it. Lines in a row from the
    same speaker join into one paragraph, opened by the speaker's name. The
    words are the transcript's own; nothing is reworded."""
    asker = _who_asks(text)
    out = [("Heading1", Path(recording).stem)]
    current_speaker, buffer = None, []

    def flush():
        nonlocal buffer, current_speaker
        if buffer:
            out.append(("Normal", f"{current_speaker}: " + " ".join(buffer)))
        buffer, current_speaker = [], None

    body = text.split("\n---\n", 1)[1] if "\n---\n" in text else text
    for line in body.split("\n"):
        if _GAP_LINE.match(line):
            flush()
            out.append(("Note", "(A part of the recording could not be transcribed here.)"))
            continue
        got = _LINE.match(line)
        if not got:
            continue
        speaker, words = got.group(2), got.group(3).strip()
        if not words:
            continue
        if speaker == asker and _asks_for_a_story(words):
            flush()
            out.append(("Heading2", words[:MAX_HEADING]))
            continue
        if speaker != current_speaker:
            flush()
            current_speaker = speaker
        buffer.append(words)
    flush()
    if len(out) == 1:
        out.append(("Note", "(No words were recognised in this recording.)"))
    return out


def _book_docx(title: str, intro: list, chapters: list) -> bytes:
    """A plain .docx: a title, a short note, the contents, then one chapter per
    recording starting on a new page. Standard library only (the zip writer
    is jarvis_office's)."""
    from xml.sax.saxutils import escape
    import jarvis_office as OFFICE
    bad = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")

    def p(text, style="Normal", page_break=False):
        text = bad.sub("", str(text))
        st = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style != "Normal" else ""
        brk = '<w:r><w:br w:type="page"/></w:r>' if page_break else ""
        return f'<w:p>{st}{brk}<w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'
    out = [p(title, "Title")] + [p(t) for t in intro]
    out.append(p("Contents", "Heading2"))
    out += [p(f"{n}. {ch[0][1]}") for n, ch in enumerate(chapters, 1)]
    for n, chapter in enumerate(chapters, 1):
        for i, (style, words) in enumerate(chapter):
            if i == 0:
                out.append(p(f"Chapter {n}: {words}", "Heading1", page_break=True))
            else:
                out.append(p(words, style))
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           f'<w:body>{"".join(out)}</w:body></w:document>')
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
              '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/>'
              '<w:pPr><w:spacing w:after="160"/></w:pPr><w:rPr><w:sz w:val="24"/></w:rPr></w:style>'
              '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:rPr><w:b/><w:sz w:val="52"/></w:rPr></w:style>'
              '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:rPr><w:b/><w:sz w:val="36"/></w:rPr></w:style>'
              '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:rPr><w:b/><w:i/><w:sz w:val="28"/></w:rPr></w:style>'
              '<w:style w:type="paragraph" w:styleId="Note"><w:name w:val="Note"/><w:basedOn w:val="Normal"/><w:rPr><w:i/><w:color w:val="666666"/></w:rPr></w:style>'
              '</w:styles>')
    parts = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/_rels/document.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
        "word/document.xml": doc,
        "word/styles.xml": styles,
    }
    return OFFICE._zip(parts)


def _book_title(words) -> str:
    title = re.sub(r"\s+", " ", str(words or "")).strip().strip('"')
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title)
    title = re.sub(r"\s+", " ", title)[:80].strip(" .")
    return title or BOOK_TITLE


def _book_path(folder: str, title: str, taken=()) -> str:
    used = {str(t).casefold() for t in taken}
    for number in range(1, 1000):
        name = title + (".docx" if number == 1 else f" ({number}).docx")
        candidate = os.path.join(folder, name)
        if not os.path.exists(candidate) and candidate.casefold() not in used:
            return candidate
    raise Refused("there are too many books with that name already")


def prepare_book(args: dict, *, tier_of: Optional[Callable] = None,
                 allowed: Optional[Callable] = None,
                 framework: Optional[dict] = None):
    """(plan, card) for ONE new Word draft built from the transcripts directly
    inside one folder. Writes nothing."""
    if not enabled(framework):
        raise ValueError(OFF_MESSAGE)
    tier = (tier_of or _tier)(BOOK_ACTION)
    if tier != "ask":
        raise ValueError(NOT_ASKED.format(tier=tier).replace("save a transcript",
                                                              "make the book"))
    raw = args.get("path")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("say which folder holds the transcripts - its full path")
    check = allowed or _allowed
    try:
        got = check(raw.strip())
    except Exception as exc:                                # noqa: BLE001
        raise ValueError(f"the folder list could not be read ({type(exc).__name__}), "
                         f"so nothing was opened")
    if not got:
        raise ValueError("that folder is not inside a folder on your list, so it was not "
                         "opened")
    folder = str(got[0])
    if not os.path.isdir(folder):
        raise ValueError("name the folder that holds the transcripts, not one file")
    if not os.access(folder, os.W_OK):
        raise ValueError(f"I cannot write in {folder}, so I could not save the book there")
    sources, skipped = _book_sources(folder, check)
    if not sources:
        raise ValueError("there are no transcripts Atlas made directly inside that folder; "
                         "make the transcripts first")
    title = _book_title(args.get("words") or args.get("title"))
    output = _book_path(folder, title)
    clean = sum(1 for _r, _p, c in sources if c)
    plan = {"folder": folder, "title": title, "output": output, "action": BOOK_ACTION,
            "sources": [{"recording": r, "transcript": p} for r, p, _c in sources]}
    shown = [Path(r).stem for r, _p, _c in sources[:CARD_NAMES]]
    card = "\n".join(
        [f"Make ONE new Word draft of a book on this PC: {os.path.basename(output)}",
         f"Folder: {folder}",
         f"{len(sources)} chapter(s), one per recording: " + ", ".join(shown)
         + (f", and {len(sources) - len(shown)} more" if len(sources) > len(shown) else ""),
         (f"{clean} chapter(s) use the clean copy (without um and uh); the others use the "
          f"transcript as it is." if clean else
          "The transcripts are used as they are (no clean copies were found).")]
        + ([f"{skipped} file(s) were left out (too big or unreadable)."] if skipped else [])
        + ["Each question that was asked starts a new story, headed by the question; the "
           "answers are the transcript's own words. Nothing is reworded or written by a "
           "model.",
           "The transcripts are not changed, no existing file is overwritten, and nothing "
           "is sent off this PC."])
    return plan, card


def run_book(plan: dict) -> dict:
    """After the card: read each transcript again and write the book as ONE
    new .docx (O_EXCL)."""
    if not isinstance(plan, dict) or not plan.get("output") or not plan.get("sources"):
        return {"ok": False, "error": "that book was not worked out, so nothing was written."}
    chapters, missing, paras, stories = [], [], 0, 0
    for item in plan["sources"][:MAX_BATCH]:
        path = str((item or {}).get("transcript") or "")
        try:
            text, _data = _read_transcript(path)
        except (ValueError, OSError):
            missing.append(os.path.basename(path))
            continue
        chapter = chapter_of(text, str(item.get("recording") or path))
        paras += len(chapter)
        if paras > MAX_BOOK_PARAS:
            missing.append(os.path.basename(path) + " (the book was too long)")
            break
        stories += sum(1 for style, _w in chapter if style == "Heading2")
        chapters.append(chapter)
    if not chapters:
        return {"ok": False, "error": "none of the transcripts could be read, so no book was "
                                      "made."}
    title = str(plan.get("title") or BOOK_TITLE)
    intro = [f"A first draft made by Atlas on this PC from {len(chapters)} recording(s), "
             f"{_now()[:10]}.",
             "The words are as they were spoken and transcribed by a speech model, which "
             "makes mistakes; check names and dates against the recordings. Each question "
             "starts a new story. Edit freely - this file is yours."]
    data = _book_docx(title, intro, chapters)
    try:
        _may(str(plan["output"]), write=True)
    except Refused as exc:
        return {"ok": False, "error": str(exc)}
    target, tried = str(plan["output"]), [str(plan["output"])]
    folder = os.path.dirname(target)
    for _ in range(50):
        try:
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            target = _book_path(folder, title, taken=tried)
            tried.append(target)
            continue
        except OSError as exc:
            return {"ok": False, "error": f"the book could not be saved ({type(exc).__name__})."}
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        break
    else:
        return {"ok": False, "error": "a new file name could not be found for the book."}
    _audit("book", {"chapters": len(chapters), "stories": stories})
    return {"ok": True, "book": target, "chapters": len(chapters), "stories": stories,
            "say": (f"Made {os.path.basename(target)} in {os.path.basename(folder) or folder}: "
                    f"{len(chapters)} chapter(s) and {stories} stor{'y' if stories == 1 else 'ies'} "
                    f"(one per question asked). Open it in Word to edit."
                    + (f" Left out: {', '.join(missing[:5])}." if missing else ""))}


STARTUP_DELAY_SECONDS = 60.0


def install(handler_cls, *, origin_ok=None, token_ok=None, read_body=None) -> str:
    """Called once by the plug-in loader when Atlas starts (the ready plug-in
    `transcripts` names this module). It adds NO route and wraps nothing: it
    only picks the transcript list back up, a minute after start so the start
    itself is not slowed, so recordings that were waiting or half-done when
    Atlas stopped carry on by themselves. Never raises."""
    if _WORKER.get("installed"):
        return "transcripts     carry on with waiting recordings (already on)"
    _WORKER["installed"] = True

    def _later():
        try:
            _resume_once()
        except Exception:                                   # noqa: BLE001
            pass
    try:
        timer = threading.Timer(STARTUP_DELAY_SECONDS, _later)
        timer.daemon = True
        timer.start()
    except Exception:                                       # noqa: BLE001
        pass
    return "transcripts     carry on with waiting recordings after a restart"


__all__ = ["ACTION", "TOOL_VERB", "STATUS_VERB", "prepare", "run", "status", "batches",
           "NAMES_ACTION", "NAMES_VERB", "parse_names", "apply_names", "prepare_names",
           "run_names", "CLEAN_ACTION", "CLEAN_VERB", "clean_text", "clean_line_words",
           "prepare_clean", "run_clean", "BOOK_ACTION", "BOOK_VERB", "chapter_of",
           "prepare_book", "run_book",
           "already_transcribed", "install",
           "work_queue", "transcribe_job", "decode_to_wav", "render", "transcript_path",
           "write_new", "resume", "enabled", "Refused"]

