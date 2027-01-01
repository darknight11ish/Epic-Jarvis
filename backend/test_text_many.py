"""One text to many people: the PC's half (jarvis_text_many.py, 2026-12-31).

    python -B backend/test_text_many.py

Nothing is ever sent: the phone is a fake that only answers. Made-up words only.
"""
import json
import os
import shutil
import sys
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
TMP = Path(tempfile.mkdtemp(prefix="text-many-"))
os.environ["JARVIS_CONFIG_DIR"] = os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "config")
from _where import BACKEND               # noqa: E402

sys.path.insert(0, str(BACKEND))
import jarvis_agent as A                 # noqa: E402
import jarvis_handsfree as HF            # noqa: E402
import jarvis_text_many as M             # noqa: E402

FAILED = []


def check(name, ok):
    print(("ok    " if ok else "FAIL  ") + name)
    if not ok:
        FAILED.append(name)


READY = lambda: (True, "")               # noqa: E731
NOT_PAUSED = lambda: {"skip": ["Dee"], "paused": False}   # noqa: E731


def refuses(args, **kw):
    try:
        M.prepare(args, phone=kw.get("phone", READY), texts=kw.get("texts", NOT_PAUSED))
    except M.Refused as exc:
        return str(exc)
    return ""


def words():
    check("no words, no request", refuses({}) and refuses({"text": "  "}))
    check("too long is refused", "too long" in refuses({"text": "a" * (M.MAX_TEXT + 1)}))
    for days in (0, 32, "x", True):
        check(f"days {days!r} is refused", bool(refuses({"text": "hi", "days": days})))
    check("no phone, no request", "No phone" in refuses(
        {"text": "hi"}, phone=lambda: (False, "No phone is paired. Nothing was sent.")))
    check("stop reading my texts is kept",
          "stop reading" in refuses({"text": "hi"}, texts=lambda: {"paused": True}))
    state, card = M.prepare({"text": "Happy New Year"}, phone=READY, texts=NOT_PAUSED)
    check("seven days unless said, with the skip list",
          state["days"] == 7 and state["skip"] == ["Dee"] and state["id"].startswith("tm-"))
    check("the exact words are kept", "Happy New Year" in card)


def answering(receipt, **extra):
    sent = []

    def publish(kind, data):
        sent.append((kind, data))
        threading.Thread(target=lambda: HF.phone_result(
            dict({"id": data["id"], "receipt": receipt}, **extra))).start()
    return sent, publish


def round_trip():
    state, _ = M.prepare({"text": "Happy New Year"}, phone=READY, texts=NOT_PAUSED)
    sent, publish = answering(M.SHOWN, count=3)
    got = M.send(state, publish=publish, wait=5)
    kind, data = sent[0]
    check("the event carries words, days and limit, never a name or number",
          kind == M.EVENT and set(data) == {"id", "days", "text", "limit", "skip", "expires"}
          and data["limit"] == M.MAX_PEOPLE)
    check("asked, never sent", got["ok"] and got["sent"] is False and "3 people" in got["said"])
    code, body = HF.phone_result({"id": state["id"], "receipt": M.DONE, "sent": 2, "failed": 1})
    check("the phone's counts are said once",
          code == 200 and "2 people" in body["say"] and "1 failed" in body["say"])
    check("and only once", HF.phone_result(
        {"id": state["id"], "receipt": M.DONE, "sent": 2})[0] == 409)
    check("an id never handed out is refused",
          M.result({"id": "tm-nope", "receipt": M.DONE})[0] == 409)

    state, _ = M.prepare({"text": "hi"}, phone=READY, texts=NOT_PAUSED)
    _s, publish = answering(M.REFUSED, why="Reading texts is switched off on your phone.")
    got = M.send(state, publish=publish, wait=5)
    check("the phone's reason comes back", not got["ok"] and "switched off" in got["error"])

    state, _ = M.prepare({"text": "hi"}, phone=READY, texts=NOT_PAUSED)
    got = M.send(state, publish=lambda *a: None, wait=0.01)
    check("a silent phone is said as not answered", got["ok"] and "not answered" in got["said"])


class Out:
    gone = False

    def set_status(self, status):
        pass

    def card_answered(self, verdict):
        return None


def drive(watch, steps=None):
    cards, convo = [], []
    steps = [] if steps is None else steps

    def gate(action, detail, prompt):
        cards.append(action)
        raise AssertionError("no card on the PC")

    A._one_call({"id": "1", "function": {"name": "send_text_to_many",
                                         "arguments": json.dumps({"text": "hi"})}},
                ["send_text_to_many"], convo, steps, gate, None, Out(),
                lambda *a, **k: None, watch=watch)
    return cards, json.loads(convo[0]["content"]), steps


def through_the_agent():
    calls = []
    M.prepare, M.send = (lambda a: ({"id": "tm-x", "text": a["text"]}, ""),
                         lambda s: calls.append(s) or {"ok": True, "sent": False})
    cards, sent, steps = drive(A._TurnWatch())
    check("no card on the PC: the phone holds it", not cards and sent.get("ok") and len(calls) == 1)
    _c, again, _s = drive(A._TurnWatch(), steps)
    check("one list a turn", not again.get("ok") and len(calls) == 1)
    for label, setup in (("read a web page", lambda w: w.read.update({"web_search": 1})),
                         ("tainted chat", lambda w: setattr(w, "tainted", True)),
                         ("pasted words", lambda w: setattr(w, "provenance", "pasted")),
                         ("app context", lambda w: setattr(w, "app_context", True))):
        watch = A._TurnWatch()
        setup(watch)
        _c, got, _s = drive(watch)
        check(f"refused after {label}", not got.get("ok") and len(calls) == 1)
    check("offered on its own, not in hands-free's switch", "send_text_to_many" in A.TOOLS)
    import jarvis_preapproval as PRE
    check("never on the pre-approval list", "send_text_to_many" not in json.dumps(
        [str(v) for v in vars(PRE).values() if isinstance(v, (set, frozenset, tuple, list, dict))]))


def main():
    try:
        words()
        round_trip()
        through_the_agent()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
