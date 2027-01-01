"""jarvis_roadmap.py - the ideas and work list kept in the repository, inside Atlas.

THE OWNER'S REQUEST (2026-12-16, his words): make future, brainstorm and
in-progress work "a part of the atlas program itself that's accessible ...
through GitHub and can be updated over time", "and includes pictures and web
links and docs". His pick: chat plus a Roadmap screen on the PC and the phone.

WHERE IT LIVES. One markdown file per idea in `docs/roadmap/` of this PC's copy
of the repository (the folder updates already use), with pictures and documents
in `docs/roadmap/attachments/<idea>/`. A pull or an update refreshes it.

READING is plain: files only, no model, no network. An edit Atlas pushed that is
not merged yet is shown too, marked "waiting to be merged", read from the local
git copy of the branch.

WRITING (add an idea, change a status) always waits for ONE approval card
(`roadmap_push`, tier ask) that names every file and line. On a yes, Atlas
commits to the branch `roadmap/from-atlas` with git's own low-level commands
and pushes it. It never touches main, never force-pushes, and never changes the
files the owner is working on: nothing in the checkout is written or switched.

THE REPOSITORY IS PUBLIC, and the card says so. Text that looks like a saved key
is refused, and location and camera data are stripped from photos before they
are committed.
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import parse_qs, urlsplit

try:
    import jarvis_framework as fw
except Exception:                                           # noqa: BLE001
    fw = None

ROUTE = "/api/roadmap"
FILE_ROUTE = "/api/roadmap/file"
PUSH_ACTION = "roadmap_push"
DIR = "docs/roadmap"
BRANCH = "roadmap/from-atlas"
REMOTE = "origin"
REPO_ENV = "JARVIS_ROADMAP_REPO"

#: In the order the screens and chat show them.
STATUSES = ("in-progress", "planned", "idea", "done")
STATUS_WORDS = {"in-progress": "In progress", "planned": "Planned",
                "idea": "Ideas", "done": "Done"}

#: The Roadmap screen's topic buttons (2027-01-01): each groups some `area`s, so
#: both apps show the same words. An area not listed here falls under "Other".
TOPICS = (
    ("apps", "Apps and looks", ("apps", "both")),
    ("chat", "Chat and voice", ("chat", "voice", "writing")),
    ("phone", "Phone", ("phone",)),
    ("safety", "Safety and approvals", ("safety", "approvals")),
    ("models", "Models and memory", ("models", "memory", "self-knowledge", "vision")),
    ("tools", "Tools and files", ("tools", "files", "coding", "lists", "tasks")),
    ("life", "Everyday life", ("life", "media", "shopping", "research")),
    ("project", "Project and updates", ("project", "planning", "updates")),
    ("other", "Other", ()),
)

MAX_FILE_BYTES = 2_500_000
MAX_TOTAL_BYTES = 5_000_000
MAX_ENTRY_BYTES = 100_000
PICTURE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                 ".gif": "image/gif", ".webp": "image/webp"}
DOC_TYPES = {".md": "text/markdown", ".txt": "text/plain", ".csv": "text/csv",
             ".pdf": "application/pdf",
             ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
TEXT_TYPES = (".md", ".txt", ".csv")

_SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,79}\Z")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,119}\Z")
_LINK = re.compile(r"^\s*-\s*\[([^\]\n]{1,200})\]\((https?://[^)\s]{1,500})\)", re.M)
_URL = re.compile(r"https?://[^\s<>\"')\]]{3,500}")
_SECRET = re.compile(
    r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}"
    r"|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|xox[abpr]-[A-Za-z0-9-]{10,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----")

_PENDING = threading.Lock()


class Refused(Exception):
    """A plain sentence for the owner: nothing was changed."""


# ------------------------------------------------------------ git and files

def repo_folder() -> Optional[Path]:
    """This PC's copy of the repository, or None. No disk search."""
    pointed = os.environ.get(REPO_ENV)
    if pointed:
        p = Path(pointed).expanduser()
        return p if (p / DIR).is_dir() else None
    try:
        import jarvis_update
        p = jarvis_update.repo_folder()
        if p is not None and (p / DIR).is_dir():
            return p
    except Exception:                                       # noqa: BLE001
        pass
    p = Path(__file__).resolve().parent.parent
    return p if (p / DIR).is_dir() else None


def _git(repo: Path, *args, data: Optional[bytes] = None, env: Optional[dict] = None,
         timeout: int = 60, check: bool = True) -> subprocess.CompletedProcess:
    full = dict(os.environ)
    full["GIT_TERMINAL_PROMPT"] = "0"       # never hang waiting for a password
    full.update(env or {})
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        done = subprocess.run(["git", "-C", str(repo), *args], input=data, env=full,
                              capture_output=True, timeout=timeout, creationflags=flags)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Refused("Git did not run on this PC (%s), so nothing was changed."
                      % type(exc).__name__)
    if check and done.returncode != 0:
        why = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise Refused("Git said no: %s" % (_SECRET.sub("[key]", why[-1]) if why else args[0]))
    return done


def _out(repo: Path, *args, **kw) -> str:
    return _git(repo, *args, **kw).stdout.decode("utf-8", "replace").strip()


def _tracking() -> str:
    return "refs/remotes/%s/%s" % (REMOTE, BRANCH)


def _blob(repo: Path, ref: str, path: str) -> Optional[bytes]:
    done = _git(repo, "cat-file", "blob", "%s:%s" % (ref, path), check=False)
    return done.stdout if done.returncode == 0 else None


def _pending_paths(repo: Path) -> list:
    """Files the unmerged Atlas branch changed that this checkout has not moved
    on from. A file main has changed since is left alone: main wins."""
    try:
        if _git(repo, "rev-parse", "--verify", "-q", _tracking(), check=False).returncode:
            return []
        base = _out(repo, "merge-base", "HEAD", _tracking())
        names = _out(repo, "-c", "core.quotepath=off", "diff", "--name-only",
                     "--no-renames", "--diff-filter=AM", base, _tracking(), "--", DIR)
        out = []
        for path in names.splitlines():
            here = _blob(repo, "HEAD", path)
            if here != _blob(repo, _tracking(), path) and here == _blob(repo, base, path):
                out.append(path)
        return out
    except Refused:
        return []


class Source:
    """The roadmap as it should be shown: the checkout, with unmerged edits on top."""

    def __init__(self, repo: Path):
        self.repo = repo
        self.pending = set(_pending_paths(repo))

    def paths(self) -> list:
        root = self.repo / DIR
        found = {p.relative_to(self.repo).as_posix() for p in root.rglob("*")
                 if p.is_file() and not p.is_symlink()}
        return sorted(found | self.pending)

    def read(self, path: str, limit: int = MAX_FILE_BYTES) -> Optional[bytes]:
        if path in self.pending:
            data = _blob(self.repo, _tracking(), path)
        else:
            file = self.repo / path
            try:
                if file.is_symlink() or not file.is_file() or file.stat().st_size > limit:
                    return None
                data = file.read_bytes()
            except OSError:
                return None
        return data if data is not None and len(data) <= limit else None


# ------------------------------------------------------------ reading entries

def parse_entry(slug: str, text: str) -> Optional[dict]:
    """One idea from its markdown, or None when it is not one."""
    text = text.replace("\r\n", "\n").lstrip("﻿")
    m = re.match(r"---\n(.*?)\n---\n(.*)\Z", text, re.S)
    if not m:
        return None
    meta = {}
    for line in m.group(1).splitlines():
        key, sep, value = line.partition(":")
        if sep:
            meta[key.strip().lower()] = value.strip()
    title, status = meta.get("title", ""), meta.get("status", "").lower().replace(" ", "-")
    if not title or status not in STATUSES:
        return None
    sections, name = {}, None
    for line in m.group(2).splitlines():
        head = re.match(r"##\s+(.+?)\s*$", line)
        if head:
            name = head.group(1).casefold()
            sections[name] = []
        elif name is not None:
            sections[name].append(line)
    body = {k: "\n".join(v).strip() for k, v in sections.items()}
    return {
        "slug": slug, "title": title, "status": status,
        "area": meta.get("area", "").lower(),
        "aliases": [a.strip() for a in meta.get("aliases", "").split(",") if a.strip()],
        "updated": meta.get("updated", ""),
        "asked": body.get("what mark asked", ""),
        "stands": body.get("where it stands", ""),
        "decisions": [ln[2:].strip() for ln in body.get("open decisions", "").splitlines()
                      if ln.startswith("- ")],
        "links": [{"label": a, "url": b} for a, b in _LINK.findall(body.get("links", ""))],
    }


def _kind(name: str) -> str:
    ext = os.path.splitext(name)[1].lower()
    if ext in PICTURE_TYPES:
        return "picture"
    if ext in TEXT_TYPES:
        return "text"
    return "doc" if ext in DOC_TYPES else "file"


def load(repo: Optional[Path] = None) -> list:
    """Every idea, in the order it is shown."""
    repo = repo or repo_folder()
    if repo is None:
        return []
    src = Source(repo)
    paths = src.paths()
    ideas = []
    for path in paths:
        rest = path[len(DIR) + 1:]
        if "/" in rest or not rest.endswith(".md") or rest.lower() == "readme.md":
            continue
        slug = rest[:-3]
        data = src.read(path, MAX_ENTRY_BYTES)
        entry = parse_entry(slug, data.decode("utf-8", "replace")) if data else None
        if entry is None or not _SLUG.match(slug):
            continue
        prefix = "%s/attachments/%s/" % (DIR, slug)
        entry["attachments"] = [{"name": p[len(prefix):], "kind": _kind(p)}
                                for p in paths if p.startswith(prefix)
                                and _NAME.match(p[len(prefix):])]
        entry["pending"] = path in src.pending or any(p.startswith(prefix) for p in src.pending)
        ideas.append(entry)
    ideas.sort(key=lambda e: (STATUSES.index(e["status"]), e["title"].casefold()))
    return ideas


def topic_of(area: str) -> str:
    return next((t for t, _, areas in TOPICS if area in areas), "other")


def view() -> dict:
    """GET /api/roadmap."""
    repo = repo_folder()
    if repo is None:
        return {"ok": False, "ideas": [], "error":
                "This PC has no copy of the roadmap yet. Check the repository folder in "
                "Settings, Updates, then update Atlas."}
    ideas = load(repo)
    for e in ideas:
        e["topic"] = topic_of(e["area"])
    used = {e["topic"] for e in ideas}
    return {"ok": True, "ideas": ideas,
            "topics": [{"id": t, "label": label} for t, label, _ in TOPICS if t in used],
            "statuses": [{"id": s, "label": STATUS_WORDS[s]} for s in STATUSES],
            "branch": BRANCH}


def read_file(slug: str, name: str) -> tuple:
    """GET /api/roadmap/file: one picture or document of one idea."""
    repo = repo_folder()
    if repo is None or not _SLUG.match(slug or "") or not _NAME.match(name or "") or ".." in name:
        return 404, {"ok": False, "error": "There is no such file."}
    path = "%s/attachments/%s/%s" % (DIR, slug, name)
    src = Source(repo)
    data = src.read(path) if path in src.paths() else None
    if data is None:
        return 404, {"ok": False, "error": "There is no such file, or it is too big to send."}
    ext = os.path.splitext(name)[1].lower()
    out = {"ok": True, "name": name, "kind": _kind(name), "size": len(data),
           "mime": PICTURE_TYPES.get(ext) or DOC_TYPES.get(ext) or "application/octet-stream"}
    if ext in TEXT_TYPES:
        out["text"] = data.decode("utf-8", "replace")
    else:
        out["data"] = base64.b64encode(data).decode("ascii")
    return 200, out


# ------------------------------------------------------------ finding an idea

def _words(text: str) -> list:
    return re.findall(r"[a-z0-9]+", str(text or "").casefold())


def _plain_name(text: str) -> str:
    t = " ".join(_words(text))
    t = re.sub(r"^(?:the|my|a|an)\s+", "", t)
    return re.sub(r"\s+(?:idea|item|entry)$", "", t)


def find(ideas: list, name: str, *, exact: bool = False) -> list:
    """The ideas a spoken name means: an exact title or alias, else (unless
    `exact`) every word of it among the idea's title, aliases and area."""
    want = _plain_name(name)
    if not want:
        return []
    hit = [e for e in ideas if want in {_plain_name(e["title"]), _plain_name(e["slug"]),
                                        *[_plain_name(a) for a in e["aliases"]]}]
    if hit or exact:
        return hit
    need = {w for w in want.split() if w not in ("the", "a", "an", "my", "for", "on")}
    return [e for e in ideas if need and need <= set(_words(
        " ".join([e["title"], e["area"], e["slug"], *e["aliases"]])))]


# ------------------------------------------------------------ chat phrases

_STATUS_SAID = {"in progress": "in-progress", "in-progress": "in-progress",
                "planned": "planned", "idea": "idea", "ideas": "idea",
                "an idea": "idea", "done": "done", "finished": "done"}
_STATUS_RX = r"(in[\s-]progress|planned|an\s+idea|ideas?|done|finished)"
_TIME_WORDS = re.compile(r"\b(?:today|tonight|tomorrow|week|weekend|month|morning|"
                         r"afternoon|evening|monday|tuesday|wednesday|thursday|friday|"
                         r"saturday|sunday|dinner|lunch|breakfast)\b")
_LEAD = r"^\W*(?:(?:hey\s+)?atlas[,:]?\s+)?(?:(?:please|can you|could you)\s+)?"
_END = r"\s*[?.!]*$"
_ON = r"(?:\s+on\s+the\s+road\s?map)?"


def _rx(body: str) -> "re.Pattern":
    return re.compile(_LEAD + body + _END, re.I | re.S)


_P_SHOW_ALL = _rx(r"(?:show(?:\s+me)?|list|open|read(?:\s+me)?)\s+(?:the\s+|my\s+)?road\s?map")
_P_TESTED = _rx(r"(?:what(?:'s|’s| is| has)|show(?:\s+me)?)\s+(?:been\s+)?(?:built\s+and\s+)?(?:field[\s-])?"
                r"(?:tested|the\s+testing\s+status)(?:\s+(?:so\s+far|yet))?")
_P_ON = _rx(r"what(?:'s|’s| is)\s+on\s+(?:the\s+|my\s+)?road\s?map(?:\s+for\s+(.{1,60}?))?")
_P_STATUS = _rx(r"what(?:'s|’s| is)\s+(planned|in[\s-]progress|done\s+on\s+the\s+road\s?map)"
                r"(?:\s+for\s+(.{1,60}?))?" + _ON)
_P_IDEAS = _rx(r"what\s+ideas\s+(?:do\s+(?:we|i)\s+have|are\s+there)(?:\s+for\s+(.{1,60}?))?" + _ON)
_P_ONE = _rx(r"(?:tell\s+me\s+about|show(?:\s+me)?|open|read)\s+(?:the\s+)?(.{1,120}?)\s+"
             r"(?:idea|road\s?map\s+(?:item|entry))")
_P_STUFF = _rx(r"show(?:\s+me)?\s+(?:the\s+)?(?:pictures?|photos?|links?|docs?|documents?)"
               r"(?:\s+(?:and|&)\s+(?:pictures?|links?|docs?))?\s+(?:for|of|on)\s+(?:the\s+)?(.{1,120}?)" + _ON)
_P_ADD = _rx(r"(?:add|save|put)\s+(?:this\s+(?:as\s+(?:a\s+|an\s+)?)?|a\s+new\s+|an?\s+|new\s+)?"
             r"(?:road\s?map\s+)?idea(?:\s+(?:to|on)\s+(?:the\s+|my\s+)?road\s?map)?"
             r"(?:\s*[:,-]\s*|\s+that\s+|\s+about\s+|\s+)?(.{0,4000}?)")
_P_ADD2 = _rx(r"(?:add|put)\s+this\s+(?:to|on)\s+(?:the\s+|my\s+)?road\s?map(?:\s*[:,-]\s*(.{0,4000}?))?")
#: The list is public, so an idea goes there only when the command itself says
#: roadmap, right after the verb (the owner, 2026-12-30). The words being saved
#: never count.
_ADD_NAMED = re.compile(
    _LEAD + r"(?:add|save|put)\s+(?:(?:this|that|it)\s+(?:as\s+)?)?(?:(?:a|an)\s+)?(?:(?:new|another)\s+)?"
    r"(?:road\s?map\s+(?:idea|item|entry)\b|(?:idea\s+)?(?:to|on|onto)\s+(?:(?:the|my|our)\s+)?road\s?map\b)", re.I)


def names_roadmap(text: str) -> bool:
    return bool(_ADD_NAMED.match(str(text or "").strip()))


def add_shaped(text: str) -> bool:
    """An "add ... idea" sentence, whether or not it names the roadmap."""
    said = str(text or "").strip()
    return bool(_P_ADD.match(said) or _P_ADD2.match(said))


_P_MARK = _rx(r"(?:mark|set)\s+(.{1,120}?)\s+(?:as\s+|to\s+)?" + _STATUS_RX + _ON)
_P_MOVE = _rx(r"move\s+(.{1,120}?)\s+(?:to|into|back\s+to)\s+" + _STATUS_RX + _ON)


def parse(text: str, ideas: Callable[[], list] = load) -> Optional[tuple]:
    """(what, args) for a roadmap sentence, or None so the sentence stays ours
    to leave alone. `ideas` is only read for a sentence that needs a name."""
    head = str(text or "").strip()
    if not head or len(head) > 4200:
        return None
    if _P_TESTED.match(head):
        return "tested", {}
    if _P_SHOW_ALL.match(head):
        return "list", {"status": None, "topic": None}
    m = _P_ON.match(head)
    if m:
        return "list", {"status": None, "topic": m.group(1)}
    m = _P_STATUS.match(head)
    if m:
        topic = m.group(2)
        if topic and _TIME_WORDS.search(topic.casefold()):
            return None
        said = m.group(1).casefold()
        status = "done" if said.startswith("done") else _STATUS_SAID[" ".join(said.split())]
        return "list", {"status": status, "topic": topic}
    m = _P_IDEAS.match(head)
    if m:
        return "list", {"status": None, "topic": m.group(1)}
    for rx in (_P_ADD2, _P_ADD):
        m = rx.match(head)
        if m:
            if not names_roadmap(head):
                return None            # asked about instead: jarvis_story_people.hear_change
            return "add", {"text": (m.group(1) or "").strip()}
    for rx in (_P_MARK, _P_MOVE):
        m = rx.match(head)
        if m:
            name, status = m.group(1), _STATUS_SAID[" ".join(m.group(2).casefold().split())]
            named = bool(re.search(r"\b(?:idea|road\s?map)\b", head, re.I))
            # Without "idea" or "roadmap" only an exact title or alias is ours,
            # so "mark milk as done" stays the to-do list's.
            if named or find(ideas(), name, exact=True):
                return "status", {"name": name, "status": status}
            return None
    for rx in (_P_STUFF, _P_ONE):
        m = rx.match(head)
        if m and find(ideas(), m.group(1)):
            return "show", {"name": m.group(1)}
    return None


# ------------------------------------------------------------ chat answers

_NO_REPO = ("This PC has no copy of the roadmap yet. Check the repository folder in "
            "Settings, Updates, then update Atlas.")


def chat_list(status: Optional[str] = None, topic: Optional[str] = None) -> str:
    if repo_folder() is None:
        return _NO_REPO
    ideas = load()
    if status:
        ideas = [e for e in ideas if e["status"] == status]
    if topic:
        # A topic button's name ("Everyday life") means that button's ideas.
        named = next((t for t, label, _ in TOPICS if label.casefold() == " ".join(topic.casefold().split())), None)
        ideas = [e for e in ideas if topic_of(e["area"]) == named] if named else find(ideas, topic)
    about = (" for %s" % topic) if topic else ""
    if not ideas:
        return "Nothing on the roadmap%s%s." % (
            (" is " + STATUS_WORDS[status].lower()) if status and status != "idea" else "", about)
    lines = []
    for s in STATUSES:
        group = [e for e in ideas if e["status"] == s]
        if group:
            lines.append("**%s%s** (%d)" % (STATUS_WORDS[s], about, len(group)))
            lines += ["- %s%s" % (e["title"], " (waiting to be merged)" if e["pending"] else "")
                      for e in group]
    lines.append('\nSay "tell me about the ... idea", or open the Roadmap screen.')
    return "\n".join(lines)


def _file_url(slug: str, name: str) -> str:
    return ("https://github.com/darknight11ish/Epic-Jarvis/blob/main/%s/attachments/%s/%s"
            % (DIR, slug, name.replace(" ", "%20")))


def chat_show(name: str) -> str:
    hits = find(load(), name)
    if not hits:
        return "I found no idea called %s." % name
    if len(hits) > 1:
        return "Which one: %s?" % "; ".join(e["title"] for e in hits[:6])
    e = hits[0]
    lines = ["**%s** - %s%s" % (e["title"], STATUS_WORDS[e["status"]],
                                ", waiting to be merged" if e["pending"] else "")]
    if e["asked"]:
        lines.append("Asked: " + e["asked"])
    if e["stands"]:
        lines.append("Where it stands: " + e["stands"])
    if e["decisions"]:
        lines.append("Still to decide:\n" + "\n".join("- " + d for d in e["decisions"]))
    if e["links"]:
        lines.append("Links:\n" + "\n".join("- [%s](%s)" % (x["label"], x["url"]) for x in e["links"]))
    if e["attachments"]:
        rows = []
        for a in e["attachments"]:
            rows.append("- %s" % a["name"] if e["pending"] else
                        "- [%s](%s)" % (a["name"], _file_url(e["slug"], a["name"])))
        lines.append("Pictures and documents (shown on the Roadmap screen):\n" + "\n".join(rows))
    return "\n\n".join(lines)


# ------------------------------------------------------------ cleaning files

def _strip_jpeg(data: bytes) -> bytes:
    """Drop EXIF/XMP and comment blocks (where the place and camera are)."""
    if data[:2] != b"\xff\xd8":
        raise Refused("That does not look like a real JPEG picture, so I did not add it.")
    out, i = bytearray(data[:2]), 2
    while i + 4 <= len(data) and data[i] == 0xFF:
        marker = data[i + 1]
        if marker == 0xDA:                      # the picture itself starts
            return bytes(out + data[i:])
        size = int.from_bytes(data[i + 2:i + 4], "big")
        if size < 2 or i + 2 + size > len(data):
            break
        if marker not in (0xE1, 0xED, 0xFE):
            out += data[i:i + 2 + size]
        i += 2 + size
    raise Refused("That JPEG is damaged, so I did not add it.")


def _strip_png(data: bytes) -> bytes:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise Refused("That does not look like a real PNG picture, so I did not add it.")
    out, i = bytearray(data[:8]), 8
    while i + 12 <= len(data):
        size = int.from_bytes(data[i:i + 4], "big")
        kind = data[i + 4:i + 8]
        if i + 12 + size > len(data):
            break
        if kind not in (b"eXIf", b"tEXt", b"iTXt", b"zTXt", b"tIME"):
            out += data[i:i + 12 + size]
        i += 12 + size
        if kind == b"IEND":
            return bytes(out)
    raise Refused("That PNG is damaged, so I did not add it.")


def _strip_webp(data: bytes) -> bytes:
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise Refused("That does not look like a real WebP picture, so I did not add it.")
    body, i = bytearray(), 12
    while i + 8 <= len(data):
        size = int.from_bytes(data[i + 4:i + 8], "little")
        end = i + 8 + size + (size & 1)
        chunk = bytearray(data[i:end])
        if data[i:i + 4] == b"VP8X" and len(chunk) > 8:
            chunk[8] &= ~0x0C & 0xFF            # "has EXIF" and "has XMP"
        if data[i:i + 4] not in (b"EXIF", b"XMP "):
            body += chunk
        i = end
    return b"RIFF" + (len(body) + 4).to_bytes(4, "little") + b"WEBP" + bytes(body)


def clean_file(name: str, data: bytes) -> tuple:
    """(safe file name, bytes to commit), or Refused."""
    base = re.sub(r"[^A-Za-z0-9._ -]", "-", os.path.basename(str(name or "").replace("\\", "/")))
    base = base.strip(" .-")[-100:] or "file"
    stem, ext = os.path.splitext(base)
    ext = ext.lower()
    if ext not in PICTURE_TYPES and ext not in DOC_TYPES:
        raise Refused("I can attach pictures (png, jpg, gif, webp) and documents (md, txt, "
                      "csv, pdf, docx), not %s." % (ext or "a file with no type"))
    if not data or len(data) > MAX_FILE_BYTES:
        raise Refused("%s is empty or bigger than 2.5 MB, so I did not add it." % base)
    if ext in (".jpg", ".jpeg"):
        data = _strip_jpeg(data)
    elif ext == ".png":
        data = _strip_png(data)
    elif ext == ".webp":
        data = _strip_webp(data)
    elif ext in TEXT_TYPES and _SECRET.search(data.decode("utf-8", "replace")):
        raise Refused("%s holds something that looks like a password or key, and the "
                      "repository is public, so I did not add it." % base)
    stem = stem.strip(" .-") or "file"
    return stem + ext, data


# ------------------------------------------------------------ changes

def _today() -> str:
    return time.strftime("%Y-%m-%d")


def _one_line(text: str) -> str:
    return " ".join(str(text or "").split())


def plan_add(text: str, files: Optional[list] = None) -> dict:
    """A new idea from the owner's words and files. Nothing is written."""
    files = files or []
    urls = [u.rstrip(".,;") for u in _URL.findall(text or "")]
    for u in urls:
        if "@" in urlsplit(u).netloc:
            raise Refused("That link carries a sign-in in it, so I did not add it.")
    words = _one_line(_URL.sub("", text or ""))
    if not words:
        raise Refused('What is the idea? Say "add an idea to the roadmap: ..." with a few words.')
    if _SECRET.search(text or ""):
        raise Refused("That holds something that looks like a password or key, and the "
                      "repository is public, so I did not add it.")
    title = re.split(r"(?<=[.!?])\s", words)[0].rstrip(".!?")
    if len(title) > 80:
        title = title[:80].rsplit(" ", 1)[0]
    title = title[:1].upper() + title[1:]
    slug = "-".join(_words(title))[:60].strip("-")
    if not slug or slug == "readme":
        raise Refused("I could not make a name for that idea. Say it with a few plain words.")
    if any(e["slug"] == slug or _plain_name(e["title"]) == _plain_name(title) for e in load()):
        raise Refused('There is already an idea called "%s".' % title)
    attached, total = [], 0
    for name, data in files:
        safe, data = clean_file(name, data)
        total += len(data)
        if total > MAX_TOTAL_BYTES:
            raise Refused("Those files are bigger than 5 MB together, so I added nothing.")
        attached.append((safe, data))
    out = ["---", "title: " + title, "status: idea", "area: ", "aliases: ",
           "updated: " + _today(), "---", "", "# " + title, "", "## What Mark asked", "",
           words, "", "## Where it stands", "", "New idea, added from chat.", ""]
    if urls:
        out += ["## Links", ""] + ["- [%s](%s)" % (urlsplit(u).netloc or "link",
                                                  u.replace("(", "%28").replace(")", "%29"))
                                   for u in dict.fromkeys(urls)] + [""]
    new = {"%s/%s.md" % (DIR, slug): "\n".join(out).encode("utf-8")}
    for name, data in attached:
        new["%s/attachments/%s/%s" % (DIR, slug, name)] = data
    lines = ["Add the idea: %s" % title, "Words: %s" % words]
    lines += ["Link: %s" % u for u in dict.fromkeys(urls)]
    lines += ["File: %s (%d KB)" % (n, max(1, len(d) // 1024)) for n, d in attached]
    return {"kind": "add", "slug": slug, "title": title, "files": new, "lines": lines}


def plan_status(name: str, status: str) -> dict:
    if status not in STATUSES:
        raise Refused("A status is one of: idea, planned, in progress, done.")
    hits = find(load(), name)
    if not hits:
        raise Refused("I found no idea called %s." % name)
    if len(hits) > 1:
        raise Refused("Which one: %s?" % "; ".join(e["title"] for e in hits[:6]))
    e = hits[0]
    if e["status"] == status:
        raise Refused('"%s" is already marked %s.' % (e["title"], status.replace("-", " ")))
    return {"kind": "status", "slug": e["slug"], "title": e["title"], "old": e["status"],
            "new": status,
            "lines": ["%s: %s becomes %s" % (e["title"], e["status"].replace("-", " "),
                                             status.replace("-", " "))]}


def index_markdown(ideas: list) -> str:
    """docs/roadmap/README.md: how it works, then every idea by status."""
    out = ["# Atlas roadmap", "",
           "Ideas and work in progress, one file each. In Atlas, ask \"what's in progress?\" "
           "or open the Roadmap screen. To change it, say \"add an idea to the roadmap: ...\" or "
           "\"mark ... done\": Atlas shows a card and, on your yes, pushes to the branch "
           "`%s` for you to merge. Pictures and documents go in `attachments/<idea>/`." % BRANCH, ""]
    for s in STATUSES:
        group = sorted((e for e in ideas if e["status"] == s), key=lambda e: e["title"].casefold())
        if group:
            out += ["## " + STATUS_WORDS[s], ""]
            out += ["- [%s](%s.md)" % (e["title"], e["slug"]) for e in group] + [""]
    return "\n".join(out)


def _entries_at(repo: Path, tree: str) -> list:
    names = _out(repo, "ls-tree", "--name-only", tree, DIR + "/")
    ideas = []
    for path in names.splitlines():
        rest = path[len(DIR) + 1:]
        if rest.endswith(".md") and rest.lower() != "readme.md":
            entry = parse_entry(rest[:-3], (_blob(repo, tree, path) or b"").decode("utf-8", "replace"))
            if entry:
                ideas.append(entry)
    return ideas


def _write_tree(repo: Path, base: str, files: dict) -> str:
    """`base`'s tree with `files` put into it, using a throw-away index so the
    owner's own working files and index are never touched."""
    with tempfile.TemporaryDirectory(prefix="jarvis-roadmap-") as tmp:
        env = {"GIT_INDEX_FILE": os.path.join(tmp, "index")}
        _git(repo, "read-tree", base, env=env)
        for path, data in files.items():
            blob = _out(repo, "hash-object", "-w", "--stdin", "--no-filters", data=data)
            _git(repo, "update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, path), env=env)
        return _out(repo, "write-tree", env=env)


def push(change: dict, repo: Optional[Path] = None) -> str:
    """Commit `change` on top of the Atlas branch and push it. Only after a yes."""
    repo = repo or repo_folder()
    if repo is None:
        raise Refused(_NO_REPO)
    _git(repo, "fetch", "--quiet", REMOTE, "+refs/heads/main:refs/remotes/%s/main" % REMOTE,
         timeout=300)
    main = "refs/remotes/%s/main" % REMOTE
    there = _out(repo, "ls-remote", "--heads", REMOTE, "refs/heads/" + BRANCH, timeout=120)
    parents, base = [_out(repo, "rev-parse", main)], main
    if there:
        _git(repo, "fetch", "--quiet", REMOTE, "+refs/heads/%s:%s" % (BRANCH, _tracking()),
             timeout=300)
        tip = _out(repo, "rev-parse", _tracking())
        merged = _git(repo, "merge-base", "--is-ancestor", tip, main, check=False).returncode == 0
        same = _git(repo, "diff", "--quiet", tip, main, "--", DIR, check=False).returncode == 0
        if not merged:
            if same:            # already merged by squash: carry on from main
                parents = [tip] + parents
            else:
                parents, base = [tip], tip
    files = dict(change.get("files") or {})
    path = "%s/%s.md" % (DIR, change["slug"])
    old = _blob(repo, base, path)
    if change["kind"] == "add":
        if old is not None:
            raise Refused("An idea with that name is there now, so I changed nothing.")
    else:
        entry = parse_entry(change["slug"], old.decode("utf-8", "replace")) if old else None
        if entry is None or entry["status"] != change["old"]:
            raise Refused("The idea changed since the card was made, so I changed nothing. "
                          "Ask me again.")
        head, sep, body = old.decode("utf-8").replace("\r\n", "\n").partition("\n---\n")
        head = re.sub(r"(?m)^status:.*$", "status: " + change["new"], head)
        head = re.sub(r"(?m)^updated:.*$", "updated: " + _today(), head)
        files[path] = (head + sep + body).encode("utf-8")
    first = _write_tree(repo, base, files)
    ideas = _entries_at(repo, first)
    files["%s/README.md" % DIR] = index_markdown(ideas).encode("utf-8")
    tree = _write_tree(repo, base, files)
    message = ("Roadmap: add %s" % change["title"] if change["kind"] == "add" else
               "Roadmap: %s is now %s" % (change["title"], change["new"].replace("-", " ")))
    args = ["commit-tree", tree]
    for p in parents:
        args += ["-p", p]
    commit = _out(repo, *args, "-m", message)
    _git(repo, "push", "--quiet", REMOTE, "%s:refs/heads/%s" % (commit, BRANCH), timeout=300)
    _git(repo, "update-ref", _tracking(), commit)
    return commit


# ------------------------------------------------------------ the card

def _audit(event: str, detail: dict) -> None:
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:                                       # noqa: BLE001
        pass


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-roadmap-card", daemon=True).start()


def _person_said_yes(v) -> bool:
    if getattr(v, "allowed", False) is not True:
        return False
    outcome = getattr(v, "outcome", None)
    if outcome is not None:
        return outcome == "approved" and getattr(v, "tier", "ask") == "ask"
    return getattr(v, "tier", None) == "ask"


def card_words(change: dict) -> str:
    return ("Update the roadmap and push it to GitHub?\n\n%s\n\nIt goes to the branch %s "
            "(never to main). The repository is public: anyone can see what is pushed, "
            "and it stays in its history. Saying no changes nothing."
            % ("\n".join(change["lines"]), BRANCH))


def request(change: dict, *, wait_s: float = 1.5, gate: Optional[Callable] = None,
            spawn: Optional[Callable] = None, repo: Optional[Path] = None) -> str:
    """Put up the one card; push only on a person's yes. Returns what to say."""
    if not _PENDING.acquire(blocking=False):
        raise Refused("A roadmap card is already waiting. Answer that one first.")
    done, result = threading.Event(), {}

    def run():
        try:
            verdict = (gate or _gate)(PUSH_ACTION, {"text": card_words(change),
                                                    "files": sorted(change.get("files") or
                                                                    ["%s/%s.md" % (DIR, change["slug"])])},
                                      card_words(change))
            if not _person_said_yes(verdict):
                result["say"] = "You said no, so the roadmap is unchanged."
                _audit("roadmap_not_pushed", {"slug": change["slug"]})
                return
            commit = push(change, repo)
            _audit("roadmap_pushed", {"slug": change["slug"], "commit": commit[:12]})
            result["say"] = ("Done. It is on GitHub on the branch %s, waiting to be merged."
                             % BRANCH)
        except Refused as exc:
            result["say"] = str(exc)
            _audit("roadmap_push_failed", {"slug": change["slug"]})
        except Exception as exc:                            # noqa: BLE001
            result["say"] = "That did not work (%s), so nothing was pushed." % type(exc).__name__
        finally:
            _PENDING.release()
            done.set()

    (spawn or _spawn)(run)
    if done.wait(wait_s):
        return result.get("say", "")
    return ('I put up a card. Once you approve it I will push it to GitHub. '
            'Say "what is on the roadmap" to check.')


def chat_change(what: str, args: dict, files: Optional[list] = None) -> str:
    """"add this idea ..." / "mark X done". Says what happened, never raises."""
    if repo_folder() is None:
        return _NO_REPO
    try:
        change = (plan_add(args.get("text", ""), files) if what == "add"
                  else plan_status(args.get("name", ""), args.get("status", "")))
        return request(change)
    except Refused as exc:
        return str(exc)


def files_of(message: dict) -> list:
    """[(name, bytes)] from one chat message: its `attachment` and its pictures."""
    out = []
    att = message.get("attachment") if isinstance(message, dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    pairs = []
    if isinstance(att, dict):
        pairs.append((str(att.get("name") or "file"), str(att.get("data") or "")))
    if isinstance(content, list):
        for part in content:
            url = part.get("image_url") if isinstance(part, dict) else None
            url = url.get("url") if isinstance(url, dict) else url
            m = re.match(r"data:image/(png|jpeg|gif|webp);base64,(.*)\Z", str(url or ""), re.S)
            if m:
                ext = "jpg" if m.group(1) == "jpeg" else m.group(1)
                pairs.append(("picture-%d.%s" % (len(pairs) + 1, ext), m.group(2)))
    for name, data in pairs:
        if "," in data[:100] and data.startswith("data:"):
            data = data.split(",", 1)[1]
        try:
            out.append((name, base64.b64decode(data, validate=True)))
        except (binascii.Error, ValueError):
            raise Refused("I could not read the attached file, so I added nothing.")
    return out



# ------------------------------------------------- what is built and tested

STATUS_ROUTE = "/api/roadmap/status"
STATUS_FILE = "docs/testing/field-status.json"
RESULTS = ("passed", "partly", "failed", "blocked")
DEVICES = ("pc", "phone")


def _records(repo: Optional[Path]) -> dict:
    """The checked-in test record, or {} when this PC has none or it is broken."""
    if repo is None:
        return {}
    try:
        data = json.loads((repo / STATUS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _table(value) -> dict:
    """`value` if the record has a table there, else empty: a hand-edit of the
    wrong shape means "not tested", never a crash."""
    return value if isinstance(value, dict) else {}


def _catalogue() -> tuple:
    """(features, tool names) as this PC's Atlas really has them."""
    features, tools = [], []
    try:
        import jarvis_feature_guide
        features = jarvis_feature_guide.features()
    except Exception:                                       # noqa: BLE001
        pass
    try:
        import jarvis_agent
        tools = sorted(jarvis_agent.TOOLS)
    except Exception:                                       # noqa: BLE001
        pass
    return features, tools


def _tried(row) -> Optional[dict]:
    """One device's record, or None (shown as "not tested")."""
    if not isinstance(row, dict) or str(row.get("result")) not in RESULTS:
        return None
    return {k: str(row.get(k, "")) for k in ("result", "date", "source", "note")}


def _live(live: dict, feature_id: str) -> tuple:
    for word in ("tap", "file", "no"):
        why = _table(live.get(word)).get(feature_id)
        if why:
            return word, str(why)
    return ("same", "") if feature_id in (live.get("same") or []) else ("unchecked", "")


def testing_status(repo: Optional[Path] = None, catalogue: Optional[tuple] = None) -> dict:
    """GET /api/roadmap/status: every feature and tool, where it works and what
    has been tried on a real device. Nothing is guessed: no record is "not
    tested", and a feature nobody compared with Live is "not checked"."""
    data = _records(repo or repo_folder())
    features, tools = catalogue if catalogue is not None else _catalogue()
    if not data or not features:
        return {"ok": False, "rows": [], "error":
                "This PC cannot read the test record yet. Check the repository folder in "
                "Settings, Updates, then update Atlas."}
    live = _table(data.get("live"))
    rows = []
    for f in features:
        fid = f.get("id", "")
        seen = _table(_table(data.get("features")).get(fid))
        surface = f.get("surface") or "both"
        word, why = _live(live, fid)
        rows.append({"id": fid, "kind": "feature", "group": f.get("group", ""),
                     "title": f.get("title", fid), "surface": surface,
                     "live": word, "live_why": why,
                     "pc": _tried(seen.get("pc")), "phone": _tried(seen.get("phone"))})
    for name in tools:
        seen = _table(_table(data.get("tools")).get(name))
        # A tool runs on the PC; both apps reach it through the same chat route,
        # and Live never shows the model fewer tools than typed chat.
        rows.append({"id": name, "kind": "tool", "group": "Tools the AI model can use",
                     "title": name.replace("_", " "), "surface": "both",
                     "live": "same", "live_why": "",
                     "pc": _tried(seen.get("pc")), "phone": _tried(seen.get("phone"))})
    return {"ok": True, "checked": str(data.get("checked", "")), "rows": rows,
            "totals": totals(rows)}


def totals(rows: list) -> dict:
    """How many rows were tried on any device, and how they came out."""
    out = {"all": len(rows), "tried": 0, "passed": 0, "trouble": 0}
    for r in rows:
        results = [r[d]["result"] for d in DEVICES if r.get(d)]
        if not results:
            continue
        out["tried"] += 1
        if any(x in ("failed", "blocked") for x in results):
            out["trouble"] += 1
        elif all(x == "passed" for x in results):
            out["passed"] += 1
    return out


def chat_status() -> str:
    view_ = testing_status()
    if not view_["ok"]:
        return view_["error"]
    t = view_["totals"]
    bad = [r["title"] for r in view_["rows"]
           if any(r.get(d) and r[d]["result"] in ("failed", "blocked") for d in DEVICES)]
    lines = ["**Tried on a real device:** %d of %d features and tools (record checked %s)."
             % (t["tried"], t["all"], view_["checked"]),
             "- %d passed wherever they were tried" % t["passed"],
             "- %d worked only partly" % (t["tried"] - t["passed"] - t["trouble"]),
             "- %d failed or were blocked" % t["trouble"],
             "- %d have not been tried" % (t["all"] - t["tried"])]
    if bad:
        more = " and %d more" % (len(bad) - 8) if len(bad) > 8 else ""
        lines.append("Failed or blocked: %s%s." % ("; ".join(bad[:8]), more))
    lines.append("The full list is on the screen called What's built and tested.")
    return "\n".join(lines)

# ------------------------------------------------------------ routes

def handle_get(path: str, query: str = "") -> tuple:
    if path == STATUS_ROUTE:
        return 200, testing_status()
    if path == FILE_ROUTE:
        q = parse_qs(query or "")
        return read_file((q.get("slug") or [""])[0], (q.get("name") or [""])[0])
    return 200, view()


def install(handler_cls, *, origin_ok, token_ok, read_body=None) -> str:
    """Wrap do_GET so this module answers GET /api/roadmap and .../file, both
    read-only (the ready plug-in `roadmap` names this module). Changes come
    only through chat, each behind its card."""
    get0 = handler_cls.do_GET
    if getattr(get0, "_jarvis_roadmap", False):
        return "roadmap         Ideas and work list (already on)"

    def do_GET(self):
        parts = urlsplit(str(getattr(self, "path", "") or ""))
        route = parts.path.rstrip("/")
        if route not in (ROUTE, FILE_ROUTE, STATUS_ROUTE):
            return get0(self)
        try:
            if not origin_ok(self):
                return self._send(403, {"error": "cross-origin request refused"})
            if not token_ok(self):
                return self._send(401, {"error": "bad or missing X-Jarvis-Token"})
        except Exception:                                   # noqa: BLE001
            return self._send(401, {"error": "bad or missing X-Jarvis-Token"})
        try:
            code, out = handle_get(route, parts.query)
        except Exception as exc:                            # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_roadmap = True          # type: ignore[attr-defined]
    handler_cls.do_GET = do_GET
    return "roadmap         Ideas and work list (GET /api/roadmap)"
