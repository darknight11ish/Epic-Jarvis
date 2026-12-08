//! The cloud dial (2026-12-08): when a question may go to a cloud model. One
//! route, `GET`/`POST /api/cloud-dial` (`jarvis_presets.py`).
//!
//! Two commands, Settings window only:
//!
//! * [`get_cloud_dial`] - the position, the PC's own names and words for all
//!   four, and the newest sends (when, which service and model, how long -
//!   never the text). A read, never held, never a card.
//! * [`set_cloud_dial`] - `{"mode": "off" | "ask" | "task" | "github"}`. The PC
//!   decides: a looser position raises its ONE `change_own_config` card, a
//!   tighter one is instant. "Off" is always sent; every other position is
//!   held while the event stream is stale (rule 4).

use std::time::Duration;

use tauri::{AppHandle, Manager};

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const CLOUD_DIAL_PATH: &str = "/api/cloud-dial";

/// The four positions, tightest first. Anything else is never sent.
const MODES: [&str; 4] = ["off", "ask", "task", "github"];

pub(crate) const CLOUD_DIAL_MISSING: &str =
    "Your PC's Jarvis has no cloud dial yet - run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Jarvis answered, but not in a way this app can read.";

const STALE: &str = "The link to Jarvis is not live, so nothing was changed. \
                     Turning the dial to Off still works.";

const READ_TIMEOUT: Duration = Duration::from_secs(15);
/// A looser position waits for the owner's card, which may take minutes.
const WRITE_TIMEOUT: Duration = Duration::from_secs(1_200);

fn missing(status: u16, body: &str) -> bool {
    status == 404
        || (status == 503
            && serde_json::from_str::<serde_json::Value>(body)
                .ok()
                .and_then(|v| v.get("available").and_then(|a| a.as_bool()))
                == Some(false))
}

/// The read's answer: the PC's own body once it carries a position and the list.
pub(crate) fn view_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| {
                v.get("mode").is_some_and(|m| m.is_string())
                    && v.get("modes").is_some_and(|m| m.is_array())
            })
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status, body) {
        return Ok(serde_json::json!({ "available": false, "why": CLOUD_DIAL_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// A change's answer: the PC's own body on a 2xx, its own sentence otherwise.
pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.is_object())
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status, body) {
        return Err(CLOUD_DIAL_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// One of the four positions, or a refusal.
pub(crate) fn dial_mode(mode: &str) -> Result<&'static str, String> {
    MODES
        .iter()
        .copied()
        .find(|m| *m == mode)
        .ok_or_else(|| "That is not a position of the cloud dial.".to_string())
}

#[tauri::command]
pub async fn get_cloud_dial(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{CLOUD_DIAL_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_answer(status, &body)
}

#[tauri::command]
pub async fn set_cloud_dial(app: AppHandle, mode: String) -> Result<serde_json::Value, String> {
    let mode = dial_mode(&mode)?;
    if mode != "off" && app.state::<crate::stream::StreamState>().link().stale {
        return Err(STALE.to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{CLOUD_DIAL_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "mode": mode }))
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    change_answer(status, &body)
}

#[cfg(test)]
mod tests {
    use super::{change_answer, dial_mode, view_answer, CLOUD_DIAL_MISSING, CLOUD_DIAL_PATH};

    const VIEW: &str = r#"{"mode": "ask", "name": "Ask every time", "why": "",
        "task_hours": 8, "modes": [], "available": true, "sends": []}"#;

    #[test]
    fn the_real_view_is_passed_on_unchanged() {
        let view: serde_json::Value = serde_json::from_str(VIEW).unwrap();
        assert_eq!(view_answer(200, VIEW).unwrap(), view);
        assert_eq!(CLOUD_DIAL_PATH, "/api/cloud-dial");
    }

    #[test]
    fn only_the_four_positions_are_ever_sent() {
        for mode in ["off", "ask", "task", "github"] {
            assert_eq!(dial_mode(mode).unwrap(), mode);
        }
        assert!(dial_mode("always").is_err());
        assert!(dial_mode("").is_err());
    }

    #[test]
    fn a_missing_route_is_said_in_words() {
        assert_eq!(view_answer(404, "{}").unwrap()["why"], CLOUD_DIAL_MISSING);
        assert_eq!(change_answer(404, "{}").unwrap_err(), CLOUD_DIAL_MISSING);
    }

    #[test]
    fn an_unreadable_body_is_never_read_as_a_position() {
        assert!(view_answer(200, r#"{"mode": "ask"}"#).is_err());
        assert!(change_answer(200, "[]").is_err());
    }
}
