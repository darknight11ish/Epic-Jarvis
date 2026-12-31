"""test_live_untrained.py - Atlas Live with no trained voice.

    python3 backend/test_live_untrained.py

THE OWNER'S PICKS (2026-12-30): a switch, off until he turns it on (with a
card); a reminder to train at first use, then at most weekly while the PC
keeps running (its cadence is in memory only; only "Don't remind me" is
saved); started by
button, never "Hey Atlas"; on the phone only while unlocked; private answers on
screen, not read aloud; nothing to the cloud; web searches and lights ask on a
card first; timers, reminders and to-dos by voice work. Anyone near the
microphone, a TV too, may be speaking, so nothing else may act.

What it proves, with a real jarvis_voice and NO enrolled print: the switch and
its card (adding no audit events); every start rule; that its clips are
unverified and nothing private is read aloud; that the chat turn is temporary,
off the cloud and carries no earlier answers; what the fast path and the
model's tools may and may not do; that cards cannot be answered by voice; the
phone's lock; the reminder (in-session only, with only the off choice saved).
No network, no model, no microphone.
"""
import json
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))
require_shipped("jarvis_speech.py", "jarvis_live.py", "jarvis_agent.py",
                "jarvis_private_chat.py", "rebuilt/jarvis_voice.py")

import jarvis_live as L  # noqa: E402
import jarvis_private_chat as PC  # noqa: E402
import jarvis_speech as S  # noqa: E402
import jarvis_voice as V  # noqa: E402
import jarvis_wakeword as W  # noqa: E402
import jarvis_agent as A  # noqa: E402
import jarvis_handsfree as H  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as SCH  # noqa: E402
import test_voice_strict as T  # noqa: E402

FAILED, PASSED = [], []
NOW = [1800000000.0]


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" +
          (f"\n        {detail}" if detail and not cond else ""))


def engine(**over):
    kw = dict(clock=lambda: NOW[0], wall=lambda: NOW[0], run_loop=False,
              publish=lambda k, d: None, cards_waiting=lambda: [],
              windows_locked=lambda: False, power_mode=lambda: "active",
              warm=lambda: None, warm_ready=lambda: True,
              voice_ready=L._default_voice_ready, untrained_ok=L._default_untrained)
    kw.update(over)
    return L.Live(**kw)


class World:
    """No print, a fresh config folder, a speech-to-text that says `words`."""

    def __enter__(self):
        self.tmp = T.Temp().__enter__()
        self.words = "what time is it"
        self.checks = []
        self.noted = []
        self.audits = []
        real_verify = V.verify

        def verify(*a, **k):
            self.checks.append(1)
            return real_verify(*a, **k)

        conf = Path(tempfile.mkdtemp(prefix="jarvis-untrained-"))
        self.engine = engine()
        self.patches = [
            mock.patch.object(L, "_config_dir", lambda: conf),
            mock.patch.object(L, "ENGINE", self.engine),
            mock.patch.object(V, "verify", verify),
            mock.patch.object(S, "_speech_span", return_value="skip"),
            mock.patch.object(S, "_stt_engine", return_value=object()),
            mock.patch.object(S, "_transcribe", lambda *a, **k: self.words),
            mock.patch.object(S, "_note_for_history",
                              lambda *a, **k: self.noted.append(a)),
            mock.patch.object(W, "spot_stop",
                              return_value=W.Spot(True, heard=False, score=0.0)),
            mock.patch.object(L, "_audit", lambda event, detail: self.audits.append(
                (event, detail))),
            # A fresh World starts like a fresh process: the reminder's
            # in-memory cadence is empty, and only the config file is shared.
            mock.patch.object(L, "_REMINDER_SHOWN", {"last": 0.0, "n": 0}),
        ]
        for p in self.patches:
            p.start()
        L.forget_unverified()
        L._save_untrained(True)
        self.sched = SCH.Scheduler(conf / "s.db", tier_of=lambda a: "auto",
                                   gate=lambda *a: None, spawn=lambda fn: None,
                                   publish=lambda k, d: None)
        return self

    def __exit__(self, *a):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.__exit__()

    def hear(self, seconds=2.5, words=None, mic="phone"):
        if words is not None:
            self.words = words
        return S.hear(T._clip("stranger", seconds), source="live", mic=mic).as_dict()


def body(text, **extra):
    msg = {"role": "user", "content": text, "provenance": "voice", "live": True}
    msg.update(extra)
    return {"messages": [msg], "conversation_id": "abcdefgh1234"}


def t_starting():
    with World() as w:
        e = w.engine
        out = e.start("desktop")
        check("no voice trained: Live starts on the PC from a button", out["ok"], out)
        st = e.status()
        check("...and the sign says so, with the first reminder",
              st["untrained"] is True and st["untrained_words"] == L.UNTRAINED_WORDS
              and st["reminder"] == L.VOICE_REMINDERS[0], st)
        starts = [d for ev, d in w.audits
                  if ev == "voice.live" and d.get("did") == "start"]
        check("...and an untrained start adds no new audit field",
              len(starts) == 1 and "untrained" not in starts[0],
              starts[0] if starts else None)
        e.stop()
        check("by voice: still needs a trained voice",
              e.start("desktop", by="voice")["needs"] == "voice")
        for locked in (True, None):
            out = e.start("phone", locked=locked)
            check(f"phone, locked={locked}: refused until unlocked",
                  out == {"ok": False, "error": L.UNTRAINED_NEEDS_UNLOCK, "needs": "unlock"}, out)
        check("phone, unlocked: starts", e.start("phone", locked=False)["ok"])
        e.stop()
        with mock.patch.object(V, "_cfg", lambda k, d=None: False if k == "enabled" else d):
            check("voice check switched off: refused", e.start("desktop")["needs"] == "voice")
        with mock.patch.object(V, "_cfg", lambda k, d=None: "broad" if k == "mode" else d):
            check("'anyone' mode: refused", e.start("desktop")["needs"] == "voice")
        ready = L.readiness("phone", voice_ready=L._default_voice_ready,
                            untrained_ok=L._default_untrained)
        row = next(r for r in ready["checks"] if r["check"] == "voice")
        check("the readiness row passes and says anyone can talk to it",
              row["ok"] is True and row["words"] == L.UNTRAINED_WORDS, row)


def t_trained_is_unchanged():
    with World() as w:
        V.enroll(["a", "b", "c"], embedder=T.Table("sherpa-onnx:357a834f702b",
                                                   {"a": T.OWNER, "b": T.OWNER, "c": T.OWNER}))
        with mock.patch.object(V, "speaker_model_path", lambda: Path(__file__)):
            out = w.engine.start("desktop")
        check("a trained device: an ordinary session, no sign, no reminder",
              out["ok"] and w.engine.status()["untrained"] is False
              and w.engine.status()["reminder"] is None, out)
        check("...which still checks the first sentence",
              w.engine.trust_decision("desktop", 2.5)["action"] == "check")


def t_clips():
    with World() as w:
        w.engine.start("phone", locked=False)
        h = w.hear(words="read me my last email")
        check("an untrained clip: words used, no voice check run",
              h["ok"] and h["text"] == "read me my last email" and w.checks == [], h)
        check("...marked unverified, nothing private or remembered aloud",
              h["unverified_voice"] is True and h["mode"] == "untrained"
              and not (h["private_aloud"] or h["memory_aloud"] or h["sensitive_aloud"]
                       or h["screen_aloud"]), h)
        check("...and never noted as a checked voice", w.noted == [], w.noted)
        h = w.hear(seconds=0.9, words="yes")
        check("a short clip is heard too (there is nothing to check)", h["ok"], h)
        h = w.hear(words="in the background, find me a flight")
        check("no background errand from an unchecked voice", not h["live_errand"], h)


def t_the_switch():
    with World() as w:
        before = len(w.audits)
        L._save_untrained(False)
        check("off by default wording", L.untrained_status()["on"] is False)
        out = w.engine.start("desktop")
        check("switch off: Live still needs a trained voice", out["needs"] == "voice", out)

        class V_:
            def __init__(self, allowed, tier, outcome):
                self.allowed, self.tier, self.outcome = allowed, tier, outcome

        asked, held = [], []

        def gate(action, detail, prompt):
            asked.append((action, detail["text"]))
            return V_(True, "ask", "approved")

        code, out = L.request_untrained({"enabled": True}, gate=gate,
                                        tier_of=lambda a: "ask", spawn=held.append)
        check("turning it on waits on one card, nothing saved yet",
              code == 202 and out["waiting"] and L.untrained_setting() is False, out)
        held.pop()()
        check("...approved: it is on, and the card said what it risks",
              L.untrained_setting() is True and "TV" in asked[0][1], asked)
        check("...then Live starts", w.engine.start("desktop")["ok"])
        code, out = L.request_untrained({"enabled": False})
        check("off is at once, with no card, and ends the untrained session",
              code == 200 and L.untrained_setting() is False
              and not w.engine.status()["on"] and len(asked) == 1, w.engine.status())
        L.request_untrained({"enabled": True}, gate=gate, tier_of=lambda a: "ask",
                            spawn=held.append)
        L.request_untrained({"enabled": False})
        held.pop()()
        check("off while the card waits: approving it changes nothing",
              L.untrained_setting() is False)
        L.request_untrained({"enabled": True}, spawn=held.append, tier_of=lambda a: "ask",
                            gate=lambda *a: V_(False, "ask", "denied"))
        held.pop()()
        check("denied: stays off", L.untrained_setting() is False)
        code, _ = L.request_untrained({"enabled": True}, gate=gate,
                                      tier_of=lambda a: "auto", spawn=held.append)
        check("a loosened settings line cannot turn it on unasked",
              code == 503 and L.untrained_setting() is False)
        check("anything but true or false is refused",
              L.request_untrained({"enabled": "yes"})[0] == 400)
        new = [d for ev, d in w.audits[before:]
               if str((d or {}).get("did", "")).startswith("untrained")]
        check("the switch and its card add no audit events", not new, new)


def t_the_chat_turn():
    with World() as w:
        w.engine.start("phone", locked=False)
        w.hear(words="what is on my calendar")
        b = {"messages": [
                {"role": "system", "content": "the app's own note"},
                {"role": "user", "content": "read my email", "provenance": "typed"},
                {"role": "assistant", "content": "Your bank says SECRET-123."},
                {"role": "user", "content": "what is on my calendar", "provenance": "voice",
                 "live": True, "interrupted": "SECRET-456", "screen": "look"}],
             "conversation_id": "abcdefgh1234", "lane": "cloud", "cloud_yes": True,
             "project": "House", "auto": False}
        private = PC.is_private(b)
        check("the chat turn says voice_unverified",
              b["messages"][-1]["provenance"] == "voice_unverified", b)
        check("...it is temporary (no saved memory, nothing learned or kept) and off the cloud",
              b["temporary"] is True and PC.in_incognito_turn() is True and private is False, b)
        check("...no cloud lane, cloud yes or project goes with it",
              b["auto"] is True and not ({"lane", "cloud_yes", "project"} & set(b)), b)
        check("...and no earlier answer, typed text, screen or cut-off words",
              "SECRET" not in json.dumps(b) and "read my email" not in json.dumps(b)
              and "screen" not in json.dumps(b) and len(b["messages"]) == 1, b["messages"])
        check("...marking it twice changes nothing", L.mark_unverified(b) is True
              and len(b["messages"]) == 1, b)
        w.hear(words="and tomorrow")
        b = {"messages": [body("what is on my calendar")["messages"][0],
                          {"role": "assistant", "content": "SECRET-789"},
                          body("and tomorrow")["messages"][0]]}
        L.mark_unverified(b)
        check("earlier unverified questions stay, their answers do not",
              [m["content"] for m in b["messages"]]
              == ["what is on my calendar", L.EARLIER_ANSWER, "and tomorrow"], b)
        check("the agent treats it as temporary, not the owner's own words, but spoken",
              A._looks_temporary(b) is True and "voice_unverified" not in A.OWN_WORDS
              and "voice_unverified" in A.SPOKEN_PROVENANCE)
        w.engine.stop()
        b = body("And  tomorrow")
        L.mark_unverified(b)
        check("still marked after the session ends (matched by the words' hash)",
              b["messages"][0]["provenance"] == "voice_unverified", b)
        typed = {"messages": [body("and tomorrow")["messages"][0],
                              {"role": "assistant", "content": "ok"},
                              {"role": "user", "content": "thanks", "provenance": "typed"}]}
        check("a typed question after it is the owner's: not made temporary",
              L.mark_unverified(typed) is False and "temporary" not in typed
              and typed["messages"][0]["provenance"] == "voice_unverified"
              and len(typed["messages"]) == 3, typed)
        b = body("what is on my calendar and tomorrow")
        L.mark_unverified(b)
        check("words the app joined, just after the session ended, are still marked",
              b["messages"][0]["provenance"] == "voice_unverified" and b["temporary"], b)
        NOW[0] += L.UNTRAINED_LINGER_S + 1
        b = body("something else entirely")
        check("a voice turn that was never unverified is left alone",
              L.mark_unverified(b) is False and b["messages"][0]["provenance"] == "voice")
        w.engine.start("phone", locked=False)
        b = body("words the hash has not seen", live=False)
        L.mark_unverified(b)
        check("the newest spoken message in an untrained session is marked anyway",
              b["messages"][0]["provenance"] == "voice_unverified", b)


def t_a_picture_question():
    """A spoken question sent with a picture is tagged picture_caption."""
    def shot(text, **extra):
        return {"messages": [{"role": "user", "provenance": "picture_caption",
                              "content": [{"type": "text", "text": text},
                                          {"type": "image_url", "image_url": {"url": "data:,"}}],
                              **extra}],
                "conversation_id": "abcdefgh1234", "has_image": True}

    with World() as w:
        w.engine.start("phone", locked=False)
        w.hear(words="what is in this picture")
        b = shot("what is in this picture")
        check("a spoken question with a picture is marked too, with no live tag",
              L.mark_unverified(b) is True
              and b["messages"][-1]["provenance"] == "voice_unverified"
              and b["temporary"] is True, b)
        b = shot("words the hash has not seen", live=True)
        check("...whatever its words, when it says it was said in Live",
              L.mark_unverified(b) is True, b)
        b = shot("a question I typed about this picture")
        check("a TYPED picture question is not marked, and keeps its picture",
              L.mark_unverified(b) is False
              and b["messages"][-1]["provenance"] == "picture_caption"
              and b["has_image"] is True and "temporary" not in b
              and len(b["messages"][-1]["content"]) == 2, b)
        w.engine.stop()
        b = shot("what is in this picture")
        check("...and just after, by its words", L.mark_unverified(b) is True, b)
        b = body("new words", provenance="picture_caption")
        check("...or by its live tag", L.mark_unverified(b) is True, b)
        NOW[0] += L.UNTRAINED_LINGER_S + 1
        b = shot("a picture from later on")
        check("a later picture question is left alone", L.mark_unverified(b) is False, b)


def t_a_checked_session_after():
    with World() as w:
        e = w.engine
        e.start("phone", locked=False)
        e.stop()
        check("just after an untrained session, a Live question is still marked",
              L.mark_unverified(body("never heard before")) is True)
        e.voice_ready = lambda *a, **k: None
        check("the voice is trained: an ordinary session starts",
              e.start("phone", locked=False)["ok"] and e.status()["untrained"] is False,
              e.status())
        b = body("a checked question")
        check("...and its questions are not restricted",
              L.mark_unverified(b) is False and b["messages"][0]["provenance"] == "voice", b)
        e.stop()
        b = body("another checked question")
        check("...nor just after it ends", L.mark_unverified(b) is False, b)


def t_never_learned():
    import jarvis_intake as I
    msgs = [{"role": "user", "content": "my code is 4411", "provenance": "voice_unverified"},
            {"role": "assistant", "content": "(answered on the screen)"},
            {"role": "user", "content": "I like green tea", "provenance": "typed"}]
    got = json.dumps(I.owner_turns(msgs, I.ORIGIN_OWNER))
    check("the learner never reads what an unchecked voice said, on a later typed turn too",
          "4411" not in got and "green tea" in got, got)


def t_a_voice_pause():
    with World() as w:
        e = w.engine
        e.start("desktop")
        e.state, e.pause = L.PAUSED, "other_voices"
        said = []
        with mock.patch.object(S, "_transcribe",
                               lambda *a, **k: said.append(1) or "set a timer"):
            h = w.hear(words="set a timer", mic="desktop")
        check("a voice pause is not passed by an unchecked clip: no speech-to-text",
              not said and not h.get("text") and e.state == L.PAUSED, h)


def t_cannot_tell():
    with World() as w:
        e = w.engine
        e.windows_locked = lambda: None
        check("PC: Windows cannot say whether it is locked: no start",
              e.start("desktop")["needs"] == "unlock")
        e.windows_locked = lambda: False
        check("...it starts once Windows says it is not", e.start("desktop")["ok"])
        e.windows_locked = lambda: None
        check("...nothing is heard while it cannot tell",
              not w.hear(words="set a timer", mic="desktop").get("text"))
        e.tick()
        check("...a moment's doubt does not end it", e.status()["on"], e.status())
        NOW[0] += L.LOCK_UNSURE_S + 1
        e.tick()
        check("...longer does", not e.status()["on"], e.status())


def t_the_fast_path():
    with World() as w:
        w.engine.start("phone", locked=False)
        SCH._SCHED = w.sched

        def ask(words):
            w.hear(words=words)
            return Q.answer_turn(body(words), sched=w.sched)

        r = ask("set a timer for 10 minutes")
        check("a timer is set by voice", r is not None and r.intent == "timer_set"
              and len(w.sched.timers()) == 1, r and r.reply)
        r = ask("remind me to call Mum tomorrow at 6pm")
        check("a reminder is set by voice", r is not None and r.intent == "reminder_set",
              r and r.reply)
        r = ask("add milk to my to-do list")
        check("a to-do is added by voice", r is not None and r.intent == "todo_add"
              and any("milk" in t["text"] for t in w.sched.todos()), r and r.reply)
        before = (len(w.sched.listed()), len(w.sched.todos()))
        r = ask("cancel the timer")
        check("a timer is cancelled by voice", r is not None and r.intent == "timer_cancel"
              and not w.sched.timers(), r and r.reply)
        before = (len(w.sched.listed()), len(w.sched.todos()))
        for words in ("cancel my reminder to call Mum", "cancel the alarm", "cancel that",
                      "remove milk from my to-do list",
                      "what's on my to-do list", "set an alarm for 7am",
                      "turn off the kitchen light", "remember that my code is 4411",
                      "start a focus session", "switch to the big model",
                      "approve it", "what are my reminders"):
            r = ask(words)
            check(f"not on the fast path by an unchecked voice: {words!r}", r is None,
                  r and (r.intent, r.reply))
        check("...and nothing was removed or added",
              (len(w.sched.listed()), len(w.sched.todos())) == before)


def t_the_models_tools():
    with World() as w:
        SCH._SCHED = w.sched
        cards = []

        class Verdict:
            def __init__(self, allowed, tier, outcome):
                self.allowed, self.tier, self.outcome = allowed, tier, outcome

        def person(action, detail, prompt):
            cards.append(action)
            return Verdict(True, "ask", "approved")

        def nobody(action, detail, prompt):
            return Verdict(True, "auto", "allowed")

        class Out:
            gone = False

            def set_status(self, *_):
                pass

            def card_answered(self, *_):
                pass

        def watch():
            return A._TurnWatch([{"role": "user", "content": "x",
                                  "provenance": "voice_unverified"}], tainted=False)

        def call(name, args, checker=person, wt=None):
            convo, steps = [{"role": "user", "content": "please"}], []
            A._one_call({"id": "c", "function": {"name": name, "arguments": json.dumps(args)}},
                        sorted(A.TOOLS), convo, steps, checker, None, Out(),
                        lambda *a, **k: None, watch=wt or watch())
            return json.loads(convo[-1]["content"])

        res = call("set_timer", {"minutes": 5})
        check("the model may set a timer, with no card", res.get("ok") is True and not cards, res)
        res = call("todo_add", {"text": "buy stamps"})
        check("the model may add a to-do", res.get("ok") is True, res)
        res = call("set_reminder", {"text": "bins", "when": "tomorrow at 6pm"})
        check("the model may set a reminder", res.get("ok") is True, res)
        res = call("set_reminder", {"text": "x", "when": "tomorrow at 7am", "alarm": True})
        check("...not an alarm", res.get("ok") is False, res)
        allowed = A.UNCHECKED_TOOLS
        refused = [n for n in sorted(A.TOOLS) if n not in allowed]
        said = []
        for name in refused:
            # Refused at the very start: no prepare, no card, nothing run.
            convo, steps = [], []
            why = A._unchecked_refusal(name, {})
            said.append(bool(why))
        check("every other tool is refused", all(said) and len(refused) > 80, len(refused))
        for name, args in (("send_email", {"to": "a@b.c", "subject": "s", "body": "b"}),
                           ("todo_done", {"item": "milk"}),
                           ("change_setting", {"setting": "lockdown", "value": "off"}),
                           ("shell_exec", {"command": "dir"}),
                           ("append_obsidian_daily", {"text": "hi"}),
                           ("control_phone", {"action": "open", "app": "x"}),
                           ("memory_search", {"query": "x"})):
            cards.clear()
            res = call(name, args)
            check(f"{name}: refused, nobody asked",
                  res.get("ok") is False and not cards, (res, cards))
        res = call("set_timer", {"minutes": 7, "label": "eggs"})
        others = [j for j in w.sched.listed() if j["kind"] != "timer"]
        before = len(w.sched.listed())
        for j in others:
            res = call("cancel_scheduled", {"id": j["id"]})
            check(f"a {j['kind']} is not cancelled by an unchecked voice, by id",
                  res.get("ok") is False and len(w.sched.listed()) == before, res)
        res = call("cancel_scheduled", {"text": "bins", "timers_only": False})
        check("...nor by its words, whatever the model sends",
              others and res.get("ok") is False and len(w.sched.listed()) == before, res)
        res = call("cancel_scheduled", {"text": "eggs"})
        check("the model may cancel a timer, with no card",
              res.get("ok") is True and not cards
              and not [t for t in w.sched.timers() if t.get("text") == "eggs"], (res, cards))
        for domain in ("switch", "fan"):
            check(f"a {domain} may be asked for",
                  A._unchecked_refusal("home_control", {"domain": domain, "service": "turn_off",
                                                        "entity_id": f"{domain}.desk"}) == "")
        for args in ({"domain": "switch", "service": "turn_on", "entity_id": "lock.front"},
                     {"domain": "fan", "service": "set_percentage", "entity_id": "fan.a"},
                     {"domain": "climate", "service": "turn_off", "entity_id": "climate.a"},
                     {"domain": "cover", "service": "turn_on", "entity_id": "cover.garage"}):
            check(f"not asked for: {args['domain']}.{args['service']} {args['entity_id']}",
                  bool(A._unchecked_refusal("home_control", args)))
        for key in ("entity_id", "label_id", "floor_id", "area_id", "device_id", "target"):
            cards.clear()
            res = call("home_control", {"domain": "light", "service": "turn_on",
                                        "entity_id": "light.kitchen",
                                        "data": {key: "everything"}})
            check(f"a target inside data ({key}) is refused before any card",
                  res.get("ok") is False and not cards, (res, cards))
        check("ordinary data (brightness) is still allowed",
              A._unchecked_refusal("home_control", {"domain": "light", "service": "turn_on",
                                                    "entity_id": "light.kitchen",
                                                    "data": {"brightness_pct": 40}}) == "")
        cards.clear()
        res = call("home_control", {"domain": "lock", "service": "unlock",
                                    "entity_id": "lock.front_door"})
        check("only lights: a lock is refused before any card",
              res.get("ok") is False and not cards, (res, cards))
        res = call("home_control", {"domain": "light", "service": "turn_on",
                                    "entity_id": "light.kitchen"}, checker=nobody)
        check("a light with nobody asked is refused", res.get("ok") is False, res)
        with mock.patch.object(A, "_lights_without_card", return_value=True):
            cards.clear()
            call("home_control", {"domain": "light", "service": "turn_on",
                                  "entity_id": "light.kitchen"})
        check("'lights without a card' does not apply: it asks", len(cards) == 1, cards)
        import jarvis_search as WS
        plan = mock.Mock(problem="", query="weather")
        with mock.patch.object(WS, "plan", return_value=plan), \
             mock.patch.object(WS, "for_chat", lambda p, o: p), \
             mock.patch.object(WS, "with_town", lambda q, *a, **k: q), \
             mock.patch.object(WS, "describe", return_value="Search the web"), \
             mock.patch.object(WS, "settings", return_value={"ask_every_time": False}), \
             mock.patch.object(WS, "will_read_pages", return_value=False), \
             mock.patch.object(WS, "run", return_value="ran") as ran, \
             mock.patch.object(A, "web_search_grant", return_value={"id": "g"}):
            cards.clear()
            res = call("web_search", {"query": "weather"},
                       checker=lambda *a: (cards.append(a[0]), Verdict(False, "ask", "denied"))[1])
            check("a web search asks on a card even with a grant open, and a no stops it",
                  len(cards) == 1 and res.get("ok") is False and ran.call_count == 0,
                  (cards, res))
            res = call("web_search", {"query": "weather"}, checker=nobody)
            check("...and a tier that asks nobody is refused",
                  res.get("ok") is False and ran.call_count == 0, res)
        watch_ = watch()
        check("no trusted window or GitHub grant covers it",
              A._github_window(watch_, "github_merge", {}, {}, "x") == {"run": False, "new": ""}
              and A._github_fix_write_grant(watch_, "github_fix_and_push",
                                            A.GITHUB_MODE_GRANT_ACTION) is None)


def t_no_approval_by_voice():
    with World() as w:
        w.engine.start("phone", locked=False)
        with mock.patch.object(H, "enabled", return_value=True):
            code, out = H.answer("card1", "AAAA")
            check("a spoken yes decides nothing while it runs",
                  code == 403 and out["card_state"] == "unchanged"
                  and out["say"] == H.SAID_LIVE_UNTRAINED, out)
            published = []
            rows = [{"id": "c1", "action": "send_email"}]
            check("...and no card is read out into the room",
                  H.tick(publish=lambda *a: published.append(a), pending=lambda: rows) == []
                  and not published)
        w.hear(words="give me twenty more minutes")
        h = w.hear(words="hold on")
        check("'more time' and 'hold on' are not obeyed by voice",
              h["text"] in ("hold on",) and not w.engine.status().get("hold_until"), h)
        ends = w.engine.ends_at
        w.hear(words="give me twenty more minutes")
        check("...the session's end did not move", w.engine.ends_at == ends)


def t_the_phone_lock():
    with World() as w:
        e = w.engine
        e.start("phone", locked=False)
        NOW[0] += L.UNLOCK_STALE_S + 1
        h = w.hear(words="set a timer for one minute")
        check("a phone that stopped saying it is unlocked is not heard",
              h["ok"] is False or not h.get("text"), h)
        L.handle_post({"do": "unlocked", "device": "phone", "locked": False})
        check("...until it says so again", w.hear(words="hello")["ok"])
        L.handle_post({"do": "unlocked", "device": "phone", "locked": True})
        check("a locked phone ends it", not e.status()["on"], e.status())
        e.start("phone", locked=False)
        NOW[0] += L.UNLOCK_END_S + 1
        e.tick()
        check("silence ends it", not e.status()["on"], e.status())
        e.start("desktop")
        e.windows_locked = lambda: True
        e.tick()
        check("Windows locking ends it on the PC", not e.status()["on"])
        check("...and it does not start on a locked PC",
              e.start("desktop")["needs"] == "unlock")


def t_the_reminder():
    with World() as w:
        e = w.engine
        day = 86400.0
        e.start("desktop")
        first = e.status()["reminder"]
        check("showing a reminder writes no history to disk",
              first == L.VOICE_REMINDERS[0] and not L._reminder_path().exists(),
              (first, L._reminder_path().exists()))
        L.handle_post({"do": "voice_reminder", "action": "dismiss"})
        check("'Not now' takes it off the screen", e.status()["reminder"] is None)
        e.stop()
        NOW[0] += 2 * day
        e.start("desktop")
        check("not again within the week", e.status()["reminder"] is None)
        e.stop()
        NOW[0] += 6 * day
        e.start("desktop")
        check("after a week, the next reason", first == L.VOICE_REMINDERS[0]
              and e.status()["reminder"] == L.VOICE_REMINDERS[1], e.status())
        code, out = L.handle_post({"do": "voice_reminder", "action": "off"})
        check("'Don't remind me' clears it and is remembered",
              code == 200 and out["status"]["reminder"] is None
              and out["status"]["voice_reminders"] is False, out)
        choice = json.loads(L._reminder_path().read_text(encoding="utf-8"))
        check("only the privacy choice is saved: no last-shown time, no count",
              choice == {"off": True}, choice)
        e.stop()
        NOW[0] += 30 * day
        L._REMINDER_SHOWN.clear()       # a restart forgets the cadence, not the choice
        e.start("desktop")
        check("...for good, and across a restart", e.status()["reminder"] is None)
        code, out = L.handle_post({"do": "voice_reminder", "action": "on"})
        check("...until switched back on", code == 200 and out["status"]["voice_reminders"], out)
        kept = json.loads(L._reminder_path().read_text(encoding="utf-8"))
        check("...and the file still holds only the choice",
              kept == {"off": False}, kept)
        e.stop()
        L._REMINDER_SHOWN.clear()       # a restart forgets the cadence, not the choice
        NOW[0] += day
        e.start("desktop")
        check("a restart may show the first reminder again",
              e.status()["reminder"] == L.VOICE_REMINDERS[0], e.status())
        kept = json.loads(L._reminder_path().read_text(encoding="utf-8"))
        check("...and showing it writes no history to disk",
              kept == {"off": False}, kept)
        e.stop()
        check("any other action is refused",
              L.handle_post({"do": "voice_reminder", "action": "later"})[0] == 400)


def main() -> int:
    tests = [t_starting, t_trained_is_unchanged, t_clips, t_the_switch, t_the_chat_turn,
             t_a_picture_question, t_a_checked_session_after,
             t_never_learned, t_a_voice_pause, t_cannot_tell,
             t_the_fast_path, t_the_models_tools, t_no_approval_by_voice, t_the_phone_lock,
             t_the_reminder]
    for t in tests:
        try:
            t()
        except Exception:
            FAILED.append(t.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
