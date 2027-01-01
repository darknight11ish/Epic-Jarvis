//! "How Atlas is doing" (2026-12-31): the voice and Live timing page (backend
//! jarvis_speed.py; JARVIS-API.md "Voice and Live stats").
//!
//! The PC keeps the numbers and works out the totals; this file only asks for
//! them and, on the owner's button, deletes the history. Both are the Brain
//! window's only. Nothing is kept here and no words ever pass through.

use std::time::Duration;

use tauri::AppHandle;

use crate::brain::require_link_live;
use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const STATS_PATH: &str = "/api/voice-stats";
pub(crate) const DELETE_PATH: &str = "/api/voice-stats/delete";
pub(crate) const RECORDING_PATH: &str = "/api/voice-stats/recording";

/// What a backend without the page is told. `voice-stats.js` holds the same
/// words (`MISSING`).
pub(crate) const MISSING: &str =
    "Your PC's Atlas cannot show this yet - run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const TIMEOUT: Duration = Duration::from_secs(20);

/// The totals: the PC's own body once it says `available`.
pub(crate) fn view_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if status == 404 || status == 501 {
        return Ok(serde_json::json!({ "available": false, "why": MISSING }));
    }
    if !(200..300).contains(&status) {
        return Err(backend_refusal(status, body));
    }
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.get("available").is_some_and(|a| a.is_boolean()))
        .ok_or_else(|| UNREADABLE.to_string())
}

/// The delete's answer: the PC's `said`, or its own refusal.
pub(crate) fn delete_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if status == 404 || status == 501 {
        return Err(MISSING.to_string());
    }
    if !(200..300).contains(&status) {
        return Err(backend_refusal(status, body));
    }
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.get("ok").and_then(|o| o.as_bool()) == Some(true))
        .ok_or_else(|| UNREADABLE.to_string())
}

/// `GET /api/voice-stats`.
#[tauri::command]
pub async fn get_voice_stats(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .get(format!("{base}{STATS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_answer(status, &body)
}

/// `POST /api/voice-stats/delete`. The page asks "are you sure" first; held
/// on a stale link like every other change.
#[tauri::command]
pub async fn delete_voice_stats(app: AppHandle) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .post(format!("{base}{DELETE_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({}))
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    delete_answer(status, &body)
}

/// `POST /api/voice-stats/recording`. Off is immediate; on raises an approval
/// card on the PC, so turning on is held on a stale link.
#[tauri::command]
pub async fn set_voice_stats_recording(
    app: AppHandle,
    enabled: bool,
) -> Result<serde_json::Value, String> {
    if enabled {
        require_link_live(&app)?;
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .post(format!("{base}{RECORDING_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "enabled": enabled }))
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    // The same shape as the delete: `ok`, or the PC's own refusal.
    delete_answer(status, &body)
}

#[cfg(test)]
mod tests {
    use super::{delete_answer, view_answer, MISSING};

    #[test]
    fn the_totals_and_the_delete_are_read() {
        assert_eq!(
            view_answer(200, r#"{"available": true, "days": 7}"#).unwrap()["days"],
            7
        );
        assert!(view_answer(200, r#"{"days": 7}"#).is_err());
        let old = view_answer(404, "").unwrap();
        assert_eq!(old["available"], false);
        assert_eq!(old["why"], MISSING);
        assert_eq!(delete_answer(200, r#"{"ok": true}"#).unwrap()["ok"], true);
        assert!(delete_answer(200, r#"{"ok": false}"#).is_err());
        assert_eq!(delete_answer(501, "").unwrap_err(), MISSING);
    }
}
