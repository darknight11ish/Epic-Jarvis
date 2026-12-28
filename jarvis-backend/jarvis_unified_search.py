"""jarvis_unified_search.py - one search box over everything Atlas keeps (2026-12-27).

NEW MODULE, shipped whole. The owner's ask: one search bar on both apps that
matches ideas as well as words, filters by kind and date, says why each result
matched, and has a "depth" toggle beside the search button for looking inside
files, screenshots, email notes and recordings. docs/JARVIS-API.md section
"One search".

    GET  /api/find            what can be searched, and the chat-meaning switch
    POST /api/find            {"q", "depth": "quick"|"deep", "types": [...]?,
                               "since"?, "until"?, "app_locked"?,
                               "hide_memory_lists"?}
    POST /api/find/settings   {"chats_by_meaning": true|false}

IT ADDS NO INDEX OF ITS OWN except the chat fingerprints (jarvis_chat_meaning).
Every other place is searched by the search that already owns it, so each
place keeps its own rules and switches.

PRIVACY
  * Results carry a short snippet for the screen only. Nothing here is handed
    to a model, learned from, or sent anywhere off this PC.
  * The search words are not logged, audited or kept.
  * A place switched off in "Search everywhere" is off here too.
  * App lock / "Hide memory lists and chat history" leave out everything but
    file names. Memory off leaves facts out. When reading files asks first,
    files and recordings are left out.
  * Words from files, mail, notes and screenshots are other people's words:
    they are shown, never followed.

Stdlib only; ASCII only.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Callable, Optional

import jarvis_search_everywhere as SE

PATH = "/api/find"
SETTINGS_PATH = "/api/find/settings"

#: (id, label, depth). "quick" places are searched by both depths; "deep" ones
#: only when the depth toggle is on. Files are names when quick, contents too
#: when deep.
KINDS = (
    ("chats", "Old chats", "quick"),
    ("facts", "Saved facts", "quick"),
    ("notes", "Notes", "quick"),
    ("files", "Files", "quick"),
    ("email", "Email", "deep"),
    ("screenshots", "Screenshots", "deep"),
    ("photos", "Photos", "deep"),
    ("recordings", "Recordings", "deep"),
)
LABELS = {k: label for k, label, _ in KINDS}
DEPTHS = ("quick", "deep")
#: Results asked of each place.
PER_KIND = 8
MAX_RESULTS = 60
SNIPPET_CHARS = 220
RRF_K = 60

_STOP = frozenset("a an the my our your his her their this that these those any some about of for to "
                  "from and or with on in at is it was were be i me we you do did does what where when "
                  "which who how".split())


class _Skip(Exception):
    """A place that is not searched, with why in words."""


def query_words(q: str) -> list:
    words = [w for w in re.findall(r"\w+", str(q or "").lower(), re.UNICODE)
             if len(w) >= 2 and w not in _STOP]
    return list(dict.fromkeys(words))


def _matched(words: list, *texts) -> list:
    hay = " ".join(str(t or "") for t in texts).lower()
    return [w for w in words if w in hay]


def _short(text, words: list = ()) -> str:
    """One line of at most SNIPPET_CHARS, centred on the first matched word."""
    s = " ".join(str(text or "").split())
    if len(s) <= SNIPPET_CHARS:
        return s
    low = s.lower()
    at = min([i for i in (low.find(w) for w in words) if i >= 0], default=0)
    start = max(0, at - SNIPPET_CHARS // 3)
    cut = s[start:start + SNIPPET_CHARS]
    return ("..." if start else "") + cut + ("..." if start + SNIPPET_CHARS < len(s) else "")


def _item(kind: str, ident, title, snippet, when, why, words: list, opener: dict) -> dict:
    matched = _matched(words, title, snippet)
    if why is None:
        why = "words" if matched else "meaning"
    return {"type": kind, "label": LABELS[kind], "id": str(ident),
            "title": " ".join(str(title or "").split())[:140],
            "snippet": _short(snippet, matched), "when": float(when or 0), "why": why,
            "matched": matched, "open": opener}


def _mtime(path) -> float:
    try:
        return os.path.getmtime(str(path))
    except OSError:
        return 0.0


# --------------------------------------------------------------------------
#   Each place, by the search that owns it
# --------------------------------------------------------------------------

def _chats(q: str, words: list, ctx: dict) -> list:
    import jarvis_chat_log as CL
    import jarvis_chat_meaning as CM
    log = ctx.get("chat_log") or CL._log()
    out = log.search(q, limit=PER_KIND)
    if not out.get("query_ok", True):
        out = {"conversations": []}
    rows = {c["id"]: c for c in out.get("conversations") or []}
    ranked = {cid: 1.0 / (RRF_K + r) for r, cid in enumerate(rows, 1)}
    hits: dict = {}
    emb = ctx.get("embedder")
    meaning_note = {"on": CM.enabled(), "model": emb is not None, "ready": 0, "total": 0}
    if meaning_note["on"] and emb is not None:
        import jarvis_documents as D
        try:
            CM.index(log, emb)
            meaning_note["ready"], meaning_note["total"] = CM.progress(log, emb)
            if meaning_note["ready"] < meaning_note["total"]:
                CM.fill_in_background(log, emb)
            qv = D._query_vector(emb, q)
            hits = CM.scores(log, emb, qv) if qv else {}
        except Exception:                                     # noqa: BLE001
            hits = {}
        near = sorted(hits, key=lambda c: -hits[c][0])[:PER_KIND]
        for r, cid in enumerate(near, 1):
            ranked[cid] = ranked.get(cid, 0.0) + 1.0 / (RRF_K + r)
    ctx["meaning"] = meaning_note
    extra = [cid for cid in ranked if cid not in rows]
    meta = _chat_meta(log, extra) if extra else {}
    items = []
    for cid in sorted(ranked, key=lambda c: -ranked[c])[:PER_KIND]:
        row = rows.get(cid)
        if row is not None:
            why = "both" if cid in hits else "words"
            title, when, snippet = row.get("title"), row.get("updated"), row.get("snippet")
        else:
            if cid not in meta:
                continue
            why = "meaning"
            title, when = meta[cid]
            _, idx, part = hits[cid]
            snippet = CM.passage(log, cid, idx, part)
        items.append(_item("chats", cid, title or "Untitled chat", snippet, when, why, words,
                           {"kind": "chat", "id": cid}))
    return items


def _chat_meta(log, ids: list) -> dict:
    from contextlib import closing
    aead = log._cipher()
    marks = ",".join("?" * len(ids))
    with log._lock, closing(log._connect()) as c:
        rows = c.execute("SELECT id, title, updated FROM conversations WHERE id IN (%s)" % marks,
                         ids).fetchall()
    return {cid: (log._title(aead, cid, blob), updated) for cid, blob, updated in rows}


def _facts(q: str, words: list, ctx: dict) -> list:
    import jarvis_memory
    store = ctx.get("memory") or jarvis_memory.store()
    try:
        found = store.search(q, k=PER_KIND, topics="use", every_project=True) or []
    except TypeError:                   # a memory module from before projects
        found = store.search(q, k=PER_KIND, topics="use") or []
    items = []
    for f in found[:PER_KIND]:
        text = str(f.get("text") or "")
        items.append(_item("facts", f.get("id"), text, "", f.get("created"), None, words,
                           {"kind": "fact", "id": f.get("id")}))
    return items


def _notes(q: str, words: list, ctx: dict) -> list:
    import jarvis_notes_edit as NE
    import jarvis_vault_find as VF
    vault, why = NE._vault()
    if vault is None:
        raise _Skip("No notes folder is set up: " + str(why) + ".")
    out = VF.find(q, vault, limit=PER_KIND, protect=NE._protection(),
                  embedder=ctx.get("embedder"))
    if not out.get("ok"):
        raise _Skip(str(out.get("error") or "Notes could not be searched."))
    items = []
    for hit in out.get("results") or []:
        path = hit.get("path")
        items.append(_item("notes", path, hit.get("title"), hit.get("snippet"),
                           _mtime(Path(vault) / str(path)), hit.get("how"), words,
                           {"kind": "note", "path": path, "title": hit.get("title")}))
    return items


def _files(q: str, words: list, ctx: dict) -> list:
    import jarvis_documents as D
    if not D.folders():
        raise _Skip("No folders are listed under \"Folders Atlas may look in\".")
    got: dict = {}
    if ctx.get("depth") == "deep":
        out = D.search(q, embedder=ctx.get("embedder")) or {}
        meant = "meaning" in str(out.get("ranked_by") or "")
        for r in out.get("results") or []:
            path = str(r.get("path") or "")
            snippet = str(r.get("snippet") or "").replace(D.OUTSIDE_LABEL, "")
            why = None if not meant else ("both" if _matched(words, r.get("name"), snippet)
                                          else "meaning")
            got[path] = _item("files", path, r.get("name"), snippet, _mtime(path), why, words,
                              {"kind": "file", "path": path})
    for r in (D.find(q) or {}).get("found") or []:
        path = str(r.get("path") or "")
        if path not in got and len(got) < PER_KIND:
            got[path] = _item("files", path, r.get("name"), "", _mtime(path), "name", words,
                              {"kind": "file", "path": path})
    return list(got.values())[:PER_KIND]


def _email(q: str, words: list, ctx: dict) -> list:
    import jarvis_mail_notes as MN
    rows = MN.rows(log=ctx.get("reading_log"))
    if not rows:
        raise _Skip("Only Atlas's short notes about new email can be searched so far, and there "
                    "are none. Turn on email notes in Settings; full email search is being built.")
    items = []
    for entry, lines in rows:
        text = " ".join(str(ln.get("text") or "") for ln in lines if not ln.get("gone")
                        and not ln.get("held"))
        sender = str(entry.extra.get("from") or "")
        if not words or len(_matched(words, sender, text)) < max(1, (len(words) + 1) // 2):
            continue
        items.append(_item("email", entry.item, sender or "Email", text, entry.extra.get("at"),
                           "words", words, {"kind": "email-note"}))
        if len(items) >= PER_KIND:
            break
    return items


def _screenshots(q: str, words: list, ctx: dict) -> list:
    import jarvis_reading_log as RL
    import jarvis_screenshot_words as SW
    if not SW.enabled():
        raise _Skip("Screenshot search is off. Turn it on in Settings, Limits.")
    root = SW.folder()
    if root is None:
        raise _Skip(SW.no_folder_words())
    log = ctx.get("reading_log") or RL.get_log()
    entries = [e for e in log.entries(SW.SOURCE) if e.extra.get("folder") == str(root)]
    if not entries:
        raise _Skip(SW.NOT_READ)
    items = []
    for h in SW.search(q, entries):
        path = str(Path(root) / h["rel"])
        items.append(_item("screenshots", path, h["rel"], h["line"], h.get("taken"), "words",
                           words, {"kind": "file", "path": path}))
    return items


def _photos(q: str, words: list, ctx: dict) -> list:
    import jarvis_photo_search as PS
    if not PS.enabled():
        raise _Skip("Photo search is off.")
    doc = PS.load_index(log=ctx.get("reading_log"))
    if not doc.get("photos"):
        raise _Skip("Your photos are not indexed yet. Say \"index my photos\".")
    folder = str(doc.get("folder") or "")
    items = []
    for h in PS.search(q, doc)[:PER_KIND]:
        path = str(Path(folder) / h["rel"]) if folder else h["rel"]
        items.append(_item("photos", path, h["rel"], h.get("caption"), h.get("taken"), "words",
                           words, {"kind": "file", "path": path}))
    return items


def _recordings(q: str, words: list, ctx: dict) -> list:
    import jarvis_media_index as MI
    # index_at_most=0: a search never stops to transcribe a new recording.
    out = MI.search(q, index_at_most=0, limit=PER_KIND)
    if out.get("off"):
        raise _Skip("Searching inside recordings is off.")
    if not out.get("ok"):
        raise _Skip(str(out.get("error") or "Recordings could not be searched."))
    items = []
    for m in out.get("matches") or []:
        path = str(m.get("path") or "")
        items.append(_item("recordings", "%s@%s" % (path, m.get("start")), m.get("name"),
                           m.get("text"), _mtime(path), "words", words,
                           {"kind": "file", "path": path, "at": m.get("start")}))
    return items


SEARCHERS: dict = {"chats": _chats, "facts": _facts, "notes": _notes, "files": _files,
                   "email": _email, "screenshots": _screenshots, "photos": _photos,
                   "recordings": _recordings}


# --------------------------------------------------------------------------
#   The search
# --------------------------------------------------------------------------

def _embedder():
    try:
        import jarvis_documents as D
        return D.document_embedder()
    except Exception:
        return None


def _memory_on() -> bool:
    try:
        return int(os.environ.get("JARVIS_MEMORY_K", "5")) > 0
    except ValueError:
        return True


def _epoch(v) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if v > 0 else None


def search(words, *, depth: str = "quick", types=None, since=None, until=None,
           hidden: Optional[bool] = None, files_tier: Optional[str] = None,
           memory_on: Optional[bool] = None, searchers: Optional[dict] = None,
           context: Optional[dict] = None) -> dict:
    """{"ok", "query", "depth", "results", "types", "meaning", "why"}. Never
    raises: a place that fails says so in its row and the others still answer."""
    q = re.sub(r"\s+", " ", str(words or "")).strip()
    depth = depth if depth in DEPTHS else "quick"
    out = {"ok": True, "query": q, "depth": depth, "results": [], "types": [],
           "meaning": {}, "why": ""}
    why = SE.query_problem(q)
    if why:
        out.update(ok=False, why=why)
        return out
    wanted = None
    if isinstance(types, (list, tuple)):
        wanted = {str(t) for t in types}
    since, until = _epoch(since), _epoch(until)
    dated = since is not None or until is not None
    hidden = SE._hidden() if hidden is None else bool(hidden)
    tier = (files_tier if files_tier is not None else SE._files_tier()).lower()
    memory_on = _memory_on() if memory_on is None else bool(memory_on)
    everywhere = SE.switches()
    run = dict(SEARCHERS)
    if searchers:
        run.update(searchers)
    terms = query_words(q)
    ctx = dict(context or {})
    ctx["depth"] = depth
    if "embedder" not in ctx:
        ctx["embedder"] = _embedder()
    results = []
    for kind, label, level in KINDS:
        row = {"id": kind, "label": label, "depth": level, "count": 0, "searched": False,
               "why_not": ""}
        out["types"].append(row)
        if wanted is not None and kind not in wanted:
            continue
        if level == "deep" and depth != "deep":
            row["why_not"] = "Turn on the deeper search to include this."
            continue
        if everywhere.get(kind) is False:
            row["why_not"] = "Switched off in Settings, Search everywhere."
            continue
        if hidden and kind != "files":
            row["why_not"] = "Left out while memory lists and chat history are hidden."
            continue
        if kind == "facts" and not memory_on:
            row["why_not"] = "Memory is switched off on this PC."
            continue
        if kind in ("files", "recordings") and tier not in ("auto", "notify"):
            row["why_not"] = "Left out because reading files asks first on this PC."
            continue
        try:
            if hidden and kind == "files":
                # Names only while hidden, never what is inside.
                got = run[kind](q, terms, dict(ctx, depth="quick")) or []
            else:
                got = run[kind](q, terms, ctx) or []
        except _Skip as exc:
            row["why_not"] = str(exc)
            continue
        except Exception as exc:                              # noqa: BLE001
            row["why_not"] = "%s could not be searched just now (%s)." % (label,
                                                                          type(exc).__name__)
            continue
        row["searched"] = True
        if dated:
            got = [i for i in got if i["when"]
                   and (since is None or i["when"] >= since)
                   and (until is None or i["when"] < until)]
        row["count"] = len(got)
        for rank, item in enumerate(got, 1):
            exact = 1.0 / RRF_K if terms and len(item["matched"]) == len(terms) else 0.0
            item["score"] = round(1.0 / (RRF_K + rank) + exact, 6)
            results.append(item)
    results.sort(key=lambda i: (-i["score"], -i["when"]))
    out["results"] = results[:MAX_RESULTS]
    out["meaning"] = ctx.get("meaning") or {"model": ctx.get("embedder") is not None}
    return out


def view(said: str = "") -> dict:
    import jarvis_chat_meaning as CM
    out = {"ok": True,
           "types": [{"id": k, "label": label, "depth": d} for k, label, d in KINDS],
           "chats_by_meaning": CM.enabled()}
    if said:
        out["said"] = said
    return out


# --------------------------------------------------------------------------
#   The routes
# --------------------------------------------------------------------------

def handle_get(route: str) -> tuple:
    if route != PATH:
        return 404, {"error": "that address is not a Jarvis route"}
    return 200, view()


def handle_post(route: str, body) -> tuple:
    if not isinstance(body, dict):
        return 400, {"ok": False, "why": "Send the search as JSON."}
    if route == SETTINGS_PATH:
        on = body.get("chats_by_meaning")
        if not isinstance(on, bool):
            return 400, {"ok": False, "why": "\"chats_by_meaning\" must be true or false."}
        import jarvis_chat_meaning as CM
        try:
            said = CM.set_enabled(on).get("said", "")
        except OSError as exc:
            return 500, {"ok": False, "why": "The setting could not be saved (%s)."
                                              % type(exc).__name__}
        return 200, view(said)
    if route != PATH:
        return 404, {"error": "that address is not a Jarvis route"}
    q = body.get("q")
    if not isinstance(q, str):
        return 400, {"ok": False, "why": "\"q\" must be the words to search for."}
    hidden = SE._hidden() or body.get("app_locked") is True or body.get("hide_memory_lists") is True
    found = search(q, depth=body.get("depth") or "quick", types=body.get("types"),
                   since=body.get("since"), until=body.get("until"), hidden=hidden)
    return 200, found


def install(handler_cls, *, origin_ok, token_ok, read_body=None) -> str:
    """Answer the /api/find routes after the server's own origin and token
    checks; every other request goes to the original handler."""
    if handler_cls.__dict__.get("_jarvis_unified_search_on"):
        return "  find       One search (already on)"
    get0 = handler_cls.do_GET
    post0 = getattr(handler_cls, "do_POST", None)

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

    def _route(self) -> str:
        from urllib.parse import urlsplit
        return urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")

    def do_GET(self):
        if _route(self) != PATH:
            return get0(self)
        if not _allowed(self):
            return None
        code, out = handle_get(PATH)
        return self._send(code, out)

    def do_POST(self):
        route = _route(self)
        if route not in (PATH, SETTINGS_PATH):
            if post0 is None:
                return self._send(404, {"error": "that address is not a Jarvis route"})
            return post0(self)
        if not _allowed(self):
            return None
        if read_body is None:
            return self._send(501, {"ok": False, "why": "This PC cannot read the request."})
        try:
            raw = read_body(self) or b"{}"
            if len(raw) > 4096:
                return self._send(413, {"ok": False, "why": "That request is too big."})
            body = json.loads(raw)
        except Exception:
            body = None
        code, out = handle_post(route, body)
        return self._send(code, out)

    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    handler_cls._jarvis_unified_search_on = True
    return "  find       One search over everything: on"
