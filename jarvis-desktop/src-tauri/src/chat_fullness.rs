//! "How full is this chat" (2026-12-13; backend jarvis_chat_fullness.py;
//! JARVIS-API.md "How full is this chat").
//!
//! The line under the chat is drawn by the page from its OWN history
//! (`chat-fullness.js`); nothing here counts anything. This file is the one
//! switch, "Show how full the chat is":
//!
//! * [`get_chat_fullness`] reads `GET /api/chat-fullness` - the quickbar, so it
//!   knows whether to draw the line, and Settings;
//! * [`set_chat_fullness`] sends `POST /api/chat-fullness {"enabled": bool}`,
//!   Settings window only. At once, no card either way and never held on a
//!   stale link: it only shows or hides a line.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const CHAT_FULLNESS_PATH: &str = "/api/chat-fullness";

/// What a backend without `jarvis_chat_fullness.py` is told. The page holds
/// the same words (`chat-fullness-settings.js`, `MISSING`).
pub(crate) const CHAT_FULLNESS_MISSING: &str =
    "Your PC's Atlas cannot show how full a chat is yet - run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const READ_TIMEOUT: Duration = Duration::from_secs(15);
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);

fn readable(v: &serde_json::Value) -> bool {
    v.get("enabled").is_some_and(|e| e.is_boolean())
}

/// [`get_chat_fullness`]'s reading: the PC's own body once it carries
/// `enabled`; `available: false` from a PC without the route; the PC's own
/// sentence otherwise.
pub(crate) fn view_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(readable)
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": CHAT_FULLNESS_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// The switch's answer: the same body as the read with `said`,
/// [`CHAT_FULLNESS_MISSING`] from an older PC, the PC's own sentence otherwise.
pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(readable)
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Err(CHAT_FULLNESS_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// The body of the one change there is: the switch.
pub(crate) fn change_body(enabled: Option<bool>) -> Result<serde_json::Value, String> {
    match enabled {
        Some(on) => Ok(serde_json::json!({ "enabled": on })),
        None => Err("Say whether the chat fullness line should be on or off.".to_string()),
    }
}

/// One change from the page, as ONE nested object (prompt_coach.rs's lesson).
#[derive(serde::Deserialize, Default, Debug)]
#[serde(default)]
pub struct ChatFullnessChange {
    pub enabled: Option<bool>,
}

/// The switch: `GET /api/chat-fullness`.
#[tauri::command]
pub async fn get_chat_fullness(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{CHAT_FULLNESS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_answer(status, &body)
}

/// The switch: `POST /api/chat-fullness`, sent by the page as
/// `{change: {enabled}}`. At once, no card.
#[tauri::command]
pub async fn set_chat_fullness(
    app: AppHandle,
    change: ChatFullnessChange,
) -> Result<serde_json::Value, String> {
    let body = change_body(change.enabled)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{CHAT_FULLNESS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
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
        change_answer, change_body, view_answer, CHAT_FULLNESS_MISSING, CHAT_FULLNESS_PATH,
    };

    #[test]
    fn the_switch_is_read_and_changed() {
        const VIEW: &str = r#"{"ok": true, "enabled": true, "max_exchanges": 10}"#;
        assert_eq!(CHAT_FULLNESS_PATH, "/api/chat-fullness");
        assert_eq!(view_answer(200, VIEW).unwrap()["enabled"], true);
        assert!(view_answer(200, r#"{"ok": true}"#).is_err());
        let old = view_answer(404, "").unwrap();
        assert_eq!(old["available"], false);
        assert_eq!(old["why"], CHAT_FULLNESS_MISSING);
        assert_eq!(
            change_body(Some(false)).unwrap(),
            serde_json::json!({"enabled": false})
        );
        assert!(change_body(None).is_err());
        assert_eq!(change_answer(200, VIEW).unwrap()["enabled"], true);
        assert_eq!(change_answer(404, "").unwrap_err(), CHAT_FULLNESS_MISSING);
    }
}
