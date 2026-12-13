"""The chat helpers' switches (jarvis_ui_prefs) and the sentence that flips one.

    python3 test_ui_prefs.py
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_ui_prefs.py")
import jarvis_ui_prefs as P  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


# -- the sentence -------------------------------------------------------------
for said, want in (
    ("turn off the plan preview", {"key": "plan_preview", "on": False}),
    ("Turn the plan preview back on", {"key": "plan_preview", "on": True}),
    ("please stop showing the steps first", {"key": "plan_preview", "on": False}),
    ("plan preview off", {"key": "plan_preview", "on": False}),
    ("hide the answer buttons", {"key": "answer_buttons", "on": False}),
    ("show buttons inside answers", {"key": "answer_buttons", "on": True}),
    ("can you turn on choice buttons", {"key": "answer_buttons", "on": True}),
    ("turn off reference chips", {"key": "reference_chips", "on": False}),
    ("hide the chips above the message box", {"key": "reference_chips", "on": False}),
    ("turn the reference chips back on", {"key": "reference_chips", "on": True}),
):
    got = P.parse(said)
    check(f"{said!r} flips {want['key']}", got == want, got)

for said in ("why did the plan preview show up", "what is the plan preview",
             "turn off the lights", "plan my week", "turn off", ""):
    check(f"{said!r} is not a switch sentence", P.parse(said) is None, P.parse(said))

# -- the quick path -------------------------------------------------------------
def handle(text):
    got = Q.match(text)
    return Q.run(got, None, 0.0) if got is not None else None


res = handle("turn off the plan preview")
check("the quick path answers the sentence without the model",
      res is not None and getattr(res, "ui_pref", None) == {"key": "plan_preview", "on": False},
      res)
check("the answer says where it changed and how to undo it",
      res is not None and "turn on plan preview" in res.reply and "Chat helpers" in res.reply,
      res and res.reply)
check("the answer rides out as ui_pref in the route header",
      res is not None and Q.route_fields(res).get("ui_pref") == {"key": "plan_preview", "on": False},
      res and Q.route_fields(res))
other = handle("hide the finance menu")
check("a menu sentence is still the menu's, not a chat helper",
      other is None or getattr(other, "ui_pref", None) is None)

# -- the same keys everywhere ---------------------------------------------------
keys = set(P.PREFS)
check("four switches so far", keys == {"answer_buttons", "plan_preview", "calm_mode", "reference_chips"}, keys)
check("calm mode is the desktop's alone", P.DESKTOP_ONLY == frozenset({"calm_mode"}))
check("every switch has a title, a detail and an on/off default",
      all(isinstance(P.title(k), str) and P.title(k) and isinstance(P.default(k), bool)
          for k in keys))

js = (REPO / "jarvis-desktop/src/ui-prefs.js").read_text(encoding="utf-8")
for k in keys:
    check(f"the desktop's ui-prefs.js knows {k}, with the same title",
          re.search(rf"\b{k}\s*:\s*\{{\s*title:\s*\"{re.escape(P.title(k))}\"", js) is not None)

kt = (REPO / "jarvis-client/app/src/main/java/com/jarvis/client/data/UiPrefs.kt").read_text(encoding="utf-8")
for k in keys - P.DESKTOP_ONLY:
    check(f"the phone's UiPrefs.kt knows {k}, with the same title",
          f'"{k}"' in kt and f'"{P.title(k)}"' in kt)
for k in P.DESKTOP_ONLY:
    check(f"the phone names {k} as the desktop's, and draws no row for it",
          f'setOf("{k}")' in kt and f'Row(\n            {k.upper()}' not in kt
          and f'"{P.title(k)}"' not in kt)

# -- calm mode (2026-12-12) -----------------------------------------------------
for words, want in [
    ("turn on calm mode", {"key": "calm_mode", "on": True}),
    ("turn off calm mode", {"key": "calm_mode", "on": False}),
    ("calm mode off", {"key": "calm_mode", "on": False}),
    ("calm mode after 10 minutes", {"key": "calm_mode", "on": True, "minutes": 10}),
    ("calm mode in 1 minute", {"key": "calm_mode", "on": True, "minutes": 1}),
    ("go calm after 3 minutes", {"key": "calm_mode", "on": True, "minutes": 3}),
]:
    check(f"{words!r} changes calm mode", P.parse(words) == want, P.parse(words))
for words in ("calm mode after 0 minutes", "calm mode after 90 minutes", "i feel calm",
              "why is calm mode on", "keep calm and carry on", "calm down",
              "turn on calm", "calm off"):
    check(f"{words!r} is not a calm mode switch", P.parse(words) is None, P.parse(words))
for words in ("go calm", "calm mode now", "go into calm mode", "start calm mode"):
    check(f"{words!r} asks for calm now", P.parse_show(words) == "calm" and P.parse(words) is None)
check("the calm reply names the PC's window, not the app you asked from",
      "PC's Atlas window" in P.said("calm_mode", True) and "app you asked from" not in P.said("calm_mode", False))
check("the calm reply with a wait says the minutes",
      "after 10 minutes" in P.said("calm_mode", True, 10) and "after 1 minute " in P.said("calm_mode", True, 1))
check("the phone gets a plain that's-the-PC's reply", "only on the PC" in P.said_desktop_only("calm_mode"))

import jarvis_surface as SURF
for surface, routed in ((SURF.PHONE, False), (SURF.DESKTOP, True), (SURF.UNKNOWN, True)):
    SURF.set_current(surface)
    try:
        r = Q.answer("calm mode after 10 minutes")
        rt = Q.route_fields(r) if hasattr(Q, "route_fields") else {}
    finally:
        SURF.set_current(SURF.UNKNOWN)
    got = getattr(r, "ui_pref", None)
    check(f"asked from {surface}: calm mode {'is' if routed else 'is not'} named in the route",
          (got == {"key": "calm_mode", "on": True, "minutes": 10}) == routed, got)
    SURF.set_current(surface)
    try:
        r2 = Q.answer("go calm")
    finally:
        SURF.set_current(SURF.UNKNOWN)
    check(f"asked from {surface}: go calm {'shows' if routed else 'does not show'} the calm view",
          (getattr(r2, "ui_show", None) == "calm") == routed, getattr(r2, "ui_show", None))

for copy in ("jarvis-desktop/src/jarvis_hud.html", "backend/jarvis_hud.html", "jarvis-backend/jarvis_hud.html"):
    hud = (REPO / copy).read_text(encoding="utf-8")
    m = re.search(r"UI_PREF_DEFAULTS\s*=\s*\{([^}]*)\}", hud)
    got = dict(re.findall(r"(\w+)\s*:\s*(true|false)", m.group(1))) if m else {}
    check(f"{copy} has the same switches and defaults",
          got == {k: ("true" if P.default(k) else "false") for k in keys}, got)

# -- What Atlas did: a sentence that opens a panel ----------------------------------
for said in ("what did you do today", "What have you done today?", "show me what you did",
             "what atlas did", "show the activity timeline"):
    check(f"{said!r} opens What Atlas did", P.parse_show(said) == "did", P.parse_show(said))
for said in ("what did you do with my file", "what did I do today", "what was I doing on tuesday",
             "turn off the plan preview", ""):
    check(f"{said!r} is not the panel sentence", P.parse_show(said) is None, P.parse_show(said))
res = handle("what did you do today")
check("the quick path opens the panel without the model",
      res is not None and getattr(res, "ui_show", None) == "did", res)
check("the panel answer rides out as ui_show in the route header",
      res is not None and Q.route_fields(res).get("ui_show") == "did", res and Q.route_fields(res))
check("the panel answer says Undo is offered only where it can be undone",
      res is not None and "undo" in res.reply.lower(), res and res.reply)
did = json.loads((REPO / "contract/did-timeline-cases.json").read_text(encoding="utf-8"))
check("the What Atlas did cases name the window and the limit",
      did.get("window_hours") == 24 and did.get("max_rows") == 30)
check("the cases cover Undo offered and Undo withheld",
      any(r["undo"] for c in did["cases"] for r in c["rows"])
      and any(not r["undo"] and r["kind"] == "change" for c in did["cases"] for r in c["rows"]))
check("an approval alone is never offered Undo",
      all(not r["undo"] for c in did["cases"] for r in c["rows"] if r["kind"] == "approved"))
check("the phone's DidTimeline.kt names the same panel",
      'SHOW_DID = "did"' in (REPO / "jarvis-client/app/src/main/java/com/jarvis/client/data/DidTimeline.kt")
      .read_text(encoding="utf-8"))

# -- the plan preview's shared cases -----------------------------------------------
cases = json.loads((REPO / "contract/plan-steps-cases.json").read_text(encoding="utf-8"))
check("the plan preview's cases file names the run wording and the limits",
      cases.get("run_intro") and cases.get("max_steps") and cases.get("max_chars"))
check("the cases cover a split and a no-split", any(c["steps"] for c in cases["cases"])
      and any(c["steps"] is None for c in cases["cases"]))
check("the phone and the desktop use the cases file's run wording",
      cases["run_intro"] in kt.replace("\n", " ") or cases["run_intro"] in (
          REPO / "jarvis-client/app/src/main/java/com/jarvis/client/net/PlanSteps.kt").read_text(encoding="utf-8"))

check("the module never imports the gate or reaches the network",
      not any(w in (HERE / "jarvis_ui_prefs.py").read_text(encoding="utf-8")
              for w in ("jarvis_gate", "subprocess", "urllib", "socket")))

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
