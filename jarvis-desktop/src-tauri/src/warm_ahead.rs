//! "Warm up while I type" (2026-12-21; `jarvis_warm_ahead.py`).
//!
//! * [`get_warm_ahead`] / [`set_warm_ahead`] - the switch, `GET`/`POST
//!   /api/warm-ahead`. Settings window.
//! * [`warm_ahead_typing`] - the bar's one message when typing starts, `POST
//!   /api/warm-ahead/typing`: the chat SO FAR (never what is in the box), so
//!   the PC's own model is awake and has read it. The PC does nothing when the
//!   switch is off.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const WARM_AHEAD_PATH: &str = "/api/warm-ahead";
pub(crate) const WARM_AHEAD_TYPING_PATH: &str = "/api/warm-ahead/typing";

pub(crate) const WARM_AHEAD_MISSING: &str =
    "Your PC's Atlas has no warm-up setting yet - run apply-patches.ps1 on the PC.";
const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const TIMEOUT: Duration = Duration::from_secs(15);

/// The PC's own state body (`on` is required), or `available: false` from a PC
/// without the route.
pub(crate) fn view_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.get("on").is_some_and(|o| o.is_boolean()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": WARM_AHEAD_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// The body of the typing message: only these four fields.
pub(crate) fn typing_body(
    messages: serde_json::Value,
    conversation_id: Option<&str>,
    temporary: bool,
    private: bool,
) -> serde_json::Value {
    let mut body = serde_json::json!({ "messages": messages });
    if let Some(id) = conversation_id {
        body["conversation_id"] = id.into();
    }
    if temporary {
        body["temporary"] = true.into();
    }
    if private {
        body["private"] = true.into();
    }
    body
}

#[tauri::command]
pub async fn get_warm_ahead(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .get(format!("{base}{WARM_AHEAD_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_answer(status, &body)
}

#[tauri::command]
pub async fn set_warm_ahead(app: AppHandle, on: bool) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .post(format!("{base}{WARM_AHEAD_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "on": on }))
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    match view_answer(status, &body)? {
        v if v.get("available") == Some(&serde_json::Value::Bool(false)) => {
            Err(WARM_AHEAD_MISSING.to_string())
        }
        v => Ok(v),
    }
}

#[tauri::command]
pub async fn warm_ahead_typing(
    app: AppHandle,
    messages: serde_json::Value,
    conversation_id: Option<String>,
    temporary: Option<bool>,
    private: Option<bool>,
) -> Result<(), String> {
    let base = jarvis_base(&app);
    // A warm-up is only ever a bonus: whatever the PC answers is not shown.
    jarvis_client(Some(TIMEOUT))?
        .post(format!("{base}{WARM_AHEAD_TYPING_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&typing_body(
            messages,
            conversation_id.as_deref(),
            temporary.unwrap_or(false),
            private.unwrap_or(false),
        ))
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::{typing_body, view_answer, WARM_AHEAD_MISSING};

    #[test]
    fn only_a_real_state_is_read_and_a_missing_route_is_said() {
        assert!(view_answer(200, r#"{"on": false}"#).is_ok());
        assert!(view_answer(200, r#"{"ok": true}"#).is_err());
        let got = view_answer(404, "{}").unwrap();
        assert_eq!(got["why"], WARM_AHEAD_MISSING);
    }

    #[test]
    fn the_typing_message_carries_only_the_history_and_the_chat_it_belongs_to() {
        let body = typing_body(serde_json::json!([]), Some("c1"), false, true);
        assert_eq!(
            body,
            serde_json::json!({ "messages": [], "conversation_id": "c1", "private": true })
        );
    }
}
