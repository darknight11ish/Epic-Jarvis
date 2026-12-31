# Every way something leaves this PC - the inventory behind "What left this PC"

*Written 2026-12-21 for the owner's ask: a screen on both apps listing every outside
connection (when, which feature, which service, how big - never the content, never a
secret), "covering EVERY exit path". This is the inventory that came first. The cloud
egress gate (`backend/jarvis_egress_gate.py`) is one door in it, and it only DECIDES
whether a cloud call may go; it records nothing. The list the apps show comes from
`backend/jarvis_outside_log.py`.*

**Recording is off (2026-12-30).** Under the owner's rule - no logs unless consented to
or essential - the answer-style drop-in no longer starts the hook. The screen remains
read-only and shows that the list is off; old rows stay in `outside-log.jsonl` until
the owner deletes them. The module and its explicit `start()` remain for tests and a
future opted-in version. This inventory is still used to check new network imports.

## Which AI-service sends ask the gate (2026-12-25)

- Main chat cloud lane: the address and key come only from
  `jarvis_chatbot_api.lane_state()`, which asks `check_egress`.
- Gemini Live voice (not connected yet): asks before connecting and before each
  piece of sound.
- The phone's free cloud (PC off): cannot ask the PC; one check of its own,
  `CloudPermit` in `PhoneCloud.kt`.
- `tools/check_egress_gate.py` also reads the phone and desktop sources for AI
  service hosts. It reads text: an address built while running is invisible to it.

## How the list is made

When recording is explicitly started, `jarvis_outside_log.start()` hooks Python's own
`socket.connect` in the backend process. A connection to this PC itself (loopback) is
ignored. Every other connection - to a home-network address or to the internet,
whichever library opened it - would be added to `outside-log.jsonl` in the settings
folder: the minute, the feature (the nearest `jarvis_*` module on the stack), the host
name, "home network" or "internet", how many connections, and bytes out and in.
Nothing else: no path, no query, no header, no word of what was sent, no key. **Since
2026-12-30 nothing starts that hook:** `jarvis_answer_style.install()` (the answer-style
drop-in) wires only the read screen and route. No production caller starts recording.
The stated 30-day/20,000-row cap is not enforced; old rows remain until deleted.

## Door A - the backend's own connections (watched by the hook when started)

Any module that opens a connection from the backend process is covered, including one
added tomorrow, because the hook is on the socket and not on the module. These 90
modules import a network library today; `backend/test_outside_exits.py` fails if a new
one appears that is not named here, so a new door cannot arrive unnoticed. Many of them
only talk to services on this PC (Ollama, Joplin, the second card) - the hook ignores
those. The rest would appear in the list if recording were started.

- `jarvis_agent.py`
- `jarvis_ai_jobs.py`
- `jarvis_ai_news.py`
- `jarvis_app_control.py`
- `jarvis_bakeoff.py`
- `jarvis_bench.py`
- `jarvis_big_coder.py`
- `jarvis_big_model.py`
- `jarvis_browser.py`
- `jarvis_calendar.py`
- `jarvis_card_risk.py`
- `jarvis_catch_up.py`
- `jarvis_chatbot.py`
- `jarvis_chatbot_api.py`
- `jarvis_chatbot_chatgpt_plan.py`
- `jarvis_chatbot_local.py`
- `jarvis_connect_account.py`
- `jarvis_conversation_review.py`
- `jarvis_decision_lab.py`
- `jarvis_deep_research.py`
- `jarvis_download_retry.py`
- `jarvis_email.py`
- `jarvis_email_draft.py`
- `jarvis_email_send.py`
- `jarvis_entities.py`
- `jarvis_github.py`
- `jarvis_google_calendar.py`
- `jarvis_hardware.py`
- `jarvis_hf_inspect.py`
- `jarvis_home.py`
- `jarvis_inbox_tidy.py`
- `jarvis_job_read.py`
- `jarvis_live.py`
- `jarvis_live_cloud_tools.py`
- `jarvis_live_errands.py`
- `jarvis_live_gemini.py`
- `jarvis_live_photo_test.py`
- `jarvis_live_stream.py`
- `jarvis_live_turn.py`
- `jarvis_local_http.py`
- `jarvis_messaging.py`
- `jarvis_model_compare.py`
- `jarvis_model_disk.py`
- `jarvis_model_lab.py`
- `jarvis_model_lanes.py`
- `jarvis_model_resources.py`
- `jarvis_news.py`
- `jarvis_note_capture.py`
- `jarvis_notes.py`
- `jarvis_notification_styles.py`
- `jarvis_offline.py`
- `jarvis_ollama_contract.py`
- `jarvis_ollama_update.py`
- `jarvis_outside_log.py`
- `jarvis_owner_check.py`
- `jarvis_parking.py`
- `jarvis_personality_creator.py`
- `jarvis_phone_updates.py`
- `jarvis_picture_card.py`
- `jarvis_picture_look.py`
- `jarvis_pictures.py`
- `jarvis_polish.py`
- `jarvis_power_switch.py`
- `jarvis_presets.py`
- `jarvis_price_radar.py`
- `jarvis_price_sources.py`
- `jarvis_privacy_removal.py`
- `jarvis_private_link.py`
- `jarvis_prompt_coach.py`
- `jarvis_quick.py`
- `jarvis_quiz.py`
- `jarvis_readpage.py`
- `jarvis_research.py`
- `jarvis_screen_picture.py`
- `jarvis_search.py`
- `jarvis_second_card.py`
- `jarvis_self_improve.py`
- `jarvis_sensitive.py`
- `jarvis_skill_import.py`
- `jarvis_sky.py`
- `jarvis_speed.py`
- `jarvis_story_typing.py`
- `jarvis_tellme.py`
- `jarvis_thinking.py`
- `jarvis_tidy.py`
- `jarvis_tool_updates.py`
- `jarvis_voicestudio.py`
- `jarvis_watch.py`
- `jarvis_webarchive.py`
- `jarvis_widgets.py`
- `jarvis_wifi.py`
- `jarvis_wiki.py`

## Door B - helper programs the backend starts (NOT watched: they open their own connections)

- `git` - `jarvis_github`, `jarvis_pr_worker`, `jarvis_review`, `jarvis_work`,
  `jarvis_app_workspace`, `jarvis_apps`, `jarvis_tool_router`, `jarvis_storage_health`,
  `jarvis_presets`, `jarvis_router`.
- `pip` and `npm` / `npx` / `curl` - `jarvis_tool_updates` (including a dry run
  before an update's card, which asks PyPI what else would change), `jarvis_menus`,
  `jarvis_settings_registry`, `jarvis_mcp`, `jarvis_rea`, `jarvis_secret_rules`.
- `gh` (GitHub's command-line tool) - `jarvis_watch_ci`, `jarvis_rea`.
- `ollama pull` (Ollama downloads a model) - `jarvis_agent`, `jarvis_quick`,
  `jarvis_profiles`, `jarvis_second_card`, `jarvis_screen_picture`,
  `jarvis_model_recommendations`, `jarvis_tool_updates`. Ollama is its own program.
- A browser Atlas drives (Playwright, Edge, Chrome) - `jarvis_browser_control`,
  `jarvis_chatbot_web`, `jarvis_chatbot_gemini`, `jarvis_focus`, `jarvis_front`,
  `jarvis_support_widget`. The page loads are the browser's, not this process's.

Said plainly on the screen: "Other programs open their own connections, which this list
does not see."

## Door C - the desktop app (Rust)

- The app's own update check and download (`tauri.conf.json`, the `updater` endpoints).
- `backend_update.rs`: `git` fetch/pull and `pip` for the backend update.
- These are the desktop's own connections and are not in the PC's list.

## Door D - the phone

- `net/UpdateCheck.kt`: GitHub's release page, then the APK download.
- `modeldl/RecommendedModels.kt`, `SpeechModelFiles.kt`: model files from Hugging Face.
- Everything else it does goes to the owner's own PC over Tailscale or NordVPN
  Meshnet. The phone's list shows the PC's list; the phone's own connections are not in
  it, and the screen says so.

## Door E - the owner's own browser

- `webbrowser.open` (`jarvis_google_calendar`, `jarvis_google_tasks`) and `os.startfile`
  (`jarvis_bakeoff`) hand an address to the owner's browser. That browser's traffic is
  the browser's.

## Door F - the cloud egress gate

`jarvis_egress_gate.check_egress()` is asked before a cloud call. A cloud call that is
allowed still opens a normal connection, so it is in Door A's list. A refused one never
connects, so it is not in the list (nothing left).

## What this does not prove

Door B, C and D are inventoried, not watched. Folding them in (for example by having the
desktop app report its own update check to the PC) is possible and is not done here.
Sizes are the words and files handed to the connection, not the exact bytes on the wire.
