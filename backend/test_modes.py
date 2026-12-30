"""test_modes.py - "study mode": one sentence, several settings, a preview, one undo.

    python3 -B test_modes.py

Proves, with a throw-away settings folder and no model:
  * the guardrail - a mode can hold ONLY the six wording and look keys, and
    anything else (a tool switch, an approval, a key) is dropped, not kept;
  * a name alone PREVIEWS and changes nothing; only "start ... mode" applies;
  * apply sets each value through the real setter and remembers what it was,
    and "undo that mode" puts every one back (also across two modes in a row);
  * names that belong to other features (focus, dark, power) are left alone;
  * the owner's own modes: save, list, forget, limits;
  * the layout part goes through the layout queue and says what the desktop said;
  * the quick matcher takes these sentences and keeps the old meanings.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_modes.py")
tmp = tempfile.mkdtemp(prefix="modes-")
os.environ["OPENJARVIS_CONFIG_DIR"] = tmp

import jarvis_answer_style as A  # noqa: E402
import jarvis_manner as M  # noqa: E402
import jarvis_modes as X  # noqa: E402

PASSED, FAILS = [], []


def check(label, ok):
    print(("ok    " if ok else "      FAIL ") + label)
    (PASSED if ok else FAILS).append(label)


def reset():
    for f in Path(tmp).glob("*"):
        if f.is_file():
            f.unlink()


LAYOUTS = []
TARGETS = []


def _layout(text, *, made=None, targets=None):
    LAYOUTS.append(text)
    if made is not None:
        made.append(f"uc-{len(LAYOUTS)}")
    if targets is not None:
        TARGETS.append(list(targets))
    return ("Done - I've switched to the Simple layout on your desktop."
            if text.startswith("switch") else "Done - put it back.")


X._layout_handle = _layout

# --- 1. the guardrail --------------------------------------------------------
check("a mode can hold exactly these eleven keys (a new one is an owner decision)",
      X.KEYS == ("style", "words", "brevity", "formality", "humor", "layout",
                 "colour", "face", "preset", "tools_off", "security"))
dirty = {"style": "bullets", "web_search": True, "approvals": "never", "api_key": "x",
         "asks_first": "off", "brevity": "enormous", "humor": 9, "layout": "simple", "words": "simple"}
check("anything a mode may not hold, or a bad value, is dropped",
      X.clean(dirty) == {"style": "bullets", "layout": "simple", "words": "simple"})
check("no built-in mode holds anything a mode may not hold",
      all(set(m["values"]) <= set(X.KEYS) and X.clean(m["values"]) == m["values"]
          for m in X.BUILTIN.values()))
words = set(sum(([k.lower() for k in m["values"]] for m in X.BUILTIN.values()), []))
check("no key could loosen anything: none names a tool, approval, key, memory or limit",
      not any(w in ("tool", "approval", "approvals", "key", "memory", "spending", "search", "tier")
              for w in words))
reset()
Path(tmp, "modes.json").write_text(json.dumps({"custom": {"sneaky": {
    "web_search": True, "asks_first": "off", "style": "prose"}}}), encoding="utf-8")
check("a hand-edited file cannot smuggle a setting in",
      X.all_modes()["sneaky"]["values"] == {"style": "prose"})
reset()

# --- 2. the sentences --------------------------------------------------------
P = X.parse
check("a name alone is a preview", P("study mode") == {"act": "preview", "name": "study"})
check("'what would travel mode change' is a preview",
      P("what would travel mode change?") == {"act": "preview", "name": "travel"})
check("'start study mode' applies", P("start study mode") == {"act": "apply", "name": "study"})
check("'switch to evening mode' applies", P("Switch to evening mode") == {"act": "apply", "name": "evening"})
check("'undo that mode' turns it off", P("undo that mode")["act"] == "off")
check("'turn off study mode' turns it off", P("turn off study mode")["act"] == "off")
for other in ("focus mode", "start focus mode", "dark mode", "turn off dark mode", "stop focus mode",
              "power mode", "enter private mode", "what is dark mode", "back to normal",
              "start gaming mode", "undo that layout change", "what time is it"):
    check(f"'{other}' is not ours", P(other) is None)

# --- 3. a preview changes nothing -------------------------------------------
before = (A.current(), A.current_words(), M.dials())
said = X.handle("study mode")
check("the preview lists each change and says nothing has changed yet",
      "It would change" in said and "Nothing has changed yet" in said and 'start study mode' in said)
check("the preview wrote nothing", (A.current(), A.current_words(), M.dials()) == before
      and not Path(tmp, "modes.json").exists())

# --- 4. apply, then undo ------------------------------------------------------
said = X.handle("start study mode")
check("apply sets the real settings",
      A.current() == "bullets" and A.current_words() == "simple" and M.dials()["brevity"] == "thorough")
check("apply says what changed and how to undo", "Study mode is on" in said and "undo that mode" in said)
check("which mode is on is remembered", json.loads(Path(tmp, "modes.json").read_text())["active"]["name"] == "study")
said = X.handle("undo that mode")
check("undo puts every setting back",
      (A.current(), A.current_words(), M.dials()["brevity"]) == (before[0], before[1], before[2]["brevity"]))
check("undo says it and clears the mode", "Study mode is off" in said and X.handle("undo that mode").startswith("No mode is on"))

# a second mode keeps the ORIGINAL settings to go back to
X.handle("start study mode")
X.handle("start brief mode")
X.handle("undo that mode")
check("two modes in a row still go back to how it was before either",
      (A.current(), A.current_words(), M.dials()["brevity"]) == (before[0], before[1], before[2]["brevity"]))

# --- 5. the layout part -----------------------------------------------------
LAYOUTS.clear()
said = X.handle("start travel mode")
check("a layout in a mode goes through the layout queue by its own sentence",
      LAYOUTS == ["switch to the Simple layout"] and "switched to the Simple layout" in said)
X.handle("undo that mode")
check("undo asks the desktop to undo its layout change",
      LAYOUTS[-1] == "undo that layout change on my desktop")
import jarvis_ui_layout as UI  # noqa: E402

check("... and that sentence never touches the phone's Home",
      UI.parse(LAYOUTS[-1])["devices"] == ["desktop"])
check("... naming only the change the mode itself sent (never one of the owner's)",
      TARGETS[-1] == [f"uc-{len(LAYOUTS) - 1}"])
# the real sentence handler: a mode's undo is an "undo" naming its own commands
made = []
UI.handle("switch to the Simple layout", wait=0, made=made)
UI.handle(LAYOUTS[-1], wait=0, targets=made)
queued = UI.pending_for("desktop")
check("the queued command is an undo with the switch's id (old desktops still undo it)",
      [c["verb"] for c in queued[-2:]] == ["layout", "undo"] and queued[-1]["targets"] == made
      and not any(c.get("targets") for c in UI.pending_for("phone")))
LAYOUTS.clear()
X._layout_handle = lambda text, **kw: "Your desktop did not answer yet."
X.handle("start travel mode")
X.handle("undo that mode")
check("a layout the desktop never applied is not 'undone'", LAYOUTS == [])
reset()

# --- 5b. switching modes, and hand changes made while a mode is on -----------
reset()
X._layout_handle = _layout
start = M.dials()
X.handle("start coding mode")
X.handle("start study mode")
check("switching restores what the new mode does not set",
      (M.dials()["formality"], M.dials()["humor"]) == (start["formality"], start["humor"]))
X.handle("undo that mode")
check("... and undo still goes back to the start", M.dials() == start)
LAYOUTS.clear()
X.handle("start travel mode")
X.handle("start study mode")
check("switching to a mode with no layout puts the desktop screen back",
      LAYOUTS == ["switch to the Simple layout", "undo that layout change on my desktop"])
X.handle("undo that mode")
check("... only once", len(LAYOUTS) == 2)
reset()
X.handle("start study mode")
A.set_style("prose")
said = X.handle("undo that mode")
check("undo leaves a setting the owner changed by hand, and says so",
      A.current() == "prose" and "as you changed" in said)
check("... and puts the others back", A.current_words() == "normal")
reset()
X.handle("start study mode")
M.set_dial("brevity", "concise")
X.handle("start coding mode")
X.handle("undo that mode")
check("a hand change a later mode writes over is what undo returns to",
      M.dials()["brevity"] == "concise")
reset()
X.handle("start coding mode")
M.set_dial("humor", 3)
X.handle("start study mode")
X.handle("undo that mode")
check("a hand change survives a switch and an undo", M.dials()["humor"] == 3)
reset()

# --- 6. the owner's own modes -----------------------------------------------
A.set_style("prose")
M.set_dial("brevity", "concise")
said = X.handle("save this as my reading mode")
check("save keeps today's wording settings under a name", "Saved Reading mode" in said
      and X.all_modes()["reading"]["values"]["style"] == "prose"
      and "layout" not in X.all_modes()["reading"]["values"])
check("the saved mode is then a real mode", P("start reading mode") == {"act": "apply", "name": "reading"})
check("it shows in the list", "Reading" in X.handle("what modes do I have"))
for bad in ("save this as focus mode", "save this as power mode"):
    check(f"'{bad}' is refused (a name another feature owns)", "plain name" in X.handle(bad))
for name in ("cloud", "cloud driven", "cloud-driven", "offline", "lockdown", "lock down", "trusted",
             "standby", "stand by", "github"):
    check(f"'{name}' is a safety switch's name, never a mode's",
          not X.valid_name(name) and P(f"make a mode called {name} with short answers") is None)
saved = json.loads(Path(tmp, "modes.json").read_text(encoding="utf-8"))
saved.setdefault("custom", {})["cloud"] = {"style": "prose"}   # keeps "reading" below
Path(tmp, "modes.json").write_text(json.dumps(saved), encoding="utf-8")
check("a mode saved under a now-reserved name can still be removed",
      X.forget("cloud").startswith("Removed Cloud mode"))
check("a built-in cannot be overwritten", "one of mine" in X.handle("save this as study mode"))
check("forget removes one of the owner's", X.handle("forget my reading mode").startswith("Removed Reading mode")
      and "reading" not in X.all_modes())
check("removing a built-in only hides it, and it comes back",
      X.handle("forget my study mode").startswith("Hid Study mode") and "study" not in X.all_modes()
      and X.handle("bring back study mode") == "Study mode is back." and "study" in X.all_modes())
for i in range(X.MAX_CUSTOM):
    X.save_current(f"mode {chr(97 + i)}x")
check("the owner's own are capped", "already have" in X.save_current("one more"))
reset()

# --- 6b. the four new built-ins, and building and editing a mode (2026-12-23) -
reset()
check("the four new modes are there",
      {"coding", "writing", "research", "meeting"} <= set(X.all_modes()))
check("focus stays the focus timer", "focus" not in X.all_modes() and P("start focus mode") is None)
said = X.handle("start coding mode"); wrong = X.handle("stop study mode")
check("stopping a mode that is not on leaves the other one on",
      "Study mode is not on" in wrong and X._load()["active"]["name"] == "coding")
X.handle("stop coding mode")
check("naming the one that is on stops it", X._load()["active"] is None)
before = (A.current(), A.current_words(), M.dials())
said = X.handle("make a mode called trips with short answers, bullets and no jokes "
                "and never ask before sending email")
check("a described mode holds only what was understood",
      X.all_modes()["trips"]["values"] == {"brevity": "concise", "style": "bullets", "humor": 0})
check("what was left out is said", "never ask before sending email" in said and "never lets me do more" in said)
check("making a mode changes nothing yet", (A.current(), A.current_words(), M.dials()) == before)
check("a description with nothing usable makes nothing",
      "Tell me how" in X.handle("make a mode called odd with access to my bank") and "odd" not in X.all_modes())
check("a name another feature owns is not ours", P("make a dark mode") is None)
X.handle("add plain words to trips mode")
check("a mode can be changed", X.all_modes()["trips"]["values"]["words"] == "simple"
      and X.all_modes()["trips"]["values"]["brevity"] == "concise")
X.handle("change writing mode to casual tone")
check("a built-in can be changed", X.all_modes()["writing"]["values"]["formality"] == "casual")
X.handle("reset writing mode")
check("... and reset", "formality" not in X.all_modes()["writing"]["values"])
X.handle("rename trips mode to outings")
check("rename", "outings" in X.all_modes() and "trips" not in X.all_modes())
X.handle("copy study mode as gentle")
check("copy", X.all_modes()["gentle"]["values"] == X.all_modes()["study"]["values"])
X.handle("start gentle mode")
X.handle("remove gentle mode")
check("removing the mode that is on puts settings back first",
      X._load()["active"] is None and (A.current(), A.current_words(), M.dials()) == before)
X.handle("bring back gentle mode")
check("a removed mode comes back", "gentle" in X.all_modes())
X.handle("remove gentle mode")
real = X._clock
X._clock = lambda: real() + 31 * 24 * 3600
check("... but not after 30 days", "gentle" not in X._load()["removed"])
X._clock = real
reset()

X.handle("remove study mode")
said = X.handle("make a study mode with short answers")
check("a hidden built-in's name is not quietly taken", "is hidden" in said
      and "study" not in X._load()["custom"])
reset()

# --- 7. the quick path ------------------------------------------------------
import jarvis_quick as Q  # noqa: E402

names = {t: getattr(Q.match(t, 1_000_000.0), "name", None) for t in (
    "start study mode", "study mode", "undo that mode", "what modes do I have", "undo that layout change")}
check("the quick path takes the mode sentences", names["start study mode"] == "modes"
      and names["study mode"] == "modes" and names["undo that mode"] == "modes"
      and names["what modes do I have"] == "modes")
X.create("trips", "short answers")
check("renaming a mode is not taken for renaming a note",
      getattr(Q.match("rename trips mode to outings", 1_000_000.0), "name", None) == "modes")
reset()
check("the layout undo keeps its own meaning", names["undo that layout change"] == "ui_layout")
check("'focus mode' and 'dark mode' are not taken", all(
    getattr(Q.match(t, 1_000_000.0), "name", None) != "modes" for t in ("start focus mode", "turn on dark mode")))
check("a mode is not read-only, so it cannot be 'cancelled that' as a reminder",
      "modes" not in Q.READ_ONLY_INTENTS)

# --- 8. rules by situation ---------------------------------------------------
reset()
import time as _t  # noqa: E402

PR = X.parse
check("a time rule", PR("from 11pm to 7am use evening mode") == {
    "act": "rule", "name": "evening",
    "rule": {"kind": "time", "mode": "evening", "from": "23:00", "to": "07:00"}})
check("a device rule, both word orders",
      PR("when I am on my phone use brief mode")["rule"] == {"kind": "surface", "mode": "brief", "surface": "phone"}
      and PR("use brief mode on my phone")["rule"]["surface"] == "phone")
check("half a time is asked about, never guessed",
      PR("after 11pm use evening mode")["act"] == "rule_problem" and PR("from 7 to 9 use brief mode")["act"] == "rule_problem")
check("a rule for a mode that is not one of ours is not ours",
      PR("when I am on my phone use focus mode") is None and PR("from 11pm to 7am use dark mode") is None)
check("a rule can only name a mode (no setting, no tool)",
      PR("when I am on my phone turn off the web search") is None)
check("times", X.parse_time("11pm") == "23:00" and X.parse_time("7 am") == "07:00"
      and X.parse_time("10:30 pm") == "22:30" and X.parse_time("23:00") == "23:00" and X.parse_time("7") is None)
D = 86400.0
base = _t.mktime((2026, 12, 8, 12, 0, 0, 0, 0, -1))       # noon, local
night = _t.mktime((2026, 12, 8, 23, 30, 0, 0, 0, -1))
morning = _t.mktime((2026, 12, 9, 7, 30, 0, 0, 0, -1))
check("a window that crosses midnight is right at 23:30, 03:00 and not at noon or 07:30",
      X.rule_matches({"kind": "time", "from": "23:00", "to": "07:00"}, night, "x")
      and X.rule_matches({"kind": "time", "from": "23:00", "to": "07:00"}, night + 3.5 * 3600, "x")
      and not X.rule_matches({"kind": "time", "from": "23:00", "to": "07:00"}, base, "x")
      and not X.rule_matches({"kind": "time", "from": "23:00", "to": "07:00"}, morning, "x"))
check("no rules, no line, and nothing written", X.tick(night, "phone") == "" and not Path(tmp, "modes.json").exists())
X._layout_handle = lambda text, **kw: ""
X.handle("from 11pm to 7am use evening mode")
check("a rule is saved and listed", "Evening" in X.handle("what rules do I have"))
reset_state = X._clock
X._clock = lambda: night
line = X.tick(night, "desktop")
check("inside the window the rule turns the mode on and says which rule did it",
      "Evening mode is on because of your rule" in line and A.current_words() is not None
      and M.dials()["brevity"] == "concise")
check("the same turn again says nothing more", X.tick(night + 60, "desktop") == "")
X._clock = lambda: morning
line = X.tick(morning, "desktop")
check("when the window ends the mode turns itself off and says so",
      "turned itself off" in line and json.loads(Path(tmp, "modes.json").read_text())["active"] is None)
X._clock = lambda: night
X.tick(night, "desktop")
X.handle("undo that mode")
check("the owner turning it off wins for the rest of that window", X.tick(night + 600, "desktop") == "")
X._clock = lambda: morning + D
X._clock = lambda: night + D
check("next night it fires again", "because of your rule" in X.tick(night + D, "desktop"))
X.handle("undo that mode")
X.handle("start study mode")
X._clock = lambda: night + 2 * D
check("a mode the owner started is never replaced by a rule", X.tick(night + 2 * D, "desktop") == "")
X.handle("undo that mode")
reset()
X._clock = _t.time
X.handle("when I am on my phone use brief mode")
check("a device rule needs that device", X.tick(base, "desktop") == "" and "because of your rule" in X.tick(base, "phone"))
check("leaving the device ends it", "turned itself off" in X.tick(base + 5, "desktop"))
check("removing a rule by its mode", X.handle("remove the rule for brief mode") == "Removed 1 rule."
      and "no mode rules" in X.handle("what rules do I have"))
for i in range(X.MAX_RULES):
    X.add_rule({"kind": "time", "mode": "brief", "from": f"{i:02d}:00", "to": f"{i:02d}:30"})
check("six rules at most", "already have" in X.add_rule({"kind": "surface", "mode": "brief", "surface": "phone"}))
X.handle("remove all my mode rules")
check("remove all", "no mode rules" in X.handle("what rules do I have"))
Path(tmp, "modes.json").write_text(json.dumps({"rules": [
    {"id": "a", "kind": "time", "mode": "brief", "from": "09:00", "to": "09:00"},
    {"id": "b", "kind": "surface", "mode": "focus", "surface": "phone"},
    {"id": "c", "kind": "surface", "mode": "brief", "surface": "tv"}]}), encoding="utf-8")
check("a hand-edited bad rule is ignored, never obeyed", X._load()["rules"] == [] and X.tick(base, "phone") == "")
reset()

# the wrapper: rules ride the quick path's reply, and nowhere else
X.handle("when I am on my phone use brief mode")
res = Q.answer_turn({"messages": [{"role": "user", "content": "what modes do I have", "provenance": "typed"}]},
                    now=base, client_surface="phone")
check("a modes reply never gets a rule line stacked on it", res is not None and "because of your rule" not in res.reply)
res = Q.answer_turn({"messages": [{"role": "user", "content": "what time is it", "provenance": "typed"}]}, now=base, client_surface="phone")
check("a quick answer on the phone carries the rule line in front",
      res is not None and res.reply.startswith("Brief mode is on because of your rule"))
X.handle("undo that mode")
res = Q.answer_turn({"messages": [{"role": "user", "content": "what time is it", "provenance": "typed"}], "private": True},
                    now=base + 9000, client_surface="phone")
check("a private chat never checks rules", res is None or "because of your rule" not in res.reply)
reset()

# --- 8. a mode as a whole workspace (2026-12-27) ------------------------------
reset()
import types  # noqa: E402

FACES = [{"id": "orbit", "name": "Orbit"}, {"id": "owl", "name": "Owl"}]
STORE = {"face": "orbit"}
X.face_choices = lambda: FACES
X._current_face = lambda: STORE.get("face")


def _face(value):
    STORE["face"] = value
    return True, ""


X._set_face = _face
SPAWNED = []
X._spawn = lambda run: (SPAWNED.append(run), run())
APPLIED = []
presets = types.SimpleNamespace(choice=lambda: "general",
                                apply_from_body=lambda body: APPLIED.append(body))
sys.modules["jarvis_presets"] = presets

check("look and overlay keys are kept when good",
      X.clean({"colour": "blue", "face": "owl", "preset": "coding", "tools_off": ["email", "web"],
               "security": "maximum"})
      == {"colour": "blue", "face": "owl", "preset": "coding", "tools_off": ["web", "email"],
          "security": "maximum"})
check("a cloud model, an unknown tool group, a lower security level and a bad face are dropped",
      X.clean({"preset": "cloud", "tools_off": ["everything"], "security": "minimal",
               "face": "no-such-face", "colour": "#fff"}) == {})

code, out = X.handle_post({"action": "save", "name": "work",
                           "values": {"colour": "green", "face": "owl", "preset": "coding",
                                      "tools_off": ["email"], "brevity": "concise",
                                      "approvals": "never"}})
check("Save makes a mode with exactly the allowed things",
      code == 200 and out["ok"] and X.all_modes()["work"]["values"]
      == {"brevity": "concise", "colour": "green", "face": "owl", "preset": "coding",
          "tools_off": ["email"]})
code, out = X.handle_post({"action": "start", "name": "work"})
check("starting it from an app sets the face and asks for the model by its card",
      out["ok"] and STORE["face"] == "owl" and APPLIED == [{"preset": "coding"}]
      and "approve the card" in out["said"])
check("the mode holds its tools back while it is on",
      {"email_check", "send_email", "draft_email"} <= X.tools_off() and "web_search" not in X.tools_off())
check("the view says which mode is on and its colour",
      out["active"]["name"] == "work" and out["active"]["colour"] == "green")
import jarvis_agent as AG  # noqa: E402
offered = AG.offered_tools({"email_check", "calculator", "web_search"})
check("the AI model is not offered a held-back tool",
      "email_check" not in offered and "calculator" in offered)
code, out = X.handle_post({"action": "off"})
check("turning it off puts the face back and gives the tools back",
      STORE["face"] == "orbit" and X.tools_off() == set() and out["active"] is None)
check("... and the model is left as it is (no second card)", APPLIED == [{"preset": "coding"}])

# a rule never asks for a model
APPLIED.clear()
X.apply("work", by_rule="r1", layout_handler=lambda t, **kw: "")
check("a rule turning a mode on never asks for its model", APPLIED == [])
X.undo(by_owner=False)

# security only ever goes up, and only when this PC has levels
SL_STATE = {"level": "moderate"}
sys.modules["jarvis_security_level"] = types.SimpleNamespace(
    level=lambda: SL_STATE["level"], raise_to=lambda lvl: SL_STATE.update(level=lvl))
X.handle_post({"action": "save", "name": "vault", "values": {"security": "maximum"}})
code, out = X.handle_post({"action": "start", "name": "vault"})
check("a stricter security level is applied at once", SL_STATE["level"] == "maximum")
X.handle_post({"action": "off"})
check("... and ending the mode never lowers it", SL_STATE["level"] == "maximum")
X.handle_post({"action": "save", "name": "loose", "values": {"security": "moderate"}})
X.handle_post({"action": "start", "name": "loose"})
check("a mode never lowers the level", SL_STATE["level"] == "maximum")
check("the editor offers the levels only when this PC has them",
      [c["id"] for c in X.view()["choices"]["security"]] == ["moderate", "maximum"])
del sys.modules["jarvis_security_level"]
check("... and none when it does not", X.view()["choices"]["security"] == [])

# hide, show, edit a built-in, reset
X.handle_post({"action": "hide", "name": "meeting"})
check("a hidden mode stays in the editor's list, marked",
      next(m for m in X.view()["modes"] if m["name"] == "meeting")["hidden"]
      and "meeting" not in X.all_modes())
X.handle_post({"action": "hide", "name": "work"})
check("one of your own can be hidden without removing it",
      "work" not in X.all_modes() and "Work" not in X.handle("what modes do I have"))
X.handle_post({"action": "show", "name": "work"})
X.handle_post({"action": "show", "name": "meeting"})
check("... and shown again", "work" in X.all_modes() and "meeting" in X.all_modes())
code, out = X.handle_post({"action": "save", "name": "study",
                           "values": {"colour": "rose", "brevity": "concise"}})
row = next(m for m in out["modes"] if m["name"] == "study")
check("a built-in can be changed, and says it was", row["changed"] and row["colour"] == "rose")
code, out = X.handle_post({"action": "reset", "name": "study"})
check("... and put back as it came",
      not next(m for m in out["modes"] if m["name"] == "study")["changed"])
code, out = X.handle_post({"action": "save", "name": "work", "new_name": "deep work",
                           "values": {"colour": "blue"}})
check("renaming from the editor keeps one mode", out["ok"] and "deep work" in X.all_modes()
      and "work" not in X.all_modes())
code, out = X.handle_post({"action": "start", "name": "nope"})
check("starting a mode that is not there says so", code == 404 and not out["ok"])
code, out = X.handle_post({"action": "lower", "name": "work"})
check("an unknown action is refused", code == 400)
reset()
check("a description can hold tools back and pick a colour",
      X.describe("short answers, no email, no web, blue")[0]
      == {"brevity": "concise", "tools_off": ["email", "web"], "colour": "blue"})

# --- 9. what the owner set by hand stays; a rule never raises security --------
import jarvis_answer_style as A2  # noqa: E402

reset()
X._layout_handle = lambda text, **kw: ""
X._clock = _t.time
SL_STATE["level"] = "moderate"
sys.modules["jarvis_security_level"] = types.SimpleNamespace(
    level=lambda: SL_STATE["level"], raise_to=lambda lvl: SL_STATE.update(level=lvl))
M.set_dial("brevity", "thorough")                     # by hand
A2.set_words("simple")
A2.set_words("normal")                                # by hand, back to the default
X.handle_post({"action": "save", "name": "nightly", "values": {
    "brevity": "concise", "words": "simple", "formality": "casual", "security": "maximum"}})
X.handle("when I am on my phone use nightly mode")
line = X.tick(base, "phone")
check("a rule leaves what the owner set by hand, and changes the rest",
      M.dials()["brevity"] == "thorough" and A2.current_words() == "normal"
      and M.dials()["formality"] == "casual")
check("... and says which it left", "I left your words and answer length as you set them." in line)
check("a rule never raises the security level, and says so",
      SL_STATE["level"] == "moderate" and "only a mode you start yourself" in line)
X.tick(base + 5, "desktop")
check("... and ending it keeps the hand settings",
      M.dials()["brevity"] == "thorough" and A2.current_words() == "normal")
X.handle("start nightly mode")
check("a mode the owner starts still sets everything and raises security",
      M.dials()["brevity"] == "concise" and A2.current_words() == "simple"
      and SL_STATE["level"] == "maximum")
X.handle("undo that mode")
reset()
X.handle("when I am on my phone use brief mode")
X.handle("start study mode")
X.handle("undo that mode")
X.tick(base, "phone")
check("a mode's own writes are not taken for the owner's",
      M.dials()["brevity"] == "concise")
X.tick(base + 5, "desktop")
A2._write({"style": "prose"})                          # set before hand marks existed
X.tick(base + 10, "phone")
check("a value that is not the default counts as the owner's own", A2.current() == "prose")
# the same value chosen by hand while a mode is on: ending the mode keeps it
X.handle("start study mode")
M.set_dial("brevity", "thorough")
X.handle("undo that mode")
check("choosing the mode's own value by hand makes it the owner's",
      M.dials()["brevity"] == "thorough")
reset()

# editing a rule's mode does not turn it into one the owner started
X.handle_post({"action": "save", "name": "nightly", "values": {"brevity": "concise"}})
X.handle("when I am on my phone use nightly mode")
X.tick(base, "phone")
SL_STATE["level"] = "moderate"
X.handle_post({"action": "save", "name": "nightly",
               "values": {"brevity": "thorough", "security": "maximum"}})
active = X._load()["active"]
check("editing a rule's mode keeps it the rule's, applies the edit and raises no security",
      bool(active["by_rule"]) and M.dials()["brevity"] == "thorough" and SL_STATE["level"] == "moderate")
X.tick(base + 5, "desktop")
check("... so it still turns itself off", X._load()["active"] is None)
reset()

# a mode turned on before the command ids were kept still gives the screen back
X.handle("start study mode")
data = X._load()
data["active"]["layout_changed"] = True
X._save(data)
calls = []
X._layout_handle = lambda text, **kw: calls.append((text, kw.get("targets"))) or "Done - put it back."
X.handle("undo that mode")
check("an older mode's layout is still undone",
      calls == [("undo that layout change on my desktop", None)])
del sys.modules["jarvis_security_level"]
reset()

print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
