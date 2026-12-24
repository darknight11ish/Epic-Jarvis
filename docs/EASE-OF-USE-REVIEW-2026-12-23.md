# Making Atlas easy: a review (2026-12-23)

The owner asked: *"make atlas more intuitive to easy. I want it to be easy to
use and understand. Not complex, and if there are complex ideas of tools, atlas
makes it easy to understand."*

**The answer.** Atlas's problem is not missing abilities. It shows too much at
once, uses its own private words, and does not explain them when asked. Three
changes would help most: a calmer main screen, simpler Settings,
and Atlas explaining its own words.

## Corrected the same day, against the open pull requests

The first version measured `main` with the test kit, which opens Settings with
"More settings" already pressed, and did not look at open work. Re-measured on
newest `main`, and on a throwaway copy with 25 of the 33 open pull requests
added:

- **Settings opens much shorter than first said:** 7,774 words, 307 things to
  press, about 25 screens. The 57 screens are only after "More settings".
- **The main window is unchanged by any open pull request:** still 42.
- **The 18 unanswered sentences are unchanged too.** For 4 of them Atlas now
  hands the model some facts about itself; for 14 it hands it nothing.
- **Already being done elsewhere, so not repeated here:** "Atlas, not Jarvis"
  (#2248, which now conflicts with `main` and needs refreshing), clearer card
  labels (#2364), calmer colours (#2367), and a design for a "search or change"
  bar in Settings (#2341, merged as a design, not built). Change C below should
  follow that design rather than start a second one.

Not in the throwaway copy: #2371, #2372 and #2374 (they clash with others), the
older drafts #2248 and #2301, and three that only change documents.

## How this was checked

The desktop pages were opened in a browser with the tests' made-up data and
measured (1280 x 800 for the main window). 30 beginner sentences were put to the
fast-answer matcher (`jarvis_quick.match`). Outside guidance was read as search
summaries, not full articles. **Not checked:** the phone's screens by eye (its
pictures could not be downloaded here), a real new user, and what the AI model
says to the sentences that have no written answer.

| Page | Words on it | Things to press | Height |
|---|---|---|---|
| Settings, as it opens | 7,774 | 307 | about 25 screens |
| Settings, after "More settings" | 17,136 | 605 | about 57 screens |
| Main window | 227 | 42, all visible at once | 1 screen |
| Brain, Memory page | 1,126 | 28 | scrolls |
| All features | 987 | 192 | about 10 screens |
| Quick bar | 51 | 9 | small, clear |
| First-run setup | 93 | 1 | small, clear |

The quick bar and first-run setup are already good. They are the model to copy.

## What makes it hard, worst first

1. **The main window shows 42 things to press before you have typed a word.**
   Several are the same thing twice: Brain has three buttons, Galaxy options two,
   and Today, Reminders and Settings appear in more than one place. It opens this
   way in the layout called "Just Talk". The box you type in is at the bottom,
   below all of it.
2. **Settings is one long page: about 7,800 words, or 17,000 with "More settings".** Search and the "Jump to" list
   help only if you know the name. Voice is in two groups ("Talk and voice" and
   "Voice and sound"); so are the "On this PC" and "Updates" links.
3. **Atlas cannot explain its own words quickly.** 18 of 30 beginner sentences
   have no written answer, so they go to the AI model, which may guess. Among
   them: "what is an approval card", "what is the brain", "what is a model",
   "what is Ollama", "I'm new, where do I start", "this is confusing", "explain
   that more simply", "where are my backups", "make the screen simpler", "switch
   to One box". "What does watch do" is answered as a question about Atlas's code.
4. **Private words on the screen.** "A rush latch is active", "confidence 0.82",
   "Expand core", "proxy", "HUD", "Held-out measurement (FRR and FAR)",
   "colibri", "print".
5. **Error messages meant for a developer.** "The PC answered HTTP 404". Running
   `apply-patches.ps1` is mentioned 110 times in the desktop's files and 105 in the
   phone's. An update button already exists; the message should offer that.
6. **Two names for one assistant.** The rule of 2026-11-18 is "Atlas" everywhere a
   person reads. "Jarvis" still showed 122 times in Settings, 27 in All features
   and 13 on the Memory page, sometimes in the same sentence as "Atlas". Some of
   those come from the tests' made-up data; the page's own text has 88 lines with it.
   The phone and backend code hold several hundred and several thousand more
   strings, not all of them shown to a person.
7. **Long explanations stand open.** 148 sentences in Settings are over 25 words.

## What the outside guidance says

- Show the few common things first and keep the rest one clear step away:
  it is easier to learn and causes fewer mistakes
  ([Nielsen Norman Group](https://www.nngroup.com/articles/progressive-disclosure/)).
  These are expert guidelines, not a test of Atlas.
- People do not know what an assistant can do. Suggested questions help, but are
  ignored when badly placed or not useful
  ([Nielsen Norman Group](https://www.nngroup.com/articles/prompt-suggestions/);
  [a study of Adobe's assistant](https://arxiv.org/html/2412.10933v1)).
- People stop reading warnings they see often
  ([University of California paper](https://escholarship.org/content/qt0zm6t1dg/qt0zm6t1dg.pdf)).
  So fewer and shorter cards protect better than more cards.

## What to change, in order

| | Change | Helps with | Size |
|---|---|---|---|
| A | **"What does this mean?"** A written, plain answer for each of Atlas's own words, in chat on both apps. "I'm new", "this is confusing" and "explain that more simply" always work. | 3 | small |
| B | **Calm main window.** The typing box, the face, one "needs you" line and one Menu button. Everything else moves into the Menu, once each. The present look stays as a layout. | 1 | medium |
| C | **Settings by topic.** About eight pages (Voice, Look, Privacy, Memory, Devices, AI and hardware, Notifications, Updates and backups), each switch with one short line and a "More about this" link. Search stays. | 2, 7 | large |
| D | **One plain-words sweep.** Swap the private words, turn "run apply-patches.ps1" into an Update button, and finish the change to "Atlas", with a test that stops them coming back. | 4, 5, 6 | medium |
| E | **Three suggested questions** under the empty box, picked from abilities that are switched on. | 3 | small |

**Not suggested:** the "Everyday / Rare" split in Settings (removed by the owner
on 2026-10-27), long tutorials, or taking abilities away. "One box" (2026-11-30)
is already most of B, so B can start from it. The phone needs B, C and D too,
after its screens have been looked at.

**How to tell it worked:** the main window shows 12 or fewer things to press; no
Settings page is over 3 screens; all 30 beginner sentences get a written answer;
"Jarvis" shows 0 times.
