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

import json
import os
import shutil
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


def _real_store() -> Optional[Path]:
    """Ollama's model folder, or None when there is none to be found."""
    raw = os.environ.get("OLLAMA_MODELS", "").strip() or _user_env("OLLAMA_MODELS")
    path = Path(raw) if raw else Path.home() / ".ollama" / "models"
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
    return {"rows": rows, "freed": freed, "exact": exact, "losing": losing,
            "store": got["store"]}, ""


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
    where = f" on {store.drive or store.anchor}" if store else ""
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


def _gate_check(deps: Deps, detail: dict, prompt: str):
    if deps.gate is not None:
        return deps.gate(ACTION, detail=detail, prompt=prompt)
    try:
        import jarvis_gate
    except Exception as exc:                                # pragma: no cover
        class _No:
            allowed, tier, reason = False, "unknown", f"the approval gate is not here ({exc})"
        return _No()
    return jarvis_gate.check(ACTION, detail=detail, prompt=prompt)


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
        return _finish("done" if done and not failed else "failed", refs, said, deps)
    except Exception as exc:                                # noqa: BLE001
        return _finish("failed", refs, f"Nothing more was removed ({type(exc).__name__}).",
                       deps)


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
#   The routes
# --------------------------------------------------------------------------

def install(handler_cls, *, origin_ok, token_ok, read_body,
            deps: Optional[Deps] = None) -> str:
    """Wrap `handler_cls` with the two routes above, after the server's own
    origin and token checks. A paired phone may use both: the list is read-only
    and a removal does nothing until its card is approved, the same shape as
    install and switch."""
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
