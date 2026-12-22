"""Audio episodes made on this PC (jarvis_audio_episode), and their chat door.

    python3 test_audio_episode.py
"""
import io
import sys
import tempfile
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_audio_episode.py")
require_shipped("jarvis_quick.py")
import jarvis_audio_episode as E  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def tone(seconds=0.5, rate=8000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x01\x00" * int(rate * seconds))
    return buf.getvalue()


GOOD = {"title": "How **bees** make honey",
        "paragraphs": ["Bees collect nectar from flowers and carry it home in a special stomach.",
                       "- Back at the hive, they pass it from bee to bee, which adds enzymes. See https://bees.example.",
                       "short",
                       "They fan it with their wings until most of the water is gone, and then seal it in wax.",
                       "That is the whole trick, and it takes a lot of bees a lot of flights."]}
calls = []


def model(system, user):
    calls.append((system, user))
    return GOOD


spoken = []


def speak(text):
    spoken.append(text)
    return tone()


tmp = Path(tempfile.mkdtemp(prefix="episodes-"))

# ---- the switch and the folder --------------------------------------------------
check("on by default", E.enabled({}))
check("off when switched off", not E.enabled({"audio_episodes": {"enabled": "off"}}))
check("off answers in plain words", "switched off" in E.chat_start("bees", enabled_now=False))
check("a network share is refused", "network share" in E.folder_problem("//nas/x"))
check("a relative folder is refused", "full path" in E.folder_problem("Episodes"))
check("an empty folder means the default", E.folder_problem("") == "")
check("the default folder is under settings",
      E.episodes_folder({}).name == "episodes")

# ---- the script ------------------------------------------------------------------
s = E.check_script(GOOD)
check("the script keeps real paragraphs only", s["ok"] and len(s["paragraphs"]) == 4, s)
check("markdown, list marks and addresses are removed",
      all("*" not in p and "http" not in p and not p.startswith("-") for p in s["paragraphs"]) and
      s["title"] == "How bees make honey", s)
check("too short a script is refused", not E.check_script({"title": "x", "paragraphs": ["one long enough paragraph here"]})["ok"])
check("not a dict is refused", not E.check_script("nope")["ok"])
big = E.check_script({"title": "t", "paragraphs": ["word " * 130] * 30})
check("the script is capped", big["ok"] and sum(len(p) for p in big["paragraphs"]) <= E.MAX_SCRIPT
      and len(big["paragraphs"]) <= E.MAX_PARAGRAPHS)

w = E.write_script("bees", model=model)
check("a topic episode opens by saying it can be wrong", w["ok"] and E.FROM_MEMORY_NOTE in w["paragraphs"][0], w)
w = E.write_script("x", report="REPORT TEXT", model=model)
check("a report episode is written from the report", "REPORT TEXT" in calls[-1][1] and
      E.FROM_REPORT_NOTE in w["paragraphs"][0] and "untrusted" in calls[-1][0])


def broken(system, user):
    raise TimeoutError("slow")


check("a model problem is said plainly", "could not write" in E.write_script("bees", model=broken)["why"])

# ---- joining sound ---------------------------------------------------------------
joined = E.join_wavs([tone(1.0), tone(1.0)], pause=0.5)
check("pieces are joined with a pause", abs(E.wav_minutes(joined) * 60 - 2.5) < 0.01)
other = io.BytesIO()
with wave.open(other, "wb") as ww:
    ww.setnchannels(1)
    ww.setsampwidth(2)
    ww.setframerate(16000)
    ww.writeframes(b"\x00\x00" * 100)
try:
    E.join_wavs([tone(), other.getvalue()])
    check("mixed formats are refused", False)
except ValueError:
    check("mixed formats are refused", True)

# ---- saving ----------------------------------------------------------------------
p1 = E.save_episode(tmp, "Bees!", ["one", "two"], tone(), now=0)
p2 = E.save_episode(tmp, "Bees!", ["one", "two"], tone(), now=0)
check("an episode is saved with its script", p1.exists() and p1.with_suffix(".txt").read_text() == "one\n\ntwo\n")
check("a second one never overwrites the first", p2 != p1 and p2.exists() and p1.exists())
check("no temporary file is left", not list(tmp.glob("*.part")))

# ---- the whole run ---------------------------------------------------------------
E._forget_for_tests()
out_dir = tmp / "made"
msg = E.chat_start("how bees make honey", spawn=False, model=model, speak=speak, folder=out_dir)
check("starting says nothing leaves the PC", "Nothing leaves this PC" in msg)
st = E.chat_status()
check("done says where the file is", "is ready" in st and str(out_dir) in st, st)
check("every paragraph was spoken", len(spoken) == 5 and E.FROM_MEMORY_NOTE in spoken[0])
check("one wav and one txt", len(list(out_dir.glob("*.wav"))) == 1 and len(list(out_dir.glob("*.txt"))) == 1)
check("the list names it", "about" in E.list_episodes(out_dir) and ".wav" in E.list_episodes(out_dir))
check("an empty folder says so", "no audio episodes yet" in E.list_episodes(tmp / "none"))

E._forget_for_tests()
E.chat_start("bees", spawn=False, model=model, speak=lambda t: None, folder=tmp / "novoice")
check("no voice is said plainly and nothing is saved",
      "no voice" in E.chat_status() and not (tmp / "novoice").exists())

E._forget_for_tests()


def stopping_speak(text):
    E.stop()
    return tone()


E.chat_start("bees", spawn=False, model=model, speak=stopping_speak, folder=tmp / "stopped")
check("stop everything stops it and saves nothing",
      "stopped" in E.chat_status() and not (tmp / "stopped").exists())
check("stop with nothing running says so", E.stop() is None)

E._forget_for_tests()
check("no report says how to make one", "no finished research report" in E.chat_start(from_report=True, report=""))
check("a too-short topic asks for one", "Tell me what" in E.chat_start("a"))
check("a too-long topic is refused", "longer than" in E.chat_start("x" * 400))
with E._LOCK:
    E._STATE["state"] = "speaking"
check("one at a time", "already making" in E.chat_start("bees", spawn=False, model=model, speak=speak))
E._forget_for_tests()

# ---- the chat door ---------------------------------------------------------------
for phrase, do in (("make an audio episode about how bees make honey", "make"),
                   ("Make me a podcast about the history of tea", "make"),
                   ("turn my research report into an audio episode", "report"),
                   ("make an episode from my research report", "report"),
                   ("how is my episode going?", "status"),
                   ("list my episodes", "list"),
                   ("where are my audio episodes", "list")):
    it = Q.match(phrase)
    check(f"phrase: {phrase!r}", it is not None and it.name == "audio_episode" and (it.f or {}).get("do") == do,
          getattr(it, "f", None))
it = Q.match("make an audio episode about how bees make honey")
check("the topic is carried", (it.f or {}).get("topic") == "how bees make honey", it.f)
for phrase in ("what is an episode of a tv show", "write an episode about a detective", "make an episode about my dog", "play the next episode", "I listened to a podcast about bees"):
    it = Q.match(phrase)
    check(f"not ours: {phrase!r}", it is None or it.name != "audio_episode")
check("read-only intent", "audio_episode" in Q.READ_ONLY_INTENTS)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
