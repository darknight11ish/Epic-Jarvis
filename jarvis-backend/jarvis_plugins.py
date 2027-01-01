"""jarvis_plugins.py - drop-in modules: put a folder in, restart, the feature is on.

WHAT THIS IS FOR

Every optional Atlas feature arrives as two things: a module copied beside
`jarvis_hud.py`, and a patch that adds ONE line to `jarvis_hud.py` calling
that module's own `install()`. The module already wraps the Handler and
serves its own routes; the patch exists only to make that call.

This module makes the call instead, for every module in a folder. So a
feature whose only wiring was that one call no longer needs a patch at all:
drop its folder into `jarvis_plugins\\` beside `jarvis_hud.py`, restart
Atlas, and it is on. Take the folder out and it is off.

    jarvis_hud.py
    jarvis_news.py          <- the module this repository already ships
    jarvis_plugins\
        news\
            plugin.json     <- {"name": "news", "module": "jarvis_news", ...}
            README.md

`plugins/registry.json` in this repository lists which features this works
for, and why each of the others still needs its patch (a gate entry, or an
edit to the core's own code). `tools/gen_plugin_catalogue.py` writes it from
the patch stack itself.

HOW IT IS SWITCHED ON

`plugins/loader/plugin-loader.patch` adds one call at start-up, in the same
place and the same shape as every other feature's call:

    try:
        import jarvis_plugins
        print(jarvis_plugins.install(Handler, origin_ok=_origin_ok,
                                     token_ok=_token_ok, read_body=_read_body))
    except Exception as exc:
        ...

That patch is applied ONCE. After that, adding or removing a feature is a
folder, not a patch.

WHAT THIS DOES NOT DO

- It does not read, write or move any module file. The module itself is
  copied in by `scripts/apply-patches.ps1` exactly as before, and is never
  changed by this loader or by adding a folder.
- It does not approve anything, reach the network or start a program. It
  calls each module's own `install()` with the core's own three callbacks,
  which is precisely what the patch it replaces did.
- It does not weaken anything. A feature that also puts an entry in the
  approval gate's tables still needs its patch, and this loader does not
  invent those entries: a missing `_RISK` row would make an action skip
  Windows Hello, which is the safe side to stay on.

ONE RULE WORTH KNOWING

A folder in `jarvis_plugins\\` is code that runs inside the backend process
at start-up, with the same trust as `jarvis_hud.py` itself - anything that
could write that folder could already edit the backend. Two things follow,
and both are deliberate: the folder must sit beside `jarvis_hud.py` (a
`JARVIS_PLUGINS_DIR` pointing somewhere else is honoured only when it is an
absolute path that exists), and every load, skip and failure is printed in
the start-up banner so nothing arrives unnoticed.

PRIVATE PLUG-INS (2026-12-15)

A second folder is read too: `<settings folder>\\private\\plugins\\`, the
owner's own plug-ins that never go on GitHub (`jarvis_private_addons.py` says
where it is and why). Each one gets the same manifest rules as above and some
stricter ones, never fewer: its module file must sit inside its own folder and
is loaded from that file under a name of its own (so it can never stand in for
a module Atlas ships, and it never touches `sys.path`); a folder that leads out
of the private folder through a link is refused; a name that is already a
plug-in beside `jarvis_hud.py` is refused; and private ones are installed
FIRST, innermost, so a shipped plug-in always answers its own routes before a
private one can. The banner marks each one private. With
`jarvis_private_addons.py` absent, no private folder is read at all.

Since 2026-12-25 a private plug-in does not load until the owner has approved
its exact files on a card ("turn the <name> plugin on"). The fingerprint of
those files is kept in the settings folder; a changed, added or removed file
stops it loading until approved again. That stops a silent swap. It does not
limit what approved code can do, and code it imports from elsewhere is not
covered.

Standard library only. No network, no subprocess. The one file written is the
approvals list above, and only `approve_private()` writes it.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import sys
from pathlib import Path

#: The folder, beside `jarvis_hud.py`, that drop-in modules live in.
DIR_NAME = "jarvis_plugins"

#: Set this to use a different folder. It must be an absolute path.
DIR_ENV = "JARVIS_PLUGINS_DIR"

#: The three callbacks the core hands every install(), unchanged.
CTX_KEYS = ("origin_ok", "token_ok", "read_body")

#: The number a folder is sorted by when it states no usable one: it is placed
#: after every folder that does, and ties are broken by name.
ORDER_SENTINEL = 10_000

_ARMED = False
_STATE: dict = {"loaded": [], "skipped": [], "failed": [], "dir": None}


def _order_of(entry: dict) -> int:
    """The number to sort one discovered folder by.

    READ THE VALUE, THEN DEFAULT - never `entry.get("stack_order", ORDER_SENTINEL)`.
    `dict.get` uses its default only when the key is ABSENT, so a manifest that
    says `"stack_order": null` returned None, the default never applied, and
    `sorted()` raised `TypeError: '<' not supported between instances of
    'NoneType' and 'int'` - out of `discover()`, out of `install()`, and the
    whole backend failed to start over one bad manifest (found 2026-10-15 by
    backend/test_plugin_stack_order.py; latent, because no folder shipped that
    way). A value that is present but is not a whole number now takes the same
    path as one that is missing. A bool is not a whole number here: `true` is
    an `int` in Python and would otherwise sort as 1.
    """
    value = entry.get("stack_order")
    if isinstance(value, bool) or not isinstance(value, int):
        return ORDER_SENTINEL
    return value


def plugins_dir(here: Path | None = None) -> Path:
    """Where drop-in modules are looked for: beside this file by default."""
    override = os.environ.get(DIR_ENV, "").strip()
    if override:
        p = Path(override)
        if p.is_absolute():
            return p
        # A relative override is refused on purpose: the folder must be the
        # one next to jarvis_hud.py, not wherever the process happens to be.
    base = here if here is not None else Path(__file__).resolve().parent
    return base / DIR_NAME


def discover(folder: Path | None = None) -> list:
    """Every drop-in module in the folder, in the order the patch stack had
    them (so the wrapping order, and therefore the route precedence, is the
    same as it was when each was a patch).

    A folder with no readable `plugin.json`, or one naming nothing, is
    skipped and named in `status()` - never guessed at."""
    folder = folder or plugins_dir()
    found = []
    if not folder.is_dir():
        return found
    for child in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir() or child.name.startswith((".", "_")):
            continue
        found.append(_read_folder(child))
    found.sort(key=lambda e: (_order_of(e), str(e.get("name", ""))))
    return found


def _read_folder(child: Path) -> dict:
    """One plug-in folder's manifest, or an entry carrying the reason it
    cannot be one. The same rules for both folders, written once."""
    manifest = child / "plugin.json"
    if not manifest.is_file():
        return {"name": child.name, "dir": child, "error": "no plugin.json in the folder"}
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"name": child.name, "dir": child,
                "error": f"plugin.json will not parse ({type(exc).__name__})"}
    if not isinstance(data, dict):
        return {"name": child.name, "dir": child, "error": "plugin.json is not an object"}
    entry = dict(data)
    entry.setdefault("name", child.name)
    entry["dir"] = child
    if not entry.get("module"):
        entry["error"] = "plugin.json names no module"
    if (child / "disabled").exists() or entry.get("enabled") is False:
        entry["disabled"] = True
    return entry


# --------------------------------------------------------------------------
#   The private folder (2026-12-15) - see the module docstring
# --------------------------------------------------------------------------

def _plain_module_name(name: str) -> bool:
    """A private plug-in's module is one plain Python name: ASCII, no dots,
    no package, at most 64 characters."""
    return bool(name) and len(name) <= 64 and name.isascii() and name.isidentifier()

#: The name a private module is loaded under, so it can never be mistaken for
#: (or replace) a module Atlas ships, whatever the manifest calls it.
PRIVATE_PREFIX = "jarvis_private_plugin_"


def private_plugins_dir() -> Path | None:
    """`<settings folder>/private/plugins`, or None when the module that
    says where that is is not beside this file (then nothing private loads)."""
    try:
        import jarvis_private_addons
        return Path(jarvis_private_addons.plugins_dir())
    except Exception:                                   # noqa: BLE001
        return None


def _inside(root: Path, path: Path) -> bool:
    try:
        root, path = root.resolve(), path.resolve()
    except OSError:
        return False
    return path == root or root in path.parents


def discover_private(folder: Path | None = None, shipped: list | None = None) -> list:
    """Every plug-in in the private folder, each marked `private`, with the
    stricter rules the module docstring lists. `shipped` is what `discover()`
    found beside jarvis_hud.py, for the name check."""
    folder = folder if folder is not None else private_plugins_dir()
    found: list = []
    if folder is None or not folder.is_dir():
        return found
    if shipped is None:
        try:
            shipped = discover()
        except Exception:                               # noqa: BLE001
            shipped = []
    taken = {str(e.get("name", "")).lower() for e in shipped}
    taken |= {Path(str(e.get("dir", ""))).name.lower() for e in shipped if e.get("dir")}
    modules: set = set()
    for child in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir() or child.name.startswith((".", "_")):
            continue
        if not _inside(folder, child):
            found.append({"name": child.name, "dir": child, "private": True,
                          "error": "the folder leads out of the private folder, so "
                                   "it is not loaded"})
            continue
        entry = _read_folder(child)
        entry["private"] = True
        name = str(entry.get("name", child.name))
        if entry.get("error"):
            found.append(entry)
            continue
        module = str(entry.get("module") or "")
        if not _plain_module_name(module):
            entry["error"] = "plugin.json's module must be one plain Python name"
        elif name.lower() in taken or child.name.lower() in taken:
            entry["error"] = (f"a plug-in called {name} already comes with Atlas, so "
                              f"the private one is not loaded - rename it")
        elif module.lower() in modules:
            entry["error"] = f"another private plug-in already uses the module {module}"
        else:
            source = child / f"{module}.py"
            if not source.is_file() or not _inside(child, source):
                entry["error"] = (f"{module}.py is not in the plug-in's own folder - "
                                  f"a private plug-in runs only the file beside its "
                                  f"plugin.json")
            else:
                entry["file"] = source
                modules.add(module.lower())
        found.append(entry)
    found.sort(key=lambda e: (_order_of(e), str(e.get("name", ""))))
    return found


# --------------------------------------------------------------------------
#   Your own code runs only as the files you approved (2026-12-25)
# --------------------------------------------------------------------------

APPROVALS_NAME = "private-plugins-approved.json"

#: A folder bigger than this is not fingerprinted, so it does not load.
FINGERPRINT_MAX_FILES = 500
FINGERPRINT_MAX_BYTES = 20 * 1024 * 1024


def approvals_path() -> Path | None:
    """The approvals list, in the settings folder; None without the module that
    says where that is (then nothing private loads anyway)."""
    try:
        import jarvis_private_addons
        return Path(jarvis_private_addons.config_dir()) / APPROVALS_NAME
    except Exception:                                   # noqa: BLE001
        return None


def private_files(folder: Path) -> dict:
    """{relative name: bytes} of every file in one private plug-in's folder,
    leaving out compiled caches and the off marker. Raises OSError when the
    folder cannot be read whole or is too big: never a partial fingerprint."""
    folder = Path(folder)
    out: dict = {}
    size = 0

    def _fail(exc):
        raise exc

    for here, dirs, files in os.walk(folder, onerror=_fail):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for d in dirs:
            if (Path(here) / d).is_symlink():
                raise OSError("a linked folder inside the plug-in")
        for f in sorted(files):
            path = Path(here) / f
            rel = path.relative_to(folder).as_posix()
            if rel == "disabled" or f.endswith(".pyc"):
                continue
            data = path.read_bytes()
            size += len(data)
            out[rel] = data
            if len(out) > FINGERPRINT_MAX_FILES or size > FINGERPRINT_MAX_BYTES:
                raise OSError("the plug-in folder is too big to check")
    return out


def fingerprint(files: dict) -> str:
    """One SHA-256 over every file's name and content."""
    h = hashlib.sha256()
    for rel in sorted(files):
        h.update(rel.encode("utf-8", "surrogateescape") + b"\0")
        h.update(hashlib.sha256(files[rel]).digest())
    return h.hexdigest()


def _approvals() -> dict:
    """{plug-in folder name: fingerprint}. Missing or unreadable is empty, so
    nothing loads on a damaged list."""
    path = approvals_path()
    if path is None:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def is_approved(folder: Path, files: dict | None = None) -> bool:
    try:
        files = private_files(folder) if files is None else files
    except OSError:
        return False
    return _approvals().get(Path(folder).name) == fingerprint(files)


def approve_private(folder: Path, expected: str) -> None:
    """Record the owner's yes for exactly the files the card showed. Call only
    after that yes. Raises ValueError when the files have changed since."""
    folder = Path(folder)
    if fingerprint(private_files(folder)) != expected:
        raise ValueError("the files changed after the card was shown")
    path = approvals_path()
    if path is None:
        raise OSError("there is no settings folder to keep the approval in")
    data = _approvals()
    data[Path(folder).name] = expected
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def _load_private(entry: dict):
    """Run a private plug-in's approved file under its own name. The source is
    compiled from the very bytes that were fingerprinted, never from a cached
    .pyc or a second read."""
    key = PRIVATE_PREFIX + str(entry["module"])
    if key in sys.modules:
        return sys.modules[key]
    folder = Path(entry["dir"])
    files = private_files(folder)
    if not is_approved(folder, files):
        raise PermissionError("not approved")
    source = files[Path(entry["file"]).relative_to(folder).as_posix()]
    module = type(sys)(key)
    module.__file__ = str(entry["file"])
    sys.modules[key] = module
    try:
        exec(compile(source, str(entry["file"]), "exec"), module.__dict__)
    except BaseException:
        sys.modules.pop(key, None)
        raise
    return module


def _install_one(entry: dict, ctx: dict) -> str:
    """Call the module's own install(), exactly as its patch did."""
    module = (_load_private(entry) if entry.get("private")
              else importlib.import_module(entry["module"]))
    install = getattr(module, "install", None)
    if not callable(install):
        raise AttributeError(f"{entry['module']} has no install()")
    if entry.get("install") == "none":
        line = install()
    else:
        line = install(ctx["handler_cls"], origin_ok=ctx["origin_ok"],
                       token_ok=ctx["token_ok"], read_body=ctx["read_body"])
    return line if isinstance(line, str) else f"{entry['name']} installed"


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls` with every drop-in module in the folder.

    Same shape as every other module's install(): the core passes its own
    Handler and its own three checks, and this returns the lines the
    start-up banner prints. A module that fails is named and skipped; the
    others still load, and Atlas still starts."""
    global _ARMED
    ctx = {"handler_cls": handler_cls, "origin_ok": origin_ok,
           "token_ok": token_ok, "read_body": read_body}
    folder = plugins_dir()
    _STATE["dir"] = str(folder)

    entries = discover(folder)
    private = discover_private(shipped=entries)
    pdir = private_plugins_dir()
    _STATE["private_dir"] = str(pdir) if pdir is not None else None
    _STATE["private"] = [str(e.get("name")) for e in private]
    if not entries and not private:
        _ARMED = True
        _STATE["loaded"] = []
        return (f"  plugins    none - put a folder in {folder} to add a module\n"
                f"             (nothing to do if you meant to have no drop-in modules)")

    lines = []
    loaded, skipped, failed = [], [], []
    # Private ones FIRST: installed innermost, so every shipped plug-in still
    # answers its own routes before a private one sees the request.
    for entry in private + entries:
        name = str(entry.get("name"))
        # The banner says which are private; the lists keep the plain name.
        label = name + (" (private)" if entry.get("private") else "")
        if entry.get("error"):
            failed.append((name, entry["error"], label))
            continue
        if entry.get("disabled"):
            skipped.append((name, "switched off (disabled marker)", label))
            continue
        if entry.get("private") and not is_approved(Path(entry["dir"])):
            skipped.append((name, f"not approved yet, or its files changed - say "
                                  f"\"turn the {name} plugin on\"", label))
            continue
        try:
            line = _install_one(entry, ctx)
        except Exception as exc:
            failed.append((name, f"{type(exc).__name__}: {exc}", label))
            continue
        loaded.append(name)
        lines.append(f"  plugins      {label:<10} {line.strip()}")

    on = len(loaded)
    off = len(skipped) + len(failed)
    head = (f"  plugins    drop-in modules: {on} on"
            + (f", {off} not" if off else "")
            + f"  ({folder})")
    if private:
        head += f"\n  plugins    private plug-ins: {len(private)}  ({pdir})"
    for _name, why, label in skipped:
        lines.append(f"  plugins      {label:<10} off - {why}")
    for _name, why, label in failed:
        lines.append(f"  plugins      {label:<10} NOT ON - {why}")

    _STATE["loaded"] = loaded
    _STATE["skipped"] = [n for n, _w, _l in skipped]
    _STATE["failed"] = [{"name": n, "why": w} for n, w, _l in failed]
    _ARMED = True
    return "\n".join([head] + lines)


# --------------------------------------------------------------------------
#   Off means off for chat and the AI model too (2026-12-25)
# --------------------------------------------------------------------------
# A `disabled` marker used to stop only the folder's install() - its web
# addresses - while chat sentences and the model's tools went on using the same
# module file. The add-ons below have tools or sentences that are theirs alone,
# so those are hidden the moment the folder is switched off, without a restart.
# An add-on NOT in this table is not fenced off that way, and nothing may say it
# is. Parts Atlas's own protections lean on (protected items, locks, receipts,
# trash, the voice print, the documents reader ...) are left out on purpose:
# hiding them could weaken a check, and switching off never may.
OFF_HIDES: dict = {
    "android-builder": {"tools": ("android_app",),
                        "intents": ("android_build_install", "android_capability",
                                    "android_howto", "android_needs")},
    "call-notes": {"intents": ("call_record", "meeting_record")},
    "coaching": {"intents": ("coaching_pause", "coaching_resume", "coaching_set",
                             "coaching_status")},
    "day-counters": {"intents": ("day_counter",)},
    "goals": {"tools": ("goals_list", "goal_add", "goal_progress", "goal_done"),
              "intents": ("goal_about", "goal_accept", "goal_add",
                          "goal_capability", "goal_list", "goal_state",
                          "goal_stop", "goal_update")},
    "google-tasks": {"intents": ("gtasks",)},
    "handsfree": {"tools": ("send_text_message", "send_text_to_many")},
    "loose-ends": {"intents": ("loose_ends", "loose_ends_read")},
    "media": {"intents": ("media_pause", "media_play", "media_next",
                          "media_previous", "media_now", "play_queue")},
    "mood": {"intents": ("mood_phrase",)},
    "news": {"intents": ("news_add", "news_list", "news_read", "news_remove")},
    "product-check": {"tools": ("product_check",)},
    "quiz": {"tools": ("quiz_me",), "intents": ("quiz_answer",)},
    "quotes": {"intents": ("quote_cancel", "quote_list", "quote_now",
                           "quote_plan", "quote_set")},
    "retirement": {"tools": ("retirement_whatif",)},
    "send-file": {"tools": ("send_file_to_phone",), "intents": ("send_file",)},
    "spending": {"tools": ("my_spending",)},
    "trackers": {"intents": ("tracker_phrase",)},
    "workout": {"intents": ("workout_ideas", "workout_log", "workout_phrase",
                            "workout_progress")},
}


def is_switched_off(name: str, folder: Path | None = None) -> bool:
    """Is the drop-in folder of this name switched off right now? Read from
    disk each time. No folder at all is not "off": a feature wired by its old
    patch has no folder to switch."""
    try:
        child = (folder or plugins_dir()) / name
        if not child.is_dir():
            return False
        return bool(_read_folder(child).get("disabled"))
    except OSError:
        return False


def off_tools(folder: Path | None = None) -> set:
    """The model tool names that belong to switched-off add-ons."""
    out: set = set()
    for name, what in OFF_HIDES.items():
        if what.get("tools") and is_switched_off(name, folder):
            out.update(what["tools"])
    return out


def off_owner_of(intent: str, folder: Path | None = None) -> str:
    """The switched-off add-on a chat sentence belongs to, or ""."""
    for name, what in OFF_HIDES.items():
        if intent in what.get("intents", ()) and is_switched_off(name, folder):
            return name
    return ""


def status() -> dict:
    """What the last install() did - for the self test and the suites."""
    return {"armed": _ARMED, "dir": _STATE["dir"],
            "loaded": list(_STATE["loaded"]),
            "skipped": list(_STATE["skipped"]),
            "failed": list(_STATE["failed"]),
            "private_dir": _STATE.get("private_dir"),
            "private": list(_STATE.get("private") or [])}


def available(folder: Path | None = None) -> list:
    """Names of the drop-in modules in the folder, without installing any."""
    out = []
    for entry in discover(folder):
        if entry.get("error"):
            out.append({"name": entry.get("name"), "ok": False, "why": entry["error"]})
            continue
        out.append({
            "name": entry.get("name"),
            "ok": True,
            "module": entry.get("module"),
            "summary": entry.get("summary", ""),
            "disabled": bool(entry.get("disabled")),
        })
    return out


def available_private(folder: Path | None = None) -> list:
    """The private plug-ins, without installing any - the same shape as
    `available()`, each row marked `private`."""
    out = []
    for entry in discover_private(folder):
        row = {"name": entry.get("name"), "private": True,
               "ok": not entry.get("error")}
        if entry.get("error"):
            row["why"] = entry["error"]
        else:
            row.update({"module": entry.get("module"),
                        "summary": entry.get("summary", ""),
                        "disabled": bool(entry.get("disabled"))})
        out.append(row)
    return out


def _reset_for_tests() -> None:
    global _ARMED
    _ARMED = False
    _STATE.update({"loaded": [], "skipped": [], "failed": [], "dir": None,
                   "private_dir": None, "private": []})
    for name in [n for n in sys.modules
                 if n.startswith(("_plugintest_", PRIVATE_PREFIX))]:
        del sys.modules[name]
