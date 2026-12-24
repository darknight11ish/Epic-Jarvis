//! "What left this PC" (2026-12-21): the list of every outside connection the PC's
//! Atlas made - when, which feature, which service, how big - read from
//! `GET /api/outside-log` (`jarvis_outside_log.py`). One read, never a card, never
//! a write: the list holds no words and no keys, only counts, and it stays on the PC.
//!
//! The desktop's own connections (its update check, `git`) are NOT in that list;
//! the PC's screen says so in its own sentences (`cannot_see`), which this passes on
//! unchanged.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const OUTSIDE_LOG_PATH: &str = "/api/outside-log";

/// What a backend without the list is told.
pub(crate) const OUTSIDE_LOG_MISSING: &str =
    "Your PC's Atlas does not keep this list yet - update the backend on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const READ_TIMEOUT: Duration = Duration::from_secs(15);

/// The days asked for, held to what the PC keeps (1 to 30).
pub(crate) fn clamp_days(days: Option<u32>) -> u32 {
    days.unwrap_or(7).clamp(1, 30)
}

/// A read's answer: the PC's own body once it carries the `items` list.
pub(crate) fn view_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.get("items").is_some_and(|s| s.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "items": [],
                                     "why": OUTSIDE_LOG_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// `GET /api/outside-log?days=N`. A read.
#[tauri::command]
pub async fn get_outside_log(
    app: AppHandle,
    days: Option<u32>,
) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!(
            "{base}{OUTSIDE_LOG_PATH}?days={}",
            clamp_days(days)
        ))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_answer(status, &body)
}

#[cfg(test)]
mod tests {
    use super::{clamp_days, view_answer, OUTSIDE_LOG_MISSING, OUTSIDE_LOG_PATH};

    #[test]
    fn the_list_is_passed_on_and_an_older_pc_is_told_in_words() {
        let ok = r#"{"ok": true, "items": [], "cannot_see": ["x"]}"#;
        assert_eq!(view_answer(200, ok).unwrap()["cannot_see"][0], "x");
        assert!(view_answer(200, "{}").is_err());
        let old = view_answer(404, "").unwrap();
        assert_eq!(old["available"], false);
        assert_eq!(old["why"], OUTSIDE_LOG_MISSING);
        assert_eq!(OUTSIDE_LOG_PATH, "/api/outside-log");
    }

    #[test]
    fn the_days_asked_for_stay_within_what_the_pc_keeps() {
        assert_eq!(clamp_days(None), 7);
        assert_eq!(clamp_days(Some(0)), 1);
        assert_eq!(clamp_days(Some(900)), 30);
    }
}
