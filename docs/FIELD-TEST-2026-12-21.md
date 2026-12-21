# Field test 2026-12-21 - phone and desktop settings, tools and scaling

**Run 2026-12-21, 13:40-15:10 PST, on the owner's PC and the test phone.** Phone: app `com.jarvis.client` 0.2.7263 (a newer build, `e394bf2`, was on offer and not installed), OnePlus, 1080x2412 at 480 dpi, driven over `adb` (`uiautomator dump`, taps, screenshots). Desktop: Atlas Desktop 0.2.944 with backend 0.2.944 (0.2.958/0.2.989 were on offer and not installed), read and driven through Windows UI Automation. The step-0 binary build gate (`tools/check_field_test_binaries.py`) was **not run**, so every row is evidence for these two installed builds only, not for `main`.

**How to read it.** PASS means the thing was driven and its effect confirmed. PARTIAL, BLOCKED and NOT DRIVEN are never passes. "Read" means the screen's words were read and nothing was changed, which proves the control is shown, not that it works.

**Rules followed.** No cards approved (see the list below). Nothing updated. The desktop app was restarted by the owner, not by this test, after the crash in row 1. Every setting changed was restored, and each was read back.

## The rows

| # | Item | How driven | Verdict | Evidence |
|---|---|---|---|---|
| 1 | Desktop app stays up | Ran for about 33 min while the test used it | **FAIL** | `jarvis-desktop.exe` 0.2.944 crashed at 14:13:10 PST (Windows Application Error, exception `0xc0000409`, fault offset `0x8450c4`, subcode 7 = fail-fast app exit). The backend, which the app supervises, died with it; nothing listened on port 4719 and the phone said "Your PC isn't answering." See "The crash" below. |
| 2 | Desktop Text size (90 / 100 / 115 / 130 / 150 %) | UI Automation: clicked 130 % then 90 %, read each button's height | **PASS** | Buttons were 31 px high at 100 %, 40 px at 130 %, 29 px at 90 %. 100 % was restored and read back. |
| 3 | Phone text size (Android font scale) | `adb settings put system font_scale 1.3`, then back to 1.0 | **PASS** | Home buttons grew from 39 to 50 px high and from 130 to 167 px wide (about 1.28x) and returned exactly at 1.0. The scale was read back as 1.0. |
| 4 | Phone to PC setting sync ("Keep the animal still") | Tapped the row on the phone twice | **PASS** | `~/.openjarvis/animal.json` `switches.still` went true, false, then true again (read after each tap). Restored. |
| 5 | PC to phone setting sync, desktop side ("Keep the animal still") | Desktop checkbox switched Off by UI Automation, then by a real Space keypress, 18 s wait each | **FAIL** | The checkbox showed Off, but `animal.json` stayed `true` and its `changed` stamp did not move, on both tries. The phone's own toggle writes the file within a few seconds (row 4), so the desktop's change was not saved. Restored to On. Could be a harness artefact, but the real keypress reproduced it, so it needs the owner's own click to settle. |
| 6 | Desktop change shows on the phone | Not driven | **NOT DRIVEN** | The phone's switch state is drawn, not in the accessibility tree. Row 5 failed first, so there was no change to show. |
| 7 | Phone Settings, six sections | Read with `uiautomator`, scrolled to the end (Talking and learning, What Atlas may do, Security devices and backups, Notifications, How it looks, AI model limits and the rest) | **PARTIAL** | All six open and list their rows (about 1,700 lines). Switch states are not readable, so no switch was proven. "AI model, limits and the rest" was walked but not reviewed row by row. |
| 8 | Desktop Settings window | Read through Windows UI Automation (4,674 strings) | **PARTIAL** | Reads fully. Only Text size and one animal switch were driven. |
| 9 | Ask "what time is it" from the phone | Typed in the chat box | **PASS** | "It is 14:09 on Monday 21 December. Answered on your PC without the AI model." The clock was right. |
| 10 | Timer by chat ("Set a timer for 1 minute") | Typed on the phone | **PARTIAL** | The phone showed "Done - took 0:03". The backend log has `schedule.fired kind=timer` entries at 22:11:40Z, 22:11:47Z and 22:12:38Z, but they cannot be tied to this one timer, and the ring was not observed. |
| 11 | Plain model answer ("Why is the sky blue") | Typed on the phone | **NOT DRIVEN** | Sent while the model was cold after the restart and typed into a box that still held other text; the answer was never read. Not counted. |
| 12 | Web search by chat | Typed on the phone twice | **BLOCKED** | First try: Atlas said "the web search tool failed to reach any search engines" (took 3:37, cold model). SearXNG itself answered with results in 3 s when asked directly from the PC. Second try raised an approval card that says "LEAVES THIS MACHINE"; under the owner's rule it was **denied, not approved**. So a working search was never seen. |
| 13 | Calendar read by chat | Typed on the phone (the question text got a stray fragment appended) | **PARTIAL** | Atlas answered honestly that Google Calendar is not connected and said how to set it up. No card. Local calendar contents were not shown. |
| 14 | Phone header state | Read on Home | **FAIL** | After the restart it read "Connected - Model not running" while `ollama ps` on the live lane (port 11436) listed a loaded model (`jarvis-primary`, later `qwen3.5:9b`). Before the crash it said the same while `jarvis-primary` was loaded. |
| 15 | Phone to PC screen scaling (a phone picture reaching the PC) | Not driven | **NOT DRIVEN** | Needs the phone-control or file-send tools, which raise cards. |
| 16 | PC to phone screen scaling (the PC's screen picture on the phone) | Not driven | **NOT DRIVEN** | "Look at this" needs a screen look on the PC and its own switch; no look was started. The phone's layout scaling is row 3, the desktop's is row 2. Both directions of *picture* scaling remain untested. |
| 17 | Backups | Read on the phone | **FAIL (state, not a code fault)** | "Last backup: 37 days ago." A "Back up now" press was not made (it would write a file on the PC). |

## The crash (row 1)

- **Facts.** Windows Event Log, Application: `jarvis-desktop.exe` 0.2.944.0, faulting module the same exe, exception `0xc0000409`, fault offset `0x8450c4`, 14:13:10 PST. Problem signature P9 is `7`, which is `FAST_FAIL_FATAL_APP_EXIT`: the process ended itself through an abort or terminate, it was not killed from outside and it was not a stack overflow (`0xc00000fd`).
- **Just before.** The test was typing a timer request on the phone (14:10) and then a plain question (14:11). `jarvis-desktop.json` was last written 14:12 and `notifications.json` at 14:13. The desktop log is in **UTC** and has no line between 21:54 and the restart at 22:42 (UTC); the backend's last error is a harmless `ConnectionAbortedError` from a client that went away. A different program, `chrome-headless-shell.exe`, had also crashed at 14:02 (`0xc0000005`); no link is shown.
- **What the Rust code says.** `Cargo.toml` sets `panic = "abort"` for release, so any Rust panic ends the process with exactly this exception. But `crash_notes::install_panic_hook` (`src/crash_notes.rs:159`) records a note before aborting, and `crash-notes.json` was last written 13 Dec, so **no panic note was written for this crash**. That points away from an ordinary Rust panic and toward an abort from native code (the WebView, a C library) or a second panic inside the hook. `strip = true` means the offset `0x8450c4` cannot be turned into a function name from this build. **The cause is not findable from what is on disk.** A Windows crash dump or a non-stripped build would settle it.

## Settings changed during the test, all restored

| Setting | Changed to | Restored |
|---|---|---|
| Desktop Text size | 130 %, then 90 % | 100 %, read back |
| Keep the animal still (phone taps) | off | on, read from `animal.json` |
| Keep the animal still (desktop checkbox, two tries) | off | on |
| Phone font scale | 1.3 | 1.0, read back |

## Cards

**Approved: none.** One web-search card ("Atlas wants to search the web", marked LEAVES THIS MACHINE) was raised by this test's question and **denied** by this test. Seen but **not ours** and not touched: a "github inspect" card waiting on the phone, and a past "search the web" card shown as "Approved - 5 min ago - phone" that this test did not approve (it appeared in the history while only this test was driving the phone; who approved it is unknown).

## Bugs found, with evidence (none fixed)

1. Desktop crash, row 1.
2. Desktop animal toggle not saved, row 5.
3. "Model not running" on the phone while a model is loaded, row 14.
4. "Jarvis" is still the assistant's name in many phone and desktop sentences, against the Atlas naming rule: for example "Jarvis leaves the choice to Ollama", "How Jarvis talks", "PERSONALIZE JARVIS", "Floating Jarvis" (phone Settings, desktop Settings: 262 lines say Jarvis, 242 say Atlas).
5. Wording slip on the desktop: "A Atlas you started yourself is never taken over."
6. The phone's "Your PC isn't answering" card says "It has been 11571 seconds" (about 3 h) although the PC had been gone for minutes.
7. The phone's Settings page "Not sent yet: the face and the state colours are shared with your desktop" shows while the PC was reachable (read once, not reproduced).
8. Phone Home: the "Watch this phone with me" card fills the chat area on a 2412 px screen and pushes the conversation into a strip.
9. Web search by chat: "failed to reach any search engines" while SearXNG answered directly (could be the cold start; not re-run after approval was denied).

## Never field-tested (not driven in this run)

Voice (wake phrase, talk button, Live), hands-free, call recording, the Brain window and Galaxy, Presets and model switching, installing a model, file send in both directions, phone-control tools, "Look at this" and "Watch with me" in either direction, picture mode, notifications reading, the notification styles, quiet hours, quotes, backups (made or restored), App lock and signed approvals, pairing and removing a device, lockdown, widgets, glass look and floating face, picture-in-picture, Quick Settings tiles, desktop update (not allowed), phone update (not allowed), personalization quiz apply, spending, email, GitHub tools, browser control, Obscura, home control, any tool behind a card, and the question of how any setting that needs a card behaves, because no card was approved.

## Method notes

Phone chat answers do not appear in the accessibility tree while the keyboard is up or while the answer streams; screenshots were needed. The chat box's Send button moves when the keyboard opens, which broke two automated sends. Scripts are in the shared notes folder, `fieldtest-evidence/`.
