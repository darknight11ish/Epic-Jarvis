"""jarvis_private_addons.py - your own skills, plug-ins and other files that
Atlas keeps on this PC and backs up, and that never go on GitHub.

WHY IT EXISTS (the owner, 2026-12-15): "what about adding plug ins or
integrating skills or other work and atlas backs it up in its own backups but
it doesn't get put into GitHub? There are things I would like to add at Atlas
in the atlas program itself but I don't want it public at all."

The repository is public. So the repository carries only the MECHANISM - this
file, the loader's second folder, the backup's add-on trees and the guard that
fails if a private file is ever tracked. Nothing private is in it.

WHERE THE FOLDER IS

    <settings folder>\\private\\          (~/.openjarvis/private by default)
        skills\\<name>\\SKILL.md          your own skills
        plugins\\<name>\\plugin.json      your own drop-in plug-ins
        plugins\\<name>\\<module>.py      ...and the one file each one runs
        anything else                     notes, scripts, files you keep with Atlas

The settings folder is the one every store already lives in
(`jarvis_framework.CONFIG_DIR`, set by OPENJARVIS_CONFIG_DIR). It is not inside
any git checkout on the owner's PC, and Atlas's own file tools refuse it
(`/.openjarvis/` is in jarvis_agent._PROTECTED_DIRS), so the model cannot write
a plug-in into it. `JARVIS_PRIVATE_DIR` names another folder, absolute paths
only - the same rule `JARVIS_PLUGINS_DIR` keeps.

WHAT EACH KIND GETS - never less checking than the other folders

* Plug-ins: `jarvis_plugins.py` reads `private\\plugins\\` as well as
  `jarvis_plugins\\`, with the same manifest rules and some stricter ones of
  its own (the module file must sit inside the plug-in's own folder, it is
  loaded by its file and can never stand in for a module Atlas ships, and a
  folder that leads out of the private folder is refused). Every one is named
  in the start-up banner as private.
* Skills: a private skill is switched on through the SAME door as any other
  skill folder on this PC - Settings, Skills, install from a folder - so the
  scanner runs and ONE approval card is raised (`jarvis_skill_menu.py`). The
  skills menu lists what is in the private folder so it can be picked; nothing
  here loads a skill body by itself.
* Backups: `jarvis_backup.py` carries the whole private folder, plus the
  installed skills, the turned-off skills and the plug-in folders, inside the
  same encrypted `.jbak` file, and a restore puts them back.

THIS MODULE ONLY READS. It lists the folder for the chat answer and the skills
menu, and says when the folder is inside a git checkout (where a `git add -A`
could publish it). It writes nothing, starts nothing and reaches no network.
Standard library only.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional

#: The folder's name inside the settings folder.
DIR_NAME = "private"

#: Set this to keep the private folder somewhere else. Absolute paths only.
DIR_ENV = "JARVIS_PRIVATE_DIR"

SKILLS = "skills"
PLUGINS = "plugins"

#: A listing stops here rather than walk a huge folder. A refusal to count
#: further, said in the answer, never a silent truncation.
MAX_LISTED = 2000


def config_dir() -> Path:
    """The settings folder, asked the way every other module asks."""
    try:
        import jarvis_framework as fw
        return Path(fw.CONFIG_DIR)
    except Exception:                                   # noqa: BLE001
        env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
        if env:
            return Path(os.path.expanduser(env))
        return Path(os.path.expanduser("~")) / ".openjarvis"


def private_root(base: Optional[Path] = None) -> Path:
    """Where the private add-ons live. `base` is the settings folder; a caller
    that already knows it (the backup, which tests point at a scratch folder)
    passes it so both ask the same rule."""
    override = os.environ.get(DIR_ENV, "").strip()
    if override:
        p = Path(override)
        if p.is_absolute():
            return p
        # A relative override is refused on purpose, as JARVIS_PLUGINS_DIR's is.
    return Path(base if base is not None else config_dir()) / DIR_NAME


def skills_dir(base: Optional[Path] = None) -> Path:
    return private_root(base) / SKILLS


def plugins_dir(base: Optional[Path] = None) -> Path:
    return private_root(base) / PLUGINS


def _folders(root: Path, marker: str) -> list:
    """Names of the folders directly in `root` that hold `marker`."""
    out = []
    try:
        children = sorted(root.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return out
    for child in children:
        if child.name.startswith((".", "_")):
            continue
        try:
            if child.is_dir() and (child / marker).is_file():
                out.append(child.name)
        except OSError:
            continue
    return out


def git_checkout_of(path: Path) -> Optional[Path]:
    """The git checkout `path` sits inside, or None.

    A `.git` folder (or the `.git` file a worktree has) in `path` or any folder
    above it. The private folder is meant to be outside every checkout; when it
    is not, the answer says so, because one `git add -A` there would publish
    it."""
    try:
        here = Path(path).resolve()
    except OSError:
        here = Path(path)
    for folder in (here, *here.parents):
        try:
            if (folder / ".git").exists():
                return folder
        except OSError:
            continue
    return None


def inventory(base: Optional[Path] = None) -> dict:
    """What is in the private folder: counts and names, never file contents."""
    root = private_root(base)
    out = {"root": str(root), "exists": root.is_dir(), "skills": [], "plugins": [],
           "other_files": 0, "bytes": 0, "stopped": False,
           "skills_dir": str(skills_dir(base)), "plugins_dir": str(plugins_dir(base)),
           "in_git_checkout": ""}
    checkout = git_checkout_of(root)
    if checkout is not None:
        out["in_git_checkout"] = str(checkout)
    if not out["exists"]:
        return out
    out["skills"] = _folders(skills_dir(base), "SKILL.md")
    out["plugins"] = _folders(plugins_dir(base), "plugin.json")
    seen = 0
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
        rel = Path(dirpath).relative_to(root).parts
        for name in filenames:
            seen += 1
            if seen > MAX_LISTED:
                out["stopped"] = True
                return out
            try:
                out["bytes"] += (Path(dirpath) / name).stat().st_size
            except OSError:
                pass
            if not rel or rel[0] not in (SKILLS, PLUGINS):
                out["other_files"] += 1
    return out


def _names(items: list, limit: int = 8) -> str:
    shown = items[:limit]
    more = len(items) - len(shown)
    return ", ".join(shown) + (f" and {more} more" if more else "")


def chat_reply(base: Optional[Path] = None) -> str:
    """The answer to "where do my private add-ons go" and "list my private
    add-ons", in plain words, read from this PC."""
    inv = inventory(base)
    root = inv["root"]
    lines = [f"Your private add-ons go in {root} on this PC. Atlas's own backup "
             f"(Settings, Backups) carries that folder inside its locked backup file, "
             f"and it is never put on GitHub."]
    if not inv["exists"]:
        lines.append(f"The folder is not there yet. Make it, with a folder called skills "
                     f"and one called plugins inside it, and put your own things there.")
    else:
        sk, pl = inv["skills"], inv["plugins"]
        lines.append(
            f"Skills: {len(sk)}" + (f" ({_names(sk)})" if sk else "") + ". "
            f"Plug-ins: {len(pl)}" + (f" ({_names(pl)})" if pl else "") + ". "
            f"Other files: {inv['other_files']}"
            + (" (I stopped counting part-way, the folder is very large)"
               if inv["stopped"] else "") + ".")
    lines.append("A skill in the skills folder is switched on in Settings, Skills, "
                 "install from a folder: it gets the same safety check and one "
                 "approval card as any other skill. A plug-in folder (plugin.json and "
                 "its one .py file) loads the next time Atlas starts, and the start-up "
                 "list marks it private.")
    if inv["in_git_checkout"]:
        lines.append(f"Careful: this folder is inside a git checkout "
                     f"({inv['in_git_checkout']}), so a git add there could publish it. "
                     f"Keep it outside any checkout.")
    return "\n".join(lines)


# --------------------------------------------------------------------------
#   The chat phrase. Whole sentences only, so an ordinary sentence that
#   happens to contain "private" is never claimed.
# --------------------------------------------------------------------------

_THING = (r"(?:my\s+|the\s+)?private\s+(?:add[\s-]?ons?|addons?|plug[\s-]?ins?|skills?|"
          r"extensions?|stuff|files|folder)")
_ASK = re.compile(
    r"(?:where\s+(?:do|should|can)\s+(?:i\s+put\s+)?" + _THING + r"(?:\s+go)?"
    r"|where\s+(?:are|is)\s+" + _THING
    + r"|(?:show|list|open)(?:\s+me)?\s+" + _THING
    + r"|what(?:'s|\s+is|\s+are)\s+(?:in\s+)?" + _THING
    + r"|how\s+do\s+i\s+add\s+(?:a\s+)?" + _THING
    + r")")


def _clean(text: str) -> str:
    s = re.sub(r"\s+", " ", str(text or "").strip().lower())
    s = s.replace("’", "'")
    return re.sub(r"[\s?.!]+$", "", s)


def parse(text: str) -> bool:
    """True when `text` asks where the private add-ons go or what is in them."""
    s = _clean(text)
    if not s or len(s) > 120:
        return False
    s = re.sub(r"^(?:atlas[, ]+|hey atlas[, ]+|please\s+|can you\s+|could you\s+)", "", s)
    s = re.sub(r"\s+please$", "", s)
    return bool(_ASK.fullmatch(s))
