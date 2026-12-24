#!/usr/bin/env python3
"""An everyday correction made at once, its Undo, and the everyday sentences
about memory (jarvis_memory_fix.py; the owner's "act, then show me", 2026-12-22).

    python3 -B backend/test_memory_fix.py

Real store, real learner, real chat registry (test_auto_learn's World). Proves
that only a plain, sure correction skips the card, that nothing is deleted, that
Undo puts everything back or does nothing, and that ordinary talk is left alone.
"""
import json
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_memory_fix.py")
import test_auto_learn as T  # noqa: E402
import jarvis_auto_learn as A  # noqa: E402
import jarvis_memory as M  # noqa: E402
import jarvis_memory_fix as F  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILS = [], []


def check(label, ok, detail=""):
    print(("ok    " if ok else "      FAIL ") + label + ("" if ok or not detail else f"  {detail}"))
    (PASSED if ok else FAILS).append(label)


class W(T.World):
    def __enter__(self):
        return self

    def __exit__(self, *_a):
        self.done()

    def current(self):
        return sorted(r["text"] for r in self.store.current_facts(50, topics="all"))


def world(*facts):
    w = W()
    return w, [w.store.add(f, source="auto") for f in facts]


# ---- what is corrected at once ----
for old, said, new in (
        ("The owner lives in York", "I live in Leeds now", "The owner lives in Leeds"),
        ("The owner's sister is called Priya", "that's wrong, my sister is called Anna",
         "The owner's sister is called Anna"),
        ("The owner's sister is called Priya", "No. My sister is called Anna",
         "The owner's sister is called Anna"),
        ("The owner's car is a Fiesta", "my new car is a Golf", "The owner's car is a Golf")):
    w, (oid,) = world(old)
    with w:
        w.say(said)
        res = w.learn([new])
        row = w.fact(oid)
        check(f"{said!r}: corrected without a card", T.saved(res) and w.current() == [new],
              (res, w.current()))
        check("... the old fact is history, not gone", row["text"] == old
              and row["valid_to"] is not None and res["saved"] and row["retired_by"] == res["saved"][0])
        listed = A.list_auto(store=w.store)["facts"][0]
        check("... the list says what it replaced, with Undo",
              listed.get("replaced") == {"id": oid, "text": old, "undo": True}, listed)
        used = M.used_view([res["saved"][0]], w.store)["facts"][0]
        check("... and so does the note under an answer",
              (used.get("replaced") or {}).get("text") == old, used)

w, (oid,) = world("The owner lives in York")
with w:
    w.say("I live in Leeds now")
    res = w.learn([{"text": "The owner lives in Leeds", "replaces": "The owner lives in York",
                    "replaces_id": oid}])
    check("a correction the model marked itself is made at once too", T.saved(res), res)
w, (oid,) = world("The owner lives in York")
with w:
    q, res = T._remember(w, "Remember: I live in Leeds now")
    check("'Remember: I live in Leeds now' too", T.saved(res) and w.current() == ["I live in Leeds now"],
          (res, w.current()))
w, (oid,) = world("The owner lives in York")
with w:
    w.say("I moved to Leeds, no wait, I live in Hull now")
    res = w.learn(["The owner lives in Leeds", "The owner lives in Hull"])
    check("two in one message never leave two homes current", len(w.current()) == 1, w.current())


# ---- what still asks ----
def asks(label, facts, said, new, prepare=None):
    w, ids = world(*facts)
    with w:
        if prepare:
            prepare(w, ids)
        w.say(said)
        res = w.learn([new])
        check(f"still a card: {label}", res["cards"] and not res["saved"]
              and all(w.fact(i)["valid_to"] is None for i in ids), (res, w.current()))
        with closing(w.store._connect()) as c:
            named = c.execute("SELECT replaces_id FROM proposals ORDER BY id DESC").fetchone()[0]
        return named


asks("nothing says it changed", ["The owner's sister is called Priya"],
     "my sister is called Anna", "The owner's sister is called Anna")
asks("two saved facts fit", ["The owner lives in York", "The owner lives in Hull"],
     "I live in Leeds now", "The owner lives in Leeds")
asks("the old one says a second thing", ["The owner lives in York with Sam"],
     "I live in Leeds now", "The owner lives in Leeds")
asks("a wider way of saying it", ["The owner lives in Leeds city centre"],
     "I live in Leeds now", "The owner lives in Leeds")
asks("'in a flat' is not a new town", ["The owner lives in Leeds"],
     "I live in a small flat now", "The owner lives in a small flat")
asks("a second sister, not a new name", ["The owner's sister is called Priya"],
     "my sister Anna now lives in Hull", "The owner's sister is called Anna")
asks("the old one is pinned", ["The owner lives in York"], "I live in Leeds now",
     "The owner lives in Leeds", lambda w, ids: w.store.pin(ids[0]))


def _mark(w, ids):
    with closing(w.store._connect()) as c:
        M._set_meta(c, ids[0], sensitive="health")


named = asks("the old one is sensitive", ["The owner lives in York"], "I live in Leeds now",
             "The owner lives in Leeds", _mark)
check("... and the card names the fact it would replace", bool(named), named)
w, (oid,) = world("The owner lives in York")
with w:
    w.say("look this up, I live in Leeds now", tools=True)
    res = w.learn(["The owner lives in Leeds"])
    check("still a card: a turn that read outside text", res["cards"] and not res["saved"], res)
w, (oid,) = world("The owner's sister is called Priya")
with w:
    w.say("No, turn the other lamp on")
    w.say("my sister is called Anna")
    res = w.learn(["The owner's sister is called Anna"])
    check("still a card: the 'no' was about something else", res["cards"] and not res["saved"], res)
# The learner's model can misread. None of these says where the owner lives now.
for said in ("I'm in Leeds now for a meeting", "I wish I lived in Leeds now", "should I live in Leeds now?",
             "I no longer live in Leeds", "I used to live in Leeds", "my brother now lives in Leeds",
             "I might move to Leeds and live there now", "if I lived in Leeds now I would cycle",
             "in the story I live in Leeds now", "Sam said I live in Leeds now",
             "My brother thinks I live in Leeds now", "write a poem: I live in Leeds now"):
    w, (oid,) = world("The owner lives in York")
    with w:
        w.say(said)
        w.learn(["The owner lives in Leeds"])
        check(f"{said!r}: York stays", w.fact(oid)["valid_to"] is None, w.current())
w, (oid,) = world("The owner lives in York")
with w:
    A.set_auto(False)
    w.say("I live in Leeds now")
    res = w.learn(["The owner lives in Leeds"])
    check("still a card: automatic learning is off", res["cards"] and not res["saved"], res)
    A.set_auto(True)


w, (oid,) = world("The owner lives in York")
with w:
    A._save(auto_paraphrase=True)
    w.say("we are settled in Leeds now, Yorkshire")
    res = w.learn(["The owner lives in Leeds"])
    check("still a card: Atlas's own rewording never replaces a fact by itself",
          res["cards"] and not res["saved"] and w.current() == ["The owner lives in York"], res)
    A._save(auto_paraphrase=False)

# ---- Undo ----
def corrected():
    w, (oid,) = world("The owner lives in York")
    w.say("I live in Leeds now")
    return w, oid, w.learn(["The owner lives in Leeds"])["saved"][0]


w, oid, nid = corrected()
with w:
    before = dict(w.fact(oid))
    code, out = M.handle_feedback({"id": nid, "kind": "undo_correction"})
    old = w.fact(oid)
    check("undo: the old fact is back, exactly in use", code == 200 and out["restored"] == oid
          and w.current() == ["The owner lives in York"]
          and old["retired_at"] is None and old["retired_by"] is None, (code, out, w.current()))
    check("... search finds it again", any(h["id"] == oid for h in w.store.search("where do I live", k=5)))
    check("... the new one is kept as history", w.fact(nid)["text"] == "The owner lives in Leeds")
    check("... the reply carries no fact's words", "York" not in json.dumps(out)
          and "Leeds" not in json.dumps(out))
    code, out = M.handle_feedback({"id": nid, "kind": "undo_correction"})
    check("a second undo does nothing", code == 409 and w.current() == ["The owner lives in York"])
    res = w.learn(["The owner lives in Leeds"])
    check("the same old message does not teach it again", not res["saved"], res)

for label, change in (
        ("the old fact was erased", lambda w, o, n: w.store.erase(o)),
        ("the new fact was edited", lambda w, o, n: w.store.edit(n, "The owner lives in Leeds, Yorkshire")),
        ("the new fact was forgotten", lambda w, o, n: w.store.retire(n))):
    w, oid, nid = corrected()
    with w:
        change(w, oid, nid)
        was = w.current()
        code, _out = M.handle_feedback({"id": nid, "kind": "undo_correction"})
        check(f"undo refuses once {label}", code == 409 and w.current() == was, (code, w.current()))
w, oid, nid = corrected()
with w:
    w.store.erase(oid)
    row = A.list_auto(store=w.store)["facts"][0]
    check("an erased old fact's words are gone from the note too", "York" not in json.dumps(row), row)
w, (fid,) = world("The owner likes jazz")
with w:
    check("undo on a fact that corrected nothing", M.handle_feedback(
        {"id": fid, "kind": "undo_correction"})[0] == 409)
    check("undo on no such fact", M.handle_feedback({"id": 999, "kind": "undo_correction"})[0] == 404)
    check("undo takes an id and nothing else", M.handle_feedback(
        {"id": fid, "kind": "undo_correction", "on": True})[0] == 400)

# ---- everyday sentences ----
for said, act in (
        ("What do you know about me?", "about"), ("Atlas, tell me what you know about me", "about"),
        ("what did you just save", "last"), ("did you change a memory", "last"),
        ("undo that correction", "undo"), ("undo that memory", "undo"),
        ("delete that memory", "which"), ("forget that memory", "which"),
        ("turn off learning", "off"), ("stop learning about me", "off"),
        ("turn learning off", "off"), ("turn on learning", "on"),
        ("don't bring up my ex", "quiet"), ("stop mentioning my ex", "quiet"),
        ("Don\u2019t bring my ex up again", "quiet"), ("you can mention my ex again", "loud")):
    got = Q.match(said)
    check(f"{said!r} -> {act}", got is not None and got.name == "memory_talk"
          and got.f["act"] == act, got)
for said in ("undo that", "turn off the lights", "turn off", "stop", "forget that I like jazz",
             "what do you know about Leeds", "I am learning Kotlin", "stop the timer",
             "don't mention the war in my essay", "don't remember", "remember my sister is Anna",
             "help me stop learning bad habits", "don't mention my name", "don't remember anything",
             "stop learning French", "never talk about my job", "what did you learn about me this week"):
    got = Q.match(said)
    check(f"{said!r} is left alone", got is None or got.name != "memory_talk", got)


def ask(said, chat="c1"):
    return Q.run(Q.match(said), None, 0.0, chat)


w, ids = world("The owner lives in York", "The owner's sister is called Priya", "The owner likes jazz",
               "The owner takes insulin every morning", "The owner's ex is called Sam")
with w:
    r = ask("what do you know about me?")
    check("the summary groups what is saved", "York" in r.reply and "**People and pets**" in r.reply, r.reply)
    check("... counts sensitive facts and never says them", "insulin" not in r.reply
          and "sensitive" in r.reply, r.reply)
    check("... and is marked private", r.private is True)
    r = ask("don't bring up my ex")
    row = M._meta_dict(w.fact(ids[4])["meta"])
    check("'don't bring up my ex' keeps that one quiet", row.get("quiet") is True
          and "Nothing was deleted" in r.reply, (row, r.reply))
    check("... and only that one", not M._meta_dict(w.fact(ids[1])["meta"]).get("quiet"))
    check("... then the summary leaves it out", "Sam" not in ask("what do you know about me?").reply)
    ask("you can mention my ex again")
    check("... and it can be allowed again", not M._meta_dict(w.fact(ids[4])["meta"]).get("quiet"))
    check("nothing saved about it: ordinary chat", ask("don't bring up my accountant") is None)
    r = ask("delete that memory")
    check("'delete that memory' asks which, and deletes nothing", r.choices
          and len(w.current()) == 5, r.reply)
    r = ask("turn off learning")
    check("'turn off learning' turns it off at once", A.settings()["auto"] is False, r.reply)
    check("undo with nothing to undo says so", "no memory correction" in ask("undo that correction").reply)
w, oid, nid = corrected()
with w:
    check("'what did you just save' says what it was", "was: The owner lives in York"
          in ask("what did you just save").reply)
    r = ask("undo that correction")
    check("'undo that correction' puts it back", w.current() == ["The owner lives in York"], r.reply)

# ---- a state is not a new thing ----
for old, said, new in (
        ("The owner's car is a Fiesta", "my car is broken now", "The owner's car is broken"),
        ("The owner's phone is a Pixel 9", "my phone is dead now", "The owner's phone is dead"),
        ("The owner works at Acme", "I work at home now", "The owner works at home"),
        ("The owner lives in York", "I live in constant chaos now", "The owner lives in constant chaos")):
    asks(f"{said!r} says how it is, not what it is", [old], said, new)
w, _ids = world("The owner's favourite colour is blue")
with w:
    w.say("my favourite colour is green now")
    check("a favourite needs no capital", T.saved(w.learn(["The owner's favourite colour is green"])))


# ---- in ordinary chat, with no wait and no model ----
import jarvis_intake as I  # noqa: E402


def now(w, said, on=True, **kw):
    """What the PC does right after an answer: no learning pass has run."""
    msgs = w.say(said, **kw)
    return A.after_remember(I.remember_from_turn(msgs, extract=w.x), msgs,
                            conversation_id=T.CID, learning_on=on, extract=w.x)


def later(w):
    """What the learner's model would be shown when its wait is over."""
    seen = []
    w.x.propose = lambda messages, llm, source: llm("read these") and []
    I.propose(w.x, I.owner_turns(w.history, "owner"), lambda p: seen.append(p) or "[]",
              store=w.store)
    return seen


for old, said, new in (
        ("The owner lives in York", "I live in Leeds now", "The owner lives in Leeds"),
        ("The owner lives in York", "Actually, I now live in Hull.", "The owner lives in Hull"),
        ("The owner lives in York", "No, that's wrong. I live in Leeds", "The owner lives in Leeds"),
        ("The owner works at Acme", "I work at Globex now", "The owner works at Globex"),
        ("The owner's car is a Fiesta", "my new car is a Golf", "The owner's car is a Golf"),
        ("The owner's sister is called Priya", "that\u2019s wrong, my sister is called Anna",
         "The owner's sister is called Anna")):
    w, (oid,) = world(old)
    with w:
        res = now(w, said)
        check(f"{said!r}: corrected at once, no learning pass", T.saved(res) and w.current() == [new],
              (res, w.current()))
        check("... the apps are told", any(k == "memory_saved" for k, _d in w.events), w.events)
        check("... the learner does not read it again", later(w) == [])
        check("... and Undo works", F.undo_last(w.store)[1] and w.current() == [old], w.current())
        check("... and the learner does not put it back", later(w) == [] and w.current() == [old])
        res = now(w, said)
        check("... said again after an Undo, it asks", res["cards"] and w.current() == [old],
              (res, w.current()))

for label, said in (
        ("a question", "do I live in Leeds now?"), ("somebody else's words", "Sam said I live in Leeds now"),
        ("a temporary place", "I live in Leeds for now"), ("a plan", "I live in Leeds next week now"),
        ("nothing changed", "I live in Leeds"), ("a state", "I live in chaos now"),
        ("two things at once", "I live in Leeds now and my car is a Golf"),
        ("more was asked", "I live in Leeds now. What is the weather there?"),
        ("a different slot", "my new car is a Golf"), ("a story", "in my novel I live in Leeds now"),
        ("not any more", "I live in York no more now"), ("no name", "I live there now")):
    w, _ids = world("The owner lives in York")
    with w:
        res = now(w, said)
        check(f"waits for the learner: {label}", not res["saved"] and not res["cards"]
              and w.current() == ["The owner lives in York"] and not F.was_taken(said),
              (res, w.current()))
        check("... which still reads it", len(later(w)) == 1)

w, _ids = world("The owner lives in York")
with w:
    check("nothing at once while learning is off", not now(w, "I live in Leeds now", on=False)["saved"])
w, _ids = world("The owner lives in York")
with w:
    now(w, "let's play a game, pretend you are a wizard")
    check("nothing from a game", not now(w, "I live in Leeds now")["saved"])
for label, kw in (("pasted words", {"prov": "pasted"}), ("after reading outside text", {"tools": True})):
    w, _ids = world("The owner lives in York")
    with w:
        res = now(w, "I live in Leeds now", **kw)
        check(f"never saved without asking: {label}", not res["saved"]
              and w.current() == ["The owner lives in York"], res)
w, ids = world("The owner lives in York")
with w:
    w.store.pin(ids[0])
    check("a pinned fact waits", not now(w, "I live in Leeds now")["saved"])
w, _ids = world("The owner lives in York")
with w:
    msgs = w.say("I live in Leeds now")
    msgs.append({"role": "assistant", "content": "ok"})
    check("only the newest message counts", F.quick(msgs, conversation_id=T.CID, extract=w.x) is None)

print(f"\n{len(PASSED)} passed, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
