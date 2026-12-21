//! Day counters (2026-12-12; backend `jarvis_day_counters.py`, docs/JARVIS-API.md
//! "Day counters"): the block inside Brain -> Work -> Habits. The owner asked "can
//! atlas keep track of days with a day counter?".
//!
//! * [`get_day_counters`] - `GET /api/counters`: every counter with its count today.
//!   A read.
//! * [`day_counters_change`] - ONE write, to one of four fixed routes named by
//!   `action` (`create`, `edit`, `reset`, `remove`). The window cannot name any
//!   other path: [`write_path`] is the whole allow-list.
//!
//! None of these raise an approval card, and none is needed: a counter changes
//! nothing Atlas can do.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const COUNTERS_PATH: &str = "/api/counters";

/// What a backend without `jarvis_day_counters.py`'s routes is told.
pub(crate) const COUNTERS_MISSING: &str =
    "Your PC's Atlas does not have day counters yet - update the backend on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const TIMEOUT: Duration = Duration::from_secs(15);

/// The one route each write action may reach. Anything else is refused here.
pub(crate) fn write_path(action: &str) -> Option<&'static str> {
    match action {
        "create" => Some("/api/counters"),
        "edit" => Some("/api/counters/edit"),
        "reset" => Some("/api/counters/reset"),
        "remove" => Some("/api/counters/remove"),
        _ => None,
    }
}

fn parsed(body: &str) -> Option<serde_json::Value> {
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object())
}

/// A read's answer: the PC's body when it lists counters, a plain "not yet" for a
/// PC without the route, otherwise the PC's refusal.
pub(crate) fn read_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| v.get("counters").is_some_and(|c| c.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": COUNTERS_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// A write's answer. A refusal the PC explains (`{"ok": false, "error"}`) is passed
/// back as an answer so the page can say it in the PC's own words.
pub(crate) fn write_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if let Some(v) = parsed(body) {
        let success = (200..300).contains(&status);
        let explained = v.get("ok").and_then(|o| o.as_bool()) == Some(false)
            && v.get("error").is_some_and(|e| e.is_string());
        if success || explained {
            return Ok(v);
        }
    }
    if (200..300).contains(&status) {
        return Err(UNREADABLE.to_string());
    }
    if status == 404 && parsed(body).is_none() {
        return Err(COUNTERS_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// Every counter with its count today: `GET /api/counters`. A read.
#[tauri::command]
pub async fn get_day_counters(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .get(format!("{base}{COUNTERS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    read_answer(status, &body)
}

/// ONE write to one of the four fixed routes. `body` is the JSON the route takes.
#[tauri::command]
pub async fn day_counters_change(
    app: AppHandle,
    action: String,
    body: serde_json::Value,
) -> Result<serde_json::Value, String> {
    let path = write_path(&action)
        .ok_or_else(|| "Not changed: unknown day counter action.".to_string())?;
    if !body.is_object() {
        return Err("Not changed: the request was not readable.".to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .post(format!("{base}{path}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    write_answer(status, &text)
}

#[cfg(test)]
mod tests {
    use super::{read_answer, write_answer, write_path, COUNTERS_MISSING, COUNTERS_PATH};

    #[test]
    fn only_the_four_routes_can_be_written() {
        assert_eq!(write_path("create"), Some("/api/counters"));
        assert_eq!(write_path("remove"), Some("/api/counters/remove"));
        assert_eq!(write_path("../config"), None);
        assert_eq!(write_path(""), None);
        assert_eq!(COUNTERS_PATH, "/api/counters");
    }

    #[test]
    fn a_missing_module_is_said_in_words() {
        let got = read_answer(404, "").unwrap();
        assert_eq!(got["available"], false);
        assert_eq!(got["why"], COUNTERS_MISSING);
        assert_eq!(write_answer(404, "").unwrap_err(), COUNTERS_MISSING);
    }

    #[test]
    fn a_refusal_the_pc_explains_comes_back_as_an_answer() {
        let body = r#"{"ok": false, "error": "There is no day counter by that name."}"#;
        assert_eq!(write_answer(404, body).unwrap()["ok"], false);
        assert!(read_answer(200, r#"{"ok": true}"#).is_err());
        assert!(write_answer(200, "not json").is_err());
    }
}
