"""test_live_untrained.py - Atlas Live with no trained voice.

    python3 backend/test_live_untrained.py

THE OWNER'S REQUEST (2026-12-30): "a user shouldn't have to train their voice
to use atlas live but it should be heavily recommended with occasional
reminders and why once and a while".

What it proves, with a real jarvis_voice and NO enrolled print:

  1. An untrained session starts from a press (never by voice, the phone only
     while unlocked), and still refuses with the voice check off or in "anyone"
     mode. A trained device is exactly as before.
  2. Its clips run no voice check, are marked unverified, and read nothing
     private or remembered aloud. Words are never noted as a checked voice.
  3. The chat turn that carries them is not "the owner's own words": marked
     `voice_unverified`, kept off the cloud, still marked after the session
     ends and when the app sends the chat again; no trusted window or grant
     covers it. Errands are refused.
  4. The reminder: first session, then at most weekly; "Not now"; "Don't remind
     me"; on again.
No network, no model, no microphone.
"""
import sys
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
        import tempfile
        self.tmp = T.Temp().__enter__()
        self.words = "what time is it"
        self.checks = []
        self.noted = []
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
        ]
        for p in self.patches:
            p.start()
        L.forget_unverified()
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


def t_the_chat_turn():
    with World() as w:
        w.engine.start("phone", locked=False)
        w.hear(words="turn off the lights")
        b = body("turn off the lights")
        PC.is_private(b)
        check("the chat turn says voice_unverified",
              b["messages"][0]["provenance"] == "voice_unverified", b)
        check("...and stays off the cloud", PC.in_incognito_turn() is True)
        check("...but is still kept (not private)", PC.is_private(b) is False)
        import jarvis_agent as A
        check("...which the model treats as not the owner's own words, but spoken",
              "voice_unverified" not in A.OWN_WORDS
              and "voice_unverified" in A.SPOKEN_PROVENANCE)
        watch = mock.Mock(provenance="voice_unverified")
        check("no trusted window covers it",
              A._github_window(watch, "github_merge", {}, {}, "x") == {"run": False, "new": ""})
        check("no GitHub write grant covers it",
              A._github_fix_write_grant(watch, "github_fix_and_push",
                                        A.GITHUB_MODE_GRANT_ACTION) is None)
        w.engine.stop()
        b = body("Turn off  the lights")
        L.mark_unverified(b)
        check("still marked after the session ends (matched by the words' hash)",
              b["messages"][0]["provenance"] == "voice_unverified", b)
        b = {"messages": [body("turn off the lights")["messages"][0],
                          {"role": "assistant", "content": "ok"},
                          {"role": "user", "content": "thanks", "provenance": "typed"}]}
        L.mark_unverified(b)
        check("...and when the app sends the chat again, typed words untouched",
              b["messages"][0]["provenance"] == "voice_unverified"
              and b["messages"][2]["provenance"] == "typed", b)
        b = body("something else entirely")
        check("a voice turn that was never unverified is left alone",
              L.mark_unverified(b) is False and b["messages"][0]["provenance"] == "voice")
        w.engine.start("phone", locked=False)
        b = body("words the hash has not seen")
        L.mark_unverified(b)
        check("the newest Live message in an untrained session is marked anyway",
              b["messages"][0]["provenance"] == "voice_unverified", b)


def t_the_reminder():
    with World() as w:
        e = w.engine
        day = 86400.0
        e.start("desktop")
        first = e.status()["reminder"]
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
        e.stop()
        NOW[0] += 30 * day
        e.start("desktop")
        check("...for good", e.status()["reminder"] is None)
        code, out = L.handle_post({"do": "voice_reminder", "action": "on"})
        check("...until switched back on", code == 200 and out["status"]["voice_reminders"], out)
        check("any other action is refused",
              L.handle_post({"do": "voice_reminder", "action": "later"})[0] == 400)


def main() -> int:
    tests = [t_starting, t_trained_is_unchanged, t_clips, t_the_chat_turn, t_the_reminder]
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
