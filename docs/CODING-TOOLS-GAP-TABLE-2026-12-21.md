# What Atlas's pull-request and coding path can do, against a coding agent (2026-12-21)

Checked against the code in `backend/jarvis_github.py` (the `github_fix_and_push` and
`github_open_pr` stages), `backend/jarvis_pr_worker.py` and `tools/bench_coding`.
"Closed" means closed in the pull request that carries this page; nothing here has
been driven on the owner's PC with a real model yet.

| A coding agent needs to | Atlas before | Now | Still missing, and why |
| --- | --- | --- | --- |
| Find code | Nothing. It had to guess a path. | `stage "search"`: plain text search inside the scratch copy, no card, 60 hits, skips credential files and links. | Not a code-aware search (no "who calls this"). `jarvis_repomap.py` ranks symbols but is not wired into the fix flow. |
| Read part of a file | Whole file only, cut at 40,000 characters, and refused above 1 MB. | `start_line` / `end_line`, numbered lines, 400 lines a call, the answer names the next range. A long file with no range now comes back as its first 400 lines, not a cut-off wall. | - |
| Edit a big file | Refused above 1 MB and above 200,000 characters. `jarvis_agent.py` is 1.4 MB, `jarvis_quick.py` 2.7 MB, so Atlas could not touch the files it most often needs to. | `edit` works up to 5 MB. A card still shows only the change (capped as before). `write` of a whole file is still 200,000 characters. | A change bigger than one card shows is still refused: split it. |
| Edit with a check that it fits | `edit` with exact `old_text`, must match once. | Same. | - |
| Run tests | The check stage picks the suites for the changed files, on its own card. | `tests` names up to four extra `backend/test_*.py` files, added to the list (never instead of it). | No single-test-function run (the suites are scripts). No Rust, frontend or phone build: see the last row. |
| Read failing CI output | The worker and `prepare` read each failing job's log, cut to a bounded excerpt. | Same. | No way to ask for more of a log, or search one. A failure past the excerpt is invisible to the model. |
| Resolve a conflict | `stage "conflict"`, then write or edit each file. | Same (the large-file fix helps here too). | Only the files git lists as conflicted may be changed. |
| Commit, push, open a PR | Carded commits, a push that refuses until checks passed for that commit, never main, never a force-push. | Same. | - |
| Context size | One 10-minute try, 24 tool rounds. The local coder's window is 48k (measured 11 tokens a second on long chats, 63-85 on short). | Same. Reading by line range keeps big files out of the window. | A change of more than about 8 files or 800 lines will not fit one try. |
| Know its limits | None. The worker row said "tried a fix". | Before a fix, a stated expectation (`likely` / `unsure` / `unlikely`), the reasons, and this PC's own record of past tries. After a check, "what this proves, what it did not run, confidence". | See below. |

## How the limits are worked out

Plain arithmetic (`backend/jarvis_task_limits.py`), never the model's own opinion:

- **Before.** From the pull request's size (files, lines), the failing check names, and the record of
  earlier tries (`task-records.jsonl`: check names, size, how it ended, whether GitHub's checks then
  passed; no code, titles or file names). Fewer than three past tries of the same kind: the sentence
  says it is a guess. The thresholds (8 files, 800 lines, more than 2 failing checks) are rules of
  thumb, not measurements, and the sentence is worded that way.
- **After.** From the check table the copy actually produced. Local passes are at best "medium
  confidence" and the sentence says not to call it fixed until GitHub's checks pass. A failure or
  nothing run is "none". A pushed fix says "Not verified yet" until the next look sees GitHub's result,
  which is then added to the record.
- **Cloud.** Suggested only when the expectation is `unlikely` (a large gap), as "ask me for a cloud
  review", which raises its own card first. Searching, reading, editing and testing stay local.

## What still cannot be done on this hardware

- Build or run Rust, the desktop front end, the Windows suites or the phone app in the fix copy: those
  six required checks (`rust`, `frontend`, `backend-windows`, `credential-manager`, `powershell-5`,
  `phone-unit-tests`) can only be verified by GitHub. Atlas says so for any fix that touches them.
- Hold a large change in its head: 48k tokens of window, and about 6,600 output tokens in a 10-minute
  try at 11 tokens a second. Big multi-file work is a cloud-review question.
- Judge a design. It can make a failing check pass; whether the change is the right one stays with a
  person.

## One-sided on purpose

The phone does not get these stages: the fix flow runs on the PC against scratch copies, and the phone
only sees the worker's rows and approval cards (their wording now carries the expectation).

## Not done in this pull request

The owner's wish that cloud escalation be adjustable in Settings and by chat (off / ask each time with
a card saying what would be sent) is a settings change in both apps, and is its own piece of work.
