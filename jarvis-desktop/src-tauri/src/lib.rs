//! Jarvis Desktop — application orchestrator.
//!
//! `main.rs` is a two-line shim over [`run`]. This module owns everything that
//! defines the running application:
//!
//! * plugin registration — global shortcut, clipboard manager, notifications;
//! * the global hotkeys (`Alt+Space`, `Win+Shift+J`, `Alt+Shift+S`,
//!   `Alt+Shift+N`, `Alt+Shift+W`, "Stop everything" on `Alt+Shift+X`, the
//!   floating face on `Alt+Shift+F`, and talk-to-type on `Alt+Shift+T`; all
//!   rebindable, [`hotkeys`]);
//! * the notification-area tray icon ([`tray::create_tray`]);
//! * window vibrancy and focus-loss auto-hide ([`windows::setup_windows`]).
//!
//! The two windows are declared in `tauri.conf.json`:
//!
//! | label      | role                                                        |
//! |------------|-------------------------------------------------------------|
//! | `quickbar` | 750×80 frameless transparent spotlight bar, always on top    |
//! | `hud`      | 1280×820 frameless HUD pointed at the local Atlas server    |

pub mod account_addresses;
pub mod account_secrets;
pub mod aec;
pub mod animal;
// "Approval cards" short/full (GET/POST /api/card-prefs).
pub mod antislop;
pub mod appearance;
pub mod asks_first;
pub mod attention;
pub mod autostart;
pub mod card_prefs;
pub mod env_repair;
pub mod mic_press;
pub mod read_aloud;
// The typed answer's layout (2026-11-25; jarvis_answer_style.py, GET/POST
// /api/answer-style): bullet points when an answer has several parts, always
// bullets, or plain paragraphs. Settings window only; cardless both ways.
pub mod answer_style;
// Atlas Live's cloud and speak-up options (2026-12-19; jarvis_live_cloud.py,
// GET/POST /api/live/cloud). Settings window only; toward more cloud the PC
// raises its one card.
pub mod live_cloud;
// Default apps on this PC (jarvis_default_apps.py, GET/POST /api/default-apps).
pub mod default_apps;
// Smart memory's five switches (2026-12-13; jarvis_smart_memory.py, GET/POST
// /api/memory/smart). Settings window only; cardless both ways.
pub mod smart_memory;

// The coaching dial and pause (2026-12-12; jarvis_coaching.py, GET/POST
// /api/coaching): how hard Atlas nudges about habits and goals (off, gentle,
// firm) and a pause for all coaching. Settings window only; cardless.
pub mod coaching;
// Atlas's self-review (2026-12-21; jarvis_review_runner.py, GET/POST
// /api/self_review): suggestions only.
pub mod self_review;
// The "teach me" choices (2026-12-09; jarvis_tutor_prefs.py, GET/POST
// /api/tutor-settings): piece size, hints before the answer, depth. Settings
// window only; cardless both ways.
pub mod tutor_settings;
// The answer-button choices (2026-12-14; jarvis_answer_buttons.py, GET/POST
// /api/answer-buttons). Settings window only; cardless both ways.
pub mod answer_buttons_settings;
// "What left this PC" (2026-12-21; jarvis_outside_log.py, GET /api/outside-log):
// one read for the Brain's Trust tab. No card, no write.
pub mod outside_log;
// Lock private files (2026-12-11; jarvis_lock_card.py, GET/POST /api/lock): the
// Settings line. Asks for a lock or unlock; the PC raises ONE approval card.
pub mod lock_settings;
// Quote notifications (2026-12-12; jarvis_quotes.py, /api/quotes): the Settings
// card. Two reads and ONE write to five fixed routes; cardless.
pub mod quotes_settings;
// Atlas's trash bin (2026-12-13; jarvis_trash.py, GET/POST /api/trash): the list,
// restore, keep times and delete for good. Deleting for good and a shorter keep
// time raise ONE approval card on the PC.
pub mod trash_settings;
// Day counters (2026-12-12; jarvis_day_counters.py, /api/counters): the block in
// Brain -> Work -> Habits. A read and ONE write to four fixed routes; cardless.
pub mod day_counters;
// Modes (2026-12-27; jarvis_modes.py, /api/modes): Brain -> Modes and the
// mode label on the Atlas bar.
pub mod modes;

// Check-ins you write yourself (2026-12-12; jarvis_checkin_list.py, GET/POST
// /api/checkin-list): the Settings card. Turning it ON asks for ONE approval card.
pub mod checkin_list;
// The Roadmap (2026-12-16; jarvis_roadmap.py): two reads for Settings.
pub mod roadmap_view;
// The auto Wi-Fi reconnect (2026-11-08; the owner's ask that it default on and be
// changeable in Settings or chat): every 2 hours while this PC has no internet,
// try a saved password-protected Wi-Fi network it already knows. Settings only,
// the switch and the PC's own sentence; the attempt itself belongs to the PC's
// own backend (jarvis_wifi.py), never to this app.
pub mod wifi_reconnect;
// The version handshake between this executable and the backend on this PC
// (backend_self.rs; the owner's ask of 2026-11-03 that one Update click leaves
// both halves in step, and that the two versions are read back in words).
pub mod backend_self;
pub mod backend_update;
pub mod backup;
pub mod release_source;
// Extra chat windows (chat_windows.rs; the owner's ask of 2026-11-03: "have
// multiple conversation windows open at once").
pub mod brain;
pub mod browser_engine;
// Settings -> Connection: the phone's-browser QR code (2026-11-13). The
// picture is drawn in Rust; the page gets the SVG and the address WITHOUT the
// sign-in part. See the module's own doc comment - the sign-in half is not
// wired yet and says so.
pub mod browser_qr;
pub mod chat_windows;
pub mod chatbot_money;
pub mod clipboard_privacy;
pub mod clipboard_time_machine;
pub mod cloud_kinds;
pub mod commands;
pub mod crash_notes;
pub mod devices;
pub mod docker;
pub mod draw_sleep;
pub mod email_sending;
pub mod focus_presets;
pub mod folders;
pub mod frame_feed;
pub mod handoff;
// "Hands off, you take over" (2026-12-19): the Settings card's two commands;
// the listening itself is the PC backend's (hands_off.rs).
pub mod hands_off;
// Hands-free mode (2026-11-04, JARVIS-API section 191): the one switch on its
// Settings card. ON is one approval card answered in the app, OFF is immediate.
pub mod handsfree;
mod hangout;
pub mod hardware;
pub mod hotkeys;
pub mod hud_calendar;
pub mod hud_layout;
pub mod hud_nav;
pub mod hud_proxy;
pub mod hud_schedule;
pub mod hud_secret_handoff;
#[cfg(windows)]
pub mod instance_guard;
pub mod keep_awake;
pub mod lab;
pub mod limits;
pub mod live;
pub mod lock;
pub mod logfile;
pub mod machine_install;
// Best-effort scrubbing for the lines this app writes to its own log
// (R4, 2026-10-21; README section 8 bullet 15). Pure, no dependency.
pub mod log_scrub;
pub mod look;
// The searchable recordings and videos switch (media_index.rs; F5 S2, the
// owner's decision of 2026-10-19). Settings only: the stored-word counts, the
// switch and the one Delete - it never sees the words themselves.
pub mod big_coder;
pub mod history_settings;
pub mod media_index;
// Meetings recorded by Atlas on this PC (meeting.rs, 2026-12-20): what the PC
// plays and the microphone, sent to the call recorder's own routes behind its
// one card. Started only by the owner's words to Atlas on this PC.
pub mod meeting;
// "Move to your music": the beat of what this PC plays, for the characters
// (docs/CRITTERS.md). beat.rs finds it; music.rs listens to the PC's own sound,
// never a microphone, and only while a face that can dance keeps asking.
pub mod beat;
pub mod music;
// Atlas's own calendar's ONE switch, for Settings (calendar_settings.rs;
// 2026-10-30; JARVIS-API section 168): the phone has drawn this switch since
// its own slice, and the desktop's calendar lives in the HUD, which has no
// Settings page - so this is the Settings window's narrow path to it. It reads
// the switch and writes the switch; no event, title or count is returned, and
// OFF never deletes anything.
pub mod calendar_settings;
// The setup questionnaire (setup_questionnaire.rs; S2, the owner's ask of
// 2026-10-20; JARVIS-API section 147): the fourteen questions, the READ-ONLY
// plan and the one confirmed apply through the existing setters. Settings
// only; the page names no route and this command invents no gate action.
pub mod notifications;
pub mod open_app;
pub mod plain_errors;
pub mod proctree;
pub mod prompt_coach;
// "How full is this chat" (2026-12-13): the switch for the line under the
// chat (chat_fullness.rs). The line itself is drawn by the page.
pub mod chat_fullness;
// "How Atlas is doing": the voice and Live timing page (voice_stats.rs).
pub mod protected;
pub mod pyfind;
pub mod reach;
pub mod reading_new;
pub mod search_everywhere;
pub mod setting_preview;
pub mod voice_stats;

pub mod routines;
// "Show me where to click" (2026-12-13): the outline round one control, drawn
// from the PC's `show_where` event, and the Settings switch (show_where.rs).
pub mod show_where;
// A reminder's own action (2026-10-27): the ONE command that opens what a
// reminder points at, taking the job's id and nothing else (reminder_open.rs).
pub mod model_windows;
pub mod progress_box;
pub mod reminder_open;
pub mod sandbox_exec;
pub mod satellite;
pub mod screen_work;
pub mod selection;
pub mod setup_questionnaire;
// The welcome setup (welcome_setup.rs; 2026-12-26, the owner's five picks;
// JARVIS-API section 275): scan, presets as jobs, downloads, each job's own
// tests and the check. Settings only; every download, test and lookup is the
// PC's own existing card.
pub mod shortcut_check;
pub mod welcome_setup;
// Wave B (2026-11-03): the one "Personalize Atlas" offer - the toast, the tray
// row, the HUD's "Not now" command and the first-run door (setup_offer.rs).
pub mod my_lists;
pub mod setup_offer;
pub mod share_copy;
pub mod sidecar;
pub mod skills_menu;
pub mod sky;
pub mod spec;
pub mod spec_drift;
pub mod spending;
pub mod sse;
pub mod storage;
pub mod stories;
pub mod story_grammar;
pub mod stream;
pub mod system_theme;
pub mod talk_type;
pub mod token_store;
pub mod tool_updates;
pub mod view_copy;
// The to-do list's day carry-over, for Settings (todo_carryover.rs;
// 2026-11-02; JARVIS-API section 179). Two shapes of ONE command: the read
// (GET /api/schedule's todo_mode + todo_modes) and the one change
// (POST /api/schedule/act {"do": "todo_mode", "mode": ...}). It moves no
// item, re-stamps no day and raises no card either way.
pub mod tidy;
pub mod todo_carryover;
pub mod tray;
pub mod tutorials;
pub mod update;
pub mod update_care;
pub mod update_progress;
pub mod update_window;
pub mod vision;
pub mod visuals;
pub mod voice;
pub mod voice_fixes;
mod voice_flow;
pub mod voice_training;
// "Write like me" (voiceprint.rs; PR #665, 2026-10-20): the samples and the
// local ON/OFF switch under Settings -> "How Atlas talks", over the PC's own
// loopback route. Settings window only; no card and no model.
pub mod voiceprint;
pub mod web_search;
pub mod window_memory;
pub mod windows;
#[cfg(windows)]
pub mod winrt_toast;

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};

use tauri::{AppHandle, Emitter, Manager};
use tokio::sync::Notify;

/// Label of the spotlight quickbar window.
pub const QUICKBAR_LABEL: &str = "quickbar";
/// Label of the full HUD window.
pub const HUD_LABEL: &str = "hud";
/// Set once the main screen's page has loaded; the start-up animation reads it.
static HUD_LOADED: AtomicBool = AtomicBool::new(false);
/// Label of the always-on-desktop widget.
pub const WIDGET_LABEL: &str = windows::WIDGET_LABEL;

/// How often the widget's telemetry is sampled and broadcast. Three seconds is
/// slow enough that the `nvidia-smi` spawn costs nothing in practice, and fast
/// enough that a thermal spike is visible while it still matters.
const TELEMETRY_INTERVAL: std::time::Duration = std::time::Duration::from_secs(3);

/// While the widget is COLLAPSED, `nvidia-smi` is started on every fifth sample
/// only (15 seconds): all it shows then is one temperature. It was started
/// every 3 seconds, about 28,800 times a day (2026-12-22). Expanded, every
/// sample reads the cards, and so does the first sample after expanding.
const COLLAPSED_GPU_EVERY: u32 = 5;

/// Whether this sample starts `nvidia-smi`, or sends the last reading again.
/// `since` is how many samples have been sent since the last real reading;
/// `None` means there has not been one.
fn gpu_read_is_due(expanded: bool, since: Option<u32>) -> bool {
    match since {
        None => true,
        Some(n) => expanded || n + 1 >= COLLAPSED_GPU_EVERY,
    }
}

#[cfg(test)]
mod gpu_pace_tests {
    use super::{gpu_read_is_due, COLLAPSED_GPU_EVERY};

    #[test]
    fn expanded_reads_every_time_and_collapsed_every_fifth() {
        assert!(gpu_read_is_due(true, Some(0)));
        assert!(
            gpu_read_is_due(false, None),
            "the first sample is a real one"
        );
        let mut since = None;
        let mut reads = 0;
        for _ in 0..(COLLAPSED_GPU_EVERY * 4) {
            if gpu_read_is_due(false, since) {
                reads += 1;
                since = Some(0);
            } else {
                since = since.map(|n| n + 1);
            }
        }
        assert_eq!(reads, 4);
    }
}

/// Default Atlas orchestrator base. One value, defined in [`commands`], so a
/// port change cannot be half-applied — and configuration overrides it at
/// runtime via [`commands::jarvis_base`]. `JARVIS_HUD_PORT` defaults to 4719
/// in `jarvis_hud.py`; nothing here assumes any other number.
pub const JARVIS_SERVER_URL: &str = commands::DEFAULT_BASE;
/// Local Ollama daemon, for the one caller that really talks to Ollama
/// directly (`vision.rs`'s picture reader).
///
/// **Not the health check's address any more** (2026-10-13). It used to be, and
/// that was the bug: this is 11434, while the owner's everyday lane runs on
/// 11436 (`OLLAMA_URL` in his environment, which is what `jarvis_hud.py` and
/// every chat turn use). The health report read one address and the chat used
/// another, so the app could say one thing while the other was true. The
/// "is the model running?" answer now comes from the backend's own
/// `GET /api/status`, which knows the address it actually asks -
/// `commands::check_server_health`.
pub const OLLAMA_URL: &str = "http://127.0.0.1:11434";
/// The cloud escalation lane's own state, answered by the backend.
///
/// This replaced `LITELLM_URL` (2026-10-06, the owner's decision,
/// docs/ACCOUNT-KEYS-DESIGN.md section 5 and part C). That constant pointed at
/// `http://127.0.0.1:4000`, the port of a LiteLLM proxy that was never
/// installed, so the health light went red for a service that did not exist
/// and could not have carried a lane anyway. A cloud lane is now a service and
/// a model inside `jarvis_chatbot_api.py`, reached through the backend that
/// already owns the key and the monthly money limit - so the health check asks
/// the backend. The route is `jarvis_chatbot_limits.PATH`
/// (`/api/chatbot/money`), a plain read of this month's limits and spending.
pub const CLOUD_LANE_STATUS_PATH: &str = "/api/chatbot/money";

/// Event names shared with the frontend. Keeping them in one place stops the
/// Rust and JavaScript sides from drifting apart.
pub mod events {
    /// Payload: none. The quickbar should select and focus its input.
    pub const FOCUS_INPUT: &str = "focus-input";
    /// Payload: the 24-A selection dict (`ok`, `refused`, `why`, `text`,
    /// `app`, `chars`, `truncated`, `scrubbed`, `words`), read by Rust
    /// BEFORE the bar took focus (Pillar 24-B, src-tauri/src/selection.rs).
    /// The page only draws the chip from it; nothing is sent.
    pub const SELECTION_READ: &str = "selection-read";
    /// Payload: `String` — clipboard text to pre-load into the quickbar.
    pub const CLIPBOARD_INJECT: &str = "clipboard-inject";
    /// Payload: none. The clipboard history drawer (Pillar 14B) should open and
    /// read its state through `clipboard_tm_state` - sent by the hotkey, which
    /// never carries a copied word itself.
    pub const CLIPBOARD_TM_OPEN: &str = "clipboard-tm-open";
    /// Payload: none. A copied text was kept, or the ring was wiped by App lock
    /// or the Windows lock screen: an open drawer re-reads it. It carries no
    /// text; the command is the only way to read a copy, and it fails closed
    /// while locked.
    pub const CLIPBOARD_TM_CHANGED: &str = "clipboard-tm-changed";
    /// Payload: [`crate::commands::CapturePayload`] — the CLEANED picture of a
    /// "Look at this" look, as a PNG data URI (the PC's own
    /// `jarvis_picture.clean` output; see `look.rs`).
    pub const SCREEN_CAPTURED: &str = "screen-captured";
    /// Payload: `String` — a human readable failure message, or the plain
    /// reason there was no picture to attach to the question.
    pub const CAPTURE_FAILED: &str = "capture-failed";
    /// Payload: [`crate::commands::HealthReport`].
    pub const HEALTH_REPORT: &str = "health-report";
    /// Payload: `bool` — whether the quickbar is pinned open.
    pub const PIN_CHANGED: &str = "pin-changed";
    /// Payload: `&str` — the note target to pre-arm, `"logseq"` or `"joplin"`.
    pub const QUICK_NOTE_SUMMON: &str = "quick-note-summon";
    /// Payload: [`crate::commands::DesktopTelemetry`].
    pub const DESKTOP_TELEMETRY: &str = "desktop-telemetry";
    /// Payload: `{ id, approved }`.
    pub const APPROVAL_RESOLVED: &str = "approval-resolved";
    /// Payload: `String` — the theme id. Sent to every window so four
    /// surfaces on screen together never disagree about which palette is in
    /// force.
    pub const THEME_CHANGED: &str = "theme-changed";
    /// Payload: the id of the card to show, or null for the first one waiting.
    /// Two callers reach the bar (2026-10-17): the widget's redirect for App
    /// lock, email/tidy and heavy cards - kept there because that is where
    /// `heavy-approve.js`'s delay-and-scroll gate lives - and the HUD fallback
    /// when there is no HUD window. Show the approval gate in the quickbar, the
    /// surface that renders the risk line and the `raised` block.
    pub const SHOW_APPROVAL: &str = "show-approval";
    /// Payload: the PC's own `now` item for a focus preset that is loading
    /// (`{kind, title, seconds, seconds_left, estimated, ...}`), or null when
    /// none is. Sent to the quickbar only, on every beat of the progress
    /// reader (`progress_box.rs`), so the bar's "Loading the ... preset" line
    /// appears and clears with the PC's own load. It carries a preset's name
    /// and times and nothing else; nothing that receives it acts on anything.
    pub const PRESET_LOADING: &str = "preset-loading";
    /// Payload: `{now, history}` - the PC's own `now` list and its Recent list
    /// (`GET /api/task`, backend `jarvis_task_control.history`: fixed titles,
    /// outcomes, steps and times, never chat or note text). Sent to the
    /// quickbar only, on every beat of the progress reader
    /// (`progress_box.rs`), for its Tasks panel (`task-progress.js`). Nothing
    /// that receives it acts on anything.
    pub const TASK_PROGRESS: &str = "task-progress";
    /// Payload: the PC's own `now` item for the chat turn being worked on
    /// (`{kind: "answer", title, step?, of?, percent?, seconds, ...}`), unless
    /// it is marked as the phone's, or null. Sent to the quickbar only, on
    /// every beat of the progress reader, for the job card under its answer
    /// (job-card.js, off by default). Words and times only; nothing that
    /// receives it acts on anything.
    pub const ANSWER_WORK: &str = "answer-work";
    /// Payload: none. Open the daily brief. Sent by the tray's waiting row and
    /// by the widget — the panel itself lives in the quickbar, because the HUD
    /// window is the backend's own page and not ours to add sections to.
    pub const SHOW_DIGEST: &str = "show-digest";
    /// Payload: [`crate::update::Status`] — the result of an update check.
    /// Carries no action: nothing that receives this may install anything.
    pub const UPDATE_STATUS: &str = "update-status";
    /// Payload: [`crate::update::DownloadProgress`] — bytes downloaded so far
    /// while an install already pressed is in flight. Informational only,
    /// same as `UPDATE_STATUS`: nothing here starts or resumes anything.
    pub const UPDATE_PROGRESS: &str = "update-progress";
    /// Payload: [`crate::update::Step`] — one half of the two-half update, as
    /// it starts, ends, or is skipped. Emitted only from `update_both`, which
    /// runs from its own button and from the approved-update path; like
    /// `UPDATE_STATUS`, nothing that receives this starts, resumes or approves
    /// anything. The `running`
    /// state is why it exists: the backend half takes minutes, and a card that
    /// said nothing for that long would look like a button that did nothing.
    pub const UPDATE_STEP: &str = "update-step";
    /// Payload: [`crate::update_window::Note`] — one sentence for the update's
    /// own progress window (`update_window.rs`, DEF-098): the run started with
    /// its pace's words, the installer is about to take over, or how the run
    /// ended. Sent only from `update_both` and only for a run a person started;
    /// like the three events above, nothing that receives it can start, resume
    /// or approve anything.
    pub const UPDATE_WINDOW_NOTE: &str = "update-window-note";
    /// Payload: none. The appearance document (which face, which state
    /// bindings) changed — the tray already repaints on this via
    /// `on_appearance_changed`; sent to every window too so a display-mode
    /// Faces surface (the Widget's live face) can re-fetch and switch face
    /// or colours without waiting for its own next reload.
    pub const APPEARANCE_CHANGED: &str = "appearance-changed";
    /// Payload: [`crate::spec_drift::DriftReport`] — the result of the
    /// one startup comparison between this build's bundled
    /// `jarvis-visual-spec.json` and the server's own copy. Carries no
    /// action, same as `UPDATE_STATUS`: nothing here edits either spec.
    pub const VISUAL_SPEC_DRIFT: &str = "visual-spec-drift";
    /// Payload: [`crate::voice::HeardReply`] - one utterance automatic
    /// listening cut and sent on its own, with no command call waiting on
    /// it the way `stop_voice_capture` returns push-to-talk's result
    /// directly. Sent only for a genuinely finished utterance; a failed
    /// send (server unreachable, no engine) is logged, not emitted here.
    pub const VOICE_HEARD: &str = "voice-heard";
    /// Payload: none. Automatic listening's VAD just crossed from silence
    /// into speech - the frontend's barge-in hook: if a spoken reply is
    /// still playing, this is the moment to stop it, before the finished
    /// utterance (`VOICE_HEARD`, above) is anywhere close to ready.
    pub const VOICE_SPEECH_STARTED: &str = "voice-speech-started";
    /// Payload: none. A spoken "stop" for which the PC also ended running
    /// work (2026-12-15, `stopped_work`): the quickbar cancels the answer it
    /// is still receiving, as the Stop button does.
    pub const VOICE_STOPPED_WORK: &str = "voice-stopped-work";
    /// Payload: none. The talk button is about to open the microphone
    /// ([`crate::voice::start_voice_capture`]). Sent to every window: an
    /// animal's "Try it" playing in Settings stops at once, so the owner's
    /// question is not recorded over it (voice-panel.js `followJarvisVoice`).
    /// Carries nothing; starts and decides nothing.
    pub const VOICE_CAPTURE_STARTED: &str = "voice-capture-started";
    /// Payload: none. Sent to the quickbar only, by
    /// [`crate::voice::summon_push_to_talk`] (the HUD's mic button): put
    /// focus on the mic and say how to talk. Starts no recording.
    pub const VOICE_SUMMON: &str = "voice-summon";
    /// Payload: [`crate::voice::ListenInfo`]. "Hey Atlas" listening changed
    /// how it hears while still on: the echo-cancelled microphone stopped
    /// and it carries on through the ordinary one (`note` says so).
    pub const VOICE_LISTENING: &str = "voice-listening";
    /// Payload: [`crate::voice_flow::BargeOnset`]. "Hey Atlas" listening
    /// heard half a second of speech in one utterance: if a reply is
    /// playing, the Atlas bar may pause it and ask for the utterance to be
    /// checked (`judge_barge_in`). See voice_flow.rs.
    pub const VOICE_BARGE_ONSET: &str = "voice-barge-onset";
    /// Payload: [`crate::voice_flow::BargeVerdict`]. The PC's answer for an
    /// utterance the Atlas bar asked about: stop the reply, or carry on.
    pub const VOICE_BARGE_VERDICT: &str = "voice-barge-verdict";
    /// Payload: `f32`, 0.0-1.0 - the microphone's own loudness, while
    /// push-to-talk or "hey Atlas" listening holds it open, about 30 times
    /// a second. Sent to every window (`emit_all`): the quickbar's reactor
    /// reads it (`voice.js` `setLevel`), and the Widget, the floating face
    /// and the HUD pass it into their faces, so `listening` follows the
    /// owner's real voice (face-voice.js `relayFaceVoice`). Never the audio
    /// itself - one number, computed from samples that never leave this
    /// process.
    pub const VOICE_LEVEL: &str = "voice-level";
    /// Payload: none. "Hey Atlas" listening asked this PC whether a pause
    /// ended the sentence, and the same answer said the sentence OPENED
    /// with the wake phrase (`jarvis_turn.handle`'s `wake.heard`, the
    /// spotter only). Sent to every window, at most once per utterance and
    /// never in Atlas Live, so the mic can show "heard you" at the first
    /// pause instead of after the whole sentence - the phone buzzes at the
    /// same moment. A cue only: whether Atlas answers is still decided by
    /// the full check of the finished clip (`VOICE_HEARD`).
    pub const VOICE_WAKE_SPOTTED: &str = "voice-wake-spotted";
    /// Payload: [`crate::voice::FaceVoiceCue`] - lip-sync: the mouth track
    /// of the clip the Atlas bar is playing, then its playback clock, sent
    /// to every window by [`crate::voice::face_voice`] for the faces to
    /// move with (face-voice.js; docs/LIPSYNC.md). No words, no audio.
    pub const FACE_VOICE: &str = "face-voice";
    /// Payload: [`crate::lock::Security`] - the Security settings changed
    /// (Settings' Windows Hello section). The Brain re-reads its memory
    /// lists, which may now be hidden or shown.
    pub const SECURITY_CHANGED: &str = "security-changed";
    /// Payload: none. Sent to EVERY window: the owner was away longer than
    /// "Lock again after" (or the setting was switched off), so a Show on the
    /// private lists has ended and they are read again, hidden. Every window
    /// that draws Atlas's words re-reads or drops what it holds - the Brain's
    /// lists, the bar's thread, the widget's board, the HUD's memory graph
    /// (`lock::emit_private_hidden`, privacy audit P-1 of 2026-10-27).
    pub const PRIVATE_HIDDEN: &str = "private-hidden";
    /// Payload: `{ uri }` - a `data:audio/wav` URI. Sent to the quickbar
    /// only, by [`crate::brain::focus::play_callout`]: one focus-session
    /// line ("YouTube can wait."), fetched as SOUND from this PC's backend,
    /// to play. The words never reach any window.
    pub const FOCUS_CALLOUT: &str = "focus-callout";
    /// Payload: `bool` - the floating face turned on or off. Settings'
    /// "Floating face" checkbox only ever painted itself once, from
    /// `get_floating`, on page load; the tray, the hotkey and closing the
    /// window itself all change the same setting without telling it, so
    /// with Settings open the box could disagree with the screen until the
    /// owner clicked it (bug audit 2026-09-27, desktop-rust finding #5).
    /// Sent to every window from `set_floating` and `toggle_floating`.
    pub const FLOATING_CHANGED: &str = "floating-changed";

    // ---- the fanned-out event stream -----------------------------------
    //
    // Rust holds one `GET /api/events` open and re-emits every frame on these
    // three names. No surface opens a stream of its own, and none of them
    // polls: one stream, one source of truth, three consumers.

    /// Payload: `{ kind, id, data }` — one frame off the server's event bus,
    /// verbatim. `kind` is `hello`, `approval`, `finding`, `power`, `persona`,
    /// `model`, `voice`, `activity`, `attention` or `job`. (JARVIS-API §3 lists
    /// only the first seven; `activity`, `attention` and `job` are all
    /// published by the backend and documented elsewhere in §4.)
    pub const JARVIS_EVENT: &str = "jarvis-event";
    /// Payload: [`crate::stream::LinkState`] — whether the stream is up, what
    /// Atlas is doing, and how many approvals are waiting.
    pub const JARVIS_LINK: &str = "jarvis-link";
    /// Payload: `{ count, items }` — the approval queue, re-read once by the
    /// backend after the doorbell rang, not once per window.
    pub const APPROVALS_CHANGED: &str = "approvals-changed";
    /// Payload: none. The event stream (re)connected: what a window read before
    /// may be old (the server's `hello` arrived), so it reads it again rather
    /// than patching it up. Reads only; nothing is replayed.
    pub const JARVIS_RESYNC: &str = "jarvis-resync";
    /// Payload: none. "Stop everything" (the hotkey): every window that
    /// speaks stops its speech now, before the backend is even asked. See
    /// [`crate::commands::stop_everything_now`].
    pub const STOP_EVERYTHING: &str = "stop-everything";
    /// Payload: the words to put in the chat box (a string). Sent to the HUD
    /// window only, by [`crate::brain::schedule::brain_help_with_todo`]: the
    /// page puts them in the box for the owner to read and send themselves -
    /// it never sends anything.
    pub const PREFILL_CHAT: &str = "prefill-chat";
    /// Payload: one settings sentence (a string). Sent to the Atlas bar by
    /// [`crate::setting_preview::apply_setting`], the Change button: the bar
    /// sends it as ordinary chat.
    pub const RUN_SETTING: &str = "run-setting";
}

/// Cancellation handle for the one chat stream the spotlight may have running.
///
/// [`Notify::notify_one`] leaves a permit behind when nobody is waiting yet, so
/// a cancel that lands between `begin` and the `select!` still wins the race —
/// which a bare `notify_waiters` would lose.
#[derive(Default)]
pub struct ChatState {
    cancel: Mutex<Option<Arc<Notify>>>,
}

impl ChatState {
    /// Starts a stream, cancelling whatever was already running. The returned
    /// handle is what the new stream selects against.
    pub fn begin(&self) -> Arc<Notify> {
        let token = Arc::new(Notify::new());
        let mut slot = self
            .cancel
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner());
        if let Some(previous) = slot.replace(token.clone()) {
            previous.notify_one();
        }
        token
    }

    /// Cancels the stream in flight, if any.
    pub fn cancel(&self) {
        if let Some(token) = self
            .cancel
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
            .take()
        {
            token.notify_one();
        }
    }

    /// Clears the slot, but only if it still holds this stream's handle — a
    /// newer stream must not have its cancellation forgotten.
    pub fn finish(&self, token: &Arc<Notify>) {
        let mut slot = self
            .cancel
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner());
        if slot
            .as_ref()
            .is_some_and(|current| Arc::ptr_eq(current, token))
        {
            *slot = None;
        }
    }
}

/// Emits an event to the quickbar window only.
pub fn emit_quickbar<S: serde::Serialize + Clone>(app: &AppHandle, event: &str, payload: S) {
    if let Err(err) = app.emit_to(QUICKBAR_LABEL, event, payload) {
        // Through the log FILE, not `eprintln!`: a release build has no
        // console, so an eprintln! here left no trace at all (silent-failure
        // audit 2026-10-27, row 10).
        logfile::log(&format!(
            "[jarvis] unable to emit `{event}` to the quickbar: {err}"
        ));
    }
}

/// Emits an event to every window.
///
/// Which windows HEAR it is decided by their capabilities, not here: in
/// Tauri 2.11 a page's global `listen()` registers with the target `Any`,
/// and `match_any_or_filter` (tauri `event/listener.rs`) lets an `Any`
/// listener through every filter - so even `emit_to` one window reaches a
/// global listener in any other. The Faces and first-run windows, which
/// must not hear the approval queue, hold no `core:event:allow-listen`
/// (bug audit 2026-09-26, #6; `tests/security.mjs`).
pub fn emit_all<S: serde::Serialize + Clone>(app: &AppHandle, event: &str, payload: S) {
    if let Err(err) = app.emit(event, payload) {
        // The log file is the only place a release build can say this.
        logfile::log(&format!("[jarvis] unable to broadcast `{event}`: {err}"));
    }
}

/// Every window that loads the HUD page: the main HUD and the extra chat
/// windows (`chat_windows.rs`). One page, one feed, one set of rules.
pub fn hud_page_labels(app: &AppHandle) -> Vec<String> {
    app.webview_windows()
        .keys()
        .filter(|label| label.as_str() == HUD_LABEL || crate::chat_windows::is_chat_window(label))
        .cloned()
        .collect()
}

/// Pushes a value into every HUD page by evaluating a call to its feed.
///
/// The main HUD and every extra chat window load the same page and hold the
/// same conversation states, so the link, the appearance document, the Atlas
/// bar's state and the one event stream all have to reach all of them - a chat
/// window that heard none of those would draw a stale link and miss approvals.
/// Each window is evaluated separately (there is no broadcast eval in Tauri),
/// and a window that fails is logged and skipped, not fatal for the rest.
///
/// `push_to_hud_main` is the exception: a NAVIGATION must never move a window
/// the owner was not asking about, so the areas a phone or the backend names go
/// to the one main HUD only (`hud_nav.rs`, RESEARCH.md F4).
///
/// Why a feed and not a Tauri event: this comment used to say `listen` and
/// `invoke` are both refused inside the HUD, because `jarvis_hud.html`'s own
/// Content-Security-Policy does not list `http://ipc.localhost`. That was
/// wrong (apps security audit M2): when that fetch is refused, Tauri's
/// `ipc-protocol.js` falls back to `window.ipc.postMessage`, which no CSP
/// governs, so IPC works from the HUD - it is how the mic button's
/// `summon_push_to_talk` and the page's reads (`hud_proxy.rs`) reach Rust.
/// What limits the HUD is its capability file, `capabilities/hud.json`.
/// The feed stays because it was here first and delivers the shell's one
/// event stream to the page's `EventSource` shim without a second listener.
///
/// `serde_json` is what makes it safe: the payload is a JSON literal, escaped
/// by the serialiser, spliced into a call to a function the initialisation
/// script defined. Nothing here is concatenated by hand.
pub fn push_to_hud<S: serde::Serialize>(app: &AppHandle, channel: &str, payload: &S) {
    for label in hud_page_labels(app) {
        push_to_hud_label(app, &label, channel, payload);
    }
}

/// Pushes to the MAIN HUD window only. For things that must not move another
/// window: a navigation, and the honest "the desktop has no such screen" line.
pub fn push_to_hud_main<S: serde::Serialize>(app: &AppHandle, channel: &str, payload: &S) {
    push_to_hud_label(app, HUD_LABEL, channel, payload);
}

/// One feed push into one window.
fn push_to_hud_label<S: serde::Serialize>(
    app: &AppHandle,
    label: &str,
    channel: &str,
    payload: &S,
) {
    let Some(hud) = app.get_webview_window(label) else {
        return;
    };
    let (Ok(channel), Ok(payload)) = (
        serde_json::to_string(channel),
        serde_json::to_string(payload),
    ) else {
        return;
    };
    let script =
        format!("if (window.__jarvisFeed) {{ window.__jarvisFeed({channel}, {payload}); }}");
    if let Err(err) = hud.eval(&script) {
        // A dropped push is a HUD page's only path to the shell's event stream: it
        // keeps whatever it last had, with no indicator and no retry. The
        // minimum is that the drop is not silent - and `eprintln!` IS silence
        // in a release build, which has no console (logfile.rs's own doc). The
        // page-side gap detector the audit also asks for (T8) is not in this
        // change; see the PR's limits.
        logfile::log(&format!(
            "[jarvis] unable to push `{channel}` to `{label}`: {err}"
        ));
    }
}

/// Gives every HUD page the current base, if it holds a different one - and
/// never a token.
///
/// The page used to be given the pairing token here and in the bootstrap, so
/// any script running in it could call the whole API (apps security audit M2).
/// Now its requests go through `hud_proxy.rs`, which adds the token in Rust,
/// and the page is configured with an EMPTY token, on every page load and every
/// link change, so a token some earlier version or a browser session left in
/// the page is wiped too. The base is still set: the page builds its URLs from
/// it, and the bootstrap's `fetch` shim reads the path back out of them.
///
/// Applied to EVERY HUD page - the main HUD and each extra chat window
/// (`chat_windows.rs`) - because they are one page with one rule.
pub fn configure_hud(app: &AppHandle) {
    let base = commands::jarvis_base(app);
    let Ok(base) = serde_json::to_string(&base) else {
        return;
    };
    // `typeof` guards the reference rather than `window.JARVIS`, because a
    // top-level `const` is a global *lexical* binding and never a property of
    // `window`.
    let script = format!(
        "if (typeof JARVIS !== 'undefined' && JARVIS && typeof JARVIS.set === 'function' \
         && (JARVIS.base !== {base} || JARVIS.token !== '')) {{ \
         if (typeof JARVIS.forget === 'function') JARVIS.forget(); \
         JARVIS.set({base}, '', false); }}"
    );
    for label in hud_page_labels(app) {
        let Some(hud) = app.get_webview_window(&label) else {
            continue;
        };
        if let Err(err) = hud.eval(&script) {
            eprintln!("[jarvis] unable to configure the HUD page `{label}`: {err}");
        }
    }
}

// ---------------------------------------------------------------------------
// Global hotkeys
// ---------------------------------------------------------------------------

// The accelerators live in `hotkeys.rs` now, as data rather than as five
// struct fields: they are configurable, so the set has to be iterable and
// each one has to carry its own label and default for the Settings window to
// render. `Hotkeys::new()` was here, and it hard-coded them.

/// Reads the clipboard and hands its text to the quickbar.
#[cfg(desktop)]
fn ingest_clipboard(app: &AppHandle) {
    use tauri_plugin_clipboard_manager::ClipboardExt;

    match app.clipboard().read_text() {
        Ok(text) if !text.trim().is_empty() => {
            // Guard against someone copying a whole file into the bar.
            const MAX_CHARS: usize = 8_000;
            let payload: String = if text.chars().count() > MAX_CHARS {
                text.chars().take(MAX_CHARS).collect::<String>() + "\n…[truncated]"
            } else {
                text
            };
            if let Err(err) = windows::show_quickbar(app) {
                eprintln!("[jarvis] unable to show the quickbar: {err}");
            }
            emit_quickbar(app, events::CLIPBOARD_INJECT, payload);
        }
        Ok(_) => {
            commands::notify(app, "Atlas", "The clipboard holds no text to ingest.");
        }
        Err(err) => {
            commands::notify_failed(
                app,
                "Atlas",
                "The clipboard could not be read.",
                &err.to_string(),
                commands::Details::Log,
            );
        }
    }
}

/// The route lane last seen on a stream, mirrored into the widget's pill.
#[derive(Default)]
pub struct RouteState {
    pub lane: Mutex<Option<String>>,
}

/// Samples the machine every [`TELEMETRY_INTERVAL`] and pushes the result to the
/// widget, then flushes any geometry the user changed by dragging.
///
/// Sampling is skipped while the widget is hidden: nobody is reading the
/// numbers, and the GPU probe is a process spawn.
fn spawn_telemetry_loop(app: AppHandle) {
    tauri::async_runtime::spawn(async move {
        let mut system = telemetry_system();
        //: Which wake-up we are on, so the notification choices are re-read
        //: every `SYNC_EVERY` ticks rather than every three seconds (2026-10-09).
        let mut tick: u32 = 0;
        //: Wave B (2026-11-03): when this process started and whether the one
        //: "Personalize Atlas" offer has been considered. The offer waits
        //: `setup_offer::OFFER_AFTER` so it cannot race the HUD's first paint,
        //: and then gets exactly one look - not one per tick.
        let launched = std::time::Instant::now();
        let mut offer_considered = false;
        //: The last graphics card reading, and how many samples ago it was.
        let mut last_gpus: Vec<commands::GpuSample> = Vec::new();
        let mut since_gpu: Option<u32> = None;

        loop {
            tokio::time::sleep(TELEMETRY_INTERVAL).await;

            // A choice made on the PHONE has to reach the toasts without anyone
            // opening this PC's Settings window (notifications.rs,
            // `refresh_notification_prefs`). It rides this loop because the loop
            // already runs whether or not a window is open, and it is the lowest
            // -risk place to put it: one plain GET, nothing raised, nothing
            // written, and every failure leaves the choices already in force.
            // The interval is the loop's own, so this is at most ~30 s late -
            // and a change made HERE still applies at once, through
            // `set_notification_prefs`.
            tick = tick.wrapping_add(1);
            if tick.is_multiple_of(notifications::SYNC_EVERY) {
                notifications::refresh_notification_prefs(app.clone()).await;
                // The "Personalize Atlas" state on the same beat (Wave B):
                // one GET /api/setup, which drives the tray row and the toast.
                // A failure leaves the state as it was - and "not known" never
                // becomes an offer.
                setup_offer::refresh_setup_state(app.clone()).await;
            }

            // The one toast this launch may raise, and only once the app has
            // settled: `offer_once` itself checks the state, the owner's
            // switch, quiet hours, the 24 h dismissal window and the
            // one-per-launch flag. It answers whether the launch's one offer
            // is now SPENT, and that answer is the flag: a backend that was
            // not answering at the 60 s mark has not answered, so the look is
            // retried on the next beat instead of costing the launch its
            // reminder (audit 2026-11-03, bug 1).
            if !offer_considered && launched.elapsed() >= setup_offer::OFFER_AFTER {
                offer_considered = setup_offer::offer_once(app.clone());
            }

            // A drag is persisted even while the widget is collapsed or
            // hidden - and the same for the floating face. `flush` writes a
            // file, so both go to the blocking pool too. The notification
            // prefs ride along: their command writes through at once, so this
            // is only the belt to that pair of braces.
            {
                let handle = app.clone();
                if let Err(err) = tokio::task::spawn_blocking(move || {
                    handle.state::<windows::WidgetState>().flush(&handle);
                    handle.state::<windows::FloatingState>().flush(&handle);
                    handle
                        .state::<notifications::NotificationState>()
                        .flush(&handle);
                })
                .await
                {
                    eprintln!("[jarvis] widget/floating preference flush failed: {err}");
                }
            }

            if !windows::widget_is_visible(&app) {
                // A reading from before it was hidden is old news.
                since_gpu = None;
                continue;
            }
            let expanded = app.state::<windows::WidgetState>().snapshot().expanded;
            let reuse = if gpu_read_is_due(expanded, since_gpu) {
                since_gpu = Some(0);
                None
            } else {
                since_gpu = since_gpu.map(|n| n + 1);
                Some(last_gpus.clone())
            };

            let lane = app
                .state::<RouteState>()
                .lane
                .lock()
                .unwrap_or_else(|poisoned| poisoned.into_inner())
                .clone();

            // `sample_telemetry` spawns `nvidia-smi` and blocks on it, which on
            // a busy GPU is routinely hundreds of milliseconds and sometimes
            // seconds. Doing that on a tokio worker every three seconds steals
            // capacity from the SSE loop and every async command, so it goes to
            // the blocking pool. `System` moves in and back out again because
            // it is not `Sync`.
            let sampled = tokio::task::spawn_blocking(move || {
                let value = commands::sample_telemetry(&mut system, lane, reuse);
                (system, value)
            })
            .await;
            let sample = match sampled {
                Ok((returned, sample)) => {
                    system = returned;
                    last_gpus.clone_from(&sample.gpus);
                    sample
                }
                Err(err) => {
                    // The blocking task panicked or was cancelled; `system`
                    // went with it, so start a fresh one for the next tick.
                    eprintln!("[jarvis] telemetry sampling failed: {err}");
                    system = telemetry_system();
                    since_gpu = None;
                    continue;
                }
            };
            if let Err(err) = app.emit_to(WIDGET_LABEL, events::DESKTOP_TELEMETRY, sample) {
                eprintln!("[jarvis] unable to push telemetry: {err}");
            }
        }
    });
}

/// The sampler's `System`, loading only what `sample_telemetry` reads: CPU
/// usage and memory. `System::new_all()` also listed every process, disk,
/// network adapter and user at start-up and kept them for the session,
/// none of which the widget shows.
fn telemetry_system() -> sysinfo::System {
    use sysinfo::{CpuRefreshKind, MemoryRefreshKind, RefreshKind};
    sysinfo::System::new_with_specifics(
        RefreshKind::new()
            .with_cpu(CpuRefreshKind::new().with_cpu_usage())
            .with_memory(MemoryRefreshKind::everything()),
    )
}

/// Default note target for the quick-capture hotkey.
///
/// Logseq is the dev/agent journal and the one a keystroke-speed capture almost
/// always means; the Joplin vault is reached by typing `#joplin` instead.
pub const DEFAULT_NOTE_TARGET: &str = "logseq";

/// Summons the bar pre-armed for a note. The frontend fills in the prefix.
#[cfg(desktop)]
fn summon_quick_note(app: &AppHandle) {
    if let Err(err) = windows::show_quickbar(app) {
        eprintln!("[jarvis] unable to show the quickbar: {err}");
        return;
    }
    emit_quickbar(app, events::QUICK_NOTE_SUMMON, DEFAULT_NOTE_TARGET);
}

/// The bootstrap injected into the HUD webview before any of its own scripts.
/// See the file itself for what it does and why it has to run this early.
const HUD_BOOTSTRAP: &str = include_str!("hud_bootstrap.js");

/// The initialisation script one HUD page gets: the bootstrap, with the API
/// base filled in and - for an extra chat window - the conversation it opens.
///
/// One builder for both kinds of window (`build_hud_window` below and
/// `chat_windows.rs`) so the main HUD and every extra chat window can never
/// get different shell behaviour. The base is a value a user typed into a
/// settings field and it is spliced into JavaScript, so `serde_json` is what
/// makes that safe: a JSON string literal escapes quotes and backslashes.
/// No token: the page does not get one (apps security audit M2; hud_proxy.rs
/// makes its requests).
pub(crate) fn hud_page_script(base: &str, conversation: Option<&str>) -> String {
    let mut script = HUD_BOOTSTRAP.replace(
        "__JARVIS_BASE__",
        &serde_json::to_string(base).unwrap_or_else(|_| "\"\"".into()),
    );
    if let Some(conv) = conversation {
        // Serialised, so an id cannot break out of the literal. The bootstrap
        // reads this and the page's own History host opens that chat in this
        // window only (`chat_windows.rs`).
        script.push_str("\ntry { window.__jarvisConversation = ");
        script.push_str(&serde_json::to_string(conv).unwrap_or_else(|_| "\"\"".into()));
        script.push_str("; } catch (e) {}\n");
    }
    script.push_str("\ntry { window.__jarvisChatWindow = ");
    script.push_str(if conversation.is_some() {
        "true"
    } else {
        "false"
    });
    script.push_str("; } catch (e) {}\n");
    script
}

/// Creates the HUD window with its initialisation script.
///
/// Everything here mirrors what `tauri.conf.json` used to declare for the `hud`
/// label; the window moved into Rust only so it could carry the script, and the
/// capability file still addresses it by the same label.
/// Whether THIS process was started by a Deny click on a Windows toast.
///
/// Read from this process's own argv, the same string
/// `winrt_toast::deny_id_from_argv` looks for. Used only to decide whether a
/// window belongs on screen; the decision itself is sent by
/// `winrt_toast::decide_denied_at_startup`, which reads the same argv again
/// rather than sharing state with this - two cheap reads of a fixed string
/// are simpler than threading a flag through `setup`.
#[cfg(windows)]
fn launched_by_deny() -> bool {
    let argv: Vec<String> = std::env::args().collect();
    // A Snooze on a timer's or reminder's toast (2026-09-25) is the same kind
    // of launch: it answers from the toast and puts no window up.
    winrt_toast::deny_id_from_argv(&argv).is_some()
        || winrt_toast::snooze_id_from_argv(&argv).is_some()
        // And a Stop on a ringing toast (the owner's report of 2026-10-11):
        // it answers nothing, so it must put no window up either.
        || winrt_toast::stop_id_from_argv(&argv).is_some()
}

/// Always false off Windows: no toast, no Deny action, no such launch.
#[cfg(not(windows))]
fn launched_by_deny() -> bool {
    false
}

fn build_hud_window(app: &AppHandle) -> Result<(), String> {
    // A window with this label already exists. `setup` runs once, so in normal
    // operation this cannot happen — but Tauri creates every window declared in
    // `tauri.conf.json` *before* `setup` runs, so re-adding a `hud` entry there
    // would silently win this race and the bootstrap below would never inject:
    // no API base, no token, no EventSource shim, and the page left to open its
    // own stream with the token in the URL.
    //
    // That is exactly what used to happen, because a stale generated copy of
    // the config declared one. The config now lives in one tracked place, and
    // this says so out loud rather than returning quietly if it ever recurs.
    if app.get_webview_window(HUD_LABEL).is_some() {
        let message = format!(
            "a window labelled `{HUD_LABEL}` already exists, so the HUD bootstrap \
             was not injected. Remove the `{HUD_LABEL}` entry from tauri.conf.json \
             — this window is built in Rust because it needs an initialisation script."
        );
        eprintln!("[jarvis] {message}");
        commands::notify_failed(
            app,
            "Atlas — HUD misconfigured",
            "The HUD window could not start.",
            &message,
            commands::Details::Log,
        );
        return Err(message);
    }

    let base = commands::jarvis_base(app);
    // `serde_json` is what makes this safe: the base is a value a user typed
    // into a settings field, and it is spliced into JavaScript. Serialising
    // it as a JSON string literal is exactly the escaping that needs, quotes
    // and backslashes included. No token: the page does not get one (apps
    // security audit M2; hud_proxy.rs makes its requests). The one builder is
    // `hud_page_script`, shared with every extra chat window (chat_windows.rs).
    let script = hud_page_script(&base, None);

    // Started by hand, the HUD is what you came for, so it opens focused.
    // Started by Windows at login it must not: a 1280x820 window taking focus
    // while the desktop is still painting is the single most obnoxious thing a
    // startup program can do, and it would arrive over whatever the person
    // actually opened. Hidden, not skipped - it is fully built and warm, and
    // the tray's "Show the HUD window" or the hotkey brings it up instantly.
    let at_login = autostart::launched_at_login();
    // A Deny clicked on a toast while Atlas was closed is the OTHER launch
    // that must not put a window on screen. `docs/ARCHITECTURE.md` rule 2 is
    // "Deny may be a notification action. Approve may not... Approving means
    // opening the app" - so a Deny that opens the app has paid Approve's
    // price. Answering it at startup (winrt_toast::decide_denied_at_startup)
    // fixed the half where nothing happened at all; without this line the
    // other half stood, and the doc over there said otherwise.
    //
    // Hidden, exactly as for a login start: fully built and warm, reachable
    // from the tray or the hotkey the moment the owner does want it.
    let hidden = at_login || launched_by_deny();
    // App lock on: a restart starts locked (lock.rs), and the HUD is covered
    // (apps security audit M3), so it is built hidden and shown through the
    // lock below - Windows Hello first. Not at login or on a Deny launch,
    // where it stays hidden anyway.
    let lock_first = !hidden && lock::current(app).app_lock;

    // Built hidden in every case, then put back where the owner left it
    // (window_memory.rs), then shown if it should be: a window built visible
    // would flash up centred and then jump. Hidden ones get their size and
    // place now and their maximise when they are shown - maximising is what
    // would otherwise show them, before Windows Hello.
    let show_now = !hidden && !lock_first;
    let hud = tauri::WebviewWindowBuilder::new(
        app,
        HUD_LABEL,
        tauri::WebviewUrl::App("jarvis_hud.html".into()),
    )
    .title("Atlas")
    .inner_size(1280.0, 820.0)
    .min_inner_size(960.0, 640.0)
    .center()
    .decorations(true)
    .transparent(false)
    .always_on_top(false)
    .skip_taskbar(false)
    .resizable(true)
    .visible(false)
    .focused(false)
    .shadow(true)
    .theme(Some(tauri::Theme::Dark))
    // A FILE DROPPED ON THE CHAT (JARVIS-API.md section 163). Tauri's own
    // drag-drop handler REPLACES WebView2's on Windows, so while it is on the
    // page's `drop` listener never receives `dataTransfer.files`: the gesture
    // worked in a browser and silently did nothing in the packaged window.
    // Nothing in Rust listens for `tauri://drag-drop`; the page handles the
    // drop itself, so every window that loads jarvis_hud.html turns it off.
    .disable_drag_drop_handler()
    .initialization_script(&script)
    .build()
    .map_err(|e| format!("{e}"))?;

    window_memory::restore(&hud, show_now);
    if show_now {
        let _ = hud.show();
        let _ = hud.set_focus();
    }

    if lock_first {
        if let Err(err) = windows::show_hud(app) {
            eprintln!("[jarvis] the HUD could not be shown through the lock: {err}");
        }
    }

    logfile::log(&format!(
        "[jarvis] HUD window created for {base}{}",
        if lock_first {
            " (hidden until Windows Hello: App lock is on)"
        } else if at_login {
            " (hidden: started at login)"
        } else if hidden {
            " (hidden: launched by a notification Deny, which must not open the app)"
        } else {
            ""
        }
    ));
    Ok(())
}

// ---------------------------------------------------------------------------
// Entry point
// ---------------------------------------------------------------------------

/// Builds and runs the Tauri application. Blocks until the process exits.
/// The last set of refused hotkeys the toast was raised for.
#[cfg(desktop)]
const HOTKEYS_ANNOUNCED: &str = "hotkeys.announced_refused";

/// The one toast about hotkeys another application owns. `refused` is
/// `(action id, "keys (label)")` for every key the first bind was refused;
/// `summon_bound` drops the summon key when a retry got it.
///
/// A refused hotkey used to be reported by `eprintln!` alone, and release
/// builds set `windows_subsystem = "windows"`, so there is no stderr for it to
/// reach: the app looked like a failed install. The toast names the
/// combinations and where to change them. It is raised once per set of keys,
/// not at every start: Settings keeps showing the refusal.
#[cfg(desktop)]
fn tell_refused_hotkeys(app: &tauri::AppHandle, refused: &[(String, String)], summon_bound: bool) {
    let left: Vec<&str> = refused
        .iter()
        .filter(|(id, _)| !(summon_bound && id == hotkeys::SUMMON_ID))
        .map(|(_, words)| words.as_str())
        .collect();
    if left.is_empty() {
        commands::forget_said(app, HOTKEYS_ANNOUNCED);
        return;
    }
    let list = left.join(", ");
    let body = format!(
        "{list} could not be registered — another application owns {}. Change them in \
         Settings, or use the tray icon, which reaches everything.",
        if left.len() == 1 { "it" } else { "them" }
    );
    commands::notify_once(
        app,
        HOTKEYS_ANNOUNCED,
        &list,
        "Atlas Desktop: hotkeys in use",
        &body,
    );
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    // First, before any thread exists: an app started by an update can be
    // missing the owner's Windows settings (env_repair.rs).
    let restored = env_repair::restore();
    if restored > 0 {
        logfile::log(&format!(
            "[jarvis] put back {restored} Windows settings this app was started without"
        ));
    }
    // Feasibility I99: before anything else can panic, so a panic during
    // setup (single-instance handling, plugin registration, window
    // creation - all of it, above) leaves a note behind too. Never changes
    // what a panic does; see crash_notes.rs's own doc comment.
    crash_notes::install_panic_hook();
    #[cfg(windows)]
    if !autostart::restart_after_a_crash() {
        logfile::log("[jarvis] Windows will not restart this app after a crash");
    }

    // The plugin below runs a second copy when the first holds its lock but has
    // no window yet (or no longer). See instance_guard.rs.
    let context = tauri::generate_context!();
    #[cfg(windows)]
    let Some(starting) = instance_guard::enter(&context.config().identifier) else {
        eprintln!("[jarvis] another copy is running and did not answer; not starting a second");
        return;
    };

    let mut builder = tauri::Builder::default();

    // Build order step 3. Registered before anything else so a second launch
    // is intercepted as early as possible: it raises the running window rather
    // than standing up a second app against the same backend and the same
    // SQLite approval queue.
    #[cfg(desktop)]
    {
        builder = builder.plugin(tauri_plugin_single_instance::init(|app, _argv, _cwd| {
            // A click on a toast's BODY, or its Open action (2026-11-13): the
            // one activation that ASKS for the window, so it is answered here
            // rather than folded into "an ordinary second launch" below. For
            // an approval the marker carries the card's id, and opening it
            // goes through the same command Settings' "Open the card" button
            // calls. Answered FIRST because it is the only one of these that
            // wants a window on screen.
            #[cfg(windows)]
            if let Some(request) = winrt_toast::open_request_from_argv(&_argv) {
                logfile::log("[jarvis] a notification click asked for Atlas");
                winrt_toast::open_from_toast(app, &request);
                return;
            }
            // A Deny click's own relaunch, not an ordinary second launch -
            // see winrt_toast.rs's own doc for why this is the argv shape a
            // toast action produces. Answered and left alone: raising the
            // window here would turn a notification-only Deny into exactly
            // the "opening the app" cost docs/ARCHITECTURE.md's rule 2
            // reserves for Approve.
            #[cfg(windows)]
            if let Some(id) = winrt_toast::deny_id_from_argv(&_argv) {
                logfile::log(&format!(
                    "[jarvis] Deny reached from a notification relaunch: {id}"
                ));
                winrt_toast::decide_denied_detached(app, id);
                return;
            }
            // A Snooze on a toast for a timer, alarm or reminder that went
            // off (brain/schedule.rs toast_fired): the same shape - answered
            // from the toast, no window.
            #[cfg(windows)]
            if let Some(id) = winrt_toast::snooze_id_from_argv(&_argv) {
                logfile::log(&format!(
                    "[jarvis] Snooze reached from a notification relaunch: {id}"
                ));
                winrt_toast::snooze_detached(app, id);
                return;
            }
            // A Stop on a ringing toast (2026-10-11): this one answers
            // nothing at all, so it does not even need the event stream - it
            // takes that one notification away and stops there.
            #[cfg(windows)]
            if let Some(id) = winrt_toast::stop_id_from_argv(&_argv) {
                winrt_toast::stop_detached(id);
                return;
            }
            logfile::log("[jarvis] second launch folded into the running instance");
            // Through the app lock, like every other way to the HUD (apps
            // security audit M3): with it on, Windows Hello is asked first.
            if let Err(err) = windows::show_hud(app) {
                eprintln!("[jarvis] second launch: HUD unavailable: {err}");
            }
        }));
    }

    builder = builder
        .plugin(tauri_plugin_clipboard_manager::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_store::Builder::new().build())
        // Brain, Settings, Faces and the HUD open where they were left - size,
        // place and maximised only, never visibility (window_memory.rs).
        .plugin(window_memory::plugin())
        // Registering this is not optional and its absence was invisible:
        // `UpdaterExt::updater_builder` resolves `state::<UpdaterState>()`,
        // which PANICS when the type was never managed. The empty `pubkey` in
        // tauri.conf.json masks it today, because `update.rs::configured()`
        // short-circuits every path before it can be reached — so the first
        // thing that would have happened after pasting in a real signing key
        // is an abort with `panic = "abort"` and no stderr to print it to.
        .plugin(tauri_plugin_updater::Builder::new().build())
        .manage(ChatState::default())
        .manage(stream::StreamState::default())
        .manage(sidecar::SupervisorState::default())
        .manage(sidecar::WatchdogState::default())
        .manage(tray::TrayHandles::default())
        .manage(tray::Painted::default())
        .manage(tray::TrayFlashGovernor::default())
        .manage(windows::WidgetState::default())
        .manage(windows::FloatingState::default())
        // The owner's notification switches and quiet hours (notifications.rs).
        // Registered here with every other managed type, not inside setup: a
        // poster on the event stream reads it, and `state` PANICS on a type
        // that was never managed.
        .manage(notifications::NotificationState::default())
        // Wave B (2026-11-03): how far the "Personalize Atlas" quiz has got,
        // plus the once-per-launch offer flag. Registered with every other
        // managed type for the same reason: the telemetry loop, the tray row
        // and the HUD's dismiss command all read it, and `state` PANICS on a
        // type that was never managed.
        .manage(setup_offer::SetupOfferState::default())
        .manage(window_memory::PendingMaximize::default())
        // The extra chat windows' conversation -> label map (chat_windows.rs).
        // Managed here like every other state: a command that reads it would
        // PANIC on a type that was never managed.
        .manage(chat_windows::ChatWindows::default())
        // The last version handshake this process ran (backend_self.rs), so
        // Settings can open on the answer the start-up read already has.
        .manage(backend_self::LastSync::default())
        .manage(RouteState::default())
        // Registered here with every other managed type, not inside setup: the
        // shortcut handler reads it and would panic on an unregistered state
        // if a fallible call above it ever returned early.
        .manage(hotkeys::HotkeyState::default())
        // R6 (2026-10-21): the live Alt+Space verdict + retry count,
        // shared by startup, the retry watcher and the Settings page.
        .manage(hotkeys::AltSpaceState::default())
        .manage(update::UpdateState::default())
        .manage(appearance::AppearanceState::default())
        .manage(system_theme::AppliedTheme::default())
        .manage(voice::VoiceCaptureState::default())
        .manage(voice::AutoListenState::default())
        // Talk-to-type: the hotkey's microphone and typing (talk_type.rs).
        .manage(talk_type::TalkTypeState::default())
        // Settings' voice recordings, held in memory until sent (voice_training.rs).
        .manage(voice_training::SampleState::default())
        // Windows Hello: when the owner was last here, and whether the
        // Brain's private lists are shown (lock.rs).
        .manage(lock::LockState::default())
        // Clipboard history (Pillar 14B): the opt-in, RAM-only ring and the
        // clipboard sequence it last acted on. Registered here with every
        // other managed type - the watcher and the drawer's commands read it,
        // and `state` panics on a type that was never managed.
        .manage(clipboard_time_machine::TimeMachineState::default())
        // The HUD's own chat stream, apart from the Atlas bar's (hud_proxy.rs).
        .manage(hud_proxy::HudChatState::default())
        .manage(hud_proxy::SideChatState::default())
        // Every window's focus changes reach the app lock: an Atlas bar,
        // Brain or Settings window focused again after the owner was away is
        // hidden and asks Windows Hello (lock.rs `on_window_event`).
        .on_window_event(lock::on_window_event)
        .invoke_handler(tauri::generate_handler![
            // Eight commands used to be registered here with no caller in any
            // window: capture_screen, is_quickbar_pinned, notify_user,
            // quit_app, read_clipboard, show_quickbar, toggle_hud and
            // toggle_widget. The tray and the hotkeys call the `windows::`
            // functions directly, not these wrappers. Registered IPC is
            // reachable from every page — `quit_app` in particular let any
            // script terminate the app — so unused surface is cost without
            // benefit. The command bodies remain in commands.rs for the paths
            // that will want them; they are simply not exposed until then.
            commands::stream_chat,
            commands::temporary_chat_available,
            commands::private_chat_available,
            commands::cancel_chat,
            commands::decide_approval,
            commands::notify_user,
            // Settings -> Notifications: the owner's per-kind switches and his
            // quiet-hours window, pushed here by notifications-prefs.js - the
            // one place the page keeps them - so the posters in Rust can
            // honour them. Until this command existed those switches were
            // written to localStorage and read by nothing that posts a toast,
            // so a kind switched off still notified (notifications.rs).
            // Settings window only.
            notifications::set_notification_prefs,
            // The HUD page's requests, made in Rust so the page holds no
            // token (apps security audit M2; hud_proxy.rs).
            hud_proxy::hud_get,
            hud_proxy::hud_chat,
            hud_proxy::hud_chat_cancel,
            hud_proxy::side_chat,
            hud_proxy::side_chat_cancel,
            hud_proxy::hud_ui_command_answer,
            // Taking the owner where Atlas said it would (2026-11-03). The
            // route-field path and a `ui.navigate` event both land in
            // `hud_nav::dispatch`, so the areas the app can honestly open are
            // ONE table: a plain "the desktop has no such screen" sentence is
            // drawn when it cannot. Navigation only - no setting, no card.
            hud_nav::open_jarvis_area,
            // More than one conversation window at once (2026-11-03, the
            // owner's ask). The second command focuses the window already
            // showing that conversation instead of opening a second copy.
            chat_windows::new_chat_window,
            chat_windows::open_conversation_window,
            // What this executable is and what the backend says it is
            // (backend_self.rs). A read of ONE route, no update, no write.
            backend_self::shell_version_sync,
            // The HUD Reminders tab's writes (2026-10-21, the owner's
            // request): add ONE item or change ONE job, on the same backend
            // routes the Brain uses, held on a stale link. HUD window only.
            hud_schedule::hud_schedule_add,
            hud_schedule::hud_schedule_act,
            // The HUD calendar's writes (2026-10-29, the owner's desktop HUD
            // request): add ONE local event, or change/delete ONE event, on the
            // backend contract's own two routes, held on a stale link. There is
            // no delete-all and no list form. HUD window only.
            hud_calendar::hud_calendar_add,
            hud_calendar::hud_calendar_act,
            // The HUD History sidebar's one write (2026-10-27, the owner's
            // request: "pinnable chats, project organization by chat"):
            // pin/unpin ONE chat, file ONE chat under a tag, or delete ONE
            // chat - the three routes the Brain's History tab already uses.
            // It lives with those commands (brain/history.rs) so the bodies,
            // the id check and the two guards are the same ones; the page's
            // own POST is still refused by hud_bootstrap.js, and nothing here
            // raises a card or loosens a rule. HUD window only.
            brain::history::hud_history_act,
            // Pinned messages (the owner's ask of 2026-12-15; JARVIS-API
            // section 18.8): the HUD's answer menu pins or unpins THE ANSWER
            // ON SCREEN, by its words. No card; hidden lists and a stale link
            // refuse it, like hud_history_act. HUD window only.
            brain::history::hud_message_pin,
            // The HUD History sidebar's Export (2026-11-15, the owner: "i
            // also want an export and copy button on the sub menu of each
            // individual chat"). The transcript is the page's own read, so
            // this command makes NO network request: it writes ONE Markdown
            // file inside the owner's Downloads folder, numbers a repeated
            // export instead of overwriting, and answers with the full path.
            // The page names a bare file name and the text, never a path. No
            // card, no new route. HUD window only.
            brain::history::hud_history_export,
            // A reminder's own action (2026-10-27, the owner's request): the
            // Open button on a reminder that went off. The id ONLY - never a
            // URL or a path from the page - so the PC reads the target back
            // from its own answer (`GET /api/schedule?id=`) and checks it again
            // at the moment of the tap. It opens nothing by itself.
            reminder_open::open_reminder_target,
            // The HUD owner-secret hand-off card (2026-10-26): fill or cancel
            // ONE card with the token added in Rust. The page holds none and
            // its own POSTs stay refused; hud_proxy.rs still owns the read.
            hud_secret_handoff::hud_secret_handoff_fill,
            hud_secret_handoff::hud_secret_handoff_cancel,
            // The connect-account card (2026-10-28): save its values, or cancel
            // it, with the token added in Rust. The values go straight into
            // Windows Credential Manager on this PC; the page holds neither the
            // token nor any place to keep a value.
            hud_secret_handoff::hud_connect_account_save,
            hud_secret_handoff::hud_connect_account_cancel,
            // App lock and the widget (apps security audit M3).
            commands::get_app_lock,
            // The two lock switches, for the faces' fact nod (face-moments.js).
            commands::get_lock_flags,
            commands::open_approval_in_quickbar,
            // The five `jarvis-link.js` has invoked since before they
            // existed. Without these lines every task-control button and the
            // approval note failed at the Tauri boundary, which reads to the
            // user as the button doing nothing.
            commands::pause_task,
            commands::resume_task,
            commands::stop_task,
            // "Atlas is working on your screen, 0:42 - Stop" (screen_work.rs):
            // the widget's line, and its Stop, which is the hotkey's.
            screen_work::screen_work,
            screen_work::stop_everything,
            commands::inject_task_note,
            commands::amend_approval,
            commands::set_route_lane,
            stream::get_link_state,
            stream::get_pending_approvals,
            stream::refresh_link,
            attention::get_digest,
            brain::brain_read,
            brain::brain_cancel_job,
            // Long Fuse's way in and the way out of a parked grant (2026-10-30,
            // jobs-routes.patch): start ONE job from the owner's words, and
            // answer ONE grant for ONE job. Neither approves beyond the one
            // question it names, and neither can widen a frozen capability set.
            brain::brain_create_job,
            brain::brain_answer_job,
            brain::brain_task_act,
            brain::brain_cancel_hold,
            brain::brain_watch_add,
            brain::brain_watch_remove,
            brain::brain_watch_seen,
            brain::brain_remove_skill,
            brain::brain_memory_decide,
            brain::brain_memory_forget,
            brain::brain_memory_erase,
            brain::brain_memory_edit,
            brain::brain_memory_learning,
            brain::brain_memory_sleep_time,
            brain::brain_memory_keep_both,
            brain::brain_memory_export,
            brain::brain_memory_as_of,
            brain::auto_learn::brain_memory_learning_status,
            brain::auto_learn::brain_memory_auto_list,
            brain::auto_learn::brain_memory_learning_auto,
            brain::auto_learn::brain_memory_learning_sensitive,
            brain::auto_learn::brain_memory_learning_paraphrase,
            // 2026-11-09: the ONE learning-fault banner's "Retry now". It
            // re-runs the PC's own batch check; it approves and saves nothing.
            brain::auto_learn::brain_memory_fault_retry,
            brain::auto_learn::brain_memory_saved_unseen,
            brain::profile::brain_memory_profile,
            brain::profile::brain_memory_pin,
            brain::feedback::brain_memory_feedback,
            brain::about::brain_about,
            brain::about::brain_about_act,
            brain::shared::brain_memory_shared,
            brain::shared::brain_memory_share,
            brain::schedule::brain_schedule,
            brain::schedule::brain_schedule_upcoming,
            brain::schedule::brain_schedule_act,
            brain::schedule::brain_schedule_add_todo,
            brain::schedule::brain_help_with_todo,
            brain::schedule::brain_schedule_add_standby,
            brain::schedule::brain_schedule_add_today,
            brain::schedule::brain_schedule_set_unspoken,
            brain::widgets::brain_widgets,
            brain::widgets::brain_widgets_draft,
            brain::widgets::brain_widgets_add,
            brain::widgets::brain_widgets_discard,
            brain::widgets::brain_widgets_delete,
            brain::widgets::widget_board,
            brain::widgets::widget_board_action,
            brain::schedule::brain_schedule_clear_list,
            brain::goals::brain_goals,
            brain::goals::brain_goals_create,
            brain::goals::brain_goals_accept,
            brain::goals::brain_goals_step,
            brain::goals::brain_goals_stop,
            brain::life_log::brain_habits,
            brain::life_log::brain_habits_create,
            brain::life_log::brain_habits_tick,
            brain::life_log::brain_habit_days,
            brain::life_log::widget_habits,
            brain::life_log::widget_habit_done,
            brain::life_log::brain_habits_untick,
            brain::life_log::brain_habits_stop,
            brain::life_log::brain_mood,
            brain::life_log::brain_mood_set,
            brain::life_log::brain_mood_clear,
            brain::life_log::brain_trackers,
            brain::life_log::brain_trackers_act,
            brain::workout::brain_workout,
            brain::workout::brain_workout_save,
            brain::workout::brain_workout_clear,
            brain::workout::brain_workout_log,
            brain::workout::brain_workout_log_add,
            brain::workout::brain_workout_log_delete,
            brain::workout::brain_workout_progress,
            brain::workout::brain_workout_ideas,
            day_counters::get_day_counters,
            day_counters::day_counters_change,
            modes::get_modes,
            modes::modes_change,
            brain::progress::brain_progress_activity,
            brain::progress::brain_progress_balance,
            brain::progress::brain_progress_balance_save,
            // "Ask for a picture, and keep it" (JARVIS-API section 129). A
            // picture is a new file in a folder on this PC, drawn by a program
            // on this PC, from words the owner typed, so drawing one raises NO
            // approval card - the same shape as a timer or a note. Changing
            // where they are kept, or which program draws them, is refused by
            // the backend unless the request came from this PC.
            brain::pictures::brain_pictures,
            brain::pictures::brain_pictures_file,
            brain::pictures::brain_pictures_make,
            brain::pictures::brain_pictures_settings,
            brain::pictures::choose_pictures_folder,
            brain::guardian::guardian_diff,
            brain::guardian::guardian_restore,
            brain::people::people_dossier,
            brain::quiz::brain_quiz_start,
            brain::quiz::brain_quiz_get,
            brain::quiz::brain_quiz_answer,
            brain::quiz::brain_quiz_finish,
            brain::quiz::brain_quiz_stop,
            brain::quiz_cloud::brain_quiz_cloud_info,
            brain::quiz_cloud::brain_quiz_cloud_start,
            brain::quiz_cloud::brain_quiz_cloud_get,
            brain::quiz_cloud::brain_quiz_cloud_cancel,
            brain::youtube::brain_youtube_info,
            brain::youtube::brain_youtube_start,
            brain::youtube::brain_youtube_get,
            brain::youtube::brain_youtube_cancel,
            brain::watch_along::watch_along_get,
            brain::watch_along::watch_along_do,
            brain::retirement::brain_retirement_defaults,
            brain::retirement::brain_retirement_run,
            brain::decks::brain_decks,
            brain::decks::brain_decks_create,
            brain::decks::brain_decks_settings,
            brain::decks::brain_decks_act,
            brain::decks::brain_decks_cards,
            brain::decks::brain_decks_card_act,
            brain::decks::brain_review,
            brain::decks::brain_review_reveal,
            brain::decks::brain_review_rate,
            brain::decks::brain_review_more,
            brain::topics::brain_topics,
            brain::topics::brain_topics_edit,
            brain::topics::brain_topics_mode,
            brain::topics::brain_topics_file,
            brain::topics::brain_topics_settings,
            brain::topics::brain_topics_preview,
            brain::topics::brain_topics_review,
            brain::topics::brain_topics_hidden,
            brain::photo_reminder::photo_scan,
            brain::photo_reminder::photo_add_reminder,
            brain::offers::offers_pause,
            brain::offers::offers_claim,
            brain::offers::offers_status,
            brain::offers::set_offers,
            brain::promise::promise_offer,
            brain::promise::promise_remind,
            brain::promise::promise_not_now,
            brain::promise::promise_status,
            brain::promise::set_promise_offers,
            brain::loose_ends::get_loose_ends,
            brain::loose_ends::change_loose_ends,
            brain::history_import::history_import_status,
            brain::history_import::history_import_start,
            brain::history_import::history_import_cancel,
            brain::focus::focus_status,
            brain::focus::focus_start,
            brain::focus::focus_act,
            brain::chatbot::chatbot_status,
            brain::chatbot::chatbot_start,
            brain::chatbot::chatbot_limits,
            brain::chatbot::chatbot_stop,
            brain::chatbot::chatbot_pause,
            brain::chatbot::chatbot_resume,
            brain::chatbot::chatbot_compare_start,
            brain::chatbot::chatbot_compare_stop,
            brain::support::support_status,
            brain::support::support_start,
            brain::support::support_stop,
            brain::support::support_takeover,
            brain::support::support_answer,
            brain::support::support_export,
            brain::briefing::brain_briefing,
            brain::briefing::brain_briefing_now,
            brain::briefing::get_briefing_setup,
            brain::briefing::set_briefing,
            brain::briefing::stop_briefing,
            brain::briefing::set_briefing_senders,
            brain::used::memory_used,
            brain::sources::chat_sources,
            brain::history::brain_history_list,
            brain::history::brain_history_open,
            brain::history::brain_history_search,
            brain::history::brain_history_tags,
            brain::history::brain_history_tags_edit,
            brain::history::brain_history_tag,
            brain::history::brain_history_mark,
            // Pinned messages (2026-12-15, section 18.8): the one list of
            // every pin, and pin/unpin ONE message. Brain only.
            brain::history::brain_message_pins,
            brain::history::brain_message_pin,
            brain::history::brain_history_tag_suggest,
            brain::history::brain_history_fork,
            brain::history::brain_branch,
            brain::history::brain_merge_back,
            brain::history::brain_unmerge_back,
            brain::history::brain_continue_chat,
            brain::history::brain_fact_chat,
            brain::history::chat_continue_open,
            brain::history::chat_thread_hidden,
            brain::fact_history::brain_fact_history,
            brain::conversation_facts::brain_conversation_facts,
            brain::history::brain_history_delete,
            brain::history::chat_delete_state,
            // Puts ONE chat away, or brings it back (the owner's ask of
            // 2026-10-29: "make sure i can archive and delete chats"). It is
            // reversible, raises no card and asks no question; the archived
            // list is a read (`brain_history_list` with `archived`), and the
            // HUD's own History write reaches the same body builder.
            brain::history::brain_history_archive,
            brain::history::brain_history_settings,
            brain::projects::projects_read,
            brain::projects::projects_write,
            brain::projects::projects_choose_folder,
            brain::forget_range::forget_range_read,
            brain::forget_range::forget_range_write,
            brain::inbox_tidy::inbox_tidy_read,
            brain::inbox_tidy::inbox_tidy_undo,
            brain::undo_change::undo_change_read,
            brain::undo_change::undo_change_undo,
            brain::form_review::form_review_picture,
            brain::brain_model,
            // The model advisor (2026-10-28): a lookup, a local benchmark and two
            // questions about preset changes. It downloads nothing and applies
            // nothing - those are the two carded commands above and below.
            brain::brain_model_recommend,
            // The benchmark choices box (2026-12-16): one sentence into the chat
            // box. Sends nothing.
            brain::brain_bench_in_chat,
            brain::brain_ask_about_update,
            attention::mark_digest_seen,
            attention::set_attention_muted,
            attention::set_attention_limits,
            sidecar::supervisor_status,
            sidecar::set_supervision,
            sidecar::start_backend,
            sidecar::stop_backend,
            crash_notes::crash_notes,
            logfile::backend_log_tail,
            pyfind::find_python,
            commands::get_theme,
            commands::set_theme,
            commands::get_theme_prefs,
            commands::set_theme_follow_system,
            commands::open_faces,
            // The desktop HUD's saved layout (H1 of the editable-HUD design,
            // 2026-10-21): the same appearance-class settings store the theme
            // uses. The Settings picker writes; the HUD bootstrap only reads.
            hud_layout::get_hud_layout,
            hud_layout::set_hud_layout,
            hud_layout::open_hud_edit,
            // "Everything Atlas can do" (2026-10-08): the whole feature set,
            // read-only, opened from Settings and the tray.
            commands::open_features,
            commands::make_in_chat,
            lab::lab_results,
            lab::lab_set_result,
            // The Story desk (stories.rs): one window for a family's recordings
            // and pages. Only that window holds the first three.
            share_copy::share_copy_preview,
            share_copy::share_copy_replies,
            share_copy::share_copy_reply_add,
            share_copy::share_copy_reply_delete,
            share_copy::share_copy_save,
            share_copy::share_copy_attach,
            stories::stories_get,
            stories::stories_do,
            stories::stories_family,
            stories::stories_close,
            stories::open_stories,
            // View copy (view_copy.rs): the Brain's own card.
            view_copy::view_copy_get,
            view_copy::view_copy_do,
            my_lists::my_lists_get,
            my_lists::my_lists_do,
            // Spelling and grammar on the Story desk, checked inside this app.
            story_grammar::story_grammar,
            commands::mark_answer,
            commands::react_answer,
            // Wave 10 (Q2.1): the saved why and correction on one answer, read
            // back through the same shell family as the mark itself, so the
            // HUD can re-show them when an answer's menu is re-opened.
            commands::get_feedback_mark,
            // "Save this question as a test?" (2026-12-08): the owner's yes on an
            // answer already marked wrong; the PC keeps a draft, never memory.
            commands::save_test_draft,
            // Re-opening the walkthrough on demand, from Settings (the owner,
            // 2026-10-10). It reads and writes no marker: the automatic
            // first-run show below is unchanged.
            commands::replay_onboarding,
            commands::finish_onboarding,
            commands::get_api_settings,
            commands::set_api_settings,
            commands::reveal_pairing_token,
            // Settings -> Connection: "Show a QR code for my phone's browser"
            // (2026-11-13). ONE argument-less command: it reads the bind
            // address, the port and (when the sign-in half exists) the token
            // in Rust, and returns the finished SVG plus the address WITHOUT
            // the sign-in part. Callable from the settings window and the HUD
            // (`settings-surface` / `hud-browser-qr` in surfaces.toml), because
            // the HUD page will call the same command later.
            browser_qr::browser_qr,
            commands::get_second_card,
            commands::set_second_card,
            commands::set_third_card,
            commands::set_chat_card,
            commands::set_second_card_suggest,
            commands::get_backend_capabilities,
            commands::get_big_model,
            commands::set_big_model,
            hardware::get_hardware,
            hardware::apply_hardware,
            hardware::hardware_step,
            hardware::measure_hardware,
            hardware::get_pc_help,
            focus_presets::get_focus_presets,
            focus_presets::apply_focus_preset,
            // The HUD Presets menu's escalate switch (2026-10-27): ONE
            // boolean, `POST /api/work/cloud-escalate`. The page holds no
            // token, so it calls this instead of posting; the PC raises its ONE
            // card for ON and decides, and OFF is instant.
            focus_presets::hud_cloud_escalate,
            // Cloud help by kind and "yes for this session" (2026-12-19,
            // backend/jarvis_cloud_kinds.py): the HUD Presets menu reads and
            // changes ONE kind at a time (the PC raises its ONE card for more
            // cloud, less is instant), and the HUD and the quickbar send the
            // owner's session yes on a cloud offer. One route each.
            cloud_kinds::hud_cloud_kinds,
            cloud_kinds::hud_cloud_kind,
            cloud_kinds::cloud_session_yes,
            // The Settings page's "Startup preset" row (2026-11-22): ONE preset
            // id, `POST /api/work/startup-preset`, empty to clear it. Setting one
            // is a standing change to what this PC does on its own every time it
            // starts, so the PC raises its ONE card; clearing is instant. Its own
            // narrow command - no page and no caller gets a general "post any
            // route" door - and granted to the Settings window only.
            focus_presets::set_startup_preset,
            tutorials::get_tutorials,
            tutorials::mark_tutorial,
            tutorials::get_faq,
            // "What's new in Atlas" (Task-50, Wave 12): the generated
            // recent-changes module's own bullets, read by the Brain's
            // Tutorials tab. A read of the project's own record; nothing here
            // writes or approves.
            tutorials::get_recent_changes,
            web_search::get_web_search,
            web_search::set_web_search,
            web_search::test_web_search,
            web_search::save_search_key,
            web_search::forget_search_key,
            account_secrets::get_account_secrets,
            account_secrets::save_account_secret,
            account_secrets::forget_account_secret,
            // The six chatbot API services' keys (docs/ACCOUNT-KEYS-DESIGN.md
            // steps 1-2, 2026-10-06): each written straight into Credential
            // Manager on this PC, under the name the Python side builds -
            // never sent over HTTP, never to the phone, never shown again.
            // Settings window only - rule 3.
            account_secrets::get_chatbot_api_keys,
            account_secrets::save_chatbot_api_key,
            account_secrets::forget_chatbot_api_key,
            // The monthly money limits and the price list of those same six
            // services (docs/ACCOUNT-KEYS-DESIGN.md steps 3-5, 2026-10-06): a
            // key with no limit leaves the service unusable, so the two were
            // built together. A RAISE is one approval card plus Windows Hello,
            // decided by the backend; a lowering, a removal and a price
            // correction need no card. Every write is held on a stale link.
            // Settings window only.
            chatbot_money::chatbot_money,
            chatbot_money::set_chatbot_money,
            account_addresses::get_account_addresses,
            account_addresses::save_account_address,
            reach::get_reach,
            limits::get_limits,
            limits::set_limit,
            asks_first::get_asks_first,
            asks_first::set_asks_first,
            asks_first::set_lights_without_card,
            asks_first::set_browser_trust,
            asks_first::set_app_notes,
            asks_first::set_tool_enabled,
            asks_first::set_tools_enabled_many,
            asks_first::set_vault_organizer_enabled,
            // Settings' "Prompt coach" (docs/PROMPT-COACH-DESIGN.md, the
            // owner's request of 2026-10-08): whether the coach is on, in the
            // PC's own words (a read), and the switch - at once in BOTH
            // directions, no approval card either way and NEVER held on a
            // stale link: it opens no way out of the PC, takes no action and
            // loosens no rule. Settings window only.
            prompt_coach::get_prompt_coach,
            prompt_coach::set_prompt_coach,
            // Settings' "Search everywhere" (2026-12-13; backend
            // jarvis_search_everywhere.py): which of the four places one
            // "search everywhere for ..." looks in (a read), and ONE place on
            // or off - at once in BOTH directions, no card and never held on a
            // stale link: it only narrows which of the owner's own places an
            // on-screen search reads. Settings window only.
            search_everywhere::get_search_everywhere,
            search_everywhere::set_search_everywhere,
            // One search (2026-12-27, the same file): the bar's "Search my
            // stuff" (a read, on screen only) and the chats-by-meaning switch.
            search_everywhere::unified_search,
            search_everywhere::get_find_settings,
            search_everywhere::set_chats_by_meaning,
            // Settings' "Reading new things" (2026-12-26; backend
            // jarvis_reading_log.py): what Atlas reads in the background (a
            // read) and ONE change. No card, never held on a stale link.
            // Settings window only.
            reading_new::get_reading,
            reading_new::set_reading,
            reading_new::get_chat_notes,
            reading_new::change_chat_note,
            setting_preview::preview_setting,
            setting_preview::apply_setting,
            // Settings' "Hands off, you take over" (2026-12-19; backend
            // jarvis_hands_off.py): the switch and what happens after a
            // takeover - at once, no card, never held on a stale link.
            hands_off::get_hands_off,
            hands_off::set_hands_off,
            // Settings' "Routines" (2026-12-13; backend jarvis_routines.py):
            // the routines the owner saved by chat or Atlas Live and the "Run
            // routines by name" switch (a read), and the switch or ONE delete -
            // at once, no card and never held on a stale link: every step still
            // raises its own card when it runs. Settings window only.
            routines::get_routines,
            routines::set_routines,
            // "How full is this chat" (2026-12-13; backend
            // jarvis_chat_fullness.py): the switch for the line under the
            // chat. The quickbar reads it; Settings reads and changes it - at
            // once, no card and never held on a stale link.
            chat_fullness::get_chat_fullness,
            chat_fullness::set_chat_fullness,
            // "How Atlas is doing" (voice_stats.rs): the Brain window only.
            voice_stats::get_voice_stats,
            voice_stats::delete_voice_stats,
            voice_stats::set_voice_stats_recording,
            // Settings' "Show me where to click" (2026-12-13; backend
            // jarvis_show_where.py): the switch, read and changed - at once,
            // no card and never held on a stale link. Settings window only.
            show_where::get_show_where,
            show_where::set_show_where,
            // Settings' "Anti-Slop filter" (2026-10-28, JARVIS-API section
            // 159): the whole state (a read) and ONE change - the master
            // switch, one scope, the During/After mode or a Liveliness dial.
            // At once in BOTH directions, no approval card either way and
            // NEVER held on a stale link: it filters the wording of an answer,
            // opens no way out of the PC, reads no folder and takes no action.
            // Settings window only.
            antislop::get_antislop,
            antislop::set_antislop,
            mic_press::get_mic_press,
            mic_press::set_mic_press,
            read_aloud::get_read_aloud,
            read_aloud::set_read_aloud,
            answer_style::get_answer_style,
            answer_style::set_answer_style,
            live_cloud::get_live_cloud,
            live_cloud::set_live_cloud,
            default_apps::get_default_apps,
            default_apps::change_default_apps,
            smart_memory::get_smart_memory,
            smart_memory::set_smart_memory,
            coaching::get_coaching,
            coaching::set_coaching,
            self_review::get_self_review,
            self_review::self_review_do,
            tutor_settings::get_tutor_settings,
            tutor_settings::set_tutor_settings,
            answer_buttons_settings::get_answer_buttons,
            answer_buttons_settings::set_answer_buttons,
            answer_buttons_settings::get_needs_input,
            outside_log::get_outside_log,
            lock_settings::get_lock_settings,
            lock_settings::request_lock_change,
            quotes_settings::get_quotes,
            quotes_settings::get_quote_favorites,
            quotes_settings::quotes_change,
            trash_settings::get_trash,
            trash_settings::trash_change,
            checkin_list::get_checkin_list,
            checkin_list::change_checkin_list,
            roadmap_view::get_roadmap,
            roadmap_view::get_roadmap_file,
            roadmap_view::get_testing_status,
            // The auto Wi-Fi reconnect switch (2026-11-08): GET/POST
            // /api/wifi-reconnect through jarvis_wifi.py. A read and ONE change,
            // cardless in both directions: OFF stops the two-hourly attempt at
            // once; ON restores the shipped default the owner asked for. The
            // page never shows a network name and never connects anything.
            wifi_reconnect::get_wifi_reconnect,
            wifi_reconnect::set_wifi_reconnect,
            // Hands-free mode (2026-11-04; JARVIS-API section 191).
            // Settings window only. The read is a read; ON raises ONE approval
            // card through the backend and the call returns when that card is
            // answered, so the page draws a waiting line rather than flipping
            // the switch. OFF is immediate and cardless. Neither direction is a
            // second permission path: the card is an ordinary `handsfree_enable`
            // card, answered by `/api/approve` like every other one.
            handsfree::get_handsfree,
            handsfree::set_handsfree,
            // The Atlas bar's "Coach this" (src/prompt-coach-panel.js): one
            // critique of the words in the box plus the last few turns, asked
            // of the same local model the chat would use. It SENDS NOTHING and
            // decides nothing - the owner's own press of "Send mine" or "Send
            // the suggestion" is what sends a turn - and it raises no card and
            // is never held on a stale link either, for the same reasons as
            // the switch above. Atlas bar only.
            prompt_coach::coach_prompt,
            email_sending::get_email_sending,
            folders::get_folders,
            folders::add_folder,
            folders::remove_folder,
            folders::import_notion,
            folders::notion_sync_check,
            folders::notion_sync_apply,
            // "Send a file to your phone…" (2026-11-14, the design's sections
            // 6 and 8; SEND-TO-PHONE-2GB-DESIGN-2026-11-14.md): the Windows
            // OPEN-FILE dialog, then POST /api/files/prepare - the one route
            // that may name a file OUTSIDE "Folders Atlas may look in",
            // because the owner picked it himself. The command takes NO
            // argument, so no page can name a path here; the PC registers the
            // one file and raises the SAME `send_file_to_phone` approval card
            // the chat route uses, and nothing is fetchable before that yes.
            // Held on a stale link, because it raises a card. Settings window
            // only.
            folders::prepare_file_for_phone,
            // Settings' "Protected from Atlas" (protected.rs; the owner's
            // request of 2026-10-31, contract
            // `.dsh-scratch/PROTECTED-ITEMS-2026-10-31/CONTRACT.md`): the list
            // (a read), the two Windows pickers, the programs running now, and
            // one add (the owner's direct act, immediate and tightening) or one
            // remove (ONE approval card on the PC). Settings window only.
            protected::get_protection,
            protected::protection_pick,
            protected::protection_programs,
            protected::add_protection,
            protected::remove_protection,
            // "Spending summaries" (spending.rs): the chat table (Atlas bar) and
            // the Settings box.
            spending::chat_table,
            // Picture cards in chat (visuals.rs): fetch one by id, save it.
            visuals::chat_visual,
            visuals::save_visual,
            spending::get_spending,
            spending::spending_profile_read,
            spending::spending_profile_save,
            spending::spending_profile_delete,
            spending::spending_categories_save,
            spending::spending_categories_reset,
            spending::spending_suggest,
            backup::get_backup,
            backup::list_backups,
            backup::set_backup_folder,
            backup::backup_now,
            backup::finish_phone_backup,
            backup::preview_restore,
            backup::restore_backup,
            backup::delete_older_backups,
            backup::set_backup_stories,
            backup::restore_stories,
            backup::new_backup_code,
            backup::confirm_backup_code,
            backup::set_backup_auto,
            backup::set_backup_place,
            backup::clear_backup_place,
            backup::hide_backup_option,
            backup::set_backup_before_update,
            backup::keep_backup,
            backup::check_backup_code,
            backup::accept_backup_shrink,
            backup::accept_backup_loss,
            storage::get_storage_plan,
            storage::clear_storage,
            devices::pair_phone_address,
            devices::pair_start,
            devices::pair_session,
            devices::pair_cancel,
            devices::devices_list,
            devices::devices_remove,
            devices::devices_label,
            devices::devices_mint,
            devices::devices_mint_methods,
            satellite::satellite_status,
            satellite::set_satellite,
            satellite::satellite_check,
            keep_awake::get_keep_awake,
            keep_awake::set_keep_awake,
            devices::devices_abilities,
            devices::devices_clip,
            devices::devices_shared,
            devices::devices_cut_off,
            devices::devices_cleanup,
            tool_updates::get_tool_updates,
            tool_updates::check_tool_updates,
            plain_errors::get_manner,
            plain_errors::set_manner,
            plain_errors::set_humor,
            // The HUD's Presets menu (2026-10-27): read the personalities, and
            // switch ONE of them. Wording only, no card; the write is held on a
            // stale link. Deliberately narrower than get_manner/set_manner -
            // the HUD window gets no manner mode, dials or custom presets.
            plain_errors::hud_personalities,
            plain_errors::hud_switch_personality,
            plain_errors::get_thinking,
            plain_errors::set_thinking,
            plain_errors::open_fix_place,
            sky::get_sky,
            sky::set_sky,
            card_prefs::get_card_prefs,
            card_prefs::set_card_prefs,
            animal::get_animal,
            animal::set_animal,
            animal::get_face_extras,
            animal::set_face_extra,
            animal::migrate_animal_still,
            appearance::get_appearance,
            appearance::set_appearance,
            // The HUD's face models icon (2026-10-28, the owner's ask): ONE
            // face id, proved against the spec and saved through the SAME
            // `set_appearance` above. Cosmetic, no card, and no binding,
            // colour or animal field can ride along.
            appearance::hud_set_face,
            // The HUD's Look switch (2026-10-28, the owner's "galaxy models"):
            // ONE look id, proved against `galaxy-presets.js`'s list and saved
            // through the SAME `set_appearance` above, so the phone draws it and
            // a reload keeps it. Cosmetic, no card, one field.
            appearance::hud_set_galaxy_look,
            appearance::appearance_snapshot,
            appearance::appearance_colours,
            update::update_status,
            update::check_for_update,
            update::set_update_check_on_start,
            update::set_update_auto_install,
            update::install_update,
            update::update_both,
            update::restart_app,
            backend_update::backend_update_status,
            update_care::get_update_care,
            update_care::set_update_care,
            backend_update::set_update_folders,
            hotkeys::get_hotkeys,
            hotkeys::set_hotkeys,
            hotkeys::reset_hotkeys,
            hotkeys::alt_space_status,
            hotkeys::reclaim_alt_space,
            hotkeys::set_shortcut,
            shortcut_check::check_shortcuts,
            commands::hide_widget,
            commands::resize_desktop_widget,
            commands::set_widget_always_on_top,
            commands::save_widget_position,
            commands::get_widget_prefs,
            commands::get_floating,
            commands::set_floating,
            // Where the floating face's own page says its picture is drawn,
            // so clicks can pass through the window everywhere except on the
            // animal (2026-10-10). The floating window is the only one
            // granted it - permissions/surfaces.toml's "floating-hit-mask".
            commands::note_floating_hit_mask,
            // The face's own close button: off only.
            commands::close_floating,
            commands::prefill_quickbar,
            commands::capture_note,
            commands::capture_note_status,
            commands::note_targets,
            commands::wiki_status,
            commands::wiki_ingest,
            commands::wiki_ingest_status,
            commands::wiki_open_folder,
            // The notes editor - the whole Obsidian vault, both apps (contract
            // 2026-10-31). Every save raises the ordinary `edit_vault_note`
            // card; this program never approves anything.
            commands::notes_list,
            commands::notes_read,
            commands::notes_save,
            commands::notes_save_status,
            commands::notes_rename,
            commands::notes_move,
            commands::notes_change_status,
            commands::get_deep,
            commands::ask_deep,
            commands::check_server_health,
            // The standing "the local model isn't running" line's one action
            // (2026-10-13, the owner's decision): read the state of the lane
            // the PC's chat uses, and ask the PC to start it. Both go through
            // the backend, which is the only thing that knows the address the
            // chat is really on and the name of this PC's own task.
            commands::read_model_lane,
            commands::start_model_lane,
            commands::set_model_lane_auto,
            commands::hide_quickbar,
            commands::screen_close_window,
            commands::resize_quickbar,
            commands::set_quickbar_pinned,
            commands::write_clipboard,
            commands::write_clipboard_private,
            // Clipboard history (Pillar 14B): the drawer's whole IPC surface.
            // The ring itself is RAM-only and off at every launch; these six
            // are the only ways to read it, switch it, forget it, or ask for
            // one of the three transforms. Quickbar only
            // (`permissions/surfaces.toml`'s `clipboard-time-machine` set).
            clipboard_time_machine::clipboard_tm_state,
            clipboard_time_machine::clipboard_tm_enable,
            clipboard_time_machine::clipboard_tm_disable,
            clipboard_time_machine::clipboard_tm_clear,
            clipboard_time_machine::clipboard_tm_lock,
            clipboard_time_machine::clipboard_tm_transform,
            commands::open_external_url,
            commands::get_log_info,
            commands::open_log_folder,
            commands::get_autostart,
            commands::set_autostart,
            voice::start_voice_capture,
            voice::stop_voice_capture,
            voice::cancel_voice_capture,
            voice::brain_dictate_start,
            voice::brain_dictate_stop,
            voice::brain_dictate_cancel,
            voice::start_automatic_listening,
            voice::stop_automatic_listening,
            voice::speak_reply,
            // Atlas Live: a back-and-forth voice conversation (live.rs).
            live::live_status,
            live::live_start,
            live::live_stop,
            live::live_act,
            live::live_mute,
            live::live_hold,
            live::live_untrained,
            // "Look at this" and "Watch with me" (look.rs): read the session,
            // one verb on it, and the Never look at list.
            progress_box::get_progress_box,
            progress_box::set_progress_box,
            progress_box::get_progress_box_always,
            progress_box::set_progress_box_always,
            model_windows::get_model_windows,
            model_windows::set_model_windows,
            look::screen_status,
            look::screen_watch,
            look::screen_never,
            // Picture mode's switch (look.rs): read it, turn it on (ONE
            // approval card) or off (at once). Settings only.
            look::screen_picture,
            // How long "Solve it here" stays on offer (handoff.rs; the owner's
            // own decision of 2026-10-08): the choice, and the ONE approval card
            // (with Windows Hello, on this PC) that choosing "Keep offering it"
            // raises. Settings only.
            docker::docker_containers,
            handoff::handoff_mode,
            // What a captcha does about the browser window it is blocking
            // (handoff.rs `handoff_front`; the owner's decision of 2026-10-09:
            // "1 by default with the option for 2 in the settings of Atlas"):
            // leave that one window exactly where it is (the default), or ask
            // to bring it to the front - ONE approval card on this PC with
            // Windows Hello. Settings only; it raises no window itself.
            handoff::handoff_front,
            browser_engine::browser_engine,
            // The data and maths sandbox's switch (sandbox_exec.rs; LM-1C,
            // 2026-10-18): read it, ask to turn it on (ONE normal approval card
            // on the PC) or off at once. Settings only; it runs no script and
            // sees no data.
            sandbox_exec::sandbox_exec,
            // The skills menu's PC doors (skills_menu.rs; the owner's decision
            // of 2026-11-02, JARVIS-API section 178). Settings only, ONE
            // command: read the list, pick a folder or a .zip, scan it (no
            // card), install it (the SAME scanner, then ONE modify_own_code
            // card), scan `%USERPROFILE%\.hermes\skills` read-only, turn a
            // skill off at once or back on behind one card, and edit a SKILL.md
            // behind the same card. It downloads nothing, runs nothing inside a
            // skill, and installs nothing before a person answers.
            skills_menu::skills_menu,
            // Searchable recordings and videos (media_index.rs; F5 S2, the
            // owner's decision of 2026-10-19: readable transcript text kept,
            // ON by default). Settings only: read the counts and the
            // disclosure, turn it off at once, ask to turn it back on (ONE
            // normal approval card), and the one Delete of the stored words.
            media_index::media_index,
            // Meetings on this PC (meeting.rs, 2026-12-20): the bar's Stop
            // button and a read of whether one is running. Starting comes from
            // the owner's words, through the PC's `meeting_record` event.
            meeting::meeting_record,
            // A speed and the time of a beat, for a face on show; never sound.
            music::follow_music,
            // The to-do list's day carry-over (todo_carryover.rs; 2026-11-02;
            // JARVIS-API section 179). Settings only: no mode given reads the
            // mode in force and the two modes in the PC's own words; {"mode":
            // "rollover"|"day"} changes it. It moves no item and re-stamps no
            // day, so it raises no approval card either way; the write is held
            // on a stale link like every other write in this app.
            todo_carryover::todo_carryover,
            big_coder::big_coder,
            history_settings::history_settings,
            // The Atlas Calendar's ONE switch (calendar_settings.rs;
            // 2026-10-30; JARVIS-API section 168): {"on": bool}, immediate in
            // both directions, no approval card either way and never held on a
            // stale link. It returns the switch and the PC's own `why` and no
            // event, title or count; OFF never deletes anything. Settings only.
            calendar_settings::calendar_settings,
            // The setup questionnaire (setup_questionnaire.rs; S2, 2026-10-20;
            // JARVIS-API section 147): read the questions and the PC's current
            // values, ask for the READ-ONLY plan, and apply the owner's
            // confirmed answers through the existing setters, one change at a
            // time. Settings only; nothing here approves a card.
            setup_questionnaire::setup_questionnaire,
            // The welcome setup (welcome_setup.rs; 2026-12-26; JARVIS-API section
            // 269). Settings only; nothing here approves a card.
            welcome_setup::welcome_setup,
            // Wave B (2026-11-03): the HUD banner's "Not now". The HUD holds no
            // token and its POSTs are refused, so this one command is how a
            // window without a token records a dismissal - it writes ONE
            // timestamp on the PC (`POST /api/setup/progress {"dismiss": true}`)
            // and changes no setting. HUD only (`hud-link` in surfaces.toml).
            setup_offer::hud_setup_dismiss,
            // "Write like me" (voiceprint.rs; PR #665, 2026-10-20; JARVIS-API
            // section 133): the samples, the switch, keeping ONE sample and
            // forgetting ONE after the page's own are-you-sure. Settings only;
            // no approval card, no model and no network.
            voiceprint::voiceprint_status,
            voiceprint::voiceprint_add,
            voiceprint::voiceprint_forget,
            voiceprint::voiceprint_set_enabled,
            voiceprint::voiceprint_training,
            voiceprint::voiceprint_action,
            voiceprint::voiceprint_import_status,
            voiceprint::voiceprint_import_start,
            // Interrupting by talking and "One moment." (voice_flow.rs).
            voice_flow::judge_barge_in,
            voice_flow::get_voice_flow,
            voice_fixes::voice_fixes,
            voice_fixes::voice_fix,
            tidy::get_tidy_speech,
            tidy::set_tidy_speech,
            tidy::tidy_text,
            voice_flow::get_voice_moment,
            voice::summon_push_to_talk,
            voice::hud_open_bar,
            // Lip-sync: the Atlas bar's clip, for the faces in every window.
            voice::face_voice,
            voice::get_voice_status,
            voice::set_wake_word,
            // Settings -> Voice: training on this PC, the voice-check settings,
            // the guided test and custom voices (voice_training.rs).
            voice_training::start_voice_sample,
            voice_training::voice_sample_level,
            voice_training::stop_voice_sample,
            voice_training::cancel_voice_sample,
            voice_training::discard_voice_samples,
            voice_training::send_voice_training,
            voice_training::cancel_voice_training,
            voice_training::clear_voice_training,
            voice_training::measure_voice,
            voice_training::reset_voice_adaptation,
            voice_training::set_voice_setting,
            voice_training::check_voice_with_someone_else,
            voice_training::propose_voice_threshold,
            voice_training::get_custom_voices,
            voice_training::create_custom_voice,
            voice_training::set_active_voice,
            voice_training::delete_custom_voice,
            voice_training::set_better_voice,
            voice_training::set_voice_speed,
            voice_training::set_voice_speaker,
            voice_training::set_voice_mine,
            voice_training::set_voice_face,
            voice_training::set_voice_animal,
            voice_training::reset_voice_animal,
            voice_training::try_voice_animal,
            voice_training::hear_voice_sample,
            voice_training::get_face_voice_offer,
            voice_training::answer_face_voice_offer,
            vision::local_model_vision,
            // Windows Hello (lock.rs): Settings reads and changes the four
            // Security settings; the Brain's Show button.
            lock::get_security_settings,
            lock::set_security_settings,
            lock::reveal_private_answers,
        ]);

    // The global-shortcut plugin owns a single handler for every accelerator we
    // register, so the three hotkeys are dispatched by comparing the shortcut
    // that fired against the ones resolved at startup.
    #[cfg(desktop)]
    {
        use tauri_plugin_global_shortcut::ShortcutState;

        builder = builder.plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(move |app, shortcut, event| {
                    // Resolved against the LIVE bindings. This used to compare
                    // the fired shortcut against five values captured at
                    // startup, which is correct exactly until someone rebinds
                    // one: after that the old combination still ran the action
                    // and the new one did nothing.
                    let Some(action) = hotkeys::action_for(app, shortcut) else {
                        return;
                    };

                    // Talk-to-type is the one action that reads key-up too:
                    // holding the key is how long it listens (talk_type.rs).
                    if action == talk_type::ACTION_ID {
                        talk_type::on_hotkey(app, event.state() == ShortcutState::Pressed);
                        return;
                    }

                    // Key-up would otherwise fire every action twice.
                    if event.state() != ShortcutState::Pressed {
                        return;
                    }

                    match action {
                        // With Watch with me on, a fresh look is taken first,
                        // while the program the owner is in is still in front
                        // (look.rs). `toggle_quickbar` centres and focuses the
                        // window AND tells the WebView to put the caret in the
                        // input itself (windows.rs `focus_quickbar_input`), so
                        // there is no second emit here any more - the tray
                        // icon's left click goes through the same function and
                        // gets the same caret.
                        "toggle_quickbar" => match look::toggle_bar_with_look(app) {
                            Ok(_) => {}
                            Err(err) => eprintln!("[jarvis] quickbar toggle failed: {err}"),
                        },
                        "ingest_clipboard" => ingest_clipboard(app),
                        // "Look at this" (the key that used to attach a screen
                        // capture): the PC looks - checks first, throws the picture
                        // away, keeps only the words for this question - and THEN
                        // the bar comes up (look.rs).
                        "capture_screen" => look::look_from_hotkey(app),
                        "quick_note" => summon_quick_note(app),
                        "toggle_widget" => {
                            if let Err(err) = windows::toggle_widget(app) {
                                eprintln!("[jarvis] widget toggle failed: {err}");
                            }
                        }
                        "toggle_floating" => {
                            if let Err(err) = windows::toggle_floating(app) {
                                eprintln!("[jarvis] floating face toggle failed: {err}");
                            }
                        }
                        // Never held: not by a stale link, not by App lock,
                        // not by a waiting card. Stopping only makes Atlas
                        // do less (backend/jarvis_stop_all.py).
                        "stop_everything" => commands::stop_everything_now(app),
                        // Atlas Live's own key, OFF until the owner picks
                        // one (the owner's decision of 2026-09-28). Start is
                        // held on a stale link and under App lock, exactly
                        // as the tray's row; End never is.
                        "toggle_live" => crate::live::toggle(app, "hotkey"),
                        // Watch with me's own key, OFF until the owner picks
                        // one. Start is held on a stale link and under App lock,
                        // like the tray's row; stopping never is.
                        "toggle_watch" => look::toggle(app, "hotkey"),
                        // Clipboard history (Pillar 14B): opens the transform
                        // drawer at the Atlas bar, under App lock like every
                        // other way in. It captures nothing by itself - the
                        // history is a separate switch, off until the owner
                        // turns it on in the drawer.
                        "clipboard_time_machine" => {
                            crate::clipboard_time_machine::open_from_hotkey(app)
                        }
                        other => eprintln!("[jarvis] no handler for hotkey action `{other}`"),
                    }
                })
                .build(),
        );
    }

    // DESKTOP-BUILD §3.1 step 4, belt to the braces in `hud_bootstrap.js`.
    //
    // The real configuration happens in the initialisation script the HUD
    // window is built with, which runs before the page's own scripts and
    // catches the assignment to `window.JARVIS` as it happens. This is the
    // fallback for a page that somehow defined JARVIS without that assignment
    // being interceptable: late — the first fetches have already gone out with
    // the wrong base — but better than a page that never works at all.
    //
    // `typeof` guards the reference rather than `window.JARVIS`, because a
    // top-level `const` is a global *lexical* binding and never a property of
    // `window`. Against a page without the `window.JARVIS =` assignment, the
    // obvious spelling throws TypeError inside an injected script, where the
    // error is close to invisible.
    builder = builder.on_page_load(|webview, payload| {
        if payload.event() != tauri::webview::PageLoadEvent::Finished {
            return;
        }
        if webview.label() != HUD_LABEL && !crate::chat_windows::is_chat_window(webview.label()) {
            return;
        }
        if webview.label() == HUD_LABEL {
            HUD_LOADED.store(true, Ordering::Relaxed);
        }
        let app = webview.app_handle();
        // Re-sends the base and token whenever the page's differ - not only
        // when it has no base, which it always has. See `configure_hud`.
        configure_hud(app);

        // A HUD that loads (or reloads) mid-session has heard nothing yet: the
        // stream only speaks on change, and it may have connected minutes ago.
        // Push the current state once, now, so the page is not a frame behind.
        let link = app.state::<stream::StreamState>().link();
        push_to_hud(app, "link", &link);

        // Same reason, for the face its reactor wears. The page waits a
        // moment for this before loading any face, so the owner's choice is
        // the first one drawn rather than a swap after the default.
        let appearance = app.state::<appearance::AppearanceState>().snapshot();
        push_to_hud(app, "appearance", &appearance);

        // And same reason again, for the button beside the box: a HUD that
        // reloads while the Atlas bar is already up would otherwise offer to
        // open a bar that is on screen (`windows.rs` `publish_bar_state`).
        windows::publish_bar_state(app);
    });

    let app = builder
        .setup(move |app| {
            // Every plugin is set up by now, the single-instance window included.
            #[cfg(windows)]
            starting.done();
            let handle = app.handle().clone();

            // FIRST, before anything that might fail. Until this runs, every
            // `logfile::log` is a no-op and a release build has no console, so
            // anything that goes wrong below would be lost exactly the way the
            // backend's startup errors used to be.
            let logs = logfile::init(&handle);
            // Before the first line is logged, so the saved tail is the last run's.
            crash_notes::start_session();
            match logs {
                // The commit is in this line because it is the ONE place the
                // app says what it is, and `build.rs` already knows it (it is
                // read at BUILD time, so it is the commit this binary really
                // came from). The preflight reads this line to compare the
                // desktop with the backend and the phone and to say
                // "MIXED COMMITS" when they disagree (Gemini's ruling Q8,
                // 2026-11-15); before it, three pieces sat at three commits
                // and nothing said so. `unknown` is said rather than guessed
                // at for a build made from a source copy with no `.git`.
                //
                // The version is the RUNNING APP's own, not the crate's:
                // `Cargo.toml` says `0.2.0` for ever while the release build
                // stamps `0.2.<run number>` into the bundled config
                // (`desktop-release.yml`), so the crate-version macro wrote
                // "Jarvis Desktop 0.2.0 starting" into every log while the
                // About card said 0.2.503 (DEF-036). That made this line
                // useless for the very comparison it exists for: the update
                // answer reads it and could not match it against the installed
                // version. `package_info()` is the value the installer wrote.
                Some(dir) => logfile::log(&format!(
                    "\n===== Jarvis Desktop {} starting ===== (commit {}, logs in {})",
                    handle.package_info().version,
                    crate::backend_update::app_commit().unwrap_or_else(|| "unknown".to_string()),
                    dir.display()
                )),
                None => eprintln!(
                    "[jarvis] no log directory could be created; this session is not recorded"
                ),
            }
            if autostart::launched_at_login() {
                logfile::log("[jarvis] started by Windows at login");
            }

            // "open Notion" (jarvis_open.py, the owner's request of 2026-10-10):
            // read this PC's Start menu shortcuts now, once, rather than on the
            // first sentence that needs them. It is two shallow folder reads -
            // milliseconds - and doing it here means the first "open Notion" of
            // a session opens the app instead of saying "still reading".
            open_app::warm_up();

            // The start-up animation, in its own window, only when the owner
            // opens Atlas: not when Windows starts it by itself at sign-in (or
            // after a crash, which uses the same flag). A failure is only
            // logged: it is decoration.
            if !autostart::launched_at_login() {
                // "Loaded": the main screen's page is in and the PC has
                // answered with its first word.
                let app = handle.clone();
                let ready = move || {
                    HUD_LOADED.load(Ordering::Relaxed)
                        && app
                            .try_state::<stream::StreamState>()
                            .is_some_and(|s| s.link().connected)
                };
                if let Err(err) = windows::show_splash(&handle, ready) {
                    logfile::log(&format!("[jarvis] {err}"));
                }
            }

            // Before anything reads the token (the HUD bootstrap, the backend
            // it may start): a token an older version kept in the settings
            // file as plain text moves into Windows Credential Manager, once.
            // Any failure leaves it where it was - see token_store.rs.
            commands::migrate_plain_token(&handle);

            // Claims this process's AUMID before the first approval toast can
            // possibly fire - see winrt_toast.rs's own doc for why an
            // actionable Deny button depends on it matching the installer's
            // own shortcut.
            #[cfg(windows)]
            winrt_toast::set_explicit_aumid();

            // The HUD is built here rather than declared in `tauri.conf.json`
            // because a config-declared window cannot carry an initialisation
            // script, and this one needs two things to run before the page's
            // own scripts do: the API base and token (the page reads them when
            // it defines `JARVIS`, which is before its first fetch) and the
            // EventSource shim that keeps the desktop down to one subscription.
            // `on_page_load` is too late for either.
            if let Err(err) = build_hud_window(&handle) {
                logfile::log(&format!(
                    "[jarvis] the HUD window could not be created: {err}"
                ));
            }

            // The version handshake (backend_self.rs, the owner's ask of
            // 2026-11-03): one read of GET /api/self a few seconds after start,
            // so a desktop newer than its backend says so once in the HUD's own
            // log instead of pretending all is well. Read-only; it starts no
            // update and changes nothing.
            backend_self::spawn_startup_handshake(&handle);
            backend_self::spawn_step_watch(&handle);

            // The two model servers' windows (2026-12-16, the owner: "why does
            // Atlas keep opening two powershell windows every time I restart
            // my PC?"): bring his two `Jarvis Ollama*` logon tasks to the saved
            // choice once per start, hidden, in the background. Before this
            // only a fully successful backend update or a press of the Settings
            // switch did it - see model_windows.rs.
            model_windows::spawn_startup_apply(&handle);

            // Vibrancy (Acrylic on the quickbar, Mica on the HUD) plus the
            // focus-loss auto-hide listener for the spotlight bar.
            if let Err(err) = windows::setup_windows(&handle) {
                logfile::log(&format!("[jarvis] window setup reported: {err}"));
            }

            // Desktop widget: put it back where the user left it, then start
            // the telemetry broadcast that keeps its panel live.
            let widget_prefs = windows::load_widget_prefs(&handle);
            handle
                .state::<windows::WidgetState>()
                .update(|prefs| *prefs = widget_prefs.clone());
            if let Err(err) = windows::setup_widget(&handle, &widget_prefs) {
                eprintln!("[jarvis] widget setup reported: {err}");
            }

            // The floating face - off by default (windows::FloatingPrefs),
            // built on demand like Faces, Settings and the Brain rather than
            // declared in `tauri.conf.json`. Reopened here only if the owner
            // had turned it on and never turned it off since.
            let floating_prefs = windows::load_floating_prefs(&handle);
            handle
                .state::<windows::FloatingState>()
                .update(|prefs| *prefs = floating_prefs.clone());
            if floating_prefs.enabled {
                if let Err(err) = windows::show_floating(&handle) {
                    eprintln!("[jarvis] the floating face could not be reopened: {err}");
                }
            }
            // "Hang out on my screen" (hangout.rs): off by default.
            hangout::start(&handle);

            // The owner's notification switches, read from disk before the
            // first toast can be posted (notifications.rs). There is nothing
            // to put on screen with them: the gates in brain/schedule.rs,
            // brain/briefing.rs and stream.rs read this state directly. A
            // missing file leaves them all on, which is what this app did
            // before the switches existed.
            let notification_prefs = notifications::load_notification_prefs(&handle);
            handle
                .state::<notifications::NotificationState>()
                .update(|prefs| *prefs = notification_prefs);

            spawn_telemetry_loop(handle.clone());

            // Notification-area icon and context menu. Built before the
            // stream starts so the first link change has something to paint.
            if let Err(err) = tray::create_tray(&handle) {
                eprintln!("[jarvis] tray icon unavailable: {err}");
            }

            // Hidden and minimised windows stop drawing (draw_sleep.rs).
            draw_sleep::start(handle.clone());

            // One notice if an extra check that ran after an update failed.
            tauri::async_runtime::spawn(update_care::watch_later_checks(handle.clone()));

            // Build order step 4. Off unless switched on, and even then it
            // attaches to a backend that is already listening rather than
            // starting a second one against the same SQLite approval queue.
            {
                let supervisor = handle.clone();
                tauri::async_runtime::spawn(async move {
                    match sidecar::ensure_backend(&supervisor).await {
                        Ok(outcome) => {
                            println!("[jarvis] {outcome}");
                            sidecar::watch_startup(supervisor);
                        }
                        Err(err) => {
                            eprintln!("[jarvis] backend supervision: {err}");
                            crate::crash_notes::record("backend", "start", &err);
                            commands::notify_failed(
                                &supervisor,
                                "Atlas — backend",
                                "The backend could not be started.",
                                &err,
                                commands::Details::CrashNotes,
                            );
                        }
                    }
                });
            }
            // The restart-with-a-cap watchdog (feasibility I98). Started
            // once, unconditionally: it watches for `SupervisorState::owns`
            // on every tick, which the block above (or a later manual
            // "Start backend") can set at any time, and it does nothing on
            // every tick until supervision has actually started something.
            sidecar::spawn_watchdog(handle.clone());

            // The one event-stream connection. Everything downstream of it —
            // the tray colour, the approval queue in all three windows, the
            // online pill — is fed from here and nowhere else.
            stream::spawn(handle.clone());

            // Keep the PC awake so Atlas answers the owner's other devices
            // (keep_awake.rs). Holds nothing on a satellite.
            keep_awake::spawn(handle.clone());
            // Animations drop to 60 a second under battery saver (motion.js).
            music::spawn_energy_watch(handle.clone());

            // A Watch with me session that was on when this app started gets
            // its sign back (look.rs).
            look::adopt(&handle);

            // The floating progress box (progress_box.rs).
            progress_box::spawn(handle.clone());

            // Windows Hello's app lock: hides the Atlas bar, the Brain and
            // Settings once the owner has been away longer than "Lock again
            // after" (lock.rs). Does nothing while the lock is off.
            lock::spawn_watch(handle.clone());

            // Clipboard history's watcher (Pillar 14B, clipboard_time_machine.rs):
            // the lock wipe for its RAM-only ring, and - only while the owner has
            // turned the switch on - reading the clipboard after it changes. Off
            // at every launch, nothing written to disk, no word of it logged.
            clipboard_time_machine::spawn_watch(handle.clone());

            // A Deny clicked on a toast while Atlas was CLOSED. The
            // single-instance callback above only fires when a process is
            // already running, so this launch is the only place a cold-start
            // Deny can be seen at all - without it the app simply opened and
            // answered nothing. Right after `stream::spawn` because the
            // decision cannot go out until the stream is live; it waits for
            // that itself. See winrt_toast.rs.
            #[cfg(windows)]
            winrt_toast::decide_denied_at_startup(&handle);
            // And a Snooze clicked while Atlas was closed - the same wait.
            #[cfg(windows)]
            winrt_toast::snooze_at_startup(&handle);
            // And a Stop clicked while Atlas was closed - it answers
            // nothing, so there is nothing to wait for.
            #[cfg(windows)]
            winrt_toast::stop_at_startup(&handle);
            // And a click on a toast's BODY, or its Open action, while Atlas
            // was closed (2026-11-13). The window is up either way - this only
            // asks, so it has nothing to wait for - but an approval's marker
            // carries its card's id, and that card has to be opened with it.
            #[cfg(windows)]
            winrt_toast::open_at_startup(&handle);

            // What the LAST desktop update really did. The Windows installer
            // ends this process (`std::process::exit(0)` inside
            // tauri-plugin-updater), so that half cannot report its own ending:
            // the record it left is reconciled here and said out loud. This is
            // the only success path for the desktop half, and it is why
            // `update_both`'s `updated_both` never carries it on Windows.
            update::reconcile_pending_at_startup(&handle);

            // One outbound GET, if the owner left it on, and nothing is
            // installed by it. Spawned and forgotten: a slow endpoint must not
            // hold up the window, the tray or the event stream.
            update::spawn_startup_check(&handle);
            // The check while running (2026-12-26): does nothing unless the
            // owner turned its switch on. It tells; it installs nothing.
            update::spawn_running_check(&handle);

            // Same shape, a different question: does this build's bundled
            // look spec still agree with the server's copy? Answers nothing
            // by itself - see spec_drift.rs's own doc for why this exists
            // and what it does and does not do.
            spec_drift::spawn_startup_check(&handle);

            // The owner's face, before the tray's first paint. Local read only:
            // a network fetch here would hold the icon behind a socket timeout.
            appearance::adopt_at_startup(&handle);

            // "Match Windows light or dark mode". Reads Windows' own setting
            // every couple of seconds and holds a switch while Atlas is busy
            // or an approval is waiting - see system_theme.rs for why this
            // is not `prefers-color-scheme` in the pages.
            system_theme::start(&handle);

            // Bind the accelerators. A failure here is not fatal: another
            // application may already own a combination, and Atlas still works
            // from the tray in that case.
            #[cfg(desktop)]
            {
                let bound = hotkeys::apply(&handle);
                // A blank accelerator means `hotkeys::apply` already left it
                // unbound because its own default lost to another action's
                // saved key (finding #7, 2026-09-27) - that is not "another
                // application", it is Atlas settling a fight with itself,
                // and it already says so in the Settings page's own error
                // for that row, so it does not belong in this toast.
                // R6 (2026-10-21): the Alt+Space race is now SELF-HEALING for the
                // first minute of logon. The summon key refused above is retried
                // in the background at 2 s / 6 s / 15 s on the existing async
                // runtime (never blocking setup, never touching the other keys),
                // the OS verdict is kept in `AltSpaceState`, and Settings gets an
                // honest status + [Re-claim Alt+Space]. The tray stays the
                // fallback exactly as before. Windows can still refuse it for
                // good if another program keeps the key - that is the honest
                // limit, documented in docs/ARCHITECTURE.md.
                // The toast about a refused key waits for those retries: it
                // used to go up first, so it could report Alt+Space as taken
                // seconds before Atlas got it. A blank accelerator is Atlas
                // settling a fight between its own keys (finding #7,
                // 2026-09-27), which Settings already says, so it is left out.
                let refused: Vec<(String, String)> = bound
                    .iter()
                    .filter(|b| !b.registered && !b.accelerator.is_empty())
                    .map(|b| (b.id.to_string(), format!("{} ({})", b.accelerator, b.label)))
                    .collect();
                hotkeys::start_alt_space_watch(&handle, &bound, move |app, summon_bound| {
                    tell_refused_hotkeys(app, &refused, summon_bound);
                });
            }

            println!(
                "[jarvis] Jarvis Desktop {} online — Alt+Space to summon",
                handle.package_info().version
            );

            // The first-run walkthrough. Last, deliberately: everything above
            // this line is what makes Atlas actually work, and a walkthrough
            // that opened before the tray icon or the event stream existed
            // would be explaining surfaces that were not there yet.
            //
            // ONCE, and only here. `commands::replay_onboarding` opens the
            // same window on demand from Settings (the owner, 2026-10-10) and
            // never touches the marker, so this gate still means exactly what
            // it always did: unprompted, the walkthrough appears one time.
            if !commands::onboarding_seen(&handle) {
                if let Err(err) = windows::show_onboarding(&handle) {
                    logfile::log(&format!(
                        "[jarvis] the first-run walkthrough could not be opened: {err}"
                    ));
                }
                // Wave B (2026-11-03, ruling Q3): the walkthrough stays the
                // first-run surface, and the "Personalize Atlas" quiz follows
                // it ONCE. The order matters: the walkthrough is what makes the
                // five day-one choices, and the quiz assumes they are made
                // (the card says so in its own words). This decides on the PC's
                // own answer, so an already-finished quiz opens nothing.
                setup_offer::offer_after_onboarding(handle.clone());
            } else if let Err(err) = windows::show_whats_new(&handle) {
                // Not on the very first run: the walkthrough is enough then.
                logfile::log(&format!("[jarvis] {err}"));
            }

            Ok(())
        })
        .build(context)
        .expect("failed to build the Jarvis Desktop application");

    app.run(|app, event| match event {
        // Both windows are hidden rather than destroyed, so the process
        // normally stays alive on its own. The guard covers the case where the
        // HUD is closed outright: Atlas keeps living in the tray. An explicit
        // `AppHandle::exit(code)` carries `Some(code)` and is let through.
        tauri::RunEvent::ExitRequested { code, api, .. } => {
            if code.is_none() {
                api.prevent_exit();
                return;
            }
            // This exit is really happening. DESKTOP-BUILD §5: ask the backend
            // to stop — which is what unloads the model from the GPU — wait,
            // and kill the process tree if it is still there. Blocking here is
            // deliberate; the alternative is exiting with a model still
            // resident and no window left to say so.
            // The last event id seen, forced: without it a restart of this
            // app alone replays the last few seconds of events, and an alarm
            // that already rang rings again (bug audit 2026-09-26, #4).
            stream::save_resume_now(app);
            // Widget and floating-face prefs are otherwise flushed only by
            // the 3 s telemetry tick, so turning the face off (or dragging
            // either one) right before Quit could be lost - the on-disk file
            // still says what it said before (bug audit 2026-09-27,
            // desktop-rust finding #6). Both flushes are cheap no-ops when
            // nothing changed since the last tick, and the notification
            // prefs' own flush is the same kind of no-op.
            app.state::<windows::WidgetState>().flush(app);
            app.state::<windows::FloatingState>().flush(app);
            app.state::<notifications::NotificationState>().flush(app);
            sidecar::stop_on_exit(app);
        }

        // A last line of defence for the paths that reach `Exit` without an
        // `ExitRequested` we saw. Stopping twice is a no-op: the owned child is
        // taken out of the state by whichever call gets there first.
        tauri::RunEvent::Exit => {
            stream::save_resume_now(app);
            app.state::<windows::WidgetState>().flush(app);
            app.state::<windows::FloatingState>().flush(app);
            app.state::<notifications::NotificationState>().flush(app);
            sidecar::stop_on_exit(app);
            crash_notes::end_session();
        }

        _ => {}
    });
}
