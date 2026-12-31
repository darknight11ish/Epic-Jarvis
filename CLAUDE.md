# Working with the owner of this repo

One reconciled copy for desktop and Android - read the one on `main`. This file
holds the rules. The history, evidence and long reasoning behind them is in
`docs/CLAUDE-MD-BACKGROUND.md`; if the two differ, this file wins.

## Whenever a choice is needed, give multiple choice

The owner has said it again and again ("Give me multiple choice", 2026-09-29
and before): when a decision is theirs, offer it as a multiple-choice
question, not an open one and not a wall of text. Lead with the recommended
option. The rules below say how to keep it short.

**Make the choices clickable** (the owner, 2026-12-24): ask with the
question tool that shows buttons (`AskUserQuestion`), not a numbered list
typed into the reply. Use a typed list only where no such tool exists.

## Keep multiple-choice questions SHORT

This is the rule that gets broken most. A question with long options is a
document with radio buttons.

- **One or two questions at a time.** Three is a lot. Four is too many.
- **Two or three options each.** Not four.
- **One or two sentences per option.** Not a paragraph.
- **No jargon in the question itself.** If the question cannot be asked in
  plain words, explain the thing first in a sentence, then ask.
- Lead with the recommendation and say it is the recommendation.
- Put the long reasoning in the reply *around* the question, or in a document.
  Not inside the options.

## Explain things simply

The owner is a **beginner developer**. Write for someone who is smart and is
learning, not for someone who already knows the jargon.

- Say what a thing *is* before using its name. "R8 (the tool that shrinks the
  app)" beats "R8" on first mention.
- Prefer short sentences and plain words. "The app was slow because it was
  built in debug mode" beats "the debuggable variant disables ART AOT
  compilation".
- When something technical is unavoidable, explain it in one line and move on.
- **Say what to actually do**, concretely: which button, which file, which
  command, in order. Do not leave the next step implied.
- Do not assume knowledge of Gradle, Android build variants, CI, git internals,
  Rust, or Kotlin idioms.
- Lead with the answer. Put the reasoning after it, for anyone who wants it.

This is about clarity, not simplification of substance. Do not hide problems,
soften bad news, or skip caveats - explain them in plain words instead. If
something is broken, uncertain, or was my mistake, say so directly and early.

## What this project is

A local-first personal assistant. A Python backend on the owner's Windows 11
desktop, an 8B model in Ollama on the same machine, a Tauri 2 desktop shell
around it, and an Android companion reachable over Tailscale or NordVPN
Meshnet (both private device-to-device networks, never a public tunnel).

Hardware: three graphics cards, installed and measured (RTX 2060 12 GB at index
0, two RTX 2080 SUPER 8 GB; all compute 7.5). Numbers and the live reading:
`docs/MODEL-TOPOLOGY.md`. Plan with the cards in mind, but **do not switch a feature on until *that feature* is
measured**, and every feature that uses an extra card keeps its own switch, off
until the owner turns it on.

- `jarvis-desktop/` - the Tauri desktop app. Rust in `src-tauri/`, the windows
  in `src/`.
- `backend/` - patches against the Python backend, which lives outside this
  repo (`docs/ARCHITECTURE.md` §9 says where), plus tests that prove each
  patch works.
- `jarvis-client/` - the Android app (Jetpack Compose) that actually talks to
  the backend, over the real API (`docs/`'s `JARVIS-API.md`).
- `jarvis-android/` - an older Android app, kept for reference. It speaks an
  old WebSocket protocol the backend does not serve, so it cannot talk to
  Jarvis. Its duplex audio streaming was deliberately **not** ported (the
  voice-print gate needs a complete recorded clip). Read its README before
  copying anything else from it.

## One preset's model at a time

Only one preset's model may be loaded at a time: applying a different preset
ends the previous one first, and nothing is left resident "just in case". So
any preset may use all three cards where its model warrants it. The dated
sections of `docs/MODEL-TOPOLOGY.md` still describe the older
one-model-per-card layout; this rule replaces it.

## The product is Atlas, and the wake phrase follows

Everything in this product is **Atlas**: the app, the visible assistant name,
and the spoken wake phrase **"Hey Atlas"**. "Jarvis" must not appear as the
assistant's name anywhere a person reads or hears it. The old name survives only
in identifiers - file, module and repository names - and **nobody renames a
`jarvis_*.py` module chasing this rule**. A new display name is a wording
change; a renamed module is a refactor.

- **The copy says "Hey Atlas" and must not drift back**, and must not say the
  model is "in training" or "being trained". Guards:
  `jarvis-desktop/tests/wake-copy.mjs` and `WakePhraseCopyTest`.
- The model ships in both places (`backend/wakeword/hey_atlas.onnx` and the
  APK's copy), and `[voice] wake_phrase` is `"hey_atlas"` in the shipped
  `jarvis-framework.toml`. It is the only wake phrase (the owner, 2026-12-20:
  the old name must not still work): a PC whose file still says `hey_jarvis`
  is read as `hey_atlas`.
- **Desktop copy follows the PC**: Settings -> Voice reads the phrase from
  `/api/voice/status` (`wake.title`, else `wake.phrase`), with ONE
  `DEFAULT_WAKE_PHRASE` only before the first answer. Product labels and the
  phone's plates (`OrtWakeModels.WAKE_PHRASE`, beside `WAKE_FILE`) say Atlas.
  **The PC must agree with the phone**: it refuses a phone clip that does not
  start with its own configured phrase.
- **Do not claim the 0.1 false-accepts-per-hour bar is met** - it is unmeasured,
  and no phone microphone has been driven.

## The five rules that are not negotiable

1. Anything touching email, files, credentials or stored memory stays on the
   local model. The app sends none of it anywhere. **One exception (the owner's
   ruling of 2026-12-22):** the result of an email or file tool in Atlas Live
   may go to a cloud model only after a card that shows that text, every time,
   and only when the owner has turned that on (off by default). There is no
   standing or approve-once approval for it; those apply only to the question's
   words and to voice. Credentials and stored memory are not part of it.
2. The app never opens a public tunnel. No ngrok, no Cloudflare Tunnel, no
   Tailscale Funnel, no "share my Jarvis".
3. API keys are allowed in the app - the owner reversed the old blanket ban
   on 2026-09-17, to unblock things like a GitHub API integration. Any key
   still gets the same care the pairing token already gets: never logged,
   sent only to the one service it authenticates against, and kept out of
   anything the app writes to disk in plain text.
4. The app never acts without the owner's yes. A yes may cover a window the
   owner opened - one named job, or trusted mode for one hour - and a window
   always expires, dies when Jarvis restarts, and lists every action it took.
   Acting is blocked when the event stream is stale.
5. Non-commercial build. Sideloaded via adb, never listed on Play.
   The owner said on 2026-09-28 that EpicJarvis **will never be
   commercialized**. So a non-commercial licence (CC BY-NC, CC BY-NC-SA) is
   no reason to avoid or replace a part - don't raise "it blocks selling
   Jarvis" as a concern. Everything else those licences ask still applies:
   credit in THIRD-PARTY-NOTICES.txt, share-alike, no redistribution
   against their terms.

Also standing (the phone's model catalogue, memory graph and deep config
editing were on this list until 2026-12-23, see below). A client must not do speech-to-text. (One narrow
exception, the owner's choice of 2026-12-14: while the PC cannot be reached, the
phone's talk button on an unlocked phone may turn speech into words ON THE PHONE
for the phone's own tools and model, sending nothing - `offline/speech`,
`decisions.d/2026-12-14-phone-speech-while-pc-off.md`. With the PC up the PC
still writes every word. The owner's choice of 2026-12-26 widens it to a phone
set up as "Just this phone", with no PC at all, on the same terms: talk button
only, unlocked phone only, nothing sent - `offline/PhoneOnly.kt`,
`decisions.d/2026-12-26-just-this-phone.md`.) Never build a
control that clears a rush latch or approves in bulk. Send
`X-Jarvis-Client: hud` on every request. Never log the token.

Amended by the owner on 2026-09-18: **switching the local model from the
phone is allowed** - between models the desktop already has, via
`/api/models/switch`, which raises an approval card like any other change.

Amended by the owner on 2026-09-20: **installing a model from the phone is
allowed too**, the same shape as switching - a typed model reference posted
to `/api/models/install`, tier `ask` on the server, raising an approval
card like any other change; nothing downloads until that card is approved.
What is still off the phone is *browsing*: there is no catalogue to scroll
or search, no list of what could be installed, only of what already is.
The owner types the name by hand, the same as at a terminal
(`ollama pull <ref>`) - see `BrainScreen.kt`'s `ModelsPlate` and
`JarvisRuntime.installModel`.

Amended by the owner on 2026-09-24: **Jarvis learns automatically by
default.** Facts about the owner and their projects, learned from the
owner's own words only (never from web pages, emails, documents, notes or
tool output), are saved without a per-fact yes, and every one is listed in
both apps with a Forget (it asks "are you sure?" first - the owner chose
to keep that question, 2026-09-24, because forgetting cannot be undone).
Sensitive topics (health, money, passwords
and account details, private details about other people) still wait for
the owner's yes, unless the owner turns on "Also remember sensitive topics
automatically", which is off by default. Turning either setting on raises
an approval card; turning it off is immediate. **Chat history, including
voice transcripts, is kept on the PC by default**, encrypted, with a switch
to turn it off. Background learning stays on by default.

Amended by the owner on 2026-12-22: **scheduled modes run under one standing
approval.** One card lists every step; the steps it marks then run unattended.
Internet steps still ask each time. This is the only such case; ask before
loosening it (`docs/SCHEDULED-MODES.md`).

Amended by the owner on 2026-12-27: **a scheduled task that needs a yes,
fingerprint or Windows Hello gets it when it is set up, and pauses if anything
differs.** One card says exactly what will happen and what is pinned; at its
time it runs with no new card only if nothing has changed (or only in ways the
owner allowed), otherwise it waits and asks. The owner can set what may differ
per task; loosening takes a card. A repeating approval lasts 30 days. This
replaces "Internet steps still ask each time" above. Money, sending, deleting and
security changes are not on the list of things that can be approved ahead
(`backend/jarvis_preapproval.py`); ask before widening it.

Amended by the owner on 2026-10-26: **the phone may show a READ-ONLY Galaxy
picture** of stored memory - the names it holds and the links a shared saved
fact already makes between them, drawn with the desktop's deterministic
zen-ring layout, at most 48 names, from the same `/api/memory/entities` read
the phone's list already makes. A tap opens that name's existing facts view.
This reverses only the "no picture/canvas on the phone" part of the rule
above: nothing on the picture can create, edit, delete, merge or drag a
name, it adds no route, and `/api/graph` stays off the phone. The desktop
keeps the interactive map.

Amended by the owner on 2026-12-23: **the phone may browse the model list, edit
the memory map and edit deep settings**, with the same approval cards as the PC.
This replaces the phone limits above: "do not build" those three, "browsing is
still off the phone", and the read-only Galaxy picture. Still off: approving in
bulk, clearing a rush latch, public tunnels and speech-to-text in a client
(with the one offline exception above).

Amended by the owner on 2026-12-26: **GitHub has three shortcuts, each off
until he turns it on with one card.** (1) One card may cover one whole GitHub
job: a named job like any other, for one repository and pull request or new
branch, at most an hour, never a merge. (2) Re-running a test and opening a
draft pull request may run with no card. (3) A project he names may merge his
own pull requests by itself once every check passes. The last two stay on
until he turns them off, and merging by itself also works with no app open,
like the pull request worker. This is for GitHub only; ask before loosening it
further.

Atlas answers "what are your rules?" from `backend/jarvis_rules.py`, never from
the model's memory. A change to a rule changes that file too
(`decisions.d/README.md`; `backend/test_rules.py` enforces it).

## The dated decision log lives in `docs/DECISIONS.md`

`docs/DECISIONS.md` is **the record**: what was decided, when, in the owner's
words, and what it replaced. It is not the rulebook; the rules are here.

**Earlier decisions still bind.** Before building or changing anything, search
`docs/DECISIONS.md` for it (and `decisions.d/`, which is part of the same
record). Some of it is a promise to someone outside this project - the sea
otter's voice is not a matter of taste, and the record says why. **Not finding a
rule here does not mean there is no decision.** A NEW decision is written as one
file under `decisions.d/`, never as an edit to `docs/DECISIONS.md` (last section
below, and `decisions.d/README.md`).

## One session combines and merges

**The owner's rule, 2026-12-27.** Other sessions may open pull requests; only
one session at a time combines them into batches and merges. Before starting
work, look at the open pull requests and unmerged branches, so nothing is built
twice. Keep batches small (about five), and say what was checked and what was
not.

## Every new feature gets its own audit, without being asked

Standing instruction from the owner, 2026-09-24. Whenever features are added
to Jarvis, run a follow-up audit scoped to the new feature set as part of
the same piece of work. Do not wait to be asked. It covers three things:

1. **Bugs.** A bug audit of the new code. Findings are verified against the
   source before they are reported, as everywhere else in this file.
2. **Both apps.** Was the feature added to the desktop program AND the
   Android app, wherever it makes sense? If one side is deliberately left
   out, the reason must be written down in `docs/ARCHITECTURE.md` §8
   ("One-sided on purpose"). `tools/check_parity.py` must be clean.
3. **Fit with what is already there.** Does it tie in with the existing
   features? That means:
   - the same permission model and approval cards;
   - the same settings patterns and the same wording;
   - no clash with an existing feature, and no duplicate of one;
   - `docs/JARVIS-API.md` and the other docs updated.

"Features" means abilities the owner can see or use, not bug fixes or doc
edits. When several features land together, one audit covers the batch.
Report the result in plain words. Fix what it finds, or ask when the fix is
the owner's call.

## Every new tool gets a first-use row

**The owner's rule, 2026-12-19.** Every tool in `jarvis_agent.TOOLS` - one you
add, or one Atlas writes for itself - gets a row in
`backend/jarvis_first_use.py`'s `TOOL_FIRST_USE` in the same pull request.
An important tool (privacy, the home, money, memory) is `"ask"` and names a
single-choice question that already exists in `jarvis_setup.QUESTIONS`
(add the question there first if none fits); Atlas asks it once, the first time
the tool runs. Every other tool keeps its safe default (`read`, `act`, `own`,
`settings`), and repeated corrections become habit offers.
`backend/test_first_use.py` fails on a tool with no row.

## Every new integration is tracked for updates

The owner's ask, 2026-12-20. A new GitHub project (credited in
`THIRD-PARTY-NOTICES.txt`), desktop library or phone library gets a line in
`backend/jarvis_tool_updates.py` in the same pull request; where a real version
check is possible, add it there too (`GITHUB_TOOLS` for a pinned release).
`backend/test_tool_updates_tracked.py` fails without the line.

## Help the owner grow, not lean

The owner's pick, 2026-12-27: **Atlas takes chores off you, not your choices.**
It offers and the owner decides, teaches when asked, stays honest, never guilts
or acts like a person who needs them, and its offers can be switched off. He
does not want a user getting dumbed down or overly reliant on Atlas, so weigh
that in every feature (`docs/ARCHITECTURE.md` §12).

## Tell the owner when something is wrong

Standing instruction from them: "Tell me plainly when something in the brief is
wrong, out of date, or won't work on the platform - I'd much rather hear that
than have you route around it quietly."

## Do not claim more than the evidence supports

This has caused real damage in this project more than once.

- Verify against the actual file before stating anything about it. Especially
  before stating it to the other session.
- Quote the evidence. Let the side that owns the code do the diagnosing.
- "I checked X and it says Y" beats "Y". "I have not checked" beats a guess
  delivered confidently.
- **Say which tree you asked.** This repository is worked in parallel `git
  worktree` checkouts (a second copy of the code, on another branch), so a plain
  search answers "what does MY checkout say". `git grep -n 'X' -- path` is this
  checkout; `git show origin/main:path` is main. A claim about `main` needs
  `origin/main`. Two confirmations with the same wrong instrument are not two.
- **On the owner's PC, a green backend run from a checkout is not a green CI
  run.** `JARVIS_BACKEND` is set at user level to the live backend folder, so the
  suites test the installed copy. Clear it first (`$env:JARVIS_BACKEND=$null`);
  CI never sets it. A *"Not run"* line (exit 1) is NOT-TESTABLE - neither a pass
  nor a failure.

## How the Android apps get built

**A local Android build DOES exist on the owner's PC.** From `jarvis-client/`:

```powershell
$env:JAVA_HOME="C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot"; $env:ANDROID_HOME="C:\Users\alex\AppData\Local\Android\Sdk"; .\gradlew.bat testDebugUnitTest --offline
```

It compiles the app and runs its unit tests in about two minutes. So compile and
run the unit tests before pushing; do not read Kotlin by eye and spend a CI
round trip. **The APK that is published and installed is still CI's**: only the
exact APK GitHub Actions builds and signs as `client-latest` goes on the phone,
and it is published only when the emulator smoke job passes. Nothing here
verifies a local build of `jarvis-android`, which publishes no release. Check
work carefully before pushing.

**A phone face's AGSL shader must stay under Android's size limit** (flattened
size 100,000, or the app crashes when the face is drawn; PC tools accept an
over-size one without a word). Measure with `python3 tools/shader_size.py` (CI
runs `--check`) before pushing a shader.

## Editing a backend `.patch`: record its old version first

After changing any `backend/*.patch`, run `python3 tools/build_patch_history.py`
before committing. This container's clone is shallow, so run
`git fetch --unshallow origin` first: otherwise the tool refuses and
`test_patch_history.py` skips those checks here but fails in CI.

## Do NOT add a patch to carry new gate rows — send them through the repair tool

A new row in one of `jarvis_gate.py`'s three tables (`_RISK`, `_TOOL_ACTIONS`,
`_NO_RULE_FROM_DENIAL`) goes in the **published base**
(`jarvis-backend/jarvis_gate.py`), inside a `<table>.update({...})` block at the
**end of the file**, and reaches the owner's PC through
`tools/repair_live_backend_gaps.py`. **Base + repair tool**, also for a live
install the patcher refuses.

Write a new patch only after checking the order rules:
`unknown-risk-approvable.patch` stays the **last** patch that writes the file,
`handsfree.patch` immediately before `web-search-grant.patch`, and that one
immediately before `unknown-risk-approvable.patch`. Several other suites police
patch order too (listed in the background doc). A test reading these tables must
fold in the module-level `.update()` calls, or it reports a false "missing".

## Checking the Rust without waiting for CI

`cargo clippy` fails for the Linux target here (no GTK). Check against the
Windows target instead; run `rustup target add x86_64-pc-windows-msvc` first if
`rustup target list --installed` lacks it. **Use the same Rust as CI** (newest
stable): `rustup toolchain install stable --profile minimal -c clippy -c rustfmt
--no-self-update`. Then:

```
cd jarvis-desktop/src-tauri
cargo fmt --check
cargo check  --target x86_64-pc-windows-msvc --all-targets
cargo clippy --target x86_64-pc-windows-msvc --all-targets -- -D warnings
```

A "GNU compiler is not supported for this target" warning is expected. Write
Rust tests even though they cannot run in this container.

### Running the tests — the fourth command

**Clippy never runs a test**, so a test that cannot pass stays invisible until
CI. On the owner's PC run `cargo test --target x86_64-pc-windows-msvc`. Only the
two halves of `lock.rs`'s capture probe open a window (one reads the screen; a
CI runner prints SKIPPED for it unless `JARVIS_REQUIRE_CAPTURE_PIXELS=1`).
`JARVIS_SKIP_WINDOW_TESTS=1` skips both. **A skipped test is never a pass**: the
harness still prints `ok`, so look for the printed `SKIPPED` line.

`CARGO_PROFILE_DEV_DEBUG="0"` avoids an intermittent `cl.exe` `D8050` error on
that PC. Three tests fail there only because `%TEMP%` refuses writes
(`crash_notes::tests::a_successful_write_really_lands_on_disk`,
`crash_notes::tests::record_and_read_round_trip_and_keep_only_the_newest`,
`commands::wiki_tests::only_a_real_jarvis_wiki_folder_is_opened`).

The whole thing as ONE line, run from the repository root; the full output goes
to `rust-check-<date>.log` in the repository root (drop the
`$env:JARVIS_SKIP_WINDOW_TESTS="1";` part to run the probe too):

```powershell
$env:CARGO_PROFILE_DEV_DEBUG="0"; $env:JARVIS_SKIP_WINDOW_TESTS="1"; $log="$PWD\rust-check-$(Get-Date -f yyyy-MM-dd).log"; Push-Location jarvis-desktop\src-tauri; cargo fmt --check; cargo check --target x86_64-pc-windows-msvc --all-targets; cargo clippy --target x86_64-pc-windows-msvc --all-targets -- -D warnings; cargo test --target x86_64-pc-windows-msvc *>&1 | Tee-Object -FilePath $log; Pop-Location; "Full output: $log"
```

## Build caches live in ONE place - never per worktree

- **One shared cache.** Every command, and every subagent prompt, that runs
  `cargo` or Gradle sets one shared location first:
  `$env:CARGO_TARGET_DIR = "D:\jarvis-cache\cargo-target"` and
  `$env:GRADLE_USER_HOME = "D:\jarvis-cache\gradle"`. If `D:` is unavailable,
  use one shared folder under the profile
  (`$env:USERPROFILE\.jarvis-cargo-target`) - never the per-worktree default.
- **A lane cleans up after itself.** A subagent that still creates a
  per-worktree `src-tauri/target` or `jarvis-client/app/build` deletes it before
  it reports completion.
- **Check before a verification wave.** `(Get-PSDrive C).Free / 1GB` below 15:
  purge `.dsh-scratch\*\*\src-tauri\target` and
  `.dsh-scratch\*\*\jarvis-client\app\build` first.
- **The self-code map and the recent-changes module are snapshots of `main`; a
  feature pull request carries neither.** It does not run
  `tools/gen_self_code_map.py` or `tools/gen_recent_changes.py`. It still owes
  its changelog and decisions fragments, and it keeps the tree coherent: every
  tracked file owned by exactly one subsystem (`backend/test_self_code.py`), so
  a PR that adds a module edits the `SUBSYSTEMS` table in
  `tools/gen_self_code_map.py`.
- `.github/workflows/self-code-map.yml` runs both `--check`s after every merge
  and names the command when `main` is behind. Whoever sees it red regenerates on
  a branch off `main` in ONE small pull request with only the generated files, or
  uses the combined chore in the last section. The map generator writes both
  copies (`backend/` and `jarvis-backend/`) and refuses to write on a dirty tree.

## Do not regenerate the size on `docs/README.md` - just bump the count

`docs/README.md` states how many documents are under `docs/` and how big they
are.

- **Do not regenerate the size.** Leave `adding up to about **N MB**` and the
  `# about N bytes` comment exactly as they are.
- **Bump the count by hand when the PR adds a document**; the checker
  (`tools/check_docs_map.py`, run by CI) demands it exactly and allows the size
  10% slack. Never run the generator from a feature PR.
- **The size is refreshed periodically instead:**
  `python -B tools/gen_docs_map.py`, on its own branch off a quiet `main`, in a
  pull request with nothing else in it - or in the combined chore below. A red
  `gen_docs_map.py --check` in a feature PR breaks nothing; CI does not run it.

Two PRs that both rewrite those figures always conflict, and **a conflicted pull
request gets no CI at all**.

## Keep the "What's built and tested" page current

The owner's rule, 2026-12-30. After a piece of work or a field test, update the
Roadmap page both apps show: `docs/roadmap/*.md` (status and "Where it stands")
and `docs/testing/field-status.json` (only real PC or phone runs). Short, plain
and well organized, so it can be read quickly.

## PowerShell: ONE line, ready to copy

The owner runs these by pasting into a terminal. A multi-line block is a
multi-line paste, and a multi-line paste into PowerShell goes wrong in ways
that look like the command is broken rather than like the paste was.

- **One line.** Statements joined with `;`. However long it ends up.
- **No `.ps1` file to run**, unless the point IS the file. A script file means
  being in the right folder, and it means the execution policy, and both of
  those produce errors that read as "your command is wrong".
- Say where any output file lands, in plain words, at the end of the command.

The trap, written down because it has already been shipped once: inside
`catch`, `$_` is the ERROR, not the pipeline item. In
`... | ForEach-Object { try { ... } catch { $o[$_] = ... } }` the catch writes
under an ErrorRecord instead of the name. Capture it first — `$n = $_` — or
use a plain `foreach` loop, where the variable is real.

## Running PowerShell here

There is a PowerShell 7 at `/opt/pwsh/pwsh`. **Use it** to run a script before
the owner does:

```
/opt/pwsh/pwsh -NoProfile -File ./scripts/apply-patches.ps1 -BackendPath /tmp/fake -SkipTests
```

If it is gone after a container restart:
`curl -sSL https://github.com/PowerShell/PowerShell/releases/download/v7.4.6/powershell-7.4.6-linux-x64.tar.gz -o /tmp/pwsh.tar.gz && mkdir -p /opt/pwsh && tar -xzf /tmp/pwsh.tar.gz -C /opt/pwsh && chmod +x /opt/pwsh/pwsh`

**It is 7, the owner has 5.1.** It does NOT catch 5.1-only problems like `??`,
so read for those. `$ErrorActionPreference = 'Stop'` turns **any stderr output
from a native program into a terminating error**, even on success
(`git apply --verbose` does this): wrap native calls - save the preference, set
`Continue`, restore in a `finally`.

## Launch videos: every version is kept and numbered

The owner's rule, 2026-09-24: never replace a launch video. Each new one is
the next version, and every version goes on GitHub.

- Finished videos live in `videos/vN/` as `jarvis-launch-vN.mp4` with its
  poster `jarvis-launch-vN.jpg`, the plan, the brief, the share copy and the
  Hyperframes project. v1 to v6 are there (v3 to v6 also have an upright
  cut, `jarvis-launch-vN-vertical.mp4`); the next one is v7.
- The `/brag` skill renders into `brag-output/`, which is gitignored scratch.
  Copy the finished video into `videos/vN/`, add it to the top of
  `videos/README.md`, point the README's "Launch video" section at it, and
  post it: push and open a pull request.
- Keep each `.mp4` under GitHub's 100 MB file limit (re-encode if a render
  comes out bigger), and check the soundtrack's loudness after rendering:
  once the renderer's mixer made it 11 dB quieter than the score.
- A video says only what the code supports. Mark anything built-but-off as
  "ready" and anything designed-but-not-built as "next".

## Where everything is written down

- `docs/HANDOFF-2026-10-04-audit-pass.md` — **start here in a new conversation**.
  Then `docs/HANDOFF-2026-09-30.md` and
  `docs/HANDOFF-2026-10-04-test-suite-fixes.md`.
- `docs/ARCHITECTURE.md` — **read first.** The invariants, the one permission
  model every feature must use, memory, events, and what does not exist yet.
- `docs/MODEL-TOPOLOGY.md` — what runs on the graphics card and why.
- `backend/README.md` — the patches and what each one fixes.
- `docs/DECISIONS.md` — the dated record of the owner's decisions.
- `docs/CLAUDE-MD-BACKGROUND.md` — the history and evidence behind this file.

The Python backend lives on the owner's machine, not in this repo. `backend/`
holds patches against it plus tests that prove the patches work.

- **BLOCKED and NOT-TESTABLE are never counted as passes.** A field-test row that
  could not be reached is written as BLOCKED, PARTIAL or NOT-TESTABLE; only a
  feature driven on real hardware is a PASS
  (`docs/FIELD-TEST-MATRIX-2026-10-11.md`).
- **Editing any file under `backend/` is a two-file change**: `backend/<file>`
  and `jarvis-backend/<file>` are kept equal. That covers the shipped modules
  (`SHIPPED` in `backend/_where.py`, plus `backend/rebuilt/`) **and the
  "beside-files"**, which land under the same bare name in the base:
  `backend/rebuilt/jarvis-framework.toml`, `backend/requirements.lock`,
  `backend/quiz_grader_cases.json`, `jarvis-desktop/src/jarvis_hud.html` and
  `jarvis-desktop/src-tauri/Cargo.lock`. The authority is `BESIDE` in
  `tools/gen_base_from_backend.py`. Two are not carried by copying:
  `backend/_where.py` (re-take it: the base adds `BASE_WHERE_TRAILER`) and
  `jarvis-visual-spec.json` (re-taken from the owner's live folder).
  `backend/requirements.txt` has no twin. Run **all three** before pushing:
  `python -B backend/test_base_matches_repo.py`,
  `python -B backend/test_base_regeneration.py` and
  `python -B tools/check_stale_twins.py`.
- The owner's decision that **the phone may raise a spending limit with its own
  fingerprint** is in `docs/DECISIONS.md` (search "the phone may raise the limit
  too"), not here.

**`audit` and `python-advisories` are informational. SEVEN required checks gate a
merge** - `rust`, `frontend`, `backend`, `backend-windows`,
`credential-manager`, `powershell-5` and `phone-unit-tests` (ruleset
`24677804`, measured 2026-10-27). **A red `audit` is a signal to fix `main`'s
own state - never a reason to hold a PR.**

## Appending to a shared file: put it at the end, and keep both when two PRs cross

Two PRs that both append to the same file always conflict, and **a conflicted
pull request gets no CI at all**. For the hand-appended files -
`docs/CLAIMS.tsv`, and `docs/defect-register.tsv` with `docs/DEFECT-REGISTER.md`
(their rows are claimed by agents, and the two must agree on which defects are
open: `tools/check_defect_register.py`):

- **Add the new entry at the very end, and nowhere else**, without reorganising.
- **When the two sides cross, keep both**, touching neither side's words (older
  date first in a dated file).
- **Then check nothing was lost**: the merge must add lines and remove none;
  `git diff --diff-filter=D --name-only` over those files prints nothing. Push
  the merge so the checks start.

`plugins/registry.json` and `plugins/README.md` are generated: run
`tools/gen_plugin_catalogue.py`, do not merge by hand.

**Changelog and decisions are fragments, never hand-appended:**

- **A pull request with a user-visible change writes ONE file under
  `changelog.d/`**, named `YYYY-MM-DD-<slug>.md`, its whole content ONE markdown
  bullet with a bold title. It **never edits `CHANGELOG.md`**
  (`changelog.d/README.md`).
- **A pull request records ONE decision as ONE file under `decisions.d/`**, named
  `YYYY-MM-DD-<slug>.md`, its content ONE bullet
  `- **YYYY-MM-DD — Title:** prose ...` with the same date as the name. It
  **never edits `docs/DECISIONS.md`** (`decisions.d/README.md`).
- **The rolls are deliberate, never automatic**, on a quiet `main`, one pull
  request with the roll and nothing else (except the combined chore):
  `py -3 tools/roll_changelog.py` and `py -3 tools/roll_decisions.py` (each has
  `--dry-run` and `--check`). No workflow runs them and a feature PR must not.
  Old entries in the record are never reworded, moved or removed.

**The records and the generated files may be ONE chore pull request** (Gemini's
ruling 3, 2026-11-21), on a branch named
`chore/records-and-generated-refresh`:

- **Records and generated files only, nothing hand-written**: `CHANGELOG.md`,
  `docs/DECISIONS.md`, the two `jarvis-self-code.json` copies, the two
  `jarvis_recent_changes.py` copies, `docs/README.md`, and the fragments the
  rolls remove. No code, hand-written docs page, `docs/CLAIMS.tsv` row or defect
  row.
- **In this order**, on a quiet `main`: `py -3 tools/roll_changelog.py`,
  `py -3 tools/roll_decisions.py`, then commit; `py -3 tools/gen_recent_changes.py`,
  then commit; then on that clean tree `py -3 tools/gen_self_code_map.py` and
  `py -3 tools/gen_docs_map.py`, then commit.
- Everything else in this section still holds for feature PRs.
