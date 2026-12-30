# Handoff: the four data gaps (paused 30 Dec 2026)

Mark asked: pause, and hand current work to Claude Code sessions.

## His picks
On the "which should I fix" card he pressed **All four**:

1. "Find me an app" obeys Lockdown **and asks first**.
2. The phone's free-cloud card shows the whole question and every company that may get it; close the screenshot gap.
3. Lockdown also stops Google Calendar reads, Google Tasks reads and the automatic model downloads.
4. Ask OpenRouter to keep nothing on chat and Live (he was told some free models may then stop working).

Rules he set for this: branch with tests, a second agent attacks the result, auto-merge off, merge nothing,
no use of his PC or phone, no progress pings.

## Where things stand
- **PR 2702** (branch `claude/project-thread-l0r45y`, commit bf0cb7efd): the "What can go out" list and the
  removal of the false "stays on this PC" sentence. Open, unmerged, auto-merge off. CI was still running.
  He has not been asked about merging it; that was to come after these fixes.
- **This branch** = PR 2702's commit plus one WIP commit. **Nothing in the WIP commit has been compiled or
  tested**; the two helpers writing it were stopped mid-way.

| Fix | State in the WIP commit |
|---|---|
| 1 Find me an app | **Not started** (`jarvis_app_finder.py` untouched) |
| 3 Lockdown: Google Calendar and Tasks reads | **Not started** |
| 3 Lockdown: model downloads | Code in `rebuilt/jarvis_memory.py` and `rebuilt/jarvis_voice.py`; no tests; twins not checked |
| 4 OpenRouter keep-nothing (PC) | Code in `jarvis_chatbot_api.py`, `jarvis_live_cloud_tools.py`, `jarvis_agent.py`, `jarvis_hud.py` + repair tool (`tools/hud-deltas/repair-cloud-refusal-words.txt`); no tests |
| 4 OpenRouter keep-nothing (phone) and 2 phone card | Partly edited under `jarvis-client/`; not compiled |

## Left to do
- Finish fixes 1 and 3, review every WIP hunk, add tests that fail without each fix.
- Copy `backend/` changes to the `jarvis-backend/` twins (only `jarvis_hud.py` was edited there on purpose).
- Run `test_base_matches_repo.py`, `test_base_regeneration.py`, `tools/check_stale_twins.py`,
  `tools/check_parity.py`, the touched suites, and the phone unit tests.
- **Update the lines in `jarvis_reach.py`'s "What can go out" list** to match the fixes (and the OpenRouter
  note), then `python3 tools/gen_reach_cases.py`.
- Add changelog and decisions fragments for the fixes.
- A second agent attacks the fixes.
- Delete `docs/handoff/` before this goes into a pull request (or bump the count in `docs/README.md`).

## Watch out for
- PR 2698 (open, approved by him to merge if checks pass) fixes other Lockdown gaps in the same area.
  The list's lines for those switch by themselves once it is installed.
- The safety team's build (whole approval card, risk labels, clearing stale cards) may also touch the phone card.
- Not asked him yet: keeping a record of sent words; "What left this PC" stopping when the answer-style
  plug-in is off; parking and GitHub reads with no card.
- Which outside services are actually switched on for him has not been checked.

Full findings with file and line: `docs/handoff/data-gaps-notes.md`.
