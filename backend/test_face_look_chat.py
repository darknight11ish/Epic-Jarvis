"""Faces and the glass look in everyday words, and with typos (2026-12-23).

The owner asked whether Atlas understands "turn on the glass widgets with
medium transparency" or "load the dragon model", typos included. This suite
proves:

1. The natural phrases, for EVERY face this PC has.
2. "Load the X model" never takes real AI-model switching.
3. A sure typo is fixed; a less sure one is asked about and changes nothing;
   "yes" takes the one thing that was offered.
4. Typos are only ever guessed for faces and the glass look - never for a
   sentence that could delete, send or raise a card.
"""
from __future__ import annotations

import json

import _where

import jarvis_quick as Q
import jarvis_settings_registry as R

passed = failed = 0


def check(name, ok):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print(("ok    " if ok else "FAIL  ") + name)


def got(words, **kw):
    i = Q.match(words, **kw)
    return None if i is None else (i.name, i.f)


def face(fid):
    return ("settings_choice", {"key": "face", "value": fid})


def glass(value):
    return ("app_setting", {"key": "glass", "value": value})


# run_suites.py runs a COPY of backend/ with no face spec beside it, and the
# module's own repo fallback looks next to that copy. Read this repository's
# spec through _where.REPO instead.
if not R._face_rows():
    _SPEC = _where.REPO / "jarvis-desktop" / "src" / "jarvis-visual-spec.json"
    _ROWS = [{"id": str(f["id"]), "name": str(f.get("name") or f["id"])}
             for f in json.loads(_SPEC.read_text(encoding="utf-8"))["faces"]]
    R._faces_from_repo_spec = lambda: list(_ROWS)

FACE_ROWS = R._face_rows()
check("there is a list of faces to test", len(FACE_ROWS) >= 20)
for row in FACE_ROWS:
    fid, name = row["id"], row["name"].lower()
    for said in (f"load the {name} model", f"switch to the {name} face",
                 f"load the {name} atlas face model"):
        check(f"{said!r} is the {fid} face", got(said) == face(fid))

for said in ("load the dragon", "switch to the dragon", "change to the dragon model",
             "show me the dragon face", "change the face to the dragon model"):
    check(f"{said!r} is the dragon face", got(said) == face("dragon"))
check("a bare 'show me the dragon' is not a face change", got("show me the dragon") != face("dragon"))

# 2. Real AI models keep their own road.
check("an AI model tag still switches models",
      got("load qwen3:8b") == ("model_switch", {"model": "qwen3:8b"}))
for said in ("load the llama model", "switch to the qwen model", "load the gaming preset",
             "load the chat"):
    check(f"{said!r} is not a face", (got(said) or ("", {}))[0] != "settings_choice")
real = Q._resolve_model
Q._resolve_model = lambda name: "dragon:7b" if name == "dragon" else real(name)
try:
    i = Q.match("load the dragon model")
    check("a face that is also an installed model is asked about",
          i is not None and i.name == "face_look_ask" and len(i.f["say"]) == 2)
finally:
    Q._resolve_model = real

# 3. The glass look.
for said, value in (("turn on the glass widgets", "on"),
                    ("turn on the glass widgets with medium transparency", "medium"),
                    ("turn on glass with low transparency", "low"),
                    ("set glass transparency to high", "high"),
                    ("make the glass more transparent", "more"),
                    ("make the glass widgets less see-through", "less"),
                    ("tunr on glass look", "on"),
                    ("turn on teh glass look", "on"),
                    ("tunr off the glass look", "off")):
    check(f"{said!r} is glass {value}", got(said) == glass(value))
res = Q._run_app_setting(glass("medium")[1], None, None, "hud")
check("the answer names the strength and the way back",
      res.app_setting == {"key": "glass", "value": "medium"}
      and "medium transparency" in res.reply and "turn off the glass look" in res.reply)

# 4. Typos in face names.
for said in ("switch to the dragin face", "use the dargon face", "change face to dragin",
             "switch to the dragons face"):
    check(f"{said!r} is the dragon face", got(said) == face("dragon"))
for said in ("turn on glas", "switch to teh red pnda face", "turn on the grass widgets"):
    i = Q.match(said)
    res = None if i is None or i.name != "face_look_ask" else Q._run_face_look_ask(i.f)
    check(f"{said!r} asks first and changes nothing",
          res is not None and res.reply.startswith("Did you mean ")
          and res.app_setting is None and "Nothing has changed" in res.reply)
asked = Q._run_face_look_ask(Q.match("turn on the grass widgets").f).reply
check("'yes' takes the one thing offered", got("yes", said=asked) == glass("on"))
check("'yes' on its own does nothing", got("yes") is None)
check("'yes' after anything else does nothing",
      got("yes", said='Say "use the dragon face" to change it.') != face("dragon"))

# A short word one letter from a face name is not evidence of anything.
check("'load the car' is not the cat", (got("load the car") or ("", {}))[0] not in
      ("settings_choice", "face_look_ask"))
check("a face the PC lacks is still refused with the real list",
      (got("use the sausage face") or ("", {}))[0] == "settings_choice_bad")

# 5. Nothing else is ever guessed.
for said in ("delet the dragon", "send teh email", "delte my chats", "forgt what you learned",
             "intsall the dragon model", "tunr on the wake word", "tunr off app lock"):
    name = (got(said) or ("", {}))[0]
    check(f"{said!r} is not guessed at", name not in
          ("settings_choice", "face_look_ask", "app_setting"))

print(f"\n{passed} passed, {failed} failed")
raise SystemExit(1 if failed else 0)
