//! Write Like Me (jarvis_voiceprint.py; JARVIS-API section 133): the desktop
//! bridge for the Settings page `src/voiceprint-settings.js`.
//!
//! WIRED (PR #665): `src/lib.rs` registers the four commands and `build.rs`
//! generates a permission for each; `permissions/surfaces.toml`'s `voiceprint`
//! set names the four `allow-*` permissions and `capabilities/settings.json`
//! grants that set to the Settings window, and to no other. Settings only.
//!
//! Two more commands (2026-12-10) carry the guided training: `voiceprint_training`
//! (a read) and `voiceprint_action` (one change, to a route from a closed list).
//!
//! Two carry "bring in writing" (2026-12-27): `voiceprint_import_status` (a
//! read) and `voiceprint_import_start`, which opens the Windows "Open" dialog
//! HERE and sends only the files the owner chose to this PC's Atlas. The page
//! can never name a path. Keep, Skip and Stop go through `voiceprint_action`.
//!
//! The four commands are thin: the PC owns the truth (`GET /api/voiceprint`,
//! `POST /api/voiceprint/sample|forget|enabled`), the phone and the desktop render
//! the same words, and nothing here approves a card or applies anything by itself.
//! A read is never held; the three writes are held while the link catches up
//! (rule 4), the same way every other Settings write is.
//! Each request is bounded to 30 s; the client never follows a redirect (a
//! redirect would carry `X-Jarvis-Token` to wherever it pointed) and never uses a
//! proxy, the same shape `appearance.rs` uses.

use serde::{Deserialize, Serialize};
use tauri::AppHandle;

use crate::commands;
use crate::folders;
use crate::look;

const LIST: &str = "/api/voiceprint";
const SAMPLE: &str = "/api/voiceprint/sample";
const FORGET: &str = "/api/voiceprint/forget";
const ENABLED: &str = "/api/voiceprint/enabled";
const TRAINING: &str = "/api/voiceprint/training";
const EDIT: &str = "/api/voiceprint/learn_edit";
const IMPORT: &str = "/api/voiceprint/import";
const IMPORT_SCAN: &str = "/api/voiceprint/import/scan";

/// The guided-training writes the page may ask for, and the route each one
/// maps to. A closed list: the page never names a path, so a bug or a hostile
/// page cannot make this command talk to any other route.
///
/// Two of them (`draft`, `pick`, `score`) keep none of the owner's words and
/// may also come from the paired phone; `edit`, `add_type` and `remove_type`
/// write his own words or the kinds he named, and the PC answers those for
/// this PC only.
fn action_route(action: &str) -> Option<&'static str> {
    match action {
        "draft" => Some("/api/voiceprint/training/draft"),
        "pick" => Some("/api/voiceprint/training/pick"),
        "score" => Some("/api/voiceprint/score"),
        "edit" => Some(EDIT),
        "add_type" => Some("/api/voiceprint/types"),
        "remove_type" => Some("/api/voiceprint/types/remove"),
        // Bringing in writing from files: ONE piece kept or skipped per tap,
        // and "stop", which drops what has not been kept.
        "import_keep" => Some("/api/voiceprint/import/keep"),
        "import_skip" => Some("/api/voiceprint/import/skip"),
        "import_stop" => Some("/api/voiceprint/import/stop"),
        // Delete every sample; the page asks first, the PC wants confirm:true.
        "forget_all" => Some("/api/voiceprint/forget_all"),
        _ => None,
    }
}

/// Writes are held while the link catches up (CLAUDE.md rule 4): the same
/// sentence every other Settings write uses, and the page greys its controls
/// with the same words. A READ is never held.
const STALE_HELD: &str = "The connection to Jarvis is catching up, so nothing can be sent \
     until it does.";

/// Why one of the three writes may not be sent now, or `None` when it may.
fn held(app: &AppHandle) -> Option<&'static str> {
    if look::stale(app) {
        Some(STALE_HELD)
    } else {
        None
    }
}

/// One sample the owner taught. Text is already stripped by the PC.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Sample {
    pub id: String,
    #[serde(default)]
    pub text: String,
    #[serde(default)]
    pub kind: String,
    #[serde(default)]
    pub prompt: String,
}

/// `GET /api/voiceprint`, in the shape the page and the phone render.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct Status {
    #[serde(default)]
    pub available: bool,
    #[serde(default)]
    pub enabled: bool,
    #[serde(default)]
    pub samples: Vec<Sample>,
    #[serde(default)]
    pub count: i64,
    #[serde(default)]
    pub scrubber: bool,
    #[serde(default)]
    pub message: String,
}

fn client() -> Option<reqwest::Client> {
    reqwest::Client::builder()
        .timeout(std::time::Duration::from_secs(30))
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .build()
        .ok()
}

fn sample_problem(text: &str) -> Option<String> {
    let t = text.trim();
    if t.is_empty() {
        return Some("Write or paste something first.".into());
    }
    if t.chars().count() > 4000 {
        return Some("That is too long - at most 4000 characters.".into());
    }
    None
}

fn forget_problem(id: &str, confirm: bool) -> Option<String> {
    if id.trim().is_empty() {
        return Some("There is no sample to forget.".into());
    }
    if !confirm {
        return Some("Forgetting a sample asks first: it cannot be undone.".into());
    }
    None
}

/// The command answers the page's exact words; kept pure so the tests can pin it.
fn enabled_body(on: bool) -> serde_json::Value {
    serde_json::json!({ "enabled": on })
}

async fn answer(response: reqwest::Response) -> Result<serde_json::Value, String> {
    let status = response.status();
    let body: serde_json::Value = response
        .json()
        .await
        .map_err(|e| format!("The PC's answer could not be read ({e})."))?;
    if !status.is_success() {
        let why = body
            .get("message")
            .and_then(|v| v.as_str())
            .unwrap_or("The PC refused that.");
        return Err(why.to_string());
    }
    Ok(body)
}

fn send_error(e: reqwest::Error) -> String {
    if e.is_timeout() {
        "The PC did not answer within 30 seconds, so nothing was changed.".into()
    } else {
        "Jarvis Desktop could not reach the PC's style engine. Nothing was changed.".into()
    }
}

#[tauri::command]
pub async fn voiceprint_status(app: AppHandle) -> Result<serde_json::Value, String> {
    let Some(client) = client() else {
        return Err("Could not build an HTTP client.".into());
    };
    let url = format!("{}{LIST}", commands::jarvis_base(&app));
    let response = client
        .get(url)
        .headers(commands::jarvis_headers(&app)?)
        .send()
        .await
        .map_err(send_error)?;
    answer(response).await
}

#[tauri::command]
pub async fn voiceprint_add(
    app: AppHandle,
    text: String,
    prompt: Option<String>,
    register: Option<String>,
) -> Result<serde_json::Value, String> {
    if let Some(why) = held(&app) {
        return Err(why.to_string());
    }
    if let Some(problem) = sample_problem(&text) {
        return Err(problem);
    }
    let Some(client) = client() else {
        return Err("Could not build an HTTP client.".into());
    };
    let url = format!("{}{SAMPLE}", commands::jarvis_base(&app));
    let response = client
        .post(url)
        .headers(commands::jarvis_headers(&app)?)
        .json(&serde_json::json!({
            "text": text,
            "prompt": prompt.unwrap_or_default(),
            "register": register.unwrap_or_default(),
        }))
        .send()
        .await
        .map_err(send_error)?;
    answer(response).await
}

#[tauri::command]
pub async fn voiceprint_forget(
    app: AppHandle,
    id: String,
    confirm: bool,
) -> Result<serde_json::Value, String> {
    if let Some(why) = held(&app) {
        return Err(why.to_string());
    }
    if let Some(problem) = forget_problem(&id, confirm) {
        return Err(problem);
    }
    let Some(client) = client() else {
        return Err("Could not build an HTTP client.".into());
    };
    let url = format!("{}{FORGET}", commands::jarvis_base(&app));
    let response = client
        .post(url)
        .headers(commands::jarvis_headers(&app)?)
        .json(&serde_json::json!({ "id": id, "confirm": true }))
        .send()
        .await
        .map_err(send_error)?;
    answer(response).await
}

/// `GET /api/voiceprint/training?type=<kind>`: the guided plan for one kind of
/// writing (or the emptiest kind when none is named). A read: never held.
#[tauri::command]
pub async fn voiceprint_training(
    app: AppHandle,
    kind: Option<String>,
) -> Result<serde_json::Value, String> {
    let Some(client) = client() else {
        return Err("Could not build an HTTP client.".into());
    };
    let slug = kind.unwrap_or_default();
    if !kind_ok(&slug) {
        return Err("That kind of writing is not valid.".into());
    }
    let url = format!("{}{TRAINING}", commands::jarvis_base(&app));
    let response = client
        .get(url)
        .query(&[("type", slug.as_str())])
        .headers(commands::jarvis_headers(&app)?)
        .send()
        .await
        .map_err(send_error)?;
    answer(response).await
}

/// ONE guided-training change: write two drafts, record a pick, score a text,
/// learn from an edit, add or remove a kind. Held while the link catches up,
/// like every write here. The body is the page's own small object; the route
/// comes only from `action_route`, so the page cannot choose a path.
#[tauri::command]
pub async fn voiceprint_action(
    app: AppHandle,
    action: String,
    body: serde_json::Value,
) -> Result<serde_json::Value, String> {
    if let Some(why) = held(&app) {
        return Err(why.to_string());
    }
    let Some(route) = action_route(&action) else {
        return Err("That is not something Write like me can do.".into());
    };
    if let Some(problem) = body_problem(&body) {
        return Err(problem);
    }
    let Some(client) = client() else {
        return Err("Atlas could not start that request.".into());
    };
    let url = format!("{}{route}", commands::jarvis_base(&app));
    let response = client
        .post(url)
        .headers(commands::jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(send_error)?;
    answer(response).await
}

/// A kind is a short slug (`work_email`, `x_newsletters`) or empty. Anything
/// else never reaches the URL.
fn kind_ok(kind: &str) -> bool {
    kind.len() <= 40
        && kind
            .chars()
            .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '_')
}

/// A body must be a small JSON object. The PC checks every field again; this
/// only keeps a runaway page from sending a document.
fn body_problem(body: &serde_json::Value) -> Option<String> {
    if !body.is_object() {
        return Some("That request was not shaped correctly.".into());
    }
    if body.to_string().chars().count() > 20_000 {
        return Some("That is too much to send at once.".into());
    }
    None
}

/// `GET /api/voiceprint/import`: the piece waiting for Keep or Skip. A read.
#[tauri::command]
pub async fn voiceprint_import_status(app: AppHandle) -> Result<serde_json::Value, String> {
    let Some(client) = client() else {
        return Err("Atlas could not start that request.".into());
    };
    let url = format!("{}{IMPORT}", commands::jarvis_base(&app));
    let response = client
        .get(url)
        .headers(commands::jarvis_headers(&app)?)
        .send()
        .await
        .map_err(send_error)?;
    answer(response).await
}

/// The owner picks files on this PC ("files": documents and saved mail, several
/// at once; "chats": one ChatGPT or Claude export); the PC reads them and
/// offers each piece for Keep or Skip. Nothing is kept by this. Held on a stale
/// link, before the dialog opens and again after it.
#[tauri::command]
pub async fn voiceprint_import_start(
    app: AppHandle,
    source: String,
    address: Option<String>,
) -> Result<serde_json::Value, String> {
    if let Some(why) = held(&app) {
        return Err(why.to_string());
    }
    let picked = match source.as_str() {
        "files" => folders::pick_writing().await?,
        "chats" => folders::pick(folders::picker::What::ChatExport)
            .await?
            .map(|path| vec![path]),
        _ => return Err("Pick files or chats.".into()),
    };
    let Some(paths) = picked else {
        return Ok(serde_json::json!({ "cancelled": true }));
    };
    if let Some(why) = held(&app) {
        return Err(why.to_string());
    }
    let Some(client) = client() else {
        return Err("Atlas could not start that request.".into());
    };
    let url = format!("{}{IMPORT_SCAN}", commands::jarvis_base(&app));
    let response = client
        .post(url)
        .headers(commands::jarvis_headers(&app)?)
        .json(&scan_body(&source, &paths, &address.unwrap_or_default()))
        .send()
        .await
        .map_err(send_error)?;
    answer(response).await
}

fn scan_body(source: &str, paths: &[String], address: &str) -> serde_json::Value {
    serde_json::json!({ "source": source, "paths": paths, "address": address })
}

/// The local-only ON/OFF switch: no card, no model, one small JSON file on the PC.
/// Held while the link catches up, like the two writes above.
#[tauri::command]
pub async fn voiceprint_set_enabled(app: AppHandle, on: bool) -> Result<serde_json::Value, String> {
    if let Some(why) = held(&app) {
        return Err(why.to_string());
    }
    let Some(client) = client() else {
        return Err("Atlas could not start that request.".into());
    };
    let url = format!("{}{ENABLED}", commands::jarvis_base(&app));
    let response = client
        .post(url)
        .headers(commands::jarvis_headers(&app)?)
        .json(&enabled_body(on))
        .send()
        .await
        .map_err(send_error)?;
    answer(response).await
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sample_guard_refuses_empty_and_over_long() {
        assert!(sample_problem("   ").is_some());
        assert!(sample_problem(&"x".repeat(4001)).is_some());
        assert!(sample_problem("A normal message.").is_none());
    }

    #[test]
    fn forget_needs_the_question_answered() {
        assert!(forget_problem("vp1", false).is_some());
        assert!(forget_problem("", true).is_some());
        assert!(forget_problem("vp1", true).is_none());
    }

    #[test]
    fn the_page_cannot_choose_a_route() {
        assert_eq!(
            action_route("draft"),
            Some("/api/voiceprint/training/draft")
        );
        assert_eq!(action_route("pick"), Some("/api/voiceprint/training/pick"));
        assert_eq!(action_route("add_type"), Some("/api/voiceprint/types"));
        assert_eq!(
            action_route("import_keep"),
            Some("/api/voiceprint/import/keep")
        );
        assert_eq!(action_route("import_scan"), None);
        assert_eq!(
            action_route("forget_all"),
            Some("/api/voiceprint/forget_all")
        );
        assert_eq!(action_route("/api/models/install"), None);
        assert_eq!(action_route(""), None);
    }

    #[test]
    fn a_kind_is_a_short_slug_or_nothing() {
        assert!(kind_ok(""));
        assert!(kind_ok("work_email"));
        assert!(kind_ok("x_grant_applications_2"));
        assert!(!kind_ok("../etc"));
        assert!(!kind_ok("Work Email"));
        assert!(!kind_ok(&"a".repeat(41)));
    }

    #[test]
    fn a_body_is_a_small_object() {
        assert!(body_problem(&serde_json::json!({ "task": 1 })).is_none());
        assert!(body_problem(&serde_json::json!("text")).is_some());
        assert!(body_problem(&serde_json::json!({ "text": "x".repeat(21_000) })).is_some());
    }

    #[test]
    fn a_scan_sends_only_the_picked_files() {
        let body = scan_body("files", &["C:\\a.txt".to_string()], "me@example.org");
        assert_eq!(body["source"], "files");
        assert_eq!(body["paths"], serde_json::json!(["C:\\a.txt"]));
        assert_eq!(body.as_object().map(serde_json::Map::len), Some(3));
    }

    #[test]
    fn the_switch_sends_exactly_on() {
        assert_eq!(enabled_body(true), serde_json::json!({ "enabled": true }));
        assert_eq!(enabled_body(false), serde_json::json!({ "enabled": false }));
    }
}
