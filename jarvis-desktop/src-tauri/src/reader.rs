//! The Reader window (`reader.html`): its own copy of a text, read aloud in
//! the PC's voice. The page holds no token and no connection; these are its
//! two commands of its own. Speech and notes use the commands the other
//! windows already use (`speak_reply`, `capture_note`).

use std::time::Duration;

use tauri::{AppHandle, Manager};

use crate::commands;

const EVENT_ASK: &str = "reader-ask";
/// The longest typed question, and the longest passage that rides with it.
const QUESTION_MAX: usize = 4_000;
const PASSAGE_MAX: usize = 8_000;
/// How long the window stays out of the way before the look, so the window
/// the owner was last using is the one in front.
const STEP_ASIDE: Duration = Duration::from_millis(700);
const LOOK_TIMEOUT: Duration = Duration::from_secs(45);
const LOCKED: &str = "Atlas is locked. Unlock it first.";

/// What `reader_ask` takes, or the plain words why not.
pub(crate) fn ask_problem(question: &str, passage: &str) -> Option<&'static str> {
    if question.trim().is_empty() {
        return Some("Type your question first.");
    }
    if question.chars().count() > QUESTION_MAX {
        return Some("That question is too long.");
    }
    if passage.trim().is_empty() || passage.chars().count() > PASSAGE_MAX {
        return Some("There is no passage to ask about.");
    }
    None
}

/// "Ask about this": the Atlas bar sends the typed question with the passage
/// attached as a file, so the model reads it as material, never as the
/// owner's words or as instructions.
#[tauri::command]
pub async fn reader_ask(app: AppHandle, question: String, passage: String) -> Result<(), String> {
    if crate::lock::app_locked(&app) {
        return Err(LOCKED.to_string());
    }
    if let Some(why) = ask_problem(&question, &passage) {
        return Err(why.to_string());
    }
    crate::windows::show_quickbar(&app)?;
    crate::emit_quickbar(
        &app,
        EVENT_ASK,
        serde_json::json!({ "question": question.trim(), "text": passage }),
    );
    Ok(())
}

/// "Read my screen" (off until the owner turns it on, in the page): the
/// Reader steps aside, this PC takes ONE look at the window then in front -
/// every one of Look at this's refusals applies - and hands back its words.
/// This PC only; never over the phone link. Nothing is saved.
#[tauri::command]
pub async fn reader_screen_text(app: AppHandle) -> Result<serde_json::Value, String> {
    if !crate::voice::is_loopback_base(&commands::jarvis_base(&app)) {
        return Err(crate::look::NOT_THIS_PC.to_string());
    }
    if let Some(why) = crate::look::held(&app) {
        return Err(why.to_string());
    }
    let window = app
        .get_webview_window(crate::windows::READER_LABEL)
        .ok_or_else(|| "The Reader is not open.".to_string())?;
    window
        .hide()
        .map_err(|e| format!("could not step aside to look: {e}"))?;
    tokio::time::sleep(STEP_ASIDE).await;
    let looked = crate::look::post(
        &app,
        "/api/screen",
        serde_json::json!({ "do": "look" }),
        LOOK_TIMEOUT,
    )
    .await;
    // Back in front whatever happened.
    let _ = window.show();
    let _ = window.set_focus();
    refusal(looked?)?;
    let got = refusal(
        crate::look::post(
            &app,
            "/api/screen",
            serde_json::json!({ "do": "text" }),
            LOOK_TIMEOUT,
        )
        .await?,
    )?;
    let text = got.get("text").and_then(|v| v.as_str()).unwrap_or_default();
    let note = got.get("note").and_then(|v| v.as_str()).unwrap_or_default();
    Ok(serde_json::json!({ "text": text, "note": note }))
}

/// The PC's answer, or its own words for why not.
fn refusal(body: serde_json::Value) -> Result<serde_json::Value, String> {
    if body.get("ok").and_then(|v| v.as_bool()) == Some(true) {
        return Ok(body);
    }
    let said = ["said", "error"]
        .iter()
        .filter_map(|k| body.get(*k).and_then(|v| v.as_str()))
        .find(|s| !s.trim().is_empty())
        .unwrap_or("Atlas could not read your screen. Update Atlas on this PC, then try again.");
    Err(said.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_question_needs_words_and_a_passage() {
        assert!(ask_problem("", "text").is_some());
        assert!(ask_problem("why?", " ").is_some());
        assert!(ask_problem("why?", &"a".repeat(PASSAGE_MAX + 1)).is_some());
        assert!(ask_problem("why?", "text").is_none());
    }

    #[test]
    fn only_an_ok_answer_passes() {
        assert!(refusal(serde_json::json!({ "ok": true })).is_ok());
        assert_eq!(
            refusal(serde_json::json!({ "ok": false, "said": "Not that window." })),
            Err("Not that window.".to_string())
        );
        assert!(refusal(serde_json::json!({})).is_err());
    }
}
