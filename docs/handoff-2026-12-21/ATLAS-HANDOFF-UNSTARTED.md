# Atlas: work not started yet (for another Claude account)

Written 2026-12-21, about 3 pm Pacific. **These items are yours now.** The first
account has removed them from its queue and will not work on them.

## Start here

- Repository: `darknight11ish/Epic-Jarvis` (public). The product is called **Atlas**.
- Read `CLAUDE.md` first. It holds the rules that are not negotiable.
- Background: `docs/handoff-2026-12-21/HANDOFF.md` on branch `claude/handoff-2026-12-21`.
  That file is older than this one; where they differ, this one wins.
- On the owner's PC, `ATLAS-PROGRESS.md` (repo root, not committed) is the running record.

## Working alongside the first account

- Both accounts may be working at once. Use your own branch and, on the owner's
  PC, your own git worktree. Never switch branches in the main folder.
- Start with items 2 to 11: they need only the code. Items 1, 12 and 14 need the
  owner's PC or phone; 14 and 15 must wait for the pull requests they name.

## Rules from the owner

- Give choices as short multiple choice, recommended first. Plain words.
- Phone and desktop get the same features. New screens support the liquid glass look.
- No "Jarvis" as the assistant's name anywhere a person reads.
- Message the owner before updating the desktop app. Phone updates need no message.
- Do not disturb a running model benchmark (one GPU job at a time).
- Show mock-ups before building new screens.
- Auto-merge is allowed for approved work. Ask first for anything that installs
  software on the PC or sends data out.
- A few percent of a model in system memory is fine if speed holds.
- Never put private chat content or personal details in the public repo.

## Do NOT touch (the first account is working on these)

All open pull requests, and: preset lineup (with the Coding and Medical swaps),
model testing and benchmarks, coding tools and cloud escalation, self-knowledge
catalogue and quiz, confidence rating, self-review and "Test with me", question
cards, "What left this PC" screen, field test of both apps, Motion setting and
animations, tutorials, AI-news updates, Ideas page and own-screen mock-ups, web
archive lookup, read-aloud of your own messages, mic queue, chat fixes,
conversation review, safety hardening, model removal, downloads and the Ollama
updater, the daily field-test checklist for the owner.

## Your work

**Before building any item, search the code.** A quick name search on 2026-12-21
is noted on each; a miss does not prove the feature is absent.

| # | Item | What the owner wants | Code check |
|---|---|---|---|
| 1 | Pictures test | Compare the 9B and 12B models on the same made-up screenshots and pictures, then decide with the owner whether to merge that preset. Coordinate: the first account is building per-preset tests in Atlas, and only one GPU job may run. | Not run |
| 2 | Phone and desktop made consistent | One "Today" list, Help in one place, short approval cards on desktop, an approval count in the desktop bar. | Only partial word matches |
| 3 | Screens on request | Ask Atlas for a screen: first from ready-made blocks, later real code through a pull request. | Nothing found |
| 4 | Interactive answers beyond question cards | The owner wants Claude-like interactive panels in chat ("All of it"). Question cards are taken; anything else (small forms, pickers, tables you can act on) is yours. A tap never approves an action. | Not checked |
| 5 | Calendar suggestions | Atlas suggests calendar entries; the owner confirms. | Nothing found (clash warnings exist) |
| 6 | Task offers | Atlas offers to take on tasks it notices. | Nothing found |
| 7 | Failures list | A place listing what Atlas failed at. | Nothing found |
| 8 | Narrower tool calls | Give the model fewer tools per question so it picks better. | Nothing found by name |
| 9 | Voice typing (like Gboard's Rambler) | Speak, and get tidied-up text. | Some exists (`jarvis_polish`, `jarvis_speech`): check first |
| 10 | Save a chat to Obsidian, plus proactive preferences | Save a conversation as a note; fix command-matching bugs; Atlas learns preferences. | Note saving exists in parts: check first |
| 11 | Lesson feature | Lessons including "Kid Atlas"; sometimes the owner chooses the cloud. | Much exists (`jarvis_cloud_lessons`): check what is missing |
| 12 | Preset changes on Android | Switching presets from the phone was reported failing. | Re-test after the preset lineup merges |
| 13 | Photo work | Wanted later, low priority. | Not checked |
| 14 | Update the desktop app and compare coding benchmarks | After pull request #2268 merges: message the owner, update, have Atlas run its own coding test, and compare with the result below. | Waiting on #2268 |
| 15 | Repository rename to The-Atlas-Project | Very last, after pull request #2248 merges. | Not done |

## Numbers needed for item 14

24 coding tasks, code actually run, one try each: gemma4:26b-a4b-it-qat at 32k
passed 15, Qwen4-35B abliterated mix-31g at 32k passed 14, qwen3-coder 30B (Q3)
at 48k passed 8. Speed after a rest: about 40, 17 and 60 tokens a second.
Scripts and results are on the owner's PC in `.dsh-scratch/bench-2026-12-20/`.

---

# Part 2: work in progress (only if the first account is disconnected)

Added 2026-12-21, about 4 pm Pacific. **If the first account has been
disconnected, ignore "Do NOT touch" above: this work is yours too.** If it is
still running, leave this part alone. Check for new commits on a branch before
working on it.

## Running work

| Work | Branch / PR | State and what is left |
|---|---|---|
| Preset lineup | `claude/preset-lineup`, #2283 | Fast removed, two presets merged, Medical to medgemma2:26b at 32k: pushed. **Still to do: Coding preset to gemma4:26b-a4b-it-qat at 32k** (see item 14 numbers), and report what still uses the coder model and lane 11450. |
| Model testing | `claude/test-this-model-9899b9`, #2275, #2268, #2284 | Still wanted: works out a model's job and says why; a separate test per preset (coding runs code, medical, pictures, uncensored also checks needless refusals, general, tasks/documents); speed after rest, after long read, in long chat; says what it cannot judge and asks before recommending. #2284 had no auto-merge. |
| Coding tools | `claude/coding-tools-6baf89`, #2280 | Cloud escalation only for large expertise gaps, adjustable, grunt work local; states limits before and after a task. |
| Self-knowledge | `claude/self-catalogue-d597a7`, #2279 | One failing check. |
| Confidence rating | #2289, #2290 | Show only when unsure, when it matters, or when asked; a word plus reason; learns from the owner; optional cloud second opinion, never automatic. |
| Self-review + "Test with me" | #2287, branch `claude/self-review-modes` | Build order: step runner, modes, gap review, chat review, memory gates, then test-with-me. |
| Question cards + privacy screen | #2286, #2292 | Seamless like Claude's cards; a tap never approves. |
| Animations, tutorials, news, Ideas | #2281, #2285, branch `claude/ai-news` | Ideas and own screens: mock-ups first, then ask. |
| Field test of both apps | branch `claude/suspicious-haibt-470364` | Desktop 0.2.944 crashed at 14:13 (0xc0000409, offset 0x8450c4); restarted with the owner's OK. Write-up not finished. |
| Read own messages aloud | #2288 | Was conflicting. |
| Web archive | #2282 | Failing `build`; no auto-merge. |
| Chat fixes, review, safety | #2276, #2277, #2278 | #2276 had failing shards. |
| Mic queue | #2272 | Was conflicting. |
| Models: disk, downloads, Ollama update | #2266, #2264, #2265 | #2265 is held until the owner is at the PC. |

Snapshots of unfinished files: branches `wip/2026-12-21b/*` (and the earlier
`wip/2026-12-21/*`).

## Pull request queue

About 66 open, 41 conflicting. Older work lands through combined pull requests:
#2291 (holds #2269 #2102 #2124 #2169 #2176 #2201 #2229), #2250, #2253, #2259,
and branch `claude/bundle-2`.

- All 7 required checks gate a merge; `audit` is informational.
- **Held, do not merge:** #2205 and #2167.
- **Live cloud stack** (#2208, #2218, #2219, #2220, #2221, #2226): merge only
  after checking in code that cloud is off by default and nothing leaves without
  a card. Remove the stray `--check/` folder of image files first.
- #2248 (rename) goes last. #2070 needs finishing on its own.
- Close after their content lands: #2096; #2098, #2107 and #2234 once #2250
  merges (the owner agreed). Ask before closing anything else.
- #2263 is from an outside contributor: read it, then ask the owner.

## PC state

Desktop backend 0.2.944, phone app 0.2.7263. No private test model server is
running. The owner has a first 5-step testing checklist: answer buttons, choice
count by chat, "what faces do you have?", Read aloud, a 2-minute reminder.

## Update 2026-12-21, evening: merging is yours

The owner decided the second account does **all merging**. The first account has
stopped its merge helper and will not merge, rebase or bundle. New features stay
frozen until the backlog is down.

- Stacked order: #2287 -> #2294 -> #2298 -> #2299 -> #2307; #2289 before #2290.
- #2281 also carries the tutorials commit in #2285 (keep main's version).
- #2301 is the owner's Coding preset switch (follow-up to #2283).
- #2280 may fail test_claims. #2284's base (#2275) has merged: retarget to main.
- #2291 is the first account's bundle (#2269 #2102 #2124 #2169 #2176 #2201 #2229);
  check for overlap with your #2302.
