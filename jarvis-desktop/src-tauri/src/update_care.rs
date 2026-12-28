//! The update's one choice and the last failed check, on the Settings Updates
//! card (JARVIS-API section 158.6). Two calls to the PC's own backend; nothing
//! here starts, approves or installs anything.
//!
//! It also shows one notice when an extra check that ran after an update
//! failed (`tools/update_backend.py`, `later-checks.json`).

use std::path::Path;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

const STATUS_PATH: &str = "/api/update/status";
const SETTING_PATH: &str = "/api/update/setting";
const TIMEOUT: Duration = Duration::from_secs(30);

/// Written in the backend folder by `tools/update_backend.py`.
const LATER_FILE: [&str; 2] = ["_jarvis-logs", "later-checks.json"];
const LATER_LOOK_EVERY: Duration = Duration::from_secs(60);
/// Longer than the late checks ever take, so "still running" after this means
/// they were cut off (the PC was shut down, say).
const LATER_TOO_LONG_SECS: f64 = 2.0 * 3600.0;

/// The notice this `later-checks.json` asks for, or `None`.
fn late_notice(text: &str, now: f64) -> Option<String> {
    let doc: serde_json::Value = serde_json::from_str(text).ok()?;
    if doc["told"].as_bool() == Some(true) {
        return None;
    }
    match doc["state"].as_str()? {
        "failed" => Some(
            doc["plain"]
                .as_str()
                .unwrap_or("An extra check failed after the update, which was kept.")
                .to_string(),
        ),
        "running" if now - doc["started_at"].as_f64()? > LATER_TOO_LONG_SECS => Some(
            "The extra checks for the last update did not finish. The update was kept.".to_string(),
        ),
        _ => None,
    }
}

/// The same file with `told` set, so one result is one notice.
fn marked_told(text: &str) -> Option<String> {
    let mut doc: serde_json::Value = serde_json::from_str(text).ok()?;
    doc.as_object_mut()?
        .insert("told".to_string(), serde_json::Value::Bool(true));
    serde_json::to_string(&doc).ok()
}

/// Looks once a minute, for as long as the app is open.
pub async fn watch_later_checks(app: AppHandle) {
    loop {
        tokio::time::sleep(LATER_LOOK_EVERY).await;
        let Some(backend) = crate::backend_update::locate(&app).backend else {
            continue;
        };
        let path = Path::new(&backend).join(LATER_FILE[0]).join(LATER_FILE[1]);
        let Ok(text) = std::fs::read_to_string(&path) else {
            continue;
        };
        let now = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map_or(0.0, |d| d.as_secs_f64());
        let Some(words) = late_notice(&text, now) else {
            continue;
        };
        // Marked first: a file that cannot be written must not repeat the
        // notice every minute.
        if let Some(told) = marked_told(&text) {
            if std::fs::write(&path, told).is_ok() {
                crate::commands::notify_guarded(&app, "Atlas update check", &words, None);
            }
        }
    }
}

/// `GET /api/update/status`, passed on as the PC said it.
#[tauri::command]
pub async fn get_update_care(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .get(format!("{base}{STATUS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    answer(status, &body)
}

/// `POST /api/update/setting`: what to do when a check fails, and switching the
/// automatic trim of old update copies off (on is only ever its card).
#[tauri::command]
pub async fn set_update_care(
    app: AppHandle,
    on_failed_check: Option<String>,
    stop_trimming: Option<bool>,
) -> Result<serde_json::Value, String> {
    let body = setting_body(on_failed_check, stop_trimming);
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .post(format!("{base}{SETTING_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    answer(status, &body)
}

fn setting_body(on_failed_check: Option<String>, stop_trimming: Option<bool>) -> serde_json::Value {
    let mut body = serde_json::Map::new();
    if let Some(choice) = on_failed_check {
        body.insert("on_failed_check".to_string(), serde_json::json!(choice));
    }
    if stop_trimming == Some(true) {
        body.insert("trim_backups".to_string(), serde_json::json!(false));
    }
    serde_json::Value::Object(body)
}

fn answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str(body)
            .map_err(|_| "Atlas answered, but not in a way this app can read.".to_string());
    }
    Err(backend_refusal(status, body))
}

#[cfg(test)]
mod tests {
    use super::{late_notice, marked_told, setting_body};

    #[test]
    fn a_late_check_is_noticed_once_and_only_when_it_needs_saying() {
        let failed = r#"{"state":"failed","plain":"1 extra check failed."}"#;
        assert_eq!(
            late_notice(failed, 0.0).as_deref(),
            Some("1 extra check failed.")
        );
        assert_eq!(late_notice(&marked_told(failed).unwrap(), 0.0), None);
        assert_eq!(late_notice(r#"{"state":"passed"}"#, 0.0), None);
        let running = r#"{"state":"running","started_at":1000.0}"#;
        assert_eq!(late_notice(running, 1000.0 + 60.0), None);
        assert!(late_notice(running, 1000.0 + 3.0 * 3600.0).is_some());
        assert_eq!(late_notice("not json", 0.0), None);
    }

    #[test]
    fn trimming_can_only_be_switched_off_from_here() {
        assert_eq!(setting_body(None, Some(false)), serde_json::json!({}));
        assert_eq!(
            setting_body(Some("undo".to_string()), Some(true)),
            serde_json::json!({"on_failed_check": "undo", "trim_backups": false})
        );
    }
}
