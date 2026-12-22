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
- The chat door: `my_files` actions `transcribe`, `transcripts`,
  `name_speakers`, `clean_transcript` and `make_book` in
  `backend/jarvis_agent.py`
- The card's rows: the end of `jarvis-backend/jarvis_gate.py`, carried to an
  installed PC by `tools/repair_live_backend_gaps.py` (four gate actions:
  `recording_transcript_write`, `transcript_speaker_names`,
  `transcript_clean_write` and `family_book_write`, each tier "ask")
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

## Step 3: give the speakers names

A transcript says "Speaker 1", "Speaker 2" because Atlas does not know who the
voices are. Once you have read it, tell Atlas who is who, one transcript at a
time:

> In Tape 1 - transcript.md, Speaker 1 = Grandma; Speaker 2 = Uncle Joe

What happens:

1. **One approval card** names the transcript and each change, with how many
   lines it changes ("Speaker 1 becomes Grandma (214 line(s))").
2. After you approve, Atlas first saves the old version through the **File
   Guardian** (the same safety copy the notes editor uses), then changes only
   the names at the start of each line and in the header. The words people
   said are never touched.
3. If the copy cannot be saved, or the file changed after the card was shown,
   nothing is changed.

The header remembers who was who (`named_speakers: {"Speaker 1": "Grandma"}`),
so a second rename ("Grandma = Nana") still knows where the name came from, and
step 5 can use the names.

Rules: only files Atlas itself made (their header says `transcribed_on: "this
PC (Atlas)"`), only inside a listed folder, one card per transcript
(`transcript_speaker_names`, tier "ask"). A name is up to 40 characters, with
no colons, brackets or line breaks, because those would break the
`[time] Name: words` lines.

Honest limits:

- Speaker numbers are per recording. "Speaker 1" in Tape 1 may be a different
  person from "Speaker 1" in Tape 2, so each transcript is named on its own.
- If the speaker model was not there, every line says plain "Speaker", and
  naming it gives every line the same name. The card says so.

## How to field-test step 3

1. Open a finished transcript and decide who "Speaker 1" is.
2. Ask Atlas: "in <that file>, Speaker 1 = Grandma".
3. Check the card's line count looks right, then approve.
4. Open the file: the names changed, the words did not.
5. In the File Guardian (Settings), check the version before is listed and can
   be put back.

## Step 4: a clean copy, with the original kept

Real speech is full of "um", "uh" and "I I I". For reading, ask for a clean
copy of one transcript, or of every transcript in a folder:

> Make clean copies of the transcripts in D:\Family\Grandma tapes

What happens:

1. **One approval card** names the new files (`Tape 1 - transcript (clean).md`)
   and roughly how many words would come out.
2. After you approve, each clean copy is written as a **new** file beside its
   transcript. The original transcript is not changed at all.
3. What comes out: um, uh, hmm and similar sounds, and the same word said three
   or more times in a row ("we we we" becomes "we"). A line that was only "uh"
   is dropped. Nothing is added or reworded. These are the same fixed rules
   talk-to-type already uses (`jarvis_speech.clean_dictation`, from Handy), not
   a model.
4. A folder skips transcripts that already have a clean copy, so asking twice
   does nothing twice. A clean copy is never cleaned again.

Rules: only transcripts Atlas made, only inside a listed folder, one card per
transcript or folder (`transcript_clean_write`, tier "ask"), new files only.

Honest limits:

- "Like" and "you know" are left in. They are real words, and fixed rules
  cannot tell when they are filler.
- A repeat of two ("I I") is kept, because people sometimes say a word twice on
  purpose.

## How to field-test step 4

1. Ask Atlas for a clean copy of one finished transcript.
2. Check the card names a `(clean)` file, then approve.
3. Open both files side by side. The clean one should read the same, minus the
   um and uh. The original should be unchanged.

## Step 5: stories and a Word draft of the book

When a folder holds the transcripts you want, ask for the book:

> Make a book from the transcripts in D:\Family\Grandma tapes, called Grandma's Stories

What happens:

1. **One approval card** names the new Word file (`Grandma's Stories.docx`),
   how many chapters it will have and which recordings they come from.
2. After you approve, Atlas writes **one new .docx** in that folder:
   - a title page note, and a contents list;
   - **one chapter per recording**, each starting on a new page, named after
     the recording;
   - inside a chapter, **every question you asked starts a new story**,
     headed by that question. The answers follow, with lines in a row from the
     same person joined into one paragraph that opens with their name
     ("Grandma: ...").
3. Where a recording has a clean copy (step 4), the chapter uses it. Otherwise
   it uses the transcript as it is. Names from step 3 carry through, and Atlas
   knows which speaker is you even after you rename yourself.
4. **No model writes or rewrites a word.** The book is the transcripts' own
   words, arranged by fixed rules, so nothing grandma said is changed. Open it
   in Word to edit, reorder chapters and write the parts between the stories.

Rules: only transcripts Atlas made, directly inside one listed folder; one card
per book (`family_book_write`, tier "ask"); a **new** file only (a second book
with the same title gets " (2)"); the transcripts are not changed.

Honest limits:

- A "story" starts at a question **you** asked that ends in a question mark.
  If you did not ask questions, or your voice was not trained so you show up as
  "Speaker 1", the chapter is one long run of paragraphs. Name yourself in
  step 3 ("Speaker 2 = You") to fix that.
- Chapters are in the order of the recordings' names. Rename the recordings
  (or reorder in Word) to change it.
- Speech models mishear names and places. The book's first page says so; check
  them against the recordings.

## How to field-test step 5

1. Make transcripts for two or three recordings (steps 1 or 2), name the
   speakers (step 3) and make clean copies (step 4).
2. Ask Atlas to make a book from that folder, with a title.
3. Check the card: the right number of chapters, and which use clean copies.
4. Approve, then open the .docx in Word. Check chapters start on new pages,
   your questions are story headings, and the words match the transcripts.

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
