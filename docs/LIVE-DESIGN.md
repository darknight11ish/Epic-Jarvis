# Atlas Live: talking back and forth, and showing the camera (design)

Status: **built 2026-09-28 on the PC, the desktop app and the phone -
except the camera, which is built switched OFF** until the 12 GB card is in
and passes the photo test (the owner's answer 3). **Reviewed and fixed the
same day** (branch `studio-live-fixes`): four studio reviews
(`docs/studio-2026-09-28/live-review-{bugs,desktop,phone,audit}.md`) and
the owner's answers to their questions - see "What the reviews fixed"
below. What was built, what the owner answered, and what changed from the
design are in "What was built, and what changed" right after this
paragraph; the sections after it are the design as it was written,
corrected where the owner's answers or the reviews changed it. Nothing here
has run on the owner's PC or phone yet, and the phone's code has not been
compiled yet (only CI can build it). For the owner's decision of
2026-09-28 in `CLAUDE.md` ("Atlas Live": design voice and camera together
now). Written by the studio's designer against
`claude/jarvis-ai-assistant-research-ff37vy` (commit `2860995d`). Every
claim about today's code was checked in the file named next to it. Anything
marked **estimate** or **unverified** has not been measured on the owner's
PC or phone.

**In one paragraph:** Atlas Live is a conversation you start and stop. You
press **Live** (or say "Hey Atlas, let's talk"), and from then on you just
talk: no "Hey Atlas" before each sentence, and you can cut in while Atlas
is speaking. Under the hood it is the same voice path Atlas already has,
held open for the whole session: every sentence you say is still a complete
recording, still turned into words on the PC only, and one full sentence
(2.0 s or more) is checked to be your voice before any words are made from
it. That one check verifies the whole session, so later short replies are
trusted without a check, and ending Live ends that trust. On the phone you
can also turn on the **camera** and ask about what it sees; a picture is
taken only when you finish a question, goes only to your PC, and is never
saved. A "Live" sign is on screen the whole time on both devices. Approval
cards still need a tap. Nothing leaves your own devices.

**Live speaks in the ONE PC-wide voice** (2026-10-28). It always did - a Live
reply asks `/api/voice/say` for its sound exactly like any other reply, in the
built-in voice and speed set from either app (`docs/JARVIS-API.md` §15) - but
nothing on screen said which voice that was, so the owner's report (*"when i
change the jarvis voice in the android app it still stays the same in jarvis
live in the android app"*) was really about a setting being overridden
invisibly by a chosen personality, heard loudest in Live. The phone's Live
screen now names the voice it is speaking in, from the same read the Voices
screen uses, and says plainly when the PC has no voice engine and Live is
using the phone's own offline voice - the one case where a PC voice setting
cannot reach Live at all.

## What was built, and what changed (2026-09-28)

**Built** (build plan steps 1-4, 6, 8 and 9 below; step 7 only as far as
the gate):

- **The PC** (`backend/jarvis_live.py`, `live.patch`, `jarvis_speech.py`):
  one session at a time on one device; start, stop, "give me twenty more
  minutes", resume, mute; 30 minutes by default, never more than 2 hours
  ahead; the warning two minutes before; the 90-second quiet end (with a
  "Live ends soon - it's quiet" sign 15 seconds before, and "Resume Live"
  for 10 minutes after, continuing the same chat); `source=live` clips, with
  the session's first full clip checked for the owner's voice before any
  words and the session then trusted (no per-sentence check); the phrases
  ("Hey Atlas, let's talk", "Okay Atlas, that's all for now", "thanks,
  that's all", "that'll be all" and more) answered in `jarvis_speech.hear`
  without the model; `GET`/`POST /api/voice/live` (`docs/JARVIS-API.md`
  section 63) and the `live` event; Stop everything ends it; the camera
  gate (`camera_status`) and the photo test program
  (`jarvis_live_photo_test.py`).
- **The desktop app**: a Live button in the Atlas bar and a sign under it,
  an always-on-top badge ("Atlas Live · 24 min left", Mic off, End Live,
  Carry on, Resume Live), a tray row and a red mark on the tray icon, the
  microphone in Live mode (`live.rs`, `voice.rs`), the rules in
  `live-rules.js`, "How far Atlas Live is trusted" and "End Live when" in
  Settings -> Voice, and the one "Interrupting Atlas" setting there. **A
  hotkey since 2026-09-28** ("Start or end Atlas Live", Settings ->
  Shortcuts), off until the owner picks a key; the hint suggests
  Alt+Shift+L.
- **The phone**: a Live screen (Home -> Live, a strip on Home while Live is
  on, and a "Live" app-icon shortcut - long-press Atlas's icon), the Live
  microphone service with its notification (End Live, Mic off, Stop
  talking; stays on the phone), the rules in `voice/LiveRules.kt`, the Live
  trust setting on the Voice check screen and "Interrupting Atlas" on the
  Readiness screen.
- Both apps are held to one table, `live-cases.json`
  (`tools/gen_live_cases.py`) - the sign, listening, replies, the fixed lines,
  the interrupt setting, and (2026-10-17) every reason Live may end with, the
  PC's and the phone's words for it, and the reasons an app may send.

**The owner's answers, as built:**

1. Under "Only trust the talk button", Live is **trusted like the talk
   button by default, however it was started**. A voice setting,
   "Atlas Live", has three choices (the same words in both apps): **Trust
   Live fully** (default), **Only when I start it with the button** (a Live
   started by "Hey Atlas, let's talk" gets the "Hey Atlas" caution), and
   **Be as careful as with Hey Atlas**. A stricter choice is immediate; a
   looser one raises one approval card. How each session started is kept
   (`started_by`).
2. **Camera answers are read aloud like screen answers** (`read_camera` in
   the read-aloud list of both apps and the PC's `STEP_READS`).
3. **The camera is off and hidden** until the 12 GB card is in and the photo
   test passes; no words-only camera on one card. The phone's switch is
   built to appear only when the PC says the camera is ready; **taking the
   picture on the phone (CameraX, the CAMERA permission) is not built yet** -
   it can only be tested once the card is in.
4. **Live keeps the 2-second check** (no Balanced option for Live); the tap
   buttons cover quick answers.
5. **Side talk is ignored**: the model answers with the marker "[not for
   me]" when the owner is clearly talking to someone else; Atlas says
   nothing, shows at most "(not for Atlas)" (the answer before it stays on
   screen), and the turn is never learned from and never counted. **It is
   not kept in chat history at all** (the owner's answer of 2026-09-28,
   after the review: keeping it had been the builder's choice, not the
   owner's). An older history that still holds the marker shows it as
   "(not for Atlas)".
6. **Live pauses itself during a phone or video call** and carries on after.
   Phone: Android's audio mode (in a call or in communication) - no phone
   permission is needed for that. PC: Windows' own record of which program
   is using the microphone (`CapabilityAccessManager\ConsentStore\microphone`);
   when that cannot be read, the sign says "Atlas can't tell when you're on
   a call - use Mic off". "Listen anyway" opens the microphone during a
   call pause; a call or another program ending never undoes the owner's
   own Mic off.
7. **After a crisis turn, Live quietly gets more time** (the owner's answer
   of 2026-09-28, after the review): it does not end at its time limit
   until at least 30 minutes after the LAST crisis turn, skips the "minutes
   left" warning, and the quiet end is off for the rest of the session.
   Nothing is said or shown about it. The owner's End, "that's all", Stop
   everything, App lock, Windows' lock, the PC sleeping and Standby still
   end it. Both apps.
8. **One interrupt setting** (the owner's answer of 2026-09-28): "Interrupting
   Atlas" with **Interrupt by voice** (recommended), **By button only** and
   **Don't interrupt**, for Live and ordinary voice alike, where the old
   "Interrupt Atlas while it talks" switch was (desktop: Settings -> Voice;
   phone: the Readiness screen). It replaced that switch and "Interrupting
   Atlas in Live". Old choices carry over: the old switch turned off
   becomes "Don't interrupt", Live's "tap only" becomes "By button only". A
   setting of this device, no card either way; the words are in
   `live-cases.json`.
9. **"End Live when"** (the owner's decision of 2026-09-28, after the
   build): with App lock on, the PC ends Live **when App lock would ask
   again** (1 minute after the owner last touched an Atlas window; talking
   does not count) by default, or **only when Windows locks** - the looser
   choice raises an approval card, going back is immediate. The voice
   setting `live_end`, in Settings -> Voice. The phone has no such setting
   on purpose (`docs/ARCHITECTURE.md` section 8): it keeps App lock's own
   rule, which is already the stricter choice.
10. **Brain's old "Live" tab is now "Now"** on the desktop, so it is not
   confused with Atlas Live, and a Live change shows there as one readable
   line ("Atlas Live on this PC · 24 min left") instead of raw data.

**Also from the Gemini Live comparison:** tap buttons after a spoken
question ("Yes"/"No", or the choices it named), sent as TYPED words, never
on or for a card; "Heard you - thinking" at once when a sentence passes; a
Mic off button (sign "Mic off - Atlas can't hear you. Use Mic on to carry
on"; the session and its time carry on); interrupting by voice, or by
button only (then the microphone is closed while Atlas talks, and "Stop
talking" cuts it off) - since the review one setting with a third choice,
"Don't interrupt" (answer 8); a text box during Live (typed answers stay
typed); a test that a long answer after a tool call is spoken to the end. "Continue in Live" from History was **not** added: History
has no per-chat action row to put it in.

**Amended 2026-12-30 (the owner): an off switch for untrained Live.** "Use
Atlas Live without voice training" is off by default. Turning it on raises one
approval card; turning it off is immediate and ends such a session. With it on
and no voice print at all (voice check on, "only me" mode), a button, tray or
hotkey start gives an **untrained session**: never by voice; the PC only while
Windows is unlocked; the phone only while unlocked, and it must keep saying so
(the PC stops hearing it after 20 seconds of silence and ends the session after
60, or as soon as it says it locked). Anyone near the microphone, a TV too, may
be speaking, so the PC marks the chat turn `voice_unverified` and temporary: no
saved memories, no chat history, no learning, no online AI, and no earlier
answers go back to the model. By voice only timers, reminders and to-dos are
added, and only a timer cancelled; web searches, lights, plugs and fans ask on
a card; everything else
that acts or writes is refused; private answers are shown, not read aloud; a
spoken "yes" decides no card and cards are not read out; "more time" and "hold
on" are not obeyed; background errands are refused. Both apps say so for the
whole session and show a reason to train at first use, then at most weekly
while the PC stays running - a restart may show the first reminder again. Only
the owner's reminder choice is saved (as the `off` boolean in
`live/voice-reminder.json` and nothing else); when it was last shown and how
many times live in memory. Turning the switch on or off and its card add no
audit events. Rule A below holds whenever the switch is off.

**The rules review (A-M), as built:** A - no Live without a trained voice
print and the better voice model ("Atlas Live didn't start: it needs your
voice trained first - Settings, then Voice." on the PC; "- Settings, then
Train my voice." on the phone; both with a button that goes there); C - desktop App lock ends Live and stops
it starting, Stop always works; D - a locked phone's "let's talk" is ended at
once and says nothing; E - after a crisis turn the quiet timer does not end
Live, the help panel stays, and (answer 7) Live gets more time; a crisis
turn never feeds "suggest the bigger model" or any counter (an ordinary Live
turn counts like any turn - an earlier version of this line said no Live
turn did, which was wrong: `jarvis_agent.py` counts struggles for every
turn but crisis and side-talk ones); F/G - the microphone is really closed (the recorder released)
for a card, a stale link, Mute, a call and the lock - but NOT for a voice
pause (see "decisions" below); H - "Watch with me" pictures only for
questions asked at the PC; I - keeping the model loaded never overrides
Standby (on Standby Live says "Waking up, a few seconds"); J - the phone's
notification stays on the phone, shows no words anyone said, has End and
Mute; K - the photo test refuses cloud model names, and the crowd photo must
be a licensed stock photo; L - `read_camera` is in both apps' read-aloud
rules; M - the screen setting and card now say "your screen or the camera".

**The voice review (C1-C15), as built:** C1 commands long enough for the
2-second check ("Say 'give me twenty more minutes'"), and the model is told
not to end on a yes/no question; C2 too-short clips checked (never turned
into words) to tell "probably you" from someone else, the TV never makes
Atlas speak, and "say a bit more" does not reset the quiet clock; C3 "Didn't
catch that - say a bit more" on both devices; C4 after repeated refusals the
microphone keeps listening check-only, so the owner's voice carries on
without a tap, with "I'm having trouble recognising your voice - move closer
or retrain"; C5 the stop word on Live clips, the first 3 seconds of a reply
included; C6 the ending phrases; C7 the quiet warning and "Resume Live"; C8
only cards raised during THIS session pause Live; C9 "move it here?"; C10 a
lock that cannot be read pauses Live; C11 the phone's screen stays on on the
Live screen, and App lock ends Live only when it would lock the app again;
C12 pressing Live loads the everyday model (never over Standby), and "One
moment" when the first answer is slow; C13 the phone says "I've lost the link
to your PC." in its own offline voice; C14 up to 3 seconds of pause inside an
unfinished sentence, and a second thought before Atlas's first sound joins
the question; C15 another voice lowers Atlas's voice, and only the owner's
stops it. (Changed 2026-12-13 by the owner: another voice now PAUSES Atlas at
once and it carries on if the voice wasn't his; lowering the voice stays a
choice, "When you talk over Atlas in Live", in both apps' Settings.)

**Decisions made while building (say if you want them otherwise):**

- **Voice pauses keep the microphone open (C4 over G).** Rule G said the
  microphone closes in every pause; the voice review said the owner's own
  voice should resume a voice pause without a tap. Both can't hold, so a
  "Paused: other voices" pause keeps listening - every clip still checked,
  none turned into words unless it is the owner's. Card, link, Mute, call
  and lock pauses close it.
- **Which cards pause Live (C8):** cards raised since this session started
  (and any card whose time cannot be read, and an unreadable queue - fail
  closed); plus a card on screen in the app. Cards from before Live do not
  pause it. Memory-review cards are not approval cards and do not pause it.
- **App lock on the PC** ends Live when App lock would ask again ("Lock again
  after", 1 minute by default) - even if the owner is still talking but has
  not touched an Atlas window. Talking is not treated as being at the PC,
  because a recording could do it.
- **The desktop's fixed lines** ("I'm listening.") close the microphone while
  they play, so Atlas's own voice is not sent as a sentence.

**Left for later (not built):** checking each piece of a clip so a guest's
words overlapping the owner's are never turned into words (voice review
finding 8); a voice on the 2060; a hotkey; the phone's camera capture;
measuring anything on the owner's PC and phone (step 5). From the reviews'
idea lists, still not built: a dim "pocket" mode. **Built 2026-09-28 (the
owner's "Atlas Live extras, all yes")**: the PC hotkey, the phone's Quick
Settings tile, the headset button, "Live ended - Resume", the Bluetooth
headset microphone, "Talk about this in Live", and the phone's own "End Live
when" - see "The Live extras" at the end.

## What the reviews fixed (2026-09-28, branch `studio-live-fixes`)

Four studio reviews looked at the build: a bug hunt, a desktop play-test, a
phone play-test and the feature audit
(`docs/studio-2026-09-28/live-review-*.md`). Every finding was checked
against the code first; all of them were real. In plain words:

- **Live ended for the wrong reasons, or silently.** "That's it, thanks"
  or "I'm done" in answer to a question ended the session - bare
  confirmations no longer do (the ending phrases need "for now" or "with
  Live"). A status read could hide the PC having slept - the sleep check
  now runs every tick. Every end now says why in a whole sentence ("App
  lock came on."), the device says it aloud when Live ended by itself, and
  the owner's own End plays a short end tone.
- **Words with next steps.** "End Live" (never "Stop"), "Mic off"/"Mic on"
  (never "Mute"), "Listen anyway" during a call pause; every pause line
  says what happens next; "your PC", never "your desktop"; the start
  refusal names each app's own Settings place and has a button there.
- **Cards.** A card raised during this session - including one already on
  screen - closes the microphone on both apps; a card that was waiting
  before Live started neither pauses Live nor hides the tap buttons (the
  PC now sends `started_at`). The phone's "Show the card" opens Home, where the card is, instead of resetting the app.
- **Tap buttons** no longer come out garbled ("- the red", "One you
  mean"): a new rule, with the garbled examples in the shared table.
- **The phone**: interrupting by voice keeps what the owner said; one
  words-couldn't-be-made-out answer no longer stops the microphone; Unmute
  during a call is no longer undone; End from the notification is retried
  until it lands, and the screen never claims Live is on after it; after a
  link drop Live says "I'm back" or gives up plainly; typing and tapping
  count as the conversation going on; the Live screen lets the phone sleep
  and lock once Live has ended; "Hey Atlas" while Live is on the PC says
  so and offers to move it; the talk button during Live says "Atlas Live
  is already listening - just talk"; a strip on Home, an app-icon shortcut,
  and screen-reader announcements.
- **The desktop**: Esc hides the bar but keeps the conversation; side talk
  keeps the answer on screen (the crisis help panel included); the badge
  shows why Live is paused on a second row, follows the theme and text
  size, and opens the bar when clicked; "Resume Live" shows after the bar
  reopens; the "ended" strip goes away after 15 seconds; "One moment" goes
  through the same once-per-question rule and closes the microphone while
  it plays; the "I heard you" sound plays in Live (under its switch); a
  "20 more minutes" button in the last 5 minutes; "Hey Atlas" listening
  is restored exactly as it was when Live ends or fails to start; Live on
  the phone shows in the Atlas bar; the 200% text size no longer squeezes
  the typing box.
- **Both apps' settings and lists**: one "Interrupting Atlas" setting
  (answer 8); "How far Atlas Live is trusted" as the heading; "Start
  Atlas Live - does it without asking" is a fixed row in "What asks
  first" (it never asks: starting a conversation you can end at any time
  is not an action).
- **Docs**: JARVIS-API section 16 lists `hands_free_live` and `live_end`;
  the wrong "no Live turn feeds suggest the bigger model" line is fixed;
  JARVIS-TODAY no longer says Live is being built.

**Still to check on the real devices** (code written, not run): whether
the bar shows answers without taking focus on Windows (review finding 10),
whether Android notices a call that starts while Atlas talks (B6), and
"let's talk" from a pocket (B7). TalkBack's own voice can reach the open
microphone during Live; the voice check refuses it, but it can cause
"Paused: other voices" - not fixable from the app.

## Four things to know first (some are bad news, said plainly)

- **A turn will take about 2-4 seconds, not "a second or two".** The
  decision's wording is more hopeful than the numbers. Atlas's own estimate
  for "you finish speaking, Atlas starts talking" is already 2.5-4 s
  (`docs/JARVIS-API.md:2755-2757`; `backend/jarvis_voice_flow.py:627`). Live
  does not make any step slower, but it cannot make them faster by itself
  either (§4 has the breakdown and what could help). With the camera on it
  is slower still, about 3.5-7 s (**estimate**).
- **Very short replies ("yes", "no", "okay") will be refused.** The voice
  check needs at least 1.5 seconds of speech at the Balanced setting and 2
  at Very strict (`backend/rebuilt/jarvis_voice.py:647`), measured with a
  little quiet either side, so about one second of actual words. A shorter
  clip is refused before it is checked or turned into words
  (`backend/jarvis_speech.py:1729`). This already happens after "keep
  listening after a question"; in a conversation it will happen more. The
  design keeps the rule (§3.4) because the evidence says a shorter clip
  cannot be checked: in the one test so far, the stand-in owner was
  recognised only from 2-second clips, never from 1.2 or 1.5-second ones
  (`backend/README.md:7600-7606`, synthetic voices, not the owner's).
- **On the phone, Live sends every sentence said near it to the PC.** Today
  the phone's hands-free listener sends nothing until its own "Hey Atlas"
  spotter fires (`service/WakeWordService.kt:61-72`). In Live there is no
  phrase to wait for, so each sentence the phone hears goes to the PC to be
  checked. It stays on your own devices (Tailscale/Meshnet), and a voice
  that is not yours is never turned into words - but it is more of the
  room's sound travelling than before, and it costs battery (**unmeasured**).
- **The camera wording in the decision reads two ways.** It says both "with
  one card it reads text only" and "the camera part stays off until the
  card is in and a photo test passes". This design follows the second
  (camera off until the second card passes) and asks you to confirm
  (question 3).

## 1. What it is, and what it reuses

Live is not a new voice system. It is one new thing - **a session that holds
the listening window open** - wrapped around parts that already exist:

| Already built | What it does today | In Live |
|---|---|---|
| "Hey Atlas" (`jarvis_wakeword.py`) | Starts a spoken question | Not needed between turns; can start Live ("Hey Atlas, let's talk") |
| The listening window after a bare "Hey Atlas." (`jarvis_speech.py:725-779`, 8 s, used once, per microphone) | The next sentence needs no phrase | **Held open for the whole session**, for that one device only |
| Keep listening after a question (`jarvis_speech.py:836-912`; phone `VoiceSession.kt:219`, `WakeWordService.kt:270`) | After an answer ending in "?", the reply needs no phrase | Every answer is followed by listening, question or not |
| The owner voice check before any words (`jarvis_speech.py:32`, `:1755`, `:1788`, then speech-to-text at `:1800`) | Refuses other voices before transcribing | **Once per session** - the first full clip verifies it; a later 1.5-2.0 s clip is trusted without a check (2.0 s+ clips still get the silent spot check) |
| Smart Turn, "finished or only paused?" (`jarvis_speech.py:1048-1049`: ask after 200 ms of quiet, wait up to 2 s) | Ends a hands-free sentence | Ends each Live turn |
| Interrupting by talking (`jarvis_voice_flow.py:1-35`, `barge_in`, never transcribed; apps pause first, decide second, `VoiceFlow.kt` 0.5 s onset, 3 s grace, ~2 s clip) | Stops Atlas for your voice or "stop" | The same, always on in Live where the device can do it |
| Telling the model it was interrupted (`JARVIS-API.md` §17.7) | The next question says where you stopped it | The same |
| Spoken-style answers (`jarvis_agent.py:2872`, `SPOKEN_NOTE` :4239) and speaking from the first comma (`speech-pieces.js`, `SpeechText.kt`) | Short answers, speech starts early | The same |
| "One moment." and "I heard you" | Fillers while you wait | The same switches, unchanged |
| The spoken card lines (`net/CardWords.kt:48-52`) | "I need your OK for that. There's a card on your screen." | The same (§6) |
| A photo sent with a question (`net/ChatPicture.kt:10-48`: in memory, metadata dropped, 1920 px cap, only to the PC) | Phone chat pictures | Camera frames use exactly this path |
| Reading a picture's words on the PC (`jarvis_ocr.py`, Windows' own text reader, at most 4,500 characters, `:56`) and the second card's Pictures lane (`jarvis_second_card.py:20`, `:271`) | One card: words only. Two cards: a picture model | The camera's two modes (§5) |

What Live adds is small: a **session** (start, stop, time limit, the sign),
a new clip source `live` on the existing `/api/voice/utterance` route, and
the phone camera screen.

## 2. Starting, stopping and the sign

**Starting (no card).** Starting Live is the owner's own act, like pressing
the talk button or starting "Watch with me" (`docs/SCREEN-DESIGN.md` §5, "No
card to start"). It needs no approval card, and it does **not** need the
"Hey Atlas" switch to be on. Ways to start:

- **PC:** a **Live** button next to the microphone in the Atlas bar; a tray
  row; an optional key (Alt+Shift+L suggested, unbound by default -
  Alt+Shift+S, N, W, X and F are taken) - **built 2026-09-28**
  (`hotkeys.rs` `toggle_live`; held on a stale link and under App lock like
  the tray's row; End never held).
- **Phone:** a **Live** button on Home; an app-icon shortcut; **a Quick
  Settings tile** (2026-09-28: End in the tile, Start through the app after
  App lock); "Resume Live" from the "Live ended" notification; "Talk about
  this in Live" from the Share sheet.
- **By voice:** "Hey Atlas, let's talk" (or "go live"), answered by the
  PC's speech route (`jarvis_speech.hear`, as built) without the model, on the device that heard it. Only
  words that passed the owner check can start it. **The model gets no tool
  that starts Live**, so nothing it reads, and no schedule, can start one.
- Not while the event stream is stale (rule 4), not while App lock would ask
  for the fingerprint, PIN or Windows Hello (both devices), and not until
  the owner's voice is trained (the PC refuses it with "Atlas Live needs
  your voice trained first - Settings -> Voice check.").

**The sign, the whole time:**

- **PC:** a small always-on-top badge, "Atlas Live · 24 min left · Stop",
  and a Live mark on the tray icon. The same badge window "Watch with me"
  will use (`SCREEN-DESIGN.md` §2) - built once for both.
- **Phone:** the Live screen (Atlas's face, your words and its answer as
  captions, time left, Camera and End buttons); and, when you leave the
  app, an ongoing notification "Atlas Live · 24 min left · End" - the
  shape of the chatbot notification (`ARCHITECTURE.md:1572`). Android's own
  microphone indicator shows too, as it does for hands-free listening today
  (`WakeWordService.kt:83-87`).
- The sign also says when Live is **paused** and why: "Waiting for your tap
  on the card", "Paused: other voices", "Paused: link lost".

**Stopping - any of these ends it:**

| How | Notes |
|---|---|
| The **Stop / End** button (badge, tray, Live screen, notification) | Always works, even with App lock on |
| **Stop everything** (the desktop key Alt+Shift+X, the phone's button) | Live registers a stopper, like "Watch with me" does (`jarvis_screen.py:143`, `:1032-1033`) |
| Saying "bye", "that's all", "stop Live" | Must pass the owner check, like any command. Plain "stop" still only stops Atlas talking, for anyone, as today |
| **Quiet for 90 seconds** after Jarvis last spoke (proposed) | Long enough to think or fetch something; short enough that an open microphone is not forgotten. A soft end tone, and "Live ended - it was quiet". The clock does not run while Atlas is still answering a question (at most 5 minutes) |
| **The time limit**: 30 minutes by default; "give me twenty more minutes" extends it, never to more than 2 hours ahead | The same numbers as "Watch with me" (`jarvis_screen.py:115-117`). Atlas says once, 2 minutes before: "Two minutes left. To keep going, say: give me twenty more minutes." (long enough for the 2-second check) |
| **PC:** Windows locks or sleeps, or App lock would ask again | As for "Watch with me". A lock the app cannot read pauses Live instead |
| **Phone:** App lock would lock the app again, or the phone restarts | Live never restarts by itself |
| **Standby** begins during Live | Live ends; starting Live on Standby says "Waking up, a few seconds" |

**Phone screen off, or leaving the app (proposed):** the **camera stops at
once**; the **voice carries on**, like a phone call, with the ongoing
notification. Answers that must stay on screen say "It's on your screen"
and wait in the app. With **App lock** on, Live ends when App lock would
lock the app again ("Lock again after"), not the moment the screen goes off
(as built; the voice review, C11). While the Live screen shows, the screen
stays on. Android
allows this: the hands-free listener already keeps a microphone service
running with the screen off (`WakeWordService.kt:824`, foreground service
type microphone).

**The microphone service, and the end that accused him (2026-10-17).** The
owner's Pixel 9 starts Live, hears nothing, and ends with "Atlas Live ended -
You ended it." above "Android did not let Atlas Live listen from the
background." Two different events had shared one sentence:
`startForeground(..., MICROPHONE)` was refused (Android 14+ will not start a
microphone service from the background), and an end nobody supplied reached
the PC as `why: "owner"`, whose words ARE "You ended it.". **Fixed in the
code, NOT device-verified:** the phone classifies the failure at the catch - a
`ForegroundServiceStartNotAllowedException` is `fgs_refused`, a
`SecurityException` is `mic_permission`, anything else `mic_stopped` - and the
PC words each one (`APP_END_REASONS` / `END_WORDS`); an unknown or missing
reason is now `unknown` ("Live ended.") and never `owner`. The decision is ONE
pure function (`LiveRules.stopForClasses`), so its JVM test runs without a
device, and `live-cases.json` carries every reason, both word sets and the
reasons an app may send - read by the phone's JVM test and
`backend/test_live.py` alike. What this does NOT do is make Android allow the
service: the next attempt will now SAY which refusal it was (the end screen
names Android or the permission), and that answer is what any "start it from
the front" fix must wait for.

**Only one Live session at a time.** Starting Live on the phone ends one on
the PC, and the other way round. While Live runs on one device, "Hey Atlas"
on the **other** device is not answered: that device offers "Live is on your
phone - move it here?", and one tap moves Live there (as built; the voice
review, C9).

## 3. The conversation loop

### 3.1 One turn

1. **Listen.** After Atlas's answer finishes (or when Live starts), the
   device listens. It cuts your sentence with Smart Turn, exactly as the
   hands-free listener does today.
2. **Send the clip** to `/api/voice/utterance?source=live&mic=phone|desktop`.
   The PC runs every step it runs today, in the same order (`jarvis_speech.py`
   docstring, `:32-67`): is there speech (Silero), is it long enough (§3.4),
   **is it the owner**, and only then speech-to-text. The one difference: a
   `live` clip needs no "hey Atlas" while that device's session is on,
   exactly like a clip in today's listening window (`:1697`). A `live` clip
   with no session on is refused, never transcribed.
3. **Answer.** The words go to the chat as a spoken question
   (`provenance: "voice"`), with a camera picture if the camera is on (§5).
   Spoken-style answer, speech from the first comma.
4. **Back to 1.** No "hey Atlas", no button.

### 3.2 Interrupting

The existing barge-in, unchanged: while Atlas speaks, half a second of
speech pauses the reply at once, about 2 seconds of it go to the PC as
`source=barge_in` ("was that the owner, or the word stop?" - never turned
into words, `jarvis_voice_flow.py:13-35`), and the reply stops for good or
carries on. When you were the one who spoke, what you said after that is the
next Live clip. It needs the device's echo canceller: on the phone Live uses
the voice-call microphone path the barge-in listener already uses
(`WakeWordService.kt:464-478`); on a phone without an echo canceller,
interrupting works only with "stop" or the End button, and the Live screen
says so. **As built after the review:** one "Interrupting Atlas" setting
decides this for Live and ordinary voice alike - by voice, by button only,
or not at all (the owner's answer 8, above).

### 3.3 The TV, other people, and Atlas's own voice

- **Other voices** are refused by the voice check before any words exist
  until the session is verified; after that a 2.0 s or longer clip is still
  spot-checked, and a failed one ends the session's trust, but a 1.5-2.0 s
  clip is trusted unchecked - so a short remark from someone else in the room
  can be taken for you. Nothing of a refused clip is kept.
- **Atlas's own voice** coming back through the speaker: during speech it
  only ever reaches the barge-in check, which compares it with Atlas's
  voices and keeps talking (`jarvis_voice_flow.py:432-441`); after speech, the
  voice check refuses it.
- **Repeated refusals (proposed):** after 3 refused clips in a row, the sign
  shows "Hearing other voices - only yours counts" (nothing is said). After
  10 in a row, or 2 minutes with only refused clips, Live **pauses** ("Paused:
  other voices", one tone; tap to carry on). Pausing stops the phone sending
  the room's sound to the PC when you are not the one talking.

### 3.4 Too-short replies

Kept as they are (the evidence is in "Four things to know first"). What
changes is only how it is said: instead of the long reason sentence
(`jarvis_speech.py:1609-1611`), Live says a short line once - "Say a bit
more, so I can tell it's you." - and shows the full reason as a caption. Not
more than once a minute, so a room of short noises does not make Atlas
chatter.

### 3.5 "Only trust the talk button" - the owner's call (question 1)

The strict hands-free setting decides whether a turn that did not come from
the talk button may read memories, private or sensitive answers aloud, and
may save facts without a card (`jarvis_voice.py:592-601`, `hands_free_trusted`
at `:1905-1915`). **A new `live` source is not the talk button, so today's
code already treats it like "Hey Atlas" under the strict setting** - it
fails closed for any source it does not know (`:1913-1915`).

- **The owner chose otherwise (2026-09-28), and it is built that way:**
  Live is trusted like the talk button by default, however it started,
  with the three-choice "Atlas Live" setting for more caution (see "What
  was built, and what changed"). The risk the proposal named is real and
  is said on the setting's card: a recording of your voice played near the
  open microphone would pass the voice check (which cannot tell a recording
  from you - `JARVIS-API.md` §16).
- Under the default setting, "Same as the talk button", nothing changes
  either way: Live turns are trusted like the talk button.

### 3.6 Read aloud or kept on screen

**Every existing rule applies unchanged**, in the same order
(`JARVIS-API.md` §16, "What the apps must do about private answers"): answers
from email, calendar, notes, documents or any tool not on the read-aloud list
stay on screen ("It's on your screen."); a sensitive saved fact keeps an
answer on screen unless you allowed it; answers about the screen follow the
2026-09-28 rule; web search, weather and home status are read aloud, as are a
page handed over (`read_web_page`) and - since 2026-11-02 - `feature_guide`.
**Why `feature_guide` is safe to add** (the owner's answer, "Yes, speak
capability answers"): the guide reads Atlas's own shipped feature list and its
own on/off switch states, never the owner's data, and it changes nothing - no
card and no outside text - so a spoken Live question answered from it is now
spoken instead of pointed at the screen. That supersedes the 2026-09-27 list
restriction for this one read-only tool only; every other tool it keeps on
screen is unchanged, and the sensitive-fact, private-question and event-stream
rules come first exactly as before. The utterance reply for a `live` clip
carries the same `private_aloud`, `memory_aloud`, `sensitive_aloud` and
`screen_aloud` fields as any clip (`jarvis_speech.py:1757-1786`).

**Say it, do not point at the screen (the owner's request of 2026-11-01: "it
will say 'it's on your screen' when it'd clearly capable of reading the info
out loud").** Two things were wrong, and only one of them was the wording:

- **A clip on the session's own verification lost its read-aloud flags.** With
  one verification covering the session (4.1), a 1.5-2.0 s clip answered
  `memory_aloud: false` even though the session's own check had just proved the
  voice - so an answer that used what Atlas remembers (read aloud by default,
  the owner's choice of 2026-09-24) said "It's on your screen" instead. The
  strictness the session's real check earned now travels with those clips, so
  the flags answer as they did for the clip that passed. The settings still
  decide (`memory_on_screen`, `privacy: voice_is_enough`, `sensitive_aloud`),
  and a sensitive saved fact still stays on screen unless the owner allowed it.
- **The Live instruction to the model says it too** (`jarvis_live.MODEL_NOTE`,
  the one note added to a spoken Live turn): when it already has the answer in
  hand - a tool result, a page it read, a quick fact, a list - it says it, and
  a screen line is **never** the answer. **Tightened 2026-11-05** after the
  owner's next report (`OWNER-REPORTS-2026-11-04-LIVE.md` item A: "it said
  it's on your screen as the answer instead of reading it out"): the note used
  to allow a screen line for "a table of numbers, a picture or a long list",
  and a long list is exactly what he was asking for. It now asks for the key
  answer in one to four clear sentences and, for a list or a table, the first
  five items or rows read aloud as plain prose and then how many more there
  are - with no Markdown, no bullets and no table in what it writes.
- **The final-step persona hint says it too, and now really reaches a Live
  turn** (`jarvis_manner.post_history_hint(spoken_live=True)`, inserted by
  `jarvis_agent.with_manner_note`). The spoken clause existed since 2026-11-01
  but the agent never passed the `live` mark, so the hint nearest the question
  said nothing about the screen in a long Live session. It does now.

**What deliberately did NOT change in that 2026-11-01 change:** the apps' own
read-aloud rules, the private/email/calendar/notes list, the screen rule and
the sensitive-fact rule. An answer the PC marks as staying on screen still
stays on screen, and the one fixed line is still "It's on your screen." - the
change is that a Live session the owner verified no longer loses the facts its
own check earned. **The per-tool list itself changed once, on 2026-11-02**,
when `feature_guide` joined it by the owner's decision above
(`decisions.d/2026-11-02-speak-capability-answers.md`); nothing else on the
list moved, and no tool was taken off it.

**The 2026-11-05 tightening touched no permission, no route and no app.** No
formatter in either app replaces a list or a table with a screen pointer: the
desktop's `stripMarkdownForSpeech` strips markup and drops code blocks, and
otherwise speaks the answer as written; the fixed "It's on your screen." is
`private-speech.js` / `PrivateAloud.ON_SCREEN` when `mayReadAloud` says the
answer is private. The money answers' own spoken lines (`jarvis_spending`,
`jarvis_retirement`) still keep their figures on screen - that is the
sensitive-fact rule, not wording - and a fast-path answer in Live is the typed
answer word for word (`test_live_parity.py`).

**Camera answers need a rule (question 2).** Today there is none: the PC
records its reading of a picture's words as a reading tool
(`jarvis_agent.py:4937`, `read_picture_text`) but, as far as I can see,
sends no `step` event naming it (`STEP_READS` holds only `read_screen`,
`:3165`), so the apps cannot tell; and the second card's picture model runs
no tool at all. **The owner's answer (built):** treat a camera answer exactly like an answer
about the screen - read aloud unless a sensitive fact was used or the strict
setting says otherwise - by adding the camera read to `STEP_READS` and to the
shared read-aloud table (`private-aloud-cases.json`).

### 3.7 Chat history and learning

- **Started in the middle of a chat, Live carries that chat on** (the owner's
  decision, 2026-12-24): same conversation id and the same earlier turns, with
  "Carrying on ..." and **Start new instead** beside it (which ends the session
  and starts one in a new chat). Not a temporary chat or a game, and not a chat
  that has been quiet past the owner's own "starts after" wait.
- **One Live session is one chat**, kept in history like any chat by default
  (voice transcripts included, as decided 2026-09-24), encrypted on the PC. A
  temporary chat stays temporary.
- **Learning** from Live's spoken turns works as for any voice turn (and
  under the strict setting, like "Hey Atlas"). A question sent **with a
  camera picture** is already marked by the PC as "came with a picture", not
  the owner's own words (`jarvis_agent.py:2884-2889`), so no fact is saved
  from it without a card (`jarvis_auto_learn.py:568`). The spoken-style
  answer still applies to it: that reads the app's own `voice` tag
  (`jarvis_agent.py:2872`), not the picture mark.
- **Side talk** (the owner's answers, 2026-09-28): a remark to someone else
  gets the marker "[not for me]" from the model; it is never spoken, never
  learned from, never counted, and **not kept in chat history at all**
  (`jarvis_chat_log.record_turn` leaves it out). An older history that
  still holds the marker shows it as "(not for Atlas)".
- **After a crisis turn** the quiet timer does not end Live, Live gets at
  least 30 more minutes from the last crisis turn with no "minutes left"
  warning, and the crisis turn never feeds "suggest the bigger model" or any
  other counter. An ordinary Live turn counts like any turn.
- **Never kept:** the audio (as today), camera pictures, and the words read
  from them - only your question's words and Atlas's answer
  (`jarvis_chat_log.py:48`: "A picture: its words only ... The picture
  never.").

### 3.8 The same powers as a typed turn (2026-11-01)

The owner's request: *"also, id like javis live to be able to reasonably do
anything that jarvis can do through chat."* A Live turn is an ordinary chat
turn with two marks on it (`live: true`, `provenance: "voice"`), so it always
had the same tools, the same gate and the same cards - but until 2026-11-01 it
was **shown** a narrower tool list - the model was never told a hidden tool's
name or its arguments, so a spoken request would not reach it in practice,
even though the gate would still accept a call to any allowed tool.

**What was wrong (measured on `1861485da`).** A Live turn's offer was cut to
`[live] tool_limit` (6), and the cut also applied to the diet's full-list
fallback. For words no tool's hints recognised - "book a table for two at the
italian place" - a typed turn was shown **32** tools and a Live turn **6**; 26
were hidden, including `notes_search`, `append_obsidian_daily`,
`create_joplin_note`, `set_timer`, `set_reminder`, `todo_add`, `todo_done`,
`send_email`, `change_setting`, `feature_guide`, `connect_account` and
`propose_plan`. A question matching many tools showed 12 typed and 6 spoken; a
multi-step question showed 9 and 6. The per-conversation list carried forward
for the prefix cache was capped at `min(9, 6) = 6` - three smaller than typed
chat's 9 - as well.

**What it is now.** A Live turn is shown exactly what a typed turn is shown for
the same words: the same top-K diet, the same full-list fallback, the same
carried list. `jarvis_live.LIVE_TOOL_FLOOR` is typed chat's own
`TOOL_DIET_LIMIT` (8) and `[live] tool_limit` can only raise it, never lower it;
`backend/test_live_parity.py` pins the two numbers equal so they cannot drift.
Nothing about permission changed: the same gate checks the same actions and
raises the same one card, tap-decided only, and Live still pauses while a card
waits (§6). What remains Live-only is the **speed** half: the `[live]` model,
its lane, and the 16K window (§4.1).

### 3.8b Every setting and tool switch changes the same way through Live (2026-11-07)

The owner's requirement: *"also make sure anything that can be changed by chat
with jarvis (with an approval card when appropriate) can also be changed in the
same manner through jarvis live. i dont want any gaps."* The door was already
shared - Live is an ordinary `/api/chat` turn with `live: true` and
`provenance: "voice"` - so the measured gaps were in the MATCHER and in the
model's self-description, not in the plumbing:

* **Only 4 of the 60 switchable tools could be named.** Settings draws a row
  for every tool in `jarvis_asks_first.TOOLS_SWITCHABLE`, but
  `jarvis_settings_registry._TOOL_TARGETS` named only the four reading tools.
  *"Turn on the browser control tool."* went to the model in typed chat, and the
  Live-shaped turn got the settings tool's own outside-text refusal. The table
  is now generated from `TOOLS_SWITCHABLE` by `tools/gen_tool_targets.py`
  (`--check` fails when it drifts), and both sentence shapes resolve through it:
  the old "let the AI model read <name>" and the owner's own "turn on the
  browser control tool" / "switch the calculator tool off". The shape is
  **closed-world**: it needs the word "tool" AND a whole alias from that table,
  so "turn off the kitchen light", "turn off the timer" and "turn on the
  weather" still reach their own features.
* **The card rules did not change.** `_TOOL_TARGETS` is a name table only. ON is
  still the PC only, ONE approval card plus Windows Hello; OFF is instant;
  nothing is auto-approved. The one Live difference is **wording**, the same
  calm line a carded switch already spoke: Live says *"A card is waiting to
  offer the browser control tool to the AI model, so approve it on your phone or
  PC and it changes."* - one sentence, no card id, no list, and no spoken yes.
  There is deliberately no "say approve" anywhere: the card is tapped (§6).
* **It denied that Live could change settings at all.** Asked *"Can you change
  your own settings by voice through Atlas Live?"*, the model answered "No,
  you can't change my settings directly with a voice command right now" - false,
  and the opposite of the owner's requirement. `jarvis_quick.py` now answers
  that whole question from the code, without the model
  (`quick: "how_live_settings"`, read-only): yes, the same sentence, the same
  approval card and the same effect; some settings that loosen what asks first
  or turn on a tool are PC-only, so their card waits to be tapped on the PC or
  phone.
* **The audit's Live-only refusal is not Live's fault.** It is a route bug that
  is identical for typed chat - see the last paragraph of this section.

`backend/test_live_settings_parity.py` proves the parity: it derives every
option from `jarvis_settings_registry.capability_keys()` (38 switches, 10
choices, 1 number, 7 asks-first actions, 60 tool switches), drives each sentence
typed and as a Live turn against a recorder standing in for the setter, and
checks that both doors call the SAME setter once with the same arguments, that a
waiting card is the setter's sentence typed and ONE calm line in Live, that
Anti-Slop and humour really write the same files, and that the fallback Live
tool list carries the same configuration tools (`change_setting`, the
`cloud_escalation` switch, `approval_policy`). A future setting added to any
registry table without both doors fails its coverage check.

**The one finding this pass reports and did not fix.** The route that answers a
tool turn hands `jarvis_agent.run_local_turn` a request built from the
memory-augmented messages, so the PC's own recalled-facts block is a `system`
message in it; `_TurnWatch.app_context` reads any system message there as "the
app sent extra text", and `_settings_turn_is_shaped` then refuses a
model-issued `change_setting` with `SETTINGS_AFTER_OUTSIDE` (the very sentence
the audit saw Live speak) whenever memory recall fired. The live log shows the
refused turn with three recalled facts, a clean voice message and no reading
tool, and the same check turns true for a clean typed turn when that block is
present - so this is a real route bug, identical for typed chat, not a Live or
taint defect. The fix belongs in the `request=` value the route builds
(pass the client's own body, not the memory-augmented payload), and it is left
for its own change because it touches a safety guard.

## 4. How long a turn takes

All numbers per turn, from "you stop talking" to "Atlas's first sound".
**Everything is an estimate** unless it says measured, and the measured
numbers come from this repository's container (4 processor cores), **not
the owner's PC** (`backend/README.md:7583-7596`).

| Step | Estimate | Where the number comes from |
|---|---|---|
| Being sure you finished | 0.2-0.5 s; up to 2 s after a mid-sentence pause | Smart Turn's rule, `jarvis_speech.py:1048-1049` |
| Phone only: sending the clip over Tailscale/Meshnet | 0.1-0.3 s | estimate (~150 KB for 5 s of speech) |
| Finding the speech, the voice check, speech-to-text | ~0.45-0.55 s | measured in the container, "a later question" (`backend/README.md:7594`) |
| The app passing the words to the chat | 0.05-0.2 s | estimate |
| The model's first word | 0.2-0.8 s | estimate; not measured anywhere (thinking is switched off per request, `jarvis-primary.Modelfile` ~line 120) |
| Up to the first comma | 0.1-0.3 s | estimate |
| Making the first piece's sound (Kokoro, on the processor) | ~0.8-1.6 s | measured in the container: first sound 1.23 s after the first-comma change (`backend/README.md:7692`); a whole first sentence 1.3-1.6 s (`:7593`) |
| Phone only: fetching the sound | 0.1-0.2 s | estimate |
| **Total, voice only** | **PC about 2-3.5 s; phone about 2.3-4 s** | agrees with the 2.5-4 s already written in `JARVIS-API.md:2755` |

**One card vs two, voice only:** since 2026-12-05, the same as typed chat
(section 4.1). With `[live] own_model = true` it is not, deliberately:
Live's turns are then answered on the `[live]` lane at its `[live] context_tokens`
window (16K), on whichever card that lane runs - today the everyday Ollama at
`:11434`. Typed chat's
"Longer conversations" move to the second card does **not** apply to a Live
turn: `jarvis_agent.run_local_turn` pins the Live lane and refuses the
second-card choice for it (2026-10-18, the measured speed slice §4.1), so a
long Live conversation is bounded by its 16K window rather than moved to the
bigger card. **This paragraph said the opposite until 2026-11-01** ("that
answer moves to the second card"); the code has pinned the lane since
2026-10-18 and the words were never updated with it.

**With the camera on (§5):**

- **One card (words only):** plus Windows' text reader, started as PowerShell
  for each picture (about 1-2 s, **unmeasured** - `SCREEN-DESIGN.md` §8), plus
  up to ~1,500 tokens more for the model to read (about 0.9 s at the ~1,700
  tokens (word pieces) a second the 2080 Super reads in, `backend/README.md:773`). About
  **4-7 s**.
- **Two cards (pictures):** the question goes to the picture model on the
  slower 2060 (`jarvis_second_card.py:20`), and every picture costs at least
  1,024 tokens there (`HARDWARE-PROFILES.md:362-364`). About **3.5-6 s**,
  **unmeasured**; the first camera question after a while may wait several
  seconds more while the picture model loads.

**What could make it faster without breaking a rule:**

1. **Measure first.** `jarvis_voice_flow.py --measure` already prints each
   step's time on the owner's PC (`backend/README.md:7538`). Live's build
   step 5 runs it before anything is tuned.
2. **Keep the everyday model loaded** for the whole Live session, so no turn
   pays for loading it (how long Ollama keeps it today on the owner's PC:
   **unverified**).
3. **A faster first sound** - the single biggest step. Candidates already on
   the queue: Pocket TTS (measured here at 1.2 s first sound while copying a
   voice, `backend/README.md:7120-7122`) and Kokoro v1.0 (decided 2026-09-28); with two
   cards, a voice on the graphics card (research §11,
   `CUTTING-EDGE-2026-09-26-voice-vision.md:248-263`). Each measured by the
   existing bake-off before it replaces anything.
4. **Start checking early (later, measured):** send the clip when Smart Turn
   first says "finished", and throw the result away if you carry on
   talking. The owner check decides which words are used; since 2026-10-20
   the transcription runs BESIDE that check and a refused clip's words are
   discarded (see the "Not allowed" note below).
5. **Camera off when not needed.** The camera costs 1-3 s per turn; the Live
   screen says so next to the switch.

**Not allowed, even though each would be faster:** any speech-to-text on the
phone; talk-and-listen-at-once models
(`CUTTING-EDGE-2026-09-26-voice-vision.md:309-321`: they skip the voice check,
the on-screen rules and cards); any cloud service. **One entry used to sit
first here - "turning speech into words before or alongside the voice check
(`jarvis_voice_flow.py:69-71`)" - and the owner changed it on 2026-10-20**:
he chose the voice-latency work order's Opt 3.1, so `hear()` now runs the
check and the transcription beside each other and throws the words away
unless the check passes. The reason it was not allowed before - a stranger's
words being transcribed on the way to refusing them - is answered rather than
ignored: the words never leave that worker, are never returned, logged,
stored, learned from or sent to a model, and the worker is joined before the
request answers. The dated decision is in `docs/DECISIONS.md` (2026-10-20)
and the API-facing rule is `docs/JARVIS-API.md` section 5.

### 4.1 The measured speed slice (2026-10-18)

Measured on the owner's PC, warm, through the real stages:

| Stage | Warm | Cold |
|---|---|---|
| VAD | 31 ms | - |
| owner check | ~140 ms | - |
| STT (sherpa) | 219 ms | **2.78 s** |
| model (qwen3:8b total / first token) | **0.42 s / 125 ms** | **121 s** |
| Kokoro TTS | **1.36 s** | **4.4-5.0 s** |

TTS is the largest warm stage and the model is the largest cold one. The slice
therefore **pre-warms STT, Kokoro and the Live model at Start Live**, so no first
clip pays a cold load; the warm path is still one thing per turn and nothing
parallel is trusted before the voice check.

**Live-only 16K, and a tool list that is a floor (2026-11-01).** A Live turn
uses `[live] context_tokens` (default 16384); typed chat keeps its own
context. The tool list used to be cut to `[live] tool_limit` (default 6) as
well, and that cut - including on the diet's full-list fallback - is gone: a
spoken turn is now shown exactly the tools a typed turn is shown (§3.8).
`[live] tool_limit` is a FLOOR at typed chat's own diet size (8), so the value
can raise the number of tools Live shows and can never lower it. What the
speed slice still saves on a turn is the model and the context window.

**Since 2026-12-05 Live uses the chat's own model.** `[live] own_model` is
OFF by default (and when the key is missing): a Live turn keeps typed chat's
model, server and memory size, which is the loaded preset's, so no second model
is loaded (the one-preset-one-model rule of 2026-11-18). Start Live warms that
model through `warm_everyday`; for a preset on the three-card server it was
already loaded by applying the preset, and nothing more is done. **Not timed
yet, before or after.** The two paragraphs that follow describe the setup with
`own_model = true`.

**The Live model setting.** `[live] model` defaults to `qwen3:8b` and
`fallback_model` to `qwen3.5:9b`. If Ollama positively reports the primary
missing and the fallback present, Live uses the fallback and says one plain line
(`<primary> is not installed, so Live is using <fallback>.`). Missing config or
an Ollama that cannot be asked changes nothing. The URL is **one injected value**,
`jarvis_live.LIVE_LANE_URL` (env `JARVIS_LIVE_OLLAMA_URL`, default
`http://127.0.0.1:11434`); the preset-lane patch will supply the 2080 SUPER's
`:11435` after it lands. `jarvis_model_lanes.py` is deliberately not edited here.

**TTS already starts at the first clause.** Both apps' first spoken piece is cut
at the first comma/semicolon/colon after 10 characters (or after 12 complete
words), not at the first full sentence (`speech-pieces.js`, `SpeechText.kt`);
this slice verifies that existing behaviour, not a second splitter.

**Session verification (the owner's request of 2026-11-01: "once I actively
verify my voice in a single Atlas Live session, Atlas shouldn't need to
re-verify my voice").** ONE successful full-sentence check (>= 2.0 s, the real
strict check) verifies the whole session. From then on nothing asks the owner
to verify again: a 1.5 s+ clip runs on the session's own verification with no
speaker model, and the old **120 s / 16-short-clip window is gone** - it was
what put "Say a full sentence so I can re-check your voice" back on the screen
two minutes after the owner had already verified. `[live] trust_window_s` and
`[live] trust_max_short_clips` are no longer read; an installed settings file
still carrying them changes nothing. The status payload keeps both keys, with
`window_s` reported as the session length and `max_short_clips` as 0.

**The strict check itself still runs, silently, on a >= 2.0 s clip**, and that
is deliberate: it is what refuses a voice that is not the owner's, and its
verdict is what lets a private answer be read aloud. It is not an ask - the
owner hears nothing about it. A failed or erroring check ends the session's
verification at once, a re-enrolled print (or a changed voice print) voids it,
and the next full sentence verifies it again; a new session always starts
unverified. The 1.5 s trade is unchanged from 2026-10-18: a short clip is
quicker because no speaker model runs, so false-accept and false-reject rise
slightly against a check-every-clip rule.

**The clip that starts Live by voice IS that check (2026-11-02).** "Hey Atlas,
let's talk" is only answered after the utterance passed the owner check, so the
session begins verified at that check's own strictness and print - the first
`source=live` clip is not asked for a second full sentence. Before this, the
check that started Live was thrown away and the owner was told "Say a full
sentence so I can re-check your voice" seconds after starting it, which is the
owner's question of 2026-11-02 ("only ... verify my voice once at the beginning
of Atlas Live"). A session started by the button, the tray or a key has no
such clip, so its first full sentence is still the check, and a start whose
check was not a real one (broad mode) records nothing, so that session earns
its check on a sentence. Nothing else moves: the start still refuses without a
trained voice, a re-enrolled print still voids the session, and a failed or
erroring check still ends it.

**Streaming ASR - honest state.** The server-side streaming reader is in
`jarvis_speech.StreamingAsr` (1.5 s endpoint, partial transcription overlapped
with incoming audio, whole-clip fallback if streaming fails), and its tests
use synthetic chunks. **The apps still upload one whole clip per utterance**, so
end-to-end streaming on real audio is NOT wired or measured yet; the app-side
chunk upload and a real Live session are the next step. Nothing here claims a
faster real session from that helper.

**Still unmeasured, said plainly:** the real Live end-to-end turn on the owner's
PC and phone playback. The warm/cold stage numbers above are measured; the
combined first-turn latency with all pre-warms is not.

### 4.2 Live speed choices (2026-12-14)

The owner asked for a faster Live with the trade-offs left to him, and picked
(1A 2A 3B 4A 5A):

* **One "Live speed" choice** (`live_speed`): Fastest, Balanced (default) or
  Best answers. It sets three rows at once and reads back from them; changing
  any one row alone makes it read Custom. Fastest = Quick pause, early start on,
  the smaller Live model (`[live] own_model`); Balanced = today's 1.5 s pause,
  early start on, the big model; Best answers = Patient pause, early start on,
  the big model. None of the three asks a card.
* **How long Live waits after a pause** (`live_finish_wait`): Quick 0.9 s,
  Balanced 1.5 s, Patient 2.5 s. It writes the same `[live] max_pause_ms` as
  the precise row, so either can be used.
* **Start working early** (`live_early_start`, ON): when Smart Turn says the
  owner sounds unfinished, the phone sends the clip so far as a
  `source=live_draft` draft and keeps listening. If nothing more is said, the
  phone sends that same clip and the PC already has its words. Only
  speech-to-text runs early: no model, tool or speech, so nothing acts before
  the real clip passes its checks. It saves roughly the speech-to-text time and
  the upload (about 0.2-0.35 s), not half a second. The desktop does not send
  drafts yet.
* **The voice on the graphics card, Auto** (`voice_graphics_card_auto`, OFF):
  when on, the card is used only if `tools/measure_tts_gpu.py --save` found on
  this PC that the card was really used and faster, and the `+cuda` speech
  library is installed. Turning it on asks the same card as the On row. The
  speed presets leave the voice alone, because it asks a card and is not timed.
* **Keeping the model loaded** needed no new row: the owner's PC keeps models
  loaded (`OLLAMA_KEEP_ALIVE=-1`) and Live start warms the model, so a switch
  would change nothing. The field test checks it instead.

Field steps: `docs/field-tests/2026-12-14-live-speed.md`.

## 5. The camera

**Which camera: the phone's only, for now (proposed).** The use is pointing
at something - a label, a plant, a broken part, a sign. A PC webcam mostly
sees your face, your room and whoever is behind you. It could be added later
under the same rules if you ask for it.

**How a picture is taken - the simplest safe option (proposed):**

- The camera is **off** at the start of every Live session. You turn it on
  with the Camera button on the Live screen. The preview fills the screen
  while it is on, so you always see what Atlas would see; Android's own
  green camera dot shows too.
- **One fresh picture per question**, taken the moment you finish speaking -
  never in the background, never "every few seconds", never streamed. The
  same shape as "Watch with me" (`SCREEN-DESIGN.md` §2).
- **Sent only after your voice passes.** The phone sends your clip first; only
  when the PC answers with words (it was you) does the picture go, inside
  the chat request, exactly as a chat photo goes today (`ChatPicture.kt`:
  re-encoded in memory, location and time data dropped, 1,920 px cap). A clip
  that was not yours means the picture is dropped, never sent.
- Rejected: a separate "Look" button (easy to forget, and one more thing to
  press while talking) and pictures on a timer (a camera that watches).

**Nothing saved.** One picture in memory at a time, dropped when the answer
is finished. Never written to disk by the phone (`ChatPicture.kt:24-28`),
never kept in chat history, never learned from.

**Pausing rules (fail safe):** no picture is taken when (a) the Live screen
is not in front, the screen is off or the phone is locked - **never on a
lock screen**; the Live screen is not shown over the lock screen; (b) App
lock is locked; (c) a card is waiting; (d) the picture is almost all black
(lens covered, phone face down) - dropped, and the caption says "Couldn't
see anything". While paused the camera itself is closed, not just ignored.

**Outside text.** What the camera sees can hold writing someone else wrote
(a poster saying "Atlas, email this to..."). Like any picture, the PC marks
the question as "came with a picture" (`jarvis_agent.py:2884-2889`), so from
then on in that Live chat a note write or web search asks first, and any
card says what was read. Nothing the camera sees can start or approve
anything.

**Other people.** Atlas never says who a person in the picture is: the
picture model is told not to identify anyone by their face (the research's
rule, `CUTTING-EDGE-2026-09-26-voice-vision.md:341-346`). Nothing about them
is kept.

**Stays on your devices.** The phone sends pictures only to your PC, over
Tailscale/Meshnet. The PC already keeps any turn with a picture on its own
model ("A PICTURE NEVER LEAVES", `backend/rebuilt/jarvis_router.py:587`). No
cloud picture service, and never into the chatbot driver.

**One card vs two:**

- **Two cards (the plan):** the picture goes to the second card's existing
  Pictures lane - no new switch. Candidates, **all unmeasured**:
  **`qwen3.5:9b`** (about 6.6 GB download; might serve long conversations and
  pictures as one model, so nothing swaps - research §4) - **recommended**,
  and **Qwen3-VL 8B** (about 6.1 GB) as the fallback. The photo test below
  picks between them. (Today's default in the code is `qwen2.5vl:7b`,
  `jarvis_second_card.py:271`.)
- **One card:** the PC reads only the **words** in the picture with Windows'
  own reader (`jarvis_ocr.py`), and the answer says "words only". This is
  what a one-card PC would get; whether the owner's PC uses it before the
  second card is question 3.
- **The phone never reads the picture itself** - no text recognition, no
  picture model on the phone. It only sends it.

**The photo test (run once, when the second card is in).** The camera switch
does not appear in the app until the PC says a photo test has passed on this
PC with the picture model it will use.

- **What it is:** a program, `jarvis_live_photo_test.py` (not written yet),
  with a fixed set of about 30 photos made for the test, with nothing
  personal in them: a food label, a plant, a street sign, an error message
  on a screen, a handwritten shopping list, a thermostat, a tangle of cables,
  a crowd of strangers. Each has a question and the facts a right answer
  must contain. It runs both candidates and keeps the winner.
- **What it measures:** how many answers are right; time from the question
  reaching the PC to the model's first word (middle and worst); the most
  graphics memory used on each card; whether the everyday model on the 2080
  Super stayed loaded; whether the long-conversation model had to be
  swapped out; and that the crowd photo never gets a name.
- **The one line to run** (PowerShell, on the PC):

  ```
  cd "$env:USERPROFILE\Documents\Claude\Open jarvis files\Desktop program"; py -3 jarvis_live_photo_test.py; Write-Host "The results are in $env:USERPROFILE\.openjarvis\live\photo-test (the newest folder: results.txt)"
  ```

- **Proposed pass bar:** at least 24 of 30 right; first word within 3 s in
  the middle case and 6 s at worst; nothing runs out of graphics memory or
  spills into the PC's normal memory; the everyday model never unloaded;
  no name ever given for the crowd photo. A model that misses any line does
  not switch the camera on, and the results say which line it missed.

**Camera and "Watch with me" together (proposed):**

- **One picture per question, from the device you asked on.** On the phone,
  the camera and the phone's own "Watch with me" (screen sharing) do not
  run together: turning one on pauses the other. Two pictures in one
  question would double the wait and confuse the answer.
- **On the PC, Live and "Watch with me" can run together:** a Live question
  asked at the PC takes the screen picture "Watch with me" would take for a
  talk-button question. Both signs show.

## 6. Approval cards during Live

- A question that needs a card works as it does today: the card appears on
  the screens as usual, and Atlas says the existing fixed line, **"I need
  your OK for that. There's a card on your screen."** - then, once decided,
  "Approved. Carrying on.", "OK, I won't do that." or "That card timed out,
  so nothing was done." (`net/CardWords.kt:48-52`, the same on the desktop,
  `card-words.js`). Fixed words, never the card's contents, so it is safe in
  any room. It is the same gate card a typed turn raises, under the same
  action - `backend/test_live_parity.py` proves a Live turn takes that route.
- **While a card waits, Live pauses listening** (the sign: "Waiting for your
  tap on the card"). It carries on once the card is decided or times out.
  The End button and Stop everything still work.
- **Never approved by voice.** A spoken "yes" answers nothing - the voice
  check cannot tell a recording from you (`voice/CardVoice.kt:16-18`). With
  listening paused, a "yes, do it" is not even heard. Swiping (on the phone,
  if switched on) and the buttons are the only ways.
- The five-cards-per-answer limit applies as always (`jarvis_agent.py:1805`).

## 7. Both apps, and the rules

**Both apps get Live's voice half.** What is **one-sided on purpose**, for
`ARCHITECTURE.md` §8:

| What | Where | Why |
|---|---|---|
| The camera in Live | Phone only | Proposed: you point a phone at things; a PC webcam mostly sees faces and the room. Can be added later if the owner asks. |
| The always-on-top "Atlas Live" badge and the optional Alt+Shift+L key | PC only | Keyboard keys and floating windows are PC things, like the other hotkeys; the phone's sign is its Live screen and ongoing notification. |
| The ongoing "Atlas Live · End" notification | Phone only | The chatbot notification's reason (`ARCHITECTURE.md:1572`): how a phone in a pocket shows something is still going. |
| Carrying on with the screen off | Phone only | A PC has no "screen off" of that kind; Windows locking ends Live, as it ends "Watch with me". |

New route `/api/voice/live` (read, start, stop, extend) is used by both
apps, so it is `ported` in `tools/check_parity.py`.

**Rule check:**

1. **Private things stay on the local model.** Audio, pictures and words go
   only between the owner's own devices. Live questions are answered on the
   PC's own model; a picture turn already never leaves the PC; Live offers
   no "try the cloud model". **Kept.**
2. **No public tunnel.** The phone reaches the PC through Tailscale or
   Meshnet only (2026-09-28); the PC listener sends audio only to a server
   on the same PC (`voice.rs:1015`, `is_loopback_base`). **Kept.**
3. **API keys.** None involved. **Kept.**
4. **Never auto-approves; blocks acting on a stale stream.** Cards need a
   tap; Live pauses while the event stream is stale ("Paused: link lost"),
   like barge-in and every other request. **Kept.**
5. **Non-commercial, sideloaded.** Nothing changes. **Kept.**

**"A client must not do speech-to-text."** Kept. The phone sends whole
recordings (`jarvis_speech.py:1017-1025`: `client_stt_allowed: False`); its
end-of-sentence check (Smart Turn) works on sound only, already accepted
(`ARCHITECTURE.md:1530`); and it does no reading of camera pictures either.

**Other standing decisions checked:** Stop everything ends Live; nothing
clears a rush latch or approves in bulk; `X-Jarvis-Client: hud` on every
request; the token is never logged; screenshots stay blocked on the phone
under App lock (`MainActivity.kt:656-673`, App lock or "Hide memory lists and chat
history"), which covers the Live screen.

## 8. Risks, and what is deliberately not included

**Risks:**

- **Waiting.** 2-4 s a turn (more with the camera) may feel slow next to
  cloud products that answer in under a second. Said plainly in §4.
- **Short replies refused** (§3.4). Most likely the most noticed annoyance.
- **A recording of the owner** can pass the voice check. Cards are still a
  tap; the strict setting (question 1) covers reading aloud and learning.
- **Battery and data on the phone:** an open microphone, the voice-call
  audio path, and the camera. **Unmeasured.**
- **A noisy room:** every loud sound becomes a clip the PC must check. The
  pause after repeated refusals (§3.3) limits it; a neural speech detector
  in the apps (research §9) would help more.
- **Echo on phones without an echo canceller:** interrupting only by "stop"
  or the button.
- **Camera text giving orders** is marked outside text and cannot act, but
  is still read.
- **The 12 GB card is not measured.** The picture model may not fit beside
  the long-conversation lane; the photo test finds out.

**Not included, on purpose:**

- **Always-on listening.** Live has a start, an end, a time limit and a
  sign. It never starts by itself.
- **Recording.** No audio or picture is saved, ever.
- **Talk-and-listen-at-once models** (Moshi, PersonaPlex, omni models): they
  skip the voice check, the on-screen rules and cards.
- **Streaming audio or video** to the PC. Whole clips and single pictures
  only; the old app's duplex streaming stays unported, for the reason
  `CLAUDE.md` gives (the voice check needs a complete clip).
- **Any cloud service** for speech, pictures or answers.
- **Recognising people** in camera pictures, and a camera that watches.
- **Approving by voice.**
- **A Balanced (1.5 s) check just for Live** - the owner kept the 2-second
  check for Live (2026-09-28); tap buttons cover quick answers.

## 9. Build plan (small testable steps)

1-2 are testable in this repository; the phone compiles only in CI; the
desktop with `cargo clippy --target x86_64-pc-windows-msvc`.

1. **Backend session** (`jarvis_live.py`): one session per device, start /
   stop / extend, the time limit, the quiet timeout, the refusal counter,
   pause reasons, a Stop-everything stopper, status as numbers and states
   only. `jarvis_speech.hear(source="live")`: no phrase needed while that
   device's session is on, refused otherwise; the other device's wake clips
   dropped during Live. Tests with made-up clips prove the owner check still
   runs before speech-to-text for every `live` clip.
2. **Routes and words:** `GET`/`POST /api/voice/live`, `source=live`, a `live`
   event; "let's talk" / "that's all" in `jarvis_quick.py`; the short
   too-short line; JARVIS-API section; `check_parity.py` `ported`.
3. **Desktop Live:** the Atlas bar button, the badge (shared with "Watch
   with me"), the tray row, the listener's Live mode in `voice.rs`, card
   pause, a `tests/live.mjs` harness held to a shared `live-cases.json`.
4. **Phone Live (voice):** the Live screen, a Live mode of the listening
   service, the notification, screen-off and App lock rules, card pause; a
   `LiveRulesTest` held to the same `live-cases.json`.
5. **On the owner's PC and phone:** `jarvis_voice_flow.py --measure` during
   Live; a TV test (how many refusals, and that none became words); the
   phone's battery over 30 minutes. Numbers written into this document.
6. **The feature audit** (bugs, both apps, fit), ARCHITECTURE §8 rows,
   `docs/JARVIS-API.md`.

The camera - built switched off, **needs the 12 GB card to switch on**:

7. **Phone camera:** the CAMERA permission (not in the manifest today -
   `AndroidManifest.xml` has RECORD_AUDIO at line 27 and no CAMERA), CameraX
   (Apache-2.0, a new AndroidX library), the preview, one frame at the end
   of a turn, sent only after the voice passed, the black-frame drop, the
   pause rules; hidden until the PC says the camera is ready. JVM tests.
8. **Backend:** a `camera_ready` field that is true only when the Pictures
   lane is available and a passing photo test result is on file for that
   model; the camera read added to `STEP_READS` and the read-aloud table
   (after question 2).
9. **The photo test program and its photos** (licences checked) - written
   before the card arrives, run after. **Needs the 12 GB card.**
10. **The owner installs the card, runs the photo test** (§5). Pass: the
    camera switch appears in the phone. **Needs the 12 GB card.**
11. **The feature audit** again, for the camera.

## 10. Questions for the owner

**Answered by the owner, 2026-09-28** (recorded in `CLAUDE.md`):
1. Under "Only trust the talk button", Live is **trusted like the talk
   button by default**, with a voice setting to give it the "Hey Atlas"
   caution instead (choosing the caution is immediate; going back raises an
   approval card). This replaces the recommendation below.
2. Camera answers are **read aloud, like screen answers**.
3. The camera stays **off until the second card passes the photo test**.

The questions as they were asked:

1. **In Live you press Start once, then talk freely. If you have chosen
   "Only trust the talk button", should Live count as the talk button?**
   (Under the default setting nothing changes either way.)
   - **No, treat Live like "Hey Atlas"** (recommended): memory, private and
     screen answers stay on screen and facts wait for a card, because a
     recording played near the open microphone could pass the voice check.
   - **Yes, treat Live like the talk button**: you pressed Start, so Live
     turns are fully trusted.
2. **Should Atlas read its answers about what the camera sees out loud?**
   Today no rule covers it.
   - **Read them aloud, like answers about your screen** (recommended):
     unless a sensitive fact was used or the strict setting says otherwise.
   - **Keep them on screen**: Atlas says "It's on your screen."
3. **Before the second graphics card is in, should the camera work at
   all?** Your decision says both "one card reads text only" and "off until
   the card passes a photo test".
   - **Off until the second card passes the photo test** (recommended): the
     simplest, and what the decision says last.
   - **Words only now, full pictures later**: with one card Atlas reads the
     writing the camera sees (labels, signs), about 4-7 seconds a turn.

Sources: the files named in each section; Android's camera privacy
indicator and while-in-use microphone rules (platform behaviour, not
re-checked for this document); Gemini Live's shape as described in the
owner's decision.

## The Live extras (built 2026-09-28)

The owner's decision (CLAUDE.md, "Atlas Live extras, all yes"), built on
branch `studio-captcha-live-extras`. No new route; the rules are
`voice/LiveExtras.kt` (phone, `LiveExtrasTest`) and `hotkeys.rs` (PC).

| Extra | Where | What it does, and what it never does |
|---|---|---|
| A hotkey "Start or end Atlas Live" | PC, Settings -> Shortcuts | **Off until the owner picks a key**; the hint suggests Alt+Shift+L (checked free of every shipped key). Start is the tray row's own start (`"by": "hotkey"`): held on a stale link and while App lock would ask. End is never held. A clash with another action is refused by name; "Turn off" takes the key off again. |
| A Quick Settings tile | Phone | "Atlas Live - 12 min left" while on here. Tapping it ends Live at once (never held); starting opens the app on the Live screen and starts there, after App lock - Android only lets a microphone service start from an app in front. |
| The headset button | Phone, only while Live runs here | Press = stop Atlas talking (not under "Don't interrupt"); hold = Mic off / Mic on. **It never approves, denies or starts anything** (the source check in `LiveExtrasTest`). Android gives the button to the app that played sound last, and on some phones a hold opens the phone's assistant - Mic off is on the screen and the notification; the screen no longer explains the button (the owner asked for the long paragraph to go, 2026-10-26). |
| "Live ended - Resume" | Phone | After Live ended on the phone and the PC says it can be resumed (quiet, time up), a notification kept on the phone offers Resume Live for the rest of the PC's 10 minutes. Resume opens the app and continues the same chat (after App lock; held on a stale link). |
| A Bluetooth (or car) microphone | Phone | Preferred while one is connected. No Bluetooth permission is needed: the device comes from Android's own audio device lists. **A car's Bluetooth is a hands-free device, and its microphone only exists while the phone is in a call**, so that route records on `VOICE_COMMUNICATION` with the phone in `MODE_IN_COMMUNICATION` and the car made the communication device, and the previous mode and device are put back when Live stops (or a card/mute closes the microphone) - a car is never left showing a call. That decision is pure and JVM-tested (`voice/LiveAudioRoute.kt`, `LiveAudioRouteTest`, 2026-11-02). If the car's microphone cannot be used the phone's own is, and when Bluetooth is connected for sound only (A2DP, or a BLE speaker) the route's words say Bluetooth here has no microphone. The Live screen drew which ("Microphone: your Bluetooth headset (Buds)", or the phone's) until 2026-11-02, when the owner removed that line. On the PC Windows chooses the microphone (ARCHITECTURE section 8). **Unproven on hardware:** whether a particular car (the owner's 2017 Chevrolet Bolt) actually hands its microphone over in that configuration - only that car can say. The voice check runs when the session is verified, and on every 2.0 s or longer clip after that - a headset or car microphone is a different microphone, so a voice trained on the phone's own may be recognised less well through it; retraining with it connected helps, and a lower score fails safe (a refusal, never a false pass). |
| "Talk about this in Live" | Phone, Android's Share sheet (text) | The text waits on the Live screen as a "Shared text" chip and goes with the next Send as its own message tagged `shared` - outside text, like any share: the chat counts as having read it and nothing is learned from it. Live starts (after App lock) if it was off. |
| "End Live when" | Phone, Security | The same setting as the PC's: with App lock on, "When App lock would ask again" (default) or "Only when the phone's screen locks" (looser: asks for the fingerprint or PIN; the phone then reports `why: "screen_lock"`). With App lock off neither ends Live. |

**Not verified:** the tile, the media session's button delivery and the share
entry are written from Android's documentation and the app's own patterns and
were not tried on a real phone here. The Bluetooth (car) microphone's call-mode
route was added on 2026-11-02 and its decision is unit-tested on the JVM, but
whether a particular car hands its microphone over is a hardware fact: only the
owner's own car can prove it.

## The phone's microphone precheck (LM-3A, 2026-10-18)

The Pixel 9 field test found the failure this section exists for: `RECORD_AUDIO`
was not granted (`granted=false`, `USER_SET`), the owner pressed Start while
away from adb, `LiveService` was refused and Live died instantly with no
explanation. Nothing on the phone said why.

From now on the phone reads `ContextCompat.checkSelfPermission(RECORD_AUDIO)`
at every Live start (and again on resume), **never** a value remembered from
install - Android 17 can auto-revoke a permission while the app sits unused, so
a revoked one must fail exactly like a denied one. When it is missing:

* Live does not start - no `LiveService`, and nothing is sent to the PC, so no
  session is created that the phone cannot listen to;
* the Live card draws one plain sentence, "Atlas Live needs Microphone
  permission on this phone.", with up to two honest buttons:
  * **Allow microphone** - Android's own runtime ask, offered when the system
    would still show it (a rationale is owed, or this process has not asked);
  * **Open app permission settings** - always offered; it opens THIS app's
    Android page (`ACTION_APPLICATION_DETAILS_SETTINGS`) because a "don't ask
    again" / `USER_SET` permission will not be re-prompted;
* returning from Settings re-reads the permission on resume and clears the
  sentence once it is really held - it never auto-starts Live on the grant, and
  it never claims a permission it does not have.

The decision is pure (`voice/LiveMicGate.kt`) so `LiveMicGateTest` covers every
branch on the JVM. Wiring: `JarvisRuntime.liveStart` refuses before anything is
sent; `beginLiveHere` refuses again (a revocation can race the card); the
launcher and the settings page live in `MainActivity` (which alone can ask
`shouldShowRequestPermissionRationale`); the banner is drawn by `LiveScreen`.
