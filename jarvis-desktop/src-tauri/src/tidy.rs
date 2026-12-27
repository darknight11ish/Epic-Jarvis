//! "Tidy up" and "Tidy what I say" (2026-12-27; docs/JARVIS-API.md section 72).
//!
//! The words are fixed on the PC by its own model (backend/jarvis_polish.py).
//! This file only carries them there and back, and keeps one local switch:
//! whether dictation and talk-to-type arrive already tidied. Nothing typed or
//! said is stored or logged here.

use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use serde_json::{json, Value};
use tauri::AppHandle;
use tauri_plugin_store::StoreExt;

use crate::commands::{
    backend_unreachable, jarvis_base, jarvis_client, jarvis_headers, SETTINGS_STORE,
};

/// The settings-store key of "Tidy what I say". Off unless set.
const KEY: &str = "tidy_speech";
/// A long page is tidied a paragraph at a time, so this is generous.
const TIMEOUT: Duration = Duration::from_secs(150);
const OLD_PC: &str = "Atlas on the PC is older and cannot tidy text yet. Update it first.";
const TOO_LONG: &str = "That is too long to tidy in one go. Do a shorter piece at a time.";
/// The same limit as the PC's (jarvis_polish.TIDY_MAX).
const MAX_CHARS: usize = 12_000;

/// Whether this PC's Atlas said it can tidy (`dictate.tidy` in its voice
/// status). Until it has said so, dictation is sent exactly as before: an
/// older PC would read `dictate_polished` as an ordinary spoken turn.
static PC_CAN: AtomicBool = AtomicBool::new(false);

pub(crate) fn note_pc(can: bool) {
    PC_CAN.store(can, Ordering::SeqCst);
}

/// "Tidy what I say", read from this PC's settings.
pub(crate) fn speech_on(app: &AppHandle) -> bool {
    app.store(SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get(KEY))
        .and_then(|v| v.as_bool())
        .unwrap_or(false)
}

/// The `source` a Dictate clip is sent as.
pub(crate) fn dictate_source(source: &'static str, on: bool, pc_can: bool) -> &'static str {
    if source == "dictate" && on && pc_can {
        "dictate_polished"
    } else {
        source
    }
}

pub(crate) fn source_for(app: &AppHandle, source: &'static str) -> &'static str {
    dictate_source(source, speech_on(app), PC_CAN.load(Ordering::SeqCst))
}

#[tauri::command]
pub fn get_tidy_speech(app: AppHandle) -> bool {
    speech_on(&app)
}

#[tauri::command]
pub fn set_tidy_speech(app: AppHandle, on: bool) -> Result<bool, String> {
    let store = app
        .store(SETTINGS_STORE)
        .map_err(|e| format!("Could not save that: {e}"))?;
    store.set(KEY, on);
    store
        .save()
        .map_err(|e| format!("Could not save that: {e}"))?;
    Ok(on)
}

/// The body for `POST /api/tidy`: tidy the text, or (`how`) change it the way
/// a spoken command asked.
pub(crate) fn body(text: &str, how: Option<&str>) -> Result<Value, String> {
    if text.chars().count() > MAX_CHARS {
        return Err(TOO_LONG.to_string());
    }
    Ok(match how.filter(|h| !h.is_empty()) {
        Some(how) => json!({ "text": text, "how": how }),
        None => json!({ "text": text }),
    })
}

/// The PC's answer, or its own sentence for why not.
pub(crate) fn answer(status: u16, body: &str) -> Result<Value, String> {
    if status == 404 {
        return Err(OLD_PC.to_string());
    }
    let value: Value = serde_json::from_str(body).unwrap_or(Value::Null);
    if (200..300).contains(&status) && value["ok"] == true && value["text"].is_string() {
        return Ok(value);
    }
    Err(match value["error"].as_str() {
        Some(why) if !why.is_empty() => why.to_string(),
        _ => format!("Atlas could not do that ({status})."),
    })
}

/// Fix the spelling and grammar of a box's words. Changes nothing on the PC.
#[tauri::command]
pub async fn tidy_text(app: AppHandle, text: String, how: Option<String>) -> Result<Value, String> {
    let body = body(&text, how.as_deref())?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .post(format!("{base}/api/tidy"))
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
    fn only_dictation_is_tidied_and_only_when_both_say_yes() {
        assert_eq!(dictate_source("dictate", true, true), "dictate_polished");
        assert_eq!(dictate_source("dictate", false, true), "dictate");
        assert_eq!(dictate_source("dictate", true, false), "dictate");
        assert_eq!(dictate_source("push_to_talk", true, true), "push_to_talk");
    }

    #[test]
    fn the_pcs_own_words_are_the_refusal() {
        assert_eq!(answer(404, "").unwrap_err(), OLD_PC);
        assert_eq!(
            answer(200, r#"{"ok":false,"error":"No."}"#).unwrap_err(),
            "No."
        );
        assert!(answer(200, r#"{"ok":true,"text":"Hi.","parts":[]}"#).is_ok());
        assert_eq!(body("a", Some("")).unwrap(), json!({ "text": "a" }));
        assert!(body(&"a".repeat(MAX_CHARS + 1), None).is_err());
    }
}
