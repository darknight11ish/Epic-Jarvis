//! Whether the two model servers' windows show (2026-12-14).
//!
//! THE OWNER'S WORDS: "two powershell windows always open when i restart my
//! computer. i want this to not be visible". Those windows are not this app's:
//! they are the two `Jarvis Ollama*` Windows logon tasks that run
//! `%LOCALAPPDATA%\JarvisOllama\start-lane.ps1` for the everyday lane (port
//! 11436) and the coding lane (port 11435). Task Scheduler draws a console
//! program's window in the owner's own session, at every logon and every time
//! Atlas restarts a lane (`backend/jarvis_model_lanes.py`, `schtasks /run`).
//!
//! The fix is in the task, where the window is drawn:
//! `scripts/hide-lane-window.ps1 -Apply` makes each task start its PowerShell
//! with no window at all, and `-Show` puts the visible window back. The lane's
//! own output was never only in the window - `start-lane.ps1` writes
//! `%LOCALAPPDATA%\JarvisOllama\logs\main.log` and `coding.log` - so hiding it
//! loses nothing but the live scrollback.
//!
//! This file keeps this computer's choice ("Show the model servers' windows",
//! OFF by default) and applies it two ways:
//!   * at once, from Settings: `set_model_windows` saves the choice and runs the
//!     program folder's own script with one fixed switch and no window;
//!   * on every backend update: `backend_update.rs` hands the choice to
//!     `tools/update_backend.py` in the `JARVIS_MODEL_WINDOWS` variable, and
//!     that tool runs the same script once the update's files are in place.
//!     A variable rather than an option, because an older update tool refuses
//!     an option it does not know and that would stop the whole update.
//!
//! Nothing the page sends reaches the script's command line but the one
//! true/false, which picks between two fixed words.
//!
//! AND AT EVERY START (2026-12-16). The owner, two days after the above: "why
//! does Atlas keep opening two powershell windows every time I restart my PC?",
//! with the coding lane's own start lines pasted from one of them. The two
//! ways above both left a gap: the update runs the script only once its file
//! half has been proved (`update_backend.py` step 2b - an update that ends
//! "DONE WITH PROBLEMS" earlier never reaches it), and the Settings switch runs
//! it only when it is pressed, and it is already off. So a PC whose tasks were
//! set up before 2026-12-14 could keep its two windows indefinitely. Now
//! `spawn_startup_apply` brings the tasks to the saved choice once each time
//! this app starts, in the background and with no window. The app starts at
//! login, after the tasks have already fired, so the FIRST restart after this
//! still shows the windows; every one after it does not. A task that is already
//! right is left alone (the script writes nothing and makes no backup), so
//! running it every start costs one hidden PowerShell and nothing else.
//!
//! The script is also CARRIED inside this app (`SCRIPT_TEXT`), so neither way
//! depends on the owner having typed a program folder: the program folder's
//! copy is used when it is there, and this app's own copy when it is not.

use std::path::{Path, PathBuf};
use std::time::Duration;

use serde_json::Value;
use tauri::{AppHandle, Manager};

/// The variable the update tool reads (`tools/update_backend.py`).
pub const ENV: &str = "JARVIS_MODEL_WINDOWS";
/// The repository's own script, relative to the program folder.
pub const SCRIPT_REL: &str = r"scripts\hide-lane-window.ps1";
/// How long the script may take. It reads and writes two Task Scheduler tasks.
const SCRIPT_WAIT: Duration = Duration::from_secs(60);
/// The same script, carried inside this app, for a PC whose program folder is
/// unknown or has no copy yet. Written out next to the app's own files.
pub const SCRIPT_TEXT: &str = include_str!("../../../scripts/hide-lane-window.ps1");
/// The carried copy's file name, inside the app's local data folder.
const CARRIED_NAME: &str = "hide-lane-window.ps1";
/// How long after start the tasks are looked at. The logon tasks have just
/// fired and the PC is busy; nothing here is urgent, because the change only
/// shows at the next logon or the next lane restart anyway.
const START_DELAY: Duration = Duration::from_secs(30);

fn prefs_path(app: &AppHandle) -> Result<PathBuf, String> {
    let dir = app
        .path()
        .app_config_dir()
        .map_err(|e| format!("unable to resolve the app config dir: {e}"))?;
    Ok(dir.join("model-windows.json"))
}

/// Hidden unless the file plainly says show: hidden is the owner's choice.
pub fn read_shown(raw: Option<&str>) -> bool {
    raw.and_then(|r| serde_json::from_str::<Value>(r).ok())
        .and_then(|v| v.get("show").and_then(Value::as_bool))
        .unwrap_or(false)
}

pub fn is_shown(app: &AppHandle) -> bool {
    let raw = prefs_path(app)
        .ok()
        .and_then(|p| std::fs::read_to_string(p).ok());
    read_shown(raw.as_deref())
}

/// The variable's value for the update tool.
pub fn env_value(shown: bool) -> &'static str {
    if shown {
        "shown"
    } else {
        "hidden"
    }
}

/// The script's one switch: `-Show` puts the windows back, `-Apply` hides them.
pub fn script_switch(shown: bool) -> &'static str {
    if shown {
        "-Show"
    } else {
        "-Apply"
    }
}

/// The whole command line after `powershell`. Pure, so its shape is a test.
pub fn script_args(script: &Path, shown: bool) -> Vec<String> {
    vec![
        "-NoProfile".to_string(),
        "-NonInteractive".to_string(),
        "-ExecutionPolicy".to_string(),
        "Bypass".to_string(),
        "-File".to_string(),
        script.to_string_lossy().to_string(),
        script_switch(shown).to_string(),
    ]
}

/// The script's own last sentence, which says what it did ("2 task(s)
/// changed...", "Nothing was changed."). Blank lines are skipped.
pub fn last_line(output: &str) -> String {
    output
        .lines()
        .map(str::trim)
        .rfind(|line| !line.is_empty())
        .unwrap_or("")
        .to_string()
}

#[tauri::command]
pub fn get_model_windows(app: AppHandle) -> bool {
    is_shown(&app)
}

/// Saves the choice, then applies it now. The answer is the sentence Settings
/// shows under the switch; an error means the choice was NOT saved.
#[tauri::command]
pub async fn set_model_windows(app: AppHandle, show: bool) -> Result<String, String> {
    let path = prefs_path(&app)?;
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent)
            .map_err(|e| format!("unable to create {}: {e}", parent.display()))?;
    }
    std::fs::write(&path, serde_json::json!({ "show": show }).to_string())
        .map_err(|e| format!("unable to save the choice: {e}"))?;

    let saved = if show {
        "Saved: the model servers' windows will show."
    } else {
        "Saved: the model servers will run with no window."
    };
    let script = match script_path(&app) {
        Ok(script) => script,
        Err(err) => {
            return Ok(format!(
                "{saved} It could not be applied now ({err}); Atlas tries again the next \
                 time it starts."
            ))
        }
    };
    let said = tauri::async_runtime::spawn_blocking(move || run_script(&script, show))
        .await
        .map_err(|e| format!("the script could not be run: {e}"))?;
    Ok(format!(
        "{saved} {said} It takes effect the next time a model server starts (a restart of \
         the PC, or Atlas restarting one)."
    ))
}

/// True when the carried copy on disk is missing or is not this app's script.
pub fn needs_write(on_disk: Option<&str>) -> bool {
    on_disk != Some(SCRIPT_TEXT)
}

/// Writes this app's own copy of the script (only when it differs) and
/// returns its path.
fn carried_script(app: &AppHandle) -> Result<PathBuf, String> {
    let dir = app
        .path()
        .app_local_data_dir()
        .map_err(|e| format!("the app's data folder could not be found ({e})"))?;
    let path = dir.join(CARRIED_NAME);
    let on_disk = std::fs::read_to_string(&path).ok();
    if needs_write(on_disk.as_deref()) {
        std::fs::create_dir_all(&dir)
            .map_err(|e| format!("{} could not be made ({e})", dir.display()))?;
        std::fs::write(&path, SCRIPT_TEXT).map_err(|e| {
            format!(
                "the script could not be written to {} ({e})",
                path.display()
            )
        })?;
    }
    Ok(path)
}

/// The script to run: the program folder's own copy when there is one (it is
/// the release the backend update pinned), otherwise the copy this app carries.
fn script_path(app: &AppHandle) -> Result<PathBuf, String> {
    if let Some(folder) = crate::backend_update::program_folder(app) {
        let script = Path::new(&folder).join(SCRIPT_REL);
        if script.is_file() {
            return Ok(script);
        }
    }
    carried_script(app)
}

/// Once per start of this app: bring the two lane tasks to the saved choice.
/// Background, no window, never blocks start-up, and only ever logs.
pub fn spawn_startup_apply(app: &AppHandle) {
    let handle = app.clone();
    std::thread::spawn(move || {
        std::thread::sleep(START_DELAY);
        let shown = is_shown(&handle);
        let said = match script_path(&handle) {
            Ok(script) => run_script(&script, shown),
            Err(err) => format!("not run: {err}"),
        };
        crate::logfile::log(&format!(
            "[jarvis] model servers' windows at start ({}): {said}",
            if shown { "shown" } else { "hidden" }
        ));
    });
}

#[cfg(target_os = "windows")]
fn run_script(script: &Path, shown: bool) -> String {
    use std::os::windows::process::CommandExt;
    use std::process::{Command, Stdio};
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    let mut command = Command::new("powershell");
    command
        .args(script_args(script, shown))
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .creation_flags(CREATE_NO_WINDOW);
    let child = match command.spawn() {
        Ok(child) => child,
        Err(err) => return format!("PowerShell could not be started ({err}), so nothing changed."),
    };
    let (send, receive) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        let _ = send.send(child.wait_with_output());
    });
    match receive.recv_timeout(SCRIPT_WAIT) {
        Ok(Ok(output)) => {
            let text = String::from_utf8_lossy(&output.stdout).to_string();
            let said = last_line(&text);
            if output.status.success() {
                if said.is_empty() {
                    "The script finished.".to_string()
                } else {
                    format!("The script says: {said}")
                }
            } else {
                format!(
                    "The script did not finish the change ({}): {said}",
                    output.status
                )
            }
        }
        Ok(Err(err)) => format!("The script's answer could not be read ({err})."),
        Err(_) => {
            "The script did not answer within a minute; check again in Settings later.".to_string()
        }
    }
}

#[cfg(not(target_os = "windows"))]
fn run_script(_script: &Path, _shown: bool) -> String {
    "This is not Windows, so there are no logon tasks to change.".to_string()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hidden_unless_the_file_says_show() {
        assert!(!read_shown(None));
        assert!(!read_shown(Some("not json")));
        assert!(!read_shown(Some(r#"{"show":false}"#)));
        assert!(read_shown(Some(r#"{"show":true}"#)));
    }

    #[test]
    fn the_choice_picks_one_of_two_fixed_words() {
        assert_eq!(env_value(false), "hidden");
        assert_eq!(env_value(true), "shown");
        assert_eq!(script_switch(false), "-Apply");
        assert_eq!(script_switch(true), "-Show");
        let args = script_args(Path::new(r"C:\Atlas\scripts\hide-lane-window.ps1"), false);
        assert_eq!(args.first().map(String::as_str), Some("-NoProfile"));
        assert_eq!(args.last().map(String::as_str), Some("-Apply"));
        assert!(args.iter().any(|a| a == "-File"));
        assert_eq!(args.len(), 7);
    }

    #[test]
    fn the_last_sentence_is_what_the_script_did() {
        assert_eq!(
            last_line("a\n\n2 task(s) changed.\n\n"),
            "2 task(s) changed."
        );
        assert_eq!(last_line(""), "");
    }

    #[test]
    fn the_app_carries_the_repository_script_itself() {
        // The windowless form, not a stale copy of the -WindowStyle-only one.
        assert!(SCRIPT_TEXT.contains("$Headless   = '--headless'"));
        assert!(SCRIPT_TEXT.contains("[switch]$Apply"));
        assert!(needs_write(None));
        assert!(needs_write(Some("an older script")));
        assert!(!needs_write(Some(SCRIPT_TEXT)));
    }

    #[test]
    fn the_choice_is_applied_once_at_every_start() {
        let lib = include_str!("lib.rs");
        assert!(lib.contains("model_windows::spawn_startup_apply(&handle);"));
        let src = include_str!("model_windows.rs");
        // It uses the saved choice, so a "show" switch is never undone at start.
        let start = src.find("pub fn spawn_startup_apply").unwrap();
        let body = &src[start..start + 700];
        assert!(body.contains("let shown = is_shown(&handle);"));
        assert!(body.contains("run_script(&script, shown)"));
    }

    #[test]
    fn the_script_runs_with_no_window_of_its_own() {
        let src = include_str!("model_windows.rs");
        assert!(src.contains(".creation_flags(CREATE_NO_WINDOW)"));
    }
}
