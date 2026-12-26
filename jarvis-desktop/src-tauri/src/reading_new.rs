//! Settings -> "Reading new things" (2026-12-26; backend
//! jarvis_reading_log.py; JARVIS-API.md "Reading new things").
//!
//! Four commands, Settings window only (permissions/surfaces.toml):
//!
//! * [`get_reading`] - `GET /api/reading`: the three settings and one row per
//!   thing Atlas reads in the background. A read.
//! * [`set_reading`] - `POST /api/reading`: ONE change (a setting, or for one
//!   source: switch on or off, pause, leave a folder out, look now, read older
//!   again, forget). Switching chat topic notes ON raises its card on the PC.
//! * [`get_chat_notes`] - `GET /api/chat-notes`: the topic notes. A read.
//! * [`change_chat_note`] - `POST /api/chat-notes`: ONE change to one note
//!   (edit, remove, keep, use the newer one).
//!
//! NEITHER IS HELD ON A STALE LINK and neither raises a card: none of these
//! lets Atlas read anything it may not already read - a source's own switch
//! still decides that. Written down here so "no card" stays a decision.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const READING_PATH: &str = "/api/reading";
pub(crate) const NOTES_PATH: &str = "/api/chat-notes";
pub(crate) const MAIL_NOTES_PATH: &str = "/api/email-notes";

/// Which source's notes: email, else the chat topic notes.
fn notes_path(list: Option<&str>) -> &'static str {
    if list == Some("email") {
        MAIL_NOTES_PATH
    } else {
        NOTES_PATH
    }
}
const NOTE_ACTIONS: [&str; 4] = ["edit", "remove", "keep", "use_newer"];
const MAX_NOTE_CHARS: usize = 400;

/// What a backend without `jarvis_reading_log.py` is told. The page holds the
/// same words (`reading-new-settings.js`, `MISSING`).
pub(crate) const READING_MISSING: &str =
    "Your PC's Atlas cannot show reading new things yet - run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

/// The three settings. Their values are checked by the PC.
const SETTINGS: [&str; 3] = ["how_often", "on_find", "redo"];
const ACTIONS: [&str; 3] = ["read", "redo", "forget"];
const MAX_FOLDER_CHARS: usize = 300;

const READ_TIMEOUT: Duration = Duration::from_secs(15);
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);

/// [`get_reading`]'s reading of the answer: the PC's own body once it carries a
/// `settings` list; `available: false` from a PC without the route; the PC's
/// own sentence otherwise.
pub(crate) fn view_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        let v: serde_json::Value =
            serde_json::from_str(body).map_err(|_| UNREADABLE.to_string())?;
        // The PC says plainly when its reading log cannot be opened.
        if v.get("ok") == Some(&serde_json::Value::Bool(false)) {
            return Ok(v);
        }
        if v.get("settings").is_some_and(|s| s.is_array())
            && v.get("sources").is_some_and(|s| s.is_array())
        {
            return Ok(v);
        }
        return Err(UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": READING_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// A change's answer: `{"ok": true, "words": ...}`, [`READING_MISSING`] from an
/// older PC, and the PC's own sentence for a refusal.
pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.get("words").is_some_and(|w| w.is_string()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Err(READING_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// One change from the page, as ONE nested object (prompt_coach.rs
/// `CoachChange`: one object has no argument order to get wrong).
#[derive(serde::Deserialize, Default, Debug)]
#[serde(default)]
pub struct ReadingChange {
    pub setting: Option<String>,
    pub value: Option<String>,
    pub source: Option<String>,
    pub on: Option<bool>,
    pub paused: Option<bool>,
    pub leave_out: Option<String>,
    pub add: Option<bool>,
    pub action: Option<String>,
}

fn plain_id(s: &str) -> bool {
    !s.is_empty() && s.len() <= 32 && s.chars().all(|c| c.is_ascii_lowercase() || c == '_')
}

/// The body of ONE change, or why it is not sent. The sources are the PC's own
/// list, so a source's name is only checked for shape.
pub(crate) fn change_body(change: &ReadingChange) -> Result<serde_json::Value, String> {
    const NOT_ONE: &str = "Change one thing at a time.";
    if let Some(setting) = change.setting.as_deref() {
        let value = change.value.as_deref().unwrap_or("");
        if !SETTINGS.contains(&setting) || !plain_id(value) {
            return Err("There is no reading setting like that.".to_string());
        }
        return Ok(serde_json::json!({ "setting": setting, "value": value }));
    }
    let source = change.source.as_deref().unwrap_or("");
    if !plain_id(source) {
        return Err("Atlas does not read that.".to_string());
    }
    if let Some(on) = change.on {
        let alone = change.paused.is_none()
            && change.leave_out.is_none()
            && change.add.is_none()
            && change.action.is_none();
        return if alone {
            Ok(serde_json::json!({ "source": source, "on": on }))
        } else {
            Err(NOT_ONE.to_string())
        };
    }
    match (
        change.paused,
        change.leave_out.as_deref(),
        change.add,
        change.action.as_deref(),
    ) {
        (Some(paused), None, None, None) => {
            Ok(serde_json::json!({ "source": source, "paused": paused }))
        }
        (None, Some(folder), Some(add), None) => {
            let folder = folder.trim();
            if folder.is_empty() || folder.chars().count() > MAX_FOLDER_CHARS {
                return Err("Name a folder inside it, like Holidays/Private.".to_string());
            }
            Ok(serde_json::json!({ "source": source, "leave_out": folder, "add": add }))
        }
        (None, None, None, Some(action)) if ACTIONS.contains(&action) => {
            Ok(serde_json::json!({ "source": source, "action": action }))
        }
        _ => Err(NOT_ONE.to_string()),
    }
}

/// What Atlas reads in the background: `GET /api/reading`.
#[tauri::command]
pub async fn get_reading(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{READING_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_answer(status, &body)
}

/// ONE change: `POST /api/reading`, sent by the page as `{change: {...}}`.
#[tauri::command]
pub async fn set_reading(
    app: AppHandle,
    change: ReadingChange,
) -> Result<serde_json::Value, String> {
    let body = change_body(&change)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{READING_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    change_answer(status, &body)
}

/// The topic notes' answer: the PC's body once it carries a `topics` list, or
/// its own sentence.
pub(crate) fn notes_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| {
                v.get("ok") == Some(&serde_json::Value::Bool(false))
                    || v.get("topics").is_some_and(|t| t.is_array())
            })
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": READING_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// One change to one note from the page.
#[derive(serde::Deserialize, Default, Debug)]
#[serde(default)]
pub struct NoteChange {
    pub line: Option<String>,
    #[serde(rename = "do")]
    pub action: Option<String>,
    pub text: Option<String>,
    /// Which notes: "email", else chats. Never sent in the body.
    pub list: Option<String>,
}

/// The body of ONE note change, or why it is not sent.
pub(crate) fn note_body(change: &NoteChange) -> Result<serde_json::Value, String> {
    const NOT_ONE: &str = "That cannot be done to this note.";
    let line = change.line.as_deref().unwrap_or("");
    let action = change.action.as_deref().unwrap_or("");
    let plain = !line.is_empty() && line.len() <= 32 && line.chars().all(|c| c.is_ascii_hexdigit());
    if !plain || !NOTE_ACTIONS.contains(&action) {
        return Err(NOT_ONE.to_string());
    }
    if action != "edit" {
        return Ok(serde_json::json!({ "line": line, "do": action }));
    }
    let text = change.text.as_deref().unwrap_or("").trim();
    if text.is_empty() || text.chars().count() > MAX_NOTE_CHARS {
        return Err("Write what the note should say.".to_string());
    }
    Ok(serde_json::json!({ "line": line, "do": action, "text": text }))
}

/// A source's notes: `GET /api/chat-notes`, or `/api/email-notes`.
#[tauri::command]
pub async fn get_chat_notes(
    app: AppHandle,
    list: Option<String>,
) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{}", notes_path(list.as_deref())))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    notes_answer(status, &body)
}

/// ONE note changed: `POST /api/chat-notes`, sent as `{change: {...}}`.
#[tauri::command]
pub async fn change_chat_note(
    app: AppHandle,
    change: NoteChange,
) -> Result<serde_json::Value, String> {
    let body = note_body(&change)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{}", notes_path(change.list.as_deref())))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    change_answer(status, &body)
}

#[cfg(test)]
mod tests {
    use super::{
        change_answer, change_body, note_body, notes_answer, view_answer, NoteChange,
        ReadingChange, NOTES_PATH, READING_MISSING, READING_PATH,
    };

    #[test]
    fn a_note_change_is_one_line() {
        assert_eq!(NOTES_PATH, "/api/chat-notes");
        let keep = NoteChange {
            line: Some("ab12".into()),
            action: Some("keep".into()),
            ..Default::default()
        };
        assert_eq!(
            note_body(&keep).unwrap(),
            serde_json::json!({"line": "ab12", "do": "keep"})
        );
        let empty = NoteChange {
            line: Some("ab12".into()),
            action: Some("edit".into()),
            text: Some("  ".into()),
            ..Default::default()
        };
        assert_eq!(super::notes_path(Some("email")), "/api/email-notes");
        assert_eq!(super::notes_path(None), NOTES_PATH);
        assert!(note_body(&empty).is_err());
        assert!(note_body(&NoteChange::default()).is_err());
        assert!(notes_answer(200, r#"{"ok": true, "topics": []}"#).is_ok());
        assert!(notes_answer(200, r#"{"ok": true}"#).is_err());
    }

    #[test]
    fn the_view_is_passed_on_unchanged() {
        let view = r#"{"ok": true, "settings": [], "sources": []}"#;
        let want: serde_json::Value = serde_json::from_str(view).unwrap();
        assert_eq!(view_answer(200, view).unwrap(), want);
        assert_eq!(READING_PATH, "/api/reading");
        assert!(view_answer(200, r#"{"ok": true}"#).is_err());
        let broken = r#"{"ok": false, "error": "no key"}"#;
        assert_eq!(view_answer(200, broken).unwrap()["error"], "no key");
        let old = view_answer(404, "").unwrap();
        assert_eq!(old["available"], false);
        assert_eq!(old["why"], READING_MISSING);
    }

    #[test]
    fn a_change_is_one_thing() {
        let setting = ReadingChange {
            setting: Some("how_often".into()),
            value: Some("ask".into()),
            ..Default::default()
        };
        assert_eq!(
            change_body(&setting).unwrap(),
            serde_json::json!({"setting": "how_often", "value": "ask"})
        );
        let folder = ReadingChange {
            source: Some("photos".into()),
            leave_out: Some(" Holidays/Private ".into()),
            add: Some(true),
            ..Default::default()
        };
        assert_eq!(
            change_body(&folder).unwrap(),
            serde_json::json!({"source": "photos", "leave_out": "Holidays/Private", "add": true})
        );
        let two = ReadingChange {
            source: Some("photos".into()),
            paused: Some(true),
            action: Some("forget".into()),
            ..Default::default()
        };
        assert!(change_body(&two).is_err());
        assert!(change_body(&ReadingChange::default()).is_err());
        assert_eq!(
            change_answer(200, r#"{"ok": true, "words": "Saved."}"#).unwrap()["words"],
            "Saved."
        );
        assert_eq!(change_answer(404, "").unwrap_err(), READING_MISSING);
    }
}
