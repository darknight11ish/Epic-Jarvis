//! View copy (backend `jarvis_view_copy.py`): the Brain's "Make a view copy"
//! card in History.
//!
//! Two commands, both for the Brain window only:
//!
//! * [`view_copy_get`] - GET `/api/view_copy`: only [`GET_WHAT`] is asked for.
//! * [`view_copy_do`] - POST `/api/view_copy`: `preview` or `make`, nothing else.
//!   Nothing here answers an approval: `make` raises the PC's own card, and is
//!   held while the link to the PC is stale.
//!
//! THIS APP KEEPS NOTHING: the passphrase is handed to the page once, to be
//! read, and is never stored or logged. While the private lists are hidden, or
//! App lock would ask who is there, nothing at all comes back.

use std::time::Duration;

use serde_json::{json, Map, Value};
use tauri::{AppHandle, WebviewWindow};

use crate::brain::require_link_live;
use crate::commands;
use crate::windows::BRAIN_LABEL;

const PATH: &str = "/api/view_copy";
const TIMEOUT: Duration = Duration::from_secs(60);

/// A PC whose backend has no such feature yet.
const MISSING: &str = "Your PC's Atlas has no view copies yet - run apply-patches.ps1 on the PC.";
const HIDDEN: &str = "Your private lists are hidden. Press Show first.";
const WRONG_WINDOW: &str = "Only the Brain can ask for this.";
const NOT_THAT: &str = "That is not something view copies can do.";

const GET_WHAT: [&str; 4] = ["home", "chat", "person", "result"];

/// The query that is sent: a known `what`, and the id of one chat or person.
pub(crate) fn query_of(given: &Value) -> Result<Vec<(&'static str, String)>, String> {
    let what = given
        .get("what")
        .and_then(Value::as_str)
        .and_then(|w| GET_WHAT.iter().find(|x| **x == w))
        .ok_or(NOT_THAT)?;
    let mut out = vec![("what", (*what).to_string())];
    if let Some(Value::String(id)) = given.get("id") {
        if id.chars().count() <= 200 {
            out.push(("id", id.clone()));
        }
    }
    Ok(out)
}

/// The body that is sent: `preview` or `make`, with only the known keys.
pub(crate) fn body_of(given: &Value) -> Result<Value, String> {
    let verb = given
        .get("do")
        .and_then(Value::as_str)
        .filter(|v| matches!(*v, "preview" | "make"))
        .ok_or(NOT_THAT)?;
    let mut out = Map::new();
    out.insert("do".into(), json!(verb));
    for key in ["for", "kind", "id"] {
        if let Some(v @ Value::String(_)) = given.get(key) {
            out.insert(key.into(), v.clone());
        }
    }
    for key in ["agreed", "to_them"] {
        if let Some(v @ Value::Bool(_)) = given.get(key) {
            out.insert(key.into(), v.clone());
        }
    }
    // Ticks: message numbers for a chat, page ids for a person.
    if let Some(Value::Array(picks)) = given.get("picks") {
        if picks.iter().all(|p| p.is_u64() || p.is_string()) && picks.len() <= 500 {
            out.insert("picks".into(), Value::Array(picks.clone()));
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
pub async fn view_copy_get(
    app: AppHandle,
    window: WebviewWindow,
    query: Value,
) -> Result<Value, String> {
    require_brain(&window)?;
    let pairs = query_of(&query)?;
    if hidden(&app) {
        return Ok(hidden_answer());
    }
    let base = commands::jarvis_base(&app);
    let response = commands::jarvis_client(Some(TIMEOUT))?
        .get(format!("{base}{PATH}"))
        .query(&pairs)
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
pub async fn view_copy_do(
    app: AppHandle,
    window: WebviewWindow,
    body: Value,
) -> Result<Value, String> {
    require_brain(&window)?;
    let body = body_of(&body)?;
    if hidden(&app) {
        return Ok(hidden_answer());
    }
    if body["do"] == "make" {
        require_link_live(&app)?;
    }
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
    fn only_preview_and_make_with_their_own_keys_are_sent() {
        let b = body_of(
            &json!({"do": "make", "for": "Sam", "kind": "chat", "id": "c-1",
            "picks": [0, 3], "agreed": true, "approve": true, "folder": "C:/x"}),
        )
        .unwrap();
        assert_eq!(
            b,
            json!({"do": "make", "for": "Sam", "kind": "chat", "id": "c-1", "picks": [0, 3],
                "agreed": true})
        );
        for bad in [json!({}), json!({"do": "approve"}), json!({"do": 1})] {
            assert!(body_of(&bad).is_err(), "{bad}");
        }
        let odd = body_of(&json!({"do": "preview", "picks": [{"a": 1}], "to_them": "yes"}));
        assert_eq!(odd.unwrap(), json!({"do": "preview"}));
    }

    #[test]
    fn only_known_reads_are_asked() {
        let q = query_of(&json!({"what": "chat", "id": "c-1", "token": "x"})).unwrap();
        assert_eq!(q.len(), 2);
        assert_eq!((q[1].0, q[1].1.as_str()), ("id", "c-1"));
        assert!(query_of(&json!({"what": "secrets"})).is_err());
    }

    #[test]
    fn the_pcs_own_words_pass_and_nothing_else_does() {
        let no = answer(409, r#"{"ok": false, "said": "Tick at least one thing."}"#);
        assert_eq!(no["body"]["said"], "Tick at least one thing.");
        assert_eq!(answer(404, "Not Found")["body"]["said"], MISSING);
        let e = answer(500, "SECRET")["body"].to_string();
        assert!(e.contains("500") && !e.contains("SECRET"), "{e}");
    }
}
