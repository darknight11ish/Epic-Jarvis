//! The Undo button under an answer that changed something (the owner's pick
//! of 2026-12-13; backend `jarvis_receipts.py`; JARVIS-API.md section 132).
//!
//! An answer that changed something - a note renamed, a fact saved - names
//! the receipts it made: `undo` in `X-Jarvis-Route` for a quick answer
//! ([`crate::commands::route_line_from_header`] passes it on), a
//! `: jarvis-undo <id>` line in a model turn's stream, or `receipt` on a note
//! change's follow once its card was approved. The Jarvis bar then reads
//! those receipts here and offers Undo for each one that can still be undone.
//! It replaces the Brain's empty "Changes you can still undo" shelf.
//!
//! Two commands, for the Jarvis bar (`permissions/surfaces.toml`,
//! `undo-change`):
//!
//! * [`undo_change_read`] - `GET /api/receipts?ids=`: whether those receipts
//!   can still be undone, and how the last Undo card ended. A read, never
//!   held. Only the ids, `undoable`, `undone`, the receipt's one-line
//!   summary, `waiting` and the PC's own sentence about the last card reach
//!   the page - never a receipt's path or before/after snapshot. While App lock has locked Jarvis, or the private lists
//!   are hidden, the PC is not asked and the answer is `{hidden: true}`.
//! * [`undo_change_undo`] - `POST /api/receipts/<id>/undo`: the PC raises ONE
//!   `undo_action` approval card and puts the change back only on the gate's
//!   own yes. Nothing here approves it. It is held while the event stream is
//!   stale (rule 4), and while the words are hidden the owner unlocks first.

use tauri::{AppHandle, Manager};

use super::{READ_TIMEOUT, WRITE_TIMEOUT};
use crate::commands;

pub(crate) const LIST_PATH: &str = "/api/receipts";

/// At most this many receipts are offered under one answer (the backend's
/// `jarvis_receipts.MAX_OFFERS`).
pub(crate) const MAX_IDS: usize = 5;

/// A receipt's one-line summary ("Renamed X to Y"), cut to this many
/// characters: it names the change beside its Undo button.
const SUMMARY_MAX: usize = 200;

/// A PC without the receipts routes (an older backend, or the receipts
/// plugin off). The page then offers no Undo at all.
pub(crate) const MISSING: &str =
    "Your PC's Jarvis cannot undo changes from here yet - update the backend on the PC.";

pub(crate) const STALE: &str =
    "The connection to Jarvis is catching up, so nothing can be sent until it does.";

/// Undo, while the words are hidden: the owner unlocks Jarvis first.
pub(crate) const LOCKED: &str = "Unlock Jarvis to undo this.";

/// The PC's 404 for this id: the receipt is gone (kept receipts are pruned).
pub(crate) const GONE: &str =
    "This change can no longer be undone - Jarvis no longer has its record.";

/// The PC's 409: someone already put it back.
pub(crate) const ALREADY: &str = "This change was already undone.";

const UNREADABLE: &str = "Jarvis answered, but not in a way this app can read. Update the \
                          backend on the PC.";

/// A receipt id as the PC makes them (`jarvis_receipts._ID`): it goes into a
/// path and a query string, so nothing else is let through.
pub(crate) fn valid_id(id: &str) -> bool {
    (4..=64).contains(&id.len())
        && id
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
}

/// The ids, checked, without repeats, at most [`MAX_IDS`]; `None` when none
/// is left.
pub(crate) fn checked_ids(ids: &[String]) -> Option<Vec<String>> {
    let mut out: Vec<String> = Vec::new();
    for id in ids {
        let id = id.trim();
        if valid_id(id) && !out.iter().any(|o| o == id) {
            out.push(id.to_string());
        }
        if out.len() >= MAX_IDS {
            break;
        }
    }
    (!out.is_empty()).then_some(out)
}

fn parsed(body: &str) -> Option<serde_json::Value> {
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object())
}

/// A 404 that jarvis_receipts itself sent carries `"ok": false`; a PC
/// without the routes at all does not.
fn own_404(body: &str) -> bool {
    parsed(body).and_then(|v| v.get("ok").and_then(|o| o.as_bool())) == Some(false)
}

fn text_of(v: &serde_json::Value, key: &str, max: usize) -> String {
    v.get(key)
        .and_then(|s| s.as_str())
        .unwrap_or("")
        .chars()
        .take(max)
        .collect()
}

/// The PC's list answer, cut down to what the button needs: for each receipt
/// its id, its one-line summary and whether it can still be undone; whether an Undo card is
/// waiting; and the last card's id, outcome and the PC's own sentence. A
/// locked answer from the PC itself (`withheld`) reads as `hidden`.
pub(crate) fn trimmed(body: &serde_json::Value) -> serde_json::Value {
    if body.get("withheld").and_then(|v| v.as_bool()) == Some(true) {
        return serde_json::json!({ "available": true, "hidden": true });
    }
    let receipts: Vec<serde_json::Value> = body
        .get("receipts")
        .and_then(|v| v.as_array())
        .map(|rows| {
            rows.iter()
                .filter_map(|r| {
                    let id = r.get("receipt_id")?.as_str()?;
                    valid_id(id).then(|| {
                        serde_json::json!({
                            "receipt_id": id,
                            "undoable": r.get("undoable").and_then(|v| v.as_bool()) == Some(true),
                            "undone": r.get("undone").map(|v| v.as_bool() == Some(true)
                                || v.as_i64().unwrap_or(0) != 0).unwrap_or(false),
                            "summary": text_of(r, "summary", SUMMARY_MAX),
                        })
                    })
                })
                .take(MAX_IDS)
                .collect()
        })
        .unwrap_or_default();
    let last = body.get("last").filter(|v| v.is_object()).map(|l| {
        serde_json::json!({
            "receipt_id": text_of(l, "receipt_id", 64),
            "outcome": text_of(l, "outcome", 40),
            "message": text_of(l, "message", 400),
        })
    });
    serde_json::json!({
        "available": true,
        "hidden": false,
        "receipts": receipts,
        "waiting": body.get("waiting").and_then(|v| v.as_bool()) == Some(true),
        "last": last.unwrap_or(serde_json::Value::Null),
    })
}

/// [`undo_change_read`]'s reading of the PC's answer.
pub(crate) fn read_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .map(|v| trimmed(&v))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if (status == 404 && !own_404(body)) || status == 501 {
        return Ok(serde_json::json!({ "available": false, "why": MISSING }));
    }
    Err(commands::backend_refusal(status, body))
}

/// [`undo_change_undo`]'s reading: on a 2xx (202: the card is up) the PC's
/// own `message` and `waiting`, with the status as `http`; the plain words
/// for "gone" and "already undone"; the PC's own sentence otherwise.
pub(crate) fn undo_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        let v = parsed(body).ok_or_else(|| UNREADABLE.to_string())?;
        return Ok(serde_json::json!({
            "http": status,
            "waiting": v.get("waiting").and_then(|w| w.as_bool()) == Some(true),
            "message": text_of(&v, "message", 400),
        }));
    }
    if (status == 404 && !own_404(body)) || status == 501 {
        return Err(MISSING.to_string());
    }
    if status == 404 {
        return Err(GONE.to_string());
    }
    if status == 409 {
        return Err(ALREADY.to_string());
    }
    Err(commands::backend_refusal(status, body))
}

fn stale(app: &AppHandle) -> bool {
    app.state::<crate::stream::StreamState>().link().stale
}

fn words_hidden(app: &AppHandle) -> bool {
    crate::lock::private_hidden(app) || crate::lock::app_locked(app)
}

/// Whether these receipts can still be undone. A read.
#[tauri::command]
pub async fn undo_change_read(
    app: AppHandle,
    ids: Vec<String>,
) -> Result<serde_json::Value, String> {
    let Some(ids) = checked_ids(&ids) else {
        return Err("No change to read.".to_string());
    };
    if words_hidden(&app) {
        return Ok(serde_json::json!({ "available": true, "hidden": true }));
    }
    let base = commands::jarvis_base(&app);
    let joined = ids.join(",");
    let response = commands::jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{LIST_PATH}?limit={MAX_IDS}&ids={joined}"))
        .headers(commands::jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    read_answer(status, &text)
}

/// Ask the PC to put one change back. The PC raises ONE approval card; this
/// approves nothing. Held on a stale link, and while the words are hidden.
#[tauri::command]
pub async fn undo_change_undo(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    let id = id.trim().to_string();
    if !valid_id(&id) {
        return Err("No change to undo.".to_string());
    }
    if words_hidden(&app) {
        return Err(LOCKED.to_string());
    }
    if stale(&app) {
        return Err(STALE.to_string());
    }
    let base = commands::jarvis_base(&app);
    let response = commands::jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}/api/receipts/{id}/undo"))
        .headers(commands::jarvis_headers(&app)?)
        .json(&serde_json::json!({}))
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    undo_answer(status, &text)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_the_pcs_own_id_shape_is_let_through() {
        for good in ["rc_0123456789abcdef", "abcd", "A-b_9"] {
            assert!(valid_id(good), "{good}");
        }
        let long = "a".repeat(65);
        for bad in [
            "",
            "abc",
            "../x",
            "a b c d",
            "rc%2F",
            long.as_str(),
            "rc_1,rc_2",
        ] {
            assert!(!valid_id(bad), "{bad:?}");
        }
        let many: Vec<String> = (0..9).map(|n| format!("rc_{n:04}")).collect();
        assert_eq!(checked_ids(&many).unwrap().len(), MAX_IDS);
        let dup = vec![
            "rc_0001".to_string(),
            " rc_0001 ".to_string(),
            "bad id".to_string(),
        ];
        assert_eq!(checked_ids(&dup).unwrap(), vec!["rc_0001".to_string()]);
        assert!(checked_ids(&["x".to_string()]).is_none());
    }

    #[test]
    fn a_read_keeps_only_what_the_button_needs() {
        let body = serde_json::json!({
            "ok": true, "count": 2, "waiting": false,
            "receipts": [
                {"receipt_id": "rc_0001", "undoable": true, "undone": 0,
                 "summary": "Renamed Secret plans.md", "before_snapshot": "{...}"},
                {"receipt_id": "rc_0002", "undoable": false, "undone": 1},
                {"receipt_id": "../evil", "undoable": true}
            ],
            "last": {"receipt_id": "rc_0002", "outcome": "undone",
                     "message": "Approved. The change was put back.", "why": "x"}
        });
        let got = read_answer(200, &body.to_string()).unwrap();
        assert_eq!(got["available"], true);
        assert_eq!(got["hidden"], false);
        assert_eq!(got["receipts"].as_array().unwrap().len(), 2);
        assert_eq!(got["receipts"][0]["undoable"], true);
        assert_eq!(got["receipts"][1]["undone"], true);
        assert_eq!(got["last"]["message"], "Approved. The change was put back.");
        assert_eq!(got["receipts"][0]["summary"], "Renamed Secret plans.md");
        let s = got.to_string();
        assert!(!s.contains("snapshot") && !s.contains("evil") && !s.contains("why"));
    }

    #[test]
    fn a_locked_pc_and_a_pc_without_the_routes_say_so() {
        let locked = serde_json::json!({"ok": true, "withheld": true, "receipts": []});
        assert_eq!(
            read_answer(200, &locked.to_string()).unwrap()["hidden"],
            true
        );
        let missing = read_answer(404, "").unwrap();
        assert_eq!(missing["available"], false);
        assert_eq!(missing["why"], MISSING);
        assert!(read_answer(200, "{nope").is_err());
    }

    #[test]
    fn an_undo_answer_reads_the_way_the_button_expects() {
        let up = serde_json::json!({"ok": true, "waiting": true, "receipt_id": "rc_0001",
            "message": "Waiting for your yes on the approval card. Nothing has changed yet."});
        let got = undo_answer(202, &up.to_string()).unwrap();
        assert_eq!(got["http"], 202);
        assert_eq!(got["waiting"], true);
        assert_eq!(got["message"], up["message"]);
        let gone = r#"{"ok": false, "error": "no receipt with that id"}"#;
        assert_eq!(undo_answer(404, gone).unwrap_err(), GONE);
        let again = r#"{"ok": false, "already_undone": true, "error": "this was already undone"}"#;
        assert_eq!(undo_answer(409, again).unwrap_err(), ALREADY);
        assert_eq!(undo_answer(404, "").unwrap_err(), MISSING);
        assert_eq!(undo_answer(501, "").unwrap_err(), MISSING);
    }
}
