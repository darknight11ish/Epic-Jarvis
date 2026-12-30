# Handoff: three approval-card fixes (paused 30 December 2026, unfinished)

Branch: `claude/project-thread-x1nw5y`. It is origin/main (f9457cd4) with draft PRs 2698 and 2699 merged in, then one work-in-progress commit. No PR opened. Do not auto-merge.

## The owner's decisions (30 December 2026)
- Chose "Three fixes" on a card: (1) show the whole card on the phone, (2) fix risk labels and messages, (3) clear stale cards after a restart or Stop everything. He was told (3) changes a written rule; update that rule in the repo.
- NOT chosen: an extra fingerprint or Windows Hello for big settings. No safety check is to be added or removed.
- Later: paused and moved all current work to Claude Code sessions.

## What each fix means
1. **Whole card.** Keep the whole card (limit about 80,000 characters; the app builder allows 60,000), refuse longer ones in one place, never allow Approve on a card that cannot be read whole (both apps), and erase a card's words however it ends.
2. **Labels and messages.** "High" means money, handing over lasting power (paying, pairing, old shared key, approving by phone, loosening), sending to someone new, deleting for good, or prompted by outside text. A lamp or web-page read is not High. No "Unknown action" for things Atlas wrote a title for. Deleting older backups is marked permanent. Settings cards name the setting on the first line. Remove untrue "Undo is available" / "cannot be undone" lines. No swipe-to-approve on lasting-power cards. Adding a rating row must not drop Windows Hello for any action that needs it today (test is_risky before and after for every action).
3. **Restart and Stop.** Only the server clears old cards, once at start (not `jarvis_gate.py --pending`). Stop everything takes away waiting cards and says how many; they are not shown as "timed out". A bare spoken "stop" takes away none. Update `docs/JARVIS-API.md` section 28, the restore-card line in `docs/DECISIONS.md` (by a new `decisions.d/` fragment), `backend/jarvis_rules.py` if a stated rule changes, and the tests that expect the old behaviour (including 2698's `test_safety_journey.py`).

## State of the code (stopped mid-edit, nothing tested as a whole)
Done in part:
- `jarvis-backend/jarvis_gate.py`: whole card, length refusal, run id, "withdrawn" state, erase-on-end trigger. Parses; not tested.
- `tools/repair_live_backend_gaps.py` and `tools/hud-deltas/repair-card-safety.diff`: delivery of the gate part to the owner's PC. Not tested.
- Android (`jarvis-client`): card reading, summary, history and approval files plus unit tests. No Android SDK in the cloud, so never compiled.
- Desktop (`jarvis-desktop`): JS, `stream.rs`, `jarvis_hud.html` and tests. Not run.

Not done (as far as seen):
- `jarvis_card_life.py`, which the gate's comment names (the server-start clearing), does not exist.
- Server side of Stop, `cut` and `undo_note` fields, risk ratings and the 24 rows, rules/docs, changelog and decisions fragments, backend tests.
- Check `backend/` twins and run the checks in CLAUDE.md (base matches repo, regeneration, stale twins, parity, self-code, patch history, docs map).
- A second agent to attack the result, then hand to the PR manager.

## The contract the two halves were built to
- Each row of `GET /api/pending` `pending[]`: `undo_note` (string; shown word for word after Approve; "" or absent = show nothing), `cut` (true only when the card cannot be read whole: no Approve, Deny stays; the server answers 409 `owner_check: "cut"`), `notice.summary` for `change_own_config` = the card's first line, `rating` may carry reasons "power" and "everyday", `detail` up to 80,000 characters.
- `history[]`: state "withdrawn", `ended` ("stopped" | "restarted" | "withdrawn" | ""), `ended_words`.
- `POST /api/approve` on a taken-away card: 409 `owner_check: "gone"` with the true sentence in `error`; apps show `error`.
- `POST /api/stop_all`: `cards_taken` (int).

## Coordination
- Another session builds app lock, tidier screens and tool switches in the same app files (Security.kt, approval screens): check for clashes.
- PRs 2698, 2699 and 2701 were open and approved to merge. Merge 2698 before or with the Stop change.

## Notes left out on purpose
This repository is public, so the review team's full notes, which describe unfixed weaknesses in detail, are not copied here. They are in the project's shared folder (`atlas/safety-team/`); ask the owner or the project chat for anything more.
