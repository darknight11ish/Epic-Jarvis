# Tap a wrong word, pick the right one, and Atlas learns (research, 2026-12-22)

Read from `origin/main` at `a0bd6b3e3`. No code was changed, nothing was run
against Atlas, and no model was loaded.

## The short answer

**It can be built, on your own machines.** But the speech model Atlas uses now
(Parakeet, run by a library called sherpa-onnx) gives back **one** answer. It
does not give a list of "or did you mean" words. Atlas has to make that list
itself, from your own words and your past fixes.

Start with **Dictate and voice drafts**, where the words already wait in a box
before you send them.

## What Atlas does today (read in the code)

| Way of speaking | Can you edit before it is sent? |
|---|---|
| **Dictate** button (phone and desktop chat box, notes) | **Yes.** Words go into the box. |
| **Voice draft** (record in pieces; phone only) | **Yes.** Same. |
| **Talk** button (phone and desktop) | **No.** Sent as soon as the PC has written it down. |
| "Hey Atlas" listening | **No.** Sent at once. |
| **Talk-to-type** (into other PC programs) | Only afterwards, in that program. |
| **Live** (on your PC) | **No.** |
| Live with Gemini | **No**, and Google writes those words, so nothing below applies. |

- The PC writes the words for all of these except Gemini, and the phone when
  your PC is unreachable (your 2026-12-14 exception: the phone's own model or
  Android's offline one).
- **There is already a small word list.** `dictation_words` in
  `jarvis-framework.toml` fixes names after the model (`"cocoro=Kokoro"`). It
  works only for Dictate and Talk-to-type, has no screen in either app, and
  never learns.
- Dictation keeps no audio and no history. So suggestions must be worked out
  at the moment of writing down and sent back with the words.

## What the speech library can do

Checked in the sherpa-onnx source for **1.13.8**, the version installed here.

| Want | Result |
|---|---|
| A list of alternative words | **No.** A change that adds it is [still not merged](https://github.com/k2-fsa/sherpa-onnx/pull/3953). |
| How sure it was about each word | **Probably yes.** A score per word piece (`ys_log_probs`) is filled in by the decoder Atlas uses. Whether low scores really mean wrong words is **not tested**. |
| Telling it your words in advance ("hotwords") | **Yes, but not ready for us.** See below. |

**Hotwords.** A note from 2026-12-10 in `docs/DECISIONS.md` says this model
takes no hotword list. **That is out of date:** 1.13.8 does accept one for this
kind of model. It should still wait:

- It needs a slower, different search mode (`modified_beam_search`).
- In 1.13.8 that mode can **drop whole sentences**. The
  [fix](https://github.com/k2-fsa/sherpa-onnx/pull/4084) came later and is in
  2.0.4. Its own test figures (on the multilingual v3 model) still showed
  badly dropped speech unless one extra setting was also turned on.
- Another fault, where a boosted word
  [repeats many times](https://github.com/k2-fsa/sherpa-onnx/pull/4278), is
  still open.
- It needs a file (`bpe.vocab`) that is **not** in your model folder. I have
  not checked how to make it.
- Going from 1.x to 2.x also touches the voice Atlas speaks with.

## What Gboard does

Google's [help page](https://support.google.com/gboard/answer/11197787?hl=en)
says you tap a misheard word and pick a suggested one, or speak, type or spell
the fix. It says the feature "improves just for you" from your corrections, and
that this can be switched off. It says your speech stays on the device except
for two editing features.

Not verified: how Google picks the suggestions, where the learning runs, and
whether the Pixel 11 differs from what that page describes.

## Recommended design (same for both apps)

**On screen.** After Dictate, show a short "Heard" strip above the box with
each word as something you can tap. (A normal text box cannot easily react to a
tap on one word, especially on the desktop.) A tap shows:

1. up to three suggestions,
2. **Type it**,
3. **Always write it this way**.

Picking one changes the box. You still press Send yourself.

**Where suggestions come from**, best first:

1. fixes you made before,
2. your own words: the word list and names Atlas already remembers, matched by
   sound,
3. ordinary English words that sound alike (needs a pronunciation dictionary,
   for example CMUdict; its licence and size are not checked).

Suggestions will be weaker than Gboard's. Gboard's model was built for this;
ours is a guess made after the fact.

**Learning.** The PC saves "heard this, meant that".

- After the **same fix twice**, Atlas applies it by itself, marks the word, and
  lets you undo with one tap.
- A swap between two ordinary words ("their" / "there") is only ever suggested,
  never automatic.
- Learned fixes match the **exact** word. The current "one letter off" rule
  stays only for words you add by hand, so it does not start rewriting real
  words.
- A **My words** list in Settings on both apps: see, add, Forget.

**New pieces:** one small PC module (the list and the suggestions), one new
connection between app and PC for saving a fix and reading or forgetting the
list, extra fields on the dictation reply (words, scores, suggestions), and the
strip plus list in each app.

## Effort

| Step | What you get | Size |
|---|---|---|
| 1 | Tap-to-fix and learning for Dictate and voice drafts, **My words** list, both apps | Medium to large: about 3 pull requests (PC, phone, desktop) |
| 2 | Learned fixes also used for Talk, "Hey Atlas" and Live, plus **Fix and ask again** on a sent message | Medium |
| 3 | Underline words Atlas was unsure of (measure first) | Small |
| 4 | Hotwords: upgrade the library, then compare before and after on your own voice | Large, may not be worth it |

Step 2 needs care. A fixed, resent sentence no longer matches what the PC heard,
so it counts as **typed**, and may not be read aloud. That has to be designed.

## Privacy and safety rules to build in

- Fixes and word list stay on the PC, encrypted like chat history. The phone
  keeps no copy. Nothing goes to a cloud service.
- Only **your own tap** adds an entry. Never a model, a web page, an email or a
  document.
- No audio is saved for learning.
- Learned fixes never touch the wake phrase, "stop", or a spoken yes or no to an
  approval card. Otherwise a bad entry could turn other words into a yes.
- Forget is immediate, and "stop applying fixes" is one switch.
- A wrong word seen in a private sentence is private: only the two words are
  saved, not the sentence.

## Limits

- Talk-to-type types into other programs, so there is no word to tap. It only
  benefits from the learned list.
- A word the model mangles differently every time will not be learned by a
  replace list. Only hotwords could help there.
- Words written by the phone while the PC is off are not covered in step 1.
- This learns spelling and word choice. It does **not** train the speech model
  to your voice.

## Verified and not verified

- **Read in code:** how each way of speaking sends words; the word list; the
  sherpa-onnx 1.13.8 decoder, scores and hotword support; installed version
  1.13.8; the model folder's four files (no `bpe.vocab`).
- **Read on GitHub or Google's pages only:** the pull requests and their
  figures; Gboard's behaviour.
- **Not tested:** score usefulness, suggestion quality, hotwords, anything on
  a real voice. No tests were run.

## Your answers (2026-12-22)

1. **Tap-to-fix starts with Dictate and voice drafts.** Talk still sends at once.
2. **Atlas fixes a word by itself after the same fix twice**, marked, with undo.
3. **Teaching the speech model your words waits**, and only happens if learned
   fixes are not enough.

So the next build is step 1. It is not started.
