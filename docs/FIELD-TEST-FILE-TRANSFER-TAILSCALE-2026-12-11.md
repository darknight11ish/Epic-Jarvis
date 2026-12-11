# Field test: sending files between PC and phone, and Tailscale (2026-12-11)

**Why this page exists.** Sending a file both ways is built, and so is Tailscale
support, but no record shows either one driven on the real PC and phone. The
2026-10-11 run only proved the approval card appears and is safe to deny, and the
2026-11-14 run stopped at the card on purpose (`FIELD-TEST-MATRIX-2026-11-14.md`
row 4, BLOCKED ON OWNER). Every real phone run so far used a NordVPN Meshnet
(`.nord`) name; none used Tailscale. **Until a row below says PASS with a date,
nothing here is proven.** BLOCKED or NOT-TESTABLE is never a pass.

**Before you start.** Install the newest phone app and make sure the PC backend
is running and listening on its Tailscale address with its token set. (A backend
listening only on `127.0.0.1` makes the phone say "Your PC isn't answering" even
though the PC is fine; that was the 2026-10-14 trouble.) Use a throwaway file
such as a 5 MB photo. Do not use anything private.

## Part A: file from PC to phone

| # | Where | Do this | Expect | Result |
|---|---|---|---|---|
| F1 | PC | In chat, type `send me <name of a file in a listed folder> on my phone`. | An approval card (`send_file_to_phone`) showing the exact file name, folder, size and how long the link lives. Nothing is sent yet. | TODO |
| F2 | Phone | Approve the card on the phone (or the PC). Open the file plate on the phone. | The file is listed, downloads in pieces, and says it was checked. | TODO |
| F3 | Phone | Tap Save. Open the phone's Downloads folder. | The same file, same size, opens normally. | TODO |
| F4 | PC | Use the desktop button "Send a file to your phone...", pick a file outside the listed folders. | Same card; after yes the phone can fetch it. | TODO |
| F5 | PC | Ask for a file, then say **no** on the card. | Phone shows nothing to fetch. | TODO |
| F6 | Phone | Send a 100 MB or larger file; switch Wi-Fi to mobile data halfway. | Either it finishes or it says in words that it stopped. No half file is kept as if complete. | TODO |

## Part B: file from phone to PC

| # | Where | Do this | Expect | Result |
|---|---|---|---|---|
| U1 | Phone | Settings, Folders, "Send a file from your phone". Pick a photo, then a PDF. | An approval card on the PC (`receive_uploaded_document`) names the file and the folder. Nothing is written before yes. | TODO |
| U2 | PC | Approve the card. Open the chosen folder's `From my phone` subfolder. | The file is there, same size. Open it and compare. | TODO |
| U3 | PC | Ask Atlas "what is in the file I just sent from my phone". | It finds and reads a PDF or note. A photo is stored but not read. | TODO |
| U4 | Phone | Send a file, say **no** on the card. | The phone says you said no; nothing lands on the PC. | TODO |
| U5 | Phone | Send a file named `test.exe` (rename a text file). | It is stored as a plain file and never run. | TODO |

## Part C: Tailscale

| # | Where | Do this | Expect | Result |
|---|---|---|---|---|
| T1 | PC | Tailscale signed in. Run `tailscale status`. Note the PC's name ending `.ts.net`. | A name. | TODO |
| T2 | PC | Settings, Connection, "Let my phone reach this": type the PC's **100.x number**, save, restart Atlas, add the firewall rule from `docs/INSTALL.md`. | Saved. A name here is refused. | TODO |
| T3 | Phone | Tailscale on, same account. Pair by the Tailscale **name**. | Pairing works; the PC may offer the name already filled in (that is the `tailscale status` lookup). | TODO |
| T4 | Phone | Try pairing again typing the 100.x **number**. | A plain sentence saying to use the name. | TODO |
| T5 | Phone | Switch Tailscale off, wait, switch it on. | Home says reconnecting, then connected within about a minute, without closing the app. | TODO |
| T6 | Phone | Lock the phone for 10 minutes, unlock. | Connected again, or says so in words. Note if Android's battery saver killed Tailscale. | TODO |
| T7 | Phone | Run parts A and B again over Tailscale. | Same results as over Meshnet. | TODO |
| T8 | Phone | Phone's Private DNS setting on, then off; reopen Atlas. | Name still resolves. Note which setting was on. | TODO |

## How to report back

Write PASS, FAIL or BLOCKED and the date in the Result column, with the app and
backend versions. For a FAIL, copy the exact words the phone showed.
