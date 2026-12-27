//! When Atlas speaks up by itself (2026-12-24; backend `jarvis_offers.py`, the
//! ready plug-in `offers`; JARVIS-API.md "When Atlas speaks up").
//!
//! A few seconds after an answer the Jarvis bar asks the PC once whether it has
//! one thing to bring up. The PC decides; nearly always the answer is nothing.
//! A button on the card only types words into the chat, so there is no command
//! here that accepts an offer.
//!
//! * [`offers_pause`] - `POST /api/offers {"pause": true, ...}`: an offer or
//!   `null`. It changes nothing the owner set, so it is not held on a stale
//!   link, and it never turns into an error on their screen.
//! * [`offers_claim`] - `{"claim": "project_offer"}`: may the bar's own "chat
//!   about this in your project?" be shown, counted as the day's one. A PC
//!   without the route says yes, as before.
//! * [`offers_status`] / [`set_offers`] - the Settings card's two switches,
//!   immediate either way and no card.

use tauri::AppHandle;

use super::{READ_TIMEOUT, WRITE_TIMEOUT};
use crate::commands;

const ROUTE: &str = "/api/offers";

/// A PC without the route (the phone says the same, `Offers.MISSING`).
pub(crate) const OFFERS_MISSING: &str =
    "Your PC's Atlas can't do this yet. Update Atlas on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. \
     Update Atlas on the PC.";

fn parsed(body: &str) -> Option<serde_json::Value> {
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object())
}

/// What the bar tells the PC at a pause: which chat, whether it is Live, which
/// looks this window shows (ids only) and whether offers show here at all.
/// Never a word of the chat.
pub(crate) fn pause_body(
    conversation: &str,
    live: bool,
    on: &[String],
    tips_off: bool,
) -> serde_json::Value {
    let on: Vec<String> = on
        .iter()
        .filter(|s| {
            !s.is_empty()
                && s.len() <= 40
                && s.bytes()
                    .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
        })
        .take(20)
        .cloned()
        .collect();
    serde_json::json!({
        "pause": true,
        "conversation_id": conversation,
        "device": "desktop",
        "live": live,
        "on": on,
        "tips_off": tips_off,
    })
}

/// The offer, or `null` for anything that is not a whole one.
pub(crate) fn pause_answer(status: u16, body: &str) -> serde_json::Value {
    if !(200..300).contains(&status) {
        return serde_json::Value::Null;
    }
    parsed(body)
        .and_then(|v| v.get("offer").cloned())
        .filter(|o| {
            o.get("text").is_some_and(|t| t.is_string())
                && o.get("buttons").is_some_and(|b| b.is_array())
        })
        .unwrap_or(serde_json::Value::Null)
}

/// Whether the bar's own question may be shown. Only a clear "no" is no.
pub(crate) fn claim_answer(status: u16, body: &str) -> bool {
    if !(200..300).contains(&status) {
        return true;
    }
    parsed(body)
        .and_then(|v| v.get("may").and_then(|m| m.as_bool()))
        .unwrap_or(true)
}

/// The switches' reading: 2xx with a body, or the PC's own sentence.
pub(crate) fn switch_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body).ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 || status == 501 {
        return Err(OFFERS_MISSING.to_string());
    }
    Err(commands::backend_refusal(status, body))
}

async fn call(
    app: &AppHandle,
    body: Option<serde_json::Value>,
    timeout: std::time::Duration,
) -> Result<(u16, String), String> {
    let base = commands::jarvis_base(app);
    let client = commands::jarvis_client(Some(timeout))?;
    let url = format!("{base}{ROUTE}");
    let req = match body {
        Some(b) => client.post(url).json(&b),
        None => client.get(url),
    };
    let response = req
        .headers(commands::jarvis_headers(app)?)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    Ok((status, text))
}

/// The pause after an answer: one offer or `null`. Never an error.
#[tauri::command]
pub async fn offers_pause(
    app: AppHandle,
    conversation: String,
    live: bool,
    on: Vec<String>,
    tips_off: bool,
) -> Result<serde_json::Value, String> {
    let body = pause_body(&conversation, live, &on, tips_off);
    match call(&app, Some(body), READ_TIMEOUT).await {
        Ok((status, answer)) => Ok(pause_answer(status, &answer)),
        Err(_) => Ok(serde_json::Value::Null),
    }
}

/// May the bar's own project question be shown? It counts as the day's one.
#[tauri::command]
pub async fn offers_claim(app: AppHandle) -> Result<bool, String> {
    let body = serde_json::json!({ "claim": "project_offer" });
    match call(&app, Some(body), READ_TIMEOUT).await {
        Ok((status, answer)) => Ok(claim_answer(status, &answer)),
        Err(_) => Ok(true),
    }
}

/// The two switches and how many a day.
#[tauri::command]
pub async fn offers_status(app: AppHandle) -> Result<serde_json::Value, String> {
    let (status, answer) = call(&app, None, READ_TIMEOUT).await?;
    switch_answer(status, &answer)
}

/// The body one settings control sends, or `None` for anything else.
pub(crate) fn switch_body(which: &str, on: bool) -> Option<serde_json::Value> {
    match which {
        "questions" => Some(serde_json::json!({ "questions": on })),
        "ideas" => Some(serde_json::json!({ "ideas": on })),
        "notice_busy" => Some(serde_json::json!({ "notice_busy": on })),
        "hints-off" => Some(serde_json::json!({ "hints": "off" })),
        "hints-ask" => Some(serde_json::json!({ "hints": "ask" })),
        "hints-daily" => Some(serde_json::json!({ "hints": "daily" })),
        _ => None,
    }
}

/// One switch, or which hints to show. Immediate either way, no card.
#[tauri::command]
pub async fn set_offers(
    app: AppHandle,
    which: String,
    on: bool,
) -> Result<serde_json::Value, String> {
    let Some(body) = switch_body(&which, on) else {
        return Err("That is not one of these switches.".to_string());
    };
    let (status, answer) = call(&app, Some(body), WRITE_TIMEOUT).await?;
    switch_answer(status, &answer)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_pause_says_which_looks_are_on_and_never_a_word_of_the_chat() {
        let on = vec![
            "glass".to_string(),
            "my secret words".to_string(),
            String::new(),
        ];
        let b = pause_body("chat-one", true, &on, false);
        assert_eq!(b["conversation_id"], "chat-one");
        assert_eq!(b["live"], true);
        assert_eq!(b["on"], serde_json::json!(["glass"]));
        assert_eq!(b["device"], "desktop");
    }

    #[test]
    fn an_offer_is_read_and_anything_else_is_silence() {
        let ok = pause_answer(
            200,
            r#"{"ok":true,"offer":{"id":"glass","text":"Do you like it?","say":"x","buttons":[{"label":"Keep it","send":"Keep it"}]}}"#,
        );
        assert_eq!(ok["id"], "glass");
        assert!(pause_answer(200, r#"{"ok":true,"offer":null,"why":"daily_cap"}"#).is_null());
        assert!(pause_answer(200, r#"{"ok":true,"offer":{"text":"x"}}"#).is_null());
        assert!(pause_answer(404, "").is_null());
        assert!(pause_answer(200, "not json").is_null());
    }

    #[test]
    fn only_a_clear_no_holds_the_bars_own_question_back() {
        assert!(!claim_answer(200, r#"{"ok":true,"may":false}"#));
        assert!(claim_answer(200, r#"{"ok":true,"may":true}"#));
        assert!(claim_answer(404, ""));
    }

    #[test]
    fn only_the_known_switches_are_sent() {
        assert_eq!(
            switch_body("hints-ask", true),
            Some(serde_json::json!({ "hints": "ask" }))
        );
        assert_eq!(
            switch_body("notice_busy", false),
            Some(serde_json::json!({ "notice_busy": false }))
        );
        assert_eq!(switch_body("approve_all", true), None);
    }

    #[test]
    fn the_switches_are_read_or_said_plainly() {
        let ok = switch_answer(
            200,
            r#"{"ok":true,"questions":false,"ideas":true,"per_day":1}"#,
        )
        .unwrap();
        assert_eq!(ok["questions"], false);
        assert_eq!(switch_answer(404, "").unwrap_err(), OFFERS_MISSING);
        assert!(switch_answer(200, "nope").is_err());
    }
}
