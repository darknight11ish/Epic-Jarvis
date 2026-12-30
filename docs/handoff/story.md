# Hand-off: story mode test and read-along (paused 30 December 2026)

The owner said: "Pause and transfer all work to Claude code sessions NOW". All code is on this branch.

## His picks (buttons, in order)
1. Test story mode (the Story desk) and read aloud; research read-along, notes, pause and chat. Done.
2. "Do all": fix the 3 faults, build a read-along screen on PC and phone, add notes and asking about the text,
   read the screen aloud inside it (off until he turns it on). Built, not yet verified.
3. "Install it": a test browser (Chromium) on the cloud computer, for pictures. Blocked there: that machine
   disables Playwright browser downloads (PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1).

## Where it is
- Commit ac694535: the 3 fixes. Commit 7090babb: the Reader. Both are PR #2700 (also branch
  claude/project-thread-jq7yhy), set to draft so it is not merged before he has seen the screen.
- The coordinator asked for the fixes as their own small PR. They share #2700 only because the thread could push
  one branch; splitting is easy (branch from ac694535).

## Checked
- Locally: Story desk tests 118, screen tests 226, rules 274, twin, parity, self-code and docs-map checks,
  reader-core node test, cargo fmt. The click-a-sentence fault was replayed with a stand-in player, before and after.
- GitHub on ac694535 (fixes only): Rust, Windows backend, PowerShell, credential manager and phone unit tests passed;
  other shards were still running.
- GitHub on 7090babb (Reader): had not run yet. The Reader's Kotlin and Rust have NEVER been compiled.
  Its browser UI tests have not run.

## Left to do
- Get #2700's checks to run and fix what fails.
- Pictures of the new screen from Atlas's real parts; he wants them before it is called done.
- "Open the reader" by chat/Live and a Find-anything or menu entry (they regenerate shared fixtures).
- No web page, PDF or Word input yet.
- Nothing tried on a real PC or phone. Check "Read my screen" takes the window he was using, not another.

## What "read my screen aloud" can read
Off by default, per device. One look's words, never saved. Existing refusals apply (password fields, password
managers, private windows; on the phone also bank and payment apps). The PC does not block bank websites by
itself, so the Reader also refuses pages with bank, payment or PIN words. That word list is a guess.
The switch is kept in the app; the PC's new POST /api/screen {"do":"text"} is this-PC-only and does not check it.

## Report
Test results, research and design: /mnt/project-files/atlas/read-along/report.md (spec.md beside it).
Device steps to try are in the report.
