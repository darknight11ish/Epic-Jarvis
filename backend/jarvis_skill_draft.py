"""jarvis_skill_draft.py - the local model drafts a skill into the owner's
private folder; the owner reads it and turns it on.

WHY IT EXISTS (the owner, 2026-12-27): he asked whether he can build his own
skills that never go on GitHub, with more say over them, and picked "Both":
this helper, and accepting a refused skill of his own as warnings
(jarvis_skill_menu.py).

WHAT IT DOES

  "draft a skill that plans my week"   (chat, or the box in Settings)

The model on THIS PC is asked for a name, when to use it, numbered steps,
pitfalls and how to check it worked. The answer is written to
`<settings>/private/skills/<name>/SKILL.md` (jarvis_private_addons.py), never
over a folder that is already there. It is a DRAFT: nothing is installed or
turned on, so the model reads none of it until the owner adds it, through the
same scan and the same one card as any other skill.

WHAT THE MODEL IS GIVEN: the owner's request and a fixed instruction. No chat
history, no memory, no files, no web page - so text somebody else wrote cannot
put words into the draft. The request is the owner's own, typed or said.

A model reached over the internet is refused (CLAUDE.md rule 1), and text the
secret scrubber cannot clear is not written.

Standard library only.
"""
from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Callable, Optional

MAX_WANT = 1000
MAX_ITEMS = 8

SYSTEM = (
    "You write an Atlas skill: short instructions an assistant reads later to do "
    "one kind of job the way its owner likes. Use only what the request says; do "
    "not invent facts about the owner. No web addresses, no commands, no code. "
    "name: two to four words. description: one line saying when to use it. "
    "steps: what to do, in order. pitfalls: mistakes to avoid. done: how to tell "
    "it went right.")

SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "description": {"type": "string"},
        "steps": {"type": "array", "items": {"type": "string"}},
        "pitfalls": {"type": "array", "items": {"type": "string"}},
        "done": {"type": "string"},
    },
    "required": ["name", "description", "steps", "pitfalls", "done"],
}


def _mod(name: str):
    try:
        return __import__(name)
    except Exception:                                   # noqa: BLE001
        return None


def _ask_model(want: str) -> dict:
    """The model on this PC, or a plain reason why not."""
    helpers = _mod("jarvis_helpers")
    local = _mod("jarvis_chatbot_local")
    if helpers is None or local is None:
        raise ValueError("the model cannot be reached from here")
    url, model = helpers._lane()
    if not model:
        raise ValueError("no model is loaded")
    if local.is_cloud_model(model) or not local.is_loopback(url):
        raise ValueError("a draft is only written by a model on this PC, and the "
                         "one in use is not")
    return helpers.local_model(SYSTEM, "Request: " + want, SCHEMA, 900)


def _slug(name: str) -> str:
    s = str(name or "").strip().lower().replace(" ", "-")
    s = re.sub(r"[^a-z0-9-]", "", s)
    return re.sub(r"-{2,}", "-", s).strip("-")[:48].strip("-")


def _line(value, cap: int) -> str:
    return " ".join(str(value or "").split())[:cap]


def _lines(value) -> list:
    rows = value if isinstance(value, list) else [value]
    return [_line(v, 400) for v in rows if _line(v, 400)][:MAX_ITEMS]


def _free_folder(root: Path, name: str) -> tuple:
    for n in range(1, 21):
        candidate = name if n == 1 else f"{name}-{n}"
        if not (root / candidate).exists():
            return candidate, root / candidate
    raise ValueError(f"there are already many skills called {name} in your folder")


def draft(want: str, *, ask_model: Optional[Callable[[str], dict]] = None) -> dict:
    """Write one draft. {"ok", "name", "path", "text", "words"}."""
    want = _line(want, MAX_WANT + 1)
    if not want:
        return {"ok": False, "words": "Say what the skill should do."}
    if len(want) > MAX_WANT:
        return {"ok": False, "words": f"Keep the request under {MAX_WANT} letters."}
    try:
        import jarvis_private_addons as private
        import jarvis_skill_hub as hub
        import jarvis_skills as sk
    except Exception:                                   # noqa: BLE001
        return {"ok": False, "words": "Skill drafting is not set up on this PC."}
    try:
        import jarvis_scrub as scrub
    except Exception:                                   # noqa: BLE001
        return {"ok": False, "words": "Nothing was written: the secret scrubber is "
                                      "missing from this PC."}
    try:
        got = (ask_model or _ask_model)(want)
        clean = lambda v: str(scrub.scrub_text(v))     # noqa: E731
        name = _slug(got.get("name")) or "my-skill"
        description = clean(_line(got.get("description"), 300)) or clean(want[:200])
        steps = [clean(x) for x in _lines(got.get("steps"))]
        if not steps:
            return {"ok": False, "words": "The model gave no steps, so nothing was "
                                          "written. Try saying it another way."}
        body = hub.distil_body(
            when=description, procedure=steps,
            pitfalls=[clean(x) for x in _lines(got.get("pitfalls"))] or "None noted.",
            verification=clean(_line(got.get("done"), 600)) or "Check the result.")
    except ValueError as exc:
        return {"ok": False, "words": f"Nothing was written: {exc}."}
    except Exception as exc:                            # noqa: BLE001
        return {"ok": False, "words": "Nothing was written: the model did not "
                                      f"answer ({type(exc).__name__})."}
    try:
        root = Path(private.skills_dir())
        name, folder = _free_folder(root, name)
        text = sk._TEMPLATE.format(name=name, description=description,
                                   title=name.replace("-", " ").title(), body=body)
        folder.mkdir(parents=True, exist_ok=False)
        (folder / "SKILL.md").write_text(text, "utf-8")
    except (OSError, ValueError) as exc:
        return {"ok": False, "words": f"The draft could not be saved ({exc})."}
    return {"ok": True, "name": name, "path": str(folder), "text": text,
            "words": (f"I drafted the skill {name}. It is saved in your private "
                      f"folder and is off. Read it, then add it in Settings, "
                      f"Skills, on the PC.")}


# --------------------------------------------------------------------------
#   One draft at a time, in the background
# --------------------------------------------------------------------------

_LOCK = threading.Lock()
_JOB: dict = {"state": "idle", "result": {}}


def status() -> dict:
    with _LOCK:
        return {"state": _JOB["state"], **_JOB["result"]}


def start(want: str, **hooks) -> tuple:
    want = str(want or "").strip()
    if not want:
        why = "Say what the skill should do."
        return 400, {"ok": False, "words": why, "error": why}
    with _LOCK:
        if _JOB["state"] == "working":
            why = "A draft is already being written."
            return 409, {"ok": False, "state": "working", "words": why, "error": why}
        _JOB.update(state="working", result={"words": "Writing the draft."})

    def work() -> None:
        out = draft(want, **hooks)
        with _LOCK:
            _JOB.update(state="done", result=out)

    threading.Thread(target=work, daemon=True, name="skill-draft").start()
    return 202, {"ok": True, "state": "working",
                 "words": "Writing the draft. This can take a minute."}


def request(body) -> tuple:
    """POST /api/skills/draft: {"want": "..."}."""
    body = body if isinstance(body, dict) else {}
    return start(str(body.get("want") or ""))


# --------------------------------------------------------------------------
#   Chat
# --------------------------------------------------------------------------

_DRAFT = re.compile(
    r"(?:(?:please|can you|could you)\s+)?"
    r"(?:draft|write|create)\s+(?:me\s+)?(?:a|an|my)\s+(?:new\s+)?skill\s+"
    r"(?:that|to|for|which|about)\s+(?P<want>.{3,})")
_SHOW = re.compile(
    r"(?:show|read)\s+(?:me\s+)?(?:the|my)\s+skill\s+draft"
    r"|how\s+did\s+the\s+skill\s+draft\s+go\??"
    r"|is\s+the\s+skill\s+draft\s+(?:done|ready)\??")


def parse(text: str) -> Optional[dict]:
    s = re.sub(r"\s+", " ", str(text or "").strip().lower()).rstrip(".!")
    if _SHOW.fullmatch(s):
        return {"do": "show"}
    m = _DRAFT.fullmatch(s)
    if m:
        return {"do": "draft", "want": m.group("want").strip()}
    return None


def chat_answer(intent: dict) -> str:
    if intent.get("do") == "show":
        got = status()
        if got["state"] == "idle":
            return "No skill has been drafted since Atlas started."
        if got.get("text"):
            return f"{got.get('words', '')}\n\n{got['text']}"
        return str(got.get("words") or "The draft is still being written.")
    _status, out = start(intent.get("want") or "")
    if out.get("ok"):
        return ('Writing the draft. Say "show me the skill draft" in a minute '
                "to read it.")
    return out["words"]
