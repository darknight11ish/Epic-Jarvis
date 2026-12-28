//! Modes (2026-12-27; backend `jarvis_modes.py`, docs/JARVIS-API.md "Modes"):
//! Brain -> Modes, and the mode label on the Atlas bar.
//!
//! * [`get_modes`] - `GET /api/modes`: every mode, the one that is on, and the
//!   choices an editor may offer. A read.
//! * [`modes_change`] - `POST /api/modes` with one of [`ACTIONS`]. Held on a
//!   stale link (rule 4). A mode never makes Atlas ask less or do more; one
//!   that loads a model raises the model switch's own card on the PC.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const MODES_PATH: &str = "/api/modes";

/// What a backend without the modes route is told.
pub(crate) const MODES_MISSING: &str =
    "Your PC's Atlas does not have modes here yet - update the backend on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

/// Starting a mode may wait a few seconds for the desktop screen to change.
const TIMEOUT: Duration = Duration::from_secs(30);

/// The only actions a window may send.
pub(crate) const ACTIONS: [&str; 9] = [
    "start", "off", "save", "hide", "show", "remove", "reset", "copy", "unrule",
];

pub(crate) fn action_allowed(body: &serde_json::Value) -> bool {
    body.get("action")
        .and_then(|a| a.as_str())
        .is_some_and(|a| ACTIONS.contains(&a))
}

fn parsed(body: &str) -> Option<serde_json::Value> {
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object())
}

/// A read's answer: the PC's body when it lists modes, a plain "not yet" for a
/// PC without the route, otherwise the PC's refusal.
pub(crate) fn read_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| v.get("modes").is_some_and(|c| c.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": MODES_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// A write's answer. A refusal the PC explains (`{"ok": false, ...}`) is passed
/// back as an answer so the page can say it in the PC's own words.
pub(crate) fn write_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if let Some(v) = parsed(body) {
        let explained = v.get("ok").and_then(|o| o.as_bool()) == Some(false)
            && (v.get("error").is_some_and(|e| e.is_string())
                || v.get("said").is_some_and(|e| e.is_string()));
        if (200..300).contains(&status) || explained {
            return Ok(v);
        }
    }
    if (200..300).contains(&status) {
        return Err(UNREADABLE.to_string());
    }
    if status == 404 {
        return Err(MODES_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// `GET /api/modes`. A read.
#[tauri::command]
pub async fn get_modes(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .get(format!("{base}{MODES_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    read_answer(status, &body)
}

/// `POST /api/modes`. Held while the event stream is stale.
#[tauri::command]
pub async fn modes_change(
    app: AppHandle,
    body: serde_json::Value,
) -> Result<serde_json::Value, String> {
    if !action_allowed(&body) {
        return Err("Not changed: unknown mode action.".to_string());
    }
    crate::brain::require_link_live(&app)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .post(format!("{base}{MODES_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    write_answer(status, &text)
}

#[cfg(test)]
mod tests {
    use super::{action_allowed, read_answer, write_answer, MODES_MISSING};

    #[test]
    fn only_the_listed_actions_are_sent() {
        assert!(action_allowed(&serde_json::json!({"action": "start"})));
        assert!(action_allowed(&serde_json::json!({"action": "save"})));
        assert!(!action_allowed(&serde_json::json!({"action": "lower"})));
        assert!(!action_allowed(&serde_json::json!({})));
    }

    #[test]
    fn answers_are_read_or_said_in_words() {
        assert_eq!(read_answer(404, "").unwrap()["why"], MODES_MISSING);
        assert!(read_answer(200, r#"{"ok": true}"#).is_err());
        assert!(read_answer(200, r#"{"ok": true, "modes": []}"#).is_ok());
        let body = r#"{"ok": false, "error": "there is no mode called x"}"#;
        assert_eq!(write_answer(404, body).unwrap()["ok"], false);
        assert_eq!(write_answer(404, "").unwrap_err(), MODES_MISSING);
    }
}
