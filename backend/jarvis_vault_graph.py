"""jarvis_vault_graph.py - read an Obsidian vault as plain files and know how its
notes link to each other. READ-ONLY: it never writes, moves or deletes a file.

WHAT IT IS FOR, IN PLAIN WORDS
Atlas can search the owner's notes by word, but it does not know which note
links to which, which notes have a tag, or which links point nowhere. This module
reads every Markdown note in the vault folder and builds that map: each note's
title, aliases, tags, headings and [[wikilinks]], plus the reverse list
("backlinks": who links to this note). From the map it answers, with plain code
and no model: what links here, what is related, which notes nobody links to
(orphans), which links are broken, which notes are old. It is the foundation the
meaning-based search (a later step) and the vault health report build on.

NO OBSIDIAN NEEDED. It reads the files directly, so it works with Obsidian
closed (the owner's research of 2026-12-02 chose this on purpose).

WHAT IT DOES NOT DO. No network, no model call, no embeddings, no file written,
no change to any note. Hidden folders (`.obsidian`, `.trash`, anything starting
with a dot) are never read, and neither is anything that resolves outside the
vault folder (a symlink out of the vault is skipped and counted).

HOW A LINK IS MATCHED (Obsidian's own rules, written down so a test can pin them)
- `[[Note]]`, `[[Note|shown words]]`, `[[Note#Heading]]`, `[[Note#^block]]` and
  the embed form `![[Note]]` all point at the note called `Note`.
- A target with no folder matches a note's file name (without `.md`) or one of
  its `aliases`, ignoring upper/lower case. Several matches: the SHORTEST path
  wins, then alphabetical order, so the answer never depends on disk order.
- A target with a folder (`[[Projects/Plan]]`) matches the end of a note's path.
- A target that names a non-note file (`[[photo.png]]`) is an attachment link: it
  is neither a note link nor a broken one.
- Links inside fenced code blocks and `inline code` are ignored, as in Obsidian.

Pure Python standard library.
"""
from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

MAX_NOTES = 20_000          # a vault bigger than this is read up to here, and says so
MAX_NOTE_BYTES = 2_000_000  # a single note bigger than this is skipped and counted

_FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})")
_INLINE_CODE = re.compile(r"`[^`\n]*`")
_WIKILINK = re.compile(r"!?\[\[([^\[\]\n]+?)\]\]")
_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
# A tag is `#` then letters/digits/_/-// with at least one non-digit, not glued to
# a word or another `#` (so `C#`, `a#b` and `#123` are not tags).
_TAG = re.compile(r"(?<![\w/#&])#([\w/-]*[A-Za-z_][\w/-]*)")
_ATTACHMENT_EXTS = frozenset((
    "png", "jpg", "jpeg", "gif", "svg", "webp", "bmp", "pdf", "mp3", "m4a", "wav",
    "ogg", "mp4", "mov", "webm", "mkv", "zip", "csv", "xlsx", "docx", "pptx", "canvas",
))


@dataclass(frozen=True)
class Note:
    path: str                       # relative to the vault, forward slashes, with .md
    title: str                      # the file name without .md
    aliases: Tuple[str, ...]
    tags: Tuple[str, ...]           # lower case, no leading #, nested like a/b
    headings: Tuple[Tuple[int, str], ...]
    links: Tuple[str, ...]          # paths of notes this one links to (no repeats)
    unresolved: Tuple[str, ...]     # raw targets that matched no note
    mtime: float
    size: int


# --------------------------------------------------------------------- reading

def _split_frontmatter(text: str) -> Tuple[Dict[str, object], str]:
    """The leading `---` block as a small dict, and the rest of the note.

    A deliberately small YAML subset: `key: value`, `key: [a, b]` and a block list
    (`key:` then `- a` lines). Anything else in the block is ignored, never an
    error - an owner's odd frontmatter must not stop a vault from being read."""
    if not text.startswith("---"):
        return {}, text
    lines = text.split("\n")
    if lines[0].strip() != "---":
        return {}, text
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            end = i
            break
    if end is None:
        return {}, text
    data: Dict[str, object] = {}
    key: Optional[str] = None
    for raw in lines[1:end]:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        m = re.match(r"^\s+-\s*(.*)$", raw)
        if m and key is not None:
            cur = data.get(key)
            if not isinstance(cur, list):
                cur = [] if not cur else [str(cur)]
                data[key] = cur
            cur.append(_unquote(m.group(1)))
            continue
        m = re.match(r"^([A-Za-z0-9_\- ]+):\s*(.*)$", raw)
        if not m:
            continue
        key = m.group(1).strip().lower()
        val = m.group(2).strip()
        if val.startswith("[") and val.endswith("]"):
            data[key] = [_unquote(p) for p in val[1:-1].split(",") if p.strip()]
        else:
            data[key] = _unquote(val) if val else ""
    return data, "\n".join(lines[end + 1:])


def _unquote(s: str) -> str:
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        return s[1:-1]
    return s


def _as_list(v: object) -> List[str]:
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    if isinstance(v, str) and v.strip():
        return [p.strip() for p in re.split(r"[,\n]", v) if p.strip()]
    return []


def _body_without_code(body: str) -> str:
    """The note body with fenced code blocks and `inline code` blanked out, so a
    link, tag or heading shown as an example is not counted."""
    out: List[str] = []
    fence: Optional[str] = None
    for line in body.split("\n"):
        m = _FENCE.match(line)
        if fence is None and m:
            fence = m.group(2)[0]
            out.append("")
            continue
        if fence is not None:
            if m and m.group(2)[0] == fence:
                fence = None
            out.append("")
            continue
        out.append(_INLINE_CODE.sub("", line))
    return "\n".join(out)


def _clean_tag(t: str) -> str:
    return t.strip().lstrip("#").strip("/").lower()


def _parse(rel: str, text: str, mtime: float, size: int) -> Tuple[Note, List[str]]:
    fm, body = _split_frontmatter(text)
    plain = _body_without_code(body)
    aliases = tuple(dict.fromkeys(_as_list(fm.get("aliases")) + _as_list(fm.get("alias"))))
    tags = [_clean_tag(t) for t in _as_list(fm.get("tags")) + _as_list(fm.get("tag"))]
    tags += [_clean_tag(t) for t in _TAG.findall("\n".join(
        # headings like "# Title" must not read as a tag: the regex needs a non-space
        # right after the `#`, and "# Title" has a space, so it is already safe.
        plain.split("\n")))]
    headings = tuple((len(m.group(1)), m.group(2).strip())
                     for m in (_HEADING.match(ln) for ln in plain.split("\n")) if m)
    raw_targets: List[str] = []
    for m in _WIKILINK.finditer(plain):
        target = m.group(1).split("|", 1)[0].split("#", 1)[0].strip()
        if target:
            raw_targets.append(target)
    title = rel.rsplit("/", 1)[-1][:-3]
    note = Note(path=rel, title=title, aliases=aliases,
                tags=tuple(dict.fromkeys(t for t in tags if t)),
                headings=headings, links=(), unresolved=(), mtime=mtime, size=size)
    return note, raw_targets


# ----------------------------------------------------------------------- graph

class Graph:
    """The map of one vault. Build it with `build(vault)`; it is a snapshot, and a
    changed vault needs a new `build`."""

    def __init__(self, notes: Dict[str, Note], skipped: Dict[str, int]):
        self.notes = notes
        self.skipped = skipped
        self._back: Dict[str, List[str]] = {p: [] for p in notes}
        for p, n in notes.items():
            for t in n.links:
                if t != p:
                    self._back.setdefault(t, []).append(p)
        for v in self._back.values():
            v.sort()

    # -- lookups -----------------------------------------------------------
    def find(self, name: str) -> Optional[str]:
        """The path of the note a name or `[[link]]` points at, or None."""
        return _Resolver(self.notes).resolve(name)

    def outgoing(self, path: str) -> List[str]:
        n = self.notes.get(path)
        return list(n.links) if n else []

    def backlinks(self, path: str) -> List[str]:
        """Notes that link TO this note (never the note itself), sorted."""
        return list(self._back.get(path, []))

    def by_tag(self, tag: str) -> List[str]:
        """Notes carrying the tag or a tag nested under it (`#a` finds `a/b`)."""
        t = _clean_tag(tag)
        if not t:
            return []
        return sorted(p for p, n in self.notes.items()
                      if any(x == t or x.startswith(t + "/") for x in n.tags))

    def all_tags(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for n in self.notes.values():
            for t in n.tags:
                counts[t] = counts.get(t, 0) + 1
        return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))

    # -- health ------------------------------------------------------------
    def orphans(self) -> List[str]:
        """Notes nothing links to (Obsidian's meaning of orphan)."""
        return sorted(p for p in self.notes if not self._back.get(p))

    def isolated(self) -> List[str]:
        """Notes with no links in AND none out."""
        return sorted(p for p, n in self.notes.items()
                      if not self._back.get(p) and not n.links)

    def broken_links(self) -> List[Tuple[str, str]]:
        """(note, target words) for every link that points at no note."""
        return sorted((p, t) for p, n in self.notes.items() for t in n.unresolved)

    def stale(self, days: float, now: Optional[float] = None) -> List[str]:
        """Notes not changed for at least this many days, oldest first."""
        now = time.time() if now is None else now
        cut = now - days * 86400.0
        old = [(n.mtime, p) for p, n in self.notes.items() if n.mtime <= cut]
        return [p for _, p in sorted(old)]

    # -- related -----------------------------------------------------------
    def related(self, path: str, limit: int = 10) -> List[Tuple[str, int]]:
        """Notes close to this one by LINKS alone: they link to the same places,
        or the same notes link to both, or one links to the other. A score is
        a count, so it is explainable; ties sort by path. Meaning-based
        closeness is a later step and is added beside this, not instead of it."""
        if path not in self.notes:
            return []
        mine_out = set(self.notes[path].links)
        mine_in = set(self.backlinks(path))
        score: Dict[str, int] = {}
        for p, n in self.notes.items():
            if p == path:
                continue
            s = 2 * len(mine_out & set(n.links)) + len(mine_in & set(self._back.get(p, [])))
            if p in mine_out:
                s += 3
            if p in mine_in:
                s += 3
            if s:
                score[p] = s
        ranked = sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))
        return ranked[:max(0, int(limit))]


class _Resolver:
    def __init__(self, notes: Dict[str, Note]):
        self._by_name: Dict[str, List[str]] = {}
        self._paths: List[str] = sorted(notes)
        for p, n in notes.items():
            self._by_name.setdefault(n.title.lower(), []).append(p)
            for a in n.aliases:
                self._by_name.setdefault(a.lower(), []).append(p)

    def resolve(self, target: str) -> Optional[str]:
        t = target.strip()
        if t.startswith("[[") and t.endswith("]]"):
            t = t[2:-2]
        t = t.split("|", 1)[0].split("#", 1)[0].strip().strip("/")
        if not t:
            return None
        low = t.lower()
        if low.endswith(".md"):
            low = low[:-3]
        if "/" in low:
            hits = [p for p in self._paths
                    if p[:-3].lower() == low or p[:-3].lower().endswith("/" + low)]
        else:
            hits = list(dict.fromkeys(self._by_name.get(low, [])))
        if not hits:
            return None
        return sorted(hits, key=lambda p: (p.count("/"), len(p), p))[0]


def _is_attachment(target: str) -> bool:
    t = target.strip()
    if "." not in t:
        return False
    return t.rsplit(".", 1)[-1].lower() in _ATTACHMENT_EXTS


def _is_blocked(blocked, path: Path) -> bool:
    """A blocked-check that fails CLOSED: if it cannot answer, the path is blocked."""
    try:
        return bool(blocked(path))
    except Exception:
        return True


def build(vault: "os.PathLike[str] | str", blocked=None) -> Graph:
    """Read every note in the vault folder and return its Graph. Never raises for a
    bad note: an unreadable or oversized one is skipped and counted in `.skipped`.

    `blocked`, when given, is a function from a Path to True/False: a folder or a note
    it says True for is neither walked nor read, and is counted as `protected`. This
    is how the "Protected from Jarvis" list keeps its promise - the note is never
    opened, not opened and then hidden."""
    root = Path(vault)
    skipped = {"unreadable": 0, "too_big": 0, "outside_vault": 0, "not_utf8": 0, "over_limit": 0, "protected": 0}
    if not root.is_dir():
        return Graph({}, skipped)
    try:
        real_root = root.resolve()
    except OSError:
        return Graph({}, skipped)
    parsed: Dict[str, Tuple[Note, List[str]]] = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        if blocked is not None:
            kept = []
            for d in dirnames:
                if _is_blocked(blocked, Path(dirpath) / d):
                    skipped["protected"] += 1
                else:
                    kept.append(d)
            dirnames[:] = kept
        for fn in sorted(filenames):
            if fn.startswith(".") or not fn.lower().endswith(".md"):
                continue
            full = Path(dirpath) / fn
            if blocked is not None and _is_blocked(blocked, full):
                skipped["protected"] += 1
                continue
            try:
                resolved = full.resolve()
                if real_root != resolved and real_root not in resolved.parents:
                    skipped["outside_vault"] += 1
                    continue
                st = full.stat()
            except OSError:
                skipped["unreadable"] += 1
                continue
            if len(parsed) >= MAX_NOTES:
                skipped["over_limit"] += 1
                continue
            if st.st_size > MAX_NOTE_BYTES:
                skipped["too_big"] += 1
                continue
            try:
                text = full.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                skipped["not_utf8"] += 1
                continue
            except OSError:
                skipped["unreadable"] += 1
                continue
            rel = full.relative_to(root).as_posix()
            parsed[rel] = _parse(rel, text.lstrip("\ufeff"), st.st_mtime, st.st_size)
    resolver = _Resolver({p: n for p, (n, _) in parsed.items()})
    notes: Dict[str, Note] = {}
    for p, (n, targets) in parsed.items():
        links: List[str] = []
        broken: List[str] = []
        for t in targets:
            hit = resolver.resolve(t)
            if hit is not None:
                if hit not in links:
                    links.append(hit)
            elif not _is_attachment(t) and t not in broken:
                broken.append(t)
        notes[p] = Note(path=n.path, title=n.title, aliases=n.aliases, tags=n.tags,
                        headings=n.headings, links=tuple(links), unresolved=tuple(broken),
                        mtime=n.mtime, size=n.size)
    return Graph(notes, skipped)
