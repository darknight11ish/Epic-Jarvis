# Field test: the phone's own AI options (2026-12-19)

**Status: NOT RUN.** Every row below is a check for the owner's real phone. None
has been driven yet, so none counts as a pass.

What it checks: the five on-phone model options the owner picked on 2026-12-18,
plus the older phone-with-the-PC-off rows that have never run on the phone.

| PR | What it adds | Rows |
| --- | --- | --- |
| #2206 | Recommended models with a one-tap download (LFM2.5 2.6B and 1.2B); the chat format read from the model file | R1-R7 |
| #2207 | While the PC is connected: key facts copied to the phone, quick answers when the PC is slow (both off by default) | K1-K9 |
| #2213 (after #2206) | Google's LiteRT-LM engine and Gemma 4 E2B | G1-G7 |
| #2216 | Free cloud when the PC is off, asked on a card every time | C1-C14 |
| merged since 2026-12-14 | Model from a link, phone tools, keeping messages for the PC, phone speech | B1-B5 (the older files) |

## Who runs this, and when

- A Claude Code session on the owner's PC, on **Sonnet 5.5** (the owner keeps
  Pro use small; field testing only runs there). It drives the phone over
  `adb` with the USB cable in.
- **Not at the same time as any other Atlas field test** (Live tests need the
  phone and the PC quiet, and loading a 2 GB model on the phone changes both).
- Only rows whose PR is **merged and installed**. Before starting, read
  `/mnt/project-files/atlas/version-ledger.md` and mark every row whose PR is
  not in the installed phone build `SKIPPED-NOT-MERGED`. Never repeat a row
  that already passed on an unchanged build (the owner's rule of 2026-12-14).
- The owner does three things himself, and the session asks him when it
  reaches them: making the free cloud accounts and keys (C3), pasting each key
  (C3), and any approval card on the PC.
- Phone app package: `com.jarvis.client`. Phone: OnePlus 10T (CPH2419,
  Snapdragon 8+ Gen 1, Adreno 730).

## 0. Before anything

| # | Do this | Pass | Measure | Result |
| --- | --- | --- | --- | --- |
| 0.1 | `adb shell dumpsys package com.jarvis.client \| grep versionName`; note the PC build from Atlas Settings, About | Both written down and matched against the version ledger | phone ___ / PC ___ | NOT RUN |
| 0.2 | `adb shell cat /proc/meminfo \| head -1` | The phone's RAM is known (decides which models fit) | MemTotal ___ kB (6, 8, 12 or 16 GB phone) | NOT RUN |
| 0.3 | `adb shell df -h /data` | At least 6 GB free (two LFM models and Gemma together are about 5 GB) | free ___ | NOT RUN |
| 0.4 | `adb shell dumpsys battery`; `adb shell dumpsys thermalservice \| head -20` | Baseline written down; battery above 60%, not hot | level ___ / temp ___ / thermal status ___ | NOT RUN |
| 0.5 | Start a log: `adb logcat -c && adb logcat -v time --pid=$(adb shell pidof com.jarvis.client) > phone-ai-$(date +%F).log` (restart it if the app restarts) | Log file grows | file ___ | NOT RUN |
| 0.6 | Snapshot the phone settings this run changes: Local AI on or off, models present, "Download only on Wi-Fi", key facts, quick answers, free cloud, which answers first | Written down, so cleanup can put them back | ___ | NOT RUN |

## R. Recommended models (#2206)

Before: Local AI switch on, phone on Wi-Fi.

| # | Do this | What should happen | Measure | Result |
| --- | --- | --- | --- | --- |
| R1 | Open Home, More, Local AI and find "Recommended models" | One row per model with its size and licence line. A model too big for this phone says so instead of offering Download. | rows shown ___ | NOT RUN |
| R2 | Tap Download on LFM2.5 1.2B (730 MB) | Size check, then progress, then "Its SHA-256 fingerprint matched", and the model appears in the list. Nothing starts before the tap. | minutes ___ | NOT RUN |
| R3 | Load it, ask "Hello, who are you?" | A plain answer, with no stray `<|im_start|>` or `<|im_end|>` text in it (the chat format came from the file) | first-word seconds ___ | NOT RUN |
| R4 | Run the speed test | A speed line in tokens per second and a memory line | tok/s ___ / memory ___ | NOT RUN |
| R5 | Repeat R2-R4 with LFM2.5 2.6B (1.6 GB), if R1 offered it | Same as above; slower than 1.2B | tok/s ___ / memory ___ | NOT RUN |
| R6 | Look at the Recommended plate again | Both downloaded models say they are already on this phone, with no Download button | ___ | NOT RUN |
| R7 | Ten questions in a row on the 2.6B model, then `dumpsys battery` and `dumpsys thermalservice` | Battery drop and heat written down (nobody has measured this on the 10T) | battery ___% / thermal ___ | NOT RUN |

## K. Help while the PC is connected (#2207)

| # | Do this | What should happen | Result |
| --- | --- | --- | --- |
| K1 | Look at "While your PC is connected" on Local AI | Both switches off | NOT RUN |
| K2 | Turn on "Keep my key facts on this phone" with the PC connected | Within a minute a count of kept facts shows (at most 20) | NOT RUN |
| K3 | Make the PC unreachable (turn off the mesh VPN app on the phone, Wi-Fi stays on) and ask a question one of the pinned facts answers | The phone's model answers using that fact, labelled as the phone's answer | NOT RUN |
| K4 | Turn key facts off | The count goes away; `adb shell run-as com.jarvis.client ls shared_prefs` shows no `local_ai_key_facts` value left with facts in it (debug builds only; otherwise skip) | NOT RUN |
| K5 | Turn on "Quick answers", PC connected, then ask a long question while the PC is busy (for example during a model load) | If the PC is slower than usual to start, a line starting "Quick answer from this phone while your PC works" shows, then the PC's own answer | NOT RUN |
| K6 | Turn on battery saver and repeat K5 | No quick answer (the phone rests when hot or on battery saver) | NOT RUN |
| K7 | Type "turn off quick answers", then "are quick answers on" | Said back in plain words; the switch moves | NOT RUN |
| K8 | Type "keep my key facts on the phone" | Switch on, said back | NOT RUN |
| K9 | Same as K7 in Atlas Live, spoken | Same result | NOT RUN |

## G. Google's engine and Gemma 4 (#2213)

| # | Do this | What should happen | Measure | Result |
| --- | --- | --- | --- | --- |
| G1 | On the PC, check what the new library added to the phone app: `apkanalyzer manifest permissions app.apk` (Android SDK command-line tools) on the installed APK and the one before it | No new permission, service or provider beyond the two optional `uses-native-library` lines. **Any other new line is a stop: report it.** | new lines ___ | NOT RUN |
| G2 | Recommended models: tap Download on Gemma 4 E2B (2.4 GB), on Wi-Fi | Same check and fingerprint as R2 | minutes ___ | NOT RUN |
| G3 | Load it and run the speed test | The engine line says "LiteRT-LM (graphics chip)" or "LiteRT-LM (processor)". Write down which: Google has not confirmed the Adreno 730. | engine ___ / tok/s ___ / memory ___ | NOT RUN |
| G4 | Ask three questions (a fact, a short list, a two-turn follow-up) | Sensible answers; the follow-up remembers the first turn | ___ | NOT RUN |
| G5 | Load an LFM model, then Gemma again, watching `adb shell dumpsys meminfo com.jarvis.client` | Memory falls back between loads: only one model is held | MB ___ / ___ | NOT RUN |
| G6 | Make the PC unreachable with Gemma loaded and ask a question from Home | The phone's fallback answers with Gemma, labelled as the phone's answer | NOT RUN |
| G7 | Same ten-question battery and heat check as R7 | Written down beside R7 | battery ___% / thermal ___ | NOT RUN |

## C. Free cloud when the PC is off (#2216)

The PC is made unreachable by turning off the mesh VPN app on the phone while
Wi-Fi stays on, so the internet still works.

| # | Do this | What should happen | Result |
| --- | --- | --- | --- |
| C1 | Look at "Free cloud when your PC is off" on Local AI | Off. No card ever shows while it is off (ask a question with the PC unreachable to check) | NOT RUN |
| C2 | Turn it on | The question "which should answer first?" shows with two explained answers. Pick "This phone's own model first". | NOT RUN |
| C3 | **The owner** makes free keys at console.groq.com/keys and cloud.cerebras.ai (OpenRouter optional) and pastes each in its box, then taps Save key | "Key saved on this phone, encrypted." The key box empties and the key is never shown again | NOT RUN |
| C4 | Local AI switch OFF, PC unreachable, ask "How long should I boil an egg?" | The chat says the card above the box asks first; the card names Groq and shows the question. Nothing is sent yet. | NOT RUN |
| C5 | Tap Send once | The waiting line becomes the answer, starting "(Answered by Groq's free cloud ... Not private ...)" | NOT RUN |
| C6 | Ask another question | The card shows again (Send once lasts one question) | NOT RUN |
| C7 | Tap Yes for this session, then ask a third question | No card; the answer comes straight away, labelled | NOT RUN |
| C8 | Ask "did Sam answer my email?" | No card. "This question looks private (it mentions email), so it stays on this phone" | NOT RUN |
| C9 | Turn the free cloud off and on again, ask a question | The card shows again (turning it off ended the session yes) | NOT RUN |
| C10 | Change "which first" to the free cloud, Local AI on with a model loaded, ask a question and tap No | Nothing is sent; the phone's own model answers instead | NOT RUN |
| C11 | Save a wrong Groq key (change one letter), ask and tap Send once | Groq refuses it, Cerebras answers. The Groq row says the key was refused last time. | NOT RUN |
| C12 | Turn the phone's Wi-Fi and mobile data off, ask, tap Send once | "The free cloud services didn't answer just now", and nothing crashes | NOT RUN |
| C13 | Type "is the free cloud on?", "turn off the free cloud" | Said back; the switch moves | NOT RUN |
| C14 | PC reachable again: ask any question | It goes to the PC as always; no card | NOT RUN |

## B. Older rows that have never run on the phone

Run each file's own rows, in this order, skipping what the version ledger says
is not installed. Record results in those files, not here.

| # | File | Rows |
| --- | --- | --- |
| B1 | `2026-12-14-phone-model-from-a-link.md` | D1-D11 (skip D1-D3 if R2 already proved the download path) |
| B2 | `2026-12-14-phone-tools-pc-off.md` | all |
| B3 | `2026-12-14-phone-keeps-messages-for-pc.md` | all |
| B4 | `2026-12-14-phone-speech-pc-off.md` | F1-F8 (the Moonshine rows need #2138 merged; otherwise only the Android-speech rows) |
| B5 | `2026-12-14-full-device-run.md` | H1-H6 |

## Cleanup

Put back every value from 0.6. Leave downloaded models on the phone unless the
owner says to remove them (they are large to fetch again). Turn the free cloud
off unless the owner wants it on. Keys stay unless he asks to remove them.

## Not known until this runs

How fast LFM2.5 and Gemma 4 E2B run on the Snapdragon 8+ Gen 1; whether its
Adreno 730 runs Google's engine on the graphics chip; how much battery and heat
ten answers cost; how often the free cloud services say "too many".
