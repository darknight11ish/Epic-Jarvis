"""jarvis_loose_ends.py - one quiet list of things that stopped half way.

NEW MODULE, shipped whole (2026-12-24). No patch: the ready plug-in
plugins/ready/loose-ends names it and install() wraps the handler the way
jarvis_promise.install does. docs/JARVIS-API.md, "Loose ends".

THE OWNER'S CHOICES (2026-12-24, design atlas-loose-ends-2026-12-24.md):
"sure things only" by default with "also include guesses" as an option; items
fade after 2 weeks and are deleted after 90 days, both changeable.

YOU LOOK; IT DOES NOT KNOCK. Nothing here is pushed, spoken on its own, put
in the briefing or counted against the one-a-day offer. Nothing here runs,
approves or changes anything outside its own list: it reads records other
modules already keep, and a button only hands the apps a sentence the owner
can send themselves.

WHAT IS ON IT (first slice)
  cards   approval cards that timed out (the gate's history: the card's title
          and time, never its detail)
  jobs    jobs that failed (jarvis_jobs)
  setups  the setup questions, started and not finished (jarvis_setup)
  goals   active goals with no movement (jarvis_goals' own briefing rule)
  asked   A GUESS, only with "also include guesses": a saved chat that stops
          on a question from Atlas (plain code, this PC's own history;
          sensitive ones are left out, private and temporary chats are never
          kept so are never read)
Not here yet: stalled project steps, cut-off replies, promises let pass,
quiet email threads, offers and the briefing line.

WHAT IS KEPT: loose_ends.json in the Jarvis settings folder
(JARVIS_LOOSE_ENDS_FILE overrides it): the settings, and per item an opaque
key with its flags (kept, dropped, deleted) and the day it was first seen.
Never a title or a word of any chat. A damaged file shows nothing and says
why, and is left alone.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Optional

ROUTE = "/api/loose-ends"
DAY = 86400.0
_LOCK = threading.RLock()

#: (id, label, is a guess)
TYPES = (
    ("cards", "Approval cards nobody answered", False),
    ("jobs", "Jobs that failed", False),
    ("setups", "Setup you did not finish", False),
    ("goals", "Goals that have not moved", False),
    ("asked", "Atlas asked you something and you did not answer", True),
)
SHOW = (("sure", "Sure things only"), ("guesses", "Also include guesses"))
#: days -> words. 0 is "never" for fading and "until I clear them" for deleting.
#: Every delete choice is at least as long as every fade choice that is a number,
#: so deleting can never come before fading.
FADE = ((7, "1 week"), (14, "2 weeks"), (30, "1 month"), (0, "Never"))
DELETE = ((30, "30 days"), (90, "90 days"), (365, "1 year"), (0, "Keep until I clear them"))
#: The apps show this many lines before "Show all".
SHOWN = 5
GUESS_WARNING = "These may be wrong. Atlas will look through your saved chats on this PC."
HIDDEN_WORDS = "Your private lists are hidden. Press Show first."
#: A chat this fresh is not "left": the owner may still be typing.
ASKED_AFTER = 3600.0


class Unreadable(Exception):
    pass


# --------------------------------------------------------------------------
#   What is kept
# --------------------------------------------------------------------------


def path() -> Path:
    env = os.environ.get("JARVIS_LOOSE_ENDS_FILE")
    if env:
        return Path(env)
    base = os.environ.get("OPENJARVIS_CONFIG_DIR")
    return (Path(base) if base else Path.home() / ".openjarvis") / "loose_ends.json"


def _blank() -> dict:
    return {"on": True, "show": "sure", "fade_days": 14, "delete_days": 90,
            "off": [], "items": {}, "drops": {}}


def _read() -> dict:
    st = _blank()
    try:
        raw = path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return st
    except OSError as exc:
        raise Unreadable(type(exc).__name__)
    try:
        doc = json.loads(raw)
        if not isinstance(doc, dict):
            raise ValueError("not an object")
    except ValueError as exc:
        raise Unreadable(type(exc).__name__)
    if isinstance(doc.get("on"), bool):
        st["on"] = doc["on"]
    if doc.get("show") in [k for k, _ in SHOW]:
        st["show"] = doc["show"]
    for key, choices in (("fade_days", FADE), ("delete_days", DELETE)):
        if type(doc.get(key)) is int and doc[key] in [k for k, _ in choices]:
            st[key] = doc[key]
    if isinstance(doc.get("off"), list):
        st["off"] = [t for t, _, _ in TYPES if t in doc["off"]]
    if isinstance(doc.get("items"), dict):
        st["items"] = {str(k): v for k, v in doc["items"].items() if isinstance(v, dict)}
    if isinstance(doc.get("drops"), dict):
        st["drops"] = {str(k): v for k, v in doc["drops"].items() if type(v) is int}
    return st


def _write(st: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(st, sort_keys=True), encoding="utf-8")
    os.replace(tmp, p)


# --------------------------------------------------------------------------
#   The records it reads. Each returns rows, or raises when it cannot be read.
#   A row: {"key", "title", "why", "at" (or None), "say", "where"}
# --------------------------------------------------------------------------


def _short(text, n: int = 80) -> str:
    t = " ".join(str(text or "").split())
    return t if len(t) <= n else t[: n - 3].rstrip() + "..."


def _num(v) -> Optional[float]:
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
        return float(v)
    return None


def _cards(now: float) -> list:
    import jarvis_gate
    out = []
    for row in jarvis_gate.history(200):
        if str(row.get("state") or "").lower() not in ("expired", "timed_out"):
            continue
        try:
            import jarvis_card_words as CW
            title = CW.title_for(row.get("action") or "")
        except Exception:  # noqa: BLE001
            title = "An approval card"
        title = _short(title)
        out.append({"key": f"cards:{row.get('id')}", "title": title,
                    "why": "This card timed out, so nothing happened.",
                    "at": _num(row.get("decided")) or _num(row.get("created")),
                    "say": f'The card "{title}" timed out. Please ask me again.',
                    "where": ""})
    return out


def _jobs(now: float) -> list:
    import jarvis_jobs
    out = []
    for row in jarvis_jobs.jobs(state="failed"):
        # A label made from outside text is shown to the owner but never put
        # into a sentence they might send back.
        title = _short(row.get("label") or row.get("handler") or "A job")
        say = "A job failed. Can we look at it?" if row.get("tainted") \
            else f'The job "{title}" failed. Can we look at it?'
        out.append({"key": f"jobs:{row.get('id')}", "title": title,
                    "why": "This job failed and is still open.",
                    "at": _num(row.get("finished")) or _num(row.get("created")),
                    "say": say, "where": ""})
    return out


def _setups(now: float) -> list:
    import jarvis_setup
    saved = jarvis_setup._read_saved()
    if not saved.get("in_progress") or saved.get("completed_version", 0) >= jarvis_setup.QUIZ_VERSION \
            or saved.get("dismissed_at"):
        return []
    return [{"key": "setups:questions", "title": "Setup questions",
             "why": "You started them and have not finished.", "at": None,
             "say": "", "where": "Open Settings and find the setup questions."}]


def _goals(now: float) -> list:
    import jarvis_goals
    out = []
    for r in jarvis_goals.get().brief_lines(now, 50):
        days = int(r.get("stalled_days") or 0)
        if not days:
            continue
        title = _short(r.get("text"))
        last = now - days * DAY
        # The key holds the day it last moved, so a goal that moves and stops
        # again is a new line, and a dropped one stays dropped until then.
        out.append({"key": f"goals:{r.get('id')}:{int(last // DAY)}", "title": title,
                    "why": f"No movement for {days} days. Still open.", "at": last,
                    "say": f'Help me with the next step on my goal "{title}".', "where": ""})
    return out


_CLOSERS = re.compile(
    r"(?:anything else|something else|can i help|may i help|help with anything|does (?:that|this) help|"
    r"any (?:other )?questions|how can i help|what else)", re.I)


def _asks(text) -> bool:
    """Does this answer END on a real question (not a polite goodbye)?"""
    t = str(text or "").rstrip().rstrip("*_`\"') ")
    if not t.endswith("?"):
        return False
    last = re.split(r"(?<=[.!?])\s+|\n", t)[-1]
    return not _CLOSERS.search(last)


def _asked(now: float, days: int) -> list:
    import jarvis_chat_log
    import jarvis_sensitive as SENSITIVE   # missing: no guesses at all
    got = jarvis_chat_log.last_answers(limit=60, days=days or 3650)
    if got.get("hidden") or got.get("why"):
        raise Unreadable(str(got.get("why") or "hidden"))
    out = []
    for chat in got.get("chats") or []:
        at = _num(chat.get("at"))
        text, title = str(chat.get("text") or ""), str(chat.get("title") or "")
        if at is None or now - at < ASKED_AFTER or not _asks(text):
            continue
        if SENSITIVE.classify(title + "\n" + text, use_model=False).get("sensitive"):
            continue
        title = _short(title or "A chat", 60)
        out.append({"key": f"asked:{chat.get('id')}:{int(at)}", "title": title,
                    "why": "Atlas asked you something and the chat stops there.", "at": at,
                    "say": "", "where": "Open this chat in History to answer it."})
    return out


def _source(tid: str, now: float, st: dict) -> list:
    if tid == "cards":
        return _cards(now)
    if tid == "jobs":
        return _jobs(now)
    if tid == "setups":
        return _setups(now)
    if tid == "goals":
        return _goals(now)
    return _asked(now, st["delete_days"])


def _wanted(st: dict) -> list:
    return [t for t, _, guess in TYPES
            if t not in st["off"] and (not guess or st["show"] == "guesses")]


def _collect(st: dict, now: float) -> tuple:
    """(rows of every wanted type, the labels of the types that could not be read)."""
    rows, unread = [], []
    labels = {t: label for t, label, _ in TYPES}
    for tid in _wanted(st):
        try:
            got = _source(tid, now, st)
        except Exception:  # noqa: BLE001 - absent or unreadable: said, never guessed
            unread.append(labels[tid])
            continue
        for row in got:
            row["type"] = tid
            row["guess"] = tid == "asked"
            rows.append(row)
    return rows, unread


def _sweep(st: dict, rows: list, now: float) -> list:
    """The rows still on the list. Marks what has aged out as deleted for good
    (only its key: the record behind it is never touched)."""
    out = []
    for row in rows:
        rec = st["items"].setdefault(row["key"], {"seen": int(now)})
        if rec.get("gone"):
            continue
        at = row["at"] or _num(rec.get("seen")) or now
        row["at"] = at
        row["pinned"] = bool(rec.get("keep"))
        age = now - at
        if not row["pinned"] and st["delete_days"] and age > st["delete_days"] * DAY:
            rec["gone"] = int(now)
            continue
        row["older"] = bool(not row["pinned"] and st["fade_days"] and age > st["fade_days"] * DAY)
        out.append(row)
    out.sort(key=lambda r: (r["guess"], r["older"], -r["at"]))
    return out


def _words(value: int, choices) -> str:
    return dict(choices)[value]


def _hidden(query: dict) -> bool:
    try:
        import jarvis_private_view
        return bool(jarvis_private_view.effective(
            app_locked=query.get("app_locked"),
            hide_memory_lists=query.get("hide_memory_lists"))["locked"])
    except Exception:  # noqa: BLE001 - the flags the app sent still count
        return str(query.get("app_locked")) == "1" or str(query.get("hide_memory_lists")) == "1"


def status(now: Optional[float] = None, *, hidden: bool = False) -> dict:
    """GET /api/loose-ends."""
    now = time.time() if now is None else now
    with _LOCK:
        try:
            st = _read()
        except Unreadable:
            return {"ok": True, "on": False, "items": [], "count": 0, "types": [], "hidden": False,
                    "why": "Loose ends could not read its own file, so it shows nothing."}
        rows, unread = [], []
        if st["on"]:
            before = json.dumps(st, sort_keys=True)
            got, unread = _collect(st, now)
            rows = _sweep(st, got, now)
            rows = [r for r in rows if not st["items"][r["key"]].get("dropped")]
            if json.dumps(st, sort_keys=True) != before:
                try:
                    _write(st)
                except OSError:
                    pass
    count = sum(1 for r in rows if not r["guess"] and not r["older"])
    items = [{k: r[k] for k in ("key", "type", "title", "why", "at", "guess", "older", "pinned",
                                "say", "where")} for r in rows]
    for it in items:
        it["at"] = int(it["at"])
        it["remind_say"] = f'Remind me tomorrow at 9 to look at "{it["title"]}".'
    if hidden:
        items = []
    return {
        "ok": True, "on": st["on"], "show": st["show"], "fade_days": st["fade_days"],
        "delete_days": st["delete_days"], "count": count, "items": items, "hidden": hidden,
        "shown": SHOWN, "guess_warning": GUESS_WARNING,
        "types": [{"id": t, "label": label, "guess": guess, "on": t not in st["off"]}
                  for t, label, guess in TYPES],
        "show_choices": [{"value": v, "label": w} for v, w in SHOW],
        "fade_choices": [{"value": v, "label": w} for v, w in FADE],
        "delete_choices": [{"value": v, "label": w} for v, w in DELETE],
        "why": HIDDEN_WORDS if hidden else
               ("Some things could not be read just now: " + ", ".join(unread) + "." if unread else ""),
    }


# --------------------------------------------------------------------------
#   Changes: only ever to this module's own file
# --------------------------------------------------------------------------


def _refuse(words: str, code: int = 400) -> tuple:
    return code, {"ok": False, "error": words, "message": words}


def _done(said: str, **more) -> tuple:
    out = {"ok": True, "said": said, "message": said}
    out.update(more)
    return 200, out


def _plural(n: int) -> str:
    return "1 item" if n == 1 else f"{n} items"


def set_settings(changes: dict, *, confirm: bool = False, now: Optional[float] = None) -> tuple:
    now = time.time() if now is None else now
    if not isinstance(changes, dict) or not changes:
        return _refuse("Say what to change.")
    with _LOCK:
        st = _read()
        new = dict(st, off=list(st["off"]))
        for key, value in changes.items():
            if key == "on" and isinstance(value, bool):
                new["on"] = value
            elif key == "show" and value in [k for k, _ in SHOW]:
                new["show"] = value
            elif key == "fade_days" and type(value) is int and value in [k for k, _ in FADE]:
                new["fade_days"] = value
            elif key == "delete_days" and type(value) is int and value in [k for k, _ in DELETE]:
                new["delete_days"] = value
            elif key == "types" and isinstance(value, dict) \
                    and all(k in [t for t, _, _ in TYPES] and isinstance(v, bool) for k, v in value.items()):
                for k, v in value.items():
                    new["off"] = [t for t in new["off"] if t != k] + ([] if v else [k])
                    new["drops"] = {t: n for t, n in new["drops"].items() if t != k}
            else:
                return _refuse("That is not a Loose ends setting.")
        days, old = new["delete_days"], st["delete_days"]
        if days and (not old or days < old):
            # Deleting cannot be undone, so a shorter time says how many first.
            rows, _unread = _collect(dict(new, on=True), now)
            lost = 0
            for row in rows:
                rec = st["items"].get(row["key"], {})
                at = row["at"] or _num(rec.get("seen")) or now
                if not (rec.get("gone") or rec.get("dropped") or rec.get("keep")) and now - at > days * DAY:
                    lost += 1
            if lost and not confirm:
                said = (f"That would remove {_plural(lost)} from Loose ends for good. "
                        "The chats, goals and cards behind them stay. Are you sure?")
                return 409, {"ok": False, "needs_confirm": True, "count": lost,
                             "error": said, "message": said}
        _write(new)
    if "show" in changes and new["show"] == "guesses":
        return _done("Loose ends now includes guesses. " + GUESS_WARNING)
    if "show" in changes:
        return _done("Loose ends now shows sure things only.")
    if "delete_days" in changes:
        return _done("Delete after: " + _words(new["delete_days"], DELETE) + ".")
    if "fade_days" in changes:
        return _done("Fade after: " + _words(new["fade_days"], FADE) + ".")
    if "on" in changes:
        return _done("Loose ends is on." if new["on"] else "Loose ends is off.")
    return _done("Saved.")


ACTS = ("done", "drop", "not_unfinished", "keep", "unkeep")


def act(do: str, key: str, now: Optional[float] = None) -> tuple:
    now = time.time() if now is None else now
    if do not in ACTS or not isinstance(key, str) or not key:
        return _refuse("Send \"do\" and the line's \"key\".")
    with _LOCK:
        st = _read()
        rec = st["items"].get(key)
        if rec is None:
            return _refuse("That line is not on the list any more.", 404)
        tid = key.split(":", 1)[0]
        ask_off = None
        if do in ("keep", "unkeep"):
            rec["keep"] = do == "keep"
            said = "Kept: it will not fade or be deleted." if rec["keep"] else "No longer kept."
        else:
            rec["dropped"] = int(now)
            said = "Done." if do == "done" else "Dropped. It will not come back."
            if do == "done":
                st["drops"].pop(tid, None)
            else:
                st["drops"][tid] = st["drops"].get(tid, 0) + 1
                if st["drops"][tid] >= 2:
                    st["drops"].pop(tid, None)
                    label = {t: label for t, label, _ in TYPES}.get(tid, tid)
                    ask_off = {"type": tid, "question": f'Stop listing "{label}"?'}
        _write(st)
    return _done(said, **({"ask_off": ask_off} if ask_off else {}))


def clear(confirm: bool, now: Optional[float] = None) -> tuple:
    now = time.time() if now is None else now
    with _LOCK:
        st = _read()
        rows, _unread = _collect(dict(st, on=True), now)
        live = [r for r in _sweep(st, rows, now) if not st["items"][r["key"]].get("dropped")]
        if not live:
            return _done("There is nothing to clear.")
        if not confirm:
            said = f"Clear {_plural(len(live))} from Loose ends for good?"
            return 409, {"ok": False, "needs_confirm": True, "count": len(live),
                         "error": said, "message": said}
        for r in live:
            st["items"][r["key"]]["dropped"] = int(now)
        _write(st)
    return _done(f"Cleared {_plural(len(live))}.")


def handle_post(body, now: Optional[float] = None) -> tuple:
    """(code, answer). {"set": {...}, "confirm"} | {"do": ..., "key"} |
    {"do": "clear", "confirm"}."""
    if not isinstance(body, dict):
        return _refuse("Send a JSON object.")
    confirm = body.get("confirm") is True
    try:
        if "set" in body:
            return set_settings(body["set"], confirm=confirm, now=now)
        if body.get("do") == "clear":
            return clear(confirm, now)
        if "do" in body:
            return act(body.get("do"), body.get("key"), now)
    except Unreadable:
        return _refuse("Loose ends could not read its own file, so nothing was changed.", 503)
    except OSError:
        return _refuse("Loose ends could not save, so nothing was changed.", 503)
    return _refuse("Send \"set\" or \"do\".")


# --------------------------------------------------------------------------
#   By asking (typed chat and Atlas Live, through jarvis_quick)
# --------------------------------------------------------------------------

_NAME = r"(?:my |the )?loose ends(?: list)?"
_LIST = re.compile(
    rf"(?:(?:what(?:'s| is| are)|show(?: me)?|list|read(?: me)?|tell me|do i have|have i got|are there|any)"
    rf"\s+(?:(?:on|in)\s+)?(?:any\s+)?)?{_NAME}(?:\s+do i have)?", re.I)
_GUESS_ON = re.compile(rf"(?:also )?(?:include|show) guesses (?:on|in) {_NAME}", re.I)
_GUESS_OFF = re.compile(
    rf"(?:(?:show )?(?:only sure things|sure things only) (?:on|in) {_NAME}|"
    rf"(?:stop (?:including|showing)|hide|no) guesses (?:on|in) {_NAME})", re.I)
_ONOFF = re.compile(rf"(?:turn|switch) (?:(on|off) {_NAME}|{_NAME} (on|off))", re.I)
_SPAN = {"a week": 7, "1 week": 7, "one week": 7, "2 weeks": 14, "two weeks": 14, "a month": 30,
         "1 month": 30, "one month": 30, "30 days": 30, "90 days": 90, "3 months": 90,
         "three months": 90, "a year": 365, "1 year": 365, "one year": 365}
_SPANS = "|".join(sorted(_SPAN, key=len, reverse=True))
_KEEP = re.compile(
    rf"(?:keep|delete) (?:my |the )?loose ends (?:for |after )?({_SPANS}|forever|until i clear them)"
    r"(?P<yes>,? yes,? remove them)?", re.I)
_FADE = re.compile(rf"fade (?:my |the )?loose ends (?:after )?({_SPANS}|never)|never fade {_NAME}", re.I)


def parse(text) -> Optional[dict]:
    """The act a whole sentence asks for, or None."""
    t = " ".join(str(text or "").replace("\u2019", "'").split()).rstrip(" ?.!")
    if not t or len(t) > 120 or "loose end" not in t.lower():
        return None
    t = re.sub(r"^(?:hey atlas,? |atlas,? |please |can you |could you )+", "", t, flags=re.I)
    t = re.sub(r",? please$", "", t, flags=re.I)
    if _LIST.fullmatch(t):
        return {"do": "list"}
    if _GUESS_ON.fullmatch(t):
        return {"do": "set", "set": {"show": "guesses"}}
    if _GUESS_OFF.fullmatch(t):
        return {"do": "set", "set": {"show": "sure"}}
    m = _ONOFF.fullmatch(t)
    if m:
        return {"do": "set", "set": {"on": (m.group(1) or m.group(2)).lower() == "on"}}
    m = _KEEP.fullmatch(t)
    if m:
        return {"do": "set", "set": {"delete_days": _SPAN.get(m.group(1).lower(), 0)},
                "confirm": bool(m.group("yes"))}
    m = _FADE.fullmatch(t)
    if m:
        days = _SPAN.get((m.group(1) or "never").lower(), 0)
        return {"do": "set", "set": {"fade_days": days}}
    return None


def handle(asked: dict, now: Optional[float] = None) -> str:
    """The reply to a sentence parse() understood."""
    if asked.get("do") == "set":
        changes = asked["set"]
        for key, choices in (("delete_days", DELETE), ("fade_days", FADE)):
            if key in changes and changes[key] not in [k for k, _ in choices]:
                return ("Loose ends can do that for: "
                        + ", ".join(w.lower() for _, w in choices) + ".")
        code, out = handle_post({"set": changes, "confirm": asked.get("confirm") is True}, now)
        if out.get("needs_confirm"):
            span = next(w for k, w in DELETE if k == changes.get("delete_days"))
            return (out["message"] + f' To go ahead, say "keep loose ends for {span.lower()}, '
                    'yes remove them".')
        return str(out.get("message") or "")
    st = status(now, hidden=_hidden({}))
    if st["hidden"]:
        return HIDDEN_WORDS
    if not st["on"]:
        return st["why"] or "Loose ends is off."
    sure = [i for i in st["items"] if not i["guess"] and not i["older"]]
    guesses = [i for i in st["items"] if i["guess"] and not i["older"]]
    older = sum(1 for i in st["items"] if i["older"])
    lines = []
    if sure:
        lines.append(f"Still open: {_plural(len(sure))}.")
        lines += [f"- {i['title']}: {i['why']}" for i in sure[:SHOWN]]
    else:
        lines.append("No loose ends right now.")
    if guesses:
        lines.append("May be unfinished:")
        lines += [f"- {i['title']}" for i in guesses[:SHOWN]]
    if older:
        lines.append(f"Older: {older}. The full list is under Coming up.")
    if st["why"]:
        lines.append(st["why"])
    return "\n".join(lines)


# --------------------------------------------------------------------------
#   The route
# --------------------------------------------------------------------------


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap do_GET/do_POST so this module answers /api/loose-ends. The shape
    jarvis_promise.install uses; the ready plug-in loose-ends names this
    module, so no patch is needed."""
    from urllib.parse import parse_qsl, urlsplit
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_loose_ends", False):
        return "loose-ends     one quiet list of unfinished things (already on)"

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:  # noqa: BLE001
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        parts = urlsplit(str(getattr(self, "path", "") or ""))
        if parts.path.rstrip("/") != ROUTE:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = 200, status(hidden=_hidden(dict(parse_qsl(parts.query))))
        except Exception as exc:  # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != ROUTE:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:  # noqa: BLE001
            body = None
        try:
            code, out = handle_post(body)
        except Exception as exc:  # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_loose_ends = True   # type: ignore[attr-defined]
    do_POST._jarvis_loose_ends = True  # type: ignore[attr-defined]
    handler_cls.do_GET, handler_cls.do_POST = do_GET, do_POST
    return "loose-ends     one quiet list of unfinished things (GET/POST /api/loose-ends)"
