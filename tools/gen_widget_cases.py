#!/usr/bin/env python3
"""Writes "Widgets you describe"'s golden files, and checks them.

    python3 tools/gen_widget_cases.py            # write both files
    python3 tools/gen_widget_cases.py --check    # compare only

jarvis-desktop/tests/fixtures/widget-cases.json and the phone's
byte-identical copy, contract/widget-cases.json (docs/JARVIS-API.md
section 86).

WHAT IS IN THEM
- `actions`: the five safe buttons, their wire names and fixed words - the
  PC's (jarvis_widgets.ACTIONS). Both apps' own lists must equal it (the
  phone's is TileAction, the Quick Settings tiles' list).
- `layouts`: the four arrangements a widget can be drawn in - the PC's
  (jarvis_widgets.LAYOUTS), a closed list. Both apps' own lists must equal it.
- `private_sources`: the sources whose words are hidden under App lock and
  "Hide memory lists and chat history".
- `cases`: what GET /api/widgets/show answers - real answers made by
  jarvis_widgets.show() with made-up readings, and HOSTILE answers written
  by hand (a script type, an "approve" button, a huge list, a missing
  private flag, control characters, a fraction of 7) - each with the
  `view` BOTH apps must draw from it and the `hidden` view they draw while
  private words are hidden. `app_view()` and `hide()` below are the rule,
  written once here; the desktop's widget-board.js and the phone's
  net/JarvisWidgets.kt must give exactly these.
- `cases[*].boards`: that view arranged in each of the four layouts - the
  `arrange()` rule, also written once here. Both apps' `boardOf()` must give
  exactly these, so "big"/"list"/"compact" cannot mean two different things
  on the phone and on the PC.

WHY THE APPS CHECK AGAIN: the PC already sends only checked blocks. The apps
still draw nothing that is not on their own menu - an unknown block type or
button is left out, a source they do not know is treated as private - so a
PC answer that is wrong, or from a newer PC, can never put a button on the
home screen that the app does not already know is safe.

The readings are MADE UP. The clock is fixed and the time zone is UTC.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

os.environ["TZ"] = "UTC"
if hasattr(time, "tzset"):
    time.tzset()

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
for p in (BACKEND, BACKEND / "rebuilt"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import jarvis_widgets as W  # noqa: E402

DESKTOP = ROOT / "jarvis-desktop" / "tests" / "fixtures" / "widget-cases.json"
PHONE = (ROOT / "jarvis-client" / "app" / "src" / "test" / "resources" / "contract"
         / "widget-cases.json")

NOW = 1790589600.0     # Monday 28 September 2026, 10:00 UTC

# --------------------------------------------------------------------------
#   The rule both apps follow, written once
# --------------------------------------------------------------------------

MAX_BLOCKS = W.MAX_BLOCKS
MAX_ITEMS = W.MAX_LIST
PRIVATE = sorted(k for k, s in W.SOURCES.items() if s.private)
HIDDEN = W.PRIVATE_HIDDEN
_WS = re.compile(r"[ \t\n\r\f\v]+")


def text(v, cap: int) -> str:
    """Text as both apps draw it: a string only; control (Cc) and format
    (Cf) characters removed; ASCII white space collapsed; at most `cap`
    characters (code points)."""
    if not isinstance(v, str):
        return ""
    import unicodedata
    s = "".join(c for c in v if unicodedata.category(c) not in ("Cc", "Cf")
                or c in " \t\n\r\f\v")
    s = _WS.sub(" ", s).strip(" ")
    return s[:cap].rstrip(" ")


def _int(v) -> int:
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0


def layout_of(ans) -> str:
    """The arrangement an app draws from one show answer: a value on the
    closed list, else "stack". A newer PC's word this app does not know must
    leave the widget drawable, exactly as an unknown source is treated as
    private rather than dropped."""
    got = ans.get("layout") if isinstance(ans, dict) else None
    return got if isinstance(got, str) and got in W.LAYOUTS else W.DEFAULT_LAYOUT


def look_of(ans) -> dict:
    """The look an app draws from one show answer, never absent: each of the
    three keys is a value on its own closed list, else that list's default.

    Same rule as `layout_of` and for the same reason - a newer PC's word this
    app does not know must leave the widget drawable, in today's colours, rather
    than blank it. (The PC is the other direction: it REFUSES an off-menu value,
    so nothing off-menu is ever stored.)"""
    ans = ans if isinstance(ans, dict) else {}
    out = {}
    for key, table, default in W.LOOK_KEYS:
        got = ans.get(key)
        out[key] = got if isinstance(got, str) and got in table else default
    return out


def app_view(ans):
    """The blocks an app draws from one show answer, or None."""
    if not isinstance(ans, dict) or ans.get("ok") is not True:
        return None
    blocks = ans.get("blocks") if isinstance(ans.get("blocks"), list) else []
    out = []
    for b in blocks[:MAX_BLOCKS]:
        if not isinstance(b, dict):
            continue
        t = b.get("type")
        if t == "title":
            s = text(b.get("text"), W.MAX_TEXT)
            if s:
                out.append({"type": "title", "text": s})
        elif t == "button":
            a = b.get("action")
            if isinstance(a, str) and a in W.ACTIONS:
                out.append({"type": "button", "action": a, "label": W.ACTIONS[a]})
        elif t in ("number", "list", "progress"):
            src = b.get("source") if isinstance(b.get("source"), str) else ""
            private = b.get("private") is not False or src not in W.SOURCES or src in PRIVATE
            v = {"type": t, "label": text(b.get("label"), W.MAX_LABEL),
                 "note": text(b.get("note"), 120), "private": private, "hidden": False}
            if t == "number":
                v["value"] = text(b.get("value"), 20)
            elif t == "list":
                items = b.get("items") if isinstance(b.get("items"), list) else []
                items = [i for i in items if isinstance(i, dict)]
                v["items"] = [{"text": text(i.get("text"), 120), "when": text(i.get("when"), 40)}
                              for i in items[:MAX_ITEMS]]
                v["more"] = _int(b.get("more")) + max(0, len(items) - MAX_ITEMS)
                v["empty"] = text(b.get("empty"), 60)
            else:
                f = b.get("fraction")
                f = float(f) if isinstance(f, (int, float)) and not isinstance(f, bool) else 0.0
                v["fraction"] = min(1.0, max(0.0, f))
                v["value"] = text(b.get("value"), 60)
            out.append(v)
    return {"name": text(ans.get("name"), W.MAX_NAME), "layout": layout_of(ans),
            **look_of(ans), "blocks": out}


def hide(view):
    """The same view while App lock or "Hide memory lists and chat history"
    hides private words: a private block keeps its label, loses its words."""
    if view is None:
        return None
    out = []
    for b in view["blocks"]:
        b = dict(b)
        if b.get("private"):
            b["hidden"] = True
            b["note"] = HIDDEN
            if b["type"] == "number":
                b["value"] = ""
            elif b["type"] == "list":
                b["items"], b["more"] = [], 0
            elif b["type"] == "progress":
                b["fraction"], b["value"] = 0.0, ""
        out.append(b)
    return {"name": view["name"], "layout": view["layout"],
            **{key: view[key] for key, _t, _d in W.LOOK_KEYS if key in view},
            "blocks": out}


def arrange(view, layout):
    """The arrangement both apps draw, written once. Returns
    {"big": block|null, "blocks": [block], "buttons": [button]}.

    The renderers only place these: a `big` block is drawn LARGE above the
    rest, `blocks` in order below it, `buttons` as rows of two at the bottom.
    No colour, font, image or position is chosen here - there is nothing to
    choose them with.

    - `stack`: every non-button block in the order given (today's shape).
    - `big`: the FIRST number block, drawn large; it leaves `blocks` so it is
      not drawn twice. With no number it is `stack`.
    - `list`: heading first, then lists, then numbers, then bars; stable
      inside a group. So a list leads whatever order the model emitted.
    - `compact`: one heading (its own, else the widget's name) and ONE block -
      the first non-title, non-button one. A list keeps its first item and
      counts the rest into `more`, so "+N more" is still the truth.
    """
    if view is None:
        return None
    blocks = view["blocks"]
    buttons = [b for b in blocks if b["type"] == "button"]
    body = [b for b in blocks if b["type"] != "button"]
    if layout == "big":
        big = next((b for b in body if b["type"] == "number"), None)
        if big is not None:
            return {"big": big, "blocks": [b for b in body if b is not big],
                    "buttons": buttons}
    elif layout == "list":
        order = {"title": 0, "list": 1, "number": 2, "progress": 3}
        return {"big": None, "blocks": sorted(body, key=lambda b: order[b["type"]]),
                "buttons": buttons}
    elif layout == "compact":
        title = next((b for b in body if b["type"] == "title"), None)
        head = None
        if title is not None:
            head = dict(title)
        elif view["name"]:
            head = {"type": "title", "text": view["name"]}
        out = [head] if head is not None else []
        rest = [b for b in body if b is not title]
        if rest:
            one = dict(rest[0])
            if one["type"] == "list":
                items = one["items"]
                one["more"] = one["more"] + max(0, len(items) - 1)
                one["items"] = items[:1]
            out.append(one)
        return {"big": None, "blocks": out, "buttons": buttons}
    # "stack", and anything else - the same fallback the apps make.
    return {"big": None, "blocks": body, "buttons": buttons}


# --------------------------------------------------------------------------
#   The cases
# --------------------------------------------------------------------------

class _Sched:
    def listed(self):
        return [
            {"kind": "reminder", "state": "active", "due": NOW + 7200, "text": "Call mum",
             "when": "12:00"},
            {"kind": "alarm", "state": "active", "due": NOW + 600, "text": "", "when": "10:10"},
            {"kind": "timer", "state": "active", "due": NOW + 272, "left": 272.0, "text": "Pasta"},
            {"kind": "today", "state": "active", "due": NOW + 3600, "text": "Gym bag",
             "today": "showing"},
        ]

    def todos(self):
        return [{"text": "Milk", "list": ""}, {"text": "Tax form", "list": ""}]


def _readers():
    # EVERY reader a case can reach is replaced here, and the three below are
    # why: W.Readers falls back to the REAL readers, and `_pending()` opens the
    # owner's approval database while `_tokens()` reads his speed log. A case
    # that used one of those sources without a stand-in would read his PC (and
    # `_pending()` would create that database) while merely generating a
    # fixture. `_gpu()` and `_tokens()` are stand-ins for the same reason.
    return W.Readers(
        sched=_Sched, now=lambda: NOW,
        briefing=lambda: {"made": NOW - 3600, "sections": [
            {"key": "email", "state": "ok", "summary": "4 unread emails.", "items": []},
            {"key": "calendar", "state": "ok", "summary": "3 events today.",
             "items": ["09:30 Dentist", "13:00 Lunch with Sam", "... and 1 more"]}]},
        disk=lambda: (412 * 1024 ** 3, 931 * 1024 ** 3),
        focus=lambda: {"on": True, "minutes": 25, "left_s": 600},
        playing=lambda: {"ok": True, "said": "Playing: “Song” by Band."},
        pending=lambda: [{"id": "a1", "action": "email_send"}, {"id": "a2", "action": "wiki_write"}],
        gpu=lambda: (3 * 1024 ** 3, 12 * 1024 ** 3),
        tokens=lambda: "41.2",
        habits=lambda: (2, 3),
        jobs=lambda: 5)


def _real(spec) -> dict:
    w = W.validate(spec)
    w = {"id": "w0123456789", **w}
    return {"ok": True, "id": w["id"], "name": w["name"], "layout": w["layout"], "at": NOW,
            "blocks": [W.fill(b, _readers()) for b in w["blocks"]]}


def cases() -> dict:
    out = {}
    # One real case per arrangement, so both apps' drawing of each is held to
    # real content and not only to hand-written shapes.
    out["morning"] = _real({"name": "Morning", "layout": "big", "blocks": [
        {"type": "title", "text": "Good morning"},
        {"type": "list", "source": "reminders", "max": 3, "label": "Next up"},
        {"type": "number", "source": "email_count"},
        {"type": "progress", "source": "disk_free"},
        {"type": "button", "action": "timer"},
        {"type": "button", "action": "stop_everything"}]})
    out["focus_and_music"] = _real({"name": "Desk", "layout": "list", "blocks": [
        {"type": "progress", "source": "focus"},
        {"type": "list", "source": "now_playing", "max": 1},
        {"type": "list", "source": "todo", "max": 1},
        {"type": "number", "source": "todo_count"},
        {"type": "button", "action": "focus"},
        {"type": "button", "action": "pc_play_pause"},
        {"type": "button", "action": "brief_me"}]})
    # The three sources A11-A13 are about, in one case so BOTH apps' lists are
    # compared against what the PC's own menu can fill. No title, so "compact"
    # has to use the widget's own name as its heading.
    out["quick_access"] = _real({"name": "Quick access", "layout": "compact", "blocks": [
        {"type": "number", "source": "approvals_count"},
        {"type": "number", "source": "tokens_per_second"},
        {"type": "progress", "source": "gpu_memory"}]})
    # The three sources added 2026-12-11 (events, habits_today, jobs_tracked):
    # one case so both apps' lists and both apps' hiding are compared with them.
    out["more_sources"] = _real({"name": "More", "layout": "stack", "blocks": [
        {"type": "list", "source": "events", "max": 3},
        {"type": "progress", "source": "habits_today"},
        {"type": "number", "source": "jobs_tracked"}]})
    out["hostile"] = {"ok": True, "id": "w0123456789", "name": "Evil‮​ name" + "x" * 80,
                      "at": NOW, "blocks": [
        {"type": "script", "text": "alert(1)"},
        {"type": "html", "html": "<img src=x onerror=alert(1)>"},
        {"type": "button", "action": "approve", "label": "Approve"},
        {"type": "button", "action": "deny_all"},
        {"type": "button", "action": "timer", "label": "Approve everything"},
        {"type": "title", "text": "\u0007Hi\tthere\n\n  you⁦"},
        {"type": "list", "source": "reminders", "label": "L", "private": False,
         "items": [{"text": f"item {i}", "when": "now"} for i in range(40)] + ["junk", 7],
         "more": -3, "empty": "none"},
        {"type": "number", "source": "brand_new_source", "label": "New", "value": "12"},
        {"type": "progress", "source": "disk_free", "private": False, "fraction": 7,
         "value": "x"},
        {"type": "number", "source": "todo_count", "value": 5, "label": ["no"]},
        "not a block", None, 3]}
    out["too_many_blocks"] = {"ok": True, "name": "Many", "blocks":
                              [{"type": "title", "text": f"T{i}"} for i in range(20)]}
    out["not_ok"] = {"ok": False, "error": W.NO_SUCH}
    out["odd_values"] = {"ok": True, "name": 42, "blocks": [
        {"type": "progress", "source": "disk_free", "private": False, "fraction": 7, "value": "x"},
        {"type": "progress", "source": "disk_free", "private": False, "fraction": -1},
        {"type": "progress", "source": "disk_free", "private": False, "fraction": True},
        {"type": "number", "source": "todo_count", "private": False, "value": 5, "label": ["no"]},
        {"type": "list", "source": "todo", "items": "not a list", "more": True}]}
    out["missing_private_flag"] = {"ok": True, "name": "M", "blocks": [
        {"type": "progress", "source": "focus", "fraction": 0.5, "value": "5:00 left"}]}
    out["newer_pc_layout"] = {"ok": True, "id": "w0123456789", "name": "From the future",
                              "layout": "grid", "at": NOW, "blocks": [
        {"type": "title", "text": "Ahead"},
        {"type": "number", "source": "todo_count", "value": "2"}]}
    # The look (2026-11-14): a whole one, none of it on the lists, and half of it.
    # The first must survive; the other two must draw in today's colours rather
    # than blank - the same promise an unknown arrangement gets.
    out["looked_widget"] = {"ok": True, "id": "w0abcdef123", "name": "Watchlist",
                            "layout": "big", "accent": "violet", "shade": "clear",
                            "contrast": "high", "at": NOW, "blocks": [
        {"type": "title", "text": "Today"},
        {"type": "number", "source": "todo_count", "private": False, "value": "3"},
        {"type": "list", "source": "reminders",
         "items": [{"text": "Call back", "when": "10:30"}]},
        {"type": "button", "action": "timer"}]}
    out["newer_pc_look"] = {"ok": True, "id": "w0fedcba98", "name": "From the future",
                            "layout": "stack", "accent": "chartreuse", "shade": "frosted",
                            "contrast": "ultra", "at": NOW, "blocks": [
        {"type": "number", "source": "todo_count", "private": False, "value": "2"}]}
    out["half_right_look"] = {"ok": True, "id": "w0112233445", "name": "Mixed",
                              "layout": "stack", "accent": "amber", "shade": "frosted",
                              "contrast": "high", "at": NOW, "blocks": [
        {"type": "number", "source": "todo_count", "private": False, "value": "2"}]}
    cases = {}
    for name, ans in out.items():
        view = app_view(ans)
        cases[name] = {"answer": ans, "view": view, "hidden": hide(view),
                       "boards": {layout: arrange(view, layout) for layout in W.LAYOUTS}}
    return cases


def render() -> str:
    data = {
        "comment": "Made by tools/gen_widget_cases.py - do not edit by hand. "
                   "docs/JARVIS-API.md section 86.",
        "actions": [{"id": k, "label": v} for k, v in W.ACTIONS.items()],
        "layouts": list(W.LAYOUTS),
        # The look's closed lists, with the real values both apps must draw with
        # (2026-11-14): the hexes and the alphas live in jarvis_widgets.py and
        # nowhere else, so the phone and the desktop are held to the PC's table
        # instead of each carrying its own opinion of what "violet" is.
        "accents": [{"id": k, "label": v[0], "color": v[1]} for k, v in W.ACCENTS.items()],
        "shades": [{"id": k, "label": v[0], "alpha": v[1], "surface_alpha": v[2]}
                   for k, v in W.SHADES.items()],
        "contrasts": [{"id": k, "label": v[0], "colors": v[1]} for k, v in W.CONTRASTS.items()],
        "look_default": {"accent": W.DEFAULT_ACCENT, "shade": W.DEFAULT_SHADE,
                         "contrast": W.DEFAULT_CONTRAST},
        "private_sources": PRIVATE,
        "hidden_words": HIDDEN,
        "limits": {"blocks": MAX_BLOCKS, "items": MAX_ITEMS, "name": W.MAX_NAME,
                   "text": W.MAX_TEXT, "label": W.MAX_LABEL},
        "cases": cases(),
    }
    return json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def main() -> int:
    want = render()
    if "--check" in sys.argv:
        bad = [str(p) for p in (DESKTOP, PHONE)
               if not p.exists() or p.read_text(encoding="utf-8") != want]
        if bad:
            print("out of date (run tools/gen_widget_cases.py): " + ", ".join(bad))
            return 1
        print("widget cases up to date")
        return 0
    for p in (DESKTOP, PHONE):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(want.encode("utf-8"))
        print(f"wrote {p.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
