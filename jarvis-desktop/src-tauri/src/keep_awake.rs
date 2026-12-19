//! Keep the PC awake, so Atlas is there when the owner reaches it from
//! another device.
//!
//! The owner's choice (2026-12-12): he is usually away from the PC that runs
//! Atlas and reaches it from a laptop or his phone, and a PC that has gone to
//! sleep answers neither. Of the two ways to fix that - keep the PC awake, or
//! wake it from another device on the same network - he chose keeping it
//! awake, "with flexibility to change". So this is a setting with room for the
//! second way later (decisions.d/2026-12-12-keep-the-pc-awake.md).
//!
//! **What it does.** While the setting is on, one background thread asks
//! Windows not to sleep when idle (`SetThreadExecutionState` with
//! `ES_SYSTEM_REQUIRED | ES_CONTINUOUS`). That is all:
//!
//! * the screen still turns off on its own schedule;
//! * Start, Power, Sleep and closing a laptop's lid still put the PC to sleep,
//!   because Windows only honours the request against idle sleep;
//! * quitting this app ends the request at once, because Windows ties it to
//!   the thread that made it.
//!
//! **When it does nothing.** On a computer in satellite mode (`satellite.rs`),
//! because Atlas runs on the PC and not there - a laptop kept awake helps
//! nobody and drains its battery.
//!
//! **Modes.** Stored as a word, not a yes/no, so the second way can be added
//! without changing what is saved: `"awake"` (the default) and `"sleep"`
//! (Windows decides, as before this setting existed). A future `"wake"` mode
//! would leave the PC free to sleep and rely on a wake request from another
//! device; it is not built, and an unknown word reads as the default.

use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use tauri::AppHandle;

use crate::commands::SETTINGS_STORE;

/// The setting, in this app's own settings file (`jarvis-desktop.json`).
pub(crate) const KEEP_AWAKE_KEY: &str = "keep_awake";

/// Keep the PC awake while this app runs (the default).
pub(crate) const MODE_AWAKE: &str = "awake";

/// Let Windows sleep the PC as it normally would.
pub(crate) const MODE_SLEEP: &str = "sleep";

/// How often the thread looks at the setting again.
const LOOK_EVERY: Duration = Duration::from_secs(30);

/// Whether the thread is holding the request right now, for the status line.
static HOLDING: AtomicBool = AtomicBool::new(false);

/// What Settings shows while the PC is being kept awake.
pub(crate) const HOLDING_WORDS: &str = "Keeping this PC awake while Atlas Desktop runs. \
     The screen still turns off, and Sleep, Power and closing the lid still work.";

/// What Settings shows while Windows decides.
pub(crate) const SLEEP_WORDS: &str = "Windows puts this PC to sleep as it normally would. \
     While it sleeps, your laptop and phone cannot reach Atlas.";

/// What Settings shows on a satellite.
pub(crate) const SATELLITE_WORDS: &str = "This computer is a satellite: Atlas runs on your PC, \
     so this computer is never kept awake for it.";

/// A mode word that is not one of the two.
pub(crate) const UNKNOWN_MODE: &str = "That is not one of the choices: keep this PC awake, or \
     let Windows decide.";

/// The saved word, read as one of the known modes. Pure.
pub(crate) fn mode_from(saved: Option<&str>) -> &'static str {
    match saved.map(str::trim) {
        Some(MODE_SLEEP) => MODE_SLEEP,
        _ => MODE_AWAKE,
    }
}

/// Should the request be held? Pure, so the matrix is tested without Windows.
pub(crate) fn should_hold(mode: &str, satellite: bool) -> bool {
    !satellite && mode == MODE_AWAKE
}

/// The one sentence Settings shows. Pure.
pub(crate) fn words_for(mode: &str, satellite: bool) -> &'static str {
    if satellite {
        SATELLITE_WORDS
    } else if mode == MODE_AWAKE {
        HOLDING_WORDS
    } else {
        SLEEP_WORDS
    }
}

fn saved_mode(app: &AppHandle) -> &'static str {
    use tauri_plugin_store::StoreExt;
    let saved = app
        .store(SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get(KEEP_AWAKE_KEY))
        .and_then(|v| v.as_str().map(str::to_string));
    mode_from(saved.as_deref())
}

fn want(app: &AppHandle) -> bool {
    should_hold(saved_mode(app), crate::satellite::satellite_on(app))
}

/// Asks Windows to keep the PC awake (`true`) or lets it sleep (`false`), for
/// the calling thread. Elsewhere it only records the wish.
#[cfg(windows)]
fn apply(hold: bool) {
    use windows_sys::Win32::System::Power::{
        SetThreadExecutionState, ES_CONTINUOUS, ES_SYSTEM_REQUIRED,
    };
    let flags = if hold {
        ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    } else {
        ES_CONTINUOUS
    };
    // SAFETY: a plain Win32 call with flag bits and no pointers; it returns the
    // previous state, or 0 on failure, which only means the request was not
    // taken - the status line then says what was asked, not a promise.
    let previous = unsafe { SetThreadExecutionState(flags) };
    HOLDING.store(hold && previous != 0, Ordering::SeqCst);
}

#[cfg(not(windows))]
fn apply(hold: bool) {
    HOLDING.store(hold, Ordering::SeqCst);
}

/// Starts the one thread that holds the request. Windows ties the request to
/// the thread that made it, so it is a plain thread that lives as long as the
/// app, not a task on the async runtime (whose threads come and go).
pub fn spawn(app: AppHandle) {
    let started = std::thread::Builder::new()
        .name("keep-awake".into())
        .spawn(move || {
            let mut held: Option<bool> = None;
            loop {
                let hold = want(&app);
                if held != Some(hold) {
                    apply(hold);
                    held = Some(hold);
                }
                std::thread::sleep(LOOK_EVERY);
            }
        });
    if let Err(e) = started {
        eprintln!("keep-awake: could not start its thread: {e}");
    }
}

/// The mode, whether the request is held now, and the one sentence to show.
#[tauri::command]
pub fn get_keep_awake(app: AppHandle) -> serde_json::Value {
    let mode = saved_mode(&app);
    let satellite = crate::satellite::satellite_on(&app);
    serde_json::json!({
        "mode": mode,
        "holding": HOLDING.load(Ordering::SeqCst),
        "satellite": satellite,
        "words": words_for(mode, satellite),
    })
}

/// Saves the mode. Neither choice widens anything (it only decides whether
/// idle sleep is allowed), so neither needs Windows Hello. The thread picks
/// the change up within half a minute.
#[tauri::command]
pub fn set_keep_awake(app: AppHandle, mode: String) -> Result<serde_json::Value, String> {
    use tauri_plugin_store::StoreExt;
    let mode = match mode.trim() {
        MODE_AWAKE => MODE_AWAKE,
        MODE_SLEEP => MODE_SLEEP,
        _ => return Err(UNKNOWN_MODE.to_string()),
    };
    let store = app
        .store(SETTINGS_STORE)
        .map_err(|e| format!("settings unavailable: {e}"))?;
    store.set(KEEP_AWAKE_KEY, serde_json::json!(mode));
    store
        .save()
        .map_err(|e| format!("unable to save settings: {e}"))?;
    let satellite = crate::satellite::satellite_on(&app);
    Ok(serde_json::json!({
        "mode": mode,
        "holding": HOLDING.load(Ordering::SeqCst),
        "satellite": satellite,
        "words": words_for(mode, satellite),
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_default_is_awake_and_an_unknown_word_reads_as_the_default() {
        assert_eq!(mode_from(None), MODE_AWAKE);
        assert_eq!(mode_from(Some("awake")), MODE_AWAKE);
        assert_eq!(mode_from(Some(" sleep ")), MODE_SLEEP);
        assert_eq!(mode_from(Some("wake")), MODE_AWAKE);
        assert_eq!(mode_from(Some("")), MODE_AWAKE);
    }

    #[test]
    fn only_awake_on_a_pc_that_is_not_a_satellite_holds_the_request() {
        assert!(should_hold(MODE_AWAKE, false));
        assert!(!should_hold(MODE_AWAKE, true));
        assert!(!should_hold(MODE_SLEEP, false));
        assert!(!should_hold(MODE_SLEEP, true));
    }

    #[test]
    fn each_state_has_its_own_sentence() {
        assert_eq!(words_for(MODE_AWAKE, false), HOLDING_WORDS);
        assert_eq!(words_for(MODE_SLEEP, false), SLEEP_WORDS);
        assert_eq!(words_for(MODE_AWAKE, true), SATELLITE_WORDS);
        for w in [HOLDING_WORDS, SLEEP_WORDS, SATELLITE_WORDS, UNKNOWN_MODE] {
            assert!(!w.contains("Jarvis"), "{w}");
        }
    }
}
