//! One Tasks board (2026-12-12): the Brain window's "Tasks board" card. One
//! route, `GET`/`POST /api/task-board` (`jarvis_task_board.py`; the module
//! installs it through its own drop-in folder, so no patch carries it).
//!
//! * [`get_task_board`] - every job, background job and running task in four
//!   columns: Working, Ready for you, Stopped, Done. A read. Fixed words only:
//!   the PC never puts a job's own text on the board.
//! * [`close_task_board_item`] - take ONE finished or stopped item off the
//!   board. It cancels, undoes and approves nothing; the PC refuses an item
//!   that is still going.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const TASK_BOARD_PATH: &str = "/api/task-board";

/// What a backend without `jarvis_task_board.py` is told.
pub(crate) const TASK_BOARD_MISSING: &str =
    "Your PC's Atlas has no Tasks board yet - run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const TIMEOUT: Duration = Duration::from_secs(15);

/// A read's answer: the PC's own body once it carries the `task_board` view.
pub(crate) fn view_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.get("task_board").is_some_and(|s| s.is_object()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": TASK_BOARD_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// A close's answer: the PC's own `message` and a fresh board. A 404 from the
/// PC with a board in it is "that item is gone", not a missing module.
pub(crate) fn close_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| {
                v.get("message").is_some_and(|s| s.is_string())
                    && v.get("task_board").is_some_and(|s| s.is_object())
            })
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        let gone = serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.get("task_board").is_some());
        return match gone {
            Some(_) => Err(backend_refusal(status, body)),
            None => Err(TASK_BOARD_MISSING.to_string()),
        };
    }
    Err(backend_refusal(status, body))
}

/// The one body a close sends. An id is `<source>:<id>`, short and plain.
pub(crate) fn close_body(id: &str) -> Result<serde_json::Value, String> {
    let ok = !id.is_empty()
        && id.len() <= 140
        && id.contains(':')
        && id
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || "_.:-".contains(c));
    if !ok {
        return Err("That is not an item on the Tasks board.".to_string());
    }
    Ok(serde_json::json!({ "close": id }))
}

/// The board as it stands: `GET /api/task-board`. A read.
#[tauri::command]
pub async fn get_task_board(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .get(format!("{base}{TASK_BOARD_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_answer(status, &body)
}

/// Close ONE finished or stopped item. Nothing is cancelled or undone.
#[tauri::command]
pub async fn close_task_board_item(
    app: AppHandle,
    id: String,
) -> Result<serde_json::Value, String> {
    let body = close_body(&id)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .post(format!("{base}{TASK_BOARD_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    close_answer(status, &text)
}

#[cfg(test)]
mod tests {
    use super::{close_answer, close_body, view_answer, TASK_BOARD_MISSING, TASK_BOARD_PATH};

    const VIEW: &str = r#"{"ok": true, "task_board": {"total": 1, "unread": [],
        "columns": [{"key": "done", "title": "Done", "count": 1,
        "items": [{"id": "plan:t1", "what": "A job with several steps", "can_close": true}]}]}}"#;

    #[test]
    fn the_real_view_is_passed_on_and_the_route_is_the_agreed_one() {
        let view: serde_json::Value = serde_json::from_str(VIEW).unwrap();
        assert_eq!(view_answer(200, VIEW).unwrap(), view);
        assert_eq!(TASK_BOARD_PATH, "/api/task-board");
    }

    #[test]
    fn a_close_sends_only_a_plain_id() {
        assert_eq!(
            close_body("plan:t1").unwrap(),
            serde_json::json!({ "close": "plan:t1" })
        );
        assert!(close_body("").is_err());
        assert!(close_body("no-colon").is_err());
        assert!(close_body("plan:../../x y").is_err());
    }

    #[test]
    fn a_missing_module_is_said_in_words() {
        let got = view_answer(404, "{}").unwrap();
        assert_eq!(got["available"], false);
        assert_eq!(got["why"], TASK_BOARD_MISSING);
        assert_eq!(close_answer(404, "{}").unwrap_err(), TASK_BOARD_MISSING);
    }

    #[test]
    fn a_gone_item_is_not_a_missing_module_and_an_unreadable_body_is_refused() {
        let gone = r#"{"ok": false, "error": "That item is not on the board any more.",
            "task_board": {"columns": []}}"#;
        assert_ne!(close_answer(404, gone).unwrap_err(), TASK_BOARD_MISSING);
        assert!(view_answer(200, r#"{"title": "x"}"#).is_err());
        assert!(close_answer(200, r#"{"message": "hi"}"#).is_err());
    }
}
