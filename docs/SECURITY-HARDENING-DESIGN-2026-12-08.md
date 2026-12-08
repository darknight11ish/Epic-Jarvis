# Security hardening: designs for the 2026-12-06 audit items (S1, S2, S3)

Written 2026-12-08 from the audit's S1/S2/S3 and `docs/defect-register.tsv`. Plain words first, details after.
**Nothing here changes a key, touches signing, or writes to the owner's live install.** Each item says what was built, what was only designed, and what has to be tried on the owner's PC.

## S2 - the private-chat fence (DEF-090): built

**The problem.** A private chat promises its words stay on the PC. The egress gate (`jarvis_egress_gate.check_egress`) can refuse a send for exactly that reason (`local_only=True`), but no live caller ever passed it. So a private turn was kept off the cloud only because the cloud switch was OFF. The day that switch is turned on, the private rule would have been the one nobody had ever run.

**What is built (this PR).**
- `jarvis_private_chat.turn(body)`: a `with` block that marks one chat turn private (only JSON `true`, same strict reading as before), and `in_private_turn()` to ask.
- The gate: when its caller does not say either way (`local_only=None`), it asks `in_private_turn()`. Any doubt reading it counts as private. So every caller of the gate is fenced, including ones nobody remembered to edit.
- `ApiChatbot` (the "ask another AI" driver) reads the flag when it is created and when it sends, because its request goes out on a thread of its own and a new thread does not inherit the flag. Once private, always private.
- A test (`backend/test_private_egress_fence.py`) that goes THROUGH the live wrapper, as the register row asked.

**What is NOT done, and why.** The code that starts a chat turn and does the cloud send lives in `jarvis_hud.py`, which is not in this repository (it is patched on the owner's PC). Until that turn handler is wrapped in `with jarvis_private_chat.turn(body):`, the fence exists and is tested but a real private turn does not enter it. That is a one-line change to be made where the hud is, by a thread that can see it. The same goes for the paused cloud-escalation dial. DEF-090 therefore stays open.

## S3 - memory.db is not encrypted at rest (DEF-055): design only

**What is true today.** Chat history and backups are AES-256-GCM; the memory facts are plain SQLite. Anything running as the owner's Windows user can read them.

**Recommendation: encrypt the TEXT of each fact, the way chat history already does, not the whole file.**
- Same key and unlock path as chat history: a 32-byte key in Windows Credential Manager (a second entry, so losing one key never loses the other). Same fail-closed rule: if the key cannot be read, memory is not read or written in plain text.
- Each text column (fact text, the owner's own sentence, topic names) sealed with AES-256-GCM, fresh nonce, row id as associated data, as in `jarvis_chat_log.py`.
- Why not a whole-file cipher (SQLCipher): it is a new native dependency on Windows, and the file is also searched by embeddings and keyword indexes. Field encryption uses the package already installed.
- **The catch to decide before building:** search. A keyword index over encrypted text cannot work, and an embedding vector leaks a lot about its sentence. Options: (1) keep vectors plain and say so, (2) keep an in-memory index built after unlock, never on disk. Recommendation: (2) for the keyword index, and tell the owner plainly that vectors stay plain until they are measured.

**Migration plan (required before any code ships).**
1. Switch is OFF by default; turning it on raises an approval card like every other change.
2. First step is a copy: `memory.db` -> `memory.db.pre-encrypt.<date>` plus a verify that the copy opens and has the same row counts. No copy, no migration.
3. Rows are sealed in one SQLite transaction. After it, every row is opened again and compared with the copy. Any mismatch rolls the whole thing back and leaves the original untouched.
4. **Rollback:** a "decrypt back" command that does the reverse with the same checks, and the backup file is kept until the owner deletes it.
5. **Recovery:** the key is also written to the existing encrypted backup route, so a reinstalled Windows account does not lose the facts. Needs the owner's say-so on where the key backup lives.

**Must be tried on the owner's PC, never from here:** the real Credential Manager key, the real `memory.db`, and search speed on the real size.

## S1 - the update trust chain: what the repository can and cannot do

The audit's five suggestions, sorted by who can do them:

| Item | Where it lives | Status |
|---|---|---|
| (a) GitHub "environment" with required approval for the signing job | GitHub settings, then one line in `desktop-release.yml` | **Owner**: create the environment first. Adding the `environment:` line before it exists would stall every release, so it is not in this PR. |
| (b) CODEOWNERS + required human review for gate, update, signing, workflow files | A repository ruleset setting | **Owner**. A CODEOWNERS file only matters once the ruleset requires code-owner review, and today the owner is also the author, so it would block every PR until set up carefully. Not added. |
| (c) Remove the personal-branch release trigger | `desktop-release.yml` | **Owner's call**: the owner installs from that branch today (the workflow's own comment says so). Removing it changes how updates reach his PC. |
| (d) A separate release key from the debug key | `scripts/rotate-android-signing-key.ps1` | **Owner, on the PC.** Changing the phone's signing key makes Android refuse to update over the old app: the phone app must be uninstalled first, losing its data. Never done from here. |
| (e) Passkey or hardware 2FA on the GitHub account | GitHub account | **Owner.** |

**Update-flow rows.** DEF-104 is a one-line fix and is in this PR (the startup check's answer is now written to `jarvis-desktop.log`). DEF-098 to DEF-103 change the update module and its installer behaviour (progress pop-up, pinning the two halves to one release, a refresh button, the install door, the restart promise). They sit in files that DEF-036's open row also claims and they cannot be tested without a real Windows install and a published release, so they are left for a thread that can run on the PC.
