# Atlas version ledger

Kept by the "Fix and merge open Atlas PRs" thread. Updated on every merge.
Rule (Mario, Dec 14): field-test only what merged AND got installed since the last field test. Never re-test something that already passed and hasn't changed.

## How updates reach Mario
- PC: every merge to main starts a "Desktop release" build. A newer merge cancels a build still running, so on busy nights only the last build finishes. Atlas's updater installs the newest finished build.
- Phone: the phone app updates from GitHub's "client-latest" download. A new one is published only when a merge's phone check (build + emulator start-up) passes on main. Since Dec 13, 6:19 AM PT no main phone check has passed: main's phone tests don't compile (AtlasTriggersTest, fixed in #2143) and busy nights replaced waiting runs. So the download is stuck at that build.

## Finished PC builds (newest first)
| Build | Finished (PT) | Last PR in it |
|---|---|---|
| 0.2.896 | Dec 14, 1:35 AM | #2143 batch (phone yes starts PC update, updater, voice card) |
| 0.2.895 | Dec 14, 12:11 AM | #2123 Live tools say Atlas |
| 0.2.888 | Dec 13, 11:40 PM | #2088 File Guardian |
| (earlier build) | Dec 13, 12:28 PM | #2054 Playbook notes |
| (earlier build) | Dec 12, 9:34 AM | Atlas words in GitHub answers |

## Installed on Mario's PC
- Not yet confirmed (asked Mario Dec 14, 12:00 AM). He updated on the night of Dec 13. Before 11:40 PM PT he'd have the 12:28 PM build; 11:40 PM to 12:11 AM, 0.2.888; after that, 0.2.895.
- To confirm: Atlas Settings, Updates card shows the installed version (0.2.888 = newest).

## Merged into 0.2.888 but not in the 12:28 PM build (needs install, then field test)
- #2029 Phone: start-up profile so the app opens faster. Test: phone app cold start feels quicker.
- #2035 Faces: small cheer when a to-do is ticked off. Test: tick a to-do, watch the face.
- #2037 Phone and browser control never act in a bank, wallet or password app. Test: ask Atlas to open a banking app by voice; it should refuse.
- #2062 Hey Atlas on the desktop shows "heard you" at the first pause. Test: say "Hey Atlas" at the PC.
- #2063 Phone setting to listen for Hey Atlas while the PC is off. Test: turn the setting on, PC off, say "Hey Atlas".
- #2068 Phone closes its live connection cleanly on cancel. Test: start then cancel a reply on the phone; no stuck spinner.
- #2089 Test-system change only. No field test.
- #2091 Phone: Approve from a notification opens the card first. Test: approve something from a notification.
- #2092 Tool updates save installed versions first, say what changed, undo by card. Test: run a tool update, then undo it.
- #2099 Workout coach steps 2 to 4 (log, progress, next-time ideas). Test: log a workout by chat.
- #2077 Live: change any Live timing by asking; desktop says the can't-answer line. Test: in Live say "wait longer before you stop listening".
- #2084 Fast and Agentic + Vision presets show their real 196,608 window. Test: look at the preset list.
- #2002 One-button clipboard push: two buttons and a holding slot. Test: push clipboard PC to phone.
- #2078 Atlas on Linux, and the phone answers job notices and NFC tags. Test: answer a job notice from the phone.
- #2083 Every model lane checks the prompt fits before sending. Test: long chat; no "too long" crash.
- #2095 Progress box names the background job and says when it may be stuck. Test: start a long job, read the box.
- #2085 Forget-a-time-frame message says Atlas. Test: "forget the last hour".
- #2086 Each recalled fact held to 500 characters in the prompt. No visible change; no field test.
- #2110 GitHub writes refuse the sealed test set. Safety rule; no field test.
- #2008 Tool chat: three wrong quick answers now reach the right tools. Test: the three tool phrases from the field-test list.
- #2087 Memory: "Kept quiet" list with "Bring it up again", and "Your words" on saved facts (both apps). Test: open Memory on PC and phone.
- #2088 File Guardian keeps the newest copies; uploads can't overwrite each other. Test: upload the same file twice.

## In 0.2.895 but not in 0.2.888 (merged Dec 13-14 around midnight PT; needs install, then field test)
- #2009 Deep research: a report with sources, behind two approval cards. Test: ask for deep research on a topic; approve both cards; read the report.
- #2056 Look-alike tools shown to the model as eight combined tools. Test: the tool phrases from the field-test list still pick the right tool.
- #2105 Forget one saved fact from chat or Atlas Live, after one card. Test: in Live say "forget that my car is blue".
- #2113 Atlas Live: "repeat that" and "carry on" after you cut it off. Test: interrupt Live, then say each.
- #2115 Atlas Live: an "is Live ready?" check and Live-only delay numbers. Test: ask "is Live ready?".
- #2116 Atlas Live goes first: background model work waits while Live is on (a switch). Test: turn the switch on, start Live during a background job.
- #2123 Live voice tools say "Atlas" in their spoken replies. Test: use a voice tool in Live and listen for "Atlas".

## Phone downloads available
- 0.2.6685 from main dc89874 (#2143), published Dec 14, 1:53 AM PT. Has every phone change in the list below plus #2143. Not yet installed.

## Installed on Mario's phone
- Build from main debc24e = #2025, merged Dec 13, 6:19 AM PT (Mario updated from GitHub on Dec 14 and got this one). Corrected Dec 14: an earlier note here said Oct 24; that is only when the download page was first made.

## Phone changes merged since debc24e (NOT on the phone yet; need a new phone download, then field test)
- #2076 Live Update chip's line coloured on Android 17. Test: start a long job, look at the chip.
- #2048 Visual cards: quizzes and step-by-step guides (still switched off). No field test until switched on.
- #2029 Start-up profile so the app opens faster. Test: cold start feels quicker.
- #2035 Faces: small cheer when a to-do is ticked. Test: tick a to-do on the phone.
- #2063 Listen for Hey Atlas while the PC is off. Test: setting on, PC off, say "Hey Atlas".
- #2068 Live connection closes cleanly on cancel. Test: start then cancel a reply; no stuck spinner.
- #2091 Approve from a notification opens the card first. Test: approve from a notification.
- #2092 Tool updates: undo by card (phone side). Test: undo a tool update from the phone.
- #2099 Workout coach steps 2 to 4. Test: log a workout on the phone.
- #2084 Preset list shows the real 196,608 window. Test: look at the preset list.
- #2002 Clipboard push: two buttons and a holding slot. Test: push clipboard PC to phone.
- #2078 Phone answers job notices and NFC tags. Test: answer a job notice; tap an NFC tag.
- #2085 Forget-a-time-frame message says Atlas. Test: "forget the last hour" on the phone.
- #2087 Memory "Kept quiet" list and "Your words". Test: open Memory on the phone.
- #2009 Deep research cards (phone side). Test: approve a deep research card on the phone.
- #2056 Combined tools (phone side). Test: tool phrases on the phone.
- #2123 Live voice tools say "Atlas". Test: voice tool in Live on the phone.
- #2094 Phone chat: long chats fit in whole messages and say what was left out. Test: long chat on the phone's own model.

## Merged Dec 14, 1:25 AM PT (#2143, main dc89874), in the next PC and phone builds
- #2137 Phone fingerprint yes on a desktop "update Atlas" card starts the PC update. Test: rows U1-U2 in docs/FIELD-TEST-PLAN-2026-12-11.md.
- #2127 Updater keeps going when Atlas closes. Test: covered by U1.
- #2128 Voice training card wording. Test: open voice training, read the card.
- #2129 Phone tests compile and docs count fixed. No field test.

## Merged Dec 14, 9:41 AM PT (#2147, main 71917d3), in the next PC build
- #2147 Locked box for Android app builds (Docker: only the app's folder, no internet). PC only. Does nothing until Mario runs `python jarvis_code_box.py prepare` once on the PC with Docker Desktop running; until then builds run as before and the card says why. Test: rows B1-B9 in docs/FIELD-TEST-PLAN-2026-12-11.md.

## Known problem on main (not a field-test item)
- #2056 made one test on main fail (test_tool_exam_coverage). The test was out of date, not Atlas. Fix in #2145.

## Fixes Mario is waiting for, not merged yet
- #2096 Live reads remembered answers aloud (instead of "that answer uses things I remember, so it's on my screen"). Not merged, not in any build. Brought up to date and testing (Dec 14, 12:00 AM PT). Needs PC update AND phone app update once merged.
- Next phone download: publishes automatically once #2143 and #2145 merge and main's phone check finishes (build + start-up test). It will carry everything in the list above.
- #2152 Desktop updates stop asking for Windows approval (per-user installer only). Merged Dec 14, 4:50 PM PT (main 38d0f17), in the next PC build. PC only. Test once installed: update Atlas Desktop twice. The first update may show one last Windows box while it clears the old all-users install records; the second should show none.
- #2142: faster GitHub checks plus the optional PC test switch. Not an Atlas change; no field test.

## Adaptive Atlas (Mario's "Build all of them", Dec 14)
- #2150 Habit offers. Merged Dec 14, about 4:41 PM PT (main c425999), in the next PC build. PC only. A short follow-up you repeat (like "shorter please") becomes an offer to make it a default; nothing changes without your yes. Settings switch can turn it off. Test: ask three answers in a row and follow each with "shorter please", then say "any habit offers?" and answer the card.
