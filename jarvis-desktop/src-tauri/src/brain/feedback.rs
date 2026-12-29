//! "Use memory only when it helps" - the owner's three taps on a fact shown
//! under an answer (the owner's choice, 2026-12-06; JARVIS-API.md section 6,
//! `/api/memory/feedback`).
//!
//! ONE command, [`brain_memory_feedback`] - `POST /api/memory/feedback`:
//!
//! * `wrong` - the fact is not true (the PC retires it, history kept);
//! * `not_relevant` - not for a question like this one (`question` says which);
//! * `quiet` - don't bring it up unless the question says a word of it
//!   (`on` turns it on or off);
//! * `undo_correction` - put back the fact this one corrected at once (the
//!   owner's "act, then show me", 2026-12-22).
//!
//! No approval card: each tap can only make Atlas say LESS, or go back to what
//! it knew before. Held while the
//! event stream is stale (rule 4), like every memory write in this window,
//! and one fact per call - there is no list form.
//!
//! The answer-reading and body-making functions are plain functions so their
//! tests run without a Tauri app or a network.

use tauri::AppHandle;

use super::{require_link_live, WRITE_TIMEOUT};
use crate::commands;

/// A tap refused because the PC cannot take it at all (no route, or an older
/// `jarvis_memory.py`). Nothing changed.
pub(crate) const FEEDBACK_TOO_OLD: &str = "Not changed: your PC's Atlas cannot take these taps \
     yet - use Settings, Updates, Install/Update everything on the PC.";

/// The fact was not there any more (a 404 that says so).
pub(crate) const FEEDBACK_NO_SUCH_FACT: &str = "Atlas had no such fact any more.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. \
     Update everything on the PC and try again.";

fn parsed(body: &str) -> Option<serde_json::Value> {
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object())
}

/// The reading of the PC's answer.
///
/// * 2xx - passed on (`{"ok", "id", "kind", "changed"}`).
/// * 404 that says `no_such_fact` - [`FEEDBACK_NO_SUCH_FACT`]; a 404 without
///   it is a PC with no such route, which is [`FEEDBACK_TOO_OLD`], as is a
///   501: nothing changed, and the page must not say it did.
/// * 409 and anything else - the backend's own sentence, or a plain line.
pub(crate) fn feedback_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body).ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        let reason =
            parsed(body).and_then(|v| v.get("reason").and_then(|r| r.as_str()).map(str::to_string));
        return Err(if reason.as_deref() == Some("no_such_fact") {
            FEEDBACK_NO_SUCH_FACT.to_string()
        } else {
            FEEDBACK_TOO_OLD.to_string()
        });
    }
    if status == 501 {
        return Err(FEEDBACK_TOO_OLD.to_string());
    }
    Err(commands::backend_refusal(status, body))
}

/// The body of one tap: one id, one kind, and only what that kind takes.
/// `None` for a kind this app does not send (the page can never ask for one).
pub(crate) fn feedback_body(
    id: i64,
    kind: &str,
    question: Option<&str>,
    on: Option<bool>,
) -> Option<serde_json::Value> {
    match kind {
        "wrong" => Some(serde_json::json!({ "id": id, "kind": "wrong" })),
        "not_relevant" => {
            let q = question?.trim();
            if q.is_empty() {
                return None;
            }
            Some(serde_json::json!({ "id": id, "kind": "not_relevant", "question": q }))
        }
        "quiet" => Some(serde_json::json!({ "id": id, "kind": "quiet", "on": on.unwrap_or(true) })),
        "undo_correction" => Some(serde_json::json!({ "id": id, "kind": "undo_correction" })),
        // Move one item between Facts and Preferences.
        "preference" => {
            Some(serde_json::json!({ "id": id, "kind": "preference", "on": on.unwrap_or(true) }))
        }
        _ => None,
    }
}

/// One tap on ONE fact. Held on a stale link: it acts on a list the window
/// drew from a read that may be stale, like Forget.
#[tauri::command]
pub async fn brain_memory_feedback(
    app: AppHandle,
    id: i64,
    kind: String,
    question: Option<String>,
    on: Option<bool>,
) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    let body = feedback_body(id, &kind, question.as_deref(), on)
        .ok_or_else(|| "That tap needs a question to go with it.".to_string())?;
    let base = commands::jarvis_base(&app);
    let response = commands::jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}/api/memory/feedback"))
        .headers(commands::jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    feedback_answer(status, &text)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_good_answer_is_passed_on() {
        let ok = feedback_answer(
            200,
            r#"{"ok": true, "id": 3, "kind": "quiet", "changed": true}"#,
        );
        assert_eq!(ok.unwrap()["kind"], "quiet");
        assert!(feedback_answer(200, "not json").is_err());
    }

    #[test]
    fn a_missing_route_is_never_a_success() {
        assert_eq!(
            feedback_answer(404, r#"{"ok": false, "reason": "no_such_fact"}"#).unwrap_err(),
            FEEDBACK_NO_SUCH_FACT
        );
        for old in [(404, r#"{"error": "not found"}"#), (404, ""), (501, "{}")] {
            assert_eq!(feedback_answer(old.0, old.1).unwrap_err(), FEEDBACK_TOO_OLD);
        }
        assert!(feedback_answer(409, r#"{"ok": false, "reason": "not_current"}"#).is_err());
    }

    #[test]
    fn one_fact_one_kind_and_nothing_extra() {
        assert_eq!(
            feedback_body(7, "wrong", Some("ignored"), Some(false)),
            Some(serde_json::json!({ "id": 7, "kind": "wrong" }))
        );
        assert_eq!(
            feedback_body(7, "not_relevant", Some("  what time is my train? "), None),
            Some(serde_json::json!({
                "id": 7, "kind": "not_relevant", "question": "what time is my train?"
            }))
        );
        assert_eq!(feedback_body(7, "not_relevant", Some("  "), None), None);
        assert_eq!(feedback_body(7, "not_relevant", None, None), None);
        assert_eq!(
            feedback_body(7, "quiet", None, Some(false)),
            Some(serde_json::json!({ "id": 7, "kind": "quiet", "on": false }))
        );
        assert_eq!(
            feedback_body(7, "quiet", None, None),
            Some(serde_json::json!({ "id": 7, "kind": "quiet", "on": true }))
        );
        assert_eq!(
            feedback_body(7, "undo_correction", Some("ignored"), Some(true)),
            Some(serde_json::json!({ "id": 7, "kind": "undo_correction" }))
        );
        assert_eq!(feedback_body(7, "erase", None, None), None);
    }
}
