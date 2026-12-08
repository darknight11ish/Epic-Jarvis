//! The floating progress box (progress style 3, on by default): a small
//! always-on-top window shown only while Atlas is working on something.
//!
//! This file reads `GET /api/task`'s `now` list (backend
//! `jarvis_task_control.now_items`: fixed titles, steps and times, never chat
//! or note text) and pushes it to the box's page. The page calls nothing but
//! the theme read. The on/off switch is this computer's own, kept in
//! `progress-box.json`.

use std::path::PathBuf;
use std::time::Duration;

use serde_json::Value;
use tauri::{AppHandle, Emitter, Manager, PhysicalPosition};

use crate::commands;

pub const BOX_LABEL: &str = "progress-box";
const BOX_W: f64 = 320.0;
const BOX_H: f64 = 120.0;
const BUSY_EVERY: Duration = Duration::from_secs(2);
const IDLE_EVERY: Duration = Duration::from_secs(4);

fn prefs_path(app: &AppHandle) -> Result<PathBuf, String> {
    let dir = app
        .path()
        .app_config_dir()
        .map_err(|e| format!("unable to resolve the app config dir: {e}"))?;
    Ok(dir.join("progress-box.json"))
}

/// On unless the file plainly says off.
fn read_on(raw: Option<&str>) -> bool {
    raw.and_then(|r| serde_json::from_str::<Value>(r).ok())
        .and_then(|v| v.get("on").and_then(Value::as_bool))
        .unwrap_or(true)
}

fn is_on(app: &AppHandle) -> bool {
    let raw = prefs_path(app)
        .ok()
        .and_then(|p| std::fs::read_to_string(p).ok());
    read_on(raw.as_deref())
}

/// The items to show: `now` from the PC's answer, empty when there is none.
fn items(task: &Value) -> Vec<Value> {
    task.get("now")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default()
}

/// The one `now` item that says a focus preset is loading (or waiting on its
/// card), or null. The command bar draws it as a line; the floating box draws
/// the whole list. Same item, same words: nothing is rewritten here.
fn preset_item(work: &[Value]) -> Value {
    work.iter()
        .find(|item| item.get("kind").and_then(Value::as_str) == Some("preset"))
        .cloned()
        .unwrap_or(Value::Null)
}

#[tauri::command]
pub fn get_progress_box(app: AppHandle) -> bool {
    is_on(&app)
}

#[tauri::command]
pub fn set_progress_box(app: AppHandle, on: bool) -> Result<bool, String> {
    let path = prefs_path(&app)?;
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent)
            .map_err(|e| format!("unable to create {}: {e}", parent.display()))?;
    }
    std::fs::write(&path, serde_json::json!({ "on": on }).to_string())
        .map_err(|e| format!("unable to save the progress box switch: {e}"))?;
    if !on {
        hide(&app);
    }
    Ok(on)
}

async fn read_now(app: &AppHandle) -> Option<Vec<Value>> {
    let base = commands::jarvis_base(app);
    let response = commands::jarvis_client(Some(Duration::from_secs(5)))
        .ok()?
        .get(format!("{base}/api/task"))
        .headers(commands::jarvis_headers(app).ok()?)
        .send()
        .await
        .ok()?;
    if !response.status().is_success() {
        return None;
    }
    Some(items(&response.json::<Value>().await.ok()?))
}

fn hide(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(BOX_LABEL) {
        let _ = window.hide();
    }
}

/// Shows the box in the bottom right corner without taking the keyboard.
fn show(app: &AppHandle) -> Result<(), String> {
    if let Some(window) = app.get_webview_window(BOX_LABEL) {
        return window.show().map_err(|e| e.to_string());
    }
    let window = tauri::WebviewWindowBuilder::new(
        app,
        BOX_LABEL,
        tauri::WebviewUrl::App("progress-box.html".into()),
    )
    .title("Atlas is working")
    .inner_size(BOX_W, BOX_H)
    .resizable(false)
    .maximizable(false)
    .minimizable(false)
    .decorations(false)
    .transparent(true)
    .always_on_top(true)
    .skip_taskbar(true)
    .shadow(false)
    .focused(false)
    .visible(false)
    .build()
    .map_err(|e| format!("unable to open the progress box: {e}"))?;
    if let Ok(Some(monitor)) = window.current_monitor() {
        let size = monitor.size();
        let scale = monitor.scale_factor();
        let at = monitor.position();
        let x = at.x + size.width as i32 - ((BOX_W + 16.0) * scale) as i32;
        let y = at.y + size.height as i32 - ((BOX_H + 64.0) * scale) as i32;
        let _ = window.set_position(PhysicalPosition::new(x, y));
    }
    window.show().map_err(|e| e.to_string())
}

/// Watches for work for as long as the app runs. An unreachable PC, or an
/// older one with no `now` list, simply means no box.
pub fn spawn(app: AppHandle) {
    tauri::async_runtime::spawn(async move {
        loop {
            // Always read: the command bar's preset line needs the list even
            // when the floating box is switched off. The box's own switch only
            // decides whether the box is drawn.
            let all = read_now(&app).await.unwrap_or_default();
            crate::emit_quickbar(&app, crate::events::PRESET_LOADING, preset_item(&all));
            let work = if is_on(&app) { all } else { Vec::new() };
            let wait = if work.is_empty() {
                hide(&app);
                IDLE_EVERY
            } else {
                if let Err(why) = show(&app) {
                    eprintln!("[progress] {why}");
                }
                let _ = app.emit_to(BOX_LABEL, "progress-box", &work);
                BUSY_EVERY
            };
            tokio::time::sleep(wait).await;
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn on_unless_the_file_says_off() {
        assert!(read_on(None));
        assert!(read_on(Some("not json")));
        assert!(!read_on(Some(r#"{"on":false}"#)));
    }

    #[test]
    fn the_bar_gets_only_the_preset_item() {
        let list = vec![
            json!({"kind": "answer", "title": "Thinking about your message"}),
            json!({"kind": "preset", "title": "Loading the \"General\" preset"}),
        ];
        assert_eq!(preset_item(&list)["kind"], "preset");
        assert!(preset_item(&list[..1]).is_null());
        assert!(preset_item(&[]).is_null());
    }

    #[test]
    fn no_list_means_nothing_to_show() {
        assert!(items(&json!({})).is_empty());
        assert_eq!(items(&json!({"now": [{"title": "x"}]})).len(), 1);
    }
}
