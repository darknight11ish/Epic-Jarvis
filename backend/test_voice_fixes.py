#!/usr/bin/env python3
"""test_voice_fixes.py - tap-to-fix for dictation (jarvis_voice_fixes.py).

No server, no model, no Credential Manager: a temp config folder and a test key.

Run: py -3 -B backend/test_voice_fixes.py   (with JARVIS_BACKEND cleared)
"""

import ast
import io
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

_CFG = tempfile.TemporaryDirectory(prefix="voice-fixes-")
os.environ["JARVIS_CONFIG_DIR"] = _CFG.name
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name

from _where import require_shipped  # noqa: E402

require_shipped("jarvis_voice_fixes.py")

import jarvis_voice_fixes as F  # noqa: E402

F.set_key_provider(lambda: b"k" * 32)

PASSED, FAILED = [], []


def check(name, condition, detail=""):
    (PASSED if condition else FAILED).append(name)
    print(f"ok   {name}" if condition else f"FAIL {name}  {detail}")


def fresh():
    p = Path(_CFG.name) / F.FILE_NAME
    if p.exists():
        p.unlink()


def rebuilt(lead, words):
    return lead + "".join(w["w"] + w["after"] for w in words)


def t_learning():
    fresh()
    F.record("cocoro", "Kokoro")
    check("one fix is not applied by itself", F.finish("open cocoro")[0] == "open cocoro")
    out = F.record("cocoro", "Kokoro")
    check("the same fix twice is", out["auto"] and F.finish("open cocoro")[0] == "open Kokoro")
    text, lead, words = F.finish("  Cocoro, then cocoroes and cocoro.")
    check("whole words only", text == "  Kokoro, then cocoroes and Kokoro.", text)
    check("the changed word says what was heard",
          [w["was"] for w in words if w["w"] == "Kokoro"] == ["Cocoro", "cocoro"], words)
    check("lead + words rebuild the text", rebuilt(lead, words) == text)
    check("changing it back forgets the fix", F.record("Kokoro", "cocoro")["undone"]
          and F.finish("open cocoro")[0] == "open cocoro")


def t_a_fix_of_several_words_is_one_row():
    fresh()
    F.record("newark", "New York", always=True)
    text, lead, words = F.finish("to newark today")
    check("a two-word fix is one row, so undo takes both back",
          [(w["w"], w["was"]) for w in words] == [("to", ""), ("New York", "newark"), ("today", "")]
          and rebuilt(lead, words) == text, words)


def t_refusals():
    fresh()
    for heard, meant in (("no", "yes"), ("yes", "guess"), ("stop", "shop"),
                         ("shop", "stop"), ("atlas", "at last"), ("do not", "donut")):
        check(f"refused: {heard} -> {meant}", not F.record(heard, meant)["ok"])
    check("empty and unchanged are refused",
          not F.record("", "x")["ok"] and not F.record("same", "same")["ok"])
    F.record("their", "there")
    F.record("their", "there")
    check("an ordinary word is never automatic", F.finish("their car")[0] == "their car")
    F.record("their", "there", always=True)
    check("unless the owner says always", F.finish("their car")[0] == "there car")


def t_change_of_mind():
    fresh()
    F.record("mabel", "Maple")
    F.record("mabel", "Maple")
    F.record("mabel", "Mable")
    check("a different choice stops the old one", F.finish("ask mabel")[0] == "ask mabel")


def t_suggestions_words_and_off():
    fresh()
    F.add_word("Kokoro")
    words = F.finish("open cocoro over there")[2]
    by = {w["w"]: w["suggest"] for w in words}
    check("an own word that sounds alike is offered", by["cocoro"][:1] == ["Kokoro"], by)
    check("same-sounding English words are offered", "their" in by["there"], by)
    check("never more than three", all(len(s) <= 3 for s in by.values()))
    F.record("cocoro", "Kokoro", always=True)
    F.set_enabled(False)
    check("off: nothing changed, no strip", F.finish("cocoro") == ("cocoro", "", []))
    F.set_enabled(True)
    check("forget a fix", F.forget(fix_id=F.view()["fixes"][0]["id"])["ok"]
          and not F.view()["fixes"])
    check("forget a word", F.forget(word="kokoro")["ok"] and not F.view()["words"])


def t_the_file():
    fresh()
    F.record("cocoro", "Kokoro")
    blob = (Path(_CFG.name) / F.FILE_NAME).read_bytes()
    check("kept encrypted", b"cocoro" not in blob and b"Kokoro" not in blob)
    F.set_key_provider(lambda: b"x" * 32)
    check("a wrong key: refused with words, dictation untouched",
          F.handle_get()[0] == 503 and F.finish("cocoro") == ("cocoro", "", [])
          and F.handle_post({"op": "add_word", "word": "Ayda"})[0] == 503)
    F.set_key_provider(lambda: b"k" * 32)
    check("and the list is still there", len(F.view()["fixes"]) == 1)


class _Handler:
    def __init__(self, path, body=b""):
        self.path, self.body, self.sent = path, body, None

    def _send(self, code, obj):
        self.sent = (code, obj)

    def do_GET(self):
        self._send(200, "original")

    def do_POST(self):
        self._send(200, "original")


def t_route():
    fresh()

    class H(_Handler):
        pass
    token = {"ok": False}
    F.install(H, origin_ok=lambda h: True, token_ok=lambda h: token["ok"],
              read_body=lambda h: h.body)
    h = H(F.PATH)
    h.do_GET()
    check("no token: refused", h.sent[0] == 401)
    token["ok"] = True
    h = H(F.PATH, json.dumps({"op": "fix", "heard": "cocoro", "meant": "Kokoro"}).encode())
    h.do_POST()
    check("POST records", h.sent[0] == 200 and h.sent[1]["times"] == 1, h.sent)
    for bad in (b"[]", b"{", b'{"op": "nope"}'):
        h = H(F.PATH, bad)
        h.do_POST()
        check(f"bad body {bad!r}: 400", h.sent[0] == 400, h.sent)
    h = H("/api/other")
    h.do_GET()
    check("other routes go to the original", h.sent == (200, "original"))


def t_speech_and_wiring():
    fresh()
    import jarvis_speech as S
    F.add_word("Kokoro")
    text, lead, words = S._tap_to_fix("open cocoro new line thanks")
    check("dictation: spoken layout, then one row per word",
          "\n" in text and rebuilt(lead, words) == text and words, repr(text))
    tree = ast.parse((HERE / "jarvis_speech.py").read_text(encoding="utf-8"))

    def fixes(node):
        return [c for c in ast.walk(node) if isinstance(c, ast.Call)
                and getattr(c.func, "id", "") == "_tap_to_fix"]

    # Plain and tidied dictation, and nothing else (talk-to-type never).
    dictate = ("source in _DICTATE_SOURCES", "source == SOURCE_DICTATE_POLISHED")
    under = [c for n in ast.walk(tree)
             if isinstance(n, ast.If) and ast.unparse(n.test) in dictate
             for stmt in n.body for c in fixes(stmt)]
    check("learned fixes are applied to dictation only",
          len(fixes(tree)) == 2 and len(under) == 2, f"{len(fixes(tree))} calls, {len(under)} under dictate")
    d = S.Heard(True, text="x").as_dict()
    check("the reply always has lead and words", d["lead"] == "" and d["words"] == [])
    check("the drop-in installs the route",
          "jarvis_voice_fixes.install(" in
          (HERE / "jarvis_answer_style.py").read_text(encoding="utf-8"))


for t in [v for k, v in list(globals().items()) if k.startswith("t_")]:
    t()
print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
