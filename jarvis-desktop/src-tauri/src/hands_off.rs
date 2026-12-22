//! Settings -> "Hands off, you take over" (2026-12-19; backend
//! jarvis_hands_off.py, `GET/POST /api/hands-off`).
//!
//! While Atlas is clicking and typing in another program for the owner, his own
//! mouse or key stops it before its next step, and Esc twice ends the job. The
//! listening itself is the PC backend's (two low-level hooks, only while a job
//! runs); this module is only the Settings card's two commands:
//!
//! * [`get_hands_off`] reads `GET /api/hands-off`: the switch and what happens
//!   after a takeover (`"ask"` or `"resume"`).
//! * [`set_hands_off`] sends `POST /api/hands-off` with `{"enabled"}` and/or
//!   `{"after"}`.
//!
//! NEITHER IS HELD ON A STALE LINK AND NEITHER RAISES A CARD: ON only adds a way
//! for the owner to stop Atlas, OFF puts jobs back as they were (Stop everything
//! still stops them), and "carry on by itself" only continues the job the owner
//! already approved, re-reading the window before every step. Settings window
//! only (permissions/surfaces.toml).

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const HANDS_OFF_PATH: &str = "/api/hands-off";

/// What a backend without `jarvis_hands_off.py` is told. The page holds the
/// same words (`hands-off-settings.js`, `MISSING`).
pub(crate) const HANDS_OFF_MISSING: &str =
    "Your PC's Atlas cannot do Hands off yet - run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const READ_TIMEOUT: Duration = Duration::from_secs(15);
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);

/// The two answers after a takeover the PC knows.
const AFTER_CHOICES: [&str; 2] = ["ask", "resume"];

fn readable(v: &serde_json::Value) -> bool {
    v.get("enabled").is_some_and(|e| e.is_boolean())
        && v.get("after")
            .and_then(|a| a.as_str())
            .is_some_and(|a| AFTER_CHOICES.contains(&a))
}

/// [`get_hands_off`]'s reading: the PC's own body once it carries `enabled` and
/// a known `after`; `available: false` from a PC without the route; the PC's
/// own sentence otherwise.
pub(crate) fn view_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(readable)
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": HANDS_OFF_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// A change's answer: the same body as the read with `said`,
/// [`HANDS_OFF_MISSING`] from an older PC, the PC's own sentence otherwise.
pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(readable)
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Err(HANDS_OFF_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// The body of one change: the switch, the after-takeover choice, or both.
pub(crate) fn change_body(change: &HandsOffChange) -> Result<serde_json::Value, String> {
    let mut body = serde_json::Map::new();
    if let Some(on) = change.enabled {
        body.insert("enabled".into(), serde_json::Value::Bool(on));
    }
    if let Some(after) = change.after.as_deref() {
        if !AFTER_CHOICES.contains(&after) {
            return Err("Choose \"ask me first\" or \"carry on by itself\".".to_string());
        }
        body.insert("after".into(), serde_json::Value::String(after.to_string()));
    }
    if body.is_empty() {
        return Err("Say whether Hands off should be on or off.".to_string());
    }
    Ok(serde_json::Value::Object(body))
}

/// One change from the page, as ONE nested object (prompt_coach.rs's lesson).
#[derive(serde::Deserialize, Default, Debug)]
#[serde(default)]
pub struct HandsOffChange {
    pub enabled: Option<bool>,
    pub after: Option<String>,
}

/// The switch and the choice: `GET /api/hands-off`.
#[tauri::command]
pub async fn get_hands_off(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{HANDS_OFF_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_answer(status, &body)
}

/// One change: `POST /api/hands-off`, sent by the page as
/// `{change: {enabled?, after?}}`. At once, no card.
#[tauri::command]
pub async fn set_hands_off(
    app: AppHandle,
    change: HandsOffChange,
) -> Result<serde_json::Value, String> {
    let body = change_body(&change)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{HANDS_OFF_PATH}"))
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
        change_answer, change_body, view_answer, HandsOffChange, HANDS_OFF_MISSING, HANDS_OFF_PATH,
    };

    const VIEW: &str = r#"{"ok": true, "enabled": false, "after": "ask", "resume_after_s": 3.0}"#;

    #[test]
    fn the_switch_and_the_choice_are_read() {
        assert_eq!(HANDS_OFF_PATH, "/api/hands-off");
        let v = view_answer(200, VIEW).unwrap();
        assert_eq!(v["enabled"], false);
        assert_eq!(v["after"], "ask");
        // No switch, or an after-takeover word this app does not know: unread.
        assert!(view_answer(200, r#"{"ok": true, "after": "ask"}"#).is_err());
        assert!(view_answer(200, r#"{"ok": true, "enabled": true, "after": "later"}"#).is_err());
        let old = view_answer(404, "").unwrap();
        assert_eq!(old["available"], false);
        assert_eq!(old["why"], HANDS_OFF_MISSING);
    }

    #[test]
    fn a_change_is_one_object_with_known_words() {
        let on = HandsOffChange {
            enabled: Some(true),
            after: None,
        };
        assert_eq!(
            change_body(&on).unwrap(),
            serde_json::json!({"enabled": true})
        );
        let resume = HandsOffChange {
            enabled: None,
            after: Some("resume".into()),
        };
        assert_eq!(
            change_body(&resume).unwrap(),
            serde_json::json!({"after": "resume"})
        );
        assert!(change_body(&HandsOffChange::default()).is_err());
        let odd = HandsOffChange {
            enabled: None,
            after: Some("whenever".into()),
        };
        assert!(change_body(&odd).is_err());
        assert_eq!(change_answer(200, VIEW).unwrap()["after"], "ask");
        assert_eq!(change_answer(404, "").unwrap_err(), HANDS_OFF_MISSING);
    }
}
