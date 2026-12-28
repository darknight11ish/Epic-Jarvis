//! "Subscriptions and posts" (backend `jarvis_my_lists.py`): the Brain's card
//! on Work for the subscription list and the Facebook drafts.
//!
//! Two commands, both for the Brain window only:
//!
//! * [`my_lists_get`] - GET `/api/my_lists`.
//! * [`my_lists_do`] - POST `/api/my_lists`: one change from [`DOS`], with the
//!   entry's id and the new value. No approval card is involved (the same as
//!   saying it in chat); it is held while the link to the PC is stale.
//!
//! THIS APP KEEPS NOTHING. While the private lists are hidden, or App lock
//! would ask who is there, nothing at all comes back.

use std::time::Duration;

use serde_json::{json, Map, Value};
use tauri::{AppHandle, WebviewWindow};

use crate::brain::require_link_live;
use crate::commands;
use crate::windows::BRAIN_LABEL;

const PATH: &str = "/api/my_lists";
const TIMEOUT: Duration = Duration::from_secs(30);

/// A PC whose backend has no such feature yet.
const MISSING: &str = "Your PC's Atlas has no such card yet - run apply-patches.ps1 on the PC.";
const HIDDEN: &str = "Your private lists are hidden. Press Show first.";
const WRONG_WINDOW: &str = "Only the Brain can ask for this.";
const NOT_THAT: &str = "That is not something this card can do.";
/// A Facebook post is at most 5,000 characters.
const VALUE_MAX: usize = 5000;

const DOS: [&str; 11] = [
    "sub_name",
    "sub_price",
    "sub_date",
    "sub_lead",
    "sub_cancelled",
    "sub_remove",
    "default_lead",
    "post_words",
    "post_time",
    "post_group",
    "post_remove",
];

/// The body that is sent: a known change, the entry's id and one value in words.
pub(crate) fn body_of(given: &Value) -> Result<Value, String> {
    let verb = given
        .get("do")
        .and_then(Value::as_str)
        .filter(|v| DOS.contains(v))
        .ok_or(NOT_THAT)?;
    let mut out = Map::new();
    out.insert("do".into(), json!(verb));
    for (key, max) in [("id", 64), ("value", VALUE_MAX)] {
        if let Some(text) = given.get(key).and_then(Value::as_str) {
            if text.chars().count() > max {
                return Err("That is too long.".to_string());
            }
            out.insert(key.into(), json!(text));
        }
    }
    Ok(Value::Object(out))
}

/// `{status, body}` for the page. A refusal keeps the PC's own `said`.
pub(crate) fn answer(status: u16, text: &str) -> Value {
    let ok = (200..300).contains(&status);
    let parsed = serde_json::from_str::<Value>(text)
        .ok()
        .filter(Value::is_object);
    let body = match parsed {
        Some(v) if ok || v.get("said").is_some_and(Value::is_string) => v,
        _ => {
            let said = match status {
                404 | 501 | 503 => MISSING.to_string(),
                s if (200..300).contains(&s) => "Atlas answered, but not in a way this app can \
                     read. Update the backend by running apply-patches.ps1."
                    .to_string(),
                s => commands::backend_refusal(s, text),
            };
            json!({ "ok": false, "said": said })
        }
    };
    json!({ "status": status, "body": body })
}

fn hidden_answer() -> Value {
    json!({ "status": 403, "body": { "ok": false, "said": HIDDEN } })
}

fn hidden(app: &AppHandle) -> bool {
    crate::lock::app_locked(app) || crate::lock::private_hidden(app)
}

fn require_brain(window: &WebviewWindow) -> Result<(), String> {
    if window.label() == BRAIN_LABEL {
        Ok(())
    } else {
        Err(WRONG_WINDOW.to_string())
    }
}

#[tauri::command]
pub async fn my_lists_get(app: AppHandle, window: WebviewWindow) -> Result<Value, String> {
    require_brain(&window)?;
    if hidden(&app) {
        return Ok(hidden_answer());
    }
    let base = commands::jarvis_base(&app);
    let response = commands::jarvis_client(Some(TIMEOUT))?
        .get(format!("{base}{PATH}"))
        .headers(commands::jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    // Asked again: the lists may have been hidden while the PC was answering.
    if hidden(&app) {
        return Ok(hidden_answer());
    }
    Ok(answer(status, &text))
}

#[tauri::command]
pub async fn my_lists_do(
    app: AppHandle,
    window: WebviewWindow,
    body: Value,
) -> Result<Value, String> {
    require_brain(&window)?;
    let body = body_of(&body)?;
    if hidden(&app) {
        return Ok(hidden_answer());
    }
    require_link_live(&app)?;
    let base = commands::jarvis_base(&app);
    let response = commands::jarvis_client(Some(TIMEOUT))?
        .post(format!("{base}{PATH}"))
        .headers(commands::jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    if hidden(&app) {
        return Ok(hidden_answer());
    }
    Ok(answer(status, &text))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_known_changes_with_an_id_and_words_are_sent() {
        let b = body_of(
            &json!({"do": "sub_price", "id": "a1", "value": "12", "approve": true,
            "folder": "C:/x"}),
        )
        .unwrap();
        assert_eq!(b, json!({"do": "sub_price", "id": "a1", "value": "12"}));
        for bad in [json!({}), json!({"do": "approve"}), json!({"do": 1})] {
            assert!(body_of(&bad).is_err(), "{bad}");
        }
        let long = "x".repeat(VALUE_MAX + 1);
        assert!(body_of(&json!({"do": "post_words", "value": long})).is_err());
    }

    #[test]
    fn the_pcs_own_words_pass_and_nothing_else_does() {
        let no = answer(400, r#"{"ok": false, "said": "Give a number of days."}"#);
        assert_eq!(no["body"]["said"], "Give a number of days.");
        assert_eq!(answer(404, "Not Found")["body"]["said"], MISSING);
        let e = answer(500, "SECRET")["body"].to_string();
        assert!(e.contains("500") && !e.contains("SECRET"), "{e}");
    }
}
