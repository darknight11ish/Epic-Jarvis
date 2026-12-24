//! Watch a video together (2026-12-23; `docs/WATCH-TOGETHER-DESIGN.md`;
//! JARVIS-API.md section 265; backend `jarvis_watch_along.py`).
//!
//! Two commands over ONE route, `/api/watch-along`:
//!
//! * [`watch_along_get`] - what is being watched, where it is, and the switches. A
//!   read; never held, never a card.
//! * [`watch_along_do`] - ONE thing: start, stop, at, mark, learn, save_notes or
//!   settings. Only [`DOS`] and [`KEYS`] are ever sent on. Starting raises the
//!   caption reader's own approval card on the PC, saving notes raises the notes'
//!   own, and turning the screen looks on raises one too - none is decided here.
//!   Everything but Stop is held on a stale link.
//!
//! THIS APP KEEPS NOTHING: the link goes out once, in a request body. It is never in
//! a URL, a log or an error sentence. While the private lists are hidden (lock.rs)
//! the study notes and the quiz's words are taken out here, in Rust.

use std::time::Duration;

use serde_json::{json, Map, Value};
use tauri::AppHandle;

use super::quiz::redact_quiz;
use super::{require_link_live, READ_TIMEOUT};
use crate::commands;

const PATH: &str = "/api/watch-along";

/// Writing a quiz or notes is a model call on the PC, so this is as long as a quiz's.
const DO_TIMEOUT: Duration = Duration::from_secs(180);

/// A PC whose backend has no such feature yet. The phone says the same words.
pub(crate) const MISSING: &str =
    "Your PC's Atlas cannot watch videos with you yet - run apply-patches.ps1 on the PC.";
const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. \
     Update the backend by running apply-patches.ps1.";

/// What the page may ask for. `clock` is the phone's alone.
const DOS: [&str; 7] = [
    "start",
    "stop",
    "at",
    "mark",
    "learn",
    "save_notes",
    "settings",
];
/// The only other keys that travel.
const KEYS: [&str; 9] = [
    "url", "where", "at", "playing", "what", "span", "minutes", "key", "value",
];

/// The body that is sent: a known verb and known, plain values, or why not.
pub(crate) fn body_of(given: &Value) -> Result<Value, String> {
    let verb = given
        .get("do")
        .and_then(|d| d.as_str())
        .filter(|d| DOS.contains(d))
        .ok_or("That is not something a video can be asked for.")?;
    let mut out = Map::new();
    out.insert("do".into(), json!(verb));
    for key in KEYS {
        match given.get(key) {
            Some(Value::String(s)) if s.chars().count() <= 400 => {
                out.insert(key.into(), json!(s));
            }
            Some(v) if v.is_boolean() || v.is_number() => {
                out.insert(key.into(), v.clone());
            }
            _ => {}
        }
    }
    Ok(Value::Object(out))
}

fn parsed(body: &str) -> Option<Value> {
    serde_json::from_str::<Value>(body)
        .ok()
        .filter(|v| v.is_object())
}

/// `GET`'s reading. A PC without the feature is `available: false`, not an error.
pub(crate) fn get_answer(status: u16, body: &str) -> Result<Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| v.get("state").is_some_and(|s| s.is_string()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if matches!(status, 404 | 501 | 503) {
        return Ok(json!({ "ok": true, "available": false }));
    }
    Err(commands::backend_refusal(status, body))
}

/// `POST`'s reading. The PC's own refusal (`said`) is handed on as it came.
pub(crate) fn do_answer(status: u16, body: &str) -> Result<Value, String> {
    let said = |v: &Value| v.get("said").is_some_and(|s| s.is_string());
    if let Some(v) = parsed(body).filter(said) {
        return Ok(v);
    }
    if (200..300).contains(&status) {
        return Err(UNREADABLE.to_string());
    }
    if matches!(status, 404 | 501) {
        return Err(MISSING.to_string());
    }
    Err(commands::backend_refusal(status, body))
}

/// The learning's own words, out while the private lists are hidden.
pub(crate) fn redact(mut answer: Value) -> Value {
    if let Some(obj) = answer.as_object_mut() {
        if obj.remove("preview").is_some() {
            obj.insert("hidden".into(), json!(true));
        }
        if let Some(q) = obj.get_mut("quiz").filter(|q| q.is_object()) {
            redact_quiz(q);
        }
    }
    answer
}

#[tauri::command]
pub async fn watch_along_get(app: AppHandle) -> Result<Value, String> {
    let base = commands::jarvis_base(&app);
    let response = commands::jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{PATH}"))
        .headers(commands::jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    get_answer(status, &response.text().await.unwrap_or_default())
}

#[tauri::command]
pub async fn watch_along_do(app: AppHandle, body: Value) -> Result<Value, String> {
    let body = body_of(&body)?;
    if body["do"] != "stop" {
        require_link_live(&app)?;
    }
    let base = commands::jarvis_base(&app);
    let response = commands::jarvis_client(Some(DO_TIMEOUT))?
        .post(format!("{base}{PATH}"))
        .headers(commands::jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let answer = do_answer(status, &response.text().await.unwrap_or_default())?;
    Ok(if crate::lock::private_hidden(&app) {
        redact(answer)
    } else {
        answer
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_known_verbs_and_plain_values_are_sent() {
        let b = body_of(
            &json!({"do": "start", "url": "https://youtu.be/x", "where": "pc",
            "approve": true, "at": {"a": 1}}),
        )
        .unwrap();
        assert_eq!(
            b,
            json!({"do": "start", "url": "https://youtu.be/x", "where": "pc"})
        );
        for bad in [
            json!({}),
            json!({"do": "clock"}),
            json!({"do": 1}),
            json!("start"),
        ] {
            assert!(body_of(&bad).is_err(), "{bad}");
        }
        let long = "x".repeat(401);
        assert_eq!(
            body_of(&json!({"do": "at", "at": long})).unwrap(),
            json!({"do": "at"})
        );
    }

    #[test]
    fn a_pc_without_it_is_told_apart_from_a_refusal() {
        assert_eq!(get_answer(404, "").unwrap()["available"], false);
        assert_eq!(do_answer(404, "Not Found").unwrap_err(), MISSING);
        let no = do_answer(409, r#"{"ok": false, "said": "Say where the video is."}"#).unwrap();
        assert_eq!(no["said"], "Say where the video is.");
        assert!(do_answer(200, r#"{"ok": true}"#).is_err());
        assert!(get_answer(200, r#"{"ok": true}"#).is_err());
        let e = get_answer(500, "SECRET").unwrap_err();
        assert!(e.contains("500") && !e.contains("SECRET"), "{e}");
    }

    #[test]
    fn hidden_lists_lose_the_notes() {
        let r = redact(json!({"ok": true, "said": "I made 3 notes.", "preview": "- Bread"}));
        assert!(!r.to_string().contains("Bread"));
        assert_eq!(r["said"], "I made 3 notes.");
    }
}
