"""jarvis_search_everywhere.py - one question, every place Atlas already keeps.

"Search everywhere for the boiler" asks FOUR searches that already exist on this
PC, at once, and answers with one grouped list (the owner's choice of
2026-12-13, from the competitor list: Copilot, Raycast and Apple's Spotlight all
search across a person's things from one box).

NEW MODULE, shipped whole. It adds no search of its own and no index: each
group is the answer of the search that already owns that place.

  * chats - the titles of kept chats whose words match
            (jarvis_chat_log.search, the History box's own search).
  * facts - saved facts (the memory store's own search, the same one
            "where did I put ..." uses).
  * files - file names in "Folders Atlas may look in"
            (jarvis_documents.search, the my_files tool's own search).
  * notes - note titles whose text matches (jarvis_notes_edit.chat_search_notes,
            the chat's own "which notes mention ...").

WHAT THE ANSWER SHOWS, AND WHAT IT DOES NOT
  * Chats, files and notes are listed by TITLE or NAME only, never a snippet
    of what is inside: the owner's own rule for chat history is "shown on
    screen only; nothing handed to the AI" (JARVIS-API section 71), and a
    file's or a note's words can be outside text. Open the place itself (the
    History search box, the file, the note) to read the words.
  * Saved facts are shown as they are saved, exactly as "where did I put ..."
    shows them, and the answer says which facts it used so both apps show
    "Used N memories" with Forget.
  * The whole answer is PRIVATE (`gate: "private"`): it stays on screen, a
    spoken question's answer is not read aloud under the apps' private-answer
    rule, and it is never learned as a fact.

WHAT EACH SOURCE STILL OBEYS
  * App lock and "Hide memory lists and chat history" (jarvis_private_view):
    chats, facts and notes are left out while either is on, with the same
    sentence the rest of Atlas uses. Files are still listed by name.
  * A temporary chat uses no memory and keeps nothing, so chats and facts are
    left out of it; JARVIS_MEMORY_K=0 leaves facts out.
  * Files follow "What asks first": when reading files is not "auto" or
    "notify", files are left out and the answer says how to ask for them.

THE FOUR SWITCHES (search-everywhere.json in the settings folder)
Each source has its own switch, ON by default, changed in Settings on both apps,
by chat ("leave old chats out of search everywhere") and in Atlas Live. Neither
direction asks: a switch only narrows or restores which of the owner's own
places one search reads, and the answer never leaves this PC or reaches a
model - the same class as the History search box and the prompt coach.

Stdlib only; ASCII only. Read-only except its own small settings file.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable, Optional

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

#: The four places, in the order the answer lists them.
SOURCES = ("chats", "facts", "files", "notes")
#: What each place is called on screen and in a spoken answer.
LABELS = {"chats": "Old chats", "facts": "Saved facts", "files": "Files", "notes": "Notes"}
#: The plain words for "leave X out" sentences.
NOUNS = {"chats": "old chats", "facts": "saved facts", "files": "files", "notes": "notes"}
#: How many of each group the answer lists by name. The rest are counted.
SHOWN_EACH = 3
SETTINGS_NAME = "search-everywhere.json"
PATH = "/api/search-everywhere"

#: Search words: at least two letters, at most 100 characters - the History
#: search's own limits, so one search box never refuses what the other takes.
MIN_LETTERS = 2
MAX_CHARS = 100

HIDDEN_LEFT_OUT = ("Old chats, saved facts and notes were left out because the memory "
                   "lists and chat history are hidden on this PC right now.")
TEMPORARY_LEFT_OUT = ("Old chats and saved facts were left out because this is a "
                      "temporary chat.")
FILES_ASK = ("Files were left out because reading files asks first on this PC. "
             "Say \"find my files about {q}\" to search them with a card.")
ALL_OFF = ("Every place search everywhere looks in is switched off. Turn one back on in "
           "Settings, Search everywhere, or say \"include old chats in search everywhere\".")

_FILE_LOCK = threading.Lock()


class Refused(Exception):
    """A change that was not made, in words."""


# --------------------------------------------------------------------------
#   The four switches
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    for name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
        raw = os.environ.get(name)
        if raw:
            return Path(os.path.expanduser(raw))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def settings_path() -> Path:
    return _config_dir() / SETTINGS_NAME


def switches() -> dict:
    """{"chats", "facts", "files", "notes"} -> bool. ON unless the file says
    false: no file, an unreadable file or a key that is not a bool all read as
    the default, ON. Turning a source on or off never loosens a rule (the
    module docstring), so ON is the safe reading of a damaged file here."""
    out = {k: True for k in SOURCES}
    try:
        doc = json.loads(settings_path().read_text(encoding="utf-8"))
    except Exception:
        return out
    if isinstance(doc, dict):
        for k in SOURCES:
            if doc.get(k) is False:
                out[k] = False
    return out


def source_on(source: str) -> bool:
    """One switch, for the settings registry's readers. Unknown names: False."""
    return switches().get(str(source or "")) is True


def set_source(source, on) -> dict:
    """Write ONE switch. At once, both directions, no card. Raises Refused for
    a name that is not one of the four, with the real names in the words."""
    name = str(source or "").strip().lower()
    if name not in SOURCES:
        raise Refused("Search everywhere has no place called \"%s\". It looks in: %s."
                      % (name, ", ".join(NOUNS[k] for k in SOURCES)))
    with _FILE_LOCK:
        cur = switches()
        cur[name] = bool(on)
        p = settings_path()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_name(p.name + ".tmp")
            tmp.write_text(json.dumps(cur), encoding="utf-8")
            os.replace(tmp, p)
        except OSError as exc:
            raise Refused("Search everywhere's setting could not be saved (%s)."
                          % type(exc).__name__)
    return view(said=changed_words(name, bool(on)))


def changed_words(source: str, on: bool) -> str:
    noun = NOUNS.get(source, source)
    if on:
        return "Search everywhere now looks in your %s." % noun
    return "Search everywhere now leaves your %s out." % noun


def view(said: str = "") -> dict:
    """What GET answers and both apps draw: one row per place."""
    sw = switches()
    out = {"ok": True,
           "sources": [{"id": k, "label": LABELS[k], "on": sw[k]} for k in SOURCES]}
    out.update(sw)
    if said:
        out["said"] = said
    return out


def status_words() -> str:
    """"What does search everywhere look in?" - read from the file, never guessed."""
    sw = switches()
    on = [NOUNS[k] for k in SOURCES if sw[k]]
    off = [NOUNS[k] for k in SOURCES if not sw[k]]
    if not on:
        return ALL_OFF
    words = "Search everywhere looks in your " + _join(on) + "."
    if off:
        words += " It leaves your " + _join(off) + " out."
    return words


def _join(items: list) -> str:
    items = [str(x) for x in items]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


# --------------------------------------------------------------------------
#   The search
# --------------------------------------------------------------------------

_LEAD_WORDS = re.compile(r"^(?:(?:the|my|a|an|any|some|all|of|our)\s+)+", re.I)


def query_problem(words) -> str:
    """"" when the words can be searched, else the sentence that says why not."""
    q = re.sub(r"\s+", " ", str(words or "")).strip()
    if len(q) > MAX_CHARS:
        return "That is too long to search for. Try a few words."
    if len(re.sub(r"[^A-Za-z0-9]", "", q)) < MIN_LETTERS:
        return "Say a word or two to search for."
    return ""


def _clean(text, cap: int = 70) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    return s if len(s) <= cap else s[: cap - 3].rstrip() + "..."


def _hidden() -> bool:
    try:
        import jarvis_private_view as PV
        st = PV.effective()
        return bool(st.get("app_locked") or st.get("hide_memory_lists"))
    except Exception:
        return False


def _files_tier() -> str:
    try:
        import jarvis_gate
        return str(jarvis_gate._tiers().get("read_files_readonly", "ask")).lower()
    except Exception:
        return "ask"


def _when(ts) -> str:
    try:
        return time.strftime("%b %d", time.localtime(float(ts))).replace(" 0", " ")
    except Exception:
        return ""


def _search_chats(q: str) -> dict:
    import jarvis_chat_log as CL
    out = CL.search(q, limit=SHOWN_EACH + 1)
    if not out.get("query_ok", True):
        return {"items": [], "count": 0, "more": False}
    convs = out.get("conversations") or []
    items = []
    for c in convs[:SHOWN_EACH]:
        title = _clean(c.get("title") or "Untitled chat")
        when = _when(c.get("updated"))
        items.append({"id": str(c.get("id") or ""), "title": title, "when": when})
    return {"items": items, "count": len(convs),
            "more": bool(out.get("more")) or len(convs) > SHOWN_EACH}


def _search_facts(q: str) -> dict:
    import jarvis_memory
    store = jarvis_memory.store()
    try:
        # The owner's own search page: project facts show here either way.
        found = store.search(q, k=SHOWN_EACH + 1, topics="use", every_project=True) or []
    except TypeError:               # a memory module from before projects
        found = store.search(q, k=SHOWN_EACH + 1, topics="use") or []
    items = []
    for f in found[:SHOWN_EACH]:
        try:
            fid = int(f.get("id"))
        except Exception:
            continue
        items.append({"id": fid, "title": _clean(f.get("text"), 120)})
    sensitive = 0
    try:
        import jarvis_auto_learn
        sensitive = sum(1 for x in items if jarvis_auto_learn.is_sensitive_fact(x["title"]))
    except Exception:
        sensitive = len(items)          # fail closed: may all be sensitive
    return {"items": items, "count": len(found), "more": len(found) > SHOWN_EACH,
            "sensitive": sensitive}


def _search_files(q: str) -> dict:
    import jarvis_documents as D
    if not D.folders():
        return {"items": [], "count": 0, "more": False, "none_listed": True}
    out = D.search(q) or {}
    rows = out.get("results") or []
    items = [{"title": _clean(r.get("name") or os.path.basename(str(r.get("path") or ""))),
              "path": str(r.get("path") or "")} for r in rows[:SHOWN_EACH]]
    return {"items": items, "count": len(rows), "more": len(rows) > SHOWN_EACH}


def _search_notes(q: str) -> dict:
    import jarvis_notes_edit as NE
    code, body = NE.chat_search_notes(q, every_word=True)
    if code != 200:
        return {"items": [], "count": 0, "more": False, "unavailable": True}
    titles = [str(t) for t in (body.get("titles") or []) if str(t).strip()]
    count = int(body.get("count") or len(titles))
    return {"items": [{"title": _clean(t)} for t in titles[:SHOWN_EACH]],
            "count": count, "more": count > SHOWN_EACH}


SEARCHERS: dict = {"chats": _search_chats, "facts": _search_facts,
                   "files": _search_files, "notes": _search_notes}


def search(words, *, temporary: bool = False, memory_on: bool = True,
           searchers: Optional[dict] = None, hidden: Optional[bool] = None,
           files_tier: Optional[str] = None) -> dict:
    """Ask each switched-on place, and say plainly what was left out and why.

    Returns {"ok", "query", "why", "groups": [{"source", "label", "items",
    "count", "more"}], "left_out": [sentence, ...], "facts": [ids],
    "facts_sensitive": n, "read_files": bool}. Never raises: a place that
    fails is named in `left_out`, and the others still answer.
    """
    q = re.sub(r"\s+", " ", str(words or "")).strip().strip("\"'?.!")
    # "search everywhere for THE boiler": a lead word like "the" or "my" would
    # have to appear in every chat and note that matches, so it is dropped.
    q = _LEAD_WORDS.sub("", q).strip() or q
    out = {"ok": True, "query": q, "why": "", "groups": [], "left_out": [],
           "facts": [], "facts_sensitive": 0, "read_files": False}
    why = query_problem(q)
    if why:
        out.update(ok=False, why=why)
        return out
    sw = switches()
    if not any(sw.values()):
        out.update(ok=False, why=ALL_OFF)
        return out
    run = dict(SEARCHERS)
    if searchers:
        run.update(searchers)
    hidden = _hidden() if hidden is None else bool(hidden)
    tier = (files_tier if files_tier is not None else _files_tier()).lower()
    skip = set()
    if hidden:
        skip.update(("chats", "facts", "notes"))
        if any(sw[k] for k in ("chats", "facts", "notes")):
            out["left_out"].append(HIDDEN_LEFT_OUT)
    elif temporary:
        skip.update(("chats", "facts"))
        if sw["chats"] or sw["facts"]:
            out["left_out"].append(TEMPORARY_LEFT_OUT)
    if not memory_on and "facts" not in skip:
        skip.add("facts")
        if sw["facts"]:
            out["left_out"].append("Saved facts were left out because memory is "
                                   "switched off on this PC.")
    if tier not in ("auto", "notify"):
        skip.add("files")
        if sw["files"]:
            out["left_out"].append(FILES_ASK.format(q=q))
    for source in SOURCES:
        if not sw[source] or source in skip:
            continue
        try:
            got = run[source](q) or {}
        except Exception:                               # noqa: BLE001
            out["left_out"].append("%s could not be searched just now."
                                   % LABELS[source])
            continue
        if got.get("unavailable"):
            continue
        if got.get("none_listed"):
            continue
        group = {"source": source, "label": LABELS[source],
                 "items": list(got.get("items") or []),
                 "count": int(got.get("count") or 0), "more": bool(got.get("more"))}
        out["groups"].append(group)
        if source == "facts":
            out["facts"] = [int(x["id"]) for x in group["items"] if "id" in x]
            out["facts_sensitive"] = int(got.get("sensitive") or 0)
        if source == "files" and group["count"]:
            out["read_files"] = True
    return out


def _item_words(source: str, item: dict) -> str:
    title = str(item.get("title") or "")
    if source == "chats":
        when = str(item.get("when") or "")
        return "\"%s\"%s" % (title, (" (" + when + ")") if when else "")
    if source == "notes":
        return "\"%s\"" % title
    return title


def answer_words(found: dict) -> str:
    """The reply: one line per place that found something, then what was left
    out. Only names and titles - never what is inside a chat, file or note."""
    if not found.get("ok"):
        return str(found.get("why") or "Nothing was searched.")
    q = str(found.get("query") or "")
    lines = []
    empty = []
    for g in found.get("groups") or []:
        if not g["count"]:
            empty.append(NOUNS[g["source"]])
            continue
        names = [_item_words(g["source"], i) for i in g["items"]]
        extra = g["count"] - len(names)
        tail = ""
        if extra > 0:
            tail = ", and %d more" % extra
        elif g.get("more"):
            tail = ", and more"
        sep = "; " if g["source"] == "facts" else ", "
        lines.append("%s (%d%s): %s%s" % (g["label"], g["count"],
                                           "+" if g.get("more") and extra <= 0 else "",
                                           sep.join(names), tail))
    if lines:
        head = "Here is what I found for \"%s\" on this PC:" % q
        body = [head] + ["- " + ln for ln in lines]
        if empty:
            body.append("Nothing in your %s." % _join(empty))
    else:
        searched = [NOUNS[g["source"]] for g in found.get("groups") or []]
        if searched:
            body = ["I found nothing for \"%s\" in your %s." % (q, _join(searched))]
        else:
            body = ["I could not search anything for \"%s\" just now." % q]
    body.extend(found.get("left_out") or [])
    if any(g["count"] for g in found.get("groups") or [] if g["source"] == "chats"):
        body.append("Open History and search \"%s\" to see what was said." % q)
    return "\n".join(body)


# --------------------------------------------------------------------------
#   The chat and Live door (jarvis_quick reaches this; no model)
# --------------------------------------------------------------------------

def chat(do: str, words: str = "", *, temporary: bool = False,
         memory_on: bool = True) -> dict:
    """{"reply", "facts", "facts_sensitive", "read_files"} for jarvis_quick."""
    if do == "status":
        return {"reply": status_words(), "facts": [], "facts_sensitive": 0,
                "read_files": False}
    if do in ("on", "off"):
        try:
            said = set_source(words, do == "on").get("said") or ""
        except Refused as exc:
            said = str(exc)
        return {"reply": said, "facts": [], "facts_sensitive": 0, "read_files": False}
    found = search(words, temporary=temporary, memory_on=memory_on)
    return {"reply": answer_words(found), "facts": found.get("facts") or [],
            "facts_sensitive": int(found.get("facts_sensitive") or 0),
            "read_files": bool(found.get("read_files"))}


# --------------------------------------------------------------------------
#   The settings route both apps draw (GET and POST /api/search-everywhere)
# --------------------------------------------------------------------------

def handle_get(route: str) -> tuple:
    if route != PATH:
        return 404, {"error": "that address is not an Atlas route"}
    return 200, view()


def handle_post(route: str, body) -> tuple:
    """{"source": "chats", "on": false} -> (200, view with "said"). One switch
    per request, at once, no card - and refused in words for anything else."""
    if route != PATH:
        return 404, {"error": "that address is not an Atlas route"}
    if not isinstance(body, dict):
        return 400, {"ok": False, "why": "Send {\"source\": ..., \"on\": true or false}."}
    on = body.get("on")
    if not isinstance(on, bool):
        return 400, {"ok": False, "why": "\"on\" must be true or false."}
    try:
        return 200, set_source(body.get("source"), on)
    except Refused as exc:
        return 400, {"ok": False, "why": str(exc)}


def install(handler_cls, *, origin_ok, token_ok, read_body=None) -> str:
    """Answer GET and POST /api/search-everywhere after the server's own origin
    and token checks; every other request goes to the original handler."""
    if handler_cls.__dict__.get("_jarvis_search_everywhere_on"):
        return "  search     Search everywhere's settings (already on)"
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
        if _route(self) != PATH:
            if post0 is None:
                return self._send(404, {"error": "that address is not an Atlas route"})
            return post0(self)
        if not _allowed(self):
            return None
        if read_body is None:
            return self._send(501, {"ok": False, "why": "This PC cannot read the change."})
        try:
            raw = read_body(self) or b"{}"
            if len(raw) > 4096:
                return self._send(413, {"ok": False, "why": "That request is too big."})
            body = json.loads(raw)
        except Exception:
            body = None
        code, out = handle_post(PATH, body)
        return self._send(code, out)

    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    handler_cls._jarvis_search_everywhere_on = True
    return "  search     Search everywhere's settings: on"
