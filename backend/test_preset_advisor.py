"""The preset advisor: one suggestion, real numbers, never a switch, never a nag.

    python3 test_preset_advisor.py

Pins `jarvis_preset_advisor.py` and its chat door in `jarvis_quick.py`
(the owner's ask, 2026-12-10: "Can atlas intelligently recommend switching
preset models?"). Everything runs on a fake set of preset rows and a temp
config folder; nothing of the owner's is read, no model is touched.
"""
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_preset_advisor.py", "jarvis_quick.py")

import jarvis_preset_advisor as PA  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def row(pid, title, model, ctx, tok=None, pending=False):
    return {"id": pid, "title": title, "model": model, "context": ctx, "pending": pending,
            "measured": {"tok_s": tok, "tok_s_on": "2026-11-17"} if tok else None}


ROWS = [
    row("general", "General", "gemma4:26b-a4b-it-qat", 32768, 25.4),
    row("coding", "Coding", "qwen3-coder-30b", 49152, 40.3),
    row("tasks_documents", "Tasks & Documents", "qwen3.5:9b", 196608, 38.1),
    row("pictures", "Pictures & Screens", "gemma4:12b-it-qat", 32768, 28.1),
    row("medical", "Medical Expert", "medgemma:27b", 32768, 11.4),
    row("cloud", "Cloud", "", 0),
]

tmp = tempfile.mkdtemp()
os.environ["OPENJARVIS_CONFIG_DIR"] = tmp


def fresh():
    PA.forget_session()
    p = PA.store_path()
    if p.exists():
        p.unlink()


def adv(text, active="general", **kw):
    kw.setdefault("respect_spacing", False)
    return PA.advise(text, rows=ROWS, active_id=active, installed=False, **kw)


# --- what it suggests, and what it keeps quiet about ------------------------
fresh()
got = adv("can you debug this python traceback for me")
check("coding work on General suggests Coding", got.get("offered") and got["target"] == "coding", got)
check("it says so in one line with the question", got["line"].endswith("Switch?") and "\n" not in got["line"], got["line"])
check("it never claims to have switched", got["switched"] is False)
check("the why quotes the preset's recorded speed and date",
      "40.3 tokens a second measured on this PC (2026-11-17)" in got["why"], got["why"])
check("the why says the switch asks for a card", "approval card" in got["why"])
check("three choices: switch / not now / never",
      [c["label"] for c in got["choices"]] == ["Switch to Coding", "Not now", "Don't suggest this again"])
check("already on Coding: no suggestion", not adv("debug this python traceback", active="coding")["offered"])
check("plain chat on General: no suggestion", not adv("what is a good name for a cat")["offered"])
got = adv("look at this screenshot and tell me what the error says")
check("a screenshot suggests Pictures & Screens", got.get("target") == "pictures", got)
got = adv("what do these lab results mean, my doctor sent them")
check("a clinical question suggests Medical Expert", got.get("target") == "medical", got)
long_text = "word " * 30000
got = adv("summarise this: " + long_text, active="general")
check("a task too long for the window suggests the bigger one",
      got.get("target") == "tasks_documents", got)
check("a task that fits the window is not 'long'", not adv("summarise this note: hello", active="general")["offered"])
# 2026-12-21: the Fast preset is gone, so "quickly" and "several steps with tools"
# suggest nothing (General does tool jobs itself).
check("a quick one suggests nothing now", not adv("quick, what is the capital of France")["offered"])
check("a tool job suggests nothing now",
      not adv("fill in this form on the website, then log in to my account, then download the receipt")["offered"])
got = adv("think carefully and double check: a bat and a ball cost 1.10", active="tasks_documents")
check("careful work on a small preset suggests General", got.get("target") == "general", got)
check("careful work on General is left alone", not adv("think carefully and double check this")["offered"])
check("the recorded best model is not mentioned once a preset runs it",
      "no preset runs it yet" not in got["why"], got["why"])

# --- the rules it must never bend -------------------------------------------
check("never suggests a pending preset",
      not PA.advise("debug this python bug", rows=[dict(r, pending=True) if r["id"] == "coding" else r for r in ROWS],
                    active_id="general", installed=False, respect_spacing=False)["offered"])
check("never suggests the cloud preset (no local model)",
      not PA.advise("anything", rows=[ROWS[0], ROWS[-1]], active_id="general", installed=False,
                    respect_spacing=False)["offered"])
check("a target whose model is not installed is not offered",
      not PA.advise("debug this python bug", rows=ROWS, active_id="general", installed=["qwen3.5:9b"],
                    respect_spacing=False)["offered"])
check("an installed target is offered",
      PA.advise("debug this python bug", rows=ROWS, active_id="general",
                installed=["qwen3-coder-30b"], respect_spacing=False)["offered"])
check("no active preset: says so and offers nothing",
      PA.advise("debug this", rows=ROWS, active_id="nope", installed=False)["why"] == "no active preset")
check("a broken input never raises", PA.advise(None, rows=None)["offered"] in (True, False))

# --- the evidence is exact, and lent to no one ------------------------------
check("the three recorded models are exact",
      PA.evidence_for("jarvis-primary")["tools"] == (44, 65)
      and PA.evidence_for("qwen4-35b-a3b")["tools"] == (47, 65)
      and PA.evidence_for("orcarouter/Qwen4-35B-A3B-abliterated:mix-31g")["tools"] == (57, 65))
check("quality and speed rows match the field test",
      PA.evidence_for("jarvis-primary")["quality"] == (11, 16)
      and PA.evidence_for("qwen4-35b-a3b")["quality"] == (16, 16)
      and PA.evidence_for("orcarouter/qwen4-35b-a3b-abliterated:mix-31g")["quality"] == (14, 16)
      and PA.evidence_for("jarvis-primary")["tok_s"] == 47.0
      and PA.evidence_for("orcarouter/qwen4-35b-a3b-abliterated:mix-31g")["tok_s"] == 17.9)
check("a different tag of the same base gets no borrowed row", PA.evidence_for("qwen3.5:9b") is None)
r = dict(ROWS[1], model="jarvis-primary")
check("a preset whose model has a row quotes its scores",
      "44/65 on tool picking" in PA._preset_numbers(r), PA._preset_numbers(r))
check("a preset with nothing recorded says so",
      "no speed or score is recorded" in PA._preset_numbers(row("x", "X", "m", 0)))

# --- "Not now", "don't suggest again", the switch, the spacing ---------------
fresh()
now = 1_000_000.0
a = PA.advise("debug this python bug", rows=ROWS, active_id="general", installed=False,
              conversation="c1", now=now)
check("first suggestion in a conversation is shown", a["offered"])
b = PA.advise("debug this python traceback", rows=ROWS, active_id="general", installed=False,
              conversation="c1", now=now + 60)
check("a second one inside the spacing is held back", not b["offered"] and b["why"] == "spaced", b)
c = PA.advise("debug this python bug", rows=ROWS, active_id="general", installed=False,
              conversation="c1", now=now + PA.SPACING_SECONDS + 1)
check("after the spacing it may come again", c["offered"])
PA.not_now("c1", "coding", "coding", now + 700)
d = PA.advise("debug this python bug", rows=ROWS, active_id="general", installed=False,
              conversation="c1", now=now + 700 + PA.SPACING_SECONDS + 5)
check("'Not now' quiets that suggestion in that conversation", not d["offered"], d)
e = PA.advise("debug this python bug", rows=ROWS, active_id="general", installed=False,
              conversation="c2", now=now + 700)
check("...but not in another conversation", e["offered"])
f = PA.advise("debug this python bug", rows=ROWS, active_id="general", installed=False,
              conversation="c1", now=now + 700 + PA.SNOOZE_SECONDS + PA.SPACING_SECONDS + 5)
check("...and only for a while", f["offered"])
check("'don't suggest this again' is saved", PA.never_again("coding", "coding") and PA.store_path().exists())
check("a saved 'never' survives a fresh start and silences that pair",
      (PA.forget_session() or True) and not adv("debug this python bug")["offered"])
check("...only that pair: a screenshot still suggests Pictures", adv("read this screenshot")["offered"])
check("switching suggestions off silences everything",
      PA.set_on(False) and not adv("read this screenshot")["offered"]
      and adv("read this screenshot").get("why") == "off")
check("switching them back on brings them back", PA.set_on(True) and adv("read this screenshot")["offered"])
check("a corrupt store reads as no preference", (PA.store_path().write_text("{nope") or True)
      and PA.status() == {"on": True, "never": []})

# --- the chat door ------------------------------------------------------------
fresh()
now = 2_000_000.0
def match(t):
    i = Q.match(t, now, None)
    return i.name if i else None
check("'should I switch presets?' is the door's", match("should I switch presets?") == "preset_advice")
check("'is this the right preset for this' is the door's", match("is this the right preset for this") == "preset_advice")
check("the off and on sentences are the setting's",
      match("stop suggesting presets") == "preset_advice_setting"
      and match("suggest presets again") == "preset_advice_setting")
check("an ordinary sentence is not claimed", match("what is a good name for a cat") is None)
check("a preset question another door owns keeps its owner", match("what model does the coding preset use") == "preset_model")

orig_rows, orig_active = PA._rows, PA._active_row
PA._rows = lambda: ROWS
PA._active_row = lambda rows: rows[0]
PA._installed = lambda: None
try:
    body = {"messages": [{"role": "user", "content": "please debug this python traceback"},
                         {"role": "assistant", "content": "Sure."},
                         {"role": "user", "content": "should I switch presets?"}]}
    res = Q.run(Q.Intent("preset_advice", {"kind": "ask", "text": "should I switch presets?"}), None, now,
                conversation="conv", messages=body)
    check("the door answers with the line, the why and three tappable choices",
          res.intent == "preset_advice" and "Coding" in res.reply and res.choices
          and [c["id"] for c in res.choices] == ["1", "2", "3"], res.reply)
    check("it names the task it read, not the question", "40.3" in res.reply)
    picked = Q._take_choice("conv", "1", now + 5)
    check("choice 1 IS the ordinary preset change (its own approval card)",
          picked.name == "settings_choice" and picked.f == {"key": "focus_preset", "value": "coding"}, picked)
    res = Q.run(Q.Intent("preset_advice", {"kind": "ask", "text": "should I switch presets?"}), None, now, conversation="conv", messages=body)
    picked = Q._take_choice("conv", "2", now + 5)
    out = Q.run(picked, None, now + 6, conversation="conv", messages=body)
    check("'Not now' says nothing was switched and changes no file",
          "Nothing was switched" in out.reply and not PA.store_path().exists())
    res = Q.run(Q.Intent("preset_advice", {"kind": "ask", "text": "should I switch presets?"}), None, now + 7, conversation="conv", messages=body)
    picked = Q._take_choice("conv", "3", now + 8)
    out = Q.run(picked, None, now + 9, conversation="conv", messages=body)
    check("'Don't suggest again' is remembered", "coding:coding" in PA.status()["never"], PA.status())
    PA.forget_session()
    res = Q.run(Q.Intent("preset_advice", {"kind": "ask", "text": "should I switch presets?"}), None, now + 10, conversation="conv", messages=body)
    check("...and the door then says the active preset still looks right", "Nothing was changed" in res.reply, res.reply)
    res = Q.run(Q.Intent("preset_advice", {"kind": "ask", "text": "should I switch presets?"}), None, now, conversation="n", messages={"messages": []})
    check("with no task to read it still OFFERS something to tap (B18): switch choices plus Stay",
          res.choices and "Tell me what you are about to do" in res.reply
          and any(c["label"].startswith("Switch to") for c in res.choices)
          and res.choices[-1]["label"].startswith("Stay on"), (res.reply, res.choices))
    picked = Q._take_choice("n", "1", now + 1)
    check("... the first choice is the ordinary preset change (its own approval card)",
          picked.name == "settings_choice" and picked.f["key"] == "focus_preset", picked)
    res = Q.run(Q.Intent("preset_advice", {"kind": "ask", "text": "should I switch presets?"}), None, now, conversation="n", messages={"messages": []})
    stay = Q._take_choice("n", str(len(res.choices)), now + 2)
    out = Q.run(stay, None, now + 3, conversation="n", messages={"messages": []})
    check("... 'Stay' says nothing was switched", "Nothing was switched" in out.reply, out.reply)
    check("overview() changes nothing and reports switched False",
          PA.overview(rows=ROWS, active_id="general", installed=False)["switched"] is False)
    check("with suggestions off, overview() offers nothing",
          (PA.set_on(False) or True) and PA.overview(rows=ROWS, active_id="general", installed=False)["offered"] is False
          and (PA.set_on(True) or True))
    res = Q.run(Q.Intent("preset_advice", {"kind": "ask", "text": "should I switch presets?"}), None, now, conversation="n2", messages={"messages": []})
    PA._rows = lambda: []
    res2 = Q.run(Q.Intent("preset_advice", {"kind": "ask", "text": "should I switch presets?"}), None, now, conversation="n3", messages={"messages": []})
    PA._rows = lambda: ROWS
    check("with no preset rows it falls back to asking for a task, with no choices",
          "Tell me what you are about to do" in res2.reply and not res2.choices)
    off = Q.run(Q.Intent("preset_advice_setting", {"kind": "off"}), None, now)
    check("'stop suggesting presets' is immediate and says how to undo it",
          "suggest presets again" in off.reply and PA.status()["on"] is False)
finally:
    PA._rows, PA._active_row = orig_rows, orig_active

check("the advice intent is read-only (private chats hand it to the model)",
      "preset_advice" in Q.READ_ONLY_INTENTS and "preset_advice_answer" not in Q.READ_ONLY_INTENTS)

# --- never an unprompted offer of the uncensored preset (2026-12-24) ----------
fresh()
UNC = [row("medical", "Medical Expert", "fake-med", 32768, 11.4),
       row("general_uncensored", "General Uncensored", "fake-unc", 32768, 26.0)]
for kind in (PA.NO_TOOLS, PA.TOOL_TROUBLE, PA.LOW_ANSWER):
    got = PA.tools_offer(kind, rows=UNC, active_id="medical", installed=False,
                         can_use_tools=lambda m: True, respect_spacing=False)
    check(f"an unprompted {kind} offer never names General Uncensored",
          got.get("target") != "general_uncensored", str(got))

# --- the module's own promises, read from its source -------------------------
src = (HERE / "jarvis_preset_advisor.py").read_text(encoding="utf-8")
code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
check("it imports no network library and calls no switch or apply",
      all(w not in code for w in ("urllib", "requests", "socket", "apply_from_body(", "switch_to(", "subprocess")))

print()
if FAILED:
    print(f"{len(FAILED)} failed: {', '.join(FAILED)}")
    sys.exit(1)
print(f"{len(PASSED)} passed - the preset advisor suggests one preset with recorded numbers and never switches")
