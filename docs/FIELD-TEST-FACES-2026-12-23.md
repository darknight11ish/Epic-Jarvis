# Field test: Atlas's new faces and Face studio (both apps)

For a thread that will drive the owner's real PC and phones. Written 2026-12-23
from the code in pull request #2313. **Nothing in this file has been seen on real
hardware.** Every row below starts as NOT DRIVEN.

Read [`FIELD-TEST-HOW-TO-READ-THE-APPS.md`](FIELD-TEST-HOW-TO-READ-THE-APPS.md)
first: how to read both apps without seeing them, and the dead ends.

## The verdicts

PASS means the thing was driven and its effect confirmed. PARTIAL, FAIL,
BLOCKED, NOT DRIVEN and NOT TESTABLE are **never** passes. Write what you saw.
Never approve a card to make a row pass. Put every setting back and read it
back.

## Will testing only on the OnePlus 10T be limiting?

Yes, somewhat. It runs Android 15; the owner's Pixel runs Android 17. Google's
Android 17 change list names things that affect every app on a Pixel: stricter
background audio, and new per-app memory limits. The Pixel also uses a
different graphics chip, and the animals are drawn by graphics-chip programs
(shaders). The OnePlus covers almost everything; a short Pixel pass (Part C)
covers the rest, so do not skip it forever.

## Step 0: get a build that contains the work

The published apps are built from `main`, so **pull request #2313 must be
merged first** (it is a draft now; merging is the owner's call). Then:

1. Wait for the "Jarvis client" and "desktop release" runs on `main` to finish.
2. Install the phone APK from the `client-latest` release and the desktop from
   `desktop-latest`. Write down both versions.
3. The PC's own backend files must be updated too, or the studio says "Your
   PC's Atlas is older than this app". Run
   `scripts/apply-patches.ps1` on the PC as for any backend update.
4. Check the build with `tools/check_field_test_binaries.py` and write down its
   result.

Not merged yet? The pull request's "Jarvis client" run keeps the signed phone
APK as an artifact named `jarvis-client-release-apk`; the desktop has no such
shortcut, so desktop rows stay BLOCKED.

## Part A: the PC (desktop app)

Open the Faces window: Settings, Appearance, Open Faces.

| # | Do | Pass when |
|---|---|---|
| A1 | Look at the window | The first faces are near the top. Tabs: Face, Wear, Place, Let Atlas choose, Holidays, Moving about, Little extras |
| A2 | Click Cat, Penguin, Axolotl, Dragon, then "Use this face" | The large preview shows each one, whole (no missing body or wings). The tray/widget face changes. Undo puts the old one back |
| A3 | "See it as": Resting, Listening, Thinking, Talking, Waiting for yes, Asleep | Each looks different; nothing flickers or hides |
| A4 | Watch each new animal for a minute, then press "Do a trick" | Small idle moves; a trick happens; no yawning or humming |
| A5 | Wear tab: try each item on two animals, including "Its own special thing" | Items sit on the animal and follow its head, not a flat sticker |
| A6 | Place tab: try each place; switch "Gentle movement in places" off and on | A picture behind the face; movement is slow and stops when off |
| A7 | Let Atlas choose: pick "Let Atlas choose" for item and place, then ask "why are you wearing that?" | A plain reason appears |
| A8 | Little extras: helpers None, One, Two, Three; each kind | Flat little characters appear beside the face |
| A9 | Little extras: "Pet round the Send button", then type in the HUD chat box | The pet curls round Send; turning the switch off removes it |
| A10 | Moving about: "Leaving its spot" to "Leaves when it helps", then ask to point at something in Settings and in the Brain window | The face walks over and points, presses nothing, and clicks pass through it |
| A11 | Make an approval card appear (ask to send a test file, then Deny) | The face does not roam, joke or point while the card is up |
| A12 | Hang out on my screen: on, then close all Atlas windows | The face or helper stays on the desktop; it can be told "go away for an hour" and "come back" |
| A13 | Open a full-screen video or game, then share your screen in a call | The roaming face hides |
| A14 | Press the Watch with me key | The face's orb becomes a small lens, the plain "watching" sign is still there, and the face never covers Stop |
| A15 | Calm motion, then Keep the animal still (Animal options) | Smaller moves; then none |

## Part B: the OnePlus 10T (full phone pass, Android 15)

Open the studio: Appearance, Face, "Face studio" (also from Settings,
Appearance).

| # | Do | Pass when |
|---|---|---|
| B1 | Open the studio with the PC on | It loads the same tabs and choices as the PC |
| B2 | Change item, place, one holiday switch, one extra | The PC shows the same within a few seconds, and the reverse |
| B3 | Stop the PC, then change something | It says it cannot reach the PC and changes nothing |
| B4 | Pick each new animal and scroll the face list quickly | All draw, no crash, no blank square, no stutter that bothers you |
| B5 | Home screen with each new animal: idle, talking, waiting for yes, asleep | Correct look; mouth moves only when Atlas speaks |
| B6 | Turn on Hang out; allow "Display over other apps" when asked | The face sits in a corner over other apps |
| B7 | With it showing: open the keyboard, then a full-screen video | It does not cover what you type; it hides for the video |
| B8 | Tap the floating face once, then twice | One tap: a trick. Two: the Brain opens |
| B9 | Close it from its notification | It goes away and stays away until turned on again |
| B10 | Restart the phone, do not open Atlas | Note whether the face comes back (Android 15 may refuse; write what you saw) |
| B11 | Record the screen while the face is out | Note whether the face is in the recording (expected: yes; Android does not tell apps) |
| B12 | Start "Watch this phone with me" | Orb becomes a lens; the plain notification stays; your Never look at list still pauses it |
| B13 | Ask for a choice (for example "Give me two dinner ideas as buttons") with the app closed | A notification on the phone and the PC. No buttons appear: NOT TESTABLE |
| B14 | Picture-in-picture: start it | The floating face steps aside and returns after |
| B15 | Settings, Display, Animator duration off; then Battery saver | Face holds still or calms; no crash |
| B16 | Leave a new animal on Home for 15 minutes | Phone not hot, battery drop not unusual, no crash |

## Part C: the Pixel (Android 17), short and in this order

Only what can differ. Do Part B first so the Pixel pass is only comparison.

| # | Do | Why it can differ |
|---|---|---|
| C1 | Install the same APK, open the studio, scroll all nine animals and every place | Different graphics chip |
| C2 | Watch each new animal idle and talking; look for black or missing parts | Different shader compiler (an earlier one dropped the dragon's body) |
| C3 | Ask a spoken question, then switch apps while Atlas reads it aloud; also with the floating face out | Android 17 limits background audio: sound may fail silently |
| C4 | Leave the floating face and Hang out on for 30 minutes; then `adb shell dumpsys activity exit-info com.jarvis.client` | Android 17 memory limits: look for "MemoryLimiter" |
| C5 | B6, B7, B10, B11 | Overlay and background start |
| C6 | B12 | Screen sharing |
| C7 | Rotate the phone with the keyboard open in chat and in the studio | Android 17 does not restore the keyboard after rotation |

To install on a second phone: plug in the Pixel, then run
`adb devices; adb -s <serial> install -r jarvis-client.apk` (put the Pixel's serial,
from the first command, in place of `<serial>`).

## Both directions: by chat

Say these to Atlas on either device and check the other one follows. Each one
should work without the AI model.

"Put on a beanie" / "Take off the hat" / "Change the background to the beach" /
"Go to your home" / "You choose the outfit" / "Why are you wearing that?" / "Turn off
the Halloween look" / "Turn off holiday looks" / "Hang out on my screen" /
"Stay in your corner" / "Go away for an hour" / "Come back" / "Show two
helpers" / "Do a trick" / "Turn off all the extras".

## Holidays

Twelve holiday looks, one for each day itself. Real days that fall soon:
Christmas (2026-12-25), New Year's Eve (2026-12-31), New Year's Day
(2027-01-01). On those days: check the same theme shows on every animal, then
turn it off with "take off the hat" or its switch and check it goes. Do **not**
change the PC's clock to test the others: reminders and alarms would fire. The
dates themselves are covered by automated tests; on other days, write NOT
TESTABLE.

## What to write back

For each row: its number, verdict, and one line of what you saw, with the build
versions and device. List any crash with its time and the log line. Screenshots
of each new animal on each device help most.
