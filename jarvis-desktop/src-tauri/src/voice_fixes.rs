//! Tap-to-fix for dictation (2026-12-22; docs/JARVIS-API.md, "Tap-to-fix for
//! dictation"): the word list and the learned fixes are kept on the PC
//! (backend/jarvis_voice_fixes.py). These two commands only carry the owner's
//! own taps to `/api/voice/fixes` and read the list back. Nothing is stored
//! here.

use std::time::Duration;

use serde_json::{json, Value};
use tauri::{AppHandle, Manager};

use crate::commands::{backend_unreachable, jarvis_base, jarvis_client, jarvis_headers};

const TIMEOUT: Duration = Duration::from_secs(8);
const OLD_PC: &str = "Atlas on the PC is older and has no word list yet. Update it first.";
const HELD: &str = "The connection to Atlas is catching up, so this cannot be saved until it does.";
const MAX_CHARS: usize = 60;

/// The body for one change, or a refusal. Only the fields that change needs.
pub(crate) fn fix_body(
    op: &str,
    heard: Option<&str>,
    meant: Option<&str>,
    word: Option<&str>,
    id: Option<&str>,
    on: Option<bool>,
) -> Result<Value, String> {
    let text = |value: Option<&str>| -> Result<String, String> {
        let v = value.unwrap_or("").trim();
        if v.is_empty() || v.chars().count() > MAX_CHARS {
            return Err("That word is empty or too long.".to_string());
        }
        Ok(v.to_string())
    };
    match op {
        "fix" | "always" => Ok(json!({ "op": op, "heard": text(heard)?, "meant": text(meant)? })),
        "add_word" => Ok(json!({ "op": op, "word": text(word)? })),
        "forget" if id.is_some() => Ok(json!({ "op": op, "id": text(id)? })),
        "forget" => Ok(json!({ "op": op, "word": text(word)? })),
        "enable" => match on {
            Some(on) => Ok(json!({ "op": op, "on": on })),
            None => Err("Say on or off.".to_string()),
        },
        _ => Err("Unknown change.".to_string()),
    }
}

/// Forgetting, and switching fixes off, only take things away: never held.
pub(crate) fn held_when_stale(body: &Value) -> bool {
    !(body["op"] == "forget" || (body["op"] == "enable" && body["on"] == false))
}

/// The PC's answer, or its own sentence for why not.
pub(crate) fn answer(status: u16, body: &str) -> Result<Value, String> {
    if status == 404 {
        return Err(OLD_PC.to_string());
    }
    let value: Value = serde_json::from_str(body).unwrap_or(Value::Null);
    if (200..300).contains(&status) && value["ok"] == true {
        return Ok(value);
    }
    Err(match value["error"].as_str() {
        Some(why) if !why.is_empty() => why.to_string(),
        _ => format!("Atlas could not do that ({status})."),
    })
}

/// The list: the owner's words and the learned fixes.
#[tauri::command]
pub async fn voice_fixes(app: AppHandle) -> Result<Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .get(format!("{base}/api/voice/fixes"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    answer(status, &response.text().await.unwrap_or_default())
}

/// One change the owner tapped.
#[tauri::command]
pub async fn voice_fix(
    app: AppHandle,
    op: String,
    heard: Option<String>,
    meant: Option<String>,
    word: Option<String>,
    id: Option<String>,
    on: Option<bool>,
) -> Result<Value, String> {
    let body = fix_body(
        &op,
        heard.as_deref(),
        meant.as_deref(),
        word.as_deref(),
        id.as_deref(),
        on,
    )?;
    if held_when_stale(&body) && app.state::<crate::stream::StreamState>().link().stale {
        return Err(HELD.to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .post(format!("{base}/api/voice/fixes"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    answer(status, &response.text().await.unwrap_or_default())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_the_known_changes_with_their_own_fields() {
        let body = fix_body(
            "fix",
            Some(" cocoro "),
            Some("Kokoro"),
            Some("x"),
            None,
            None,
        );
        assert_eq!(
            body.unwrap(),
            json!({"op": "fix", "heard": "cocoro", "meant": "Kokoro"})
        );
        assert!(fix_body("fix", Some("a"), Some(""), None, None, None).is_err());
        assert!(fix_body("enable", None, None, None, None, None).is_err());
        assert!(fix_body("wipe", None, None, None, None, None).is_err());
        let long = "a".repeat(MAX_CHARS + 1);
        assert!(fix_body("add_word", None, None, Some(&long), None, None).is_err());
    }

    #[test]
    fn only_taking_away_goes_through_on_a_stale_link() {
        assert!(!held_when_stale(&json!({"op": "forget", "id": "a"})));
        assert!(!held_when_stale(&json!({"op": "enable", "on": false})));
        assert!(held_when_stale(&json!({"op": "enable", "on": true})));
        assert!(held_when_stale(&json!({"op": "fix"})));
    }

    #[test]
    fn the_pcs_sentence_is_shown() {
        assert_eq!(
            answer(400, r#"{"ok":false,"error":"no"}"#).unwrap_err(),
            "no"
        );
        assert_eq!(answer(404, "").unwrap_err(), OLD_PC);
        assert!(answer(200, r#"{"ok":true}"#).is_ok());
    }
}
