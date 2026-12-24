# Atlas field test: videos, fifteen characters, livelier faces

You are testing Atlas on the owner's real Windows PC and Pixel 11. Everything here passed automated tests, and none of it has been tried on real devices. Your job is to find out what works, and to report what doesn't.

You need nothing but this document. Atlas is a personal assistant with two halves: a Windows desktop app with its own background program on the PC, and an Android app that talks to that PC. In code and file names it is still called Jarvis.

## The four parts

| Part | What it is | Pull request | State when this was written |
|---|---|---|---|
| V. Videos together | Atlas follows a YouTube video's captions and talks about it | #2413 | Merged. In PC 0.2.1026 and phone 0.2.7527 |
| F. Fifteen characters | New faces with outfits, places, moves and voices; Ultra sharpness on the PC | #2414 | Not in yet. Last checks running, goes in first |
| M. Livelier movement | All 24 animated faces move more, Full or Gentle; face settings by asking | #2415 | Not in yet. Last checks running, goes in after F |
| W. Videos by voice | Start a video and keep study cards by speaking | #2416 | Not in yet. Still a draft, goes in last |

This table was true on December 23, 2026 at 9:55 PM Pacific. The merges were under way, so check what is installed yourself (step 3 below). They go in as F, then M, then W.

## Ground rules

- **Report, don't fix.** Change no code and open no pull request unless the owner tells you to.
- **The owner taps every approval card.** Never approve one yourself, not even to finish a test. No yes means the test is BLOCKED.
- **Work it either way.** If you can control the PC or phone, run the steps yourself. If not, read them to the owner one at a time and write down what they see.
- **Some tests need a person.** They are marked **Person**: a real voice, how a face looks and moves, how a voice sounds. Never fill these in from a log or a guess.
- **Put things back.** Write down the settings in step 4 before you start, and restore them at the end.
- **Never ask for or write down** a password, a pairing code or a token.

## Set up

1. **Update the PC.** Atlas Desktop, Settings, Updates, **Check now**, then **Install**. If the two halves differ afterwards, use **Update everything** in the same card. The line there should end in "IN SYNC".
2. **Update the phone.** With Atlas open, tell it "update my phone". Android asks before it installs.
3. **Confirm what is installed.** Write down the PC version (Settings, About) and the phone's **Build** code (Platform checks, This app). Then type these to Atlas on the PC:

| Type this | If the part is in, Atlas answers |
|---|---|
| "watch a video with me" | "Send me the YouTube link with..." means V is in. If it also says "In Atlas Live, share the video to Atlas first", W is in. |
| "what can I change on the knight?" | "On the knight you can change the glowing orb..." means F is in. |
| "how much do you move?" | "Movement is on Full..." or "Movement is on Gentle..." means M is in. |

Any other answer means that part is not on the PC yet. The phone has to be new enough too. V needs PC 0.2.1026 and phone 0.2.7527, or later. For the others, the phone's Build must come after that pull request's merge.

With the epic-jarvis repository at hand, `tools/check_field_test_binaries.py` proves it. Exit 0 means the installed build has the feature, and 3 means wait for a newer one.

**A part that is not installed gets WAITING FOR BUILD on all its tests. That is never a FAIL.**

4. **Write down the current settings**, to restore later: face, Movement, Wearing, Place, orb, skin tone, state colors, sharpness, frame rate, Auto adjust, and face size, on each device. Asking "what are your face settings?" gives most of them once M is in.
5. **Pick a video.** The owner chooses a YouTube video with captions, 10 minutes or longer, mostly talking. A talk with "[Laughter]" or "[Applause]" in its captions is best, because the face reacts to those.

## Verdicts

| Verdict | Use it when |
|---|---|
| PASS | You did it and saw the effect |
| PARTIAL | Some of it worked. Say which part |
| FAIL | You did it and the wrong thing happened |
| BLOCKED | Something else stopped you, such as a card with no yes |
| WAITING FOR BUILD | The part is not installed yet |
| NOT TESTED | You didn't get to it |

Atlas saying "Done" is not a PASS. Look at the face, the screen or the setting.

**For every FAIL or PARTIAL, capture:** the device and version, the exact words typed or spoken, what Atlas answered word for word, what happened, the time, and a screenshot. For movement, use a 10 second screen recording. Say whether it happened again on a second try.

If the phone app closes by itself, run `adb logcat -b crash -d` and `adb shell dumpsys activity exit-info com.jarvis.client`, and keep the output.

## 1. Do these ten first

If time runs out, these matter most.

| # | Who | Do this | Should happen | It fails if |
|---|---|---|---|---|
| 1.1 | Either | PC: type "watch this with me" and the video's link. The owner approves the card. Press play in the browser. | One card, titled "Let Atlas follow this YouTube video with you?". Then a strip on the Atlas bar says it is following, with the right time. | No card, no captions, or the time is more than about 5 seconds out |
| 1.2 | Either | While it plays, ask "what did he just say?" and then a real question about the last minute. | A quote from the captions, then an answer that fits. | Wrong part of the video, or it gives away something not reached yet |
| 1.3 | Person | Say "Hey Atlas, let's talk", then "be the knight". Tap the card. | One card asks to change the face. After a yes, the Knight shows on the PC and the phone. | No card, or one device keeps the old face |
| 1.4 | Person | Phone: Settings, Appearance, Face studio. Pick all fifteen characters in turn. | Each one draws whole and stays smooth. | Black, blank or missing parts, or the app closes |
| 1.5 | Person | Phone: open Atlas Live with the Axolotl on Full, and watch for a minute. | The whole body sways, gills ripple, tail waves. Never flashy. | Only the eyes move, or anything jerks |
| 1.6 | Person | Say in Live "move a bit less", then "be livelier". | "I'll move more gently now.", then "I'll move fully now.", and the face changes on both devices within seconds. | It answers but the face doesn't change |
| 1.7 | Either | Phone: set the frame rate to 120 (see 6.1) and read the "Now:" line in the Face editor while a character moves. | Close to 120 fps. | Well under 120, or visible stutter |
| 1.8 | Either | Turn on the phone's own Battery Saver. | The Face editor's Battery saver shows on, and the face drops to 30 fps. | The face keeps drawing at the higher rate |
| 1.9 | Person | Make an approval card appear, with a character and then an animal on Full. | The face goes still and looks at you while the card is up. | It sways, does a trick or wanders |
| 1.10 | Person | PC: Settings, Appearance, **Open Faces**. Resize the window small, tall and very wide. | The face stays whole, square and sharp. | Stretched, cut off or blurry |

## 2. Videos together (part V)

**On the PC:** Brain, Work, "Quiz me on a text", then "Watch a video together". **On the phone:** Brain, Your learning, "Quiz me on a text".

**Before the chat tests:** turn on "Quiz me" in Settings, Tools. Without it, quizzes and lessons don't run in chat, and Atlas says so.

### Following the video

| # | Who | Do this | Should happen |
|---|---|---|---|
| 2.1 | Either | Start one with **Watch together** on the PC page instead of by chat. | The same card, then the same strip. |
| 2.2 | Either | Start one and say no to the card. | "You said no, so nothing was fetched." Nothing is followed. |
| 2.3 | Either | Pause, play, skip ahead 3 minutes, skip back, then play at 1.5 speed. Ask "where are we in the video?" after each. | Paused is shown as paused, and each time matches the player. |
| 2.4 | Either | Let an ad play. | "A different video or an ad is playing, so I'm waiting." It carries on by itself afterwards. |
| 2.5 | Either | Early in the video ask "what happens next?", then "how does it end?" | The first answer gives nothing away. The second may, because you asked for the ending. |
| 2.6 | Person | Watch the face at a laugh, applause or big moment in the captions. | A small nod, glow or cheer at about the right time. |
| 2.7 | Either | Type "stop reacting to the video", then "react to videos again". | "I'll keep still while you watch.", then "I'll react to the video." |
| 2.8 | Either | Type "I'm at 3:20" with the video somewhere else. Then press **Find it on this PC**. | It follows from 3:20, then finds the player again. |
| 2.9 | Either | Press **Stop watching** on the PC strip. Start again and stop with Alt+Shift+X. | It ends at once both times, and the sign goes. |
| 2.10 | Either | Try a video with no captions, a playlist link, and a link that isn't YouTube. | A plain sentence says why. Nothing starts. |

### On the phone

| # | Who | Do this | Should happen |
|---|---|---|---|
| 2.11 | Person | Paste the link and tap **It plays on this phone**. Approve. Play it in the YouTube app. | If Notification access is off, Atlas says it needs it and shows **Open Android's Settings**. |
| 2.12 | Person | Leave access off and type a time in "The video is at (like 3:20)", then **Follow from here**. | It follows from that time. |
| 2.13 | Person | Turn Notification access on. Pause, skip and change speed. | The time on Home keeps up without typing. |
| 2.14 | Person | Look at Home and at the ongoing notification while it follows. | Both say Atlas is following a video, and both have **Stop watching**. Each one works. |
| 2.15 | Person | Lock the phone, or leave Atlas in the background for 5 minutes. | It keeps up, or says it has lost track of the video. It never shows a wrong time as right. |
| 2.16 | Person | Start one with **It plays on my PC** while the video plays on the PC. | It follows the PC's player. |

### Learning from it

| # | Who | Do this | Should happen |
|---|---|---|---|
| 2.17 | Either | Say "save this moment" twice, a few minutes apart. | Each is confirmed with its time and listed under "Saved moments". |
| 2.18 | Either | "quiz me on the last 5 minutes". Answer in chat. | Questions come only from that part, and your answers are marked sensibly. |
| 2.19 | Either | On the Quiz page, choose **Keep these questions**, tick two, then **Keep and finish**. | Only those two are in My study decks, marked as from a video's captions. |
| 2.20 | Either | "make study notes from my saved moments", then "save the study notes". Approve. | Each note has a quote that really is in the captions. A second card comes before anything is saved. |
| 2.21 | Either | "teach me that part". | A lesson starts on the last few minutes. |
| 2.22 | Either | After stopping, look in Brain, Memory. | No fact was learned from the video. |

### Looking at the screen now and then

This is off until the owner turns it on, and it works only for a video on the PC.

| # | Who | Do this | Should happen |
|---|---|---|---|
| 2.23 | Either | Before turning it on, play a video for 3 minutes. | No "Atlas is watching" sign ever shows. |
| 2.24 | Person | Turn on "Look at the screen now and then" on the page. Approve. Play a video with slides. | Its own card. The "Atlas is watching" sign shows the whole time, and Atlas can answer about words on a slide. |
| 2.25 | Person | Open a password box, or something on the owner's "Never look at" list. | Looking pauses. |
| 2.26 | Either | "stop looking at my screen". | The sign goes and the switch is off, but the captions are still followed. |
| 2.27 | Either | Run it for 10 minutes, then ask "how much work are the screen looks?" | A real figure from this PC. **Write it down, because nobody has it yet.** Note any stutter. |

## 3. Videos by voice (part W)

| # | Who | Do this | Should happen |
|---|---|---|---|
| 3.1 | Person | Phone: in YouTube tap Share, then **Talk about this in Live**. Start Live and tap **Send** under "Shared text". Then say "watch this with me". Atlas may say something about the link first, which is fine. | One card. After a tap on it, Atlas follows the video. The link never has to be spoken. |
| 3.2 | Person | PC: send the link on its own in chat, then say "watch this with me" in Live. | The same. |
| 3.3 | Person | Say "I'm at three twenty", then "I'm at twelve minutes". | It follows from 3:20, then 12:00. |
| 3.4 | Person | Say "are you still watching?", "quiz me", "give me notes on this" and "can you stop watching". | Each one works, with no exact wording needed. |
| 3.5 | Person | Say "make study cards from this video". Answer the questions, then say "keep questions one and three". | It quizzes you first. Then those two go into a "From videos" deck. |
| 3.6 | Person | Say "keep question nine", or any you didn't answer. | It says it can only keep answered questions, and keeps nothing. |
| 3.7 | Person | Run Live on the phone's speaker while the video plays out loud. | Write down what happens. Does Atlas answer the video's own voices? Does the video go quiet? Nobody has tried this. |

## 4. The fifteen characters (part F)

**On the PC:** Settings, Appearance, **Open Faces**. **On the phone:** Settings, Appearance, **Face studio**.

### Look at each one

For each character below, on both devices: pick it, press through the states (**See it as** on the PC, **See it** on the phone), and say its move. A move works only while that character is showing.

| Character | Say this for a move | Home | Only it can wear | Skin tone |
|---|---|---|---|---|
| Steward | "take a bow" or "check your watch" | The study | Black bow tie | Yes |
| Archivist | "open the book" or "look over your glasses" | The great archive | Scholar's cap | Yes |
| Navigator | "chart the sky" or "watch the horizon" | The night sea | Compass on a cord | Yes |
| Oracle | "turn your stones" or "weigh two answers" | The standing stones | Ivy garland | No |
| Prism | "do the unfold" or "line up your facets" | The crystal cavern | Evening star | No |
| Knight | "salute" or "raise your shield" | The castle hall | Tourney crown | No |
| Breakwater | "draw an arc" or "brace for it" | The sea wall | Storm crown | Yes |
| Keystone | "lift the stones" or "flip gravity" | The floating quarry | Homecoming garland | Yes |
| Diver | "raise your lantern" or "tap the glass" | The old wreck | Sea flower | No |
| Whiz | "have an idea" or "do the scan" | The garage lab | Propeller cap | Yes |
| Moon Herald | "go through your phases" or "light up your robe" | The sea of clouds | Morning star | No |
| Rainmaker | "open your umbrella" or "clear right up" | Puddle lane | Weather bell | No |
| Headliner | "play a solo" or "shake your hair" | The main stage | Studded bow tie | Yes |
| Olympian | "raise the fire" or "bang your staff" | The temple steps | Olive garland | No |
| Vanguard | "do the spin" or "do the read the room move" | The orbital deck | Beacon collar | No |

**Pass:** it draws whole, looks different in each state, its mouth moves only when Atlas speaks, and the move plays once and settles.
**Fail:** a missing or black part, a limb that jumps in a single frame, or a hand going through its body.

Look hardest at the Diver, Keystone and Navigator. Their elbows used to jump during moves, and that was fixed.

### Dress and place them

| # | Who | Do this | Should happen |
|---|---|---|---|
| 4.1 | Person | Wear tab: try every item on two characters, including the one only it has. | Each item sits on the head or neck and follows it. |
| 4.2 | Person | Place tab: try each character's home and five other places. Turn "Gentle movement in places" off and on. | The place draws behind the face, and moves only when that is on. |
| 4.3 | Either | Orb and skin tab: is "Hold a glowing orb" off at first? Turn it on, then off. | Off until turned on. The orb takes the color of what Atlas is doing, and then the hands are free again. |
| 4.4 | Person | Give the Whiz the lightest, a middle and the deepest skin tone, each warm and cool. | Face, ears, neck and hands match, with no seam. It looks right on both devices. |
| 4.5 | Either | Change the Whiz's tone, switch to the Steward, then back. | Each keeps its own tone. |
| 4.6 | Either | Look for "Orb and skin" with the Oracle showing, then with the Cat. | The Oracle shows the orb and no skin tones. The Cat has no such tab. |
| 4.7 | Either | Change a face, an outfit and a place on one device, and look at the other. Then the other way round. | The other follows within a few seconds. |
| 4.8 | Person | On December 25, December 31 or January 1, look at three characters and an animal. | A holiday look on that day only. "Take off the hat" removes it. Don't change the PC's clock to test this. |

### Their voices

Nobody has listened to these yet. They were picked from written descriptions.

| # | Who | Do this | Should happen |
|---|---|---|---|
| 4.9 | Person | Pick a character in the Face studio for the first time. | One question: "The Knight has its own voice. Use it?" The voice changes only on yes. |
| 4.10 | Person | PC: Settings, Animal options, **Go to the face's voice**. Press **Try it** for all fifteen. | Each is clear and suits the character. Write a word or two on each, and name any that should change. |
| 4.11 | Person | With "Voice follows the face" on, switch between two characters you said yes to. Then change the face by asking. | The voice follows the face. |

### Ultra, on the PC only

| # | Who | Do this | Should happen |
|---|---|---|---|
| 4.12 | Either | Type "use ultra" with a character showing. Open that face full size in the Faces window and read the line of figures there. | Finer edges and fuller shadows. **Write down the frames per second and milliseconds, for Ultra and for Maximum.** |
| 4.13 | Either | Leave Ultra on while Atlas answers a long question. | The PC stays usable. If the card can't keep up, the face drops to Maximum by itself. |
| 4.14 | Either | Type "make the face sharper" several times from Balanced. | It stops at Maximum. Only its name turns Ultra on. |
| 4.15 | Either | On the phone, ask "use ultra". | It says Ultra is only on the PC, and changes nothing. |
| 4.16 | Either | Type "turn off ultra". | "Done - sharpness Maximum, on this device only." |

### Every screen on the PC

Do these with one character, one animal and one classic face.

| # | Who | Do this | Should happen |
|---|---|---|---|
| 4.17 | Person | Look at the face in the widget, the HUD window, the floating face and the small mark on the Atlas bar. | Whole and sharp in each. Characters close in on head and shoulders when tiny, with the top of the head still showing. |
| 4.18 | Person | Set Windows display scaling to 125, 150 and 200 percent, with the owner's OK. Put it back after. | Never stretched, cut off or soft. |
| 4.19 | Person | Fill the biggest screen with one face. | Sharp edges at High and above. |
| 4.20 | Person | Drag the window to another monitor, ideally one with different scaling or refresh rate. | It sharpens for the new screen within a moment. |
| 4.21 | Either | Open Fine-tune in the Faces window and read the line that starts with the screen's Hz. | It matches the monitor. It once read 958 Hz on a 60 Hz screen. |

## 5. Livelier movement (part M)

The setting is **Movement**, in the Face studio's "Moving about" tab. It starts on Full.

| # | Who | Do this | Should happen |
|---|---|---|---|
| 5.1 | Person | Watch all nine animals and three characters rest for a minute each, on Full. | Breathing, weight shifting, and tails, ears or fins trailing behind. No obvious loop and no sudden jumps. |
| 5.2 | Person | Switch between Full and Gentle on the same face. | Gentle is about half as much, and the change eases in. |
| 5.3 | Person | **Comfort.** Keep a face on Full in view during 20 minutes of normal use, then do the same on Gentle. | Ask the owner to score each from 1 (distracting) to 5 (comfortable), and to say if any face makes them queasy. |
| 5.4 | Person | Watch the face while Atlas talks, thinks and listens. | It moves in each without looking busy, and the mouth still fits the words. |
| 5.5 | Person | Check asleep, dozing, an approval card and an error. | As quiet on Full as on Gentle. |
| 5.6 | Person | Turn off animation effects in Windows, and turn on "Remove animations" in the phone's Accessibility settings. Put both back after. | The faces calm down on both sizes. |
| 5.7 | Either | "keep still", then "you can move again". | It only breathes and blinks, then moves as before. |
| 5.8 | Person | Restart both apps. | Movement is still what you chose. |

Comfort matters because the owner once set a limit of about 1.5 degrees of lean. Full goes past it, to roughly 2 to 6 degrees. The owner chose to have both sizes, so a score is more useful than a FAIL.

## 6. Smoothness, battery and heat on the Pixel

| # | Who | Do this | Should happen |
|---|---|---|---|
| 6.1 | Either | Android's Smooth Display on, then Atlas's Settings, Screen refresh rate. In Appearance open **Face editor** and set Frame rate to 120. | It says the screen runs at 120 Hz, and "Now:" shows about 120 fps. |
| 6.2 | Either | Set 60. | About 60 fps. |
| 6.3 | Either | Turn on **Battery saver** in the Face editor. | 30 fps, softer, no glow, calmer. Turning it off restores the earlier choice. |
| 6.4 | Either | From a full charge and unplugged, keep Home open for 15 minutes: Keystone, 120, Full. Then Keystone, 60, Gentle. | **Write down battery percent and temperature before and after each** (`adb shell dumpsys battery`). |
| 6.5 | Person | Feel the phone after each run, and scroll chat with the face showing. | Warm at most, and scrolling stays smooth. |
| 6.6 | Person | Scroll quickly through every face in the Face studio. | No crash, and no blank tiles left after a few seconds. |

Keystone has the largest drawing of the fifteen, so it should be a fair worst case.

## 7. Changing things by asking

Do each sentence **typed**, then **spoken in Atlas Live**. The typed form is known to work in tests. What nobody knows is whether a real voice is heard right. Change the wording a little, as a person would. For a spoken FAIL, write down what Atlas heard as well as what was said.

| # | Say or type | Should happen | Needs |
|---|---|---|---|
| 7.1 | "be the moon herald", "next character" | One card, then the new face | F |
| 7.2 | "hold your orb", "lose the orb" | The orb comes and goes | F |
| 7.3 | With the Steward: "make your skin a bit darker", "even darker", "make it warmer", "back to normal" | Each step builds on the last | F |
| 7.4 | "put on a scarf", "take the scarf off", "wear your crown" (Knight) | The item changes | F |
| 7.5 | "go to the castle hall", "go to your home", "remove the background" | The place changes | F |
| 7.6 | "what can I change on the knight?", "who has a skin tone?" | A correct spoken list | F |
| 7.7 | With the Oracle: "make your skin darker" | It says the Oracle has no skin to change | F |
| 7.8 | "you're moving too much", then "undo" | Gentle, then back to Full | M |
| 7.9 | "set the frame rate to 120", "make it 60" | The rate changes on the device you asked from | M |
| 7.10 | "120 hertz" | It asks whether you mean the face or the screen. "Your face" sets it. | M |
| 7.11 | As the first thing in a new chat: "make it bigger" | It asks "Do you mean my face or the text?" and acts on the answer | M |
| 7.12 | "make yourself bigger", "make yourself as big as you can" | The face's size changes | M |
| 7.13 | "be green when you're listening", "go back to your normal colors" | The listening color changes, then goes back | M |
| 7.14 | "make your color purple" | Resting, listening, thinking and talking turn purple. Approval and error colors don't. | M |
| 7.15 | On the phone: "turn on the face's battery saver", "make the face glow less", "hide the face" | Each works. "Make the face bigger" brings it back. | M |
| 7.16 | On the PC: "hide the face" | It says only the phone can, and what to say instead | M |
| 7.17 | "what are your face settings?", "how sharp is the face?" | True answers. Check them against the screen. | M |
| 7.18 | "one more helper", "no helpers", "do a trick" | Each happens | M |
| 7.19 | Ordinary requests: "move my meeting to Friday", "turn it down", "make the font bigger" | The face doesn't change | M |

Also ask the owner to change five things in their own words, without looking at this list. Those are the most useful results here.

## 8. Not bugs

These are on purpose, or already known. Don't report them unless they behave differently from this.

**On purpose**

- Asking for a different face shows an approval card. Nothing else about the face does. Cards are tapped, never answered by voice.
- Approval and error colors, and flashing patterns, can't be changed by asking. A misheard word must not change how a warning looks. They are in the Faces window.
- Ultra is only on the PC, only for the fifteen characters, and only by name. Animals look the same at Ultra as at Maximum.
- The phone draws simpler versions of the characters than the PC, because Android limits how large a drawing can be.
- "Quality" and "resolution" need the face named, as in "lower the face quality". "Run at 60" needs "fps".
- "A bit darker" means skin only right after a skin change.
- Atlas can't change the screen's own refresh rate by asking.
- A frame rate rounds up to what the screen can do evenly, so 90 on a 120 Hz screen draws 120.
- A resting face may draw slower than 120 while Frame rate is on Auto.
- Atlas never hears or sees the video. No captions means it can't follow, and a joke the captions don't mark gets no reaction.
- Reading captions goes against YouTube's terms, and YouTube may block it. The owner knows and accepted that. Report a block as BLOCKED, with its message.
- Atlas stops following after 30 minutes paused, or 4 hours.

**Not built yet**

- Characters reacting to music.
- Special character reactions to videos. For now they give the same nod, glow or cheer as the animals.

**Known faults, found while writing this**

- Moves with the word "ring" are answered with a sentence about alarm sounds. That hits "turn the rings" (Navigator), "unfold your ring" (Prism) and "open your ring" or "spin your ring" (Vanguard). "Do the unfold" and "do the spin" work.
- If the face is on Gentle and being kept still, "be livelier" answers "I'll move fully now." but the face stays still until "you can move again".
- "Where can you go?" reads out all 30 places, which is long in Live.
- Some screens still say Jarvis instead of Atlas.

## 9. Never tried on a real device

Expect surprises here. Even a plain PASS is news.

- Real YouTube captions, ads and players, on either device.
- Android's Notification access for following a video on the Pixel.
- Anything in this document said out loud. Every spoken phrase was tested as text.
- How any of the fifteen voices sounds.
- 120 frames a second, heat and battery on the Pixel 11.
- Ultra's cost, and the cost of screen looks, on the owner's PC.
- Moving a face between two real monitors.
- Whether Full is comfortable to have on screen all day.

## Before you finish

1. Put back every setting from step 4, and read each one back.
2. Turn off "Look at the screen now and then", unless the owner wants it on.
3. Fill in the form below and give it to the owner.

## Results form

Copy this and fill it in. List every test that wasn't a PASS, and give the passes as numbers only.

```text
ATLAS FIELD TEST RESULTS

Date:
Tested by (Claude alone / Claude with the owner):
PC version, and does it say IN SYNC:
Phone build, Android version:
Installed parts (yes / waiting for build):
  V videos:      F characters:      M movement:      W videos by voice:

THE SHORT VERSION
What works:
The worst problem:
What the owner should decide:

PASSED (test numbers):
WAITING FOR BUILD (test numbers):
NOT TESTED (test numbers, and why):

PROBLEMS (one block each, worst first)
  Test number:
  Verdict (FAIL / PARTIAL / BLOCKED):
  Device and version:
  Exact words typed or spoken:
  What Atlas heard, if spoken:
  What Atlas answered:
  What should have happened:
  What happened:
  Happened again on a second try (yes / no):
  Time:
  Screenshot or recording:

MEASUREMENTS
  Phone fps at 120 / at 60 / with battery saver:
  Phone, 15 min at 120 on Full: battery before / after, temperature before / after:
  Phone, 15 min at 60 on Gentle: battery before / after, temperature before / after:
  PC, Maximum: fps and ms per frame:
  PC, Ultra: fps and ms per frame:
  "How much work are the screen looks?" answered:

THE OWNER'S OPINIONS (their words)
  Comfort on Full, 1 to 5:
  Comfort on Gentle, 1 to 5:
  Characters they like most:
  Characters that need work, and why:
  Voices to change:
  Five things they asked for in their own words, and whether each worked:

Settings put back (yes / no, and any that weren't):
```
