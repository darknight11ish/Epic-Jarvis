# PR queue handoff, 2026-12-30 about 12:45 UTC

Written by the Claude Duet PR manager, which has stopped. The owner asked (12:41 UTC) to pause and
move all work to Claude Code sessions. Check each point against GitHub before acting on it.

## State
- `main` is f9457cd405 (PR 2687). It passed all seven required checks and both releases were published.
  He still has to update the PC and phone; nothing from today is tried on a device.
- **Auto-merge: none armed.** PR 2701 had it; turned off at the pause.

## Queue, in priority order

### Batch 1: PR 2701 (nine fixes: #2689 to #2697) - approved
- The owner pressed "Merge all" (12:11 UTC, card cmsg_019CxHv5wQ1amFRNi8fVmZny7URL4XhUPG9VyEkZZTddG4).
- Head d216b5d468, tests were still running at the pause. Local suites passed on the combination.
  Merging it closes #2689 to #2697 as merged. Includes #2689, which stops "Old logs" resetting update settings.
- **Check before merging:** #2693 (inside 2701) narrows a phone screen refusal. "Merge all" covered it,
  but the project notes (4:37 AM Pacific) say to hold safety-loosening 2693 until he has chosen.
  Ask him, or rebuild the batch without it.

### Batch 2: PR 2698 (safety fixes) + PR 2699 (five screen faults) + accepted advisories - approved
- Same "Merge all" press. Both were drafts; marked ready so the Windows tests run (running or queued
  at the pause; the old red rust/powershell-5/credential-manager/backend-windows results are only from
  the draft state). Windows and Android results were not known when he chose.
- Both merge cleanly on top of batch 1; the related backend suites, repo checks, cargo fmt and Windows
  clippy passed on that combination here. Put them in one pull request after batch 1.
- He pressed "Accept" on the zip and bincode notices (12:20 UTC, card
  cmsg_019CxHv5wQ1amFRNi8fVmZnyRNLyjsS2VWFszD4q22n6GX). Not on GitHub yet: apply the patch below in
  the same pull request. Note the zip ones are vulnerability notices, not "unmaintained".

### Not approved for merge (hold until he chooses)
- #2700 read aloud + read-along Reader (he chose to build all of it; no merge yes seen).
- #2702 "what can go out" (a card for it was planned once its fixes are in).
- #2703 free-scrolling fingerprint card, #2704 App control switch, #2705 refuse bank sites
  (he pressed "Build all"; no merge yes seen).
- #2688 Liquid Glass (wants a truer version and new names first).
- Voice-training choices (before merge). Self-code map refresh (on hold).

## Rules that applied
Merge only when the required checks pass; never delete branches or close a pull request; nothing
installs by itself; `claude/project-thread-48ax68` (skeptic test tool) is not queued.

## Patch: `jarvis-desktop/src-tauri/deny.toml`
`cargo deny check licenses advisories sources` passed with it.

```diff
diff --git a/jarvis-desktop/src-tauri/deny.toml b/jarvis-desktop/src-tauri/deny.toml
index 4839e64134..4c333fb771 100644
--- a/jarvis-desktop/src-tauri/deny.toml
+++ b/jarvis-desktop/src-tauri/deny.toml
@@ -62,6 +62,27 @@ ignore = [
   # and its local index cache knew only up to 0.18.2. Bump it on the next
   # dependency refresh that has a working registry, and this line comes out.
   "RUSTSEC-2026-0594",
+  # Accepted by the owner on 2026-12-30. Both crates come in only through
+  # harper-core 3.2.0 (the grammar checker), its newest release, so there is
+  # no version to move to. Revisit when harper moves.
+  #
+  # bincode, unmaintained (harper-core -> harper-brill -> burn). Not a
+  # vulnerability.
+  "RUSTSEC-2025-0141",
+  # zip 8.6.0: these eight ARE vulnerability notices, about unpacking a ZIP
+  # file somebody else made (fixed in zip 9.x). In harper-core the only code
+  # that opens a ZIP is the Weirpack loader (`Weirpack::from_bytes`), which
+  # nothing in harper-core calls on its own and Atlas never calls
+  # (`story_grammar.rs` uses the linter only). Checked in the harper-core 3.2.0
+  # source on 2026-12-30. Remove this block if Atlas ever loads a Weirpack.
+  "RUSTSEC-2026-0367",
+  "RUSTSEC-2026-0368",
+  "RUSTSEC-2026-0369",
+  "RUSTSEC-2026-0429",
+  "RUSTSEC-2026-0545",
+  "RUSTSEC-2026-0546",
+  "RUSTSEC-2026-0547",
+  "RUSTSEC-2026-0548",
 ]
 
 [sources]
```
