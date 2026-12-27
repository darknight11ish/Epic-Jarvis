"""jarvis_addon_check.py - "is this add-on safe, and will it work in Atlas?"

THE OWNER'S ASK (2026-12-26)
"can we build a feature that allows atlas to check a skill, plug in, or other
similar term for these things for safety (like from hermes or openclaw), make
sure it fully works in atlas and doesnt violate the core program, and fully
optomize it for atlas?" Asked how far Atlas should change a downloaded add-on,
they picked FIXED RULES: swap in Atlas's tool names, leave code files out, say
what will not work. No AI rewrites anything.

WHAT IT DOES
  check   read one add-on (a .zip or folder on this PC, or a `clawhub:` /
          `hermes:` name) and answer in plain words: looks OK, be careful, or
          do not add it. Code in it is READ for danger and never run. A local
          check writes nothing; a market name goes through
          jarvis_skill_import.check(), with that module's own download card.
  adapt   what the market import installs: the same skill with its code and
          unreadable files left out and other apps' tool names swapped for
          Atlas's, by the fixed table below. jarvis_skill_import.check() calls
          it, so the bytes the card shows are the bytes that are installed.
  add     install a checked market skill through the existing door (its own
          card, turned off).

WHAT IT CANNOT DO
A scan looks for known shapes. A harmful instruction written as ordinary,
polite words passes it, which is why installing still asks and a skill still
arrives turned off. Code plug-ins cannot run in Atlas at all.

It runs nothing, asks no model, and opens no connection of its own.
Standard library only.
"""
from __future__ import annotations

import io
import os
import re
import threading
import zipfile
from pathlib import Path
from typing import Any, Optional

LIMIT_LINE = ("A check looks for known tricks. It cannot catch every one, "
              "especially one written in polite, ordinary words.")

HEADLINES = {"ok": "No problems found", "careful": "Be careful",
             "dont": "Don't add it"}

MAX_FILES = 200
MAX_BYTES = 5 * 1024 * 1024
MAX_SCAN = 256 * 1024

#: Programs that are already built, so there is no text to read in them.
COMPILED = frozenset({
    ".exe", ".dll", ".msi", ".scr", ".cpl", ".com", ".so", ".dylib", ".bin",
    ".apk", ".dex", ".elf", ".jar", ".class", ".war", ".wasm", ".pyc", ".pyo",
    ".pyd", ".dmg", ".pkg"})

#: Files a code plug-in (not a skill) is known by.
PLUGIN_MARKS = frozenset({"plugin.json", "plugin.yaml", "plugin.yml",
                          "openclaw.plugin.json", "package.json",
                          "__init__.py"})

# --------------------------------------------------------------------------
#   The fixed table: what OpenClaw and Hermes call a tool, what Atlas calls it
#   (names read from docs.openclaw.ai/tools and the Hermes tools reference,
#   2026-12-26)
# --------------------------------------------------------------------------

#: Distinctive names, swapped wherever they stand on their own.
SWAPS = {
    "web_fetch": "read_web_page",
    "web_extract": "read_web_page",
    "read_file": "file_read",
    "search_files": "my_files",
    "session_search": "conversation_find",
    "memory_get": "memory_search",
    "vision_analyze": "picture_look",
}

#: Everyday words. Swapped only when written as a tool: `like this`.
QUOTED_SWAPS = {"browser": "browser_control", "message": "send_message"}

#: Tools Atlas has no safe match for. Left as written and said out loud.
NO_MATCH = {
    "terminal": "run commands on the PC", "exec": "run commands on the PC",
    "process": "run programs in the background",
    "execute_code": "run its own code", "code_execution": "run its own code",
    "process_manage": "run programs in the background",
    "write_file": "write files", "patch": "change files",
    "apply_patch": "change files", "write": "write files",
    "edit": "change files", "delegate_task": "start helper agents",
    "cron": "schedule its own jobs", "cronjob_manage": "schedule its own jobs",
    "image_generate": "make pictures", "video_generate": "make videos",
    "text_to_speech": "make sound files", "x_search": "search X",
    "canvas": "draw on OpenClaw's canvas", "nodes": "use OpenClaw's nodes",
    "gateway": "control OpenClaw itself",
}


def _swap_quoted(name: str) -> "re.Pattern":
    return re.compile(r"`" + re.escape(name) + r"`")


def _swap_bare(name: str) -> "re.Pattern":
    # Not inside a path, a web address or a longer word.
    return re.compile(r"(?<![\w/.\-])" + re.escape(name)
                      + r"(?![\w/\-])(?!\.\w)")


def translate(text: str) -> tuple:
    """(text with Atlas's tool names, {old: new} swapped, {old: what} unmatched)."""
    swapped: dict = {}
    for old, new in SWAPS.items():
        text, n = _swap_bare(old).subn(new, text)
        if n:
            swapped[old] = new
    for old, new in QUOTED_SWAPS.items():
        text, n = _swap_quoted(old).subn("`" + new + "`", text)
        if n:
            swapped[old] = new
    unmatched: dict = {}
    for old, what in NO_MATCH.items():
        # Underscored names are unmistakable; single words only when quoted.
        rx = _swap_bare(old) if "_" in old else _swap_quoted(old)
        if rx.search(text):
            unmatched[old] = what
    return text, swapped, unmatched


# --------------------------------------------------------------------------
#   Reading the files of one add-on
# --------------------------------------------------------------------------

def _mod(name: str):
    try:
        return __import__(name)
    except Exception:                                   # noqa: BLE001
        return None


def _safe_name(rel: str) -> str:
    """A file name fit to print. The name is the add-on's own words."""
    base = str(rel).replace("\\", "/").rsplit("/", 1)[-1]
    return base if re.match(r"^[A-Za-z0-9._\-]{1,60}$", base) else "a file"


def files_of_zip(data: bytes) -> tuple:
    """({path: bytes}, "") or (None, why not). Nothing is unpacked to disk."""
    packs = _mod("jarvis_packs")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except (OSError, zipfile.BadZipFile):
        return None, "that .zip cannot be opened"
    files: dict = {}
    total = 0
    try:
        with archive:
            for info in archive.infolist():
                name = str(info.filename or "").replace("\\", "/")
                if not name or name.endswith("/") or name.startswith("__MACOSX/"):
                    continue
                parts = name.split("/")
                if name.startswith("/") or ":" in name or ".." in parts:
                    return None, "it holds a file that points outside itself"
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    return None, "it holds a link, not only plain files"
                if packs is not None:
                    clean, problem = packs._plain_member(name)
                    if problem:
                        return None, "it holds a file with a disguised name"
                    name = clean
                total += int(info.file_size or 0)
                if len(files) >= MAX_FILES or total > MAX_BYTES:
                    return None, "it is far bigger than a skill should be"
                files[name] = archive.read(info)
    except (OSError, zipfile.BadZipFile, RuntimeError):
        return None, "that .zip cannot be read"
    return files, ""


def files_of_folder(folder: Path) -> tuple:
    """({path: bytes}, "") or (None, why not). Links are refused, never followed."""
    packs = _mod("jarvis_packs")
    if packs is None:
        return None, "the scanner is not beside this file"
    if packs.links_in(folder):
        return None, "it holds a shortcut to somewhere else on this PC"
    files: dict = {}
    total = 0
    for here, dirs, names in os.walk(folder, followlinks=False):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__",
                                                "node_modules")]
        for n in names:
            full = Path(here) / n
            try:
                total += full.stat().st_size
                if len(files) >= MAX_FILES or total > MAX_BYTES:
                    return None, "it is far bigger than a skill should be"
                files[full.relative_to(folder).as_posix()] = full.read_bytes()
            except OSError:
                return None, "one of its files cannot be read"
    return files, ""


def _findings(sk, hub, text: str) -> list:
    out = [f.as_dict() for f in sk.scan_text(text, "file")]
    if hub is not None:
        out += list(hub.extra_findings(text, where="file"))
    return out


# --------------------------------------------------------------------------
#   The report and the adapted copy
# --------------------------------------------------------------------------

def _report(verdict: str, reasons: list, *, name: str = "", left_out=(),
            swapped=(), wont=()) -> dict:
    lines = [HEADLINES[verdict] + (f": {name}" if name else "") + "."]
    for title, rows in (("Why", reasons), ("Left out (never run)", left_out),
                        ("Tool names changed for Atlas", swapped),
                        ("Won't work in Atlas", wont)):
        rows = list(rows)
        if rows:
            lines.append("")
            lines.append(title + ":")
            lines += [f"- {r}" for r in rows[:8]]
            if len(rows) > 8:
                lines.append(f"- and {len(rows) - 8} more")
    lines += ["", LIMIT_LINE]
    return {"verdict": verdict, "headline": HEADLINES[verdict], "name": name,
            "reasons": list(reasons), "left_out": list(left_out),
            "swapped": list(swapped), "wont_work": list(wont),
            "words": "\n".join(lines)}


def adapt(files: dict) -> tuple:
    """(report, adapted files). Adapted files is {} when the answer is "dont"."""
    sk, hub = _mod("jarvis_skills"), _mod("jarvis_skill_hub")
    packs, menu = _mod("jarvis_packs"), _mod("jarvis_skill_menu")
    if sk is None or packs is None:
        return _report("dont", ["Atlas's scanner is missing, so nothing was "
                                "checked"]), {}
    bad: list = []
    warns: list = []
    left: list = []
    kept: dict = {}
    scripts = 0

    def judge(found: list, where: str) -> None:
        for f in found:
            line = f"{where}: {f.get('message')}"
            if f.get("severity") == "block" and line not in bad:
                bad.append(line)
            elif f.get("severity") == "warn" and line not in warns:
                warns.append(line)

    for rel, data in sorted(files.items()):
        shown = _safe_name(rel)
        suffix = Path(rel.rstrip(" .")).suffix.lower()
        if suffix in COMPILED:
            bad.append(f"{shown}: it is a ready-built program, which cannot be "
                       "read")
            continue
        is_text = b"\0" not in data[:65536]
        # A script by its name, its folder or its first line.
        if (packs._is_code(rel) or "scripts" in rel.split("/")[:-1]
                or data[:2] == b"#!"):
            scripts += 1
            left.append(shown)
            if not is_text or len(data) > MAX_SCAN:
                bad.append(f"{shown}: code too big or too odd to read")
                continue
            judge(_findings(sk, hub, data.decode("utf-8", "replace")), shown)
            continue
        if not is_text:
            left.append(shown)
            continue
        if len(data) > MAX_SCAN:
            warns.append(f"{shown}: too big to check, so it was left out")
            left.append(shown)
            continue
        judge(_findings(sk, hub, data.decode("utf-8", "replace")), shown)
        kept[rel] = data

    skills = [r for r in files if r.rsplit("/", 1)[-1] == "SKILL.md"]
    if len(skills) != 1 or skills[0] not in kept:
        plug = any(r.rsplit("/", 1)[-1] in PLUGIN_MARKS for r in files)
        why = ("this is a plug-in made of code, and Atlas cannot run those"
               if plug and not skills else
               "it must hold exactly one SKILL.md (the file a skill is)")
        return _report("dont", bad + [why[0].upper() + why[1:]],
                       left_out=left), {}

    header = {}
    text = kept[skills[0]].decode("utf-8", "replace")
    try:
        header, _body = sk._parse_frontmatter(text)
    except Exception:                                   # noqa: BLE001
        header = {}
    name = str((header or {}).get("name") or "")
    name = name if re.match(r"^[a-z0-9][a-z0-9-]{0,63}$", name) else ""

    swapped: dict = {}
    unmatched: dict = {}
    for rel in list(kept):
        if not rel.lower().endswith((".md", ".markdown", ".txt")):
            continue
        old = kept[rel].decode("utf-8", "replace")
        head = ""
        if old.startswith("---"):
            end = old.find("\n---", 3)
            if end >= 0:
                head, old = old[:end + 4], old[end + 4:]
        new, s, u = translate(old)
        swapped.update(s)
        unmatched.update(u)
        kept[rel] = (head + new).encode("utf-8")

    wont = [f"Steps that need to {what} (the tool '{tool}')"
            for tool, what in sorted(unmatched.items())]
    if menu is not None:
        needs = menu.skill_needs(header or {}, scripts=scripts)
        if needs.get("wont_work"):
            wont.append(needs["wont_work"])
    elif scripts:
        wont.append("The steps that use its code files")

    swaps = [f"{a} is now {b}" for a, b in sorted(swapped.items())]
    if bad:
        return _report("dont", bad, name=name, left_out=left), {}
    if left or wont:
        notes = []
        if left:
            notes.append("These files were left out and cannot be used: "
                         + ", ".join(left[:8]) + ".")
        if unmatched:
            notes.append("Atlas has no tool for: "
                         + "; ".join(sorted(set(unmatched.values()))) + ".")
        if notes:
            body = kept[skills[0]].decode("utf-8", "replace").rstrip()
            kept[skills[0]] = (body + "\n\n## In Atlas\n" + "\n".join(notes)
                               + "\n").encode("utf-8")
    verdict = "careful" if (warns or left or wont) else "ok"
    return _report(verdict, warns, name=name, left_out=left, swapped=swaps,
                   wont=wont), kept


def adapt_zip(data: bytes) -> tuple:
    """(report, adapted .zip bytes or b"")."""
    files, why = files_of_zip(data)
    if files is None:
        return _report("dont", [why[0].upper() + why[1:]]), b""
    report, kept = adapt(files)
    if not kept:
        return report, b""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, body in sorted(kept.items()):
            # A fixed date, so the same download always makes the same bytes.
            z.writestr(zipfile.ZipInfo(rel, date_time=(1980, 1, 1, 0, 0, 0)), body)
    return report, out.getvalue()


# --------------------------------------------------------------------------
#   The two doors the apps use
# --------------------------------------------------------------------------

def check_local(source: str) -> dict:
    """A .zip or folder on this PC. Writes nothing, asks nobody."""
    path = Path(os.path.expanduser(str(source or "").strip().strip('"')))
    if path.is_dir():
        files, why = files_of_folder(path)
    elif path.is_file() and path.suffix.lower() == ".zip":
        if path.stat().st_size > MAX_BYTES:
            files, why = None, "it is far bigger than a skill should be"
        else:
            files, why = files_of_zip(path.read_bytes())
    else:
        return {"ok": False, "can_add": False,
                "words": ("Type clawhub:name or hermes:name, or choose a "
                          "folder or .zip on the PC.")}
    if files is None:
        report = _report("dont", [why[0].upper() + why[1:]])
    else:
        report, _kept = adapt(files)
    return {"ok": True, "can_add": False, **report}


def _check_market(source: str) -> dict:
    imp = _mod("jarvis_skill_import")
    got = imp.check(source)
    fit = got.get("fit") or {}
    if not fit:
        return {"ok": False, "can_add": False,
                "words": str(got.get("error") or "Nothing was checked.")}
    ok = bool(got.get("ok"))
    words = str(fit.get("words") or "")
    if not ok and got.get("error"):
        words += "\n\n" + str(got["error"])
    return {"ok": True, **fit, "words": words, "can_add": ok,
            "source": str(got.get("skill") or source)}


def _add(source: str) -> dict:
    # The button sits under the check's own words, warnings included, so
    # pressing it is the "I have read them" the skill library asks for. The
    # card still has to be approved.
    out = _mod("jarvis_skill_import").install(source, accept_warnings=True)
    done = bool(out.get("installed"))
    return {"ok": done, "can_add": False,
            "words": ("Added, and turned off. Turn it on in the list of skills "
                      "when you want it." if done else
                      "Not added: " + str(out.get("error") or out.get("reason")
                                          or "the card was not approved"))}


_LOCK = threading.Lock()
_JOB: dict = {"state": "idle", "result": {}}


def status() -> dict:
    with _LOCK:
        return {"state": _JOB["state"], **_JOB["result"]}


def _start(work, source: str) -> tuple:
    """Run `work` in the background: its card may wait a long time."""
    with _LOCK:
        if _JOB["state"] == "working":
            return 409, {"ok": False, "state": "working",
                         "words": "Still busy with the last one.", "error": "Still busy with the last one."}
        _JOB.update(state="working", result={})

    def run() -> None:
        try:
            out = work(source)
        except Exception as exc:                        # noqa: BLE001
            out = {"ok": False, "can_add": False,
                   "words": f"It could not finish ({type(exc).__name__}). "
                            "Nothing was added."}
        with _LOCK:
            _JOB.update(state="done", result=out)

    threading.Thread(target=run, daemon=True, name="addon-check").start()
    return 202, {"ok": True, "state": "working",
                 "words": "Waiting. Approve the card when it appears."}


def request(body: Any) -> tuple:
    """POST /api/skills/check: {"source": ...} or {"source": ..., "add": true}."""
    body = body if isinstance(body, dict) else {}
    source = str(body.get("source") or "").strip()
    if not source or len(source) > 500:
        return 400, {"ok": False, "words": "Name one add-on to check.", "error": "Name one add-on to check."}
    try:
        import jarvis_skill_import as imp
    except Exception:                                   # noqa: BLE001
        imp = None
    market = bool(imp is not None and imp.looks_like_ref(source))
    if body.get("add") is True:
        if not market:
            why = "Use the install buttons for a folder or .zip on this PC."
            return 400, {"ok": False, "words": why, "error": why}
        return _start(_add, source)
    if market:
        return _start(_check_market, source)
    out = {"state": "done", **check_local(source)}
    with _LOCK:
        if _JOB["state"] != "working":
            _JOB.update(state="done", result=out)
    return 200, out
