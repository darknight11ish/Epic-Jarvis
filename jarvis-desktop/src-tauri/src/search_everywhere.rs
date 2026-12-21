//! Settings -> "Search everywhere" (2026-12-13; backend
//! jarvis_search_everywhere.py; JARVIS-API.md "Search everywhere").
//!
//! Two commands, Settings window only (permissions/surfaces.toml):
//!
//! * [`get_search_everywhere`] - `GET /api/search-everywhere`: which of the
//!   four places (old chats, saved facts, files, notes) one "search
//!   everywhere for ..." looks in. A read.
//! * [`set_search_everywhere`] - `POST /api/search-everywhere {"source",
//!   "on"}`: ONE place on or off.
//!
//! NEITHER IS HELD ON A STALE LINK and neither raises a card, the same shape as
//! the prompt coach: a switch only narrows or restores which of the owner's own
//! places one on-screen search reads, and the answer never leaves the PC or
//! reaches a model. Written down here so "no card" stays a decision.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const SEARCH_EVERYWHERE_PATH: &str = "/api/search-everywhere";

/// What a backend without `jarvis_search_everywhere.py` is told. The page
/// holds the same words (`search-everywhere-settings.js`, `MISSING`).
pub(crate) const SEARCH_EVERYWHERE_MISSING: &str =
    "Your PC's Atlas cannot show search everywhere yet - run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

/// The four places, in the PC's own order. A change naming anything else is
/// refused here before it is sent, so a page bug cannot write a stray key.
const SOURCES: [&str; 4] = ["chats", "facts", "files", "notes"];

const READ_TIMEOUT: Duration = Duration::from_secs(15);
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);

fn readable(v: &serde_json::Value) -> bool {
    v.get("sources")
        .and_then(|s| s.as_array())
        .is_some_and(|rows| {
            !rows.is_empty()
                && rows.iter().all(|r| {
                    r.get("id").is_some_and(|i| i.is_string())
                        && r.get("on").is_some_and(|o| o.is_boolean())
                })
        })
}

/// [`get_search_everywhere`]'s reading of the answer: the PC's own body once
/// it really carries a `sources` list of `{id, on}`; `available: false` from a
/// PC without the route; the PC's own sentence otherwise.
pub(crate) fn view_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(readable)
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": SEARCH_EVERYWHERE_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// A change's answer: the same body as the read (the PC sends the whole view
/// back with `said`), [`SEARCH_EVERYWHERE_MISSING`] from an older PC, and the
/// PC's own sentence for a refusal.
pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(readable)
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Err(SEARCH_EVERYWHERE_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// The body of ONE change, or why it is not sent.
pub(crate) fn change_body(source: &str, on: bool) -> Result<serde_json::Value, String> {
    if !SOURCES.contains(&source) {
        return Err(format!("Search everywhere has no place called {source:?}."));
    }
    Ok(serde_json::json!({ "source": source, "on": on }))
}

/// One change from the page, as ONE nested object - the prompt coach's lesson
/// (prompt_coach.rs `CoachChange`): one object has no argument order to get
/// wrong.
#[derive(serde::Deserialize, Default, Debug)]
#[serde(default)]
pub struct SearchChange {
    pub source: Option<String>,
    pub on: Option<bool>,
}

/// Which places search everywhere looks in: `GET /api/search-everywhere`.
#[tauri::command]
pub async fn get_search_everywhere(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{SEARCH_EVERYWHERE_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_answer(status, &body)
}

/// ONE place on or off: `POST /api/search-everywhere {"source", "on"}`,
/// sent by the page as `{change: {source, on}}`. At
/// once, both directions, no card - see this module's note at the top.
#[tauri::command]
pub async fn set_search_everywhere(
    app: AppHandle,
    change: SearchChange,
) -> Result<serde_json::Value, String> {
    let body = change_body(
        change.source.as_deref().unwrap_or(""),
        change
            .on
            .ok_or_else(|| "Say whether to turn it on or off.".to_string())?,
    )?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{SEARCH_EVERYWHERE_PATH}"))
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
        change_answer, change_body, view_answer, SEARCH_EVERYWHERE_MISSING, SEARCH_EVERYWHERE_PATH,
    };

    /// jarvis_search_everywhere.view(), word for word.
    const VIEW: &str = r#"{"ok": true, "sources": [
        {"id": "chats", "label": "Old chats", "on": true},
        {"id": "facts", "label": "Saved facts", "on": true},
        {"id": "files", "label": "Files", "on": false},
        {"id": "notes", "label": "Notes", "on": true}],
        "chats": true, "facts": true, "files": false, "notes": true}"#;

    #[test]
    fn the_view_is_passed_on_unchanged() {
        let want: serde_json::Value = serde_json::from_str(VIEW).unwrap();
        assert_eq!(view_answer(200, VIEW).unwrap(), want);
        assert_eq!(SEARCH_EVERYWHERE_PATH, "/api/search-everywhere");
        assert!(view_answer(200, r#"{"ok": true}"#).is_err());
        assert!(view_answer(200, r#"{"sources": [{"id": "chats"}]}"#).is_err());
        let old = view_answer(404, "").unwrap();
        assert_eq!(old["available"], false);
        assert_eq!(old["why"], SEARCH_EVERYWHERE_MISSING);
    }

    #[test]
    fn a_change_names_one_of_the_four_places() {
        assert_eq!(
            change_body("files", false).unwrap(),
            serde_json::json!({"source": "files", "on": false})
        );
        assert!(change_body("email", true).is_err());
        assert!(change_body("", true).is_err());
        assert_eq!(change_answer(200, VIEW).unwrap()["files"], false);
        assert_eq!(
            change_answer(404, "").unwrap_err(),
            SEARCH_EVERYWHERE_MISSING
        );
        let said = "Search everywhere has no place called \"mail\".";
        let body = serde_json::json!({"ok": false, "why": said}).to_string();
        assert!(change_answer(400, &body).is_err());
    }
}
