//! The update's one choice and the last failed check, on the Settings Updates
//! card (JARVIS-API section 158.6). Two calls to the PC's own backend; nothing
//! here starts, approves or installs anything.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

const STATUS_PATH: &str = "/api/update/status";
const SETTING_PATH: &str = "/api/update/setting";
const TIMEOUT: Duration = Duration::from_secs(30);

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
    use super::setting_body;

    #[test]
    fn trimming_can_only_be_switched_off_from_here() {
        assert_eq!(setting_body(None, Some(false)), serde_json::json!({}));
        assert_eq!(
            setting_body(Some("undo".to_string()), Some(true)),
            serde_json::json!({"on_failed_check": "undo", "trim_backups": false})
        );
    }
}
