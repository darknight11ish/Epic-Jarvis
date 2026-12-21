"""Atlas's "Test with me" (2026-12-21): walk the owner through ONE feature at a time.

Atlas picks a feature the owner has not tested yet, says in plain words where
to find it and what to try (read from the feature guide, the same rows the
"what can you do" answer uses), then waits. The owner says how it went:
"it works", "it doesn't work", "it's confusing" - and may add what they want
changed ("I want it to ..."). Atlas writes both down, then offers the next one.

Rules this keeps:
  * It only RECORDS. It changes no setting, runs no tool, sends nothing, and
    raises no card; a wanted change is a note for a human to build, never
    something Atlas applies.
  * No model: the feature text comes from the guide and the verdicts are
    matched by plain patterns, so it works on a standby PC.
  * The owner's own words about a change stay in a file on this PC
    (self-test.json in the config folder). Nothing leaves it.
  * A feature already tested is not offered again unless asked ("test again").

Chat: "test a feature with me", "next feature", "it works", "it doesn't work",
"it is confusing", "I want it to <change>", "skip this one", "stop testing",
"what did we test". HTTP: POST /api/self_review {"do": "test", "act": ...}.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Optional

VERDICTS = ("works", "broken", "confusing", "skipped")
MAX_WANT = 400
MAX_WANTS_PER_FEATURE = 5
_LOCK = threading.RLock()


def _runner():
    import jarvis_review_runner as R
    return R


def path() -> Path:
    return _runner()._config_dir() / "self-test.json"


def load() -> dict:
    try:
        doc = json.loads(path().read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            raise ValueError
    except Exception:                                   # noqa: BLE001 - none/damaged: start again
        doc = {}
    if not isinstance(doc.get("done"), dict):
        doc["done"] = {}
    if not isinstance(doc.get("current"), (str, type(None))):
        doc["current"] = None
    return doc


def save(doc: dict) -> None:
    with _LOCK:
        p = path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(doc, indent=1), encoding="utf-8")
        os.replace(tmp, p)


def _rows() -> list:
    try:
        import jarvis_feature_guide as G
        rows = G.features()
    except Exception:                                   # noqa: BLE001 - guide not on this PC
        return []
    return [r for r in rows if isinstance(r, dict) and r.get("id") and r.get("title")]


def _row(fid: str) -> Optional[dict]:
    for r in _rows():
        if r["id"] == fid:
            return r
    return None


def next_feature(doc: Optional[dict] = None, *, skip: str = "") -> Optional[dict]:
    """The newest feature (the guide appends new ones) not yet tested."""
    doc = doc or load()
    for r in reversed(_rows()):
        if r["id"] != skip and r["id"] not in doc["done"]:
            return r
    return None


def test_step(row: dict) -> str:
    """The written test step: where it is, what to try, what it will ask."""
    parts = [f"Feature: {row['title']}.", str(row.get("what") or "").strip()]
    if row.get("where"):
        parts.append(f"Try it: {str(row['where']).strip()}")
    if row.get("asks"):
        parts.append(f"What to expect: {str(row['asks']).strip()}")
    if row.get("limit"):
        parts.append(f"Known limit: {str(row['limit']).strip()}")
    return "\n".join(p for p in parts if p)


def start(*, again: bool = False) -> dict:
    """Offer the next feature (or keep the one in progress)."""
    with _LOCK:
        doc = load()
        if again:
            doc["done"] = {}
        row = _row(doc["current"]) if doc["current"] and doc["current"] not in doc["done"] else None
        if row is None:
            row = next_feature(doc)
            doc["current"] = row["id"] if row else None
            save(doc)
    if row is None:
        return {"ok": True, "feature": None, "text": "You have tested every feature I know about."}
    return {"ok": True, "feature": row["id"], "title": row["title"], "text": test_step(row)}


def record(verdict: str, want: str = "") -> dict:
    """Write the owner's verdict on the feature in progress."""
    if verdict not in VERDICTS:
        raise ValueError("verdict must be one of " + ", ".join(VERDICTS))
    with _LOCK:
        doc = load()
        fid = doc["current"]
        if not fid:
            return {"ok": False, "error": "No feature is being tested. Say \"test a feature with me\"."}
        row = _row(fid)
        entry = doc["done"].get(fid) or {"wants": []}
        entry["verdict"] = verdict
        entry["title"] = (row or {}).get("title", fid)
        entry["at"] = int(time.time())
        want = re.sub(r"\s+", " ", (want or "")).strip()[:MAX_WANT]
        if want and len(entry["wants"]) < MAX_WANTS_PER_FEATURE:
            entry["wants"].append(want)
        doc["done"][fid] = entry
        save(doc)
    return {"ok": True, "feature": fid, "verdict": verdict, "title": entry["title"]}


def add_want(want: str) -> dict:
    """A wanted change, on the feature in progress (or the last one tested)."""
    with _LOCK:
        doc = load()
        fid = doc["current"] or (max(doc["done"], key=lambda k: doc["done"][k].get("at", 0))
                                 if doc["done"] else None)
        if not fid:
            return {"ok": False, "error": "No feature is being tested. Say \"test a feature with me\"."}
        row = _row(fid)
        entry = doc["done"].get(fid) or {"verdict": "works", "wants": [], "at": int(time.time()),
                                         "title": (row or {}).get("title", fid)}
        want = re.sub(r"\s+", " ", want or "").strip()[:MAX_WANT]
        if not want:
            return {"ok": False, "error": "Tell me what you want changed."}
        if len(entry["wants"]) >= MAX_WANTS_PER_FEATURE:
            return {"ok": False, "error": "That feature already has the most notes I keep."}
        entry["wants"].append(want)
        doc["done"][fid] = entry
        save(doc)
    return {"ok": True, "feature": fid, "title": entry["title"]}


def finish() -> dict:
    with _LOCK:
        doc = load()
        doc["current"] = None
        save(doc)
    return {"ok": True}


def view() -> dict:
    doc = load()
    cur = _row(doc["current"]) if doc["current"] else None
    done = sorted(doc["done"].items(), key=lambda kv: kv[1].get("at", 0), reverse=True)
    return {"current": ({"id": cur["id"], "title": cur["title"], "step": test_step(cur)}
                        if cur else None),
            "tested": len(done), "left": sum(1 for r in _rows() if r["id"] not in doc["done"]),
            "results": [{"id": k, "title": v.get("title", k), "verdict": v.get("verdict"),
                         "wants": list(v.get("wants") or [])} for k, v in done[:50]]}


# --------------------------------------------------------------------------
#   Chat
# --------------------------------------------------------------------------

_ASK = r"(?:(?:can|could|will|would)\s+you\s+)?(?:please\s+)?"
_START = re.compile(_ASK + r"(?:let'?s\s+|help\s+me\s+)?(?:test|try)\s+(?:out\s+)?(?:a|one|the\s+next|"
                    r"another|some)?\s*(?:new\s+)?features?(?:\s+with\s+me|\s+together)?"
                    r"(?:\s+please)?\??|" + _ASK + r"test\s+(?:with\s+me|me)|"
                    r"let'?s\s+test\s+(?:something|together)")
_AGAIN = re.compile(_ASK + r"test\s+(?:everything|all\s+(?:the\s+)?features)\s+again")
_NEXT = re.compile(r"(?:next|another)\s+(?:one|feature)(?:\s+please)?|what'?s\s+next")
_WORKS = re.compile(r"(?:it|that)\s+(?:works|worked|is\s+(?:good|fine)|was\s+(?:good|fine))"
                    r"(?:\s+(?:fine|well|great))?|works\s+for\s+me")
_BROKEN = re.compile(r"(?:it|that)\s+(?:doesn'?t|does\s+not|didn'?t|did\s+not)\s+work|"
                     r"(?:it|that)\s+(?:is|was)\s+(?:broken|not\s+working)|(?:it|that)\s+failed")
_CONFUSING = re.compile(r"(?:it|that)\s+(?:is|was)\s+confusing|i\s+(?:don'?t|do\s+not)\s+understand\s+(?:it|that)"
                        r"|(?:it|that)\s+(?:made\s+no|makes\s+no)\s+sense")
_SKIP = re.compile(r"skip\s+(?:this|that)(?:\s+one)?|not\s+now\s+for\s+this\s+one")
_STOP = re.compile(r"stop\s+testing|(?:that'?s|that\s+is)\s+enough\s+testing|end\s+the\s+test")
_SHOW = re.compile(_ASK + r"(?:what\s+did\s+we\s+test|show\s+(?:me\s+)?(?:the\s+)?test\s+results)\??")
_WANT = re.compile(r"i\s+(?:want|wish)\s+it\s+(?:to\s+)?(?P<w>.{3,300})|"
                   r"change\s+it\s+(?:so\s+(?:that\s+)?|to\s+)(?P<c>.{3,300})")


def parse(text: str) -> Optional[dict]:
    """The chat grammar. Only reacts to "it works" and friends while a test is
    in progress (the caller checks `active()`), so ordinary chat is not caught."""
    s = re.sub(r"\s+", " ", (text or "").strip().lower()).rstrip(".!")
    if _AGAIN.fullmatch(s):
        return {"act": "again"}
    if _START.fullmatch(s):
        return {"act": "start"}
    if _SHOW.fullmatch(s):
        return {"act": "show"}
    if not active():
        return None
    for rx, act in ((_NEXT, "next"), (_WORKS, "works"), (_BROKEN, "broken"),
                    (_CONFUSING, "confusing"), (_SKIP, "skipped"), (_STOP, "stop")):
        if rx.fullmatch(s):
            return {"act": act}
    m = _WANT.fullmatch(s)
    if m:
        return {"act": "want", "want": (m.group("w") or m.group("c") or "").strip()}
    return None


def active() -> bool:
    try:
        return bool(load()["current"])
    except Exception:                                   # noqa: BLE001
        return False


_NEXT_OFFER = " Say \"next feature\" for another, or \"stop testing\"."


def chat(act: str, want: str = "") -> str:
    if act in ("start", "again", "next"):
        if act == "next":
            finish()
        got = start(again=(act == "again"))
        if not got.get("feature"):
            return got["text"]
        return (got["text"] + "\n\nTry it now, then tell me: \"it works\", \"it doesn't work\" or "
                "\"it is confusing\". You can add \"I want it to ...\" for a change. "
                "I only write it down; I change nothing.")
    if act == "stop":
        finish()
        return "Okay, stopped testing. Your notes are kept."
    if act == "show":
        v = view()
        if not v["results"]:
            return "We have not tested anything yet. Say \"test a feature with me\"."
        lines = [f"Tested {v['tested']}, {v['left']} to go:"]
        for r in v["results"][:8]:
            lines.append(f"- {r['title']}: {r['verdict']}" + (f" ({len(r['wants'])} wanted change"
                         f"{'s' if len(r['wants']) != 1 else ''})" if r["wants"] else ""))
        return "\n".join(lines)
    if act == "want":
        got = add_want(want)
        return (f"Written down for \"{got['title']}\": {want}." if got["ok"] else got["error"])
    if act in VERDICTS:
        got = record(act)
        if not got["ok"]:
            return got["error"]
        say = {"works": "Good, marked as working.", "broken": "Marked as not working. "
               "Tell me what happened with \"I want it to ...\" if you like.",
               "confusing": "Marked as confusing. Tell me what would make it clear with \"I want it to ...\".",
               "skipped": "Skipped."}[act]
        return say + _NEXT_OFFER
    return "I did not understand that."


def handle_post(body) -> tuple:
    act = str((body or {}).get("act") or "")
    try:
        if act in ("start", "again"):
            return 200, dict(start(again=(act == "again")), view=view())
        if act in VERDICTS:
            got = record(act, str(body.get("want") or ""))
        elif act == "want":
            got = add_want(str(body.get("want") or ""))
        elif act == "stop":
            got = finish()
        else:
            return 400, {"ok": False, "error": 'need {"act": "start"|"works"|"broken"|"confusing"|"skipped"|"want"|"stop"}'}
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc)}
    return (200 if got.get("ok") else 404), dict(got, view=view())
