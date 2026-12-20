"""test_chat_fullness.py - how full is this chat (2026-12-13).

    py -3 backend/test_chat_fullness.py
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
_TMP = tempfile.mkdtemp(prefix="chat-fullness-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _TMP

import jarvis_chat_fullness as CF   # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print("FAIL", name, detail)


CF.fw = None
DESK = (ROOT / "jarvis-desktop/src/chat-history.js").read_text(encoding="utf-8")
KT = (ROOT / "jarvis-client/app/src/main/java/com/jarvis/client/net/ChatHistory.kt").read_text(
    encoding="utf-8")
KT_CF = (ROOT / "jarvis-client/app/src/main/java/com/jarvis/client/net/ChatFullness.kt")

# --- the limits are the apps' own --------------------------------------------
check("desktop MAX_EXCHANGES", f"export const MAX_EXCHANGES = {CF.MAX_EXCHANGES};" in DESK)
check("desktop MAX_CHARS", f"export const MAX_CHARS = {CF.MAX_CHARS};" in DESK)
check("phone MAX_EXCHANGES", f"const val MAX_EXCHANGES = {CF.MAX_EXCHANGES}" in KT)
check("phone MAX_CHARS", f"const val MAX_CHARS = {CF.MAX_CHARS:_}" in KT)

# --- the words are byte for byte in both apps ---------------------------------
KTX = KT_CF.read_text(encoding="utf-8") if KT_CF.exists() else ""
DCF = (ROOT / "jarvis-desktop/src/chat-fullness.js")
DJS = DCF.read_text(encoding="utf-8") if DCF.exists() else ""


def js_str(s):
    return json.dumps(s, ensure_ascii=False)


def kt_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$") + '"'


for name in ("SWITCH", "DETAIL", "LINE", "LINE_NEAR", "BUTTON", "SUMMARY_ASK",
             "SEED_QUESTION", "CARRIED"):
    val = getattr(CF, name)
    check(f"desktop has {name}", js_str(val) in DJS, val)
    flat = re.sub(r'"\s*\+\s*"', "", KTX)
    check(f"phone has {name}", kt_str(val) in flat, val)
for n in ("SHOW_AT", "NEAR_AT"):
    check(f"desktop {n}", f"export const {n} = {getattr(CF, n)};" in DJS)
    check(f"phone {n}", f"const val {n} = {getattr(CF, n)}" in KTX)

# --- "full" is the owner's own number (the owner's pick, 2026-12-20) -----------
import jarvis_limits as JL   # noqa: E402

row = JL.find(CF.LIMIT_KEY)
check("the limit row exists", row is not None)
check("the default is the row's own", row is not None and row.default == CF.DEFAULT_EXCHANGES,
      getattr(row, "default", None))
check("desktop DEFAULT_EXCHANGES", f"export const DEFAULT_EXCHANGES = {CF.DEFAULT_EXCHANGES};" in DJS)
check("phone DEFAULT_EXCHANGES", f"const val DEFAULT_EXCHANGES = {CF.DEFAULT_EXCHANGES}" in KTX)
check("unset reads the default", CF.exchanges_limit() == CF.DEFAULT_EXCHANGES, CF.exchanges_limit())
_real_value_of = JL.value_of
JL.value_of = lambda r: 10
check("the owner's 10 is the limit", CF.exchanges_limit() == 10 and CF.view()["max_exchanges"] == 10)
check("five of the owner's ten", CF.percent(5, 100) == 50)
JL.value_of = lambda r: 999
check("never past the apps' ceiling", CF.exchanges_limit() == CF.MAX_EXCHANGES)
JL.value_of = lambda r: (_ for _ in ()).throw(RuntimeError("damaged"))
check("an unreadable row reads the default", CF.exchanges_limit() == CF.DEFAULT_EXCHANGES)
JL.value_of = _real_value_of

# --- percent and line ----------------------------------------------------------
check("empty", CF.percent(0, 0) == 0)
check("five of ten", CF.percent(5, 100, limit=10) == 50)
check("fifteen of thirty", CF.percent(15, 100, limit=30) == 50)
check("chars win", CF.percent(1, 90000, limit=30) == 50)
check("capped", CF.percent(60, 999999, limit=30) == 100)
check("no line under half", CF.line(49) is None)
check("line at half", CF.line(50) == "This chat is about 50% full.")
check("near line", CF.line(80).endswith("forgetting how it began."))

# --- measuring a request's messages ------------------------------------------------
msgs = [{"role": "system", "content": "x" * 5000},
        {"role": "user", "content": "a" * 100},
        {"role": "assistant", "content": "b" * 200},
        {"role": "user", "content": [{"type": "text", "text": "c" * 50},
                                     {"type": "image_url", "image_url": {"url": "data:"}}]},
        {"role": "assistant", "content": "d" * 50},
        {"role": "user", "content": "how full is this chat"}]
check("measure", CF.measure(msgs) == (2, 400), CF.measure(msgs))
check("measure none", CF.measure(None) == (0, 0))
check("just started", "only just started" in CF.answer([{"role": "user", "content": "hi"}]))
one = CF.answer(msgs[:3] + [{"role": "user", "content": "q"}])
check("one pair words", "the one earlier question and answer" in one, one)
two = CF.answer(msgs)
check("two pairs words", "the last 2 questions and answers" in two and "7% full" in two, two)
check("no button under near", CF.BUTTON not in two)
big = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a" * 160000},
       {"role": "user", "content": "q"}]
check("button near", CF.BUTTON in CF.answer(big))

# --- the switch -------------------------------------------------------------------
check("on by default", CF.enabled() is True)
Path(_TMP, CF.FILE_NAME).write_text("{broken", encoding="utf-8")
check("damaged reads on", CF.enabled() is True)
out = CF.set_enabled(False)
check("off", CF.enabled() is False and out["enabled"] is False and "no longer" in out["said"])
code, v = CF.handle_get()
check("get", code == 200 and v["enabled"] is False and v["max_exchanges"] == CF.DEFAULT_EXCHANGES)
code, v = CF.handle_post({"enabled": True})
check("post on", code == 200 and v["enabled"] is True and CF.enabled())
for bad in (None, {}, {"enabled": "yes"}, {"enabled": True, "x": 1}, [True]):
    code, v = CF.handle_post(bad)
    check(f"post refuses {bad!r}", code == 400 and v["ok"] is False)

# --- chat and Atlas Live phrases ----------------------------------------------------
import jarvis_quick as Q   # noqa: E402

for said in ("how full is this chat", "How full is this chat?", "how long is this conversation getting",
             "how much room is left in this chat", "how much space is there in our chat",
             "is this chat getting full", "is this conversation too long",
             "how much of this chat do you remember", "Atlas, how full is the chat?"):
    it = Q._match(said, 0.0)
    check(f"asks: {said}", it is not None and it.name == "chat_fullness", it and it.name)
for said in ("how full is my drive", "how full is the C drive", "is the chat app open",
             "how long is the meeting"):
    it = Q._match(said, 0.0)
    check(f"not ours: {said}", it is None or it.name != "chat_fullness", it and it.name)
r = Q.run(Q.Intent("chat_fullness"), None, 0.0, messages=msgs)
check("run answers from messages", "7% full" in r.reply, r.reply)
check("read only", "chat_fullness" in Q.READ_ONLY_INTENTS)
check("change by asking", "chat_fullness_line" in Q.CHANGE_BY_ASKING)

import jarvis_settings_registry as R   # noqa: E402

b = [x for x in R.BOOL_SETTINGS if x.key == "chat_fullness_line"]
check("bool setting", len(b) == 1 and b[0].section == "chat-fullness")
o = b[0].set(False)
check("registry off", o.ok and CF.enabled() is False, o)
o = b[0].set(True)
check("registry on", o.ok and CF.enabled() is True, o)

print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
