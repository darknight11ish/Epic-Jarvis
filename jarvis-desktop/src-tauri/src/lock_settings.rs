//! Lock private files (2026-12-11, DEF-055): the Settings line for the file lock.
//! One route, `GET`/`POST /api/lock` (`jarvis_lock_card.py`; the module installs it
//! through its own drop-in folder, so no patch carries it).
//!
//! * [`get_lock_settings`] - the six lockable files and where each one stands. A read.
//! * [`request_lock_change`] - ASK to lock or unlock ONE file. The PC raises ONE
//!   approval card and changes nothing unless a person says yes; even then the change
//!   is made the next time Atlas starts. This command never changes a file itself.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const LOCK_PATH: &str = "/api/lock";

/// What a backend without `jarvis_lock_card.py` is told.
pub(crate) const LOCK_MISSING: &str =
    "Your PC's Atlas has no file lock yet - run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const READ_TIMEOUT: Duration = Duration::from_secs(15);
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);

/// A read's answer: the PC's own body once it carries the `files` list.
pub(crate) fn view_lock(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.get("files").is_some_and(|s| s.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": LOCK_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// A change's answer. 200 ("nothing to do") and 202 ("a card is waiting") both carry
/// the PC's own `message` and a fresh `view`; a 202 is NOT a done change.
pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| {
                v.get("message").is_some_and(|s| s.is_string())
                    && v.get("view").is_some_and(|s| s.get("files").is_some())
            })
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Err(LOCK_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// The one body a request sends: which file, and whether to lock or unlock it.
pub(crate) fn change_body(file: &str, change: &str) -> serde_json::Value {
    serde_json::json!({ "file": file, "change": change })
}

/// The files as they stand: `GET /api/lock`. A read.
#[tauri::command]
pub async fn get_lock_settings(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{LOCK_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_lock(status, &body)
}

/// Ask for ONE change. The PC raises an approval card; nothing changes without a yes.
#[tauri::command]
pub async fn request_lock_change(
    app: AppHandle,
    file: String,
    change: String,
) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{LOCK_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&change_body(&file, &change))
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    change_answer(status, &body)
}

#[cfg(test)]
mod tests {
    use super::{change_answer, change_body, view_lock, LOCK_MISSING, LOCK_PATH};

    const VIEW: &str = r#"{"ok": true, "title": "Lock private files", "files": [
        {"id": "memory", "title": "Memory", "locked": false, "can_lock": true}]}"#;

    #[test]
    fn the_real_view_is_passed_on_and_the_route_is_the_agreed_one() {
        let view: serde_json::Value = serde_json::from_str(VIEW).unwrap();
        assert_eq!(view_lock(200, VIEW).unwrap(), view);
        assert_eq!(LOCK_PATH, "/api/lock");
    }

    #[test]
    fn a_request_sends_only_the_file_and_the_change() {
        assert_eq!(
            change_body("memory", "lock"),
            serde_json::json!({ "file": "memory", "change": "lock" })
        );
    }

    #[test]
    fn a_missing_module_is_said_in_words() {
        let got = view_lock(404, "{}").unwrap();
        assert_eq!(got["available"], false);
        assert_eq!(got["why"], LOCK_MISSING);
        assert_eq!(change_answer(404, "{}").unwrap_err(), LOCK_MISSING);
    }

    #[test]
    fn a_waiting_card_is_an_answer_and_an_unreadable_body_is_not() {
        let waiting = r#"{"ok": true, "waiting": true, "message": "Waiting for your approval.",
            "view": {"files": []}}"#;
        assert!(change_answer(202, waiting).is_ok());
        assert!(view_lock(200, r#"{"title": "x"}"#).is_err());
        assert!(change_answer(200, r#"{"message": "hi"}"#).is_err());
    }
}
