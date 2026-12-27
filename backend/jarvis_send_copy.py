"""jarvis_send_copy.py - "Share a copy" of one thing, and "Paste a reply".

The owner's choice of 2026-12-26 ("Send a copy", docs/DESIGN-SEND-A-COPY.md):
pick ONE thing (a chat, a note, a project summary, a story page), see exactly
what would leave, cut the lines that should not, then save it as a file or copy
it. The owner sends it themselves. Atlas sends NOTHING and keeps no link.

WHAT THIS MODULE DOES
  GET/POST only on this PC's own server, with the owner's key:
  POST /api/share/preview {"kind", "id"}   the words, line by line, each with
                                           the private things Atlas noticed
  GET  /api/share/replies?kind=&id=        what was pasted back, newest last
  POST /api/share/replies {"kind","id","from","text"}   keep a pasted reply
  POST /api/share/replies/delete {"reply_id"}           delete one

WHAT IT NEVER DOES
  * Never sends, uploads or publishes anything: it only hands the words back to
    the app that asked.
  * Only the thing picked. A chat gives the visible messages only; never the
    facts Atlas used to write an answer, never tool results, never memory.
  * "A difficult moment" chats, support and chatbot records are refused.
  * A reply is SOMEONE ELSE'S WORDS. It is kept apart from the owner's own,
    encrypted with the chat history's key (no key, nothing kept), shown with
    who wrote it, and NOTHING here reads it for the model or learns from it. It
    reaches Atlas only when the owner attaches it to a chat, as a file, which
    is treated as outside text like any other file.
  * A browser's cookie sign-in is refused: the design gives a browser (an iPad)
    neither button at first, so the app's own header key is needed.

The private-thing marks are a help, not a promise: they are the same patterns
memory uses (jarvis_sensitive) and the log scrubber's key shapes
(jarvis_scrub), no model. The owner is the check, and the preview says so.

Standard library only (the encryption is the chat history's own).
"""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.parse
from pathlib import Path

PREVIEW_PATH = "/api/share/preview"
REPLIES_PATH = "/api/share/replies"
DELETE_PATH = "/api/share/replies/delete"
KINDS = ("chat", "note", "project", "page")

#: The largest copy: more than this is cut, and the preview says so.
MAX_LINES = 800
MAX_CHARS = 60_000
#: A pasted reply, its writer's name, and how many are kept.
MAX_REPLY = 8_000
NAME_MAX = 40
MAX_PER_THING = 30
MAX_REPLIES = 300

_ID = re.compile(r"[A-Za-z0-9_\-./ ]{1,300}")
_LOCK = threading.Lock()

WARNING = ("Once you send it, you cannot take it back. Atlas marks some private things, but it "
           "cannot catch every one: read it yourself.")

#: What a mark says, in the order the app shows them.
MARKS = (
    ("secret", "password or key"),
    ("number", "card or ID number"),
    ("contact", "contact or ID details"),
    ("health", "health"),
    ("money", "money"),
    ("place", "address or place"),
    ("people", "about other people"),
    ("sensitive", "a sensitive topic"),
)


class Refused(Exception):
    def __init__(self, message: str, code: int = 400):
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------------------
#   The marks
# ---------------------------------------------------------------------------


def marks(line: str) -> list:
    """The words for what looks private in one line, or []. Never raises."""
    found = set()
    try:
        import jarvis_scrub
        for kind in jarvis_scrub._tier1_categories(line):
            found.add("number" if kind in ("card_number", "government_id") else "secret")
    except Exception:
        pass
    try:
        import jarvis_sensitive
        for cat in jarvis_sensitive.patterns(line).get("categories", []):
            found.add({"credentials": "secret", "identity": "contact", "health": "health",
                       "money": "money", "location": "place", "other_people": "people",
                       "special": "sensitive"}.get(cat, "sensitive"))
    except Exception:
        pass
    return [words for key, words in MARKS if key in found]


def can_mark() -> bool:
    try:
        import jarvis_sensitive  # noqa: F401
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
#   The thing that was picked
# ---------------------------------------------------------------------------


def _chat_log():
    import jarvis_chat_log
    return jarvis_chat_log


def _locked() -> bool:
    """App lock or "Hide memory lists and chat history"."""
    try:
        return bool(_chat_log()._private_view()["locked"])
    except Exception:
        return False


def _chat(ident: str) -> tuple:
    C = _chat_log()
    if _locked():
        raise Refused("Chat history is hidden right now, so nothing from it can be shared.", 403)
    try:
        conv = C._log().get(ident)
    except C.KeyUnavailable as exc:
        raise Refused(str(exc), 503)
    if conv is None:
        raise Refused("That chat is not there any more.", 404)
    title = str(conv.get("title") or "Chat")
    if title == C.CRISIS_TITLE:
        raise Refused("This chat is kept for you only, so it cannot be shared.", 403)
    if conv.get("kind") not in C.CONTINUABLE:
        raise Refused("Only your own chats with Atlas can be shared as a copy.", 403)
    lines = []
    for turn in conv.get("turns") or []:
        who = {"user": "Me", "assistant": "Atlas"}.get(turn.get("role"))
        if not who:
            continue
        said = str(turn.get("text") or "").strip()
        if said:
            first, *rest = said.split("\n")
            lines += [f"{who}: {first}", *rest, ""]
    return title, lines


def _note(ident: str) -> tuple:
    import jarvis_notes_edit
    code, out = jarvis_notes_edit.handle_read(urllib.parse.urlencode({"path": ident}))
    if code != 200:
        raise Refused(str(out.get("error") or "That note could not be read."), code)
    title = Path(str(out.get("path") or ident)).stem
    return title, str(out.get("text") or "").split("\n")


def _project(ident: str) -> tuple:
    """A summary: the name, the aim, the milestones and the work, by title.
    Never benchmark numbers, instructions, the repository or recent activity."""
    import jarvis_projects
    store = jarvis_projects.get()
    try:
        project = store.get(ident)
        state = store.plan_state(ident)
        milestones = store.milestones(ident)
        items = store.work_items(ident)
    except Exception:
        raise Refused("That project is not there any more.", 404)
    title = str(project.get("name") or "Project")
    lines = [title, ""]
    for label, key in (("Aim", "objective"), ("Done when", "success_criteria"),
                       ("Status", "status"), ("Target date", "target_date")):
        value = str(state.get(key) or "").strip()
        if value:
            lines.append(f"{label}: {value}")
    if milestones:
        lines += ["", "Milestones:"]
        lines += [f"- {m.get('title')}{' (done)' if m.get('status') == 'done' else ''}"
                  for m in milestones]
    if items:
        lines += ["", "Work:"]
        lines += [f"- {i.get('title')} ({str(i.get('status') or '').replace('_', ' ')})"
                  for i in items]
    return title, lines


def _page(ident: str) -> tuple:
    """`ident` is "<person id>/<page id>", as the Story desk names them."""
    import jarvis_story_desk as desk
    person, _, page = ident.partition("/")
    try:
        path = desk._page(desk._person(person), page)
        text = desk._page_text(path)[0]
    except desk.Refused as exc:
        raise Refused(str(exc), getattr(exc, "code", 404))
    return path.stem, text.split("\n")


_READERS = {"chat": _chat, "note": _note, "project": _project, "page": _page}


def _thing(body) -> tuple:
    kind, ident = (body or {}).get("kind"), (body or {}).get("id")
    if kind == "note":
        # A note's id is its file path, which may hold any character a file
        # name can; `jarvis_notes_edit` checks the path itself.
        good = isinstance(ident, str) and 0 < len(ident) <= 400 and ident.isprintable() \
            and ".." not in ident.replace("\\", "/").split("/")
    else:
        good = isinstance(ident, str) and bool(_ID.fullmatch(ident)) and ".." not in ident
    if kind not in KINDS or not good:
        raise Refused("Say which chat, note, project or page to share, then try again.")
    return kind, ident


def _tidy(lines: list) -> tuple:
    """No double blank lines, no blank at either end, and the two limits.
    (lines, how many were left out)."""
    out = []
    for line in lines:
        line = line.rstrip()
        if line or (out and out[-1]):
            out.append(line)
    while out and not out[-1]:
        out.pop()
    kept, size = [], 0
    for line in out:
        size += len(line) + 1
        if len(kept) >= MAX_LINES or size > MAX_CHARS:
            break
        kept.append(line)
    return kept, len(out) - len(kept)


def preview(body) -> tuple:
    """(code, answer) for POST /api/share/preview."""
    try:
        kind, ident = _thing(body)
        title, lines = _READERS[kind](ident)
    except Refused as exc:
        return exc.code, {"ok": False, "error": str(exc)}
    except ImportError:
        return 503, {"ok": False, "error": "That part of Atlas is not set up on this PC."}
    lines, left = _tidy(lines)
    rows = [{"text": line, "marks": marks(line) if line else []} for line in lines]
    notes = []
    if left:
        notes.append(f"It is long, so the last {left} lines are not in this copy.")
    if not can_mark():
        notes.append("Atlas could not check this copy for private things on this PC.")
    return 200, {"ok": True, "kind": kind, "id": ident, "title": title, "lines": rows,
                 "marked": sum(1 for r in rows if r["marks"]), "warning": WARNING,
                 "notes": notes}


# ---------------------------------------------------------------------------
#   Replies: someone else's words, kept apart and encrypted
# ---------------------------------------------------------------------------


def _config_dir() -> Path:
    fw = sys.modules.get("jarvis_framework")
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def replies_file() -> Path:
    return _config_dir() / "share" / "replies.json"   # a subfolder: not backed up


def _cipher():
    """The chat history's own AES-GCM, or Refused in words."""
    C = _chat_log()
    try:
        return C._log()._cipher()
    except C.KeyUnavailable as exc:
        raise Refused(f"Replies are kept encrypted, and that is not possible here: {exc}", 503)


def _load() -> list:
    path = replies_file()
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        return [r for r in doc["replies"] if isinstance(r, dict)]
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError):
        raise Refused("The kept replies could not be read, so nothing was changed.", 503)


def _write(rows: list) -> None:
    path = replies_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"v": 1, "replies": rows}), encoding="utf-8")
    os.replace(tmp, path)


def _aad(row_id: str, kind: str, ref: str) -> bytes:
    return f"share-reply|{row_id}|{kind}|{ref}".encode("utf-8")


def _name(text) -> str:
    name = " ".join(str(text or "").split())
    if not name or len(name) > NAME_MAX or any(not c.isprintable() for c in name):
        raise Refused(f"Say who it is from, in up to {NAME_MAX} characters.")
    return name


def _gone_chats(rows: list) -> list:
    """Drop replies whose chat was deleted, so they do not stay behind unseen."""
    try:
        log = _chat_log()._log()
        return [r for r in rows if r.get("kind") != "chat" or log.get(r.get("ref")) is not None]
    except Exception:
        return rows


def add_reply(body) -> tuple:
    try:
        kind, ident = _thing(body)
        who = _name(body.get("from"))
        text = body.get("text")
        if not isinstance(text, str) or not text.strip():
            raise Refused("Paste the reply first.")
        if len(text) > MAX_REPLY:
            raise Refused(f"That reply is too long to keep. The limit is {MAX_REPLY} characters.")
        _READERS[kind](ident)          # the thing must exist and be shareable
        aead = _cipher()
        with _LOCK:
            rows = _gone_chats(_load())
            if sum(1 for r in rows if r.get("kind") == kind and r.get("ref") == ident) \
                    >= MAX_PER_THING or len(rows) >= MAX_REPLIES:
                raise Refused("There are too many kept replies. Delete some first.", 409)
            row_id = secrets.token_hex(8)
            nonce = secrets.token_bytes(12)
            plain = json.dumps({"from": who, "text": text.strip()}).encode("utf-8")
            blob = nonce + aead.encrypt(nonce, plain, _aad(row_id, kind, ident))
            rows.append({"id": row_id, "kind": kind, "ref": ident, "at": int(time.time()),
                         "blob": base64.b64encode(blob).decode("ascii")})
            _write(rows)
    except Refused as exc:
        return exc.code, {"ok": False, "error": str(exc)}
    except ImportError:
        return 503, {"ok": False, "error": "That part of Atlas is not set up on this PC."}
    except OSError as exc:
        return 503, {"ok": False, "error": f"The reply could not be kept ({type(exc).__name__})."}
    return 200, {"ok": True, "reply_id": row_id}


def replies(query: dict) -> tuple:
    try:
        kind, ident = _thing(query)
        if kind == "chat" and _locked():
            raise Refused("Chat history is hidden right now.", 403)
        rows = [r for r in _load() if r.get("kind") == kind and r.get("ref") == ident]
        out = []
        if rows:
            aead = _cipher()
            for r in rows:
                try:
                    blob = base64.b64decode(r["blob"])
                    got = json.loads(aead.decrypt(blob[:12], blob[12:],
                                                  _aad(r["id"], kind, ident)))
                    out.append({"id": r["id"], "from": got["from"], "text": got["text"],
                                "at": int(r.get("at") or 0)})
                except Exception:
                    out.append({"id": str(r.get("id") or ""), "from": "?",
                                "text": "(this reply could not be opened)",
                                "at": int(r.get("at") or 0)})
    except Refused as exc:
        return exc.code, {"ok": False, "error": str(exc)}
    except ImportError:
        return 503, {"ok": False, "error": "That part of Atlas is not set up on this PC."}
    return 200, {"ok": True, "replies": out}


def delete_reply(body) -> tuple:
    rid = (body or {}).get("reply_id")
    if not isinstance(rid, str) or not re.fullmatch(r"[0-9a-f]{16}", rid):
        return 400, {"ok": False, "error": "Say which reply to delete, then try again."}
    try:
        with _LOCK:
            rows = _load()
            kept = [r for r in rows if r.get("id") != rid]
            if len(kept) == len(rows):
                return 404, {"ok": False, "error": "That reply is not there any more."}
            _write(kept)
    except Refused as exc:
        return exc.code, {"ok": False, "error": str(exc)}
    except OSError as exc:
        return 503, {"ok": False, "error": f"It could not be deleted ({type(exc).__name__})."}
    return 200, {"ok": True}


# ---------------------------------------------------------------------------
#   Routes
# ---------------------------------------------------------------------------


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Answers the three routes after the server's own origin and key checks."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(post0, "_jarvis_send_copy", False):
        return "  share      Share a copy (already on)"

    def _allowed_in(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
            # A browser signs in with a cookie; the two apps send the header.
            if not str(self.headers.get("X-Jarvis-Token") or "").strip():
                self._send(403, {"ok": False,
                                 "error": "Share a copy is in the PC app and the phone app only."})
                return False
            return True
        except Exception:                                   # noqa: BLE001
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False

    def _route(self):
        got = urllib.parse.urlsplit(str(getattr(self, "path", "") or ""))
        return got.path.rstrip("/"), got.query

    def do_GET(self):
        path, query = _route(self)
        if path != REPLIES_PATH:
            return get0(self)
        if not _allowed_in(self):
            return None
        try:
            code, out = replies({k: v[-1] for k, v in urllib.parse.parse_qs(query).items()})
        except Exception as exc:                            # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        path, _ = _route(self)
        action = {PREVIEW_PATH: preview, REPLIES_PATH: add_reply,
                  DELETE_PATH: delete_reply}.get(path)
        if action is None:
            return post0(self)
        if not _allowed_in(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
            if not isinstance(body, dict):
                raise ValueError
        except Exception:                                   # noqa: BLE001
            return self._send(400, {"ok": False, "error": "need a JSON object"})
        try:
            code, out = action(body)
        except Exception as exc:                            # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_send_copy = True
    do_POST._jarvis_send_copy = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "  share      Share a copy of one thing (Atlas sends nothing)"
