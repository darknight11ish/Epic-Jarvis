"""test_show_where.py - "show me where to click" (2026-12-13).

    python3 backend/test_show_where.py

Proves: the owner's words find the right control by the words they share, an
exact name wins, a pressable kind breaks a tie, and a password control, a
nameless one, a zero-size one or one off the screen is never outlined; the
outline is four numbers a few pixels round the control and the event carries no
word; the answer uses the owner's words and the program's name, never the
control's own label, and always says Atlas will not click; the pause rules
and the hard denylist refuse BEFORE the tree is read; a window with no names,
no match, no window and the switch OFF each get one honest line; the phone is
refused; the chat sentences reach it and an exact Atlas feature name does not;
the switch is ON by default, a registry row chat and Live can flip, and the
route flips it; and the module is ASCII, clicks nothing and its twin matches.
"""
from __future__ import annotations

import ast
import os
import sys
import tempfile
import traceback
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-showwhere-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_show_where.py", "jarvis_quick.py", "jarvis_settings_registry.py")

import jarvis_show_where as SW  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402
import jarvis_feature_guide as G  # noqa: E402

PASSED, FAILED = [], []

WINDOW = {"exe": r"C:\Windows\notepad.exe", "title": "notes.txt - Notepad", "cls": "Notepad",
          "host": "", "hwnd": 4242, "pid": 77, "locked": False,
          "capture_protected": False, "password_focused": False}


def ctl(name, kind="ButtonControl", rect=(100, 50, 160, 80), **kw):
    return {"name": name, "control_type": kind, "enabled": kw.get("enabled", True),
            "offscreen": kw.get("offscreen", False), "rect": rect,
            "password": kw.get("password", False)}


TREE = [
    ctl("File", "MenuItemControl", (0, 0, 30, 20)),
    ctl("Save as", "MenuItemControl", (40, 0, 90, 20)),
    ctl("Save", "ButtonControl", (100, 50, 160, 80)),
    ctl("Print preview", "ButtonControl", (200, 50, 280, 80)),
    ctl("Print", "ButtonControl", (300, 50, 340, 80)),
]


class Sent:
    def __init__(self, ok=True):
        self.events, self.ok = [], ok

    def __call__(self, kind, data):
        self.events.append((kind, data))
        return self.ok


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def reset():
    try:
        SW.file_path().unlink()
    except OSError:
        pass


def ask(what, tree=TREE, window=WINDOW, refusal=lambda snap: None, sent=None, on=True):
    sent = sent if sent is not None else Sent()
    out = SW.find(what, window=lambda: window, tree=lambda snap: list(tree),
                  refusal=refusal, publish=sent, on=on)
    return out, sent


def t_matching():
    got, n = SW.best("save", TREE)
    check("an exact name wins over a longer one", got and got["name"] == "Save" and n == 1, str(got))
    got, _ = SW.best("print", TREE)
    check("print finds Print, not Print preview", got and got["name"] == "Print", str(got))
    got, _ = SW.best("print preview", TREE)
    check("two words find the control with both", got and got["name"] == "Print preview", str(got))
    got, _ = SW.best("saving", TREE)
    check("a word's ending does not matter", got and got["name"] == "Save", str(got))
    got, _ = SW.best("export", TREE)
    check("no shared word is no match", got is None)
    got, _ = SW.best("the button", TREE)
    check("only filler words is no match", got is None)
    tie = [ctl("Send", "TextControl", (0, 0, 40, 20)), ctl("Send", "ButtonControl", (50, 0, 90, 20))]
    got, n = SW.best("send", tie)
    check("a pressable kind breaks a tie", got["control_type"] == "ButtonControl" and n == 1, str(got))
    two = [ctl("Reply"), ctl("Reply", rect=(0, 200, 60, 230))]
    got, n = SW.best("reply", two)
    check("two equal matches: the first, and the count", got["rect"] == (100, 50, 160, 80) and n == 2)


def t_never_outlined():
    bad = [ctl("Password", "EditControl", password=True), ctl("", "ButtonControl"),
           ctl("Hidden", offscreen=True), ctl("Tiny", rect=(5, 5, 6, 6)),
           ctl("Nowhere", rect=None)]
    for c in bad:
        check("never outlined: %r" % (c["name"] or "a nameless control"),
              SW.score(SW.words_of(c["name"] or "x"), c) == 0)


def t_outline_and_answer():
    reset()
    out, sent = ask("save")
    check("it outlines", out["ok"] and out["outlined"], str(out))
    kind, data = sent.events[0]
    check("one show_where event", kind == SW.EVENT_KIND and len(sent.events) == 1)
    check("the outline is a few pixels round the control",
          data == {"state": "show", "x": 96, "y": 46, "w": 68, "h": 38,
                   "seconds": SW.SHOW_SECONDS}, str(data))
    check("the event carries numbers and state only",
          all(isinstance(v, int) for k, v in data.items() if k != "state"))
    check("the answer names the kind, the owner's words and the program",
          out["words"].startswith('I outlined the button for "save" in notepad.'), out["words"])
    check("the answer says Atlas will not click", "won't click" in out["words"])
    labelled = [ctl("Re: Dr appointment results", "ListItemControl")]
    out, _ = ask("appointment", tree=labelled)
    check("the control's own label is never repeated",
          out["outlined"] and "Dr appointment results" not in out["words"], out["words"])
    out, _ = ask("save", tree=[ctl("Save", enabled=False)])
    check("a greyed-out control is said to be greyed out", "greyed out" in out["words"])
    out, _ = ask("reply", tree=[ctl("Reply"), ctl("Reply", rect=(0, 200, 60, 230))])
    check("two matches say so", "2 things match" in out["words"], out["words"])
    out, _ = ask("save", sent=Sent(ok=False))
    check("an outline that could not be drawn is not claimed",
          not out["outlined"] and "could not be drawn" in out["words"])


def t_refusals_before_reading():
    read = []

    def tree(snap):
        read.append(snap)
        return TREE
    out = SW.find("save", window=lambda: WINDOW, tree=tree, publish=Sent(), on=True,
                  refusal=lambda snap: "That's on your Never look at list, so I'm not looking.")
    check("a refused window is never read", not read and not out["outlined"])
    check("the refusal is the pause rule's own words", "Never look at" in out["words"])
    sent = Sent()
    out, _ = ask("save", tree=[], sent=sent)
    check("a window with no names says so", "does not tell Windows" in out["words"] and not sent.events)
    out, _ = ask("export")
    check("no match is one honest line", out["why"] == "not_found" and '"export"' in out["words"])
    out, _ = ask("save", window=None)
    check("no window is one honest line", out["words"] == SW.NO_WINDOW_WORDS)
    out, _ = ask("   ")
    check("no words asks for words", out["words"] == SW.EMPTY_WORDS)
    sent = Sent()
    out, _ = ask("save", on=False, sent=sent)
    check("OFF reads nothing and says how to turn it on",
          out["words"] == SW.OFF_WORDS and not sent.events)


def t_real_refusal_rules():
    try:
        import jarvis_screen
    except Exception:
        check("jarvis_screen is shipped beside it", False)
        return

    class Never:
        broken = False

        def has_program(self, exe):
            return exe == "secret.exe"

        def has_site(self, site):
            return False

        def holds_sites(self):
            return False

    check("an ordinary window may be read", SW._refusal_for(dict(WINDOW), Never()) is None)
    snap = dict(WINDOW, exe=r"C:\Apps\secret.exe")
    check("the Never look at list refuses", "Never look at" in (SW._refusal_for(snap, Never()) or ""))
    snap = dict(WINDOW, capture_protected=True)
    check("capture protection refuses", SW._refusal_for(snap, Never()) is not None)
    snap = dict(WINDOW, exe=r"C:\Program Files\KeePass\KeePass.exe", title="KeePass")
    check("the hard denylist refuses a password manager",
          SW._refusal_for(snap, Never()) is not None)
    snap = dict(WINDOW, exe=r"C:\Windows\System32\cmd.exe", title="Command Prompt")
    check("the hard denylist refuses a terminal", SW._refusal_for(snap, Never()) is not None)


def t_chat():
    cases = {
        "show me where to click to save": "save",
        "where do I click to print this page": "print this page",
        "highlight the print button": "print",
        "show me where the share button is": "share",
        "point me to the send button please": "send",
        "show me where to click": "",
    }
    for said, what in cases.items():
        i = Q._match(said, 0.0)
        check("chat: %r" % said, i is not None and i.name == "show_where"
              and i.f.get("what") == what, str(getattr(i, "f", None)))
    i = Q._match("hide the outline", 0.0)
    check("chat: hide the outline", i is not None and i.name == "show_where_clear")
    for said in ("show me where my passport is", "highlight this paragraph",
                 "show me where to click turned on",
                 "show me where the talk button is"):
        i = Q._match(said, 0.0)
        check("not claimed: %r" % said, i is None or not i.name.startswith("show_where"),
              getattr(i, "name", None))
    check("both are read-only intents",
          {"show_where", "show_where_clear"} <= set(Q.READ_ONLY_INTENTS))
    r = Q._run_show_where(Q.Intent("show_where", {"what": "save"}), peer=("10.0.0.9", 5), local=None)
    try:
        import jarvis_owner_check as OC
        remote = not OC.from_this_pc(("10.0.0.9", 5), None)
    except Exception:
        remote = False
    if remote:
        check("the phone is refused", r.reply == SW.PHONE_WORDS, r.reply)


def t_switch():
    reset()
    check("ON by default", SW.enabled() is True)
    b = R.bool_by_key("show_where_enabled") if hasattr(R, "bool_by_key") else next(
        x for x in R.BOOL_SETTINGS if x.key == "show_where_enabled")
    check("a registry row", b is not None and b.section == "show-where")
    i = Q._match("turn off show me where to click", 0.0)
    check("chat finds the switch", i is not None and i.f.get("key") == "show_where_enabled", str(i))
    out = b.set(False)
    check("the setter turns it off", out.ok and SW.enabled() is False, str(out))
    check("the feature guide reads it", G.STATE_READERS["show_where_enabled"]() is False)
    check("no card either way", "show_where_enabled" in G.CARD_FREE_SWITCHES)
    check("Q knows it changes by asking", "show_where_enabled" in Q.CHANGE_BY_ASKING)
    code, out = SW.handle_post(SW.PATH, {"enabled": True})
    check("the route turns it on", code == 200 and out["enabled"] is True)
    code, _ = SW.handle_post(SW.PATH, {"enabled": "yes"})
    check("the route refuses a non-bool", code == 400)
    code, out = SW.handle_get(SW.PATH)
    check("the route reads it", code == 200 and out["enabled"] is True)
    SW.file_path().write_text("{broken", encoding="utf-8")
    check("a damaged file reads as ON", SW.enabled() is True)
    sec = [s for s in R.SECTIONS if s.id == "show-where"]
    check("its Settings section is the PC's", sec and sec[0].app == "desktop")
    reset()


def t_pointing():
    reset()
    marks = [{"what": "save", "note": "press\nthis first", "shape": "circle"},
             {"what": "print", "shape": "star"}, {"what": "nothing like it"}]
    w = dict(window=lambda: dict(WINDOW), tree=lambda s: list(TREE), refusal=lambda s: None)
    sent = Sent()
    out = SW.point(marks, publish=sent, on=None, **w)
    check("pointing is off until switched on", out["why"] == "off" and not sent.events, str(out))
    SW.set_point_enabled(True)
    out = SW.point(marks, publish=sent, clock=lambda: 100.0, **w)
    check("two found, one reported missing", out["marked"] == 2 and out["missing"] == ["nothing like it"],
          str(out))
    kind, data = sent.events[0]
    check("the event has an id, a count and seconds, never a word",
          kind == SW.NOTES_EVENT and set(data) == {"state", "id", "count", "seconds"}, str(data))
    view = SW.notes_view(clock=lambda: 101.0)
    first = view["marks"][0]
    check("the notes are numbered, one line, and carry no screen words",
          first["n"] == 1 and first["note"] == "press this first" and first["shape"] == "circle"
          and "what" not in first and "name" not in first, str(view))
    check("an unknown shape is a box", view["marks"][1]["shape"] == "box")
    check("they expire", SW.notes_view(clock=lambda: 100.0 + SW.NOTES_SECONDS)["marks"] == [])
    check("at most four marks",
          len(SW.clean_marks([{"what": "save"}] * 9)) == SW.MAX_MARKS)
    SW.point(marks, publish=sent, **w)
    SW.set_point_enabled(False, publish=sent)
    check("switching it off takes the marks away",
          SW.notes_view()["marks"] == [] and sent.events[-1][1] == {"state": "clear"})
    check("the other switch is untouched", SW.enabled() is True)
    code, out = SW.handle_post(SW.PATH, {"point": True})
    check("the route turns pointing on", code == 200 and out["point"] is True)
    check("the route refuses both at once",
          SW.handle_post(SW.PATH, {"point": True, "enabled": True})[0] == 400)
    check("the route reads the notes", SW.handle_get(SW.NOTES_PATH)[0] == 200)
    reset()


def t_targets():
    reset()
    class Step:
        def __init__(self, c, a="click"): self.control, self.action = c, a
    class Plan:
        window = "notes.txt - Notepad"
        steps = [Step("Save"), Step("no such thing"), Step("Print")]
    w = dict(window=lambda: dict(WINDOW), tree=lambda s: list(TREE), refusal=lambda s: None)
    sent = Sent()
    check("targets are off until switched on", SW.mark_targets(Plan(), publish=sent, **w) == 0)
    SW.set_targets_enabled(True)
    check("two targets marked", SW.mark_targets(Plan(), publish=sent, **w) == 2)
    marks = SW.notes_view()["marks"]
    check("numbered like the card's steps", [m["n"] for m in marks] == [1, 3], str(marks))
    other = Plan()
    other.window = "Some other window"
    check("a different window marks nothing", SW.mark_targets(other, publish=sent, **w) == 0)
    other.window = "Notepad"
    check("part of a title is not the window", SW.mark_targets(other, publish=sent, **w) == 0)
    twice = Plan()
    twice.steps = [Step("Save"), Step("Save", "type")]
    check("two steps on one button share a mark",
          SW.mark_targets(twice, publish=sent, **w) == 1)
    note = SW.notes_view()["marks"][0]["note"]
    check("the shared mark names both steps", note == "click, then 2: type", note)
    save = next(c for c in TREE if c["name"] == "Save")
    doubled = dict(w, tree=lambda s: list(TREE) + [dict(save)])
    only_save = Plan()
    only_save.steps = [Step("Save")]
    check("two buttons with one name are not marked",
          SW.mark_targets(only_save, publish=sent, **doubled) == 0)
    code, out = SW.handle_post(SW.PATH, {"targets": False}, )
    check("the route turns it off and takes marks away",
          code == 200 and out["targets"] is False and SW.notes_view()["marks"] == [])
    reset()


def t_module():
    src = (HERE / "jarvis_show_where.py").read_text(encoding="utf-8")
    check("it is ASCII only", all(ord(c) < 128 for c in src))
    # Read as `ast` nodes, never as text: a docstring that names a click is
    # not a click (tools/check_no_source_pins.py).
    tree = ast.parse(src)
    imported = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            imported |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            imported.add(n.module.split(".")[0])
    called = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            f = n.func
            called.add(f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", ""))
    named = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {
        n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    check("it calls no model", not ({"ollama", "jarvis_llm"} & imported), sorted(imported))
    check("it clicks nothing", not ({"deliver", "Click", "SendInput", "mouse_event",
                                     "SetCursorPos", "Invoke", "_default_act"} & (called | named)))
    twin = HERE.parent / "jarvis-backend" / "jarvis_show_where.py"
    check("its twin is byte-identical", twin.read_bytes() == (HERE / "jarvis_show_where.py").read_bytes())


def main() -> int:
    for t in (t_matching, t_never_outlined, t_outline_and_answer, t_refusals_before_reading,
              t_real_refusal_rules, t_chat, t_switch, t_pointing, t_targets, t_module):
        try:
            t()
        except Exception:
            FAILED.append(t.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
