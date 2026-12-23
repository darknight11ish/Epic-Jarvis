# Can Atlas debug itself? A review (2026-12-23)

The question: can Atlas look at its own logs, notice crashes, suggest fixes, and
help fix a problem you found by chatting, ending in a pull request (a proposed
change on GitHub that you accept or refuse)?

**Short answer: the "fix it" half is mostly built. The "see what went wrong"
half is mostly missing.** Atlas cannot read its own logs in chat, and the piece
that diagnoses problems does not look at log files at all.

Checked by reading the code on `main` (at `0b297775`), plus one small run of the
diagnosis search. **Not tried on your PC, on a phone, or with a real model.**

## 1. What works today

| Ability | What it does | The limit |
|---|---|---|
| Hang and crash notes (desktop) | Keeps the newest 10 crashes and hangs, with secrets blanked out. Settings shows them, and the newest backend log lines. | A backend note says only that it "exited" or "stopped answering", not why. |
| "Why did you crash?" in chat | Reads those notes back. | A short list of fixed sentences. "Look at your logs", "fix this bug", "debug yourself" and "why did that fail" match none of them. |
| Watchdog | Restarts a crashed or stuck backend, at most 3 times in 10 minutes. | Restarts only. |
| Phone crash screen | Shows the last crash or freeze, with a Copy button. | Stays on the phone. Atlas on the PC never sees it. |
| "Do homework on that" | For a sentence Atlas misunderstood: replays how it was routed, finds the code, drafts a fix and a test. | Only for misunderstood sentences, not crashes. The diagnosis needs the Coder preset. |
| Code diagnosis (`jarvis_self_improve.py`) | Answers a question about its own code, quoting real lines, or says it cannot. Refuses to draft changes to approval rules, checks and existing tests. | See gap 2. |
| GitHub tools | Read pull requests and failing checks; fix a failing pull request; open a new one; open an issue; merge. Each write has its own approval card. | Switched off on a fresh install and need a GitHub key (Settings, "Offer GitHub tools to the AI model"). |

## 2. The gaps, most important first

1. **Atlas cannot read its own logs.** No model tool reads `backend.log`,
   `jarvis-desktop.log` or the crash notes.
2. **Diagnosis never looks at a log.** The file types it reads
   (`READ_SUFFIXES`, `backend/jarvis_self_improve.py:164`) do not include
   `.log`, and the logs live in the app's own log folder, which it does not
   search.
3. **Diagnosis is weak on crashes.** It picks code by matching words. In my run
   on this repository, "why did the backend crash with sqlite database is
   locked" returned mostly test files and unrelated lines. An error's own list
   of file names and line numbers (a "traceback") would point straight at the
   code, and nothing uses it.
4. **Some failures are recorded nowhere.** I found no handler that catches
   errors in the desktop app's screens (JavaScript). The phone records freezes
   and ordinary crashes, but not crashes inside native code (the voice models):
   `CrashLog.kt:55` asks Android only about freezes.
5. **Nothing gathers problems in one place** or tells you "this broke, want me
   to look?".
6. **The fix flow runs new code outside the safety box.** Before a push, the
   "check" step runs the repository's tests, including any the model just
   wrote, directly on your PC with your Windows permissions
   (`jarvis_github.py:4262`). `jarvis_code_box.py` says test runs like this must
   go through the locked box. It only happens after you approve a card.
7. **The repository is public.** Anything from a log that goes into a pull
   request or issue can be read by anyone. The secret scrubber is a list of
   patterns, not a guarantee.

## 3. Work already open that touches this

- #2375: quieter logs, fuller crash notes, "what went wrong today?". It does not
  give Atlas the logs. It also records that four backend exits on 2026-12-22
  have not been investigated, which is a ready-made first test.
- #2373: Windows restarts the desktop app after a crash or hang.
- #2389: built-in rules Atlas can explain (a new self-debug rule belongs there).

## 4. GitHub projects

Licence and activity figures are from GitHub's search on 2026-12-23. I did not
read their code.

| Project | Licence | Verdict |
|---|---|---|
| [mini-swe-agent](https://github.com/SWE-agent/mini-swe-agent) | MIT | Borrow the idea (a short loop: look, change, test). Do not install: it runs any command it likes, which skips approval cards. |
| [OpenHands](https://github.com/OpenHands/OpenHands), [aider](https://github.com/Aider-AI/aider) | MIT, Apache-2.0 | Too big, and Atlas already has its own edit, check and pull request steps. |
| [py-spy](https://github.com/benfred/py-spy) | MIT | Worth adding later: shows what a frozen backend was doing. |
| [Bugsink](https://github.com/bugsink/bugsink), [Sentry SDK](https://github.com/getsentry/sentry-python) | unclear, MIT | An extra error server to run. Not worth it for one PC. |
| [ACRA](https://github.com/ACRA/acra) | Apache-2.0 | Android crash reports. The phone already has its own. |
| [Drain3](https://github.com/logpai/Drain3) | unclear | Groups repeated log lines. A few lines of our own would do. |
| [healing-agent](https://github.com/matebenyovszky/healing-agent) | MIT | No: changes code while the program runs. |
| [OpenClaw](https://github.com/openclaw/openclaw/issues/203784) (a proposal) | n/a | Good rule to copy: looking is free, changing needs your yes, the helper cannot raise its own permissions. |

Python's built-in `faulthandler` and `sys.excepthook` cover crash capture, so
the first two steps below need no new library.

**The local model is the weak point.** I found no evidence that an 8B model can
fix real bugs, and only one small, informal test of a 26B model
([write-up](https://ai-muninn.com/en/blog/swe-bench-local-models-framework-matters)).
Expect Atlas to be good at collecting and explaining, fair at small fixes, and
poor at hard ones.

## 5. Proposed plan

Each step is useful on its own. Everything starts off, and turning it on raises
one approval card.

1. **One problem record.** Every crash, hang, unhandled error and failed action
   becomes one scrubbed entry: when, what, version, traceback, last log lines.
   Repeats are counted, not listed again. Includes desktop screen errors and
   phone native crashes, with the phone's reports sent to your own PC.
2. **Chat can read it.** "Look at your logs" or "what broke?" answers from the
   record, on the local model only, sending nothing out. After a crash Atlas
   offers once: "Want me to look?"
3. **Diagnosis from the traceback.** Read the exact files and lines the error
   names, then explain in plain words, or say it cannot tell.
4. **Chat to a fix.** "Fix that" drafts the change and a new test, runs the
   checks inside the locked box, then shows the card to open the pull request.
   You merge. Checks that need Windows cannot run in the box and are reported
   as not run.
5. **When the local model is stuck**, Atlas opens a GitHub issue with the
   report (after showing you every line of it), and a stronger coding helper
   such as Claude Code picks it up.

Not proposed: fixing anything without a card, merging by itself, or changing
approval rules or existing tests.

## 6. Built since this review (same day)

The owner chose "See and fix". First slice, in `backend/jarvis_problems.py`:
"look at your logs" / "what broke?" lists printed errors and crash notes, and
"explain problem 1" shows the code an error names, with the two sentences that
start a pull request or a GitHub issue. This closes gap 1 and part of gaps 3
and 5. Reading needs no approval card (asking is the permission; nothing leaves
the PC), which is looser than the "everything starts off" line in section 5.

Not built yet: the locked box for the fix's tests (gap 6; the box's image is for
Android builds and has to be rebuilt on the PC with Python in it), errors from
the desktop app's screens, and phone crashes. Not tried on a real PC.

## Sources

The project pages in section 4, and these searches' closest matches, which are
small demos and are not worth copying:
[SELF-HEALING-ASSISTANT](https://github.com/GautamMI/SELF-HEALING-ASSISTANT),
[Self-Healing-CI-CD-Triage-Agent](https://github.com/Anish-KC/Self-Healing-CI-CD-Triage-Agent),
[Self-Healing-SRE-Agent](https://github.com/jalpatel11/Self-Healing-SRE-Agent).
