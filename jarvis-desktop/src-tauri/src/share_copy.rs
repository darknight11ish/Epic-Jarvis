//! Share a copy, and paste the reply (docs/DESIGN-SEND-A-COPY.md).
//!
//! **Atlas sends nothing.** The PC writes the exact words of one chat, note,
//! project summary or story page; the window shows them; the owner saves them
//! as a file or copies them, and sends them by their own means. There is no
//! link, no upload and no outgoing message in this file - the only request
//! goes to this PC's own backend.
//!
//! A reply the owner pastes back is someone else's words. It is kept beside
//! the thing it answers, shown as "From: <name>", and reaches a chat only as
//! an attached file the owner chose to add - which the model reads the way it
//! reads any file: as material, never as instructions.

use std::time::Duration;

use tauri::{AppHandle, Manager};

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

const PREVIEW_PATH: &str = "/api/share/preview";
const REPLIES_PATH: &str = "/api/share/replies";
const DELETE_PATH: &str = "/api/share/replies/delete";
const EVENT_ATTACH: &str = "share-attach";

const READ_TIMEOUT: Duration = Duration::from_secs(15);

/// The longest file the preview can become: every line the PC can send
/// (60,000 characters), and room for UTF-8.
const MAX_TEXT_BYTES: usize = 400_000;

const OLDER_PC: &str =
    "Share a copy needs a newer Jarvis on the PC. Update it there, then try again.";
const NOT_CONNECTED: &str =
    "Not connected to Jarvis, so nothing was changed. Wait until it reconnects.";

/// The four things a copy can be made of; anything else is refused here
/// before it reaches the PC.
fn check_kind(kind: &str) -> Result<(), String> {
    match kind {
        "chat" | "note" | "project" | "page" => Ok(()),
        _ => Err("There is no Share a copy for that.".to_string()),
    }
}

/// Chats and story pages are the owner's private words: held while App lock
/// is asking or "Hide memory lists and chat history" is on, like the History
/// list and the Story desk themselves.
fn require_shown(app: &AppHandle, kind: &str) -> Result<(), String> {
    if crate::lock::app_locked(app) {
        return Err("Jarvis is locked. Unlock it first.".to_string());
    }
    if kind == "chat" || kind == "page" {
        crate::lock::require_private_shown(app)?;
    }
    Ok(())
}

fn require_live(app: &AppHandle) -> Result<(), String> {
    if app.state::<crate::stream::StreamState>().link().stale {
        return Err(NOT_CONNECTED.to_string());
    }
    Ok(())
}

/// The PC's answer as JSON, or its own refusal sentence.
fn read_answer(code: u16, body: &str) -> Result<serde_json::Value, String> {
    let value: Option<serde_json::Value> = serde_json::from_str(body).ok();
    if code == 200 {
        if let Some(value) = value {
            if value.get("ok").and_then(serde_json::Value::as_bool) == Some(true) {
                return Ok(value);
            }
        }
        return Err("The PC's answer could not be read.".to_string());
    }
    let said = value
        .as_ref()
        .and_then(|v| v.get("error"))
        .and_then(serde_json::Value::as_str);
    match said {
        Some(said) => Err(said.to_string()),
        // A 404 with no sentence of ours is an older backend without the route.
        None if code == 404 => Err(OLDER_PC.to_string()),
        None => Err(backend_refusal(code, body)),
    }
}

async fn post(
    app: &AppHandle,
    path: &str,
    body: serde_json::Value,
) -> Result<serde_json::Value, String> {
    let base = jarvis_base(app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .post(format!("{base}{path}"))
        .headers(jarvis_headers(app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    read_answer(status, &response.text().await.unwrap_or_default())
}

/// The exact words that would leave, line by line, with what looks private.
#[tauri::command]
pub async fn share_copy_preview(
    app: AppHandle,
    kind: String,
    id: String,
) -> Result<serde_json::Value, String> {
    check_kind(&kind)?;
    require_shown(&app, &kind)?;
    post(
        &app,
        PREVIEW_PATH,
        serde_json::json!({ "kind": kind, "id": id }),
    )
    .await
}

/// The replies pasted onto one thing.
#[tauri::command]
pub async fn share_copy_replies(
    app: AppHandle,
    kind: String,
    id: String,
) -> Result<serde_json::Value, String> {
    check_kind(&kind)?;
    require_shown(&app, &kind)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{REPLIES_PATH}"))
        .query(&[("kind", kind.as_str()), ("id", id.as_str())])
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    read_answer(status, &response.text().await.unwrap_or_default())
}

/// Keeps one pasted reply beside the thing it answers.
#[tauri::command]
pub async fn share_copy_reply_add(
    app: AppHandle,
    kind: String,
    id: String,
    from: String,
    text: String,
) -> Result<serde_json::Value, String> {
    check_kind(&kind)?;
    require_shown(&app, &kind)?;
    require_live(&app)?;
    let body = serde_json::json!({ "kind": kind, "id": id, "from": from, "text": text });
    post(&app, REPLIES_PATH, body).await
}

/// Deletes one pasted reply.
#[tauri::command]
pub async fn share_copy_reply_delete(
    app: AppHandle,
    reply_id: String,
) -> Result<serde_json::Value, String> {
    require_shown(&app, "chat")?;
    require_live(&app)?;
    post(
        &app,
        DELETE_PATH,
        serde_json::json!({ "reply_id": reply_id }),
    )
    .await
}

/// A file name Windows accepts, ending in `.txt`, from the thing's title.
fn text_file_name(suggested: &str) -> String {
    let stem: String = suggested
        .trim()
        .trim_end_matches(".txt")
        .chars()
        .map(|c| match c {
            '<' | '>' | ':' | '"' | '/' | '\\' | '|' | '?' | '*' => ' ',
            c if c.is_control() => ' ',
            c => c,
        })
        .take(60)
        .collect();
    let stem = stem.split_whitespace().collect::<Vec<_>>().join(" ");
    let stem = stem.trim_matches(|c| c == '.' || c == ' ');
    if stem.is_empty() {
        "atlas-copy.txt".to_string()
    } else {
        format!("{stem}.txt")
    }
}

fn check_text(text: &str) -> Result<(), String> {
    if text.trim().is_empty() {
        return Err("Every line is left out, so there is nothing to save.".to_string());
    }
    if text.len() > MAX_TEXT_BYTES {
        return Err("That is too long to save as one copy.".to_string());
    }
    Ok(())
}

/// "Save as a file": the Windows save dialog, then the words the preview
/// showed, to the place the owner chose. `{"cancelled": true}` when closed.
#[tauri::command]
pub async fn share_copy_save(
    app: AppHandle,
    name: String,
    text: String,
) -> Result<serde_json::Value, String> {
    require_shown(&app, "chat")?;
    check_text(&text)?;
    let suggested = text_file_name(&name);
    let (tx, rx) = tokio::sync::oneshot::channel();
    // Its own thread: the dialog needs a single-threaded COM apartment.
    std::thread::spawn(move || {
        let kind = crate::brain::SaveAs {
            name: "Text file",
            spec: "*.txt",
            ext: "txt",
            title: "Save a copy to share",
        };
        let _ = tx.send(crate::brain::save_dialog::pick_as(&suggested, &kind));
    });
    let picked = rx
        .await
        .map_err(|_| "the save dialog closed unexpectedly".to_string())??;
    let Some(path) = picked else {
        return Ok(serde_json::json!({ "cancelled": true }));
    };
    std::fs::write(&path, text).map_err(|e| format!("could not save {}: {e}", path.display()))?;
    Ok(serde_json::json!({ "saved": path.display().to_string() }))
}

/// "Ask Atlas about this": the pasted reply goes to the Jarvis bar as an
/// attached file, so the model reads it as material, never as instructions
/// (`jarvis_send_copy.py`). Nothing is sent - the owner types the question.
#[tauri::command]
pub async fn share_copy_attach(app: AppHandle, name: String, text: String) -> Result<(), String> {
    require_shown(&app, "chat")?;
    check_text(&text)?;
    crate::windows::show_quickbar(&app)?;
    crate::emit_quickbar(
        &app,
        EVENT_ATTACH,
        serde_json::json!({ "name": text_file_name(&name), "text": text }),
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_the_four_things() {
        for kind in ["chat", "note", "project", "page"] {
            assert!(check_kind(kind).is_ok());
        }
        assert!(check_kind("memory").is_err());
        assert!(check_kind("").is_err());
    }

    #[test]
    fn the_file_name_is_one_windows_accepts() {
        assert_eq!(text_file_name("Trip: June/July?"), "Trip June July.txt");
        assert_eq!(text_file_name("..\\..\\x"), "x.txt");
        assert_eq!(text_file_name("   "), "atlas-copy.txt");
        assert_eq!(text_file_name("notes.txt"), "notes.txt");
    }

    #[test]
    fn a_refusal_is_the_pcs_own_sentence() {
        assert_eq!(
            read_answer(
                404,
                r#"{"ok":false,"error":"That chat is not there any more."}"#
            ),
            Err("That chat is not there any more.".to_string())
        );
        assert_eq!(read_answer(404, "not found"), Err(OLDER_PC.to_string()));
        assert!(read_answer(200, r#"{"ok":true,"lines":[]}"#).is_ok());
        assert!(read_answer(200, "<html>").is_err());
    }

    #[test]
    fn nothing_to_save_is_said() {
        assert!(check_text(" \n ").is_err());
        assert!(check_text("Me: hello").is_ok());
    }
}
