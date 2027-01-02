"""jarvis_welcome.py - the welcome flow for a new PC: ask to scan, scan, ask,
build presets as jobs, download, test each job with its own tests, and check
the results.

THE OWNER'S PICKS (2026-12-26, all five answered in the atlas channel):

  1. "One welcome flow" - one guided path the first time Atlas opens, which
     can be run again later.
  2. "Presets as jobs" - each preset is a JOB (Everyday, Coding, Documents,
     Pictures, Medical, Quick, Uncensored), filled with the best model that
     fits THIS PC, and saved in a settings file (`job-presets.json`), not in
     code. The owner's own hand-tuned presets (jarvis_presets.PRESETS) are not
     touched: a PC that never runs this flow has no job presets at all.
  3. "Every Windows card" - NVIDIA, AMD and Intel cards are all read (the
     registry names every maker's card; jarvis_hardware.detect). AMD and Intel
     are marked UNTESTED in plain words, because no AMD or Intel card has ever
     run Atlas. A PC with no graphics card still gets a plan (small models on
     the processor, said to be slow).
  4. "Atlas should ask to scan the PCs hardware, run a scan, the ask the user
     what they want around this choice" - so nothing is read before the scan
     question is answered yes, and the download choice (everyday model only,
     everything chosen, or a disk limit) is asked AFTER the scan, with all three
     offered.
  5. "Ask after the scan. But I want to make sure the right benchmarks are
     being run for an intended preset. Like the coding benchmarking should be
     very coding specific." - how much testing (quick, everything, speed only)
     is asked after the scan, and every job is tested with ITS OWN tests
     (jarvis_model_test.JOBS; Coding runs the real coding pack,
     jarvis_bench.CODING_REAL_TASKS, first).

     And: "if there are huge deviations from what the expected results of
     benchmarking should be (atlas needs to first ask to search the web for
     expected results based on the hardware and model chosen) can atlas
     explain what it found and help diagnose and fix the problem (if the user
     approves this)". So `check()` reads the measured numbers and offers ONE
     web lookup; `lookup()` raises the existing `search_the_web` card with the
     exact words, which hold ONLY the model's and the card's names; the answer
     is compared with the measurement; `diagnose()` explains what the numbers
     point to; and `fix()` changes a job preset only on the owner's confirm.

"Changeable later in settings and by telling Atlas": `settings()` (the route
and the chat door in jarvis_quick) changes the download choice, the testing
choice and whether a big difference offers a web lookup.

WHAT THIS MODULE NEVER DOES. It downloads nothing without the existing
`download_model` card (jarvis_models.install), tests nothing without the
existing `model_test_run` card (jarvis_model_test), searches nothing without
the existing `search_the_web` card, and switches a model only on the owner's
own click in an app (jarvis_presets.switch_model_for_the_owner - the same
uncarded road a preset click takes) or through the carded chat road. Nothing
is approved by itself, and there is no "approve all": each download, each
test and the lookup is its own card. It writes two files of its own beside the
other settings, `welcome.json` (where the flow is, and the answers) and
`job-presets.json` (the presets as jobs). No chat, no files, no memory.

Every memory figure in CATALOGUE is either MEASURED on the owner's PC
(`measured: True`, the same numbers jarvis_model_recommender quotes) or an
ESTIMATE from the download size, and a row says which. The test after the
download is what turns an estimate into a measurement on THIS PC.

Routes are wired by `jarvis_setup.install()` - the ONE call setup.patch
already makes - so this feature adds no patch. Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import statistics
import string
import threading
import time
from pathlib import Path
from typing import Callable, Optional

PATH = "/api/welcome"
VERBS = ("scan", "answers", "accept", "download", "test", "check", "lookup",
         "diagnose", "fix", "apply-job", "settings", "restart", "dismiss")
ROUTES_POST = tuple(f"{PATH}/{v}" for v in VERBS)
STATE_NAME = "welcome.json"
JOBS_NAME = "job-presets.json"
VERSION = 1

#: The empty space llama.cpp keeps on every card - the owner's decision 1
#: (2026-09-24, jarvis_profiles.GAP_GIB's figure).
GAP_GIB = 0.75
#: What the Windows desktop takes on the card that drives a monitor. An
#: ESTIMATE; jarvis_profiles measures it once the Hardware screen runs.
DESKTOP_GIB = 0.5
#: Leave this much of the PC's memory for Windows and other programs when a
#: model runs on the processor.
CPU_RESERVE_GIB = 6.0
#: Above this, a processor-only model is too slow to be any use.
CPU_MAX_GIB = 10.0
#: An Intel card this small is the processor's own graphics, which shares the
#: PC's memory: it is listed, never planned for.
INTEGRATED_GIB = 4.5
#: Keep this much disk free after every download: the one number every download
#: is held to (jarvis_storage.MIN_FREE_AFTER_DOWNLOAD, 25 GiB), so the plan never
#: suggests a model the download would then refuse. In the 1e9 GB used here.
DISK_RESERVE_GB = 25 * 1024 ** 3 / 1e9

#: A measured speed this far from what others measured counts as a big
#: difference: under 60% or over 180% of the expected number.
LOW_RATIO = 0.6
HIGH_RATIO = 1.8
#: More than this share of the model in the PC's ordinary memory is a spill
#: worth explaining.
SPILL_PERCENT = 10

# --------------------------------------------------------------------------
#   The questions, asked in this order. The apps show every option's words.
# --------------------------------------------------------------------------

SCAN_QUESTION = {
    "id": "scan", "title": "May Atlas look at this PC's hardware?",
    "help": ("Atlas reads the graphics cards and their memory, the PC's memory, "
             "the processor and the free disk space, so it can suggest models "
             "that fit. Nothing is sent anywhere and nothing is changed."),
    "multi": False,
    "options": (
        {"id": "yes", "label": "Yes, scan this PC",
         "detail": "Takes a few seconds. You choose what to download afterwards."},
        {"id": "not_now", "label": "Not now",
         "detail": "Nothing is read. You can start it later from Settings or by "
                   "telling Atlas \"run the welcome setup\"."},
    ),
}

USES_QUESTION = {
    "id": "uses", "title": "What will you use Atlas for?",
    "help": ("Each answer becomes a preset for that job, filled with the best "
             "model this PC can run. Pick as many as you like."),
    "multi": True,
    "options": (
        {"id": "everyday", "label": "Everyday questions and writing",
         "detail": "Your main model. Every setup gets this one."},
        {"id": "coding", "label": "Coding",
         "detail": "A model picked for code, tested on real coding tasks."},
        {"id": "documents", "label": "Long documents and notes",
         "detail": "A model that keeps long text in mind."},
        {"id": "pictures", "label": "Pictures and screens",
         "detail": "A model that can read images and screenshots."},
        {"id": "medical", "label": "Medical reading",
         "detail": "A medical model, only on PCs with a lot of graphics memory."},
        {"id": "quick", "label": "Quick, short answers",
         "detail": "The smallest model, for speed."},
        {"id": "uncensored", "label": "Uncensored answers",
         "detail": "Needs the uncensored opt-in switched on in Settings first; "
                   "never your everyday model."},
    ),
}

PRIORITY_QUESTION = {
    "id": "priority", "title": "What matters most to you?",
    "help": "This decides between a bigger model and a faster one.",
    "multi": False,
    "options": (
        {"id": "balanced", "label": "A balance of both (recommended)",
         "detail": "The biggest model that fits on ONE card, so answers stay quick."},
        {"id": "quality", "label": "The best answers",
         "detail": "The biggest model this PC can hold, even across several "
                   "cards, even if answers are slower."},
        {"id": "speed", "label": "The fastest answers",
         "detail": "Smaller models. Answers come quickly but are less sharp."},
    ),
}

DOWNLOAD_QUESTION = {
    "id": "download", "title": "What should Atlas download now?",
    "help": ("Models are large. Each download still asks you on its own "
             "approval card before anything comes in."),
    "multi": False,
    "options": (
        {"id": "everyday_only", "label": "The everyday model only (recommended)",
         "detail": "The shortest wait. The others download the first time you "
                   "use that job, after you approve."},
        {"id": "everything", "label": "Everything I chose",
         "detail": "All the models for the jobs you picked, one after another."},
        {"id": "disk_limit", "label": "Up to a disk limit",
         "detail": "You say how many GB to use, and Atlas fills it with the "
                   "jobs you picked, in order."},
    ),
}

TESTING_QUESTION = {
    "id": "testing", "title": "How much should Atlas test each model?",
    "help": ("Every job is tested with its own tests: Coding gets real coding "
             "tasks, Pictures reads an image, Medical takes a medical quiz. "
             "Each test run asks you on its own approval card first."),
    "multi": False,
    "options": (
        {"id": "quick", "label": "A quick check (recommended)",
         "detail": "A speed test plus the one test that matters most for that "
                   "job. A few minutes per model."},
        {"id": "everything", "label": "Everything",
         "detail": "Speed at several chat lengths and every test for the job. "
                   "Most thorough, but slow on a weaker PC."},
        {"id": "speed_only", "label": "Speed only",
         "detail": "Fastest. It does not check how good the answers are."},
    ),
}

#: Keeping the model loaded (2026-12-26, the owner: "the default about
#: unloading or loading an ai model should be to keep it loaded since vram usage
#: on gpus don't wear it down much or use much energy. Atlas needs to find all
#: of the user's preferences around this first"). Asked here, before anything
#: changes; "keep loaded" is the default. The storage-and-speed work owns the
#: idle-unloading setting itself; this answer is what it reads
#: (/mnt/project-files/atlas/setup-storage-handshake.md).
LOADED_QUESTION = {
    "id": "keep_loaded", "title": "Should Atlas keep its model loaded between questions?",
    "help": ("A loaded model answers at once. Keeping it on the graphics card "
             "does not wear the card out and uses little power, but other "
             "programs, such as games, then have less graphics memory."),
    "multi": False,
    "options": (
        {"id": "keep", "label": "Keep it loaded (recommended)",
         "detail": "Answers start at once. The model only unloads when you "
                   "switch presets or Atlas stops."},
        {"id": "unload_idle", "label": "Unload it after a while unused",
         "detail": "Frees the graphics memory for other programs; the next "
                   "answer waits while the model loads again."},
        {"id": "unload_for_games", "label": "Unload it only when a game or big program needs the card",
         "detail": "Stays loaded the rest of the time."},
    ),
}

AFTER_SCAN = (USES_QUESTION, PRIORITY_QUESTION, LOADED_QUESTION, DOWNLOAD_QUESTION,
              TESTING_QUESTION)
KEEP_LOADED = tuple(o["id"] for o in LOADED_QUESTION["options"])
JOB_IDS = tuple(o["id"] for o in USES_QUESTION["options"])
PRIORITIES = tuple(o["id"] for o in PRIORITY_QUESTION["options"])
DOWNLOADS = tuple(o["id"] for o in DOWNLOAD_QUESTION["options"])
TESTINGS = tuple(o["id"] for o in TESTING_QUESTION["options"])
LOOKUPS = ("ask", "never")

JOB_TITLES = {o["id"]: o["label"] for o in USES_QUESTION["options"]}
JOB_TITLES["everyday"] = "Everyday"
JOB_TITLES["documents"] = "Long documents"
JOB_TITLES["pictures"] = "Pictures and screens"
JOB_TITLES["medical"] = "Medical"
JOB_TITLES["quick"] = "Quick answers"
JOB_TITLES["uncensored"] = "Uncensored"

#: Which jarvis_model_test job (and so which tests) each welcome job gets.
TEST_JOB = {"everyday": "general", "coding": "coding", "documents": "tasks",
            "pictures": "pictures", "medical": "medical", "quick": "general",
            "uncensored": "general_uncensored"}

# --------------------------------------------------------------------------
#   The models each job may use, best first. `need_gib` is the memory at
#   `context` tokens; `measured` says whether that figure was measured (on the
#   owner's PC) or estimated from the download size.
# --------------------------------------------------------------------------

def _m(model, label, need, ctx, download, measured, *, moe=False, note=""):
    return {"model": model, "label": label, "need_gib": float(need),
            "context": int(ctx), "download_gb": float(download),
            "measured": bool(measured), "moe": bool(moe), "note": note}


CATALOGUE = {
    "everyday": (
        _m("gemma4:26b-a4b-it-qat", "Gemma 4 26B", 15.5, 32768, 15.0, True, moe=True,
           note="15.50 GiB at 32,768 tokens, measured across three cards"),
        _m("qwen3.5:9b", "Qwen3.5 9B", 9.3, 196608, 6.5, True,
           note="9.18 GiB at 196,608 tokens on one 12 GB card"),
        _m("gemma4:12b-it-qat", "Gemma 4 12B", 7.2, 16384, 8.0, True,
           note="7.15 GiB at 16,384 tokens on one card"),
        _m("qwen3:8b", "Qwen3 8B", 6.0, 16384, 5.0, True,
           note="5.85-5.97 GiB at 16,384 tokens on one card"),
        _m("qwen3.5:4b", "Qwen3.5 4B", 3.2, 16384, 3.0, True,
           note="3.20 GiB at 16,384 tokens on one card"),
    ),
    "coding": (
        _m("qwen3-coder:30b", "Qwen3 Coder 30B", 20.5, 32768, 18.6, False, moe=True),
        _m("qwen2.5-coder:14b", "Qwen2.5 Coder 14B", 10.8, 16384, 9.0, False),
        _m("qwen2.5-coder:7b", "Qwen2.5 Coder 7B", 6.0, 16384, 4.7, False),
        _m("qwen3.5:4b", "Qwen3.5 4B", 3.2, 16384, 3.0, True,
           note="3.20 GiB at 16,384 tokens on one card"),
    ),
    "documents": (
        _m("qwen3.5:9b", "Qwen3.5 9B", 9.3, 196608, 6.5, True,
           note="9.18 GiB at 196,608 tokens on one 12 GB card"),
        _m("qwen3.5:4b", "Qwen3.5 4B", 3.2, 16384, 3.0, True,
           note="3.20 GiB at 16,384 tokens on one card"),
    ),
    "pictures": (
        _m("gemma4:12b-it-qat", "Gemma 4 12B", 7.2, 16384, 8.0, True,
           note="7.15 GiB at 16,384 tokens on one card"),
        _m("qwen3-vl:8b-thinking", "Qwen3-VL 8B", 6.2, 16384, 6.1, True,
           note="6.14 GiB at 16,384 tokens on one card"),
        _m("minicpm-v4.6", "MiniCPM-V 4.6", 1.4, 16384, 1.1, True,
           note="1.33 GiB at 16,384 tokens"),
    ),
    "medical": (
        _m("medgemma:27b", "MedGemma 27B", 18.0, 32768, 17.0, False),
    ),
    "quick": (
        _m("qwen3.5:4b", "Qwen3.5 4B", 3.2, 16384, 3.0, True,
           note="3.20 GiB at 16,384 tokens on one card"),
    ),
    "uncensored": (
        _m("hf.co/mradermacher/Huihui-Qwen3.5-9B-abliterated-GGUF:Q4_K_M",
           "Huihui Qwen3.5 9B (uncensored)", 7.3, 32768, 5.7, True,
           note="7.30 GiB at 32,768 tokens"),
    ),
}

# --------------------------------------------------------------------------
#   Files
# --------------------------------------------------------------------------

_LOCK = threading.RLock()
_WORK = {"downloads": None, "tests": None}


def _config_dir() -> Path:
    try:
        import jarvis_framework as fw  # type: ignore
        return Path(fw.CONFIG_DIR)
    except Exception:
        pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def state_path() -> Path:
    return _config_dir() / STATE_NAME


def jobs_path() -> Path:
    return _config_dir() / JOBS_NAME


def _read(p: Path) -> dict:
    try:
        got = json.loads(p.read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except Exception:
        return {}


def _write(p: Path, data: dict) -> bool:
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, p)
        return True
    except Exception:
        return False


def _state() -> dict:
    s = _read(state_path())
    s.setdefault("version", VERSION)
    s.setdefault("settings", {})
    s["settings"].setdefault("download", "everyday_only")
    s["settings"].setdefault("limit_gb", None)
    s["settings"].setdefault("testing", "quick")
    s["settings"].setdefault("lookup", "ask")
    s["settings"].setdefault("keep_loaded", "keep")
    return s


def _save(s: dict) -> bool:
    s["updated_at"] = int(time.time())
    return _write(state_path(), s)


def job_presets() -> dict:
    """The saved presets as jobs: {"version", "jobs": [row], "saved_at"}, or
    {"jobs": []} on a PC that never finished the welcome flow."""
    got = _read(jobs_path())
    jobs = got.get("jobs") if isinstance(got.get("jobs"), list) else []
    return {"version": got.get("version", VERSION),
            "jobs": [j for j in jobs if isinstance(j, dict) and j.get("job") in JOB_IDS],
            "saved_at": got.get("saved_at")}


def job_preset(job: str) -> Optional[dict]:
    return next((j for j in job_presets()["jobs"] if j.get("job") == job), None)


def _save_jobs(jobs: list) -> bool:
    return _write(jobs_path(), {"version": VERSION, "jobs": jobs,
                                "saved_at": int(time.time())})


# --------------------------------------------------------------------------
#   The scan: every Windows graphics card, the memory, the processor, the disk
# --------------------------------------------------------------------------

def _detect_cards() -> list:
    try:
        import jarvis_hardware
        got = jarvis_hardware.detect(fresh=True)
    except Exception:
        return []
    return list((got or {}).get("cards") or []) if isinstance(got, dict) else []


def _ram_gib() -> Optional[float]:
    try:
        import jarvis_model_recommender as R
        return R.ram_gib()
    except Exception:
        return None


def _cpu_words() -> str:
    try:
        import jarvis_model_recommender as R
        return R._cpu_words()
    except Exception:
        n = os.cpu_count()
        return f"{n} logical processors" if n else "processor not reported"


def _models_folder() -> Path:
    raw = os.environ.get("OLLAMA_MODELS")
    if raw:
        return Path(os.path.expanduser(raw))
    return Path(os.path.expanduser("~")) / ".ollama" / "models"


def _disks() -> list:
    """Free space on each drive (Windows: every lettered drive; elsewhere the
    drive of the home folder), and which one holds Ollama's models."""
    roots = []
    if os.name == "nt":
        for letter in string.ascii_uppercase:
            root = f"{letter}:\\"
            if os.path.exists(root):
                roots.append(root)
    else:
        roots.append(os.path.expanduser("~"))
    folder = _models_folder()
    out = []
    for root in roots:
        try:
            du = shutil.disk_usage(root)
        except Exception:
            continue
        holds = str(folder).upper().startswith(str(root).upper()[:2]) if os.name == "nt" else True
        out.append({"drive": root, "free_gb": round(du.free / 1e9, 1),
                    "total_gb": round(du.total / 1e9, 1), "models_here": bool(holds)})
    return out


VENDOR_WORDS = {
    "nvidia": "",
    "amd": ("Atlas has not been tested on an AMD card. Ollama can use recent "
            "Radeon cards (through ROCm or Vulkan); the speed check after the "
            "download shows whether it really does."),
    "intel": ("Atlas has not been tested on an Intel card. Ollama can use Intel "
              "Arc cards through Vulkan; the speed check after the download "
              "shows whether it really does."),
    "other": ("Atlas does not know this kind of card, so it is not planned for."),
}


def _card_row(c: dict) -> dict:
    name = str(c.get("name") or "a graphics card")
    vendor = str(c.get("vendor") or "other").lower()
    try:
        total = round(float(c.get("total_gib") or 0), 1)
    except (TypeError, ValueError):
        total = 0.0
    integrated = vendor == "intel" and total < INTEGRATED_GIB and "ARC" not in name.upper()
    usable = total > 0 and vendor in ("nvidia", "amd", "intel") and not integrated
    room = max(0.0, total - GAP_GIB - (DESKTOP_GIB if c.get("monitor") else 0.0))
    why = ""
    if integrated:
        why = ("this is the processor's own graphics, which shares the PC's "
               "memory, so models are not planned on it")
    elif total <= 0:
        why = "its memory size could not be read"
    elif vendor not in ("nvidia", "amd", "intel"):
        why = VENDOR_WORDS["other"]
    return {"name": name, "vendor": vendor, "total_gib": total,
            "monitor": c.get("monitor"), "usable": usable,
            "room_gib": round(room, 2) if usable else 0.0,
            "tested": vendor == "nvidia", "untested_words": VENDOR_WORDS.get(vendor, ""),
            "route": str(c.get("route") or ""), "why_not": why}


def summarise(cards: list, ram: Optional[float], cpu: str, disks: list) -> dict:
    """The scan's numbers and its one plain sentence. Pure: tests hand in
    their own cards."""
    rows = [_card_row(c) for c in cards or () if isinstance(c, dict)]
    usable = [r for r in rows if r["usable"]]
    largest = max((r["room_gib"] for r in usable), default=0.0)
    # Ollama splits one model across several cards of the SAME maker; a mixed
    # set (an NVIDIA and an AMD card) is planned one card at a time.
    by_vendor: dict = {}
    for r in usable:
        by_vendor.setdefault(r["vendor"], []).append(r)
    pool = max((sum(r["room_gib"] for r in group) for group in by_vendor.values()
                if len(group) >= 2), default=0.0)
    cpu_room = 0.0
    if ram:
        cpu_room = round(min(CPU_MAX_GIB, max(0.0, float(ram) - CPU_RESERVE_GIB)), 1)
    models_disk = next((d for d in disks if d.get("models_here")), None)
    if usable:
        cards_bit = ", ".join(f"{r['name']} ({r['total_gib']:g} GB)" for r in usable)
        head = f"{len(usable)} graphics card{'s' if len(usable) != 1 else ''}: {cards_bit}"
    else:
        head = "no graphics card Atlas can use, so models run on the processor (slowly)"
    ram_bit = f", {ram:g} GB of memory" if ram else ""
    disk_bit = (f", {models_disk['free_gb']:g} GB free on {models_disk['drive']} where "
                "models are kept" if models_disk else "")
    untested = sorted({r["vendor"] for r in usable if not r["tested"]})
    return {"cards": rows, "usable_count": len(usable),
            "largest_room_gib": round(largest, 2), "pool_room_gib": round(pool, 2),
            "cpu_room_gib": cpu_room, "ram_gib": ram, "cpu": cpu, "disks": disks,
            "models_free_gb": models_disk["free_gb"] if models_disk else None,
            "untested_vendors": untested,
            "words": f"This PC has {head}{ram_bit}{disk_bit}."}


def scan(*, detect: Optional[Callable[[], list]] = None,
         ram: Optional[Callable[[], Optional[float]]] = None,
         disks: Optional[Callable[[], list]] = None) -> dict:
    """Read the hardware. Read-only: it changes nothing and sends nothing."""
    cards = (detect or _detect_cards)()
    got = summarise(cards, (ram or _ram_gib)(), _cpu_words(), (disks or _disks)())
    got["at"] = int(time.time())
    return got


# --------------------------------------------------------------------------
#   The plan: presets as jobs, filled from what fits
# --------------------------------------------------------------------------

def fit_of(row: dict, hw: dict) -> str:
    """"one_card", "pooled", "processor" or "too_big" for this PC."""
    need = float(row.get("need_gib") or 0)
    if hw.get("usable_count"):
        if need <= float(hw.get("largest_room_gib") or 0):
            return "one_card"
        if need <= float(hw.get("pool_room_gib") or 0):
            return "pooled"
        return "too_big"
    if need <= float(hw.get("cpu_room_gib") or 0):
        return "processor"
    return "too_big"


FIT_WORDS = {
    "one_card": "fits on one graphics card",
    "pooled": "fits only across several cards, so answers are slower",
    "processor": "runs on the processor, so answers are slow",
    "too_big": "too big for this PC",
}


def pick_for_job(job: str, hw: dict, priority: str = "balanced") -> dict:
    """The model one job gets on this PC, with the reason in words."""
    rows = [dict(r, fit=fit_of(r, hw)) for r in CATALOGUE.get(job, ())]
    fitting = [r for r in rows if r["fit"] != "too_big"]
    chosen = None
    if fitting:
        if priority == "speed":
            chosen = fitting[-1]
        elif priority == "quality":
            chosen = fitting[0]
        else:                   # balanced: the biggest that fits on ONE card
            one = [r for r in fitting if r["fit"] in ("one_card", "processor")]
            chosen = (one or fitting)[0]
    if chosen is None:
        if job in ("medical", "coding", "documents", "uncensored", "pictures"):
            return {"job": job, "title": JOB_TITLES[job], "model": "", "fit": "too_big",
                    "words": (f"No {JOB_TITLES[job].lower()} model in Atlas's list fits "
                              "this PC, so this job uses your everyday model.")}
        return {"job": job, "title": JOB_TITLES[job], "model": "", "fit": "too_big",
                "words": "Nothing in Atlas's list fits this PC."}
    how = ("measured on another PC" if chosen["measured"]
           else "estimated from its size; the test after downloading measures it")
    words = (f"{chosen['label']} ({chosen['need_gib']:g} GB at "
             f"{chosen['context']:,} tokens, {how}) {FIT_WORDS[chosen['fit']]}.")
    if job == "uncensored":
        words += " It needs the uncensored opt-in switched on in Settings first."
    return {"job": job, "title": JOB_TITLES[job], "model": chosen["model"],
            "label": chosen["label"], "context": chosen["context"],
            "need_gib": chosen["need_gib"], "download_gb": chosen["download_gb"],
            "fit": chosen["fit"], "measured_elsewhere": chosen["measured"],
            "provenance": "estimated", "measured": None, "words": words}


def build_plan(hw: dict, answers: dict) -> dict:
    """The presets as jobs and the downloads, from the scan and the answers.
    Pure: nothing is written."""
    uses = [u for u in (answers.get("uses") or []) if u in JOB_IDS]
    if "everyday" not in uses:
        uses = ["everyday"] + uses
    priority = answers.get("priority") if answers.get("priority") in PRIORITIES else "balanced"
    jobs = [pick_for_job(u, hw, priority) for u in uses]
    everyday = next((j for j in jobs if j["job"] == "everyday"), {})
    for j in jobs:
        if not j.get("model") and everyday.get("model"):
            j.update(model=everyday["model"], label=everyday.get("label"),
                     context=everyday.get("context"), fit=everyday.get("fit"),
                     need_gib=everyday.get("need_gib"), download_gb=0.0,
                     shares="everyday", provenance="estimated", measured=None)
    return {"jobs": jobs, "priority": priority,
            "downloads": download_list(jobs, answers, hw),
            "untested_vendors": list(hw.get("untested_vendors") or [])}


def download_list(jobs: list, answers: dict, hw: dict) -> dict:
    """Which models to download now, by the download answer, and why."""
    mode = answers.get("download") if answers.get("download") in DOWNLOADS else "everyday_only"
    seen, models = set(), []
    for j in jobs:
        m = j.get("model")
        if m and m not in seen:
            seen.add(m)
            models.append({"model": m, "label": j.get("label") or m,
                           "download_gb": float(j.get("download_gb") or 0),
                           "jobs": [x["job"] for x in jobs if x.get("model") == m]})
    free = hw.get("models_free_gb")
    room = None if free is None else max(0.0, float(free) - DISK_RESERVE_GB)
    limit = None
    if mode == "disk_limit":
        try:
            limit = float(answers.get("limit_gb"))
        except (TypeError, ValueError):
            limit = None
        if limit is not None and limit <= 0:
            limit = None
    budget = room
    if limit is not None:
        budget = limit if room is None else min(limit, room)
    if mode == "everyday_only":
        wanted = models[:1]
    else:
        wanted = list(models)
    now, later, used = [], [], 0.0
    for row in wanted:
        if budget is not None and used + row["download_gb"] > budget:
            later.append(row)
            continue
        used += row["download_gb"]
        now.append(row)
    later += [r for r in models if r not in now and r not in later]
    if mode == "disk_limit" and limit is None:
        words = "No disk limit was given, so Atlas uses the free space it found."
    elif mode == "everyday_only":
        words = ("Only the everyday model downloads now. The others download the "
                 "first time you use that job, after you approve.")
    else:
        words = "These download one after another; each asks you on its own card."
    if room is not None and any(r["download_gb"] > room for r in wanted):
        words += (f" Some models do not fit the {room:g} GB Atlas can use on that "
                  "drive while keeping 25 GB free.")
    return {"mode": mode, "limit_gb": limit, "now": now, "later": later,
            "now_gb": round(used, 1), "words": words}


# --------------------------------------------------------------------------
#   The flow
# --------------------------------------------------------------------------

def view() -> dict:
    """What both apps show: where the flow is, the next question, the plan."""
    s = _state()
    jobs = job_presets()
    step = s.get("step") or "offer"
    if step == "offer":
        questions = [SCAN_QUESTION]
    elif step == "ask":
        questions = list(AFTER_SCAN)
    else:
        questions = []
    return {
        "step": step,
        "offer": (not s.get("done_at") and not s.get("dismissed_at")
                  and not jobs["jobs"]),
        "questions": questions,
        "scan": s.get("scan"),
        "answers": s.get("answers") or {},
        "plan": s.get("plan"),
        "settings": s["settings"],
        "jobs": jobs["jobs"],
        "downloads": s.get("downloads") or {},
        "tests": s.get("tests") or {},
        "check": s.get("check"),
        "done_at": s.get("done_at"),
    }


def start_scan(allow) -> tuple:
    """The answer to "May Atlas look at this PC's hardware?"."""
    if allow is not True:
        with _LOCK:
            s = _state()
            s["step"] = "offer"
            _save(s)
        return 200, {"ok": True, "scanned": False,
                     "words": "Nothing was read. Start it again any time."}
    got = scan()
    with _LOCK:
        s = _state()
        s.update(scan=got, step="ask", scan_allowed_at=int(time.time()))
        if not _save(s):
            return 503, {"ok": False, "error": "the scan could not be saved"}
    return 200, {"ok": True, "scanned": True, "scan": got,
                 "questions": list(AFTER_SCAN), "words": got["words"]}


def _clean_answers(body: dict, s: dict) -> dict:
    old = s.get("answers") or {}
    uses = body.get("uses", old.get("uses"))
    uses = [u for u in uses if u in JOB_IDS] if isinstance(uses, list) else ["everyday"]
    out = {"uses": uses or ["everyday"],
           "priority": body.get("priority") if body.get("priority") in PRIORITIES
           else old.get("priority", "balanced"),
           "download": body.get("download") if body.get("download") in DOWNLOADS
           else old.get("download", s["settings"]["download"]),
           "testing": body.get("testing") if body.get("testing") in TESTINGS
           else old.get("testing", s["settings"]["testing"]),
           "keep_loaded": body.get("keep_loaded") if body.get("keep_loaded") in KEEP_LOADED
           else old.get("keep_loaded", s["settings"]["keep_loaded"])}
    limit = body.get("limit_gb", old.get("limit_gb"))
    try:
        out["limit_gb"] = float(limit) if limit not in (None, "") else None
    except (TypeError, ValueError):
        out["limit_gb"] = None
    return out


def answer(body) -> tuple:
    """The answers after the scan. Builds the plan; writes no preset yet."""
    body = body if isinstance(body, dict) else {}
    with _LOCK:
        s = _state()
        if not s.get("scan"):
            return 409, {"ok": False, "error": "scan this PC first",
                         "question": SCAN_QUESTION}
        answers = _clean_answers(body, s)
        plan = build_plan(s["scan"], answers)
        s.update(answers=answers, plan=plan, step="review")
        s["settings"].update(download=answers["download"], testing=answers["testing"],
                             limit_gb=answers.get("limit_gb"),
                             keep_loaded=answers["keep_loaded"])
        _save(s)
    return 200, {"ok": True, "plan": plan,
                 "words": "Here is what Atlas would set up. Nothing is saved until "
                          "you accept it."}


def accept(body) -> tuple:
    """Save the plan's jobs as the PC's presets (all, or the ones named)."""
    body = body if isinstance(body, dict) else {}
    if body.get("confirm") is not True:
        return 400, {"ok": False, "error": "confirm: true is required"}
    with _LOCK:
        s = _state()
        plan = s.get("plan") or {}
        jobs = [dict(j) for j in plan.get("jobs") or [] if j.get("model")]
        wanted = body.get("jobs")
        if isinstance(wanted, list) and wanted:
            jobs = [j for j in jobs if j["job"] in wanted or j["job"] == "everyday"]
        if not jobs:
            return 409, {"ok": False, "error": "there is no plan with a model in it"}
        old = {j.get("job"): j for j in job_presets()["jobs"]}
        for j in jobs:
            prev = old.get(j["job"])
            if prev and prev.get("model") == j["model"] and prev.get("measured"):
                j["measured"], j["provenance"] = prev["measured"], prev.get("provenance")
            j["chosen_at"] = int(time.time())
        if not _save_jobs(jobs):
            return 503, {"ok": False, "error": "the presets could not be saved"}
        s["step"] = "download"
        _save(s)
    return 200, {"ok": True, "jobs": jobs, "downloads": plan.get("downloads"),
                 "words": f"Saved {len(jobs)} job preset{'s' if len(jobs) != 1 else ''}."}


# --- downloads: one at a time, each through the existing download card -----

def _installed(ref: str) -> bool:
    try:
        import jarvis_models as M
        return bool(M.is_installed(ref))
    except Exception:
        return False


def _install(ref: str) -> dict:
    import jarvis_models as M
    try:
        import jarvis_download_retry
        jarvis_download_retry.arm()     # room is checked before each card
    except Exception:
        pass
    return M.install(ref)


def start_downloads(body, *, install: Optional[Callable[[str], dict]] = None,
                    installed: Optional[Callable[[str], bool]] = None,
                    spawn: bool = True) -> tuple:
    """Download the plan's "now" models (or the ones named), one after another.
    Each raises the existing `download_model` card; nothing comes in before
    its yes."""
    body = body if isinstance(body, dict) else {}
    if body.get("confirm") is not True:
        return 400, {"ok": False, "error": "confirm: true is required"}
    s = _state()
    named = [str(m) for m in body.get("models") or [] if str(m).strip()]
    if named:
        refs = named
    else:
        refs = [r["model"] for r in ((s.get("plan") or {}).get("downloads") or {}).get("now") or []]
    if not refs:
        return 409, {"ok": False, "error": "there is nothing to download"}
    with _LOCK:
        if _WORK["downloads"] and _WORK["downloads"].is_alive():
            return 409, {"ok": False, "error": "downloads are already running"}
    inst = install or _install
    have = installed or _installed

    def work():
        for ref in refs:
            _set_download(ref, "already installed" if have(ref) else "waiting for your approval")
            if have(ref):
                continue
            try:
                got = inst(ref) or {}
            except Exception as exc:
                got = {"ok": False, "reason": type(exc).__name__}
            _set_download(ref, "downloaded" if got.get("ok") else
                          "not downloaded: " + str(got.get("reason") or got.get("error")
                                                   or "it was refused"))

    if spawn:
        t = threading.Thread(target=work, daemon=True)
        with _LOCK:
            _WORK["downloads"] = t
        t.start()
    else:
        work()
    return 200, {"ok": True, "models": refs,
                 "words": ("Each model asks you on its own approval card before it "
                           "downloads. Nothing comes in before you approve.")}


def _set_download(ref: str, status: str) -> None:
    with _LOCK:
        s = _state()
        s.setdefault("downloads", {})[ref] = {"status": status, "at": int(time.time())}
        _save(s)


# --- tests: each job with its own tests ----------------------------------

def tests_for(job: str, depth: str) -> list:
    """The tests one job's model gets at one depth (jarvis_model_test names)."""
    try:
        import jarvis_model_test as T
        own = list(T.JOBS[TEST_JOB.get(job, "general")][1])
    except Exception:
        own = []
    if depth == "speed_only":
        return ["speed"]
    if depth == "everything":
        extra = ["honesty"] if job in ("everyday", "uncensored") else []
        return ["speed"] + own + [t for t in extra if t not in own]
    return ["speed"] + own[:1]


def test_plans(jobs: list, depth: str) -> list:
    """One plan per model, with only the tests its jobs need, so a vision model
    is never judged on code and a coding model is judged on coding."""
    plans, by_model = [], {}
    for j in jobs:
        if j.get("model"):
            by_model.setdefault(j["model"], []).append(j["job"])
    try:
        import jarvis_model_test as T
    except Exception:
        T = None
    for model, its_jobs in by_model.items():
        tests = []
        for job in its_jobs:
            for t in tests_for(job, depth):
                if t not in tests:
                    tests.append(t)
        tj = []
        for job in its_jobs:
            if TEST_JOB.get(job) not in tj:
                tj.append(TEST_JOB.get(job))
        passes = 1 if depth != "everything" else None
        if T is not None:
            plan = T.make_plan([model], tests=tests, jobs=tj, passes=passes,
                               high=16384 if depth == "quick" else None,
                               guess="Picked by the welcome setup for: "
                                     + ", ".join(JOB_TITLES[x].lower() for x in its_jobs) + ".")
        else:
            plan = {"models": [model], "tests": tests, "jobs": tj}
        plan["welcome_jobs"] = its_jobs
        plans.append(plan)
    return plans


def _nvidia_here(s: dict) -> bool:
    return any(c.get("usable") and c.get("vendor") == "nvidia"
               for c in ((s.get("scan") or {}).get("cards") or []))


def start_tests(body, *, starter: Optional[Callable] = None,
                live: Optional[Callable] = None, spawn: bool = True) -> tuple:
    """Test each job's model with its own tests, one model at a time. Each
    model's run raises the existing `model_test_run` card first."""
    body = body if isinstance(body, dict) else {}
    if body.get("confirm") is not True:
        return 400, {"ok": False, "error": "confirm: true is required"}
    s = _state()
    depth = body.get("testing") if body.get("testing") in TESTINGS else s["settings"]["testing"]
    jobs = job_presets()["jobs"]
    named = body.get("jobs")
    if isinstance(named, list) and named:
        jobs = [j for j in jobs if j.get("job") in named]
    plans = test_plans(jobs, depth)
    if not plans:
        return 409, {"ok": False, "error": "there is no job preset to test"}
    with _LOCK:
        if _WORK["tests"] and _WORK["tests"].is_alive():
            return 409, {"ok": False, "error": "a welcome test is already running"}
    use_throwaway = _nvidia_here(s)

    def work():
        for plan in plans:
            model = plan["models"][0]
            _set_test(model, "waiting for your approval", plan)
            try:
                if use_throwaway:
                    said = (starter or _start_throwaway_test)(plan)
                else:
                    said = (live or live_test)(plan)
            except Exception as exc:
                said = f"Not run: the test stopped ({type(exc).__name__})."
            _set_test(model, str(said or "")[:600], plan, done=True)

    if spawn:
        t = threading.Thread(target=work, daemon=True)
        with _LOCK:
            _WORK["tests"] = t
        t.start()
    else:
        work()
    return 200, {"ok": True, "testing": depth,
                 "plans": [{"model": p["models"][0], "tests": p["tests"],
                            "jobs": p.get("welcome_jobs")} for p in plans],
                 "words": ("Each model is tested with the tests its jobs need, and "
                           "each run asks you on its own approval card first. "
                           + ("" if use_throwaway else
                              "This PC has no NVIDIA card, so the tests run on the "
                              "Ollama Atlas already uses; this way of testing has "
                              "not been tried on AMD or Intel cards yet."))}


def _start_throwaway_test(plan: dict) -> str:
    """The NVIDIA road: jarvis_model_test's own card and throwaway server,
    run in place so the next model waits for this one."""
    import jarvis_model_test as T
    T.chat_start(plan, spawn=False)
    return T.chat_progress() if hasattr(T, "chat_progress") else ""


def live_test(plan: dict, *, gate=None, url: str = "", post=None, get=None,
              show=None) -> str:
    """The road for a PC with no NVIDIA card: the same card first, then each
    test on the Ollama Atlas already uses (no throwaway server, which needs
    nvidia-smi to pin a card). Scores go into the same store, marked with the
    run id."""
    import jarvis_bench as B
    import jarvis_model_test as T
    verdict = T._ask_card(plan, gate)
    if not verdict["allowed"]:
        return "Not run: the approval card was not approved."
    if not url:
        try:
            import jarvis_models as M
            url = M.OLLAMA
        except Exception:
            url = "http://127.0.0.1:11434"
    model = plan["models"][0]
    identity = B.model_identity(url, model, get=get, show=show)
    run_id = f"welcome-{int(time.time())}"
    lines = []
    for test in plan["tests"]:
        if test == "speed":
            result = B.run_one_suite("speed", url, model, 16384, identity=identity,
                                     post=post, get=get)
            suite = "speed"
        elif test in T.TESTS and test not in ("quiz", "tools", "recall", "own", "honesty"):
            suite = T.TESTS[test][0]
            result = B.run_one_suite(suite, url, model, 16384, identity=identity, post=post,
                                     get=get)
        else:
            lines.append(f"{T.TESTS.get(test, (test, test))[1]}: not run on this PC yet.")
            continue
        T.store_score(model, suite, 16384, result, run_id=run_id, identity=identity,
                      choice={"indexes": []})
        lines.append(str(result.get("words") or result.get("why") or suite))
    return " ".join(lines)


def _set_test(model: str, status: str, plan: dict, done: bool = False) -> None:
    with _LOCK:
        s = _state()
        s.setdefault("tests", {})[model] = {
            "status": status, "tests": plan.get("tests"),
            "jobs": plan.get("welcome_jobs"), "done": bool(done), "at": int(time.time())}
        _save(s)


# --- checking the results against what others measured -------------------

def _scores(store=None) -> dict:
    try:
        import jarvis_bench as B
        return B.latest_scorecards(store=store)
    except Exception:
        return {}


def _bare(name: str) -> str:
    n = str(name or "").strip().lower()
    return n[:-7] if n.endswith(":latest") else n


def measured_rows(jobs: list, scores: dict) -> list:
    """For each job preset: the measured speed and the job's own test score."""
    out = []
    for j in jobs:
        model = j.get("model") or ""
        speed = scores.get((_bare(model), "speed")) or {}
        tests = {suite: row for (m, suite), row in scores.items()
                 if m == _bare(model) and suite != "speed"}
        out.append({"job": j.get("job"), "model": model,
                    "decode_tps": speed.get("decode_tps"),
                    "on_card_percent": speed.get("on_card_percent"),
                    "spill_bytes": speed.get("spill_bytes"),
                    "ctx": speed.get("ctx"),
                    "driver_version": speed.get("driver_version"),
                    "scores": {k: {"score_pct": v.get("score_pct"),
                                   "words": v.get("words")} for k, v in tests.items()},
                    "measured": bool(speed)})
    return out


def lookup_words(model: str, hw: dict) -> str:
    """The exact search words: ONLY the model's name and the card's (or the
    processor's) name. Nothing else of the owner's goes into them."""
    usable = [c for c in (hw.get("cards") or []) if c.get("usable")]
    if usable:
        best = max(usable, key=lambda c: c.get("total_gib") or 0)
        where = best.get("name") or "graphics card"
    else:
        where = (hw.get("cpu") or "CPU").split("(")[0].strip() or "CPU"
    bare = str(model).split("/")[-1]
    return f"{bare} {where} tokens per second ollama"[:200]


def check(*, store=None) -> tuple:
    """The measured numbers for each job preset, with any spill said plainly,
    and an offer to look up what others measured (asked first, never sent)."""
    s = _state()
    jobs = job_presets()["jobs"]
    rows = measured_rows(jobs, _scores(store))
    notes = []
    for r in rows:
        if not r["measured"]:
            notes.append(f"{r['model']} ({JOB_TITLES.get(r['job'], r['job'])}) has no "
                         "speed measurement yet.")
        elif (r.get("on_card_percent") is not None
              and 100 - int(r["on_card_percent"]) > SPILL_PERCENT):
            notes.append(f"{r['model']} had {100 - int(r['on_card_percent'])}% of itself in "
                         "the PC's ordinary memory, which slows it down.")
    hw = s.get("scan") or {}
    offers = []
    if s["settings"]["lookup"] == "ask":
        seen = set()
        for r in rows:
            if r["measured"] and r["model"] not in seen:
                seen.add(r["model"])
                offers.append({"model": r["model"], "words": lookup_words(r["model"], hw)})
    out = {"rows": rows, "notes": notes, "lookups": offers,
           "question": ("May Atlas search the web for what other people measured with "
                        "these models on this kind of hardware? Only the model's and "
                        "the card's names are sent, and the search card shows the exact "
                        "words first.") if offers else ""}
    with _LOCK:
        s = _state()
        s["check"] = dict(out, at=int(time.time()))
        _save(s)
    return 200, out


_TPS = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*(?:tokens?\s*(?:/|per)\s*s(?:ec(?:ond)?)?|tok/s|t/s|tps)\b",
                  re.I)


def expected_from(results: list) -> Optional[float]:
    """The middle of the speeds the search results quote, or None. Only
    numbers written next to "tokens per second" (or tok/s, t/s) count."""
    found = []
    for r in results or ():
        text = f"{r.get('title') or ''} {r.get('snippet') or ''}"
        for m in _TPS.finditer(text):
            v = float(m.group(1))
            if 1.0 <= v <= 500.0:
                found.append(v)
    return round(statistics.median(found), 1) if len(found) >= 2 else None


def compare(measured: Optional[float], expected: Optional[float]) -> dict:
    """"big_low", "big_high", "close" or "unknown", with the ratio."""
    if not measured or not expected:
        return {"verdict": "unknown", "ratio": None}
    ratio = round(float(measured) / float(expected), 2)
    if ratio < LOW_RATIO:
        return {"verdict": "big_low", "ratio": ratio}
    if ratio > HIGH_RATIO:
        return {"verdict": "big_high", "ratio": ratio}
    return {"verdict": "close", "ratio": ratio}


def _search_card(words: str, gate=None) -> bool:
    """The existing `search_the_web` card, showing the exact words."""
    prompt = (f"Search the web for: {words}\nOnly these words are sent. Atlas "
              "compares the speeds people report with what it measured here.")
    try:
        if gate is None:
            import jarvis_gate
            gate = lambda a, d, p: jarvis_gate.check(a, detail=d, prompt=p)  # noqa: E731
        v = gate("search_the_web", {"query": words}, prompt)
    except Exception:
        return False
    return (v.get("allowed") is True) if isinstance(v, dict) else getattr(v, "allowed", False) is True


def _search(words: str) -> list:
    import jarvis_search as WS
    out = WS.run(WS.plan(words), approved=True)
    return list(out.get("results") or []) if out.get("ok") else []


def lookup(body, *, gate=None, search: Optional[Callable[[str], list]] = None,
           store=None) -> tuple:
    """ONE web search per model, after its card; then the comparison."""
    body = body if isinstance(body, dict) else {}
    if body.get("confirm") is not True:
        return 400, {"ok": False, "error": "confirm: true is required"}
    s = _state()
    if s["settings"]["lookup"] != "ask":
        return 409, {"ok": False, "error": "looking up expected results is switched off"}
    jobs = job_presets()["jobs"]
    rows = {r["model"]: r for r in measured_rows(jobs, _scores(store)) if r["measured"]}
    model = str(body.get("model") or "")
    targets = [model] if model else list(rows)
    targets = [m for m in targets if m in rows]
    if not targets:
        return 409, {"ok": False, "error": "nothing measured to compare yet"}
    hw = s.get("scan") or {}
    found = []
    for m in targets:
        words = lookup_words(m, hw)
        if not _search_card(words, gate):
            found.append({"model": m, "words": words, "searched": False,
                          "verdict": "not_searched",
                          "said": "Not searched: the card was not approved."})
            continue
        try:
            results = (search or _search)(words)
        except Exception:
            results = []
        expected = expected_from(results)
        cmp = compare(rows[m].get("decode_tps"), expected)
        found.append({"model": m, "words": words, "searched": True,
                      "expected_tps": expected, "measured_tps": rows[m].get("decode_tps"),
                      "sources": [{"title": r.get("title"), "url": r.get("url")}
                                  for r in results[:3]],
                      **cmp, "said": _comparison_words(m, rows[m].get("decode_tps"),
                                                       expected, cmp)})
    with _LOCK:
        s = _state()
        s.setdefault("check", {})["lookups_found"] = found
        _save(s)
    big = [f for f in found if f.get("verdict") in ("big_low", "big_high")]
    return 200, {"ok": True, "found": found,
                 "offer_diagnose": bool(big),
                 "question": ("Should Atlas look into why these numbers are so "
                              "different? It only reads this PC; it changes "
                              "nothing without asking.") if big else ""}


def _comparison_words(model, measured, expected, cmp) -> str:
    if cmp["verdict"] == "unknown":
        return (f"The search did not give enough speeds for {model} to compare "
                "(Atlas needs at least two numbers written as tokens per second).")
    pct = int(round(cmp["ratio"] * 100))
    base = (f"{model} wrote {measured:g} tokens a second here; people online report "
            f"about {expected:g}, so this PC is at {pct}% of that.")
    if cmp["verdict"] == "big_low":
        return base + " That is much slower than expected."
    if cmp["verdict"] == "big_high":
        return (base + " That is much faster than expected, which usually means "
                "they used a slower card or a bigger version of the model.")
    return base + " That is about what to expect."


def _card_health() -> list:
    try:
        import jarvis_hardware as H
        out = []
        for row in H._read_health() or []:
            words = H.health_words(row)
            if words:
                out.append(words)
        return out
    except Exception:
        return []


def diagnose(body=None, *, store=None, health: Optional[Callable[[], list]] = None) -> tuple:
    """What the numbers point to, in plain words, with the fixes Atlas can make
    (each only on a confirm) and the ones only the owner can make. It reads;
    it changes nothing."""
    s = _state()
    jobs = {j["job"]: j for j in job_presets()["jobs"]}
    rows = measured_rows(list(jobs.values()), _scores(store))
    hw = s.get("scan") or {}
    findings = []
    for r in rows:
        job = r["job"]
        on = r.get("on_card_percent")
        if on is not None and 100 - int(on) > SPILL_PERCENT:
            findings.append({
                "job": job, "model": r["model"], "cause": "spill",
                "words": (f"{100 - int(on)}% of {r['model']} did not fit on the graphics "
                          "card and ran from the PC's ordinary memory, which is many times "
                          "slower."),
                "fixes": _fixes_for(job, jobs.get(job) or {}, hw)})
        if r["measured"] and not hw.get("usable_count"):
            findings.append({
                "job": job, "model": r["model"], "cause": "processor",
                "words": ("No graphics card is in use, so the model runs on the processor. "
                          "That is expected to be slow."),
                "fixes": _fixes_for(job, jobs.get(job) or {}, hw, smaller_only=True)})
    for v in hw.get("untested_vendors") or []:
        findings.append({
            "job": "", "model": "", "cause": "vendor",
            "words": (VENDOR_WORDS.get(v, "") + " If the speed is far below what others "
                      "report, Ollama may be running on the processor instead of the "
                      "card: Ollama's log (server.log in %LOCALAPPDATA%\\Ollama) names "
                      "the card it uses at start-up."),
            "fixes": [{"id": "vulkan", "kind": "owner",
                       "words": ("Turn on Ollama's Vulkan support, then restart Ollama "
                                 "and test again. Run this one line in PowerShell:"),
                       "command": "[Environment]::SetEnvironmentVariable('OLLAMA_VULKAN', '1', 'User')"}]})
    for words in (health or _card_health)():
        findings.append({"job": "", "model": "", "cause": "card_health", "words": words,
                         "fixes": [{"id": "cool_down", "kind": "owner",
                                    "words": "Check the card's cooling and power plan, "
                                             "then test again."}]})
    drivers = {r.get("driver_version") for r in rows if r.get("driver_version")}
    if drivers:
        findings.append({"job": "", "model": "", "cause": "driver",
                         "words": f"The NVIDIA driver is version {sorted(drivers)[0]}.",
                         "fixes": [{"id": "driver", "kind": "owner",
                                    "words": "If it is older than a year, updating it "
                                             "from nvidia.com can help; Atlas does not "
                                             "install drivers."}]})
    if not findings:
        findings.append({"job": "", "model": "", "cause": "none",
                         "words": ("Nothing in the measurements explains a difference: "
                                   "the models fitted on the card. Other programs using "
                                   "the card while the test ran can slow it; closing "
                                   "them and testing again is the next step."),
                         "fixes": [{"id": "retest", "kind": "atlas",
                                    "words": "Test again with other programs closed."}]})
    return 200, {"ok": True, "findings": findings,
                 "words": "Atlas only read this PC. Each fix below waits for your yes."}


def _fixes_for(job: str, preset: dict, hw: dict, *, smaller_only: bool = False) -> list:
    out = []
    ctx = int(preset.get("context") or 0)
    if ctx > 8192 and not smaller_only:
        out.append({"id": "lower_window", "kind": "atlas", "job": job,
                    "to": max(8192, ctx // 2),
                    "words": (f"Keep a shorter conversation in mind ({max(8192, ctx // 2):,} "
                              f"tokens instead of {ctx:,}), so more of the model fits.")})
    smaller = _next_smaller(job, preset.get("model") or "", hw)
    if smaller:
        out.append({"id": "smaller_model", "kind": "atlas", "job": job,
                    "to": smaller["model"],
                    "words": f"Use {smaller['label']} for this job instead (smaller and faster)."})
    return out


def _next_smaller(job: str, model: str, hw: dict) -> Optional[dict]:
    rows = list(CATALOGUE.get(job, ()))
    idx = next((i for i, r in enumerate(rows) if r["model"] == model), None)
    if idx is None:
        return None
    for r in rows[idx + 1:]:
        if fit_of(r, hw) != "too_big":
            return r
    return None


def fix(body) -> tuple:
    """Make ONE of the fixes Atlas can make, on the owner's confirm: a shorter
    window or a smaller model for one job preset. It only changes the job
    preset file; a new model still downloads through its own card."""
    body = body if isinstance(body, dict) else {}
    if body.get("confirm") is not True:
        return 400, {"ok": False, "error": "confirm: true is required"}
    job, kind = str(body.get("job") or ""), str(body.get("fix") or "")
    s = _state()
    with _LOCK:
        jobs = job_presets()["jobs"]
        row = next((j for j in jobs if j.get("job") == job), None)
        if row is None:
            return 404, {"ok": False, "error": "no job preset by that name"}
        if kind == "lower_window":
            ctx = int(row.get("context") or 0)
            if ctx <= 8192:
                return 409, {"ok": False, "error": "the window is already as short as it goes"}
            row.update(context=max(8192, ctx // 2), measured=None, provenance="estimated")
            words = f"{JOB_TITLES[job]} now keeps {row['context']:,} tokens in mind."
        elif kind == "smaller_model":
            smaller = _next_smaller(job, row.get("model") or "", s.get("scan") or {})
            if smaller is None:
                return 409, {"ok": False, "error": "there is no smaller model for this job"}
            row.update(model=smaller["model"], label=smaller["label"],
                       context=smaller["context"], need_gib=smaller["need_gib"],
                       download_gb=smaller["download_gb"], measured=None,
                       provenance="estimated")
            words = f"{JOB_TITLES[job]} now uses {smaller['label']}."
        else:
            return 400, {"ok": False, "error": "unknown fix"}
        row["changed_at"] = int(time.time())
        if not _save_jobs(jobs):
            return 503, {"ok": False, "error": "the presets could not be saved"}
    return 200, {"ok": True, "job": row,
                 "words": words + " Test it again to see the new numbers."
                 + ("" if _installed(row["model"]) else
                    " The model is not on this PC yet: download it first.")}


# --- using a job preset ----------------------------------------------------

def apply_job(body, *, switch: Optional[Callable[[str, str], dict]] = None,
              installed: Optional[Callable[[str], bool]] = None) -> tuple:
    """The owner's own click on a job preset in an app: the same uncarded,
    reversible switch a preset click uses. A missing model is offered for
    download (which asks on its own card), never fetched here."""
    body = body if isinstance(body, dict) else {}
    job = str(body.get("job") or "")
    row = job_preset(job)
    if row is None:
        return 404, {"ok": False, "error": "no job preset by that name"}
    model = row.get("model") or ""
    if not (installed or _installed)(model):
        return 409, {"ok": False, "needs_download": True, "model": model,
                     "words": (f"{row.get('label') or model} is not on this PC yet. "
                               "Download it first; the download asks you on its card.")}
    if switch is None:
        import jarvis_presets as P
        switch = lambda ref, why: P.switch_model_for_the_owner(ref, why=why)  # noqa: E731
    got = switch(model, f"the {JOB_TITLES.get(job, job)} job preset, picked in an app") or {}
    return (200 if got.get("ok") else 409), dict(got, job=job)


# --- settings and starting again ------------------------------------------

def change_settings(body) -> tuple:
    """Change the welcome choices later, from Settings or by telling Atlas."""
    body = body if isinstance(body, dict) else {}
    with _LOCK:
        s = _state()
        st = s["settings"]
        changed = []
        if body.get("download") in DOWNLOADS:
            st["download"] = body["download"]
            changed.append("download")
        if "limit_gb" in body:
            try:
                v = float(body["limit_gb"]) if body["limit_gb"] not in (None, "") else None
            except (TypeError, ValueError):
                return 400, {"ok": False, "error": "The space limit must be a number of gigabytes."}
            st["limit_gb"] = v if (v is None or v > 0) else None
            changed.append("limit_gb")
        if body.get("testing") in TESTINGS:
            st["testing"] = body["testing"]
            changed.append("testing")
        if body.get("lookup") in LOOKUPS:
            st["lookup"] = body["lookup"]
            changed.append("lookup")
        if body.get("keep_loaded") in KEEP_LOADED:
            st["keep_loaded"] = body["keep_loaded"]
            changed.append("keep_loaded")
        if not changed:
            return 400, {"ok": False, "error": "nothing to change"}
        if s.get("answers"):
            s["answers"].update({k: st[k] for k in ("download", "testing", "limit_gb",
                                                     "keep_loaded")})
            if s.get("scan") and s.get("plan"):
                s["plan"]["downloads"] = download_list(s["plan"]["jobs"], s["answers"], s["scan"])
        _save(s)
    return 200, {"ok": True, "settings": st, "changed": changed}


def restart() -> tuple:
    """Run the welcome flow again. The saved job presets stay until a new plan
    is accepted."""
    with _LOCK:
        s = _state()
        keep = s["settings"]
        _save({"version": VERSION, "settings": keep, "step": "offer"})
    return 200, {"ok": True, "question": SCAN_QUESTION}


def dismiss() -> tuple:
    with _LOCK:
        s = _state()
        s["dismissed_at"] = int(time.time())
        _save(s)
    return 200, {"ok": True}


def finish_if_done() -> None:
    with _LOCK:
        s = _state()
        if job_presets()["jobs"] and not s.get("done_at"):
            s["done_at"] = int(time.time())
            _save(s)


def keep_loaded_choice() -> str:
    """The owner's answer about keeping the model loaded: "keep" (the default),
    "unload_idle" or "unload_for_games". For the idle-unloading work to read."""
    return _state()["settings"]["keep_loaded"]


# --------------------------------------------------------------------------
#   Words for the chat door (jarvis_quick)
# --------------------------------------------------------------------------

def chat_words() -> str:
    """Where the welcome setup stands, in a few sentences."""
    v = view()
    if v["jobs"]:
        parts = [f"{JOB_TITLES.get(j['job'], j['job'])}: {j.get('label') or j.get('model')}"
                 for j in v["jobs"]]
        return ("Your presets as jobs: " + "; ".join(parts) + ". Say \"run the welcome "
                "setup\" to start it again, or \"set setup testing to everything\" to change "
                "how much each model is tested.")
    if v["step"] == "offer":
        return ("The welcome setup has not run yet. " + SCAN_QUESTION["title"] + " "
                + SCAN_QUESTION["help"] + " Say \"scan my hardware\" to start.")
    return "The welcome setup is part way through: open it in Settings to carry on."


def chat_scan() -> str:
    """The owner asked in chat ("scan my hardware") - that is the yes to scan."""
    code, out = start_scan(True)
    if code != 200:
        return "The scan could not be saved."
    return (out["words"] + " Next, open the welcome setup in Settings to choose what you "
            "will use Atlas for, what to download and how much to test.")


def chat_settings(**changes) -> str:
    code, out = change_settings(changes)
    if code != 200:
        return "Nothing changed: " + str(out.get("error"))
    st = out["settings"]
    return (f"Done. Downloads: {_label(DOWNLOAD_QUESTION, st['download'])}"
            + (f" ({st['limit_gb']:g} GB)" if st.get("limit_gb") else "")
            + f". Testing: {_label(TESTING_QUESTION, st['testing'])}. "
            f"Looking up expected results: {'asks first' if st['lookup'] == 'ask' else 'off'}. "
            f"Model between questions: {_label(LOADED_QUESTION, st['keep_loaded'])}.")


def _label(q: dict, oid: str) -> str:
    return next((o["label"] for o in q["options"] if o["id"] == oid), oid)


# --------------------------------------------------------------------------
#   Routes (wired by jarvis_setup.install)
# --------------------------------------------------------------------------

def handle_post(path: str, body, *, local: bool) -> tuple:
    verb = path[len(PATH) + 1:]
    if verb == "scan":
        return start_scan(body.get("allow") if isinstance(body, dict) else None)
    if verb == "answers":
        return answer(body)
    if verb == "accept":
        got = accept(body)
        finish_if_done()
        return got
    if verb == "download":
        return start_downloads(body)
    if verb == "test":
        return start_tests(body)
    if verb == "check":
        return check()
    if verb == "lookup":
        return lookup(body)
    if verb == "diagnose":
        return diagnose(body)
    if verb == "fix":
        return fix(body)
    if verb == "apply-job":
        return apply_job(body)
    if verb == "settings":
        return change_settings(body)
    if verb == "restart":
        return restart()
    if verb == "dismiss":
        return dismiss()
    return 404, {"error": "The welcome setup has no step by that name. Nothing changed."}


def install(Handler, *, origin_ok, token_ok, read_body):
    """Wire GET /api/welcome and the POST verbs onto the HUD's Handler. Origin
    and token are checked FIRST, like every other route."""
    get0 = getattr(Handler, "do_GET", None)
    post0 = getattr(Handler, "do_POST", None)
    if getattr(post0, "_jarvis_welcome", False):
        return "  welcome    Welcome setup (already on)"

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        split = str(getattr(self, "path", "") or "").split("?", 1)[0].rstrip("/")
        if split != PATH:
            if get0 is None:
                return self._send(404, {"error": "This PC has no page at that address."})
            return get0(self)
        if not _allowed(self):
            return None
        try:
            return self._send(200, view())
        except Exception as exc:
            return self._send(503, {"available": False, "error": type(exc).__name__})

    def do_POST(self):
        split = str(getattr(self, "path", "") or "").split("?", 1)[0].rstrip("/")
        if split not in ROUTES_POST:
            if post0 is None:
                return self._send(404, {"error": "This PC has no page at that address."})
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception as exc:
            return self._send(400, {"ok": False, "error": type(exc).__name__})
        try:
            code, out = handle_post(split, body, local=True)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_POST._jarvis_welcome = True  # type: ignore[attr-defined]
    Handler.do_GET = do_GET
    Handler.do_POST = do_POST
    return "  welcome    Welcome setup: scan, presets as jobs, downloads, tests"


def _reset_for_tests() -> None:
    with _LOCK:
        _WORK.update(downloads=None, tests=None)
