//! Atlas Live's cloud and speak-up options (2026-12-19; `backend/jarvis_live_cloud.py`,
//! JARVIS-API "Atlas Live's cloud and speak-up options").
//!
//! Two narrow commands, Settings window only, each with ONE route:
//!
//! * [`get_live_cloud`] - `GET /api/live/cloud`: the four settings (where Live
//!   thinks, who hears and answers, how a cloud send is approved, when Atlas
//!   may speak up), their choices in the PC's own words, the free services and
//!   whether Live turns use any of it yet. A read; passed on unchanged.
//! * [`set_live_cloud`] - `POST /api/live/cloud {"setting", "choice"}`: change
//!   ONE setting. The PC decides: toward less cloud is instant, toward more
//!   raises its ONE `change_own_config` card and writes nothing before the
//!   yes. Held on a stale link (rule 4).
//!
//! Both values are checked here as short plain ids before anything is sent, so
//! a page cannot put a provider, a key or a long string into a stored setting;
//! whether the id is a real setting or choice is the PC's answer.

use std::time::Duration;

use tauri::{AppHandle, Manager};

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const LIVE_CLOUD_PATH: &str = "/api/live/cloud";

const READ_TIMEOUT: Duration = Duration::from_secs(15);
/// A looser change waits on the PC's approval card, which may be answered
/// minutes later.
const CARD_TIMEOUT: Duration = Duration::from_secs(15 * 60);

pub(crate) const MISSING: &str = "This PC's Atlas does not have Live's cloud settings yet. \
     Update the backend by running apply-patches.ps1, then try again.";
const STALE: &str = "The connection to Atlas is catching up, so nothing can be changed \
                     until it does.";

/// A short plain id: 1 to 40 characters of a-z, 0-9 and `_`.
pub(crate) fn plain_id(value: &str) -> Option<&str> {
    let v = value.trim();
    if v.is_empty()
        || v.len() > 40
        || !v
            .chars()
            .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '_')
    {
        return None;
    }
    Some(v)
}

/// The body of one change: the setting and the choice, both plain ids.
pub(crate) fn change_body(setting: &str, choice: &str) -> Result<serde_json::Value, String> {
    let bad = || "That is not a setting this app can send.".to_string();
    Ok(serde_json::json!({
        "setting": plain_id(setting).ok_or_else(bad)?,
        "choice": plain_id(choice).ok_or_else(bad)?,
    }))
}

/// A 2xx object is passed on unchanged (including `{"ok": false, "card": true}`
/// after a refused card); a missing route says so; every other refusal is the
/// PC's own sentence.
pub(crate) fn answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.is_object())
            .ok_or_else(|| "Atlas answered, but not in a way this app can read.".to_string());
    }
    if status == 404 {
        return Err(MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// `GET /api/live/cloud`.
#[tauri::command]
pub async fn get_live_cloud(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{LIVE_CLOUD_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    answer(status, &text)
}

/// `POST /api/live/cloud` - ONE setting's choice.
#[tauri::command]
pub async fn set_live_cloud(
    app: AppHandle,
    setting: String,
    choice: String,
) -> Result<serde_json::Value, String> {
    let body = change_body(&setting, &choice)?;
    if app.state::<crate::stream::StreamState>().link().stale {
        return Err(STALE.to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(CARD_TIMEOUT))?
        .post(format!("{base}{LIVE_CLOUD_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    answer(status, &text)
}

#[cfg(test)]
mod tests {
    use super::{answer, change_body, plain_id, LIVE_CLOUD_PATH, MISSING};

    #[test]
    fn the_route_is_the_agreed_one() {
        assert_eq!(LIVE_CLOUD_PATH, "/api/live/cloud");
    }

    #[test]
    fn a_change_sends_only_two_plain_ids() {
        assert_eq!(
            change_body("brain", "free").unwrap(),
            serde_json::json!({ "setting": "brain", "choice": "free" })
        );
        assert!(change_body("brain", "Free Cloud").is_err());
        assert!(change_body("", "free").is_err());
        assert!(change_body("brain", &"x".repeat(41)).is_err());
        assert_eq!(plain_id(" once_per_session "), Some("once_per_session"));
    }

    #[test]
    fn the_pcs_answer_is_passed_on_and_a_missing_route_is_said_in_words() {
        let got = answer(
            200,
            r#"{"ok": false, "card": true, "said": "Not changed."}"#,
        )
        .unwrap();
        assert_eq!(got["card"], true);
        assert_eq!(answer(404, "{}").unwrap_err(), MISSING);
        assert!(answer(200, "[]").is_err());
    }
}
