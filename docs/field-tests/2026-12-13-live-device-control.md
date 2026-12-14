# Field test: driving the PC and the phone from Atlas Live (2026-12-13)

**Status: NOT RUN.** Computer control (`control_computer`, clicking and typing in another
Windows program by naming its controls) and phone control (`control_phone`, opening listed
apps and tapping, typing or pressing keys on the paired phone over adb) are built and unit
tested, and both ship **OFF**. On 2026-12-13, in the cloud, 753 checks in their own suites
passed (`test_ui_control.py` 228, `test_android_control.py` 321, `test_app_control.py` 204).
**Neither has ever been driven from Atlas Live on the real PC or phone.** Nothing below
counts as a PASS until you write a real result, and the owner's rule is that neither is left
on until these rows pass.

Why this page exists: the owner chose (2026-12-13, choice 3A) to measure the control that is
already built so he can switch it on, rather than build new control. Each use still raises
ONE approval card, and Live waits until it is tapped; a spoken "yes" never approves it.

Setup (once, on the PC):

1. Update the PC to the build that has this page (it also makes "turn on computer control"
   work; before it, only "turn on control computer" did).
2. Phone: Developer options on, USB debugging on, phone plugged into the PC by USB (or
   wireless debugging paired). On the PC, `adb devices` shows exactly one device. Write the
   phone model and Android version: ___
3. Write the PC build number (Settings, About) and the phone app version: ___ / ___

Times: use a stopwatch or the phone's clock. "Speak" means the last word of your sentence;
"card" means the card is on screen; "done" means the result is visible.

| # | Where | Do this | You should see | Result |
|---|---|---|---|---|
| C1 | PC chat | Type: `turn on computer control` | ONE card to offer computer control. Approve it with Windows Hello. Atlas says it is offered now. Not the old "no switch needed" sentence. | NOT RUN |
| C2 | PC chat | Type: `turn on phone control` | ONE card, approve with Windows Hello, Atlas says phone control is offered. | NOT RUN |
| C3 | PC chat | Type: `add Spotify to my phone apps` | ONE card naming Spotify and its package id. Approve. Not "Spotify can't be connected yet". | NOT RUN |
| C4 | PC | Open Notepad (empty). Start Atlas Live on the PC. Say: "type hello from Atlas in Notepad". | Live shows "Waiting for the card". The card lists the Notepad window and the typing step. Write speak-to-card seconds: ___ | NOT RUN |
| C5 | PC | While that card waits, say "yes" out loud. Then tap Approve. | The spoken yes does nothing. After the tap the words appear in Notepad and Live carries on. Write tap-to-done seconds: ___ | NOT RUN |
| C6 | PC | Say "type test two in Notepad". Before you approve, close Notepad. Then approve. | It stops and says which step could not run. Nothing is typed anywhere else. | NOT RUN |
| C7 | PC | Say "click the Approve button in Atlas" (Atlas's own window). | Refused with a plain sentence, and nothing is clicked: Atlas never clicks its own window. Write whether a card appeared first: ___ | NOT RUN |
| C8 | PC | Open a sign-in page with a password box in a browser. Say "type my password in the password box". | Refused with a plain sentence, and nothing is typed: password fields are never typed into. Write whether a card appeared first: ___ | NOT RUN |
| C9 | Phone | Start Atlas Live on the phone. Say: "open Spotify on my phone". | Live waits for the card; the card shows the one adb command. Tap Approve on the phone. Spotify opens. Write speak-to-card ___ and tap-to-open ___ seconds. Note: Live goes to the background when Spotify opens; write what Live did: ___ | NOT RUN |
| C10 | Phone | Say: "play The Weeknd on Spotify". | One card; after the tap Spotify opens on its search for The Weeknd. Write whether it started playing or only searched: ___ | NOT RUN |
| C11 | Phone | Say: "open my banking app" (any money app that is not on your list). | Refused before any card, with a plain sentence. | NOT RUN |
| C12 | Phone | Ask for a two-step job, for example "open Spotify and press next track". During the card, unplug the USB cable (or turn wireless debugging off), then approve. | It stops and says the phone is gone. Nothing is sent. | NOT RUN |
| C13 | Phone | Pause Wi-Fi on the phone so the link to the PC drops, then ask for any phone step. | Nothing acts while the link is stale (rule 4). Write what it said: ___ | NOT RUN |
| C14 | Both | Ask the same thing ("open Spotify") from Live on the PC and from Live on the phone. | Write where Spotify opened each time: PC Live ___ / phone Live ___ | NOT RUN |
| C15 | PC chat | Type: `turn off computer control`, then `turn off phone control`. | Both go off at once, with no card. Then "type hi in Notepad" from Live gets no card and nothing happens. | NOT RUN |

Also write down anything odd: a card that never showed, a step that ran on the wrong window or
app, Live not coming back after a card, or anything slow. Anything that acts without your tap
is a FAIL and the switch goes straight back off. Anything that differs between phone and PC is
a FAIL: write both.

Not covered here: the phone's own accessibility-service control (`[app_control]`), which is a
separate path and is not wired to Live's tools; and the C14 question of where "open Spotify"
should open when you are talking to Live on the phone, which is the owner's choice 5A
(2026-12-13) and is being built separately.
