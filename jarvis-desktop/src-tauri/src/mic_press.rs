//! "Mic button while Atlas is busy" (2026-12-21): queue the message (the
//! default), stop speaking and listen, or do nothing until finished. The PC
//! holds the one value (`GET`/`POST /api/mic-press`, `jarvis_mic_press.py`),
//! shared with the phone.
//!
//! A change from this window's Settings is the owner's own tap and goes at
//! once; a change asked for in chat raises an approval card on the PC.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const MIC_PRESS_PATH: &str = "/api/mic-press";

/// What a PC without the route is told.
pub(crate) const MIC_PRESS_MISSING: &str = "Your PC's Atlas has no microphone-button choice yet - \
                                            run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const TIMEOUT: Duration = Duration::from_secs(20);

/// The PC's answer, once it names one of the three choices.
pub(crate) fn answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| {
                matches!(
                    v.get("mode").and_then(|m| m.as_str()),
                    Some("queue" | "stop" | "wait")
                )
            })
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Err(MIC_PRESS_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// The choice as it stands. A read.
#[tauri::command]
pub async fn get_mic_press(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .get(format!("{base}{MIC_PRESS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    answer(status, &response.text().await.unwrap_or_default())
}

/// The owner's tap in Settings.
#[tauri::command]
pub async fn set_mic_press(app: AppHandle, mode: String) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .post(format!("{base}{MIC_PRESS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "mode": mode }))
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    answer(status, &response.text().await.unwrap_or_default())
}

#[cfg(test)]
mod tests {
    use super::{answer, MIC_PRESS_MISSING, MIC_PRESS_PATH};

    #[test]
    fn only_one_of_the_three_choices_is_read_as_an_answer() {
        assert_eq!(MIC_PRESS_PATH, "/api/mic-press");
        for mode in ["queue", "stop", "wait"] {
            let body = format!(r#"{{"ok": true, "mode": "{mode}"}}"#);
            assert_eq!(answer(200, &body).unwrap()["mode"], mode);
        }
        assert!(answer(200, r#"{"mode": "shout"}"#).is_err());
        assert_eq!(answer(404, "{}").unwrap_err(), MIC_PRESS_MISSING);
    }
}
