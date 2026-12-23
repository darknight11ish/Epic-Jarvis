# Chat abilities in Atlas Live (2026-12-22)

**How to read this.** A Live sentence is sent to the same PC route as a typed one (`/api/chat`, marked `voice` and `live`), so the quick answers (`backend/jarvis_quick.py`) and the model's tools are the same set. Phone Live and desktop Live use the app's own chat sender (`ChatSession.send`, `main.js`), so the same follow-on actions run. **"Same" here means by reading the code, not tried by voice on a device.**

## Differences that are on purpose

| What | In Live | Where in code |
|---|---|---|
| Answers | Short, spoken, no lists or symbols | `jarvis_agent.SPOKEN_NOTE`, `jarvis_live.MODEL_NOTE` |
| Yes / no | Never approves a card | cards are tapped; `jarvis_quick` decision words |
| "Stop" | Stops the talking only; "stop everything" stops work | `jarvis_quick._live_hush` |
| Long reports | "What's new", self-review and homework give a shorter version | `jarvis_quick` `live=` |
| Words for someone else | Ignored, not kept | `jarvis_live.SIDE_TALK_MARK` |
| Tools shown to the model | Never fewer than typed chat | `jarvis_live.live_tool_limit` |
| "Open <app>" on the phone | Opens on the phone, after the card | `jarvis_agent.phone_open_question` |

## Differences that are gaps or limits

| What | Gap |
|---|---|
| Buttons under an answer (offered choices, Undo, cloud second look, sources) | Not drawn on the phone's Live screen; they are in the chat thread. The Live screen has its own tap chips for a question. Undo also works by saying it. |
| Attach a file or picture, paste | Chat only. Phone Share has "Talk about this in Live" for text. |
| Phone stream mode (`[live] stream`, off by default) | Answers over the stream do not run the app's follow-on actions, and send no chat id (`jarvis_live_turn.py`). Fix before turning it on. |

## Every feature (192)

### Needs a tap

| Feature | Why |
|---|---|
| `approvals` | Cards are tapped. Live says a card is waiting and pauses; a spoken yes approves nothing. |
| `cloud-escalation` | The 'second look' offer is a button under the answer in the chat, not on the Live screen. |
| `captcha-handoff` | Solving it is done by hand on the phone. |

### Needs a file, a photo or the screen

| Feature | Why |
|---|---|
| `document-from-phone` | You pick the file. |
| `import-chats` | You pick the export file. |
| `notion-import` | You pick the export file. |
| `picture-conversion` | You pick the pictures. |
| `photo-reminder` | You attach the photo. |
| `prompt-coach` | It checks text in the typing box; Live has no box. |
| `notes-editor` | Editing happens on screen. |
| `voice-training` | Recording is done on its own screen. |

### Not in Live, or replaced by it

| Feature | Why |
|---|---|
| `talk-to-type` | Waits while Live is on. |
| `talk-button` | Live replaces it (no button needed). |
| `wake-word` | Not needed inside Live; it starts Live. |
| `live-camera` | Built but switched off until the photo test passes. |
| `private-chat` | A chip in the desktop window; not switchable by voice. Not checked whether Live started from a private chat stays private. |

### Same route as typed chat (176)

Asking by voice reaches the same answer or card. Where a feature is really a screen or a setting, Live can do exactly what typing can do (ask about it, change it, or open it), no more.

- **Talking:** `typing`, `read-aloud`, `spoken-style`, `voice-check`, `custom-voices`, `manner`, `write-like-me`, `anti-slop`, `interrupt`, `live`, `live-extras`, `chat-thread`, `chat-fullness`, `temporary-chat`, `history-search`, `briefing`, `coming-up`, `reminder-asks`, `routines`, `today`, `widgets`, `jobs`, `now`, `attention-budget`, `focus`, `media-transport`
- **Memory:** `memory-tab`, `memory-saved`, `memory-waiting`, `memory-known (PC only)`, `memory-people (phone only)`, `people-dossier`, `pinned-facts`, `between-us`, `topics`, `memory-learning`, `smart-memory`, `wiki`, `deep-questions`, `memory-as-of`, `history`, `search-everywhere`, `chat-tags`, `forget-range`, `galaxy`, `media-read`, `places`
- **Screen and pictures:** `look-at-this`, `watch-with-me`, `show-where (PC only)`, `picture-mode`, `quiz`, `pictures`, `search-audio-video (PC only)`
- **Notes and files:** `decks`, `notes-write`, `folders`, `documents`, `tutorials`, `pc-help`, `web-search`, `browser-engine`, `github-watchlist`, `connected-github`, `chatbot`, `support`, `projects`, `goals`, `progress`, `file-from-pc`, `vault-organizer (PC only)`
- **Money and health:** `spending`, `retirement`, `chatbot-money`, `sensitive-facts`, `crisis-help`, `parking`, `price-radar`, `habit-checkins`, `mood-log`, `trackers`, `workout-coach`, `product-check (PC only)`
- **Home:** `home-status`, `lights`, `locks`, `calendar (PC only)`, `jarvis-calendar`, `weather-sky`, `email-read`, `email-send`, `email-drafts`, `inbox-tidy`, `news-and-page-watches`
- **Phone:** `connection`, `devices`, `phone-notifications (phone only)`, `phone-watch (phone only)`, `phone-settings-backup (phone only)`, `phone-floating`, `phone-pip (phone only)`, `phone-tiles (phone only)`, `phone-screen-rate (phone only)`, `also-on-phone`, `find-phone`, `phone-limits (phone only)`, `phone-apps`, `call-recording`
- **The PC itself:** `appearance`, `crash-notes (PC only)`, `faces`, `animal-options`, `first-run (PC only)`, `setup-questionnaire`, `menu-visibility`, `shortcuts (PC only)`, `models`, `compute`, `skills`, `model-memory (PC only)`, `notifications`, `start-jarvis (PC only)`, `work-tab`, `job-list`, `hardware`, `focus-presets`, `second-card`, `big-model`, `updates`, `tool-updates (PC only)`, `settings-file (PC only)`, `backend-supports`, `about`, `hud-window (PC only)`, `backup`, `accounts (PC only)`, `reach`, `undo`, `past-approvals`, `limits`, `settings-by-asking`, `start-the-model-lane`, `restart-the-model-lane`, `clipboard-time-machine (PC only)`, `file-history`, `reminder-actions`, `thinking-levels`, `calculator`, `open-programs`, `github-research`, `computer-control`, `hands-off (PC only)`, `browser-control`, `shell-commands`, `read-web-page`, `reverse-engineering`, `android-builder`, `docker-containers (PC only)`, `model-knowledge`, `voicestudio (PC only)`, `wifi-auto-reconnect (PC only)`, `creator-mode (PC only)`
- **Safety:** `what-asks-first`, `app-lock`, `stale-link`, `stop-everything`, `trust`, `rush-latch`, `outside-text`, `settings-entry`, `data-sandbox`, `protected-items`, `propose-plan`, `card-summary`, `receipts`, `plugin-switch`
