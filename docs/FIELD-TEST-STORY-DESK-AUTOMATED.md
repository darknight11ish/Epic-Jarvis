# Story desk: the tests that need no person

Hand this whole page to a Claude session that has this repository. It can run
every step alone and write the report at the end. Your own hands-on testing is
in [FIELD-TEST-STORY-DESK.md](FIELD-TEST-STORY-DESK.md); do this one first, so
you only spend your time on what a machine cannot judge.

## Instructions to the tester

- Change no code. Report only. Use made-up people and temporary folders, never
  the owner's real family folder.
- Each row ends as **PASS**, **FAIL**, **SKIPPED** (the tool was missing) or
  **NOT TESTABLE**. Skipped is never a pass. Quote the output for every FAIL.
- A stand-in model is used unless a step says otherwise. So these tests prove
  the parts are connected, **not that Atlas gives good writing advice**.
- Run from the top of the repository. Clear `JARVIS_BACKEND` first
  (PowerShell: `$env:JARVIS_BACKEND=$null`), or the installed copy is tested.

## 1. One story project, start to finish

```
python -B tools/story_desk_probe.py
```

Expected: every line in the first part says `ok` and the last line says
`no crashes or refused steps`. It chooses a folder, adds a person, checks that
recording is **refused before their yes**, records their yes, uploads audio,
writes and saves a page, runs the writing check and prints the tree.

Then check by hand in the output:

| Check | Expected |
|---|---|
| Files on disk | the recording under `recordings/`, the page under `writing/`, one notes file |
| Tree | stage above 0 once there is a page |
| "next step offered" | a plain sentence that fits what has been done so far |

## 2. What Atlas understands in chat

The second part of the same command prints how each sentence is handled.
`->code` is a fixed answer written by code. `->model` means the chat model
answers freely, so nothing guarantees what it says.

| Sentence | Expected today |
|---|---|
| what is / how do I use / open the story desk; what can you do with stories | `->code` |
| help me write my family stories | `->code`, points to the Story desk |
| how is Nana Rose's story coming along; check in every week; stop checking in | `->code` |
| can it record audio; record my grandpa; book cover; publish; where are my files; share | `->model` |

**Known limits. Report them again, but they are not new:**

- Atlas has **no chat tool** that does things on the Story desk. It can open the
  desk, explain it, and give or schedule check-ins. It cannot add a person,
  record, write a page or publish from chat.
- "start a new story project" is read as **open an app** called "new story
  project". That is a bad answer.
- "write my story for me" goes to the chat model, which may simply write it.
  The refusal to write for you lives inside the desk, not in ordinary chat.

Also try ten more wordings of your own (typos, "grandma" for a person saved as
"Nana", two people with the same first name). Any crash is a FAIL.

## 3. The desk's own rules (backend)

Run each; all must report no failures.

```
python -B backend/test_story_desk.py
python -B backend/test_story_people.py
python -B backend/test_story_cover.py
python -B backend/test_story_publish.py
python -B backend/test_story_checkin.py
python -B backend/test_transcripts.py
python -B backend/test_security_pc.py
python -B backend/test_first_use.py
python -B backend/test_rules.py
```

These cover: consent, "keep this out" passages, uploads that are cut off, pages
changed somewhere else, the refusal to write the story, family copies, the book
cover prompt, check-in timing, and Atlas not clicking in its own windows.

## 4. The computer screens

Needs Node. In `jarvis-desktop/`, run `npm ci` once, then:

```
node tests/stories-people.mjs
node tests/stories-write.mjs
node tests/story-tree.mjs
node tests/contrast.mjs
node tests/tokens.mjs
node tests/security.mjs
node tests/hud.mjs
```

These open the real pages in a hidden browser, with the real backend and a
stand-in for the Windows app. `hud.mjs` takes about seven minutes.

**Looking at it (no suite does this).** Write a temporary script beside the
tests, using `tests/uikit.mjs`, that opens each Story desk tab for a made-up
family and saves a picture, at a wide window and a narrow one. Look at every
picture and report: cut-off or overlapping text, a button whose purpose is not
clear, a screen with no next step, jargon, and any place the name "Jarvis"
shows. Delete the script afterwards.

## 5. The Windows program and the phone

| Check | How | Note |
|---|---|---|
| Rust builds and its tests pass | the one-line command in `CLAUDE.md`, "Running the tests" | Windows PC only |
| Phone app builds, unit tests pass | in `jarvis-client/`: `.\gradlew.bat testDebugUnitTest --offline` | covers talking to the desk and the tree's shape |
| GitHub's checks | read the checks on the latest pull request or `main` | includes a virtual phone |

**NOT TESTABLE here:** no automated test opens the phone's Story desk screens.
The virtual-phone checks start the app but never visit them.

## 6. Running the project (what you would see)

| Check | Expected |
|---|---|
| `python -B tools/check_parity.py` | no undecided difference between computer and phone |
| `python -B tools/check_feature_list.py` | the in-app feature list matches in all copies |
| `python -B tools/check_docs_map.py` | the document count is right |
| `python -B backend/test_self_code.py` | every file belongs to a named part of Atlas |
| the changelog (`CHANGELOG.md` or `changelog.d/`) | describes the Story desk in plain words |
| `docs/JARVIS-API.md`, section 268 | lists the actions `DOS` in `jarvis_story_desk.py` and its helpers really accept |

## What no machine can tell you

Keep these for your own session: whether the advice is good and kind; whether
a real microphone, a real room and an older voice transcribe well; whether the
reading-aloud sounds right; whether your family finds the screens easy; and
whether a printed book looks the way you pictured it.

## Report to hand back

1. A table: section, PASS / FAIL / SKIPPED / NOT TESTABLE, one line each.
2. Each problem: what was done, what should happen, what happened, the output,
   and how bad it is (stops you / annoying / cosmetic).
3. The pictures from section 4.
4. The three things to fix before a family member sits down with it.
