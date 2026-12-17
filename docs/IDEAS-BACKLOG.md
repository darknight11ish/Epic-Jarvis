# Ideas backlog

Everything Mark has asked for or raised that is not finished, plus other planned
work found in the repository. **Checked 2026-12-16** against `main` at
`b77435a86` and the open pull requests. Pull requests were being fixed and merged
while this was written, so follow the link for the latest state.

A second list with the same ideas, one file each, is being built into Atlas
itself on the branch
[`claude/atlas-roadmap`](https://github.com/darknight11ish/Epic-Jarvis/tree/claude/atlas-roadmap)
(`docs/roadmap/`, when pushed).

Words used here: a **PR** (pull request) is a change waiting on GitHub to be
added to `main`, the official copy. **Draft** means not marked ready yet.

Status words: **Not started** · **Designed** (written down, no code) ·
**Partly built** · **Waiting** (built, in an open PR) · **Done**.

## Contents

- [Chat and voice](#chat-and-voice)
- [Atlas explaining itself and fixing problems](#atlas-explaining-itself-and-fixing-problems)
- [Tools, skills and models](#tools-skills-and-models)
- [Jobs, research and daily life](#jobs-research-and-daily-life)
- [Friend handoff and choices waiting on Mark](#friend-handoff-and-choices-waiting-on-mark)
- [Planned in older documents](#planned-in-older-documents)
- [Other open pull requests](#other-open-pull-requests)

## Chat and voice

### Carry one message into a new chat or Atlas Live
- **Asked:** like Gemini's "Talk about this with Gemini Live": take one message into a fresh chat, or talk about it out loud.
- **Stands:** Partly built. The phone's Share menu has "Talk about this in Live" for text from *other* apps. No button under Atlas's own answers; nothing on the PC.
- **Open:** should the button start a new chat, open Live, or offer both?

### Continue from another AI's shared conversation link
- **Asked:** paste a shared link and carry on in Atlas.
- **Stands:** Waiting, [PR #2166](https://github.com/darknight11ish/Epic-Jarvis/pull/2166).

### Smarter chat count, fewer stray chats
- **Asked:** fewer little leftover chats, with no mindless merging.
- **Stands:** Waiting (draft), [PR #2175](https://github.com/darknight11ish/Epic-Jarvis/pull/2175). Rename and merge chats with Undo is [PR #2041](https://github.com/darknight11ish/Epic-Jarvis/pull/2041).

### Pinned messages: open decisions
- **Asked:** pin messages and see all pins in one list.
- **Stands:** Waiting, [PR #2173](https://github.com/darknight11ish/Epic-Jarvis/pull/2173) (has conflicts with `main`).
- **Open:** pins in cloud or temporary chats? what happens to pins after a chat is deleted? is 200 the right limit?

### Quick phrases without the wake word
- **Asked:** Google-style "Stop" and "Snooze" for alarms, and answer, decline or silence calls.
- **Stands:** Partly built. "Stop" for a ringing alarm: [PR #2164](https://github.com/darknight11ish/Epic-Jarvis/pull/2164) (draft, off by default). A bare "stop" also ends running work: [PR #2167](https://github.com/darknight11ish/Epic-Jarvis/pull/2167) (draft). Snooze without the wake word and call handling: not started (snooze by typing or with "Hey Atlas" already works).

### "Wait" and "Go on" voice words
- **Asked:** pause and resume an answer by voice.
- **Stands:** Partly built. The trainer can train both words, work in progress on [`claude/voice-wait-goon-training`](https://github.com/darknight11ish/Epic-Jarvis/tree/claude/voice-wait-goon-training) (no PR). Needs sherpa-onnx (the speech library) 1.13.8.

### Read an article aloud without ads or filler
- **Stands:** Waiting, [PR #2165](https://github.com/darknight11ish/Epic-Jarvis/pull/2165) cleans the page; the normal read-aloud reads it.

### Notification digest in Atlas Live
- **Asked:** hear what came in while talking in Live. Held until the voice field test ended, which it now has.
- **Stands:** The chat digest is Waiting, [PR #2104](https://github.com/darknight11ish/Epic-Jarvis/pull/2104). The Live part is not started.

### Review waiting memory cards in chat
- **Stands:** Not started. Waiting facts are approved on the apps' memory screens. Approval in bulk is never allowed.
- **Open:** show them one at a time as cards, or only list them and open the screen?

## Atlas explaining itself and fixing problems

### Atlas explains its recent changes, with a built-in changelog
- **Asked:** what changed lately and how it affects chats, tools and project flow; a changelog with a desktop / Android filter that can be discussed in chat.
- **Stands:** Partly built. "What changed in your last update?" answers in chat, and both apps show "What's new in Atlas". Missing: the desktop / Android filter, and explaining what a change means for how Mark works. Related: [PR #2149](https://github.com/darknight11ish/Epic-Jarvis/pull/2149) (what Atlas learned this week).

### Self-debugging: "why did that fail?"
- **Asked:** plain-words reasons with fixes (for example "why is your update failing?"), and a list of questions he can ask.
- **Stands:** Not started. Atlas has a self-test and can say whether both halves of an update match, but it does not read its logs and explain a failure.
- **Questions it should answer:** Why did my update fail? Why did that tool not run? Why was that answer slow? Why can't the phone reach the PC? Why didn't "Hey Atlas" wake up? What did you try, and what stopped you?

### Update failure on Dec 16 ("a ready plug-in could not be added")
- **Stands:** Done. The updater read the word "skip" in a plug-in's description as a failed step; fixed by [PR #2185](https://github.com/darknight11ish/Epic-Jarvis/pull/2185), merged. The PC's installed version file reads 0.2.918. The update status file still shows an older failed run from 09:28 ("an update is already running"); it was not investigated.

### Old update backup folders piling up
- **Asked:** clean up the `_jarvis-deploy-backup-tool-*` folders (120 then; **127** counted on the PC on Dec 16).
- **Stands:** Not started. The storage check can list them; nothing removes them.
- **Open:** keep how many (suggested: newest 3), and a card each time or a standing setting? Deleting cannot be undone.

## Tools, skills and models

### Gemini-style tools with a clean screen
- **Asked:** tools like Gemini's, shown cleanly. **To do: compare with Gemini's current tool list** (the screenshots are not stored here; a written description is on the roadmap branch).
- **Stands:** Not started as one screen. Skills, plug-ins and connected accounts are listed separately in Settings.
- **Open:** which matters most: a tabbed tools page, more connectors, or one-tap answer styles? Anything that sends Mark's text to an outside service needs its own approval card.

### Effort levels / presets on local models
- **Asked:** what Atlas does today, and whether it matters on his hardware.
- **Stands:** Built: Settings has Thinking levels (Off, Quick, Deep, Auto) per running model, "think harder" works in chat, and voice stays quick. Not done: a measurement of whether more thinking is worth the wait on these three cards, and Auto is untested with the tool exam.

### Long-conversation speed test (8k, 16k, 32k, near full)
- **Stands:** Partly done. The new models were run up to 64k on Dec 15: [`results/2026-12-15-new-model-benchmarks`](https://github.com/darknight11ish/Epic-Jarvis/tree/results/2026-12-15-new-model-benchmarks) (no PR). The test's bug with "thinking" models was fixed by [PR #2184](https://github.com/darknight11ish/Epic-Jarvis/pull/2184), merged. Two newer improvements (ten test areas, only sizes that fit this PC) are on [`claude/thorough-benchmark`](https://github.com/darknight11ish/Epic-Jarvis/tree/claude/thorough-benchmark), not merged, no PR.
- **To do:** run the everyday model at 8k, 16k, 32k and near full.

### Research on new AI releases
- **Stands:** Done by hand (the Dec 15 downloads and benchmarks). Atlas does not watch for releases itself.

### Tool picker limit (`MAX_STICKY_TOOLS = 9`)
- **Asked:** raise it, so a long chat keeps more tools.
- **Stands:** Not started. Still 9 in `backend/jarvis_agent.py`. Related: [PR #2109](https://github.com/darknight11ish/Epic-Jarvis/pull/2109) (shorter tool list switch).
- **Open:** what number? More tools means slower replies, so measure first.

### Picture and screenshot analysis
- **Stands:** Waiting (draft, conflicts), [PR #2176](https://github.com/darknight11ish/Epic-Jarvis/pull/2176): zoom into a screenshot and find things on it.

### Private local-only plug-ins and skills
- **Asked:** his own add-ons, backed up, never on GitHub.
- **Stands:** Waiting (draft), [PR #2177](https://github.com/darknight11ish/Epic-Jarvis/pull/2177).
- **Open:** turn one on with the normal install card (as built) or a one-tap **Private** button?

### Hermes / OpenClaw instruction-only skills
- **Stands:** Waiting (draft), [PR #2178](https://github.com/darknight11ish/Epic-Jarvis/pull/2178). ClawHub has had many malicious skills, so every install keeps its safety scan and card.

## Jobs, research and daily life

### Temporary trusted pass
- **Asked:** for example "for the next hour, no cards for PR review on epic-jarvis".
- **Stands:** Designed ([PLAN-CARD-AND-TRUSTED-MODE.md](PLAN-CARD-AND-TRUSTED-MODE.md)). The grant engine (`jarvis_grants.py`) exists but is not connected to the gate that asks for approval. The PR worker ([PR #2171](https://github.com/darknight11ish/Epic-Jarvis/pull/2171)) is another route.
- **Open:** a time limit on the PR worker, or full trusted mode as designed?

### Job card showing progress for background jobs
- **Stands:** Waiting: [PR #2162](https://github.com/darknight11ish/Epic-Jarvis/pull/2162) and [PR #2170](https://github.com/darknight11ish/Epic-Jarvis/pull/2170) (draft, also estimates and a Recent list).

### Overnight research ("tonight, research X")
- **Stands:** Waiting (draft, conflicts), [PR #2169](https://github.com/darknight11ish/Epic-Jarvis/pull/2169).
- **Open:** should the summary of GitHub issues stay on the PC only?

### Price tracking across sources
- **Stands:** Waiting (draft), [PR #2172](https://github.com/darknight11ish/Epic-Jarvis/pull/2172). Flight prices have a design: [DESIGN-PRICE-RADAR.md](DESIGN-PRICE-RADAR.md).

### Shopping list ("shop for X")
- **Asked:** on top of `main`'s deep research, reusing the shopping parts of closed [PR #2126](https://github.com/darknight11ish/Epic-Jarvis/pull/2126).
- **Stands:** Not started. The parts to copy are on [`feat/deep-research`](https://github.com/darknight11ish/Epic-Jarvis/tree/feat/deep-research).

### Exportable checklists, like Gemini's
- **Stands:** Not started. Lists and to-dos exist in the apps with no export.
- **Open:** plain text, or a file the phone can share?

## Friend handoff and choices waiting on Mark

### A document for a friend's Claude
- **Asked:** one shared status document with work in progress and planned work.
- **Stands:** Done as a first version: [HANDOFF-2026-12-15.md](HANDOFF-2026-12-15.md) (working rules and open choices). This backlog is the newer list of ideas.

### Choices still unanswered (from the handoff)
- Model auto-pick: merge as built or hold ([PR #2124](https://github.com/darknight11ish/Epic-Jarvis/pull/2124)).
- May Atlas change an existing test in its own repository if a card shows the exact change? ([PR #2154](https://github.com/darknight11ish/Epic-Jarvis/pull/2154))
- Auto-update extras (A1-A4) and what the phone's "update Atlas" updates (B1-B3).
- New-user setup (1-5).
- Phone Home layout (1A-1C, 2A-2B).
- Read-only GitHub approval: A or B.
- Approval look default ([PR #2134](https://github.com/darknight11ish/Epic-Jarvis/pull/2134)) and the phone speech model files ([PR #2138](https://github.com/darknight11ish/Epic-Jarvis/pull/2138)).
- Phone usage-access help (2A or 2B), project management review (A or B), and copy-a-chat, a tool guide, tool on/off suggestions, a data-broker removal check.

### Paused builds and a known bug (from the handoff)
- Early answer start in Live, adaptive option 5, GPU voice timing, floating Live bubble and PC orb, PC picture-in-picture on the phone, Android side panel with a live preview of PC tasks, writing-style comparison. ("Ask before big tasks" is now [PR #2180](https://github.com/darknight11ish/Epic-Jarvis/pull/2180) and the floating icon [PR #2179](https://github.com/darknight11ish/Epic-Jarvis/pull/2179).)
- Atlas sometimes names pull request numbers it never looked up, and tool answers can be very slow.
- Approving an update card with the phone's fingerprint did not start the desktop update (seen Dec 13; not re-tested).
- Field tests still to run: see the handoff.

## Planned in older documents

| Idea | Stands | Where |
|---|---|---|
| Atlas writes app code itself (B2) and runs commands (C) | Designed; the backend half of Apps in Projects is built. It waited for the 12 GB card, which is now installed | [APPS-IN-PROJECTS-DESIGN.md](APPS-IN-PROJECTS-DESIGN.md) |
| Car mode on the phone | Designed | [CAR-MODE-DESIGN.md](CAR-MODE-DESIGN.md) |
| Cloud second opinion that never gets private details | Designed | [CLOUD-BRAIN-DESIGN.md](CLOUD-BRAIN-DESIGN.md) |
| Learning tab: what you have not been taught yet | Designed | [EDUCATION-TAB-DESIGN.md](EDUCATION-TAB-DESIGN.md) |
| One plug-in for Atlas and DeepSeek Harness | Designed | [DSH-PLUGIN-BRIDGE-DESIGN.md](DSH-PLUGIN-BRIDGE-DESIGN.md) |
| Several phone taps from one plan card | Designed | [PHONE-PLAN-DESIGN.md](PHONE-PLAN-DESIGN.md) |
| Signed, typed jobs from the phone | Designed | [DESIGN-5C-SIGNED-TYPED-PHONE-JOBS.md](DESIGN-5C-SIGNED-TYPED-PHONE-JOBS.md) |
| Pair a phone again after reinstall with only a PC yes | Designed; needs Mark's answer (section 4) | [PAIR-REPAIR-DESIGN.md](PAIR-REPAIR-DESIGN.md) |
| Adaptive memory | Designed; the design says do not build it yet | [ADAPTIVE-MEMORY-DESIGN.md](ADAPTIVE-MEMORY-DESIGN.md) |
| Phone live voice over one stream; talking over Atlas | Designed | [DESIGN-PHONE-LIVE-STREAM.md](DESIGN-PHONE-LIVE-STREAM.md), [DESIGN-VOICE-BARGE-IN.md](DESIGN-VOICE-BARGE-IN.md) |
| Encrypt the remaining private files | Partly built (memory database encryption built, switch off) | [DESIGN-ENCRYPT-REMAINING-PRIVATE-FILES-2026-12-10.md](DESIGN-ENCRYPT-REMAINING-PRIVATE-FILES-2026-12-10.md) |
| More Docker integration | Partly built | [DOCKER-INTEGRATION-DESIGN.md](DOCKER-INTEGRATION-DESIGN.md) |
| Product research report screen and switch | Not started (the engine exists) | [DESIGN-PRODUCT-RESEARCH.md](DESIGN-PRODUCT-RESEARCH.md) section 6 |
| Draft designs: MCP bridge, skills system | Drafts | [designs/](designs/) |
| Changing Windows settings; a "Run Step" button for plans; published desktop updates; more Obsidian date formats | Listed as missing (not re-checked today) | [ARCHITECTURE.md](ARCHITECTURE.md) section 10 |
| Wave 22 leftovers (start-up preset row, bounded coding loop, model download card and others) | Open issue; its checkboxes were not re-checked | [issue #1473](https://github.com/darknight11ish/Epic-Jarvis/issues/1473) |

## Other open pull requests

Built and waiting, not covered above:
[#2021](https://github.com/darknight11ish/Epic-Jarvis/pull/2021) buttons inside answers ·
[#2096](https://github.com/darknight11ish/Epic-Jarvis/pull/2096) Live reads remembered answers ·
[#2098](https://github.com/darknight11ish/Epic-Jarvis/pull/2098) personality touches, match my style ·
[#2106](https://github.com/darknight11ish/Epic-Jarvis/pull/2106) routines ·
[#2107](https://github.com/darknight11ish/Epic-Jarvis/pull/2107) show me where to click ·
[#2148](https://github.com/darknight11ish/Epic-Jarvis/pull/2148) Live speed choices ·
[#2160](https://github.com/darknight11ish/Epic-Jarvis/pull/2160) change any setting by chat ·
[#2161](https://github.com/darknight11ish/Epic-Jarvis/pull/2161) new app icon ·
[#2168](https://github.com/darknight11ish/Epic-Jarvis/pull/2168) trackers card ·
[#2174](https://github.com/darknight11ish/Epic-Jarvis/pull/2174) send now on waiting messages ·
[#2182](https://github.com/darknight11ish/Epic-Jarvis/pull/2182) hide model server windows.

The full list is on [GitHub](https://github.com/darknight11ish/Epic-Jarvis/pulls).
