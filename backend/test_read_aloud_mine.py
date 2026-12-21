"""test_read_aloud_mine.py - "Read aloud" on the owner's OWN messages
(2026-12-21): the voice choice, the paste guard, and the routes.

    python3 backend/test_read_aloud_mine.py

Hermetic: its own temp config folder; no model, no audio engine, no network.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-mine-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_CONFIG_DIR"] = str(_TMP / "config")

import jarvis_read_aloud as RA  # noqa: E402
import jarvis_speech as S  # noqa: E402
import jarvis_voices as V  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED = []


def check(name, ok, why=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else "  -> " + str(why)))
    if not ok:
        FAILED.append(name)


# 1. Default: same as Atlas, and it is offered in the voices status.
view = V.mine_view()
check("the default is 'Same as Atlas'", view["choice"] == "same" and view["choices"][0]["id"] == "same")
check("the status carries the choice", V.status()["mine"]["choice"] == "same")
check("the same voice list as answers is offered",
      {r["id"] for r in V._speaker_rows(V.table_kind())} <= {r["id"] for r in view["choices"]})

# 2. Setting it: a listed voice sticks, a stranger is refused, nothing else changes.
other = next((r["id"] for r in view["choices"] if r["id"] != "same"), None)
if other:
    code, out = V.set_mine({"voice": other})
    check("a listed voice is saved", code == 200 and V.mine_view()["choice"] == other, out)
    check("Atlas's own voice is untouched", V._read_state()["active"] == "builtin"
          and V._read_state()["speaker"] is None)
    kind, what = V.mine_voice()
    check("it reads as a built-in voice with a pace", kind in ("builtin", "same"), (kind, what))
code, _ = V.set_mine({"voice": "not-a-voice"})
check("an unlisted voice is refused", code == 400)
code, _ = V.set_mine({"voice": "same", "extra": 1})
check("an extra field is refused", code == 400)
check("back to same", V.set_mine({"voice": "same"})[0] == 200 and V.mine_voice()[0] == "same")

# 3. A saved voice that vanished reads as same, with a note.
V._write_state(mine="ghost")
v = V.mine_view()
check("a vanished voice falls back to same, saying so", v["choice"] == "same" and v["note"])
V._write_state(mine="same")

# 4. The routes: words are masked first; bad bodies refused.
code, out = RA.handle_mine_words({"text": "my wifi password is hunter2 ok"})
check("the words route hides the secret", code == 200 and "hunter2" not in out["text"], out)
check("and keeps the rest", "my wifi password" in out["text"] and out["text"].endswith("ok"), out)
check("words refuses a non-string", RA.handle_mine_words({"text": 5})[0] == 400)
check("say refuses empty text", RA.handle_mine_say({"text": "  "})[0] == 400)
check("say refuses over-long text", RA.handle_mine_say({"text": "a" * 4001})[0] == 400)


class FakeSpeech:
    heard = []

    @staticmethod
    def say_mine(text):
        FakeSpeech.heard.append(text)
        return b"RIFFwav"


code, out = RA.handle_mine_say({"text": "hello"}, FakeSpeech)
check("say answers the sound", code == 200 and out == b"RIFFwav")
code, out = RA.handle_mine_say({"text": "x"}, type("N", (), {"say_mine": staticmethod(lambda t: None)}))
check("no voice on the PC is a 503, never a silent 200", code == 503)

# 5. say_mine itself: the real secret never reaches the voice.
spoken = []
S._synthesise = lambda text, **kw: (spoken.append(text) or ([0.0] * 160), 16000, "kokoro", "x", "", "", "")
S._remember_said = lambda *a, **k: None
S._close_question = lambda *a, **k: None
S._mark_speaking = lambda *a, **k: None
S._write_wav = lambda samples, rate: b"WAV"
S._mouth = lambda *a, **k: None
S.plain_voice_now = lambda text="": False
wav = S.say_mine("my password is hunter2 thanks")
check("say_mine speaks, with the secret hidden",
      wav == b"WAV" and spoken and "hunter2" not in spoken[0], spoken)
asked = []
S._note_said = lambda *a, **k: asked.append("note_said")
S.say_mine("what time is it?")
check("it never opens the 'Atlas asked a question' window", not asked)

# 6. Chat: the sentence reaches the new row, and the voice row is not shadowed.
got = Q.match("change the voice for my messages to same as Atlas")
check("chat change reaches voice_mine",
      got is not None and got.name == "settings_choice" and got.f["key"] == "voice_mine"
      and got.f["value"] == "same", got)
got = Q.match("set my message voice to same")
check("a short phrasing works", got is not None and got.f.get("key") == "voice_mine", got)
row = next((c for c in R.CHOICE_SETTINGS if c.key == "voice_mine"), None)
check("it is a cardless setting in the voices section", row is not None)
code, out = V.set_mine({"voice": "same"})
check("the setter the chat row calls says what happened", R.set_my_voice("same").ok)

# 7. Both twins match.
for name in ("jarvis_voices", "jarvis_speech", "jarvis_read_aloud", "jarvis_settings_registry"):
    a = (HERE / (name + ".py")).read_bytes()
    b = (HERE.parent / "jarvis-backend" / (name + ".py")).read_bytes()
    check(f"{name}.py twin is identical", a == b)

print()
print("FAILED: " + ", ".join(FAILED) if FAILED else "all checks passed")
sys.exit(1 if FAILED else 0)
