//! The Story desk (`stories.html`, window label "stories"; backend
//! `jarvis_story_desk.py`, `jarvis_story_people.py`, `jarvis_story_cover.py`).
//!
//! Four commands:
//!
//! * [`stories_get`] - GET `/api/stories`: a read. Only [`GET_WHAT`] and
//!   [`GET_KEYS`] are sent on.
//! * [`stories_do`] - POST `/api/stories`: ONE verb. Only [`DOS`], each with
//!   its own keys, is sent on. Nothing here answers an approval: `make` raises
//!   the PC's own card. Held on a stale link, except talking, reading aloud,
//!   the model's help and cancelling an upload ([`needs_live`]).
//! * [`open_stories`] - the window, from the tray, the HUD or the Brain.
//! * [`stories_family`] - "Family is here": full screen and Atlas's other
//!   windows out of the way. A tidy view, not a lock.
//!
//! THIS APP KEEPS NOTHING: words, sound and names go out in a request and are
//! never logged or put in an error sentence. While the private lists are hidden,
//! or App lock would ask who is there, nothing at all comes back.

use std::sync::{Mutex, PoisonError};
use std::time::Duration;

use serde_json::{json, Map, Value};
use tauri::{AppHandle, Manager, WebviewWindow};

use crate::brain::require_link_live;
use crate::commands;
use crate::windows::STORIES_LABEL;

const PATH: &str = "/api/stories";

/// Feedback, question help, cover ideas and transcript reading are model calls on the PC.
const MODEL_TIMEOUT: Duration = Duration::from_secs(180);
/// Everything else that is posted (speech in and out included), and whole views.
const DO_TIMEOUT: Duration = Duration::from_secs(60);
/// One piece of a recording or a file.
const FILE_TIMEOUT: Duration = Duration::from_secs(30);

/// The most one request may weigh: a 2 MiB piece or 80 s of sound, in base64.
const BODY_MAX: usize = 4 * 1024 * 1024;

/// A PC whose backend has no such feature yet.
const MISSING: &str = "Your PC's Atlas has no Story desk yet - run apply-patches.ps1 on the PC.";
const HIDDEN: &str = "Your private lists are hidden, so the Story desk shows nothing. \
     Press Show in the Brain, then try again.";
const WRONG_WINDOW: &str = "Only the Story desk can ask for this.";

const GET_WHAT: [&str; 8] = [
    "book",
    "desk",
    "person",
    "recording",
    "audio",
    "file",
    "page",
    "typed",
];
const GET_KEYS: [&str; 5] = ["person", "rec", "page", "file", "from"];

/// Every verb, with the only keys (beside `do`) that travel with it.
const DOS: &[(&str, &[&str])] = &[
    ("setup", &["folder"]),
    (
        "person_add",
        &["name", "form", "share", "consent", "tree_kind"],
    ),
    (
        "person_set",
        &["person", "form", "share", "consent", "asked", "tree_kind"],
    ),
    (
        "profile",
        &[
            "person", "called", "relation", "born", "place", "about", "photo", "goal", "notice",
        ],
    ),
    ("recording_set", &["person", "rec", "title", "about"]),
    ("recording_aside", &["person", "rec", "back"]),
    (
        "upload_start",
        &["person", "name", "bytes", "title", "recorded", "into"],
    ),
    ("upload_chunk", &["upload", "seq", "data"]),
    ("upload_finish", &["upload", "cancel", "bytes"]),
    ("make", &["person", "what", "rec", "words"]),
    ("fix_line", &["person", "rec", "line", "was", "words"]),
    (
        "mark",
        &["person", "rec", "at", "words", "out", "until", "remove"],
    ),
    (
        "fact",
        &[
            "person", "kind", "words", "other", "from", "rec", "at", "remove",
        ],
    ),
    (
        "card",
        &[
            "person", "id", "text", "col", "tag", "by", "before", "file", "page", "rec", "at",
            "remove",
        ],
    ),
    ("care", &["person", "kind", "words", "remove"]),
    ("note", &["person", "id", "words", "mine", "remove"]),
    ("sitting", &["person", "went", "words"]),
    ("file_set", &["person", "file", "about", "aside"]),
    // "Type out this page": read a photo of a handwritten page, then correct the words.
    ("type_start", &["person", "file"]),
    ("typed_save", &["person", "file", "text", "was"]),
    ("plan", &["person", "minutes"]),
    ("prepare", &["person", "topic", "tender"]),
    ("spark", &["person", "cards"]),
    ("notice", &["person", "keep", "remove"]),
    ("skip_question", &["person", "id"]),
    ("page_new", &["person", "title"]),
    ("page_aside", &["person", "page", "back"]),
    ("person_rename", &["person", "name"]),
    ("preset_answer", &["act"]),
    ("page_save", &["person", "page", "text", "was"]),
    ("page_state", &["person", "page", "state"]),
    ("page_order", &["person", "pages"]),
    (
        "feedback",
        &["person", "page", "kind", "text", "part", "who"],
    ),
    ("final_check", &["person"]),
    ("finish", &["person", "title"]),
    ("export", &["person", "title"]),
    ("listen", &["person", "rec", "at", "question"]),
    ("dictate", &["wav"]),
    ("aloud", &["person", "page", "text", "manner", "real"]),
    ("say", &["text", "voice", "manner"]),
    (
        "cover",
        &[
            "person",
            "feeling",
            "look",
            "colours",
            "letters",
            "shape",
            "place",
            "title",
            "subtitle",
            "author",
            "picture",
            "detail",
            "era",
            "never",
            "own_feeling",
            "own_look",
            "own_colours",
            "scene",
        ],
    ),
    ("checkin", &["person", "every", "done"]),
    ("cover_ideas", &["person"]),
    ("cover_prompt", &["person"]),
    (
        "publish_set",
        &[
            "person",
            "size",
            "binding",
            "art",
            "copies",
            "name",
            "answer",
            "photo",
            "ok",
            "own_words",
        ],
    ),
    ("publish_check", &["person"]),
    ("book_pdf", &["person"]),
];

/// A plain value: words, a number, yes/no, or a list of words. Never an object.
fn plain(v: &Value) -> bool {
    match v {
        Value::String(_) | Value::Number(_) | Value::Bool(_) => true,
        Value::Array(a) => a.iter().all(Value::is_string),
        _ => false,
    }
}

/// The body that is sent: a known verb and its own plain values, or why not.
pub(crate) fn body_of(given: &Value) -> Result<Value, String> {
    const NOT_THAT: &str = "That is not something the Story desk can do.";
    let verb = given.get("do").and_then(Value::as_str).ok_or(NOT_THAT)?;
    let (verb, keys) = DOS.iter().find(|(v, _)| *v == verb).ok_or(NOT_THAT)?;
    let mut out = Map::new();
    out.insert("do".into(), json!(verb));
    for key in *keys {
        if let Some(v) = given.get(*key).filter(|v| plain(v)) {
            out.insert((*key).into(), v.clone());
        }
    }
    let out = Value::Object(out);
    if out.to_string().len() > BODY_MAX {
        return Err("That is too big to send in one piece.".to_string());
    }
    Ok(out)
}

/// The query that is sent: a known `what` and the known keys.
pub(crate) fn query_of(given: &Value) -> Result<Vec<(&'static str, String)>, String> {
    let what = given
        .get("what")
        .and_then(Value::as_str)
        .and_then(|w| GET_WHAT.iter().find(|x| **x == w))
        .ok_or("There is no such part of the Story desk.")?;
    let mut out = vec![("what", (*what).to_string())];
    for key in GET_KEYS {
        let value = match given.get(key) {
            Some(Value::String(s)) if s.chars().count() <= 400 => s.clone(),
            Some(Value::Number(n)) => n.to_string(),
            _ => continue,
        };
        out.push((key, value));
    }
    Ok(out)
}

/// True for a verb that waits while the event stream is stale. Speech, help to
/// read and throwing an unfinished upload away change nothing that matters.
fn needs_live(body: &Value) -> bool {
    match body["do"].as_str().unwrap_or_default() {
        "dictate" | "say" | "aloud" | "listen" | "plan" | "prepare" | "spark" | "feedback"
        | "final_check" | "cover_ideas" | "cover_prompt" | "publish_check" => false,
        "upload_finish" => body.get("cancel") != Some(&json!(true)),
        // Looking is free; setting how often, or ticking it off, is kept.
        "checkin" => body.get("every").is_some() || body.get("done").is_some(),
        _ => true,
    }
}

fn post_timeout(verb: &str) -> Duration {
    match verb {
        "feedback" | "prepare" | "spark" | "notice" | "listen" | "cover_ideas" => MODEL_TIMEOUT,
        _ => DO_TIMEOUT,
    }
}

fn get_timeout(what: &str) -> Duration {
    match what {
        "audio" | "file" => FILE_TIMEOUT,
        _ => DO_TIMEOUT,
    }
}

/// `{status, body}` for the page. A refusal keeps the PC's own `said`; anything
/// else becomes a plain sentence, never the raw answer.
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

fn require_stories(window: &WebviewWindow) -> Result<(), String> {
    if window.label() == STORIES_LABEL {
        Ok(())
    } else {
        Err(WRONG_WINDOW.to_string())
    }
}

#[tauri::command]
pub async fn stories_get(
    app: AppHandle,
    window: WebviewWindow,
    query: Value,
) -> Result<Value, String> {
    require_stories(&window)?;
    let pairs = query_of(&query)?;
    if hidden(&app) {
        return Ok(hidden_answer());
    }
    let base = commands::jarvis_base(&app);
    let response = commands::jarvis_client(Some(get_timeout(&pairs[0].1)))?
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
pub async fn stories_do(
    app: AppHandle,
    window: WebviewWindow,
    body: Value,
) -> Result<Value, String> {
    require_stories(&window)?;
    let body = body_of(&body)?;
    if hidden(&app) {
        return Ok(hidden_answer());
    }
    if needs_live(&body) {
        require_link_live(&app)?;
    }
    let base = commands::jarvis_base(&app);
    let verb = body["do"].as_str().unwrap_or_default();
    let response = commands::jarvis_client(Some(post_timeout(verb)))?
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

/// Closes the Story desk once its page has saved (windows.rs asks it first).
/// Its own window only: the page holds no permission to destroy any other.
#[tauri::command]
pub async fn stories_close(window: tauri::WebviewWindow) -> Result<(), String> {
    if window.label() != crate::windows::STORIES_LABEL {
        return Err("Only the Story desk can close itself this way.".to_string());
    }
    window
        .destroy()
        .map_err(|e| format!("unable to close the Story desk: {e}"))
}

/// Opens the Story desk. `async` for the reason `commands::open_faces` is:
/// building a window inside a plain command deadlocks on Windows.
#[tauri::command]
pub async fn open_stories(app: AppHandle) -> Result<(), String> {
    crate::windows::show_stories(&app)
}

// ---------------------------------------------------------------------------
// "Family is here"
// ---------------------------------------------------------------------------

/// `Some` while the family view is on: the windows it put away.
static FAMILY: Mutex<Option<Vec<String>>> = Mutex::new(None);

fn family() -> std::sync::MutexGuard<'static, Option<Vec<String>>> {
    FAMILY.lock().unwrap_or_else(PoisonError::into_inner)
}

/// True while the family view is on. `stream.rs` then shows an arriving
/// approval in the small always-on-top Atlas bar, not the HUD: the HUD would
/// sit behind the full-screen desk, and holds what the family view tidies away.
pub(crate) fn family_on() -> bool {
    family().is_some()
}

/// Which windows go away: every visible one but the desk itself and the two
/// small signs that say Atlas is listening or watching.
fn to_hide(windows: &[(String, bool)]) -> Vec<String> {
    windows
        .iter()
        .filter(|(label, visible)| {
            *visible
                && label != STORIES_LABEL
                && label != crate::live::BADGE_LABEL
                && label != crate::look::BADGE_LABEL
        })
        .map(|(label, _)| label.clone())
        .collect()
}

/// Puts back exactly what [`stories_family`] put away. Also called when the
/// desk closes. A window App lock covers stays hidden while the lock is closed.
pub(crate) fn end_family(app: &AppHandle) {
    let Some(labels) = family().take() else {
        return;
    };
    let locked = crate::lock::app_locked(app);
    for label in labels {
        if locked && crate::lock::covers(&label) {
            continue;
        }
        if let Some(window) = app.get_webview_window(&label) {
            if let Err(err) = window.show() {
                crate::logfile::log(&format!("[jarvis] could not show `{label}` again: {err}"));
            }
        }
    }
}

#[tauri::command]
pub async fn stories_family(app: AppHandle, window: WebviewWindow, on: bool) -> Result<(), String> {
    require_stories(&window)?;
    if !on {
        window
            .set_fullscreen(false)
            .map_err(|e| format!("unable to leave full screen: {e}"))?;
        end_family(&app);
        let _ = window.set_focus();
        return Ok(());
    }
    window
        .set_fullscreen(true)
        .map_err(|e| format!("unable to go full screen: {e}"))?;
    let seen: Vec<(String, bool)> = app
        .webview_windows()
        .iter()
        .map(|(label, w)| (label.clone(), w.is_visible().unwrap_or(false)))
        .collect();
    let mut hiding = Vec::new();
    for label in to_hide(&seen) {
        if let Some(other) = app.get_webview_window(&label) {
            if other.hide().is_ok() {
                hiding.push(label);
            }
        }
    }
    // Pressed twice: keep what the first press put away too.
    family().get_or_insert_with(Vec::new).extend(hiding);
    let _ = window.set_focus();
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_known_verbs_and_their_own_keys_are_sent() {
        let b = body_of(
            &json!({"do": "card", "person": "p_1", "text": "Bread", "approve": true,
            "before": null, "folder": "C:/x", "col": {"a": 1}}),
        )
        .unwrap();
        assert_eq!(b, json!({"do": "card", "person": "p_1", "text": "Bread"}));
        let p = body_of(&json!({"do": "page_order", "person": "p", "pages": ["g_1", "g_2"]}));
        assert_eq!(p.unwrap()["pages"], json!(["g_1", "g_2"]));
        for bad in [
            json!({}),
            json!({"do": "approve"}),
            json!({"do": 1}),
            json!("setup"),
        ] {
            assert!(body_of(&bad).is_err(), "{bad}");
        }
        let big = "x".repeat(BODY_MAX);
        assert!(body_of(&json!({"do": "dictate", "wav": big})).is_err());
    }

    /// Every verb the three backend modules serve, and the keys that matter.
    #[test]
    fn every_backend_verb_is_allowed_with_its_keys() {
        for verb in [
            "setup",
            "person_add",
            "person_set",
            "recording_set",
            "recording_aside",
            "upload_start",
            "upload_chunk",
            "upload_finish",
            "make",
            "fix_line",
            "mark",
            "fact",
            "page_new",
            "page_save",
            "feedback",
            "listen",
            "export",
            "dictate",
            "say",
            "aloud",
            "profile",
            "card",
            "care",
            "note",
            "sitting",
            "file_set",
            "page_state",
            "plan",
            "prepare",
            "spark",
            "page_order",
            "notice",
            "final_check",
            "finish",
            "cover",
            "cover_ideas",
            "cover_prompt",
            "checkin",
            "publish_set",
            "publish_check",
            "book_pdf",
            "type_start",
            "typed_save",
            "skip_question",
        ] {
            assert!(body_of(&json!({ "do": verb })).is_ok(), "{verb}");
        }
        assert_eq!(DOS.len(), 47);
        for (verb, key) in [
            ("notice", "keep"),
            ("notice", "remove"),
            ("page_order", "pages"),
            ("profile", "goal"),
            ("profile", "notice"),
            ("mark", "out"),
            ("mark", "until"),
            ("upload_start", "into"),
            ("cover", "own_look"),
            ("cover", "scene"),
            ("upload_finish", "bytes"),
            ("checkin", "every"),
            ("checkin", "done"),
            ("feedback", "who"),
            ("publish_set", "own_words"),
        ] {
            let sent = body_of(&json!({ "do": verb, key: "v" })).unwrap();
            assert_eq!(sent[key], "v", "{verb} {key}");
        }
    }

    #[test]
    fn a_recording_piece_of_two_mebibytes_fits() {
        let data = "A".repeat((2 * 1024 * 1024 / 3 + 1) * 4);
        let piece = json!({"do": "upload_chunk", "upload": "u", "seq": 1, "data": data});
        assert!(body_of(&piece).is_ok());
    }

    #[test]
    fn only_known_reads_are_asked() {
        let q = query_of(
            &json!({"what": "audio", "person": "p", "rec": "r", "from": 30,
            "token": "x"}),
        )
        .unwrap();
        let want = [
            ("what", "audio"),
            ("person", "p"),
            ("rec", "r"),
            ("from", "30"),
        ];
        assert_eq!(q.len(), want.len());
        for (got, want) in q.iter().zip(want) {
            assert_eq!((got.0, got.1.as_str()), want);
        }
        assert!(query_of(&json!({"what": "secrets"})).is_err());
        assert!(query_of(&json!({})).is_err());
    }

    #[test]
    fn a_stale_link_holds_what_changes_things() {
        for held in [
            "make",
            "finish",
            "export",
            "page_save",
            "upload_finish",
            "notice",
            "cover",
        ] {
            assert!(needs_live(&json!({ "do": held })), "{held}");
        }
        for free in ["dictate", "say", "aloud", "listen", "cover_prompt"] {
            assert!(!needs_live(&json!({ "do": free })), "{free}");
        }
        assert!(!needs_live(&json!({"do": "upload_finish", "cancel": true})));
        assert!(!needs_live(&json!({"do": "checkin"})));
        assert!(needs_live(&json!({"do": "checkin", "done": true})));
    }

    #[test]
    fn model_calls_get_the_long_wait() {
        for verb in [
            "feedback",
            "prepare",
            "spark",
            "notice",
            "listen",
            "cover_ideas",
        ] {
            assert_eq!(post_timeout(verb), MODEL_TIMEOUT, "{verb}");
        }
        assert_eq!(post_timeout("say"), DO_TIMEOUT);
        assert_eq!(get_timeout("audio"), FILE_TIMEOUT);
    }

    #[test]
    fn the_pcs_own_words_pass_and_nothing_else_does() {
        let no = answer(
            409,
            r#"{"ok": false, "said": "That is not there any more."}"#,
        );
        assert_eq!(no["status"], 409);
        assert_eq!(no["body"]["said"], "That is not there any more.");
        assert_eq!(answer(404, "Not Found")["body"]["said"], MISSING);
        let e = answer(500, "SECRET")["body"].to_string();
        assert!(e.contains("500") && !e.contains("SECRET"), "{e}");
    }

    #[test]
    fn the_desk_and_the_listening_signs_stay() {
        let seen: Vec<(String, bool)> = [
            ("stories", true),
            ("hud", true),
            ("widget", false),
            ("brain", true),
            ("live-badge", true),
            ("watch-badge", true),
        ]
        .iter()
        .map(|(l, v)| ((*l).to_string(), *v))
        .collect();
        assert_eq!(to_hide(&seen), vec!["hud", "brain"]);
    }
}
