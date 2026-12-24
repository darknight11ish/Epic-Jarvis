//! Loose ends (2026-12-24; backend `jarvis_loose_ends.py`, the ready plug-in
//! `loose-ends`; JARVIS-API.md section 266): the list under Brain -> Work ->
//! Coming up.
//!
//! * [`get_loose_ends`] - `GET /api/loose-ends`. A read. While App lock or
//!   the private lists are hidden the PC is told so, and hands out no lines.
//! * [`change_loose_ends`] - `POST /api/loose-ends`: a setting, or Done, Drop,
//!   Keep or Clear. It only ever writes that list's own file (no card), and is
//!   held on a stale link (rule 4). A 409 "are you sure?" comes back as an
//!   answer, so the page can ask and send it again with `confirm`.

use tauri::AppHandle;

use super::{require_link_live, READ_TIMEOUT, WRITE_TIMEOUT};
use crate::commands;

pub(crate) const MISSING: &str =
    "Your PC's Atlas has no Loose ends list yet - update Atlas on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. \
     Update Atlas on the PC.";

/// The path asked for: hiding can only be added, never taken away.
pub(crate) fn read_path(hidden: bool) -> &'static str {
    if hidden {
        "/api/loose-ends?hide_memory_lists=1"
    } else {
        "/api/loose-ends"
    }
}

/// Only the fields the route takes; anything else is left behind.
pub(crate) fn change_body(body: &serde_json::Value) -> serde_json::Value {
    let mut out = serde_json::Map::new();
    for key in ["set", "do", "key", "confirm"] {
        if let Some(v) = body.get(key) {
            out.insert(key.to_string(), v.clone());
        }
    }
    serde_json::Value::Object(out)
}

/// 2xx, or the 409 that asks "are you sure?": the body. Otherwise the PC's
/// own sentence.
pub(crate) fn answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    let parsed = serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object());
    let asks = status == 409
        && parsed
            .as_ref()
            .and_then(|v| v.get("needs_confirm"))
            .and_then(|v| v.as_bool())
            == Some(true);
    if (200..300).contains(&status) || asks {
        return parsed.ok_or_else(|| UNREADABLE.to_string());
    }
    // A line that is already gone is a 404 too, with the PC's own words.
    let said = parsed.as_ref().is_some_and(|v| v.get("ok").is_some());
    if status == 501 || (status == 404 && !said) {
        return Err(MISSING.to_string());
    }
    Err(commands::backend_refusal(status, body))
}

async fn call(
    app: &AppHandle,
    method: reqwest::Method,
    path: &str,
    body: Option<serde_json::Value>,
    timeout: std::time::Duration,
) -> Result<serde_json::Value, String> {
    let base = commands::jarvis_base(app);
    let mut req = commands::jarvis_client(Some(timeout))?
        .request(method, format!("{base}{path}"))
        .headers(commands::jarvis_headers(app)?);
    if let Some(b) = body {
        req = req.json(&b);
    }
    let response = req
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    answer(status, &text)
}

#[tauri::command]
pub async fn get_loose_ends(app: AppHandle) -> Result<serde_json::Value, String> {
    let path = read_path(crate::lock::private_hidden(&app));
    call(&app, reqwest::Method::GET, path, None, READ_TIMEOUT).await
}

#[tauri::command]
pub async fn change_loose_ends(
    app: AppHandle,
    body: serde_json::Value,
) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    let sent = change_body(&body);
    call(
        &app,
        reqwest::Method::POST,
        "/api/loose-ends",
        Some(sent),
        WRITE_TIMEOUT,
    )
    .await
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hiding_is_told_to_the_pc() {
        assert_eq!(read_path(false), "/api/loose-ends");
        assert!(read_path(true).ends_with("hide_memory_lists=1"));
    }

    #[test]
    fn only_the_routes_own_fields_are_sent() {
        let body = serde_json::json!({ "do": "drop", "key": "cards:1", "token": "x" });
        assert_eq!(
            change_body(&body),
            serde_json::json!({ "do": "drop", "key": "cards:1" })
        );
    }

    #[test]
    fn an_are_you_sure_is_an_answer_and_an_old_pc_is_said_plainly() {
        let ask = answer(
            409,
            r#"{"ok":false,"needs_confirm":true,"message":"Sure?"}"#,
        )
        .unwrap();
        assert_eq!(ask["message"], "Sure?");
        assert_eq!(answer(404, "").unwrap_err(), MISSING);
        assert!(answer(200, "nope").is_err());
    }
}
