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
require_shipped("jarvis_transcripts.py", "jarvis_call_notes.py", "jarvis_speech.py",
                "jarvis_file_guardian.py")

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

# --- step 2: a whole folder at once ----------------------------------------------
box = tmp / "Box of tapes"
box.mkdir()
(box / "Side B.mp3").write_bytes(b"b")
(box / "Side A.mp3").write_bytes(b"a")
(box / "Empty.wav").write_bytes(b"")
(box / "letter.txt").write_text("not a recording", encoding="utf-8")
(box / "Inner").mkdir()
(box / "Inner" / "Deep.mp3").write_bytes(b"d")
(box / "Done before.m4a").write_bytes(b"x")
(box / "Done before - transcript.md").write_text(
    '---\nrecording: "Done before.m4a"\n---\nold words\n', encoding="utf-8")
(box / "Other.mp3").write_bytes(b"o")
(box / "Other - transcript.md").write_text(
    '---\nrecording: "Other.wav"\n---\na different recording with the same name\n',
    encoding="utf-8")
in_box = lambda p: (os.path.realpath(p), str(box)) \
    if os.path.realpath(p).startswith(str(box)) else None
fplan, fcard = T.prepare({"path": str(box)}, tier_of=ASK, allowed=in_box, framework=ON)
names = [Path(i["recording"]).name for i in fplan["items"]]
check("a folder plan lists the recordings directly inside it, in name order",
      names == ["Other.mp3", "Side A.mp3", "Side B.mp3"], str(names))
check("a recording whose transcript names it is skipped; a same-named other one is not",
      "Done before.m4a" not in names and "Other.mp3" in names
      and Path(fplan["items"][0]["output"]).name == "Other - transcript (2).md",
      str(fplan["items"][0]))
check("sub-folders, empty files and non-recordings are left out",
      "Deep.mp3" not in names and "Empty.wav" not in names and "letter.txt" not in names)
check("the folder card counts them, names them and says what was skipped",
      "Turn 3 recording(s)" in fcard and "Side A.mp3" in fcard
      and "1 that already have a transcript" in fcard and "1 that could not be used" in fcard
      and "Sub-folders are not looked in" in fcard and "carries on" in fcard, fcard)
check("preparing a folder wrote nothing", not (box / "Side A - transcript.md").exists())
before = len(T._load_jobs())
fout = T.run(fplan, spawn=lambda fn: None)
check("running a folder plan queues all of them under one batch",
      fout["ok"] and fout["count"] == 3 and fout["batch"].startswith("trb_")
      and len(T._load_jobs()) == before + 3
      and {j.get("batch") for j in T._load_jobs()[-3:]} == {fout["batch"]}, str(fout))
again = refused(lambda: T.prepare({"path": str(box)}, tier_of=ASK, allowed=in_box,
                                  framework=ON))
check("asking for the same folder again while they wait queues nothing twice",
      "no recordings to transcribe" in again and "3 are already being done" in again, again)
check("a stale folder card queues nothing that is already waiting",
      T.run(fplan, spawn=lambda fn: None)["ok"] is False)
row = T.status()["batches"][0]
check("status says how far the folder has got",
      row["batch"] == fout["batch"] and row["total"] == 3 and row["progress"] == "0 of 3 done",
      str(row))
T.work_queue(decode=fake_decode, transcribe=parts, labels=labels)
row = T.status()["batches"][0]
check("after the worker the folder reads finished",
      row["done"] == 3 and row["progress"] == "3 of 3 done - finished", str(row))
check("each recording got its own transcript beside it",
      (box / "Side A - transcript.md").exists() and (box / "Side B - transcript.md").exists()
      and (box / "Other - transcript (2).md").exists())
none_left = refused(lambda: T.prepare({"path": str(box)}, tier_of=ASK, allowed=in_box,
                                      framework=ON))
check("a finished folder asked for again has nothing left to do",
      "no recordings to transcribe" in none_left
      and "4 already have a transcript" in none_left, none_left)
check("the files the user had are untouched",
      (box / "Done before - transcript.md").read_text(encoding="utf-8").endswith("old words\n")
      and (box / "Side A.mp3").read_bytes() == b"a")

# The list never pushes out a recording still to do.
many = [{"id": f"tr_old{i}", "state": "done"} for i in range(T.MAX_JOBS_KEPT + 5)]
many.insert(0, {"id": "tr_first_waiting", "state": "waiting"})
kept = T._trim(many)
check("trimming keeps every waiting job and the newest finished ones",
      kept[0]["id"] == "tr_first_waiting" and len(kept) == T.MAX_JOBS_KEPT + 1, str(len(kept)))

# At most MAX_BATCH recordings per card, the rest next time.
big = tmp / "Big box"
big.mkdir()
for i in range(T.MAX_BATCH + 3):
    (big / f"t{i:03d}.mp3").write_bytes(b"x")
in_big = lambda p: (os.path.realpath(p), str(big)) \
    if os.path.realpath(p).startswith(str(big)) else None
bplan, bcard = T.prepare({"path": str(big)}, tier_of=ASK, allowed=in_big, framework=ON)
check("a folder over the limit takes the first MAX_BATCH and says the rest wait",
      len(bplan["items"]) == T.MAX_BATCH and "3 more recording(s) wait" in bcard
      and f"and {T.MAX_BATCH - T.CARD_NAMES} more" in bcard, bcard[:300])

# The startup plug-in: installs once, adds no route, resumes later.
class _Handler:
    def do_GET(self):
        return "get"

    def do_POST(self):
        return "post"


timers = []
real_timer = T.threading.Timer
T.threading.Timer = lambda delay, fn: timers.append((delay, fn)) or type(
    "_T", (), {"daemon": True, "start": lambda self: None})()
try:
    T._WORKER.pop("installed", None)
    said_install = T.install(_Handler, origin_ok=None, token_ok=None, read_body=None)
    said_twice = T.install(_Handler)
finally:
    T.threading.Timer = real_timer
check("install wraps no route and only schedules the pick-up, once",
      _Handler.do_GET(None) == "get" and len(timers) == 1
      and timers[0][0] == T.STARTUP_DELAY_SECONDS and "already on" in said_twice
      and said_install.startswith("transcripts"), str(timers))
import json as _json  # noqa: E402
plugin = _json.loads((HERE.parent / "plugins" / "ready" / "transcripts" / "plugin.json")
                     .read_text(encoding="utf-8"))
check("the ready plug-in names this module and its install",
      plugin["module"] == "jarvis_transcripts" and plugin["install"] == "handler", str(plugin))

# --- step 3: names for the speakers ------------------------------------------------
check("names are read as old = new pairs, in several spellings",
      T.parse_names("Speaker 1 = Grandma; Speaker 2 -> Uncle Joe, You = Tanner")
      == [("Speaker 1", "Grandma"), ("Speaker 2", "Uncle Joe"), ("You", "Tanner")])
check("a name with a colon or a bracket is refused", "cannot be a name" in refused(
    lambda: T.parse_names("Speaker 1 = Grand: ma")))
check("words that are not a pair are refused", "could not read" in refused(
    lambda: T.parse_names("Grandma")))
named_file = box / "Side A - transcript.md"
before_bytes = named_file.read_bytes()
nplan, ncard = T.prepare_names({"path": str(named_file), "words": "Speaker 1 = Grandma"},
                               tier_of=ASK, allowed=in_box, framework=ON)
check("the names card says what changes, how many lines, and the copy first",
      "Speaker 1 becomes Grandma (2 line(s))" in ncard and "File Guardian" in ncard
      and "never the words" in ncard and nplan["action"] == "transcript_speaker_names", ncard)
check("preparing the names wrote nothing", named_file.read_bytes() == before_bytes)
check("a speaker the transcript does not have is refused, naming the ones it has",
      "Speaker 9 is not a speaker" in refused(lambda: T.prepare_names(
          {"path": str(named_file), "words": "Speaker 9 = Bob"}, tier_of=ASK,
          allowed=in_box, framework=ON)))
check("a file Atlas did not make is never changed", "not a transcript Atlas made" in refused(
    lambda: T.prepare_names({"path": str(box / "Done before - transcript.md"),
                             "words": "Speaker 1 = Grandma"}, tier_of=ASK,
                            allowed=in_box, framework=ON)))
check("naming asks first too", "asks first" in refused(lambda: T.prepare_names(
    {"path": str(named_file), "words": "Speaker 1 = Grandma"},
    tier_of=lambda a: "auto", allowed=in_box, framework=ON)))
copies = []
nout = T.run_names(nplan, snapshot=lambda path: copies.append(Path(path).read_bytes())
                   or {"ok": True})
after = named_file.read_text(encoding="utf-8")
check("after the card the old version is copied first, then the names change",
      nout["ok"] and copies == [before_bytes]
      and "] Grandma: We lived by the river." in after and "] Speaker 1:" not in after
      and "] You: We lived by the river." in after, after)
check("the header lists the new names and remembers who was who",
      'speakers: ["You", "Grandma"]' in after
      and 'named_speakers: {"Speaker 1": "Grandma"}' in after
      and "Speakers: You, Grandma." in after, after)
check("the words people said are untouched",
      after.count("We lived by the river.") == before_bytes.decode().count(
          "We lived by the river."))
check("a stale card changes nothing", "changed after the card" in T.run_names(
    nplan, snapshot=lambda p: {"ok": True})["error"])
again_plan, _ = T.prepare_names({"path": str(named_file), "words": "Grandma = Nana"},
                                tier_of=ASK, allowed=in_box, framework=ON)
no_copy = T.run_names(again_plan, snapshot=lambda p: {"ok": False})
check("if the old version cannot be copied, nothing is changed",
      no_copy["ok"] is False and "Grandma" in named_file.read_text(encoding="utf-8"))
T.run_names(again_plan, snapshot=lambda p: {"ok": True})
renamed_twice = named_file.read_text(encoding="utf-8")
check("a second rename keeps the first label's history",
      'named_speakers: {"Speaker 1": "Nana"}' in renamed_twice
      and renamed_twice.count("named_speakers:") == 1
      and renamed_twice.split("\n")[0] == "---", renamed_twice[:400])

# The real File Guardian, in a private home: the copy really lands there.
os.environ["OPENJARVIS_HOME"] = str(tmp / "guardian-home")
os.environ["JARVIS_GUARDIAN_FOLDERS"] = str(box)
side_b = box / "Side B - transcript.md"
real_plan, _ = T.prepare_names({"path": str(side_b), "words": "You = Tanner"},
                               tier_of=ASK, allowed=in_box, framework=ON)
real_out = T.run_names(real_plan)
check("with the real File Guardian the rename happens and the old bytes are stored",
      real_out.get("ok") and "] Tanner:" in side_b.read_text(encoding="utf-8")
      and any(p.is_file() for p in (tmp / "guardian-home").rglob("*")), str(real_out))

# --- step 4: a clean copy, the original kept ---------------------------------------
check("um, uh and stutters come out of a line; nothing is added",
      T.clean_line_words("Um, so, uh, we we we lived by the river.")
      == "So, we lived by the river.", T.clean_line_words("Um, so, uh, we we we lived by the river."))
check("a line that was only a filler comes back empty", T.clean_line_words("Hmm.") == "")
messy = box / "Messy - transcript.md"
messy.write_text(T.render(recording="Messy.mp3", seconds=30, lines=[
    {"start": 1, "speaker": "Grandma", "text": "Um, we we we lived by the river."},
    {"start": 9, "speaker": "Grandma", "text": "Uh."},
    {"start": 15, "speaker": "You", "text": "Tell me uh more."}],
    speakers=["Grandma", "You"]), encoding="utf-8")
messy_before = messy.read_bytes()
cplan, ccard = T.prepare_clean({"path": str(messy)}, tier_of=ASK, allowed=in_box, framework=ON)
check("the clean card names the new file, roughly how many words come out, and the promise",
      "Messy - transcript (clean).md" in ccard and "About 5 word(s)" in ccard
      and "stay exactly as they are" in ccard
      and cplan["action"] == "transcript_clean_write", ccard)
check("preparing the clean-up wrote nothing", not (box / "Messy - transcript (clean).md").exists())
check("cleaning asks first too", "asks first" in refused(lambda: T.prepare_clean(
    {"path": str(messy)}, tier_of=lambda a: "auto", allowed=in_box, framework=ON)))
check("a file Atlas did not make is not cleaned", "not a transcript Atlas made" in refused(
    lambda: T.prepare_clean({"path": str(box / "Done before - transcript.md")},
                            tier_of=ASK, allowed=in_box, framework=ON)))
cout = T.run_clean(cplan)
clean_file = box / "Messy - transcript (clean).md"
clean_words = clean_file.read_text(encoding="utf-8") if clean_file.exists() else ""
check("the clean copy is a NEW file with the fillers out and the filler-only line gone",
      cout["ok"] and "[00:00:01] Grandma: We lived by the river." in clean_words
      and "[00:00:15] You: Tell me more." in clean_words and "Uh." not in clean_words
      and "# Transcript (clean) - Messy" in clean_words
      and 'cleaned_from: "Messy - transcript.md"' in clean_words, clean_words)
check("the original transcript is byte for byte the same", messy.read_bytes() == messy_before)
check("a clean copy is never cleaned again, and a cleaned transcript is skipped",
      "already a clean copy" in refused(lambda: T.prepare_clean(
          {"path": str(clean_file)}, tier_of=ASK, allowed=in_box, framework=ON)))
fclean, fccard = T.prepare_clean({"path": str(box)}, tier_of=ASK, allowed=in_box, framework=ON)
fnames = sorted(Path(i["transcript"]).name for i in fclean["items"])
check("a folder clean-up takes every Atlas transcript without a clean copy",
      fnames == ["Other - transcript (2).md", "Side A - transcript.md",
                 "Side B - transcript.md"]
      and "Skipped 1 that already have a clean copy" in fccard, str(fnames) + fccard)
fcout = T.run_clean(fclean)
check("the folder clean-up made one new file each and changed no original",
      fcout["ok"] and len(fcout["made"]) == 3
      and (box / "Side A - transcript (clean).md").exists(), str(fcout))

# --- step 5: stories and a Word draft of the book -----------------------------------
interview = T.render(recording="Farm.mp3", seconds=90, lines=[
    {"start": 1, "speaker": "You", "text": "Where did you grow up?"},
    {"start": 5, "speaker": "Speaker 1", "text": "On a farm by the river."},
    {"start": 9, "speaker": "Speaker 1", "text": "We had six cows."},
    {"start": 20, "speaker": "You", "text": "Wow."},
    {"start": 30, "speaker": "You", "text": "What was school like?"},
    {"start": 34, "speaker": "Speaker 1", "text": "Cold, & a long walk <in> snow."}],
    speakers=["You", "Speaker 1"], gaps=[{"start": 40, "reason": "busy"}])
named, _ = T.apply_names(interview, [("Speaker 1", "Grandma"), ("You", "Tanner")])
chapter = T.chapter_of(named, "Farm.mp3")
check("each question the owner asked starts a story, headed by the question",
      ("Heading2", "Where did you grow up?") in chapter
      and ("Heading2", "What was school like?") in chapter, str(chapter))
check("lines in a row from one speaker join into one paragraph, opened by the name",
      ("Normal", "Grandma: On a farm by the river. We had six cows.") in chapter
      and ("Normal", "Tanner: Wow.") in chapter, str(chapter))
check("a part that could not be transcribed is a plain note, never words",
      any(style == "Note" and "could not be transcribed" in w for style, w in chapter))
other_asks = T.render(recording="Porch.mp3", seconds=60, lines=[
    {"start": 1, "speaker": "Rosa", "text": "Tell me about the house on the hill."},
    {"start": 5, "speaker": "Speaker 1", "text": "It had a blue door. Do you know what we kept there?"},
    {"start": 9, "speaker": "Rosa", "text": "What did you keep there?"},
    {"start": 14, "speaker": "Speaker 1", "text": "Apples."}],
    speakers=["Rosa", "Speaker 1"], gaps=[])
porch = [w for style, w in T.chapter_of(other_asks, "Porch.mp3") if style == "Heading2"]
check("a family member who does the asking starts the stories too, and \"Tell me about\" counts",
      porch == ["Tell me about the house on the hill.", "What did you keep there?"], str(porch))
check("the chapter heading is the recording's name", chapter[0] == ("Heading1", "Farm"))
book_box = tmp / "Book box"
book_box.mkdir()
(book_box / "Farm - transcript.md").write_text(named, encoding="utf-8")
clean_farm, _r, _d = T.clean_text(named, "Farm - transcript.md")
(book_box / "Farm - transcript (clean).md").write_text(clean_farm, encoding="utf-8")
(book_box / "City - transcript.md").write_text(T.render(
    recording="City.wav", seconds=10, lines=[{"start": 1, "speaker": "Speaker", "text": "Hello."}],
    speakers=["Speaker"]), encoding="utf-8")
(book_box / "notes.md").write_text("# my own notes", encoding="utf-8")
in_book = lambda p: (os.path.realpath(p), str(book_box)) \
    if os.path.realpath(p).startswith(str(book_box)) else None
bkplan, bkcard = T.prepare_book({"path": str(book_box), "words": "Grandma's Stories"},
                                tier_of=ASK, allowed=in_book, framework=ON)
check("the book card names the new file, the chapters and that nothing is reworded",
      "Grandma's Stories.docx" in bkcard and "2 chapter(s)" in bkcard
      and "City, Farm" in bkcard and "1 chapter(s) use the clean copy" in bkcard
      and "Nothing is reworded" in bkcard and bkplan["action"] == "family_book_write", bkcard)
check("one chapter per recording, the clean copy chosen when there is one",
      [Path(s["transcript"]).name for s in bkplan["sources"]]
      == ["City - transcript.md", "Farm - transcript (clean).md"], str(bkplan["sources"]))
check("preparing the book wrote nothing", not (book_box / "Grandma's Stories.docx").exists())
check("a single file is refused: the book is made from a folder", "not one file" in refused(
    lambda: T.prepare_book({"path": str(book_box / "City - transcript.md")}, tier_of=ASK,
                           allowed=in_book, framework=ON)))
check("making the book asks first too", "asks first" in refused(lambda: T.prepare_book(
    {"path": str(book_box)}, tier_of=lambda a: "auto", allowed=in_book, framework=ON)))
bkout = T.run_book(bkplan)
docx = book_box / "Grandma's Stories.docx"
check("after the card ONE new Word file is made", bkout["ok"] and docx.is_file()
      and bkout["chapters"] == 2 and bkout["stories"] == 2, str(bkout))
import zipfile  # noqa: E402
import xml.dom.minidom  # noqa: E402
with zipfile.ZipFile(docx) as z:
    doc_xml = z.read("word/document.xml").decode("utf-8")
    names_in_zip = z.namelist()
xml.dom.minidom.parseString(doc_xml)
check("the Word file is a well-formed package with the story text escaped",
      "[Content_Types].xml" in names_in_zip and "word/styles.xml" in names_in_zip
      and "Cold, &amp; a long walk &lt;in&gt; snow." in doc_xml
      and "Chapter 2: Farm" in doc_xml and "Where did you grow up?" in doc_xml, doc_xml[:300])
check("the transcripts are unchanged by the book",
      (book_box / "Farm - transcript.md").read_text(encoding="utf-8") == named)
again_book, _ = T.prepare_book({"path": str(book_box), "words": "Grandma's Stories"},
                               tier_of=ASK, allowed=in_book, framework=ON)
check("a second book never overwrites the first", again_book["output"].endswith(
    "Grandma's Stories (2).docx"), again_book["output"])
check("a title with odd characters becomes a safe file name",
      T._book_title('Our: "Family" / Book?') == "Our Family Book"
      and T._book_title("") == T.BOOK_TITLE,
      T._book_title('Our: "Family" / Book?'))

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
    check("agent: naming speakers is decided under transcript_speaker_names",
          tool.gate_lookup_name({"action": "name_speakers"}) == "transcript_speaker_names")
    check("agent: a clean copy is decided under transcript_clean_write",
          tool.gate_lookup_name({"action": "clean_transcript"}) == "transcript_clean_write")
    check("agent: the book is decided under family_book_write",
          tool.gate_lookup_name({"action": "make_book"}) == "family_book_write")
    check("agent: both actions are in the tool's own list",
          {"transcribe", "transcripts", "name_speakers"} <= set(
              tool.schema()["function"]["parameters"]["properties"]["action"]["enum"]))
    st_plan, said = AG._prepare_my_files({"action": "transcripts"})
    check("agent: the list needs no plan of its own", st_plan == {"status": True} and said)
    listing = AG._run_my_files({"action": "transcripts"}, st_plan)
    check("agent: the list answers names and states", listing["ok"] and listing["jobs"])
    check("agent: run with no plan starts nothing",
          AG._run_my_files({"action": "transcribe"}, None)["ok"] is False)
    agent_box = tmp / "Agent box"
    agent_box.mkdir()
    (agent_box / "One.mp3").write_bytes(b"1")
    (agent_box / "Two.mp3").write_bytes(b"2")
    real_allowed = T._allowed
    T._allowed = lambda p: (os.path.realpath(p), str(agent_box)) \
        if os.path.realpath(p).startswith(str(agent_box)) else None
    real_tier, real_spawn = T._tier, T._ensure_worker
    T._tier = lambda action: "ask"
    T._ensure_worker = lambda spawn=None: None
    try:
        a_plan, a_card = AG._prepare_my_files({"action": "transcribe", "path": str(agent_box)})
        a_out = AG._run_my_files({"action": "transcribe", "path": str(agent_box)}, a_plan)
    finally:
        T._allowed, T._tier, T._ensure_worker = real_allowed, real_tier, real_spawn
    check("agent: a folder goes through the same door and queues every recording",
          "Turn 2 recording(s)" in a_card and a_out.get("ok") and a_out.get("count") == 2,
          str(a_out))

print(f"\n{len(PASSED)} ok, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
