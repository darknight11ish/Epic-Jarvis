"""jarvis_vault_tools.py - the three composite tools the AI model drives the
Obsidian vault with (the owner's ruling of 2026-11-29 21:45 PT, section 2.1).

WHY THREE AND NOT SEVEN. The audit plan first proposed seven small tools
(vault_list_notes, vault_read_note, vault_create_note, ...). The owner's ruling
chose THREE composites instead: `vault_read` (list / read / duplicates / find / links),
`vault_write` (create / append / edit / tag / rename / move / copy) and
`vault_delete` (delete / merge / empty-trash). Three schemas cost roughly 500
tokens less on the 9B model than seven and keep the Live Capability Truth Card
under its ceiling; the operations themselves are unchanged.

THE ONE CARD IS THE AGENT'S CARD. Each Tool entry is declared with a
`gate_lookup_name` that resolves through `jarvis_gate.action_for_tool` to the
action the owner already knows: `edit_vault_note` for every write,
`delete_vault_notes` for a delete or merge (into the .trash), `empty_vault_trash`
for emptying the trash (gone for good - its own card lists every file, its age
and the total size, 2026-12-13), and `notes_search` for reads. The agent
raises exactly ONE card from `prepare()`'s description before `execute()` runs,
so this module's `write()`/`delete()` functions take the already-approved scope
and pass the existing handlers a gate shim that only records the outer card -
they never raise a second one.

NEVER CARD-FREE. Every write body carries `provenance="model"` and `by="model"`.
`jarvis_notes_edit.handle_create` (and the HUD route behind it) is card-free
ONLY for a direct owner write - provenance "typed"/"voice" from the HUD client.
Forcing "model" means even a bug that dropped the outer card could not reach the
card-free branch. `write()`/`delete()` also refuse unless `approved=True` is
passed, which only the Tool's `execute()` does after the gate said yes.

READS ARE BOUNDED AND TAINT-AWARE. `read()` returns at most MAX_READ_CHARS of a
note, at most MAX_LIST notes, and a bounded duplicates scan. A note saved from
outside text is marked `source_taint: "outside_web"`, wrapped in
`<untrusted_web_derived_note>`, and latches the turn's outside-text flag - the
same shape `jarvis_notes.annotate_derived_results` gives a search result.

NOT WIRED TO THE LIVE PC YET. The module is SHIPPED, but the owner's
`[tools].enabled` does not name the three tools yet; they reach the PC on the
next deploy and stay unoffered until the settings name them (the same rule
every tool here follows).
"""

from __future__ import annotations

import difflib
import urllib.parse
from typing import Any, Optional

#: Most note text one `vault_read` read returns to the model. One note is at
#: most jarvis_notes_edit.MAX_FILE_BYTES (2 MiB) on disk; the 9B model's whole
#: working memory is about 8,000 tokens, so a read is bounded well below that.
MAX_READ_CHARS = 12_000

#: Most notes one `vault_read` list shows (the real count is still carried).
MAX_LIST = 50

#: Most duplicate groups one `vault_read` scan reports.
MAX_DUPES = 25

#: The per-card limit the delete handler itself enforces (20); repeated here so
#: the tool refuses with a sentence before the card.
MAX_DELETE = 20

READ_OPS = ("list", "read", "duplicates", "find", "links", "tags", "tasks")
WRITE_OPS = ("create", "append", "edit", "tag", "rename", "move", "copy")
DELETE_OPS = ("delete", "merge", "empty")

#: The handler for each write operation (jarvis_notes_edit's own functions).
_WRITE_HANDLERS = {
    "create": "handle_create",
    "append": "handle_append",
    "edit": "handle_save",
    "tag": "handle_tag",
    "rename": "handle_rename",
    "move": "handle_move",
    "copy": "handle_copy",
}

#: The handler for each delete operation.
_DELETE_HANDLERS = {
    "delete": "handle_delete",
    "merge": "handle_merge",
    "empty": "handle_empty_trash",
}


class _Approved:
    """The verdict the handler sees: the outer Tool card already said yes."""

    allowed = True
    outcome = "approved"
    reason = ""


def _approved_after_outer_card(action: str, detail: dict, prompt: str):
    """Gate shim passed to the handlers ONLY after the agent's own card passed.

    It never calls jarvis_gate.check: the card was raised by the agent's Tool
    gate from `prepare()`'s description (the owner's one card), and a second
    one here would ask the same question twice. It is not reachable from the
    module's public `read()`/`write()`/`delete()` without `approved=True`.
    """
    return _Approved()


def _editor():
    """jarvis_notes_edit, the vault engine (a SHIPPED module)."""
    import jarvis_notes_edit
    return jarvis_notes_edit


def _query(**kwargs) -> str:
    return urllib.parse.urlencode({k: v for k, v in kwargs.items() if v is not None})


def _refused(error: str, code: int = 400) -> dict:
    return {"ok": False, "state": "refused", "error": error, "code": code}


def _taint():
    """jarvis_notes, or None when a half-deployed install lacks it."""
    try:
        import jarvis_notes
        return jarvis_notes
    except Exception:  # noqa: BLE001
        return None


def _latch_taint() -> None:
    """Latch the turn as outside-text-shaped, the way a search result does."""
    try:
        import jarvis_gate
        jarvis_gate.latch_taint(why="notes_read")
    except Exception:  # noqa: BLE001
        pass


def _read_one(path: str) -> tuple:
    """(code, payload) from the editor's own read handler."""
    return _editor().handle_read(_query(path=path))


# ---------------------------------------------------------------------------
#   reads: list / read / duplicates
# ---------------------------------------------------------------------------


def _find(args: dict) -> dict:
    """`find`: the notes that are ABOUT the question, by meaning as well as by words.

    Read-only and bounded. The vault, the "Protected from Jarvis" list and the
    outside-text marking are the same ones list/read use; the ranking itself is
    jarvis_vault_find.py's.
    """
    query = str(args.get("query") or "").strip()
    if not query:
        return _refused("Finding notes needs a query: say what they should be about.")
    try:
        import jarvis_vault_find as VF
    except Exception:  # noqa: BLE001 - a half-deployed install
        return _refused("finding notes by meaning is not available on this install.", 503)
    try:
        E = _editor()
        vault, why = E._vault()
    except Exception as exc:  # noqa: BLE001
        return _refused(f"the notes editor is not available here ({type(exc).__name__}).", 503)
    if vault is None:
        return _refused("No notes to search: " + str(why) + ".", 503)
    try:
        limit = max(1, min(int(args.get("limit") or 8), 20))
    except (TypeError, ValueError):
        limit = 8
    out = VF.find(query, vault, limit=limit, protect=E._protection())
    if not out.get("ok"):
        return _refused(str(out.get("error") or "the notes could not be searched."), 403)
    notes = _taint()
    tainted_any = False
    for hit in out["results"]:
        hit["source_taint"] = None
        if notes is None:
            continue
        try:
            if notes.is_derived_from_outside(hit.get("path")):
                hit["source_taint"] = "outside_web"
                hit["snippet"] = notes.wrap_derived_note(hit.get("snippet") or "")
                tainted_any = True
        except Exception:  # noqa: BLE001
            pass
    if tainted_any:
        _latch_taint()
    out["kind"] = "find"
    out["more"] = "-"
    if out.get("meaning") is False:
        out["note"] = ("matched by words only: the meaning model is not available, so a note "
                       "that never uses these words may be missing")
    elif out.get("meaning_ready", 0) < out.get("pieces", 0):
        out["note"] = ("meaning is still being prepared for this vault (%d of %d pieces), so "
                       "asking again soon may find more" % (out.get("meaning_ready", 0), out.get("pieces", 0)))
    return out


def _links(args: dict) -> dict:
    """`links`: how notes connect. With `path` (a note's name or path): what links
    TO it, what it links to, the notes closest to it by links, and its broken
    links. Without `path`: a short health report of the whole vault.

    Read-only and bounded, and it returns only paths, titles and counts - never a
    note's words - so there is no outside text to mark. The vault and the
    "Protected from Jarvis" list are the same ones list/read/find use: a protected
    folder is never opened, so its notes are not in the map at all.
    """
    try:
        import jarvis_vault_graph as G
    except Exception:  # noqa: BLE001 - a half-deployed install
        return _refused("the link map is not available on this install.", 503)
    try:
        E = _editor()
        vault, why = E._vault()
    except Exception as exc:  # noqa: BLE001
        return _refused(f"the notes editor is not available here ({type(exc).__name__}).", 503)
    if vault is None:
        return _refused("No notes to map: " + str(why) + ".", 503)
    blocked = None
    try:
        guard = E._protection()
        said = guard.path_refusal(str(vault)) if guard is not None else ""
        if said:
            return _refused(str(said), 403)
        blocked = guard.blocked_path if guard is not None else None
    except Exception:  # noqa: BLE001 - fail closed: no guard answer, no map
        return _refused("the Protected from Jarvis list could not be read, so no notes were mapped.", 503)
    try:
        limit = max(1, min(int(args.get("limit") or 10), 25))
    except (TypeError, ValueError):
        limit = 10
    graph = G.build(vault, blocked)
    name = str(args.get("path") or "").strip()
    if not name:
        orphans, broken, isolated = graph.orphans(), graph.broken_links(), graph.isolated()
        return {"ok": True, "kind": "links", "scope": "vault", "notes": len(graph.notes),
                "orphans": orphans[:limit], "orphan_count": len(orphans),
                "isolated_count": len(isolated),
                "broken": [{"path": p, "target": t} for p, t in broken[:limit]],
                "broken_count": len(broken),
                "tags": dict(list(graph.all_tags().items())[:limit]),
                "more": "…" if len(orphans) > limit or len(broken) > limit else "-"}
    found = graph.find(name)
    if found is None:
        return _refused("No note called that in the vault. Use op=list or op=find to get a path.", 404)
    note = graph.notes[found]
    back, out = graph.backlinks(found), graph.outgoing(found)
    return {"ok": True, "kind": "links", "scope": "note", "path": found, "title": note.title,
            "backlinks": back[:limit], "backlink_count": len(back),
            "outgoing": out[:limit], "outgoing_count": len(out),
            "related": [{"path": p, "score": sc} for p, sc in graph.related(found, limit)],
            "broken": list(note.unresolved)[:limit], "tags": list(note.tags),
            "more": "…" if len(back) > limit or len(out) > limit else "-"}


def _tags(args: dict) -> dict:
    """`tags`: tags worth adding to ONE note, chosen only from tags the vault already uses.

    Read-only, and it cannot invent a tag: it looks at the notes closest to this
    one (by meaning, via jarvis_vault_find, and by links, via jarvis_vault_graph),
    counts the tags those neighbours carry, and offers the commonest ones this note
    does not have yet. Every suggestion names the neighbours that carry it, so the
    owner (and the model) can see WHY. Nothing is written: adding one is a separate
    vault_write op=tag with its one approval card. Words of notes are never
    returned, only paths, titles and tags; the vault and the "Protected from Jarvis"
    list are the same ones find/links use, and no guard answer means no suggestion.
    """
    name = str(args.get("path") or "").strip()
    if not name:
        return _refused("Suggesting tags needs a path: the note to tag (from op=list or op=find).")
    try:
        import jarvis_vault_graph as G
        import jarvis_vault_find as VF
    except Exception:  # noqa: BLE001 - a half-deployed install
        return _refused("tag suggestions are not available on this install.", 503)
    try:
        E = _editor()
        vault, why = E._vault()
    except Exception as exc:  # noqa: BLE001
        return _refused(f"the notes editor is not available here ({type(exc).__name__}).", 503)
    if vault is None:
        return _refused("No notes to look through: " + str(why) + ".", 503)
    try:
        guard = E._protection()
        said = guard.path_refusal(str(vault)) if guard is not None else ""
        if said:
            return _refused(str(said), 403)
        blocked = guard.blocked_path if guard is not None else None
    except Exception:  # noqa: BLE001 - fail closed
        return _refused("the Protected from Jarvis list could not be read, so no tags were suggested.", 503)
    try:
        limit = max(1, min(int(args.get("limit") or 5), 10))
    except (TypeError, ValueError):
        limit = 5
    graph = G.build(vault, blocked)
    found = graph.find(name)
    if found is None:
        return _refused("No note called that in the vault. Use op=list or op=find to get a path.", 404)
    note = graph.notes[found]
    have = {t.lower() for t in note.tags}
    votes: dict = {}

    def _vote(path: str, weight: float) -> None:
        other = graph.notes.get(path)
        if other is None or path == found:
            return
        for tag in other.tags:
            if tag.lower() in have:
                continue
            slot = votes.setdefault(tag.lower(), {"tag": tag, "score": 0.0, "from": []})
            slot["score"] += weight
            if path not in slot["from"]:
                slot["from"].append(path)

    for path, sc in graph.related(found, 10):
        _vote(path, 1.0 + min(int(sc), 3) * 0.25)
    meaning = None
    query = (note.title or found) + " " + " ".join(sorted(have))
    try:
        out = VF.find(query, vault, limit=10, protect=E._protection())
        if out.get("ok"):
            meaning = bool(out.get("meaning"))
            for hit in out.get("results") or []:
                _vote(str(hit.get("path") or ""), 1.0)
    except Exception:  # noqa: BLE001 - links alone still answer
        pass
    ranked = sorted(votes.values(), key=lambda v: (-v["score"], v["tag"]))[:limit]
    result = {"ok": True, "kind": "tags", "path": found, "title": note.title,
              "has": list(note.tags),
              "suggestions": [{"tag": v["tag"], "neighbours": len(v["from"]),
                               "seen_on": v["from"][:3]} for v in ranked],
              "from_vocabulary": True, "more": "-"}
    if not ranked:
        result["note"] = "no tag the vault already uses fits better than what this note has"
    if meaning is False:
        result["note"] = (result.get("note", "") + "; matched by words and links only "
                          "(the meaning model is not available)").lstrip("; ")
    return result


def _tasks(args: dict) -> dict:
    """`tasks`: the open boxes in the vault, most pressing first
    (jarvis_note_tasks). The words are the notes' own, so the turn is marked as
    having read notes exactly as find is."""
    try:
        import jarvis_note_tasks as NT
    except Exception:  # noqa: BLE001 - a half-deployed install
        return _refused("finding to-dos in notes is not available on this install.", 503)
    try:
        limit = max(1, min(int(args.get("limit") or NT.NEAR_TERM), 30))
    except (TypeError, ValueError):
        limit = NT.NEAR_TERM
    out = NT.near_term_now(limit=limit)
    if not out.get("ok"):
        return _refused("No to-dos to read: " + str(out.get("why")) + ".", 503)
    tasks = [{"text": t["text"], "note": t["path"], "why": t["why"],
              "from_outside_text": t["outside"]} for t in out["tasks"]]
    if any(t["from_outside_text"] for t in tasks):
        _latch_taint()
    return {"ok": True, "kind": "tasks", "open": out["open"], "shown": len(tasks),
            "tasks": tasks}


def read(args: dict) -> dict:
    """A bounded read of the vault: `list`, one note, or a duplicates scan.

    Read-only: the handlers behind this ask no card and write nothing. Every
    answer is bounded (MAX_LIST / MAX_READ_CHARS / MAX_DUPES) and the real
    counts are carried so the model can say what it did not see.
    """
    if not isinstance(args, dict):
        return _refused("The vault tool needs the action to take.")
    op = str(args.get("op") or "list").strip().lower()
    if op not in READ_OPS:
        return _refused("The vault action must be list, read, duplicates, find, links, tags or tasks.")
    if op == "find":
        return _find(args)
    if op == "tasks":
        return _tasks(args)
    if op == "links":
        return _links(args)
    if op == "tags":
        return _tags(args)
    try:
        E = _editor()
    except Exception as exc:  # noqa: BLE001
        return _refused(f"the notes editor is not available here ({type(exc).__name__}).", 503)
    if op == "list":
        query = str(args.get("query") or "").strip()
        code, out = E.handle_list(_query(q=query) if query else "")
        if code != 200:
            return _refused(str(out.get("error") or "the vault could not be listed."), code)
        notes = list(out.get("notes") or [])[:MAX_LIST]
        return {"ok": True, "kind": "list", "count": int(out.get("count") or 0),
                "shown": len(notes), "truncated": bool(out.get("truncated") or
                                                       int(out.get("count") or 0) > len(notes)),
                "notes": notes, "more": "-" if int(out.get("count") or 0) <= len(notes) else "more"}
    if op == "read":
        path = str(args.get("path") or "").strip()
        if not path:
            return _refused("Reading one note needs a path from a list.")
        code, out = _read_one(path)
        if code != 200:
            return _refused(str(out.get("error") or "no note was read."), code)
        text = str(out.get("text") or "")
        tainted = False
        notes = _taint()
        if notes is not None:
            try:
                tainted = bool(notes.is_derived_from_outside(out.get("path") or path))
                if tainted:
                    text = notes.wrap_derived_note(text)
                    _latch_taint()
            except Exception:  # noqa: BLE001
                tainted = False
        bounded = len(text) > MAX_READ_CHARS
        return {"ok": True, "kind": "read", "path": out.get("path"),
                "sha256": out.get("sha256"), "size": out.get("size"),
                "text": text[:MAX_READ_CHARS], "truncated": bounded,
                "source_taint": "outside_web" if tainted else None,
                "more": "…" if bounded else "-"}
    # duplicates: a bounded, read-only scan. Exact copies (same sha256) and the
    # same title in two different folders are both reported; `untitled*` notes
    # are left out on purpose (Obsidian makes them on paste, they are not the
    # owner's writing).
    code, out = E.handle_list("")
    if code != 200:
        return _refused(str(out.get("error") or "the vault could not be listed."), code)
    notes = [n for n in (out.get("notes") or [])
             if not str(n.get("title") or "").strip().lower().startswith("untitled")]
    scanned = len(notes)
    by_name: dict = {}
    for n in notes:
        title = str(n.get("title") or "").strip().lower()
        if title:
            by_name.setdefault(title, []).append(n)
    by_size: dict = {}
    for n in notes:
        by_size.setdefault(int(n.get("size") or 0), []).append(n)
    groups = []
    seen_pairs = set()
    for title, rows in sorted(by_name.items()):
        if len(rows) > 1:
            key = tuple(sorted(r.get("path") for r in rows))
            if key not in seen_pairs:
                seen_pairs.add(key)
                groups.append({"reason": "same name in two different folders",
                               "title": title,
                               "paths": [r.get("path") for r in rows]})
    for size, rows in sorted(by_size.items()):
        if len(rows) < 2 or size == 0:
            continue
        same = []
        for n in rows:
            code2, got = _read_one(str(n.get("path") or ""))
            if code2 == 200 and got.get("sha256"):
                same.append((str(got.get("sha256")), str(n.get("path") or "")))
        same.sort()
        i = 0
        while i < len(same):
            j = i + 1
            while j < len(same) and same[j][0] == same[i][0]:
                j += 1
            if j - i > 1:
                paths = [p for _sha, p in same[i:j]]
                key = tuple(sorted(paths))
                if key not in seen_pairs:
                    seen_pairs.add(key)
                    groups.append({"reason": "identical copies (same bytes)",
                                   "title": str(styles_title(paths[0])),
                                   "paths": paths})
            i = j
    return {"ok": True, "kind": "duplicates", "scanned": scanned,
            "groups": groups[:MAX_DUPES], "count": len(groups),
            "more": "…" if len(groups) > MAX_DUPES else "-"}


def styles_title(path: str) -> str:
    """A path's file name without its extension (the note's title)."""
    name = str(path or "").replace("\\", "/").rsplit("/", 1)[-1]
    return name.rsplit(".", 1)[0] if "." in name else name


# ---------------------------------------------------------------------------
#   writes: create / append / edit / tag / rename / move / copy
# ---------------------------------------------------------------------------


def _write_body(op: str, args: dict) -> dict:
    """The handler body for one write op, with provenance forced to "model"."""
    path = str(args.get("path") or "").strip()
    text = args.get("text")
    expected = str(args.get("expected_sha256") or "").strip().lower()
    if op == "create":
        if not path:
            raise ValueError("vault_write op=create needs a path.")
        if not isinstance(text, str):
            raise ValueError("vault_write op=create needs the note's text.")
        return {"path": path, "text": text}
    if op in ("append", "edit"):
        if not path:
            raise ValueError(f"vault_write op={op} needs a path (from a read).")
        if not isinstance(text, str):
            raise ValueError(f"vault_write op={op} needs the new text.")
        if len(expected) != 64:
            raise ValueError(f"vault_write op={op} needs expected_sha256 from vault_read.")
        return {"path": path, "text": text, "expected_sha256": expected}
    if op == "tag":
        if not path:
            raise ValueError("vault_write op=tag needs a path (from a read).")
        if len(expected) != 64:
            raise ValueError("vault_write op=tag needs expected_sha256 from vault_read.")
        return {"path": path, "tag": str(args.get("tag") or ""),
                "action": str(args.get("tag_action") or "add"),
                "where": str(args.get("where") or "auto"),
                "expected_sha256": expected}
    if op == "rename":
        if not path or not str(args.get("title") or "").strip():
            raise ValueError("vault_write op=rename needs path and title.")
        return {"path": path, "title": str(args.get("title") or "").strip()}
    if op == "move":
        if not path or not str(args.get("folder") or "").strip():
            raise ValueError("vault_write op=move needs path and folder.")
        return {"path": path, "folder": str(args.get("folder") or "").strip(),
                "create_folder": bool(args.get("create_folder"))}
    if op == "copy":
        if not path:
            raise ValueError("vault_write op=copy needs a path.")
        body = {"path": path}
        as_title = str(args.get("as") or "").strip()
        if as_title:
            body["as"] = as_title
        return body
    raise ValueError("The vault change must be one of: " + ", ".join(WRITE_OPS) + ".")


# ---------------------------------------------------------------------------
#   The card's words: what a write will put in the note, shown in full
# ---------------------------------------------------------------------------
#
# The AI composes these words, so the owner has to be able to read them before
# saying yes (the owner's ruling "1A 2A", 2026-11-30: the AI drafts, the card
# shows the exact text, then it saves). Until then the card named only a count
# ("Add 412 characters to X.md"). Nothing here is cut: a card too long to show
# whole is refused by the agent's own `_card_would_be_cut`, never trimmed.
# While the owner's hidden lists (or the App lock) hide words, only counts are
# shown, the same rule the editor's own cards follow.

WORDS_END = "(End of the new words.)"
CHANGES_END = "(End of the changes.)"


def _shown(text: str) -> str:
    """`text` as a card draws it: one kind of line ending, no blank tail."""
    return str(text or "").replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")


def _one_line(value: Any) -> str:
    """A path or title on one line, so it can never add lines to a card."""
    return " ".join(str(value or "").split())


def _words_hidden() -> bool:
    try:
        return bool(_editor()._hidden_lists())
    except Exception:  # noqa: BLE001 - the editor is missing: nothing is hidden
        return False


def _changes(old: str, new: str) -> tuple:
    """`(blocks, taken_out, put_in)`: only the lines that differ, in order."""
    a, b = _shown(old).split("\n"), _shown(new).split("\n")
    blocks, out_count, in_count = [], 0, 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if tag == "equal":
            continue
        lines = [f"At line {i1 + 1}:"]
        lines += ["- " + (line or "(blank line)") for line in a[i1:i2]]
        lines += ["+ " + (line or "(blank line)") for line in b[j1:j2]]
        out_count += i2 - i1
        in_count += j2 - j1
        blocks.append("\n".join(lines))
    return blocks, out_count, in_count


def card_text(args: dict) -> tuple:
    """`(words, why)` for a create, append or edit card; `why` means refuse.

    `words` is the whole of what will be written: the new note, the added
    words, or (edit) every line taken out and put in. An edit reads the note to
    work that out, and refuses before any card when it cannot, or when the note
    changed since it was read - the write would refuse it anyway.
    """
    op = str(args.get("op") or "").strip().lower()
    path = _one_line(args.get("path"))
    text = args.get("text")
    if not isinstance(text, str):
        return "", "text must be the words to write, as text."
    words = _shown(text)
    hidden = _words_hidden()
    unseen = "not shown because your lists are hidden"
    if op in ("create", "append"):
        if hidden:
            head = (f"create the note {path}" if op == "create"
                    else f"add words to the end of {path}")
            return f"{head}: {len(words)} characters ({unseen}).", ""
        head = (f"create the note {path} with these words" if op == "create"
                else f"add these words to the end of {path}")
        return f"{head}:\n\n{words}\n\n{WORDS_END}", ""
    if op != "edit":
        return "", "only create, append and edit have words to show."
    try:
        code, note = _read_one(str(args.get("path") or "").strip())
    except Exception as exc:  # noqa: BLE001
        return "", f"the note could not be read ({type(exc).__name__}), so nobody was asked."
    if code != 200:
        return "", str(note.get("error") or "the note could not be read.")
    expected = str(args.get("expected_sha256") or "").strip().lower()
    if str(note.get("sha256") or "").lower() != expected:
        return "", ("that note changed since it was read; read it again with "
                    "vault_read and use the new sha256.")
    old = str(note.get("text") or "")
    blocks, taken, put = _changes(old, text)
    keep = "A copy of the old note is kept first."
    if not blocks:
        if old == text:
            return "", "the new text is the same as the note, so there is nothing to change."
        return (f"change only the line endings or the blank lines at the very end "
                f"of {path}. {keep}"), ""
    if hidden:
        return (f"change the note {path}: {taken} line(s) taken out and {put} put in "
                f"({unseen}). {keep}"), ""
    return (f"change the note {path}. {keep} Lines starting with - are taken out; "
            "lines starting with + are put in.\n\n" + "\n\n".join(blocks)
            + f"\n\n{CHANGES_END}"), ""


def write(args: dict, *, approved: bool = False) -> dict:
    """One write, under the ONE `edit_vault_note` card the agent already took.

    `approved=True` is passed only by the Tool's execute(), after the gate said
    yes; a direct call refuses instead of writing. Provenance is forced to
    "model", so the editor's card-free owner-write branch can never apply.
    """
    if not approved:
        return _refused("This change needs the approval card first; nothing was written.")
    if not isinstance(args, dict):
        return _refused("The vault tool needs the change to make.")
    op = str(args.get("op") or "").strip().lower()
    if op not in WRITE_OPS:
        return _refused("The vault change must be one of: " + ", ".join(WRITE_OPS) + ".")
    try:
        body = _write_body(op, args)
    except ValueError as exc:
        return _refused(str(exc))
    body["provenance"] = "model"
    body["by"] = "model"
    try:
        E = _editor()
        handler = getattr(E, _WRITE_HANDLERS[op])
    except Exception as exc:  # noqa: BLE001
        return _refused(f"the notes editor is not available here ({type(exc).__name__}).", 503)
    try:
        code, out = handler(body, gate_check=_approved_after_outer_card)
    except Exception as exc:  # noqa: BLE001
        return _refused(f"the write raised {type(exc).__name__}.", 500)
    out = dict(out or {})
    out.setdefault("ok", code in (200, 201, 202))
    out["code"] = code
    return out


# ---------------------------------------------------------------------------
#   deletes: delete / merge / empty-trash
# ---------------------------------------------------------------------------


def _delete_body(op: str, args: dict) -> tuple:
    """(body, why) for one delete op; `why` non-empty means refuse."""
    if op == "empty":
        return None, ""
    paths = args.get("paths")
    if not isinstance(paths, list) or not paths:
        return None, "vault_delete op=" + op + " needs paths: one to twenty notes from a read."
    paths = [str(p or "").strip() for p in paths]
    if any(not p for p in paths):
        return None, "vault_delete paths must all be non-empty."
    if len(paths) > MAX_DELETE:
        return None, f"vault_delete moves at most {MAX_DELETE} notes per card; this names {len(paths)}."
    if op == "delete":
        return {"paths": paths}, ""
    into = str(args.get("into") or "").strip()
    if not into:
        return None, "vault_delete op=merge needs into: the note that survives."
    return {"into": into, "paths": paths}, ""


def empty_trash_card() -> tuple:
    """(card words, file names) for emptying the trash, or (None, why).

    The chat's card for op=empty is built HERE from the trash folder as it is
    now, with the notes editor's own words (`_trash_prompt_detail`): every
    file, how many days old it is, the count and the total size - the same
    card the apps' own "Empty trash" shows. The names are kept so `delete()`
    can refuse if the folder changed between the card and the yes.
    """
    try:
        E = _editor()
        vault, why = E._vault()
    except Exception as exc:  # noqa: BLE001
        return None, f"the notes editor is not available here ({type(exc).__name__})."
    if vault is None:
        return None, "the Obsidian vault could not be found: " + str(why or "") + "."
    rows = E._trash_rows(vault)
    if not rows:
        return None, E.TRASH_EMPTY_SAID
    if len(rows) > MAX_DELETE:
        return None, (f"the vault's trash folder holds {len(rows)} files and I empty "
                      f"at most {MAX_DELETE} at a time. Empty it in Explorer instead.")
    prompt, _detail = E._trash_prompt_detail(rows)
    return prompt, [r["rel"] for r in rows]


def _trash_changed(expected) -> str:
    """Plain words when the trash no longer holds exactly the files the card listed."""
    try:
        E = _editor()
        vault, _why = E._vault()
        now = sorted(r["rel"] for r in E._trash_rows(vault)) if vault is not None else None
    except Exception:  # noqa: BLE001
        now = None
    if now is None or now != sorted(str(x) for x in expected):
        return ("The trash folder changed since the card was shown, so nothing was "
                "deleted. Ask again to see the new list.")
    return ""


def delete(args: dict, *, approved: bool = False, expected_trash=None) -> dict:
    """One delete/merge/empty-trash, after the ONE card for it said yes.

    A delete or merge was asked under `delete_vault_notes`; an empty-trash under
    `empty_vault_trash`. `expected_trash` is the list of files that card named
    (op=empty only): if the folder no longer matches it, nothing is deleted."""
    if not approved:
        return _refused("This deletion needs the approval card first; nothing was moved.")
    if not isinstance(args, dict):
        return _refused("The vault tool needs the action to take.")
    op = str(args.get("op") or "").strip().lower()
    if op not in DELETE_OPS:
        return _refused("The vault action must be one of: " + ", ".join(DELETE_OPS) + ".")
    body, why = _delete_body(op, args)
    if why:
        return _refused(why)
    if op == "empty" and expected_trash is not None:
        changed = _trash_changed(expected_trash)
        if changed:
            return _refused(changed, 409)
    try:
        E = _editor()
        handler = getattr(E, _DELETE_HANDLERS[op])
    except Exception as exc:  # noqa: BLE001
        return _refused(f"the notes editor is not available here ({type(exc).__name__}).", 503)
    try:
        if op == "empty":
            code, out = handler(None, gate_check=_approved_after_outer_card)
        else:
            body["provenance"] = "model"
            body["by"] = "model"
            code, out = handler(body, gate_check=_approved_after_outer_card)
    except Exception as exc:  # noqa: BLE001
        return _refused(f"the delete raised {type(exc).__name__}.", 500)
    out = dict(out or {})
    out.setdefault("ok", code in (200, 201, 202))
    out["code"] = code
    return out
