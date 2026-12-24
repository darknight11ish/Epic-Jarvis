"""jarvis_routines.py - routines you say once (2026-12-13).

"When I say movie night, turn on quiet hours, then set a timer for two
hours" saves a ROUTINE: a name and a short list of the owner's own sentences.
Saying "movie night" later runs those sentences, one after another, exactly as
if the owner had typed them one by one (the owner's choice of 2026-12-13, from
the competitor list: Alexa, Google Home and Siri Shortcuts all have phrase
routines). This is Pillar 27's first, smallest step (docs/DECISIONS.md,
"Pillar 27 (routines)").

NEW MODULE, shipped whole. It runs nothing itself: jarvis_quick runs each step
through its own `_answer_one`, the same door a typed sentence takes.

WHY EVERY STEP IS "AS IF TYPED", AND NOTHING MORE
  * A step is one of the owner's OWN sentences, kept word for word. No model
    writes, plans or changes a step - the plan card is closed by measurement on
    this PC's models (jarvis_plan.CLOSED_BY_MEASUREMENT), and a routine does not
    need one: the owner wrote the list.
  * A step must be a sentence the fast path itself answers, with no model.
    That is checked when the routine is saved, and again every time it runs; a
    step that is no longer understood stops the run before ANY step runs.
  * Each step keeps its own approval card, its own undo and its own refusals.
    Saving a routine approves nothing, and running one approves nothing: a step
    that would raise a card when typed raises the same card when run. This is
    the strictest of the three Pillar 27 options (Option A in spirit), chosen
    because Option B's one-receipt shape still waits on the owner's answer to
    its caveat.
  * The same limits as several requests in one message (jarvis_quick
    `_answer_multi`, 2026-12-10): no step that deletes or asks for "all", no
    "forget" step, and no two steps that turn one switch both on and off.
  * A routine never runs another routine, never saves or deletes one, and never
    runs in a private chat. Saving or deleting one is refused in a temporary
    chat, which keeps nothing.

THE MASTER SWITCH ("Run routines by name")
ON by default: a routine runs only after the owner saved it, in his own words.
Off, a saved routine's name is an ordinary sentence again and nothing is lost.
At once in both directions, no card - it only stops or restarts something the
owner set up himself. Settings on both apps, by chat ("turn off routines") and
in Atlas Live.

Stored in routines.json in the settings folder. Stdlib only; ASCII only.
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

PATH = "/api/routines"
FILE_NAME = "routines.json"

#: Keep routines short and few, so a list stays readable and one name never
#: starts a long chain the owner has forgotten.
MAX_ROUTINES = 20
MAX_STEPS = 6
MAX_NAME_CHARS = 40
MAX_NAME_WORDS = 5
MAX_STEP_CHARS = 200

#: Names that are too ordinary to be a trigger: a "yes" must stay a yes.
RESERVED = frozenset({
    "yes", "no", "ok", "okay", "thanks", "thank you", "stop", "cancel", "help",
    "hi", "hello", "hey", "go", "undo", "again", "sure", "nope", "yep", "done",
    "atlas", "jarvis", "hey atlas", "hey jarvis", "routine", "routines",
})

#: A step that bulk-deletes or forgets is never part of a routine - the same
#: rule as several requests in one message.
_BULK = re.compile(r"\b(?:delete|remove|erase|wipe|clear|forget|all\s+(?:of\s+)?(?:my|the)|"
                   r"every|everything)\b", re.I)
#: Intents a routine step may never be.
FORBIDDEN_STEP_INTENTS = frozenset({
    "forget_range", "forget_all", "chat_tag",
    "mode_set", "mode_act",
    "routine_run", "routine_save", "routine_delete", "routine_show", "routine_list",
})

OFF_WORDS = ("Routines are switched off, so I did not run it. Turn them back on in "
             "Settings, Routines, or say \"turn on routines\".")

_LOCK = threading.Lock()


class Refused(Exception):
    """A change that was not made, in words."""


# --------------------------------------------------------------------------
#   The file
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


def file_path() -> Path:
    return _config_dir() / FILE_NAME


def _load() -> dict:
    """{"enabled": bool, "routines": [{"name", "steps", "saved_at"}]}. A missing
    or damaged file reads as ON with no routines; a damaged row is skipped."""
    out = {"enabled": True, "routines": []}
    try:
        doc = json.loads(file_path().read_text(encoding="utf-8"))
    except Exception:
        return out
    if not isinstance(doc, dict):
        return out
    if doc.get("enabled") is False:
        out["enabled"] = False
    rows = doc.get("routines")
    if isinstance(rows, list):
        for r in rows[:MAX_ROUTINES]:
            if not isinstance(r, dict):
                continue
            name = r.get("name")
            steps = r.get("steps")
            if not isinstance(name, str) or not isinstance(steps, list):
                continue
            steps = [s for s in steps if isinstance(s, str) and s.strip()][:MAX_STEPS]
            if not name.strip() or not steps:
                continue
            out["routines"].append({"name": name.strip()[:MAX_NAME_CHARS], "steps": steps,
                                    "saved_at": r.get("saved_at") if isinstance(
                                        r.get("saved_at"), (int, float)) else None})
    return out


def _save(doc: dict) -> None:
    p = file_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(doc), encoding="utf-8")
        os.replace(tmp, p)
    except OSError as exc:
        raise Refused("Your routines could not be saved (%s)." % type(exc).__name__)


def enabled() -> bool:
    return _load()["enabled"] is True


def routines() -> list:
    return list(_load()["routines"])


def key(name) -> str:
    """The matching form of a name: lower case, plain apostrophes, single spaces,
    no edge punctuation or quotes."""
    s = str(name or "").replace("\u2019", "'").replace("\u2018", "'")
    s = s.replace("\u201c", '"').replace("\u201d", '"').lower()
    s = re.sub(r"\s+", " ", s).strip(" \t.,!?;:\"'")
    return s


def find(name) -> Optional[dict]:
    k = key(name)
    if not k:
        return None
    for r in routines():
        if key(r["name"]) == k:
            return r
    return None


# --------------------------------------------------------------------------
#   Changes
# --------------------------------------------------------------------------

def set_enabled(on: bool) -> dict:
    with _LOCK:
        doc = _load()
        doc["enabled"] = bool(on)
        _save(doc)
    return view(said=switch_words(bool(on)))


def switch_words(on: bool) -> str:
    if on:
        return "Routines are on: saying a routine's name runs it."
    return ("Routines are off: a routine's name is an ordinary sentence again. "
            "Your routines are kept.")


def check_name(name, matcher: Optional[Callable] = None) -> str:
    """The name as it will be kept, or Refused in words."""
    shown = re.sub(r"\s+", " ", str(name or "")).strip(" \t.,!?;:\"'")
    k = key(shown)
    if len(k) < 3:
        raise Refused("A routine needs a name of at least three letters.")
    if len(shown) > MAX_NAME_CHARS or len(k.split()) > MAX_NAME_WORDS:
        raise Refused("Keep a routine's name to %d words or fewer." % MAX_NAME_WORDS)
    if not re.fullmatch(r"[a-z0-9' -]+", k):
        raise Refused("A routine's name can use letters, numbers, spaces, hyphens "
                      "and apostrophes only.")
    if k in RESERVED:
        raise Refused("\"%s\" is too ordinary to start a routine - you might say it "
                      "without meaning to. Pick another name." % shown)
    if matcher is not None:
        try:
            clash = matcher(shown)
        except Exception:
            clash = None
        if clash is not None and getattr(clash, "name", "") != "routine_run":
            raise Refused("\"%s\" already means something to me, so it cannot also start "
                          "a routine. Pick another name." % shown)
    return shown


def check_steps(steps, matcher: Callable, conflict: Optional[Callable] = None) -> list:
    """The steps as they will be kept, or Refused naming the step. `matcher`
    is jarvis_quick.match: a step must be a sentence the fast path answers."""
    clean = []
    for s in steps or []:
        t = re.sub(r"\s+", " ", str(s or "")).strip(" \t,;.")
        if t and t.lower() not in [c.lower() for c in clean]:
            clean.append(t)
    if not clean:
        raise Refused("A routine needs at least one step, like \"turn on quiet hours\".")
    if len(clean) > MAX_STEPS:
        raise Refused("A routine can have up to %d steps; that one has %d."
                      % (MAX_STEPS, len(clean)))
    intents = []
    for n, s in enumerate(clean, 1):
        if len(s) > MAX_STEP_CHARS:
            raise Refused("Step %d is too long. Keep each step to one short sentence." % n)
        if _BULK.search(s):
            raise Refused("Step %d (\"%s\") deletes, clears or forgets things, and a routine "
                          "never does that. Ask for it on its own instead." % (n, s))
        try:
            it = matcher(s)
        except Exception:
            it = None
        if it is None:
            raise Refused("I don't understand step %d (\"%s\") without thinking it through, "
                          "and a routine only takes sentences I answer directly, like "
                          "\"set a timer for 10 minutes\" or \"turn on quiet hours\"."
                          % (n, s))
        if getattr(it, "name", "") in FORBIDDEN_STEP_INTENTS:
            raise Refused("Step %d (\"%s\") cannot be part of a routine." % (n, s))
        intents.append(it)
    if conflict is not None:
        try:
            ask = conflict(intents)
        except Exception:
            ask = None
        if ask:
            raise Refused("Two steps turn the same switch both on and off, so I did not "
                          "save it. Keep the one you want.")
    return clean


def save(name, steps, *, matcher: Callable, conflict: Optional[Callable] = None) -> dict:
    """Save (or replace) one routine. Approves nothing. Raises Refused."""
    shown = check_name(name, matcher)
    clean = check_steps(steps, matcher, conflict)
    with _LOCK:
        doc = _load()
        rows = [r for r in doc["routines"] if key(r["name"]) != key(shown)]
        replaced = len(rows) != len(doc["routines"])
        if not replaced and len(rows) >= MAX_ROUTINES:
            raise Refused("You already have %d routines, the most I keep. Delete one first."
                          % MAX_ROUTINES)
        rows.append({"name": shown, "steps": clean, "saved_at": int(time.time())})
        doc["routines"] = rows
        _save(doc)
    return {"name": shown, "steps": clean, "replaced": replaced}


def delete(name) -> dict:
    with _LOCK:
        doc = _load()
        k = key(name)
        rows = [r for r in doc["routines"] if key(r["name"]) != k]
        if len(rows) == len(doc["routines"]):
            raise Refused("You have no routine called \"%s\". %s"
                          % (str(name or "").strip(), list_words(doc["routines"])))
        gone = next(r for r in doc["routines"] if key(r["name"]) == k)
        doc["routines"] = rows
        _save(doc)
    return {"name": gone["name"], "said": "Deleted the \"%s\" routine." % gone["name"]}


# --------------------------------------------------------------------------
#   Words
# --------------------------------------------------------------------------

def steps_words(steps: list) -> str:
    return "\n".join("%d. %s" % (n, s) for n, s in enumerate(steps, 1))


def saved_words(out: dict) -> str:
    head = ("Replaced your \"%s\" routine." if out.get("replaced")
            else "Saved your \"%s\" routine.") % out["name"]
    return (head + " Saying \"%s\" will do these, one after another, just as if you "
            "typed each one:\n%s\nA step that needs your approval still asks for it."
            % (out["name"], steps_words(out["steps"])))


def show_words(r: dict) -> str:
    return ("\"%s\" does these, in order:\n%s\nNothing ran - say \"%s\" to run it."
            % (r["name"], steps_words(r["steps"]), r["name"]))


def list_words(rows: Optional[list] = None) -> str:
    rows = routines() if rows is None else rows
    if not rows:
        return ("You have no routines yet. Say \"when I say movie night, turn on quiet "
                "hours, then set a timer for 2 hours\" to make one.")
    names = ["\"%s\" (%d step%s)" % (r["name"], len(r["steps"]),
                                     "" if len(r["steps"]) == 1 else "s") for r in rows]
    lead = "You have 1 routine: " if len(rows) == 1 else "You have %d routines: " % len(rows)
    words = lead + _join(names) + "."
    if not enabled():
        words += " Routines are switched off right now."
    return words


def _join(items: list) -> str:
    items = [str(x) for x in items]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def view(said: str = "") -> dict:
    """What GET answers and both apps draw."""
    doc = _load()
    out = {"ok": True, "enabled": doc["enabled"],
           "routines": [{"name": r["name"], "steps": list(r["steps"])} for r in doc["routines"]],
           "max_routines": MAX_ROUTINES, "max_steps": MAX_STEPS}
    if said:
        out["said"] = said
    return out


# --------------------------------------------------------------------------
#   Routes
# --------------------------------------------------------------------------

def handle_get(route: str) -> tuple:
    if route != PATH:
        return 404, {"error": "that address is not an Atlas route"}
    return 200, view()


def handle_post(route: str, body) -> tuple:
    """{"enabled": bool} flips the master switch; {"delete": name} deletes one
    routine. Both at once, no card. Routines are MADE by chat or Atlas Live
    only, so a step is always a sentence the owner wrote and the fast path
    checked; this route does not save one."""
    if route != PATH:
        return 404, {"error": "that address is not an Atlas route"}
    if not isinstance(body, dict):
        return 400, {"ok": False, "why": "Send {\"enabled\": true or false} or {\"delete\": name}."}
    try:
        if "enabled" in body:
            if not isinstance(body["enabled"], bool):
                return 400, {"ok": False, "why": "\"enabled\" must be true or false."}
            return 200, set_enabled(body["enabled"])
        if "delete" in body:
            out = delete(body.get("delete"))
            return 200, view(said=out["said"])
    except Refused as exc:
        return 400, {"ok": False, "why": str(exc)}
    return 400, {"ok": False, "why": "Send {\"enabled\": true or false} or {\"delete\": name}."}


def install(handler_cls, *, origin_ok, token_ok, read_body=None) -> str:
    """Answer GET and POST /api/routines after the server's own origin and token
    checks; every other request goes to the original handler."""
    if handler_cls.__dict__.get("_jarvis_routines_on"):
        return "  routines   Routines (already on)"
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
    handler_cls._jarvis_routines_on = True
    return "  routines   Routines you say once: on"
