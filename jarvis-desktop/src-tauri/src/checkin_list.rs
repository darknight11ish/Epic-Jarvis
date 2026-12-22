//! Check-ins you write yourself (2026-12-12): the Settings card for the check-in
//! list. One route, `GET`/`POST /api/checkin-list` (`jarvis_checkin_list.py`; the
//! module installs it through its own drop-in folder, so no patch carries it).
//!
//! * [`get_checkin_list`] - the list, the switch and how often Atlas looks. A read.
//! * [`change_checkin_list`] - ONE change: turn it on or off, how often, add an
//!   item, remove an item, or look now. Turning it ON only ASKS: the PC raises ONE
//!   approval card and stays off unless a person says yes. Everything else is at
//!   once on the PC; this command never decides anything itself.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const CHECKIN_LIST_PATH: &str = "/api/checkin-list";

/// What a backend without `jarvis_checkin_list.py` is told.
pub(crate) const CHECKIN_LIST_MISSING: &str =
    "Your PC's Atlas has no check-in list yet - run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

/// A change this card may ask for. Anything else is refused here, before the PC.
const ACTIONS: [&str; 5] = ["enabled", "every_hours", "add", "remove", "run"];

const READ_TIMEOUT: Duration = Duration::from_secs(15);
/// "Look now" reads email, so it is given longer than a plain switch.
const WRITE_TIMEOUT: Duration = Duration::from_secs(45);

/// A read's answer: the PC's own body once it carries the `checkin_list` view.
pub(crate) fn view_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.get("checkin_list").is_some_and(|s| s.is_object()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": CHECKIN_LIST_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// A change's answer: the PC's own `message` and a fresh `checkin_list` view. A 202
/// (a card is waiting) is NOT a done change, and the PC's body says so itself.
pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| {
                v.get("message").is_some_and(|s| s.is_string())
                    && v.get("checkin_list").is_some_and(|s| s.is_object())
            })
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Err(CHECKIN_LIST_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// The one body a change sends: exactly one known key and its value.
pub(crate) fn change_body(
    action: &str,
    value: serde_json::Value,
) -> Result<serde_json::Value, String> {
    if !ACTIONS.contains(&action) {
        return Err("That is not a change the check-in list knows.".to_string());
    }
    let mut body = serde_json::Map::new();
    body.insert(action.to_string(), value);
    Ok(serde_json::Value::Object(body))
}

/// The list as it stands: `GET /api/checkin-list`. A read.
#[tauri::command]
pub async fn get_checkin_list(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{CHECKIN_LIST_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_answer(status, &body)
}

/// ONE change. Turning the list ON raises an approval card on the PC.
#[tauri::command]
pub async fn change_checkin_list(
    app: AppHandle,
    action: String,
    value: serde_json::Value,
) -> Result<serde_json::Value, String> {
    let body = change_body(&action, value)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{CHECKIN_LIST_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    change_answer(status, &text)
}

#[cfg(test)]
mod tests {
    use super::{change_answer, change_body, view_answer, CHECKIN_LIST_MISSING, CHECKIN_LIST_PATH};

    const VIEW: &str = r#"{"ok": true, "checkin_list": {"enabled": false, "every_hours": 6,
        "items": [{"id": "abc123", "text": "email from Sam", "can_check": true}]}}"#;

    #[test]
    fn the_real_view_is_passed_on_and_the_route_is_the_agreed_one() {
        let view: serde_json::Value = serde_json::from_str(VIEW).unwrap();
        assert_eq!(view_answer(200, VIEW).unwrap(), view);
        assert_eq!(CHECKIN_LIST_PATH, "/api/checkin-list");
    }

    #[test]
    fn a_change_sends_only_one_known_key() {
        assert_eq!(
            change_body("enabled", serde_json::json!(true)).unwrap(),
            serde_json::json!({ "enabled": true })
        );
        assert_eq!(
            change_body("add", serde_json::json!("my habits")).unwrap(),
            serde_json::json!({ "add": "my habits" })
        );
        assert!(change_body("approve", serde_json::json!(true)).is_err());
    }

    #[test]
    fn a_missing_module_is_said_in_words() {
        let got = view_answer(404, "{}").unwrap();
        assert_eq!(got["available"], false);
        assert_eq!(got["why"], CHECKIN_LIST_MISSING);
        assert_eq!(change_answer(404, "{}").unwrap_err(), CHECKIN_LIST_MISSING);
    }

    #[test]
    fn a_waiting_card_is_an_answer_and_an_unreadable_body_is_not() {
        let waiting = r#"{"ok": true, "waiting": true, "message": "Waiting for your approval.",
            "checkin_list": {"enabled": false}}"#;
        assert!(change_answer(202, waiting).is_ok());
        assert!(view_answer(200, r#"{"title": "x"}"#).is_err());
        assert!(change_answer(200, r#"{"message": "hi"}"#).is_err());
    }
}
