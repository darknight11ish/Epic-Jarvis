//! The answer-button choices (2026-12-14), and since 2026-12-26 the quiet chat
//! tools' four switches: whether Atlas's answers show buttons
//! to tap, how many options it offers, how much each says, whether it marks its
//! pick, how often it offers them, the "Something else" button, which questions
//! get buttons and how they are arranged. One route, `GET`/`POST
//! /api/answer-buttons` (`jarvis_answer_buttons.py`, served by the answer-style
//! drop-in, so no patch carries it).
//!
//! * [`get_answer_buttons`] - every choice with the PC's own labels and the one
//!   in force. A read, never a card.
//! * [`set_answer_buttons`] - ONE change, cardless: it changes how a question is
//!   worded and drawn, never what Atlas does. A button only ever types words.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const ANSWER_BUTTONS_PATH: &str = "/api/answer-buttons";

/// What a backend without the answer-button choices is told.
pub(crate) const ANSWER_BUTTONS_MISSING: &str =
    "Your PC's Atlas has no answer button settings yet - run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

/// The thirteen keys the PC accepts. Anything else is never sent.
pub(crate) const KEYS: [&str; 13] = [
    "show", "count", "detail", "pick", "often", "other", "kinds", "layout", "again", "follow",
    "reply", "side", "prices",
];

const READ_TIMEOUT: Duration = Duration::from_secs(15);
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);

/// A read's answer: the PC's own body once it carries the `settings` list.
pub(crate) fn view_settings(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.get("settings").is_some_and(|s| s.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": ANSWER_BUTTONS_MISSING }));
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
    if status == 404 {
        return Err(ANSWER_BUTTONS_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// The one-key body a change sends, or None for a key the PC does not have.
pub(crate) fn change_body(key: &str, value: &str) -> Option<serde_json::Value> {
    if !KEYS.contains(&key) {
        return None;
    }
    let mut body = serde_json::Map::new();
    body.insert(key.to_string(), serde_json::Value::from(value));
    Some(serde_json::Value::Object(body))
}

/// The choices as they stand: `GET /api/answer-buttons`. A read.
#[tauri::command]
pub async fn get_answer_buttons(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{ANSWER_BUTTONS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_settings(status, &body)
}

pub(crate) const NEEDS_INPUT_PATH: &str = "/api/needs-input";

/// "Needs input" (2026-12-21): the kept chats whose last message is Atlas
/// asking something, `GET /api/needs-input`. A read. While the private lists are
/// hidden nothing is listed (the titles are the owner's words); an older PC
/// without the route reads as an empty list.
pub(crate) fn needs_input_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.get("items").is_some_and(|s| s.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(
            serde_json::json!({ "ok": true, "items": [], "count": 0, "hidden": false,
                                     "why": ANSWER_BUTTONS_MISSING }),
        );
    }
    Err(backend_refusal(status, body))
}

#[tauri::command]
pub async fn get_needs_input(app: AppHandle) -> Result<serde_json::Value, String> {
    if crate::lock::private_hidden(&app) {
        return Ok(
            serde_json::json!({ "ok": true, "items": [], "count": 0, "hidden": true,
                                     "why": "Your private lists are hidden. Press Show first." }),
        );
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{NEEDS_INPUT_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    needs_input_answer(status, &body)
}

/// ONE change. Cardless.
#[tauri::command]
pub async fn set_answer_buttons(
    app: AppHandle,
    key: String,
    value: String,
) -> Result<serde_json::Value, String> {
    let body = change_body(&key, &value)
        .ok_or_else(|| "That is not one of the answer button settings.".to_string())?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{ANSWER_BUTTONS_PATH}"))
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
        change_answer, change_body, view_settings, ANSWER_BUTTONS_MISSING, ANSWER_BUTTONS_PATH,
    };

    const VIEW: &str = r#"{"ok": true, "title": "Answer buttons", "show": "on",
        "settings": [{"key": "count", "title": "How many options", "value": "auto",
        "choices": [{"id": "3", "label": "3 options"}]}]}"#;

    #[test]
    fn the_real_view_is_passed_on_and_the_route_is_the_agreed_one() {
        let view: serde_json::Value = serde_json::from_str(VIEW).unwrap();
        assert_eq!(view_settings(200, VIEW).unwrap(), view);
        assert_eq!(ANSWER_BUTTONS_PATH, "/api/answer-buttons");
    }

    #[test]
    fn needs_input_reads_a_list_and_an_older_pc_reads_as_empty() {
        let ok = r#"{"ok": true, "items": [], "count": 0}"#;
        assert!(super::needs_input_answer(200, ok).is_ok());
        assert!(super::needs_input_answer(200, "{}").is_err());
        assert_eq!(super::needs_input_answer(404, "").unwrap()["count"], 0);
        assert_eq!(super::NEEDS_INPUT_PATH, "/api/needs-input");
    }

    #[test]
    fn a_change_sends_one_known_key_only() {
        assert_eq!(
            change_body("count", "3"),
            Some(serde_json::json!({ "count": "3" }))
        );
        assert_eq!(change_body("colour", "red"), None);
    }

    #[test]
    fn an_older_pc_is_told_in_words() {
        let view = view_settings(404, "").unwrap();
        assert_eq!(view["available"], false);
        assert_eq!(view["why"], ANSWER_BUTTONS_MISSING);
        assert_eq!(change_answer(404, "").unwrap_err(), ANSWER_BUTTONS_MISSING);
    }

    #[test]
    fn a_change_needs_the_sentence_back() {
        assert!(change_answer(200, VIEW).is_err());
        let with_said = VIEW.replacen("\"ok\": true", "\"ok\": true, \"said\": \"Done.\"", 1);
        assert!(change_answer(200, &with_said).is_ok());
    }
}
