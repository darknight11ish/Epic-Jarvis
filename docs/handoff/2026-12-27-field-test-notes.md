# Night field test, 26 December

PC: window 0.2.1044, engine 0.2.1048 (the newer update has not installed). Phone not touched.

## Problems found

1. **Atlas's model server had stopped, and "Start the local model" did nothing.** It stopped about 9:20 PM. Windows still listed its startup task as running, which is the likely reason the button had no effect. I started it by hand with the same command the task uses. Chat then worked.
2. **The old name "Jarvis" still shows.** The answer to "open approvals" says "the Jarvis approval window". Brain > Work lists "Jarvis wants your OK for ...".
3. **Three test files for the Story desk fail on this PC** (latest code): `test_story_desk.py`, `test_story_people.py`, `test_transcripts.py`. I do not know why yet. GitHub's test run for this version was cancelled, so there is nothing to compare with.

## Worked

- A simple sum in chat.
- "What are your rules?"
- "Open approvals" says honestly that it opened nothing (apart from the old name).
- "What are my goals?" listed two goals.
- New conversation button.
- Chat history kept tonight's chat, quick answers included.
- Story desk trial run with made-up people: no crashes or refused steps. Its other checks passed, apart from the three above.

## Added after midnight: modes and cloud help

**Most important: Atlas gave a wrong privacy answer.** Cloud help (escalation) is on, with DeepSeek. Asked "is cloud help turned on?", Atlas said no. Asked "is escalation on?", it answered correctly. A fix is in [pull request 2568](https://github.com/darknight11ish/Epic-Jarvis/pull/2568). A message asking two things at once can still reach the chat model and be guessed.

- **Modes worked:** listed them, switched Brief mode on, then "undo that mode" put both settings back. Modes change wording only.
- **Cloud privacy guard:** in one chat it refused to send, saying the chat had read outside text. I saw only local questions there, so this may be a false alarm.
- **Cloud offer:** in a new chat it offered the cloud model and said it sends only that question.
- **Cloud send: blocked.** The "Send it" button is below the visible area and the window will not scroll in the background. Nothing was sent.
- **Slow first answer:** about 2 minutes while the model loaded.
- **Looks:** the chat answer area on the main screen is very small (the animated figure takes most of the height), so longer answers and their buttons are cut off.
- **Old name again:** an opened chat in History says "Jarvis is not using any fact it learned from this chat".
- No approval cards came up, so none were approved.
- I closed the main window by mistake once and reopened it.

## Phone (updated to 0.2.7887 over the cable, about 12:35 AM)

- **Cloud send works start to finish.** It showed the exact words and what would not be sent, sent only after "Send it", and labelled the answer "Answered by a cloud model". One small DeepSeek call. I did not use "yes for this session".
- **Picking up where the PC left off worked.**
- **Privacy check:** a made-up password was not sent. The reason shown was wrong or unexplained: it said the chat had read outside text, in a brand-new chat. I do not know why yet; this test is paused.
- **Looks:** the "half updated" banner is cut off at "Ask to..." on Home, Brain and Jobs. The filter chips on Jobs wrap awkwardly. The typing box is narrow, so a short question takes several lines.
- The test chats (paperclip, made-up password) are in your History.

## Could not test

- **"Hey Atlas" and spoken voice:** Windows showed no working microphone. A synthetic "Hey Atlas" through the speakers got no reaction.
- **Story desk screens:** not in the installed version.
- **Some screen tests:** need an extra tool (Playwright) that is not installed. I did not install it.
- **Menus such as Controls:** need full-screen control, and that request was not answered.

## Not yet properly tested (from earlier reports, not a full audit)

**Needs you, or both devices:**
- "Hey Atlas", Atlas Live by voice, interrupting, reading aloud
- Headset button
- Talking to the floating figure on the phone
- Signing in from an iPad or a browser
- Update progress shown on the phone
- Story desk recording and listening back

**Can be done on the PC without you, after the update:**
- Story desk screens with a made-up person
- Reading new and changed photos
- Locked files and set-aside files
- Hidden settings
- Backup line in Settings

## Left behind

- Tonight's test chat (sums, rules, approvals, goals) is in your History.
- The model server I started is still running.
- Brain > Memory has 13 cards waiting, and several look like leftovers from earlier tests. There are also two made-up goals ("zib spoons", "zib napkins"). I did not touch any of them.
- Nothing was approved, sent, paid, deleted or re-recorded.
- The test run downloaded a small model file from Hugging Face (a public model site).

## Story mode (after midnight)

**How I tested:** the story code from GitHub's main branch, in a throwaway folder, with three made-up people ("Test Rose", "Test Al", "Test Vera"). The approval card was a stand-in that said yes. The writing help used your local model; the transcript used your installed speech model (read only). The recording was a computer voice. Your real family folders were not opened. **The Story desk screens were NOT tested**: the installed app does not have them yet.

**Worked:** setting up, adding people, typed stories, recordings, photos and papers, the "don't bring this up" list, idea cards, question ideas, the reading checks, "keep this out" marks, the family-book draft, finishing and the Word file, the print check.

**Fixed, waiting to merge (pull request 2569):**
- Transcripts lost the end of a recording (up to the last 5 seconds). A recording under 5 seconds read as "no speech".
- A PC with no speech model said "no speech was recognised".
- A transcript re-saved with Windows line endings was refused. This was also why three story test sets failed on this PC.

**Quality, not fixed (the local model is small):**
- Some questions make little sense ("What did you hear from the boat horn before it stopped?").
- "Things I noticed" mislabels lines: a story about a boat horn was filed as a person, "he laughed" as a place.
- The paragraph outline can answer with one word ("scene").
- "Captain" and "Ruiz" are listed as two separate people.
- The print check asks you to sort out the storyteller's own name among "everyone named in it".
- Atlas does not point out "please don't put this in" in a transcript by itself; you have to mark it.

**The tree:** it draws well at every stage (seed, sapling, in leaf, blossom, grown tree with one gold fruit).
- A 35-word story already becomes a full tree once it has been read to them.
- Adding a third long chapter looks almost the same as two.
- A short finished story counts zero leaves, though the picture still shows leaves.
- A recording and a page are what move it most. Whether it should grow with length is your call.

**Not tested yet:** the screens on PC and phone, the talking cover, cover pictures, reading aloud out loud, dictating.

## Story desk screens on the installed apps (PC 0.2.1061, phone 0.2.7887)

**PC: worked.** Opened by typing "open the story desk". Made "Family stories" in Documents, added "Test Rose (made up)", added an idea card, got question ideas (good ones, with the larger model), wrote a 47-word page, marked it "They are happy with it", ran the last check (it correctly held the final copy until a goal was picked), and made the Word file. The tree went seedling, sapling, blossom.

**Phone: worked as far as I went.** Asked in chat, it said "open Brain, then Story desk". Test Rose showed there with a grown tree. I did not open her screens or type on the phone.

**Bug found and fixed (pull request 2570, waiting):** after writing, the word count stayed "0 words" and the tree did not grow until the person was opened again.

**Look and feel**
- Phone: the Story desk is very hard to find. It is inside Brain, under the folded "What Atlas is doing", far down.
- Phone: a heading still says the old name, "What Jarvis knows about you".
- Phone: the little face sits on top of the Send button while typing.
- PC: "Next: ask if they are happy to be recorded" stays even after a typed story is agreed and finished.
- PC: the last check keeps showing old results after you change the goal, until you press it again.

**Not tested:** recordings and file uploads through the screens (they need the file picker, which I cannot drive in the background), reading aloud, dictating, the book cover, the print check.

**Left behind:** the "Family stories" folder in Documents, holding only "Test Rose (made up)". The Story desk now points at Documents.

## After the three batches merged

**Updated:** phone to 0.2.7912. The desktop is still 0.2.1061: installing 0.2.1062 needs your yes. So the batch features that run on the PC are NOT tested yet.

**Phone, tested:**
- Simple Home: works (tabs and Cards go, Approvals and Stop stay); switched back off.
- Settings search could not find "Simple Home" or the new "Offline" switch. Fixed in pull request 2571 (waiting).

**Phone, seen and not fixed:**
- The middle of the Home screen is empty: no face, on full or Simple Home, although Simple Home says it shows the face. I don't know yet whether that is a setting of yours or a bug.
- Appearance, "Switch animation": the buttons break words in half.

**Not tried on the phone yet:** the Offline switch, the Atlas PIN or pattern (a security setting, left alone), "Just this phone", voice commands, resuming a file send.

## Phone cut off from the PC (OnePlus, phone app 0.2.7912, PC 0.2.1063)

Done by turning the phone's Wi-Fi and mobile data off, then back on. Three models are on the phone (qwen2.5 0.5B, 1.5B, 3B).

**Works:** shows "Your PC isn't answering"; answers on the phone by itself (first answer about 35 s including loading, then 6-15 s); right answer to a sum; says it is not sure about today's weather; sets a timer through the Clock app (I did not see it ring); keeps your question in a "Waiting for your PC" list with Remove buttons; reconnects.

**Problems:**
- With the keyboard open, the error message plus the timer note push the question box and Send off the screen.
- "send a message to Sam saying hi": the fallback answered "Sure thing! What would you like to say?" as if it could send. The 3B model in the Local AI screen wrote a greeting instead. Neither said it cannot send.
- "reword politely: give me my money back" lost the point (nothing about money).
- Every question is queued to be sent to the PC later, even ones the phone already answered. The code says this is on purpose, but it may surprise you.
- After removing a queued question, the chat still says "Kept for your PC".
- "Atlas took too long to answer ... a card may be waiting" appears while the PC is simply unreachable.

**Not tested:** reminder, alarm and note through the phone model; the 0.5B model; offline speech.

**Update card:** the "add 7 approval ratings" card was gone later; I did not tap it, so I don't know whether it ran out or was approved.

## Atlas Live by voice (spare phone, PC speakers, a synthetic voice)

**Works:** heard the synthetic voice; answered a sum in 6 s; answered "what is the capital of..." questions; "Okay Atlas, that's all for now" ended Live; Live also ends by itself when quiet.

**Problems:**
- Twice, while "Stop talking" was still showing after an answer (with Atlas on standby, so silent), my next spoken question was missed. Once Live then timed out.
- The rules answer shows raw formatting marks (**like this**).
- "17 plus 25" was answered "forty-two ... I've calculated the sum", followed by a correction that no calculator ran.
- The button said "Start Jarvis Live" (fix in a pull request). The old name is still in many other places (menus, help, messages), which needs its own pass.

**Worth your check:** the synthetic voice was accepted while the phone was unlocked. The screen says the voice check is for starting Live on a locked phone; I did not test a locked phone.

## Test queue (test each once merged AND installed; no updates just for one small change)

- [ ] PR 2568 cloud help wording, 2569 end of recordings, 2570 story word count and tree
- [ ] PR 2571 phone search finds Simple Home and Offline; "Start Atlas Live" button
- [ ] PR 2573 story tree grows with length; "see it as a book" view and PDF; life-story craft guide
- [ ] PR 2574 shorter approval cards (phone and PC), phone note buttons, bigger PC bar labels, mini agents' movement
- [ ] Choosing a tree kind (oak, willow, maple, blossom) when starting a story
- [ ] Version mismatch warning; Android pop-up; triggers; lock screen counts; car brief
- [ ] Built-in browser ad blocking; CAPTCHA detection and alerts
- [ ] Phone model choosing and benchmarking by chat; photo questions on the phone model
- [ ] Security levels; Cloud help setting and privacy fixes (retest escalation)
- [ ] Phone: "what works here" page, theme colours, preferences page
- [ ] Phone alone: dated reminders, calendar, lists, morning briefing, saved chat and note search
- [ ] Calendar extras; story from recordings; text search; automations described in words; voice-writing changes
- Approval-ratings card (7 rows): several screens of scrolling on the phone, repeated long technical sentences per row. It was gone before I could see it on the desktop.

## Cloud escalation, second round (PC 0.2.1063, made-up data only)

| Test | Result |
|---|---|
| "Ask the cloud only this part ... do not send: a made-up name and address" (PC) | Passed: sent nothing, asked me to say "send this to the cloud: why do kites fly?" |
| Same request in a chat that had read outside text (PC) | Passed: refused, told me to start a new chat |
| Preview on the PC | Unclear: "This exact text would be sent" showed, no "Send it" button appeared. The window was in the background and the chat area is about 3 lines tall. Retest with the window in front |
| Paired phone: preview, then Send it | Passed: showed the exact words and what stays behind; cloud answer arrived. One short DeepSeek call |
| "keep this local: ..." (phone) | Passed: answered on the PC, no cloud offer |
| "every morning at nine ask the cloud ..." (phone) | Passed: said it can't schedule a cloud request, offered a reminder |
| Phone cut off from the PC | No cloud offered. It never uses your DeepSeek key (your 2026-12-18 rule). Its own "free cloud" feature is off; not tested, I enter no keys |

Small flaws: the words sent include "send this to the cloud:"; "Used 2/5 memories" shows under cloud-related answers (the memories are used by the PC's model; the preview says memory is not sent).

Phone left: connected, Wi-Fi and data on, Atlas Live ended.
- [ ] PR 2573 also: tree kind per person (oak, willow, maple, blossom, Atlas's choice; fruit and leafy groups incl. orange, avocado, coffee), PC and phone
- [ ] PR 2577 add-on safety check (Check button on PC, phone and chat)
- [ ] PR 2578 CAPTCHA page in Atlas's browser: phone alert and picture; App lock hides both
- [ ] PR 2580 phone without a PC: "what works" screen, phone preferences, reminders, calendar, lists, morning briefing in airplane mode
- [ ] After story writing: reverse engineering (rea_investigate), field-test rows D9-D14, only with it OFF (turning it on needs Windows Hello, left for Boss): confirm off, what pages and chat say on PC and phone; made-up target only

## Reverse engineering, off check (row D9, asked from the paired phone)

Passed: Atlas said it can't yet, pointed to the switch, and raised no card. Gap: the steps it gave were incomplete. The field-test page says there are TWO switches ([rea] enabled in the settings file, then rea_investigate on the PC), and Atlas named only the second. D10-D14 not run (turning it on needs your Windows Hello).

Correction to the entry above: Atlas's answer was right, I was wrong. The current help text on both apps says the one rea_investigate card also sets `[rea] enabled = true` for you. It is the field-test page's "two switches" (row D11) that looks out of date. Installed settings file has no [rea] section, so the feature is off. Not looked at: the PC chat and the on-screen pages.
- [ ] PR 2579 book view of a story and PDF export (story work comes first)
- [ ] PR 2582 phone and PC resync after a disconnect: notes, timers, reminders, phone-answered chats, the "what synced" line
- [ ] PR 2583 ad blocking in Atlas's browser, self-fix for broken sites, per-site switch (PC and phone)
- [ ] PR 2585 calendar extras, story from recordings, topic search of texts (PC and phone; made-up data only for text search)

## Gmail testing (spare account only)

| Tool | Result |
|---|---|
| Account | Saved sign-in checked: it is <the spare account> (password never read) |
| Mail server addresses | Were BLANK, so nothing could send or read. I saved imap.gmail.com and smtp.gmail.com (to undo: clear both boxes in Settings, Accounts) |
| Send email | Blocked: the tool is off. Only a hand edit of jarvis-framework.toml turns it on (by design) |
| Draft email, replies, writing style, attachments | Blocked for the same reason |
| Read email | Blocked: off; turning it on needs your fingerprint or Windows Hello |
| Calendar add/change | Off; same Hello/fingerprint switch. No Google or iCal calendar is connected, only Atlas's own |
| Reminders | Passed: made-up reminder set, listed, cancelled, gone |
| Email database | Its pull request has not merged |

Findings: asked "which email account is connected", Atlas said it did not know. With no server saved, asked to send, it said "I cannot send emails. I can only propose them for you to send from your device" instead of saying the server address is missing.

### Gmail, after you allowed send and draft (hand edit of jarvis-framework.toml)

- Send email: PASSED. Card approved from a phone at 5:33, the PC logged it sent to 1 recipient.
- Send with attachment: card correct (from/to the spare account, exact text, the made-up file, 68 bytes). Waiting for your fingerprint.
- The card says "Jarvis has not looked inside pictures, PDFs..." - the old name, on screen.
- The answer "I will prepare that email" / "I've prepared the email" does not say a card is waiting.
- STILL TO UNDO: remove "send_email", "draft_email" from [tools] enabled (copy of the old file: jarvis-framework.toml.before-mailtest); delete Documents\atlas-kite-note.txt.

## Testing rules from now (relayed)

- Hardware-only testing here (voice/Live, real phone-PC pairing and offline, installs, approvals that need no Hello or fingerprint, spare-Gmail, phone AI, real screens). A cloud task covers the rest.
- Check that buttons, widgets, tiles, notifications, shortcuts, tray, startup and permissions actually work on Windows and Android.
- May switch Atlas tools on or off for a test; note it and put it back.
- Write the Atlas preset next to each result; choose the one meant for the job; restore the original. Everything above ran on the General preset (PC model gemma4:26b), except the phone-model tests (qwen2.5 on the phone).

## PARKED (you went to bed, 5:37 AM) - nothing here asks you for anything until you say you're ready

Undone and cleaned up: send_email and draft_email switched off again (settings file identical to before); test file deleted. Left in place: the two Gmail server names.

1. Second test email with attachment (card left to expire unapproved; needs your fingerprint)
2. "Reading your email": find the test mails, replies, writing style, database (needs Hello/fingerprint)
3. Drafts, new mail in your style, scheduled mail with attachment (need send/draft back on and a card)
4. Atlas calendar add/change (switch needs Hello/fingerprint)
5. Reverse engineering rows D10-D14 (Hello)
6. Phone's free cloud (needs a key), and any other card needing a fingerprint

## Phone: app shortcuts (preset: General)

- The phone registers 5 tiles, 9 widgets and 5 app shortcuts.
- Shortcuts "Note", "Missed?", "Brief me", "Live": each opened the right thing.
- "Talk": opens Home only. On purpose (a tap must not leave the microphone open), but nothing on screen says "hold the mic".
- "What did I miss?" says "Jarvis" (the rename pull request 2491 covers wording).
- "Pick up where we left off" doubled the question mark: fixed, new pull request.

## Phone: quick-settings tiles (preset: General)

- "Mute Atlas": WORKS (the PC really muted until tomorrow). I unmuted it straight after.
- "10-min timer": WORKS (timer started; I cancelled it).
- "Atlas Live": WORKS (Live started; I ended it).
- Your tile layout was put back exactly (my cleanup had briefly removed your Atlas Live tile).
- PROBLEM: while muted, asking "are you muted?" answered "I'm not muted" (the AI model guessed).
