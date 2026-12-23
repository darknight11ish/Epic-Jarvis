# Working with the owner of this repo

The desktop and Android sessions each kept their own copy of this file while
they worked on separate branches. This is the reconciled version, now that
both have merged into `main` — read this one, not an old copy on a deleted
branch.

## Whenever a choice is needed, give multiple choice

The owner has said it again and again ("Give me multiple choice", 2026-09-29
and before): when a decision is theirs, offer it as a multiple-choice
question, not an open one and not a wall of text. Lead with the recommended
option. The rules below say how to keep it short.

## Keep multiple-choice questions SHORT

This is the rule that gets broken most. Asking four questions with four
paragraph-length options each is not a question, it is a document with radio
buttons. It makes a decision harder to make, not easier.

- **One or two questions at a time.** Three is a lot. Four is too many.
- **Two or three options each.** Not four.
- **One or two sentences per option.** Not a paragraph.
- **No jargon in the question itself.** If the question cannot be asked in
  plain words, explain the thing first in a sentence, then ask.
- Lead with the recommendation and say it is the recommendation.
- Put the long reasoning in the reply *around* the question, or in a document.
  Not inside the options.

Bad:

> Should the KV cache use q8_0 quantisation given that llama.cpp reaches the
> quantised path only through fused attention, and Ollama's `ml/device.go`
> gate admits compute capability 7.5 while excluding 7.2, which means…

Good:

> Jarvis can squeeze more conversation into the graphics card's memory by
> storing it in a smaller format. Slight risk it is not supported on your
> card, in which case things get much slower and nothing warns you.
>
> - **Do it, and check it worked** (recommended)
> - **Leave it alone**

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

Hardware: **three cards are installed and measured** - the two-card reading is
kept as the dated record it is (2026-10-05), and the third card was installed
and measured on 2026-11-07. **Measured 2026-10-05:** an RTX 2080 Super 8 GB
with the monitor, running the desktop, and an RTX 2060 12 GB with none, holding
the everyday model. **Measured live 2026-11-16:** RTX 2060 12 GB (index 0), and
two RTX 2080 SUPER 8 GB cards (indexes 1 and 2). All are Turing (compute 7.5),
so all clear the cache and flash-attention floor. The 2060 is the
long-context lane; the extra 2080 SUPER is headless. **Do not switch a feature
on until *that feature* is measured** - plan with the cards in mind, and every
feature that uses an extra card keeps its own switch, off until the owner turns
it on (`docs/MEASURED-2026-10-05-owner-pc.md`,
`docs/MEASURED-2026-11-07-THREE-GPU.md`; `docs/MODEL-TOPOLOGY.md` has the live
reading and the numbers).

- `jarvis-desktop/` - the Tauri desktop app. Rust in `src-tauri/`, the windows
  in `src/`.
- `backend/` - patches against the Python backend, which lives outside this
  repo (`docs/ARCHITECTURE.md` §9 says where), plus tests that prove each
  patch works.
- `jarvis-client/` - the Android app (Jetpack Compose) that actually talks to
  the backend, over the real API (`docs/`'s `JARVIS-API.md`).
- `jarvis-android/` - an older Android app, kept for reference. It speaks a
  WebSocket protocol invented before `JARVIS-API.md` existed, and its one
  endpoint is not wired into the backend, so it cannot talk to Jarvis at all.
  Its safe, self-contained parts (the approval widget, a quick-link widget)
  have already been adapted into `jarvis-client`; its duplex audio streaming
  was deliberately **not** ported, because `jarvis-client`'s own voice-print
  gate needs a complete recorded clip to check, and streaming would undermine
  that. See the module's own README before assuming anything else in it is
  safe to copy over verbatim.

## One preset's model at a time

**Added 2026-11-18.** Only one preset's model may be loaded at a time: applying
a different preset ends the previous one first, and nothing is left resident
"just in case". Because no preset has to keep its own card's memory free for
another preset, any preset may use all three cards where its model warrants it -
that is the consequence that makes the rule useful rather than restrictive. The
older design reserved one model per card so several could run at once, and the
dated sections of `docs/MODEL-TOPOLOGY.md` still describe that layout because
they are the record of the machine they measured; this rule replaces it.


## The product is Atlas, and the wake phrase follows

**The owner's ruling, 2026-11-18.** Everything in this product is **Atlas**: the
app, the visible assistant name, and the spoken wake phrase is **"Hey Atlas"**.
"Jarvis" must not appear as the assistant's name anywhere a person reads or
hears it. The old name survives only where it is an identifier that must not
move - file names, module names and the repository name are full of it, and
**nobody renames a `jarvis_*.py` module chasing this rule**; that would break
the patch stack, the lane tables and every path the record cites. A new display
name is a wording change; a renamed module is a refactor.

**The spoken name landed on 2026-11-25.** The paragraph that used to stand here
said the model was still being trained and that the owner's recording measured a
**peak of 0.1744 with zero frames at the 0.5 threshold**, so the copy must keep
saying "Hey Jarvis". That model now ships: `backend/wakeword/hey_atlas.onnx`
(215,964 bytes, SHA-256 `0DBE0AA5…`) is in this repository, `PHRASE_MODELS`
maps `"hey_atlas"` to it, and on the same recording it measures **0.925805 with
63 frames at or above 0.5**, with 0 of 2,000 held-out negative clips firing.
**So the copy now says "Hey Atlas" and must not drift back**, and the two guards
(`jarvis-desktop/tests/wake-copy.mjs`, `WakePhraseCopyTest`) enforce it while
still forbidding "in training" / "being trained". The full evidence, the route
that trained it and what is still unmeasured are in
`decisions.d/2026-11-25-hey-atlas-wake-model-ships.md`.

**The phone hears it too, since 2026-11-25.** The APK carries the same bytes
(`jarvis-client/app/src/main/assets/wakeword/hey_atlas.onnx`),
`OrtWakeModels.WAKE_FILE` names that file, and the phone's own spotter scores it
on openWakeWord's unchanged front end - so the sentences that describe *that
phone's own listening* ("until it hears "Hey Atlas"", the listening
notification, the restart notice) say "Hey Atlas" and are true now. The
sentences that said "hey jarvis" **on purpose** while the phone's model was
openWakeWord's are gone; if one comes back the copy is lying again.
`docs/ARCHITECTURE.md` section 8 records the change and what it does not prove.
**Since the same evening the PC ships it too:** `[voice] wake_phrase` is
`"hey_atlas"` in the shipped `jarvis-framework.toml`, so a fresh install wakes on
the product's own name and the sentences the PC generates about the phrase say
it (`decisions.d/2026-11-25-the-shipped-wake-phrase-is-hey-atlas.md`). `hey_jarvis`
is still a phrase this build knows, and **an existing PC is never re-pointed** -
the installer does not overwrite `jarvis-framework.toml`, so a PC left on
`wake_phrase = "hey_jarvis"` keeps waking and says so in its own sentences; moving
it is that one line. **The desktop's copy follows the PC** (the same day's Q1/Q2
ruling): Settings -> Voice reads the phrase from `/api/voice/status`
(`wake.title`, else `wake.phrase`), with ONE `DEFAULT_WAKE_PHRASE` only before
the first answer - so a PC left on `hey_jarvis` reads "Hey Jarvis" there while a
fresh one reads "Hey Atlas", and the product's labels (the bar chip, README) and
the phone's plates (`OrtWakeModels.WAKE_PHRASE`, one constant beside `WAKE_FILE`)
say Atlas. **The PC must agree with the phone**, because the PC re-reads
every clip and refuses one whose transcript does not start with its own configured
phrase - so a PC still on the old phrase refuses a phone wake on Atlas until the
line is changed. **Do not claim the 0.1 false-accepts-per-hour bar is
met** - it is unmeasured, and **no phone microphone has been driven**: the phone
half is proven by tests (the asset, the constant, the copy), not by a device
field test.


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
still writes every word.) Never build a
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

Atlas answers "what are your rules?" from `backend/jarvis_rules.py`, never from
the model's memory. A change to a rule changes that file too
(`decisions.d/README.md`; `backend/test_rules.py` enforces it).

## The dated decision log lives in `docs/DECISIONS.md`

Everything this file used to carry as a **dated decision** - every block written
"Decided 2026-09-xx"/"2026-10-xx" from 2026-09-24 to 2026-10-11 - now lives in
**`docs/DECISIONS.md`**. That file is **the record**: what was decided, when, in the
owner's own words, and what each decision replaced. It is **not** the rulebook.

This file keeps the rules themselves: the five non-negotiables, the standing
amendments to them, the never-do-this list, and the sections below. **Read this file
to know a rule; read `docs/DECISIONS.md` to know why it exists and when it changed.**
The split was made on 2026-10-12 because this file had grown past the 64 KB
instruction budget and was being silently truncated - so the newest rules, at the
bottom, were the ones most at risk of never being read.

**Earlier decisions still bind.** Before building or changing anything, search
`docs/DECISIONS.md` for it: the reasoning lives there, and some of it is a promise to
someone outside this project - the sea otter's voice is not a matter of taste, and the
record says why. **Not finding a rule here does not mean there is no decision.**

**From 2026-10-28 a NEW decision is written as one file under `decisions.d/`**, not
as an edit to `docs/DECISIONS.md` - two pull requests that both appended at the end
of that file always conflicted, and a conflicted pull request gets no CI. The record
itself is unchanged: the old entries stay exactly where they are, and the roll folds
the fragments in. The rule, its commands and its limits are in the append-race
section below and in `decisions.d/README.md`. Searching for a decision still means
searching `docs/DECISIONS.md`; the fragments are part of the same record.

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

## Tell the owner when something is wrong

Standing instruction from them: "Tell me plainly when something in the brief is
wrong, out of date, or won't work on the platform - I'd much rather hear that
than have you route around it quietly."

## Do not claim more than the evidence supports

This has caused real damage in this project more than once: a stack frame read
as a cause and relayed as "confirmed", and a bug invented by grepping my own
draft and mistaking it for the source file.

- Verify against the actual file before stating anything about it. Especially
  before stating it to the other session.
- Quote the evidence. Let the side that owns the code do the diagnosing.
- "I checked X and it says Y" beats "Y". "I have not checked" beats a guess
  delivered confidently.
- **Say which tree you asked.** This repository is worked in parallel `git
  worktree` checkouts - **a worktree is a second copy of the code, on another
  branch** - so a plain search answers "what does MY checkout say" while reading
  exactly like a claim about `main`:

  ```powershell
  git grep -n 'X' -- path                        # what THIS checkout says (a branch, often)
  git show origin/main:path | Select-String 'X'  # what main says
  ```

  This cost two rounds on 2026-10-11: a false finding about a privacy-sensitive
  plate, and then a second reader "independently confirmed" it - with the same
  command, in the same feature branch, and neither of them asked what it searched.
  **Two confirmations of the same wrong thing, because the instrument was the
  same.** When the claim is about `main`, read `origin/main`; when it is about the
  file in front of you, say so. (Written up as one of the dead ends in
  `docs/FIELD-TEST-HOW-TO-READ-THE-APPS.md`.)

- **On this PC, a green backend run from a checkout is not a green CI run yet.**
  `JARVIS_BACKEND` is set at **user level** to the live backend folder
  (`C:\Users\alex\Documents\Claude\Open jarvis files\Desktop program`), so
  `backend/_where.py` reads `BACKEND` as that folder and the suites test **the
  installed copy, not the checkout**. Measured 2026-11-14: three suites in a
  worktree with a two-line change in them refused with *"Not run: this suite
  would have tested this repository's copy instead of the one your backend
  uses"* and the run read like a failure of the change.

  Two things follow, and both cost a cycle if forgotten:

  - **Clear it before any backend run you intend to trust**:
    `$env:JARVIS_BACKEND=$null` (PowerShell, this session only) or
    `Remove-Item Env:JARVIS_BACKEND`. **CI never sets it** - `ci.yml:730` is a
    comment recording that it is unset, so the runner always reads the
    checkout.
  - **A refusal is not a pass and not a test.** `_where.require_shipped`
    (`backend/_where.py:1835`, called by **326** `backend/test_*.py`) stops with
    exit 1 when the live folder's copy of a module differs from the checkout -
    which is exactly the normal state of a worktree mid-change. Read the
    *"Not run"* line as NOT-TESTABLE and re-run with the variable cleared.

  The rule is the same shape as the tree rule above: know which copy the
  instrument read before believing its answer.

## How the Android apps get built

**A local Android build DOES exist on the owner's PC**, and this section used
to say it did not. The JDK (`C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot`),
the Android SDK (`C:\Users\alex\AppData\Local\Android\Sdk`) and a warm
Gradle cache are installed, so from `jarvis-client/`:

```powershell
$env:JAVA_HOME="C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot"; $env:ANDROID_HOME="C:\Users\alex\AppData\Local\Android\Sdk"; .\gradlew.bat testDebugUnitTest --offline
```

compiles the app and runs its JVM/contract unit tests in about two minutes.
That is not a guess: it was verified on this PC on 2026-10-14
(`docs/FIELD-TEST-PLAN-2026-10-14.md`: `BUILD SUCCESSFUL in 1m 47s`, exit 0)
and again on 2026-10-27 (the whole suite green, 2,720 tests,
`docs/DECISIONS.md`). So compile and run the unit tests before pushing; do not
read Kotlin by eye and spend a CI round trip on what the local compiler would
have caught. **The APK that is published and installed is still CI's**:
GitHub Actions builds and signs `client-latest` and runs the emulator smoke
job, and only that exact APK goes on the phone. Nothing here verifies a local
build of the old `jarvis-android` app. Check work carefully before pushing.

**A phone face's AGSL shader must stay under Android's size limit.** Android
compiles `RuntimeShader`s in Skia's strict mode, which refuses any shader
whose flattened size is over 100,000 - and the app crashes when that face is
drawn. Every operation counts 1, a call counts the called function's whole
size, and a loop counts its body once per step, so a big distance function
inside a long march loop blows it fast. WebGL and a newer Skia on a PC
(skia-python) accept an over-size shader without a word: the first red panda
went out four times over and only the emulator test caught it. Measure with
`python3 tools/shader_size.py` (CI runs `--check`) before pushing a shader.

The `jarvis-client` APK is published to the rolling `client-latest` release,
but only when the emulator smoke job passes. `jarvis-android` no longer
publishes a release at all - see the top-level `README.md` for why.

## Editing a backend `.patch`: record its old version first

After changing any `backend/*.patch`, run `python3 tools/build_patch_history.py`
before committing (its docstring says why). **This container's clone is
shallow**, and there the tool refuses to run and `test_patch_history.py`
quietly skips the checks that need history - so it passes here and fails in
CI. Run `git fetch --unshallow origin` first. (Shipped once, 2026-09-28:
`voices.patch` changed, CI's backend job went red.)

## Do NOT add a patch to carry new gate rows — send them through the repair tool

**The owner's ruling of 2026-11-14, and it was measured the expensive way.** When
a feature needs a new row in one of `jarvis_gate.py`'s three tables (`_RISK`,
`_TOOL_ACTIONS`, `_NO_RULE_FROM_DENIAL`), the row belongs in the **published
base** (`jarvis-backend/jarvis_gate.py`), inside a `<table>.update({...})` block
at the **end of the file** — the one region no earlier patch's hunk claims — and
it reaches the owner's own PC through `tools/repair_live_backend_gaps.py`, the
same route the Android app builder's `_RISK` rows took on 2026-10-30.

Write a new patch only if you have checked the three things that make a new
writer of `jarvis_gate.py` possible at all: `unknown-risk-approvable.patch` must
stay the **last** patch that writes the file (`backend/test_gate_unknown_risk.py`,
no whitelist), `handsfree.patch` must stay immediately before
`web-search-grant.patch` (`backend/test_phone_app_allowlist.py`), and that one
immediately before `unknown-risk-approvable.patch`
(`backend/test_web_search_grant.py`). Then count what else polices the order —
`test_gate_touches`, `test_referee`, `test_devices`, `test_hud_manual_lane_gate`
and `test_gate_risk_rows` each have their own "patches written after me" list,
`backend/_stack.py`'s `RATCHET` pins the walk's cost per file, and
`test_patch_original_text` demands a recorded original version. **Two rows cost
six suites and the `audit` job on 2026-11-14**, and the `_stack.py` walk smeared
another patch's row into its reconstructed tree twice, because that row happened
to sit in the new patch's own three lines of hunk context.

So: **base + repair tool**. If the row must reach a live install that the
patcher refuses (37 patches refuse on this drifted install — the repair tool's
own docstring says so), the repair tool is not a workaround; it is the route.

Two tests read a table the way Python builds it, not the way its literal reads —
`backend/test_gate_tool_actions.py` and `backend/test_def068_entry.py` both fold
in `<table>.update({...})` calls at module level. A suite that greps only the
literal reports a row "missing" on a tree where the gate answers correctly; that
false finding appeared once on this branch and is why the fold is written down
here rather than left in the code.

## Checking the Rust without waiting for CI

`cargo clippy` fails in the dev container: the product is a Windows app, the
Linux dependency graph pulls `gdk-sys`, and GTK is not installed. For a long
time that meant every Rust change was pushed unverified and checked by CI five
minutes later.

**It does not have to be.** Check against the `x86_64-pc-windows-msvc`
target. It is not always installed in a fresh container (it was missing on
2026-09-27): if `rustup target list --installed` does not list it, run
`rustup target add x86_64-pc-windows-msvc` first. Checking against it selects the *Windows* dependency graph, which has no
GTK in it. Nothing is linked, so no MSVC toolchain is needed:

```
cd jarvis-desktop/src-tauri
cargo fmt --check
cargo check  --target x86_64-pc-windows-msvc --all-targets
cargo clippy --target x86_64-pc-windows-msvc --all-targets -- -D warnings
```

That is two of the three things CI runs, on the same code CI compiles,
including every `#[cfg(windows)]` block — which a Linux check would have
skipped entirely, and which is where the unsafe FFI lives. It takes about
twenty seconds warm.

**Use the same Rust as CI.** CI runs the newest stable Rust, and this container
can lag behind it: on 2026-09-29 the container's 1.94 passed clippy while CI's
1.98 flagged a nested `if` (`collapsible_match`) and failed the `rust` check.
Run `rustup toolchain install stable --profile minimal -c clippy -c rustfmt
--no-self-update` first, then the three commands above.

The third, `cargo test`, used to need a Windows host and nothing else was said
about it. Write the Rust tests anyway; they are compiled by `--all-targets`
above, so at least they are known to build. A "GNU compiler is not supported
for this target" warning in the output is expected and harmless.

### Running the tests — the fourth command

**Clippy never runs a test, and that is not a small thing.** PR #394's `rust`
job failed on a test that asserted `"Not installed"` against a fixture saying
`"not installed"` — **deterministically impossible, it had never once passed.**
It hid because clippy *compiles* tests without running them, so a test that
cannot pass is invisible locally and shows up in CI forty minutes later. One
test here also opens a window and screenshots the screen, which is why nobody
ran the suite at a desk they did not want disturbed. Now there is a way to run
the rest of it.

```
cargo test --target x86_64-pc-windows-msvc
```

That is the third thing CI runs, on the same Windows target as the checks
above. It is happy with the owner sitting in front of his own PC: **the two
halves of `lock.rs`'s capture probe are the only tests that open a window**,
and only one of them reads the screen (2026-10-27 — it was one test until
then, and the half that must run in CI was hidden inside the half that cannot):

- `lock::capture_probe::the_exclusion_is_applied_and_read_back_on_this_pc` —
  creates a red 240×240 window of its own and asserts that Windows ACCEPTS
  `SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)` and reads it back.
  No composited desktop is needed, so this is the half the required `rust` job
  really proves.
- `lock::capture_probe::the_exclusion_removes_pixels_on_this_pc` — the only
  test that *reads the screen*: it captures the window's pixels, excludes it,
  and checks they are gone. A CI runner composites no window onto the screen it
  captures, so there this half says SKIPPED (or fails under
  `JARVIS_REQUIRE_CAPTURE_PIXELS=1`, which lets CI insist on the pixels).

Nothing else in the suite opens a window, drives a webview or looks at the
screen — every other test in a file that *builds* windows is a pure one:
geometry, JSON fixtures and source-text pins.

**The documented opt-out.** When the owner would rather nothing appear on his
screen at all, set `JARVIS_SKIP_WINDOW_TESTS=1` and neither half of the probe
runs:

```
$env:JARVIS_SKIP_WINDOW_TESTS="1"; cargo test --target x86_64-pc-windows-msvc
```

A skipped test is **never** a pass here (the BLOCKED-is-never-a-pass rule), so
the skip says so out loud, on the process's own stderr — which libtest does not
capture, so the line shows in a plain run with no `--nocapture`. It reads:

```
SKIPPED  the_exclusion_removes_pixels_on_this_pc - this test opens a window or reads the screen, and JARVIS_SKIP_WINDOW_TESTS=1 is set. It did NOT run, and it did NOT pass. Unset that variable to run it.
```

The other half prints the same sentence with
`the_exclusion_is_applied_and_read_back_on_this_pc` in place of that name.

The harness still prints `ok` for it, and it always will: Rust has no skipped
state, and `assert!`-ing the skip would fail the suite, which is the opposite
of an opt-out. So the printed SKIPPED line is the honest report, and it is the
thing to look for. `#[ignore]` was the alternative and was turned down — it
inverts the default so every ordinary run loses the probe, it cannot be driven
by an environment variable, and it prints `ignored`, which this project does
not accept in place of "did not run". A second test,
`lock::capture_probe::the_window_probe_is_the_only_test_the_opt_out_guards`,
stops the gate from being quietly renamed away: it reads the source and checks
both variable names (`JARVIS_SKIP_WINDOW_TESTS` for the opt-out,
`JARVIS_REQUIRE_CAPTURE_PIXELS` for the pixel switch) and both guards are still
there, and that the required half cannot report SKIPPED at all.

**`CARGO_PROFILE_DEV_DEBUG="0"` on this PC.** Its `cl.exe` intermittently fails
`D8050` on an unrelated C++ helper crate (`vswhom-sys`). The flag avoids that
and changes nothing about the code compiled; the toolset is complete and the
error does not always reproduce, so it is not a code problem.

**Three tests fail here and are not this suite being broken.** On 2026-10-13,
`crash_notes::tests::a_successful_write_really_lands_on_disk`,
`crash_notes::tests::record_and_read_round_trip_and_keep_only_the_newest` and
`commands::wiki_tests::only_a_real_jarvis_wiki_folder_is_opened` all failed on
unmodified `main` too: they are `%TEMP%`-folder operations and `%TEMP%` here
refuses the write (`Access is denied`). Everything else passed — 775 of 778.

**The whole thing as ONE line, ready to paste.** Run it from the repository
root (`$log` is resolved before the folder changes, so the log lands in the
repository root and not in `src-tauri`). It sets the opt-out, changes into
`jarvis-desktop/src-tauri`, runs the four commands in order, and writes the
full output — all four commands, including the failures — to
`rust-check-<date>.log` **in the repository root**. It ends by saying where
that file is:

```powershell
$env:CARGO_PROFILE_DEV_DEBUG="0"; $env:JARVIS_SKIP_WINDOW_TESTS="1"; $log="$PWD\rust-check-$(Get-Date -f yyyy-MM-dd).log"; Push-Location jarvis-desktop\src-tauri; cargo fmt --check; cargo check --target x86_64-pc-windows-msvc --all-targets; cargo clippy --target x86_64-pc-windows-msvc --all-targets -- -D warnings; cargo test --target x86_64-pc-windows-msvc *>&1 | Tee-Object -FilePath $log; Pop-Location; "Full output: $log"
```

Drop `$env:JARVIS_SKIP_WINDOW_TESTS="1";` from that line to run the probe too.
`*>&1` merges stderr as well, so the SKIPPED lines are in the log as well as on
the screen.

## Build caches live in ONE place - never per worktree

Decided by the owner's ruling Q4 on 2026-11-08, after six worktrees' own
`src-tauri/target` directories (about 25 GB) took `C:` down to 1.35 GB free and
tripped Syncthing's "< 1% free" database halt.

- **One shared cache.** Every command, and every subagent prompt, that runs
  `cargo` or Gradle sets one shared location first. `D:` exists on the owner's
  PC and has room:
  `$env:CARGO_TARGET_DIR = "D:\jarvis-cache\cargo-target"` and
  `$env:GRADLE_USER_HOME = "D:\jarvis-cache\gradle"`. If `D:` is unavailable,
  use ONE shared folder under the profile (`$env:USERPROFILE\.jarvis-cargo-target`)
  - never the per-worktree default.
- **A lane cleans up after itself.** Any subagent that still creates a
  per-worktree `src-tauri/target` or `jarvis-client/app/build` deletes it before
  it reports completion.
- **Check before a verification wave.** `(Get-PSDrive C).Free / 1GB` below 15 GB:
  purge `.dsh-scratch\*\*\src-tauri\target` and
  `.dsh-scratch\*\*\jarvis-client\app\build` first.
- **The self-code map is a snapshot of `main`, and a feature pull request does
  not carry it.** The owner's ruling Q1 (2026-11-15) ended the old instruction to
  regenerate the map last: six pull requests landed in one night, and because
  the map records every tracked file - so the changelog and decisions fragments
  every PR owes change it - each one forced a full conflict plus a fresh CI
  round, turning eight merges into about nine hours. What replaced it: a pull
  request keeps the TREE COHERENT - every tracked file owned by exactly one
  subsystem, and every key module, suite and document the generator's table
  names present - which `backend/test_self_code.py` proves in the required
  `backend` job and which needs no map at all. A PR that adds a module edits the
  `SUBSYSTEMS` table in `tools/gen_self_code_map.py` (that edit is the whole
  cost) and never regenerates the JSON. `main` carries the snapshot:
  `.github/workflows/self-code-map.yml` runs
  `py -3 tools/gen_self_code_map.py --check` after every merge and goes red,
  naming the one command, when the map no longer describes main's tree; whoever
  sees it runs `py -3 tools/gen_self_code_map.py` on a branch off `main` and
  opens ONE small pull request with only the two map files - or rides the
  combined `chore/records-and-generated-refresh` chore defined in the record
  section below (Gemini's ruling 3, 2026-11-21). The generator still
  writes BOTH copies in that one run - `backend/jarvis-self-code.json` and
  `jarvis-backend/jarvis-self-code.json` - and refuses to write at all on a
  dirty tree, because the map records the commit it was built from and a map
  written during a merge was measured describing a tree that commit never had
  (2026-11-15).
- **The recent-changes module is a snapshot of `main` too, and a feature pull
  request does not carry it either.** The owner's ruling Q2 (2026-11-15), for
  the same reason as the map: `backend/jarvis_recent_changes.py` and its
  `jarvis-backend/` twin are generated from `changelog.d/`, so every PR that
  adds a fragment rewrote the same two lines of both files, and two such PRs
  always conflicted. A pull request still owes its changelog fragment and its
  decisions fragment - it just does not run
  `py -3 tools/gen_recent_changes.py`. The same workflow,
  `.github/workflows/self-code-map.yml` (its job is now named for generated
  files rather than the map), runs `py -3 tools/gen_recent_changes.py --check`
  after every merge and names the one command when main is behind - and that
  re-take may ride the combined `chore/records-and-generated-refresh` chore
  (Gemini's ruling 3, 2026-11-21; the record section below). The required
  `backend` suite no longer demands byte-exact freshness on a PR, because it
  cannot be had there: `backend/test_self_knowledge_honesty.py` proves every
  bullet the module carries is a real run of the record's own order, and
  demands the exact bytes only when `JARVIS_RECENT_CHANGES_STRICT=1` is set -
  which that workflow sets. So a committed module on a pull request may be one
  merge old; that is the design, not a red.

## Do not regenerate the size on `docs/README.md` - just bump the count

**The owner's rule, 2026-10-13.** `docs/README.md` opens by stating how many
markdown documents are under `docs/` and how big they are, and both figures are
generated. A PR that adds a document moves both, so two such PRs always rewrite
the same lines and always conflict. The rule:

- **Do not regenerate the size.** Leave `adding up to about **N MB**` and the
  `# about N bytes` comment exactly as they are, however many documents the PR
  adds. There is no need to touch them, and doing it is what causes the
  conflict.
- **Bump the count by hand when the PR adds a document** - `377` to `378` -
  because the checker demands that one exactly. It is a one-character edit;
  never run the generator from a feature PR to achieve it.
- **The size is refreshed periodically instead:**
  `python -B tools/gen_docs_map.py`, on its own branch off a quiet `main`, in
  its own pull request with nothing else in it - or as one command of the
  combined `chore/records-and-generated-refresh` chore (Gemini's ruling 3,
  2026-11-21; the record section below has its exact limits and command order),
  which is the one allowed way to carry generated files beside the rolls. Run
  by whoever notices the figures have drifted (the checker prints both numbers
  it measured). Nothing runs it on a schedule yet, and nothing needs to.

Why leaving the size stale is safe, and this is the part to check rather than
believe - all measured on the tree of 2026-10-13, which holds 377 documents and
9,236,040 bytes:

- **`tools/check_docs_map.py` is the gate, and on the size it is slack.** It
  demands the count exactly and the size only "within 10%" of the measured tree
  (`SIZE_SLACK = 0.10`, its own line 48 - the page says "about" and "around", so
  a byte-exact rule would contradict the page it checks). The tightest of the
  page's three size figures is the byte comment: `9,236,040` passes only while
  the tree is under 10,159,644 bytes, so **about 900 KB of documents can be added
  before the stale size is caught** - and a document here weighs an average of
  24,499 bytes. The next periodic refresh clears it. Measured, not estimated: a
  synthetic copy of `docs/` grown by 900 KB still passed the checker while
  `gen_docs_map.py --check` failed on it.
- **`tools/gen_docs_map.py --check` IS strict, and CI does not run it.**
  `.github/workflows/ci.yml` runs the checker (the `audit` job,
  `check_docs_map.py` at ci.yml:1520) and never the generator - which is exactly
  why a red `--check` breaks nothing and must not be tidied away from a feature
  PR. Measured in a clean worktree of `main` at `501ec1b6` (the #393 merge): the
  checker exits 0 while the generator exits 1. Proven, not assumed.

**And the why.** Every PR that touches those figures conflicts with every other
one - not by accident, by construction. And **a conflicted pull request gets no
CI at all**: GitHub builds no `pull_request` run while a conflict is open, so
the PR cannot be tested until somebody resolves it. This is not hypothetical.
Three PRs hit exactly this on 2026-10-13 - #390, #393 and #394 - and each one's
re-merge says so in its own commit: #390's `0863170d` *"CONFLICT:
docs/README.md. Both sides regenerated the page's own generated byte figure from
different trees"*, at `about 9,209,773 bytes` against `about 9,236,040`; #393's
`300f0648` *"One conflicted file. docs/README.md, and only the measured byte
figure in it"*; #394's `cd8b8fe2` the same file and the same figure again. Every
one of those resolutions had to re-measure the page, and the longest check in
CI, `frontend`, is about **61 minutes** (measured that night, ci.yml) - paid
again on each. (#386 conflicted too that day, but in `docs/DECISIONS.md`: a
second version of this same race, recorded in this branch's PR rather than
fixed here.)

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

There is a PowerShell 7 at `/opt/pwsh/pwsh` — the portable tarball, extracted,
no install. **Use it.** Three bugs shipped to the owner before it existed,
each found by them running the script and pasting an error back, which is the
slowest possible way to test anything:

```
/opt/pwsh/pwsh -NoProfile -File ./scripts/apply-patches.ps1 -BackendPath /tmp/fake -SkipTests
```

If it is gone after a container restart:
`curl -sSL https://github.com/PowerShell/PowerShell/releases/download/v7.4.6/powershell-7.4.6-linux-x64.tar.gz -o /tmp/pwsh.tar.gz && mkdir -p /opt/pwsh && tar -xzf /tmp/pwsh.tar.gz -C /opt/pwsh && chmod +x /opt/pwsh/pwsh`

**It is 7, the owner has 5.1.** It catches syntax errors, logic and the
stderr trap; it does NOT catch 5.1-only problems like `??`, so those still
have to be read for.

The trap that cost the most: `$ErrorActionPreference = 'Stop'` turns **any
stderr output from a native program into a terminating error**, even on
success. `git apply --verbose` writes "Checking patch x..." to stderr every
time, so the script died on the first of nineteen patches. Wrap native calls:
save the preference, set `Continue`, restore in a `finally`.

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

- `docs/HANDOFF-2026-10-04-audit-pass.md` — **start here in a new conversation**:
  the 2026-10-04 audit pass and its work order (the newest handoff, checked
  2026-10-05). Then `docs/HANDOFF-2026-09-30.md` (where things stood after
  PR #39) and `docs/HANDOFF-2026-10-04-test-suite-fixes.md`.
- `docs/ARCHITECTURE.md` — **read first.** The invariants, the one permission
  model every feature must use, memory, events, and what does not exist yet.
- `docs/MODEL-TOPOLOGY.md` — what runs on the graphics card and why.
- `backend/README.md` — the patches and what each one fixes.
- `docs/DECISIONS.md` — **the dated record, not the rulebook**: the owner's decisions
  from 2026-09-24 to 2026-10-11, moved out of this file on 2026-10-12 when it grew past
  the instruction budget. The rules are here; when and why each was decided is there.

The Python backend lives on the owner's machine, not in this repo. `backend/`
holds patches against it plus tests that prove the patches work.

Decided 2026-10-11, written down here on 2026-10-12 by the docs review, because
these are rules the project now runs on and a reader should not have to infer them
from a commit message:

- **BLOCKED and NOT-TESTABLE are never counted as passes.** A field-test row that
  could not be reached is written as BLOCKED, PARTIAL or NOT-TESTABLE and reads as
  such; only a feature driven on real hardware is a PASS. The rule and the rows it
  applies to are in `docs/FIELD-TEST-MATRIX-2026-10-11.md`.
- **Editing any file under `backend/` is a two-file change, and "any file" is
  broader than "any module".** `backend/<file>` and `jarvis-backend/<file>` are
  kept equal - the second is the published base an installer starts from - so a
  change to one must be carried to the other. That is the modules this repository
  ships whole (the `SHIPPED` list in `backend/_where.py`, plus `backend/rebuilt/`)
  **and the "beside-files" the base's code reads without importing**, which land
  under the same bare name in the base: `backend/rebuilt/jarvis-framework.toml`,
  `backend/requirements.lock`, `backend/quiz_grader_cases.json`,
  `jarvis-desktop/src/jarvis_hud.html` and
  `jarvis-desktop/src-tauri/Cargo.lock`. The authority on that list is the
  re-take rule's own table - `BESIDE` in `tools/gen_base_from_backend.py`, the
  script that writes the base. Two entries there are deliberately **not** carried
  by copying: `backend/_where.py` lands as the base's copy *plus*
  `BASE_WHERE_TRAILER`, so re-take it rather than copy it, and
  `jarvis-visual-spec.json` is re-taken from the owner's live backend folder, so
  this repository holds no copy of it to compare. (`backend/requirements.txt` is
  not part of this - the base carries no `.txt` at all, so it has no twin.) Run
  **all three** before pushing: `python -B backend/test_base_matches_repo.py`,
  `python -B backend/test_base_regeneration.py` and
  `python -B tools/check_stale_twins.py`. **CI does run all three, and that is not
  a reason to skip them at the desk.** The two suites run in the **required**
  `backend` job, through `python backend/run_suites.py`
  (`.github/workflows/ci.yml:213`, which globs every `backend/test_*.py`), and
  `test_base_matches_repo.py` runs a second time in the **required**
  `backend-windows` job by name (`.github/workflows/ci.yml:578`).
  `tools/check_stale_twins.py` runs in the `audit` job
  (`.github/workflows/ci.yml:1534`), which is informational and does **not** gate
  a merge. So a stale twin is caught before merge - and costs a full CI round
  trip plus the diagnosis, which is the reason to run the three at the desk
  first. **This bullet used to end "Neither is run by a workflow", quoting
  `docs/AUDIT-2026-10-11-IS-MAIN-COHERENT.md` section 1; that was true when the
  audit measured it, and `df9ae3d9` ("ci: run the five checkers that existed and
  no workflow ran") made it false the same week. Corrected 2026-10-13.**

  **Why the beside-files are spelled out here, measured 2026-10-13.** PR #390
  added `rapidocr` to `backend/requirements.lock` and not to
  `jarvis-backend/requirements.lock`. The rule as it used to read named
  `backend/<file>` and was read as being about modules;
  `tools/check_stale_twins.py` compared the shipped modules only; the author's
  local run was green, "all 191 shipped modules match". CI went red on two jobs
  at once - `backend` and `audit` - on
  `FAIL ... these differ (or are absent): requirements.lock`, the line
  `backend/test_base_regeneration.py` prints. One missing line reached both
  jobs through the claims register: `tools/check_claims.py` runs every suite a
  `test:` row names (row D11 is this one), the `audit` job runs that checker
  directly, and the required `backend` job runs it through
  `backend/test_claims.py`, which asserts it exits 0. **A local check that
  passes while CI fails is the expensive case** - it costs the pushed run, the
  diagnosis and a second push, for a one-line omission - so the beside-files are
  named here rather than left to be inferred from `backend/<file>`.
  `tools/check_stale_twins.py` compares them now too, so it is caught in a
  second at the desk instead.
- The same day's owner decision - **the phone may raise a spending limit with its
  own fingerprint** - is recorded in `docs/DECISIONS.md` (search it for "the phone
  may raise the limit too"), not in this file, and is deliberately not repeated here.
  **This pointer used to read "recorded above under 'Amended by the owner on
  2026-10-11'" - a heading that has never existed in this file.** The dated decisions
  were moved out to `docs/DECISIONS.md` on 2026-10-12, and this one moved with them
  without the pointer being corrected; fixed 2026-10-13.

**`audit` and `python-advisories` are informational. SEVEN required checks are what
gate a merge** - `rust`, `frontend`, `backend`, `backend-windows`,
`credential-manager`, `powershell-5` and `phone-unit-tests` - measured 2026-10-27
from the ruleset itself (id `24677804`, name "protect", enforcement `active`, no
bypass actors; `gh api repos/darknight11ish/Epic-Jarvis/rulesets/24677804`).
**The count was six until 2026-10-25 22:43:29 -0700**: the ruleset's own history
shows `phone-unit-tests` added then (`.../rulesets/24677804/history/54742523`). One
exception belongs on the record rather than hidden: for about two minutes on
2026-10-11 the ruleset also required a `build` job (history versions `52797553` then
`52797672`), which is the job `ci.yml` already describes beside `phone-unit-tests`.
Apart from that window, six was the count back to at least 2026-10-07. The job landed
earlier, at `eaa099d23`
(2026-10-11 22:26:36 -0700) and was simply not required yet. **Keep the dated
evidence dated, not current:** a direct push to `main` was refused with ***"6 of 6
required status checks are expected."***, and five merged PRs (#312, #314, #315,
#317, #318) each had the then-six green **while `audit` was red**. At seven, #899
proved the same half again: merged 2026-10-27 17:07:20Z as `aaad48540` with all
seven required checks green and `audit` red. So **a red `audit` is a signal to fix
`main`'s own state - never a reason to hold a PR.** The cost of not knowing this was
hours of holding mergeable work, which is why it is written here rather than left to
be inferred.

## Appending to a shared file: put it at the end, and keep both when two PRs cross

**The owner's rule, 2026-10-13.** Some files in this repo grow by having a new line,
row or block **added at the end**, and every pull request that writes to them writes
there. Two such PRs therefore change the same place **by construction** - the two
sides do not disagree about anything, they simply both appended - and git cannot
merge that on its own. The rule for all of them:

- **Add the new entry at the very end, and nowhere else.** Do not insert it among
  the other entries, and do not reorganise the file to make room.
- **When the two sides cross, keep both**, and touch neither side's words. In a
  dated file the older date goes first and the newer one after it, which is the
  order the file already keeps; nothing is dropped to make the merge smaller.
- **Then check that nothing was lost**, which is one command - `git diff
  --diff-filter=D --name-only` over those files prints **nothing**, because a
  conflict that is only two appends must add lines and remove none. Push the
  merge, and the PR's checks start.

**And the why.** A conflicted pull request gets **no CI at all**: GitHub builds no
`pull_request` run while a conflict is open, so the PR cannot be tested until
somebody clears it. The rule on `docs/README.md` above is this same race one file
over; this is the one PR #386 hit, and #386 is where to look for how it reads:

- The re-merge `6fda2b29` (2026-10-13, PR #386) says it in one line: *"One conflict,
  in docs/DECISIONS.md: both sides appended a dated entry at the end of the file.
  Both are kept, in file order"* - this branch's Tauri entry first, then main's
  DEF-008 entry, both `2026-10-13`. Nothing was lost, and the merge says which side
  contributed what: the branch's entry is **+72 lines, 0 deleted**, main's is
  **+20, 0 deleted**. The two sides were `0cbfbdfc` (the Tauri stack entry) and
  `042ad747` (a fired reminder can be deleted), and neither touched the other's half.
- **The two rescue PRs are the cost written large.** #369 and #371, opened
  2026-10-13 07:03 and closed that evening, were `CONFLICTING` the whole time and
  **not one workflow run ever happened for either** - zero runs against each head
  commit, and no `refs/pull/<n>/merge` ref was ever created. Checked here, not
  assumed: `git ls-remote origin "refs/pull/369/*"` lists only `refs/pull/369/head`.
  A PR nobody can test is a PR nobody can land.
- **One resolution each, before the checks can start.** The longest check in CI,
  `frontend`, is about **62 minutes** (61m32s on run 38491853470 and 61m52s on
  38496601036, both measured). So every crossing is a 62-minute delay **on top of**
  the wait for somebody to notice - and the noticing is the hard part, because the
  end of a 2,129-line, 142 KB file is exactly where a conflict is least visible.

**The files this covers, and the ones it does not.** The same shape - a new entry
appended at the end by whoever has one, so two such PRs always meet - is in:

- `docs/DECISIONS.md`, the dated record of the owner's decisions. **Since
  2026-10-28 a new decision is written as a `decisions.d/` fragment instead** (the
  paragraph below); the file itself is now written only by that roll, and its old
  entries stay exactly where they are. The append-and-keep-both rule still applies
  to any hand edit that does reach it.
- `docs/CLAIMS.tsv`, one row per claim, appended by every PR that adds one;
- `docs/defect-register.tsv` with `docs/DEFECT-REGISTER.md`, the register agents
  claim defects in. Its rows are **claimed rather than appended** - the `owner`
  column is the whole point - so two agents still meet there, and its two files must
  still agree about which defects are open. `tools/check_defect_register.py` is the
  checker for that, and it runs in the `audit` job.

Two neighbours look like this race and are **not** it, so nothing is done to them:

- `plugins/registry.json` and `plugins/README.md` are **generated** by
  `tools/gen_plugin_catalogue.py`, from the patch stack in `apply-patches.ps1`.
  A PR that adds a patch regenerates them instead of typing in them, and the
  generator is **deterministic** - run it twice on one tree and the 50 files come
  out byte-identical, and it reproduces the committed tree exactly. So the answer
  there is "run the tool", not "keep both", and a patch-adding PR was already going
  to meet every other one in the patch stack itself.
- The two figures at the top of `docs/README.md` are the previous section's race,
  and that one already has its rule: **do not regenerate the size, bump the count.**
  Hand-typing a number the generator would write is the mistake there, and the file
  it fights over is a different one.

`CHANGELOG.md` used to be appended at the tail too, and `6fda2b29` records it
merging on its own with both entries intact - but **it is no longer appended by
pull requests at all (2026-10-23).** It was the worst crossing of the set: every
PR that had a user-visible change wrote at the same top line, so two such PRs
always conflicted, every merge to `main` dirtied the rest, and each conflict
cost a fresh ~71-minute `frontend` run (one night lost six of them). The rule
now, and it is the one to follow:

- **A pull request writes ONE file under `changelog.d/`** - named
  `YYYY-MM-DD-<slug>.md`, its whole content ONE markdown bullet with a bold
  title (the same text that used to go into `CHANGELOG.md`) - and **never edits
  `CHANGELOG.md`**. `changelog.d/README.md` says this in full.
- **The roll is deliberate, never automatic.** On a quiet `main`, run
  `py -3 tools/roll_changelog.py` (or `--dry-run` first); it inserts the
  bullets newest first under *Not in a numbered version yet*, keeps every
  existing entry, and removes the fragment files. Open ONE pull request with
  the roll and nothing else in it - the same shape as the periodic docs size
  refresh - **unless it rides the combined
  `chore/records-and-generated-refresh` chore below (Gemini's ruling 3,
  2026-11-21), which is the only exception.**
- **`py -3 tools/roll_changelog.py --check`** validates every fragment's name
  and shape and that the heading still exists; it deliberately does not require
  fragments to be rolled yet. `backend/test_roll_changelog.py` proves the roll
  (newest first, no lost bullet, idempotent, dry-run writes nothing).
- **Do not hand-edit `CHANGELOG.md` in a feature PR** - a hand edit reintroduces
  exactly the race this replaced.

`docs/DECISIONS.md` followed `CHANGELOG.md` into the fragment pattern on
**2026-10-28** (Gemini's ruling Q8), so the record is no longer hand-appended
either. Same shape, with the one difference that matters:

- **A pull request records ONE decision as ONE file under `decisions.d/`** -
  named `YYYY-MM-DD-<slug>.md`, its whole content ONE dated bullet
  (`- **YYYY-MM-DD — Title:** prose ...`, the prose that used to be appended) -
  and **never edits `docs/DECISIONS.md`**. The date in the name must agree with
  the date in the bullet; the file's own README says this in full.
- **The roll is deliberate, never automatic.** On a quiet `main`, run
  `py -3 tools/roll_decisions.py` (or `--dry-run` first). It appends the bullets
  at the **end** of the record and in **date order** - that file is chronological
  oldest-first, so it is not `CHANGELOG.md`'s newest-first - keeps every existing
  entry, re-anchors any `docs/CLAIMS.tsv` source that cited a fragment, and
  removes the fragment files. Open ONE pull request with the roll and nothing
  else in it - **unless it rides the combined
  `chore/records-and-generated-refresh` chore below (Gemini's ruling 3,
  2026-11-21), which is the only exception.** No workflow runs it, and a
  feature PR must not.
- **`py -3 tools/roll_decisions.py --check`** validates every fragment's name, its
  bullet shape, that the date in the name matches the date in the bullet, and
  that the anchor heading is still at the end of the record; it deliberately does
  not require the fragments to have been rolled yet.
  `backend/test_roll_decisions.py` proves the roll, and that two PRs adding
  different fragments change no file in common.
- **The record itself is untouched.** No old entry is reworded, moved or removed;
  a decision already written in `docs/DECISIONS.md` stays exactly where it is.

**Gemini's ruling 3 (2026-11-21): the records and the generated files may be
ONE chore pull request.** The two rolls and the three generated refreshes are
all deterministic scripts writing files no person hand-edits, and each separate
pull request pays the same roughly one-hour CI cycle (`frontend` was measured at
about 61-71 minutes). So the "ONE pull request with the roll and nothing else"
wording above is **superseded for this combined chore, and for nothing else**: a
branch named `chore/records-and-generated-refresh` may run BOTH rolls AND the
generated refreshes in one pull request. Its limits are the rule:

- **Records and generated files only, nothing hand-written else.** The PR may
  carry `CHANGELOG.md`, `docs/DECISIONS.md`, the two self-code map files
  (`backend/jarvis-self-code.json`, `jarvis-backend/jarvis-self-code.json`),
  the two recent-changes modules (`backend/jarvis_recent_changes.py`,
  `jarvis-backend/jarvis_recent_changes.py`), `docs/README.md`, and the
  fragment files the rolls remove. No feature work, no code, no hand-written
  docs page, no `docs/CLAIMS.tsv` row and no defect row - a hand-written change
  keeps its own pull request.
- **The exact commands, in this order**, on a quiet `main`:
  `py -3 tools/roll_changelog.py`, then `py -3 tools/roll_decisions.py`, then
  `py -3 tools/gen_recent_changes.py`, `py -3 tools/gen_self_code_map.py`,
  `py -3 tools/gen_docs_map.py`.
- **The rolls and the recent-changes module are committed before the map is
  taken.** `tools/gen_self_code_map.py` refuses to WRITE while another tracked
  file is dirty, because the map records the commit it was built from and its
  file lists come from the index: on a dirty tree it would describe a commit
  that never had those files. So commit the rolls first, then
  `gen_recent_changes.py`, then run the map on that clean tree, then commit it
  with the docs-map refresh.
- **What does not change.** The race reasoning in this section is untouched:
  a feature PR still writes only its own `changelog.d/` and `decisions.d/`
  fragments and still never runs a roll or a generator, `docs/CLAIMS.tsv` and
  the defect register are still hand-written and still keep the
  append-and-keep-both rule, and the docs size is still left stale by a feature
  PR (only the count is bumped by hand).

The three files above (`docs/CLAIMS.tsv` and the defect register's two) keep the
append-and-keep-both rule; they are now the only ones written by hand in a PR.
