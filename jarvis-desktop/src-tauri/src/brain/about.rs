//! The "About you" card (the owner's choice, 2026-12-06; JARVIS-API.md,
//! `/api/about`): the short, plain card Atlas keeps about the owner, shown on
//! one page - each line with its section, where it came from and when it was
//! last confirmed - with the weekly "still right?" check.
//!
//! TWO commands:
//!
//! * [`brain_about`] - `GET /api/about`: the card, a waiting draft, the style
//!   card, the switch and the weekly check. A read. While the private lists
//!   are hidden (Windows Hello, lock.rs) the lines are taken out here.
//! * [`brain_about_act`] - `POST /api/about`: ONE action per call (the switch,
//!   make a draft, approve or reject it, add or remove a line, answer one line
//!   of the check, set the style card). Held while the event stream is stale
//!   (rule 4), and - while the lists are hidden - refused for everything but
//!   the switch and "reject", because the owner could not see what they were
//!   approving. No approval card: it is the owner's own tap, and nothing on
//!   this route sends anything off the PC (the same standing as Pin).
//!
//! The answer-reading and body-making functions are plain functions so their
//! tests run without a Tauri app or a network.

use tauri::AppHandle;

use super::{require_link_live, READ_TIMEOUT, WRITE_TIMEOUT};
use crate::commands;

/// What the page says for a PC whose backend has no card yet. The phone says
/// the same (`AboutCard.MISSING`).
pub(crate) const ABOUT_MISSING: &str =
    "Your PC's Atlas does not have the About-you card yet - use Settings, Updates, \
     Install/Update everything on the PC.";

/// An action refused because the lists are hidden behind Windows Hello.
pub(crate) const ABOUT_HIDDEN: &str =
    "The private lists are hidden. Show them (Windows Hello) first, so you can see what you are changing.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. \
     Update everything on the PC and try again.";

/// The actions this app sends. Anything else is never put on the wire.
const ACTIONS: [&str; 10] = [
    "switch",
    "propose",
    "approve",
    "reject",
    "add",
    "remove",
    "check_answer",
    "check_later",
    "check_done",
    "style",
];

/// The only actions allowed while the private lists are hidden.
const ALLOWED_WHILE_HIDDEN: [&str; 2] = ["switch", "reject"];

fn parsed(body: &str) -> Option<serde_json::Value> {
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object())
}

/// [`brain_about`]'s reading of the answer.
///
/// * 2xx with an `about` list - passed on as it is.
/// * 404 or 501 - `{"available": false, "why": ABOUT_MISSING}`: an older
///   backend, which the page says plainly rather than as an error.
/// * anything else - the backend's own sentence, or a plain line.
pub(crate) fn about_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| v.get("about").is_some_and(|a| a.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 || status == 501 {
        return Ok(serde_json::json!({ "available": false, "why": ABOUT_MISSING }));
    }
    Err(commands::backend_refusal(status, body))
}

/// [`brain_about_act`]'s reading of the answer: 2xx is passed on; a 404 or a
/// 501 is a PC with no card (nothing changed); a 409 is the backend's own
/// "that did not apply"; anything else is its own sentence.
pub(crate) fn about_act_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body).ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 || status == 501 {
        return Err(ABOUT_MISSING.to_string());
    }
    Err(commands::backend_refusal(status, body))
}

/// The card with its words taken out, for while the private lists are hidden
/// (lock.rs). The switch, the style card and how many lines there were stay:
/// they say nothing about the owner's life.
pub(crate) fn redact_about(mut card: serde_json::Value) -> serde_json::Value {
    if let Some(obj) = card.as_object_mut() {
        let count = obj
            .get("about")
            .and_then(|a| a.as_array())
            .map_or(0, |a| a.len());
        obj.insert("about".into(), serde_json::json!([]));
        obj.insert("lines".into(), serde_json::json!([]));
        obj.insert("sections".into(), serde_json::json!([]));
        obj.insert("draft".into(), serde_json::Value::Null);
        obj.insert("change".into(), serde_json::Value::Null);
        if let Some(check) = obj.get_mut("check").and_then(|c| c.as_object_mut()) {
            check.insert("items".into(), serde_json::json!([]));
        }
        obj.insert("hidden".into(), serde_json::json!(true));
        obj.insert("hidden_count".into(), serde_json::json!(count));
    }
    card
}

/// The body of one action: the action, and only what that action takes.
/// `None` for an action this app does not send, or one missing what it needs
/// (the page can never ask for either).
pub(crate) fn about_body(
    action: &str,
    enabled: Option<bool>,
    text: Option<&str>,
    section: Option<&str>,
    still_right: Option<bool>,
    lines: Option<&[String]>,
) -> Option<serde_json::Value> {
    if !ACTIONS.contains(&action) {
        return None;
    }
    // A plain fn, not a closure: a closure cannot say that the text it
    // returns borrows from its argument, so the compiler refused it.
    fn words(t: Option<&str>) -> Option<&str> {
        t.map(str::trim).filter(|t| !t.is_empty())
    }
    match action {
        "switch" => Some(serde_json::json!({ "action": action, "enabled": enabled? })),
        "propose" | "approve" | "reject" | "check_later" | "check_done" => {
            Some(serde_json::json!({ "action": action }))
        }
        "add" => {
            let mut body = serde_json::json!({ "action": action, "text": words(text)? });
            if let Some(name) = words(section) {
                body["section"] = serde_json::json!(name);
            }
            Some(body)
        }
        "remove" => Some(serde_json::json!({ "action": action, "text": words(text)? })),
        "check_answer" => Some(serde_json::json!({
            "action": action, "text": words(text)?, "still_right": still_right?
        })),
        "style" => Some(serde_json::json!({ "action": action, "lines": lines? })),
        _ => None,
    }
}

/// The card, as the PC last wrote it. A read.
#[tauri::command]
pub async fn brain_about(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = commands::jarvis_base(&app);
    let response = commands::jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}/api/about"))
        .headers(commands::jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    let answer = about_answer(status, &body)?;
    Ok(if crate::lock::private_hidden(&app) {
        redact_about(answer)
    } else {
        answer
    })
}

/// ONE action on the card. Held on a stale link: it acts on a page drawn from
/// a read that may be stale, like Forget.
#[tauri::command]
#[allow(clippy::too_many_arguments)]
pub async fn brain_about_act(
    app: AppHandle,
    action: String,
    enabled: Option<bool>,
    text: Option<String>,
    section: Option<String>,
    still_right: Option<bool>,
    lines: Option<Vec<String>>,
) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    if crate::lock::private_hidden(&app) && !ALLOWED_WHILE_HIDDEN.contains(&action.as_str()) {
        return Err(ABOUT_HIDDEN.to_string());
    }
    let body = about_body(
        &action,
        enabled,
        text.as_deref(),
        section.as_deref(),
        still_right,
        lines.as_deref(),
    )
    .ok_or_else(|| "That change needs more than it was given.".to_string())?;
    let base = commands::jarvis_base(&app);
    let response = commands::jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}/api/about"))
        .headers(commands::jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    about_act_answer(status, &text)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_card_is_passed_on_and_an_older_pc_says_so() {
        let got = about_answer(200, r#"{"enabled": true, "about": ["Lives in York"]}"#).unwrap();
        assert_eq!(got["about"][0], "Lives in York");
        for old in [404, 501] {
            let a = about_answer(old, r#"{"error": "x"}"#).unwrap();
            assert_eq!(a["available"], false);
            assert_eq!(a["why"], ABOUT_MISSING);
        }
        assert!(about_answer(200, r#"{"ok": true}"#).is_err());
        assert!(about_answer(200, "not json").is_err());
        assert!(about_answer(500, "{}").is_err());
    }

    #[test]
    fn a_missing_route_is_never_a_success() {
        assert!(about_act_answer(200, r#"{"ok": true}"#).is_ok());
        assert_eq!(about_act_answer(404, "{}").unwrap_err(), ABOUT_MISSING);
        assert_eq!(about_act_answer(501, "{}").unwrap_err(), ABOUT_MISSING);
        assert!(about_act_answer(409, r#"{"ok": false}"#).is_err());
        assert!(about_act_answer(200, "nope").is_err());
    }

    #[test]
    fn hidden_lists_leave_no_words_behind() {
        let card = serde_json::json!({
            "enabled": true,
            "about": ["Lives in York", "Has a dog"],
            "lines": [{"text": "Lives in York"}],
            "sections": ["Everyday"],
            "draft": ["Lives in York"],
            "change": {"added": ["x"], "removed": []},
            "style": ["Plain words"],
            "check": {"due": true, "items": [{"text": "Lives in York"}]}
        });
        let out = redact_about(card);
        let text = out.to_string();
        assert!(!text.contains("York") && !text.contains("dog"));
        assert_eq!(out["hidden"], true);
        assert_eq!(out["hidden_count"], 2);
        assert_eq!(out["enabled"], true);
        assert_eq!(out["style"][0], "Plain words");
        assert_eq!(out["check"]["due"], true);
    }

    #[test]
    fn each_action_carries_only_what_it_takes() {
        let b = about_body;
        assert_eq!(
            b("switch", Some(true), Some("ignored"), None, None, None),
            Some(serde_json::json!({"action": "switch", "enabled": true}))
        );
        assert_eq!(b("switch", None, None, None, None, None), None);
        assert_eq!(
            b("approve", Some(true), Some("x"), None, None, None),
            Some(serde_json::json!({"action": "approve"}))
        );
        assert_eq!(
            b(
                "add",
                None,
                Some("  Runs the lab "),
                Some(" Career "),
                None,
                None
            ),
            Some(serde_json::json!({"action": "add", "text": "Runs the lab", "section": "Career"}))
        );
        assert_eq!(
            b(
                "add",
                None,
                Some("Likes plain words"),
                Some("  "),
                None,
                None
            ),
            Some(serde_json::json!({"action": "add", "text": "Likes plain words"}))
        );
        assert_eq!(b("add", None, Some("  "), None, None, None), None);
        assert_eq!(
            b(
                "check_answer",
                None,
                Some("Lives in York"),
                None,
                Some(false),
                None
            ),
            Some(serde_json::json!({
                "action": "check_answer", "text": "Lives in York", "still_right": false
            }))
        );
        assert_eq!(b("check_answer", None, Some("x"), None, None, None), None);
        let lines = vec!["Plain words".to_string()];
        assert_eq!(
            b("style", None, None, None, None, Some(&lines)),
            Some(serde_json::json!({"action": "style", "lines": ["Plain words"]}))
        );
        assert_eq!(b("style", None, None, None, None, None), None);
        assert_eq!(b("erase_everything", None, None, None, None, None), None);
    }

    #[test]
    fn only_the_switch_and_reject_work_while_hidden() {
        assert_eq!(ALLOWED_WHILE_HIDDEN, ["switch", "reject"]);
        for a in ALLOWED_WHILE_HIDDEN {
            assert!(ACTIONS.contains(&a));
        }
    }
}
