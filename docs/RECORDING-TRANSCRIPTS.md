# Recording transcripts (for the family book)

**Started 2026-12-12.** The owner plans a family book with their grandma, so
every recording has to become a written transcript. This page says what Atlas
does for that today, what it does not do, and how to try it on the real PC.

Status: **built, NOT field-tested.** Nothing here was run on the owner's PC or
phone when it was written. The tests use fixtures: a fake decoder and a fake
speech reader.

## Step 1: one recording becomes one transcript file

You ask in chat, on the PC or the phone, for example:

> Make a transcript of D:\Family\Grandma tapes\Tape 1.m4a

What happens:

1. Atlas checks the recording is inside a folder on your "Folders Jarvis may
   look in" list (Settings). If it is not, nothing happens.
2. **One approval card** names the recording and the new file it will make,
   `Tape 1 - transcript.md`, in the same folder.
3. After you approve, the work runs **in the background on the PC**. The chat
   is not blocked. A long recording takes a while.
4. Ask "how are my transcripts going?" at any time. The answer gives each
   recording's state (waiting, working, done, failed) and never its words.

The transcript file looks like this:

```
# Transcript - Tape 1

Recording: Tape 1.m4a (47m 12s). Transcribed on this PC.
Speakers: You, Speaker 1.

[00:00:04] You: Grandma, tell me about the farm.
[00:00:09] Speaker 1: We lived by the river until I was twelve.
```

The time is how far into the recording the line was said.

### What it reuses

- **Speech to text**: the same local model the rest of Atlas uses (sherpa-onnx
  Parakeet, English only), through `jarvis_media_read`. It stops at 10 minutes,
  so `jarvis_call_notes.transcribe_wav` feeds it 9-minute parts and stitches
  the times back together. A recording can be up to **4 hours**.
- **Who spoke**: the call recorder's own labelling. Your own voice is "You"
  when you have trained your voice in Atlas; other voices become "Speaker 1",
  "Speaker 2" and so on. Without the speaker model or your voice print, every
  line says "Speaker" and the file says why. Atlas never guesses a name.
- **Decoding**: the PC's own ffmpeg (a free audio tool) turns the recording
  into a private temporary WAV, which is deleted afterwards. A WAV that is
  already 16 kHz, mono, 16-bit needs no ffmpeg.

### The rules it keeps

- Only inside a listed folder.
- One card per recording, every time (`recording_transcript_write`, tier
  "ask"; the module refuses any other tier).
- A **new** file only. An existing transcript is never overwritten; a second
  one is named `Tape 1 - transcript (2).md`.
- The recording is never changed, moved or copied.
- Nothing leaves the PC. The words are not learned as facts about you.
- `[transcripts] enabled = "off"` in `jarvis-framework.toml` switches it off.

### Honest limits

- English speech only.
- Time stamps are per ~10-second window, so two people inside one window get
  one label.
- While Atlas is listening or speaking, the speech reader is busy. A part that
  stays busy is written as `(not transcribed: ...)`, never as invented words.
- It runs on the processor, not a graphics card. A long recording can take
  a good fraction of its own length.

### Where the pieces are

- `backend/jarvis_transcripts.py` (and its `jarvis-backend/` twin)
- The chat door: `my_files` actions `transcribe` and `transcripts` in
  `backend/jarvis_agent.py`
- The card's rows: the end of `jarvis-backend/jarvis_gate.py`, carried to an
  installed PC by `tools/repair_live_backend_gaps.py`
- Tests: `backend/test_transcripts.py`
- The restart pick-up: `plugins/ready/transcripts/plugin.json`, which calls
  `jarvis_transcripts.install()`
- The job list: `<settings folder>/recording-transcripts/jobs.json` (names
  and states only, never the words)

## Step 2: a whole folder at once

Name the folder instead of one recording:

> Make transcripts of everything in D:\Family\Grandma tapes

What happens:

1. **One approval card** lists every recording **directly inside** that folder
   (not its sub-folders), in name order: the first 25 by name, then "and N
   more". It says what it skipped and why.
2. A recording is skipped when a transcript beside it already names it (so
   asking for the same folder twice does not do anything twice), when it is
   already waiting in the list, or when it is empty or over 4 GB.
3. At most **200 recordings per card**. If there are more, the card says so;
   ask for the folder again once those are done and the next ones come up.
4. They are done **one at a time**, in the background. "How are my
   transcripts going?" now also gives each folder's progress, for example
   "7 of 23 done".
5. **Picking up after a restart.** If Atlas or the PC restarts, the ready
   plug-in `transcripts` picks the list back up about a minute after Atlas
   starts. Waiting recordings carry on by themselves. The one that was half
   done starts again from its beginning, because a transcript is written in
   one go at the end, so a half-written file is never left behind.

The plug-in adds no route and wraps nothing; it only restarts the list. It is
one of the folders under `plugins/ready/`, so it reaches the PC the way every
drop-in plug-in does.

### Step 2's honest limits

- Sub-folders are not looked in. Name each sub-folder to do it.
- Two recordings with the same name and a different type (`Tape 1.mp3` and
  `Tape 1.wav`) each get their own transcript (`Tape 1 - transcript.md` and
  `Tape 1 - transcript (2).md`); the header of each says which recording it is.
- If the list is restarted before Atlas has started properly (inside that first
  minute), asking "how are my transcripts going?" also picks it up.

## How to field-test step 2

1. Put three short recordings in one folder on your list, plus one sub-folder
   with another recording in it.
2. Ask Atlas to make transcripts of everything in that folder.
3. Check the card: three recordings named, the sub-folder not mentioned.
4. Approve. While the second one is working, restart Atlas.
5. Wait a minute or two, then ask "how are my transcripts going?". Check it
   says the folder is carrying on, and later "3 of 3 done - finished".
6. Ask for the same folder again. Check Atlas says there is nothing left to do.

## How to field-test step 1

1. Install ffmpeg on the PC, unless your recordings are plain WAV files.
2. Put one short recording (a minute or two) in a folder, and add that folder
   under Settings > "Folders Jarvis may look in".
3. In chat, ask Atlas to make a transcript of that file, by its full path.
4. Approve the card. Check it names the right file and the new file name.
5. Ask "how are my transcripts going?" until it says done.
6. Open the new `... - transcript.md` file. Check the words, the times and
   the speaker labels.
7. Repeat on the phone app, and with one long recording (over 10 minutes).
