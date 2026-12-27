//! Cloud help by kind, and "yes for this session" (2026-12-19; the owner's
//! picks 1A and 2A, `backend/jarvis_cloud_kinds.py`, JARVIS-API "Cloud help by
//! kind").
//!
//! Three narrow commands, each with ONE route and a fixed body shape:
//!
//! * [`hud_cloud_kinds`] - `GET /api/cloud/kinds`: every kind, its level, and
//!   for a code kind its route and amount. A read; passed on unchanged.
//! * [`hud_cloud_kind`] - `POST /api/cloud/kinds {"kind", "level"?, "route"?,
//!   "amount"?}`: change ONE kind. The PC decides: toward less cloud is
//!   instant, toward more raises its ONE `change_own_config` card and writes
//!   nothing before the yes. Held on a stale link (rule 4), except "off" and
//!   "never", which can only send less. The "kind" may also be the main
//!   choice (`cloud_help`) or a row of it (2026-12-27).
//! * [`cloud_session_yes`] - `POST /api/cloud/session-yes {"conversation_id",
//!   "kind"}`: the owner's "yes for this session" on a cloud offer, for hard
//!   questions and second tries only. The PC keeps it for 120 minutes for that
//!   one conversation and kind; every privacy gate still runs on every turn.
//!   Held on a stale link.
//!
//! And, since 2026-12-27, the three privacy commands:
//!
//! * [`cloud_check`] - `POST /api/cloud/check {"text"}`: what private things
//!   are in the words a send card shows. A read; nothing is stored or sent on.
//! * [`cloud_never`] - `GET /api/cloud/never-send`: the owner's never-send list.
//! * [`cloud_never_change`] - `POST /api/cloud/never-send`, ONE word added
//!   (stricter, at once) or removed (the PC raises its card, held on a stale link).
//!
//! Each value is checked here as a short plain id before anything is sent, so
//! a page cannot put a lane, a provider or a long string into a stored
//! setting; whether the id is a real kind is the PC's answer, never a guess.

use std::time::Duration;

use tauri::{AppHandle, Manager};

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const KINDS_PATH: &str = "/api/cloud/kinds";
pub(crate) const SESSION_YES_PATH: &str = "/api/cloud/session-yes";
pub(crate) const CHECK_PATH: &str = "/api/cloud/check";
pub(crate) const NEVER_PATH: &str = "/api/cloud/never-send";

/// The longest words a send card can hold (a chat message's own cap).
const MAX_CHECK_CHARS: usize = 20_000;
/// The PC's own cap on one never-send entry.
const MAX_NEVER_CHARS: usize = 80;

/// The two kinds a session yes may cover (the PC refuses any other too).
pub(crate) const SESSION_KINDS: [&str; 2] = ["question", "second_try"];

const READ_TIMEOUT: Duration = Duration::from_secs(15);
/// A looser change waits on the PC's approval card, which may be answered
/// minutes later.
const CARD_TIMEOUT: Duration = Duration::from_secs(15 * 60);

const MISSING: &str = "This PC's Atlas does not have cloud help by kind yet. \
     Update the backend by running apply-patches.ps1, then try again.";
const STALE: &str = "The connection to Atlas is catching up, so nothing can be changed \
                     until it does.";

/// A short plain id: 1 to 40 characters of a-z, 0-9 and `_`. Anything else is
/// refused before a request is built.
pub(crate) fn plain_id(value: &str) -> Option<&str> {
    let v = value.trim();
    if v.is_empty()
        || v.len() > 40
        || !v
            .chars()
            .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '_')
    {
        return None;
    }
    Some(v)
}

/// The body of one change: `kind` and only the fields given, each a plain id.
pub(crate) fn kind_body(
    kind: &str,
    level: Option<&str>,
    route: Option<&str>,
    amount: Option<&str>,
) -> Result<serde_json::Value, String> {
    let bad = || "That is not a setting this app can send.".to_string();
    let mut body = serde_json::Map::new();
    body.insert(
        "kind".into(),
        serde_json::json!(plain_id(kind).ok_or_else(bad)?),
    );
    for (key, value) in [("level", level), ("route", route), ("amount", amount)] {
        if let Some(v) = value {
            body.insert(key.into(), serde_json::json!(plain_id(v).ok_or_else(bad)?));
        }
    }
    if body.len() == 1 {
        return Err("Nothing to change.".to_string());
    }
    Ok(serde_json::Value::Object(body))
}

/// Is this a change that can only send less? "off" (the main choice) and
/// "never" (a row or kind), with nothing else in it.
pub(crate) fn only_less(level: Option<&str>, route: Option<&str>, amount: Option<&str>) -> bool {
    route.is_none() && amount.is_none() && matches!(level, Some("off") | Some("never"))
}

/// The body of one session yes: a conversation id this app made (at most 80
/// visible characters, no control characters) and one of [`SESSION_KINDS`].
pub(crate) fn session_body(conversation_id: &str, kind: &str) -> Result<serde_json::Value, String> {
    let cid = conversation_id.trim();
    if cid.is_empty() || cid.len() > 80 || cid.chars().any(char::is_control) {
        return Err("This conversation has no id the PC can keep a yes for.".to_string());
    }
    if !SESSION_KINDS.contains(&kind) {
        return Err(
            "\"Yes for this session\" is only for hard questions and second tries.".to_string(),
        );
    }
    Ok(serde_json::json!({ "conversation_id": cid, "kind": kind }))
}

/// A 2xx object is passed on unchanged (including `{"ok": false, "card": true}`
/// after a refused card); a missing route says so; every other refusal is the
/// PC's own sentence.
pub(crate) fn answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.is_object())
            .ok_or_else(|| "Atlas answered, but not in a way this app can read.".to_string());
    }
    if status == 404 {
        return Err(MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// `GET /api/cloud/kinds`.
#[tauri::command]
pub async fn hud_cloud_kinds(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{KINDS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    answer(status, &text)
}

/// `POST /api/cloud/kinds` - ONE kind's level, and a code kind's route or amount.
#[tauri::command]
pub async fn hud_cloud_kind(
    app: AppHandle,
    kind: String,
    level: Option<String>,
    route: Option<String>,
    amount: Option<String>,
) -> Result<serde_json::Value, String> {
    let body = kind_body(&kind, level.as_deref(), route.as_deref(), amount.as_deref())?;
    // Turning cloud help down can only send less, so it is not held back.
    let less = only_less(level.as_deref(), route.as_deref(), amount.as_deref());
    if !less && app.state::<crate::stream::StreamState>().link().stale {
        return Err(STALE.to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(CARD_TIMEOUT))?
        .post(format!("{base}{KINDS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    answer(status, &text)
}

/// `POST /api/cloud/session-yes` - the owner's "yes for this session".
#[tauri::command]
pub async fn cloud_session_yes(
    app: AppHandle,
    conversation_id: String,
    kind: String,
) -> Result<serde_json::Value, String> {
    let body = session_body(&conversation_id, &kind)?;
    if app.state::<crate::stream::StreamState>().link().stale {
        return Err(STALE.to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .post(format!("{base}{SESSION_YES_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    answer(status, &text)
}

/// The body of one never-send change: exactly one of add or remove, one
/// entry of visible characters.
pub(crate) fn never_body(
    add: Option<&str>,
    remove: Option<&str>,
) -> Result<serde_json::Value, String> {
    let word = |v: &str| -> Result<String, String> {
        let v = v.trim();
        if v.is_empty() || v.chars().count() > MAX_NEVER_CHARS || v.chars().any(char::is_control) {
            return Err(format!(
                "Type a name or a word, up to {MAX_NEVER_CHARS} characters."
            ));
        }
        Ok(v.to_string())
    };
    match (add, remove) {
        (Some(a), None) => Ok(serde_json::json!({ "add": [word(a)?] })),
        (None, Some(r)) => Ok(serde_json::json!({ "remove": word(r)? })),
        _ => Err("Nothing to change.".to_string()),
    }
}

/// `POST /api/cloud/check` - what a send card's words hold.
#[tauri::command]
pub async fn cloud_check(app: AppHandle, text: String) -> Result<serde_json::Value, String> {
    if text.chars().count() > MAX_CHECK_CHARS {
        return Err("That is too long to check.".to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .post(format!("{base}{CHECK_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "text": text }))
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    answer(status, &body)
}

/// A cloud offer was shown, so the PC can stay quiet after 3 a day
/// (`POST /api/cloud/kinds` with `offers_shown`; nothing is sent to a cloud).
#[tauri::command]
pub async fn cloud_offer_shown(app: AppHandle, kind: String) -> Result<serde_json::Value, String> {
    let body = kind_body("offers_shown", Some(&kind), None, None)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .post(format!("{base}{KINDS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    answer(status, &text)
}

/// `GET /api/cloud/never-send`.
#[tauri::command]
pub async fn cloud_never(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{NEVER_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    answer(status, &body)
}

/// `POST /api/cloud/never-send` - ONE entry added or removed.
#[tauri::command]
pub async fn cloud_never_change(
    app: AppHandle,
    add: Option<String>,
    remove: Option<String>,
) -> Result<serde_json::Value, String> {
    let body = never_body(add.as_deref(), remove.as_deref())?;
    // Adding can only keep more on the PC, so it is not held back.
    if remove.is_some() && app.state::<crate::stream::StreamState>().link().stale {
        return Err(STALE.to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(CARD_TIMEOUT))?
        .post(format!("{base}{NEVER_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    answer(status, &text)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_never_send_change_is_one_word_one_way() {
        assert_eq!(
            never_body(Some(" Priya "), None).unwrap(),
            serde_json::json!({ "add": ["Priya"] })
        );
        assert_eq!(
            never_body(None, Some("Priya")).unwrap(),
            serde_json::json!({ "remove": "Priya" })
        );
        assert!(never_body(None, None).is_err());
        assert!(never_body(Some("a"), Some("b")).is_err());
        assert!(never_body(Some("   "), None).is_err());
        assert!(never_body(Some(&"x".repeat(81)), None).is_err());
    }

    #[test]
    fn a_plain_id_is_short_lowercase_words_only() {
        assert_eq!(plain_id("code_review"), Some("code_review"));
        assert_eq!(plain_id(" offer "), Some("offer"));
        assert_eq!(plain_id(""), None);
        assert_eq!(plain_id("Offer"), None);
        assert_eq!(plain_id("deep-seek"), None);
        assert_eq!(plain_id(&"a".repeat(41)), None);
    }

    #[test]
    fn only_turning_it_down_skips_the_stale_hold() {
        assert!(only_less(Some("off"), None, None));
        assert!(only_less(Some("never"), None, None));
        assert!(!only_less(Some("each_time"), None, None));
        assert!(!only_less(Some("never"), Some("openai_direct"), None));
        assert!(!only_less(None, None, Some("full")));
    }

    #[test]
    fn a_change_carries_only_the_fields_given() {
        let b = kind_body("research", Some("never"), None, None).unwrap();
        assert_eq!(b, serde_json::json!({"kind": "research", "level": "never"}));
        let b = kind_body("debugging", None, Some("openai_direct"), Some("slice")).unwrap();
        assert_eq!(
            b,
            serde_json::json!({"kind": "debugging", "route": "openai_direct", "amount": "slice"})
        );
        assert!(kind_body("research", None, None, None).is_err());
        assert!(kind_body("research", Some("x y"), None, None).is_err());
    }

    #[test]
    fn a_session_yes_is_only_for_two_kinds_and_a_real_id() {
        assert_eq!(
            session_body("c-1", "question").unwrap(),
            serde_json::json!({"conversation_id": "c-1", "kind": "question"})
        );
        assert!(session_body("c-1", "second_try").is_ok());
        assert!(session_body("c-1", "code_review").is_err());
        assert!(session_body("", "question").is_err());
        assert!(session_body("bad\nid", "question").is_err());
    }

    #[test]
    fn answers_pass_the_pcs_own_words_on() {
        assert!(answer(200, r#"{"ok": false, "card": true}"#).is_ok());
        assert_eq!(answer(404, "").unwrap_err(), MISSING);
        assert!(answer(200, "not json").is_err());
    }
}
