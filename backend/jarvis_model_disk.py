"""jarvis_model_disk.py - how much disk each local model uses, and removing one.

Two things, both about the models Ollama keeps on this PC:

  LOOK    Every installed model: its size on disk, when it was last seen in the
          card's memory, which presets use it, and the free space on the drive
          that holds the model store. Read-only.

  REMOVE  Delete a model through Ollama's own delete API, behind ONE approval
          card (`remove_model`, tier "ask") that names every model, the space it
          frees, the presets that lose their model, and that it cannot be undone
          except by downloading it again. Nothing is ever removed without that
          card, and the module refuses any tier but "ask".

A model that "move to the fast drive" moved leaves only links in Ollama's store,
and Ollama deletes only those. So its real files are deleted here as well, under
the same card, and nothing but them (`_moved_files`, `_clear_moved`).

A model that is loaded right now, or that chat is using, or that the chosen
preset uses, is refused before any card exists, and checked again after the
card is approved, because the world can change while a card waits.

Everything here stays on this PC: it talks only to the loopback Ollama address
jarvis_models already resolves, and reads files in Ollama's own model store.

Routes (`install()` is chained from jarvis_model_recommendations.install, so no
patch is needed):

    GET  /api/models/disk
    POST /api/models/remove   {"refs": ["qwen3:8b", ...]}   (or {"ref": "..."})
"""
from __future__ import annotations

import hashlib
import importlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

ACTION = "remove_model"

PATH_DISK = "/api/models/disk"
PATH_REMOVE = "/api/models/remove"

#: The most models ONE card may name. A longer list is a refusal, not a cut.
MAX_AT_ONCE = 10

GB = 1024 ** 3

_LOCK = threading.RLock()
#: The one removal waiting for its card, and the last one that finished.
_PENDING: dict = {}
_LAST: dict = {}


@dataclass
class Deps:
    """What a suite replaces. None means the real thing."""
    tags: Optional[Callable[[], Optional[list]]] = None
    loaded: Optional[Callable[[], Optional[list]]] = None
    delete: Optional[Callable[[str], bool]] = None
    gate: Optional[Callable[..., Any]] = None
    store: Optional[Callable[[], Optional[Path]]] = None
    current: Optional[Callable[[], str]] = None
    chosen: Optional[Callable[[], str]] = None
    previous: Optional[Callable[[], str]] = None
    seen_path: Optional[Path] = None
    clock: Callable[[], float] = time.time
    drives: Optional[Callable[[], list]] = None
    free: Optional[Callable[[Any], int]] = None
    can_link: Optional[Callable[..., bool]] = None
    preflight: Optional[Callable[[str], dict]] = None


# --------------------------------------------------------------------------
#   Names
# --------------------------------------------------------------------------

def full_name(ref: Any) -> str:
    """"qwen3" means "qwen3:latest" - the form /api/tags reports."""
    text = str(ref or "").strip()
    if not text:
        return ""
    last = text.rsplit("/", 1)[-1]
    return text if ":" in last else f"{text}:latest"


def gb_words(byte_count) -> str:
    n = float(byte_count or 0)
    if n >= GB:
        return f"{n / GB:.1f} GB"
    return f"{n / (1024 ** 2):.0f} MB"


# --------------------------------------------------------------------------
#   Reading Ollama
# --------------------------------------------------------------------------

def _url() -> str:
    import jarvis_models
    return str(jarvis_models.ollama_url_on_this_pc() or "http://127.0.0.1:11434").rstrip("/")


def _get_json(url: str, timeout: float = 4.0) -> Optional[dict]:
    try:
        import jarvis_local_http
        opener = jarvis_local_http.urlopen
    except Exception:                                       # noqa: BLE001
        opener = urllib.request.urlopen
    try:
        with opener(url, timeout=timeout) as r:
            doc = json.loads(r.read().decode("utf-8", "replace"))
        return doc if isinstance(doc, dict) else None
    except Exception:                                       # noqa: BLE001
        return None


def _real_tags() -> Optional[list]:
    doc = _get_json(_url() + "/api/tags", timeout=8.0)
    if doc is None:
        return None
    return [m for m in doc.get("models", []) if isinstance(m, dict) and m.get("name")]


def _lane_urls() -> list:
    """The everyday address plus every preset lane's port. Loopback only."""
    urls = [_url()]
    try:
        import jarvis_presets
        for info in jarvis_presets.LANES.values():
            port = int(info.get("port") or 0)
            if port:
                urls.append(f"http://127.0.0.1:{port}")
    except Exception:                                       # noqa: BLE001
        pass
    return list(dict.fromkeys(urls))


def _real_loaded() -> Optional[list]:
    """Names in memory on any lane, or None when the everyday Ollama cannot say.

    A preset lane that is not running answers nothing, which is normal; the
    everyday one not answering means this PC cannot tell, and removing then
    would be a guess."""
    names: list = []
    for i, url in enumerate(_lane_urls()):
        doc = _get_json(url + "/api/ps", timeout=2.5)
        if doc is None:
            if i == 0:
                return None
            continue
        names += [str(m.get("name") or m.get("model") or "")
                  for m in doc.get("models", []) if isinstance(m, dict)]
    return sorted({n for n in names if n})


def _real_delete(name: str) -> bool:
    body = json.dumps({"model": name}).encode("utf-8")
    req = urllib.request.Request(
        _url() + "/api/delete", data=body, method="DELETE",
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return 200 <= r.status < 300


# --------------------------------------------------------------------------
#   The model store: where it is, and what a removal frees
# --------------------------------------------------------------------------

def _user_env(name: str) -> str:
    """A Windows user or machine environment variable this process did not get."""
    try:
        import winreg
    except Exception:                                       # noqa: BLE001
        return ""
    for root, key in ((winreg.HKEY_CURRENT_USER, "Environment"),
                      (winreg.HKEY_LOCAL_MACHINE,
                       r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")):
        try:
            with winreg.OpenKey(root, key) as k:
                value = str(winreg.QueryValueEx(k, name)[0] or "").strip()
            if value:
                return value
        except OSError:
            continue
    return ""


def store_path() -> Path:
    """Where Ollama keeps (or will keep) its models, whether or not it exists yet."""
    raw = os.environ.get("OLLAMA_MODELS", "").strip() or _user_env("OLLAMA_MODELS")
    return Path(raw) if raw else Path.home() / ".ollama" / "models"


def _real_store() -> Optional[Path]:
    """Ollama's model folder, or None when there is none to be found."""
    path = store_path()
    return path if path.is_dir() else None


def _manifest_name(parts: tuple) -> str:
    """("registry.ollama.ai","library","qwen3","8b") -> "qwen3:8b"."""
    if len(parts) < 3:
        return ""
    host, rest, tag = parts[0], list(parts[1:-1]), parts[-1]
    if host == "registry.ollama.ai":
        if rest[:1] == ["library"]:
            rest = rest[1:]
    else:
        rest = [host] + rest
    return f"{'/'.join(rest)}:{tag}" if rest else ""


def manifests(store: Path) -> Optional[dict]:
    """name -> {blob digest: size}. None if any manifest cannot be read, because
    a shared layer missed would overstate what a removal frees."""
    root = store / "manifests"
    if not root.is_dir():
        return None
    out: dict = {}
    try:
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            name = _manifest_name(path.relative_to(root).parts)
            if not name:
                continue
            doc = json.loads(path.read_text("utf-8"))
            blobs = {}
            for row in [doc.get("config")] + list(doc.get("layers") or []):
                if isinstance(row, dict) and row.get("digest"):
                    blobs[str(row["digest"])] = int(row.get("size") or 0)
            out[name] = blobs
    except Exception:                                       # noqa: BLE001
        return None
    return out


def freed_bytes(names: list, sizes: dict, store: Optional[Path]) -> tuple:
    """(bytes, exact). Layers another model still uses are not freed. When the
    store cannot be read the answer is the models' own sizes, marked not exact."""
    found = manifests(store) if store else None
    wanted = {full_name(n).lower() for n in names}
    if found:
        lower = {k.lower(): v for k, v in found.items()}
        if wanted <= set(lower):
            going: dict = {}
            staying: set = set()
            for name, blobs in lower.items():
                if name in wanted:
                    going.update(blobs)
                else:
                    staying.update(blobs)
            return sum(s for d, s in going.items() if d not in staying), True
    return sum(int(sizes.get(n) or 0) for n in names), False


def free_space(store: Optional[Path]) -> Optional[int]:
    if store is None:
        return None
    try:
        return int(shutil.disk_usage(store).free)
    except OSError:
        return None


# --------------------------------------------------------------------------
#   A typed download that cannot work (2027-01-02)
# --------------------------------------------------------------------------
#   `jarvis_models.install` already refuses a model too big for the graphics
#   memory, BEFORE its card - but the download route runs it in the background
#   and drops the answer, so the owner saw "started" and then nothing. The
#   same question is asked here, while the app is still waiting, so both apps
#   show the reason. It only ever refuses; it never starts or approves anything.
#   Room on the DRIVE is `jarvis_download_retry`'s job, not repeated here.

PATH_INSTALL = "/api/models/install"

#: The whole answer is kept short: both apps cut a long error body off.
_NAME_MAX = 40


def download_problem(ref: Any, deps: Optional[Deps] = None) -> str:
    """"" when the download may go on to its card, else one plain sentence.

    Anything that cannot be worked out (an unreadable size, no model list)
    is "", so the normal path and its own checks decide."""
    deps = deps or Deps()
    try:
        if deps.preflight is not None:
            pre = deps.preflight(str(ref))
        else:
            import jarvis_models
            pre = jarvis_models.preflight(str(ref))
        if pre.get("already_installed") or float(pre.get("size_gb") or 0) <= 0:
            return ""
        name = str(ref).strip()
        if len(name) > _NAME_MAX:
            name = name[:_NAME_MAX] + "..."
        if not pre.get("fits"):
            return (f"Not downloaded: {name} needs about {pre['vram_mb'] / 1024:.0f} GB of "
                    f"graphics memory; this PC has {pre['budget_mb'] / 1024:.0f} GB. "
                    f"Pick a smaller one.")
    except Exception:                                       # noqa: BLE001
        return ""
    return ""


def _put_back(handler, raw: bytes) -> None:
    """The body was read once to look at it; give it to the server's own route
    again, as an ordinary body of known length."""
    handler.rfile = io.BytesIO(raw)
    for name in ("Transfer-Encoding", "Content-Length"):
        del handler.headers[name]
    handler.headers["Content-Length"] = str(len(raw))


# --------------------------------------------------------------------------
#   Who uses what
# --------------------------------------------------------------------------

def preset_uses() -> dict:
    """lower-case model name -> [(preset id, title)] from jarvis_presets and the
    pooled modes. An empty table when the preset module is not here."""
    out: dict = {}

    def add(model, pid, title):
        key = full_name(model).lower()
        if key and (pid, title) not in out.setdefault(key, []):
            out[key].append((pid, title))

    try:
        import jarvis_presets as P
        for p in P.PRESETS:
            add(p.model, p.id, p.title)
            if p.helper_model:
                add(p.helper_model, p.id, p.title)
            fallback = (p.measured or {}).get("fallback") or {}
            if fallback.get("model"):
                add(fallback["model"], p.id, p.title + " (backup)")
    except Exception:                                       # noqa: BLE001
        pass
    try:
        import jarvis_big_coder as B
        for m in B.MODES:
            add(m.model, "mode:" + m.key, f"{m.label} (all three cards)")
    except Exception:                                       # noqa: BLE001
        pass
    return out


def _current(deps: Deps) -> str:
    if deps.current is not None:
        return deps.current() or ""
    try:
        import jarvis_model_knowledge as K
        return str(K.current_model() or "")
    except Exception:                                       # noqa: BLE001
        try:
            import jarvis_models
            return str(jarvis_models.current_model() or "")
        except Exception:                                   # noqa: BLE001
            return ""


def _previous(deps: Deps) -> str:
    if deps.previous is not None:
        return deps.previous() or ""
    try:
        import jarvis_models
        return str(jarvis_models.previous_model() or "")
    except Exception:                                       # noqa: BLE001
        return ""


def _chosen(deps: Deps) -> str:
    if deps.chosen is not None:
        return deps.chosen() or ""
    try:
        import jarvis_presets as P
        return str(P.choice() or "")
    except Exception:                                       # noqa: BLE001
        return ""


# --------------------------------------------------------------------------
#   "Last used": the last time this PC saw it in memory
# --------------------------------------------------------------------------

def _seen_path(deps: Deps) -> Optional[Path]:
    if deps.seen_path is not None:
        return deps.seen_path
    try:
        import jarvis_framework as fw
        return Path(fw._config_dir()) / "model-seen.json"
    except Exception:                                       # noqa: BLE001
        return None


def _seen(deps: Deps, loaded: Optional[list]) -> dict:
    path = _seen_path(deps)
    if path is None:
        return {}
    try:
        doc = json.loads(path.read_text("utf-8"))
        seen = doc if isinstance(doc, dict) else {}
    except Exception:                                       # noqa: BLE001
        seen = {}
    if loaded:
        now = deps.clock()
        for name in loaded:
            seen[full_name(name).lower()] = now
        try:
            guard = None
            try:
                import jarvis_framework as fw
                guard = getattr(fw, "refuse_live_config_write", None)
            except Exception:                               # noqa: BLE001
                pass
            if guard is not None:
                guard(path)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(seen), "utf-8")
            os.replace(tmp, path)
        except Exception:                                   # noqa: BLE001
            pass                                            # a note, not a fact to lose
    return seen


# --------------------------------------------------------------------------
#   Look
# --------------------------------------------------------------------------

def _read(deps: Deps) -> Optional[dict]:
    """Everything the list and the card need, read once. None: no Ollama."""
    tags = (deps.tags or _real_tags)()
    if tags is None:
        return None
    loaded = (deps.loaded or _real_loaded)()
    store = (deps.store or _real_store)()
    uses = preset_uses()
    current = full_name(_current(deps)).lower()
    previous = full_name(_previous(deps)).lower()
    chosen = _chosen(deps)
    seen = _seen(deps, loaded)
    loaded_low = {full_name(n).lower() for n in (loaded or [])}
    rows = []
    for m in tags:
        name = str(m.get("name"))
        key = full_name(name).lower()
        used = uses.get(key, [])
        blocked = ""
        if loaded is None:
            blocked = "This PC cannot tell whether it is loaded right now."
        elif key in loaded_low:
            blocked = "It is loaded in memory right now."
        elif current and key == current:
            blocked = "Chat is using it."
        elif chosen and any(pid == chosen for pid, _ in used):
            blocked = "The preset you have chosen uses it."
        rows.append({
            "name": name,
            "size_bytes": int(m.get("size") or 0),
            "size_words": gb_words(m.get("size")),
            "downloaded": str(m.get("modified_at") or "")[:10],
            "loaded": None if loaded is None else key in loaded_low,
            "last_seen": seen.get(key),
            "presets": [title for _, title in used],
            "in_use": bool(blocked),
            "previous": bool(previous) and key == previous,
            "removable": not blocked,
            "why_not": blocked,
        })
    rows.sort(key=lambda r: -r["size_bytes"])
    return {"rows": rows, "store": store, "loaded": loaded}


def disk_view(deps: Optional[Deps] = None) -> tuple:
    """GET /api/models/disk: (http code, body)."""
    deps = deps or Deps()
    got = _read(deps)
    with _LOCK:
        pending = list(_PENDING.get("refs") or [])
        last = dict(_LAST)
    if got is None:
        return 503, {"ok": False, "models": [], "pending": pending, "last": last or None,
                     "error": "Ollama did not answer, so the list of models cannot be read."}
    store = got["store"]
    free = free_space(store)
    total, exact = freed_bytes([r["name"] for r in got["rows"]],
                               {r["name"]: r["size_bytes"] for r in got["rows"]}, store)
    return 200, {
        "ok": True,
        "models": got["rows"],
        "count": len(got["rows"]),
        "total_bytes": total,
        "total_words": gb_words(total) + ("" if exact else " at most"),
        "store": str(store) if store else "",
        "drive": (store.drive or str(store.anchor)) if store else "",
        "free_bytes": free,
        "free_words": gb_words(free) if free is not None else "",
        "pending": pending,
        "last": last or None,
    }


# --------------------------------------------------------------------------
#   Remove
# --------------------------------------------------------------------------

def _plan(refs: Any, deps: Deps) -> tuple:
    """(plan, "") or (None, why not). Exact names only, never a guess."""
    if isinstance(refs, str):
        refs = [refs]
    if not isinstance(refs, (list, tuple)) or not refs:
        return None, "Say which model to remove."
    wanted = list(dict.fromkeys(full_name(r) for r in refs if full_name(r)))
    if not wanted:
        return None, "Say which model to remove."
    if len(wanted) > MAX_AT_ONCE:
        return None, f"That is more than {MAX_AT_ONCE} models at once. Ask for fewer."
    got = _read(deps)
    if got is None:
        return None, "Ollama did not answer, so nothing was changed."
    by_name = {full_name(r["name"]).lower(): r for r in got["rows"]}
    rows = []
    for name in wanted:
        row = by_name.get(name.lower())
        if row is None:
            return None, f"{name} is not installed on this PC, so there is nothing to remove."
        if not row["removable"]:
            return None, f"{row['name']} was not removed. {row['why_not']}"
        rows.append(row)
    freed, exact = freed_bytes([r["name"] for r in rows],
                               {r["name"]: r["size_bytes"] for r in rows}, got["store"])
    losing = list(dict.fromkeys(t for r in rows for t in r["presets"]))
    record = _moved_names(deps)
    moved = {r["name"]: record[full_name(r["name"]).lower()][1] for r in rows
             if full_name(r["name"]).lower() in record}
    return {"rows": rows, "freed": freed, "exact": exact, "losing": losing,
            "store": got["store"], "moved": moved}, ""


def card_text(plan: dict) -> str:
    rows = plan["rows"]
    n = len(rows)
    lines = [f"Are you sure? Remove {n} model{'' if n == 1 else 's'} from this PC:"]
    lines += [f"- {r['name']} ({r['size_words']})"
              + (" - the one kept for switching back" if r["previous"] else "")
              for r in rows]
    freed = gb_words(plan["freed"])
    store = plan["store"]
    free = free_space(store)
    moved = plan.get("moved") or {}
    where = f" on {store.drive or store.anchor}" if store and not moved else ""
    if moved:
        free = None                             # the space is on two drives
    for name, folder in moved.items():
        lines.append(f"{name} was moved to a faster drive, so its files in {folder} are "
                     "deleted too. A file another model uses is kept.")
    lines.append((f"This frees about {freed}{where}" if plan["exact"]
                  else f"This frees at most {freed}{where}")
                 + (f" ({gb_words(free)} free now)." if free is not None else "."))
    if plan["losing"]:
        lines.append("WARNING: these presets will lose their model and will not work "
                     "until you download it again: " + ", ".join(plan["losing"]) + ".")
    else:
        lines.append("No preset uses " + ("it." if n == 1 else "them."))
    lines.append("This cannot be undone. The only way back is to download "
                 + ("it" if n == 1 else "them") + " again.")
    return "\n".join(lines)


def _gate_check(deps: Deps, detail: dict, prompt: str, action: str = ACTION):
    if deps.gate is not None:
        return deps.gate(action, detail=detail, prompt=prompt)
    try:
        import jarvis_gate
    except Exception as exc:                                # pragma: no cover
        class _No:
            allowed, tier, reason = False, "unknown", f"the approval gate is not here ({exc})"
        return _No()
    return jarvis_gate.check(action, detail=detail, prompt=prompt)


def _finish(state: str, refs: list, said: str, deps: Deps) -> dict:
    out = {"state": state, "refs": refs, "said": said, "at": deps.clock()}
    with _LOCK:
        _PENDING.clear()
        _LAST.clear()
        _LAST.update(out)
    return out


def _carry_out(plan: dict, deps: Deps) -> dict:
    """Raise the one card, then delete. Re-reads after the yes."""
    refs = [r["name"] for r in plan["rows"]]
    try:
        v = _gate_check(deps, {"models": refs, "frees": gb_words(plan["freed"]),
                               "presets_that_lose_their_model": plan["losing"]},
                        card_text(plan))
        tier = getattr(v, "tier", "unknown")
        if tier != "ask":
            return _finish("refused", refs, f"Nothing was removed: removing a model must "
                           f"always ask, and {ACTION} is set to {tier!r}.", deps)
        if not getattr(v, "allowed", False):
            return _finish("denied", refs, "Nothing was removed: "
                           + str(getattr(v, "reason", "") or "the card was not approved") + ".",
                           deps)
        fresh, why = _plan(refs, deps)
        if fresh is None:
            return _finish("refused", refs, "Nothing was removed. " + why, deps)
        if set(fresh["losing"]) - set(plan["losing"]):
            return _finish("refused", refs, "Nothing was removed: a preset started using one "
                           "of these while the card waited. Ask again to see the new card.",
                           deps)
        if fresh["moved"] != plan["moved"]:
            return _finish("refused", refs, "Nothing was removed: a model was moved to another "
                           "drive while the card waited. Ask again to see the new card.", deps)
        # Read now: once Ollama has deleted a model, nothing says which files it had.
        files = {name: _moved_files(name, folder, fresh["store"])
                 for name, folder in fresh["moved"].items()}
        done, failed = [], []
        for name in refs:
            try:
                ok = (deps.delete or _real_delete)(name)
            except Exception:                               # noqa: BLE001
                ok = False
            (done if ok else failed).append(name)
        left = (deps.tags or _real_tags)()
        if left is not None:
            still = {full_name(m.get("name")).lower() for m in left}
            for name in list(done):
                if full_name(name).lower() in still:
                    done.remove(name)
                    failed.append(name)
        said = ("Removed " + ", ".join(done) + "." if done else "Nothing was removed.")
        if failed:
            said += " Ollama did not remove: " + ", ".join(failed) + "."
        for name in done:
            if name in files:
                said += " " + _clear_moved(name, fresh["moved"][name], files[name],
                                           fresh["store"], deps)
        return _finish("done" if done and not failed else "failed", refs, said, deps)
    except Exception as exc:                                # noqa: BLE001
        return _finish("failed", refs, f"Nothing more was removed ({type(exc).__name__}).",
                       deps)


# --- the real files of a model that was moved to a faster drive ------------
#
# This deletes real files, so each one must pass every check below, and a file
# that fails any of them, or that cannot be checked, is left where it is:
#   * the move record names the folder, and it is Atlas's own (AtlasModels/blobs);
#   * the model's own manifest names the file, by its SHA-256;
#   * before the removal, Ollama's store held a link to exactly that file, or
#     its own full copy of it (see _moved_files);
#   * after the removal, that link is gone and no model left uses the file;
#   * it is an ordinary file, directly in that folder, reached through no link.

_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


def _moved_names(deps: Deps) -> dict:
    """lower-case model name -> (the name as recorded, its folder)."""
    return {full_name(n).lower(): (n, str(folder)) for n, folder in moves(deps).items()}


def _same_path(a, b) -> bool:
    return os.path.normcase(os.fspath(a)) == os.path.normcase(os.fspath(b))


def _is_moved_file(folder: str, path: Path) -> bool:
    """Is `path` an ordinary file directly inside Atlas's own move folder, with
    no link or junction anywhere on the way?"""
    home = Path(folder)
    try:
        return (home.is_absolute() and home.parts[-2:] == (MOVED_FOLDER, "blobs")
                and ".." not in home.parts
                and _same_path(path.parent, home)
                and _same_path(os.path.realpath(path), path)
                and stat.S_ISREG(os.lstat(path).st_mode))
    except OSError:
        return False


def _moved_files(name: str, folder: str, store: Optional[Path]) -> Optional[list]:
    """[(digest, link in the store, real file)] for one moved model, with None for
    the file when a link does not check out. None when its manifest cannot be read."""
    found = manifests(store) if store else None
    wanted = full_name(name).lower()
    blobs = next((b for n, b in (found or {}).items() if full_name(n).lower() == wanted), {})
    if not blobs:
        return None
    out = []
    for digest in blobs:
        if not _DIGEST.fullmatch(digest):
            continue
        link, real = _blob_file(store / "blobs", digest), _blob_file(Path(folder), digest)
        if link.is_symlink():
            sure = _is_moved_file(folder, real) and _same_path(os.path.realpath(link), real)
            out.append((digest, link, real if sure else None))
    return out


def _users_of_files(store: Path) -> Optional[dict]:
    """digest -> names of the installed models using it. None when ANY manifest
    cannot be read, because then a file in use could look unused."""
    root = store / "manifests"
    out: dict = {}

    def stop(exc):
        raise exc

    try:
        for folder, dirs, names in os.walk(root, onerror=stop):
            if any(os.path.islink(os.path.join(folder, d)) for d in dirs):
                return None
            for leaf in names:
                path = Path(folder) / leaf
                doc = json.loads(path.read_text("utf-8"))
                for row in [doc.get("config")] + list(doc.get("layers") or []):
                    if isinstance(row, dict) and row.get("digest"):
                        out.setdefault(str(row["digest"]), set()).add(
                            _manifest_name(path.relative_to(root).parts))
    except Exception:                                       # noqa: BLE001
        return None
    return out


def _clear_moved(name: str, folder: str, files: Optional[list], store: Optional[Path],
                 deps: Deps) -> str:
    """After Ollama removed `name`: delete its real files and forget the move.
    A file that cannot be removed is said so, with its folder.
    Returns the sentence that says what happened."""
    users = _users_of_files(store) if store else None
    gone, kept, left, freed = 0, set(), 0, 0
    for digest, link, real in files or []:
        if users is not None and digest in users:
            kept |= users[digest]
            continue
        if (real is None or users is None or os.path.lexists(link)
                or not _is_moved_file(folder, real)):
            left += 1
            continue
        try:
            size = os.lstat(real).st_size
            real.unlink()
        except OSError:
            left += 1
            continue
        gone, freed = gone + 1, freed + size
    said = []
    if gone:
        said.append(f"Its files in {folder} are deleted too ({gb_words(freed)}).")
    kept = sorted(n for n in kept if n)
    if kept:
        said.append("A file it shared stays there for " + ", ".join(kept) + ".")
    if left or files is None:
        said.append(f"Atlas could not be sure that {'some of its' if gone else 'its'} moved "
                    f"files were safe to delete, so it left them in {folder}.")
    try:
        record = _read_moves(deps)
        if files is not None:
            for old in [n for n in record if full_name(n).lower() == full_name(name).lower()]:
                record.pop(old)
        # Whoever still uses a file on the fast drive takes over the record, so
        # removing it or moving it back still finds that file.
        have = {full_name(n).lower() for n in record}
        for other in kept:
            # Only a model that really points into that folder is "moved".
            if full_name(other).lower() not in have and any(
                    link.is_symlink() for d, link, _r in files or []
                    if other in (users or {}).get(d, ())):
                record[other] = folder
        _save_moves(deps, record)
    except (OSError, ValueError):
        said.append("The note of that move could not be read or saved, so it was left alone.")
    return " ".join(said)


def remove(refs: Any, *, deps: Optional[Deps] = None, wait: bool = False) -> tuple:
    """POST /api/models/remove. Answers at once (202) with the card's words and
    finishes on a thread; `wait` runs it here, for a suite."""
    deps = deps or Deps()
    with _LOCK:
        if _PENDING:
            return 409, {"ok": False, "error": "A removal card is already waiting. "
                         "Answer that one first."}
        _PENDING["refs"] = []
    try:
        plan, why = _plan(refs, deps)
    except Exception as exc:                                # noqa: BLE001
        plan, why = None, f"Nothing was changed ({type(exc).__name__})."
    if plan is None:
        with _LOCK:
            _PENDING.clear()
        return 409, {"ok": False, "error": why}
    names = [r["name"] for r in plan["rows"]]
    with _LOCK:
        _PENDING["refs"] = names
    if wait:
        out = _carry_out(plan, deps)
        return 200, {"ok": out["state"] == "done", **out}
    threading.Thread(target=_carry_out, args=(plan, deps), daemon=True).start()
    return 202, {"ok": True, "waiting": True, "refs": names, "preview": card_text(plan),
                 "message": "An approval card is up. Nothing is removed until you approve it."}


# --------------------------------------------------------------------------
#   Where models belong (the owner's ask, 2026-12-26)
# --------------------------------------------------------------------------
#
# "Could atlas help make recommendations on where parts of the program or local
# ai models should be stored based on the hardware / setup". This PC's drives,
# what kind each is, and whether a model in use sits on a slower one than it
# needs to. It only recommends. A move happens behind one card (`move_model`),
# checks free space first, copies and checks every file against its own name
# (Ollama names each file by its SHA-256) before the original goes, and leaves a
# link in the old place so Ollama still finds it. "Move it back" undoes it.

MOVE_ACTION = "move_model"
#: Typical read speeds by kind of drive, in MB a second. ESTIMATES, used only
#: to compare drives and to say roughly how long a load takes.
DRIVE_SPEEDS = {"nvme": 2000, "ssd": 450, "usb": 150, "hdd": 120}
DRIVE_WORDS = {"nvme": "an NVMe SSD (fastest)", "ssd": "a SATA SSD", "usb": "a USB drive",
               "hdd": "a spinning hard disk (slow)", "": "a drive of unknown kind"}
#: Room left free on a drive after a move.
KEEP_FREE = 20 * GB
#: The folder a moved model's files go into, at the top of the fast drive.
MOVED_FOLDER = "AtlasModels"
_DRIVE_SCRIPT = (
    "Get-Partition | Where-Object DriveLetter | ForEach-Object { $d = $_ | Get-Disk; "
    "$p = Get-PhysicalDisk | Where-Object DeviceId -eq $d.Number; "
    "[pscustomobject]@{letter=[string]$_.DriveLetter; bus=[string]$d.BusType; "
    "media=[string]$p.MediaType} } | ConvertTo-Json -Compress"
)


def drive_kind(bus: str, media: str) -> str:
    bus, media = str(bus or "").lower(), str(media or "").lower()
    if bus == "nvme":
        return "nvme"
    if bus == "usb":
        return "usb"
    if media == "ssd":
        return "ssd"
    if media == "hdd":
        return "hdd"
    return ""


def _child_env():
    """The filtered environment every program Atlas starts gets
    (jarvis_child_env.inherited()), so the pairing token and other secrets
    in Atlas's own environment never reach PowerShell or nvidia-smi."""
    import jarvis_child_env
    return jarvis_child_env.inherited()


def _real_drives() -> list:
    """[{"root", "kind", "free", "total"}] for this PC's drives. Windows only."""
    if os.name != "nt":
        return []
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                               _DRIVE_SCRIPT], capture_output=True, text=True, timeout=30,
                              env=_child_env(),
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        found = json.loads(done.stdout or "[]")
    except (OSError, ValueError, ImportError, subprocess.SubprocessError):
        return []
    out = []
    for row in found if isinstance(found, list) else [found]:
        root = f"{str(row.get('letter') or '').strip()[:1].upper()}:\\"
        try:
            use = shutil.disk_usage(root)
        except OSError:
            continue
        out.append({"root": root, "kind": drive_kind(row.get("bus"), row.get("media")),
                    "free": use.free, "total": use.total})
    return out


def _drive_of(path, drives: list) -> Optional[dict]:
    """The drive `path` is on: the longest root that starts it."""
    text = os.path.normcase(os.path.abspath(str(path))) + os.sep
    hits = [d for d in drives if text.startswith(os.path.normcase(d["root"]))]
    return max(hits, key=lambda d: len(d["root"])) if hits else None


def load_seconds(size_bytes: int, kind: str) -> Optional[int]:
    """Roughly how long reading a model off that kind of drive takes."""
    speed = DRIVE_SPEEDS.get(kind)
    return max(1, round(size_bytes / (speed * 1_000_000))) if speed else None


def _moves_path(deps: Deps) -> Optional[Path]:
    seen = _seen_path(deps)
    return seen.with_name("model-moves.json") if seen else None


def _read_moves(deps: Deps) -> dict:
    """The move record, for a caller about to write it back. Raises when it is
    there and cannot be read: saving over it would forget every other move."""
    path = _moves_path(deps)
    try:
        doc = json.loads(path.read_text("utf-8")) if path else {}
    except FileNotFoundError:
        return {}
    if not isinstance(doc, dict):
        raise ValueError("the note of moved models is damaged")
    return doc


def moves(deps: Optional[Deps] = None) -> dict:
    """model name -> the folder its files were moved to."""
    try:
        return _read_moves(deps or Deps())
    except (OSError, ValueError):
        return {}


def _save_moves(deps: Deps, doc: dict) -> None:
    path = _moves_path(deps)
    if path is None:
        raise OSError("no settings folder to record the move in")
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(doc, indent=1), "utf-8")
    os.replace(part, path)


def placement(deps: Optional[Deps] = None) -> dict:
    """What is where, how fast, and what would be better. Changes nothing."""
    deps = deps or Deps()
    got = _read(deps)
    drives = (deps.drives or _real_drives)()
    if got is None or got["store"] is None:
        return {"ok": False, "error": "Ollama did not answer, so I cannot see where the models are."}
    store = got["store"]
    home = _drive_of(store, drives)
    if home is None:
        return {"ok": False, "error": "I could not read what kind of drives this PC has. "
                                      f"The models are in {store}."}
    moved = {full_name(n).lower() for n in moves(deps)}
    fast = sorted((d for d in drives
                   if DRIVE_SPEEDS.get(d["kind"], 0) > DRIVE_SPEEDS.get(home["kind"], 0)),
                  key=lambda d: (-DRIVE_SPEEDS[d["kind"]], -d["free"]))
    # The models that matter first: in use, then used by a preset, then seen lately.
    rows = sorted(got["rows"], key=lambda r: (not r["in_use"], not r["presets"],
                                             -(r["last_seen"] or 0)))
    suggestions, room = [], {d["root"]: d["free"] - KEEP_FREE for d in fast}
    for r in rows:
        if full_name(r["name"]).lower() in moved or not (r["in_use"] or r["presets"]):
            continue
        target = next((d for d in fast if room[d["root"]] >= r["size_bytes"]), None)
        if target is None:
            continue
        room[target["root"]] -= r["size_bytes"]
        suggestions.append({"name": r["name"], "size_words": r["size_words"],
                            "to": target["root"], "to_kind": target["kind"],
                            "now_seconds": load_seconds(r["size_bytes"], home["kind"]),
                            "then_seconds": load_seconds(r["size_bytes"], target["kind"])})
    return {"ok": True, "store": str(store), "store_drive": home, "drives": drives,
            "moved": sorted(moves(deps)), "suggestions": suggestions,
            "fast_but_full": bool(fast) and not suggestions}


def placement_words(deps: Optional[Deps] = None) -> str:
    p = placement(deps)
    if not p["ok"]:
        return p["error"]
    home = p["store_drive"]
    lines = [f"Your models are in {p['store']}, on {home['root']}, {DRIVE_WORDS[home['kind']]}."]
    for d in p["drives"]:
        if d["root"] != home["root"]:
            lines.append(f"- {d['root']} {DRIVE_WORDS[d['kind']]}, {gb_words(d['free'])} free.")
    if p["moved"]:
        lines.append("Already on a faster drive: " + ", ".join(p["moved"]) + ".")
    for s in p["suggestions"]:
        lines.append(f"I suggest moving {s['name']} ({s['size_words']}) to {s['to']}: loading it "
                     f"would take about {s['then_seconds']} s instead of {s['now_seconds']} s "
                     f"(estimates). Say \"move {s['name']} to the fast drive\".")
    if not p["suggestions"]:
        lines.append("The faster drive does not have room for another model you use." if
                     p["fast_but_full"] else "Nothing needs to move.")
    lines.append("Atlas itself, recordings and backups are small or rarely read, so they are "
                 "fine where they are.")
    return "\n".join(lines)


def _blob_file(folder: Path, digest: str) -> Path:
    return folder / digest.replace(":", "-")


def _copy_checked(src: Path, dst: Path, digest: str) -> None:
    """Copy `src` to `dst`, and keep it only if it is the file its name says."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    part = dst.with_name(dst.name + ".part")
    seen = hashlib.sha256()
    try:
        with open(src, "rb") as read, open(part, "wb") as write:
            while True:
                chunk = read.read(4 * 1024 * 1024)
                if not chunk:
                    break
                seen.update(chunk)
                write.write(chunk)
            write.flush()
            os.fsync(write.fileno())
        if "sha256:" + seen.hexdigest() != digest:
            raise OSError(f"the copy of {src.name} did not match, so nothing was replaced")
        os.replace(part, dst)
    finally:
        if part.exists():
            part.unlink()


def _can_link(at: Path, to: Path) -> bool:
    """Windows allows file links only with Developer Mode or as administrator."""
    probe, link = to / ".atlas-link-test", at / ".atlas-link-test"
    try:
        to.mkdir(parents=True, exist_ok=True)
        probe.write_bytes(b"x")
        os.symlink(probe, link)
        return True
    except OSError:
        return False
    finally:
        for item in (link, probe):
            try:
                item.unlink()
            except OSError:
                pass


def _move_plan(ref: Any, back: bool, deps: Deps) -> tuple:
    got = _read(deps)
    if got is None or got["store"] is None:
        return None, "Ollama did not answer, so nothing was changed."
    wanted = full_name(ref).lower()
    row = next((r for r in got["rows"] if full_name(r["name"]).lower() == wanted), None)
    if row is None:
        return None, f"There is no installed model called {ref}."
    if row["loaded"] is None or row["loaded"]:
        return None, (f"{row['name']} is in memory right now (or this PC cannot tell). "
                      "Switch to another model or unload it first.")
    listed = manifests(got["store"])
    blobs = next((v for k, v in (listed or {}).items() if full_name(k).lower() == wanted), None)
    if not blobs:
        return None, "I could not read which files that model is made of."
    store = got["store"] / "blobs"
    record = moves(deps)
    if back:
        if row["name"] not in record:
            return None, f"{row['name']} has not been moved, so there is nothing to put back."
        dest = Path(record[row["name"]])
        need = sum(n for d, n in blobs.items() if _blob_file(store, d).is_symlink())
        free = (deps.free or (lambda p: shutil.disk_usage(p).free))(store)
        if free < need + KEEP_FREE:
            return None, f"The old drive needs {gb_words(need + KEEP_FREE)} free and has {gb_words(free)}."
    else:
        if row["name"] in record:
            return None, f"{row['name']} is already on a faster drive."
        drives = (deps.drives or _real_drives)()
        best = next((s for s in placement(deps).get("suggestions", [])
                     if full_name(s["name"]).lower() == wanted), None)
        if best is None:
            return None, (f"I see no faster drive with room for {row['name']}. "
                          "Ask \"where should my models go\" to see the drives.")
        dest = Path(best["to"]) / MOVED_FOLDER / "blobs"
        home = _drive_of(store, drives)
        if home is not None and _drive_of(dest, drives) == home:
            return None, "That is the drive it is already on."
        if not (deps.can_link or _can_link)(store, dest):
            return None, ("Windows would not let Atlas make a link file. Turn on Developer Mode "
                          "(Settings, System, For developers) and ask again. Nothing was moved.")
    return {"name": row["name"], "blobs": blobs, "store": store, "dest": dest, "back": back,
            "size_words": row["size_words"]}, ""


def move_card_text(plan: dict) -> str:
    if plan["back"]:
        return (f"Move {plan['name']} ({plan['size_words']}) back to {plan['store']}. Each file "
                "is copied and checked first. Restart Ollama or reload the model afterwards.")
    return (f"Move {plan['name']} ({plan['size_words']}) to {plan['dest']}, a faster drive. Each "
            "file is copied and checked before the original is replaced with a link to it. "
            "You can undo this with \"move it back\".")


def _move_out(src: Path, dst: Path, digest: str) -> None:
    if src.is_symlink():
        return                                  # shared with a model moved earlier
    _copy_checked(src, dst, digest)
    old = src.with_name(src.name + ".atlas-old")
    os.replace(src, old)
    try:
        os.symlink(dst, src)
        if src.stat().st_size != old.stat().st_size:
            raise OSError("the link does not read back the same size")
    except OSError:
        if src.is_symlink():
            src.unlink()
        os.replace(old, src)
        raise
    old.unlink()


def _move_home(src: Path, digest: str) -> None:
    if not src.is_symlink():
        return
    away = Path(os.path.realpath(src))
    part = src.with_name(src.name + ".atlas-back")
    _copy_checked(away, part, digest)
    os.replace(part, src)                       # the link becomes the real file
    away.unlink()


def _carry_out_move(plan: dict, deps: Deps) -> dict:
    name, back = plan["name"], plan["back"]
    try:
        v = _gate_check(deps, {"model": name, "to": str(plan["store"] if back else plan["dest"])},
                        move_card_text(plan), action=MOVE_ACTION)
        if getattr(v, "tier", "unknown") != "ask":
            return _finish("refused", [name], "Nothing was moved: moving a model must ask first.", deps)
        if not getattr(v, "allowed", False):
            return _finish("declined", [name], "Nothing was moved.", deps)
        record = _read_moves(deps)
        if not back:
            # Written first, so a move cut off half way can still be put back.
            record[name] = str(plan["dest"])
            _save_moves(deps, record)
        listed = manifests(plan["store"].parent) or {}
        # A file another moved model also uses stays on the fast drive.
        others = {full_name(o).lower() for o in record if o != name}
        shared = {d for k, blobs in listed.items() if full_name(k).lower() in others for d in blobs}
        for digest in plan["blobs"]:
            src = _blob_file(plan["store"], digest)
            if back:
                if digest not in shared:
                    _move_home(src, digest)
            else:
                _move_out(src, _blob_file(plan["dest"], digest), digest)
        if back:
            record.pop(name, None)
            _save_moves(deps, record)
        return _finish("done", [name], f"Moved {name} " + ("back." if back else
                       f"to {plan['dest']}. Say \"move {name} back\" to undo it."), deps)
    except Exception as exc:                                # noqa: BLE001
        return _finish("failed", [name], f"The move stopped: {exc}. Files not yet moved are "
                       f"where they were; say \"move {name} back\" to put the rest back.", deps)


def move(ref: Any, *, back: bool = False, deps: Optional[Deps] = None, wait: bool = False) -> tuple:
    """One model to the faster drive (or back), behind one card."""
    deps = deps or Deps()
    with _LOCK:
        if _PENDING:
            return 409, {"ok": False, "error": "A card about models is already waiting. Answer that one first."}
        _PENDING["refs"] = []
    try:
        plan, why = _move_plan(ref, back, deps)
    except Exception as exc:                                # noqa: BLE001
        plan, why = None, f"Nothing was changed ({type(exc).__name__})."
    if plan is None:
        with _LOCK:
            _PENDING.clear()
        return 409, {"ok": False, "error": why}
    with _LOCK:
        _PENDING["refs"] = [plan["name"]]
    if wait:
        out = _carry_out_move(plan, deps)
        return 200, {"ok": out["state"] == "done", **out}
    threading.Thread(target=_carry_out_move, args=(plan, deps), daemon=True).start()
    return 202, {"ok": True, "waiting": True, "preview": move_card_text(plan)}


# --------------------------------------------------------------------------
#   Keep the model loaded, or not (the owner's ask, 2026-12-26)
# --------------------------------------------------------------------------
#
# The default is KEEP LOADED ("vram usage on gpus don't wear it down much or
# use much energy"). The welcome setup owns the choice (keep / unload_idle /
# unload_for_games) and what matters most (speed / balanced / quality); this
# only acts on it. With "speed", or nothing chosen, nothing is ever unloaded.

IDLE_MINUTES_DEFAULT = 30
#: A preset's own model is kept when reading it back would take longer than this.
SLOW_RELOAD_S = 20


def _choice() -> tuple:
    """(keep_loaded choice, priority) from the welcome setup; ("keep", "") without it."""
    try:
        # By name: the welcome setup is a separate change and may not be here.
        W = importlib.import_module("jarvis_welcome")
        choice = str(W.keep_loaded_choice() or "keep")
    except Exception:                                       # noqa: BLE001
        return "keep", ""
    priority = ""
    try:
        doc = json.loads(_moves_path(Deps()).with_name("welcome.json").read_text("utf-8"))
        priority = str((doc.get("answers") or {}).get("priority") or "")
    except Exception:                                       # noqa: BLE001
        pass
    return choice, priority


def idle_minutes(deps: Optional[Deps] = None) -> int:
    path = _moves_path(deps or Deps())
    try:
        value = int(json.loads(path.with_name("model-loading.json").read_text("utf-8"))["idle_minutes"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return IDLE_MINUTES_DEFAULT
    return min(max(value, 5), 24 * 60)


def set_idle_minutes(minutes: int, deps: Optional[Deps] = None) -> int:
    path = _moves_path(deps or Deps()).with_name("model-loading.json")
    value = min(max(int(minutes), 5), 24 * 60)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"idle_minutes": value}), "utf-8")
    return value


def _idle_seconds() -> Optional[float]:
    """How long Atlas has had nothing to do, or None when it is busy or unsure."""
    try:
        import jarvis_events
        if jarvis_events.activity().get("state") != "idle":
            return None
        return jarvis_events.activity_age()
    except Exception:                                       # noqa: BLE001
        return None


def _game_running() -> bool:
    """A full-screen game is in front (Windows's own answer)."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        state = ctypes.c_int(0)
        ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
        return state.value == 3                 # QUNS_RUNNING_D3D_FULL_SCREEN
    except Exception:                                       # noqa: BLE001
        return False


def to_unload(choice: str, priority: str, idle: Optional[float], game: bool,
              rows: list, minutes: int, kind: str, chosen_titles: str = "") -> list:
    """Which loaded models to unload now. Pure, so a suite can walk it."""
    loaded = [r for r in rows if r.get("loaded")]
    if choice == "unload_for_games":
        return [r["name"] for r in loaded] if game and idle is not None else []
    if choice != "unload_idle" or priority == "speed" or idle is None or idle < minutes * 60:
        return []
    out = []
    for r in loaded:
        wait = load_seconds(r.get("size_bytes") or 0, kind)
        if chosen_titles and chosen_titles in (r.get("presets") or []) and (wait is None or wait > SLOW_RELOAD_S):
            continue                            # your default preset, slow to read back
        out.append(r["name"])
    return out


def idle_tick(deps: Optional[Deps] = None) -> list:
    """One look. Unloads nothing unless the owner chose it."""
    deps = deps or Deps()
    choice, priority = _choice()
    if choice == "keep":
        return []
    idle, game = _idle_seconds(), _game_running()
    got = _read(deps)
    if got is None:
        return []
    home = _drive_of(got["store"], (deps.drives or _real_drives)()) if got["store"] else None
    chosen = _chosen(deps)
    title = next((t for uses in preset_uses().values() for pid, t in uses if pid == chosen), "")
    names = to_unload(choice, priority, idle, game, got["rows"], idle_minutes(deps),
                      home["kind"] if home else "", title)
    if names:
        try:
            import jarvis_power_switch as P
            ollama = P.everyday_ollama()
            for name in names:
                ollama.unload(name)
        except Exception:                                   # noqa: BLE001
            return []
    return names


def _power_words() -> str:
    """What the cards draw right now, from nvidia-smi. "" when it cannot say."""
    try:
        done = subprocess.run(["nvidia-smi", "--query-gpu=name,power.draw,memory.used",
                               "--format=csv,noheader"], capture_output=True, text=True,
                              timeout=10, env=_child_env(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, ImportError, subprocess.SubprocessError):
        return ""
    rows = [r.strip() for r in (done.stdout or "").splitlines() if r.strip()]
    return "" if done.returncode or not rows else "\n".join("- " + r for r in rows)


def loading_words(deps: Optional[Deps] = None) -> str:
    """The choice now, what it costs, and the questions Atlas asks first."""
    deps = deps or Deps()
    choice, priority = _choice()
    said = {"keep": "Atlas keeps its model loaded (the default).",
            "unload_idle": f"Atlas unloads the model after {idle_minutes(deps)} minutes with nothing to do.",
            "unload_for_games": "Atlas unloads the model only while a full-screen game runs."}
    lines = [said.get(choice, said["keep"])]
    if choice == "unload_idle" and priority == "speed":
        lines.append("You said speed matters most, so it stays loaded anyway.")
    power = _power_words()
    if power:
        lines.append("Measured right now (card, power, memory in use):\n" + power)
    lines.append("Which do you want? Say \"keep the model loaded\", \"unload the model when idle\" "
                 "or \"unload the model only for games\". For idle unloading, say \"unload the model "
                 "after 15 minutes\" to set how long.")
    return "\n".join(lines)


_WATCHER: dict = {}


def start_idle_watcher(every: float = 60.0) -> None:
    if _WATCHER:
        return

    def run():
        while not _WATCHER["stop"].wait(every):
            try:
                idle_tick()
            except Exception:                               # noqa: BLE001
                pass

    _WATCHER["stop"] = threading.Event()
    threading.Thread(target=run, name="jarvis-idle-unload", daemon=True).start()


# --------------------------------------------------------------------------
#   The routes
# --------------------------------------------------------------------------

def install(handler_cls, *, origin_ok, token_ok, read_body,
            deps: Optional[Deps] = None) -> str:
    """Wrap `handler_cls` with the two routes above, after the server's own
    origin and token checks. A paired phone may use both: the list is read-only
    and a removal does nothing until its card is approved, the same shape as
    install and switch."""
    start_idle_watcher()
    get0 = getattr(handler_cls, "do_GET", None)
    post0 = getattr(handler_cls, "do_POST", None)
    if getattr(post0, "_jarvis_model_disk", False):
        return "  models     disk view already on"

    def _allowed(handler) -> bool:
        try:
            if not origin_ok(handler):
                handler._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(handler):
                handler._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:                                   # noqa: BLE001
            handler._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def _route(handler) -> str:
        return urllib.parse.urlsplit(str(getattr(handler, "path", "") or "")).path.rstrip("/")

    def do_GET(self):
        if _route(self) != PATH_DISK:
            if get0 is None:
                return self._send(404, {"error": "that address is not an Atlas route"})
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = disk_view(deps)
        except Exception as exc:                            # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        if _route(self) == PATH_INSTALL and post0 is not None:
            # Only for a request the server's own checks would accept; any
            # other goes straight to them, unread.
            try:
                ours = bool(origin_ok(self)) and bool(token_ok(self))
            except Exception:                               # noqa: BLE001
                ours = False
            if ours:
                try:
                    raw = read_body(self) or b""
                except ValueError as exc:       # the server's own answer to it
                    return self._send(400, {"error": str(exc)})
                try:
                    ref = str(json.loads(raw or b"{}").get("ref") or "").strip()
                except Exception:                           # noqa: BLE001
                    ref = ""
                problem = download_problem(ref, deps) if ref else ""
                if problem:
                    return self._send(422, {"ok": False, "error": problem})
                _put_back(self, raw)
            return post0(self)
        if _route(self) != PATH_REMOVE:
            if post0 is None:
                return self._send(404, {"error": "that address is not an Atlas route"})
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:                                   # noqa: BLE001
            body = None
        if not isinstance(body, dict):
            return self._send(400, {"ok": False, "error": "expected a JSON object"})
        try:
            code, out = remove(body.get("refs") or body.get("ref"), deps=deps)
        except Exception as exc:                            # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    # Keep the markers of the wrappers underneath, so their own "already on"
    # checks still see themselves.
    do_GET.__dict__.update(getattr(get0, "__dict__", {}))
    do_POST.__dict__.update(getattr(post0, "__dict__", {}))
    do_GET._jarvis_model_disk = True
    do_POST._jarvis_model_disk = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "  models     disk view and removal ready at /api/models/disk and /api/models/remove"
