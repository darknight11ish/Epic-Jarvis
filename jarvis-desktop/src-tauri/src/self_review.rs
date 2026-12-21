//! Atlas's self-review (2026-12-21): `GET`/`POST /api/self_review`
//! (`jarvis_review_runner.py`; its drop-in folder installs the route).
//!
//! Two commands, Settings window only:
//!
//! * [`get_self_review`] - the suggestions, the three ways to start it and
//!   the last run. A read.
//! * [`self_review_do`] - ONE action: run, stop, mark a suggestion, or change
//!   a mode. Cardless: the review only suggests and changes nothing itself.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const SELF_REVIEW_PATH: &str = "/api/self_review";

pub(crate) const SELF_REVIEW_MISSING: &str =
    "Your PC's Atlas has no self-review yet - run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const READ_TIMEOUT: Duration = Duration::from_secs(15);
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);

fn missing(code: u16) -> bool {
    code == 404
}

/// A readable answer carries a findings list and a real running flag.
fn readable(v: &serde_json::Value) -> bool {
    v.get("findings").is_some_and(|f| f.is_array())
        && v.get("running").is_some_and(|r| r.is_boolean())
}

pub(crate) fn view_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(readable)
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status) {
        return Ok(serde_json::json!({ "available": false, "why": SELF_REVIEW_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// The one body an action sends: only the four verbs the PC knows.
pub(crate) fn action_body(action: &serde_json::Value) -> Result<serde_json::Value, String> {
    let verb = action.get("do").and_then(|d| d.as_str()).unwrap_or("");
    match verb {
        "run" | "stop" => Ok(serde_json::json!({ "do": verb })),
        "mark" => Ok(serde_json::json!({
            "do": "mark",
            "id": action.get("id").and_then(|i| i.as_str()).unwrap_or(""),
            "mark": action.get("mark").and_then(|m| m.as_str()).unwrap_or(""),
        })),
        "mode" => Ok(serde_json::json!({
            "do": "mode",
            "mode": action.get("mode").and_then(|m| m.as_str()).unwrap_or(""),
            "on": action.get("on").and_then(|o| o.as_bool()).unwrap_or(false),
        })),
        _ => Err("That is not something the self-review can do.".to_string()),
    }
}

pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(readable)
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status) {
        return Err(SELF_REVIEW_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// The self-review as it stands: `GET /api/self_review`. A read.
#[tauri::command]
pub async fn get_self_review(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{SELF_REVIEW_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_answer(status, &body)
}

/// ONE action: run, stop, mark or mode. Cardless.
#[tauri::command]
pub async fn self_review_do(
    app: AppHandle,
    action: serde_json::Value,
) -> Result<serde_json::Value, String> {
    let body = action_body(&action)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{SELF_REVIEW_PATH}"))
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
    use super::{action_body, change_answer, view_answer, SELF_REVIEW_MISSING, SELF_REVIEW_PATH};

    const VIEW: &str = r#"{"ok": true, "running": false, "last": {}, "line": "No self-review has run yet.",
        "auto": {"switches": []}, "steps": [], "findings": []}"#;

    #[test]
    fn the_route_is_the_agreed_one_and_a_real_view_is_passed_on() {
        assert_eq!(SELF_REVIEW_PATH, "/api/self_review");
        let view: serde_json::Value = serde_json::from_str(VIEW).unwrap();
        assert_eq!(view_answer(200, VIEW).unwrap(), view);
    }

    #[test]
    fn an_action_sends_only_the_verbs_the_pc_knows() {
        assert_eq!(
            action_body(&serde_json::json!({"do": "run", "extra": 1})).unwrap(),
            serde_json::json!({"do": "run"})
        );
        assert_eq!(
            action_body(&serde_json::json!({"do": "mode", "mode": "any_idle", "on": true}))
                .unwrap(),
            serde_json::json!({"do": "mode", "mode": "any_idle", "on": true})
        );
        assert!(action_body(&serde_json::json!({"do": "apply"})).is_err());
    }

    #[test]
    fn a_missing_route_is_said_in_words_and_an_unreadable_body_is_never_drawn() {
        assert_eq!(view_answer(404, "{}").unwrap()["why"], SELF_REVIEW_MISSING);
        assert_eq!(change_answer(404, "{}").unwrap_err(), SELF_REVIEW_MISSING);
        assert!(view_answer(200, r#"{"findings": []}"#).is_err());
        assert!(view_answer(200, r#"{"findings": [], "running": "no"}"#).is_err());
    }
}
