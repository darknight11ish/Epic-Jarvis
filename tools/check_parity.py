#!/usr/bin/env python3
"""Compare what the desktop can do against what the phone can do, and fail
when the answer has changed without anyone deciding about it.

    python3 tools/check_parity.py

The two apps are both clients of the same Python backend, so the set of
`/api/...` routes each one calls is a fair, machine-readable proxy for its
feature surface. That is the whole idea here: parity as a check rather than a
promise. A document saying "the phone is up to date" is worth nothing a week
later; this fails the build. CI runs it on every push (.github/workflows/ci.yml).

What it reads - all from THIS checkout:

  desktop  jarvis-desktop/src-tauri/src/**/*.rs   the Rust side
           jarvis-desktop/src/**/*.{js,mjs,html}   the windows, which call
                                                   routes themselves too
  phone    jarvis-client/app/src/main/java/**/*.kt

Comments are stripped before routes are collected, so a route a file only
TALKS about (a KDoc line, a "// /api/graph is desktop-only" note) does not
count as a call.

A route with an id in it is kept whole. `/api/pending/{encoded}/amend` (Rust),
`/api/pending/$encodedId/amend` (Kotlin) and `/api/pending/${id}/amend`
(JavaScript) all become `/api/pending/{id}/amend` - not `/api/pending`, which
is a different route that both apps also call.

An allow-list is not a call. The Brain window's read allow-list
(jarvis-desktop/src-tauri/src/brain/routes.rs, READ_ROUTES) names every
route that window MAY read, by a section name. An entry counts as a call only
when a desktop window that calls `brain_read` asks for that section name.
Entries no window asks for are printed on their own, and are not counted.
The rest of that file (its tests list write routes) is not read at all.

One phone file is prose, not calls: `PHONE_TEXT_ONLY` names the generated
Settings feature directory, whose rows quote the PC's own words. Some of those
words name backend routes the phone cannot call (`/api/receipts` and
`/api/notion/preview`, 2026-11-02), and counting a sentence as a caller made
this tool call the phone's own documentation a lie. The exemption is only for
that file and only while its GENERATED header is still there - a hand-written
file naming routes is still a caller, and the header is checked.

It used to read the desktop from a separate branch (claude/jarvis-desktop-
tauri-vey6bc, last touched 19 Sep) and only its Rust, so it checked a desktop
that no longer existed, missed every route the JavaScript calls, and still
called the model routes out of scope after the owner allowed them on the
phone (18 and 20 Sep).

Failures - each one means a decision is missing or has gone stale:

  1. The desktop calls a route that is not classified below.
  2. A route classified `ported` is not called by the phone.
  3. A route classified `deliberate` (kept OFF the phone) IS called by the
     phone. Either a rule was broken or the decision changed; say which.
  4. A classified route the desktop no longer calls.

  5. The phone calls a route the desktop does not, and PHONE_ONLY below does
     not classify it. Parity runs both ways.
  6. A route in PHONE_ONLY that the phone no longer calls, or that the
     desktop now calls too (move it to CLASSIFICATION).
  7. docs/JARVIS-API.md documents a route that NO app calls, that is not
     classified above, and that BACKEND_ONLY below does not name with a
     written reason. This is the 2026-10-28 wiring audit's blind spot: the
     route sets used to be built ONLY from the two apps' source, so a route no
     app called was in neither set, no rule above could see it, and "No
     undecided drift." printed over a feature neither app could reach.

A route marked `todo` that the phone has started calling is a warning, not
a failure: it means "reclassify as ported", which is good news.

The documented route universe comes from docs/JARVIS-API.md, and every route
in it must be one of: called by the desktop or the phone, already classified
in CLASSIFICATION or PHONE_ONLY, or named in BACKEND_ONLY with a written
reason. Only the doc's route shapes count - a fenced route line
(`GET /api/...`), a table row whose first cell is the route, or a heading
naming it with its method - and section 8, "Draft, proposed, or not actually
wired", is skipped because the doc says nothing in it is confirmed to exist.
A route mentioned only in prose is not in the universe: that is the honest
limit of a line parser, and it is said here rather than implied.

A route marked `planned` is built on the backend and neither app calls it
yet (the backend is written first, then each app builds against it). It is
exempt from rule 4. The moment the desktop calls it, a warning says to
reclassify it (`ported` once the phone calls it too, else `todo`). A route in
`RETIRED` was given up on purpose (an app surface was removed whole, F11): it
stays `planned`, and having NO call site in either app is a warning that says
so, never an error - unless an app starts calling it again. A route in
`PENDING_CLIENTS` is the fourth case and the only one where the backend came
first with no client at all: the route really exists, neither app even names
it, and a later slice owns the screen. It stays `planned`, its absence from
both apps is a warning that says which slice owns the client, and the moment
either app calls it the entry is a FAILURE - remove the line and reclassify,
so a backend-first route cannot quietly stay "pending" after it is wired.
"""
import os
import re
import sys

ROOT = (os.environ.get("JARVIS_PARITY_ROOT")
        or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# `JARVIS_PARITY_ROOT` is for `backend/test_parity_callgraph.py`, and nothing
# else: that suite points this checker at a throwaway checkout holding three
# Kotlin constants so it can prove the UNREACHABLE declaration below fails
# loudly when the route it guards is wired up. CI runs this tool with the
# variable unset, against the checkout it lives in.
DESKTOP_DIRS = [
    ("jarvis-desktop/src-tauri/src", (".rs",)),
    ("jarvis-desktop/src", (".js", ".mjs", ".html")),
]
PHONE_DIRS = [("jarvis-client/app/src/main/java", (".kt",))]

# One path segment: a literal word, or a placeholder for an id - Rust's
# `{encoded}` / `{}`, JavaScript's `${...}`, Kotlin's `$encodedId` / `${...}`.
# The first segment after /api/ must be literal: `/api/{endpoint}` names no
# route this tool can classify (commands.rs builds /api/approve and /api/deny
# that way; both are also written out in full elsewhere).
_LIT = r"[A-Za-z0-9_-]+"
_PH = r"(?:\$\{[^}\n]*\}|\{[^}/\"\n]*\}|\$[A-Za-z_][A-Za-z0-9_]*)"
# `@tauri-apps/api/core` is the npm PACKAGE a page imports, not a route this app
# serves. The generated bindings (#1319) call `invoke` through it, and without
# this guard the specifier reads as a call to `/api/core` and the parity check
# fails on a route that does not exist. Measured on the branch: this is the only
# reason the four backend shards went red (2026-11-16).
ROUTE = re.compile(rf"(?<!@tauri-apps)/api/{_LIT}(?:/(?:{_LIT}|{_PH}))*/?")
_IS_PH = re.compile(rf"^{_PH}$")
# `fun <name>(` - the declaration half of the call check below.
_FUN = re.compile(r"\bfun\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")

# Allow-lists: files whose routes are a list of what a window MAY read, not
# calls. {file: (the constant holding the list, the command that reads it)}.
ALLOWLISTS = {
    "jarvis-desktop/src-tauri/src/brain/routes.rs": ("READ_ROUTES", "brain_read"),
}

# Files whose route names are DATA, not calls: the generated phone feature
# directory quotes the PC's own words, and two rows' words name routes only the
# PC has (/api/receipts, /api/notion/preview). Exempted only while the
# generated header is present (checked in main()), because a hand-written file
# naming a route is a caller.
PHONE_TEXT_ONLY = {
    "jarvis-client/app/src/main/java/com/jarvis/client/net/FeatureDirectory.kt":
        "generated from contract/feature-controls.json; its prose is the PC's own "
        "words, and the receipts and Notion-import rows name routes only the PC "
        "can call",
}

# Every route the desktop calls, and what the phone does about it.
#
# "ported"       - the phone calls it too; checked
# "deliberate"   - a decision was made NOT to port it; the reason is the
#                  point, and the phone calling it is a failure
# "todo"         - portable and wanted, nobody has done it yet
# "not-backend"  - not an Atlas route at all: the desktop calls Ollama's own
#                  API on loopback under the same /api/ prefix
# "planned"      - on the backend, for both apps, and neither calls it yet
CLASSIFICATION = {
    "/api/voice-stats": ("ported", "\"How Atlas is doing\" (2026-12-31): the voice and Live timing totals, numbers only. Desktop: a button under the speed lines in the Brain (src/voice-stats.js, src-tauri/src/voice_stats.rs). Phone: the same button in the model card (net/VoiceStats.kt, ui/screens/VoiceStatsSection.kt)."),
    "/api/voice-stats/delete": ("ported", "Delete the timing history, after an are-you-sure, on both apps; held on a stale link."),
    "/api/voice-stats/recording": ("ported", "The usage history opt-in (2026-12-31): off by default, ON is one card, off at once. Desktop: the switch on the How Atlas is doing page (set_voice_stats_recording). Phone: the same switch and a one-time notice (ui/screens/VoiceStatsSection.kt)."),
    "/api/find": ("ported", "One search, \"Search my stuff\" in Find anything, on both apps: find-my-stuff.js and ui/screens/FindScreen.kt."),
    "/api/find/settings": ("ported", "Find old chats by meaning, one switch on both apps' Search everywhere section."),
    "/api/update/status": ("ported", "The PC's update state. The phone's Update Atlas plate reads it (ui/screens/UpdatePlate.kt); since 2026-12-24 the desktop's Updates card reads the failed-check choice and problem from it (update_care.rs). JARVIS-API sections 226 and 158.6."),
    "/api/update/setting": ("ported", "The choice for a failed extra check, and switching the old-copy trim off. Both apps (update_care.rs, ui/screens/UpdatePlate.kt); JARVIS-API section 158.6."),
    # The call recorder's routes (2026-11-04) are posted by BOTH apps since
    # 2026-12-20: the phone records a call, and Atlas on the PC records a
    # meeting (meeting.rs, device "pc", accepted from this PC only).
    "/api/call/recording/start": ("ported", "Opens one recording and answers its session id (16 kHz, mono, s16le). The phone starts a call (device \"phone\", net/CallRecordWire.kt); since 2026-12-20 the desktop starts a meeting (device \"pc\", meeting.rs), which the PC accepts from this PC only. Both are behind the same record_call card (JARVIS-API section 188 and \"Meetings recorded on the PC\")."),
    "/api/call/recording/chunk": ("ported", "One base64 PCM piece at its sequence number, appended in seq order. The phone sends a call's pieces and the desktop a meeting's (meeting.rs), each into its own session."),
    "/api/call/recording/finish": ("ported", "Ends one recording with the consent flag; the PC transcribes it and writes ONE note. The phone finishes a call, the desktop a meeting (meeting.rs), whose red Transcribing sign is what consent_notice \"on\" vouches for."),
    "/api/call/recording": ("deliberate", "Read-only and PC-ONLY: the desktop's meeting recorder reads its own session's state here (?session=) while the record_call card waits, and opens the microphone only once it says recording. The phone has no use for the list - its own recorder learns the state from the start route - and the route refuses any other device (ARCHITECTURE section 8)."),
    # DEF-047 (2026-11-15) the phone, 2026-12-08 the desktop.
    "/api/conversations/clear": ("ported", "Deleting ONE conversation from this PC, two-phase and carded (docs/JARVIS-API.md 184.6; jarvis_self_portrait.clear_request): {\"id\"}, and since 2027-01-02 the facts ticked beside it ({\"forget\": [ids]}, desktop only so far), ONE `conversation_clear` approval card (tier ask), 202 `waiting: true`. BOTH apps post it since 2026-12-08: the phone's History Delete (net/ChatLog.kt CLEAR_PATH) and the desktop's (brain/history.rs brain_history_delete and hud_history_act, hud-history.js), which keep the row and say the card is waiting instead of claiming a delete. GET ?id= says whether that one chat was deleted (desktop)."),

    # The owner-secret hand-off is PC-only: the owner types the secret into a
    # card the HOST draws over a password control it measured with UI
    # Automation, and the phone has no card to type it into and no measured
    # window. Backend: jarvis_secret_handoff_wiring.py (secret-handoff.patch).
    # ARCHITECTURE section 8 and JARVIS-API section 157 record the decision.
    "/api/secret-handoff/pending": ("deliberate", "The owner-secret hand-off card is PC-only: the host measures a window with UI Automation and the owner types the secret into the PC's own card. The phone has no card and no measured target (ARCHITECTURE section 8, JARVIS-API section 157)."),
    "/api/secret-handoff/fill": ("deliberate", "The owner-secret hand-off fill is PC-only: it types the owner's secret into a PC window the host re-measured, which a phone cannot do or watch. Desktop HUD only (ARCHITECTURE section 8)."),
    "/api/secret-handoff/cancel": ("deliberate", "Cancelling the owner-secret hand-off card is PC-only, like the card itself: the card exists only in the desktop HUD (ARCHITECTURE section 8)."),
    # The connect-account card (2026-10-28; on the phone too since 2026-12-23,
    # signed with the phone's fingerprint or PIN). JARVIS-API section 162.
    "/api/connect-account/pending": ("ported", "The waiting connect card. Phone: net/ConnectAccount.kt, ui/screens/ConnectAccountDialog.kt. Desktop: the HUD's connect card."),
    "/api/connect-account/save": ("ported", "Saves the card's values into the PC's Credential Manager. The desktop from the PC itself; a paired phone over Tailscale or Meshnet with a signed answer."),
    "/api/connect-account/cancel": ("ported", "Says no to one connect card, from either app; no signature."),
    # The automatic read-aloud switch (2026-11-07, the owner's read-aloud
    # control): PC-only. It gates the DESKTOP HUD's own speech for voice-turn
    # answers (the HUD quickbar and Settings switch). The phone has its own
    # on-device switch for remembered answers (MemoryAloud + its per-answer
    # Read out loud in the message menu) and never calls this route, so the two
    # apps cannot disagree about a switch that only exists to control the PC's
    # speakers. Backend: jarvis_read_aloud.py, installed by the read-aloud
    # ready plug-in; desktop: src/read-aloud.js + src-tauri/src/read_aloud.rs.
    "/api/mic-press": ("ported", "What the mic button does while Atlas is busy (2026-12-21): one value on the PC, shown and changed by both apps (desktop mic_press.rs and mic-press-settings.js; phone JarvisApi.micPress/setMicPress and the Voice settings row). A chat change raises one card either way (jarvis_mic_press.py)."),
    "/api/read-aloud": ("deliberate", "The automatic read-aloud switch controls the DESKTOP HUD's own speakers for voice-turn answers; it is PC-only. The phone has its own on-device switch for remembered answers (MemoryAloud) and its own per-answer Read out loud action, and never calls this route, so no phone change can silence or unmute the PC by accident (ARCHITECTURE section 8, JARVIS-API read-aloud section)."),
    "/api/answer-style": ("ported", "Carries the 'How sure Atlas is' choice, which both apps have a control for (ConfidencePlate.kt, answer-style-settings.js). The layout and wording pickers on the same route are the desktop's; the phone changes those by chat (ARCHITECTURE section 8)."),
    "/api/card-prefs": ("ported", "\"Approval cards read short\" (the owner's request of 2026-10-09; docs/JARVIS-API.md section 127; backend/jarvis_card_summary.py, card-prefs.patch): Start short or Always show everything, one PC-wide choice, cardless. Desktop: Settings, Approval cards (card_prefs.rs, card-prefs-settings.js; the bar and the HUD fold by it). Phone: Settings, Approval cards (net/CardSummary.kt, ApprovalCardsPlate.kt). Since 2026-12-27 also the other card settings and reset, and every row's risk rating (docs/JARVIS-API.md section 288): card-risk.js, net/CardRisk.kt."),
    "/api/tutor-settings": ("ported", "The teaching choices (piece size, hints before the answer, depth, and how much to cover: Quick, Normal or Deep) are one PC-wide setting, cardless, one key per tap. Desktop: Settings, How Atlas talks, Teaching (tutor_settings.rs get_tutor_settings/set_tutor_settings, tutor-settings.js). Phone: the same four choices under How Atlas talks (net/TutorSettings.kt, TeachingPlate.kt, from 2026-12-11), held on a stale link."),
    # The answer buttons' eight choices (2026-12-15; the owner's "a lot of
    # customization that I can change through talking to atlas chat or in the
    # settings"). Backend: jarvis_answer_buttons.py, its routes installed with
    # jarvis_answer_style's (the answer-style ready plug-in).
    "/api/answer-buttons": ("ported", "The answer button choices (on or off, how many options, how much each says, Atlas's starred pick, how often, Something else, which questions, layout) are one PC-wide setting, cardless, one key per tap, and every one also changes by chat. Desktop: Settings, How Jarvis talks, Answer buttons (answer_buttons_settings.rs get_answer_buttons/set_answer_buttons, answer-buttons-settings.js). Phone: the same eight choices under How Jarvis talks (net/AnswerButtonsSettings.kt, AnswerButtonsPlate.kt), held on a stale link."),
    # The coaching dial and pause (2026-12-12; jarvis_coaching.py, installed by
    # the coaching ready plug-in): Off / Gentle / Firm and a pause for every
    # habit and goal nudge, cardless both ways, on both apps.
    "/api/coaching": ("ported", "How hard Atlas nudges about habits and goals (Off, Gentle or Firm) and a pause for every coaching nudge are one PC-wide setting, cardless, one change per tap. Desktop: Settings, Coaching (coaching.rs get_coaching/set_coaching, coaching-settings.js). Phone: the same dial and pause buttons under How Atlas talks (net/Coaching.kt, CoachingPlate.kt), held on a stale link. Chat and Atlas Live change the same file (jarvis_quick.py)."),
    # "Needs input" (2026-12-21): the chats where Atlas asked something and is
    # waiting, with the same question card. Backend: jarvis_answer_buttons.py.
    "/api/needs-input": ("ported", "The chats where Atlas asked you something and is waiting are listed with their question cards, and an answer carries that chat on with the words typed for you. Desktop: Brain, History, Needs input (needs-input.js, get_needs_input, brain_continue_chat with a reply). Phone: the top of History (net/NeedsInput.kt, QuestionCard.kt). A card only sends words; anything it starts still asks first."),
    # Tap-to-fix for dictation (2026-12-22): the word list and learned fixes,
    # kept on the PC (backend/jarvis_voice_fixes.py).
    "/api/tidy": ("ported", "Tidy up (2026-12-27): spelling and grammar of one box, shown with Undo. Desktop: the chat box and Brain notes (tidy.rs, tidy.js). Phone: the chat box, notes and the Story desk page (TidyText.kt, TidyBar.kt). The desktop Story desk has its own on-device checker (story_grammar.rs). ARCHITECTURE section 8."),
    "/api/voice/fixes": ("ported", "The owner's words and the fixes learned from tapping a wrong word after Dictate, kept on the PC. Desktop: the words under the box (tap-words.js, voice_fix) and My words in Settings, Voice (voice-words-settings.js). Phone: the same words under the chat box and a note (HeardWordsStrip) and My words on the Voices screen (MyWordsPlate)."),
    # "What left this PC" (2026-12-21): every outside connection, kept on the PC
    # (backend/jarvis_outside_log.py; inventory in docs/OUTSIDE-EXITS.md).
    "/api/outside-log": ("ported", "The list of every outside connection the PC's Atlas made (when, which feature, which service, how big; never content, never a secret) is kept on the PC and read-only on both apps, with the PC's own sentences about what it cannot see. Desktop: Brain, Trust, What left this PC (outside_log.rs get_outside_log, outside-log.js). Phone: Settings, What left this PC (net/OutsideLog.kt, OutsideLogSection.kt). Each app's own connections (the desktop's update check, the phone's update download) are not in it, and the screen says so."),
    # Atlas Live's cloud and speak-up options (2026-12-19; jarvis_live_cloud.py,
    # src-tauri/src/live_cloud.rs). Both apps draw the groups in Settings.
    "/api/default-apps": ("deliberate", "This PC's default apps list and its one setting (2026-12-31; backend/jarvis_default_apps.py; JARVIS-API section 296). The list describes the PC and stays on it. Phone: its own list, kept on the phone and never sent (service/PhoneDefaultApps.kt, Settings beside App control), so it never calls this route (ARCHITECTURE section 8)."),
    "/api/live/cloud": ("ported", "Atlas Live's six cloud and speak-up settings (2026-12-19; backend jarvis_live_cloud.py): where Live thinks, who hears and answers, how a cloud question is approved, and when Atlas may speak up on its own. GET reads all six in the PC's own words; POST is ONE {setting, choice}: toward more cloud the PC raises its ONE change_own_config card and writes nothing before the yes, toward less is instant. Desktop: Settings, Voice, under Atlas Live (src-tauri/src/live_cloud.rs get_live_cloud/set_live_cloud, live-cloud-settings.js). Phone: Settings, under Atlas Live (net/LiveCloud.kt, ui/screens/LiveCloudPlate.kt), the loosening change held on a stale link. The same values change by chat in both apps. Both apps show the PC's own sentence saying what is not connected yet."),

    # The auto Wi-Fi reconnect (2026-11-08; the owner's ask that it default on
    # and be changeable in Settings or chat): PC-only. It reads/repairs THIS
    # desktop's own Windows Wi-Fi profile store (netsh wlan) and can change which
    # saved password-protected network the PC joins while it is offline - a phone
    # cannot act on the PC's link and must not be able to change it from away.
    # Backend: jarvis_wifi.py, installed by the wifi-reconnect ready plug-in;
    # desktop: src/wifi-reconnect-settings.js + src-tauri/src/wifi_reconnect.rs.
    "/api/wifi-reconnect": ("deliberate", "The auto Wi-Fi reconnect repairs THIS desktop's own Wi-Fi link: it reads Windows' saved profile store and may reconnect a saved password-protected network while the PC is offline. A phone cannot act on the PC's link, so the route refuses every other device and the phone neither shows nor calls it (ARCHITECTURE section 8, JARVIS-API section 204)."),
    "/api/appearance": ("ported", ""),
    # Send ONE file from the PC to the phone (2026-10-31, the owner's ask;
    # Gemini Q7; JARVIS-API section 172). Backend: jarvis_send_file.py.
    # The PHONE HALF is the follow-up lane: its View / Save to Downloads UI
    # (FileProvider, ACTION_VIEW, MediaStore.Downloads) is not written yet, so
    # no app calls either route today, so this tool's own word for it is
    # `planned` - "built on the backend and neither app calls it yet" (a
    # warning, not a failure: the slice that wires the first client removes its
    # line here and reclassifies the route).
    # `/api/work/cloud-escalate` (the standing cloud-escalation switch, 2026-10-27):
    # PC-only. The desktop half is the `hud_cloud_escalate` command, which raises
    # the one change_own_config card; the phone reads `cloud.escalate` from
    # /api/presets and never writes it.
    # Cloud help by kind (2026-12-19, backend/jarvis_cloud_kinds.py): the
    # per-kind list is PC-only like the standing switch above; the session yes
    # on a cloud offer is on both apps.
    "/api/cloud/kinds": ("deliberate", "Cloud help by kind is set on the PC only, like the standing cloud-escalation switch: making a kind reach the cloud more is a loosening that needs the PC's one change_own_config card, answered on the PC it belongs to. The desktop's HUD Presets menu draws and changes it (hud_cloud_kinds, hud_cloud_kind); the phone has no cloud settings to put it beside (ARCHITECTURE section 8, JARVIS-API 'Cloud help by kind')."),
    "/api/cloud/session-yes": ("ported", "The owner's yes for this session on a cloud offer: the HUD and the quickbar (cloud_session_yes) and the phone's answer card (JarvisApi.cloudSessionYes) send the same ONE conversation id and ONE of two kinds."),
    "/api/work/cloud-escalate": ("deliberate", "The standing cloud-escalation switch is PC-only: turning it ON is a loosening that needs the one change_own_config card, answered on the PC it belongs to. The phone reads `cloud.escalate` from /api/presets and never writes it (ARCHITECTURE section 8, JARVIS-API section 145)."),
    # The start-up preset (2026-11-22; on both apps since 2026-12-12). `GET
    # /api/work` carries it read-only as `startup_preset: {preset, why}`, and
    # the ONE writer is `POST /api/work/startup-preset`: the desktop reaches it
    # from Settings -> "Startup preset" through `set_startup_preset`
    # (focus_presets.rs), the phone from its "Load at start-up" rows under the
    # focus presets (FocusPresetsPlate.kt, JarvisApi.startupPreset). Setting
    # one raises the PC's one card on either app; clearing is instant.
    "/api/work/startup-preset": ("ported", "Both apps set and clear the start-up preset through this one route: the desktop's Settings -> Startup preset card and the phone's Load at start-up rows inside the Hardware plate. Setting one raises the PC's ONE change_own_config card, which the phone never answers; clearing is instant (ARCHITECTURE section 8, JARVIS-API section 232)."),
    # Backend: jarvis_presets.cloud_escalate() (presets.patch) plus
    # cloud-escalate.patch for the chat half. `/api/work/apply` itself is
    # classified ONCE, below, as ported: the phone posts it for the five
    # ordinary presets (net/FocusPresets.kt applyRoute, JarvisRuntime
    # useFocusPreset). What is PC-only is the SIXTH "cloud" row - it carries
    # needs_provider, the service is chosen on the PC only for rule 3's reason
    # (a key is added on the PC, so a service chosen from the phone would be
    # one it cannot see), and it is served as `cloud_preset`, deliberately NOT
    # in `presets`, so the phone's five-row list never receives it
    # (jarvis_presets.cloud_preset_view; hud-presets.js cloudPresetRow).
    # Write Like Me V2 UI slice (2026-10-20, PR #665): both apps call the same
    # three routes. Desktop: Settings -> "How Atlas talks" -> "Write like me"
    # (src/voiceprint-settings.js, mounted by manner-settings.js; the four Tauri
    # commands in src-tauri/src/voiceprint.rs, granted to the Settings window by
    # capabilities/settings.json's `voiceprint` set). Phone: the same card,
    # drawn under MannerSection (net/WriteLikeMe.kt, VoiceprintPlate.kt). The
    # routes are the backend's own loopback-only voiceprint routes.
    "/api/voiceprint": ("ported", "Write Like Me: the owner's own writing samples and the computed voiceprint. Both apps render the PC's own words; Forget asks 'are you sure?' first on both. Backend jarvis_voiceprint.py, plugin install=handler. Desktop: Settings, How Atlas talks, Write like me (src/voiceprint-settings.js, src-tauri/src/voiceprint.rs, settings window only). Phone: the same card (net/WriteLikeMe.kt, VoiceprintPlate.kt, MannerSection)."),
    "/api/voiceprint/sample": ("ported", "Write Like Me: one piece of the owner's own writing, scrubbed on the PC before storage. One tap is one change; no approval card."),
    "/api/voiceprint/forget": ("ported", "Write Like Me: delete one sample; needs confirm:true. Both apps ask 'are you sure?' before sending it."),
    "/api/voiceprint/enabled": ("ported", "Write Like Me: the local ON/OFF switch, POST {\"enabled\": bool} (the earlier draft's \"on\" is accepted as an alias). No card, no model, no network - one small JSON file on the PC."),
    # Guided training under Write like me (2026-12-10; JARVIS-API section 133, "Kinds of writing, guided training and before/after"). Desktop: src/voiceprint-training.js through the two Tauri commands voiceprint_training and voiceprint_action. Phone: VoiceprintTrainingPlate.kt over WriteLikeMe.kt. Same words on both (WriteLikeMe.kt mirrors the page's constants).
    "/api/voiceprint/training": ("ported", "Write Like Me: the guided plan for one kind of writing (prompts, fixed test tasks, the kinds, how it is going). A read on both apps."),
    "/api/voiceprint/training/draft": ("ported", "Write Like Me: two drafts of one fixed task, plain and in the owner's voice, in a random order. Nothing is kept but two scores."),
    "/api/voiceprint/training/pick": ("ported", "Write Like Me: which draft sounded more like him; the PC then says which was the voice draft."),
    "/api/voiceprint/score": ("ported", "Write Like Me: how closely a piece of his own writing reads like his voiceprint."),
    "/api/voiceprint/learn_edit": ("ported", "Write Like Me: his final version of a draft, kept as a sample, and how much he changed it as a number. Both apps offer 'Keep my change' after a pick. The paired phone may add since 2026-12-10."),
    "/api/voiceprint/types": ("ported", "Write Like Me: add a kind of writing (text messages, emails, job applications, cover letters are built in; more can be added). The paired phone may add since 2026-12-10."),
    "/api/voiceprint/types/remove": ("ported", "Write Like Me: remove a kind he added; its samples are kept under 'Anything else'. This PC only on the PC (audit 2C), so the phone shows the PC's own sentence; the desktop asks first."),
    "/api/voiceprint/forget_all": ("deliberate", "Delete every writing sample (Write like me): this PC only, like Forget (audit 2C, the owner's rule that deleting stays on the PC). The phone says where the button is."),
    "/api/voiceprint/import": ("deliberate", '"Bring in writing" for Write like me: the files are on the PC, picked in the Windows dialog there, and what they hold is shown only on that screen; the PC refuses another device with 403. The phone shows the meter and says to use the PC. ARCHITECTURE.md section 8.'),
    "/api/voiceprint/import/scan": ("deliberate", '"Bring in writing" for Write like me: the files are on the PC, picked in the Windows dialog there, and what they hold is shown only on that screen; the PC refuses another device with 403. The phone shows the meter and says to use the PC. ARCHITECTURE.md section 8.'),
    "/api/voiceprint/import/keep": ("deliberate", '"Bring in writing" for Write like me: the files are on the PC, picked in the Windows dialog there, and what they hold is shown only on that screen; the PC refuses another device with 403. The phone shows the meter and says to use the PC. ARCHITECTURE.md section 8.'),
    "/api/voiceprint/import/skip": ("deliberate", '"Bring in writing" for Write like me: the files are on the PC, picked in the Windows dialog there, and what they hold is shown only on that screen; the PC refuses another device with 403. The phone shows the meter and says to use the PC. ARCHITECTURE.md section 8.'),
    "/api/voiceprint/import/stop": ("deliberate", '"Bring in writing" for Write like me: the files are on the PC, picked in the Windows dialog there, and what they hold is shown only on that screen; the PC refuses another device with 403. The phone shows the meter and says to use the PC. ARCHITECTURE.md section 8.'),
    "/api/big-model": ("ported", "The big model (slow) with colibri: what was found and its three switches, each ON an approval card (backend/big-model.patch, 2026-09-24). Desktop: Settings, Big model (slow) (get_big_model / set_big_model, settings window only). Phone: Brain, Big model (slow) (BigModelPlate.kt)."),
    "/api/browser/live": ("ported", "Watching a website job (2026-12-20; backend/jarvis_web_tasks.py part 4; answered beside the Submit card's picture route by jarvis_form_review.install, no patch): the one-line status (where, which step, waiting for a card) with no picture, and `?picture=1` - ONE picture of the visible browser tab after the last step, held on the PC in memory for the owner's own apps, never saved, dropped when the plan ends; `[web_tasks] live_view` (off by default, ON is one card) decides whether a picture is kept at all. Read-only. Desktop: the HUD's 'web-job' line and Watch view (jarvis_hud.html; hud_proxy.rs lists the path and its one query). Phone: Home's web job line and Watch view (net/BrowserLive.kt, HomeScreen.kt HomeWebJobStrip)."),
    "/api/hardware": ("ported", "The graphics cards and the three setups for them (backend/hardware.patch, docs/HARDWARE-PROFILES.md, 2026-09-25). Desktop: Settings, Hardware and models (hardware.rs get_hardware, settings window only). Phone: Brain, Hardware (HardwarePlate.kt, net/Hardware.kt): names and memory, what runs now, the three setups as the PC's words - never a model list or a picker (CLAUDE.md)."),
    "/api/hands-off": ("deliberate", "Hands off, you take over: the switch and what happens after a takeover only (GET reads them, POST {enabled} or {after} changes one at once, no card). The listening itself is the PC backend's, only while Atlas runs a job in another program on the PC (jarvis_hands_off.py). Desktop: Settings, the Hands off card (settings.html, src/hands-off-settings.js, src-tauri/src/hands_off.rs). Phone: no row by design - it listens to the PC's own mouse and keyboard while Atlas works on the PC's own screen, so the phone changes it by asking (\"turn off hands off\")."),

    "/api/setting-preview": ("todo", "The Settings search box's 'Change it' row (2026-12-22; jarvis_setting_preview.py): what a typed sentence would change, changing nothing. Desktop: Settings search (settings-ask.js, setting_preview.rs). Phone: not built yet; the owner chose desktop first."),
    "/api/chat-notes": ("ported", "Topic notes from saved chats: the list by topic, and ONE change to one note (edit, remove, keep, use the newer one). Switched on from the same card with one approval card. Desktop: Settings, the Reading new things card (src/reading-new-settings.js, src-tauri/src/reading_new.rs). Phone: Settings, Reading new things (net/ReadingNew.kt, ReadingNewPlate.kt)."),
    "/api/email-notes": ("ported", "Short notes about new email: the list by sender, and ONE change to one note (edit, remove, keep). Switched on from the same card with one approval card. Desktop: Settings, the Reading new things card (src/reading-new-settings.js, src-tauri/src/reading_new.rs). Phone: Settings, Reading new things (net/ReadingNew.kt, ReadingNewPlate.kt)."),
    "/api/reading": ("ported", "Reading new things: when Atlas reads new or changed things on the PC, what happens when it finds something, redoing old ones, and per source pause, leave folders out, look now and forget. One change at a time, no card: nothing here lets Atlas read more than each source's own switch allows. Desktop: Settings, the Reading new things card (settings.html, src/reading-new-settings.js, src-tauri/src/reading_new.rs). Phone: Settings, Reading new things (net/ReadingNew.kt, ReadingNewPlate.kt, SettingsScreen.kt). The settings, choices and sources are the PC's own, so neither app names one itself."),
    "/api/search-everywhere": ("ported", "Search everywhere's four switches: which of the owner's own places (old chats, saved facts, files, notes) one 'search everywhere for ...' in chat or Atlas Live looks in, and ONE on or off at once with no card. Desktop: Settings, the Search everywhere card (settings.html, src/search-everywhere-settings.js, src-tauri/src/search_everywhere.rs). Phone: Settings, the Search everywhere row (net/SearchEverywhere.kt, SearchEverywherePlate.kt, SettingsScreen.kt). The rows are the PC's own, so neither app names a place itself."),

    "/api/routines": ("ported", "Routines you say once: the saved routines (a name and the owner's own sentences) and the 'Run routines by name' switch. A routine is MADE by chat or Atlas Live only, so every step is a sentence the owner wrote; this route reads them, deletes one, or flips the switch, at once with no card. Desktop: Settings, the Routines card (settings.html, src/routines-settings.js, src-tauri/src/routines.rs). Phone: Settings, the Routines row (net/Routines.kt, RoutinesPlate.kt, SettingsScreen.kt)."),

    "/api/chat-fullness": ("ported", "How full is this chat: the \"Show how full the chat is\" switch only (GET reads it, POST {enabled} flips it at once, no card). Each app draws the line from its own re-sent history. Desktop: Settings, inside the A new conversation starts after card (src/chat-fullness-settings.js, src-tauri/src/chat_fullness.rs). Phone: Settings, the same card (net/ChatFullness.kt, IdleNewPlate.kt). A write, so the phone holds it on a stale link."),
    "/api/screen-notes": ("deliberate", "Pointing and notes on screen: the marks the PC app draws over another program (read only, memory only, gone in seconds). Desktop only by design - the marks are on the PC's own screen; the phone changes the switch by asking. See /api/show-where."),
    "/api/show-where": ("deliberate", "Show me where to click: the switch only (GET reads it, POST {enabled} flips it at once, no card). Finding and outlining a control is asked in chat or Atlas Live, never by this route, and it never clicks. Desktop: Settings, the Show me where to click card (settings.html, src/show-where-settings.js, src-tauri/src/show_where.rs). Phone: no row by design - the outline is drawn on the PC's own screen, so the phone changes the switch by asking (\"turn off show me where to click\") and is told a find must be asked from the PC."),
    "/api/prompt/coach": ("ported", "The prompt coach's own state: whether it is on, and the words the settings screen shows (JARVIS-API section 120). Desktop: Settings, the Prompt coach card (settings.html, src/prompt-coach-settings.js, src-tauri/src/prompt_coach.rs). Phone: Settings, the Prompt coach row (net/PromptCoach.kt, PromptCoachPlate.kt, SettingsScreen.kt). It returns the label, the detail paragraph and the four button words, so neither app invents its own."),
    "/api/prompt/coach/setting": ("ported", "Turning the prompt coach on or off (JARVIS-API 120). Desktop: the same card's toggle (prompt_coach.rs set_prompt_coach). Phone: the same row's switch (JarvisRuntime.setPromptCoach). Both directions apply at once and neither raises a card: this reads words the chat is about to send to the same local model anyway, takes no action, and opens no way out of the PC. A write, so the phone holds it on a stale link."),
    "/api/tutorials": ("ported", "\"Tutorials and the FAQ\" (the owner's request of 2026-10-05; docs/TUTORIALS-DESIGN.md, docs/JARVIS-API.md section 114; backend/tutorials.patch, jarvis_tutorials.py): one catalogue for BOTH apps - an intro and a tutorial for each major part, and the questions and answers - with the owner's reading progress kept on the PC and shared between them. The catalogue itself is read-only and not held on a stale link. Desktop: Brain, Tutorials (tutorials.rs get_tutorials, src/tutorials.js). Phone: Brain, Tutorials (TutorialsPlate.kt, net/Tutorials.kt)."),
    "/api/tutorials/progress": ("ported", "Where the owner has read to: {id, state, step} - one record per tutorial in tutorials.json in the PC's config folder. state is in_progress, done or skipped, or not_started, which CLEARS the record and is what \"Show this one again\" posts; a tutorial whose steps changed (a higher version) is offered again by itself. NO card and NOT held on a stale link: it is the owner marking their own reading and it acts on nothing. Both apps: mark_tutorial (src/tutorials.js) and JarvisRuntime.markTutorial (TutorialsPlate.kt)."),
    "/api/faq": ("ported", "The FAQ: twenty questions and answers written from how the app behaves, each with a `where` line naming the screen where the owner can see or change the thing. Read-only, no card, not held on a stale link. Desktop: the same Brain panel (tutorials.rs get_faq, src/tutorials.js). Phone: the same panel (TutorialsPlate.kt, net/Tutorials.kt)."),
    "/api/recent-changes": ("ported", "\"What's new\" (Task-50, Wave 12; docs/JARVIS-API.md section 206; backend jarvis_brain_reads.py's RECENT_CHANGES_PATH reading the generated jarvis_recent_changes.py): the generated module's own bullets plus its VERSION beside it, and its own NO_RECORD_WORDS for a record that carries none. Read-only, no card, nothing held. Desktop: the Brain's Tutorials tab (tutorials.rs get_recent_changes, src/tutorials.js), with its one door to Settings -> Updates. Phone (since 2026-12-12, the owner's ask for full parity): the same list under Tutorials and the FAQ as \"What's new in Atlas\" (net/WhatsNew.kt, TutorialsPlate.kt WhatsNewList), with NO door - the PC's Updates card stays the desktop's. An older PC (404/501) is said in words, never shown as no changes. ARCHITECTURE.md section 8."),
    "/api/pc/help": ("ported", "\"PC help\" (the owner's choice of 2026-09-28, the research audit's idea 12; docs/JARVIS-API.md section 84; backend jarvis_pc_help.py, routed by jarvis_brain_reads.py): five plain answers about the PC - why it is slow, how full its drives are, what is using the graphics card, how hot it is, when it last restarted. Read-only, no card, not held on a stale link; asked only on \"Check now\". Desktop: Settings, Hardware and models, PC help (hardware.rs get_pc_help, pc-help.js). Phone: Brain, PC help under Hardware (PcHelpPlate.kt, net/PcHelp.kt). The same five questions are answered in chat by jarvis_quick.py in both apps."),
    "/api/hardware/apply": ("ported", "Choose a setup, or forget the choice. Changes no model and no setting by itself: it lists the steps. Both apps hold choosing on a stale link; forgetting is not held."),
    "/api/hardware/create": ("ported", "One step of a chosen setup: make jarvis-chat / jarvis-long / jarvis-vision. ONE approval card (models_create, tier ask). Both apps post it only as a step read from the PC's own GET answer, and only the next step (hardware.rs step_request, Hardware.stepRequest)."),
    "/api/hardware/measure": ("ported", "Time each model of the setup on this PC and check it is all on the card. Both apps: one button, held on a stale link."),
    # The live focus-preset contract (the owner asked, 2026-10-10; #603/#611,
    # backend/jarvis_presets.py and presets.patch; the earlier work-setups design
    # note .dsh-scratch/android-verify/WORK-SETUPS-DESIGN-2026-10-10.md).
    "/api/work": ("ported", "The live focus-preset contract: the eight presets (General, General Uncensored, Coding, Agentic + Vision, Fast, Pictures & Screens, Documents & Notes, Medical Expert), each with what it is for, which model and card it uses, its context, cost, what it is honestly worse at and the one apply block; the detected cards, questionnaire, 1/2/3-GPU recommendations, chosen preset and active lane, in the PC's own words. It replaced the five old work setups (backend/jarvis_presets.py, presets.patch; docs/JARVIS-API.md section 145). Phone: net/FocusPresets.kt (GET /api/work), drawn by FocusPresetsPlate.kt inside the Hardware plate. Desktop: src-tauri/src/focus_presets.rs get_focus_presets (quickbar chip and Settings -> Focus presets, focus-presets.js)."),
    "/api/work/apply": ("ported", "Apply ONE focus preset after the owner's single switch_model approval card: start the named lane on demand, point chat at it, switch the model and save the chosen preset; pending/heavy-mode presets refuse and any failure rolls lane and preset back (backend/jarvis_presets.py apply_preset, presets.patch; JARVIS-API section 145). Desktop: src-tauri/src/focus_presets.rs apply_focus_preset, posted only by the one \"Use this preset\" action, held on a stale link. Phone: net/FocusPresets.kt APPLY_PATH (/api/work/apply), posted by JarvisRuntime.useFocusPreset through the contract's apply_route, held on a stale link; both re-read the contract afterwards. Both apps call it. The SIXTH \"cloud\" row is the one part that is PC-only: it carries needs_provider, the service is chosen on the PC only (rule 3: a key is added on the PC, so a service chosen from the phone would be one it cannot see), and only the desktop HUD draws and applies it - cloud_preset is deliberately absent from `presets`, so the phone's five-row list never receives it."),
    "/api/presets": ("deliberate", "The GET alias of /api/work - the same live focus-preset contract, answered by the same function (backend/jarvis_presets.py install(): both paths serve live_status()), so this is a spelling, not a second feature. It is DELIBERATELY not called by the phone: the phone reads the canonical /api/work (net/FocusPresets.kt), and the alias exists for the desktop HUD's left-rail preset list (the OWNER'S ASK of 2026-10-21), whose window holds no token and reads through the fixed shell allowlist (jarvis-desktop/src-tauri/src/hud_proxy.rs HUD_GET_PATHS -> hud_get /api/presets; src/jarvis_hud.html renderPresets()). The feature itself is in both apps; only one surface spells the route this way. Applying is /api/work/apply, already classified above."),
    # Rearranging the screens by chat (2026-12-06). Each screen reads the layout
    # commands waiting for IT (device=desktop or device=phone), applies them
    # through its own layout rules and answers once.
    "/api/ui/commands": ("ported", "The waiting layout commands for ONE screen. The desktop reads device=desktop (hud-chat-layout.js, through the HUD proxy) and the phone reads device=phone (net/ChatLayout.kt); each applies a command through its own layout rules, never while its link is stale."),
    "/api/ui/commands/result": ("ported", "The screen's one answer to a layout command: did it, or why not, in plain words. The desktop sends it through hud_ui_command_answer (the device fixed in Rust); the phone sends it from JarvisRuntime.applyUiCommands with device=phone."),
    "/api/presets/recommend": ("ported", "What the focus presets should change to, worked out from this PC's graphics cards and the models it has ALREADY measured (the model advisor, 2026-10-28). It changes NOTHING and raises no card. Desktop: the Brain's Model card, under \"Preset recommendation\" (brain.rs brain_model_recommend; jarvis-desktop/src/model-advisor.js). Phone (since 2026-12-12, the owner's ask for full parity): the Brain's \"Preset suggestions\" plate (net/PresetAdvice.kt, PresetAdvicePlate.kt; jarvis_model_recommendations.PHONE_POSTS). Not a catalogue: it compares only models already measured on the PC. Applying an answer is the already-ported /api/work/apply, with that route's ONE existing card. JARVIS-API section 160.3."),
    "/api/presets/recommend/opinion": ("ported", "The owner's own note about a proposed preset change, which revises the recommendation before they approve it (the model advisor, 2026-10-28; the owner's words: \"i can approve or give my opinion and atlas can change the preset recommendations then i approve\"). It applies nothing and raises no card. Desktop: the Brain's Model card's \"Tell Atlas what you think\" box (brain.rs brain_model_recommend; jarvis-desktop/src/model-advisor.js). Phone (since 2026-12-12): \"Send my opinion\" on the \"Preset suggestions\" plate, at most 500 characters (net/PresetAdvice.kt). JARVIS-API section 160.3."),
    "/api/work/recommend": ("planned", "What setup to OFFER for the owner's own words, and the sentence to say. It SWITCHES NOTHING: the answer carries switched: false, and acting on it is the owner's tap - the switch itself is the existing /api/models/switch card. Phone: the screen and the parse are built (net/WorkSetups.kt, HardwarePlate.kt WorkSetupsSection), but the request is NOT wired: `JarvisRuntime.offerWorkSetup` is the only thing that posts this route and nothing calls it, so the offer panel can never be populated (tools/check_parity.py's UNREACHABLE, 2026-10-11). Desktop: still to build. The offer is deliberately NOT wired into the chat turn yet: that seam is jarvis_hud.py's chat route, which this feature's patch does not touch."),
    # The presets (owner decision 2026-10-18; backend/presets.patch,
    # jarvis_presets.py; contract #603, lane/apply #611). The phone half is
    # wired; the desktop draws the same contract but its apply bridge is
    # deliberately disabled until wired, so this one is planned for the
    # desktop too - not phone-only.
    "/api/media-index": ("ported", "Searchable recordings and videos (F5 S2, the owner's decision of 2026-10-19: readable transcript text kept, ON by default; backend/jarvis_media_index.py; JARVIS-API section 149; the route is installed by the drop-in folder plugins/ready/media-index/, with no patch and no core edit): GET reads the switch, the stored counts, how many recordings are still waiting, and the PC's own disclosure words; POST {\"enabled\"} turns it OFF at once or asks to turn it back ON (ONE normal approval card, change_own_config, tier ask - nothing written before a yes); POST {\"action\": \"delete\"} is the one Delete of the stored words and the index file, which is never in a backup. The chat path works from BOTH apps (the existing my_files action search_media, the existing read_files_readonly tier, and the spoken switch); the desktop has the Settings card (jarvis-desktop/src-tauri/src/media_index.rs, media-index-settings.js). Since 2026-12-12 the phone shows the card READ-ONLY inside its Folders row (net/MediaIndex.kt, ui/screens/MediaIndexPlate.kt): the PC's state line, the counts and the disclosure. The PC refuses a phone's POST (from_this_pc), so the switch is spoken in chat and Delete stays on the PC. Nothing in either app ever sees a word from a recording through this route: it is a switch, counts and the one Delete."),
    "/api/big-coder": ("ported", "The big coding model's ON/OFF switch (backend/jarvis_big_coder.py, route added by backend/big-coder.patch; JARVIS-API section 126): read the switch, ask for ON (ONE change_own_config approval card, tier ask, decided in the ordinary queue), OFF at once. Desktop: Settings -> Big model -> \"The big coding model (30B coder)\" (big_coder.rs, big-coder-settings.js). Phone (since 2026-12-12, the owner's ask for full parity): the same switch inside the \"Big model (slow)\" plate (net/BigCoder.kt, BigCoderPlate.kt), ON held on a stale link, OFF never. Neither app sends {\"action\"}: starting or stopping the mode stays the model's own separate call. ARCHITECTURE.md section 8."),
    "/api/schedule": ("ported", "Coming up: timers, alarms, reminders, repeating jobs with their next time, and the to-do list (backend/schedule.patch, the owner's decisions of 2026-09-25; JARVIS-API section 21). Desktop: the Brain's Work tab (brain/schedule.rs brain_schedule, Brain only; the words taken out in Rust while the private lists are hidden) and the toast when a job goes off (stream.rs -> toast_fired, `?id=`). Phone: Brain, Coming up (ComingUpPlate.kt, net/Schedule.kt) and the notification when a job goes off (JarvisRuntime.onScheduleEvent -> ScheduleNotifier, `?id=`)."),
    "/api/schedule/upcoming": ("ported", "The ONE Coming up read both apps draw - the PC decides the today/tomorrow/this-week/overdue groups and neither app re-implements them (PR-S2, 2026-11-30); the phone caches the last answer for an offline read and nudges with a periodic WorkManager job, never an exact alarm."),
    "/api/schedule/act": ("ported", "ONE job: pause, resume, delete, done, and (2026-09-25) Snooze 10 minutes on something that just went off - the same buttons in both apps (adding time to a timer is said or typed to Atlas); the phone's notification and the Windows toast carry Snooze too. No card. The one list form, also since 2026-09-25: clearing ONE named list after \"are you sure?\", with the count the app showed (brain_schedule_clear_list, JarvisRuntime.clearList). Both apps hold every one on a stale link (brain_schedule_act, JarvisRuntime.scheduleAct)."),
    "/api/briefing": ("ported", "The morning briefing (backend/briefing.patch, the owner's decisions of 2026-09-25; JARVIS-API section 22): the latest one, the briefing jobs and what a briefing includes. Desktop: Brain -> Work (brain/briefing.rs brain_briefing; the lines taken out in Rust while the private lists are hidden) and Settings -> Morning briefing (get_briefing_setup, the briefing itself taken out). Phone: Brain -> Morning briefing (BriefingPlate.kt, net/Briefing.kt). Setting one up and stopping one use /api/schedule/add and /act with kind \"briefing\" in both apps (set_briefing / stop_briefing, JarvisRuntime.setBriefing / stopBriefing), held on a stale link."),
    "/api/briefing/senders": ("ported", "\"Show who new emails are from\" in the morning briefing (on by default, the owner's decision of 2026-09-25): OFF is immediate, ON is ONE approval card on the PC (change_own_config). Desktop: Settings -> Morning briefing (brain/briefing.rs set_briefing_senders). Phone: Brain -> Morning briefing (BriefingPlate.kt, JarvisRuntime.setBriefingSenders). Both hold ON on a stale link and let OFF through; its state rides on GET /api/briefing."),
    "/api/briefing/now": ("ported", "\"Brief me now\": one put together on the PC without the model; with {\"missed\": true} (2026-09-25) \"What did I miss?\" - the same builder since the owner last talked to Atlas. Reads in both apps, so not held on a stale link (brain_briefing_now, JarvisRuntime.briefingNow / briefingMissed)."),
    "/api/today/cockpit": ("ported", "The Today board (GTD-2, 2026-10-18; ported to the phone on 2026-10-31 (the parity audit's G1, the one real phone gap): backend jarvis_today.py, answered on the already-wrapped jarvis_brain_reads.py: GET, plus ONE POST for its own switch): due reminders from the one scheduler, the first open step of each active goal and project work list, and \"you said you would\" proposals found ONLY in the owner's own words (temporary and crisis chats never read; Atlas's and tool words never read; no model call) - the whole answer withheld while the private lists are hidden or App lock is on, and the proposal shelf OFF until the owner turns it on (POST {\"enabled\": true|false}: OFF is immediate, ON is ONE change_own_config card at tier ask). Nothing is created from a proposal without a tap, and a tap only copies a \"Remind me to ...\" prompt for the owner to send. Desktop: Brain -> Work -> Today (brain/schedule.rs brain_schedule adds it under `cockpit`; brain_schedule_set_unspoken for the switch; the board's words taken out in Rust by redact_list while the private lists are hidden). Phone: Brain -> Work -> Today (net/Today.kt's cockpit contract reads the route; ui/screens/TodayPlate.kt draws the same three sections and the same words at the bottom of its Today plate; JarvisRuntime.todayCockpit asks with ?hidden=1 while the private lists are hidden, and JarvisRuntime.setTodayUnspoken only ASKS for the switch - OFF at once, ON is the PC's ONE change_own_config card, never decided by either app; the phone's 10-minute Snooze is the same action as the desktop's presets). Both callers: jarvis-desktop/src-tauri/src/brain/schedule.rs (brain_schedule adds the board under `cockpit`, brain_schedule_set_unspoken for the switch) and jarvis-client (net/Today.kt, ui/screens/TodayPlate.kt, JarvisRuntime.todayCockpit/setTodayUnspoken). Also NOT built, said plainly: rollover_cards is always [] - a Today card is a repeating rule with no per-day done state to roll over."),
    "/api/schedule/add": ("ported", "One to-do item, in the owner's own words - on a named list (\"shopping\") from that list's own Add box since 2026-09-25 - or one morning briefing that repeats (since 2026-09-25). Both apps add only these two here (brain_schedule_add_todo and Settings' set_briefing; JarvisRuntime.addTodo and setBriefing), held on a stale link; timers, reminders and tell-me-whens (kind tellme, since 2026-09-25) are set by saying or typing them to Atlas, and a repeating job's approval card is raised by the PC."),
    "/api/offers": ("ported", "When Atlas speaks up by itself (2026-12-24; JARVIS-API \"When Atlas speaks up\"): a few seconds after an answer each app asks the PC once whether there is one thing to bring up, and the PC decides (jarvis_offers.py; one a day for everything). The app sends ids of looks it shows, never a word of the chat, and a button only sends ordinary words. Desktop: the card above the chat box (src/offers.js, brain/offers.rs offers_pause / offers_claim) and the switches in Settings, How Jarvis talks (offers_status, set_offers, src/offers-settings.js). Phone: the card above the box on Home (OfferCard in OffersPlate.kt, JarvisRuntime.offerAfterAnswer) and the same switches in the same card (OffersPlate). Reads and switches with no card, so neither app holds them on a stale link."),
    "/api/promise": ("ported", "Reminder offers for a promise in chat (2026-12-13; JARVIS-API \"Reminder offers for a promise in chat\"): the PC reads ONE typed line with plain code and offers one reminder; only the owner's tap sets it up, through /api/schedule/add, held on a stale link. Never asked for pasted text, voice, captions, shared text or Incognito and temporary chats. Desktop: the strip above the chat box (src/promise-offer.js, brain/promise.rs promise_offer / promise_remind / promise_not_now) and the switch in Brain -> Work -> Coming up (promise_status, set_promise_offers). Phone: the card under the answer (JarvisRuntime.considerPromise / acceptPromiseOffer / declinePromiseOffer) and the switch at the end of Coming up (PromiseSwitchPlate.kt, JarvisRuntime.setPromiseOffers). The switch is immediate both ways with no card, so neither app holds it."),
    "/api/search": ("ported", "Web search (backend/web-search.patch, the owner's decisions of 2026-09-25; DeepSeek added as an opt-in sixth on 2026-10-23; JARVIS-API section 23): the six providers with the PC's own \"why use this one\" lines, which is chosen, whether each is ready, the SearXNG address, \"Ask before every web search\" and Whoogle's reason for being left out. Desktop: Settings, Web search (web_search.rs get_web_search, settings window only). Phone: Settings, Web search (WebSearchPlate.kt, net/WebSearch.kt). An Exa, Tavily, Brave or DeepSeek key is typed on the desktop only, straight into Credential Manager - there is no route for one (ARCHITECTURE section 8)."),
    "/api/email/sending": ("ported", "Sending email (backend/email-send.patch, the owner's decision of 2026-09-25 after the Muse audit; JARVIS-API section 26): whether sending is set up, from which address, through which server - the PC's own line, never the password. Desktop: Settings, Sending email (email_sending.rs get_email_sending, settings window only). Phone: Settings, Sending email (EmailSendingPlate.kt, net/EmailSending.kt). Each email itself is an ordinary approval card in both apps (/api/pending), shown in full; the desktop's widget sends an email's Approve to the Atlas bar."),
    "/api/search/settings": ("ported", "ONE web search setting per request: the provider or the SearXNG address (at once), \"Ask before every web search\" on (at once) or off (ONE approval card, stop_asking_before_every_web_search). Both apps hold it on a stale link (set_web_search, JarvisRuntime.setWebSearch)."),
    "/api/accounts/addresses": ("deliberate", "The ADDRESSES of the owner's accounts (backend/accounts.patch, jarvis_accounts.py; the owner's decision of 2026-10-06: \"anything needing a key or a sign-in should be settable in the Atlas app itself\", desktop only): the mail server, its port and mailbox, the sending server, its port and how the email is encrypted, the Home Assistant address and the calendar's CalDAV address - read, and ONE saved at a time, in accounts.json beside web-search.json (the shape already proved for the SearXNG address, and deliberately NOT Credential Manager: a store-sourced value is redacted by exact value, which would swallow a host name). ADDRESSES ONLY: the four secrets are entered on the PC and live in Windows Credential Manager, and the route refuses every name but the eight. Desktop: Settings, Accounts (account_addresses.rs get_account_addresses / save_account_address, account-secrets-settings.js; a save held on a stale link). The phone has no such page - deep config editing stays off it, and the phone is never asked for an account secret (CLAUDE.md). ARCHITECTURE.md section 8."),
    "/api/email/tidy": ("ported", "\"Inbox tidy by voice\" (backend/inbox-tidy.patch, jarvis_inbox_tidy.py; the owner's decision of 2026-09-28; JARVIS-API section 95): archive, star, mark as read or move to Trash a checked list of emails. The tidy itself is asked for in chat and decided on ONE ordinary approval card that lists every email (/api/pending; shown verbatim, and the desktop's widget sends its Approve to the Atlas bar). This route is the status: whether a tidy is open to Undo, as counts and the PC's own words - never a sender or a subject. A read, not held on a stale link. Desktop: the Undo strip under the Atlas bar's input (brain/inbox_tidy.rs inbox_tidy_read, inbox-tidy.js; the words taken out in Rust while Atlas is locked or the lists are hidden). Phone: the Undo strip on Home (net/InboxTidy.kt, HomeScreen.kt InboxTidyPlate, JarvisRuntime.refreshInboxTidy)."),
    "/api/email/tidy/undo": ("ported", "Inbox tidy: Undo within 10 minutes - one tap, no card; it puts back exactly what the last tidy changed. Held on a stale link and while the words are hidden, in both apps (the button greyed, and the desktop's Rust and the phone's runtime refuse too). Desktop: brain/inbox_tidy.rs inbox_tidy_undo. Phone: JarvisRuntime.inboxTidyUndo."),
    "/api/reach": ("ported", "\"What Atlas can reach\" (backend/reach.patch, jarvis_reach.py; the Muse audit, 2026-09-25; JARVIS-API section 24): every way Atlas can reach something outside itself, whether each is on, where it goes (a host only) and whether it asks first, written by the PC from its settings - never by the model. A read, not held on a stale link. Desktop: Settings, What Atlas can reach (reach.rs get_reach, settings window only). Phone: Settings, What Atlas can reach (ReachPlate.kt, net/Reach.kt)."),
    "/api/asks_first": ("ported", "\"What asks first\" (backend/asks-first.patch, jarvis_asks_first.py; the owner's decisions of 2026-09-26 after the approvals audit; JARVIS-API section 32): every action and whether it asks first, grouped, in the PC's words, the lights setting, and whether this request may loosen (only one from the PC). A read, not held on a stale link. Desktop: Settings, What asks first (asks_first.rs get_asks_first, settings window only). Phone: Settings, What asks first (AsksFirstPlate.kt, net/AsksFirst.kt)."),
    "/api/asks_first/tier": ("ported", "\"Ask me first\" on ONE action of the short safe list (four reads, three note writes). Stricter ({\"ask\": true}) at once, no card, never held - both apps. Looser ({\"ask\": false}) is the desktop's only: one loosen_what_asks_first card that needs Windows Hello on the PC, held on a stale link (set_asks_first); the phone never sends it (AsksFirst.stricterBody) and the PC refuses it from any device but itself, and refuses the card's approval from any other device too (jarvis_owner_check.PC_ONLY_ACTIONS; ARCHITECTURE section 8). The same route carries \"Reading a website you named\" (2026-12-12, {\"action\": \"browser_read_named\", \"mode\": \"ask\"|\"app\"|\"file\"}): \"ask\" from both apps (set_browser_trust, JarvisRuntime.browserAlwaysAsk), the other two the desktop's only, with the same card and Windows Hello."),
    "/api/asks_first/lights": ("ported", "\"Lights, plugs and fans without a card\" (off by default): ON is ONE approval card on the PC (change_own_config), OFF is immediate. Both apps hold ON on a stale link and let OFF through (set_lights_without_card, JarvisRuntime.setLightsWithoutCard); its state rides on GET /api/asks_first."),
    "/api/asks_first/tools": ("ported", "\"Offer this to the AI model\" on the four reading tools (the owner's answer of 2026-09-27, ease-of-use audit): a DIFFERENT thing from /api/asks_first/tier - whether a tool is offered to the model AT ALL ([tools].enabled), never whether it asks first. {\"enabled\": true} is the desktop's only: one enable_reading_tool card that needs Windows Hello on the PC, held on a stale link (set_tool_enabled); the PC refuses it from any device but itself, and refuses the card's approval from any other device too (jarvis_owner_check.PC_ONLY_ACTIONS). {\"enabled\": false} is instant, and since 2026-11-25 ONE name of it is the phone's too (Full GitHub Mode, slice 1): the phone sends OFF for exactly one name, github_mode, through JarvisRuntime.turnOffGithubMode (net/JarvisApi.kt, drawn by AsksFirstPlate.kt) - it never sends {\"enabled\": true}, never sends any other name, and never touches a per-tool switch, so every PER-TOOL switch stays desktop-only by CLAUDE.md's standing rule against deep config editing on the phone. The state rides on GET /api/asks_first's \"tools\" key, of which the phone reads only the github_mode object and none of the per-tool switches. ARCHITECTURE section 8, and its GitHub entry says the same."),
    "/api/guardian/snapshots": ("ported", "The copies the file guardian took of a file before Atlas changed it, newest first and bounded. The desktop reads them in Brain -> Projects -> File history (brain/guardian.rs); since 2026-12-12 (the owner's ruling) the phone reads them too, in Brain -> Your projects and goals -> File history (net/FileHistory.kt, JARVIS-API section 140.6), and the PC no longer refuses the paired phone. Both apps hide the list whole under App lock and the hidden lists."),
    "/api/guardian/diff": ("ported", "The bounded unified difference between one saved version of a file and the file now. Both apps ask for it when the owner presses Show the difference: the desktop through brain/guardian.rs guardian_diff, the phone through net/FileHistory.kt (2026-12-12, JARVIS-API section 140.6)."),
    "/api/guardian/restore": ("ported", "Put one saved version of a file back. POST only; the PC raises the EXISTING undo_action card and changes nothing without a person's yes. Both apps send the row's own path and sha_before and wait up to twenty minutes for the card: the desktop through brain/guardian.rs guardian_restore, the phone through net/FileHistory.kt (2026-12-12, the owner's ruling; JARVIS-API section 140.6)."),
    "/api/folders": ("ported", "\"Folders Atlas may look in\" (backend/documents.patch, jarvis_documents.py; the owner's decisions of 2026-09-26: asking about PDFs and Word files, and the Notion import; JARVIS-API section 35): the list, in the PC's words, whether this request may add (only one from the PC), a waiting card, and whether PDF and Word reading is installed. A read, not held on a stale link. Desktop: Settings, Folders Atlas may look in (folders.rs get_folders, settings window only). Phone: Settings, Folders Atlas may look in (FoldersPlate.kt, net/Folders.kt). Asking about the files is ordinary chat from either app (the my_files tool runs on the PC)."),
    "/api/folders/remove": ("ported", "Take ONE folder off the list: at once, no card, never held on a stale link - it only lets Atlas see less. Desktop: remove_folder (folders.rs). Phone: Remove on each folder (JarvisRuntime.removeFolder)."),
    "/api/folders/add": ("deliberate", "Adding a folder is the PC's alone (the owner's decisions of 2026-09-26; the feasibility audit's guardrail 1: \"one folder list, PC only\"): the desktop opens the Windows folder picker in Rust and the PC raises ONE approval card; the PC refuses the route from any other device (jarvis_owner_check.from_this_pc). A phone has no view of the PC's folders to pick from. ARCHITECTURE.md section 8."),
    "/api/memory/import_chats": ("deliberate", "\"Bring in chats from ChatGPT, Claude, Gemini or DeepSeek\" (the owner's choice of 2026-09-28, the research audit's idea 13; docs/JARVIS-API.md section 85; backend jarvis_history_import.py, import_history.py, history-import.patch): where a run on the PC is, as counts. The PC's alone: the export is a file on the PC, picked with the Windows file picker in Rust (brain/history_import.rs), and the run is started only from the PC. The phone shows what it makes - one card per possible fact - in its review queue, like any other card. ARCHITECTURE.md section 8."),
    "/api/memory/import_chats/start": ("deliberate", "Start reading an export on the PC (this PC only; the PC refuses any other device with 403): it only PROPOSES - every fact waits for its own yes, nothing is saved by itself. Held on a stale link. The phone has no file on the PC to choose. ARCHITECTURE.md section 8."),
    "/api/memory/import_chats/cancel": ("deliberate", "Stop an import after the chat being read; never held (it only does less). Only the desktop starts one, so only the desktop shows Stop. ARCHITECTURE.md section 8."),
    "/api/folders/import": ("deliberate", "Bringing in a Notion export is the PC's alone: the .zip is a file on the PC, picked with the Windows file picker in Rust and unzipped into a listed folder there; the PC refuses the route from any other device. ARCHITECTURE.md section 8."),
    "/api/notion/sync-preview": ("deliberate", "Comparing a LATER Notion export with the Obsidian vault is the PC's alone (2026-12-06): the .zip is a file on the PC, picked with the Windows file picker in Rust (the page never names a path), and the PC refuses the route from any other device. The phone's own Notion door takes an uploaded .zip id and a vault id and never types a path; a phone screen for syncing a later export through that door is a named follow-up. ARCHITECTURE.md section 8, \"Syncing a later Notion export is PC-only routes for now\"."),
    "/api/notion/sync": ("deliberate", "Applying the owner's answers to a later Notion export (2026-12-06): one of keep-mine, take-Notion's or keep-both per changed note, behind ONE import_notion_export approval card, with a backup kept and a receipt that undoes it. PC-only for the same reason as /api/notion/sync-preview, and held on a stale link in Rust. ARCHITECTURE.md section 8."),
    "/api/sky": ("ported","The sun, the moon and the weather behind the animal faces and the robot (backend/sky.patch, jarvis_sky.py; the owner's decisions of 2026-09-28; JARVIS-API section 89). GET reads the settings and the weather now as five numbers, with the PC's own words; the phone and the desktop each work the sun and moon out themselves (sky.js / face/Sky.kt, held equal by sky-golden.json). POST is ONE change: show on or off and forget the town at once from either app; the weather source (off and Home Assistant at once, Open-Meteo ONE approval card). The town itself is typed on the PC only - the backend refuses it from any other device, and the phone has no field for it (docs/ARCHITECTURE.md section 8). Desktop: Settings, Animal options, Sun, moon and weather (sky.rs get_sky/set_sky; the Widget and the floating face read it too, sky-feed.js). Phone: Appearance, Animal options, Sun, moon and weather (SkyPlate.kt, net/SkySettings.kt)."),
    "/api/animal": ("ported","Animal options (backend/animal.patch, jarvis_animal.py; the owner's decisions of 2026-09-28, JARVIS-API section 93): \"Keep the animal still\" and the animal's behaviour switches (listening nods, focus buddy, small acknowledgements, petting, cute idle moments, doze in quiet hours, seasonal touches; for every character face, the robot included), kept on the PC and shared by both apps - GET reads every switch with the PC's words; POST is ONE switch, at once, no card either way (turning one on waits for a live link). The same values ride in GET /api/appearance as `animal`, so the appearance event both apps follow repaints every face. Sharpness and frame rate stay per device (never sent). Desktop: Settings, Animal options (animal.rs get_animal/set_animal/migrate_animal_still, animal-settings.js; jarvis-link.js keeps the values for the face frames). Phone: Appearance, Animal options (AnimalOptionsPlate.kt, net/AnimalOptions.kt; JarvisRuntime.animalOptions/setAnimalOption)."),
    "/api/stories": ("ported", "The Story desk (backend/jarvis_story_desk.py and jarvis_story_people.py, the drop-in plugins/ready/story-desk; 2026-12-25, JARVIS-API section 268): the owner's family recordings, transcripts, profiles and pages, on this PC only. GET is one view (desk, person, recording, audio, file, page); POST is ONE thing named by `do`. Desktop: the Story desk window (stories.rs, stories.js). Phone: the Story screen (net/StoryDesk.kt, ui/screens/Story*.kt)."),
    "/api/view_copy": ("deliberate", "View copy (backend/jarvis_view_copy.py, the drop-in plugins/ready/view-copy; 2026-12-26, JARVIS-API section 271): one locked file of ticked chat messages or Story desk pages, written to a folder on this PC. Desktop only for now: the file is made where it is saved. ARCHITECTURE.md section 8."),
    "/api/my_lists": ("deliberate", "The PC card for the subscription list and Facebook drafts (backend/jarvis_my_lists.py, plugins/ready/my-lists; 2026-12-26, JARVIS-API section 272). Both apps change the same lists by chat and Atlas Live; the buttons are on the PC only for now. ARCHITECTURE.md section 8."),
    "/api/watch-along": ("ported", "Watching a video together (backend/jarvis_watch_along.py, the drop-in plugins/ready/watch-along; 2026-12-23, JARVIS-API section 265): GET is what is being watched and the switches, POST is ONE thing (start, stop, at, mark, learn, save_notes, settings). Desktop: Brain, Work (brain/watch_along.rs, watch-along.js) and the bar's strip. Phone: the Quiz page's block and Home's sign (ui/screens/WatchAlongBlock.kt, net/WatchAlong.kt). `clock` is the phone's alone: it says where a video on the phone is, while the PC reads its own (ARCHITECTURE section 8)."),
    "/api/face-extras": ("ported","The Face studio (backend/jarvis_face_extras.py, on animal.patch's routes; the owner's decisions of 2026-12-22, JARVIS-API section 263): what the face wears, the place behind it, \"Let Atlas choose\", the 12 holiday looks, hanging out on the screen, roaming, the helpers and the small touches. GET reads every option with the PC's words; POST is ONE change, at once, no card either way (taking something away never waits for a live link; the rest does). The values both apps draw from ride in GET /api/appearance as `animal.extras`, so the appearance event repaints every face. Desktop: the face page's Face studio (animal.rs get_face_extras/set_face_extra, face-studio.js). Phone: Appearance or Settings, Face studio (ui/screens/FaceStudioScreen.kt, net/FaceStudio.kt; JarvisRuntime.faceStudio/setFaceStudio)."),
    "/api/manner": ("ported","How Atlas talks (backend/manner.patch, the owner's decision of 2026-09-25; JARVIS-API section 27): warm and brief (the default) or plain, with the PC's own words. GET reads it; POST is ONE change, at once, with no approval card either way - it changes only how answers are worded. Both apps hold the change on a stale link. Desktop: Settings, How Atlas talks (plain_errors.rs get_manner/set_manner, settings window only). Phone: Settings, How Atlas talks (MannerPlate.kt, net/Manner.kt)."),
    # "Anti-Slop filter" (2026-10-28; JARVIS-API section 159, backend
    # jarvis_antislop.py). Both apps call the ONE route: GET reads the whole
    # state, POST is ONE change (the master switch, one scope, the mode, the
    # Delivery Gate switch or a dial) at once, with no approval card either way
    # and no model call - it filters the wording of an answer, opens no way out
    # of the PC, reads no folder and takes no action. Desktop: Settings, How
    # Atlas talks, Anti-Slop filter (src-tauri/src/antislop.rs
    # get_antislop/set_antislop, settings window only; the card itself is
    # src/antislop-settings.js + src/antislop.js). Phone: Settings, How Atlas
    # talks (net/Antislop.kt, ui/screens/AntislopPlate.kt, JarvisRuntime
    # setAntislop/setAntislopMode) - the master switch, the During/After mode
    # and the em-dash box. The three scopes, the Delivery Gate switch and the
    # three Liveliness dials are the desktop card's on purpose: the phone is a
    # settings MIRROR, not a second editor, and it grows no catalogue
    # (ARCHITECTURE section 8, and the row in its one-sided-on-purpose table).
    # The read-only POST /api/antislop/audit is in BACKEND_ONLY below.
    # Hands-free mode (2026-11-04; JARVIS-API section 191; backend
    # jarvis_handsfree.py, plugins/ready/handsfree). GET reads the switch, the
    # answer window, the closed vocabulary and whether a phone can take a text;
    # POST is the switch itself: OFF at once and cardless, ON one ask-tier card
    # (`handsfree_enable`) through the ordinary approval path. BOTH apps call
    # this one route - the owner asked for the switch "from chat, Atlas Live,
    # or Settings" - so it is ported. Desktop: Settings, Hands-free mode
    # (src-tauri/src/handsfree.rs get_handsfree/set_handsfree, settings window
    # only, drawn by src/handsfree-settings.js). Phone: net/Handsfree.kt's
    # lenient read, JarvisRuntime.refreshHandsfree/setHandsfree, drawn by
    # ui/screens/HandsfreeSection.kt and Home's status line. The phone's answer
    # clip (/api/handsfree/answer) and its own word on a text it sent
    # (/api/phone/result) stay PHONE-ONLY below: the phone is the ears and the
    # SMS hand, and a client never transcribes (CLAUDE.md).
    "/api/handsfree": ("ported", "Hands-free mode's one switch (2026-11-04; "
                       "JARVIS-API section 191; jarvis_handsfree.py, "
                       "plugins/ready/handsfree). GET is a read of the switch, the "
                       "60-second answer window, the closed yes/no vocabulary, "
                       "whether a voice print is enrolled, whether a phone can take "
                       "a text, and the newest read-out; POST {\"enabled\": bool} "
                       "turns it OFF at once and cardless, and ON through ONE "
                       "ask-tier card (`handsfree_enable`, a risky approval) that a "
                       "person answers - this route never decides that card. Desktop: "
                       "Settings, Hands-free mode (src-tauri/src/handsfree.rs "
                       "get_handsfree/set_handsfree, settings window only, drawn by "
                       "src/handsfree-settings.js). Phone: net/Handsfree.kt's "
                       "lenient read, JarvisRuntime.refreshHandsfree/setHandsfree, "
                       "drawn by ui/screens/HandsfreeSection.kt and Home's status "
                       "line. The answer and result routes are PHONE-ONLY below."),
    # Smart memory (2026-12-13; JARVIS-API section 19; backend
    # jarvis_smart_memory.py): five yes/no switches, no card either way.
    "/api/self_review": ("ported", "Atlas's self-review (2026-12-21; JARVIS-API section 259; backend jarvis_review_runner.py, plugin install=handler): suggestions only - run, stop, mark a suggestion, choose when it may start by itself. Both apps draw it under Settings -> Learning, no card either way."),
    "/api/memory/smart": ("ported", "Smart memory's five switches (2026-12-13; JARVIS-API section 19; backend jarvis_smart_memory.py, plugin install=handler): skip passing questions, ask about old trivia, quieter recall, ask about facts Atlas never uses, ask about facts said twice. GET reads all five with the PC's own titles and details; POST is ONE switch at once ({switch, on}), with no approval card either way, because no switch removes a fact by itself - the tidy cards still ask. Desktop: Settings, Learning, Smart memory (src-tauri/src/smart_memory.rs get_smart_memory/set_smart_memory, src/smart-memory-settings.js). Phone: Settings, Learning, Smart memory (net/SmartMemory.kt, ui/screens/SmartMemoryPlate.kt, JarvisRuntime setSmartMemory), held on a stale link. The same five change by chat and Atlas Live (jarvis_quick CHANGE_BY_ASKING)."),
    "/api/antislop": ("ported", "The Anti-Slop filter (2026-10-28; JARVIS-API section 159; backend jarvis_antislop.py, vendoring the MIT-licensed miqdadbadjuber/anti-slop ruleset). GET reads the whole state (enabled, mode, scopes, dials, show_delivery_gate_on_ui_tasks); POST is ONE change at once, with no approval card either way and no model call - it filters the wording of an answer, opens no way out of the PC, reads no folder and takes no action. OFF costs 0 prompt tokens and rewrites nothing. Desktop: Settings, How Atlas talks, Anti-Slop filter (src-tauri/src/antislop.rs get_antislop/set_antislop, settings window only; the card is src/antislop-settings.js + src/antislop.js). Phone: Settings, How Atlas talks (net/Antislop.kt, ui/screens/AntislopPlate.kt, JarvisRuntime setAntislop/setAntislopMode), the master switch, the During/After mode and the em-dash box - the three scopes, the Delivery Gate switch and the dials are the desktop card on purpose (ARCHITECTURE section 8). The read-only POST /api/antislop/audit is in BACKEND_ONLY below."),
    # The Atlas-owned local calendar's four routes are declared ONCE, at the END
    # of this table (search `/api/calendar`): `planned`, because the phone calls
    # all four and the desktop's HUD card is the next slice. #983 declared them
    # here and #980 declared them there, so the chain merge left the same four
    # keys in this dict literal twice and the later one silently won - a Python
    # dict literal keeps the last, so the first note was dead text. Removed here
    # on 2026-10-29, so the note that is read is the only one there is.
    "/api/thinking": ("ported", "Per-model thinking levels (backend/thinking.patch, jarvis_thinking.py, Section 5.5): off, quick, deep, or auto per running model. GET reads running models and their supported levels; POST is ONE change with no approval card. Both apps hold the change on a stale link. Desktop: Settings, Thinking levels (plain_errors.rs get_thinking/set_thinking, thinking-settings.js). Phone: Settings, Thinking levels (ThinkingPlate.kt, net/Thinking.kt)."),
    "/api/voice/live": ("ported", "Atlas Live (backend/live.patch, jarvis_live.py; the owner's decision and answers of 2026-09-28; docs/LIVE-DESIGN.md; JARVIS-API section 63): a back-and-forth voice conversation - GET the session (fixed words and numbers, never anything said), POST start (no card; held on a stale link; refused until the owner's voice is trained), stop (never held), extend, resume, mute/unmute. Desktop: the Atlas bar's Live button and sign, the always-on-top badge and the tray row (live.rs, live-rules.js). Phone: Live screen, the Live microphone service and its notification (LiveScreen.kt, service/LiveService.kt, voice/LiveRules.kt)."),
    "/api/people/dossier": ("ported", "One person's read-only dossier through jarvis_people_crm.build_person_dossier() (Pillar 16/#540; JARVIS-API section 143; LM-4): their own saved facts, kept chat turns, mail headers, open to-dos and next shared event, in the module's own words. Desktop: the people_dossier command (brain/people.rs) and the card in brain.js, opened by clicking a person in People and things - withheld whole under App lock and the hidden lists, BEFORE the PC is asked. Phone: net/PeopleDossier.kt read under EntitiesPlate, inside the plate's own hidden section. Owner-only: the backend refuses another device before the module is imported or the name is read."),
    "/api/selection": ("deliberate", "The text the owner has highlighted in the window in front, read by the PC before the Atlas bar takes focus (Pillar 24-B; backend/jarvis_ui_control.py read_selection(), served by jarvis_brain_reads.py, JARVIS-API section 141). Desktop only, and one-sided on purpose: the phone cannot read the PC's selection - there is no screen to read it from, and a phone request to GET /api/selection is refused by the backend before anything is read (jarvis_owner_check.from_this_pc). The chip lives in the bar's own attachment strip. ARCHITECTURE.md section 8."),
    "/api/screen": ("ported", "\"Look at this\" and \"Watch with me\" (backend/screen.patch, jarvis_screen.py, jarvis_screen_win.py; the owner's decision of 2026-09-28; docs/SCREEN-DESIGN.md; JARVIS-API sections 62 and 96): GET the session (fixed words and minutes, never a program, a site, a title or a word from the screen), POST look, ask, start and extend - refused from any machine but the PC itself (a look is at the screen of the PC Atlas runs on) - and stop and drop from anywhere (they only make Atlas look less). Desktop: the Look at this key, the Atlas bar's Watch button and strip, the always-on-top badge and the tray row (look.rs, look-rules.js). Phone: reads it (GET, and the screen_watch event) to say on Home when Atlas is watching the PC, with Stop (POST stop, never held on a stale link); it never asks the PC to look or start - the PC refuses that from a phone - and its own looks at the phone's screen go through /api/chat (a screen_text part or a marked picture, JARVIS-API section 62.6), not through this route (HomeScreen.kt PcWatchingPlate, net/ScreenRules.kt)."),
    "/api/screen/picture": ("ported", "Picture mode for \"Look at this\" and \"Watch with me\" (backend/jarvis_screen_picture.py, answered by jarvis_screen.install; screen-picture.patch adds the gate lines; the owner's decision of 2026-09-29; docs/SCREEN-DESIGN.md; JARVIS-API section 96.1): a slow picture model on the PC's PROCESSOR that also looks at the picture of the screen on a one-card PC. GET reads the setting (on or off, whether it would work now, the measured seconds per look - never a guess - and the one PowerShell line that installs and measures the model); POST {\"enabled\"} turns it on (ONE approval card, screen_picture_enable, tier ask - nothing changes until a person says yes) or off (at once). Decided on the PC like every other approval-card switch, so both apps read and set it: the desktop in Settings, Look at this and Watch with me (look.rs screen_picture, look-settings.js, look-rules.js); the phone in Settings, Looking at your screen: pictures (net/ScreenPicture.kt, ScreenPicturePlate.kt). Neither app ever handles a picture for it."),
    "/api/browser/engine": ("ported", "The headless browser, Obscura (backend/browser-engine.patch, jarvis_browser_engine.py and jarvis_obscura.py; the owner's decision of 2026-09-29; JARVIS-API section 97): a browser with no window that Atlas may choose, per task, instead of the visible one for plain web reading, always with stealth on; it never types a password and stops at a captcha or a sign-in page it recognises. GET reads the setting (on or off, which browser Atlas uses by default, the install status in words, and the one PowerShell line that downloads one named release of Obscura and prints its checksums, without running it); POST {\"obscura\"} turns it on (ONE approval card, obscura_enable, tier ask - nothing changes until a person says yes) or off (at once, and it stops the program); POST {\"mode\"} picks Automatic, Visible or Headless at once. Decided on the PC like every other approval-card switch, so both apps read and set it: the desktop in Settings, Headless browser (browser_engine.rs, browser-engine.js, browser-engine-rules.js); the phone in Settings, Headless browser (net/BrowserEngine.kt, BrowserEnginePlate.kt). Neither app runs a browser, sees a web page or holds a proxy or an address for it."),
    "/api/sandbox": ("ported", "The data and maths sandbox's own switch (LM-1, LM-1C, 2026-10-18; backend/jarvis_sandbox_exec.py; JARVIS-API section 142; the route is installed by the drop-in folder plugins/ready/sandbox/, with no patch and no core edit): whether the AI model is OFFERED the small read-only Python tool at all. GET reads the switch, whether a card waits, and the PC's own line about what last happened (denied, timed out, refused); POST {\"enabled\"} asks for it to be turned on (ONE normal approval card, change_own_config, tier ask - nothing written until a person says yes) or off at once. Every one of the sandbox's refusals is unchanged by the switch. Both apps read and ask it: the desktop in Settings, Data and maths sandbox (sandbox_exec.rs, sandbox-settings.js, sandbox-rules.js); the phone in Settings, Data and maths sandbox (net/SandboxExec.kt, ui/screens/SandboxPlate.kt). Neither app ever runs a script, sees a file or handles a piece of data for it."),
    "/api/form-review/picture": ("ported", "The picture on the SECOND card of a browser plan that ends in a form-sending click (backend/form-review.patch, jarvis_form_review.py; the owner's decision of 2026-09-30; docs/FORM-REVIEW-DESIGN.md): GET ?id= returns {\"ok\": true, \"jpeg\": <base64>, \"width\", \"height\"} for the `detail.picture` id of a browser_form_submit card that still waits, else 404 {\"ok\": false}. A read, so never held on a stale link. Both apps fetch it when the card carries `detail.picture` and show it only inside the unlocked app, in full view; neither keeps it (the desktop: brain/form_review.rs, form-review.js; the phone: net/FormReview.kt). Not on the widget, a notification or the home-screen widget, which stay title-only."),
    "/api/screen/never-look": ("deliberate", "The Never look at list (backend/screen.patch, jarvis_screen.py; the owner's decision of 2026-09-28): programs and websites Atlas never looks at on THIS PC. The desktop reads it, adds to it at once (stricter) and asks to take an entry off (ONE approval card on the PC, because it loosens what Atlas may see); the PC refuses the route from any other device, and a phone has no view of the PC's programs to pick from. The phone keeps its OWN list of apps, on the phone (net/ScreenNever.kt). ARCHITECTURE.md section 8."),
    "/api/focus": ("ported", "Focus sessions (backend/focus.patch, jarvis_focus.py; the owner's decision of 2026-09-25; JARVIS-API section 31): the countdown, booleans and counts, and the last report card - never what was in front on the PC. A read, not held on a stale link. Desktop: Brain -> Work -> Focus session and the widget's countdown that tints on a drift (brain/focus.rs focus_status). Phone: Brain, Focus session (FocusPlate.kt, net/Focus.kt)."),
    "/api/chatbot/status": ("ported", "\"Talk to a chatbot for me\" (backend/chatbot-routes.patch, jarvis_chatbot_routes.py over jarvis_chatbot.py; the owner's decisions of 2026-09-27 and 2026-09-28; JARVIS-API section 87): the chatbots (Gemini listed, not built yet), which version runs (one card or two), and one conversation with its transcript - the chatbot's words and the summary marked outside text, never read aloud. A read, not held on a stale link. Desktop: Brain -> Work (brain/chatbot.rs chatbot_status; the goal and the transcript taken out in Rust while the private lists are hidden). Phone: Brain, Talk to a chatbot for me (ChatbotPlate.kt, net/Chatbot.kt) and the ongoing notification (JarvisRuntime.watchChatbot -> ChatbotNotifier). Signing in to the chatbot's account is on the PC only (ARCHITECTURE section 8)."),
    "/api/chatbot/start": ("ported", "Ask for a conversation: ONE approval card on the PC (gate action chatbot_session, tier ask, a risky approval); nothing is sent before a yes. Both apps hold it on a stale link (chatbot_start, JarvisRuntime.chatbotStart)."),
    "/api/chatbot/stop": ("ported", "Stop one conversation. Never a card, never held on a stale link - it only makes Atlas do less. Both apps (chatbot_stop, JarvisRuntime.chatbotStop), and the phone's ongoing notification's Stop (EventService ACTION_CHATBOT_STOP). Pause and Resume are /api/task/pause and /api/task/resume, already ported."),
    "/api/chatbot/compare/start": ("ported", "\"Ask several and compare\" (jarvis_chatbot_compare.py through jarvis_chatbot_routes.py; the owner's decision of 2026-09-28): two or more chatbots asked the same goal, ONE approval card (gate action chatbot_session, a risky approval) listing every chatbot by name and address, one conversation each, one after another, ONE summary at the end (agree, disagree - who said what -, sources not checked by Atlas, who dropped out), outside text. Both apps hold it on a stale link (chatbot_compare_start, JarvisRuntime.chatbotCompareStart). The comparison rides on GET /api/chatbot/status (`compare`, `?compare=`)."),
    "/api/chatbot/compare/stop": ("ported", "Stop the whole comparison. Never a card, never held on a stale link. Both apps (chatbot_compare_stop, JarvisRuntime.chatbotCompareStop), and the phone's ongoing notification's Stop carries the comparison's id (EventService ACTION_CHATBOT_STOP). Pause and Resume are /api/task/*, acting on the whole comparison."),
    "/api/chatbot/limits": ("ported","New limits for a running or paused conversation: a NEW card; nothing changes unless a person says yes. Both apps hold it on a stale link (chatbot_limits, JarvisRuntime.chatbotLimits) and change the same three things: the most messages, the most minutes and the never-send words."),
    "/api/chatbot/money": ("ported", "The monthly MONEY limits and the price list of the chatbot driver's API services, set from the app (docs/ACCOUNT-KEYS-DESIGN.md decisions 1 and 3, the owner's approval of 2026-10-06; backend/jarvis_chatbot_limits.py, chatbot-limits.patch; JARVIS-API section 87.4.1): GET reads every service's limit, what is spent, what is left and its model's price WITH where that number came from and when it was set (every default marked UNVERIFIED); POST sets ONE change. RAISING a limit is a loosening - ONE approval card naming the service and both amounts (gate action raise_api_limit, tier ask) - and it is answered with Windows Hello on the PC or with the asking phone's own fingerprint or PIN, a fresh signature per raise (signed approvals; the owner's change of 2026-10-11 to his 2026-09-28 'set on the PC'); LOWERING one, REMOVING one, correcting a price and resetting one only tighten or correct, so they need no card at all and may come from either app (gate action lower_api_limit, tier auto; a price has no gate action, because an estimate that is corrected spends nothing). Two action names rather than one because jarvis_owner_check attaches Windows Hello to the ACTION and not to the direction. The route answers a paired device as well as this PC, and nothing on it is refused 403 pc_only any more; the API key itself is still typed on the PC, which is what the sentence by that name now says. Desktop: Settings, Chatbot API keys (account_secrets.rs chatbot_limits / set_chatbot_limit, chatbot-api-keys.js, chatbot-api-keys-settings.js). Phone: the READ half, Brain -> Money and time (net/Money.kt, ui/screens/MoneyPlate.kt, JarvisRuntime.chatbotMoney) - every service's own line, the figures sentence the desktop's own moneyRow writes, its model, its price line with `source` yours/default and the UNVERIFIED mark, and its answer-length cap, all in the PC's own words, and a 503 `money_unreadable` drawn as the PC's own `message` rather than a blank (JarvisApi.probeKeeping503 keeps the body, Money.readFailure reads it). The WRITE half is still to come: the plate sends no body to the route at all, which is why a WRITE_PATHS entry is not added to this client until the control that uses it exists."),
    "/api/chatbot/support/start": ("ported", "\"Chat with customer support for me\" (jarvis_support.py through jarvis_chatbot_routes.py; the owner's decisions of 2026-09-28; JARVIS-API section 65): ONE approval card on the PC (gate action support_chat, a risky approval) listing the company and every detail Atlas may give, word for word; nothing is sent before a yes. Both apps hold it on a stale link (support_start, JarvisRuntime.supportStart). The chat rides on GET /api/chatbot/status (`support`, `companies`, `support_tier`, `?support=`), already ported: Desktop Brain -> Work (brain/support.rs support_status), Phone Brain (SupportPlate.kt, net/Support.kt) and the ongoing notification (ChatbotNotifier.postSupport)."),
    "/api/chatbot/support/stop": ("ported", "Stop a support chat. Never a card, never held on a stale link. Both apps (support_stop, JarvisRuntime.supportStop), and the phone's ongoing notification's Stop carries the support chat's id (EventService ACTION_CHATBOT_STOP). Resume is /api/task/resume (its own card), already ported."),
    "/api/chatbot/support/takeover": ("ported", "Take over: Atlas stops sending and the owner types in the chat window on the PC. Never a card, never held. Both apps (support_takeover, JarvisRuntime.supportTakeover)."),
    "/api/chatbot/support/answer": ("ported", "The owner's choice about a waiting offer OTHER than accepting (accepting is only ever the offer's own card, support_offer): Decline, Say something else (through the same last check), or Take over. Both apps; Decline and Say are held on a stale link, Take over is not (support_answer, JarvisRuntime.supportAnswer)."),
    "/api/chatbot/support/export": ("deliberate", "\"Export transcript\" is the PC's alone (docs/CHATBOT-DRIVER-DESIGN.md \"Customer-support chats\" section 6: \"the owner's tap on the PC, to a folder they pick\"): the desktop reads the plain text and saves it with the Windows \"Save as\" dialog in Rust (brain/support.rs support_export). The file is not encrypted, and a phone has no folder on the PC to put it in; the phone says \"Export transcript is on the PC only.\" ARCHITECTURE.md section 8."),
    "/api/docker/containers": ("ported", "Atlas's own containers on this PC and their state, plus the \"Start web search by itself\" switch (backend/jarvis_docker.py; docs/DOCKER-INTEGRATION-DESIGN.md). A read. Desktop: Settings, Docker (docker.rs docker_containers, docker.js). Phone: Settings, Docker (net/Docker.kt, DockerPlate.kt)."),
    "/api/docker/service": ("ported", "Start or stop one of Atlas's own containers, or turn \"Start web search by itself\" on (one card) or off (at once). Start and Stop are held on a stale link in both apps; turning it off never is. Desktop: docker.rs docker_containers. Phone: JarvisRuntime.dockerService and dockerAutoStart."),
    "/api/chatbot/handoff_mode": ("ported", "How long the captcha hand-off stays on offer (backend/jarvis_handoff_mode.py; the owner's OWN decision of 2026-10-08, his words: \"make this a setting for both options with 1 as the default\"; docs/CAPTCHA-HANDOFF-DESIGN.md section 5): \"Stop early\" is the DEFAULT - about a minute with nobody looking, then the hand-off ends AND the PC says plainly which window Atlas is stuck on, leaving it for the owner to solve there - and \"Keep offering it\" keeps the live picture on offer for the full 15-minute ceiling, so the owner can pick their phone up late. Keeping a window of the owner's on offer fifteen times longer is MORE exposure, so choosing it is ONE approval card (handoff_keep_offering, tier ask) approved on the PC with Windows Hello (jarvis_owner_check.PC_ONLY_ACTIONS); going back to \"Stop early\" is instant, from either app, and never held on a stale link. It is a SIBLING of the hand-off's own routes, never under /api/chatbot/handoff/, because the desktop must never name one of those (tests/handoff.mjs). Both apps show the same two choices in the PC's own words: Desktop: Settings, When the phone does not answer (handoff.rs handoff_mode, handoff-mode.js, handoff-mode-rules.js). Phone: Settings, the same row (net/Handoff.kt, HandoffModePlate.kt, JarvisRuntime.setHandoffMode)."),
    "/api/chatbot/handoff_front": ("ported", "What a captcha does about the browser window it is blocking (backend/jarvis_handoff_front.py; the owner's OWN decision of 2026-10-09, his words: \"1 by default with the option for 2 in the settings of Atlas\"; docs/CAPTCHA-HANDOFF-DESIGN.md): \"Leave it where it is\" is the DEFAULT - that one window keeps its size, its place and whatever is in front of it, and the PC goes on saying plainly which window Atlas is stuck on - and \"Bring it to the front\" raises and activates that one window the moment Atlas is stuck, so it is ready to type into. Taking the owner's screen and their keyboard away from whatever they were doing is MORE than Atlas was doing before, so choosing it is ONE approval card (handoff_bring_to_front, tier ask) approved on the PC with Windows Hello (jarvis_owner_check.PC_ONLY_ACTIONS); going back to leaving the window alone is instant, from either app, and never held on a stale link. It is a SIBLING of the hand-off's own routes and of handoff_mode, never under /api/chatbot/handoff/, for the same reason. This module raises no window itself - it stores one word, and the hand-off on the PC asks it - and it never pictures a page or reads a title. Both apps show the same two choices in the PC's own words: Desktop: Settings, When a captcha stops Atlas (handoff.rs handoff_front, handoff-front.js, handoff-front-rules.js). Phone: Settings, the same row (net/HandoffFront.kt, HandoffFrontPlate.kt, JarvisRuntime.setHandoffFront)."),
    "/api/media": ("ported", "\"Playing on your PC\" on the phone's Home (2026-09-28; backend jarvis_media.py, media.patch): what is playing on the PC, in its own sentence (net/PcMedia.kt). Since 2026-09-28 (\"Widgets you describe\", JARVIS-API.md section 86) the desktop reads it too, ONLY to decide play or pause for a widget's \"Play/pause PC\" button (brain/widgets.rs widget_board_action) - the same rule as the phone's tile (QuickTiles.playPauseAction). The desktop still shows no \"what's playing\" of its own: Windows' media controls are right there."),
    "/api/media/control": ("ported", "Play or pause on the PC, ONE action per tap, no card (the owner's decision of 2026-09-27). Phone: Home's media buttons and the Play/pause tile (JarvisRuntime.pcMediaControl). Desktop: only a widget's \"Play/pause PC\" button (brain/widgets.rs widget_board_action, 2026-09-28). Both held on a stale link."),
    "/api/widgets": ("ported", "\"Widgets you describe\" (the owner's choice of 2026-09-28, the SAFE version; docs/JARVIS-API.md section 86; backend jarvis_widgets.py): the saved widgets, the previews and the menu. A read. Desktop: Brain, Work, Widgets (brain/widgets.rs brain_widgets) and the widget window's picker (widget_board). Phone: Brain, Widgets (WidgetsPlate.kt). Names and parts hidden with the private lists."),
    "/api/widgets/show": ("ported", "One widget filled in now (section 86). Desktop: the widget window draws it in place of the face (brain/widgets.rs widget_board, widget-board.js). Phone: the home-screen \"Atlas widget\" 1-3 (widget/JarvisBoardWidget.kt). Both draw only the five block kinds and the five tile buttons, both draw the widget's own arrangement (section 86.1.1: one of four, a closed list), and both hide private words under App lock or \"Hide memory lists\"."),
    "/api/widgets/draft": ("ported", "A PREVIEW from the owner's own typed words: the PC's AI model makes a small JSON description from a fixed menu, and the PC checks it with plain code (section 86). Nothing is added. Desktop: brain_widgets_draft (pasted words are sent as pasted, which the PC refuses). Phone: JarvisRuntime.widgetDraft. Not held on a stale link."),
    "/api/widgets/add": ("ported", "Keep ONE preview exactly as shown (section 86). No approval card: a widget only shows what the apps show and its buttons are the Quick Settings tile actions. Held on a stale link in both apps (brain_widgets_add, JarvisRuntime.widgetAdd)."),
    "/api/widgets/discard": ("ported", "Drop ONE preview (section 86). Not held: it only drops (brain_widgets_discard, JarvisRuntime.widgetDiscard)."),
    "/api/widgets/delete": ("ported", "Delete ONE widget, at once, no are-you-sure (section 86). Held on a stale link in both apps (brain_widgets_delete, JarvisRuntime.widgetDelete)."),
    "/api/focus/start": ("ported", "Start a focus session (minutes, and optionally what it is on). No approval card (jarvis_focus.py, WHY THERE IS NO APPROVAL CARD). Both apps hold it on a stale link (focus_start, JarvisRuntime.focusStart)."),
    "/api/focus/act": ("ported", "ONE thing to the running session: pause, resume, +10 minutes, stop (both apps), and lock - the widget's Lock on, desktop only because it is about the PC's own screen. Both apps hold resume/extend (and the desktop lock) on a stale link and let pause and stop through (focus_act, JarvisRuntime.focusAct)."),
    "/api/focus/callout": ("deliberate", "The focus session's spoken line (\"YouTube can wait.\") names what was in front on the PC, so it stays on the PC: the backend refuses it to any address but this PC's own (loopback), and the desktop's Rust fetches it as sound to play (brain/focus.rs play_callout). The phone shows the countdown and the counts; watching and speaking are PC-only (the owner's decision: \"ON THE PC ONLY ... Nothing leaves the PC\"; ARCHITECTURE section 8)."),
    "/api/search/test": ("ported", "Test search: one search for a fixed harmless word through the chosen provider, and what happened in words - never another provider. Both apps hold it on a stale link (test_web_search, JarvisRuntime.testWebSearch)."),
    "/api/deep": ("ported", "Deep questions and their answers, newest first (backend/big-model.patch). Desktop: the Brain's Memory tab, Deep questions (get_deep). Phone: Brain, Deep questions. Both read it again on the `deep` event."),
    "/api/deep/ask": ("ported", "Queue one deep question for the big model; no card per question, the switch was approved (backend/big-model.patch). Desktop: the Brain's \"Ask slowly\" (ask_deep). Phone: the Brain's \"Ask slowly\". Both hold it on a stale link."),
    "/api/approve": ("ported", ""),
    "/api/attention": ("ported", ""),
    "/api/attention/mute": ("ported", ""),
    "/api/attention/unmute": ("ported", ""),
    # The interruption budget's two numbers (2026-10-08): the PC's own Brain
    # card sets them through set_attention_limits, and since the same day so
    # does the phone's Attention card - so this is "ported", not "todo". It is
    # a settings write, not a decision, so it approves nothing on either side;
    # what it can do is RAISE the budget, and that asks on the PC.
    "/api/attention/settings": ("ported", "ONE number for the interruption "
                                          "budget at a time: how many times a day "
                                          "Atlas may speak up unasked, or the "
                                          "hour the morning brief arrives. The "
                                          "NUMBER decides the direction on the "
                                          "PC, never the caller: down, and the "
                                          "hour, apply at once; UP is a loosening "
                                          "and the PC puts ONE approval card to "
                                          "the owner first, so a 2xx can mean "
                                          "'a card is waiting'. The body comes "
                                          "back whole so each screen shows the "
                                          "PC's own sentence (said, or error for "
                                          "a refusal). Both apps have it: the "
                                          "PC's Brain card (attention.rs "
                                          "set_attention_limits, brain.js "
                                          "setAttentionLimit) and the phone's "
                                          "Attention card (net/AttentionBudget.kt, "
                                          "JarvisRuntime.setAttentionBudget, "
                                          "BrainScreen.kt AttentionPlate)."),
    "/api/chat": ("ported", ""),
    "/api/compute": ("ported", "Brain screen, read-only."),
    # /api/config is NOT here: it is only in the Brain's read allow-list
    # (brain/routes.rs, section "config") and no window asks for it, so the
    # desktop does not call it. If the phone ever calls it, rule 5 fails -
    # and it should stay off: deep config editing on the phone is out of
    # scope (CLAUDE.md).
    "/api/content-risk": ("ported", "Brain screen, read-only."),
    "/api/deny": ("ported", ""),
    "/api/digest": ("ported", ""),
    "/api/digest/seen": ("ported", ""),
    "/api/events": ("ported", ""),
    "/api/feedback/mark": ("ported", ""),
    "/api/emoji/reaction": ("ported", "Your emoji reaction to one answer (jarvis_emoji.py): desktop react_answer, phone ChatSession.react."),
    "/api/graph": ("deliberate", "The memory graph is explicitly out of scope on the phone (CLAUDE.md)."),
    "/api/holds/cancel": ("ported", ""),
    "/api/initiative": ("ported", "Brain screen, read-only."),
    "/api/jobs": ("ported", ""),
    "/api/jobs/cancel": ("ported", ""),
    # Long Fuse's way in and out (2026-10-30, jobs-routes.patch; JARVIS-API
    # section 169). POST /api/jobs starts ONE job from the owner's own words
    # with no capabilities frozen, so it parks the moment it needs one; its
    # route is the same path as the ported GET, which is why the method is in
    # the reason rather than a second classification. POST /api/jobs/answer
    # answers ONE grant for ONE job - one use, no standing rule, and a No stops
    # that job at once. Desktop: the Work pane's "Start a background job" form
    # and the "Allow once" / "No" buttons under a parked job (brain.rs
    # brain_create_job/brain_answer_job, src/brain.js renderJobStart and
    # jobGrantActions, tests/job-list.mjs). Phone: the SAME loop in the same
    # pane, holding the same rule (net/Jobs.kt, ui/screens/JobsPlate.kt,
    # JarvisRuntime.startJob/answerJob - both held on a stale link, neither able
    # to freeze a capability or always-allow; BackgroundJobsTest.kt holds the
    # bodies and the sentences). Both apps read the whole GET body, grants in.
    "/api/jobs/answer": ("ported", "Answers the ONE grant a parked Long Fuse job is waiting on (2026-10-30, jobs-routes.patch; JARVIS-API section 169). ONE job, ONE use, and a No stops that job and leaves no rule behind - there is no list form and no 'allow all'. Both apps have it in the Work pane: the desktop's two buttons under a parked job (brain_answer_job, src/brain.js jobGrantActions) and the phone's two answers (JarvisRuntime.answerJob, ui/screens/JobsPlate.kt). Both hold it on a live link, and neither can write a standing rule."),
    "/api/ledger": ("ported", "Brain screen, read-only."),
    # The limits and frequencies the owner can change (2026-10-08): ONE table
    # on the PC (backend/jarvis_limits.py) behind one read route and one write
    # route. Both apps have a screen for them - the PC's Settings card
    # (limits.rs, src/limits-settings.js) and the phone's Settings row
    # (net/Limits.kt, ui/screens/LimitsPlate.kt, landed in its own pull
    # request) - so these are "ported" rather than "todo". The rows carry the
    # app each one belongs to, and each screen filters on that: the PC's card
    # keeps what the PC may change, the phone's keeps what the phone may.
    "/api/limits": ("ported", "Every limit this app may change, with what the "
                              "owner's settings file says now and the owner's "
                              "words for each one, read-only. ONE route serves "
                              "both apps: each row carries the app that owns it, "
                              "so the PC's card keeps what the PC may change and "
                              "the phone's keeps what the phone may."),
    "/api/limits/settings": ("ported", "ONE limit at a time. DOWN applies at "
                                       "once; UP is a loosening only where the "
                                       "PC's table says so, and then the PC puts "
                                       "ONE approval card to the owner first and "
                                       "writes nothing until it is answered. The "
                                       "body comes back so the owner sees the "
                                       "PC's own sentence (said, or error for a "
                                       "refusal)."),
    "/api/memory/decide": ("ported", "The review queue: one card, one decision."),    "/api/memory/edit": ("ported", "Reword one fact. Desktop: Brain, Memory. Phone (owner, 2026-12-23): a name\'s facts in People and things."),
    "/api/memory/entities": ("ported", "\"People and things\" (owner, 2026-09-30, docs/GALAXY-PANEL-DESIGN.md option B): the phone gets a plain grouped LIST of the names saved facts are linked to and the facts behind each (Brain, read-only, net/Entities.kt and ui/screens/EntitiesPlate.kt), hidden under Hide memory lists and chat history. **Widened 2026-10-11 (owner): the list now shows the Galaxy's CONNECTIONS too, in words.** The owner asked to see the Galaxy on his phone and chose a light, read-only version, so Entities.connections reports the other names that appear in the same saved facts - the desktop dot-to-dot line, said as \"Priya, 4 shared facts\" - worked out from this same read by intersecting fact_ids. No third route, no /api/graph, and no merge and no write of any kind from this screen; since 2026-10-26 it also draws a READ-ONLY Galaxy picture (at most 48 names, deterministic, tap opens the existing facts view) with no new route. The merge card, the names under each fact and About <name> stay the desktop's. Backend: memory-entities.patch."),
    "/api/memory/export": ("deliberate", "A copy of everything Atlas knows does not belong on a phone that can be lost."),
    "/api/memory/facts": ("ported", ""),
    "/api/memory/forget": ("ported", "Forget ONE fact (retired, not deleted; no undo). Desktop: Brain, Memory, every fact (brain_memory_forget, with an optional date). Phone, since automatic learning (owner, 2026-09-24: every auto-saved fact is listed in both apps with a one-tap Forget): Brain, Saved automatically, auto-saved facts only (AutoLearnPlate.kt, JarvisApi.forgetFact). Both ask first and hold it on a stale link. Rewording (/api/memory/edit) stays desktop-only."),
    "/api/memory/erase": ("ported", "\"Erase the words\" (owner, 2026-09-24): ONE fact's words wiped from the PC for good, its dates kept (backend/memory-erase.patch, rebuilt/jarvis_memory.py erase()). Offered wherever Forget is. Desktop: Brain, Memory, Saved automatically and every fact in What Atlas knows about you, forgotten ones too (brain_memory_erase). Phone: Brain, Saved automatically (AutoLearnPlate.kt, JarvisApi.eraseFact). Both ask first in the same words and hold it on a stale link. Erasing a fact that was already forgotten, or never saved automatically, is desktop-only, like Forget of one (ARCHITECTURE.md section 8)."),
    "/api/memory/keep_both": ("ported", ""),
    "/api/memory/fact-history": ("deliberate", "\"History of this fact\" (the owner's choice of 2026-09-28; docs/JARVIS-API.md section 71; backend/brain-reads.patch, rebuilt/jarvis_memory.py fact_history_view()): every earlier and later wording of one fact, with the changed words marked - an erased version never with its words. Desktop: Brain -> Memory, on each fact in \"What Atlas knows about you\" that has more than one version (brain/fact_history.rs, fact-history.js), hidden like every memory list. Kept off the phone (ARCHITECTURE.md section 8): the phone lists only facts saved automatically that are still in use, which are never corrections, and a view that brings back retired wordings of any fact is the deep memory editing that stays on the desktop."),
    "/api/memory/used": ("ported", "\"Used in this answer\" and \"Atlas remembered N things\" (owner, 2026-09-25; backend/temporary-chat.patch, rebuilt/jarvis_memory.py used_view()): the words of the few facts an answer used (X-Jarvis-Route's injected_ids) or automatic learning just saved (the memory_saved event's ids), read by id only when the owner opens the line. A read, hidden like every memory list. Desktop: the quickbar under an answer, and the Brain's \"Atlas remembered N things\" (brain/used.rs memory_used, answer-memory.js, brain.js), with Forget and Erase on each. Phone: Home under an answer, and the Brain's \"Atlas remembered N things\" (UsedMemoriesPlate.kt, net/MemoryUsed.kt), with Forget on each; Erase stays in Saved automatically on the phone (ARCHITECTURE.md section 8)."),
    "/api/chat/sources": ("ported", "\"Where this came from\" (feasibility I42/I132, 2026-09-27; backend/answer-sources.patch, jarvis_sources.py): the notes, wiki pages, web results and files a reading tool actually returned this turn, by reference only, plus the quote check, read by the SAME turn_id \"Used in this answer\" and the right/wrong mark already use, once the answer finishes. A read, hidden under the exact same gate as \"Used in this answer\", not a second one. Desktop: the quickbar under an answer (brain/sources.rs chat_sources, answer-memory.js/memory-used.js extended). Phone: Home under an answer (net/ChatSources.kt, UsedMemoriesPlate.kt's ChatSourcesList), reusing ChatSession.turnId already tracked for the right/wrong mark."),
    # "Spending summaries" (2026-09-30; backend jarvis_spending.py, spending.patch;
    # JARVIS-API section 100, docs/FINANCE-DESIGN.md "Slice contract (frozen)").
    # Built on the backend first; each app builds against the frozen contract.
    "/api/chat/visual": ("ported", "The picture card (flashcards, chart, flowchart, quiz or guide) a chat answer announced with `: jarvis-visual <id>` (backend/jarvis_visuals.py; JARVIS-API section 275). A read, kept in memory only. Desktop: the Atlas bar (visuals.rs chat_visual, visual-chat.js). Phone: Home under an answer (net/VisualChat.kt, ui/screens/VisualPlate.kt)."),
    "/api/chat/visual/export": ("ported", "Saving that card as a file: the app sends the card back and the PC writes a web page, SVG, CSV or text from it. It changes nothing on the PC, so it is not held on a stale link. Desktop: Windows' own Save as box (visuals.rs save_visual). Phone: the Share sheet or Downloads/Atlas (ui/screens/VisualPlate.kt)."),
    "/api/chat/table": ("ported", "The spending table a chat answer announced with `: jarvis-table <id>` in its stream (or `jarvis_table` on a stream:false body): title, columns, sections, caveats, kept two hours in memory only, never in chat history. Both apps draw it natively in the chat; hidden under \"Hide memory lists and chat history\" and, on the desktop, while App lock is on; phone screenshots blocked in those two states. A read, not held on a stale link."),
    "/api/spending": ("ported", "Spending settings: the saved bank-file layouts (names and choices only), the categories, the files waiting for their columns to be checked, and whether this request may edit (only the PC). A read. Desktop: Settings, Spending. Phone: the categories read-only, and \"set up on the PC\" (ARCHITECTURE section 8, one-sided on purpose)."),
    "/api/spending/profile": ("deliberate", "GET: the proposal for a bank file's columns (the first five rows, hidden; PC only); with &again=1 a fresh proposal with the saved choices filled in - nothing is deleted. POST: save the columns the owner confirmed, or with preview:true count what the choices would do before saving (PC only, no card: the owner's own tap on their own file). Desktop only, on purpose: bank files live on the PC, adding a folder is PC-only, and a phone screen is a poor place to map columns (ARCHITECTURE section 8)."),
    "/api/spending/profile/delete": ("deliberate", "Forget a saved layout (PC only). Desktop only, like the layout box (ARCHITECTURE section 8)."),
    "/api/spending/categories": ("deliberate", "Save or reset the category words (PC only; editing re-runs the totals at once; no card). Desktop only: the phone shows the list read-only (no deep config editing on the phone)."),
    "/api/spending/suggest": ("deliberate", "Category proposals for shop names no rule catches, from the local model (PC only). Nothing is saved until the owner taps Add these rules. Desktop only, like the categories editor."),
    # "Retirement what-if" (2026-09-30; backend jarvis_retirement.py, retirement.patch;
    # JARVIS-API section 103, docs/FINANCE-DESIGN.md "Retirement contract (frozen)").
    "/api/retirement/defaults": ("ported", "The Retirement what-if form: its fields, limits, units, the made-up default figures marked as placeholders, the fixed disclaimer and the words. A read, any paired device. Both apps draw the same form from it (desktop: Brain -> Work, Retirement; phone: Brain, Retirement)."),
    "/api/retirement/run": ("ported", "Play out the what-if from the numbers typed in the form: the answer only as ranges, with the sentence \"This is a simplified what-if, not financial advice.\" added by the backend. Nothing is computed or stored on the phone, and the backend stores nothing either; screen only, never read aloud, hidden under \"Hide memory lists and chat history\". Both apps."),
    # "Activity heatmap and balance chart" (2026-09-30; backend jarvis_progress.py, progress.patch;
    # JARVIS-API section 105, docs/GOALS-PROGRESS-DESIGN.md "Progress contract (frozen)").
    # Both apps build in Brain -> Projects (desktop brain/progress.rs + projects-panel.js; phone
    # net/Progress.kt + ProjectsPlate.kt). Flip these to "ported" when each app calls them.
    "/api/progress/activity": ("ported", "The activity heatmap: the last 4 to 26 weeks (12 by default) of days, each with a count and a shade level, Monday first, none in the future, and the one line \"Last 12 weeks: 23 things on 14 days.\" A count is steps ticked plus numbers logged; a health or money number shades its day and is never named (`keep_on_screen`). No streak, no percentage, no red. Screen only; hidden under \"Hide memory lists and chat history\". A read. Both apps, in Brain -> Projects."),
    "/api/progress/balance": ("ported", "The balance chart: GET the 3 to 8 areas the owner picked (each a number or goal against its own target, with the value printed and no overall score) and what can be picked; POST replaces the whole pick (or clears it) - no card, the owner's own display choice. Screen only; a private area is flagged and hidden under \"Hide memory lists and chat history\". Both apps, in Brain -> Projects."),
    # "Ask for a picture, and keep it" (the owner's decision of 2026-09-27:
    # "12 GB card: longer conversations with picture understanding first, and
    # making pictures too (swapped in when asked, since both cannot sit on the
    # card at once)"; pictures.patch, JARVIS-API.md section 129). The drawing
    # program is a program ON THIS PC (ComfyUI or stable-diffusion.cpp, a
    # setting with named supported values, never guessed at) and the only
    # address the backend opens is the one the owner configured, so NOTHING
    # LEAVES THE PC and there is no route here that sends a picture anywhere.
    "/api/pictures": ("ported", "\"Pictures\": GET the folder pictures are kept in, how many there are, how big it is, the switch, the two drawing programs this PC supports and every picture with its own prompt, seed, model and when it was made; POST {\"prompt\": ...} draws ONE picture from the owner's own words and keeps it. NO CARD: a picture is a new file in a folder on this PC, drawn by a program on this PC - the same shape as a timer or a note - and drawing one is held on a stale link because it does write. The switch (\"Making pictures\") is OFF by default (the 12 GB card is shared with the everyday model) and with nothing configured the PC answers ONE plain sentence naming both programs to install, never a crash. Desktop: brain/pictures.rs, pictures-panel.js, in Brain -> Projects. Phone: net/Pictures.kt, ui/screens/PicturesPlate.kt, in Brain -> Pictures. The prompts hide with the memory lists on both apps, and the phone fetches nothing at all while they are hidden."),
    "/api/pictures/file": ("ported", "ONE picture as base64 PNG, asked for by id: how the phone's own \"Save to my phone\" reads it. It is sent with the token header, exactly as the captcha hand-off sends its own one frame (jarvis_handoff.py), so it reaches the owner's own device over Tailscale or Meshnet and is not a way out of the PC. The id must be a bare file stem the PC itself could have written - no separator and no \"..\" - so a page or a phone can never ask for another path. Hidden with the memory lists: while they are hidden the phone never asks for the bytes at all. Desktop: brain/pictures.rs brain_pictures_file (draws it as a data: image; the packaged CSP already allows img-src data:). Phone: net/Pictures.kt, PicturesPlate.kt (writes the PNG into the phone's own Pictures collection)."),
    "/api/pictures/settings": ("deliberate", "The switch, the drawing program (ComfyUI or stable-diffusion.cpp) and the folder pictures are kept in - ONE named change at a time, and THE PC'S OWN BUSINESS: the backend refuses all of it from anywhere but the PC (403 pc_only), the same rule the chatbot money limits follow, so the phone's net/Pictures.kt has no field for any of it and nothing to send. No card, because it opens no way out of the PC and loosens no rule: the folder is the same shape jarvis_backup.py uses for its backup folder (a settings-file value on the PC, default %USERPROFILE%\\Pictures\\Jarvis). Desktop only, through brain/pictures.rs brain_pictures_settings and choose_pictures_folder (the SAME Windows \"Select folder\" dialog \"Folders Atlas may look in\" uses)."),
    "/api/memory/profile": ("ported", "\"Always keep in mind\" (owner, 2026-09-24; backend/memory-profile.patch, rebuilt/jarvis_memory.py pin()): the facts Atlas reads with every question, word for word, at most 1,200 characters. GET lists them, POST pins or unpins ONE fact - no card, held on a stale link. Desktop: Brain, Memory - its own section, and Pin / Unpin on every current fact in Saved automatically and What Atlas knows about you (brain/profile.rs). Phone: Brain - its own section with Unpin, and Pin / Unpin in Saved automatically, the one list of current facts the phone shows (ProfilePlate.kt, AutoLearnPlate.kt, net/MemoryProfile.kt); pinning a fact that was not saved automatically is desktop-only, like Forget of one (ARCHITECTURE.md section 8)."),
    "/api/memory/shared": ("ported", "\"Between us\" (owner, 2026-09-27; backend/memory-shared.patch, rebuilt/jarvis_memory.py shared()): facts tagged as a shared joke or nickname (meta.kind = \"shared\"), a label, never a new way to save a fact. GET lists them, POST tags or untags ONE fact - no card, held on a stale link. Desktop: Brain, Memory - its own section with \"Not between us\" and Forget, and a \"Between us\" toggle on every current fact in Saved automatically and What Atlas knows about you (brain/shared.rs). Phone: Brain - its own section with \"Not between us\" and Forget, and the same toggle in Saved automatically, the one list of current facts the phone shows (SharedPlate.kt, AutoLearnPlate.kt, net/MemoryShared.kt); tagging a fact that was not saved automatically is desktop-only, like Pin of one (ARCHITECTURE.md section 8)."),
    "/api/about": ("ported", "The \"About you\" card (owner, 2026-12-06; jarvis_about_card.py): a short card of plain lines about the owner that Atlas reads before every local chat, off by default, only the owner's yes puts a drafted line on it, plus a weekly \"still right?\" check of at most five lines. No card on any action: the owner's own tap. Desktop: Brain, Memory (brain/about.rs, about-card.js). Phone: Brain, \"About you\" (net/AboutCard.kt, AboutYouPlate.kt). Desktop-only on purpose: editing the style card (the `style` action), like the notes' bulk edits."),
    "/api/feedback/test-draft": ("ported", "Wrong marks become draft tests (owner, 2026-12-08; jarvis_feedback.save_test_draft): after the owner marks an answer wrong they may tap \"Save question as a test\" to keep that question as a draft on the PC, never in memory. No card (nothing leaves the PC). Desktop: the answer menu item in hud_bootstrap.js through the save_test_draft command. Phone: the same row in the answer menu (net/TestDraft.kt, JarvisRuntime.saveTestDraft)."),
    "/api/memory/feedback": ("ported", "Use memory only when it helps (owner, 2026-12-06; rebuilt/jarvis_memory.py handle_feedback): Wrong / Not relevant here / Don't bring this up on ONE fact shown under an answer, no card (each only makes Atlas say less), held on a stale link. Desktop: \"Used in this answer\" in the quickbar (brain/feedback.rs, answer-memory.js). Phone: the same list on Home (net/MemoryFeedback.kt, UsedMemoriesPlate.kt); the Mind copy of the list has Forget only, like the desktop Brain."),
    # Automatic learning (docs/JARVIS-API.md section 19, 2026-09-24): built
    # on the backend and both apps at once. Desktop: Brain, Memory
    # (brain/auto_learn.rs); phone: Brain, What Atlas remembers and Saved
    # automatically (net/AutoLearn.kt, AutoLearnPlate.kt).
    "/api/memory/learning/auto": ("ported", "\"Learn automatically\": ON is one approval card (learning_auto_enable), OFF is immediate. Both apps hold ON on a stale link and say \"waiting\" while the card is in the queue, wherever it was raised. Its state rides on GET /api/memory/learning."),
    "/api/memory/learning/sensitive": ("ported", "\"Also remember sensitive topics automatically\" (off by default): ON is one approval card (learning_sensitive_enable), OFF is immediate. The same holds as the other switch. Both apps say, in the same words, that passwords, PINs, account and ID numbers, birthdays, phone numbers and email addresses always wait for a yes (the PC enforces it)."),
    # 2026-11-02, option C1 of the memory-card research: ONE named switch, off
    # by default, that relaxes ONE check - "not in your own words" - and none
    # of the others. On both apps it is drawn beside the other two, in exactly
    # the same shape (a fact it saves carries the "Atlas's own words" mark in
    # "Saved automatically" in both).
    "/api/memory/learning/paraphrase": ("ported", "\"Save facts even when Atlas had to reword them\" (off by default): ON is one approval card (learning_paraphrase_enable), OFF is immediate. It relaxes ONE check - the words not being the owner's own - and nothing else: sensitive topics, passwords and ID numbers, pasted text, a tool's reading, provenance, corrections, forgotten facts, the switches and the per-pass ceiling are all unchanged. A fact it saves carries the \"Atlas's own words\" mark in Saved automatically in both apps, and a one-tap Forget like any other. Its state rides on GET /api/memory/learning (`paraphrase`, `paraphrase_waiting`, `paraphrase_last`) and on GET /api/memory/auto."),
    "/api/memory/auto": ("ported", "\"Saved automatically\": the facts saved without a card, newest first, with Load older, a \"said aloud\" mark for voice, \"said again N times\", \"true from <date>\" (one shared wording fixture, contract/memory-words-cases.json) and a Forget on each. Both apps read it again on the memory_saved event (ids only, never the text) and hide it under the phone's \"Hide memory lists and chat history\"."),
    "/api/memory/learning": ("ported", "The learning on/off switch on the phone's Brain screen (MemoryCountsSection). Turning learning ON raises an approval card on the PC (learning-asks.patch, 2026-09-24): the phone says \"waiting\" while a learning_enable card is in the queue, and holds ON on a stale link; OFF is immediate. GET /api/memory/learning (auto-learn.patch, planned for both apps) reads both switches and whether a card for either is waiting."),
"/api/memory/fault": ("ported", "The ONE learning-fault banner (2026-11-09, the memory-card research; docs/JARVIS-API.md section 213; backend auto-learn.patch, jarvis_auto_learn.fault()): the PC's own sentence for a failed batch learning check, the count of cards it parked and the times - never a fact's words, never a fact count, and not hidden with the memory lists (it says nothing about what Atlas knows). Both apps read it and draw ONE banner with one button instead of a per-fact card for every failure: desktop Brain, Memory, \"Waiting for you\" (brain/routes.rs memory_fault, brain.js renderProposals); phone Mind, \"Memory awaiting review\" (net/MemoryFault.kt, BrainScreen.kt MemoryQueue)."),
"/api/memory/fault/retry": ("ported", "\"Retry now\" on the ONE learning-fault banner (2026-11-09): re-runs the PC's own batch check (settings, intake, local model) through the same functions and in-process handles the learning pass uses. It approves nothing, saves nothing and decides no proposal, and the PC answers 200 either way with its own sentence - so both apps send it WITHOUT holding it on a stale link (desktop brain_memory_fault_retry in brain/auto_learn.rs; phone JarvisApi.retryMemoryFault). Its answer's `fault`/`outcome` are the PC's own words; a cleared fault brings the parked cards back, undecided."),
    "/api/memory/pending": ("ported", "The review queue."),
    "/api/memory/sleep_time": ("ported", ""),
    "/api/memory/status": ("ported", "Memory counts, whether search-by-meaning is on, the re-ranker's state and \"said again\", read-only, in one set of words (memory-words.js / MemoryWords.kt, one shared fixture). Phone: Brain, What Atlas remembers (MemoryCountsPlate.kt, net/MemoryCounts.kt)."),
    "/api/models": ("ported", "Allowed by the owner 2026-09-18: the installed list, not a catalogue."),
    # The model advisor (2026-10-28; the owner's ask: "a one click check for new
    # models button and it will look on hugging face for newer potentially better
    # models, give me a card to approve a download and a bench mark testing
    # locally, then it will recommend changing the presets ... and i can approve
    # or give my opinion"). Desktop only, and one-sided on purpose: CLAUDE.md's
    # standing rule keeps the model catalogue off the phone, and the owner's
    # 2026-09-20 decision makes the phone's install a TYPED name rather than a
    # list of what could be installed - which is exactly what a phone version of
    # this screen would be. A benchmark is also a measurement of THIS PC's
    # graphics cards, which the phone cannot run or see. ARCHITECTURE.md section
    # 8 records it. NOTHING here changes the machine: the download is the
    # already-ported carded /api/models/install and applying the advice is the
    # already-ported carded /api/work/apply, so no uncarded road was added.
    "/api/models/recommendations": ("ported", "The model advisor's last answer. Phone (owner, 2026-12-23): Brain, Model, Check for new models."),
    "/api/models/resources": ("ported", "What is loaded into Atlas right now and what it costs: the chat lane's model with the context size it is really serving, its spill against video memory, the graphics cards carrying it, every card's free memory, and the web server process's own RAM/CPU - measured on THIS PC. Desktop: the Brain Model pane's 'Loaded now / Resources' plate (model-resources.js, brain_read section 'model_resources'). Phone (2026-12-12, the owner made the phone their main app): the Brain's Loaded now plate shows the PC's own words, read-only (net/ModelStatus.kt RESOURCES_PATH, ui/screens/ModelStatusPlate.kt). The backend lets a paired phone make this read and the measured one only (jarvis_model_recommendations.PHONE_READABLE); the catalogue routes stay PC-only. ARCHITECTURE section 8, JARVIS-API section 160.1."),
    "/api/models/measured": ("ported", "The benchmark results ALREADY stored on this PC: the speed runs and the five-suite scorecards from the two stores jarvis_bench writes (JARVIS-API section 205), newest first, with an honest reason when a store is empty. Desktop: the Brain Model pane's 'Measured results' plate (model-results.js, brain_read section 'model_measured'). Phone (2026-12-12): the Brain's Measured results plate shows the PC's own words and up to five stored rows, read-only (net/ModelStatus.kt MEASURED_PATH, ui/screens/ModelStatusPlate.kt); starting a benchmark stays on the PC. ARCHITECTURE section 8, JARVIS-API section 160.2."),
    "/api/models/check": ("ported", "Look on Hugging Face for models that fit. Phone too since 2026-12-23; Download is the carded install."),
    "/api/models/benchmark": ("ported", "Load a model that is ALREADY installed and measure it on this PC: tokens a second, graphics memory and context. Desktop: the Brain's Model card, on an installed model only, and held on a stale link. Phone (since 2026-12-12): \"Measure it\" on the \"Preset suggestions\" plate, for a model name the owner types (the typed-name shape of installing from the phone - nothing to browse), held on a stale link (JarvisRuntime.benchmarkModel's actionBlocker). The PC refuses a model it does not have with 409, so it is no catalogue. JARVIS-API section 160.3."),
    "/api/models/disk": ("ported", "Each installed model's size on disk, the presets that use it, whether it is loaded and the free space on the model drive (jarvis_model_disk.py). Desktop: the Brain Model card's Disk space list. Phone: the same list in the Brain's Models plate. Installed models only, so it is no catalogue."),
    "/api/models/remove": ("ported", "Remove installed models, behind ONE remove_model approval card naming each one (2026-12-21). Both apps ask 'are you sure?' first."),
    "/api/models/install": ("ported", "Allowed by the owner 2026-09-20: a typed name, raising an approval card."),
    "/api/models/rollback": ("ported", ""),
    "/api/models/switch": ("ported", "Allowed by the owner 2026-09-18, raising an approval card."),
    "/api/notes/capture": ("ported", ""),
    # The Obsidian notes editor (2026-10-31): the owner chose the whole vault in
    # BOTH apps, so its four routes are ported, not one-sided. Backend:
    # backend/jarvis_notes_edit.py (install()); the desktop calls them from
    # src-tauri/src/commands.rs and the phone from net/Notes.kt through
    # JarvisApi/JarvisRuntime. One card per save, File Guardian first, sha256
    # conflict, vault path sandbox (JARVIS-API section 170).
    "/api/notes/list": ("ported", ""),
    "/api/notes/read": ("ported", ""),
    # Share a copy (docs/DESIGN-SEND-A-COPY.md, 2026-12-26). Atlas sends nothing;
    # a browser's cookie is refused - the two apps only.
    "/api/share/preview": ("ported", "The exact words of one chat, note, project summary or story page that would leave, line by line, with what looks private marked. Desktop: Share a copy in Brain (History, Notes, Projects) and on the Story desk (src-tauri/src/share_copy.rs, share-copy.js). Phone: the same button on the same four (net/ShareCopy.kt, ui/screens/ShareCopySheet.kt)."),
    "/api/share/replies": ("ported", "The replies the owner pasted back onto one thing, encrypted on the PC and shown as From: <name>. GET lists, POST keeps one (held on a stale link, both apps)."),
    "/api/share/replies/delete": ("ported", "Deletes one pasted reply, after a second press. Held on a stale link in both apps."),
    "/api/notes/save": ("ported", ""),
    # Wave 4: rename and move ONE note (2026-10-31). The desktop plate has the
    # two controls now (Jack - Brain, Notes editor's "Rename..." / "Move...",
    # src/notes.js + notes_rename/notes_move/notes_change_status in commands.rs);
    # the phone has no rename/move control yet. The chat grammar works on both
    # apps, and a phone control goes on the phone when built (ARCHITECTURE
    # section 8). A rename or move is ONE ordinary edit_vault_note card on the
    # PC either way.
    "/api/notes/rename": ("ported", "Renaming ONE note in the same folder, with its links kept (JARVIS-API section 170.10): the desktop Notes plate (src/notes.js Rename..., commands.rs notes_rename) and, since 2026-12-01, the phone's Notes plate (NotesPlate.kt NoteRenameMove, JarvisRuntime.renameNote) each raise its ONE card and follow it."),
    "/api/notes/move": ("ported", "Moving ONE note into a folder inside the vault (JARVIS-API section 170.10): the desktop Notes plate (src/notes.js Move..., commands.rs notes_move) and, since 2026-12-01, the phone's Notes plate (JarvisRuntime.moveNote) offer only the folders their note list proves exist and create one only when the owner switches that on."),
    "/api/notes/change": ("ported", "How one rename or move ended (JARVIS-API section 170.10): waiting/saved/denied/failed. Both apps follow their rename/move card with it (commands.rs notes_change_status; the phone's JarvisRuntime.changeNote)."),
    # The vault organizer's own switch (2026-10-31 tiered tool switches):
    # the desktop Settings page toggles it through set_vault_organizer_enabled
    # (asks_first.rs). ONE PC-only change_own_config card + Windows Hello; the
    # phone has no organizer screen and never calls it (ARCHITECTURE section 8).
    "/api/vault/organizer/enabled": ("deliberate", "The vault organizer's own switch: turning it on is ONE PC-only change_own_config card plus Windows Hello, and it only gates the organizer's read-only planner. Desktop: Settings, What asks first (asks_first.rs set_vault_organizer_enabled). Phone: none, deliberately - the vault is a folder on this PC and the phone has no organizer screen (ARCHITECTURE section 8)."),
    "/api/pending": ("ported", ""),
    "/api/tools/history": ("ported", "Which tools are on, off, used or not used, and the latest on/off changes (the owner's question of 2026-12-27; jarvis_brain_reads.py, JARVIS-API section 289). Read-only. Desktop: Brain -> Work -> Activity, \"Tool history\" (brain.js renderToolHistory, hidden in brain.rs under App lock and the hidden lists). Phone: the same on the Past approvals screen (net/ToolHistory.kt, ToolHistoryPlate.kt), hidden with that screen's list."),
    "/api/pending/{id}/amend": ("ported", "A note on one waiting approval card; approves nothing (backend/task-control.patch). Desktop: amend_approval (commands.rs). Phone: JarvisApi.amend."),
    "/api/power": ("ported", ""),
    "/api/second-card": ("ported", "The second graphics card's switches (backend/second-card.patch, 2026-09-24). Desktop: Settings, Second graphics card (vision.rs reads it for pictures). Phone: Brain screen's Second graphics card plate, and chat's one Attach a file row, which takes a photo as well as a document since 2026-11-01 (it was a Photo button of its own before). What was found plus one switch at a time; each ON is an approval card."),
    "/api/second-card/suggest": ("ported", "\"When to suggest the bigger model\" (backend/second-card-suggest.patch, jarvis_second_card.py/jarvis_agent.py, 2026-09-27): the two settings that decide whether Atlas may OFFER \"One bigger model on both cards\" on its own - NO approval card either way, unlike every switch above. Desktop: Settings, Second graphics card, same section (commands.rs set_second_card_suggest, settings window only). Phone: Brain screen's Second graphics card plate, the same rows as the switches above (SecondCardPlate.kt, net/SecondCard.kt)."),
    "/api/retrieve": ("ported", "The retrieval trace: what the brain reached for. Desktop: the HUD window's own trace bar and panel (jarvis_hud.html), which print the matched words themselves - up to 150 characters of a saved fact, a document or a Logseq page - and which is why the desktop blanks the whole route while \"Windows Hello for memory lists and chat history\" is on (lock/rules.rs redact_hud_read). Phone: the COUNT ONLY, and never the words (the owner's decision of 2026-10-08, \"Just the number\"; docs/RETRIEVE-PORT-BRIEF.md option B; JARVIS-API section 120) - one quiet line beside \"Used N memories\", \"3 recalled · 2 near\", the desktop's own two words with the words taken out (net/RetrieveCount.kt). The phone asks with `count=1`, answered by jarvis_hud.py's `_retrieve_counts()` (backend/retrieve-count.patch), whose reply is four keys and carries no hits, no near list, no id, no kind and no text at all; and it sends NOTHING, not even the question, unless the handshake's capabilities.retrieve_count is true, because an OLDER, unpatched PC would answer that same question with the matched words themselves. Nothing is asked for and nothing is shown while the memory lists are hidden - the PC blanks this route itself in that state, so it is the same rule, not a second one. backend/test_retrieve_count.py proves the patch, the counts and the parity entry; the phone's RetrieveCountTest.kt proves the count cannot hold a word."),
    "/api/keys": ("not-backend", "Not an Atlas route: the path of Poe's own page for making a key (https://poe.com/api/keys), a link the desktop's Chatbot API keys settings show (chatbot-api-keys.js). Atlas serves nothing there."),
    "/api/show": ("not-backend", "Ollama's /api/show on loopback: does the model take pictures (vision.rs)."),
    "/api/shutdown": ("deliberate", "Shutting the backend down from a phone is a foot-gun: the phone would then have nothing to reach and no way to undo it."),
    "/api/lock": ("ported", "Lock private files (2026-12-11, DEF-055; jarvis_lock_card.py, docs/JARVIS-API.md): the phone lists the PC's six private files and ASKS for one lock or unlock at a time (net/LockSettings.kt, ui/screens/LockFilesPlate.kt, JarvisRuntime.requestLockChange). Each tap raises ONE approval card on the PC; the phone never locks anything, never answers the card, and says 'waiting' rather than 'locked'. The desktop draws the same line in Settings (lock_settings.rs, lock-settings.js)."),
    "/api/quotes": ("ported", "Quote notifications (2026-12-12; jarvis_quotes.py, docs/JARVIS-API.md 'Quote notifications'): both apps read where quotes stand - on or off, how often, how many, today's times. Phone: net/Quotes.kt, ui/screens/QuotesPlate.kt inside Notifications from Atlas. Desktop: quotes_settings.rs get_quotes, quotes-settings.js in Settings -> Notifications."),
    "/api/quotes/favorites": ("ported", "Quote notifications: the favourites list. Phone: JarvisRuntime.quoteFavorites; desktop: get_quote_favorites."),
    "/api/quotes/plan": ("ported", "Quote notifications: how often and on/off. There is no default frequency - turning on with no plan is refused (needs_plan) and both apps open the 'how often?' choice instead. Phone: JarvisRuntime.quotesSetPlan; desktop: quotes_change action plan."),
    "/api/quotes/import": ("ported", "Quote notifications: add quotes (pasted text, or a text/CSV file the app reads and posts as text). Phone: JarvisRuntime.quotesImport (paste box and a file picker); desktop: quotes_change action import."),
    "/api/quotes/next": ("ported", "Quote notifications: send one now from the same no-repeat list. Phone: the notification's Another and Settings' Send one now; desktop: quotes_change action next."),
    "/api/quotes/favorite": ("ported", "Quote notifications: mark or unmark a favourite. Phone: the notification's Favorite and the list's Unfavorite; desktop: quotes_change action favorite."),
    "/api/quotes/clear": ("ported", "Quote notifications: remove every quote on the owner's own list, after an 'are you sure?' in both apps. Phone: JarvisRuntime.quotesClear; desktop: quotes_change action clear."),
    "/api/roadmap": ("ported", "The Roadmap (2026-12-16; jarvis_roadmap.py, docs/JARVIS-API.md): ideas and work in progress read from docs/roadmap/, by status. Read-only in both apps: the desktop in Settings (roadmap_view.rs get_roadmap, roadmap-settings.js), the phone on Brain (net/Roadmap.kt, ui/screens/RoadmapPlate.kt, JarvisRuntime.roadmapView). Adding an idea or moving one is by chat only, behind ONE approval card."),
    "/api/roadmap/status": ("ported", "What is built and tested (2026-12-30; jarvis_roadmap.testing_status): every feature and tool, where it works and what was tried on a real device. A read, drawn beside the Roadmap: the desktop in Settings (roadmap_view.rs get_testing_status), the phone on Brain (JarvisRuntime.testingStatus)."),
    "/api/roadmap/file": ("ported", "One picture or document attached to a roadmap idea (2026-12-16; jarvis_roadmap.py): a read, drawn in the same two places as /api/roadmap (roadmap_view.rs get_roadmap_file; JarvisRuntime.roadmapFile)."),
    "/api/trash": ("ported", "Atlas's trash bin (2026-12-13; jarvis_trash.py, docs/JARVIS-API.md): anything Atlas deletes, notes or files, waits there first, 30 days by default, with the keep time changeable for everything, per type and per item. Both apps draw the same list and keep times: the desktop in Settings, Folders (trash_settings.rs get_trash/trash_change, trash-settings.js), the phone on Brain (net/TrashSettings.kt, ui/screens/TrashPlate.kt, JarvisRuntime.trashChange). Restore and a longer keep time happen at once; deleting for good, emptying and a shorter keep time raise ONE approval card on the PC, which neither app answers itself; both say 'waiting' rather than 'deleted'."),
    "/api/modes": ("ported", "Modes (2026-12-27; jarvis_modes.py, docs/JARVIS-API.md 'Modes'): one mode for both apps, kept on the PC. Both apps list the modes, start and stop one, and add, edit, hide and remove them; a `modes` event tells the other app to read again. Phone: net/Modes.kt, ui/screens/ModesScreen.kt and the label on Home. Desktop: src-tauri/src/modes.rs get_modes / modes_change, modes.js in Brain -> Modes, mode-chip.js on the bar."),
    "/api/counters": ("ported", "Day counters (2026-12-12; jarvis_day_counters.py, docs/JARVIS-API.md 'Day counters'): both apps list the counters with their days and add a new one. Phone: net/DayCounters.kt, ui/screens/DayCountersPlate.kt inside Brain, Habits. Desktop: day_counters.rs get_day_counters / day_counters_change action create, day-counters.js inside Brain -> Work -> Habits."),
    "/api/counters/edit": ("ported", "Day counters: a counter's milestone-note switch. Phone: JarvisRuntime.counterMilestones; desktop: day_counters_change action edit."),
    "/api/counters/reset": ("ported", "Day counters: Start again on a count-up counter (the run that ended is kept as a number). Phone: JarvisRuntime.counterReset; desktop: day_counters_change action reset."),
    "/api/counters/remove": ("ported", "Day counters: remove one, after an 'are you sure?'. Phone: JarvisRuntime.counterRemove; desktop: day_counters_change action remove."),
    "/api/loose-ends": ("ported", "Loose ends (2026-12-24; jarvis_loose_ends.py, docs/JARVIS-API.md section 267): the PC gathers the list; both apps show the PC's list under Coming up and store none of their own. Desktop: src/loose-ends.js, brain/loose_ends.rs. Phone: LooseEndsPlate.kt. No approval card; changes are held on a stale link."),
    "/api/checkin-list": ("ported", "Check-ins you write yourself (2026-12-12; jarvis_checkin_list.py, docs/JARVIS-API.md section 250): the phone shows the PC's list on Brain and sends ONE change per tap (net/CheckinList.kt, ui/screens/CheckinListPlate.kt, JarvisRuntime.changeCheckinList). Turning it on only asks (one card on the PC); turning it off is at once. The desktop draws the same card in Settings, Notifications (checkin_list.rs, checkin-list-settings.js)."),
    "/api/skills": ("ported", "Brain screen, read-only."),
    "/api/skills/decide": ("ported", "Removing a skill, after an are-you-sure, as on the desktop (Brain, Model, Skills). Phone: Brain, Skills (SkillsPlate.kt, net/Skills.kt). Never held on a stale link; a card the PC raises is shown as waiting. Removal only - no app can install a skill."),
    "/api/status": ("ported", ""),
    "/api/task": ("ported", "What the PC is working on right now (`now`: fixed titles, steps and times, never chat or note text) plus the running and paused plans. Desktop: the floating progress box and the screen-work line read it (progress_box.rs, screen_work.rs), and since 2026-12-08 the command bar's \"Loading the ... preset\" line (progress_box.rs sends the preset item to the quickbar; preset-loading.js words it). Phone: GET only, for that same one line above Home's chat box (net/PresetLoading.kt, JarvisRuntime.refreshPresetLoading, HomeScreen.PresetLoadingLine) - the same sentence in both apps. The phone's own Pause/Stop/note use the /api/task/pause|resume|stop|note routes below, driven by the event stream; it draws nothing else from this list yet (ARCHITECTURE section 8)."),
    "/api/task/note": ("ported", ""),
    "/api/task/pause": ("ported", ""),
    "/api/task/resume": ("ported", ""),
    "/api/task/stop": ("ported", ""),
    "/api/tasks": ("ported", "The job list (2026-10-08, JARVIS-API section 118): work that outlives one chat turn. Desktop: Brain -> Work, under the Long Fuse jobs (brain/routes.rs, brain.js renderTaskList). Phone: Brain -> Work -> jobs, in an item of its own so the list shows even when there are no Long Fuse jobs (TasksPlate.kt, net/Tasks.kt, JarvisRuntime.tasks). Counted only - ids, states, kinds, step counts and tool names, never a task title or a step's text - so there is nothing private in it to hide."),
    "/api/tasks/act": ("ported", "Steering one job (JARVIS-API 118.3): pause, resume, cancel or retry. Desktop: the buttons on a job row (brain.rs brain_task_act). Phone: the same four buttons on the same row, held back while the link cannot be confirmed live (TasksPlate.kt, JarvisRuntime.taskAct). None of them approves anything - Resume and Retry only put the job back in the queue, where every step still raises its own approval card."),
    "/api/tasks/input": ("ported", "Answering a question a job stopped on (JARVIS-API 118.3). Desktop: the answer box under a job that stopped to ask (brain.js renderTaskList, brain.rs brain_task_act with act \"input\"). Phone: the same box on the same row (TasksPlate.kt, net/Tasks.inputBody, JarvisRuntime.taskAnswer); a blank answer is never sent. It is the only job-list route that carries the owner's own words, and it carries them into the job list, never out of the PC."),
    "/api/tool_updates": ("deliberate", "\"Check for tool updates\" (the owner's own request, made directly; backend/jarvis_tool_updates.py, tool-updates.patch; JARVIS-API.md section 48): whether the owner has ever approved a check, whether one is running now, the last card's outcome, and the last finished report of outdated Python packages, Rust crates and pinned GitHub tools. PC-only (ARCHITECTURE.md section 8): checking dependency versions is developer/maintenance tooling, the same reasoning that keeps deep config editing and the model catalogue off the phone. Desktop: Settings, \"Check for tool updates\" (tool_updates.rs get_tool_updates, settings window only)."),
    "/api/tool_updates/check": ("deliberate", "Starts the check (or raises the one-time approval card) and returns at once - never blocks on the check itself, which can take a few minutes. Report only: it never installs, upgrades or changes a file - only the exact command to run yourself. Desktop-only for the same reason as the row above (tool_updates.rs check_tool_updates)."),
    "/api/stop_all": ("ported", "\"Stop everything\" (2026-09-25, backend/jarvis_stop_all.py). Desktop: the Alt+Shift+X hotkey (commands.rs stop_everything_now), which stops the desktop's speech first. Phone: Home's \"Stop everything\" button, shown while Atlas is busy, which stops the phone's speech first. Neither is held on a stale link."),
    "/api/receipts": ("ported", "The Undo button under an answer that changed something (the owner's pick of 2026-12-13; JARVIS-API section 132.5; jarvis_receipts.py, plugins/ready/receipts/). An answer names its own receipts (route key `undo`, the `: jarvis-undo` stream line, or a filed note's `receipt`) and each app reads ONLY those with ?ids=, showing Undo only for a change the PC says is still undoable. Desktop: the Atlas bar's answer (undo-change.js; brain/undo_change.rs undo_change_read). Phone: Home's answer (ui/screens/UndoChangePlate.kt; net/UndoChange.kt; JarvisRuntime.undoChangeRead). While App lock or 'Hide memory lists' holds, neither app asks and the PC withholds the rows anyway. It replaced both apps' empty undo shelf (/api/undo)."),
    "/api/receipts/{id}/undo": ("ported", "Pressing that Undo button (JARVIS-API section 132.5): POST <receipt_id>/undo raises ONE undo_action approval card and reverses the change only on the gate's own yes; neither app answers that card. Desktop: undo-change.js through brain/undo_change.rs undo_change_undo. Phone: UndoChangePlate.kt through JarvisRuntime.undoChangeUndo. Both hold it on a stale link and while locked, show the PC's own sentence (refusals included), and drop the button once the card has ended."),
    "/api/version": ("ported", "The handshake. Both apps also list its capabilities by name: desktop Settings, \"What this backend supports\" (its own card, after About) (get_backend_capabilities); phone, \"This backend\"."),
    "/api/visual-spec": ("deliberate", "The phone bundles its own copy of the spec and checks it in a unit test (SpecDriftTest); JARVIS-API.md: the phone never fetches it."),
    "/api/voice/say": ("ported", ""),
    "/api/voice/status": ("ported", "What the PC's voice can do. Desktop: \"hey Atlas\" listening reads it (voice.rs), and Settings, Voice shows it, with training, how strict, private answers and the guided test drawn from it (get_voice_status, voice-panel.js). Phone: Platform checks, Your voice and the wake-word card."),
    "/api/voice/enroll": ("ported", "\"Train my voice\" (backend/voice-enroll.patch) and, since 2026-09-24, its other modes (docs/JARVIS-API.md section 16): training in rounds, strictness, private answers, the guided test. Desktop: Settings, Voice, for this PC's microphone (mic=desktop; voice_training.rs send_voice_training, set_voice_setting, measure_voice, cancel_voice_training). Phone: Train my voice (JarvisApi.enrollVoice and the calibrate / threshold modes)."),
    "/api/voice/turn": ("deliberate", "Smart Turn, 'finished or only paused?'. The phone runs the same model "
                        "itself (assets/turn/, voice/SmartTurn.kt), so its audio never leaves it to ask; "
                        "the desktop asks its own PC over loopback."),
    "/api/voice/utterance": ("ported", ""),
    # Custom voices (backend/voices.patch, 2026-09-24): built on the backend
    # first (docs/JARVIS-API.md section 15). Both apps call all five since
    # 2026-09-24: desktop Settings, Atlas's voice (voice_training.rs,
    # voice-panel.js); phone Platform checks -> Atlas's voice
    # (ui/screens/VoicesScreen.kt, net/CustomVoices.kt).
    "/api/voice/voices": ("ported", "Custom voices: the list, which one Atlas speaks in and why the built-in voice is used instead, the better voice's state, and say() timings (docs/JARVIS-API.md section 15). Desktop: Settings, Atlas's voice (get_custom_voices). Phone: Platform checks, Atlas's voice (VoicesScreen.kt), re-read on the `voices` event."),
    "/api/voice/voices/create": ("ported", "Add a custom voice: a recording and its exact words. One approval card (custom_voice); a voice that sounds like the owner's is refused. Desktop: create_custom_voice (the sentence shown, or a WAV file and typed words). Phone: record a sentence it shows (the words are that sentence - no speech-to-text) or pick a WAV and type its words; held on a stale link."),
    "/api/voice/voices/active": ("ported", "Speak in a custom voice (one approval card) or back in the built-in one (immediate). Desktop: set_active_voice. Phone: the custom voice is held on a stale link, the built-in one always goes."),
    "/api/voice/voices/delete": ("ported", "Delete a custom voice. Immediate; the built-in voice comes back if it was the one in use. Desktop: delete_custom_voice, after an are-you-sure. Phone: asks first on the phone, never held."),
    "/api/voice/voices/speed": ("ported", "How fast Atlas speaks: Slower, Normal or Faster, the PC's own choices and words (GET /api/voice/voices `speed`). No card either way; held on a stale link like every change. Desktop: set_voice_speed (Settings, Jarvis's voice). Phone: the Voices screen's speed chips (JarvisRuntime.setVoiceSpeed)."),
    # Which of Kokoro's own voices speaks (2026-09-27, ease-of-use audit row
    # 13): the exact same shape as speed above, right next to it.
    "/api/voice/voices/speaker": ("ported", "Atlas's built-in voice: which of Kokoro's own voices, the PC's own choices and words (GET /api/voice/voices `speaker`). No card either way; held on a stale link like every change. Desktop: set_voice_speaker (Settings, Atlas's voice). Phone: the Voices screen's voice chips (JarvisRuntime.setVoiceSpeaker)."),
    # The voice follows the face (2026-09-27): an animal face speaks in its
    # own built-in voice - an on/off switch, the same no-card shape.
    "/api/read-aloud/mine": ("ported", "Voice for my messages: which voice reads the owner's OWN messages aloud (GET /api/voice/voices `mine`; 'Same as Atlas' until changed). No card either way; held on a stale link. Desktop: set_voice_mine (Settings, Voice). Phone: the Voices screen's chips (JarvisRuntime.setMyVoice). Also changeable by chat (jarvis_settings_registry voice_mine)."),
    "/api/read-aloud/mine/words": ("ported", "A message of the owner's with any password or code hidden by the paste guard, asked BEFORE the apps cut it into pieces to read aloud. Desktop: speak_reply with mine=words and the HUD page. Phone: JarvisApi.mineWords."),
    "/api/read-aloud/mine/say": ("ported", "One piece of the owner's own message, as a WAV in the voice for their messages (the paste guard is applied again on the PC). Desktop: speak_reply with mine=say, the HUD page. Phone: JarvisApi.say(mine = true)."),
    "/api/voice/voices/face": ("ported", "Voice follows the face: with an animal face showing, the built-in voice becomes that animal's (GET /api/voice/voices `face_voice`, the PC's own words and line). An on/off switch, OFF by default (the owner, 2026-09-28; the one-time question below turns it on); no card either way; held on a stale link like every change. Desktop: set_voice_face (Settings, Atlas's voice). Phone: the Voices screen's switch (JarvisRuntime.setVoiceFace)."),
    # Each animal's own voice (2026-09-28): under "Voice follows the face",
    # a built-in voice, a pitch and a pace per animal - the same no-card
    # shape - and "Try it", which plays one fixed line and changes nothing.
    "/api/voice/voices/face_offer": ("ported", "The one-time animal voice question (the owner, 2026-09-28): the first time an animal face is picked, GET /api/voice/voices `face_voice.offer` is {\"face\", \"question\": \"The Red Panda has its own voice. Use it?\", \"use\": \"Use it\", \"keep\": \"Keep my voice\"} (null otherwise - not an animal, or that animal already answered; asked whether the switch is on or off); this route takes the answer, \"use\" or \"keep\", kept per animal (an animal speaks as itself only with the switch on and its answer \"use\"). No card either way; held on a stale link. Desktop: answer_face_voice_offer (the Faces window after Use this face, and Settings under \"Voice follows the face\"). Phone: Appearance under the face picker and Voices above the switch (JarvisRuntime.answerFaceVoiceOffer)."),
    "/api/voice/voices/face_animal": ("ported", "Each animal's voice: for the red panda, pygmy owl, sea otter, monkey and robot, one of the built-in voices, a pitch (3 steps deeper to 4 higher, in half steps) and a pace (GET /api/voice/voices `face_voice.animals`, the PC's own choices and words), and \"Reset to its own voice\". No card either way; held on a stale link like every change. Desktop: set_voice_animal / reset_voice_animal (Settings, Atlas's voice - a slider for the pitch). Phone: the Voices screen's animal plate (JarvisRuntime.setVoiceAnimal - Deeper/Higher buttons for the pitch)."),
    "/api/voice/voices/sample": ("ported", "\"Hear it\" for one built-in voice, by name (Kokoro v1.0, 2026-09-29): the PC says one fixed line of its own in that voice and sends the WAV; no setting, card, event or log line, never a recorded voice, so it is not held on a stale link. A button on every voice row in both apps, the same words (\"Hear it\", \"Playing American (female) - Bella.\", \"That was American (female) - Bella.\"); refused while Atlas is talking or listening, while the talk button or Atlas Live has the microphone and while App lock would ask again, and stopped the moment a question or an answer starts. One at a time on the PC (429 in words). Desktop: hear_voice_sample (Settings, Atlas's voice, played in the Settings window like Try it). Phone: the Voices screen's Hear it (VoiceSession.hearVoiceSample; JarvisRuntime.hearVoice adds the App lock check; VoiceSession.voiceBusy now also counts Atlas Live)."),
    "/api/voice/voices/face_animal/try": ("ported", "\"Try it\" for one animal's voice: the PC says one fixed line of its own in that voice and sends the WAV; nothing is changed or kept, so it is not held on a stale link. The same words in both apps (\"Asking the PC for the sound…\", \"Playing the Red Panda's voice.\", \"That was the Red Panda's voice.\"); refused while Atlas is talking or listening, and stopped the moment a question or an answer starts, so the microphone never hears it. One at a time on the PC (429 in words). Desktop: try_voice_animal (Settings, Atlas's voice - played in the Settings window, so the faces in the other windows do not move with it; refused while the talk button records, and told by the voice-capture-started, voice-speech-started, voice-heard, face-voice and stop-everything events). Phone: the Voices screen's Try it (VoiceSession.tryAnimalVoice, stopped by VoiceSession.turnStarting from the talk button, \"hey Atlas\" and Train my voice)."),
    "/api/voice/voices/better": ("ported","The better voice (F5-TTS on the second graphics card): ON is one approval card (better_voice_enable), OFF is immediate. Desktop: set_better_voice, offered only with a capable second card. Phone: offered only when a capable second card is there; ON held on a stale link, OFF always goes."),
    # The voice flow (backend/voice-flow.patch, 2026-09-24): built on the
    # backend first, in both apps since 2026-09-25. Its other parts are on
    # routes both apps already call - `?source=barge_in` / `&waited_ms=` on
    # /api/voice/utterance and the `flow` block of /api/voice/status - so
    # only this one is new.
    "/api/voice/moment": ("ported", "The \"One moment.\" clip, a WAV in the voice Atlas speaks in now (made once per voice, kept in memory). Both apps fetch it when flow.moment.key changes and play it once per spoken question when a tool starts, before the answer makes a sound, never over it (docs/JARVIS-API.md section 17). Desktop: voice_flow.rs get_voice_moment, main.js. Phone: JarvisApi.voiceMoment, VoiceSession.toolStarted."),
    "/api/voice/wake": ("ported", "The wake-word switch; turning it on raises an approval card, turning it off is immediate. Both apps can do both: desktop Settings, Voice (set_wake_word; ON also from the Atlas bar's listen button), phone Platform checks."),
    "/api/watch": ("ported", "Watches - the GitHub topics Atlas keeps an eye on. Desktop: Brain, Watch tab. Phone: Brain, Watches (WatchPlate.kt, net/Watch.kt)."),
    "/api/watch/add": ("ported", "Watch a topic. The phone holds it on a stale link (it turns something on) and shows a card if the PC raises one."),
    "/api/watch/remove": ("ported", "Forget a topic, after a warning. Never held on a stale link."),
    "/api/watch/report": ("ported", "What is new - a peek that marks nothing read."),
    "/api/watch/seen": ("ported", "Mark these read - a POST on purpose, so opening a link cannot clear the list."),
    # Chat history on the PC (docs/JARVIS-API.md section 18, 2026-09-24):
    # built on the backend and both apps at once.
    "/api/history": ("ported", "Chat history kept on the PC, encrypted (docs/JARVIS-API.md section 18): the switch, why nothing is being kept (if so), how long it is kept, and conversations newest first with Load older. Since the chat audit (2026-09-28) each row carries its kind (chat, live, support, chatbot, compare) and `?kind=` narrows the list (\"Show\": Live only and the rest). Desktop: the Brain's History tab (brain_history_list). Phone: Brain, Chat history (HistoryScreen.kt, net/ChatLog.kt)."),
    "/api/history/conversation": ("ported", "One conversation, read-only, with where each of the owner's messages came from (shared, pasted, from clipboard). Since the chat audit (2026-09-28) it says its kind and whether it can be carried on (\"Continue this chat\": a chat or a Live session - never a support, chatbot or comparison record, each saying why). Desktop: History, Open (brain_history_open); the Atlas bar reads the one chat it carries on (chat_continue_open, also for Live's \"Move it here\"). Phone: History screen; JarvisRuntime.continueChat carries it on on Home."),
    "/api/memory/fact-chat": ("ported", "\"Which chat did this fact come from?\" (the chat audit, 2026-09-28; docs/JARVIS-API.md section 79.4; jarvis_brain_reads.fact_chat): its title and when, so \"Erase the words\" with \"Also delete the chat it came from\" names the chat first, and says plainly when none is on record. A read; it deletes nothing. Desktop: brain/history.rs brain_fact_chat (the title taken out while the private lists are hidden), brain.js eraseFact and the bar's answer-memory.js. Phone: AutoLearnPlate.kt's erase confirm, JarvisRuntime.factChat, net/ChatLog.kt."),
    "/api/memory/conversation-facts": ("ported", "\"Facts this chat taught\" (the owner's choice of 2026-09-28; docs/JARVIS-API.md section 79; jarvis_brain_reads.py, rebuilt/jarvis_memory.py conversation_facts_view()): deleting a chat in History lists the facts still in use that it taught, each with a tick box, NONE ticked, then the usual \"are you sure?\"; each ticked fact is forgotten through the ordinary /api/memory/forget, one fact per call - there is no list form of Forget. Desktop: brain/conversation_facts.rs brain_conversation_facts (the facts taken out while the memory lists are hidden), brain.js deleteConversation. Phone: HistoryScreen.kt's Conversation, JarvisRuntime.chatFacts, net/ChatLog.kt (History is hidden with the memory lists under \"Hide memory lists and chat history\")."),
    "/api/photo/scan": ("ported", "\"Photo to reminder\" (the owner's choice of 2026-09-28; docs/JARVIS-API.md section 83; backend/photo-reminder.patch, jarvis_photo_remind.py): the PC reads the words in one picture with Windows' own text recognition, finds a date, time and title with plain code, and PROPOSES a reminder - it sets nothing up. The words are outside text. Desktop: \"Find a date in it\" on the Atlas bar's screen capture, and \"Choose a picture...\" in the Brain's Coming up (brain/photo_reminder.rs photo_scan). Phone: \"Find a date in it\" under a picture shared to Atlas (JarvisRuntime.scanPhotoForDate, PhotoReminderDialog). The owner's tap adds ONE reminder through /api/schedule/add (no card); the phone also offers \"Also on my phone\" (its own calendar)."),
    "/api/history/search": ("ported", "\"Search what was said\" in the kept chats, not just their titles (the owner's choice of 2026-09-28; docs/JARVIS-API.md section 71; backend/brain-reads.patch, jarvis_chat_log.ChatLog.search): each kept turn opened IN MEMORY for that one search - no index, nothing written, nothing handed to the AI model - with a short snippet per conversation. Desktop: the Brain's History search box (brain/history.rs brain_history_search, refused while the private lists are hidden). Phone: the History screen's search box (HistoryScreen.kt, net/ChatLog.kt), hidden with the list under \"Hide memory lists and chat history\". \"Find in this chat\" is client-side in both, over the conversation already open."),
    "/api/history/pin": ("ported", "Pin a chat to the top of History, or take the pin off (the owner's ask of 2026-10-27: \"both should have pinnable chats, project organization by chat, and more\"; docs/JARVIS-API.md section 18.3; jarvis_chat_log.py, chat-history.patch): POST {\"id\": \"<conversation id>\", \"pinned\": true|false} - metadata only, no approval card, held on a stale link, 400/404/503 as the contract says. The flag is a column in the PC's own encrypted history file and rides every list, open and search row, so both apps read it back from the PC instead of keeping a list of their own. Desktop: the HUD's History panel (hud-history.js through the ONE hud_history_act command, brain/history.rs). Phone: net/ChatLog.kt, HistoryScreen.kt and net/HistoryView.kt - a Pinned group first, pin/unpin in each row's own menu, and the flag (with the pin's `pinned_at` moment) read back from every list and search row; the opened conversation has no pin control on the phone, so it is not read for it. The pin moved only after the PC answered ok, held on a stale link, and refused while the private lists are hidden."),
    "/api/history/tags": ("ported", "Chat tags (the owner's decision of 2026-09-30; docs/JARVIS-API.md section 99; jarvis_chat_log.py, chat-history.patch): GET reads the tag list with counts; POST adds, renames, restyles, reorders and deletes tags. No card; every write is held on a stale link. Tag names are sealed on the PC and hidden with the titles under \"Hide memory lists and chat history\"."),
    "/api/history/tag": ("ported", "File one chat under a tag, or unfile it (section 99). No card; held on a stale link. Also what tapping a row does after \"label my chat about the boiler as Home\" (X-Jarvis-Route file_under)."),
    "/api/history/fork": ("ported", "\"Fork from here\" (the owner's choice of 2026-09-30; docs/JARVIS-API.md section 110, docs/CHAT-TAGS-DESIGN.md \"Fork contract\"): copies the first turns of a kept chat, up to the message the owner picked, into a NEW chat titled \"Fork of ...\" (same tag, outside-text marks copied, never a crisis, support, chatbot or comparison chat). No card; held on a stale link; hidden with the memory lists. Desktop: brain/history.rs (brain_history_fork), brain.js History. Phone: net/ChatLog.kt, HistoryScreen.kt, JarvisRuntime.forkChat."),
    "/api/history/tags/suggest": ("ported", "\"Suggest tags overnight\" (the owner's decision of 2026-09-30; docs/JARVIS-API.md section 104, docs/OVERNIGHT-TAGS-DESIGN.md; jarvis_tag_suggest.py, tag-suggest.patch, chat-history.patch): GET reads {enabled, paused, waiting, last_day}; POST {\"enabled\": bool} turns it on with ONE approval card (chat_tags_suggest_on) or off at once. Each suggestion is its own card (chat_tag_suggest) in the ordinary approvals flow; nothing is filed without a tap. Both apps show the switch row in History -> Tags (desktop: brain/history.rs brain_history_tag_suggest, brain.js, history-tags.js; phone: net/TagSuggest.kt, HistoryTags.kt SuggestTagsRow). The suggestion card shows text_hidden while the private lists are hidden (desktop: stream.rs hide_private_cards; phone: PendingRows.kt). Held on a stale link."),
    "/api/history/mark": ("ported", "\"New section here\" (the owner's decision of 2026-09-30; docs/JARVIS-API.md section 106, docs/OVERNIGHT-TAGS-DESIGN.md section 5; jarvis_chat_log.py, chat-history.patch): a view-only divider above one of the owner's messages in a long chat (10+ turns, up to 20 per chat); the conversation read gains marks, markable and mark_why. No card. Both apps draw the button and the divider (desktop: brain/history.rs brain_history_mark, history-view.js, brain.js; phone: net/ChatMark.kt, HistoryScreen.kt). Held on a stale link."),
    "/api/history/message-pins": ("ported", "Pinned messages, one list from every chat (the owner's ask of 2026-12-15; docs/JARVIS-API.md section 18.8; jarvis_chat_log.py through the brain door, jarvis_brain_reads.py): newest pin first, at most 200, each with the chat's title, the short copy, when it was said and a match fingerprint; withheld while the private lists are locked. Desktop: the Brain's History tab, \"Pinned messages\" card (brain/history.rs brain_message_pins, brain.js, message-pins.js). Phone: History's Pinned list (net/MessagePins.kt, PinnedScreen.kt), above any pins kept on the phone only."),
    "/api/history/message-pin": ("ported", "Pin or unpin ONE kept message (section 18.8): by turn number from History, or by the answer's own words from the bar's answer menu / Home's chevron. No card; refuses past 200; a deleted chat's pins go with it. Desktop: brain/history.rs brain_message_pin and hud_message_pin, history-view.js, hud_bootstrap.js. Phone: net/MessagePins.kt, JarvisRuntime.pinMessage, HistoryScreen.kt, HomeScreen.kt's message menu. Held on a stale link."),
    "/api/history/settings": ("ported", "\"Keep chat history on this PC\": ON is one approval card (history_enable), OFF is immediate; and \"Delete conversations older than\" (keep_days). Both apps hold ON and every keep change on a stale link; OFF is never held."),
    "/api/conversations/rename": ("ported", "Renaming ONE kept chat (2026-12-12, the owner: \"dozens upon dozens of conversations\"; docs/JARVIS-API.md section 18.9; jarvis_chat_log.rename_post, answered through jarvis_self_portrait's route door): POST exactly {\"id\", \"title\"} -> 200 {\"ok\": true, \"id\", \"title\", \"was\", \"changed\"}. The title is sealed like the first one; only the name changes - no message, no `updated`, no pin or tag - so no card. Refused: a bad title (400), a crisis chat (409), the crisis title for another chat (400), a missing chat (404), and every request while the private lists are hidden (423, the same for any id). Desktop: the HUD History sidebar's Rename (hud-history.js -> hud_history_act's `rename`, src-tauri/src/brain/history.rs hud_act_request). Phone: HistoryScreen's Rename (net/ChatLog.kt RENAME_PATH, JarvisRuntime.renameHistory). By chat on both: \"rename this chat to ...\" (jarvis_quick chat_rename)."),
    "/api/conversations/merge": ("ported", "Merging kept chats (2026-12-12, the owner: \"consolidate or merge them ... so they don't pile up but don't get erased accidently\"; docs/JARVIS-API.md section 18.10; jarvis_chat_log.merge_post through jarvis_self_portrait's route door): POST {\"ids\": [two to 20 ids], optional \"title\"} -> ONE new chat holding every message, re-sealed under its own id; the originals are ARCHIVED, never deleted, so no card. Refused: fewer than two or a repeat (400), a missing chat (404), a support record, chatbot, comparison or crisis chat (409), and every request while the private lists are hidden (423). Desktop: the HUD History sidebar's Merge with... (hud_history_act's `merge`). Phone: HistoryScreen's Merge with... (JarvisRuntime.mergeHistory). By chat on both: \"merge this chat with my last chat\" (jarvis_quick chat_merge)."),
    "/api/conversations/branch": ("ported", "Branch chats (2026-12-22; docs/BRANCH-CHATS-DESIGN.md, JARVIS-API section 18.12). Desktop: Brain, History, Branch... (brain.js, history.rs). Phone: HistoryScreen's Branch... (net/ChatBranch.kt, JarvisRuntime.branchCall). Picked messages into a new, incognito or cloud chat."),
    "/api/conversations/merge_back": ("ported", "Branch chats (2026-12-22; docs/BRANCH-CHATS-DESIGN.md, JARVIS-API section 18.12). Desktop: Brain, History, Branch... (brain.js, history.rs). Phone: HistoryScreen's Branch... (net/ChatBranch.kt, JarvisRuntime.branchCall). A branch's new messages, or a summary, back into the original."),
    "/api/conversations/unmerge_back": ("ported", "Branch chats (2026-12-22; docs/BRANCH-CHATS-DESIGN.md, JARVIS-API section 18.12). Desktop: Brain, History, Branch... (brain.js, history.rs). Phone: HistoryScreen's Branch... (net/ChatBranch.kt, JarvisRuntime.branchCall). Undo of that."),
    "/api/conversations/unmerge": ("ported", "Undoing a merge (2026-12-12; docs/JARVIS-API.md section 18.10): POST exactly {\"id\"} -> the originals come back as they were before the merge and the merged copy goes. Refused once the merged chat has new messages (409 changed, so nothing is lost), for a chat no merge made (409), and while the private lists are hidden (423). Desktop: Undo merge in the HUD History menu; phone: Undo merge in HistoryScreen's menu; by chat: \"undo this merge\" (jarvis_quick chat_unmerge)."),
    "/api/conversations/deleted": ("ported", "Recently deleted (2026-12-13, the owner's pick: the undo window for deleting a chat is a setting, 10 minutes, 1 hour or off, starting at 10 minutes; docs/JARVIS-API.md section 18.11; jarvis_chat_log.deleted_get through jarvis_self_portrait's route door): GET -> 200 {\"ok\", \"undo_minutes\", \"conversations\": [{\"id\", \"title\", \"deleted\", \"seconds_left\"}]}, 423 while the private lists are hidden. Desktop: the HUD History sidebar's Recently deleted (hud-history.js, brain/history.rs). Phone: History's Recently deleted (net/ChatLog.kt DELETED_PATH, JarvisRuntime.deletedHistory)."),
    "/api/conversations/restore": ("ported", "Bringing a deleted chat back while its undo window is open (2026-12-13; docs/JARVIS-API.md section 18.11): POST exactly {\"id\"} -> 200 {\"ok\": true, \"id\", \"title\"}, the chat exactly as it was; no card, it only undoes a delete. Refused 404 once the window is up, 409 on a clash, 423 while the private lists are hidden. Desktop: Restore in the HUD's Recently deleted (hud_history_act's `restore`). Phone: Restore in History's Recently deleted (JarvisRuntime.restoreHistory). By chat on both: \"bring back the chat I deleted\" (jarvis_quick chat_restore)."),
    "/api/history/archive": ("ported", "Chat archive (the owner's request of 2026-10-29: \"make sure i can archive and delete chats (with a confirm step)\"; docs/JARVIS-API.md section 18.3; jarvis_chat_log.py, chat-history.patch): POST {\"id\": \"<id>\", \"archived\": true|false} -> {\"ok\": true, \"id\", \"archived\"}; reversible, NO approval card, 400 bad body, 404 not_found, 423 locked while the private lists are hidden. The archived list is the same GET /api/history with `archived=1`, ANDed with limit/before/kind/tag, and every row carries `archived`. Desktop: the HUD's own History panel (an always-visible one-click History door, Archive/Unarchive in a row's menu, the Archived chip - all through the ONE hud_history_act command) and the Brain's History tab (#history-archived switch, brain_history_archive). Phone: HistoryScreen.kt, net/ChatLog.kt, net/HistoryView.kt, JarvisRuntime.archiveHistory. Delete still asks its confirm, in both apps."),
    "/api/wiki": ("ported", "The wiki builder's documents and their state (backend/wiki.patch, 2026-09-24). Both apps list them; neither browses files or reads pages - the vault reaches the phone through Syncthing."),
    "/api/wiki/ingest": ("ported", "\"Add to wiki\" for one document, then its job. Raises one approval card (wiki_update); nothing is written before it is answered."),
    # Backups (backend/jarvis_backup.py, backup.patch; the owner's decision
    # of 2026-09-27; JARVIS-API.md section 45): one locked backup file with a
    # recovery code shown once. `GET /api/backup` is one route at two depths,
    # like /api/folders: the full view (the folder, waiting cards, counts) with
    # `here: true`, and `{available, last_backup_at}` for anything else. Since
    # 2026-10-13 the phone reads the folder itself from `/api/backup/status`
    # and can ASK for a backup through `/api/backup/prepare` +
    # `/api/backup/commit` (both PHONE_ONLY, below). What stays the PC's alone:
    # setting the folder, the PC's own one-call "Back up now", listing,
    # previewing and restoring.
    "/api/storage/cleanup": ("ported", "\"Free up space\": only the ticked categories are sent, and the PC raises ONE storage_cleanup card. Desktop: Settings, Free up space (storage.rs); phone: Settings, Free up space (net/FreeSpace.kt)."),
    "/api/storage/cleanup/plan": ("ported", "\"Free up space\": the dry run both apps read for their sizes; it writes nothing."),
    "/api/backup": ("ported", "\"Backups\": the folder, whether a card is waiting, the last backup and the last restore's outcome (a one-time recovery code included exactly once). Desktop: Settings, Backups (backup.rs get_backup, settings window only), the full view. Phone: the same route is read for the one line it has always carried (\"Last backup: ...\"); the folder's own state comes from `/api/backup/status` (docs/ARCHITECTURE.md section 8)."),
    # 2026-10-24: `/api/backup/commit` moved OUT of PHONE_ONLY and in HERE. The
    # owner's first decision (the phone may ASK, the write is PC-only) left a
    # run the phone started with no way to be written, so the desktop gained
    # `finish_phone_backup` (Settings, Backups, typing the code the phone
    # showed). He then upgraded it the same day to ONE TAP from the phone: the
    # phone's own finish press may now write too. Gemini's Q-A asker guard, the
    # same day, binds that press to the device that MINTED the run or to this
    # PC: another paired device holding the code is refused 403 and writes
    # nothing. Both apps call this one route, and the write still happens on
    # the PC's disk, by the PC's backend.
    "/api/backup/commit": ("ported", "The owner says he has kept the code, and the PC writes the file (2026-10-13; rule changed 2026-10-24, with Gemini's Q-A asker guard the same day; docs/JARVIS-API.md §45; jarvis_backup.request_commit). TWO callers may finish a run: the device that MINTED it - `prepare` records the caller's identity from `handler._jarvis_device`, the same identity jarvis_devices stamps on every request, and the phone's own finish press (ONE TAP after the tick) is accepted for it - or this PC typing the same code (`finish_phone_backup`, the desktop's fallback for a run the phone left waiting). ANY OTHER paired device that holds or has learned the code is refused 403 with plain words (nothing written, folder unchanged) and the run is not spent; the device is checked before the code. A run minted with no recorded identity (a backend without jarvis_devices, or an in-process call) cannot be bound, so possession of the live code still decides for it. The write itself is still done by the PC, into the PC's folder - a phone has no view of that disk and no way to write to it. The old 403 `pc_only` stays gone: the minting phone is not refused for not being the PC. A wrong or missing code is 400 and spends nothing; an expired or never-started run is 409 and writes nothing; no folder at commit is 409 and is recorded as a failed attempt; the run is CLAIMED under the module's lock before the write, so two presses (either app, or both) write ONE file. No new route, no approval card, nothing automatic. Residual risk accepted by the owner on 2026-10-24: the \"I saved it\" tick is a phone-side promise, so a modified or misused phone could write a backup whose code nobody kept and push the oldest of the five kept out. THE GUARD DOES NOT CLOSE THE TOKEN-CHURN GAP: a token holder can prepare and then commit as the device that minted its own run. ARCHITECTURE.md section 8."),
    "/api/backup/before-update": ("deliberate", "Asked by the PC app's own update button before it changes anything (src-tauri/src/backup.rs before_update); the PC answers only itself. A phone-approved update backs up inside jarvis_update._start_helper. ARCHITECTURE.md section 8."),
    "/api/backup/code": ("deliberate", "Makes the one recovery code, shown once, on the PC (2026-12-29; docs/JARVIS-API.md §45.8). The PC's alone: it is the key to every backup, so it is never sent to a phone. ARCHITECTURE.md section 8."),
    "/api/backup/code/check": ("deliberate", "Typing the recovery code to check the newest backup opens (2026-12-30). PC only, like restoring: the code is the key to every backup and is never sent from a phone. The phone shows the three-month reminder in the briefing. ARCHITECTURE.md section 8."),
    "/api/backup/code/confirm": ("deliberate", "The code typed back on the PC that showed it; replacing a code takes one card (§45.8). PC only for the same reason as /api/backup/code. ARCHITECTURE.md section 8."),
    "/api/backup/auto": ("deliberate", "Turning daily backups on is one card on the PC (it names a folder on the PC and runs there); off needs no card. The phone shows the state and can turn it off in chat. ARCHITECTURE.md section 8."),
    "/api/backup/place": ("deliberate", "Adding the cloud folder, USB drive or second PC is choosing a folder on the PC (one card), the same reason as /api/backup/folder. ARCHITECTURE.md section 8."),
    "/api/backup/options": ("deliberate", "Hiding an extra option, before-update, keep-this-one and \"I meant to remove it\" after data vanished: set on the PC's Backups screen. The phone honours the hidden list it reads and can hide or show in chat. ARCHITECTURE.md section 8."),
    "/api/backup/folder": ("deliberate", "Setting the backup folder is the PC's alone: the desktop opens the Windows folder picker in Rust (the same one \"Folders Atlas may look in\" uses) and the PC raises ONE approval card (change_own_config); the PC refuses the route from any other device (jarvis_owner_check.from_this_pc). A phone has no view of the PC's folders to pick from. ARCHITECTURE.md section 8."),
    "/api/backup/now": ("deliberate", "The PC's own ONE-CALL \"Back up now\": it writes one file into a folder already on this PC and returns that file's one-time recovery code in the same answer, with no chance to show the code before the file exists. Still refused from any device but the PC. The phone does not call it and must not: its own two-call path (`/api/backup/prepare` + `/api/backup/commit`) is what puts the code in front of the owner first. ARCHITECTURE.md section 8."),
    "/api/backup/stories": ("deliberate", "The switch for copying the Story desk folder along with each backup: the folder and the backup folder are both on the PC, so it is PC-only, like the backup folder. On raises one change_own_config card. A phone can see nothing of it. ARCHITECTURE.md section 8."),
    "/api/backup/restore/stories": ("deliberate", "Unpacks one backup's story copy into a new folder on the PC's disk: PC-only, needs that backup's recovery code. ARCHITECTURE.md section 8."),
    "/api/backup/list": ("deliberate", "The kept backup files, by name and date - PC-only, the same reason as the folder above: a phone has nothing to do with a list of files on the PC's disk. The phone's own state line comes from `/api/backup/status`, which names the folder's last segment and a count, never a file list. ARCHITECTURE.md section 8."),
    "/api/backup/restore/preview": ("deliberate", "Decrypts a backup to show counts and a date, PC-only - the backup file is on the PC's disk, and the recovery code is typed there. ARCHITECTURE.md section 8."),
    "/api/backup/restore": ("deliberate", "Restoring replaces memory, chat history, review decks, settings and notes with an older backup, and (from 2026-10-05) puts that backup's copy of the backend's own top-level *.py files back into the folder jarvis_backup.py runs from, so the code comes back with the data: PC-only, ONE approval card that always needs Windows Hello (jarvis_owner_check.PC_ONLY_ACTIONS refuses its approval from any other device too, whatever the gate's own risk table says). ARCHITECTURE.md section 8."),
    "/api/backup/delete-older": ("deliberate", "Deleting older backups makes one fresh locked backup and removes older files from the PC's disk: PC-only (POST /api/backup/delete-older), raises ONE change_own_config approval card on the PC. The phone shows the read-only notice that copies in older backups stay until they age out. ARCHITECTURE.md section 8."),
    # Goals: a plan the owner edits, one card per acting step (the owner's
    # "build it now", 2026-09-27; JARVIS-API.md section 59; backend
    # jarvis_goals.py). Both apps: the desktop's Brain -> Work -> Goals
    # (brain/goals.rs) and the phone's Brain -> Goals (net/Goals.kt).
    "/api/goals": ("ported", "The list of goals, plus the PC's own limits (steps per plan, open goals, text lengths). A read. Desktop: Brain -> Work -> Goals (brain/goals.rs brain_goals). Phone: net/Goals.kt."),
    "/api/goals/{id}/accept": ("ported", "The owner's edited plan (or the draft as it stood) is kept, and the goal becomes active. The ONE place this feature can raise a card - the backend's own weekly-check-in `schedule_repeat` card (the same one a repeating reminder or the morning briefing already raises), approving nothing that acts. Held on a stale link (brain_goals_accept)."),
    "/api/goals/{id}/step": ("ported", "Marks one step done or not - no card, the same shape as ticking off a to-do item. Held on a stale link (brain_goals_step)."),
    "/api/goals/{id}/stop": ("ported", "Stops tracking the goal and deletes its check-in job on the PC - no card, immediate, the same rule every \"stop tracking this\" control in this project follows. Held on a stale link (brain_goals_stop)."),
    # Habits and Mood (2026-12-10; JARVIS-API.md section 180; backend
    # jarvis_habits.py and jarvis_mood.py). Both apps, one store, no card: a
    # tick and a mood number are personal logging, like ticking a to-do, and
    # neither store is ever learned from (backend/test_learning_exclusion.py).
    # Desktop: Brain -> Work -> Habits and Mood (brain/life_log.rs). Phone: Brain
    # -> Money and time -> Habits and Mood (net/LifeLog.kt, HabitsMoodPlate.kt).
    "/api/habits": ("ported", "The habit list (each habit with its recent ticks, as rows) and a new habit in the owner's own words. A read and one cardless write, held on a stale link (brain_habits, brain_habits_create). No score, streak or percentage anywhere."),
    "/api/habits/{id}/tick": ("ported", "ONE tick for today, idempotent per habit per day; the PC picks the day. No card. Held on a stale link (brain_habits_tick)."),
    "/api/habits/{id}/untick": ("ported", "Takes back today's tick - a mistaken tap. No card, immediate. Held on a stale link (brain_habits_untick)."),
    "/api/habits/{id}/stop": ("ported", "Stops tracking a habit and keeps every tick. No card, immediate, no confirm dialog - the rule every stop-tracking control here follows. Held on a stale link (brain_habits_stop)."),
    "/api/habits/{id}": ("ported", "One habit with a year of ticks (?days=365), as rows, for its year grid and month calendar (2026-12-11, Streak step 1). A read, never held; display only. No card. (brain_habit_days on the desktop, JarvisRuntime.habitDays on the phone.)"),
    "/api/mood": ("ported", "One 1-5 number a day with optional words (GET reads the last 30 days as rows, POST logs or clears today). No card, nothing learned, never the crisis path. Held on a stale link (brain_mood, brain_mood_set, brain_mood_clear)."),
    "/api/trackers": ("ported", "Trackers (2026-12-15): GET reads every tracker with its newest entries and this month's plain sum; POST makes ONE change named by `do` (create, log, remove one entry, rename, delete). No card, nothing learned, notes hidden while private lists are hidden; deleting a whole tracker asks 'are you sure' first on both apps. Held on a stale link (brain_trackers, brain_trackers_act on the desktop; JarvisRuntime.trackers / trackerChange, net/Trackers.kt on the phone)."),
    "/api/workout/profile": ("ported", "The workout coach's style profile: the owner's own words on how they train, units, days a week, rest between sets, how to move forward, things to avoid (GET reads, POST saves or clears). No card, nothing learned, words hidden while private lists are hidden. Held on a stale link (brain_workout, brain_workout_save, brain_workout_clear)."),
    "/api/workout/log": ("ported", "The workout coach's log (step 2): GET ?days=N reads the entries, newest first; POST adds one entry (only the fields the PC knows) or {\"delete\": id} removes one. No card, nothing learned, notes hidden while private lists are hidden. Held on a stale link (brain_workout_log, brain_workout_log_add, brain_workout_log_delete)."),
    "/api/workout/progress": ("ported", "The workout coach's progress (step 3): GET ?days=N (and optional exercise=) reads history and bests per exercise from the log only - a best is a number the owner logged, nothing is estimated. Read only, no card, no notes in it (brain_workout_progress)."),
    "/api/workout/ideas": ("ported", "The workout coach's next-session ideas (step 4): GET reads ideas from the owner's own last sessions and the progress setting they chose - hold steady or go easier, one small step only after an easy session when they chose to add weight or reps. Read only, no card; the owner decides (brain_workout_ideas)."),
    # Quiz me on a text (the owner's decision of 2026-09-30; JARVIS-API.md
    # section 98; backend jarvis_quiz.py, quiz.patch). Both apps: the desktop's
    # Brain -> Quiz (brain/quiz.rs) and the phone's Brain -> Quiz (net/Quiz.kt).
    "/api/quiz": ("ported", "Start a quiz: the owner's pasted text (200-20000 characters) and a question count go to the local model, which writes the questions; kept in memory only, no card, never learned from. Desktop: brain/quiz.rs. Phone: net/Quiz.kt."),
    "/api/quiz/{id}": ("ported", "Read one open quiz (the questions, the marks so far; a question's source passage only once it is answered). Held on a stale link (not_found). Desktop: brain/quiz.rs. Phone: net/Quiz.kt."),
    "/api/quiz/{id}/answer": ("ported", "Mark one typed answer against that question's passage only (Got it / Partly / Not yet plus one sentence); no card. Desktop: brain/quiz.rs. Phone: net/Quiz.kt."),
    "/api/quiz/{id}/finish": ("ported", "End the quiz with the short \"look at these again\" summary; the quiz is forgotten. Desktop: brain/quiz.rs. Phone: net/Quiz.kt."),
    "/api/quiz/{id}/stop": ("ported", "Stop and forget the quiz at once, no summary. Desktop: brain/quiz.rs. Phone: net/Quiz.kt."),
    "/api/youtube": ("ported", "\"Quiz me on a YouTube video\" (the owner's decision of 2026-09-30; backend/jarvis_youtube.py, backend/youtube.patch; docs/JARVIS-API.md section 112; the frozen contract is docs/STUDY-FROM-TEXT-DESIGN.md section 14). GET: whether the PC has the feature, its fixed words and limits, and the newest request (or null). A read; also how an app finds out the PC does not have it yet (a 404). Desktop: brain/youtube.rs (brain_youtube_info). Phone: net/Youtube.kt."),
    "/api/youtube/quiz": ("ported", "\"Quiz me on a YouTube video\" (the owner's decision of 2026-09-30; backend/jarvis_youtube.py, backend/youtube.patch; docs/JARVIS-API.md section 112; the frozen contract is docs/STUDY-FROM-TEXT-DESIGN.md section 14). POST {url, count?, title?, language?}: checks the link's shape, raises ONE approval card for that link (gate action youtube_captions_read, tier ask, a risky approval; it breaks YouTube's terms and may be blocked), and answers 202 with a request. Nothing is fetched before a yes. Held on a stale link in both apps. Desktop: brain/youtube.rs (brain_youtube_start). Phone: net/Youtube.kt."),
    "/api/youtube/{id}": ("ported", "\"Quiz me on a YouTube video\" (the owner's decision of 2026-09-30; backend/jarvis_youtube.py, backend/youtube.patch; docs/JARVIS-API.md section 112; the frozen contract is docs/STUDY-FROM-TEXT-DESIGN.md section 14). GET one request: waiting / fetching / writing / ready (with the ordinary quiz, marked provenance outside) / denied / timed_out / withdrawn / refused / failed (with a plain message). Polled about every 2 seconds while the card is open. A read, not held on a stale link. Desktop: brain/youtube.rs (brain_youtube_get). Phone: net/Youtube.kt."),
    "/api/youtube/{id}/cancel": ("ported", "\"Quiz me on a YouTube video\" (the owner's decision of 2026-09-30; backend/jarvis_youtube.py, backend/youtube.patch; docs/JARVIS-API.md section 112; the frozen contract is docs/STUDY-FROM-TEXT-DESIGN.md section 14). POST: withdraw a request whose card has not been answered; a yes that arrives later fetches nothing. Refused once the captions are being read. Not held on a stale link (it only ever makes things safer). Desktop: brain/youtube.rs (brain_youtube_cancel). Phone: net/Youtube.kt."),
    '/api/quiz-cloud': ("ported", '"Grade this better" (the owner\'s decision of 2026-09-30; backend/jarvis_quiz_cloud.py, backend/quiz-cloud.patch; docs/JARVIS-API.md section 113; the frozen contract is docs/STUDY-FROM-TEXT-DESIGN.md section 15). GET: whether the PC has the feature, its fixed words, which cloud services are set up (no key), and the newest request (or null). A read; a 404 means the PC does not have it yet. Desktop: brain/quiz_cloud.rs (brain_quiz_cloud_info). Phone: net/QuizCloud.kt.'),
    '/api/quiz-cloud/grade': ("ported", '"Grade this better" (the owner\'s decision of 2026-09-30; backend/jarvis_quiz_cloud.py, backend/quiz-cloud.patch; docs/JARVIS-API.md section 113; the frozen contract is docs/STUDY-FROM-TEXT-DESIGN.md section 15). POST {quiz_id, service?}: checks the quiz (text quiz, answered, no crisis answer, nothing private), picks the cheapest set-up cloud service and raises ONE approval card (gate action quiz_cloud_grade, tier ask, a risky approval) listing exactly what would leave the PC; answers 202 with a request. Nothing is sent before a yes. Held on a stale link in both apps. Desktop: brain/quiz_cloud.rs (brain_quiz_cloud_start). Phone: net/QuizCloud.kt.'),
    '/api/quiz-cloud/{id}': ("ported", '"Grade this better" (the owner\'s decision of 2026-09-30; backend/jarvis_quiz_cloud.py, backend/quiz-cloud.patch; docs/JARVIS-API.md section 113; the frozen contract is docs/STUDY-FROM-TEXT-DESIGN.md section 15). GET one request: waiting / sending / ready (with the new marks and the quiz) / denied / timed_out / withdrawn / refused / failed (with a plain message). Polled about every 2 seconds while the card is open. A read, not held on a stale link. Desktop: brain/quiz_cloud.rs (brain_quiz_cloud_get). Phone: net/QuizCloud.kt.'),
    '/api/quiz-cloud/{id}/cancel': ("ported", '"Grade this better" (the owner\'s decision of 2026-09-30; backend/jarvis_quiz_cloud.py, backend/quiz-cloud.patch; docs/JARVIS-API.md section 113; the frozen contract is docs/STUDY-FROM-TEXT-DESIGN.md section 15). POST: withdraw a request whose card has not been answered; a yes that arrives later sends nothing. Refused once it is being sent. Not held on a stale link. Desktop: brain/quiz_cloud.rs (brain_quiz_cloud_cancel). Phone: net/QuizCloud.kt.'),
    # Review decks and typed Spanish practice (the owner's decision of
    # 2026-09-30; JARVIS-API.md section 102; backend jarvis_decks.py,
    # decks.patch; docs/QUIZ-DECKS-DESIGN.md). Both apps: "My study decks"
    # beside the quiz in Brain (desktop brain/decks.rs, phone net/Decks.kt and
    # ui/screens/DecksPlate.kt). The optional `keep` body of
    # /api/quiz/{id}/finish is a field, not a route. The one desktop-only
    # item, the later unencrypted export (a file dialog), is not built.
    "/api/decks": ("ported", "The deck list (name, cards, ready, paused), the day's counts and the plain \"N cards ready\" line (GET); a new empty deck (POST). No card: the owner's own tap saves the owner's own words, sealed on the PC. Desktop: brain/decks.rs. Phone: net/Decks.kt."),
    "/api/decks/settings": ("ported", "New cards a day, 0 to 20 (default 5). A setting the owner changes; no card. Desktop: brain/decks.rs. Phone: net/Decks.kt."),
    "/api/decks/{id}/act": ("ported", "Rename, pause, resume or delete one deck; delete asks \"are you sure?\" in the app and is immediate. No card. Desktop: brain/decks.rs. Phone: net/Decks.kt."),
    "/api/decks/{id}/cards": ("ported", "One deck's cards (front, back, passage) for managing them; hidden by both apps under Hide memory lists and chat history. Desktop: brain/decks.rs. Phone: net/Decks.kt."),
    "/api/decks/{id}/cards/{id}/act": ("ported", "Edit a card's front or back, or delete the card (\"are you sure?\" in the app). No card. Desktop: brain/decks.rs. Phone: net/Decks.kt."),
    "/api/review": ("ported", "The next card to review, the ready count and the run's progress (at most 20 at a time). Reviewing calls no model. Desktop: brain/decks.rs. Phone: net/Decks.kt."),
    "/api/review/reveal": ("ported", "Show a card's back (the answer and its source passage, with the label for a model-written key). A card can be rated only after this. Desktop: brain/decks.rs. Phone: net/Decks.kt."),
    "/api/review/rate": ("ported", "The owner's own rating (Didn't remember / Remembered, with effort / Remembered / Easy); py-fsrs works out when the card comes back. Held on a stale link. Desktop: brain/decks.rs. Phone: net/Decks.kt."),
    "/api/review/more": ("ported", "\"Do 10 more\": raises the current run's limit of 20 by 10. Desktop: brain/decks.rs. Phone: net/Decks.kt."),
    # Topic controls (the owner's decision of 2026-09-30; JARVIS-API.md section
    # 107; backend jarvis_topics.py, topics.patch, rebuilt/jarvis_memory.py;
    # docs/TOPIC-CONTROLS-DESIGN.md, "Slice contract (frozen)"). Built on the
    # backend first; both apps get Brain -> Memory -> Topics. `planned` until
    # each app calls it. Deliberately one-sided when built (ARCHITECTURE.md
    # section 8): the phone does not edit a topic's keywords (typing long lists
    # is deep configuration) and has no Galaxy; every route below is still
    # called by both apps.
    "/api/topics": ("ported", "GET: the topics with counts, modes, unchecked labels and the week's skip counts. POST {op: add|rename|style|move|words|private|delete}: the owner's own topic list. Turning off / marking private is at once; clearing the private mark or deleting a private topic into a looser home is ONE card (topic_loosen). Held on a stale link. Hidden names under Hide memory lists."),
    "/api/topics/mode": ("ported", "POST {id, mode}: Learn and use / Use but don't learn / Learn but don't use / Off. Stricter is at once; a private topic turned back on is 202 waiting with ONE card (topic_loosen). Held on a stale link."),
    "/api/topics/preview": ("ported", "GET ?id=&mode=: what the change would do, in numbers and a plain line (the picker shows it); never any fact words."),
    "/api/topics/review": ("ported", "GET ?after=&limit=: the facts Atlas sorted by guessing and the owner has not checked, in batches of 10 grouped by topic. A memory list: hidden under Hide memory lists."),
    "/api/topics/file": ("ported", "POST {ids, topic_id} files facts by the owner's tap; POST {ids, confirm: true} is \"These are right\". A batch out of a private topic into a looser one is ONE card."),
    "/api/topics/hidden": ("ported", "GET ?id=: the facts of an Off topic (\"Show them\"). A memory list: hidden under Hide memory lists."),
    "/api/topics/settings": ("ported", "POST {model_help}: let the local model suggest a topic for a few Unsorted facts a night (off to start; no card - it reads the owner's own facts with the local model, as the learner already does)."),
    # Projects (the owner's decision of 2026-09-28; backend/jarvis_projects.py,
    # projects.patch; JARVIS-API section 88). Both apps since build step 3:
    # desktop Brain -> Projects (brain/projects.rs projects_read /
    # projects_write / projects_choose_folder, Brain window only;
    # projects.js, projects-panel.js), phone Brain -> Projects
    # (ProjectsPlate.kt, net/Projects.kt, JarvisRuntime.projectsRead /
    # projectsWrite). Choosing a coding project's folder and writing a
    # benchmark's command are fields of a body, not routes: the phone never
    # sends them and shows "Set on your PC", and the PC refuses them from any
    # other device (ARCHITECTURE section 8). Every change is held on a stale
    # link in both apps except Shareable OFF.
    # "Forget a time frame" (the owner's decision of 2026-09-28;
    # backend/jarvis_forget_range.py, forget-range.patch; JARVIS-API section
    # 64). Both apps: the desktop's Brain -> History, the phone's Brain.
    "/api/memory/forget_range": ("ported", "Forget a time frame: the status (GET - a card waiting, the second yes held, the 10-minute Undo, the days a spoken request filled in, the pinned chats kept) and \"Forget these\" (POST - the ticked ids; the PC raises ONE approval card carrying the COUNT of facts and chats and the days, since the owner's ruling of 2026-11-13, \"Show the count, allow it\" - every title and date stays on the checked list the preview returned - AND changes nothing: it holds them for the second yes). Both apps; held on a stale link and refused while the list is hidden."),
    "/api/memory/forget_range/preview": ("ported", "Forget a time frame: the facts saved and the chats from some days, each with its words, the pinned chats kept (`pinned_kept`) and the measured `estimate` (GET). Both apps; the words hidden with the private lists - `pinned_kept` carries chat TITLES and both apps hide it with the rest (the desktop's Rust `redact()`, the phone's `ForgetRange.redact`)."),
    "/api/memory/forget_range/confirm": ("ported", "Forget a time frame: the SECOND yes (owner, 2026-11-04) - POST {\"id\", \"yes\": true} and only then are the facts forgotten and the chats deleted, with the 10-minute Undo. Both apps draw it: desktop Brain -> History and the phone's Brain show the held id, the PC's own sentence and the minutes left, send a literal `yes: true` (never a string), and say every 400/409 in the PC's own words. Held on a stale link like \"Forget these\", and refused while the private lists are hidden."),
    "/api/memory/forget_range/undo": ("ported", "Forget a time frame: Undo within 10 minutes of the second yes - one tap, no card, never held on a stale link. Both apps."),
    "/api/projects": ("ported", "Projects: the list (GET) and creating one (POST). Both apps; the phone creates life projects only (a coding project's folder, and an app Atlas builds - new or adopted from the list's unlinked_apps - are set up on the PC: nothing on the phone can fill an app, ARCHITECTURE section 8)."),
    "/api/projects/{id}": ("ported", "One project: read it (GET) or change what the owner typed (POST) - instructions, notes, and clearing the folder. Both apps; choosing the folder is the desktop's (the Windows picker, projects_choose_folder)."),
    "/api/projects/filing": ("ported", "\"File facts from project chats\" (2026-12-24): the one switch, on unless turned off, no card either way. Both apps, on a project's page under its facts."),
    "/api/projects/outside": ("ported", "\"Use project facts in ordinary chats\" (2026-12-24): on unless turned off, no card either way. Both apps, on a project's page under its facts, and by asking."),
    "/api/projects/{id}/facts": ("ported", "The ids of the facts filed under one project (GET); the words come from /api/memory/used. Both apps, on the project's page. Labelling a fact by hand (POST) has no button in either app."),
    "/api/projects/{id}/facts/{id}/move": ("ported", "Move one fact to another project. Both apps."),
    "/api/projects/{id}/facts/{id}/unlabel": ("ported", "Take one fact out of a project; the fact stays. Both apps."),
    "/api/projects/{id}/facts/{id}/forget": ("ported", "Forget one fact from a project, after \"are you sure?\". Both apps."),
    "/api/projects/{id}/delete": ("ported", "Delete one project after \"are you sure?\". Both apps."),
    "/api/projects/{id}/shareable": ("ported", "The Shareable switch: ON is one approval card on the PC, OFF is instant and never held on a stale link. Both apps."),
    # The desktop's one-click hub note (PM4, 2026-11-21): the fourth route of
    # the FROZEN PM4 contract in JARVIS-API section 88.12 (the build record is
    # 88.11). This desktop half's only new route, and deliberately not on the
    # phone: it can ask Atlas in chat for the same one-way note.
    "/api/projects/{id}/export": ("ported", "The one-click hub note (POST; JARVIS-API section 88.12, the FROZEN PM4 route contract): it calls the SAME export_hub() the PM2 chat tool calls, so the notes editor raises its ONE `edit_vault_note` card - no new card class and no second writer. Both apps have the Export button since 2026-12-12: the desktop's Projects page and the phone's project view (ProjectsPlate.kt, net/ProjectExport.kt), held on a stale link. 202 while the card waits, 200 when it ended; an unknown project is 404 and a GET is 405."),
    # An app inside a project (docs/APPS-IN-PROJECTS-DESIGN.md, JARVIS-API section 92).
    "/api/projects/{id}/app/tasks": ("deliberate", "Start a task in an app project (POST): an empty copy of the app to work in, no card. The desktop's (New task on a project's page). The phone reads an app's open tasks from the project itself and can look at, merge and discard them, but starts none: with no way to paste a change in (deep editing stays off the phone) an empty task has nothing to offer there. The backend would take it from either app. ARCHITECTURE section 8."),
    "/api/projects/{id}/app/tasks/{id}": ("ported", "Read one task of an app: its files and the whole comparison (GET). Both apps show the whole change before Merge; the phone pages it and opens Merge only on the last page."),
    "/api/projects/{id}/app/tasks/{id}/files": ("deliberate", "Paste a change into a task (POST, `<<<FILE>>>` blocks). The PC only (403 pc_only): a paste of code is deep editing, which stays off the phone (CLAUDE.md standing rule), and it lands only in the task's own copy - the merge card decides. The desktop's paste box. ARCHITECTURE section 8."),
    "/api/projects/{id}/app/tasks/{id}/merge": ("ported", "Merge a task into its app: raises ONE risky approval card (app_merge_change) with every file and the whole change, approved on either device (Windows Hello on the PC, the screen lock on the phone; never from a widget or notification). Both apps; held on a stale link."),
    "/api/projects/{id}/app/tasks/{id}/discard": ("ported", "Throw a task away after \"are you sure?\"; a card waiting for it is withdrawn. Both apps; held on a stale link."),
    "/api/projects/{id}/benchmarks": ("ported", "Define a benchmark. Both apps for a number; a coding command is the desktop's (the PC refuses it from anywhere else)."),
    "/api/projects/{id}/benchmarks/{id}": ("ported", "One benchmark: its chart points (GET) or a change (POST) - both apps use it for \"Mark private\"."),
    "/api/projects/{id}/benchmarks/{id}/delete": ("ported", "Delete one benchmark after \"are you sure?\". Both apps."),
    "/api/projects/{id}/benchmarks/{id}/log": ("ported", "Log one number, the owner's own tap, no card. Both apps; a private number's answer stays out of anything spoken."),
    "/api/projects/{id}/benchmarks/{id}/results/{id}/delete": ("ported", "Remove one logged number (a typo). Both apps."),
    "/api/projects/{id}/benchmarks/{id}/unmark": ("ported", "Take a private mark off a benchmark (the owner, 2026-09-28): the owner's own mark at once; a mark Atlas made from the name raises ONE change_own_config card. Both apps."),
    # PM4 (2026-11-21): the plan store's ONE read and the two work-item doors,
    # served to BOTH apps and FROZEN as the first three routes of the PM4
    # contract in JARVIS-API section 88.12 (the build record is 88.10). The
    # phone draws its concise Projects screen (ProjectsPlate.kt,
    # net/ProjectPlan.kt) from the plan read and calls both writes (Done, Quick
    # Add); the desktop's PM4 plan board (projects.js/projects-panel.js) reads
    # the same route, moves a card's status through the same door and adds a
    # work item through the same add - so all three are `ported`. Cardless by
    # design and NOT a hole: they are the owner's own taps on their own rows
    # (the `todo_add` owner-direct tier), going through the store's existing
    # `add_work_item` / `set_work_item_status` so the safety is the model path's
    # own - one event and one `jarvis_undo` receipt, no date accepted from this
    # door, no force flag, no new card class, no gate row. Held on a stale link
    # by both apps.
    "/api/projects/{id}/plan": ("ported", "The plan store's one read (GET; JARVIS-API section 88.12, the FROZEN PM4 route contract, ruling 5.3 of 2026-11-21): objective, milestones with their progress counts, work items as stored, the ready ids in the store's own order (capped at PLAN_READY_MAX, with counts.ready the true total) and the newest PLAN_EVENTS_MAX events - every value the store's own, a missing date null and never invented, the honest empty for a project with no plan rows, and the read writes nothing (it never creates projects.db). Both apps call it: the phone's PM4 Projects screen reads it for the Projects list, the Next 3 ready tasks (the phone caps the READOUT at 3; the route sends the store's own order) and the spoken summary, and the desktop's PM4 page reads the same route for its board. Frozen, so a change is written in JARVIS-API section 88.12 first."),
    "/api/projects/{id}/work_items": ("ported", "Add ONE work item the owner typed (POST {\"title\"}; JARVIS-API section 88.12, the FROZEN PM4 route contract, ruling 5.3 of 2026-11-21): Quick Add, cardless, through the store's existing `add_work_item` - one `work_item_added` event, no date parsed from words and none invented, the title bounded by the store's own limit, and any other body key (due_date included) refused 400 so this door can never date or state a task. Both apps call it: the phone's Quick Add and the desktop plan board's own quick add. Frozen, so a change is written in JARVIS-API section 88.12 first."),
    "/api/projects/{id}/work_items/{id}/status": ("ported", "Move ONE work item between the store's SEVEN states (POST {\"status\"}; JARVIS-API section 88.12, the FROZEN PM4 route contract, ruling 5.3 of 2026-11-21): the Done tap, cardless, through the store's EXISTING `set_work_item_status` - one `work_item_status` event and the normal one-click `jarvis_undo` receipt, no second write and no second receipt; a status outside the seven is refused in the store's words and a second tap on the same state changes nothing (changed: false). Both apps call it: the phone's Done tap and the desktop board's move use this same door. Frozen, so a change is written in JARVIS-API section 88.12 first."),
    # Pairing a phone by QR code, with a key per device (docs/PAIRING-DESIGN.md
    # phase 1, docs/JARVIS-API.md section 90; backend/jarvis_devices.py).
    "/api/devices": ("ported", "The device list (docs/JARVIS-API.md section 90.4): This PC, every paired device with its own Remove, and the old shared key's row - never a key or a hash. Desktop: Settings, Devices. Phone: Settings, Devices (DevicesPlate.kt)."),
    "/api/devices/remove": ("ported", "Remove ONE device, immediate, no card (it only takes access away, like Forget); a list is refused. Both apps ask \"Remove <name>?\" first."),
    "/api/devices/label": ("ported", "The owner's own name for a device he already paired (docs/MULTI-DEVICE-DESIGN.md, the first slice, 2026-10-09): kept beside the key and shown in both apps; immediate, no card, and never held - a label grants nothing and revokes nothing, unlike the pairing card it can never raise. An empty label clears it, and the device goes back to the name it gave itself. Both apps: Settings, Devices (devices.js, DevicesPlate.kt)."),
    "/api/devices/abilities": ("deliberate", "The per-phone abilities page (2026-12-11, docs/JARVIS-API.md section 239): one on/off switch per thing a paired phone may do (media buttons, notifications, sending files to the PC, receiving files from it), all ON until the owner turns one OFF. **Desktop only, one-sided on purpose:** switched from THIS PC ONLY, immediate and no card (everything starts on; a phone is refused, so it can never widen itself). Desktop: Settings, Devices, a checkbox list on each phone's row (devices.js). The phone only READS the list (GET /api/devices) and shows 'Switched off on your PC: ...' under each phone (DevicesPlate.kt), because a phone that could flip its own switches could widen its own limits; docs/ARCHITECTURE.md section 8 records it."),
    # One-button clipboard push (2026-12-12, docs/JARVIS-API.md section 242): the
    # phone presses a button to push to the PC, the PC presses one to push to the
    # phone; each side's text waits in a holding slot until a person presses Copy.
    "/api/clip/send": ("deliberate", "The PC's button: reads THIS PC's clipboard when pressed and holds it for the phone (PC only, held on a stale link). **Desktop only, one-sided on purpose:** it is the PC's half of a two-way push; the phone's half is POST /api/clip/push (docs/ARCHITECTURE.md section 8). Desktop: Settings, Devices, Clipboard (devices.js, devices_clip). Nothing is written to the phone's clipboard until Copy is pressed there."),
    "/api/clip/held": ("deliberate", "What a phone pushed, waiting on this PC (PC only; the phone is the one that pushed it and has no use for reading it back). **Desktop only, one-sided on purpose** (docs/ARCHITECTURE.md section 8). Copy to this PC is a button; nothing lands on this PC's clipboard by itself."),
    "/api/clip/clear": ("ported", "Forget one holding slot: the PC may clear either, the phone only what was sent to it. Desktop: Forget it (devices_clip clear_held). Phone: Forget it / after Copy (ClipboardPlate.kt)."),
    "/api/devices/cut-off": ("deliberate", "Cut off a lost or stolen phone (2026-12-26): every paired phone removed and the old shared key retired, in one step, PC only. **Desktop only, one-sided on purpose:** the phone is the thing being cut off, and whoever holds a lost one must not be able to cut the others off (docs/ARCHITECTURE.md section 8). Desktop: Settings, Devices, Cut off a lost phone (devices.js, devices_cut_off), or \"cut off my phone\" in chat on the PC."),
    "/api/devices/shared": ("ported", "Retire the old shared key for other devices ({\"retired\": true}): immediate, from either app; refused (409 uses_it_yourself) when the request itself used the shared key from another device. Bring it back ({\"retired\": false}) is the desktop's only: PC only, ONE unretire_shared_key card with Windows Hello, refused under Lockdown - the phone never sends it (docs/PAIRING-DESIGN.md 7.2, ARCHITECTURE section 8)."),
    # The owner's clean-up of duplicate/inactive devices (Gemini ruling 5.6,
    # 2026-11-21): the DESKTOP's Settings -> Devices offers it. The dry run asks
    # what WOULD be removed (a read); the confirm ends in the PC's own
    # `devices_cleanup` approval card. The phone gets no clean-up button in this
    # slice, so this is a recorded one-sided decision, not a missing screen.
    # MERGED 2026-11-21 with main's #1451 backend half (the same route, shipped
    # `planned` + PENDING_CLIENTS because no app called it): this branch ships
    # the desktop button that CALLS it (jarvis-desktop/src-tauri/src/devices.rs
    # CLEANUP_PATH, src/devices.js `devices_cleanup`), the phone still has no
    # call site, so the route is `deliberate` here and main's PENDING_CLIENTS
    # line was removed with it - a pending entry must not survive its first
    # client (the checker fails on that, section "PENDING_CLIENTS" below).
    "/api/devices/mint": ("deliberate", "The key button (the owner's choice of 2026-12-12): Settings, Devices on the PC makes a laptop or browser key behind Windows Hello, beside the PowerShell way (`jarvis_devices.py --add-device`). **Desktop only, one-sided on purpose:** the PC answers it ONLY for a request from the PC itself, because making a key that skips the pairing card is right for a person at the PC and never over the network - a phone or laptop that could mint keys could let anything in. The phone pairs by QR code and lists the result. docs/ARCHITECTURE.md section 8."),
    "/api/devices/mint-methods": ("deliberate", "Which ways may make a laptop/browser key (the Settings button, PowerShell), 2026-12-12. Desktop only, for the same reason as /api/devices/mint: the PC answers it only from the PC itself, and the desktop asks Windows Hello first. The phone reads nothing new: the switch only matters at the PC."),
    "/api/devices/cleanup": ("ported", "The owner's dry-run-first clean-up of duplicate/inactive devices (Gemini ruling 5.6, 2026-11-21) is on both apps since the owner's yes of 2026-12-13, which replaced ruling 5's desktop-only line: the desktop's Settings -> Devices and the phone's Settings -> Devices (DevicesPlate.kt, net/DeviceCleanup.kt) each ask the PC what WOULD be removed first, and only the confirm applies it - ending in the PC's own `devices_cleanup` approval card (202 while it waits, 200 with the removed/kept counts after the owner answers). The PC keeps anything active within 30 days, the last active device and the device asking, so the phone can never clean itself away; the phone's confirm is held on a stale link. ARCHITECTURE section 8, JARVIS-API section 231."),
    # PWA slice 2 (2026-10-23): the BROWSER is the client here. The phone is
    # already a paired device with its own key and never opens a cookie session,
    # so neither route is ported to it - ARCHITECTURE section 8.
    "/api/devices/web-session": ("deliberate", "A BROWSER exchanges the key the owner printed for it on the PC for the HttpOnly jarvis_token cookie (docs/JARVIS-API.md section 90, backend/jarvis_devices.py web_session). Called by the browser bridge (jarvis-desktop/src/hud-web-bridge.js) when the HUD page is served to a tablet/laptop browser: it is the pairing sheet, and the cookie is what makes the page's reads, chat, normal approvals and the event stream work without putting a key in the page. The phone pairs as its own device with its own key and holds no cookie, so it never sends this; ARCHITECTURE section 8."),
    "/api/devices/web-logout": ("deliberate", "Clearing the BROWSER's own session cookie (keyless on purpose - it revokes nothing; Remove is the route that cuts a device off). Only the browser bridge calls it, when the owner signs this browser out; the phone has no cookie session to clear, so it is not ported; ARCHITECTURE section 8."),
    "/api/pair/start": ("deliberate", "Starting a pairing is the PC's alone (docs/PAIRING-DESIGN.md 6.1 and section 12): the QR code and the typed code are shown on the PC and the pair_device card is approved there with Windows Hello; the backend refuses the route from any other device (403 pc_only). ARCHITECTURE section 8."),
    "/api/pair/session": ("deliberate", "Watching a pairing is the PC's alone: the Devices panel that shows the QR code reads it every 2 s; PC only on the backend (403 pc_only). ARCHITECTURE section 8."),
    "/api/pair/cancel": ("deliberate", "Cancelling a pairing is the PC's alone (the panel's Cancel); PC only on the backend. ARCHITECTURE section 8."),
    # Start the local model (the owner's decision of 2026-10-13, after both of
    # his Ollama lanes were dead for about five hours; backend/model-lanes.patch,
    # backend/jarvis_model_lanes.py; JARVIS-API section 133). The button that
    # sits on the standing "the local model isn't running" line both apps
    # already draw (PR #409), and ONE action: run HIS OWN Windows logon task for
    # the lane the chat uses - never `ollama serve`, never a task name typed
    # from memory - and then watch that lane's `/api/tags` until it answers, so
    # "starting" is never reported as "up". One lane, the one Atlas talks to
    # (OLLAMA_URL's port - 11436 on his PC), never both.
    #
    # On BOTH apps, and genuinely useful on the phone: starting a lane on the PC
    # while away from the desk is exactly when the owner cannot reach the PC by
    # hand. That is why neither side is one-sided, and why there is nothing to
    # write in ARCHITECTURE section 8 for these two.
    #
    # NO approval card, on purpose, and it is the tier decision rather than an
    # omission: his own logon task already runs this exact command unattended at
    # every logon, so a card here would only be stricter than the thing it
    # duplicates. The press itself is the owner's explicit act. There is also
    # deliberately no `{"lane": ...}` and no `{"all": true}`: no client can start
    # a lane the chat is not on, and nothing can start both at once. See
    # jarvis_model_lanes.py's "PERMISSION" section.
    "/api/model-lanes": ("ported", "The lane the PC's chat uses, and whether \"Start the local model\" would really do anything (backend/model-lanes.patch, jarvis_model_lanes.py; the owner's decision of 2026-10-13; docs/JARVIS-API.md section 137.1). A read: it starts nothing, and it asks that lane one question on the PC. It carries the state (up / starting / down), this PC's OWN Windows task name (looked up by the half a rename does not touch - empty when this PC has no such task, and then no button is offered), how long a start has been going and how long is left, whether a press would do anything at all (`can_start`), and what JARVIS did about a dead lane by itself (`auto`, `auto_attempts`, `auto_limit`, `auto_capped`, and the one sentence `auto_note` - the owner's decision of 2026-10-14: \"Also restart the lane automatically when it dies\"). Desktop: the Atlas bar's standing model notice (src/main.js, src/lane-start.js, src/lane-auto.js, commands.rs read_model_lane) and the widget's compact model row (src/widget.js). Phone: Home's status line (ui/screens/HomeScreen.kt StatusLine, net/ModelLane.kt, JarvisRuntime.refreshModelLane). Read on the same beat as `/api/status` in all three, whether or not the standing line is drawn - `auto_note` is news about a lane that has come BACK, which is exactly when that line has cleared."),
    "/api/model-lanes/start": ("ported", "The ONE action on that line: start the model lane that is down (backend/model-lanes.patch, jarvis_model_lanes.py; the owner's decision of 2026-10-13; docs/JARVIS-API.md section 137.2). It runs the PC's OWN scheduled task - found with `schtasks` on that PC and matched by the stable half of its name, so a lane on another port or a task renamed to a different card is still started correctly - and then watches the lane's own `/api/tags` every few seconds for up to 90 s. A 202 is NOT success: it means \"starting\", and only the lane really answering turns it into `up`. A start that does not come up settles as `down` with a plain sentence and LEAVES THE WARNING STANDING - a button that reports success and changes nothing is the failure this feature was written to avoid. Nothing is started twice: not while the lane answers, not while this module is still watching a start, and not while the PC's own Task Scheduler says that task is already running (202, \"already running\", and the lane is watched instead). An empty body is the whole contract, so no tap can name another lane and nothing can start both. Both apps: the desktop's bar and widget (commands.rs start_model_lane, src/lane-start.js) and the phone's Home (JarvisRuntime.startModelLane, net/ModelLane.kt), which sends the same empty body and watches the same route."),
    "/api/model-lanes/auto": ("ported", "The owner's own SWITCH for whether the PC restarts a dead model lane by itself (backend/model-lanes.patch, jarvis_model_lanes.py; the owner's decision of 2026-10-14: \"Also restart the lane automatically when it dies\"; docs/JARVIS-API.md section 137.3). It takes one option, `{\"on\": true|false}`, and nothing else: one fact about this PC's one lane, so no client can aim it at another lane or at both. Both directions are immediate and NEITHER RAISES A CARD: OFF only narrows what Atlas does, and ON is the same action the Start button beside it takes in the same second, so a card here would be stricter than the button. It exists because a dead process carries no intent - `schtasks` reports the same \"Ready\" whether the lane crashed or was closed on purpose - so this is the only way the owner can say which it was. A 500 (the PC could not write its setting file) is an answer with the PC's own sentence in it, and the switch is left exactly as it was. Both apps: the desktop's bar and widget (commands.rs set_model_lane_auto, src/lane-auto.js) and the phone's Home (JarvisRuntime.setLaneAuto, net/ModelLane.kt), which send the same one-key body."),
    # The setup questionnaire (the owner's ask of 2026-10-20; backend/jarvis_setup.py,
    # setup.patch; docs/JARVIS-API.md section 147). A GUIDE, not a second settings
    # system: GET reads the twenty-five questions in their seven sections and the
    # PC's current values, the answered count and where its own card is; the plan
    # is READ-ONLY (writes nothing, raises no card); apply changes settings
    # through the EXISTING setters, one at a time, each loosening change raising
    # its OWN existing card; and progress just records where the card is. Both
    # apps read the same questions and may ask for the read-only plan; applying
    # and recording progress are the desktop's steps alone, and it says why it is
    # one-sided in ARCHITECTURE.md section 8.
    "/api/setup": ("ported", "The setup questionnaire's reading (the owner's ask of 2026-10-20: \"a setup questionnaire when someone first starts atlas (or can be filled out again)\"; backend/jarvis_setup.py, setup.patch; docs/JARVIS-API.md section 147): the twenty-five questions in their seven sections and their options in the PC's own words, the current value of every setting they cover, the last accepted answers and when, the last outcomes, how long one approval card may wait, and the PC's own progress - the answered count, the question-set version, the version last finished, and which question its card is on. A read, not held on a stale link. The desktop draws it as Settings -> Personalize Atlas (src-tauri/src/setup_questionnaire.rs, setup-questionnaire.js, setup-settings.js); the phone draws the same questions READ-ONLY on Settings -> Personalize Atlas, split by the PC's own sections, with ONE progress line and no way to move that card (net/SetupQuestionnaire.kt, ui/screens/SetupQuestionnairePlate.kt)."),
    "/api/welcome": ("ported", "The welcome setup's reading: where the flow is, the next questions with every option's words, the scan, the plan, the presets as jobs, downloads, tests and the last check. A read. Desktop: Settings, Welcome setup (src-tauri/src/welcome_setup.rs, src/welcome-bridge.js, src/welcome-settings.js). Phone: Settings, the same card under Personalize Atlas (net/WelcomeSetup.kt, ui/screens/WelcomeSetupPlate.kt). backend/jarvis_welcome.py; docs/JARVIS-API.md section 275; the owner's five picks of 2026-12-26."),
    "/api/welcome/scan": ("ported", "The answer to 'May Atlas look at this PC's hardware?': with allow true the PC reads every graphics card (any maker), memory, processor and free disk; nothing is read without it. Desktop: Settings, Welcome setup (src-tauri/src/welcome_setup.rs, src/welcome-bridge.js, src/welcome-settings.js). Phone: Settings, the same card under Personalize Atlas (net/WelcomeSetup.kt, ui/screens/WelcomeSetupPlate.kt). backend/jarvis_welcome.py; docs/JARVIS-API.md section 275; the owner's five picks of 2026-12-26."),
    "/api/welcome/answers": ("ported", "The choices after the scan (uses, speed or quality, keeping the model loaded, downloads, testing). Builds the plan; saves no preset. Held on a stale link. Desktop: Settings, Welcome setup (src-tauri/src/welcome_setup.rs, src/welcome-bridge.js, src/welcome-settings.js). Phone: Settings, the same card under Personalize Atlas (net/WelcomeSetup.kt, ui/screens/WelcomeSetupPlate.kt). backend/jarvis_welcome.py; docs/JARVIS-API.md section 275; the owner's five picks of 2026-12-26."),
    "/api/welcome/accept": ("ported", "Saves the plan's jobs as presets in job-presets.json, on the owner's confirm. Held on a stale link. Desktop: Settings, Welcome setup (src-tauri/src/welcome_setup.rs, src/welcome-bridge.js, src/welcome-settings.js). Phone: Settings, the same card under Personalize Atlas (net/WelcomeSetup.kt, ui/screens/WelcomeSetupPlate.kt). backend/jarvis_welcome.py; docs/JARVIS-API.md section 275; the owner's five picks of 2026-12-26."),
    "/api/welcome/download": ("ported", "Downloads the plan's models one at a time; each asks on the existing download_model card. Confirmed, held on a stale link. Desktop: Settings, Welcome setup (src-tauri/src/welcome_setup.rs, src/welcome-bridge.js, src/welcome-settings.js). Phone: Settings, the same card under Personalize Atlas (net/WelcomeSetup.kt, ui/screens/WelcomeSetupPlate.kt). backend/jarvis_welcome.py; docs/JARVIS-API.md section 275; the owner's five picks of 2026-12-26."),
    "/api/welcome/test": ("ported", "Tests each model with only its jobs' tests (Coding: the real coding pack); each run asks on the existing model_test_run card. Confirmed, held on a stale link. Desktop: Settings, Welcome setup (src-tauri/src/welcome_setup.rs, src/welcome-bridge.js, src/welcome-settings.js). Phone: Settings, the same card under Personalize Atlas (net/WelcomeSetup.kt, ui/screens/WelcomeSetupPlate.kt). backend/jarvis_welcome.py; docs/JARVIS-API.md section 275; the owner's five picks of 2026-12-26."),
    "/api/welcome/check": ("ported", "The measured speed, spill and scores per job preset, and the offer of a lookup with its exact words. A read. Desktop: Settings, Welcome setup (src-tauri/src/welcome_setup.rs, src/welcome-bridge.js, src/welcome-settings.js). Phone: Settings, the same card under Personalize Atlas (net/WelcomeSetup.kt, ui/screens/WelcomeSetupPlate.kt). backend/jarvis_welcome.py; docs/JARVIS-API.md section 275; the owner's five picks of 2026-12-26."),
    "/api/welcome/lookup": ("ported", "One web search per model for what others measured, after the existing search_the_web card showing the words (model and card names only). Confirmed. Desktop: Settings, Welcome setup (src-tauri/src/welcome_setup.rs, src/welcome-bridge.js, src/welcome-settings.js). Phone: Settings, the same card under Personalize Atlas (net/WelcomeSetup.kt, ui/screens/WelcomeSetupPlate.kt). backend/jarvis_welcome.py; docs/JARVIS-API.md section 275; the owner's five picks of 2026-12-26."),
    "/api/welcome/diagnose": ("ported", "What the numbers point to, with fixes; reads only. Desktop: Settings, Welcome setup (src-tauri/src/welcome_setup.rs, src/welcome-bridge.js, src/welcome-settings.js). Phone: Settings, the same card under Personalize Atlas (net/WelcomeSetup.kt, ui/screens/WelcomeSetupPlate.kt). backend/jarvis_welcome.py; docs/JARVIS-API.md section 275; the owner's five picks of 2026-12-26."),
    "/api/welcome/fix": ("ported", "One fix to one job preset (a shorter window or a smaller model), on the owner's confirm. Desktop: Settings, Welcome setup (src-tauri/src/welcome_setup.rs, src/welcome-bridge.js, src/welcome-settings.js). Phone: Settings, the same card under Personalize Atlas (net/WelcomeSetup.kt, ui/screens/WelcomeSetupPlate.kt). backend/jarvis_welcome.py; docs/JARVIS-API.md section 275; the owner's five picks of 2026-12-26."),
    "/api/welcome/apply-job": ("ported", "The owner's own click on a job preset: the same uncarded switch a preset click uses; a missing model is offered for download. Desktop: Settings, Welcome setup (src-tauri/src/welcome_setup.rs, src/welcome-bridge.js, src/welcome-settings.js). Phone: Settings, the same card under Personalize Atlas (net/WelcomeSetup.kt, ui/screens/WelcomeSetupPlate.kt). backend/jarvis_welcome.py; docs/JARVIS-API.md section 275; the owner's five picks of 2026-12-26."),
    "/api/welcome/settings": ("ported", "The welcome choices later: downloads, disk limit, testing, lookups, keeping the model loaded. Also by chat. Desktop: Settings, Welcome setup (src-tauri/src/welcome_setup.rs, src/welcome-bridge.js, src/welcome-settings.js). Phone: Settings, the same card under Personalize Atlas (net/WelcomeSetup.kt, ui/screens/WelcomeSetupPlate.kt). backend/jarvis_welcome.py; docs/JARVIS-API.md section 275; the owner's five picks of 2026-12-26."),
    "/api/welcome/restart": ("ported", "Starts the welcome setup again; the saved presets stay until a new plan is accepted. Desktop: Settings, Welcome setup (src-tauri/src/welcome_setup.rs, src/welcome-bridge.js, src/welcome-settings.js). Phone: Settings, the same card under Personalize Atlas (net/WelcomeSetup.kt, ui/screens/WelcomeSetupPlate.kt). backend/jarvis_welcome.py; docs/JARVIS-API.md section 275; the owner's five picks of 2026-12-26."),
    "/api/welcome/dismiss": ("ported", "'Not now' on the scan question. Desktop: Settings, Welcome setup (src-tauri/src/welcome_setup.rs, src/welcome-bridge.js, src/welcome-settings.js). Phone: Settings, the same card under Personalize Atlas (net/WelcomeSetup.kt, ui/screens/WelcomeSetupPlate.kt). backend/jarvis_welcome.py; docs/JARVIS-API.md section 275; the owner's five picks of 2026-12-26."),
    "/api/match": ("ported", "The phone and PC version check. Phone: sends what it can call after each connection (POST) and shows a notice on Home; Approve is paused on a card with parts it cannot show (net/VersionMatch.kt). Desktop: reads the sentence every five minutes and shows it as a Windows notification and a chat line (src-tauri/src/backend_self.rs). backend/jarvis_match.py; docs/JARVIS-API.md section 286; the owner's pick of 2026-12-27."),
    "/api/setup/plan": ("ported", "The setup questionnaire's READ-ONLY plan (backend/jarvis_setup.py; docs/JARVIS-API.md section 147): POST the chosen answers and the PC answers what WOULD change, in its own sentences, with one `effect` per change - instant, one of its own approval cards, or blocked on this PC - plus what would not change and why, and the preset RECOMMENDATION (which changes no model). It writes nothing, raises no card, and never carries `confirm`. Both apps ask it: the desktop's Settings card whenever the answers change (setup-settings.js, setup-questionnaire.js), the phone's read-only card on one button (SetupQuestionnaire.kt)."),
    "/api/setup/apply": ("deliberate", "The setup questionnaire's one write (backend/jarvis_setup.py; docs/JARVIS-API.md section 147), and it is the DESKTOP's alone on purpose. With `confirm: true` it calls the EXISTING setters in a fixed safest-first order, ONE at a time, and every loosening change (an asks-first rule, offering a reading tool) raises its OWN existing approval card and waits for it - up to its card patience per card - so an apply can take minutes and needs a person at the PC. Several of those changes are PC-only by the existing rules (jarvis_asks_first refuses a loosening request from another device), so a phone button would either fail halfway or sit behind cards it cannot answer. The phone is read-only: it reads the same questions and may ask for the read-only /api/setup/plan, and says plainly that the changes are made on the PC. Nothing here approves a card, invents a gate action, clears a latch or switches a model. ARCHITECTURE.md section 8."),
    # Wave B (2026-11-03): where the owner is in the card. DELIBERATE, not
    # ported: recording progress is the desktop card's own state. The phone
    # READS it (the same /api/setup fields) and shows it; it does not move it,
    # and ARCHITECTURE.md section 8 says so. The route's own 403 from another
    # device is the enforcement, not the comment.
    "/api/setup/progress": ("deliberate", "Where the owner is in the \"Personalize Atlas\" quiz, and the two ways of saying \"not for me\" (backend/jarvis_setup.py; docs/JARVIS-API.md section 147; Wave B, 2026-11-03 - Gemini's rulings Q4 and Q6). DESKTOP-ONLY BY DESIGN, cardless and gateless on the PC: it records the owner's own Option ids and timestamps in setup.json (`{section, question, draft_answers}`, `{dismiss: true}`, or `{keep_current: true}`) and never calls a setter, raises no card and cannot apply anything. The desktop card writes it as the owner steps, and the HUD banner's \"Not now\" reaches it through the shell's `hud_setup_dismiss` (the HUD holds no token). The phone does not record progress: it reads the position and the answered count from GET /api/setup and prints them on its own READ-ONLY card (net/SetupQuestionnaire.kt progressWords, ui/screens/SetupQuestionnairePlate.kt); it has no route constant, no progress body and no button for this, and its own test fails if either appears (SetupQuestionnaireTest). It is desktop-only by jarvis_owner_check.from_this_pc, which refuses it from another device with 403: the refusal is the enforcement rather than this comment. ARCHITECTURE.md section 8."),
    # ---- Atlas's own calendar (2026-10-29; JARVIS-API section 164) --------
    # `ported`: BOTH halves of this feature landed on 2026-10-29/30. The backend
    # owns the store and the four routes (backend/jarvis_local_calendar.py,
    # JARVIS-API section 164); the PHONE calls all four (net/Calendar.kt,
    # ui/screens/CalendarPlate.kt, CalendarSettingsPlate.kt,
    # widget/CalendarWidget.kt) AND the DESKTOP calls all four - the HUD's
    # Calendar card and its month/week/day sheet read /api/calendar through
    # hud_proxy.rs's ONE allowed calendar read (redacted under App lock by
    # lock/rules.rs + brain/calendar.rs::redact_read), hud_calendar.rs writes
    # add and act, and Settings -> Calendar switches it. Both apps therefore
    # share the one composing read, exactly as Part 3 of the design brief
    # recommends. Cardless by the owner's ruling (one row on this PC, no bulk
    # form), and no route here opens a socket, a folder or a model call.
    "/api/calendar": ("ported", "Atlas's own calendar: the events kept on the PC in calendar.db beside schedule.db - not the phone's calendar provider (so the app asks for no calendar permission at all) and not a Google account (backend/jarvis_local_calendar.py, JARVIS-API section 164). The one composing read a screen makes: `?days=N` (1-90) answers the local events, the window it covered, whether the feature is on, and a `sources` block naming Google and iCal honestly; `?id=` answers ONE stored event. Desktop: the HUD's Calendar rail card and its month/week/day sheet (src/jarvis_hud.html, hud_proxy.rs's one allowed calendar read; redacted under App lock by lock/rules.rs + brain/calendar.rs::redact_read). Phone: the Calendar screen's month grid and day list (net/Calendar.kt, ui/screens/CalendarPlate.kt), the Brain row beside Coming up, and the home-screen calendar widget (widget/CalendarWidget.kt)."),
    "/api/calendar/add": ("ported", "One new calendar event, in the owner's own words: title, date, time (or all_day), an optional last day and end time, place, notes, remind_minutes and recurrence. NO approval card, and that is the owner's decision D1 of the 2026-10-29 design brief: it writes one row on the PC he is sitting at and changes nothing outside it, the same reasoning the cardless list already gives for one job on the schedule - with the same guards (there is no bulk form, and every write is ids-only in the audit line). Rule 4 still applies: both apps hold it on a stale link. Desktop: the HUD's one Add form, through hud_calendar_add (no page POST). Phone: the Add sheet on the Calendar screen (JarvisRuntime.calendarAdd)."),
    "/api/calendar/act": ("ported", "ONE calendar event: delete, or update with the same fields /add takes (`do` is `delete` or `update`; any bulk verb is refused). No card for either - a delete only makes things quieter, and an update is the same one-row write as an add (decision D1) - and no bulk form: there is deliberately no delete-all and no clear-range, the same rule /api/schedule/act has. Both apps ask \"are you sure?\" before a delete because it cannot be undone, and both hold it on a stale link. Desktop: hud_calendar_act from the HUD's Edit and Delete. Phone: JarvisRuntime.calendarUpdate / calendarDelete on its own plate."),
    "/api/calendar/settings": ("ported", "The PC's own ON/OFF switch for the whole calendar: `{\"on\": bool}`, stored in calendar-settings.json beside the other little settings files - **no file means ON**, which is what \"on by default\" means, and a damaged file reads as off with a reason rather than silently on. No card either way: it is a preference the owner can change back in one press, the same shape as the Anti-Slop filter and the briefing's senders switch. OFF hides the calendar on both apps and stops the widget updating; it NEVER deletes anything. NOT a HUD write on purpose (the HUD reads the PC's `on` flag and says the feature is off in words; capabilities/hud.json records why the switch is not that window's). Desktop: Settings -> Calendar, the same row pattern as every other setting. Phone: its Settings row (CalendarSettingsPlate.kt) and the off state's own \"Turn it on\" (JarvisRuntime.calendarSettings)."),
    # "Protected from Atlas" (2026-10-31; JARVIS-API section 170; backend
    # jarvis_protection.py and the drop-in plugins/ready/protected-items/). One
    # store on the PC, the same two modes and the same refusals on both apps.
    # The three routes below are the list itself, the one-card removal every
    # app has, and the PC-only immediate add; the chat door
    # (/api/protection/propose) is in BACKEND_ONLY - the model tool calls it.
    "/api/protection": ("ported", "The list of folders, files and programs Atlas may not touch, and the two modes (JARVIS-API section 170; backend/jarvis_protection.py, plugins/ready/protected-items/). The same store, the same entries, the same two modes in both apps - the owner asked on 2026-10-31 for a list he can add to by hand or by asking Atlas, and it is the one thing every door in the backend asks before it reads or acts. Desktop: Settings, Protected from Atlas (src/protected-settings.js over the get_protection command in src-tauri/src/protected.rs). Phone: its own Settings plate (net/Protected.kt, ui/screens/ProtectedPlate.kt, JarvisRuntime.protection) showing the list and each entry's mode; the pickers that add an entry are the PC's alone, for the reason /api/protection/add gives."),
    "/api/protection/remove": ("ported", "Removing ONE entry from the Protected from Atlas list (JARVIS-API section 170): removing LOOSENS what Atlas may reach, so it always asks - exactly ONE unprotect_item card on the PC, whichever app pressed Remove - and the entry leaves the store only on the card's own yes. Both apps have the button: the desktop's Settings Remove row (remove_protection) and the phone's list row (JarvisRuntime.protectionRemove), both held on a stale link like every write. The phone deliberately has no /api/protection/add below: an add from the phone goes through chat and its own protect_item card instead."),
    "/api/protection/add": ("deliberate", "Adding ONE folder, file or program to the Protected from Atlas list, at once, with NO card (JARVIS-API section 170): it is the owner's own act in front of the PC, it only TIGHTENS what Atlas may reach, so it needs no second permission - and it is deliberately the desktop's alone (ARCHITECTURE section 8). The pickers are Windows' own folder/file/program dialogs on this machine (protection_pick/protection_programs), which the phone has no file browser to drive; on the phone the same wish is spoken in chat, which goes through /api/protection/propose and its ONE protect_item card, so the phone is not missing the ability - only the immediate Settings door."),
    # ---- The skills menu (2026-11-02; JARVIS-API section 178) --------------
    # The owner's Hermes-skills scope B. `deliberate` for all five: the PC's
    # Settings has the screen, and the PC's own scanner and card are what make
    # an install safe. The phone keeps exactly what it had - the list
    # (GET /api/skills) and Remove with its "are you sure?" (POST
    # /api/skills/decide) - and gets no install, turn-on or edit screen in this
    # slice. That is the standing rule against deep config editing on the
    # phone, and it is also the only place the scanner and the approval card
    # can run: a skill is instructions the model will follow. The same route
    # also deletes ONE skill that is already TURNED OFF (2026-11-05), and that
    # stays PC-only for the same reason: the folder is parked on this PC.
    "/api/skills/menu": ("ported", "Phone (2026-12-11): read for the TURNED-OFF list only (net/Skills.kt readOff; Brain, Skills, SkillsPlate.kt) - installed skills still come from GET /api/skills; install, import and edit stay PC-only. The skills menu's read (JARVIS-API section 178; backend/jarvis_skill_menu.py, the drop-in folder plugins/ready/skill-menu/): every installed skill with the verdict it was installed with, every skill turned off, and how many files each ships in scripts/ - never a skill's body. Desktop: Settings -> Skills (src/skills-menu-settings.js over the skills_menu command in src-tauri/src/skills_menu.rs). Phone: none in this slice - it keeps reading the plain list it always read (GET /api/skills, net/Skills.kt), which is the same index this route adds to. A phone screen for the rest would go on BOTH apps; ARCHITECTURE section 8 records the one-sided slice and why."),
    "/api/skills/install": ("deliberate", "Installing a skill from a folder or a .zip on the PC, or from the Hermes scan (JARVIS-API section 178): the existing jarvis_skills.install() runs the scanner first, quarantines a skill it REFUSES without ever raising a card, and otherwise raises exactly ONE modify_own_code card. The desktop alone calls it (skills_menu.rs; the pickers are Windows' own dialogs). The phone deliberately gets no install door, and the owner said so for this slice: nothing installs before a person answers, and the person is at the PC. A skill refused by the scanner can never be installed from anywhere at all. ARCHITECTURE section 8."),
    "/api/skills/import/scan": ("deliberate", "A READ-ONLY scan of %USERPROFILE%\\.hermes\\skills (JARVIS-API section 178): what is there and what the scanner says about each folder. It copies, moves and installs nothing and raises no card. Desktop: the Skills card's 'Import my Hermes skills' button. Phone: none - the folder is a folder on this PC, and the installs that follow are PC cards. ARCHITECTURE section 8."),
    "/api/skills/state": ("ported", "Phone (2026-12-11): Turn off / Turn on per skill, body {name, on} only - the phone NEVER sends remove (SkillsPlate.kt, net/Skills.kt stateBody; ON waits for the PC's card). Turning ONE installed skill off, and back on, and deleting ONE skill that is already turned off (JARVIS-API section 178): off MOVES the folder to skills-off\\ and takes its row out of the index, so the model is no longer offered it and load() cannot find it - immediate, no card, nothing deleted. On runs the same scanner and the same ONE card as installing it. `remove: true` deletes the parked copy in skills-off\\ that jarvis_skills.uninstall cannot see (it resolves a name only under the skills folder) - ONE named skill, no card because it is already out of the load path, and an INSTALLED name is refused so removal stays the one door it always was. Desktop: the Skills card's Turn off / Turn on, and Remove on a turned-off row. Phone: none in this slice - it gains no door to that parked folder, and the phone's own list still shows what is installed, from the index this route keeps honest. The phone must not remove a turned-off skill: that folder is parked on this PC and no route may let a client delete a folder it cannot see. A phone ON/OFF switch is a small, honest follow-up for BOTH apps, because it is a switch and not a file editor. ARCHITECTURE section 8."),
    "/api/skills/check": ("ported", "\"Is this add-on safe, and will it work here?\" (2026-12-26; jarvis_addon_check.py, JARVIS-API section 178). Both apps: a box for a clawhub: or hermes: name, a plain-words answer, and Add (turned off) behind its own cards. Desktop also checks a folder or .zip with Windows' pickers (skills-menu-settings.js, skills_menu.rs); the phone has no PC files to pick. Phone: SkillsPlate.kt AddonCheckBlock, net/Skills.kt, JarvisRuntime.checkAddon."),
    "/api/skills/edit": ("deliberate", "Replacing ONE skill's SKILL.md (JARVIS-API section 178): the edited text is scanned first (a block finding is refused before any card), then installed through jarvis_skills.install() - the same ONE modify_own_code card - and a skill cannot be renamed by an edit, because the frontmatter name must still match the folder. Desktop alone: it is a text editor over a file on this PC, which is exactly the deep config editing the standing rule keeps off the phone. ARCHITECTURE section 8."),

    # ---- Creator mode: a waiting folder, a scan, ONE card (2026-11-09, Wave 13;
    # JARVIS-API section 209) ----------------------------------------------
    # The owner's ruling made its scope "Plug-ins and skills". Both routes are
    # the PC's: the waiting folder is on this PC, and the answer is a card
    # answered at the PC. The phone keeps reading the plain installed list.
    "/api/creator/incoming": ("deliberate", "Creator mode's read (JARVIS-API section 209; backend/jarvis_creator.py, the drop-in folder plugins/ready/creator-mode/): the ONE waiting folder on this PC, every skill folder (a SKILL.md) or plug-in folder (a plugin.json) in it, and the scanner's own verdict and findings for each - a READ-ONLY scan done when the Settings card is opened, which copies, moves and installs nothing and raises no card. Desktop: Settings -> Skills -> Creator mode (src/skills-menu-settings.js over the skills_menu command in src-tauri/src/skills_menu.rs). Phone: none, and that is the decision - a skill is instructions the model follows and a plug-in is code that runs beside it, so the screen that stages one belongs where the folder is; the phone keeps reading the plain list of what is already installed (GET /api/skills, unchanged). ARCHITECTURE section 8 records the one-sided slice and why."),
    "/api/creator/install": ("deliberate", "Installing ONE staged item from Creator mode's waiting folder (JARVIS-API section 209): the request names one folder, never a path. A skill goes through the pack manager's own install_pack() - its scanner again from scratch, a refused skill never becomes a card, exactly ONE modify_own_code card, and the skill lands TURNED OFF, so installing is not enabling and the ordinary ON control is the only way on. A plug-in is refused before any card in the pack manager's own words: it is code, and this slice has no code-install path. Desktop alone: the folder is on this PC and the answer is a card answered at the PC, the same rule as the rest of the skills menu. The phone gets no install door. ARCHITECTURE section 8."),

    # ---- Atlas's own portrait and conversations (2026-11-03; JARVIS-API
    # section 184) --------------------------------------------------------
    # These three were in BACKEND_ONLY while no app called them. The desktop
    # lane calls all three now (src-tauri/src/backend_self.rs SELF_PATH, and
    # hud_proxy.rs HUD_GET_PATHS), so a backend-only reason that stopped being
    # true is replaced here by the classification the truth asks for.
    "/api/self": ("todo", "What Atlas is made of on this PC (2026-11-03; backend/jarvis_self_portrait.py, plugins/ready/self-portrait): the places it can open (imported from jarvis_settings_registry.SECTIONS and jarvis_menus.MENUS), its settings with live values, what asks first, its abilities, its drop-in plugins, its stores' counts and the installer's recorded identity - fixed registry data and live state only. Desktop: read only, never written - the two-halves handshake reads `backend.version` out of it (src-tauri/src/backend_self.rs SELF_PATH; ARCHITECTURE section 8's Update-button bullet) and the HUD page may read the whole portrait through hud_proxy.rs's fixed allowlist. Phone: none yet - the phone has no self screen, and the full portrait screen is wanted on BOTH apps (JARVIS-API section 184.11), so this is `todo` and not a one-sided decision. A phone screen that lands is when this becomes `ported`."),
    "/api/self/version": ("deliberate", "The cheap identity block alone (2026-11-03; backend/jarvis_self_portrait.py): app_version, started_at, and the identity the installer recorded for the live gate/hud/skills modules plus the resealed commit, read from _jarvis-state.json (JARVIS-API section 184.7). Desktop: the HUD's Update button and its version line (src-tauri/src/hud_proxy.rs HUD_GET_PATHS -> src/jarvis_hud.html), and the shell's own handshake reads the same block out of /api/self (backend_self.rs). Deliberately not ported: a phone cannot patch this PC's backend, and the phone's own update path is the signed `client-latest` APK and Platform checks (ARCHITECTURE section 8)."),
    "/api/conversations": ("deliberate", "The chat-history list, answered by the SAME function GET /api/history is (2026-11-03; backend/jarvis_self_portrait.py aliases jarvis_chat_log.handle_get, so there is one list and one reader - JARVIS-API section 184.1). Desktop: the HUD page and the shell read the inventory through hud_proxy.rs's fixed allowlist, and the HUD's History panel keeps using the richer /api/history reads. Deliberately not ported as a SPELLING, the same shape as /api/presets: the phone already reads and opens the same kept conversations through the canonical /api/history and its own History screen, and the extra chat windows are the desktop's alone on purpose (ARCHITECTURE section 8; JARVIS-API section 184.5). A phone that ever calls this alias makes this checker say so, and the state changes then."),

    # ---- "Send a file to your phone…": the desktop button (2026-11-14) ------
    # The two phone-facing routes (/api/files/send, /api/files/download) are in
    # PHONE_ONLY below. THIS one is the opposite door: the only route in the
    # feature that takes a filesystem path, and only because the owner picked
    # it in the Windows open-file dialog in Rust. It is deliberately kept OFF
    # the phone: the phone fetches by opaque id, and letting it name a path
    # would put a filesystem path on a phone request, which the feature's own
    # contract forbids. The module refuses a request whose X-Jarvis-Surface
    # says phone, and the desktop's command takes no argument at all.
    "/api/files/prepare": ("deliberate", "\"Send a file to your phone…\", the desktop's button (the owner's design of 2026-11-14, SEND-TO-PHONE-2GB-DESIGN-2026-11-14.md sections 6 and 8; backend/jarvis_send_file.py prepare_route, the drop-in folder plugins/ready/send-file/): the PC checks the ONE absolute path the owner just picked in the Windows open-file dialog, refuses a missing file, a folder, a protected path, an empty file or one over CAP_BYTES in words BEFORE any card, registers the candidate and raises the SAME send_file_to_phone card (tier ask) the chat tool raises - nothing is fetchable until that yes, and a denial or timeout releases it. Desktop: folders.rs prepare_file_for_phone (the picker runs in Rust and the command takes no argument, so no page can name a path) and the Settings card's button. Phone: deliberately none - the phone's side is the two PHONE_ONLY routes below, which take an opaque id and numbers and never a path; a phone that named a path here would be the one thing the design forbids, so the route refuses an X-Jarvis-Surface: phone request. ARCHITECTURE section 8."),

    # ---- The phone asking for a desktop update (2026-11-18) -----------------
    # BACKEND FIRST, and that is the whole status: the owner asked for the phone
    # to be able to ask for the same update the PC can do, the backend half is
    # complete here - both routes, the ONE `desktop_update` card, the phone's
    # fingerprint approval and the runner (backend/jarvis_update.py, the drop-in
    # folder plugins/ready/update/). The phone's own plate (net/PhoneUpdate.kt,
    # ui/screens/UpdatePlate.kt, on Platform checks) landed 2026-12-08, so both
    # are `phone-only` now (see PHONE_ONLY below): the desktop does NOT call them,
    # because its Settings -> Updates button runs the same updater in Rust
    # (`update.rs` `update_both`) and needs no route for it.

}
STATUSES = {"ported", "deliberate", "todo", "not-backend", "planned"}

# Every route the PHONE calls that the desktop does not - parity the other way.
#
# "phone-only"    - kept off the desktop on purpose; the reason is the point
# "desktop-todo"  - the desktop should have it too, and nobody has built it
PHONE_ONLY = {
    "/api/voice-stats/phone": ("phone-only", "The phone sends the milliseconds of the Live answer it just played (net/VoiceStats.kt); only the phone can measure them (docs/ARCHITECTURE.md section 8)."),
    "/api/connect-account/challenge": ("phone-only", "The one-use nonce a phone signs before it saves a connect card (2026-12-23). The desktop is the PC and needs no signature. Phone: ui/screens/ConnectAccountDialog.kt (docs/ARCHITECTURE.md section 8)."),
    # NOT an Atlas route (2026-12-19): OpenRouter's own chat address, which
    # the phone's "free cloud when the PC is off" (cloud/PhoneCloud.kt) calls
    # directly with the owner's own OpenRouter key, only while the PC can't be
    # reached and only after the owner's tap. The PC is unreachable at that
    # moment by definition, so there is nothing for it to serve; the desktop
    # is the PC and its own cloud routes go through jarvis_chatbot_api.
    "/api/v1/chat/completions": ("phone-only", "Not an Atlas route: OpenRouter's own chat address, called by the phone's free cloud backup (cloud/PhoneCloud.kt, decisions.d/2026-12-19-phone-free-cloud-backup.md) with the owner's own key, only while the PC can't be reached and only after the owner taps Send once or Yes for this session. The desktop is the PC, so it has no use for it; its cloud help goes through the backend's own presets (jarvis_chatbot_api)."),
    "/api/clip/push": ("phone-only", "The phone's button: sends the phone's clipboard to the PC's holding slot when pressed (docs/JARVIS-API.md section 242). The desktop is the PC and has its own half (POST /api/clip/send), so it never calls this (docs/ARCHITECTURE.md section 8). A per-phone switch (clip_send)."),
    "/api/clip/inbox": ("phone-only", "What the PC is holding for this phone, to show the Copy card (docs/JARVIS-API.md section 242). The desktop is the sender, so it does not read it back (docs/ARCHITECTURE.md section 8). A per-phone switch (clip_receive)."),
    # Battery both ways (2026-12-12; docs/JARVIS-API.md section 241). The phone
    # tells the PC its charge and asks for the PC's. The desktop IS the PC, so
    # it never calls either: it reads the phone's charge off GET /api/devices
    # (a `battery` key on a phone's row), which both apps already call.
    "/api/devices/battery": ("phone-only", "The phone tells the PC how full its battery is (a whole number and charging or not; memory only on the PC). The desktop is the PC, so it reads the result from GET /api/devices instead (docs/ARCHITECTURE.md section 8). One of the per-phone switches, on by default."),
    "/api/pc/battery": ("phone-only", "The phone asks how full the PC's battery is (most desktops answer 'no battery'). The PC's own screen reads its own battery locally, so the desktop has no use for the route (docs/ARCHITECTURE.md section 8). One of the per-phone switches, on by default."),
    "/api/phone/close": ("phone-only", "Closing apps on the phone (jarvis_close_apps.py, JARVIS-API section 297): the switch, the list and the runs. Only the phone knows what is installed, so only it has the screen; asking by chat, Live and schedules work from both apps. Phone: net/CloseApps.kt, ui/screens/CloseAppsPlate.kt. ARCHITECTURE section 8."),
    "/api/update/request": ("phone-only", "Ask for the update from the phone (2026-12-08; backend/jarvis_update.py request()): raises ONE `desktop_update` card at tier ask, the SAME action and card the chat raises, and answers 202. It is approved on the PC with Windows Hello or on the phone with its own fingerprint or PIN; nothing is downloaded or changed before that yes. The body is a fixed empty object: no field can carry a command, a path or a version. Phone: net/PhoneUpdate.kt, ui/screens/UpdatePlate.kt. Desktop: deliberately not called - the chat fast path in jarvis_quick.py and Settings -> Updates reach the same updater. ARCHITECTURE section 8."),
    "/api/notifications/watch": ("phone-only", "The smartwatch notification setting (the owner's decision, 2026-09-25, reconfirmed 2026-09-27, Q17). A smartwatch pairs with a phone, never a Windows PC; the setting still lives on the PC, like every other approval-card switch, but only the phone ever reads or writes it (docs/ARCHITECTURE.md §8)."),
    # "Solve it here" (the owner's decision of 2026-09-28): a captcha or
    # sign-in page handed to the owner's PHONE. On the PC the browser window
    # is right there; the desktop shows the same alert (handoff.js, from
    # /api/chatbot/status) and never pictures or relays anything.
    "/api/chatbot/handoff/start": ("phone-only", "\"Solve it here\" (the owner's decision, 2026-09-28): a captcha or sign-in page handed to the phone. On the PC the window is right there; the desktop shows the same alert from /api/chatbot/status and points at it (docs/ARCHITECTURE.md §8)."),
    "/api/chatbot/handoff/frame": ("phone-only", "One picture of the paused browser window, for the phone's Solve it here screen. The PC shows the real window (docs/ARCHITECTURE.md §8)."),
    "/api/chatbot/handoff/preview": ("phone-only", "One picture of a waiting captcha, for the phone's alert. The PC's own toast sits beside the real window (docs/ARCHITECTURE.md §8)."),
    "/api/chatbot/handoff/input": ("phone-only", "The owner's taps and typing from the phone, to the paused window only. On the PC the owner uses the window itself (docs/ARCHITECTURE.md §8)."),
    "/api/chatbot/handoff/end": ("phone-only", "Ends the phone's hand-off. The desktop never starts one (docs/ARCHITECTURE.md §8)."),
    # The hand-off's own SETTING, added 2026-10-08 (the owner's words: "make
    # this a setting for both options with 1 as the default"): how long the
    # offer stays open - "Stop early" by default, or "Keep offering it" for the
    # full 15 minutes, which is ONE card on the PC with Windows Hello. Both apps
    # have it, so it is PORTED (below), not phone-only: the setting is decided
    # on the PC like every other switch here, and the desktop's Settings page
    # shows the same two choices in the PC's own words. Deliberately NOT under
    # /api/chatbot/handoff/: the desktop must never name one of the hand-off's
    # own picture or input routes (tests/handoff.mjs checks that).
    # Pairing itself is a PHONE-side flow: only a phone scans or types the
    # PC's code and asks for its own device key. The desktop is the PC being
    # paired - its Devices panel calls the PC-side /api/pair/start,
    # /api/pair/session and /api/pair/cancel routes directly
    # (jarvis-desktop/src-tauri/src/brain/devices.rs) - so no desktop window
    # calls this bare prefix. The phone's own two legs are /api/pair/claim and
    # /api/pair/collect below; /api/pair also appears in JarvisApi.kt's apply
    # guard, which refuses to post to any /api/pair/ route.
    "/api/pair": ("phone-only", "Pairing is the phone's side of the handshake (docs/PAIRING-DESIGN.md section 6): it scans or types the PC's code and claims its own device key through /api/pair/claim and /api/pair/collect (below). The desktop is the PC being paired - its Devices panel calls the PC-side /api/pair/start, /api/pair/session and /api/pair/cancel routes directly (jarvis-desktop/src-tauri/src/brain/devices.rs) - and no desktop window calls this bare prefix. ARCHITECTURE section 8."),
    "/api/pair/claim": ("phone-only", "The phone's half of pairing (docs/PAIRING-DESIGN.md 6.2): the phone that scanned the QR code or typed the code asks for its own key, with no key of its own yet; mesh only on the backend, and refused from the PC itself (\"this PC already has its own key\"). ARCHITECTURE section 8."),
    "/api/pair/collect": ("phone-only", "The phone collects its new key, once, after the pair_device card was approved on the PC (docs/PAIRING-DESIGN.md 6.2); mesh only, refused from the PC itself. ARCHITECTURE section 8."),
    # App control's hands are the phone's (the owner's decision of 2026-10-19:
    # "enable accessibility service with control by jarvis as an option in the
    # android app"). Only Android has an AccessibilityService, so only the phone
    # reads a masked snapshot and performs the ONE approved step; the PC is the
    # brain and the gate and raises one change_own_config card per step. The
    # desktop's own control engine is Windows UI Automation (jarvis_ui_control.py),
    # a different engine with nothing to drive a phone with, so the desktop never
    # calls these. ARCHITECTURE section 8.
    "/api/phone-sync": ("phone-only", "What the phone did while the PC could not be reached (notes, timers, alarms, reminders, chats its own model answered), handed back to the PC (backend/jarvis_phone_sync.py, docs/JARVIS-API.md section 285; the owner's pick of 2026-12-27). The desktop is the PC, so it has nothing to hand back. Phone: offline/PhoneSync.kt."),
    "/api/app-control/run": ("phone-only", "The phone's half of app control (backend/app-control.patch, #629; docs/ARCHITECTURE.md section 8): the phone sends the owner's allow-list, ONE atomic step and a masked screen snapshot, and the PC raises ONE change_own_config approval card and returns a run id. Nothing runs until the owner approves. Only Android has the AccessibilityService this reads its own screen with; the desktop controls Windows through its own UIA engine and has no phone to drive, so it never calls this."),
    "/api/app-control/plan": ("phone-only", "The phone's planning round (the owner's decision of 2026-10-20: the run starts on the phone): the owner types what they want in jarvis-client's app control screen, and the phone sends those words plus the masked screen to THIS PC's local model, which proposes ONE atomic step and raises ONE change_own_config card. Phone-only for the same reason as /api/app-control/run and /step: the screen being read and acted on is Android's, and the desktop's own UI Automation engine drives Windows, not a phone. docs/ARCHITECTURE.md section 8."),
    "/api/app-control/step": ("phone-only", "The phone asks for the ONE step the owner approved (with a fresh masked snapshot), reports done/failed, or stops; a changed screen ends the run rather than being retried. Phone-only for the same reason as /api/app-control/run: the hands are Android's AccessibilityService, and the desktop's own UI Automation engine drives Windows, not a phone. docs/ARCHITECTURE.md section 8."),
    "/api/devices/approval-key": ("phone-only", "The phone turns on signed approvals (docs/PAIRING-DESIGN.md 11.2, docs/JARVIS-API.md section 91): it sends its Keystore public key, and ONE register_approval_key card is approved on the PC with Windows Hello. The desktop is the PC - it holds the shared key and approves risky cards with Windows Hello itself - so it has no signing key to register and only READS the result (`approval_key` in the device list). ARCHITECTURE section 8."),
    "/api/approve/challenge": ("phone-only", "The phone asks for a one-use challenge before signing a risky approval with its fingerprint or PIN (docs/PAIRING-DESIGN.md 11.3, docs/JARVIS-API.md section 91). The desktop's own risky approvals are checked by Windows Hello on the PC, not by a signature, so it never calls this. ARCHITECTURE section 8."),
    "/api/phone/texts": ("phone-only", "The phone's answer to a request for its text messages (the owner's decision of 2026-12-26). The texts are on the phone; a Windows desktop has none to send (docs/ARCHITECTURE.md §8)."),
    "/api/texts": ("phone-only", "What the PC keeps about reading texts (skip list, pause, schedule), shown under the phone's own switch. On the PC the same things are asked for and changed in chat (docs/ARCHITECTURE.md §8)."),
    "/api/notifications/phone": ("phone-only", "Reading phone notifications (the owner's decision, CLAUDE.md 2026-09-26; built 2026-09-28; docs/JARVIS-API.md §61). A Windows desktop has no equivalent to \"which app posted a notification\" - NotificationListenerService is Android-only. The setting still lives on the PC, like every other approval-card switch, but only the phone ever reads or acts on it (docs/ARCHITECTURE.md §8)."),
    # The phone's half of Backups (2026-10-13: the owner asked for a "Back up
    # now" button on the phone on 2026-10-10 and was told why there could not
    # be one; this is it built for real). "phone-only", NOT "desktop-todo": the
    # desktop does not need these two. It IS the PC, it already has the folder
    # picker and the one-call "Back up now" (`/api/backup/now`), and it can read
    # the folder's state out of its own `GET /api/backup`. The two routes exist
    # because a phone cannot write to the PC's disk and because a run whose
    # one-time code never reached the owner would push an older, openable
    # backup out of the five kept - see jarvis_backup.PREPARE_ROUTE.
    # (`/api/backup/commit` is NOT here: since 2026-10-24 BOTH apps call it -
    # the phone's finish press is the one-tap write, the desktop's typed-code
    # `finish_phone_backup` is the fallback for a run left waiting; see
    # CLASSIFICATION above.)
    "/api/backup/status": ("phone-only", "What the backup FOLDER holds, for the phone (2026-10-13; docs/JARVIS-API.md §45; jarvis_backup.status_view): the folder's LAST segment, how many backups are kept and how many are there, when the last one was made, and whether the newest file is complete and well formed. Read-only, any paired device, and it carries no recovery code and no full path. The desktop reads the same facts from its own `GET /api/backup` (the folder, `keep`, `last_backup`), so it has no reason to call this. ARCHITECTURE.md section 8."),
    "/api/backup/prepare": ("phone-only", "The phone ASKS the PC for a backup (2026-10-13; docs/JARVIS-API.md §45; jarvis_backup.request_prepare). With no one-code set up it mints this run's one-time recovery code and writes NOTHING AT ALL - the folder is byte-for-byte unchanged - so the code can be put in front of the owner before any file exists. With one code set up (2026-12-29) there is nothing to show, so it writes the backup at once and answers one_code. The desktop is the PC and calls `/api/backup/now` instead, in one step, because it can show the code on the screen that made it. ARCHITECTURE.md section 8."),
    # "Notification styles you describe" (2026-10-30; the owner's ask: "does
    # jarvis android have custom animated notifications? ... i want them
    # customizable and buildable by just chatting to jarvis"; JARVIS-API
    # section 167; backend/jarvis_notification_styles.py, installed by
    # jarvis_brain_reads.install()). PHONE-ONLY because the thing being styled
    # is the phone's notification: the desktop's notifications are Windows
    # toasts drawn from a fixed XML template by Windows itself, so there is no
    # layout to style there. The desktop's chat still makes the same preview
    # (the data the phone draws). ARCHITECTURE.md section 8 records why.
    "/api/notification-styles": ("phone-only", "The saved notification styles, the previews waiting for Add, and which style is live for each kind (JARVIS-API section 167; the owner's ask of 2026-10-30). Phone: net/NotificationStyle.kt, ui/screens/NotificationStylesPlate.kt, and the notifiers via service/StyledNotification.kt. Desktop: nothing to draw them on - Windows draws a toast from its own template - so the desktop only answers the chat preview (docs/ARCHITECTURE.md section 8)."),
    "/api/notification-styles/draft": ("phone-only", "A style PREVIEW from the owner's own typed words: the PC's local model answers JSON on a closed menu and plain code checks it; nothing is applied (JARVIS-API section 167). Same phone-only reason as GET /api/notification-styles: what is being styled is the phone's notification. The chat path reaches the same route's data from both apps."),
    "/api/notification-styles/add": ("phone-only", "Keep ONE preview exactly as shown, so the style becomes live for its kinds (JARVIS-API section 167). Phone: NotificationStylesPlate's Add, held on a stale link. No approval card: a style shows nothing new and grants nothing. Phone-only for the same reason as GET /api/notification-styles."),
    "/api/notification-styles/discard": ("phone-only", "Drop ONE style preview (JARVIS-API section 167). Not held on a stale link - it only drops. Phone-only for the same reason as GET /api/notification-styles."),
    "/api/notification-styles/delete": ("phone-only", "Delete ONE saved style, at once (JARVIS-API section 167). Phone: NotificationStylesPlate's Delete, held on a stale link. Phone-only for the same reason as GET /api/notification-styles."),
    # Send ONE file from the PC to the phone (2026-10-31, the owner's ask of that
    # day; Gemini Q7; backend/jarvis_send_file.py; docs/JARVIS-API.md section
    # 172). PHONE-ONLY on purpose: the file leaves the PC for the phone's own
    # storage, so the desktop has nothing to draw and needs no surface
    # (docs/ARCHITECTURE.md section 8). Desktop caller: NONE by design. Phone:
    # net/SendFile.kt (both routes and the PC's sentences),
    # ui/screens/SendFilePlate.kt (the Settings row's View / Save to Downloads,
    # and the small "File from your PC" block inside Coming up),
    # JarvisRuntime.sendFiles / downloadFile - reads only; nothing on the phone
    # can approve a file or extend its ten minutes.
    "/api/files/send": ("phone-only", "The files the owner already approved for this phone (the owner's ask of 2026-10-31; Gemini Q7; docs/JARVIS-API.md section 172): name, folder, size, MIME type and seconds left, never a path. A file appears only after the PC's own ONE send_file_to_phone card was approved, and only the phone has any use for it - the file's destination is the phone. Phone: net/SendFile.kt and ui/screens/SendFilePlate.kt (the Settings row, and a small block inside Coming up so a waiting file is noticed), JarvisRuntime.sendFiles. Desktop: nothing to draw, by design - the bytes leave the PC for the phone (docs/ARCHITECTURE.md section 8)."),
    "/api/files/download": ("phone-only", "ONE approved file's bytes, base64 in JSON, by opaque id only - never a path, and the answer carries none (the owner's ask of 2026-10-31; Gemini Q7; docs/JARVIS-API.md section 172). Ten minutes and one download; a second fetch is the PC's own 404 sentence. Phone: ui/screens/SendFilePlate.kt's View (FileProvider + ACTION_VIEW) and Save to Downloads (MediaStore.Downloads), JarvisRuntime.downloadFile. Desktop: nothing to draw - the phone is the destination (docs/ARCHITECTURE.md section 8)."),
    "/api/files/ack": ("phone-only", "The phone's receipt that ONE approved file has finished arriving, sent after it has verified the whole file's SHA-256 (Gemini's Q1 ruling of 2026-11-14; docs/JARVIS-API.md section 225). It consumes the transfer id at once instead of waiting out the 60-second grace; it serves no bytes and takes no path. Phone: net/SendFile.kt and JarvisRuntime.downloadFile. Desktop: nothing to confirm - the PC is where the file came from (docs/ARCHITECTURE.md section 8)."),
    # Hands-free's two phone-facing routes (the owner's request of 2026-11-04;
    # docs/JARVIS-API.md section 191; net/Handsfree.kt,
    # service/HandsfreeService.kt, voice/MicOwner.kt). PHONE-ONLY because the
    # phone IS the ears and the SMS hand: it records the answer clip (the phone
    # never transcribes - a client may not, CLAUDE.md), and it sends the text
    # message, because a Windows PC has no phone's microphone or SMS service.
    # The PC keeps the authority: it transcribes, checks the owner's voice print
    # and decides. The THIRD route, /api/handsfree (the state AND its switch), is
    # called by BOTH apps now that the desktop's own half landed, so it is in
    # CLASSIFICATION above as `ported`.
    "/api/handsfree/answer": ("phone-only", "ONE recorded answer to a card, base64 in JSON: {card_id, data_b64, sample_rate} -> {ok, heard, decision, card_state, say} (the owner's request of 2026-11-04; docs/JARVIS-API.md section 191). Phone-only by the project's own rule that a client never does speech-to-text: the phone records a 16 kHz mono WAV inside the PC's own answer window (a minute at most), clip-capped at the PC's 30 seconds, and the PC transcribes it, checks the owner's voice print and decides. Phone: handsfree/HandsfreeClip.kt, handsfree/HandsfreeFlow.kt, service/HandsfreeService.kt, JarvisRuntime.api.answerHandsfree. Desktop: it is the one deciding, so it has nothing to upload (ARCHITECTURE.md section 8)."),
    "/api/phone/result": ("phone-only", "What happened to a `phone_command` this phone carried out: {id, ok, receipt, why}, where `receipt` is Android's own SMS RESULT_* and `why` is the refusal in plain words (the owner's request of 2026-11-04). Phone: service/HandsfreeService.kt posts it for EVERY command, including the ones it refused and the ones of a kind it does not know, so the PC can tell \"not sent\" from \"still working\". A PC has no phone to command, so the desktop never calls it (ARCHITECTURE.md section 8)."),

    # Recording a phone call (the owner's request of 2026-11-04). The audio
    # exists on the PHONE and nowhere else: Android will not give a normal app
    # the call's own stream, so the recording is the phone's microphone with
    # the call on speaker, cut into 64 KiB pieces. The desktop has no caller
    # and no use for one - it draws the NOTE the PC's own half writes, which is
    # the existing notes surface, not these routes. Phone: call/CallRecordStore
    # .kt (the durable queue), service/CallRecordService.kt (the microphone and
    # the upload), net/CallRecordWire.kt (the three bodies),
    # ui/screens/CallRecordPlate.kt (Arm / Stop / Send it now).
    # docs/ARCHITECTURE.md section 8 has the one-sided reasoning.

    # The superseded work setups' ONE write (the parity audit's F6, 2026-11-05):
    # it belongs to the contract the nine focus presets REPLACED on 2026-10-18
    # (docs/JARVIS-API.md section 128's superseded note; section 145 is the
    # replacement). The desktop's work surface is the focus presets, which
    # APPLY through /api/work/apply - the desktop never had the old setups
    # screen and is not getting one. The phone still carries the route in
    # net/WorkSetups.kt (JarvisApi.workPost serves exactly this one write), but
    # the old WorkSetupsSection is no longer drawn: HardwarePlate.kt draws
    # FocusPresetsSection instead (2026-10-19). So this is a compatibility
    # path, not a missing desktop half - docs/ARCHITECTURE.md section 8.
    "/api/work/choose": ("phone-only", "The five work setups' one write, from the contract the nine focus presets replaced (the owner's decision of 2026-10-18; docs/JARVIS-API.md sections 128 and 145). It changes no model and no setting: choosing records a preference in work-setup-choice.json and returns the ONE step that would switch a model - the existing /api/models/switch card. Phone: net/WorkSetups.kt's CHOOSE_PATH through JarvisApi.workPost, held on a stale link; forgetting is not held. Desktop: none, and none is wanted - its work surface is the focus presets, which apply through /api/work/apply (src-tauri/src/focus_presets.rs, focus-presets.js). The phone's own Work setups section is no longer drawn (the Focus presets plate replaced it), so this is the superseded contract's compatibility path, not a missing desktop half. ARCHITECTURE.md section 8."),

    # Sending a document FROM the phone, and bringing a Notion export in from
    # the phone (the owner's ask of 2026-11-05; DESIGN.md C0/C1; the phone's
    # net/Upload.kt and net/NotionImport.kt; docs/ARCHITECTURE.md section 8).
    # The PC's half is jarvis_upload.py and the two no-path Notion routes; the
    # routes are `phone-only` in this tool's sense - the desktop app does not
    # call them, because it needs no upload screen (Windows' own copy or
    # drag-and-drop already puts a file into a folder Atlas looks in) and its
    # Notion import is the Windows picker plus the two path-taking routes.
    # These five routes take NO path: a listed folder's path exactly as
    # GET /api/folders returned it, or an uploaded id plus a vault id, so a
    # phone can use a grant but never create one.
    "/api/upload/begin": ("phone-only", "Start ONE upload from the phone (DESIGN.md C0.1): any file's name, size, type, sha256, purpose and (for a file) the listed folder's path as GET /api/folders returned it. For a file of ANY type the PC raises its ONE receive_uploaded_document card here, before a byte is written; the file is stored as a plain copy that nothing runs, opens, parses, indexes or shows to a model (a photo included, and a .zip is never unpacked). Phone: net/Upload.kt, JarvisRuntime.startSendDocument / startNotionUpload. Desktop: none, and none is wanted - a desktop file is already put in a folder with Windows' own copy (ARCHITECTURE section 8)."),
    "/api/upload/chunk": ("phone-only", "One 1 MiB slice of an upload from the phone, base64, at its index. It writes only into a dot-prefixed staging folder no reader may open; a 409 while the PC's card waits sends the SAME index again, never the next one. Phone: net/Upload.kt. Desktop: none (ARCHITECTURE section 8)."),
    "/api/upload/finish": ("phone-only", "Finish an upload from the phone: the PC measures the bytes that really arrived, runs the byte checks the NAME claims (and none for an unfamiliar type), and only then moves it into '<chosen folder>\\From my phone\\'. For a Notion export it answers the staged plan instead. Phone: net/Upload.kt. Desktop: none (ARCHITECTURE section 8)."),
    "/api/notion/vaults": ("phone-only", "The Obsidian vaults the PC already has and has checked, by name, for the phone's Notion door (DESIGN.md C1.2). The phone picks by name and never types a path. Phone: net/NotionImport.kt, ui/screens/FoldersPlate.kt. Desktop: none - it has the Windows picker and the two path-taking routes, and its own screen on these no-path routes is a named follow-up (ARCHITECTURE section 8)."),
    "/api/notion/phone-import": ("phone-only", "Plan a Notion import from an uploaded .zip id plus a vault id (no digest: the dry run, no card, nothing written into the vault), or do it (the plan's digest: the EXISTING import_notion_export card and run_import, unchanged). The two path-taking routes, /api/notion/preview and /api/notion/import, stay PC-only. Phone: net/NotionImport.kt. Desktop: none yet (ARCHITECTURE section 8)."),
}
PHONE_STATUSES = {"phone-only", "desktop-todo"}

# Every route docs/JARVIS-API.md documents that NO app calls, and that is not
# classified above. This register exists because the checker used to build its
# route sets ONLY from the two apps' source: a route no app called was in
# neither set, could fail no rule, and "No undecided drift." printed over a
# backend-only feature neither app could reach (the 2026-10-28 wiring audit,
# finding 8). A documented route now has to be called, classified, or named
# here WITH A WRITTEN REASON - silence is a failure.
#
# The first eight are the routes the audit named. The rest are the same sweep's
# finding: documented, live on the backend, and called by no app today. Each
# reason says what the docs say about the app surface and what the follow-up
# is, so this is a register of decisions rather than an allow-list of holes.
#
# When an app starts calling one of these, the check FAILS and says to remove
# the entry: a backend-only reason that has stopped being true is a lie.
BACKEND_ONLY = {
    # Ending a session yes early (2026-12-19): no button yet; a session yes ends
    # by itself after 120 minutes and when its kind is set to anything but
    # "offer". The route is for a later "end it now" control and the suites.
    "/api/cloud/session-end": "Ends every cloud session yes for one conversation at once (JARVIS-API 'Cloud help by kind'). No app has the button yet: a session yes already ends by itself after 120 minutes, and at once when its kind is set to anything but Offer. Kept for that later control and backend/test_cloud_kinds.py.",
    # Atlas Live's cloud and speak-up options (2026-12-19, jarvis_live_cloud.py).
    # Backend only on BOTH apps today: chat changes the four settings through the
    # registry; both apps' Settings rows are the next pull request, and these
    # rows go when they land.
    "/api/live/cloud/session-yes": "2026-12-19's \"yes for this Live session\" for a Live cloud send (jarvis_live_cloud.grant_session). The Live turn grants that yes itself when the owner taps the ordinary \"Try the cloud model\" offer, so no app has a button of its own that calls this route.",
    # The older uncarded delete (2026-12-08): the desktop moved to the carded
    # /api/conversations/clear, so no app calls this any more. The route stays
    # for old clients and the backend's own tests (backend/test_chat_log.py).
    "/api/history/delete": "The older UNCARDED delete of ONE conversation (JARVIS-API section 18 and 184.6: one id, no approval card). Both apps now post the carded /api/conversations/clear instead, so no app calls this route; it stays for an older client and for backend/test_chat_log.py.",
    # The Study tab's read (2026-12-02, JARVIS-API section 102.5). Backend only on
    # BOTH apps today: this lane is the backend half; the desktop Study screen and
    # the phone's Study plate are the next two lanes, and this row goes when they land.
    "/api/study": "2026-12-02's Study tab read (JARVIS-API section 102.5; jarvis_study_record.py, answered by jarvis_decks.py's handler): finished quizzes, a total and plain advice on what to quiz again. Neither app has a screen for it yet - the desktop Study screen and the phone's Study plate are the next two pull requests.",
    # Habit check-ins and the owner's own mood log (2026-11-02, JARVIS-API
    # section 180). Backend only on BOTH apps today: this lane is the
    # backend half, and the Habits / Mood section on the Reminders screen is
    # the next lane (the owner's placement decision D3).
    "/api/habits/week": "2026-11-02's life-coach set (JARVIS-API section 180; jarvis_habits.py: the week in review's four deterministic counts, and whether the review job is on). The Habits and Mood cards (2026-12-10) call the habit list, tick, untick, stop and the mood routes, but not this one, so no window calls it yet. If it is wired later it goes on BOTH apps on this same store (ARCHITECTURE section 8, 'One-sided on purpose'); a tick and a mood entry raise no card and neither store is ever learned (backend/test_learning_exclusion.py).",
    "/api/habits/week/start": "2026-11-02's life-coach set (JARVIS-API section 180; jarvis_habits.py: turn the weekly review on (one repeating job, cardless)). The Habits and Mood cards (2026-12-10) call the habit list, tick, untick, stop and the mood routes, but not this one, so no window calls it yet. If it is wired later it goes on BOTH apps on this same store (ARCHITECTURE section 8, 'One-sided on purpose'); a tick and a mood entry raise no card and neither store is ever learned (backend/test_learning_exclusion.py).",
    "/api/habits/week/stop": "2026-11-02's life-coach set (JARVIS-API section 180; jarvis_habits.py: turn the weekly review off in one tap). The Habits and Mood cards (2026-12-10) call the habit list, tick, untick, stop and the mood routes, but not this one, so no window calls it yet. If it is wired later it goes on BOTH apps on this same store (ARCHITECTURE section 8, 'One-sided on purpose'); a tick and a mood entry raise no card and neither store is ever learned (backend/test_learning_exclusion.py).",
    # The 2026-10-28 wiring audit's eight.
    # The undo shelf both apps used to read (jarvis_hud.py, patch-only), retired
    # on 2026-12-13: nothing on the PC filled it (jarvis_undo.record() has no
    # caller). The Undo button under an answer (/api/receipts above) replaced it.
    "/api/undo": "The old undo shelf (jarvis_hud.py, which changes only through backend/*.patch, over jarvis_undo.py, which nothing records into). Both apps' shelf was retired on 2026-12-13 because it was always empty; Undo sits under the answer that made the change now (/api/receipts, /api/receipts/{id}/undo). The PC route stays so an older app still gets an answer.",
    "/api/undo/revert": "The old undo shelf's revert (jarvis_hud.py over jarvis_undo.py). Retired from both apps on 2026-12-13 with the shelf it belonged to; the Undo button under an answer goes through /api/receipts/{id}/undo and its undo_action card instead.",
    "/api/skills/hub/references": "A skill's reference manuals (JARVIS-API section 135.2; the section 135.6 heading at line 22902 says 'Neither app has a screen for it yet'; jarvis_skill_hub.py, plugins/ready/skill-hub/). It lists the manuals' names and sizes, or reads one manual when asked; no app reads a skill's own folder yet. The skill hub is the backend-only half of section 135, and when a screen is built it goes on BOTH apps (ARCHITECTURE section 8).",
    "/api/skills/hub/projects": "A trusted project's own skills (JARVIS-API section 135.2; section 135.6, line 22902): every skill under <project folder>/.jarvis/skills, trusted through jarvis_projects.check_folder() at use time. No app has a skill-hub screen; both apps should get one (ARCHITECTURE section 8).",
    "/api/skills/chain": "The /skill and /bundle chain parse (JARVIS-API section 135.2; section 135.6, line 22902, says no app calls it): it names the skills a message starts with and returns the rest untouched, and it runs nothing. No app calls it - the chat fast path does not use this route - and a screen would go on BOTH apps (ARCHITECTURE section 8).",
    "/api/skills/learn": "The /learn writer (JARVIS-API section 135.2/135.3; section 135.6, line 22902): it saves a four-section skill only through jarvis_skills.write_skill(), behind the existing modify_own_code card, and writes nothing when the scrubber is absent. No app offers /learn yet; ARCHITECTURE section 8 records the backend-only slice and says a screen goes on BOTH apps.",
    "/api/notion/preview": "The Notion export dry run (JARVIS-API section 152; its heading at line 25349 says 'backend only'): it plans an Obsidian vault from a Notion export ON THIS PC and writes nothing into the vault. Both path-taking routes are refused from any device but this PC before the body is read. No app calls THIS route: a desktop screen is the named follow-up, and the phone deliberately gets none - it cannot name a path on the PC. The phone's own Notion door uses the no-path pair /api/notion/vaults and /api/notion/phone-import instead (PHONE_ONLY above; ARCHITECTURE section 8).",
    "/api/notion/import": "The Notion import writer (JARVIS-API section 152; the heading at line 25349 says 'backend only'): it writes the vault after ONE import_notion_export card and records a reversible receipt. Same PC-only path rule and same missing desktop screen as /api/notion/preview; the phone's door is the no-path /api/notion/phone-import, which calls this module's request_import/run_import unchanged (ARCHITECTURE section 8).",
    # The same doc-vs-callers sweep, beyond the audit's eight.
    "/api/skills/hub/lock": "The skill hub's lock and trust read (JARVIS-API section 138.1): the lock file, each skill's effective trust and which skills a tool hides. The skill hub has no app screen (section 135.6, ARCHITECTURE section 8), so nothing reads it yet.",
    "/api/vault/handles": "The blind credential vault's name list (JARVIS-API section 134): every name, its handle and bound host - never a value, a masked prefix or a length. No app has a vault screen, and section 134 says this is backend only on purpose; GET handles is the read an app may have when the screen is built, and then it goes on BOTH apps (ARCHITECTURE section 8).",
    "/api/vault/put": "The blind credential vault's one write (JARVIS-API section 134): store ONE secret behind ONE vault_put card at tier ask, typed on the PC, never sent to an app. Neither app calls it and neither has a vault screen (ARCHITECTURE section 8).",
    "/api/models/uncensored": "The owner's uncensored opt-ins (JARVIS-API section 125; its heading says the backend half is built and shipped and the app controls are not yet): GET reads the two switches and the on-disk choices, POST changes ONE switch behind its own card. No app calls it; the app controls are the follow-up (ARCHITECTURE section 8).",
    "/api/live/stream": "The phone's persistent Live stream (JARVIS-API section 63.7, Slice G): built and switched OFF - it answers 501 with a plain sentence while [live] stream is off, which is the shipped state. No app calls it while the switch is off.",
    "/api/self-improve/diagnose": "The owner's self-improvement diagnosis (JARVIS-API section 139.1/139.3): a PC-only, read-only question over the program's own text files, with the cited lines re-read when reported. Section 139.3 says neither app calls either route and that is deliberate - the owner asked for a diagnostic to query, not a product button.",
    "/api/self-improve/contract": "The model-contract probe (JARVIS-API section 139.2/139.3): one read-only POST to the local Ollama's /api/show, PC-only. Same decision as /api/self-improve/diagnose - no desktop or Android face in this slice.",
    "/api/backup/restore/dismiss": "Clearing the last restore's outcome (JARVIS-API section 45.3/45.5): the explicit action the persisted record needs, and the only thing that clears it. No app draws the dismiss button yet; it is the named follow-up (ARCHITECTURE section 8).",
    "/api/config": "The read-only config view (JARVIS-API section 6's route table): only the desktop Brain's READ_ROUTES allow-list names it, under the section name 'config', and no window asks for that section, so no app reads it. The phone's column is deliberately no.",
    "/api/data-health": "The data-health view (JARVIS-API section 49.2): read-only checks used by backend/selftest.py --preflight. It exists for the preflight's PowerShell output, not for a screen - neither app shows it, as ARCHITECTURE section 8's own row says.",
    "/api/email/drafting": "The email-drafting settings read (JARVIS-API section 40.4/40.5): it connects to no mail server and saves nothing. Neither app has a Settings screen for it yet; section 40.5 says the route is there to build one against.",
    "/api/feedback/counts": "The feedback counts (JARVIS-API section 6's route table): helpful/harmful counts per fact and per answer, read-only. The table's own Desktop and Android columns both say no ('not built'), and no app calls it.",
    "/api/focus/diag": "The focus diagnosis (JARVIS-API section 31.6): booleans and counts for 'it didn't notice' / 'it locked the wrong thing', never what was in front. Neither app shows it; the section says to read it on the PC.",
    "/api/goals/{id}": "Reading ONE goal (JARVIS-API section 59's route table). Both apps read the goal list (/api/goals) and the per-goal subroutes (accept, step, stop); neither reads a single goal by id.",
    # The reminder area's own goal writes (2026-11-02; JARVIS-API section 182;
    # backend/jarvis_goals.py). BACKEND-ONLY TODAY, and each reason says why:
    # the caller is the phone's Reminders screen - its third choice, Goals -
    # in the follow-up PR on top of #1102, and no app calls any of them until
    # that lands. They are cardless, like ticking off a to-do item. When the
    # screen is built these move out of this list and into PHONE_ONLY (the
    # PC's Brain -> Goals plate keeps reading the list and its plan,
    # unchanged, so the progress log's screen is the reminder area's).
    "/api/goals/{id}/progress": "A goal's progress log (JARVIS-API section 182): GET reads the whole log newest first, POST appends ONE line with an optional number and date. Append-only - nothing here edits or deletes a line. Cardless. The phone's Reminders screen is the named caller, in the follow-up PR on top of #1102.",
    "/api/goals/{id}/done": "Marks one goal done (JARVIS-API section 182) and deletes its weekly check-in if it has one. Cardless, immediate; the goal and its progress log are kept. The phone's Reminders screen is the named caller, in the follow-up PR.",
    "/api/goals/{id}/pause": "Pauses one goal (JARVIS-API section 182) and its weekly check-in if it has one. Cardless, immediate. The phone's Reminders screen is the named caller, in the follow-up PR.",
    "/api/goals/{id}/resume": "Opens one goal again after a pause or a done (JARVIS-API section 182). Cardless, immediate. The phone's Reminders screen is the named caller, in the follow-up PR.",
    "/api/goals/{id}/remove": "Takes one goal AND its progress log off the PC (JARVIS-API section 182). The only delete in the feature, and no model tool offers it. The phone's Reminders screen is the named caller, in the follow-up PR - the owner's own tap, never something chat can do.",
    "/api/news": "The news-feed list (JARVIS-API section 46.1). It exists so a settings screen can be added later: there is no add/remove settings screen in either app, because feeds are added and removed through the chat fast path. No app calls the three news routes.",
    "/api/news/add": "Adding a news feed (JARVIS-API section 46.1): ONE change_own_config card. The owner adds one by saying it through jarvis_quick.py's fast path, not from a settings screen; section 46.1 says the route exists so one can be added later.",
    "/api/news/remove": "Removing a news feed (JARVIS-API section 46.1): at once, no card. Same as /api/news/add - the chat fast path performs it, and no app screen calls the route yet.",
    # The wave-1 notes writes (2026-10-31): the fast path is the door today.
    "/api/notes/create": "Creating ONE note (JARVIS-API section 170.7): the note is made behind ONE edit_vault_note card, with an undo receipt recorded before the file exists. The chat fast path ('create a note called X') is the door in this slice; neither app has a button yet, and when the desktop and phone screens are built they go on BOTH apps (ARCHITECTURE section 8).",
    "/api/notes/append": "Adding words to the END of ONE note (JARVIS-API section 170.7): append-only, one edit_vault_note card, a File Guardian copy first, and the sha256 the request started from. No app calls it yet - the chat fast path 'add X to my <note>' is the door - and a screen would go on BOTH apps (ARCHITECTURE section 8).",
    "/api/notes/tag": "Adding or removing ONE tag on ONE note (JARVIS-API section 170.7): surgical front-matter/line edit, one edit_vault_note card, a File Guardian copy first. The chat fast path 'add tag X to my <note>' is the door; neither app has the control yet, and it goes on BOTH apps when built (ARCHITECTURE section 8).",
    "/api/notes/customize": "The wave-3 customization actions (JARVIS-API section 170.9): one exact-match edit per request (format style, a line shape, heading rename, new section, one property, one wikilink, or save-as-template), behind ONE edit_vault_note card with a File Guardian copy and Undo. The chat fast path is the door in this slice; no app has the controls yet, and a screen would go on BOTH apps (ARCHITECTURE section 8).",
    "/api/notes/templates": "The template NAME list (JARVIS-API section 170.9): read-only names from the Templates plugin's folder, never template text, no card. The chat 'list my templates' path reads it; neither app has a template browser yet, and one would go on BOTH apps (ARCHITECTURE section 8).",
    "/api/notes/insert": "A line added under ONE exact heading, or before/after ONE literal anchor (JARVIS-API section 170.8): the wave-2 surgical edit behind ONE edit_vault_note card with a File Guardian copy, an exact before/after preview and Undo. The chat fast path is the door in this slice; neither app has the control yet, and a screen would go on BOTH apps (ARCHITECTURE section 8).",
    "/api/notes/format": "Bold/italic wrapping or unwrapping of ONE exact span (JARVIS-API section 170.8): one edit_vault_note card, guardian copy, Undo, and a refusal inside a fenced code block. The chat path is the door; the desktop/phone controls are not built yet and would go on BOTH apps (ARCHITECTURE section 8).",
    "/api/notes/replace": "Replacing ONE exact literal occurrence with whole-word edges (JARVIS-API section 170.8): one edit_vault_note card, exact before/after preview, guardian copy, Undo; never a regex. The chat path is the door; no app control yet, and one would go on BOTH apps (ARCHITECTURE section 8).",
    "/api/sayable": "The 'Things you can say' text (JARVIS-API section 41.2): fixed text, no setting and no card. Both apps hold a hardcoded copy (sayable.js, Sayable.kt) rather than fetching it live, so this route is backend-only by design.",
    "/api/secret-handoff/create": "The owner-secret hand-off's host fallback (JARVIS-API section 157): it raises a card from the password-masked control that has focus right now. The doc says it is the honest fallback for a host caller and the HUD does not use it; the HUD's pending/fill/cancel routes are classified 'deliberate' above.",
    "/api/skills/suggestions": "The skill-suggestion read (JARVIS-API section 6's route table, skill-suggest.patch): read-only suggestions and their status. The table's own Desktop and Android columns both say no, and an offer is decided only on its approval card, never by this read.",
    "/api/antislop/audit": "The anti-slop auditor's read-only POST (JARVIS-API section 159.3; backend jarvis_antislop.py, answered by its install()): it reports the rule findings for text the caller already has and changes no setting. Both apps read and change the FILTER through GET/POST /api/antislop, and neither has an audit screen, so no app calls this yet; a screen for auditing a page or a file would go on the desktop first, because the phone's anti-slop plate is a settings mirror on purpose (ARCHITECTURE section 8's anti-slop row).",
    "/api/google-tasks/status": "Google Tasks stage 1 (2026-12-09; JARVIS-API section 'Google Tasks'; backend jarvis_google_tasks.py, answered by its install()): backend-first and READ-ONLY, set up from the backend folder (`py -3 jarvis_google_tasks.py connect|enable|list`). No app calls it yet: a Settings card is a Rust command and comes with stage 2, and the phone never holds the Google refresh token, so its half is stage 2's chat tool and phone screen (ARCHITECTURE section 8, 'Google Tasks').",
    "/api/google-tasks/tasks": "Google Tasks stage 1 (2026-12-09; JARVIS-API section 'Google Tasks'; backend jarvis_google_tasks.py, answered by its install()): backend-first and READ-ONLY, set up from the backend folder (`py -3 jarvis_google_tasks.py connect|enable|list`). No app calls it yet: a Settings card is a Rust command and comes with stage 2, and the phone never holds the Google refresh token, so its half is stage 2's chat tool and phone screen (ARCHITECTURE section 8, 'Google Tasks').",
    "/api/google-tasks/start": "Google Tasks stage 1 (2026-12-09; JARVIS-API section 'Google Tasks'; backend jarvis_google_tasks.py, answered by its install()): backend-first and READ-ONLY, set up from the backend folder (`py -3 jarvis_google_tasks.py connect|enable|list`). No app calls it yet: a Settings card is a Rust command and comes with stage 2, and the phone never holds the Google refresh token, so its half is stage 2's chat tool and phone screen (ARCHITECTURE section 8, 'Google Tasks').",
    "/api/google-tasks/cancel": "Google Tasks stage 1 (2026-12-09; JARVIS-API section 'Google Tasks'; backend jarvis_google_tasks.py, answered by its install()): backend-first and READ-ONLY, set up from the backend folder (`py -3 jarvis_google_tasks.py connect|enable|list`). No app calls it yet: a Settings card is a Rust command and comes with stage 2, and the phone never holds the Google refresh token, so its half is stage 2's chat tool and phone screen (ARCHITECTURE section 8, 'Google Tasks').",
    "/api/google-tasks/disconnect": "Google Tasks stage 1 (2026-12-09; JARVIS-API section 'Google Tasks'; backend jarvis_google_tasks.py, answered by its install()): backend-first and READ-ONLY, set up from the backend folder (`py -3 jarvis_google_tasks.py connect|enable|list`). No app calls it yet: a Settings card is a Rust command and comes with stage 2, and the phone never holds the Google refresh token, so its half is stage 2's chat tool and phone screen (ARCHITECTURE section 8, 'Google Tasks').",
    "/api/google-tasks/enable": "Google Tasks stage 1 (2026-12-09; JARVIS-API section 'Google Tasks'; backend jarvis_google_tasks.py, answered by its install()): backend-first and READ-ONLY, set up from the backend folder (`py -3 jarvis_google_tasks.py connect|enable|list`). No app calls it yet: a Settings card is a Rust command and comes with stage 2, and the phone never holds the Google refresh token, so its half is stage 2's chat tool and phone screen (ARCHITECTURE section 8, 'Google Tasks').",
    "/api/google-tasks/client": "Google Tasks stage 1 (2026-12-09; JARVIS-API section 'Google Tasks'; backend jarvis_google_tasks.py, answered by its install()): backend-first and READ-ONLY, set up from the backend folder (`py -3 jarvis_google_tasks.py connect|enable|list`). No app calls it yet: a Settings card is a Rust command and comes with stage 2, and the phone never holds the Google refresh token, so its half is stage 2's chat tool and phone screen (ARCHITECTURE section 8, 'Google Tasks').",
    "/api/google-tasks/add": "Google Tasks stage 2 (2026-12-10; JARVIS-API section 'Google Tasks'; backend jarvis_google_tasks.py): ONE task added or ONE ticked off, each after ONE approval card. Backend-first on purpose: the way in is chat (\"add X to my google tasks\", \"tick off X in my google tasks\", which the PC's fast path answers, so the phone has it by typing or speaking to Atlas), and no app has a task screen yet (ARCHITECTURE section 8, 'Google Tasks').",
    "/api/google-tasks/complete": "Google Tasks stage 2 (2026-12-10; JARVIS-API section 'Google Tasks'; backend jarvis_google_tasks.py): ONE task added or ONE ticked off, each after ONE approval card. Backend-first on purpose: the way in is chat (\"add X to my google tasks\", \"tick off X in my google tasks\", which the PC's fast path answers, so the phone has it by typing or speaking to Atlas), and no app has a task screen yet (ARCHITECTURE section 8, 'Google Tasks').",
    # The app builder's last two steps (2026-10-30; JARVIS-API section 166;
    # backend/jarvis_android_builder.py, routes installed by the drop-in folder
    # plugins/ready/android-builder). All four are PC ONLY by construction, not
    # by a missing screen: the Android SDK, the Gradle wrapper and the phone's
    # cable are on the owner's PC, so neither app could usefully call them from
    # anywhere else. The two CARDS are not PC-only - either device may approve
    # one - so the phone still gets its say on the sofa; it just cannot be the
    # machine that runs the build. ARCHITECTURE section 8 records the
    # one-sided decision; a screen for it, if one is ever built, is the
    # desktop's, and the phone gets none.
    "/api/projects/{id}/app/tasks/{id}/android": "The Android project's status inside one app task (JARVIS-API section 166.5): what the project is, the SDK/JDK/adb it found, the two commands a card would run, and how the last card ended. Read-only. Every POST on this path answers 403 pc_only from the phone (section 168, ARCHITECTURE section 8), and no app draws it yet: the owner reads the same facts on the card itself.",
    "/api/projects/{id}/app/tasks/{id}/android/template": "Writing the FIXED Android project into one task's copy (JARVIS-API section 166.2): the Gradle files, the manifest, one WebView activity and the owner's three web files, with no card because nothing runs and the files land in a task's own copy. PC only (403 pc_only), and no app has a button for it - the model and the owner's chat reach it, and the files are shown by the merge card that already exists (section 92).",
    "/api/projects/{id}/app/tasks/{id}/android/build": "The Gradle build of one app task (JARVIS-API section 166.3): ONE risky card (app_build_android), then exactly `<task copy>/gradlew.bat assembleDebug`. PC only (403 pc_only): the SDK, the wrapper and the build's output are on this machine. The card is drawn by both apps, so the owner may approve it from the phone - only the ROUTE is desktop-side, which is why this is classified here rather than given a phone screen.",
    "/api/projects/{id}/app/tasks/{id}/android/install": "The sideload of the built APK (JARVIS-API section 166.4): ONE risky card (app_install_android), then exactly `adb install -r <the apk inside the task's copy>`. PC only (403 pc_only) because the phone is on THIS PC's cable. The card reaches both apps; the route cannot, and the phone deliberately has no install button for its own phone.",
    "/api/protection/propose": "The chat door to the Protected from Atlas list (JARVIS-API section 170; backend jarvis_protection.py and the model tool protect_from_jarvis): the owner asks in chat to protect a folder, file or program, the route validates the words before it raises anything, then ONE protect_item card waits; the store is written only after that card's own yes and GET ?id= reads how the card ended. No app window calls it - both apps reach it by chatting and the model tool is what calls it inside the backend - so it is backend-only rather than a missing screen. The desktop's own Settings add is /api/protection/add (immediate, no card) and the phone has no add route on purpose (ARCHITECTURE section 8).",
    "/api/phone/apps": "The phone's app allow-list, managed (JARVIS-API section 176; backend/phone-apps.patch, jarvis_phone_apps.py): ONE path with two verbs - GET reads [phone_apps] (read-only) and POST asks for ONE app to be added or removed, raising ONE change_own_config card that names the friendly name and the exact package id; nothing is written until a person approves and there is no bulk path. The feature is reachable from BOTH apps today through the `phone_apps` model tool in chat and Live, which is why these routes are not the only door. The SETTINGS screens are the remaining half of this slice: the desktop section (typed package id, each write through POST) and the phone's READ-ONLY list plus 'ask Atlas to add an app' (GET), because typing a name AND a package is deep config editing and stays off the phone (ARCHITECTURE section 8, docs/DECISIONS.md 2026-11-02). When the desktop section lands this entry is removed and the route becomes `ported`; when the phone's read-only screen lands it is `todo`, never `ported`, on purpose.",
    # GET reads [phone_apps] (read-only) and POST asks for ONE app to be added
    # or removed, raising ONE change_own_config card that names the friendly
    # name and the exact package id; nothing is written until a person approves
    # and there is no bulk path. The feature is reachable from BOTH apps today
    # through the `phone_apps` model tool in chat and Live, which is the reason
    # these two routes are not the only door. The SETTINGS screens are the
    # remaining half of this slice: the desktop section (typed package id, each
    # write through POST) and the phone's READ-ONLY list plus "ask Atlas to add
    # an app" (GET), because typing a name AND a package is deep config editing
    # and stays off the phone (ARCHITECTURE section 8, docs/DECISIONS.md
    # 2026-11-02). When the desktop section lands, this entry is removed and the
    # route becomes `ported`; when the phone's read-only screen lands it is
    # `todo`, never `ported`, on purpose.
    # What Atlas is made of on this PC, and its one-card conversation clear
    # (2026-11-03, the owner's ask that it be aware of every setting and
    # ability). Backend: jarvis_self_portrait.py, plugins/ready/self-portrait.
    # The three routes the desktop calls (/api/self, /api/self/version and
    # /api/conversations) are classified in CLASSIFICATION above. What is left
    # here is the refresh (the `refresh_abilities` chat tool calls it inside
    # the backend) and the one conversation alias (the conversation tools use
    # it inside the backend): no app window calls either yet, and a screen
    # would go on BOTH apps, so it is a missing screen rather than a one-sided
    # decision (ARCHITECTURE section 8). /api/conversations/clear is NOT here
    # any more: the phone's History Delete calls it now, so it is in PHONE_ONLY
    # with its own reason (DEF-047, 2026-11-15).
    "/api/self/refresh": "Re-read Atlas's own abilities and settings now, and answer ONE plain sentence with what moved (2026-11-03, the owner's ask to 'refresh its function and capabilities awareness'; jarvis_self_portrait.py). Read-only: no card, no setting changed, nothing restarted - it clears the portrait's own cache and rebuilds it, and the answer names the counts and the version. The `refresh_abilities` chat tool calls the same function inside the backend, so no app window needs this route yet; a Refresh control would go on BOTH apps (ARCHITECTURE section 8).",
    "/api/conversations/{id}": "One conversation's turns, answered by the SAME function /api/history/conversation is (2026-11-03; jarvis_self_portrait.py alias). No app calls the alias yet; the conversation tools use it inside the backend, and an app screen that opens one chat would go on BOTH apps (ARCHITECTURE section 8).",
    # The storage self-scan's own three routes (jarvis_storage_health.py, a
    # separate 2026-11-03 worker's drop-in). That module exports them and
    # jarvis_self_portrait's installer serves them beside the self routes when
    # it is present; while it is absent nothing is served, so neither app calls
    # one. Its ONE `storage_cleanup` card is that module's own.
    "/api/storage/scan": "storage self-scan module (jarvis_storage_health.py); routes wired defensively by the self-portrait plugin, read by the Free up space plan on both apps (the plan route); the self-scan itself has no screen",
    # The watchers' own accountability log (2026-11-04; JARVIS-API section 186;
    # backend/jarvis_watch_ci.py, plugins/ready/watch-decisions/). ONE read, and
    # it exists to be read BEFORE a watcher is allowed to interrupt, which is
    # the arithmetic the owner does at his desk rather than on his phone. No app
    # has a Work-pane row for it yet; when one does it goes on BOTH apps on this
    # same module (ARCHITECTURE section 8, 'One-sided on purpose', has the row).
    "/api/watch/decisions": "the GitHub watcher's decision log (JARVIS-API section 186; jarvis_watch_ci.py: the observe-mode rows - what the watcher would have said, with a closed reason code and the exact preview line - so the owner can promote `observe` to `active` on evidence instead of on hope). Neither app draws it yet; it is read on the PC while the mode is being decided, and a screen goes on BOTH apps when one is built (ARCHITECTURE section 8). It raises no card, writes nothing and calls nothing.",

    # The read-only repository map (2026-11-05; JARVIS-API section 188;
    # backend/jarvis_repomap.py, shipped whole, answered by the project store's
    # own route table). A map is a table of contents for the LOCAL MODEL - the
    # owner reaches it through chat ("map this project") when my_files is
    # offered - so neither app calls it yet, and BACKEND_ONLY is the exact case
    # rule 7 exists for. It is deliberately NOT `deliberate`: that classification
    # means "the PC calls it and the phone must not", and rule 4 fails a
    # `deliberate` route the desktop does not call. It is not `planned` either -
    # that is for a route a client is actively being built against. When a screen
    # is built it goes on BOTH apps on this same route and store (ARCHITECTURE
    # section 8, "One-sided on purpose", has the row), and this line moves out.
    "/api/projects/{id}/map": "the read-only repository map of one project's folder (JARVIS-API section 188; jarvis_repomap.py): the files, classes, functions and imports inside \"Folders Atlas may look in\", ranked for the question by a documented deterministic formula and packed to at most 2,000 tokens by the project's own 3-characters-a-token count. It writes nothing at all - no index, no cache, no temp file - runs no program, opens no socket and calls no model, and it lists names and signatures only, never a function's body. No app screen is added in this slice: a map is read by the local model, not drawn for a person, and the owner's path is chat (the existing my_files action `map`), which works from BOTH apps already because the chat turn and the tool run on the PC. Nothing here is pc_only: the route is a plain project read with no card of its own (it rides the existing read_files_readonly line) and adds no gate action.",

    # The plan store's read-only bridge sync (2026-11-20, PM3; JARVIS-API
    # section 88.9; jarvis_projects.py's own route table, POST
    # /api/projects/<id>/sync). It reads the linked durable job's own state
    # and the linked pull request's own state through jarvis_github.py (two
    # GETs, no GitHub write) and stores a projection - no card. No app calls
    # it on this tree: the Run Step / Sync button is PM4's screen, on BOTH
    # apps on this same route when it lands (ARCHITECTURE section 8 records
    # that deferral). It is backend-only today, not `planned`: no client is
    # being built against it in this slice, and PM4 owns the screen.
    "/api/projects/{id}/sync": "The plan store's read-only bridge sync (JARVIS-API section 88.9; jarvis_projects.py, PM3 2026-11-20): POST one project id, with an optional link ({work_item, task} or {work_item, pr}), and the linked durable job's own state and the linked pull request's own state are read and projected onto the work item. Every GitHub request it makes is a GET; nothing is changed on GitHub, no step runs, and no work item STATUS is written by the sync (a job's state moves it through the existing status path, a merged PR only raises an offer). No approval card: it is a read-only catch-up of the owner's own PC, the same shape as the project reads around it. Neither app calls it yet - the Run Step/Sync button is the PM4 screen, on BOTH apps on this same route, and ARCHITECTURE section 8 records that.",
    # The self-benchmark's five phase-1 routes (2026-11-04; jarvis_bench.py,
    # bench.patch, JARVIS-API section 185). BACKEND-ONLY TODAY, and each reason
    # says which lane builds the caller: the project's own phase plan puts the
    # desktop Benchmark panel at phase 2, the separate History window at phase 3
    # and the phone's BenchScreen at phase 5, so no window calls any of these on
    # this tree. They are built, tested (backend/test_bench.py, 253 checks) and
    # documented, and the run itself is refused rather than faked when the PC
    # cannot measure. When a screen lands it goes on BOTH apps on this same
    # store (ARCHITECTURE section 8, "the self-benchmark has no screen on either
    # app yet"), and this check FAILS the day one app starts calling a route
    # still listed here - which is the point of listing it.
    #
    # NOT LISTED HERE, because it does not exist: `jarvis_bench.advice()` has NO
    # route on this tree. There is no `/api/bench/advice`, no `benchmark_results`
    # chat tool and no app button; `backend/bench.patch` wires exactly the five
    # routes below, and the only caller of `advice()` is `backend/test_bench.py`.
    # So there is nothing here to classify - an entry would name a route the
    # backend does not serve, which is the kind of statement this file exists to
    # prevent. When phase 4 wires it, `advice()`'s own docstring and this block
    # are what must change together, and the new route gets an entry below.
    "/api/bench": "The self-benchmark's controls read (JARVIS-API section 185; jarvis_bench.py, bench.patch): the defaults, the ladders, each lane with its card and its installed models, the two cards and the driver from nvidia-smi, standby, whether a run is in flight, and the last run. Read-only - it starts and loads nothing. The desktop Benchmark panel is phase 2 and the phone's BenchScreen is phase 5, so no window calls it yet; when one does it goes on BOTH apps (ARCHITECTURE section 8).",
    "/api/bench/run": "Starting ONE benchmark run (JARVIS-API section 185; jarvis_bench.py, bench.patch). NO APPROVAL CARD, by the decision recorded in decisions.d/2026-11-04-self-benchmark-no-approval-card.md (read-only routes that load and evict a model, so the run stays explicit and backend-only; `confirm: {model, lane, may_evict: true}` is mandatory - a POST without it measures nothing). Asynchronous: it spawns and returns, and a screen polls /api/bench/run/{id}. Phase 2 (desktop) and phase 5 (phone) build the button; no window calls it yet, and when one does it goes on BOTH apps (ARCHITECTURE section 8).",
    "/api/bench/run/{id}": "How one benchmark run is going, and its numbers when it is done (`state`, `step`, `of`, `partial`, `result`) - JARVIS-API section 185, jarvis_bench.py. The read a screen polls while a run is going; no app polls it yet (phase 2 desktop, phase 5 phone). When a screen lands it goes on BOTH apps (ARCHITECTURE section 8).",
    "/api/bench/cancel": "Stopping the benchmark run in flight (JARVIS-API section 185; jarvis_bench.py): the repeat already running is NOT killed, because a request cut off mid-answer leaves Ollama's counters unusable, and the run row says PARTIAL. No app calls it yet - the Cancel button is phase 2 on the desktop and phase 5 on the phone - and when one does it goes on BOTH apps (ARCHITECTURE section 8).",
    "/api/bench/history": "The benchmark's OWN history, newest first, from `bench.jsonl` - never `/api/history` and never the chat history (JARVIS-API section 185; jarvis_bench.py). Filters are exact matches on the stored model/lane/preset names. The separate History window is phase 3 on the desktop and phase 5 on the phone, so no window reads it yet; when one does it goes on BOTH apps, and the DELETE beside it arrives with that window because phase 1 has no delete (ARCHITECTURE section 8).",
    # Call recording's READ route (2026-11-04, JARVIS-API section 188;
    # jarvis_call_notes.py). The three POST routes beside it are `phone-only`
    # in the phone lane's own pull request, because the phone holds the
    # microphone; this one is the PC's, and this module refuses any other
    # device through jarvis_owner_check.from_this_pc before it answers.
    # Call recording's DELETE route (added 2026-11-05, the privacy audit's D4;
    # JARVIS-API section 188.1; jarvis_call_notes.py). Post, not DELETE, for
    # the reason section 112 records about the goals store. PC-ONLY, and it
    # refuses any other device through jarvis_owner_check.from_this_pc BEFORE
    # the body is read; ONE delete_call_recording card at tier ask, no bulk
    # form. No app calls it yet: there is no recordings screen on either app,
    # and this route is the PC surface a desktop screen would call - the phone
    # deliberately gets none (the delete happens on the phone for the phone's
    # own unsent copy). ARCHITECTURE section 8 and docs/CALL-RECORDING.md
    # section 7 (the retention policy) say why.
    "/api/call/recording/delete": "Deleting ONE recorded call from this PC (2026-11-05, the 2026-11-05 privacy audit's D4; JARVIS-API section 188.1; jarvis_call_notes.py). It removes that session's whole folder - audio.pcm, audio.wav, transcript.md, receipt.json and any part-*.wav - which is also its row in the list route, behind ONE delete_call_recording approval card at tier ask; deleting audio cannot be undone. PC-ONLY: it refuses any device but this PC through jarvis_owner_check.from_this_pc before the body is read, and the Obsidian note is a separate document that stays. It answers 202 while its card waits, 409 while the recording is still being captured or transcribed, and 404 for an id that is not one of ours. No app calls it yet - there is no recordings screen on either app, and the desktop screen it belongs behind is the named follow-up (ARCHITECTURE section 8); docs/CALL-RECORDING.md section 7 is the retention policy that names it as the only route that deletes.",
    # The product check's ONE route (2026-11-04, the owner's choice "wire the
    # existing product check"). PC-ONLY by design: the browser window and the
    # signed-in profile it reads with are on this PC, so a phone caller gets 403
    # before the body is read - this is the one route that must NOT go on both
    # apps, and the report screen it feeds is the named follow-up lane. The
    # chat tool is the door that works today, on the PC.
    "/api/product/check": "The product check's report endpoint (JARVIS-API section 192; jarvis_product_check.py, installed by plugins/ready/product-check). POST one Amazon product address -> ONE PC-only approval card -> the engine's reasons report. It reads the page in the owner's own signed-in browser window on THIS PC, so it is refused from any other device (403 pc_only) by design, not ported: ARCHITECTURE section 8's one-sided table records why. No app screen calls it yet - the report is delivered in the chat answer today, and the desktop/phone report screen is the named follow-up - so when one lands it is DESKTOP-ONLY and must NOT be treated as a parity miss.",

    # Deleting Obsidian notes (2026-11-23, Wave 24; JARVIS-API's notes/delete
    # section; jarvis_notes_edit.py, installed by the notes plugin). The route
    # is built and documented, and NEITHER app calls it directly, on purpose:
    # the owner's door is chat ("delete my notes X and Y"), which both apps
    # already have because the deterministic lane runs on the PC inside one
    # /api/chat turn. The card it raises is the existing risk-3 shape - Windows
    # Hello on the PC, the asking phone's own fingerprint from the phone - and
    # the batch moves the named notes into the vault's .trash only after that
    # yes. A dedicated delete screen is deliberately NOT built: a second place
    # to approve an irreversible batch is a second place to make the same
    # mistake, and the chat turn already names every note on the card and in
    # the reply. This is BACKEND_ONLY, not `planned` - no client is being built
    # against it - and not `deliberate`, which in this file means "the PC calls
    # it and the phone must not": the phone may approve this one with its own
    # fingerprint (ARCHITECTURE section 8 records the chat-only decision).
    "/api/notes/delete": "Deleting Obsidian notes (JARVIS-API section 170.14; jarvis_notes_edit.py, 2026-11-23): POST 1-20 vault-relative note paths, resolve every one with the module's own resolver (refused, never guessed), raise ONE delete_vault_notes card naming every note, verify every file's sha256 after the yes, then move each into the vault's hidden .trash at the same relative path (' (2)' on a collision, put-back if a later move fails). The route takes PATHS, not names: turning a spoken name into a path is the chat lane's job (jarvis_quick's delete grammar answers inside the same /api/chat turn both apps already have), which is why no app calls this route and no dedicated screen is added - a second approval surface for an irreversible batch is the thing to avoid, not a missing half. The phone may approve the card with its own fingerprint; nothing is PC-only.",
    "/api/notes/copy": "Duplicating ONE Obsidian note (JARVIS-API section 170.15; jarvis_notes_edit.py, 2026-11-25): POST a vault-relative path and an optional new title, get a byte-for-byte copy; card-free ONLY for a direct owner write in the editor (provenance typed/voice + X-Jarvis-Client: hud), which is create's own rule because a brand-new file cannot overwrite or delete anything, and ONE edit_vault_note card naming the source and the new title for every other caller (the chat lane, the phone, the model). No app draws a copy button yet, and one would go on BOTH apps; the chat sentence ('copy my Shopping note') is the door today, so nothing is owed to one side (ARCHITECTURE section 8).",
    "/api/notes/merge": "Folding one to twenty Obsidian notes into ONE survivor (JARVIS-API section 170.15; jarvis_notes_edit.py, 2026-11-25): POST the survivor and the paths to absorb, and the absorbed bodies are appended under an invisible marker while the notes themselves move into the vault's .trash. It is a write AND a delete, so it is asked under delete_vault_notes and its ONE card names the survivor, every note that goes and the line counts; every note is re-verified against the sha256 the card named and a failure past the first move puts them all back. No app calls this route: the chat sentence ('merge my Ideas note into my Shopping note') is the door both apps already have, and a screen would be a second approval surface for the same irreversible act (ARCHITECTURE section 8).",
    "/api/notes/trash": "Emptying the vault's own .trash folder (JARVIS-API section 170.15; jarvis_notes_edit.py, 2026-11-25): POST with `{}` empties it behind ONE empty_vault_trash card that lists every file with its age in days, the count, the size and 'this cannot be undone' - the one note action that really destroys bytes, so it has its own gate action, refuses rather than half-emptying past MAX_DELETE, and answers 'already empty' with no card at all. GET is the read-only list plus the ONE quiet nudge line. No app calls either: the chat sentence ('empty the vault trash') is the door both apps already have. Since 2026-12-13 both apps draw Atlas's own trash (/api/trash, jarvis_trash.py), which LISTS the same vault .trash files and empties or deletes them behind its own trash_delete_for_good card; this older route stays the chat sentence's door (ARCHITECTURE section 8).",
}

_BLOCK = re.compile(r"/\*.*?\*/", re.S)
_HTML = re.compile(r"<!--.*?-->", re.S)
# `//` at the start of a line, or after whitespace - never the `//` inside
# "http://", which has a colon before it.
_LINE = re.compile(r"(^|\s)//.*$", re.M)


def strip_comments(text: str, ext: str) -> str:
    if ext == ".html":
        text = _HTML.sub("", text)
    return _LINE.sub(r"\1", _BLOCK.sub("", text))


def normalise(route: str) -> str:
    """`/api/pending/$encodedId/amend` -> `/api/pending/{id}/amend`."""
    segs = route.rstrip("/").split("/")
    return "/".join("{id}" if _IS_PH.match(seg) else seg for seg in segs)


def routes_in(text):
    return {normalise(m) for m in ROUTE.findall(text)}


# --------------------------------------------------------------------------
#   The documented route universe, from docs/JARVIS-API.md
# --------------------------------------------------------------------------
# The checker's route sets above come from the two apps' source, which is why a
# route no app calls was invisible. The other half of the contract is the doc,
# so the universe is read from it too. Only three shapes count as "documented":
#
#   * a fenced route line:        GET  /api/receipts
#   * a table row whose FIRST     | `GET /api/vault/handles` | ...
#     cell is the route, with a   | `/api/config` | GET | ...
#     method in that cell or the
#     method column beside it
#   * a heading with the method   ### 139.2 `GET /api/self-improve/contract`
#     beside the route
#
# A route mentioned only inside a sentence is NOT documented for this check:
# the doc also names Ollama's `/api/ps`, Home Assistant's `/api/states/<id>` and
# OpenRouter's `/api/v1` in prose, and none of those is an Atlas route. Requiring
# the route to be the subject of a row or heading keeps them out. This is a line
# parser, like the rest of this file, and that limit is stated rather than
# implied.
DOC = os.path.join(ROOT, "docs", "JARVIS-API.md")
_DOC_SKIP_FROM = "## 8. Draft, proposed, or not actually wired"
_DOC_SKIP_TO = "## 9. Rules that constrain this API"
_DOC_ROUTE = re.compile(r"/api/[A-Za-z0-9_{}$<>][A-Za-z0-9_/{}$<>.\-]*")
_DOC_METHOD = re.compile(r"\b(?:GET|POST|PUT|DELETE|PATCH)\b")
_DOC_CODE = re.compile(r"^\s{0,8}(?:GET|POST|PUT|DELETE|PATCH)\s+(/api/\S+)")
_DOC_HEADING = re.compile(r"^#{1,5}\s")
_DOC_PH = re.compile(r"<[^>]+>")


def _doc_route(token):
    """A doc route token -> the checker's normalised spelling.

    The doc writes ids as `<receipt_id>`, where app source writes `{id}` or
    `${id}`; all three become `{id}` so the doc and the callers compare equal.
    A query string is not part of the route, and trailing markdown punctuation
    is not either."""
    token = _DOC_PH.sub("{id}", token.split("?")[0].rstrip(".,;:)`\\"))
    return normalise(token)


def documented_routes():
    """{route: first line number} for every route docs/JARVIS-API.md documents.

    Section 8 of the doc, "Draft, proposed, or not actually wired", is skipped
    on purpose: the doc says nothing in it is confirmed to exist, and its table
    names `/api/approvals` (does not exist), `GET /api/holds` (deliberately not
    invented) and `POST /api/note` (superseded). Those are not the contract, so
    they must not become routes the API is required to classify.
    """
    if not os.path.isfile(DOC):
        print(f"::error::{os.path.relpath(DOC, ROOT)} is not in this checkout; "
              "has it moved?")
        sys.exit(2)
    with open(DOC, encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()
    start = next((i for i, l in enumerate(lines, 1)
                  if l.startswith(_DOC_SKIP_FROM)), None)
    end = next((i for i, l in enumerate(lines, 1)
                if l.startswith(_DOC_SKIP_TO)), None)
    if start is None or end is None or end <= start:
        print("::error::docs/JARVIS-API.md no longer has its section 8 draft "
              "block ending at section 9, so the checker cannot tell a "
              "documented route from a proposal. Update _DOC_SKIP_FROM/_TO in "
              "tools/check_parity.py.")
        sys.exit(2)
    found = {}
    for line_no, line in enumerate(lines, 1):
        if start <= line_no < end:
            continue
        stripped = line.strip()
        m = _DOC_CODE.match(line)
        if m:
            found.setdefault(_doc_route(m.group(1)), line_no)
            continue
        if stripped.startswith("|") and "/api/" in stripped:
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            first = cells[0].strip("`").strip()
            m = _DOC_ROUTE.search(first)
            if not m:
                continue
            has_method = _DOC_METHOD.search(
                first[:m.start()] + " " + first[m.end():])
            if not has_method and len(cells) > 1:
                has_method = _DOC_METHOD.match(cells[1].strip().strip("`"))
            if not has_method:
                continue
            found.setdefault(_doc_route(m.group(0)), line_no)
            continue
        if _DOC_HEADING.match(line) and "/api/" in line:
            for m in _DOC_ROUTE.finditer(line):
                # The method must sit beside the route, in the same heading:
                # "## 135. ... four routes under `/api/skills/hub`" names a
                # PREFIX, not a route, and is not one the API must classify.
                if _DOC_METHOD.search(line[max(0, m.start() - 20):m.start()]):
                    found.setdefault(_doc_route(m.group(0)), line_no)
    return found


_ENTRY = re.compile(r'\(\s*"([A-Za-z0-9_]+)"\s*,\s*"(/api/[^"?]+)')


def allowlist_entries(text: str, const: str):
    """(section, route) pairs from `const NAME: ... = &[ ... ];`."""
    m = re.search(rf"\b{const}\b[^=]*=\s*&\[(.*?)\];", text, re.S)
    if not m:
        return None
    return [(sec, normalise(route)) for sec, route in _ENTRY.findall(m.group(1))]


def scan(dirs, allow=None):
    """{route: {files}} for every call. With `allow` (a dict), allow-list
    files are not scanned for calls; their entries go into allow[file] as
    (section, route) pairs instead."""
    found = {}
    for rel, exts in dirs:
        base = os.path.join(ROOT, rel)
        if not os.path.isdir(base):
            print(f"::error::{rel} is not in this checkout; has it moved?")
            sys.exit(2)
        for dirpath, _, names in os.walk(base):
            if "node_modules" in dirpath:
                continue
            for n in names:
                ext = os.path.splitext(n)[1]
                if ext not in exts:
                    continue
                path = os.path.join(dirpath, n)
                rel_path = os.path.relpath(path, ROOT).replace(os.sep, "/")
                if rel_path in PHONE_TEXT_ONLY:
                    # Prose, not a call: see PHONE_TEXT_ONLY above. Its
                    # generated header is proved in main().
                    continue
                with open(path, encoding="utf-8", errors="replace") as fh:
                    text = strip_comments(fh.read(), ext)
                if allow is not None and rel_path in ALLOWLISTS:
                    const = ALLOWLISTS[rel_path][0]
                    entries = allowlist_entries(text, const)
                    if entries is None:
                        print(f"::error::{rel_path} has no {const} list any more; "
                              "update ALLOWLISTS in tools/check_parity.py.")
                        sys.exit(2)
                    allow[rel_path] = entries
                    continue
                for r in routes_in(text):
                    found.setdefault(r, set()).add(rel_path)
    return found


def sections_asked(command):
    """Every quoted word in a desktop window file that calls `command`."""
    words = set()
    for rel, _ in DESKTOP_DIRS:
        for dirpath, _, names in os.walk(os.path.join(ROOT, rel)):
            if "node_modules" in dirpath:
                continue
            for n in names:
                ext = os.path.splitext(n)[1]
                if ext not in (".js", ".mjs", ".html"):
                    continue
                with open(os.path.join(dirpath, n), encoding="utf-8", errors="replace") as fh:
                    text = strip_comments(fh.read(), ext)
                if command in text:
                    words |= set(re.findall(r"[\"']([A-Za-z0-9_]+)[\"']", text))
    return words


def apply_allowlists(found, allow):
    """Count the allow-list entries a window asks for as calls. Returns the
    (file, section, route) entries no window asks for."""
    unused = []
    for rel, entries in sorted(allow.items()):
        asked = sections_asked(ALLOWLISTS[rel][1])
        for sec, route in entries:
            if sec in asked:
                found.setdefault(route, set()).add(rel)
            else:
                unused.append((rel, sec, route))
    return unused


# X-Jarvis-Route FIELDS the apps read (not HTTP routes: the scan above cannot see
# them). name -> (desktop status, phone status, why). "ported": the app's source must
# mention the field. "planned": built on the backend, not in that app yet; a warning
# says to reclassify it once the app reads it.
ROUTE_FIELDS = {
    "menu_visibility": (
        "ported", "ported",
        "\"Show or hide menus\" by asking Atlas (2026-09-30; JARVIS-API section 109; "
        "backend jarvis_menus.py + jarvis_quick.py; docs/MENU-VISIBILITY-DESIGN.md). "
        "{\"action\", \"target\"}: each app applies it to its OWN per-device list - there is "
        "no HTTP route and no card. Phone: net/MenuVisibility.kt, ChatSession. Desktop: "
        "menu-visibility.js, settings.js, brain.js, main.js."),
}


def _mentions(dirs, word):
    for rel, exts in dirs:
        base = os.path.join(ROOT, rel)
        for dirpath, _, names in os.walk(base):
            if "node_modules" in dirpath:
                continue
            for n in names:
                if os.path.splitext(n)[1] not in exts:
                    continue
                with open(os.path.join(dirpath, n), encoding="utf-8", errors="replace") as fh:
                    if word in strip_comments(fh.read(), os.path.splitext(n)[1]):
                        return True
    return False


# Routes the phone builds from a constant (`"${Youtube.PATH}/${cur.id}"`), so no
# full `/api/...` literal exists for `scan` to find. Each is counted as called by
# the phone ONLY while the named file still contains the named text; delete the
# entry if the call goes.
PHONE_BUILT_ROUTES = {
    "/api/youtube/{id}": ("jarvis-client/app/src/main/java/com/jarvis/client/JarvisRuntime.kt",
                          '"${com.jarvis.client.net.Youtube.PATH}/${cur.id}"'),
    "/api/youtube/{id}/cancel": ("jarvis-client/app/src/main/java/com/jarvis/client/JarvisRuntime.kt",
                                 '"${com.jarvis.client.net.Youtube.PATH}/${cur.id}/cancel"'),
    "/api/quiz-cloud/{id}": ("jarvis-client/app/src/main/java/com/jarvis/client/JarvisRuntime.kt",
                             '"${com.jarvis.client.net.QuizCloud.PATH}/${cur.id}"'),
    "/api/quiz-cloud/{id}/cancel": ("jarvis-client/app/src/main/java/com/jarvis/client/JarvisRuntime.kt",
                                    '"${com.jarvis.client.net.QuizCloud.PATH}/${cur.id}/cancel"'),
}

# A `/api/...` literal proves a route is BUILT, not that the phone ever asks for
# it - and this checker must not count a literal as a caller. The declaration
# below began as the phone's `/api/work/recommend`, built inside
# `JarvisRuntime.offerWorkSetup` with no caller, so its offer panel could never
# be populated. F11 (2026-10-22) removes that dead phone surface; the entry is
# kept for the transition so this checker is correct on BOTH trees (before
# #727 merges the builder is still there; after it merges the builder is gone).
# Treat a declaration whose builder is **absent and whose route no app source
# mentions** as satisfied and drop it silently - that is the removed-surface
# case, not a stale declaration. A later cleanup deletes the entry.
#
# If a future route's ONLY call site is a function nothing calls, declare it
# here with the same four-part reason. Each entry is checked both ways - while
# the function has no caller the entry must stay; once the function IS called
# the entry must GO, so wiring cannot land while the "nothing is wired" note
# lives on. key -> (the text that proves the function still builds the route,
# the file that holds the function, the function, why nothing calls it).
UNREACHABLE = {
    "/api/work/recommend": (
        "WorkSetups.RECOMMEND_PATH",
        "jarvis-client/app/src/main/java/com/jarvis/client/JarvisRuntime.kt",
        "offerWorkSetup",
        "this route is built by JarvisRuntime.offerWorkSetup and NO Kotlin file "
        "under jarvis-client/app/src/main calls it, so the offer HardwarePlate.kt "
        "draws from JarvisRuntime.workOffer is never populated. Nothing offers a "
        "setup inside a chat turn yet"),
}


#: Routes deliberately RETIRED from the product: an app surface was removed
#: whole (or a feature was given up), while the backend route remains. They stay
#: classified `planned` - the PC route is real, the apps simply do not have the
#: feature any more - and they are allowed to have NO call site in either app.
#: In the planned loop below a retired route with no call sites is a warning
#: naming the retirement, NEVER an error: there is nothing left to classify or
#: wire. If either app ever calls a retired route again, that is an ERROR -
#: "remove it from RETIRED and reclassify it" - never a warning: the route is
#: being wired up again, and the retirement is a lie at that point.
#:
#: Keep the UNREACHABLE entry above while the old builder still exists on the
#: pre-removal tree; once that builder is gone (#727 / F11) this table is what
#: keeps the post-removal tree green.
RETIRED = {
    "/api/work/recommend": (
        "F11 (2026-10-22) removed the phone work-offer surface (the dead "
        "JarvisRuntime.offerWorkSetup / WorkSetups.RECOMMEND_PATH path, which "
        "nothing called); the PC route remains, and neither app calls it."),
}

#: Routes the BACKEND built first, whose client is a later slice: no app
#: mentions them yet, ON PURPOSE. This is a third state, different from both
#: tables above - UNREACHABLE is a dead builder that already exists, RETIRED is
#: a surface given up - and it exists because the docstring's own definition of
#: `planned` ("built on the backend and neither app calls it yet") had no way
#: to be recorded when NEITHER app even names the route: every earlier planned
#: route was at least half-wired. A route here must be classified `planned`.
#: The PR that wires the first client REMOVES its line and reclassifies the
#: route; if either app calls a route still listed here, that is an ERROR, so a
#: stale line cannot hide a wired route.
#:
#: EMPTY ON 2026-10-29. It held the four `/api/calendar*` routes while the backend
#: was written first (JARVIS-API section 164). The phone now calls all four
#: (`net/Calendar.kt`), which is exactly the "an app already calls it" ERROR this
#: checker raises, so #980 removed the lines - the rule above says the slice that
#: wires the first client removes its line. They stay `planned`, which this
#: checker reports as a warning in its own true words ("the phone calls it; the
#: desktop does not yet"), and they become `ported` when the HUD card lands. The
#: mechanism stays for the next backend-first route.
# The last backend-first route (the two `/api/files/...` routes the send-a-file
# slice built) got its phone client on 2026-10-31, so its lines were removed and
# the two routes moved to PHONE_ONLY below. The next one was the SECOND yes of
# "Forget a time frame" (2026-11-04), whose line was removed on 2026-11-05 when
# the apps lane wired BOTH apps: it is `ported` now, exactly as the rule above
# says, and the mechanism stays empty for the next backend-first route.
PENDING_CLIENTS = {}


def _nothing_calls_it(route: str) -> str:
    """The one sentence for a route whose declaration still holds: no app calls
    it. Shared by the two warning sites below that used to say either too much
    ("the phone calls it", which was false) or too little (nothing at all).
    """
    return (f"{route} is 'planned' and NEITHER app calls it: the phone builds the "
            f"route in a helper nothing calls ({UNREACHABLE[route][3]}).")


def _call_sites(text, func):
    """(line number, line) for every place `func(` is CALLED, never the place it
    is declared (`fun func(`, `suspend fun func(`, `private fun func(`)."""
    hits = []
    for line_no, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if re.match(rf"^(?:\w+\s+)*fun\s+{re.escape(func)}\s*\(", stripped):
            continue
        if re.search(rf"(?<![\w])(?<!fun\s){re.escape(func)}\s*\(", line):
            hits.append((line_no, stripped))
    return hits


def _holder_of(text, line_no):
    """The function a call on `line_no` is written INSIDE, or None when the call
    is at the top level. Resolved by indentation, because a Kotlin function
    declaration may itself sit inside a class or an object (and so be indented)."""
    best = None
    for i, line in enumerate(text.splitlines(), 1):
        if i > line_no:
            break
        m = re.match(r"(\s*)(?:\w+\s+)*fun\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", line)
        if m:
            best = (m.group(2), len(m.group(1)))
    if best is None:
        return None
    name, body_indent = best
    stripped = text.splitlines()[line_no - 1]
    call_col = len(stripped) - len(stripped.lstrip())
    return name if call_col > body_indent else None


def _kt_texts():
    """(relative path, comment-free source) for every Kotlin file the phone
    scan reads."""
    for dirpath, _, names in os.walk(os.path.join(ROOT, PHONE_DIRS[0][0])):
        for n in sorted(names):
            if os.path.splitext(n)[1] != ".kt":
                continue
            path = os.path.join(dirpath, n)
            with open(path, encoding="utf-8", errors="replace") as fh:
                yield (os.path.relpath(path, ROOT).replace(os.sep, "/"),
                       strip_comments(fh.read(), ".kt"))


def _route_mentioned_anywhere(route):
    """True when any app source still names `route`. Used to tell the F11 case
    (the whole surface was removed, so the declaration is obsolete and can be
    dropped silently) apart from a genuinely stale declaration (the builder
    moved or the route is still referenced somewhere, which must stay loud)."""
    return _mentions(PHONE_DIRS, route) or _mentions(DESKTOP_DIRS, route)


def reachable_calls(problems):
    """The declared routes whose builder function is CALLED from code that is
    itself reached. A declared route that is not in the answer, or that is not
    built where the declaration says, is a failure - named in `problems`.

    A call site is not enough on its own: a function nothing calls may call the
    builder, and that is the same dead end one level down - the shape this
    checker exists to catch. So each call site's OWN function is resolved, one
    level, and the site only counts while that function is called somewhere."""
    out = set()
    texts = list(_kt_texts())
    for route, (needle, rel, func, why) in UNREACHABLE.items():
        try:
            with open(os.path.join(ROOT, rel), encoding="utf-8",
                      errors="replace") as fh:
                builds_it = needle in fh.read()
        except OSError:
            builds_it = False
        calls = []
        for rel_kt, text in texts:
            for line_no, _line in _call_sites(text, func):
                holder = _holder_of(text, line_no)
                if holder and holder != func and _call_sites(text, holder):
                    calls.append(f"{rel_kt}:{line_no} in {holder}()")
        if not builds_it:
            if not _route_mentioned_anywhere(route):
                # F11 (2026-10-22): the dead phone work-offer surface was removed
                # whole, so this declaration describes nothing that exists any
                # more. Drop it silently - it is obsolete, not stale. The
                # declaration is kept in the map only so this checker is correct
                # on BOTH trees while #727 is in flight; a later cleanup deletes
                # it. A route that is still mentioned anywhere stays loud below.
                continue
            problems.append(
                f"{route} is declared unreachable in tools/check_parity.py, but {rel} "
                f"no longer builds it ({needle!r} is gone). Delete the UNREACHABLE "
                "entry, or point it at the file that does.")
        elif calls:
            problems.append(
                f"{route} is declared unreachable in tools/check_parity.py, but "
                f"{func} is now REACHED ({'; '.join(sorted(calls))}) - so it is wired "
                f"up. Delete the UNREACHABLE entry, reclassify {route}, and correct "
                "the docs that say it is not wired yet.")
        else:
            out.add(route)
    return out


def phone_built_routes(problems):
    """(routes the phone's source builds, the declared routes nothing calls).

    The second value is `reachable_calls`' own answer: the routes declared in
    `UNREACHABLE` whose builder is still called by nobody. `main()` needs it to
    say so out loud and to keep them out of the "on the phone" list - a route in
    `phone` only because its literal is somewhere in the phone's source is not a
    route the phone is on.
    """
    found = {}
    nothing_calls_it = reachable_calls(problems)
    for route, (rel, needle) in PHONE_BUILT_ROUTES.items():
        try:
            with open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace") as fh:
                if needle in strip_comments(fh.read(), os.path.splitext(rel)[1]):
                    found[route] = {rel}
        except OSError:
            pass
    for route, (needle, rel, _func, _why) in UNREACHABLE.items():
        try:
            with open(os.path.join(ROOT, rel), encoding="utf-8",
                      errors="replace") as fh:
                builds_it = needle in fh.read()
        except OSError:
            builds_it = False
        if not builds_it and not _route_mentioned_anywhere(route):
            # Obsolete declaration for a surface that was removed whole (F11);
            # do not put the route back into the phone's set because a dead
            # declaration named it.
            continue
        if builds_it and route in nothing_calls_it:
            # The declaration holds: the phone's source carries only a literal,
            # nothing asks for the route, so it is not a route the phone is on.
            continue
        found.setdefault(route, set()).add(rel)
    return found, nothing_calls_it


def check_route_fields(problems, warnings):
    for name, (d_status, p_status, _) in ROUTE_FIELDS.items():
        in_desk = _mentions(DESKTOP_DIRS, name)
        in_phone = _mentions(PHONE_DIRS, name)
        if p_status == "ported" and not in_phone:
            problems.append(f"route field {name} is classified 'ported' on the phone but no "
                            "phone source mentions it.")
        if d_status == "ported" and not in_desk:
            problems.append(f"route field {name} is classified 'ported' on the desktop but no "
                            "desktop source mentions it.")
        if d_status == "planned" and in_desk:
            warnings.append(f"route field {name} is 'planned' for the desktop but its sources "
                            "now mention it - reclassify it as 'ported'.")


def main():
    allow = {}
    desk_at = scan(DESKTOP_DIRS, allow)
    unused_allow = apply_allowlists(desk_at, allow)
    phone_at = scan(PHONE_DIRS)
    problems, warnings = [], []
    # A text-only exemption is a claim about a GENERATED file; prove it. If the
    # generated header ever disappears, the file was rewritten by hand and its
    # route names are calls again.
    for rel in PHONE_TEXT_ONLY:
        try:
            with open(os.path.join(ROOT, rel), encoding="utf-8",
                      errors="replace") as fh:
                head = fh.read(400)
        except OSError:
            problems.append(
                f"{rel} is in PHONE_TEXT_ONLY but is not in this checkout. "
                "Remove the entry, or find out where the file went.")
            continue
        if "GENERATED by jarvis-client/tools/gen_feature_directory.py" not in head:
            problems.append(
                f"{rel} is in PHONE_TEXT_ONLY but its GENERATED header is gone: "
                "it is no longer the generated feature directory, so a route it "
                "names is a call. Remove the entry from PHONE_TEXT_ONLY.")
    built, nothing_calls_it = phone_built_routes(problems)
    for route, files in built.items():
        phone_at.setdefault(route, set()).update(files)
    desk, phone = set(desk_at), set(phone_at)
    # A route the phone's source only names inside a builder nothing calls is
    # not a call; `nothing_calls_it` is the checker's own answer for that.
    real_phone = phone - nothing_calls_it
    documented = documented_routes()

    for r, (s, _) in CLASSIFICATION.items():
        if s not in STATUSES:
            problems.append(f"{r} has an unknown status {s!r}.")
    for r, (s, _) in PHONE_ONLY.items():
        if s not in PHONE_STATUSES:
            problems.append(f"{r} has an unknown phone-only status {s!r}.")
        if r in CLASSIFICATION:
            problems.append(f"{r} is in both CLASSIFICATION and PHONE_ONLY; keep one.")

    for r in sorted(desk - set(CLASSIFICATION)):
        problems.append(
            f"{r} is called by the desktop ({', '.join(sorted(desk_at[r]))}) and is not "
            "classified in tools/check_parity.py. Someone added a feature; decide whether "
            "the phone should have it.")

    by = lambda st: {r for r, (s, _) in CLASSIFICATION.items() if s == st}  # noqa: E731
    for r in sorted(by("ported") - phone):
        problems.append(
            f"{r} is classified 'ported' but the phone does not call it. "
            "The classification has drifted from the code.")
    for r in sorted(by("deliberate") & phone):
        problems.append(
            f"{r} is classified 'deliberate' (kept off the phone: {CLASSIFICATION[r][1]}) "
            f"but the phone calls it ({', '.join(sorted(phone_at[r]))}).")
    for r in sorted(by("todo") & phone):
        warnings.append(f"{r} is 'todo' but the phone now calls it - reclassify it as 'ported'.")
    for r in sorted(set(RETIRED) & desk):
        problems.append(
            f"{r} is RETIRED but the desktop calls it again. A retired route must "
            f"be called by NEITHER app: remove {r} from RETIRED in "
            "tools/check_parity.py and reclassify it (it is being wired up).")
    # `phone` also holds routes whose ONLY phone appearance is the dead builder
    # declared in UNREACHABLE (`nothing_calls_it`) - on the pre-removal tree that
    # is the normal planned warning, not a re-wire. Only a real phone call counts.
    for r in sorted((set(RETIRED) & phone) - nothing_calls_it):
        problems.append(
            f"{r} is RETIRED but the phone calls it again. A retired route must be "
            f"called by NEITHER app: remove {r} from RETIRED in "
            "tools/check_parity.py and reclassify it (it is being wired up).")
    # A backend-first route (PENDING_CLIENTS) must stay `planned` and must be in
    # no app: the moment a client names it, its line is stale and the slice that
    # wired it removes the line and reclassifies the route.
    for r in sorted(set(PENDING_CLIENTS) - set(CLASSIFICATION)):
        problems.append(
            f"{r} is in PENDING_CLIENTS but not in CLASSIFICATION. A pending "
            "route is still classified `planned`; add it there.")
    for r in sorted(set(PENDING_CLIENTS) & set(CLASSIFICATION)):
        if CLASSIFICATION[r][0] != "planned":
            problems.append(
                f"{r} is in PENDING_CLIENTS but classified "
                f"{CLASSIFICATION[r][0]!r}; a backend-first route is `planned` "
                "until its first client lands.")
    for r in sorted((set(PENDING_CLIENTS) & desk) | (set(PENDING_CLIENTS) & phone)):
        problems.append(
            f"{r} is in PENDING_CLIENTS but an app already calls it. Remove it "
            "from PENDING_CLIENTS in tools/check_parity.py and reclassify it "
            "(`ported` if both apps call it, else `todo`).")
    for r in sorted(by("planned") & desk):
        warnings.append(f"{r} is 'planned' but the desktop now calls it - reclassify it as "
                        f"'ported' (if the phone calls it too) or 'todo'.")
    for r in sorted(by("planned") & phone - desk):
        if r in nothing_calls_it:
            # Counted in the phone's set (the phone's source carries a literal
            # for it, which is not a call), but nothing calls it. Say so: this
            # used to read "the phone calls it", which was the defect itself.
            warnings.append(_nothing_calls_it(r))
            continue
        warnings.append(f"{r} is 'planned' and the phone calls it; the desktop does not yet.")
    for r in sorted(by("planned") - desk - phone):
        if r in nothing_calls_it:
            # The route is in no app at all: the phone's only reference to it is
            # a helper nothing calls.
            warnings.append(_nothing_calls_it(r))
        elif r in PENDING_CLIENTS:
            # Backend-first by design: the route is real, no client names it
            # yet, and the slice that wires one removes this line.
            warnings.append(f"{r} is 'planned' and PENDING (no app calls it yet, "
                            f"by design): {PENDING_CLIENTS[r]}")
        elif r in RETIRED:
            # The whole surface was retired (F11): the PC route remains and no
            # app is meant to call it. A warning naming the retirement, never a
            # failure - there is no app surface left to classify or wire.
            warnings.append(f"{r} is 'planned' and RETIRED (no app calls it): "
                            f"{RETIRED[r]}")
        else:
            problems.append(
                f"{r} is classified 'planned' but nothing checks it: the desktop does "
                "not call it, the phone does not call it, and it is not declared in "
                "UNREACHABLE or RETIRED. Classify it for real, or record why it is "
                "unreachable.")
    for r in sorted(set(CLASSIFICATION) - desk - by("planned")):
        problems.append(
            f"{r} is classified here but the desktop no longer calls it. "
            "Remove it, or find out where it went.")

    for r in sorted(phone - desk - set(PHONE_ONLY) - set(CLASSIFICATION)):
        problems.append(
            f"{r} is called by the phone ({', '.join(sorted(phone_at[r]))}) and not by the "
            "desktop, and PHONE_ONLY in tools/check_parity.py does not classify it. Decide "
            "whether the desktop should have it.")
    for r in sorted(set(PHONE_ONLY) - phone):
        problems.append(
            f"{r} is in PHONE_ONLY but the phone no longer calls it. "
            "Remove it, or find out where it went.")
    for r in sorted(set(PHONE_ONLY) & desk):
        problems.append(
            f"{r} is in PHONE_ONLY but the desktop calls it now "
            f"({', '.join(sorted(desk_at[r]))}). Move it to CLASSIFICATION.")

    # The documented universe, and BACKEND_ONLY's own honesty. A backend-only
    # entry is a fact about the code, so it is checked in BOTH directions: the
    # route must still be documented, still be called by NEITHER app, and have
    # a written reason. The check that catches the original blind spot is the
    # last loop: a documented route in no app and in no table is now a FAILURE.
    for r in sorted(BACKEND_ONLY):
        if not isinstance(BACKEND_ONLY[r], str) or not BACKEND_ONLY[r].strip():
            problems.append(
                f"{r} is in BACKEND_ONLY in tools/check_parity.py without a "
                "written reason. Say why no app has a surface for it.")
        if r in CLASSIFICATION or r in PHONE_ONLY:
            problems.append(
                f"{r} is in BACKEND_ONLY AND classified for an app; keep one. "
                "A route with a caller belongs in CLASSIFICATION or PHONE_ONLY.")
    for r in sorted(set(BACKEND_ONLY) & desk):
        problems.append(
            f"{r} is in BACKEND_ONLY but the desktop calls it now "
            f"({', '.join(sorted(desk_at[r]))}). Remove it from BACKEND_ONLY "
            "and classify it: a backend-only reason that has stopped being "
            "true is a lie.")
    for r in sorted(set(BACKEND_ONLY) & real_phone):
        problems.append(
            f"{r} is in BACKEND_ONLY but the phone calls it now "
            f"({', '.join(sorted(phone_at[r]))}). Remove it from BACKEND_ONLY "
            "and classify it: a backend-only reason that has stopped being "
            "true is a lie.")
    for r in sorted(set(BACKEND_ONLY) - set(documented)):
        problems.append(
            f"{r} is in BACKEND_ONLY in tools/check_parity.py but "
            "docs/JARVIS-API.md does not document it. Remove the entry, or "
            "document the route.")
    # Membership in CLASSIFICATION/PHONE_ONLY is enough for "accounted for":
    # every status except `planned` is already required to have a caller by the
    # loops above, and `planned` is the one status allowed to have none - its
    # own loop demands UNREACHABLE or RETIRED instead. So the only routes this
    # last loop can find are the ones no table above knew existed.
    for r in sorted(set(documented) - desk - real_phone - set(CLASSIFICATION)
                    - set(PHONE_ONLY) - set(BACKEND_ONLY)):
        problems.append(
            f"{r} is documented in docs/JARVIS-API.md (line {documented[r]}) "
            "but NO app calls it, it is not classified in tools/check_parity.py, "
            "and BACKEND_ONLY does not name it. Add it to BACKEND_ONLY with a "
            "written reason (it is backend-only today), or wire a caller in the "
            "desktop or the phone.")

    check_route_fields(problems, warnings)

    todo, no = sorted(by("todo")), sorted(by("deliberate"))
    print(f"desktop: {len(desk)} routes   phone: {len(phone)}   "
          f"ported: {len(by('ported'))}   not porting: {len(no)}   still to port: {len(todo)}   "
          f"not the backend's: {len(by('not-backend'))}   "
          f"planned (backend first): {len(by('planned'))}")
    print(f"documented in docs/JARVIS-API.md: {len(documented)} routes   "
          f"backend-only (documented, no app caller): {len(BACKEND_ONLY)}")
    if todo:
        print("\nStill to port:")
        for r in todo:
            print(f"  {r:<26} {CLASSIFICATION[r][1]}")
    # A route in `nothing_calls_it` is in `phone` only because the phone's source
    # carries a literal for it; nothing asks for it, so it is not a route the
    # phone is on and must not be listed here as one. The warning above names it.
    ahead = sorted(phone - desk - nothing_calls_it)
    if ahead:
        print("\nOn the phone and not the desktop (parity runs both ways):")
        for r in ahead:
            st, why = PHONE_ONLY.get(r, ("UNCLASSIFIED", ""))
            print(f"  {r:<26} {st}: {why}" if why else f"  {r:<26} {st}")
    if unused_allow:
        print("\nIn an allow-list, asked for by no window (not counted as calls):")
        for rel, sec, route in unused_allow:
            print(f"  {route:<26} section {sec!r} in {rel}")
    for w in warnings:
        print(f"::warning::{w}")
    if problems:
        print("\n" + "=" * 60)
        for p in problems:
            print(f"::error::{p}")
        return 1
    print("\nNo undecided drift.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
