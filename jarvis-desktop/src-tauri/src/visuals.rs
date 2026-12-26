//! Picture cards in chat (docs/JARVIS-API.md section 269;
//! backend/jarvis_visuals.py).
//!
//! * [`chat_visual`] - `GET /api/chat/visual?id=<32 hex>`. The chat stream
//!   said `: jarvis-visual <id>`; the Jarvis bar asks for the card here and
//!   `visual-chat.js` checks it again and draws it.
//! * [`save_visual`] - `POST /api/chat/visual/export` with the card the bar is
//!   showing and a format, then Windows' own "Save as" box. The PC writes the
//!   words of the file from the checked card; this app writes them where the
//!   owner picks. The file is not encrypted.
//!
//! A card is part of the answer, so it is shown when the answer is. Saving one
//! writes a plain file, so it is refused while the private lists are hidden or
//! App lock has locked Atlas, like the other exports. The token is never
//! logged or returned.

use std::time::Duration;

use tauri::AppHandle;

use crate::brain::{save_dialog, SaveAs};
use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

const VISUAL_PATH: &str = "/api/chat/visual";
const EXPORT_PATH: &str = "/api/chat/visual/export";
const TIMEOUT: Duration = Duration::from_secs(15);

/// The PC's own words (`jarvis_visuals.GONE`).
pub(crate) const GONE: &str =
    "This picture is no longer kept on the PC. Ask Atlas to make it again.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

/// The biggest card the page may send back to be saved (the PC's checker
/// takes at most 8,000 characters from the model).
const CARD_MAX: usize = 32_000;

/// The four formats: the "Save as" box's words for each, and its extension.
pub(crate) fn save_as(format: &str) -> Option<SaveAs> {
    let (name, spec, ext) = match format {
        "page" => ("Web page", "*.html", "html"),
        "picture" => ("Picture (SVG)", "*.svg", "svg"),
        "table" => ("Spreadsheet (CSV)", "*.csv", "csv"),
        "text" => ("Text file", "*.txt", "txt"),
        _ => return None,
    };
    Some(SaveAs {
        name,
        spec,
        ext,
        title: "Save this card",
    })
}

/// A card id as the PC makes it: 32 lowercase hex characters, so it can never
/// carry a `&`, `/`, `?` or `..` into the route.
pub(crate) fn valid_id(id: &str) -> bool {
    id.len() == 32 && id.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'))
}

/// The name the box suggests: the PC's, when it is a plain file name with the
/// right ending.
pub(crate) fn file_name(suggested: &str, ext: &str) -> String {
    let ok = suggested.chars().count() <= 60
        && suggested.ends_with(&format!(".{ext}"))
        && !suggested.starts_with('.')
        && suggested
            .chars()
            .all(|c| c.is_alphanumeric() || matches!(c, ' ' | '-' | '_' | '.'));
    if ok {
        suggested.to_string()
    } else {
        format!("Atlas picture.{ext}")
    }
}

fn parsed(body: &str) -> Option<serde_json::Value> {
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object())
}

/// [`chat_visual`]'s reading: `{"visual", "formats"}` on 200; `{"gone": true,
/// "message"}` on any 404 (nothing to draw, and nothing to fix from here).
pub(crate) fn card_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        let got = parsed(body).ok_or_else(|| UNREADABLE.to_string())?;
        let visual = got
            .get("visual")
            .filter(|v| v.is_object())
            .ok_or_else(|| UNREADABLE.to_string())?;
        let formats: Vec<&str> = got
            .get("formats")
            .and_then(|f| f.as_array())
            .map(|f| {
                f.iter()
                    .filter_map(|x| x.as_str())
                    .filter(|x| save_as(x).is_some())
                    .collect()
            })
            .unwrap_or_default();
        return Ok(serde_json::json!({ "visual": visual, "formats": formats }));
    }
    if status == 404 {
        return Ok(serde_json::json!({ "gone": true, "message": GONE }));
    }
    Err(backend_refusal(status, body))
}

/// The export answer: (the file's suggested name, its words).
pub(crate) fn export_answer(
    status: u16,
    body: &str,
    ext: &str,
) -> Result<(String, String), String> {
    if !(200..300).contains(&status) {
        return Err(backend_refusal(status, body));
    }
    let got = parsed(body).ok_or_else(|| UNREADABLE.to_string())?;
    let text = got
        .get("text")
        .and_then(|t| t.as_str())
        .ok_or_else(|| UNREADABLE.to_string())?
        .to_string();
    let name = file_name(
        got.get("filename").and_then(|f| f.as_str()).unwrap_or(""),
        ext,
    );
    Ok((name, text))
}

/// The card a chat answer announced.
#[tauri::command]
pub async fn chat_visual(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    if !valid_id(&id) {
        return Err("that card id is not one Atlas made".to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .get(format!("{base}{VISUAL_PATH}?id={id}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    card_answer(status, &body)
}

/// "Save": the card as a file, where the owner picks. Returns
/// `{"saved": <path>}`, or `{"cancelled": true}`.
#[tauri::command]
pub async fn save_visual(
    app: AppHandle,
    visual: serde_json::Value,
    format: String,
) -> Result<serde_json::Value, String> {
    crate::lock::require_private_shown(&app)?;
    let kind = save_as(&format).ok_or_else(|| "Pick how to save it.".to_string())?;
    if !visual.is_object() || visual.to_string().len() > CARD_MAX {
        return Err("That card cannot be saved.".to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(TIMEOUT))?
        .post(format!("{base}{EXPORT_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "visual": visual, "format": format }))
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    let (name, text) = export_answer(status, &body, kind.ext)?;
    let (tx, rx) = tokio::sync::oneshot::channel();
    // Its own thread: the box needs a single-threaded COM apartment.
    std::thread::spawn(move || {
        let _ = tx.send(save_dialog::pick_as(&name, &kind));
    });
    let picked = rx
        .await
        .map_err(|_| "the save box closed unexpectedly".to_string())??;
    let Some(path) = picked else {
        return Ok(serde_json::json!({ "cancelled": true }));
    };
    std::fs::write(&path, text).map_err(|e| format!("could not save {}: {e}", path.display()))?;
    Ok(serde_json::json!({ "saved": path.display().to_string() }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_the_four_formats_have_a_save_box() {
        for f in ["page", "picture", "table", "text"] {
            assert!(save_as(f).is_some(), "{f}");
        }
        assert!(save_as("exe").is_none());
        assert!(save_as("").is_none());
    }

    #[test]
    fn a_suggested_name_is_plain_or_replaced() {
        assert_eq!(
            file_name("Sleep this week.html", "html"),
            "Sleep this week.html"
        );
        assert_eq!(file_name("Café notes.txt", "txt"), "Café notes.txt");
        for bad in ["..\\x.html", "a/b.html", "x.exe", ".html", "x.html.exe", ""] {
            assert_eq!(file_name(bad, "html"), "Atlas picture.html", "{bad}");
        }
    }

    #[test]
    fn a_card_answer_is_read_and_a_gone_card_says_so() {
        let got = card_answer(
            200,
            r#"{"ok":true,"visual":{"type":"chart"},"formats":["page","exe","table"]}"#,
        )
        .unwrap();
        assert_eq!(got["formats"], serde_json::json!(["page", "table"]));
        assert!(card_answer(404, "{}").unwrap()["gone"].as_bool().unwrap());
        assert!(card_answer(200, "nonsense").is_err());
        assert!(export_answer(400, r#"{"error":"no"}"#, "txt").is_err());
        let (name, text) =
            export_answer(200, r#"{"filename":"A.txt","text":"hi"}"#, "txt").unwrap();
        assert_eq!((name.as_str(), text.as_str()), ("A.txt", "hi"));
    }
}
