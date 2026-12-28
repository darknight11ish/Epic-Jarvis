"""jarvis_changelog.py - the dated change log both apps show under "What's new".

TWO KINDS OF ENTRY, one list:

  * "atlas"  - what changed in Atlas itself, from the shipped record
               (jarvis_recent_changes.ENTRIES).
  * "yours"  - what the owner added from outside: skills, and plug-in (MCP)
               servers listed in the settings file.

HOW "yours" IS KNOWN. Nothing here hooks the installers. Each time the log is
read, what is installed NOW is compared with what was there LAST TIME, and the
difference is written to one small file beside the settings. So a skill that
was installed before this existed shows up with its real install date; a
removal is dated the day it was NOTICED (and says so); and something added and
removed again between two reads is never seen.

A source that cannot be read is skipped, never read as "everything was
removed". Read-only towards skills and settings; no network, no card.

A skill's description is text from outside. It is shown in the apps (as the
Skills screen already shows it) and is never put into the facts handed to the
model: see `lines_for_model`.
"""
from __future__ import annotations

import datetime
import json
import os
import threading
import time
from pathlib import Path

#: The most entries "yours" keeps; the oldest go first.
MAX_EVENTS = 300
DETAIL_CHARS = 420

_LOCK = threading.Lock()

_FROM = {"third_party": "from an outside source",
         "local": "from a folder or file on this PC",
         "self": "written by Atlas, with your yes"}


def ledger_path() -> Path:
    named = str(os.environ.get("JARVIS_CHANGELOG_LEDGER") or "").strip()
    if named:
        return Path(named)
    try:
        import jarvis_framework
        return Path(jarvis_framework.CONFIG_DIR) / "changelog-yours.json"
    except Exception:                                   # noqa: BLE001
        return Path.home() / ".openjarvis" / "changelog-yours.json"


def _day(at: float) -> str:
    return datetime.date.fromtimestamp(at).isoformat()


def _skills_now():
    """{key: row} of installed and turned-off skills, or None if unreadable."""
    try:
        import jarvis_skills as SK
        index = Path(SK.INDEX)
        rows = json.loads(index.read_text("utf-8")) if index.exists() else {}
        off = {}
        try:
            import jarvis_skill_menu as MENU
            off = MENU._read_off()
            off_names = [p.name for p in MENU._off_dirs()]
        except ImportError:
            off_names = []
        out = {}
        for name, row in rows.items():
            out[f"skill:{name}"] = {
                "name": str(name), "what": "skill",
                "from": str(row.get("trust") or "third_party"),
                "at": float(row.get("installed") or 0),
                "about": str(row.get("description") or "")}
        for name in off_names:
            row = off.get(name) if isinstance(off.get(name), dict) else {}
            out.setdefault(f"skill:{name}", {
                "name": str(name), "what": "skill",
                "from": str(row.get("trust") or "third_party"),
                "at": 0.0, "about": "", "off": True})
        return out
    except Exception:                                   # noqa: BLE001
        return None


def _plugins_now():
    """{key: row} of the plug-in servers in the settings, or None."""
    try:
        import jarvis_mcp as MCP
        try:
            import jarvis_framework
        except ImportError:
            jarvis_framework = None
        if jarvis_framework is not None:
            # jarvis_mcp reads an unreadable file as "no servers"; ask first.
            jarvis_framework.load_framework()
        servers, problem = MCP.servers_now()
        if problem:
            return None
        return {f"plugin:{name}": {"name": str(name), "what": "plug-in",
                                   "from": "third_party", "at": 0.0, "about": ""}
                for name in servers}
    except Exception:                                   # noqa: BLE001
        return None


def _load() -> dict:
    """The ledger. A missing file is an empty one; a damaged one raises."""
    path = ledger_path()
    if not path.exists():
        return {"present": {}, "events": []}
    data = json.loads(path.read_text("utf-8"))
    return {"present": dict(data.get("present") or {}),
            "events": list(data.get("events") or [])}


def _save(data: dict) -> None:
    path = ledger_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), "utf-8")
    os.replace(tmp, path)


def _event(row: dict, did: str, at: float) -> dict:
    return {"date": _day(at), "at": at, "did": did, "what": row["what"],
            "name": row["name"], "from": row.get("from", "third_party"),
            "about": row.get("about", "")[:DETAIL_CHARS]}


def yours(now: float | None = None) -> list:
    """The owner's additions and removals, newest first. [] if it cannot say."""
    now = time.time() if now is None else now
    with _LOCK:
        try:
            data = _load()
        except Exception:                               # noqa: BLE001
            return []               # damaged: keep the file, show nothing
        present, events = data["present"], data["events"]
        changed = False
        for prefix, current in (("skill:", _skills_now()),
                                ("plugin:", _plugins_now())):
            if current is None:
                continue
            for key, row in current.items():
                old = present.get(key)
                at = row["at"] or now
                if old is None:
                    events.append(_event(row, "added", at))
                elif row["at"] and row["at"] > float(old.get("at") or 0) + 1 \
                        and old.get("at"):
                    events.append(_event(row, "updated", at))
                else:
                    continue
                present[key] = dict(row, at=at)
                changed = True
            for key in [k for k in present if k.startswith(prefix)]:
                if key not in current:
                    events.append(_event(present.pop(key), "removed", now))
                    changed = True
        events.sort(key=lambda e: float(e.get("at") or 0), reverse=True)
        del events[MAX_EVENTS:]
        if changed:
            try:
                _save(data)
            except OSError:
                pass                # still shown; written next time
        return list(events)


def title_of(e: dict) -> str:
    return f"{str(e.get('did', 'added')).capitalize()} the {e['what']} \"{e['name']}\""


def _detail_of(e: dict) -> str:
    parts = []
    if e.get("did") == "removed":
        parts.append("Atlas noticed it was gone on this date.")
    else:
        parts.append(f"Came {_FROM.get(e.get('from'), _FROM['third_party'])}.")
    if e.get("about"):
        parts.append(f"Its own description: {e['about']}")
    return " ".join(parts)[:DETAIL_CHARS + 120]


def atlas() -> list:
    try:
        import jarvis_recent_changes as RC
        return [tuple(e) for e in RC.ENTRIES]
    except Exception:                                   # noqa: BLE001
        return []


def fix_titles() -> frozenset:
    """The changes the record marks as bug fixes. Empty on an older record."""
    try:
        import jarvis_recent_changes as RC
        return frozenset(getattr(RC, "FIXES", ()))
    except Exception:                                   # noqa: BLE001
        return frozenset()


def days(now: float | None = None) -> list:
    """[{"date", "items": [{"kind", "title", "detail"}]}], newest day first.
    Entries with no date on record come last, under ""."""
    by_day: dict = {}
    for e in yours(now):
        by_day.setdefault(e["date"], []).append(
            {"kind": "yours", "title": title_of(e), "detail": _detail_of(e)})
    fixed = fix_titles()
    for date, title, detail in atlas():
        by_day.setdefault(date, []).append(
            {"kind": "atlas", "title": title, "detail": detail, "fix": title in fixed})
    return [{"date": d, "items": by_day[d]} for d in sorted(by_day, reverse=True)]


def lines_for_model(limit: int = 8) -> list:
    """What the owner added, without any outside text: name, kind and date."""
    return [f"{title_of(e)} on {e['date']} ({_FROM.get(e.get('from'), _FROM['third_party'])})."
            for e in yours()[:limit]]
