//! The floating progress box (progress style 3, on by default): a small
//! always-on-top window shown only while Atlas is working on something.
//!
//! This file reads `GET /api/task`'s `now` list (backend
//! `jarvis_task_control.now_items`: fixed titles, steps and times, never chat
//! or note text) and pushes it to the box's page. The page reads the theme and
//! may, since 2026-12-18, open ONE conversation window when the PC's turn
//! item names the conversation it came from (`open_conversation_window`: the
//! narrow `progress-box-open` grant, navigation only, App lock applies). It
//! sends, approves and changes nothing else. The on/off switch is this
//! computer's own, kept in `progress-box.json`.
//!
//! WHEN THE BOX SHOWS (2026-12-14, the owner: "the atlas background job window
//! even when blank remains open in the bottom right corner even though nothing
//! is running"). Two things kept it up with nothing going on:
//!   * a job the PC's own queue still calls "running" but that has not reported
//!     in for longer than the queue allows - backend `_job_items` flags it
//!     `stuck` - kept the list non-empty for as long as the row stayed, which
//!     has been weeks. A job that may be stuck is not work going on, so on its
//!     own it no longer keeps the box up. It is still listed when the box shows
//!     for something else, and Work still lists it with its Cancel.
//!   * a freshly built box was shown BEFORE its page was listening, so its first
//!     two seconds were an empty frame. The list is now sent before the box is
//!     shown, and the page has words of its own until the list arrives.
//!
//! Three ways to show it, from the two switches this computer keeps:
//! off (never), on (only while Atlas is working - the default), and on with
//! "keep it on screen" (always, saying "Nothing is running right now" when idle).

use std::path::PathBuf;
use std::time::Duration;

use serde_json::Value;
use tauri::{AppHandle, Emitter, Manager, PhysicalPosition};

use crate::commands;

pub const BOX_LABEL: &str = "progress-box";
const BOX_W: f64 = 320.0;
// 120 was a tight fit for TWO items once the turn item carries a real task
// label (2026-12-18): the item's header row now also holds "Open
// conversation", and a phone-sourced line says "from Android". 148 keeps two
// items and a one-line status visible without a scrollbar in the floating box.
const BOX_H: f64 = 148.0;
const BUSY_EVERY: Duration = Duration::from_secs(2);
const IDLE_EVERY: Duration = Duration::from_secs(4);
/// How many finished tasks the bar's Tasks panel is sent (2026-12-15).
const RECENT_SHOWN: usize = 20;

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

/// "Keep it on screen when nothing is running": off unless the file plainly
/// says on. Off is the owner's default - the box shows only while working.
fn read_always(raw: Option<&str>) -> bool {
    raw.and_then(|r| serde_json::from_str::<Value>(r).ok())
        .and_then(|v| v.get("always").and_then(Value::as_bool))
        .unwrap_or(false)
}

fn read_raw(app: &AppHandle) -> Option<String> {
    prefs_path(app)
        .ok()
        .and_then(|p| std::fs::read_to_string(p).ok())
}

fn is_on(app: &AppHandle) -> bool {
    read_on(read_raw(app).as_deref())
}

fn is_always(app: &AppHandle) -> bool {
    read_always(read_raw(app).as_deref())
}

/// Saves both switches together, so changing one never resets the other.
fn save(app: &AppHandle, on: bool, always: bool) -> Result<(), String> {
    let path = prefs_path(app)?;
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent)
            .map_err(|e| format!("unable to create {}: {e}", parent.display()))?;
    }
    std::fs::write(
        &path,
        serde_json::json!({ "on": on, "always": always }).to_string(),
    )
    .map_err(|e| format!("unable to save the progress box switch: {e}"))
}

/// True when an item is real work going on: anything but a job the PC itself
/// says may be stuck (backend `_job_items` sets `stuck` once a running job has
/// been silent past the queue's own limit).
fn is_active(item: &Value) -> bool {
    item.get("stuck").and_then(Value::as_bool) != Some(true)
}

/// What the box does this beat: `None` hides it, `Some(list)` shows that list.
///
/// * off: never shown;
/// * on (the default): shown only while at least one item is real work - a
///   list of nothing but possibly-stuck jobs is not work going on;
/// * on and "keep it on screen": always shown, even with an empty list.
pub fn decide(work: &[Value], on: bool, always: bool) -> Option<Vec<Value>> {
    if !on {
        return None;
    }
    if always || work.iter().any(is_active) {
        return Some(work.to_vec());
    }
    None
}

/// The items to show: `now` from the PC's answer, empty when there is none.
fn items(task: &Value) -> Vec<Value> {
    task.get("now")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default()
}

/// The Recent list from the PC's answer, newest first, at most
/// [`RECENT_SHOWN`] entries; empty from an older PC that sends none.
fn history(task: &Value) -> Vec<Value> {
    task.get("history")
        .and_then(Value::as_array)
        .map(|list| list.iter().take(RECENT_SHOWN).cloned().collect())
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

/// The one `now` item for a chat turn that is being worked on (`kind`
/// "answer"), unless the PC marks it as the phone's turn - or null. The
/// command bar draws it as the job card under its answer (job-card.js), only
/// when the owner turned job cards on. Same item, same words.
fn answer_item(work: &[Value]) -> Value {
    work.iter()
        .find(|item| {
            item.get("kind").and_then(Value::as_str) == Some("answer")
                && item.get("device").and_then(Value::as_str) != Some("phone")
        })
        .cloned()
        .unwrap_or(Value::Null)
}

#[tauri::command]
pub fn get_progress_box(app: AppHandle) -> bool {
    is_on(&app)
}

#[tauri::command]
pub fn set_progress_box(app: AppHandle, on: bool) -> Result<bool, String> {
    save(&app, on, is_always(&app))?;
    if !on {
        hide(&app);
    }
    Ok(on)
}

/// "Keep it on screen when nothing is running" - off to start.
#[tauri::command]
pub fn get_progress_box_always(app: AppHandle) -> bool {
    is_always(&app)
}

#[tauri::command]
pub fn set_progress_box_always(app: AppHandle, always: bool) -> Result<bool, String> {
    save(&app, is_on(&app), always)?;
    Ok(always)
}

async fn read_task(app: &AppHandle) -> Option<Value> {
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
    response.json::<Value>().await.ok()
}

fn hide(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(BOX_LABEL) {
        let _ = window.hide();
    }
}

/// Shows the box in the bottom right corner without taking the keyboard.
fn show(app: &AppHandle) -> Result<(), String> {
    let Some(_opening) = crate::windows::claim_open(BOX_LABEL) else {
        return Ok(());
    };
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
            let task = read_task(&app).await.unwrap_or(Value::Null);
            let all = items(&task);
            crate::emit_quickbar(&app, crate::events::PRESET_LOADING, preset_item(&all));
            // The bar's Tasks panel (2026-12-15): what runs, with its time
            // left, and what finished lately. Same read, no second request.
            crate::emit_quickbar(
                &app,
                crate::events::TASK_PROGRESS,
                // The mini agents' names, states and fixed phrases (2026-12-24);
                // null from an older PC, or with no job.
                serde_json::json!({"now": all, "history": history(&task), "agents": task["agents"]}),
            );
            crate::emit_quickbar(&app, crate::events::ANSWER_WORK, answer_item(&all));
            let wait = match decide(&all, is_on(&app), is_always(&app)) {
                None => {
                    hide(&app);
                    IDLE_EVERY
                }
                Some(work) => {
                    // The list goes FIRST, then the box: a box shown before its
                    // words arrive is the empty frame the owner saw.
                    let _ = app.emit_to(BOX_LABEL, "progress-box", &work);
                    if let Err(why) = show(&app) {
                        eprintln!("[progress] {why}");
                    }
                    let _ = app.emit_to(BOX_LABEL, "progress-box", &work);
                    if work.iter().any(is_active) {
                        BUSY_EVERY
                    } else {
                        IDLE_EVERY
                    }
                }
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
    fn the_bar_gets_only_its_own_answer_item() {
        let list = vec![
            json!({"kind": "job", "title": "A background job"}),
            json!({"kind": "answer", "title": "Thinking", "device": "phone"}),
            json!({"kind": "answer", "title": "GitHub: merging", "device": "desktop"}),
        ];
        assert_eq!(answer_item(&list)["title"], "GitHub: merging");
        assert!(
            answer_item(&list[..2]).is_null(),
            "the phone's turn is not the bar's"
        );
        let unmarked = vec![json!({"kind": "answer", "title": "Working"})];
        assert_eq!(answer_item(&unmarked)["title"], "Working");
        assert!(answer_item(&[]).is_null());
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
    fn keep_on_screen_is_off_unless_the_file_says_on() {
        assert!(!read_always(None));
        assert!(!read_always(Some("not json")));
        assert!(!read_always(Some(r#"{"on":true}"#)));
        assert!(read_always(Some(r#"{"on":true,"always":true}"#)));
    }

    #[test]
    fn the_box_shows_only_while_something_is_really_running() {
        let working = vec![json!({"kind": "job", "title": "Checking GitHub for news"})];
        let stuck = vec![json!({"kind": "job", "title": "A background job", "stuck": true})];
        // The default (on, not always): an empty list hides it ...
        assert!(decide(&[], true, false).is_none());
        // ... and so does a list of nothing but possibly-stuck jobs (2026-12-14).
        assert!(decide(&stuck, true, false).is_none());
        // Real work shows it, with the stuck job still listed beside it.
        let mixed = vec![working[0].clone(), stuck[0].clone()];
        assert_eq!(decide(&mixed, true, false).map(|l| l.len()), Some(2));
        assert_eq!(decide(&working, true, false).map(|l| l.len()), Some(1));
    }

    #[test]
    fn off_never_shows_and_always_shows_even_when_idle() {
        let working = vec![json!({"kind": "job", "title": "x"})];
        assert!(decide(&working, false, true).is_none());
        assert!(decide(&working, false, false).is_none());
        assert_eq!(decide(&[], true, true), Some(Vec::new()));
    }

    #[test]
    fn the_list_is_sent_before_the_box_is_shown() {
        let src = include_str!("progress_box.rs");
        let body = &src[src.find("Some(work) => {").expect("the show arm")..];
        let emit = body.find("emit_to(BOX_LABEL").expect("an emit");
        let show = body.find("show(&app)").expect("a show");
        assert!(
            emit < show,
            "the list must reach the page before the box shows"
        );
    }

    #[test]
    fn the_recent_list_is_capped_and_missing_means_empty() {
        assert!(history(&json!({})).is_empty());
        assert!(history(&json!({"history": "not a list"})).is_empty());
        let many: Vec<Value> = (0..30).map(|i| json!({"id": i})).collect();
        let got = history(&json!({ "history": many }));
        assert_eq!(got.len(), RECENT_SHOWN);
        assert_eq!(got[0]["id"], 0);
    }

    #[test]
    fn no_list_means_nothing_to_show() {
        assert!(items(&json!({})).is_empty());
        assert_eq!(items(&json!({"now": [{"title": "x"}]})).len(), 1);
    }
}
