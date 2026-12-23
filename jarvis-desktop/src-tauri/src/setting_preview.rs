//! The Settings search box's "Change" row (2026-12-22; backend
//! jarvis_setting_preview.py; JARVIS-API.md "Setting preview").
//!
//! Two commands, Settings window only (permissions/surfaces.toml):
//!
//! * [`preview_setting`] - `POST /api/setting-preview {"text"}`: what the
//!   sentence would change. The PC changes nothing.
//! * [`apply_setting`] - the Change button. It asks the preview again, then
//!   hands the SAME sentence to the Atlas bar, which sends it as ordinary chat:
//!   every approval card and refusal is chat's own. Held on a stale link.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{backend_unreachable, jarvis_base, jarvis_client, jarvis_headers};

pub(crate) const SETTING_PREVIEW_PATH: &str = "/api/setting-preview";

/// The PC's own limit (jarvis_setting_preview.MAX_TEXT).
const MAX_CHARS: usize = 200;
const TIMEOUT: Duration = Duration::from_secs(10);

/// The sentence as it is sent: one line, trimmed, or `None` when it is empty
/// or too long to be a setting change.
fn sentence(text: &str) -> Option<String> {
    let words = text.split_whitespace().collect::<Vec<_>>().join(" ");
    (!words.is_empty() && words.chars().count() <= MAX_CHARS).then_some(words)
}

/// The `change` object of an answer. Anything else - an older PC's 404, an
/// error, a page of HTML - is `null`: the box stays an ordinary search.
fn change_of(status: u16, body: &str) -> serde_json::Value {
    if status != 200 {
        return serde_json::Value::Null;
    }
    let change = serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .and_then(|v| v.get("change").cloned())
        .unwrap_or(serde_json::Value::Null);
    let named = |key: &str| change.get(key).and_then(|v| v.as_str()).is_some();
    if named("what") && named("to") {
        change
    } else {
        serde_json::Value::Null
    }
}

async fn ask(app: &AppHandle, words: &str) -> Result<serde_json::Value, String> {
    let base = jarvis_base(app);
    let response = jarvis_client(Some(TIMEOUT))?
        .post(format!("{base}{SETTING_PREVIEW_PATH}"))
        .headers(jarvis_headers(app)?)
        .json(&serde_json::json!({ "text": words }))
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    Ok(change_of(status, &body))
}

/// What `text` would change, or `null`. Changes nothing.
#[tauri::command]
pub async fn preview_setting(app: AppHandle, text: String) -> Result<serde_json::Value, String> {
    match sentence(&text) {
        Some(words) => ask(&app, &words).await,
        None => Ok(serde_json::Value::Null),
    }
}

/// The Change button: the Atlas bar opens and sends the sentence as chat.
#[tauri::command]
pub async fn apply_setting(app: AppHandle, text: String) -> Result<(), String> {
    crate::brain::require_link_live(&app)?;
    let words = sentence(&text).ok_or_else(|| "That is too long to send.".to_string())?;
    // Only a sentence the PC still reads as one setting change goes through
    // here: this is not a general "send anything as the owner" door.
    if ask(&app, &words).await?.is_null() {
        return Err("Atlas no longer reads that as a settings change.".to_string());
    }
    crate::windows::show_quickbar(&app)?;
    crate::emit_quickbar(&app, crate::events::RUN_SETTING, words);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::{change_of, sentence};

    #[test]
    fn only_a_named_change_is_passed_on() {
        let good = r#"{"ok":true,"change":{"what":"Web search","to":"off","now":"on"}}"#;
        assert_eq!(change_of(200, good)["to"], "off");
        assert!(change_of(404, good).is_null());
        assert!(change_of(200, r#"{"ok":true,"change":null}"#).is_null());
        assert!(change_of(200, r#"{"change":{"what":"x"}}"#).is_null());
        assert!(change_of(200, "<html>").is_null());
    }

    #[test]
    fn a_sentence_is_one_bounded_line() {
        assert_eq!(
            sentence("  turn off\n web search ").as_deref(),
            Some("turn off web search")
        );
        assert!(sentence("   ").is_none());
        assert!(sentence(&"x".repeat(201)).is_none());
    }
}
