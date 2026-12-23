# What one app can do that the other cannot (2026-12-23)

The owner asked: *"I want full parity of everything possible between the atlas
desktop program and phone app. Build it."* This is the list of gaps, from
`ARCHITECTURE.md` section 8 ("One-sided on purpose") and
`tools/check_parity.py`, read on `main` on 2026-12-23. It is a reading of those
two sources and the code, not a test of both apps side by side.

Three marks:

- **Build** - nothing stops it. In the order they are planned (most used first).
- **Cannot** - the other device physically cannot do it.
- **Rule** - a standing rule or an earlier safety decision of the owner's stops
  it. It stays as it is until the owner says otherwise.

Things **neither** app has a screen for (helpers, deep research, photo search,
GitHub, plugins, booking and others that are chat phrases only) are not parity
gaps: asking in chat works the same on both.

## Build: missing on the phone

| # | Gap | Note |
|---|---|---|
| 1 | Connect an account (Gmail, calendar link, CalDAV, GitHub, Slack, a website login) and remove one, starting from chat | In progress. The card was PC-only by a safety choice; the owner changed it for this work. |
| 2 | Web search keys and account keys typed in Settings (Exa, Tavily, Brave, DeepSeek, mail, Home Assistant) | Same safety choice as row 1; follows the same signed, private path. |
| 3 | Edit, move and reorder reminders in Coming up | The PC already offers it to every app. |
| 4 | Create a reminder that opens a web page, a note or the briefing | A PC file path cannot be picked from the phone, so that one kind stays on the PC. |
| 5 | Scope chat to a project (on the desktop: phone has it) | See "missing on the desktop". |
| 6 | Edit the "About you" style lines | |
| 7 | The notes editor's formatting toolbar and templates | |
| 8 | The Anti-Slop filter's other three controls | Left off the phone only to keep it small. |
| 9 | How fast a spoken reply is (the timing card) | |
| 10 | Install, turn on and edit skills; remove a turned-off skill | An earlier decision kept these on the PC; they add code to the PC. **Ask the owner first.** |
| 11 | Turn several tools on with one card; turn a tool on at all | Turning things ON is PC-only by rule (below). Turning OFF already works. |
| 12 | The private-chat switch | Server support exists. |
| 13 | Model recommendations and benchmark | Phone has chat answers only; see the model catalogue rule below. |
| 14 | Multiple chat windows | A phone shows one screen; History already switches chats. Not planned. |

## Build: missing on the desktop

| # | Gap | Note |
|---|---|---|
| 1 | Chat about one project (`project` field) | |
| 2 | Attach a recording (audio file) in chat | The PC can already read eight audio formats. |
| 3 | Record a voice draft in pieces and play it back | The Rust microphone code would have to give the audio back to the page. |
| 4 | Dots on tabs | No tabs row on the desktop; the cards already show in the bar and HUD. Not planned. |
| 5 | Day-counter and quote notifications | |
| 6 | Notification styles | Windows draws its own toast from a template, so only the words could change. |
| 7 | Tap-to-fix's heard words under the note editor | |

## Cannot (the device cannot do it)

**Only a phone can:** NFC tags; the headphone button, Quick Settings tiles, home
screen widgets, app shortcuts, the Share sheet; reading phone notifications,
SMS and calls, unknown callers, call recording; the phone's camera, battery,
ringing, haptics, place reminders (GPS); wake words, speech and models that run
on the phone; app control through Android accessibility; Android's Live chip and
picture-in-picture; scanning the pairing QR code; "Wake my PC" (a sleeping PC
cannot wake itself).

**Only the PC can:** global hotkeys, the tray icon, window size memory,
recording what the PC plays (meetings), watching the PC's screen or selection,
starting and stopping Atlas's own programs, the Windows Credential Manager
itself, keeping the PC awake, using another computer as a satellite, PowerShell
commands, building Android apps over the PC's USB cable, and Windows' own
speech/OCR choices. Google sign-in (Tasks, Calendar) returns to an address only
the PC can reach, so it starts from either app but is finished in the PC's
browser.

## Rule (stays one-sided until the owner says otherwise)

| What | Which rule |
|---|---|
| Browsing a model catalogue | `CLAUDE.md`: no catalogue on the phone |
| Editing the memory graph, rewording or forgetting any fact, exporting memory | `CLAUDE.md`: no memory graph editing on the phone |
| Deep config editing, shutting the backend down | `CLAUDE.md` |
| Speech to text in a client | `CLAUDE.md` |
| Clearing a rush latch, approving in bulk | `CLAUDE.md` |
| Loosening what asks first, turning Lockdown off, bringing back the old shared key, restoring a backup, deleting older backups, loosening where the standing cloud switch or provider is set | Earlier owner decisions: making Atlas less careful is done at the PC |
| Making a pairing code or a device key, the per-phone ability switches | A phone must never widen its own access |
| Adding a folder, app folder or protected item Atlas may look at; choosing a coding project folder; pasting a change into a task | Earlier owner decisions: these point at files on the PC |
| Signing in to a chatbot website or support chat | It happens in a browser window on the PC ("Solve it here" already covers captchas) |

## Already level (checked 2026-12-23)

Approval cards, chat and Live, voice settings, reminders and timers, memory
lists with Forget, History, Projects, updates, hardware, notes (read, save,
rename, move), widgets, faces and appearance. `tools/check_parity.py` reports no
undecided route drift.
