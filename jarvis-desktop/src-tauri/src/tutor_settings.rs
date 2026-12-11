//! The "teach me" choices (2026-12-09): piece size, hints before the answer,
//! depth and (2026-12-11) how much to cover (quick, normal, deep). One route, `GET`/`POST /api/tutor-settings` (`jarvis_tutor_prefs.py`;
//! the module installs it through its own drop-in folder, so no patch carries it).
//!
//! * [`get_tutor_settings`] - the three settings with the PC's own labels and the
//!   choice in force. A read, never a card.
//! * [`set_tutor_settings`] - ONE change, cardless: it changes only how a lesson is
//!   paced. Marking is as strict at every setting, and a model answer can never
//!   change it - there is no model tool for this, only this command.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const TUTOR_SETTINGS_PATH: &str = "/api/tutor-settings";

/// What a backend without `jarvis_tutor_prefs.py` is told.
pub(crate) const TUTOR_SETTINGS_MISSING: &str =
    "Your PC's Atlas has no teaching settings yet - run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const READ_TIMEOUT: Duration = Duration::from_secs(15);
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);

fn missing(code: u16) -> bool {
    code == 404
}

/// A read's answer: the PC's own body once it carries the `settings` list.
pub(crate) fn view_settings(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.get("settings").is_some_and(|s| s.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status) {
        return Ok(serde_json::json!({ "available": false, "why": TUTOR_SETTINGS_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// A change's answer: the PC's own body (with `settings` and the sentence `said`).
pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| {
                v.get("settings").is_some_and(|s| s.is_array())
                    && v.get("said").is_some_and(|s| s.is_string())
            })
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status) {
        return Err(TUTOR_SETTINGS_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// The one body a change sends: only what was given.
pub(crate) fn change_body(
    chunk: Option<&str>,
    hints: Option<&str>,
    depth: Option<&str>,
    length: Option<&str>,
) -> serde_json::Value {
    let mut body = serde_json::Map::new();
    for (key, value) in [
        ("chunk", chunk),
        ("hints", hints),
        ("depth", depth),
        ("length", length),
    ] {
        if let Some(v) = value {
            body.insert(key.to_string(), serde_json::Value::from(v));
        }
    }
    serde_json::Value::Object(body)
}

/// The choices as they stand: `GET /api/tutor-settings`. A read.
#[tauri::command]
pub async fn get_tutor_settings(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{TUTOR_SETTINGS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_settings(status, &body)
}

/// ONE change. Cardless.
#[tauri::command]
pub async fn set_tutor_settings(
    app: AppHandle,
    chunk: Option<String>,
    hints: Option<String>,
    depth: Option<String>,
    length: Option<String>,
) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{TUTOR_SETTINGS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&change_body(
            chunk.as_deref(),
            hints.as_deref(),
            depth.as_deref(),
            length.as_deref(),
        ))
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    change_answer(status, &body)
}

#[cfg(test)]
mod tests {
    use super::{
        change_answer, change_body, view_settings, TUTOR_SETTINGS_MISSING, TUTOR_SETTINGS_PATH,
    };

    const VIEW: &str = r#"{"ok": true, "title": "Teaching", "chunk": "short", "hints": 2,
        "depth": "normal", "settings": [{"key": "chunk", "title": "Piece size", "value": "short",
        "choices": [{"id": "short", "label": "Short pieces"}]}]}"#;

    #[test]
    fn the_real_view_is_passed_on_and_the_route_is_the_agreed_one() {
        let view: serde_json::Value = serde_json::from_str(VIEW).unwrap();
        assert_eq!(view_settings(200, VIEW).unwrap(), view);
        assert_eq!(TUTOR_SETTINGS_PATH, "/api/tutor-settings");
    }

    #[test]
    fn a_change_sends_only_what_was_given() {
        assert_eq!(
            change_body(Some("long"), None, None, None),
            serde_json::json!({ "chunk": "long" })
        );
        assert_eq!(
            change_body(None, Some("1"), Some("beginner"), None),
            serde_json::json!({ "hints": "1", "depth": "beginner" })
        );
        assert_eq!(
            change_body(None, None, None, Some("deep")),
            serde_json::json!({ "length": "deep" })
        );
    }

    #[test]
    fn a_missing_module_is_said_in_words() {
        let got = view_settings(404, "{}").unwrap();
        assert_eq!(got["available"], false);
        assert_eq!(got["why"], TUTOR_SETTINGS_MISSING);
        assert_eq!(
            change_answer(404, "{}").unwrap_err(),
            TUTOR_SETTINGS_MISSING
        );
    }

    #[test]
    fn an_unreadable_body_is_never_drawn_as_a_choice() {
        assert!(view_settings(200, r#"{"chunk": "short"}"#).is_err());
        assert!(change_answer(200, r#"{"settings": []}"#).is_err());
        assert!(change_answer(200, r#"{"settings": [], "said": "Saved."}"#).is_ok());
    }
}
