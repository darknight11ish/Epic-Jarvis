//! Reminder offers for a promise made in chat (2026-12-13; backend
//! `jarvis_promise.py`, the ready plug-in `promise-offer`; JARVIS-API.md
//! "Reminder offers for a promise in chat").
//!
//! When the owner types "I'll send Sam the file Friday" in the Jarvis bar,
//! the bar asks the PC whether that line holds a promise. The PC reads it
//! with plain code and PROPOSES one reminder; nothing is set up until the
//! owner taps "Remind me".
//!
//! * [`promise_offer`] - `POST /api/promise {"text"}`: one typed line in,
//!   an offer or `null` out. A read: it changes nothing, so it is not held
//!   on a stale link.
//! * [`promise_remind`] - the tap on "Remind me": ONE `POST
//!   /api/schedule/add {"kind": "reminder", "date", "time", "text"}` (no
//!   card, like any one-off reminder the owner sets; held on a stale link,
//!   rule 4), then `POST /api/promise {"answer": "yes"}` so the back-off
//!   count is wiped.
//! * [`promise_not_now`] - the tap on "Not now": `{"answer": "no"}`, which
//!   keeps every promise offer quiet for 1, 7, then 30 days.
//! * [`promise_status`] / [`set_promise_offers`] - the Settings switch,
//!   `GET /api/promise` and `POST /api/promise {"on"}`. Turning it either way
//!   only decides whether a question is asked, so neither raises a card.
//!
//! The answer-reading functions are plain functions of (status, body) so
//! their tests run without a Tauri app or a network.

use tauri::AppHandle;

use super::{require_link_live, READ_TIMEOUT, WRITE_TIMEOUT};
use crate::commands;

/// A PC without the route (the phone says the same, `PromiseOffer.MISSING`).
pub(crate) const PROMISE_MISSING: &str =
    "Your PC's Atlas cannot offer reminders for promises yet - update Atlas on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. \
     Update Atlas on the PC.";

/// The longest line sent: the PC reads no more than this either.
const MAX_TEXT: usize = 400;

fn parsed(body: &str) -> Option<serde_json::Value> {
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object())
}

/// `{"text"}`, or None for a line with nothing in it.
pub(crate) fn offer_body(text: &str) -> Option<serde_json::Value> {
    let t: String = text.trim().chars().take(MAX_TEXT).collect();
    if t.is_empty() {
        return None;
    }
    Some(serde_json::json!({ "text": t }))
}

/// [`promise_offer`]'s reading: the offer, or `null` - quietly, for a PC
/// without the route too, because an offer nobody asked for must never turn
/// into an error on the owner's screen.
pub(crate) fn offer_answer(status: u16, body: &str) -> serde_json::Value {
    if !(200..300).contains(&status) {
        return serde_json::Value::Null;
    }
    let offer = parsed(body)
        .and_then(|v| v.get("offer").cloned())
        .unwrap_or(serde_json::Value::Null);
    let ok = offer.is_object()
        && ["title", "date", "time", "question"]
            .iter()
            .all(|k| offer.get(*k).is_some_and(|v| v.is_string()));
    if ok {
        offer
    } else {
        serde_json::Value::Null
    }
}

/// The switch's and the taps' reading: 2xx with a body, or the PC's own
/// sentence.
pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body).ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 || status == 501 {
        return Err(PROMISE_MISSING.to_string());
    }
    Err(commands::backend_refusal(status, body))
}

async fn call(
    app: &AppHandle,
    method: reqwest::Method,
    path: &str,
    body: Option<serde_json::Value>,
    timeout: std::time::Duration,
) -> Result<(u16, String), String> {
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
    Ok((status, text))
}

/// One typed line: does it hold a promise? An offer or `null`. Never an
/// error - an unreachable PC simply offers nothing.
#[tauri::command]
pub async fn promise_offer(app: AppHandle, text: String) -> Result<serde_json::Value, String> {
    let Some(body) = offer_body(&text) else {
        return Ok(serde_json::Value::Null);
    };
    drop(text);
    match call(
        &app,
        reqwest::Method::POST,
        "/api/promise",
        Some(body),
        READ_TIMEOUT,
    )
    .await
    {
        Ok((status, answer)) => Ok(offer_answer(status, &answer)),
        Err(_) => Ok(serde_json::Value::Null),
    }
}

/// The owner's tap on "Remind me": one reminder, no card. Held on a stale
/// link. The back-off is told afterwards; if that fails, the reminder is
/// still set and says so.
#[tauri::command]
pub async fn promise_remind(
    app: AppHandle,
    date: String,
    time: String,
    title: String,
) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    let body = super::photo_reminder::reminder_body(&date, &time, &title)?;
    let (status, answer) = call(
        &app,
        reqwest::Method::POST,
        "/api/schedule/add",
        Some(body),
        WRITE_TIMEOUT,
    )
    .await?;
    let out = super::schedule::change_answer(status, &answer)?;
    let _ = call(
        &app,
        reqwest::Method::POST,
        "/api/promise",
        Some(serde_json::json!({ "answer": "yes" })),
        WRITE_TIMEOUT,
    )
    .await;
    Ok(out)
}

/// The owner's tap on "Not now". Only quiets the offers, so it is not held
/// on a stale link.
#[tauri::command]
pub async fn promise_not_now(app: AppHandle) -> Result<serde_json::Value, String> {
    let (status, answer) = call(
        &app,
        reqwest::Method::POST,
        "/api/promise",
        Some(serde_json::json!({ "answer": "no" })),
        WRITE_TIMEOUT,
    )
    .await?;
    change_answer(status, &answer)
}

/// The Settings switch: whether offers are on, and until when they are
/// quiet after a "Not now".
#[tauri::command]
pub async fn promise_status(app: AppHandle) -> Result<serde_json::Value, String> {
    let (status, answer) = call(
        &app,
        reqwest::Method::GET,
        "/api/promise",
        None,
        READ_TIMEOUT,
    )
    .await?;
    change_answer(status, &answer)
}

/// Turn the offers on or off. Immediate either way and no card: it only
/// decides whether a question is asked. Not held on a stale link.
#[tauri::command]
pub async fn set_promise_offers(app: AppHandle, on: bool) -> Result<serde_json::Value, String> {
    let (status, answer) = call(
        &app,
        reqwest::Method::POST,
        "/api/promise",
        Some(serde_json::json!({ "on": on })),
        WRITE_TIMEOUT,
    )
    .await?;
    change_answer(status, &answer)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_a_line_with_words_is_sent_and_it_is_cut_to_the_pcs_length() {
        assert!(offer_body("   ").is_none());
        let b = offer_body("  I'll send Sam the file Friday ").unwrap();
        assert_eq!(b["text"], "I'll send Sam the file Friday");
        let long = "a".repeat(MAX_TEXT + 50);
        assert_eq!(
            offer_body(&long).unwrap()["text"]
                .as_str()
                .unwrap()
                .chars()
                .count(),
            MAX_TEXT
        );
    }

    #[test]
    fn an_offer_is_read_and_anything_else_is_no_offer() {
        let ok = offer_answer(
            200,
            r#"{"ok":true,"offer":{"title":"send Sam the file","date":"2026-12-18","time":"09:00","question":"Want a reminder at 09:00 on Friday to send Sam the file?"}}"#,
        );
        assert_eq!(ok["title"], "send Sam the file");
        assert!(offer_answer(200, r#"{"ok":true,"offer":null,"why":"quiet"}"#).is_null());
        assert!(offer_answer(200, r#"{"ok":true,"offer":{"title":"x"}}"#).is_null());
        assert!(offer_answer(404, "").is_null());
        assert!(offer_answer(200, "not json").is_null());
    }

    #[test]
    fn the_switch_answer_is_read_or_said_plainly() {
        let ok = change_answer(200, r#"{"ok":true,"on":false,"said":"x"}"#).unwrap();
        assert_eq!(ok["on"], false);
        assert_eq!(change_answer(404, "").unwrap_err(), PROMISE_MISSING);
        assert!(change_answer(200, "nope").is_err());
    }
}
