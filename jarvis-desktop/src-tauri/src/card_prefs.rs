//! "Approval cards" - how much of a card is shown at first (the owner's
//! request of 2026-10-09; backend/jarvis_card_summary.py, card-prefs.patch;
//! JARVIS-API.md section 127). The phone has had this; this is the desktop half.
//!
//! * [`get_card_prefs`] - `GET /api/card-prefs`: the mode, the choices, the
//!   other card settings and the PC's own words. A read.
//! * [`set_card_prefs`] - `POST /api/card-prefs` with ONE of `{"mode": ...}`,
//!   one other card setting or `{"reset": true}`, checked here first. Cosmetic in BOTH directions (it changes which words a card
//!   draws and nothing about the decision), so no card and no stale-link hold.
//!
//! An older PC with no such route (404) draws every card in full, as before.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const CARD_PREFS_PATH: &str = "/api/card-prefs";

/// The two choices (`jarvis_card_summary.MODES`). Anything else is refused.
pub(crate) const MODES: [&str; 2] = ["start_short", "always_full"];

/// What a backend without the route is told - the same words as the PC's.
pub(crate) const CARD_PREFS_MISSING: &str = "Your PC's Jarvis cannot keep this card setting yet - \
     run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const TIMEOUT: Duration = Duration::from_secs(10);

/// [`get_card_prefs`]'s reading of the answer.
pub(crate) fn prefs_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| {
                v.get("mode")
                    .and_then(|m| m.as_str())
                    .is_some_and(|m| MODES.contains(&m))
            })
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": CARD_PREFS_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// The other card settings (`jarvis_card_summary.OPTIONS`) and their values.
/// None of them can hide anything essential; there is no value that would.
pub(crate) const OPTIONS: [(&str, [&str; 2]); 4] = [
    ("rating_place", ["top", "bottom"]),
    ("reasons", ["card", "tap"]),
    ("text_size", ["normal", "large"]),
    ("ai_note", ["on", "off"]),
];

/// The one change [`set_card_prefs`] may send: `key` with `value`, where key
/// is "mode", one of [`OPTIONS`], or "reset" (value "true").
pub(crate) fn change_body(key: &str, value: &str) -> Result<serde_json::Value, String> {
    if key == "reset" && value == "true" {
        return Ok(serde_json::json!({ "reset": true }));
    }
    let known = if key == "mode" {
        MODES.contains(&value)
    } else {
        OPTIONS
            .iter()
            .any(|(id, values)| *id == key && values.contains(&value))
    };
    if !known {
        return Err("That is not one of the card settings.".to_string());
    }
    Ok(serde_json::json!({ key: value }))
}

#[tauri::command]
pub async fn get_card_prefs(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .get(format!("{base}{CARD_PREFS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    prefs_answer(status, &body)
}

#[tauri::command]
pub async fn set_card_prefs(
    app: AppHandle,
    key: String,
    value: String,
) -> Result<serde_json::Value, String> {
    let body = change_body(&key, &value)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .post(format!("{base}{CARD_PREFS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    if status == 404 {
        return Err(CARD_PREFS_MISSING.to_string());
    }
    if !(200..300).contains(&status) {
        return Err(backend_refusal(status, &text));
    }
    serde_json::from_str::<serde_json::Value>(&text)
        .ok()
        .filter(|v| v.is_object())
        .ok_or_else(|| UNREADABLE.to_string())
}

#[cfg(test)]
mod tests {
    use super::{change_body, prefs_answer, CARD_PREFS_MISSING};

    #[test]
    fn a_known_mode_is_read_and_anything_else_is_not() {
        let v = prefs_answer(200, r#"{"mode": "start_short"}"#).unwrap();
        assert_eq!(v["mode"], "start_short");
        assert!(prefs_answer(200, r#"{"mode": "loud"}"#).is_err());
        assert!(prefs_answer(200, "not json").is_err());
        assert!(prefs_answer(401, r#"{"error": "bad or missing X-Jarvis-Token"}"#).is_err());
        assert_eq!(prefs_answer(404, "").unwrap()["why"], CARD_PREFS_MISSING);
    }

    #[test]
    fn only_known_settings_can_be_sent() {
        assert_eq!(
            change_body("mode", "always_full").unwrap()["mode"],
            "always_full"
        );
        assert_eq!(
            change_body("text_size", "large").unwrap()["text_size"],
            "large"
        );
        assert_eq!(change_body("reset", "true").unwrap()["reset"], true);
        assert!(change_body("mode", "everything").is_err());
        assert!(change_body("text_size", "small").is_err());
        assert!(change_body("risk_rating", "off").is_err());
    }
}
