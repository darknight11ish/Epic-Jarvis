"""jarvis_transcripts: one recording in a listed folder into ONE new transcript
file beside it, after one card. Fixtures only: no model, no ffmpeg, no network.

    python3 test_transcripts.py
"""
import os
import sys
import tempfile
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_transcripts.py", "jarvis_call_notes.py")

tmp = Path(tempfile.mkdtemp())
os.environ["JARVIS_TRANSCRIPTS_STATE"] = str(tmp / "state")
import jarvis_transcripts as T  # noqa: E402
import jarvis_call_notes as CN  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def refused(fn):
    try:
        fn()
    except ValueError as exc:
        return str(exc)
    return ""


def make_wav(path, seconds, rate=16000, channels=1):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x00\x00" * int(seconds * rate) * channels)


folder = tmp / "Grandma tapes"
folder.mkdir()
tape = folder / "Tape 1.m4a"
tape.write_bytes(b"not really audio, but the decoder is a seam here")
ASK = lambda action: "ask"
ON = {"transcripts": {"enabled": "on"}}
OFF = {"transcripts": {"enabled": "off"}}
inside = lambda p: (os.path.realpath(p), str(folder)) \
    if os.path.realpath(p).startswith(str(folder)) else None

# --- switch, tier and the folder rule, all before any card ---------------------
check("on unless the settings line says off",
      T.enabled({}) and T.enabled(ON) and not T.enabled(OFF)
      and not T.enabled({"transcripts": {"enabled": False}}))
check("off is refused before any card",
      "switched off" in refused(lambda: T.prepare({"path": str(tape)}, tier_of=ASK,
                                                  allowed=inside, framework=OFF)))
check("a looser tier than ask is refused (a belt under the card)",
      "asks first" in refused(lambda: T.prepare({"path": str(tape)},
                                                tier_of=lambda a: "auto",
                                                allowed=inside, framework=ON)))
check("no path is refused", "which recording" in refused(
    lambda: T.prepare({}, tier_of=ASK, allowed=inside, framework=ON)))
check("a file that is not a recording is refused", "not a recording" in refused(
    lambda: T.prepare({"path": str(folder / "notes.txt")}, tier_of=ASK, allowed=inside,
                      framework=ON)))
outside = tmp / "elsewhere.mp3"
outside.write_bytes(b"x")
check("a recording outside the listed folders is refused", "not inside a folder" in refused(
    lambda: T.prepare({"path": str(outside)}, tier_of=ASK, allowed=inside, framework=ON)))
check("a missing recording is refused", "not there" in refused(
    lambda: T.prepare({"path": str(folder / "gone.mp3")}, tier_of=ASK, allowed=inside,
                      framework=ON)))

plan, card = T.prepare({"path": str(tape)}, tier_of=ASK, allowed=inside, framework=ON)
check("the plan names the recording and a NEW file beside it",
      plan["recording"] == os.path.realpath(tape)
      and plan["output"] == str(Path(os.path.realpath(tape)).with_name("Tape 1 - transcript.md"))
      and plan["action"] == "recording_transcript_write", str(plan))
check("the card names the file, the new file and the promises",
      "Tape 1.m4a" in card and "Tape 1 - transcript.md" in card
      and "not changed" in card and "overwritten" in card and "sent off" in card, card)
check("prepare wrote nothing", not (folder / "Tape 1 - transcript.md").exists()
      and not (tmp / "state").exists())

(folder / "Tape 1 - transcript.md").write_text("an older transcript", encoding="utf-8")
plan2, _ = T.prepare({"path": str(tape)}, tier_of=ASK, allowed=inside, framework=ON)
check("an existing transcript is never the target: the next name is used",
      plan2["output"].endswith("Tape 1 - transcript (2).md"), plan2["output"])

# --- run queues and returns at once -------------------------------------------
started = []
out = T.run(plan2, spawn=lambda fn: started.append(fn))
check("run queues the job and returns at once", out["ok"] and started and out["job"].startswith("tr_"),
      str(out))
check("its answer says where the transcript goes, never any words",
      "Tape 1 - transcript (2).md" in out["say"] and "Started" in out["say"], out["say"])
st = T.status()
check("status lists it as waiting, by name only",
      st["jobs"][0]["recording"] == "Tape 1.m4a" and st["jobs"][0]["state"] == "waiting"
      and st["jobs"][0]["transcript"] == "", str(st))
plan3, _ = T.prepare({"path": str(tape)}, tier_of=ASK, allowed=inside, framework=ON)
check("a second request while one waits gets its own new name",
      plan3["output"].endswith("Tape 1 - transcript (3).md"), plan3["output"])
check("run with no plan starts nothing", T.run({})["ok"] is False)

# --- the worker: decode, transcribe in parts, label, write ----------------------
fake_wav_seconds = 5.0


def fake_decode(source, target):
    make_wav(target, fake_wav_seconds)
    return fake_wav_seconds


def fake_reader(part_path):
    # Every 2-second part says one thing at 0.5 s into the part.
    return {"ok": True, "segments": [{"start": 0.5, "end": 1.5, "text": "We lived by the river."}]}


def parts(wav):
    return CN.transcribe_wav(wav, reader=fake_reader, part_seconds=2, sleep=lambda s: None)


def labels(segments, wav):
    names = ["You", "Speaker 1", "Speaker 1"]
    return {"lines": [dict(seg, speaker=names[i % 3]) for i, seg in enumerate(segments)],
            "speakers": ["You", "Speaker 1"], "method": "owner-print+clusters", "why": ""}


ran = T.work_queue(decode=fake_decode, transcribe=parts, labels=labels)
check("the worker ran the one waiting job", ran == 1, str(ran))
done = T.status()["jobs"][0]
written = folder / "Tape 1 - transcript (2).md"
check("the job is done and points at the new file",
      done["state"] == "done" and done["transcript"] == str(Path(os.path.realpath(tape)).with_name(
          "Tape 1 - transcript (2).md")) and done["lines"] == 3, str(done))
text = written.read_text(encoding="utf-8")
check("parts are stitched with their offsets: 0:00, 0:02, 0:04",
      "[00:00:00] You: We lived by the river." in text
      and "[00:00:02] Speaker 1: We lived by the river." in text
      and "[00:00:04] Speaker 1: We lived by the river." in text, text)
check("the header names the recording, its length and the speakers",
      'recording: "Tape 1.m4a"' in text and 'length: "5s"' in text
      and "Speakers: You, Speaker 1." in text, text)
check("the older transcript was left alone",
      (folder / "Tape 1 - transcript.md").read_text(encoding="utf-8") == "an older transcript")
check("the recording itself is unchanged", tape.read_bytes().startswith(b"not really audio"))
check("status never carries the transcript's words",
      "river" not in repr(T.status()))

# A part the reader cannot do is written as a gap, never invented words.
plan4, _ = T.prepare({"path": str(tape)}, tier_of=ASK, allowed=inside, framework=ON)
T.run(plan4, spawn=lambda fn: None)
T.work_queue(decode=fake_decode,
             transcribe=lambda wav: CN.transcribe_wav(
                 wav, reader=lambda p: {"ok": False, "reason": "busy"}, part_seconds=10,
                 sleep=lambda s: None),
             labels=labels)
gap_text = Path(T.status()["jobs"][0]["transcript"]).read_text(encoding="utf-8")
check("a busy reader leaves a marked gap and says no words were recognised",
      "(not transcribed:" in gap_text and "No words were recognised" in gap_text, gap_text)

# A decoder failure fails the job plainly and writes nothing.
plan5, _ = T.prepare({"path": str(tape)}, tier_of=ASK, allowed=inside, framework=ON)
T.run(plan5, spawn=lambda fn: None)


def broken(source, target):
    raise T.Refused("the decoder could not read this recording, so nothing was transcribed.")


T.work_queue(decode=broken, transcribe=parts, labels=labels)
bad = T.status()["jobs"][0]
check("a decoder failure is a failed job with one plain sentence and no file",
      bad["state"] == "failed" and "decoder" in bad["message"]
      and not Path(plan5["output"]).exists(), str(bad))

# --- decoding -----------------------------------------------------------------
plain = folder / "plain.wav"
make_wav(plain, 1.5)
target = tmp / "out.wav"
check("a 16 kHz mono WAV needs no ffmpeg", abs(T.decode_to_wav(str(plain), str(target)) - 1.5) < 0.01)
stereo = folder / "stereo.wav"
make_wav(stereo, 1.0, rate=44100, channels=2)
real_ffmpeg = T._ffmpeg
T._ffmpeg = lambda: None
try:
    T.decode_to_wav(str(stereo), str(tmp / "o2.wav"))
    msg = ""
except T.Refused as exc:
    msg = str(exc)
check("any other format with no ffmpeg says so plainly", "ffmpeg" in msg, msg)
seen = []


def runner(argv, timeout):
    seen.append(argv)
    make_wav(argv[-1], 2.0)
    return 0


check("ffmpeg is asked for 16 kHz mono 16-bit with no network protocols",
      abs(T.decode_to_wav(str(stereo), str(tmp / "o3.wav"), runner=runner) - 2.0) < 0.01
      and "file,pipe" in seen[0] and "16000" in seen[0] and "pcm_s16le" in seen[0]
      and str(T.MAX_SECONDS) in seen[0], str(seen))
try:
    T.decode_to_wav(str(stereo), str(tmp / "o4.wav"), runner=lambda a, t: 1)
    msg = ""
except T.Refused as exc:
    msg = str(exc)
check("a decoder that fails is refused", "could not read" in msg, msg)
T._ffmpeg = real_ffmpeg

# --- a restart picks the job up again -------------------------------------------
jobs = T._load_jobs()
jobs.append({"id": "tr_restart", "recording": str(tape), "output": str(folder / "x.md"),
             "state": "working"})
T._save_jobs(jobs)
check("after a restart a half-done job waits again", T.resume(spawn=lambda fn: None) == 1
      and [j for j in T._load_jobs() if j["id"] == "tr_restart"][0]["state"] == "waiting")

# --- through the agent ----------------------------------------------------------
try:
    import jarvis_agent as AG
except Exception as exc:                          # noqa: BLE001
    AG = None
    print(f"skip  jarvis_agent not importable here ({type(exc).__name__})")
if AG is not None:
    tool = AG.TOOLS["my_files"]
    check("agent: transcribe is decided under recording_transcript_write, the list under file_read",
          tool.gate_lookup_name({"action": "transcribe"}) == "recording_transcript_write"
          and tool.gate_lookup_name({"action": "transcripts"}) == "file_read"
          and tool.gate_lookup_name({"action": "make_file"}) == "office_create_file")
    check("agent: both actions are in the tool's own list",
          {"transcribe", "transcripts"} <= set(
              tool.schema()["function"]["parameters"]["properties"]["action"]["enum"]))
    st_plan, said = AG._prepare_my_files({"action": "transcripts"})
    check("agent: the list needs no plan of its own", st_plan == {"status": True} and said)
    listing = AG._run_my_files({"action": "transcripts"}, st_plan)
    check("agent: the list answers names and states", listing["ok"] and listing["jobs"])
    check("agent: run with no plan starts nothing",
          AG._run_my_files({"action": "transcribe"}, None)["ok"] is False)

print(f"\n{len(PASSED)} ok, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
